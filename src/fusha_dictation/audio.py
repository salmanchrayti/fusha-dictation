"""تسجيل الميكروفون (sounddevice أو Win32 winmm المدمج) وأدوات الصوت الأساسية.

يدعم العمل بنظامين:
- sounddevice (عند توفره مع numpy، مثل إصدار Offline).
- Win32 WaveIn (winmm.dll المدمج في Windows بلا أي اعتمادات خارجية، مناسب لإصدار Lite).
"""
from __future__ import annotations

import array
import ctypes
import io
import logging
import math
import sys
import threading
import time
import wave
from ctypes import wintypes
from dataclasses import dataclass
from typing import Any, Callable

try:
    import numpy as np  # type: ignore
except ImportError:  # pragma: no cover - متاح في بيئة Lite بلا numpy
    np = None  # type: ignore

log = logging.getLogger(__name__)

WAVE_MAPPER = 0xFFFFFFFF
CALLBACK_EVENT = 0x00050000
WAVE_FORMAT_PCM = 1
WHDR_DONE = 0x00000001
WAIT_OBJECT_0 = 0x00000000


class RecorderError(Exception):
    """خطأ في الوصول إلى الميكروفون أو تشغيله."""


@dataclass(frozen=True)
class AudioDevice:
    index: int | None  # None = الافتراضي في النظام
    name: str
    channels: int = 1
    is_default: bool = False


def _has_numpy_array(audio: Any) -> bool:
    return np is not None and isinstance(audio, np.ndarray)


def sample_count(audio: Any) -> int:
    if audio is None:
        return 0
    if isinstance(audio, (bytes, bytearray, memoryview)):
        return len(audio) // 2
    return len(audio)


def duration_seconds(audio: Any, samplerate: int) -> float:
    if samplerate <= 0:
        return 0.0
    return sample_count(audio) / float(samplerate)


def rms(audio: Any) -> float:
    """يحسب الجذر التربيعي لمتوسط المربعات لمصفوفة float32 أو PCM16 (array('h') / bytes)."""
    if audio is None:
        return 0.0
    if _has_numpy_array(audio):
        if audio.size == 0:
            return 0.0
        if audio.dtype.kind in ("i", "u"):
            scaled = audio.astype(np.float64) / 32768.0
            return float(np.sqrt(np.mean(np.square(scaled))))
        return float(np.sqrt(np.mean(np.square(audio, dtype=np.float64))))
    if isinstance(audio, (bytes, bytearray, memoryview)):
        arr = array.array("h")
        arr.frombytes(audio)
        audio = arr
    n = len(audio)
    if n == 0:
        return 0.0
    if isinstance(audio, array.array) and audio.typecode == "h":
        total = sum((x / 32768.0) ** 2 for x in audio)
        return math.sqrt(total / n)
    total = sum(float(x) ** 2 for x in audio)
    return math.sqrt(total / n)


def to_pcm16_bytes(audio: Any) -> bytes:
    """يحوّل الصوت إلى بايتات PCM16 أحادية."""
    if audio is None:
        return b""
    if isinstance(audio, (bytes, bytearray)):
        return bytes(audio)
    if isinstance(audio, array.array) and audio.typecode == "h":
        if sys.byteorder != "little":
            copied = array.array("h", audio)
            copied.byteswap()
            return copied.tobytes()
        return audio.tobytes()
    if _has_numpy_array(audio):
        if audio.dtype == np.int16:
            return audio.astype("<i2").tobytes()
        pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
        return pcm.tobytes()
    arr = array.array("h", (max(-32768, min(32767, int(round(float(x) * 32767)))) for x in audio))
    if sys.byteorder != "little":
        arr.byteswap()
    return arr.tobytes()


