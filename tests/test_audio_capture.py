# -*- coding: utf-8 -*-
"""音频采集格式转换与错误判断单元测试（不打开真实麦克风设备）。"""
import unittest

import numpy as np

from PySide6.QtMultimedia import QAudioFormat

from speech.audio_capture import AudioCapture, _is_no_error
from tests.qt_env import ensure_app


class TestAudioCaptureConvert(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ensure_app()

    def setUp(self):
        self.cap = AudioCapture()

    def tearDown(self):
        self.cap.deleteLater()

    def _fmt(self, rate=16000, channels=1, sample_format=QAudioFormat.SampleFormat.Int16):
        f = QAudioFormat()
        f.setSampleRate(rate)
        f.setChannelCount(channels)
        f.setSampleFormat(sample_format)
        self.cap._fmt = f
        return f

    def test_is_no_error_helper(self):
        class _E:
            def __init__(self, name):
                self.name = name

        self.assertTrue(_is_no_error(_E("NoError")))
        self.assertFalse(_is_no_error(_E("OpenError")))
        self.assertTrue(_is_no_error("QAudio.Error.NoError"))
        self.assertFalse(_is_no_error("QAudio.Error.IOError"))

    def test_int16_mono_16k_passthrough_scaled(self):
        self._fmt(16000, 1)
        data = np.array([0, 16384, -16384, 32767, -32768], dtype=np.int16).tobytes()
        out = self.cap._convert(data)
        self.assertEqual(out.dtype, np.float32)
        self.assertEqual(out.shape, (5,))
        np.testing.assert_allclose(out, [0.0, 0.5, -0.5, 32767 / 32768.0, -1.0], atol=1e-4)

    def test_int16_stereo_mix_and_resample_44k_to_16k(self):
        self._fmt(44100, 2)
        frames = 4410  # 0.1s → 1600 samples @16k
        t = np.arange(frames, dtype=np.float32) / 44100.0
        left = (0.5 * np.sin(2 * np.pi * 200.0 * t)).astype(np.float32)
        right = (0.3 * np.sin(2 * np.pi * 200.0 * t)).astype(np.float32)
        inter = np.empty(frames * 2, dtype=np.float32)
        inter[0::2] = left
        inter[1::2] = right
        data = (inter * 32767.0).astype(np.int16).tobytes()
        out = self.cap._convert(data)
        self.assertEqual(out.dtype, np.float32)
        self.assertAlmostEqual(out.size, 1600, delta=2)
        self.assertLessEqual(float(np.abs(out).max()), 0.45)
        self.assertGreater(float(np.abs(out).max()), 0.05)

    def test_float_and_int32_and_uint8(self):
        self._fmt(16000, 1, QAudioFormat.SampleFormat.Float)
        data = np.array([-1.0, -0.25, 0.0, 0.75, 2.0], dtype=np.float32).tobytes()
        out = self.cap._convert(data)
        np.testing.assert_allclose(out, [-1.0, -0.25, 0.0, 0.75, 1.0], atol=1e-5)

        self._fmt(16000, 1, QAudioFormat.SampleFormat.Int32)
        vals = np.array([0, 1 << 30, -(1 << 30)], dtype=np.int32)
        out = self.cap._convert(vals.tobytes())
        np.testing.assert_allclose(out, [0.0, 0.5, -0.5], atol=1e-4)

        self._fmt(16000, 1, QAudioFormat.SampleFormat.UInt8)
        vals = np.array([128, 192, 64], dtype=np.uint8)
        out = self.cap._convert(vals.tobytes())
        np.testing.assert_allclose(out, [0.0, 0.5, -0.5], atol=1e-4)

    def test_odd_bytes_for_stereo_are_trimmed(self):
        self._fmt(16000, 2)
        vals = np.array([100, 200, 300], dtype=np.int16)  # 3 个样本，不够 2 声道整帧
        out = self.cap._convert(vals.tobytes())
        self.assertEqual(out.shape, (1,))
        self.assertAlmostEqual(float(out[0]), (100 + 200) / 2 / 32768.0, places=4)

    def test_empty_and_single_sample(self):
        self._fmt(44100, 1)
        self.assertEqual(self.cap._convert(b"").size, 0)
        out = self.cap._convert(np.array([1000], dtype=np.int16).tobytes())
        self.assertEqual(out.shape, (1,))

    def test_no_format_returns_none(self):
        self.cap._fmt = None
        self.assertIsNone(self.cap._convert(b"\x00\x00"))

    def test_initial_state(self):
        self.assertFalse(self.cap.is_active)
        self.assertEqual(self.cap.device_name, "")


if __name__ == "__main__":
    unittest.main()
