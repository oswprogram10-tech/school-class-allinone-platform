"""Synthetic checks for B05 school-admin dashboard and provisioning.

Every record is in memory. No Firebase project, school roster, or real account
is read or written. The tests assert school isolation, the kept metrics,
the read-only class roster and seating view, and fail-closed provisioning.
"""
import copy
import json
import threading
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from cloud.identity import IdentityError
from cloud.school_admin import (
    ACTIVITY_DISCLAIMER,
    METRIC_DEFINITIONS,
    SchoolAdminDashboardService,
    SchoolAdminProvisioningService,
)
from cloud.school_admin_routes import dispatch_school_admin_route


class MockSnapshot:
    def __init__(self, doc_id, data, exists=True, col_ref=None):
        self.id = doc_id
        self._data = copy.deepcopy(data) if data is not None else None
        self.exists = exists
        self.reference = MockDocumentReference(col_ref, doc_id) if col_ref else None

    def to_dict(self):
        return copy.deepcopy(self._data) if self._data is not None else None


class MockDocumentReference:
    def __init__(self, col_ref, doc_id):
        self.col_ref = col_ref
        self.id = doc_id

    def get(self, transaction=None):
        return self.col_ref._get_snapshot(self.id)

    def set(self, data):
        self.col_ref._set_data(self.id, data)

    def create(self, data):
        if self.id in self.col_ref._docs:
            raise AssertionError("create must not overwrite an existing document")
        self.col_ref._set_data(self.id, data)

    def update(self, data):
        self.col_ref._update_data(self.id, data)


class MockQuery:
    """Minimal Firestore query double, including keyset pagination."""

    def __init__(self, col_ref, filters=None, order_field=None,
                 page_limit=None, after_id=None):
        self.col_ref = col_ref
        self.filters = filters or []
        self.order_field = order_field
        self.page_limit = page_limit
        self.after_id = after_id

    def where(self, field, op, value):
        return MockQuery(self.col_ref, self.filters + [(field, op, value)],
                         self.order_field, self.page_limit, self.after_id)

    def order_by(self, field, direction=None):
        return MockQuery(self.col_ref, self.filters, field,
                         self.page_limit, self.after_id)

    def limit(self, count):
        return MockQuery(self.col_ref, self.filters, self.order_field,
                         count, self.after_id)

    def start_after(self, snapshot):
        # Firestore accepts a snapshot/document; the service passes the last
        # row of the previous page.
        return MockQuery(self.col_ref, self.filters, self.order_field,
                         self.page_limit, snapshot.id)

    def stream(self):
        rows = [(doc_id, data) for doc_id, data in list(self.col_ref._docs.items())
                if all(data.get(field) == value for field, _, value in self.filters)]
        if self.order_field:
            rows.sort(key=lambda item: item[0])
        if self.after_id is not None:
            rows = [row for row in rows if row[0] > self.after_id]
        if self.page_limit is not None:
            rows = rows[:self.page_limit]
        for doc_id, data in rows:
            yield MockSnapshot(doc_id, data, exists=True, col_ref=self.col_ref)


class MockCollectionReference:
    def __init__(self, db, name):
        self.db = db
        self.name = name
        self._docs = {}

    def document(self, doc_id=None):
        return MockDocumentReference(self, str(doc_id or uuid.uuid4().hex))

    def _get_snapshot(self, doc_id):
        if doc_id in self._docs:
            return MockSnapshot(doc_id, self._docs[doc_id], exists=True, col_ref=self)
        return MockSnapshot(doc_id, None, exists=False, col_ref=self)

    def _set_data(self, doc_id, data):
        self._docs[doc_id] = copy.deepcopy(data)
        self.db.revision += 1

    def _update_data(self, doc_id, data):
        self._docs.setdefault(doc_id, {}).update(copy.deepcopy(data))
        self.db.revision += 1

    def where(self, field, op, value):
        return MockQuery(self, [(field, op, value)])

    def stream(self):
        for doc_id, data in list(self._docs.items()):
            yield MockSnapshot(doc_id, data, exists=True, col_ref=self)