def to_float32_numpy(audio: Any):
    """يحوّل الصوت إلى numpy float32 لاستخدامه في محرك Moonshine المحلي ومعالجة الصوت."""
    if np is None:
        raise RuntimeError("مكتبة numpy غير مثبتة.")
    if isinstance(audio, np.ndarray):
        if audio.dtype == np.float32:
            return audio
        if audio.dtype == np.int16:
            return audio.astype(np.float32) / 32768.0
        return audio.astype(np.float32)
    if isinstance(audio, (bytes, bytearray, memoryview)):
        return np.frombuffer(audio, dtype="<i2").astype(np.float32) / 32768.0
    if isinstance(audio, array.array) and audio.typecode == "h":
        return np.asarray(audio, dtype=np.float32) / 32768.0
    return np.asarray(list(audio), dtype=np.float32)


def to_wav_bytes(audio: Any, samplerate: int) -> bytes:
    """يحوّل الصوت إلى ملف WAV (PCM16 أحادي) في الذاكرة فقط."""
    pcm_bytes = to_pcm16_bytes(audio)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(samplerate)
        w.writeframes(pcm_bytes)
    return buf.getvalue()


def slice_audio(audio: Any, start_sample: int, end_sample: int) -> Any:
    """يقتطع شريحة من الصوت مع الحفاظ على نوع التمثيل الأصلي."""
    if isinstance(audio, (bytes, bytearray)):
        return audio[start_sample * 2:end_sample * 2]
    return audio[start_sample:end_sample]


def load_wav_16k(path: str):
    """يقرأ ملف WAV (PCM16) ويحوّله إلى أحادي 16kHz — لاختبار المحرك من سطر الأوامر."""
    with wave.open(path, "rb") as w:
        if w.getsampwidth() != 2:
            raise ValueError("يُدعم WAV بصيغة PCM 16-bit فقط (حوّله بـ ffmpeg).")
        sr, ch = w.getframerate(), w.getnchannels()
        raw = w.readframes(w.getnframes())
    if np is not None:
        data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        if ch > 1:
            data = data.reshape(-1, ch).mean(axis=1)
        if sr != 16000:
            n = int(len(data) * 16000 / sr)
            if n > 0:
                data = np.interp(np.linspace(0, len(data) - 1, n), np.arange(len(data)), data).astype(np.float32)
        return data

    # مسار بديل بلا numpy
    samples = array.array("h")
    samples.frombytes(raw)
    if sys.byteorder != "little":
        samples.byteswap()
    if ch > 1:
        mono = array.array("h", (int(sum(samples[i:i + ch]) / ch) for i in range(0, len(samples), ch)))
        samples = mono
    if sr != 16000 and len(samples) > 0:
        out_len = max(1, int(len(samples) * 16000 / sr))
        resampled = array.array("h")
        ratio = (len(samples) - 1) / max(1, out_len - 1)
        for i in range(out_len):
            idx = min(len(samples) - 1, int(round(i * ratio)))
            resampled.append(samples[idx])
        return resampled
    return samples


# ---------------------------------------------------------------- أجهزة الصوت
def _winmm_list_devices() -> list[AudioDevice]:
    if sys.platform != "win32":
        return []
    try:
        winmm = ctypes.WinDLL("winmm")
        count = int(winmm.waveInGetNumDevs())
        if count <= 0:
            return []

        class WAVEINCAPSW(ctypes.Structure):
            _fields_ = [
                ("wMid", wintypes.WORD),
                ("wPid", wintypes.WORD),
                ("vDriverVersion", wintypes.UINT),
                ("szPname", wintypes.WCHAR * 32),
                ("dwFormats", wintypes.DWORD),
                ("wChannels", wintypes.WORD),
                ("wReserved1", wintypes.WORD),
            ]

        devices: list[AudioDevice] = [AudioDevice(index=None, name="ميكروفون النظام الافتراضي", channels=1, is_default=True)]
        caps = WAVEINCAPSW()
        for idx in range(count):
            res = winmm.waveInGetDevCapsW(idx, ctypes.byref(caps), ctypes.sizeof(caps))
            if res == 0:
                devices.append(
                    AudioDevice(
                        index=idx,
                        name=caps.szPname.strip() or f"جهاز إدخال #{idx}",
                        channels=max(1, int(caps.wChannels or 1)),
                        is_default=(idx == 0),
                    )
                )
        return devices
    except Exception:
        log.debug("فشل استعلام أجهزة الصوت عبر winmm", exc_info=True)
        return []


