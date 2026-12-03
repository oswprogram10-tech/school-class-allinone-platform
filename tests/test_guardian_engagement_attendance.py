"""Synthetic tests for B02 guardian messaging, B03 notices, and B04 attendance.

All records are in-memory. No external provider, Firebase project, or real
student data is touched. The AI translation path uses a stub mixin and a
patched transport so the test can assert the exact outbound payload.
"""
import copy
import json
import pathlib
import threading
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from cloud.attendance import DISCLAIMER as ATTENDANCE_DISCLAIMER, AttendanceService, today_kst
from cloud.attendance_routes import dispatch_attendance_route
from cloud.backup_scope import included_rules, validate_coverage
from cloud.evaluation_ai import EvaluationAIMixin
from cloud.evaluation_materials import _expired_guardian_engagement
from cloud.evaluation_retention_logic import retention_deletion_preview_hash
from cloud.guardian_engagement import GuardianEngagementService
from cloud.guardian_portal import GuardianPortalService
from cloud.guardian_routes import dispatch_guardian_route
from cloud.identity import IdentityError

ROOT = pathlib.Path(__file__).resolve().parents[1]


# ==============================================================================
# In-memory Firestore stand-in
# ==============================================================================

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

    def delete(self):
        self.col_ref._delete_data(self.id)


class MockQuery:
    def __init__(self, col_ref, filters=None):
        self.col_ref = col_ref
        self.filters = filters or []

    def where(self, field, op, value):
        return MockQuery(self.col_ref, self.filters + [(field, op, value)])

    def stream(self, transaction=None):
        for doc_id, data in list(self.col_ref._docs.items()):
            if all(self._matches(data, field, op, value) for field, op, value in self.filters):
                yield MockSnapshot(doc_id, data, exists=True, col_ref=self.col_ref)

    @staticmethod
    def _matches(data, field, op, value):
        current = data.get(field)
        if op == "==":
            return current == value
        if op == "in":
            return current in value
        raise AssertionError("unsupported mock operator: " + op)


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

    def _delete_data(self, doc_id):
        self._docs.pop(doc_id, None)
        self.db.revision += 1

    def where(self, field, op, value):
        return MockQuery(self, [(field, op, value)])

    def stream(self):
        for doc_id, data in list(self._docs.items()):
            yield MockSnapshot(doc_id, data, exists=True, col_ref=self)


class MockBatch:
    def __init__(self, db):
        self.db = db
        self._actions = []

    def set(self, ref, data, merge=False):
        self._actions.append(("update" if merge else "set", ref, data))

    def update(self, ref, data):
        self._actions.append(("update", ref, data))

    def create(self, ref, data):
        self._actions.append(("create", ref, data))

    def delete(self, ref):
        self._actions.append(("delete", ref, None))

    def commit(self):
        saved = {name: copy.deepcopy(col._docs) for name, col in self.db._cols.items()}
        try:
            for act, ref, data in self._actions:
                if act == "create":
                    ref.create(data)
                elif act == "set":
                    ref.set(data)
                elif act == "update":
                    ref.update(data)
                else:
                    ref.delete()
        except Exception:
            for name, col in self.db._cols.items():
                col._docs = saved.get(name, {})
            raise
        finally:
            self._actions.clear()


class MockTransaction(MockBatch):
    def record_read(self):
        if self._actions:
            raise AssertionError("reads must precede writes in a transaction")

    def get(self, ref):
        return ref.get(transaction=self)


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


