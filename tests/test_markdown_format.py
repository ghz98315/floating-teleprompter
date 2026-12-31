# -*- coding: utf-8 -*-
"""Markdown 原文高亮样式解析单元测试（纯数据，不依赖 Qt）。"""
import unittest

from core.document_manager import parse_paragraphs
from core.markdown_format import has_markdown_formatting, parse_markdown_spans


def _style_at(spans, para: int, index: int):
    for sp in spans:
        if sp.para == para and sp.start <= index < sp.end:
            return sp
    return None


class TestMarkdownFormat(unittest.TestCase):
    def test_plain_text_has_no_spans(self):
        text = "大家好，欢迎来到直播间。\n20:00 上链接\n今天讲三个挑选技巧。"
        self.assertEqual(parse_markdown_spans(text), [])
        self.assertFalse(has_markdown_formatting(text))

    def test_heading_and_bold_keep_markers_as_marker_spans(self):
        text = "## 直播开场 **提示词**"
        spans = parse_markdown_spans(text)
        self.assertTrue(has_markdown_formatting(text))
        # 原文不改动
        self.assertEqual(parse_paragraphs(text), [text])
        self.assertGreaterEqual(len(spans), 4)
        # "## " 标记：heading=2 + marker
        self.assertEqual((spans[0].start, spans[0].end), (0, 3))
        self.assertTrue(spans[0].marker)
        self.assertEqual(spans[0].heading, 2)
        # "直播开场 " 标题正文：heading=2 + bold
        self.assertEqual((spans[1].start, spans[1].end), (3, 8))
        self.assertTrue(spans[1].bold)
        self.assertFalse(spans[1].marker)
        # "**" 标记为 marker，中间 "提示词" 为 bold 而非 marker
        self.assertEqual((spans[2].start, spans[2].end), (8, 10))
        self.assertTrue(spans[2].marker)
        self.assertEqual((spans[3].start, spans[3].end), (10, 13))
        self.assertTrue(spans[3].bold and not spans[3].marker)

    def test_inline_italic_strike_code_link(self):
        text = "请读 *重点* 与 ~~跳过~~，用 `Ctrl+C` 看 [说明](https://example.com)"
        spans = parse_markdown_spans(text)
        body = parse_paragraphs(text)[0]
        self._assert_span(spans, body.index("重点"), italic=True)
        self._assert_span(spans, body.index("跳过"), strike=True)
        self._assert_span(spans, body.index("Ctrl+C"), code=True)
        self._assert_span(spans, body.index("说明"), link=True, underline=True)
        self.assertIsNotNone(_style_at(spans, 0, body.index("https")))  # URL 作为 marker 淡化

    def test_block_quote_list_and_fenced_code(self):
        text = "> 口播提醒\n\n- 第一点\n\n```python\nprint('hi')\n```"
        spans = parse_markdown_spans(text)
        self.assertEqual(len(parse_paragraphs(text)), 5)
        self.assertTrue(_style_at(spans, 0, 2).quote)
        self.assertTrue(_style_at(spans, 0, 0).marker)
        self.assertTrue(_style_at(spans, 1, 0).marker)
        self.assertTrue(_style_at(spans, 1, 2).list_item)
        self.assertTrue(_style_at(spans, 2, 0).marker)  # ```python
        self.assertTrue(_style_at(spans, 3, 0).code)   # print('hi')
        self.assertTrue(_style_at(spans, 4, 0).marker)  # ```

    def test_nested_bold_italic_and_paragraph_offsets(self):
        text = "第一行 **加粗 *斜体* 结束**\n\n第二行 # 话题标签\n---"
        paragraphs = parse_paragraphs(text)
        spans = parse_markdown_spans(text)
        self.assertEqual(len(paragraphs), 3)
        bold = _style_at(spans, 0, paragraphs[0].index("加粗"))
        italic = _style_at(spans, 0, paragraphs[0].index("斜体"))
        self.assertTrue(bold.bold)
        self.assertTrue(italic.bold and italic.italic)
        self.assertIsNone(_style_at(spans, 1, 0))  # 行中 # 不是标题
        self.assertTrue(_style_at(spans, 2, 0).marker)    # 分隔线

    def _assert_span(self, spans, index: int, **flags):
        sp = _style_at(spans, 0, index)
        self.assertIsNotNone(sp, f"index {index} 无样式")
        for key, value in flags.items():
            self.assertEqual(getattr(sp, key), value, f"index {index} 的 {key} 不符")


if __name__ == "__main__":
    unittest.main()
