"""文本编辑区：粘贴、修改、导入结果的承载控件，并作为右侧显示设置的实时预览。

设计口径：
- 使用 QTextEdit（关闭富文本粘贴，保持纯文本语义）：其 QTextDocument 完整布局才支持
  行距（ProportionalHeight）与段距（bottomMargin），与悬浮窗保持同一套排版口径。
- 字体族 / 字号 / 字距通过控件字体（文档默认字体）应用；文字色、背景色由调色板与
  控件级样式表应用，背景色按“不透明度 × 主窗口底色”合成，尽量贴近悬浮窗观感。
- 仅在块格式与目标不一致时才改写块格式，并且一次 beginEditBlock 合并为一条撤销步骤；
  新建段落、粘贴多行文本会继承当前块格式，因此日常输入不会反复产生格式撤销记录。
- 编辑器内 Ctrl+Z / Ctrl+Y 会跳过“纯格式”撤销步骤，直接撤销文本修改；若撤销到底只剩
  格式步骤，则重新应用当前预览排版，避免预览样式被撤销掉。
"""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QKeySequence,
    QPalette,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
    QTextOption,
)
from PySide6.QtWidgets import QTextEdit

from app.settings import Settings
from app.theme import COLORS, markdown_char_format
from core.cue_marks import (
    CUE_COLOR_AUTO,
    CUE_COLOR_PROPERTY_ID,
    CUE_PROPERTY_ID,
    CueSpan,
    merge_cue_spans,
    normalize_cue_color,
    normalize_cue_spans,
    resolve_cue_color,
)
from core.document_manager import parse_paragraphs
from core.markdown_format import parse_markdown_spans


@dataclass(frozen=True)
class _CueStyle:
    """不读提示的样式状态（编辑器内部使用）。"""

    bold: bool = False
    underline: bool = False
    color: str | None = None

    @property
    def is_styled(self) -> bool:
        return bool(self.bold or self.underline or self.color is not None)


def _blend(top: QColor, bottom: QColor, alpha: float) -> QColor:
    """把 top 以 alpha 叠加在 bottom 上，返回不透明合成色。"""
    alpha = max(0.0, min(1.0, float(alpha)))
    return QColor(
        round(top.red() * alpha + bottom.red() * (1.0 - alpha)),
        round(top.green() * alpha + bottom.green() * (1.0 - alpha)),
        round(top.blue() * alpha + bottom.blue() * (1.0 - alpha)),
    )


def _mix(a: QColor, b: QColor, ratio: float) -> QColor:
    """a 占 ratio、b 占 1-ratio 的混色。"""
    ratio = max(0.0, min(1.0, float(ratio)))
    return QColor(
        round(a.red() * ratio + b.red() * (1.0 - ratio)),
        round(a.green() * ratio + b.green() * (1.0 - ratio)),
        round(a.blue() * ratio + b.blue() * (1.0 - ratio)),
    )


