"""语音识别引擎：Faster-Whisper（CTranslate2）封装。

设计口径：
- 懒加载：只有开启语音跟随时才导入 faster-whisper 并加载模型；关闭语音后 unload() 释放模型，
  不在未使用语音功能时占用模型内存 / 计算资源。
- CPU 优先：默认 device=cpu、compute_type=int8，限制线程数避免抢满 CPU；
  speech_device="auto" 时在检测到 CUDA 设备后使用 GPU（float16），否则回退 CPU。
- 模型查找顺序：环境变量 FLOATING_PROMPTER_MODELS_DIR → 程序同级 models/ → 项目根 models/
  → 用户数据目录 %APPDATA%\\FloatingTeleprompter\\models；都找不到时下载到用户数据目录。
- 转写使用 numpy float32 单声道 16kHz 音频，不依赖外部 ffmpeg 可执行文件。
"""
from __future__ import annotations

import gc
import os
import sys
import threading
from pathlib import Path
from typing import Callable

from app.settings import (
    APP_NAME,
    SPEECH_DEVICE_DEFAULT,
    SPEECH_MODELS,
    SPEECH_MODEL_DEFAULT,
)

_INITIAL_PROMPT = "以下是普通话的句子，使用简体中文。"


class SpeechEngineError(RuntimeError):
    """语音引擎错误（消息可直接呈现给用户）。"""


def _default_cache_dir() -> Path:
    appdata = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
    base = Path(appdata) / APP_NAME if appdata else Path.home() / f".{APP_NAME}"
    return base / "models"


