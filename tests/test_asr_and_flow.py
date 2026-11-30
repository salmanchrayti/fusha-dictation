from __future__ import annotations

import array
import json
import os
import tempfile
import types
from types import SimpleNamespace
import unittest
from pathlib import Path
from unittest.mock import patch

from fusha_dictation import config
from fusha_dictation.app import Controller
from fusha_dictation.asr import TranscriptionError, create_engine, list_providers
from fusha_dictation.asr.azure_speech import AzureSpeechEngine
from fusha_dictation.asr.moonshine import MoonshineEngine
from fusha_dictation.asr.openai_api import OpenAIEngine


class TestASRAndFlow(unittest.TestCase):
    def test_provider_list_order_differs_between_editions(self):
        lite_ids = [p.id for p in list_providers("lite")]
        off_ids = [p.id for p in list_providers("offline")]
        self.assertEqual(lite_ids[0], "openai")
        self.assertEqual(off_ids[0], "local")

    def test_openai_and_groq_missing_key_raises(self):
        cfg = config.build_default_config("lite")
        with patch("fusha_dictation.asr.openai_api.get_secret", return_value=""):
            eng = create_engine(cfg, Path("."))
            self.assertIsInstance(eng, OpenAIEngine)
            with self.assertRaises(TranscriptionError):
                eng.transcribe(array.array("h", [100] * 1600), 16000)

    def test_openai_chunks_long_audio_and_joins_text(self):
        cfg = config.build_default_config("lite")
        eng = OpenAIEngine(cfg)
        long_audio = array.array("h", [500] * (16000 * 600))  # 10 دقائق
        calls = []

        def fake_post(url, data, headers, timeout):
            calls.append(url)
            return json.dumps({"text": f"فقرة {len(calls)}"}).encode("utf-8")

        with patch("fusha_dictation.asr.openai_api.get_secret", return_value="sk-test-123456"), \
             patch("fusha_dictation.asr.openai_api.http_post", side_effect=fake_post):
            out = eng.transcribe(long_audio, 16000)
        self.assertEqual(len(calls), 2)
        self.assertEqual(out, "فقرة 1 فقرة 2")

    def test_azure_chunks_over_55_seconds(self):
        cfg = config.build_default_config("lite")
        cfg["engine"] = "azure"
        eng = AzureSpeechEngine(cfg)
        long_audio = array.array("h", [500] * (16000 * 65))
        calls = []

        def fake_post(url, data, headers, timeout):
            calls.append(url)
            return json.dumps({"RecognitionStatus": "Success", "DisplayText": f"جزء {len(calls)}"}).encode("utf-8")

        with patch("fusha_dictation.asr.azure_speech.get_secret", side_effect=["az-key", "westeurope"]), \
             patch("fusha_dictation.asr.azure_speech.http_post", side_effect=fake_post):
            out = eng.transcribe(long_audio, 16000)
        self.assertEqual(len(calls), 2)
        self.assertEqual(out, "جزء 1 جزء 2")

    def _fake_moonshine_modules(self, calls):
        package = types.ModuleType("moonshine_voice")

        class FakeTranscriber:
            def __init__(self, **kwargs):
                calls.append(("transcriber", kwargs))
                self.kwargs = kwargs

            def set_context(self, value):
                calls.append(("context", value))

            def set_keyterms(self, value):
                calls.append(("keyterms", value))

            def transcribe_without_streaming(self, samples, sample_rate, flags=0):
                calls.append(("transcribe", len(samples), sample_rate, flags))
                return SimpleNamespace(lines=[SimpleNamespace(text="مرحبا بالعالم")])

            def close(self):
                calls.append(("close",))

        package.Transcriber = FakeTranscriber
        download = types.ModuleType("moonshine_voice.download")
        group = {
            "base_url": "https://models.example/moonshine/ar-tiny",
            "files": [{"name": "encoder.ort"}, {"name": "decoder.ort"}, {"name": "tokenizer.bin"}],
        }
        download.find_model_info = lambda language: {"language": language, "model_arch": 1}
        download._primary_stt_group = lambda info: group

        def fake_download(info, cache_root):
            calls.append(("download", info, str(cache_root)))
            model_dir = Path(cache_root) / "models.example/moonshine/ar-tiny"
            model_dir.mkdir(parents=True, exist_ok=True)
            for item in group["files"]:
                (model_dir / item["name"]).write_bytes(b"test")
            return str(model_dir), 1

        download.download_model_from_info = fake_download
        return {"moonshine_voice": package, "moonshine_voice.download": download}, group

    def test_cached_moonshine_load_uses_local_model(self):
        cfg = config.build_default_config("offline")
        calls = []
        fake_modules, group = self._fake_moonshine_modules(calls)
        with tempfile.TemporaryDirectory() as tmp:
            model_dir = Path(tmp) / "models.example/moonshine/ar-tiny"
            model_dir.mkdir(parents=True)
            for item in group["files"]:
                (model_dir / item["name"]).write_bytes(b"cached")
            eng = MoonshineEngine(cfg, Path(tmp))
            with patch.dict("sys.modules", fake_modules):
                self.assertTrue(eng.health_check()[0])
                eng.load()
        self.assertEqual(calls[0][0], "download")
        self.assertEqual(calls[1][0], "transcriber")
        self.assertEqual(calls[1][1]["options"]["max_tokens_per_second"], 13.0)

    def test_uncached_moonshine_download_requires_explicit_consent(self):
        cfg = config.build_default_config("offline")
        cfg["local"]["allow_model_download"] = False
        calls = []
        fake_modules, _ = self._fake_moonshine_modules(calls)
        with tempfile.TemporaryDirectory() as tmp:
            eng = MoonshineEngine(cfg, Path(tmp))
            with patch.dict("sys.modules", fake_modules):
                with self.assertRaisesRegex(TranscriptionError, "غير منزّل"):
                    eng.load()
        self.assertEqual(calls, [])

    def test_uncached_moonshine_download_with_consent_is_allowed(self):
        cfg = config.build_default_config("offline")
        cfg["local"]["allow_model_download"] = True
        calls = []
        fake_modules, _ = self._fake_moonshine_modules(calls)
        with tempfile.TemporaryDirectory() as tmp:
            eng = MoonshineEngine(cfg, Path(tmp))
            with patch.dict("sys.modules", fake_modules):
                eng.load()
        self.assertEqual(calls[0][0], "download")
        self.assertEqual(calls[1][0], "transcriber")

    def test_moonshine_download_works_without_stderr(self):
        cfg = config.build_default_config("offline")
        cfg["local"]["allow_model_download"] = True
        calls = []
        fake_modules, _ = self._fake_moonshine_modules(calls)
        download_module = fake_modules["moonshine_voice.download"]
        original_download = download_module.download_model_from_info

        def checked_download(*args, **kwargs):
            import sys
            self.assertIsNotNone(sys.stderr)
            sys.stderr.write("progress test\\n")
            return original_download(*args, **kwargs)

        download_module.download_model_from_info = checked_download

        with tempfile.TemporaryDirectory() as tmp:
            eng = MoonshineEngine(cfg, Path(tmp))
            with patch.dict("sys.modules", fake_modules), \
                 patch("fusha_dictation.asr.moonshine.sys.stderr", None):
                eng.load()

        self.assertEqual(calls[0][0], "download")
        self.assertEqual(calls[1][0], "transcriber")

    def test_moonshine_transcription_converts_audio_and_joins_lines(self):
        cfg = config.build_default_config("offline")
        cfg["local"]["allow_model_download"] = True
        calls = []
        fake_modules, _ = self._fake_moonshine_modules(calls)
        with tempfile.TemporaryDirectory() as tmp:
            eng = MoonshineEngine(cfg, Path(tmp))
            with patch.dict("sys.modules", fake_modules), \
                 patch("fusha_dictation.asr.moonshine.to_float32_numpy", return_value=[0.1, -0.1]):
                result = eng.transcribe(array.array("h", [100, -100]), 16000)
        self.assertEqual(result, "مرحبا بالعالم")
        self.assertIn(("transcribe", 2, 16000, 0), calls)

    def test_controller_pipeline_integration_with_mocked_io(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"FUSHA_DATA_DIR": tmp, "FUSHA_EDITION": "lite"}):
                with patch("fusha_dictation.app.TrayUI"), patch("fusha_dictation.app.Overlay"):
                    ctrl = Controller()
                    injected = []

                    class FakeEngine:
                        is_cloud = True

                        def describe(self):
                            return "fake"

                        def load(self):
                            pass

                        def unload(self):
                            pass

                        def transcribe(self, audio, sr):
                            return "مرحبا بكم, في صوت الفصحى ?"

                    class FakeInjector:
                        def inject(self, text, target_hwnd=None):
                            injected.append(text)

                    sample = array.array("h", [3000, -3000] * 8000)  # 1 ثانية غير صامتة
                    ctrl._process(sample, False, ctrl._generation, ctrl.cfg, FakeEngine(), FakeInjector(), ctrl.history)
                    self.assertEqual(injected, ["مرحبا بكم، في صوت الفصحى؟"])
                    recent = ctrl.history.recent(5)
                    self.assertEqual(len(recent), 1)
                    self.assertEqual(recent[0]["text"], "مرحبا بكم، في صوت الفصحى؟")
                    ctrl.quit()


if __name__ == "__main__":
    unittest.main()
