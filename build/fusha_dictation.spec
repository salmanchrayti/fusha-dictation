# -*- mode: python ; coding: utf-8 -*-
# بناء: .\build\build_exe.ps1 -Edition Lite|Offline   (أو -OneFile لملف واحد)
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).parent
EDITION = (os.environ.get("FUSHA_EDITION") or "lite").strip().lower()
if EDITION not in ("lite", "offline"):
    EDITION = "lite"
ONEFILE = os.environ.get("FUSHA_ONEFILE") == "1"
ICON = ROOT / "assets" / "icon.ico"
DIST_NAME = "FushaDictation-Offline" if EDITION == "offline" else "FushaDictation-Lite"

# ملف يحدد نوع الإصدار داخل الحزمة المبنية
edition_marker = ROOT / ".pyi-work" / f"edition-{EDITION}" / "edition.txt"
edition_marker.parent.mkdir(parents=True, exist_ok=True)
edition_marker.write_text(EDITION + "\n", encoding="utf-8")

datas = [(str(edition_marker), ".")]
if ICON.exists():
    datas.append((str(ICON), "assets"))
binaries, hiddenimports = [], []

if EDITION == "offline":
    for pkg in (
        "moonshine_voice",
        "numpy",
        "sounddevice",
        "_sounddevice_data",
        "requests",
        "tqdm",
        "filelock",
        "platformdirs",
        "google_crc32c",
    ):
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h

hiddenimports += ["win32clipboard", "win32con", "win32gui", "win32ui", "pywintypes", "win32api"]

excludes = ["matplotlib", "scipy", "pandas", "IPython", "pytest", "torch", "PyQt5", "PyQt6", "PySide6"]
if EDITION == "lite":
    excludes += [
        "moonshine_voice",
        "numpy",
        "sounddevice",
    ]

a = Analysis(
    [str(ROOT / "build" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

common = dict(
    name=DIST_NAME if ONEFILE else "FushaDictation",
    console=False,          # بلا نافذة طرفية
    upx=False,              # UPX يزيد احتمال التحذيرات من مضادات الفيروسات
    icon=str(ICON) if ICON.exists() else None,
    version=str(ROOT / "build" / "version_info.txt"),
)

if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], **common)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **common)
    coll = COLLECT(exe, a.binaries, a.datas, upx=False, name=DIST_NAME)
