"""无边框、始终置顶、背景半透明的悬浮提词窗口。

关键实现口径：
- 背景透明度通过 WA_TranslucentBackground + paintEvent 自绘带 alpha 的背景实现，
  文字由子控件以不透明像素绘制，因此背景透明度与文字清晰度相互独立。
  （禁止使用 setWindowOpacity，那会把文字一起变淡。）
- 段落排版使用 QTextDocument：每个自然段一个 QTextBlock，段内行距用比例行高，
  段落间距用块底部边距（固定像素，不受窗口宽度影响）。
- 拖动/缩放直接在 Qt 事件层手动实现（不依赖系统原生移动/缩放）。
- 悬停工具条（右上角隐藏式）：鼠标移入悬浮窗时显现，提供匀速滚动开关、速度 −/＋
  与返回编辑界面的小关闭按钮；鼠标移出后自动隐藏，不干扰阅读。
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetricsF,
    QGuiApplication,
    QPainter,
    QPalette,
    QPen,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextOption,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.theme import markdown_char_format
from core.markdown_format import parse_markdown_spans
from app.settings import (
    APP_DISPLAY_NAME,
    FLOAT_H_MAX,
    SPEED_FINE_MAX,
    SPEED_MAX,
    SPEED_MIN,

    FLOAT_H_MIN,
    FLOAT_W_MAX,
    FLOAT_W_MIN,
    Settings,
    clamp_speed,
    speed_step_delta,
)
from core.cue_marks import (
    CUE_COLOR_PROPERTY_ID,
    CUE_PROPERTY_ID,
    CueSpan,
    normalize_cue_spans,
    resolve_cue_color,
)
from core.document_manager import count_chars, parse_paragraphs
from core.window_affinity import (
    is_click_through as win_is_click_through,
    set_click_through as win_set_click_through,
    set_exclude_from_capture as win_set_exclude_from_capture,
)

_BORDER_MARGIN = 7
_CORNER_MARGIN = 12  # 四角热区略大，便于拖动四角调整悬浮窗尺寸


class FloatingTextView(QTextEdit):
    """只读文本视图：把滚轮与按键交给宿主窗口处理。"""

    def __init__(self, owner: "FloatingWindow") -> None:
        super().__init__(owner)
        self._owner = owner
        self.setReadOnly(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.setAcceptRichText(False)
        self.setTextInteractionFlags(Qt.NoTextInteraction)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursorWidth(0)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAutoFillBackground(False)

        pal = self.palette()
        pal.setColor(QPalette.Base, QColor(0, 0, 0, 0))
        pal.setColor(QPalette.Window, QColor(0, 0, 0, 0))
        pal.setColor(QPalette.Text, QColor("#FFFFFF"))
        pal.setColor(QPalette.Highlight, QColor("#2A6A55"))
        pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
        self.setPalette(pal)
        self.viewport().setPalette(pal)
        self.viewport().setAutoFillBackground(False)
        self.viewport().setMouseTracking(True)
        self.setStyleSheet("QTextEdit { background: transparent; border: none; padding: 0px; margin: 0px; }")
        self.document().setDocumentMargin(0)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if self._owner.handle_key_event(event):
            event.accept()
            return
        super().keyPressEvent(event)

    def wheelEvent(self, event) -> None:  # noqa: N802
        self._owner.handle_wheel_event(event)
        event.accept()

    # 鼠标拖动 / 缩放 / 选字 / 右键菜单：直接在本控件上处理，保证 Qt 的隐式鼠标捕获持续有效
    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            pos = event.position().toPoint()
            if self._owner.begin_text_selection(pos, bool(event.modifiers() & Qt.ShiftModifier)):
                event.accept()
                return
            self._owner.begin_pointer_action(event.globalPosition().toPoint())
            event.accept()
            return
        if event.button() == Qt.RightButton:
            # 菜单由 contextMenuEvent 统一弹出，避免与系统右键事件重复
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self._owner.end_pointer_action()
            pos = event.position().toPoint()
            if not self._owner._is_corner_edges(
                self._owner._edges_at(self.viewport().mapToGlobal(pos))
            ):
                self._owner.select_word_at(pos)
            event.accept()
            return
        if event.button() == Qt.RightButton:
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._owner.is_text_selection_dragging():
            self._owner.update_text_selection(event.position().toPoint())
            event.accept()
            return
        self._owner.pointer_mouse_move(QCursor.pos())
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            if self._owner.is_text_selection_dragging():
                self._owner.end_text_selection()
            else:
                self._owner.end_pointer_action()
        event.accept()

    def contextMenuEvent(self, event) -> None:  # noqa: N802
        self._owner.show_text_context_menu(event.globalPos())
        event.accept()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._owner.reset_cursor()
        super().leaveEvent(event)


class FloatingWindow(QWidget):
    escape_pressed = Signal()
    action_requested = Signal(str)
    geometry_changed = Signal()
    hidden_event = Signal()
    exit_requested = Signal()          # 点击悬浮窗小关闭按钮：返回编辑界面（非退出程序）
    speed_step_requested = Signal(int)  # 悬停工具条速度 −/＋：请求增减的步进值
    speech_toggle_requested = Signal()  # 悬停工具条语音按钮：开启/暂停/继续/重新同步语音跟随
    resync_requested = Signal()         # 悬停工具条重新同步按钮

    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        flags = Qt.Window | Qt.FramelessWindowHint
        if settings.always_on_top:
            flags |= Qt.WindowStaysOnTopHint
        super().__init__(parent, flags)
        self._settings: Settings = settings.copy()
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_DeleteOnClose, False)
        self.setAutoFillBackground(False)
        self.setMouseTracking(True)
        self.setMinimumSize(FLOAT_W_MIN, FLOAT_H_MIN)
        self.setWindowTitle(f"{APP_DISPLAY_NAME} · 提词窗口")

        layout = QVBoxLayout(self)
        # 顶部留出 36px：容纳隐藏式悬停工具条（位于右上角、不遮挡正文）
        layout.setContentsMargins(28, 36, 28, 22)
        layout.setSpacing(0)
        self.text_view = FloatingTextView(self)
        layout.addWidget(self.text_view)

        self._speed = clamp_speed(self._settings.auto_scroll_speed)
        self._select_mode = False
        self._sel_dragging = False
        self._sel_anchor: int | None = None
        self._build_hover_controls()
        self._build_toast()
        self.set_speed_value(self._speed)
        self._speech_state = "off"
        self._click_through = False
        self._exclude_capture = bool(self._settings.exclude_from_capture)
        self.set_speech_state("off")

        self.scroll = None  # 由应用层注入 ScrollController
        self.hotkey_resolver = None  # 由应用层注入：按键事件 -> 动作名（本地回退，含改键后）
        self._allow_close = False
        self._text_key: str | None = None
        self._content_key: tuple | None = None
        self._cue_spans: list[CueSpan] = []
        self._md_spans: list = []
        self._paragraphs: list[str] = []
        self._line_height_px = 40.0
        self._gap_px = 40.0

        # 手动拖动/缩放状态
        self._manual_dragging = False
        self._manual_drag_offset = QPoint()
        self._manual_resize: tuple[Qt.Edges, QPoint, QRect] | None = None

        self._apply_style()

    # ---------- 悬停工具条 ----------
    def _build_hover_controls(self) -> None:
        self.controls = QFrame(self)
        self.controls.setObjectName("FloatControls")
        self.controls.setAttribute(Qt.WA_StyledBackground, True)
        bar = QHBoxLayout(self.controls)
        bar.setContentsMargins(6, 2, 6, 2)
        bar.setSpacing(1)

        def make_button(text: str, name: str, tooltip: str, width: int = 22) -> QPushButton:
            btn = QPushButton(text, self.controls)
            btn.setObjectName(name)
            btn.setFixedSize(width, 20)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(tooltip)
            return btn

        self.play_btn = make_button("▶", "FloatBarButton", "开始匀速滚动（F8）")
        self.speech_btn = make_button("语", "FloatBarButton", "语音跟随：已关闭（点击开启）")
        self.resync_btn = make_button("↻", "FloatBarButton", "重新同步语音定位（以当前视口段落为基准）")
        self.select_btn = make_button(
            "选", "FloatBarButton",
            "选字模式：关（点此开启后拖动鼠标选择文字；Ctrl+C 复制，右键可复制本段/全文）",
        )
        self.select_btn.setCheckable(True)
        self.speed_minus_btn = make_button("−", "FloatBarButton", "减速", 20)
        self.speed_label = QLabel(str(self._speed), self.controls)
        self.speed_label.setObjectName("FloatSpeedLabel")
        self.speed_label.setAlignment(Qt.AlignCenter)
        self.speed_label.setFixedWidth(30)
        self.speed_label.setToolTip(f"匀速滚动速度（{SPEED_MIN}–{SPEED_MAX} 像素/秒）")
        self.speed_plus_btn = make_button("+", "FloatBarButton", "加速", 20)
        self.float_close_btn = make_button("×", "FloatCloseButton", "返回编辑界面（Esc）")
        for w in (self.play_btn, self.speech_btn, self.resync_btn, self.select_btn, self.speed_minus_btn,
                  self.speed_label, self.speed_plus_btn, self.float_close_btn):
            bar.addWidget(w)
        self.controls.adjustSize()
        self.controls.hide()
        self.resync_btn.setEnabled(False)

        self.play_btn.clicked.connect(self._on_play_clicked)
        self.speech_btn.clicked.connect(self.speech_toggle_requested.emit)
        self.resync_btn.clicked.connect(self.resync_requested.emit)
        self.select_btn.clicked.connect(self._on_select_btn_clicked)
        self.speed_minus_btn.clicked.connect(lambda: self._emit_speed_step(-1))
        self.speed_plus_btn.clicked.connect(lambda: self._emit_speed_step(1))
        self.float_close_btn.clicked.connect(self.exit_requested.emit)

        self._controls_timer = QTimer(self)
        self._controls_timer.setSingleShot(True)
        self._controls_timer.setInterval(180)
        self._controls_timer.timeout.connect(self._hide_controls_if_outside)

        self.setMouseTracking(True)
        self.installEventFilter(self)
        vp = self.text_view.viewport()
        vp.installEventFilter(self)
        self.text_view.installEventFilter(self)
        self.controls.installEventFilter(self)

    def _build_toast(self) -> None:
        self.toast = QLabel("", self)
        self.toast.setObjectName("FloatToast")
        self.toast.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.toast.setAlignment(Qt.AlignCenter)
        self.toast.hide()
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(self.toast.hide)

    def show_toast(self, text: str, ms: int = 1600) -> None:
        """在悬浮窗左上角短暂显示状态提示（鼠标穿透/录制隐藏/同步等），不接收鼠标事件。"""
        self.toast.setText(text)
        self.toast.adjustSize()
        self._position_toast()
        self.toast.show()
        self.toast.raise_()
        self._toast_timer.start(int(ms))

    def _position_toast(self) -> None:
        hint = self.toast.sizeHint()
        width = min(max(hint.width() + 18, 60), max(60, self.width() - 24))
        height = max(hint.height() + 8, 24)
        self.toast.setGeometry(12, 8, width, height)

    def set_speech_state(self, state: str) -> None:
        """更新悬停工具条语音按钮的状态样式与提示。"""
        self._speech_state = state or "off"
        tips = {
            "off": "语音跟随：已关闭（点击开启）",
            "loading": "语音跟随：模型加载中…",
            "on": "语音跟随中（点击暂停）",
            "paused": "语音跟随已暂停（点击继续）",
            "manual": "手动控制中（点击重新同步恢复跟随）",
            "error": "语音跟随异常（点击重试）",
        }
        self.speech_btn.setToolTip(tips.get(self._speech_state, tips["off"]))
        self.speech_btn.setProperty("speech", self._speech_state)
        self.speech_btn.style().unpolish(self.speech_btn)
        self.speech_btn.style().polish(self.speech_btn)
        active = self._speech_state in ("on", "paused", "manual")
        self.resync_btn.setEnabled(active)
        self.resync_btn.setToolTip(
            "重新同步：以当前视口顶部段落为基准重新定位"
            if active else "语音跟随开启后可重新同步"
        )

    def current_top_block(self) -> int:
        """当前视口顶部所在段落序号（重新同步时的锚点）。"""
        doc = self.text_view.document()
        if doc is None or doc.blockCount() == 0:
            return 0
        cursor = self.text_view.cursorForPosition(QPoint(4, 2))
        return max(0, min(doc.blockCount() - 1, cursor.blockNumber()))

    # ---------- 悬浮窗内文字选择与复制（直播稿中的 AI 提示词等） ----------
    @property
    def select_mode(self) -> bool:
        return self._select_mode

    def set_select_mode(self, enabled: bool, announce: bool = False) -> None:
        """开启/关闭选字模式：开启后左键拖动选择文字，否则左键拖动仍移动窗口。"""
        enabled = bool(enabled)
        changed = enabled != self._select_mode
        self._select_mode = enabled
        if not enabled:
            self._sel_dragging = False
            self._sel_anchor = None
        btn = getattr(self, "select_btn", None)
        if btn is not None:
            btn.blockSignals(True)
            btn.setChecked(enabled)
            btn.blockSignals(False)
            btn.setToolTip(
                "选字模式：开（拖动鼠标选中文字；Ctrl+C 复制，右键可复制本段/全文；再点此处关闭选字并恢复拖动窗口）"
                if enabled else
                "选字模式：关（点此开启后拖动鼠标选择文字；Ctrl+C 复制，右键可复制本段/全文）"
            )
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if enabled:
            self.text_view.viewport().setCursor(Qt.IBeamCursor)
        else:
            self.reset_cursor()
        if changed and announce:
            self.show_toast(
                "选字模式：开（拖动选择文字，Ctrl+C 复制；再点“选”关闭）" if enabled
                else "选字模式：关（恢复左键拖动窗口）",
                2000,
            )

    def _on_select_btn_clicked(self, checked: bool) -> None:
        self.set_select_mode(bool(checked), announce=True)

    def is_text_selection_dragging(self) -> bool:
        return self._sel_dragging

    def _pause_auto_for_selection(self) -> None:
        if self.scroll is not None and getattr(self.scroll, "is_running", False):
            self.scroll.pause_auto()

    def _set_text_cursor_keep_scroll(self, cursor: QTextCursor) -> None:
        """设置视图光标但保持当前滚动位置（选字/全选不应让阅读位置跳动）。"""
        bar = self.text_view.verticalScrollBar()
        value = bar.value()
        self.text_view.setTextCursor(cursor)
        if bar.value() != value:
            bar.setValue(value)

    def begin_text_selection(self, pos: QPoint, via_shift: bool = False) -> bool:
        """在选字模式或按住 Shift 拖动时开始文字选择；返回 False 则由窗口拖动处理。"""
        if not (self._select_mode or via_shift):
            return False
        # 四角始终归缩放：即使处于选字模式或按住 Shift，拖角仍调整悬浮窗尺寸
        if self._is_corner_edges(self._edges_at(self.text_view.viewport().mapToGlobal(pos))):
            return False
        self._pause_auto_for_selection()
        self.text_view.setFocus(Qt.OtherFocusReason)
        cursor = self.text_view.cursorForPosition(pos)
        self._sel_anchor = cursor.position()
        self._sel_dragging = True
        start = QTextCursor(self.text_view.document())
        start.setPosition(self._sel_anchor)
        self._set_text_cursor_keep_scroll(start)
        self.text_view.viewport().setCursor(Qt.IBeamCursor)
        return True

    def update_text_selection(self, pos: QPoint) -> None:
        if not self._sel_dragging or self._sel_anchor is None:
            return
        target = self.text_view.cursorForPosition(pos).position()
        cursor = QTextCursor(self.text_view.document())
        cursor.setPosition(self._sel_anchor)
        cursor.setPosition(target, QTextCursor.KeepAnchor)
        self._set_text_cursor_keep_scroll(cursor)

    def end_text_selection(self) -> None:
        if not self._sel_dragging:
            return
        self._sel_dragging = False
        self._sel_anchor = None
        text = self.selection_text()
        if text:
            n = count_chars(text) or len(text)
            self.show_toast(f"已选中 {n} 字 · Ctrl+C 复制", 1500)

    def select_word_at(self, pos: QPoint) -> bool:
        """双击选词；选中后可直接 Ctrl+C 或右键复制。"""
        self._pause_auto_for_selection()
        self.text_view.setFocus(Qt.OtherFocusReason)
        cursor = self.text_view.cursorForPosition(pos)
        cursor.select(QTextCursor.WordUnderCursor)
        if not cursor.hasSelection():
            return False
        self._set_text_cursor_keep_scroll(cursor)
        n = count_chars(self.selection_text()) or len(self.selection_text())
        self.show_toast(f"已选中 {n} 字 · Ctrl+C 复制", 1500)
        return True

    def selection_text(self) -> str:
        cursor = self.text_view.textCursor()
        if not cursor.hasSelection():
            return ""
        # QTextCursor.selectedText() 以 U+2029 分隔段落，复制到剪贴板需还原为换行
        return cursor.selectedText().replace("\u2029", "\n").replace("\u2028", "\n")

    def has_selection(self) -> bool:
        return self.text_view.textCursor().hasSelection()

    def clear_selection(self) -> None:
        cursor = self.text_view.textCursor()
        if cursor.hasSelection():
            cursor.clearSelection()
            self._set_text_cursor_keep_scroll(cursor)

    def select_all_text(self) -> int:
        text = self._text_key if self._text_key is not None else self.text_view.toPlainText()
        if not text:
            self.show_toast("没有可复制的文字", 1400)
            return 0
        self._pause_auto_for_selection()
        cursor = QTextCursor(self.text_view.document())
        cursor.select(QTextCursor.Document)
        self._set_text_cursor_keep_scroll(cursor)
        n = count_chars(text) or len(text)
        self.show_toast(f"已全选 {n} 字 · Ctrl+C 复制", 1600)
        return n

    def _copy_plain_text(self, text: str, label: str = "") -> bool:
        if not text:
            return False
        QGuiApplication.clipboard().setText(text)
        n = count_chars(text) or len(text)
        suffix = f"（{label}）" if label else ""
        self.show_toast(f"已复制 {n} 字{suffix}", 1500)
        return True

    def copy_selection(self) -> int:
        """复制当前选中的文字（纯文本）；无选区时给出提示。返回复制的字符数。"""
        text = self.selection_text()
        if not text:
            self.show_toast("未选中文字：双击选词、Shift+拖动选字，或右键复制本段/全文", 2400)
            return 0
        self._copy_plain_text(text)
        return len(text)

    def copy_current_paragraph(self, pos: QPoint | None = None) -> int:
        if pos is None:
            text = self.text_view.textCursor().block().text()
        else:
            text = self.text_view.cursorForPosition(pos).block().text()
        if not text:
            self.show_toast("当前段落为空，未复制", 1400)
            return 0
        self._copy_plain_text(text, "本段")
        return len(text)

    def copy_all_text(self) -> int:
        text = self._text_key if self._text_key is not None else self.text_view.toPlainText()
        if not text:
            self.show_toast("没有可复制的文字", 1400)
            return 0
        self._copy_plain_text(text, "全文")
        return len(text)

    def build_text_context_menu(self, pos: QPoint) -> QMenu:
        """按右键点击位置构建复制菜单（pos 为视口坐标）。"""
        menu = QMenu(self)
        menu.setObjectName("FloatMenu")
        view = self.text_view
        has_sel = view.textCursor().hasSelection()
        sel_text = self.selection_text() if has_sel else ""
        sel_n = (count_chars(sel_text) or len(sel_text)) if sel_text else 0
        copy_sel = menu.addAction(
            f"复制选中文字（{sel_n} 字）" if has_sel else "复制选中文字（先选中文字）"
        )
        copy_sel.setEnabled(has_sel and bool(sel_text))
        copy_sel.triggered.connect(lambda _checked=False: self.copy_selection())

        block = view.cursorForPosition(pos).block()
        para_text = block.text()
        copy_para = menu.addAction("复制当前段落" if para_text else "复制当前段落（空）")
        copy_para.setEnabled(bool(para_text))
        copy_para.triggered.connect(lambda _checked=False, p=QPoint(pos): self.copy_current_paragraph(p))

        full_text = self._text_key if self._text_key is not None else view.toPlainText()
        full_n = (count_chars(full_text) or len(full_text)) if full_text else 0
        copy_all = menu.addAction(f"复制全文（{full_n} 字）" if full_text else "复制全文（空）")
        copy_all.setEnabled(bool(full_text))
        copy_all.triggered.connect(lambda _checked=False: self.copy_all_text())
        menu.addSeparator()

        select_all = menu.addAction("全选文字（Ctrl+A）")
        select_all.setEnabled(bool(full_text))
        select_all.triggered.connect(lambda _checked=False: self.select_all_text())
        clear = menu.addAction("取消选择")
        clear.setEnabled(has_sel)
        clear.triggered.connect(lambda _checked=False: self.clear_selection())
        return menu

    def show_text_context_menu(self, global_pos: QPoint) -> None:
        if self._sel_dragging:
            self._sel_dragging = False
            self._sel_anchor = None
        local = self.text_view.viewport().mapFromGlobal(global_pos)
        menu = self.build_text_context_menu(local)
        menu.exec(global_pos)
        menu.deleteLater()
        self.text_view.setFocus(Qt.OtherFocusReason)

    # ---------- 第三阶段：鼠标穿透 / 录制隐藏 ----------
    @property
    def click_through(self) -> bool:
        return self._click_through

    @property
    def exclude_from_capture(self) -> bool:
        return self._exclude_capture

    def set_click_through(self, enabled: bool) -> tuple[bool, str]:
        """开启/解除鼠标穿透。开启时鼠标可直接操作下方软件，需用全局热键解除。"""
        enabled = bool(enabled)
        ok, msg = win_set_click_through(int(self.winId()), enabled)
        if ok:
            self._click_through = enabled
            if enabled:
                self.set_select_mode(False, announce=False)
                self._controls_timer.stop()
                self.controls.hide()
        self.show_toast("鼠标穿透：开（按 F7 解除）" if (ok and enabled) else ("鼠标穿透：关" if ok else "鼠标穿透设置失败"), 1800)
        return ok, msg

    def set_exclude_from_capture(self, enabled: bool) -> tuple[bool, str]:
        """开启/关闭屏幕捕获排除（OBS 等捕获时不显示提词窗）。

        悬浮窗尚未显示时只记录偏好，等 showEvent 时再应用到窗口句柄。
        """
        enabled = bool(enabled)
        if not self.isVisible():
            self._exclude_capture = enabled
            return True, "录制隐藏已保存：悬浮窗显示时生效" if enabled else "录制隐藏已关闭"
        ok, msg = win_set_exclude_from_capture(int(self.winId()), enabled)
        if ok:
            self._exclude_capture = enabled
            self.show_toast("录制隐藏：开（OBS 捕获不显示）" if enabled else "录制隐藏：关", 1800)
        return ok, msg

    def _reapply_native_flags(self) -> None:
        """窗口重建/显示后恢复穿透与捕获排除设置。

        捕获排除需要同时处理“关闭”：悬浮窗隐藏期间取消录制隐藏时，窗口句柄上可能仍残留
        WDA_EXCLUDEFROMCAPTURE（0x11），再次显示必须显式写回 WDA_NONE，否则界面显示已关闭
        但 OBS 等捕获仍看不到悬浮窗。
        """
        hwnd = int(self.winId())
        if self._click_through:
            win_set_click_through(hwnd, True)
        win_set_exclude_from_capture(hwnd, self._exclude_capture)

    def is_click_through_native(self) -> bool:
        return bool(win_is_click_through(int(self.winId())))

    def _on_play_clicked(self) -> None:
        if self.scroll is not None:
            self.scroll.toggle_auto()

    def _sync_running(self, running: bool) -> None:
        self.play_btn.setText("⏸" if running else "▶")
        self.play_btn.setToolTip("暂停匀速滚动（F8）" if running else "开始匀速滚动（F8）")

    def _emit_speed_step(self, direction: int) -> None:
        """低速（≤10）按 ±1 细调，高速按 ±5 粗调。"""
        self.speed_step_requested.emit(speed_step_delta(self._speed, direction))

    def set_speed_value(self, value: int) -> None:
        value = clamp_speed(value)
        self._speed = value
        self.speed_label.setText(str(value))
        self.speed_label.setToolTip(
            f"匀速滚动速度：{value} 像素/秒（− / + 调整；1–{SPEED_FINE_MAX} 细调步进 1，以上步进 5，范围 {SPEED_MIN}–{SPEED_MAX}）"
        )
        minus_step = abs(speed_step_delta(value, -1))
        plus_step = abs(speed_step_delta(value, 1))
        self.speed_minus_btn.setToolTip(f"减速 -{minus_step} 像素/秒")
        self.speed_plus_btn.setToolTip(f"加速 +{plus_step} 像素/秒")

    def _position_controls(self) -> None:
        hint = self.controls.sizeHint()
        w = max(hint.width(), self.controls.minimumSizeHint().width())
        h = max(hint.height(), 24)
        x = max(8, self.width() - w - 10)
        y = 8
        self.controls.setGeometry(x, y, w, h)
        self.controls.raise_()

    def _show_controls(self) -> None:
        self._controls_timer.stop()
        self._position_controls()
        if not self.controls.isVisible():
            self.controls.show()
        self.controls.raise_()

    def _schedule_hide_controls(self) -> None:
        if self.controls.isVisible():
            self._controls_timer.start()

    def _hide_controls_if_outside(self) -> None:
        if not self.isVisible():
            self.controls.hide()
            return
        if not self.frameGeometry().contains(QCursor.pos()):
            self.controls.hide()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        et = event.type()
        if et == QEvent.Type.Enter:
            if self.isVisible():
                self._show_controls()
        elif et == QEvent.Type.Leave:
            self._schedule_hide_controls()
        return super().eventFilter(obj, event)

    # ---------- 对外属性 ----------
    @property
    def line_height_px(self) -> float:
        return self._line_height_px

    @property
    def paragraph_gap_px(self) -> float:
        return self._gap_px

    @property
    def paragraph_count(self) -> int:
        return len(self._paragraphs)

    @property
    def cue_spans(self) -> list[CueSpan]:
        return list(self._cue_spans)

    @property
    def settings(self) -> Settings:
        return self._settings

    def bind_scroll(self, controller) -> None:
        self.scroll = controller
        if controller is not None:
            controller.running_changed.connect(self._sync_running)
            self._sync_running(bool(controller.is_running))

    # ---------- 几何 ----------
    def apply_geometry(self, settings: Settings) -> None:
        """按配置恢复窗口位置与尺寸；越界时拉回最近的可见屏幕。"""
        w = max(FLOAT_W_MIN, min(FLOAT_W_MAX, int(settings.float_width)))
        h = max(FLOAT_H_MIN, min(FLOAT_H_MAX, int(settings.float_height)))
        primary = QGuiApplication.primaryScreen()
        if settings.float_x is None or settings.float_y is None:
            avail = primary.availableGeometry()
            x = avail.right() - w - 48
            y = avail.top() + 72
        else:
            x, y = int(settings.float_x), int(settings.float_y)

        rect = QRect(x, y, w, h)
        screen = QGuiApplication.screenAt(rect.center())
        if screen is None:
            best = None
            best_area = 0
            for sc in QGuiApplication.screens():
                inter = sc.availableGeometry().intersected(rect)
                area = max(0, inter.width()) * max(0, inter.height())
                if area > best_area:
                    best_area = area
                    best = sc
            screen = best or primary
        avail = screen.availableGeometry()
        x = min(max(x, avail.left() - w + 160), avail.right() - 160)
        y = min(max(y, avail.top()), avail.bottom() - 60)
        self.setGeometry(x, y, w, h)

    def _edges_at(self, global_pos: QPoint) -> Qt.Edges:
        local = self.mapFromGlobal(global_pos)
        m = _BORDER_MARGIN
        c = _CORNER_MARGIN
        edges = Qt.Edges()
        left, right = local.x() <= m, local.x() >= self.width() - m
        top, bottom = local.y() <= m, local.y() >= self.height() - m
        corner_left, corner_right = local.x() <= c, local.x() >= self.width() - c
        corner_top, corner_bottom = local.y() <= c, local.y() >= self.height() - c
        # 四角使用更大的热区（12px），四边仍为 7px
        if left or (corner_left and (corner_top or corner_bottom)):
            edges |= Qt.LeftEdge
        elif right or (corner_right and (corner_top or corner_bottom)):
            edges |= Qt.RightEdge
        if top or (corner_top and (corner_left or corner_right)):
            edges |= Qt.TopEdge
        elif bottom or (corner_bottom and (corner_left or corner_right)):
            edges |= Qt.BottomEdge
        return edges

    @staticmethod
    def _is_corner_edges(edges: Qt.Edges) -> bool:
        return bool(edges & (Qt.LeftEdge | Qt.RightEdge)) and bool(edges & (Qt.TopEdge | Qt.BottomEdge))

    def _cursor_for_edges(self, edges: Qt.Edges) -> Qt.CursorShape:
        horizontal = bool(edges & (Qt.LeftEdge | Qt.RightEdge))
        vertical = bool(edges & (Qt.TopEdge | Qt.BottomEdge))
        if horizontal and vertical:
            if bool(edges & Qt.LeftEdge) != bool(edges & Qt.TopEdge):
                return Qt.SizeBDiagCursor
            return Qt.SizeFDiagCursor
        if horizontal:
            return Qt.SizeHorCursor
        if vertical:
            return Qt.SizeVerCursor
        return Qt.ArrowCursor

    # ---------- 内容与样式 ----------
    def set_text(self, text: str, cue_spans: list[CueSpan] | None = None) -> None:
        """设置提词文本与不读提示片段；仅标记变化时保留当前滚动位置。"""
        raw = text or ""
        paragraphs = parse_paragraphs(raw)
        spans = normalize_cue_spans(list(cue_spans or []), paragraphs)
        content_key = (raw, tuple(spans))
        if content_key == self._content_key:
            return
        same_text = self._content_key is not None and raw == self._text_key
        old_scroll = self.text_view.verticalScrollBar().value()
        self._text_key = raw
        self._content_key = content_key
        self._paragraphs = paragraphs
        self._cue_spans = spans
        self._md_spans = parse_markdown_spans(raw)
        self._rebuild_document()
        if same_text:
            scroll_bar = self.text_view.verticalScrollBar()
            scroll_bar.setValue(min(old_scroll, scroll_bar.maximum()))

    def _rebuild_document(self) -> None:
        self._sel_dragging = False
        self._sel_anchor = None
        doc = self.text_view.document()
        doc.clear()
        doc.setDocumentMargin(0)
        doc.setUndoRedoEnabled(False)
        cursor = QTextCursor(doc)
        cursor.beginEditBlock()
        first = True
        for paragraph in self._paragraphs:
            if not first:
                cursor.insertBlock()
            first = False
            cursor.insertText(paragraph)
        cursor.endEditBlock()
        self._apply_style()
        # 新文本从顶部开始阅读：把视图光标放回开头并置零滚动条
        start_cursor = QTextCursor(doc)
        start_cursor.movePosition(QTextCursor.Start)
        self.text_view.setTextCursor(start_cursor)
        self.text_view.verticalScrollBar().setValue(0)

    def _apply_style(self) -> None:
        s = self._settings
        font = QFont(s.font_family)
        font.setPixelSize(int(s.font_size))
        metrics = QFontMetricsF(font)
        line_height = metrics.height() * float(s.line_spacing)
        gap = float(s.paragraph_spacing) * line_height
        self._line_height_px = line_height
        self._gap_px = gap

        doc = self.text_view.document()
        doc.setDocumentMargin(0)
        doc.setDefaultFont(font)

        block_fmt = QTextBlockFormat()
        block_fmt.setLineHeight(float(s.line_spacing) * 100.0, QTextBlockFormat.ProportionalHeight.value)
        block_fmt.setTopMargin(0.0)
        block_fmt.setBottomMargin(gap)
        block_fmt.setLeftMargin(0.0)
        block_fmt.setRightMargin(0.0)
        block_fmt.setTextIndent(0.0)

        char_fmt = QTextCharFormat()
        char_fmt.setFont(font)
        char_fmt.setFontLetterSpacingType(QFont.AbsoluteSpacing)
        char_fmt.setFontLetterSpacing(float(s.letter_spacing))
        char_fmt.setForeground(QColor(s.text_color))

        cursor = QTextCursor(doc)
        cursor.beginEditBlock()
        block = doc.begin()
        while block.isValid():
            QTextCursor(block).setBlockFormat(block_fmt)
            block = block.next()
        select_all = QTextCursor(doc)
        select_all.select(QTextCursor.Document)
        select_all.setCharFormat(char_fmt)
        cursor.endEditBlock()
        self._apply_markdown_formats()
        self._apply_cue_formats()
        self.text_view.viewport().update()
        self.update()

    def _apply_markdown_formats(self) -> None:
        """在基础字符格式上叠加 Markdown 原文高亮（不剥离 # / ** 等符号）。"""
        if not self._md_spans:
            return
        doc = self.text_view.document()
        s = self._settings
        edit = QTextCursor(doc)
        edit.beginEditBlock()
        for span in self._md_spans:
            block = doc.findBlockByNumber(span.para)
            if not block.isValid():
                continue
            length = len(block.text())
            start = max(0, min(length, span.start))
            end = max(start, min(length, span.end))
            if end <= start:
                continue
            cursor = QTextCursor(doc)
            cursor.setPosition(block.position() + start)
            cursor.setPosition(block.position() + end, QTextCursor.KeepAnchor)
            cursor.mergeCharFormat(
                markdown_char_format(span, int(s.font_size), s.text_color, s.bg_color)
            )
        edit.endEditBlock()

    def _apply_cue_formats(self) -> None:
        """在基础字符格式之上叠加不读提示样式（加粗 / 下划线 / 强调色）。"""
        if not self._cue_spans:
            return
        doc = self.text_view.document()
        bg = self._settings.bg_color
        edit = QTextCursor(doc)
        edit.beginEditBlock()
        for span in self._cue_spans:
            block = doc.findBlockByNumber(span.para)
            if not block.isValid():
                continue
            length = len(block.text())
            start = max(0, min(length, span.start))
            end = max(start, min(length, span.end))
            if end <= start:
                continue
            cursor = QTextCursor(doc)
            cursor.setPosition(block.position() + start)
            cursor.setPosition(block.position() + end, QTextCursor.KeepAnchor)
            fmt = QTextCharFormat()
            fmt.setProperty(CUE_PROPERTY_ID, True)
            fmt.setFontWeight(QFont.Bold if span.bold else QFont.Normal)
            fmt.setFontUnderline(bool(span.underline))
            if span.color:
                resolved = resolve_cue_color(span.color, bg)
                fmt.setProperty(CUE_COLOR_PROPERTY_ID, span.color)
                if resolved:
                    fmt.setForeground(QColor(resolved))
            cursor.mergeCharFormat(fmt)
        edit.endEditBlock()

    def apply_opacity(self, opacity: float) -> None:
        """仅调整背景不透明度并重绘，不重新排版文本。"""
        self._settings.bg_opacity = max(0.0, min(1.0, float(opacity)))
        self.update()

    def apply_settings(self, settings: Settings) -> None:
        """应用字体、行距、段距、颜色、透明度、置顶等显示配置（立即生效）。"""
        new_settings = settings.copy()
        old_top = self._settings.always_on_top
        self._settings = new_settings
        if new_settings.always_on_top != old_top:
            was_visible = self.isVisible()
            geo = self.geometry()
            self.setWindowFlag(Qt.WindowStaysOnTopHint, new_settings.always_on_top)
            self.setGeometry(geo)
            if was_visible:
                self.show()
        self._apply_style()

    # ---------- 滚动交互 ----------
    def handle_wheel_event(self, event) -> None:
        if self.scroll is None:
            return
        pixel = event.pixelDelta().y()
        if pixel:
            delta = -float(pixel)
        else:
            angle = event.angleDelta().y()
            delta = -float(angle) / 120.0 * 3.0 * self._line_height_px
        if abs(delta) > 0.01:
            self.scroll.scroll_by_pixels(delta)

    def handle_key_event(self, event) -> bool:
        key = event.key()
        mods = event.modifiers()
        ctrl = bool(mods & Qt.ControlModifier)
        alt = bool(mods & Qt.AltModifier)

        if key == Qt.Key_Escape and not ctrl and not alt:
            self.escape_pressed.emit()
            return True
        if ctrl and not alt:
            if key == Qt.Key_C:
                self.copy_selection()
                return True
            if key == Qt.Key_A:
                self.select_all_text()
                return True
        if self.scroll is not None and not ctrl and not alt:
            if key == Qt.Key_Up:
                self.scroll.scroll_lines(-1)
                return True
            if key == Qt.Key_Down:
                self.scroll.scroll_lines(1)
                return True
            if key == Qt.Key_PageUp:
                self.scroll.scroll_page(-1)
                return True
            if key == Qt.Key_PageDown:
                self.scroll.scroll_page(1)
                return True
            if key == Qt.Key_Space:
                self.scroll.space_pressed()
                return True
        if self.scroll is not None and not alt and key in (Qt.Key_Home, Qt.Key_End):
            if key == Qt.Key_Home:
                self.scroll.scroll_top()
            else:
                self.scroll.scroll_end()
            return True
        # 其余按键（F8/F9/F10、Ctrl+↑/↓ 以及用户改键后的组合）通过映射解析，
        # 作为全局热键注册失败或未设置时的窗口内回退。
        if self.hotkey_resolver is not None:
            action = self.hotkey_resolver(event)
            if action:
                self.action_requested.emit(action)
                return True
        return False

    # ---------- 鼠标拖动与缩放（无需原生标题栏） ----------
    def begin_pointer_action(self, global_pos: QPoint) -> None:
        if self._manual_dragging or self._manual_resize is not None:
            return
        edges = self._edges_at(global_pos)
        if edges:
            self._manual_resize = (edges, global_pos, QRect(self.geometry()))
            self._update_cursor(edges)
            return
        self._manual_dragging = True
        self._manual_drag_offset = global_pos - self.frameGeometry().topLeft()

    def pointer_mouse_move(self, global_pos: QPoint) -> None:
        if self._manual_dragging:
            self.move(global_pos - self._manual_drag_offset)
            return
        if self._manual_resize is not None:
            self._perform_manual_resize(global_pos)
            return
        self._update_cursor(self._edges_at(global_pos))

    def end_pointer_action(self) -> None:
        self._manual_dragging = False
        self._manual_resize = None

    def reset_cursor(self) -> None:
        self.text_view.viewport().setCursor(Qt.ArrowCursor)

    def _update_cursor(self, edges: Qt.Edges) -> None:
        if edges:
            shape = self._cursor_for_edges(edges)
        elif self._select_mode or bool(QGuiApplication.keyboardModifiers() & Qt.ShiftModifier):
            shape = Qt.IBeamCursor
        else:
            shape = Qt.ArrowCursor
        self.text_view.viewport().setCursor(shape)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.begin_pointer_action(event.globalPosition().toPoint())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self.pointer_mouse_move(QCursor.pos())
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton:
            self.end_pointer_action()
        event.accept()

    def _perform_manual_resize(self, gp: QPoint) -> None:
        assert self._manual_resize is not None
        edges, start_gp, start_geo = self._manual_resize
        dx = gp.x() - start_gp.x()
        dy = gp.y() - start_gp.y()
        geo = QRect(start_geo)
        min_w, min_h = self.minimumWidth(), self.minimumHeight()
        if edges & Qt.LeftEdge:
            new_left = min(geo.left() + dx, geo.right() - min_w + 1)
            geo.setLeft(new_left)
        if edges & Qt.RightEdge:
            geo.setRight(max(geo.right() + dx, geo.left() + min_w - 1))
        if edges & Qt.TopEdge:
            new_top = min(geo.top() + dy, geo.bottom() - min_h + 1)
            geo.setTop(new_top)
        if edges & Qt.BottomEdge:
            geo.setBottom(max(geo.bottom() + dy, geo.top() + min_h - 1))
        self.setGeometry(geo)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        s = self._settings
        bg = QColor(s.bg_color)
        bg.setAlphaF(max(0.0, min(1.0, float(s.bg_opacity))))
        painter.fillRect(self.rect(), bg)
        luminance = 0.299 * bg.red() + 0.587 * bg.green() + 0.114 * bg.blue()
        border = QColor(255, 255, 255, 46) if luminance < 128 else QColor(0, 0, 0, 46)
        pen = QPen(border)
        pen.setWidth(1)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
        painter.end()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._position_controls()
        self._position_toast()
        self._reapply_native_flags()
        self.text_view.setFocus(Qt.OtherFocusReason)

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self._manual_dragging = False
        self._manual_resize = None
        self._controls_timer.stop()
        self._toast_timer.stop()
        self.controls.hide()
        self.toast.hide()
        self.set_select_mode(False, announce=False)
        self._sel_dragging = False
        self._sel_anchor = None
        self.clear_selection()
        self.hidden_event.emit()

    def moveEvent(self, event) -> None:  # noqa: N802
        super().moveEvent(event)
        self.geometry_changed.emit()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._position_controls()
        self._position_toast()
        self.geometry_changed.emit()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._allow_close:
            event.accept()
            return
        # Alt+F4 等关闭动作等价于隐藏，保持程序与配置继续可用
        event.ignore()
        self.hide()

    def allow_close(self) -> None:
        self._allow_close = True
