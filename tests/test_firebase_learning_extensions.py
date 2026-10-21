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
import json
import time
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from cloud.identity import IdentityError, _digest, _email_key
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
        if grant.get("revoked") is True:
            raise IdentityError("이 학급 또는 작업의 권한이 없거나 종료되었습니다.", 403, "CLASS_ACCESS_DENIED")

        expires = grant.get("expires_at")
        if expires is not None:
            ts = expires.timestamp() if isinstance(expires, datetime) else float(expires)
            if ts <= time.time():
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


if __name__ == "__main__":
    unittest.main()