def _app_root() -> str:
    """项目根（源码运行）或 EXE 所在目录（打包运行）。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class SpeechEngine:
    MODELS = SPEECH_MODELS

    def __init__(
        self,
        model_name: str = SPEECH_MODEL_DEFAULT,
        device: str = SPEECH_DEVICE_DEFAULT,
        models_root: str | None = None,
        cache_dir: str | os.PathLike[str] | None = None,
        status_callback: Callable[[str], None] | None = None,
    ) -> None:
        self.model_name = model_name if model_name in SPEECH_MODELS else SPEECH_MODEL_DEFAULT
        self.device = device if device in ("cpu", "auto") else SPEECH_DEVICE_DEFAULT
        self.models_root = models_root  # 可选：额外优先搜索的 models 根目录（测试/自定义）
        self.cache_dir = Path(cache_dir) if cache_dir else _default_cache_dir()
        self.status_callback = status_callback

        self._lock = threading.RLock()
        self._model = None
        self.active_device = ""
        self.compute_type = ""
        self.model_dir = ""

    # ---------- 状态 ----------
    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def _status(self, text: str) -> None:
        cb = self.status_callback
        if cb is not None:
            try:
                cb(text)
            except Exception:
                pass

    # ---------- 模型定位 ----------
    def search_roots(self) -> list[Path]:
        roots: list[Path] = []
        env_dir = os.environ.get("FLOATING_PROMPTER_MODELS_DIR")
        if env_dir:
            roots.append(Path(env_dir))
        if self.models_root:
            roots.append(Path(self.models_root))
        roots.append(Path(_app_root()) / "models")
        roots.append(self.cache_dir)
        # 去重保序
        seen: set[str] = set()
        out: list[Path] = []
        for r in roots:
            key = str(r)
            if key not in seen:
                seen.add(key)
                out.append(r)
        return out

    def find_model_dir(self, name: str | None = None) -> Path | None:
        name = name or self.model_name
        for root in self.search_roots():
            candidate = root / name
            if (candidate / "model.bin").is_file() and (candidate / "config.json").is_file():
                return candidate
        return None

    def ensure_model(self, name: str | None = None) -> Path:
        """返回本地模型目录；不存在时下载到用户数据目录。"""
        name = name or self.model_name
        found = self.find_model_dir(name)
        if found is not None:
            return found
        target = self.cache_dir / name
        self._status(f"首次使用：正在下载语音模型 {name}（约 75–150 MB）…")
        try:
            target.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise SpeechEngineError(f"无法创建模型目录 {target}：{exc}") from exc
        try:
            from faster_whisper.utils import download_model

            download_model(name, output_dir=str(target))
        except Exception as exc:  # 网络/磁盘错误统一转为可读消息
            raise SpeechEngineError(
                f"语音模型 {name} 下载失败：{exc}。可检查网络后重试，"
                f"或手动将 faster-whisper-{name} 模型文件放到 {target}"
            ) from exc
        if not ((target / "model.bin").is_file() and (target / "config.json").is_file()):
            raise SpeechEngineError(f"语音模型 {name} 不完整，请删除并重试：{target}")
        return target

    # ---------- 加载 / 释放 ----------
    def _resolve_device(self) -> tuple[str, str]:
        if self.device == "auto":
            try:
                import ctranslate2

                if ctranslate2.get_cuda_device_count() > 0:
                    return "cuda", "float16"
            except Exception:
                pass
        return "cpu", "int8"

    def load(self) -> None:
        """加载模型（阻塞，应在后台线程调用）。已加载时直接返回。"""
        with self._lock:
            if self._model is not None:
                return
            model_dir = self.ensure_model()
            device, compute_type = self._resolve_device()
            self._status(f"正在加载语音模型 {self.model_name}（{device}）…")
            try:
                from faster_whisper import WhisperModel

                threads = max(1, min(4, os.cpu_count() or 4))
                model = WhisperModel(
                    str(model_dir),
                    device=device,
                    compute_type=compute_type,
                    cpu_threads=threads,
                    local_files_only=True,
                )
            except ImportError as exc:
                raise SpeechEngineError(f"缺少语音识别依赖：{exc}") from exc
            except Exception as exc:
                raise SpeechEngineError(f"语音模型加载失败：{exc}") from exc
            self._model = model
            self.active_device = device
            self.compute_type = compute_type
            self.model_dir = str(model_dir)

    def unload(self) -> None:
        """卸载模型并释放内存（阻塞时间很短）。"""
        with self._lock:
            if self._model is not None:
                self._model = None
            self.active_device = ""
            self.compute_type = ""
        gc.collect()

    # ---------- 识别 ----------
    def transcribe(self, audio, language: str = "zh") -> str:
        """识别 16kHz 单声道 float32 numpy 音频，返回纯文本。"""
        with self._lock:
            if self._model is None:
                raise SpeechEngineError("语音模型尚未加载")
            try:
                import numpy as np
            except ImportError as exc:
                raise SpeechEngineError(f"缺少 numpy：{exc}") from exc
            samples = np.asarray(audio, dtype=np.float32)
            if samples.ndim > 1:
                samples = samples.reshape(-1)
            if samples.size < 1600:  # 少于 0.1 秒不做识别
                return ""
            try:
                segments, _info = self._model.transcribe(
                    samples,
                    language=language,
                    beam_size=1,
                    best_of=1,
                    vad_filter=False,
                    condition_on_previous_text=False,
                    without_timestamps=True,
                    temperature=0.0,
                    no_speech_threshold=0.75,
                    log_prob_threshold=-1.0,
                    compression_ratio_threshold=2.4,
                    initial_prompt=_INITIAL_PROMPT,
                )
                parts = [seg.text for seg in segments]
            except Exception as exc:
                raise SpeechEngineError(f"语音识别失败：{exc}") from exc
            return "".join(parts).strip()

    def transcribe_file(self, path: str, language: str = "zh") -> str:
        """识别音频文件（自检用；支持 8/16/32 位 PCM WAV，自动混音与重采样到 16kHz）。"""
        if not self.is_loaded:
            raise SpeechEngineError("语音模型尚未加载")
        audio = decode_wav_16k(path)
        return self.transcribe(audio, language=language)

    def info(self) -> dict:
        return {
            "model": self.model_name,
            "requested_device": self.device,
            "active_device": self.active_device,
            "compute_type": self.compute_type,
            "model_dir": self.model_dir,
            "loaded": self.is_loaded,
        }


def decode_wav_16k(path: str):
    """用标准库 wave 读取 PCM WAV 并转为 16kHz 单声道 float32（不依赖 ffmpeg/av）。"""
    import wave

    import numpy as np

    try:
        with wave.open(path, "rb") as w:
            channels = w.getnchannels()
            sample_rate = w.getframerate()
            width = w.getsampwidth()
            frames = w.readframes(w.getnframes())
    except (wave.Error, OSError) as exc:
        raise SpeechEngineError(f"读取音频文件失败（仅支持 WAV）：{exc}") from exc
    if width == 1:
        data = (np.frombuffer(frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 2:
        data = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    elif width == 4:
        data = np.frombuffer(frames, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise SpeechEngineError(f"不支持的 WAV 采样位宽：{width * 8} bit")
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    if sample_rate != 16000 and data.size > 1:
        target = max(1, int(round(data.size * 16000.0 / sample_rate)))
        data = np.interp(
            np.linspace(0.0, data.size - 1, target, dtype=np.float64),
            np.arange(data.size, dtype=np.float64),
            data.astype(np.float64),
        ).astype(np.float32)
    return np.ascontiguousarray(data, dtype=np.float32)
