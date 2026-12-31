"""语音识别文本 -> 逐字稿段落定位（RapidFuzz 模糊匹配）。

口径：
- 规范化识别文本与逐字稿：繁体转简体（zhconv）、英文小写、全角转半角、只保留字母/数字/汉字。
- 以识别结果的尾部片段（最新说出的内容）在逐字稿中做局部模糊匹配（partial ratio），
  先锚定当前位置附近（惯性、防跳），局部置信度不足或远处明显更优时回退全局匹配（支持跳段）。
- 输出句子/段落级位置（block 索引），不返回逐字位置；由 SpeechFollowController 做连续确认后
  再调用 ScrollController.scroll_to_block() 平滑滚动。
"""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass

import zhconv
from rapidfuzz import fuzz

SEP = "|"
_QUERY_VARIANTS: tuple[tuple[int, float], ...] = (
    (18, 0.0),    # 尾部 18 字（约 3–4 秒口语）：主查询
    (10, 76.0),   # 尾部 10 字：主查询失配时尝试，分数门槛更高
    (6, 88.0),    # 尾部 6 字：短句/开头，门槛最高
)
_GLOBAL_MARGIN = 4.0     # 全局结果需比局部高出该分数才覆盖（防偶发误跳）
_GLOBAL_MIN_SCORE = 86.0  # 跳段时全局匹配的最低分数
_EDGE_TOKEN_PENALTY = 25.0  # query 尾部 token 在候选处被截断（如 "3" 命中 "39" 的前缀）时的扣分


def _is_ascii_word(ch: str) -> bool:
    """是否为 ASCII 字母/数字（用于判断英文单词或数字是否在匹配边界被截断）。"""
    return ("0" <= ch <= "9") or ("a" <= ch <= "z")


def normalize_text(text: str) -> str:
    """规范化文本用于模糊匹配：转简体、小写、去标点与空白、全角字母数字转半角。"""
    if not text:
        return ""
    converted = zhconv.convert(str(text), "zh-cn").lower()
    out: list[str] = []
    for ch in converted:
        code = ord(ch)
        if 0xFF01 <= code <= 0xFF5E:
            ch = chr(code - 0xFEE0)
        if ch.isalnum():
            out.append(ch)
    return "".join(out)


@dataclass
class MatchResult:
    block: int          # 匹配到的段落索引（0 起始）
    score: float        # 匹配置信度（0–100）
    is_global: bool     # 是否来自全局搜索（可能跳过较长距离）
    query_len: int      # 参与匹配的规范化查询长度


class TextMatcher:
    """逐字稿段落索引与识别文本定位器（纯 Python，无 Qt 依赖）。"""

    def __init__(self, paragraphs: list[str] | None = None) -> None:
        self.paragraphs: list[str] = []
        self.norm: list[str] = []
        self.starts: list[int] = []
        self.ends: list[int] = []
        self.full: str = ""
        self.set_paragraphs(paragraphs or [])

    # ---------- 索引 ----------
    def set_paragraphs(self, paragraphs: list[str]) -> None:
        self.paragraphs = [str(p) for p in paragraphs]
        self.norm = [normalize_text(p) for p in self.paragraphs]
        self.starts = []
        self.ends = []
        parts: list[str] = []
        offset = 0
        for i, n in enumerate(self.norm):
            self.starts.append(offset)
            self.ends.append(offset + len(n))
            parts.append(n)
            offset += len(n) + len(SEP)
        self.full = SEP.join(parts)

    @property
    def count(self) -> int:
        return len(self.paragraphs)

    def block_at(self, char_pos: int) -> int:
        """把规范化全文中的字符位置映射为段落索引。"""
        if self.count == 0:
            return 0
        idx = bisect_right(self.starts, int(char_pos)) - 1
        return max(0, min(self.count - 1, idx))

    # ---------- 匹配 ----------
    def _align(self, query: str, lo: int, hi: int) -> tuple[float, int, int]:
        """在段落 [lo, hi) 的拼接文本中查找 query 的最佳对齐。

        返回 (score, 全文对齐起点, 全文对齐终点)；结束位置所在段落即“当前说到的段落”。
        """
        if lo >= hi or self.count == 0:
            return 0.0, 0, 0
        lo = max(0, lo)
        hi = min(self.count, hi)
        start = self.starts[lo]
        end = self.ends[hi - 1]
        region = self.full[start:end]
        if not region:
            return 0.0, start, start
        al = fuzz.partial_ratio_alignment(query, region)
        if al is None:
            return 0.0, start, start
        score = float(al.score)
        # 尾部边界检查：若 query 尾字符与对齐窗口后的下一字符同为 ASCII 字母/数字，
        # 说明只是匹配到了更长 token 的前缀（"编号是3" 命中 "编号是39"），需要扣分。
        # 中文没有词间空格，不做此判定。
        src_end = int(al.src_end)
        dest_end = int(al.dest_end)
        if 0 < src_end <= len(query) and 0 <= dest_end < len(region):
            if _is_ascii_word(query[src_end - 1]) and _is_ascii_word(region[dest_end]):
                score = max(0.0, score - _EDGE_TOKEN_PENALTY)
        dest_start = int(al.dest_start)
        return score, start + dest_start, start + dest_end

    def locate(
        self,
        query: str,
        anchor: int | None = None,
        radius: int = 40,
        allow_global: bool = True,
        min_score: float = 55.0,
    ) -> MatchResult | None:
        """定位识别文本尾部对应的段落。

        anchor：上次确认的段落（局部搜索中心）；为 None 时从第一段附近开始，主要依赖全局搜索。
        radius：局部搜索在 anchor 之后覆盖的段落数量。
        """
        q = normalize_text(query)
        if len(q) < 2 or self.count == 0:
            return None
        anchor_idx = 0 if anchor is None else max(0, min(self.count - 1, int(anchor)))

        # 由长到短的尾部查询：长查询更可靠，短查询用于长查询失配（口语偏差/截断）
        variants: list[tuple[str, float]] = []
        for size, floor in _QUERY_VARIANTS:
            sub = q[-size:] if len(q) > size else q
            if len(sub) >= 2 and (not variants or sub != variants[-1][0]):
                variants.append((sub, max(min_score, floor)))
            if len(q) <= size:
                break

        local: MatchResult | None = None
        global_best: MatchResult | None = None
        lo = max(0, anchor_idx - 2)
        hi = min(self.count, anchor_idx + max(0, int(radius)) + 1)

        for sub, floor in variants:
            l_score, _l_start, l_end = self._align(sub, lo, hi)
            if l_score >= floor:
                # 以 query 尾部（最新说出的字）所在段落为当前阅读位置
                cand = MatchResult(self.block_at(max(0, l_end - 1)), l_score, False, len(sub))
                if local is None or l_score > local.score:
                    local = cand
            if allow_global and self.count > (hi - lo):
                g_score, _g_start, g_end = self._align(sub, 0, self.count)
                if g_score >= max(floor, _GLOBAL_MIN_SCORE):
                    cand_g = MatchResult(self.block_at(max(0, g_end - 1)), g_score, True, len(sub))
                    if global_best is None or g_score > global_best.score:
                        global_best = cand_g
            if local is not None and local.score >= 92.0:
                break  # 长查询已高置信度命中，无需再试更短片段

        # 跳段判定：全局结果显著优于局部，或局部未命中而全局命中
        if global_best is not None:
            if local is None:
                return global_best
            if (
                global_best.block != local.block
                and global_best.score >= local.score + _GLOBAL_MARGIN
            ):
                return global_best
        return local
