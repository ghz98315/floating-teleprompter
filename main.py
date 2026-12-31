"""轻量悬浮提词器（Floating Teleprompter）启动入口。"""
from __future__ import annotations

import os
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from app.application import TeleprompterApplication
from app.settings import APP_DISPLAY_NAME, APP_NAME, VERSION
from app.theme import app_font, build_palette, build_stylesheet


def _icon_path() -> str | None:
    """定位运行时窗口图标（源码目录 assets/ 或 PyInstaller 打包目录 _internal/assets/）。"""
    candidates: list[str] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, "assets", "app_icon.png"))
    root = os.path.dirname(os.path.abspath(__file__))
    candidates.append(os.path.join(root, "assets", "app_icon.png"))
    candidates.append(os.path.join(os.path.dirname(os.path.abspath(sys.executable)), "assets", "app_icon.png"))
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def _set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"{APP_NAME}.App")
    except Exception:
        pass


def main(argv: list[str] | None = None) -> int:
    _set_windows_app_id()
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_DISPLAY_NAME)
    app.setApplicationVersion(VERSION)
    app.setStyle("Fusion")
    app.setPalette(build_palette())
    app.setFont(app_font())
    icon_path = _icon_path()
    if icon_path:
        app.setWindowIcon(QIcon(icon_path))
    app.setStyleSheet(build_stylesheet())

    controller = TeleprompterApplication(app)
    controller.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