class MockTransaction:
    def __init__(self, db):
        self.db = db
        self._actions = []

    def set(self, ref, data):
        self._actions.append(("set", ref, data))

    def update(self, ref, data):
        self._actions.append(("update", ref, data))

    def create(self, ref, data):
        self._actions.append(("create", ref, data))

    def commit(self):
        saved = {name: copy.deepcopy(col._docs) for name, col in self.db._cols.items()}
        try:
            for action, ref, data in self._actions:
                if action == "create":
                    ref.create(data)
                elif action == "set":
                    ref.set(data)
                else:
                    ref.update(data)
        except Exception:
            for name, col in self.db._cols.items():
                col._docs = saved.get(name, {})
            raise
        finally:
            self._actions.clear()


class MockFirestore:
    def __init__(self):
        self._cols = {}
        self.revision = 0
        self.lock = threading.RLock()

    def collection(self, name):
        if name not in self._cols:
            self._cols[name] = MockCollectionReference(self, name)
        return self._cols[name]

    def transaction(self, max_attempts=5):
        return MockTransaction(self)


class FakeTransactionalIdentity:
    app = object()

    def __init__(self, db):
        self.db = db

    @property
    def _transactional(self):
        def decorator(fn):
            def wrapper(*args, **kwargs):
                transaction = args[0]
                with self.db.lock:
                    for _ in range(5):
                        transaction._actions.clear()
                        revision = self.db.revision
                        result = fn(*args, **kwargs)
                        if revision != self.db.revision:
                            continue
                        transaction.commit()
                        return result
                    raise IdentityError("동시 변경이 감지되었습니다.", 409, "CONCURRENCY_CONFLICT")
            return wrapper
        return decorator


class FakeAuth:
    UserNotFoundError = type("UserNotFoundError", (Exception,), {})

    def __init__(self):
        self.by_email = {}
        self.disabled = {}
        self.revoked = []
        self.created = []

    def get_user_by_email(self, email, app=None):
        if email not in self.by_email:
            raise self.UserNotFoundError()
        return self.by_email[email]

    def create_user(self, uid=None, email=None, email_verified=False, app=None):
        user = SimpleNamespace(uid=uid or "synthetic-uid-" + str(len(self.created) + 1), email=email)
        self.by_email[email] = user
        self.created.append(email)
        return user

    def update_user(self, uid, disabled=False, app=None):
        self.disabled[uid] = disabled

    def generate_password_reset_link(self, email, app=None):
        return "https://example.invalid/reset/" + email

    def revoke_refresh_tokens(self, uid, app=None):
        self.revoked.append(uid)


def make_identity(db, auth=None):
    identity = FakeTransactionalIdentity(db)
    identity.auth = auth or FakeAuth()
    return identity


def seed_common(db):
    now = datetime.now(timezone.utc)
    db.collection("schools").document("school-a").set(
        {"school_id": "school-a", "name": "합성초등학교", "status": "active"})
    db.collection("schools").document("school-b").set(
        {"school_id": "school-b", "name": "다른초등학교", "status": "active"})
    db.collection("schoolAdminMemberships").document("admin-a").set({
        "schema_version": 1, "admin_id": "admin-a", "uid": "uid-admin-a",
        "school_id": "school-a", "state": "active", "display_name": "합성 관리자",
        "email": "admin-a@example.invalid", "revision": 1,
    })
    db.collection("schoolAdminMemberships").document("admin-b").set({
        "schema_version": 1, "admin_id": "admin-b", "uid": "uid-admin-b",
        "school_id": "school-b", "state": "active", "display_name": "다른 관리자",
        "email": "admin-b@example.invalid", "revision": 1,
    })
    for index in range(5):
        teacher_id = f"teacher-{index}"
        db.collection("teachers").document(teacher_id).set(
            {"uid": f"uid-{teacher_id}", "active": True, "name": f"합성교사{index}"})
        db.collection("schoolMemberships").document(f"sm-{index}").set({
            "school_id": "school-a", "teacher_id": teacher_id, "state": "active"})
    return now


def seed_class(db, class_id, school_id, name, owner="teacher-0", grade="5", section="1"):
    db.collection("classes").document(class_id).set({
        "id": class_id, "school_id": school_id, "name": name, "owner_id": owner,
        "grade": grade, "section": section, "active": True})
    return class_id


