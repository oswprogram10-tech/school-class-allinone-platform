"""MENU-M3: ai-promise-status on the online server, with the in-memory Firestore stand-in."""
import unittest
from datetime import datetime, timezone

from cloud.identity import IdentityError
from cloud.learning_extensions import LearningExtensionsService, READ_ACTIONS
from test_firebase_learning_extensions import (
    MockAssessmentService, MockFirestore, MockIdentityService, MockMaterialsService)

OWNER = {"id": "t_alice", "role": "teacher"}
OUTSIDER = {"id": "t_bob", "role": "teacher"}
STUDENT = {"id": "s1", "role": "student"}


class AiPromiseStatusTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        identity = MockIdentityService(self.db)
        self.service = LearningExtensionsService(identity, MockAssessmentService(identity), MockMaterialsService(self.db), None, None)
        for tid in ("t_alice", "t_bob"):
            self.db.collection("teachers").document(tid).set({"id": tid, "uid": tid, "name": tid, "active": True})
        for cid in ("class_1", "class_2"):
            self.db.collection("classes").document(cid).set({"id": cid, "owner_id": "t_alice", "active": True})
        # Numbers are deliberately out of order and one is not numeric, to check the sort.
        self.student("s1", "김하늘", "10")
        self.student("s2", "이바다", "2")
        self.student("s3", "박구름", "1")

    def student(self, sid, name, number, class_id="class_1", active=True, member_active=True):
        self.db.collection("students").document(sid).set({"id": sid, "name": name, "active": active})
        self.db.collection("classMemberships").document(f"{class_id}__{sid}").set(
            {"class_id": class_id, "student_id": sid, "number": number, "active": member_active})

    def ack(self, sid, class_id="class_1"):
        self.db.collection("studentAiAcknowledgments").document(f"{class_id}__{sid}").set(
            {"class_id": class_id, "student_id": sid, "acknowledged_at": datetime(2026, 11, 24, 1, 2, 3, tzinfo=timezone.utc)})

    def read(self, actor=OWNER, class_id="class_1"):
        return self.service.read(actor, "ai-promise-status", {"class_id": [class_id]})

    def test_action_is_registered_as_a_read(self):
        self.assertIn("ai-promise-status", READ_ACTIONS)

    def test_unsaved_then_saved_promise(self):
        self.assertIsNone(self.read()["updated_at"])
        self.service.write(OWNER, "ai-promise-save", {"class_id": "class_1", "rules": ["규칙"]})
        self.assertIsNotNone(self.read()["updated_at"])

    def test_counts_names_and_number_order(self):
        self.ack("s2")
        result = self.read()
        self.assertEqual((result["total"], result["acknowledged"]), (3, 1))
        self.assertEqual([s["student_id"] for s in result["students"]], ["s3", "s2", "s1"])
        by_id = {s["student_id"]: s for s in result["students"]}
        self.assertIsNotNone(by_id["s2"]["acknowledged_at"])
        self.assertIsNone(by_id["s1"]["acknowledged_at"])
        self.assertIsNone(by_id["s3"]["acknowledged_at"])
        self.assertEqual(by_id["s3"]["name"], "박구름")

    def test_other_class_acknowledgements_do_not_mix_in(self):
        self.student("s9", "다른반", "1", class_id="class_2")
        self.ack("s9", class_id="class_2")
        self.ack("s1", class_id="class_2")
        result = self.read()
        self.assertEqual(result["acknowledged"], 0)
        self.assertNotIn("s9", [s["student_id"] for s in result["students"]])
        self.assertEqual(self.read(class_id="class_2")["acknowledged"], 1)

    def test_archived_and_removed_students_are_left_out_like_the_roster(self):
        self.student("s4", "보관", "4", active=False)
        self.student("s5", "전출", "5", member_active=False)
        self.ack("s4")
        self.ack("s5")
        result = self.read()
        self.assertEqual(result["total"], 3)
        self.assertEqual(result["acknowledged"], 0)

    def test_teacher_without_class_access_and_students_are_refused(self):
        for actor in (OUTSIDER, STUDENT, None, {}):
            with self.assertRaises(IdentityError) as caught:
                self.read(actor)
            self.assertEqual(caught.exception.status, 403)

    def test_co_teacher_with_read_grant_may_read_and_without_may_not(self):
        with self.assertRaises(IdentityError):
            self.read(OUTSIDER)
        self.db.collection("classTeacherGrants").document("class_1__t_bob").set(
            {"class_id": "class_1", "teacher_id": "t_bob", "actions": ["read"], "subjects": ["과학"]})
        self.assertEqual(self.read(OUTSIDER)["total"], 3)
        self.db.collection("classTeacherGrants").document("class_1__t_bob").set(
            {"class_id": "class_1", "teacher_id": "t_bob", "actions": ["grade"], "subjects": []})
        with self.assertRaises(IdentityError):
            self.read(OUTSIDER)

    def test_reading_writes_nothing(self):
        self.ack("s1")
        before = self.db.collection("studentAiAcknowledgments").document("class_1__s1").get().to_dict()
        self.read()
        self.assertEqual(before, self.db.collection("studentAiAcknowledgments").document("class_1__s1").get().to_dict())
        self.assertEqual(list(self.db.collection("auditLogs").stream()), [])


if __name__ == "__main__":
    unittest.main()
