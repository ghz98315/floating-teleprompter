"""麦克风采集：QtMultimedia QAudioSource -> 16kHz 单声道 float32 音频块。

- 仅依赖 PySide6.QtMultimedia，不引入额外音频库。
- 优先向设备请求 16000Hz / 单声道 / Int16；设备不支持时接受设备首选格式，
  在 Python 侧混音并线性重采样到 16kHz（Whisper 输入口径）。
- 通过 30ms 定时读取 QAudioSource 的 QIODevice，向上层发 chunk_ready(np.ndarray)。
"""
from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Signal


def _is_no_error(err) -> bool:
    """判断 QAudio 错误是否 NoError（按枚举 name，规避 PySide6 枚举对象比较不一致）。"""
    name = getattr(err, "name", "") or str(err).split(".")[-1]
    return name == "NoError"


class AudioCapture(QObject):
    chunk_ready = Signal(object)   # np.ndarray float32 单声道 16kHz
    error = Signal(str)
    stopped = Signal()

    POLL_MS = 30

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._source = None
        self._io = None
        self._fmt = None
        self._timer = QTimer(self)
        self._timer.setInterval(self.POLL_MS)
        self._timer.timeout.connect(self._poll)
        self._device_name = ""
        self._fallback_count = 0
        self._qa = None  # QAudio 枚举命名空间（start 时导入，避免模块顶层加载 QtMultimedia）

    # ---------- 状态 ----------
    @property
    def is_active(self) -> bool:
        return self._source is not None

    @property
    def device_name(self) -> str:
        return self._device_name

    def available_devices(self) -> list[str]:
        try:
            from PySide6.QtMultimedia import QMediaDevices

            return [d.description() for d in QMediaDevices.audioInputs()]
        except Exception:
            return []

    # ---------- 启停 ----------
    def start(self, device_description: str | None = None) -> bool:
        if self._source is not None:
            return True
        try:
            from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSource, QMediaDevices
        except Exception as exc:
            self.error.emit(f"音频模块不可用：{exc}")
            return False
        self._qa = QAudio

        try:
            device = None
            if device_description:
                for d in QMediaDevices.audioInputs():
                    if d.description() == device_description:
                        device = d
                        break
            if device is None:
                device = QMediaDevices.defaultAudioInput()
            if device is None or device.isNull():
                self.error.emit("未检测到麦克风设备，请连接麦克风后重试")
                return False

            fmt = QAudioFormat()
            fmt.setSampleRate(16000)
            fmt.setChannelCount(1)
            fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
            if not device.isFormatSupported(fmt):
                fmt = device.preferredFormat()

            source = QAudioSource(device, fmt, self)
            source.setBufferSize(16000 * 2 * 2)  # 约 2 秒缓冲，避免短时卡顿丢帧
            source.stateChanged.connect(self._on_state_changed)
            io = source.start()
            if io is None or not _is_no_error(source.error()):
                msg = self._error_text(source.error())
                source.deleteLater()
                self.error.emit(f"无法打开麦克风（{device.description()}）：{msg}")
                return False
            self._source = source
            self._io = io
            self._fmt = fmt
            self._device_name = device.description()
            self._timer.start()
            return True
        except Exception as exc:
            self._cleanup()
            self.error.emit(f"启动麦克风失败：{exc}")
            return False

    def stop(self) -> None:
        was_active = self._source is not None
        self._cleanup()
        if was_active:
            self.stopped.emit()

    # ---------- 内部 ----------
    def _cleanup(self) -> None:
        self._timer.stop()
        if self._source is not None:
            try:
                self._source.stateChanged.disconnect(self._on_state_changed)
            except Exception:
                pass
            try:
                self._source.stop()
            except Exception:
                pass
            try:
                self._source.deleteLater()
            except Exception:
                pass
        self._source = None
        self._io = None
        self._fmt = None

    def _error_text(self, err) -> str:
        """枚举名称转中文（PySide6 中 QAudio.Error 枚举对象直接 == 比较不可靠，统一按 name 判断）。"""
        name = getattr(err, "name", "") or str(err).split(".")[-1]
        mapping = {
            "NoError": "未知错误",
            "OpenError": "无法打开音频设备",
            "IOError": "音频设备读写错误",
            "UnderrunError": "音频缓冲下溢",
            "FatalError": "音频设备致命错误",
        }
        return mapping.get(name, str(err))

    def _on_state_changed(self, state) -> None:
        try:
            if self._source is None:
                return
            if getattr(state, "name", "") == "StoppedState":
                err = self._source.error()
                if not _is_no_error(err):
                    self.error.emit(f"麦克风中断：{self._error_text(err)}")
                self._cleanup()
                self.stopped.emit()
        except Exception:
            pass

    def _poll(self) -> None:
        if self._io is None:
            return
        try:
            data = bytes(self._io.readAll())
        except Exception:
            return
        if not data:
            return
        try:
            chunk = self._convert(data)
        except Exception as exc:
            self._fallback_count += 1
            if self._fallback_count <= 3:
                self.error.emit(f"音频格式转换失败：{exc}")
            return
        if chunk is not None and len(chunk) > 0:
            self.chunk_ready.emit(chunk)

    def _convert(self, data: bytes):
        import numpy as np

        fmt = self._fmt
        if fmt is None:
            return None
        sf = fmt.sampleFormat()
        if sf == fmt.SampleFormat.Int16:
            arr = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
        elif sf == fmt.SampleFormat.Float:
            arr = np.frombuffer(data, dtype=np.float32).astype(np.float32)
        elif sf == fmt.SampleFormat.Int32:
            arr = np.frombuffer(data, dtype=np.int32).astype(np.float32) / 2147483648.0
        elif sf == fmt.SampleFormat.UInt8:
            arr = (np.frombuffer(data, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        else:
            return None
        channels = max(1, int(fmt.channelCount()))
        if channels > 1:
            usable = (arr.size // channels) * channels
            if usable <= 0:
                return None
            arr = arr[:usable].reshape(-1, channels).mean(axis=1)
        rate = int(fmt.sampleRate())
        if rate != 16000 and arr.size > 1:
            target = max(1, int(round(arr.size * 16000.0 / rate)))
            arr = np.interp(
                np.linspace(0.0, arr.size - 1, target, dtype=np.float64),
                np.arange(arr.size, dtype=np.float64),
                arr.astype(np.float64),
            ).astype(np.float32)
        return np.ascontiguousarray(np.clip(arr, -1.0, 1.0), dtype=np.float32)
