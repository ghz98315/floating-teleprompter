"""生成鸿蒙版应用图标（layered icon + startIcon）。

用法（项目根目录）：
    .venv/Scripts/python.exe harmony/scripts/make_icons.py

输入：assets/app_icon.png（512x512 透明底，桌面版图标）
输出：
    harmony/AppScope/resources/base/media/background.png   （1024，深蓝渐变底）
    harmony/AppScope/resources/base/media/foreground.png   （1024，透明底，前景居中 72%）
    harmony/entry/src/main/resources/base/media/background.png
    harmony/entry/src/main/resources/base/media/foreground.png
    harmony/entry/src/main/resources/base/media/startIcon.png（512）
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "assets" / "app_icon.png"
HARMONY = ROOT / "harmony"
APP_MEDIA = HARMONY / "AppScope" / "resources" / "base" / "media"
ENTRY_MEDIA = HARMONY / "entry" / "src" / "main" / "resources" / "base" / "media"

ICON_SIZE = 1024
FOREGROUND_RATIO = 0.72


def make_background() -> QImage:
    img = QImage(ICON_SIZE, ICON_SIZE, QImage.Format.Format_ARGB32)
    img.fill(QColor("#0B1437"))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    grad = QLinearGradient(QPointF(0, 0), QPointF(ICON_SIZE, ICON_SIZE))
    grad.setColorAt(0.0, QColor("#0E1B4D"))
    grad.setColorAt(0.55, QColor("#12235F"))
    grad.setColorAt(1.0, QColor("#1B2E86"))
    p.fillRect(QRectF(0, 0, ICON_SIZE, ICON_SIZE), grad)
    p.end()
    return img


def make_foreground(src: QImage) -> QImage:
    img = QImage(ICON_SIZE, ICON_SIZE, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    side = int(ICON_SIZE * FOREGROUND_RATIO)
    scaled = src.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)
    x = (ICON_SIZE - side) // 2
    y = (ICON_SIZE - side) // 2
    p.drawImage(x, y, scaled)
    p.end()
    return img


def main() -> int:
    if not SRC.exists():
        print(f"missing source icon: {SRC}")
        return 1
    src = QImage(str(SRC))
    if src.isNull():
        print(f"cannot load source icon: {SRC}")
        return 1
    bg = make_background()
    fg = make_foreground(src)
    for media in (APP_MEDIA, ENTRY_MEDIA):
        media.mkdir(parents=True, exist_ok=True)
        if not bg.save(str(media / "background.png")):
            print(f"failed to save background.png in {media}")
            return 1
        if not fg.save(str(media / "foreground.png")):
            print(f"failed to save foreground.png in {media}")
            return 1
    ENTRY_MEDIA.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SRC, ENTRY_MEDIA / "startIcon.png")
    print("icons written:")
    for p in (APP_MEDIA / "background.png", APP_MEDIA / "foreground.png",
              ENTRY_MEDIA / "background.png", ENTRY_MEDIA / "foreground.png",
              ENTRY_MEDIA / "startIcon.png"):
        print(f"  {p.relative_to(ROOT)}  {p.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
