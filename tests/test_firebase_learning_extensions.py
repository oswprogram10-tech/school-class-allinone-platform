"""Unit tests for LearningExtensionsService covering the 10 critical security & isolation scenarios.

Runs completely offline without real GCP or network dependencies.
Validates permission boundaries, optimistic concurrency 409s, token invalidation,
privacy requests, grading privacy in compare/statistics, idempotent common feedback,
tamper-proof packages, clinical term blocking, anonymous peer review moderation/reporting,
encrypted offline keys, and clean fixture deletion.
"""
import base64
import copy
import hashlib
import io
import json
import time
import threading
import unittest
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from cloud.identity import IdentityError, _digest, _email_key, grant_is_active
from cloud.assessment_data import AssessmentDataService
from cloud.evaluation_materials import EvaluationMaterialsService
from cloud.learning_extensions import (
    BUILTIN_W32_TEMPLATE,
    COLLECTIONS,
    DEFAULT_PEER_ALIASES,
    LEVEL_TEMPLATES,
    MAX_VOICE_MEDIA_BYTES,
    READ_ACTIONS,
    WRITE_ACTIONS,
    LearningExtensionsService,
)

# ==============================================================================
# In-Memory High-Fidelity Firestore Mock for Offline Unit Tests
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
        if transaction is not None:
            transaction.record_read()
        return self.col_ref._get_snapshot(self.id)

    def set(self, data):
        self.col_ref._set_data(self.id, data)

    def create(self, data):
        if self.id in self.col_ref._docs:
            raise ValueError("document already exists")
        self.col_ref._set_data(self.id, data)

    def update(self, data):
        self.col_ref._update_data(self.id, data)

    def delete(self):
        self.col_ref._delete_data(self.id)


class MockQuery:
    def __init__(self, col_ref, filters=None, order_bys=None, max_results=None):
        self.col_ref = col_ref
        self.filters = filters or []
        self.order_bys = order_bys or []
        self.max_results = max_results

    def where(self, field, op, value):
        new_filters = list(self.filters)
        new_filters.append((field, op, value))
        return MockQuery(self.col_ref, new_filters, self.order_bys, self.max_results)

    def order_by(self, field, direction="ASCENDING"):
        return MockQuery(self.col_ref, self.filters, self.order_bys + [(field, direction)], self.max_results)

    def limit(self, count):
        return MockQuery(self.col_ref, self.filters, self.order_bys, count)

    def stream(self, transaction=None):
        if transaction is not None:
            transaction.record_read()
        matches = []
        for doc_id, data in list(self.col_ref._docs.items()):
            match = True
            for field, op, val in self.filters:
                doc_val = data.get(field)
                if op == "==":
                    if doc_val != val:
                        match = False
                        break
                elif op == ">":
                    if doc_val is None or doc_val <= val:
                        match = False
                        break
                elif op == "<":
                    if doc_val is None or doc_val >= val:
                        match = False
                        break
                elif op == "in":
                    if doc_val not in val:
                        match = False
                        break
            if match:
                matches.append((doc_id, data))
        for field, direction in reversed(self.order_bys):
            matches.sort(key=lambda pair: pair[1].get(field), reverse=direction == "DESCENDING")
        if self.max_results is not None:
            matches = matches[:self.max_results]
        for doc_id, data in matches:
            yield MockSnapshot(doc_id, data, exists=True, col_ref=self.col_ref)


class MockCollectionReference:
    def __init__(self, db, name):
        self.db = db
        self.name = name
        self._docs = {}

    def document(self, doc_id=None):
        if not doc_id:
            doc_id = uuid.uuid4().hex
        return MockDocumentReference(self, str(doc_id))

    def _get_snapshot(self, doc_id):
        if doc_id in self._docs:
            return MockSnapshot(doc_id, self._docs[doc_id], exists=True, col_ref=self)
        return MockSnapshot(doc_id, None, exists=False, col_ref=self)

    def _set_data(self, doc_id, data):
        self._docs[doc_id] = copy.deepcopy(data)
        self.db.revision += 1

    def _update_data(self, doc_id, data):
        if doc_id not in self._docs:
            self._docs[doc_id] = {}
        self._docs[doc_id].update(copy.deepcopy(data))
        self.db.revision += 1

    def _delete_data(self, doc_id):
        self._docs.pop(doc_id, None)
        self.db.revision += 1

    def where(self, field, op, value):
        return MockQuery(self, [(field, op, value)])

    def limit(self, count):
        return MockQuery(self).limit(count)

    def stream(self):
        for doc_id, data in list(self._docs.items()):
            yield MockSnapshot(doc_id, data, exists=True, col_ref=self)


class MockBatch:
    def __init__(self, db):
        self.db = db
        self._actions = []

    def set(self, ref, data, merge=False):
        # Firestore's set(..., merge=True) is an update when the document
        # exists and a create when it does not. The transaction fixture uses
        # update semantics, which also creates a missing mock document.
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
            for index, (act, ref, data) in enumerate(self._actions):
                if self.db.fail_commit_after == index:
                    self.db.fail_commit_after = None
                    raise RuntimeError("synthetic commit failure")
                if act == "create":
                    if ref.get().exists:
                        raise AssertionError("create must not overwrite existing documents")
                    ref.set(data)
                elif act == "set":
                    ref.set(data)
                elif act == "update":
                    ref.update(data)
                elif act == "delete":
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
            raise AssertionError("Firestore transactions require all reads before writes")

    def get(self, ref):
        return ref.get(transaction=self)


class MockFirestore:
    def __init__(self):
        self._cols = {}
        self.revision = 0
        self.fail_commit_after = None
        self.before_commit = None
        self.lock = threading.RLock()

    def collection(self, name):
        if name not in self._cols:
            self._cols[name] = MockCollectionReference(self, name)
        return self._cols[name]

    def batch(self):
        return MockBatch(self)

    def transaction(self, max_attempts=5):
        return MockTransaction(self)


# ==============================================================================
# Mock Associated Cloud Services
# ==============================================================================

