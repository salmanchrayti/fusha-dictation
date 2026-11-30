"""Ù…Ù†Ø³Ù‚ Ø§Ù„ÙˆØ§Ø¬Ù‡Ø© Ø§Ù„Ø±Ø³ÙˆÙ…ÙŠØ© Ø§Ù„Ù…ÙˆØ­Ø¯: ÙŠØ¯ÙŠØ± Ø®ÙŠØ· Tk ÙˆØ§Ø­Ø¯Ø§Ù‹ Ù„ÙƒÙ„ Ø§Ù„Ù†ÙˆØ§ÙØ° ÙˆØ§Ù„Ù…Ø¤Ø´Ø± Ø§Ù„Ø¹Ø§Ø¦Ù…."""
from __future__ import annotations

import ctypes
import logging
import queue
import threading

from ..constants import APP_NAME_AR
from ..states import State
from .about_window import open_about_dialog
from .main_window import MainWindow
from .settings_window import SettingsWindow
from .theme import configure_ttk_theme
from .wizard import SetupWizard

log = logging.getLogger(__name__)
BG_PILL = "#1f2937"


def _no_activate(win) -> None:
    """ÙŠØ¬Ø¹Ù„ Ù†Ø§ÙØ°Ø© Ø§Ù„Ù…ÙŠÙƒØ±ÙˆÙÙˆÙ† Ø§Ù„Ø¹Ø§Ø¦Ù… Ù„Ø§ ØªØ£Ø®Ø° Ø§Ù„ØªØ±ÙƒÙŠØ² ÙˆÙ„Ø§ ØªØ¸Ù‡Ø± ÙÙŠ Alt+Tab Ù…Ø¹ Ø¥Ø¨Ù‚Ø§Ø¡ Ø§Ù„Ù†Ù‚Ø±Ø§Øª ÙØ¹Ø§Ù„Ø©."""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        style = user32.GetWindowLongW(hwnd, -20)
        user32.SetWindowLongW(hwnd, -20, style | 0x08000000 | 0x00000080)
    except Exception:
        log.debug("ØªØ¹Ø°Ø± Ø¶Ø¨Ø· Ø£Ù†Ù…Ø§Ø· Ø§Ù„Ù†Ø§ÙØ°Ø©", exc_info=True)


