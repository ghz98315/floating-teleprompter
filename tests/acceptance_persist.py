# -*- coding: utf-8 -*-
"""T14 配置保存验证：两个独立进程 —— 第一个修改并正常退出，第二个重新启动读取并核对。

用法：
  python tests/acceptance_persist.py            # 编排：依次运行 save / load 两个子进程
  python tests/acceptance_persist.py save|load  # 子进程内部使用
"""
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
BASE = os.path.join(ROOT, "tests", ".tmp", "acc_persist")
CFG = os.path.join(BASE, "cfg")
SAMPLE_TXT = os.path.join(BASE, "导入的逐字稿.txt")
PHASE_RESULT = os.path.join(BASE, "phase_{}.json")

EXPECTED = {
    "font_family": "SimSun",
    "font_size": 30,
    "line_spacing": 2.0,
    "paragraph_spacing": 0.8,
    "letter_spacing": 1.0,
    "bg_opacity": 0.6,
    "bg_color": "#F4F1EA",
    "text_color": "#1A1A1A",
    "scroll_mode": "auto",
    "auto_scroll_speed": 55,
    "always_on_top": True,
    "float_geometry": [700, 200, 720, 520],
    "hotkey_toggle_window": "F6",
    "speech_model": "tiny",
    "speech_device": "auto",
    "exclude_from_capture": True,
    "recent_file": SAMPLE_TXT,
    "draft_text": "第一段：欢迎来到今天的课程。\n第二段：今天我们主要讲三个内容。【草稿修改】",
}


def _pump(app, ms):
    end = time.perf_counter() + ms / 1000.0
    while time.perf_counter() < end:
        app.processEvents()
        time.sleep(0.004)


def phase_save():
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    import app.application as app_module
    from app.application import TeleprompterApplication
    from app.theme import app_font, build_palette, build_stylesheet
    from app.settings import DEFAULT_HOTKEYS

    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setPalette(build_palette())
    app.setFont(app_font())
    app.setStyleSheet(build_stylesheet())
    ctrl = TeleprompterApplication(app, config_dir=CFG)
    ctrl.window.resize(1000, 660)
    ctrl.start()
    _pump(app, 300)
    panel = ctrl.window.panel
    editor = ctrl.window.editor

    class FakeFileDialog:
        @staticmethod
        def getOpenFileName(*a, **k):
            return SAMPLE_TXT, ""

    orig_dialog = app_module.QFileDialog
    app_module.QFileDialog = FakeFileDialog

    def do_changes():
        # 全部通过真实控件/信号路径修改
        for _ in range(6):
            QTest.mouseClick(panel.font_size_row.plus_btn, Qt.MouseButton.LeftButton)  # 24 -> 30
        for _ in range(4):
            QTest.mouseClick(panel.line_spacing_row.plus_btn, Qt.MouseButton.LeftButton)  # 1.6 -> 2.0
        for _ in range(2):
            QTest.mouseClick(panel.paragraph_row.plus_btn, Qt.MouseButton.LeftButton)  # 0.6 -> 0.8
        for _ in range(2):
            QTest.mouseClick(panel.letter_row.plus_btn, Qt.MouseButton.LeftButton)  # 0.0 -> 1.0
        for _ in range(3):
            QTest.mouseClick(panel.speed_row.plus_btn, Qt.MouseButton.LeftButton)  # 40 -> 55
        panel.opacity_slider.setValue(60)  # 0.60
        panel.auto_btn.click()  # scroll_mode = auto
        QTest.mouseClick(ctrl.window.import_txt_btn, Qt.MouseButton.LeftButton)  # 导入 TXT（设置 recent_file）
        _pump(app, 250)
        # 修改文本形成草稿
        cur = editor.textCursor()
        cur.movePosition(cur.MoveOperation.End)
        cur.insertText("【草稿修改】")
        editor.setTextCursor(cur)
        _pump(app, 200)
        # 设置字体/配色/快捷键（对话框信号处理函数）
        ctrl._on_dialog_font_family("SimSun")
        ctrl._on_dialog_colors("#F4F1EA", "#1A1A1A")
        hk = dict(DEFAULT_HOTKEYS)
        hk["toggle_window"] = "F6"
        ctrl._on_dialog_hotkeys(hk)
        # 第二阶段：语音模型/设备偏好；第三阶段：录制隐藏偏好
        ctrl._on_dialog_speech("tiny", "auto")
        ctrl._set_exclude_from_capture(True)
        _pump(app, 150)
        # 悬浮窗位置与尺寸
        ctrl.floating.setGeometry(700, 200, 720, 520)
        _pump(app, 200)
        # 等待防抖保存完成，再关闭主窗口（触发正常退出与最终落盘）
        QTimer.singleShot(1100, ctrl.window.close)

    def safe_changes():
        try:
            do_changes()
        except Exception:
            import traceback
            traceback.print_exc()
            ctrl._on_main_close()

    QTimer.singleShot(150, safe_changes)
    # 看门狗：任何异常导致窗口未关闭时也不无限挂起
    QTimer.singleShot(45000, ctrl._on_main_close)
    app.exec()
    app_module.QFileDialog = orig_dialog

    cfg_exists = os.path.exists(os.path.join(CFG, "settings.json"))
    draft_exists = os.path.exists(os.path.join(CFG, "draft.txt"))
    data = {}
    if cfg_exists:
        with open(os.path.join(CFG, "settings.json"), "r", encoding="utf-8") as f:
            data = json.load(f)
    checks = {
        "settings.json 已生成": cfg_exists,
        "draft.txt 已生成": draft_exists,
        "保存的字号=30": data.get("font_size") == 30,
        "保存的窗口位置尺寸=[700,200,720,520]": [data.get("float_x"), data.get("float_y"), data.get("float_width"), data.get("float_height")] == [700, 200, 720, 520],
        "保存的滚动模式=auto": data.get("scroll_mode") == "auto",
        "保存的语音模型=tiny / 设备=auto": data.get("speech_model") == "tiny" and data.get("speech_device") == "auto",
        "保存的录制隐藏=True": data.get("exclude_from_capture") is True,
        "保存的配置版本=4": data.get("config_version") == 4,
        "草稿索引 drafts/index.json 已生成": os.path.exists(os.path.join(CFG, "drafts", "index.json")),
        "最近导入文件列表首项已保存": (data.get("recent_files") or [""])[0] == SAMPLE_TXT,
    }
    with open(PHASE_RESULT.format("save"), "w", encoding="utf-8") as f:
        json.dump({"checks": checks, "settings": data}, f, ensure_ascii=False, indent=2)
    print("save phase checks:", checks)


