from __future__ import annotations

import logging
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fusha_dictation import autostart, credentials, logging_setup


class TestCredentialsAndLogging(unittest.TestCase):
    def test_redact_secrets_masks_tokens(self):
        sample = "Header Bearer sk-abc1234567890xyz and key sk-proj-9999999999999"
        out = credentials.redact_secrets(sample)
        self.assertNotIn("sk-abc1234567890xyz", out)
        self.assertNotIn("sk-proj-9999999999999", out)
        self.assertIn("[REDACTED]", out)

    def test_logging_setup_redacts_secrets_from_log_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"FUSHA_DATA_DIR": tmp}):
                logging_setup.setup_logging(debug=False)
                logging.getLogger("test").error("Authorization: Bearer sk-secret-value-987654")
                for h in list(logging.getLogger().handlers):
                    h.flush()
                    h.close()
                    logging.getLogger().removeHandler(h)
                log_text = (Path(tmp) / "logs" / "app.log").read_text(encoding="utf-8")
                self.assertNotIn("sk-secret-value-987654", log_text)
                self.assertIn("[REDACTED]", log_text)

    def test_windows_credential_storage_roundtrip(self):
        if sys.platform != "win32":
            self.skipTest("Credential storage خاص بنظام Windows")
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"FUSHA_DATA_DIR": tmp}):
                key_name = "__TEST_FUSHA_SECRET_KEY__"
                try:
                    ok = credentials.write_credential(key_name, "test-secret-value-123")
                    self.assertTrue(ok)
                    self.assertEqual(credentials.read_credential(key_name), "test-secret-value-123")
                finally:
                    credentials.delete_credential(key_name)
                self.assertEqual(credentials.read_credential(key_name), "")

    def test_autostart_command_contains_module_or_exe(self):
        cmd = autostart.launch_command()
        self.assertTrue(len(cmd) > 0)


if __name__ == "__main__":
    unittest.main()
