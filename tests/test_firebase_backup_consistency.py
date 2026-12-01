"""Offline adversarial tests for pinned snapshots and engine object backups."""
import copy
from datetime import datetime, timedelta, timezone
import json
import unittest
from unittest import mock

import test_firebase_backup as F
from cloud import backup_manifest as M
from cloud import backup_scope as S
from cloud.backup_service import BackupService
from cloud.backup_snapshot import SnapshotReader, epoch_string
from cloud.identity import IdentityError


class CollectionInventoryTests(unittest.TestCase):
    def test_actual_source_literals_are_classified(self):
        actual = S.source_collection_literals()
        # GAME-V15: engine_bridge.py (the only source literal of the engine collections) was removed,
        # but old engine data stays in the project: backup and retention must keep classifying it.
        self.assertNotIn("engineStates", actual)
        self.assertLessEqual({"engineStates", "engineLeases", "engineSessions", "engineEntryTokens"},
                             S.classified_collections())
        self.assertIn("serverGameStates", actual)
        self.assertTrue(S.validate_coverage(actual))
        self.assertTrue(actual <= S.classified_collections())

    def test_new_literal_fails_until_explicitly_classified(self):
        source = "db.collection('unreviewedStudentData').document('x')"
        with self.assertRaises(S.ScopeError) as raised:
            S.validate_coverage(S.source_collection_literals() | S.collection_literals(source))
        self.assertEqual(raised.exception.code, "SCOPE_OMISSION")
        self.assertTrue(S.validate_coverage(S.collection_literals("db.collection('engineSessions')")))


class SnapshotSDKTests(unittest.TestCase):
    def setUp(self):
        try:
            from google.auth.credentials import AnonymousCredentials
            from google.cloud import firestore_v1
            from google.cloud.firestore_v1 import _helpers, types
        except ImportError:
            self.skipTest("Firestore SDK not installed")
        self.types = types
        self.helpers = _helpers
        self.db = firestore_v1.Client(project="demo-think-grow", credentials=AnonymousCredentials())
        self.rpc = mock.Mock()
        self.db._firestore_api_internal = self.rpc  # No transport/channel or network is created.
        self.epoch = (datetime.now(timezone.utc) - timedelta(seconds=5)).strftime("%Y-%m-%dT%H:%M:%S") + ".123456789Z"
        self.reader = SnapshotReader(self.db, self.epoch)

    def test_actual_sdk_runquery_and_batchget_keep_same_nanosecond_epoch(self):
        name = self.db.collection("classes").document("c1")._document_path
        document = self.types.Document(name=name, fields=self.helpers.encode_dict({"owner_id": "t1"}))
        self.rpc.run_query.return_value = iter([
            self.types.RunQueryResponse(document=document, read_time=self.reader.read_time)])
        self.rpc.batch_get_documents.return_value = iter([
            self.types.BatchGetDocumentsResponse(found=document, read_time=self.reader.read_time),
            self.types.BatchGetDocumentsResponse(missing=self.db.collection("classes").document("absent")._document_path,
                                                read_time=self.reader.read_time)])
        rows = self.reader.query("classes", "owner_id", "in", ["t1"])
        self.assertEqual(rows[0].to_dict(), {"owner_id": "t1"})
        found, missing = self.reader.get_all("classes", ["c1", "absent"])
        self.assertTrue(found.exists)
        self.assertFalse(missing.exists)
        for method in (self.rpc.run_query, self.rpc.batch_get_documents):
            request = method.call_args.kwargs["request"]
            self.assertEqual(epoch_string(request["read_time"]), self.epoch)
            self.assertEqual(request["read_time"].nanosecond, 123456789)
            self.assertNotIn("transaction", request)

    def test_actual_sdk_rpc_failure_never_falls_back_live(self):
        self.rpc.run_query.side_effect = RuntimeError("read_time rejected")
        self.rpc.batch_get_documents.side_effect = RuntimeError("expired snapshot")
        with mock.patch("google.cloud.firestore_v1.query.Query.stream") as live_query, \
                mock.patch.object(self.db, "get_all") as live_get:
            for operation in (lambda: self.reader.query("classes", "owner_id", "in", ["t1"]),
                              lambda: self.reader.get_all("classes", ["c1"])):
                with self.assertRaises(IdentityError) as raised:
                    operation()
                self.assertEqual(raised.exception.code, "BACKUP_SNAPSHOT_READ_FAILED")
            live_query.assert_not_called()
            live_get.assert_not_called()

    def test_actual_storage_sdk_selects_generation_and_raw_bytes(self):
        from google.auth.credentials import AnonymousCredentials
        from google.cloud import storage
        from google.cloud.storage import Blob
        client = storage.Client(project="demo-think-grow", credentials=AnonymousCredentials())
        bucket = client.bucket("demo-think-grow-checkpoints")
        raw = b'{"state":42}'
        checkpoint = {"object": "engines/quiz/c1/" + "a" * 32 + ".json", "generation": "234",
                      "bytes": len(raw), "sha256": M.sha256_hex(raw)}

        def reload(blob):
            blob._properties.update(size=str(len(raw)), generation="234")

        with mock.patch.object(bucket, "blob", wraps=bucket.blob) as factory, \
                mock.patch.object(Blob, "reload", autospec=True, side_effect=reload), \
                mock.patch.object(Blob, "download_as_bytes", autospec=True, return_value=raw) as download:
            self.assertEqual(BackupService._read_engine_checkpoint(bucket, checkpoint), raw)
            factory.assert_called_once_with(checkpoint["object"], generation=234)
            self.assertEqual(download.call_args.args[0].generation, 234)
            self.assertEqual(download.call_args.kwargs, {"if_generation_match": 234, "raw_download": True})


class BackupConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.service, self.db, self.backup, self.media = F.build_service()
        F.seed(self.db, self.media)
        self.actor = {"id": "t1", "role": "teacher"}
        self.service.save_policy(self.actor, dict(F.FULL_POLICY))

    def complete(self, key="adversarial"):
        result = self.service.create_backup(self.actor, {"idempotency_key": key, "deadline_seconds": 55})
        self.assertEqual(result["status"], "complete", result)
        run = self.db.collection("backupRuns").document(result["run_id"]).get().to_dict()
        return result["run_id"], self.service._load_manifest(run)

    def seed_engine(self, raw=b'{"score":7,"players":["s1"]}', class_id="c1"):
        ident = "quiz__" + class_id
        path = "engines/quiz/" + class_id + "/" + "a" * 32 + ".json"
        self.media.put(path, raw)
        row = {"game_id": "quiz", "class_id": class_id, "object": path,
               "generation": self.media.blob(path).generation, "bytes": len(raw),
               "sha256": M.sha256_hex(raw), "updated_at": F.NOW}
        self.db.collection("engineStates").document(ident).set(row)
        return ident, row, raw

    def records(self, manifest):
        records = {}
        for entry in manifest["fragments"]:
            fragment = json.loads(self.backup.store[entry["object"]][0])
            records.setdefault(fragment["collection"], {}).update({r["id"]: r["data"] for r in fragment["records"]})
        return records

    def test_engine_bytes_and_rehearsal_object_binding(self):
        ident, row, raw = self.seed_engine()
        operational_before = copy.deepcopy(self.db.data)
        run_id, manifest = self.complete()
        engine = next(entry for entry in manifest["media"] if entry["collection"] == "engineStates")
        self.assertEqual(self.backup.store[engine["object"]][0], raw)
        self.assertEqual(engine["source_object"], row["object"])
        self.assertEqual(engine["source_generation"], str(row["generation"]))
        self.assertIn("engineStates", manifest["scope"]["runtime_collections"])
        excluded = {entry["collection"] for entry in manifest["scope"]["excluded"]}
        self.assertNotIn("engineStates", excluded)
        self.assertTrue({"engineLeases", "engineSessions", "engineEntryTokens"} <= excluded)

        report = self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "engine_drill",
                                                           "cleanup": False})
        self.assertTrue(report["verified"])
        restored = self.db.collection("reh_engine_drill__engineStates").document(ident).get().to_dict()
        self.assertEqual(restored["object"], "rehearsal/engine_drill/engineStates/" + ident)
        blob = self.media.blob(restored["object"])
        self.assertEqual(blob.download_as_bytes(if_generation_match=restored["generation"]), raw)
        self.assertEqual(restored["sha256"], M.sha256_hex(raw))
        for path, original in operational_before.items():
            self.assertEqual(self.db.data[path], original)

    def test_engine_rehearsal_default_cleans_exact_created_objects(self):
        _, row, raw = self.seed_engine()
        run_id, _ = self.complete()
        report = self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "engine_clean"})
        self.assertTrue(report["cleanup"]["verified"], report)
        self.assertEqual(report["cleanup"]["media_deleted"], 3)
        self.assertEqual(self.media.blob(row["object"]).download_as_bytes(), raw)
        self.assertFalse(any(path.startswith("rehearsal/engine_clean/") for path in self.media.store))

    def test_engine_uses_pinned_generation_when_latest_object_changes(self):
        ident, row, raw = self.seed_engine()
        original = self.service._advance_media

        def replace_then_copy(*args):
            self.media.put(row["object"], b'{"score":999}')
            return original(*args)

        self.service._advance_media = replace_then_copy
        _, manifest = self.complete()
        entry = next(e for e in manifest["media"] if e["collection"] == "engineStates")
        self.assertEqual(entry["id"], ident)
        self.assertEqual(entry["source_generation"], str(row["generation"]))
        self.assertEqual(self.backup.store[entry["object"]][0], raw)

    def test_engine_missing_generation_fails_closed(self):
        _, row, _ = self.seed_engine()
        self.media.history.pop((row["object"], row["generation"]))
        with self.assertRaises(IdentityError) as raised:
            self.complete()
        self.assertEqual(raised.exception.code, "BACKUP_ENGINE_STATE_UNAVAILABLE")
        run = next(value for path, value in self.db.data.items() if path.startswith("backupRuns/"))
        self.assertEqual(run["status"], "failed")
        self.assertIsNone(run["manifest_object"])

    def test_engine_hash_or_size_mismatch_fails_closed(self):
        ident, row, raw = self.seed_engine()
        for field, value in (("sha256", "0" * 64), ("bytes", len(raw) + 1)):
            with self.subTest(field=field):
                self.db.collection("engineStates").document(ident).set({**row, field: value})
                with self.assertRaises(IdentityError) as raised:
                    self.complete(key=field)
                self.assertEqual(raised.exception.code, "BACKUP_ENGINE_STATE_UNAVAILABLE")

    def test_engine_foreign_object_binding_is_rejected_before_read(self):
        ident, row, _ = self.seed_engine()
        self.db.collection("engineStates").document(ident).set({**row, "object": "engines/quiz/c2/" + "a" * 32 + ".json"})
        with self.assertRaises(IdentityError) as raised:
            self.complete()
        self.assertEqual(raised.exception.code, "BACKUP_ENGINE_STATE_INVALID")

    def test_engine_failed_backup_readback_never_completes(self):
        self.seed_engine()
        original = F.FakeBlob.download_as_bytes

        def corrupt_backup(blob, **kwargs):
            if "/media/engineStates/" in blob.name:
                return b"corrupt backup bytes"
            return original(blob, **kwargs)

        with mock.patch.object(F.FakeBlob, "download_as_bytes", corrupt_backup), self.assertRaises(IdentityError) as raised:
            self.complete()
        self.assertEqual(raised.exception.code, "BACKUP_VERIFICATION_FAILED")
        self.assertFalse(any(value.get("status") == "complete" for path, value in self.db.data.items()
                             if path.startswith("backupRuns/")))

    def test_engine_checkpoint_above_regular_media_limit_is_supported(self):
        raw = b" " * M.MAX_MEDIA_OBJECT_BYTES + b'{"score":7}'
        _, _, _ = self.seed_engine(raw)
        _, manifest = self.complete()
        self.assertTrue(M.validate_manifest(manifest))
        self.assertEqual(next(e["bytes"] for e in manifest["media"] if e["collection"] == "engineStates"), len(raw))

    def test_foreign_engine_state_and_credentials_are_excluded(self):
        self.seed_engine(class_id="c2")
        for collection in ("engineLeases", "engineSessions", "engineEntryTokens"):
            self.db.collection(collection).document("ephemeral").set({"class_id": "c1", "secret": "never-copy"})
        _, manifest = self.complete()
        self.assertFalse(any(e["collection"].startswith("engine") for e in manifest["media"]))
        self.assertFalse(any("never-copy" in json.dumps(rows) for rows in self.records(manifest).values()))

    def test_engine_manifest_without_bytes_or_duplicate_bytes_rejected(self):
        self.seed_engine()
        _, manifest = self.complete()
        bad = copy.deepcopy(manifest)
        engine = next(e for e in bad["media"] if e["collection"] == "engineStates")
        bad["media"].remove(engine)
        with self.assertRaises(M.ManifestError):
            M.validate_manifest(bad)
        bad = copy.deepcopy(manifest)
        bad["media"].append(engine)
        with self.assertRaises(M.ManifestError):
            M.validate_manifest(bad)
        bad = copy.deepcopy(manifest)
        next(e for e in bad["media"] if e["collection"] == "engineStates")["source_generation"] = "999999"
        self.assertFalse(self.service._boundary_ok(bad, self.records(manifest)))

    def test_live_mutation_between_plan_and_fragments_keeps_one_epoch(self):
        original = self.service._advance_documents
        seen_epochs = []

        def mutate_then_read(ref, run, plan, start, deadline):
            seen_epochs.append(plan["epoch"])
            self.db.collection("answers").document("ans1").update({"text": "AFTER SNAPSHOT"})
            self.db.collection("assignments").document("a-new").set({"class_id": "c1"})
            return original(ref, run, plan, start, deadline)

        self.service._advance_documents = mutate_then_read
        _, manifest = self.complete()
        records = self.records(manifest)
        self.assertNotIn("text", records["answers"]["ans1"])
        self.assertNotIn("a-new", records["assignments"])
        self.assertEqual(manifest["consistency"]["epoch"], seen_epochs[0])

    def test_new_service_resume_reuses_epoch_after_live_mutation(self):
        self.service._advance_documents = lambda *args: False
        first = self.service.create_backup(self.actor, {"idempotency_key": "resume-fixed"})
        run_ref = self.db.collection("backupRuns").document(first["run_id"])
        epoch = run_ref.get().to_dict()["consistency"]["epoch"]
        self.db.collection("answers").document("ans1").update({"text": "AFTER PAUSE"})
        service = BackupService(self.service.identity)
        service._backup_bucket = lambda: self.backup
        service._media_bucket = lambda: self.media
        second = service.create_backup(self.actor, {"run_id": first["run_id"], "deadline_seconds": 55})
        self.assertEqual(second["status"], "complete")
        manifest = service._load_manifest(run_ref.get().to_dict())
        self.assertEqual(manifest["consistency"]["epoch"], epoch)
        self.assertNotIn("text", self.records(manifest)["answers"]["ans1"])

    def test_expired_snapshot_and_transferred_class_cannot_resume(self):
        self.service._advance_documents = lambda *args: False
        result = self.service.create_backup(self.actor, {"idempotency_key": "expired"})
        ref = self.db.collection("backupRuns").document(result["run_id"])
        ref.update({"consistency": {"mode": "firestore_read_time",
                                   "epoch": epoch_string(datetime.now(timezone.utc) - timedelta(hours=2)), "touched": []}})
        with self.assertRaises(IdentityError) as raised:
            self.service.create_backup(self.actor, {"run_id": result["run_id"]})
        self.assertEqual(raised.exception.code, "BACKUP_SNAPSHOT_EXPIRED")
        result = self.service.create_backup(self.actor, {"idempotency_key": "transfer"})
        self.db.collection("classes").document("c1").update({"owner_id": "t2"})
        with self.assertRaises(IdentityError) as raised:
            self.service.create_backup(self.actor, {"run_id": result["run_id"]})
        self.assertEqual(raised.exception.code, "BACKUP_ACCESS_CHANGED")

    def test_unrecognized_reader_never_reads_live(self):
        with self.assertRaises(IdentityError) as raised:
            SnapshotReader(object(), epoch_string(datetime.now(timezone.utc)))
        self.assertEqual(raised.exception.code, "BACKUP_SNAPSHOT_UNAVAILABLE")

    def test_concurrent_foreign_document_create_survives_failed_rehearsal(self):
        run_id, _ = self.complete()
        original = F.FakeDocRef.create

        def collision(ref, data):
            if ref.path == "reh_collision__students/s1":
                ref.set({"foreign": True})
            return original(ref, data)

        with mock.patch.object(F.FakeDocRef, "create", collision), self.assertRaises(F.FakePrecondition):
            self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "collision"})
        self.assertEqual(self.db.data["reh_collision__students/s1"], {"foreign": True})
        self.assertIn("backupRehearsals/collision", self.db.data)
        self.assertNotIn("reh_collision__teachers/t1", self.db.data)

    def test_cleanup_preserves_modified_document_and_replaced_media(self):
        self.seed_engine()
        run_id, _ = self.complete()
        original = self.service._cleanup_rehearsal
        replacement_path = "rehearsal/concurrent/engineStates/quiz__c1"

        def replace_then_cleanup(namespace, collections, paths, marker, **kwargs):
            self.db.collection("reh_concurrent__teachers").document("t1").set({"foreign": True})
            self.media.put(replacement_path, b"foreign replacement")
            return original(namespace, collections, paths, marker, **kwargs)

        self.service._cleanup_rehearsal = replace_then_cleanup
        report = self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "concurrent"})
        self.assertFalse(report["cleanup"]["verified"])
        self.assertFalse(report["cleanup"]["marker_removed"])
        self.assertEqual(self.db.data["reh_concurrent__teachers/t1"], {"foreign": True})
        self.assertEqual(self.media.blob(replacement_path).download_as_bytes(), b"foreign replacement")

    def test_preexisting_engine_media_survives_create_collision(self):
        self.seed_engine()
        run_id, _ = self.complete()
        path = "rehearsal/occupied/engineStates/quiz__c1"
        self.media.put(path, b"preexisting foreign bytes")
        with self.assertRaises(F.FakePrecondition):
            self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "occupied"})
        self.assertEqual(self.media.blob(path).download_as_bytes(), b"preexisting foreign bytes")
        self.assertIn("backupRehearsals/occupied", self.db.data)
        self.assertFalse(any(p.startswith("reh_occupied__") for p in self.db.data))

    def test_retention_lock_guard_remains_required_outside_emulator(self):
        service = BackupService(self.service.identity)
        service.settings.mode = "production"
        service._backup_bucket_name = lambda: "private-backup"
        bucket = mock.Mock(retention_policy_locked=False, retention_period=30,
                           retention_policy_effective_time=datetime.now(timezone.utc) - timedelta(days=1))
        service._bucket_object = lambda name: bucket
        with self.assertRaises(IdentityError) as raised:
            service._backup_bucket()
        self.assertEqual(raised.exception.code, "BACKUP_BUCKET_NOT_LOCKED")

    def test_failed_media_readback_is_still_cleaned(self):
        run_id, _ = self.complete()
        original = F.FakeBlob.download_as_bytes

        def corrupt_readback(blob, **kwargs):
            if blob.name.startswith("rehearsal/readback/"):
                return b"wrong"
            return original(blob, **kwargs)

        with mock.patch.object(F.FakeBlob, "download_as_bytes", corrupt_readback), self.assertRaises(IdentityError):
            self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "readback"})
        self.assertFalse(any(path.startswith("rehearsal/readback/") for path in self.media.store))
        self.assertNotIn("backupRehearsals/readback", self.db.data)


