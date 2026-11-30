"""ثوابت عامة للتطبيق ومعلومات الهوية والإصدار."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME_AR = "صوت الفصحى"
APP_NAME_EN = "Fusha Dictation"
APP_ID = "FushaDictation"
VERSION = "1.1.0"
AUTHOR = "Salman Chrayti"
AUTHOR_AR = "سلمان شرايطي"
LICENSE_NAME = "MIT"
REPO_URL = "https://github.com/SalmanChrayti/fusha-dictation"

EDITION_LITE = "lite"
EDITION_OFFLINE = "offline"


def _bundled_edition() -> str | None:
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / "edition.txt")
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "edition.txt")
    candidates.append(Path(__file__).resolve().parent / "edition.txt")
    for path in candidates:
        try:
            if path.is_file():
                val = path.read_text(encoding="utf-8").strip().lower()
                if val in (EDITION_LITE, EDITION_OFFLINE):
                    return val
        except OSError:
            continue
    return None


def has_offline_runtime() -> bool:
    """يتحقق من توفر مكتبات التشغيل المحلي (Moonshine Voice + NumPy)."""
    try:
        import importlib.util
        return (
            importlib.util.find_spec("moonshine_voice") is not None
            and importlib.util.find_spec("numpy") is not None
        )
    except Exception:
        return False


def get_edition() -> str:
    """يعيد نوع الإصدار الحالي: lite (افتراضي) أو offline."""
    env_val = (os.environ.get("FUSHA_EDITION") or "").strip().lower()
    if env_val in (EDITION_LITE, EDITION_OFFLINE):
        return env_val
    bundled = _bundled_edition()
    if bundled:
        return bundled
    if has_offline_runtime():
        return EDITION_OFFLINE
    return EDITION_LITE


def edition_label(edition: str | None = None) -> str:
    ed = edition or get_edition()
    return "Offline (محلي دون إنترنت)" if ed == EDITION_OFFLINE else "Lite (سحابي خفيف)"
