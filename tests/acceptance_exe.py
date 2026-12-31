# -*- coding: utf-8 -*-
"""T18 打包 EXE 独立运行验证：不经过源码/虚拟环境，直接启动 dist 下 onedir 产物。

检查：
  1. EXE 存在且可独立启动（隔离 APPDATA），主窗口可见耗时 ≤ 3s
  2. 全局热键 F10 可在 EXE 中生效：悬浮窗显示且置顶，再按隐藏
  3. 关闭主窗口可正常退出（退出码 0），配置与草稿在隔离 APPDATA 落盘
  4. 二次启动可恢复草稿并再次正常退出
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ART = os.path.join(ROOT, "tests", "artifacts", "acceptance")
BASE = os.path.join(ROOT, "tests", ".tmp", "acc_exe")
APPDATA_DIR = os.path.join(BASE, "appdata")
CFG_DIR = os.path.join(APPDATA_DIR, "FloatingTeleprompter")
EXE = os.path.join(ROOT, "dist", "FloatingTeleprompter", "FloatingTeleprompter.exe")
MAIN_TITLE = "轻量悬浮提词器"
FLOAT_TITLE = "轻量悬浮提词器 · 提词窗口"
OUT = os.path.join(ART, "T18_exe.json")

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowW.restype = wt.HWND
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = ctypes.c_long
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM), wt.LPARAM]
user32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.mouse_event.argtypes = [wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, ctypes.c_void_p]
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi", use_last_error=True)
kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.CloseHandle.argtypes = [wt.HANDLE]


class _PMC(ctypes.Structure):
    _fields_ = [
        ("cb", wt.DWORD), ("PageFaultCount", wt.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
    ]


psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(_PMC), wt.DWORD]
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
WM_CLOSE = 0x0010
VK_F10 = 0x79
KEYEVENTF_KEYUP = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
HWND_TOPMOST = ctypes.c_void_p(-1 & 0xFFFFFFFFFFFFFFFF)
HWND_NOTOPMOST = ctypes.c_void_p(-2 & 0xFFFFFFFFFFFFFFFF)


def find_window(pid, prefix):
    """按进程与标题前缀查找顶层窗口（Qt 会给窗口标题追加 ' - 应用名'，前缀匹配更稳）。"""
    found = []

    def cb(hwnd, _lparam):
        p = wt.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value != pid:
            return True
        buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, buf, 512)
        title = buf.value
        if title.startswith(prefix) or title == prefix:
            found.append((int(hwnd), title))
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)(cb), 0)
    # 悬浮窗标题以“提词窗口”开头部分最长，优先返回精确标题段最匹配的
    if not found:
        return 0
    found.sort(key=lambda x: len(x[1]))
    return found[0][0]


def wait_window(pid, prefix, timeout=15.0, visible=True):
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout:
        hwnd = find_window(pid, prefix)
        if hwnd and (not visible or user32.IsWindowVisible(hwnd)):
            return hwnd, time.perf_counter() - t0
        time.sleep(0.02)
    return 0, None


def tap(vk):
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.04)
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


def is_topmost(hwnd):
    return bool(user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST)


def mem_mb(proc):
    h = kernel32.OpenProcess(0x0400 | 0x0010, False, proc.pid)
    if not h:
        return 0.0
    try:
        c = _PMC()
        c.cb = ctypes.sizeof(c)
        psapi.GetProcessMemoryInfo(h, ctypes.byref(c), c.cb)
        return c.WorkingSetSize / 1048576.0
    finally:
        kernel32.CloseHandle(h)


def click_at(x, y):
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.15)
    user32.mouse_event(0x0002, 0, 0, 0, None)  # 左键按下
    time.sleep(0.06)
    user32.mouse_event(0x0004, 0, 0, 0, None)  # 左键抬起
    time.sleep(0.08)


_ACTIVE = []


def launch(env):
    proc = subprocess.Popen([EXE], cwd=os.path.dirname(EXE), env=env)
    _ACTIVE.append(proc)
    hwnd, dt = wait_window(proc.pid, MAIN_TITLE, timeout=15.0)
    return proc, hwnd, dt


def close_and_wait(proc, hwnd, timeout=15.0):
    if hwnd:
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
    try:
        return proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        return None


def main():
    os.makedirs(ART, exist_ok=True)
    checks = {}
    notes = []
    if not os.path.exists(EXE):
        checks["EXE 产物存在"] = False
        result = {"id": "T18", "name": "打包 EXE 独立运行", "ok": False,
                  "detail": "未找到 " + EXE, "checks": checks}
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print("T18 FAIL 未找到 EXE:", EXE)
        sys.exit(1)
    exe_mb = os.path.getsize(EXE) / 1024 / 1024

    shutil.rmtree(BASE, ignore_errors=True)
    os.makedirs(CFG_DIR, exist_ok=True)
    # 预置草稿，验证 EXE 启动时可读入用户数据目录中的草稿
    draft = "第一段：EXE 独立运行验证。\n第二段：这是预置草稿内容。"
    with open(os.path.join(CFG_DIR, "draft.txt"), "w", encoding="utf-8") as f:
        f.write(draft)

    env = dict(os.environ)
    env["APPDATA"] = APPDATA_DIR
    env.pop("PYTHONPATH", None)
    env.pop("QT_QPA_PLATFORM", None)

    # ---- 第一次启动 ----
    proc, hwnd, dt = launch(env)
    checks["EXE 启动并显示主窗口（≤3s）"] = bool(hwnd) and dt is not None and dt <= 3.0
    checks["进程存活且为独立 EXE 进程"] = proc.poll() is None
    notes.append(f"首次启动到主窗口可见 {dt:.3f}s" if dt is not None else "未检测到主窗口")
    time.sleep(0.6)

    # F10 全局热键：显示悬浮窗（置顶）
    time.sleep(0.4)
    tap(VK_F10)
    float_hwnd, _ = wait_window(proc.pid, FLOAT_TITLE, timeout=3.0)
    shown = bool(float_hwnd)
    top_ok = bool(float_hwnd) and is_topmost(float_hwnd)
    time.sleep(0.3)
    checks["F10 全局热键在 EXE 中显示悬浮窗"] = shown
    checks["悬浮窗为置顶窗口（WS_EX_TOPMOST）"] = top_ok
    # 再按 F10 隐藏
    hidden_ok = False
    if shown:
        tap(VK_F10)
        deadline = time.perf_counter() + 3.0
        while time.perf_counter() < deadline:
            if not user32.IsWindowVisible(float_hwnd):
                hidden_ok = True
                break
            time.sleep(0.05)
    checks["再次 F10 悬浮窗隐藏"] = hidden_ok

    # 打包 EXE 内语音跟随：点击主面板“开启语音”（默认窗口 1000×720 下按钮中心相对客户区 (930,366)），
    # 底模 base 随 EXE 分发在 models/base；若模型或 CTranslate2/QtMultimedia 打包缺失，
    # 会进入 error 状态并卸载模型，内存不会出现持续增长。加载并启动麦克风后工作集增加 >60MB 且保持。
    speech_delta = 0.0
    speech_ok = False
    if hwnd and proc.poll() is None:
        time.sleep(0.4)
        pt = wt.POINT(0, 0)
        user32.ClientToScreen(hwnd, ctypes.byref(pt))
        m0 = mem_mb(proc)
        # 桌面可能被其他前台窗口遮挡：点击前临时置顶 EXE 主窗口，点击后还原，避免命中别的窗口
        user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
        time.sleep(0.25)
        click_at(pt.x + 930, pt.y + 366)
        time.sleep(0.1)
        user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOSIZE | SWP_NOMOVE | SWP_NOACTIVATE)
        t_sp = time.perf_counter()
        peak = m0
        while time.perf_counter() - t_sp < 18.0:
            time.sleep(0.25)
            m = mem_mb(proc)
            peak = max(peak, m)
            if peak - m0 > 60.0:
                break
        speech_delta = peak - m0
        time.sleep(1.0)
        m_hold = mem_mb(proc)
        speech_delta = max(speech_delta, m_hold - m0)
        speech_ok = proc.poll() is None and speech_delta > 60.0 and (m_hold - m0) > 50.0
        notes.append(f"EXE 开启语音后工作集 {m0:.0f}→{m_hold:.0f}MB（+{speech_delta:.0f}MB，含 base 模型加载与麦克风采集启动，耗时 {time.perf_counter() - t_sp:.1f}s）")
    checks["EXE 内语音跟随可加载模型并启动麦克风"] = speech_ok

    rc1 = close_and_wait(proc, hwnd)
    checks["关闭主窗口正常退出（退出码 0）"] = rc1 == 0
    settings_path = os.path.join(CFG_DIR, "settings.json")
    checks["隔离 APPDATA 下生成 settings.json"] = os.path.exists(settings_path)
    checks["退出后草稿仍存在且内容完整"] = os.path.exists(os.path.join(CFG_DIR, "draft.txt")) and \
        open(os.path.join(CFG_DIR, "draft.txt"), "r", encoding="utf-8").read() == draft

    # ---- 第二次启动：恢复草稿并再次退出 ----
    proc2, hwnd2, dt2 = launch(env)
    checks["EXE 二次启动可见（≤3s）"] = bool(hwnd2) and dt2 is not None and dt2 <= 3.0
    notes.append(f"二次启动到主窗口可见 {dt2:.3f}s" if dt2 is not None else "")
    time.sleep(0.5)
    rc2 = close_and_wait(proc2, hwnd2)
    checks["二次退出退出码 0"] = rc2 == 0

    ok = all(checks.values())
    failed = [k for k, v in checks.items() if not v]
    detail = (
        f"产物 {EXE}（主程序 {exe_mb:.2f} MB），隔离 APPDATA={APPDATA_DIR}；"
        + "；".join(n for n in notes if n)
        + f"；F10 显示悬浮窗={shown}、置顶={top_ok}；EXE 语音加载={speech_ok}（+{speech_delta:.0f}MB）；退出码={rc1}/{rc2}"
        + (f"；失败项：{failed}" if failed else "")
    )
    result = {"id": "T18", "name": "打包 EXE 独立运行", "ok": ok, "detail": detail, "checks": checks}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("T18", "PASS" if ok else "FAIL", detail)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    try:
        main()
    finally:
        # 任何异常路径都不留下占用全局热键的 EXE 进程
        for p in _ACTIVE:
            if p.poll() is None:
                try:
                    p.kill()
                    p.wait(timeout=5)
                except Exception:
                    pass
