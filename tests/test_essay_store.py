import tempfile
import unittest
from pathlib import Path

from 서버.essay_store import EssayStore

ROOT = Path(__file__).resolve().parents[1]


class EssayStoreTests(unittest.TestCase):
    def setUp(self):
        (ROOT / "tests" / "tmp").mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT / "tests" / "tmp")
        self.store = EssayStore(Path(self.tmp.name) / "essay.sqlite3")
        self.store.create_user("T-1", "teacher", "교사")
        self.store.create_user("S-1", "student", "학생")

    def tearDown(self):
        self.tmp.cleanup()

    def test_store_uses_wal_so_readers_do_not_wait_for_a_writer(self):
        import sqlite3
        from contextlib import closing
        path = Path(self.tmp.name) / "essay.sqlite3"
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        with self.store.connection() as writer:
            writer.execute("UPDATE users SET display_name='교사 변경 중' WHERE id='T-1'")
            with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=0.1)) as reader:
                self.assertEqual(reader.execute("SELECT display_name FROM users WHERE id='T-1'").fetchone()[0], "교사")

    def test_schema_persists_and_separates_submission_and_grading_state(self):
        self.store.create_class("C-1", "5학년 1반", "T-1", "5", "1")
        self.store.add_member("C-1", "S-1", "T-1")
        self.store.create_problem({"id": "P-1", "title": "설명하기", "subject": "과학", "body": "설명하세요."}, [
            {"id": "R-1", "label": "개념 이해", "max_score": 4},
            {"id": "R-2", "label": "표현", "max_score": 2},
        ], "T-1")
        self.store.create_assignment({"id": "A-1", "problem_id": "P-1", "class_id": "C-1"}, "T-1")
        saved = self.store.save_answer("ANS-1", "A-1", "S-1", "초안")
        self.assertEqual(saved["submission_status"], "draft")
        submitted = self.store.save_answer("ANS-1", "A-1", "S-1", "최종 답안", submit=True)
        self.assertEqual(submitted["version"], 2)
        with self.store.connection() as db:
            answer = db.execute("SELECT submission_status, grading_status, current_version FROM answers WHERE id = 'ANS-1'").fetchone()
            versions = db.execute("SELECT version, body FROM answer_versions WHERE answer_id = 'ANS-1' ORDER BY version").fetchall()
        self.assertEqual(tuple(answer), ("submitted", "ungraded", 2))
        self.assertEqual([tuple(row) for row in versions], [(1, "초안"), (2, "최종 답안")])

    def test_submitted_answer_is_not_overwritten(self):
        self.store.create_class("C-1", "5학년 1반", "T-1")
        self.store.create_problem({"id": "P-1", "title": "문제", "subject": "국어", "body": "질문"}, [], "T-1")
        self.store.create_assignment({"id": "A-1", "problem_id": "P-1", "class_id": "C-1"}, "T-1")
        self.store.save_answer("ANS-1", "A-1", "S-1", "제출", submit=True)
        with self.assertRaises(ValueError):
            self.store.save_answer("ANS-1", "A-1", "S-1", "임의 변경")

    def test_grading_validates_rubrics_and_keeps_publication_separate(self):
        self.store.create_class("C-1", "5학년 1반", "T-1")
        self.store.create_problem({"id": "P-1", "title": "문제", "subject": "과학", "body": "질문"}, [
            {"id": "R-1", "label": "개념", "max_score": 4},
        ], "T-1")
        self.store.create_assignment({"id": "A-1", "problem_id": "P-1", "class_id": "C-1"}, "T-1")
        self.store.save_answer("ANS-1", "A-1", "S-1", "답안", submit=True)
        result = self.store.grade_answer("G-1", "ANS-1:v1", "T-1", {"R-1": 3}, "좋아요.")
        self.assertEqual(result["total_score"], 3)
        self.assertFalse(result["published"])
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT public FROM feedback WHERE grading_id = 'G-1'").fetchone()[0], 0)
        self.store.publish_result("G-1", "T-1")
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT public FROM feedback WHERE grading_id = 'G-1'").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