def seed_students(db, class_id, prefix, count, active=True):
    ids = []
    for index in range(count):
        student_id = f"{prefix}-{index}"
        db.collection("students").document(student_id).set({
            "uid": student_id, "name": f"합성학생-{prefix}-{index}", "active": active})
        db.collection("classMemberships").document(f"{class_id}__{student_id}").set({
            "class_id": class_id, "student_id": student_id, "active": True, "number": str(index + 1)})
        ids.append(student_id)
    return ids


def seed_assignment(db, assignment_id, class_id, created_at, status="published"):
    db.collection("assignments").document(assignment_id).set({
        "id": assignment_id, "class_id": class_id, "status": status, "created_at": created_at})
    return assignment_id


def seed_answers(db, assignment_id, student_ids, status="submitted", submitted_at=None):
    for index, student_id in enumerate(student_ids):
        db.collection("answers").document(f"{assignment_id}__{student_id}").set({
            "id": f"{assignment_id}__{student_id}", "assignment_id": assignment_id,
            "student_id": student_id, "submission_status": status,
            "submitted_at": submitted_at, "index": index})


def seed_games(db, class_id, student_ids, count, created_at):
    for index in range(count):
        student_id = student_ids[index % len(student_ids)]
        db.collection("gameActivityLogs").document(f"game-{class_id}-{index}").set({
            "class_id": class_id, "student_id": student_id, "created_at": created_at})


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.now = seed_common(self.db)
        self.identity = make_identity(self.db)
        self.service = SchoolAdminDashboardService(self.identity)

        seed_class(self.db, "class-a1", "school-a", "5학년 1반")
        seed_class(self.db, "class-a2", "school-a", "5학년 2반", grade="5", section="2")
        seed_class(self.db, "class-b1", "school-b", "다른학교 1반", owner="teacher-b")

        self.a1 = seed_students(self.db, "class-a1", "a1", 5)
        seed_students(self.db, "class-a2", "a2", 3)
        seed_students(self.db, "class-b1", "b1", 5)

        self.recent = self.now - timedelta(days=1)
        self.older = self.now - timedelta(days=15)
        seed_assignment(self.db, "assignment-recent", "class-a1", self.recent)
        seed_assignment(self.db, "assignment-older", "class-a1", self.older, status="closed")
        seed_assignment(self.db, "assignment-draft", "class-a1", self.recent, status="draft")
        seed_assignment(self.db, "assignment-b", "class-b1", self.recent)

        seed_answers(self.db, "assignment-recent", self.a1, submitted_at=self.recent)
        draft_ids = self.a1[:2]
        seed_answers(self.db, "assignment-recent-draft", self.a1, status="draft")
        seed_answers(self.db, "assignment-older", self.a1, submitted_at=self.older)
        seed_answers(self.db, "assignment-b", ["b1-0", "b1-1", "b1-2", "b1-3", "b1-4"],
                     submitted_at=self.recent)

        seed_games(self.db, "class-a1", self.a1, 6, self.recent)
        seed_games(self.db, "class-a2", ["a2-0"], 3, self.recent)

    def admin(self, admin_id="admin-a", school_id="school-a"):
        return {"id": admin_id, "role": "school_admin", "school_id": school_id}

    def test_rejects_teacher_and_school_mismatch(self):
        with self.assertRaises(IdentityError) as raised:
            self.service.dashboard({"id": "teacher-0", "role": "teacher"})
        self.assertEqual(raised.exception.code, "SCHOOL_ADMIN_REQUIRED")

        with self.assertRaises(IdentityError) as raised:
            self.service.dashboard({"id": "admin-a", "role": "school_admin",
                                    "school_id": "school-b"})
        self.assertEqual(raised.exception.code, "SCHOOL_ADMIN_REQUIRED")

    def test_school_isolation_and_no_student_level_fields(self):
        school_a = self.service.dashboard(self.admin(), 28)
        school_b = self.service.dashboard(self.admin("admin-b", "school-b"), 28)

        self.assertEqual({row["name"] for row in school_a["classes"]},
                         {"5학년 1반", "5학년 2반"})
        self.assertEqual({row["name"] for row in school_b["classes"]},
                         {"다른학교 1반"})
        encoded = json.dumps(school_a, ensure_ascii=False)
        for student_name in ("합성학생-a1-0", "합성학생-a2-0", "합성학생-b1-0"):
            self.assertNotIn(student_name, encoded)
        for forbidden in ("student_id", "uid", "login", "answers"):
            self.assertNotIn(forbidden, encoded)

    def test_only_kept_metrics_and_no_submission_reads(self):
        reads = []
        original = self.db.collection

        def tracking(name):
            reads.append(name)
            return original(name)

        with patch.object(self.db, "collection", side_effect=tracking):
            month = self.service.dashboard(self.admin(), 28)
        self.assertNotIn("answers", reads)
        self.assertEqual(set(month["metrics"]), {
            "active_classes", "active_teachers", "active_students",
            "assignments_published", "game_events"})
        self.assertEqual(set(month["classes"][0]), {
            "id", "name", "grade", "section", "student_count",
            "assignments_published", "game_events", "incomplete"})
        self.assertEqual(set(month["trend"][0]), {"start", "end", "assignments_published"})
        self.assertNotIn("privacy", month)

    def test_period_filters_assignments_and_reports_trend(self):
        week = self.service.dashboard(self.admin(), 7)
        month = self.service.dashboard(self.admin(), 28)

        self.assertTrue(week["complete"])
        self.assertEqual(week["metrics"]["assignments_published"], 1)
        self.assertEqual(month["metrics"]["assignments_published"], 2)
        trend_total = sum(bucket["assignments_published"] for bucket in month["trend"])
        self.assertEqual(trend_total, month["metrics"]["assignments_published"])
        self.assertEqual(len(month["trend"]), 4)

    def test_small_classes_are_listed_and_totals_are_exact(self):
        month = self.service.dashboard(self.admin(), 28)
        self.assertEqual(month["metrics"]["active_classes"], 2)
        self.assertEqual(month["metrics"]["active_teachers"], 5)
        self.assertEqual(month["metrics"]["active_students"], 8)
        self.assertEqual(month["metrics"]["game_events"], 9)
        rows = {row["name"]: row for row in month["classes"]}
        self.assertEqual(rows["5학년 2반"]["student_count"], 3)
        self.assertEqual(rows["5학년 2반"]["game_events"], 3)
        self.assertEqual(rows["5학년 1반"]["assignments_published"], 2)
        self.assertEqual(rows["5학년 1반"]["id"], "class-a1")

    def test_pagination_reads_every_in_period_assignment(self):
        db = MockFirestore()
        now = seed_common(db)
        identity = make_identity(db)
        seed_class(db, "paged", "school-a", "페이지반")
        seed_students(db, "paged", "paged", 5)
        created = now - timedelta(days=1)
        for index in range(5):
            seed_assignment(db, f"paged-assignment-{index}", "paged", created)

        with patch("cloud.school_admin.ASSIGNMENT_PAGE_SIZE", 2):
            result = SchoolAdminDashboardService(identity).dashboard(
                {"id": "admin-a", "role": "school_admin", "school_id": "school-a"}, 7)

        # All five assignments are counted across pages; the small page size
        # must not behave like a scan cap.
        self.assertTrue(result["complete"])
        self.assertEqual(result["metrics"]["assignments_published"], 5)
        self.assertEqual(sum(bucket["assignments_published"] for bucket in result["trend"]), 5)

    def test_incomplete_scan_is_marked_instead_of_returning_a_total(self):
        db = MockFirestore()
        now = seed_common(db)
        identity = make_identity(db)
        seed_class(db, "crowded", "school-a", "과제많은반")
        seed_students(db, "crowded", "crowded", 5)
        created = now - timedelta(days=1)
        for index in range(3):
            seed_assignment(db, f"crowded-assignment-{index}", "crowded", created)

        with patch("cloud.school_admin.MAX_ASSIGNMENTS_SCANNED", 2):
            result = SchoolAdminDashboardService(identity).dashboard(
                {"id": "admin-a", "role": "school_admin", "school_id": "school-a"}, 7)

        self.assertFalse(result["complete"])
        self.assertTrue(result["warnings"])
        self.assertIsNone(result["metrics"]["assignments_published"])
        row = result["classes"][0]
        self.assertTrue(row["incomplete"])
        self.assertIsNone(row["assignments_published"])
        self.assertEqual(row["student_count"], 5)
        self.assertTrue(all(bucket["assignments_published"] is None for bucket in result["trend"]))

    def test_class_detail_returns_roster_and_seating_read_only(self):
        self.db.collection("seatingPlans").document("class-a1").set({
            "layout": {"rows": 2, "cols": 3, "blocked": ["2-3"]},
            "assignments": [{"student_id": "a1-0", "row": 1, "col": 1},
                            {"student_id": "a1-1", "row": 1, "col": 2},
                            {"student_id": "gone", "row": 2, "col": 1}],
            "groups": [{"id": "g1", "name": "1모둠", "student_ids": ["a1-0", "a1-1", "gone"]}],
            "updated_at": self.recent,
        })
        detail = self.service.class_detail(self.admin(), "class-a1")
        self.assertEqual(detail["class"]["name"], "5학년 1반")
        self.assertEqual([row["name"] for row in detail["students"]],
                         [f"합성학생-a1-{index}" for index in range(5)])
        self.assertEqual(detail["students"][0]["number"], "1")
        seating = detail["seating"]
        self.assertEqual(seating["layout"], {"rows": 2, "cols": 3, "blocked": ["2-3"]})
        self.assertEqual([seat["name"] for seat in seating["seats"]],
                         ["합성학생-a1-0", "합성학생-a1-1"])
        self.assertEqual(len(seating["groups"][0]["members"]), 2)
        encoded = json.dumps(detail, ensure_ascii=False)
        for forbidden in ("student_id", "\"a1-0\"", "uid", "gone"):
            self.assertNotIn(forbidden, encoded)
        audits = [doc.to_dict() for doc in self.db.collection("auditLogs").stream()]
        self.assertEqual([(row["action"], row["target_id"], row["actor_id"]) for row in audits],
                         [("school_admin.class_detail.read", "class-a1", "admin-a")])

    def test_class_detail_without_plan_and_school_isolation(self):
        detail = self.service.class_detail(self.admin(), "class-a2")
        self.assertIsNone(detail["seating"])
        self.assertEqual(len(detail["students"]), 3)
        for class_id in ("class-b1", "missing", "../x"):
            with self.assertRaises(IdentityError) as raised:
                self.service.class_detail(self.admin(), class_id)
            self.assertIn(raised.exception.status, (400, 404))
        with self.assertRaises(IdentityError) as raised:
            self.service.class_detail({"id": "teacher-0", "role": "teacher"}, "class-a1")
        self.assertEqual(raised.exception.code, "SCHOOL_ADMIN_REQUIRED")

    def test_historical_scan_cap_withholds_incomplete_totals(self):
        db = MockFirestore()
        now = seed_common(db)
        identity = make_identity(db)
        seed_class(db, "history", "school-a", "오래된 자료가 많은 반")
        seed_students(db, "history", "history", 5)
        # Document IDs deliberately put old records before a recent one.
        for index in range(3):
            seed_assignment(db, f"old-{index}", "history", now - timedelta(days=120))
        seed_assignment(db, "recent", "history", now - timedelta(days=1))
        with patch("cloud.school_admin.MAX_ASSIGNMENT_DOCUMENTS_SCANNED", 2), \
             patch("cloud.school_admin.ASSIGNMENT_PAGE_SIZE", 2):
            result = SchoolAdminDashboardService(identity).dashboard(
                {"id": "admin-a", "role": "school_admin", "school_id": "school-a"}, 7)
        self.assertFalse(result["complete"])
        self.assertIsNone(result["metrics"]["assignments_published"])
        self.assertIsNone(result["classes"][0]["assignments_published"])
        self.assertTrue(result["warnings"])

    def test_historical_scan_at_exact_limit_stays_complete(self):
        db = MockFirestore()
        now = seed_common(db)
        identity = make_identity(db)
        seed_class(db, "exact", "school-a", "정확히 상한인 반")
        seed_students(db, "exact", "exact", 5)
        for index in range(2):
            seed_assignment(db, f"old-{index}", "exact", now - timedelta(days=120))
        with patch("cloud.school_admin.MAX_ASSIGNMENT_DOCUMENTS_SCANNED", 2), \
             patch("cloud.school_admin.ASSIGNMENT_PAGE_SIZE", 2):
            result = SchoolAdminDashboardService(identity).dashboard(
                {"id": "admin-a", "role": "school_admin", "school_id": "school-a"}, 7)
        self.assertTrue(result["complete"])
        self.assertEqual(result["metrics"]["assignments_published"], 0)

    def test_definitions_and_game_disclaimer_are_explicit(self):
        result = self.service.dashboard(self.admin(), 7)
        self.assertEqual(set(result["definitions"]), set(METRIC_DEFINITIONS))
        self.assertIn("출결", result["disclaimer"])
        self.assertIn("로그인", result["disclaimer"])
        self.assertEqual(result["disclaimer"], ACTIVITY_DISCLAIMER)
        self.assertIn("자기보고", result["definitions"]["game_events"])

    def test_period_must_be_supported(self):
        for value in (0, 1, 30, "abc", True):
            with self.assertRaises(IdentityError) as raised:
                self.service.dashboard(self.admin(), value)
            self.assertEqual(raised.exception.code, "INVALID_PERIOD")

    def test_cloud_dashboard_checks_authoritative_school_status(self):
        self.identity.settings = SimpleNamespace(mode="cloud", admin_api_url="https://admin.example.invalid")
        with patch("cloud.school_admin.AdminApplicationBridge") as bridge:
            bridge.return_value.school_admin_status.return_value = {"school_id": "school-a", "status": "archived"}
            with self.assertRaises(IdentityError) as raised:
                self.service.dashboard(self.admin(), 7)
            self.assertEqual(raised.exception.code, "SCHOOL_MEMBERSHIP_UNAVAILABLE")
            bridge.return_value.school_admin_status.return_value = {"school_id": "school-a", "status": "enrollment_closed"}
            self.assertEqual(self.service.dashboard(self.admin(), 7)["school"]["name"], "합성초등학교")
            bridge.return_value.school_admin_status.side_effect = IdentityError("연결 실패", 503, "SCHOOL_REGISTRY_UNAVAILABLE")
            with self.assertRaises(IdentityError) as raised:
                self.service.dashboard(self.admin(), 7)
            self.assertEqual(raised.exception.code, "SCHOOL_REGISTRY_UNAVAILABLE")


class ProvisioningTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        seed_common(self.db)
        self.auth = FakeAuth()
        self.identity = make_identity(self.db, self.auth)
        self.service = SchoolAdminProvisioningService(self.identity)

    def test_new_admin_gets_distinct_role_and_membership(self):
        result = self.service.provision({
            "email": "new-admin@example.invalid", "name": "신규 관리자",
            "school_id": "school-a"})

        self.assertEqual(result["state"], "active")
        self.assertEqual(result["school_id"], "school-a")
        uid = self.auth.by_email["new-admin@example.invalid"].uid
        mapping = self.db.collection("uidMappings").document(uid).get().to_dict()
        self.assertEqual(mapping["role"], "school_admin")
        self.assertTrue(mapping["active"])
        admin_id = mapping["app_user_id"]
        membership = self.db.collection("schoolAdminMemberships").document(admin_id).get().to_dict()
        self.assertEqual(membership["school_id"], "school-a")
        self.assertEqual(membership["state"], "active")
        self.assertFalse(self.auth.disabled[uid])

    def test_existing_teacher_account_is_never_upgraded(self):
        self.db.collection("uidMappings").document("uid-teacher").set({
            "role": "teacher", "app_user_id": "teacher-0", "active": True})
        self.auth.by_email["teacher@example.invalid"] = SimpleNamespace(
            uid="uid-teacher", email="teacher@example.invalid")

        with self.assertRaises(IdentityError) as raised:
            self.service.provision({"email": "teacher@example.invalid",
                                    "name": "교사", "school_id": "school-a"})
        self.assertEqual(raised.exception.code, "ACCOUNT_ROLE_CONFLICT")
        self.assertEqual(
            self.db.collection("uidMappings").document("uid-teacher").get().to_dict()["role"],
            "teacher")
        self.assertFalse(any(snapshot.to_dict()["role"] == "school_admin"
                             for snapshot in self.db.collection("uidMappings").stream()))

    def test_unmapped_existing_account_is_not_adopted(self):
        self.auth.by_email["operator@example.invalid"] = SimpleNamespace(
            uid="existing-operator-uid", email="operator@example.invalid")
        with self.assertRaises(IdentityError) as raised:
            self.service.provision({"email": "operator@example.invalid",
                                    "name": "운영자", "school_id": "school-a"})
        self.assertEqual(raised.exception.code, "ACCOUNT_ROLE_CONFLICT")
        self.assertFalse(self.db.collection("uidMappings").document("existing-operator-uid").get().exists)

    def test_setup_email_is_sent_only_when_requested(self):
        sent = []
        self.identity._auth_request = lambda action, body: sent.append((action, body)) or {}
        quiet = self.service.provision({"email": "quiet@example.invalid", "name": "관리자", "school_id": "school-a"})
        self.assertEqual(quiet["setup_email_status"], "not_requested")
        self.assertEqual(sent, [])
        mailed = self.service.provision({"email": "Mailed@Example.invalid", "name": "관리자",
                                         "school_id": "school-a", "send_setup_email": True})
        self.assertEqual(mailed["setup_email_status"], "sent")
        self.assertEqual(sent, [("sendOobCode", {"requestType": "PASSWORD_RESET",
                                                 "email": "mailed@example.invalid"})])
        self.assertTrue(mailed["setup_url"])

    def test_setup_email_failure_still_issues_the_account(self):
        def failing(action, body):
            raise IdentityError("잠시 후 다시 시도해 주세요.", 429, "RATE_LIMITED")
        self.identity._auth_request = failing
        result = self.service.provision({"email": "busy@example.invalid", "name": "관리자",
                                         "school_id": "school-a", "send_setup_email": True})
        self.assertEqual((result["state"], result["setup_email_status"]), ("active", "failed"))
        self.assertEqual(result["setup_link_status"], "ready")

    def test_retry_reuses_only_the_same_school_admin(self):
        payload = {"email": "repeat@example.invalid", "name": "관리자", "school_id": "school-a"}
        first = self.service.provision(payload)
        second = self.service.provision(payload)
        self.assertEqual(first["admin_id"], second["admin_id"])
        self.assertEqual(len(self.auth.created), 1)
        with self.assertRaises(IdentityError):
            self.service.provision({**payload, "school_id": "school-b"})

    def test_registry_can_create_missing_school_projection(self):
        result = self.service.provision({"email": "new-school@example.invalid", "name": "관리자",
                                         "school_id": "new-school", "school_name": "새 학교"})
        self.assertEqual(result["school_id"], "new-school")
        self.assertEqual(self.db.collection("schools").document("new-school").get().to_dict()["name"], "새 학교")

    def test_list_is_school_scoped(self):
        self.service.provision({"email": "one@example.invalid", "name": "관리자1", "school_id": "school-a"})
        self.service.provision({"email": "two@example.invalid", "name": "관리자2", "school_id": "school-b"})
        result = self.service.list_admins({"school_id": "school-a"})
        emails = [x["email"] for x in result["admins"]]
        self.assertIn("one@example.invalid", emails)
        self.assertNotIn("two@example.invalid", emails)

    def test_deactivated_account_cannot_be_reactivated_by_retry(self):
        payload = {"email": "revoked@example.invalid", "name": "관리자", "school_id": "school-a"}
        result = self.service.provision(payload)
        self.service.deactivate({"admin_id": result["admin_id"], "school_id": "school-a"})
        with self.assertRaises(IdentityError) as raised:
            self.service.provision(payload)
        self.assertEqual(raised.exception.code, "SCHOOL_ADMIN_DISABLED")

    def test_deactivation_disables_mapping_and_firebase_user(self):
        created = self.service.provision({
            "email": "admin-deactivate@example.invalid", "name": "해제 관리자",
            "school_id": "school-a"})
        result = self.service.deactivate({
            "admin_id": created["admin_id"], "school_id": "school-a"})

        self.assertEqual(result["state"], "disabled")
        uid = self.auth.by_email["admin-deactivate@example.invalid"].uid
        mapping = self.db.collection("uidMappings").document(uid).get().to_dict()
        membership = self.db.collection("schoolAdminMemberships").document(
            created["admin_id"]).get().to_dict()
        self.assertFalse(mapping["active"])
        self.assertEqual(membership["state"], "disabled")
        self.assertTrue(self.auth.disabled[uid])
        self.assertEqual(self.auth.revoked, [uid])

    def test_deactivation_rejects_non_admin_mapping(self):
        self.db.collection("schoolAdminMemberships").document("admin-x").set({
            "admin_id": "admin-x", "uid": "uid-teacher", "school_id": "school-a",
            "state": "active", "revision": 1})
        self.db.collection("uidMappings").document("uid-teacher").set({
            "role": "teacher", "app_user_id": "teacher-0", "active": True})

        with self.assertRaises(IdentityError) as raised:
            self.service.deactivate({"admin_id": "admin-x", "school_id": "school-a"})
        self.assertEqual(raised.exception.code, "ACCOUNT_ROLE_CONFLICT")

    def test_school_must_be_active(self):
        with self.assertRaises(IdentityError) as raised:
            self.service.provision({"email": "a@example.invalid", "name": "관리자",
                                    "school_id": "missing-school"})
        self.assertEqual(raised.exception.code, "SCHOOL_NOT_FOUND")
        self.assertEqual(self.auth.created, [])


