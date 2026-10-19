"""Unit tests for EvaluationGrowthMixin and MOE school record guidelines."""
import unittest
from datetime import datetime, timezone

from cloud.evaluation_growth import EvaluationGrowthMixin, validate_school_record_guidelines
from cloud.identity import IdentityError
try:
    from tests.test_growth_timeline import MockFirestore, MockIdentityService
except ImportError:
    from test_growth_timeline import MockFirestore, MockIdentityService


class SchoolRecordGuidelineTests(unittest.TestCase):
    def test_returns_advisory_for_dogmatic_expressions(self):
        warnings = validate_school_record_guidelines("학생은 완벽히 이해하고 성실히 참여함.")
        self.assertEqual(len(warnings), 2)
        self.assertTrue(all("구체적 관찰·수행 사실" in warning for warning in warnings))

    def test_neutral_text_and_empty_input_have_no_warnings(self):
        self.assertEqual(validate_school_record_guidelines("자료를 비교해 차이를 설명함."), [])
        self.assertEqual(validate_school_record_guidelines(""), [])


class MockGrowthService(EvaluationGrowthMixin):
    def __init__(self, db, identity):
        self.db = db
        self.identity = identity

    def _teacher(self, actor):
        if not actor or actor.get("role") != "teacher":
            raise IdentityError("교사 권한이 필요합니다.", 403, "ACCESS_DENIED")
        return actor["id"]

    def _teacher_uid(self, actor):
        return actor.get("uid") or actor["id"]


class EvaluationGrowthTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.svc = MockGrowthService(self.db, self.identity)

        self.class_id = "c1"
        self.teacher_id = "t1"
        self.student_id = "s1"
        self.peer_id = "s2"

        self.actor_teacher = {"id": self.teacher_id, "role": "teacher"}
        self.actor_student = {"id": self.student_id, "role": "student"}
        self.actor_peer = {"id": self.peer_id, "role": "student"}

        self.db.collection("classes").document(self.class_id).set({
            "id": self.class_id, "owner_id": self.teacher_id, "active": True
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.student_id}").set({
            "class_id": self.class_id, "student_id": self.student_id, "number": "3", "active": True
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.peer_id}").set({
            "class_id": self.class_id, "student_id": self.peer_id, "number": "4", "active": True
        })
        self.db.collection("students").document(self.student_id).set({"id": self.student_id, "name": "김학생"})
        self.db.collection("students").document(self.peer_id).set({"id": self.peer_id, "name": "이학생"})

    def test_create_and_list_observations(self):
        # 1. Teacher creates public and private observations
        self.svc.create_observation(self.actor_teacher, {
            "class_id": self.class_id, "student_id": self.student_id,
            "note_text": "공개 관찰 기록", "is_public": True
        })
        self.svc.create_observation(self.actor_teacher, {
            "class_id": self.class_id, "student_id": self.student_id,
            "note_text": "비공개 관찰 기록", "is_public": False
        })

        # 2. Teacher sees both
        t_obs = self.svc.list_observations(self.actor_teacher, self.class_id, self.student_id)
        self.assertEqual(len(t_obs), 2)

        # 3. Student sees only public
        s_obs = self.svc.list_observations(self.actor_student, self.class_id, self.student_id)
        self.assertEqual(len(s_obs), 1)
        self.assertEqual(s_obs[0]["note_text"], "공개 관찰 기록")

        # 4. Student cannot access peer observations
        with self.assertRaises(IdentityError) as ctx:
            self.svc.list_observations(self.actor_student, self.class_id, self.peer_id)
        self.assertEqual(ctx.exception.status, 403)

    def test_growth_portfolio_unassessed_masking(self):
        # Create assignment and answer versions
        aid = "asgn1"
        self.db.collection("assignments").document(aid).set({
            "id": aid, "class_id": self.class_id,
            "snapshot": {"title": "실험 보고서", "subject": "과학"}
        })
        self.db.collection("answers").document(f"{aid}__{self.student_id}").set({
            "id": "ans1", "assignment_id": aid, "student_id": self.student_id
        })
        self.db.collection("answerVersions").document("v1").set({
            "id": "v1", "answer_id": "ans1", "version": 1, "body": "1차 답안", "saved_at": "2026-10-10T10:00:00Z"
        })
        # Unconfirmed / not public grading
        self.db.collection("gradingResults").document("g1").set({
            "answer_version_id": "v1", "confirmed": False, "public": False, "total_score": 0
        })

        # Public observation
        self.svc.create_observation(self.actor_teacher, {
            "class_id": self.class_id, "student_id": self.student_id,
            "note_text": "성실한 실험 태도", "is_public": True
        })

        portfolio = self.svc.generate_growth_portfolio(self.actor_teacher, self.class_id, self.student_id)
        self.assertEqual(portfolio["student_name"], "김학생")
        self.assertEqual(portfolio["student_number"], "3")

        # Unconfirmed must show as "미평가" (never 0)
        v_traj = portfolio["version_trajectories"][0]
        self.assertEqual(v_traj["evaluation"]["status"], "미평가")
        self.assertEqual(v_traj["evaluation"]["level"], "미평가")


if __name__ == "__main__":
    unittest.main()
