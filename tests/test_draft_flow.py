# -*- coding: utf-8 -*-
"""草稿管理应用层流程测试：新建 / 切换 / 重命名 / 删除 / 历史版本恢复 / 最近文件 / 重启恢复。"""
import tempfile
import unittest
from pathlib import Path

from PySide6.QtWidgets import QMessageBox

import app.application as app_module
from app.application import TeleprompterApplication
from core.cue_marks import CueSpan
from tests.qt_env import ensure_app, pump


class _FakeMessageBox:
    """单元测试用消息框桩：记录调用并立即返回，避免模态阻塞。"""
    calls = []
    Yes = QMessageBox.Yes
    No = QMessageBox.No

    @staticmethod
    def question(*args, **kwargs):
        _FakeMessageBox.calls.append(("question", args[2] if len(args) > 2 else ""))
        return QMessageBox.Yes

    @staticmethod
    def information(*args, **kwargs):
        _FakeMessageBox.calls.append(("information", args))

    @staticmethod
    def warning(*args, **kwargs):
        _FakeMessageBox.calls.append(("warning", args))


class TestDraftFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ensure_app()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tp_flow_")
        self.dir = Path(self.tmp.name)
        self._orig_mb = app_module.QMessageBox
        app_module.QMessageBox = _FakeMessageBox
        _FakeMessageBox.calls = []
        self.ctrl = TeleprompterApplication(self.app, config_dir=self.dir)
        self.editor = self.ctrl.window.editor

    def tearDown(self):
        try:
            self.ctrl.shutdown()
        finally:
            app_module.QMessageBox = self._orig_mb
            pump(30)
            self.tmp.cleanup()

    def _set_text(self, text, marks=None):
        self.editor.set_plain_text(text, marks or [])
        self.ctrl._save_draft_now()

    def test_new_switch_rename_delete_flow(self):
        ctrl = self.ctrl
        store = ctrl.draft_store
        a_id = ctrl.settings.active_draft_id
        self.assertTrue(a_id)
        self._set_text("A 稿正文\n第二段")
        self.assertEqual(store.read_text(a_id), "A 稿正文\n第二段")

        # 新建草稿：当前草稿非空 → 生成新草稿并清空编辑区
        ctrl.new_draft()
        b_id = ctrl.settings.active_draft_id
        self.assertNotEqual(b_id, a_id)
        self.assertEqual(self.editor.get_text(), "")
        self.assertEqual(len(store.list_drafts()), 2)
        # 空草稿上再次新建：复用，不堆积空草稿
        ctrl.new_draft()
        self.assertEqual(ctrl.settings.active_draft_id, b_id)
        self.assertEqual(len(store.list_drafts()), 2)

        self._set_text("B 稿正文")
        # 切换回 A：编辑区换成 A 稿正文，B 稿已保存
        self.assertTrue(ctrl.switch_draft(a_id))
        self.assertEqual(self.editor.get_text(), "A 稿正文\n第二段")
        self.assertEqual(ctrl.settings.active_draft_id, a_id)
        self.assertEqual(store.read_text(b_id), "B 稿正文")
        # 切换到当前草稿/不存在草稿：拒绝
        self.assertFalse(ctrl.switch_draft(a_id))
        self.assertFalse(ctrl.switch_draft("missing-id"))

        # 重命名
        self.assertTrue(ctrl.rename_draft(a_id, "  开场稿  "))
        self.assertEqual(store.get(a_id).name, "开场稿")
        self.assertIn("开场稿", ctrl.window.drafts_btn.toolTip())
        self.assertFalse(ctrl.rename_draft(a_id, "   "))
        self.assertFalse(ctrl.rename_draft("missing-id", "x"))

        # 删除当前草稿：自动切换到剩余草稿
        self.assertTrue(ctrl.delete_current_draft())
        self.assertNotEqual(ctrl.settings.active_draft_id, a_id)
        self.assertEqual([d.id for d in store.list_drafts()], [b_id])
        self.assertEqual(self.editor.get_text(), "B 稿正文")
        # 只剩一个草稿时删除被拒绝
        self.assertFalse(ctrl.delete_current_draft())
        self.assertEqual(len(store.list_drafts()), 1)

    def test_marks_and_cue_spans_follow_draft_switch(self):
        ctrl = self.ctrl
        store = ctrl.draft_store
        a_id = ctrl.settings.active_draft_id
        marks = [CueSpan(0, 0, 3, True, True, "auto")]
        self._set_text("不读标记正文", marks)
        self.assertEqual(store.read_marks(a_id), marks)
        ctrl.new_draft()
        b_id = ctrl.settings.active_draft_id
        self._set_text("另一份没有标记的稿子")
        self.assertEqual(store.read_marks(b_id), [])
        ctrl.switch_draft(a_id)
        self.assertEqual(self.editor.get_text(), "不读标记正文")
        self.assertEqual(self.editor.get_cue_spans(), marks)

    def test_restore_backup_keeps_current_as_backup(self):
        ctrl = self.ctrl
        store = ctrl.draft_store
        a_id = ctrl.settings.active_draft_id
        self._set_text("第一版正文")
        ctrl._backup_current_draft(force=True)
        self._set_text("第二版正文")
        ctrl._backup_current_draft(force=True)
        backups = store.list_backups(a_id)
        old = next(b for b in backups if store.read_backup(b.path)[0] == "第一版正文")
        self.assertTrue(ctrl.restore_backup(str(old.path)))
        self.assertEqual(self.editor.get_text(), "第一版正文")
        self.assertEqual(store.read_text(a_id), "第一版正文")
        # 恢复前的内容（第二版）已被强制备份，可再次找回
        texts = [store.read_backup(b.path)[0] for b in store.list_backups(a_id)]
        self.assertIn("第二版正文", texts)
        self.assertFalse(ctrl.restore_backup(str(self.dir / "no-such-backup.txt")))

    def test_import_recent_file_and_menu(self):
        ctrl = self.ctrl
        txt = self.dir / "逐字稿.txt"
        txt.write_text("导入的第一段\n导入的第二段", encoding="utf-8")
        md = self.dir / "提纲.md"
        md.write_text("# 标题\n**重点** 内容", encoding="utf-8")
        self.assertTrue(ctrl.import_recent_file(str(txt)))
        self.assertEqual(self.editor.get_text(), "导入的第一段\n导入的第二段")
        self.assertEqual(ctrl.settings.recent_files, [str(txt)])
        self.assertEqual(ctrl.settings.recent_file, str(txt))
        self.assertTrue(ctrl.import_recent_file(str(md)))
        self.assertEqual(ctrl.settings.recent_files, [str(md), str(txt)])
        self.assertEqual(ctrl.settings.recent_file, str(md))
        # 重复导入置顶去重
        self.assertTrue(ctrl.import_recent_file(str(txt)))
        self.assertEqual(ctrl.settings.recent_files, [str(txt), str(md)])
        # 不存在的文件：提示失败且不改动当前文本
        self.assertFalse(ctrl.import_recent_file(str(self.dir / "缺失.txt")))
        self.assertEqual(self.editor.get_text(), "导入的第一段\n导入的第二段")

        # 菜单结构：当前草稿 / 新建 / 重命名 / 删除 / 切换草稿 / 历史版本 / 最近导入文件
        ctrl._rebuild_draft_menu()
        menu = ctrl.window.draft_menu
        actions = menu.actions()
        texts = [a.text() for a in actions if a.text()]
        self.assertIn("新建草稿", texts)
        self.assertIn("重命名当前草稿…", texts)
        self.assertIn("删除当前草稿…", texts)
        self.assertIn("历史版本…", texts)
        self.assertTrue(texts[0].startswith("当前草稿："))
        self.assertFalse(actions[0].isEnabled())
        switch_menu = next(a.menu() for a in actions if a.text() == "切换草稿")
        self.assertEqual([a.text() for a in switch_menu.actions()], ["草稿 1"])
        self.assertTrue(switch_menu.actions()[0].isChecked())
        recent_menu = next(a.menu() for a in actions if a.text() == "最近导入文件")
        self.assertEqual([a.text() for a in recent_menu.actions()], ["逐字稿.txt", "提纲.md"])

    def test_restart_restores_active_draft(self):
        ctrl = self.ctrl
        a_id = ctrl.settings.active_draft_id
        self._set_text("第一份草稿")
        ctrl.new_draft()
        b_id = ctrl.settings.active_draft_id
        self._set_text("第二份草稿（活动）")
        ctrl._save_settings_now()
        ctrl.shutdown()
        pump(50)

        ctrl2 = TeleprompterApplication(self.app, config_dir=self.dir)
        self.ctrl = ctrl2
        try:
            self.assertEqual(ctrl2.settings.active_draft_id, b_id)
            self.assertEqual(ctrl2.window.editor.get_text(), "第二份草稿（活动）")
            self.assertEqual(len(ctrl2.draft_store.list_drafts()), 2)
            # 切换到另一份仍可用
            self.assertTrue(ctrl2.switch_draft(a_id))
            self.assertEqual(ctrl2.window.editor.get_text(), "第一份草稿")
        finally:
            pass

    def test_legacy_draft_txt_migrates_to_first_draft(self):
        # 模拟 v0.6.0 升级：配置目录只有 draft.txt / draft_marks.json，没有 drafts/
        from core.config_manager import ConfigManager

        tmp2 = tempfile.TemporaryDirectory(prefix="tp_flow_legacy_")
        self.addCleanup(tmp2.cleanup)
        d = Path(tmp2.name)
        cm = ConfigManager(d)
        cm.save_draft("旧版草稿正文")
        cm.save_draft_marks([CueSpan(0, 0, 2, True, False, None)])
        ctrl = TeleprompterApplication(self.app, config_dir=d)
        self.ctrl = ctrl
        self.assertEqual(ctrl.window.editor.get_text(), "旧版草稿正文")
        self.assertEqual(ctrl.window.editor.get_cue_spans(), [CueSpan(0, 0, 2, True, False, None)])
        drafts = ctrl.draft_store.list_drafts()
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0].name, "草稿 1")
        self.assertEqual(ctrl.settings.active_draft_id, drafts[0].id)
        self.assertEqual(ctrl.draft_store.read_text(drafts[0].id), "旧版草稿正文")


if __name__ == "__main__":
    unittest.main()
