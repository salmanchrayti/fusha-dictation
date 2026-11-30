from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fusha_dictation.history import History


class TestHistory(unittest.TestCase):
    def test_zero_max_entries_disables_retention(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "history.jsonl"
            history = History(p, {"enabled": True, "max_entries": 0})
            history.add("نص تجريبي", "local", 1.2)
            self.assertEqual(history.recent(), [])
            self.assertEqual(p.read_text(encoding="utf-8"), "")

    def test_history_keeps_only_latest_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            history = History(Path(tmp) / "history.jsonl", {"enabled": True, "max_entries": 2})
            history.add("الأول", "local", 1)
            history.add("الثاني", "local", 2)
            history.add("الثالث", "local", 3)
            self.assertEqual([item["text"] for item in history.recent()], ["الثاني", "الثالث"])

    def test_delete_one_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            history = History(Path(tmp) / "history.jsonl", {"enabled": True, "max_entries": 10})
            history.add("الأول", "local", 1)
            history.add("الثاني", "local", 2)
            self.assertTrue(history.delete_at(0))
            self.assertEqual([item["text"] for item in history.recent()], ["الثاني"])
            self.assertFalse(history.delete_at(5))

    def test_clear_all_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.jsonl"
            history = History(path, {"enabled": True, "max_entries": 10})
            history.add("نص", "local", 1)
            history.clear()
            self.assertEqual(history.recent(), [])
            self.assertEqual(path.read_text(encoding="utf-8"), "")

    def test_disabled_history_does_not_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.jsonl"
            history = History(path, {"enabled": False, "max_entries": 10})
            history.add("نص خاص", "local", 1)
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