def phase_load():
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QTextCursor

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
    _pump(app, 350)

    s = ctrl.settings
    panel = ctrl.window.panel
    geo = ctrl.floating.geometry()
    cur = QTextCursor(ctrl.floating.text_view.document())
    cur.movePosition(QTextCursor.Start)
    fmt = cur.charFormat()
    block_fmt = ctrl.floating.text_view.document().begin().blockFormat()
    line_px = ctrl.floating.line_height_px
    draft_expected = EXPECTED["draft_text"]
    hk = ctrl.shortcuts.statuses.get("toggle_window", {})

    checks = {
        "字体类型 SimSun": s.font_family == "SimSun",
        "字号 30": s.font_size == 30 and panel.font_size_row.value() == 30 and fmt.font().pixelSize() == 30,
        "行距 2.0": abs(s.line_spacing - 2.0) < 1e-6 and panel.line_spacing_row.value() == 2.0 and abs(block_fmt.lineHeight() - 200.0) < 0.01,
        "段距 0.8": abs(s.paragraph_spacing - 0.8) < 1e-6 and panel.paragraph_row.value() == 0.8 and abs(block_fmt.bottomMargin() - 0.8 * line_px) < 0.2,
        "字距 1.0": abs(s.letter_spacing - 1.0) < 1e-6 and panel.letter_row.value() == 1.0 and abs(fmt.fontLetterSpacing() - 1.0) < 0.01,
        "背景不透明度 60%": abs(s.bg_opacity - 0.6) < 1e-6 and panel.opacity_slider.value() == 60 and panel.opacity_value_label.text() == "60%" and abs(ctrl.floating.settings.bg_opacity - 0.6) < 1e-6,
        "背景色/字体色浅色预设": s.bg_color == "#F4F1EA" and s.text_color == "#1A1A1A" and ctrl.floating.settings.bg_color == "#F4F1EA"
                                and fmt.foreground().color().name().upper() == "#1A1A1A",
        "窗口位置尺寸 700,200,720,520": [geo.x(), geo.y(), geo.width(), geo.height()] == [700, 200, 720, 520],
        "最近使用文件路径": s.recent_file == SAMPLE_TXT and os.path.exists(s.recent_file),
        "滚动模式 auto": s.scroll_mode == "auto" and ctrl.scroll.mode == "auto" and panel.auto_btn.isChecked(),
        "滚动速度 55": s.auto_scroll_speed == 55 and panel.speed_row.value() == 55 and abs(ctrl.scroll.speed - 55) < 0.01,
        "快捷键改键 F6 生效": hk.get("ok") is True and hk.get("hotkey") == "F6" and s.hotkeys["toggle_window"] == "F6",
        "其余快捷键保持默认生效": all(ctrl.shortcuts.statuses[a]["ok"] for a in ("toggle_auto", "scroll_top", "font_inc", "font_dec")),
        "草稿文本恢复（含修改）": ctrl.window.editor.get_text() == draft_expected,
        "文字像素颜色 #1A1A1A": fmt.foreground().color().name().upper() == "#1A1A1A",
        "语音模型 tiny / 设备 auto": (s.speech_model == "tiny" and s.speech_device == "auto"
                                    and ctrl.speech.engine.model_name == "tiny" and ctrl.speech.engine.device == "auto"),
        "录制隐藏偏好恢复且语音未启用": (s.exclude_from_capture is True and panel.exclude_btn.isChecked()
                                  and ctrl.floating.exclude_from_capture and ctrl.speech.state == "off"
                                  and not ctrl.speech.engine.is_loaded),
        "配置版本=4": s.config_version == 4,
        "最近导入文件列表恢复": s.recent_files and s.recent_files[0] == SAMPLE_TXT and s.recent_file == SAMPLE_TXT,
        "活动草稿 ID 恢复且草稿可读": bool(s.active_draft_id) and ctrl.draft_store.read_text(s.active_draft_id) == draft_expected,
    }
    for k, v in checks.items():
        print(("PASS" if v else "FAIL"), k)

    with open(PHASE_RESULT.format("load"), "w", encoding="utf-8") as f:
        json.dump({"checks": checks}, f, ensure_ascii=False, indent=2)
    ctrl._on_main_close()
    _pump(app, 200)


