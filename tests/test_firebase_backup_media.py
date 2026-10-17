"""Required attachment/answer-media objects must never silently disappear."""
import json
import unittest
from unittest import mock

import test_firebase_backup as F
from cloud import backup_manifest as M
from cloud.identity import IdentityError


class OrdinaryMediaBackupTests(unittest.TestCase):
    def setUp(self):
        self.service, self.db, self.backup, self.media = F.build_service()
        F.seed(self.db, self.media)
        self.actor = {"id": "t1", "role": "teacher"}
        self.service.save_policy(self.actor, dict(F.FULL_POLICY))
        self.bindings = (("attachments", "att1", "attachments/att1"), ("answerMedia", "m1", "media/m1"))
        for collection, ident, path in self.bindings:
            raw = self.media.store[path][0]
            self.db.collection(collection).document(ident).update({
                "sha256": M.sha256_hex(raw), "byte_size": len(raw), "storage_path": path})

    def complete(self, key="required-media"):
        result = self.service.create_backup(self.actor, {"idempotency_key": key, "deadline_seconds": 55})
        self.assertEqual(result["status"], "complete", result)
        run = self.db.collection("backupRuns").document(result["run_id"]).get().to_dict()
        return self.service._load_manifest(run)

    def assert_failed(self, key="required-media", code="BACKUP_MEDIA_UNAVAILABLE"):
        with self.assertRaises(IdentityError) as raised:
            self.service.create_backup(self.actor, {"idempotency_key": key, "deadline_seconds": 55})
        self.assertEqual(raised.exception.code, code)
        ref = self.db.collection("backupRuns").document(self.service._run_id_for("t1", key))
        run = ref.get().to_dict()
        self.assertEqual(run["status"], "failed")
        self.assertEqual(run["error_code"], code)
        self.assertIsNone(run["manifest_object"])

    def test_missing_attachment_fails_instead_of_advancing_to_complete(self):
        self.media.store.pop("attachments/att1")
        self.assert_failed()

    def test_missing_answer_media_fails_instead_of_advancing_to_complete(self):
        self.media.store.pop("media/m1")
        self.assert_failed()

    def test_same_size_wrong_bytes_fail_both_collection_checksums(self):
        for collection, ident, path in self.bindings:
            with self.subTest(collection=collection):
                original = self.media.store[path][0]
                self.media.put(path, b"X" * len(original))
                self.assert_failed(key=collection)
                self.media.put(path, original)

    def test_pinned_metadata_size_mismatch_fails(self):
        self.db.collection("answerMedia").document("m1").update({"byte_size": 999})
        self.assert_failed()

    def test_metadata_path_cannot_redirect_to_another_object(self):
        self.db.collection("attachments").document("att1").update({"storage_path": "media/m1"})
        self.assert_failed()

    def test_mutation_after_reload_cannot_copy_an_unverified_generation(self):
        original = F.FakeBlob.download_as_bytes
        checked_generations = []

        def replace_then_download(blob, **kwargs):
            if blob.bucket is self.media and blob.name == "media/m1":
                checked_generations.append(kwargs.get("if_generation_match"))
                self.media.put(blob.name, b"wrong-generation")
            return original(blob, **kwargs)

        with mock.patch.object(F.FakeBlob, "download_as_bytes", replace_then_download):
            self.assert_failed()
        self.assertEqual(len(checked_generations), 1)
        self.assertIsNotNone(checked_generations[0])
        self.assertFalse(any("/media/answerMedia/" in path for path in self.backup.store))

    def test_mutation_between_exists_and_reload_is_checked_against_document_hash(self):
        original = F.FakeBlob.exists

        def replace_after_exists(blob):
            exists = original(blob)
            if blob.bucket is self.media and blob.name == "attachments/att1" and exists:
                self.media.put(blob.name, b"X" * len(self.media.store[blob.name][0]))
            return exists

        with mock.patch.object(F.FakeBlob, "exists", replace_after_exists):
            self.assert_failed()

    def test_recorded_generation_can_read_retained_original_after_replacement(self):
        expected = {}
        for collection, ident, path in self.bindings:
            raw, generation = self.media.store[path]
            expected[(collection, ident)] = (raw, generation)
            self.db.collection(collection).document(ident).update({"storage_generation": generation})
            self.media.put(path, b"replacement bytes")
        manifest = self.complete()
        for entry in manifest["media"]:
            raw, generation = expected[(entry["collection"], entry["id"])]
            self.assertEqual(entry["source_generation"], generation)
            self.assertEqual(self.backup.store[entry["object"]][0], raw)

    def test_live_metadata_change_cannot_bless_wrong_storage_bytes(self):
        original = self.service._advance_media

        def replace_metadata_and_object(*args):
            wrong = b"NEW LIVE CONTENT"
            self.db.collection("answerMedia").document("m1").update({"sha256": M.sha256_hex(wrong), "byte_size": len(wrong)})
            self.media.put("media/m1", wrong)
            return original(*args)

        self.service._advance_media = replace_metadata_and_object
        self.assert_failed()

    def test_size_and_hash_checked_success_preserves_original_bytes(self):
        manifest = self.complete()
        for entry in manifest["media"]:
            path = "attachments/att1" if entry["collection"] == "attachments" else "media/m1"
            raw = self.media.store[path][0]
            self.assertEqual(self.backup.store[entry["object"]][0], raw)
            self.assertEqual(entry["sha256"], M.sha256_hex(raw))
            self.assertEqual(entry["bytes"], len(raw))
        serialized = json.dumps(manifest)
        self.assertNotIn("api_key", serialized)


if __name__ == "__main__":
    unittest.main()
