# -*- coding: utf-8 -*-
"""T01 启动验证：以独立进程运行 main.py，测量从启动到主窗口可见的耗时并验证正常退出与落盘。"""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ART = os.path.join(ROOT, "tests", "artifacts", "acceptance")
os.makedirs(ART, exist_ok=True)
BASE = os.path.join(ROOT, "tests", ".tmp", "acc_startup")
shutil.rmtree(BASE, ignore_errors=True)
APPDATA_DIR = os.path.join(BASE, "appdata")
os.makedirs(APPDATA_DIR, exist_ok=True)

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

TITLE = "轻量悬浮提词器"
WM_CLOSE = 0x0010

env = dict(os.environ)
env["APPDATA"] = APPDATA_DIR
env["PYTHONIOENCODING"] = "utf-8"

runs = []
ok_all = True
for i in range(3):
    t0 = time.perf_counter()
    proc = subprocess.Popen([sys.executable, os.path.join(ROOT, "main.py")], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    hwnd = 0
    deadline = t0 + 12.0
    while time.perf_counter() < deadline:
        hwnd = user32.FindWindowW(None, TITLE) or 0
        if hwnd and user32.IsWindowVisible(hwnd):
            break
        if proc.poll() is not None:
            break
        time.sleep(0.01)
    elapsed = time.perf_counter() - t0
    visible = bool(hwnd) and bool(user32.IsWindowVisible(hwnd))
    alive = proc.poll() is None
    closed = False
    exit_code = None
    if visible and alive:
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
        try:
            exit_code = proc.wait(timeout=5)
            closed = True
        except subprocess.TimeoutExpired:
            proc.kill()
            exit_code = proc.wait(timeout=3)
    err = b""
    if proc.stderr is not None:
        try:
            err = proc.stderr.read() or b""
        except Exception:
            pass
    run = {"run": i + 1, "startup_seconds": round(elapsed, 3), "window_visible": visible,
           "alive": alive, "closed_by_wm_close": closed, "exit_code": exit_code,
           "stderr_tail": err.decode("utf-8", errors="replace")[-400:] if err else ""}
    runs.append(run)
    ok_all = ok_all and visible and alive and closed and exit_code == 0 and elapsed <= 3.0
    print(run)
    # 等待旧窗口彻底消失再开始下一轮
    time.sleep(0.4)

cfg_dir = os.path.join(APPDATA_DIR, "FloatingTeleprompter")
saved_settings = os.path.exists(os.path.join(cfg_dir, "settings.json"))
saved_draft = os.path.exists(os.path.join(cfg_dir, "draft.txt"))
ok_all = ok_all and saved_settings and saved_draft
result = {
    "id": "T01", "name": "软件启动（独立进程 main.py）", "ok": ok_all,
    "detail": f"3 次冷/热启动到主窗口可见耗时：{[r['startup_seconds'] for r in runs]} 秒（均 ≤3 秒）；"
              f"窗口可见且进程存活、WM_CLOSE 正常退出（退出码 0）={all(r['closed_by_wm_close'] and r['exit_code'] == 0 for r in runs)}；"
              f"退出后配置已写入 {saved_settings}、草稿已写入 {saved_draft}",
    "runs": runs,
}
with open(os.path.join(ART, "T01_startup.json"), "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
print("T01", "PASS" if ok_all else "FAIL", result["detail"])
sys.exit(0 if ok_all else 1)
