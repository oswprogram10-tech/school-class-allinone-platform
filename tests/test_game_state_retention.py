"""GAME-V3d: retention deletion also deletes game save pointers and their Storage objects.

In-memory Firestore and Storage only (the fakes of the backup unit tests). No network.
"""
import json
import os
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for path in (ROOT, os.path.dirname(os.path.abspath(__file__))):
    if path not in sys.path:
        sys.path.insert(0, path)

from test_firebase_backup import FakeBlob, FakeBucket, FakeFirestore  # noqa: E402
from cloud.evaluation_materials import EvaluationMaterialsService, _expired_game_states  # noqa: E402

NOW = datetime.now(timezone.utc)
OLD = NOW - timedelta(days=90)
RECENT = NOW - timedelta(days=1)
INSTALL = "install-1"
CLASS = "c1"
HEX = "0123456789abcdef0123456789abcdef"


class FailingBlob(FakeBlob):
    def delete(self, if_generation_match=None):
        if self.name in self.bucket.fail_names:
            raise RuntimeError("storage unavailable")
        return super().delete(if_generation_match)


class FailingBucket(FakeBucket):
    def __init__(self, name):
        super().__init__(name)
        self.fail_names = set()
        self.deleted = []

    def blob(self, name, generation=None):
        return FailingBlob(self, name, generation)


class FakeIdentity:
    def __init__(self, db):
        self.db = db

    def authorize_teacher_class(self, uid, class_id, action=None):
        return None

    def _auth_request(self, *args, **kwargs):
        return {}


def build():
    db = FakeFirestore()
    service = EvaluationMaterialsService.__new__(EvaluationMaterialsService)
    service.db = db
    service.identity = FakeIdentity(db)
    service.bucket = FailingBucket("media")
    service._retention_backup = FakeBucket("retention-backup")
    service._retention_backup_bucket = lambda: service._retention_backup
    db.collection("teachers").document("t1").set({"uid": "u1", "email": "a@example.com"})
    db.collection("teachers").document("t2").set({"uid": "u2", "email": "b@example.com"})
    db.collection("classes").document(CLASS).set({"owner_id": "t1"})
    db.collection("retentionPolicies").document(CLASS).set(
        {"status": "approved", "retention_days": 30, "approver_2": "t2"})
    return service, db


def actor():
    return {"role": "teacher", "id": "t1"}


def execute(service, preview):
    return service.execute_retention_deletion(actor(), {
        "class_id": CLASS, "dual_confirmed": True, "approver_2_id": "t2",
        "approver_2_password": "synthetic-password", "preview_hash": preview["preview_hash"]})


def put_server_state(service, db, install=INSTALL, class_id=CLASS, updated=OLD, doc_id=None, retired=1, extra=1):
    prefix = f"server-game-states/{install}/{class_id}/"
    body = prefix + HEX + ".json"
    service.bucket.put(body, b'{"student":"synthetic name"}')
    retired_objects = []
    for index in range(retired):
        name = prefix + f"{index:032x}.json"
        service.bucket.put(name, b"{}")
        retired_objects.append({"object": name, "at": 1.0})
    for index in range(extra):
        service.bucket.put(prefix + f"ffffffffffffffffffffffffffff{index:04x}.json", b"{}")
    db.collection("serverGameStates").document(doc_id or f"{install}__{class_id}").set({
        "install_id": install, "class_id": class_id, "owner_id": "t1", "game_id": "g",
        "object": body, "generation": 1, "sha256": "0" * 64, "bytes": 3, "updated_at": updated,
        "retired_objects": retired_objects, "boot_id": "boot-synthetic", "rev": 1, "fence": 1})
    return prefix


def put_engine_state(service, db, game="game-a", class_id=CLASS, updated=OLD, lease=True, count=3):
    prefix = f"engines/{game}/{class_id}/"
    for index in range(count):
        service.bucket.put(prefix + f"{index:032x}.json", b"{}")
    db.collection("engineStates").document(f"{game}__{class_id}").set({
        "game_id": game, "class_id": class_id, "object": prefix + f"{count - 1:032x}.json",
        "generation": 1, "sha256": "0" * 64, "bytes": 2, "updated_at": updated})
    if lease:
        db.collection("engineLeases").document(f"{game}__{class_id}").set(
            {"runtime_id": "r", "class_id": class_id, "fence": 1, "expires_at": NOW})
    return prefix


