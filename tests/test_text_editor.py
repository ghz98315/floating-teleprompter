"""左侧编辑区联动预览单元测试。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontMetricsF, QTextBlockFormat, QTextCursor
from PySide6.QtTest import QTest

from tests.qt_env import ensure_app, pump
from app.settings import Settings
from core.cue_marks import (
    CUE_COLOR_AUTO,
    CUE_COLOR_DARK_BG,
    CUE_COLOR_LIGHT_BG,
    CUE_PROPERTY_ID,
    CueSpan,
)
from ui.text_editor import TextEditor

SAMPLE = "第一段内容测试\n第二段内容测试\n第三段内容测试"


def _block_metrics(doc, number):
    bf = doc.findBlockByNumber(number).blockFormat()
    return bf.lineHeight(), bf.lineHeightType(), bf.bottomMargin()


class TextEditorPreviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ensure_app()

    def setUp(self):
        self.ed = TextEditor()
        self.ed.resize(720, 480)
        self.ed.show()
        self.ed.set_plain_text(SAMPLE)
        self.s = Settings()
        self.ed.apply_settings(self.s)
        pump(80)

    def tearDown(self):
        self.ed.close()
        self.ed.deleteLater()
        pump(30)

    def test_apply_settings_syncs_font_and_block_format(self):
        s = Settings()
        s.font_family = "SimSun"
        s.font_size = 30
        s.line_spacing = 2.0
        s.paragraph_spacing = 0.8
        s.letter_spacing = 1.5
        self.ed.apply_settings(s)
        pump(80)
        doc = self.ed.document()
        self.assertEqual(doc.defaultFont().pixelSize(), 30)
        self.assertEqual(doc.defaultFont().family(), "SimSun")
        self.assertAlmostEqual(doc.defaultFont().letterSpacing(), 1.5, places=2)
        self.assertEqual(doc.defaultFont().letterSpacingType(), QFont.AbsoluteSpacing)
        font = QFont("SimSun")
        font.setPixelSize(30)
        expected_gap = 0.8 * QFontMetricsF(font).height() * 2.0
        for i in range(doc.blockCount()):
            lh, lht, gap = _block_metrics(doc, i)
            self.assertAlmostEqual(lh, 200.0, places=2)
            self.assertEqual(lht, QTextBlockFormat.ProportionalHeight.value)
            self.assertAlmostEqual(gap, expected_gap, places=2)
        self.assertEqual(self.ed.toPlainText(), SAMPLE)

    def test_apply_settings_colors_and_opacity_composite(self):
        s = Settings()
        s.bg_color = "#F4F1EA"
        s.text_color = "#1A1A1A"
        s.bg_opacity = 1.0
        self.ed.apply_settings(s)
        pump(60)
        qss = self.ed.styleSheet().lower()
        self.assertIn("#f4f1ea", qss)
        self.assertIn("#1a1a1a", qss)
        pal = self.ed.palette()
        self.assertEqual(pal.color(pal.ColorRole.Text).name().upper(), "#1A1A1A")
        self.assertEqual(pal.color(pal.ColorRole.Base).name().upper(), "#F4F1EA")
        s.bg_opacity = 0.5
        self.ed.apply_settings(s)
        pump(60)
        bg = self.ed.palette().color(self.ed.palette().ColorRole.Base)
        self.assertLess(bg.red(), 0xF4)
        self.assertGreater(bg.red(), 0x14)
        self.assertEqual(self.ed.palette().color(self.ed.palette().ColorRole.Text).name().upper(), "#1A1A1A")

    def test_typing_after_apply_inherits_block_format(self):
        doc = self.ed.document()
        cur = self.ed.textCursor()
        cur.movePosition(QTextCursor.End)
        self.ed.setTextCursor(cur)
        QTest.keyClick(self.ed, Qt.Key_Return)
        QTest.keyClicks(self.ed, "abc")
        pump(80)
        last = doc.blockCount() - 1
        lh, lht, gap = _block_metrics(doc, last)
        self.assertEqual(lht, QTextBlockFormat.ProportionalHeight.value)
        self.assertAlmostEqual(lh, self.s.line_spacing * 100.0, places=2)
        self.assertIn("abc", doc.findBlockByNumber(last).text())

    def test_undo_skips_format_only_command(self):
        s = self.s.copy()
        s.font_size = 28
        self.ed.apply_settings(s)
        pump(60)
        self.ed.setFocus()
        cur = self.ed.textCursor()
        cur.movePosition(QTextCursor.End)
        self.ed.setTextCursor(cur)
        QTest.keyClicks(self.ed, "X")
        pump(60)
        self.assertTrue(self.ed.toPlainText().endswith("X"))
        QTest.keyClick(self.ed, Qt.Key_Z, Qt.ControlModifier)
        pump(80)
        self.assertEqual(self.ed.toPlainText(), SAMPLE)  # 一次撤销即恢复文本
        lh, lht, gap = _block_metrics(self.ed.document(), 0)
        self.assertAlmostEqual(lh, self.s.line_spacing * 100.0, places=2)

    def test_apply_settings_has_no_extra_changes_when_unchanged(self):
        s = self.s.copy()
        s.line_spacing = 1.8
        self.ed.apply_settings(s)
        pump(50)
        self.assertEqual(self.ed._stale_blocks(s), [])
        self.assertFalse(self.ed._apply_block_formats(s))  # 设置未变化时不改写文档、不新增撤销步骤

    # ---------- 不读提示标记（加粗 / 颜色 / 下划线） ----------
    def _select(self, start: int, end: int) -> None:
        cur = QTextCursor(self.ed.document())
        cur.setPosition(start)
        cur.setPosition(end, QTextCursor.KeepAnchor)
        self.ed.setTextCursor(cur)

    def _put_cursor(self, pos: int) -> None:
        cur = QTextCursor(self.ed.document())
        cur.setPosition(pos)
        self.ed.setTextCursor(cur)

    def _fmt_at(self, pos: int):
        cur = QTextCursor(self.ed.document())
        cur.setPosition(pos)
        cur.movePosition(QTextCursor.NextCharacter, QTextCursor.KeepAnchor)
        return cur.charFormat()

    def test_cue_preset_marks_selection_and_returns_spans(self):
        # 第二段（块 1）段内第 2–4 字符：绝对位置 10..13
        self._select(10, 13)
        self.assertTrue(self.ed.mark_cue_selection())
        self.assertEqual(self.ed.get_cue_spans(), [CueSpan(1, 2, 5, True, True, "auto")])
        fmt = self._fmt_at(10)
        self.assertGreaterEqual(int(fmt.fontWeight()), int(QFont.Bold))
        self.assertTrue(fmt.fontUnderline())
        self.assertEqual(fmt.foreground().color().name().upper(), CUE_COLOR_DARK_BG)
        self.assertTrue(bool(fmt.property(CUE_PROPERTY_ID)))
        plain = self._fmt_at(8)
        self.assertEqual(int(plain.fontWeight()), int(QFont.Normal))
        self.assertFalse(plain.fontUnderline())
        self.assertFalse(bool(plain.property(CUE_PROPERTY_ID)))
        self.assertEqual(self.ed.toPlainText(), SAMPLE)

    def test_cue_without_selection_marks_whole_current_line(self):
        self._put_cursor(11)
        self.assertTrue(self.ed.mark_cue_selection())
        self.assertEqual(self.ed.get_cue_spans(), [CueSpan(1, 0, 7, True, True, "auto")])
        self.assertFalse(bool(self._fmt_at(0).property(CUE_PROPERTY_ID)))
        self.assertFalse(bool(self._fmt_at(16).property(CUE_PROPERTY_ID)))

    def test_cue_auto_color_follows_background_and_keeps_custom_color(self):
        self._select(10, 13)
        self.ed.mark_cue_selection()
        light = self.s.copy()
        light.bg_color = "#F4F1EA"
        light.text_color = "#1A1A1A"
        light.bg_opacity = 1.0
        self.ed.apply_settings(light)
        pump(50)
        self.assertEqual(self._fmt_at(10).foreground().color().name().upper(), CUE_COLOR_LIGHT_BG)

        self.ed.set_cue_color("#ff6b6b")
        self.assertEqual(self.ed.get_cue_spans(), [CueSpan(1, 2, 5, True, True, "#FF6B6B")])
        self.assertEqual(self._fmt_at(10).foreground().color().name().upper(), "#FF6B6B")

        dark = light.copy()
        dark.bg_color = "#1F1F1F"
        dark.text_color = "#FFFFFF"
        self.ed.apply_settings(dark)
        pump(50)
        self.assertEqual(self._fmt_at(10).foreground().color().name().upper(), "#FF6B6B")  # 自定义色不随背景变

        self.ed.set_cue_color("auto")
        self.assertEqual(self._fmt_at(10).foreground().color().name().upper(), CUE_COLOR_DARK_BG)

    def test_cue_toggle_bold_underline_and_clear(self):
        self._select(10, 13)
        self.ed.mark_cue_selection()

        self.assertTrue(self.ed.toggle_cue_bold())
        self.assertEqual(self.ed.get_cue_spans(), [CueSpan(1, 2, 5, False, True, "auto")])
        self.assertEqual(int(self._fmt_at(10).fontWeight()), int(QFont.Normal))
        self.assertTrue(self._fmt_at(10).fontUnderline())

        self.assertTrue(self.ed.toggle_cue_underline())
        self.assertEqual(self.ed.get_cue_spans(), [CueSpan(1, 2, 5, False, False, "auto")])

        self.assertTrue(self.ed.toggle_cue_underline())
        self.assertEqual(self.ed.get_cue_spans(), [CueSpan(1, 2, 5, False, True, "auto")])

        self.assertTrue(self.ed.clear_cue_selection())
        self.assertEqual(self.ed.get_cue_spans(), [])
        plain = self._fmt_at(10)
        self.assertEqual(int(plain.fontWeight()), int(QFont.Normal))
        self.assertFalse(plain.fontUnderline())
        self.assertFalse(bool(plain.property(CUE_PROPERTY_ID)))

        # 普通文字直接加粗：标记为仅加粗的不读提示（无颜色、无下划线）
        self._select(17, 19)
        self.assertTrue(self.ed.toggle_cue_bold())
        self.assertEqual(self.ed.get_cue_spans(), [CueSpan(2, 1, 3, True, False, None)])
        self.assertGreaterEqual(int(self._fmt_at(17).fontWeight()), int(QFont.Bold))

    def test_cue_undo_and_redo_treat_mark_as_a_step(self):
        self._select(10, 13)
        self.ed.mark_cue_selection()
        self.assertEqual(len(self.ed.get_cue_spans()), 1)
        self.ed.setFocus()
        QTest.keyClick(self.ed, Qt.Key_Z, Qt.ControlModifier)
        pump(60)
        self.assertEqual(self.ed.get_cue_spans(), [])
        self.assertEqual(self.ed.toPlainText(), SAMPLE)
        QTest.keyClick(self.ed, Qt.Key_Y, Qt.ControlModifier)
        pump(60)
        self.assertEqual(self.ed.get_cue_spans(), [CueSpan(1, 2, 5, True, True, "auto")])

    def test_set_plain_text_restores_cue_spans_without_undo_step(self):
        spans = [CueSpan(0, 0, 3, True, True, "auto"), CueSpan(2, 4, 7, False, True, "#FF6B6B")]
        self.ed.set_plain_text(SAMPLE, spans)
        self.assertEqual(self.ed.get_cue_spans(), spans)
        self.assertFalse(self.ed.document().isUndoAvailable())
        # 重新灌入普通文本（如导入）时标记应全部清除
        self.ed.set_plain_text(SAMPLE)
        self.assertEqual(self.ed.get_cue_spans(), [])

    def test_cue_multi_paragraph_selection_excludes_newlines(self):
        self._select(5, 10)  # 第一段末尾 2 字 + 换行 + 第二段开头 2 字
        self.assertTrue(self.ed.mark_cue_selection())
        self.assertEqual(
            self.ed.get_cue_spans(),
            [CueSpan(0, 5, 7, True, True, "auto"), CueSpan(1, 0, 2, True, True, "auto")],
        )
        self.assertEqual(self.ed.toPlainText(), SAMPLE)

    def _fmt_at(self, position: int):
        cur = QTextCursor(self.ed.document())
        cur.setPosition(position)
        cur.setPosition(position + 1, QTextCursor.KeepAnchor)
        return cur.charFormat()

    def test_markdown_highlight_keeps_original_text_and_cue_spans(self):
        md = "# 直播开场 **提示词**\n用 `Ctrl+C` 复制"
        spans = [CueSpan(0, 2, 4, True, True, "#FF6B6B")]
        self.ed.set_plain_text(md, spans)
        pump(60)
        self.assertEqual(self.ed.toPlainText(), md)
        self.assertEqual(self.ed.get_cue_spans(), spans)
        doc = self.ed.document()
        p0 = doc.findBlockByNumber(0).position()
        p1 = doc.findBlockByNumber(1).position()
        self.assertEqual(self._fmt_at(p0 + 2).foreground().color().name().upper(), "#FF6B6B")
        self.assertGreater(self._fmt_at(p0 + 2).font().pixelSize(), self.s.font_size)
        self.assertTrue(self._fmt_at(p1 + md.split("\n")[1].index("Ctrl+C")).fontFamilies()[0] == "Consolas")
        self.assertFalse(doc.isUndoAvailable())

    def test_markdown_settings_change_reapplies_and_keeps_cue_color(self):
        md = "# 标题 **重点**"
        self.ed.set_plain_text(md, [CueSpan(0, 2, 4, True, True, CUE_COLOR_AUTO)])
        s = self.s.copy()
        s.font_size = 30
        s.bg_color = "#F4F1EA"
        s.text_color = "#1A1A1A"
        self.ed.apply_settings(s)
        pump(60)
        self.assertEqual(self.ed.toPlainText(), md)
        self.assertEqual(self.ed.get_cue_spans(), [CueSpan(0, 2, 4, True, True, CUE_COLOR_AUTO)])
        self.assertEqual(self._fmt_at(2).foreground().color().name().upper(), CUE_COLOR_LIGHT_BG)
        self.assertGreater(self._fmt_at(2).font().pixelSize(), 30)


if __name__ == "__main__":
    unittest.main()
