from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fusha_dictation import config


class TestConfig(unittest.TestCase):
    def test_load_config_creates_lite_and_offline_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"FUSHA_DATA_DIR": tmp, "FUSHA_EDITION": "lite"}):
                result = config.load_config()
                self.assertEqual(result["engine"], "openai")
                self.assertFalse(result["setup_completed"])
                self.assertEqual(result["audio"]["samplerate"], 16000)
                self.assertTrue((Path(tmp) / "config.json").is_file())

        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"FUSHA_DATA_DIR": tmp, "FUSHA_EDITION": "offline"}):
                result = config.load_config()
                self.assertEqual(result["engine"], "local")
                self.assertFalse(result["local"]["allow_model_download"])

    def test_invalid_values_are_normalized(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"FUSHA_DATA_DIR": tmp, "FUSHA_EDITION": "offline"}):
                (Path(tmp) / "config.json").write_text(
                    json.dumps({
                        "engine": "missing-engine",
                        "audio": {"max_seconds": -5, "min_seconds": 900, "samplerate": 48000},
                        "local": {"beam_size": 0, "device": "quantum"},
                        "injection": {"mode": "unknown", "paste_delay_ms": -1},
                        "history": {"max_entries": -10},
                        "postprocess": {"custom_replacements": ["bad"]},
                    }),
                    encoding="utf-8",
                )
                result = config.load_config()
                self.assertEqual(result["engine"], "local")
                self.assertEqual(result["audio"]["samplerate"], 16000)
                self.assertEqual(result["audio"]["max_seconds"], 1)
                self.assertEqual(result["audio"]["min_seconds"], 1)
                self.assertEqual(result["local"]["beam_size"], 1)
                self.assertEqual(result["local"]["device"], "auto")
                self.assertEqual(result["injection"]["mode"], "paste")
                self.assertEqual(result["injection"]["paste_delay_ms"], 0)
                self.assertEqual(result["history"]["max_entries"], 0)
                self.assertEqual(result["postprocess"]["custom_replacements"], {})

    def test_legacy_regional_language_is_normalized_to_iso_639_1(self):
        cfg = config.build_default_config("lite")
        cfg["language"] = "ar-SA"
        self.assertEqual(config._validate_config(cfg)["language"], "ar")

    def test_malformed_nested_section_falls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"FUSHA_DATA_DIR": tmp}):
                (Path(tmp) / "config.json").write_text('{"audio": "invalid"}', encoding="utf-8")
                result = config.load_config()
                self.assertEqual(result["audio"]["samplerate"], 16000)
                self.assertEqual(result["audio"]["max_seconds"], 120)

    def test_string_values_do_not_enable_boolean_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"FUSHA_DATA_DIR": tmp}):
                (Path(tmp) / "config.json").write_text(
                    json.dumps({"history": {"enabled": "false"}, "injection": {"restore_clipboard": "false"}}),
                    encoding="utf-8",
                )
                result = config.load_config()
                self.assertTrue(result["history"]["enabled"])
                self.assertTrue(result["injection"]["restore_clipboard"])


if __name__ == "__main__":
    unittest.main()
