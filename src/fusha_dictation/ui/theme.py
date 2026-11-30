"""ثوابت التصميم والخطوط والألوان الموحدة لواجهة صوت الفصحى على Windows."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..icons import find_app_icon_path

BG = "#f3f7f6"
SURFACE = "#ffffff"
SURFACE_ALT = "#eaf2f1"
BORDER = "#d6e5e2"
TEXT = "#102a2a"
MUTED = "#587170"
PRIMARY = "#087f72"
PRIMARY_HOVER = "#06675f"
DANGER = "#d9485f"
SUCCESS = "#15966d"
WARN = "#c58a32"

FONT_TITLE = ("Segoe UI", 18, "bold")
FONT_SUBTITLE = ("Segoe UI", 12, "bold")
FONT_BODY = ("Segoe UI", 10)
FONT_SMALL = ("Segoe UI", 9)
FONT_MONO = ("Consolas", 10)


def apply_window_icon(win: tk.Misc) -> None:
    """Apply the shared multi-resolution icon and a stable Windows taskbar AppID."""
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SalmanChrayti.FushaDictation.1")
    except Exception:
        pass
    try:
        ico = find_app_icon_path()
        if ico and ico.is_file():
            win.iconbitmap(default=str(ico))
            # Tk's iconbitmap can select a small ICO frame on some Windows builds.
            # Supply high-resolution RGBA images as well for the taskbar/title bar.
            from PIL import Image, ImageTk
            source = Image.open(ico)
            photos = []
            for size in (64, 256):
                frame = source.copy().convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
                photos.append(ImageTk.PhotoImage(frame, master=win))
            win.iconphoto(True, *photos)
            win._fusha_icon_photos = photos
    except Exception:
        pass


def configure_ttk_theme(root: tk.Tk) -> None:
    style = ttk.Style(root)
    try:
        style.theme_use("vista")
    except Exception:
        try:
            style.theme_use("clam")
        except Exception:
            pass
    style.configure("TFrame", background=BG)
    style.configure("Card.TFrame", background=SURFACE)
    style.configure("TLabel", background=BG, foreground=TEXT, font=FONT_BODY)
    style.configure("Card.TLabel", background=SURFACE, foreground=TEXT, font=FONT_BODY)
    style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=FONT_SMALL)
    style.configure("CardMuted.TLabel", background=SURFACE, foreground=MUTED, font=FONT_SMALL)
    style.configure("TNotebook", background=BG)
    style.configure("TNotebook.Tab", padding=(14, 8), font=("Segoe UI", 10, "bold"))
    style.map("TNotebook.Tab", background=[("selected", SURFACE)], foreground=[("selected", PRIMARY)])


def center_window(win: tk.Toplevel, width: int, height: int) -> None:
    win.update_idletasks()
    sw = win.winfo_screenwidth()
    sh = win.winfo_screenheight()
    x = max(20, (sw - width) // 2)
    y = max(20, (sh - height) // 2)
    win.geometry(f"{width}x{height}+{x}+{y}")


def make_card(parent: tk.Misc, padx: int = 16, pady: int = 12) -> tk.Frame:
    frame = tk.Frame(parent, bg=SURFACE, highlightbackground=BORDER, highlightthickness=1, padx=padx, pady=pady)
    return frame
