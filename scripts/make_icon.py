# -*- coding: utf-8 -*-
"""把应用图标 PNG 生成多尺寸 Windows ICO（PNG 压缩条目，32 位带 alpha）。

用法：python scripts/make_icon.py [源 PNG] [输出目录 assets]
产物：assets/app_icon.png（512px 运行时窗口图标）、assets/app_icon.ico（16–256px）
"""
from __future__ import annotations

import os
import struct
import sys

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage

ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def png_bytes(image: QImage) -> bytes:
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buf, "PNG")
    return bytes(buf.data())


def build_ico(source: QImage, sizes=ICO_SIZES) -> bytes:
    entries = []
    for size in sizes:
        scaled = source.scaled(
            size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        ).convertToFormat(QImage.Format.Format_ARGB32)
        data = png_bytes(scaled)
        entries.append((size, data))
    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    directory = b""
    payload = b""
    for size, data in entries:
        w = 0 if size >= 256 else size
        directory += struct.pack(
            "<BBBBHHII", w, w, 0, 0, 1, 32, len(data), offset
        )
        payload += data
        offset += len(data)
    return header + directory + payload


def main() -> int:
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(root, "assets", "app_icon_src.png")
    out_dir = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else os.path.join(root, "assets")
    os.makedirs(out_dir, exist_ok=True)
    img = QImage(src)
    if img.isNull():
        print("无法读取源图标：" + src)
        return 1
    img = img.convertToFormat(QImage.Format.Format_ARGB32)
    png_path = os.path.join(out_dir, "app_icon.png")
    runtime = img.scaled(
        512, 512, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
    ).convertToFormat(QImage.Format.Format_ARGB32)
    runtime.save(png_path, "PNG")
    ico = build_ico(img)
    ico_path = os.path.join(out_dir, "app_icon.ico")
    with open(ico_path, "wb") as f:
        f.write(ico)
    print(f"源图：{src}（{img.width()}x{img.height()}）")
    print(f"已生成 {png_path}（{runtime.width()}x{runtime.height()}，{os.path.getsize(png_path)} 字节）")
    print(f"已生成 {ico_path}（{len(ICO_SIZES)} 个尺寸，{len(ico)} 字节）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
