# -*- coding: utf-8 -*-
"""语音识别引擎封装单元测试（不加载真实模型/不联网）。"""
import math
import os
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from speech.speech_engine import (
    SpeechEngine,
    SpeechEngineError,
    _app_root,
    _default_cache_dir,
    decode_wav_16k,
)


def _write_wav(path: Path, sample_rate: int = 22050, channels: int = 1,
               seconds: float = 0.5, freq: float = 440.0) -> None:
    n = int(sample_rate * seconds)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n):
            value = int(12000 * math.sin(2 * math.pi * freq * i / sample_rate))
            for _ in range(channels):
                frames += struct.pack("<h", value)
        w.writeframes(bytes(frames))


class TestSpeechEngine(unittest.TestCase):
    def test_defaults_and_invalid_values(self):
        e = SpeechEngine()
        self.assertEqual(e.model_name, "base")
        self.assertEqual(e.device, "cpu")
        self.assertFalse(e.is_loaded)
        e2 = SpeechEngine(model_name="huge", device="tpu")
        self.assertEqual(e2.model_name, "base")
        self.assertEqual(e2.device, "cpu")

    def test_search_roots_order_env_then_extra_then_app_then_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_dir = os.path.join(tmp, "envmodels")
            extra = os.path.join(tmp, "extra")
            cache = os.path.join(tmp, "cache")
            with mock.patch.dict(os.environ, {"FLOATING_PROMPTER_MODELS_DIR": env_dir}):
                e = SpeechEngine(models_root=extra, cache_dir=cache)
                roots = [str(p) for p in e.search_roots()]
            self.assertEqual(roots[0], env_dir)
            self.assertEqual(roots[1], extra)
            self.assertEqual(roots[2], os.path.join(_app_root(), "models"))
            self.assertEqual(roots[-1], cache)

    def test_find_model_dir_requires_model_and_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "models"
            good = root / "small"
            good.mkdir(parents=True)
            bad = root / "medium"
            bad.mkdir(parents=True)
            (bad / "model.bin").write_bytes(b"0")
            with mock.patch.dict(os.environ, {"FLOATING_PROMPTER_MODELS_DIR": str(root)}):
                e = SpeechEngine(model_name="small", cache_dir=Path(tmp) / "cache")
                self.assertIsNone(e.find_model_dir("small"))
                self.assertIsNone(e.find_model_dir("medium"))
                (good / "model.bin").write_bytes(b"0")
                self.assertIsNone(e.find_model_dir("small"))
                (good / "config.json").write_text("{}", encoding="utf-8")
                self.assertEqual(e.find_model_dir("small"), good)
                # medium 只有 model.bin 仍无效
                (bad / "config.json").write_text("{}", encoding="utf-8")
                self.assertEqual(e.find_model_dir("medium"), bad)

    def test_project_models_available(self):
        root = Path(_app_root()) / "models" / "base"
        if (root / "model.bin").is_file() and (root / "config.json").is_file():
            e = SpeechEngine(model_name="base", cache_dir=Path(tempfile.gettempdir()) / "no-cache")
            self.assertEqual(e.find_model_dir("base"), root)

    def test_resolve_device_cpu_and_auto(self):
        e = SpeechEngine(device="cpu")
        self.assertEqual(e._resolve_device(), ("cpu", "int8"))
        with mock.patch.dict(sys.modules, {"ctranslate2": SimpleNamespace(get_cuda_device_count=lambda: 0)}):
            self.assertEqual(SpeechEngine(device="auto")._resolve_device(), ("cpu", "int8"))
        with mock.patch.dict(sys.modules, {"ctranslate2": SimpleNamespace(get_cuda_device_count=lambda: 2)}):
            self.assertEqual(SpeechEngine(device="auto")._resolve_device(), ("cuda", "float16"))
        with mock.patch.dict(sys.modules, {"ctranslate2": SimpleNamespace(get_cuda_device_count=lambda: 1 / 0)}):
            self.assertEqual(SpeechEngine(device="auto")._resolve_device(), ("cpu", "int8"))

    def test_transcribe_before_load_raises(self):
        e = SpeechEngine()
        with self.assertRaises(SpeechEngineError):
            e.transcribe(__import__("numpy").zeros(2000, dtype="float32"))

    def test_load_failure_wrapped_when_download_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            e = SpeechEngine(model_name="small", cache_dir=Path(tmp) / "cache",
                             models_root=Path(tmp) / "none")
            fake_utils = SimpleNamespace(download_model=mock.Mock(side_effect=RuntimeError("网络不可用")))
            fake_pkg = SimpleNamespace(utils=fake_utils)
            errors = []
            e.status_callback = errors.append
            with mock.patch.dict(sys.modules, {"faster_whisper": fake_pkg, "faster_whisper.utils": fake_utils}):
                with mock.patch.dict(os.environ, {"FLOATING_PROMPTER_MODELS_DIR": str(Path(tmp) / "none")}):
                    with self.assertRaises(SpeechEngineError) as ctx:
                        e.load()
            self.assertIn("下载失败", str(ctx.exception))
            self.assertTrue(any("下载语音模型" in s for s in errors))
            self.assertFalse(e.is_loaded)

    def test_load_with_fake_faster_whisper_and_transcribe(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "models"
            model_dir = root / "tiny"
            model_dir.mkdir(parents=True)
            (model_dir / "model.bin").write_bytes(b"0")
            (model_dir / "config.json").write_text("{}", encoding="utf-8")

            calls = {}

            class _Seg:
                def __init__(self, text):
                    self.text = text

            class FakeWhisperModel:
                def __init__(self, path, **kwargs):
                    calls["init"] = (path, kwargs)

                def transcribe(self, audio, **kwargs):
                    calls["transcribe"] = (audio, kwargs)
                    return [_Seg(" 你好"), _Seg("世界 ")], SimpleNamespace(language="zh")

            fake_pkg = SimpleNamespace(WhisperModel=FakeWhisperModel)
            with mock.patch.dict(os.environ, {"FLOATING_PROMPTER_MODELS_DIR": str(root)}):
                with mock.patch.dict(sys.modules, {"faster_whisper": fake_pkg}):
                    e = SpeechEngine(model_name="tiny", device="cpu", cache_dir=Path(tmp) / "cache")
                    e.load()
                    self.assertTrue(e.is_loaded)
                    self.assertEqual(e.model_dir, str(model_dir))
                    self.assertEqual(calls["init"][0], str(model_dir))
                    self.assertEqual(calls["init"][1]["device"], "cpu")
                    self.assertEqual(calls["init"][1]["compute_type"], "int8")
                    self.assertTrue(calls["init"][1]["local_files_only"])
                    self.assertTrue(1 <= calls["init"][1]["cpu_threads"] <= 4)

                    import numpy as np
                    # 短音频直接返回空
                    self.assertEqual(e.transcribe(np.zeros(100, dtype=np.float32)), "")
                    # 正常音频：拼接各段并 strip
                    out = e.transcribe(np.zeros(2000, dtype=np.float32))
                    self.assertEqual(out, "你好世界")
                    audio_arg, kw = calls["transcribe"]
                    self.assertEqual(audio_arg.shape, (2000,))
                    self.assertEqual(kw["language"], "zh")
                    self.assertEqual(kw["beam_size"], 1)
                    self.assertFalse(kw["vad_filter"])
                    self.assertFalse(kw["condition_on_previous_text"])
                    self.assertIn("普通话", kw["initial_prompt"])
                    info = e.info()
                    self.assertTrue(info["loaded"])
                    self.assertEqual(info["model"], "tiny")
                    self.assertEqual(info["active_device"], "cpu")

                    e.unload()
                    self.assertFalse(e.is_loaded)
                    self.assertEqual(e.active_device, "")
                    self.assertIsNone(e._model)
                    # 已加载时 load 不重复初始化
                    e.load()
                    e.load()
                    self.assertEqual(e._model is not None, True)
                    e.unload()
                    self.assertFalse(e.is_loaded)


class TestDecodeWav(unittest.TestCase):
    def test_decode_resamples_and_normalizes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tone.wav"
            _write_wav(path, sample_rate=22050, channels=2, seconds=0.5)
            audio = decode_wav_16k(str(path))
            self.assertEqual(str(audio.dtype), "float32")
            self.assertEqual(audio.ndim, 1)
            self.assertAlmostEqual(audio.size, 8000, delta=2)
            self.assertLessEqual(float(abs(audio).max()), 0.5)
            self.assertGreater(float(abs(audio).max()), 0.1)

    def test_decode_16k_mono_keeps_length(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "m.wav"
            _write_wav(path, sample_rate=16000, channels=1, seconds=0.25)
            audio = decode_wav_16k(str(path))
            self.assertEqual(audio.size, 4000)

    def test_decode_invalid_file_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.wav"
            path.write_bytes(b"not a wav file")
            with self.assertRaises(SpeechEngineError):
                decode_wav_16k(str(path))

    def test_cache_dir_under_appdata(self):
        p = _default_cache_dir()
        self.assertEqual(p.name, "models")
        self.assertIn("FloatingTeleprompter", str(p))


if __name__ == "__main__":
    unittest.main()
