"""Z3: observation input validation (observed_at, standard_id) on the online and LAN servers."""
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cloud.identity import IdentityError
from 서버.essay_service import EssayError, EssayService

try:
    from tests.test_evaluation_growth import MockGrowthService
    from tests.test_growth_timeline import MockFirestore, MockIdentityService
except ImportError:
    from test_evaluation_growth import MockGrowthService
    from test_growth_timeline import MockFirestore, MockIdentityService


def _today():
    return datetime.now(timezone.utc).date()


class ObservationRules:
    """Shared checks. Subclasses provide create(payload), observations(as_student) and BadRequest."""

    def test_date_accepted_and_empty_means_now(self):
        self.create({'note_text': '날짜 지정', 'observed_at': '2026-11-19'})
        self.create({'note_text': '날짜 없음'})
        self.create({'note_text': '빈 날짜', 'observed_at': '  '})
        self.create({'note_text': 'ISO 시각', 'observed_at': '2026-11-19T09:30:00+09:00'})
        rows = {r['note_text']: r for r in self.observations()}
        self.assertEqual(rows['날짜 지정']['observed_at'], '2026-11-19')
        self.assertEqual(rows['ISO 시각']['observed_at'], '2026-11-19T09:30:00+09:00')
        for name in ('날짜 없음', '빈 날짜'):
            stamp = datetime.fromisoformat(rows[name]['observed_at'])
            self.assertLess(abs((datetime.now(timezone.utc) - stamp).total_seconds()), 60)

    def test_date_rejected(self):
        for bad in ('1999-12-31', (_today() + timedelta(days=2)).isoformat(), '어제', '2026-13-40', 20261119):
            with self.subTest(bad=bad):
                with self.assertRaises(self.BadRequest) as ctx:
                    self.create({'note_text': '나쁜 날짜', 'observed_at': bad})
                self.assertIn('관찰 날짜를 확인해 주세요.', str(ctx.exception))
                self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(self.observations(), [])

    def test_date_boundaries(self):
        self.create({'note_text': '시작일', 'observed_at': '2000-01-01'})
        self.create({'note_text': '내일', 'observed_at': (_today() + timedelta(days=1)).isoformat()})
        self.assertEqual(len(self.observations()), 2)

    def test_standard_code(self):
        self.create({'note_text': '코드', 'standard_id': '[4국01-01]'})
        self.create({'note_text': '빈 코드', 'standard_id': ''})
        self.create({'note_text': '공백 코드', 'standard_id': '   '})
        self.create({'note_text': '없음', 'standard_id': None})
        self.create({'note_text': '64자', 'standard_id': 'a' * 64})
        rows = {r['note_text']: r for r in self.observations()}
        self.assertEqual(rows['코드']['standard_id'], '[4국01-01]')
        for name in ('빈 코드', '공백 코드', '없음'):
            self.assertIsNone(rows[name]['standard_id'])
        self.assertEqual(rows['64자']['standard_id'], 'a' * 64)

    def test_standard_code_rejected(self):
        for bad in ('a' * 65, '<script>', '코드;drop', 123):
            with self.subTest(bad=bad):
                with self.assertRaises(self.BadRequest) as ctx:
                    self.create({'note_text': '나쁜 코드', 'standard_id': bad})
                self.assertIn('성취기준 코드를 확인해 주세요.', str(ctx.exception))
                self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(self.observations(), [])

    def test_private_by_default_and_public_visible_to_student(self):
        private = self.create({'note_text': '기본 비공개'})
        self.assertFalse(private['is_public'])
        self.create({'note_text': '공개 기록', 'is_public': True})
        by_text = {r['note_text']: r for r in self.observations()}
        self.assertEqual(int(by_text['기본 비공개']['is_public']), 0)
        self.assertEqual(int(by_text['공개 기록']['is_public']), 1)
        seen = [r['note_text'] for r in self.observations(as_student=True)]
        self.assertEqual(seen, ['공개 기록'])


class OnlineObservationInputTests(ObservationRules, unittest.TestCase):
    BadRequest = IdentityError

    def setUp(self):
        self.db = MockFirestore()
        self.svc = MockGrowthService(self.db, MockIdentityService(self.db))
        self.class_id, self.student_id = 'c1', 's1'
        self.teacher = {'id': 't1', 'role': 'teacher'}
        self.student = {'id': self.student_id, 'role': 'student'}
        self.db.collection('classes').document('c1').set({'id': 'c1', 'owner_id': 't1', 'active': True})
        self.db.collection('classMemberships').document('c1__s1').set(
            {'class_id': 'c1', 'student_id': 's1', 'number': '3', 'active': True})

    def create(self, payload):
        return self.svc.create_observation(self.teacher, {'class_id': self.class_id, 'student_id': self.student_id, **payload})

    def observations(self, as_student=False):
        actor = self.student if as_student else self.teacher
        return self.svc.list_observations(actor, self.class_id, self.student_id)


class LanObservationInputTests(ObservationRules, unittest.TestCase):
    BadRequest = EssayError

    def setUp(self):
        base = Path(__file__).resolve().parent / 'tmp'
        base.mkdir(exist_ok=True)
        self.temp_dir = tempfile.mkdtemp(dir=base)
        self.service = EssayService(str(Path(self.temp_dir) / 'z3.sqlite3'))
        self.teacher = self.service.register_teacher({'login': 'teacher-z3', 'name': '김선생', 'password': 'z3-password-123'})
        self.room = self.service.new_class(self.teacher['id'], {'name': '4학년 1반'})
        self.student = self.service.student(self.teacher['id'], {'class_id': self.room['id'], 'name': '학생1', 'number': '1'})

    def tearDown(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def create(self, payload):
        return self.service.create_observation(
            self.teacher['id'], {'class_id': self.room['id'], 'student_id': self.student['id'], **payload})

    def observations(self, as_student=False):
        actor = {'id': self.student['id'], 'role': 'student'} if as_student else self.teacher['id']
        return self.service.list_observations(actor, self.room['id'], self.student['id'])


if __name__ == '__main__':
    unittest.main()
