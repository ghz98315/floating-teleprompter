"""应用配置数据结构：默认值、取值范围钳制与序列化。

本模块不依赖 Qt，可单独进行单元测试。
"""
from __future__ import annotations

import copy
import re
from dataclasses import asdict, dataclass, field
from typing import Any

APP_NAME = "FloatingTeleprompter"
APP_DISPLAY_NAME = "轻量悬浮提词器"
VERSION = "0.7.0"
CONFIG_VERSION = 4
MAX_RECENT_FILES = 10  # 最近导入文件列表上限

# ---- 规格默认值（见开发说明书 3.2 / 3.4 / 3.5） ----
DEFAULT_FONT_FAMILY = "Microsoft YaHei"
FONT_SIZE_MIN, FONT_SIZE_MAX, FONT_SIZE_DEFAULT = 16, 48, 24
LINE_SPACING_MIN, LINE_SPACING_MAX, LINE_SPACING_DEFAULT = 1.2, 2.5, 1.6
PARAGRAPH_MIN, PARAGRAPH_MAX, PARAGRAPH_DEFAULT = 0.0, 2.0, 0.6  # 段落间距：倍逻辑行高
LETTER_SPACING_MIN, LETTER_SPACING_MAX, LETTER_SPACING_DEFAULT = -2.0, 10.0, 0.0  # 字间距：像素
OPACITY_MIN, OPACITY_MAX, OPACITY_DEFAULT = 0.20, 1.0, 0.85
SPEED_MIN, SPEED_MAX, SPEED_DEFAULT = 1, 200, 40  # 逻辑像素 / 秒
SPEED_STEP = 5          # 10 以上速度的步进
SPEED_FINE_MAX = 10     # ≤10 支持精细调速
SPEED_FINE_STEP = 1     # ≤10 的步进
FLOAT_W_MIN, FLOAT_H_MIN = 280, 160
FLOAT_W_MAX, FLOAT_H_MAX = 6000, 4000
FLOAT_W_DEFAULT, FLOAT_H_DEFAULT = 640, 440

DEFAULT_BG_COLOR = "#1F1F1F"
DEFAULT_TEXT_COLOR = "#FFFFFF"

# 第二阶段：语音跟随（模型与推理设备）
SPEECH_MODELS: tuple[str, ...] = ("tiny", "base", "small", "medium")
SPEECH_MODEL_DEFAULT = "base"
SPEECH_DEVICES: tuple[str, ...] = ("cpu", "auto")  # auto：有 CUDA 时用 GPU，否则回退 CPU
SPEECH_DEVICE_DEFAULT = "cpu"
SPEECH_FOLLOW_RATIO = 0.32  # 语音定位时当前段落在视口中的纵向位置（中间偏上）
SPEECH_MIN_SCORE, SPEECH_HIGH_SCORE, SPEECH_BACKTRACK_SCORE = 62.0, 88.0, 84.0
SPEECH_CONFIRM_COUNT = 2

# 快捷键动作 -> 默认键位
HOTKEY_ACTIONS: list[tuple[str, str]] = [
    ("toggle_auto", "开始/暂停自动滚动"),
    ("scroll_top", "回到文本顶部"),
    ("toggle_window", "显示/隐藏提词窗口"),
    ("toggle_click_through", "鼠标穿透开关"),
    ("font_inc", "字体放大"),
    ("font_dec", "字体缩小"),
]
DEFAULT_HOTKEYS: dict[str, str] = {
    "toggle_auto": "F8",
    "scroll_top": "F9",
    "toggle_window": "F10",
    "toggle_click_through": "F7",
    "font_inc": "Ctrl+Up",
    "font_dec": "Ctrl+Down",
}

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def is_valid_color(value: Any) -> bool:
    return isinstance(value, str) and bool(_HEX_RE.match(value))


