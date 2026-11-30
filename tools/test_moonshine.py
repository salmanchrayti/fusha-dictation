"""اختبار مستقل لمحرك Moonshine Tiny Arabic على ملف WAV محلي."""
from __future__ import annotations

import argparse

from fusha_dictation import config
from fusha_dictation.audio import load_wav_16k
from fusha_dictation.asr.moonshine import MoonshineEngine


def main() -> int:
    parser = argparse.ArgumentParser(description="اختبار Moonshine Tiny Arabic محلياً")
    parser.add_argument("wav", help="مسار ملف WAV (PCM 16-bit، أحادي أو متعدد القنوات)")
    args = parser.parse_args()

    cfg = config.build_default_config("offline")
    cfg["local"]["allow_model_download"] = True
    samples = load_wav_16k(args.wav)
    engine = MoonshineEngine(cfg, config.models_dir(cfg))
    try:
        print("النص الناتج:")
        print(engine.transcribe(samples, 16000))
    finally:
        engine.unload()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
