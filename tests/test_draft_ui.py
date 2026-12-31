# -*- coding: utf-8 -*-
"""草稿管理界面测试：主窗口“草稿 ▾”入口与历史版本对话框（无需应用控制器）。"""
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from core.draft_store import DraftStore
from tests.qt_env import ensure_app, pump
from ui.history_dialog import HistoryDialog
from ui.main_window import MainWindow


class TestDraftUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = ensure_app()

    def test_main_window_has_draft_button_and_menu_signal(self):
        win = MainWindow()
        self.assertEqual(win.drafts_btn.text(), "草稿 ▾")
        self.assertEqual(win.draft_menu.objectName(), "DraftMenu")
        fired = []
        win.draft_menu_requested.connect(lambda: fired.append(1))
        win.show()
        pump(120)
        # 点击按钮：先发信号由控制器重建菜单，再弹出（弹出可见性在真实桌面验收 T31 验证）
        QTest.mouseClick(win.drafts_btn, Qt.LeftButton)
        pump(120)
        self.assertEqual(len(fired), 1)
        win.draft_menu.hide()
        win.close()

    def test_history_dialog_lists_backups_and_accepts_restore(self):
        with tempfile.TemporaryDirectory(prefix="tp_hist_") as tmp:
            clock = {"t": 1_700_000_000.0}
            store = DraftStore(Path(tmp), now=lambda: clock["t"], backup_interval=300)
            meta = store.create(name="课程 A", text="v1")
            store.backup(meta.id, "旧版本正文\n第二行", force=True)
            clock["t"] += 60
            store.backup(meta.id, "新版本正文", force=True)
            backups = store.list_backups(meta.id)

            dlg = HistoryDialog("课程 A", backups, parent=None)
            dlg.show()
            pump(100)
            self.assertEqual(dlg.list_widget.count(), 2)
            self.assertEqual(dlg.empty_label.text(), "")
            # 默认选中最新一份并显示预览
            self.assertTrue(dlg.restore_btn.isEnabled())
            self.assertEqual(dlg.preview.toPlainText(), "新版本正文")
            self.assertIn("新版本正文", dlg.list_widget.item(0).text())
            # 选中旧版本 → 预览切换 → 点击恢复 → chosen_path 为旧版本且 Accepted
            dlg.list_widget.setCurrentRow(1)
            pump(80)
            self.assertEqual(dlg.preview.toPlainText(), "旧版本正文\n第二行")
            QTest.mouseClick(dlg.restore_btn, Qt.LeftButton)
            pump(80)
            self.assertEqual(dlg.chosen_path, str(backups[1].path))
            self.assertEqual(dlg.result(), dlg.DialogCode.Accepted)
            dlg.close()

    def test_history_dialog_empty_state_disables_restore(self):
        dlg = HistoryDialog("空草稿", [], parent=None)
        dlg.show()
        pump(80)
        self.assertEqual(dlg.list_widget.count(), 0)
        self.assertFalse(dlg.restore_btn.isEnabled())
        self.assertIn("暂无历史版本", dlg.empty_label.text())
        self.assertEqual(dlg.selected_path(), "")
        QTest.mouseClick(dlg.restore_btn, Qt.LeftButton)
        pump(60)
        self.assertEqual(dlg.chosen_path, "")
        dlg.close()


if __name__ == "__main__":
    unittest.main()
