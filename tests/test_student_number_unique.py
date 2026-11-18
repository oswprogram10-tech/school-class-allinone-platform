"""Y1-4: a class cannot hold two students with the same number (LAN and online).

Synthetic data only. The LAN checks use the isolated SQLite fixture of the essay
workflow tests; the online checks use the in-memory Firestore double of the
roster CSV tests.
"""
import unittest

import test_essay_workflow as fixture
from 서버.essay_service import EssayError
from cloud.classroom_data import ClassroomDataService
from cloud.identity import IdentityError
from test_roster_csv_import import FakeIdentity, MockFirestore, TEACHER, seed


class LanStudentNumberTests(unittest.TestCase):
    setUp = fixture.EssayWorkflowTests.setUp
    tearDown = fixture.EssayWorkflowTests.tearDown

    def add(self, name, number=''):
        return self.store.student('t', {'class_id': self.class_id, 'name': name, 'number': number})

    def test_new_student_with_taken_number_is_rejected(self):
        self.add('가나', '7')
        with self.assertRaises(EssayError) as raised:
            self.add('다라', '7')
        self.assertEqual(raised.exception.status, 409)
        self.assertIn('같은 반에 7번 학생이 이미 있습니다. 다른 번호를 넣어 주세요.', str(raised.exception))

    def test_zero_padded_number_equals_plain_number(self):
        self.add('가나', '03')
        with self.assertRaises(EssayError):
            self.add('다라', '3')
        with self.assertRaises(EssayError):
            self.add('마바', ' 3 ')

    def test_blank_numbers_are_allowed(self):
        self.add('가나')
        self.add('다라', '')
        self.add('마바', '  ')

    def test_edit_keeping_own_number_is_allowed(self):
        first = self.add('가나', '5')['id']
        self.store.student('t', {'class_id': self.class_id, 'id': first, 'name': '새 이름', 'number': '5'})
        self.store.student('t', {'class_id': self.class_id, 'id': first, 'name': '새 이름', 'number': '05'})

    def test_edit_to_another_students_number_is_rejected(self):
        self.add('가나', '5')
        second = self.add('다라', '6')['id']
        with self.assertRaises(EssayError) as raised:
            self.store.student('t', {'class_id': self.class_id, 'id': second, 'name': '다라', 'number': '5'})
        self.assertEqual(raised.exception.status, 409)

    def test_existing_duplicate_stays_editable_when_number_is_unchanged(self):
        first = self.add('가나', '5')['id']
        second = self.add('다라', '6')['id']
        with self.store.connection() as db:  # pre-existing duplicate from older data
            db.execute('UPDATE class_members SET number=? WHERE student_id=?', ('5', second))
        self.store.student('t', {'class_id': self.class_id, 'id': second, 'name': '이름만 수정', 'number': '5'})
        self.assertTrue(first)


class OnlineStudentNumberTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        seed(self.db)  # class-a already has student-1 with number "1"
        self.service = ClassroomDataService(FakeIdentity(self.db))

    def add(self, name, number='', **extra):
        return self.service.save_student(TEACHER, {'class_id': 'class-a', 'name': name, 'number': number}, **extra)

    def test_new_student_with_taken_number_is_rejected(self):
        with self.assertRaises(IdentityError) as raised:
            self.add('새 학생', '1')
        self.assertEqual(raised.exception.status, 409)
        self.assertEqual(raised.exception.code, 'STUDENT_NUMBER_TAKEN')
        self.assertIn('같은 반에 1번 학생이 이미 있습니다. 다른 번호를 넣어 주세요.', str(raised.exception))

    def test_other_class_may_reuse_a_number(self):
        self.service.save_student(TEACHER, {'class_id': 'class-a', 'name': '새 학생', 'number': '2'})

    def test_zero_padded_number_equals_plain_number(self):
        self.add('가나', '03')
        with self.assertRaises(IdentityError):
            self.add('다라', '3')
        with self.assertRaises(IdentityError):
            self.add('마바', '01')

    def test_blank_numbers_are_allowed(self):
        self.add('가나')
        self.add('다라', '')

    def test_edit_keeping_own_number_is_allowed(self):
        self.service.save_student(TEACHER, {'class_id': 'class-a', 'id': 'student-1', 'name': '이름만 수정', 'number': '1'})
        self.service.save_student(TEACHER, {'class_id': 'class-a', 'id': 'student-1', 'name': '이름만 수정', 'number': '01'})

    def test_edit_to_another_students_number_is_rejected(self):
        created = self.add('가나', '2')
        with self.assertRaises(IdentityError) as raised:
            self.service.save_student(TEACHER, {'class_id': 'class-a', 'id': created['id'], 'name': '가나', 'number': '1'})
        self.assertEqual(raised.exception.code, 'STUDENT_NUMBER_TAKEN')

    def test_migration_skips_the_check(self):
        self.add('이관 학생', '1', migration_id='migrated-student-1')

    def test_inactive_students_do_not_block_a_number(self):
        self.db.collection('students').document('student-1').update({'active': False})
        self.add('새 학생', '1')


if __name__ == '__main__':
    unittest.main()
