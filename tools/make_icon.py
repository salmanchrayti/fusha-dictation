"""يولّد assets/icon.ico (للملف التنفيذي والمثبت والنوافذ) — تشغيل: python tools/make_icon.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from fusha_dictation.icons import icon_ico_bytes  # noqa: E402

out = ROOT / "assets" / "icon.ico"
out.parent.mkdir(exist_ok=True)
out.write_bytes(icon_ico_bytes("#0f766e"))
print("تم إنشاء", out)
