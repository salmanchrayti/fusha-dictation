"""إدارة الإعدادات: قيم افتراضية + ملف JSON محلي + ملف .env (المفاتيح الفعلية في Credential Manager)."""
from __future__ import annotations

import copy
import json
import logging
import math
import os
import time
from pathlib import Path
from typing import Any

from .constants import APP_ID, EDITION_OFFLINE, get_edition

log = logging.getLogger(__name__)

ENGINES = ("local", "openai", "groq", "azure")

# سياق توجيهي بالفصحى: بدون تشكيل (حتى لا يميل النموذج لإخراج نص مشكَّل)،
# وبعلامات ترقيم عربية، ليشجّع الإملاء الفصيح والترقيم.
DEFAULT_PROMPT = (
    "بسم الله الرحمن الرحيم. هذا نص مكتوب باللغة العربية الفصحى، بإملاء سليم "
    "وعلامات ترقيم صحيحة. هل فهمت المقصود؟ نعم، سأنجز العمل غدا إن شاء الله."
)

DEFAULT_CONFIG: dict[str, Any] = {
    "setup_completed": False,
    "hotkey": "ctrl+alt+space",
    "engine": "openai",  # local | openai | groq | azure (يُضبط حسب الإصدار عند الإنشاء)
    "language": "ar",
    "initial_prompt": DEFAULT_PROMPT,
    "hotwords": [],  # كلمات/أسماء تريد ترجيحها (محلي فقط)
    "audio": {
        "samplerate": 16000,
        "input_device": None,  # None = الافتراضي، أو رقم/اسم الجهاز
        "max_seconds": 120,
        "min_seconds": 0.4,
        "silence_rms": 0.003,
    },
    "local": {
        "model_size": "moonshine-tiny-ar",  # النموذج العربي الصغير الثابت
        "device": "auto",  # auto | cpu | cuda
        "compute_type": "auto",  # auto | int8 | float16 | ...
        "beam_size": 5,
        "vad_filter": True,
        "cpu_threads": 0,
        "model_dir": "",  # فارغ = %APPDATA%\\FushaDictation\\models
        "allow_model_download": False,  # يتطلب موافقة صريحة من المستخدم قبل تنزيل النماذج الكبيرة
    },
    "openai": {
        "model": "gpt-4o-transcribe",  # أو whisper-1
        "api_key_env": "OPENAI_API_KEY",
        "base_url": "https://api.openai.com/v1",
        "timeout": 60,
    },
    "groq": {
        "model": "whisper-large-v3",
        "api_key_env": "GROQ_API_KEY",
        "base_url": "https://api.groq.com/openai/v1",
        "timeout": 30,
    },
    "azure": {
        "key_env": "AZURE_SPEECH_KEY",
        "region_env": "AZURE_SPEECH_REGION",
        "locale": "ar-SA",
        "timeout": 30,
    },
    "injection": {
        "mode": "paste",  # paste = لصق عبر الحافظة | type = كتابة حرفية بدون حافظة
        "paste_delay_ms": 300,
        "append_space": True,
        "restore_clipboard": True,
    },
    "postprocess": {
        "normalize_punctuation": True,
        "spoken_punctuation": False,  # "نقطة" → "." ، "فاصلة" → "،" ...
        "strip_diacritics": False,
        "digits": "keep",  # keep | western | eastern
        "drop_hallucinations": True,
        "collapse_repetitions": True,
        "custom_replacements": {},  # {"كلمة لهجية": "مقابلها الفصيح"}
        "proofread": {
            "enabled": False,
            "provider": "openai",
            "model": "gpt-4o-mini",
            "timeout": 15,
        },
    },
    "ui": {
        "overlay": True,
        "notifications": True,
        "sounds": True,
        "start_minimized": True,
    },
    "startup": {
        "launch_on_boot": False,
    },
    "history": {"enabled": True, "max_entries": 200},
}


def default_engine_for_edition(edition: str | None = None) -> str:
    ed = edition or get_edition()
    return "local" if ed == EDITION_OFFLINE else "openai"


