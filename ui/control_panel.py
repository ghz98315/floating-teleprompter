"""控制面板：字号 / 行距 / 段距 / 字距 / 速度 / 不透明度 / 滚动模式 / 操作按钮。

仅负责控件与信号，不包含业务逻辑；数值范围与 app.settings 保持一致。
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from app.settings import (
    FONT_SIZE_MAX,
    FONT_SIZE_MIN,
    LETTER_SPACING_MAX,
    LETTER_SPACING_MIN,
    LINE_SPACING_MAX,
    LINE_SPACING_MIN,
    OPACITY_MAX,
    OPACITY_MIN,
    PARAGRAPH_MAX,
    PARAGRAPH_MIN,
    SPEED_FINE_MAX,
    SPEED_FINE_STEP,
    SPEED_MAX,
    SPEED_MIN,
    SPEED_STEP,
)


class StepperRow(QWidget):
    """名称 + [-] 数值 [+] 的步进控件。"""

    value_changed = Signal(float)

    def __init__(self, title: str, minimum: float, maximum: float, step: float,
                 decimals: int = 0, parent=None,
                 fine_step: float | None = None, fine_max: float | None = None) -> None:
        super().__init__(parent)
        self._min = float(minimum)
        self._max = float(maximum)
        self._step = float(step)
        self._decimals = decimals
        self._fine_step = float(fine_step) if fine_step is not None else None
        self._fine_max = float(fine_max) if fine_max is not None else None
        self._value = self._min

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.title_label = QLabel(title, self)
        self.title_label.setMinimumWidth(44)
        layout.addWidget(self.title_label)
        layout.addStretch(1)

        self.minus_btn = QPushButton("−", self)
        self.minus_btn.setObjectName("StepButton")
        self.minus_btn.setCursor(Qt.PointingHandCursor)
        self.minus_btn.setFocusPolicy(Qt.NoFocus)
        layout.addWidget(self.minus_btn)

        self.value_label = QLabel(self._format(self._value), self)
        self.value_label.setAlignment(Qt.AlignCenter)
        self.value_label.setFixedWidth(46)
        layout.addWidget(self.value_label)

        self.plus_btn = QPushButton("+", self)
        self.plus_btn.setObjectName("StepButton")
        self.plus_btn.setCursor(Qt.PointingHandCursor)
        self.plus_btn.setFocusPolicy(Qt.NoFocus)
        layout.addWidget(self.plus_btn)

        self.minus_btn.clicked.connect(lambda: self._step_by(-1))
        self.plus_btn.clicked.connect(lambda: self._step_by(1))
        self._refresh_buttons()

    def _format(self, value: float) -> str:
        if self._decimals <= 0:
            return str(int(round(value)))
        return f"{value:.{self._decimals}f}"

    def _effective_fine_max(self) -> float:
        fm = self._fine_max if self._fine_max is not None else self._min
        return max(self._min, min(self._max, fm))

    def _snap(self, value: float) -> float:
        value = max(self._min, min(self._max, float(value)))
        if self._fine_step is None:
            steps = round((value - self._min) / self._step)
            value = self._min + steps * self._step
        else:
            fm = self._effective_fine_max()
            if value <= fm:
                steps = round((value - self._min) / self._fine_step)
                value = min(fm, self._min + steps * self._fine_step)
            else:
                steps = round((value - fm) / self._step)
                value = fm + steps * self._step
        value = max(self._min, min(self._max, value))
        return round(value, 4)

    def _refresh_buttons(self) -> None:
        self.minus_btn.setEnabled(self._value > self._min + 1e-9)
        self.plus_btn.setEnabled(self._value < self._max - 1e-9)

    def value(self) -> float:
        return self._value

    def set_value(self, value: float, emit: bool = False) -> None:
        new_value = self._snap(value)
        changed = abs(new_value - self._value) > 1e-9
        self._value = new_value
        self.value_label.setText(self._format(new_value))
        self._refresh_buttons()
        if changed and emit:
            self.value_changed.emit(new_value)

    def _step_by(self, direction: int) -> None:
        if self._fine_step is None:
            target = self._value + direction * self._step
        else:
            fm = self._effective_fine_max()
            if direction > 0:
                target = min(fm, self._value + self._fine_step) if self._value < fm - 1e-9 else self._value + self._step
            else:
                target = max(fm, self._value - self._step) if self._value > fm + 1e-9 else self._value - self._fine_step
        self.set_value(target, emit=True)


class ControlPanel(QWidget):
    font_size_changed = Signal(int)
    line_spacing_changed = Signal(float)
    paragraph_spacing_changed = Signal(float)
    letter_spacing_changed = Signal(float)
    speed_changed = Signal(int)
    opacity_changed = Signal(float)
    mode_changed = Signal(str)
    start_requested = Signal()
    pause_requested = Signal()
    top_requested = Signal()
    pin_toggled = Signal(bool)
    hide_requested = Signal()
    settings_requested = Signal()
    speech_toggle_requested = Signal()
    speech_resync_requested = Signal()
    click_through_toggled = Signal(bool)
    exclude_capture_toggled = Signal(bool)

    _SPEECH_BUTTON_TEXT = {
        "off": "开启语音",
        "loading": "加载中…",
        "on": "暂停跟随",
        "paused": "继续跟随",
        "manual": "重新同步",
        "error": "重试",
    }
    _SPEECH_STATE_TEXT = {
        "off": "语音跟随已关闭",
        "loading": "语音模型加载中…",
        "on": "语音跟随中",
        "paused": "语音跟随已暂停",
        "manual": "手动控制中",
        "error": "语音跟随不可用",
    }

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("ControlPanel")
        self.setFixedWidth(296)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 10, 16, 10)
        root.setSpacing(7)

        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        title = QLabel("FLOATING PROMPTER", self)
        title.setObjectName("PanelTitle")
        self.link_label = QLabel("↔ 左侧实时预览", self)
        self.link_label.setObjectName("HintLabel")
        self.link_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.link_label.setToolTip("右侧的字号 / 行距 / 段距 / 字距 / 配色 / 不透明度会实时显示在左侧编辑区")
        title_row.addWidget(title)
        title_row.addStretch(1)
        title_row.addWidget(self.link_label)
        root.addLayout(title_row)

        line = QFrame(self)
        line.setObjectName("HLine")
        line.setFrameShape(QFrame.NoFrame)
        line.setFixedHeight(1)
        root.addWidget(line)

        # 字号 / 行距 / 段距 / 字距 / 速度
        self.font_size_row = StepperRow("字号", FONT_SIZE_MIN, FONT_SIZE_MAX, 1, 0, self)
        self.line_spacing_row = StepperRow("行距", LINE_SPACING_MIN, LINE_SPACING_MAX, 0.1, 1, self)
        self.paragraph_row = StepperRow("段距", PARAGRAPH_MIN, PARAGRAPH_MAX, 0.1, 1, self)
        self.paragraph_row.setToolTip("段落间距 = N 倍逻辑行高（0.0 为紧贴，默认 0.6，范围 0–2.0）")
        self.letter_row = StepperRow("字距", LETTER_SPACING_MIN, LETTER_SPACING_MAX, 0.5, 1, self)
        self.letter_row.setToolTip("字符间距（像素）：正值加宽、负值收紧，默认 0.0，范围 -2.0–10.0")
        self.speed_row = StepperRow("速度", SPEED_MIN, SPEED_MAX, SPEED_STEP, 0, self,
                                    fine_step=SPEED_FINE_STEP, fine_max=SPEED_FINE_MAX)
        self.speed_row.setToolTip(f"匀速滚动速度，单位：像素/秒（{SPEED_MIN}–{SPEED_MAX}；1–10 细调步进 1，10 以上步进 {SPEED_STEP}）")
        for row in (self.font_size_row, self.line_spacing_row, self.paragraph_row,
                    self.letter_row, self.speed_row):
            root.addWidget(row)

        # 背景不透明度
        opacity_row = QWidget(self)
        opacity_layout = QHBoxLayout(opacity_row)
        opacity_layout.setContentsMargins(0, 0, 0, 0)
        opacity_layout.setSpacing(6)
        opacity_label = QLabel("不透明度", opacity_row)
        opacity_label.setMinimumWidth(44)
        opacity_layout.addWidget(opacity_label)
        self.opacity_slider = QSlider(Qt.Horizontal, opacity_row)
        self.opacity_slider.setObjectName("OpacitySlider")
        self.opacity_slider.setRange(int(round(OPACITY_MIN * 100)), int(round(OPACITY_MAX * 100)))
        self.opacity_slider.setSingleStep(5)
        self.opacity_slider.setPageStep(10)
        self.opacity_slider.setFocusPolicy(Qt.NoFocus)
        opacity_layout.addWidget(self.opacity_slider, 1)
        self.opacity_value_label = QLabel("85%", opacity_row)
        self.opacity_value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.opacity_value_label.setFixedWidth(40)
        opacity_layout.addWidget(self.opacity_value_label)
        root.addWidget(opacity_row)

        # 滚动模式
        mode_row = QHBoxLayout()
        mode_row.setSpacing(8)
        self.manual_btn = QPushButton("手动滚动", self)
        self.manual_btn.setObjectName("ModeButton")
        self.manual_btn.setCheckable(True)
        self.manual_btn.setCursor(Qt.PointingHandCursor)
        self.auto_btn = QPushButton("自动滚动", self)
        self.auto_btn.setObjectName("ModeButton")
        self.auto_btn.setCheckable(True)
        self.auto_btn.setCursor(Qt.PointingHandCursor)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_group.addButton(self.manual_btn)
        self.mode_group.addButton(self.auto_btn)
        mode_row.addWidget(self.manual_btn, 1)
        mode_row.addWidget(self.auto_btn, 1)
        root.addLayout(mode_row)

        # 语音跟随（第二阶段）
        speech_row = QHBoxLayout()
        speech_row.setSpacing(6)
        speech_title = QLabel("语音跟随", self)
        speech_title.setMinimumWidth(44)
        speech_title.setToolTip("麦克风识别讲解内容，自动定位到逐字稿对应段落并平滑滚动；关闭时不占用识别资源")
        speech_row.addWidget(speech_title)
        self.speech_state_label = QLabel("语音跟随已关闭", self)
        self.speech_state_label.setObjectName("SpeechStateLabel")
        self.speech_state_label.setProperty("speechState", "off")
        self.speech_state_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        speech_row.addWidget(self.speech_state_label, 1)
        self.resync_btn = QPushButton("↻", self)
        self.resync_btn.setObjectName("PanelIconButton")
        self.resync_btn.setFixedWidth(28)
        self.resync_btn.setCursor(Qt.PointingHandCursor)
        self.resync_btn.setFocusPolicy(Qt.NoFocus)
        self.resync_btn.setToolTip("重新同步：以当前视口顶部段落为基准重新定位")
        self.resync_btn.setEnabled(False)
        speech_row.addWidget(self.resync_btn)
        self.speech_btn = QPushButton("开启语音", self)
        self.speech_btn.setObjectName("PanelSmallButton")
        self.speech_btn.setCursor(Qt.PointingHandCursor)
        self.speech_btn.setFocusPolicy(Qt.NoFocus)
        self.speech_btn.setMinimumWidth(74)
        self.speech_btn.setToolTip("开启语音跟随：需要麦克风；首次使用会加载/下载识别模型")
        speech_row.addWidget(self.speech_btn)
        root.addLayout(speech_row)

        # 录制辅助（第三阶段）：鼠标穿透 / 录制隐藏
        aux_row = QHBoxLayout()
        aux_row.setSpacing(6)
        self.click_through_btn = QPushButton("鼠标穿透 F7", self)
        self.click_through_btn.setObjectName("AuxButton")
        self.click_through_btn.setCheckable(True)
        self.click_through_btn.setCursor(Qt.PointingHandCursor)
        self.click_through_btn.setFocusPolicy(Qt.NoFocus)
        self.click_through_btn.setToolTip("开启后鼠标直接操作提词窗下方的软件；按 F7 或再次操作解除")
        self.exclude_btn = QPushButton("录制隐藏", self)
        self.exclude_btn.setObjectName("AuxButton")
        self.exclude_btn.setCheckable(True)
        self.exclude_btn.setCursor(Qt.PointingHandCursor)
        self.exclude_btn.setFocusPolicy(Qt.NoFocus)
        self.exclude_btn.setToolTip("在 OBS 等屏幕/窗口捕获中隐藏提词窗（Windows 10 2004+）")
        aux_row.addWidget(self.click_through_btn, 1)
        aux_row.addWidget(self.exclude_btn, 1)
        root.addLayout(aux_row)

        # 开始 / 暂停 / 回到顶部
        action_row = QHBoxLayout()
        action_row.setSpacing(6)
        self.start_btn = QPushButton("开始", self)
        self.pause_btn = QPushButton("暂停", self)
        self.top_btn = QPushButton("回到顶部", self)
        for btn in (self.start_btn, self.pause_btn, self.top_btn):
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.NoFocus)
            action_row.addWidget(btn, 1)
        root.addLayout(action_row)

        # 置顶 / 隐藏 / 设置
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(6)
        self.pin_btn = QPushButton("置顶", self)
        self.pin_btn.setObjectName("PinButton")
        self.pin_btn.setCheckable(True)
        self.hide_btn = QPushButton("隐藏", self)
        self.settings_btn = QPushButton("设置", self)
        for btn in (self.pin_btn, self.hide_btn, self.settings_btn):
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFocusPolicy(Qt.NoFocus)
            bottom_row.addWidget(btn, 1)
        root.addLayout(bottom_row)

        root.addStretch(1)

        self.hint_label = QLabel("F8 匀速 · F9 回顶 · F10 显隐 · F7 穿透 · Esc 返回", self)
        self.hint_label.setObjectName("HintLabel")
        self.hint_label.setWordWrap(True)
        root.addWidget(self.hint_label)

        self.warn_label = QLabel("", self)
        self.warn_label.setObjectName("WarnLabel")
        self.warn_label.setWordWrap(True)
        self.warn_label.setVisible(False)
        root.addWidget(self.warn_label)

        # 信号
        self.font_size_row.value_changed.connect(lambda v: self.font_size_changed.emit(int(round(v))))
        self.line_spacing_row.value_changed.connect(lambda v: self.line_spacing_changed.emit(round(float(v), 2)))
        self.paragraph_row.value_changed.connect(lambda v: self.paragraph_spacing_changed.emit(round(float(v), 1)))
        self.letter_row.value_changed.connect(lambda v: self.letter_spacing_changed.emit(round(float(v), 1)))
        self.speed_row.value_changed.connect(lambda v: self.speed_changed.emit(int(round(v))))
        self.opacity_slider.valueChanged.connect(self._on_opacity_slider)
        self.manual_btn.clicked.connect(lambda: self.mode_changed.emit("manual"))
        self.auto_btn.clicked.connect(lambda: self.mode_changed.emit("auto"))
        self.start_btn.clicked.connect(self.start_requested.emit)
        self.pause_btn.clicked.connect(self.pause_requested.emit)
        self.top_btn.clicked.connect(self.top_requested.emit)
        self.pin_btn.toggled.connect(self.pin_toggled.emit)
        self.hide_btn.clicked.connect(self.hide_requested.emit)
        self.settings_btn.clicked.connect(self.settings_requested.emit)
        self.speech_btn.clicked.connect(self.speech_toggle_requested.emit)
        self.resync_btn.clicked.connect(self.speech_resync_requested.emit)
        self.click_through_btn.toggled.connect(self.click_through_toggled.emit)
        self.exclude_btn.toggled.connect(self.exclude_capture_toggled.emit)

    # ---------- 外部同步（不发出信号） ----------
    def _on_opacity_slider(self, value: int) -> None:
        self.opacity_value_label.setText(f"{value}%")
        self.opacity_changed.emit(round(value / 100.0, 2))

    def load_from(self, settings) -> None:
        self.font_size_row.set_value(settings.font_size)
        self.line_spacing_row.set_value(settings.line_spacing)
        self.paragraph_row.set_value(settings.paragraph_spacing)
        self.letter_row.set_value(settings.letter_spacing)
        self.speed_row.set_value(settings.auto_scroll_speed)
        blocked = self.opacity_slider.blockSignals(True)
        value = int(round(settings.bg_opacity * 100))
        self.opacity_slider.setValue(max(self.opacity_slider.minimum(), min(self.opacity_slider.maximum(), value)))
        self.opacity_value_label.setText(f"{self.opacity_slider.value()}%")
        self.opacity_slider.blockSignals(blocked)
        blocked = self.pin_btn.blockSignals(True)
        self.pin_btn.setChecked(bool(settings.always_on_top))
        self.pin_btn.blockSignals(blocked)
        blocked = self.exclude_btn.blockSignals(True)
        self.exclude_btn.setChecked(bool(getattr(settings, "exclude_from_capture", False)))
        self.exclude_btn.blockSignals(blocked)
        self.set_mode(settings.scroll_mode)

    def set_mode(self, mode: str) -> None:
        btn = self.auto_btn if mode == "auto" else self.manual_btn
        if not btn.isChecked():
            btn.setChecked(True)

    def set_font_size(self, value: int) -> None:
        self.font_size_row.set_value(value)

    def set_speed(self, value: int) -> None:
        self.speed_row.set_value(value)

    # ---------- 语音跟随 / 录制辅助状态同步 ----------
    def set_speech_state(self, state: str, detail: str = "") -> None:
        state = state or "off"
        self.speech_state_label.setText(self._SPEECH_STATE_TEXT.get(state, state))
        self.speech_state_label.setProperty("speechState", state)
        self.speech_state_label.setToolTip(detail or self._SPEECH_STATE_TEXT.get(state, ""))
        self.speech_state_label.style().unpolish(self.speech_state_label)
        self.speech_state_label.style().polish(self.speech_state_label)
        self.speech_btn.setText(self._SPEECH_BUTTON_TEXT.get(state, "开启语音"))
        self.speech_btn.setEnabled(state != "loading")
        self.speech_btn.setToolTip(detail or {
            "off": "开启语音跟随：需要麦克风；首次使用会加载/下载识别模型",
            "loading": "正在加载语音模型 / 打开麦克风…",
            "on": "点击暂停语音跟随（保留模型与阅读位置）",
            "paused": "点击继续语音跟随",
            "manual": "用户手动滚动后进入手动控制；点击以当前视口段落重新同步",
            "error": "语音跟随异常：查看提示后点击重试",
        }.get(state, ""))
        self.resync_btn.setEnabled(state in ("on", "paused", "manual"))

    def set_click_through(self, checked: bool) -> None:
        blocked = self.click_through_btn.blockSignals(True)
        self.click_through_btn.setChecked(bool(checked))
        self.click_through_btn.blockSignals(blocked)

    def set_exclude_capture(self, checked: bool) -> None:
        blocked = self.exclude_btn.blockSignals(True)
        self.exclude_btn.setChecked(bool(checked))
        self.exclude_btn.blockSignals(blocked)

    def set_capture_exclusion_supported(self, supported: bool, message: str = "") -> None:
        self.exclude_btn.setEnabled(bool(supported))
        if not supported and message:
            self.exclude_btn.setToolTip(message)

    def set_hotkey_status(self, messages: list[str]) -> None:
        if messages:
            self.warn_label.setText("快捷键：" + "；".join(messages))
            self.warn_label.setVisible(True)
            self.hint_label.setVisible(False)  # 有冲突提示时让位，避免最小窗口下拥挤
        else:
            self.warn_label.setVisible(False)
            self.warn_label.setText("")
            self.hint_label.setVisible(True)
