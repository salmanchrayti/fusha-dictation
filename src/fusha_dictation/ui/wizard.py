"""معالج الإعداد الأولي (6 مراحل) — بدون الحاجة لتحرير JSON أو متغيرات البيئة يدوياً."""
from __future__ import annotations

import copy
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from .. import autostart, config, credentials, postprocess
from ..asr import PROVIDER_SPECS, TranscriptionError, create_engine
from ..asr.moonshine import MODEL_CATALOG, is_model_cached
from ..audio import AudioDevice, Recorder, RecorderError, duration_seconds, list_input_devices, rms
from ..constants import APP_NAME_AR, APP_NAME_EN, AUTHOR, AUTHOR_AR, edition_label, get_edition, has_offline_runtime
from ..hotkeys import PRESET_HOTKEYS, format_hotkey, test_hotkey_available
from .theme import (
    BG,
    BORDER,
    DANGER,
    FONT_BODY,
    FONT_MONO,
    FONT_SMALL,
    FONT_SUBTITLE,
    FONT_TITLE,
    MUTED,
    PRIMARY,
    SUCCESS,
    SURFACE,
    SURFACE_ALT,
    TEXT,
    WARN,
    apply_window_icon,
    center_window,
    make_card,
)


class SetupWizard:
    """معالج إعداد من 6 خطوات يعمل داخل خيط Tk الموحّد."""

    TOTAL_STEPS = 6

    def __init__(self, root: tk.Tk, controller, on_complete):
        self.root = root
        self.c = controller
        self.on_complete = on_complete
        self.edition = get_edition()
        self.draft = copy.deepcopy(controller.cfg)

        self.win = tk.Toplevel(root)
        self.win.title(f"معالج الإعداد — {APP_NAME_AR}")
        self.win.configure(bg=BG)
        # The wizard must remain usable on short screens and at high Windows DPI.
        self.win.resizable(True, True)
        self.win.minsize(560, 420)
        apply_window_icon(self.win)
        self.win.protocol("WM_DELETE_WINDOW", self._on_cancel)

        self.step = 0
        self._devices: list[AudioDevice] = []
        self._mic_recorder: Recorder | None = None
        self._dict_recorder: Recorder | None = None
        self._mic_testing = False
        self._dict_testing = False

        # متغيرات المرحلة 2 (المحرك)
        default_mode = "offline" if (self.draft.get("engine") == "local" and has_offline_runtime()) else "cloud"
        self.mode_var = tk.StringVar(value=default_mode)
        cloud_default = self.draft.get("engine") if self.draft.get("engine") in ("openai", "groq", "azure") else "openai"
        self.cloud_provider_var = tk.StringVar(value=cloud_default)
        self.openai_key_var = tk.StringVar(value=credentials.get_secret("OPENAI_API_KEY", "OPENAI_API_KEY"))
        self.groq_key_var = tk.StringVar(value=credentials.get_secret("GROQ_API_KEY", "GROQ_API_KEY"))
        self.azure_key_var = tk.StringVar(value=credentials.get_secret("AZURE_SPEECH_KEY", "AZURE_SPEECH_KEY"))
        self.azure_region_var = tk.StringVar(value=credentials.get_secret("AZURE_SPEECH_REGION", "AZURE_SPEECH_REGION"))
        self.local_model_var = tk.StringVar(value=self.draft["local"]["model_size"])
        self.allow_dl_var = tk.BooleanVar(value=bool(self.draft["local"].get("allow_model_download", False)))
        self.show_key_var = tk.BooleanVar(value=False)

        # متغيرات المرحلة 3 (الميكروفون)
        self.mic_choice_var = tk.StringVar()
        self.mic_status_var = tk.StringVar(value="اضغط «اختبار الميكروفون» وتحدث قليلاً للتحقق من مستوى الصوت.")

        # متغيرات المرحلة 4 (الاختصار)
        self.hotkey_var = tk.StringVar(value=self.draft.get("hotkey", "ctrl+alt+space"))
        self.hotkey_status_var = tk.StringVar(value="")

        # متغيرات المرحلة 5 (اختبار الإملاء)
        self.test_status_var = tk.StringVar(value="اضغط «بدء الاختبار» ثم قل جملة عربية قصيرة (مثل: بسم الله الرحمن الرحيم).")

        # متغيرات المرحلة 6 (الإنهاء)
        self.autostart_var = tk.BooleanVar(value=bool(self.draft.get("startup", {}).get("launch_on_boot", False)))

        self._build_shell()
        self._render_step()
        # Prefer a larger window, but never exceed the available work area.
        self.win.update_idletasks()
        screen_w = self.win.winfo_screenwidth()
        screen_h = self.win.winfo_screenheight()
        width = min(760, max(560, screen_w - 80))
        height = min(760, max(420, screen_h - 100))
        center_window(self.win, width, height)
        self.win.lift()
        self.win.focus_force()

    def focus(self) -> None:
        if self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()

    def _build_shell(self) -> None:
        header = tk.Frame(self.win, bg=PRIMARY, padx=22, pady=14)
        header.pack(fill="x")
        self.step_badge = tk.Label(header, text="", bg=PRIMARY, fg="#ccfbf1", font=FONT_SMALL, anchor="e")
        self.step_badge.pack(fill="x")
        self.header_title = tk.Label(header, text="", bg=PRIMARY, fg="white", font=FONT_TITLE, anchor="e")
        self.header_title.pack(fill="x")

        self.progress = ttk.Progressbar(self.win, maximum=self.TOTAL_STEPS, mode="determinate")
        self.progress.pack(fill="x")

        # Scrollable content area. Header and navigation footer stay visible.
        body_host = tk.Frame(self.win, bg=BG)
        body_host.pack(fill="both", expand=True)
        self.body_canvas = tk.Canvas(body_host, bg=BG, highlightthickness=0, borderwidth=0)
        self.body_scrollbar = ttk.Scrollbar(body_host, orient="vertical", command=self.body_canvas.yview)
        self.body_canvas.configure(yscrollcommand=self.body_scrollbar.set)
        self.body_scrollbar.pack(side="right", fill="y")
        self.body_canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.body_canvas, bg=BG, padx=22, pady=16)
        self._body_window = self.body_canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", self._update_scroll_region)
        self.body_canvas.bind("<Configure>", self._resize_body_window)
        self.body_canvas.bind("<Enter>", self._bind_mousewheel)
        self.body_canvas.bind("<Leave>", self._unbind_mousewheel)

        footer = tk.Frame(self.win, bg=SURFACE_ALT, padx=22, pady=12, highlightbackground=BORDER, highlightthickness=1)
        footer.pack(fill="x", side="bottom")
        self.btn_next = tk.Button(
            footer, text="التالي", command=self._next, bg=PRIMARY, fg="white", relief="flat",
            font=("Segoe UI", 10, "bold"), padx=20, pady=6, cursor="hand2"
        )
        self.btn_next.pack(side="left")
        self.btn_back = tk.Button(
            footer, text="السابق", command=self._back, bg=SURFACE, fg=TEXT, relief="solid", bd=1,
            font=FONT_BODY, padx=16, pady=6, cursor="hand2"
        )
        self.btn_back.pack(side="left", padx=(8, 0))
        self.btn_cancel = tk.Button(
            footer, text="إلغاء", command=self._on_cancel, bg=SURFACE_ALT, fg=MUTED, relief="flat",
            font=FONT_BODY, padx=10, pady=6, cursor="hand2"
        )
        self.btn_cancel.pack(side="right")

    def _resize_body_window(self, event) -> None:
        """Keep the scrollable page at the viewport width."""
        self.body_canvas.itemconfigure(self._body_window, width=max(1, event.width))

    def _update_scroll_region(self, _event=None) -> None:
        self.body_canvas.configure(scrollregion=self.body_canvas.bbox("all"))

    def _bind_mousewheel(self, _event=None) -> None:
        # Bind only while the pointer is over the wizard content, avoiding
        # interference with scrolling in other application windows.
        self.win.bind_all("<MouseWheel>", self._on_mousewheel)
        self.win.bind_all("<Button-4>", self._on_mousewheel_linux)
        self.win.bind_all("<Button-5>", self._on_mousewheel_linux)

    def _unbind_mousewheel(self, _event=None) -> None:
        try:
            self.win.unbind_all("<MouseWheel>")
            self.win.unbind_all("<Button-4>")
            self.win.unbind_all("<Button-5>")
        except tk.TclError:
            pass

    def _on_mousewheel(self, event) -> None:
        if event.delta:
            self.body_canvas.yview_scroll(-int(event.delta / 120), "units")

    def _on_mousewheel_linux(self, event) -> None:
        self.body_canvas.yview_scroll(-1 if event.num == 4 else 1, "units")

    def _clear_body(self) -> None:
        self._stop_active_tests()
        for child in self.body.winfo_children():
            child.destroy()
        self.body_canvas.yview_moveto(0)

    def _stop_active_tests(self) -> None:
        if self._mic_recorder is not None:
            self._mic_recorder.abort()
            self._mic_recorder = None
        self._mic_testing = False
        if self._dict_recorder is not None:
            self._dict_recorder.abort()
            self._dict_recorder = None
        self._dict_testing = False

    def _render_step(self) -> None:
        self._clear_body()
        self.progress["value"] = self.step + 1
        self.step_badge.config(text=f"الخطوة {self.step + 1} من {self.TOTAL_STEPS}  ·  {edition_label(self.edition)}")
        self.btn_back.config(state="normal" if self.step > 0 else "disabled")
        self.btn_next.config(text="إنهاء وحفظ الإعدادات" if self.step == self.TOTAL_STEPS - 1 else "التالي")

        builders = [
            self._build_step_welcome,
            self._build_step_engine,
            self._build_step_mic,
            self._build_step_hotkey,
            self._build_step_dictation_test,
            self._build_step_finish,
        ]
        builders[self.step]()

    # ------------------------------------------------------------ المرحلة 1: الترحيب
    def _build_step_welcome(self) -> None:
        self.header_title.config(text="مرحباً بك في صوت الفصحى")
        card = make_card(self.body)
        card.pack(fill="both", expand=True)

        tk.Label(
            card,
            text=f"{APP_NAME_AR} — {APP_NAME_EN}",
            bg=SURFACE, fg=PRIMARY, font=FONT_SUBTITLE, anchor="e", justify="right",
        ).pack(fill="x", pady=(0, 8))

        desc = (
            "أداة خفيفة للإملاء الصوتي باللغة العربية الفصحى على نظام Windows.\n\n"
            "• افتح أي برنامج (المتصفح، Word، المفكرة، تطبيقات المراسلة أو حقول البحث).\n"
            "• اضغط الاختصار العالمي وتحدث بالعربية، وسيُكتب النص مباشرة في موضع المؤشر.\n"
            "• يمكنك التبديل لاحقاً في أي وقت بين الإملاء السحابي أو المحلي (عند توفره)."
        )
        tk.Label(card, text=desc, bg=SURFACE, fg=TEXT, font=FONT_BODY, justify="right", anchor="e", wraplength=570).pack(fill="x", pady=(0, 14))

        info = tk.Frame(card, bg=SURFACE_ALT, padx=12, pady=10)
        info.pack(fill="x")
        tk.Label(
            info,
            text=f"الإصدار الحالي: {edition_label(self.edition)}\nالمطوّر: {AUTHOR_AR} ({AUTHOR})",
            bg=SURFACE_ALT, fg=MUTED, font=FONT_SMALL, justify="right", anchor="e",
        ).pack(fill="x")

    # ------------------------------------------------------------ المرحلة 2: اختيار المحرك
    def _build_step_engine(self) -> None:
        self.header_title.config(text="اختيار محرك التعرف على الكلام")

        mode_frame = tk.Frame(self.body, bg=BG)
        mode_frame.pack(fill="x", pady=(0, 10))

        cloud_card = make_card(mode_frame, padx=12, pady=10)
        cloud_card.pack(fill="x", pady=(0, 8))
        tk.Radiobutton(
            cloud_card,
            text="الإملاء السحابي (Cloud Dictation) — سريع وخفيف، يتطلب اتصالاً بالإنترنت",
            variable=self.mode_var,
            value="cloud",
            command=self._refresh_engine_panel,
            bg=SURFACE, fg=TEXT, font=("Segoe UI", 10, "bold"), anchor="e",
        ).pack(fill="x")
        tk.Label(
            cloud_card,
            text="يُرسل الصوت عبر HTTPS إلى مزوّد الخدمة المختار باستخدام مفتاحك الخاص فقط.",
            bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e", justify="right",
        ).pack(fill="x", padx=(0, 22))

        offline_card = make_card(mode_frame, padx=12, pady=10)
        offline_card.pack(fill="x")
        offline_avail = has_offline_runtime()
        offline_title = "الإملاء المحلي دون إنترنت (Offline Dictation) — خصوصية كاملة على جهازك"
        if not offline_avail:
            offline_title += " (غير مضمّن في إصدار Lite)"
        tk.Radiobutton(
            offline_card,
            text=offline_title,
            variable=self.mode_var,
            value="offline",
            command=self._refresh_engine_panel,
            bg=SURFACE, fg=TEXT, font=("Segoe UI", 10, "bold"), anchor="e",
        ).pack(fill="x")
        tk.Label(
            offline_card,
            text="لا يرسل أي صوت إلى خوادم خارجية ولا يطلب مفتاح API. يتطلب تنزيل نموذج Moonshine Tiny Arabic محلياً.",
            bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e", justify="right",
        ).pack(fill="x", padx=(0, 22))

        self.engine_detail_frame = make_card(self.body, padx=14, pady=12)
        self.engine_detail_frame.pack(fill="both", expand=True)
        self._refresh_engine_panel()

    def _refresh_engine_panel(self) -> None:
        for w in self.engine_detail_frame.winfo_children():
            w.destroy()

        if self.mode_var.get() == "cloud":
            row = tk.Frame(self.engine_detail_frame, bg=SURFACE)
            row.pack(fill="x", pady=(0, 8))
            tk.Label(row, text="مزوّد الخدمة السحابية:", bg=SURFACE, fg=TEXT, font=FONT_BODY).pack(side="right")
            providers = [("OpenAI", "openai"), ("Groq Whisper", "groq"), ("Azure Speech", "azure")]
            for label, val in providers:
                tk.Radiobutton(
                    row, text=label, variable=self.cloud_provider_var, value=val,
                    command=self._refresh_cloud_fields, bg=SURFACE, fg=TEXT, font=FONT_BODY
                ).pack(side="right", padx=8)

            self.cloud_fields = tk.Frame(self.engine_detail_frame, bg=SURFACE)
            self.cloud_fields.pack(fill="x")
            self._refresh_cloud_fields()
        else:
            if not has_offline_runtime():
                tk.Label(
                    self.engine_detail_frame,
                    text=(
                        "مكتبات الإملاء المحلي (Moonshine Voice وnumpy) غير مضمّنة في إصدار Lite "
                        "لإبقاء حجم التنزيل صغيراً.\n"
                        "لاستخدام الوضع المحلي دون إنترنت، ثبّت إصدار Fusha Dictation Offline، "
                        "أو اختر الإملاء السحابي أعلاه للمتابعة الآن."
                    ),
                    bg=SURFACE, fg=WARN, font=FONT_BODY, justify="right", anchor="e", wraplength=570,
                ).pack(fill="x")
                return

            tk.Label(
                self.engine_detail_frame,
                text="اختر حجم النموذج المحلي (لن يُنزَّل إلا بموافقتك — لا يتطلب مفتاح API):",
                bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e",
            ).pack(fill="x", pady=(0, 6))

            combo_vals = [
                f"{m.id}  —  المساحة ~{m.disk_mb} MB  ({m.notes_ar})"
                for m in MODEL_CATALOG
            ]
            current_idx = next((i for i, m in enumerate(MODEL_CATALOG) if m.id == self.local_model_var.get()), 0)
            cb = ttk.Combobox(self.engine_detail_frame, values=combo_vals, state="readonly", justify="right")
            cb.current(current_idx)
            cb.pack(fill="x", pady=(0, 8))

            def on_model_pick(_evt=None):
                idx = cb.current()
                if 0 <= idx < len(MODEL_CATALOG):
                    self.local_model_var.set(MODEL_CATALOG[idx].id)
                    self._update_cached_label()

            cb.bind("<<ComboboxSelected>>", on_model_pick)
            self.cached_lbl = tk.Label(self.engine_detail_frame, text="", bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e")
            self.cached_lbl.pack(fill="x", pady=(0, 6))
            self._update_cached_label()

            tk.Checkbutton(
                self.engine_detail_frame,
                text="أوافق على تنزيل النموذج المختار عند التشغيل إذا لم يكن موجوداً على جهازي",
                variable=self.allow_dl_var,
                bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e",
            ).pack(fill="x")

    def _update_cached_label(self) -> None:
        if hasattr(self, "cached_lbl") and self.cached_lbl.winfo_exists():
            cached = is_model_cached(self.local_model_var.get(), config.models_dir(self.draft))
            self.cached_lbl.config(
                text="حالة النموذج: متوفر حالياً على الجهاز" if cached else "حالة النموذج: سيُنزَّل عند أول استخدام بعد موافقتك",
                fg=SUCCESS if cached else MUTED,
            )

    def _refresh_cloud_fields(self) -> None:
        for w in self.cloud_fields.winfo_children():
            w.destroy()
        prov = self.cloud_provider_var.get()
        spec = PROVIDER_SPECS[prov]
        tk.Label(self.cloud_fields, text=spec.privacy_note_ar, bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e").pack(fill="x", pady=(0, 8))

        show_char = "" if self.show_key_var.get() else "•"
        key_row = tk.Frame(self.cloud_fields, bg=SURFACE)
        key_row.pack(fill="x", pady=3)
        tk.Label(key_row, text="مفتاح API:", bg=SURFACE, fg=TEXT, font=FONT_BODY, width=14, anchor="e").pack(side="right")

        key_var = {"openai": self.openai_key_var, "groq": self.groq_key_var, "azure": self.azure_key_var}[prov]
        entry = tk.Entry(key_row, textvariable=key_var, show=show_char, font=FONT_MONO)
        entry.pack(side="right", fill="x", expand=True, padx=(8, 6))

        if prov == "azure":
            reg_row = tk.Frame(self.cloud_fields, bg=SURFACE)
            reg_row.pack(fill="x", pady=3)
            tk.Label(reg_row, text="المنطقة (Region):", bg=SURFACE, fg=TEXT, font=FONT_BODY, width=14, anchor="e").pack(side="right")
            tk.Entry(reg_row, textvariable=self.azure_region_var, font=FONT_MONO).pack(side="right", fill="x", expand=True, padx=(8, 6))

        ctrl_row = tk.Frame(self.cloud_fields, bg=SURFACE)
        ctrl_row.pack(fill="x", pady=(6, 0))
        tk.Checkbutton(
            ctrl_row, text="إظهار المفتاح", variable=self.show_key_var,
            command=self._refresh_cloud_fields, bg=SURFACE, fg=MUTED, font=FONT_SMALL,
        ).pack(side="right")
        tk.Label(
            ctrl_row,
            text="يُحفظ المفتاح في Windows Credential Manager ولا يُخزَّن في ملفات الإعدادات.",
            bg=SURFACE, fg=MUTED, font=FONT_SMALL,
        ).pack(side="left")

    # ------------------------------------------------------------ المرحلة 3: الميكروفون
    def _build_step_mic(self) -> None:
        self.header_title.config(text="إعداد واختبار الميكروفون")
        card = make_card(self.body)
        card.pack(fill="both", expand=True)

        self._devices = list_input_devices()
        if not self._devices:
            tk.Label(
                card,
                text=(
                    "لم يُكتشف أي ميكروفون متصل!\n\n"
                    "تأكد من توصيل الميكروفون ومن السماح لتطبيقات سطح المكتب بالوصول إليه:\n"
                    "إعدادات Windows ← الخصوصية والأمان ← الميكروفون."
                ),
                bg=SURFACE, fg=DANGER, font=FONT_BODY, justify="right", anchor="e", wraplength=570,
            ).pack(fill="x", pady=12)
            tk.Button(card, text="إعادة فحص الأجهزة", command=self._render_step, bg=PRIMARY, fg="white", relief="flat", padx=14, pady=6).pack(anchor="e")
            return

        tk.Label(card, text="اختر جهاز الإدخال الصوتي:", bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e").pack(fill="x", pady=(0, 6))
        labels = [d.name for d in self._devices]
        cb = ttk.Combobox(card, values=labels, textvariable=self.mic_choice_var, state="readonly", justify="right")
        cur = self.draft["audio"].get("input_device")
        sel_idx = 0
        for i, d in enumerate(self._devices):
            if cur is not None and (d.index == cur or str(cur).lower() in d.name.lower()):
                sel_idx = i
                break
        cb.current(sel_idx)
        cb.pack(fill="x", pady=(0, 14))

        def on_pick(_evt=None):
            idx = cb.current()
            if 0 <= idx < len(self._devices):
                self.draft["audio"]["input_device"] = self._devices[idx].index

        cb.bind("<<ComboboxSelected>>", on_pick)
        on_pick()

        tk.Label(card, text="مستوى الصوت المباشر:", bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e").pack(fill="x")
        self.mic_meter = ttk.Progressbar(card, maximum=100, mode="determinate")
        self.mic_meter.pack(fill="x", pady=(6, 10))

        self.mic_status_lbl = tk.Label(card, textvariable=self.mic_status_var, bg=SURFACE, fg=MUTED, font=FONT_BODY, anchor="e", justify="right", wraplength=570)
        self.mic_status_lbl.pack(fill="x", pady=(0, 12))

        btn_row = tk.Frame(card, bg=SURFACE)
        btn_row.pack(fill="x")
        self.mic_btn = tk.Button(
            btn_row, text="اختبار الميكروفون (3 ثوانٍ)", command=self._run_mic_test,
            bg=PRIMARY, fg="white", relief="flat", font=FONT_BODY, padx=16, pady=6, cursor="hand2",
        )
        self.mic_btn.pack(side="right")

    def _run_mic_test(self) -> None:
        if self._mic_testing:
            return
        self._mic_testing = True
        self.mic_btn.config(state="disabled", text="جاري الاستماع… تحدث الآن")
        self.mic_status_var.set("تحدث بصوتك المعتاد لمدة 3 ثوانٍ…")
        self.mic_meter["value"] = 0

        peak_rms = [0.0]

        def on_level(val: float):
            peak_rms[0] = max(peak_rms[0], val)
            pct = min(100, int(val * 900))
            if self.win.winfo_exists():
                self.win.after(0, lambda p=pct: self.mic_meter.configure(value=p) if self.mic_meter.winfo_exists() else None)

        rec = Recorder(16000, self.draft["audio"].get("input_device"), on_level=on_level)
        self._mic_recorder = rec

        def worker():
            import time
            try:
                rec.start()
                time.sleep(3.0)
                buf = rec.stop()
                avg_r = rms(buf)
                pk = peak_rms[0]
            except RecorderError as exc:
                self.win.after(0, lambda m=str(exc): self._finish_mic_test(False, m))
                return
            except Exception as exc:
                self.win.after(0, lambda m=f"فشل الاختبار: {exc}": self._finish_mic_test(False, m))
                return
            finally:
                self._mic_recorder = None

            if pk < 0.002 and avg_r < 0.001:
                msg = "لم يُلتقط صوت واضح. تأكد من عدم كتم الميكروفون أو قرّبه قليلاً، ثم أعد الاختبار."
                self.win.after(0, lambda: self._finish_mic_test(False, msg))
            else:
                msg = f"الميكروفون يعمل بشكل جيد (الذروة: {pk:.3f}). يمكنك المتابعة أو إعادة الاختبار."
                self.win.after(0, lambda: self._finish_mic_test(True, msg))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_mic_test(self, ok: bool, msg: str) -> None:
        self._mic_testing = False
        if not self.win.winfo_exists():
            return
        self.mic_meter["value"] = 0
        self.mic_status_var.set(msg)
        if hasattr(self, "mic_status_lbl") and self.mic_status_lbl.winfo_exists():
            self.mic_status_lbl.config(fg=SUCCESS if ok else WARN)
        if hasattr(self, "mic_btn") and self.mic_btn.winfo_exists():
            self.mic_btn.config(state="normal", text="إعادة اختبار الميكروفون")

    # ------------------------------------------------------------ المرحلة 4: الاختصار
    def _build_step_hotkey(self) -> None:
        self.header_title.config(text="إعداد اختصار لوحة المفاتيح العالمي")
        card = make_card(self.body)
        card.pack(fill="both", expand=True)

        tk.Label(
            card,
            text="اضغط هذا الاختصار في أي تطبيق لبدء الإملاء الصوتي أو إيقافه:",
            bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e",
        ).pack(fill="x", pady=(0, 8))

        row = tk.Frame(card, bg=SURFACE)
        row.pack(fill="x", pady=(0, 10))
        cb = ttk.Combobox(row, values=PRESET_HOTKEYS, textvariable=self.hotkey_var, font=FONT_MONO)
        cb.pack(side="right", fill="x", expand=True, padx=(8, 0))
        tk.Button(
            row, text="فحص التعارض", command=self._check_hotkey_now,
            bg=PRIMARY, fg="white", relief="flat", font=FONT_BODY, padx=14, pady=4, cursor="hand2",
        ).pack(side="right")

        self.hotkey_lbl = tk.Label(card, textvariable=self.hotkey_status_var, bg=SURFACE, fg=MUTED, font=FONT_BODY, anchor="e", justify="right")
        self.hotkey_lbl.pack(fill="x", pady=(4, 12))
        self._check_hotkey_now()

        tk.Label(
            card,
            text="أمثلة صالحة: ctrl+alt+space · ctrl+shift+d · alt+space · ctrl+alt+f9",
            bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e",
        ).pack(fill="x")

    def _check_hotkey_now(self) -> bool:
        spec = self.hotkey_var.get().strip().lower()
        current_active = self.c._hotkey.spec if (self.c._hotkey and self.c._hotkey.registered) else None
        ok, msg = test_hotkey_available(spec, current_active)
        self.hotkey_status_var.set(f"{format_hotkey(spec)} — {msg}" if ok else f"تعذر استخدام الاختصار: {msg}")
        if hasattr(self, "hotkey_lbl") and self.hotkey_lbl.winfo_exists():
            self.hotkey_lbl.config(fg=SUCCESS if ok else DANGER)
        return ok

    # ------------------------------------------------------------ المرحلة 5: اختبار الإملاء
    def _build_step_dictation_test(self) -> None:
        self.header_title.config(text="تجربة الإملاء الصوتي")
        card = make_card(self.body)
        card.pack(fill="both", expand=True)

        tk.Label(card, textvariable=self.test_status_var, bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e", justify="right", wraplength=570).pack(fill="x", pady=(0, 10))

        btn_row = tk.Frame(card, bg=SURFACE)
        btn_row.pack(fill="x", pady=(0, 10))
        self.dict_btn = tk.Button(
            btn_row, text="بدء اختبار الإملاء (حتى 5 ثوانٍ)", command=self._toggle_dictation_test,
            bg=PRIMARY, fg="white", relief="flat", font=FONT_BODY, padx=16, pady=6, cursor="hand2",
        )
        self.dict_btn.pack(side="right")

        self.dict_out = tk.Text(card, height=6, wrap="word", font=("Segoe UI", 12), bg=SURFACE_ALT, relief="flat", padx=12, pady=10)
        self.dict_out.tag_configure("rtl", justify="right")
        self.dict_out.pack(fill="both", expand=True)
        self.dict_out.config(state="disabled")

    def _toggle_dictation_test(self) -> None:
        if self._dict_testing:
            self._stop_dictation_test()
            return
        self._apply_draft_from_inputs(save_secrets=True)
        self._dict_testing = True
        self.dict_btn.config(text="إيقاف وتفريغ الصوت الآن", bg=DANGER)
        self.test_status_var.set("جاري الاستماع… قل جملة عربية واضحة ثم اضغط إيقاف (أو انتظر 5 ثوانٍ).")

        rec = Recorder(16000, self.draft["audio"].get("input_device"))
        self._dict_recorder = rec
        try:
            rec.start()
        except RecorderError as exc:
            self._dict_testing = False
            self._dict_recorder = None
            self.dict_btn.config(text="إعادة المحاولة", bg=PRIMARY)
            self.test_status_var.set(str(exc))
            return

        def auto_stop():
            if self._dict_testing:
                self._stop_dictation_test()

        self.win.after(5000, auto_stop)

    def _stop_dictation_test(self) -> None:
        if not self._dict_testing:
            return
        self._dict_testing = False
        rec, self._dict_recorder = self._dict_recorder, None
        if hasattr(self, "dict_btn") and self.dict_btn.winfo_exists():
            self.dict_btn.config(state="disabled", text="جاري التحويل…", bg=WARN)
        self.test_status_var.set("جاري تحويل الصوت إلى نص عربي…")

        def worker():
            try:
                audio = rec.stop() if rec else None
                if audio is None or duration_seconds(audio, 16000) < 0.4:
                    raise TranscriptionError("التسجيل قصير جداً، حاول التحدث لمدة أطول قليلاً.")
                if rms(audio) < float(self.draft["audio"]["silence_rms"]):
                    raise TranscriptionError("لم يُلتقط صوت كافٍ، تحقق من الميكروفون.")
                engine = create_engine(self.draft, config.models_dir(self.draft))
                raw = engine.transcribe(audio, 16000)
                text = postprocess.process(raw, self.draft["postprocess"])
                if not text:
                    raise TranscriptionError("لم يُتعرف على كلام واضح. أعد المحاولة.")
                self.win.after(0, lambda t=text: self._show_dictation_result(True, t))
            except Exception as exc:
                self.win.after(0, lambda m=str(exc): self._show_dictation_result(False, m))

        threading.Thread(target=worker, daemon=True).start()

    def _show_dictation_result(self, ok: bool, msg: str) -> None:
        if not self.win.winfo_exists():
            return
        self.dict_btn.config(state="normal", text="إعادة المحاولة", bg=PRIMARY)
        if ok:
            self.test_status_var.set("تم التعرف بنجاح! يمكنك المتابعة للخطوة الأخيرة أو إعادة المحاولة.")
            self.dict_out.config(state="normal")
            self.dict_out.delete("1.0", "end")
            self.dict_out.insert("end", msg, "rtl")
            self.dict_out.config(state="disabled")
        else:
            self.test_status_var.set(f"تعذر الاختبار: {msg} (يمكنك إعادة المحاولة أو إكمال الإعداد وتجربته لاحقاً).")

    # ------------------------------------------------------------ المرحلة 6: الإنهاء
    def _build_step_finish(self) -> None:
        self.header_title.config(text="اكتمل الإعداد الأولي")
        self._apply_draft_from_inputs(save_secrets=False)
        card = make_card(self.body)
        card.pack(fill="both", expand=True)

        prov = PROVIDER_SPECS[self.draft["engine"]]
        mic_name = "ميكروفون النظام الافتراضي"
        dev_val = self.draft["audio"].get("input_device")
        for d in self._devices or list_input_devices():
            if d.index == dev_val:
                mic_name = d.name
                break

        summary = (
            f"• المحرك المختار: {prov.label_ar}\n"
            f"• الخصوصية: {prov.privacy_note_ar}\n"
            f"• الميكروفون: {mic_name}\n"
            f"• اختصار الإملاء: {format_hotkey(self.draft['hotkey'])}\n"
        )
        if self.draft["engine"] == "local":
            summary += f"• النموذج المحلي: {self.draft['local']['model_size']}\n"

        tk.Label(card, text="ملخص إعداداتك:", bg=SURFACE, fg=PRIMARY, font=FONT_SUBTITLE, anchor="e").pack(fill="x", pady=(0, 8))
        tk.Label(card, text=summary, bg=SURFACE, fg=TEXT, font=FONT_BODY, justify="right", anchor="e", wraplength=570).pack(fill="x", pady=(0, 12))

        tk.Checkbutton(
            card,
            text="تشغيل صوت الفصحى تلقائياً عند بدء تشغيل Windows",
            variable=self.autostart_var,
            bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e",
        ).pack(fill="x", pady=(4, 8))

        tk.Label(
            card,
            text="يمكنك إعادة فتح هذا المعالج في أي وقت من الإعدادات أو من قائمة أيقونة شريط المهام.",
            bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e",
        ).pack(fill="x")

    # ------------------------------------------------------------ التنقل والحفظ
    def _apply_draft_from_inputs(self, save_secrets: bool) -> None:
        if self.mode_var.get() == "offline":
            self.draft["engine"] = "local"
            self.draft["local"]["model_size"] = self.local_model_var.get()
            self.draft["local"]["allow_model_download"] = bool(self.allow_dl_var.get())
        else:
            self.draft["engine"] = self.cloud_provider_var.get()

        self.draft["hotkey"] = self.hotkey_var.get().strip().lower() or "ctrl+alt+space"
        self.draft["startup"]["launch_on_boot"] = bool(self.autostart_var.get())

        if save_secrets:
            if self.openai_key_var.get().strip():
                credentials.set_secret("OPENAI_API_KEY", self.openai_key_var.get(), "OPENAI_API_KEY")
            if self.groq_key_var.get().strip():
                credentials.set_secret("GROQ_API_KEY", self.groq_key_var.get(), "GROQ_API_KEY")
            if self.azure_key_var.get().strip():
                credentials.set_secret("AZURE_SPEECH_KEY", self.azure_key_var.get(), "AZURE_SPEECH_KEY")
            if self.azure_region_var.get().strip():
                credentials.set_secret("AZURE_SPEECH_REGION", self.azure_region_var.get(), "AZURE_SPEECH_REGION")

    def _validate_current_step(self) -> bool:
        if self.step == 1:
            if self.mode_var.get() == "offline" and not has_offline_runtime():
                messagebox.showwarning(APP_NAME_AR, "إصدار Lite لا يتضمن المحرك المحلي. اختر الإملاء السحابي للمتابعة.", parent=self.win)
                return False
            if self.mode_var.get() == "cloud":
                prov = self.cloud_provider_var.get()
                if prov == "openai" and not self.openai_key_var.get().strip():
                    if not messagebox.askyesno(APP_NAME_AR, "لم تُدخل مفتاح OpenAI بعد. هل تريد المتابعة وإضافته لاحقاً؟", parent=self.win):
                        return False
                if prov == "groq" and not self.groq_key_var.get().strip():
                    if not messagebox.askyesno(APP_NAME_AR, "لم تُدخل مفتاح Groq بعد. هل تريد المتابعة وإضافته لاحقاً؟", parent=self.win):
                        return False
                if prov == "azure" and (not self.azure_key_var.get().strip() or not self.azure_region_var.get().strip()):
                    if not messagebox.askyesno(APP_NAME_AR, "بيانات Azure غير مكتملة. هل تريد المتابعة وإضافتها لاحقاً؟", parent=self.win):
                        return False
        elif self.step == 3:
            if not self._check_hotkey_now():
                messagebox.showerror(APP_NAME_AR, "اختر اختصاراً صالحاً غير مستخدم في برنامج آخر.", parent=self.win)
                return False
        return True

    def _next(self) -> None:
        if not self._validate_current_step():
            return
        if self.step < self.TOTAL_STEPS - 1:
            self.step += 1
            self._render_step()
            return

        self._stop_active_tests()
        self._unbind_mousewheel()
        self._apply_draft_from_inputs(save_secrets=True)
        self.draft["setup_completed"] = True
        config.save_config(self.draft)
        autostart.set_autostart(bool(self.draft["startup"]["launch_on_boot"]))
        self.win.destroy()
        self.on_complete(self.draft)

    def _back(self) -> None:
        if self.step > 0:
            self.step -= 1
            self._render_step()

    def _on_cancel(self) -> None:
        self._stop_active_tests()
        self._unbind_mousewheel()
        self.win.destroy()
