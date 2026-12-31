# -*- coding: utf-8 -*-
"""配置存储单元测试：原子写、损坏恢复、草稿。"""
import json
import os
import tempfile
import unittest
from pathlib import Path

from app.settings import DEFAULT_BG_COLOR, Settings
from core.config_manager import ConfigManager
from core.cue_marks import CueSpan


class TestConfigManager(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tp_cfg_")
        self.dir = Path(self.tmp.name)
        self.cm = ConfigManager(self.dir)

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_file_returns_defaults(self):
        self.assertEqual(self.cm.load(), Settings.defaults())

    def test_save_load_roundtrip(self):
        s = Settings.defaults()
        s.font_family = "SimHei"
        s.font_size = 36
        s.line_spacing = 2.1
        s.paragraph_spacing = 1.2
        s.letter_spacing = 1.5
        s.bg_opacity = 0.6
        s.bg_color = "#101010"
        s.text_color = "#FFEE00"
        s.float_x, s.float_y = 300, 200
        s.float_width, s.float_height = 720, 520
        s.always_on_top = False
        s.recent_file = r"D:\逐字稿\课程 01.txt"
        s.recent_files = [r"D:\逐字稿\课程 01.txt"]
        s.scroll_mode = "auto"
        s.auto_scroll_speed = 88
        s.hotkeys["toggle_auto"] = "F6"
        self.assertTrue(self.cm.save(s))
        loaded = self.cm.load()
        self.assertEqual(loaded, s)
        self.assertTrue(self.cm.settings_path.exists())
        # 再次保存覆盖旧文件且不残留临时文件
        s.font_size = 28
        self.assertTrue(self.cm.save(s))
        self.assertEqual(self.cm.load().font_size, 28)
        leftovers = [p.name for p in self.dir.iterdir() if p.name.endswith(".tmp")]
        self.assertEqual(leftovers, [])

    def test_corrupt_json_recovers_defaults_and_backs_up(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        bad = '{"font_size": 30, "font_family": '
        self.cm.settings_path.write_text(bad, encoding="utf-8")
        loaded = self.cm.load()
        self.assertEqual(loaded, Settings.defaults())
        backup = self.cm.backup_path()
        self.assertIsNotNone(backup)
        self.assertEqual(backup.read_text(encoding="utf-8"), bad)
        self.assertFalse(self.cm.settings_path.exists())
        # 恢复后仍可正常保存
        self.assertTrue(self.cm.save(loaded))

    def test_non_dict_json_recovers(self):
        self.cm.settings_path.write_text("[1, 2, 3]", encoding="utf-8")
        self.assertEqual(self.cm.load(), Settings.defaults())
        self.assertIsNotNone(self.cm.backup_path())

    def test_partial_json_fills_defaults(self):
        self.cm.settings_path.write_text(json.dumps({"font_size": 30, "bg_color": "bad"}), encoding="utf-8")
        loaded = self.cm.load()
        self.assertEqual(loaded.font_size, 30)
        self.assertEqual(loaded.bg_color, DEFAULT_BG_COLOR)
        self.assertEqual(loaded.line_spacing, 1.6)
        self.assertIsNone(self.cm.backup_path())

    def test_empty_file_is_corrupt(self):
        self.cm.settings_path.write_text("", encoding="utf-8")
        self.assertEqual(self.cm.load(), Settings.defaults())
        self.assertIsNotNone(self.cm.backup_path())

    def test_draft_roundtrip_and_normalization(self):
        self.assertEqual(self.cm.load_draft(), "")
        self.assertTrue(self.cm.save_draft("第一段\r\n第二段\r第三段"))
        self.assertEqual(self.cm.load_draft(), "第一段\n第二段\n第三段")
        # 空草稿覆盖
        self.assertTrue(self.cm.save_draft(""))
        self.assertEqual(self.cm.load_draft(), "")

    def test_draft_marks_roundtrip_and_corrupt_resilience(self):
        self.assertEqual(self.cm.load_draft_marks(), [])
        spans = [
            CueSpan(1, 0, 5, True, True, "auto"),
            CueSpan(2, 1, 3, False, True, "#FF6B6B"),
        ]
        self.assertTrue(self.cm.save_draft_marks(spans))
        self.assertTrue(self.cm.draft_marks_path.exists())
        self.assertEqual(self.cm.load_draft_marks(), spans)
        # 保存不重建草稿文本本身
        self.assertTrue(self.cm.save_draft("原始草稿"))
        self.assertEqual(self.cm.load_draft(), "原始草稿")
        # 标记文件损坏时安全回退为空，不影响文本与设置
        self.cm.draft_marks_path.write_text("{broken", encoding="utf-8")
        self.assertEqual(self.cm.load_draft_marks(), [])
        self.assertEqual(self.cm.load_draft(), "原始草稿")
        # 空列表保存与覆盖
        self.assertTrue(self.cm.save_draft_marks([]))
        self.assertEqual(self.cm.load_draft_marks(), [])

    def test_save_failure_returns_false(self):
        blocker = self.dir / "not_a_dir"
        blocker.write_text("x", encoding="utf-8")
        cm = ConfigManager(blocker)
        self.assertFalse(cm.save(Settings.defaults()))
        self.assertEqual(cm.load(), Settings.defaults())
        self.assertFalse(cm.save_draft("abc"))
        self.assertEqual(cm.load_draft(), "")
        self.assertFalse(cm.save_draft_marks([CueSpan(0, 0, 1, True, False, None)]))
        self.assertEqual(cm.load_draft_marks(), [])


if __name__ == "__main__":
    unittest.main()
