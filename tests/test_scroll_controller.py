# -*- coding: utf-8 -*-
"""ScrollController 行为测试（真实 Qt 事件循环，显示窗口）。"""
import unittest

from PySide6.QtWidgets import QTextEdit

from core.scroll_controller import ScrollController
from tests.qt_env import ensure_app, pump


class TestScrollController(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ensure_app()

    def setUp(self):
        self.view = QTextEdit()
        self.view.setReadOnly(True)
        self.view.setVerticalScrollBarPolicy(self.view.verticalScrollBarPolicy())
        text = "\n".join(f"第 {i} 行：这是一段用于滚动测试的文本内容，长度适中以便产生足够的滚动范围。" for i in range(300))
        self.view.setPlainText(text)
        self.view.resize(420, 320)
        self.view.show()
        pump(150)
        self.ctrl = ScrollController(self.view)
        self.ctrl.set_line_height(32.0)
        self.bar = self.view.verticalScrollBar()
        self.assertGreater(self.bar.maximum(), 1000)

    def tearDown(self):
        self.ctrl.shutdown()
        self.view.close()
        pump(20)

    def test_mode_switch(self):
        self.assertEqual(self.ctrl.mode, "manual")
        self.ctrl.set_mode("auto")
        self.assertEqual(self.ctrl.mode, "auto")
        self.assertFalse(self.ctrl.is_running)
        self.ctrl.set_mode("manual")
        self.assertEqual(self.ctrl.mode, "manual")

    def test_manual_scroll_by_pixels_animates(self):
        self.ctrl.scroll_by_pixels(160)
        self.assertTrue(self.ctrl.is_animating)
        pump(600)
        self.assertAlmostEqual(self.bar.value(), 160, delta=1)
        self.assertFalse(self.ctrl.is_animating)
        self.assertFalse(self.ctrl._timer.isActive())

    def test_scroll_lines_page_top_end(self):
        self.ctrl.scroll_by_pixels(300)
        pump(600)
        base = self.bar.value()
        self.ctrl.scroll_lines(2)
        pump(600)
        self.assertAlmostEqual(self.bar.value(), base + 64, delta=2)

        self.ctrl.scroll_page(1)
        pump(700)
        self.assertGreater(self.bar.value(), base + 150)

        self.ctrl.scroll_top()
        pump(700)
        self.assertEqual(self.bar.value(), 0)

        self.ctrl.scroll_end()
        pump(800)
        self.assertEqual(self.bar.value(), self.bar.maximum())

    def test_scroll_clamps_at_bounds(self):
        self.ctrl.scroll_by_pixels(-500)
        pump(300)
        self.assertEqual(self.bar.value(), 0)
        self.ctrl.scroll_by_pixels(self.bar.maximum() + 5000)
        pump(900)
        self.assertEqual(self.bar.value(), self.bar.maximum())

    def test_speed_lower_bound_is_one(self):
        self.ctrl.set_speed(1)
        self.assertAlmostEqual(self.ctrl.speed, 1.0)
        self.ctrl.set_speed(0)
        self.assertAlmostEqual(self.ctrl.speed, 1.0)
        self.ctrl.set_speed(200)
        self.assertAlmostEqual(self.ctrl.speed, 200.0)

    def test_auto_scroll_moves_pause_resume(self):
        self.ctrl.set_speed(200)
        self.ctrl.set_mode("auto")
        self.ctrl.start_auto()
        self.assertTrue(self.ctrl.is_running)
        pump(500)
        v1 = self.bar.value()
        self.assertGreater(v1, 40)
        self.assertLess(v1, 160)
        self.ctrl.pause_auto()
        self.assertFalse(self.ctrl.is_running)
        pump(120)
        v2 = self.bar.value()
        pump(200)
        self.assertEqual(self.bar.value(), v2)
        self.assertFalse(self.ctrl._timer.isActive())
        # 恢复
        self.ctrl.start_auto()
        pump(300)
        self.assertGreater(self.bar.value(), v2 + 20)

    def test_f8_toggle_and_space_switches_uniform_scroll(self):
        # 空格在手动模式下也会切入自动并开始匀速滚动，再次按下暂停
        self.ctrl.space_pressed()
        self.assertTrue(self.ctrl.is_running)
        self.assertEqual(self.ctrl.mode, "auto")
        self.ctrl.space_pressed()
        self.assertFalse(self.ctrl.is_running)
        self.assertEqual(self.ctrl.mode, "auto")
        self.ctrl.set_mode("manual")
        self.ctrl.toggle_auto()  # F8：手动模式下直接切到自动并开始
        self.assertEqual(self.ctrl.mode, "auto")
        self.assertTrue(self.ctrl.is_running)
        self.ctrl.toggle_auto()
        self.assertFalse(self.ctrl.is_running)
        self.ctrl.set_mode("manual")
        self.assertFalse(self.ctrl.is_running)

    def test_auto_scroll_is_uniform_and_speed_adjustable(self):
        from PySide6.QtCore import QElapsedTimer
        self.ctrl.set_speed(120)
        self.ctrl.set_mode("auto")
        self.ctrl.start_auto()
        points = []
        clock = QElapsedTimer()
        clock.start()
        pump(100)
        t0 = clock.elapsed()
        v0 = self.bar.value()
        sleep = 0.4
        pump(int(sleep * 1000))
        t1 = clock.elapsed()
        v1 = self.bar.value()
        rate = (v1 - v0) / max(1, (t1 - t0)) * 1000.0
        self.assertAlmostEqual(rate, 120.0, delta=12.0)
        # 调整速度后位移速率随之变化（匀速可调）
        self.ctrl.set_speed(240)
        pump(100)
        t2 = clock.elapsed()
        v2 = self.bar.value()
        pump(400)
        t3 = clock.elapsed()
        v3 = self.bar.value()
        rate2 = (v3 - v2) / max(1, (t3 - t2)) * 1000.0
        self.assertAlmostEqual(rate2, 240.0, delta=20.0)
        self.ctrl.pause_auto()

    def test_manual_scroll_pauses_auto(self):
        self.ctrl.set_speed(150)
        self.ctrl.set_mode("auto")
        self.ctrl.start_auto()
        pump(250)
        self.assertTrue(self.ctrl.is_running)
        self.ctrl.scroll_by_pixels(-50)
        self.assertFalse(self.ctrl.is_running)
        pump(400)

    def test_reaches_end_stops_running(self):
        self.bar.setValue(self.bar.maximum() - 30)
        self.ctrl.set_speed(400)
        self.ctrl.set_mode("auto")
        self.ctrl.start_auto()
        self.assertTrue(self.ctrl.is_running)
        pump(450)
        self.assertFalse(self.ctrl.is_running)
        self.assertEqual(self.bar.value(), self.bar.maximum())
        self.assertFalse(self.ctrl._timer.isActive())

    def test_scroll_to_block_reserved_api(self):
        self.assertFalse(self.ctrl.scroll_to_block(999999))
        self.ctrl.set_mode("auto")
        self.ctrl.start_auto()
        pump(150)
        ok = self.ctrl.scroll_to_block(150, 0.3, None)
        self.assertTrue(ok)
        self.assertFalse(self.ctrl.is_running)
        pump(800)
        doc = self.view.document()
        block = doc.findBlockByNumber(150)
        rect = doc.documentLayout().blockBoundingRect(block)
        expected = rect.top() + doc.documentMargin() - self.view.viewport().height() * 0.3
        expected = max(0.0, min(float(self.bar.maximum()), expected))
        self.assertAlmostEqual(self.bar.value(), expected, delta=3)

    def test_scroll_to_block_speed_limited(self):
        # 默认 2200 px/s 限速：长距离定位不瞬跳，前 300ms 位移不超过限速，随后到达目标
        doc = self.view.document()
        block = doc.findBlockByNumber(80)
        rect = doc.documentLayout().blockBoundingRect(block)
        expected = rect.top() + doc.documentMargin() - self.view.viewport().height() * 0.32
        expected = max(0.0, min(float(self.bar.maximum()), expected))
        self.assertGreater(expected, 1500)
        self.assertTrue(self.ctrl.scroll_to_block(80, 0.32))
        pump(300)
        v = self.bar.value()
        self.assertGreater(v, 100)
        self.assertLessEqual(v, 2200 * 0.42 + 80)
        self.assertTrue(self.ctrl.is_animating)
        pump(2000)
        self.assertFalse(self.ctrl.is_animating)
        self.assertAlmostEqual(self.bar.value(), expected, delta=3)


if __name__ == "__main__":
    unittest.main()