def build_default_config(edition: str | None = None) -> dict[str, Any]:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    ed = edition or get_edition()
    cfg["engine"] = default_engine_for_edition(ed)
    if ed == EDITION_OFFLINE:
        cfg["local"]["model_size"] = "moonshine-tiny-ar"
    return cfg


def data_dir() -> Path:
    override = os.environ.get("FUSHA_DATA_DIR")
    base = Path(override) if override else Path(os.environ.get("APPDATA") or Path.home()) / APP_ID
    base.mkdir(parents=True, exist_ok=True)
    return base


def config_path() -> Path:
    return data_dir() / "config.json"


def history_path() -> Path:
    return data_dir() / "history.jsonl"


def logs_dir() -> Path:
    p = data_dir() / "logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def models_dir(cfg: dict) -> Path:
    custom = (cfg.get("local", {}).get("model_dir") or "").strip()
    p = Path(custom) if custom else data_dir() / "models"
    p.mkdir(parents=True, exist_ok=True)
    return p


def deep_merge(base: dict, override: dict) -> dict:
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            deep_merge(base[key], value)
        else:
            base[key] = value
    return base


def save_config(cfg: dict) -> None:
    path = config_path()
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def _boolean(value: Any, default: bool) -> bool:
    return value if isinstance(value, bool) else default


def _number(value: Any, default: float, minimum: float, maximum: float) -> float:
    if isinstance(value, bool):
        return default
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(result):
        return default
    return min(maximum, max(minimum, result))


