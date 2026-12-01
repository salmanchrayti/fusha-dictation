from __future__ import annotations

import unittest

from fusha_dictation.app import can_start_recording, select_external_window, should_recover_error
from fusha_dictation.states import State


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

    def test_runtime_error_recovers_when_engine_exists(self):
        self.assertTrue(should_recover_error(State.PROCESSING, True))
        self.assertTrue(should_recover_error(State.READY, True))

    def test_engine_loading_error_does_not_auto_recover(self):
        self.assertFalse(should_recover_error(State.LOADING, True))
        self.assertFalse(should_recover_error(State.LOADING, False))
        self.assertFalse(should_recover_error(State.READY, False))

    def test_recording_requires_ready_engine_and_idle_state(self):
        self.assertTrue(can_start_recording(State.READY, True))
        self.assertFalse(can_start_recording(State.LOADING, True))
        self.assertFalse(can_start_recording(State.READY, False))
        self.assertFalse(can_start_recording(State.LISTENING, True))
        self.assertFalse(can_start_recording(State.PROCESSING, True))


if __name__ == "__main__":
    unittest.main()
