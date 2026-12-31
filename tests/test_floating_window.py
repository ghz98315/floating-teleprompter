# -*- coding: utf-8 -*-
"""FloatingWindow 排版与透明合成测试（真实 Windows 平台、显示窗口）。"""
import unittest

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QFont, QFontMetricsF, QTextBlockFormat, QTextCursor
from PySide6.QtTest import QTest

from app.settings import Settings
from core.cue_marks import (
    CUE_COLOR_DARK_BG,
    CUE_COLOR_LIGHT_BG,
    CUE_COLOR_PROPERTY_ID,
    CUE_PROPERTY_ID,
    CueSpan,
)
from core.document_manager import parse_paragraphs
from tests.qt_env import ensure_app, pump
from ui.floating_window import FloatingWindow

SAMPLE = (
    "大家好，欢迎来到今天的课程。\n\n"
    "今天我们主要讲三个内容。\n\n"
    "第一个内容是如何使用 WorkBuddy 快速搭建一个可运行的桌面工具。\n\n"
    "第二个内容是如何配合 Codex 完成代码审查与独立验收，确保工程质量和交付节奏。\n\n"
    "好，下面我们进入第一个部分。"
)


class TestFloatingWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ensure_app()

    def setUp(self):
        self.settings = Settings.defaults()
        self.win = FloatingWindow(self.settings)
        self.win.resize(640, 440)
        self.win.set_text(SAMPLE)
        self.win.show()
        pump(150)

    def tearDown(self):
        self.win.allow_close()
        self.win.close()
        pump(20)

    def _doc(self):
        return self.win.text_view.document()

    def _block_rects(self):
        doc = self._doc()
        rects = []
        block = doc.begin()
        while block.isValid():
            rects.append(doc.documentLayout().blockBoundingRect(block))
            block = block.next()
        return rects

    def test_paragraph_structure_preserved(self):
        doc = self._doc()
        expected = parse_paragraphs(SAMPLE)
        self.assertEqual(doc.blockCount(), len(expected))
        self.assertEqual([doc.findBlockByNumber(i).text() for i in range(len(expected))], expected)

    def test_block_format_line_height_and_paragraph_margin(self):
        doc = self._doc()
        s = self.settings
        font = QFont(s.font_family)
        font.setPixelSize(s.font_size)
        fm = QFontMetricsF(font)
        expected_line = fm.height() * s.line_spacing
        expected_gap = expected_line * s.paragraph_spacing
        self.assertAlmostEqual(self.win.line_height_px, expected_line, places=3)
        self.assertAlmostEqual(self.win.paragraph_gap_px, expected_gap, places=3)

        block = doc.begin()
        while block.isValid():
            bf = block.blockFormat()
            self.assertEqual(bf.lineHeightType(), QTextBlockFormat.ProportionalHeight.value)
            self.assertAlmostEqual(bf.lineHeight(), s.line_spacing * 100.0, places=2)
            self.assertAlmostEqual(bf.bottomMargin(), expected_gap, places=2)
            self.assertEqual(bf.topMargin(), 0.0)
            block = block.next()

    def test_char_format_applied(self):
        doc = self._doc()
        self.assertEqual(doc.defaultFont().pixelSize(), 24)
        self.assertEqual(doc.defaultFont().family(), "Microsoft YaHei")
        cursor = QTextCursor(doc)
        cursor.movePosition(QTextCursor.Start)
        fmt = cursor.charFormat()
        self.assertEqual(fmt.font().pixelSize(), 24)
        self.assertEqual(fmt.foreground().color().name().upper(), "#FFFFFF")

    def test_paragraph_gap_width_independent(self):
        doc = self._doc()
        gap_px = self.win.paragraph_gap_px
        for width in (640, 420, 900):
            self.win.resize(width, 440)
            pump(120)
            rects = self._block_rects()
            self.assertEqual(len(rects), 5)
            for prev, nxt in zip(rects, rects[1:]):
                visual_gap = nxt.top() - prev.bottom()
                self.assertGreaterEqual(visual_gap + 0.01, gap_px)
                # 块之间不重叠
                self.assertGreaterEqual(nxt.top() + 0.01, prev.bottom())
            block = doc.begin()
            while block.isValid():
                self.assertAlmostEqual(block.blockFormat().bottomMargin(), gap_px, places=2)
                block = block.next()

    def test_wrap_does_not_create_paragraphs_and_lines_do_not_overlap(self):
        doc = self._doc()
        self.win.resize(320, 440)
        pump(150)
        self.assertEqual(doc.blockCount(), 5)  # 自动换行不产生新块
        block = doc.findBlockByNumber(2)
        layout = block.layout()
        self.assertGreater(layout.lineCount(), 1)
        lines = [layout.lineAt(i) for i in range(layout.lineCount())]
        for cur, nxt in zip(lines, lines[1:]):
            self.assertLessEqual(cur.y() + cur.height(), nxt.y() + 0.01)
            self.assertGreater(nxt.y(), cur.y())
        # 文本内容不丢失
        self.assertEqual([doc.findBlockByNumber(i).text() for i in range(5)], parse_paragraphs(SAMPLE))

    def test_resize_keeps_text_and_geometry_consistent(self):
        before = [self._doc().findBlockByNumber(i).text() for i in range(5)]
        self.win.resize(360, 500)
        pump(120)
        self.assertEqual(self.win.width(), 360)
        self.assertEqual(self.win.height(), 500)
        after = [self._doc().findBlockByNumber(i).text() for i in range(5)]
        self.assertEqual(before, after)
        self.assertEqual(self._doc().blockCount(), 5)

    def test_apply_settings_immediate_effect(self):
        s = self.win.settings.copy()
        s.font_family = "SimSun"
        s.font_size = 32
        s.line_spacing = 2.0
        s.paragraph_spacing = 1.2
        s.letter_spacing = 2.5
        s.text_color = "#FFEE00"
        self.win.apply_settings(s)
        pump(80)
        doc = self._doc()
        self.assertEqual(doc.blockCount(), 5)
        font = QFont("SimSun")
        font.setPixelSize(32)
        expected_line = QFontMetricsF(font).height() * 2.0
        self.assertAlmostEqual(self.win.line_height_px, expected_line, places=2)
        self.assertAlmostEqual(self.win.paragraph_gap_px, expected_line * 1.2, places=2)
        block = doc.begin()
        while block.isValid():
            bf = block.blockFormat()
            self.assertAlmostEqual(bf.lineHeight(), 200.0, places=2)
            self.assertAlmostEqual(bf.bottomMargin(), expected_line * 1.2, places=2)
            self.assertEqual(block.text(), parse_paragraphs(SAMPLE)[block.blockNumber()])
            block = block.next()
        cur = QTextCursor(doc)
        cur.movePosition(QTextCursor.Start)
        fmt = cur.charFormat()
        self.assertEqual(fmt.font().pixelSize(), 32)
        self.assertEqual(fmt.font().family(), "SimSun")
        self.assertEqual(fmt.foreground().color().name().upper(), "#FFEE00")
        self.assertAlmostEqual(fmt.fontLetterSpacing(), 2.5, places=2)
        self.assertEqual(fmt.fontLetterSpacingType(), QFont.AbsoluteSpacing)

    def test_max_font_size_does_not_lose_text(self):
        s = self.win.settings.copy()
        s.font_size = 48
        s.line_spacing = 2.5
        s.paragraph_spacing = 2.0
        s.letter_spacing = 10.0
        self.win.set_text(SAMPLE * 20)  # 较长文本 + 最大字号
        self.win.apply_settings(s)
        pump(120)
        doc = self._doc()
        paras = parse_paragraphs(SAMPLE * 20)
        self.assertEqual(doc.blockCount(), len(paras))
        self.assertEqual([doc.findBlockByNumber(i).text() for i in range(len(paras))], paras)

    def test_letter_spacing_changes_char_format_and_layout(self):
        self.win.resize(360, 440)
        pump(150)
        doc = self._doc()
        block = doc.findBlockByNumber(2)
        lines_before = block.layout().lineCount()
        s = self.win.settings.copy()
        s.letter_spacing = 8.0
        self.win.apply_settings(s)
        pump(150)
        cur = QTextCursor(doc)
        cur.movePosition(QTextCursor.Start)
        fmt = cur.charFormat()
        self.assertAlmostEqual(fmt.fontLetterSpacing(), 8.0, places=2)
        self.assertEqual(fmt.fontLetterSpacingType(), QFont.AbsoluteSpacing)
        # 字距加宽后同样的文本占用更多行，文本内容与段落数不变
        self.assertEqual(doc.blockCount(), 5)
        self.assertEqual([doc.findBlockByNumber(i).text() for i in range(5)], parse_paragraphs(SAMPLE))
        self.assertGreater(block.layout().lineCount(), lines_before)
        # 恢复默认字距
        s.letter_spacing = 0.0
        self.win.apply_settings(s)
        pump(120)
        cur = QTextCursor(doc)
        cur.movePosition(QTextCursor.Start)
        self.assertAlmostEqual(cur.charFormat().fontLetterSpacing(), 0.0, places=2)

    def test_background_alpha_independent_of_text_alpha(self):
        s = self.win.settings.copy()
        s.bg_color = "#000000"
        s.text_color = "#FFFFFF"
        s.bg_opacity = 0.5
        self.win.apply_settings(s)
        pump(120)
        img = self.win.grab().toImage()
        corner = img.pixelColor(4, 4)
        self.assertAlmostEqual(corner.alpha(), 128, delta=3)
        self.assertEqual((corner.red(), corner.green(), corner.blue()), (0, 0, 0))

        max_alpha = 0
        white_pixels = 0
        for y in range(20, img.height() - 20, 2):
            for x in range(20, img.width() - 20, 2):
                c = img.pixelColor(x, y)
                a = c.alpha()
                if a > max_alpha:
                    max_alpha = a
                if a == 255 and c.red() > 240 and c.green() > 240 and c.blue() > 240:
                    white_pixels += 1
        self.assertEqual(max_alpha, 255)      # 文字像素完全清晰
        self.assertGreater(white_pixels, 100)

        # 仅调整不透明度：背景 alpha 改变，文字样式与排版不变
        self.win.apply_opacity(0.25)
        pump(80)
        img2 = self.win.grab().toImage()
        self.assertAlmostEqual(img2.pixelColor(4, 4).alpha(), 64, delta=3)
        self.assertEqual(self._doc().blockCount(), 5)

    def test_empty_text_has_single_empty_block(self):
        self.win.set_text("")
        pump(50)
        doc = self._doc()
        self.assertEqual(doc.blockCount(), 1)
        self.assertEqual(doc.begin().text(), "")
        self.assertEqual(self.win.paragraph_count, 0)

    def test_hover_controls_visibility_and_signals(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication

        controls = self.win.controls
        self.win.setGeometry(200, 160, 640, 440)
        pump(100)
        controls.hide()  # 排除“窗口刚好出现在鼠标下方”的环境差异，验证默认隐藏
        self.assertFalse(controls.isVisible())
        QApplication.sendEvent(self.win.text_view.viewport(), QEvent(QEvent.Type.Enter))
        pump(80)
        self.assertTrue(controls.isVisible())
        # 工具条位于窗口右上角内部，不进入标题/边框拖拽区，也不超出窗口
        geo = controls.geometry()
        self.assertGreaterEqual(geo.left(), 0)
        self.assertGreaterEqual(geo.top(), 8)
        self.assertLessEqual(geo.right(), self.win.width() - 8)
        self.assertLessEqual(geo.bottom(), 60)

        seen = {}
        self.win.speed_step_requested.connect(lambda d: seen.setdefault("delta", []).append(d))
        self.win.speed_plus_btn.click()
        self.win.speed_minus_btn.click()
        self.assertEqual(seen.get("delta"), [5, -5])
        self.win.set_speed_value(85)
        self.assertEqual(self.win.speed_label.text(), "85")

        # 低速细调：≤10 每次 ±1，10→加一次按 5 档到 15
        seen["delta"].clear()
        self.win.set_speed_value(8)
        self.win.speed_plus_btn.click()
        self.win.speed_minus_btn.click()
        self.assertEqual(seen.get("delta"), [1, -1])
        self.win.set_speed_value(10)
        self.win.speed_plus_btn.click()
        self.win.speed_minus_btn.click()
        self.assertEqual(seen.get("delta"), [1, -1, 5, -1])
        self.win.set_speed_value(1)
        self.win.speed_minus_btn.click()
        self.assertEqual(seen.get("delta")[-1], -1)
        self.assertEqual(self.win.speed_label.text(), "1")

        self.win.exit_requested.connect(lambda: seen.setdefault("exit", True))
        self.win.float_close_btn.click()
        self.assertTrue(seen.get("exit"))
        self.assertTrue(self.win.isVisible())  # 关闭按钮只发信号，由应用层返回主窗，不直接关窗

    def test_speech_state_controls_and_toast(self):
        seen = {}
        self.win.speech_toggle_requested.connect(lambda: seen.setdefault("toggle", []).append(1))
        self.win.resync_requested.connect(lambda: seen.setdefault("resync", []).append(1))
        self.assertFalse(self.win.resync_btn.isEnabled())
        self.assertEqual(self.win.speech_btn.property("speech"), "off")

        self.win.set_speech_state("on")
        self.assertTrue(self.win.resync_btn.isEnabled())
        self.assertEqual(self.win.speech_btn.property("speech"), "on")
        self.assertIn("暂停", self.win.speech_btn.toolTip())
        self.win.speech_btn.click()
        self.win.resync_btn.click()
        self.assertEqual(seen.get("toggle"), [1])
        self.assertEqual(seen.get("resync"), [1])
        self.assertEqual(self.win.current_top_block(), 0)

        for state in ("loading", "error", "off"):
            self.win.set_speech_state(state)
            self.assertFalse(self.win.resync_btn.isEnabled(), msg=state)
        self.assertEqual(self.win.speech_btn.property("speech"), "off")

        self.win.show_toast("测试提示", 500)
        pump(40)
        self.assertEqual(self.win.toast.text(), "测试提示")
        self.assertTrue(self.win.toast.isVisible())
        self.assertTrue(self.win.toast.testAttribute(Qt.WA_TransparentForMouseEvents))
        geo = self.win.toast.geometry()
        self.assertGreaterEqual(geo.left(), 0)
        self.assertLessEqual(geo.right(), self.win.width())

        # 隐藏悬浮窗时清除提示
        self.win.hide()
        pump(40)
        self.assertFalse(self.win.toast.isVisible())
        self.win.show()
        pump(100)

    def test_exclude_from_capture_records_preference_when_hidden(self):
        self.win.hide()
        pump(50)
        ok, msg = self.win.set_exclude_from_capture(True)
        self.assertTrue(ok)
        self.assertTrue(self.win.exclude_from_capture)
        self.assertIn("保存", msg)
        ok2, _ = self.win.set_exclude_from_capture(False)
        self.assertTrue(ok2)
        self.assertFalse(self.win.exclude_from_capture)
        self.win.show()
        pump(80)
        self.assertFalse(self.win.exclude_from_capture)

    def test_exclude_from_capture_hidden_toggle_clears_native_affinity(self):
        """回归：隐藏悬浮窗期间关闭录制隐藏，再次显示时必须把 False 写回原生亲和性。

        真实 Win32 亲和性由 T25（真实桌面）与 OBS 对照验证；离线单测用 mock 校验调用参数。
        """
        from unittest.mock import patch

        with patch("ui.floating_window.win_set_exclude_from_capture", return_value=(True, "ok")) as fake:
            self.win.hide()
            pump(50)
            ok, _ = self.win.set_exclude_from_capture(True)
            self.assertTrue(ok)
            self.win.show()
            pump(80)
            fake.assert_called_with(int(self.win.winId()), True)

            # 与真实主界面操作一致：隐藏悬浮窗 → 关闭录制隐藏 → 重新显示
            self.win.hide()
            pump(50)
            ok, _ = self.win.set_exclude_from_capture(False)
            self.assertTrue(ok)
            self.assertFalse(self.win.exclude_from_capture)
            self.win.show()
            pump(80)
            fake.assert_called_with(int(self.win.winId()), False)

            # 隐藏期间开启，显示时也必须重新应用 True
            self.win.hide()
            pump(50)
            ok, _ = self.win.set_exclude_from_capture(True)
            self.assertTrue(ok)
            self.win.show()
            pump(80)
            fake.assert_called_with(int(self.win.winId()), True)
            self.win.set_exclude_from_capture(False)
            fake.assert_called_with(int(self.win.winId()), False)

    def test_cue_spans_render_bold_underline_and_auto_color(self):
        paras = parse_paragraphs(SAMPLE)
        spans = [CueSpan(2, 0, 5, True, True, "auto")]
        self.win.set_text(SAMPLE, spans)
        pump(80)
        doc = self._doc()
        self.assertEqual(doc.blockCount(), 5)
        self.assertEqual([doc.findBlockByNumber(i).text() for i in range(5)], paras)
        self.assertEqual(self.win.cue_spans, spans)
        block = doc.findBlockByNumber(2)
        cue_fmt = self._fmt_at(block.position())
        self.assertTrue(bool(cue_fmt.property(CUE_PROPERTY_ID)))
        self.assertEqual(cue_fmt.property(CUE_COLOR_PROPERTY_ID), "auto")
        self.assertGreaterEqual(int(cue_fmt.fontWeight()), int(QFont.Bold))
        self.assertTrue(cue_fmt.fontUnderline())
        self.assertEqual(cue_fmt.foreground().color().name().upper(), CUE_COLOR_DARK_BG)
        plain_fmt = self._fmt_at(block.position() + 6)
        self.assertFalse(bool(plain_fmt.property(CUE_PROPERTY_ID)))
        self.assertEqual(int(plain_fmt.fontWeight()), int(QFont.Normal))
        self.assertFalse(plain_fmt.fontUnderline())
        self.assertEqual(plain_fmt.foreground().color().name().upper(), "#FFFFFF")
        # 其他段落不受影响
        self.assertFalse(bool(self._fmt_at(0).property(CUE_PROPERTY_ID)))
        # 重新设置纯文本（无标记）应清除不读样式
        self.win.set_text(SAMPLE)
        pump(60)
        self.assertEqual(self.win.cue_spans, [])
        self.assertFalse(bool(self._fmt_at(doc.findBlockByNumber(2).position()).property(CUE_PROPERTY_ID)))

    def _fmt_at(self, position: int):
        cur = QTextCursor(self._doc())
        cur.setPosition(position)
        cur.movePosition(QTextCursor.NextCharacter, QTextCursor.KeepAnchor)
        return cur.charFormat()

    def test_cue_styles_survive_settings_change_and_light_theme(self):
        spans = [
            CueSpan(0, 0, 2, True, True, "auto"),
            CueSpan(1, 0, 2, True, False, None),
            CueSpan(4, 0, 3, False, True, "#FF6B6B"),
        ]
        self.win.set_text(SAMPLE, spans)
        pump(60)
        s = self.settings.copy()
        s.font_size = 32
        s.bg_color = "#F4F1EA"
        s.text_color = "#1A1A1A"
        s.bg_opacity = 1.0
        self.win.apply_settings(s)
        pump(100)
        doc = self._doc()
        self.assertEqual(self.win.cue_spans, spans)
        # 自动色随浅色背景变深
        auto_fmt = self._fmt_at(doc.findBlockByNumber(0).position())
        self.assertEqual(auto_fmt.foreground().color().name().upper(), CUE_COLOR_LIGHT_BG)
        self.assertGreaterEqual(int(auto_fmt.fontWeight()), int(QFont.Bold))
        self.assertTrue(auto_fmt.fontUnderline())
        # 自定义色保持不变，且不强制加粗
        custom_fmt = self._fmt_at(doc.findBlockByNumber(4).position())
        self.assertEqual(custom_fmt.foreground().color().name().upper(), "#FF6B6B")
        self.assertEqual(int(custom_fmt.fontWeight()), int(QFont.Normal))
        self.assertTrue(custom_fmt.fontUnderline())
        # 仅加粗（无强调色）：沿用正文色 #1A1A1A
        bold_only = self._fmt_at(doc.findBlockByNumber(1).position())
        self.assertEqual(bold_only.foreground().color().name().upper(), "#1A1A1A")
        self.assertGreaterEqual(int(bold_only.fontWeight()), int(QFont.Bold))
        self.assertFalse(bold_only.fontUnderline())
        # 文本内容与段落数不因标记/样式改变
        self.assertEqual([doc.findBlockByNumber(i).text() for i in range(5)], parse_paragraphs(SAMPLE))

    def test_cue_mark_only_update_keeps_scroll_position(self):
        long_text = "\n".join(f"第{i}段：这里是用于测试滚动位置保持的长文本内容。" for i in range(80))
        self.win.setGeometry(200, 160, 420, 220)
        self.win.set_text(long_text)
        pump(120)
        bar = self.win.text_view.verticalScrollBar()
        self.assertGreater(bar.maximum(), 200)
        bar.setValue(180)
        pump(40)
        self.win.set_text(long_text, [CueSpan(5, 0, 4, True, True, "auto")])
        pump(60)
        self.assertLessEqual(abs(bar.value() - 180), 2)
        doc = self._doc()
        self.assertEqual(doc.blockCount(), 80)
        self.assertEqual(self._fmt_at(doc.findBlockByNumber(5).position()).foreground().color().name().upper(),
                         CUE_COLOR_DARK_BG)
        # 同文本同标记重复设置：幂等、不重建
        before = self.win.cue_spans
        self.win.set_text(long_text, before)
        pump(30)
        self.assertEqual(self.win.cue_spans, before)

    def _vp_point(self, doc_pos: int) -> QPoint:
        """文档位置 -> 视口坐标（用于选字/双击测试）。"""
        cursor = QTextCursor(self._doc())
        cursor.setPosition(doc_pos)
        rect = self.win.text_view.cursorRect(cursor)
        return QPoint(rect.left(), rect.center().y())

    def test_select_mode_drag_copy_plain_text_and_toggle(self):
        view = self.win.text_view
        vp = view.viewport()
        paras = parse_paragraphs(SAMPLE)
        self.assertFalse(self.win.select_mode)
        self.assertFalse(self.win.select_btn.isChecked())
        # 默认模式下左键按下不进入选字，仍由窗口拖动处理
        self.assertFalse(self.win.begin_text_selection(self._vp_point(0)))

        self.win.select_btn.click()
        pump(60)
        self.assertTrue(self.win.select_mode and self.win.select_btn.isChecked())
        self.assertIn("选字模式：开", self.win.toast.text())
        geo_before = self.win.geometry()
        p0, p1 = self._vp_point(0), self._vp_point(6)
        QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, p0)
        QTest.mouseMove(vp, p1)
        QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, p1)
        pump(60)
        expected = paras[0][:6]
        self.assertEqual(self.win.selection_text(), expected)
        self.assertTrue(self.win.has_selection())
        self.assertEqual(self.win.geometry(), geo_before)  # 选字过程不移动窗口
        self.assertEqual(view.toPlainText(), "\n".join(paras))
        self.assertIn("已选中", self.win.toast.text())

        # Ctrl+C 复制纯文本
        self.app.clipboard().setText("SENTINEL")
        QTest.keyClick(view, Qt.Key_C, Qt.ControlModifier)
        pump(40)
        self.assertEqual(self.app.clipboard().text(), expected)
        self.assertFalse(self.app.clipboard().mimeData().hasHtml())
        self.assertIn("已复制", self.win.toast.text())

        # 再点“选”退出选字模式；隐藏后自动复位
        self.win.select_btn.click()
        pump(40)
        self.assertFalse(self.win.select_mode or self.win.select_btn.isChecked())
        self.assertIn("选字模式：关", self.win.toast.text())
        self.win.set_select_mode(True)
        self.assertTrue(self.win.select_mode)
        self.win.hide()
        pump(60)
        self.assertFalse(self.win.select_mode)
        self.assertFalse(self.win.select_btn.isChecked())
        self.assertEqual(self.win.selection_text(), "")
        self.win.show()
        pump(80)

    def test_shift_drag_and_double_click_selection(self):
        view = self.win.text_view
        vp = view.viewport()
        paras = parse_paragraphs(SAMPLE)
        p0, p1 = self._vp_point(0), self._vp_point(5)
        QTest.mousePress(vp, Qt.LeftButton, Qt.ShiftModifier, p0)
        QTest.mouseMove(vp, p1)
        QTest.mouseRelease(vp, Qt.LeftButton, Qt.ShiftModifier, p1)
        pump(60)
        self.assertFalse(self.win.select_mode)
        self.assertEqual(self.win.selection_text(), paras[0][:5])
        # 双击选词（无需选字模式）
        self.win.clear_selection()
        pump(30)
        word_pt = self._vp_point(0)
        QTest.mouseDClick(vp, Qt.LeftButton, Qt.NoModifier, QPoint(word_pt.x() + 8, word_pt.y()))
        pump(80)
        self.assertTrue(self.win.has_selection())
        word = self.win.selection_text()
        self.assertTrue(word and word in SAMPLE)
        self.assertIn("已选中", self.win.toast.text())

    def test_context_menu_copy_paragraph_all_and_selection(self):
        paras = parse_paragraphs(SAMPLE)
        block1_pos = self._doc().findBlockByNumber(1).position()
        point = self._vp_point(block1_pos + 2)
        self.assertEqual(self._doc().findBlockByNumber(1).text(), paras[1])
        self.assertFalse(self.win.has_selection())

        menu = self.win.build_text_context_menu(point)
        actions = {a.text().split("（")[0]: a for a in menu.actions() if a.text()}
        self.assertEqual(
            list(actions),
            ["复制选中文字", "复制当前段落", "复制全文", "全选文字", "取消选择"],
        )
        self.assertFalse(actions["复制选中文字"].isEnabled())
        self.assertTrue(actions["复制当前段落"].isEnabled())
        self.assertTrue(actions["复制全文"].isEnabled())
        self.assertFalse(actions["取消选择"].isEnabled())
        self.assertEqual(menu.objectName(), "FloatMenu")

        self.app.clipboard().setText("SENTINEL")
        actions["复制当前段落"].trigger()
        pump(40)
        self.assertEqual(self.app.clipboard().text(), paras[1])
        self.assertFalse(self.app.clipboard().mimeData().hasHtml())
        self.assertIn("本段", self.win.toast.text())

        actions["复制全文"].trigger()
        pump(40)
        self.assertEqual(self.app.clipboard().text(), SAMPLE)
        self.assertIn("全文", self.win.toast.text())

        actions["全选文字"].trigger()
        pump(40)
        self.assertEqual(self.win.selection_text(), "\n".join(paras))
        self.assertIn("全选", self.win.toast.text())

        menu2 = self.win.build_text_context_menu(point)
        actions2 = {a.text().split("（")[0]: a for a in menu2.actions() if a.text()}
        self.assertTrue(actions2["复制选中文字"].isEnabled())
        self.assertTrue(actions2["取消选择"].isEnabled())
        self.app.clipboard().setText("SENTINEL")
        actions2["复制选中文字"].trigger()
        pump(40)
        self.assertEqual(self.app.clipboard().text(), "\n".join(paras))
        actions2["取消选择"].trigger()
        pump(40)
        self.assertFalse(self.win.has_selection())

        # 直接调用：无选区给提示且不覆盖剪贴板；当前段/全文返回复制字符数
        self.app.clipboard().setText("KEEP")
        self.assertEqual(self.win.copy_selection(), 0)
        self.assertEqual(self.app.clipboard().text(), "KEEP")
        self.assertIn("未选中文字", self.win.toast.text())
        self.assertEqual(self.win.copy_current_paragraph(point), len(paras[1]))
        self.assertEqual(self.win.copy_all_text(), len(SAMPLE))

    def test_ctrl_a_and_ctrl_c_keyboard_and_selection_keeps_scroll(self):
        view = self.win.text_view
        paras = parse_paragraphs(SAMPLE)
        self.app.clipboard().setText("SENTINEL")
        QTest.keyClick(view, Qt.Key_C, Qt.ControlModifier)
        pump(40)
        self.assertEqual(self.app.clipboard().text(), "SENTINEL")
        self.assertIn("未选中文字", self.win.toast.text())

        QTest.keyClick(view, Qt.Key_A, Qt.ControlModifier)
        pump(40)
        self.assertEqual(self.win.selection_text(), "\n".join(paras))
        self.assertIn("全选", self.win.toast.text())
        QTest.keyClick(view, Qt.Key_C, Qt.ControlModifier)
        pump(40)
        self.assertEqual(self.app.clipboard().text(), "\n".join(paras))
        self.assertEqual([self._doc().findBlockByNumber(i).text() for i in range(5)], paras)

        # 长文选中/复制不影响滚动位置与不读标记
        long_text = "\n".join(f"第{i}段：这里是用于测试复制不影响滚动的长文本内容。" for i in range(80))
        spans = [CueSpan(5, 0, 4, True, True, "auto")]
        self.win.setGeometry(200, 160, 420, 220)
        self.win.set_text(long_text, spans)
        pump(100)
        bar = view.verticalScrollBar()
        bar.setValue(150)
        pump(40)
        before = bar.value()
        self.win.set_select_mode(True)
        vp = view.viewport()
        p0, p1 = QPoint(4, 12), QPoint(140, 12)
        QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, p0)
        QTest.mouseMove(vp, p1)
        QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, p1)
        pump(50)
        self.assertTrue(self.win.selection_text())
        self.win.copy_selection()
        pump(40)
        self.assertLessEqual(abs(bar.value() - before), 2)
        self.assertEqual(self.win.cue_spans, spans)
        self.assertEqual(self._doc().blockCount(), 80)

    def test_click_through_resets_select_mode(self):
        from unittest.mock import patch

        self.win.set_select_mode(True)
        self.assertTrue(self.win.select_mode)
        with patch("ui.floating_window.win_set_click_through", return_value=(True, "ok")) as fake:
            ok, _ = self.win.set_click_through(True)
            self.assertTrue(ok)
            self.assertFalse(self.win.select_mode)
            self.assertFalse(self.win.select_btn.isChecked())
            self.assertTrue(self.win.click_through)
            ok2, _ = self.win.set_click_through(False)
            self.assertTrue(ok2)
            self.assertFalse(self.win.click_through)
            self.assertEqual(fake.call_count, 2)
        self.assertIn("鼠标穿透：关", self.win.toast.text())

    def test_always_on_top_flag_toggle_keeps_window(self):
        flags = self.win.windowFlags()
        self.assertTrue(bool(flags & Qt.WindowStaysOnTopHint))
        s = self.win.settings.copy()
        s.always_on_top = False
        self.win.apply_settings(s)
        pump(100)
        self.assertFalse(bool(self.win.windowFlags() & Qt.WindowStaysOnTopHint))
        self.assertTrue(self.win.isVisible())
        s.always_on_top = True
        self.win.apply_settings(s)
        pump(100)
        self.assertTrue(bool(self.win.windowFlags() & Qt.WindowStaysOnTopHint))
        self.assertTrue(self.win.isVisible())
        self.assertEqual(self.win.width(), 640)

    def test_markdown_highlight_keeps_original_text_and_pure_copy(self):
        from PySide6.QtGui import QGuiApplication

        md = "# 直播开场 **提示词**\n请读 *重点* 与 `Ctrl+C`，看 [说明](https://example.com)"
        self.win.set_text(md)
        pump(80)
        doc = self._doc()
        paragraphs = parse_paragraphs(md)
        self.assertEqual(doc.blockCount(), len(paragraphs))
        self.assertEqual([doc.findBlockByNumber(i).text() for i in range(len(paragraphs))], paragraphs)
        p0 = doc.findBlockByNumber(0).position()
        p1 = doc.findBlockByNumber(1).position()
        self.assertGreaterEqual(int(self._fmt_at(p0 + 2).fontWeight()), int(QFont.Bold))
        self.assertGreater(self._fmt_at(p0 + 2).font().pixelSize(), self.settings.font_size)
        self.assertTrue(self._fmt_at(p0 + 0).foreground().color().name() != "#FFFFFF")
        self.assertGreaterEqual(int(self._fmt_at(p0 + paragraphs[0].index("提示词")).fontWeight()), int(QFont.Bold))
        self.assertTrue(self._fmt_at(p1 + paragraphs[1].index("重点")).fontItalic())
        self.assertEqual(self._fmt_at(p1 + paragraphs[1].index("Ctrl+C")).fontFamilies()[0], "Consolas")
        self.assertTrue(self._fmt_at(p1 + paragraphs[1].index("说明")).fontUnderline())
        # 复制出去仍是完整 Markdown 原文（纯文本，无 HTML）
        self.assertEqual(self.win.copy_all_text(), len(md))
        clip = QGuiApplication.clipboard()
        self.assertEqual(clip.text(), md)
        self.assertFalse(clip.mimeData().hasHtml())

    def test_markdown_style_reapplies_on_settings_and_cue_overrides(self):
        md = "# 标题 **加粗**"
        spans = [CueSpan(0, 2, 4, True, True, "#FF6B6B")]
        self.win.set_text(md, spans)
        pump(60)
        doc = self._doc()
        p0 = doc.findBlockByNumber(0).position()
        self.assertEqual(self._fmt_at(p0 + 2).foreground().color().name().upper(), "#FF6B6B")
        self.assertTrue(self._fmt_at(p0 + 2).fontUnderline())
        s = self.settings.copy()
        s.font_size = 32
        s.bg_color = "#F4F1EA"
        s.text_color = "#1A1A1A"
        self.win.apply_settings(s)
        pump(60)
        self.assertEqual(self.win.copy_all_text(), len(md))
        self.assertEqual(self._fmt_at(p0 + 2).foreground().color().name().upper(), "#FF6B6B")
        self.assertGreater(self._fmt_at(p0 + 2).font().pixelSize(), 32)
        self.assertTrue(self._fmt_at(p0 + 0).foreground().color().name().upper() != "#1A1A1A")

    def test_markdown_spans_do_not_create_cue_marks(self):
        self.win.set_text("# 直播开场 **提示词**")
        pump(40)
        self.assertEqual(self.win.cue_spans, [])

    def test_four_corners_resize_preserved_in_select_mode(self):
        self.win.setGeometry(650, 160, 640, 440)
        pump(40)
        self.win.set_select_mode(True)
        vp = self.win.text_view.viewport()
        corners = [
            ("左上", 4, 4, 30, 20, -1, -1),
            ("右上", 636, 4, -30, 20, 1, -1),
            ("左下", 4, 436, 30, -20, -1, 1),
            ("右下", 636, 436, -30, -20, 1, 1),
        ]
        for name, cx, cy, ddx, ddy, sx, sy in corners:
            self.win.setGeometry(650, 160, 640, 440)
            pump(20)
            geo = self.win.geometry()
            gp = QPoint(geo.x() + cx, geo.y() + cy)
            edges = self.win._edges_at(gp)
            self.assertTrue(self.win._is_corner_edges(edges), name)
            vpos = vp.mapFromGlobal(gp)
            self.assertFalse(self.win.begin_text_selection(vpos, via_shift=True), name)
            self.win.begin_pointer_action(gp)
            self.assertIsNotNone(self.win._manual_resize, name)
            self.win.pointer_mouse_move(gp + QPoint(ddx, ddy))
            after = self.win.geometry()
            if sx < 0:
                self.assertAlmostEqual(after.x(), geo.x() + ddx, delta=2, msg=name)
            else:
                self.assertAlmostEqual(after.x(), geo.x(), delta=2, msg=name)
            if sy < 0:
                self.assertAlmostEqual(after.y(), geo.y() + ddy, delta=2, msg=name)
            else:
                self.assertAlmostEqual(after.y(), geo.y(), delta=2, msg=name)
            self.assertGreater(after.width(), 280, name)
            self.assertGreater(after.height(), 160, name)
            self.win.end_pointer_action()
        self.assertEqual(self._doc().toPlainText(), "\n".join(parse_paragraphs(SAMPLE)))
        self.assertTrue(self.win.select_mode)
        self.win.set_select_mode(False)


if __name__ == "__main__":
    unittest.main()
