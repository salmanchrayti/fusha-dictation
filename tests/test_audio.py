from __future__ import annotations

import array
import tempfile
import unittest
from types import SimpleNamespace
from pathlib import Path

from fusha_dictation.audio import (
    AudioDevice,
    completed_wave_buffer_chunks,
    find_device_position,
    duration_seconds,
    list_input_devices,
    load_wav_16k,
    rms,
    slice_audio,
    to_wav_bytes,
)


class TestAudio(unittest.TestCase):
    def test_device_selection_matches_index_not_digits_inside_name(self):
        devices = [
            AudioDevice(index=None, name="ميكروفون النظام الافتراضي", is_default=True),
            AudioDevice(index=1, name="Headset (WH-1000XM3)"),
            AudioDevice(index=2, name="Microphone 1"),
        ]
        self.assertEqual(find_device_position(devices, 1), 1)
        self.assertEqual(find_device_position(devices, "Headset (WH-1000XM3)"), 1)
        self.assertEqual(find_device_position(devices, "1"), 1)
        self.assertEqual(find_device_position(devices, 99), 0)

    def test_winmm_stop_drain_collects_done_nonempty_buffers_in_ring_order(self):
        buffers = [
            (SimpleNamespace(dwFlags=1, dwBytesRecorded=2), SimpleNamespace(raw=b"aa")),
            (SimpleNamespace(dwFlags=0, dwBytesRecorded=0), SimpleNamespace(raw=b"")),
            (SimpleNamespace(dwFlags=1, dwBytesRecorded=3), SimpleNamespace(raw=b"ccc")),
            (SimpleNamespace(dwFlags=1, dwBytesRecorded=0), SimpleNamespace(raw=b"")),
        ]
        self.assertEqual(completed_wave_buffer_chunks(buffers, start_index=2), [b"ccc", b"aa"])

    def test_rms_handles_empty_and_pcm16(self):
        self.assertEqual(rms(array.array("h")), 0.0)
        self.assertAlmostEqual(rms([1.0, -1.0]), 1.0, places=5)
        pcm = array.array("h", [16384, -16384])
        self.assertAlmostEqual(rms(pcm), 0.5, places=4)

    def test_wav_bytes_and_load_roundtrip(self):
        pcm = array.array("h", [0, 10000, -10000, 5000])
        payload = to_wav_bytes(pcm, 16000)
        self.assertEqual(payload[:4], b"RIFF")
        self.assertEqual(payload[8:12], b"WAVE")

        with tempfile.TemporaryDirectory() as tmp:
            wav_path = Path(tmp) / "sample.wav"
            wav_path.write_bytes(payload)
            loaded = load_wav_16k(str(wav_path))
            self.assertAlmostEqual(duration_seconds(loaded, 16000), 4 / 16000, places=6)

    def test_slice_audio(self):
        pcm = array.array("h", [1, 2, 3, 4, 5])
        sliced = slice_audio(pcm, 1, 4)
        self.assertEqual(list(sliced), [2, 3, 4])

    def test_numpy_compatibility_if_installed(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("numpy غير مثبت في بيئة Lite")
        arr = np.array([1.0, -1.0], dtype=np.float32)
        self.assertAlmostEqual(rms(arr), 1.0, places=5)
        payload = to_wav_bytes(arr, 16000)
        self.assertEqual(payload[:4], b"RIFF")

    def test_list_input_devices_returns_list(self):
        devs = list_input_devices()
        self.assertIsInstance(devs, list)


if __name__ == "__main__":
    unittest.main()
