# -*- coding: utf-8 -*-
"""共享的 Qt 测试环境工具。"""
from __future__ import annotations

import sys
import time

from PySide6.QtWidgets import QApplication

_APP = None


def ensure_app() -> QApplication:
    global _APP
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv[:1])
    _APP = app
    return app


def pump(ms: int = 50) -> None:
    """在测试中驱动事件循环指定毫秒。"""
    app = ensure_app()
    end = time.perf_counter() + ms / 1000.0
    while time.perf_counter() < end:
        app.processEvents()
        time.sleep(0.004)
