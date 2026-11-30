"""توليد أيقونة موحّدة حديثة لـ صوت الفصحى بأحجام وألوان الحالات المختلفة."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw

from .constants import APP_ID


def make_icon(color: str = "#0f766e", size: int = 64) -> Image.Image:
    """أيقونة زمردية أنيقة بميكروفون عاجي وقوس ذهبي وموجة صوتية."""
    s = 256
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    # خلفية متدرجة داخل مربع دائري الزوايا.
    grad = Image.new("RGBA", (s, s))
    px = grad.load()
    try:
        base = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
    except (ValueError, TypeError):
        base = (15, 118, 110)
    for y in range(s):
        for x in range(s):
            t = (x + y) / (2 * (s - 1))
            px[x, y] = (int(base[0] * (0.72 + 0.18 * t)), int(base[1] * (0.78 + 0.18 * t)), int(base[2] * (0.72 + 0.20 * t)), 255)
    mask = Image.new("L", (s, s), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle((8, 8, s - 8, s - 8), radius=58, fill=255)
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((13, 13, s - 13, s - 13), radius=53, outline=(120, 255, 226, 180), width=3)
    d.rounded_rectangle((19, 19, s - 19, s - 19), radius=48, outline=(255, 255, 255, 35), width=2)
    # قوس ذهبي يحيط بالميكروفون.
    d.arc((28, 24, 228, 232), start=105, end=310, fill=(244, 199, 105, 255), width=12)
    d.arc((36, 32, 220, 224), start=108, end=306, fill=(255, 231, 169, 220), width=3)
    # موجات صوتية جانبية.
    for x, heights in ((55, (18, 34, 50, 34, 18)), (201, (18, 34, 50, 34, 18))):
        direction = 1 if x < 128 else -1
        for i, h in enumerate(heights):
            xx = x + direction * i * 10
            d.rounded_rectangle((xx - 3, 128 - h // 2, xx + 3, 128 + h // 2), radius=3, fill=(83, 232, 204, 235))
    # جسم الميكروفون.
    d.rounded_rectangle((99, 49, 157, 151), radius=29, fill=(250, 252, 255, 255), outline=(229, 239, 241, 255), width=3)
    for yy in (78, 94, 110):
        d.rounded_rectangle((111, yy, 145, yy + 5), radius=3, fill=(10, 104, 91, 255))
    d.arc((78, 91, 178, 190), start=0, end=180, fill=(250, 252, 255, 255), width=11)
    d.line((128, 181, 128, 207), fill=(250, 252, 255, 255), width=10)
    d.rounded_rectangle((95, 201, 161, 216), radius=7, fill=(250, 252, 255, 255))
    return img.resize((size, size), Image.Resampling.LANCZOS)


def icon_ico_bytes(color: str = "#0f766e") -> bytes:
    buf = io.BytesIO()
    make_icon(color, 256).save(
        buf,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return buf.getvalue()


def find_app_icon_path() -> Path | None:
    """يبحث عن ملف assets/icon.ico في التثبيت أو المستودع أو ينشئ نسخة مؤقتة في مجلد البيانات."""
    import sys

    candidates = []
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / "assets" / "icon.ico")
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            candidates.append(Path(meipass) / "assets" / "icon.ico")
    here = Path(__file__).resolve()
    candidates.append(here.parents[2] / "assets" / "icon.ico")
    for cand in candidates:
        if cand.is_file():
            return cand

    try:
        import os
        base = Path(os.environ.get("FUSHA_DATA_DIR") or os.environ.get("APPDATA") or Path.home()) / APP_ID
        base.mkdir(parents=True, exist_ok=True)
        out = base / "app.ico"
        if not out.is_file():
            out.write_bytes(icon_ico_bytes())
        return out
    except Exception:
        return None