class ServerGameStateBackupTests(unittest.TestCase):
    """serverGameStates pointers and bodies get the same backup treatment as engineStates."""

    def setUp(self):
        self.service, self.db, self.backup, self.media = F.build_service()
        F.seed(self.db, self.media)
        self.actor = {"id": "t1", "role": "teacher"}
        self.service.save_policy(self.actor, dict(F.FULL_POLICY))

    def complete(self, key="sgs"):
        result = self.service.create_backup(self.actor, {"idempotency_key": key, "deadline_seconds": 55})
        self.assertEqual(result["status"], "complete", result)
        run = self.db.collection("backupRuns").document(result["run_id"]).get().to_dict()
        return result["run_id"], self.service._load_manifest(run)

    def seed_state(self, raw=b'{"lesson":"EduWorld map","players":["s1"]}', class_id="c1", install="inst1", owner="t1"):
        ident = install + "__" + class_id
        path = f"server-game-states/{install}/{class_id}/" + "b" * 32 + ".json"
        self.media.put(path, raw)
        row = {"install_id": install, "class_id": class_id, "owner_id": owner, "game_id": "eduworld",
               "object": path, "generation": self.media.blob(path).generation, "bytes": len(raw),
               "sha256": M.sha256_hex(raw), "boot_id": "boot-old-1", "rev": 4, "fence": 3, "digest": None,
               "updated_at": F.NOW}
        self.db.collection("serverGameStates").document(ident).set(row)
        return ident, row, raw

    def records(self, manifest):
        records = {}
        for entry in manifest["fragments"]:
            fragment = json.loads(self.backup.store[entry["object"]][0])
            records.setdefault(fragment["collection"], {}).update({r["id"]: r["data"] for r in fragment["records"]})
        return records

    def test_document_and_body_are_backed_up_with_pinned_generation_and_hash(self):
        ident, row, raw = self.seed_state()
        operational_before = copy.deepcopy(self.db.data)
        run_id, manifest = self.complete()
        entry = next(e for e in manifest["media"] if e["collection"] == "serverGameStates")
        self.assertEqual(entry["id"], ident)
        self.assertEqual(self.backup.store[entry["object"]][0], raw)
        self.assertEqual(entry["sha256"], row["sha256"])
        self.assertEqual(entry["source_object"], row["object"])
        self.assertEqual(entry["source_generation"], str(row["generation"]))
        self.assertIn(ident, self.records(manifest)["serverGameStates"])
        self.assertIn("serverGameStates", manifest["scope"]["runtime_collections"])
        self.assertTrue(M.validate_manifest(manifest))
        # Rehearsal restore writes only an isolated namespace and re-pins the document to the new object.
        report = self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "sgs_drill",
                                                           "cleanup": False})
        self.assertTrue(report["verified"], report)
        restored = self.db.collection("reh_sgs_drill__serverGameStates").document(ident).get().to_dict()
        self.assertEqual(restored["object"], "rehearsal/sgs_drill/serverGameStates/" + ident)
        self.assertEqual(self.media.blob(restored["object"]).download_as_bytes(
            if_generation_match=restored["generation"]), raw)
        for path, original in operational_before.items():
            self.assertEqual(self.db.data[path], original)

    def test_pointer_without_body_is_backed_up_as_a_document_only(self):
        ident = "inst1__c1"
        self.db.collection("serverGameStates").document(ident).set(
            {"install_id": "inst1", "class_id": "c1", "owner_id": "t1", "game_id": "eduworld", "object": None,
             "generation": None, "sha256": None, "bytes": 0, "digest": None, "boot_id": "boot-old-1",
             "rev": -1, "fence": 1, "updated_at": F.NOW})
        run_id, manifest = self.complete()
        self.assertFalse(any(e["collection"] == "serverGameStates" for e in manifest["media"]))
        self.assertIn(ident, self.records(manifest)["serverGameStates"])
        self.assertEqual(manifest["scope"]["bodyless_state_documents"], {"serverGameStates": [ident]})
        self.assertTrue(M.validate_manifest(manifest))
        self.assertTrue(self.service._boundary_ok(manifest, self.records(manifest)))
        report = self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "sgs_nobody"})
        self.assertTrue(report["verified"], report)
        # An undeclared bodyless document, or a declared one that has a body, fails the boundary check.
        bad = copy.deepcopy(manifest)
        bad["scope"]["bodyless_state_documents"] = {}
        self.assertFalse(self.service._boundary_ok(bad, self.records(manifest)))
        with self.assertRaises(M.ManifestError):
            M.validate_manifest(bad)

    def test_pointer_outside_its_own_prefix_is_rejected_before_read(self):
        ident, row, _ = self.seed_state()
        for bad in ("server-game-states/inst1/c2/" + "b" * 32 + ".json",
                    "server-game-states/inst2/c1/" + "b" * 32 + ".json",
                    "engines/quiz/c1/" + "b" * 32 + ".json",
                    "server-game-states/inst1/c1/../c2/" + "b" * 32 + ".json"):
            with self.subTest(path=bad):
                self.db.collection("serverGameStates").document(ident).set({**row, "object": bad})
                with self.assertRaises(IdentityError) as raised:
                    self.complete(key="bad" + str(abs(hash(bad))))
                self.assertEqual(raised.exception.code, "BACKUP_SERVER_GAME_STATE_INVALID")

    def test_hash_size_or_missing_generation_fails_closed(self):
        ident, row, raw = self.seed_state()
        for field, value in (("sha256", "0" * 64), ("bytes", len(raw) + 1)):
            with self.subTest(field=field):
                self.db.collection("serverGameStates").document(ident).set({**row, field: value})
                with self.assertRaises(IdentityError) as raised:
                    self.complete(key=field)
                self.assertEqual(raised.exception.code, "BACKUP_SERVER_GAME_STATE_UNAVAILABLE")
        self.db.collection("serverGameStates").document(ident).set(row)
        self.media.history.pop((row["object"], row["generation"]))
        with self.assertRaises(IdentityError) as raised:
            self.complete(key="gone")
        self.assertEqual(raised.exception.code, "BACKUP_SERVER_GAME_STATE_UNAVAILABLE")
        run = next(value for path, value in self.db.data.items() if path.startswith("backupRuns/"))
        self.assertEqual(run["status"], "failed")

    def test_uses_pinned_generation_when_latest_object_changes(self):
        ident, row, raw = self.seed_state()
        original = self.service._advance_media

        def replace_then_copy(*args):
            self.media.put(row["object"], b'{"changed":true}')
            return original(*args)

        self.service._advance_media = replace_then_copy
        _, manifest = self.complete()
        entry = next(e for e in manifest["media"] if e["collection"] == "serverGameStates")
        self.assertEqual(entry["source_generation"], str(row["generation"]))
        self.assertEqual(self.backup.store[entry["object"]][0], raw)

    def test_other_class_and_other_teacher_states_are_not_mixed_in(self):
        self.seed_state(class_id="c2", owner="t2")
        self.seed_state(class_id="c1", install="inst2")
        _, manifest = self.complete()
        ids = [e["id"] for e in manifest["media"] if e["collection"] == "serverGameStates"]
        self.assertEqual(ids, ["inst2__c1"])
        self.assertEqual(set(self.records(manifest)["serverGameStates"]), {"inst2__c1"})

    def test_manifest_requires_body_bytes_and_binding(self):
        self.seed_state()
        _, manifest = self.complete()
        bad = copy.deepcopy(manifest)
        bad["media"] = [e for e in bad["media"] if e["collection"] != "serverGameStates"]
        with self.assertRaises(M.ManifestError):
            M.validate_manifest(bad)
        bad = copy.deepcopy(manifest)
        next(e for e in bad["media"] if e["collection"] == "serverGameStates")["source_generation"] = "999999"
        self.assertFalse(self.service._boundary_ok(bad, self.records(manifest)))
        bad = copy.deepcopy(manifest)
        next(e for e in bad["media"] if e["collection"] == "serverGameStates")["source_object"] = "engines/x"
        with self.assertRaises(M.ManifestError):
            M.validate_manifest(bad)

    def test_engine_states_are_never_activated_and_server_states_use_their_own_path(self):
        from cloud.backup_service import RESTORE_COLLECTIONS, RESTORE_STATE_COLLECTIONS
        self.assertNotIn("serverGameStates", RESTORE_COLLECTIONS)  # never the generic document loop
        self.assertNotIn("engineStates", RESTORE_COLLECTIONS)
        self.assertEqual(RESTORE_STATE_COLLECTIONS, frozenset({"serverGameStates"}))

    def test_source_validator_boundaries(self):
        good = {"install_id": "inst1", "class_id": "c1", "object": "server-game-states/inst1/c1/" + "a" * 32 + ".json",
                "generation": 5, "sha256": "a" * 64, "bytes": 0}
        self.assertEqual(S.server_game_state_source("inst1__c1", good)["generation"], "5")
        for change in ({"generation": 0}, {"generation": True}, {"sha256": "A" * 64}, {"bytes": -1},
                       {"bytes": True}, {"object": "server-game-states/inst1/c1/" + "a" * 31 + ".json"}):
            with self.subTest(change=change), self.assertRaises(S.ScopeError):
                S.server_game_state_source("inst1__c1", {**good, **change})
        with self.assertRaises(S.ScopeError):
            S.server_game_state_source("inst1__c2", good)
        with self.assertRaises(S.ScopeError):  # no body but leftover binding fields
            S.server_game_state_source("inst1__c1", {**good, "object": None})
        self.assertIsNone(S.server_game_state_source("inst1__c1", {**good, "object": None, "generation": None,
                                                                   "sha256": None, "bytes": 0}))


