# -*- coding: utf-8 -*-
"""PyInstaller onedir 打包脚本（Windows / PySide6）。

产出：dist/FloatingTeleprompter/FloatingTeleprompter.exe（目录整体分发，可整体复制运行）
用法：.venv\\Scripts\\python.exe scripts\\build_exe.py [--no-clean]
"""
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

APP_EXE_NAME = "FloatingTeleprompter"
DIST_DIR = os.path.join(ROOT, "dist")
BUILD_DIR = os.path.join(ROOT, "build")
SPEC_DIR = os.path.join(BUILD_DIR, "spec")

# 界面使用 QtCore / QtGui / QtWidgets；语音采集使用 QtMultimedia（保留）。
# 其余 Qt 模块显式排除以压缩体积。
EXCLUDES = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick",
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtQuickControls2",
    "PySide6.QtQuick3D", "PySide6.QtMultimediaWidgets",
    "PySide6.QtSpatialAudio", "PySide6.QtSql", "PySide6.QtSvg", "PySide6.QtSvgWidgets",
    "PySide6.QtTest", "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtPrintSupport",
    "PySide6.QtXml", "PySide6.QtDBus", "PySide6.QtDesigner",
    "PySide6.QtHelp", "PySide6.QtUiTools", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DInput", "PySide6.Qt3DLogic",
    "PySide6.Qt3DExtras", "PySide6.Qt3DAnimation", "PySide6.QtBluetooth", "PySide6.QtNfc",
    "PySide6.QtPositioning", "PySide6.QtLocation", "PySide6.QtSensors", "PySide6.QtSerialPort",
    "PySide6.QtWebChannel", "PySide6.QtWebSockets", "PySide6.QtRemoteObjects",
    "PySide6.QtScxml", "PySide6.QtStateMachine", "PySide6.QtTextToSpeech",
    "PySide6.QtHttpServer", "PySide6.QtGraphs", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "PySide6.QtAxContainer", "PySide6.QtConcurrent",
    "tkinter", "unittest", "pydoc_data", "test",
    # 仅在 VAD 过滤（vad_filter=True）时才需要 onnxruntime；本应用未使用，显式排除以减小体积
    "onnxruntime",
]

# 第二阶段语音依赖的打包补充：
# - faster_whisper / ctranslate2 / tokenizers / av / rapidfuzz / zhconv / numpy 由代码导入自动分析；
# - 其中 CTranslate2 的 DLL、ZhConv 的中文字典 JSON、faster-whisper 的资源文件需显式收集。
COLLECT_ARGS = [
    "--collect-binaries", "ctranslate2",
    "--collect-data", "faster_whisper",
    "--collect-data", "zhconv",
    "--collect-data", "huggingface_hub",
    "--hidden-import", "faster_whisper",
    "--hidden-import", "ctranslate2",
    "--hidden-import", "tokenizers",
    "--hidden-import", "av",
    "--hidden-import", "zhconv",
    "--hidden-import", "PySide6.QtNetwork",  # QtMultimedia (QAudioSource) 运行时依赖 QtNetwork
    "--hidden-import", "rapidfuzz.fuzz",
    "--hidden-import", "rapidfuzz.process",
]

# 随 EXE 一起分发的本地语音模型（离线可用；缺失时运行时自动下载到用户数据目录）
BUNDLED_MODEL_NAMES = ("tiny", "base")

# 应用图标：EXE 文件图标（多尺寸 ICO）+ 运行时窗口图标（PNG）
ICON_PATH = os.path.join(ROOT, "assets", "app_icon.ico")
RUNTIME_ICON_PATH = os.path.join(ROOT, "assets", "app_icon.png")


def dir_size(path):
    total = 0
    count = 0
    for base, _dirs, files in os.walk(path):
        for name in files:
            total += os.path.getsize(os.path.join(base, name))
            count += 1
    return total, count


def main():
    clean = "--no-clean" in sys.argv
    if clean and os.path.isdir(BUILD_DIR):
        shutil.rmtree(BUILD_DIR, ignore_errors=True)
    os.makedirs(SPEC_DIR, exist_ok=True)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onedir", "--windowed",
        "--name", APP_EXE_NAME,
        "--distpath", DIST_DIR,
        "--workpath", BUILD_DIR,
        "--specpath", SPEC_DIR,
        "--paths", ROOT,
    ]
    for mod in EXCLUDES:
        cmd += ["--exclude-module", mod]
    cmd += COLLECT_ARGS
    if os.path.isfile(ICON_PATH):
        cmd += ["--icon", ICON_PATH]
    else:
        print("未找到图标文件（不影响打包）：" + ICON_PATH)
    if os.path.isfile(RUNTIME_ICON_PATH):
        cmd += ["--add-data", f"{RUNTIME_ICON_PATH}{os.pathsep}assets"]
    cmd.append(os.path.join(ROOT, "main.py"))

    print("PyInstaller 命令：")
    print("  " + " ".join(cmd))
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=ROOT)
    elapsed = time.perf_counter() - t0
    if proc.returncode != 0:
        print(f"打包失败，exit={proc.returncode}")
        sys.exit(proc.returncode)

    out_dir = os.path.join(DIST_DIR, APP_EXE_NAME)
    exe_path = os.path.join(out_dir, APP_EXE_NAME + ".exe")
    if not os.path.exists(exe_path):
        print("未找到产物：" + exe_path)
        sys.exit(1)
    # 复制本地语音模型到 EXE 旁（运行时按 程序目录/models 查找，离线可用）
    bundled = []
    for name in BUNDLED_MODEL_NAMES:
        src_dir = os.path.join(ROOT, "models", name)
        if not (os.path.isfile(os.path.join(src_dir, "model.bin"))
                and os.path.isfile(os.path.join(src_dir, "config.json"))):
            continue
        dst_dir = os.path.join(out_dir, "models", name)
        if os.path.isdir(dst_dir):
            shutil.rmtree(dst_dir, ignore_errors=True)
        shutil.copytree(src_dir, dst_dir)
        bundled.append(name)
    print("已随包复制语音模型：" + (", ".join(bundled) if bundled else "无（运行时自动下载）"))

    size, count = dir_size(out_dir)
    print(f"打包完成，用时 {elapsed:.1f}s")
    print(f"产物目录：{out_dir}")
    print(f"主程序：{exe_path}（{os.path.getsize(exe_path) / 1024 / 1024:.2f} MB）")
    print(f"目录合计：{size / 1024 / 1024:.1f} MB，文件数 {count}")


if __name__ == "__main__":
    main()
