# -*- coding: utf-8 -*-
"""不读提示标记（Cue Mark）纯数据逻辑单元测试。"""
import json
import unittest

from core.cue_marks import (
    CUE_COLOR_AUTO,
    CUE_COLOR_DARK_BG,
    CUE_COLOR_LIGHT_BG,
    CueSpan,
    dump_cue_spans,
    normalize_cue_color,
    normalize_cue_spans,
    parse_cue_spans,
    resolve_cue_color,
)


class TestCueMarks(unittest.TestCase):
    def test_auto_color_adapts_to_background_luminance(self):
        self.assertEqual(resolve_cue_color(CUE_COLOR_AUTO, "#1F1F1F"), CUE_COLOR_DARK_BG)
        self.assertEqual(resolve_cue_color(CUE_COLOR_AUTO, "#000000"), CUE_COLOR_DARK_BG)
        self.assertEqual(resolve_cue_color(CUE_COLOR_AUTO, "#F4F1EA"), CUE_COLOR_LIGHT_BG)
        self.assertEqual(resolve_cue_color("#ff6b6b", "#000000"), "#FF6B6B")
        self.assertIsNone(resolve_cue_color(None, "#000000"))
        self.assertIsNone(resolve_cue_color("not-a-color", "#000000"))
        self.assertEqual(normalize_cue_color(" AUTO "), CUE_COLOR_AUTO)
        self.assertIsNone(normalize_cue_color(123))

    def test_dump_and_parse_roundtrip_merges_adjacent(self):
        spans = [
            CueSpan(1, 0, 3, True, True, CUE_COLOR_AUTO),
            CueSpan(1, 3, 5, True, True, CUE_COLOR_AUTO),
            CueSpan(1, 5, 6, False, False, None),  # 无任何样式，应丢弃
        ]
        dumped = dump_cue_spans(spans)
        data = json.loads(dumped)
        self.assertEqual(data["version"], 1)
        self.assertEqual(len(data["spans"]), 1)
        parsed = parse_cue_spans(dumped)
        self.assertEqual(parsed, [CueSpan(1, 0, 5, True, True, CUE_COLOR_AUTO)])

    def test_parse_tolerates_corruption_and_invalid_items(self):
        self.assertEqual(parse_cue_spans(""), [])
        self.assertEqual(parse_cue_spans("{not json"), [])
        self.assertEqual(parse_cue_spans("[]"), [])
        raw = json.dumps({
            "version": 99,
            "spans": [
                {"para": 0, "start": 0, "end": 2, "bold": True, "underline": False, "color": "nope"},
                {"para": -1, "start": 0, "end": 2, "bold": True},
                {"para": 0, "start": 3, "end": 2, "bold": True},
                {"para": True, "start": 0, "end": 1, "bold": True},
                "bad",
                {"para": 0, "start": 0, "end": 1},  # 无样式
            ],
        })
        self.assertEqual(parse_cue_spans(raw), [CueSpan(0, 0, 2, True, False, None)])

    def test_parse_accepts_bare_list(self):
        raw = json.dumps([
            {"para": 0, "start": 0, "end": 2, "bold": True, "color": "#ff6b6b"},
            {"para": 0, "start": 0, "end": 2, "bold": True},  # 重叠且不同样式：保留两者
        ])
        parsed = parse_cue_spans(raw)
        self.assertEqual(len(parsed), 2)
        self.assertEqual(parsed[0].color, "#FF6B6B")

    def test_normalize_clamps_out_of_range_and_merges(self):
        paragraphs = ["abcdef", "xy"]
        spans = [
            CueSpan(0, -2, 4, True, False, CUE_COLOR_AUTO),
            CueSpan(0, 4, 99, True, False, CUE_COLOR_AUTO),
            CueSpan(1, 1, 1, True, False, None),
            CueSpan(5, 0, 1, True, False, None),
            CueSpan(1, 0, 2, False, True, "#ff6b6b"),
        ]
        self.assertEqual(
            normalize_cue_spans(spans, paragraphs),
            [
                CueSpan(0, 0, 6, True, False, CUE_COLOR_AUTO),
                CueSpan(1, 0, 2, False, True, "#FF6B6B"),
            ],
        )


if __name__ == "__main__":
    unittest.main()
