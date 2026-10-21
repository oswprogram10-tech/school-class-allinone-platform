"""Demo-emulator integration tests for the cloud backup service.

Skipped unless the demo Auth+Firestore+Storage emulators are running and the
project id is ``demo-think-grow``. These exercise the real Firestore and Storage
clients end to end: a full backup run, a verified restore preview, and a
rehearsal restore into an isolated namespace that is verified then cleaned up.

Running this requires the shared emulators (see cloud/LOCAL_EMULATOR_GUIDE.md);
it is intentionally not part of the default offline suite. In emulator mode the
Storage emulator bucket doubles as the backup bucket, which production forbids
(the runtime requires a separate private backup bucket).
"""
import os
import sys
import unittest
import uuid
import json
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from cloud.backup_service import BackupService, validate_restore_target  # noqa: E402
from cloud.backup_snapshot import SnapshotReader, epoch_string
from cloud import backup_manifest as M
from cloud.config import Settings
from cloud.evaluation_materials import EvaluationMaterialsService
from cloud.identity import IdentityError, IdentityService, _email_key

EMULATOR_VARIABLES = ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST", "FIREBASE_STORAGE_EMULATOR_HOST")


def _emulator_settings():
    if not all(os.environ.get(name) for name in EMULATOR_VARIABLES):
        return None
    try:
        settings = Settings.load()
    except ValueError:
        return None
    if settings.mode != "emulator" or settings.project_id != "demo-think-grow":
        return None
    return settings


