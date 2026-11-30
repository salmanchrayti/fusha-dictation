"""أيقونة شريط المهام (System Tray): تدعم pystray أو Win32 Shell_NotifyIconW المدمجة."""
from __future__ import annotations

import ctypes
import logging
import os
import sys
import tempfile
import threading
from pathlib import Path
from ctypes import wintypes

from .constants import APP_ID, APP_NAME_AR
from .icons import make_icon
from .states import State

log = logging.getLogger(__name__)


def _menu_spec(controller):
    """بنية قائمة موحدة بين pystray وWin32 Tray."""
    return [
        ("toggle", lambda: "إيقاف الاستماع" if controller.state == State.LISTENING else "بدء الاستماع", controller.toggle, True),
        ("window", lambda: "فتح نافذة البرنامج", controller.open_main_window, False),
        ("status", lambda: "حالة المحرك", controller.show_status, False),
        ("test", lambda: "اختبار الميكروفون والمحرك (4 ثوانٍ)", controller.run_test, False),
        ("history", lambda: "سجل النصوص السريع", controller.open_history, False),
        ("sep", None, None, False),
        ("settings", lambda: "الإعدادات", controller.open_settings, False),
        ("wizard", lambda: "إعادة فتح معالج الإعداد", controller.open_wizard, False),
        ("about", lambda: "عن البرنامج", controller.open_about, False),
        ("sep", None, None, False),
        ("quit", lambda: "خروج", controller.quit, False),
    ]


class _PystrayBackend:
    def __init__(self, controller):
        import pystray

        self.c = controller
        self._images = {s: make_icon(s.color) for s in State}
        items = []
        for kind, label_fn, action, is_default in _menu_spec(controller):
            if kind == "sep":
                items.append(pystray.Menu.SEPARATOR)
            else:
                items.append(
                    pystray.MenuItem(
                        (lambda _i, f=label_fn: f()),
                        (lambda _icon, _it, a=action: a()),
                        default=is_default,
                    )
                )
        self.icon = pystray.Icon(APP_ID, self._images[State.LOADING], APP_NAME_AR, menu=pystray.Menu(*items))

    def run(self, on_ready) -> None:
        def setup(icon):
            icon.visible = True
            on_ready()

        self.icon.run(setup)

    def set_state(self, state: State, text: str) -> None:
        try:
            self.icon.icon = self._images[state]
            self.icon.title = f"{APP_NAME_AR} — {text}"[:127]
            self.icon.update_menu()
        except Exception:
            log.debug("تعذر تحديث الأيقونة", exc_info=True)

    def notify(self, message: str, title: str = APP_NAME_AR) -> None:
        try:
            self.icon.notify(message, title)
        except Exception:
            log.debug("تعذر عرض الإشعار", exc_info=True)

    def stop(self) -> None:
        try:
            self.icon.stop()
        except Exception:
            pass


# ---------------------------------------------------------------- Win32 Tray المدمج
WM_USER = 0x0400
WM_TRAYICON = WM_USER + 20
WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_NULL = 0x0000
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205

# يعيد Explorer إنشاء منطقة الإشعارات أحياناً؛ نعيد تسجيل الأيقونة عندها.

NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIM_SETVERSION = 0x00000004
NIF_MESSAGE = 0x00000001
NIF_ICON = 0x00000002
NIF_TIP = 0x00000004
NIF_INFO = 0x00000010
NIIF_INFO = 0x00000001

TPM_LEFTALIGN = 0x0000
TPM_BOTTOMALIGN = 0x0020
TPM_RETURNCMD = 0x0100
TPM_NONOTIFY = 0x0080
MF_STRING = 0x0000
MF_SEPARATOR = 0x0800
MF_DEFAULT = 0x1000
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010