class MockIdentityService:
    def __init__(self, db):
        self.db = db

    @property
    def _transactional(self):
        def dec(fn):
            def wrapper(*args, **kwargs):
                transaction = args[0]
                with self.db.lock:
                    for _ in range(5):
                        transaction._actions.clear()
                        revision = self.db.revision
                        result = fn(*args, **kwargs)
                        if self.db.before_commit:
                            hook, self.db.before_commit = self.db.before_commit, None
                            hook()
                        if revision != self.db.revision:
                            continue
                        transaction.commit()
                        return result
                    raise AssertionError("synthetic transaction retry limit")
            return wrapper
        return dec

    def _teacher_profile(self, uid):
        for snap in self.db.collection("teachers").where("uid", "==", uid).stream():
            doc = snap.to_dict() or {}
            if doc.get("active") is True:
                return {"id": snap.id, "role": "teacher", "name": doc.get("name", "교사"), "login": doc.get("email", "")}
        raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")

    def _require_school_decision(self, room):
        pass

    def authorize_teacher_class(self, uid, class_id, action="read", subject=None, roster=False):
        teacher = self._teacher_profile(uid)
        room_snap = self.db.collection("classes").document(class_id).get()
        if not room_snap.exists:
            raise IdentityError("활성 학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        room = room_snap.to_dict() or {}
        if room.get("active") is not True or room.get("status") == "archived":
            raise IdentityError("활성 학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        if room.get("owner_id") == teacher["id"]:
            return room

        grant_snap = self.db.collection("classTeacherGrants").document(f"{class_id}__{teacher['id']}").get()
        if not grant_snap.exists:
            raise IdentityError("이 학급 또는 작업의 권한이 없거나 종료되었습니다.", 403, "CLASS_ACCESS_DENIED")
        grant = grant_snap.to_dict() or {}
        if not grant_is_active(grant):
            raise IdentityError("이 학급 또는 작업의 권한이 없거나 종료되었습니다.", 403, "CLASS_ACCESS_DENIED")

        actions = grant.get("actions", [])
        if action not in actions:
            raise IdentityError("이 학급 또는 작업의 권한이 없거나 종료되었습니다.", 403, "CLASS_ACCESS_DENIED")

        subjects = grant.get("subjects", [])
        if subjects and not roster and subject not in subjects:
            raise IdentityError("이 학급 또는 작업의 권한이 없거나 종료되었습니다.", 403, "CLASS_ACCESS_DENIED")

        return room

    def authorize_student_class(self, student_id, class_id):
        s_snap = self.db.collection("students").document(student_id).get()
        if not s_snap.exists or (s_snap.to_dict() or {}).get("active") is not True:
            raise IdentityError("학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        m_snap = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
        if not m_snap.exists or (m_snap.to_dict() or {}).get("active") is not True:
            raise IdentityError("학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        c_snap = self.db.collection("classes").document(class_id).get()
        if not c_snap.exists or (c_snap.to_dict() or {}).get("active") is not True or (c_snap.to_dict() or {}).get("status") == "archived":
            raise IdentityError("학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        return c_snap.to_dict()

    def lesson_login(self, payload, remote_addr=""):
        token = payload.get("token", "")
        token_hash = _digest(token)
        t_ref = self.db.collection("lessonEntryTokens").document(token_hash)
        t_snap = t_ref.get()
        if not t_snap.exists:
            raise IdentityError("수업 입장 카드가 만료되었거나 사용할 수 없습니다.", 401, "LESSON_TOKEN_INVALID")
        t_doc = t_snap.to_dict() or {}
        if t_doc.get("consumed") is True:
            raise IdentityError("수업 입장 카드가 만료되었거나 이미 사용되었습니다.", 401, "LESSON_TOKEN_INVALID")

        lesson_id = t_doc.get("lesson_id")
        l_snap = self.db.collection("lessons").document(lesson_id).get()
        if not l_snap.exists:
            raise IdentityError("수업 입장 카드가 만료되었거나 사용할 수 없습니다.", 401, "LESSON_TOKEN_INVALID")
        l_doc = l_snap.to_dict() or {}

        exp = l_doc.get("expires_at")
        exp_ts = exp.timestamp() if isinstance(exp, datetime) else float(exp)
        if l_doc.get("active") is not True or l_doc.get("closed_at") is not None or exp_ts <= time.time():
            raise IdentityError("수업 입장 카드가 만료되었거나 사용할 수 없습니다.", 401, "LESSON_TOKEN_INVALID")

        t_ref.update({"consumed": True, "consumed_at": datetime.now(timezone.utc)})
        return {"id": t_doc.get("student_id"), "role": "student"}, "mock-session-cookie"


class MockAssessmentService:
    def __init__(self, identity):
        self.identity = identity
        self.db = identity.db

    def _authorize_teacher_assignment(self, actor, assignment_id, action="read", tx=None):
        return AssessmentDataService(self.identity)._authorize_teacher_assignment(actor, assignment_id, action, tx)

    def _authorize_student_assignment(self, actor, assignment_id, tx=None):
        return AssessmentDataService(self.identity)._authorize_student_assignment(actor, assignment_id, tx=tx)

    def save_problem(self, actor, payload):
        return AssessmentDataService(self.identity).save_problem(actor, payload)

    def create_assignment(self, actor, payload):
        return AssessmentDataService(self.identity).create_assignment(actor, payload)

    def create_bundle(self, actor, payload):
        return AssessmentDataService(self.identity).create_bundle(actor, payload)

    def _require_learning_review(self, problem, teacher_id, tx=None):
        return AssessmentDataService(self.identity)._require_learning_review(
            problem, teacher_id, tx)


class MockMaterialsService:
    _get_policy_for_class = EvaluationMaterialsService._get_policy_for_class
    _is_policy_approved = EvaluationMaterialsService._is_policy_approved
    processing_allowed = EvaluationMaterialsService.processing_allowed

    def __init__(self, db):
        self.db = db
        self.blobs = {}

    def _encrypt_secret(self, raw_str, owner_id):
        key = hashlib.sha256(("materials-secret:" + owner_id).encode("utf-8")).digest()
        nonce = b"\x00" * 12
        raw_b = raw_str.encode("utf-8")
        ct = bytes(b ^ key[i % len(key)] for i, b in enumerate(raw_b))
        return base64.b64encode(ct).decode("ascii"), base64.b64encode(nonce).decode("ascii")

    def _decrypt_secret(self, enc_b64, nonce_b64, owner_id):
        key = hashlib.sha256(("materials-secret:" + owner_id).encode("utf-8")).digest()
        ct = base64.b64decode(enc_b64)
        dec = bytes(b ^ key[i % len(key)] for i, b in enumerate(ct))
        return dec.decode("utf-8")

    def upload_answer_media(self, actor, payload):
        mid = uuid.uuid4().hex
        self.blobs[mid] = payload
        self.db.collection("answerMedia").document(mid).set({
            "id": mid, "assignment_id": payload["assignment_id"],
            "student_id": payload["student_id"], "media_type": payload["media_type"],
            "answer_version_id": None,
        })
        return {"media_id": mid, "file_name": payload.get("file_name")}


# ==============================================================================
# Unit Test Suite: 10 Scenarios
# ==============================================================================

class TestFirebaseLearningExtensions(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.assessment = MockAssessmentService(self.identity)
        self.materials = MockMaterialsService(self.db)
        self.curriculum = None
        self.classroom = None
        self.service = LearningExtensionsService(
            self.identity, self.assessment, self.materials, self.curriculum, self.classroom
        )
        self.now = datetime.now(timezone.utc)

        # Seed synthetic fixtures
        self._seed_synthetic_data()

    def _seed_synthetic_data(self):
        # Teachers
        self.t_alice = {"id": "t_alice", "uid": "t_alice", "name": "김선생", "email": "alice@school.kr", "role": "teacher", "active": True}
        self.t_bob = {"id": "t_bob", "uid": "t_bob", "name": "박선생", "email": "bob@school.kr", "role": "teacher", "active": True}
        self.db.collection("teachers").document("t_alice").set(self.t_alice)
        self.db.collection("teachers").document("t_bob").set(self.t_bob)
        self.db.collection("teacherEmails").document(_email_key("alice@school.kr")).set({"uid": "t_alice", "active": True})
        self.db.collection("teacherEmails").document(_email_key("bob@school.kr")).set({"uid": "t_bob", "active": True})

        # Classes
        self.c1 = {"id": "class_1", "name": "4학년 1반", "owner_id": "t_alice", "status": "active", "active": True, "created_at": self.now}
        self.c2 = {"id": "class_2", "name": "4학년 2반", "owner_id": "t_bob", "status": "active", "active": True, "created_at": self.now}
        self.db.collection("classes").document("class_1").set(self.c1)
        self.db.collection("classes").document("class_2").set(self.c2)

        # Students
        self.s_charlie = {"id": "s_charlie", "name": "이학생", "login": "s-charlie", "role": "student", "active": True}
        self.s_david = {"id": "s_david", "name": "최학생", "login": "s-david", "role": "student", "active": True}
        self.s_eve = {"id": "s_eve", "name": "정학생", "login": "s-eve", "role": "student", "active": True}
        self.db.collection("students").document("s_charlie").set(self.s_charlie)
        self.db.collection("students").document("s_david").set(self.s_david)
        self.db.collection("students").document("s_eve").set(self.s_eve)

        # Memberships: Charlie and David in Class 1; Eve in Class 2
        self.db.collection("classMemberships").document("class_1__s_charlie").set({
            "class_id": "class_1", "student_id": "s_charlie", "number": "1", "active": True, "status": "active"
        })
        self.db.collection("classMemberships").document("class_1__s_david").set({
            "class_id": "class_1", "student_id": "s_david", "number": "2", "active": True, "status": "active"
        })
        self.db.collection("classMemberships").document("class_2__s_eve").set({
            "class_id": "class_2", "student_id": "s_eve", "number": "1", "active": True, "status": "active"
        })

        # Base Problem and Assignment for Class 1
        self.db.collection("problems").document("prob_sc").set({
            "id": "prob_sc", "title": "증발 실험", "subject": "과학", "evaluation_mode": "score",
            "rubrics": [{"id": "r1", "label": "관찰", "max_score": 5}], "author_id": "t_alice"
        })
        self.db.collection("assignments").document("assign_1").set({
            "id": "assign_1", "class_id": "class_1", "problem_id": "prob_sc",
            "status": "published",
            "snapshot": {"id": "prob_sc", "title": "증발 실험", "subject": "과학", "evaluation_mode": "score", "rubrics": [{"id": "r1", "label": "관찰", "max_score": 5}]}
        })

        policy = {"status": "approved", "retention_days": 30}
        self.db.collection("retentionPolicies").document("class_1").set(policy)
        policy_hash = hashlib.sha256(json.dumps(policy, sort_keys=True, ensure_ascii=False,
                                                separators=(",", ":")).encode()).hexdigest()
        for student in (self.s_charlie, self.s_david):
            self.db.collection("studentProcessingPermissions").document(f"class_1__{student['id']}__peer_review").set({
                "class_id": "class_1", "student_id": student["id"], "purpose": "peer_review",
                "state": "allowed", "policy_hash": policy_hash,
            })

    # --------------------------------------------------------------------------
    # Scenario 1: Teacher/Student Spoofing, Privilege Escalation & Subject Scopes
    # --------------------------------------------------------------------------
    def test_scenario_01_privilege_escalation_and_subject_scope_enforcement(self):
        # Teacher B cannot view Teacher A's class grants
        with self.assertRaises(IdentityError) as ctx:
            self.service.read(self.t_bob, "class-grants", {"class_id": ["class_1"]})
        self.assertEqual(ctx.exception.status, 403)

        # Student Charlie cannot view Student David's support profile
        with self.assertRaises(IdentityError) as ctx:
            self.service.read(self.s_charlie, "support-profile", {"student_id": ["s_david"], "class_id": ["class_1"]})
        self.assertEqual(ctx.exception.status, 403)

        # Non-member student Eve cannot log game event for class 1
        with self.assertRaises(IdentityError) as ctx:
            self.service.write(self.s_eve, "game-event", {
                "game_id": "game-evap", "class_id": "class_1", "event_type": "step", "sequence": 1
            })
        self.assertEqual(ctx.exception.status, 403)

        # Granting permissions with subject restriction (e.g. Science only)
        grant_res = self.service.write(self.t_alice, "class-grant-save", {
            "class_id": "class_1",
            "login": "bob@school.kr",
            "actions": ["read", "grade"],
            "subjects": ["과학"],
            "revision": 0,
        })
        self.assertEqual(grant_res["revision"], 1)

        # Teacher B querying grants is still rejected (only owner can configure/view grants)
        with self.assertRaises(IdentityError) as ctx:
            self.service.read(self.t_bob, "class-grants", {"class_id": ["class_1"]})
        self.assertEqual(ctx.exception.status, 403)

    # --------------------------------------------------------------------------
    # Scenario 2: Revocation of Co-teacher Grants & Class Archival Boundary
    # --------------------------------------------------------------------------
    def test_scenario_02_grant_revocation_and_class_archive_boundary(self):
        # Teacher Alice grants Teacher Bob read and assign permission
        self.service.write(self.t_alice, "class-grant-save", {
            "class_id": "class_1", "login": "bob@school.kr",
            "actions": ["read", "assign"], "subjects": [], "revision": 0,
        })

        # Alice revokes Bob's grant
        self.service.write(self.t_alice, "class-grant-save", {
            "class_id": "class_1", "login": "bob@school.kr",
            "actions": ["read", "assign"], "revoked": True, "revision": 1,
        })

        # Bob's attempt to access class 1 is immediately denied
        with self.assertRaises(IdentityError) as ctx:
            self.identity.authorize_teacher_class("t_bob", "class_1", "read")
        self.assertEqual(ctx.exception.status, 403)

        # Alice archives class 1
        arch_res = self.service.write(self.t_alice, "class-archive", {"class_id": "class_1", "restore": False})
        self.assertEqual(arch_res["status"], "archived")
        self.assertTrue(arch_res["records_preserved"])

        # Archived class immediately rejects student login and teacher class access
        with self.assertRaises(IdentityError) as ctx:
            self.identity.authorize_teacher_class("t_alice", "class_1", "read")
        self.assertEqual(ctx.exception.status, 403)

        # Alice restores class 1
        rest_res = self.service.write(self.t_alice, "class-archive", {"class_id": "class_1", "restore": True})
        self.assertEqual(rest_res["status"], "active")

    # --------------------------------------------------------------------------
    # Scenario 3: Lesson Token Expiry, Single-Use Invalidation & Re-entry Blocking
    # --------------------------------------------------------------------------
    def test_scenario_03_lesson_tokens_expiry_single_use_and_closure(self):
        # Teacher Alice opens lesson with 30 minutes duration
        open_res = self.service.write(self.t_alice, "lesson-open", {"class_id": "class_1", "minutes": 30})
        lesson_id = open_res["id"]
        cards = open_res["cards"]
        self.assertEqual(len(cards), 2)  # Charlie and David
        charlie_card = next(c for c in cards if c["name"] == "이학생")
        token_str = charlie_card["token"]

        # Trying to open another lesson in the same class while one is active returns 409
        with self.assertRaises(IdentityError) as ctx:
            self.service.write(self.t_alice, "lesson-open", {"class_id": "class_1", "minutes": 30})
        self.assertEqual(ctx.exception.status, 409)

        # Charlie logs in with token
        user, _ = self.identity.lesson_login({"token": token_str})
        self.assertEqual(user["id"], "s_charlie")

        # Re-using the same token fails (single-use)
        with self.assertRaises(IdentityError) as ctx:
            self.identity.lesson_login({"token": token_str})
        self.assertEqual(ctx.exception.status, 401)

        # Teacher closes lesson
        close_res = self.service.write(self.t_alice, "lesson-close", {"id": lesson_id})
        self.assertTrue(close_res["closed"])

        # Token for David (unconsumed prior to close) is now invalidated
        david_card = next(c for c in cards if c["name"] == "최학생")
        with self.assertRaises(IdentityError) as ctx:
            self.identity.lesson_login({"token": david_card["token"]})
        self.assertEqual(ctx.exception.status, 401)

    def test_lesson_close_backup_is_opt_in_and_failure_does_not_reopen_lesson(self):
        class BackupStub:
            def __init__(self, enabled, result=None, error=None):
                self.enabled = enabled
                self.result = result or {"status": "complete", "run_id": "backup-run-1"}
                self.error = error
                self.calls = []

            def get_policy(self, actor):
                return {"schedulable": True, "backup_on_lesson_close": self.enabled}

            def run_lesson_backup(stub, actor, lesson_id, **kwargs):
                stub.calls.append({"idempotency_key": "lesson-close:" + lesson_id})
                state = "saved" if stub.result["status"] == "complete" else "pending"
                if stub.error:
                    state = "failed"
                result = {"backup": state, "backup_run_id": stub.result["run_id"],
                          "backup_pending": state != "saved",
                          "backup_error": getattr(stub.error, "code", None)}
                self.db.collection("lessons").document(lesson_id).update({
                    "backup_state": state, "backup_run_id": stub.result["run_id"],
                    "backup_pending": state != "saved", "backup_error": result["backup_error"]})
                return result

        # Existing/default teacher policy does not create a backup at lesson close.
        disabled = BackupStub(False)
        self.service.backups = disabled
        opened = self.service.open_lesson(self.t_alice, {"class_id": "class_1"})
        closed = self.service.close_lesson(self.t_alice, {"id": opened["id"]})
        self.assertEqual(closed["backup"], "not_created")
        self.assertEqual(disabled.calls, [])

        # Explicit opt-in starts a single idempotent backup and stores its state.
        enabled = BackupStub(True)
        self.service.backups = enabled
        opened = self.service.open_lesson(self.t_alice, {"class_id": "class_1"})
        closed = self.service.close_lesson(self.t_alice, {"id": opened["id"]})
        self.assertEqual(closed["backup"], "saved")
        self.assertEqual(closed["backup_run_id"], "backup-run-1")
        self.assertEqual(enabled.calls, [{"idempotency_key": "lesson-close:" + opened["id"]}])
        saved = self.db.collection("lessons").document(opened["id"]).get().to_dict()
        self.assertEqual(saved["backup_state"], "saved")
        self.assertEqual(saved["backup_run_id"], "backup-run-1")
        audit_count = len(list(self.db.collection("auditLogs").stream()))
        closed_again = self.service.close_lesson(self.t_alice, {"id": opened["id"]})
        self.assertEqual(closed_again["backup"], "saved")
        self.assertEqual(len(enabled.calls), 1)
        self.assertEqual(self.db.collection("lessons").document(opened["id"]).get().to_dict()["closed_at"], saved["closed_at"])
        self.assertEqual(len(list(self.db.collection("auditLogs").stream())), audit_count)

        # A storage outage is reported without undoing closure/token invalidation.
        failed = BackupStub(True, error=IdentityError("backup unavailable", 503, "BACKUP_BUCKET_UNAVAILABLE"))
        self.service.backups = failed
        opened = self.service.open_lesson(self.t_alice, {"class_id": "class_1"})
        closed = self.service.close_lesson(self.t_alice, {"id": opened["id"]})
        self.assertTrue(closed["closed"])
        self.assertEqual(closed["backup"], "failed")
        self.assertEqual(closed["backup_error"], "BACKUP_BUCKET_UNAVAILABLE")
        saved = self.db.collection("lessons").document(opened["id"]).get().to_dict()
        self.assertFalse(saved["active"])
        self.assertEqual(saved["backup_state"], "failed")

    # --------------------------------------------------------------------------
    # Scenario 4: Privacy Requests Scoping and Deletion Safety Safeguard
    # --------------------------------------------------------------------------
    def test_scenario_04_privacy_requests_isolation_and_deletion_safeguard(self):
        # Charlie creates deletion privacy request
        req = self.service.write(self.s_charlie, "privacy-request", {
            "class_id": "class_1", "kind": "deletion", "body": "작성한 모든 답안을 삭제해 주세요."
        })
        req_id = req["id"]
        self.assertEqual(req["status"], "pending")

        # Charlie sees it in his privacy requests
        charlie_reqs = self.service.read(self.s_charlie, "privacy-requests", {})
        self.assertEqual(len(charlie_reqs), 1)

        # David cannot see Charlie's privacy request
        david_reqs = self.service.read(self.s_david, "privacy-requests", {})
        self.assertEqual(len(david_reqs), 0)

        # Teacher Alice approves request (approval succeeds without data wipe)
        self.db.collection("schoolDecisions").document("t_alice").set({"status": "approved"})
        rev_res = self.service.write(self.t_alice, "privacy-review", {
            "id": req_id, "status": "approved", "response": "삭제 요청을 검토 승인했습니다."
        })
        self.assertEqual(rev_res["status"], "approved")

        # Attempting 'completed' status for deletion request returns 409 (operator manual procedure required)
        with self.assertRaises(IdentityError) as ctx:
            self.service.write(self.t_alice, "privacy-review", {
                "id": req_id, "status": "completed", "response": "삭제 완료"
            })
        self.assertEqual(ctx.exception.status, 409)

    # --------------------------------------------------------------------------
    # Scenario 5: Diff & Statistics Leak Prevention & Latest Confirmed Sampling
    # --------------------------------------------------------------------------
    def test_scenario_05_compare_leak_prevention_and_statistics_confirmed_sampling(self):
        # Create problem and assignment
        prob = self.db.collection("problems").document("prob_sc").set({
            "id": "prob_sc", "title": "증발 실험", "subject": "과학", "evaluation_mode": "score",
            "rubrics": [{"id": "r1", "label": "관찰", "max_score": 5}], "author_id": "t_alice"
        })
        self.db.collection("assignments").document("assign_1").set({
            "id": "assign_1", "class_id": "class_1", "problem_id": "prob_sc",
            "snapshot": {"id": "prob_sc", "title": "증발 실험", "subject": "과학", "evaluation_mode": "score", "rubrics": [{"id": "r1", "label": "관찰", "max_score": 5}]}
        })

        # Answer with version 1 (submitted) and version 2 (submitted)
        self.db.collection("answers").document("assign_1__s_charlie").set({
            "id": "ans_1", "assignment_id": "assign_1", "student_id": "s_charlie", "current_version": 2, "submission_status": "submitted"
        })
        self.db.collection("answerVersions").document("assign_1__s_charlie__1").set({
            "id": "assign_1__s_charlie__1", "answer_id": "ans_1", "version": 1, "body": "물이 조금 줄었다.", "submitted_at": "2026-10-15T10:00:00Z"
        })
        self.db.collection("answerVersions").document("assign_1__s_charlie__2").set({
            "id": "assign_1__s_charlie__2", "answer_id": "ans_1", "version": 2, "body": "물이 햇볕을 받아 증발하여 공기 중으로 날아갔다.", "submitted_at": "2026-10-15T11:00:00Z"
        })

        # Unconfirmed / private grading result on v2
        self.db.collection("gradingResults").document("g_v2").set({
            "id": "g_v2", "answer_version_id": "assign_1__s_charlie__2", "confirmed": False, "public": False, "total_score": 5, "feedback": "아주 잘 설명함"
        })

        # Student calls compare: unconfirmed result is NOT leaked (result is None)
        comp_student = self.service.read(self.s_charlie, "compare", {"assignment_id": ["assign_1"]})
        self.assertEqual(len(comp_student["versions"]), 2)
        self.assertIsNone(comp_student["versions"][1]["result"])
        self.assertTrue(len(comp_student["diff"]) > 0)

        # Teacher calls compare: grading result is visible
        comp_teacher = self.service.read(self.t_alice, "compare", {"assignment_id": ["assign_1"], "student_id": ["s_charlie"]})
        self.assertIsNotNone(comp_teacher["versions"][1]["result"])

        # Statistics: unconfirmed evaluation is NOT counted in statistics
        stats1 = self.service.read(self.t_alice, "statistics", {"class_id": ["class_1"]})
        self.assertEqual(stats1["groups"][0]["sample_students"], 0)

        # Confirm evaluation
        self.db.collection("gradingResults").document("g_v2").update({"confirmed": True, "public": True})
        stats2 = self.service.read(self.t_alice, "statistics", {"class_id": ["class_1"]})
        self.assertEqual(stats2["groups"][0]["sample_students"], 1)
        self.assertEqual(stats2["groups"][0]["mean"], 5.0)

    def test_scenario_11_choice_distribution_same_version_and_no_diagnosis(self):
        snapshot = {
            "id": "prob_mc", "title": "광합성 기체", "subject": "과학", "unit": "식물의 생활",
            "body": "광합성에 필요한 기체는 무엇일까요?", "evaluation_mode": "score",
            "question_type": "multiple_choice", "response_schema_version": 1,
            "question_config": {
                "options": [
                    {"id": "opt_co2", "text": "이산화탄소"},
                    {"id": "opt_o2", "text": "산소"},
                    {"id": "opt_n2", "text": "질소"},
                ],
                "correct_option_id": "opt_co2", "max_score": 10,
                "explanation": "식물은 이산화탄소를 흡수해 양분을 만듭니다.",
            },
            "rubrics": [{"id": "r1", "label": "문항 배점", "max_score": 10}],
        }
        self.db.collection("problems").document("prob_mc").set(copy.deepcopy(snapshot))
        self.db.collection("assignments").document("assign_mc").set({
            "id": "assign_mc", "class_id": "class_1", "problem_id": "prob_mc",
            "status": "published", "snapshot": copy.deepcopy(snapshot),
        })
        changed = copy.deepcopy(snapshot)
        changed["id"] = "prob_mc_changed"
        changed["question_config"]["options"] = [
            {"id": "opt_co2", "text": "이산화탄소"}, {"id": "opt_o2", "text": "산소"}]
        changed["question_config"]["correct_option_id"] = "opt_o2"
        self.db.collection("assignments").document("assign_mc_changed").set({
            "id": "assign_mc_changed", "class_id": "class_1", "problem_id": "prob_mc_changed",
            "status": "published", "snapshot": changed,
        })

        for sid, name in (("s_frank", "한학생"), ("s_grace", "윤학생")):
            self.db.collection("students").document(sid).set({
                "id": sid, "name": name, "login": sid, "role": "student", "active": True})
            self.db.collection("classMemberships").document(f"class_1__{sid}").set({
                "class_id": "class_1", "student_id": sid, "active": True, "status": "active"})

        def answer(sid, versions):
            self.db.collection("answers").document(f"assign_mc__{sid}").set({
                "id": f"ans_{sid}", "assignment_id": "assign_mc", "student_id": sid,
                "current_version": max(v[0] for v in versions), "submission_status": "submitted"})
            for version, at, structured, body in versions:
                self.db.collection("answerVersions").document(f"assign_mc__{sid}__{version}").set({
                    "id": f"assign_mc__{sid}__{version}", "answer_id": f"ans_{sid}",
                    "version": version, "at": at, "body": body,
                    "submitted_at": at, "structured_answer": structured})

        answer("s_charlie", [(1, "2026-10-15T10:00:00Z", {"selected_option_id": "opt_o2"}, "산소"),
                             (2, "2026-10-15T11:00:00Z", {"selected_option_id": "opt_co2"}, "이산화탄소")])
        answer("s_david", [(1, "2026-10-15T09:00:00Z", {"selected_option_id": "opt_co2"}, "이산화탄소")])
        answer("s_frank", [(1, "2026-10-15T09:30:00Z", None, "아직 고르지 못했습니다.")])
        answer("s_grace", [(1, "2026-10-15T09:45:00Z", {"selected_option_id": "opt_removed"}, "opt_removed")])
        # Eve still belongs to class_2 only; a leftover class_1 submission must be excluded.
        answer("s_eve", [(1, "2026-10-15T09:50:00Z", {"selected_option_id": "opt_o2"}, "산소")])

        stats = self.service.read(self.t_alice, "statistics", {"class_id": ["class_1"]})
        group = next(g for g in stats["groups"]
                     if g["problem"] == "광합성 기체" and len(g["choices"]["options"]) == 3)
        choices = group["choices"]
        self.assertTrue(choices["supported"])
        self.assertEqual([(o["id"], o["text"], o["correct"]) for o in choices["options"]],
                         [("opt_co2", "이산화탄소", True), ("opt_o2", "산소", False),
                          ("opt_n2", "질소", False)])
        self.assertEqual({o["id"]: o["selected_count"] for o in choices["options"]},
                         {"opt_co2": 2, "opt_o2": 0, "opt_n2": 0})
        self.assertEqual(choices["response_count"], 2)
        self.assertEqual(choices["non_response_count"], 1)
        self.assertEqual(choices["unrecognized_count"], 1)
        self.assertEqual(choices["excluded_inactive_count"], 1)
        self.assertEqual(group["records"], [], "선택 관찰은 확정 평가 기록으로 세지 않습니다.")
        latest = next(r for r in choices["records"] if r["student_id"] == "s_charlie")
        self.assertEqual((latest["choice_id"], latest["version"]), ("opt_co2", 2))
        self.assertEqual(choices["unit"], "식물의 생활")
        self.assertEqual(choices["explanation"], "식물은 이산화탄소를 흡수해 양분을 만듭니다.")
        self.assertIn("자동 모둠 배정을 만들지 않습니다", choices["note"])
        self.assertEqual(choices["graded_count"], 0)
        self.assertEqual(choices["ungraded_count"], 2)
        self.assertEqual(choices["published_count"], 0)
        self.assertNotIn("diagnosis", json.dumps(choices, ensure_ascii=False).lower())
        for key in ("scores", "feedback", "level", "total"):
            self.assertNotIn(key, choices["records"][0])

        changed_group = next(g for g in stats["groups"]
                             if g["problem"] == "광합성 기체" and len(g["choices"]["options"]) == 2)
        self.assertNotEqual(changed_group["choices"]["version_key"], choices["version_key"])
        self.assertEqual(changed_group["choices"]["response_count"], 0)

        self.db.collection("gradingResults").document("g_mc").set({
            "id": "g_mc", "answer_version_id": "assign_mc__s_charlie__2", "confirmed": True,
            "public": False, "total_score": 10, "feedback": "관찰 근거가 분명합니다.",
        })
        graded = next(g for g in self.service.read(
            self.t_alice, "statistics", {"class_id": ["class_1"]})["groups"]
            if g["problem"] == "광합성 기체" and len(g["choices"]["options"]) == 3)
        self.assertEqual(len(graded["records"]), 1)
        self.assertEqual(graded["choices"]["response_count"], 2)
        self.assertEqual(graded["choices"]["excluded_inactive_count"], 1)
        self.assertEqual(graded["choices"]["graded_count"], 1)
        self.assertEqual(graded["choices"]["ungraded_count"], 1)
        self.assertEqual(graded["choices"]["published_count"], 0)

        outside = next(g for g in self.service.read(
            self.t_alice, "statistics", {"class_id": ["class_1"], "since": ["2099-01-01"]})["groups"]
            if g["problem"] == "광합성 기체" and len(g["choices"]["options"]) == 3)
        self.assertEqual(outside["records"], [])
        self.assertEqual(outside["choices"]["response_count"], 0)
        self.assertEqual(outside["choices"]["non_response_count"], 0)

    # --------------------------------------------------------------------------
    # Scenario 11b: A07 format-aware summaries for stored non-choice responses
    # --------------------------------------------------------------------------
    def test_scenario_11b_non_choice_format_summaries(self):
        def add_student(sid, name):
            self.db.collection("students").document(sid).set({
                "id": sid, "name": name, "login": sid, "role": "student", "active": True})
            self.db.collection("classMemberships").document(f"class_1__{sid}").set({
                "class_id": "class_1", "student_id": sid, "active": True, "status": "active"})

        def add_problem(pid, title, qtype, config, body, max_score=6):
            snapshot = {
                "id": pid, "title": title, "subject": "과학", "body": body,
                "evaluation_mode": "score", "question_type": qtype,
                "response_schema_version": 1, "question_config": copy.deepcopy(config),
                "rubrics": [{"id": f"r_{pid}", "label": "문항 배점", "max_score": max_score}],
            }
            assignment_id = f"assign_{pid}"
            self.db.collection("problems").document(pid).set(copy.deepcopy(snapshot))
            self.db.collection("assignments").document(assignment_id).set({
                "id": assignment_id, "class_id": "class_1", "problem_id": pid,
                "status": "published", "snapshot": copy.deepcopy(snapshot),
            })
            return assignment_id

        def add_answer(assignment_id, sid, versions):
            answer_id = f"ans_{assignment_id}_{sid}"
            self.db.collection("answers").document(f"{assignment_id}__{sid}").set({
                "id": answer_id, "assignment_id": assignment_id, "student_id": sid,
                "current_version": max(v[0] for v in versions), "submission_status": "submitted"})
            for version, at, structured, text in versions:
                self.db.collection("answerVersions").document(f"{answer_id}__{version}").set({
                    "id": f"{answer_id}__{version}", "answer_id": answer_id,
                    "version": version, "at": at, "body": text,
                    "submitted_at": at, "structured_answer": structured})
            return f"{answer_id}__{max(v[0] for v in versions)}"

        for sid, name in [("s_m1", "연결하나"), ("s_m2", "연결둘"), ("s_m3", "무응답"),
                          ("s_o1", "배열하나"), ("s_o2", "배열둘"),
                          ("s_short1", "단답하나"), ("s_short2", "단답둘"),
                          ("s_short3", "단답셋"), ("s_short4", "단답넷"),
                          ("s_fill1", "빈칸하나"), ("s_fill2", "빈칸둘"), ("s_fill3", "빈칸셋"),
                          ("s_essay1", "서술하나"), ("s_essay2", "서술둘")]:
            add_student(sid, name)

        matching_cfg = {
            "left_items": [{"id": "L1", "text": "낙타"}, {"id": "L2", "text": "북극곰"}],
            "right_items": [{"id": "R1", "text": "사막"}, {"id": "R2", "text": "빙하"}],
            "pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}],
            "points_per_pair": 3, "max_score": 6,
        }
        m_aid = add_problem("prob_matching_a07", "서식지 연결", "matching", matching_cfg, "연결하세요.")
        add_answer(m_aid, "s_m1", [(1, "2026-10-16T09:00:00Z", {"pairs": [
            {"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}]}, "")])
        add_answer(m_aid, "s_m2", [(1, "2026-10-16T09:10:00Z", {"pairs": [
            {"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R1"}]}, "")])
        add_answer(m_aid, "s_m3", [(1, "2026-10-16T09:20:00Z", {"pairs": []}, "응답 없음")])

        ordering_cfg = {"items": [{"id": "i1", "text": "알"}, {"id": "i2", "text": "올챙이"},
                                  {"id": "i3", "text": "개구리"}], "max_score": 6}
        o_aid = add_problem("prob_ordering_a07", "한살이 순서", "ordering", ordering_cfg, "순서대로 나열하세요.")
        add_answer(o_aid, "s_o1", [(1, "2026-10-16T10:00:00Z", {"ordered_ids": ["i1", "i2", "i3"]}, "")])
        add_answer(o_aid, "s_o2", [(1, "2026-10-16T10:10:00Z", {"ordered_ids": ["i3", "i2", "i1"]}, "")])

        short_cfg = {"canonical_answer": "광합성", "acceptable_answers": ["빛합성"],
                     "max_score": 4, "case_sensitive": False}
        s_aid = add_problem("prob_short_a07", "단답 확인", "short_answer", short_cfg, "광합성 결과를 쓰세요.")
        add_answer(s_aid, "s_short1", [(1, "2026-10-16T11:00:00Z", {"text": "광합성"}, "")])
        add_answer(s_aid, "s_short2", [(1, "2026-10-16T11:10:00Z", {"text": "  광합성  "}, "")])
        add_answer(s_aid, "s_short3", [(1, "2026-10-16T11:20:00Z", {"text": "빛합성"}, "")])
        add_answer(s_aid, "s_short4", [(1, "2026-10-16T11:30:00Z", {"text": "호흡"}, "")])

        fill_cfg = {"blanks": [
            {"id": "b1", "canonical_answer": "이산화탄소", "max_score": 2},
            {"id": "b2", "canonical_answer": "산소", "max_score": 2}]}
        f_aid = add_problem("prob_fill_a07", "빈칸 확인", "fill_in_blank", fill_cfg,
                            "식물은 [[blank:b1]]을 흡수하고 [[blank:b2]]를 방출합니다.")
        add_answer(f_aid, "s_fill1", [(1, "2026-10-16T12:00:00Z",
                                       {"blanks": {"b1": "이산화탄소", "b2": "산소"}}, "")])
        add_answer(f_aid, "s_fill2", [(1, "2026-10-16T12:10:00Z",
                                       {"blanks": {"b1": "질소", "b2": "산소"}}, "")])
        add_answer(f_aid, "s_fill3", [(1, "2026-10-16T12:20:00Z", {"blanks": {}}, "응답 없음")])

        e_aid = add_problem("prob_essay_a07", "서술 확인", "essay", {}, "설명을 쓰세요.")
        add_answer(e_aid, "s_essay1", [(1, "2026-10-16T13:00:00Z", None, "첫 번째 서술 답안")])
        essay_version = add_answer(e_aid, "s_essay2", [(1, "2026-10-16T13:10:00Z", None, "두 번째 서술 답안")])
        self.db.collection("gradingResults").document("g_essay_a07").set({
            "id": "g_essay_a07", "answer_version_id": "ans_assign_prob_essay_a07_s_essay1__1",
            "confirmed": True, "public": False, "total_score": 4, "feedback": "확인함"})

        stats = self.service.read(self.t_alice, "statistics", {"class_id": ["class_1"]})
        by_title = {g["problem"]: g["choices"] for g in stats["groups"]}

        matching = by_title["서식지 연결"]
        self.assertTrue(matching["supported"])
        self.assertEqual(matching["format"], "matching")
        self.assertEqual(matching["response_count"], 2)
        self.assertEqual(matching["non_response_count"], 1)
        self.assertEqual(matching["exact_match_count"], 1)
        bear = next(row for row in matching["matching"] if row["left_text"] == "북극곰")
        self.assertEqual(bear["correct_count"], 1)
        self.assertEqual({c["text"]: c["count"] for c in bear["choices"]}, {"빙하": 1, "사막": 1})
        self.assertEqual(matching["graded_count"], 0)
        self.assertEqual(matching["ungraded_count"], 2)
        self.assertNotIn("연결둘", json.dumps(matching, ensure_ascii=False))
        self.assertNotIn("diagnosis", json.dumps(matching, ensure_ascii=False).lower())

        ordering = by_title["한살이 순서"]
        self.assertEqual(ordering["format"], "ordering")
        self.assertEqual(ordering["response_count"], 2)
        self.assertEqual(ordering["exact_match_count"], 1)
        self.assertEqual([row["text"] for row in ordering["correct_sequence"]], ["알", "올챙이", "개구리"])
        self.assertEqual({tuple(row["texts"]): row["count"] for row in ordering["sequences"]},
                         {("알", "올챙이", "개구리"): 1, ("개구리", "올챙이", "알"): 1})
        self.assertEqual(len(ordering["position_rows"]), 3)

        short = by_title["단답 확인"]
        self.assertEqual(short["format"], "short_answer")
        self.assertEqual(short["response_count"], 4)
        self.assertEqual(short["accepted_count"], 3)
        self.assertEqual(short["review_count"], 1)
        self.assertEqual({row["text"]: row["count"] for row in short["answers"]},
                         {"광합성": 2, "빛합성": 1, "호흡": 1})

        fill = by_title["빈칸 확인"]
        self.assertEqual(fill["format"], "fill_in_blank")
        self.assertEqual(fill["response_count"], 2)
        self.assertEqual(fill["non_response_count"], 1)
        self.assertEqual(fill["exact_match_count"], 1)
        self.assertEqual(fill["review_count"], 1)
        self.assertEqual(fill["blanks"][0]["answered_count"], 2)
        self.assertEqual({c["text"]: c["count"] for c in fill["blanks"][0]["choices"]},
                         {"이산화탄소": 1, "질소": 1})

        essay = by_title["서술 확인"]
        self.assertEqual(essay["format"], "essay")
        self.assertEqual(essay["response_count"], 2)
        self.assertEqual(essay["graded_count"], 1)
        self.assertEqual(essay["ungraded_count"], 1)
        self.assertEqual(essay["published_count"], 0)
        self.assertEqual(essay["review_count"], 1)
        essay_blob = json.dumps(essay, ensure_ascii=False)
        self.assertNotIn("서술 답안", essay_blob)
        self.assertNotIn("서술둘", essay_blob)
        self.assertNotIn("diagnosis", essay_blob.lower())

        # Publishing only this confirmed grade moves the published counter.
        self.db.collection("gradingResults").document("g_essay_a07").update({"public": True})
        essay = next(g["choices"] for g in self.service.read(
            self.t_alice, "statistics", {"class_id": ["class_1"]})["groups"]
            if g["problem"] == "서술 확인")
        self.assertEqual(essay["published_count"], 1)
        self.assertEqual(essay["graded_count"], 1)
        self.assertEqual(essay["ungraded_count"], 1)

    # --------------------------------------------------------------------------
    # Scenario 6: Common Feedback Idempotency and Collision Handling
    # --------------------------------------------------------------------------
    def test_scenario_06_common_feedback_idempotency_and_collision(self):
        # Prepare submitted answer for assign_1
        self.db.collection("answers").document("assign_1__s_charlie").set({
            "id": "ans_1", "assignment_id": "assign_1", "student_id": "s_charlie", "current_version": 2, "submission_status": "submitted"
        })
        self.db.collection("answerVersions").document("assign_1__s_charlie__2").set({
            "id": "assign_1__s_charlie__2", "answer_id": "ans_1", "version": 2, "body": "물이 줄었습니다.", "submitted_at": "2026-10-15T11:00:00Z"
        })

        # Save common feedback
        res1 = self.service.write(self.t_alice, "common-feedback", {
            "assignment_id": "assign_1", "body": "관찰 사실과 생각을 잘 구분합시다.", "request_id": "req-common-1"
        })
        self.assertEqual(res1["applied"], 1)
        self.assertFalse(res1["public"])

        # Re-sending identical request_id and body returns same result
        res2 = self.service.write(self.t_alice, "common-feedback", {
            "assignment_id": "assign_1", "body": "관찰 사실과 생각을 잘 구분합시다.", "request_id": "req-common-1"
        })
        self.assertEqual(res2["applied"], 1)

        # Re-sending same request_id with altered body raises 409 conflict
        with self.assertRaises(IdentityError) as ctx:
            self.service.write(self.t_alice, "common-feedback", {
                "assignment_id": "assign_1", "body": "내용을 변경합니다.", "request_id": "req-common-1"
            })
        self.assertEqual(ctx.exception.status, 409)

    # --------------------------------------------------------------------------
    # Scenario 7: Package Tampering, Script Injection & Import Review Enforcement
    # --------------------------------------------------------------------------
    def test_scenario_07_package_tampering_and_import_review_enforcement(self):
        # Create problem to export
        prob_id = "prob_pkg_test"
        self.db.collection("problems").document(prob_id).set({
            "id": prob_id, "author_id": "t_alice", "title": "물과 수증기", "subject": "과학", "body": "물의 상태 변화 관찰",
            "evaluation_mode": "score", "rubrics": [{"label": "현상", "max_score": 4, "student_description": "설명"}]
        })

        # Export package
        pkg = self.service.read(self.t_alice, "package-export", {"problem_id": [prob_id]})
        self.assertEqual(pkg["format"], "think-grow-package/v1")
        self.assertIn("manifest", pkg)

        # Preview valid package
        prev = self.service.write(self.t_alice, "package-preview", {"package": pkg})
        self.assertIn("preview_hash", prev)

        # Tampering with title invalidates hash
        tampered_pkg = copy.deepcopy(pkg)
        tampered_pkg["problem"]["title"] = "변조된 제목"
        with self.assertRaises(IdentityError) as ctx:
            self.service.write(self.t_alice, "package-preview", {"package": tampered_pkg})
        self.assertEqual(ctx.exception.status, 400)

        # Script injection is blocked
        xss_pkg = copy.deepcopy(pkg)
        xss_pkg["problem"]["body"] = "설명 <script>alert('xss')</script>"
        # re-hash so manifest matches but script filter catches it
        xss_copy = copy.deepcopy(xss_pkg)
        xss_copy.pop("manifest", None)
        xss_pkg["manifest"]["sha256"] = hashlib.sha256(json.dumps(xss_copy, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
        with self.assertRaises(IdentityError) as ctx:
            self.service.write(self.t_alice, "package-preview", {"package": xss_pkg})
        self.assertEqual(ctx.exception.status, 400)

        # Import requires reviewed=True
        with self.assertRaises(IdentityError) as ctx:
            self.service.write(self.t_alice, "package-import", {
                "package": pkg, "preview_hash": prev["preview_hash"], "reviewed": False
            })
        self.assertEqual(ctx.exception.status, 400)

        # Import with valid review succeeds
        imported = self.service.write(self.t_alice, "package-import", {
            "package": pkg, "preview_hash": prev["preview_hash"], "reviewed": True
        })
        self.assertEqual(imported["author_id"], "t_alice")

    def test_qti3_export_is_teacher_scoped_and_reports_unverified_lms_compatibility(self):
        problem_id = "prob_qti_export_test"
        self.db.collection("problems").document(problem_id).set({
            "id": problem_id, "author_id": "t_alice", "title": "물의 상태 변화",
            "subject": "과학", "body": "물이 수증기가 되는 과정을 고르세요.",
            "question_type": "multiple_choice",
            "question_config": {
                "options": [{"id": "a", "text": "증발"}, {"id": "b", "text": "응결"}],
                "correct_option_id": "a", "max_score": 5,
            },
        })

        info = self.service.read(self.t_alice, "qti-export-info", {"problem_id": [problem_id]})
        self.assertEqual(info["format"], "QTI 3.0")
        self.assertEqual(info["format_version"], "3.0.0")
        self.assertFalse(info["lms_import_verified"])
        self.assertEqual(info["exported_question_type"], "multiple_choice")
        self.assertNotIn("data", info)

        exported = self.service.export_qti3_package(self.t_alice, problem_id)
        self.assertTrue(exported["data"].startswith(b"PK"))
        with zipfile.ZipFile(io.BytesIO(exported["data"])) as archive:
            self.assertEqual(
                sorted(archive.namelist()),
                ["assessment.xml", "export-report.json", "imsmanifest.xml", "items/item-1.xml"],
            )
            report = json.loads(archive.read("export-report.json"))
            self.assertFalse(report["lms_import_verified"])
            self.assertIn("검증되지 않았습니다", report["warnings"][0])

        audits = [row.to_dict() for row in self.db.collection("auditLogs")
                  .where("action", "==", "problem_qti_export").stream()]
        self.assertEqual(len(audits), 1)
        self.assertEqual(audits[0]["target_id"], problem_id)

        with self.assertRaises(IdentityError) as denied:
            self.service.read(self.t_bob, "qti-export-info", {"problem_id": [problem_id]})
        self.assertEqual(denied.exception.status, 403)
        with self.assertRaises(IdentityError) as missing:
            self.service.export_qti3_package(self.t_alice, "prob_missing")
        self.assertEqual(missing.exception.status, 404)

    def test_teacher_problem_sharing_is_scoped_reviewed_and_reversible(self):
        problem_id = "prob_share_test"
        self.db.collection("problems").document(problem_id).set({
            "id": problem_id, "author_id": "t_alice", "title": "물의 상태 변화",
            "subject": "과학", "unit": "물질의 상태", "grade_band": "3~4학년군",
            "body": "물이 수증기로 변하는 현상을 설명하세요.", "model_answer": "물이 증발합니다.",
            "evaluation_mode": "score", "rubrics": [{"label": "설명", "max_score": 3}],
        })

        with self.assertRaises(IdentityError) as ctx:
            self.service.write(self.t_alice, "problem-share-publish", {"problem_id": problem_id})
        self.assertEqual(ctx.exception.code, "SHARE_REVIEW_REQUIRED")
        with self.assertRaises(IdentityError):
            self.service.read(self.s_charlie, "problem-shares", {})
        with self.assertRaises(IdentityError):
            self.service.write(self.t_bob, "problem-share-publish", {
                "problem_id": problem_id, "rights_confirmed": True, "privacy_reviewed": True,
            })

        published = self.service.write(self.t_alice, "problem-share-publish", {
            "problem_id": problem_id, "rights_confirmed": True, "privacy_reviewed": True,
        })
        self.assertEqual(published["status"], "published")
        repeated = self.service.write(self.t_alice, "problem-share-publish", {
            "problem_id": problem_id, "rights_confirmed": True, "privacy_reviewed": True,
        })
        self.assertTrue(repeated["already_published"])
        snapshot = self.db.collection("problemShares").document(published["id"]).get().to_dict()
        self.assertEqual(snapshot["reuse_terms_version"], "teacher-classroom-reuse-v1")
        self.assertTrue(snapshot["rights_confirmed"] and snapshot["privacy_reviewed"])
        rows = self.service.read(self.t_bob, "problem-shares", {})
        self.assertEqual(len(rows), 1)
        self.assertFalse(rows[0]["is_owner"])
        self.assertNotIn("owner_id", rows[0])
        self.assertNotIn("package", rows[0])

        detail = self.service.read(self.t_bob, "problem-share-detail", {"id": [published["id"]]})
        self.assertEqual(detail["package"]["problem"]["title"], "물의 상태 변화")
        self.assertNotIn("owner_id", detail)
        preview = self.service.write(self.t_bob, "package-preview", {"package": detail["package"]})
        imported = self.service.write(self.t_bob, "package-import", {
            "package": preview["package"], "preview_hash": preview["preview_hash"], "reviewed": True,
            "share_id": published["id"],
        })
        self.assertEqual(imported["author_id"], "t_bob")

        self.db.collection("problems").document(problem_id).update({"title": "게시 후 변경 시도"})
        revised = self.service.write(self.t_alice, "problem-share-publish", {
            "problem_id": problem_id, "rights_confirmed": True, "privacy_reviewed": True,
        })
        self.assertNotEqual(revised["id"], published["id"])
        self.assertNotEqual(revised["version"], published["version"])
        self.assertEqual(self.service.read(self.t_bob, "problem-share-detail", {"id": [published["id"]]})["title"], "물의 상태 변화")

        with self.assertRaises(IdentityError):
            self.service.write(self.t_bob, "problem-share-withdraw", {"id": published["id"]})
        self.service.write(self.t_alice, "problem-share-withdraw", {"id": published["id"]})
        self.service.write(self.t_alice, "problem-share-withdraw", {"id": revised["id"]})
        stored = self.db.collection("problemShares").document(published["id"]).get().to_dict()
        self.assertEqual(stored["status"], "withdrawn")
        self.assertIn("package", stored)  # withdrawal is non-destructive
        self.assertEqual(self.service.read(self.t_bob, "problem-shares", {}), [])
        with self.assertRaises(IdentityError) as ctx:
            self.service.read(self.t_bob, "problem-share-detail", {"id": [published["id"]]})
        self.assertEqual(ctx.exception.code, "SHARED_PROBLEM_NOT_FOUND")

    def test_problem_share_copies_attachments_as_immutable_teacher_owned_versions(self):
        problem_id = "prob_share_attachment"
        attachment_id = "source_attachment_pdf"
        content = b"%PDF-1.4 synthetic handout"
        digest = hashlib.sha256(content).hexdigest()
        self.materials.blobs[attachment_id] = content
        self.db.collection("attachments").document(attachment_id).set({
            "id": attachment_id, "owner_id": "t_alice", "problem_id": problem_id,
            "name": "참고자료.pdf", "mime": "application/pdf", "sha256": digest,
            "byte_size": len(content), "storage_path": f"attachments/{attachment_id}",
        })
        self.db.collection("problems").document(problem_id).set({
            "id": problem_id, "author_id": "t_alice", "title": "첨부 포함 문제",
            "subject": "과학", "unit": "물의 순환", "grade_band": "3~4학년군",
            "body": "첨부 자료를 보고 설명하세요.", "model_answer": "합성 답안",
            "evaluation_mode": "score", "rubrics": [{"label": "근거", "max_score": 3}],
            "attachments": [{"id": attachment_id, "name": "참고자료.pdf", "mime": "application/pdf",
                             "sha256": digest, "bytes": len(content)}],
        })
        published = self.service.write(self.t_alice, "problem-share-publish", {
            "problem_id": problem_id, "rights_confirmed": True, "privacy_reviewed": True,
        })
        share_doc = self.db.collection("problemShares").document(published["id"]).get().to_dict()
        self.assertNotIn("id", share_doc["package"]["problem"]["attachments"][0])
        self.assertEqual(len(share_doc["attachment_source_refs"]), 1)
        snapshot_ref = share_doc["attachment_source_refs"][0]["attachments"][0]
        self.assertNotEqual(snapshot_ref["id"], attachment_id)
        self.assertEqual(self.materials.blobs[snapshot_ref["id"]], content)

        detail = self.service.read(self.t_bob, "problem-share-detail", {"id": [published["id"]]})
        preview = self.service.write(self.t_bob, "package-preview", {"package": detail["package"]})
        imported = self.service.write(self.t_bob, "package-import", {
            "package": detail["package"], "preview_hash": preview["preview_hash"],
            "reviewed": True, "share_id": published["id"],
        })
        imported_problem = self.db.collection("problems").document(imported["id"]).get().to_dict()
        imported_ref = imported_problem["attachments"][0]
        self.assertEqual(imported_ref["name"], "참고자료.pdf")
        self.assertEqual(self.materials.blobs[imported_ref["id"]], content)
        imported_meta = self.db.collection("attachments").document(imported_ref["id"]).get().to_dict()
        self.assertEqual(imported_meta["owner_id"], "t_bob")
        self.assertEqual(imported_meta["problem_id"], imported["id"])

    def test_share_attachment_group_legacy_read_compatibility(self):
        ref = {"id": "legacy-ref", "owner_id": "t_alice"}
        normalize = self.service._share_attachment_groups
        self.assertEqual(normalize({"attachment_source_refs": []}, 1), [[]])
        self.assertEqual(normalize({"attachment_source_refs": [ref]}, 1), [[ref]])
        self.assertEqual(normalize({"attachment_source_refs": [[ref], []]}, 2), [[ref], []])
        self.assertEqual(normalize({"attachment_source_refs": [{"attachments": [ref]}, {"attachments": []}]}, 2), [[ref], []])
        with self.assertRaises(IdentityError):
            normalize({"attachment_source_refs": [{"attachments": "invalid"}]}, 1)

    def test_problem_share_bundle_imports_independent_versioned_copies(self):
        attachment_id = "bundle_a_attachment"
        attachment_bytes = b"%PDF-1.4 synthetic bundle reference"
        attachment_hash = hashlib.sha256(attachment_bytes).hexdigest()
        self.materials.blobs[attachment_id] = attachment_bytes
        self.db.collection("attachments").document(attachment_id).set({
            "id": attachment_id, "owner_id": "t_alice", "problem_id": "bundle_a",
            "name": "묶음 참고자료.pdf", "mime": "application/pdf",
            "sha256": attachment_hash, "byte_size": len(attachment_bytes),
            "storage_path": f"attachments/{attachment_id}",
        })
        for problem_id, title in (("bundle_a", "묶음 문항 A"), ("bundle_b", "묶음 문항 B")):
            problem = {
                "id": problem_id, "author_id": "t_alice", "title": title, "subject": "과학",
                "grade_band": "3~4학년군", "body": title + " 본문", "model_answer": "예시 답안",
                "evaluation_mode": "score", "rubrics": [{"label": "설명", "max_score": 2}],
            }
            if problem_id == "bundle_a":
                problem["attachments"] = [{
                    "id": attachment_id, "name": "묶음 참고자료.pdf", "mime": "application/pdf",
                    "sha256": attachment_hash, "bytes": len(attachment_bytes),
                }]
            self.db.collection("problems").document(problem_id).set(problem)
        published = self.service.write(self.t_alice, "problem-share-publish", {
            "problem_ids": ["bundle_a", "bundle_b"], "title": "상태 변화 문제 묶음",
            "rights_confirmed": True, "privacy_reviewed": True,
        })
        detail = self.service.read(self.t_bob, "problem-share-detail", {"id": [published["id"]]})
        preview = self.service.write(self.t_bob, "package-preview", {"package": detail["package"]})
        self.assertEqual(preview["question_count"], 2)
        imported = self.service.write(self.t_bob, "package-import", {
            "package": detail["package"], "preview_hash": preview["preview_hash"],
            "reviewed": True, "share_id": published["id"],
        })
        self.assertEqual(imported["problem_count"], 2)
        self.assertEqual([row["author_id"] for row in imported["problems"]], ["t_bob", "t_bob"])
        self.assertEqual([row["title"] for row in imported["problems"]], ["묶음 문항 A", "묶음 문항 B"])
        imported_attachment = imported["problems"][0]["attachments"][0]
        self.assertNotEqual(imported_attachment["id"], attachment_id)
        self.assertEqual(self.materials.blobs[imported_attachment["id"]], attachment_bytes)
        imported_meta = self.db.collection("attachments").document(imported_attachment["id"]).get().to_dict()
        self.assertEqual(imported_meta["owner_id"], "t_bob")
        self.assertEqual(imported_meta["problem_id"], imported["problems"][0]["id"])

    def test_scenario_07b_matching_package_preview_integrity_with_correlated_ids(self):
        """Verifies that Cloud preview does not mutate input matching package with correlating IDs,
        hash remains identical, import succeeds, and tampered package is rejected."""
        raw_matching_pkg = {
            "format": "think-grow-package/v1",
            "exported_at": "2026-10-19T00:00:00Z",
            "problem": {
                "title": "상태 변화 연결",
                "subject": "과학",
                "unit": "물질의 상태",
                "grade_band": "3~4학년군",
                "grade": "3~4학년군",
                "body": "현상과 상태 변화를 연결하세요.",
                "hint": "",
                "show_hint": False,
                "evaluation_mode": "score",
                "question_type": "matching",
                "question_config": {
                    "left_items": [
                        {"id": "ml_1", "text": "물이 줄어듦"},
                        {"id": "ml_2", "text": "물방울이 맺힘"},
                    ],
                    "right_items": [
                        {"id": "mr_1", "text": "증발"},
                        {"id": "mr_2", "text": "응결"},
                    ],
                    "pairs": [
                        {"left_id": "ml_1", "right_id": "mr_1"},
                        {"left_id": "ml_2", "right_id": "mr_2"},
                    ],
                    "points_per_pair": 3,
                    "max_score": 6,
                },
            },
            "rubrics": [
                {
                    "label": "문항 배점",
                    "max_score": 6,
                    "description": "자동 채점",
                    "level_guide": {},
                    "student_description": "",
                }
            ],
        }

        # Calculate canonical SHA-256 manifest
        copy_pkg = copy.deepcopy(raw_matching_pkg)
        initial_hash = hashlib.sha256(json.dumps(copy_pkg, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode("utf-8")).hexdigest()
        raw_matching_pkg["manifest"] = {
            "sha256": initial_hash,
            "schema_version": 7,
        }

        pkg_before = copy.deepcopy(raw_matching_pkg)

        # 1. Preview via dispatcher
        prev = self.service.write(self.t_alice, "package-preview", {"package": raw_matching_pkg})
        self.assertEqual(prev["question_type"], "matching")
        self.assertIn("preview_hash", prev)

        # Verify input package not mutated
        self.assertEqual(raw_matching_pkg, pkg_before)
        pkg_no_man = {k: v for k, v in raw_matching_pkg.items() if k != "manifest"}
        recalculated_hash = hashlib.sha256(json.dumps(pkg_no_man, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode("utf-8")).hexdigest()
        self.assertEqual(recalculated_hash, initial_hash)
        self.assertEqual(raw_matching_pkg["manifest"]["sha256"], initial_hash)

        # 2. Import with preview hash succeeds
        imported = self.service.write(self.t_alice, "package-import", {
            "package": raw_matching_pkg,
            "preview_hash": prev["preview_hash"],
            "reviewed": True,
        })
        self.assertEqual(imported["question_type"], "matching")
        self.assertEqual(imported["author_id"], "t_alice")

        # Stored question_config has randomized IDs
        stored_cfg = imported["question_config"]
        left_ids = [it["id"] for it in stored_cfg["left_items"]]
        right_ids = [it["id"] for it in stored_cfg["right_items"]]
        self.assertNotIn("ml_1", left_ids)
        self.assertNotIn("mr_1", right_ids)
        self.assertEqual(len(stored_cfg["pairs"]), 2)

        # 3. Tampered package is rejected
        tampered = copy.deepcopy(raw_matching_pkg)
        tampered["problem"]["title"] = "변조된 제목"
        with self.assertRaises(IdentityError) as ctx:
            self.service.write(self.t_alice, "package-preview", {"package": tampered})
        self.assertEqual(ctx.exception.status, 400)
        self.assertIn("무결성", str(ctx.exception))

    # --------------------------------------------------------------------------
    # Scenario 8: Support Profile Clinical Term Blocking & Peer Review Moderation
    # --------------------------------------------------------------------------
    def test_scenario_08_clinical_term_blocking_and_peer_review_moderation(self):
        # Support profile rejects clinical medical diagnostic terms
        with self.assertRaises(IdentityError) as ctx:
            self.service.write(self.t_alice, "support-profile-save", {
                "class_id": "class_1", "student_id": "s_charlie",
                "preferred_response_mode": "text", "notes": "ADHD 진단 및 난독 증상 지원"
            })
        self.assertEqual(ctx.exception.status, 400)

        # Voice feedback requires text alternative
        with self.assertRaises(IdentityError) as ctx:
            self.service.write(self.t_alice, "voice-feedback-save", {
                "assignment_id": "assign_1", "student_id": "s_charlie", "text_alternative": ""
            })
        self.assertEqual(ctx.exception.status, 400)

        # Peer review pairing
        answer_id = "assign_1__s_david"
        version_id = uuid.uuid4().hex
        self.db.collection("answers").document(answer_id).set({
            "id": answer_id, "assignment_id": "assign_1", "student_id": "s_david",
            "current_version": 1, "submission_status": "submitted",
        })
        self.db.collection("answerVersions").document(version_id).set({
            "id": version_id, "answer_id": answer_id, "assignment_id": "assign_1",
            "version": 1, "body": "합성 관찰 답안", "submitted_at": self.now.isoformat(),
        })
        pair_res = self.service.write(self.t_alice, "peer-pairs-assign", {"assignment_id": "assign_1"})
        self.assertEqual(pair_res["pairs_count"], 2)

        # Charlie gets his peer task (reviewee is masked as '동료 학생')
        task = self.service.read(self.s_charlie, "peer-review-task", {"assignment_id": ["assign_1"]})
        self.assertTrue(task["has_task"])
        self.assertEqual(task["reviewee_name"], "동료 학생")

        # Charlie submits peer review -> pending_review
        sub_res = self.service.write(self.s_charlie, "peer-review-submit", {
            "pair_id": task["pair_id"], "feedback_text": "관찰한 점이 자세해서 좋았어요.", "praise_text": "최고!"
        })
        self.assertEqual(sub_res["status"], "pending_review")

        # David (reviewee) cannot view it while pending
        received_before = self.service.read(self.s_david, "peer-reviews-received", {"assignment_id": ["assign_1"]})
        self.assertEqual(len(received_before), 0)

        # Teacher moderates: approves
        mod_res = self.service.write(self.t_alice, "peer-review-moderate", {
            "review_id": sub_res["review_id"], "action": "approve"
        })
        self.assertEqual(mod_res["current_status"], "approved")

        # David can now view the approved peer review with reviewer alias
        received_after = self.service.read(self.s_david, "peer-reviews-received", {"assignment_id": ["assign_1"]})
        self.assertEqual(len(received_after), 1)
        self.assertIn("reviewer_alias", received_after[0])

        # David reports inappropriate content -> status transitions to 'reported' and is immediately hidden
        rep_res = self.service.write(self.s_david, "peer-review-report", {
            "review_id": sub_res["review_id"], "reason": "부적절한 내용"
        })
        self.assertEqual(rep_res["status"], "reported")

        received_reported = self.service.read(self.s_david, "peer-reviews-received", {"assignment_id": ["assign_1"]})
        self.assertEqual(len(received_reported), 0)

    # --------------------------------------------------------------------------
    # Scenario 9: Student Offline Key Encryption & Concurrency Preservation
    # --------------------------------------------------------------------------
    def test_scenario_09_offline_key_encryption_and_concurrency(self):
        # Student Charlie retrieves offline key
        key1 = self.service.read(self.s_charlie, "offline-key", {})["key"]
        self.assertTrue(len(key1) > 20)

        # Calling again returns the exact same key
        key2 = self.service.read(self.s_charlie, "offline-key", {})["key"]
        self.assertEqual(key1, key2)

        # Persistence check: stored document in studentOfflineKeys is encrypted, NEVER plaintext
        snap = self.db.collection("studentOfflineKeys").document("s_charlie").get()
        self.assertTrue(snap.exists)
        stored_data = snap.to_dict()
        self.assertIn("encrypted_key", stored_data)
        self.assertIn("key_nonce", stored_data)
        self.assertNotEqual(stored_data["encrypted_key"], key1)

        # Teacher cannot call offline-key
        with self.assertRaises(IdentityError) as ctx:
            self.service.read(self.t_alice, "offline-key", {})
        self.assertEqual(ctx.exception.status, 403)

    # --------------------------------------------------------------------------
    # Scenario 10: Precise Synthetic Fixture Cleanup & Read-Back Verification
    # --------------------------------------------------------------------------
    def test_scenario_10_synthetic_fixture_cleanup_and_readback(self):
        # Create test-only fixture in each new collection
        fixtures = [
            ("studentOfflineKeys", "test_fixture_student"),
            ("privacyRequests", "test_fixture_privacy"),
            ("commonFeedbackReceipts", "test_fixture_receipt"),
            ("scaffoldUsageLogs", "test_fixture_scaffold"),
            ("lessonTemplates", "test_fixture_template"),
            ("classroomAiPromises", "test_fixture_ai_promise"),
            ("studentAiAcknowledgments", "test_fixture_ai_ack"),
            ("gameActivityLogs", "test_fixture_game"),
            ("supportProfiles", "test_fixture_support"),
            ("voiceFeedbacks", "test_fixture_voice"),
            ("peerReviewPairs", "test_fixture_pair"),
            ("peerReviews", "test_fixture_review"),
        ]

        for col_name, doc_id in fixtures:
            self.db.collection(col_name).document(doc_id).set({"id": doc_id, "synthetic": True})
            self.assertTrue(self.db.collection(col_name).document(doc_id).get().exists)

        # Clean up only synthetic fixtures by exact ID
        for col_name, doc_id in fixtures:
            self.db.collection(col_name).document(doc_id).delete()

        # Read-back verification
        for col_name, doc_id in fixtures:
            snap = self.db.collection(col_name).document(doc_id).get()
            self.assertFalse(snap.exists, f"Fixture {doc_id} in {col_name} should have been deleted!")

    # --------------------------------------------------------------------------
    # Additional Verification: Rubric & Lesson Templates Content
    # --------------------------------------------------------------------------
    def test_builtin_w32_template_and_rubrics_preserved(self):
        templates = self.service.read(self.t_alice, "lesson-templates", {})
        self.assertTrue(any(t["id"] == BUILTIN_W32_TEMPLATE["id"] for t in templates))

        detail = self.service.read(self.t_alice, "lesson-template-detail", {"id": [BUILTIN_W32_TEMPLATE["id"]]})
        self.assertEqual(detail["id"], BUILTIN_W32_TEMPLATE["id"])
        self.assertEqual(len(detail["sessions"]), 3)
        self.assertIn("ai_promise", detail)

        rubrics = self.service.read(self.t_alice, "rubric-templates", {})
        self.assertIn("3_level", rubrics)
        self.assertIn("4_level", rubrics)

    def test_a04_lesson_flow_save_replay_and_source_isolation(self):
        now = datetime.now(timezone.utc)
        self.db.collection("classes").document("class_3").set({
            "id": "class_3", "name": "4학년 4반", "owner_id": "t_alice",
            "status": "active", "active": True, "created_at": now,
        })
        activity_id = "inq_flow_source"
        self.db.collection("inquiryActivities").document(activity_id).set({
            "id": activity_id, "class_id": "class_1", "teacher_id": "t_alice",
            "title": "물의 이동 탐구", "learning_goal": "증발을 설명한다.",
            "status": "waiting", "created_at": now,
        })

        class FakeInquiry:
            calls = []

            def clone_activity(self, actor, source_id, target_class_id=None):
                snap = self.db.collection("inquiryActivities").document(source_id).get()
                if not snap.exists:
                    raise IdentityError("탐구 활동을 찾을 수 없습니다.", 404, "ACTIVITY_NOT_FOUND")
                source = snap.to_dict()
                new_id = "inq_flow_clone_" + uuid.uuid4().hex[:6]
                doc = dict(source)
                doc.update({"id": new_id, "class_id": target_class_id, "status": "waiting",
                            "created_at": now, "updated_at": now})
                self.db.collection("inquiryActivities").document(new_id).set(doc)
                self.calls.append((source_id, target_class_id, new_id))
                return doc

        fake = FakeInquiry()
        fake.db = self.db
        service = LearningExtensionsService(
            self.identity, self.assessment, self.materials, None, None,
            inquiry_service_provider=lambda: fake,
        )
        template = service.write(self.t_alice, "lesson-template-clone", {
            "id": BUILTIN_W32_TEMPLATE["id"]})
        template_id = template["id"]
        flow = {"version": 1, "steps": [
            {"kind": "assignment", "problem_id": "prob_sc", "label": "도입"},
            {"kind": "inquiry", "activity_id": activity_id, "label": "탐구"},
            {"kind": "game", "game_id": "evap-game-1", "label": "마무리 성찰"},
        ]}
        saved = service.write(self.t_alice, "lesson-flow-save", {
            "id": template_id, "flow": flow})
        self.assertEqual(saved["status"], "saved")
        detail = service.read(self.t_alice, "lesson-template-detail", {"id": [template_id]})
        self.assertEqual(len(detail["flow"]["steps"]), 3)
        listed = service.read(self.t_alice, "lesson-templates", {})
        self.assertTrue(any(t["id"] == template_id and t["has_flow"] for t in listed))

        run = service.write(self.t_alice, "lesson-flow-run", {
            "id": template_id, "class_id": "class_3", "run_key": "a04-cloud-1",
            "draft": True,
        })
        self.assertEqual(run["status"], "completed", run)
        self.assertEqual([step["status"] for step in run["steps"]], ["created"] * 3)
        self.assertEqual(fake.calls[0][0], activity_id)
        self.assertEqual(fake.calls[0][1], "class_3")
        created = [a.to_dict() for a in
                   self.db.collection("assignments").where("class_id", "==", "class_3").stream()]
        self.assertEqual(len(created), 2)
        self.assertTrue(all(a["status"] == "draft" for a in created))

        replay = service.write(self.t_alice, "lesson-flow-run", {
            "id": template_id, "class_id": "class_3", "run_key": "a04-cloud-1",
            "draft": True,
        })
        self.assertTrue(replay["replayed"])
        self.assertEqual(len(list(
            self.db.collection("assignments").where("class_id", "==", "class_3").stream())), 2)
        runs = service.read(self.t_alice, "lesson-flow-runs", {"template_id": [template_id]})
        self.assertEqual(runs["runs"][0]["status"], "completed")

        # A source deleted after saving is shown as a failed step, not hidden.
        self.db.collection("inquiryActivities").document(activity_id).delete()
        partial = service.write(self.t_alice, "lesson-flow-run", {
            "id": template_id, "class_id": "class_3", "run_key": "a04-cloud-2",
            "draft": True,
        })
        self.assertEqual(partial["status"], "partial")
        self.assertEqual(partial["steps"][1]["status"], "failed")
        self.assertTrue(partial["steps"][1]["error"])

        with self.assertRaises(IdentityError) as ctx:
            service.write(self.t_alice, "lesson-flow-save", {
                "id": BUILTIN_W32_TEMPLATE["id"], "flow": flow})
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(IdentityError) as ctx:
            service.write(self.t_alice, "lesson-flow-run", {
                "id": template_id, "class_id": "class_2", "run_key": "a04-cloud-3",
                "draft": True,
            })
        self.assertEqual(ctx.exception.status, 403)
        self.assertEqual(ctx.exception.code, "CLASS_ACCESS_DENIED")

    def test_menu_m5_publish_course_dates(self):
        # MENU-M5: publish dates go to newly made assignments and the offering; reuse keeps old dates.
        self.db.collection("classes").document("class_3").set({
            "id": "class_3", "name": "4학년 4반", "owner_id": "t_alice",
            "status": "active", "active": True, "created_at": datetime.now(timezone.utc),
        })
        service = LearningExtensionsService(self.identity, self.assessment, self.materials, None, None)
        plan = service.write(self.t_alice, "course-plan-create", {"title": "날짜 수업"})["template"]
        units = [{"id": "u1", "title": "1단원", "sessions": [
            {"id": "s1", "title": "1차시", "items": [{"kind": "assignment", "problem_id": "prob_sc"}]},
            {"id": "s2", "title": "2차시", "items": []}]}]
        saved = service.write(self.t_alice, "lesson-template-save", {
            "id": plan["id"], "expected_revision": plan["revision"], "title": plan["title"], "units": units})["template"]
        stream = lambda: [a.to_dict() for a in
                          self.db.collection("assignments").where("class_id", "==", "class_3").stream()]

        def publish(key, **dates):
            return service.write(self.t_alice, "course-publish", dict(
                {"id": saved["id"], "class_id": "class_3", "run_key": key}, **dates))

        for bad in ({"starts_at": "2099-05-05T10:00:00Z", "due_at": "2099-05-05T10:00:00Z"},
                    {"starts_at": "2099-05-05T10:00:00Z", "due_at": "2099-05-05T09:00:00+00:00"},
                    {"starts_at": "2099-05-05T10:00:00Z", "due_at": "2099-05-05T18:00:00+09:00"},
                    {"starts_at": "not-a-date"}):
            with self.assertRaises(IdentityError) as ctx:
                publish("m5-bad-" + str(len(bad)) + bad.get("starts_at", "")[:4], **bad)
            self.assertEqual(ctx.exception.status, 400, bad)
        self.assertEqual(stream(), [], "a rejected request must not create assignments")

        first = publish("m5-run-1", starts_at="2099-05-04T01:00:00Z", due_at="2099-05-06T07:00:00Z")
        self.assertEqual(first["status"], "published", first)
        created = stream()
        self.assertEqual(len(created), 1)
        self.assertEqual(str(created[0]["starts_at"])[:10], "2099-05-04")
        self.assertEqual(str(created[0]["due_at"])[:10], "2099-05-06")
        offering = first["offering"]
        self.assertEqual(offering["starts_at"], "2099-05-04T01:00:00+00:00")
        self.assertEqual(offering["due_at"], "2099-05-06T07:00:00+00:00")
        # Same run key: stored result comes back, nothing new is made.
        replay = publish("m5-run-1", starts_at="2099-06-01T01:00:00Z")
        self.assertTrue(replay["replayed"])
        self.assertEqual(replay["offering"]["starts_at"], "2099-05-04T01:00:00+00:00")
        # Publish again with other dates: the assignment is reused and keeps its dates; the offering shows the new ones.
        second = publish("m5-run-2", starts_at="2099-07-01T01:00:00Z", due_at="2099-07-02T01:00:00Z")
        again = stream()
        self.assertEqual(len(again), 1)
        self.assertEqual(str(again[0]["starts_at"])[:10], "2099-05-04")
        self.assertEqual(str(again[0]["due_at"])[:10], "2099-05-06")
        self.assertEqual(second["offering"]["starts_at"], "2099-07-01T01:00:00+00:00")
        # No dates: the offering's date fields are empty.
        third = publish("m5-run-3")
        self.assertIsNone(third["offering"]["starts_at"])
        self.assertIsNone(third["offering"]["due_at"])

    def _m14_seed_quests(self):
        quest_row = {"title": "탐험 퀘스트", "subject": "과학", "owner_id": "t_alice", "archived": False,
                     "nodes": [{"id": "n1", "choices": [{"label": "정답", "is_correct": True}]},
                               {"id": "n2"}]}
        self.db.collection("interactiveMaterials").document("q_mine").set(dict(quest_row))
        self.db.collection("interactiveMaterials").document("q_old").set(dict(quest_row, archived=True))
        self.db.collection("interactiveMaterials").document("q_bob").set(dict(quest_row, owner_id="t_bob"))

    def _m14_course(self, service, items_by_session):
        plan = service.write(self.t_alice, "course-plan-create", {"title": "퀘스트 수업"})["template"]
        units = [{"id": "u1", "title": "1단원", "sessions": [
            {"id": sid, "title": sid, "items": items} for sid, items in items_by_session.items()]}]
        return service.write(self.t_alice, "lesson-template-save", {
            "id": plan["id"], "expected_revision": plan["revision"], "title": plan["title"], "units": units})["template"]

    def test_menu_m14_quest_in_course_items(self):
        self._m14_seed_quests()
        service = self.service
        # 1. save and reject
        saved = self._m14_course(service, {"s1": [{"kind": "quest", "material_id": "q_mine"}]})
        item = saved["units"][0]["sessions"][0]["items"][0]
        self.assertEqual((item["kind"], item["material_id"], item["title"]), ("quest", "q_mine", "탐험 퀘스트"))
        for bad in ({"kind": "quest"}, {"kind": "quest", "material_id": "nope"},
                    {"kind": "quest", "material_id": "q_old"}, {"kind": "quest", "material_id": "q_bob"},
                    {"kind": "quest", "material_id": "bad id!"}):
            with self.assertRaises(IdentityError, msg=str(bad)):
                self._m14_course(service, {"s1": [bad]})
        # 2. duplicates collide only with the same quest; a material with the same id text does not
        with self.assertRaises(IdentityError):
            self._m14_course(service, {"s1": [{"kind": "quest", "material_id": "q_mine"},
                                              {"kind": "quest", "material_id": "q_mine"}]})
        self.assertEqual(service._course_item_signature({"kind": "quest", "material_id": "x"}), "quest|x")
        self.assertNotEqual(service._course_item_signature({"kind": "quest", "material_id": "x"}),
                            service._course_item_signature({"kind": "material", "standard_id": "x"}))
        # 3. publish: run doc is active, no game reflection assignment is made
        assignments = lambda: list(self.db.collection("assignments").where("class_id", "==", "class_1").stream())
        before = len(assignments())
        pub = service.write(self.t_alice, "course-publish", {
            "id": saved["id"], "class_id": "class_1", "run_key": "m14-run-1"})
        self.assertEqual(pub["status"], "published", pub)
        self.assertEqual(len(assignments()), before)
        run_ref = self.db.collection("interactiveMaterialRuns").document("class_1__q_mine")
        self.assertEqual(run_ref.get().to_dict()["status"], "active")
        # 4. republish reuses; closed run is made active again
        run_ref.update({"marker": "keep"})
        service.write(self.t_alice, "course-publish", {"id": saved["id"], "class_id": "class_1", "run_key": "m14-run-2"})
        self.assertEqual(run_ref.get().to_dict().get("marker"), "keep")
        run_ref.update({"status": "closed"})
        service.write(self.t_alice, "course-publish", {"id": saved["id"], "class_id": "class_1", "run_key": "m14-run-3"})
        self.assertEqual(run_ref.get().to_dict()["status"], "active")
        # 5. student view
        def student_items():
            offers = service.read(self.s_charlie_actor(), "course-offerings", {})["offerings"]
            return offers[0]["units"][0]["sessions"][0]["items"], offers[0]
        items, offer = student_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["quest_status"], "not_started")
        self.assertEqual(set(items[0]) - {"label"}, {"kind", "title", "material_id", "artifact_status", "quest_status"})
        self.assertNotIn("run_id", items[0])
        blob = repr(offer)
        for word in ("nodes", "is_correct", "choices"):
            self.assertNotIn(word, blob)
        self.assertEqual(offer["progress"]["assignment_total"], 0)
        self.db.collection("interactiveStudentProgress").document("class_1__q_mine__s_charlie").set(
            {"status": "completed"})
        self.assertEqual(student_items()[0][0]["quest_status"], "completed")
        run_ref.update({"status": "closed"})
        self.assertEqual(student_items()[0], [])
        # 6. editor materials
        template_id = saved["id"]
        mats = service.read(self.t_alice, "lesson-template-materials", {"id": [template_id]})
        self.assertEqual([q["id"] for q in mats["quests"]], ["q_mine"])
        self.assertEqual(mats["quests"][0]["nodes_count"], 2)
        # 7. flows never take quests
        flow_template = service.write(self.t_alice, "lesson-template-clone", {"id": BUILTIN_W32_TEMPLATE["id"]})["id"]
        with self.assertRaises(IdentityError):
            service.write(self.t_alice, "lesson-flow-save", {
                "id": flow_template, "flow": {"version": 1, "steps": [{"kind": "quest", "material_id": "q_mine"}]}})

    def s_charlie_actor(self):
        return {"id": "s_charlie", "role": "student", "name": "이학생"}

    def test_a04_lesson_flow_resume_launch_and_concurrency_guards(self):
        now = datetime.now(timezone.utc)
        second = {
            "id": "prob_flow_two", "title": "두 번째 문제", "subject": "과학",
            "evaluation_mode": "score", "author_id": "t_alice",
            "rubrics": [{"id": "r1", "label": "설명", "max_score": 3}],
        }
        self.db.collection("problems").document("prob_flow_two").set(second)

        class FakeGame:
            calls = []

            def start_game(self, actor, game_id, payload):
                self.calls.append((game_id, payload.get("class_id")))
                if game_id == "denied-game":
                    raise IdentityError("설치된 게임만 열 수 있습니다.", 409, "MODULE_NOT_INSTALLED")
                return {"room_code": "ROOM-A04", "run_id": "game-run-a04"}

        fake_game = FakeGame()
        service = LearningExtensionsService(
            self.identity, self.assessment, self.materials, None, None,
            game_service_provider=lambda: fake_game,
        )
        template_id = service.write(self.t_alice, "lesson-template-clone", {
            "id": BUILTIN_W32_TEMPLATE["id"]})["id"]
        service.write(self.t_alice, "lesson-flow-save", {
            "id": template_id,
            "flow": {"version": 1, "steps": [
                {"kind": "assignment", "problem_id": "prob_sc", "label": "도입"},
                {"kind": "assignment", "problem_id": "prob_flow_two", "label": "정리"},
            ]},
        })

        real_step = service._run_lesson_flow_step
        calls = {"count": 0}
        baseline = len(list(self.db.collection("assignments")
                            .where("class_id", "==", "class_1").stream()))

        def flaky_step(*args, **kwargs):
            calls["count"] += 1
            if calls["count"] == 2:
                raise IdentityError("합성 일시 오류", 503, "SYNTHETIC_STEP_FAILURE")
            return real_step(*args, **kwargs)

        service._run_lesson_flow_step = flaky_step
        try:
            first = service.write(self.t_alice, "lesson-flow-run", {
                "id": template_id, "class_id": "class_1", "run_key": "a04-resume-1",
                "draft": True,
            })
        finally:
            service._run_lesson_flow_step = real_step
        self.assertEqual(first["status"], "partial", first)
        self.assertEqual(first["steps"][0]["status"], "created")
        self.assertEqual(first["steps"][1]["status"], "failed")
        created_first = list(self.db.collection("assignments")
                             .where("class_id", "==", "class_1").stream())
        self.assertEqual(len(created_first), baseline + 1)
        kept_id = first["steps"][0]["assignment_id"]

        resumed = service.write(self.t_alice, "lesson-flow-resume", {
            "run_id": first["run_id"]})
        self.assertEqual(resumed["status"], "completed", resumed)
        self.assertEqual([step["status"] for step in resumed["steps"]],
                         ["created", "created"])
        self.assertEqual(resumed["steps"][0]["assignment_id"], kept_id)
        self.assertEqual(len(list(self.db.collection("assignments")
                                  .where("class_id", "==", "class_1").stream())), baseline + 2)

        again = service.write(self.t_alice, "lesson-flow-resume", {
            "run_id": first["run_id"]})
        self.assertEqual(again["status"], "completed")
        self.assertEqual(len(list(self.db.collection("assignments")
                                  .where("class_id", "==", "class_1").stream())), baseline + 2)

        # A fresh (non-stale) running run is reported in progress and is not taken over.
        run_ref = self.db.collection("lessonFlowRuns").document(first["run_id"])
        doc = run_ref.get().to_dict()
        doc["status"] = "running"
        doc["updated_at"] = datetime.now(timezone.utc)
        run_ref.set(doc)
        busy = service.write(self.t_alice, "lesson-flow-resume", {"run_id": first["run_id"]})
        self.assertEqual(busy["status"], "running")
        self.assertTrue(busy["in_progress"])
        self.assertFalse(busy["can_resume"])
        self.assertEqual(len(list(self.db.collection("assignments")
                                  .where("class_id", "==", "class_1").stream())), baseline + 2)

        # A stale running run is recovered by retrying only missing steps.
        doc["updated_at"] = datetime.now(timezone.utc) - timedelta(minutes=30)
        run_ref.set(doc)
        listed = service.read(self.t_alice, "lesson-flow-runs", {"template_id": [template_id]})
        self.assertEqual(listed["runs"][0]["status"], "interrupted")
        self.assertTrue(listed["runs"][0]["can_resume"])
        recovered = service.write(self.t_alice, "lesson-flow-resume", {
            "run_id": first["run_id"]})
        self.assertEqual(recovered["status"], "completed", recovered)
        self.assertEqual(len(list(self.db.collection("assignments")
                                  .where("class_id", "==", "class_1").stream())), baseline + 2)

        # launch_room goes only through GameService.start_game and persists the room.
        service.write(self.t_alice, "lesson-flow-save", {
            "id": template_id,
            "flow": {"version": 1, "steps": [
                {"kind": "game", "game_id": "approved-game", "launch_room": True,
                 "label": "게임 시작"},
            ]},
        })
        launched = service.write(self.t_alice, "lesson-flow-run", {
            "id": template_id, "class_id": "class_1", "run_key": "a04-launch-1",
            "draft": True,
        })
        self.assertEqual(launched["status"], "completed", launched)
        self.assertEqual(launched["steps"][0]["room_code"], "ROOM-A04")
        self.assertEqual(fake_game.calls[-1], ("approved-game", "class_1"))
        self.assertTrue(launched["steps"][0]["assignment_id"])

        # An unapproved/unsupported game is blocked without creating a reflection task.
        service.write(self.t_alice, "lesson-flow-save", {
            "id": template_id,
            "flow": {"version": 1, "steps": [
                {"kind": "game", "game_id": "denied-game", "launch_room": True},
            ]},
        })
        before = len(list(self.db.collection("assignments")
                          .where("class_id", "==", "class_1").stream()))
        denied = service.write(self.t_alice, "lesson-flow-run", {
            "id": template_id, "class_id": "class_1", "run_key": "a04-launch-2",
            "draft": True,
        })
        self.assertEqual(denied["steps"][0]["status"], "blocked")
        self.assertIn("설치된 게임만", denied["steps"][0]["error"])
        self.assertNotIn("room_code", denied["steps"][0])
        self.assertEqual(len(list(self.db.collection("assignments")
                                  .where("class_id", "==", "class_1").stream())), before)

    def test_remedial_assign_and_game_reflection_assign(self):
        # Remedial assignment creates individual tasks
        res = self.service.write(self.t_alice, "remedial-assign", {
            "class_id": "class_1", "problem_id": "prob_sc", "student_ids": ["s_charlie", "s_david"]
        })
        self.assertEqual(res["status"], "assigned")
        self.assertEqual(res["student_count"], 2)

        # Non-member student in remedial assign raises 400
        with self.assertRaises(IdentityError) as ctx:
            self.service.write(self.t_alice, "remedial-assign", {
                "class_id": "class_1", "problem_id": "prob_sc", "student_ids": ["s_eve"]
            })
        self.assertEqual(ctx.exception.status, 400)

        # Game reflection assign creates reflection task and rubric
        g_res = self.service.write(self.t_alice, "game-reflection-assign", {
            "class_id": "class_1", "game_id": "evap-game-1", "title": "증발 게임 배움 성찰"
        })
        self.assertEqual(g_res["status"], "assigned")
        self.assertTrue(g_res["assignment_id"])
        self.assertTrue(g_res["problem_id"])

    def test_ai_promise_lifecycle(self):
        # Initial read returns builtin default rules
        init_promise = self.service.read(self.s_charlie, "ai-promise", {"class_id": ["class_1"]})
        self.assertFalse(init_promise["acknowledged"])
        self.assertEqual(len(init_promise["rules"]), 4)

        # Teacher customizes AI promise
        save_res = self.service.write(self.t_alice, "ai-promise-save", {
            "class_id": "class_1", "rules": ["1. 생성형 AI는 생각 돋보기로만 사용해요.", "2. 내 글로 직접 써요."]
        })
        self.assertEqual(save_res["status"], "saved")
        self.assertEqual(len(save_res["rules"]), 2)

        # Student Charlie acknowledges the promise
        ack_res = self.service.write(self.s_charlie, "ai-promise-ack", {"class_id": "class_1"})
        self.assertEqual(ack_res["status"], "acknowledged")

        # Now acknowledged flag is True for Charlie
        charlie_promise = self.service.read(self.s_charlie, "ai-promise", {"class_id": ["class_1"]})
        self.assertTrue(charlie_promise["acknowledged"])
        self.assertEqual(len(charlie_promise["rules"]), 2)

        # David has not yet acknowledged
        david_promise = self.service.read(self.s_david, "ai-promise", {"class_id": ["class_1"]})
        self.assertFalse(david_promise["acknowledged"])

    def test_template_cloning_and_scaffold_view(self):
        # Teacher Alice clones builtin template
        clone_res = self.service.write(self.t_alice, "lesson-template-clone", {
            "id": BUILTIN_W32_TEMPLATE["id"]
        })
        self.assertEqual(clone_res["status"], "cloned")
        cloned_id = clone_res["id"]

        # Alice can fetch the cloned template
        cloned_tpl = self.service.read(self.t_alice, "lesson-template-detail", {"id": [cloned_id]})
        self.assertIn("(복사본)", cloned_tpl["title"])

        # Bob cannot fetch Alice's custom template
        with self.assertRaises(IdentityError) as ctx:
            self.service.read(self.t_bob, "lesson-template-detail", {"id": [cloned_id]})
        self.assertEqual(ctx.exception.status, 403)

        # Student records scaffold view
        sc_res = self.service.write(self.s_charlie, "scaffold-view", {
            "assignment_id": "assign_1", "scaffold_step": "낱말 비계 (수증기, 공기 중)"
        })
        self.assertEqual(sc_res["status"], "recorded")

    def test_clone_moves_session_plan_into_units_and_stays_savable(self):
        # MENU-M5: a template that only has a written session plan becomes one unit of sessions.
        sessions = BUILTIN_W32_TEMPLATE["sessions"]
        self.assertTrue(sessions and not BUILTIN_W32_TEMPLATE.get("units"))
        clone = self.service.write(self.t_alice, "lesson-template-clone", {"id": BUILTIN_W32_TEMPLATE["id"]})
        detail = self.service.read(self.t_alice, "lesson-template-detail", {"id": [clone["id"]]})
        self.assertEqual(len(detail["units"]), 1)
        unit = detail["units"][0]
        self.assertTrue(unit["id"].startswith("u_"))
        self.assertEqual(unit["title"], BUILTIN_W32_TEMPLATE["title"][:200])
        self.assertEqual(len(unit["sessions"]), len(sessions))
        for source, moved in zip(sessions, unit["sessions"]):
            self.assertTrue(moved["id"].startswith("s_"))
            self.assertEqual(moved["title"], source["title"])
            self.assertEqual(moved.get("goal", ""), (source.get("goal") or "").strip()[:2000])
            self.assertEqual(moved["items"], [])
        # The written plan is still copied, and the builtin itself is unchanged.
        self.assertEqual(len(detail["sessions"]), len(sessions))
        self.assertFalse(BUILTIN_W32_TEMPLATE.get("units"))
        # The made shape passes the same check as a saved course.
        saved = self.service.write(self.t_alice, "lesson-template-save", {
            "id": clone["id"], "expected_revision": detail["revision"],
            "title": detail["title"], "units": detail["units"]})
        self.assertEqual(saved["status"], "saved")
        self.assertEqual(len(saved["template"]["units"][0]["sessions"]), len(sessions))

    def test_clone_copies_existing_units_as_they_are_and_limits_session_count(self):
        plan = self.service.write(self.t_alice, "course-plan-create", {"title": "단원 있는 수업"})["template"]
        units = [{"id": "unit-a", "title": "1단원", "sessions": [
            {"id": "ses-a", "title": "1차시", "goal": "목표", "items": []}]}]
        saved = self.service.write(self.t_alice, "lesson-template-save", {
            "id": plan["id"], "expected_revision": plan["revision"], "title": plan["title"], "units": units})
        clone = self.service.write(self.t_alice, "lesson-template-clone", {"id": plan["id"]})
        detail = self.service.read(self.t_alice, "lesson-template-detail", {"id": [clone["id"]]})
        self.assertEqual(detail["units"], saved["template"]["units"])
        self.assertEqual(detail["units"][0]["id"], "unit-a")
        # A long written plan is cut to the per-unit limit; missing titles become 'N차시'.
        many = [{"title": "", "goal": "g" * 3000} for _ in range(25)]
        doc = {"title": "긴 계획", "sessions": many}
        units = type(self.service)._units_from_sessions(doc)
        self.assertEqual(len(units), 1)
        self.assertEqual(len(units[0]["sessions"]), 20)
        self.assertEqual(units[0]["sessions"][0]["title"], "1차시")
        self.assertEqual(len(units[0]["sessions"][0]["goal"]), 2000)
        self.assertEqual(type(self.service)._units_from_sessions({"title": "빈 계획", "sessions": []}), [])

    def test_reflections_summary_and_learning_analysis(self):
        # Seed self reflections for Charlie and David
        self.db.collection("selfReflections").document("assign_1__s_charlie__1").set({
            "assignment_id": "assign_1", "student_id": "s_charlie", "understanding": "confident", "note": "다 이해했어요.", "created_at": "2026-10-16T10:00:00Z"
        })
        self.db.collection("selfReflections").document("assign_1__s_david__1").set({
            "assignment_id": "assign_1", "student_id": "s_david", "understanding": "need_help", "note": "햇볕과 그늘 차이가 헷갈려요.", "created_at": "2026-10-16T10:05:00Z"
        })

        summary = self.service.read(self.t_alice, "reflections-summary", {"assignment_id": ["assign_1"]})
        self.assertEqual(summary["total_students"], 2)
        self.assertEqual(summary["answered_count"], 2)
        self.assertEqual(summary["unanswered_count"], 0)
        self.assertEqual(summary["confident_count"], 1)
        self.assertEqual(summary["need_help_count"], 1)

        # Learning analysis lists David as candidate needing help
        analysis = self.service.read(self.t_alice, "learning-analysis", {"class_id": ["class_1"]})
        cands = analysis["today_candidates"]
        self.assertTrue(any(c["student_id"] == "s_david" and "학생 도움 요청" in c["reason"] for c in cands))

    def test_a05_unverified_curriculum_cannot_link_or_enter_analysis(self):
        # A client cannot turn a synthetic file into an "official" release.
        from cloud.curriculum_data import CurriculumDataService
        curriculum = CurriculumDataService(self.identity)
        package = {
            "format": "think-grow-curriculum/v1",
            "release": {
                "title": "합성 교육과정", "edition": "a05-1",
                "source_title": "공식 자료가 아닌 합성 원문",
                "source_url": "https://example.invalid/source",
                "source_file_sha256": "a" * 64,
                "license_name": "합성 이용 조건",
                "license_url": "https://example.invalid/license",
                "review_note": "합성 검수 기록",
                "review_status": "official_approved",
                "license_status": "unverified",
                "errata_status": "pending_check",
            },
            "standards": [{
                "code": "SYN-A05", "body": "합성 기준", "subject": "과학",
                "grade_band": "3~4학년군", "content_area": "관찰", "source_location": "1쪽"}],
        }
        validated = curriculum.curriculum_package(package)
        self.assertEqual(validated["release"]["review_status"], "reviewed")
        self.assertNotIn("official_approved", json.dumps(validated, ensure_ascii=False))

        # Unreviewed material is refused at link time, excluded from analysis,
        # and refused again before deployment.
        sid = "a" * 32
        self.db.collection("curriculumReleases").document("rel_unverified").set({
            "id": "rel_unverified", "owner_id": "t_alice", "archived": False,
            "document": {"title": "미검수 합성", "edition": "a05-2",
                         "review_status": "unverified", "license_status": "unverified",
                         "errata_status": "pending_check"}})
        self.db.collection("curriculumStandards").document(sid).set({
            "id": sid, "release_id": "rel_unverified", "owner_id": "t_alice",
            "code": "UNV-A05", "body": "미검수 합성 기준", "subject": "과학",
            "grade_band": "3~4학년군", "content_area": "관찰",
            "source_location": "1쪽", "archived": False})
        with self.assertRaises(IdentityError) as link:
            self.assessment.save_problem(self.t_alice, {
                "problem": {"title": "합성 문제", "subject": "과학", "body": "설명하세요."},
                "rubrics": [{"label": "설명", "max_score": 2, "student_description": "설명했는지"}],
                "learning": {"standard_ids": [sid],
                             "review": {key: True for key in ("alignment", "language", "evidence", "fairness")}},
            })
        self.assertEqual(link.exception.code, "CURRICULUM_STANDARD_UNVERIFIED")

        self.db.collection("assignments").document("assign_unverified").set({
            "id": "assign_unverified", "class_id": "class_1", "problem_id": "prob_sc",
            "status": "published",
            "snapshot": {"id": "prob_sc", "title": "미검수 과제", "subject": "과학",
                         "learning": {"version": 1, "review": {},
                                      "standards": [{"id": sid, "release_id": "rel_unverified",
                                                     "code": "UNV-A05", "body": "미검수 합성 기준",
                                                     "subject": "과학", "grade_band": "3~4학년군",
                                                     "content_area": "관찰"}]},
                         "rubrics": [{"id": "r1", "label": "관찰", "max_score": 5}]}})
        analysis = self.service.read(self.t_alice, "learning-analysis", {"class_id": ["class_1"]})
        self.assertNotIn(sid, {row["id"] for row in analysis["standards_progress"]})
        self.assertFalse(any(row["standard_id"] == sid for row in analysis["student_evidence"]))
        with self.assertRaises(IdentityError) as publish:
            self.assessment._require_learning_review({
                "rubrics": [{"student_description": "설명했는지"}],
                "learning": {"version": 1, "review": {key: True for key in ("alignment", "language", "evidence", "fairness")},
                             "standards": [{"release_id": "rel_unverified"}]},
            }, "t_alice")
        self.assertEqual(publish.exception.code, "CURRICULUM_RELEASE_UNVERIFIED")

    def test_a16_bundle_creation_is_idempotent_for_a_copy_retry(self):
        # The marketplace copy stores its progress after the bundle exists. A
        # crash in that window must not create a second bundle on retry.
        key = hashlib.sha256(b"marketplace-copy:t_alice:key:bundle").hexdigest()
        payload = {
            "class_id": "class_1", "problem_ids": ["prob_sc"],
            "title": "합성 묶음", "draft": True, "_migration_key": key,
        }
        first = self.assessment.create_bundle(self.t_alice, dict(payload))
        second = self.assessment.create_bundle(self.t_alice, dict(payload))
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(first["assignment_ids"], second["assignment_ids"])
        self.assertEqual(len(first["assignment_ids"]), 1)

        bundles = [snap.id for snap in self.db.collection("assignmentBundles").stream()]
        self.assertEqual(bundles.count(first["id"]), 1)
        assigned = [snap.id for snap in self.db.collection("assignments").stream()]
        self.assertEqual(assigned.count(first["assignment_ids"][0]), 1)

        # Reusing the same key for a different request is refused.
        with self.assertRaises(IdentityError) as conflict:
            self.assessment.create_bundle(self.t_alice, {**payload, "allow_late": True})
        self.assertEqual(conflict.exception.code, "MIGRATION_CONFLICT")

    def test_learning_analysis_standard_evidence(self):
        # Alice's own reviewed standard/release.
        self.db.collection("curriculumReleases").document("rel_1").set({
            "id": "rel_1", "owner_id": "t_alice", "archived": False, "document": {"title": "과학 검수본"}})
        self.db.collection("curriculumStandards").document("std_1").set({
            "id": "std_1", "release_id": "rel_1", "owner_id": "t_alice", "code": "4과01-01",
            "body": "물의 증발을 설명할 수 있다.", "subject": "과학", "grade_band": "3~4학년군",
            "content_area": "물질의 상태", "source_location": "15쪽", "archived": False})
        # Another teacher's material must never be counted.
        self.db.collection("curriculumReleases").document("rel_bob").set({
            "id": "rel_bob", "owner_id": "t_bob", "archived": False, "document": {"title": "타교사 검수본"}})
        self.db.collection("curriculumStandards").document("std_bob").set({
            "id": "std_bob", "release_id": "rel_bob", "owner_id": "t_bob", "code": "OTHER-999",
            "body": "타 교사 기준", "subject": "과학", "grade_band": "3~4학년군",
            "content_area": "물질", "source_location": "1쪽", "archived": False})
        # Archived release owned by Alice, linked from a class assignment, is excluded.
        self.db.collection("curriculumReleases").document("rel_arch").set({
            "id": "rel_arch", "owner_id": "t_alice", "archived": True, "document": {}})
        self.db.collection("curriculumStandards").document("std_arch").set({
            "id": "std_arch", "release_id": "rel_arch", "owner_id": "t_alice", "code": "4과09-09",
            "body": "보관 기준", "subject": "과학", "grade_band": "3~4학년군",
            "content_area": "보관", "source_location": "1쪽", "archived": False})

        learning = {"version": 1, "standards": [{
            "id": "std_1", "release_id": "rel_1", "code": "4과01-01",
            "body": "물의 증발을 설명할 수 있다.", "subject": "과학", "grade_band": "3~4학년군",
            "content_area": "물질의 상태"}], "review": {}}

        def assignment(doc_id, status, standards):
            self.db.collection("assignments").document(doc_id).set({
                "id": doc_id, "class_id": "class_1", "problem_id": "prob_sc", "status": status,
                "snapshot": {"id": "prob_sc", "title": "증발", "subject": "과학",
                             "learning": {"version": 1, "standards": standards, "review": {}},
                             "rubrics": [{"id": "r1", "label": "관찰", "max_score": 5}]}})

        assignment("assign_std", "published", learning["standards"])
        assignment("assign_draft", "draft", learning["standards"])  # draft is not evidence
        assignment("assign_arch", "archived", learning["standards"])  # archived is not evidence
        assignment("assign_bob", "published", [{
            "id": "std_bob", "release_id": "rel_bob", "code": "OTHER-999", "body": "타 교사 기준",
            "subject": "과학", "grade_band": "3~4학년군", "content_area": "물질"}])
        assignment("assign_archstd", "published", [{
            "id": "std_arch", "release_id": "rel_arch", "code": "4과09-09", "body": "보관 기준",
            "subject": "과학", "grade_band": "3~4학년군", "content_area": "보관"}])

        # Charlie: current submitted version with a confirmed (still private) grading.
        c_vid = "v_std_c"
        self.db.collection("answers").document("assign_std__s_charlie").set({
            "id": "assign_std__s_charlie", "assignment_id": "assign_std", "student_id": "s_charlie",
            "current_version": 1, "submission_status": "submitted", "grading_status": "graded"})
        self.db.collection("answerVersions").document(c_vid).set({
            "id": c_vid, "answer_id": "assign_std__s_charlie", "version": 1,
            "submitted_at": "2026-10-20T09:00:00Z", "body": "SECRET ANSWER BODY"})
        self.db.collection("gradingResults").document("g_std_c").set({
            "id": "g_std_c", "answer_version_id": c_vid, "confirmed": True, "public": False,
            "total_score": 4, "created_at": "2026-10-21T09:00:00Z"})
        # David: submitted, not yet graded.
        d_vid = "v_std_d"
        self.db.collection("answers").document("assign_std__s_david").set({
            "id": "assign_std__s_david", "assignment_id": "assign_std", "student_id": "s_david",
            "current_version": 1, "submission_status": "submitted", "grading_status": "ungraded"})
        self.db.collection("answerVersions").document(d_vid).set({
            "id": d_vid, "answer_id": "assign_std__s_david", "version": 1,
            "submitted_at": "2026-10-20T10:00:00Z", "body": "SECRET ANSWER BODY 2"})

        analysis = self.service.read(self.t_alice, "learning-analysis", {"class_id": ["class_1"]})
        rows = analysis["standards_progress"]
        # Only Alice's own active standard is present; Bob's and the archived release are excluded.
        self.assertEqual([r["id"] for r in rows], ["std_1"])
        row = rows[0]
        self.assertEqual(row["code"], "4과01-01")
        self.assertEqual(row["body"], "물의 증발을 설명할 수 있다.")
        self.assertEqual(row["assignment_count"], 1)  # draft/archived assignments not counted
        self.assertEqual(row["submitted_count"], 2)
        self.assertEqual(row["evaluated_count"], 1)
        self.assertEqual(row["published_count"], 0)
        self.assertEqual(row["status"], "evaluated")
        self.assertEqual(row["latest_submitted_at"], "2026-10-20T10:00:00Z")
        self.assertEqual(row["latest_evaluated_at"], "2026-10-21T09:00:00Z")
        # Aggregate never carries answer text, student names, or the legacy 'assessed' flag.
        blob = json.dumps(rows, ensure_ascii=False)
        self.assertNotIn("SECRET ANSWER BODY", blob)
        self.assertNotIn("이학생", blob)
        self.assertNotIn("assessed", row)
        self.assertNotIn("student_id", row)
        self.assertIn("student_evidence_scope_note", analysis)

        # Per-student evidence is separate from the class aggregate, carries the
        # assignment link, and distinguishes submitted from teacher-confirmed.
        people = analysis["student_evidence"]
        self.assertEqual(
            {(p["student_id"], p["assignment_id"]) for p in people},
            {("s_charlie", "assign_std"), ("s_david", "assign_std")})
        charlie = next(p for p in people if p["student_id"] == "s_charlie")
        self.assertEqual(charlie["student_name"], "이학생")
        self.assertEqual(charlie["student_number"], "1")
        self.assertEqual(charlie["standard_id"], "std_1")
        self.assertEqual(charlie["assignment_title"], "증발")
        self.assertEqual(charlie["answer_version"], 1)
        self.assertEqual(charlie["status"], "teacher_confirmed")
        self.assertEqual(charlie["teacher_confirmed_at"], "2026-10-21T09:00:00Z")
        self.assertIsNone(charlie["published_at"])
        david = next(p for p in people if p["student_id"] == "s_david")
        self.assertEqual(david["status"], "submitted")
        self.assertIsNone(david["teacher_confirmed_at"])
        people_blob = json.dumps(people, ensure_ascii=False)
        self.assertNotIn("SECRET ANSWER BODY", people_blob)
        self.assertNotIn("assessed", people_blob)

        # Publishing the confirmed grading counts one published student and
        # marks that student's evidence row as published.
        self.db.collection("gradingResults").document("g_std_c").update({"public": True})
        analysis = self.service.read(self.t_alice, "learning-analysis", {"class_id": ["class_1"]})
        row = next(r for r in analysis["standards_progress"] if r["id"] == "std_1")
        self.assertEqual(row["published_count"], 1)
        self.assertEqual(row["evaluated_count"], 1)
        self.assertEqual(row["status"], "evaluated")
        charlie = next(p for p in analysis["student_evidence"] if p["student_id"] == "s_charlie")
        self.assertEqual(charlie["status"], "published")
        self.assertEqual(charlie["published_at"], "2026-10-21T09:00:00Z")

        # revision_allowed must not count as evaluation-complete or as submitted evidence.
        self.db.collection("answers").document("assign_std__s_charlie").update({
            "submission_status": "revision_allowed"})
        analysis = self.service.read(self.t_alice, "learning-analysis", {"class_id": ["class_1"]})
        row = next(r for r in analysis["standards_progress"] if r["id"] == "std_1")
        self.assertEqual(row["submitted_count"], 1)
        self.assertEqual(row["evaluated_count"], 0)
        self.assertEqual(row["published_count"], 0)
        self.assertEqual(row["status"], "pending_review")
        self.assertEqual([p["student_id"] for p in analysis["student_evidence"]], ["s_david"])

        # A non-owner teacher may not read this class analysis.
        with self.assertRaises(IdentityError) as ctx:
            self.service.read(self.t_bob, "learning-analysis", {"class_id": ["class_1"]})
        self.assertEqual(ctx.exception.status, 403)

    def test_library_archive_permission_boundary(self):
        # Alice saves library resource
        self.db.collection("teacherLibraries").document("lib_alice_1").set({
            "id": "lib_alice_1", "owner_id": "t_alice", "title": "과학 수업 지도안", "archived": False, "active": True
        })

        # Bob cannot archive Alice's library resource
        with self.assertRaises(IdentityError) as ctx:
            self.service.write(self.t_bob, "library-archive", {"id": "lib_alice_1"})
        self.assertEqual(ctx.exception.status, 403)

        # Alice archives her library resource
        res = self.service.write(self.t_alice, "library-archive", {"id": "lib_alice_1"})
        self.assertEqual(res["status"], "archived")
        snap = self.db.collection("teacherLibraries").document("lib_alice_1").get()
        self.assertTrue(snap.to_dict()["archived"])


    # --------------------------------------------------------------------------
    # Scenario 16: A10 anonymous answer comparison and read-only big screen
    # --------------------------------------------------------------------------
    def test_scenario_16_anonymous_comparison_public_payload_and_revocation(self):
        def seed_submission(student, number, body):
            answer_id = f"assign_1__{student}"
            version_id = f"av_{student}_1"
            self.db.collection("answers").document(answer_id).set({
                "id": answer_id, "assignment_id": "assign_1", "student_id": student,
                "current_version": 1, "submission_status": "submitted",
            })
            self.db.collection("answerVersions").document(version_id).set({
                "id": version_id, "answer_id": answer_id, "assignment_id": "assign_1",
                "student_id": student, "version": 1, "body": body,
                "submitted_at": self.now.isoformat(),
            })
        seed_submission("s_charlie", "1", "물이 수증기로 변했습니다.")
        seed_submission("s_david", "2", "햇볕을 받아 증발했습니다.")
        self.db.collection("gradingResults").document("private_grade").set({
            "id": "private_grade", "answer_version_id": "av_s_charlie_1",
            "confirmed": True, "public": True, "total_score": 5,
            "feedback": "비공개 피드백", "student_id": "s_charlie",
        })

        comparison = self.service.read(self.t_alice, "anonymous-compare",
                                       {"assignment_id": ["assign_1"]})
        self.assertEqual([c["student_id"] for c in comparison["candidates"]],
                         ["s_charlie", "s_david"])
        self.assertEqual(comparison["limits"]["max_cards"], 40)
        self.assertTrue(comparison["notice"])
        with self.assertRaises(IdentityError) as error:
            self.service.read(self.t_bob, "anonymous-compare", {"assignment_id": ["assign_1"]})
        self.assertEqual(error.exception.status, 403)
        with self.assertRaises(IdentityError):
            self.service.read(self.s_charlie, "anonymous-compare", {"assignment_id": ["assign_1"]})

        for payload in (
            {"assignment_id": "assign_1", "student_ids": [], "expires_minutes": 30},
            {"assignment_id": "assign_1", "student_ids": ["s_eve"], "expires_minutes": 30},
            {"assignment_id": "assign_1", "student_ids": ["s_charlie"], "expires_minutes": 4},
            {"assignment_id": "assign_1", "student_ids": ["s_charlie"], "expires_minutes": 121},
            {"assignment_id": "assign_1", "student_ids": ["s_charlie", "s_charlie"], "expires_minutes": 30},
            {"assignment_id": "assign_1", "student_ids": ["s_charlie"], "expires_minutes": 30,
             "title": "가" * 121},
        ):
            with self.subTest(payload=payload), self.assertRaises(IdentityError):
                self.service.write(self.t_alice, "anonymous-display-create", payload)
        with self.assertRaises(IdentityError):
            self.service.write(self.s_charlie, "anonymous-display-create",
                               {"assignment_id": "assign_1", "student_ids": ["s_charlie"]})

        created = self.service.write(self.t_alice, "anonymous-display-create", {
            "assignment_id": "assign_1", "student_ids": ["s_charlie", "s_david"],
            "title": "증발 비교", "expires_minutes": 30,
        })
        self.assertEqual(created["card_count"], 2)
        self.assertGreaterEqual(len(created["token"]), 40)
        public = self.service.read(self.t_alice, "compare", {"assignment_id": ["assign_1"],
                                                             "student_id": ["s_charlie"]})
        self.assertIsNotNone(public["versions"][0]["result"])

        view = self.service.public_anonymous_compare(created["token"])
        self.assertEqual(set(view), {"title", "created_at", "expires_at", "cards", "notice"})
        self.assertEqual([c["label"] for c in view["cards"]], ["답안 1", "답안 2"])
        self.assertEqual({c["body"] for c in view["cards"]},
                         {"물이 수증기로 변했습니다.", "햇볕을 받아 증발했습니다."})
        for card in view["cards"]:
            self.assertEqual(set(card), {"label", "body", "word_count", "truncated"})
        leaked = json.dumps(view, ensure_ascii=False)
        for forbidden in ("s_charlie", "s_david", "class_1", "assign_1", "t_alice",
                          "이학생", "최학생", "private_grade", "비공개 피드백"):
            self.assertNotIn(forbidden, leaked)
        for forbidden in ("student_id", "score", "level", "feedback", "class_id",
                          "assignment_id", "teacher_id", "token_hash"):
            self.assertNotIn(forbidden, leaked)

        stored = self.db.collection("anonymousDisplaySessions").document(created["id"]).get().to_dict()
        self.assertEqual(stored["token_hash"], _digest(created["token"]))
        self.assertNotIn(created["token"], json.dumps(stored, default=str))
        self.assertNotIn("s_charlie", json.dumps(stored["cards"], ensure_ascii=False))
        self.assertNotIn("s_david", json.dumps(stored["cards"], ensure_ascii=False))

        listed = self.service.read(self.t_alice, "anonymous-displays", {"assignment_id": ["assign_1"]})
        self.assertEqual(len(listed["items"]), 1)
        self.assertEqual(listed["items"][0]["status"], "active")
        self.assertNotIn("token", listed["items"][0])
        self.assertEqual(self.service.read(self.t_bob, "anonymous-displays", {})["items"], [])
        with self.assertRaises(IdentityError) as error:
            self.service.read(self.t_bob, "anonymous-displays", {"assignment_id": ["assign_1"]})
        self.assertEqual(error.exception.status, 403)
        with self.assertRaises(IdentityError) as error:
            self.service.write(self.t_bob, "anonymous-display-revoke", {"id": created["id"]})
        self.assertEqual(error.exception.status, 403)

        revoked = self.service.write(self.t_alice, "anonymous-display-revoke", {"id": created["id"]})
        self.assertEqual(revoked["status"], "revoked")
        with self.assertRaises(IdentityError) as error:
            self.service.public_anonymous_compare(created["token"])
        self.assertEqual(error.exception.status, 404)
        with self.assertRaises(IdentityError):
            self.service.public_anonymous_compare("x" * 40)

        expired = self.service.write(self.t_alice, "anonymous-display-create", {
            "assignment_id": "assign_1", "student_ids": ["s_david"], "expires_minutes": 5,
        })
        self.db.collection("anonymousDisplaySessions").document(expired["id"]).update({
            "expires_at": self.now - timedelta(minutes=1),
        })
        with self.assertRaises(IdentityError):
            self.service.public_anonymous_compare(expired["token"])
        items = {item["id"]: item for item in self.service.read(
            self.t_alice, "anonymous-displays", {"assignment_id": ["assign_1"]})["items"]}
        self.assertEqual(items[created["id"]]["status"], "revoked")
        self.assertEqual(items[expired["id"]]["status"], "expired")

        # A10: teacher redaction, explicit "expiry is not deletion" warning, and
        # persistent request/failure limits.
        self.assertIn("만료는 삭제가 아닙니다", comparison["expiry_notice"])
        self.assertTrue(comparison["warnings"])
        self.assertTrue(comparison["redaction_note"])
        self.db.collection("answerVersions").document("av_s_david_1").update({
            "body": "김학생은 ○○초등학교에서 증발을 관찰했습니다."})
        redacted = self.service.write(self.t_alice, "anonymous-display-create", {
            "assignment_id": "assign_1", "student_ids": ["s_david"],
            "expires_minutes": 30,
            "redact_terms": ["  김학생 ", "○○초등학교", "김학생"],
        })
        self.assertTrue(redacted["redaction_applied"])
        self.assertGreaterEqual(redacted["redacted_count"], 2)
        self.assertIn("만료", redacted["expiry_notice"])
        self.assertTrue(redacted["warnings"])
        redacted_text = json.dumps(redacted["cards"], ensure_ascii=False)
        self.assertNotIn("김학생", redacted_text)
        self.assertNotIn("○○초등학교", redacted_text)
        self.assertIn("○○", redacted_text)
        stored_redacted = self.db.collection("anonymousDisplaySessions").document(
            redacted["id"]).get().to_dict()
        self.assertNotIn("김학생", json.dumps(stored_redacted["cards"], ensure_ascii=False))
        self.assertIn("김학생", self.db.collection("answerVersions").document(
            "av_s_david_1").get().to_dict()["body"])
        public_redacted = self.service.public_anonymous_compare(
            redacted["token"], "203.0.113.40")
        self.assertNotIn("김학생", json.dumps(public_redacted, ensure_ascii=False))
        self.assertIn("만료", self.service.read(
            self.t_alice, "anonymous-displays", {"assignment_id": ["assign_1"]})["expiry_notice"])

        import cloud.learning_ext_compare as learning_module
        from cloud import rate_limiter

        rate_limiter.reset_all_rate_limits()
        failure_key = "anonymous-fail:198.51.100.9"
        epoch = time.time()
        self.db.collection("rateLimits").document(
            rate_limiter._rate_doc_id(failure_key)).set({
                "attempts": [epoch, epoch], "updated_at": epoch})
        with patch.object(learning_module, "ANONYMOUS_RATE_MAX_FAILURES", 2):
            with self.assertRaises(IdentityError) as blocked:
                self.service.public_anonymous_compare("x" * 40, "198.51.100.9")
            self.assertEqual(blocked.exception.status, 429)
        rate_limiter.reset_all_rate_limits()

        limited_display = self.service.write(self.t_alice, "anonymous-display-create", {
            "assignment_id": "assign_1", "student_ids": ["s_charlie"], "expires_minutes": 15,
        })
        with patch.object(learning_module, "ANONYMOUS_RATE_MAX_REQUESTS", 2):
            self.service.public_anonymous_compare(limited_display["token"], "203.0.113.41")
            self.service.public_anonymous_compare(limited_display["token"], "203.0.113.41")
            with self.assertRaises(IdentityError) as limited:
                self.service.public_anonymous_compare(limited_display["token"], "203.0.113.41")
            self.assertEqual(limited.exception.status, 429)
        rate_limiter.reset_all_rate_limits()

        with self.assertRaises(IdentityError):
            self.service.write(self.t_alice, "anonymous-display-create", {
                "assignment_id": "assign_1", "student_ids": ["s_charlie"],
                "redact_terms": ["가" * 51]})
        with self.assertRaises(IdentityError):
            self.service.write(self.t_alice, "anonymous-display-create", {
                "assignment_id": "assign_1", "student_ids": ["s_charlie"],
                "redact_terms": ["가"] * 21})

        from cloud.learning_routes import dispatch_learning_route
        class Settings:
            public_origin = "https://synthetic-school.invalid"
        class Handler:
            command = "GET"
            headers = {}
            def __init__(self, path):
                self.path = path
            def send_json(self, status, value, headers=()):
                self.status = status
                self.value = value
                self.headers_out = dict(headers)
            def identity_error(self, error):
                self.status = getattr(error, "status", 503)
                self.value = {"error": str(error)}
        fresh = self.service.write(self.t_alice, "anonymous-display-create", {
            "assignment_id": "assign_1", "student_ids": ["s_charlie"], "expires_minutes": 15,
        })
        handler = Handler("/api/essay/public-anonymous-compare?token=" + fresh["token"])
        self.assertTrue(dispatch_learning_route(
            handler, "/api/essay/public-anonymous-compare", settings=Settings,
            identity_provider=lambda: None, learning_provider=lambda: self.service))
        self.assertEqual(handler.status, 200)
        self.assertEqual(handler.value["title"], fresh["title"])
        self.assertEqual(handler.headers_out.get("Cache-Control"), "no-store")
        missing = Handler("/api/essay/public-anonymous-compare?token=missing")
        self.assertTrue(dispatch_learning_route(
            missing, "/api/essay/public-anonymous-compare", settings=Settings,
            identity_provider=lambda: None, learning_provider=lambda: self.service))
        self.assertEqual(missing.status, 404)
        post = Handler("/api/essay/public-anonymous-compare")
        post.command = "POST"
        self.assertFalse(dispatch_learning_route(
            post, "/api/essay/public-anonymous-compare", settings=Settings,
            identity_provider=lambda: None, learning_provider=lambda: self.service))


    # --------------------------------------------------------------------------
    # Scenario 17: A11 video prompts / A12 worksheet annotations
    # --------------------------------------------------------------------------
    def test_scenario_17_video_prompts_and_worksheet_annotations(self):
        with self.assertRaises(IdentityError):
            self.service.write(self.t_alice, "video-activity-save", {
                "class_id": "class_1", "title": "증발 영상",
                "video_url": "https://school.example/video.mp4", "rights_confirmed": False,
                "prompts": [{"position_seconds": 30, "prompt": "무엇이 보이나요?"}]})
        for url in ("http://school.example/video.mp4", "javascript:alert(1)",
                    "https://user:pass@school.example/v.mp4"):
            with self.subTest(url=url), self.assertRaises(IdentityError):
                self.service.write(self.t_alice, "video-activity-save", {
                    "class_id": "class_1", "title": "증발 영상", "video_url": url,
                    "rights_confirmed": True,
                    "prompts": [{"position_seconds": 30, "prompt": "무엇이 보이나요?"}]})
        with self.assertRaises(IdentityError):
            self.service.write(self.t_bob, "video-activity-save", {
                "class_id": "class_1", "title": "증발 영상",
                "video_url": "https://school.example/video.mp4", "rights_confirmed": True,
                "prompts": [{"position_seconds": 30, "prompt": "무엇이 보이나요?"}]})

        created = self.service.write(self.t_alice, "video-activity-save", {
            "class_id": "class_1", "title": "증발 영상 관찰",
            "video_url": "https://school.example/video.mp4", "rights_confirmed": True,
            "prompts": [
                {"position_seconds": 75, "prompt": "75초 장면을 설명하세요."},
                {"position_seconds": 15, "prompt": "처음 장면의 변화를 쓰세요."}]})
        activity = created["activity"]
        self.assertEqual(activity["prompt_version"], 1)
        self.assertEqual([p["position_seconds"] for p in created["prompts"]], [15, 75])

        student_list = self.service.read(self.s_charlie, "video-activities", {})
        self.assertEqual(student_list["role"], "student")
        self.assertEqual([a["id"] for a in student_list["activities"]], [activity["id"]])
        self.assertNotIn("video_url", student_list["activities"][0])
        teacher_list = self.service.read(self.t_alice, "video-activities", {})
        self.assertEqual(teacher_list["activities"][0]["video_url"],
                         "https://school.example/video.mp4")
        self.assertEqual(self.service.read(self.s_eve, "video-activities", {})["activities"], [])
        with self.assertRaises(IdentityError):
            self.service.read(self.t_bob, "video-activity-detail", {"id": [activity["id"]]})
        detail = self.service.read(self.s_charlie, "video-activity-detail", {"id": [activity["id"]]})
        self.assertEqual(detail["activity"]["video_url"], "https://school.example/video.mp4")
        prompt = detail["prompts"][0]
        saved = self.service.write(self.s_charlie, "video-response-save", {
            "activity_id": activity["id"], "prompt_id": prompt["id"], "prompt_version": 1,
            "response": "물이 사라지고 수증기가 보입니다.", "video_position_seconds": 16})
        self.assertEqual(saved["response"]["prompt_version"], 1)
        self.assertEqual(saved["response"]["video_position_seconds"], 16)
        with self.assertRaises(IdentityError) as mismatch:
            self.service.write(self.s_charlie, "video-response-save", {
                "activity_id": activity["id"], "prompt_id": prompt["id"], "prompt_version": 0,
                "response": "이전 질문", "video_position_seconds": 10})
        self.assertEqual(mismatch.exception.status, 409)
        with self.assertRaises(IdentityError):
            self.service.write(self.s_david, "video-response-save", {
                "activity_id": activity["id"], "prompt_id": "vp_" + "0" * 32, "prompt_version": 1,
                "response": "없는 질문", "video_position_seconds": 1})
        updated = self.service.write(self.t_alice, "video-activity-save", {
            "id": activity["id"], "class_id": "class_1", "title": "증발 영상 관찰(수정)",
            "video_url": "https://school.example/video-v2.mp4", "rights_confirmed": True,
            "prompts": [{"id": prompt["id"], "position_seconds": 16,
                         "prompt": "수정된 질문입니다."}]})
        self.assertEqual(updated["activity"]["prompt_version"], 2)
        with self.assertRaises(IdentityError):
            self.service.write(self.s_charlie, "video-response-save", {
                "activity_id": activity["id"], "prompt_id": prompt["id"], "prompt_version": 1,
                "response": "이전 질문 버전", "video_position_seconds": 10})
        teacher_detail = self.service.read(self.t_alice, "video-activity-detail",
                                           {"id": [activity["id"]]})
        self.assertEqual(len(teacher_detail["responses"]), 1)
        self.assertEqual(teacher_detail["responses"][0]["student_name"], "이학생")
        self.assertEqual(teacher_detail["responses"][0]["prompt_version"], 1)
        self.assertNotIn("watch_time", json.dumps(teacher_detail, ensure_ascii=False))

        # A12: attachment is part of the problem and assignment snapshot.
        self.db.collection("attachments").document("att_pdf").set({
            "id": "att_pdf", "owner_id": "t_alice", "problem_id": "prob_sc",
            "name": "증발 활동지.pdf", "mime": "application/pdf",
            "sha256": "a" * 64, "byte_size": 24, "storage_path": "attachments/att_pdf"})
        attachments = [{"id": "att_pdf", "name": "증발 활동지.pdf", "mime": "application/pdf",
                        "sha256": "a" * 64, "bytes": 24}]
        self.db.collection("problems").document("prob_sc").update({"attachments": attachments})
        assignment = self.db.collection("assignments").document("assign_1").get().to_dict()
        assignment["snapshot"]["attachments"] = attachments
        self.db.collection("assignments").document("assign_1").set(assignment)

        annotation = self.service.write(self.t_alice, "worksheet-annotation-save", {
            "attachment_id": "att_pdf", "page": 2, "x": 0.25, "y": 0.5, "kind": "text",
            "body": "이 부분의 관찰 근거를 다시 확인하세요.", "visibility": "student"})
        self.assertEqual(annotation["annotation"]["page"], 2)
        self.assertEqual(annotation["annotation"]["x"], 0.25)
        with self.assertRaises(IdentityError):
            self.service.write(self.t_alice, "worksheet-annotation-save", {
                "attachment_id": "att_pdf", "page": 1, "x": 1.2, "y": 0.5, "kind": "text",
                "body": "범위 밖", "visibility": "student"})
        with self.assertRaises(IdentityError):
            self.service.write(self.s_charlie, "worksheet-annotation-save", {
                "attachment_id": "att_pdf", "assignment_id": "assign_1", "page": 1,
                "x": 0.5, "y": 0.5, "kind": "teacher_feedback",
                "body": "학생이 교사 주석 생성", "visibility": "student"})
        student_view = self.service.read(self.s_charlie, "worksheet-annotations", {
            "attachment_id": ["att_pdf"], "assignment_id": ["assign_1"]})
        self.assertEqual([a["id"] for a in student_view["annotations"]],
                         [annotation["annotation"]["id"]])
        private = self.service.write(self.s_charlie, "worksheet-annotation-save", {
            "attachment_id": "att_pdf", "assignment_id": "assign_1", "page": 1,
            "x": 0.4, "y": 0.6, "kind": "text", "body": "선생님만 보는 내 질문",
            "visibility": "teacher"})
        own_private = self.service.read(self.s_charlie, "worksheet-annotations", {
            "attachment_id": ["att_pdf"], "assignment_id": ["assign_1"]})
        self.assertIn(private["annotation"]["id"], [a["id"] for a in own_private["annotations"]])
        other_view = self.service.read(self.s_david, "worksheet-annotations", {
            "attachment_id": ["att_pdf"], "assignment_id": ["assign_1"]})
        self.assertEqual([a["id"] for a in other_view["annotations"]],
                         [annotation["annotation"]["id"]])
        teacher_view = self.service.read(self.t_alice, "worksheet-annotations", {
            "attachment_id": ["att_pdf"]})
        self.assertEqual(len(teacher_view["annotations"]), 2)
        self.assertIn(private["annotation"]["id"],
                      [a["id"] for a in teacher_view["annotations"]])
        with self.assertRaises(IdentityError):
            self.service.read(self.t_bob, "worksheet-annotations",
                              {"attachment_id": ["att_pdf"]})
        with self.assertRaises(IdentityError):
            self.service.write(self.s_eve, "worksheet-annotation-save", {
                "attachment_id": "att_pdf", "assignment_id": "assign_1", "page": 1,
                "x": 0.1, "y": 0.1, "kind": "text", "body": "다른 반 학생",
                "visibility": "student"})
        self.service.write(self.s_charlie, "worksheet-annotation-delete",
                           {"id": private["annotation"]["id"]})
        self.assertEqual(len(self.service.read(self.t_alice, "worksheet-annotations",
                                               {"attachment_id": ["att_pdf"]})["annotations"]), 1)

    def test_a12_multipage_pdf_and_image_annotations_stay_normalized(self):
        pdf = (b"%PDF-1.4\n"
               b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
               b"2 0 obj << /Type /Pages /Kids [3 0 R 4 0 R 5 0 R] /Count 3 >> endobj\n"
               b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 400] >> endobj\n"
               b"4 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 400] >> endobj\n"
               b"5 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 400] >> endobj\n"
               b"trailer << /Root 1 0 R /Size 6 >>\n%%EOF\n")
        image = b"\x89PNG\r\n\x1a\n" + bytes(range(32))
        self.assertIn(b"/Count 3", pdf)
        rows = []
        for attachment_id, name, mime, content in (
                ("att_multi_pdf", "3쪽 활동지.pdf", "application/pdf", pdf),
                ("att_photo", "활동 사진.png", "image/png", image)):
            digest = hashlib.sha256(content).hexdigest()
            self.materials.blobs[attachment_id] = content
            self.db.collection("attachments").document(attachment_id).set({
                "id": attachment_id, "owner_id": "t_alice", "problem_id": "prob_sc",
                "name": name, "mime": mime, "sha256": digest,
                "byte_size": len(content), "storage_path": f"attachments/{attachment_id}"})
            rows.append({"id": attachment_id, "name": name, "mime": mime,
                         "sha256": digest, "bytes": len(content)})
        self.db.collection("problems").document("prob_sc").update({"attachments": rows})
        assignment = self.db.collection("assignments").document("assign_1").get().to_dict()
        assignment["snapshot"]["attachments"] = rows
        self.db.collection("assignments").document("assign_1").set(assignment)

        visible_ids = []
        for page, x, y in ((1, 0.10, 0.20), (2, 0.50, 0.50), (3, 0.90, 0.80)):
            saved = self.service.write(self.t_alice, "worksheet-annotation-save", {
                "attachment_id": "att_multi_pdf", "page": page, "x": x, "y": y,
                "kind": "text", "body": f"{page}쪽 메모", "visibility": "student"})
            visible_ids.append(saved["annotation"]["id"])
        private = self.service.write(self.t_alice, "worksheet-annotation-save", {
            "attachment_id": "att_multi_pdf", "page": 3, "x": 0.2, "y": 0.3,
            "width": 0.4, "height": 0.25, "kind": "drawing", "body": "3쪽 영역",
            "visibility": "teacher"})
        photo = self.service.write(self.t_alice, "worksheet-annotation-save", {
            "attachment_id": "att_photo", "page": 1, "x": 0.75, "y": 0.4,
            "kind": "text", "body": "사진 메모", "visibility": "student"})

        teacher_view = self.service.read(self.t_alice, "worksheet-annotations",
                                         {"attachment_id": ["att_multi_pdf"]})
        by_page = {}
        for item in teacher_view["annotations"]:
            by_page.setdefault(item["page"], []).append(item)
        self.assertEqual(sorted(by_page), [1, 2, 3])
        self.assertEqual(by_page[1][0]["x"], 0.10)
        self.assertEqual(by_page[2][0]["y"], 0.50)
        self.assertEqual(by_page[3][0]["x"], 0.90)
        self.assertIn(private["annotation"]["id"], [a["id"] for a in by_page[3]])
        self.assertEqual(private["annotation"]["width"], 0.4)
        self.assertEqual(self.service.read(self.t_alice, "worksheet-annotations", {
            "attachment_id": ["att_photo"]})["annotations"][0]["x"], 0.75)
        self.assertEqual(photo["annotation"]["page"], 1)

        student_view = self.service.read(self.s_charlie, "worksheet-annotations",
                                         {"attachment_id": ["att_multi_pdf"],
                                          "assignment_id": ["assign_1"]})
        self.assertEqual([a["id"] for a in student_view["annotations"]], visible_ids)
        self.assertTrue(all(a["visibility"] == "student" for a in student_view["annotations"]))
        self.assertNotIn(private["annotation"]["id"],
                         [a["id"] for a in student_view["annotations"]])
        serialized = json.dumps(teacher_view, ensure_ascii=False)
        self.assertNotIn("content", serialized)
        self.assertNotIn("base64", serialized)
        self.assertEqual(self.materials.blobs["att_multi_pdf"], pdf)

    # --------------------------------------------------------------------------
    # Scenario 18: A17 co-teacher lesson workspace
    # --------------------------------------------------------------------------    def test_scenario_18_co_teacher_lesson_workspace_conflict_history_and_restore(self):
        self.db.collection("teachers").document("t_outsider").set({
            "id": "t_outsider", "uid": "t_outsider", "name": "외부 교사",
            "active": True, "role": "teacher"})
        outsider = {"id": "t_outsider", "role": "teacher"}
        cloned = self.service.write(self.t_alice, "lesson-template-clone",
                                    {"id": BUILTIN_W32_TEMPLATE["id"]})
        template_id = cloned["id"]
        detail = self.service.read(self.t_alice, "lesson-template-detail", {"id": [template_id]})
        self.assertEqual(detail["revision"], 1)
        self.assertEqual(detail["role"], "owner")
        self.assertEqual([t for t in self.service.read(self.t_bob, "lesson-templates", {})
                          if not t["is_builtin"]], [])

        shared = self.service.write(self.t_alice, "lesson-template-share", {
            "id": template_id, "teacher_ids": ["t_bob"]})
        self.assertEqual([e["id"] for e in shared["editors"]], ["t_bob"])
        shared_by_login = self.service.write(self.t_alice, "lesson-template-share", {
            "id": template_id, "teacher_logins": ["bob@school.kr"]})
        self.assertEqual([e["id"] for e in shared_by_login["editors"]], ["t_bob"])
        with self.assertRaises(IdentityError) as missing_login:
            self.service.write(self.t_alice, "lesson-template-share", {
                "id": template_id, "teacher_logins": ["missing@school.kr"]})
        self.assertEqual(missing_login.exception.status, 400)
        bob_list = [t for t in self.service.read(self.t_bob, "lesson-templates", {})
                    if not t["is_builtin"]]
        self.assertEqual(bob_list[0]["role"], "editor")
        self.assertEqual(bob_list[0]["owner_name"], "김선생")
        saved = self.service.write(self.t_bob, "lesson-template-save", {
            "id": template_id, "expected_revision": 1,
            "title": "동료가 함께 고친 수업", "overview": "공동 편집 개요",
            "sessions": detail["sessions"], "ai_promise": detail["ai_promise"]})
        self.assertEqual(saved["template"]["revision"], 2)
        self.assertEqual(saved["template"]["title"], "동료가 함께 고친 수업")
        with self.assertRaises(IdentityError) as conflict:
            self.service.write(self.t_alice, "lesson-template-save", {
                "id": template_id, "expected_revision": 1, "title": "오래된 편집"})
        self.assertEqual(conflict.exception.status, 409)
        with self.assertRaises(IdentityError):
            self.service.write(outsider, "lesson-template-save", {
                "id": template_id, "expected_revision": 2, "title": "권한 없는 편집"})
        with self.assertRaises(IdentityError):
            self.service.write(self.t_bob, "lesson-template-share", {
                "id": template_id, "teacher_ids": ["t_outsider"]})

        # A co-editor may save a flow referencing the owner's material. Materials
        # listing contains only the co-editor's own and the owner's (granted)
        # materials; a third teacher's material is neither listed nor accepted.
        self.db.collection("problems").document("prob_owner").set({
            "id": "prob_owner", "title": "공동 편집 흐름 문제", "author_id": "t_alice",
            "status": "active", "rubrics": [{"id": "r1", "label": "설명", "max_score": 2}]})
        self.db.collection("problems").document("prob_bob").set({
            "id": "prob_bob", "title": "동료 자신의 문제", "author_id": "t_bob",
            "status": "active", "rubrics": [{"id": "r1", "label": "설명", "max_score": 2}]})
        self.db.collection("problems").document("prob_outsider").set({
            "id": "prob_outsider", "title": "외부 교사 문제", "author_id": "t_outsider",
            "status": "active", "rubrics": [{"id": "r1", "label": "설명", "max_score": 2}]})
        materials = self.service.read(self.t_bob, "lesson-template-materials",
                                     {"id": [template_id]})
        material_ids = {item["id"] for item in materials["problems"]}
        self.assertIn("prob_owner", material_ids)
        self.assertIn("prob_bob", material_ids)
        self.assertNotIn("prob_outsider", material_ids)
        flags = {item["id"]: item["owner_material"] for item in materials["problems"]}
        self.assertTrue(flags["prob_owner"])
        self.assertFalse(flags["prob_bob"])
        self.assertEqual(materials["role"], "editor")
        with self.assertRaises(IdentityError) as denied_material:
            self.service.write(self.t_bob, "lesson-flow-save", {
                "id": template_id, "flow": {"version": 1, "steps": [
                    {"kind": "assignment", "problem_id": "prob_outsider"}]}})
        self.assertEqual(denied_material.exception.status, 403)
        self.assertEqual(denied_material.exception.code, "LESSON_FLOW_SOURCE_DENIED")

        flow = self.service.write(self.t_bob, "lesson-flow-save", {
            "id": template_id, "flow": {"version": 1, "steps": [
                {"kind": "assignment", "problem_id": "prob_owner", "label": "도입"},
                {"kind": "assignment", "problem_id": "prob_bob", "label": "동료 자료"}]}})
        self.assertEqual(flow["revision"], 3)

        revisions = self.service.read(self.t_alice, "lesson-template-revisions",
                                      {"id": [template_id]})
        self.assertEqual([item["revision"] for item in revisions["items"]], [3, 2, 1])
        old = next(item for item in revisions["items"] if item["revision"] == 1)
        restored = self.service.write(self.t_alice, "lesson-template-restore", {
            "id": template_id, "revision_id": old["id"], "expected_revision": 3})
        self.assertEqual(restored["revision"], 4)
        final = self.service.read(self.t_alice, "lesson-template-detail", {"id": [template_id]})
        self.assertEqual(final["title"], BUILTIN_W32_TEMPLATE["title"] + " (복사본)")
        with self.assertRaises(IdentityError):
            self.service.write(outsider, "lesson-template-restore", {
                "id": template_id, "revision_id": old["id"], "expected_revision": 4})

        # Revoking the owner's grant removes both template access and the
        # owner-granted material listing.
        self.service.write(self.t_alice, "lesson-template-share", {
            "id": template_id, "teacher_ids": []})
        with self.assertRaises(IdentityError) as revoked:
            self.service.read(self.t_bob, "lesson-template-materials",
                              {"id": [template_id]})
        self.assertEqual(revoked.exception.status, 403)
        with self.assertRaises(IdentityError):
            self.service.read(self.t_bob, "lesson-template-detail", {"id": [template_id]})

    def test_a13_paper_card_tokens_are_opaque_and_confirmation_is_idempotent(self):
        created = self.service.write(self.t_alice, "paper-card-session-create", {
            "class_id": "class_1", "assignment_id": "assign_1"})
        session = created["session"]
        self.assertEqual(session["class_id"], "class_1")
        self.assertEqual(session["assignment_id"], "assign_1")
        self.assertEqual(session["card_count"], 2)
        self.assertEqual(len(created["cards"]), 2)
        card = created["cards"][0]
        self.assertEqual(set(card["payload"]), {"v", "kind", "t"})
        self.assertEqual(card["payload"]["v"], 2)
        self.assertNotIn(card["student_name"], json.dumps(card["payload"], ensure_ascii=False))
        self.assertNotIn(card["student_id"], json.dumps(card["payload"], ensure_ascii=False))

        # The stored session keeps digests only, never the printable token.
        stored = self.db.collection("paperCardSessions").document(session["id"]).get().to_dict()
        self.assertNotIn(card["token"], json.dumps(stored, ensure_ascii=False, default=str))
        index = self.db.collection("paperCardTokens").document(
            hashlib.sha256(card["token"].encode()).hexdigest()).get()
        self.assertTrue(index.exists)
        self.assertEqual(index.to_dict()["class_id"], "class_1")

        detail = self.service.read(self.t_alice, "paper-card-session", {"id": [session["id"]]})
        self.assertEqual(detail["confirmed_count"], 0)
        self.assertNotIn(card["token"], json.dumps(detail, ensure_ascii=False, default=str))
        self.assertEqual(len(detail["cards"]), 2)
        self.assertFalse(any("token" in row and row.get("token") for row in detail["cards"]))

        # Resolving alone does not save or consume anything.
        resolved = self.service.write(self.t_alice, "paper-card-resolve", {
            "session_id": session["id"], "token": card["token"]})
        self.assertEqual(resolved["student_id"], card["student_id"])
        self.assertEqual(self.service.read(self.t_alice, "paper-card-session",
                                           {"id": [session["id"]]})["confirmed_count"], 0)

        payload = {"session_id": session["id"], "token": card["token"],
                   "answer": "A", "idempotency_key": "synthetic-confirm-1"}
        confirmed = self.service.write(self.t_alice, "paper-card-confirm", payload)
        self.assertFalse(confirmed["duplicate"])
        self.assertEqual(confirmed["session"]["confirmed_count"], 1)
        self.assertEqual(confirmed["session"]["used_count"], 1)
        self.assertEqual(confirmed["session"]["counts"], {"A": 1})
        self.assertTrue(self.service.write(self.t_alice, "paper-card-confirm", payload)["duplicate"])
        with self.assertRaises(IdentityError) as used:
            self.service.write(self.t_alice, "paper-card-confirm", {
                **payload, "answer": "B", "idempotency_key": "synthetic-confirm-2"})
        self.assertEqual(used.exception.code, "PAPER_CARD_TOKEN_USED")

    def test_a13_paper_card_rejects_foreign_class_teachers_and_unknown_cards(self):
        created = self.service.write(self.t_alice, "paper-card-session-create",
                                     {"class_id": "class_1"})
        session = created["session"]
        with self.assertRaises(IdentityError) as denied_create:
            self.service.write(self.t_bob, "paper-card-session-create", {"class_id": "class_1"})
        self.assertEqual(denied_create.exception.status, 403)
        with self.assertRaises(IdentityError) as denied_read:
            self.service.read(self.t_bob, "paper-card-session", {"id": [session["id"]]})
        self.assertEqual(denied_read.exception.status, 403)
        with self.assertRaises(IdentityError) as denied_confirm:
            self.service.write(self.t_bob, "paper-card-confirm", {
                "session_id": session["id"], "token": created["cards"][0]["token"],
                "answer": "A"})
        self.assertEqual(denied_confirm.exception.status, 403)

        # A card minted for another class cannot be used in this session.
        foreign = self.service.write(self.t_bob, "paper-card-session-create",
                                     {"class_id": "class_2"})
        with self.assertRaises(IdentityError) as other_class:
            self.service.write(self.t_alice, "paper-card-resolve", {
                "session_id": session["id"], "token": foreign["cards"][0]["token"]})
        self.assertEqual(other_class.exception.code, "PAPER_CARD_OTHER_CLASS")
        with self.assertRaises(IdentityError) as unknown:
            self.service.write(self.t_alice, "paper-card-resolve", {
                "session_id": session["id"], "token": "Z" * 40})
        self.assertEqual(unknown.exception.code, "PAPER_CARD_TOKEN_UNKNOWN")

        # An activity must belong to the selected class.
        self.db.collection("assignments").document("assign_bob").set({
            "id": "assign_bob", "class_id": "class_2", "problem_id": "prob_sc",
            "status": "published", "snapshot": {"title": "다른 반 활동"}})
        with self.assertRaises(IdentityError) as activity:
            self.service.write(self.t_alice, "paper-card-session-create", {
                "class_id": "class_1", "assignment_id": "assign_bob"})
        self.assertEqual(activity.exception.code, "PAPER_CARD_ACTIVITY_NOT_FOUND")

        self.db.collection("classes").document("class_empty").set({
            "id": "class_empty", "name": "빈 반", "owner_id": "t_alice",
            "status": "active", "active": True})
        with self.assertRaises(IdentityError) as empty:
            self.service.write(self.t_alice, "paper-card-session-create",
                               {"class_id": "class_empty"})
        self.assertEqual(empty.exception.code, "PAPER_CARD_EMPTY_ROSTER")
        self.assertEqual(self.service.read(self.t_alice, "paper-card-session",
                                           {"id": [session["id"]]})["confirmed_count"], 0)

class LearningSecurityUnitTests(unittest.TestCase):
    """Bounded conflict/failure injection; never opens Firebase or a socket."""

    setUp = TestFirebaseLearningExtensions.setUp
    _seed_synthetic_data = TestFirebaseLearningExtensions._seed_synthetic_data

    def seed_answer(self, student="s_david", version=1):
        answer_id = f"assign_1__{student}"
        vid = uuid.uuid4().hex
        self.db.collection("answers").document(answer_id).set({
            "id": answer_id, "assignment_id": "assign_1", "student_id": student,
            "current_version": version, "submission_status": "submitted", "grading_status": "ungraded",
        })
        self.db.collection("answerVersions").document(vid).set({
            "id": vid, "answer_id": answer_id, "assignment_id": "assign_1", "version": version,
            "body": f"synthetic submitted version {version}", "submitted_at": self.now.isoformat(),
        })
        return vid

    def prepare_peer(self):
        version = self.seed_answer()
        self.service.assign_peer_pairs(self.t_alice, {"assignment_id": "assign_1"})
        task = self.service.get_peer_review_task(self.s_charlie, "assign_1")
        payload = {"pair_id": task["pair_id"], "feedback_text": "Synthetic peer comment"}
        review = self.service.submit_peer_review(self.s_charlie, payload)
        self.service.moderate_peer_review(self.t_alice, {
            "review_id": review["review_id"], "action": "approve", "teacher_comment": "SECRET TEACHER MEMO",
        })
        return version, task, payload, review["review_id"]

    def test_common_feedback_retries_current_uuid_and_latest_grade(self):
        first = self.seed_answer()
        new_version = []

        def competing_submission():
            vid = self.seed_answer(version=2)
            new_version.append(vid)
            for gid, seconds, feedback, score in (("newest", 1, "Newest grading", 4), ("older", 3, "Old grading", 1)):
                self.db.collection("gradingResults").document(gid).set({
                    "id": gid, "answer_version_id": vid, "answer_id": "assign_1__s_david",
                    "scores": {"r1": score}, "total_score": score, "feedback": feedback,
                    "created_at": self.now - timedelta(seconds=seconds), "confirmed": True, "public": True,
                })

        self.db.before_commit = competing_submission
        result = self.service.save_common_feedback(self.t_alice, {
            "assignment_id": "assign_1", "body": "Common feedback", "request_id": "current-race",
        })
        self.assertEqual(result, {"applied": 1, "public": False})
        grades = [s.to_dict() for s in self.db.collection("gradingResults").stream() if s.id not in {"older", "newest"}]
        self.assertEqual(len(grades), 1)
        self.assertEqual(grades[0]["answer_version_id"], new_version[0])
        self.assertNotEqual(grades[0]["answer_version_id"], first)
        self.assertEqual(grades[0]["scores"], {"r1": 4})
        self.assertTrue(grades[0]["feedback"].startswith("Newest grading"))
        self.assertFalse(grades[0]["public"])
        self.assertFalse(grades[0]["confirmed"])

    def test_common_feedback_concurrent_receipt_is_single_application(self):
        self.seed_answer()
        payload = {"assignment_id": "assign_1", "body": "One application", "request_id": "same-request"}
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: self.service.save_common_feedback(self.t_alice, payload), range(2)))
        self.assertEqual(results, [{"applied": 1, "public": False}] * 2)
        self.assertEqual(len(list(self.db.collection("gradingResults").stream())), 1)
        self.assertEqual(len(list(self.db.collection("commonFeedbackReceipts").stream())), 1)

    def test_common_feedback_commit_failure_rolls_back_all_students_and_receipt(self):
        self.seed_answer("s_charlie")
        self.seed_answer("s_david")
        original = copy.deepcopy(self.db.collection("answers")._docs)
        self.db.fail_commit_after = 2
        with self.assertRaisesRegex(RuntimeError, "synthetic commit failure"):
            self.service.save_common_feedback(self.t_alice, {
                "assignment_id": "assign_1", "body": "Atomic feedback", "request_id": "commit-failure",
            })
        self.assertEqual(self.db.collection("answers")._docs, original)
        for name in ("gradingResults", "commonFeedbackReceipts", "auditLogs"):
            self.assertEqual(list(self.db.collection(name).stream()), [])

    def test_common_feedback_subject_grant_revocation_wins_commit(self):
        self.seed_answer()
        ref = self.db.collection("classTeacherGrants").document("class_1__t_bob")
        ref.set({"actions": ["grade"], "subjects": ["과학"], "revoked": False})
        self.db.before_commit = lambda: ref.update({"revoked": True})
        with self.assertRaises(IdentityError) as error:
            self.service.save_common_feedback(self.t_bob, {
                "assignment_id": "assign_1", "body": "Must not commit", "request_id": "grant-race",
            })
        self.assertEqual(error.exception.status, 403)
        self.assertEqual(list(self.db.collection("gradingResults").stream()), [])

    def test_common_feedback_retries_callback_abort_and_sdk_exhausted_commit_abort(self):
        from google.api_core.exceptions import Aborted
        self.seed_answer()
        original_transaction = self.db.transaction
        attempts = []

        def transaction(max_attempts=5):
            tx = original_transaction(max_attempts=max_attempts)
            attempts.append(tx)
            if len(attempts) == 1:
                def callback_read_abort():
                    raise Aborted("synthetic callback read conflict")
                tx.record_read = callback_read_abort
            elif len(attempts) == 2:
                def commit_abort():
                    raise ValueError("synthetic SDK retry exhausted") from Aborted("synthetic lock timeout")
                tx.commit = commit_abort
            return tx

        with patch.object(self.db, "transaction", side_effect=transaction), patch("cloud.learning_extensions.time.sleep") as backoff:
            result = self.service.save_common_feedback(self.t_alice, {
                "assignment_id": "assign_1", "body": "Retry definite aborts", "request_id": "sdk-abort",
            })
        self.assertEqual(result, {"applied": 1, "public": False})
        self.assertEqual(len(attempts), 3)
        self.assertEqual(backoff.call_count, 2)
        self.assertEqual(len(list(self.db.collection("gradingResults").stream())), 1)
        self.assertEqual(len(list(self.db.collection("commonFeedbackReceipts").stream())), 1)

    def test_contended_transaction_retries_are_bounded_and_do_not_swallow_errors(self):
        from google.api_core.exceptions import Aborted, AlreadyExists, DeadlineExceeded
        for error in (IdentityError("Denied", 403, "CLASS_ACCESS_DENIED"), AlreadyExists("synthetic create conflict"),
                      DeadlineExceeded("synthetic uncertain commit"), RuntimeError("synthetic failure"), ValueError("invalid request")):
            attempts = []
            def fail(tx):
                attempts.append(tx)
                raise error
            with self.subTest(error=type(error).__name__), patch("cloud.learning_extensions.time.sleep") as backoff:
                with self.assertRaises(type(error)):
                    self.service._run_contended_transaction(fail)
                self.assertEqual(len(attempts), 1)
                backoff.assert_not_called()
        attempts = []
        def aborted(tx):
            attempts.append(tx)
            raise Aborted("synthetic persistent contention")
        with patch("cloud.learning_extensions.time.sleep") as backoff:
            with self.assertRaises(Aborted):
                self.service._run_contended_transaction(aborted)
        self.assertEqual(len(attempts), 5)
        self.assertEqual(len({id(tx) for tx in attempts}), 5)
        self.assertEqual(backoff.call_count, 4)

    def test_lesson_open_conflict_leaves_no_tokens_or_second_lesson(self):
        def competing_open():
            self.db.collection("lessons").document("competing").set({
                "class_id": "class_1", "active": True, "closed_at": None,
                "expires_at": self.now + timedelta(minutes=20),
            })
        self.db.before_commit = competing_open
        with self.assertRaises(IdentityError) as error:
            self.service.open_lesson(self.t_alice, {"class_id": "class_1"})
        self.assertEqual(error.exception.code, "LESSON_ACTIVE")
        self.assertEqual(len(list(self.db.collection("lessons").stream())), 1)
        self.assertEqual(list(self.db.collection("lessonEntryTokens").stream()), [])

    def test_parallel_lesson_opens_have_one_winner(self):
        def open_once(_):
            try:
                return self.service.open_lesson(self.t_alice, {"class_id": "class_1"})["id"]
            except IdentityError as error:
                return error.code
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(open_once, range(2)))
        self.assertEqual(results.count("LESSON_ACTIVE"), 1)
        self.assertEqual(len(list(self.db.collection("lessons").stream())), 1)
        self.assertEqual(len(list(self.db.collection("lessonEntryTokens").stream())), 2)

    def test_lesson_open_rollback_and_close_owner_transfer(self):
        self.db.fail_commit_after = 1
        with self.assertRaises(RuntimeError):
            self.service.open_lesson(self.t_alice, {"class_id": "class_1"})
        self.assertEqual(list(self.db.collection("lessons").stream()), [])
        self.assertEqual(list(self.db.collection("lessonEntryTokens").stream()), [])
        opened = self.service.open_lesson(self.t_alice, {"class_id": "class_1"})
        self.db.before_commit = lambda: self.db.collection("classes").document("class_1").update({"owner_id": "t_bob"})
        with self.assertRaises(IdentityError) as error:
            self.service.close_lesson(self.t_alice, {"id": opened["id"]})
        self.assertEqual(error.exception.status, 403)
        self.assertTrue(self.db.collection("lessons").document(opened["id"]).get().to_dict()["active"])
        self.assertTrue(all(s.to_dict()["consumed"] is False for s in self.db.collection("lessonEntryTokens").stream()))

    def test_peer_consent_revocation_blocks_all_student_paths(self):
        _, task, payload, rid = self.prepare_peer()
        for sid in ("s_charlie", "s_david"):
            permission = self.db.collection("studentProcessingPermissions").document(f"class_1__{sid}__peer_review")
            original = permission.get().to_dict()
            permission.update({"state": "withdrawn"})
            operations = (
                lambda: self.service.get_peer_review_task(self.s_charlie, "assign_1"),
                lambda: self.service.submit_peer_review(self.s_charlie, payload),
                lambda: self.service.get_received_peer_reviews(self.s_david, "assign_1"),
                lambda: self.service.report_peer_review(self.s_david, {"review_id": rid}),
            )
            for index, operation in enumerate(operations):
                with self.subTest(student=sid, operation=index), self.assertRaises(IdentityError) as error:
                    operation()
                self.assertEqual(error.exception.code, "PEER_CONSENT_REQUIRED")
            permission.set(original)
        self.assertEqual(self.db.collection("peerReviews").document(rid).get().to_dict()["status"], "approved")
        current = self.service.get_peer_review_task(self.s_charlie, "assign_1")
        rendered = json.dumps(current)
        for secret in ("s_charlie", "s_david", "SECRET TEACHER MEMO", "teacher_comment", "reviewer_id", "reviewee_id"):
            self.assertNotIn(secret, rendered)
        self.assertRegex(task["pair_id"], r"^[0-9a-f]{32}$")

    def test_peer_submit_retries_consent_withdrawal_and_reassignment(self):
        _, _, payload, rid = self.prepare_peer()
        review_ref = self.db.collection("peerReviews").document(rid)
        original = review_ref.get().to_dict()
        permission = self.db.collection("studentProcessingPermissions").document("class_1__s_david__peer_review")
        self.db.before_commit = lambda: permission.update({"state": "withdrawn"})
        with self.assertRaises(IdentityError) as error:
            self.service.submit_peer_review(self.s_charlie, {**payload, "feedback_text": "Changed"})
        self.assertEqual(error.exception.status, 403)
        self.assertEqual(review_ref.get().to_dict(), original)
        permission.update({"state": "allowed"})
        self.db.before_commit = lambda: self.service.assign_peer_pairs(self.t_alice, {"assignment_id": "assign_1"})
        with self.assertRaises(IdentityError) as error:
            self.service.submit_peer_review(self.s_charlie, payload)
        self.assertEqual(error.exception.code, "PAIR_NOT_FOUND")
        self.assertEqual(self.service.get_received_peer_reviews(self.s_david, "assign_1"), [])
        with self.assertRaises(IdentityError):
            self.service.report_peer_review(self.s_david, {"review_id": rid})

    def test_peer_new_answer_hides_old_review_and_requires_new_moderation(self):
        _, _, _, rid = self.prepare_peer()
        self.seed_answer(version=2)
        self.assertEqual(self.service.get_received_peer_reviews(self.s_david, "assign_1"), [])
        task = self.service.get_peer_review_task(self.s_charlie, "assign_1")
        self.assertEqual(task["target_answer_body"], "synthetic submitted version 2")
        self.assertIsNone(task["existing_review"])
        with self.assertRaises(IdentityError) as error:
            self.service.moderate_peer_review(self.t_alice, {"review_id": rid, "action": "approve"})
        self.assertEqual(error.exception.code, "PEER_ANSWER_CHANGED")

    def test_reassignment_retires_legacy_identifying_pairs_without_blocking_new_reviews(self):
        vid = self.seed_answer()
        legacy_pair = "assign_1__s_charlie__s_david"
        self.db.collection("peerReviewPairs").document(legacy_pair).set({
            "id": legacy_pair, "assignment_id": "assign_1", "reviewer_id": "s_charlie", "reviewee_id": "s_david",
        })
        self.db.collection("peerReviews").document("legacy-identifying-review").set({
            "id": "legacy-identifying-review", "pair_id": legacy_pair, "assignment_id": "assign_1",
            "reviewer_id": "s_charlie", "reviewee_id": "s_david", "status": "approved", "answer_version_id": vid,
        })
        with self.assertRaises(IdentityError) as error:
            self.service.get_peer_review_task(self.s_charlie, "assign_1")
        self.assertEqual(error.exception.code, "PEER_REASSIGN_REQUIRED")
        self.service.assign_peer_pairs(self.t_alice, {"assignment_id": "assign_1"})
        self.assertEqual(self.service.get_received_peer_reviews(self.s_david, "assign_1"), [])
        task = self.service.get_peer_review_task(self.s_charlie, "assign_1")
        review = self.service.submit_peer_review(self.s_charlie, {"pair_id": task["pair_id"], "feedback_text": "New anonymous review"})
        self.service.moderate_peer_review(self.t_alice, {"review_id": review["review_id"], "action": "approve"})
        received = self.service.get_received_peer_reviews(self.s_david, "assign_1")
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0]["id"], review["review_id"])
        self.assertNotIn("legacy-identifying-review", json.dumps(received))

    def test_support_profile_has_no_foreign_class_fallback_and_rechecks_membership(self):
        self.db.collection("supportProfiles").document("class_2__s_charlie").set({
            "student_id": "s_charlie", "class_id": "class_2", "preferred_response_mode": "drawing",
        })
        profile = self.service.get_support_profile(self.s_charlie, class_id="class_1")
        self.assertEqual(profile["preferred_response_mode"], "text")
        with self.assertRaises(IdentityError):
            self.service.get_support_profile(self.s_charlie)
        self.db.collection("classMemberships").document("class_1__s_charlie").update({"active": False})
        for actor in (self.s_charlie, self.t_alice):
            with self.assertRaises(IdentityError):
                self.service.get_support_profile(actor, student_id="s_charlie", class_id="class_1")

    def test_voice_list_and_binary_gate_follow_latest_published_grade(self):
        vid = self.seed_answer("s_charlie")
        self.db.collection("answerMedia").document("synthetic_voice").set({
            "assignment_id": "assign_1", "student_id": "s_charlie", "media_type": "voice_feedback",
            "answer_version_id": None,
        })
        self.service.save_voice_feedback(self.t_alice, {
            "assignment_id": "assign_1", "student_id": "s_charlie", "media_id": "synthetic_voice",
            "text_alternative": "Synthetic voice transcript", "answer_version_id": vid,
        })
        # Exercise the main-owned binary authorization helper without Storage/network.
        binary_gate = object.__new__(EvaluationMaterialsService)
        binary_gate.identity, binary_gate.db, binary_gate.assessment = self.identity, self.db, self.assessment
        media = self.db.collection("answerMedia").document("synthetic_voice").get().to_dict()
        self.assertFalse(self.service.get_voice_feedback(self.s_charlie, "assign_1")["has_feedback"])
        with self.assertRaises(IdentityError):
            binary_gate._authorize_student_voice_media(self.s_charlie, "synthetic_voice", media)
        old_grade = {"id": "old-public", "answer_version_id": vid, "answer_id": "assign_1__s_charlie",
                     "confirmed": True, "public": True, "created_at": self.now - timedelta(seconds=2)}
        self.db.collection("gradingResults").document("old-public").set(old_grade)
        self.assertTrue(self.service.get_voice_feedback(self.s_charlie, "assign_1")["has_feedback"])
        binary_gate._authorize_student_voice_media(self.s_charlie, "synthetic_voice", media)
        self.db.collection("gradingResults").document("new-private").set({
            **old_grade, "id": "new-private", "public": False, "created_at": self.now,
        })
        self.assertFalse(self.service.get_voice_feedback(self.s_charlie, "assign_1")["has_feedback"])
        with self.assertRaises(IdentityError):
            binary_gate._authorize_student_voice_media(self.s_charlie, "synthetic_voice", media)
        self.db.collection("gradingResults").document("new-private").update({"public": True})
        self.assertTrue(self.service.get_voice_feedback(self.s_charlie, "assign_1")["has_feedback"])
        self.seed_answer("s_charlie", version=2)
        self.assertFalse(self.service.get_voice_feedback(self.s_charlie, "assign_1")["has_feedback"])
        with self.assertRaises(IdentityError):
            binary_gate._authorize_student_voice_media(self.s_charlie, "synthetic_voice", media)

    def test_voice_supplied_media_ownership_type_version_and_membership_denied(self):
        vid = self.seed_answer("s_charlie")
        payload = {"assignment_id": "assign_1", "student_id": "s_charlie", "text_alternative": "Accessible feedback",
                   "answer_version_id": vid, "media_id": "bad-media"}
        media = {"assignment_id": "assign_1", "student_id": "s_charlie", "media_type": "voice_feedback", "answer_version_id": vid}
        for bad in ({"assignment_id": "other-assignment"}, {"student_id": "s_david"},
                    {"media_type": "voice_answer"}, {"answer_version_id": "old-version"}):
            with self.subTest(media=bad):
                self.db.collection("answerMedia").document("bad-media").set({**media, **bad})
                with self.assertRaises(IdentityError) as error:
                    self.service.save_voice_feedback(self.t_alice, payload)
                self.assertEqual(error.exception.status, 403)
        self.assertEqual(list(self.db.collection("voiceFeedbacks").stream()), [])
        with self.assertRaises(IdentityError):
            self.service.save_voice_feedback(self.t_alice, {**payload, "media_id": None, "answer_version_id": "wrong-version"})
        self.db.collection("classMemberships").document("class_1__s_charlie").update({"active": False})
        with self.assertRaises(IdentityError):
            self.service.save_voice_feedback(self.t_alice, {**payload, "media_id": None})
        with self.assertRaises(IdentityError):
            self.service.get_voice_feedback(self.s_charlie, "assign_1")

    def seed_extension_assignment(self, assignment_id, due_at):
        self.db.collection("assignments").document(assignment_id).set({
            "id": assignment_id, "class_id": "class_1", "problem_id": "prob_sc",
            "status": "published", "due_at": due_at,
            "snapshot": {"id": "prob_sc", "title": "증발 실험", "subject": "과학",
                         "evaluation_mode": "score", "rubrics": [{"id": "r1", "label": "관찰", "max_score": 5}]},
        })

    def test_extension_is_scoped_to_one_assignment_and_preserves_resubmission(self):
        data = AssessmentDataService(self.identity)
        self.db.collection("assignments").document("assign_1").update({"due_at": "2029-01-01T00:00:00+00:00"})
        self.seed_extension_assignment("assign_b", "2029-02-01T00:00:00+00:00")

        # A legacy support-profile date must no longer extend any assignment.
        self.db.collection("supportProfiles").document("class_1__s_charlie").set({
            "class_id": "class_1", "student_id": "s_charlie",
            "preferred_response_mode": "text", "extended_due_at": "2035-01-01T00:00:00+00:00",
        })
        legacy = data.get_assignment_detail(self.s_charlie, "assign_1")["assignment"]
        self.assertEqual(legacy["due_at"], "2029-01-01T00:00:00+00:00")
        self.assertNotIn("extended_due_at", legacy)
        self.assertNotIn("has_extension", legacy)

        # Extending assignment_1 leaves assignment_b untouched for the same student.
        data.exception(self.t_alice, {"assignment_id": "assign_1", "student_id": "s_charlie",
                                      "due_at": "2031-06-01T00:00:00+00:00"})
        a = data.get_assignment_detail(self.s_charlie, "assign_1")["assignment"]
        b = data.get_assignment_detail(self.s_charlie, "assign_b")["assignment"]
        self.assertEqual(a["due_at"], "2031-06-01T00:00:00+00:00")
        self.assertTrue(a["has_extension"])
        self.assertEqual(b["due_at"], "2029-02-01T00:00:00+00:00")
        self.assertNotIn("has_extension", b)

        # A due-date-only update must keep an existing resubmission permission.
        data.exception(self.t_alice, {"assignment_id": "assign_1", "student_id": "s_charlie",
                                      "allow_resubmission": True})
        data.exception(self.t_alice, {"assignment_id": "assign_1", "student_id": "s_charlie",
                                      "due_at": "2032-01-01T00:00:00+00:00"})
        ex = self.db.collection("assignmentExceptions").document("assign_1__s_charlie").get().to_dict()
        self.assertTrue(ex["allow_resubmission"])
        self.assertEqual(ex["due_at"], "2032-01-01T00:00:00+00:00")

        # Support-profile preference updates never alter assignment exceptions.
        self.service.save_support_profile(self.t_alice, {
            "class_id": "class_1", "student_id": "s_charlie", "preferred_response_mode": "drawing",
            "extended_due_at": "2036-01-01T00:00:00+00:00",
        })
        self.assertEqual(self.db.collection("assignmentExceptions").document("assign_1__s_charlie").get().to_dict(), ex)
        profile = self.service.get_support_profile(self.t_alice, student_id="s_charlie", class_id="class_1")
        self.assertEqual(profile["preferred_response_mode"], "drawing")

    def test_legacy_support_due_no_longer_bypasses_answer_deadline(self):
        data = AssessmentDataService(self.identity)
        self.db.collection("assignments").document("assign_b").set({
            "id": "assign_b", "class_id": "class_1", "problem_id": "prob_sc",
            "status": "published", "due_at": "2000-01-01T00:00:00+00:00", "allow_late": False,
            "snapshot": {"id": "prob_sc", "title": "증발 실험", "subject": "과학",
                         "evaluation_mode": "score", "rubrics": [{"id": "r1", "label": "관찰", "max_score": 5}]},
        })
        self.db.collection("supportProfiles").document("class_1__s_charlie").set({
            "class_id": "class_1", "student_id": "s_charlie",
            "extended_due_at": "2035-01-01T00:00:00+00:00",
        })
        with self.assertRaises(IdentityError) as error:
            data.save_answer(self.s_charlie, {"assignment_id": "assign_b", "body": "연장 시도",
                                              "submit": True, "expected_version": 0})
        self.assertEqual(error.exception.code, "DEADLINE_EXCEEDED")

        # An explicit assignment exception still extends only that assignment.
        data.exception(self.t_alice, {"assignment_id": "assign_b", "student_id": "s_charlie",
                                      "due_at": "2035-01-01T00:00:00+00:00"})
        result = data.save_answer(self.s_charlie, {"assignment_id": "assign_b", "body": "연장 시도",
                                                   "submit": True, "expected_version": 0})
        self.assertEqual(result["status"], "submitted")

    def test_legacy_support_due_no_longer_bypasses_revision_deadline(self):
        data = AssessmentDataService(self.identity)
        self.seed_answer("s_charlie")
        self.db.collection("assignments").document("assign_1").update({
            "due_at": "2000-01-01T00:00:00+00:00", "allow_late": False,
        })
        self.db.collection("supportProfiles").document("class_1__s_charlie").set({
            "class_id": "class_1", "student_id": "s_charlie",
            "extended_due_at": "2035-01-01T00:00:00+00:00",
        })
        self.db.collection("assignmentExceptions").document("assign_1__s_charlie").set({
            "assignment_id": "assign_1", "student_id": "s_charlie", "allow_resubmission": True,
        })
        with self.assertRaises(IdentityError) as error:
            data.submit_revision(self.s_charlie, {"assignment_id": "assign_1", "body": "고쳐 쓰기",
                                                  "reason": "이유"})
        self.assertEqual(error.exception.code, "DEADLINE_EXCEEDED")

    def test_voice_feedback_decoded_size_cap(self):
        self.seed_answer("s_charlie")
        over = base64.b64encode(b"\x00" * (MAX_VOICE_MEDIA_BYTES + 1)).decode("ascii")
        with self.assertRaises(IdentityError) as error:
            self.service.save_voice_feedback(self.t_alice, {
                "assignment_id": "assign_1", "student_id": "s_charlie",
                "text_alternative": "대체 텍스트", "audio_base64": over,
            })
        self.assertEqual(error.exception.status, 413)
        self.assertEqual(error.exception.code, "MEDIA_TOO_LARGE")
        self.assertEqual(list(self.db.collection("voiceFeedbacks").stream()), [])

        near = base64.b64encode(b"\x00" * MAX_VOICE_MEDIA_BYTES).decode("ascii")
        self.assertGreater(len(near), MAX_VOICE_MEDIA_BYTES)
        result = self.service.save_voice_feedback(self.t_alice, {
            "assignment_id": "assign_1", "student_id": "s_charlie",
            "text_alternative": "대체 텍스트", "audio_base64": near,
        })
        self.assertEqual(result["status"], "saved")
        self.assertTrue(result["media_id"])

    def test_ai_promise_cross_class_and_role_denied(self):
        for actor in (self.s_eve, self.t_bob, {"id": "intruder", "role": "guest"}):
            with self.subTest(actor=actor["id"]), self.assertRaises(IdentityError):
                self.service.get_ai_promise(actor, "class_1")

    def import_package(self, package):
        package = copy.deepcopy(package)
        package.pop("manifest", None)
        package["manifest"] = {"sha256": hashlib.sha256(json.dumps(
            package, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()}
        preview = self.service.preview_problem_package(self.t_alice, package)
        return self.service.import_problem_package(self.t_alice, {
            "package": package, "preview_hash": preview["preview_hash"], "reviewed": True,
        })

    def test_import_is_canonical_draft_without_foreign_ids_or_approvals(self):
        package = {
            "format": "think-grow-package/v1", "problem": {"title": "Imported", "subject": "과학", "body": "Synthetic body", "grade": "4"},
            "rubrics": [{"label": "Evidence", "max_score": 5, "student_description": "Explain observations"}],
            "learning_spec": {"standards": [{"id": "FOREIGN-STANDARD", "release_id": "FOREIGN-RELEASE"}],
                              "review": {key: True for key in ("alignment", "language", "evidence", "fairness")},
                              "scaffold": {"keywords": ["water"], "approved": True}},
        }
        imported = self.import_package(package)
        self.assertEqual(imported["status"], "draft")
        self.assertEqual(imported["grade"], "4")
        self.assertEqual(imported["learning"]["standards"], [])
        self.assertTrue(all(value is False for value in imported["learning"]["review"].values()))
        self.assertFalse(imported["learning"]["scaffold"]["approved"])
        self.assertNotIn("FOREIGN", json.dumps(imported))
        for invalid in (True, "5", 1.5, -1, 1001):
            with self.subTest(max_score=invalid):
                bad = copy.deepcopy(package)
                bad["rubrics"][0]["max_score"] = invalid
                before = len(list(self.db.collection("problems").stream()))
                with self.assertRaises(IdentityError):
                    self.import_package(bad)
                self.assertEqual(len(list(self.db.collection("problems").stream())), before)


    def test_CALHOLI_academic_schedules_are_date_only_and_teacher_only(self):
        def save(**overrides):
            payload = {"class_id": "class_1", "kind": "academic", "title": "여름방학",
                       "academic_type": "vacation", "starts_on": "2026-07-24", "ends_on": "2026-08-16"}
            payload.update(overrides)
            return self.service.write(self.t_alice, "schedule-save", payload)

        def status(**overrides):
            with self.assertRaises(IdentityError) as caught:
                save(**overrides)
            return caught.exception.status

        vacation = save()["entry"]
        self.assertEqual((vacation["kind"], vacation["academic_type"]), ("academic", "vacation"))
        self.assertEqual((vacation["starts_on"], vacation["ends_on"]), ("2026-07-24", "2026-08-16"))
        for name in ("starts_at", "ends_at", "weekday", "period", "start_time", "end_time"):
            self.assertIsNone(vacation[name])
        one_day = save(title="개교기념일", academic_type="anniversary", starts_on="2026-10-05", ends_on=None)["entry"]
        self.assertEqual(one_day["ends_on"], "2026-10-05")
        self.assertEqual(status(starts_on="2026-08-16", ends_on="2026-07-24"), 400)
        self.assertEqual(status(starts_on="2026-01-01", ends_on="2026-05-01"), 400)
        self.assertEqual(save(title="딱 120일", starts_on="2026-01-01", ends_on="2026-04-30")["entry"]["ends_on"], "2026-04-30")
        self.assertEqual(status(title="틀린 종류", academic_type="holiday"), 400)
        self.assertEqual(status(), 409)
        with self.assertRaises(IdentityError):
            self.service.write(self.t_bob, "schedule-save", {
                "class_id": "class_1", "kind": "academic", "title": "침입",
                "academic_type": "other", "starts_on": "2026-10-05"})
        teacher = self.service.read(self.t_alice, "schedules", {"class_id": ["class_1"]})
        self.assertEqual(len([e for e in teacher["entries"] if e["kind"] == "academic"]), 3)
        self.assertIn("academic", teacher["limits"]["kinds"])
        student = self.service.read(self.s_charlie, "schedules", {})
        self.assertEqual([e for e in student["entries"] if e["kind"] == "academic"], [])
        self.assertNotIn("academic", student["limits"]["kinds"])

    def test_A03_weekly_timetable_and_dated_schedules_are_class_scoped(self):
        slot = self.service.write(self.t_alice, "schedule-save", {
            "class_id": "class_1", "kind": "timetable", "title": "과학",
            "weekday": 1, "period": 3, "start_time": "09:50", "end_time": "10:30",
        })
        self.assertEqual(slot["entry"]["class_name"], "4학년 1반")
        dated = self.service.write(self.t_alice, "schedule-save", {
            "class_id": "class_1", "kind": "inquiry", "title": "물의 여행",
            "starts_at": "2026-10-26T01:00:00Z", "ends_at": "2026-10-26T02:00:00Z",
            "activity_id": "inq_1", "notes": "준비물: 비커",
        })
        self.assertEqual(dated["entry"]["starts_at"], "2026-10-26T01:00:00+00:00")
        game = self.service.write(self.t_alice, "schedule-save", {
            "class_id": "class_1", "kind": "game", "title": "분류 게임",
            "starts_at": "2026-10-27T05:00:00+09:00", "activity_id": "game_1",
        })
        self.assertEqual(game["entry"]["starts_at"], "2026-10-26T20:00:00+00:00")

        teacher_view = self.service.read(self.t_alice, "schedules", {"class_id": ["class_1"]})
        self.assertEqual(len(teacher_view["entries"]), 3)
        student_view = self.service.read(self.s_charlie, "schedules", {})
        self.assertEqual(len(student_view["entries"]), 3)
        self.assertEqual({entry["class_id"] for entry in student_view["entries"]}, {"class_1"})
        self.assertNotIn("owner_id", student_view["entries"][0])
        self.assertEqual(self.service.read(self.s_eve, "schedules", {})["entries"], [])

        with self.assertRaises(IdentityError):
            self.service.write(self.t_bob, "schedule-save", {
                "class_id": "class_1", "kind": "timetable", "title": "침입",
                "weekday": 2, "period": 1,
            })
        with self.assertRaises(IdentityError):
            self.service.read(self.t_bob, "schedules", {"class_id": ["class_1"]})
        with self.assertRaises(IdentityError):
            self.service.read(self.s_eve, "schedules", {"class_id": ["class_1"]})

        with self.assertRaises(IdentityError):
            self.service.write(self.t_alice, "schedule-save", {
                "class_id": "class_1", "kind": "timetable", "title": "중복",
                "weekday": 1, "period": 3,
            })
        with self.assertRaises(IdentityError):
            self.service.write(self.t_alice, "schedule-save", {
                "class_id": "class_1", "kind": "game", "title": "중복 게임",
                "starts_at": "2026-10-26T20:00:00Z", "activity_id": "game_1",
            })
        with self.assertRaises(IdentityError):
            self.service.write(self.t_alice, "schedule-save", {
                "class_id": "class_1", "kind": "activity", "title": "날짜 없음",
            })
        with self.assertRaises(IdentityError):
            self.service.write(self.t_alice, "schedule-save", {
                "class_id": "class_1", "kind": "activity", "title": "시간대 없음",
                "starts_at": "2026-10-26T01:00:00",
            })

        updated = self.service.write(self.t_alice, "schedule-save", {
            "id": slot["id"], "class_id": "class_1", "kind": "timetable",
            "title": "과학 심화", "weekday": 1, "period": 3,
            "start_time": "09:50", "end_time": "10:30",
        })
        self.assertEqual(updated["entry"]["title"], "과학 심화")
        self.service.write(self.t_alice, "schedule-delete",
                           {"class_id": "class_1", "id": game["id"]})
        self.assertEqual(len(self.service.read(self.t_alice, "schedules", {})["entries"]), 2)


if __name__ == "__main__":
    unittest.main()
