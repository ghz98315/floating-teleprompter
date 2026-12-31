"""草稿历史版本对话框：列出备份（时间 / 字数 / 首行预览），可预览内容并选择恢复。"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from core.draft_store import BACKUP_MIN_INTERVAL, MAX_BACKUPS_PER_DRAFT


class HistoryDialog(QDialog):
    """模态对话框；点“恢复此版本”后 accept()，chosen_path 为选中的备份文件路径。"""

    def __init__(self, draft_name: str, backups, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("HistoryDialog")
        self.setWindowTitle("历史版本")
        self.resize(760, 520)
        self.backups = list(backups)
        self.chosen_path: str = ""
        self._texts: dict[str, str] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)

        title = QLabel(f"历史版本 · {draft_name}", self)
        title.setObjectName("DialogTitle")
        hint = QLabel(
            f"内容修改后每 {int(BACKUP_MIN_INTERVAL // 60)} 分钟自动备份一次；"
            f"切换 / 新建 / 导入 / 清空 / 恢复前也会自动备份；每个草稿最多保留 {MAX_BACKUPS_PER_DRAFT} 份。",
            self,
        )
        hint.setObjectName("HintLabel")
        hint.setWordWrap(True)
        root.addWidget(title)
        root.addWidget(hint)

        self.list_widget = QListWidget(self)
        self.list_widget.setObjectName("HistoryList")
        self.list_widget.currentItemChanged.connect(self._on_current_changed)
        self.list_widget.itemDoubleClicked.connect(self._on_double_clicked)
        root.addWidget(self.list_widget, 1)

        self.preview = QPlainTextEdit(self)
        self.preview.setObjectName("HistoryPreview")
        self.preview.setReadOnly(True)
        self.preview.setPlaceholderText("选择左侧的历史版本查看内容")
        root.addWidget(self.preview, 2)

        row = QHBoxLayout()
        self.empty_label = QLabel("", self)
        self.empty_label.setObjectName("HintLabel")
        row.addWidget(self.empty_label)
        row.addStretch(1)
        self.restore_btn = QPushButton("恢复此版本", self)
        self.restore_btn.setObjectName("PrimaryButton")
        self.restore_btn.setEnabled(False)
        self.close_btn = QPushButton("关闭", self)
        row.addWidget(self.restore_btn)
        row.addWidget(self.close_btn)
        root.addLayout(row)

        self.restore_btn.clicked.connect(self._accept_restore)
        self.close_btn.clicked.connect(self.reject)
        self._populate()

    def _populate(self) -> None:
        for info in self.backups:
            item = QListWidgetItem(f"{info.timestamp} · {info.chars} 字 · {info.preview}")
            item.setData(Qt.UserRole, str(info.path))
            self.list_widget.addItem(item)
        if not self.backups:
            self.empty_label.setText("暂无历史版本：修改内容并保存后会自动生成备份")
        else:
            self.list_widget.setCurrentRow(0)

    def _on_current_changed(self, current, _previous=None) -> None:
        path = current.data(Qt.UserRole) if current is not None else ""
        if not path:
            self.preview.setPlainText("")
            self.restore_btn.setEnabled(False)
            return
        self.preview.setPlainText(self._read(path))
        self.restore_btn.setEnabled(True)

    def _read(self, path: str) -> str:
        if path not in self._texts:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    self._texts[path] = f.read().replace("\r\n", "\n").replace("\r", "\n")
            except (OSError, UnicodeDecodeError):
                self._texts[path] = ""
        return self._texts[path]

    def selected_path(self) -> str:
        item = self.list_widget.currentItem()
        return item.data(Qt.UserRole) if item is not None else ""

    def _accept_restore(self) -> None:
        path = self.selected_path()
        if not path:
            return
        self.chosen_path = path
        self.accept()

    def _on_double_clicked(self, _item) -> None:
        self._accept_restore()
