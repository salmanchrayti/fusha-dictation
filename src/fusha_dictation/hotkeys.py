"""اختصار لوحة مفاتيح عام عبر RegisterHotKey (Win32) مع فحص التعارضات.

لماذا RegisterHotKey وليس خطّافات لوحة المفاتيح؟ لأنه لا يراقب كل ضغطات المفاتيح، فهو أخف
وأكثر أماناً وأقل إثارةً لتحذيرات مضادات الفيروسات.
"""
from __future__ import annotations

import ctypes
import logging
import re
import sys
import threading
from ctypes import wintypes
from functools import lru_cache

log = logging.getLogger(__name__)

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN, MOD_NOREPEAT = 0x1, 0x2, 0x4, 0x8, 0x4000
WM_HOTKEY, WM_QUIT, WM_USER, PM_NOREMOVE = 0x0312, 0x0012, 0x0400, 0x0000

_MODS = {"ctrl": MOD_CONTROL, "control": MOD_CONTROL, "alt": MOD_ALT, "shift": MOD_SHIFT,
         "win": MOD_WIN, "windows": MOD_WIN, "super": MOD_WIN}
_NAMED = {"space": 0x20, "enter": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "backspace": 0x08,
          "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
          "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28, "pause": 0x13}

# اختصارات نظام محجوزة أو معروفة بتعارضها الشديد في Windows
_KNOWN_RESERVED = {
    (MOD_WIN, ord("L")): "محجوز لقفل شاشة Windows",
    (MOD_CONTROL | MOD_ALT, 0x2E): "محجوز لأمان Windows (Ctrl+Alt+Delete)",
    (MOD_ALT, 0x09): "محجوز للتبديل بين النوافذ (Alt+Tab)",
    (MOD_ALT, 0x73): "محجوز لإغلاق النافذة (Alt+F4)",
    (MOD_WIN, ord("H")): "محجوز لإملاء Windows المدمج (Win+H)",
    (MOD_WIN, ord("V")): "محجوز لسجل الحافظة في Windows (Win+V)",
    (MOD_WIN, 0x20): "محجوز لتبديل لغة لوحة المفاتيح (Win+Space)",
}

PRESET_HOTKEYS = [
    "ctrl+alt+space",
    "ctrl+shift+space",
    "alt+space",
    "ctrl+alt+d",
    "ctrl+shift+d",
    "ctrl+alt+r",
    "ctrl+alt+f9",
]


def parse_hotkey(spec: str) -> tuple[int, int]:
    """'ctrl+alt+space' → (modifiers, virtual_key). يرفع ValueError عند الخطأ."""
    parts = [p.strip().lower() for p in spec.split("+") if p.strip()]
    mods, vk = 0, None
    for p in parts:
        if p in _MODS:
            mods |= _MODS[p]
            continue
        if vk is not None:
            raise ValueError("الاختصار يجب أن يحتوي مفتاحاً رئيسياً واحداً فقط")
        m = re.fullmatch(r"f(\d{1,2})", p)
        if p in _NAMED:
            vk = _NAMED[p]
        elif m and 1 <= int(m.group(1)) <= 24:
            vk = 0x70 + int(m.group(1)) - 1
        elif len(p) == 1 and p.isascii() and p.isalnum():
            vk = ord(p.upper())
        else:
            raise ValueError(f"مفتاح غير مدعوم: {p}")
    if vk is None or mods == 0:
        raise ValueError("يجب أن يتضمن الاختصار مفتاح تعديل (Ctrl/Alt/Shift/Win) ومفتاحاً رئيسياً")
    return mods, vk


def format_hotkey(spec: str) -> str:
    """ينسّق الاختصار للعرض مثل: Ctrl + Alt + Space."""
    parts = [p.strip() for p in (spec or "").split("+") if p.strip()]
    pretty = []
    for p in parts:
        low = p.lower()
        if low in ("ctrl", "control"):
            pretty.append("Ctrl")
        elif low in ("win", "windows", "super"):
            pretty.append("Win")
        elif low == "alt":
            pretty.append("Alt")
        elif low == "shift":
            pretty.append("Shift")
        elif re.fullmatch(r"f\d{1,2}", low):
            pretty.append(low.upper())
        else:
            pretty.append(p.capitalize() if len(p) > 1 else p.upper())
    return " + ".join(pretty)


@lru_cache(maxsize=1)
def _user32():
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
    u.RegisterHotKey.restype = wintypes.BOOL
    u.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    u.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
    u.GetMessageW.restype = ctypes.c_int
    u.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT]
    u.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    return u


