"""MENU-M2: teacher-readiness on the classroom PC server. Synthetic data only."""
import copy
import unittest

import test_essay_workflow as fixture
from test_essay_curriculum import package
from 서버.essay_service import EssayError


NONE = {'curriculum': False, 'graded': False, 'inquiry': False, 'courses': False, 'adaptive': False}


class TeacherReadinessTests(unittest.TestCase):
    setUp = fixture.EssayWorkflowTests.setUp
    tearDown = fixture.EssayWorkflowTests.tearDown
    http = fixture.EssayWorkflowTests.http
    answer = fixture.EssayWorkflowTests.answer
    grade = fixture.EssayWorkflowTests.grade

    def load(self, actor='t', document=None):
        document = document or package()
        preview = self.store.curriculum_preview(actor, {'package': document})
        return self.store.curriculum_import(actor, {'package': document, 'reviewed': True, 'preview_hash': preview['preview_hash']})

    def test_nothing_yet_is_false_false(self):
        self.assertEqual(self.store.teacher_readiness('t'), NONE)

    def test_reviewed_curriculum_counts_and_only_the_two_keys_come_back(self):
        self.load()
        result = self.store.teacher_readiness('t')
        self.assertEqual(result, {**NONE, 'curriculum': True})

    def test_unverified_only_does_not_count_but_a_reviewed_one_next_to_it_does(self):
        unverified = package(2)
        unverified['release']['edition'] = 'synthetic-unverified'
        unverified['release']['review_status'] = 'unverified'
        self.load(document=unverified)
        self.assertFalse(self.store.teacher_readiness('t')['curriculum'])
        self.load(document=package(3))
        self.assertTrue(self.store.teacher_readiness('t')['curriculum'])

    def test_archived_only_does_not_count(self):
        release = self.load()
        self.store.curriculum_archive('t', {'id': release['id'], 'archived': True})
        self.assertFalse(self.store.teacher_readiness('t')['curriculum'])
        self.store.curriculum_archive('t', {'id': release['id'], 'archived': False})
        self.assertTrue(self.store.teacher_readiness('t')['curriculum'])

    def test_confirmed_grading_counts_and_unconfirmed_does_not(self):
        self.answer(True)
        self.grade(confirm=False)
        self.assertFalse(self.store.teacher_readiness('t')['graded'])
        self.grade(confirm=True)
        self.assertEqual(self.store.teacher_readiness('t'), {**NONE, 'graded': True})

    def test_another_teachers_material_is_not_counted(self):
        self.load(actor='other')
        self.answer(True)
        self.grade(confirm=True)
        self.assertEqual(self.store.teacher_readiness('other'), {**NONE, 'curriculum': True})
        self.assertEqual(self.store.teacher_readiness('t'), {**NONE, 'graded': True})

    def test_inquiry_counts_only_my_activity_and_courses_and_adaptive_are_always_false(self):
        from 서버.inquiry_service import InquiryService
        InquiryService(self.path)
        self.assertFalse(self.store.teacher_readiness('t')['inquiry'])
        with self.store.connection() as db:
            cols = [r[1] for r in db.execute('PRAGMA table_info(inquiry_activities)')]
            self.assertIn('teacher_id', cols)
            required = {r[1]: r for r in db.execute('PRAGMA table_info(inquiry_activities)') if r[3] and r[4] is None}
            values = {c: 'x' for c in required}
            values.update(id='act1', teacher_id='other', class_id=self.class_id)
            db.execute('INSERT INTO inquiry_activities(' + ','.join(values) + ') VALUES (' + ','.join('?' * len(values)) + ')', list(values.values()))
        self.assertFalse(self.store.teacher_readiness('t')['inquiry'])
        self.assertTrue(self.store.teacher_readiness('other')['inquiry'])
        result = self.store.teacher_readiness('other')
        self.assertEqual((result['courses'], result['adaptive']), (False, False))

    def test_reading_changes_nothing(self):
        self.load()
        with self.store.connection() as db:
            before = [tuple(r) for r in db.execute('SELECT id,archived FROM curriculum_releases')]
        self.store.teacher_readiness('t')
        with self.store.connection() as db:
            after = [tuple(r) for r in db.execute('SELECT id,archived FROM curriculum_releases')]
        self.assertEqual(before, after)

    def test_student_is_refused_directly_and_over_http(self):
        with self.assertRaises(EssayError):
            self.store.teacher_readiness(self.sid)
        h, _ = self.http('login', {'login': self.student['login'], 'password': self.student['code']})
        cookie = h.response_headers['Set-Cookie'].split(';')[0]
        h, _ = self.http('teacher-readiness', cookie=cookie, method='GET')
        self.assertEqual(h.status, 403)
        h, _ = self.http('teacher-readiness', method='GET')
        self.assertEqual(h.status, 401)

    def test_teacher_over_http_gets_exactly_the_two_booleans(self):
        self.http('register', {'login': 'ready-test', 'name': '준비 교사', 'password': 'synthetic-pass-123'})
        h, _ = self.http('login', {'login': 'ready-test', 'password': 'synthetic-pass-123'})
        cookie = h.response_headers['Set-Cookie'].split(';')[0]
        h, body = self.http('teacher-readiness', cookie=cookie, method='GET')
        self.assertEqual(h.status, 200)
        self.assertEqual(body, NONE)


if __name__ == '__main__':
    unittest.main()
