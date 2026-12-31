"""全局快捷键管理（Windows RegisterHotKey，无额外第三方依赖）。

- 通过 Win32 RegisterHotKey 注册系统级热键，由 QAbstractNativeEventFilter 接收 WM_HOTKEY。
- 注册失败（被其他程序占用、格式错误、功能间重复）不会抛出异常，只记录状态并通过信号通知界面。
- 注册失败的热键仍可在悬浮窗聚焦时通过普通按键事件生效（见 FloatingWindow）。
"""
from __future__ import annotations

import ctypes
import sys
import time
from typing import Any, Callable

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, Signal

from app.settings import DEFAULT_HOTKEYS, HOTKEY_ACTIONS

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
ERROR_HOTKEY_ALREADY_REGISTERED = 1409

_VK_NAMES: dict[str, int] = {
    "UP": 0x26, "DOWN": 0x28, "LEFT": 0x25, "RIGHT": 0x27,
    "HOME": 0x24, "END": 0x23, "PAGEUP": 0x21, "PAGEDOWN": 0x22,
    "INSERT": 0x2D, "DELETE": 0x2E, "SPACE": 0x20, "TAB": 0x09,
    "ENTER": 0x0D, "ESC": 0x1B, "BACKSPACE": 0x08,
}
_NAME_BY_VK: dict[int, str] = {
    0x26: "Up", 0x28: "Down", 0x25: "Left", 0x27: "Right",
    0x24: "Home", 0x23: "End", 0x21: "PageUp", 0x22: "PageDown",
    0x2D: "Insert", 0x2E: "Delete", 0x20: "Space", 0x09: "Tab",
    0x0D: "Enter", 0x1B: "Esc", 0x08: "Backspace",
}

_ALIASES: dict[str, str] = {
    "control": "ctrl", "meta": "win", "super": "win", "windows": "win",
    "pgup": "pageup", "pgdown": "pagedown", "page_up": "pageup", "page_down": "pagedown",
    "del": "delete", "ins": "insert", "return": "enter", "escape": "esc",
}


def _normalize_token(token: str) -> str:
    return _ALIASES.get(token.strip().lower(), token.strip())


def _vk_for(token: str) -> int | None:
    t = _normalize_token(token).upper()
    if t in _VK_NAMES:
        return _VK_NAMES[t]
    if len(t) >= 2 and t.startswith("F") and t[1:].isdigit():
        n = int(t[1:])
        if 1 <= n <= 24:
            return 0x70 + n - 1
        return None
    if len(t) == 1 and ("A" <= t <= "Z" or "0" <= t <= "9"):
        return ord(t)
    return None


def _name_for_vk(vk: int) -> str:
    if vk in _NAME_BY_VK:
        return _NAME_BY_VK[vk]
    if 0x70 <= vk <= 0x87:
        return f"F{vk - 0x70 + 1}"
    if 0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39:
        return chr(vk)
    return f"VK_{vk:02X}"


def parse_hotkey(text: str) -> tuple[int, int] | None:
    """解析快捷键字符串 -> (modifiers, vk)。无法识别时返回 None。"""
    if not isinstance(text, str) or not text.strip():
        return None
    raw_parts = text.split("+")
    if any(not p.strip() for p in raw_parts):
        return None
    parts = [p.strip() for p in raw_parts]
    mods = 0
    vk: int | None = None
    for part in parts:
        low = part.lower()
        if low in ("ctrl", "control"):
            mods |= MOD_CONTROL
        elif low == "alt":
            mods |= MOD_ALT
        elif low == "shift":
            mods |= MOD_SHIFT
        elif low in ("win", "meta", "super", "windows"):
            mods |= MOD_WIN
        else:
            if vk is not None:
                return None
            found = _vk_for(part)
            if found is None:
                return None
            vk = found
    if vk is None:
        return None
    return mods, vk


def canonical_hotkey(text: str) -> str | None:
    """规范化为 Ctrl+Alt+Shift+Win+Key 的标准写法；无法识别返回 None。"""
    parsed = parse_hotkey(text)
    if parsed is None:
        return None
    mods, vk = parsed
    names: list[str] = []
    if mods & MOD_CONTROL:
        names.append("Ctrl")
    if mods & MOD_ALT:
        names.append("Alt")
    if mods & MOD_SHIFT:
        names.append("Shift")
    if mods & MOD_WIN:
        names.append("Win")
    names.append(_name_for_vk(vk))
    return "+".join(names)


def validate_hotkey(text: str) -> tuple[bool, str]:
    """校验是否适合注册为全局热键。返回 (是否合法, 提示)。"""
    parsed = parse_hotkey(text)
    if parsed is None:
        return False, "无法识别该快捷键"
    mods, vk = parsed
    if 0x70 <= vk <= 0x87:  # F1-F24
        return True, "有效"
    if mods & (MOD_CONTROL | MOD_ALT):
        return True, "有效"
    return False, "全局快捷键需搭配 Ctrl 或 Alt（F1–F24 除外）"


if sys.platform == "win32":
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
    _user32.RegisterHotKey.restype = wintypes.BOOL
    _user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.UnregisterHotKey.restype = wintypes.BOOL
    _MSG_TYPE = wintypes.MSG