class UIManager:
    def __init__(self, controller):
        self.c = controller
        self.enabled = True
        self._q: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._minimized_notified = False

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="ui", daemon=True)
        self._thread.start()
        self._ready.wait(3.0)

    def show_pill(self, state: State, text: str, autohide: float | None = None) -> None:
        if self.enabled:
            self._q.put(("show_pill", state.color, text, autohide))
        self._q.put(("refresh_main",))

    def hide_pill(self) -> None:
        self._q.put(("hide_pill",))
        self._q.put(("refresh_main",))

    def set_floating_state(self, state: State, text: str = "") -> None:
        self._q.put(("floating_state", state, text))

    def show_history(self, items: list[dict]) -> None:
        self._q.put(("history", items))

    def show_main(self) -> None:
        self._q.put(("main",))

    def show_settings(self) -> None:
        self._q.put(("settings",))

    def show_wizard(self) -> None:
        self._q.put(("wizard",))

    def show_about(self) -> None:
        self._q.put(("about",))

    def stop(self) -> None:
        self._q.put(("quit",))

    def _run(self) -> None:
        try:
            import tkinter as tk
        except Exception:
            log.exception("Tkinter ØºÙŠØ± Ù…ØªØ§Ø­Ø› Ø³ØªÙØ¹Ø·ÙŽÙ‘Ù„ Ø§Ù„ÙˆØ§Ø¬Ù‡Ø© Ø§Ù„Ø±Ø³ÙˆÙ…ÙŠØ©")
            self._ready.set()
            return

        root = tk.Tk()
        root.withdraw()
        configure_ttk_theme(root)

        # Ø§Ù„Ù…Ø¤Ø´Ø± Ø§Ù„Ø¨ØµØ±ÙŠ Ø§Ù„Ø¹Ø§Ø¦Ù…
        pill = tk.Toplevel(root)
        pill.withdraw()
        pill.overrideredirect(True)
        pill.attributes("-topmost", True)
        pill.attributes("-alpha", 0.94)
        pill.configure(bg=BG_PILL)
        dot = tk.Canvas(pill, width=18, height=18, bg=BG_PILL, highlightthickness=0)
        oval = dot.create_oval(2, 2, 16, 16, fill="#16a34a", outline="")
        dot.pack(side="left", padx=(14, 0))
        label = tk.Label(pill, text="", fg="white", bg=BG_PILL, font=("Segoe UI", 13), padx=8, pady=9)
        label.pack(side="left", padx=(0, 10))

        # Ø²Ø± Ù…ÙŠÙƒØ±ÙˆÙÙˆÙ† Ø¹Ø§Ø¦Ù… Ø¯Ø§Ø¦Ù… Ø§Ù„Ø¸Ù‡ÙˆØ±Ø› Ù„Ø§ ÙŠØ£Ø®Ø° Ø§Ù„ØªØ±ÙƒÙŠØ² Ù…Ù† Ø­Ù‚Ù„ Ø§Ù„ÙƒØªØ§Ø¨Ø©.
        mic_win = tk.Toplevel(root)
        mic_win.withdraw()
        mic_win.overrideredirect(True)
        mic_win.attributes("-topmost", True)
        mic_win.attributes("-alpha", 0.97)
        mic_win.configure(bg="#0b3b38")
        mic_canvas = tk.Canvas(mic_win, width=72, height=72, bg="#0b3b38", highlightthickness=0, cursor="hand2")
        mic_canvas.pack()
        # Ø§Ø³ØªØ®Ø¯Ù… Ù†ÙØ³ Ù‡ÙˆÙŠØ© Ø§Ù„ØªØ·Ø¨ÙŠÙ‚ (Ù…ÙŠÙƒØ±ÙˆÙÙˆÙ† Ø¹Ø§Ø¬ÙŠ + Ù‚ÙˆØ³ Ø°Ù‡Ø¨ÙŠ + Ù…ÙˆØ¬Ø§Øª) ÙÙŠ Ø§Ù„Ø²Ø± Ø§Ù„Ø¹Ø§Ø¦Ù….
        # ÙŠØ­ØªÙØ¸ Tk Ø¨ØµÙˆØ± PhotoImage ÙÙ‚Ø· Ù…Ø§ Ø¯Ø§Ù… Ù…Ø±Ø¬Ø¹ Python Ù…ÙˆØ¬ÙˆØ¯Ø§Ù‹.
        from PIL import ImageTk
        from ..icons import make_icon
        floating_images = {}
        mic_image = ImageTk.PhotoImage(make_icon("#0f766e", 72))
        floating_images["current"] = mic_image
        mic_canvas.create_image(36, 36, image=mic_image)
        status_dot = mic_canvas.create_oval(53, 4, 68, 19, fill="#15966d", outline="#ffffff", width=2)
        drag = {"x": 0, "y": 0, "moved": False}

        def mic_press(event):
            drag.update(x=event.x_root, y=event.y_root, moved=False)

        def mic_motion(event):
            dx, dy = event.x_root - drag["x"], event.y_root - drag["y"]
            if abs(dx) + abs(dy) > 4:
                drag["moved"] = True
                x = mic_win.winfo_x() + dx
                y = mic_win.winfo_y() + dy
                mic_win.geometry(f"+{x}+{y}")
                drag.update(x=event.x_root, y=event.y_root)

        def mic_release(_event):
            if not drag["moved"]:
                self.c.toggle()

        mic_canvas.bind("<ButtonPress-1>", mic_press)
        mic_canvas.bind("<B1-Motion>", mic_motion)
        mic_canvas.bind("<ButtonRelease-1>", mic_release)
        mic_win.bind("<Escape>", lambda _e: mic_win.withdraw())

        def paint_mic(state):
            if not self.enabled:
                mic_win.withdraw()
                return
            dot_color = {State.LISTENING: "#e5485d", State.PROCESSING: "#d49a3a", State.ERROR: "#b42335", State.LOADING: "#8a9b9a"}.get(state, "#15966d")
            mic_canvas.itemconfig(status_dot, fill=dot_color)
            mic_win.title(f"{APP_NAME_AR} â€” {state.label}. Ø§Ù†Ù‚Ø± Ù„Ø¨Ø¯Ø¡/Ø¥ÙŠÙ‚Ø§Ù Ø§Ù„Ø¥Ù…Ù„Ø§Ø¡")
            mic_win.deiconify()
            mic_win.attributes("-topmost", True)
            _no_activate(mic_win)

        sw, sh = mic_win.winfo_screenwidth(), mic_win.winfo_screenheight()
        mic_win.geometry(f"72x72+{sw - 108}+{sh - 198}")
        mic_win.deiconify()
        _no_activate(mic_win)
        paint_mic(self.c.state)

        hide_job = None
        hist_win = None
        main_win: MainWindow | None = None
        settings_win: SettingsWindow | None = None
        wizard_win: SetupWizard | None = None
        about_win = None

        def show_pill(color, text, autohide):
            nonlocal hide_job
            if hide_job:
                root.after_cancel(hide_job)
                hide_job = None
            dot.itemconfig(oval, fill=color)
            label.config(text=text)
            pill.update_idletasks()
            w, h = pill.winfo_reqwidth(), pill.winfo_reqheight()
            sw, sh = pill.winfo_screenwidth(), pill.winfo_screenheight()
            pill.geometry(f"{w}x{h}+{(sw - w) // 2}+{sh - h - 110}")
            pill.deiconify()
            pill.attributes("-topmost", True)
            _no_activate(pill)
            if autohide:
                hide_job = root.after(int(autohide * 1000), pill.withdraw)

        def show_hist(items):
            nonlocal hist_win
            if hist_win is not None and hist_win.winfo_exists():
                hist_win.destroy()
            hist_win = tk.Toplevel(root)
            hist_win.title(f"Ø³Ø¬Ù„ Ø§Ù„Ù†ØµÙˆØµ â€” {APP_NAME_AR}")
            hist_win.geometry("760x600")
            hist_win.minsize(560, 420)
            hist_win.configure(bg="#f3f7f6")

            header = tk.Frame(hist_win, bg="#087f72", padx=14, pady=10)
            header.pack(fill="x")
            tk.Label(header, text="Ø³Ø¬Ù„ Ø§Ù„Ù†ØµÙˆØµ Ø§Ù„Ù…ÙØ¯Ø®Ù„Ø©", bg="#087f72", fg="white",
                     font=("Segoe UI", 13, "bold"), anchor="e").pack(fill="x")

            body = tk.Frame(hist_win, bg="#f3f7f6", padx=12, pady=10)
            body.pack(fill="both", expand=True)
            canvas = tk.Canvas(body, bg="#f3f7f6", highlightthickness=0)
            scroll = tk.Scrollbar(body, orient="vertical", command=canvas.yview)
            inner = tk.Frame(canvas, bg="#f3f7f6")
            inner_id = canvas.create_window((0, 0), window=inner, anchor="nw")
            inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
            canvas.bind("<Configure>", lambda e: canvas.itemconfigure(inner_id, width=e.width))
            canvas.configure(yscrollcommand=scroll.set)
            scroll.pack(side="right", fill="y")
            canvas.pack(side="left", fill="both", expand=True)

            def render_history():
                for child in inner.winfo_children():
                    child.destroy()
                current = self.c.history.recent(10000)
                if not current:
                    tk.Label(inner, text="Ù„Ø§ ØªÙˆØ¬Ø¯ Ù†ØµÙˆØµ Ù…Ø­ÙÙˆØ¸Ø© ÙÙŠ Ø§Ù„Ø³Ø¬Ù„.", bg="#ffffff", fg="#587170",
                             font=("Segoe UI", 11), padx=16, pady=22).pack(fill="x", pady=5)
                    return
                # ÙŠØ­ØªÙØ¸ recent Ø¨Ø§Ù„ØªØ±ØªÙŠØ¨ Ø§Ù„Ø²Ù…Ù†ÙŠØ› Ù†Ø¹Ø±Ø¶ Ø§Ù„Ø£Ø­Ø¯Ø« Ø£ÙˆÙ„Ø§Ù‹ Ù…Ø¹ ÙÙ‡Ø±Ø³Ù‡ Ø§Ù„Ø­Ù‚ÙŠÙ‚ÙŠ Ù„Ù„Ø­Ø°Ù.
                for chronological_index in range(len(current) - 1, -1, -1):
                    item = current[chronological_index]
                    card = tk.Frame(inner, bg="white", padx=12, pady=9,
                                    highlightbackground="#d6e5e2", highlightthickness=1)
                    card.pack(fill="x", pady=5)
                    row = tk.Frame(card, bg="white")
                    row.pack(fill="x")
                    tk.Label(row, text=item.get("time", ""), bg="white", fg="#6b7280",
                             font=("Segoe UI", 9), anchor="e").pack(side="right", fill="x", expand=True)
                    def delete_one(index=chronological_index):
                        from tkinter import messagebox
                        if messagebox.askyesno(APP_NAME_AR, "Ù‡Ù„ ØªØ±ÙŠØ¯ Ø­Ø°Ù Ù‡Ø°Ø§ Ø§Ù„Ù†Øµ Ù…Ù† Ø§Ù„Ø³Ø¬Ù„ØŸ", parent=hist_win):
                            self.c.history.delete_at(index)
                            render_history()
                            self._q.put(("refresh_main",))
                    tk.Button(row, text="Ø­Ø°Ù", command=delete_one, bg="#d9485f", fg="white",
                              relief="flat", padx=10, pady=2, cursor="hand2").pack(side="left")
                    text_box = tk.Text(card, height=3, wrap="word", font=("Segoe UI", 11),
                                       bg="#f7faf9", fg="#102a2a", relief="flat", padx=8, pady=6)
                    text_box.pack(fill="x", pady=(7, 0))
                    text_box.insert("1.0", item.get("text", ""))
                    text_box.config(state="disabled")

            def copy_last():
                latest = self.c.history.recent(1)
                if latest:
                    root.clipboard_clear()
                    root.clipboard_append(latest[-1].get("text", ""))

            def clear_all():
                from tkinter import messagebox
                if messagebox.askyesno(APP_NAME_AR, "Ø³ÙŠØªÙ… Ø­Ø°Ù Ø¬Ù…ÙŠØ¹ Ø§Ù„Ù†ØµÙˆØµ Ø§Ù„Ù…Ø­ÙÙˆØ¸Ø©. Ù‡Ù„ ØªØ±ÙŠØ¯ Ø§Ù„Ù…ØªØ§Ø¨Ø¹Ø©ØŸ", parent=hist_win):
                    self.c.history.clear()
                    render_history()
                    self._q.put(("refresh_main",))

            bar = tk.Frame(hist_win, bg="#eaf2f1", padx=10, pady=8)
            bar.pack(side="bottom", fill="x")
            tk.Button(bar, text="Ù†Ø³Ø® Ø¢Ø®Ø± Ù†Øµ", command=copy_last).pack(side="right", padx=4)
            tk.Button(bar, text="Ø­Ø°Ù Ø¬Ù…ÙŠØ¹ Ø§Ù„Ù†ØµÙˆØµ", command=clear_all, bg="#d9485f", fg="white",
                      relief="flat", padx=12, pady=4).pack(side="left", padx=4)
            render_history()
            hist_win.lift()
            hist_win.focus_force()

        def on_close_to_tray():
            if not self._minimized_notified:
                self._minimized_notified = True
                self.c._notify("Ù„Ø§ ÙŠØ²Ø§Ù„ Ø§Ù„Ø¨Ø±Ù†Ø§Ù…Ø¬ ÙŠØ¹Ù…Ù„ ÙÙŠ Ø´Ø±ÙŠØ· Ø§Ù„Ù…Ù‡Ø§Ù…. Ø§Ø¶ØºØ· Ø§Ù„Ø§Ø®ØªØµØ§Ø± Ù„Ù„Ø¥Ù…Ù„Ø§Ø¡ Ø£Ùˆ Ø§Ø®ØªØ± Â«Ø®Ø±ÙˆØ¬Â» Ù„Ø¥Ù†Ù‡Ø§Ø¦Ù‡.")

        def open_main():
            nonlocal main_win
            if main_win is None or not main_win.win.winfo_exists():
                main_win = MainWindow(root, self.c, on_close_to_tray)
            main_win.show()

        def open_settings():
            nonlocal settings_win
            if settings_win is not None and settings_win.win.winfo_exists():
                settings_win.focus()
                return
            settings_win = SettingsWindow(
                root,
                self.c,
                on_saved=lambda cfg: self.c.apply_updated_config(cfg),
                on_open_wizard=open_wizard,
            )

        def open_wizard():
            nonlocal wizard_win
            if wizard_win is not None and wizard_win.win.winfo_exists():
                wizard_win.focus()
                return
            wizard_win = SetupWizard(
                root,
                self.c,
                on_complete=lambda cfg: (self.c.apply_updated_config(cfg), open_main()),
            )

        def open_about():
            nonlocal about_win
            about_win = open_about_dialog(root, about_win)

        def poll():
            try:
                while True:
                    cmd = self._q.get_nowait()
                    kind = cmd[0]
                    if kind == "show_pill":
                        show_pill(*cmd[1:])
                    elif kind == "floating_state":
                        paint_mic(cmd[1])
                    elif kind == "hide_pill":
                        pill.withdraw()
                    elif kind == "refresh_main":
                        if main_win is not None and main_win.win.winfo_exists():
                            main_win.refresh()
                    elif kind == "history":
                        show_hist(cmd[1])
                    elif kind == "main":
                        open_main()
                    elif kind == "settings":
                        open_settings()
                    elif kind == "wizard":
                        open_wizard()
                    elif kind == "about":
                        open_about()
                    elif kind == "quit":
                        root.destroy()
                        return
            except queue.Empty:
                pass
            except Exception:
                log.exception("Ø®Ø·Ø£ ÙÙŠ ÙˆØ§Ø¬Ù‡Ø© Ø§Ù„Ù…Ø³ØªØ®Ø¯Ù…")
            root.after(50, poll)

        self._ready.set()
        root.after(50, poll)
        root.mainloop()

