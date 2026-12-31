"""文档处理：TXT / Markdown 导入、编码探测、段落解析与草稿。

纯 Python 实现，不依赖 Qt。
"""
from __future__ import annotations

import re
from pathlib import Path

MAX_FILE_BYTES = 30 * 1024 * 1024

_HR_RE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")


class DocumentError(Exception):
    """导入失败时抛出，message 为可直接展示给用户的中文说明。"""


def normalize_newlines(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def parse_paragraphs(text: str) -> list[str]:
    """每个非空行视为一个自然段；空行折叠丢弃，段间距由排版参数统一控制。"""
    paragraphs: list[str] = []
    for line in normalize_newlines(text).split("\n"):
        stripped = line.strip()
        if stripped:
            paragraphs.append(stripped)
    return paragraphs


def count_chars(text: str) -> int:
    """统计非空白字符数（用于状态栏展示）。"""
    return len("".join(text.split()))


def decode_bytes(data: bytes) -> str:
    """按 BOM -> UTF-8 -> GB18030 -> UTF-16 -> 替换解码 的顺序探测编码。"""
    if data.startswith(b"\xef\xbb\xbf"):
        try:
            return data.decode("utf-8-sig")
        except UnicodeDecodeError:
            pass
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            pass
    for encoding in ("utf-8", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def read_text_file(path: str | Path) -> str:
    p = Path(path)
    try:
        data = p.read_bytes()
    except FileNotFoundError as exc:
        raise DocumentError("文件不存在或已被移动") from exc
    except PermissionError as exc:
        raise DocumentError("没有权限读取该文件") from exc
    except OSError as exc:
        raise DocumentError(f"无法读取文件：{exc.strerror or exc}") from exc
    if len(data) > MAX_FILE_BYTES:
        raise DocumentError("文件过大（超过 30MB），请拆分后再导入")
    # 含 NUL 字节且不是 UTF-16 BOM 的文件大概率是二进制文件
    if b"\x00" in data[:4096] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise DocumentError("该文件不是有效的文本文件")
    return normalize_newlines(decode_bytes(data))


# ---------------- Markdown -> 纯文本 ----------------
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_AUTOLINK_RE = re.compile(r"<((?:https?|mailto):[^>\s]+)>")
_HTML_TAG_RE = re.compile(
    r"</?(?:a|abbr|b|big|blockquote|br|center|cite|code|dd|del|div|dl|dt|em|font|h[1-6]|hr|i|img|"
    r"ins|kbd|li|mark|ol|p|pre|q|s|small|span|strike|strong|sub|sup|table|tbody|td|tfoot|th|thead|"
    r"tr|tt|u|ul)"
    r"(?:\s+[A-Za-z_:][\w:.\-]*(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s\"'=<>`]+))?)*\s*/?>",
    re.IGNORECASE,
)
_CODE_SPAN_RE = re.compile(r"`([^`]*)`")
_BOLD_RE = re.compile(r"(\*\*|__)(.+?)\1")
_STRIKE_RE = re.compile(r"~~(.+?)~~")
_ITALIC_STAR_RE = re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])")
_ITALIC_UNDER_RE = re.compile(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)")
_ESCAPE_RE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|>~])")


def _clean_inline(line: str) -> str:
    s = line
    s = _IMAGE_RE.sub("", s)
    s = _LINK_RE.sub(r"\1", s)
    s = _AUTOLINK_RE.sub(r"\1", s)
    s = _HTML_TAG_RE.sub("", s)
    s = _CODE_SPAN_RE.sub(r"\1", s)
    s = _BOLD_RE.sub(r"\2", s)
    s = _STRIKE_RE.sub(r"\1", s)
    s = _ITALIC_STAR_RE.sub(r"\1", s)
    s = _ITALIC_UNDER_RE.sub(r"\1", s)
    s = _ESCAPE_RE.sub(r"\1", s)
    return s


def markdown_to_text(md: str) -> str:
    """将 Markdown 转成适合口播阅读的纯文本，保留行/段结构。"""
    lines = normalize_newlines(md).split("\n")
    out: list[str] = []
    in_code = False
    in_front_matter = False

    for index, raw in enumerate(lines):
        if index == 0 and raw.strip() == "---":
            in_front_matter = True
            continue
        if in_front_matter:
            if raw.strip() in ("---", "..."):
                in_front_matter = False
            continue

        stripped = raw.strip()
        if not in_code and (stripped.startswith("```") or stripped.startswith("~~~")):
            in_code = True
            continue
        if in_code:
            if stripped.startswith("```") or stripped.startswith("~~~"):
                in_code = False
            else:
                out.append(raw.rstrip())
            continue

        if not stripped:
            out.append("")
            continue
        if _HR_RE.match(stripped) or _TABLE_SEP_RE.match(stripped):
            continue

        s = raw
        # 标题
        s = re.sub(r"^\s{0,3}#{1,6}\s+", "", s)
        s = re.sub(r"\s+#+\s*$", "", s)
        # 引用（可嵌套）
        while re.match(r"^\s{0,3}>\s?", s):
            s = re.sub(r"^\s{0,3}>\s?", "", s, count=1)
        # 列表：无序 -> "· "，任务列表 -> ☐/☑，有序保留序号
        m = re.match(r"^(\s*)([-*+])\s+(?:\[([ xX])\]\s+)?(.*)$", s)
        if m:
            indent, _marker, check, rest = m.groups()
            if check is None:
                prefix = "· "
            elif check.lower() == "x":
                prefix = "☑ "
            else:
                prefix = "☐ "
            s = indent + prefix + rest
        else:
            s = re.sub(r"^\s{0,3}(\d+)[.)]\s+", r"\1. ", s)
        # 表格行：去掉竖线
        if "|" in s:
            s = re.sub(r"\s*\|\s*", " ", s)
        s = _clean_inline(s)
        out.append(s.strip() if not raw[:1].isspace() else s.rstrip())

    text = "\n".join(out)
    # 去掉空行，保证每行一个自然段
    return "\n".join(parse_paragraphs(text))


class DocumentManager:
    """文档加载与草稿管理。"""

    def __init__(self, config_manager=None) -> None:
        self._config_manager = config_manager
        self.current_path: str | None = None

    def load(self, path: str | Path) -> str:
        p = Path(path)
        text = read_text_file(p)
        if p.suffix.lower() in (".md", ".markdown"):
            text = markdown_to_text(text)
        self.current_path = str(p)
        return normalize_newlines(text)

    def save_draft(self, text: str) -> bool:
        if self._config_manager is None:
            return False
        return self._config_manager.save_draft(text)

    def load_draft(self) -> str:
        if self._config_manager is None:
            return ""
        return self._config_manager.load_draft()
