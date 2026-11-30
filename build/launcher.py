"""نقطة دخول PyInstaller (سكربت مستقل لأن __main__ داخل الحزمة يستخدم استيراداً نسبياً)."""
import multiprocessing

from fusha_dictation.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
