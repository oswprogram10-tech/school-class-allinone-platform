"""Offline unit tests for the cloud backup service.

These tests never touch a real project or emulator. They drive the service with
in-memory Firestore/Storage fakes so the create-only + read-back guarantees, the
resumable cursor, the stale-run detector, the manifest contract, the OIDC gate,
and the policy gate can all be checked deterministically.
"""
import os
import sys
import types
import unittest
import copy
import json
from datetime import datetime, timedelta, timezone
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from cloud import backup_manifest as M  # noqa: E402
from cloud import backup_scope as S  # noqa: E402
from cloud.backup_oidc import verify_scheduler_request  # noqa: E402
from cloud.backup_routes import dispatch_backup_route  # noqa: E402
from cloud.backup_service import BackupService, validate_restore_target  # noqa: E402
from cloud import backup_service as BS  # noqa: E402
from cloud import backup_plan as BP  # noqa: E402
from cloud.identity import IdentityError, _email_key  # noqa: E402

NOW = datetime(2026, 10, 17, 12, 0, 0, tzinfo=timezone.utc)


class FakePrecondition(Exception):
    pass


class FakeBlob:
    def __init__(self, bucket, name, generation=None):
        self.bucket = bucket
        self.name = name
        self.selected_generation = generation

    def _entry(self):
        if self.selected_generation is not None:
            return self.bucket.history.get((self.name, int(self.selected_generation)))
        return self.bucket.store.get(self.name)

    def exists(self):
        return self._entry() is not None

    def reload(self):
        if self._entry() is None:
            raise FakePrecondition("missing")
        return None

    @property
    def size(self):
        entry = self._entry()
        return len(entry[0]) if entry else None

    @property
    def generation(self):
        entry = self._entry()
        return int(entry[1]) if entry else None

    @property
    def retention_expiration_time(self):
        return self.bucket.retention_expirations.get(self.name)

    @property
    def temporary_hold(self):
        return self.name in self.bucket.temporary_holds

    @property
    def event_based_hold(self):
        return self.name in self.bucket.event_based_holds

    def upload_from_string(self, payload, content_type=None, if_generation_match=None):
        if if_generation_match == 0 and self.name in self.bucket.store:
            raise FakePrecondition("object exists")
        self.bucket._generation += 1
        self.bucket.store[self.name] = (bytes(payload), str(self.bucket._generation))
        self.bucket.history[(self.name, self.bucket._generation)] = self.bucket.store[self.name]

    def download_as_bytes(self, if_generation_match=None, raw_download=False):
        if self._entry() is None:
            raise FakePrecondition("missing")
        if if_generation_match is not None and self.generation != int(if_generation_match):
            raise FakePrecondition("generation mismatch")
        return self._entry()[0]

    def delete(self, if_generation_match=None):
        if if_generation_match is not None and self.generation != int(if_generation_match):
            raise FakePrecondition("generation mismatch")
        self.bucket.store.pop(self.name, None)
        self.bucket.retention_expirations.pop(self.name, None)
        self.bucket.temporary_holds.discard(self.name)
        self.bucket.event_based_holds.discard(self.name)


class FakeBucket:
    def __init__(self, name):
        self.name = name
        self.store = {}
        self.history = {}
        self._generation = 0
        self.retention_expirations = {}
        self.temporary_holds = set()
        self.event_based_holds = set()

    def blob(self, name, generation=None):
        return FakeBlob(self, name, generation)

    def list_blobs(self, prefix="", max_results=None):
        names = sorted(name for name in self.store if name.startswith(prefix))
        if max_results is not None:
            names = names[:max_results]
        return iter(self.blob(name) for name in names)

    def put(self, name, payload):
        self._generation += 1
        self.store[name] = (bytes(payload), str(self._generation))
        self.history[(name, self._generation)] = self.store[name]


class FakeSnapshot:
    def __init__(self, ref, data):
        self.reference = ref
        self.id = ref.id
        self._data = data
        self.read_time = datetime.now(timezone.utc)
        self.update_time = ref.db.versions.get(ref.path)

    @property
    def exists(self):
        return self._data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class FakeDocRef:
    def __init__(self, db, path):
        self.db = db
        self.path = path
        self.id = path.split("/", 1)[1]

    def get(self, transaction=None):
        return FakeSnapshot(self, self.db.data.get(self.path))

    def set(self, data):
        self.db.data[self.path] = dict(data)
        self.db.touch(self.path)

    def create(self, data):
        if self.path in self.db.data:
            raise FakePrecondition("exists")
        self.db.data[self.path] = dict(data)
        self.db.touch(self.path)
        return types.SimpleNamespace(update_time=self.db.versions[self.path])

    def update(self, data):
        current = dict(self.db.data.get(self.path) or {})
        current.update(data)
        self.db.data[self.path] = current
        self.db.touch(self.path)

    def delete(self, option=None):
        if option is not None and self.db.versions.get(self.path) != option:
            raise FakePrecondition("update time mismatch")
        self.db.data.pop(self.path, None)


class FakeQuery:
    def __init__(self, db, collection, filters=(), limit_n=None):
        self.db = db
        self.collection = collection
        self.filters = tuple(filters)
        self._limit = limit_n

    def where(self, field, op, value):
        return FakeQuery(self.db, self.collection, self.filters + ((field, op, value),), self._limit)

    def limit(self, count):
        return FakeQuery(self.db, self.collection, self.filters, count)

    def _matches(self, data):
        for field, op, value in self.filters:
            actual = data.get(field)
            if op == "==":
                if actual != value:
                    return False
            elif op == "in":
                if value is None or actual not in value:
                    return False
            else:  # pragma: no cover - guard
                raise NotImplementedError(op)
        return True

    def stream(self):
        rows = []
        for path, data in list(self.db.data.items()):
            collection, _doc_id = path.split("/", 1)
            if collection != self.collection:
                continue
            if self._matches(data):
                rows.append(FakeSnapshot(FakeDocRef(self.db, path), dict(data)))
        if self._limit is not None:
            rows = rows[: self._limit]
        return iter(rows)


class FakeCollection(FakeQuery):
    def __init__(self, db, name):
        super().__init__(db, name)

    def document(self, doc_id):
        return FakeDocRef(self.db, f"{self.collection}/{doc_id}")


class FakeBatch:
    def __init__(self, db):
        self.db = db
        self.ops = []

    def set(self, ref, data):
        self.ops.append(("set", ref, data))

    def create(self, ref, data):
        self.ops.append(("create", ref, data))

    def delete(self, ref):
        self.ops.append(("delete", ref, None))

    def commit(self):
        for op, ref, data in self.ops:
            if op == "create" and ref.path in self.db.data:
                raise RuntimeError("already exists")
        for op, ref, data in self.ops:
            if op in {"set", "create"}:
                self.db.data[ref.path] = dict(data)
            else:
                self.db.data.pop(ref.path, None)
        self.ops = []


