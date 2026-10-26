"""A03 synthetic tests: weekly timetable and dated activity schedules (local)."""
import unittest

import test_essay_workflow as fixture
from 서버.essay_service import EssayError


class ScheduleEntryTests(unittest.TestCase):
    setUp = fixture.EssayWorkflowTests.setUp
    tearDown = fixture.EssayWorkflowTests.tearDown

    def timetable(self, **overrides):
        payload = {
            'class_id': self.class_id, 'kind': 'timetable', 'title': '과학',
            'weekday': 1, 'period': 3, 'start_time': '09:50', 'end_time': '10:30',
        }
        payload.update(overrides)
        return self.store.save_class_schedule('t', payload)

    def test_teacher_crud_and_student_read_only(self):
        slot = self.timetable()
        self.assertEqual(slot['entry']['kind'], 'timetable')
        self.assertEqual(slot['entry']['title'], '과학')
        dated = self.store.save_class_schedule('t', {
            'class_id': self.class_id, 'kind': 'inquiry', 'title': '물의 여행',
            'starts_at': '2026-10-26T01:00:00Z', 'ends_at': '2026-10-26T02:00:00Z',
            'activity_id': 'inq_1', 'notes': '준비물: 비커',
        })
        self.assertEqual(dated['entry']['starts_at'], '2026-10-26T01:00:00+00:00')
        game = self.store.save_class_schedule('t', {
            'class_id': self.class_id, 'kind': 'game', 'title': '분류 게임',
            'starts_at': '2026-10-27T05:00:00+09:00', 'activity_id': 'game_1',
        })
        self.assertEqual(game['entry']['starts_at'], '2026-10-26T20:00:00+00:00')

        student_view = self.store.list_class_schedules(self.sid)
        self.assertEqual(len(student_view['entries']), 3)
        self.assertEqual({entry['class_name'] for entry in student_view['entries']}, {'5학년 1반'})

        updated = self.store.save_class_schedule('t', {
            'id': slot['id'], 'class_id': self.class_id, 'kind': 'timetable',
            'title': '과학 심화', 'weekday': 1, 'period': 3,
            'start_time': '09:50', 'end_time': '10:30',
        })
        self.assertEqual(updated['entry']['title'], '과학 심화')
        self.store.delete_class_schedule('t', {'class_id': self.class_id, 'id': game['id']})
        self.assertEqual(len(self.store.list_class_schedules('t', self.class_id)['entries']), 2)

    def test_server_side_permissions(self):
        with self.assertRaises(EssayError):
            self.store.save_class_schedule('other', {
                'class_id': self.class_id, 'kind': 'timetable', 'title': '침입',
                'weekday': 2, 'period': 1,
            })
        with self.assertRaises(EssayError):
            self.store.list_class_schedules('other', self.class_id)
        other_class = self.store.new_class('other', {'name': '다른 반'})['id']
        outsider = self.store.student('other', {'class_id': other_class, 'name': '외부 학생'})['id']
        with self.assertRaises(EssayError):
            self.store.list_class_schedules(outsider, self.class_id)
        self.assertEqual(self.store.list_class_schedules(outsider)['entries'], [])

    def test_duplicate_slots_and_duplicate_dated_entries_are_rejected(self):
        self.timetable()
        with self.assertRaises(EssayError):
            self.timetable(title='다른 수업')
        self.store.save_class_schedule('t', {
            'class_id': self.class_id, 'kind': 'game', 'title': '게임',
            'starts_at': '2026-10-26T01:00:00Z', 'activity_id': 'game_1',
        })
        with self.assertRaises(EssayError):
            self.store.save_class_schedule('t', {
                'class_id': self.class_id, 'kind': 'game', 'title': '게임 복사',
                'starts_at': '2026-10-26T01:00:00Z', 'activity_id': 'game_1',
            })

    def test_missing_and_invalid_dates_are_not_invented(self):
        with self.assertRaises(EssayError):
            self.store.save_class_schedule('t', {
                'class_id': self.class_id, 'kind': 'activity', 'title': '날짜 없음',
            })
        with self.assertRaises(EssayError):
            self.store.save_class_schedule('t', {
                'class_id': self.class_id, 'kind': 'activity', 'title': '시간대 없음',
                'starts_at': '2026-10-26T01:00:00',
            })
        with self.assertRaises(EssayError):
            self.store.save_class_schedule('t', {
                'class_id': self.class_id, 'kind': 'timetable', 'title': '잘못된 시각',
                'weekday': 1, 'period': 1, 'start_time': '9:00', 'end_time': '10:00',
            })
        self.assertEqual(self.store.list_class_schedules('t', self.class_id)['entries'], [])


if __name__ == '__main__':
    unittest.main()
