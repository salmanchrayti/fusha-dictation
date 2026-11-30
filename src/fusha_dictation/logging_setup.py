"""إعداد السجلات إلى ملف مع تنقية مفاتيح API والأسرار قبل الحفظ."""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from . import config
from .credentials import redact_secrets


class _SecretRedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
            redacted = redact_secrets(msg)
            if redacted != msg:
                record.msg = redacted
                record.args = ()
        except Exception:
            pass
        return True


def setup_logging(debug: bool = False) -> None:
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if debug else logging.INFO)
    for handler in list(root.handlers):
        root.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    redact_filter = _SecretRedactingFilter()

    fh = RotatingFileHandler(config.logs_dir() / "app.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    fh.addFilter(redact_filter)
    root.addHandler(fh)

    if sys.stderr is not None:
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        sh.addFilter(redact_filter)
        root.addHandler(sh)

    def _hook(exc_type, exc, tb):
        logging.getLogger("uncaught").critical("استثناء غير معالج", exc_info=(exc_type, exc, tb))

    sys.excepthook = _hook