class FakeTransaction:
    def __init__(self, db):
        self.db = db

    def update(self, ref, data):
        current = dict(self.db.data.get(ref.path) or {})
        current.update(data)
        self.db.data[ref.path] = current

    def set(self, ref, data):
        self.db.data[ref.path] = dict(data)


class FakeFirestore:
    def __init__(self):
        self.data = {}
        self.versions = {}
        self.revision = 0
        self.snapshots = {}

    def touch(self, path):
        self.revision += 1
        self.versions[path] = self.revision

    def write_option(self, last_update_time):
        return last_update_time

    def backup_snapshot(self, epoch):
        if epoch not in self.snapshots:
            frozen = FakeFirestore()
            frozen.data = copy.deepcopy(self.data)
            frozen.versions = dict(self.versions)
            self.snapshots[epoch] = frozen
        return self.snapshots[epoch]

    def collection(self, name):
        return FakeCollection(self, name)

    def document(self, path):
        return FakeDocRef(self, path)

    def get_all(self, refs):
        return [ref.get() for ref in refs]

    def batch(self):
        return FakeBatch(self)

    def transaction(self):
        return FakeTransaction(self)


class FakeIdentity:
    def __init__(self, db):
        self.db = db
        self.app = None
        self.settings = types.SimpleNamespace(mode="emulator", project_id="demo-think-grow",
                                              onboarding_required=False)

    @property
    def _transactional(self):
        def decorator(func):
            def wrapper(*args, **kwargs):
                return func(*args, **kwargs)
            return wrapper
        return decorator


def build_service():
    db = FakeFirestore()
    identity = FakeIdentity(db)
    service = BackupService(identity)
    backup_bucket = FakeBucket("demo-think-grow.appspot.com")
    media_bucket = FakeBucket("demo-think-grow.appspot.com")
    service._backup_bucket = lambda: backup_bucket
    service._media_bucket = lambda: media_bucket
    return service, db, backup_bucket, media_bucket


def seed(db, media_bucket, teacher_id="t1", uid="uid-t1", email="teacher@example.com"):
    db.collection("teachers").document(teacher_id).set(
        {"uid": uid, "name": "Teacher", "active": True, "email": email, "updated_at": NOW})
    db.collection("uidMappings").document(uid).set({"app_user_id": teacher_id, "role": "teacher", "active": True})
    db.collection("teacherEmails").document(_email_key(email)).set({"uid": uid})
    db.collection("teacherRecovery").document(uid).set({"rev": 1, "salt": "aa", "hash": "bb"})
    db.collection("classes").document("c1").set({"owner_id": teacher_id, "name": "Class", "updated_at": NOW})
    db.collection("classMemberships").document("c1__s1").set({"class_id": "c1", "student_id": "s1"})
    db.collection("students").document("s1").set(
        {"uid": "uid-s1", "login": "s1login", "code_salt": "x", "code_hash": "y", "active": True, "updated_at": NOW})
    db.collection("uidMappings").document("uid-s1").set({"app_user_id": "s1", "role": "student", "active": True})
    db.collection("studentLogins").document("loginhash").set({"student_id": "s1"})
    db.collection("assignments").document("a1").set({"class_id": "c1", "author_id": teacher_id, "updated_at": NOW})
    db.collection("assignmentBundles").document("b1").set({"class_id": "c1", "author_id": teacher_id, "updated_at": NOW})
    db.collection("answers").document("ans1").set({"assignment_id": "a1", "student_id": "s1", "updated_at": NOW})
    db.collection("answerVersions").document("v1").set({"assignment_id": "a1", "answer_id": "ans1", "updated_at": NOW})
    db.collection("answerMedia").document("m1").set({"assignment_id": "a1", "student_id": "s1", "updated_at": NOW})
    db.collection("problems").document("p1").set({"author_id": teacher_id, "title": "P", "updated_at": NOW})
    db.collection("attachments").document("att1").set({"owner_id": teacher_id, "name": "f", "updated_at": NOW})
    db.collection("curriculumReleases").document("cr1").set({"owner_id": teacher_id, "updated_at": NOW})
    # A foreign teacher's class must never leak into t1's backup.
    db.collection("classes").document("c2").set({"owner_id": "t2", "name": "Other", "updated_at": NOW})
    db.collection("assignments").document("a2").set({"class_id": "c2", "author_id": "t2", "updated_at": NOW})
    media_bucket.put("media/m1", b"media-bytes")
    media_bucket.put("attachments/att1", b"attach-bytes")


FULL_POLICY = {
    "revision": 0,
    "enabled": True,
    "retention": {"status": "confirmed", "days": 30, "basis": "학교 보존 기준 2026-1호", "manual_hold": False},
    "privacy_basis": {"status": "confirmed", "note": "개인정보 처리방침 제7조"},
    "school_confirmation": {"status": "confirmed", "source": "교장 승인 2026-10"},
}


class ManifestTests(unittest.TestCase):
    def test_canonical_and_roundtrip(self):
        raw = {"b": 1, "a": [NOW, b"\x00\x01"], "c": {"z": None}}
        encoded = M.encode_document(raw)
        decoded = M.decode_value(encoded)
        self.assertEqual(decoded["a"][0], NOW)
        self.assertEqual(decoded["a"][1], b"\x00\x01")
        self.assertEqual(M.canonical_json({"b": 1, "a": 2}), M.canonical_json({"a": 2, "b": 1}))

    def test_fragment_and_manifest_roundtrip(self):
        records = [{"id": "x", "data": {"updated_at": M.encode_value(NOW)}}]
        _fragment, payload = M.build_fragment("a" * 32, 0, "documents", "answers", records)
        entry = {"seq": 0, "collection": "answers", "kind": "documents",
                 "object": M.fragment_object_path("a" * 32, 0), "bytes": len(payload),
                 "sha256": M.sha256_hex(payload), "count": 1}
        manifest = M.build_manifest("a" * 32, "t1", [entry], [],
                                    {"collections": [{"collection": "answers", "expected_documents": 1}]},
                                    {"mode": "read_once_and_reverify", "epoch": None, "touched": []},
                                    NOW, NOW)
        self.assertTrue(M.validate_manifest(manifest))
        self.assertEqual(manifest["totals"]["documents"], 1)

    def test_manifest_rejects_tampering(self):
        records = [{"id": "x", "data": {}}]
        _fragment, payload = M.build_fragment("a" * 32, 0, "documents", "answers", records)
        entry = {"seq": 0, "collection": "answers", "kind": "documents",
                 "object": M.fragment_object_path("a" * 32, 0), "bytes": len(payload),
                 "sha256": M.sha256_hex(payload), "count": 1}
        manifest = M.build_manifest("a" * 32, "t1", [entry], [], {"collections": []},
                                    {"mode": "x", "epoch": None, "touched": []}, NOW, NOW)
        manifest["totals"]["documents"] = 99
        with self.assertRaises(M.ManifestError):
            M.validate_manifest(manifest)

    def test_manifest_rejects_foreign_object_path(self):
        entry = {"seq": 0, "collection": "answers", "kind": "documents",
                 "object": "backups/runs/" + "b" * 32 + "/fragments/00000.json",
                 "bytes": 10, "sha256": "0" * 64, "count": 1}
        manifest = M.build_manifest("a" * 32, "t1", [entry], [], {"collections": []},
                                    {"mode": "x", "epoch": None, "touched": []}, NOW, NOW)
        with self.assertRaises(M.ManifestError):
            M.validate_manifest(manifest)

    def test_manifest_requires_complete_status(self):
        manifest = M.build_manifest("a" * 32, "t1", [], [], {"collections": []},
                                    {"mode": "x", "epoch": None, "touched": []}, NOW, NOW)
        manifest["status"] = "running"
        with self.assertRaises(M.ManifestError):
            M.validate_manifest(manifest)


