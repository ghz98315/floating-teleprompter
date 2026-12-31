"""主窗口：顶部操作栏 + 左侧文本编辑区 + 右侧精简控制面板。"""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.control_panel import ControlPanel
from ui.cue_toolbar import CueToolbar
from ui.text_editor import TextEditor


class MainWindow(QMainWindow):
    enter_prompt_requested = Signal()
    import_txt_requested = Signal()
    import_md_requested = Signal()
    clear_requested = Signal()
    close_requested = Signal()
    draft_menu_requested = Signal()  # 点击“草稿 ▾”时发出，由应用控制器重建菜单内容

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("MainWindow")
        self.setWindowTitle("轻量悬浮提词器")
        self.resize(1000, 720)
        self.setMinimumSize(780, 610)

        central = QWidget(self)
        central.setObjectName("CentralWidget")
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(12)

        # ---- 顶部栏 ----
        header = QHBoxLayout()
        header.setSpacing(8)
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        title = QLabel("轻量悬浮提词器", self)
        title.setObjectName("AppTitle")
        subtitle = QLabel("FLOATING PROMPTER · 本地运行", self)
        subtitle.setObjectName("AppSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch(1)

        self.drafts_btn = QPushButton("草稿 ▾", self)
        self.drafts_btn.setToolTip("草稿管理：新建 / 切换 / 重命名 / 删除 / 历史版本 / 最近导入文件")
        self.drafts_btn.setCursor(Qt.PointingHandCursor)
        self.draft_menu = QMenu(self)
        self.draft_menu.setObjectName("DraftMenu")
        self.drafts_btn.clicked.connect(self._show_draft_menu)

        self.import_txt_btn = QPushButton("导入 TXT", self)
        self.import_md_btn = QPushButton("导入 Markdown", self)
        self.clear_btn = QPushButton("清空", self)
        self.enter_btn = QPushButton("进入提词 ▶", self)
        self.enter_btn.setObjectName("PrimaryButton")
        self.import_txt_btn.setToolTip("导入 TXT 逐字稿（自动识别 UTF-8 / UTF-16 / GB18030 编码）")
        self.import_md_btn.setToolTip("导入 Markdown 文稿（转为纯文本用于口播）")
        self.clear_btn.setToolTip("清空当前编辑区文本（可用 Ctrl+Z 撤销）")
        self.enter_btn.setToolTip("隐藏主窗口并显示悬浮提词窗口（精简模式）；Esc 或悬停右上角 × 可返回")
        for btn in (self.drafts_btn, self.import_txt_btn, self.import_md_btn, self.clear_btn, self.enter_btn):
            btn.setCursor(Qt.PointingHandCursor)
            header.addWidget(btn)
        root.addLayout(header)

        # ---- 主体：左侧（不读提示工具条 + 编辑区）+ 右侧控制面板 ----
        body = QHBoxLayout()
        body.setSpacing(14)
        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(8)
        self.cue_bar = CueToolbar(self)
        self.editor = TextEditor(self)
        left.addWidget(self.cue_bar)
        left.addWidget(self.editor, 1)
        self.panel = ControlPanel(self)
        body.addLayout(left, 1)
        body.addWidget(self.panel, 0)
        root.addLayout(body, 1)

        self.setCentralWidget(central)

        self.statusBar().showMessage("就绪")

        self.import_txt_btn.clicked.connect(self.import_txt_requested.emit)
        self.import_md_btn.clicked.connect(self.import_md_requested.emit)
        self.clear_btn.clicked.connect(self.clear_requested.emit)
        self.enter_btn.clicked.connect(self.enter_prompt_requested.emit)

    def _show_draft_menu(self) -> None:
        """重建并弹出草稿菜单（内容由应用控制器按当前草稿列表填充）。"""
        self.draft_menu_requested.emit()
        pos = self.drafts_btn.mapToGlobal(QPoint(0, self.drafts_btn.height() + 2))
        self.draft_menu.popup(pos)

    def show_status(self, message: str) -> None:
        self.statusBar().showMessage(message)

    def show_stats(self, paragraphs: int, chars: int) -> None:
        self.statusBar().showMessage(f"就绪 · {paragraphs} 段 · {chars} 字")

    def closeEvent(self, event) -> None:  # noqa: N802
        self.close_requested.emit()
        event.accept()
