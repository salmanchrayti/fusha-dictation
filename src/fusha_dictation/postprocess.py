"""المعالجة اللاحقة للنص: ترقيم عربي، تنظيف، تقليل التكرار، فلترة هلوسات Whisper، استبدالات مخصصة."""
from __future__ import annotations

import re

_TATWEEL = "\u0640"
_ZERO_WIDTH = re.compile("[\u200b-\u200d\ufeff]")
_DIACRITICS = re.compile("[\u064B-\u065F\u0670]")
_ARABIC_CHAR = re.compile("[\u0621-\u064A]")
_CANON_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه"})
_E2W = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_W2E = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")


def _canon(s: str) -> str:
    s = _DIACRITICS.sub("", s).replace(_TATWEEL, "").translate(_CANON_MAP)
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


# عبارات تُنتجها نماذج Whisper غالباً عند الصمت/الضجيج (تُحذف إذا كانت هي كل الناتج).
_HALLU_EXACT = {
    _canon(p)
    for p in (
        "شكرا للمشاهدة",
        "شكرا على المشاهدة",
        "شكرا لكم على المشاهدة",
        "شكرا لمتابعتكم",
        "نراكم في الحلقة القادمة",
        "اشتركوا في القناة",
        "اشترك في القناة",
        "اشترك في القناة وفعل الجرس",
        "لا تنسوا الاشتراك في القناة",
        "thanks for watching",
        "thank you for watching",
    )
}
_HALLU_CONTAINS = [_canon("ترجمة نانسي قنقر"), "amara org", "subtitles by"]

# أوامر الترقيم المنطوقة (الأطول أولاً حتى لا تتداخل).
_SPOKEN = [
    ("علامة استفهام", "؟"),
    ("علامة تعجب", "!"),
    ("فاصلة منقوطة", "؛"),
    ("نقطتان رأسيتان", ":"),
    ("نقطتان", ":"),
    ("قوس مفتوح", "("),
    ("قوس مغلق", ")"),
    ("فاصلة", "،"),
    ("نقطة", "."),
    ("فقرة جديدة", "\n\n"),
    ("سطر جديد", "\n"),
]


def is_hallucination(text: str) -> bool:
    key = _canon(text)
    if not key:
        return True
    return key in _HALLU_EXACT or any(p in key for p in _HALLU_CONTAINS)


def apply_spoken_punctuation(text: str) -> str:
    for word, symbol in _SPOKEN:
        repl = symbol if symbol.startswith("\n") else (symbol if symbol == "(" else symbol + " ")
        pattern = r"[ \t]*(?<!\w)" + re.escape(word) + r"(?!\w)[ \t]*"
        text = re.sub(pattern, lambda _m, r=repl: r, text)
    return text


def collapse_repetitions(text: str) -> str:
    """يقلّص حلقات التكرار غير الطبيعية (3 مرات فأكثر) دون المساس بالتكرار المزدوج المقصود."""
    # تكرار كلمة واحدة 3+ مرات متتالية (مثل: "نعم نعم نعم نعم" -> "نعم")
    text = re.sub(r"\b([^\W\d_]{2,})(?:[ \t]+\1){2,}\b", r"\1", text)
    # تكرار عبارة من كلمتين أو ثلاث 3+ مرات متتالية
    text = re.sub(
        r"\b([^\W\d_]+(?:[ \t]+[^\W\d_]+){1,2})(?:[ \t,]+\1){2,}\b",
        r"\1",
        text,
    )
    return text


def normalize_punctuation(text: str) -> str:
    lines = text.splitlines()
    out_lines: list[str] = []
    ar = "\u0600-\u06FF"
    for line in lines:
        has_arabic = bool(_ARABIC_CHAR.search(line))
        if has_arabic:
            # داخل جملة عربية (حتى لو تخللتها كلمات إنجليزية)، نحوّل علامات الترقيم اللاتينية إلى عربية
            line = re.sub(r"(?<!\d),(?=\s|$)", "،", line)
            line = re.sub(r";(?=\s|$)", "؛", line)
            line = re.sub(r"(?<!\S)\?(?=\s|$)|(?<=[\w" + ar + r"])[ \t]*\?(?=\s|$|[)\]\"'])", "؟", line)
        else:
            line = re.sub(rf"(?<=[{ar}]),", "،", line)
            line = re.sub(rf"(?<=[{ar}]);", "؛", line)
            line = re.sub(rf"(?<=[{ar}])[ \t]*\?", "؟", line)

        line = re.sub(r"[،]{2,}", "،", line)
        line = re.sub(r"[؟]{2,}", "؟", line)
        line = re.sub(r"[؛]{2,}", "؛", line)
        line = re.sub(r"[ \t]+([،؛؟!.:])", r"\1", line)             # لا مسافة قبل علامة الترقيم
        line = re.sub(r"([،؛؟])(?=[\u0621-\u064AA-Za-z0-9])", r"\1 ", line)  # مسافة بعد الفاصلة/الاستفهام
        line = re.sub(r"\.(?=[\u0621-\u064A])", ". ", line)
        line = re.sub(r"\(\s+", "(", line)
        line = re.sub(r"\s+\)", ")", line)
        out_lines.append(line)
    return "\n".join(out_lines)


def process(text: str, cfg: dict) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    text = _ZERO_WIDTH.sub("", text).replace(_TATWEEL, "")

    if cfg.get("drop_hallucinations", True) and is_hallucination(text):
        return ""
    if cfg.get("collapse_repetitions", True):
        text = collapse_repetitions(text)
    if cfg.get("spoken_punctuation", False):
        text = apply_spoken_punctuation(text)

    for src, dst in (cfg.get("custom_replacements") or {}).items():
        if src:
            text = re.sub(r"(?<!\w)" + re.escape(src) + r"(?!\w)", lambda _m, d=dst: d, text)

    if cfg.get("normalize_punctuation", True):
        text = normalize_punctuation(text)
    if cfg.get("strip_diacritics", False):
        text = _DIACRITICS.sub("", text)

    digits = cfg.get("digits", "keep")
    if digits == "western":
        text = text.translate(_E2W)
    elif digits == "eastern":
        text = text.translate(_W2E)

    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return text.strip()