class ScopeTests(unittest.TestCase):
    def test_coverage_has_no_omissions(self):
        self.assertTrue(S.validate_coverage())
        self.assertEqual(S.classified_collections(), set(S.KNOWN_COLLECTIONS))

    def test_plan_task_limit_covers_the_structural_scope(self):
        # A plan creates one task per (included rule, link) pair. The old 140
        # cap was below the structural maximum here, so even one synthetic class
        # could fail with BACKUP_TOO_LARGE before any real volume was read.
        structural_links = sum(len(rule.links) for rule in S.included_rules())
        self.assertEqual(structural_links, 162)  # +1: serverGameStates (GAME-V3); +2: gameContentShares, gameContentShareReports (GAME-S1); +1: gameSdkContentProgress
        self.assertGreater(structural_links, 140)
        self.assertLessEqual(structural_links, BS.MAX_TASKS)
        self.assertGreaterEqual(BS.MAX_TASKS - structural_links, 4)

    def test_excluded_rules_never_link(self):
        for rule in S.excluded_rules():
            self.assertEqual(rule.links, (), rule.collection)
        self.assertIn("administrator-owned authoritative school directory", S.rule_for("schools").note)
        self.assertIn("never restored", S.rule_for("schoolMemberships").note)

    def test_unknown_collection_rejected(self):
        with self.assertRaises(S.ScopeError):
            S.rule_for("notACollection")


class OidcTests(unittest.TestCase):
    AUDIENCE = "https://api.example.run.app/backup/scheduler"
    EMAIL = "scheduler@example.iam.gserviceaccount.com"

    def _claims(self, **overrides):
        claims = {"aud": self.AUDIENCE, "iss": "https://accounts.google.com", "email": self.EMAIL,
                  "email_verified": True, "sub": "12345", "exp": 9999999999}
        claims.update(overrides)
        return claims

    def test_success(self):
        result = verify_scheduler_request("Bearer good", self.AUDIENCE, self.EMAIL,
                                          verifier=lambda token, audience: self._claims())
        self.assertEqual(result["email"], self.EMAIL)

    def test_missing_or_malformed_header(self):
        for header in (None, "", "Token abc", "Bearer", "bearer "):
            with self.assertRaises(IdentityError):
                verify_scheduler_request(header, self.AUDIENCE, self.EMAIL, verifier=lambda t, a: self._claims())

    def test_not_configured_is_fail_closed(self):
        with self.assertRaises(IdentityError) as ctx:
            verify_scheduler_request("Bearer good", "", self.EMAIL, verifier=lambda t, a: self._claims())
        self.assertEqual(ctx.exception.code, "SCHEDULER_NOT_CONFIGURED")

    def test_verifier_failure_is_401(self):
        def boom(token, audience):
            raise ValueError("bad signature")
        with self.assertRaises(IdentityError) as ctx:
            verify_scheduler_request("Bearer bad", self.AUDIENCE, self.EMAIL, verifier=boom)
        self.assertEqual(ctx.exception.code, "SCHEDULER_UNAUTHORIZED")

    def test_audience_and_issuer_and_email_checked(self):
        cases = [
            (self._claims(aud="https://wrong"), "SCHEDULER_AUDIENCE_MISMATCH"),
            (self._claims(iss="https://evil.example"), "SCHEDULER_ISSUER_MISMATCH"),
            (self._claims(email_verified=False), "SCHEDULER_EMAIL_UNVERIFIED"),
            (self._claims(email="other@example.com"), "SCHEDULER_EMAIL_MISMATCH"),
            (self._claims(sub=""), "SCHEDULER_SUBJECT_MISSING"),
        ]
        for claims, code in cases:
            with self.assertRaises(IdentityError) as ctx:
                verify_scheduler_request("Bearer good", self.AUDIENCE, self.EMAIL, verifier=lambda t, a, c=claims: c)
            self.assertEqual(ctx.exception.code, code)


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.service, self.db, self.backup, self.media = build_service()
        seed(self.db, self.media)
        self.actor = {"id": "t1", "role": "teacher"}

    def test_default_policy_is_undecided(self):
        policy = self.service.get_policy(self.actor)
        self.assertFalse(policy["schedulable"])
        self.assertFalse(policy["backup_on_lesson_close"])
        self.assertEqual(policy["retention"]["status"], "undecided")
        self.assertIsNone(policy["retention"]["days"])
        self.assertEqual(policy["schedule"]["status"], "disabled")

    def test_enabling_requires_full_confirmation(self):
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_policy(self.actor, {"revision": 0, "enabled": True,
                                                  "retention": {"status": "undecided"}})
        self.assertEqual(ctx.exception.code, "BACKUP_POLICY_NOT_CONFIRMED")

    def test_confirmed_retention_requires_days_and_basis(self):
        payload = dict(FULL_POLICY)
        payload["retention"] = {"status": "confirmed", "days": None, "basis": ""}
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_policy(self.actor, payload)
        self.assertEqual(ctx.exception.code, "BACKUP_POLICY_INVALID")

    def test_full_confirmation_is_schedulable(self):
        payload = dict(FULL_POLICY)
        payload["backup_on_lesson_close"] = True
        policy = self.service.save_policy(self.actor, payload)
        self.assertTrue(policy["schedulable"])
        self.assertTrue(policy["backup_on_lesson_close"])
        self.assertEqual(policy["schedule"]["status"], "enabled")
        self.assertEqual(policy["revision"], 1)
        self.assertTrue(self.db.data["backupPolicies/t1"]["backup_on_lesson_close"])

    def test_revision_conflict(self):
        self.service.save_policy(self.actor, dict(FULL_POLICY))
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_policy(self.actor, dict(FULL_POLICY))
        self.assertEqual(ctx.exception.code, "BACKUP_POLICY_CONFLICT")

    def test_create_backup_requires_policy(self):
        with self.assertRaises(IdentityError) as ctx:
            self.service.create_backup(self.actor, {})
        self.assertEqual(ctx.exception.code, "BACKUP_POLICY_NOT_CONFIRMED")

    def test_schedule_defaults_are_backward_compatible(self):
        policy = self.service.save_policy(self.actor, dict(FULL_POLICY))
        self.assertEqual(policy["schedule"]["cadence"], "daily")
        self.assertEqual(policy["schedule"]["frequency"], "daily")
        self.assertEqual(policy["schedule"]["timezone"], "UTC")
        self.assertEqual(policy["schedule"]["time_of_day"], "00:00")
        self.assertEqual(policy["schedule"]["weekday"], "mon")
        # Explicit values are persisted, not left implicit.
        self.assertEqual(self.db.data["backupPolicies/t1"]["schedule"],
                         {"cadence": "daily", "timezone": "UTC", "time_of_day": "00:00", "weekday": "mon"})

    def test_schedule_accepts_weekly_and_offset_timezone(self):
        payload = dict(FULL_POLICY)
        payload["schedule"] = {"cadence": "weekly", "timezone": "UTC+09:00",
                               "time_of_day": "09:30", "weekday": "fri"}
        policy = self.service.save_policy(self.actor, payload)
        self.assertTrue(policy["schedulable"])
        self.assertEqual(policy["schedule"]["cadence"], "weekly")
        self.assertEqual(policy["schedule"]["weekday"], "fri")
        self.assertEqual(policy["schedule"]["time_of_day"], "09:30")
        self.assertEqual(policy["schedule"]["timezone"], "UTC+09:00")

    def test_schedule_rejects_bad_inputs(self):
        for bad in ({"cadence": "hourly"}, {"time_of_day": "25:00"}, {"time_of_day": "9:00"},
                    {"timezone": "Mars/Olympus"}, {"timezone": "UTC+14:01"},
                    {"timezone": "UTC-14:59"}, {"timezone": "UTC+15:00"},
                    {"timezone": "   "}, {"weekday": "funday"},
                    {"cadence": "weekly", "weekday": "noday"}, {"cadence": ["daily"]},
                    {"weekday": ["mon"]}, ["daily"]):
            payload = dict(FULL_POLICY)
            payload["schedule"] = bad
            with self.assertRaises(IdentityError) as ctx:
                self.service.save_policy(self.actor, payload)
            self.assertEqual(ctx.exception.code, "BACKUP_SCHEDULE_INVALID", bad)
        # A rejected schedule must not write a policy document.
        self.assertFalse(self.db.collection("backupPolicies").document("t1").get().exists)

    def test_legacy_policy_without_schedule_stays_daily(self):
        self.db.collection("backupPolicies").document("t1").set({
            "owner_id": "t1", "revision": 1, "enabled": True,
            "retention": {"status": "confirmed", "days": 30, "basis": "학교 기준", "manual_hold": False},
            "privacy_basis": {"status": "confirmed", "note": "개인정보 근거"},
            "school_confirmation": {"status": "confirmed", "source": "교장 승인"}})
        policy = self.service.get_policy(self.actor)
        self.assertTrue(policy["schedulable"])
        self.assertEqual(policy["schedule"]["status"], "enabled")
        self.assertEqual(policy["schedule"]["cadence"], "daily")
        self.assertEqual(policy["schedule"]["time_of_day"], "00:00")


