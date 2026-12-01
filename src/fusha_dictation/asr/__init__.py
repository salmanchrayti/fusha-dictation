"""مصنع المحركات وسجل المزودين (local | openai | groq | azure)."""
from __future__ import annotations

from pathlib import Path

from ..constants import EDITION_OFFLINE, get_edition
from .base import Engine, ProviderSpec, TranscriptionError

PROVIDER_SPECS: dict[str, ProviderSpec] = {
    "openai": ProviderSpec(
        id="openai",
        label_ar="OpenAI (سحابي — gpt-4o-transcribe / whisper-1)",
        is_cloud=True,
        requires_api_key=True,
        privacy_note_ar="يُرسل الصوت إلى خوادم OpenAI عبر اتصال مشفّر HTTPS باستخدام مفتاحك الخاص.",
    ),
    "groq": ProviderSpec(
        id="groq",
        label_ar="Groq Whisper (سحابي سريع — whisper-large-v3)",
        is_cloud=True,
        requires_api_key=True,
        privacy_note_ar="يُرسل الصوت إلى خوادم Groq عبر HTTPS باستخدام مفتاحك الخاص.",
    ),
    "azure": ProviderSpec(
        id="azure",
        label_ar="Azure Speech (سحابي من Microsoft)",
        is_cloud=True,
        requires_api_key=True,
        privacy_note_ar="يُرسل الصوت إلى خدمة Azure Speech عبر HTTPS باستخدام مفتاحك ومنطقتك.",
    ),
    "local": ProviderSpec(
        id="local",
        label_ar="Moonshine Tiny Arabic (محلي على CPU — بلا إنترنت)",
        is_cloud=False,
        requires_api_key=False,
        privacy_note_ar="يعمل محلياً بالكامل ولا يغادر أي صوت جهازك بعد تنزيل النموذج.",
    ),
}


def privacy_note_for_engine(engine_id: str) -> str:
    """Return the active engine privacy notice without requiring GUI imports."""
    spec = PROVIDER_SPECS.get(engine_id)
    return spec.privacy_note_ar if spec else "لم يتم تحديد محرك التعرف."


def list_providers(edition: str | None = None) -> list[ProviderSpec]:
    ed = edition or get_edition()
    order = ("local", "openai", "groq", "azure") if ed == EDITION_OFFLINE else ("openai", "groq", "azure", "local")
    return [PROVIDER_SPECS[key] for key in order]


def create_engine(cfg: dict, models_dir: Path) -> Engine:
    name = cfg.get("engine", "openai")
    if name == "local":
        from .moonshine import MoonshineEngine
        return MoonshineEngine(cfg, models_dir)
    if name == "openai":
        from .openai_api import OpenAIEngine
        return OpenAIEngine(cfg, section="openai", display_name="OpenAI")
    if name == "groq":
        from .openai_api import OpenAIEngine
        return OpenAIEngine(cfg, section="groq", display_name="Groq")
    if name == "azure":
        from .azure_speech import AzureSpeechEngine
        return AzureSpeechEngine(cfg)
    raise TranscriptionError(f"محرك غير معروف: {name}")


__all__ = ["Engine", "ProviderSpec", "PROVIDER_SPECS", "TranscriptionError", "create_engine", "list_providers"]
