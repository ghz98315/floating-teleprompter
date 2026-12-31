# -*- coding: utf-8 -*-
"""不读提示工具栏控件测试。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from tests.qt_env import ensure_app, pump
from ui.cue_toolbar import CueToolbar


class TestCueToolbar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ensure_app()

    def setUp(self):
        self.bar = CueToolbar()
        self.bar.show()
        pump(40)

    def tearDown(self):
        self.bar.close()
        self.bar.deleteLater()
        pump(20)

    def test_buttons_emit_requests(self):
        seen = {"mark": 0, "bold": 0, "underline": 0, "clear": 0}
        self.bar.mark_requested.connect(lambda: seen.__setitem__("mark", seen["mark"] + 1))
        self.bar.bold_requested.connect(lambda: seen.__setitem__("bold", seen["bold"] + 1))
        self.bar.underline_requested.connect(lambda: seen.__setitem__("underline", seen["underline"] + 1))
        self.bar.clear_requested.connect(lambda: seen.__setitem__("clear", seen["clear"] + 1))
        for btn in (self.bar.mark_btn, self.bar.bold_btn, self.bar.underline_btn, self.bar.clear_btn):
            QTest.mouseClick(btn, Qt.LeftButton)
            pump(10)
        self.assertEqual(seen, {"mark": 1, "bold": 1, "underline": 1, "clear": 1})
        # 所有按钮均不抢焦点，避免打断编辑区选区
        for btn in (self.bar.mark_btn, self.bar.bold_btn, self.bar.underline_btn, self.bar.clear_btn):
            self.assertEqual(btn.focusPolicy(), Qt.NoFocus)

    def test_color_menu_actions_emit_colors(self):
        seen = []
        self.bar.color_requested.connect(lambda c: seen.append(c))
        self.bar._color_actions["auto"].trigger()
        self.bar._color_actions["#FF6B6B"].trigger()
        self.bar._color_actions[None].trigger()
        pump(20)
        self.assertEqual(seen, ["auto", "#FF6B6B", None])
        labels = [a.text() for a in self.bar.color_menu.actions() if not a.isSeparator()]
        self.assertTrue(any("自动强调色" in t for t in labels))
        self.assertTrue(any("默认文字色" in t for t in labels))
        self.assertTrue(any("自定义颜色" in t for t in labels))

    def test_set_state_syncs_buttons_without_emitting(self):
        emitted = []
        self.bar.bold_requested.connect(lambda: emitted.append("bold"))
        self.bar.underline_requested.connect(lambda: emitted.append("underline"))
        self.bar.set_state({"cue": True, "bold": True, "underline": False, "color": "auto"})
        self.assertTrue(self.bar.bold_btn.isChecked())
        self.assertFalse(self.bar.underline_btn.isChecked())
        self.assertIn("自动强调色", self.bar.color_btn.toolTip())
        self.bar.set_state({"cue": True, "bold": False, "underline": True, "color": "#FF6B6B"})
        self.assertFalse(self.bar.bold_btn.isChecked())
        self.assertTrue(self.bar.underline_btn.isChecked())
        self.assertIn("#FF6B6B", self.bar.color_btn.toolTip())
        self.bar.set_state({"cue": False, "bold": False, "underline": False, "color": None})
        self.assertIn("正文文字色", self.bar.color_btn.toolTip())
        self.assertEqual(emitted, [])


if __name__ == "__main__":
    unittest.main()
