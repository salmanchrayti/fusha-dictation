"""حقن النص في التطبيق النشط على Windows.

الوضع paste: ينسخ النص إلى الحافظة ثم يرسل Ctrl+V عبر SendInput، ثم يستعيد محتوى الحافظة الأصلي
(قدر الإمكان) ما لم يكن المستخدم قد نسخ شيئاً آخر في الأثناء.
الوضع type: يكتب الحروف مباشرة بـ SendInput (KEYEVENTF_UNICODE) بلا لمس الحافظة — مفيد لبعض النوافذ.
"""
from __future__ import annotations

import ctypes
import logging
import struct
import time
from ctypes import wintypes
from functools import lru_cache

log = logging.getLogger(__name__)

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
VK_CONTROL, VK_RETURN, VK_V = 0x11, 0x0D, 0x56
_MODIFIER_VKS = (0x10, 0x11, 0x12, 0x5B, 0x5C)  # Shift, Ctrl, Alt, LWin, RWin

# صيغ حافظة تُعاد توليدها تلقائياً أو تستخدم مقابض مركّبة لا يُعاد تعيينها بأمان كـ bytes بسيطة (مثل CF_HDROP=15).
_SKIP_FORMATS = {1, 2, 3, 7, 9, 14, 15, 16, 17, 0x80, 0x81, 0x82, 0x83, 0x8E}

ULONG_PTR = ctypes.c_size_t


class InjectionError(Exception):
    pass


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


@lru_cache(maxsize=1)
def _user32():
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
    u.SendInput.restype = wintypes.UINT
    u.GetAsyncKeyState.argtypes = [ctypes.c_int]
    u.GetAsyncKeyState.restype = ctypes.c_short
    u.GetForegroundWindow.argtypes = []
    u.GetForegroundWindow.restype = wintypes.HWND
    u.SetForegroundWindow.argtypes = [wintypes.HWND]
    u.SetForegroundWindow.restype = wintypes.BOOL
    u.IsWindow.argtypes = [wintypes.HWND]
    u.IsWindow.restype = wintypes.BOOL
    return u