def list_input_devices() -> list[AudioDevice]:
    """يعيد قائمة أجهزة الإدخال الصوتي المتاحة على الجهاز."""
    try:
        import sounddevice as sd  # type: ignore

        raw_devs = sd.query_devices()
        default_in = None
        try:
            default_in = sd.default.device[0]
        except Exception:
            pass
        devices: list[AudioDevice] = [AudioDevice(index=None, name="ميكروفون النظام الافتراضي", channels=1, is_default=True)]
        for idx, dev in enumerate(raw_devs):
            if int(dev.get("max_input_channels", 0)) > 0:
                devices.append(
                    AudioDevice(
                        index=idx,
                        name=str(dev.get("name", f"جهاز #{idx}")),
                        channels=int(dev.get("max_input_channels", 1)),
                        is_default=(idx == default_in),
                    )
                )
        return devices
    except Exception:
        return _winmm_list_devices()


def find_device_position(devices: list[AudioDevice], current: int | str | None) -> int:
    """يعيد موضع الجهاز المحدد دون مطابقة أرقام داخل أسماء الأجهزة."""
    if not devices:
        return 0
    if isinstance(current, int) and not isinstance(current, bool):
        for position, device in enumerate(devices):
            if device.index == current:
                return position
        return 0
    if isinstance(current, str):
        value = current.strip()
        if value.isdigit():
            for position, device in enumerate(devices):
                if device.index == int(value):
                    return position
            return 0
        if value:
            folded = value.casefold()
            for position, device in enumerate(devices):
                if device.name.casefold() == folded:
                    return position
    return 0


def resolve_device_index(device: int | str | None, devices: list[AudioDevice] | None = None) -> int | None:
    """يحوّل اسم الجهاز أو رقمه إلى رقم الجهاز الفعلي، أو None للافتراضي."""
    if device is None or device == "":
        return None
    if isinstance(device, int):
        return device
    if isinstance(device, str):
        s = device.strip()
        if s.isdigit():
            return int(s)
        devs = devices if devices is not None else list_input_devices()
        low = s.lower()
        for d in devs:
            if d.index is not None and low in d.name.lower():
                return d.index
    return None


# ---------------------------------------------------------------- Win32 WaveIn
class _WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", wintypes.WORD),
        ("nChannels", wintypes.WORD),
        ("nSamplesPerSec", wintypes.DWORD),
        ("nAvgBytesPerSec", wintypes.DWORD),
        ("nBlockAlign", wintypes.WORD),
        ("wBitsPerSample", wintypes.WORD),
        ("cbSize", wintypes.WORD),
    ]


class _WAVEHDR(ctypes.Structure):
    _fields_ = [
        ("lpData", ctypes.c_char_p),
        ("dwBufferLength", wintypes.DWORD),
        ("dwBytesRecorded", wintypes.DWORD),
        ("dwUser", ctypes.c_size_t),
        ("dwFlags", wintypes.DWORD),
        ("dwLoops", wintypes.DWORD),
        ("lpNext", ctypes.c_void_p),
        ("reserved", ctypes.c_size_t),
    ]


def completed_wave_buffer_chunks(buffers, start_index: int = 0) -> list[bytes]:
    """Return completed PCM payloads in cyclic capture order, excluding empty buffers."""
    if not buffers:
        return []
    count = len(buffers)
    chunks = []
    for offset in range(count):
        _index = (start_index + offset) % count
        header, raw_buffer = buffers[_index]
        if header.dwFlags & WHDR_DONE:
            length = int(header.dwBytesRecorded)
            if length > 0:
                chunks.append(raw_buffer.raw[:length])
    return chunks


