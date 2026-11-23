"""MENU-M2: teacher-readiness on the online server, with the in-memory Firestore stand-in."""
import unittest

from cloud.identity import IdentityError
from cloud.learning_extensions import LearningExtensionsService, READ_ACTIONS
from test_firebase_learning_extensions import (
    MockAssessmentService, MockFirestore, MockIdentityService, MockMaterialsService)

ALICE = {"id": "t_alice", "role": "teacher"}
BOB = {"id": "t_bob", "role": "teacher"}
STUDENT = {"id": "s_x", "role": "student"}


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
        self.assertEqual(self.read(ALICE), {"curriculum": False, "graded": False})

    def test_reviewed_release_counts_and_a_missing_review_status_counts_like_the_adaptive_check(self):
        self.release("r1", review_status=None)
        self.assertEqual(self.read(ALICE), {"curriculum": True, "graded": False})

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
        self.assertEqual(self.read(ALICE), {"curriculum": False, "graded": True})

    def test_other_teachers_data_is_not_counted(self):
        self.release("r1", owner="t_bob")
        self.grading("g1", grader="t_bob")
        self.assertEqual(self.read(ALICE), {"curriculum": False, "graded": False})
        self.assertEqual(self.read(BOB), {"curriculum": True, "graded": True})

    def test_student_and_missing_actor_are_refused(self):
        for actor in (STUDENT, None, {}):
            with self.assertRaises(IdentityError) as caught:
                self.read(actor)
            self.assertEqual(caught.exception.status, 403)

    def test_reading_writes_nothing(self):
        self.release("r1")
        before = dict(self.db.collection("curriculumReleases").document("r1").get().to_dict())
        self.read(ALICE)
        self.assertEqual(before, self.db.collection("curriculumReleases").document("r1").get().to_dict())


if __name__ == "__main__":
    unittest.main()