def _validate_config(cfg: dict) -> dict:
    """يردّ القيم غير الصالحة إلى حدود آمنة قبل أن تصل إلى وحدات التطبيق."""
    defaults = build_default_config()
    for section in ("audio", "local", "openai", "groq", "azure", "injection", "postprocess", "ui", "startup", "history"):
        if not isinstance(cfg.get(section), dict):
            log.warning("قسم الإعدادات %s غير صالح؛ ستُستخدم قيمه الافتراضية.", section)
            cfg[section] = copy.deepcopy(defaults[section])

    cfg["setup_completed"] = _boolean(cfg.get("setup_completed"), False)

    if cfg.get("engine") not in ENGINES:
        fallback = default_engine_for_edition()
        log.warning("محرك غير معروف %r؛ سيُستخدم %s.", cfg.get("engine"), fallback)
        cfg["engine"] = fallback

    if not isinstance(cfg.get("hotkey"), str) or not cfg["hotkey"].strip():
        cfg["hotkey"] = defaults["hotkey"]
    if not isinstance(cfg.get("language"), str) or not cfg["language"].strip():
        cfg["language"] = "ar"
    else:
        cfg["language"] = cfg["language"].strip().split("-", 1)[0].lower()

    audio = cfg["audio"]
    audio["samplerate"] = 16000
    audio["max_seconds"] = _number(audio.get("max_seconds"), 120, 1, 3600)
    audio["min_seconds"] = _number(audio.get("min_seconds"), 0.4, 0.1, audio["max_seconds"])
    audio["silence_rms"] = _number(audio.get("silence_rms"), 0.003, 0.0, 1.0)
    device = audio.get("input_device")
    if device is not None and (isinstance(device, bool) or not isinstance(device, (str, int))):
        audio["input_device"] = None

    local = cfg["local"]
    if local.get("model_size") != "moonshine-tiny-ar":
        local["model_size"] = "moonshine-tiny-ar"
    if local.get("device") not in ("auto", "cpu", "cuda"):
        local["device"] = "auto"
    if not isinstance(local.get("compute_type"), str) or not local["compute_type"].strip():
        local["compute_type"] = "auto"
    local["beam_size"] = int(_number(local.get("beam_size"), 5, 1, 20))
    local["cpu_threads"] = int(_number(local.get("cpu_threads"), 0, 0, 128))
    local["vad_filter"] = _boolean(local.get("vad_filter"), True)
    local["allow_model_download"] = _boolean(local.get("allow_model_download"), False)
    local["model_dir"] = local.get("model_dir") if isinstance(local.get("model_dir"), str) else ""

    for section, timeout_default in (("openai", 60), ("groq", 30), ("azure", 30)):
        values = cfg[section]
        values["timeout"] = _number(values.get("timeout"), timeout_default, 1, 600)
    for section, keys in (
        ("openai", ("model", "api_key_env", "base_url")),
        ("groq", ("model", "api_key_env", "base_url")),
        ("azure", ("key_env", "region_env", "locale")),
    ):
        for key in keys:
            if not isinstance(cfg[section].get(key), str) or not cfg[section][key].strip():
                cfg[section][key] = defaults[section][key]
    cfg["openai"]["base_url"] = cfg["openai"]["base_url"].rstrip("/")
    cfg["groq"]["base_url"] = cfg["groq"]["base_url"].rstrip("/")

    injection = cfg["injection"]
    if injection.get("mode") not in ("paste", "type"):
        injection["mode"] = "paste"
    injection["paste_delay_ms"] = _number(injection.get("paste_delay_ms"), 300, 0, 5000)
    for key in ("append_space", "restore_clipboard"):
        injection[key] = _boolean(injection.get(key), defaults["injection"][key])

    post = cfg["postprocess"]
    if post.get("digits") not in ("keep", "western", "eastern"):
        post["digits"] = "keep"
    for key in ("normalize_punctuation", "spoken_punctuation", "strip_diacritics", "drop_hallucinations", "collapse_repetitions"):
        post[key] = _boolean(post.get(key), defaults["postprocess"][key])
    if not isinstance(post.get("custom_replacements"), dict):
        post["custom_replacements"] = {}
    post["custom_replacements"] = {
        str(k): str(v) for k, v in post["custom_replacements"].items()
        if isinstance(k, str) and isinstance(v, str)
    }
    if not isinstance(post.get("proofread"), dict):
        post["proofread"] = copy.deepcopy(defaults["postprocess"]["proofread"])
    pr = post["proofread"]
    pr["enabled"] = _boolean(pr.get("enabled"), False)
    if pr.get("provider") not in ("openai", "groq"):
        pr["provider"] = "openai"
    if not isinstance(pr.get("model"), str) or not pr["model"].strip():
        pr["model"] = "gpt-4o-mini"
    pr["timeout"] = _number(pr.get("timeout"), 15, 3, 120)

    for key in ("overlay", "notifications", "sounds", "start_minimized"):
        cfg["ui"][key] = _boolean(cfg["ui"].get(key), defaults["ui"][key])
    cfg["startup"]["launch_on_boot"] = _boolean(cfg["startup"].get("launch_on_boot"), False)
    cfg["history"]["enabled"] = _boolean(cfg["history"].get("enabled"), True)
    cfg["history"]["max_entries"] = int(_number(cfg["history"].get("max_entries"), 200, 0, 10000))
    if not isinstance(cfg.get("initial_prompt"), str):
        cfg["initial_prompt"] = defaults["initial_prompt"]
    if not isinstance(cfg.get("hotwords"), list):
        cfg["hotwords"] = []
    cfg["hotwords"] = [word.strip() for word in cfg["hotwords"] if isinstance(word, str) and word.strip()]
    return cfg


def load_config() -> dict:
    path = config_path()
    cfg = build_default_config()
    if path.exists():
        try:
            user = json.loads(path.read_text(encoding="utf-8-sig"))
            if not isinstance(user, dict):
                raise ValueError("الملف يجب أن يحتوي كائن JSON")
            deep_merge(cfg, user)
        except (OSError, ValueError) as exc:
            log.error("ملف الإعدادات تالف (%s). سيُنشأ ملف جديد ونُبقي نسخة من القديم.", exc)
            try:
                path.replace(path.with_suffix(f".bad-{int(time.time())}.json"))
            except OSError:
                pass
            save_config(cfg)
    else:
        save_config(cfg)
    before = copy.deepcopy(cfg)
    validated = _validate_config(cfg)
    if validated != before:
        save_config(validated)
    return validated


def load_env() -> None:
    """يقرأ ملفات .env (إن وُجدت) إلى متغيرات البيئة دون استبدال الموجود أصلاً."""
    for path in (data_dir() / ".env", Path.cwd() / ".env"):
        try:
            if not path.is_file():
                continue
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, value = line.partition("=")
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        except OSError:
            continue
