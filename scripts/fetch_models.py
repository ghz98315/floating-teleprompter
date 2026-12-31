"""下载桌面版语音跟随所需的 faster-whisper 模型文件到 models/<name>/。

用法（项目根目录）：
    .venv/Scripts/python.exe scripts/fetch_models.py            # 下载 tiny 与 base（随包默认模型）
    .venv/Scripts/python.exe scripts/fetch_models.py small      # 只下载指定模型
    .venv/Scripts/python.exe scripts/fetch_models.py tiny base small medium

依赖 huggingface_hub（faster-whisper 已自带）。国内网络可先设置镜像：
    set HF_ENDPOINT=https://hf-mirror.com
"""
from __future__ import annotations

import sys
from pathlib import Path

from huggingface_hub import hf_hub_download

ROOT = Path(__file__).resolve().parents[1]
MODELS_DIR = ROOT / "models"
REPOS = {
    "tiny": "Systran/faster-whisper-tiny",
    "base": "Systran/faster-whisper-base",
    "small": "Systran/faster-whisper-small",
    "medium": "Systran/faster-whisper-medium",
}
FILES = ["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"]


def fetch(name: str) -> None:
    repo = REPOS[name]
    target = MODELS_DIR / name
    target.mkdir(parents=True, exist_ok=True)
    for fname in FILES:
        dest = target / fname
        if dest.is_file() and dest.stat().st_size > 0:
            print(f"[skip] {name}/{fname} 已存在")
            continue
        print(f"[download] {repo}/{fname} -> {dest}")
        hf_hub_download(repo_id=repo, filename=fname, local_dir=str(target))


def main() -> int:
    names = sys.argv[1:] or ["tiny", "base"]
    for name in names:
        if name not in REPOS:
            print(f"未知模型: {name}（可选: {', '.join(REPOS)}）")
            return 1
    for name in names:
        fetch(name)
    print("完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
