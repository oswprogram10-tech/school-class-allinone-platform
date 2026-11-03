import unittest
from unittest.mock import patch

from cloud.classroom_data import ClassroomDataService
from cloud.identity import IdentityError
from test_classroom_toolkit import MockFirestore, MockIdentityService


class AcademicProfileTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.actor = {"id": "teacher-a", "role": "teacher", "school_id": "school-a"}
        self.db.collection("teachers").document("teacher-a").set({"uid": "uid-a"})
        self.db.collection("classes").document("class-a").set({"id": "class-a", "name": "합성 학급", "active": True, "owner_id": "teacher-a", "school_id": "school-a"})
        self.identity._teacher_profile = lambda uid: {"school_id": "school-a", "membership_status": "active"}
        self.identity.authorize_teacher_class = lambda uid, cid, *args, **kw: self.db.collection("classes").document(cid).get().to_dict()
        self.service = ClassroomDataService(self.identity)
        self.payload = dict(class_id="class-a", school_level="elementary", academic_year=2026, grade_level=6, term=2, expected_revision=0)
        self.patch = patch("google.cloud.firestore.transactional", self.identity._transactional)
        self.patch.start(); self.addCleanup(self.patch.stop)

    def test_owner_updates_revision_and_audit_without_rewriting_old_grade(self):
        saved = self.service.save_academic_profile(self.actor, self.payload)
        self.assertEqual(saved["academic_revision"], 1)
        room = self.db.collection("classes").document("class-a").get().to_dict()
        self.assertEqual(room["grade_level"], 6)
        self.assertEqual(room["academic_updated_by"], "teacher-a")
        self.assertEqual(len(list(self.db.collection("auditLogs").stream())), 1)
        with self.assertRaises(IdentityError) as conflict:
            self.service.save_academic_profile(self.actor, self.payload)
        self.assertEqual(conflict.exception.status, 409)

    def test_co_teacher_cannot_change_academic_authority(self):
        self.db.collection("classes").document("class-a").update({"owner_id": "other"})
        with self.assertRaises(IdentityError) as denied:
            self.service.save_academic_profile(self.actor, self.payload)
        self.assertEqual(denied.exception.status, 403)

    def test_invalid_grade_term_year_and_boolean_are_rejected_before_writes(self):
        for values in ({"grade_level": 7}, {"school_level": "middle", "grade_level": 4}, {"term": True}, {"academic_year": 1999}, {"term": 3}, {"grade_level": "6"}):
            with self.subTest(values=values), self.assertRaises(IdentityError):
                self.service.save_academic_profile(self.actor, {**self.payload, **values})
        self.assertNotIn("academic_revision", self.db.collection("classes").document("class-a").get().to_dict())

    def test_roster_contains_only_confirmed_eligible_owned_classes_and_minimal_student_fields(self):
        self.service.save_academic_profile(self.actor, self.payload)
        self.db.collection("classes").document("other-grade").set({"active": True, "owner_id": "teacher-a", "school_id": "school-a", "school_level": "elementary", "grade_level": 5, "term": 2, "academic_revision": 1})
        self.db.collection("classes").document("unconfirmed").set({"active": True, "owner_id": "teacher-a", "school_id": "school-a", "grade": "6"})
        self.service.list_students = lambda actor, cid: [{"id": "student-a", "name": "합성 학생", "login": "must-not-export", "code": "must-not-export"}]
        result = self.service.transition_roster(self.actor)
        self.assertEqual(len(result["classes"]), 1)
        self.assertEqual(result["classes"][0]["period"], "ELEM_6_TERM_2")
        self.assertEqual(result["classes"][0]["students"], [{"id": "student-a", "name": "합성 학생"}])

    def test_revoked_school_membership_cannot_export_roster(self):
        self.identity._teacher_profile = lambda uid: {"school_id": "school-b", "membership_status": "active"}
        with self.assertRaises(IdentityError): self.service.transition_roster(self.actor)


if __name__ == "__main__": unittest.main()