def _key(vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
    return inp


def _send(inputs: list[INPUT]) -> None:
    if not inputs:
        return
    n = len(inputs)
    arr = (INPUT * n)(*inputs)
    sent = _user32().SendInput(n, arr, ctypes.sizeof(INPUT))
    if sent != n:
        raise InjectionError(
            "تعذر إرسال الإدخال. إن كانت النافذة الهدف تعمل بصلاحيات المسؤول فشغّل البرنامج كمسؤول أيضاً."
        )


def wait_modifiers_released(timeout: float = 1.5) -> None:
    """ننتظر رفع Ctrl/Alt/Shift/Win حتى لا تتداخل مع اللصق (المستخدم ضغط الاختصار للتو)."""
    u = _user32()
    end = time.time() + timeout
    while time.time() < end:
        if not any(u.GetAsyncKeyState(vk) & 0x8000 for vk in _MODIFIER_VKS):
            return
        time.sleep(0.02)


def send_ctrl_v() -> None:
    _send([_key(VK_CONTROL), _key(VK_V), _key(VK_V, flags=KEYEVENTF_KEYUP), _key(VK_CONTROL, flags=KEYEVENTF_KEYUP)])


def type_text(text: str) -> None:
    units: list[INPUT] = []
    for ch in text:
        if ch == "\r":
            continue
        if ch == "\n":
            units += [_key(VK_RETURN), _key(VK_RETURN, flags=KEYEVENTF_KEYUP)]
            continue
        raw = ch.encode("utf-16-le")
        for i in range(0, len(raw), 2):
            code = struct.unpack("<H", raw[i:i + 2])[0]
            units += [_key(0, code, KEYEVENTF_UNICODE), _key(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)]
    for i in range(0, len(units), 200):
        _send(units[i:i + 200])
        time.sleep(0.002)


# ---------------------------------------------------------------- الحافظة
def _open_clipboard():
    import win32clipboard as wc

    for _ in range(20):
        try:
            wc.OpenClipboard()
            return wc
        except Exception:
            time.sleep(0.025)
    raise InjectionError("تعذر فتح الحافظة (تستخدمها نافذة أخرى).")


def clipboard_snapshot_is_complete(skipped_formats, failed_formats) -> bool:
    """لا نعدّ النسخة آمنة للاستعادة إذا تعذر حفظ أي صيغة موجودة."""
    return not skipped_formats and not failed_formats


def _snapshot() -> dict:
    wc = _open_clipboard()
    data = {}
    skipped = []
    failed = []
    try:
        fmt = 0
        while True:
            fmt = wc.EnumClipboardFormats(fmt)
            if not fmt:
                break
            if fmt in _SKIP_FORMATS:
                skipped.append(fmt)
                continue
            try:
                val = wc.GetClipboardData(fmt)
                if isinstance(val, (bytes, str)):
                    data[fmt] = val
                else:
                    failed.append(fmt)
            except Exception:
                failed.append(fmt)
    finally:
        wc.CloseClipboard()
    if not clipboard_snapshot_is_complete(skipped, failed):
        details = sorted(set(skipped + failed))
        raise InjectionError(
            "تحتوي الحافظة على صيغ لا يمكن حفظها واستعادتها بأمان "
            f"(أرقام الصيغ: {details}). لم يتم تغيير الحافظة."
        )
    return data


def _restore(data: dict) -> None:
    wc = _open_clipboard()
    try:
        wc.EmptyClipboard()
        for fmt, value in data.items():
            try:
                wc.SetClipboardData(fmt, value)
            except Exception:
                continue
    finally:
        wc.CloseClipboard()


def _set_text(text: str) -> None:
    import win32con

    wc_ = _open_clipboard()
    try:
        try:
            wc_.EmptyClipboard()
            wc_.SetClipboardData(win32con.CF_UNICODETEXT, text)
        except Exception as exc:
            raise InjectionError(f"تعذر الكتابة إلى الحافظة: {exc}") from exc
        # نطلب من ويندوز عدم حفظ هذا المحتوى في سجل الحافظة (Win+V) ولا مزامنته سحابياً.
        zero = struct.pack("<I", 0)
        for name in ("ExcludeClipboardContentFromMonitorProcessing", "CanIncludeInClipboardHistory",
                     "CanUploadToCloudClipboard"):
            try:
                wc_.SetClipboardData(wc_.RegisterClipboardFormat(name), zero)
            except Exception:
                pass
    finally:
        wc_.CloseClipboard()


def restore_target_window(hwnd) -> None:
    """يعيد نافذة الإدخال التي كانت نشطة عند بدء الإملاء إلى المقدمة دون تغيير موضع المؤشر داخلها."""
    if not hwnd:
        return
    try:
        u = _user32()
        if u.IsWindow(hwnd):
            u.SetForegroundWindow(hwnd)
            time.sleep(0.06)
    except Exception:
        log.debug("تعذر استعادة نافذة الإدخال", exc_info=True)


class Injector:
    def __init__(self, cfg: dict):
        self.mode = cfg.get("mode", "paste")
        self.delay = float(cfg.get("paste_delay_ms", 300)) / 1000.0
        self.append_space = bool(cfg.get("append_space", True))
        self.restore = bool(cfg.get("restore_clipboard", True))

    def inject(self, text: str, target_hwnd=None) -> None:
        if not text:
            return
        if self.append_space and not text.endswith((" ", "\n")):
            text += " "
        wait_modifiers_released()
        restore_target_window(target_hwnd)
        if self.mode == "type":
            type_text(text)
        else:
            self._paste(text)

    def _paste(self, text: str) -> None:
        import win32clipboard as wc

        backup = None
        if self.restore:
            # إذا احتوت الحافظة صيغة لا يمكن حفظها، نكتب النص مباشرة دون لمس الحافظة.
            try:
                backup = _snapshot()
            except InjectionError as exc:
                log.warning("تعذر حفظ الحافظة كاملة؛ سيُكتب النص مباشرة: %s", exc)
                type_text(text)
                return
        sequence_before = wc.GetClipboardSequenceNumber()
        sequence_after = None
        try:
            _set_text(text)
            sequence_after = wc.GetClipboardSequenceNumber()
            time.sleep(0.03)
            send_ctrl_v()
            time.sleep(self.delay)
        finally:
            # لا نستعيد إن غيّر المستخدم/تطبيق آخر الحافظة بعد لصقنا.
            current_sequence = wc.GetClipboardSequenceNumber()
            if backup is not None and (
                current_sequence == sequence_after
                if sequence_after is not None
                else current_sequence != sequence_before
            ):
                try:
                    _restore(backup)
                except Exception:
                    log.warning("تعذرت استعادة الحافظة", exc_info=True)
