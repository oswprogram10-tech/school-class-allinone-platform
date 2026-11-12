"""Class signal board and its game API hooks (plan 3.3), with synthetic accounts only."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from 서버 import essay_api, game_access, game_api
from 서버.class_signals import BOARD, ClassSignalBoard
from 서버.essay_service import EssayService
from 서버.game_runtime import GameRuntime, GameScopeStore

ROOT = Path(__file__).resolve().parents[1]


class ClassSignalBoardTests(unittest.TestCase):
    def test_open_then_close_keeps_the_run_and_raises_seq(self):
        board = ClassSignalBoard()
        opened = board.publish("c1", "game_open", "pico", title="피코", path="/play/pico/student/")
        closed = board.publish("c1", "game_closed", "pico")
        self.assertGreater(closed["seq"], opened["seq"])
        self.assertEqual(closed["run"], opened["run"])
        self.assertEqual(closed["path"], "/play/pico/student/")
        self.assertIsNone(board.publish("c1", "game_closed", "pico"), "closing twice must not create a new signal")

    def test_close_of_another_game_does_not_touch_the_open_one(self):
        board = ClassSignalBoard()
        board.publish("c1", "game_open", "pico")
        self.assertIsNone(board.publish("c1", "game_closed", "donut"))
        self.assertIsNone(board.publish("c2", "game_closed", "pico"))
        self.assertEqual(board.current("c1")["kind"], "game_open")

    def test_each_open_is_a_new_run(self):
        board = ClassSignalBoard()
        first = board.publish("c1", "game_open", "pico")["run"]
        board.publish("c1", "game_closed", "pico")
        self.assertNotEqual(board.publish("c1", "game_open", "pico")["run"], first)

    def test_latest_picks_newest_of_the_students_classes_only(self):
        board = ClassSignalBoard()
        board.publish("c1", "game_open", "pico")
        newest = board.publish("c2", "game_open", "donut")
        board.publish("c3", "game_open", "alley8")
        self.assertEqual(board.latest(["c1", "c2"])["seq"], newest["seq"])
        self.assertEqual(board.latest([]), {"seq": 0, "kind": None})
        self.assertNotIn("at", board.latest(["c1"]))

    def test_rejects_unknown_kinds(self):
        with self.assertRaises(ValueError):
            ClassSignalBoard().publish("c1", "game_paused", "pico")


class ClassSignalApiTests(unittest.TestCase):
    def setUp(self):
        (ROOT / "tests/tmp").mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / "tests/tmp")
        self.db = Path(self.temp.name) / "synthetic.sqlite3"
        self.service = EssayService(self.db)
        for uid, role in [("t", "teacher"), ("s", "student"), ("outside", "student")]:
            self.service.create_user(uid, role, uid)
        self.class_id = self.service.new_class("t", {"name": "합성 학급"})["id"]
        with self.service.connection() as db:
            db.execute("INSERT INTO class_members(class_id,student_id,joined_at) VALUES(?,?,?)",
                       (self.class_id, "s", "synthetic"))
        self.runtime = GameRuntime(ROOT, "secret", lambda: {}, lambda: "http", lambda: None, GameScopeStore(self.db))
        self.store = patch.object(essay_api, "store", return_value=self.service)
        self.store.start()
        BOARD.clear()

    def tearDown(self):
        BOARD.clear()
        self.store.stop()
        self.temp.cleanup()

    def call(self, path, user, method="GET", body=None):
        raw = json.dumps(body).encode() if body is not None else b""
        handler = Mock(path=path, command=method, rfile=io.BytesIO(raw),
                       headers={"Content-Length": str(len(raw))})
        handler.same_origin.return_value = True
        handler.has_session.return_value = False
        handler.local_teacher.return_value = False
        with patch.object(game_access, "actor", return_value=user):
            self.assertTrue(game_api.dispatch(handler, self.runtime, lambda *_: None, "127.0.0.1", 8000))
        return handler.json_response.call_args.args

    def start_pico(self):
        ready = {"id": "pico", "title": "피코 파크", "running": True, "studentPath": "/play/pico/student/"}

        def fake_start(key, scope):
            self.runtime.states[key]["scope"] = scope
            return dict(ready, scope=scope)
        with patch.object(self.runtime, "start", side_effect=fake_start):
            return self.call("/api/games/pico/start", {"id": "t", "role": "teacher"}, "POST", {"class_id": self.class_id})

    def test_class_linked_start_opens_for_members_only(self):
        status, _ = self.start_pico()
        self.assertEqual(status, 200)
        status, signal = self.call("/api/games/signal", {"id": "s", "role": "student"})
        self.assertEqual(status, 200)
        self.assertEqual((signal["kind"], signal["game_id"], signal["path"]), ("game_open", "pico", "/play/pico/student/"))
        _, other = self.call("/api/games/signal", {"id": "outside", "role": "student"})
        self.assertEqual(other, {"seq": 0, "kind": None})
        _, teacher_view = self.call("/api/games/signal", {"id": "t", "role": "teacher"})
        self.assertEqual(teacher_view["seq"], 0)

    def test_stop_sends_closed_with_the_same_run(self):
        self.start_pico()
        _, opened = self.call("/api/games/signal", {"id": "s", "role": "student"})
        with patch.object(self.runtime, "stop", return_value={"id": "pico", "running": False}):
            status, _ = self.call("/api/games/pico/stop", {"id": "t", "role": "teacher"}, "POST", {})
        self.assertEqual(status, 200)
        _, closed = self.call("/api/games/signal", {"id": "s", "role": "student"})
        self.assertEqual((closed["kind"], closed["run"]), ("game_closed", opened["run"]))
        self.assertGreater(closed["seq"], opened["seq"])

    def test_start_that_is_not_ready_or_not_class_linked_sends_nothing(self):
        with patch.object(self.runtime, "start", return_value={"id": "pico", "running": False, "scope": None}):
            self.call("/api/games/pico/start", {"id": "t", "role": "teacher"}, "POST", {"class_id": self.class_id})
            self.call("/api/games/pico/start", {"id": "t", "role": "teacher"}, "POST", {})
        _, signal = self.call("/api/games/signal", {"id": "s", "role": "student"})
        self.assertEqual(signal["seq"], 0)

    def test_signal_needs_a_login(self):
        status, body = self.call("/api/games/signal", None)
        self.assertEqual(status, 401)
        self.assertFalse(body["success"])

    def test_inactive_membership_stops_receiving(self):
        self.start_pico()
        with self.service.connection() as db:
            db.execute("UPDATE class_members SET status='inactive' WHERE student_id='s'")
        _, signal = self.call("/api/games/signal", {"id": "s", "role": "student"})
        self.assertEqual(signal["seq"], 0)


if __name__ == "__main__":
    unittest.main()