class StorageWriteTests(unittest.TestCase):
    def setUp(self):
        self.service, self.db, self.backup, self.media = build_service()

    def test_create_only_then_idempotent_then_conflict(self):
        path = "backups/runs/" + "a" * 32 + "/fragments/00000.json"
        first = self.service._write_object_once(self.backup, path, b"payload", "application/json")
        self.assertEqual(first["bytes"], 7)
        # Same bytes at the same path is an idempotent retry after a restart.
        second = self.service._write_object_once(self.backup, path, b"payload", "application/json")
        self.assertEqual(second["sha256"], first["sha256"])
        # Different bytes at an already-committed path must never overwrite.
        with self.assertRaises(IdentityError) as ctx:
            self.service._write_object_once(self.backup, path, b"tampered", "application/json")
        self.assertEqual(ctx.exception.code, "BACKUP_UPLOAD_FAILED")
        self.assertEqual(self.backup.store[path][0], b"payload")


class TargetTests(unittest.TestCase):
    def test_reserved_and_operational_targets_rejected(self):
        for target in ("(default)", "default", "", "teachers", "classes", "backupRuns", "all", "  ",
                       "reh_teachers", "reh_(default)", "REH_Classes"):
            with self.assertRaises(IdentityError):
                validate_restore_target(target)

    def test_safe_namespace_accepted(self):
        self.assertEqual(validate_restore_target("drill1"), "drill1")
        self.assertEqual(validate_restore_target("reh_drill1"), "drill1")


