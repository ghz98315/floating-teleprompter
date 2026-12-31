"""应用控制器：装配配置、窗口、滚动、快捷键与设置，并协调它们之间的交互。"""
from __future__ import annotations

import os

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QKeySequence, QTextCursor
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox, QApplication, QDialog

from app.settings import (
    FONT_SIZE_MAX,
    FONT_SIZE_MIN,
    HOTKEY_ACTIONS,
    LETTER_SPACING_MAX,
    LETTER_SPACING_MIN,
    LINE_SPACING_MAX,
    LINE_SPACING_MIN,
    OPACITY_MAX,
    OPACITY_MIN,
    PARAGRAPH_MAX,
    PARAGRAPH_MIN,
    Settings,
    clamp_speed,
    push_recent_file,
)
from core.config_manager import ConfigManager
from core.document_manager import (
    DocumentError,
    DocumentManager,
    count_chars,
    parse_paragraphs,
)
from core.draft_store import MAX_NAME_LEN, DraftStore
from core.scroll_controller import ScrollController
from core.shortcut_manager import ShortcutManager, canonical_hotkey
from core.window_affinity import is_capture_exclusion_supported
from speech.speech_controller import (
    STATE_ERROR,
    STATE_OFF,
    STATE_ON,
    SpeechFollowController,
)
from ui.floating_window import FloatingWindow
from ui.history_dialog import HistoryDialog
from ui.main_window import MainWindow
from ui.settings_dialog import SettingsDialog


def _clamp(value, lo, hi):
    return max(lo, min(hi, value))


