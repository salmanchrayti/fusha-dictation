"""التعرف عبر Azure Speech (REST مع تقسيم تلقائي للتسجيلات التي تتجاوز 55 ثانية)."""
from __future__ import annotations

import json
import urllib.parse
from typing import Any

from ..audio import sample_count, slice_audio, to_wav_bytes
from ..credentials import get_secret
from .base import Engine, TranscriptionError
from .net import http_post

_AZURE_CHUNK_SECONDS = 55


class AzureSpeechEngine(Engine):
    name = "azure"
    is_cloud = True

    def __init__(self, cfg: dict):
        self._ac = cfg["azure"]

    def _creds(self) -> tuple[str, str]:
        key_env = self._ac["key_env"]
        reg_env = self._ac["region_env"]
        return get_secret(key_env, key_env), get_secret(reg_env, reg_env)

    def describe(self) -> str:
        key, region = self._creds()
        ok = bool(key) and bool(region)
        return f"Azure Speech (سحابي) — اللغة: {self._ac['locale']} — الإعداد: {'مكتمل' if ok else 'ناقص'}"

    def health_check(self) -> tuple[bool, str]:
        key, region = self._creds()
        if not key or not region:
            return False, "مفتاح أو منطقة Azure غير مضبوطين"
        url = f"https://{region}.api.cognitive.microsoft.com/sts/v1.0/issueToken"
        try:
            http_post(url, b"", {"Ocp-Apim-Subscription-Key": key, "Content-Length": "0"}, min(10.0, float(self._ac["timeout"])))
            return True, f"متصل بخدمة Azure ({region})"
        except TranscriptionError as exc:
            return False, str(exc)

    def _transcribe_chunk(self, chunk: Any, samplerate: int, key: str, region: str) -> str:
        query = urllib.parse.urlencode({"language": self._ac["locale"], "format": "simple"})
        url = f"https://{region}.stt.speech.microsoft.com/speech/recognition/conversation/cognitiveservices/v1?{query}"
        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": f"audio/wav; codecs=audio/pcm; samplerate={samplerate}",
            "Accept": "application/json",
        }
        raw = http_post(url, to_wav_bytes(chunk, samplerate), headers, float(self._ac["timeout"]))
        try:
            data = json.loads(raw.decode("utf-8"))
        except ValueError as exc:
            raise TranscriptionError("استجابة غير مفهومة من Azure.") from exc
        status = data.get("RecognitionStatus")
        if status == "Success":
            return str(data.get("DisplayText", "")).strip()
        if status in ("NoMatch", "InitialSilenceTimeout"):
            return ""
        raise TranscriptionError(f"أعادت Azure الحالة: {status}")

    def transcribe(self, audio: Any, samplerate: int) -> str:
        key, region = self._creds()
        if not key or not region:
            raise TranscriptionError(
                "مفتاح أو منطقة Azure غير مضبوطين. أدخلهما من الإعدادات أو معالج الإعداد."
            )
        total = sample_count(audio)
        max_samples = _AZURE_CHUNK_SECONDS * samplerate
        if total <= max_samples:
            return self._transcribe_chunk(audio, samplerate, key, region)

        parts: list[str] = []
        for start in range(0, total, max_samples):
            chunk = slice_audio(audio, start, min(total, start + max_samples))
            part = self._transcribe_chunk(chunk, samplerate, key, region)
            if part:
                parts.append(part)
        return " ".join(parts).strip()