def test_hotkey_available(spec: str, current_active_spec: str | None = None) -> tuple[bool, str]:
    """يتحقق من صحة الاختصار وخلوّه من التعارضات المعروفة أو المحجوزة في النظام."""
    try:
        mods, vk = parse_hotkey(spec)
    except ValueError as exc:
        return False, str(exc)

    reason = _KNOWN_RESERVED.get((mods, vk))
    if reason:
        return False, reason

    # إذا كان هذا هو نفس الاختصار المسجل حالياً من قبل تطبيقنا نفسه فلا يعتبر متعارضاً
    if current_active_spec:
        try:
            if parse_hotkey(current_active_spec) == (mods, vk):
                return True, "صالح ومتاح (الاختصار الحالي)"
        except ValueError:
            pass

    if sys.platform != "win32":
        return True, "صالح"

    result = {"ok": False, "err": 0}
    done = threading.Event()

    def probe():
        u = _user32()
        msg = wintypes.MSG()
        u.PeekMessageW(ctypes.byref(msg), None, WM_USER, WM_USER, PM_NOREMOVE)
        ok = bool(u.RegisterHotKey(None, 99, mods | MOD_NOREPEAT, vk))
        result["ok"] = ok
        result["err"] = ctypes.get_last_error()
        if ok:
            u.UnregisterHotKey(None, 99)
        done.set()

    t = threading.Thread(target=probe, daemon=True)
    t.start()
    done.wait(1.5)
    if result["ok"]:
        return True, "متاح وجاهز للاستخدام"
    return False, f"الاختصار مستخدم حالياً من برنامج آخر (رمز {result['err']})"


# هذه دالة مساعدة تستوردها الاختبارات والواجهة؛ لا ينبغي لـ pytest جمعها كاختبار.
test_hotkey_available.__test__ = False


class GlobalHotkey:
    def __init__(self, spec: str, callback, on_error=None):
        self.spec = spec
        self._mods, self._vk = parse_hotkey(spec)
        self._callback = callback
        self._on_error = on_error
        self._tid = None
        self._thread = None
        self._ready = threading.Event()
        self.registered = False

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="hotkey", daemon=True)
        self._thread.start()
        self._ready.wait(2.0)

    def stop(self) -> None:
        if self._tid:
            _user32().PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        if self._thread:
            self._thread.join(timeout=1.0)

    def _run(self) -> None:
        u = _user32()
        self._tid = ctypes.WinDLL("kernel32").GetCurrentThreadId()
        msg = wintypes.MSG()
        u.PeekMessageW(ctypes.byref(msg), None, WM_USER, WM_USER, PM_NOREMOVE)  # إنشاء طابور الرسائل
        ok = u.RegisterHotKey(None, 1, self._mods | MOD_NOREPEAT, self._vk)
        self.registered = bool(ok)
        self._ready.set()
        if not ok:
            err = ctypes.get_last_error()
            log.error("فشل تسجيل الاختصار %s (خطأ %s)", self.spec, err)
            if self._on_error:
                self._on_error(f"تعذر تسجيل الاختصار {self.spec} — ربما يستخدمه برنامج آخر. غيّره من الإعدادات.")
            return
        try:
            while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    try:
                        self._callback()
                    except Exception:
                        log.exception("خطأ في معالج الاختصار")
        finally:
            u.UnregisterHotKey(None, 1)
            self.registered = False
