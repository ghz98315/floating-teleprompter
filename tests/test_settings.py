# -*- coding: utf-8 -*-
"""配置数据结构单元测试。"""
import unittest

from app.settings import (
    CONFIG_VERSION,
    DEFAULT_BG_COLOR,
    DEFAULT_FONT_FAMILY,
    DEFAULT_HOTKEYS,
    DEFAULT_TEXT_COLOR,
    FONT_SIZE_MAX,
    FONT_SIZE_MIN,
    LETTER_SPACING_MAX,
    LETTER_SPACING_MIN,
    LINE_SPACING_MAX,
    LINE_SPACING_MIN,
    MAX_RECENT_FILES,
    OPACITY_MAX,
    OPACITY_MIN,
    PARAGRAPH_MAX,
    PARAGRAPH_MIN,
    SPEED_FINE_MAX,
    SPEED_MAX,
    SPEED_MIN,
    Settings,
    clamp_speed,
    push_recent_file,
    speed_step_delta,
)


class TestSettings(unittest.TestCase):
    def test_defaults_match_spec(self):
        s = Settings.defaults()
        self.assertEqual(s.font_family, "Microsoft YaHei")
        self.assertEqual(s.font_size, 24)
        self.assertAlmostEqual(s.line_spacing, 1.6)
        self.assertAlmostEqual(s.paragraph_spacing, 0.6)
        self.assertAlmostEqual(s.letter_spacing, 0.0)
        self.assertAlmostEqual(s.bg_opacity, 0.85)
        self.assertEqual(s.bg_color, DEFAULT_BG_COLOR)
        self.assertEqual(s.text_color, DEFAULT_TEXT_COLOR)
        self.assertTrue(s.always_on_top)
        self.assertEqual(s.scroll_mode, "manual")
        self.assertEqual(s.auto_scroll_speed, 40)
        self.assertEqual(s.hotkeys, DEFAULT_HOTKEYS)
        self.assertEqual((s.hotkeys["toggle_auto"], s.hotkeys["scroll_top"], s.hotkeys["toggle_window"]),
                         ("F8", "F9", "F10"))
        self.assertEqual((s.hotkeys["font_inc"], s.hotkeys["font_dec"]), ("Ctrl+Up", "Ctrl+Down"))
        self.assertEqual(s.hotkeys["toggle_click_through"], "F7")
        self.assertEqual(s.hotkeys["toggle_click_through"], DEFAULT_HOTKEYS["toggle_click_through"])
        # 第二阶段语音配置默认值
        self.assertEqual(s.speech_model, "base")
        self.assertEqual(s.speech_device, "cpu")
        self.assertFalse(s.exclude_from_capture)
        self.assertIsNone(s.float_x)

    def test_speech_and_capture_fields_validation(self):
        s = Settings.from_dict({"speech_model": "small", "speech_device": "auto", "exclude_from_capture": True})
        self.assertEqual((s.speech_model, s.speech_device, s.exclude_from_capture), ("small", "auto", True))
        for model in ("tiny", "base", "small", "medium"):
            self.assertEqual(Settings.from_dict({"speech_model": model}).speech_model, model)
        bad = Settings.from_dict({"speech_model": "huge", "speech_device": "gpu", "exclude_from_capture": "yes"})
        self.assertEqual((bad.speech_model, bad.speech_device, bad.exclude_from_capture), ("base", "cpu", False))
        self.assertEqual(Settings.from_dict({"speech_model": None}).speech_model, "base")
        self.assertEqual(Settings.from_dict({"speech_device": 1}).speech_device, "cpu")
        # 快捷键：可清空，缺失回退默认
        hk = Settings.from_dict({"hotkeys": {"toggle_click_through": "Ctrl+Alt+P"}})
        self.assertEqual(hk.hotkeys["toggle_click_through"], "Ctrl+Alt+P")
        self.assertEqual(hk.hotkeys["toggle_auto"], "F8")
        self.assertEqual(Settings.from_dict({"hotkeys": {"toggle_click_through": ""}}).hotkeys["toggle_click_through"], "")
        # 序列化往返包含新字段
        rt = Settings.from_dict(s.to_dict())
        self.assertEqual(rt.speech_model, "small")
        self.assertEqual(rt.speech_device, "auto")
        self.assertTrue(rt.exclude_from_capture)

    def test_clamps_out_of_range(self):
        s = Settings.from_dict({
            "font_size": 999,
            "line_spacing": 0.1,
            "paragraph_spacing": 9,
            "bg_opacity": 3.0,
            "auto_scroll_speed": 9999,
            "float_width": 10,
            "float_height": 99999,
            "font_family": "   ",
        })
        self.assertEqual(s.font_size, FONT_SIZE_MAX)
        self.assertEqual(s.line_spacing, LINE_SPACING_MIN)
        self.assertEqual(s.paragraph_spacing, PARAGRAPH_MAX)
        self.assertEqual(s.bg_opacity, OPACITY_MAX)
        self.assertEqual(s.auto_scroll_speed, SPEED_MAX)
        self.assertEqual(s.float_width, 280)
        self.assertEqual(s.float_height, 4000)
        self.assertEqual(s.font_family, DEFAULT_FONT_FAMILY)

        s2 = Settings.from_dict({
            "font_size": -5,
            "line_spacing": 99,
            "paragraph_spacing": 0,
            "bg_opacity": -1,
            "auto_scroll_speed": 0,
        })
        self.assertEqual(s2.font_size, FONT_SIZE_MIN)
        self.assertEqual(s2.line_spacing, LINE_SPACING_MAX)
        self.assertEqual(s2.paragraph_spacing, PARAGRAPH_MIN)
        self.assertEqual(s2.bg_opacity, OPACITY_MIN)
        self.assertEqual(s2.auto_scroll_speed, SPEED_MIN)
        self.assertEqual(SPEED_MIN, 1)
        self.assertEqual(Settings.from_dict({"auto_scroll_speed": 1}).auto_scroll_speed, 1)

    def test_speed_clamp_and_step_helpers(self):
        # 1–10 保持任意整数；10 以上对齐到 5 的倍数（默认 40 等保持不变）
        for raw, expected in ((0, 1), (1, 1), (7, 7), (10, 10), (11, 10), (12, 10),
                              (13, 15), (40, 40), (55, 55), (300, 200)):
            self.assertEqual(clamp_speed(raw), expected, msg=f"clamp_speed({raw})")
        # 低速细调 ±1，高速粗调 ±5
        self.assertEqual(speed_step_delta(1, 1), 1)
        self.assertEqual(speed_step_delta(8, -1), -1)
        self.assertEqual(speed_step_delta(SPEED_FINE_MAX, -1), -1)
        self.assertEqual(speed_step_delta(SPEED_FINE_MAX, 1), 5)
        self.assertEqual(speed_step_delta(15, -1), -5)
        self.assertEqual(speed_step_delta(40, 1), 5)

    def test_invalid_types_fall_back(self):
        s = Settings.from_dict({
            "font_size": "大号",
            "line_spacing": True,
            "paragraph_spacing": None,
            "bg_opacity": "0.5",
            "bg_color": "red",
            "text_color": "#12345",
            "float_x": "100",
            "float_y": 1.5,
            "always_on_top": "yes",
            "scroll_mode": "turbo",
            "hotkeys": ["F8"],
            "float_width": False,
        })
        self.assertEqual(s.font_size, 24)
        self.assertAlmostEqual(s.line_spacing, 1.6)
        self.assertAlmostEqual(s.paragraph_spacing, 0.6)
        self.assertAlmostEqual(s.letter_spacing, 0.0)
        self.assertAlmostEqual(s.bg_opacity, 0.85)
        self.assertEqual(s.bg_color, DEFAULT_BG_COLOR)
        self.assertEqual(s.text_color, DEFAULT_TEXT_COLOR)
        self.assertIsNone(s.float_x)
        self.assertIsNone(s.float_y)
        self.assertTrue(s.always_on_top)
        self.assertEqual(s.scroll_mode, "manual")
        self.assertEqual(s.hotkeys, DEFAULT_HOTKEYS)
        self.assertEqual(s.float_width, 640)

    def test_hotkeys_partial_and_cleared(self):
        s = Settings.from_dict({"hotkeys": {"toggle_auto": "F6", "scroll_top": "", "font_inc": "ctrl+shift+f"}})
        self.assertEqual(s.hotkeys["toggle_auto"], "F6")
        self.assertEqual(s.hotkeys["scroll_top"], "")
        self.assertEqual(s.hotkeys["font_inc"], "ctrl+shift+f")
        self.assertEqual(s.hotkeys["toggle_window"], "F10")  # 缺失项回退默认
        self.assertNotIn("unknown", s.hotkeys)

    def test_float_position_valid_and_normalized(self):
        s = Settings.from_dict({"float_x": 120, "float_y": 240, "bg_color": "#abcdef", "text_color": "#00ff00",
                                "line_spacing": 1.666, "scroll_mode": "auto", "auto_scroll_speed": 120})
        self.assertEqual((s.float_x, s.float_y), (120, 240))
        self.assertEqual(s.bg_color, "#ABCDEF")
        self.assertAlmostEqual(s.line_spacing, 1.67)
        self.assertEqual(s.scroll_mode, "auto")
        self.assertEqual(s.auto_scroll_speed, 120)

        s2 = Settings.from_dict({"float_x": True, "float_y": False})
        self.assertIsNone(s2.float_x)
        self.assertIsNone(s2.float_y)
        s3 = Settings.from_dict({"float_x": 10**9, "float_y": -(10**9)})
        self.assertEqual((s3.float_x, s3.float_y), (100000, -100000))

    def test_roundtrip(self):
        s = Settings.from_dict({"font_family": "SimSun", "font_size": 30, "line_spacing": 2.0,
                                "paragraph_spacing": 1.2, "letter_spacing": 1.5,
                                "bg_color": "#F4F1EA", "text_color": "#1A1A1A",
                                "float_x": 10, "float_y": 20, "float_width": 700, "float_height": 500,
                                "always_on_top": False, "hotkeys": {"toggle_auto": "F7"}, "scroll_mode": "auto"})
        again = Settings.from_dict(s.to_dict())
        self.assertEqual(s, again)
        # from_dict 非字典输入
        self.assertEqual(Settings.from_dict([1, 2]), Settings.defaults())
        self.assertEqual(Settings.from_dict(None), Settings.defaults())

    def test_v1_paragraph_spacing_migrated(self):
        # v1 的整数档 1/2/3 按 0.6 折算为倍行高
        for old, new in ((1, 0.6), (2, 1.2), (3, 1.8)):
            s = Settings.from_dict({"config_version": 1, "paragraph_spacing": old})
            self.assertAlmostEqual(s.paragraph_spacing, new)
            self.assertEqual(s.config_version, CONFIG_VERSION)
        # 缺失版本号的历史配置同样迁移；v2 配置原样保留
        self.assertAlmostEqual(Settings.from_dict({"paragraph_spacing": 1}).paragraph_spacing, 0.6)
        self.assertAlmostEqual(Settings.from_dict({"config_version": 2, "paragraph_spacing": 0.3}).paragraph_spacing, 0.3)

    def test_letter_spacing_clamps_and_rounds(self):
        s = Settings.from_dict({"letter_spacing": 99})
        self.assertAlmostEqual(s.letter_spacing, LETTER_SPACING_MAX)
        s2 = Settings.from_dict({"letter_spacing": -99})
        self.assertAlmostEqual(s2.letter_spacing, LETTER_SPACING_MIN)
        s3 = Settings.from_dict({"letter_spacing": 1.26})
        self.assertAlmostEqual(s3.letter_spacing, 1.3)
        self.assertAlmostEqual(Settings.from_dict({"letter_spacing": None}).letter_spacing, 0.0)

    def test_copy_is_independent(self):
        s = Settings.defaults()
        c = s.copy()
        c.hotkeys["toggle_auto"] = "F7"
        c.font_size = 40
        self.assertEqual(s.hotkeys["toggle_auto"], "F8")
        self.assertEqual(s.font_size, 24)

    # ---------- v0.7.0：最近导入文件列表与活动草稿 ----------
    def test_recent_files_migrated_from_legacy_recent_file(self):
        # v3 配置只有 recent_file：自动升级为列表并保持镜像一致
        s = Settings.from_dict({"config_version": 3, "recent_file": r"D:\稿子\课程 01.txt"})
        self.assertEqual(s.recent_files, [r"D:\稿子\课程 01.txt"])
        self.assertEqual(s.recent_file, r"D:\稿子\课程 01.txt")
        self.assertEqual(s.config_version, CONFIG_VERSION)
        self.assertEqual(CONFIG_VERSION, 4)

    def test_recent_files_dedupe_cap_and_mirror(self):
        s = Settings.defaults()
        for i in range(15):
            push_recent_file(s, rf"D:\稿子\{i}.txt")
        self.assertEqual(len(s.recent_files), MAX_RECENT_FILES)
        self.assertEqual(s.recent_files[0], r"D:\稿子\14.txt")
        self.assertEqual(s.recent_file, r"D:\稿子\14.txt")
        # 再次导入已存在文件：置顶去重
        push_recent_file(s, r"D:\稿子\5.txt")
        self.assertEqual(s.recent_files[0], r"D:\稿子\5.txt")
        self.assertEqual(len(s.recent_files), MAX_RECENT_FILES)
        self.assertEqual(s.recent_files.count(r"D:\稿子\5.txt"), 1)
        # 空路径忽略
        push_recent_file(s, "   ")
        push_recent_file(s, None)  # type: ignore[arg-type]
        self.assertEqual(s.recent_files[0], r"D:\稿子\5.txt")
        # 容错：非法列表项/重复项/超长被清洗；recent_file 镜像首项
        s2 = Settings.from_dict({"recent_files": [1, "", "  ", "a.txt", "a.txt", None, "b.txt"],
                                 "recent_file": "stale.txt"})
        self.assertEqual(s2.recent_files, ["a.txt", "b.txt"])
        self.assertEqual(s2.recent_file, "a.txt")
        # 非列表回退旧字段
        s3 = Settings.from_dict({"recent_files": "not-a-list", "recent_file": "only.txt"})
        self.assertEqual(s3.recent_files, ["only.txt"])

    def test_active_draft_id_normalized(self):
        self.assertEqual(Settings.from_dict({"active_draft_id": "  20261231-154000-abc123  "}).active_draft_id,
                         "20261231-154000-abc123")
        self.assertEqual(Settings.from_dict({"active_draft_id": 123}).active_draft_id, "")
        self.assertEqual(Settings.defaults().active_draft_id, "")


if __name__ == "__main__":
    unittest.main()
