# -*- coding: utf-8 -*-
"""长时间运行稳定性测试：空闲 + 自动滚动两阶段，采样进程内存/句柄/GDI/USER 对象与 CPU。

用法：
  python tests/stability_run.py                # 编排：子进程运行 600 秒（180s 空闲 + 420s 连续自动滚动）
  python tests/stability_run.py run <out.json> <seconds>   # 子进程内部使用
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
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

ART = os.path.join(ROOT, "tests", "artifacts", "acceptance")
BASE = os.path.join(ROOT, "tests", ".tmp", "stability")
CFG = os.path.join(BASE, "cfg")
OUT = os.path.join(ART, "stability.json")

IDLE_SECONDS = 180
AUTO_SECONDS = 420
SAMPLE_INTERVAL = 5.0


class PROCESS_MEMORY_COUNTERS_EX(ctypes.Structure):
    _fields_ = [
        ("cb", wt.DWORD),
        ("PageFaultCount", wt.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
        ("PrivateUsage", ctypes.c_size_t),
    ]


class FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wt.DWORD), ("dwHighDateTime", wt.DWORD)]


_psapi = ctypes.WinDLL("psapi", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32 = ctypes.WinDLL("user32", use_last_error=True)

_psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS_EX), wt.DWORD]
_psapi.GetProcessMemoryInfo.restype = wt.BOOL
_kernel32.GetProcessHandleCount.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
_kernel32.GetProcessHandleCount.restype = wt.BOOL
_kernel32.GetProcessTimes.argtypes = [wt.HANDLE, ctypes.POINTER(FILETIME), ctypes.POINTER(FILETIME),
                                      ctypes.POINTER(FILETIME), ctypes.POINTER(FILETIME)]
_kernel32.GetProcessTimes.restype = wt.BOOL
_user32.GetGuiResources.argtypes = [wt.HANDLE, wt.DWORD]
_user32.GetGuiResources.restype = wt.DWORD


def _ft_to_sec(ft):
    return ((ft.dwHighDateTime << 32) | ft.dwLowDateTime) / 1e7


def sample_process():
    h = _kernel32.GetCurrentProcess()
    counters = PROCESS_MEMORY_COUNTERS_EX()
    counters.cb = ctypes.sizeof(counters)
    _psapi.GetProcessMemoryInfo(h, ctypes.byref(counters), counters.cb)
    handles = wt.DWORD(0)
    _kernel32.GetProcessHandleCount(h, ctypes.byref(handles))
    c, e, k, u = FILETIME(), FILETIME(), FILETIME(), FILETIME()
    _kernel32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u))
    cpu_sec = _ft_to_sec(k) + _ft_to_sec(u)
    return {
        "rss_mb": round(counters.WorkingSetSize / (1024 * 1024), 2),
        "private_mb": round(counters.PrivateUsage / (1024 * 1024), 2),
        "peak_rss_mb": round(counters.PeakWorkingSetSize / (1024 * 1024), 2),
        "handles": int(handles.value),
        "gdi": int(_user32.GetGuiResources(h, 0)),
        "user_objects": int(_user32.GetGuiResources(h, 1)),
        "cpu_sec": round(cpu_sec, 3),
    }


def make_long_text(paragraphs=640):
    parts = []
    for i in range(1, paragraphs + 1):
        parts.append(
            f"第{i}段。这是长时间运行稳定性测试使用的逐字稿正文，用来验证悬浮提词器在持续自动滚动时"
            f"内存、句柄与绘图资源保持稳定，不随运行时间增长而泄漏。本段编号与内容均为自动生成。"
        )
    return "\n".join(parts)


def run_child(out_path, total_seconds):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from app.application import TeleprompterApplication
    from app.theme import app_font, build_palette, build_stylesheet

    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setPalette(build_palette())
    app.setFont(app_font())
    app.setStyleSheet(build_stylesheet())
    ctrl = TeleprompterApplication(app, config_dir=CFG)
    ctrl.window.resize(1000, 660)
    ctrl.start()
    ctrl.window.editor.set_plain_text(make_long_text())
    ctrl._doc_timer.stop()
    ctrl._sync_document()
    ctrl.enter_compact_mode()

    total_chars = len(ctrl.window.editor.get_text())
    state = {"t0": time.perf_counter(), "samples": [], "phase": "idle", "done": False}
    collect = {"cpu0": None, "t_cpu0": None}

    def dump():
        tmp = out_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"total_chars": total_chars, "idle_seconds": IDLE_SECONDS,
                       "auto_seconds": AUTO_SECONDS, "phase": state["phase"],
                       "samples": state["samples"]}, f, ensure_ascii=False)
        os.replace(tmp, out_path)

    def on_sample():
        if state["done"]:
            return
        t = time.perf_counter() - state["t0"]
        s = sample_process()
        s["t"] = round(t, 2)
        s["phase"] = state["phase"]
        state["samples"].append(s)
        dump()
        if t >= IDLE_SECONDS and state["phase"] == "idle":
            state["phase"] = "auto"
            ctrl.scroll.set_mode("auto")
            ctrl.scroll.scroll_top()
            ctrl.scroll.start_auto()
        if state["phase"] == "auto":
            sb = ctrl.floating.text_view.verticalScrollBar()
            # 接近底部时回到顶部，形成连续滚动负载
            if sb.maximum() > 0 and sb.value() >= sb.maximum() - 5:
                ctrl.scroll.scroll_top()
                ctrl.scroll.start_auto()
        if t >= total_seconds:
            finish()

    def finish():
        if state["done"]:
            return
        state["done"] = True
        timer.stop()
        s = sample_process()
        s["t"] = round(time.perf_counter() - state["t0"], 2)
        s["phase"] = state["phase"]
        state["samples"].append(s)
        dump()
        QTimer.singleShot(100, ctrl._on_main_close)

    timer = QTimer()
    timer.timeout.connect(on_sample)
    timer.start(int(SAMPLE_INTERVAL * 1000))
    # 预热后立刻取第一个样本
    QTimer.singleShot(1200, on_sample)
    # 看门狗：防止异常导致永不退出
    QTimer.singleShot(int((total_seconds + 40) * 1000), finish)
    app.exec()
    dump()


def orchestrate():
    os.makedirs(ART, exist_ok=True)
    shutil.rmtree(BASE, ignore_errors=True)
    os.makedirs(BASE, exist_ok=True)
    cfg_tmp = os.path.join(BASE, "cfg")
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["QT_QPA_PLATFORM"] = "windows"
    # 子进程内使用固定 CFG 路径（模块级常量）
    child_out = os.path.join(BASE, "child.json")
    total = IDLE_SECONDS + AUTO_SECONDS
    print(f"启动稳定性测试：{total}s（空闲 {IDLE_SECONDS}s + 自动滚动 {AUTO_SECONDS}s），采样间隔 {SAMPLE_INTERVAL}s")
    t0 = time.perf_counter()
    p = subprocess.run([sys.executable, os.path.abspath(__file__), "run", child_out, str(total)],
                       cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=total + 120)
    print(p.stdout)
    if p.stderr.strip():
        print("STDERR:", p.stderr[-2000:])
    elapsed = time.perf_counter() - t0
    if not os.path.exists(child_out):
        result = {"ok": False, "detail": f"子进程未产出数据（exit={p.returncode}，耗时 {elapsed:.1f}s）"}
        with open(OUT, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print("STABILITY FAIL", result["detail"])
        sys.exit(1)

    with open(child_out, "r", encoding="utf-8") as f:
        data = json.load(f)
    samples = data["samples"]

    def avg(items, key):
        return sum(x[key] for x in items) / max(1, len(items))

    # 基线取预热后 15–40 秒的样本；结尾取最后 30 秒的样本
    base = [x for x in samples if 15 <= x["t"] <= 40]
    tail = [x for x in samples if x["t"] >= samples[-1]["t"] - 30]
    if not base:
        base = samples[:3]
    if not tail:
        tail = samples[-3:]

    def summary(key):
        b, e = avg(base, key), avg(tail, key)
        return b, e, e - b

    rss_b, rss_e, rss_d = summary("rss_mb")
    priv_b, priv_e, priv_d = summary("private_mb")
    h_b, h_e, h_d = summary("handles")
    g_b, g_e, g_d = summary("gdi")
    u_b, u_e, u_d = summary("user_objects")
    peak_rss = max(x["peak_rss_mb"] for x in samples)

    auto = [x for x in samples if x["phase"] == "auto"]
    idle = [x for x in samples if x["phase"] == "idle"]
    cpu_auto_pct = None
    if len(auto) >= 2:
        dt = auto[-1]["t"] - auto[0]["t"]
        dc = auto[-1]["cpu_sec"] - auto[0]["cpu_sec"]
        if dt > 0:
            cpu_auto_pct = round(dc / dt * 100, 2)
    cpu_idle_pct = None
    if len(idle) >= 2:
        dt = idle[-1]["t"] - idle[0]["t"]
        dc = idle[-1]["cpu_sec"] - idle[0]["cpu_sec"]
        if dt > 0:
            cpu_idle_pct = round(dc / dt * 100, 2)

    checks = {
        "子进程正常退出（exit=0）": p.returncode == 0,
        "采样覆盖空闲与自动滚动两阶段": bool(idle) and bool(auto),
        "采样点数 ≥ 60": len(samples) >= 60,
        "常驻内存回落后净增长 ≤ 15MB": rss_d <= 15.0,
        "私有内存净增长 ≤ 20MB": priv_d <= 20.0,
        "句柄净增长 ≤ 10": h_d <= 10.0,
        "GDI 对象净增长 ≤ 20": g_d <= 20.0,
        "USER 对象净增长 ≤ 20": u_d <= 20.0,
        "自动滚动阶段 CPU 平均占用 ≤ 25%": cpu_auto_pct is not None and cpu_auto_pct <= 25.0,
    }
    ok = all(checks.values())
    failed = [k for k, v in checks.items() if not v]
    detail = (
        f"时长 {elapsed:.0f}s（52056+ 字/640 段长稿，精简模式）："
        f"RSS {rss_b:.1f}→{rss_e:.1f} MB（Δ{rss_d:+.2f} MB，峰值 {peak_rss:.1f} MB）；"
        f"私有内存 {priv_b:.1f}→{priv_e:.1f} MB（Δ{priv_d:+.2f} MB）；"
        f"句柄 {h_b:.0f}→{h_e:.0f}（Δ{h_d:+.0f}）；GDI {g_b:.0f}→{g_e:.0f}（Δ{g_d:+.0f}）；"
        f"USER {u_b:.0f}→{u_e:.0f}（Δ{u_d:+.0f}）；"
        f"空闲 CPU {cpu_idle_pct}%，自动滚动 CPU {cpu_auto_pct}%；采样 {len(samples)} 次"
        + (f"；失败项：{failed}" if failed else "")
    )
    result = {
        "id": "STABILITY", "name": "长时间运行稳定性（空闲 + 连续自动滚动）", "ok": ok,
        "elapsed_seconds": round(elapsed, 1), "total_chars": data.get("total_chars"),
        "detail": detail, "checks": checks, "samples": samples,
    }
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("STABILITY", "PASS" if ok else "FAIL", detail)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "run":
        run_child(sys.argv[2], float(sys.argv[3]))
    else:
        orchestrate()
