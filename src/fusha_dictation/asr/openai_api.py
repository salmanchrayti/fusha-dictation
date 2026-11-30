"""التعرف عبر واجهة OpenAI أو المزودات المتوافقة (مثل Groq). يُرسل الصوت إلى الخدمة السحابية."""
from __future__ import annotations

import json
from typing import Any

from ..audio import sample_count, slice_audio, to_wav_bytes
from ..credentials import get_secret
from .base import Engine, TranscriptionError
from .net import encode_multipart, http_get, http_post

# حد الأمان لحجم الملف الواحد (~18 ميجا، أي ~9 دقائق بتردد 16kHz PCM16 لتفادي حد 25MB).
_MAX_CHUNK_SECONDS = 540


class OpenAIEngine(Engine):
    is_cloud = True

    def __init__(self, cfg: dict, section: str = "openai", display_name: str = "OpenAI"):
        self.name = section
        self._section = section
        self._display_name = display_name
        self._oc = cfg[section]
        self._language = cfg.get("language") or "ar"
        self._prompt = (cfg.get("initial_prompt") or "").strip()

    def _api_key(self) -> str:
        env_var = self._oc["api_key_env"]
        return get_secret(env_var, env_var)

    def describe(self) -> str:
        has_key = bool(self._api_key())
        return (
            f"{self._display_name} (سحابي) — النموذج: {self._oc['model']} — "
            f"المفتاح: {'محفوظ' if has_key else 'غير مضبوط'}"
        )

    def health_check(self) -> tuple[bool, str]:
        key = self._api_key()
        if not key:
            return False, f"مفتاح {self._display_name} غير مضبوط"
        url = self._oc["base_url"].rstrip("/") + "/models"
        try:
            http_get(url, {"Authorization": f"Bearer {key}"}, min(10.0, float(self._oc["timeout"])))
            return True, f"متصل بخدمة {self._display_name}"
        except TranscriptionError as exc:
            return False, str(exc)

    def _transcribe_chunk(self, chunk: Any, samplerate: int, key: str) -> str:
        model = self._oc["model"]
        fields = {"model": model, "language": self._language, "response_format": "json"}
        if self._prompt:
            fields["prompt"] = self._prompt
        if model.startswith("whisper"):
            fields["temperature"] = "0"
        body, ctype = encode_multipart(fields, {"file": ("audio.wav", to_wav_bytes(chunk, samplerate), "audio/wav")})
        url = self._oc["base_url"].rstrip("/") + "/audio/transcriptions"
        raw = http_post(url, body, {"Authorization": f"Bearer {key}", "Content-Type": ctype}, float(self._oc["timeout"]))
        try:
            return str(json.loads(raw.decode("utf-8")).get("text", "")).strip()
        except ValueError as exc:
            raise TranscriptionError(f"استجابة غير مفهومة من خدمة {self._display_name}.") from exc

    def transcribe(self, audio: Any, samplerate: int) -> str:
        key = self._api_key()
        if not key:
            raise TranscriptionError(
                f"لم يُعثر على مفتاح {self._display_name}. أدخله من الإعدادات أو معالج الإعداد "
                f"(أو عيّن {self._oc['api_key_env']})."
            )
        total = sample_count(audio)
        max_samples = _MAX_CHUNK_SECONDS * samplerate
        if total <= max_samples:
            return self._transcribe_chunk(audio, samplerate, key)

        parts: list[str] = []
        for start in range(0, total, max_samples):
            chunk = slice_audio(audio, start, min(total, start + max_samples))
            part = self._transcribe_chunk(chunk, samplerate, key)
            if part:
                parts.append(part)
        return " ".join(parts).strip()