class TeleprompterApplication(QObject):
    def __init__(self, qapp: QApplication, config_dir=None, parent=None) -> None:
        super().__init__(parent)
        self.qapp = qapp
        self.config_manager = ConfigManager(config_dir)
        self.draft_store = DraftStore(self.config_manager.base_dir)
        self.settings: Settings = self.config_manager.load()
        self.doc_manager = DocumentManager(self.config_manager)

        self._quitting = False
        self._shutdown_done = False
        self._dialog: SettingsDialog | None = None

        # ---- 主窗口与初始文本 ----
        self.window = MainWindow()
        self.window.panel.load_from(self.settings)
        legacy_draft = self.doc_manager.load_draft()
        legacy_marks = self.config_manager.load_draft_marks()
        # 多草稿：索引为空时用旧版 draft.txt/draft_marks.json 迁移为“草稿 1”；活动草稿以 drafts/<id>.txt 为准
        active_id = self.draft_store.migrate(self.settings.active_draft_id, legacy_draft, legacy_marks)
        self.settings.active_draft_id = active_id
        draft = self.draft_store.read_text(active_id) if active_id else ""
        draft_marks = self.draft_store.read_marks(active_id) if active_id else []
        if not draft and legacy_draft:
            draft, draft_marks = legacy_draft, legacy_marks
        if draft:
            self.window.editor.set_plain_text(draft, draft_marks)
        self.window.editor.apply_settings(self.settings)  # 左侧编辑区实时预览右侧显示参数
        self._sync_cue_state()
        self._refresh_draft_button()

        # ---- 悬浮窗口与滚动 ----
        self.floating = FloatingWindow(self.settings)
        self.floating.apply_geometry(self.settings)
        self.scroll = ScrollController(self.floating.text_view, self)
        self.floating.bind_scroll(self.scroll)
        self.scroll.set_speed(self.settings.auto_scroll_speed)
        self.floating.set_speed_value(self.settings.auto_scroll_speed)
        self.scroll.set_mode(self.settings.scroll_mode)
        self.scroll.set_line_height(self.floating.line_height_px)
        self.floating.apply_settings(self.settings)
        self.floating.set_text(self.window.editor.get_text())

        # ---- 语音跟随（第二阶段）：模型/麦克风按需加载，未开启时不占用识别资源 ----
        self.speech = SpeechFollowController(
            scroll_controller=self.scroll,
            paragraphs=parse_paragraphs(self.window.editor.get_text()),
            top_block_provider=self.floating.current_top_block,
            model_name=self.settings.speech_model,
            device=self.settings.speech_device,
            parent=self,
        )
        self.floating.set_speech_state(self.speech.state)
        self.window.panel.set_speech_state(self.speech.state, self.speech.status_text)

        # ---- 录制辅助（第三阶段）：捕获排除能力提示与初始状态 ----
        capture_supported = is_capture_exclusion_supported()
        self.window.panel.set_capture_exclusion_supported(
            capture_supported,
            "需要 Windows 10 2004（build 19041）及以上；可改用独立显示器、缩小 OBS 捕获区域或 F10 隐藏提词窗",
        )
        if self.settings.exclude_from_capture and not capture_supported:
            self.settings.exclude_from_capture = False
            self.window.panel.set_exclude_capture(False)

        # ---- 防抖定时器 ----
        self._settings_timer = QTimer(self)
        self._settings_timer.setSingleShot(True)
        self._settings_timer.setInterval(400)
        self._settings_timer.timeout.connect(self._save_settings_now)

        self._draft_timer = QTimer(self)
        self._draft_timer.setSingleShot(True)
        self._draft_timer.setInterval(800)
        self._draft_timer.timeout.connect(self._save_draft_now)

        self._doc_timer = QTimer(self)
        self._doc_timer.setSingleShot(True)
        self._doc_timer.setInterval(200)
        self._doc_timer.timeout.connect(self._sync_document)

        # ---- 全局快捷键 ----
        self.shortcuts = ShortcutManager(self.qapp, int(self.window.winId()), self)

        self._connect_signals()
        self.shortcuts.update(self.settings.hotkeys)
        self.qapp.aboutToQuit.connect(self.shutdown)

        if self.window.editor.get_text().strip():
            self._update_stats()
        else:
            self.window.show_status("就绪")

    # ---------- 装配 ----------
    def _connect_signals(self) -> None:
        w = self.window
        p = w.panel

        w.enter_prompt_requested.connect(self.enter_compact_mode)
        w.import_txt_requested.connect(lambda: self._import_file("txt"))
        w.import_md_requested.connect(lambda: self._import_file("md"))
        w.clear_requested.connect(self._clear_text)
        w.close_requested.connect(self._on_main_close)
        w.draft_menu_requested.connect(self._rebuild_draft_menu)
        w.editor.textChanged.connect(self._on_text_changed)
        w.editor.cursorPositionChanged.connect(self._sync_cue_state)
        w.editor.selectionChanged.connect(self._sync_cue_state)
        w.cue_bar.mark_requested.connect(self._cue_mark)
        w.cue_bar.bold_requested.connect(self._cue_toggle_bold)
        w.cue_bar.underline_requested.connect(self._cue_toggle_underline)
        w.cue_bar.color_requested.connect(self._cue_set_color)
        w.cue_bar.clear_requested.connect(self._cue_clear)

        p.font_size_changed.connect(self._set_font_size)
        p.line_spacing_changed.connect(self._set_line_spacing)
        p.paragraph_spacing_changed.connect(self._set_paragraph_spacing)
        p.letter_spacing_changed.connect(self._set_letter_spacing)
        p.speed_changed.connect(self._set_speed)
        p.opacity_changed.connect(self._set_opacity)
        p.mode_changed.connect(self._on_panel_mode)
        p.start_requested.connect(self._on_start)
        p.pause_requested.connect(self.scroll.pause_auto)
        p.top_requested.connect(self.scroll.scroll_top)
        p.pin_toggled.connect(self._set_always_on_top)
        p.hide_requested.connect(self.hide_floating)
        p.settings_requested.connect(self.open_settings_dialog)
        p.speech_toggle_requested.connect(self._on_speech_toggle)
        p.speech_resync_requested.connect(self._on_speech_resync)
        p.click_through_toggled.connect(self._set_click_through)
        p.exclude_capture_toggled.connect(self._set_exclude_from_capture)

        self.floating.action_requested.connect(self._handle_action)
        self.floating.hotkey_resolver = self._resolve_local_hotkey
        self.floating.escape_pressed.connect(self.exit_compact_mode)
        self.floating.exit_requested.connect(self.exit_compact_mode)
        self.floating.speed_step_requested.connect(self._on_float_speed_step)
        self.floating.speech_toggle_requested.connect(self._on_speech_toggle)
        self.floating.resync_requested.connect(self._on_speech_resync)
        self.floating.geometry_changed.connect(self._on_floating_geometry_changed)
        self.floating.hidden_event.connect(self.scroll.pause_auto)

        self.scroll.mode_changed.connect(self._on_scroll_mode_changed)
        self.scroll.manual_scrolled.connect(self.speech.on_manual_override)
        self.speech.state_changed.connect(self._on_speech_state_changed)
        self.speech.status_changed.connect(self._on_speech_status)

        self.shortcuts.triggered.connect(self._handle_action)
        self.shortcuts.status_changed.connect(self._on_hotkey_status)

    def start(self) -> None:
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()
        self.window.editor.setFocus(Qt.OtherFocusReason)

    # ---------- 设置保存 ----------
    def _mark_settings_dirty(self) -> None:
        self._settings_timer.start()

    def _sync_geometry_to_settings(self) -> None:
        geo = self.floating.geometry()
        self.settings.float_x = geo.x()
        self.settings.float_y = geo.y()
        self.settings.float_width = geo.width()
        self.settings.float_height = geo.height()

    def _save_settings_now(self) -> None:
        self._sync_geometry_to_settings()
        self.config_manager.save(self.settings)

    def _save_draft_now(self) -> None:
        text = self.window.editor.get_text()
        marks = self.window.editor.get_cue_spans() if text else []
        # 1) 旧版镜像文件（兼容旧版本与既有文档/测试）
        self.doc_manager.save_draft(text)
        self.config_manager.save_draft_marks(marks)
        # 2) 多草稿存储：活动草稿正文与标记 + 自动历史版本（无变化或未到间隔时自动跳过）
        did = self.settings.active_draft_id
        if did:
            self.draft_store.save(did, text, marks)
            self.draft_store.backup(did, text, marks)

    def _on_floating_geometry_changed(self) -> None:
        self._sync_geometry_to_settings()
        self._mark_settings_dirty()

    # ---------- 文本与文档 ----------
    def _on_text_changed(self) -> None:
        self._doc_timer.start()
        self._draft_timer.start()
        self._sync_cue_state()

    def _sync_document(self) -> None:
        self.window.editor.apply_settings(self.settings)  # 新粘贴/导入/撤销后的段落补齐预览格式 + Markdown 高亮
        text = self.window.editor.get_text()
        self.floating.set_text(text, self.window.editor.get_cue_spans() if text else [])
        self.scroll.set_line_height(self.floating.line_height_px)
        if self.speech.state != STATE_OFF:
            # 语音跟随已启用时同步段落索引；未启用时不重建匹配器，避免无谓开销
            self.speech.set_paragraphs(parse_paragraphs(text))
        self._update_stats()

    # ---------- 不读提示标记 ----------
    def _sync_cue_state(self, *_args) -> None:
        self.window.cue_bar.set_state(self.window.editor.current_cue_state())

    def _cue_mark(self) -> None:
        if self.window.editor.mark_cue_selection():
            self.window.show_status("已标记为不读提示：加粗 + 强调色 + 下划线（仅改变显示，不修改文字）")
        self._sync_cue_state()

    def _cue_toggle_bold(self) -> None:
        if self.window.editor.toggle_cue_bold():
            self.window.show_status("已切换不读提示的加粗")
        self._sync_cue_state()

    def _cue_toggle_underline(self) -> None:
        if self.window.editor.toggle_cue_underline():
            self.window.show_status("已切换不读提示的下划线")
        self._sync_cue_state()

    def _cue_set_color(self, color) -> None:
        if self.window.editor.set_cue_color(color):
            label = "自动强调色（随深/浅背景适配）" if color == "auto" else (color or "正文文字色")
            self.window.show_status(f"不读提示颜色：{label}")
        self._sync_cue_state()

    def _cue_clear(self) -> None:
        if self.window.editor.clear_cue_selection():
            self.window.show_status("已清除不读提示样式")
        self._sync_cue_state()

    def _update_stats(self) -> None:
        text = self.window.editor.get_text()
        self.window.show_stats(len(parse_paragraphs(text)), count_chars(text))

    def _import_file(self, kind: str) -> None:
        if kind == "txt":
            title = "导入 TXT 文件"
            filt = "文本文件 (*.txt);;所有文件 (*.*)"
        else:
            title = "导入 Markdown 文件"
            filt = "Markdown 文件 (*.md *.markdown);;所有文件 (*.*)"
        start_dir = os.path.dirname(self.settings.recent_file) if self.settings.recent_file else ""
        path, _ = QFileDialog.getOpenFileName(self.window, title, start_dir, filt)
        if not path:
            return
        self._import_path(path)

    def import_recent_file(self, path: str, *_args) -> bool:
        """从“最近导入文件”子菜单重新导入指定文件。"""
        return self._import_path(path)

    def _import_path(self, path: str) -> bool:
        """把文件内容载入编辑区（TXT/Markdown 统一入口）；导入前自动备份当前草稿。"""
        try:
            text = self.doc_manager.load(path)
        except DocumentError as exc:
            QMessageBox.warning(self.window, "导入失败", str(exc))
            return False
        if not text.strip():
            QMessageBox.information(self.window, "导入提示", "该文件内容为空，未做任何更改。")
            return False
        self._backup_current_draft(force=True)
        self.window.editor.set_plain_text(text)
        self.config_manager.save_draft_marks([])
        self._doc_timer.stop()  # 立即同步，避免防抖回调覆盖“已导入”提示
        push_recent_file(self.settings, path)
        self._mark_settings_dirty()
        self._sync_document()
        self._draft_timer.start()
        name = os.path.basename(path)
        self.window.show_status(
            f"已导入：{name} · {len(parse_paragraphs(text))} 段 · {count_chars(text)} 字"
        )
        return True

    def _clear_text(self) -> None:
        if not self.window.editor.get_text():
            return
        ret = QMessageBox.question(
            self.window,
            "清空文本",
            "确定清空当前全部文本吗？\n清空后仍可按 Ctrl+Z 撤销；清空前的内容可在“草稿 ▾ → 历史版本”中找回。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ret != QMessageBox.Yes:
            return
        self._backup_current_draft(force=True)
        cursor = self.window.editor.textCursor()
        cursor.select(QTextCursor.Document)
        cursor.removeSelectedText()
        self.window.editor.setTextCursor(cursor)
        self.config_manager.save_draft_marks([])
        self._doc_timer.stop()
        self._sync_document()
        self._draft_timer.start()

    # ---------- 草稿与稿件管理（v0.7.0） ----------
    def _refresh_draft_button(self) -> None:
        did = self.settings.active_draft_id
        meta = self.draft_store.get(did) if did else None
        name = meta.name if meta else "草稿"
        self.window.drafts_btn.setToolTip(f"当前草稿：{name}（点击管理草稿）")

    def _backup_current_draft(self, force: bool = False) -> None:
        did = self.settings.active_draft_id
        if not did:
            return
        text = self.window.editor.get_text()
        marks = self.window.editor.get_cue_spans() if text else []
        self.draft_store.backup(did, text, marks, force=force)

    def _set_editor_content(self, text: str, marks) -> None:
        """用指定内容整体替换编辑区（切换/新建/删除/恢复草稿共用），并同步镜像与悬浮窗。"""
        self.window.editor.set_plain_text(text, marks)
        self.config_manager.save_draft(text)
        self.config_manager.save_draft_marks(marks if text else [])
        self._doc_timer.stop()
        self._sync_document()
        self.scroll.scroll_top()

    def new_draft(self, *_args) -> None:
        """新建空白草稿；当前草稿为空时直接复用，避免堆积空草稿。"""
        if not self.window.editor.get_text().strip():
            self.window.show_status("当前草稿为空：请先输入内容，或切换到其他草稿")
            return
        self._backup_current_draft(force=True)
        self._save_draft_now()
        meta = self.draft_store.create(name=None, text="", marks=[])
        if meta is None:
            self.window.show_status("新建草稿失败：无法写入草稿目录")
            return
        self.settings.active_draft_id = meta.id
        self._set_editor_content("", [])
        self._mark_settings_dirty()
        self._refresh_draft_button()
        self.window.show_status(f"已新建草稿：{meta.name}（原草稿已保存）")

    def switch_draft(self, draft_id: str, *_args) -> bool:
        """切换到指定草稿：先备份并保存当前草稿，再载入目标草稿。"""
        if not draft_id or draft_id == self.settings.active_draft_id:
            return False
        meta = self.draft_store.get(draft_id)
        if meta is None:
            self.window.show_status("切换失败：草稿不存在")
            return False
        self._backup_current_draft(force=True)
        self._save_draft_now()
        self.settings.active_draft_id = draft_id
        text = self.draft_store.read_text(draft_id)
        marks = self.draft_store.read_marks(draft_id)
        self._set_editor_content(text, marks)
        self._save_draft_now()  # 更新 updated_at 与镜像
        self._mark_settings_dirty()
        self._refresh_draft_button()
        self.window.show_status(
            f"已切换草稿：{meta.name} · {len(parse_paragraphs(text))} 段 · {count_chars(text)} 字"
        )
        return True

    def rename_draft(self, draft_id: str, new_name: str) -> bool:
        clean = (new_name or "").strip() if isinstance(new_name, str) else ""
        if not clean:
            self.window.show_status("草稿名称不能为空")
            return False
        clean = clean[:MAX_NAME_LEN]
        if not self.draft_store.rename(draft_id, clean):
            self.window.show_status("重命名失败：草稿不存在或无法写入索引")
            return False
        self._refresh_draft_button()
        self.window.show_status(f"草稿已重命名为：{clean}")
        return True

    def rename_current_draft_dialog(self, *_args) -> None:
        did = self.settings.active_draft_id
        meta = self.draft_store.get(did) if did else None
        if meta is None:
            return
        name, ok = QInputDialog.getText(self.window, "重命名草稿", "草稿名称（最多 40 字）：", text=meta.name)
        if not ok:
            return
        self.rename_draft(did, name)

    def delete_current_draft_dialog(self, *_args) -> bool:
        did = self.settings.active_draft_id
        drafts = self.draft_store.list_drafts()
        meta = next((d for d in drafts if d.id == did), None)
        if meta is None:
            return False
        if len(drafts) <= 1:
            self.window.show_status("至少保留一个草稿，无法删除")
            return False
        ret = QMessageBox.question(
            self.window,
            "删除草稿",
            f"确定删除草稿「{meta.name}」吗？\n删除后其正文与历史版本一并移除，且不可恢复。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ret != QMessageBox.Yes:
            return False
        return self.delete_current_draft()

    def delete_current_draft(self, *_args) -> bool:
        did = self.settings.active_draft_id
        drafts = self.draft_store.list_drafts()
        if len(drafts) <= 1:
            self.window.show_status("至少保留一个草稿，无法删除")
            return False
        name = next((d.name for d in drafts if d.id == did), "草稿")
        if not self.draft_store.delete(did):
            self.window.show_status("删除草稿失败：无法写入草稿索引")
            return False
        remaining = self.draft_store.list_drafts()
        nxt = remaining[0]
        self.settings.active_draft_id = nxt.id
        self._set_editor_content(self.draft_store.read_text(nxt.id), self.draft_store.read_marks(nxt.id))
        self._mark_settings_dirty()
        self._refresh_draft_button()
        self.window.show_status(f"已删除草稿：{name}；已切换到：{nxt.name}")
        return True

    def open_history_dialog(self, *_args) -> None:
        """打开当前草稿的历史版本对话框；确认后恢复选中版本。"""
        did = self.settings.active_draft_id
        meta = self.draft_store.get(did) if did else None
        if meta is None:
            return
        backups = self.draft_store.list_backups(did)
        dlg = HistoryDialog(meta.name, backups, parent=self.window)
        try:
            if dlg.exec() != QDialog.Accepted or not dlg.chosen_path:
                return
            path = dlg.chosen_path
        finally:
            dlg.deleteLater()
        ts = next((b.timestamp for b in backups if str(b.path) == path), "")
        ret = QMessageBox.question(
            self.window,
            "恢复历史版本",
            f"确定用 {ts} 的版本替换当前草稿内容吗？\n当前内容会先自动备份，可再次从历史版本恢复。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ret == QMessageBox.Yes:
            self.restore_backup(path)

    def restore_backup(self, backup_path: str) -> bool:
        """把指定历史版本恢复为当前草稿内容（恢复前先强制备份当前内容）。"""
        did = self.settings.active_draft_id
        if not did or not os.path.isfile(backup_path):
            self.window.show_status("恢复失败：历史版本文件不存在")
            return False
        text, marks = self.draft_store.read_backup(backup_path)
        self._backup_current_draft(force=True)
        self._set_editor_content(text, marks)
        self._save_draft_now()
        self.window.show_status(
            f"已恢复历史版本 · {len(parse_paragraphs(text))} 段 · {count_chars(text)} 字（恢复前的内容已备份）"
        )
        return True

    def _rebuild_draft_menu(self) -> None:
        """按当前草稿列表与最近导入文件重建“草稿 ▾”菜单。"""
        menu = self.window.draft_menu
        menu.clear()
        drafts = self.draft_store.list_drafts()
        active = self.settings.active_draft_id
        cur_name = next((d.name for d in drafts if d.id == active), "草稿")
        self.window.drafts_btn.setToolTip(f"当前草稿：{cur_name}（点击管理草稿）")

        header = menu.addAction(f"当前草稿：{cur_name}")
        header.setEnabled(False)
        menu.addSeparator()
        act_new = menu.addAction("新建草稿")
        act_new.triggered.connect(self.new_draft)
        act_rename = menu.addAction("重命名当前草稿…")
        act_rename.triggered.connect(self.rename_current_draft_dialog)
        act_delete = menu.addAction("删除当前草稿…")
        act_delete.setEnabled(len(drafts) > 1)
        act_delete.triggered.connect(self.delete_current_draft_dialog)
        menu.addSeparator()

        switch_menu = menu.addMenu("切换草稿")
        switch_menu.setObjectName("DraftMenu")
        for meta in drafts:
            act = switch_menu.addAction(meta.name)
            act.setCheckable(True)
            act.setChecked(meta.id == active)
            act.setData(meta.id)
            act.triggered.connect(lambda checked=False, did=meta.id: self.switch_draft(did))

        act_hist = menu.addAction("历史版本…")
        act_hist.triggered.connect(self.open_history_dialog)
        menu.addSeparator()

        recent_menu = menu.addMenu("最近导入文件")
        recent_menu.setObjectName("DraftMenu")
        if self.settings.recent_files:
            for path in self.settings.recent_files:
                act = recent_menu.addAction(os.path.basename(path) or path)
                act.setToolTip(path)
                act.setData(path)
                act.triggered.connect(lambda checked=False, p=path: self.import_recent_file(p))
        else:
            placeholder = recent_menu.addAction("（暂无）")
            placeholder.setEnabled(False)

    # ---------- 显示参数 ----------
    def _set_font_size(self, value: int) -> None:
        size = int(_clamp(int(value), FONT_SIZE_MIN, FONT_SIZE_MAX))
        self.window.panel.set_font_size(size)
        if size == self.settings.font_size:
            return
        self.settings.font_size = size
        self.floating.apply_settings(self.settings)
        self.window.editor.apply_settings(self.settings)
        self.scroll.set_line_height(self.floating.line_height_px)
        self._mark_settings_dirty()

    def _set_line_spacing(self, value: float) -> None:
        spacing = round(float(_clamp(float(value), LINE_SPACING_MIN, LINE_SPACING_MAX)), 2)
        if spacing == self.settings.line_spacing:
            return
        self.settings.line_spacing = spacing
        self.floating.apply_settings(self.settings)
        self.window.editor.apply_settings(self.settings)
        self.scroll.set_line_height(self.floating.line_height_px)
        self._mark_settings_dirty()

    def _set_paragraph_spacing(self, value: float) -> None:
        spacing = round(float(_clamp(float(value), PARAGRAPH_MIN, PARAGRAPH_MAX)), 1)
        if spacing == self.settings.paragraph_spacing:
            return
        self.settings.paragraph_spacing = spacing
        self.floating.apply_settings(self.settings)
        self.window.editor.apply_settings(self.settings)
        self.scroll.set_line_height(self.floating.line_height_px)
        self._mark_settings_dirty()

    def _set_letter_spacing(self, value: float) -> None:
        spacing = round(float(_clamp(float(value), LETTER_SPACING_MIN, LETTER_SPACING_MAX)), 1)
        if spacing == self.settings.letter_spacing:
            return
        self.settings.letter_spacing = spacing
        self.floating.apply_settings(self.settings)
        self.window.editor.apply_settings(self.settings)
        self._mark_settings_dirty()

    def _set_speed(self, value: int) -> None:
        speed = clamp_speed(value)
        self.window.panel.set_speed(speed)
        self.floating.set_speed_value(speed)
        if speed == self.settings.auto_scroll_speed:
            return
        self.settings.auto_scroll_speed = speed
        self.scroll.set_speed(speed)
        self._mark_settings_dirty()

    def _on_float_speed_step(self, delta: int) -> None:
        """悬浮窗悬停工具条调整匀速速度：在主面板同一范围与步进内增减。"""
        self._set_speed(self.settings.auto_scroll_speed + int(delta))

    def _set_opacity(self, value: float) -> None:
        opacity = round(float(_clamp(float(value), OPACITY_MIN, OPACITY_MAX)), 2)
        if opacity == self.settings.bg_opacity:
            return
        self.settings.bg_opacity = opacity
        self.floating.apply_opacity(opacity)
        self.window.editor.apply_settings(self.settings)
        self._mark_settings_dirty()

    def _set_always_on_top(self, checked: bool) -> None:
        checked = bool(checked)
        if checked == self.settings.always_on_top:
            return
        self.settings.always_on_top = checked
        self.floating.apply_settings(self.settings)
        self._mark_settings_dirty()

    def _on_panel_mode(self, mode: str) -> None:
        self.scroll.set_mode(mode)
        # 点击“自动滚动”且悬浮窗正在显示时，直接进入匀速滚动；文本为空/无需滚动时由控制器自行忽略
        if mode == "auto" and self.floating.isVisible():
            self.scroll.start_auto()

    def _on_scroll_mode_changed(self, mode: str) -> None:
        if mode != self.settings.scroll_mode:
            self.settings.scroll_mode = mode
            self._mark_settings_dirty()
        self.window.panel.set_mode(mode)

    def _on_start(self) -> None:
        """面板“开始”：若尚未进入精简模式，则先进入提词再开始匀速滚动。"""
        if not self.floating.isVisible():
            self.enter_compact_mode()
            if not self.floating.isVisible():
                return
        self.scroll.start_auto()

    # ---------- 动作分发 ----------
    def _resolve_local_hotkey(self, event) -> str | None:
        """把悬浮窗内收到的按键事件解析为热键动作（全局热键未生效时的窗口内回退）。"""
        portable = QKeySequence(event.keyCombination()).toString(QKeySequence.PortableText)
        canon = canonical_hotkey(portable)
        if not canon:
            return None
        for action, hk in self.settings.hotkeys.items():
            if hk and canonical_hotkey(hk) == canon:
                return action
        return None

    def _handle_action(self, action: str) -> None:
        if action == "toggle_auto":
            self.scroll.toggle_auto()
        elif action == "scroll_top":
            self.scroll.scroll_top()
        elif action == "toggle_window":
            self.toggle_floating()
        elif action == "toggle_click_through":
            self._set_click_through(not self.floating.click_through)
        elif action == "font_inc":
            self._set_font_size(self.settings.font_size + 1)
        elif action == "font_dec":
            self._set_font_size(self.settings.font_size - 1)

    # ---------- 语音跟随（第二阶段） ----------
    def _on_speech_toggle(self) -> None:
        if self.speech.state in (STATE_OFF, STATE_ERROR):
            self.speech.set_paragraphs(parse_paragraphs(self.window.editor.get_text()))
        self.speech.toggle()

    def _on_speech_resync(self) -> None:
        if self.speech.state in (STATE_OFF, STATE_ERROR):
            self.speech.set_paragraphs(parse_paragraphs(self.window.editor.get_text()))
        self.speech.resync()

    def _on_speech_state_changed(self, state: str) -> None:
        self.window.panel.set_speech_state(state, self.speech.status_text)
        self.floating.set_speech_state(state)

    def _on_speech_status(self, text: str) -> None:
        state = self.speech.state
        self.window.panel.set_speech_state(state, text)
        self.floating.set_speech_state(state)
        self.window.show_status(text)
        if self.floating.isVisible() and state in (STATE_ERROR, "manual"):
            self.floating.show_toast(text, 2200)

    def _on_dialog_speech(self, model: str, device: str) -> None:
        if model == self.settings.speech_model and device == self.settings.speech_device:
            return
        was_active = self.speech.state != STATE_OFF
        self.settings.speech_model = model
        self.settings.speech_device = device
        self._mark_settings_dirty()
        self.speech.configure(model, device, restart=was_active)

    # ---------- 录制辅助（第三阶段） ----------
    def _set_click_through(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled:
            if not self.floating.isVisible():
                self.window.panel.set_click_through(False)
                self.window.show_status("请先进入提词（显示悬浮窗）后再开启鼠标穿透")
                return
            if not self.shortcuts.is_active("toggle_click_through"):
                self.window.panel.set_click_through(False)
                hint = self.settings.hotkeys.get("toggle_click_through", "") or "未设置"
                self.window.show_status(f"解除穿透的全局热键（{hint}）未生效，无法开启鼠标穿透；请在设置中改为可用热键")
                self.floating.show_toast(f"无法开启穿透：解除热键 {hint} 未生效", 2400)
                return
        ok, msg = self.floating.set_click_through(enabled)
        if not ok:
            self.window.panel.set_click_through(self.floating.click_through)
            self.window.show_status(f"鼠标穿透设置失败：{msg}")
            return
        self.window.panel.set_click_through(enabled)
        if enabled:
            self.window.show_status("鼠标穿透已开启：鼠标可直接操作下方软件，按 F7 解除")
        else:
            self.window.show_status("鼠标穿透已关闭")

    def _set_exclude_from_capture(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled and not is_capture_exclusion_supported():
            self.window.panel.set_exclude_capture(False)
            self.window.show_status(
                "当前系统不支持录制隐藏（需 Windows 10 2004+）：可改用独立显示器、缩小 OBS 捕获区域或按 F10 隐藏提词窗"
            )
            return
        ok, msg = self.floating.set_exclude_from_capture(enabled)
        if not ok:
            self.window.panel.set_exclude_capture(self.floating.exclude_from_capture)
            self.window.show_status(f"录制隐藏未生效：{msg}")
            if self.floating.isVisible():
                self.floating.show_toast(f"录制隐藏未生效：{msg}", 2400)
            return
        if self.settings.exclude_from_capture != enabled:
            self.settings.exclude_from_capture = enabled
            self._mark_settings_dirty()
        self.window.panel.set_exclude_capture(enabled)
        self.window.show_status(msg)

    # ---------- 精简模式与悬浮窗显隐 ----------
    def enter_compact_mode(self) -> None:
        if not self.window.editor.get_text().strip():
            self.window.show_status("文本为空：请先粘贴或输入逐字稿，再进入提词")
            self.window.editor.setFocus(Qt.OtherFocusReason)
            return
        self._sync_document()
        self.window.hide()
        self.floating.show()
        self.floating.raise_()
        self.floating.activateWindow()
        self.floating.text_view.setFocus(Qt.OtherFocusReason)

    def exit_compact_mode(self) -> None:
        if self.floating.click_through:
            self._set_click_through(False)
        if self.speech.state != STATE_OFF:
            self.speech.stop()
        self.scroll.pause_auto()
        self.floating.hide()
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def toggle_floating(self) -> None:
        if self.floating.isVisible():
            self.hide_floating()
        else:
            self._sync_document()
            self.floating.show()
            self.floating.raise_()
            self.floating.activateWindow()
            self.floating.text_view.setFocus(Qt.OtherFocusReason)

    def hide_floating(self) -> None:
        self.scroll.pause_auto()
        if self.speech.state == STATE_ON:
            self.speech.pause()  # 悬浮窗隐藏时暂停语音跟随（保留模型与位置）
        self.floating.hide()
        # 安全兜底：主窗口隐藏且“显示/隐藏提词窗口”没有可用的全局热键时，
        # 隐藏悬浮窗会导致无窗口可见且无法恢复，此时自动回到主窗口。
        if not self.window.isVisible() and not self.shortcuts.is_active("toggle_window"):
            self.exit_compact_mode()

    # ---------- 设置对话框 ----------
    def open_settings_dialog(self) -> None:
        if self._dialog is not None:
            self._dialog.raise_()
            self._dialog.activateWindow()
            return
        dlg = SettingsDialog(self.settings, self.shortcuts, parent=self.window)
        dlg.font_family_changed.connect(self._on_dialog_font_family)
        dlg.colors_changed.connect(self._on_dialog_colors)
        dlg.hotkeys_changed.connect(self._on_dialog_hotkeys)
        dlg.speech_settings_changed.connect(self._on_dialog_speech)
        self._dialog = dlg
        try:
            dlg.exec()
        finally:
            self.shortcuts.resume()
            self._dialog = None
            dlg.deleteLater()

    def _on_dialog_font_family(self, family: str) -> None:
        self.settings.font_family = family.strip() or self.settings.font_family
        self.floating.apply_settings(self.settings)
        self.window.editor.apply_settings(self.settings)
        self._mark_settings_dirty()

    def _on_dialog_colors(self, bg: str, fg: str) -> None:
        self.settings.bg_color = bg
        self.settings.text_color = fg
        self.floating.apply_settings(self.settings)
        self.window.editor.apply_settings(self.settings)
        self._mark_settings_dirty()

    def _on_dialog_hotkeys(self, mapping: dict) -> None:
        self.settings.hotkeys = dict(mapping)
        self.shortcuts.update(self.settings.hotkeys)
        self._mark_settings_dirty()

    def _on_hotkey_status(self, statuses: dict) -> None:
        warnings: list[str] = []
        for action, label in HOTKEY_ACTIONS:
            info = statuses.get(action)
            if info and not info.get("ok"):
                hk = info.get("hotkey") or ""
                tag = f"（{hk}）" if hk else ""
                warnings.append(f"{label}{tag}：{info.get('message', '未生效')}")
        self.window.panel.set_hotkey_status(warnings)
        if self._dialog is not None:
            self._dialog.update_hotkey_statuses(statuses)

    # ---------- 退出 ----------
    def _on_main_close(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        if self.floating.click_through:
            self.floating.set_click_through(False)
        self.floating.allow_close()
        self.floating.close()
        self.qapp.quit()

    def shutdown(self) -> None:
        if self._shutdown_done:
            return
        self._shutdown_done = True
        self._settings_timer.stop()
        self._draft_timer.stop()
        self._doc_timer.stop()
        self._save_settings_now()
        self._save_draft_now()
        self.speech.shutdown()
        self.scroll.shutdown()
        self.shortcuts.dispose()
