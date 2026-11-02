"""Synthetic EngineBridge controller contract; no Firebase/Storage service calls."""
from datetime import datetime, timedelta, timezone
import hashlib
from types import SimpleNamespace
import unittest
from cloud.engine_bridge import EngineBridge
from cloud.identity import IdentityError
from test_server_game_boundary import MockDB

class Transaction:
    def set(self, ref, data): ref.set(data)
    def update(self, ref, data): ref.update(data)

class Blob:
    def __init__(self): self.raw = b""; self.generation = 1; self.on_upload = None; self.fail_after_upload = False
    def upload_from_string(self, raw, **kwargs):
        self.raw = raw
        if self.on_upload: self.on_upload()
        if self.fail_after_upload: raise TimeoutError("upload committed but response was lost")
    def reload(self): pass
    def download_as_bytes(self, **kwargs): return self.raw

class Bucket:
    def __init__(self): self.blobs = {}
    def blob(self, key): return self.blobs.setdefault(key, Blob())

class EngineCheckpointScopeTests(unittest.TestCase):
    def setUp(self):
        self.db = MockDB()
        self.db.transaction = lambda: Transaction()
        identity = SimpleNamespace(db=self.db, _transactional=lambda fn: fn)
        self.bucket = Bucket()
        self.bridge = EngineBridge(identity, None, SimpleNamespace(bucket=self.bucket))
        self.ctx = {"game_id": "pico", "class_id": "class-a", "run_id": "run-1"}
        self.bridge.authorize = lambda payload: dict(self.ctx)
        self.room = self.db.collection("gameRooms").document("pico__class-a")
        self.room.set({"status": "running", "run_id": "run-1"})
        self.request = {"runtime_id": "worker-1", "run_id": "run-1", "engine_revision": "a"*64, "load": True}

    def checkpoint(self, lease, **overrides):
        return self.bridge.checkpoint({**self.request, **self.ctx, "fence": lease["fence"],
                                       "state": {"stage": 3}, **overrides})

    def test_new_run_never_loads_previous_run_or_accepts_its_writes(self):
        old = self.bridge.lease(self.request)
        self.checkpoint(old)
        self.assertEqual(self.bridge.lease(self.request)["state"], {"stage": 3})
        self.ctx["run_id"] = "run-2"
        self.room.update({"run_id": "run-2"})
        new = self.bridge.lease({**self.request, "run_id": "run-2"})
        self.assertIsNone(new["state"])
        self.assertGreater(new["fence"], old["fence"])
        with self.assertRaises(IdentityError):
            self.checkpoint(old, run_id="run-1")
        self.assertEqual(len(list(self.db.collection("engineStates").stream())), 1)

    def test_server_revision_and_expired_owner_advance_fence(self):
        first = self.bridge.lease(self.request)
        self.checkpoint(first)
        other = self.bridge.lease({**self.request, "engine_revision": "b"*64})
        self.assertIsNone(other["state"])
        self.assertGreater(other["fence"], first["fence"])
        ref = self.db.collection("engineLeases").document("pico__class-a")
        ref.update({"expires_at": datetime.now(timezone.utc)-timedelta(seconds=1)})
        newer = self.bridge.lease({**self.request, "engine_revision": "b"*64})
        self.assertGreater(newer["fence"], other["fence"])

    def test_checkpoint_recovers_when_upload_commits_but_response_is_lost(self):
        lease = self.bridge.lease(self.request)
        expected = hashlib.sha256(b'{"stage":3}').hexdigest()
        blob = self.bucket.blob(f"engines/pico/class-a/run-1/{expected}.json")
        blob.fail_after_upload = True
        result = self.checkpoint(lease)
        self.assertTrue(result["saved"])
        self.assertEqual(len(self.bucket.blobs), 1)
        self.assertEqual(next(iter(self.bucket.blobs)), f"engines/pico/class-a/run-1/{expected}.json")
        row = next(iter(self.db.collection("engineStates").stream())).to_dict()
        self.assertEqual(row["sha256"], expected)

    def test_current_room_is_rechecked_when_checkpoint_is_committed(self):
        lease = self.bridge.lease(self.request)
        original = self.bucket.blob
        def blob(key):
            value = original(key)
            value.on_upload = lambda: self.room.update({"run_id": "run-2"})
            return value
        self.bucket.blob = blob
        with self.assertRaises(IdentityError):
            self.checkpoint(lease)
        self.assertEqual(list(self.db.collection("engineStates").stream()), [])

    def test_wrong_revision_and_corrupt_saved_blob_fail_closed(self):
        lease = self.bridge.lease(self.request)
        with self.assertRaises(IdentityError):
            self.checkpoint(lease, engine_revision="b"*64)
        self.checkpoint(lease)
        next(iter(self.bucket.blobs.values())).raw = b"corrupt"
        with self.assertRaises(IdentityError):
            self.bridge.lease(self.request)

if __name__ == "__main__": unittest.main()
