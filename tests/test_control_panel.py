# -*- coding: utf-8 -*-
"""控制面板 StepperRow 单元测试（速度低速细调与上下限）。"""
import unittest

from app.settings import (
    SPEED_FINE_MAX,
    SPEED_FINE_STEP,
    SPEED_MAX,
    SPEED_MIN,
    SPEED_STEP,
)
from tests.qt_env import ensure_app
from ui.control_panel import ControlPanel, StepperRow
from app.settings import Settings


class TestSpeedStepperRow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ensure_app()

    def setUp(self):
        self.row = StepperRow("速度", SPEED_MIN, SPEED_MAX, SPEED_STEP, 0, None,
                              fine_step=SPEED_FINE_STEP, fine_max=SPEED_FINE_MAX)

    def test_high_speed_uses_step_5(self):
        self.row.set_value(40)
        for expected in (45, 50, 55):
            self.row.plus_btn.click()
            self.assertEqual(self.row.value(), expected)
        self.row.minus_btn.click()
        self.assertEqual(self.row.value(), 50)

    def test_fine_range_reaches_minimum_1(self):
        self.row.set_value(10)
        self.assertEqual(self.row.value(), 10)
        for expected in range(9, 0, -1):
            self.row.minus_btn.click()
            self.assertEqual(self.row.value(), expected)
        self.assertEqual(self.row.value(), 1)
        self.assertFalse(self.row.minus_btn.isEnabled())
        self.row.plus_btn.click()
        self.assertEqual(self.row.value(), 2)
        self.row.set_value(1)
        self.row.minus_btn.click()
        self.assertEqual(self.row.value(), 1)

    def test_boundaries_and_snap(self):
        self.row.set_value(10)
        self.row.plus_btn.click()
        self.assertEqual(self.row.value(), 15)
        self.row.minus_btn.click()
        self.assertEqual(self.row.value(), 10)
        self.row.set_value(0)
        self.assertEqual(self.row.value(), 1)
        self.row.set_value(300)
        self.assertEqual(self.row.value(), SPEED_MAX)
        self.assertFalse(self.row.plus_btn.isEnabled())
        self.row.set_value(11)
        self.assertEqual(self.row.value(), 10)
        self.row.set_value(13)
        self.assertEqual(self.row.value(), 15)

    def test_fixed_step_rows_unchanged(self):
        row = StepperRow("字号", 16, 48, 1, 0, None)
        row.set_value(24)
        row.plus_btn.click()
        self.assertEqual(row.value(), 25)


class TestControlPanelSpeechAndAux(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ensure_app()

    def setUp(self):
        self.panel = ControlPanel()
        self.seen = []
        self.panel.speech_toggle_requested.connect(lambda: self.seen.append("speech_toggle"))
        self.panel.speech_resync_requested.connect(lambda: self.seen.append("speech_resync"))
        self.panel.click_through_toggled.connect(lambda v: self.seen.append(("click_through", v)))
        self.panel.exclude_capture_toggled.connect(lambda v: self.seen.append(("exclude", v)))

    def tearDown(self):
        self.panel.deleteLater()

    def test_speech_state_texts_and_enabled(self):
        cases = [
            ("off", "语音跟随已关闭", "开启语音", True, False),
            ("loading", "语音模型加载中…", "加载中…", False, False),
            ("on", "语音跟随中", "暂停跟随", True, True),
            ("paused", "语音跟随已暂停", "继续跟随", True, True),
            ("manual", "手动控制中", "重新同步", True, True),
            ("error", "语音跟随不可用", "重试", True, False),
        ]
        for state, label, btn, btn_enabled, resync_enabled in cases:
            self.panel.set_speech_state(state, f"详情-{state}")
            self.assertEqual(self.panel.speech_state_label.text(), label, msg=state)
            self.assertEqual(self.panel.speech_state_label.property("speechState"), state)
            self.assertEqual(self.panel.speech_btn.text(), btn)
            self.assertEqual(self.panel.speech_btn.isEnabled(), btn_enabled, msg=state)
            self.assertEqual(self.panel.resync_btn.isEnabled(), resync_enabled, msg=state)
            self.assertEqual(self.panel.speech_state_label.toolTip(), f"详情-{state}")
        self.panel.set_speech_state("on", "")
        self.assertIn("暂停", self.panel.speech_btn.toolTip())
        self.panel.set_speech_state("unknown", "")
        self.assertEqual(self.panel.speech_state_label.text(), "unknown")

    def test_speech_buttons_emit(self):
        self.panel.set_speech_state("on")
        self.panel.speech_btn.click()
        self.assertEqual(self.seen, ["speech_toggle"])
        self.panel.resync_btn.click()
        self.assertEqual(self.seen, ["speech_toggle", "speech_resync"])
        self.panel.set_speech_state("off")
        self.panel.resync_btn.click()  # 禁用时不发信号
        self.assertEqual(self.seen, ["speech_toggle", "speech_resync"])

    def test_click_through_and_exclude_capture(self):
        self.assertFalse(self.panel.click_through_btn.isChecked())
        self.assertFalse(self.panel.exclude_btn.isChecked())
        self.panel.click_through_btn.click()
        self.assertTrue(self.panel.click_through_btn.isChecked())
        self.assertEqual(self.seen[-1], ("click_through", True))
        self.panel.set_click_through(False)  # 程序同步不触发信号
        self.assertFalse(self.panel.click_through_btn.isChecked())
        self.assertEqual(len(self.seen), 1)

        self.panel.exclude_btn.click()
        self.assertEqual(self.seen[-1], ("exclude", True))
        self.panel.set_exclude_capture(False)
        self.assertFalse(self.panel.exclude_btn.isChecked())
        self.assertEqual(len(self.seen), 2)

        self.panel.set_capture_exclusion_supported(False, "仅支持 Windows 10 2004 及以上")
        self.assertFalse(self.panel.exclude_btn.isEnabled())
        self.assertIn("2004", self.panel.exclude_btn.toolTip())
        self.panel.set_capture_exclusion_supported(True)
        self.assertTrue(self.panel.exclude_btn.isEnabled())

    def test_load_from_syncs_exclude_without_signal(self):
        s = Settings.defaults()
        s.exclude_from_capture = True
        self.panel.load_from(s)
        self.assertTrue(self.panel.exclude_btn.isChecked())
        self.assertEqual([x for x in self.seen if isinstance(x, tuple) and x[0] == "exclude"], [])


if __name__ == "__main__":
    unittest.main()
