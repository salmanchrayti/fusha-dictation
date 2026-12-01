from __future__ import annotations

import unittest

from fusha_dictation.app import select_external_window


class TestForegroundWindowSelection(unittest.TestCase):
    def test_keeps_previous_external_window_when_app_is_foreground(self):
        owners = {10: 200, 20: 100}
        self.assertEqual(select_external_window(20, 100, owners.get, 10), 10)

    def test_prefers_current_external_window(self):
        owners = {10: 200, 30: 300}
        self.assertEqual(select_external_window(30, 100, owners.get, 10), 30)

    def test_rejects_previous_window_owned_by_same_process(self):
        owners = {10: 100, 20: 100}
        self.assertIsNone(select_external_window(20, 100, owners.get, 10))


if __name__ == "__main__":
    unittest.main()
