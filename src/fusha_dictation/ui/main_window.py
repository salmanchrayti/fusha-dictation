"""النافذة الرئيسية لـ صوت الفصحى — تصميم Windows حديث وبسيط."""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk

from .. import config
from ..asr import PROVIDER_SPECS, privacy_note_for_engine
from ..audio import find_device_position, list_input_devices
from ..constants import APP_NAME_AR, APP_NAME_EN, AUTHOR, AUTHOR_AR, VERSION, edition_label
from ..hotkeys import format_hotkey
from ..states import State
from .theme import (
    BG,
    BORDER,
    DANGER,
    FONT_BODY,
    FONT_SMALL,
    FONT_SUBTITLE,
    FONT_TITLE,
    MUTED,
    PRIMARY,
    SUCCESS,
    SURFACE,
    SURFACE_ALT,
    TEXT,
    apply_window_icon,
    center_window,
    make_card,
)


class MainWindow:
    def __init__(self, root: tk.Tk, controller, on_close_to_tray):
        self.root = root
        self.c = controller
        self.on_close_to_tray = on_close_to_tray

        self.win = tk.Toplevel(root)
        self.win.title(f"{APP_NAME_AR} — {APP_NAME_EN}")
        self.win.configure(bg=BG)
        self.win.minsize(640, 500)
        apply_window_icon(self.win)
        self.win.protocol("WM_DELETE_WINDOW", self._hide_to_tray)

        self._lang_var = tk.StringVar(value=controller.cfg.get("language", "ar"))
        self._cloud_status_var = tk.StringVar(value="انقر «فحص الاتصال» للتحقق")

        self._build_ui()
        self.refresh()
        center_window(self.win, 760, 610)

    def show(self) -> None:
        if self.win.winfo_exists():
            self.refresh()
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()

    def _hide_to_tray(self) -> None:
        self.win.withdraw()
        self.on_close_to_tray()

    def _build_ui(self) -> None:
        # الشريط العلوي
        hdr = tk.Frame(self.win, bg=PRIMARY, padx=22, pady=14)
        hdr.pack(fill="x")
        top_row = tk.Frame(hdr, bg=PRIMARY)
        top_row.pack(fill="x")
        self.state_pill = tk.Label(top_row, text="جاهز", bg="#15966d", fg="white", font=FONT_SMALL, padx=12, pady=4)
        self.state_pill.pack(side="left")
        brand = tk.Frame(top_row, bg=PRIMARY)
        brand.pack(side="right")
        try:
            from PIL import ImageTk
            from ..icons import make_icon
            self.brand_image = ImageTk.PhotoImage(make_icon("#087f72", 46))
            tk.Label(brand, image=self.brand_image, bg=PRIMARY).pack(side="right", padx=(0, 10))
        except Exception:
            pass
        tk.Label(brand, text=f"{APP_NAME_AR} — {APP_NAME_EN}", bg=PRIMARY, fg="white", font=FONT_TITLE, anchor="e").pack(side="right")

        tk.Label(
            hdr,
            text=f"Developer: {AUTHOR}    |    المطوّر: {AUTHOR_AR}",
            bg=PRIMARY, fg="#fff0c2", font=("Segoe UI", 9, "bold"), anchor="e",
        ).pack(fill="x", pady=(5, 0))

        self.lbl_header_privacy = tk.Label(
            hdr, text="", bg=PRIMARY, fg="#d7f5ef", font=FONT_SMALL, anchor="e",
        )
        self.lbl_header_privacy.pack(fill="x", pady=(7, 0))

        body = tk.Frame(self.win, bg=BG, padx=20, pady=14)
        body.pack(fill="both", expand=True)

        # بطاقة الحالة والتحكم
        status_card = make_card(body, padx=18, pady=14)
        status_card.pack(fill="x", pady=(0, 12))
        tk.Label(
            status_card,
            text="ابدأ الإملاء في أي مكان تكتب فيه",
            bg=SURFACE, fg=PRIMARY, font=FONT_SUBTITLE, anchor="e",
        ).pack(fill="x", pady=(0, 5))
        tk.Label(
            status_card,
            text="ضع مؤشر الكتابة في Word أو المفكرة أو المتصفح، ثم فعّل الميكروفون. سيُدرج النص في موضع المؤشر.",
            bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e", justify="right", wraplength=680,
        ).pack(fill="x", pady=(0, 8))

        self.lbl_app_state = tk.Label(status_card, text="", bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e")
        self.lbl_mic = tk.Label(status_card, text="", bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e")
        self.lbl_engine = tk.Label(status_card, text="", bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e")
        self.lbl_privacy = tk.Label(status_card, text="", bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e", wraplength=610, justify="right")
        for lbl in (self.lbl_app_state, self.lbl_mic, self.lbl_engine, self.lbl_privacy):
            lbl.pack(fill="x", pady=2)

        cloud_row = tk.Frame(status_card, bg=SURFACE)
        cloud_row.pack(fill="x", pady=(6, 0))
        self.cloud_btn = tk.Button(
            cloud_row, text="فحص الاتصال السحابي", command=self._check_cloud,
            bg=SURFACE_ALT, fg=PRIMARY, relief="solid", bd=1, font=FONT_SMALL, padx=10, pady=2, cursor="hand2"
        )
        self.cloud_btn.pack(side="left")
        self.cloud_lbl = tk.Label(cloud_row, textvariable=self._cloud_status_var, bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e")
        self.cloud_lbl.pack(side="right")

        # أزرار الإملاء واللغة
        ctrl_card = make_card(body)
        ctrl_card.pack(fill="x", pady=(0, 12))

        btn_bar = tk.Frame(ctrl_card, bg=SURFACE)
        btn_bar.pack(fill="x")
        self.btn_toggle = tk.Button(
            btn_bar, text="بدء الإملاء", command=self.c.toggle,
            bg=PRIMARY, fg="white", relief="flat", font=("Segoe UI", 11, "bold"), padx=24, pady=10, cursor="hand2"
        )
        self.btn_toggle.pack(side="right")

        tk.Button(
            btn_bar, text="اختبار سريع (4 ثوانٍ)", command=self.c.run_test,
            bg=SURFACE_ALT, fg=TEXT, relief="flat", bd=0, font=FONT_BODY, padx=14, pady=9, cursor="hand2"
        ).pack(side="right", padx=8)

        tk.Button(
            btn_bar, text="الإعدادات", command=self.c.open_settings,
            bg=SURFACE_ALT, fg=TEXT, relief="flat", bd=0, font=FONT_BODY, padx=14, pady=9, cursor="hand2"
        ).pack(side="left")
        tk.Button(
            btn_bar, text="معالج الإعداد", command=self.c.open_wizard,
            bg=SURFACE_ALT, fg=PRIMARY, relief="solid", bd=1, font=FONT_BODY, padx=12, pady=8, cursor="hand2"
        ).pack(side="left", padx=(0, 8))

        lang_row = tk.Frame(ctrl_card, bg=SURFACE)
        lang_row.pack(fill="x", pady=(10, 0))
        tk.Label(lang_row, text="لغة التعرف:", bg=SURFACE, fg=TEXT, font=FONT_BODY).pack(side="right")
        lang_cb = ttk.Combobox(
            lang_row,
            values=["ar", "ar-SA", "ar-EG", "ar-AE", "ar-MA"],
            textvariable=self._lang_var,
            state="readonly",
            width=12,
        )
        lang_cb.pack(side="right", padx=8)
        lang_cb.bind("<<ComboboxSelected>>", self._on_lang_change)
        tk.Button(
            lang_row, text="عن البرنامج", command=self.c.open_about,
            bg=SURFACE, fg=MUTED, relief="flat", font=FONT_SMALL, cursor="hand2"
        ).pack(side="left")

        # السجل الأخير
        hist_card = make_card(body)
        hist_card.pack(fill="both", expand=True)
        hist_hdr = tk.Frame(hist_card, bg=SURFACE)
        hist_hdr.pack(fill="x", pady=(0, 6))
        tk.Label(hist_hdr, text="سجل آخر عمليات الإملاء", bg=SURFACE, fg=TEXT, font=FONT_SUBTITLE).pack(side="right")
        tk.Button(
            hist_hdr, text="نسخ آخر نص", command=self._copy_latest,
            bg=SURFACE_ALT, fg=PRIMARY, relief="flat", font=FONT_SMALL, padx=10, pady=2, cursor="hand2"
        ).pack(side="left")

        self.hist_box = tk.Text(hist_card, height=7, wrap="word", font=("Segoe UI", 11), bg=SURFACE_ALT, relief="flat", padx=10, pady=8)
        self.hist_box.tag_configure("meta", justify="right", foreground=MUTED, font=FONT_SMALL)
        self.hist_box.tag_configure("body", justify="right", foreground=TEXT)
        self.hist_box.pack(fill="both", expand=True)
        self.hist_box.config(state="disabled")

        footer = tk.Frame(self.win, bg=SURFACE_ALT, padx=20, pady=8, highlightbackground=BORDER, highlightthickness=1)
        footer.pack(fill="x", side="bottom")
        tk.Label(
            footer,
            text=f"إغلاق هذه النافذة يُبقي التطبيق يعمل في شريط المهام (System Tray). للخروج الكامل اختر «خروج» من القائمة.  |  تم تطويره بواسطة {AUTHOR_AR} · Developed by {AUTHOR}",
            bg=SURFACE_ALT, fg=MUTED, font=FONT_SMALL, anchor="e",
        ).pack(fill="x")

    def _on_lang_change(self, _evt=None) -> None:
        lang = self._lang_var.get().strip() or "ar"
        self.c.cfg["language"] = lang
        config.save_config(self.c.cfg)
        self.c.reload()

    def _check_cloud(self) -> None:
        self._cloud_status_var.set("جاري التحقق…")

        def worker():
            eng = self.c._engine
            if eng is None:
                ok, msg = False, "المحرك غير مهيأ"
            else:
                ok, msg = eng.health_check()
            if self.win.winfo_exists():
                self.win.after(0, lambda: self._set_cloud_msg(ok, msg))

        threading.Thread(target=worker, daemon=True).start()

    def _set_cloud_msg(self, ok: bool, msg: str) -> None:
        self._cloud_status_var.set(("✓ " if ok else "✕ ") + msg)
        self.cloud_lbl.config(fg=SUCCESS if ok else DANGER)

    def _copy_latest(self) -> None:
        items = self.c.history.recent(1)
        if items:
            self.root.clipboard_clear()
            self.root.clipboard_append(items[-1].get("text", ""))

    def refresh(self) -> None:
        if not self.win.winfo_exists():
            return
        c = self.c
        state = c.state
        self.state_pill.config(text=state.label, bg=state.color)
        self.lbl_app_state.config(text=f"حالة التطبيق: {state.label}  ·  الاختصار: {format_hotkey(c.cfg['hotkey'])}")

        devs = list_input_devices()
        mic_text = "غير متاح — لم يُكتشف ميكروفون"
        if devs:
            cur = c.cfg["audio"].get("input_device")
            mic_text = devs[find_device_position(devs, cur)].name
        self.lbl_mic.config(text=f"الميكروفون: {mic_text}")

        eng_desc = c._engine.describe() if c._engine else "غير مهيأ"
        self.lbl_engine.config(text=f"محرك التعرف: {eng_desc}")
        engine_id = c.cfg.get("engine", "local")
        spec = PROVIDER_SPECS.get(engine_id)
        self.lbl_privacy.config(text=f"الخصوصية: {privacy_note_for_engine(engine_id)}")
        if spec and spec.is_cloud:
            provider = {"openai": "OpenAI", "groq": "Groq", "azure": "Microsoft Azure"}.get(engine_id, spec.label_ar)
            header_privacy = f"إملاء عربي سحابي · يُرسل الصوت إلى {provider}"
        else:
            header_privacy = "إملاء عربي محلي · يعمل دون إنترنت"
        self.lbl_header_privacy.config(text=f"{header_privacy}  |  الإصدار {VERSION} · {edition_label()}")
        if c._engine and getattr(c._engine, "is_cloud", False):
            self.cloud_btn.config(state="normal")
        else:
            self.cloud_btn.config(state="disabled")
            self._cloud_status_var.set("يعمل محلياً — لا يحتاج اتصالاً سحابياً")

        if state == State.LISTENING:
            self.btn_toggle.config(text="إيقاف الإملاء", bg=DANGER)
        elif state == State.PROCESSING:
            self.btn_toggle.config(text="جاري المعالجة…", bg="#d97706")
        else:
            self.btn_toggle.config(text="بدء الإملاء", bg=PRIMARY)

        self._lang_var.set(c.cfg.get("language", "ar"))

        items = c.history.recent(15)
        self.hist_box.config(state="normal")
        self.hist_box.delete("1.0", "end")
        if not items:
            self.hist_box.insert("end", "لا توجد عمليات إملاء مسجّلة بعد.\n", "meta")
        else:
            for it in reversed(items):
                self.hist_box.insert("end", f"{it.get('time', '')}  ({it.get('engine', '')})\n", "meta")
                self.hist_box.insert("end", f"{it.get('text', '')}\n\n", "body")
        self.hist_box.config(state="disabled")