class GameStateRetentionTests(unittest.TestCase):
    def setUp(self):
        self.service, self.db = build()

    def names(self, prefix):
        return [name for name in self.service.bucket.store if name.startswith(prefix)]

    def test_expired_server_state_deletes_bodies_retired_leftovers_and_pointer(self):
        prefix = put_server_state(self.service, self.db, retired=2, extra=2)
        self.assertEqual(len(self.names(prefix)), 5)
        preview = self.service.preview_retention_deletion(actor(), CLASS)
        result = execute(self.service, preview)
        self.assertEqual(self.names(prefix), [])
        self.assertNotIn(f"serverGameStates/{INSTALL}__{CLASS}", self.db.data)
        self.assertEqual(result["deleted_game_state_counts"]["server_game_states"], 1)
        self.assertEqual(result["deleted_game_state_counts"]["objects"], 5)
        self.assertEqual(result["game_state_held"], [])

    def test_expired_engine_state_deletes_every_checkpoint_pointer_and_lease(self):
        prefix = put_engine_state(self.service, self.db, count=4)
        preview = self.service.preview_retention_deletion(actor(), CLASS)
        result = execute(self.service, preview)
        self.assertEqual(self.names(prefix), [])
        self.assertNotIn(f"engineStates/game-a__{CLASS}", self.db.data)
        self.assertNotIn(f"engineLeases/game-a__{CLASS}", self.db.data)
        counts = result["deleted_game_state_counts"]
        self.assertEqual((counts["engine_game_states"], counts["engine_leases"], counts["objects"]), (1, 1, 4))

    def test_state_saved_after_the_cutoff_is_kept(self):
        server = put_server_state(self.service, self.db, updated=RECENT)
        engine = put_engine_state(self.service, self.db, updated=RECENT)
        preview = self.service.preview_retention_deletion(actor(), CLASS)
        self.assertEqual(preview["expired_server_game_states_count"], 0)
        self.assertEqual(preview["expired_engine_game_states_count"], 0)
        execute(self.service, preview)
        self.assertEqual(len(self.names(server)), 3)
        self.assertEqual(len(self.names(engine)), 3)
        self.assertIn(f"serverGameStates/{INSTALL}__{CLASS}", self.db.data)
        self.assertIn(f"engineStates/game-a__{CLASS}", self.db.data)
        self.assertIn(f"engineLeases/game-a__{CLASS}", self.db.data)

    def test_missing_or_malformed_time_is_kept(self):
        server = put_server_state(self.service, self.db, updated=None)
        self.db.data[f"serverGameStates/{INSTALL}__{CLASS}"].pop("updated_at")
        self.db.collection("engineStates").document(f"game-a__{CLASS}").set(
            {"game_id": "game-a", "class_id": CLASS, "updated_at": "not a time"})
        preview = self.service.preview_retention_deletion(actor(), CLASS)
        self.assertEqual(preview["expired_server_game_states_count"], 0)
        self.assertEqual(preview["expired_engine_game_states_count"], 0)
        execute(self.service, preview)
        self.assertEqual(len(self.names(server)), 3)
        self.assertIn(f"engineStates/game-a__{CLASS}", self.db.data)

    def test_other_class_and_mismatched_documents_are_untouched(self):
        mine = put_server_state(self.service, self.db)
        other_prefix = put_server_state(self.service, self.db, class_id="c2")
        other_engine = put_engine_state(self.service, self.db, class_id="c2")
        # Same class_id value but an id that does not fit: must be left alone and flagged.
        liar = put_server_state(self.service, self.db, install="install-2", doc_id="wrong-id")
        engine_liar = "engines/game-b/" + CLASS + "/"
        self.service.bucket.put(engine_liar + HEX + ".json", b"{}")
        self.db.collection("engineStates").document("game-x__" + CLASS).set(
            {"game_id": "game-b", "class_id": CLASS, "updated_at": OLD})
        # Values that would build a path outside the class folder.
        self.service.bucket.put("server-game-states/install-3/other/" + HEX + ".json", b"{}")
        self.db.collection("serverGameStates").document("../x__" + CLASS).set(
            {"install_id": "../x", "class_id": CLASS, "updated_at": OLD})
        preview = self.service.preview_retention_deletion(actor(), CLASS)
        self.assertEqual(preview["expired_server_game_states_count"], 1)
        self.assertEqual(preview["game_state_needs_review_count"], 3)
        result = execute(self.service, preview)
        self.assertEqual(self.names(mine), [])
        self.assertEqual(len(self.names(other_prefix)), 3)
        self.assertEqual(len(self.names(other_engine)), 3)
        self.assertEqual(len(self.names(liar)), 3)
        self.assertEqual(len(self.names(engine_liar)), 1)
        self.assertEqual(len(self.names("server-game-states/install-3/")), 1)
        for path in ("serverGameStates/install-1__c2", "serverGameStates/wrong-id", "engineStates/game-x__c1",
                     "engineStates/game-a__c2", "engineLeases/game-a__c2", "serverGameStates/../x__c1"):
            self.assertIn(path, self.db.data)
        self.assertEqual({row["id"] for row in result["game_state_needs_review"]},
                         {"wrong-id", "game-x__" + CLASS, "../x__" + CLASS})

    def test_dot_class_id_never_builds_a_prefix(self):
        for bad in ("..", ".", "a..b"):
            self.assertIsNone(__import__("cloud.evaluation_materials", fromlist=["x"])._game_state_scope(
                "engineStates", "g__" + bad, {"game_id": "g", "class_id": bad}, bad))

    def test_failed_object_delete_keeps_documents_then_retry_deletes(self):
        prefix = put_server_state(self.service, self.db, retired=1, extra=1)
        engine = put_engine_state(self.service, self.db)
        failing = sorted(self.names(prefix))[0]
        self.service.bucket.fail_names.add(failing)
        preview = self.service.preview_retention_deletion(actor(), CLASS)
        result = execute(self.service, preview)
        self.assertIn(f"serverGameStates/{INSTALL}__{CLASS}", self.db.data)
        self.assertEqual([row["reason"] for row in result["game_state_held"]], ["object_delete_failed"])
        self.assertEqual(result["deleted_game_state_counts"]["server_game_states"], 0)
        self.assertEqual(self.names(engine), [])  # the other pointer is not blocked
        self.assertNotIn(f"engineStates/game-a__{CLASS}", self.db.data)
        self.service.bucket.fail_names.clear()
        preview = self.service.preview_retention_deletion(actor(), CLASS)
        self.assertEqual(preview["expired_server_game_states_count"], 1)
        result = execute(self.service, preview)
        self.assertEqual(self.names(prefix), [])
        self.assertNotIn(f"serverGameStates/{INSTALL}__{CLASS}", self.db.data)
        self.assertEqual(result["game_state_held"], [])

    def test_preview_counts_and_deletes_nothing(self):
        server = put_server_state(self.service, self.db)
        engine = put_engine_state(self.service, self.db)
        before_docs = dict(self.db.data)
        before_objects = dict(self.service.bucket.store)
        preview = self.service.preview_retention_deletion(actor(), CLASS)
        self.assertEqual(preview["expired_server_game_states_count"], 1)
        self.assertEqual(preview["expired_engine_game_states_count"], 1)
        self.assertEqual(self.db.data, before_docs)
        self.assertEqual(self.service.bucket.store, before_objects)
        self.assertTrue(self.names(server) and self.names(engine))

    def test_preview_hash_changes_when_a_game_state_appears(self):
        first = self.service.preview_retention_deletion(actor(), CLASS)["preview_hash"]
        put_engine_state(self.service, self.db)
        second = self.service.preview_retention_deletion(actor(), CLASS)["preview_hash"]
        self.assertNotEqual(first, second)
        with self.assertRaises(Exception) as caught:
            execute(self.service, {"preview_hash": first})
        self.assertEqual(getattr(caught.exception, "code", None), "PREVIEW_MISMATCH")

    def test_state_saved_between_preview_and_delete_is_kept(self):
        prefix = put_server_state(self.service, self.db)
        expired = _expired_game_states(self.db, CLASS, (NOW - timedelta(days=30)).isoformat())
        self.db.data[f"serverGameStates/{INSTALL}__{CLASS}"]["updated_at"] = RECENT
        purged, objects, held = self.service._purge_expired_game_states(
            CLASS, (NOW - timedelta(days=30)).isoformat(), expired)
        self.assertEqual((objects, purged["serverGameStates"]), (0, []))
        self.assertEqual([row["reason"] for row in held], ["changed_since_preview"])
        self.assertEqual(len(self.names(prefix)), 3)

    def test_log_has_counts_and_no_state_content(self):
        put_server_state(self.service, self.db)
        put_engine_state(self.service, self.db)
        result = execute(self.service, self.service.preview_retention_deletion(actor(), CLASS))
        log = self.db.data["retentionDeletionLogs/" + result["log_id"]]
        counts = log["deleted_counts"]["game_states"]
        self.assertEqual(counts["server_game_states"], 1)
        self.assertEqual(counts["engine_game_states"], 1)
        self.assertEqual(counts["objects"], 6)
        text = json.dumps(log, default=str)
        self.assertNotIn("synthetic name", text)
        self.assertNotIn("student", text)
        # The protected backup keeps ids and prefixes only, never the bodies.
        backup = self.service._retention_backup.store[result["pre_deletion_backup"]][0].decode("utf-8")
        self.assertNotIn("synthetic name", backup)
        self.assertIn("server-game-states/install-1/c1/", backup)

    def test_other_targets_unchanged_without_game_states(self):
        preview = self.service.preview_retention_deletion(actor(), CLASS)
        self.assertEqual(preview["expired_server_game_states_count"], 0)
        result = execute(self.service, preview)
        self.assertEqual(result["status"], "executed")
        self.assertEqual(result["deleted_game_state_counts"]["objects"], 0)


if __name__ == "__main__":
    unittest.main()
