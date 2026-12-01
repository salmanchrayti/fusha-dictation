"""نافذة «عن البرنامج» — الهوية والترخيص ودوافع المشروع."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from ..asr import PROVIDER_SPECS, privacy_note_for_engine
from ..constants import APP_NAME_AR, APP_NAME_EN, AUTHOR, AUTHOR_AR, LICENSE_NAME, VERSION, edition_label
from .theme import BG, FONT_BODY, FONT_SMALL, FONT_TITLE, MUTED, PRIMARY, SURFACE, TEXT, apply_window_icon, center_window, make_card


def open_about_dialog(root: tk.Tk, existing: tk.Toplevel | None = None, engine_id: str = "local") -> tk.Toplevel:
    if existing is not None and existing.winfo_exists():
        existing.lift()
        existing.focus_force()
        return existing

    win = tk.Toplevel(root)
    win.title(f"عن {APP_NAME_AR}")
    win.configure(bg=BG)
    win.minsize(560, 420)
    win.resizable(True, True)
    apply_window_icon(win)

    shell = tk.Frame(win, bg=BG, padx=16, pady=14)
    shell.pack(fill="both", expand=True)

    # المحتوى داخل Canvas حتى يبقى النص كاملاً حتى على الشاشات الصغيرة.
    canvas = tk.Canvas(shell, bg=BG, highlightthickness=0, bd=0)
    scrollbar = ttk.Scrollbar(shell, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)

    content = tk.Frame(canvas, bg=BG)
    window_id = canvas.create_window((0, 0), window=content, anchor="nw")
    content.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window_id, width=e.width))

    tk.Label(content, text=f"{APP_NAME_AR} — {APP_NAME_EN}", bg=BG, fg=PRIMARY,
             font=FONT_TITLE, anchor="e", justify="right").pack(fill="x", pady=(0, 4))
    tk.Label(content, text=f"الإصدار {VERSION}  ·  {edition_label()}  ·  الترخيص: {LICENSE_NAME}",
             bg=BG, fg=MUTED, font=FONT_SMALL, anchor="e", justify="right",
             wraplength=590).pack(fill="x", pady=(0, 12))

    dev_card = make_card(content)
    dev_card.pack(fill="x", pady=(0, 12))
    tk.Label(dev_card, text=f"المطوّر وصاحب المشروع: {AUTHOR_AR}", bg=SURFACE, fg=TEXT,
             font=("Segoe UI", 11, "bold"), anchor="e", justify="right").pack(fill="x")
    tk.Label(dev_card, text=f"Developer and project creator: {AUTHOR}", bg=SURFACE, fg=MUTED,
             font=("Segoe UI", 9, "bold"), anchor="e", justify="right").pack(fill="x", pady=(4, 0))

    sections = [
        ("لماذا صُنعت الأداة؟",
         "أردت بناء أداة للإملاء الصوتي العربي لأن أدوات الإدخال الصوتي المدمجة التي جربتها في Windows لم توفر لي تجربة عربية تلبي احتياجاتي. لذلك بدأت بتطوير أداة تتيح الإملاء باللغة العربية مباشرة داخل حقول البحث والنماذج وتطبيقات الكتابة، دون الحاجة إلى التنقل بين تطبيقات متعددة أو نسخ النص ولصقه."),
        ("كيف تعمل؟",
         ("تعتمد الأداة على محرك Moonshine Tiny Arabic للتعرف على الكلام العربي محلياً. صُممت لتعمل على معالج CPU عادي، دون اشتراط بطاقة رسومية GPU أو مفتاح API لخدمة خارجية. عند أول استخدام، يمكن تجهيز ملفات النموذج من داخل التطبيق إذا لم تكن موجودة على الجهاز."
          if engine_id == "local" else
          f"يستخدم التطبيق محرك التعرف السحابي المحدد لإرسال الصوت ومعالجته لدى مزوّد الخدمة عبر اتصال مشفّر. يمكنك تغيير المحرك من الإعدادات.")),
        ("الخصوصية",
         f"{privacy_note_for_engine(engine_id)} ويمكن للمستخدم التحكم في حفظ سجل النصوص من الإعدادات؛ السجل يحفظ النصوص فقط ولا يحفظ التسجيلات الصوتية."),
        ("طريقة الاستخدام",
         "ضع مؤشر الكتابة في التطبيق الذي تريد الكتابة فيه، ثم استخدم الاختصار المعروض في النافذة الرئيسية أو زر بدء الإملاء. بعد انتهاء التعرف، يُدرج النص في موضع الكتابة النشط."),
        ("التخصيص",
         "يوفر صوت الفصحى إعدادات للتحكم في المحرك والميكروفون والاختصار وطريقة عرض الأرقام وسجل النصوص وغيرها من خيارات تجربة الإملاء."),
    ]
    for heading, paragraph in sections:
        card = make_card(content)
        card.pack(fill="x", pady=(0, 10))
        tk.Label(card, text=heading, bg=SURFACE, fg=PRIMARY, font=("Segoe UI", 11, "bold"),
                 anchor="e", justify="right").pack(fill="x", pady=(0, 6))
        tk.Label(card, text=paragraph, bg=SURFACE, fg=TEXT, font=FONT_BODY,
                 wraplength=590, justify="right", anchor="e").pack(fill="x")

    close_bar = tk.Frame(shell, bg=BG)
    close_bar.pack(fill="x", pady=(8, 0))
    tk.Button(close_bar, text="إغلاق", command=win.destroy, bg=PRIMARY, fg="white",
              relief="flat", font=FONT_BODY, padx=18, pady=6, cursor="hand2").pack(side="left")

    def _wheel(event):
        if getattr(event, "delta", 0):
            canvas.yview_scroll(int(-event.delta / 120), "units")
        elif getattr(event, "num", None) == 4:
            canvas.yview_scroll(-1, "units")
        elif getattr(event, "num", None) == 5:
            canvas.yview_scroll(1, "units")

    canvas.bind_all("<MouseWheel>", _wheel)
    canvas.bind_all("<Button-4>", _wheel)
    canvas.bind_all("<Button-5>", _wheel)
    win.bind("<Destroy>", lambda e: (canvas.unbind_all("<MouseWheel>"), canvas.unbind_all("<Button-4>"), canvas.unbind_all("<Button-5>")) if e.widget is win else None)

    center_window(win, 720, 620)
    win.lift()
    win.focus_force()
    return win
