# -*- coding: utf-8 -*-
"""文档处理单元测试：段落解析、编码探测、Markdown 转换、导入。"""
import tempfile
import unittest
from pathlib import Path

from core.document_manager import (
    DocumentError,
    DocumentManager,
    count_chars,
    decode_bytes,
    markdown_to_text,
    parse_paragraphs,
    read_text_file,
)
from core.config_manager import ConfigManager


class TestParagraphs(unittest.TestCase):
    def test_spec_example(self):
        text = (
            "大家好，欢迎来到今天的课程。\n\n"
            "今天我们主要讲三个内容。\n\n"
            "第一个内容是如何使用 WorkBuddy。\n\n"
            "第二个内容是如何配合 Codex 完成开发。"
        )
        paras = parse_paragraphs(text)
        self.assertEqual(len(paras), 4)
        self.assertEqual(paras[0], "大家好，欢迎来到今天的课程。")
        self.assertEqual(paras[3], "第二个内容是如何配合 Codex 完成开发。")

    def test_multiple_blank_lines_collapsed(self):
        text = "A\n\n\n\nB\r\n\r\nC\rD\n   \n\t\nE"
        self.assertEqual(parse_paragraphs(text), ["A", "B", "C", "D", "E"])

    def test_single_newline_is_new_paragraph_and_strip(self):
        self.assertEqual(parse_paragraphs("  第一段  \n第二段\u3000\n"), ["第一段", "第二段"])

    def test_empty(self):
        self.assertEqual(parse_paragraphs(""), [])
        self.assertEqual(parse_paragraphs("\n\n \n"), [])

    def test_count_chars(self):
        self.assertEqual(count_chars("你好 世界\nabc"), 7)


class TestEncoding(unittest.TestCase):
    def test_decode_variants(self):
        sample = "中文测试 English 123"
        for raw in (sample.encode("utf-8"), b"\xef\xbb\xbf" + sample.encode("utf-8"),
                    sample.encode("gb18030"), b"\xff\xfe" + sample.encode("utf-16-le")):
            self.assertEqual(decode_bytes(raw), sample)

    def test_read_text_file(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "a.txt"
            p.write_bytes("第一行\r\n第二行".encode("gb18030"))
            self.assertEqual(read_text_file(p), "第一行\n第二行")
            with self.assertRaises(DocumentError):
                read_text_file(Path(td) / "missing.txt")
            binary = Path(td) / "bin.txt"
            binary.write_bytes(b"\x00\x01\x02PNG\x00")
            with self.assertRaises(DocumentError):
                read_text_file(binary)


class TestMarkdown(unittest.TestCase):
    def test_common_syntax(self):
        md = (
            "---\ntitle: 测试\n---\n"
            "# 一级标题\n\n"
            "这是 **加粗** 和 *斜体* 以及 `行内代码` 和 ~~删除线~~。\n\n"
            "## 二级标题\n"
            "- 第一项\n"
            "* 第二项\n"
            "- [x] 已完成\n"
            "- [ ] 未完成\n"
            "1. 有序一\n2) 有序二\n"
            "> 引用内容\n\n"
            "---\n\n"
            "查看 [WorkBuddy 官网](https://example.com) 或 ![图片描述](x.png)。\n\n"
            "```python\nprint('hello')\n```\n\n"
            "| 列一 | 列二 |\n| --- | --- |\n| 值一 | 值二 |\n"
        )
        text = markdown_to_text(md)
        paras = parse_paragraphs(text)
        self.assertIn("一级标题", paras)
        self.assertIn("这是 加粗 和 斜体 以及 行内代码 和 删除线。", paras)
        self.assertIn("二级标题", paras)
        self.assertIn("· 第一项", paras)
        self.assertIn("· 第二项", paras)
        self.assertIn("☑ 已完成", paras)
        self.assertIn("☐ 未完成", paras)
        self.assertIn("1. 有序一", paras)
        self.assertIn("2. 有序二", paras)
        self.assertIn("引用内容", paras)
        self.assertIn("查看 WorkBuddy 官网 或 。", paras)
        self.assertIn("print('hello')", paras)
        self.assertIn("列一 列二", paras)
        self.assertIn("值一 值二", paras)
        self.assertNotIn("title: 测试", paras)
        self.assertNotIn("---", text)
        self.assertNotIn("**", text)
        self.assertNotIn("https://example.com", text)

    def test_snake_case_and_math_not_eaten(self):
        md = "变量 user_name 和 max_value_count 保持原样。\n2 * 3 * 4 等于 24。\n当 a<b 且 c>d 时。"
        text = markdown_to_text(md)
        self.assertIn("user_name", text)
        self.assertIn("max_value_count", text)
        self.assertIn("当 a<b 且 c>d 时。", text)

    def test_html_tags_removed_but_not_plain_less_than(self):
        md = "<b>粗体</b> 与 <a href='x'>链接</a>\n1 < 2 且 3 > 2"
        text = markdown_to_text(md)
        self.assertIn("粗体 与 链接", text)
        self.assertIn("1 < 2 且 3 > 2", text)

    def test_paragraph_structure_preserved(self):
        md = "# 标题\n\n第一段。\n\n\n第二段。\n- 第三段"
        self.assertEqual(markdown_to_text(md), "标题\n第一段。\n第二段。\n· 第三段")


class TestDocumentManager(unittest.TestCase):
    def test_load_txt_and_md(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            txt = tmp / "稿子.TXT"
            txt.write_text("第一段\r\n\r\n第二段", encoding="utf-8", newline="")
            md = tmp / "稿子.md"
            md.write_text("# 标题\n\n**正文**第一段。", encoding="utf-8")
            cm = ConfigManager(tmp / "cfg")
            dm = DocumentManager(cm)
            self.assertEqual(dm.load(txt), "第一段\n\n第二段")
            self.assertEqual(dm.current_path, str(txt))
            self.assertEqual(dm.load(md), "标题\n正文第一段。")
            self.assertEqual(dm.current_path, str(md))
            self.assertTrue(dm.save_draft("草稿内容"))
            self.assertEqual(dm.load_draft(), "草稿内容")

            with self.assertRaises(DocumentError):
                dm.load(tmp / "不存在.txt")

    def test_missing_file_message(self):
        dm = DocumentManager(None)
        self.assertEqual(dm.load_draft(), "")
        self.assertFalse(dm.save_draft("x"))


if __name__ == "__main__":
    unittest.main()
