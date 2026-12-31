"""多草稿与历史版本的本地存储（纯 Python，不依赖 Qt）。

目录结构（位于配置目录 base_dir 下）::

    drafts/
        index.json                  草稿索引 {"version": 1, "drafts": [{id, name, created_at, updated_at}]}
        <id>.txt                    草稿正文（纯文本，UTF-8，换行统一为 \\n）
        <id>.marks.json             草稿的不读提示标记（与 draft_marks.json 同格式）
        backups/<id>/<ts>.txt       历史版本正文
        backups/<id>/<ts>.marks.json

约定：
- 当前活动草稿的正文与标记仍镜像写入 base_dir/draft.txt 与 draft_marks.json（兼容旧版本与既有测试/文档）；
  活动草稿的权威副本在 drafts/<id>.txt，由应用层在每次保存时同步。
- 历史版本自动备份：内容无变化或距最新备份不足 backup_interval 秒时跳过；force=True 强制生成。
- 每个草稿最多保留 max_backups 份历史版本，超出后删除最旧的。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import time
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from core.cue_marks import CueSpan, dump_cue_spans, parse_cue_spans
from core.document_manager import count_chars, normalize_newlines

INDEX_VERSION = 1
MAX_BACKUPS_PER_DRAFT = 30
BACKUP_MIN_INTERVAL = 300.0  # 自动备份最小间隔（秒）
MAX_NAME_LEN = 40
DEFAULT_NAME_PREFIX = "草稿"

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_DEFAULT_NAME_RE = re.compile(r"^草稿\s*(\d+)$")


def _valid_id(draft_id: object) -> bool:
    return isinstance(draft_id, str) and bool(_ID_RE.match(draft_id))


def _fmt_ts(epoch: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(epoch))


def _backup_stamp(epoch: float) -> tuple[str, int]:
    """返回 (YYYYmmdd-HHMMSS, 毫秒)。"""
    base = time.strftime("%Y%m%d-%H%M%S", time.localtime(epoch))
    ms = int((epoch - int(epoch)) * 1000)
    return base, max(0, min(999, ms))


def _backup_epoch(path: Path) -> float | None:
    """从备份文件名解析时间戳（秒）。文件名形如 20261231-154000-123.txt。"""
    parts = path.stem.split("-")
    if len(parts) < 3:
        return None
    try:
        dt = datetime.strptime(f"{parts[0]}-{parts[1]}", "%Y%m%d-%H%M%S")
        ms = int(parts[2])
    except ValueError:
        return None
    return time.mktime(dt.timetuple()) + max(0, min(999, ms)) / 1000.0


def _display_ts(path: Path) -> str:
    epoch = _backup_epoch(path)
    return _fmt_ts(epoch) if epoch is not None else path.stem


def _preview(text: str, limit: int = 28) -> str:
    for line in text.split("\n"):
        line = line.strip()
        if line:
            return line if len(line) <= limit else line[:limit] + "…"
    return "（空）"


@dataclass
class DraftMeta:
    id: str
    name: str
    created_at: str
    updated_at: str


@dataclass
class BackupInfo:
    path: Path
    timestamp: str
    chars: int
    preview: str


class DraftStore:
    def __init__(
        self,
        base_dir: str | os.PathLike[str],
        now=None,
        backup_interval: float = BACKUP_MIN_INTERVAL,
        max_backups: int = MAX_BACKUPS_PER_DRAFT,
    ) -> None:
        self.base_dir: Path = Path(base_dir)
        self.dir: Path = self.base_dir / "drafts"
        self.index_path: Path = self.dir / "index.json"
        self.backups_dir: Path = self.dir / "backups"
        self._now = now or time.time
        self.backup_interval = float(backup_interval)
        self.max_backups = max(1, int(max_backups))

    # ---------- 索引 ----------
    def list_drafts(self) -> list[DraftMeta]:
        """按最近更新倒序返回全部草稿。"""
        drafts = self._load_index()
        return sorted(drafts, key=lambda d: (d.updated_at, d.id), reverse=True)

    def get(self, draft_id: str) -> DraftMeta | None:
        for meta in self._load_index():
            if meta.id == draft_id:
                return meta
        return None

    def migrate(self, active_id: str, legacy_text: str, legacy_marks: list[CueSpan] | None = None) -> str:
        """启动时调用：索引为空则用旧版 draft.txt 内容建立首个草稿；返回可用的活动草稿 id。"""
        drafts = self._load_index()
        if drafts:
            ids = {d.id for d in drafts}
            if active_id in ids:
                return active_id
            ordered = sorted(drafts, key=lambda d: (d.updated_at, d.id), reverse=True)
            return ordered[0].id
        meta = self.create(name=None, text=legacy_text or "", marks=legacy_marks or [])
        if meta is not None:
            return meta.id
        # 索引/文件写入失败时退回空 id，应用层仍可使用 legacy 文本
        return ""

    # ---------- 增删改 ----------
    def create(
        self,
        name: str | None = None,
        text: str = "",
        marks: list[CueSpan] | None = None,
        draft_id: str | None = None,
    ) -> DraftMeta | None:
        drafts = self._load_index()
        if draft_id is None:
            draft_id = self._new_id()
        elif not _valid_id(draft_id) or any(d.id == draft_id for d in drafts):
            return None
        clean = self._clean_name(name) or self._next_default_name(drafts)
        stamp = _fmt_ts(float(self._now()))
        meta = DraftMeta(id=draft_id, name=clean, created_at=stamp, updated_at=stamp)
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            self._write_draft_files(meta.id, text, marks or [])
        except OSError:
            return None
        drafts.append(meta)
        if not self._write_index(drafts):
            return None
        return meta

    def save(self, draft_id: str, text: str, marks: list[CueSpan] | None = None, touch: bool = True) -> bool:
        drafts = self._load_index()
        meta = next((d for d in drafts if d.id == draft_id), None)
        if meta is None:
            return False
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            self._write_draft_files(draft_id, text, marks or [])
        except OSError:
            return False
        if touch:
            meta.updated_at = _fmt_ts(float(self._now()))
            if not self._write_index(drafts):
                return False
        return True

    def rename(self, draft_id: str, name: str) -> bool:
        clean = self._clean_name(name)
        if not clean:
            return False
        drafts = self._load_index()
        meta = next((d for d in drafts if d.id == draft_id), None)
        if meta is None:
            return False
        meta.name = clean
        return self._write_index(drafts)

    def delete(self, draft_id: str) -> bool:
        drafts = self._load_index()
        if not any(d.id == draft_id for d in drafts):
            return False
        remaining = [d for d in drafts if d.id != draft_id]
        if not self._write_index(remaining):
            return False
        for path in (self.dir / f"{draft_id}.txt", self.dir / f"{draft_id}.marks.json"):
            try:
                path.unlink()
            except OSError:
                pass
        shutil.rmtree(self.backups_dir / draft_id, ignore_errors=True)
        return True

    # ---------- 读取 ----------
    def read_text(self, draft_id: str) -> str:
        if not _valid_id(draft_id):
            return ""
        try:
            text = (self.dir / f"{draft_id}.txt").read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return ""
        return normalize_newlines(text)

    def read_marks(self, draft_id: str) -> list[CueSpan]:
        if not _valid_id(draft_id):
            return []
        try:
            raw = (self.dir / f"{draft_id}.marks.json").read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return []
        return parse_cue_spans(raw)

    # ---------- 历史版本 ----------
    def backup(self, draft_id: str, text: str, marks: list[CueSpan] | None = None, force: bool = False) -> Path | None:
        """生成一份历史版本；内容与最新备份相同或未到最小间隔（非 force）时跳过，返回 None。"""
        if not _valid_id(draft_id):
            return None
        now = float(self._now())
        data = normalize_newlines(text or "")
        existing = self.list_backups(draft_id)
        if existing and not force:
            newest = existing[0]
            try:
                newest_text = newest.path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                newest_text = None
            if newest_text == data:
                return None
            newest_epoch = _backup_epoch(newest.path)
            if newest_epoch is not None and (now - newest_epoch) < self.backup_interval:
                return None
        bdir = self.backups_dir / draft_id
        try:
            bdir.mkdir(parents=True, exist_ok=True)
        except OSError:
            return None
        base, ms = _backup_stamp(now)
        target = bdir / f"{base}-{ms:03d}.txt"
        while target.exists() and ms < 999:
            ms += 1
            target = bdir / f"{base}-{ms:03d}.txt"
        if target.exists():
            target = bdir / f"{base}-999-{uuid.uuid4().hex[:6]}.txt"
        try:
            self._atomic_write(target, data)
            self._atomic_write(self._marks_path_for(target), dump_cue_spans(marks or []))
        except OSError:
            return None
        self._prune_backups(draft_id)
        return target

    def list_backups(self, draft_id: str) -> list[BackupInfo]:
        """按时间倒序返回历史版本列表。"""
        if not _valid_id(draft_id):
            return []
        bdir = self.backups_dir / draft_id
        if not bdir.is_dir():
            return []
        infos: list[BackupInfo] = []
        try:
            paths = list(bdir.glob("*.txt"))
        except OSError:
            return []
        for path in paths:
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            infos.append(BackupInfo(
                path=path,
                timestamp=_display_ts(path),
                chars=count_chars(text),
                preview=_preview(text),
            ))
        infos.sort(key=lambda b: b.path.name, reverse=True)
        return infos

    def read_backup(self, path: str | os.PathLike[str]) -> tuple[str, list[CueSpan]]:
        p = Path(path)
        try:
            text = normalize_newlines(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            return "", []
        try:
            marks = parse_cue_spans(self._marks_path_for(p).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            marks = []
        return text, marks

    def backup_count(self, draft_id: str) -> int:
        return len(self.list_backups(draft_id))

    # ---------- 内部 ----------
    def _new_id(self) -> str:
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(float(self._now())))
        return f"{stamp}-{uuid.uuid4().hex[:6]}"

    @staticmethod
    def _clean_name(name: object) -> str:
        if not isinstance(name, str):
            return ""
        clean = " ".join(name.split())
        return clean[:MAX_NAME_LEN]

    @staticmethod
    def _next_default_name(drafts: list[DraftMeta]) -> str:
        used: set[int] = set()
        for meta in drafts:
            m = _DEFAULT_NAME_RE.match(meta.name.strip())
            if m:
                used.add(int(m.group(1)))
        n = 1
        while n in used:
            n += 1
        return f"{DEFAULT_NAME_PREFIX} {n}"

    def _write_draft_files(self, draft_id: str, text: str, marks: list[CueSpan]) -> None:
        data = normalize_newlines(text or "")
        self._atomic_write(self.dir / f"{draft_id}.txt", data)
        self._atomic_write(self.dir / f"{draft_id}.marks.json", dump_cue_spans(marks or []))

    @staticmethod
    def _marks_path_for(backup_path: Path) -> Path:
        return backup_path.with_name(backup_path.stem + ".marks.json")

    def _prune_backups(self, draft_id: str) -> None:
        for info in self.list_backups(draft_id)[self.max_backups:]:
            for path in (info.path, self._marks_path_for(info.path)):
                try:
                    path.unlink()
                except OSError:
                    pass

    def _load_index(self) -> list[DraftMeta]:
        try:
            raw = self.index_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return []
        try:
            data = json.loads(raw)
            if not isinstance(data, dict) or not isinstance(data.get("drafts"), list):
                raise ValueError("draft index root is invalid")
        except (json.JSONDecodeError, ValueError):
            self._backup_corrupt(self.index_path)
            return []
        out: list[DraftMeta] = []
        for item in data["drafts"]:
            if not isinstance(item, dict):
                continue
            did = item.get("id")
            if not _valid_id(did) or any(d.id == did for d in out):
                continue
            name = item.get("name")
            name = self._clean_name(name) or "未命名草稿"
            created = item.get("created_at") if isinstance(item.get("created_at"), str) else ""
            updated = item.get("updated_at") if isinstance(item.get("updated_at"), str) else created
            out.append(DraftMeta(id=did, name=name, created_at=created, updated_at=updated))
        return out

    def _write_index(self, drafts: list[DraftMeta]) -> bool:
        try:
            self.dir.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(
                {"version": INDEX_VERSION, "drafts": [asdict(d) for d in drafts]},
                ensure_ascii=False,
                indent=2,
            )
            self._atomic_write(self.index_path, payload)
            return True
        except (OSError, TypeError, ValueError):
            return False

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
