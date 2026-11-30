from __future__ import annotations

import os
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

from fusha_dictation import config
from fusha_dictation.ui.about_window import open_about_dialog
from fusha_dictation.ui.main_window import MainWindow
from fusha_dictation.ui.settings_window import SettingsWindow
from fusha_dictation.ui.wizard import SetupWizard


class _DummyController:
    def __init__(self, cfg):
        self.cfg = cfg
        self.state = type("S", (), {"label": "جاهز", "color": "#16a34a"})()
        self._hotkey = None
        self._engine = None
        self.history = type("H", (), {"recent": lambda _self, n=15: []})()

    def toggle(self):
        pass

    def run_test(self):
        pass

    def open_settings(self):
        pass

    def open_wizard(self):
        pass

    def open_about(self):
        pass

    def reload(self):
        pass


class TestWizardAndUI(unittest.TestCase):
    def test_ui_windows_construct_and_destroy_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"FUSHA_DATA_DIR": tmp, "FUSHA_EDITION": "lite"}):
                cfg = config.load_config()
                ctrl = _DummyController(cfg)
                try:
                    root = tk.Tk()
                    root.withdraw()
                except tk.TclError as exc:
                    self.skipTest(f"Tk غير متاح: {exc}")

                try:
                    wiz = SetupWizard(root, ctrl, on_complete=lambda _c: None)
                    self.assertTrue(hasattr(wiz, "body_canvas"))
                    self.assertTrue(hasattr(wiz, "body_scrollbar"))
                    self.assertTrue(wiz.win.resizable()[0])
                    for _ in range(5):
                        wiz.step += 1
                        wiz._render_step()
                    wiz.win.destroy()

                    mw = MainWindow(root, ctrl, on_close_to_tray=lambda: None)
                    mw.refresh()
                    mw.win.destroy()

                    sw = SettingsWindow(root, ctrl, on_saved=lambda _c: None, on_open_wizard=lambda: None)
                    sw.win.destroy()

                    ab = open_about_dialog(root)
                    ab.destroy()
                finally:
                    root.destroy()


if __name__ == "__main__":
    unittest.main()
