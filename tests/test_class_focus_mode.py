"""Unit tests for B19 In-App Classroom Focus Mode.

Safety & Scope:
- Runs completely offline without real GCP or network dependencies.
- Tests teacher-governed focus session start, update, and end.
- Validates student state retrieval and reliable reconnect/page refresh persistence.
- Confirms non-coercive design: help request availability, absence of screen/tab surveillance.
- Enforces class authorization boundaries (403 for outsiders).
- Validates LearningExtensions dispatcher integration.
"""
from datetime import datetime, timedelta, timezone
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
TESTS_DIR = ROOT / "tests"
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from cloud.identity import IdentityError
from cloud.class_focus_mode import ClassFocusModeService, FOCUS_SESSIONS
from cloud.learning_extensions import LearningExtensionsService
from test_firebase_learning_extensions import MockFirestore, MockIdentityService


class TestClassFocusMode(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.service = ClassFocusModeService(self.identity)
        self.le_service = LearningExtensionsService(self.identity, None, None, None, None)

        # Teachers
        self.teacher_id = "teacher_b19_01"
        self.teacher_actor = {"id": self.teacher_id, "role": "teacher", "name": "김교사"}
        self.db.collection("teachers").document(self.teacher_id).set({
            "uid": "uid_t_b19", "name": "김교사", "email": "kim@school.kr", "active": True
        })

        # Class
        self.class_id = "class_b19"
        self.db.collection("classes").document(self.class_id).set({
            "id": self.class_id, "name": "4학년 2반", "owner_id": self.teacher_id, "active": True, "status": "active"
        })

        # Other Class
        self.other_class_id = "class_b19_other"
        self.db.collection("classes").document(self.other_class_id).set({
            "id": self.other_class_id, "name": "4학년 3반", "owner_id": "other_teacher", "active": True, "status": "active"
        })
        self.db.collection("assignments").document("assign_science_01").set({
            "class_id": self.class_id, "status": "published", "student_id": None,
            "snapshot": {"title": "과학 서술형 평가 1차시", "subject": "과학"}})

        # Student 1 (Class member)
        self.stu1_id = "stu_b19_01"
        self.stu1_actor = {"id": self.stu1_id, "role": "student", "name": "이지은"}
        self.db.collection("students").document(self.stu1_id).set({
            "id": self.stu1_id, "name": "이지은", "number": "1", "active": True
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.stu1_id}").set({
            "class_id": self.class_id, "student_id": self.stu1_id, "number": "1", "active": True
        })

        # Outsider Student
        self.outsider_id = "stu_outsider_b19"
        self.outsider_actor = {"id": self.outsider_id, "role": "student", "name": "박영수"}
        self.db.collection("students").document(self.outsider_id).set({
            "id": self.outsider_id, "name": "박영수", "number": "1", "active": True
        })
        self.db.collection("classMemberships").document(f"{self.other_class_id}__{self.outsider_id}").set({
            "class_id": self.other_class_id, "student_id": self.outsider_id, "number": "1", "active": True
        })

    def test_teacher_start_focus_session(self):
        start_res = self.service.start_session(self.teacher_actor, {
            "class_id": self.class_id,
            "activity_type": "quest",
            "activity_id": "quest_water_cycle",
            "activity_title": "3단원 탐구 퀘스트: 물의 순환과 상태 변화",
            "instruction_note": "25분간 퀘스트 카드를 풀고, 질문이 있으면 도움 요청 버튼을 누르세요.",
            "duration_minutes": 30,
            "allow_help_requests": True,
        })
        self.assertTrue(start_res["active"])
        self.assertEqual(start_res["activity_title"], "3단원 탐구 퀘스트: 물의 순환과 상태 변화")
        self.assertEqual(start_res["revision"], 1)

    def test_student_query_and_reconnect_persistence(self):
        # Teacher starts session
        self.service.start_session(self.teacher_actor, {
            "class_id": self.class_id,
            "activity_type": "assignment",
            "activity_id": "assign_science_01",
            "activity_title": "과학 서술형 평가 1차시",
            "instruction_note": "문항을 차분히 읽고 작성해 보세요.",
            "duration_minutes": 40,
        })

        # Student initial load
        st1 = self.service.get_session_state(self.stu1_actor, self.class_id)
        self.assertTrue(st1["active"])
        self.assertEqual(st1["activity_title"], "과학 서술형 평가 1차시")
        self.assertEqual(st1["activity_type"], "assignment")
        self.assertTrue(st1["allow_help_requests"])

        # Student page refresh / reconnect: state is consistently restored
        st2 = self.service.get_session_state(self.stu1_actor, self.class_id)
        self.assertEqual(st1, st2)

    def test_teacher_end_focus_session(self):
        self.service.start_session(self.teacher_actor, {
            "class_id": self.class_id,
            "activity_type": "game",
            "activity_title": "분수 연산 미니게임",
        })

        end_res = self.service.end_session(self.teacher_actor, {"class_id": self.class_id})
        self.assertFalse(end_res["active"])
        self.assertEqual(end_res["status"], "ended")

        # Student queries after end: active is False
        state = self.service.get_session_state(self.stu1_actor, self.class_id)
        self.assertFalse(state["active"])

    def test_session_expiration(self):
        # Start session with past expiration
        now = datetime.now(timezone.utc)
        self.db.collection(FOCUS_SESSIONS).document(self.class_id).set({
            "id": self.class_id,
            "class_id": self.class_id,
            "teacher_id": self.teacher_id,
            "active": True,
            "activity_type": "custom",
            "activity_title": "만료된 세션",
            "started_at": now - timedelta(hours=2),
            "ends_at": now - timedelta(minutes=10),  # expired
            "revision": 1,
        })

        state = self.service.get_session_state(self.stu1_actor, self.class_id)
        self.assertFalse(state["active"])

    def test_non_coercive_and_privacy_safety(self):
        self.service.start_session(self.teacher_actor, {
            "class_id": self.class_id,
            "activity_type": "inquiry",
            "activity_title": "온라인 탐구실 실험",
            "allow_help_requests": True,
        })

        state = self.service.get_session_state(self.stu1_actor, self.class_id)
        # Verify no spyware / surveillance keys exist
        self.assertNotIn("lock_tabs", state)
        self.assertNotIn("screen_capture", state)
        self.assertNotIn("keylogger", state)
        self.assertNotIn("allowed_urls", state)
        self.assertTrue(state["allow_help_requests"])

    def test_non_member_student_access_denied(self):
        with self.assertRaises(IdentityError) as ctx:
            self.service.get_session_state(self.outsider_actor, self.class_id)
        self.assertEqual(ctx.exception.status, 403)

    def test_assignment_must_be_published_to_whole_class(self):
        for assignment_id, doc in {
            "foreign": {"class_id": self.other_class_id, "status": "published"},
            "private": {"class_id": self.class_id, "status": "published", "student_id": self.stu1_id},
            "draft": {"class_id": self.class_id, "status": "draft"},
        }.items():
            self.db.collection("assignments").document(assignment_id).set(doc)
            with self.assertRaises(IdentityError):
                self.service.start_session(self.teacher_actor, {"class_id": self.class_id,
                    "activity_type": "assignment", "activity_id": assignment_id, "activity_title": "합성"})
        self.service.start_session(self.teacher_actor, {"class_id": self.class_id,
            "activity_type": "assignment", "activity_id": "assign_science_01", "activity_title": "위조 제목"})
        state = self.service.get_session_state(self.stu1_actor, self.class_id)
        self.assertEqual(state["activity_id"], "assign_science_01")
        self.assertEqual(state["activity_title"], "과학 서술형 평가 1차시")
        self.db.collection("assignments").document("assign_science_01").update({"status": "archived"})
        self.assertEqual(self.service.get_session_state(self.stu1_actor, self.class_id)["activity_id"], "")

    def test_learning_extensions_dispatcher_integration(self):
        # 1. Write: focus-session-start
        start_res = self.le_service.write(self.teacher_actor, "focus-session-start", {
            "class_id": self.class_id,
            "activity_type": "quest",
            "activity_id": "quest_test_01",
            "activity_title": "디스패처 집중 세션",
            "instruction_note": "디스패처 연동 테스트",
            "duration_minutes": 20,
        })
        self.assertTrue(start_res["active"])

        # 2. Read: focus-session-state
        state = self.le_service.read(self.stu1_actor, "focus-session-state", {"class_id": [self.class_id]})
        self.assertTrue(state["active"])
        self.assertEqual(state["activity_title"], "디스패처 집중 세션")

        # 3. Write: focus-session-end
        end_res = self.le_service.write(self.teacher_actor, "focus-session-end", {"class_id": self.class_id})
        self.assertFalse(end_res["active"])

        # 4. Read: focus-session-state (after end)
        state_after = self.le_service.read(self.stu1_actor, "focus-session-state", {"class_id": [self.class_id]})
        self.assertFalse(state_after["active"])


if __name__ == "__main__":
    unittest.main()
