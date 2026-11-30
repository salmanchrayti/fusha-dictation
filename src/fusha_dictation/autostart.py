"""إدارة بدء التشغيل التلقائي مع Windows عبر سجل المستخدم الحالي (HKCU Run)."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

from .constants import APP_ID

log = logging.getLogger(__name__)

_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def launch_command() -> str:
    """يبني أمر التشغيل المناسب لوضع EXE أو تشغيل Python."""
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'
    py_exe = Path(sys.executable).resolve()
    pyw = py_exe.with_name("pythonw.exe")
    runner = pyw if pyw.exists() else py_exe
    return f'"{runner}" -m fusha_dictation'


def is_autostart_enabled() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, APP_ID)
            return bool(str(val).strip())
    except FileNotFoundError:
        return False
    except OSError:
        log.debug("تعذر قراءة مفتاح بدء التشغيل", exc_info=True)
        return False


def set_autostart(enabled: bool) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_ID, 0, winreg.REG_SZ, launch_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_ID)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        log.warning("تعذر تحديث إعداد بدء التشغيل مع Windows", exc_info=True)
        return False
