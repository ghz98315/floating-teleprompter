# -*- coding: utf-8 -*-
"""语音跟随控制器单元测试（假引擎/假采集/假滚动，合成音频驱动）。"""
import time
import unittest

import numpy as np
from PySide6.QtCore import QObject, Signal

from speech.speech_controller import (
    STATE_ERROR,
    STATE_LOADING,
    STATE_MANUAL,
    STATE_OFF,
    STATE_ON,
    STATE_PAUSED,
    SpeechFollowController,
)
from tests.qt_env import ensure_app

PARAS = [
    "大家好欢迎来到今天的课程",
    "首先介绍项目背景和整体目标",
    "接下来讲解核心功能与界面设计",
    "用户可以通过快捷键控制自动滚动",
    "配置会保存到本地文件中",
    "语音跟随需要开启麦克风权限",
    "识别结果会与逐字稿进行匹配",
    "阅读位置保持在视口中部偏上",
    "录制辅助支持鼠标穿透和隐藏",
    "最后进行总结和答疑环节",
]


def wait_until(pred, timeout=3.0):
    app = ensure_app()
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        app.processEvents()
        if pred():
            return True
        time.sleep(0.004)
    app.processEvents()
    return bool(pred())


class FakeEngine:
    def __init__(self):
        self.status_callback = None
        self.loaded = False
        self.load_calls = 0
        self.unload_calls = 0
        self.transcribe_calls = 0
        self.text = ""
        self.load_error = ""
        self.loaded_immediately = True

    @property
    def is_loaded(self):
        return self.loaded

    def load(self):
        self.load_calls += 1
        if self.load_error:
            raise RuntimeError(self.load_error)
        if callable(self.status_callback):
            self.status_callback("正在加载语音模型…")
        self.loaded = True

    def unload(self):
        self.unload_calls += 1
        self.loaded = False

    def transcribe(self, audio):
        self.transcribe_calls += 1
        if isinstance(self.text, Exception):
            raise self.text
        return self.text


class FakeCapture(QObject):
    chunk_ready = Signal(object)
    error = Signal(str)
    stopped = Signal()

    def __init__(self):
        super().__init__()
        self.active = False
        self.starts = 0
        self.fail = False

    def start(self):
        if self.fail:
            self.error.emit("未检测到麦克风设备")
            return False
        self.starts += 1
        self.active = True
        return True

    def stop(self):
        was = self.active
        self.active = False
        if was:
            self.stopped.emit()


class FakeScroll:
    def __init__(self):
        self.calls = []

    def scroll_to_block(self, block, ratio=0.32, max_speed=2200.0):
        self.calls.append((int(block), ratio))
        return True


def voiced(seconds=0.3, amp=0.2, rate=16000):
    n = int(seconds * rate)
    t = np.arange(n, dtype=np.float32) / rate
    return (amp * np.sin(2 * np.pi * 220.0 * t)).astype(np.float32)


def silence(seconds=0.5, rate=16000):
    return np.zeros(int(seconds * rate), dtype=np.float32)


