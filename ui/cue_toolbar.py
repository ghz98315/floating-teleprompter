"""不读提示工具栏：标记 / 加粗 / 下划线 / 颜色 / 清除。

仅负责控件与信号；具体格式写入由 TextEditor 完成。
按钮均不抢焦点，点击时编辑区的选区保持不变，方便连续调整样式。
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont
from PySide6.QtWidgets import QColorDialog, QHBoxLayout, QLabel, QMenu, QPushButton, QWidget

from core.cue_marks import CUE_COLOR_AUTO, CUE_PRESET_COLORS


class CueToolbar(QWidget):
    mark_requested = Signal()
    bold_requested = Signal()
    underline_requested = Signal()
    color_requested = Signal(object)  # None | "auto" | "#RRGGBB"
    clear_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("CueToolbar")
        self.setAttribute(Qt.WA_StyledBackground, True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)
        layout.setSpacing(6)

        self.title_label = QLabel("不读提示", self)
        self.title_label.setObjectName("CueLabel")
        self.title_label.setToolTip(
            "给不需要朗读的时间线、场控提醒等文字做醒目标记：\n"
            "选中文字后点击按钮；不选中则作用于光标所在整行。\n"
            "标记只改变提词显示样式，不会删除或改写文字内容。"
        )
        layout.addWidget(self.title_label)

        self.mark_btn = QPushButton("标记不读", self)
        self.mark_btn.setObjectName("CuePresetButton")
        self.mark_btn.setToolTip("把选中文字（未选中则当前整行）标为不读提示：加粗 + 强调色 + 下划线")
        layout.addWidget(self.mark_btn)

        self.bold_btn = QPushButton("B", self)
        self.bold_btn.setObjectName("CueButton")
        self.bold_btn.setCheckable(True)
        self.bold_btn.setFixedWidth(32)
        self.bold_btn.setToolTip("加粗选中文字（作为不读提示；再次点击取消加粗）")
        bold_font = self.bold_btn.font()
        bold_font.setBold(True)
        self.bold_btn.setFont(bold_font)
        layout.addWidget(self.bold_btn)

        self.underline_btn = QPushButton("U", self)
        self.underline_btn.setObjectName("CueButton")
        self.underline_btn.setCheckable(True)
        self.underline_btn.setFixedWidth(32)
        self.underline_btn.setToolTip("给选中文字加下划线（作为不读提示；再次点击取消下划线）")
        underline_font = self.underline_btn.font()
        underline_font.setUnderline(True)
        self.underline_btn.setFont(underline_font)
        layout.addWidget(self.underline_btn)

        self.color_btn = QPushButton("颜色 ▾", self)
        self.color_btn.setObjectName("CueButton")
        self.color_btn.setToolTip("设置不读提示文字颜色（默认跟随深/浅配色自动适配）")
        self.color_menu = QMenu(self)
        self.color_menu.setObjectName("CueMenu")
        self._color_actions: dict[object, QAction] = {}
        self._build_color_menu()
        self.color_btn.setMenu(self.color_menu)
        layout.addWidget(self.color_btn)

        self.clear_btn = QPushButton("清除标记", self)
        self.clear_btn.setObjectName("CueButton")
        self.clear_btn.setToolTip("清除选中文字（未选中则当前整行）的不读提示样式，恢复普通正文")
        layout.addWidget(self.clear_btn)

        layout.addStretch(1)

        for btn in (self.mark_btn, self.bold_btn, self.underline_btn, self.color_btn, self.clear_btn):
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setCursor(Qt.PointingHandCursor)

        self.mark_btn.clicked.connect(self.mark_requested.emit)
        self.bold_btn.clicked.connect(self.bold_requested.emit)
        self.underline_btn.clicked.connect(self.underline_requested.emit)
        self.clear_btn.clicked.connect(self.clear_requested.emit)
        self.set_state({})

    def _build_color_menu(self) -> None:
        for label, color in CUE_PRESET_COLORS:
            action = QAction(label, self)
            action.setToolTip(f"使用颜色 {color}" if color != CUE_COLOR_AUTO else "深色背景用暖琥珀，浅色背景用深琥珀")
            action.triggered.connect(lambda _checked=False, c=color: self._emit_color(c))
            self.color_menu.addAction(action)
            self._color_actions[color] = action
        self.color_menu.addSeparator()
        plain = QAction("默认文字色（不使用强调色）", self)
        plain.triggered.connect(lambda _checked=False: self._emit_color(None))
        self.color_menu.addAction(plain)
        self._color_actions[None] = plain
        custom = QAction("自定义颜色…", self)
        custom.triggered.connect(lambda _checked=False: self._pick_custom_color())
        self.color_menu.addAction(custom)

    def _emit_color(self, color: str | None) -> None:
        self.color_requested.emit(color)

    def _pick_custom_color(self) -> None:
        initial = QColor(self._current_color if isinstance(self._current_color, str) and self._current_color != CUE_COLOR_AUTO
                         else "#FFC66D")
        chosen = QColorDialog.getColor(initial, self, "选择不读提示颜色")
        if chosen.isValid():
            self.color_requested.emit(chosen.name().upper())

    # ---------- 状态同步（不触发信号） ----------
    def set_state(self, state: dict) -> None:
        bold = bool(state.get("bold"))
        underline = bool(state.get("underline"))
        color = state.get("color")
        self._current_color = color
        for btn, checked in ((self.bold_btn, bold), (self.underline_btn, underline)):
            blocked = btn.blockSignals(True)
            btn.setChecked(checked)
            btn.blockSignals(blocked)
        if color == CUE_COLOR_AUTO:
            color_text = "自动强调色（随深/浅背景适配）"
        elif isinstance(color, str) and color.startswith("#"):
            color_text = color
        else:
            color_text = "正文文字色"
        self.color_btn.setToolTip(f"不读提示文字颜色：{color_text}（点击选择）")
