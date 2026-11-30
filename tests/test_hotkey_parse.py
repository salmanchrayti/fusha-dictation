from __future__ import annotations

import unittest

from fusha_dictation.hotkeys import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    PRESET_HOTKEYS,
    format_hotkey,
    parse_hotkey,
    test_hotkey_available,
)


class TestHotkeys(unittest.TestCase):
    def test_default_and_presets(self):
        self.assertEqual(parse_hotkey("ctrl+alt+space"), (MOD_CONTROL | MOD_ALT, 0x20))
        for preset in PRESET_HOTKEYS:
            mods, vk = parse_hotkey(preset)
            self.assertGreater(mods, 0)
            self.assertGreater(vk, 0)

    def test_letters_and_function_keys(self):
        self.assertEqual(parse_hotkey("Ctrl+Shift+D"), (MOD_CONTROL | MOD_SHIFT, ord("D")))
        self.assertEqual(parse_hotkey("alt+f9"), (MOD_ALT, 0x78))
        self.assertEqual(format_hotkey("ctrl+alt+space"), "Ctrl + Alt + Space")

    def test_invalid(self):
        for bad in ("space", "ctrl", "ctrl+a+b", "ctrl+f99", "ctrl+ب"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_hotkey(bad)

    def test_availability_helper_is_not_collected_as_a_pytest_test(self):
        self.assertIs(test_hotkey_available.__test__, False)

    def test_reserved_conflict_detected(self):
        ok, msg = test_hotkey_available("win+l")
        self.assertFalse(ok)
        self.assertIn("محجوز", msg)


if __name__ == "__main__":
    unittest.main()