class _WinMMRecorderBackend:
    """مسجل صوتي خفيف مبني على winmm.dll دون أي مكتبات خارجية."""

    def __init__(
        self,
        samplerate: int,
        device: int | str | None,
        on_chunk: Callable[[bytes, float], None],
        on_error: Callable[[str], None] | None,
    ):
        self.samplerate = samplerate
        self.device = device
        self._on_chunk = on_chunk
        self._on_error = on_error
        self._winmm = ctypes.WinDLL("winmm")
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._hwi = wintypes.HANDLE()
        self._event = None
        self._stop_evt = threading.Event()
        self._thread: threading.Thread | None = None
        self._buffers: list[tuple[_WAVEHDR, ctypes.Array]] = []
        self._next_buffer_index = 0
        self._closed = False

    def start(self) -> None:
        if sys.platform != "win32":
            raise RecorderError("تسجيل WinMM مدعوم على Windows فقط.")
        devs = _winmm_list_devices()
        if not devs:
            raise RecorderError("لم يُعثر على أي ميكروفون متصل بالنظام.")

        dev_id = resolve_device_index(self.device, devs)
        if dev_id is None:
            dev_id = WAVE_MAPPER

        wfx = _WAVEFORMATEX(
            wFormatTag=WAVE_FORMAT_PCM,
            nChannels=1,
            nSamplesPerSec=self.samplerate,
            nAvgBytesPerSec=self.samplerate * 2,
            nBlockAlign=2,
            wBitsPerSample=16,
            cbSize=0,
        )
        self._event = self._kernel32.CreateEventW(None, False, False, None)
        if not self._event:
            raise RecorderError("تعذر تهيئة حدث التسجيل في Windows.")

        res = self._winmm.waveInOpen(
            ctypes.byref(self._hwi),
            dev_id,
            ctypes.byref(wfx),
            self._event,
            0,
            CALLBACK_EVENT,
        )
        if res != 0:
            self._cleanup_handles()
            raise RecorderError(
                "تعذر فتح الميكروفون. تأكد من توصيل الميكروفون وتفعيل صلاحيات الميكروفون "
                "لتطبيقات سطح المكتب في إعدادات Windows."
            )

        chunk_bytes = max(1600, (self.samplerate // 10) * 2)  # ~100ms لكل مخزن مؤقت
        try:
            for _ in range(4):
                raw_buf = ctypes.create_string_buffer(chunk_bytes)
                hdr = _WAVEHDR(
                    lpData=ctypes.cast(raw_buf, ctypes.c_char_p),
                    dwBufferLength=chunk_bytes,
                    dwBytesRecorded=0,
                    dwUser=0,
                    dwFlags=0,
                    dwLoops=0,
                    lpNext=None,
                    reserved=0,
                )
                r1 = self._winmm.waveInPrepareHeader(self._hwi, ctypes.byref(hdr), ctypes.sizeof(hdr))
                r2 = self._winmm.waveInAddBuffer(self._hwi, ctypes.byref(hdr), ctypes.sizeof(hdr))
                if r1 != 0 or r2 != 0:
                    raise RecorderError("تعذر تهيئة مخزن الصوت المؤقت.")
                self._buffers.append((hdr, raw_buf))

            if self._winmm.waveInStart(self._hwi) != 0:
                raise RecorderError("تعذر بدء التقاط الصوت من الميكروفون.")
        except Exception:
            self.stop()
            raise

        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._loop, name="winmm-rec", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        last_audio = time.monotonic()
        while not self._stop_evt.is_set():
            self._kernel32.WaitForSingleObject(self._event, 150)
            if self._stop_evt.is_set():
                break
            got_any = False
            count = len(self._buffers)
            start_index = self._next_buffer_index
            for offset in range(count):
                index = (start_index + offset) % count
                hdr, raw_buf = self._buffers[index]
                if hdr.dwFlags & WHDR_DONE:
                    got_any = True
                    last_audio = time.monotonic()
                    nbytes = int(hdr.dwBytesRecorded)
                    if nbytes > 0:
                        data = raw_buf.raw[:nbytes]
                        self._on_chunk(data, rms(data))
                    hdr.dwFlags &= ~WHDR_DONE
                    hdr.dwBytesRecorded = 0
                    self._next_buffer_index = (index + 1) % count
                    if not self._stop_evt.is_set():
                        err = self._winmm.waveInAddBuffer(self._hwi, ctypes.byref(hdr), ctypes.sizeof(hdr))
                        if err != 0 and not self._stop_evt.is_set():
                            log.error("انقطع تدفق الميكروفون (err=%s)", err)
                            if self._on_error:
                                self._on_error("انقطع الاتصال بالميكروفون أثناء التسجيل.")
                            return
            if not got_any and (time.monotonic() - last_audio) > 3.0:
                log.warning("لم تصل بيانات من الميكروفون لأكثر من 3 ثوانٍ")
                if self._on_error:
                    self._on_error("توقف الميكروفون عن إرسال الصوت. تحقق من توصيله.")
                return

    def stop(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._stop_evt.set()
        if self._event:
            self._kernel32.SetEvent(self._event)
        if self._hwi:
            try:
                self._winmm.waveInReset(self._hwi)
            except Exception:
                pass
        if self._thread is threading.current_thread():
            # Recorder errors are reported from the worker itself. Defer cleanup
            # to another thread so we never join ourselves or free live headers.
            threading.Thread(target=self._finalize_stop, name="winmm-cleanup", daemon=True).start()
            return
        self._finalize_stop()

    def _finalize_stop(self) -> None:
        if self._thread and self._thread.is_alive() and self._thread is not threading.current_thread():
            # Join fully before touching headers so the worker cannot race with
            # the final buffer drain.
            self._thread.join()
        # waveInReset marks every queued header WHDR_DONE. Drain the remaining
        # non-empty buffers before unpreparing them, in cyclic capture order.
        for data in completed_wave_buffer_chunks(self._buffers, self._next_buffer_index):
            self._on_chunk(data, rms(data))
        self._cleanup_handles()

    def _cleanup_handles(self) -> None:
        if self._hwi:
            for hdr, _ in self._buffers:
                try:
                    self._winmm.waveInUnprepareHeader(self._hwi, ctypes.byref(hdr), ctypes.sizeof(hdr))
                except Exception:
                    pass
            try:
                self._winmm.waveInClose(self._hwi)
            except Exception:
                pass
            self._hwi = wintypes.HANDLE()
        self._buffers.clear()
        if self._event:
            try:
                self._kernel32.CloseHandle(self._event)
            except Exception:
                pass
            self._event = None


# ---------------------------------------------------------------- الواجهة الموحدة Recorder
class Recorder:
    """تسجيل أحادي القناة بتردد 16kHz إلى الذاكرة فقط مع مراقبة المستوى وانقطاع الجهاز."""

    def __init__(
        self,
        samplerate: int = 16000,
        device=None,
        max_buffer_seconds: float = 360.0,
        on_level: Callable[[float], None] | None = None,
        on_error: Callable[[str], None] | None = None,
    ):
        self.samplerate = samplerate
        self.device = device
        self.max_buffer_bytes = int(max(10.0, max_buffer_seconds) * samplerate * 2)
        self._on_level = on_level
        self._on_error = on_error
        self._lock = threading.RLock()
        self._chunks_lock = threading.Lock()
        self._chunks: list[Any] = []
        self._total_bytes = 0
        self._sd_stream = None
        self._winmm_backend: _WinMMRecorderBackend | None = None
        self._active = False
        self._backend_used = ""

    @property
    def active(self) -> bool:
        return self._active

    def start(self) -> None:
        with self._lock:
            if self._active:
                return
            self._chunks = []
            self._total_bytes = 0

            # استخدام sounddevice إن كان مثبتاً مع numpy، وإلا الاعتماد على WinMM المدمج
            sd_mod = None
            if np is not None:
                try:
                    import sounddevice as sd_mod  # type: ignore
                except Exception:
                    sd_mod = None

            if sd_mod is not None:
                try:
                    self._start_sounddevice(sd_mod)
                    self._active = True
                    self._backend_used = "sounddevice"
                    return
                except RecorderError:
                    raise
                except Exception as exc:
                    log.debug("فشل sounddevice (%s)؛ محاولة WinMM…", exc)

            backend = _WinMMRecorderBackend(
                self.samplerate,
                self.device,
                on_chunk=self._append_pcm16_chunk,
                on_error=self._handle_stream_error,
            )
            backend.start()
            self._winmm_backend = backend
            self._backend_used = "winmm"
            self._active = True

    def _start_sounddevice(self, sd) -> None:
        dev = resolve_device_index(self.device)
        try:
            self._sd_stream = sd.InputStream(
                samplerate=self.samplerate,
                channels=1,
                dtype="float32",
                device=dev,
                callback=self._sd_callback,
            )
            self._sd_stream.start()
        except Exception as exc:
            stream, self._sd_stream = self._sd_stream, None
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    log.debug("تعذر إغلاق تدفق الميكروفون بعد فشل البدء", exc_info=True)
            raise RecorderError(
                "تعذر فتح الميكروفون. تأكد من توصيل الميكروفون وتفعيل صلاحيات الميكروفون "
                "للتطبيقات المكتبية في إعدادات Windows."
            ) from exc

    def _sd_callback(self, indata, frames, time_info, status) -> None:
        if status:
            log.debug("حالة الصوت: %s", status)
            if getattr(status, "input_overflow", False) or getattr(status, "priming_output", False):
                pass
        chunk = indata[:, 0].copy()
        nbytes = chunk.size * 2
        with self._chunks_lock:
            if self._total_bytes + nbytes <= self.max_buffer_bytes:
                self._chunks.append(chunk)
                self._total_bytes += nbytes
        if self._on_level is not None:
            try:
                self._on_level(rms(chunk))
            except Exception:
                pass

    def _append_pcm16_chunk(self, data: bytes, level: float) -> None:
        with self._chunks_lock:
            if self._total_bytes + len(data) <= self.max_buffer_bytes:
                self._chunks.append(data)
                self._total_bytes += len(data)
        if self._on_level is not None:
            try:
                self._on_level(level)
            except Exception:
                pass

    def _handle_stream_error(self, message: str) -> None:
        log.error("خطأ أثناء التسجيل: %s", message)
        if self._on_error is not None:
            try:
                self._on_error(message)
            except Exception:
                pass

    def stop(self):
        with self._lock:
            self._active = False
            sd_stream, self._sd_stream = self._sd_stream, None
            winmm_backend, self._winmm_backend = self._winmm_backend, None

            if sd_stream is not None:
                try:
                    sd_stream.stop()
                finally:
                    sd_stream.close()
            if winmm_backend is not None:
                winmm_backend.stop()

            with self._chunks_lock:
                chunks, self._chunks = self._chunks, []
                self._total_bytes = 0

            if self._backend_used == "sounddevice" and np is not None:
                if not chunks:
                    return np.zeros(0, dtype=np.float32)
                return np.concatenate(chunks)

            # WinMM أو بلا numpy: نعيد array('h') إذا لم يتوفر numpy، أو float32 numpy إذا توفر
            raw = b"".join(chunks)
            if np is not None:
                if not raw:
                    return np.zeros(0, dtype=np.float32)
                return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
            arr = array.array("h")
            if raw:
                arr.frombytes(raw)
                if sys.byteorder != "little":
                    arr.byteswap()
            return arr

    def abort(self) -> None:
        try:
            self.stop()
        except Exception:
            pass