class _NativeEventFilter(QAbstractNativeEventFilter):
    """接收 WM_HOTKEY。

    注意：Qt6 在 Windows 上会把同一条 WM_HOTKEY 经 nativeEventFilter 投递两次
    （已用原始消息队列计数确认系统只投递了一条）。这里按 (wParam, time, lParam)
    做短期去重，避免一次按键触发两次动作。
    """

    def __init__(self, callback: Callable[[int], None]) -> None:
        super().__init__()
        self._callback = callback
        self._recent: list[tuple[tuple[int, int, int], float]] = []

    def nativeEventFilter(self, eventType, message):  # noqa: N802 (Qt 命名)
        if eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            try:
                addr = int(message)
            except (TypeError, ValueError):
                return False, 0
            if addr:
                try:
                    msg = ctypes.cast(addr, ctypes.POINTER(_MSG_TYPE)).contents  # type: ignore[name-defined]
                except (ValueError, ctypes.ArgumentError):
                    return False, 0
                if msg.message == WM_HOTKEY:
                    key = (int(msg.wParam), int(msg.time), int(msg.lParam))
                    now = time.monotonic()
                    self._recent = [(k, t) for k, t in self._recent if now - t < 0.2]
                    if any(k == key for k, _t in self._recent):
                        return False, 0
                    self._recent.append((key, now))
                    self._callback(int(msg.wParam))
        return False, 0


class ShortcutManager(QObject):
    """管理全局热键的注册、冲突检测与触发分发。"""

    triggered = Signal(str)            # 动作名，如 "toggle_auto"
    status_changed = Signal(dict)      # {action: {"ok": bool, "message": str, "hotkey": str}}

    def __init__(self, app, hwnd: int, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._app = app
        self._hwnd = int(hwnd)
        self._mapping: dict[str, str] = dict(DEFAULT_HOTKEYS)
        self._registered: dict[str, int] = {}
        self._next_id = 1
        self._suspended = False
        self._statuses: dict[str, dict[str, Any]] = {
            a: {"ok": True, "message": "未注册", "hotkey": ""} for a, _ in HOTKEY_ACTIONS
        }
        self._filter = _NativeEventFilter(self._on_hotkey_id)
        if app is not None:
            app.installNativeEventFilter(self._filter)

    # ---------- 对外接口 ----------
    @property
    def statuses(self) -> dict[str, dict[str, Any]]:
        return {k: dict(v) for k, v in self._statuses.items()}

    def is_active(self, action: str) -> bool:
        """该动作的全局热键当前是否注册成功。"""
        return action in self._registered

    def update(self, mapping: dict[str, str]) -> None:
        """更新热键映射并重新注册全部热键。"""
        clean: dict[str, str] = {}
        for action, _ in HOTKEY_ACTIONS:
            raw = mapping.get(action, "") if isinstance(mapping, dict) else ""
            if not isinstance(raw, str):
                raw = ""
            canon = canonical_hotkey(raw) if raw.strip() else ""
            clean[action] = canon if canon else ""
        self._mapping = clean
        if self._suspended:
            return
        self._re_register()

    def suspend(self) -> None:
        """临时注销全部全局热键（设置界面录制新按键时使用）。"""
        if self._suspended:
            return
        self._suspended = True
        self._unregister_all()

    def resume(self) -> None:
        if not self._suspended:
            return
        self._suspended = False
        self._re_register()

    def unregister_all(self) -> None:
        self._unregister_all()

    def dispose(self) -> None:
        self.unregister_all()
        if self._app is not None:
            try:
                self._app.removeNativeEventFilter(self._filter)
            except Exception:
                pass

    # ---------- 内部 ----------
    def _unregister_all(self) -> None:
        if sys.platform != "win32":
            self._registered.clear()
            return
        for _action, hk_id in list(self._registered.items()):
            try:
                _user32.UnregisterHotKey(self._hwnd, hk_id)
            except Exception:
                pass
        self._registered.clear()

    def _re_register(self) -> None:
        self._unregister_all()
        statuses: dict[str, dict[str, Any]] = {}
        used: dict[tuple[int, int], str] = {}
        for action, _label in HOTKEY_ACTIONS:
            text = self._mapping.get(action, "")
            if not text:
                statuses[action] = {"ok": True, "message": "未设置（仅窗口内生效）", "hotkey": ""}
                continue
            parsed = parse_hotkey(text)
            if parsed is None or not validate_hotkey(text)[0]:
                statuses[action] = {"ok": False, "message": "快捷键格式无效", "hotkey": text}
                continue
            if parsed in used:
                statuses[action] = {"ok": False, "message": "与其他功能快捷键重复", "hotkey": text}
                continue
            used[parsed] = action
            if sys.platform != "win32":
                statuses[action] = {"ok": False, "message": "当前系统不支持全局热键", "hotkey": text}
                continue
            mods, vk = parsed
            hk_id = self._next_id
            self._next_id += 1
            if self._next_id > 0x7FFF:
                self._next_id = 1
            ok = bool(_user32.RegisterHotKey(self._hwnd, hk_id, mods | MOD_NOREPEAT, vk))
            if ok:
                self._registered[action] = hk_id
                statuses[action] = {"ok": True, "message": "已生效（全局）", "hotkey": text}
            else:
                err = ctypes.get_last_error()
                if err == ERROR_HOTKEY_ALREADY_REGISTERED:
                    msg = "已被其他程序占用，仅窗口内生效"
                else:
                    msg = f"注册失败（错误码 {err}），仅窗口内生效"
                statuses[action] = {"ok": False, "message": msg, "hotkey": text}
        self._statuses = statuses
        self.status_changed.emit(self.statuses)

    def _on_hotkey_id(self, hk_id: int) -> None:
        for action, reg_id in self._registered.items():
            if reg_id == hk_id:
                self.triggered.emit(action)
                return
