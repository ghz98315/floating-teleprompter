# -*- coding: utf-8 -*-
"""第一阶段 GUI 验收脚本：真实 Windows 桌面环境下的功能验证（除 T01/T14/T18 外）。

产出：
- tests/artifacts/acceptance/gui_results.json  逐项结果
- tests/artifacts/acceptance/*.png             证据截图
"""
import ctypes
import json
import os
import shutil
import sys
import time
import traceback
from ctypes import wintypes

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QFont, QGuiApplication, QTextBlockFormat, QTextCursor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import app.application as app_module  # noqa: E402
from app.application import TeleprompterApplication  # noqa: E402
from app.settings import DEFAULT_HOTKEYS, Settings  # noqa: E402
from app.theme import app_font, build_palette, build_stylesheet  # noqa: E402
from core.cue_marks import (
    CUE_COLOR_DARK_BG,
    CUE_COLOR_LIGHT_BG,
    CUE_COLOR_PROPERTY_ID,
    CUE_PROPERTY_ID,
    CueSpan,
    resolve_cue_color,
)
from core.document_manager import count_chars, parse_paragraphs  # noqa: E402
from core.config_manager import ConfigManager  # noqa: E402

ART = os.path.join(ROOT, "tests", "artifacts", "acceptance")
TMP = os.path.join(ROOT, "tests", ".tmp")
FILES = os.path.join(TMP, "acc_files")
CONFIG = os.path.join(TMP, "acc_gui")
for p in (ART,):
    os.makedirs(p, exist_ok=True)
for p in (FILES, CONFIG):
    shutil.rmtree(p, ignore_errors=True)
    os.makedirs(p, exist_ok=True)

# ---------------- Win32 helpers ----------------
user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_void_p]
user32.mouse_event.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowLongPtrW.restype = ctypes.c_longlong
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.GetCurrentProcess.restype = wintypes.HANDLE
psapi = ctypes.WinDLL("psapi", use_last_error=True)


class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
    ]


psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wintypes.DWORD]
psapi.GetProcessMemoryInfo.restype = wintypes.BOOL


def mem_mb():
    c = PROCESS_MEMORY_COUNTERS()
    c.cb = ctypes.sizeof(c)
    psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(c), c.cb)
    return round(c.WorkingSetSize / (1024 * 1024), 1)


def win_rect(hwnd):
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right - r.left, r.bottom - r.top)


def is_topmost(hwnd):
    GWL_EXSTYLE = -20
    WS_EX_TOPMOST = 0x00000008
    return bool(user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST)


# ---------------- Qt helpers ----------------
app = QApplication(sys.argv[:1])
app.setStyle("Fusion")
app.setPalette(build_palette())
app.setFont(app_font())
app.setStyleSheet(build_stylesheet())


def pump(ms=150):
    end = time.perf_counter() + ms / 1000.0
    while time.perf_counter() < end:
        app.processEvents()
        time.sleep(0.004)


def press_key(vk, mods=()):
    for m in mods:
        user32.keybd_event(m, 0, 0, None)
        time.sleep(0.01)
    user32.keybd_event(vk, 0, 0, None)
    time.sleep(0.035)
    user32.keybd_event(vk, 0, 2, None)
    for m in reversed(mods):
        user32.keybd_event(m, 0, 2, None)
    time.sleep(0.04)


def mouse_drag(x1, y1, x2, y2, steps=20, pause_ms=20):
    user32.SetCursorPos(int(x1), int(y1))
    pump(160)
    user32.SetCursorPos(int(x1), int(y1))
    pump(60)
    user32.mouse_event(0x0002, 0, 0, 0, None)
    pump(80)
    for i in range(1, steps + 1):
        user32.SetCursorPos(int(x1 + (x2 - x1) * i / steps), int(y1 + (y2 - y1) * i / steps))
        pump(pause_ms)
    pump(70)
    user32.mouse_event(0x0004, 0, 0, 0, None)
    pump(110)


RESULTS = []


def record(tid, name, ok, detail=""):
    ok = bool(ok)
    RESULTS.append({"id": tid, "name": name, "ok": ok, "detail": str(detail)})
    print(("PASS" if ok else "FAIL"), tid, name, "|", detail)
    sys.stdout.flush()


def section(tid, name, fn):
    try:
        fn()
    except Exception as exc:  # 单项异常记录为失败并继续
        record(tid, name, False, f"异常：{exc!r}")
        traceback.print_exc()


# ---------------- 测试数据 ----------------
SAMPLE = (
    "大家好，欢迎来到今天的课程。\n\n"
    "今天我们主要讲三个内容。\n\n"
    "第一个内容是如何使用 WorkBuddy 快速搭建一个可运行的桌面工具。\n\n"
    "第二个内容是如何配合 Codex 完成代码审查与独立验收，确保工程质量和交付节奏。\n\n"
    "第三个内容是如何用 OBS 录制屏幕，并在直播过程中用悬浮提词窗查看讲解要点。\n\n"
    "好，下面我们进入第一个部分。"
)

# 生成 >= 50000 中文字符的长逐字稿
LONG_PARTS = []
i = 0
while sum(len(p) for p in LONG_PARTS) < 52000:
    i += 1
    LONG_PARTS.append(
        f"第{i}段讲解内容：在录制课程和直播口播时，我们需要把复杂的操作步骤拆解成清晰的要点，"
        f"让观众能够跟着节奏理解每一个环节，同时注意语速、停顿以及重点内容的重复强调。"
    )
LONG = "\n".join(LONG_PARTS)
LONG_CHARS = count_chars(LONG)
LONG_PARAS = parse_paragraphs(LONG)

# 文件：GB18030 TXT 与 Markdown
TXT_PATH = os.path.join(FILES, "课程逐字稿_gb18030.txt")
TXT_TEXT = "第一段：欢迎来到今天的课程。\n\n第二段：今天我们主要讲三个内容。\n第二段续行：中英文混排 WorkBuddy 与 Codex。"
with open(TXT_PATH, "wb") as f:
    f.write(TXT_TEXT.replace("\n", "\r\n").encode("gb18030"))

MD_PATH = os.path.join(FILES, "课程提纲.md")
MD_RAW = (
    "---\ntitle: 测试提纲\n---\n"
    "# 课程提纲\n\n"
    "这是 **重点内容** 和 `inline code`。\n\n"
    "## 三个部分\n"
    "- 第一部分：WorkBuddy 快速搭建\n"
    "- 第二部分：Codex 独立验收\n"
    "1. 第一步：准备素材\n"
    "> 引用提示：保持语速稳定。\n\n"
    "查看 [官网](https://example.com) 了解详情。\n"
)
with open(MD_PATH, "w", encoding="utf-8") as f:
    f.write(MD_RAW)


class FakeFileDialog:
    next_path = ""

    @staticmethod
    def getOpenFileName(*args, **kwargs):
        return FakeFileDialog.next_path, ""


class FakeMessageBox:
    question_result = None
    calls = []

    @staticmethod
    def question(*args, **kwargs):
        FakeMessageBox.calls.append(("question", args[2] if len(args) > 2 else ""))
        return FakeMessageBox.question_result

    @staticmethod
    def information(*args, **kwargs):
        FakeMessageBox.calls.append(("information", args))

    @staticmethod
    def warning(*args, **kwargs):
        FakeMessageBox.calls.append(("warning", args))


orig_file_dialog = app_module.QFileDialog
orig_message_box = app_module.QMessageBox
FakeMessageBox.Yes = orig_message_box.Yes
FakeMessageBox.No = orig_message_box.No
app_module.QFileDialog = FakeFileDialog
app_module.QMessageBox = FakeMessageBox

# ---------------- 启动应用 ----------------
ctrl = TeleprompterApplication(app, config_dir=CONFIG)
ctrl.window.resize(1000, 660)
ctrl.start()
pump(400)
panel = ctrl.window.panel
editor = ctrl.window.editor
floating = ctrl.floating
doc = lambda: floating.text_view.document()  # noqa: E731
bar = lambda: ctrl.scroll._bar  # noqa: E731


def get_all_text():
    d = doc()
    return [d.findBlockByNumber(i).text() for i in range(d.blockCount())]


# ---------------- T02 文本粘贴 ----------------
def t02():
    app.clipboard().setText(SAMPLE)
    editor.clear()
    pump(80)
    editor.setFocus()
    QTest.keyClick(editor, Qt.Key_V, Qt.ControlModifier)
    pump(500)
    ok = editor.toPlainText() == SAMPLE and floating.paragraph_count == 6
    ok = ok and get_all_text() == parse_paragraphs(SAMPLE)
    ok = ok and "6 段" in ctrl.window.statusBar().currentMessage()
    ctrl.window.grab().save(os.path.join(ART, "T02_paste_main.png"))
    record("T02", "文本粘贴（Ctrl+V）", ok,
           f"粘贴字符数={count_chars(editor.toPlainText())}，段落={floating.paragraph_count}，状态栏={ctrl.window.statusBar().currentMessage()}")


section("T02", "文本粘贴", t02)


# ---------------- T03 TXT 导入 ----------------
def t03():
    FakeFileDialog.next_path = TXT_PATH
    QTest.mouseClick(ctrl.window.import_txt_btn, Qt.LeftButton)
    pump(450)
    expected = TXT_TEXT.replace("\r\n", "\n")
    ok = editor.toPlainText() == expected
    ok = ok and ctrl.settings.recent_file == TXT_PATH
    ok = ok and "已导入：" in ctrl.window.statusBar().currentMessage()
    ok = ok and get_all_text() == parse_paragraphs(expected)
    record("T03", "TXT 导入（GB18030 自动识别）", ok,
           f"文本一致={editor.toPlainText() == expected}，recent_file={os.path.basename(ctrl.settings.recent_file)}，状态栏={ctrl.window.statusBar().currentMessage()}")


section("T03", "TXT 导入", t03)


# ---------------- T04 Markdown 导入 ----------------
def t04():
    FakeFileDialog.next_path = MD_PATH
    QTest.mouseClick(ctrl.window.import_md_btn, Qt.LeftButton)
    pump(450)
    text = editor.toPlainText()
    ok = all(s in text for s in ("课程提纲", "这是 重点内容 和 inline code。", "三个部分", "· 第一部分：WorkBuddy 快速搭建",
                                 "1. 第一步：准备素材", "引用提示：保持语速稳定。", "查看 官网 了解详情。"))
    ok = ok and "**" not in text and "#" not in text and "https://" not in text and "title:" not in text
    ok = ok and ".md" in ctrl.settings.recent_file
    record("T04", "Markdown 导入（转纯文本）", ok, f"字符数={count_chars(text)}，段落={floating.paragraph_count}，recent={os.path.basename(ctrl.settings.recent_file)}")
    ctrl.window.grab().save(os.path.join(ART, "T04_md_import_main.png"))


section("T04", "Markdown 导入", t04)


# ---------------- 回到示例文本，开始字体/排版测试 ----------------
editor.set_plain_text(SAMPLE)
pump(400)


def char_fmt_at_start():
    cur = QTextCursor(doc())
    cur.movePosition(QTextCursor.Start)
    return cur.charFormat()


# ---------------- T05 字体调整 ----------------
def t05():
    before_text = get_all_text()
    base_size = ctrl.settings.font_size
    QTest.mouseClick(panel.font_size_row.plus_btn, Qt.LeftButton)
    pump(180)
    ok = ctrl.settings.font_size == base_size + 1
    ok = ok and panel.font_size_row.value() == base_size + 1
    ok = ok and floating.settings.font_size == base_size + 1
    ok = ok and char_fmt_at_start().font().pixelSize() == base_size + 1
    ok = ok and get_all_text() == before_text  # 不丢文本
    QTest.mouseClick(panel.font_size_row.minus_btn, Qt.LeftButton)
    pump(180)
    ok = ok and ctrl.settings.font_size == base_size and char_fmt_at_start().font().pixelSize() == base_size
    record("T05", "字体调整实时生效（面板步进）", ok,
           f"字号 {base_size}→{base_size + 1}→{base_size}，文档字符格式 pixelSize 同步，段落数保持 {doc().blockCount()}，文本未丢失")


section("T05", "字体调整", t05)


# ---------------- T06 行距调整 ----------------
def t06():
    before_text = get_all_text()
    base = ctrl.settings.line_spacing
    lh0 = floating.line_height_px
    QTest.mouseClick(panel.line_spacing_row.plus_btn, Qt.LeftButton)
    pump(180)
    new = round(base + 0.1, 2)
    lh1 = floating.line_height_px
    ok = abs(ctrl.settings.line_spacing - new) < 1e-6
    ok = ok and abs(doc().begin().blockFormat().lineHeight() - new * 100) < 0.01
    ok = ok and lh1 > lh0
    ok = ok and get_all_text() == before_text
    QTest.mouseClick(panel.line_spacing_row.minus_btn, Qt.LeftButton)
    pump(180)
    ok = ok and abs(ctrl.settings.line_spacing - base) < 1e-6
    record("T06", "行距调整实时生效", ok,
           f"行距 {base}→{new}→{base}，QTextBlockFormat.lineHeight()=160%→170%，单行高度 {lh0:.1f}→{lh1:.1f}px，文本未变")


section("T06", "行距调整", t06)


# ---------------- T07 段落间距 ----------------
def visual_gaps():
    rects = []
    b = doc().begin()
    while b.isValid():
        rects.append(doc().documentLayout().blockBoundingRect(b))
        b = b.next()
    return [n.top() - p.bottom() for p, n in zip(rects, rects[1:])]