EMULATOR_SETTINGS = _emulator_settings()
EMULATOR_REASON = "Backup emulator tests require demo Auth+Firestore+Storage emulators with demo-think-grow"


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class BackupEmulatorTests(unittest.TestCase):
    def setUp(self):
        # Each test starts from this fixture's own undecided policy, independent
        # of unittest's alphabetical order. Never clear another teacher's data.
        self.db.collection("backupPolicies").document(self.teacher_id).delete()

    @classmethod
    def setUpClass(cls):
        cls.identity = IdentityService(Settings.load())
        cls.materials = EvaluationMaterialsService(cls.identity)
        cls.service = BackupService(cls.identity, cls.materials)
        cls.db = cls.identity.db
        cls.suffix = uuid.uuid4().hex[:12]
        cls.teacher_id = "bt-" + cls.suffix
        cls.uid = "uid-bt-" + cls.suffix
        cls.class_id = "bc-" + cls.suffix
        cls.student_id = "bs-" + cls.suffix
        cls.assignment_id = "ba-" + cls.suffix
        cls.answer_id = "bn-" + cls.suffix
        cls.version_id = "bv-" + cls.suffix
        cls.media_id = "bm-" + cls.suffix
        cls.attachment_id = "batt-" + cls.suffix
        cls.email = f"backup-{cls.suffix}@example.com"
        cls.actor = {"id": cls.teacher_id, "role": "teacher"}
        cls._seed()

    @classmethod
    def _seed(cls):
        now = datetime.now(timezone.utc)
        cls.db.collection("teachers").document(cls.teacher_id).set(
            {"uid": cls.uid, "name": "Backup Test", "active": True, "email": cls.email, "updated_at": now})
        cls.db.collection("uidMappings").document(cls.uid).set(
            {"app_user_id": cls.teacher_id, "role": "teacher", "active": True})
        cls.db.collection("teacherEmails").document(_email_key(cls.email)).set({"uid": cls.uid})
        cls.db.collection("classes").document(cls.class_id).set(
            {"owner_id": cls.teacher_id, "name": "Backup Class", "updated_at": now})
        cls.db.collection("classMemberships").document(f"{cls.class_id}__{cls.student_id}").set(
            {"class_id": cls.class_id, "student_id": cls.student_id})
        cls.db.collection("students").document(cls.student_id).set(
            {"uid": "uid-" + cls.student_id, "login": "login-" + cls.suffix, "code_salt": "s", "code_hash": "h",
             "active": True, "updated_at": now})
        cls.db.collection("assignments").document(cls.assignment_id).set(
            {"class_id": cls.class_id, "author_id": cls.teacher_id, "updated_at": now})
        cls.db.collection("answers").document(cls.answer_id).set(
            {"assignment_id": cls.assignment_id, "student_id": cls.student_id, "updated_at": now})
        cls.db.collection("answerVersions").document(cls.version_id).set(
            {"assignment_id": cls.assignment_id, "answer_id": cls.answer_id, "updated_at": now})
        cls.db.collection("answerMedia").document(cls.media_id).set(
            {"assignment_id": cls.assignment_id, "student_id": cls.student_id, "updated_at": now})
        cls.db.collection("problems").document("bp-" + cls.suffix).set(
            {"author_id": cls.teacher_id, "title": "Backup problem", "updated_at": now})
        cls.db.collection("attachments").document(cls.attachment_id).set(
            {"owner_id": cls.teacher_id, "name": "attach.bin", "updated_at": now})
        # A second teacher's class must never appear in the first teacher's run.
        cls.db.collection("classes").document("bx-" + cls.suffix).set(
            {"owner_id": "other-" + cls.suffix, "name": "Other", "updated_at": now})
        cls.materials.bucket.blob(f"media/{cls.media_id}").upload_from_string(b"media-bytes", content_type="application/octet-stream")
        cls.materials.bucket.blob(f"attachments/{cls.attachment_id}").upload_from_string(b"attach-bytes", content_type="application/octet-stream")

    @classmethod
    def tearDownClass(cls):
        for collection in ("teachers", "uidMappings", "teacherEmails", "classes", "classMemberships",
                           "students", "assignments", "answers", "answerVersions", "answerMedia",
                           "problems", "attachments", "backupPolicies", "backupRuns"):
            for snap in cls.db.collection(collection).stream():
                doc_id = snap.id
                if cls.suffix in doc_id or doc_id in {cls.teacher_id, cls.uid, _email_key(cls.email)}:
                    snap.reference.delete()
        for path in (f"media/{cls.media_id}", f"attachments/{cls.attachment_id}"):
            blob = cls.materials.bucket.blob(path)
            if blob.exists():
                blob.delete()

    def test_policy_defaults_then_full_configuration(self):
        policy = self.service.get_policy(self.actor)
        self.assertFalse(policy["schedulable"])
        self.assertIsNone(policy["retention"]["days"])
        configured = self.service.save_policy(self.actor, {
            "revision": 0, "enabled": True,
            "retention": {"status": "confirmed", "days": 30, "basis": "학교 보존 기준", "manual_hold": False},
            "privacy_basis": {"status": "confirmed", "note": "개인정보 처리방침"},
            "school_confirmation": {"status": "confirmed", "source": "교장 승인"},
        })
        self.assertTrue(configured["schedulable"])

    def test_lesson_close_queue_uses_real_firestore_transaction_and_storage(self):
        self.service.save_policy(self.actor, {
            "revision": 0, "enabled": True, "backup_on_lesson_close": True,
            "retention": {"status": "confirmed", "days": 30, "basis": "합성 시험", "manual_hold": True},
            "privacy_basis": {"status": "confirmed", "note": "합성 시험"},
            "school_confirmation": {"status": "confirmed", "source": "에뮬레이터 시험"},
        })
        lesson_id = "bl-" + self.suffix
        ref = self.db.collection("lessons").document(lesson_id)
        ref.create({"class_id": self.class_id, "teacher_id": self.teacher_id,
                    "active": False, "closed_at": datetime.now(timezone.utc),
                    "backup_pending": True, "backup_requested": True, "backup_state": "pending"})
        try:
            result = self.service.run_lesson_backup(self.actor, lesson_id, deadline_seconds=1)
            for _ in range(12):
                if result["backup"] == "saved":
                    break
                result = self.service.run_lesson_backup(self.actor, lesson_id, deadline_seconds=25)
            self.assertEqual(result["backup"], "saved", result)
            self.assertFalse(ref.get().to_dict()["backup_pending"])
            self.assertEqual(self.service.run_lesson_backup(self.actor, lesson_id)["backup_run_id"], result["backup_run_id"])
            preview = self.service.restore_preview(self.actor, {"run_id": result["backup_run_id"], "verify_hashes": True})
            self.assertTrue(preview["verification"]["verified"])
        finally:
            ref.delete()

    def test_full_backup_preview_and_rehearsal(self):
        # Ensure the policy exists even if test ordering changes.
        if not self.service.get_policy(self.actor)["schedulable"]:
            self.service.save_policy(self.actor, {
                "revision": self.service.get_policy(self.actor)["revision"], "enabled": True,
                "retention": {"status": "confirmed", "days": 30, "basis": "학교 보존 기준", "manual_hold": False},
                "privacy_basis": {"status": "confirmed", "note": "개인정보 처리방침"},
                "school_confirmation": {"status": "confirmed", "source": "교장 승인"},
            })
        result = self.service.create_backup(self.actor, {"idempotency_key": "emulator-" + self.suffix})
        self.assertEqual(result["status"], "complete", result)
        self.assertGreater(result["documents"], 0)
        self.assertGreaterEqual(result["media_objects"], 2)
        run_id = result["run_id"]

        preview = self.service.restore_preview(self.actor, {"run_id": run_id, "verify_hashes": True})
        self.assertTrue(preview["verification"]["verified"])
        self.assertFalse(preview["writes_performed"])

        report = self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "drill" + self.suffix[:6]})
        self.assertTrue(report["verified"], report)
        self.assertTrue(report["cleanup"]["verified"])
        self.assertEqual(report["cleanup"]["remaining_documents"], 0)

    def test_active_restore_creates_missing_document_and_attachment_only(self):
        import hashlib
        policy = self.service.get_policy(self.actor)
        if not policy["schedulable"]:
            self.service.save_policy(self.actor, {
                "revision": policy["revision"], "enabled": True,
                "retention": {"status": "confirmed", "days": 30, "basis": "합성 복구 시험", "manual_hold": True},
                "privacy_basis": {"status": "confirmed", "note": "합성 복구 시험"},
                "school_confirmation": {"status": "confirmed", "source": "에뮬레이터"},
            })
        problem_id = "restore-problem-" + self.suffix
        attachment_id = "restore-attachment-" + self.suffix
        object_path = f"attachments/{attachment_id}"
        operation_id = uuid.uuid4().hex
        operation_key = hashlib.sha256((self.teacher_id + "|" + operation_id).encode("utf-8")).hexdigest()
        try:
            self.db.collection("problems").document(problem_id).set({
                "author_id": self.teacher_id, "title": "복구 합성 문항", "updated_at": datetime.now(timezone.utc)})
            self.db.collection("attachments").document(attachment_id).set({
                "owner_id": self.teacher_id, "problem_id": problem_id, "name": "restore.txt",
                "storage_path": object_path, "updated_at": datetime.now(timezone.utc)})
            self.materials.bucket.blob(object_path).upload_from_string(
                b"synthetic restore bytes", content_type="text/plain")
            run = self.service.create_backup(self.actor, {"idempotency_key": "restore-" + self.suffix})
            self.assertEqual(run["status"], "complete", run)
            self.db.collection("problems").document(problem_id).delete()
            self.materials.bucket.blob(object_path).delete()

            preview = self.service.restore_preview(self.actor, {"run_id": run["run_id"], "verify_hashes": True})
            plan = preview["restore_plan"]
            self.assertTrue(preview["verification"]["verified"])
            self.assertFalse(plan["blocked"], plan)
            result = self.service.restore_missing(self.actor, {
                "run_id": run["run_id"], "confirm_run_id": run["run_id"],
                "plan_sha256": plan["plan_sha256"], "operation_id": operation_id,
            })
            self.assertEqual(result["status"], "complete", result)
            restored_problem = self.db.collection("problems").document(problem_id).get()
            self.assertEqual(restored_problem.to_dict()["title"], "복구 합성 문항")
            self.assertEqual(self.materials.bucket.blob(object_path).download_as_bytes(), b"synthetic restore bytes")
            self.assertTrue(self.db.collection("backupRestoreOperations").document(operation_key).get().exists)
        finally:
            self.db.collection("problems").document(problem_id).delete()
            self.db.collection("attachments").document(attachment_id).delete()
            self.db.collection("backupRestoreOperations").document(operation_key).delete()
            blob = self.materials.bucket.blob(object_path)
            if blob.exists():
                blob.delete()

    def test_install_id_and_shared_copy_backup_with_source_identity(self):
        current = self.service.get_policy(self.actor)
        if not current["schedulable"]:
            self.service.save_policy(self.actor, {
                "revision": current["revision"], "enabled": True,
                "retention": {"status": "confirmed", "days": 30, "basis": "학교 보존 기준", "manual_hold": False},
                "privacy_basis": {"status": "confirmed", "note": "개인정보 처리방침"},
                "school_confirmation": {"status": "confirmed", "source": "교장 승인"}})
        import io
        import zipfile
        import hashlib
        from cloud.game_service import _module_storage_prefix
        source_id = "source-" + self.suffix
        install_id = "install-" + hashlib.sha256(("i" + self.suffix).encode()).hexdigest()[:32]
        shared_id = "share-" + hashlib.sha256(("s" + self.suffix).encode()).hexdigest()[:32]
        files = {"manifest.json": json.dumps({"id": source_id, "version": "1.0.0",
                                              "runtime": {"type": "static", "entry_file": "index.html"}}),
                 "index.html": "<h1>backup module</h1>"}
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for name, content in files.items():
                archive.writestr(name, content)
        raw = buffer.getvalue()
        package_hash = hashlib.sha256(raw).hexdigest()
        rows = {
            install_id: {"id": install_id, "install_id": install_id, "source_module_id": source_id,
                         "owner_id": self.teacher_id, "version": "1.0.0", "status": "installed",
                         "storage_layout": "versioned", "package_hash": package_hash,
                         "entry_file": "index.html"},
            shared_id: {"id": shared_id, "install_id": shared_id, "source_module_id": source_id,
                        "owner_id": self.teacher_id, "version": "1.0.0", "status": "installed",
                        "storage_layout": "versioned", "package_hash": package_hash,
                        "entry_file": "index.html",
                        "shared_from": {"share_id": "e" * 32, "source_module_id": source_id,
                                        "source_version": "1.0.0", "package_hash": package_hash}},
        }
        for ident, row in rows.items():
            prefix = _module_storage_prefix(ident, row)
            bucket = self.materials.bucket
            bucket.blob(prefix + "__package.zip").upload_from_string(raw, content_type="application/zip")
            for name, content in files.items():
                bucket.blob(prefix + name).upload_from_string(content.encode(), content_type="text/plain")
            self.db.collection("gameModules").document(ident).set(row)
        submission_id = "sub-" + hashlib.sha256(("sub" + self.suffix).encode()).hexdigest()[:32]
        submission_prefix = f"game-submissions/{submission_id}/{package_hash}/"
        submission = {
            "id": submission_id, "owner_id": self.teacher_id, "source_module_id": source_id,
            "version": "1.0.0", "status": "pending_review", "package_hash": package_hash,
            "storage_layout": "submission-archive-v1", "storage_prefix": submission_prefix,
            "archive_object": submission_prefix + "package.zip", "entry_file": "index.html",
        }
        self.materials.bucket.blob(submission["archive_object"]).upload_from_string(
            raw, content_type="application/zip")
        self.db.collection("gameSubmissions").document(submission_id).set(submission)
        namespace = "shared" + self.suffix[:8]
        report = None
        try:
            result = self.service.create_backup(self.actor, {"idempotency_key": "shared-" + self.suffix,
                                                             "deadline_seconds": 55})
            self.assertEqual(result["status"], "complete", result)
            manifest = self.service._load_manifest(
                self.db.collection("backupRuns").document(result["run_id"]).get().to_dict())
            entries = {entry["id"]: entry for entry in manifest["media"]
                       if entry["collection"] == "gameModules"}
            self.assertEqual(entries[install_id]["module_package"]["install_id"], install_id)
            self.assertEqual(entries[shared_id]["module_package"]["install_id"], shared_id)
            self.assertEqual(entries[install_id]["module_package"]["module_id"], source_id)
            self.assertEqual(entries[shared_id]["module_package"]["module_id"], source_id)
            submission_entry = next(entry for entry in manifest["media"]
                                    if entry["collection"] == "gameSubmissions"
                                    and entry["id"] == submission_id)
            self.assertEqual(submission_entry["module_package"]["submission_id"], submission_id)
            self.assertEqual(submission_entry["module_package"]["module_id"], source_id)
            report = self.service.rehearse_restore(self.actor, {
                "run_id": result["run_id"], "target_namespace": namespace, "cleanup": False})
            self.assertTrue(report["verified"], report)
            for ident in rows:
                restored = self.db.collection(
                    f"reh_{namespace}__gameModules").document(ident).get().to_dict()
                self.assertEqual(restored["backup_original_install_id"], ident)
                self.assertEqual(restored["backup_original_module_id"], source_id)
            restored_submission = self.db.collection(
                f"reh_{namespace}__gameSubmissions").document(submission_id).get().to_dict()
            self.assertEqual(restored_submission["backup_original_submission_id"], submission_id)
            self.assertEqual(restored_submission["backup_original_module_id"], source_id)
            self.assertEqual(self.materials.bucket.blob(
                restored_submission["backup_package_object"]).download_as_bytes(), raw)
        finally:
            if report is not None:
                created = {}
                for collection in report["collections"]:
                    created[collection] = {snap.id: snap.update_time for snap in
                        self.db.collection(f"reh_{namespace}__{collection}").stream()}
                paths = []
                for item in list(report["media"]) + list(report.get("module_files") or []):
                    path = item["object"]
                    blob = self.materials.bucket.blob(path)
                    blob.reload()
                    paths.append((path, blob.generation))
                self.service._cleanup_rehearsal(
                    namespace, created, paths,
                    self.db.collection("backupRehearsals").document(namespace))
            for ident, row in rows.items():
                self.db.collection("gameModules").document(ident).delete()
                prefix = _module_storage_prefix(ident, row)
                for blob in list(self.materials.bucket.list_blobs(prefix=prefix)):
                    blob.delete()
            self.db.collection("gameSubmissions").document(submission_id).delete()
            for blob in list(self.materials.bucket.list_blobs(prefix=submission_prefix)):
                blob.delete()

    def test_foreign_target_rejected(self):
        for bad in ("(default)", "teachers", "classes"):
            with self.assertRaises(IdentityError):
                validate_restore_target(bad)

    def test_real_sdk_pinned_query_and_batchget_exclude_mutation_and_phantom(self):
        # Run only under the main emulator harness. No emulator is started here.
        class_id = "pin-" + self.suffix
        assignment_id = "pin-assignment-" + self.suffix
        class_ref = self.db.collection("classes").document(class_id)
        assignment_ref = self.db.collection("assignments").document(assignment_id)
        try:
            class_ref.create({"owner_id": self.teacher_id, "name": "before"})
            epoch = epoch_string(class_ref.get().read_time)
            class_ref.update({"name": "after"})
            assignment_ref.create({"class_id": class_id})
            reader = SnapshotReader(self.db, epoch)
            rows = {row.id: row.to_dict() for row in reader.query("classes", "owner_id", "in", [self.teacher_id])}
            self.assertEqual(rows[class_id]["name"], "before")
            self.assertEqual(reader.get_all("classes", [class_id])[0].to_dict()["name"], "before")
            self.assertEqual(reader.query("assignments", "class_id", "in", [class_id]), [])
        finally:
            assignment_ref.delete()
            class_ref.delete()

    def test_engine_checkpoint_bytes_and_isolated_storage_generation(self):
        # The test owns exactly one checkpoint and one rehearsal namespace.
        current = self.service.get_policy(self.actor)
        if not current["schedulable"]:
            self.service.save_policy(self.actor, {
                "revision": current["revision"], "enabled": True,
                "retention": {"status": "confirmed", "days": 30, "basis": "학교 보존 기준", "manual_hold": False},
                "privacy_basis": {"status": "confirmed", "note": "개인정보 처리방침"},
                "school_confirmation": {"status": "confirmed", "source": "교장 승인"}})
        ident = "quiz__" + self.class_id
        raw = json.dumps({"players": [self.student_id], "score": 7}).encode("utf-8")
        source_path = f"engines/quiz/{self.class_id}/{uuid.uuid4().hex}.json"
        source = self.materials.bucket.blob(source_path)
        state_ref = self.db.collection("engineStates").document(ident)
        namespace = "engine" + self.suffix[:8]
        report = None
        try:
            source.upload_from_string(raw, content_type="application/json", if_generation_match=0)
            source.reload()
            state_ref.create({"game_id": "quiz", "class_id": self.class_id, "object": source_path,
                              "generation": source.generation, "bytes": len(raw), "sha256": M.sha256_hex(raw)})
            result = self.service.create_backup(self.actor, {"idempotency_key": "engine-" + self.suffix,
                                                             "deadline_seconds": 55})
            self.assertEqual(result["status"], "complete", result)
            manifest = self.service._load_manifest(self.db.collection("backupRuns").document(result["run_id"]).get().to_dict())
            entry = next(item for item in manifest["media"] if item["collection"] == "engineStates")
            copied, _ = self.service._read_object(self.service._backup_bucket(), entry["object"])
            self.assertEqual(copied, raw)
            self.assertEqual(entry["source_generation"], str(source.generation))
            report = self.service.rehearse_restore(self.actor, {"run_id": result["run_id"],
                                                               "target_namespace": namespace, "cleanup": False})
            self.assertTrue(report["verified"], report)
            restored = self.db.collection("reh_" + namespace + "__engineStates").document(ident).get().to_dict()
            self.assertEqual(restored["object"], f"rehearsal/{namespace}/engineStates/{ident}")
            copied = self.materials.bucket.blob(restored["object"]).download_as_bytes(if_generation_match=restored["generation"])
            self.assertEqual(copied, raw)
            self.assertEqual(state_ref.get().to_dict()["object"], source_path)
        finally:
            if report is not None:
                created = {}
                for collection in report["collections"]:
                    created[collection] = {snap.id: snap.update_time for snap in
                        self.db.collection("reh_" + namespace + "__" + collection).stream()}
                paths = []
                for item in report["media"]:
                    path = f"rehearsal/{namespace}/{item['collection']}/{item['id']}"
                    blob = self.materials.bucket.blob(path)
                    blob.reload()
                    paths.append((path, blob.generation))
                cleanup = self.service._cleanup_rehearsal(namespace, created, paths,
                    self.db.collection("backupRehearsals").document(namespace))
                self.assertTrue(cleanup["verified"], cleanup)
            state_ref.delete()
            if source.generation is not None:
                source.delete(if_generation_match=source.generation)


if __name__ == "__main__":
    unittest.main()
