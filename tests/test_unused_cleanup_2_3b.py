"""Behaviour record for the 2-3b unused-local cleanup (synthetic fakes only).

Each permission check that used to be stored in an unused local must still be
called exactly once, and an exception from it must reach the caller untouched.
"""
import unittest

from cloud.evaluation_materials import EvaluationMaterialsService
from cloud.identity import IdentityError
from cloud.jigsaw_inquiry import JigsawInquiryMixin


class Sentinel(Exception):
    pass


class FakeSnap:
    exists = False

    def to_dict(self):
        return {}


class FakeDocument:
    def __init__(self, owner):
        self.owner = owner

    def get(self):
        self.owner.calls.append("db_get")
        return FakeSnap()


class FakeCollection:
    def __init__(self, owner):
        self.owner = owner

    def document(self, _doc_id):
        self.owner.calls.append("db_document")
        return FakeDocument(self.owner)


class FakeRetentionService:
    def __init__(self, uid_raises):
        self.calls = []
        self.uid_raises = uid_raises

    def _teacher(self, actor):
        self.calls.append(("_teacher", actor))
        return "teacher-1"

    def _teacher_uid(self, actor):
        self.calls.append(("_teacher_uid", actor))
        if self.uid_raises:
            raise Sentinel("teacher uid check")
        return "uid-1"

    @property
    def db(self):
        return self

    def collection(self, _name):
        self.calls.append("db_collection")
        return FakeCollection(self)


class FakeJigsawService:
    def __init__(self, owner_raises):
        self.calls = []
        self.owner_raises = owner_raises

    def _verify_activity_owner(self, actor, activity_id):
        self.calls.append(("_verify_activity_owner", actor, activity_id))
        if self.owner_raises:
            raise Sentinel("owner check")
        return {"id": activity_id}

    def _commit_jigsaw_revision(self, *args, **kwargs):
        self.calls.append("_commit_jigsaw_revision")
        return {}


class UnusedCleanup23bTests(unittest.TestCase):
    def test_save_retention_policy_propagates_teacher_uid_error(self):
        fake = FakeRetentionService(uid_raises=True)
        with self.assertRaises(Sentinel):
            EvaluationMaterialsService.save_retention_policy(fake, "actor-1", {"class_id": "class-1"})
        self.assertEqual(fake.calls, [("_teacher", "actor-1"), ("_teacher_uid", "actor-1")])

    def test_save_retention_policy_calls_teacher_uid_once(self):
        fake = FakeRetentionService(uid_raises=False)
        with self.assertRaises(IdentityError):
            EvaluationMaterialsService.save_retention_policy(fake, "actor-1", {"class_id": "class-1"})
        self.assertEqual(fake.calls.count(("_teacher_uid", "actor-1")), 1)
        self.assertEqual(fake.calls[:2], [("_teacher", "actor-1"), ("_teacher_uid", "actor-1")])

    def test_save_retention_policy_checks_teacher_uid_before_reading_the_payload(self):
        # A payload without a class id is refused only after the uid check: the check's error wins.
        fake = FakeRetentionService(uid_raises=True)
        with self.assertRaises(Sentinel):
            EvaluationMaterialsService.save_retention_policy(fake, "actor-1", {})
        self.assertEqual(fake.calls, [("_teacher", "actor-1"), ("_teacher_uid", "actor-1")])

    def test_exemption_propagates_owner_check_error_before_other_work(self):
        fake = FakeJigsawService(owner_raises=True)
        with self.assertRaises(Sentinel):
            JigsawInquiryMixin.set_student_jigsaw_exemption(
                fake, {"id": "teacher-1"}, "act-1", {"student_id": "s1", "reason": "synthetic"})
        self.assertEqual(fake.calls, [("_verify_activity_owner", {"id": "teacher-1"}, "act-1")])

    def test_exemption_calls_owner_check_once_first(self):
        fake = FakeJigsawService(owner_raises=False)
        with self.assertRaises(IdentityError):
            JigsawInquiryMixin.set_student_jigsaw_exemption(fake, {"id": "teacher-1"}, "act-1", {})
        self.assertEqual(fake.calls, [("_verify_activity_owner", {"id": "teacher-1"}, "act-1")])


if __name__ == "__main__":
    unittest.main()