def _to_int(value: Any, default: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


def _to_float(value: Any, default: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    try:
        return float(value)
    except (TypeError, ValueError, OverflowError):
        return default


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def clamp_speed(value: Any) -> int:
    """把速度钳制到 [1, 200] 并对齐到可选档位：1–10 任意整数，10 以上为 5 的倍数。"""
    speed = int(_clamp(_to_int(value, SPEED_DEFAULT), SPEED_MIN, SPEED_MAX))
    if speed > SPEED_FINE_MAX:
        snapped = SPEED_FINE_MAX + int(round((speed - SPEED_FINE_MAX) / SPEED_STEP)) * SPEED_STEP
        speed = int(_clamp(snapped, SPEED_MIN, SPEED_MAX))
    return speed


def speed_step_delta(value: Any, direction: int) -> int:
    """返回在当前速度下按一次 加速(+1)/减速(-1) 的步进（低速 ±1，高速 ±5）。"""
    speed = clamp_speed(value)
    step = SPEED_FINE_STEP if (speed < SPEED_FINE_MAX if direction > 0 else speed <= SPEED_FINE_MAX) else SPEED_STEP
    return step if direction > 0 else -step


@dataclass
class Settings:
    font_family: str = DEFAULT_FONT_FAMILY
    font_size: int = FONT_SIZE_DEFAULT
    line_spacing: float = LINE_SPACING_DEFAULT
    paragraph_spacing: float = PARAGRAPH_DEFAULT
    letter_spacing: float = LETTER_SPACING_DEFAULT
    bg_opacity: float = OPACITY_DEFAULT
    bg_color: str = DEFAULT_BG_COLOR
    text_color: str = DEFAULT_TEXT_COLOR
    float_x: int | None = None
    float_y: int | None = None
    float_width: int = FLOAT_W_DEFAULT
    float_height: int = FLOAT_H_DEFAULT
    always_on_top: bool = True
    recent_file: str = ""  # 最近一次导入的文件（兼容字段，始终等于 recent_files[0]）
    recent_files: list[str] = field(default_factory=list)  # 最近导入文件列表（最新在前，最多 10 条）
    active_draft_id: str = ""  # 当前活动草稿 id（见 core/draft_store.py）
    scroll_mode: str = "manual"  # manual | auto
    auto_scroll_speed: int = SPEED_DEFAULT
    speech_model: str = SPEECH_MODEL_DEFAULT
    speech_device: str = SPEECH_DEVICE_DEFAULT
    exclude_from_capture: bool = False  # 录制辅助：在 OBS 等屏幕/窗口捕获中排除悬浮窗
    hotkeys: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_HOTKEYS))
    config_version: int = CONFIG_VERSION

    def normalized(self) -> "Settings":
        """返回所有字段经过范围钳制与类型容错后的新对象。"""
        family = self.font_family if isinstance(self.font_family, str) else ""
        family = family.strip() or DEFAULT_FONT_FAMILY

        size = _clamp(_to_int(self.font_size, FONT_SIZE_DEFAULT), FONT_SIZE_MIN, FONT_SIZE_MAX)
        spacing = round(_clamp(_to_float(self.line_spacing, LINE_SPACING_DEFAULT),
                               LINE_SPACING_MIN, LINE_SPACING_MAX), 2)
        para = round(_clamp(_to_float(self.paragraph_spacing, PARAGRAPH_DEFAULT),
                            PARAGRAPH_MIN, PARAGRAPH_MAX), 1)
        letter = round(_clamp(_to_float(self.letter_spacing, LETTER_SPACING_DEFAULT),
                              LETTER_SPACING_MIN, LETTER_SPACING_MAX), 1)
        opacity = round(_clamp(_to_float(self.bg_opacity, OPACITY_DEFAULT),
                               OPACITY_MIN, OPACITY_MAX), 2)

        bg = self.bg_color if is_valid_color(self.bg_color) else DEFAULT_BG_COLOR
        fg = self.text_color if is_valid_color(self.text_color) else DEFAULT_TEXT_COLOR
        bg, fg = bg.upper(), fg.upper()

        fx, fy = self.float_x, self.float_y
        if isinstance(fx, bool) or not isinstance(fx, int) or isinstance(fy, bool) or not isinstance(fy, int):
            fx = fy = None
        else:
            fx = int(_clamp(fx, -100000, 100000))
            fy = int(_clamp(fy, -100000, 100000))

        width = _clamp(_to_int(self.float_width, FLOAT_W_DEFAULT), FLOAT_W_MIN, FLOAT_W_MAX)
        height = _clamp(_to_int(self.float_height, FLOAT_H_DEFAULT), FLOAT_H_MIN, FLOAT_H_MAX)

        top = self.always_on_top if isinstance(self.always_on_top, bool) else True
        # 最近导入文件：v3 及以前只有 recent_file，自动升级为列表；v4 以列表为准，recent_file 镜像首项
        raw_recent = self.recent_files if isinstance(self.recent_files, list) else []
        recent_list: list[str] = []
        for item in raw_recent:
            if not isinstance(item, str):
                continue
            path = item.strip()
            if path and path not in recent_list:
                recent_list.append(path)
            if len(recent_list) >= MAX_RECENT_FILES:
                break
        recent = self.recent_file.strip() if isinstance(self.recent_file, str) else ""
        if not recent_list and recent:
            recent_list = [recent]
        recent = recent_list[0] if recent_list else ""
        active_draft = self.active_draft_id.strip() if isinstance(self.active_draft_id, str) else ""
        mode = self.scroll_mode if self.scroll_mode in ("manual", "auto") else "manual"
        speed = int(_clamp(_to_int(self.auto_scroll_speed, SPEED_DEFAULT), SPEED_MIN, SPEED_MAX))
        model = self.speech_model if self.speech_model in SPEECH_MODELS else SPEECH_MODEL_DEFAULT
        device = self.speech_device if self.speech_device in SPEECH_DEVICES else SPEECH_DEVICE_DEFAULT
        exclude = self.exclude_from_capture if isinstance(self.exclude_from_capture, bool) else False

        hotkeys: dict[str, str] = {}
        src = self.hotkeys if isinstance(self.hotkeys, dict) else {}
        for action, default_key in DEFAULT_HOTKEYS.items():
            val = src.get(action)
            if isinstance(val, str):
                hotkeys[action] = val.strip()
            else:
                hotkeys[action] = default_key

        return Settings(
            font_family=family,
            font_size=int(size),
            line_spacing=float(spacing),
            paragraph_spacing=float(para),
            letter_spacing=float(letter),
            bg_opacity=float(opacity),
            bg_color=bg,
            text_color=fg,
            float_x=fx,
            float_y=fy,
            float_width=int(width),
            float_height=int(height),
            always_on_top=top,
            recent_file=recent,
            recent_files=recent_list,
            active_draft_id=active_draft,
            scroll_mode=mode,
            auto_scroll_speed=int(speed),
            speech_model=model,
            speech_device=device,
            exclude_from_capture=bool(exclude),
            hotkeys=hotkeys,
            config_version=CONFIG_VERSION,
        )

    def copy(self) -> "Settings":
        return copy.deepcopy(self)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self.normalized())
        data["hotkeys"] = dict(data["hotkeys"])
        return data

    @classmethod
    def from_dict(cls, data: Any) -> "Settings":
        if not isinstance(data, dict):
            return cls().normalized()
        raw = dict(data)
        # 配置版本迁移（v1 → v2）：v1 的 paragraph_spacing 是整数“N 倍行高”（1–3），
        # v2 改为浮点“倍行高”且默认 0.6；按比例 0.6 折算，保持原有相对大小关系。
        version = _to_int(raw.get("config_version"), 1)
        if version < 2 and "paragraph_spacing" in raw:
            old = _to_float(raw.get("paragraph_spacing"), 1.0)
            raw["paragraph_spacing"] = round(old * 0.6, 1)
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        kwargs = {k: v for k, v in raw.items() if k in known}
        try:
            obj = cls(**kwargs)
        except TypeError:
            obj = cls()
        if not isinstance(obj.hotkeys, dict):
            obj.hotkeys = dict(DEFAULT_HOTKEYS)
        return obj.normalized()

    @classmethod
    def defaults(cls) -> "Settings":
        return cls().normalized()


def push_recent_file(settings: Settings, path: str) -> None:
    """把 path 置为最近导入文件（去重、最新在前、最多 MAX_RECENT_FILES 条），并同步 recent_file 镜像。"""
    path = (path or "").strip() if isinstance(path, str) else ""
    if not path:
        return
    items = [p for p in settings.recent_files if p != path]
    items.insert(0, path)
    settings.recent_files = items[:MAX_RECENT_FILES]
    settings.recent_file = path