class TestSpeechFollowController(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ensure_app()

    def setUp(self):
        self.engine = FakeEngine()
        self.capture = FakeCapture()
        self.scroll = FakeScroll()
        self.top_block = 0
        self.ctrl = SpeechFollowController(
            scroll_controller=self.scroll,
            paragraphs=PARAS,
            top_block_provider=lambda: self.top_block,
            engine=self.engine,
            capture=self.capture,
        )
        self.events = []
        self.ctrl.state_changed.connect(lambda s: self.events.append(("state", s)))
        self.ctrl.status_changed.connect(lambda s: self.events.append(("status", s)))
        self.ctrl.position_matched.connect(lambda b, sc: self.events.append(("match", b, sc)))

    def tearDown(self):
        self.ctrl.shutdown()
        self.app.processEvents()

    def _start_on(self):
        self.ctrl.start()
        self.assertEqual(self.ctrl.state, STATE_LOADING)
        self.assertTrue(wait_until(lambda: self.ctrl.state == STATE_ON))
        self.assertTrue(self.capture.active)

    def _trigger_with_text(self, text, wait=True):
        """喂入 0.3s 语音 + 0.45s 静音，触发一次识别。"""
        old = self.engine.transcribe_calls
        self.engine.text = text
        self.ctrl.feed_audio(voiced(0.3))
        self.ctrl.feed_audio(silence(0.45))
        if wait:
            self.assertTrue(wait_until(lambda: self.engine.transcribe_calls > old))

    def _idle_interval(self):
        # 跳过最小触发间隔限制
        self.ctrl._last_trigger_time = time.monotonic() - 10.0

    # ---------- 状态机 ----------
    def test_initial_state(self):
        self.assertEqual(self.ctrl.state, STATE_OFF)
        self.assertEqual(self.ctrl.state_label(), "已关闭")
        self.assertFalse(self.ctrl.is_active)
        self.assertFalse(self.ctrl.is_following)
        self.assertIsNone(self.ctrl.last_match_block)

    def test_start_pause_resume_stop(self):
        self._start_on()
        self.assertEqual(self.engine.load_calls, 1)
        self.assertEqual(self.capture.starts, 1)
        self.assertEqual(self.ctrl.state_label(), "语音跟随中")
        self.assertEqual(self.ctrl.status_text, "语音跟随中")
        statuses = [e[1] for e in self.events if e[0] == "status"]
        self.assertGreaterEqual(len(statuses), 2)
        self.assertIn(("state", STATE_LOADING), self.events)
        self.assertEqual(statuses[-1], "语音跟随中")

        self.ctrl.pause()
        self.assertEqual(self.ctrl.state, STATE_PAUSED)
        self.assertFalse(self.capture.active)
        self.assertTrue(self.engine.loaded)
        self.assertEqual(self.engine.unload_calls, 0)
        self.assertTrue(self.ctrl.is_active)
        self.assertFalse(self.ctrl.is_following)

        self.ctrl.resume()
        self.assertEqual(self.ctrl.state, STATE_ON)
        self.assertTrue(self.capture.active)
        self.assertEqual(self.capture.starts, 2)
        self.assertEqual(self.engine.load_calls, 1)

        self.ctrl.stop()
        self.assertEqual(self.ctrl.state, STATE_OFF)
        self.assertFalse(self.capture.active)
        self.assertTrue(wait_until(lambda: self.engine.unload_calls == 1))
        self.assertFalse(self.engine.loaded)

    def test_start_when_loading_or_on_is_noop(self):
        self.ctrl.start()
        self.ctrl.start()
        self.assertTrue(wait_until(lambda: self.ctrl.state == STATE_ON))
        self.ctrl.start()
        self.assertEqual(self.ctrl.state, STATE_ON)
        self.assertEqual(self.engine.load_calls, 1)

    def test_toggle_cycles(self):
        self.ctrl.toggle()  # off -> on
        self.assertTrue(wait_until(lambda: self.ctrl.state == STATE_ON))
        self.ctrl.toggle()  # on -> paused
        self.assertEqual(self.ctrl.state, STATE_PAUSED)
        self.ctrl.toggle()  # paused -> on
        self.assertEqual(self.ctrl.state, STATE_ON)
        self.ctrl.on_manual_override()  # on -> manual
        self.assertEqual(self.ctrl.state, STATE_MANUAL)
        self.ctrl.toggle()  # manual -> resync -> on
        self.assertEqual(self.ctrl.state, STATE_ON)
        self.ctrl.toggle()  # on -> paused
        self.ctrl.stop()
        self.assertEqual(self.ctrl.state, STATE_OFF)

    def test_load_failure_sets_error(self):
        self.engine.load_error = "模型文件损坏"
        self.ctrl.start()
        self.assertTrue(wait_until(lambda: self.ctrl.state == STATE_ERROR))
        self.assertEqual(self.ctrl.state_label(), "不可用")
        self.assertIn("模型文件损坏", self.ctrl.status_text)
        self.assertTrue(wait_until(lambda: self.engine.unload_calls >= 1))
        # 错误状态再次 toggle 会重试加载
        self.engine.load_error = ""
        self.ctrl.toggle()
        self.assertEqual(self.ctrl.state, STATE_LOADING)
        self.assertTrue(wait_until(lambda: self.ctrl.state == STATE_ON))

    def test_capture_failure_on_start_sets_error(self):
        self.capture.fail = True
        self.ctrl.start()
        self.assertTrue(wait_until(lambda: self.ctrl.state == STATE_ERROR))
        self.assertIn("麦克风", self.ctrl.status_text)
        self.assertTrue(wait_until(lambda: self.engine.unload_calls >= 1))

    def test_capture_error_while_on_sets_error(self):
        self._start_on()
        self.capture.error.emit("设备被拔出")
        self.assertEqual(self.ctrl.state, STATE_ERROR)
        self.assertIn("设备被拔出", self.ctrl.status_text)
        self.assertFalse(self.capture.active)
        self.assertTrue(wait_until(lambda: self.engine.unload_calls >= 1))

    def test_manual_override_and_resync(self):
        self._start_on()
        self.top_block = 4
        self.ctrl.on_manual_override()
        self.assertEqual(self.ctrl.state, STATE_MANUAL)
        self.assertFalse(self.capture.active)
        self.assertTrue(self.ctrl.is_active)
        self.assertEqual(self.ctrl._anchor, 0)  # 保留旧锚点直到 resync
        self.ctrl.resync()
        self.assertEqual(self.ctrl.state, STATE_ON)
        self.assertEqual(self.ctrl._anchor, 4)
        self.assertEqual(self.ctrl._last_commit_block, 4)
        self.assertEqual(self.capture.starts, 2)

    def test_set_paragraphs_updates_matcher(self):
        self.ctrl.set_paragraphs(["新的第一段内容", "新的第二段内容"])
        self.assertEqual(self.ctrl.matcher.count, 2)
        self.assertEqual(self.ctrl._anchor, 0)
        self.top_block = 1
        self.ctrl.set_paragraphs(["新的第一段内容", "新的第二段内容"])
        self.assertEqual(self.ctrl._anchor, 1)

    def test_configure_restarts_when_active(self):
        self._start_on()
        created = []
        orig_make = self.ctrl._make_engine

        def fake_make(model_name, device):
            eng = FakeEngine()
            created.append((model_name, device, eng))
            return eng

        self.ctrl._make_engine = fake_make
        try:
            self.ctrl.configure("tiny", "cpu")
            self.assertEqual(len(created), 1)
            self.assertEqual(created[0][:2], ("tiny", "cpu"))
            self.assertTrue(wait_until(lambda: self.ctrl.state == STATE_ON))
            self.assertIs(self.ctrl.engine, created[0][2])
            self.assertTrue(created[0][2].loaded)
        finally:
            self.ctrl._make_engine = orig_make

    # ---------- 音频触发 ----------
    def test_silence_and_non_on_do_not_trigger(self):
        self.ctrl.feed_audio(voiced(0.5))  # 未开启时忽略
        self.ctrl.feed_audio(silence(1.0))
        self.assertEqual(self.engine.transcribe_calls, 0)
        self._start_on()
        self.ctrl.feed_audio(silence(1.5))
        self.assertEqual(self.engine.transcribe_calls, 0)
        # 太短的语音（不足 0.25s）不触发
        self.ctrl.feed_audio(voiced(0.1))
        self.ctrl.feed_audio(silence(0.6))
        self.assertEqual(self.engine.transcribe_calls, 0)

    def test_chunked_feed_and_continuous_speech_trigger(self):
        self._start_on()
        self.engine.text = "首先介绍项目背景和整体目标"
        # 连续说话（每 50ms 一块，共 0.9s）触发
        for _ in range(18):
            self.ctrl.feed_audio(voiced(0.05))
        self.assertTrue(wait_until(lambda: self.engine.transcribe_calls == 1))
        self.assertTrue(wait_until(lambda: self.scroll.calls))
        self.assertEqual(self.scroll.calls[-1], (1, 0.32))
        self.assertEqual(self.ctrl.last_match_block, 1)

    def test_min_interval_limits_retrigger(self):
        self._start_on()
        self.engine.text = "大家好欢迎来到今天的课程"
        self._trigger_with_text(self.engine.text)
        self.assertTrue(wait_until(lambda: self.engine.transcribe_calls == 1))
        # 立即再喂一段不触发（0.9s 内）
        self.ctrl.feed_audio(voiced(0.3))
        self.ctrl.feed_audio(silence(0.45))
        time.sleep(0.05)
        self.app.processEvents()
        self.assertEqual(self.engine.transcribe_calls, 1)
        # 超过间隔后可再次触发
        self.ctrl._last_trigger_time = time.monotonic() - 2.0
        self.ctrl.feed_audio(voiced(0.3))
        self.ctrl.feed_audio(silence(0.45))
        self.assertTrue(wait_until(lambda: self.engine.transcribe_calls == 2))

    # ---------- 匹配与确认 ----------
    def test_recognition_commits_scroll_and_signals(self):
        self._start_on()
        self.engine.text = "语音跟随需要开启麦克风权限"
        self.ctrl.feed_audio(voiced(0.3))
        self.ctrl.feed_audio(silence(0.45))
        self.assertTrue(wait_until(lambda: self.scroll.calls))
        self.assertEqual(self.scroll.calls[-1], (5, 0.32))
        self.assertEqual(self.ctrl.transcript, "语音跟随需要开启麦克风权限")
        self.assertEqual(self.ctrl.last_match_block, 5)
        self.assertGreater(self.ctrl.last_match_score, 88.0)
        self.assertTrue(any(e[0] == "match" and e[1] == 5 for e in self.events))

    def test_transcribe_error_reported_not_fatal(self):
        self._start_on()
        self.engine.text = RuntimeError("推理异常")
        self.ctrl.feed_audio(voiced(0.3))
        self.ctrl.feed_audio(silence(0.45))
        self.assertTrue(wait_until(lambda: "识别异常" in self.ctrl.status_text))
        self.assertEqual(self.ctrl.state, STATE_ON)
        self.assertEqual(self.scroll.calls, [])

    def test_short_or_empty_transcript_ignored(self):
        self._start_on()
        for text in ("", "嗯", "嗯嗯", "   "):
            old = self.engine.transcribe_calls
            self.engine.text = text
            self.ctrl.feed_audio(voiced(0.3))
            self.ctrl.feed_audio(silence(0.45))
            self.assertTrue(wait_until(lambda: self.engine.transcribe_calls > old))
            self.assertTrue(wait_until(lambda: not self.ctrl._busy))
            wait_until(lambda: False, timeout=0.12)  # 等结果信号处理完
            self._idle_interval()
        self.assertEqual(self.scroll.calls, [])

    def test_confirm_count_for_medium_confidence(self):
        self.ctrl._last_commit_block = 0
        self.ctrl._anchor = 0
        # 中等置信度：首次只记为候选，不滚动
        self.ctrl._consider_match(3, 75.0)
        self.assertEqual(self.scroll.calls, [])
        self.assertEqual(self.ctrl._candidate_block, 3)
        self.assertEqual(self.ctrl._candidate_count, 1)
        # ±1 段内第二次确认后提交
        self.ctrl._consider_match(4, 78.0)
        self.assertEqual(self.scroll.calls, [(4, 0.32)])
        self.assertEqual(self.ctrl.last_match_block, 4)
        # 同一段再次命中不重复滚动
        self.ctrl._consider_match(4, 95.0)
        self.assertEqual(len(self.scroll.calls), 1)

    def test_high_confidence_immediate_commit(self):
        self.ctrl._last_commit_block = 0
        self.ctrl._consider_match(2, 90.0)
        self.assertEqual(self.scroll.calls, [(2, 0.32)])

    def test_candidate_reset_on_far_block(self):
        self.ctrl._last_commit_block = 0
        self.ctrl._consider_match(3, 70.0)
        self.assertEqual(self.ctrl._candidate_count, 1)
        self.ctrl._consider_match(7, 70.0)
        self.assertEqual(self.ctrl._candidate_block, 7)
        self.assertEqual(self.ctrl._candidate_count, 1)
        self.assertEqual(self.scroll.calls, [])

    def test_backward_needs_three_or_high_score(self):
        self.ctrl._last_commit_block = 8
        self.ctrl._anchor = 8
        self.ctrl._consider_match(2, 72.0)
        self.assertEqual(self.scroll.calls, [])
        self.ctrl._last_trigger_time = 0
        # 相同段落（允许 ±1）连续第 2 次仍不提交
        self.ctrl._consider_match(2, 75.0)
        self.assertEqual(self.scroll.calls, [])
        # 第 3 次且均分 ≥70 才提交
        self.ctrl._consider_match(2, 76.0)
        self.assertEqual(self.scroll.calls, [(2, 0.32)])
        # 回退且单次置信度 ≥84 立即提交
        self.ctrl._consider_match(1, 86.0)
        self.assertEqual(self.scroll.calls[-1], (1, 0.32))
        # 回退低分（如 65）即使重复多次也不提交
        before = len(self.scroll.calls)
        for _ in range(4):
            self.ctrl._consider_match(0, 65.0)
        self.assertEqual(len(self.scroll.calls), before)

    def test_direct_invalid_result_ignored(self):
        self._start_on()
        self.ctrl._last_commit_block = 1
        self.ctrl._on_recognition_result(self.ctrl._task_id, self.ctrl._gen, "完全无关内容xyz", "")
        self.assertEqual(self.scroll.calls, [])

    def test_ring_buffer_limits_length(self):
        self._start_on()
        self.ctrl._busy = True  # 阻止触发
        self.ctrl.feed_audio(voiced(0.2))
        for _ in range(150):  # 15 秒，超过 12 秒缓冲上限
            self.ctrl.feed_audio(silence(0.1))
        self.assertEqual(self.ctrl._buf_len, int(12.0 * 16000))
        tail = self.ctrl._tail(16000)
        self.assertEqual(tail.size, 16000)
        self.assertEqual(tail.dtype, np.float32)

    def test_shutdown_stops_everything(self):
        self._start_on()
        self.ctrl.shutdown()
        self.assertEqual(self.ctrl.state, STATE_OFF)
        self.assertFalse(self.capture.active)
        self.assertTrue(wait_until(lambda: self.engine.unload_calls >= 1))


if __name__ == "__main__":
    unittest.main()
