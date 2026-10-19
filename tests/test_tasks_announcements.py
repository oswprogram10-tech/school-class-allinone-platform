"""Synthetic tests for General Tasks (일반 과제) and Announcements (알림장).

Covers:
- Local SQLite (서버.essay_service) and Cloud Firestore (cloud.tasks_announcements).
- Multi-teacher / multi-class strict isolation.
- Target selection ('all' vs 'selected') and cross-class target prevention.
- Student task completion lifecycle, idempotency, and optimistic concurrency (409 conflict).
- Teacher verification, revision requests with notes, and re-completion cycle.
- Teacher exemption and cancellation with audited reasons.
- Student privilege enforcement and tampering prevention.
- Announcements publishing, automatic version increments, student acknowledgments, and recheck tracking.
- Zero side-effects on essay answer versions, scores, rubrics, and attendance.
- Cloud HTTP route dispatch and Origin security verification.
"""
import copy
import io
import json
import pathlib
import tempfile
import threading
import time
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path

from 서버.essay_service import EssayService, EssayError
from cloud.identity import IdentityError
from cloud.tasks_announcements import TasksAnnouncementsService
from cloud.tasks_announcements_routes import dispatch_tasks_announcements_route

ROOT = Path(__file__).resolve().parents[1]


# ==============================================================================
# In-Memory Firestore Mock for Cloud Tests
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

    def update(self, data):
        self.col_ref._update_data(self.id, data)

    def delete(self):
        self.col_ref._delete_data(self.id)


class MockQuery:
    def __init__(self, col_ref, filters=None):
        self.col_ref = col_ref
        self.filters = filters or []

    def where(self, field, op, value):
        new_filters = list(self.filters)
        new_filters.append((field, op, value))
        return MockQuery(self.col_ref, new_filters)

    def stream(self, transaction=None):
        for doc_id, data in list(self.col_ref._docs.items()):
            match = True
            for field, op, val in self.filters:
                doc_val = data.get(field)
                if op == "==":
                    if doc_val != val:
                        match = False
                        break
                elif op == "in":
                    if doc_val not in val:
                        match = False
                        break
            if match:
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


