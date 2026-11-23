"""MENU-M2: teacher-readiness on the online server, with the in-memory Firestore stand-in."""
import unittest

from cloud.identity import IdentityError
from cloud.learning_extensions import LearningExtensionsService, READ_ACTIONS
from test_firebase_learning_extensions import (
    MockAssessmentService, MockFirestore, MockIdentityService, MockMaterialsService)

ALICE = {"id": "t_alice", "role": "teacher"}
BOB = {"id": "t_bob", "role": "teacher"}
STUDENT = {"id": "s_x", "role": "student"}
NONE = {"curriculum": False, "graded": False, "inquiry": False, "courses": False, "adaptive": False}


class TeacherReadinessOnlineTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        identity = MockIdentityService(self.db)
        self.service = LearningExtensionsService(identity, MockAssessmentService(identity), MockMaterialsService(self.db), None, None)

    def read(self, actor):
        return self.service.read(actor, "teacher-readiness", {})

    def release(self, rid, owner="t_alice", archived=False, review_status="reviewed"):
        document = {} if review_status is None else {"review_status": review_status}
        self.db.collection("curriculumReleases").document(rid).set(
            {"owner_id": owner, "archived": archived, "document": document})

    def grading(self, gid, grader="t_alice", confirmed=True):
        self.db.collection("gradingResults").document(gid).set(
            {"grader_id": grader, "confirmed": confirmed, "answer_version_id": "v1"})

    def test_action_is_registered_as_a_read(self):
        self.assertIn("teacher-readiness", READ_ACTIONS)

    def test_nothing_yet(self):
        self.assertEqual(self.read(ALICE), NONE)

    def test_reviewed_release_counts_and_a_missing_review_status_counts_like_the_adaptive_check(self):
        self.release("r1", review_status=None)
        self.assertEqual(self.read(ALICE), {**NONE, "curriculum": True})

    def test_unverified_only_or_archived_only_does_not_count(self):
        self.release("r1", review_status="unverified")
        self.release("r2", archived=True)
        self.assertFalse(self.read(ALICE)["curriculum"])
        self.release("r3")
        self.assertTrue(self.read(ALICE)["curriculum"])

    def test_confirmed_grading_counts_and_unconfirmed_does_not(self):
        self.grading("g1", confirmed=False)
        self.assertFalse(self.read(ALICE)["graded"])
        self.grading("g2", confirmed=True)
        self.assertEqual(self.read(ALICE), {**NONE, "graded": True})

    def test_other_teachers_data_is_not_counted(self):
        self.release("r1", owner="t_bob")
        self.grading("g1", grader="t_bob")
        self.assertEqual(self.read(ALICE), NONE)
        self.assertEqual(self.read(BOB), {**NONE, "curriculum": True, "graded": True})

    def test_student_and_missing_actor_are_refused(self):
        for actor in (STUDENT, None, {}):
            with self.assertRaises(IdentityError) as caught:
                self.read(actor)
            self.assertEqual(caught.exception.status, 403)

    def test_inquiry_counts_only_my_own_activity(self):
        self.db.collection("inquiryActivities").document("i1").set({"teacher_id": "t_bob", "class_id": "c"})
        self.assertFalse(self.read(ALICE)["inquiry"])
        self.db.collection("inquiryActivities").document("i2").set({"teacher_id": "t_alice", "class_id": "c"})
        self.assertTrue(self.read(ALICE)["inquiry"])

    def test_courses_count_own_or_shared_plans_but_never_the_builtin_one(self):
        plans = self.db.collection("lessonTemplates")
        plans.document("b").set({"created_by": "t_alice", "is_builtin": True})
        self.assertFalse(self.read(ALICE)["courses"])
        plans.document("p_bob").set({"created_by": "t_bob", "title": "남의 수업"})
        self.assertFalse(self.read(ALICE)["courses"])
        self.db.collection("lessonTemplateEditors").document("e0").set({"template_id": "p_bob", "teacher_id": "t_alice", "active": False})
        self.assertFalse(self.read(ALICE)["courses"], "an ended share does not count")
        self.db.collection("lessonTemplateEditors").document("e1").set({"template_id": "p_bob", "teacher_id": "t_alice", "active": True})
        self.assertTrue(self.read(ALICE)["courses"], "a plan shared with me is listed as mine")
        self.assertTrue(self.read(BOB)["courses"], "Bob owns p_bob")
        plans.document("p_a").set({"created_by": "t_alice", "title": "내 수업"})
        self.db.collection("lessonTemplateEditors").document("e1").set({"template_id": "p_bob", "teacher_id": "t_alice", "active": False})
        self.assertTrue(self.read(ALICE)["courses"])

    def test_adaptive_counts_only_my_unarchived_paths(self):
        paths = self.db.collection("adaptiveDiagnosticPaths")
        paths.document("a1").set({"owner_id": "t_bob", "title": "x"})
        paths.document("a2").set({"owner_id": "t_alice", "title": "x", "archived": True})
        self.assertFalse(self.read(ALICE)["adaptive"])
        paths.document("a3").set({"owner_id": "t_alice", "title": "x"})
        self.assertTrue(self.read(ALICE)["adaptive"])

    def grant(self, gid, class_id="class_a", **fields):
        self.db.collection("classTeacherGrants").document(gid).set(
            {"class_id": class_id, "teacher_id": "t_bob", "actions": ["grade"], **fields})

    def test_graded_widens_when_a_co_teacher_grant_is_live_on_my_class(self):
        self.db.collection("classes").document("class_a").set({"owner_id": "t_alice", "active": True})
        self.db.collection("classes").document("class_b").set({"owner_id": "t_bob", "active": True})
        self.assertFalse(self.read(ALICE)["graded"])
        self.grant("g_b", class_id="class_b", teacher_id="t_alice")
        self.assertFalse(self.read(ALICE)["graded"], "a grant on someone else's class is not mine to count")
        self.grant("g_rev", revoked=True)
        self.assertFalse(self.read(ALICE)["graded"], "revoked")
        self.grant("g_exp", expires_at=1)
        self.assertFalse(self.read(ALICE)["graded"], "expired")
        self.grant("g_pending", status="pending")
        self.assertFalse(self.read(ALICE)["graded"], "not accepted")
        self.grant("g_live")
        self.assertTrue(self.read(ALICE)["graded"])
        self.assertTrue(self.read(BOB)["graded"], "Bob owns class_b, which has a live grant")

    def test_graded_widening_ignores_an_inactive_class(self):
        self.db.collection("classes").document("class_a").set({"owner_id": "t_alice", "active": False})
        self.grant("g_live")
        self.assertFalse(self.read(ALICE)["graded"])

    def test_reading_writes_nothing(self):
        self.release("r1")
        before = dict(self.db.collection("curriculumReleases").document("r1").get().to_dict())
        self.read(ALICE)
        self.assertEqual(before, self.db.collection("curriculumReleases").document("r1").get().to_dict())


if __name__ == "__main__":
    unittest.main()
