"""المتحكم الرئيسي: يربط الاختصار والتسجيل والتعرف والمعالجة والحقن والواجهة."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import os
import subprocess
import threading

from . import config, postprocess, proofread
from .asr import TranscriptionError, create_engine
from .audio import Recorder, RecorderError, duration_seconds, rms
from .constants import APP_NAME_AR, AUTHOR_AR, VERSION, edition_label
from .history import History
from .hotkeys import GlobalHotkey, parse_hotkey
from .injector import InjectionError, Injector
from .overlay import Overlay
from .states import State
from .tray import TrayUI

log = logging.getLogger(__name__)


def select_external_window(current_hwnd, process_id: int, get_window_pid, previous_hwnd=None):
    """اختر آخر نافذة خارجية صالحة، وتجاهل نوافذ عملية التطبيق نفسها."""
    for hwnd in (current_hwnd, previous_hwnd):
        if not hwnd:
            continue
        try:
            owner = get_window_pid(hwnd)
        except Exception:
            log.debug("تعذر تحديد مالك نافذة الإدخال", exc_info=True)
            continue
        if owner not in (None, 0, process_id):
            return hwnd
    return None


def should_recover_error(previous_state: State, engine_available: bool) -> bool:
    """Runtime errors may clear after a delay; engine-loading errors must remain visible."""
    return engine_available and previous_state != State.LOADING


def can_start_recording(state: State, engine_ready: bool) -> bool:
    """Whether a user-triggered recording can safely start."""
    return engine_ready and state not in (State.LOADING, State.LISTENING, State.PROCESSING)


def _foreground_window_pid(hwnd):
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetWindowThreadProcessId.argtypes = [
        wintypes.HWND, ctypes.POINTER(wintypes.DWORD)
    ]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    pid = wintypes.DWORD()
    if not hwnd or not user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)):
        return None
    return pid.value


def _current_foreground_window():
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.argtypes = []
    user32.GetForegroundWindow.restype = wintypes.HWND
    return user32.GetForegroundWindow()


class Controller:
    def __init__(self, start_view: str | None = None):
        config.load_env()
        self.cfg = config.load_config()
        self._start_view = start_view
        self.state = State.LOADING
        self._lock = threading.RLock()
        self._recorder: Recorder | None = None
        self._timer: threading.Timer | None = None
        self._engine = None
        self._engine_ready = False
        self._injector = None
        self._hotkey: GlobalHotkey | None = None
        self._test_mode = False
        self._target_hwnd = None
        self._shutdown = threading.Event()
        self._generation = 0
        self.history = History(config.history_path(), self.cfg["history"])
        self.overlay = Overlay(self)
        self.tray = TrayUI(self)

    # ------------------------------------------------------------ دورة الحياة
    def run(self) -> None:
        self.overlay.start()
        self.tray.run(on_ready=self._on_tray_ready)

    def _on_tray_ready(self) -> None:
        self._apply_config()
        if self._shutdown.is_set():
            return
        if self._start_view == "wizard" or not self.cfg.get("setup_completed", False):
            self.open_wizard()
        elif self._start_view == "settings":
            self.open_settings()
        elif self._start_view == "main" or not self.cfg["ui"].get("start_minimized", True):
            self.open_main_window()

    def _apply_config(self) -> None:
        if self._shutdown.is_set():
            return
        cfg = self.cfg
        self.overlay.enabled = bool(cfg["ui"]["overlay"])
        self.history = History(config.history_path(), cfg["history"])
        self._injector = Injector(cfg["injection"])

        old_engine, self._engine = self._engine, None
        self._engine_ready = False
        if old_engine is not None:
            try:
                old_engine.unload()
            except Exception:
                pass

        try:
            self._engine = create_engine(cfg, config.models_dir(cfg))
        except Exception as exc:
            log.exception("فشل إنشاء المحرك")
            self._error(str(exc))
            return

        self._start_hotkey()
        generation = self._generation
        engine = self._engine

        # لا نحمّل نموذجاً محلياً غير منزّل تلقائياً قبل إتمام معالج الإعداد أو الموافقة
        if cfg["engine"] == "local" and not cfg.get("setup_completed", False):
            with self._lock:
                self._set_state(State.READY)
            return

        threading.Thread(
            target=self._load_engine,
            args=(generation, engine),
            name="engine-load",
            daemon=True,
        ).start()

    def _start_hotkey(self) -> None:
        if self._hotkey:
            self._hotkey.stop()
            self._hotkey = None
        spec = self.cfg["hotkey"]
        try:
            parse_hotkey(spec)
        except ValueError as exc:
            self._notify(f"اختصار غير صالح ({exc}). سيُستخدم Ctrl+Alt+Space.")
            spec = "ctrl+alt+space"
            self.cfg["hotkey"] = spec
        self._hotkey = GlobalHotkey(spec, self.toggle, on_error=self._notify)
        self._hotkey.start()

    def _load_engine(self, generation: int, engine) -> None:
        with self._lock:
            if self._shutdown.is_set() or generation != self._generation:
                return
            if self.state not in (State.LISTENING, State.PROCESSING):
                self._set_state(State.LOADING)
        if self.cfg["engine"] == "local" and self.cfg["local"].get("allow_model_download", False):
            self._notify("جاري تجهيز النموذج المحلي… قد يستغرق التنزيل الأول عدة دقائق.")
        try:
            engine.load()
        except TranscriptionError as exc:
            if generation == self._generation and not self._shutdown.is_set():
                self._error(str(exc))
            return
        except Exception as exc:
            log.exception("فشل تحميل المحرك")
            if generation == self._generation and not self._shutdown.is_set():
                self._error(f"فشل تحميل المحرك: {exc}")
            return
        with self._lock:
            if self._shutdown.is_set() or generation != self._generation:
                return
            self._engine_ready = True
            if self.state == State.LOADING:
                self._set_state(State.READY)
        self._notify(f"جاهز. اضغط {self.cfg['hotkey']} لبدء الاستماع وإيقافه.")

    def apply_updated_config(self, new_cfg: dict) -> None:
        with self._lock:
            if self._shutdown.is_set():
                return
            if self.state in (State.LISTENING, State.PROCESSING):
                self._notify("أنهِ التسجيل الحالي أولاً ثم أعد تحميل الإعدادات.")
                return
            self._generation += 1
            self.cfg = new_cfg
        self._apply_config()

    def reload(self) -> None:
        with self._lock:
            if self._shutdown.is_set():
                return
            if self.state in (State.LISTENING, State.PROCESSING):
                self._notify("أنهِ التسجيل الحالي أولاً.")
                return
            self._generation += 1
        self.cfg = config.load_config()
        self._apply_config()
        self._notify("أُعيد تحميل الإعدادات.")

    def quit(self) -> None:
        if self._shutdown.is_set():
            return
        self._shutdown.set()
        with self._lock:
            self._generation += 1
            if self._timer:
                self._timer.cancel()
                self._timer = None
            if self._hotkey:
                self._hotkey.stop()
                self._hotkey = None
            if self._recorder:
                self._recorder.abort()
                self._recorder = None
            if self._engine:
                try:
                    self._engine.unload()
                except Exception:
                    pass
                self._engine = None
        self.overlay.stop()
        self.tray.stop()

    # ------------------------------------------------------------ التسجيل
    def toggle(self) -> None:
        with self._lock:
            if self._shutdown.is_set():
                return
            if self.state == State.LISTENING:
                self._finish_recording()
            elif self.state == State.PROCESSING:
                self._notify("جاري معالجة التسجيل السابق، يرجى الانتظار.")
            elif not can_start_recording(self.state, self._engine_ready):
                self._notify("المحرك لم يصبح جاهزاً بعد. انتظر اكتمال التحميل.")
            else:
                self._begin_recording()

    def run_test(self) -> None:
        with self._lock:
            if self._shutdown.is_set() or self.state in (State.LISTENING, State.PROCESSING):
                return
            if not can_start_recording(self.state, self._engine_ready):
                self._notify("المحرك لم يصبح جاهزاً بعد. انتظر اكتمال التحميل.")
                return
            self._begin_recording(test=True, limit=4.0)

    def _on_recorder_error(self, message: str) -> None:
        with self._lock:
            if self._timer:
                self._timer.cancel()
                self._timer = None
            rec, self._recorder = self._recorder, None
        if rec is not None:
            rec.abort()
        if not self._shutdown.is_set():
            self._error(message)

    def _begin_recording(self, test: bool = False, limit: float | None = None) -> None:
        if self._shutdown.is_set():
            return
        if self._recorder is not None and self._recorder.active:
            return
        # نحفظ نافذة الإدخال التي كانت نشطة قبل بدء التسجيل؛ الأداة العائمة لا تأخذ التركيز.
        try:
            self._target_hwnd = select_external_window(
                _current_foreground_window(), os.getpid(), _foreground_window_pid, self._target_hwnd
            )
        except Exception:
            log.debug("تعذر التقاط نافذة الإدخال", exc_info=True)
        a = self.cfg["audio"]
        self._beep(880, block=True)  # قبل فتح الميكروفون حتى لا يُسجَّل الصفير
        rec = Recorder(
            int(a["samplerate"]),
            a.get("input_device"),
            max_buffer_seconds=float(a["max_seconds"]) + 15.0,
            on_error=self._on_recorder_error,
        )
        try:
            rec.start()
        except RecorderError as exc:
            self._error(str(exc))
            return
        self._recorder = rec
        self._test_mode = test
        self._set_state(State.LISTENING, "جاري الاستماع… تحدث الآن" if test else None)
        self._timer = threading.Timer(limit or float(a["max_seconds"]), self._on_timeout)
        self._timer.daemon = True
        self._timer.start()

    def _on_timeout(self) -> None:
        with self._lock:
            if self.state == State.LISTENING:
                if not self._test_mode:
                    self._notify("بلغ التسجيل الحد الأقصى وسيُعالَج الآن.")
                self._finish_recording()

    def _finish_recording(self) -> None:
        # نلتقط النافذة النشطة لحظة الإيقاف أيضاً؛ يسمح ذلك للمستخدم باختيار حقل الإدخال أثناء التسجيل.
        try:
            self._target_hwnd = select_external_window(
                _current_foreground_window(), os.getpid(), _foreground_window_pid, self._target_hwnd
            )
        except Exception:
            log.debug("تعذر تحديث نافذة الإدخال عند الإيقاف", exc_info=True)
        if self._timer:
            self._timer.cancel()
            self._timer = None
        recorder, self._recorder = self._recorder, None
        try:
            audio = recorder.stop() if recorder else None
        except Exception:
            log.exception("تعذر إنهاء التسجيل")
            self._error("تعذر إنهاء التسجيل. تحقق من الميكروفون.")
            return
        self._beep(660)
        self._set_state(State.PROCESSING)
        generation = self._generation
        cfg = self.cfg
        engine = self._engine
        injector = self._injector
        target_hwnd = self._target_hwnd
        history = self.history
        threading.Thread(
            target=self._process,
            args=(audio, self._test_mode, generation, cfg, engine, injector, history, target_hwnd),
            name="process",
            daemon=True,
        ).start()

    # ------------------------------------------------------------ المعالجة
    def _process(self, audio, test: bool, generation: int, cfg: dict, engine, injector, history, target_hwnd=None) -> None:
        a = cfg["audio"]
        sr = int(a["samplerate"])
        try:
            dur = duration_seconds(audio, sr)
            if audio is None or dur < float(a["min_seconds"]):
                self._notice("التسجيل قصير جداً")
                return
            if rms(audio) < float(a["silence_rms"]):
                self._notice("لم يُلتقط صوت — تحقق من الميكروفون")
                return
            raw = engine.transcribe(audio, sr)
            text = postprocess.process(raw, cfg["postprocess"])
            if text:
                text = proofread.maybe_proofread(text, cfg)
            if not text:
                self._notice("لم يتم التعرف على كلام")
                return
            if self._shutdown.is_set() or generation != self._generation:
                return
            history.add(text, cfg["engine"], dur)
            if test:
                self._notify(f"نتيجة الاختبار: {text}")
            else:
                injector.inject(text, target_hwnd=target_hwnd)
            with self._lock:
                if not self._shutdown.is_set() and generation == self._generation:
                    self._set_state(State.DONE, autohide=1.2)
            self._revert_later(State.DONE, 1.3)
        except (TranscriptionError, InjectionError) as exc:
            if not self._shutdown.is_set() and generation == self._generation:
                self._error(str(exc))
        except Exception:
            log.exception("خطأ غير متوقع أثناء المعالجة")
            if not self._shutdown.is_set() and generation == self._generation:
                self._error("حدث خطأ غير متوقع. راجع ملف السجل.")

    # ------------------------------------------------------------ الحالة والواجهة
    def _set_state(self, state: State, text: str | None = None, autohide: float | None = None) -> None:
        if self._shutdown.is_set():
            return
        self.state = state
        label = text or state.label
        self.overlay.set_state(state, label)
        self.tray.set_state(state, label)
        if state == State.READY and not text:
            self.overlay.hide()
        else:
            self.overlay.show(state, label, autohide)

    def _notice(self, text: str) -> None:
        with self._lock:
            self._set_state(State.NOTICE, text, autohide=2.2)
        self._revert_later(State.NOTICE, 2.3)

    def _error(self, text: str) -> None:
        log.error(text)
        with self._lock:
            previous_state = self.state
            engine_available = self._engine_ready
            self._set_state(State.ERROR, text if len(text) < 60 else State.ERROR.label, autohide=4.0)
        self._notify(text)
        if should_recover_error(previous_state, engine_available):
            self._revert_later(State.ERROR, 4.1)

    def _revert_later(self, expected: State, delay: float) -> None:
        generation = self._generation

        def job():
            with self._lock:
                if not self._shutdown.is_set() and generation == self._generation and self.state == expected:
                    self._set_state(State.READY)

        t = threading.Timer(delay, job)
        t.daemon = True
        t.start()

    def _notify(self, message: str) -> None:
        if self.cfg["ui"].get("notifications", True):
            self.tray.notify(message)

    def _beep(self, freq: int, block: bool = False) -> None:
        if not self.cfg["ui"].get("sounds", True):
            return

        def job():
            try:
                import winsound
                winsound.Beep(freq, 70)
            except Exception:
                pass

        if block:
            job()
        else:
            threading.Thread(target=job, daemon=True).start()

    # ------------------------------------------------------------ عناصر القائمة والنوافذ
    def show_status(self) -> None:
        engine = self._engine.describe() if self._engine else "غير مهيأ"
        self._notify(f"الحالة: {self.state.label}\nالمحرك: {engine}\nالاختصار: {self.cfg['hotkey']}")

    def open_main_window(self) -> None:
        self.overlay.show_main()

    def open_settings(self) -> None:
        self.overlay.show_settings()

    def open_wizard(self) -> None:
        self.overlay.show_wizard()

    def open_history(self) -> None:
        self.overlay.show_history(self.history.recent(50))

    def open_config(self) -> None:
        try:
            subprocess.Popen(["notepad.exe", str(config.config_path())])
        except OSError:
            self._notify(f"افتح الملف يدوياً: {config.config_path()}")

    def open_about(self) -> None:
        self.overlay.show_about()

    def about(self) -> None:
        self._notify(f"{APP_NAME_AR} — الإصدار {VERSION} ({edition_label()})\nالمطوّر: {AUTHOR_AR}")