class ServerGameStateRestoreTests(unittest.TestCase):
    """GAME-V3c: the confirmed active restore recreates missing serverGameStates (create-only)."""

    BODY = b'{"lesson":"EduWorld map","players":["s1"]}'

    def setUp(self):
        self.service, self.db, self.backup, self.media = F.build_service()
        F.seed(self.db, self.media)
        self.actor = {"id": "t1", "role": "teacher"}
        self.service.save_policy(self.actor, dict(F.FULL_POLICY))
        self.counter = 0

    def seed_state(self, raw=None, class_id="c1", install="inst1", owner="t1", body=True, rev=4, fence=3):
        raw = self.BODY if raw is None else raw
        ident = install + "__" + class_id
        row = {"install_id": install, "class_id": class_id, "owner_id": owner, "game_id": "eduworld",
               "object": None, "generation": None, "sha256": None, "bytes": 0, "boot_id": "boot-old-1",
               "rev": rev, "fence": fence, "digest": None, "updated_at": F.NOW, "retired_objects": [{"object": "x", "at": 1}]}
        if body:
            path = f"server-game-states/{install}/{class_id}/" + ("b" if install == "inst1" else "c") * 32 + ".json"
            self.media.put(path, raw)
            row.update({"object": path, "generation": self.media.blob(path).generation, "bytes": len(raw),
                        "sha256": M.sha256_hex(raw)})
        self.db.collection("serverGameStates").document(ident).set(row)
        return ident, row

    def complete(self):
        self.counter += 1
        result = self.service.create_backup(self.actor, {"idempotency_key": f"sgr{self.counter}", "deadline_seconds": 55})
        self.assertEqual(result["status"], "complete", result)
        return result["run_id"]

    def lose(self, ident, row):
        """Simulate losing the live pointer and its body."""
        self.db.collection("serverGameStates").document(ident).delete()
        if row.get("object"):
            self.media.blob(row["object"]).delete()

    def preview(self, run_id):
        plan = self.service.restore_preview(self.actor, {"run_id": run_id, "verify_hashes": True})["restore_plan"]
        self.assertFalse(plan["blocked"], plan)
        return plan

    def restore(self, run_id, plan):
        return self.service.restore_missing(self.actor, {
            "run_id": run_id, "confirm_run_id": run_id, "plan_sha256": plan["plan_sha256"],
            "operation_id": f"{self.counter:032x}"})

    def state_service(self):
        from cloud.server_game_state import ServerGameStateService
        return ServerGameStateService(self.db, self.media, secret_provider=lambda: "synthetic-state-secret-32-bytes!!",
                                      enabled_provider=lambda: True,
                                      run_transaction=lambda fn: fn(F.FakeTransaction(self.db)))

    def pointer(self, ident):
        return self.db.collection("serverGameStates").document(ident).get().to_dict()

    def state_objects(self):
        return sorted(path for path in self.media.store if path.startswith("server-game-states/"))

    def test_missing_pointer_and_body_are_recreated_and_game_loads_them(self):
        from cloud.server_game_state import issue_state_token
        ident, row = self.seed_state()
        run_id = self.complete()
        self.lose(ident, row)
        plan = self.preview(run_id)
        self.assertEqual(plan["server_game_states"], {"missing": 1, "bodies": 1, "bytes": len(self.BODY),
                                                      "existing": 0, "skipped": 0})
        self.assertEqual(plan["documents"]["by_collection"]["serverGameStates"],
                         {"missing": 1, "identical": 0, "conflict": 0, "excluded": 0, "existing": 0})
        result = self.restore(run_id, plan)
        self.assertEqual(result["status"], "complete", result)
        self.assertEqual(result["restored_server_game_states"], 1)
        self.assertEqual(result["failed_server_game_states"], [])
        self.assertNotIn("serverGameStates", result["skipped_protected_collections"])
        restored = self.pointer(ident)
        self.assertRegex(restored["object"], r"^server-game-states/inst1/c1/[0-9a-f]{32}\.json$")
        self.assertNotEqual(restored["object"], row["object"])  # a new object, never the old path
        self.assertEqual(self.state_objects(), [restored["object"]])
        self.assertEqual(self.media.blob(restored["object"]).download_as_bytes(
            if_generation_match=restored["generation"]), self.BODY)
        self.assertEqual(restored["sha256"], M.sha256_hex(self.BODY))
        self.assertEqual(restored["bytes"], len(self.BODY))
        self.assertIsNone(restored["boot_id"])
        self.assertEqual(restored["rev"], -1)
        self.assertEqual(restored["retired_objects"], [])
        self.assertEqual(restored["fence"], 3)
        self.assertEqual((restored["owner_id"], restored["game_id"], restored["install_id"], restored["class_id"]),
                         ("t1", "eduworld", "inst1", "c1"))
        operation = next(iter(self.db.collection("backupRestoreOperations").stream())).to_dict()
        self.assertEqual(operation["restored_server_game_states"], 1)
        self.assertFalse(self.db.collection("backupRestoreLocks").document("t1").get().exists)
        # A fresh game instance receives the backed-up state, then saves normally.
        service = self.state_service()
        issued = issue_state_token("synthetic-state-secret-32-bytes!!", install_id="inst1", class_id="c1",
                                   owner_id="t1", game_id="eduworld")
        base = {"key": issued["key"], "token": issued["token"], "boot_id": "boot-new-0001"}
        loaded = service.state_load(base)
        self.assertEqual(loaded["state"], json.loads(self.BODY))
        self.assertEqual(loaded["fence"], 4)
        saved = service.state_save({**base, "rev": 0, "state": {"lesson": "next"}})
        self.assertTrue(saved["saved"])
        self.assertEqual(service.state_load({**base, "boot_id": "boot-new-0002"})["state"], {"lesson": "next"})

    def test_existing_pointer_is_never_touched_with_or_without_a_body(self):
        first, first_row = self.seed_state()
        second, _ = self.seed_state(install="inst2", body=False)
        run_id = self.complete()
        # The game moved on after the backup: newer body, newer rev; the other pointer has no body.
        newer = b'{"lesson":"newer"}'
        newer_path = "server-game-states/inst1/c1/" + "d" * 32 + ".json"
        self.media.put(newer_path, newer)
        self.db.collection("serverGameStates").document(first).update(
            {"object": newer_path, "generation": self.media.blob(newer_path).generation, "sha256": M.sha256_hex(newer),
             "bytes": len(newer), "rev": 9})
        self.db.collection("serverGameStates").document(second).update({"rev": 2, "boot_id": "live-boot"})
        before_db, before_media = copy.deepcopy(self.db.data), dict(self.media.store)
        plan = self.preview(run_id)  # differing existing pointers are NOT a conflict
        self.assertEqual(plan["server_game_states"]["existing"], 2)
        self.assertEqual(plan["server_game_states"]["missing"], 0)
        result = self.restore(run_id, plan)
        self.assertEqual(result["status"], "nothing_missing")
        self.assertEqual({k: v for k, v in self.db.data.items() if k.startswith("serverGameStates/")},
                         {k: v for k, v in before_db.items() if k.startswith("serverGameStates/")})
        self.assertEqual(self.media.store, before_media)

    def test_hash_mismatch_fails_closed_before_any_write(self):
        ident, row = self.seed_state()
        run_id = self.complete()
        self.lose(ident, row)
        entry = next(e for e in self.service._load_manifest(
            next(v for k, v in self.db.data.items() if k.startswith("backupRuns/")))["media"]
                     if e["collection"] == "serverGameStates")
        self.backup.store[entry["object"]] = (b'{"tampered":true}!', "1")
        preview = self.service.restore_preview(self.actor, {"run_id": run_id, "verify_hashes": True})
        self.assertFalse(preview["verification"]["verified"])
        self.assertIsNone(preview["restore_plan"])
        with self.assertRaises(IdentityError) as raised:
            self.restore(run_id, {"plan_sha256": "0" * 64})
        self.assertEqual(raised.exception.code, "BACKUP_VERIFICATION_FAILED")
        self.assertNotIn("serverGameStates/" + ident, self.db.data)
        self.assertEqual(self.state_objects(), [])

    def test_body_that_stops_matching_is_reported_and_leaves_nothing_half_made(self):
        bad_id, bad_row = self.seed_state()
        good_id, good_row = self.seed_state(install="inst2", raw=b'{"ok":1}')
        run_id = self.complete()
        self.lose(bad_id, bad_row)
        self.lose(good_id, good_row)
        plan = self.preview(run_id)
        self.assertEqual(plan["server_game_states"]["missing"], 2)
        manifest = self.service._load_manifest(next(v for k, v in self.db.data.items() if k.startswith("backupRuns/")))
        bad_entry = next(e for e in manifest["media"] if e["id"] == bad_id)
        original = self.service._read_object

        def tamper_after_verification(bucket, path):
            data, blob = original(bucket, path)
            return (b'{"tampered":true}!', blob) if path == bad_entry["object"] else (data, blob)

        with mock.patch.object(self.service, "_read_object", tamper_after_verification):
            result = self.restore(run_id, plan)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["restored_server_game_states"], 1)
        self.assertEqual(result["failed_server_game_states"], [{"id": bad_id, "code": "BACKUP_VERIFICATION_FAILED"}])
        self.assertNotIn("serverGameStates/" + bad_id, self.db.data)
        self.assertIn("serverGameStates/" + good_id, self.db.data)
        self.assertEqual(self.state_objects(), [self.pointer(good_id)["object"]])  # no orphan body

    def test_another_teachers_state_is_not_restored(self):
        mine, mine_row = self.seed_state()
        theirs, theirs_row = self.seed_state(install="inst2", owner="t2")
        run_id = self.complete()
        self.lose(mine, mine_row)
        self.lose(theirs, theirs_row)
        plan = self.preview(run_id)
        self.assertEqual((plan["server_game_states"]["missing"], plan["server_game_states"]["skipped"]), (1, 1))
        result = self.restore(run_id, plan)
        self.assertEqual((result["restored_server_game_states"], result["skipped_server_game_states"]), (1, 1))
        self.assertIn("serverGameStates/" + mine, self.db.data)
        self.assertNotIn("serverGameStates/" + theirs, self.db.data)
        self.assertEqual(self.state_objects(), [self.pointer(mine)["object"]])

    def test_class_no_longer_owned_or_malformed_binding_is_not_restorable(self):
        ident, row = self.seed_state()
        check = self.service._live_class_owner_check("t1")
        status = self.service._server_state_status
        self.db.collection("serverGameStates").document(ident).delete()
        self.assertEqual(status("t1", ident, row, check), "missing")
        self.db.collection("classes").document("c1").update({"owner_id": "t3"})
        self.assertEqual(status("t1", ident, row, self.service._live_class_owner_check("t1")), "not_owned")
        self.db.collection("classes").document("c1").update({"owner_id": "t1"})
        self.assertEqual(status("t1", ident, {**row, "object": "server-game-states/inst1/c2/" + "b" * 32 + ".json"},
                                self.service._live_class_owner_check("t1")), "invalid")
        self.assertEqual(status("t1", "inst1__c9", row, self.service._live_class_owner_check("t1")), "invalid")
        self.assertEqual(status("t1", ident, {**row, "owner_id": "t2"}, self.service._live_class_owner_check("t1")),
                         "not_owned")

    def test_pointer_created_by_the_game_just_before_ours_wins_and_our_body_is_removed(self):
        ident, row = self.seed_state()
        run_id = self.complete()
        self.lose(ident, row)
        plan = self.preview(run_id)
        game_row = {**row, "object": None, "generation": None, "sha256": None, "bytes": 0, "boot_id": "game-boot-1",
                    "rev": -1, "fence": 1}
        original = F.FakeDocRef.create

        def game_wins(ref, data):
            if ref.path == "serverGameStates/" + ident:
                self.db.data[ref.path] = dict(game_row)
                self.db.touch(ref.path)
            return original(ref, data)

        with mock.patch.object(F.FakeDocRef, "create", game_wins):
            result = self.restore(run_id, plan)
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["restored_server_game_states"], 0)
        self.assertEqual(result["existing_server_game_states"], 1)
        self.assertEqual(self.pointer(ident), game_row)
        self.assertEqual(self.state_objects(), [])

    def test_pointer_without_body_is_restored_as_a_document_only(self):
        ident, row = self.seed_state(body=False)
        run_id = self.complete()
        self.lose(ident, row)
        plan = self.preview(run_id)
        self.assertEqual((plan["server_game_states"]["missing"], plan["server_game_states"]["bodies"]), (1, 0))
        result = self.restore(run_id, plan)
        self.assertEqual(result["restored_server_game_states"], 1)
        restored = self.pointer(ident)
        self.assertEqual((restored["object"], restored["generation"], restored["sha256"], restored["bytes"]),
                         (None, None, None, 0))
        self.assertEqual((restored["boot_id"], restored["rev"], restored["retired_objects"], restored["fence"]),
                         (None, -1, [], 3))
        self.assertEqual(self.state_objects(), [])
        from cloud.server_game_state import issue_state_token
        issued = issue_state_token("synthetic-state-secret-32-bytes!!", install_id="inst1", class_id="c1",
                                   owner_id="t1", game_id="eduworld")
        self.assertIsNone(self.state_service().state_load(
            {"key": issued["key"], "token": issued["token"], "boot_id": "boot-new-0001"})["state"])

    def test_engine_states_are_still_not_restored(self):
        raw = b'{"score":7}'
        path = "engines/quiz/c1/" + "a" * 32 + ".json"
        self.media.put(path, raw)
        row = {"game_id": "quiz", "class_id": "c1", "object": path, "generation": self.media.blob(path).generation,
               "bytes": len(raw), "sha256": M.sha256_hex(raw), "updated_at": F.NOW}
        self.db.collection("engineStates").document("quiz__c1").set(row)
        self.seed_state()
        run_id = self.complete()
        self.db.collection("engineStates").document("quiz__c1").delete()
        self.db.collection("problems").document("p1").delete()  # something else to restore
        plan = self.preview(run_id)
        self.assertEqual(plan["documents"]["by_collection"]["engineStates"]["excluded"], 1)
        result = self.restore(run_id, plan)
        self.assertEqual(result["restored_documents"], 1)
        self.assertIn("engineStates", result["skipped_protected_collections"])
        self.assertNotIn("engineStates/quiz__c1", self.db.data)

    def test_failure_after_one_state_rolls_back_its_pointer_and_body(self):
        first, first_row = self.seed_state()
        second, second_row = self.seed_state(install="inst2", raw=b'{"ok":1}')
        run_id = self.complete()
        self.lose(first, first_row)
        self.lose(second, second_row)
        plan = self.preview(run_id)
        original = F.FakeDocRef.create

        def fail_second(ref, data):
            if ref.path == "serverGameStates/" + second:
                raise RuntimeError("synthetic provider failure")
            return original(ref, data)

        with mock.patch.object(F.FakeDocRef, "create", fail_second), self.assertRaises(IdentityError) as raised:
            self.restore(run_id, plan)
        self.assertEqual(raised.exception.code, "RESTORE_ROLLBACK_REQUIRED")  # the failed create may have committed
        self.assertNotIn("serverGameStates/" + first, self.db.data)
        self.assertNotIn("serverGameStates/" + second, self.db.data)
        self.assertEqual(self.state_objects(), [])
        # The lock stays until an operator reconciles the uncertain write.
        self.assertTrue(self.db.collection("backupRestoreLocks").document("t1").get().exists)


if __name__ == "__main__":
    unittest.main()
