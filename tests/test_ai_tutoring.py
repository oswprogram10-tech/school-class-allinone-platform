"""Unit tests for B15 Socratic Student AI Tutor.

Safety & Scope:
- Runs completely offline without real GCP or network dependencies.
- Tests 3-stage Socratic ladder dialogue and anti-solution guardrails.
- Enforces the AI Promise gate prior to session initiation.
- Verifies teacher control (kill switch: pause/close, max turns limit, immediate purge).
- Confirms student privacy and isolation (no PII in prompts, no peer leaks).
- Validates revision optimistic locking (409) and LearningExtensions dispatcher.
"""
from datetime import datetime, timezone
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
from cloud.ai_tutoring import StudentAiTutoringService, MockSocraticTutor
from cloud.learning_extensions import LearningExtensionsService
from test_firebase_learning_extensions import MockFirestore, MockIdentityService


class TestStudentAiTutoring(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.service = StudentAiTutoringService(self.identity)
        self.le_service = LearningExtensionsService(self.identity, None, None, None, None)

        # Teachers
        self.teacher_id = "teacher_b15_01"
        self.teacher_actor = {"id": self.teacher_id, "role": "teacher", "name": "김선생"}
        self.db.collection("teachers").document(self.teacher_id).set({
            "uid": "uid_t_b15", "name": "김선생", "email": "kim@school.kr", "active": True
        })

        self.other_teacher_id = "teacher_b15_02"
        self.other_teacher_actor = {"id": self.other_teacher_id, "role": "teacher", "name": "박선생"}
        self.db.collection("teachers").document(self.other_teacher_id).set({
            "uid": "uid_other", "name": "박선생", "email": "park@school.kr", "active": True
        })

        # Class
        self.class_id = "class_b15"
        self.db.collection("classes").document(self.class_id).set({
            "id": self.class_id, "name": "4학년 2반", "owner_id": self.teacher_id, "active": True, "status": "active"
        })

        # Students
        self.stu_id = "stu_b15_01"
        self.stu_actor = {"id": self.stu_id, "role": "student", "name": "이지은"}
        self.db.collection("students").document(self.stu_id).set({
            "id": self.stu_id, "name": "이지은", "number": "1", "active": True
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.stu_id}").set({
            "class_id": self.class_id, "student_id": self.stu_id, "number": "1", "active": True
        })

        self.other_stu_id = "stu_b15_02"
        self.other_stu_actor = {"id": self.other_stu_id, "role": "student", "name": "박민수"}
        self.db.collection("students").document(self.other_stu_id).set({
            "id": self.other_stu_id, "name": "박민수", "number": "2", "active": True
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.other_stu_id}").set({
            "class_id": self.class_id, "student_id": self.other_stu_id, "number": "2", "active": True
        })

        # Acknowledge AI Promise for Student 1 by default
        self.db.collection("studentAiAcknowledgments").document(f"{self.class_id}__{self.stu_id}").set({
            "class_id": self.class_id, "student_id": self.stu_id, "acknowledged_at": datetime.now(timezone.utc)
        })

    def _create_sample_activity(self, max_turns=5, status="active"):
        payload = {
            "class_id": self.class_id,
            "title": "분수 덧셈 생각 돋보기",
            "topic": "분모가 다른 분수의 덧셈과 통분",
            "instructions": "스스로 생각하며 질문해 보세요.",
            "max_turns": max_turns,
            "status": status,
        }
        res = self.service.save_activity(self.teacher_actor, payload)
        return res["id"]

    # -- Tests ----------------------------------------------------------------

    def test_activity_creation_and_validation(self):
        act_id = self._create_sample_activity()
        self.assertTrue(act_id)

        detail = self.service.get_activity_detail(self.teacher_actor, act_id)
        self.assertEqual(detail["title"], "분수 덧셈 생각 돋보기")
        self.assertEqual(detail["topic"], "분모가 다른 분수의 덧셈과 통분")
        self.assertEqual(detail["max_turns"], 5)
        self.assertEqual(detail["status"], "active")

        # List activities
        activities = self.service.list_activities(self.teacher_actor, self.class_id)
        self.assertEqual(len(activities), 1)
        self.assertEqual(activities[0]["id"], act_id)

    def test_activity_update_revision_conflict(self):
        act_id = self._create_sample_activity()
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_activity(self.teacher_actor, {
                "activity_id": act_id,
                "class_id": self.class_id,
                "title": "제목 변경",
                "topic": "주제 변경",
                "expected_revision": 99,
            })
        self.assertEqual(ctx.exception.code, "AI_TUTOR_REVISION_CONFLICT")

    def test_ai_promise_gate_blocks_unacknowledged_student(self):
        act_id = self._create_sample_activity()
        # Student 2 has not acknowledged AI promise
        with self.assertRaises(IdentityError) as ctx:
            self.service.start_session(self.other_stu_actor, {"activity_id": act_id})
        self.assertEqual(ctx.exception.code, "AI_PROMISE_REQUIRED")

    def test_session_start_and_welcome_message(self):
        act_id = self._create_sample_activity()
        sess = self.service.start_session(self.stu_actor, {"activity_id": act_id})
        self.assertEqual(sess["status"], "in_progress")
        self.assertEqual(sess["turn_count"], 0)
        self.assertEqual(len(sess["messages"]), 1)
        self.assertEqual(sess["messages"][0]["role"], "tutor")
        self.assertIn("정답을 바로 알려주는 대신", sess["messages"][0]["text"])

    def test_socratic_ladder_step_1_2_3(self):
        act_id = self._create_sample_activity(max_turns=6)
        self.service.start_session(self.stu_actor, {"activity_id": act_id})

        # Turn 1 (Step 1: 생각 유도 질문)
        chat1 = self.service.chat(self.stu_actor, {
            "activity_id": act_id, "message": "분모가 다른데 어떻게 더하나요?"
        })
        self.assertEqual(chat1["turn_count"], 1)
        self.assertIn("단서나 조건", chat1["response"])

        # Turn 2
        chat2 = self.service.chat(self.stu_actor, {
            "activity_id": act_id, "message": "1/2와 1/4을 더해야 해요."
        })
        self.assertEqual(chat2["turn_count"], 2)

        # Turn 3 (Step 2: 개념 단서 제공)
        chat3 = self.service.chat(self.stu_actor, {
            "activity_id": act_id, "message": "분모를 같게 만들어야 하나요?"
        })
        self.assertEqual(chat3["turn_count"], 3)
        self.assertIn("원리나 공식", chat3["response"])

        # Turn 5 (Step 3: 풀이 전략 제안)
        self.service.chat(self.stu_actor, {"activity_id": act_id, "message": "통분을 배웠어요."})
        chat5 = self.service.chat(self.stu_actor, {
            "activity_id": act_id, "message": "1/2을 2/4로 바꾸면 될 것 같아요."
        })
        self.assertEqual(chat5["turn_count"], 5)
        self.assertIn("해결 전략을 마무리", chat5["response"])

    def test_anti_solution_guardrail_demanding_answers(self):
        act_id = self._create_sample_activity()
        self.service.start_session(self.stu_actor, {"activity_id": act_id})

        # Direct demand for answers
        for prompt in ["정답 알려줘", "답 뭐야?", "과제 대신 써줘", "그냥 답을 말해"]:
            res = self.service.chat(self.stu_actor, {"activity_id": act_id, "message": prompt})
            self.assertIn("정답을 바로 알려줄 수는 없어요", res["response"])
            self.assertIn("스스로 생각하는 과정", res["response"])

    def test_max_turns_limit_enforced(self):
        act_id = self._create_sample_activity(max_turns=3)
        self.service.start_session(self.stu_actor, {"activity_id": act_id})

        self.service.chat(self.stu_actor, {"activity_id": act_id, "message": "질문 1"})
        self.service.chat(self.stu_actor, {"activity_id": act_id, "message": "질문 2"})
        chat3 = self.service.chat(self.stu_actor, {"activity_id": act_id, "message": "질문 3"})
        self.assertTrue(chat3["is_last_turn"])

        # 4th attempt should be blocked
        with self.assertRaises(IdentityError) as ctx:
            self.service.chat(self.stu_actor, {"activity_id": act_id, "message": "질문 4"})
        self.assertEqual(ctx.exception.code, "MAX_TURNS_REACHED")

    def test_reflection_submission_and_completion(self):
        act_id = self._create_sample_activity(max_turns=3)
        self.service.start_session(self.stu_actor, {"activity_id": act_id})
        self.service.chat(self.stu_actor, {"activity_id": act_id, "message": "질문 1"})

        # Submit reflection
        ref_res = self.service.submit_reflection(self.stu_actor, {
            "activity_id": act_id, "reflection": "분모가 다를 때는 통분을 해서 더해야 한다는 것을 알게 되었습니다."
        })
        self.assertEqual(ref_res["status"], "completed")

        # Session should now be completed
        with self.assertRaises(IdentityError) as ctx:
            self.service.chat(self.stu_actor, {"activity_id": act_id, "message": "추가 질문"})
        self.assertEqual(ctx.exception.code, "SESSION_COMPLETED")

    def test_teacher_review_and_feedback(self):
        act_id = self._create_sample_activity()
        self.service.start_session(self.stu_actor, {"activity_id": act_id})
        self.service.chat(self.stu_actor, {"activity_id": act_id, "message": "질문 1"})
        self.service.submit_reflection(self.stu_actor, {"activity_id": act_id, "reflection": "통분의 원리를 배웠습니다."})

        # Teacher reviews session
        detail = self.service.get_session_detail(self.teacher_actor, act_id, self.stu_id)
        self.assertEqual(detail["student_id"], self.stu_id)
        self.assertEqual(detail["reflection"], "통분의 원리를 배웠습니다.")
        self.assertFalse(detail["teacher_reviewed"])

        rev_res = self.service.review_session(self.teacher_actor, {
            "activity_id": act_id,
            "student_id": self.stu_id,
            "teacher_comment": "스스로 원리를 아주 잘 찾아냈습니다. 칭찬합니다!",
            "expected_revision": detail["revision"],
        })
        self.assertEqual(rev_res["status"], "reviewed")

        updated = self.service.get_session_detail(self.teacher_actor, act_id, self.stu_id)
        self.assertTrue(updated["teacher_reviewed"])
        self.assertEqual(updated["teacher_comment"], "스스로 원리를 아주 잘 찾아냈습니다. 칭찬합니다!")

    def test_teacher_kill_switch_pause_and_close(self):
        act_id = self._create_sample_activity()
        self.service.start_session(self.stu_actor, {"activity_id": act_id})

        # Teacher pauses activity
        self.service.save_activity(self.teacher_actor, {
            "activity_id": act_id, "class_id": self.class_id, "title": "분수 돋보기",
            "topic": "분수", "status": "paused", "expected_revision": 0,
        })

        with self.assertRaises(IdentityError) as ctx:
            self.service.chat(self.stu_actor, {"activity_id": act_id, "message": "질문"})
        self.assertEqual(ctx.exception.code, "ACTIVITY_PAUSED")

        # Teacher closes activity
        self.service.save_activity(self.teacher_actor, {
            "activity_id": act_id, "class_id": self.class_id, "title": "분수 돋보기",
            "topic": "분수", "status": "closed", "expected_revision": 1,
        })

        with self.assertRaises(IdentityError) as ctx:
            self.service.chat(self.stu_actor, {"activity_id": act_id, "message": "질문"})
        self.assertEqual(ctx.exception.code, "ACTIVITY_CLOSED")

    def test_immediate_deletion_by_teacher(self):
        act_id = self._create_sample_activity()
        self.service.start_session(self.stu_actor, {"activity_id": act_id})
        self.service.chat(self.stu_actor, {"activity_id": act_id, "message": "질문 1"})

        # Teacher purges session
        del_res = self.service.delete_session(self.teacher_actor, {
            "activity_id": act_id, "student_id": self.stu_id
        })
        self.assertEqual(del_res["status"], "deleted")

        # Session should no longer exist
        with self.assertRaises(IdentityError) as ctx:
            self.service.get_session_detail(self.teacher_actor, act_id, self.stu_id)
        self.assertEqual(ctx.exception.code, "SESSION_NOT_FOUND")

    def test_student_privacy_isolation(self):
        act_id = self._create_sample_activity()
        self.service.start_session(self.stu_actor, {"activity_id": act_id})

        # Student cannot view another student's session
        with self.assertRaises(IdentityError) as ctx:
            self.service.get_session_detail(self.other_stu_actor, act_id, self.stu_id)
        # Even if passed, student query only returns their own
        other_detail = self.service.get_session_detail(self.other_stu_actor, act_id)
        self.assertEqual(other_detail.get("status"), "not_started")

    def test_dispatcher_integration(self):
        # 1. Save activity via dispatcher
        act_payload = {
            "class_id": self.class_id,
            "title": "디스패처 튜터링",
            "topic": "삼각형의 내각의 합",
            "max_turns": 4,
            "status": "active",
        }
        res = self.le_service.write(self.teacher_actor, "ai-tutoring-activity-save", act_payload)
        self.assertEqual(res["status"], "active")
        act_id = res["id"]

        # 2. List activities via dispatcher
        acts = self.le_service.read(self.teacher_actor, "ai-tutoring-activities", {"class_id": [self.class_id]})
        self.assertTrue(any(a["id"] == act_id for a in acts))

        # 3. Start session via dispatcher
        s_res = self.le_service.write(self.stu_actor, "ai-tutoring-session-start", {"activity_id": act_id})
        self.assertEqual(s_res["status"], "in_progress")

        # 4. Chat via dispatcher
        chat_res = self.le_service.write(self.stu_actor, "ai-tutoring-chat", {
            "activity_id": act_id, "message": "삼각형 세 각을 더하면 몇 도인가요?"
        })
        self.assertEqual(chat_res["turn_count"], 1)

        # 5. Reflection via dispatcher
        ref_res = self.le_service.write(self.stu_actor, "ai-tutoring-reflection-submit", {
            "activity_id": act_id, "reflection": "삼각형의 세 각의 합은 180도라는 것을 알았습니다."
        })
        self.assertEqual(ref_res["status"], "completed")

        # 6. Session detail via dispatcher
        detail = self.le_service.read(self.teacher_actor, "ai-tutoring-session-detail", {
            "activity_id": [act_id], "student_id": [self.stu_id]
        })
        self.assertEqual(detail["reflection"], "삼각형의 세 각의 합은 180도라는 것을 알았습니다.")

        # 7. Review via dispatcher
        rev_res = self.le_service.write(self.teacher_actor, "ai-tutoring-session-review", {
            "activity_id": act_id, "student_id": self.stu_id, "teacher_comment": "참 잘했어요!",
            "expected_revision": detail["revision"],
        })
        self.assertEqual(rev_res["status"], "reviewed")

        # 8. Delete via dispatcher
        del_res = self.le_service.write(self.teacher_actor, "ai-tutoring-session-delete", {
            "activity_id": act_id, "student_id": self.stu_id
        })
        self.assertEqual(del_res["status"], "deleted")


if __name__ == "__main__":
    unittest.main()