class MockIdentityService:
    def __init__(self, db):
        self.db = db
        self._sessions = {}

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
                    raise IdentityError("과제 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409, "CONCURRENCY_CONFLICT")
            return wrapper
        return dec

    def session(self, cookie):
        if cookie in self._sessions:
            return self._sessions[cookie]
        raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

    def authorize_teacher_class(self, uid, class_id, action="read", subject=None, roster=False):
        teacher_doc = self.db.collection("teachers").document(uid).get()
        if not teacher_doc.exists:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        teacher = teacher_doc.to_dict() or {}
        if teacher.get("active") is not True:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")

        room_doc = self.db.collection("classes").document(class_id).get()
        if not room_doc.exists:
            raise IdentityError("활성 학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        room = room_doc.to_dict() or {}
        if room.get("active") is not True:
            raise IdentityError("활성 학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")

        if room.get("owner_id") == teacher.get("id", uid):
            return room
        raise IdentityError("학급 또는 작업 권한을 확인해 주세요.", 403, "CLASS_ACCESS_DENIED")

    def authorize_student_class(self, student_id, class_id):
        student_doc = self.db.collection("students").document(student_id).get()
        if not student_doc.exists or (student_doc.to_dict() or {}).get("active") is not True:
            raise IdentityError("학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")

        member_doc = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
        if not member_doc.exists or (member_doc.to_dict() or {}).get("active") is not True:
            raise IdentityError("현재 학급의 학생 계정이 아닙니다.", 403, "CLASS_ACCESS_DENIED")

        room_doc = self.db.collection("classes").document(class_id).get()
        if not room_doc.exists or (room_doc.to_dict() or {}).get("active") is not True:
            raise IdentityError("현재 학급의 학생 계정이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
        return student_doc.to_dict()


# ==============================================================================
# Local SQLite Tests
# ==============================================================================

class LocalTasksAnnouncementsTests(unittest.TestCase):
    def setUp(self):
        (ROOT / "tests" / "tmp").mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / "tests" / "tmp")
        self.db_path = Path(self.temp.name) / "test_tasks.sqlite3"
        self.store = EssayService(self.db_path)

        # 2 Teachers
        self.store.create_user("teacher_1", "teacher", "교사 1")
        self.store.create_user("teacher_2", "teacher", "교사 2")

        # 2 Classes
        self.class_1 = self.store.new_class("teacher_1", {"name": "5학년 1반", "grade": "5", "section": "1"})["id"]
        self.class_2 = self.store.new_class("teacher_2", {"name": "5학년 2반", "grade": "5", "section": "2"})["id"]

        # Students in Class 1
        self.s1_1 = self.store.student("teacher_1", {"class_id": self.class_1, "name": "김하나", "number": "1"})["id"]
        self.s1_2 = self.store.student("teacher_1", {"class_id": self.class_1, "name": "이둘", "number": "2"})["id"]

        # Student in Class 2
        self.s2_1 = self.store.student("teacher_2", {"class_id": self.class_2, "name": "박셋", "number": "1"})["id"]

    def tearDown(self):
        self.temp.cleanup()

    def test_01_local_cross_class_isolation(self):
        # Teacher 1 creates a task in Class 1
        task = self.store.save_general_task("teacher_1", {
            "class_id": self.class_1,
            "title": "과학 관찰 일지 준비",
            "description": "식물 관찰 준비물을 챙겨오세요.",
            "target_type": "all",
            "status": "published",
        })
        task_id = task["id"]

        # Teacher 2 tries to access/modify Class 1 task
        with self.assertRaises(EssayError) as ctx:
            self.store.get_general_tasks("teacher_2", class_id=self.class_1)
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(EssayError) as ctx:
            self.store.get_general_task_records("teacher_2", task_id)
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(EssayError) as ctx:
            self.store.set_general_task_status("teacher_2", {"id": task_id, "status": "archived"})
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(EssayError) as ctx:
            self.store.verify_general_task_record("teacher_2", {"task_id": task_id, "student_id": self.s1_1})
        self.assertEqual(ctx.exception.status, 403)

        # Student 2 from Class 2 cannot view or complete Class 1 task
        s2_tasks = self.store.get_general_tasks(self.s2_1)
        self.assertNotIn(task_id, [t["id"] for t in s2_tasks])

        with self.assertRaises(EssayError) as ctx:
            self.store.complete_general_task(self.s2_1, {"task_id": task_id})
        self.assertEqual(ctx.exception.status, 403)

        # Teacher 1 creates announcement in Class 1
        ann = self.store.save_announcement("teacher_1", {
            "class_id": self.class_1,
            "title": "현장학습 동의서 제출",
            "content": "내일까지 동의서를 제출해 주세요.",
            "status": "published",
        })
        ann_id = ann["id"]

        # Teacher 2 cannot view/edit Class 1 announcement
        with self.assertRaises(EssayError) as ctx:
            self.store.get_announcements("teacher_2", class_id=self.class_1)
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(EssayError) as ctx:
            self.store.get_announcement_reads("teacher_2", ann_id)
        self.assertEqual(ctx.exception.status, 403)

        # Student 2 cannot acknowledge Class 1 announcement
        with self.assertRaises(EssayError) as ctx:
            self.store.acknowledge_announcement(self.s2_1, {"announcement_id": ann_id})
        self.assertEqual(ctx.exception.status, 403)

    def test_02_local_target_selection_filtering(self):
        # Teacher creates task targeted only to s1_1
        task_sel = self.store.save_general_task("teacher_1", {
            "class_id": self.class_1,
            "title": "도서관 도우미 활동",
            "target_type": "selected",
            "target_student_ids": [self.s1_1],
            "status": "published",
        })
        task_sel_id = task_sel["id"]

        # s1_1 sees the task
        tasks_s1 = self.store.get_general_tasks(self.s1_1)
        self.assertIn(task_sel_id, [t["id"] for t in tasks_s1])

        # s1_2 does NOT see the task
        tasks_s2 = self.store.get_general_tasks(self.s1_2)
        self.assertNotIn(task_sel_id, [t["id"] for t in tasks_s2])

        # s1_2 cannot complete the task
        with self.assertRaises(EssayError) as ctx:
            self.store.complete_general_task(self.s1_2, {"task_id": task_sel_id})
        self.assertEqual(ctx.exception.status, 403)

        # Attempting to assign to a student from another class raises 403
        with self.assertRaises(EssayError) as ctx:
            self.store.save_general_task("teacher_1", {
                "class_id": self.class_1,
                "title": "부당 배정 시도",
                "target_type": "selected",
                "target_student_ids": [self.s2_1],
                "status": "published",
            })
        self.assertEqual(ctx.exception.status, 403)

    def test_03_local_task_completion_lifecycle_idempotency_concurrency(self):
        task = self.store.save_general_task("teacher_1", {
            "class_id": self.class_1,
            "title": "수학 익힘책 42쪽 풀기",
            "target_type": "all",
            "status": "published",
        })
        task_id = task["id"]

        # 1. Student completes task
        res1 = self.store.complete_general_task(self.s1_1, {"task_id": task_id})
        self.assertEqual(res1["status"], "completed")
        self.assertFalse(res1["already_completed"])
        first_revision = res1["revision"]

        # 2. Duplicate completion submission -> idempotent, returns already_completed=True
        res2 = self.store.complete_general_task(self.s1_1, {"task_id": task_id})
        self.assertEqual(res2["status"], "completed")
        self.assertTrue(res2["already_completed"])
        self.assertEqual(res2["revision"], first_revision)

        # 3. Optimistic concurrency check with mismatched expected_revision
        with self.assertRaises(EssayError) as ctx:
            self.store.complete_general_task(self.s1_1, {
                "task_id": task_id,
                "expected_revision": 999,
            })
        self.assertEqual(ctx.exception.status, 409)

        # 4. Teacher requests revision while completed
        rev_res = self.store.request_general_task_revision("teacher_1", {
            "task_id": task_id,
            "student_id": self.s1_1,
            "revision_note": "풀이 과정을 자세히 적어주세요.",
        })
        self.assertEqual(rev_res["status"], "needs_revision")
        self.assertEqual(rev_res["revision_note"], "풀이 과정을 자세히 적어주세요.")

        # 5. Student re-completes task
        res3 = self.store.complete_general_task(self.s1_1, {"task_id": task_id})
        self.assertEqual(res3["status"], "completed")

        # 6. Teacher verifies completion
        ver_res = self.store.verify_general_task_record("teacher_1", {
            "task_id": task_id,
            "student_id": self.s1_1,
        })
        self.assertEqual(ver_res["status"], "verified")
        self.assertIsNotNone(ver_res["verified_at"])

        # 7. Directly requesting revision on verified record is rejected (400)
        with self.assertRaises(EssayError) as ctx:
            self.store.request_general_task_revision("teacher_1", {
                "task_id": task_id,
                "student_id": self.s1_1,
                "revision_note": "재확인 요청",
            })
        self.assertEqual(ctx.exception.status, 400)

        # 8. Teacher reopens verified task with reason
        reopen_res = self.store.reopen_general_task_record("teacher_1", {
            "task_id": task_id,
            "student_id": self.s1_1,
            "status": "needs_revision",
            "reason": "풀이 누락 발견으로 재검토 필요",
            "revision_note": "5번 문항 풀이 누락",
        })
        self.assertEqual(reopen_res["status"], "needs_revision")
        self.assertIsNone(reopen_res["verified_at"])

        # 9. Student re-completes reopened task
        res4 = self.store.complete_general_task(self.s1_1, {"task_id": task_id})
        self.assertEqual(res4["status"], "completed")

        # 10. Teacher re-verifies
        ver_res2 = self.store.verify_general_task_record("teacher_1", {
            "task_id": task_id,
            "student_id": self.s1_1,
        })
        self.assertEqual(ver_res2["status"], "verified")

    def test_04_local_task_exemption_and_cancellation(self):
        task = self.store.save_general_task("teacher_1", {
            "class_id": self.class_1,
            "title": "체육 줄넘기 인증",
            "target_type": "all",
            "status": "published",
        })
        task_id = task["id"]

        # Teacher exempts s1_2 due to health condition
        exempt_res = self.store.exempt_general_task_record("teacher_1", {
            "task_id": task_id,
            "student_id": self.s1_2,
            "status": "exempted",
            "reason": "발목 부상으로 인한 실기 면제",
        })
        self.assertEqual(exempt_res["status"], "exempted")
        self.assertEqual(exempt_res["exemption_reason"], "발목 부상으로 인한 실기 면제")

        # Student s1_2 cannot complete an exempted task
        with self.assertRaises(EssayError) as ctx:
            self.store.complete_general_task(self.s1_2, {"task_id": task_id})
        self.assertEqual(ctx.exception.status, 400)

        # Teacher cancels s1_1's record
        cancel_res = self.store.exempt_general_task_record("teacher_1", {
            "task_id": task_id,
            "student_id": self.s1_1,
            "status": "cancelled",
            "reason": "장비 고장으로 취소",
        })
        self.assertEqual(cancel_res["status"], "cancelled")

        with self.assertRaises(EssayError) as ctx:
            self.store.complete_general_task(self.s1_1, {"task_id": task_id})
        self.assertEqual(ctx.exception.status, 400)

    def test_05_local_student_privilege_enforcement(self):
        # Student cannot create task
        with self.assertRaises(EssayError) as ctx:
            self.store.save_general_task(self.s1_1, {
                "class_id": self.class_1,
                "title": "학생이 만든 과제",
            })
        self.assertEqual(ctx.exception.status, 403)

        # Student cannot verify task
        with self.assertRaises(EssayError) as ctx:
            self.store.verify_general_task_record(self.s1_1, {
                "task_id": "dummy",
                "student_id": self.s1_2,
            })
        self.assertEqual(ctx.exception.status, 403)

        # Student cannot request revision
        with self.assertRaises(EssayError) as ctx:
            self.store.request_general_task_revision(self.s1_1, {
                "task_id": "dummy",
                "student_id": self.s1_2,
                "revision_note": "다시해",
            })
        self.assertEqual(ctx.exception.status, 403)

        # Student cannot exempt record
        with self.assertRaises(EssayError) as ctx:
            self.store.exempt_general_task_record(self.s1_1, {
                "task_id": "dummy",
                "student_id": self.s1_2,
                "reason": "자가 면제",
            })
        self.assertEqual(ctx.exception.status, 403)

        # Teacher creates draft task
        draft_task = self.store.save_general_task("teacher_1", {
            "class_id": self.class_1,
            "title": "초안 과제",
            "status": "draft",
        })
        # Student cannot complete draft task
        with self.assertRaises(EssayError) as ctx:
            self.store.complete_general_task(self.s1_1, {"task_id": draft_task["id"]})
        self.assertEqual(ctx.exception.status, 404)

    def test_06_local_announcements_versioning_and_recheck(self):
        # 1. Draft announcement is not visible to students
        ann_draft = self.store.save_announcement("teacher_1", {
            "class_id": self.class_1,
            "title": "내일 준비물",
            "content": "가위, 풀",
            "status": "draft",
        })
        ann_id = ann_draft["id"]
        self.assertEqual(len(self.store.get_announcements(self.s1_1)), 0)

        # 2. Publish announcement -> version 1
        self.store.set_announcement_status("teacher_1", {"id": ann_id, "status": "published"})
        student_anns = self.store.get_announcements(self.s1_1)
        self.assertEqual(len(student_anns), 1)
        self.assertFalse(student_anns[0]["read_status"]["acknowledged"])
        self.assertTrue(student_anns[0]["read_status"]["needs_recheck"])

        # 3. Student acknowledges announcement
        ack = self.store.acknowledge_announcement(self.s1_1, {"announcement_id": ann_id})
        self.assertEqual(ack["acknowledged_version"], 1)

        student_anns = self.store.get_announcements(self.s1_1)
        self.assertTrue(student_anns[0]["read_status"]["acknowledged"])
        self.assertFalse(student_anns[0]["read_status"]["needs_recheck"])
        self.assertTrue(student_anns[0]["read_status"]["is_latest_version"])

        # 4. Teacher edits announcement content with require_recheck=True -> version 2
        self.store.save_announcement("teacher_1", {
            "id": ann_id,
            "class_id": self.class_1,
            "title": "내일 준비물 (수정)",
            "content": "가위, 풀, 색종이 추가!",
            "status": "published",
            "require_recheck": True,
        })

        # Student now sees needs_recheck=True and is_latest_version=False
        student_anns = self.store.get_announcements(self.s1_1)
        self.assertEqual(student_anns[0]["version"], 2)
        self.assertTrue(student_anns[0]["read_status"]["needs_recheck"])
        self.assertFalse(student_anns[0]["read_status"]["is_latest_version"])

        # 5. Student acknowledges updated version
        ack2 = self.store.acknowledge_announcement(self.s1_1, {"announcement_id": ann_id})
        self.assertEqual(ack2["acknowledged_version"], 2)

        student_anns = self.store.get_announcements(self.s1_1)
        self.assertFalse(student_anns[0]["read_status"]["needs_recheck"])
        self.assertTrue(student_anns[0]["read_status"]["is_latest_version"])

        # Teacher reads list summary
        teacher_reads = self.store.get_announcement_reads("teacher_1", ann_id)
        self.assertEqual(teacher_reads["announcement"]["version"], 2)
        s1_read = next(r for r in teacher_reads["reads"] if r["student_id"] == self.s1_1)
        self.assertTrue(s1_read["is_current_version"])

    def test_07_local_zero_side_effect_on_essay_assessment(self):
        # Setup an essay problem and assignment
        problem = self.store.problem("teacher_1", {
            "problem": {
                "title": "증발 실험 보고서",
                "subject": "과학",
                "body": "햇볕 아래 물이 줄어든 까닭은?",
                "model_answer": "물이 수증기로 상태변화하여 공기 중으로 날아갔기 때문",
            },
            "rubrics": [
                {"label": "상태변화 이해", "max_score": 5},
                {"label": "관찰 근거 제시", "max_score": 5},
            ],
        })
        problem_id = problem["id"]
        assignment_id = self.store.assignment("teacher_1", {
            "class_id": self.class_1,
            "problem_id": problem_id,
        })["id"]

        # Student 1 submits essay answer
        save_res = self.store.save(self.s1_1, {
            "assignment_id": assignment_id,
            "body": "물이 공기 중으로 증발하여 수증기가 되었기 때문입니다.",
            "expected_version": 0,
            "submit": True,
        })
        answer_version_id = self.store.detail(self.s1_1, assignment_id)["version"]["id"]

        # Teacher grades the essay
        rubric_ids = [r["id"] for r in problem["rubrics"]]
        scores = {rubric_ids[0]: 5, rubric_ids[1]: 4}
        grade_res = self.store.grade("teacher_1", {
            "answer_version_id": answer_version_id,
            "scores": scores,
            "feedback": "훌륭한 설명입니다.",
            "confirm": True,
        })
        self.store.publish("teacher_1", {"grading_id": grade_res["id"]})

        # Capture pre-task essay state
        pre_detail = self.store.detail(self.s1_1, assignment_id)
        pre_result = pre_detail["result"]
        pre_body = pre_detail["version"]["body"]

        # Perform General Task & Announcement actions
        t = self.store.save_general_task("teacher_1", {
            "class_id": self.class_1,
            "title": "알림장 확인 및 필기도구 점검",
            "status": "published",
        })
        self.store.complete_general_task(self.s1_1, {"task_id": t["id"]})
        self.store.verify_general_task_record("teacher_1", {"task_id": t["id"], "student_id": self.s1_1})

        ann = self.store.save_announcement("teacher_1", {
            "class_id": self.class_1,
            "title": "내일 시험 공지",
            "status": "published",
        })
        self.store.acknowledge_announcement(self.s1_1, {"announcement_id": ann["id"]})

        # Capture post-task essay state and assert total invariance
        post_detail = self.store.detail(self.s1_1, assignment_id)
        self.assertEqual(post_detail["version"]["body"], pre_body)
        self.assertEqual(post_detail["result"]["scores"], pre_result["scores"])
        self.assertEqual(post_detail["result"]["feedback"], pre_result["feedback"])
        self.assertEqual(post_detail["result"]["total_score"], 9)

    def test_08_local_state_machine_strict_transitions(self):
        task = self.store.save_general_task("teacher_1", {
            "class_id": self.class_1,
            "title": "엄격한 상태 전이 테스트",
            "target_type": "all",
            "status": "published",
        })
        task_id = task["id"]

        # 1. Reject assigned -> verified (400)
        with self.assertRaises(EssayError) as ctx:
            self.store.verify_general_task_record("teacher_1", {
                "task_id": task_id,
                "student_id": self.s1_1,
            })
        self.assertEqual(ctx.exception.status, 400)

        # 2. Reject assigned -> needs_revision (400)
        with self.assertRaises(EssayError) as ctx:
            self.store.request_general_task_revision("teacher_1", {
                "task_id": task_id,
                "student_id": self.s1_1,
                "revision_note": "미완료인데 보완 요청 시도",
            })
        self.assertEqual(ctx.exception.status, 400)

        # 3. Student completes: assigned -> completed (Allowed)
        c_res = self.store.complete_general_task(self.s1_1, {"task_id": task_id})
        self.assertEqual(c_res["status"], "completed")

        # 4. Teacher requests revision: completed -> needs_revision (Allowed)
        r_res = self.store.request_general_task_revision("teacher_1", {
            "task_id": task_id,
            "student_id": self.s1_1,
            "revision_note": "첫 번째 보완 요청",
        })
        self.assertEqual(r_res["status"], "needs_revision")

        # 5. Reject needs_revision -> verified (400)
        with self.assertRaises(EssayError) as ctx:
            self.store.verify_general_task_record("teacher_1", {
                "task_id": task_id,
                "student_id": self.s1_1,
            })
        self.assertEqual(ctx.exception.status, 400)

        # 6. Student re-completes: needs_revision -> completed (Allowed)
        c_res2 = self.store.complete_general_task(self.s1_1, {"task_id": task_id})
        self.assertEqual(c_res2["status"], "completed")

        # 7. Teacher verifies: completed -> verified (Allowed)
        v_res = self.store.verify_general_task_record("teacher_1", {
            "task_id": task_id,
            "student_id": self.s1_1,
        })
        self.assertEqual(v_res["status"], "verified")

        # 8. Reject verified -> needs_revision directly without reopen (400)
        with self.assertRaises(EssayError) as ctx:
            self.store.request_general_task_revision("teacher_1", {
                "task_id": task_id,
                "student_id": self.s1_1,
                "revision_note": "직접 보완 요청 불가",
            })
        self.assertEqual(ctx.exception.status, 400)

        # 9. Reopen without reason rejected (400)
        with self.assertRaises(EssayError) as ctx:
            self.store.reopen_general_task_record("teacher_1", {
                "task_id": task_id,
                "student_id": self.s1_1,
                "status": "completed",
                "reason": "   ",
            })
        self.assertEqual(ctx.exception.status, 400)

        # 10. Reopen verified -> completed with valid reason (Allowed)
        reopen_res = self.store.reopen_general_task_record("teacher_1", {
            "task_id": task_id,
            "student_id": self.s1_1,
            "status": "completed",
            "reason": "확인 취소 및 재검토 필요",
        })
        self.assertEqual(reopen_res["status"], "completed")
        self.assertIsNone(reopen_res["verified_at"])

        # 11. Reopen non-reopenable state (e.g. reopen completed) rejected (400)
        with self.assertRaises(EssayError) as ctx:
            self.store.reopen_general_task_record("teacher_1", {
                "task_id": task_id,
                "student_id": self.s1_1,
                "status": "completed",
                "reason": "이미 completed 상태",
            })
        self.assertEqual(ctx.exception.status, 400)

    def test_09_local_student_privacy_and_isolation(self):
        # Teacher creates task targeted to s1_1 only
        task = self.store.save_general_task("teacher_1", {
            "class_id": self.class_1,
            "title": "학생 정보 보호 테스트",
            "description": "과제 설명",
            "target_type": "selected",
            "target_student_ids": [self.s1_1],
            "status": "published",
        })
        task_id = task["id"]

        # Student 1 fetches tasks
        s1_tasks = self.store.get_general_tasks(self.s1_1)
        target_task = next(t for t in s1_tasks if t["id"] == task_id)

        # Student response must be sanitized: NO target_student_ids, target_type, or author_id
        self.assertNotIn("target_student_ids", target_task)
        self.assertNotIn("target_type", target_task)
        self.assertNotIn("author_id", target_task)
        self.assertIn("title", target_task)
        self.assertIn("description", target_task)
        self.assertIn("record", target_task)
        self.assertEqual(target_task["record"]["status"], "assigned")

        # Student 2 is in same class but NOT targeted -> task not visible
        s2_tasks = self.store.get_general_tasks(self.s1_2)
        self.assertNotIn(task_id, [t["id"] for t in s2_tasks])

        # Student 2 cannot complete unassigned task (403)
        with self.assertRaises(EssayError) as ctx:
            self.store.complete_general_task(self.s1_2, {"task_id": task_id})
        self.assertEqual(ctx.exception.status, 403)

    def test_10_local_due_at_validation(self):
        # 1. Valid ISO with timezone offset (+09:00) normalizes to UTC
        task1 = self.store.save_general_task("teacher_1", {
            "class_id": self.class_1,
            "title": "오프셋 마감 과제",
            "due_at": "2026-10-25T18:00:00+09:00",
            "status": "published",
        })
        self.assertEqual(task1["due_at"], "2026-10-25T09:00:00+00:00")

        # 2. Valid ISO with Z normalizes to UTC (+00:00)
        task2 = self.store.save_general_task("teacher_1", {
            "class_id": self.class_1,
            "title": "Z 마감 과제",
            "due_at": "2026-10-25T12:00:00Z",
            "status": "published",
        })
        self.assertEqual(task2["due_at"], "2026-10-25T12:00:00+00:00")

        # 3. Naive ISO datetime without timezone is rejected (400)
        with self.assertRaises(EssayError) as ctx:
            self.store.save_general_task("teacher_1", {
                "class_id": self.class_1,
                "title": "오프셋 없는 마감 과제",
                "due_at": "2026-10-25T18:00:00",
                "status": "published",
            })
        self.assertEqual(ctx.exception.status, 400)

        # 4. Invalid date string is rejected (400)
        with self.assertRaises(EssayError) as ctx:
            self.store.save_general_task("teacher_1", {
                "class_id": self.class_1,
                "title": "잘못된 날짜 형식",
                "due_at": "invalid-datetime",
                "status": "published",
            })
        self.assertEqual(ctx.exception.status, 400)


# ==============================================================================
# Cloud Firestore Tests
# ==============================================================================

class CloudTasksAnnouncementsTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.classroom = object()
        self.service = TasksAnnouncementsService(self.identity, self.classroom)

        # Seed 2 Teachers
        self.db.collection("teachers").document("teacher_uid_1").set({
            "id": "teacher_1",
            "uid": "teacher_uid_1",
            "name": "클라우드 교사 1",
            "email": "teacher1@school.edu",
            "active": True,
        })
        self.db.collection("teachers").document("teacher_uid_2").set({
            "id": "teacher_2",
            "uid": "teacher_uid_2",
            "name": "클라우드 교사 2",
            "email": "teacher2@school.edu",
            "active": True,
        })

        # Seed 2 Classes
        self.db.collection("classes").document("class_1").set({
            "id": "class_1",
            "name": "5학년 1반",
            "owner_id": "teacher_1",
            "active": True,
        })
        self.db.collection("classes").document("class_2").set({
            "id": "class_2",
            "name": "5학년 2반",
            "owner_id": "teacher_2",
            "active": True,
        })

        # Seed Students
        self.db.collection("students").document("student_1_1").set({
            "id": "student_1_1",
            "name": "클라우드 김하나",
            "active": True,
        })
        self.db.collection("students").document("student_1_2").set({
            "id": "student_1_2",
            "name": "클라우드 이둘",
            "active": True,
        })
        self.db.collection("students").document("student_2_1").set({
            "id": "student_2_1",
            "name": "클라우드 박셋",
            "active": True,
        })

        # Memberships
        self.db.collection("classMemberships").document("class_1__student_1_1").set({
            "class_id": "class_1",
            "student_id": "student_1_1",
            "active": True,
            "number": "1",
            "name": "클라우드 김하나",
        })
        self.db.collection("classMemberships").document("class_1__student_1_2").set({
            "class_id": "class_1",
            "student_id": "student_1_2",
            "active": True,
            "number": "2",
            "name": "클라우드 이둘",
        })
        self.db.collection("classMemberships").document("class_2__student_2_1").set({
            "class_id": "class_2",
            "student_id": "student_2_1",
            "active": True,
            "number": "1",
            "name": "클라우드 박셋",
        })

        # Actors
        self.t1_actor = {"id": "teacher_uid_1", "role": "teacher"}
        self.t2_actor = {"id": "teacher_uid_2", "role": "teacher"}
        self.s1_1_actor = {"id": "student_1_1", "role": "student"}
        self.s1_2_actor = {"id": "student_1_2", "role": "student"}
        self.s2_1_actor = {"id": "student_2_1", "role": "student"}

    def test_08_cloud_cross_class_isolation(self):
        # Teacher 1 creates task in Class 1
        task = self.service.save_general_task(self.t1_actor, {
            "class_id": "class_1",
            "title": "클라우드 사회 조사",
            "description": "우리 고장 문화재 조사",
            "target_type": "all",
            "status": "published",
        })
        task_id = task["id"]

        # Teacher 2 cannot view or modify Class 1 task
        with self.assertRaises(IdentityError) as ctx:
            self.service.get_general_tasks(self.t2_actor, class_id="class_1")
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(IdentityError) as ctx:
            self.service.get_general_task_records(self.t2_actor, task_id)
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(IdentityError) as ctx:
            self.service.set_general_task_status(self.t2_actor, {"id": task_id, "status": "archived"})
        self.assertEqual(ctx.exception.status, 403)

        # Student in Class 2 cannot view or complete Class 1 task
        s2_tasks = self.service.get_general_tasks(self.s2_1_actor)
        self.assertNotIn(task_id, [t["id"] for t in s2_tasks])

        with self.assertRaises(IdentityError) as ctx:
            self.service.complete_general_task(self.s2_1_actor, {"task_id": task_id})
        self.assertEqual(ctx.exception.status, 403)

        # Teacher 1 creates announcement in Class 1
        ann = self.service.save_announcement(self.t1_actor, {
            "class_id": "class_1",
            "title": "도서관 대출 안내",
            "content": "도서관 반납 기한 안내",
            "status": "published",
        })
        ann_id = ann["id"]

        # Teacher 2 cannot view Class 1 announcement
        with self.assertRaises(IdentityError) as ctx:
            self.service.get_announcements(self.t2_actor, class_id="class_1")
        self.assertEqual(ctx.exception.status, 403)

        # Student in Class 2 cannot acknowledge Class 1 announcement
        with self.assertRaises(IdentityError) as ctx:
            self.service.acknowledge_announcement(self.s2_1_actor, {"announcement_id": ann_id})
        self.assertEqual(ctx.exception.status, 403)

    def test_09_cloud_target_selection_filtering(self):
        # Task targeted only to student_1_1
        task_sel = self.service.save_general_task(self.t1_actor, {
            "class_id": "class_1",
            "title": "방송부 아침 방송",
            "target_type": "selected",
            "target_student_ids": ["student_1_1"],
            "status": "published",
        })
        task_id = task_sel["id"]

        s1_tasks = self.service.get_general_tasks(self.s1_1_actor)
        self.assertIn(task_id, [t["id"] for t in s1_tasks])

        s2_tasks = self.service.get_general_tasks(self.s1_2_actor)
        self.assertNotIn(task_id, [t["id"] for t in s2_tasks])

        with self.assertRaises(IdentityError) as ctx:
            self.service.complete_general_task(self.s1_2_actor, {"task_id": task_id})
        self.assertEqual(ctx.exception.status, 403)

        # Selecting student from another class raises 403
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_general_task(self.t1_actor, {
                "class_id": "class_1",
                "title": "불법 배정 시도",
                "target_type": "selected",
                "target_student_ids": ["student_2_1"],
                "status": "published",
            })
        self.assertEqual(ctx.exception.status, 403)

    def test_10_cloud_task_completion_lifecycle_idempotency_concurrency(self):
        task = self.service.save_general_task(self.t1_actor, {
            "class_id": "class_1",
            "title": "단원 정리 문제 풀기",
            "target_type": "all",
            "status": "published",
        })
        task_id = task["id"]

        # Student completes
        res1 = self.service.complete_general_task(self.s1_1_actor, {"task_id": task_id})
        self.assertEqual(res1["status"], "completed")
        self.assertFalse(res1["already_completed"])
        rev = res1["revision"]

        # Idempotent duplicate
        res2 = self.service.complete_general_task(self.s1_1_actor, {"task_id": task_id})
        self.assertEqual(res2["status"], "completed")
        self.assertTrue(res2["already_completed"])
        self.assertEqual(res2["revision"], rev)

        # Concurrency conflict (409)
        with self.assertRaises(IdentityError) as ctx:
            self.service.complete_general_task(self.s1_1_actor, {
                "task_id": task_id,
                "expected_revision": 9999,
            })
        self.assertEqual(ctx.exception.status, 409)

        # Teacher requests revision while completed
        rev_res = self.service.request_general_task_revision(self.t1_actor, {
            "task_id": task_id,
            "student_id": "student_1_1",
            "revision_note": "3번 문제를 다시 풀어보세요.",
        })
        self.assertEqual(rev_res["status"], "needs_revision")
        self.assertEqual(rev_res["revision_note"], "3번 문제를 다시 풀어보세요.")

        # Student re-completes
        res3 = self.service.complete_general_task(self.s1_1_actor, {"task_id": task_id})
        self.assertEqual(res3["status"], "completed")

        # Teacher verifies
        ver_res = self.service.verify_general_task_record(self.t1_actor, {
            "task_id": task_id,
            "student_id": "student_1_1",
        })
        self.assertEqual(ver_res["status"], "verified")

        # Directly requesting revision on verified record is rejected (400)
        with self.assertRaises(IdentityError) as ctx:
            self.service.request_general_task_revision(self.t1_actor, {
                "task_id": task_id,
                "student_id": "student_1_1",
                "revision_note": "재확인 요청",
            })
        self.assertEqual(ctx.exception.status, 400)

        # Teacher reopens verified task with reason
        reopen_res = self.service.reopen_general_task_record(self.t1_actor, {
            "task_id": task_id,
            "student_id": "student_1_1",
            "status": "needs_revision",
            "reason": "오류 재확인 필요",
            "revision_note": "다시 풀어 제출하세요",
        })
        self.assertEqual(reopen_res["status"], "needs_revision")
        self.assertIsNone(reopen_res["verified_at"])

        # Student re-completes reopened task
        res4 = self.service.complete_general_task(self.s1_1_actor, {"task_id": task_id})
        self.assertEqual(res4["status"], "completed")

        # Teacher re-verifies
        ver_res2 = self.service.verify_general_task_record(self.t1_actor, {
            "task_id": task_id,
            "student_id": "student_1_1",
        })
        self.assertEqual(ver_res2["status"], "verified")

    def test_11_cloud_task_exemption_cancellation_and_audit(self):
        task = self.service.save_general_task(self.t1_actor, {
            "class_id": "class_1",
            "title": "클라우드 리코더 연주",
            "target_type": "all",
            "status": "published",
        })
        task_id = task["id"]

        # Teacher exempts student_1_2
        ex_res = self.service.exempt_general_task_record(self.t1_actor, {
            "task_id": task_id,
            "student_id": "student_1_2",
            "status": "exempted",
            "reason": "악기 미보유로 인한 대체 과제 부여",
        })
        self.assertEqual(ex_res["status"], "exempted")
        self.assertEqual(ex_res["exemption_reason"], "악기 미보유로 인한 대체 과제 부여")

        # Student cannot complete exempted record
        with self.assertRaises(IdentityError) as ctx:
            self.service.complete_general_task(self.s1_2_actor, {"task_id": task_id})
        self.assertEqual(ctx.exception.status, 400)

        # Verify audit log entry exists in auditLogs
        audit_entries = list(self.db.collection("auditLogs").stream())
        exempt_logs = [e.to_dict() for e in audit_entries if e.to_dict().get("action") == "exempt_general_task"]
        self.assertTrue(len(exempt_logs) > 0)
        self.assertEqual(exempt_logs[0]["details"]["student_id"], "student_1_2")

    def test_12_cloud_student_privilege_enforcement(self):
        # Student cannot save task
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_general_task(self.s1_1_actor, {
                "class_id": "class_1",
                "title": "학생 위조 과제",
            })
        self.assertEqual(ctx.exception.status, 403)

        # Student cannot verify record
        with self.assertRaises(IdentityError) as ctx:
            self.service.verify_general_task_record(self.s1_1_actor, {
                "task_id": "dummy",
                "student_id": "student_1_2",
            })
        self.assertEqual(ctx.exception.status, 403)

        # Student cannot save announcement
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_announcement(self.s1_1_actor, {
                "class_id": "class_1",
                "title": "학생 공지",
            })
        self.assertEqual(ctx.exception.status, 403)

        # Student cannot complete draft task
        draft_task = self.service.save_general_task(self.t1_actor, {
            "class_id": "class_1",
            "title": "초안 상태 과제",
            "status": "draft",
        })
        with self.assertRaises(IdentityError) as ctx:
            self.service.complete_general_task(self.s1_1_actor, {"task_id": draft_task["id"]})
        self.assertEqual(ctx.exception.status, 404)

    def test_13_cloud_announcements_versioning_and_recheck(self):
        ann = self.service.save_announcement(self.t1_actor, {
            "class_id": "class_1",
            "title": "급식 설문조사",
            "content": "선호 메뉴 설문 참여",
            "status": "published",
        })
        ann_id = ann["id"]

        # Student acknowledges
        ack = self.service.acknowledge_announcement(self.s1_1_actor, {"announcement_id": ann_id})
        self.assertEqual(ack["acknowledged_version"], 1)

        # Edit announcement with require_recheck=True -> version increments
        self.service.save_announcement(self.t1_actor, {
            "id": ann_id,
            "class_id": "class_1",
            "title": "급식 설문조사 (마감 연장)",
            "content": "선호 메뉴 설문 마감일 연장",
            "status": "published",
            "require_recheck": True,
        })

        s1_anns = self.service.get_announcements(self.s1_1_actor)
        self.assertEqual(s1_anns[0]["version"], 2)
        self.assertTrue(s1_anns[0]["read_status"]["needs_recheck"])

        # Re-acknowledge version 2
        ack2 = self.service.acknowledge_announcement(self.s1_1_actor, {"announcement_id": ann_id})
        self.assertEqual(ack2["acknowledged_version"], 2)

        s1_anns2 = self.service.get_announcements(self.s1_1_actor)
        self.assertFalse(s1_anns2[0]["read_status"]["needs_recheck"])

    def test_14_cloud_route_dispatch(self):
        # Test HTTP route dispatch wrapper
        settings = type("Settings", (), {"public_origin": "https://school.kr"})()
        self.identity._sessions["t1_cookie"] = self.t1_actor
        self.identity._sessions["s1_cookie"] = self.s1_1_actor

        class MockHandler:
            def __init__(self, command, path, headers=None, body=None, cookie=""):
                self.command = command
                self.path = path
                self.headers = headers or {}
                self.body = body
                self._cookie = cookie
                self.status = None
                self.response = None

            def cookie_value(self):
                return self._cookie

            def read_json(self, limit):
                return self.body

            def send_json(self, status, payload):
                self.status = status
                self.response = payload

            def identity_error(self, err):
                status = getattr(err, "status", 500)
                code = getattr(err, "code", "SERVER_ERROR")
                self.send_json(status, {"error": str(err), "code": code})

        # 1. Reject untrusted Origin on POST
        h_bad_origin = MockHandler(
            "POST", "/api/essay/general-task-save",
            headers={"Origin": "https://attacker.com"},
            body={"class_id": "class_1", "title": "공격"},
            cookie="t1_cookie",
        )
        handled = dispatch_tasks_announcements_route(
            h_bad_origin, "/api/essay/general-task-save",
            settings=settings,
            identity_provider=lambda: self.identity,
            tasks_announcements_provider=lambda: self.service,
        )
        self.assertTrue(handled)
        self.assertEqual(h_bad_origin.status, 403)
        self.assertEqual(h_bad_origin.response["code"], "ORIGIN_REJECTED")

        # 2. Allow valid Origin on POST
        h_good = MockHandler(
            "POST", "/api/essay/general-task-save",
            headers={"Origin": "https://school.kr"},
            body={"class_id": "class_1", "title": "정상 과제", "status": "published"},
            cookie="t1_cookie",
        )
        handled = dispatch_tasks_announcements_route(
            h_good, "/api/essay/general-task-save",
            settings=settings,
            identity_provider=lambda: self.identity,
            tasks_announcements_provider=lambda: self.service,
        )
        self.assertTrue(handled)
        self.assertEqual(h_good.status, 200)
        task_id = h_good.response["id"]

        # 3. Student GET general-tasks
        h_get = MockHandler("GET", "/api/essay/general-tasks", cookie="s1_cookie")
        handled = dispatch_tasks_announcements_route(
            h_get, "/api/essay/general-tasks",
            settings=settings,
            identity_provider=lambda: self.identity,
            tasks_announcements_provider=lambda: self.service,
        )
        self.assertTrue(handled)
        self.assertEqual(h_get.status, 200)
        self.assertIn(task_id, [t["id"] for t in h_get.response])

        # 4. Student POST general-task-complete
        h_complete = MockHandler(
            "POST", "/api/essay/general-task-complete",
            headers={"Origin": "https://school.kr"},
            body={"task_id": task_id},
            cookie="s1_cookie",
        )
        handled = dispatch_tasks_announcements_route(
            h_complete, "/api/essay/general-task-complete",
            settings=settings,
            identity_provider=lambda: self.identity,
            tasks_announcements_provider=lambda: self.service,
        )
        self.assertTrue(handled)
        self.assertEqual(h_complete.status, 200)
        self.assertEqual(h_complete.response["status"], "completed")

    def test_17_cloud_state_machine_strict_transitions(self):
        task = self.service.save_general_task(self.t1_actor, {
            "class_id": "class_1",
            "title": "클라우드 엄격한 상태 전이",
            "target_type": "all",
            "status": "published",
        })
        task_id = task["id"]

        # 1. Reject assigned -> verified (400)
        with self.assertRaises(IdentityError) as ctx:
            self.service.verify_general_task_record(self.t1_actor, {
                "task_id": task_id,
                "student_id": "student_1_1",
            })
        self.assertEqual(ctx.exception.status, 400)

        # 2. Reject assigned -> needs_revision (400)
        with self.assertRaises(IdentityError) as ctx:
            self.service.request_general_task_revision(self.t1_actor, {
                "task_id": task_id,
                "student_id": "student_1_1",
                "revision_note": "미완료인데 보완 요청 시도",
            })
        self.assertEqual(ctx.exception.status, 400)

        # 3. Student completes: assigned -> completed (Allowed)
        c_res = self.service.complete_general_task(self.s1_1_actor, {"task_id": task_id})
        self.assertEqual(c_res["status"], "completed")

        # 4. Teacher requests revision: completed -> needs_revision (Allowed)
        r_res = self.service.request_general_task_revision(self.t1_actor, {
            "task_id": task_id,
            "student_id": "student_1_1",
            "revision_note": "첫 번째 보완 요청",
        })
        self.assertEqual(r_res["status"], "needs_revision")

        # 5. Reject needs_revision -> verified (400)
        with self.assertRaises(IdentityError) as ctx:
            self.service.verify_general_task_record(self.t1_actor, {
                "task_id": task_id,
                "student_id": "student_1_1",
            })
        self.assertEqual(ctx.exception.status, 400)

        # 6. Student re-completes: needs_revision -> completed (Allowed)
        c_res2 = self.service.complete_general_task(self.s1_1_actor, {"task_id": task_id})
        self.assertEqual(c_res2["status"], "completed")

        # 7. Teacher verifies: completed -> verified (Allowed)
        v_res = self.service.verify_general_task_record(self.t1_actor, {
            "task_id": task_id,
            "student_id": "student_1_1",
        })
        self.assertEqual(v_res["status"], "verified")

        # 8. Reject verified -> needs_revision directly without reopen (400)
        with self.assertRaises(IdentityError) as ctx:
            self.service.request_general_task_revision(self.t1_actor, {
                "task_id": task_id,
                "student_id": "student_1_1",
                "revision_note": "직접 보완 요청 불가",
            })
        self.assertEqual(ctx.exception.status, 400)

        # 9. Reopen without reason rejected (400)
        with self.assertRaises(IdentityError) as ctx:
            self.service.reopen_general_task_record(self.t1_actor, {
                "task_id": task_id,
                "student_id": "student_1_1",
                "status": "completed",
                "reason": "   ",
            })
        self.assertEqual(ctx.exception.status, 400)

        # 10. Reopen verified -> completed with valid reason (Allowed)
        reopen_res = self.service.reopen_general_task_record(self.t1_actor, {
            "task_id": task_id,
            "student_id": "student_1_1",
            "status": "completed",
            "reason": "확인 취소 및 재검토 필요",
        })
        self.assertEqual(reopen_res["status"], "completed")
        self.assertIsNone(reopen_res["verified_at"])

        # 11. Reopen non-reopenable state (e.g. reopen completed) rejected (400)
        with self.assertRaises(IdentityError) as ctx:
            self.service.reopen_general_task_record(self.t1_actor, {
                "task_id": task_id,
                "student_id": "student_1_1",
                "status": "completed",
                "reason": "이미 completed 상태",
            })
        self.assertEqual(ctx.exception.status, 400)

    def test_18_cloud_atomic_concurrency_race(self):
        task = self.service.save_general_task(self.t1_actor, {
            "class_id": "class_1",
            "title": "동시성 경합 테스트",
            "target_type": "all",
            "status": "published",
        })
        task_id = task["id"]
        # Student completes -> status='completed', revision=2
        c1 = self.service.complete_general_task(self.s1_1_actor, {"task_id": task_id})
        self.assertEqual(c1["revision"], 2)

        # Count initial audit logs
        initial_logs = len(list(self.db.collection("auditLogs").stream()))

        # Set up competing modification right before commit
        competing_called = [False]
        def competing_action():
            if not competing_called[0]:
                competing_called[0] = True
                self.service.request_general_task_revision(self.t1_actor, {
                    "task_id": task_id,
                    "student_id": "student_1_1",
                    "revision_note": "선점 보완 요청",
                    "expected_revision": 2,
                })

        self.db.before_commit = competing_action

        # Now attempt verify with expected_revision=2:
        # Request A reads revision 2, prepares commit.
        # before_commit runs: competing_action modifies record to revision 3 (and writes 1 audit log).
        # Request A detects revision changed, retries transaction, reads revision 3, compares with expected_revision=2 -> raises 409!
        with self.assertRaises(IdentityError) as ctx:
            self.service.verify_general_task_record(self.t1_actor, {
                "task_id": task_id,
                "student_id": "student_1_1",
                "expected_revision": 2,
            })
        self.assertEqual(ctx.exception.status, 409)

        # Audit logs must contain EXACTLY 1 new entry from the competing action, and 0 from the aborted attempt!
        post_logs = list(self.db.collection("auditLogs").stream())
        self.assertEqual(len(post_logs), initial_logs + 1)
        action_log = post_logs[-1].to_dict()
        self.assertEqual(action_log["action"], "request_task_revision")

    def test_19_cloud_student_privacy_and_isolation(self):
        task = self.service.save_general_task(self.t1_actor, {
            "class_id": "class_1",
            "title": "클라우드 학생 정보 보호",
            "description": "과제 설명",
            "target_type": "selected",
            "target_student_ids": ["student_1_1"],
            "status": "published",
        })
        task_id = task["id"]

        s1_tasks = self.service.get_general_tasks(self.s1_1_actor)
        target_task = next(t for t in s1_tasks if t["id"] == task_id)

        self.assertNotIn("target_student_ids", target_task)
        self.assertNotIn("target_type", target_task)
        self.assertNotIn("author_id", target_task)
        self.assertIn("title", target_task)
        self.assertIn("record", target_task)
        self.assertEqual(target_task["record"]["status"], "assigned")

        s2_tasks = self.service.get_general_tasks(self.s1_2_actor)
        self.assertNotIn(task_id, [t["id"] for t in s2_tasks])

        with self.assertRaises(IdentityError) as ctx:
            self.service.complete_general_task(self.s1_2_actor, {"task_id": task_id})
        self.assertEqual(ctx.exception.status, 403)

    def test_20_cloud_due_at_validation(self):
        # 1. Valid ISO with timezone offset (+09:00) normalizes to UTC
        task1 = self.service.save_general_task(self.t1_actor, {
            "class_id": "class_1",
            "title": "오프셋 마감 과제",
            "due_at": "2026-10-25T18:00:00+09:00",
            "status": "published",
        })
        self.assertEqual(task1["due_at"], "2026-10-25T09:00:00+00:00")

        # 2. Valid ISO with Z normalizes to UTC
        task2 = self.service.save_general_task(self.t1_actor, {
            "class_id": "class_1",
            "title": "Z 마감 과제",
            "due_at": "2026-10-25T12:00:00Z",
            "status": "published",
        })
        self.assertEqual(task2["due_at"], "2026-10-25T12:00:00+00:00")

        # 3. Naive ISO datetime without timezone is rejected (400)
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_general_task(self.t1_actor, {
                "class_id": "class_1",
                "title": "오프셋 없는 마감 과제",
                "due_at": "2026-10-25T18:00:00",
                "status": "published",
            })
        self.assertEqual(ctx.exception.status, 400)

        # 4. Invalid date string is rejected (400)
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_general_task(self.t1_actor, {
                "class_id": "class_1",
                "title": "잘못된 날짜 형식",
                "due_at": "invalid-datetime",
                "status": "published",
            })
        self.assertEqual(ctx.exception.status, 400)


if __name__ == "__main__":
    unittest.main()