class MockIdentityService:
    """Mirror the real uidMappings -> teachers authorization chain."""

    def __init__(self, db):
        self.db = db
        self._sessions = {}
        self.settings = None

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

    def session(self, cookie):
        if cookie in self._sessions:
            return copy.deepcopy(self._sessions[cookie])
        raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

    def authorize_teacher_class(self, uid, class_id, action="read", subject=None, roster=False):
        mapping = self.db.collection("uidMappings").document(uid).get()
        if not mapping.exists:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        link = mapping.to_dict() or {}
        if link.get("role") != "teacher" or link.get("active") is not True:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        teacher = self.db.collection("teachers").document(link.get("app_user_id", "")).get()
        profile = teacher.to_dict() if teacher.exists else None
        if not profile or profile.get("active") is not True or profile.get("uid") != uid:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        room = self.db.collection("classes").document(class_id).get()
        row = room.to_dict() if room.exists else None
        if not row or row.get("active") is not True:
            raise IdentityError("활성 학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        if row.get("owner_id") != link.get("app_user_id"):
            raise IdentityError("학급 또는 작업 권한을 확인해 주세요.", 403, "CLASS_ACCESS_DENIED")
        return row


class FakeGuardianPortal:
    def __init__(self, identity):
        self.identity = identity

    def session(self, cookie):
        actor = self.identity.session(cookie)
        if actor.get("role") != "guardian":
            raise IdentityError("보호자 로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        return actor


# ==============================================================================
# Translation stub: real mixin, patched transport
# ==============================================================================

class FakeTranslationAI(EvaluationAIMixin):
    def __init__(self, db, identity):
        self.db = db
        self.identity = identity
        self.settings = SimpleNamespace(mode="cloud")
        self.metrics = []

    def _teacher(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        return actor["id"]

    def _teacher_uid(self, actor):
        teacher_id = self._teacher(actor)
        profile = self.db.collection("teachers").document(teacher_id).get()
        return (profile.to_dict() or {})["uid"]

    def _ai_provider_ready(self, actor, class_id):
        return "openai", "synthetic-translate", "real-key-123"

    def _reserve_ai_request(self, teacher_id):
        return None

    def _write_ai_metric(self, *args, **kwargs):
        self.metrics.append((args, kwargs))


class FakePortalMaterials:
    """Synthetic growth portfolio used by the B01 guardian home tests."""

    def generate_growth_portfolio(self, actor, class_id, student_id):
        return {
            "version_trajectories": [{
                "item_id": "work-" + student_id, "assignment_title": "합성 수행평가",
                "subject": "국어", "excerpt": "합성 학습 기록",
                "created_at": "2026-03-02T00:00:00+00:00"}],
            "public_observations": [{
                "observation_id": "obs-" + student_id, "content": "합성 관찰 기록",
                "observed_at": "2026-03-03T00:00:00+00:00"}],
        }


# ==============================================================================
# Base fixture
# ==============================================================================

class SyntheticBase(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.materials = FakeTranslationAI(self.db, self.identity)
        self.service = GuardianEngagementService(
            self.identity, FakeGuardianPortal(self.identity),
            evaluation_materials_provider=lambda: self.materials)
        self.attendance = AttendanceService(self.identity)
        self._seed()

    def _seed(self):
        db = self.db
        for teacher_id, uid, name in (("teacher_1", "uid-1", "교사 하나"),
                                      ("teacher_2", "uid-2", "교사 둘")):
            db.collection("teachers").document(teacher_id).set(
                {"id": teacher_id, "uid": uid, "active": True, "name": name,
                 "email": teacher_id + "@example.test"})
            db.collection("uidMappings").document(uid).set(
                {"uid": uid, "role": "teacher", "active": True,
                 "app_user_id": teacher_id, "email": teacher_id + "@example.test"})
        db.collection("classes").document("class_1").set(
            {"id": "class_1", "owner_id": "teacher_1", "active": True, "name": "5학년 1반"})
        db.collection("classes").document("class_2").set(
            {"id": "class_2", "owner_id": "teacher_2", "active": True, "name": "5학년 2반"})
        for student_id, name, number, class_id in (
                ("student_1", "김하나", "1", "class_1"),
                ("student_2", "이둘", "2", "class_1"),
                ("student_3", "박셋", "1", "class_2")):
            db.collection("students").document(student_id).set(
                {"id": student_id, "name": name, "number": number, "active": True})
            db.collection("classMemberships").document(f"{class_id}__{student_id}").set(
                {"id": f"{class_id}__{student_id}", "class_id": class_id,
                 "student_id": student_id, "name": name, "number": number, "active": True})

        self._link("link_active", "student_1", "guardian_1", "class_1", "teacher_1", "active", 3)
        self._link("link_pending", "student_2", "guardian_2", "class_1", "teacher_1", "pending", 1)
        self._link("link_other", "student_3", "guardian_3", "class_2", "teacher_2", "active", 2)

        self.identity._sessions["teacher_1_cookie"] = {"id": "teacher_1", "role": "teacher"}
        self.identity._sessions["teacher_2_cookie"] = {"id": "teacher_2", "role": "teacher"}
        self.identity._sessions["guardian_1_cookie"] = {
            "id": "guardian_1", "role": "guardian", "name": "보호자 하나",
            "login": "guardian_1@example.test"}
        self.identity._sessions["guardian_2_cookie"] = {
            "id": "guardian_2", "role": "guardian", "name": "보호자 둘",
            "login": "guardian_2@example.test"}

        self.teacher_1 = self.identity.session("teacher_1_cookie")
        self.teacher_2 = self.identity.session("teacher_2_cookie")
        self.guardian_1 = self.identity.session("guardian_1_cookie")
        self.guardian_2 = self.identity.session("guardian_2_cookie")

    def _link(self, link_id, student_id, guardian_uid, class_id, teacher_id, status, revision):
        self.db.collection("guardianLinks").document(link_id).set({
            "id": link_id, "student_id": student_id, "guardian_uid": guardian_uid,
            "guardian_name": "보호자 " + link_id, "guardian_email": guardian_uid + "@example.test",
            "class_id": class_id, "teacher_id": teacher_id, "status": status,
            "link_revision": revision})

    def assert_error(self, code, fn, *args, **kwargs):
        with self.assertRaises(IdentityError) as context:
            fn(*args, **kwargs)
        self.assertEqual(context.exception.code, code)
        return context.exception


# ==============================================================================
# B02: messaging authorization, revocation, revision isolation
# ==============================================================================

class GuardianMessageTests(SyntheticBase):
    def test_teacher_and_guardian_send_only_on_active_approved_link(self):
        sent = self.service.send_message(self.teacher_1, {"link_id": "link_active", "body": "안녕하세요."})
        self.assertEqual(sent["status"], "sent")
        reply = self.service.send_guardian_message(
            self.guardian_1, {"link_id": "link_active", "body": "네, 확인했습니다."})
        self.assertEqual(reply["status"], "sent")

        self.assert_error("ACTIVE_LINK_REQUIRED", self.service.send_message,
                          self.teacher_1, {"link_id": "link_pending", "body": "대기 연결"})
        self.assert_error("ACTIVE_LINK_REQUIRED", self.service.send_guardian_message,
                          self.guardian_2, {"link_id": "link_pending", "body": "대기 연결"})
        self.assert_error("NOT_FOUND", self.service.send_message,
                          self.teacher_2, {"link_id": "link_active", "body": "다른 교사"})

    def test_revocation_blocks_reads_and_writes_immediately(self):
        self.service.send_message(self.teacher_1, {"link_id": "link_active", "body": "연결 중 메시지"})
        self.assertEqual(len(self.service.teacher_messages(self.teacher_1, "link_active")["messages"]), 1)
        self.db.collection("guardianLinks").document("link_active").update({"status": "revoked"})

        self.assert_error("ACTIVE_LINK_REQUIRED", self.service.teacher_messages,
                          self.teacher_1, "link_active")
        self.assert_error("ACTIVE_LINK_REQUIRED", self.service.send_message,
                          self.teacher_1, {"link_id": "link_active", "body": "차단"})
        self.assert_error("ACTIVE_LINK_REQUIRED", self.service.send_guardian_message,
                          self.guardian_1, {"link_id": "link_active", "body": "차단"})
        self.assert_error("ACTIVE_LINK_REQUIRED", self.service.mark_guardian_read,
                          self.guardian_1, {"link_id": "link_active"})
        self.assertEqual(self.service.guardian_inbox(self.guardian_1)["links"], [])

    def test_message_send_rechecks_link_inside_the_write(self):
        original_teacher = self.service._require_teacher_link

        def revoke_after_teacher_precheck(actor, link_id, *, action="read"):
            link = original_teacher(actor, link_id, action=action)
            self.db.collection("guardianLinks").document("link_active").update({"status": "revoked"})
            return link

        with patch.object(self.service, "_require_teacher_link",
                          side_effect=revoke_after_teacher_precheck):
            self.assert_error("ACTIVE_LINK_REQUIRED", self.service.send_message,
                              self.teacher_1, {"link_id": "link_active", "body": "철회 직후"})
        self.assertEqual(len(list(self.db.collection("guardianMessages").stream())), 0)

        self.db.collection("guardianLinks").document("link_active").update({"status": "active"})
        original_guardian = self.service._require_guardian_link

        def revoke_after_guardian_precheck(guardian, link_id):
            link = original_guardian(guardian, link_id)
            self.db.collection("guardianLinks").document("link_active").update({"status": "revoked"})
            return link

        with patch.object(self.service, "_require_guardian_link",
                          side_effect=revoke_after_guardian_precheck):
            self.assert_error("ACTIVE_LINK_REQUIRED", self.service.send_guardian_message,
                              self.guardian_1, {"link_id": "link_active", "body": "철회 직후"})
        self.assertEqual(len(list(self.db.collection("guardianMessages").stream())), 0)

    def test_link_revision_hides_prior_messages(self):
        self.service.send_message(self.teacher_1, {"link_id": "link_active", "body": "이전 차수"})
        self.db.collection("guardianLinks").document("link_active").update({"link_revision": 4})

        self.assertEqual(self.service.teacher_messages(self.teacher_1, "link_active")["messages"], [])
        self.assertEqual(self.service.guardian_inbox(self.guardian_1)["links"][0]["messages"], [])

        self.service.send_message(self.teacher_1, {"link_id": "link_active", "body": "새 차수"})
        thread = self.service.teacher_messages(self.teacher_1, "link_active")["messages"]
        self.assertEqual([row["body"] for row in thread], ["새 차수"])

    def test_inactive_student_or_membership_blocks_access(self):
        self.db.collection("classMemberships").document("class_1__student_1").update({"active": False})
        self.assert_error("LINK_STATE_CHANGED", self.service.teacher_messages,
                          self.teacher_1, "link_active")
        self.db.collection("classMemberships").document("class_1__student_1").update({"active": True})
        self.db.collection("students").document("student_1").update({"active": False})
        self.assertEqual(self.service.guardian_inbox(self.guardian_1)["links"], [])

    def test_attachments_and_external_delivery_are_not_supported(self):
        self.assert_error("ATTACHMENTS_NOT_SUPPORTED", self.service.send_message,
                          self.teacher_1, {"link_id": "link_active", "body": "첨부",
                                           "attachment_id": "file-1"})

    def test_read_receipts_are_limited_to_current_revision(self):
        self.service.send_message(self.teacher_1, {"link_id": "link_active", "body": "읽음 확인"})
        result = self.service.mark_guardian_read(self.guardian_1, {"link_id": "link_active"})
        self.assertEqual(result["marked"], 1)
        row = next(self.db.collection("guardianMessages").stream()).to_dict()
        self.assertIsNotNone(row["guardian_read_at"])

        self.db.collection("guardianLinks").document("link_active").update({"link_revision": 4})
        self.service.send_message(self.teacher_1, {"link_id": "link_active", "body": "새 메시지"})
        # The old read receipt does not leak into the new revision's unread count.
        result = self.service.mark_guardian_read(self.guardian_1, {"link_id": "link_active"})
        self.assertEqual(result["marked"], 1)


class GuardianLinkAuthorizationTests(SyntheticBase):
    """Each guardian link is reauthorized on its own, on every read and write."""

    def _extra_class_link(self):
        # The same guardian also has an approved link to another teacher's class.
        self._link("link_multi", "student_3", "guardian_1", "class_2", "teacher_2", "active", 1)

    def _approve_owner(self, teacher_id):
        self.db.collection("teacherSetups").document(teacher_id).set({
            "completed_at": "2026-01-01T00:00:00+00:00",
            "document": {"school": "테스트초등학교", "acknowledged": True},
            "cloud_approvals": {"school_processing": "approved", "overseas_storage": "approved",
                                "public_endpoint": "approved", "approver": "교장", "reference": "2026-1"},
        })
        self.db.collection("teacherPolicies").document(teacher_id).set({"approved": True})

    def test_school_policy_failure_blocks_only_the_affected_link(self):
        self._extra_class_link()
        self.identity.settings = SimpleNamespace(onboarding_required=True)
        self._approve_owner("teacher_2")  # teacher_1 has not completed school setup
        published = self.service.publish_notice(self.teacher_1, {
            "class_id": "class_1", "title": "안내", "content": "내용",
            "kind": "notice", "target_type": "all"})

        inbox = self.service.guardian_inbox(self.guardian_1)
        self.assertEqual([row["class_id"] for row in inbox["links"]], ["class_2"])

        # Reads and writes on the blocked link are rejected even though the
        # guardian's other class is still approved.
        self.assert_error("ACCOUNT_SETUP_REQUIRED", self.service.mark_guardian_read,
                          self.guardian_1, {"link_id": "link_active"})
        self.assert_error("ACCOUNT_SETUP_REQUIRED", self.service.mark_notice_read,
                          self.guardian_1, {"link_id": "link_active",
                                            "notice_id": published["notice_id"], "version": 1})
        self.assert_error("ACCOUNT_SETUP_REQUIRED", self.service.reply_notice,
                          self.guardian_1, {"link_id": "link_active",
                                            "notice_id": published["notice_id"], "version": 1,
                                            "choice": "acknowledge"})
        self.assert_error("ACCOUNT_SETUP_REQUIRED", self.service.send_guardian_message,
                          self.guardian_1, {"link_id": "link_active", "body": "차단"})

        sent = self.service.send_guardian_message(
            self.guardian_1, {"link_id": "link_multi", "body": "다른 학급은 정상"})
        self.assertEqual(sent["status"], "sent")

        # Completing the missing school setup restores only that link.
        self._approve_owner("teacher_1")
        inbox = self.service.guardian_inbox(self.guardian_1)
        self.assertEqual({row["class_id"] for row in inbox["links"]}, {"class_1", "class_2"})
        self.assertGreaterEqual(
            self.service.mark_notice_read(
                self.guardian_1, {"link_id": "link_active",
                                  "notice_id": published["notice_id"], "version": 1})["version"], 1)

    def test_class_owner_change_blocks_only_the_affected_link(self):
        self._extra_class_link()
        self.db.collection("classes").document("class_1").update({"owner_id": "teacher_2"})

        self.assertEqual([row["class_id"] for row in
                          self.service.guardian_inbox(self.guardian_1)["links"]], ["class_2"])
        self.assert_error("ACTIVE_LINK_REQUIRED", self.service.send_guardian_message,
                          self.guardian_1, {"link_id": "link_active", "body": "차단"})
        self.assertEqual(self.service.send_guardian_message(
            self.guardian_1, {"link_id": "link_multi", "body": "정상"})["status"], "sent")

        self.db.collection("classes").document("class_1").update({"owner_id": "teacher_1"})
        self.assertEqual({row["class_id"] for row in
                          self.service.guardian_inbox(self.guardian_1)["links"]},
                         {"class_1", "class_2"})

    def test_inactive_owning_teacher_account_blocks_only_the_affected_link(self):
        self._extra_class_link()
        self.db.collection("teachers").document("teacher_2").update({"active": False})

        self.assertEqual([row["class_id"] for row in
                          self.service.guardian_inbox(self.guardian_1)["links"]], ["class_1"])
        self.assert_error("ACCOUNT_INACTIVE", self.service.send_guardian_message,
                          self.guardian_1, {"link_id": "link_multi", "body": "차단"})
        self.assertEqual(self.service.send_guardian_message(
            self.guardian_1, {"link_id": "link_active", "body": "정상"})["status"], "sent")

    def test_inactive_teacher_uid_mapping_blocks_only_the_affected_link(self):
        self._extra_class_link()
        self.db.collection("uidMappings").document("uid-1").update({"active": False})

        self.assertEqual([row["class_id"] for row in
                          self.service.guardian_inbox(self.guardian_1)["links"]], ["class_2"])
        self.assert_error("ACCOUNT_INACTIVE", self.service.mark_guardian_read,
                          self.guardian_1, {"link_id": "link_active"})
        self.assertEqual(self.service.send_guardian_message(
            self.guardian_1, {"link_id": "link_multi", "body": "정상"})["status"], "sent")

    def test_read_action_updates_only_the_selected_thread(self):
        self._link("link_multi", "student_3", "guardian_1", "class_2", "teacher_2", "active", 1)
        self.service.send_message(self.teacher_1, {"link_id": "link_active", "body": "1반 메시지"})
        self.service.send_message(self.teacher_2, {"link_id": "link_multi", "body": "2반 메시지"})

        result = self.service.mark_guardian_read(self.guardian_1, {"link_id": "link_active"})
        self.assertEqual(result["marked"], 1)
        by_class = {link["class_id"]: link
                    for link in self.service.guardian_inbox(self.guardian_1)["links"]}
        self.assertIsNotNone(by_class["class_1"]["messages"][0]["guardian_read_at"])
        self.assertIsNone(by_class["class_2"]["messages"][0]["guardian_read_at"])


# ==============================================================================
# B01: guardian home must apply owner and school-policy checks per class
# ==============================================================================

class GuardianPortalHomeTests(SyntheticBase):
    def setUp(self):
        super().setUp()
        self.portal_service = GuardianPortalService(self.identity, FakePortalMaterials())
        self._link("link_multi", "student_3", "guardian_1", "class_2", "teacher_2", "active", 1)

    def _approve_owner(self, teacher_id):
        self.db.collection("teacherSetups").document(teacher_id).set({
            "completed_at": "2026-01-01T00:00:00+00:00",
            "document": {"school": "테스트초등학교", "acknowledged": True},
            "cloud_approvals": {"school_processing": "approved", "overseas_storage": "approved",
                                "public_endpoint": "approved", "approver": "교장", "reference": "2026-1"},
        })
        self.db.collection("teacherPolicies").document(teacher_id).set({"approved": True})

    def _publish_report(self, report_id, link_id, class_id, student_id, teacher_id,
                        revision, summary):
        self.db.collection("guardianReports").document(report_id).set({
            "id": report_id, "class_id": class_id, "student_id": student_id,
            "teacher_id": teacher_id, "guardian_uid": "guardian_1",
            "guardian_link_id": link_id, "week_start": "2026-03-02",
            "week_end": "2026-03-06", "guardian_link_revision": revision,
            "summary": summary,
            "record_ids": ["work:work-" + student_id, "observation:obs-" + student_id],
            "status": "published", "created_at": "2026-03-06T09:00:00+00:00",
        })

    def _seed_reports(self):
        self._publish_report("report_1", "link_active", "class_1", "student_1",
                             "teacher_1", 3, "1반 공유 요약")
        self._publish_report("report_multi", "link_multi", "class_2", "student_3",
                             "teacher_2", 1, "2반 공유 요약")

    def test_incomplete_policy_hides_only_that_class_and_its_shared_records(self):
        self.identity.settings = SimpleNamespace(onboarding_required=True)
        self._approve_owner("teacher_2")
        self._seed_reports()

        home = self.portal_service.home(self.guardian_1)
        self.assertEqual([link["class_id"] for link in home["links"]], ["class_2"])
        report = home["links"][0]["reports"][0]
        self.assertEqual(report["summary"], "2반 공유 요약")
        self.assertEqual([row["id"] for row in report["records"]],
                         ["work:work-student_3", "observation:obs-student_3"])
        serialized = json.dumps(home, ensure_ascii=False)
        self.assertNotIn("1반 공유 요약", serialized)
        self.assertNotIn("student_1", serialized)

        self._approve_owner("teacher_1")
        home = self.portal_service.home(self.guardian_1)
        by_class = {link["class_id"]: link for link in home["links"]}
        self.assertEqual(set(by_class), {"class_1", "class_2"})
        self.assertEqual(by_class["class_1"]["reports"][0]["summary"], "1반 공유 요약")
        self.assertEqual([row["id"] for row in by_class["class_1"]["reports"][0]["records"]],
                         ["work:work-student_1", "observation:obs-student_1"])

    def test_inactive_owning_teacher_hides_only_that_class(self):
        self.identity.settings = SimpleNamespace(onboarding_required=True)
        self._approve_owner("teacher_1")
        self._approve_owner("teacher_2")
        self._seed_reports()
        self.db.collection("teachers").document("teacher_2").update({"active": False})

        home = self.portal_service.home(self.guardian_1)
        self.assertEqual([link["class_id"] for link in home["links"]], ["class_1"])
        self.assertEqual(home["links"][0]["reports"][0]["summary"], "1반 공유 요약")

    def test_home_guardian_name_comes_from_link_signup_name(self):
        self.identity.settings = SimpleNamespace(onboarding_required=True)
        self._approve_owner("teacher_1")
        home = self.portal_service.home(self.guardian_1)
        self.assertEqual(home["guardian"]["name"], "보호자 link_active")

    def test_home_guardian_name_falls_back_when_link_name_missing_or_blank(self):
        self.identity.settings = SimpleNamespace(onboarding_required=True)
        self._approve_owner("teacher_1")
        links = self.db.collection("guardianLinks")
        links.document("link_active").update({"guardian_name": "   "})
        for doc in links.where("guardian_uid", "==", "guardian_1").stream():
            links.document(doc.id).update({"guardian_name": "   "})
        self.assertEqual(self.portal_service.home(self.guardian_1)["guardian"]["name"], "보호자 하나")
        for doc in links.where("guardian_uid", "==", "guardian_1").stream():
            links.document(doc.id).update({"guardian_name": None})
        self.assertEqual(self.portal_service.home(self.guardian_1)["guardian"]["name"], "보호자 하나")

    def test_home_route_returns_only_the_approved_class(self):
        self.identity.settings = SimpleNamespace(onboarding_required=True)
        self._approve_owner("teacher_2")
        self._seed_reports()
        handler = MockHandler("GET", "/api/essay/guardian/home", cookie="guardian_1_cookie")
        service = SimpleNamespace(session=lambda cookie: self.guardian_1,
                                  home=self.portal_service.home)
        self.assertTrue(dispatch_guardian_route(
            handler, handler.path, settings=FakeSettings(), identity_provider=lambda: self.identity,
            service_provider=lambda: service, account_setup_provider=lambda: None,
            engagement_provider=lambda: self.service))
        self.assertEqual(handler.status, 200, handler.response)
        self.assertEqual([link["class_id"] for link in handler.response["links"]], ["class_2"])


# ==============================================================================
# B02: explicit translation flow
# ==============================================================================

class GuardianTranslationTests(SyntheticBase):
    def _send(self, body="내일 현장학습 준비물을 챙겨 주세요."):
        return self.service.send_message(
            self.teacher_1, {"link_id": "link_active", "body": body})

    def _preview(self, *, message_id=None, body=None, text=None, language="en"):
        payload = {"link_id": "link_active", "target_language": language}
        if message_id:
            payload["message_id"] = message_id
        else:
            payload["body"] = body
        if text is not None:
            payload["text"] = text
        return self.service.preview_translation(self.teacher_1, payload)

    def _translate(self, *, message_id=None, body=None, text=None, language="en",
                   translation="Draft translation", preview=None):
        preview = preview or self._preview(
            message_id=message_id, body=body, text=text, language=language)
        payload = {"link_id": "link_active", "target_language": language,
                   "text": preview["text"], "preview_hash": preview["preview_hash"],
                   "confirm_external": True}
        if message_id:
            payload["message_id"] = message_id
        else:
            payload["body"] = body
        with patch("cloud.evaluation_ai.generate_json", return_value=(
                {"translation": translation},
                {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2})):
            return self.service.translate_message(self.teacher_1, payload)

    def test_preview_never_calls_provider_and_lists_personal_data(self):
        message = self._send("김하나 보호자님, guardian_1@example.test 로 회신 주세요.")["message"]
        with patch("cloud.evaluation_ai.generate_json", side_effect=AssertionError("preview must not call AI")):
            preview = self._preview(message_id=message["id"])
        self.assertEqual(preview["status"], "preview")
        self.assertIn("김하나", preview["text"])
        self.assertTrue(preview["sensitivity"]["contains_name"])
        self.assertTrue(preview["sensitivity"]["contains_email"])
        self.assertIn("학생 이름", preview["sensitivity"]["labels"])
        self.assertIn("보호자 이메일", preview["sensitivity"]["labels"])
        self.assertIn("외부 AI 제공자에게 전송", preview["notice"])
        self.assertIn("이름이나 이메일 주소가 포함되어 있으면 함께 전송", preview["notice"])
        self.assertIn("자동으로 발송되지 않습니다", preview["notice"])
        self.assertEqual(len(list(self.db.collection("guardianTranslationDrafts").stream())), 0)

    def test_translation_requires_preview_confirmation_and_language_allowlist(self):
        message = self._send()["message"]
        preview = self._preview(message_id=message["id"])
        self.assert_error("EXTERNAL_TRANSFER_CONFIRMATION_REQUIRED", self.service.translate_message,
                          self.teacher_1, {"link_id": "link_active", "message_id": message["id"],
                                           "target_language": "en", "text": preview["text"],
                                           "preview_hash": preview["preview_hash"]})
        self.assert_error("TRANSLATION_LANGUAGE_UNSUPPORTED", self.service.translate_message,
                          self.teacher_1, {"link_id": "link_active", "message_id": message["id"],
                                           "target_language": "xx", "text": preview["text"],
                                           "preview_hash": preview["preview_hash"],
                                           "confirm_external": True})
        self.assert_error("TEACHER_REQUIRED", self.service.translate_message,
                          self.guardian_1, {"link_id": "link_active", "message_id": message["id"],
                                            "target_language": "en", "text": preview["text"],
                                            "preview_hash": preview["preview_hash"],
                                            "confirm_external": True})
        self.assertEqual(len(list(self.db.collection("guardianTranslationDrafts").stream())), 0)

    def test_text_edited_after_preview_must_be_confirmed_again(self):
        message = self._send()["message"]
        preview = self._preview(message_id=message["id"])
        self.assert_error("TRANSLATION_PREVIEW_REQUIRED", self.service.translate_message,
                          self.teacher_1, {"link_id": "link_active", "message_id": message["id"],
                                           "target_language": "en", "text": "수정된 전송문",
                                           "preview_hash": preview["preview_hash"],
                                           "confirm_external": True})
        self.assert_error("TRANSLATION_PREVIEW_REQUIRED", self.service.translate_message,
                          self.teacher_1, {"link_id": "link_active", "message_id": message["id"],
                                           "target_language": "en", "text": preview["text"],
                                           "confirm_external": True})
        self.assertEqual(len(list(self.db.collection("guardianTranslationDrafts").stream())), 0)

    def test_provider_receives_exactly_the_previewed_edited_text(self):
        message = self._send()["message"]
        preview = self._preview(message_id=message["id"],
                                text="Please prepare water and a hat for tomorrow.")
        captured = {}

        def fake_generate(provider, model, key, prompt, data, schema, **kwargs):
            captured.update({"provider": provider, "model": model, "data": copy.deepcopy(data),
                             "schema": copy.deepcopy(schema), "kwargs": kwargs})
            return {"translation": "Please prepare water and a hat for tomorrow."}, {
                "prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20}

        with patch("cloud.evaluation_ai.generate_json", side_effect=fake_generate):
            result = self.service.translate_message(
                self.teacher_1, {"link_id": "link_active", "message_id": message["id"],
                                 "target_language": "en", "text": preview["text"],
                                 "preview_hash": preview["preview_hash"], "confirm_external": True})

        self.assertEqual(result["status"], "draft")
        self.assertEqual(set(captured["data"]), {"text", "target_language"})
        self.assertEqual(captured["data"]["text"], preview["text"])
        self.assertEqual(captured["data"]["target_language"], "en")
        serialized = str(captured["data"])
        for forbidden in ("student_1", "김하나", "class_1", "guardian_1", "example.test"):
            self.assertNotIn(forbidden, serialized)
        self.assertEqual(captured["kwargs"].get("name"), "message_translation")

        row = self.db.collection("guardianTranslationDrafts").document(result["draft_id"]).get().to_dict()
        self.assertEqual(row["message_id"], message["id"])
        self.assertEqual(row["target_language"], "en")
        self.assertEqual(row["preview_hash"], preview["preview_hash"])
        self.assertFalse(row["is_simulated"])
        stored = self.db.collection("guardianMessages").document(message["id"]).get().to_dict()
        self.assertEqual(stored["body"], "내일 현장학습 준비물을 챙겨 주세요.")
        self.assertNotIn("translations", stored)

    def test_inbound_guardian_message_can_be_translated_after_confirmation(self):
        inbound = self.service.send_guardian_message(
            self.guardian_1, {"link_id": "link_active", "body": "내일 아이가 병원에 갑니다."})["message"]
        preview = self._preview(message_id=inbound["id"])
        draft = self._translate(message_id=inbound["id"], preview=preview,
                                translation="My child has a hospital visit tomorrow.")
        self.assertEqual(draft["status"], "draft")
        self.assertEqual(draft["message_id"], inbound["id"])
        stored = self.db.collection("guardianMessages").document(inbound["id"]).get().to_dict()
        self.assertEqual(stored["body"], "내일 아이가 병원에 갑니다.")
        self.assertNotIn("translations", stored)

    def test_composed_translation_is_reviewed_and_attached_only_on_manual_send(self):
        original = "내일 현장학습 준비물을 챙겨 주세요."
        preview = self._preview(body=original)
        draft = self._translate(body=original, preview=preview,
                                translation="Please prepare the field trip items.")
        self.assertEqual(len(list(self.db.collection("guardianMessages").stream())), 0)

        sent = self.service.send_message(self.teacher_1, {
            "link_id": "link_active", "body": original,
            "translation": {"draft_id": draft["draft_id"],
                            "text": "Please bring the field trip supplies."}})
        stored = self.db.collection("guardianMessages").document(sent["message"]["id"]).get().to_dict()
        self.assertEqual(stored["body"], original)
        self.assertEqual(stored["translations"]["en"]["text"],
                         "Please bring the field trip supplies.")
        self.assertTrue(stored["translations"]["en"]["edited"])
        self.assertFalse(self.db.collection("guardianTranslationDrafts")
                         .document(draft["draft_id"]).get().exists)
        self.assertEqual(len(list(self.db.collection("guardianMessages").stream())), 1)

    def test_compose_draft_cannot_be_attached_to_a_different_body(self):
        original = "내일 준비물을 챙겨 주세요."
        draft = self._translate(body=original)
        self.assert_error("SOURCE_CHANGED", self.service.send_message, self.teacher_1, {
            "link_id": "link_active", "body": "다른 내용",
            "translation": {"draft_id": draft["draft_id"], "text": "Different"}})
        self.assertEqual(len(list(self.db.collection("guardianMessages").stream())), 0)

    def test_draft_is_editable_and_saved_separately_from_original(self):
        message = self._send()["message"]
        draft = self._translate(message_id=message["id"], translation="Please prepare the field trip items.")
        saved = self.service.save_translation(
            self.teacher_1, {"draft_id": draft["draft_id"],
                             "text": "Please bring your field trip supplies tomorrow."})
        self.assertEqual(saved["status"], "saved")
        stored = self.db.collection("guardianMessages").document(message["id"]).get().to_dict()
        self.assertEqual(stored["body"], "내일 현장학습 준비물을 챙겨 주세요.")
        self.assertEqual(stored["translations"]["en"]["text"],
                         "Please bring your field trip supplies tomorrow.")
        self.assertTrue(stored["translations"]["en"]["edited"])
        self.assertFalse(self.db.collection("guardianTranslationDrafts")
                         .document(draft["draft_id"]).get().exists)

        guardian_view = self.service.guardian_inbox(self.guardian_1)["links"][0]["messages"][0]
        self.assertEqual(guardian_view["body"], "내일 현장학습 준비물을 챙겨 주세요.")
        self.assertEqual(guardian_view["translations"]["en"]["text"],
                         "Please bring your field trip supplies tomorrow.")
        self.assertNotIn("provider_id", guardian_view["translations"]["en"])

    def test_compose_draft_cannot_be_saved_without_sending(self):
        draft = self._translate(body="작성 중인 메시지")
        self.assert_error("COMPOSE_TRANSLATION_ATTACH_ON_SEND", self.service.save_translation,
                          self.teacher_1, {"draft_id": draft["draft_id"], "text": "Draft"})

    def test_source_change_and_expired_draft_are_rejected(self):
        message = self._send()["message"]
        draft = self._translate(message_id=message["id"])
        self.db.collection("guardianMessages").document(message["id"]).update({"body": "수정된 원문"})
        self.assert_error("SOURCE_CHANGED", self.service.save_translation,
                          self.teacher_1, {"draft_id": draft["draft_id"], "text": "Draft"})

        self.db.collection("guardianMessages").document(message["id"]).update(
            {"body": "내일 현장학습 준비물을 챙겨 주세요."})
        self.db.collection("guardianTranslationDrafts").document(draft["draft_id"]).update(
            {"expires_at": datetime.now(timezone.utc) - timedelta(minutes=1)})
        self.assert_error("TRANSLATION_DRAFT_EXPIRED", self.service.save_translation,
                          self.teacher_1, {"draft_id": draft["draft_id"], "text": "Draft"})

    def test_revision_change_blocks_draft_save(self):
        message = self._send()["message"]
        draft = self._translate(message_id=message["id"])
        self.db.collection("guardianLinks").document("link_active").update({"link_revision": 4})
        self.assert_error("LINK_STATE_CHANGED", self.service.save_translation,
                          self.teacher_1, {"draft_id": draft["draft_id"], "text": "Draft"})


# ==============================================================================
# B03: notices, versioning, read vs consent
# ==============================================================================

class GuardianNoticeTests(SyntheticBase):
    def _publish(self, kind="consent", **overrides):
        payload = {"class_id": "class_1", "title": "현장학습 동의",
                   "content": "동의 여부를 선택해 주세요.", "kind": kind,
                   "target_type": "all"}
        payload.update(overrides)
        return self.service.publish_notice(self.teacher_1, payload)

    def _read(self, notice, version=None):
        return self.service.mark_notice_read(
            self.guardian_1, {"link_id": "link_active", "notice_id": notice["notice_id"],
                              "version": notice["version"] if version is None else version})

    def _reply(self, notice, choice="agree", message="참여합니다.", version=None):
        return self.service.reply_notice(
            self.guardian_1, {"link_id": "link_active", "notice_id": notice["notice_id"],
                              "version": notice["version"] if version is None else version,
                              "choice": choice, "message": message})

    def test_read_alone_is_not_a_reply_or_consent(self):
        published = self._publish()
        self.assertEqual(published["target_count"], 1)  # pending link is excluded

        read = self._read(published)
        self.assertEqual(read["status"], "read")
        inbox = self.service.guardian_inbox(self.guardian_1)
        notice = inbox["links"][0]["notices"][0]
        self.assertIsNotNone(notice["read_at"])
        self.assertIsNone(notice["reply"])
        self.assertEqual([choice["value"] for choice in notice["choices"]],
                         ["acknowledge", "agree", "disagree"])

        teacher_view = self.service.teacher_notices(self.teacher_1, "class_1")[0]
        self.assertEqual(teacher_view["read_count"], 1)
        self.assertEqual(teacher_view["reply_count"], 0)
        self.assertIsNone(teacher_view["targets"][0]["reply"])

        reply = self._reply(published)
        self.assertEqual(reply["choice_label"], "동의")
        teacher_view = self.service.teacher_notices(self.teacher_1, "class_1")[0]
        self.assertEqual(teacher_view["read_count"], 1)
        self.assertEqual(teacher_view["reply_count"], 1)
        self.assertEqual(teacher_view["targets"][0]["reply"]["choice"], "agree")

    def test_read_action_updates_only_the_selected_notice(self):
        first = self._publish(title="첫 번째 안내")
        second = self._publish(title="두 번째 안내")
        self._read(first)

        notices = {notice["id"]: notice
                   for notice in self.service.guardian_inbox(self.guardian_1)["links"][0]["notices"]}
        self.assertIsNotNone(notices[first["notice_id"]]["read_at"])
        self.assertIsNone(notices[second["notice_id"]]["read_at"])
        # Reading the first notice does not record consent or a reply.
        self.assertIsNone(notices[first["notice_id"]]["reply"])

    def test_notice_kind_controls_allowed_reply_choices(self):
        info = self._publish("notice")
        self.assert_error("REPLY_CHOICE_INVALID", self.service.reply_notice,
                          self.guardian_1, {"link_id": "link_active", "notice_id": info["notice_id"],
                                            "version": info["version"], "choice": "agree"})
        allowed = self._reply(info, choice="acknowledge")
        self.assertEqual(allowed["choice_label"], "확인")

        consent = self._publish("consent", title="동의서")
        self.assert_error("REPLY_CHOICE_INVALID", self.service.reply_notice,
                          self.guardian_1, {"link_id": "link_active", "notice_id": consent["notice_id"],
                                            "version": consent["version"], "choice": "maybe"})

    def test_version_is_required_for_read_and_reply(self):
        published = self._publish()
        self.assert_error("NOTICE_VERSION_REQUIRED", self.service.mark_notice_read,
                          self.guardian_1, {"link_id": "link_active",
                                            "notice_id": published["notice_id"]})
        self.assert_error("NOTICE_VERSION_REQUIRED", self.service.reply_notice,
                          self.guardian_1, {"link_id": "link_active",
                                            "notice_id": published["notice_id"],
                                            "choice": "agree"})

    def test_republish_increments_version_and_old_replies_do_not_count(self):
        first = self._publish()
        self._read(first)
        self._reply(first)

        second = self.service.publish_notice(self.teacher_1, {
            "class_id": "class_1", "notice_id": first["notice_id"], "expected_version": 1,
            "title": "현장학습 동의 (일정 수정)", "content": "수정된 내용입니다.",
            "kind": "consent", "target_type": "all"})
        self.assertEqual(second["version"], 2)

        notices = self.service.teacher_notices(self.teacher_1, "class_1")
        self.assertEqual(len(notices), 1)
        self.assertEqual(notices[0]["version"], 2)
        self.assertEqual(notices[0]["read_count"], 0)
        self.assertEqual(notices[0]["reply_count"], 0)
        self.assertIsNone(notices[0]["targets"][0]["reply"])

        self.assertEqual(len(list(self.db.collection("guardianNoticeVersions").stream())), 2)
        self.assertEqual(len(list(self.db.collection("guardianNoticeReplies").stream())), 1)

        inbox_notice = self.service.guardian_inbox(self.guardian_1)["links"][0]["notices"][0]
        self.assertEqual(inbox_notice["version"], 2)
        self.assertIsNone(inbox_notice["reply"])
        self.assertIsNone(inbox_notice["read_at"])

        self.assert_error("VERSION_CONFLICT", self.service.publish_notice, self.teacher_1, {
            "class_id": "class_1", "notice_id": first["notice_id"], "expected_version": 1,
            "title": "오래된 창", "content": "충돌", "kind": "consent", "target_type": "all"})

    def test_stale_screen_version_is_rejected_after_republish(self):
        first = self._publish()
        self.service.publish_notice(self.teacher_1, {
            "class_id": "class_1", "notice_id": first["notice_id"], "expected_version": 1,
            "title": "수정된 안내", "content": "새 내용", "kind": "consent", "target_type": "all"})
        error = self.assert_error("NOTICE_VERSION_CHANGED", self._reply, first)
        self.assertIn("새 내용을 확인", str(error))
        self.assert_error("NOTICE_VERSION_CHANGED", self._read, first)

        # The current version is accepted after the guardian refreshes.
        current = self.service.guardian_inbox(self.guardian_1)["links"][0]["notices"][0]
        self.service.mark_notice_read(
            self.guardian_1, {"link_id": "link_active", "notice_id": current["id"],
                              "version": current["version"]})
        self.service.reply_notice(
            self.guardian_1, {"link_id": "link_active", "notice_id": current["id"],
                              "version": current["version"], "choice": "agree"})

    def test_notice_version_is_rechecked_atomically_inside_the_write(self):
        first = self._publish()
        # Capture the published screen state the guardian would have loaded,
        # then republish so that the pre-check can still be fooled by it.
        stale = self.db.collection("guardianNotices").document(
            first["notice_id"]).get().to_dict()
        self.service.publish_notice(self.teacher_1, {
            "class_id": "class_1", "notice_id": first["notice_id"], "expected_version": 1,
            "title": "수정된 안내", "content": "새 내용", "kind": "consent", "target_type": "all"})
        with patch.object(self.service, "_visible_notice", return_value=stale):
            self.assert_error("NOTICE_VERSION_CHANGED", self.service.reply_notice,
                              self.guardian_1, {"link_id": "link_active",
                                                "notice_id": first["notice_id"],
                                                "version": 1, "choice": "agree"})
            self.assert_error("NOTICE_VERSION_CHANGED", self.service.mark_notice_read,
                              self.guardian_1, {"link_id": "link_active",
                                                "notice_id": first["notice_id"],
                                                "version": 1})
        self.assertEqual(len(list(self.db.collection("guardianNoticeReplies").stream())), 0)
        self.assertEqual(len(list(self.db.collection("guardianNoticeReads").stream())), 0)

    def test_link_revocation_is_rechecked_atomically_inside_the_write(self):
        published = self._publish()
        original = self.service._require_guardian_link

        def revoke_after_precheck(guardian, link_id):
            link = original(guardian, link_id)
            self.db.collection("guardianLinks").document("link_active").update(
                {"status": "revoked"})
            return link

        with patch.object(self.service, "_require_guardian_link",
                          side_effect=revoke_after_precheck):
            self.assert_error("ACTIVE_LINK_REQUIRED", self._reply, published)
            self.assert_error("ACTIVE_LINK_REQUIRED", self._read, published)
        self.assertEqual(len(list(self.db.collection("guardianNoticeReplies").stream())), 0)

    def test_link_revision_change_hides_old_notice_until_republished(self):
        published = self._publish()
        self.db.collection("guardianLinks").document("link_active").update({"link_revision": 4})
        self.assertEqual(self.service.guardian_inbox(self.guardian_1)["links"][0]["notices"], [])
        self.assert_error("ACTIVE_LINK_REQUIRED", self.service.mark_notice_read,
                          self.guardian_1, {"link_id": "link_active",
                                            "notice_id": published["notice_id"],
                                            "version": published["version"]})
        republished = self.service.publish_notice(self.teacher_1, {
            "class_id": "class_1", "notice_id": published["notice_id"], "expected_version": 1,
            "title": "현장학습 동의", "content": "동의 여부를 선택해 주세요.",
            "kind": "consent", "target_type": "all"})
        self.assertEqual(republished["version"], 2)
        self.assertEqual(len(self.service.guardian_inbox(self.guardian_1)["links"][0]["notices"]), 1)

    def test_selected_targets_reject_pending_or_other_class_links(self):
        self.assert_error("ACTIVE_LINK_REQUIRED", self._publish,
                          target_type="selected", link_ids=["link_active", "link_pending"])
        self.assert_error("ACTIVE_LINK_REQUIRED", self._publish,
                          target_type="selected", link_ids=["link_other"])
        selected = self._publish(target_type="selected", link_ids=["link_active"])
        self.assertEqual(selected["target_count"], 1)
        self.assertEqual(self.service.guardian_inbox(self.guardian_2)["links"], [])

    def test_revoke_hides_notice_from_guardian_and_blocks_reply(self):
        published = self._publish()
        self.service.revoke_notice(self.teacher_1, {"notice_id": published["notice_id"]})
        self.assertEqual(self.service.guardian_inbox(self.guardian_1)["links"][0]["notices"], [])
        self.assert_error("NOTICE_VERSION_CHANGED", self._reply, published)
        self.assertEqual(self.service.teacher_notices(self.teacher_1, "class_1")[0]["status"], "revoked")

    def test_only_owning_teacher_can_publish_or_view_notices(self):
        self.assert_error("CLASS_ACCESS_DENIED", self.service.publish_notice, self.teacher_2, {
            "class_id": "class_1", "title": "권한 없음", "content": "내용",
            "kind": "notice", "target_type": "all"})
        self.assert_error("CLASS_ACCESS_DENIED", self.service.teacher_notices,
                          self.teacher_2, "class_1")

    def test_media_payload_is_rejected(self):
        self.assert_error("ATTACHMENTS_NOT_SUPPORTED", self.service.publish_notice, self.teacher_1, {
            "class_id": "class_1", "title": "첨부", "content": "내용", "kind": "notice",
            "target_type": "all", "attachments": ["a.png"]})


# ==============================================================================
# B04: manual attendance
# ==============================================================================

class AttendanceTests(SyntheticBase):
    def test_default_is_unrecorded_and_kst_date_is_used(self):
        day = self.attendance.day(self.teacher_1, "class_1")
        self.assertEqual(day["date"], today_kst().isoformat())
        self.assertEqual(day["recorded_count"], 0)
        self.assertEqual(day["unrecorded_count"], 2)
        self.assertTrue(all(row["status"] is None for row in day["students"]))
        self.assertTrue(all(row["revision"] == 0 for row in day["students"]))
        self.assertEqual(day["disclaimer"], ATTENDANCE_DISCLAIMER)
        self.assertIn("공식 출결", day["disclaimer"])

    def test_one_record_per_student_and_minimal_audit_history(self):
        result = self.attendance.save(self.teacher_1, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": "student_1", "status": "present", "revision": 0},
                      {"student_id": "student_2", "status": "late", "revision": 0}]})
        self.assertEqual(result["saved_count"], 2)
        records = list(self.db.collection("attendanceRecords").stream())
        self.assertEqual(len(records), 2)
        self.assertEqual({row.id for row in records},
                         {"class_1__2026-10-26__student_1", "class_1__2026-10-26__student_2"})

        day = self.attendance.day(self.teacher_1, "class_1", "2026-10-26")
        revisions = {row["student_id"]: row["revision"] for row in day["students"]}
        self.assertEqual(revisions, {"student_1": 1, "student_2": 1})

        again = self.attendance.save(self.teacher_1, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": "student_1", "status": "present",
                       "revision": revisions["student_1"]}]})
        self.assertEqual(again["saved_count"], 0)
        self.assertEqual(again["unchanged_count"], 1)
        self.assertEqual(len(list(self.db.collection("attendanceChanges").stream())), 2)

        changed = self.attendance.save(self.teacher_1, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": "student_1", "status": "absent",
                       "revision": revisions["student_1"]}]})
        self.assertEqual(changed["saved_count"], 1)
        self.assertEqual(changed["records"][0]["revision"], 2)
        record = self.db.collection("attendanceRecords").document(
            "class_1__2026-10-26__student_1").get().to_dict()
        self.assertEqual(record["status"], "absent")
        self.assertEqual(record["revision"], 2)
        self.assertTrue(record["reference_only"])

        changes = [row.to_dict() for row in self.db.collection("attendanceChanges").stream()
                   if row.to_dict()["student_id"] == "student_1"]
        self.assertEqual(len(changes), 2)
        latest = changes[-1]
        self.assertEqual(latest["previous_status"], "present")
        self.assertEqual(latest["new_status"], "absent")
        self.assertEqual(latest["changed_by"], "teacher_1")
        self.assertIn("changed_at", latest)
        self.assertFalse({"reason", "evidence", "note", "memo"} & set(latest))
        self.assertEqual(set(latest), {"id", "record_id", "class_id", "teacher_id", "date",
                                       "student_id", "previous_status", "new_status",
                                       "changed_by", "changed_at"})

    def test_revision_is_required_for_each_item(self):
        self.assert_error("EXPECTED_REVISION_REQUIRED", self.attendance.save, self.teacher_1, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": "student_1", "status": "present"}]})
        self.assert_error("EXPECTED_REVISION_REQUIRED", self.attendance.save, self.teacher_1, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": "student_1", "status": "present", "revision": "1"}]})
        self.assertEqual(len(list(self.db.collection("attendanceRecords").stream())), 0)

    def test_stale_revision_rejects_every_item_without_partial_write(self):
        self.attendance.save(self.teacher_1, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": "student_1", "status": "present", "revision": 0},
                      {"student_id": "student_2", "status": "late", "revision": 0}]})
        # Another window changes student_2 first.
        self.attendance.save(self.teacher_1, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": "student_2", "status": "absent", "revision": 1}]})

        self.assert_error("ATTENDANCE_REVISION_CONFLICT", self.attendance.save, self.teacher_1, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": "student_1", "status": "absent", "revision": 1},
                      {"student_id": "student_2", "status": "present", "revision": 1}]})

        first = self.db.collection("attendanceRecords").document(
            "class_1__2026-10-26__student_1").get().to_dict()
        second = self.db.collection("attendanceRecords").document(
            "class_1__2026-10-26__student_2").get().to_dict()
        self.assertEqual(first["status"], "present")
        self.assertEqual(first["revision"], 1)
        self.assertEqual(second["status"], "absent")
        self.assertEqual(second["revision"], 2)
        changes = [row.to_dict() for row in self.db.collection("attendanceChanges").stream()]
        self.assertEqual(len(changes), 3)
        self.assertFalse(any(row["new_status"] == "present" for row in changes
                             if row["student_id"] == "student_2"))

    def test_fresh_revisions_update_multiple_students_together(self):
        day = self.attendance.day(self.teacher_1, "class_1", "2026-10-26")
        result = self.attendance.save(self.teacher_1, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": row["student_id"], "status": "present",
                       "revision": row["revision"]} for row in day["students"]]})
        self.assertEqual(result["saved_count"], 2)
        self.assertEqual({row["revision"] for row in result["records"]}, {1})
        refreshed = self.attendance.day(self.teacher_1, "class_1", "2026-10-26")
        self.assertEqual({row["revision"] for row in refreshed["students"]}, {1})
        self.assertEqual(refreshed["recorded_count"], 2)

    def test_duplicate_items_and_non_members_are_rejected(self):
        self.assert_error("DUPLICATE_ATTENDANCE", self.attendance.save, self.teacher_1, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": "student_1", "status": "present", "revision": 0},
                      {"student_id": "student_1", "status": "late", "revision": 0}]})
        self.assert_error("CLASS_ACCESS_DENIED", self.attendance.save, self.teacher_1, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": "student_3", "status": "present", "revision": 0}]})
        self.assert_error("CLASS_ACCESS_DENIED", self.attendance.save, self.teacher_2, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": "student_1", "status": "present", "revision": 0}]})
        self.assert_error("ATTENDANCE_STATUS_INVALID", self.attendance.save, self.teacher_1, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": "student_1", "status": "excused", "revision": 0}]})

    def test_future_and_malformed_dates_are_rejected(self):
        future = (today_kst() + timedelta(days=1)).isoformat()
        self.assert_error("INVALID_DATE", self.attendance.day, self.teacher_1, "class_1", future)
        self.assert_error("INVALID_DATE", self.attendance.day, self.teacher_1, "class_1", "2026-13-01")
        self.assert_error("INVALID_DATE", self.attendance.day, self.teacher_1, "class_1", "2026-1-1")

    def test_inactive_student_disappears_and_is_not_updated(self):
        self.attendance.save(self.teacher_1, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": "student_1", "status": "present", "revision": 0}]})
        self.db.collection("classMemberships").document("class_1__student_1").update({"active": False})
        day = self.attendance.day(self.teacher_1, "class_1", "2026-10-26")
        self.assertEqual([row["student_id"] for row in day["students"]], ["student_2"])
        self.assertEqual(day["recorded_count"], 0)
        self.assert_error("CLASS_ACCESS_DENIED", self.attendance.save, self.teacher_1, {
            "class_id": "class_1", "date": "2026-10-26",
            "items": [{"student_id": "student_1", "status": "absent", "revision": 1}]})


# ==============================================================================
# HTTP route dispatch and origin checks
# ==============================================================================

class FakeSettings:
    public_origin = "https://example.test"
    onboarding_required = False
    mode = "test"


class MockHandler:
    def __init__(self, command, path, headers=None, body=None, cookie=""):
        self.command = command
        self.path = path
        self.headers = headers or {}
        self.body = body
        self._cookie = cookie
        self.status = None
        self.response = None
        self.client_address = ("127.0.0.1", 12345)

    def cookie_value(self):
        return self._cookie

    def read_json(self, limit):
        return self.body

    def send_json(self, status, payload, headers=None):
        self.status = status
        self.response = payload
        self.response_headers = headers

    def identity_error(self, error):
        self.send_json(getattr(error, "status", 500),
                       {"error": str(error), "code": getattr(error, "code", "SERVER_ERROR")})


class RouteTests(SyntheticBase):
    def setUp(self):
        super().setUp()
        self.settings = FakeSettings()
        self.portal = FakeGuardianPortal(self.identity)

    def _guardian(self, handler, path):
        return dispatch_guardian_route(
            handler, path, settings=self.settings, identity_provider=lambda: self.identity,
            service_provider=lambda: self.portal, account_setup_provider=lambda: None,
            engagement_provider=lambda: self.service)

    def _attendance(self, handler, path):
        return dispatch_attendance_route(
            handler, path, settings=self.settings, identity_provider=lambda: self.identity,
            service_provider=lambda: self.attendance)

    def test_guardian_posts_require_trusted_origin(self):
        handler = MockHandler("POST", "/api/essay/guardian/notice-publish",
                              headers={"Origin": "https://attacker.test"},
                              body={"class_id": "class_1"}, cookie="teacher_1_cookie")
        self.assertTrue(self._guardian(handler, handler.path))
        self.assertEqual(handler.status, 403)
        self.assertEqual(handler.response["code"], "ORIGIN_REJECTED")

        ok = MockHandler("POST", "/api/essay/guardian/notice-publish",
                         headers={"Origin": "https://example.test"},
                         body={"class_id": "class_1", "title": "안내", "content": "내용",
                               "kind": "notice", "target_type": "all"},
                         cookie="teacher_1_cookie")
        self.assertTrue(self._guardian(ok, ok.path))
        self.assertEqual(ok.status, 200, ok.response)
        self.assertEqual(ok.response["status"], "published")

    def test_guardian_route_separates_guardian_and_teacher_sessions(self):
        guardian = MockHandler("GET", "/api/essay/guardian/inbox",
                               cookie="guardian_1_cookie")
        self.assertTrue(self._guardian(guardian, guardian.path))
        self.assertEqual(guardian.status, 200, guardian.response)
        self.assertIn("links", guardian.response)

        student = MockHandler("GET", "/api/essay/guardian/inbox", cookie="teacher_1_cookie")
        # A teacher session is not a guardian session; the portal rejects it.
        self.assertTrue(self._guardian(student, student.path))
        self.assertEqual(student.status, 401)

    def test_guardian_translation_preview_route_returns_review_text(self):
        handler = MockHandler("POST", "/api/essay/guardian/message-translation-preview",
                              headers={"Origin": "https://example.test"},
                              body={"link_id": "link_active", "body": "내일 준비물을 챙겨 주세요.",
                                    "target_language": "en"},
                              cookie="teacher_1_cookie")
        self.assertTrue(self._guardian(handler, handler.path))
        self.assertEqual(handler.status, 200, handler.response)
        self.assertEqual(handler.response["text"], "내일 준비물을 챙겨 주세요.")
        self.assertEqual(handler.response["status"], "preview")
        self.assertIn("preview_hash", handler.response)
        self.assertIn("외부 AI 제공자에게 전송", handler.response["notice"])

    def test_attendance_route_origin_role_and_method_checks(self):
        bad = MockHandler("POST", "/api/essay/attendance-save",
                          headers={"Origin": "https://attacker.test"},
                          body={"class_id": "class_1"}, cookie="teacher_1_cookie")
        self.assertTrue(self._attendance(bad, bad.path))
        self.assertEqual(bad.status, 403)
        self.assertEqual(bad.response["code"], "ORIGIN_REJECTED")

        wrong_method = MockHandler("POST", "/api/essay/attendance", cookie="teacher_1_cookie")
        self.assertTrue(self._attendance(wrong_method, "/api/essay/attendance"))
        self.assertEqual(wrong_method.status, 405)

        good = MockHandler("GET", "/api/essay/attendance?class_id=class_1&date=2026-10-26",
                           cookie="teacher_1_cookie")
        self.assertTrue(self._attendance(good, "/api/essay/attendance"))
        self.assertEqual(good.status, 200, good.response)
        self.assertEqual(good.response["date"], "2026-10-26")

        student = MockHandler("GET", "/api/essay/attendance?class_id=class_1",
                              cookie="guardian_1_cookie")
        self.assertTrue(self._attendance(student, "/api/essay/attendance"))
        self.assertEqual(student.status, 403)
        self.assertEqual(student.response["code"], "TEACHER_REQUIRED")


# ==============================================================================
# Retention integration for the new class-scoped collections
# ==============================================================================

class GuardianEngagementRetentionTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        now = datetime.now(timezone.utc)
        self.old = now - timedelta(days=400)
        self.recent = now - timedelta(days=10)
        self.cutoff = (now - timedelta(days=365)).isoformat()

    def _put(self, collection, doc_id, class_id="class_1", **fields):
        self.db.collection(collection).document(doc_id).set(
            {"id": doc_id, "class_id": class_id, **fields})

    def _ids(self, records, collection):
        return {row["id"] for row in records[collection]}

    def test_retention_uses_current_mutable_timestamps_and_keeps_other_classes(self):
        self._put("guardianMessages", "old-message", created_at=self.old)
        self._put("guardianMessages", "recent-message", created_at=self.recent)
        self._put("guardianTranslationDrafts", "old-draft", created_at=self.old)
        self._put("guardianTranslationDrafts", "recent-draft", created_at=self.recent)
        # A notice republished/revoked recently is current even if first created long ago.
        self._put("guardianNotices", "republished-notice",
                  created_at=self.old, updated_at=self.recent)
        self._put("guardianNotices", "old-notice", created_at=self.old, updated_at=self.old)
        # An expired head takes its children with it, even when a child was touched recently.
        self._put("guardianNoticeVersions", "old-version",
                  notice_id="old-notice", published_at=self.recent)
        self._put("guardianNoticeVersions", "current-version",
                  notice_id="republished-notice", published_at=self.recent)
        self._put("guardianNoticeVersions", "old-snapshot-of-current-notice",
                  notice_id="republished-notice", published_at=self.old)
        # First read is stable; a later re-read must not extend retention forever.
        self._put("guardianNoticeReads", "old-read",
                  notice_id="old-notice", first_read_at=self.recent, read_at=self.recent)
        self._put("guardianNoticeReads", "recent-read",
                  notice_id="republished-notice", first_read_at=self.recent, read_at=self.recent)
        self._put("guardianNoticeReads", "old-read-of-current-notice",
                  notice_id="republished-notice", first_read_at=self.old, read_at=self.recent)
        self._put("guardianNoticeReplies", "old-reply",
                  notice_id="old-notice", created_at=self.recent, updated_at=self.recent)
        self._put("guardianNoticeReplies", "recent-reply",
                  notice_id="republished-notice", created_at=self.recent, updated_at=self.recent)
        self._put("guardianNoticeReplies", "old-reply-of-current-notice",
                  notice_id="republished-notice", created_at=self.old, updated_at=self.recent)
        # A corrected attendance record is current; its original creation is not enough to purge it.
        self._put("attendanceRecords", "corrected-record",
                  created_at=self.old, updated_at=self.recent)
        self._put("attendanceRecords", "old-record",
                  created_at=self.old, updated_at=self.old)
        self._put("attendanceChanges", "old-change", changed_at=self.old)
        self._put("attendanceChanges", "recent-change", changed_at=self.recent)
        self._put("guardianMessages", "other-class-message", class_id="class_2",
                  created_at=self.old)

        records = _expired_guardian_engagement(self.db, "class_1", self.cutoff)

        self.assertEqual(self._ids(records, "guardianMessages"), {"old-message"})
        self.assertEqual(self._ids(records, "guardianTranslationDrafts"), {"old-draft"})
        self.assertEqual(self._ids(records, "guardianNotices"), {"old-notice"})
        # Immutable child rows expire by their own event time even while the
        # current notice head remains; a fresh republish does not preserve an
        # old snapshot or old consent state forever.
        self.assertEqual(
            self._ids(records, "guardianNoticeVersions"),
            {"old-version", "old-snapshot-of-current-notice"},
        )
        self.assertEqual(
            self._ids(records, "guardianNoticeReads"),
            {"old-read", "old-read-of-current-notice"},
        )
        self.assertEqual(
            self._ids(records, "guardianNoticeReplies"),
            {"old-reply", "old-reply-of-current-notice"},
        )
        self.assertEqual(self._ids(records, "attendanceRecords"), {"old-record"})
        self.assertEqual(self._ids(records, "attendanceChanges"), {"old-change"})

    def test_missing_or_malformed_timestamps_are_never_deleted_automatically(self):
        self._put("guardianMessages", "missing-time")
        self._put("guardianMessages", "malformed-time", created_at="not-a-date")
        self._put("guardianNotices", "no-head-time", created_at="bad")
        self._put("attendanceRecords", "no-attendance-time", updated_at=None, created_at=None)

        records = _expired_guardian_engagement(self.db, "class_1", self.cutoff)

        self.assertEqual(records["guardianMessages"], [])
        self.assertEqual(records["guardianNotices"], [])
        self.assertEqual(records["attendanceRecords"], [])

    def test_preview_hash_stays_stable_when_no_new_records_are_present(self):
        legacy = retention_deletion_preview_hash(
            "class-1", ["v-1"], ["a-1"], ["m-1"], ["t-1"], ["g-1"], ["d-1"], ["vm-1"],
            ["job-1"], ["game-1"], ["diag-1"], ["guardian-report-1"])
        with_empty_group = retention_deletion_preview_hash(
            "class-1", ["v-1"], ["a-1"], ["m-1"], ["t-1"], ["g-1"], ["d-1"], ["vm-1"],
            ["job-1"], ["game-1"], ["diag-1"], ["guardian-report-1"], [])
        with_engagement = retention_deletion_preview_hash(
            "class-1", ["v-1"], ["a-1"], ["m-1"], ["t-1"], ["g-1"], ["d-1"], ["vm-1"],
            ["job-1"], ["game-1"], ["diag-1"], ["guardian-report-1"],
            ["guardianMessages:msg-1", "attendanceRecords:record-1"])
        reordered = retention_deletion_preview_hash(
            "class-1", ["v-1"], ["a-1"], ["m-1"], ["t-1"], ["g-1"], ["d-1"], ["vm-1"],
            ["job-1"], ["game-1"], ["diag-1"], ["guardian-report-1"],
            ["attendanceRecords:record-1", "guardianMessages:msg-1"])

        self.assertEqual(legacy, with_empty_group)
        self.assertNotEqual(legacy, with_engagement)
        self.assertEqual(with_engagement, reordered)


# ==============================================================================
# Backup scope, restore exclusions, deployment manifest, static UI
# ==============================================================================

class IntegrationSurfaceTests(unittest.TestCase):
    NEW_COLLECTIONS = {
        "guardianMessages", "guardianTranslationDrafts", "guardianNotices",
        "guardianNoticeVersions", "guardianNoticeReads", "guardianNoticeReplies",
        "attendanceRecords", "attendanceChanges",
    }

    def test_backup_scope_covers_new_collections_without_restoring_them(self):
        self.assertTrue(validate_coverage())
        included = {rule.collection for rule in included_rules()}
        self.assertTrue(self.NEW_COLLECTIONS <= included)
        from cloud.backup_scope import WHERE_CLASS, rule_for
        for name in self.NEW_COLLECTIONS:
            rule = rule_for(name)
            self.assertIn((WHERE_CLASS, "class_id"), rule.links, name)

        from cloud.backup_service import RESTORE_COLLECTIONS
        restore = set(RESTORE_COLLECTIONS)
        self.assertFalse(self.NEW_COLLECTIONS & restore)
        # A backup restore must never recreate a revoked guardian relationship.
        self.assertFalse({"guardianInvites", "guardianLinks", "guardianReports"} & restore)

        from cloud.backup_manifest import MAX_COLLECTIONS
        self.assertLessEqual(len(included), MAX_COLLECTIONS)

    def test_backup_scope_excludes_school_admin_memberships(self):
        from cloud.backup_scope import excluded_rules, rule_for
        from cloud.backup_service import RESTORE_COLLECTIONS

        self.assertTrue(validate_coverage())
        included = {rule.collection for rule in included_rules()}
        self.assertNotIn("schoolAdminMemberships", included)
        self.assertIn("schoolAdminMemberships",
                      {rule.collection for rule in excluded_rules()})

        rule = rule_for("schoolAdminMemberships")
        self.assertEqual(rule.links, ())
        self.assertEqual(rule.privacy, "identity")
        self.assertIn("school-registry-owned", rule.note)
        self.assertIn("revive a disabled role", rule.note)

        # Restore is a separate allowlist: an excluded rule must never be
        # restorable, or a teacher backup could recreate an administrator.
        self.assertNotIn("schoolAdminMemberships", set(RESTORE_COLLECTIONS))

    def test_indexes_cover_attendance_and_expire_translation_drafts(self):
        import json
        config = json.loads((ROOT / "cloud" / "firestore.indexes.json").read_text(encoding="utf-8"))
        # The file may be in Firebase's exported form, which appends the implicit
        # __name__ field and a density value; compare only the declared shape.
        def shape(index):
            return (index.get("collectionGroup"), index.get("queryScope"),
                    tuple((f.get("fieldPath"), f.get("order")) for f in index.get("fields", [])
                          if f.get("fieldPath") != "__name__"))
        self.assertIn(
            ("attendanceRecords", "COLLECTION",
             (("class_id", "ASCENDING"), ("date", "ASCENDING"))),
            [shape(index) for index in config["indexes"]])
        self.assertIn(
            {"collectionGroup": "guardianTranslationDrafts", "fieldPath": "expires_at",
             "ttl": True, "indexes": []},
            config["fieldOverrides"])

    def test_deploy_and_prepare_lists_include_new_modules(self):
        deploy = (ROOT / "scripts" / "firebase_deploy.py").read_text(encoding="utf-8")
        for name in ("cloud/guardian_engagement.py", "cloud/attendance.py",
                     "cloud/attendance_routes.py"):
            self.assertIn(name, deploy)
        prepare = (ROOT / "scripts" / "firebase_prepare.py").read_text(encoding="utf-8")
        self.assertIn("cloud/site/cloud-attendance-teacher-ui.js", prepare)
        self.assertIn("cloud/site/cloud-guardian-teacher-ui.js", prepare)

    def test_guardian_ui_wires_tabs_messages_and_notices(self):
        html = (ROOT / "cloud" / "site" / "guardian.html").read_text(encoding="utf-8")
        js = "".join(path.read_text(encoding="utf-8") for path in sorted((ROOT / "cloud" / "site").glob("guardian*.js")))
        css = (ROOT / "cloud" / "site" / "guardian-extra.css").read_text(encoding="utf-8")

        for marker in ('data-guardian-tab="records"', 'data-guardian-tab="messages"',
                       'data-guardian-tab="notices"', 'id="messages-panel"',
                       'id="notices-panel"'):
            self.assertIn(marker, html)
        for marker in ("loadPortal()", "request('inbox')", "request('message-reply'",
                       "request('notice-reply'", "request('notice-read'",
                       "request('inbox-read'", "showPortalTab", "읽음만으로는"):
            self.assertIn(marker, js)
        self.assertNotIn("innerHTML", js)
        # The row CSS class must be set as a class name, not rendered as text.
        self.assertIn("node('div', null, 'message-row ' +", js)
        self.assertNotIn("node('div', 'message-row", js)
        # The guardian sends the version that was on screen and recovers from edits.
        self.assertIn("version: notice.version", js)
        self.assertIn("NOTICE_VERSION_CHANGED", js)
        # GBOOK-1 replaced the .portal-tabs list with the open-book pages (dots and arrows in guardian.css).
        for marker in (".thread-card", ".message-row", ".notice-card", ".notice-choices",
                       "@media(max-width:760px)"):
            self.assertIn(marker, css)

    def test_guardian_read_actions_are_explicit_per_item(self):
        js = "".join(path.read_text(encoding="utf-8") for path in sorted((ROOT / "cloud" / "site").glob("guardian*.js")))
        start = js.index("function showPortalTab")
        end = js.index("document.querySelectorAll('[data-guardian-tab]')", start)
        tab_body = js[start:end]
        # Opening a tab must not send any read request.
        self.assertNotIn("request(", tab_body)
        self.assertNotIn("inbox-read", tab_body)
        self.assertNotIn("notice-read", tab_body)
        self.assertNotIn("markMessagesRead", js)
        self.assertNotIn("markNoticesRead", js)
        # Exactly one explicit action per item type, scoped to one link or notice.
        self.assertEqual(js.count("request('inbox-read'"), 1)
        self.assertEqual(js.count("request('notice-read'"), 1)
        for marker in ("data-read-link", "data-read-notice",
                       "이 대화를 읽음으로 표시", "이 가정통신문 읽음 확인",
                       "version: notice.version", "읽음은 동의와 별개입니다"):
            self.assertIn(marker, js)

    def test_teacher_ui_exposes_explicit_translation_and_notice_versioning(self):
        js = (ROOT / "cloud" / "site" / "cloud-guardian-teacher-ui.js").read_text(encoding="utf-8")
        for marker in ("guardian/message-send", "guardian/message-translate",
                       "guardian/message-translation-preview",
                       "guardian/message-translation-save", "guardian/notice-publish",
                       "guardian/notice-revoke", "confirm_external",
                       "외부 AI 전송 확인", "위 내용을 외부 AI 제공자에게 전송하는 데 동의합니다.",
                       "확인된 개인정보: ", "이 부분도 그대로 전송됩니다.",
                       "이 메시지 번역 초안", "원문은 그대로 유지됩니다",
                       "자동으로 발송되지 않습니다",
                       "이전 차수 회신은 현재 회신으로 집계되지 않습니다",
                       "법적 전자서명이나 공식 동의로 인정되지 않습니다"):
            self.assertIn(marker, js)
        # The old blanket claim is inaccurate: names and e-mail addresses can be
        # included in the exact text the teacher sends to the provider.
        self.assertNotIn("학생 이름·이메일·학급 ID는 전송하지 않습니다", js)
        self.assertNotIn("innerHTML", js)

    def test_attendance_ui_is_manual_and_disclaimed(self):
        js = (ROOT / "cloud" / "site" / "cloud-attendance-teacher-ui.js").read_text(encoding="utf-8")
        for marker in ("attendance-save", "미기록", "공식 출결",
                       "로그인·제출·게임", "교사가 직접 입력"):
            self.assertIn(marker, js)
        # Stale responses are ignored and stale writes are rejected.
        for marker in ("loadToken", "selectionKey()", "ATTENDANCE_REVISION_CONFLICT",
                       "revision:revisions.get(studentId)||0",
                       "다른 창에서 출결이 먼저 바뀌었습니다"):
            self.assertIn(marker, js)
        self.assertNotIn("innerHTML", js)

    def test_translation_provider_payload_is_fixed_in_source(self):
        source = (ROOT / "cloud" / "evaluation_ai.py").read_text(encoding="utf-8")
        self.assertIn('{"text": text, "target_language": target_language}', source)
        self.assertIn('"external_payload_fields": ["text", "target_language"]', source)


if __name__ == "__main__":
    unittest.main()
