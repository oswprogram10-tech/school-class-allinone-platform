import json
import unittest
from pathlib import Path
from unittest.mock import patch

from cloud.classroom_data import ClassroomDataService
from cloud.identity import IdentityError
from test_classroom_toolkit import MockFirestore, MockIdentityService
import test_essay_workflow as fixture
from 서버.essay_service import EssayError

ROOT = Path(__file__).resolve().parents[1]


class OnlineUpdateClassTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.actor = {"id": "teacher-a", "role": "teacher", "school_id": "school-a"}
        self.db.collection("teachers").document("teacher-a").set({"uid": "uid-a"})
        self.set_class({})
        self.identity.authorize_teacher_class = lambda uid, cid, *a, **kw: self.db.collection("classes").document(cid).get().to_dict()
        self.service = ClassroomDataService(self.identity)
        patcher = patch("google.cloud.firestore.transactional", self.identity._transactional)
        patcher.start(); self.addCleanup(patcher.stop)

    def set_class(self, extra):
        self.db.collection("classes").document("class-a").set({
            "id": "class-a", "name": "합성 학급", "grade": "5", "section": "1", "active": True,
            "owner_id": "teacher-a", "school_id": "school-a", **extra})

    def room(self):
        return self.db.collection("classes").document("class-a").get().to_dict()

    def audits(self):
        return [d.to_dict() for d in self.db.collection("auditLogs").stream()]

    def call(self, **values):
        return self.service.update_class(self.actor, {"class_id": "class-a", "name": "합성 학급", "grade": "5", "section": "1", **values})

    def test_owner_updates_fields_and_audit(self):
        result = self.call(name="새 이름", grade="6", section="3")
        self.assertEqual((result["name"], result["grade"], result["section"]), ("새 이름", "6", "3"))
        self.assertFalse(result["academic_synced"])
        room = self.room()
        self.assertEqual((room["name"], room["grade"], room["section"], room["updated_by"]), ("새 이름", "6", "3", "teacher-a"))
        audits = self.audits()
        self.assertEqual(len(audits), 1)
        self.assertEqual(audits[0]["action"], "class-update")
        self.assertEqual(audits[0]["details"]["before"]["name"], "합성 학급")
        self.assertEqual(audits[0]["details"]["after"]["grade"], "6")
        self.assertNotIn("grade_level", room)

    def test_co_teacher_and_archived_are_403(self):
        self.db.collection("classes").document("class-a").update({"owner_id": "other"})
        with self.assertRaises(IdentityError) as denied:
            self.call(name="x")
        self.assertEqual(denied.exception.status, 403)
        self.set_class({"active": False, "status": "archived"})
        with self.assertRaises(IdentityError) as archived:
            self.call(name="x")
        self.assertEqual(archived.exception.status, 403)
        self.assertEqual(self.audits(), [])

    def test_invalid_inputs_are_400_and_legacy_grade_passes(self):
        for values in ({"name": ""}, {"name": "가" * 101}, {"grade": "7"}, {"grade": "중1"}):
            with self.subTest(values=values), self.assertRaises(IdentityError) as error:
                self.call(**values)
            self.assertEqual(error.exception.status, 400)
        self.assertEqual(self.audits(), [])
        self.set_class({"grade": "초5학년"})
        result = self.call(name="이름만 변경", grade="초5학년")
        self.assertEqual(result["grade"], "초5학년")
        self.assertEqual(self.room()["name"], "이름만 변경")

    def test_grade_sync_when_academic_saved(self):
        self.set_class({"academic_revision": 2, "grade_level": 5, "school_level": "elementary", "academic_year": 2026, "term": 1})
        result = self.call(grade="6")
        self.assertTrue(result["academic_synced"])
        room = self.room()
        self.assertEqual((room["grade_level"], room["school_level"], room["academic_revision"]), (6, "elementary", 3))
        self.assertEqual(room["academic_year"], 2026)
        self.assertTrue(self.audits()[0]["details"]["academic_synced"])
        self.assertEqual((result["grade_level"], result["academic_revision"]), (6, 3))

    def test_no_academic_profile_means_no_grade_level(self):
        self.call(grade="6")
        self.assertNotIn("grade_level", self.room())
        self.assertNotIn("academic_revision", self.room())

    def test_clearing_grade_keeps_academic(self):
        self.set_class({"academic_revision": 2, "grade_level": 5, "school_level": "elementary"})
        result = self.call(grade="")
        self.assertFalse(result["academic_synced"])
        room = self.room()
        self.assertEqual((room["grade"], room["grade_level"], room["academic_revision"]), ("", 5, 2))

    def test_no_change_writes_nothing(self):
        before = self.room()
        result = self.call()
        self.assertEqual(self.room(), before)
        self.assertEqual(self.audits(), [])
        self.assertEqual(result["name"], "합성 학급")

    def test_route_is_registered(self):
        source = (ROOT / "cloud" / "classroom_routes.py").read_text(encoding="utf-8")
        self.assertIn('"/api/essay/class-update"', source)
        self.assertIn("data.update_class(actor, payload)", source)


class LanUpdateClassTests(unittest.TestCase):
    setUp = fixture.EssayWorkflowTests.setUp
    tearDown = fixture.EssayWorkflowTests.tearDown

    def test_owner_update_and_audit(self):
        result = self.store.update_class('t', {'class_id': self.class_id, 'name': '새 이름', 'grade': '6', 'section': '2'})
        self.assertEqual(result, {'id': self.class_id, 'name': '새 이름', 'grade': '6', 'section': '2'})
        room = self.store.classes('t')[0]
        self.assertEqual((room['name'], room['grade'], room['section']), ('새 이름', '6', '2'))
        with self.store.connection() as db:
            rows = db.execute("SELECT * FROM audit_logs WHERE action='class_update'").fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(json.loads(rows[0]['details'])['after']['name'], '새 이름')

    def test_other_teacher_and_archived_are_403(self):
        with self.assertRaises(EssayError) as denied:
            self.store.update_class('other', {'class_id': self.class_id, 'name': 'x'})
        self.assertEqual(denied.exception.status, 403)
        self.store.archive_class('t', {'class_id': self.class_id})
        with self.assertRaises(EssayError) as archived:
            self.store.update_class('t', {'class_id': self.class_id, 'name': 'x'})
        self.assertEqual(archived.exception.status, 403)

    def test_invalid_and_unchanged(self):
        for values in ({'name': ''}, {'name': '가' * 101}, {'grade': '7'}, {'grade': '중1'}):
            with self.subTest(values=values), self.assertRaises(EssayError) as error:
                self.store.update_class('t', {'class_id': self.class_id, 'name': '이름', **values})
            self.assertEqual(error.exception.status, 400)
        self.store.update_class('t', {'class_id': self.class_id, 'name': '5학년 1반', 'grade': '5', 'section': '1'})
        with self.store.connection() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM audit_logs WHERE action='class_update'").fetchone())

    def test_api_writes_has_class_update(self):
        source = (ROOT / '서버' / 'essay_api.py').read_text(encoding='utf-8')
        self.assertIn("'class-update':lambda:service.update_class(actor,payload)", source)


if __name__ == "__main__":
    unittest.main()
