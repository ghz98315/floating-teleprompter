"""语音跟随控制器：麦克风音频 -> 语音识别 -> 文本匹配 -> 段落定位 -> 平滑滚动。

状态机（对外呈现）：
- off      未开启
- loading  正在加载模型 / 下载模型 / 打开麦克风
- on       语音跟随开启
- paused   语音跟随暂停（停止采集与识别，保留模型与阅读位置）
- manual   手动控制（用户手动滚动接管后进入；可点“重新同步”恢复跟随）
- error    加载 / 设备异常

流程与防抖：
- 麦克风 16kHz 音频块进入环形缓冲（最多 12 秒），按自适应能量门限做语音活动检测（VAD）：
  检测到句末静音（≥0.40s 且有语音）或持续说话（≥0.80s）才触发一次识别；静音/空闲时不识别、不占 CPU。
- 识别在后台线程串行执行，取最近 5 秒音频窗口；结果回到主线程后用 TextMatcher 定位段落。
- 连续确认：低置信度结果需连续 2 次命中同一段落（或 ±1 段）才提交；高置信度（≥88）单次提交；
  向回退（回翻到更早段落）需要更高置信度或连续 3 次确认，避免识别噪声导致提词窗频繁跳动。
- 提交后调用 ScrollController.scroll_to_block(block, ratio=0.32)：当前段位于视口中部偏上，平滑滚动。
- 用户手动滚动（滚轮/键盘/回到顶部）后进入 manual 状态停止自动跟随；重新同步以当前视口顶部段落为锚点恢复。
- 关闭语音时停止采集并卸载模型，不保留额外计算资源。
"""
from __future__ import annotations

import threading
import time
from collections import deque

import numpy as np
from PySide6.QtCore import QObject, Signal

from app.settings import (
    SPEECH_BACKTRACK_SCORE,
    SPEECH_CONFIRM_COUNT,
    SPEECH_DEVICE_DEFAULT,
    SPEECH_FOLLOW_RATIO,
    SPEECH_HIGH_SCORE,
    SPEECH_MIN_SCORE,
    SPEECH_MODEL_DEFAULT,
)
from speech.audio_capture import AudioCapture
from speech.speech_engine import SpeechEngine
from speech.text_matcher import TextMatcher, normalize_text

STATE_OFF = "off"
STATE_LOADING = "loading"
STATE_ON = "on"
STATE_PAUSED = "paused"
STATE_MANUAL = "manual"
STATE_ERROR = "error"

STATE_LABELS = {
    STATE_OFF: "已关闭",
    STATE_LOADING: "加载中…",
    STATE_ON: "语音跟随中",
    STATE_PAUSED: "已暂停",
    STATE_MANUAL: "手动控制",
    STATE_ERROR: "不可用",
}

_SAMPLE_RATE = 16000
_WINDOW_SEC = 5.0            # 每次识别送入的最近音频窗口
_BUFFER_MAX_SEC = 12.0       # 环形音频缓冲上限
_MIN_INTERVAL_SEC = 0.90     # 两次识别开始的最小间隔
_SILENCE_TRIGGER_SEC = 0.40  # 句末静音触发阈值
_SPEECH_TRIGGER_SEC = 0.80   # 持续说话触发阈值
_MIN_VOICED_SEC = 0.25       # 自上次触发以来至少有的语音量
_CONTEXT_RADIUS = 40         # 局部搜索向前覆盖的段落数
_MIN_QUERY_CHARS = 4         # 过短的识别结果不参与定位（避免口头禅误触发）


