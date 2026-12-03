"""Behaviour record for the 2-3a unused-name cleanup (synthetic fakes only).

Each permission check that used to be stored in an unused local must still be
called exactly once, and an exception from it must reach the caller untouched.
"""
import contextlib
import unittest

from cloud.evaluation_ai_live import EvaluationAILiveWorkflowMixin
from cloud.evaluation_growth import EvaluationGrowthMixin
from 서버.essay_features import EssayFeatureMixin
from 서버.essay_service import EssayService


class Sentinel(Exception):
    pass


class FakeTeacherCheck:
    def __init__(self):
        self.calls = []

    def _teacher(self, actor):
        self.calls.append(("_teacher", actor))
        raise Sentinel("teacher check")


class FakeDb:
    pass


class FakeLocalService(EssayFeatureMixin):
    def __init__(self, role_raises=False):
        self.calls = []
        self.role_raises = role_raises
        self.db = FakeDb()

    @contextlib.contextmanager
    def connection(self):
        yield self.db

    def role(self, db, actor, role):
        self.calls.append(("role", actor, role))
        if self.role_raises:
            raise Sentinel("role check")
        return {"id": actor}

    def class_access(self, db, actor, class_id, action):
        self.calls.append(("class_access", actor, class_id, action))
        raise Sentinel("class access check")

    def _video_link(self, value):
        return value

    def _video_prompts(self, raw):
        return []


class UnusedCleanup23aTests(unittest.TestCase):
    def test_ai_batch_preview_still_checks_teacher_first(self):
        fake = FakeTeacherCheck()
        with self.assertRaises(Sentinel):
            EvaluationAILiveWorkflowMixin.ai_batch_preview(fake, "actor-1", {"assignment_id": "a1"})
        self.assertEqual(fake.calls, [("_teacher", "actor-1")])

    def test_generate_school_record_draft_still_checks_teacher_first(self):
        fake = FakeTeacherCheck()
        with self.assertRaises(Sentinel):
            EvaluationGrowthMixin.generate_school_record_draft(fake, "actor-1", "c1", "s1", "국어")
        self.assertEqual(fake.calls, [("_teacher", "actor-1")])

    def test_video_activity_save_still_checks_class_access(self):
        fake = FakeLocalService()
        payload = {"title": "synthetic title", "class_id": "class-1", "rights_confirmed": True}
        with self.assertRaises(Sentinel):
            EssayFeatureMixin.video_activity_save(fake, "teacher-1", payload)
        self.assertEqual(fake.calls, [("role", "teacher-1", "teacher"),
                                      ("class_access", "teacher-1", "class-1", "assign")])

    def test_account_still_checks_teacher_role(self):
        fake = FakeLocalService(role_raises=True)
        with self.assertRaises(Sentinel):
            EssayService.account(fake, "teacher-1", {"student_id": "s1"})
        self.assertEqual(fake.calls, [("role", "teacher-1", "teacher")])


if __name__ == "__main__":
    unittest.main()
