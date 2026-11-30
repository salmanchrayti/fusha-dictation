"""نافذة الإعدادات الكاملة بواجهة رسومية حديثة — دون الحاجة لتعديل JSON يدوياً."""
from __future__ import annotations

import copy
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from .. import autostart, config, credentials
from ..asr import PROVIDER_SPECS, create_engine
from ..asr.moonshine import MODEL_CATALOG, is_model_cached
from ..audio import AudioDevice, list_input_devices
from ..constants import APP_NAME_AR, get_edition, has_offline_runtime
from ..hotkeys import PRESET_HOTKEYS, test_hotkey_available
from .theme import (
    BG,
    BORDER,
    DANGER,
    FONT_BODY,
    FONT_MONO,
    FONT_SMALL,
    FONT_TITLE,
    MUTED,
    PRIMARY,
    SUCCESS,
    SURFACE,
    SURFACE_ALT,
    TEXT,
    WARN,
    apply_window_icon,
    center_window,
    make_card,
)


class SettingsWindow:
    def __init__(self, root: tk.Tk, controller, on_saved, on_open_wizard):
        self.root = root
        self.c = controller
        self.on_saved = on_saved
        self.on_open_wizard = on_open_wizard
        self.cfg = copy.deepcopy(controller.cfg)

        self.win = tk.Toplevel(root)
        self.win.title(f"الإعدادات — {APP_NAME_AR}")
        self.win.configure(bg=BG)
        self.win.resizable(True, True)
        self.win.minsize(620, 500)
        apply_window_icon(self.win)

        self._devices: list[AudioDevice] = list_input_devices()
        self._init_vars()
        self._build_ui()
        center_window(self.win, 760, 680)
        self.win.lift()
        self.win.focus_force()

    def focus(self) -> None:
        if self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            self.win.focus_force()

    def _init_vars(self) -> None:
        cfg = self.cfg
        self.hotkey_var = tk.StringVar(value=cfg["hotkey"])
        self.hotkey_msg_var = tk.StringVar(value="")
        self.autostart_var = tk.BooleanVar(value=bool(cfg["startup"]["launch_on_boot"]))
        self.overlay_var = tk.BooleanVar(value=bool(cfg["ui"]["overlay"]))
        self.notif_var = tk.BooleanVar(value=bool(cfg["ui"]["notifications"]))
        self.sounds_var = tk.BooleanVar(value=bool(cfg["ui"]["sounds"]))
        self.minimized_var = tk.BooleanVar(value=bool(cfg["ui"].get("start_minimized", True)))

        self.engine_var = tk.StringVar(value=cfg["engine"])
        self.lang_var = tk.StringVar(value=cfg["language"])
        self.openai_model_var = tk.StringVar(value=cfg["openai"]["model"])
        self.openai_url_var = tk.StringVar(value=cfg["openai"]["base_url"])
        self.openai_key_var = tk.StringVar(value=credentials.get_secret("OPENAI_API_KEY", cfg["openai"]["api_key_env"]))
        self.groq_model_var = tk.StringVar(value=cfg["groq"]["model"])
        self.groq_key_var = tk.StringVar(value=credentials.get_secret("GROQ_API_KEY", cfg["groq"]["api_key_env"]))
        self.azure_locale_var = tk.StringVar(value=cfg["azure"]["locale"])
        self.azure_key_var = tk.StringVar(value=credentials.get_secret("AZURE_SPEECH_KEY", cfg["azure"]["key_env"]))
        self.azure_region_var = tk.StringVar(value=credentials.get_secret("AZURE_SPEECH_REGION", cfg["azure"]["region_env"]))
        self.local_model_var = tk.StringVar(value=cfg["local"]["model_size"])
        self.local_device_var = tk.StringVar(value=cfg["local"]["device"])
        self.allow_dl_var = tk.BooleanVar(value=bool(cfg["local"].get("allow_model_download", False)))
        self.conn_status_var = tk.StringVar(value="")

        self.mic_var = tk.StringVar()
        self.max_sec_var = tk.StringVar(value=str(int(cfg["audio"]["max_seconds"])))
        self.silence_var = tk.StringVar(value=str(cfg["audio"]["silence_rms"]))
        self.prompt_var = tk.StringVar(value=cfg["initial_prompt"])
        self.norm_punct_var = tk.BooleanVar(value=bool(cfg["postprocess"]["normalize_punctuation"]))
        self.spoken_punct_var = tk.BooleanVar(value=bool(cfg["postprocess"]["spoken_punctuation"]))
        self.collapse_rep_var = tk.BooleanVar(value=bool(cfg["postprocess"].get("collapse_repetitions", True)))
        self.strip_diac_var = tk.BooleanVar(value=bool(cfg["postprocess"]["strip_diacritics"]))
        self.digits_var = tk.StringVar(value=cfg["postprocess"]["digits"])
        self.proofread_var = tk.BooleanVar(value=bool(cfg["postprocess"]["proofread"]["enabled"]))
        self.hotwords_text_value = "\n".join(cfg.get("hotwords", []))

        self.inj_mode_var = tk.StringVar(value=cfg["injection"]["mode"])
        self.restore_clip_var = tk.BooleanVar(value=bool(cfg["injection"]["restore_clipboard"]))
        self.append_space_var = tk.BooleanVar(value=bool(cfg["injection"]["append_space"]))
        self.paste_delay_var = tk.StringVar(value=str(int(cfg["injection"]["paste_delay_ms"])))
        self.hist_enabled_var = tk.BooleanVar(value=bool(cfg["history"]["enabled"]))
        self.hist_max_var = tk.StringVar(value=str(cfg["history"]["max_entries"]))

    def _build_ui(self) -> None:
        hdr = tk.Frame(self.win, bg=PRIMARY, padx=20, pady=12)
        hdr.pack(fill="x")
        tk.Label(hdr, text=f"إعدادات {APP_NAME_AR}", bg=PRIMARY, fg="white", font=FONT_TITLE, anchor="e").pack(fill="x")
        from ..constants import AUTHOR, AUTHOR_AR
        tk.Label(hdr, text=f"Developer: {AUTHOR}    |    المطوّر: {AUTHOR_AR}", bg=PRIMARY, fg="#fff0c2", font=("Segoe UI", 9, "bold"), anchor="e").pack(fill="x", pady=(4, 0))
        tk.Label(hdr, text="خصّص تجربة الإملاء، ثم اضغط «حفظ وتطبيق» لتفعيل اختياراتك", bg=PRIMARY, fg="#d7f5ef", font=FONT_SMALL, anchor="e").pack(fill="x", pady=(3, 0))

        nb = ttk.Notebook(self.win)
        nb.pack(fill="both", expand=True, padx=14, pady=(10, 8))

        t_gen = self._make_scrollable_tab(nb)
        t_eng = self._make_scrollable_tab(nb)
        t_ar = self._make_scrollable_tab(nb)
        t_inj = self._make_scrollable_tab(nb)

        nb.add(t_gen, text="عام والاختصار")
        nb.add(t_eng, text="المحرك والمفاتيح")
        nb.add(t_ar, text="الصوت والعربية")
        nb.add(t_inj, text="الحقن والسجل")

        # Notebook must contain the tab host (the direct child of Notebook),
        # while the controls are built inside the canvas content frame.
        self._build_general_tab(t_gen.content)
        self._build_engine_tab(t_eng.content)
        self._build_arabic_tab(t_ar.content)
        self._build_injection_tab(t_inj.content)

        footer = tk.Frame(self.win, bg=SURFACE_ALT, padx=18, pady=10, highlightbackground=BORDER, highlightthickness=1)
        footer.pack(fill="x", side="bottom")
        tk.Button(
            footer, text="حفظ وتطبيق", command=self._save, bg=PRIMARY, fg="white", relief="flat",
            font=("Segoe UI", 10, "bold"), padx=18, pady=6, cursor="hand2"
        ).pack(side="left")
        tk.Button(
            footer, text="إلغاء", command=self.win.destroy, bg=SURFACE, fg=TEXT, relief="solid", bd=1,
            font=FONT_BODY, padx=14, pady=6, cursor="hand2"
        ).pack(side="left", padx=(8, 0))
        tk.Button(
            footer, text="إعادة فتح معالج الإعداد", command=self._reopen_wizard, bg=SURFACE_ALT, fg=PRIMARY,
            relief="flat", font=FONT_BODY, padx=10, pady=6, cursor="hand2"
        ).pack(side="right")

    def _make_scrollable_tab(self, notebook: ttk.Notebook) -> tk.Frame:
        """Create a tab whose full contents remain reachable on small displays."""
        host = tk.Frame(notebook, bg=BG)
        canvas = tk.Canvas(host, bg=BG, highlightthickness=0, borderwidth=0)
        scrollbar = tk.Scrollbar(
            host, orient="vertical", command=canvas.yview,
            bg=SURFACE_ALT, troughcolor=BG, activebackground=PRIMARY,
            highlightthickness=0, bd=0, relief="flat", width=13,
        )
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        content = tk.Frame(canvas, bg=BG, padx=14, pady=12)
        window_id = canvas.create_window((0, 0), window=content, anchor="nw")

        def update_region(_event=None):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def fit_width(event):
            canvas.itemconfigure(window_id, width=event.width)

        def wheel(event, c=canvas):
            if not c.winfo_exists() or not c.winfo_ismapped():
                return
            if getattr(event, "num", None) == 4:
                c.yview_scroll(-3, "units")
            elif getattr(event, "num", None) == 5:
                c.yview_scroll(3, "units")
            else:
                delta = getattr(event, "delta", 0)
                if delta:
                    c.yview_scroll(-1 * int(delta / 120) if abs(delta) >= 120 else (-1 if delta > 0 else 1), "units")

        def activate_wheel(_event=None):
            # Bind only while the pointer is inside this tab; prevents one tab
            # from stealing the wheel from another and avoids permanent bind_all hooks.
            self.win.bind_all("<MouseWheel>", wheel)
            self.win.bind_all("<Button-4>", wheel)
            self.win.bind_all("<Button-5>", wheel)

        def deactivate_wheel(_event=None):
            self.win.unbind_all("<MouseWheel>")
            self.win.unbind_all("<Button-4>")
            self.win.unbind_all("<Button-5>")

        content.bind("<Configure>", update_region)
        canvas.bind("<Configure>", fit_width)
        host.bind("<Enter>", activate_wheel)
        host.bind("<Leave>", deactivate_wheel)
        # Keep the scrollable host as the Notebook tab; expose its inner frame
        # separately for the tab-specific widgets. Returning `content` here
        # made Tkinter try to add a Canvas child as a Notebook page, leaving
        # the settings area blank on Windows.
        host.content = content
        return host

    def _build_general_tab(self, parent: tk.Frame) -> None:
        c1 = make_card(parent)
        c1.pack(fill="x", pady=(0, 10))
        tk.Label(c1, text="اختصار التفعيل العالمي (بدء / إيقاف):", bg=SURFACE, fg=TEXT, font=("Segoe UI", 10, "bold"), anchor="e").pack(fill="x", pady=(0, 6))
        row = tk.Frame(c1, bg=SURFACE)
        row.pack(fill="x")
        ttk.Combobox(row, values=PRESET_HOTKEYS, textvariable=self.hotkey_var, font=FONT_MONO).pack(side="right", fill="x", expand=True, padx=(8, 0))
        tk.Button(row, text="فحص التعارض", command=self._check_hotkey, bg=PRIMARY, fg="white", relief="flat", padx=12, pady=4).pack(side="right")
        self.hk_lbl = tk.Label(c1, textvariable=self.hotkey_msg_var, bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e")
        self.hk_lbl.pack(fill="x", pady=(6, 0))

        c2 = make_card(parent)
        c2.pack(fill="x")
        for text, var in (
            ("تشغيل تلقائي عند بدء Windows", self.autostart_var),
            ("إظهار مؤشر الحالة العائم (Overlay)", self.overlay_var),
            ("إظهار إشعارات شريط المهام", self.notif_var),
            ("تشغيل نغمة صوتية خفيفة عند البدء والانتهاء", self.sounds_var),
            ("بدء التشغيل مصغراً في شريط المهام", self.minimized_var),
        ):
            tk.Checkbutton(c2, text=text, variable=var, bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e").pack(fill="x", pady=2)

    def _check_hotkey(self) -> bool:
        spec = self.hotkey_var.get().strip().lower()
        active = self.c._hotkey.spec if (self.c._hotkey and self.c._hotkey.registered) else None
        ok, msg = test_hotkey_available(spec, active)
        self.hotkey_msg_var.set(msg)
        self.hk_lbl.config(fg=SUCCESS if ok else DANGER)
        return ok

    def _build_engine_tab(self, parent: tk.Frame) -> None:
        top = make_card(parent)
        top.pack(fill="x", pady=(0, 10))
        tk.Label(top, text="المحرك النشط:", bg=SURFACE, fg=TEXT, font=("Segoe UI", 10, "bold"), anchor="e").pack(fill="x", pady=(0, 6))
        row = tk.Frame(top, bg=SURFACE)
        row.pack(fill="x")
        for eid, label in (("openai", "OpenAI (سحابي)"), ("groq", "Groq (سحابي)"), ("azure", "Azure Speech (سحابي)"), ("local", "محلي (Moonshine Tiny Arabic)")):
            tk.Radiobutton(
                row, text=label, variable=self.engine_var, value=eid,
                command=self._render_engine_fields, bg=SURFACE, fg=TEXT, font=FONT_BODY
            ).pack(side="right", padx=6)

        self.eng_body = make_card(parent)
        self.eng_body.pack(fill="both", expand=True)
        self._render_engine_fields()

    def _render_engine_fields(self) -> None:
        for w in self.eng_body.winfo_children():
            w.destroy()
        eid = self.engine_var.get()
        spec = PROVIDER_SPECS[eid]
        tk.Label(self.eng_body, text=spec.privacy_note_ar, bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e", wraplength=580, justify="right").pack(fill="x", pady=(0, 10))

        def field(label: str, var: tk.StringVar, mask: bool = False):
            r = tk.Frame(self.eng_body, bg=SURFACE)
            r.pack(fill="x", pady=3)
            tk.Label(r, text=label, bg=SURFACE, fg=TEXT, font=FONT_BODY, width=18, anchor="e").pack(side="right")
            tk.Entry(r, textvariable=var, show=("•" if mask else ""), font=FONT_MONO).pack(side="right", fill="x", expand=True, padx=(8, 0))

        if eid == "openai":
            field("مفتاح OpenAI API:", self.openai_key_var, mask=True)
            field("النموذج:", self.openai_model_var)
            field("Base URL:", self.openai_url_var)
        elif eid == "groq":
            field("مفتاح Groq API:", self.groq_key_var, mask=True)
            field("النموذج:", self.groq_model_var)
        elif eid == "azure":
            field("مفتاح Azure Speech:", self.azure_key_var, mask=True)
            field("المنطقة (Region):", self.azure_region_var)
            field("اللغة (Locale):", self.azure_locale_var)
        elif eid == "local":
            runtime_ok = has_offline_runtime()
            if not runtime_ok:
                tk.Label(
                    self.eng_body,
                    text=f"الإصدار الحالي ({get_edition()}) لا يحتوي مكتبة تشغيل Moonshine. يلزم تثبيت إصدار Offline لتفعيل التعرف المحلي.",
                    bg=SURFACE, fg=WARN, font=FONT_BODY, anchor="e", wraplength=580, justify="right",
                ).pack(fill="x", pady=(0, 8))
            r = tk.Frame(self.eng_body, bg=SURFACE)
            r.pack(fill="x", pady=4)
            tk.Label(r, text="حجم النموذج:", bg=SURFACE, fg=TEXT, font=FONT_BODY, width=18, anchor="e").pack(side="right")
            vals = [f"{m.id} (~{m.disk_mb} MB)" for m in MODEL_CATALOG]
            cb = ttk.Combobox(r, values=vals, state="readonly")
            cur = next((i for i, m in enumerate(MODEL_CATALOG) if m.id == self.local_model_var.get()), 0)
            cb.current(cur)
            cb.pack(side="right", fill="x", expand=True, padx=(8, 0))

            def on_m(_e=None):
                idx = cb.current()
                if 0 <= idx < len(MODEL_CATALOG):
                    self.local_model_var.set(MODEL_CATALOG[idx].id)
                    self._refresh_model_status()

            cb.bind("<<ComboboxSelected>>", on_m)
            tk.Checkbutton(
                self.eng_body,
                text="الموافقة على تنزيل النموذج عند عدم وجوده محلياً",
                variable=self.allow_dl_var,
                bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e",
            ).pack(fill="x", pady=(6, 2))
            # Show the two prerequisites separately so users can tell whether
            # the inference runtime and the speech model are ready.
            runtime_text = (
                "✓ مكتبة تشغيل Moonshine: متاحة ومضمّنة في هذا الإصدار"
                if runtime_ok else
                "✕ مكتبة تشغيل Moonshine: غير موجودة في هذا الإصدار — ثبّت إصدار Offline"
            )
            tk.Label(
                self.eng_body, text=runtime_text,
                bg=SURFACE, fg=SUCCESS if runtime_ok else WARN,
                font=("Segoe UI", 9, "bold"), anchor="e", justify="right", wraplength=580,
            ).pack(fill="x", pady=(2, 3))
            self.model_status_var = tk.StringVar()
            self._refresh_model_status()
            tk.Label(
                self.eng_body, textvariable=self.model_status_var,
                bg=SURFACE, fg=SUCCESS if is_model_cached(self.local_model_var.get(), config.models_dir(self.cfg)) else MUTED,
                font=FONT_SMALL, anchor="e",
            ).pack(fill="x", pady=(2, 2))
            model_actions = tk.Frame(self.eng_body, bg=SURFACE)
            model_actions.pack(fill="x", pady=(6, 0))
            self.download_model_btn = tk.Button(
                model_actions, text="⬇ تنزيل / تجهيز النموذج الآن", command=self._download_model,
                bg=PRIMARY if runtime_ok else MUTED, fg="white", relief="flat", padx=12, pady=5, cursor="hand2",
                state="normal" if runtime_ok else "disabled",
            )
            self.download_model_btn.pack(side="right")
            tk.Label(
                model_actions, text=("تنزيل لمرة واحدة (حوالي 29 MB) ثم يعمل محلياً دون إنترنت" if runtime_ok else "زر التنزيل يتاح بعد تثبيت إصدار Offline الذي يتضمن مكتبة Moonshine"),
                bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e",
            ).pack(side="right", padx=8)

        btn_row = tk.Frame(self.eng_body, bg=SURFACE)
        btn_row.pack(fill="x", pady=(10, 0))
        tk.Button(btn_row, text="اختبار الجاهزية / الاتصال", command=self._test_engine, bg=PRIMARY, fg="white", relief="flat", padx=12, pady=4).pack(side="right")
        tk.Label(btn_row, textvariable=self.conn_status_var, bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e").pack(side="right", padx=10)

    def _refresh_model_status(self) -> None:
        if not hasattr(self, "model_status_var"):
            return
        cached = is_model_cached(self.local_model_var.get(), config.models_dir(self.cfg))
        self.model_status_var.set("✓ النموذج موجود على هذا الجهاز — جاهز للعمل دون إنترنت" if cached else "النموذج غير موجود — يمكنك تنزيله من هنا عند توفر الإنترنت")

    def _download_model(self) -> None:
        if not has_offline_runtime():
            messagebox.showerror(APP_NAME_AR, "هذه النسخة لا تحتوي على مكتبة Moonshine. أعد بناء/تثبيت إصدار Offline.", parent=self.win)
            return
        if is_model_cached(self.local_model_var.get(), config.models_dir(self.cfg)):
            self._refresh_model_status()
            messagebox.showinfo(APP_NAME_AR, "النموذج موجود بالفعل ولا يحتاج إلى تنزيل.", parent=self.win)
            return
        if not messagebox.askyesno(APP_NAME_AR, "سيتم تنزيل نموذج Moonshine Tiny Arabic (حوالي 29 MB) من مصدره الرسمي. بعد التنزيل يعمل التعرف محلياً دون إنترنت. هل تريد المتابعة؟", parent=self.win):
            return
        self.allow_dl_var.set(True)
        self._collect_into_cfg(save_secrets=False)
        config.save_config(config._validate_config(self.cfg))
        self.download_model_btn.configure(state="disabled", text="جارٍ تنزيل النموذج…")
        self.model_status_var.set("جارٍ تنزيل ملفات النموذج والتحقق من تجهيزها… لا تغلق التطبيق")

        def worker():
            ok, message = False, ""
            engine = None
            try:
                engine = create_engine(self.cfg, config.models_dir(self.cfg))
                engine.load()
                ok = is_model_cached(self.local_model_var.get(), config.models_dir(self.cfg))
                message = "اكتمل تنزيل النموذج وتجهيزه." if ok else "انتهى التحميل لكن لم تكتمل ملفات النموذج المطلوبة."
            except Exception as exc:
                message = f"تعذر تنزيل النموذج: {exc}"
            finally:
                if engine is not None:
                    try:
                        engine.unload()
                    except Exception:
                        pass
            if self.win.winfo_exists():
                def finish():
                    self.download_model_btn.configure(state="normal", text="⬇ تنزيل / تجهيز النموذج الآن")
                    self._refresh_model_status()
                    self.conn_status_var.set(("✓ " if ok else "✕ ") + message)
                    if ok:
                        messagebox.showinfo(APP_NAME_AR, message, parent=self.win)
                    else:
                        messagebox.showerror(APP_NAME_AR, message, parent=self.win)
                self.win.after(0, finish)

        threading.Thread(target=worker, daemon=True).start()

    def _test_engine(self) -> None:
        self._collect_into_cfg(save_secrets=True)
        self.conn_status_var.set("جاري الفحص…")

        def worker():
            try:
                eng = create_engine(self.cfg, config.models_dir(self.cfg))
                ok, msg = eng.health_check()
            except Exception as exc:
                ok, msg = False, str(exc)
            if self.win.winfo_exists():
                self.win.after(0, lambda: self.conn_status_var.set(("✓ " if ok else "✕ ") + msg))

        threading.Thread(target=worker, daemon=True).start()

    def _build_arabic_tab(self, parent: tk.Frame) -> None:
        c1 = make_card(parent)
        c1.pack(fill="x", pady=(0, 8))
        r1 = tk.Frame(c1, bg=SURFACE)
        r1.pack(fill="x", pady=2)
        tk.Label(r1, text="جهاز الميكروفون:", bg=SURFACE, fg=TEXT, font=FONT_BODY, width=16, anchor="e").pack(side="right")
        names = [d.name for d in self._devices] or ["ميكروفون النظام الافتراضي"]
        cb = ttk.Combobox(r1, values=names, textvariable=self.mic_var, state="readonly")
        cur_dev = self.cfg["audio"].get("input_device")
        sel = 0
        for i, d in enumerate(self._devices):
            if cur_dev is not None and (d.index == cur_dev or str(cur_dev).lower() in d.name.lower()):
                sel = i
                break
        cb.current(sel)
        cb.pack(side="right", fill="x", expand=True, padx=(8, 0))
        self._mic_combo = cb

        r2 = tk.Frame(c1, bg=SURFACE)
        r2.pack(fill="x", pady=4)
        tk.Label(r2, text="أقصى مدة للتسجيل (ثانية):", bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e").pack(side="right")
        tk.Entry(r2, textvariable=self.max_sec_var, width=8, font=FONT_MONO).pack(side="right", padx=8)
        tk.Label(r2, text="عتبة الصمت RMS:", bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e").pack(side="right", padx=(12, 0))
        tk.Entry(r2, textvariable=self.silence_var, width=8, font=FONT_MONO).pack(side="right", padx=8)

        c2 = make_card(parent)
        c2.pack(fill="both", expand=True)
        for text, var in (
            ("توحيد علامات الترقيم العربية (، ؛ ؟)", self.norm_punct_var),
            ("أوامر الترقيم المنطوقة («فاصلة»، «نقطة»، «سطر جديد»…)", self.spoken_punct_var),
            ("تقليل تكرار الكلمات غير الطبيعي", self.collapse_rep_var),
            ("إزالة التشكيل من النص الناتج", self.strip_diac_var),
            ("تصحيح إملائي اختياري بعد الإملاء (يستخدم OpenAI/Groq ويتطلب اتصالاً)", self.proofread_var),
        ):
            tk.Checkbutton(c2, text=text, variable=var, bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e").pack(fill="x", pady=1)

        r3 = tk.Frame(c2, bg=SURFACE)
        r3.pack(fill="x", pady=(6, 4))
        tk.Label(r3, text="تنسيق الأرقام:", bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e").pack(side="right")
        ttk.Combobox(r3, values=["keep", "western", "eastern"], textvariable=self.digits_var, state="readonly", width=12).pack(side="right", padx=8)
        tk.Label(r3, text="سياق الفصحى التوجيهي:", bg=SURFACE, fg=TEXT, font=FONT_BODY, anchor="e").pack(side="right", padx=(12, 0))
        tk.Entry(r3, textvariable=self.prompt_var, font=FONT_BODY).pack(side="right", fill="x", expand=True, padx=(8, 0))

        tk.Label(c2, text="استبدالات مخصصة (كل سطر: الكلمة_القديمة=المقابل_الفصيح):", bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e").pack(fill="x", pady=(6, 2))
        self.repl_text = tk.Text(c2, height=4, font=FONT_BODY, bg=SURFACE_ALT, relief="flat")
        for k, v in (self.cfg["postprocess"].get("custom_replacements") or {}).items():
            self.repl_text.insert("end", f"{k}={v}\n")
        self.repl_text.pack(fill="both", expand=True)

        keys_card = make_card(parent)
        keys_card.pack(fill="x", pady=(8, 0))
        tk.Label(keys_card, text="كلمات وأسماء مفضّلة للتعرّف المحلي (Moonshine)", bg=SURFACE, fg=TEXT, font=("Segoe UI", 10, "bold"), anchor="e").pack(fill="x")
        tk.Label(keys_card, text="أضف الأسماء أو المصطلحات التي تكررها، كل كلمة في سطر مستقل. تُستخدم عند دعم المحرك لها.", bg=SURFACE, fg=MUTED, font=FONT_SMALL, anchor="e", justify="right", wraplength=580).pack(fill="x", pady=(3, 5))
        self.hotwords_text = tk.Text(keys_card, height=4, font=FONT_BODY, bg=SURFACE_ALT, relief="flat")
        self.hotwords_text.insert("1.0", self.hotwords_text_value)
        self.hotwords_text.pack(fill="x")

    def _build_injection_tab(self, parent: tk.Frame) -> None:
        c1 = make_card(parent)
        c1.pack(fill="x", pady=(0, 10))
        tk.Label(c1, text="طريقة إدخال النص في التطبيقات:", bg=SURFACE, fg=TEXT, font=("Segoe UI", 10, "bold"), anchor="e").pack(fill="x", pady=(0, 4))
        tk.Radiobutton(c1, text="لصق عبر الحافظة مع استعادة محتواها السابق (الأسرع والأدق للعربية)", variable=self.inj_mode_var, value="paste", bg=SURFACE, fg=TEXT, anchor="e").pack(fill="x")
        tk.Radiobutton(c1, text="كتابة مباشرة عبر SendInput (مفيد للطرفيات القديمة)", variable=self.inj_mode_var, value="type", bg=SURFACE, fg=TEXT, anchor="e").pack(fill="x")
        tk.Checkbutton(c1, text="استعادة محتوى الحافظة الأصلي بعد اللصق", variable=self.restore_clip_var, bg=SURFACE, fg=TEXT, anchor="e").pack(fill="x", pady=(6, 0))
        tk.Checkbutton(c1, text="إضافة مسافة بعد النص المُدخل", variable=self.append_space_var, bg=SURFACE, fg=TEXT, anchor="e").pack(fill="x")

        r = tk.Frame(c1, bg=SURFACE)
        r.pack(fill="x", pady=(6, 0))
        tk.Label(r, text="مهلة الاستعادة بعد اللصق (مللي ثانية):", bg=SURFACE, fg=TEXT, anchor="e").pack(side="right")
        tk.Entry(r, textvariable=self.paste_delay_var, width=8, font=FONT_MONO).pack(side="right", padx=8)

        c2 = make_card(parent)
        c2.pack(fill="x")
        tk.Checkbutton(c2, text="حفظ سجل النصوص المُدخلة محلياً (نص فقط، لا يُحفظ أي صوت)", variable=self.hist_enabled_var, bg=SURFACE, fg=TEXT, anchor="e").pack(fill="x")
        r2 = tk.Frame(c2, bg=SURFACE)
        r2.pack(fill="x", pady=(6, 4))
        tk.Label(r2, text="الحد الأقصى لعدد السجلات:", bg=SURFACE, fg=TEXT, anchor="e").pack(side="right")
        tk.Entry(r2, textvariable=self.hist_max_var, width=8, font=FONT_MONO).pack(side="right", padx=8)
        tk.Button(r2, text="مسح السجل الآن", command=self._clear_history, bg=DANGER, fg="white", relief="flat", padx=12, pady=3).pack(side="left")

    def _clear_history(self) -> None:
        if messagebox.askyesno(APP_NAME_AR, "هل تريد مسح جميع النصوص المحفوظة في السجل المحلي؟", parent=self.win):
            try:
                p = config.history_path()
                if p.exists():
                    p.unlink()
                messagebox.showinfo(APP_NAME_AR, "تم مسح السجل.", parent=self.win)
            except OSError as exc:
                messagebox.showerror(APP_NAME_AR, str(exc), parent=self.win)

    def _collect_into_cfg(self, save_secrets: bool) -> None:
        cfg = self.cfg
        cfg["hotkey"] = self.hotkey_var.get().strip().lower() or "ctrl+alt+space"
        cfg["startup"]["launch_on_boot"] = bool(self.autostart_var.get())
        cfg["ui"]["overlay"] = bool(self.overlay_var.get())
        cfg["ui"]["notifications"] = bool(self.notif_var.get())
        cfg["ui"]["sounds"] = bool(self.sounds_var.get())
        cfg["ui"]["start_minimized"] = bool(self.minimized_var.get())

        cfg["engine"] = self.engine_var.get()
        cfg["language"] = self.lang_var.get().strip() or "ar"
        cfg["openai"]["model"] = self.openai_model_var.get().strip() or "gpt-4o-transcribe"
        cfg["openai"]["base_url"] = self.openai_url_var.get().strip().rstrip("/") or "https://api.openai.com/v1"
        cfg["groq"]["model"] = self.groq_model_var.get().strip() or "whisper-large-v3"
        cfg["azure"]["locale"] = self.azure_locale_var.get().strip() or "ar-SA"
        cfg["local"]["model_size"] = self.local_model_var.get()
        cfg["local"]["device"] = self.local_device_var.get()
        cfg["local"]["allow_model_download"] = bool(self.allow_dl_var.get())

        if hasattr(self, "_mic_combo") and self._devices:
            idx = self._mic_combo.current()
            if 0 <= idx < len(self._devices):
                cfg["audio"]["input_device"] = self._devices[idx].index

        try:
            cfg["audio"]["max_seconds"] = max(5, min(3600, float(self.max_sec_var.get())))
        except ValueError:
            pass
        try:
            cfg["audio"]["silence_rms"] = max(0.0, min(1.0, float(self.silence_var.get())))
        except ValueError:
            pass

        cfg["initial_prompt"] = self.prompt_var.get().strip() or config.DEFAULT_PROMPT
        pp = cfg["postprocess"]
        pp["normalize_punctuation"] = bool(self.norm_punct_var.get())
        pp["spoken_punctuation"] = bool(self.spoken_punct_var.get())
        pp["collapse_repetitions"] = bool(self.collapse_rep_var.get())
        pp["strip_diacritics"] = bool(self.strip_diac_var.get())
        pp["digits"] = self.digits_var.get()
        pp["proofread"]["enabled"] = bool(self.proofread_var.get())

        repls = {}
        for line in self.repl_text.get("1.0", "end").splitlines():
            if "=" in line:
                k, _, v = line.partition("=")
                if k.strip():
                    repls[k.strip()] = v.strip()
        pp["custom_replacements"] = repls
        if hasattr(self, "hotwords_text"):
            cfg["hotwords"] = [line.strip() for line in self.hotwords_text.get("1.0", "end").splitlines() if line.strip()]

        cfg["injection"]["mode"] = self.inj_mode_var.get()
        cfg["injection"]["restore_clipboard"] = bool(self.restore_clip_var.get())
        cfg["injection"]["append_space"] = bool(self.append_space_var.get())
        try:
            cfg["injection"]["paste_delay_ms"] = max(0, min(5000, int(float(self.paste_delay_var.get()))))
        except ValueError:
            pass

        cfg["history"]["enabled"] = bool(self.hist_enabled_var.get())
        try:
            cfg["history"]["max_entries"] = max(0, min(10000, int(self.hist_max_var.get())))
        except ValueError:
            pass

        if save_secrets:
            credentials.set_secret("OPENAI_API_KEY", self.openai_key_var.get(), cfg["openai"]["api_key_env"])
            credentials.set_secret("GROQ_API_KEY", self.groq_key_var.get(), cfg["groq"]["api_key_env"])
            credentials.set_secret("AZURE_SPEECH_KEY", self.azure_key_var.get(), cfg["azure"]["key_env"])
            credentials.set_secret("AZURE_SPEECH_REGION", self.azure_region_var.get(), cfg["azure"]["region_env"])

    def _save(self) -> None:
        if not self._check_hotkey():
            messagebox.showerror(APP_NAME_AR, "الاختصار المحدد غير متاح أو به تعارض.", parent=self.win)
            return
        self._collect_into_cfg(save_secrets=True)
        validated = config._validate_config(self.cfg)
        config.save_config(validated)
        autostart.set_autostart(bool(validated["startup"]["launch_on_boot"]))
        self.win.destroy()
        self.on_saved(validated)

    def _reopen_wizard(self) -> None:
        self.win.destroy()
        self.on_open_wizard()
