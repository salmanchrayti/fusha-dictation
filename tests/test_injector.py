from __future__ import annotations

import sys
import types
import unittest
from unittest.mock import patch

from fusha_dictation import injector
from fusha_dictation.injector import InjectionError, Injector


class TestInjector(unittest.TestCase):
    def test_restore_mode_does_not_overwrite_clipboard_when_backup_fails(self):
        clipboard = types.SimpleNamespace(GetClipboardSequenceNumber=lambda: 1)
        called = []
        with patch.dict(sys.modules, {"win32clipboard": clipboard}), \
             patch.object(injector, "_snapshot", side_effect=InjectionError("busy")), \
             patch.object(injector, "_set_text", side_effect=lambda text: called.append(text)):
            with self.assertRaises(InjectionError):
                Injector({"mode": "paste", "restore_clipboard": True})._paste("مرحبا")
        self.assertEqual(called, [])

    def test_paste_restores_clipboard_even_when_send_ctrl_v_fails(self):
        seq = [10]

        def get_seq():
            return seq[0]

        def fake_set(text):
            seq[0] = 11

        restored = []
        clipboard = types.SimpleNamespace(GetClipboardSequenceNumber=get_seq)
        with patch.dict(sys.modules, {"win32clipboard": clipboard}), \
             patch.object(injector, "_snapshot", return_value={13: "أصلي"}), \
             patch.object(injector, "_set_text", side_effect=fake_set), \
             patch.object(injector, "send_ctrl_v", side_effect=InjectionError("UIPI")), \
             patch.object(injector, "_restore", side_effect=lambda data: restored.append(data)):
            with self.assertRaises(InjectionError):
                Injector({"mode": "paste", "restore_clipboard": True, "paste_delay_ms": 0})._paste("جديد")
        self.assertEqual(restored, [{13: "أصلي"}])

    def test_inject_restores_target_before_typing(self):
        calls = []
        injector_obj = Injector({"mode": "type", "append_space": False})
        with patch.object(injector, "wait_modifiers_released"), \
             patch.object(injector, "restore_target_window", side_effect=lambda hwnd: calls.append(("restore", hwnd))), \
             patch.object(injector, "type_text", side_effect=lambda text: calls.append(("type", text))):
            injector_obj.inject("مرحبا", target_hwnd=1234)
        self.assertEqual(calls, [("restore", 1234), ("type", "مرحبا")])

    def test_type_text_skips_cr_in_crlf(self):
        sent_batches = []
        with patch.object(injector, "_send", side_effect=lambda batch: sent_batches.append(batch)):
            injector.type_text("أ\r\nب")
        # 'أ' (down+up) + '\n' (down+up) + 'ب' (down+up) = 6 events (CR skipped)
        self.assertEqual(sum(len(b) for b in sent_batches), 6)

    def test_real_windows_clipboard_snapshot_and_restore(self):
        if sys.platform != "win32":
            self.skipTest("اختبار الحافظة خاص بنظام Windows")
        try:
            import win32clipboard  # noqa: F401
        except ImportError:
            self.skipTest("pywin32 غير مثبت")

        before = injector._snapshot()
        try:
            try:
                injector._set_text("اختبار صوت الفصحى 123")
            except InjectionError as exc:
                if "Access is denied" in str(exc) or "(5," in str(exc):
                    self.skipTest("بيئة التشغيل الحالية لا تسمح بالكتابة إلى الحافظة (Access Denied)")
                raise
            snap = injector._snapshot()
            self.assertEqual(snap.get(13), "اختبار صوت الفصحى 123")
        finally:
            injector._restore(before)


if __name__ == "__main__":
    unittest.main()