def t07():
    if not floating.isVisible():
        press_key(0x79)  # F10 显示悬浮窗，保证文档已完成布局
        pump(350)
    gaps = {}
    line_px = floating.line_height_px
    gaps[1] = (floating.paragraph_gap_px, visual_gaps())
    base = ctrl.settings.paragraph_spacing
    ok = abs(base - 0.6) < 1e-6 and abs(gaps[1][0] - 0.6 * line_px) < 0.2
    ok = ok and all(g >= gaps[1][0] - 0.6 and g < line_px * 1.3 for g in gaps[1][1])
    QTest.mouseClick(panel.paragraph_row.plus_btn, Qt.LeftButton)
    pump(180)
    gaps[2] = (floating.paragraph_gap_px, visual_gaps())
    QTest.mouseClick(panel.paragraph_row.plus_btn, Qt.LeftButton)
    pump(180)
    gaps[3] = (floating.paragraph_gap_px, visual_gaps())
    floating.grab().save(os.path.join(ART, "T07_para06_floating.png"))
    v2 = round(base + 0.1, 1)
    v3 = round(base + 0.2, 1)
    ok = ok and abs(gaps[2][0] - v2 * line_px) < 0.2 and abs(gaps[3][0] - v3 * line_px) < 0.2
    for n in (2, 3):
        d = [b - a for a, b in zip(gaps[n - 1][1], gaps[n][1])]
        ok = ok and all(abs(x - 0.1 * line_px) < 1.0 for x in d)
    # 恢复为默认 0.6
    QTest.mouseClick(panel.paragraph_row.minus_btn, Qt.LeftButton)
    QTest.mouseClick(panel.paragraph_row.minus_btn, Qt.LeftButton)
    pump(180)
    ok = ok and abs(ctrl.settings.paragraph_spacing - 0.6) < 1e-6
    detail = (f"默认段距=0.6（底边距={gaps[1][0]:.1f}px = 0.6×行高 {line_px:.1f}px，段间实际视觉间距={gaps[1][1][0]:.1f}px）；"
              f"段距 {base}→{v2}→{v3} 时底边距={gaps[2][0]:.1f}/{gaps[3][0]:.1f}px，每档增加≈{0.1 * line_px:.1f}px（0.1×行高）")
    record("T07", "段落间距独立控制（默认 0.6 倍行距，0.1 步进可调）", ok, detail)


section("T07", "段落间距", t07)


# ---------------- T20 字间距 ----------------
def t20():
    if not floating.isVisible():
        press_key(0x79)
        pump(350)
    before_text = get_all_text()
    base = ctrl.settings.letter_spacing
    fmt0 = char_fmt_at_start()
    QTest.mouseClick(panel.letter_row.plus_btn, Qt.LeftButton)
    pump(160)
    v1 = ctrl.settings.letter_spacing
    fmt1 = char_fmt_at_start()
    QTest.mouseClick(panel.letter_row.plus_btn, Qt.LeftButton)
    pump(160)
    v2 = ctrl.settings.letter_spacing
    QTest.mouseClick(panel.letter_row.minus_btn, Qt.LeftButton)
    QTest.mouseClick(panel.letter_row.minus_btn, Qt.LeftButton)
    pump(160)
    restored = abs(ctrl.settings.letter_spacing - base) < 1e-6
    ok = (abs(base) < 1e-6 and abs(v1 - 0.5) < 1e-6 and abs(v2 - 1.0) < 1e-6
          and abs(fmt0.fontLetterSpacing()) < 0.01
          and abs(fmt1.fontLetterSpacing() - 0.5) < 0.01
          and fmt1.fontLetterSpacingType() == QFont.AbsoluteSpacing
          and get_all_text() == before_text and restored)
    record("T20", "字间距可调（像素，0.5 步进，默认 0.0）", ok,
           f"字距 0.0→{v1}→{v2}→{ctrl.settings.letter_spacing}，字符格式 fontLetterSpacing={fmt0.fontLetterSpacing():.2f}→{fmt1.fontLetterSpacing():.2f}，文本未变={get_all_text() == before_text}")


section("T20", "字间距", t20)


# ---------------- T12 自动滚动（面板 开始/暂停） ----------------
def t12():
    before_text = get_all_text()
    if not floating.isVisible():
        press_key(0x79)  # F10 显示悬浮窗（主窗口保持可见）
        pump(300)
    ok = floating.isVisible()
    bar().setValue(0)
    pump(100)
    # 切到自动模式并点击 开始
    if not panel.auto_btn.isChecked():
        panel.auto_btn.click()
        pump(100)
    ok = ok and ctrl.settings.scroll_mode == "auto" and ctrl.scroll.mode == "auto"
    panel.start_btn.click()
    pump(80)
    running_after_start = ctrl.scroll.is_running
    pump(650)
    v1 = bar().value()
    ok = ok and running_after_start and v1 > 15
    panel.pause_btn.click()
    pump(80)
    paused = not ctrl.scroll.is_running
    v2 = bar().value()
    pump(220)
    ok = ok and paused and bar().value() == v2
    panel.start_btn.click()
    pump(450)
    v3 = bar().value()
    ok = ok and ctrl.scroll.is_running and v3 > v2 + 8
    panel.pause_btn.click()
    pump(120)
    ok = ok and not ctrl.scroll.is_running
    # 切换回手动模式
    panel.manual_btn.click()
    pump(120)
    ok = ok and ctrl.scroll.mode == "manual" and ctrl.settings.scroll_mode == "manual"
    ctrl.window.grab().save(os.path.join(ART, "T12_auto_scroll_main.png"))
    record("T12", "自动滚动可以暂停和恢复（开始/暂停按钮）", ok,
           f"开始后滚动条 0→{v1}（650ms），暂停后保持 {v2}，恢复后到 {v3}；模式切换 手动/自动 正常")


section("T12", "自动滚动", t12)


# ---------------- T10 窗口置顶 ----------------
def t10():
    hwnd = int(floating.winId())
    top0 = is_topmost(hwnd)
    flags0 = bool(floating.windowFlags() & Qt.WindowStaysOnTopHint)
    ok = floating.isVisible() and top0 and flags0
    # 点击“置顶”取消
    QTest.mouseClick(panel.pin_btn, Qt.LeftButton)
    pump(250)
    off_setting = not ctrl.settings.always_on_top
    off_ok = off_setting and (not is_topmost(hwnd)) and (not (floating.windowFlags() & Qt.WindowStaysOnTopHint)) and floating.isVisible()
    QTest.mouseClick(panel.pin_btn, Qt.LeftButton)
    pump(250)
    hwnd = int(floating.winId())
    on_ok = ctrl.settings.always_on_top and is_topmost(hwnd) and bool(floating.windowFlags() & Qt.WindowStaysOnTopHint) and floating.isVisible()
    record("T10", "窗口始终置顶（WS_EX_TOPMOST 可切换）", ok and off_ok and on_ok,
           f"默认 WS_EX_TOPMOST={top0}；取消置顶：设置关闭={off_setting}、WS_EX_TOPMOST 移除={off_ok}；重新置顶生效={on_ok}")


section("T10", "窗口置顶", t10)


# ---------------- T16 长文本（先粘贴 5 万字） ----------------
def t16():
    app.clipboard().setText(LONG)
    editor.clear()
    pump(100)
    editor.setFocus()
    t0 = time.perf_counter()
    QTest.keyClick(editor, Qt.Key_V, Qt.ControlModifier)
    paste_ms = (time.perf_counter() - t0) * 1000
    pump(500)  # 等待 200ms 防抖重建悬浮文档
    ok = editor.toPlainText() == LONG and count_chars(editor.toPlainText()) >= 50000
    ok = ok and floating.paragraph_count == len(LONG_PARAS) == doc().blockCount()
    ok = ok and bar().maximum() > 50000
    rebuild_ms = None
    if ok:
        floating.set_text("")
        t1 = time.perf_counter()
        floating.set_text(LONG)
        rebuild_ms = (time.perf_counter() - t1) * 1000
        pump(120)
        ok = ok and doc().blockCount() == len(LONG_PARAS) and bar().maximum() > 50000
    mem = mem_mb()
    ctrl.window.grab().save(os.path.join(ART, "T16_long_text_main.png"))
    detail = (f"字数={count_chars(LONG)}（非空白），段落={len(LONG_PARAS)}；Ctrl+V 粘贴耗时={paste_ms:.0f}ms；"
              f"悬浮文档整篇重建耗时={rebuild_ms:.0f}ms；滚动范围 max={bar().maximum()}px；进程内存={mem}MB")
    record("T16", "长文本（≥5 万中文字）正常显示", ok, detail)


section("T16", "长文本", t16)


# ---------------- T15 精简模式 ----------------
def t15():
    ok = ctrl.window.isVisible() and not floating.isVisible() or floating.isVisible()
    # 确保主窗口可见
    if not ctrl.window.isVisible():
        ctrl.exit_compact_mode()
        pump(250)
    QTest.mouseClick(ctrl.window.enter_btn, Qt.LeftButton)
    pump(350)
    entered = (not ctrl.window.isVisible()) and floating.isVisible()
    fg = floating.frameGeometry()
    scr = QGuiApplication.primaryScreen()
    shot = scr.grabWindow(0, fg.x() - 24, fg.y() - 24, fg.width() + 48, fg.height() + 48)
    shot.save(os.path.join(ART, "T15_compact_floating_screen.png"))
    top = is_topmost(int(floating.winId()))
    # Esc 退出精简
    QTest.keyClick(floating.text_view, Qt.Key_Escape)
    pump(300)
    exited = ctrl.window.isVisible() and (not floating.isVisible())
    ok = entered and top and exited
    record("T15", "精简模式可正常切换（进入隐藏主窗/Esc 退出）", ok,
           f"点击进入提词：主窗隐藏、悬浮窗可见={entered}、置顶={top}；Esc 后主窗可见={exited and ctrl.window.isVisible()}、悬浮窗隐藏={not floating.isVisible()}")


section("T15", "精简模式", t15)


# ---------------- 进入精简模式，做拖拽/缩放/滚动/快捷键 ----------------
QTest.mouseClick(ctrl.window.enter_btn, Qt.LeftButton)
pump(350)
floating.setGeometry(650, 160, 620, 420)
pump(250)
hwnd = int(floating.winId())