class _Win32TrayBackend:
    """بديل مدمج خفيف عبر Shell_NotifyIconW يعمل بلا مكتبة pystray."""

    def __init__(self, controller):
        self.c = controller
        self._hwnd = None
        self._hicons: dict[State, int] = {}
        self._current_state = State.LOADING
        self._current_tip = APP_NAME_AR
        self._wndproc_ref = None
        self._ready = threading.Event()

    def _pil_to_hicon(self, pil_img) -> int:
        """ينشئ HICON من ملف ICO مؤقت لتفادي تحويلات GDI الحساسة لعمق الألوان."""
        import ctypes

        icon_dir = Path(tempfile.gettempdir()) / f"{APP_ID}-tray-{os.getpid()}"
        icon_dir.mkdir(parents=True, exist_ok=True)
        # اسم ثابت لكل حالة داخل مجلد خاص بهذه العملية.
        # نستخدم عداداً لأن الأيقونات تُنشأ بالتتابع عند بدء الخيط.
        index = len(self._hicons)
        icon_path = icon_dir / f"state-{index}.ico"
        pil_img.convert("RGBA").save(icon_path, format="ICO", sizes=[(16,16),(24,24),(32,32),(48,48),(64,64)])
        load_image = ctypes.windll.user32.LoadImageW
        load_image.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        load_image.restype = ctypes.c_void_p
        handle = load_image(None, str(icon_path), IMAGE_ICON, 32, 32, LR_LOADFROMFILE)
        if not handle:
            raise ctypes.WinError()
        try:
            icon_path.unlink(missing_ok=True)
        except OSError:
            pass
        return int(handle)

    def _nid(self, flags: int, tip: str = "", info_title: str = "", info_msg: str = ""):
        class _NOTIFYICONDATAW(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("hWnd", wintypes.HWND),
                ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT),
                ("uCallbackMessage", wintypes.UINT),
                ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128),
                ("dwState", wintypes.DWORD),
                ("dwStateMask", wintypes.DWORD),
                ("szInfo", wintypes.WCHAR * 256),
                ("uVersion", wintypes.UINT),
                ("szInfoTitle", wintypes.WCHAR * 64),
                ("dwInfoFlags", wintypes.DWORD),
            ]

        nid = _NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
        nid.hWnd = self._hwnd
        nid.uID = 1
        nid.uFlags = flags
        nid.uCallbackMessage = WM_TRAYICON
        nid.hIcon = self._hicons.get(self._current_state, 0)
        nid.szTip = tip[:127]
        nid.szInfoTitle = info_title[:63]
        nid.szInfo = info_msg[:255]
        nid.dwInfoFlags = NIIF_INFO
        return nid

    def run(self, on_ready) -> None:
        import win32con
        import win32gui

        for s in State:
            try:
                self._hicons[s] = self._pil_to_hicon(make_icon(s.color, 32))
            except Exception:
                self._hicons[s] = win32gui.LoadIcon(0, win32con.IDI_APPLICATION)

        cls_name = f"{APP_ID}_TrayWnd"
        taskbar_created = ctypes.windll.user32.RegisterWindowMessageW("TaskbarCreated")

        def add_tray_icon() -> bool:
            nid = self._nid(NIF_MESSAGE | NIF_ICON | NIF_TIP, self._current_tip)
            ok = ctypes.windll.shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
            if ok:
                # يطلب من Windows استخدام سلوك أيقونات الإشعارات الحديث.
                nid.uVersion = 3
                ctypes.windll.shell32.Shell_NotifyIconW(NIM_SETVERSION, ctypes.byref(nid))
            return bool(ok)

        def wndproc(hwnd, msg, wparam, lparam):
            if msg == taskbar_created:
                # Explorer أعاد تشغيل شريط المهام؛ أعد إضافة الأيقونة دون تدخل المستخدم.
                add_tray_icon()
                return 0
            if msg == WM_TRAYICON:
                if lparam == WM_LBUTTONDBLCLK or lparam == WM_LBUTTONUP:
                    threading.Thread(target=self.c.open_main_window, daemon=True).start()
                elif lparam == WM_RBUTTONUP:
                    self._show_popup_menu(hwnd)
                return 0
            if msg == WM_CLOSE:
                win32gui.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                try:
                    nid = self._nid(0)
                    ctypes.windll.shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
                except Exception:
                    pass
                win32gui.PostQuitMessage(0)
                return 0
            return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)

        self._wndproc_ref = wndproc
        wc = win32gui.WNDCLASS()
        wc.lpfnWndProc = wndproc
        wc.lpszClassName = cls_name
        wc.hInstance = win32gui.GetModuleHandle(None)
        try:
            win32gui.RegisterClass(wc)
        except Exception:
            pass
        self._hwnd = win32gui.CreateWindow(cls_name, APP_NAME_AR, 0, 0, 0, 0, 0, 0, 0, wc.hInstance, None)
        if not add_tray_icon():
            log.error("تعذر تسجيل أيقونة صوت الفصحى في منطقة إشعارات Windows")
        self._ready.set()
        threading.Thread(target=on_ready, name="tray-ready", daemon=True).start()
        win32gui.PumpMessages()
        for hicon in self._hicons.values():
            try:
                ctypes.windll.user32.DestroyIcon(hicon)
            except Exception:
                pass
        self._hicons.clear()

    def _show_popup_menu(self, hwnd) -> None:
        import win32gui

        menu = win32gui.CreatePopupMenu()
        actions = {}
        spec = _menu_spec(self.c)
        for idx, (kind, label_fn, action, is_default) in enumerate(spec, start=100):
            if kind == "sep":
                win32gui.AppendMenu(menu, MF_SEPARATOR, 0, "")
            else:
                flags = MF_STRING | (MF_DEFAULT if is_default else 0)
                win32gui.AppendMenu(menu, flags, idx, label_fn())
                actions[idx] = action
        pt = win32gui.GetCursorPos()
        win32gui.SetForegroundWindow(hwnd)
        cmd = win32gui.TrackPopupMenu(
            menu,
            TPM_LEFTALIGN | TPM_BOTTOMALIGN | TPM_RETURNCMD | TPM_NONOTIFY,
            pt[0],
            pt[1],
            0,
            hwnd,
            None,
        )
        win32gui.PostMessage(hwnd, WM_NULL, 0, 0)
        win32gui.DestroyMenu(menu)
        if cmd in actions and actions[cmd]:
            threading.Thread(target=actions[cmd], daemon=True).start()

    def set_state(self, state: State, text: str) -> None:
        self._current_state = state
        self._current_tip = f"{APP_NAME_AR} — {text}"[:127]
        if not self._hwnd:
            return
        try:
            nid = self._nid(NIF_ICON | NIF_TIP, self._current_tip)
            ctypes.windll.shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))
        except Exception:
            log.debug("تعذر تحديث أيقونة Win32", exc_info=True)

    def notify(self, message: str, title: str = APP_NAME_AR) -> None:
        if not self._hwnd:
            return
        try:
            nid = self._nid(NIF_INFO | NIF_TIP, self._current_tip, info_title=title, info_msg=message)
            ctypes.windll.shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))
        except Exception:
            log.debug("تعذر إرسال إشعار Win32", exc_info=True)

    def stop(self) -> None:
        if self._hwnd and sys.platform == "win32":
            try:
                import win32gui
                win32gui.PostMessage(self._hwnd, WM_CLOSE, 0, 0)
            except Exception:
                pass


class TrayUI:
    def __init__(self, controller):
        try:
            import pystray  # noqa: F401
            self._backend = _PystrayBackend(controller)
        except ImportError:
            self._backend = _Win32TrayBackend(controller)

    def run(self, on_ready) -> None:
        self._backend.run(on_ready)

    def set_state(self, state: State, text: str) -> None:
        self._backend.set_state(state, text)

    def notify(self, message: str, title: str = APP_NAME_AR) -> None:
        self._backend.notify(message, title)

    def stop(self) -> None:
        self._backend.stop()
