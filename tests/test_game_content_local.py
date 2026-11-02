"""Synthetic local-SQLite coverage for common question game content."""
import json
import sqlite3
import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from 서버.essay_service import EssayError, EssayService
from 서버.essay_questions import get_matching_student_id_maps
from 서버 import essay_api, essay_ops


class GameContentLocalTests(unittest.TestCase):
    def setUp(self):
        temp_root = Path(__file__).resolve().parent / "tmp"
        temp_root.mkdir(exist_ok=True)
        self.temp_dir = tempfile.TemporaryDirectory(dir=temp_root)
        self.db_path = Path(self.temp_dir.name) / "synthetic.sqlite3"
        self.service = EssayService(self.db_path)
        mod_dir = Path(self.temp_dir.name) / "installed_modules"
        self.service.installed_modules_dir = mod_dir
        for gid in ("question-quiz", "class-goal"):
            g_path = mod_dir / gid
            g_path.mkdir(parents=True, exist_ok=True)
            (g_path / "manifest.json").write_text(json.dumps({
                "schema_version": "1.0", "id": gid, "name": gid, "version": "1.0.0",
                "runtime": {"type": "content-game", "entry_file": "index.html"}
            }), encoding="utf-8")
        essay_api._store = self.service
        self.teacher = self.service.register_teacher({
            "login": "game-content-local-teacher", "name": "문항 교사",
            "password": "local-game-content-password-1",
        })
        self.teacher2 = self.service.register_teacher({
            "login": "game-content-local-approver", "name": "승인 교사",
            "password": "local-game-content-password-2",
        })
        self.cls = self.service.new_class(self.teacher["id"], {"name": "합성 5학년"})
        self.student = self.service.student(self.teacher["id"], {
            "class_id": self.cls["id"], "name": "합성 학생", "number": "1",
        })
        self.student2 = self.service.student(self.teacher["id"], {
            "class_id": self.cls["id"], "name": "합성 학생2", "number": "2",
        })
        self.problems = self._make_problems()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _make_problems(self):
        entries = [
            ("진위형", "true_false", {"correct_answer": True, "max_score": 2}, "물은 액체이다."),
            ("선다형", "multiple_choice", {"options": [{"id": "a", "text": "A"}, {"id": "b", "text": "B"}], "correct_option_id": "b", "max_score": 3}, "보기에서 고르세요."),
            ("연결형", "matching", {"left_items": [{"id": "left-apple", "text": "사과"}, {"id": "left-sun", "text": "해"}], "right_items": [{"id": "right-red", "text": "빨강"}, {"id": "right-light", "text": "빛"}], "pairs": [{"left_id": "left-apple", "right_id": "right-red"}, {"left_id": "left-sun", "right_id": "right-light"}], "points_per_pair": 1}, "서로 연결하세요."),
            ("배열형", "ordering", {"items": [{"id": "step-c", "text": "셋"}, {"id": "step-a", "text": "하나"}, {"id": "step-b", "text": "둘"}], "max_score": 4}, "순서대로 배열하세요."),
            ("단답형", "short_answer", {"canonical_answer": "물", "max_score": 5}, "정답을 쓰세요."),
            ("괄호형", "fill_in_blank", {"blanks": [{"id": "b1", "canonical_answer": "증발", "max_score": 2}, {"id": "b2", "canonical_answer": "구름", "max_score": 2}]}, "[[blank:b1]] 뒤에 [[blank:b2]]가 된다."),
        ]
        saved = []
        for title, question_type, config, body in entries:
            saved.append(self.service.problem(self.teacher["id"], {
                "problem": {"title": title, "subject": "과학", "body": body,
                            "question_type": question_type, "question_config": config},
                "rubrics": [],
            }))
        return saved

    def _set(self, ids=None):
        return self.service.game_content_create_set(self.teacher["id"], {
            "class_id": self.cls["id"], "title": "합성 문항 묶음",
            "problem_ids": ids or [problem["id"] for problem in self.problems],
        })

    def _start(self, game_id, target=None):
        content_set = self._set()
        payload = {"class_id": self.cls["id"], "set_id": content_set["id"], "game_id": game_id}
        if target is not None:
            payload["goal_target"] = target
        return content_set, self.service.game_content_start(self.teacher["id"], payload)

    def _answer(self, question, session_id):
        kind = question["question_type"]
        if kind == "true_false":
            return {"selected": True}
        if kind == "multiple_choice":
            return {"selected_option_id": "b"}
        if kind == "matching":
            original = next(problem for problem in self.problems if problem["id"] == question["id"])
            left, right, _, _ = get_matching_student_id_maps(
                original["question_config"], self.student["id"], session_id,
                question["id"], self.service.matching_id_secret())
            return {"pairs": [
                {"left_id": left["left-apple"], "right_id": right["right-red"]},
                {"left_id": left["left-sun"], "right_id": right["right-light"]},
            ]}
        if kind == "ordering":
            return {"ordered_ids": ["step-c", "step-a", "step-b"]}
        if kind == "short_answer":
            return {"text": "물"}
        if kind == "fill_in_blank":
            return {"blanks": {"b1": "증발", "b2": "구름"}}
        raise AssertionError(kind)

    def _join_and_get(self, game_id, room_code):
        self.service.game_content_join(self.student["id"], {
            "class_id": self.cls["id"], "game_id": game_id, "room_code": room_code,
        })
        return self.service.game_content_run(self.student["id"], game_id, self.cls["id"])

    def test_same_immutable_set_and_six_server_graded_types_work_in_both_modes(self):
        content_set = self._set()
        original_body = self.problems[0]["body"]
        self.service.problem(self.teacher["id"], {
            "problem": {**self.problems[0], "id": self.problems[0]["id"], "body": "수정된 원본"},
            "rubrics": [],
        })
        with self.service.read_connection() as db:
            stored = db.execute("SELECT items_json FROM game_content_sets WHERE id=?", (content_set["id"],)).fetchone()
        self.assertEqual(json.loads(stored["items_json"])[0]["body"], original_body)
        with self.assertRaises(EssayError):
            self._set([self.service.problem(self.teacher["id"], {
                "problem": {"title": "서술형", "subject": "과학", "body": "설명하세요."},
                "rubrics": [{"label": "설명", "max_score": 2}],
            })["id"]])

        same_ids = [problem["id"] for problem in self.problems]
        # The source question that was copy-on-write edited remains selectable only by its new ID;
        # use a fresh snapshot from the still-immutable original set to exercise its exact contents.
        for game_id in ("question-quiz", "class-goal"):
            with self.subTest(game_id=game_id):
                if game_id == "question-quiz":
                    selected_set = content_set
                else:
                    selected_set = content_set
                started = self.service.game_content_start(self.teacher["id"], {
                    "class_id": self.cls["id"], "set_id": selected_set["id"],
                    "game_id": game_id, "goal_target": 6,
                })
                state = self._join_and_get(game_id, started["room_code"])
                for index in range(6):
                    question = state["question"]
                    rendered = json.dumps(question, ensure_ascii=False)
                    for secret in ("correct_answer", "canonical_answer", "correct_option_id", "acceptable_answers"):
                        self.assertNotIn(secret, rendered)
                    answer = self._answer(question, started["session_id"])
                    payload = {"class_id": self.cls["id"], "game_id": game_id,
                               "problem_id": question["id"], "request_id": f"request_{index:03d}", "answer": answer}
                    if question["question_type"] == "matching":
                        with self.assertRaises(EssayError):
                            self.service.game_content_submit_answer(self.student["id"], {
                                **payload, "request_id": "forged_match_01",
                                "answer": {"pairs": [
                                    {"left_id": "left-apple", "right_id": "right-red"},
                                    {"left_id": "left-sun", "right_id": "right-light"},
                                ]},
                            })
                    result = self.service.game_content_submit_answer(self.student["id"], payload)
                    self.assertTrue(result["is_correct"])
                    replay = self.service.game_content_submit_answer(self.student["id"], payload)
                    self.assertTrue(replay["idempotent_replay"])
                    self.assertEqual(result["score"], replay["score"])
                    if game_id == "class-goal" and index == 0:
                        with self.assertRaises(EssayError):
                            self.service.game_content_submit_answer(self.student["id"], {
                                **payload, "request_id": "second_contribution_01",
                            })
                        self.assertEqual(self.service.game_content_run(self.student["id"], game_id, self.cls["id"])["class_progress"], 1)
                    state = self.service.game_content_run(self.student["id"], game_id, self.cls["id"])
                self.assertTrue(state["completed"])
                if game_id == "class-goal":
                    self.assertEqual(state["class_progress"], 6)
                    with self.service.read_connection() as db:
                        row = db.execute("SELECT status FROM game_content_sessions WHERE id=?", (started["session_id"],)).fetchone()
                    self.assertEqual(row["status"], "completed")
                else:
                    self.service.game_content_stop(self.teacher["id"], {"class_id": self.cls["id"], "game_id": game_id})

        timeline = self.service.get_growth_timeline(self.teacher["id"], self.cls["id"], self.student["id"])
        verified = [item for item in timeline["items"] if item["source_type"] == "verified_game_content"]
        self.assertGreaterEqual(len(verified), 12)
        self.assertTrue(all(item["verification_status"] == "verified" for item in verified))
        self.assertNotIn("물", json.dumps(verified, ensure_ascii=False))

    def test_api_routes_use_existing_authenticated_session(self):
        teacher_token, _ = self.service.login({
            "login": "game-content-local-teacher", "password": "local-game-content-password-1",
        })

        class Handler:
            def __init__(self, path, method="GET", body=None, token=""):
                self.path, self.command = path, method
                self.headers = {"Cookie": "essay_session=" + token} if token else {}
                raw = json.dumps(body).encode() if body is not None else b""
                self.headers["Content-Length"] = str(len(raw))
                self.rfile, self.wfile = BytesIO(raw), BytesIO()
                self.status = None

            def same_origin(self):
                return True

            def json_response(self, status, value):
                self.status = status
                self.wfile.write(json.dumps(value).encode())

        get = Handler(f"/api/games/content-library?class_id={self.cls['id']}", token=teacher_token)
        self.assertTrue(essay_api.dispatch(get))
        self.assertEqual(get.status, 200)
        self.assertEqual(len(json.loads(get.wfile.getvalue())["problems"]), 6)

        save = Handler("/api/games/content-sets", "POST", {
            "class_id": self.cls["id"], "title": "API 합성 세트",
            "problem_ids": [self.problems[0]["id"]],
        }, teacher_token)
        self.assertTrue(essay_api.dispatch(save))
        self.assertEqual(save.status, 200)
        self.assertEqual(json.loads(save.wfile.getvalue())["question_count"], 1)

        unauthenticated = Handler(f"/api/games/content-library?class_id={self.cls['id']}")
        self.assertTrue(essay_api.dispatch(unauthenticated))
        self.assertEqual(unauthenticated.status, 401)

    def test_additive_schema_initialization_preserves_existing_records(self):
        before = {}
        with self.service.read_connection() as db:
            for table in ("users", "classes", "class_members", "problems"):
                before[table] = db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        with self.service.connection() as db:
            for table in ("game_content_attempts", "game_content_progress", "game_content_participants",
                          "game_content_sessions", "game_content_sets"):
                db.execute(f"DROP TABLE {table}")
        upgraded = EssayService(self.db_path)
        with upgraded.read_connection() as db:
            for table, count in before.items():
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], count)
            created = {row[0] for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'game_content_%'")}
        self.assertTrue({"game_content_sets", "game_content_sessions", "game_content_participants",
                         "game_content_attempts", "game_content_progress"}.issubset(created))

    def test_answer_shape_attempt_limit_join_scope_and_backup_preservation(self):
        _, started = self._start("question-quiz")
        with self.assertRaises(EssayError):
            self.service.game_content_run(self.student["id"], "question-quiz", self.cls["id"])
        state = self._join_and_get("question-quiz", started["room_code"])
        question = state["question"]
        bad = {"class_id": self.cls["id"], "game_id": "question-quiz", "problem_id": question["id"],
               "request_id": "request_000", "answer": {"selected": False}, "score": 999}
        with self.assertRaises(EssayError):
            self.service.game_content_submit_answer(self.student["id"], bad)
        body = {key: value for key, value in bad.items() if key != "score"}
        first = self.service.game_content_submit_answer(self.student["id"], body)
        replay = self.service.game_content_submit_answer(self.student["id"], body)
        self.assertTrue(replay["idempotent_replay"])
        with self.assertRaises(EssayError):
            self.service.game_content_submit_answer(self.student["id"], {**body, "answer": {"selected": True}})
        for index in (1, 2):
            self.service.game_content_submit_answer(self.student["id"], {
                **body, "request_id": f"request_{index:03d}", "answer": {"selected": False},
            })
        with self.assertRaises(EssayError):
            self.service.game_content_submit_answer(self.student["id"], {
                **body, "request_id": "request_003", "answer": {"selected": False},
            })
        self.assertEqual(self.service.game_content_run(self.student["id"], "question-quiz", self.cls["id"])["question"]["id"], self.problems[1]["id"])

        other_class = self.service.new_class(self.teacher2["id"], {"name": "다른 학급"})
        with self.assertRaises(EssayError):
            self.service.game_content_join(self.student["id"], {
                "class_id": other_class["id"], "game_id": "question-quiz", "room_code": started["room_code"],
            })
        with self.service.connection() as db:
            db.execute("UPDATE class_members SET status='revoked' WHERE class_id=? AND student_id=?",
                       (self.cls["id"], self.student["id"]))
        with self.assertRaises(EssayError):
            self.service.game_content_run(self.student["id"], "question-quiz", self.cls["id"])

        backup_path = Path(self.temp_dir.name) / "verified-backup.sqlite3"
        essay_ops.backup(self.db_path, backup_path)
        summary = essay_ops.inspect(backup_path)
        self.assertGreater(summary["foundation_counts"]["game_content_sets"], 0)
        self.assertGreater(summary["foundation_counts"]["game_content_attempts"], 0)

    def test_retention_deletes_only_expired_closed_sessions_and_preserves_sets(self):
        content_set, started = self._start("question-quiz")
        state = self._join_and_get("question-quiz", started["room_code"])
        question = state["question"]
        answer = self._answer(question, started["session_id"])
        self.service.game_content_submit_answer(self.student["id"], {
            "class_id": self.cls["id"], "game_id": "question-quiz", "problem_id": question["id"],
            "request_id": "request_retention", "answer": answer,
        })
        self.service.game_content_stop(self.teacher["id"], {"class_id": self.cls["id"], "game_id": "question-quiz"})
        with self.service.connection() as db:
            db.execute("UPDATE game_content_sessions SET closed_at='2000-01-01T00:00:00+00:00' WHERE id=?", (started["session_id"],))
        _, active = self._start("class-goal", target=3)
        self.service.save_retention_policy(self.teacher["id"], {
            "class_id": self.cls["id"], "retention_days": 1, "approver_2": self.teacher2["id"],
        })
        self.service.confirm_retention_policy(self.teacher2["id"], {
            "class_id": self.cls["id"], "password": "local-game-content-password-2",
        })
        preview = self.service.preview_retention_deletion(self.teacher["id"], self.cls["id"])
        self.assertEqual(preview["expired_game_content_sessions_count"], 1)
        self.assertEqual(preview["expired_game_content_attempts_count"], 1)
        self.assertEqual(preview["expired_game_content_progress_count"], 1)
        self.assertEqual(preview["expired_game_content_participants_count"], 1)
        result = self.service.execute_retention_deletion(self.teacher["id"], {
            "class_id": self.cls["id"], "dual_confirmed": True,
            "approver_2_id": self.teacher2["id"], "approver_2_password": "local-game-content-password-2",
        })
        self.assertEqual(result["deleted_game_content_sessions_count"], 1)
        self.assertEqual(result["deleted_game_content_participants_count"], 1)
        self.assertTrue(result["teacher_game_content_sets_preserved"])
        with self.service.read_connection() as db:
            self.assertIsNone(db.execute("SELECT 1 FROM game_content_sessions WHERE id=?", (started["session_id"],)).fetchone())
            self.assertIsNotNone(db.execute("SELECT 1 FROM game_content_sessions WHERE id=? AND status='active'", (active["session_id"],)).fetchone())
            self.assertIsNotNone(db.execute("SELECT 1 FROM game_content_sets WHERE id=?", (content_set["id"],)).fetchone())


if __name__ == "__main__":
    unittest.main()
