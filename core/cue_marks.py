"""不读提示标记（Cue Mark）：纯数据模型、颜色解析与序列化。

“不读提示”用于直播时间线、场控提醒等不需要朗读、但需要在提词窗里醒目标出的文字。
标记以“段落序号 + 段内字符范围”表示，并携带三类样式属性：
- bold：加粗
- underline：下划线
- color：None（沿用正文色）| "auto"（按屏幕亮度自动适配的强调色）| "#RRGGBB"

本模块不依赖 Qt，可单独测试；编辑器与悬浮窗通过 ``CUE_PROPERTY_ID`` /
``CUE_COLOR_PROPERTY_ID`` 把标记写入 QTextCharFormat 的自定义 UserProperty 中。
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

CUE_VERSION = 1

# QTextFormat.Property.UserProperty == 0x100000；自定义属性 ID 需大于等于该值。
CUE_PROPERTY_ID = 0x100000 + 1       # 布尔：该片段是否属于“不读提示”
CUE_COLOR_PROPERTY_ID = 0x100000 + 2  # 字符串：None / "auto" / "#RRGGBB"

CUE_COLOR_AUTO = "auto"
CUE_COLOR_DARK_BG = "#FFC66D"   # 深色背景上的强调色（暖琥珀）
CUE_COLOR_LIGHT_BG = "#B45309"  # 浅色背景上的强调色（深琥珀），保证对比度
AUTO_BG_LUMINANCE_THRESHOLD = 150.0

# 预设颜色（用于工具栏“颜色”菜单；第一项“自动强调色”会随深浅背景自动切换）
CUE_PRESET_COLORS: tuple[tuple[str, str], ...] = (
    ("自动强调色（随背景适配）", CUE_COLOR_AUTO),
    ("珊瑚红", "#FF6B6B"),
    ("天蓝", "#5CC8FF"),
    ("薄荷绿", "#5EE0A0"),
    ("亮紫", "#C792EA"),
)

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def is_valid_cue_color(value: Any) -> bool:
    """是否是可用的强调色值：None / 'auto' / '#RRGGBB'。"""
    if value is None:
        return True
    if not isinstance(value, str):
        return False
    return value == CUE_COLOR_AUTO or bool(_HEX_RE.match(value))


def normalize_cue_color(value: Any) -> str | None:
    """规范化颜色值；非法值退回 None（沿用正文色）。"""
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    text = value.strip()
    if text.lower() == CUE_COLOR_AUTO:
        return CUE_COLOR_AUTO
    if _HEX_RE.match(text):
        return text.upper()
    return None


def _luminance(hex_color: str) -> float:
    try:
        raw = hex_color.lstrip("#")
        r = int(raw[0:2], 16)
        g = int(raw[2:4], 16)
        b = int(raw[4:6], 16)
    except (ValueError, IndexError):
        return 0.0
    return 0.299 * r + 0.587 * g + 0.114 * b


def resolve_cue_color(color: str | None, bg_color: str) -> str | None:
    """把标记颜色解析为可直接绘制的 #RRGGBB；None 表示沿用正文色。"""
    normalized = normalize_cue_color(color)
    if normalized is None:
        return None
    if normalized == CUE_COLOR_AUTO:
        return CUE_COLOR_LIGHT_BG if _luminance(bg_color) > AUTO_BG_LUMINANCE_THRESHOLD else CUE_COLOR_DARK_BG
    return normalized


@dataclass(frozen=True)
class CueSpan:
    """一段“不读提示”文字：para 为第几个非空段落（0 起），start/end 为段内字符偏移。"""

    para: int
    start: int
    end: int
    bold: bool = False
    underline: bool = False
    color: str | None = None

    @property
    def is_styled(self) -> bool:
        return bool(self.bold or self.underline or self.color is not None)

    def to_dict(self) -> dict[str, Any]:
        return {
            "para": int(self.para),
            "start": int(self.start),
            "end": int(self.end),
            "bold": bool(self.bold),
            "underline": bool(self.underline),
            "color": self.color,
        }


def _coerce_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def cue_span_from_dict(data: Any) -> CueSpan | None:
    if not isinstance(data, dict):
        return None
    para = _coerce_int(data.get("para"))
    start = _coerce_int(data.get("start"))
    end = _coerce_int(data.get("end"))
    if para is None or start is None or end is None:
        return None
    if para < 0 or start < 0 or end <= start:
        return None
    color = normalize_cue_color(data.get("color"))
    span = CueSpan(
        para=para,
        start=start,
        end=end,
        bold=bool(data.get("bold", False)),
        underline=bool(data.get("underline", False)),
        color=color,
    )
    return span if span.is_styled else None


def merge_cue_spans(spans: Iterable[CueSpan]) -> list[CueSpan]:
    """排序并合并同一段内样式相同且首尾相接的片段；丢弃无效/无样式片段。"""
    valid: list[CueSpan] = []
    for span in spans:
        if not isinstance(span, CueSpan):
            continue
        if span.para < 0 or span.start < 0 or span.end <= span.start or not span.is_styled:
            continue
        valid.append(CueSpan(
            para=int(span.para),
            start=int(span.start),
            end=int(span.end),
            bold=bool(span.bold),
            underline=bool(span.underline),
            color=normalize_cue_color(span.color),
        ))
    valid.sort(key=lambda s: (s.para, s.start, s.end))
    merged: list[CueSpan] = []
    for span in valid:
        if (
            merged
            and merged[-1].para == span.para
            and merged[-1].end == span.start
            and merged[-1].bold == span.bold
            and merged[-1].underline == span.underline
            and merged[-1].color == span.color
        ):
            prev = merged[-1]
            merged[-1] = CueSpan(prev.para, prev.start, span.end, prev.bold, prev.underline, prev.color)
        else:
            merged.append(span)
    return merged


def normalize_cue_spans(spans: Iterable[CueSpan], paragraphs: Sequence[str]) -> list[CueSpan]:
    """按当前段落文本裁剪越界片段、丢弃空段并合并相邻同样式片段。"""
    lengths = [len(p) for p in paragraphs]
    clipped: list[CueSpan] = []
    for span in spans or ():
        if not isinstance(span, CueSpan):
            continue
        if span.para < 0 or span.para >= len(lengths):
            continue
        limit = lengths[span.para]
        start = max(0, min(limit, int(span.start)))
        end = max(0, min(limit, int(span.end)))
        if end <= start:
            continue
        clipped.append(CueSpan(
            para=int(span.para),
            start=start,
            end=end,
            bold=bool(span.bold),
            underline=bool(span.underline),
            color=normalize_cue_color(span.color),
        ))
    return merge_cue_spans(clipped)


def dump_cue_spans(spans: Iterable[CueSpan]) -> str:
    data = {
        "version": CUE_VERSION,
        "spans": [s.to_dict() for s in merge_cue_spans(s for s in spans if isinstance(s, CueSpan))],
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


def parse_cue_spans(raw: str) -> list[CueSpan]:
    """解析 draft_marks.json 内容；任何损坏都安全退回空列表。"""
    if not raw or not isinstance(raw, str):
        return []
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return []
    if isinstance(data, dict):
        items = data.get("spans", [])
    elif isinstance(data, list):
        items = data
    else:
        return []
    if not isinstance(items, list):
        return []
    spans: list[CueSpan] = []
    for item in items:
        span = cue_span_from_dict(item)
        if span is not None:
            spans.append(span)
    return merge_cue_spans(spans)