class MockHandler:
    def __init__(self, command, path, headers=None, body=None, cookie=""):
        self.command = command
        self.path = path
        self.headers = headers or {}
        self.body = body
        self._cookie = cookie
        self.status = None
        self.response = None
        self.response_headers = None

    def cookie_value(self):
        return self._cookie

    def read_json(self, limit=16 * 1024):
        return self.body

    def send_json(self, status, payload, headers=None):
        self.status = status
        self.response = payload
        self.response_headers = headers

    def identity_error(self, error):
        self.send_json(getattr(error, "status", 500),
                       {"error": str(error), "code": getattr(error, "code", "SERVER_ERROR")})


class RouteTests(unittest.TestCase):
    def test_provisioning_fails_closed_without_oidc_configuration(self):
        called = []
        settings = SimpleNamespace(mode="cloud", public_origin="https://example.test",
                                   admin_service_account_email="", service_url="")
        handler = MockHandler("POST", "/api/internal/admin/school-admins",
                              body={"email": "x@example.invalid"})

        handled = dispatch_school_admin_route(
            handler, "/api/internal/admin/school-admins", settings=settings,
            identity_provider=lambda: called.append("identity"),
            dashboard_provider=lambda: None,
            provisioning_provider=lambda: called.append("provisioning"))

        self.assertTrue(handled)
        self.assertEqual(handler.status, 503)
        self.assertEqual(handler.response["code"], "ADMIN_DIRECTORY_UNAVAILABLE")
        self.assertEqual(called, [])

    def test_maintenance_blocks_new_assignment_before_any_write(self):
        called = []
        handler = MockHandler("POST", "/api/internal/admin/school-admins",
                              body={"action": "provision"})
        dispatch_school_admin_route(
            handler, "/api/internal/admin/school-admins",
            settings=SimpleNamespace(mode="emulator", service_state="maintenance"),
            identity_provider=lambda: None, dashboard_provider=lambda: None,
            provisioning_provider=lambda: called.append("provider"))
        self.assertEqual(handler.status, 503)
        self.assertEqual(handler.response["code"], "MAINTENANCE_READ_ONLY")
        self.assertEqual(called, [])

    def test_dashboard_route_uses_selected_period(self):
        seen = {}

        class FakeDashboard:
            def dashboard(self, actor, days):
                seen["actor"] = actor
                seen["days"] = days
                return {"ok": True}

        actor = {"id": "admin-a", "role": "school_admin", "school_id": "school-a"}
        identity = SimpleNamespace(session=lambda cookie: actor)
        handler = MockHandler("GET", "/api/essay/school-admin/dashboard?days=90",
                              cookie="session")
        handled = dispatch_school_admin_route(
            handler, "/api/essay/school-admin/dashboard",
            settings=SimpleNamespace(mode="emulator", public_origin="https://example.test"),
            identity_provider=lambda: identity,
            dashboard_provider=lambda: FakeDashboard(),
            provisioning_provider=lambda: None)

        self.assertTrue(handled)
        self.assertEqual(handler.status, 200)
        self.assertEqual(seen["days"], "90")
        self.assertEqual(seen["actor"], actor)


if __name__ == "__main__":
    unittest.main()