class TextEditor(QTextEdit):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("TextEditor")
        self.setAcceptRichText(False)  # 只接收纯文本，粘贴不携带外部样式
        self.setPlaceholderText(
            "在此粘贴或输入逐字稿……\n\n"
            "每个非空行视为一个自然段；右侧的字号 / 行距 / 段距 / 字距 / 配色会实时联动显示在本区域。\n"
            "选中文字或整行后，点上方「标记不读」可加粗 / 变色 / 下划线（时间线、场控提醒等不读内容）。"
        )
        self.setLineWrapMode(QTextEdit.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.setTabChangesFocus(True)
        self.setUndoRedoEnabled(True)
        self.setAttribute(Qt.WA_InputMethodEnabled, True)

        self._settings: Settings | None = None
        self._style_key: tuple | None = None
        self._cue_bg_color: str | None = None
        self._md_spans: list = []
        self._md_style_key: tuple | None = None

    # ---------- 文本读写 ----------
    def set_plain_text(self, text: str, cue_spans: list[CueSpan] | None = None) -> None:
        """设置纯文本并（可选）恢复不读提示标记；整体加载不进入撤销栈。"""
        raw = text or ""
        self.setPlainText(raw)
        self._cue_bg_color = None
        if self._settings is not None:
            self.apply_settings(self._settings)
        spans = normalize_cue_spans(cue_spans or [], parse_paragraphs(raw)) if raw else []
        doc = self.document()
        doc.setUndoRedoEnabled(False)
        try:
            if spans:
                self._write_cue_spans(spans)
        finally:
            doc.setUndoRedoEnabled(True)
        if self._settings is not None:
            self._cue_bg_color = self._settings.bg_color
            self.apply_markdown_formats()

    def get_text(self) -> str:
        return self.toPlainText()

    # ---------- 不读提示标记（加粗 / 颜色 / 下划线） ----------
    def get_cue_spans(self) -> list[CueSpan]:
        """从文档字符格式提取当前全部不读提示片段（段落序号 + 段内范围 + 样式）。"""
        doc = self.document()
        spans: list[CueSpan] = []
        para = -1
        block = doc.begin()
        while block.isValid():
            raw = block.text()
            stripped = raw.strip()
            if stripped:
                para += 1
                lead = len(raw) - len(raw.lstrip())
                text_start = block.position() + lead
                text_end = text_start + len(stripped)
                it = block.begin()
                while not it.atEnd():
                    frag = it.fragment()
                    if frag.isValid():
                        fs = frag.position()
                        fe = fs + frag.length()
                        start = max(fs, text_start)
                        end = min(fe, text_end)
                        if end > start:
                            cf = frag.charFormat()
                            if bool(cf.property(CUE_PROPERTY_ID)):
                                bold = int(cf.fontWeight()) >= int(QFont.Bold)
                                underline = bool(cf.fontUnderline())
                                raw_color = cf.property(CUE_COLOR_PROPERTY_ID)
                                color = normalize_cue_color(raw_color) if raw_color is not None else None
                                if bold or underline or color is not None:
                                    spans.append(CueSpan(para, start - text_start, end - text_start,
                                                         bold, underline, color))
                    it += 1
            block = block.next()
        return merge_cue_spans(spans)

    def current_cue_state(self) -> dict:
        """当前选区起点（无选区时为光标所在字符）的不读提示状态，用于同步工具栏。"""
        style = self._target_style()
        return {
            "cue": style.is_styled,
            "bold": style.bold,
            "underline": style.underline,
            "color": style.color,
        }

    def mark_cue_selection(self) -> bool:
        """把选区（未选中时为光标所在整行）标记为“不读提示”：加粗 + 强调色 + 下划线。"""
        return self._apply_style_to_selection(_CueStyle(True, True, CUE_COLOR_AUTO))

    def toggle_cue_bold(self) -> bool:
        style = self._target_style()
        return self._apply_style_to_selection(_CueStyle(not style.bold, style.underline, style.color))

    def toggle_cue_underline(self) -> bool:
        style = self._target_style()
        return self._apply_style_to_selection(_CueStyle(style.bold, not style.underline, style.color))

    def set_cue_color(self, color: str | None) -> bool:
        """修改不读提示颜色：'auto' 随背景适配，'#RRGGBB' 自定义，None 恢复正文色。"""
        style = self._target_style()
        return self._apply_style_to_selection(_CueStyle(style.bold, style.underline, normalize_cue_color(color)))

    def clear_cue_selection(self) -> bool:
        """清除选区（或当前整行）的不读提示样式，恢复普通正文。"""
        return self._apply_style_to_selection(_CueStyle(False, False, None))

    def _target_style(self) -> _CueStyle:
        ranges = self._selection_targets()
        if not ranges:
            return _CueStyle()
        return self._style_at(ranges[0][0])

    def _selection_targets(self) -> list[tuple[int, int]]:
        """应用格式的目标区间：有选区按选区（按段裁掉换行符），无选区取光标所在整行。"""
        doc = self.document()
        cur = self.textCursor()
        if cur.hasSelection():
            sel_start, sel_end = cur.selectionStart(), cur.selectionEnd()
        else:
            block = cur.block()
            sel_start = block.position()
            sel_end = block.position() + len(block.text())
        if sel_end <= sel_start:
            return []
        targets: list[tuple[int, int]] = []
        block = doc.findBlock(sel_start)
        while block.isValid() and block.position() < sel_end:
            b_start = block.position()
            b_end = b_start + len(block.text())
            start = max(sel_start, b_start)
            end = min(sel_end, b_end)
            if end > start:
                targets.append((start, end))
            block = block.next()
        return targets

    def _style_at(self, position: int) -> _CueStyle:
        doc = self.document()
        if position < 0 or position >= doc.characterCount() - 1:
            return _CueStyle()
        cursor = QTextCursor(doc)
        cursor.setPosition(position)
        cursor.movePosition(QTextCursor.NextCharacter, QTextCursor.KeepAnchor)
        cf = cursor.charFormat()
        if not bool(cf.property(CUE_PROPERTY_ID)):
            return _CueStyle()
        raw_color = cf.property(CUE_COLOR_PROPERTY_ID)
        return _CueStyle(
            bold=int(cf.fontWeight()) >= int(QFont.Bold),
            underline=bool(cf.fontUnderline()),
            color=normalize_cue_color(raw_color) if raw_color is not None else None,
        )

    def _char_format(self, bold: bool, underline: bool, color: str | None) -> QTextCharFormat:
        fmt = QTextCharFormat()
        color = normalize_cue_color(color)
        if not (bold or underline or color is not None):
            return fmt
        fmt.setProperty(CUE_PROPERTY_ID, True)
        fmt.setFontWeight(QFont.Bold if bold else QFont.Normal)
        fmt.setFontUnderline(bool(underline))
        if color is not None:
            bg = self._settings.bg_color if self._settings is not None else "#1F1F1F"
            resolved = resolve_cue_color(color, bg)
            fmt.setProperty(CUE_COLOR_PROPERTY_ID, color)
            if resolved:
                fmt.setForeground(QColor(resolved))
        return fmt

    def _apply_style_to_selection(self, style: _CueStyle) -> bool:
        ranges = self._selection_targets()
        if not ranges:
            return False
        doc = self.document()
        cur = self.textCursor()
        anchor, position = cur.anchor(), cur.position()
        fmt = self._char_format(style.bold, style.underline, style.color)
        edit = QTextCursor(doc)
        edit.beginEditBlock()
        for start, end in ranges:
            c = QTextCursor(doc)
            c.setPosition(start)
            c.setPosition(end, QTextCursor.KeepAnchor)
            c.setCharFormat(fmt)
        edit.endEditBlock()
        # 保持用户原有选区/光标，便于连续点击 B / U / 颜色
        restored = QTextCursor(doc)
        doc_end = max(0, doc.characterCount() - 1)
        anchor = min(max(0, anchor), doc_end)
        position = min(max(0, position), doc_end)
        restored.setPosition(anchor)
        if position != anchor:
            restored.setPosition(position, QTextCursor.KeepAnchor)
        self.setTextCursor(restored)
        return True

    def _write_cue_spans(self, spans: list[CueSpan]) -> None:
        """按段落/段内偏移把标记写入文档字符格式（调用方负责撤销栈开关）。"""
        doc = self.document()
        blocks: list[tuple] = []
        block = doc.begin()
        while block.isValid():
            raw = block.text()
            stripped = raw.strip()
            if stripped:
                lead = len(raw) - len(raw.lstrip())
                blocks.append((block, lead, len(stripped)))
            block = block.next()
        edit = QTextCursor(doc)
        edit.beginEditBlock()
        for span in spans:
            if not (0 <= span.para < len(blocks)):
                continue
            blk, lead, length = blocks[span.para]
            start = max(0, min(length, span.start))
            end = max(start, min(length, span.end))
            if end <= start:
                continue
            c = QTextCursor(doc)
            c.setPosition(blk.position() + lead + start)
            c.setPosition(blk.position() + lead + end, QTextCursor.KeepAnchor)
            c.mergeCharFormat(self._char_format(span.bold, span.underline, span.color))
        edit.endEditBlock()

    def _refresh_auto_cue_colors(self, settings: Settings) -> None:
        """背景色变化时重新解析“自动强调色”片段（自定义颜色的片段不受影响）。"""
        self._cue_bg_color = settings.bg_color
        resolved = resolve_cue_color(CUE_COLOR_AUTO, settings.bg_color)
        if not resolved:
            return
        doc = self.document()
        pending: list[tuple[int, int, QTextCharFormat]] = []
        block = doc.begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                if frag.isValid():
                    cf = frag.charFormat()
                    if (bool(cf.property(CUE_PROPERTY_ID))
                            and cf.property(CUE_COLOR_PROPERTY_ID) == CUE_COLOR_AUTO
                            and cf.foreground().color().name().upper() != resolved.upper()):
                        new_cf = QTextCharFormat(cf)
                        new_cf.setForeground(QColor(resolved))
                        pending.append((frag.position(), frag.position() + frag.length(), new_cf))
                it += 1
            block = block.next()
        if not pending:
            return
        edit = QTextCursor(doc)
        edit.beginEditBlock()
        for start, end, cf in pending:
            c = QTextCursor(doc)
            c.setPosition(start)
            c.setPosition(end, QTextCursor.KeepAnchor)
            c.setCharFormat(cf)
        edit.endEditBlock()

    # ---------- Markdown 原文高亮（与悬浮窗同口径，不剥离语法符号） ----------
    def apply_markdown_formats(self) -> bool:
        """在编辑区叠加 Markdown 字符格式；无 Markdown 且设置未变时零开销返回。"""
        s = self._settings
        if s is None:
            return False
        spans = parse_markdown_spans(self.toPlainText())
        style_key = (
            s.font_family, int(s.font_size), round(float(s.letter_spacing), 2),
            s.text_color, s.bg_color,
        )
        if spans == self._md_spans and style_key == self._md_style_key:
            return False
        self._md_spans = spans
        self._md_style_key = style_key
        doc = self.document()
        cues = self.get_cue_spans()  # 必须在重置基础字符格式前读取（重置会清掉 CUE 用户属性）
        doc.setUndoRedoEnabled(False)
        try:
            base = QTextCharFormat()
            font = QFont(s.font_family)
            font.setPixelSize(int(s.font_size))
            base.setFont(font)
            base.setFontLetterSpacingType(QFont.AbsoluteSpacing)
            base.setFontLetterSpacing(float(s.letter_spacing))
            base.setForeground(QColor(s.text_color))
            all_chars = QTextCursor(doc)
            all_chars.select(QTextCursor.Document)
            all_chars.setCharFormat(base)
            self._write_md_spans(spans, s)
            if cues:
                self._write_cue_spans(cues)  # 不读提示优先级高于 Markdown 样式
        finally:
            doc.setUndoRedoEnabled(True)
        return True

    def _write_md_spans(self, spans: list, s: Settings) -> None:
        """逐片段叠加 Markdown 样式（合并为一条编辑块）。"""
        if not spans:
            return
        doc = self.document()
        edit = QTextCursor(doc)
        edit.beginEditBlock()
        for span in spans:
            block = doc.findBlockByNumber(span.para)
            if not block.isValid():
                continue
            length = len(block.text())
            start = max(0, min(length, span.start))
            end = max(start, min(length, span.end))
            if end <= start:
                continue
            c = QTextCursor(doc)
            c.setPosition(block.position() + start)
            c.setPosition(block.position() + end, QTextCursor.KeepAnchor)
            c.mergeCharFormat(
                markdown_char_format(span, int(s.font_size), s.text_color, s.bg_color)
            )
        edit.endEditBlock()

    # ---------- 右侧设置 → 左侧预览 ----------
    def apply_settings(self, settings: Settings) -> None:
        """把右侧显示参数实时应用到编辑区（排版、配色、透明度合成、不读提示自动配色）。"""
        self._settings = settings
        self._apply_font_and_colors(settings)
        if self._cue_bg_color != settings.bg_color:
            self._refresh_auto_cue_colors(settings)
        self._apply_block_formats(settings)
        self.apply_markdown_formats()

    def _apply_font_and_colors(self, s: Settings) -> None:
        key = (
            s.font_family,
            int(s.font_size),
            round(float(s.letter_spacing), 2),
            s.bg_color,
            s.text_color,
            round(float(s.bg_opacity), 2),
        )
        if key == self._style_key:
            return
        self._style_key = key

        bg = _blend(QColor(s.bg_color), QColor(COLORS["window"]), float(s.bg_opacity))
        fg = QColor(s.text_color)
        lum = 0.299 * bg.red() + 0.587 * bg.green() + 0.114 * bg.blue()
        if lum > 150:  # 浅色底：用深色文字光标与中绿选区，保证可读
            sel_bg, sel_fg = "#2F7F68", "#FFFFFF"
        else:
            sel_bg, sel_fg = "#2A6A55", "#FFFFFF"
        placeholder = _mix(fg, bg, 0.45)

        pal = self.palette()
        pal.setColor(QPalette.Base, bg)
        pal.setColor(QPalette.Text, fg)
        pal.setColor(QPalette.PlaceholderText, placeholder)
        pal.setColor(QPalette.Highlight, QColor(sel_bg))
        pal.setColor(QPalette.HighlightedText, QColor(sel_fg))
        # 先设样式表（仅颜色），再设字体：避免样式表重新抛光时覆盖字体族/字号/字距
        self.setStyleSheet(
            f"QTextEdit#TextEditor {{"
            f" background-color: {bg.name()};"
            f" color: {fg.name()};"
            f" border: 1px solid #2B2B2B;"
            f" border-radius: 8px;"
            f" padding: 10px 12px;"
            f" selection-background-color: {sel_bg};"
            f" selection-color: {sel_fg};"
            f" }}"
        )
        font = QFont(s.font_family)
        font.setPixelSize(int(s.font_size))
        font.setLetterSpacing(QFont.AbsoluteSpacing, float(s.letter_spacing))
        self.setFont(font)
        self.document().setDefaultFont(font)
        self.setPalette(pal)
        self.viewport().setPalette(pal)

    def _desired_block_metrics(self, s: Settings) -> tuple[float, float]:
        font = QFont(s.font_family)
        font.setPixelSize(int(s.font_size))
        metrics = QFontMetricsF(font)
        line_height = metrics.height() * float(s.line_spacing)
        gap = float(s.paragraph_spacing) * line_height
        return float(s.line_spacing) * 100.0, gap

    def _stale_blocks(self, s: Settings) -> list[int]:
        desired_line, desired_gap = self._desired_block_metrics(s)
        doc = self.document()
        stale: list[int] = []
        block = doc.begin()
        prop = QTextBlockFormat.ProportionalHeight.value
        while block.isValid():
            bf = block.blockFormat()
            if (
                bf.lineHeightType() != prop
                or abs(bf.lineHeight() - desired_line) > 0.01
                or abs(bf.bottomMargin() - desired_gap) > 0.05
            ):
                stale.append(block.blockNumber())
            block = block.next()
        return stale

    def _apply_block_formats(self, s: Settings) -> bool:
        """只更新与目标不一致的段落；无差异时不操作文档（不产生撤销步骤）。"""
        stale = self._stale_blocks(s)
        if not stale:
            return False
        desired_line, desired_gap = self._desired_block_metrics(s)
        doc = self.document()
        prop = QTextBlockFormat.ProportionalHeight.value
        edit = QTextCursor(doc)
        edit.beginEditBlock()  # 多段修改合并为单条撤销记录
        for number in stale:
            block = doc.findBlockByNumber(number)
            if not block.isValid():
                continue
            cursor = QTextCursor(block)
            bf = cursor.blockFormat()
            bf.setLineHeight(desired_line, prop)
            bf.setBottomMargin(desired_gap)
            cursor.setBlockFormat(bf)
        edit.endEditBlock()
        return True

    # ---------- 撤销/重做：跳过纯格式步骤 ----------
    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.matches(QKeySequence.StandardKey.Undo):
            self._undo_text_aware()
            event.accept()
            return
        if event.matches(QKeySequence.StandardKey.Redo):
            self._redo_text_aware()
            event.accept()
            return
        super().keyPressEvent(event)

    def _history_key(self) -> tuple:
        """撤销/重做判断是否发生了“有意义变化”：文本内容或不读提示标记发生变化。"""
        return (self.toPlainText(), tuple(self.get_cue_spans()))

    def _undo_text_aware(self) -> None:
        doc = self.document()
        guard = 0
        while doc.isUndoAvailable() and guard < 200:
            guard += 1
            before = self._history_key()
            doc.undo()
            if self._history_key() != before:
                return
        # 栈中只剩格式步骤（文本与不读标记均未变化）：恢复当前设置对应的预览排版
        if self._settings is not None:
            self._apply_block_formats(self._settings)

    def _redo_text_aware(self) -> None:
        doc = self.document()
        guard = 0
        while doc.isRedoAvailable() and guard < 200:
            guard += 1
            before = self._history_key()
            doc.redo()
            if self._history_key() != before:
                return
        if self._settings is not None:
            self._apply_block_formats(self._settings)