class SpeechFollowController(QObject):
    state_changed = Signal(str)
    status_changed = Signal(str)
    position_matched = Signal(int, float)
    transcript_changed = Signal(str)
    _load_done = Signal(int, bool, str)
    _result_ready = Signal(int, int, str, str)
    _engine_status = Signal(str)

    def __init__(
        self,
        scroll_controller=None,
        paragraphs: list[str] | None = None,
        top_block_provider=None,
        model_name: str = SPEECH_MODEL_DEFAULT,
        device: str = SPEECH_DEVICE_DEFAULT,
        engine=None,
        capture=None,
        energy_floor: float = 0.0035,
        noise_factor: float = 2.5,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._scroll = scroll_controller
        self._top_block_provider = top_block_provider
        self.matcher = TextMatcher(paragraphs or [])
        self._engine = engine if engine is not None else self._make_engine(model_name, device)
        self._capture = capture if capture is not None else AudioCapture(self)
        self._energy_floor = float(energy_floor)
        self._noise_factor = float(noise_factor)

        self._state = STATE_OFF
        self._status_text = "语音跟随已关闭"
        self._transcript = ""
        self._gen = 0
        self._task_id = 0
        self._busy = False
        self._capture_running = False
        self._self_stopping = False
        self._last_capture_error = ""
        self._threads: list[threading.Thread] = []

        # 音频流状态
        self._chunks: deque = deque()
        self._buf_len = 0
        self._noise_floor = max(0.0015, self._energy_floor * 0.6)
        self._voiced_since_trigger = 0
        self._speech_run = 0
        self._silence_run = 0
        self._last_trigger_time = 0.0

        # 定位状态
        self._anchor: int | None = None
        self._last_commit_block: int | None = None
        self._candidate_block: int | None = None
        self._candidate_count = 0
        self._candidate_score = 0.0
        self.last_match_block: int | None = None
        self.last_match_score: float = 0.0

        self._load_done.connect(self._on_load_done)
        self._result_ready.connect(self._on_recognition_result)
        self._engine_status.connect(self._on_engine_status)

        try:
            self._capture.chunk_ready.connect(self.feed_audio)
            self._capture.error.connect(self._on_capture_error)
            self._capture.stopped.connect(self._on_capture_stopped)
        except Exception:
            pass

    # ---------- 构造辅助 ----------
    @staticmethod
    def _make_engine(model_name: str, device: str):
        return SpeechEngine(model_name=model_name, device=device)

    def _bind_engine_status(self) -> None:
        """把引擎加载/下载进度回调接到 Qt 信号（引擎在后台线程调用，跨线程安全）。"""
        engine = self._engine
        if engine is None or getattr(engine, "_status_hooked", False):
            return
        prev = getattr(engine, "status_callback", None)

        def callback(text: str) -> None:
            if prev is not None and prev is not callback:
                try:
                    prev(text)
                except Exception:
                    pass
            try:
                self._engine_status.emit(str(text))
            except RuntimeError:
                pass

        try:
            engine.status_callback = callback
            engine._status_hooked = True
        except Exception:
            pass

    # ---------- 对外属性 ----------
    @property
    def state(self) -> str:
        return self._state

    @property
    def status_text(self) -> str:
        return self._status_text

    @property
    def transcript(self) -> str:
        return self._transcript

    @property
    def engine(self):
        return self._engine

    @property
    def is_active(self) -> bool:
        return self._state in (STATE_ON, STATE_PAUSED, STATE_MANUAL)

    @property
    def is_following(self) -> bool:
        return self._state == STATE_ON

    def state_label(self) -> str:
        return STATE_LABELS.get(self._state, self._state)

    # ---------- 配置 / 文本 ----------
    def set_paragraphs(self, paragraphs: list[str]) -> None:
        self.matcher.set_paragraphs(paragraphs or [])
        self._candidate_reset()
        self._last_commit_block = None
        self._anchor = self._current_anchor()
        self._reset_stream()
        if self._state != STATE_LOADING:
            self._gen += 1
        self._task_id += 1
        self._busy = False

    def configure(self, model_name: str, device: str, restart: bool = True) -> None:
        """切换识别模型 / 推理设备。正在跟踪时按需重启加载新模型。"""
        was_active = self._state in (STATE_ON, STATE_PAUSED, STATE_MANUAL)
        if self._state != STATE_OFF:
            self.stop()
            self._join_threads(1.5)
        self._engine = self._make_engine(model_name, device)
        if was_active and restart:
            self.start()

    def attach_scroll(self, scroll_controller) -> None:
        self._scroll = scroll_controller

    # ---------- 状态机 ----------
    def start(self) -> None:
        if self._state in (STATE_LOADING, STATE_ON):
            return
        self._bind_engine_status()
        self._gen += 1
        self._task_id += 1
        self._busy = False
        self._last_capture_error = ""
        self._reset_stream()
        self._candidate_reset()
        self._anchor = self._initial_anchor()
        self._last_commit_block = None
        self._last_trigger_time = 0.0
        self._set_state(STATE_LOADING, "正在加载语音模型…")
        gen = self._gen
        self._spawn(self._load_worker, gen, name="speech-load")

    def pause(self) -> None:
        if self._state != STATE_ON:
            return
        self._gen += 1
        self._task_id += 1
        self._busy = False
        self._stop_capture_safely()
        self._reset_stream()
        self._candidate_reset()
        self._set_state(STATE_PAUSED, "语音跟随已暂停")

    def resume(self) -> None:
        if self._state != STATE_PAUSED:
            return
        if not self._engine_loaded():
            self.start()
            return
        self._last_capture_error = ""
        if not self._start_capture():
            self._set_state(STATE_ERROR, self._last_capture_error or "无法启动麦克风")
            self._release_engine_async()
            return
        self._gen += 1
        self._task_id += 1
        self._busy = False
        self._reset_stream()
        self._candidate_reset()
        self._last_trigger_time = time.monotonic() - 10.0
        self._set_state(STATE_ON, "语音跟随中")

    def stop(self) -> None:
        if self._state == STATE_OFF and not self._engine_loaded():
            self._set_state(STATE_OFF, "语音跟随已关闭")
            return
        self._gen += 1
        self._task_id += 1
        self._busy = False
        self._stop_capture_safely()
        self._reset_stream()
        self._candidate_reset()
        self._last_commit_block = None
        self._anchor = None
        self._set_state(STATE_OFF, "语音跟随已关闭")
        self._release_engine_async()

    def toggle(self) -> None:
        if self._state in (STATE_OFF, STATE_ERROR):
            self.start()
        elif self._state == STATE_ON:
            self.pause()
        elif self._state == STATE_PAUSED:
            self.resume()
        elif self._state == STATE_MANUAL:
            self.resync()

    def on_manual_override(self) -> None:
        """用户手动滚动接管：停止自动跟随，保留当前位置；重新同步后恢复。"""
        if self._state != STATE_ON:
            return
        self._gen += 1
        self._task_id += 1
        self._busy = False
        self._stop_capture_safely()
        self._reset_stream()
        self._candidate_reset()
        self._set_state(STATE_MANUAL, "手动控制 · 点击重新同步恢复跟随")

    def resync(self) -> None:
        """以当前视口顶部段落为新锚点，恢复语音跟随（支持跳段后重新同步）。"""
        if self._state in (STATE_OFF, STATE_ERROR):
            self.start()
            return
        if self._state == STATE_LOADING:
            return
        anchor = self._current_anchor()
        self._anchor = anchor
        self._last_commit_block = anchor if self.matcher.count else None
        self._candidate_reset()
        self._gen += 1
        self._task_id += 1
        self._busy = False
        self._reset_stream()
        if self._state == STATE_ON and self._capture_running:
            self._last_trigger_time = time.monotonic() - 10.0
            self._status_text = "语音跟随中 · 已重新同步"
            self.status_changed.emit(self._status_text)
            return
        if not self._engine_loaded():
            self.start()
            return
        self._last_capture_error = ""
        if not self._start_capture():
            self._set_state(STATE_ERROR, self._last_capture_error or "无法启动麦克风")
            self._release_engine_async()
            return
        self._last_trigger_time = time.monotonic() - 10.0
        self._set_state(STATE_ON, "语音跟随中 · 已重新同步")

    def shutdown(self) -> None:
        try:
            self.stop()
            self._join_threads(2.0)
        except Exception:
            pass

    # ---------- 音频输入 ----------
    def feed_audio(self, samples) -> None:
        """接收 16kHz 单声道 float32 音频块（真实麦克风与测试注入共用入口）。"""
        if self._state != STATE_ON or not self._capture_running:
            return
        try:
            arr = np.asarray(samples, dtype=np.float32).reshape(-1)
        except Exception:
            return
        if arr.size == 0:
            return
        self._append_buffer(arr)
        rms = float(np.sqrt(np.mean(arr * arr)))
        threshold = max(self._energy_floor, self._noise_floor * self._noise_factor)
        if rms >= threshold:
            self._voiced_since_trigger += arr.size
            self._speech_run += arr.size
            self._silence_run = 0
        else:
            self._silence_run += arr.size
            self._speech_run = 0
            if self._voiced_since_trigger == 0:
                # 仅在“无待识别语音”时更新噪声底，避免轻声说话被当作环境噪声
                self._noise_floor = min(0.05, max(0.0005, self._noise_floor * 0.97 + rms * 0.03))
        self._maybe_trigger()

    # ---------- 内部：缓冲与触发 ----------
    def _append_buffer(self, arr) -> None:
        max_samples = int(_BUFFER_MAX_SEC * _SAMPLE_RATE)
        if arr.size > max_samples:
            arr = arr[-max_samples:]
        self._chunks.append(arr)
        self._buf_len += arr.size
        while self._buf_len > max_samples and self._chunks:
            overflow = self._buf_len - max_samples
            head = self._chunks[0]
            if head.size <= overflow:
                self._chunks.popleft()
                self._buf_len -= head.size
            else:
                self._chunks[0] = head[overflow:]
                self._buf_len -= overflow

    def _tail(self, n_samples: int):
        parts: list = []
        total = 0
        for chunk in reversed(self._chunks):
            parts.append(chunk)
            total += chunk.size
            if total >= n_samples:
                break
        if not parts:
            return np.zeros(0, dtype=np.float32)
        audio = np.concatenate(parts[::-1]).astype(np.float32, copy=False)
        if audio.size > n_samples:
            audio = audio[-n_samples:]
        return np.ascontiguousarray(audio)

    def _reset_stream(self) -> None:
        self._chunks.clear()
        self._buf_len = 0
        self._voiced_since_trigger = 0
        self._speech_run = 0
        self._silence_run = 0
        self._noise_floor = max(0.0015, self._energy_floor * 0.6)

    def _maybe_trigger(self) -> None:
        if self._busy or self._state != STATE_ON:
            return
        if self._voiced_since_trigger <= 0:
            return
        now = time.monotonic()
        if now - self._last_trigger_time < _MIN_INTERVAL_SEC:
            return
        voiced_sec = self._voiced_since_trigger / _SAMPLE_RATE
        silence_sec = self._silence_run / _SAMPLE_RATE
        speech_sec = self._speech_run / _SAMPLE_RATE
        trigger = False
        if voiced_sec >= _MIN_VOICED_SEC and silence_sec >= _SILENCE_TRIGGER_SEC:
            trigger = True  # 句末停顿
        elif speech_sec >= _SPEECH_TRIGGER_SEC:
            trigger = True  # 持续说话
        if not trigger:
            return
        if self._buf_len < int(0.3 * _SAMPLE_RATE):
            return
        self._voiced_since_trigger = 0
        self._silence_run = 0
        self._speech_run = 0
        self._start_recognition()

    def _start_recognition(self) -> None:
        window = self._tail(int(_WINDOW_SEC * _SAMPLE_RATE))
        if window.size < 1600:
            return
        self._busy = True
        self._last_trigger_time = time.monotonic()
        self._task_id += 1
        task_id = self._task_id
        gen = self._gen
        self._spawn(self._recognition_worker, task_id, gen, window, name="speech-asr")

    def _recognition_worker(self, task_id: int, gen: int, audio) -> None:
        text = ""
        err = ""
        try:
            engine = self._engine
            if engine is None:
                raise RuntimeError("语音引擎未初始化")
            text = engine.transcribe(audio)
        except Exception as exc:
            err = str(exc) or exc.__class__.__name__
        try:
            self._result_ready.emit(task_id, gen, text or "", err)
        except RuntimeError:
            pass

    def _on_recognition_result(self, task_id: int, gen: int, text: str, err: str) -> None:
        if task_id != self._task_id:
            return
        self._busy = False
        if gen != self._gen or self._state != STATE_ON:
            return
        if err:
            self._status_text = f"语音跟随中 · 识别异常：{err}"
            self.status_changed.emit(self._status_text)
            return
        text = (text or "").strip()
        if not text:
            return
        self._transcript = text
        self.transcript_changed.emit(text)
        if len(normalize_text(text)) < _MIN_QUERY_CHARS:
            return
        result = self.matcher.locate(
            text,
            anchor=self._anchor,
            radius=_CONTEXT_RADIUS,
            allow_global=True,
            min_score=SPEECH_MIN_SCORE,
        )
        if result is None or result.score < SPEECH_MIN_SCORE:
            self._candidate_block = None
            self._candidate_count = 0
            self._candidate_score = 0.0
            return
        self._consider_match(result.block, float(result.score))

    def _consider_match(self, block: int, score: float) -> None:
        """连续确认与回退保护：达到置信度后再提交滚动位置。"""
        last = self._last_commit_block
        if last is not None and block == last:
            self._anchor = block
            self._candidate_block = None
            self._candidate_count = 0
            self._candidate_score = 0.0
            return
        backward = last is not None and block < last
        immediate_threshold = SPEECH_BACKTRACK_SCORE if backward else SPEECH_HIGH_SCORE
        immediate = score >= immediate_threshold

        if self._candidate_block is not None and abs(block - self._candidate_block) <= 1:
            self._candidate_count += 1
            self._candidate_block = block
            self._candidate_score = max(self._candidate_score, score)
        else:
            self._candidate_block = block
            self._candidate_count = 1
            self._candidate_score = score

        if backward:
            accept = immediate or (self._candidate_count >= 3 and self._candidate_score >= 70.0)
        else:
            accept = immediate or (
                self._candidate_count >= SPEECH_CONFIRM_COUNT and self._candidate_score >= SPEECH_MIN_SCORE
            )
        if accept:
            self._commit(block, score)

    def _commit(self, block: int, score: float) -> None:
        self._last_commit_block = block
        self._anchor = block
        self._candidate_block = None
        self._candidate_count = 0
        self._candidate_score = 0.0
        self.last_match_block = block
        self.last_match_score = float(score)
        self.position_matched.emit(int(block), float(score))
        if self._scroll is not None:
            try:
                self._scroll.scroll_to_block(block, ratio=SPEECH_FOLLOW_RATIO)
            except Exception:
                pass
        self._status_text = f"语音跟随中 · 第 {block + 1} 段（{score:.0f}）"
        self.status_changed.emit(self._status_text)

    def _candidate_reset(self) -> None:
        self._candidate_block = None
        self._candidate_count = 0
        self._candidate_score = 0.0

    # ---------- 内部：加载 / 采集 / 卸载 ----------
    def _load_worker(self, gen: int) -> None:
        ok = True
        msg = ""
        try:
            self._engine.load()
        except Exception as exc:
            ok = False
            msg = str(exc) or exc.__class__.__name__
        try:
            self._load_done.emit(gen, ok, msg)
        except RuntimeError:
            pass

    def _on_load_done(self, gen: int, ok: bool, msg: str) -> None:
        if gen != self._gen or self._state != STATE_LOADING:
            if self._state in (STATE_OFF, STATE_ERROR):
                self._release_engine_async()
            return
        if not ok:
            self._set_state(STATE_ERROR, msg or "语音模型加载失败")
            self._release_engine_async()
            return
        self._last_capture_error = ""
        if not self._start_capture():
            self._set_state(STATE_ERROR, self._last_capture_error or "无法启动麦克风")
            self._release_engine_async()
            return
        self._last_trigger_time = time.monotonic() - 10.0
        self._set_state(STATE_ON, "语音跟随中")

    def _on_engine_status(self, text: str) -> None:
        if self._state == STATE_LOADING and text:
            self._status_text = text
            self.status_changed.emit(text)

    def _start_capture(self) -> bool:
        if self._capture_running:
            return True
        self._self_stopping = True
        try:
            ok = bool(self._capture.start())
        except Exception as exc:
            self._last_capture_error = str(exc)
            ok = False
        finally:
            self._self_stopping = False
        self._capture_running = ok
        return ok

    def _stop_capture_safely(self) -> None:
        self._self_stopping = True
        try:
            if self._capture_running:
                self._capture.stop()
        except Exception:
            pass
        finally:
            self._self_stopping = False
            self._capture_running = False

    def _on_capture_error(self, msg: str) -> None:
        self._last_capture_error = str(msg)
        if self._state == STATE_ON:
            self._gen += 1
            self._task_id += 1
            self._busy = False
            self._stop_capture_safely()
            self._reset_stream()
            self._candidate_reset()
            self._set_state(STATE_ERROR, f"麦克风异常：{msg}")
            self._release_engine_async()

    def _on_capture_stopped(self) -> None:
        if self._self_stopping:
            return
        self._capture_running = False
        if self._state == STATE_ON:
            self._gen += 1
            self._task_id += 1
            self._busy = False
            self._set_state(STATE_ERROR, "麦克风已停止，请重试")
            self._release_engine_async()

    def _engine_loaded(self) -> bool:
        try:
            return bool(self._engine.is_loaded)
        except Exception:
            return False

    def _release_engine_async(self) -> None:
        engine = self._engine
        if engine is None:
            return

        def work() -> None:
            # 只有当状态仍为关闭/错误时才卸载；若用户已重新开始跟随，则保留模型
            if self._state not in (STATE_OFF, STATE_ERROR):
                return
            try:
                engine.unload()
            except Exception:
                pass

        self._spawn(work, name="speech-unload")

    # ---------- 内部：锚点与状态 ----------
    def _current_anchor(self) -> int:
        if self._top_block_provider is not None:
            try:
                value = int(self._top_block_provider())
                if self.matcher.count:
                    value = max(0, min(self.matcher.count - 1, value))
                else:
                    value = max(0, value)
                return value
            except Exception:
                pass
        return 0

    def _initial_anchor(self) -> int:
        if self.matcher.count == 0:
            return 0
        return self._current_anchor()

    def _set_state(self, state: str, text: str) -> None:
        changed = state != self._state
        self._state = state
        self._status_text = text
        if changed:
            self.state_changed.emit(state)
        self.status_changed.emit(text)

    def _spawn(self, fn, *args, name: str = "speech-worker") -> None:
        try:
            self._threads = [t for t in self._threads if t.is_alive()]
        except Exception:
            pass
        thread = threading.Thread(target=fn, args=args, daemon=True, name=name)
        self._threads.append(thread)
        thread.start()

    def _join_threads(self, timeout: float = 2.0) -> None:
        deadline = time.monotonic() + timeout
        for t in list(self._threads):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                if t is not threading.current_thread():
                    t.join(remaining)
            except Exception:
                pass
        self._threads = [t for t in self._threads if t.is_alive()]
