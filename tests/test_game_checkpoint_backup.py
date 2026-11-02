"""Synthetic SQLite backup and restore candidates, never the live classroom DB."""
from pathlib import Path
import tempfile
import unittest
from 서버.essay_service import EssayService
from 서버 import essay_ops
from 서버.game_checkpoints import GameCheckpointStore, checkpoint_metadata, companion_path

class GameCheckpointBackupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.live = self.root / "essay.sqlite3"
        EssayService(self.live)
        self.store = GameCheckpointStore(companion_path(self.live))
        self.scope = {"teacher_id": "synthetic-teacher", "class_id": "synthetic-class"}
        generation, _ = self.store.claim("pico", self.scope, "a"*64)
        self.store.save("pico", self.scope, "a"*64, generation, {"stage": 3})

    def test_backup_and_restore_copy_verified_sidecar_to_new_candidate(self):
        backup = self.root / "backup.sqlite3"
        original = checkpoint_metadata(self.store.path)
        result = essay_ops.backup(self.live, backup)
        self.assertEqual(result["game_checkpoints"]["checkpoint_count"], 1)
        restored = self.root / "restored.sqlite3"
        result = essay_ops.restore(backup, restored)
        self.assertTrue(result["sessions_revoked"])
        self.assertEqual(checkpoint_metadata(companion_path(restored)), original)
        self.assertEqual(checkpoint_metadata(self.store.path), original)
        self.assertEqual(GameCheckpointStore(companion_path(restored)).claim("pico", self.scope, "a"*64)[1], {"stage": 3})

    def test_existing_sidecar_is_never_overwritten(self):
        target = self.root / "candidate.sqlite3"
        sidecar = target.with_name(target.name + ".games.sqlite3")
        sidecar.write_bytes(b"existing")
        with self.assertRaises(ValueError):
            essay_ops.backup(self.live, target)
        self.assertFalse(target.exists())
        self.assertEqual(sidecar.read_bytes(), b"existing")

    def test_essay_only_restore_does_not_copy_unrelated_live_checkpoints(self):
        legacy = self.root / "legacy.sqlite3"
        essay_ops.backup(self.live, legacy, checkpoint_source=False)
        candidate = self.root / "candidate.sqlite3"
        result = essay_ops.restore(legacy, candidate)
        self.assertEqual(result["game_checkpoints"]["checkpoint_count"], 0)
        self.assertEqual(checkpoint_metadata(companion_path(candidate))["checkpoint_count"], 0)
        self.assertEqual(checkpoint_metadata(self.store.path)["checkpoint_count"], 1)

if __name__ == "__main__": unittest.main()