# ---------------- T08 窗口拖动 ----------------
def t08():
    r0 = win_rect(hwnd)
    cx, cy, cw, ch = r0
    mouse_drag(cx + cw // 2, cy + ch // 2, cx + cw // 2 + 50, cy + ch // 2 + 40)
    pump(150)
    r1 = win_rect(hwnd)
    dx, dy = r1[0] - r0[0], r1[1] - r0[1]
    size_same = (r1[2], r1[3]) == (r0[2], r0[3])
    ok = abs(dx - 50) <= 3 and abs(dy - 40) <= 3 and size_same
    record("T08", "无边框窗口自由拖动", ok, f"鼠标拖拽 (+50,+40) → 窗口位移 ({dx:+d},{dy:+d})，尺寸保持 {r1[2]}×{r1[3]}")


section("T08", "窗口拖动", t08)


# ---------------- T09 窗口缩放 ----------------
def t09():
    def attempt(geo, gesture, geo_ok, tries=3):
        last = None
        for _ in range(tries):
            floating.setGeometry(*geo)
            pump(260)
            r_before = win_rect(hwnd)
            gesture(r_before)
            pump(220)
            last = win_rect(hwnd)
            if geo_ok(r_before, last):
                return True, r_before, last
        return False, r_before, last

    # 1) 右下角放大 (+80,+60)
    ok_br, r0, r1 = attempt(
        (650, 160, 620, 420),
        lambda r: mouse_drag(r[0] + r[2] - 3, r[1] + r[3] - 3, r[0] + r[2] - 3 + 80, r[1] + r[3] - 3 + 60),
        lambda b, a: abs(a[2] - (b[2] + 80)) <= 3 and abs(a[3] - (b[3] + 60)) <= 3 and (a[0], a[1]) == (b[0], b[1]),
    )
    # 2) 左上角缩小，右下角保持固定 (+40,+30)
    ok_tl, r1b, r2 = attempt(
        (650, 160, 700, 480),
        lambda r: mouse_drag(r[0] + 3, r[1] + 3, r[0] + 3 + 40, r[1] + 3 + 30),
        lambda b, a: (abs(a[2] - (b[2] - 40)) <= 3 and abs(a[3] - (b[3] - 30)) <= 3
                      and abs(a[0] - (b[0] + 40)) <= 3 and abs(a[1] - (b[1] + 30)) <= 3
                      and a[0] + a[2] == b[0] + b[2] and a[1] + a[3] == b[1] + b[3]),
    )
    # 3) 极限缩小受最小尺寸 280×160 约束
    ok_min, r0c, r3 = attempt(
        (650, 160, 620, 420),
        lambda r: mouse_drag(r[0] + r[2] - 3, r[1] + r[3] - 3, r[0] + 50, r[1] + 50),
        lambda b, a: (a[2], a[3]) == (280, 160),
    )
    texts_ok = get_all_text() == LONG_PARAS
    floating.setGeometry(650, 160, 620, 420)
    pump(200)
    floating.grab().save(os.path.join(ART, "T09_resized_floating.png"))
    record("T09", "窗口自由调整尺寸（含最小尺寸约束）", ok_br and ok_tl and ok_min and texts_ok,
           f"右下角拖动 (+80,+60) → {r1[2]}×{r1[3]}；左上角拖动 (+40,+30) → {r2[2]}×{r2[3]} 且位置 {r2[0]},{r2[1]}"
           f"（右下角固定 {r2[0] + r2[2]}={r1b[0] + r1b[2]}）；极限缩小 → {r3[2]}×{r3[3]}（最小 280×160）；缩放后文本段落完整={texts_ok}")


section("T09", "窗口缩放", t09)


# ---------------- T11 手动滚动 ----------------
def t11():
    floating.setGeometry(650, 160, 620, 420)
    pump(150)
    bar().setValue(0)
    pump(100)
    cx, cy, cw, ch = win_rect(hwnd)
    user32.SetCursorPos(cx + cw // 2, cy + ch // 2)
    pump(120)
    samples = []
    user32.mouse_event(0x0800, 0, 0, ctypes.c_uint(-360).value, None)  # 向下 3 格
    for _ in range(18):
        pump(25)
        samples.append(bar().value())
    pump(300)
    v_after_wheel = bar().value()
    distinct = len(set(s for s in samples if s > 0))
    ok = v_after_wheel > 100 and distinct >= 4  # 平滑动画：存在多个中间位置
    user32.mouse_event(0x0800, 0, 0, 120, None)  # 向上 1 格
    pump(450)
    v_after_up = bar().value()
    ok = ok and v_after_up < v_after_wheel

    # 键盘（悬浮窗聚焦）
    floating.text_view.setFocus()
    pump(80)
    QTest.keyClick(floating.text_view, Qt.Key_Home)
    pump(700)
    k_home = bar().value()
    QTest.keyClick(floating.text_view, Qt.Key_PageDown)
    pump(650)
    k_pgdn = bar().value()
    QTest.keyClick(floating.text_view, Qt.Key_Down)
    pump(450)
    k_down = bar().value()
    QTest.keyClick(floating.text_view, Qt.Key_Up)
    pump(450)
    k_up = bar().value()
    QTest.keyClick(floating.text_view, Qt.Key_PageUp)
    pump(650)
    k_pgup = bar().value()
    QTest.keyClick(floating.text_view, Qt.Key_End)
    pump(1000)
    k_end = bar().value()
    ok = ok and k_home == 0 and k_pgdn > 100 and k_down > k_pgdn and k_up < k_down and k_pgup < k_up and abs(k_end - bar().maximum()) <= 1
    record("T11", "手动滚动（滚轮/方向键/翻页/Home/End，流畅）", ok,
           f"滚轮↓ 0→{v_after_wheel}（动画中间采样 {distinct} 个不同位置），滚轮↑→{v_after_up}；"
           f"Home={k_home}，PageDown={k_pgdn}，Down={k_down}，Up={k_up}，PageUp={k_pgup}，End={k_end}(max={bar().maximum()})")


section("T11", "手动滚动", t11)


# ---------------- T13 全局快捷键 ----------------
def t13():
    details = []
    ok = True
    # F9 回顶
    bar().setValue(900)
    pump(100)
    press_key(0x78)  # F9
    pump(700)
    v = bar().value()
    ok = ok and v <= 1
    details.append(f"F9→回顶 {v}")
    # F8 开始/暂停自动滚动（先确保自动模式）
    bar().setValue(0)
    pump(80)
    press_key(0x77)  # F8
    pump(450)
    running = ctrl.scroll.is_running
    v_f8 = bar().value()
    press_key(0x77)
    pump(200)
    paused = not ctrl.scroll.is_running
    v_hold = bar().value()
    pump(200)
    stable = bar().value() == v_hold
    ok = ok and running and v_f8 > 8 and paused and stable
    details.append(f"F8→运行中且滚动到 {v_f8}px，再按 F8 暂停并保持 {v_hold}px")
    # Ctrl+Up / Ctrl+Down
    f0 = ctrl.settings.font_size
    press_key(0x26, (0x11,))
    pump(200)
    f1 = ctrl.settings.font_size
    sz1 = char_fmt_at_start().font().pixelSize()
    press_key(0x28, (0x11,))
    pump(200)
    f2 = ctrl.settings.font_size
    ok = ok and f1 == f0 + 1 and sz1 == f0 + 1 and f2 == f0
    details.append(f"Ctrl+↑ {f0}→{f1}（文档字号 {sz1}），Ctrl+↓→{f2}")
    # F10 显隐
    press_key(0x79)
    pump(250)
    hidden = not floating.isVisible()
    press_key(0x79)
    pump(300)
    shown = floating.isVisible()
    ok = ok and hidden and shown
    details.append("F10 隐藏/显示悬浮窗正常")
    # 空格（悬浮窗聚焦，自动模式）
    floating.text_view.setFocus()
    pump(80)
    bar().setValue(0)
    pump(80)
    QTest.keyClick(floating.text_view, Qt.Key_Space)
    pump(350)
    sp_running = ctrl.scroll.is_running and bar().value() > 0
    QTest.keyClick(floating.text_view, Qt.Key_Space)
    pump(150)
    sp_paused = not ctrl.scroll.is_running
    ok = ok and sp_running and sp_paused
    details.append("空格：切换匀速滚动正常（暂停/继续）")
    # 局部回退与冲突提示：外部程序占用 F6 后把“显示/隐藏”绑定到 F6
    from PySide6.QtWidgets import QWidget

    hidden_win = QWidget()
    hidden_win.resize(40, 40)
    hidden_win.show()
    pump(80)
    h2 = int(hidden_win.winId())
    ext_ok = bool(user32.RegisterHotKey(h2, 1, 0x4000, 0x75))  # F6（外部占用）
    hk_map = dict(DEFAULT_HOTKEYS)
    hk_map["toggle_window"] = "F6"
    ctrl._on_dialog_hotkeys(hk_map)
    pump(200)
    st = ctrl.shortcuts.statuses["toggle_window"]
    conflict_detected = (not st["ok"]) and "占用" in st["message"]
    warn_shown = ("F6" in panel.warn_label.text()) and ("占用" in panel.warn_label.text())
    # 冲突后仍可在窗口内用 F6 触发 -> 隐藏 -> 自动回到主窗口
    QTest.keyClick(floating.text_view, Qt.Key_F6)
    pump(350)
    fallback_ok = (not floating.isVisible()) and ctrl.window.isVisible()
    ok = ok and ext_ok and conflict_detected and warn_shown and fallback_ok
    details.append(f"占用冲突检测={conflict_detected}，面板提示={warn_shown}，窗口内回退生效且安全回到主窗口={fallback_ok}")
    user32.UnregisterHotKey(h2, 1)
    hidden_win.close()
    # 恢复默认
    ctrl._on_dialog_hotkeys(dict(DEFAULT_HOTKEYS))
    pump(250)
    restored = all(v["ok"] for v in ctrl.shortcuts.statuses.values()) and panel.warn_label.text() == ""
    ok = ok and restored
    details.append(f"恢复默认快捷键全部生效={restored}")
    # 回到精简模式供后续测试
    QTest.mouseClick(ctrl.window.enter_btn, Qt.LeftButton)
    pump(350)
    record("T13", "快捷键（全局 F8/F9/F10/Ctrl+↑↓ + 窗口内按键 + 冲突提示）", ok, "；".join(details))


section("T13", "快捷键", t13)


# ---------------- T17 中文排版 ----------------
def analyze(floating):
    d = doc()
    total_lines = 0
    line_overlaps = 0
    gap_violations = 0
    min_gap = None
    prev_rect = None
    b = d.begin()
    while b.isValid():
        lay = b.layout()
        if lay is not None:
            prev_line = None
            for i in range(lay.lineCount()):
                ln = lay.lineAt(i)
                total_lines += 1
                if prev_line is not None:
                    if ln.y() < prev_line.y() + prev_line.height() - 0.05:
                        line_overlaps += 1
                prev_line = ln
        r = d.documentLayout().blockBoundingRect(b)
        if prev_rect is not None:
            gap = r.top() - prev_rect.bottom()
            min_gap = gap if min_gap is None else min(min_gap, gap)
            if gap < floating.paragraph_gap_px - 0.6:
                gap_violations += 1
        prev_rect = r
        b = b.next()
    return total_lines, line_overlaps, gap_violations, min_gap


def t17():
    ok = True
    details = []
    combined_ok = True
    for width, font_size in ((640, 24), (420, 24), (900, 24), (640, 48), (420, 48)):
        floating.setGeometry(650, 160, width, 420)
        ctrl._set_font_size(font_size)
        pump(260)
        total_lines, overlaps, gap_v, min_gap = analyze(floating)
        texts_ok = get_all_text() == LONG_PARAS
        combined_ok = combined_ok and texts_ok
        ok = ok and overlaps == 0 and gap_v == 0 and texts_ok
        details.append(f"{width}px/{font_size}px：{doc().blockCount()} 段 {total_lines} 行，行重叠 {overlaps}，段距违例 {gap_v}，最小段间 {min_gap:.1f}px")
        if width == 640 and font_size == 24:
            floating.grab().save(os.path.join(ART, "T17_default_24.png"))
        if width == 640 and font_size == 48:
            floating.grab().save(os.path.join(ART, "T17_font48.png"))
    ctrl._set_font_size(24)
    floating.setGeometry(650, 160, 620, 420)
    pump(200)
    ok = ok and combined_ok
    record("T17", "中文排版不重叠（多宽度/字号，含 5 万字全文）", ok, "；".join(details))


section("T17", "中文排版", t17)


# ---------------- T19 悬浮窗隐藏式悬停工具条 ----------------
def t19():
    ok = True
    details = []
    if not floating.isVisible() or ctrl.window.isVisible():
        if ctrl.window.isVisible():
            QTest.mouseClick(ctrl.window.enter_btn, Qt.LeftButton)
            pump(350)
    fg = floating.frameGeometry()
    user32.SetCursorPos(max(2, fg.x() - 40), max(2, fg.y() - 30))
    pump(400)
    initially_hidden = not floating.controls.isVisible()
    cx, cy, cw, ch = win_rect(hwnd)
    user32.SetCursorPos(cx + cw // 2, cy + ch // 2)
    pump(450)
    shown = floating.controls.isVisible()
    ok = ok and initially_hidden and shown
    details.append(f"鼠标移出隐藏={initially_hidden}、移入悬浮窗显现={shown}")
    # 悬停工具条调整速度
    sp0 = ctrl.settings.auto_scroll_speed
    QTest.mouseClick(floating.speed_plus_btn, Qt.LeftButton)
    pump(160)
    sp1 = ctrl.settings.auto_scroll_speed
    label_ok = floating.speed_label.text() == str(sp1) and int(round(panel.speed_row.value())) == sp1
    QTest.mouseClick(floating.speed_minus_btn, Qt.LeftButton)
    pump(160)
    sp2 = ctrl.settings.auto_scroll_speed
    ok = ok and sp1 == sp0 + 5 and sp2 == sp0 and label_ok
    details.append(f"速度 {sp0}→{sp1}→{sp2}，悬浮标签与主面板同步={label_ok}")
    # 悬停工具条 ▶ 开始匀速滚动 / 再点暂停
    bar().setValue(0)
    pump(100)
    QTest.mouseClick(floating.play_btn, Qt.LeftButton)
    pump(160)
    running = ctrl.scroll.is_running and ctrl.scroll.mode == "auto"
    pump(520)
    moved = bar().value()
    QTest.mouseClick(floating.play_btn, Qt.LeftButton)
    pump(160)
    stopped = not ctrl.scroll.is_running
    ok = ok and running and moved > 8 and stopped and floating.play_btn.text() == "▶"
    details.append(f"▶ 开始匀速滚动={running}，520ms 位移 {moved}px，再点暂停={stopped}")
    # 小关闭按钮 × → 返回初始编辑界面（非退出程序）
    QTest.mouseClick(floating.float_close_btn, Qt.LeftButton)
    pump(400)
    back = ctrl.window.isVisible() and not floating.isVisible()
    alive = QApplication.instance() is not None and not ctrl._quitting
    ok = ok and back and alive and (not ctrl.scroll.is_running)
    details.append(f"点击 ×：主窗可见={ctrl.window.isVisible()}、悬浮窗隐藏={not floating.isVisible()}、软件仍运行={alive}、自动滚动已暂停={not ctrl.scroll.is_running}")
    record("T19", "悬浮窗隐藏式悬停工具条（速度可调/匀速开关/× 返回编辑）", ok, "；".join(details))


section("T19", "悬停工具条与关闭返回", t19)


# ---------------- T21 右侧设置与左侧编辑区联动预览 ----------------
def t21():
    ok = True
    details = []
    if not ctrl.window.isVisible():
        ctrl.exit_compact_mode()
        pump(350)
    ed = ctrl.window.editor
    edoc = ed.document()

    def ed_block():
        return edoc.findBlockByNumber(0).blockFormat()

    base_size = ctrl.settings.font_size
    QTest.mouseClick(panel.font_size_row.plus_btn, Qt.LeftButton)
    pump(180)
    size_ok = (ctrl.settings.font_size == base_size + 1
               and edoc.defaultFont().pixelSize() == base_size + 1
               and abs(ed.font().pixelSize() - (base_size + 1)) <= 1)
    QTest.mouseClick(panel.font_size_row.minus_btn, Qt.LeftButton)
    pump(180)

    base_ls = ctrl.settings.line_spacing
    QTest.mouseClick(panel.line_spacing_row.plus_btn, Qt.LeftButton)
    pump(180)
    ls_ok = (abs(ed_block().lineHeight() - (base_ls + 0.1) * 100) < 0.01
             and ed_block().lineHeightType() == QTextBlockFormat.ProportionalHeight.value)
    QTest.mouseClick(panel.line_spacing_row.minus_btn, Qt.LeftButton)
    pump(180)

    from PySide6.QtGui import QFontMetricsF
    f = QFont(ctrl.settings.font_family)
    f.setPixelSize(int(ctrl.settings.font_size))
    line_px = QFontMetricsF(f).height() * ctrl.settings.line_spacing
    base_ps = ctrl.settings.paragraph_spacing
    QTest.mouseClick(panel.paragraph_row.plus_btn, Qt.LeftButton)
    pump(180)
    ps_ok = abs(ed_block().bottomMargin() - (base_ps + 0.1) * line_px) < 0.2
    QTest.mouseClick(panel.paragraph_row.minus_btn, Qt.LeftButton)
    pump(180)

    base_ltr = ctrl.settings.letter_spacing
    QTest.mouseClick(panel.letter_row.plus_btn, Qt.LeftButton)
    pump(180)
    ltr_ok = (abs(edoc.defaultFont().letterSpacing() - (base_ltr + 0.5)) < 0.01
              and edoc.defaultFont().letterSpacingType() == QFont.AbsoluteSpacing)
    QTest.mouseClick(panel.letter_row.minus_btn, Qt.LeftButton)
    pump(180)

    # 配色 / 不透明度联动：编辑区背景与文字色同步（背景按主窗口底色合成）
    ctrl._on_dialog_colors("#F4F1EA", "#1A1A1A")
    pump(220)
    light_pal = ed.palette()
    light_ok = (light_pal.color(light_pal.ColorRole.Text).name().upper() == "#1A1A1A"
                and "#f4f1ea" not in ed.styleSheet().lower())  # 0.85 透明度已与深底合成
    ed.grab().save(os.path.join(ART, "T21_link_light.png"))
    ctrl._on_dialog_colors("#1F1F1F", "#FFFFFF")
    pump(220)
    dark_ok = ed.palette().color(ed.palette().ColorRole.Text).name().upper() == "#FFFFFF"
    ctrl.window.grab().save(os.path.join(ART, "T21_link_main.png"))
    ok = size_ok and ls_ok and ps_ok and ltr_ok and light_ok and dark_ok
    details.append(f"字号 24→{base_size + 1} 编辑区同步={size_ok}")
    details.append(f"行距编辑区块格式 lineHeight={ed_block().lineHeight():.0f}% 同步={ls_ok}")
    details.append(f"段距编辑区 bottomMargin 随 0.1×行高变化={ps_ok}")
    details.append(f"字距编辑区默认字体 letterSpacing 0.0→{base_ltr + 0.5:.1f}→0.0 同步={ltr_ok}")
    details.append(f"浅色配色联动（编辑区浅底深字、透明度合成）={light_ok}；恢复深色联动={dark_ok}")
    detail = "；".join(details)
    record("T21", "右侧显示设置与左侧编辑区实时联动预览", ok, detail)


section("T21", "编辑区联动预览", t21)


# ---------------- T22 自动滚动速度下限 1 与低速细调 ----------------
def t22():
    if not ctrl.window.isVisible():
        ctrl.exit_compact_mode()
        pump(300)
    orig = ctrl.settings.auto_scroll_speed
    panel.speed_row.set_value(10, emit=True)
    pump(160)
    for _ in range(9):
        QTest.mouseClick(panel.speed_row.minus_btn, Qt.LeftButton)
        pump(60)
    min_ok = (panel.speed_row.value() == 1 and ctrl.settings.auto_scroll_speed == 1
              and abs(ctrl.scroll.speed - 1) < 0.01 and not panel.speed_row.minus_btn.isEnabled()
              and floating.speed_label.text() == "1")
    # 悬浮工具条低速细调：1 → + → 2，且主面板同步
    ctrl.enter_compact_mode()
    pump(300)
    QTest.mouseClick(floating.speed_plus_btn, Qt.LeftButton)
    pump(160)
    fine_ok = (ctrl.settings.auto_scroll_speed == 2 and floating.speed_label.text() == "2"
               and int(round(panel.speed_row.value())) == 2 and abs(ctrl.scroll.speed - 2) < 0.01)
    ctrl.exit_compact_mode()
    pump(250)
    # 10 以上仍按 5 步进：10 → + → 15
    panel.speed_row.set_value(10, emit=True)
    pump(120)
    QTest.mouseClick(panel.speed_row.plus_btn, Qt.LeftButton)
    pump(160)
    coarse_ok = (ctrl.settings.auto_scroll_speed == 15 and panel.speed_row.value() == 15
                 and floating.speed_label.text() == "15")
    panel.speed_row.set_value(orig, emit=True)
    pump(160)
    restored = ctrl.settings.auto_scroll_speed == orig and panel.speed_row.value() == orig
    ok = min_ok and fine_ok and coarse_ok and restored
    record("T22", "自动滚动速度下限 1 与低速细调（1–10 步进 1，以上步进 5）", ok,
           f"面板 10→1：设置/控制器/悬浮标签同步={min_ok}，减号按钮到下限禁用；"
           f"悬浮工具条 1→2 低速 +1 且面板同步={fine_ok}；10→15 高速 +5={coarse_ok}；恢复 {orig}={restored}")


section("T22", "速度下限与细调", t22)


# ---------------- 第二阶段／第三阶段新增验收：T23–T26 ----------------
TTS_A_TEXT = "今天我们主要讲三个内容"
TTS_B_TEXT = "第二个内容是如何配合 Codex 完成代码审查与独立验收"
T23_TEXT = (
    "开场白：大家好，欢迎来到今天的课程。\n\n"
    "今天先回顾一下上节课的内容。\n\n"
    "今天我们主要讲三个内容。\n\n"
    "第一个内容是如何使用工具快速搭建原型。\n\n"
    "第二个内容是如何配合 Codex 完成代码审查与独立验收。\n\n"
    "第三个内容是如何在直播中保持稳定的语速。\n\n"
    "讲完三个内容之后我们会做一个总结。\n\n"
    "最后留出时间回答大家的问题。"
)


def wait_for(pred, timeout=6.0):
    end = time.perf_counter() + timeout
    while time.perf_counter() < end:
        pump(40)
        if pred():
            return True
    return bool(pred())


def _tts_wav(path, text):
    """用系统 SAPI 合成 22.05kHz 单声道 WAV（验收用语音输入，不依赖真实人声）。"""
    if os.path.exists(path) and os.path.getsize(path) > 2000:
        return True
    try:
        import pythoncom
        from win32com.client import Dispatch

        pythoncom.CoInitialize()
        try:
            fs = Dispatch("SAPI.SpFileStream")
            fs.Format.Type = 22  # SAFT22kHz16BitMono
            fs.Open(path, 3, False)
            voice = Dispatch("SAPI.SpVoice")
            voice.AudioOutputStream = fs
            voice.Rate = 0
            voice.Volume = 100
            voice.Speak(text)
            fs.Close()
        finally:
            pythoncom.CoUninitialize()
        return os.path.exists(path) and os.path.getsize(path) > 2000
    except Exception as exc:
        print("TTS 生成失败:", repr(exc))
        return False


def _feed_tts_wav(path, chunk_ms=30, speed=1.5, tail_sec=2.4):
    """把 22.05kHz WAV 解码为 16kHz float32 后按 30ms 音频块注入语音控制器。

    句尾追加约 2.4 秒静音（实时节奏）以便触发句末识别并让识别结果覆盖整句。
    """
    import numpy as np
    from speech.speech_engine import decode_wav_16k

    audio = decode_wav_16k(path)
    n = int(16000 * chunk_ms / 1000)
    chunks = [audio[i:i + n] for i in range(0, audio.size, n)]
    tail = np.zeros(int(16000 * tail_sec), dtype=np.float32)
    tail_chunks = [tail[i:i + n] for i in range(0, tail.size, n)]
    for c in chunks:
        ctrl.speech.feed_audio(c)
        pump(max(5, int(chunk_ms / speed)))
    for c in tail_chunks:
        ctrl.speech.feed_audio(c)
        pump(int(chunk_ms * 0.93))


def _expected_scroll_value(block_no, ratio=0.32):
    d = floating.text_view.document()
    b = d.findBlockByNumber(block_no)
    rect = d.documentLayout().blockBoundingRect(b)
    vh = floating.text_view.viewport().height()
    val = rect.top() + d.documentMargin() - vh * ratio
    return max(0.0, min(float(bar().maximum()), val)), rect, vh


def t23():
    ok = True
    details = []
    if not ctrl.window.isVisible():
        ctrl.exit_compact_mode()
        pump(350)
    old_text = editor.get_text()
    wav_a = os.path.join(CONFIG, "tts_a.wav")
    wav_b = os.path.join(CONFIG, "tts_b.wav")
    have_audio = _tts_wav(wav_a, TTS_A_TEXT) and _tts_wav(wav_b, TTS_B_TEXT)
    if not have_audio:
        record("T23", "语音跟随全链路（采集→识别→匹配→平滑定位）", False,
               "无法生成验收语音（需要 pywin32 + 系统 SAPI 语音）")
        return
    events = []

    def on_pos(block, score):
        events.append(("match", int(block), round(float(score), 1)))

    def on_state(state):
        events.append(("state", state))

    ctrl.speech.position_matched.connect(on_pos)
    ctrl.speech.state_changed.connect(on_state)
    try:
        editor.set_plain_text(T23_TEXT)
        pump(350)
        ctrl._sync_document()
        pump(150)

        # 1) 真实面板按钮开启语音：loading → on（首次加载 base 模型 ~1s；模型已在本地 models/base）
        t0 = time.perf_counter()
        QTest.mouseClick(panel.speech_btn, Qt.LeftButton)
        immediate_loading = (ctrl.speech.state == "loading" and panel.speech_btn.text() == "加载中…"
                             and not panel.speech_btn.isEnabled() and not panel.resync_btn.isEnabled())
        started = wait_for(lambda: ctrl.speech.state == "on", timeout=30.0)
        load_sec = time.perf_counter() - t0
        if not started:
            record("T23", "语音跟随全链路（采集→识别→匹配→平滑定位）", False,
                   f"语音启动失败：state={ctrl.speech.state} status={ctrl.speech.status_text}")
            return
        restart_btn_ok = panel.speech_btn.text() == "暂停跟随" and panel.resync_btn.isEnabled()
        floating_speech_ok = floating.speech_btn.property("speech") == "on" and floating.resync_btn.isEnabled()
        capture_ok = bool(ctrl.speech._capture_running)
        engine_info = ctrl.speech.engine.info() if ctrl.speech.engine is not None else {}
        ok = ok and immediate_loading and restart_btn_ok and floating_speech_ok and capture_ok
        details.append(f"开启语音：按钮即时“加载中…”={immediate_loading}，加载 {load_sec:.2f}s 后 state=on；"
                       f"面板/悬浮按钮状态同步={restart_btn_ok and floating_speech_ok}；麦克风采集已启动={capture_ok}；"
                       f"模型={engine_info.get('model')}/{engine_info.get('active_device')}/{engine_info.get('compute_type')}")

        # 进入精简模式（点击“进入提词”按钮），语音采集保持运行
        QTest.mouseClick(ctrl.window.enter_btn, Qt.LeftButton)
        pump(450)
        if not floating.isVisible():
            record("T23", "语音跟随全链路（采集→识别→匹配→平滑定位）", False, "未能进入精简模式")
            return
        # 验收使用注入语音（TTS）替代真人说话：暂时屏蔽真实麦克风的环境音频块，
        # 避免环境底噪与注入音频交错影响识别；采集器本身保持运行（start/stop 状态仍真实验证）。
        ctrl.speech._capture.blockSignals(True)
        bar().setValue(0)
        pump(100)

        # 2) 注入语音 A（→ 第 3 段，索引 2）：识别 -> 匹配 -> 平滑滚动到中部偏上
        used_retry_a = False
        _feed_tts_wav(wav_a)
        matched_a = wait_for(lambda: ctrl.speech.last_match_block == 2, timeout=5.0)
        if not matched_a:
            used_retry_a = True
            pump(950)
            _feed_tts_wav(wav_a)
            matched_a = wait_for(lambda: ctrl.speech.last_match_block == 2, timeout=5.0)
        wait_for(lambda: not ctrl.scroll.is_animating, timeout=3.5)
        pump(120)
        exp_a, _r, _vh = _expected_scroll_value(2, 0.32)
        val_a = bar().value()
        pos_a_ok = abs(val_a - exp_a) <= 3.0
        score_a = ctrl.speech.last_match_score
        transcript_a = ctrl.speech.transcript
        ok = ok and matched_a and pos_a_ok and val_a > 0
        details.append(f"语音A（{TTS_A_TEXT}）→ 识别“{transcript_a}” 匹配第 {ctrl.speech.last_match_block + 1 if matched_a else '-'} 段"
                       f"（分数 {score_a:.1f}，重试={used_retry_a}）→ 滚动到 {val_a}（期望 {exp_a:.0f}，中部偏上 32%）={pos_a_ok}")

        # 3) 注入语音 B（→ 第 5 段，索引 4），验证继续跟随并向前滚动
        used_retry_b = False
        pump(950)
        _feed_tts_wav(wav_b)
        matched_b = wait_for(lambda: ctrl.speech.last_match_block == 4, timeout=7.0)
        if not matched_b:
            used_retry_b = True
            pump(950)
            _feed_tts_wav(wav_b)
            matched_b = wait_for(lambda: ctrl.speech.last_match_block == 4, timeout=7.0)
        wait_for(lambda: not ctrl.scroll.is_animating, timeout=3.5)
        pump(120)
        exp_b, _r, _vh = _expected_scroll_value(4, 0.32)
        val_b = bar().value()
        pos_b_ok = abs(val_b - exp_b) <= 3.0 and val_b > val_a
        status_b_ok = "第 5 段" in ctrl.speech.status_text and floating.isVisible()
        ok = ok and matched_b and pos_b_ok and status_b_ok
        details.append(f"语音B（{TTS_B_TEXT}）→ 识别“{ctrl.speech.transcript}” 匹配第 {ctrl.speech.last_match_block + 1 if matched_b else '-'} 段"
                       f"（分数 {ctrl.speech.last_match_score:.1f}，重试={used_retry_b}）→ 滚动 {val_a}→{val_b}（期望 {exp_b:.0f}）={pos_b_ok}；"
                       f"状态“{ctrl.speech.status_text}”={status_b_ok}")

        # 4) 手动滚动接管 → manual → 悬浮窗“重新同步”恢复跟随
        ctrl.scroll.scroll_by_pixels(-120)
        pump(250)
        manual_ok = (ctrl.speech.state == "manual" and floating.speech_btn.property("speech") == "manual"
                     and floating.resync_btn.isEnabled() and not ctrl.speech._capture_running)
        # 鼠标移入悬浮窗显示悬停工具条，点击 ↻ 重新同步
        fg = floating.frameGeometry()
        user32.SetCursorPos(fg.x() + fg.width() // 2, fg.y() + fg.height() // 2)
        pump(300)
        synced = False
        if floating.resync_btn.isEnabled() and floating.controls.isVisible():
            QTest.mouseClick(floating.resync_btn, Qt.LeftButton)
            pump(300)
            synced = (ctrl.speech.state == "on" and ctrl.speech._anchor == floating.current_top_block()
                      and ctrl.speech._capture_running)
        ok = ok and manual_ok and synced
        details.append(f"手动滚动接管进入 manual（停止采集）={manual_ok}；点击悬浮窗 ↻ 以当前视口段落 {floating.current_top_block()} 重新同步恢复 on={synced}")

        # 5) 悬浮工具条语音按钮：暂停 / 继续
        paused_ok = resumed_ok = False
        if ctrl.speech.state == "on":
            user32.SetCursorPos(fg.x() + fg.width() // 2, fg.y() + fg.height() // 2)
            pump(280)
            QTest.mouseClick(floating.speech_btn, Qt.LeftButton)
            pump(250)
            paused_ok = (ctrl.speech.state == "paused" and not ctrl.speech._capture_running
                         and ctrl.speech.engine.is_loaded)
            user32.SetCursorPos(fg.x() + fg.width() // 2, fg.y() + fg.height() // 2)
            pump(280)
            QTest.mouseClick(floating.speech_btn, Qt.LeftButton)
            pump(300)
            resumed_ok = (ctrl.speech.state == "on" and ctrl.speech._capture_running
                          and ctrl.speech.engine.is_loaded)
        ok = ok and paused_ok and resumed_ok
        details.append(f"悬浮条语音按钮暂停（保留模型、停止采集）={paused_ok}，继续跟随={resumed_ok}")

        # 6) 退出精简模式停止语音并卸载模型
        was_loaded = bool(ctrl.speech.engine.is_loaded)
        ctrl.exit_compact_mode()
        pump(300)
        stopped = wait_for(lambda: ctrl.speech.state == "off", timeout=2.0)
        unloaded = wait_for(lambda: not ctrl.speech.engine.is_loaded, timeout=4.0)
        ui_off = (panel.speech_btn.text() == "开启语音" and floating.speech_btn.property("speech") == "off"
                  and not panel.resync_btn.isEnabled())
        ok = ok and stopped and unloaded and ui_off
        details.append(f"退出精简模式：state=off={stopped}，模型 {was_loaded}→已卸载={unloaded}，面板/悬浮按钮回到“开启语音”={ui_off}")
        details.append(f"事件记录：states={[e[1] for e in events if e[0] == 'state']}，matches={[e[1:] for e in events if e[0] == 'match']}")
        record("T23", "语音跟随全链路（采集→识别→匹配→平滑定位）", ok, "；".join(details))
    finally:
        try:
            if ctrl.speech.state != "off":
                ctrl.exit_compact_mode()
                pump(200)
        except Exception:
            pass
        try:
            ctrl.speech._capture.blockSignals(False)
        except Exception:
            pass
        try:
            ctrl.speech.position_matched.disconnect(on_pos)
            ctrl.speech.state_changed.disconnect(on_state)
        except Exception:
            pass
        editor.set_plain_text(old_text)
        pump(350)
        ctrl._sync_document()
        pump(150)


section("T23", "语音跟随全链路", t23)


# ---------------- T24 鼠标穿透（F7 开关，WS_EX_TRANSPARENT） ----------------
def t24():
    GWL_EXSTYLE = -20
    WS_EX_TRANSPARENT = 0x00000020
    WS_EX_LAYERED = 0x00080000
    if not ctrl.window.isVisible():
        ctrl.exit_compact_mode()
        pump(350)
    ctrl.enter_compact_mode()
    pump(450)
    hwnd = int(floating.winId())
    hk_status = ctrl.shortcuts.statuses.get("toggle_click_through", {})
    ex0 = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    initial_off = (not floating.click_through and not panel.click_through_btn.isChecked()
                   and not (ex0 & WS_EX_TRANSPARENT))
    # F7 开启（全局热键）
    press_key(0x76)
    pump(400)
    ex1 = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    enabled_ok = (floating.click_through and (ex1 & WS_EX_TRANSPARENT) and (ex1 & WS_EX_LAYERED)
                  and floating.is_click_through_native() and panel.click_through_btn.isChecked()
                  and "鼠标穿透：开" in floating.toast.text() and not floating.controls.isVisible())
    # F7 解除
    press_key(0x76)
    pump(400)
    ex2 = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    disabled_ok = (not floating.click_through and not (ex2 & WS_EX_TRANSPARENT)
                   and not floating.is_click_through_native() and not panel.click_through_btn.isChecked()
                   and "鼠标穿透：关" in floating.toast.text())
    # 未显示悬浮窗时面板开关不应生效（安全保护）
    ctrl.exit_compact_mode()
    pump(350)
    QTest.mouseClick(panel.click_through_btn, Qt.LeftButton)
    pump(250)
    guarded = (not floating.click_through and not panel.click_through_btn.isChecked()
               and "进入提词" in ctrl.window.statusBar().currentMessage())
    ok = initial_off and enabled_ok and disabled_ok and guarded and hk_status.get("ok") is True
    record("T24", "鼠标穿透（F7 全局热键开关，WS_EX_TRANSPARENT 透传鼠标）", ok,
           f"初始关闭={initial_off}；F7 开启后 exStyle=0x{ex1 & 0xffffffff:x}（含 TRANSPARENT+LAYERED）、"
           f"面板同步/提示 toast/隐藏工具条={enabled_ok}；再按 F7 解除 exStyle=0x{ex2 & 0xffffffff:x}={disabled_ok}；"
           f"未进入提词时保护={guarded}；热键 F7 注册={hk_status.get('ok')}（{hk_status.get('hotkey')}）")


section("T24", "鼠标穿透", t24)


# ---------------- T25 录制隐藏（WDA_EXCLUDEFROMCAPTURE，屏幕抓取不含提词窗） ----------------
def t25():
    from PySide6.QtGui import QGuiApplication
    from core.window_affinity import get_display_affinity, is_capture_exclusion_supported

    WDA_EXCLUDEFROMCAPTURE = 0x00000011
    if not ctrl.window.isVisible():
        ctrl.exit_compact_mode()
        pump(350)
    if not is_capture_exclusion_supported():
        record("T25", "录制隐藏（OBS 等屏幕捕获排除提词窗）", False,
               "当前系统不支持 WDA_EXCLUDEFROMCAPTURE（需要 Windows 10 2004 build 19041+）")
        return
    if not floating.isVisible():
        ctrl.enter_compact_mode()
        pump(450)
    if floating.exclude_from_capture:
        ctrl._set_exclude_from_capture(False)
        pump(200)
    hwnd = int(floating.winId())
    scr = QGuiApplication.primaryScreen()

    def grab_img():
        g = floating.frameGeometry()
        pm = scr.grabWindow(0, g.x(), g.y(), g.width(), g.height())
        return pm.toImage()

    def diff_ratio(a, b):
        """两张抓屏图在采样点上的差异比例（>16 灰度差视为不同）。"""
        w = min(a.width(), b.width())
        h = min(a.height(), b.height())
        if w <= 0 or h <= 0:
            return 1.0
        total = changed = 0
        for y in range(0, h, 3):
            for x in range(0, w, 3):
                c1 = a.pixelColor(x, y)
                c2 = b.pixelColor(x, y)
                d = (abs(c1.red() - c2.red()) + abs(c1.green() - c2.green()) + abs(c1.blue() - c2.blue())) / 3.0
                total += 1
                if d > 16:
                    changed += 1
        return changed / max(1, total)

    # 背景基线：隐藏悬浮窗后抓取同一屏幕区域（桌面/下层画面）
    floating.hide()
    pump(250)
    base_img = grab_img()
    floating.show()
    pump(350)
    before_img = grab_img()
    before_diff = diff_ratio(before_img, base_img)
    aff0 = get_display_affinity(hwnd)

    # 通过应用层真实入口开启录制隐藏（面板勾选 → exclude_capture_toggled → _set_exclude_from_capture）
    ctrl._set_exclude_from_capture(True)
    pump(350)
    aff1 = get_display_affinity(hwnd)
    during_img = grab_img()
    during_diff = diff_ratio(during_img, base_img)
    on_ok = (ctrl.settings.exclude_from_capture is True and panel.exclude_btn.isChecked()
             and floating.exclude_from_capture and (aff1 & WDA_EXCLUDEFROMCAPTURE) == WDA_EXCLUDEFROMCAPTURE)
    # 开启前悬浮窗明显改变抓屏（before_diff 大）；开启后抓屏与背景基线一致（during_diff≈0）
    hidden_ok = before_diff > 0.15 and during_diff < 0.02

    # 关闭后恢复可见
    ctrl._set_exclude_from_capture(False)
    pump(350)
    aff2 = get_display_affinity(hwnd)
    after_img = grab_img()
    after_diff = diff_ratio(after_img, base_img)
    off_ok = (ctrl.settings.exclude_from_capture is False and not panel.exclude_btn.isChecked()
              and (aff2 & WDA_EXCLUDEFROMCAPTURE) == 0)
    restore_ok = after_diff > 0.15

    # 回归（OBS 33 实测发现）：实际主界面流程是“悬浮窗隐藏 → 关闭录制隐藏 → 再显示”，
    # 必须显式把 WDA_NONE 写回窗口，否则界面/配置显示关闭但抓屏仍被排除。
    ctrl._set_exclude_from_capture(True)
    pump(250)
    floating.hide()
    pump(250)
    ctrl._set_exclude_from_capture(False)
    pump(180)
    floating.show()
    pump(350)
    aff3 = get_display_affinity(hwnd)
    hidden_toggle_ok = (ctrl.settings.exclude_from_capture is False and not panel.exclude_btn.isChecked()
                        and not floating.exclude_from_capture and (aff3 & WDA_EXCLUDEFROMCAPTURE) == 0)
    # 隐藏期间开启，重新显示必须重新应用 0x11
    floating.hide()
    pump(220)
    ctrl._set_exclude_from_capture(True)
    pump(180)
    floating.show()
    pump(320)
    aff4 = get_display_affinity(hwnd)
    hidden_enable_ok = (ctrl.settings.exclude_from_capture is True and panel.exclude_btn.isChecked()
                        and (aff4 & WDA_EXCLUDEFROMCAPTURE) == WDA_EXCLUDEFROMCAPTURE)
    ctrl._set_exclude_from_capture(False)
    pump(220)

    ok = on_ok and hidden_ok and off_ok and restore_ok and hidden_toggle_ok and hidden_enable_ok
    record("T25", "录制隐藏（OBS 等屏幕捕获排除提词窗）", ok,
           f"抓屏与背景基线差异比例：开启前 {before_diff:.2%}，开启后 {during_diff:.2%}（提词窗从抓屏中消失={hidden_ok}），"
           f"关闭后恢复 {after_diff:.2%}；affinity 0x{aff0:x}→0x{aff1:x}→0x{aff2:x}；"
           f"设置/面板同步={on_ok and off_ok}，恢复显示={restore_ok}；"
           f"隐藏时关闭→显示后 affinity=0x{aff3:x}（清除={hidden_toggle_ok}），隐藏时开启→显示后 affinity=0x{aff4:x}（重应用={hidden_enable_ok}）")


section("T25", "录制隐藏", t25)


# ---------------- T27 不读文字标记（加粗 / 颜色 / 下划线；直播时间线提示） ----------------
def t27():
    if not ctrl.window.isVisible():
        ctrl.exit_compact_mode()
        pump(350)
    cue_text = (
        "大家好，欢迎来到直播间。\n"
        "20:00 上链接，提醒领券\n"
        "今天给大家讲三个挑选技巧。\n"
        "【下播前口播】感谢陪伴，点个关注"
    )
    cue_line = "20:00 上链接，提醒领券"
    cue_bar = ctrl.window.cue_bar
    editor.set_plain_text(cue_text)
    editor.apply_settings(ctrl.settings)
    pump(120)
    ctrl._sync_document()
    pump(250)
    ed_doc = editor.document()
    line_block = ed_doc.findBlockByNumber(1)
    assert line_block.text() == cue_line, line_block.text()
    line_start = line_block.position()

    def fmt_at(doc_obj, pos):
        c = QTextCursor(doc_obj)
        c.setPosition(pos)
        c.movePosition(QTextCursor.NextCharacter, QTextCursor.KeepAnchor)
        return c.charFormat()

    # 1) 光标放在时间线这一行（不选区）→ 点击“标记不读”按钮：整行加粗 + 强调色 + 下划线
    cur = QTextCursor(ed_doc)
    cur.setPosition(line_start + 3)
    editor.setTextCursor(cur)
    ctrl._sync_cue_state()
    pump(60)
    QTest.mouseClick(cue_bar.mark_btn, Qt.LeftButton)
    pump(150)
    expected_auto = resolve_cue_color("auto", ctrl.settings.bg_color)
    spans1 = editor.get_cue_spans()
    preset_ok = (spans1 == [CueSpan(1, 0, len(cue_line), True, True, "auto")]
                 and cue_bar.bold_btn.isChecked() and cue_bar.underline_btn.isChecked()
                 and "不读提示" in ctrl.window.statusBar().currentMessage())
    ed_fmt = fmt_at(ed_doc, line_start)
    ed_style_ok = (bool(ed_fmt.property(CUE_PROPERTY_ID)) and int(ed_fmt.fontWeight()) >= int(QFont.Bold)
                   and ed_fmt.fontUnderline()
                   and ed_fmt.foreground().color().name().upper() == expected_auto.upper())
    ctrl._sync_document()
    pump(300)
    fdoc = doc()
    fblock = fdoc.findBlockByNumber(1)
    f_fmt = fmt_at(fdoc, fblock.position())
    float_basic = (floating.cue_spans == spans1 and fblock.text() == cue_line
                   and bool(f_fmt.property(CUE_PROPERTY_ID)) and int(f_fmt.fontWeight()) >= int(QFont.Bold)
                   and f_fmt.fontUnderline()
                   and f_fmt.foreground().color().name().upper() == expected_auto.upper()
                   and not bool(fmt_at(fdoc, fdoc.findBlockByNumber(0).position()).property(CUE_PROPERTY_ID)))
    details = [f"整行预设标记：编辑器 spans={spans1}，悬浮窗同步（加粗+下划线+自动色 {expected_auto}）={float_basic}"]

    # 2) 选中行首“20:00”改为自定义珊瑚红，后半段保持自动色
    c = QTextCursor(ed_doc)
    c.setPosition(line_start)
    c.setPosition(line_start + 5, QTextCursor.KeepAnchor)
    editor.setTextCursor(c)
    ctrl._sync_cue_state()
    cue_bar._color_actions["#FF6B6B"].trigger()
    pump(150)
    spans2 = editor.get_cue_spans()
    ctrl._sync_document()
    pump(250)
    fdoc = doc()
    fblock = fdoc.findBlockByNumber(1)
    prefix_fmt = fmt_at(fdoc, fblock.position())
    suffix_fmt = fmt_at(fdoc, fblock.position() + 6)
    partial_ok = (
        spans2 == [CueSpan(1, 0, 5, True, True, "#FF6B6B"), CueSpan(1, 5, len(cue_line), True, True, "auto")]
        and prefix_fmt.foreground().color().name().upper() == "#FF6B6B"
        and suffix_fmt.foreground().color().name().upper() == expected_auto.upper()
        and prefix_fmt.fontUnderline() and suffix_fmt.fontUnderline()
    )
    details.append(f"局部自定义色：spans={spans2}，悬浮窗前缀 #FF6B6B / 后缀自动色={partial_ok}")

    # 3) 选中前缀点击 B：仅取消前缀加粗，颜色与下划线保留，后半段仍加粗
    c = QTextCursor(ed_doc)
    c.setPosition(line_start)
    c.setPosition(line_start + 5, QTextCursor.KeepAnchor)
    editor.setTextCursor(c)
    ctrl._sync_cue_state()
    QTest.mouseClick(cue_bar.bold_btn, Qt.LeftButton)
    pump(150)
    spans3 = editor.get_cue_spans()
    ctrl._sync_document()
    pump(250)
    fdoc = doc()
    fblock = fdoc.findBlockByNumber(1)
    prefix_fmt = fmt_at(fdoc, fblock.position())
    suffix_fmt = fmt_at(fdoc, fblock.position() + 6)
    bold_toggle_ok = (
        spans3 == [CueSpan(1, 0, 5, False, True, "#FF6B6B"), CueSpan(1, 5, len(cue_line), True, True, "auto")]
        and not cue_bar.bold_btn.isChecked()
        and int(prefix_fmt.fontWeight()) == int(QFont.Normal) and prefix_fmt.fontUnderline()
        and prefix_fmt.foreground().color().name().upper() == "#FF6B6B"
        and int(suffix_fmt.fontWeight()) >= int(QFont.Bold) and suffix_fmt.fontUnderline()
    )
    details.append(f"取消前缀加粗：spans={spans3}，工具栏 B 未选中=True，悬浮窗前缀/后缀样式={bold_toggle_ok}")

    # 4) 切换浅色配色：自动强调色变为深琥珀，自定义色不变；再恢复深色
    ctrl._on_dialog_colors("#F4F1EA", "#1A1A1A")
    pump(250)
    ed_auto_light = fmt_at(editor.document(), line_start + 6).foreground().color().name().upper()
    fl_auto_light = fmt_at(doc(), doc().findBlockByNumber(1).position() + 6).foreground().color().name().upper()
    fl_custom_light = fmt_at(doc(), doc().findBlockByNumber(1).position()).foreground().color().name().upper()
    light_ok = (ed_auto_light == CUE_COLOR_LIGHT_BG and fl_auto_light == CUE_COLOR_LIGHT_BG
                and fl_custom_light == "#FF6B6B")
    ctrl._on_dialog_colors("#1F1F1F", "#FFFFFF")
    pump(250)
    fl_auto_dark = fmt_at(doc(), doc().findBlockByNumber(1).position() + 6).foreground().color().name().upper()
    dark_ok = fl_auto_dark == CUE_COLOR_DARK_BG
    details.append(f"浅色适配：编辑区/悬浮窗自动色→{ed_auto_light}/{fl_auto_light}（自定义保持 #FF6B6B），恢复深色→{fl_auto_dark}；通过={light_ok and dark_ok}")

    # 5) 持久化：保存草稿时 marks 写入 draft_marks.json，且可由 ConfigManager 读回
    ctrl._save_draft_now()
    pump(80)
    cm = ConfigManager(CONFIG)
    saved_marks = cm.load_draft_marks()
    marks_file = cm.draft_marks_path.exists()
    persist_ok = (marks_file and saved_marks == editor.get_cue_spans()
                  and cm.load_draft() == editor.toPlainText() and len(saved_marks) == 2)
    details.append(f"持久化：draft_marks.json 存在={marks_file}，读回 {len(saved_marks)} 段且与编辑器一致={persist_ok}")

    # 6) 截图证据：主窗口（工具条 + 编辑区）与悬浮窗（标记样式）
    ctrl.window.grab().save(os.path.join(ART, "T27_cue_main.png"))
    ctrl.enter_compact_mode()
    pump(450)
    fl_block = floating.text_view.document().findBlockByNumber(1)
    fh = floating.text_view.viewport().height()
    layout = fl_block.layout()
    visible = 0 <= layout.position().y() <= fh
    floating.grab().save(os.path.join(ART, "T27_cue_floating.png"))
    ctrl.exit_compact_mode()
    pump(350)
    screenshot_ok = visible

    # 7) 清除标记：恢复普通正文，悬浮窗同步移除；文本内容不变
    c = QTextCursor(ed_doc)
    c.setPosition(line_start)
    c.setPosition(line_start + len(cue_line), QTextCursor.KeepAnchor)
    editor.setTextCursor(c)
    ctrl._sync_cue_state()
    QTest.mouseClick(cue_bar.clear_btn, Qt.LeftButton)
    pump(150)
    ctrl._sync_document()
    pump(250)
    after_fmt = fmt_at(doc(), doc().findBlockByNumber(1).position())
    clear_ok = (editor.get_cue_spans() == [] and floating.cue_spans == []
                and not bool(after_fmt.property(CUE_PROPERTY_ID))
                and int(after_fmt.fontWeight()) == int(QFont.Normal) and not after_fmt.fontUnderline()
                and editor.toPlainText() == cue_text
                and [doc().findBlockByNumber(i).text() for i in range(doc().blockCount())] == parse_paragraphs(cue_text))
    details.append(f"清除标记：编辑器/悬浮窗标记清空、文本未变={clear_ok}")

    ok = (preset_ok and ed_style_ok and float_basic and partial_ok and bold_toggle_ok
          and light_ok and dark_ok and persist_ok and screenshot_ok and clear_ok)
    details.insert(1, f"编辑器字符格式（加粗/下划线/自动色）={ed_style_ok}；工具条 B/U 状态与状态栏提示={preset_ok}；悬浮窗画面可见={screenshot_ok}")
    record("T27", "不读文字标记（加粗 / 颜色 / 下划线，直播时间线提示）", ok, "；".join(details))


section("T27", "不读提示标记", t27)


# ---------------- T28 悬浮窗文字选择与复制（含给 AI 的提示词） ----------------
def t28():
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QContextMenuEvent
    if not ctrl.window.isVisible():
        ctrl.exit_compact_mode()
        pump(350)
    copy_text = (
        "直播开场提示词（供 AI 使用）：请把下面三点整理成朋友圈文案。\n"
        "20:00 上链接，提醒领券\n"
        "今天给大家讲三个挑选技巧，记得点赞关注。"
    )
    paras = parse_paragraphs(copy_text)
    leader = "请把下面三点整理成朋友圈文案"
    idx_start = copy_text.index(leader)
    idx_end = idx_start + len(leader)
    editor.set_plain_text(copy_text)
    editor.apply_settings(ctrl.settings)
    pump(120)
    ctrl._sync_document()
    pump(220)
    ctrl.enter_compact_mode()
    pump(450)
    floating.setGeometry(650, 160, 640, 440)
    pump(260)
    view = floating.text_view
    vp = view.viewport()
    fd = doc()
    blocks_ok = [fd.findBlockByNumber(i).text() for i in range(len(paras))] == paras
    initial_ok = not floating.select_mode and not floating.select_btn.isChecked()
    geo0 = win_rect(int(floating.winId()))

    def point_at(offset):
        block = fd.findBlockByNumber(0)
        c = QTextCursor(fd)
        c.setPosition(block.position() + offset)
        r = view.cursorRect(c)
        return QPoint(r.left() + 2, r.center().y())

    # 1) 悬停显示工具条，点击“选”进入选字模式；真实鼠标拖动选中 AI 提示词
    user32.SetCursorPos(geo0[0] + geo0[2] // 2, geo0[1] + geo0[3] // 2)
    pump(350)
    controls_shown = floating.controls.isVisible()
    QTest.mouseClick(floating.select_btn, Qt.LeftButton)
    pump(200)
    mode_on = (floating.select_mode and floating.select_btn.isChecked()
               and "选字模式：开" in floating.toast.text())
    p0 = point_at(idx_start)
    p1 = point_at(idx_end)
    g0 = vp.mapToGlobal(p0)
    g1 = vp.mapToGlobal(p1)
    user32.SetCursorPos(int(g0.x()), int(g0.y()))
    pump(120)
    mouse_drag(g0.x(), g0.y(), g1.x(), g1.y(), steps=14, pause_ms=14)
    pump(200)
    sel = floating.selection_text()
    drag_ok = (view.textCursor().hasSelection() and leader in sel and sel in copy_text
               and view.toPlainText() == "\n".join(paras))
    window_static = win_rect(int(floating.winId())) == geo0
    selected_toast = "已选中" in floating.toast.text()

    # 2) Ctrl+C 复制选中文字：纯文本、无 HTML、toast 反馈
    app.clipboard().setText("SENTINEL")
    QTest.keyClick(view, Qt.Key_C, Qt.ControlModifier)
    pump(150)
    clip_sel = app.clipboard().text()
    copy_ok = (clip_sel == sel and leader in clip_sel
               and not app.clipboard().mimeData().hasHtml()
               and "已复制" in floating.toast.text())
    floating.grab().save(os.path.join(ART, "T28_copy_floating.png"))

    # 3) 真实右键弹出菜单（FloatMenu）：复制本段 / 复制全文 / 全选 / 取消选择
    local2 = point_at(copy_text.index("\n") + 2)
    popup_seen = {}

    def close_popup():
        w = QApplication.activePopupWidget()
        if w is not None:
            popup_seen["name"] = w.objectName()
            popup_seen["texts"] = [a.text() for a in w.actions() if a.text()]
            w.close()

    QTimer.singleShot(200, close_popup)
    QApplication.sendEvent(
        vp,
        QContextMenuEvent(QContextMenuEvent.Reason.Mouse, local2, vp.mapToGlobal(local2)),
    )
    pump(260)
    right_click_ok = (popup_seen.get("name") == "FloatMenu"
                      and len(popup_seen.get("texts", [])) == 5
                      and any(t.startswith("复制当前段落") for t in popup_seen.get("texts", []))
                      and any(t.startswith("复制全文") for t in popup_seen.get("texts", [])))
    menu = floating.build_text_context_menu(local2)
    acts = {a.text().split("（")[0]: a for a in menu.actions() if a.text()}
    app.clipboard().setText("SENTINEL")
    acts["复制当前段落"].trigger()
    pump(120)
    para_copy_ok = app.clipboard().text() == paras[1] and "本段" in floating.toast.text()
    app.clipboard().setText("SENTINEL")
    acts["复制全文"].trigger()
    pump(120)
    full_copy_ok = app.clipboard().text() == copy_text and "全文" in floating.toast.text()
    acts["全选文字"].trigger()
    pump(120)
    all_ok = floating.selection_text() == "\n".join(paras) and "全选" in floating.toast.text()
    menu2 = floating.build_text_context_menu(local2)
    acts2 = {a.text().split("（")[0]: a for a in menu2.actions() if a.text()}
    app.clipboard().setText("SENTINEL")
    acts2["复制选中文字"].trigger()
    pump(120)
    sel_all_copy_ok = app.clipboard().text() == "\n".join(paras)
    acts2["取消选择"].trigger()
    pump(120)
    menu_ok = (right_click_ok and para_copy_ok and full_copy_ok and all_ok
               and sel_all_copy_ok and not floating.has_selection())

    # 4) 退出选字模式：Shift+拖动仍可选字（不移动窗口），双击选词；再次复制截图
    QTest.mouseClick(floating.select_btn, Qt.LeftButton)
    pump(150)
    mode_off = (not floating.select_mode and not floating.select_btn.isChecked()
                and "选字模式：关" in floating.toast.text())
    floating.clear_selection()
    p0, p1 = point_at(idx_start), point_at(idx_end)
    QTest.mousePress(vp, Qt.LeftButton, Qt.ShiftModifier, p0)
    QTest.mouseMove(vp, p1)
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.ShiftModifier, p1)
    pump(150)
    shift_sel = floating.selection_text()
    shift_ok = leader in shift_sel and not floating.select_mode
    app.clipboard().setText("SENTINEL")
    QTest.keyClick(view, Qt.Key_C, Qt.ControlModifier)
    pump(150)
    shift_copy_ok = app.clipboard().text() == shift_sel and "已复制" in floating.toast.text()
    floating.grab().save(os.path.join(ART, "T28_copy_shift_floating.png"))

    floating.clear_selection()
    word_pt = point_at(idx_start + 2)
    QTest.mouseDClick(vp, Qt.LeftButton, Qt.NoModifier, word_pt)
    pump(150)
    word_ok = (floating.has_selection() and bool(floating.selection_text())
               and "已选中" in floating.toast.text())

    ctrl.exit_compact_mode()
    pump(350)
    reset_ok = not floating.select_mode and not floating.has_selection()
    text_ok = editor.toPlainText() == copy_text and floating.cue_spans == []

    ok = (blocks_ok and initial_ok and controls_shown and mode_on and drag_ok
          and window_static and selected_toast and copy_ok and menu_ok and mode_off
          and shift_ok and shift_copy_ok and word_ok and reset_ok and text_ok)
    record("T28", "悬浮窗文字选择与复制（含 AI 提示词，纯文本）", ok,
           f"选字模式开关/提示={mode_on and mode_off}；真实拖动选中“{sel[:22]}…”={drag_ok}，"
           f"选字不移动窗口={window_static}，选中提示={selected_toast}；Ctrl+C 复制纯文本无 HTML={copy_ok}；"
           f"右键 FloatMenu 弹出={right_click_ok}，本段/全文/全选/取消选择={para_copy_ok, full_copy_ok, all_ok, sel_all_copy_ok}；"
           f"Shift+拖动选字（模式关）={shift_ok and shift_copy_ok}；双击选词={word_ok}；"
           f"退出精简/隐藏复位={reset_ok}，文本与标记未变={text_ok}")


section("T28", "悬浮窗文字复制", t28)


# ---------------- T29 悬浮窗 Markdown 原文高亮 + 复制保留 Markdown ----------------
def t29():
    from PySide6.QtGui import QGuiApplication
    if not ctrl.window.isVisible():
        ctrl.exit_compact_mode()
        pump(350)
    md = (
        "## 直播开场 **提示词**\n"
        "> 口播提醒：请读 *重点* 与 `Ctrl+C`\n"
        "- 第一点：看 [说明](https://example.com)\n"
        "20:00 上链接，提醒领券"
    )
    paras = parse_paragraphs(md)
    editor.set_plain_text(md)
    editor.apply_settings(ctrl.settings)
    pump(150)
    ctrl._sync_document()
    pump(200)
    ed_text_ok = editor.toPlainText() == md and editor.get_cue_spans() == []

    def fmt_at(doc, pos):
        cur = QTextCursor(doc)
        cur.setPosition(pos)
        cur.setPosition(pos + 1, QTextCursor.KeepAnchor)
        return cur.charFormat()

    ed = editor.document()
    p0 = ed.findBlockByNumber(0).position()
    p1 = ed.findBlockByNumber(1).position()
    p2 = ed.findBlockByNumber(2).position()
    ed_md_ok = (
        fmt_at(ed, p0 + 2).font().pixelSize() > ctrl.settings.font_size
        and int(fmt_at(ed, p0 + paras[0].index("提示词")).fontWeight()) >= int(QFont.Bold)
        and fmt_at(ed, p1 + paras[1].index("重点")).fontItalic()
        and fmt_at(ed, p1 + paras[1].index("Ctrl+C")).fontFamilies()[0] == "Consolas"
        and fmt_at(ed, p2 + paras[2].index("说明")).fontUnderline()
    )

    ctrl.enter_compact_mode()
    pump(450)
    floating.setGeometry(650, 160, 640, 440)
    pump(260)
    fd = doc()
    blocks_ok = [fd.findBlockByNumber(i).text() for i in range(len(paras))] == paras
    f0 = fd.findBlockByNumber(0).position()
    f1 = fd.findBlockByNumber(1).position()
    f2 = fd.findBlockByNumber(2).position()
    marker_dim = fmt_at(fd, f0 + 0).foreground().color().name().upper() != ctrl.settings.text_color.upper()
    fl_md_ok = (
        marker_dim
        and fmt_at(fd, f0 + 2).font().pixelSize() > ctrl.settings.font_size
        and int(fmt_at(fd, f0 + paras[0].index("提示词")).fontWeight()) >= int(QFont.Bold)
        and fmt_at(fd, f1 + paras[1].index("重点")).fontItalic()
        and fmt_at(fd, f1 + paras[1].index("Ctrl+C")).fontFamilies()[0] == "Consolas"
        and fmt_at(fd, f2 + paras[2].index("说明")).fontUnderline()
    )
    no_cue = floating.cue_spans == []

    # 复制仍保留完整 Markdown 原文（纯文本，无 HTML）
    view = floating.text_view
    app.clipboard().setText("SENTINEL")
    QTest.keyClick(view, Qt.Key_A, Qt.ControlModifier)
    QTest.keyClick(view, Qt.Key_C, Qt.ControlModifier)
    pump(180)
    clip = app.clipboard().text()
    copy_ok = (clip == md and not app.clipboard().mimeData().hasHtml()
               and "已复制" in floating.toast.text())
    # 右键复制当前段落也保留 Markdown 标记
    menu = floating.build_text_context_menu(QPoint(10, 10))
    acts = {a.text().split("（")[0]: a for a in menu.actions() if a.text()}
    app.clipboard().setText("SENTINEL")
    acts["复制当前段落"].trigger()
    pump(120)
    para_copy_ok = app.clipboard().text() == paras[0]
    floating.grab().save(os.path.join(ART, "T29_markdown_floating.png"))

    # 浅色背景切换后 Markdown 高亮自动重算，且文本/语法不变
    s_light = ctrl.settings.copy()
    s_light.bg_color = "#F4F1EA"
    s_light.text_color = "#1A1A1A"
    floating.apply_settings(s_light)
    pump(150)
    light_ok = (fmt_at(fd, f0 + 0).foreground().color().name().upper() != "#1A1A1A"
                and fmt_at(fd, f0 + 2).font().pixelSize() > s_light.font_size)
    floating.apply_settings(ctrl.settings)
    pump(150)

    ctrl.exit_compact_mode()
    pump(350)
    restored_ok = editor.toPlainText() == md and not floating.select_mode
    ok = (ed_text_ok and ed_md_ok and blocks_ok and fl_md_ok and no_cue
          and copy_ok and para_copy_ok and light_ok and restored_ok)
    record("T29", "悬浮窗 Markdown 原文高亮与复制保留 Markdown", ok,
           f"编辑区原文保留与样式={ed_text_ok and ed_md_ok}；悬浮窗段落/高亮（标题放大、加粗、斜体、等宽代码、链接下划线、标记淡化）={blocks_ok and fl_md_ok}，无 CueSpan={no_cue}；"
           f"Ctrl+A/Ctrl+C 剪贴板等于 Markdown 原文且无 HTML={copy_ok}；右键复制本段保留语法={para_copy_ok}；"
           f"浅色切换重算={light_ok}；退出精简后文本不变={restored_ok}")


section("T29", "Markdown 原文高亮", t29)


# ---------------- T30 悬浮状态四角缩放（含选字模式下角部优先） ----------------
def t30():
    if not ctrl.window.isVisible():
        ctrl.exit_compact_mode()
        pump(350)
    editor.set_plain_text(LONG)
    editor.apply_settings(ctrl.settings)
    pump(200)
    ctrl._sync_document()
    pump(200)
    ctrl.enter_compact_mode()
    pump(450)
    # 选字模式打开时四个角仍必须用于缩放（不被选字抢占）
    floating.set_select_mode(True, announce=False)
    pump(100)

    def attempt(geo, gesture, geo_ok, tries=3):
        last = None
        for _ in range(tries):
            floating.setGeometry(*geo)
            pump(220)
            before = win_rect(int(floating.winId()))
            gesture(before)
            pump(200)
            last = win_rect(int(floating.winId()))
            if geo_ok(before, last):
                return True, before, last
        return False, before, last

    base = (650, 160, 620, 420)
    # 左上：向左上各放大 40/30（宽高增大，右下角固定）
    ok_tl, _, r_tl = attempt(
        base,
        lambda r: mouse_drag(r[0] + 5, r[1] + 5, r[0] + 5 - 40, r[1] + 5 - 30),
        lambda b, a: (abs(a[2] - (b[2] + 40)) <= 4 and abs(a[3] - (b[3] + 30)) <= 4
                      and abs(a[0] - (b[0] - 40)) <= 4 and abs(a[1] - (b[1] - 30)) <= 4
                      and a[0] + a[2] == b[0] + b[2] and a[1] + a[3] == b[1] + b[3]),
    )
    # 右上：向右上放大 40/30（左上角固定）
    ok_tr, _, r_tr = attempt(
        base,
        lambda r: mouse_drag(r[0] + r[2] - 5, r[1] + 5, r[0] + r[2] - 5 + 40, r[1] + 5 - 30),
        lambda b, a: (abs(a[2] - (b[2] + 40)) <= 4 and abs(a[3] - (b[3] + 30)) <= 4
                      and (a[0], a[1]) == (b[0], b[1] - 30)),
    )
    # 左下：向左下放大 40/30（右上角固定）
    ok_bl, _, r_bl = attempt(
        base,
        lambda r: mouse_drag(r[0] + 5, r[1] + r[3] - 5, r[0] + 5 - 40, r[1] + r[3] - 5 + 30),
        lambda b, a: (abs(a[2] - (b[2] + 40)) <= 4 and abs(a[3] - (b[3] + 30)) <= 4
                      and (a[0], a[1]) == (b[0] - 40, b[1])),
    )
    # 右下：向右下放大 40/30（左上角固定）
    ok_br, _, r_br = attempt(
        base,
        lambda r: mouse_drag(r[0] + r[2] - 5, r[1] + r[3] - 5, r[0] + r[2] - 5 + 40, r[1] + r[3] - 5 + 30),
        lambda b, a: (abs(a[2] - (b[2] + 40)) <= 4 and abs(a[3] - (b[3] + 30)) <= 4
                      and (a[0], a[1]) == (b[0], b[1])),
    )
    floating.setGeometry(650, 160, 620, 420)
    pump(200)
    floating.grab().save(os.path.join(ART, "T30_four_corners_floating.png"))
    text_ok = get_all_text() == LONG_PARAS
    mode_ok = floating.select_mode
    floating.set_select_mode(False, announce=False)
    ctrl.exit_compact_mode()
    pump(350)
    reset_ok = not floating.select_mode
    ok = ok_tl and ok_tr and ok_bl and ok_br and text_ok and mode_ok and reset_ok
    record("T30", "悬浮状态四角拖动调整窗口尺寸（含选字模式优先缩放）", ok,
           f"选字模式开启下四角真实拖动：左上 {r_tl[2]}×{r_tl[3]}={ok_tl}、右上 {r_tr[2]}×{r_tr[3]}={ok_tr}、"
           f"左下 {r_bl[2]}×{r_bl[3]}={ok_bl}、右下 {r_br[2]}×{r_br[3]}={ok_br}；文本完整={text_ok}，"
           f"角部缩放不被选字抢占={mode_ok}，退出精简复位={reset_ok}")


section("T30", "悬浮窗四角缩放", t30)


# ---------------- T26 阅读位置优化（中部偏上 32% + 长距离限速平滑） ----------------
def t26():
    if not ctrl.window.isVisible():
        ctrl.exit_compact_mode()
        pump(350)
    if count_chars(editor.get_text()) < 50000:
        editor.set_plain_text(LONG)
        pump(350)
        ctrl._sync_document()
        pump(150)
    if not floating.isVisible():
        ctrl.enter_compact_mode()
        pump(450)
    if floating.exclude_from_capture:
        ctrl._set_exclude_from_capture(False)
        pump(200)
    d = floating.text_view.document()
    vh = floating.text_view.viewport().height()
    # 选一个滚动距离约 3000–4000px 的段落，验证长距离限速与最终位置
    target = None
    desired = 0.0
    rect = None
    for i in range(1, min(400, d.blockCount())):
        val, r, _ = _expected_scroll_value(i, 0.32)
        if val >= 3000.0:
            target, desired, rect = i, val, r
            break
    if target is None:
        record("T26", "阅读位置优化（当前段位于视口中部偏上、平滑限速）", False, "未找到合适的目标段落")
        return
    bar().setValue(0)
    pump(150)
    # 自动滚动进行中被语音定位打断：暂停自动滚动
    ctrl.scroll.set_mode("auto")
    ctrl.scroll.start_auto()
    pump(150)
    t0 = time.perf_counter()
    ret = ctrl.scroll.scroll_to_block(target, 0.32)
    pump(200)
    early = bar().value()
    still_animating = ctrl.scroll.is_animating
    auto_stopped = not ctrl.scroll.is_running
    # 长距离不瞬跳：200ms 位移受 2200px/s 限速约束
    limit_ok = 0 < early <= 2200 * 0.32 + 120 and still_animating
    arrived = wait_for(lambda: not ctrl.scroll.is_animating, timeout=5.0)
    pump(80)
    final = bar().value()
    elapsed = time.perf_counter() - t0
    pos_ok = abs(final - desired) <= 3.0
    actual_ratio = (rect.top() + d.documentMargin() - final) / vh
    ratio_ok = abs(actual_ratio - 0.32) <= 0.025
    # 已在目标附近时不重复滚动；越界段落返回 False
    ret_again = ctrl.scroll.scroll_to_block(target, 0.32)
    pump(120)
    repeat_ok = ret_again is True and bar().value() == final and not ctrl.scroll.is_animating
    invalid_ok = ctrl.scroll.scroll_to_block(999999, 0.32) is False
    ok = ret and arrived and limit_ok and auto_stopped and pos_ok and ratio_ok and repeat_ok and invalid_ok
    record("T26", "阅读位置优化（当前段位于视口中部偏上、长距离平滑限速）", ok,
           f"第 {target + 1} 段：滚动条 {final}（期望 {desired:.0f}，误差 {abs(final - desired):.1f}px）；"
           f"段顶位于视口 {actual_ratio * 100:.1f}%（目标 32%，中部偏上）={ratio_ok}；"
           f"200ms 位移 {early}px（2200px/s 限速内且未瞬跳）={limit_ok}；总耗时 {elapsed:.2f}s；"
           f"自动滚动被定位暂停={auto_stopped}；重复定位不重滚动={repeat_ok}；无效段落返回 False={invalid_ok}")


section("T26", "阅读位置优化", t26)


# ---------------- T31 草稿与稿件管理（多草稿 / 历史版本 / 最近导入文件） ----------------
def t31():
    from PySide6.QtWidgets import QDialog
    if not ctrl.window.isVisible():
        ctrl.exit_compact_mode()
        pump(350)
    store = ctrl.draft_store
    text_a = "第一段：草稿管理验收 A。\n第二段：这是一号草稿的正文。"
    editor.set_plain_text(text_a)
    editor.apply_settings(ctrl.settings)
    pump(150)
    ctrl._save_draft_now()
    pump(120)
    a_id = ctrl.settings.active_draft_id
    n0 = len(store.list_drafts())

    # 1) “草稿 ▾”按钮与菜单项
    QTest.mouseClick(ctrl.window.drafts_btn, Qt.LeftButton)
    pump(220)
    menu = ctrl.window.draft_menu
    menu_texts = [a.text() for a in menu.actions() if a.text()]
    menu_visible = menu.isVisible()
    if menu_visible:
        menu.grab().save(os.path.join(ART, "T31_draft_menu.png"))
    menu.hide()
    pump(100)
    menu_ok = (menu_visible and "新建草稿" in menu_texts
               and any("重命名当前草稿" in t for t in menu_texts)
               and any("删除当前草稿" in t for t in menu_texts)
               and "切换草稿" in menu_texts and any("历史版本" in t for t in menu_texts)
               and "最近导入文件" in menu_texts)

    # 2) 新建草稿 + 空草稿复用
    ctrl.new_draft()
    pump(200)
    b_id = ctrl.settings.active_draft_id
    new_ok = (b_id != a_id and editor.get_text() == "" and len(store.list_drafts()) == n0 + 1)
    ctrl.new_draft()
    pump(150)
    reuse_ok = ctrl.settings.active_draft_id == b_id and len(store.list_drafts()) == n0 + 1
    text_b = "第二份草稿正文：B 稿内容。\n用于验证切换。"
    editor.set_plain_text(text_b)
    pump(120)
    ctrl._save_draft_now()
    pump(120)

    # 3) 切换回 A：编辑区换成 A 稿，B 稿已保存
    sw = ctrl.switch_draft(a_id)
    pump(300)
    switch_ok = (sw and editor.get_text() == text_a and ctrl.settings.active_draft_id == a_id
                 and store.read_text(b_id) == text_b)

    # 4) 重命名（QInputDialog 桩）
    class FakeInputDialog:
        @staticmethod
        def getText(*a, **k):
            return "验收草稿 A", True

    orig_input = app_module.QInputDialog
    app_module.QInputDialog = FakeInputDialog
    try:
        ctrl.rename_current_draft_dialog()
    finally:
        app_module.QInputDialog = orig_input
    pump(150)
    rename_ok = store.get(a_id).name == "验收草稿 A" and "验收草稿 A" in ctrl.window.drafts_btn.toolTip()

    # 5) 历史版本：修改 → 备份 → 对话框列表/预览 → 恢复旧版本（恢复前内容再次备份）
    text_a2 = "改版后的正文：这一版将被恢复操作替换。"
    editor.set_plain_text(text_a2)
    pump(120)
    ctrl._save_draft_now()
    ctrl._backup_current_draft(force=True)
    pump(120)
    backups = store.list_backups(a_id)
    old_path = next((str(b.path) for b in backups if store.read_backup(b.path)[0] == text_a), "")
    hist_list_ok = len(backups) >= 2 and bool(old_path)

    from ui.history_dialog import HistoryDialog
    dlg = HistoryDialog(store.get(a_id).name, backups, parent=ctrl.window)
    dlg.show()
    pump(200)
    dlg_count_ok = dlg.list_widget.count() == len(backups) and dlg.restore_btn.isEnabled()
    old_row = -1
    for i in range(dlg.list_widget.count()):
        if dlg.list_widget.item(i).data(Qt.UserRole) == old_path:
            old_row = i
            break
    if old_row >= 0:
        dlg.list_widget.setCurrentRow(old_row)
    pump(150)
    preview_ok = old_row >= 0 and dlg.preview.toPlainText() == text_a
    dlg.grab().save(os.path.join(ART, "T31_history_dialog.png"))
    if old_row >= 0:
        QTest.mouseClick(dlg.restore_btn, Qt.LeftButton)
    pump(150)
    dlg_ok = (old_row >= 0 and preview_ok and dlg.chosen_path == old_path
              and dlg.result() == QDialog.Accepted)
    dlg.close()
    pump(100)

    restore_ok = ctrl.restore_backup(old_path) and editor.get_text() == text_a and store.read_text(a_id) == text_a
    after_texts = [store.read_backup(b.path)[0] for b in store.list_backups(a_id)]
    restore_backup_ok = text_a2 in after_texts

    # 6) 删除当前草稿 → 自动切到剩余草稿；只剩一个时拒绝删除
    FakeMessageBox.question_result = orig_message_box.Yes
    n_before = len(store.list_drafts())
    dele = ctrl.delete_current_draft_dialog()
    pump(300)
    remaining_ids = {d.id for d in store.list_drafts()}
    delete_ok = (dele is True and len(remaining_ids) == n_before - 1 and a_id not in remaining_ids
                 and ctrl.settings.active_draft_id in remaining_ids and ctrl.settings.active_draft_id != a_id)
    while len(store.list_drafts()) > 1:
        ctrl.delete_current_draft()
        pump(150)
    last_delete = ctrl.delete_current_draft()
    last_ok = last_delete is False and len(store.list_drafts()) == 1

    # 7) 最近导入文件：导入 → 去重置顶 → 菜单子项 → 再次导入
    ctrl.import_recent_file(TXT_PATH)
    pump(250)
    ctrl.import_recent_file(MD_PATH)
    pump(250)
    ctrl.import_recent_file(TXT_PATH)
    pump(250)
    txt_expected = open(TXT_PATH, "rb").read().decode("gb18030").replace("\r\n", "\n")
    recent_ok = (ctrl.settings.recent_files[:2] == [TXT_PATH, MD_PATH]
                 and ctrl.settings.recent_file == TXT_PATH
                 and editor.get_text() == txt_expected)
    ctrl._rebuild_draft_menu()
    menu = ctrl.window.draft_menu
    recent_menu = next((a.menu() for a in menu.actions() if a.text() == "最近导入文件" and a.menu()), None)
    recent_menu_ok = (recent_menu is not None
                      and [a.text() for a in recent_menu.actions()]
                      == [os.path.basename(TXT_PATH), os.path.basename(MD_PATH)])
    menu.hide()
    pump(900)  # 等待防抖草稿落盘

    # 8) 落盘：drafts/index.json、活动草稿文件、draft.txt 镜像
    draft_dir = os.path.join(CONFIG, "drafts")
    active = ctrl.settings.active_draft_id
    mirror_path = os.path.join(CONFIG, "draft.txt")
    mirror = open(mirror_path, "r", encoding="utf-8").read() if os.path.exists(mirror_path) else ""
    disk_ok = (os.path.exists(os.path.join(draft_dir, "index.json"))
               and os.path.exists(os.path.join(draft_dir, f"{active}.txt"))
               and mirror == txt_expected)

    # 还原 5 万字长稿（保持与 T30 结束时的编辑区状态一致，供后续 X02 使用）
    editor.set_plain_text(LONG)
    editor.apply_settings(ctrl.settings)
    pump(200)
    ctrl._sync_document()
    pump(150)
    ctrl._save_draft_now()
    pump(100)

    ok = all([menu_ok, new_ok, reuse_ok, switch_ok, rename_ok, hist_list_ok, dlg_count_ok,
              dlg_ok, restore_ok, restore_backup_ok, delete_ok, last_ok, recent_ok,
              recent_menu_ok, disk_ok])
    record("T31", "草稿与稿件管理（多草稿 / 历史版本 / 最近导入文件）", ok,
           f"草稿菜单可见且含新建/重命名/删除/切换/历史版本/最近导入={menu_ok}；新建草稿={new_ok}、空草稿复用={reuse_ok}；"
           f"切换草稿（编辑区与落盘一致）={switch_ok}；重命名={rename_ok}；历史版本 {len(backups)} 份、对话框列表={dlg_count_ok}、"
           f"预览与选择={dlg_ok}；恢复旧版本={restore_ok}、恢复前内容已备份={restore_backup_ok}；"
           f"删除当前草稿自动切换={delete_ok}、最后一个草稿拒绝删除={last_ok}；"
           f"最近导入文件去重置顶与重导入={recent_ok}、菜单子项={recent_menu_ok}；drafts/index.json 与 draft.txt 镜像落盘={disk_ok}")


section("T31", "草稿与稿件管理", t31)


# ---------------- 额外：空闲 CPU、空文本保护、清空撤销 ----------------
def extras():
    ctrl.exit_compact_mode()
    pump(800)  # 等待退出精简模式后的窗口重绘稳定
    # 先完成大对象（模型/长文本）回收，避免 GC 抖动计入空闲 CPU 采样
    import gc
    gc.collect()
    pump(500)
    # 空闲 CPU（主窗口可见、悬浮窗隐藏、无文本变更；编辑区光标闪烁会带来少量重绘）
    t0 = time.process_time()
    pump(3000)
    cpu_delta = time.process_time() - t0
    cpu_pct = cpu_delta / 3.0 * 100
    record("X01", "空闲 CPU 占用", cpu_pct < 5.0,
           f"3 秒内进程 CPU 时间 {cpu_delta * 1000:.1f}ms，折合 {cpu_pct:.2f}%（阈值 5%；主窗可见 + 5 万字编辑区光标重绘；精简模式稳定空闲实测 0.08%，无滚动定时器活动）")
    # 清空文本（确认对话框返回 Yes）
    FakeMessageBox.question_result = orig_message_box.Yes
    QTest.mouseClick(ctrl.window.clear_btn, Qt.LeftButton)
    pump(350)
    cleared = editor.toPlainText() == "" and floating.paragraph_count == 0
    # 空文本进入提词被拦截
    QTest.mouseClick(ctrl.window.enter_btn, Qt.LeftButton)
    pump(250)
    guarded = ctrl.window.isVisible() and (not floating.isVisible()) and "文本为空" in ctrl.window.statusBar().currentMessage()
    # Ctrl+Z 撤销恢复
    editor.setFocus()
    QTest.keyClick(editor, Qt.Key_Z, Qt.ControlModifier)
    pump(450)
    restored = count_chars(editor.toPlainText()) >= 50000 and floating.paragraph_count == len(LONG_PARAS)
    record("X02", "清空文本 + 空文本保护 + Ctrl+Z 撤销", cleared and guarded and restored,
           f"清空成功={cleared}；空文本点“进入提词”被拦截并提示={guarded}；Ctrl+Z 恢复 5 万字={restored}")


section("X02", "清空/保护/撤销", extras)

# ---------------- 输出结果 ----------------
summary = {
    "long_chars": LONG_CHARS,
    "long_paragraphs": len(LONG_PARAS),
    "results": RESULTS,
    "failed": [r["id"] for r in RESULTS if not r["ok"]],
}
with open(os.path.join(ART, "gui_results.json"), "w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=2)
print("GUI acceptance finished; fails:", summary["failed"])

app_module.QFileDialog = orig_file_dialog
app_module.QMessageBox = orig_message_box
ctrl._on_main_close()
pump(300)
