"""نقطة الدخول: python -m fusha_dictation"""
from __future__ import annotations

import argparse
import ctypes
import sys
from ctypes import wintypes

from .constants import APP_NAME_AR, AUTHOR, AUTHOR_AR, VERSION, edition_label


def _single_instance():
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    handle = kernel32.CreateMutexW(None, False, "Local\\FushaDictation_SingleInstance")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        return None
    return handle


def _dpi_aware() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


def _cli_transcribe(path: str) -> int:
    from . import config, postprocess
    from .asr import create_engine
    from .audio import load_wav_16k

    config.load_env()
    cfg = config.load_config()
    engine = create_engine(cfg, config.models_dir(cfg))
    text = engine.transcribe(load_wav_16k(path), 16000)
    print(postprocess.process(text, cfg["postprocess"]))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="fusha-dictation", description=f"{APP_NAME_AR} — {AUTHOR_AR} ({AUTHOR})")
    parser.add_argument("--version", action="store_true")
    parser.add_argument("--edition", action="store_true", help="عرض نوع الإصدار (Lite أو Offline)")
    parser.add_argument("--build-smoke-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--list-devices", action="store_true", help="عرض أجهزة الإدخال الصوتي")
    parser.add_argument("--transcribe", metavar="WAV", help="تفريغ ملف WAV باستخدام المحرك المُعدّ (للاختبار)")
    parser.add_argument("--setup", action="store_true", help="فتح معالج الإعداد الأولي")
    parser.add_argument("--settings", action="store_true", help="فتح نافذة الإعدادات")
    parser.add_argument("--window", action="store_true", help="فتح النافذة الرئيسية عند البدء")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    if args.build_smoke_test:
        # فحص صامت مناسب لنسخة Windows GUI التي لا تملك stdout/stderr.
        from .constants import EDITION_OFFLINE, get_edition
        edition = get_edition()
        if edition == EDITION_OFFLINE:
            import moonshine_voice  # noqa: F401
            import numpy  # noqa: F401
            import sounddevice  # noqa: F401
        return

    if args.version:
        print(f"{APP_NAME_AR} {VERSION} ({edition_label()}) — {AUTHOR_AR} ({AUTHOR})")
        return
    if args.edition:
        print(edition_label())
        return
    if args.list_devices:
        from .audio import list_input_devices
        devs = list_input_devices()
        if not devs:
            print("لم يُعثر على أجهزة إدخال صوتي.")
        for d in devs:
            idx = "default" if d.index is None else str(d.index)
            print(f"[{idx}] {d.name} (channels={d.channels})")
        return

    from .logging_setup import setup_logging
    setup_logging(args.debug)

    if args.transcribe:
        sys.exit(_cli_transcribe(args.transcribe))

    if sys.platform != "win32":
        print("هذه الأداة تعمل على Windows فقط.")
        sys.exit(1)

    _dpi_aware()
    mutex = _single_instance()
    if mutex is None:
        ctypes.windll.user32.MessageBoxW(
            0,
            f"{APP_NAME_AR} يعمل بالفعل (ابحث عن الأيقونة في شريط المهام).",
            APP_NAME_AR,
            0x40,
        )
        return

    start_view = "wizard" if args.setup else ("settings" if args.settings else ("main" if args.window else None))
    from .app import Controller
    Controller(start_view=start_view).run()


if __name__ == "__main__":
    main()
