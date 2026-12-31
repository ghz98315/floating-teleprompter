"""设置对话框：阅读字体、配色（深色/浅色背景与字体颜色）、全局快捷键改键。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDialog,
    QFontComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from app.settings import (
    DEFAULT_BG_COLOR,
    DEFAULT_FONT_FAMILY,
    DEFAULT_HOTKEYS,
    DEFAULT_TEXT_COLOR,
    HOTKEY_ACTIONS,
    SPEECH_DEVICE_DEFAULT,
    SPEECH_DEVICES,
    SPEECH_MODEL_DEFAULT,
    SPEECH_MODELS,
    Settings,
)
from core.shortcut_manager import canonical_hotkey, validate_hotkey

_MODIFIER_KEYS = {
    Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr,
    Qt.Key_unknown, Qt.Key_CapsLock, Qt.Key_NumLock, Qt.Key_ScrollLock,
}


def _contrast_text(hex_color: str) -> str:
    color = QColor(hex_color)
    lum = 0.299 * color.red() + 0.587 * color.green() + 0.114 * color.blue()
    return "#111111" if lum > 140 else "#FFFFFF"


class HotkeyButton(QPushButton):
    """点击后进入“按下新快捷键”录制状态。"""

    capture_started = Signal()
    capture_finished = Signal()
    hotkey_captured = Signal(str)
    capture_invalid = Signal(str)

    def __init__(self, hotkey: str = "", parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("HotkeyButton")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self._hotkey = hotkey
        self._capturing = False
        self._refresh_text()
        self.clicked.connect(self._begin_capture)

    def hotkey(self) -> str:
        return self._hotkey

    def set_hotkey(self, text: str) -> None:
        self._hotkey = text or ""
        if not self._capturing:
            self._refresh_text()

    def is_capturing(self) -> bool:
        return self._capturing

    def cancel_capture(self) -> None:
        if self._capturing:
            self._end_capture()

    def _refresh_text(self) -> None:
        self.setText(self._hotkey if self._hotkey else "未设置")
        self.setProperty("capturing", "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def _begin_capture(self) -> None:
        if self._capturing:
            return
        self._capturing = True
        self.setText("请按下新快捷键…")
        self.setProperty("capturing", "true")
        self.style().unpolish(self)
        self.style().polish(self)
        self.setFocus(Qt.OtherFocusReason)
        self.capture_started.emit()

    def _end_capture(self) -> None:
        if not self._capturing:
            return
        self._capturing = False
        self._refresh_text()
        self.capture_finished.emit()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if not self._capturing:
            super().keyPressEvent(event)
            return
        key = event.key()
        if key == Qt.Key_Escape:
            self._end_capture()
            return
        mods = event.modifiers()
        if key in (Qt.Key_Backspace, Qt.Key_Delete) and not mods:
            self._hotkey = ""
            self.hotkey_captured.emit("")
            self._end_capture()
            return
        if key in _MODIFIER_KEYS:
            return
        portable = QKeySequence(event.keyCombination()).toString(QKeySequence.PortableText)
        text = canonical_hotkey(portable)
        if not text:
            self.capture_invalid.emit(f"无法识别该按键（{portable or '未知键'}）")
            return
        ok, message = validate_hotkey(text)
        if not ok:
            self.capture_invalid.emit(message)
            return
        self._hotkey = text
        self.hotkey_captured.emit(text)
        self._end_capture()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        if self._capturing:
            self._end_capture()
        super().focusOutEvent(event)


class SettingsDialog(QDialog):
    font_family_changed = Signal(str)
    colors_changed = Signal(str, str)
    hotkeys_changed = Signal(dict)
    speech_settings_changed = Signal(str, str)

    def __init__(self, settings: Settings, shortcut_manager, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("SettingsDialog")
        self.setWindowTitle("设置")
        self.setModal(True)
        self.setMinimumWidth(620)

        self._shortcuts = shortcut_manager
        self._bg_color = settings.bg_color
        self._fg_color = settings.text_color
        self._hotkeys = dict(settings.hotkeys)
        self._speech_model = settings.speech_model if settings.speech_model in SPEECH_MODELS else SPEECH_MODEL_DEFAULT
        self._speech_device = settings.speech_device if settings.speech_device in SPEECH_DEVICES else SPEECH_DEVICE_DEFAULT

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(12)

        title = QLabel("设置", self)
        title.setObjectName("DialogTitle")
        root.addWidget(title)
        subtitle = QLabel("修改立即生效并自动保存。", self)
        subtitle.setObjectName("HintLabel")
        root.addWidget(subtitle)

        # -------- 字体 --------
        root.addWidget(self._section_title("阅读字体"))
        font_row = QHBoxLayout()
        font_row.setSpacing(10)
        font_label = QLabel("字体", self)
        font_label.setFixedWidth(72)
        font_row.addWidget(font_label)
        self.font_combo = QFontComboBox(self)
        self.font_combo.setCurrentFont(QFont(settings.font_family))
        self.font_combo.setMinimumWidth(280)
        font_row.addWidget(self.font_combo)
        font_row.addStretch(1)
        root.addLayout(font_row)

        # -------- 配色 --------
        root.addWidget(self._section_title("配色"))
        color_row = QHBoxLayout()
        color_row.setSpacing(10)
        color_label = QLabel("颜色", self)
        color_label.setFixedWidth(72)
        color_row.addWidget(color_label)
        self.bg_btn = QPushButton(self)
        self.bg_btn.setObjectName("SwatchButton")
        self.bg_btn.setCursor(Qt.PointingHandCursor)
        self.bg_btn.clicked.connect(self._pick_bg)
        color_row.addWidget(self.bg_btn, 1)
        self.fg_btn = QPushButton(self)
        self.fg_btn.setObjectName("SwatchButton")
        self.fg_btn.setCursor(Qt.PointingHandCursor)
        self.fg_btn.clicked.connect(self._pick_fg)
        color_row.addWidget(self.fg_btn, 1)
        root.addLayout(color_row)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(10)
        preset_spacer = QLabel("", self)
        preset_spacer.setFixedWidth(72)
        preset_row.addWidget(preset_spacer)
        self.dark_btn = QPushButton("深色预设", self)
        self.light_btn = QPushButton("浅色预设", self)
        for btn in (self.dark_btn, self.light_btn):
            btn.setCursor(Qt.PointingHandCursor)
            preset_row.addWidget(btn)
        preset_row.addStretch(1)
        root.addLayout(preset_row)
        self.dark_btn.clicked.connect(lambda: self._apply_preset(DEFAULT_BG_COLOR, DEFAULT_TEXT_COLOR))
        self.light_btn.clicked.connect(lambda: self._apply_preset("#F4F1EA", "#1A1A1A"))
        self._refresh_swatches()

        # -------- 语音跟随（第二阶段） --------
        root.addWidget(self._section_title("语音跟随"))
        speech_grid = QGridLayout()
        speech_grid.setHorizontalSpacing(10)
        speech_grid.setVerticalSpacing(7)
        model_label = QLabel("识别模型", self)
        model_label.setFixedWidth(72)
        speech_grid.addWidget(model_label, 0, 0)
        self.speech_model_combo = QComboBox(self)
        for name, text in (
            ("tiny", "tiny（最快，约 75 MB）"),
            ("base", "base（均衡，默认，约 145 MB）"),
            ("small", "small（更准，较慢，约 460 MB）"),
            ("medium", "medium（最准，很慢，约 1.5 GB）"),
        ):
            self.speech_model_combo.addItem(text, name)
        idx = self.speech_model_combo.findData(self._speech_model)
        self.speech_model_combo.setCurrentIndex(idx if idx >= 0 else self.speech_model_combo.findData(SPEECH_MODEL_DEFAULT))
        speech_grid.addWidget(self.speech_model_combo, 0, 1)
        device_label = QLabel("推理设备", self)
        device_label.setFixedWidth(72)
        speech_grid.addWidget(device_label, 1, 0)
        self.speech_device_combo = QComboBox(self)
        self.speech_device_combo.addItem("CPU（默认，无需显卡）", "cpu")
        self.speech_device_combo.addItem("自动（有 NVIDIA GPU 时用 CUDA）", "auto")
        idx = self.speech_device_combo.findData(self._speech_device)
        self.speech_device_combo.setCurrentIndex(idx if idx >= 0 else 0)
        speech_grid.addWidget(self.speech_device_combo, 1, 1)
        speech_grid.setColumnStretch(1, 1)
        root.addLayout(speech_grid)
        speech_hint = QLabel(
            "语音跟随按需加载模型，关闭时不占用识别资源；模型优先从程序目录 models/ 与 "
            "%APPDATA%\\FloatingTeleprompter\\models 查找，缺失时首次开启自动下载。",
            self,
        )
        speech_hint.setObjectName("HintLabel")
        speech_hint.setWordWrap(True)
        root.addWidget(speech_hint)

        # -------- 快捷键 --------
        root.addWidget(self._section_title("全局快捷键"))
        hint = QLabel(
            "点击键位按钮后按下新的按键组合。Esc 取消录制，Backspace 清空（仅窗口内生效）。\n"
            "F1–F24 可直接使用；其他按键需搭配 Ctrl 或 Alt。若被其他程序占用会在下方提示，不影响鼠标操作。\n"
            "录制辅助：F7 切换鼠标穿透（穿透后仅全局热键可用）；控制面板“录制隐藏”可将提词窗从 OBS 捕获中排除（Win10 2004+）。",
            self,
        )
        hint.setObjectName("HintLabel")
        hint.setWordWrap(True)
        root.addWidget(hint)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        self._hotkey_buttons: dict[str, HotkeyButton] = {}
        self._status_labels: dict[str, QLabel] = {}
        statuses = shortcut_manager.statuses if shortcut_manager is not None else {}
        for row, (action, label_text) in enumerate(HOTKEY_ACTIONS):
            label = QLabel(label_text, self)
            label.setFixedWidth(132)
            grid.addWidget(label, row, 0)
            btn = HotkeyButton(settings.hotkeys.get(action, ""), self)
            btn.capture_started.connect(self._on_capture_started)
            btn.capture_finished.connect(self._on_capture_finished)
            btn.hotkey_captured.connect(lambda text, a=action: self._on_hotkey_captured(a, text))
            btn.capture_invalid.connect(lambda msg, a=action: self._set_status(a, False, msg))
            grid.addWidget(btn, row, 1)
            status = QLabel("", self)
            status.setWordWrap(True)
            status.setMinimumWidth(220)
            grid.addWidget(status, row, 2)
            self._hotkey_buttons[action] = btn
            self._status_labels[action] = status
            info = statuses.get(action)
            if info:
                self._set_status(action, bool(info.get("ok")), str(info.get("message", "")))
        grid.setColumnStretch(2, 1)
        root.addLayout(grid)

        # -------- 底部按钮 --------
        footer = QHBoxLayout()
        footer.setSpacing(10)
        self.reset_btn = QPushButton("恢复默认（字体/配色/快捷键）", self)
        self.reset_btn.setCursor(Qt.PointingHandCursor)
        self.reset_btn.clicked.connect(self._reset_defaults)
        footer.addWidget(self.reset_btn)
        footer.addStretch(1)
        self.close_btn = QPushButton("关闭", self)
        self.close_btn.setObjectName("PrimaryButton")
        self.close_btn.setCursor(Qt.PointingHandCursor)
        self.close_btn.clicked.connect(self.accept)
        footer.addWidget(self.close_btn)
        root.addSpacing(4)
        root.addLayout(footer)

        self.font_combo.currentFontChanged.connect(self._on_font_changed)
        self.speech_model_combo.currentIndexChanged.connect(self._on_speech_changed)
        self.speech_device_combo.currentIndexChanged.connect(self._on_speech_changed)

    # ---------- 构件 ----------
    def _section_title(self, text: str) -> QLabel:
        label = QLabel(text, self)
        label.setObjectName("SectionTitle")
        return label

    def _refresh_swatches(self) -> None:
        self.bg_btn.setText(f"背景  {self._bg_color}")
        self.bg_btn.setStyleSheet(
            f"QPushButton {{ background-color: {self._bg_color}; color: {_contrast_text(self._bg_color)};"
            f" border: 1px solid #666666; border-radius: 6px; padding: 5px 12px; min-height: 24px; }}"
            f"QPushButton:hover {{ border-color: #AAAAAA; }}"
        )
        self.fg_btn.setText(f"文字  {self._fg_color}")
        self.fg_btn.setStyleSheet(
            f"QPushButton {{ background-color: {self._bg_color}; color: {self._fg_color};"
            f" border: 1px dashed {self._fg_color}; border-radius: 6px; padding: 5px 12px; min-height: 24px; }}"
            f"QPushButton:hover {{ border-style: solid; }}"
        )

    def _set_status(self, action: str, ok: bool, message: str) -> None:
        label = self._status_labels.get(action)
        if label is None:
            return
        label.setText(message)
        label.setStyleSheet("color: #7D7D7D;" if ok else "color: #E2A55B;")

    # ---------- 字体 ----------
    def _on_font_changed(self, font: QFont) -> None:
        self.font_family_changed.emit(font.family())

    # ---------- 配色 ----------
    def _pick_bg(self) -> None:
        color = QColorDialog.getColor(QColor(self._bg_color), self, "选择背景颜色")
        if color.isValid():
            self._bg_color = color.name().upper()
            self._refresh_swatches()
            self.colors_changed.emit(self._bg_color, self._fg_color)

    def _pick_fg(self) -> None:
        color = QColorDialog.getColor(QColor(self._fg_color), self, "选择文字颜色")
        if color.isValid():
            self._fg_color = color.name().upper()
            self._refresh_swatches()
            self.colors_changed.emit(self._bg_color, self._fg_color)

    def _apply_preset(self, bg: str, fg: str) -> None:
        self._bg_color, self._fg_color = bg.upper(), fg.upper()
        self._refresh_swatches()
        self.colors_changed.emit(self._bg_color, self._fg_color)

    # ---------- 语音跟随 ----------
    def _on_speech_changed(self, _index: int = 0) -> None:
        model = self.speech_model_combo.currentData() or SPEECH_MODEL_DEFAULT
        device = self.speech_device_combo.currentData() or SPEECH_DEVICE_DEFAULT
        if model == self._speech_model and device == self._speech_device:
            return
        self._speech_model = model
        self._speech_device = device
        self.speech_settings_changed.emit(model, device)

    # ---------- 快捷键 ----------
    def _on_capture_started(self) -> None:
        if self._shortcuts is not None:
            self._shortcuts.suspend()
        btn = self.sender()
        for action, button in self._hotkey_buttons.items():
            if button is btn:
                self._set_status(action, True, "录制中：请按下新快捷键，Esc 取消")
                break

    def _on_capture_finished(self) -> None:
        if self._shortcuts is not None:
            self._shortcuts.resume()

    def _on_hotkey_captured(self, action: str, text: str) -> None:
        self._hotkeys[action] = text or ""
        self.hotkeys_changed.emit(dict(self._hotkeys))

    def update_hotkey_statuses(self, statuses: dict) -> None:
        for action, info in (statuses or {}).items():
            button = self._hotkey_buttons.get(action)
            if button is not None and button.is_capturing():
                continue
            self._set_status(action, bool(info.get("ok")), str(info.get("message", "")))

    def _reset_defaults(self) -> None:
        for btn in self._hotkey_buttons.values():
            btn.cancel_capture()
        # 字体
        blocked = self.font_combo.blockSignals(True)
        self.font_combo.setCurrentFont(QFont(DEFAULT_FONT_FAMILY))
        self.font_combo.blockSignals(blocked)
        self.font_family_changed.emit(DEFAULT_FONT_FAMILY)
        # 配色
        self._apply_preset(DEFAULT_BG_COLOR, DEFAULT_TEXT_COLOR)
        # 快捷键
        self._hotkeys = dict(DEFAULT_HOTKEYS)
        for action, text in self._hotkeys.items():
            btn = self._hotkey_buttons.get(action)
            if btn is not None:
                btn.set_hotkey(text)
        self.hotkeys_changed.emit(dict(self._hotkeys))
        # 语音跟随
        blocked_m = self.speech_model_combo.blockSignals(True)
        idx = self.speech_model_combo.findData(SPEECH_MODEL_DEFAULT)
        self.speech_model_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.speech_model_combo.blockSignals(blocked_m)
        blocked_d = self.speech_device_combo.blockSignals(True)
        idx = self.speech_device_combo.findData(SPEECH_DEVICE_DEFAULT)
        self.speech_device_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.speech_device_combo.blockSignals(blocked_d)
        if self._speech_model != SPEECH_MODEL_DEFAULT or self._speech_device != SPEECH_DEVICE_DEFAULT:
            self._speech_model = SPEECH_MODEL_DEFAULT
            self._speech_device = SPEECH_DEVICE_DEFAULT
            self.speech_settings_changed.emit(SPEECH_MODEL_DEFAULT, SPEECH_DEVICE_DEFAULT)

    def closeEvent(self, event) -> None:  # noqa: N802
        for btn in self._hotkey_buttons.values():
            btn.cancel_capture()
        if self._shortcuts is not None:
            self._shortcuts.resume()
        super().closeEvent(event)
