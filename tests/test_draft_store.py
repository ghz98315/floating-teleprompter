# -*- coding: utf-8 -*-
"""多草稿与历史版本存储（core/draft_store.py）单元测试。"""
import json
import tempfile
import unittest
from pathlib import Path

from core.cue_marks import CueSpan
from core.draft_store import DraftStore


class TestDraftStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tp_drafts_")
        self.dir = Path(self.tmp.name)
        self.clock = {"t": 1_700_000_000.0}
        self.store = DraftStore(self.dir, now=lambda: self.clock["t"], backup_interval=300, max_backups=3)

    def tearDown(self):
        self.tmp.cleanup()

    def _advance(self, seconds: float) -> None:
        self.clock["t"] += seconds

    # ---------- 迁移 ----------
    def test_migrate_creates_first_draft_from_legacy(self):
        marks = [CueSpan(1, 0, 4, True, True, "auto")]
        did = self.store.migrate("", "旧版草稿正文\n第二段", marks)
        self.assertTrue(did)
        drafts = self.store.list_drafts()
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0].id, did)
        self.assertEqual(drafts[0].name, "草稿 1")
        self.assertEqual(self.store.read_text(did), "旧版草稿正文\n第二段")
        self.assertEqual(self.store.read_marks(did), marks)
        # 再次调用返回同一草稿，不重复创建
        self.assertEqual(self.store.migrate(did, "旧版草稿正文\n第二段", marks), did)
        self.assertEqual(len(self.store.list_drafts()), 1)

    def test_migrate_keeps_active_or_falls_back_to_newest(self):
        a = self.store.create(name="甲", text="A").id
        self._advance(10)
        b = self.store.create(name="乙", text="B").id
        self.assertEqual(self.store.migrate(b, "", []), b)
        self.assertEqual(self.store.migrate(a, "", []), a)
        # 活动草稿不存在（被删/换机器）时回退到最近更新的草稿
        self.assertEqual(self.store.migrate("no-such-id", "", []), b)

    def test_migrate_with_empty_legacy_creates_empty_draft(self):
        did = self.store.migrate("", "", [])
        self.assertTrue(did)
        self.assertEqual(self.store.read_text(did), "")
        self.assertEqual(self.store.list_drafts()[0].name, "草稿 1")

    # ---------- 增删改 ----------
    def test_create_default_names_and_list_order(self):
        a = self.store.create(text="一")
        self._advance(5)
        b = self.store.create(text="二")
        self.assertEqual((a.name, b.name), ("草稿 1", "草稿 2"))
        # 删除中间草稿后再新建，名称复用最小空缺编号
        self._advance(5)
        self.store.create(name="自定义", text="三")
        self.assertEqual(self.store.list_drafts()[0].name, "自定义")
        self.store.delete(a.id)
        self._advance(5)
        c = self.store.create(text="四")
        self.assertEqual(c.name, "草稿 1")
        # 按 updated_at 倒序
        names = [d.name for d in self.store.list_drafts()]
        self.assertEqual(names[0], c.name)
        self.assertEqual(names[-1], "草稿 2")

    def test_save_read_roundtrip_with_marks_and_timestamps(self):
        meta = self.store.create(name="课程 A", text="第一版")
        self._advance(20)
        marks = [CueSpan(0, 0, 2, True, False, "#FF6B6B")]
        self.assertTrue(self.store.save(meta.id, "第二版\r\n正文", marks))
        self.assertEqual(self.store.read_text(meta.id), "第二版\n正文")
        self.assertEqual(self.store.read_marks(meta.id), marks)
        updated = self.store.get(meta.id)
        self.assertEqual(updated.name, "课程 A")
        self.assertNotEqual(updated.updated_at, updated.created_at)
        # 保存不存在的草稿
        self.assertFalse(self.store.save("missing", "x"))
        # 标记文件损坏时回退空列表，不影响正文
        (self.dir / "drafts" / f"{meta.id}.marks.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(self.store.read_marks(meta.id), [])
        self.assertEqual(self.store.read_text(meta.id), "第二版\n正文")

    def test_rename_validation_and_clamp(self):
        meta = self.store.create(text="x")
        self.assertTrue(self.store.rename(meta.id, "  新 名字  "))
        self.assertEqual(self.store.get(meta.id).name, "新 名字")
        self.assertFalse(self.store.rename(meta.id, "   "))
        self.assertFalse(self.store.rename(meta.id, None))
        self.assertEqual(self.store.get(meta.id).name, "新 名字")
        long_name = "长" * 80
        self.assertTrue(self.store.rename(meta.id, long_name))
        self.assertEqual(len(self.store.get(meta.id).name), 40)
        self.assertFalse(self.store.rename("missing", "x"))
        # 重命名不改变 updated_at（不干扰“最近更新”排序）
        before = self.store.get(meta.id).updated_at
        self.assertTrue(self.store.rename(meta.id, "再改一次"))
        self.assertEqual(self.store.get(meta.id).updated_at, before)

    def test_delete_removes_files_and_backups(self):
        meta = self.store.create(name="待删", text="正文")
        self.store.backup(meta.id, "正文", force=True)
        self.assertTrue((self.dir / "drafts" / f"{meta.id}.txt").exists())
        self.assertTrue(self.store.delete(meta.id))
        self.assertIsNone(self.store.get(meta.id))
        self.assertFalse((self.dir / "drafts" / f"{meta.id}.txt").exists())
        self.assertFalse((self.dir / "drafts" / "backups" / meta.id).exists())
        self.assertEqual(self.store.read_text(meta.id), "")
        self.assertFalse(self.store.delete(meta.id))

    # ---------- 历史版本 ----------
    def test_backup_skip_unchanged_and_interval_and_force(self):
        meta = self.store.create(text="v1")
        first = self.store.backup(meta.id, "v1")
        self.assertIsNotNone(first)
        # 内容未变化 → 跳过
        self._advance(10)
        self.assertIsNone(self.store.backup(meta.id, "v1"))
        # 内容变化但未到最小间隔 → 跳过；强制则生成
        self._advance(10)
        self.assertIsNone(self.store.backup(meta.id, "v2"))
        forced = self.store.backup(meta.id, "v2", force=True)
        self.assertIsNotNone(forced)
        # 已过最小间隔但内容仍未变化 → 跳过
        self._advance(1000)
        self.assertIsNone(self.store.backup(meta.id, "v2"))
        # 到达间隔且内容有变化 → 自动生成
        self._advance(301)
        auto = self.store.backup(meta.id, "v3")
        self.assertIsNotNone(auto)
        self.assertEqual(self.store.backup_count(meta.id), 3)

    def test_backup_list_info_and_marks_roundtrip(self):
        meta = self.store.create(text="第一版内容\n第二行")
        marks = [CueSpan(0, 0, 3, True, True, "auto")]
        self.store.backup(meta.id, "第一版内容\n第二行", marks, force=True)
        self._advance(60)
        self.store.backup(meta.id, "", [], force=True)
        backups = self.store.list_backups(meta.id)
        self.assertEqual(len(backups), 2)
        newest, oldest = backups[0], backups[1]
        self.assertEqual(newest.preview, "（空）")
        self.assertEqual(newest.chars, 0)
        self.assertEqual(oldest.preview, "第一版内容")
        self.assertEqual(oldest.chars, 8)
        self.assertGreater(newest.path.name, oldest.path.name)
        self.assertRegex(oldest.timestamp, r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
        text, read_marks = self.store.read_backup(oldest.path)
        self.assertEqual(text, "第一版内容\n第二行")
        self.assertEqual(read_marks, marks)
        # 不存在的备份文件
        self.assertEqual(self.store.read_backup(self.dir / "nope.txt"), ("", []))

    def test_backup_prune_keeps_newest(self):
        meta = self.store.create(text="x")
        for i in range(5):
            self._advance(10)
            self.store.backup(meta.id, f"版本{i}", force=True)
        backups = self.store.list_backups(meta.id)
        self.assertEqual(len(backups), 3)  # max_backups=3
        self.assertEqual([self.store.read_backup(b.path)[0] for b in backups], ["版本4", "版本3", "版本2"])
        # 被裁剪版本的标记文件一并删除
        leftover = list((self.dir / "drafts" / "backups" / meta.id).glob("*.marks.json"))
        self.assertEqual(len(leftover), 3)

    def test_backup_same_timestamp_no_collision_loss(self):
        meta = self.store.create(text="x")
        # 同一时间戳连续强制备份 3 次：文件名毫秒递增，不覆盖不丢失
        p1 = self.store.backup(meta.id, "a", force=True)
        p2 = self.store.backup(meta.id, "b", force=True)
        p3 = self.store.backup(meta.id, "c", force=True)
        self.assertEqual(len({p1.name, p2.name, p3.name}), 3)
        backups = self.store.list_backups(meta.id)
        self.assertEqual([self.store.read_backup(b.path)[0] for b in backups], ["c", "b", "a"])

    # ---------- 容错与安全 ----------
    def test_corrupt_index_recovers(self):
        meta = self.store.create(name="好草稿", text="内容")
        self.store.index_path.write_text("{not json", encoding="utf-8")
        self.assertEqual(self.store.list_drafts(), [])
        self.assertIsNone(self.store.get(meta.id))
        # 损坏索引已备份，新建草稿可继续工作
        corrupt = list((self.dir / "drafts").glob("index.json.corrupt-*"))
        self.assertTrue(corrupt)
        new_meta = self.store.create(text="重建")
        self.assertIsNotNone(new_meta)
        self.assertEqual([d.id for d in self.store.list_drafts()], [new_meta.id])

    def test_invalid_ids_and_entries_rejected(self):
        self.assertIsNone(self.store.get(".."))
        self.assertEqual(self.store.read_text("../settings"), "")
        self.assertEqual(self.store.read_marks("../draft"), [])
        self.assertFalse(self.store.save("bad/id", "x"))
        self.assertIsNone(self.store.backup("../x", "x", force=True))
        self.assertEqual(self.store.list_backups("../../x"), [])
        self.assertIsNone(self.store.create(draft_id="a b", text="x"))
        # 索引中的非法条目被忽略，重复 id 只保留首个
        self.store.dir.mkdir(parents=True, exist_ok=True)
        self.store.index_path.write_text(json.dumps({"version": 1, "drafts": [
            {"id": "ok-1", "name": "有效", "created_at": "t", "updated_at": "t"},
            {"id": "../evil", "name": "非法", "created_at": "t", "updated_at": "t"},
            {"id": "ok-1", "name": "重复", "created_at": "t", "updated_at": "t"},
            "not-a-dict",
        ]}), encoding="utf-8")
        drafts = self.store.list_drafts()
        self.assertEqual([d.id for d in drafts], ["ok-1"])
        self.assertEqual(drafts[0].name, "有效")


if __name__ == "__main__":
    unittest.main()
