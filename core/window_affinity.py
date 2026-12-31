"""第三阶段录制辅助：Win32 窗口显示亲和性（OBS 等捕获排除）与鼠标穿透样式。

- OBS 捕获排除：SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE=0x11)，Windows 10 2004
  （build 19041）及以上支持。屏幕上正常显示，但屏幕/窗口捕获（OBS 的 Windows 10 捕获方式）不会录入。
  注意：并非所有 OBS 捕获模式都遵守该标记；若无法排除，可使用独立显示器 / 裁剪捕获区域 / F10 隐藏悬浮窗等替代方案。
- 鼠标穿透：给悬浮窗加 WS_EX_TRANSPARENT（配合 WA_TranslucentBackground 已有的分层窗口），
  鼠标事件直接落到下方窗口；必须由全局热键解除（应用层负责检查热键是否生效后再开启）。
"""
from __future__ import annotations

import ctypes
import sys

WDA_NONE = 0x00000000
WDA_MONITOR = 0x00000001
WDA_EXCLUDEFROMCAPTURE = 0x00000011

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020

_EXCLUDE_MIN_BUILD = 19041  # Windows 10 2004

if sys.platform == "win32":
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
    _user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
    _user32.GetWindowDisplayAffinity.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowDisplayAffinity.restype = wintypes.BOOL
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, wintypes.UINT,
    ]
    _user32.SetWindowPos.restype = wintypes.BOOL
    _set_long = getattr(_user32, "SetWindowLongPtrW", None)
    _get_long = getattr(_user32, "GetWindowLongPtrW", None)
    if _set_long is not None and _get_long is not None:
        _set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        _set_long.restype = ctypes.c_ssize_t
        _get_long.argtypes = [wintypes.HWND, ctypes.c_int]
        _get_long.restype = ctypes.c_ssize_t
    else:  # 32 位解释器回退
        _set_long = _user32.SetWindowLongW
        _get_long = _user32.GetWindowLongW
        _set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        _set_long.restype = ctypes.c_long
        _get_long.argtypes = [wintypes.HWND, ctypes.c_int]
        _get_long.restype = ctypes.c_long


def is_capture_exclusion_supported() -> bool:
    """当前系统是否支持 WDA_EXCLUDEFROMCAPTURE（Windows 10 2004+）。"""
    if sys.platform != "win32":
        return False
    try:
        return int(sys.getwindowsversion().build) >= _EXCLUDE_MIN_BUILD
    except Exception:
        return False


def get_display_affinity(hwnd: int) -> int | None:
    """读取窗口当前的显示亲和性；失败返回 None。"""
    if sys.platform != "win32" or not hwnd:
        return None
    value = ctypes.c_uint32(0)
    ok = _user32.GetWindowDisplayAffinity(int(hwnd), ctypes.byref(value))
    if not ok:
        return None
    return int(value.value)


def set_exclude_from_capture(hwnd: int, enabled: bool) -> tuple[bool, str]:
    """开启/关闭屏幕捕获排除。返回 (成功, 说明)。"""
    if sys.platform != "win32":
        return False, "仅支持 Windows 系统"
    if not hwnd:
        return False, "窗口尚未创建"
    if enabled and not is_capture_exclusion_supported():
        return False, "需要 Windows 10 2004（build 19041）及以上才支持捕获排除；可改用独立显示器或缩小捕获区域"
    affinity = WDA_EXCLUDEFROMCAPTURE if enabled else WDA_NONE
    ctypes.set_last_error(0)
    ok = bool(_user32.SetWindowDisplayAffinity(int(hwnd), affinity))
    if not ok:
        err = ctypes.get_last_error()
        return False, f"设置捕获排除失败（错误码 {err}）；可改用独立显示器或缩小捕获区域"
    current = get_display_affinity(hwnd)
    if enabled and current != WDA_EXCLUDEFROMCAPTURE:
        return False, f"捕获排除未生效（当前亲和性 0x{current or 0:X}）"
    if not enabled and current == WDA_EXCLUDEFROMCAPTURE:
        return False, "取消捕获排除未生效"
    return True, "已开启：提词窗不会出现在 OBS 捕获画面中" if enabled else "已关闭捕获排除"


def set_click_through(hwnd: int, enabled: bool) -> tuple[bool, str]:
    """设置/取消窗口鼠标穿透（WS_EX_TRANSPARENT）。"""
    if sys.platform != "win32":
        return False, "仅支持 Windows 系统"
    if not hwnd:
        return False, "窗口尚未创建"
    ex = int(_get_long(int(hwnd), GWL_EXSTYLE))
    if enabled:
        new_ex = ex | WS_EX_TRANSPARENT | WS_EX_LAYERED
    else:
        new_ex = ex & ~WS_EX_TRANSPARENT
    if new_ex != ex:
        ctypes.set_last_error(0)
        _set_long(int(hwnd), GWL_EXSTYLE, new_ex)
        err = ctypes.get_last_error()
        if err:
            return False, f"设置鼠标穿透失败（错误码 {err}）"
        _user32.SetWindowPos(
            int(hwnd), 0, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )
    actual = is_click_through(hwnd)
    if actual != bool(enabled):
        return False, "鼠标穿透状态未生效"
    return True, "鼠标穿透已开启" if enabled else "鼠标穿透已关闭"


def is_click_through(hwnd: int) -> bool:
    if sys.platform != "win32" or not hwnd:
        return False
    ex = int(_get_long(int(hwnd), GWL_EXSTYLE))
    return bool(ex & WS_EX_TRANSPARENT)


def get_window_ex_style(hwnd: int) -> int:
    if sys.platform != "win32" or not hwnd:
        return 0
    return int(_get_long(int(hwnd), GWL_EXSTYLE))
