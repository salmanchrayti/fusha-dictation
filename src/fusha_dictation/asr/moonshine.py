"""التعرف الصوتي العربي محلياً عبر Moonshine Voice Tiny Streaming Arabic."""
from __future__ import annotations

import logging
import os
import sys
import threading
from contextlib import ExitStack, redirect_stderr
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..audio import to_float32_numpy
from .base import Engine, TranscriptionError

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LocalModelSpec:
    id: str
    label_ar: str
    disk_mb: int
    ram_gb: str
    notes_ar: str


MODEL_ID = "moonshine-tiny-ar"
MODEL_CATALOG = [
    LocalModelSpec(
        MODEL_ID,
        "Moonshine Tiny Arabic (Streaming · INT8)",
        29,
        "—",
        "نموذج عربي صغير، يعمل على CPU ودون اتصال بعد التنزيل",
    )
]


def _model_group(models_dir: Path) -> tuple[Path, list[str]]:
    """Resolve the official model cache path and required files from Moonshine's catalog."""
    try:
        from moonshine_voice.download import _primary_stt_group, find_model_info
    except ImportError as exc:
        raise TranscriptionError(
            "مكتبة Moonshine غير مثبتة. ثبّت إصدار Fusha Dictation Offline أو متطلبات التشغيل المحلي."
        ) from exc

    info = find_model_info("ar")  # The official catalog's default Arabic model is Tiny Streaming.
    group = _primary_stt_group(info)
    base_url = group["base_url"].replace("https://", "", 1)
    root = models_dir / base_url
    required = [str(item["name"]) for item in group.get("files", [])]
    return root, required


def is_model_cached(model_size: str, models_dir: Path) -> bool:
    """Check the complete official model manifest without triggering a download."""
    if model_size != MODEL_ID or not Path(models_dir).exists():
        return False
    try:
        root, required = _model_group(Path(models_dir))
    except Exception:
        return False
    return bool(required) and all((root / name).is_file() for name in required)


class MoonshineEngine(Engine):
    name = "local"
    is_cloud = False

    def __init__(self, cfg: dict, models_dir: Path):
        self._lc = cfg["local"]
        self._models_dir = Path(models_dir)
        self._model = None
        self._lock = threading.Lock()
        self._prompt = (cfg.get("initial_prompt") or "").strip()
        self._hotwords = [str(word).strip() for word in (cfg.get("hotwords") or []) if str(word).strip()]

    def describe(self) -> str:
        state = "محمَّل" if self._model is not None else (
            "متوفر محلياً" if is_model_cached(MODEL_ID, self._models_dir) else "غير منزّل بعد"
        )
        return f"محلي (Moonshine Tiny Arabic · CPU) — الحالة: {state}"

    def health_check(self) -> tuple[bool, str]:
        try:
            import moonshine_voice  # noqa: F401
        except ImportError:
            return False, "مكتبة Moonshine غير مثبتة في إصدار Offline"
        if self._model is not None:
            return True, "نموذج Moonshine العربي محمّل وجاهز على CPU"
        if is_model_cached(MODEL_ID, self._models_dir):
            return True, "نموذج Moonshine العربي موجود محلياً وجاهز دون إنترنت"
        if bool(self._lc.get("allow_model_download", False)):
            return True, "سيُنزل نموذج Moonshine العربي الصغير عند بدء التشغيل بموافقتك"
        return False, "النموذج غير منزّل بعد؛ وافق على تنزيله مرة واحدة من الإعدادات"

    def load(self) -> None:
        with self._lock:
            if self._model is not None:
                return
            try:
                from moonshine_voice import Transcriber
                from moonshine_voice.download import download_model_from_info, find_model_info
            except ImportError as exc:
                raise TranscriptionError(
                    "مكتبة Moonshine غير مثبتة. ثبّت متطلبات إصدار Offline أولاً."
                ) from exc

            cached = is_model_cached(MODEL_ID, self._models_dir)
            if not cached and not bool(self._lc.get("allow_model_download", False)):
                raise TranscriptionError(
                    "نموذج Moonshine Tiny Arabic غير منزّل بعد. "
                    "فعّل الموافقة على التنزيل من الإعدادات؛ حجمه يقارب 29 MB."
                )

            transcriber = None
            try:
                model_info = find_model_info("ar")
                with ExitStack() as stack:
                    progress_stream = sys.stderr
                    if progress_stream is None:
                        progress_stream = stack.enter_context(open(os.devnull, "w", encoding="utf-8"))
                    stack.enter_context(redirect_stderr(progress_stream))
                    model_path, model_arch = download_model_from_info(
                        model_info, cache_root=self._models_dir
                    )
                # Arabic uses a larger token rate than Latin-script languages.
                transcriber = Transcriber(
                    model_path=model_path,
                    model_arch=model_arch,
                    options={"max_tokens_per_second": 13.0},
                )
                if self._prompt and hasattr(transcriber, "set_context"):
                    transcriber.set_context(self._prompt)
                if self._hotwords and hasattr(transcriber, "set_keyterms"):
                    transcriber.set_keyterms(self._hotwords)
                self._model = transcriber
            except TranscriptionError:
                if transcriber is not None:
                    transcriber.close()
                raise
            except Exception as exc:
                if transcriber is not None:
                    transcriber.close()
                self._model = None
                log.exception("تعذر تحميل نموذج Moonshine العربي")
                raise TranscriptionError(f"تعذر تحميل نموذج Moonshine Tiny Arabic: {exc}") from exc

    def unload(self) -> None:
        with self._lock:
            model, self._model = self._model, None
            if model is not None:
                try:
                    model.close()
                except Exception:
                    log.debug("تعذر إغلاق Moonshine transcriber", exc_info=True)

    def transcribe(self, audio: Any, samplerate: int) -> str:
        if samplerate <= 0:
            raise TranscriptionError("تردد الصوت غير صالح.")
        self.load()
        try:
            converted = to_float32_numpy(audio)
            samples = converted.reshape(-1).tolist() if hasattr(converted, "reshape") else list(converted)
            if not samples:
                return ""
            transcript = self._model.transcribe_without_streaming(
                samples, sample_rate=int(samplerate), flags=0
            )
            return " ".join(
                line.text.strip() for line in transcript.lines if getattr(line, "text", "").strip()
            ).strip()
        except TranscriptionError:
            raise
        except Exception as exc:
            log.exception("فشل التعرف الصوتي عبر Moonshine")
            raise TranscriptionError(f"فشل التعرف الصوتي المحلي: {exc}") from exc