def orchestrate():
    os.makedirs(ART, exist_ok=True)
    shutil.rmtree(BASE, ignore_errors=True)
    os.makedirs(BASE, exist_ok=True)
    with open(SAMPLE_TXT, "w", encoding="utf-8") as f:
        f.write("第一段：欢迎来到今天的课程。\n第二段：今天我们主要讲三个内容。")

    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    p1 = subprocess.run([sys.executable, os.path.abspath(__file__), "save"], cwd=ROOT, env=env,
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    print(p1.stdout)
    if p1.returncode != 0:
        print(p1.stderr)
    p2 = subprocess.run([sys.executable, os.path.abspath(__file__), "load"], cwd=ROOT, env=env,
                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    print(p2.stdout)
    if p2.returncode != 0:
        print(p2.stderr)

    save_res = json.load(open(PHASE_RESULT.format("save"), "r", encoding="utf-8")) if os.path.exists(PHASE_RESULT.format("save")) else {"checks": {}}
    load_res = json.load(open(PHASE_RESULT.format("load"), "r", encoding="utf-8")) if os.path.exists(PHASE_RESULT.format("load")) else {"checks": {}}
    all_checks = {}
    all_checks.update({"[保存阶段] " + k: v for k, v in save_res["checks"].items()})
    all_checks.update({"[重启后] " + k: v for k, v in load_res["checks"].items()})
    ok = bool(all_checks) and all(all_checks.values()) and p1.returncode == 0 and p2.returncode == 0
    failed = [k for k, v in all_checks.items() if not v]
    result = {
        "id": "T14", "name": "配置保存与重启后恢复", "ok": ok,
        "detail": f"两个独立进程：进程1修改并退出，进程2重新启动恢复。共 {len(all_checks)} 项检查，失败 {len(failed)} 项"
                  + (f"：{failed}" if failed else "") + "。恢复项：字体/字号/行距/段距/字距/不透明度/配色/窗口位置尺寸/最近文件列表/滚动模式/滚动速度/改键/草稿/多草稿索引与活动草稿/语音模型与设备/录制隐藏偏好。",
        "checks": all_checks,
    }
    with open(os.path.join(ART, "T14_persist.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("T14", "PASS" if ok else "FAIL", result["detail"])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    if mode == "save":
        phase_save()
    elif mode == "load":
        phase_load()
    else:
        orchestrate()
