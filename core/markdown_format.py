"""Markdown 原文高亮样式解析（纯数据，不依赖 Qt）。

口径（v0.6.0）：
- 保留 Markdown 原文字符（#、**、反引号等）不做剥离，因此草稿、字数、段落、语音匹配与
  从悬浮窗复制出去的内容都与拷贝进来的原文完全一致（含 Markdown 语法）。
- 仅在显示层叠加字符/段落样式：标题放大加粗、加粗、斜体、删除线、行内代码等宽、
  引用/链接强调色、列表与语法符号淡化（marker）。
- 段落口径与 core.document_manager.parse_paragraphs 一致：每个非空行 = 1 个自然段，
  span.start/end 为该行 strip 后的段内字符偏移。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

from core.document_manager import normalize_newlines

_FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
_HEADING_RE = re.compile(r"^(#{1,6})(\s+)(.*)$")
_HEADING_TAIL_RE = re.compile(r"\s+#+\s*$")
_QUOTE_RE = re.compile(r"^(>\s?)")
_LIST_RE = re.compile(r"^((?:[-*+]|\d+[.)])\s+(?:\[([ xX])\]\s+)?)")
_HR_RE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_CODE_SPAN_RE = re.compile(r"`([^`]+)`")
_BOLD_RE = re.compile(r"(\*\*|__)(.+?)\1")
_STRIKE_RE = re.compile(r"~~(.+?)~~")
_ITALIC_STAR_RE = re.compile(r"(?<![\w*])\*(?![\s*])(.+?)(?<![\s*])\*(?![\w*])")
_ITALIC_UNDER_RE = re.compile(r"(?<![\w_])_(?![\s_])(.+?)(?<![\s_])_(?![\w_])")
_HTML_TAG_RE = re.compile(r"</?[A-Za-z][A-Za-z0-9]*(?:\s[^<>]*)?/?>", re.IGNORECASE)
_ESCAPE_RE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|>~])")
_CANDIDATE_CHARS = "#>*-_`~[]<\\"


@dataclass(frozen=True)
class MarkdownSpan:
    """一段具有相同 Markdown 显示样式的连续字符区间。"""

    para: int
    start: int
    end: int
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strike: bool = False
    code: bool = False
    heading: int = 0
    quote: bool = False
    list_item: bool = False
    link: bool = False
    marker: bool = False

    @property
    def is_styled(self) -> bool:
        return any((
            self.bold, self.italic, self.underline, self.strike, self.code,
            self.heading > 0, self.quote, self.list_item, self.link, self.marker,
        ))


@dataclass
class _CharStyle:
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strike: bool = False
    code: bool = False
    heading: int = 0
    quote: bool = False
    list_item: bool = False
    link: bool = False
    marker: bool = False

    def key(self) -> tuple:
        return (
            self.bold, self.italic, self.underline, self.strike, self.code,
            self.heading, self.quote, self.list_item, self.link, self.marker,
        )

    @property
    def is_styled(self) -> bool:
        return any(self.key())

    def to_span(self, para: int, start: int, end: int) -> MarkdownSpan:
        return MarkdownSpan(para, start, end, **{
            field.name: getattr(self, field.name)
            for field in self.__dataclass_fields__.values()
        })


def _set_range(styles: list[_CharStyle], start: int, end: int, **flags) -> None:
    lo = max(0, start)
    hi = min(len(styles), end)
    for i in range(lo, hi):
        st = styles[i]
        for key, value in flags.items():
            setattr(st, key, value)


def _parse_line(s: str, in_code: bool) -> tuple[list[_CharStyle], bool]:
    """解析单行，返回逐字符样式与处理完该行后的 in_code 状态。"""
    styles = [_CharStyle() for _ in range(len(s))]
    if not s:
        return styles, in_code

    fence = _FENCE_RE.match(s)
    if fence and not in_code:
        _set_range(styles, 0, len(s), marker=True)
        return styles, True
    if fence and in_code:
        _set_range(styles, 0, len(s), marker=True)
        return styles, False
    if in_code:
        _set_range(styles, 0, len(s), code=True)
        return styles, True

    if _HR_RE.match(s) or _TABLE_SEP_RE.match(s):
        _set_range(styles, 0, len(s), marker=True)
        return styles, False

    # 块级前缀：标题 / 引用 / 列表
    body_start = 0
    heading = 0
    m = _HEADING_RE.match(s)
    if m:
        heading = len(m.group(1))
        _set_range(styles, m.start(1), m.end(2), marker=True, heading=heading)
        tail = _HEADING_TAIL_RE.search(s)
        if tail and tail.end() == len(s) and tail.start() > m.end(2):
            _set_range(styles, tail.start(), tail.end(), marker=True)
        body_start = m.end(2)
    q = _QUOTE_RE.match(s)
    if q:
        _set_range(styles, q.start(1), q.end(1), marker=True, quote=True)
        body_start = max(body_start, q.end(1))
    lst = _LIST_RE.match(s)
    if lst:
        _set_range(styles, lst.start(1), lst.end(1), marker=True, list_item=True)
        body_start = max(body_start, lst.end(1))
    if heading:
        _set_range(styles, body_start, len(s), heading=heading, bold=True)
    if q:
        _set_range(styles, body_start, len(s), quote=True)
    if lst:
        _set_range(styles, body_start, len(s), list_item=True)

    # 行内代码优先级最高：其内部不再解析其它行内语法
    consumed = [False] * len(s)
    for m in _CODE_SPAN_RE.finditer(s):
        _set_range(styles, m.start(), m.start(1), marker=True)
        _set_range(styles, m.start(1), m.end(1), code=True)
        _set_range(styles, m.end(1), m.end(), marker=True)
        for i in range(m.start(), m.end()):
            consumed[i] = True

    def mark_inline(pattern: re.Pattern, group: int, consume_inner: bool = True, **flags) -> None:
        for m in pattern.finditer(s):
            if group > 0:
                if any(consumed[m.start():m.end()]):
                    continue
                if m.start(group) > m.start():
                    _set_range(styles, m.start(), m.start(group), marker=True)
                    for i in range(m.start(), m.start(group)):
                        consumed[i] = True
                _set_range(styles, m.start(group), m.end(group), **flags)
                if m.end(group) < m.end():
                    _set_range(styles, m.end(group), m.end(), marker=True)
                    for i in range(m.end(group), m.end()):
                        consumed[i] = True
                if consume_inner:
                    for i in range(m.start(group), m.end(group)):
                        consumed[i] = True
            else:
                if any(consumed[m.start():m.end()]):
                    continue
                _set_range(styles, m.start(), m.end(), marker=True)
                for i in range(m.start(), m.end()):
                    consumed[i] = True

    # 图片/链接 → 行内代码 → 加粗/删除线/斜体 → HTML 标签/转义
    mark_inline(_IMAGE_RE, 0)
    mark_inline(_LINK_RE, 1, link=True, underline=True)
    mark_inline(_BOLD_RE, 2, consume_inner=False, bold=True)
    mark_inline(_STRIKE_RE, 1, consume_inner=False, strike=True)
    mark_inline(_ITALIC_STAR_RE, 1, consume_inner=False, italic=True)
    mark_inline(_ITALIC_UNDER_RE, 1, consume_inner=False, italic=True)
    mark_inline(_HTML_TAG_RE, 0)
    mark_inline(_ESCAPE_RE, 1)
    return styles, False


def parse_markdown_spans(text: str) -> list[MarkdownSpan]:
    """解析 Markdown 原文的显示样式片段；无 Markdown 时返回空列表。"""
    if not text or not any(ch in text for ch in _CANDIDATE_CHARS):
        return []
    spans: list[MarkdownSpan] = []
    para = -1
    in_code = False
    for raw in normalize_newlines(text).split("\n"):
        s = raw.strip()
        if not s:
            continue
        para += 1
        styles, in_code = _parse_line(s, in_code)
        run_start = 0
        current = styles[0]
        for i in range(1, len(styles) + 1):
            nxt = styles[i] if i < len(styles) else None
            if nxt is not None and nxt.key() == current.key():
                continue
            if current.is_styled:
                spans.append(current.to_span(para, run_start, i))
            if nxt is not None:
                run_start = i
                current = nxt
    return spans


def has_markdown_formatting(text: str) -> bool:
    """判断文本是否包含可高亮的 Markdown 语法。"""
    return bool(parse_markdown_spans(text))
