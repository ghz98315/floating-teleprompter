"""配置与草稿的本地持久化。

- 运行时数据目录：%APPDATA%\\FloatingTeleprompter（可用 base_dir 覆盖，便于测试）。
- 原子写入：临时文件 + fsync + os.replace，避免异常退出破坏配置文件。
- 损坏恢复：settings.json 无法解析时备份为 .corrupt-<时间戳> 并返回默认配置。
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

from app.settings import APP_NAME, Settings
from core.cue_marks import CueSpan, dump_cue_spans, parse_cue_spans


class ConfigManager:
    def __init__(self, base_dir: str | os.PathLike[str] | None = None) -> None:
        if base_dir is None:
            appdata = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
            base = Path(appdata) / APP_NAME if appdata else Path.home() / f".{APP_NAME}"
        else:
            base = Path(base_dir)
        self.base_dir: Path = base
        self.settings_path: Path = base / "settings.json"
        self.draft_path: Path = base / "draft.txt"
        self.draft_marks_path: Path = base / "draft_marks.json"

    # ---------- 配置 ----------
    def load(self) -> Settings:
        """读取配置；文件缺失、损坏或类型异常时安全回退到默认配置。"""
        try:
            raw = self.settings_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return Settings.defaults()
        except OSError:
            return Settings.defaults()

        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError("settings root is not an object")
        except (json.JSONDecodeError, ValueError):
            self._backup_corrupt(self.settings_path)
            return Settings.defaults()
        return Settings.from_dict(data).normalized()

    def save(self, settings: Settings) -> bool:
        """原子写入配置，成功返回 True。"""
        try:
            self.base_dir.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(settings.normalized().to_dict(), ensure_ascii=False, indent=2)
            self._atomic_write(self.settings_path, payload)
            return True
        except (OSError, TypeError, ValueError):
            return False

    # ---------- 草稿 ----------
    def load_draft(self) -> str:
        try:
            text = self.draft_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return ""
        return text.replace("\r\n", "\n").replace("\r", "\n")

    def save_draft(self, text: str) -> bool:
        try:
            self.base_dir.mkdir(parents=True, exist_ok=True)
            data = (text or "").replace("\r\n", "\n").replace("\r", "\n")
            self._atomic_write(self.draft_path, data)
            return True
        except OSError:
            return False

    # ---------- 草稿的不读提示标记（与 draft.txt 分开存储，保持草稿仍为纯文本） ----------
    def load_draft_marks(self) -> list[CueSpan]:
        try:
            raw = self.draft_marks_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return []
        return parse_cue_spans(raw)

    def save_draft_marks(self, spans: list[CueSpan]) -> bool:
        try:
            self.base_dir.mkdir(parents=True, exist_ok=True)
            self._atomic_write(self.draft_marks_path, dump_cue_spans(spans or []))
            return True
        except OSError:
            return False

    def backup_path(self) -> Path | None:
        """返回最近一次生成的损坏备份路径（供诊断/测试）。"""
        try:
            backups = sorted(self.base_dir.glob("settings.json.corrupt-*"))
        except OSError:
            return None
        return backups[-1] if backups else None

    # ---------- 内部 ----------
    def _backup_corrupt(self, path: Path) -> None:
        try:
            if not path.exists():
                return
            stamp = time.strftime("%Y%m%d-%H%M%S")
            target = path.with_name(f"{path.name}.corrupt-{stamp}")
            n = 1
            while target.exists():
                target = path.with_name(f"{path.name}.corrupt-{stamp}-{n}")
                n += 1
            os.replace(path, target)
        except OSError:
            pass

    @staticmethod
    def _atomic_write(path: Path, text: str) -> None:
        fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_name, path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