class RestoreRouteTests(unittest.TestCase):
    class Handler:
        command = "POST"
        path = "/api/essay/backup-restore"

        def __init__(self):
            self.headers = {"Origin": "https://school.example"}
            self.response = None

        def cookie_value(self):
            return "teacher-session"

        def read_json(self, _limit):
            return {"run_id": "r"}

        def send_json(self, status, payload):
            self.response = (status, payload)

        def identity_error(self, error):
            raise error

    def test_live_restore_route_is_closed_outside_maintenance(self):
        handler = self.Handler()
        settings = types.SimpleNamespace(service_state="active", public_origin="https://school.example")
        called = []
        handled = dispatch_backup_route(
            handler, handler.path, settings=settings,
            identity_provider=lambda: called.append("identity"),
            backups_provider=lambda: called.append("backup"),
        )
        self.assertTrue(handled)
        self.assertEqual(handler.response[0], 409)
        self.assertEqual(handler.response[1]["code"], "RESTORE_REQUIRES_MAINTENANCE")
        self.assertEqual(called, [])

    def test_live_restore_route_requires_teacher_session_during_maintenance(self):
        handler = self.Handler()
        settings = types.SimpleNamespace(service_state="maintenance", public_origin="https://school.example")
        class Identity:
            def session(self, cookie):
                return {"id": "t1", "role": "teacher", "cookie": cookie}
        class Backup:
            def restore_missing(self, actor, payload):
                self.seen = (actor, payload)
                return {"status": "complete"}
        backup = Backup()
        handled = dispatch_backup_route(
            handler, handler.path, settings=settings,
            identity_provider=Identity, backups_provider=lambda: backup,
        )
        self.assertTrue(handled)
        self.assertEqual(handler.response, (200, {"status": "complete"}))
        self.assertEqual(backup.seen[0]["id"], "t1")
        self.assertEqual(backup.seen[1], {"run_id": "r"})

    def test_expiry_review_and_approval_routes_use_teacher_session_and_origin_gate(self):
        class Identity:
            def session(self, cookie):
                return {"id": "t1", "role": "teacher", "cookie": cookie}

        class Backup:
            def __init__(self):
                self.calls = []

            def retention_review(self, actor):
                self.calls.append(("review", actor))
                return {"items": [], "automatic_deletion": False}

            def delete_expired_backup(self, actor, payload):
                self.calls.append(("delete", actor, payload))
                return {"status": "deleted"}

        settings = types.SimpleNamespace(service_state="active", public_origin="https://school.example")
        backup = Backup()
        handler = self.Handler()
        handler.command = "GET"
        handler.path = "/api/essay/backup-expiry-review"
        handled = dispatch_backup_route(handler, handler.path, settings=settings,
                                       identity_provider=Identity, backups_provider=lambda: backup)
        self.assertTrue(handled)
        self.assertEqual(handler.response, (200, {"items": [], "automatic_deletion": False}))
        self.assertEqual(backup.calls[0][0], "review")

        handler = self.Handler()
        handler.command = "POST"
        handler.path = "/api/essay/backup-expiry-delete"
        handler.read_json = lambda _limit: {"run_id": "r", "confirmed": True}
        handled = dispatch_backup_route(handler, handler.path, settings=settings,
                                       identity_provider=Identity, backups_provider=lambda: backup)
        self.assertTrue(handled)
        self.assertEqual(handler.response, (200, {"status": "deleted"}))
        self.assertEqual(backup.calls[-1][0], "delete")

        handler = self.Handler()
        handler.command = "POST"
        handler.path = "/api/essay/backup-expiry-delete"
        handler.headers = {"Origin": "https://attacker.invalid"}
        handled = dispatch_backup_route(handler, handler.path, settings=settings,
                                       identity_provider=Identity, backups_provider=lambda: backup)
        self.assertTrue(handled)
        self.assertEqual(handler.response[0], 403)
        self.assertEqual(backup.calls[-1][0], "delete")


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.service, self.db, self.backup, self.media = build_service()
        seed(self.db, self.media)
        self.actor = {"id": "t1", "role": "teacher"}
        self.service.save_policy(self.actor, dict(FULL_POLICY))

    def _complete_run(self, key="k1"):
        result = self.service.create_backup(self.actor, {"idempotency_key": key, "deadline_seconds": 55})
        self.assertEqual(result["status"], "complete", result)
        return result["run_id"]

    def _expired_run(self, key="expired"):
        run_id = self._complete_run(key)
        now = datetime.now(timezone.utc)
        policy_ref = self.db.collection("backupPolicies").document("t1")
        policy = policy_ref.get().to_dict()
        policy["retention"] = {"status": "confirmed", "days": 1,
                               "basis": "합성 시험 보존 기준", "manual_hold": False}
        policy_ref.set(policy)
        self.db.collection("backupRuns").document(run_id).update({
            "created_at": now - timedelta(days=3),
            "completed_at": now - timedelta(days=2),
        })
        prefix = M.OBJECT_PREFIX + run_id + "/"
        for name in self.backup.store:
            if name.startswith(prefix):
                self.backup.retention_expirations[name] = now - timedelta(seconds=1)
        return run_id

    def test_expired_backup_requires_fresh_teacher_confirmation_and_deletes_only_run_objects(self):
        run_id = self._expired_run()
        review = self.service.retention_review(self.actor)
        item = next(row for row in review["items"] if row["run_id"] == run_id)
        self.assertTrue(item["ready"], item)
        self.assertFalse(review["automatic_deletion"])
        original_paths = {name for name in self.backup.store if name.startswith(M.OBJECT_PREFIX + run_id + "/")}
        self.assertTrue(original_paths)

        with self.assertRaises(IdentityError) as ctx:
            self.service.delete_expired_backup(self.actor, {
                "run_id": run_id, "plan_sha256": "0" * 64, "confirmed": True,
            })
        self.assertEqual(ctx.exception.code, "BACKUP_DELETE_PREVIEW_CHANGED")
        self.assertEqual(original_paths, {name for name in self.backup.store if name.startswith(M.OBJECT_PREFIX + run_id + "/")})

        result = self.service.delete_expired_backup(self.actor, {
            "run_id": run_id, "plan_sha256": item["plan_sha256"], "confirmed": True,
        })
        self.assertEqual(result["status"], "deleted")
        self.assertTrue(all(name not in self.backup.store for name in original_paths))
        tombstone = self.db.collection("backupRuns").document(run_id).get().to_dict()
        self.assertEqual(tombstone["deletion_status"], "complete")
        self.assertEqual(tombstone["deleted_by"], "t1")
        self.assertTrue(self.db.collection("backupRuns").document(run_id).get().exists)

    def test_expired_backup_is_blocked_by_object_retention_or_hold(self):
        run_id = self._expired_run()
        path = next(name for name in self.backup.store if name.startswith(M.OBJECT_PREFIX + run_id + "/"))
        self.backup.retention_expirations[path] = datetime.now(timezone.utc) + timedelta(days=1)
        item = next(row for row in self.service.retention_review(self.actor)["items"]
                    if row["run_id"] == run_id)
        self.assertFalse(item["ready"])
        self.assertEqual(item["reason"], "storage_retention_active")

        self.backup.retention_expirations[path] = datetime.now(timezone.utc) - timedelta(seconds=1)
        self.backup.temporary_holds.add(path)
        item = next(row for row in self.service.retention_review(self.actor)["items"]
                    if row["run_id"] == run_id)
        self.assertFalse(item["ready"])
        self.assertEqual(item["reason"], "BACKUP_STORAGE_HOLD")

    def test_expired_backup_deletion_respects_manual_hold_and_teacher_ownership(self):
        run_id = self._expired_run()
        policy_ref = self.db.collection("backupPolicies").document("t1")
        policy = policy_ref.get().to_dict()
        policy["retention"]["manual_hold"] = True
        policy_ref.set(policy)
        item = next(row for row in self.service.retention_review(self.actor)["items"]
                    if row["run_id"] == run_id)
        self.assertFalse(item["ready"])
        self.assertEqual(item["reason"], "manual_hold")

        self.db.collection("teachers").document("t2").set({"uid": "uid-t2", "active": True})
        foreign_review = self.service.retention_review({"id": "t2", "role": "teacher"})
        self.assertEqual(foreign_review["items"], [])

    def _make_partial_deletion(self):
        """Run a deletion that stops after the first object, leaving a 'partial' run."""
        run_id = self._expired_run()
        item = next(row for row in self.service.retention_review(self.actor)["items"]
                    if row["run_id"] == run_id)
        self.assertTrue(item["ready"], item)
        real_delete = FakeBlob.delete
        calls = []

        def flaky_delete(blob, if_generation_match=None):
            calls.append(blob.name)
            if len(calls) == 2:
                raise RuntimeError("synthetic storage failure")
            return real_delete(blob, if_generation_match=if_generation_match)

        with mock.patch.object(FakeBlob, "delete", flaky_delete):
            with self.assertRaises(IdentityError) as ctx:
                self.service.delete_expired_backup(self.actor, {
                    "run_id": run_id, "plan_sha256": item["plan_sha256"], "confirmed": True})
        self.assertEqual(ctx.exception.code, "BACKUP_DELETE_PARTIAL")
        run = self.db.collection("backupRuns").document(run_id).get().to_dict()
        self.assertEqual(run["deletion_status"], "partial")
        return run_id, run

    def test_expiry_objects_for_interrupted_deletion_returns_a_copy_of_stored_list(self):
        run_id, _ = self._make_partial_deletion()
        run = self.db.collection("backupRuns").document(run_id).get().to_dict()
        snapshot = copy.deepcopy(run["deletion_objects"])
        objects = self.service._backup_expiry_objects(self.backup, run, run_id)
        self.assertEqual(objects, snapshot)
        self.assertIsNot(objects, run["deletion_objects"])
        objects[0]["generation"] = "tampered"
        objects.append({"object": "x", "generation": "1"})
        self.assertEqual(run["deletion_objects"], snapshot)

    def test_interrupted_deletion_can_be_resumed_to_completion(self):
        run_id, _ = self._make_partial_deletion()
        remaining = {name for name in self.backup.store if name.startswith(M.OBJECT_PREFIX + run_id + "/")}
        self.assertTrue(remaining)
        item = next(row for row in self.service.retention_review(self.actor)["items"]
                    if row["run_id"] == run_id)
        self.assertTrue(item["ready"], item)
        result = self.service.delete_expired_backup(self.actor, {
            "run_id": run_id, "plan_sha256": item["plan_sha256"], "confirmed": True})
        self.assertEqual(result["status"], "deleted")
        self.assertFalse({name for name in self.backup.store
                          if name.startswith(M.OBJECT_PREFIX + run_id + "/")})
        run = self.db.collection("backupRuns").document(run_id).get().to_dict()
        self.assertEqual(run["deletion_status"], "complete")

    def test_missing_object_on_first_deletion_is_reported_not_crashed(self):
        run_id = self._expired_run()
        path = next(name for name in sorted(self.backup.store)
                    if name.startswith(M.OBJECT_PREFIX + run_id + "/") and "fragment" in name)
        self.backup.store.pop(path)
        run = self.db.collection("backupRuns").document(run_id).get().to_dict()
        with self.assertRaises(IdentityError) as ctx:
            self.service._backup_expiry_objects(self.backup, run, run_id)
        self.assertEqual(ctx.exception.code, "BACKUP_DELETE_OBJECT_MISSING")
        self.assertEqual(ctx.exception.status, 409)
        item = next(row for row in self.service.retention_review(self.actor)["items"]
                    if row["run_id"] == run_id)
        self.assertFalse(item["ready"])
        self.assertEqual(item["reason"], "BACKUP_DELETE_OBJECT_MISSING")

    def test_full_backup_preview_and_rehearsal(self):
        run_id = self._complete_run()
        manifest = self.service._load_manifest(
            self.service.db.collection("backupRuns").document(run_id).get().to_dict())
        self.assertEqual(manifest["status"], "complete")
        collections = {item["collection"]: item["expected_documents"] for item in manifest["scope"]["collections"]}
        self.assertIn("classes", collections)
        self.assertIn("answers", collections)
        self.assertIn("uidMappings", collections)
        self.assertEqual(collections.get("assignments"), 1)
        # Foreign teacher data never leaks in.
        self.assertFalse(any(doc_id == "a2" for doc_id in self.db.data))
        self.assertEqual(len(manifest["media"]), 2)

        preview = self.service.restore_preview(self.actor, {"run_id": run_id, "verify_hashes": True})
        self.assertFalse(preview["writes_performed"])
        self.assertTrue(preview["verification"]["verified"])
        self.assertTrue(preview["verification"]["hash_verified"])

        report = self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "drill1"})
        self.assertTrue(report["verified"], report)
        self.assertTrue(report["cleanup"]["verified"])
        self.assertEqual(report["cleanup"]["remaining_documents"], 0)
        # Fixtures are gone afterwards.
        self.assertFalse(any(path.startswith("reh_drill1") for path in self.db.data))
        self.assertFalse(any(path.startswith("rehearsal/drill1/") for path in self.media.store))

    def test_confirmed_active_restore_recovers_missing_only_and_preserves_protected_data(self):
        run_id = self._complete_run("active-restore")
        # Simulate accidental loss of one learning document and one attachment.
        self.db.collection("problems").document("p1").delete()
        self.db.collection("answers").document("ans1").delete()
        self.media.blob("attachments/att1").delete()
        preview = self.service.restore_preview(self.actor, {"run_id": run_id, "verify_hashes": True})
        plan = preview["restore_plan"]
        self.assertTrue(plan)
        self.assertFalse(plan["blocked"], plan)
        self.assertEqual(plan["overwrites"], 0)
        self.assertEqual(plan["deletions"], 0)
        self.assertEqual(plan["documents"]["missing"], 2)
        self.assertEqual(plan["media"]["missing"], 1)

        result = self.service.restore_missing(self.actor, {
            "run_id": run_id, "confirm_run_id": run_id, "plan_sha256": plan["plan_sha256"],
            "operation_id": "a" * 32,
        })
        self.assertEqual(result["status"], "complete", result)
        self.assertEqual(result["restored_documents"], 2)
        self.assertEqual(result["restored_media"], 1)
        self.assertTrue(self.db.collection("problems").document("p1").get().exists)
        self.assertTrue(self.db.collection("answers").document("ans1").get().exists)
        self.assertEqual(self.media.blob("attachments/att1").download_as_bytes(), b"attach-bytes")
        # Auth/identity records and foreign teacher data are never rewritten.
        self.assertEqual(self.db.collection("uidMappings").document("uid-t1").get().to_dict()["role"], "teacher")
        self.assertTrue(self.db.collection("classes").document("c2").get().exists)
        self.assertFalse(self.db.collection("backupRestoreLocks").document("t1").get().exists)
        operation = next(iter(self.db.collection("backupRestoreOperations").stream()))
        self.assertEqual(operation.to_dict()["status"], "complete")

    def test_active_restore_blocks_conflicts_without_overwriting(self):
        run_id = self._complete_run("active-restore-conflict")
        self.db.collection("problems").document("p1").update({"title": "새로운 현재 문항"})
        preview = self.service.restore_preview(self.actor, {"run_id": run_id, "verify_hashes": True})
        plan = preview["restore_plan"]
        self.assertTrue(plan["blocked"])
        self.assertIn("existing_data_conflict", plan["blockers"])
        with self.assertRaises(IdentityError) as ctx:
            self.service.restore_missing(self.actor, {
                "run_id": run_id, "confirm_run_id": run_id, "plan_sha256": plan["plan_sha256"],
                "operation_id": "b" * 32,
            })
        self.assertEqual(ctx.exception.code, "RESTORE_PLAN_BLOCKED")
        self.assertEqual(self.db.collection("problems").document("p1").get().to_dict()["title"], "새로운 현재 문항")

    def test_active_restore_blocks_missing_generation_pinned_media(self):
        media_ref = self.db.collection("answerMedia").document("m1")
        media_ref.update({"storage_generation": str(self.media.blob("media/m1").generation)})
        run_id = self._complete_run("active-restore-pinned-media")
        self.media.blob("media/m1").delete()
        preview = self.service.restore_preview(self.actor, {"run_id": run_id, "verify_hashes": True})
        plan = preview["restore_plan"]
        self.assertTrue(plan["blocked"])
        self.assertIn("pinned_media_generation", plan["blockers"])
        with self.assertRaises(IdentityError) as ctx:
            self.service.restore_missing(self.actor, {
                "run_id": run_id, "confirm_run_id": run_id, "plan_sha256": plan["plan_sha256"],
                "operation_id": "d" * 32,
            })
        self.assertEqual(ctx.exception.code, "RESTORE_PLAN_BLOCKED")
        self.assertFalse(self.media.blob("media/m1").exists())
        self.assertFalse(self.db.collection("backupRestoreLocks").document("t1").get().exists)

    def test_active_restore_failure_rolls_back_created_documents_and_media(self):
        run_id = self._complete_run("active-restore-rollback")
        self.db.collection("problems").document("p1").delete()
        self.db.collection("answers").document("ans1").delete()
        self.media.blob("attachments/att1").delete()
        preview = self.service.restore_preview(self.actor, {"run_id": run_id, "verify_hashes": True})
        plan = preview["restore_plan"]
        original_to_firestore = self.service._to_firestore

        def fail_on_problem(value, namespace=None):
            if isinstance(value, dict) and value.get("title") == "P":
                raise RuntimeError("synthetic failure before problem create")
            return original_to_firestore(value, namespace)

        self.service._to_firestore = fail_on_problem
        try:
            with self.assertRaises(IdentityError) as ctx:
                self.service.restore_missing(self.actor, {
                    "run_id": run_id, "confirm_run_id": run_id, "plan_sha256": plan["plan_sha256"],
                    "operation_id": "c" * 32,
                })
            self.assertEqual(ctx.exception.code, "RESTORE_ROLLED_BACK")
        finally:
            self.service._to_firestore = original_to_firestore
        self.assertFalse(self.db.collection("answers").document("ans1").get().exists)
        self.assertFalse(self.db.collection("problems").document("p1").get().exists)
        self.assertFalse(self.media.blob("attachments/att1").exists())
        self.assertFalse(self.db.collection("backupRestoreLocks").document("t1").get().exists)
        operation = next(iter(self.db.collection("backupRestoreOperations").stream()))
        self.assertEqual(operation.to_dict()["status"], "rolled_back")

    def test_backup_includes_owned_inquiry_work_and_uploaded_files(self):
        self.db.collection("inquiryActivities").document("ia1").set(
            {"class_id": "c1", "teacher_id": "t1", "title": "탐구", "entry_code": "ABC234"})
        self.db.collection("inquiryGroups").document("g1").set(
            {"activity_id": "ia1", "name": "1모둠", "status": "active"})
        self.db.collection("inquiryGroupMembers").document("ia1__s1").set(
            {"activity_id": "ia1", "group_id": "g1", "student_id": "s1", "role": "기록자"})
        self.db.collection("inquiryGroupHistory").document("hist1").set(
            {"activity_id": "ia1", "snapshot_type": "manual_assign", "data_json": "{}"})
        self.db.collection("inquirySharedNotes").document("g1").set(
            {"activity_id": "ia1", "group_id": "g1", "cards": [{"text": "합성 의견"}]})
        self.db.collection("inquiryGroupReflections").document("g1").set(
            {"activity_id": "ia1", "group_id": "g1", "collaboration_praise": "합성 칭찬"})
        self.db.collection("inquiryExitTickets").document("ia1__s1").set(
            {"activity_id": "ia1", "group_id": "g1", "student_id": "s1", "learned_new": "합성 소감"})
        self.db.collection("inquiryTeacherNotes").document("ia1__g1").set(
            {"activity_id": "ia1", "group_id": "g1", "teacher_id": "t1", "note": "합성 관찰"})
        file_bytes = b"synthetic inquiry presentation"
        file_hash = M.sha256_hex(file_bytes)
        self.db.collection("inquiryFiles").document("if1").set({
            "activity_id": "ia1", "group_id": "g1", "class_id": "c1", "file_name": "sample.pptx",
            "file_size": len(file_bytes), "sha256": file_hash, "storage_path": "inquiry_materials/if1",
            "uploader_id": "s1", "status": "active"})
        self.db.collection("inquiryFiles").document("if-deleted").set({
            "activity_id": "ia1", "group_id": "g1", "class_id": "c1", "file_name": "removed.pdf",
            "storage_path": "inquiry_materials/if-deleted", "uploader_id": "s1", "status": "deleted"})
        # A foreign-class activity and its child rows must not cross the owner boundary.
        self.db.collection("inquiryActivities").document("ia2").set(
            {"class_id": "c2", "teacher_id": "t2", "title": "다른 학급"})
        self.db.collection("inquiryGroups").document("g2").set({"activity_id": "ia2"})
        self.media.put("inquiry_materials/if1", file_bytes)

        run_id = self._complete_run("inquiry-scope")
        run = self.db.collection("backupRuns").document(run_id).get().to_dict()
        manifest = self.service._load_manifest(run)
        counts = {item["collection"]: item["expected_documents"]
                  for item in manifest["scope"]["collections"]}
        for collection in ("inquiryActivities", "inquiryGroups", "inquiryGroupMembers", "inquiryGroupHistory",
                           "inquirySharedNotes", "inquiryGroupReflections", "inquiryExitTickets",
                           "inquiryTeacherNotes"):
            self.assertEqual(counts.get(collection), 1, collection)
        self.assertEqual(counts.get("inquiryFiles"), 2)
        inquiry_media = [item for item in manifest["media"] if item["collection"] == "inquiryFiles"]
        self.assertEqual(len(inquiry_media), 1)
        self.assertEqual(inquiry_media[0]["sha256"], file_hash)
        self.assertEqual(self.service._read_object(self.backup, inquiry_media[0]["object"])[0], file_bytes)

        report = self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "inquirytest"})
        self.assertTrue(report["verified"], report)
        self.assertTrue(report["cleanup"]["verified"])
        self.assertNotIn("ia2", self.db.data)
        self.assertNotIn("g2", self.db.data)
        self.assertNotIn("rehearsal/inquirytest/inquiryFiles/if1", self.media.store)

    def test_preview_never_trusts_arbitrary_paths(self):
        run_id = self._complete_run("k2")
        with self.assertRaises(IdentityError):
            self.service.restore_preview(self.actor, {"run_id": "../../etc/passwd"})

    def test_resumable_cursor(self):
        original = self.service._advance_documents
        state = {"calls": 0}

        def stop_once(ref, run, plan, start, deadline):
            state["calls"] += 1
            if state["calls"] == 1:
                self.service._persist_documents(ref, 0, 0, run.get("cursor") or {}, {},
                                                (run.get("consistency") or {}).get("epoch"), [])
                return False
            return original(ref, run, plan, start, deadline)

        self.service._advance_documents = stop_once
        first = self.service.create_backup(self.actor, {"idempotency_key": "resume", "deadline_seconds": 55})
        self.assertEqual(first["status"], "running")
        self.assertTrue(first["resumable"])
        second = self.service.create_backup(self.actor, {"run_id": first["run_id"], "idempotency_key": "resume",
                                                         "deadline_seconds": 55})
        self.assertEqual(second["status"], "complete")
        # Re-running a completed idempotency key returns the same run unchanged.
        third = self.service.create_backup(self.actor, {"idempotency_key": "resume", "deadline_seconds": 55})
        self.assertEqual(third["run_id"], second["run_id"])
        self.assertEqual(third["status"], "complete")

    def _plan(self, run_id):
        run = self.db.collection("backupRuns").document(run_id).get().to_dict()
        payload = self.backup.store[run["plan_object"]][0]
        return json.loads(payload)

    def test_plan_task_count_tracks_scope_not_document_volume(self):
        # Task count is the number of link families that have at least one id,
        # so it is bounded by the 153 structural pairs. Adding hundreds of
        # documents grows the ID lists inside a task, not the task count.
        plan = self._plan(self._complete_run("volume-1"))
        tasks_before = len(plan["tasks"])
        ids_before = sum(len(task["ids"]) for task in plan["tasks"])
        self.assertLessEqual(tasks_before, sum(len(rule.links) for rule in S.included_rules()))
        for i in range(240):
            self.db.collection("assignments").document("bulk%03d" % i).set(
                {"class_id": "c1", "author_id": "t1", "updated_at": NOW})
            self.db.collection("answers").document("bulk%03d" % i).set(
                {"assignment_id": "bulk%03d" % i, "student_id": "s1", "updated_at": NOW})
        plan2 = self._plan(self._complete_run("volume-2"))
        self.assertEqual(len(plan2["tasks"]), tasks_before)
        self.assertGreater(sum(len(task["ids"]) for task in plan2["tasks"]), ids_before)

    def test_id_set_limit_accepts_the_boundary_and_rejects_one_more(self):
        for index in range(2, 5):
            student_id = "s%d" % index
            self.db.collection("students").document(student_id).set(
                {"uid": "uid-s%d" % index, "login": "s%dlogin" % index, "active": True, "updated_at": NOW})
            self.db.collection("uidMappings").document("uid-s%d" % index).set(
                {"app_user_id": student_id, "role": "student", "active": True})
            self.db.collection("classMemberships").document("c1__%s" % student_id).set(
                {"class_id": "c1", "student_id": student_id})
        with mock.patch.object(BP, "MAX_IDS_PER_SET", 3):
            with self.assertRaises(IdentityError) as ctx:
                self.service.create_backup(self.actor, {"idempotency_key": "boundary-too-many",
                                                         "deadline_seconds": 55})
            self.assertEqual(ctx.exception.code, "BACKUP_TOO_LARGE")
        with mock.patch.object(BP, "MAX_IDS_PER_SET", 4):
            result = self.service.create_backup(self.actor, {"idempotency_key": "boundary-ok",
                                                              "deadline_seconds": 55})
        self.assertEqual(result["status"], "complete")

    def test_concurrent_change_marks_run_stale(self):
        original = self.service._records_for_ids
        state = {}

        def mutate_on_second_read(task, ids):
            records = original(task, ids)
            key = task["collection"]
            state[key] = state.get(key, 0) + 1
            if key == "answers" and state[key] == 2 and records:
                records[0]["data"]["updated_at"] = {M.TIMESTAMP_MARK: "2099-01-01T00:00:00+00:00"}
            return records

        self.service._records_for_ids = mutate_on_second_read
        result = self.service.create_backup(self.actor, {"idempotency_key": "stale", "deadline_seconds": 55})
        self.assertEqual(result["status"], "stale")
        run = self.db.collection("backupRuns").document(result["run_id"]).get().to_dict()
        self.assertEqual(run["status"], "stale")
        self.assertIsNone(run.get("manifest_object"))

    def test_tampered_fragment_fails_preview(self):
        run_id = self._complete_run("k3")
        # Corrupt a committed fragment object in the backup bucket.
        path = next(p for p in self.backup.store if "/fragments/" in p)
        self.backup.store[path] = (b"corrupted", self.backup.store[path][1])
        preview = self.service.restore_preview(self.actor, {"run_id": run_id, "verify_hashes": True})
        self.assertFalse(preview["verification"]["verified"])
        with self.assertRaises(IdentityError):
            self.service.rehearse_restore(self.actor, {"run_id": run_id, "target_namespace": "drill2"})

    def test_run_due_is_policy_gated(self):
        result = self.service.run_due(deadline_seconds=40)
        self.assertEqual(result["started"], 1, result)
        self.assertEqual(result["runs"][0]["status"], "complete")


if __name__ == "__main__":
    unittest.main()
