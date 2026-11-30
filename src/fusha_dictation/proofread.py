"""تصحيح لغوي وإملائي اختياري (معطّل افتراضياً ومنفصل تماماً عن التعرف الصوتي)."""
from __future__ import annotations

import json
import logging

from .asr.net import http_post
from .credentials import get_secret

log = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "أنت مدقق إملائي للغة العربية الفصحى. صحّح الأخطاء الإملائية وعلامات الترقيم فقط "
    "دون تغيير المعنى أو حذف أي معلومة أو إعادة صياغة الجمل أو إضافة تشكيل إلزامي. "
    "أعد النص المصحح فقط دون أي شرح."
)


def maybe_proofread(text: str, cfg: dict) -> str:
    """يطبق التصحيح اللغوي فقط إذا فعّله المستخدم صراحةً، وإلا يعيد النص كما هو دون تأخير."""
    pr = cfg.get("postprocess", {}).get("proofread") or {}
    if not pr.get("enabled", False) or not text.strip():
        return text

    provider = pr.get("provider", "openai")
    section = cfg.get(provider) or cfg.get("openai") or {}
    env_var = section.get("api_key_env", "OPENAI_API_KEY")
    key = get_secret(env_var, env_var)
    if not key:
        return text

    base_url = str(section.get("base_url", "https://api.openai.com/v1")).rstrip("/")
    model = str(pr.get("model") or "gpt-4o-mini")
    timeout = float(pr.get("timeout", 15))
    payload = json.dumps(
        {
            "model": model,
            "temperature": 0.0,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": text},
            ],
        }
    ).encode("utf-8")

    try:
        raw = http_post(
            f"{base_url}/chat/completions",
            payload,
            {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            timeout,
        )
        data = json.loads(raw.decode("utf-8"))
        choice = (data.get("choices") or [{}])[0]
        cleaned = str(choice.get("message", {}).get("content", "")).strip()
        if cleaned and len(cleaned) >= max(1, len(text) // 3):
            return cleaned
    except Exception as exc:
        log.warning("تعذر التصحيح اللغوي الاختياري؛ سيُستخدم النص الأصلي (%s)", exc)
    return text
