from __future__ import annotations

import unittest

from fusha_dictation.asr import privacy_note_for_engine


class TestEnginePrivacyNotice(unittest.TestCase):
    def test_local_notice_says_audio_stays_on_device(self):
        note = privacy_note_for_engine("local")
        self.assertIn("محلياً بالكامل", note)
        self.assertIn("لا يغادر أي صوت جهازك", note)

    def test_cloud_notices_name_the_provider(self):
        expected = {
            "openai": "OpenAI",
            "groq": "Groq",
            "azure": "Azure Speech",
        }
        for engine_id, provider in expected.items():
            with self.subTest(engine=engine_id):
                self.assertIn(provider, privacy_note_for_engine(engine_id))

    def test_unknown_engine_has_safe_notice(self):
        self.assertIn("لم يتم تحديد", privacy_note_for_engine("unknown"))


if __name__ == "__main__":
    unittest.main()
