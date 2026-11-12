"""Server overview, idle auto-close, abnormal exit and close-all (plan section 4, P4); synthetic data only."""
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from 서버 import essay_api, game_access, game_api, game_supervisor
from 서버.class_signals import BOARD
from 서버.essay_service import EssayService
from 서버.game_runtime import GameRuntime, GameScopeStore, RuntimeErrorResponse
from 서버.game_supervisor import GameSupervisor, IDLE_LIMIT, RETRY_AFTER

ROOT = Path(__file__).resolve().parents[1]


class FakeProc:
    """Stands in for an owned engine process; the pid is this test process (metrics stay real)."""
    def __init__(self, code=None):
        self.code, self.pid, self.stdin = code, os.getpid(), None

    def poll(self):
        return self.code


class Clock:
    def __init__(self):
        self.now = 10_000.0

    def __call__(self):
        return self.now


def export():
    return {"schema": "thinkgrow.game-results/1", "gameId": "pico", "instance": "i1", "title": "피코 파크",
            "collectedAt": "2026-11-13T00:00:00Z", "summary": {},
            "columns": [{"key": "group", "label": "모둠"}], "rows": [{"id": "1", "group": "1모둠"}]}


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        self.runtime = GameRuntime(ROOT, "secret", lambda: {}, lambda: "http", lambda: None)
        self.clock = Clock()
        self.closer = Mock(return_value={})
        self.sup = GameSupervisor(self.runtime, self.closer, clock=self.clock, memory=lambda: None)
        BOARD.clear()

    def tearDown(self):
        BOARD.clear()

    def run_game(self, key="pico", scope={"teacher_id": "t", "class_id": "c1"}):
        self.runtime.states[key].update(proc=FakeProc(), started=self.clock.now, scope=scope)
        return self.runtime.states[key]

    def test_idle_class_game_is_closed_after_thirty_minutes(self):
        self.run_game()
        self.clock.now += IDLE_LIMIT - 60
        self.sup.tick()
        self.closer.assert_not_called()
        self.clock.now += 61
        self.sup.tick()
        self.closer.assert_called_once_with(self.runtime, "pico")
        self.assertEqual(self.runtime.states["pico"]["events"][-1]["outcome"], "closed_idle")

    def test_student_traffic_and_live_connections_keep_it_open(self):
        state = self.run_game()
        self.clock.now += IDLE_LIMIT - 10
        state["student_seen"] = self.clock.now          # a request through the gateway
        self.clock.now += 20
        self.sup.tick()
        state["live_students"] = 1                      # an open WebSocket/SSE relay
        self.clock.now += IDLE_LIMIT * 2
        self.sup.tick()
        self.closer.assert_not_called()

    def test_shared_and_static_games_are_never_auto_closed(self):
        self.run_game(scope=None)
        self.run_game("shape-clippers")
        self.clock.now += IDLE_LIMIT * 3
        self.sup.tick()
        self.closer.assert_not_called()

    def test_failed_save_keeps_the_game_and_retries_later(self):
        self.run_game()
        self.closer.side_effect = RuntimeErrorResponse("결과를 저장하지 못해 게임을 끄지 않았습니다.", 502)
        self.clock.now += IDLE_LIMIT + 1
        self.sup.tick()
        self.sup.tick()
        self.assertEqual(self.closer.call_count, 1, "not retried every tick")
        self.assertEqual(self.runtime.states["pico"]["events"][-1]["outcome"], "save_failed")
        self.clock.now += RETRY_AFTER
        self.sup.tick()
        self.assertEqual(self.closer.call_count, 2)

    def test_abnormal_exit_is_reported_once_and_closes_student_frames(self):
        state = self.run_game()
        BOARD.publish("c1", "game_open", "pico")
        state["proc"].code = 1
        self.sup.tick()
        self.sup.tick()
        outcomes = [e["outcome"] for e in state["events"] if e["action"] == "exit"]
        self.assertEqual(outcomes, ["abnormal"])
        self.assertEqual(self.sup.abnormal["pico"]["exitCode"], 1)
        self.assertEqual(BOARD.current("c1")["kind"], "game_closed")
        self.assertEqual(state["scope"]["class_id"], "c1", "the teacher still sees which class it was")

    def test_our_own_stop_is_not_abnormal(self):
        state = self.run_game()
        state["proc"].code, state["started"] = 0, None   # what GameRuntime._stop leaves behind
        self.sup.tick()
        self.assertNotIn("pico", self.sup.abnormal)

    def test_overview_rows_and_warnings(self):
        self.run_game()
        self.sup.cpu_percent["pico"] = 95.0
        self.sup.memory = lambda: (8 * 1024 ** 3, 512 * 1024 ** 2)
        status = {"id": "pico", "title": "피코 파크", "running": True, "owned": True, "phase": "healthy",
                  "scope": {"teacher_id": "t", "class_id": "c1"}, "uptimeSeconds": 5,
                  "metrics": {"rssBytes": 2 * 1024 ** 3}}
        data = self.sup.overview([status], lambda key, class_id: 1794500000)
        row = data["games"][0]
        self.assertEqual((row["classId"], row["lastSavedAt"], row["idleMinutes"], row["cpuPercent"]), ("c1", 1794500000, 0, 95.0))
        self.assertEqual(sorted(w["kind"] for w in data["warnings"]), ["cpu", "memory", "system_memory"])

    def test_note_student_counts_live_relays(self):
        self.runtime.note_student("pico", 1)
        self.runtime.note_student("pico", 1)
        self.runtime.note_student("pico", -1)
        self.runtime.note_student("pico", -5)
        self.assertEqual(self.runtime.states["pico"]["live_students"], 0)
        self.assertIsNotNone(self.runtime.states["pico"]["student_seen"])


class OverviewApiTests(unittest.TestCase):
    def setUp(self):
        (ROOT / "tests/tmp").mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / "tests/tmp")
        self.db = Path(self.temp.name) / "synthetic.sqlite3"
        self.service = EssayService(self.db)
        for uid, role in [("t", "teacher"), ("other", "teacher"), ("s", "student")]:
            self.service.create_user(uid, role, uid)
        self.class_id = self.service.new_class("t", {"name": "합성 학급"})["id"]
        self.runtime = GameRuntime(ROOT, "secret", lambda: {}, lambda: "http", lambda: None, GameScopeStore(self.db))
        self.store = patch.object(essay_api, "store", return_value=self.service)
        self.store.start()
        self.sup = patch.object(game_supervisor, "SUPERVISOR", GameSupervisor(self.runtime, game_api.close_game, memory=lambda: None))
        self.sup.start()
        BOARD.clear()

    def tearDown(self):
        BOARD.clear()
        self.sup.stop()
        self.store.stop()
        self.temp.cleanup()

    def call(self, path, user, method="GET", body=None):
        raw = json.dumps(body).encode() if body is not None else b""
        handler = Mock(path=path, command=method, rfile=io.BytesIO(raw), headers={"Content-Length": str(len(raw))})
        handler.same_origin.return_value = True
        handler.has_session.return_value = False
        handler.local_teacher.return_value = False
        with patch.object(game_access, "actor", return_value=user):
            self.assertTrue(game_api.dispatch(handler, self.runtime, lambda *_: None, "127.0.0.1", 8000))
        return handler.json_response.call_args.args

    def link(self, key):
        self.runtime.states[key].update(proc=FakeProc(), started=1.0, scope={"teacher_id": "t", "class_id": self.class_id})
        BOARD.publish(self.class_id, "game_open", key)

    def status(self, key):
        state = self.runtime.states[key]
        alive = state["proc"] is not None and state["proc"].poll() is None
        return {"id": key, "title": key, "running": alive, "owned": alive, "phase": "healthy" if alive else "stopped",
                "scope": state["scope"], "metrics": {"rssBytes": None}, "uptimeSeconds": None}

    def stopper(self, key):
        self.runtime.states[key]["proc"].code = 0
        self.runtime.states[key]["started"] = None
        return self.status(key)

    def test_overview_is_for_teachers_and_hides_other_teachers_classes(self):
        self.link("pico")
        with patch.object(self.runtime, "status", side_effect=self.status):
            status, data = self.call("/api/games/overview", {"id": "t", "role": "teacher"})
            self.assertEqual(status, 200)
            self.assertIn("pico", [g["id"] for g in data["games"]])
            _, other = self.call("/api/games/overview", {"id": "other", "role": "teacher"})
            self.assertNotIn("pico", [g["id"] for g in other["games"]])
            status, _ = self.call("/api/games/overview", {"id": "s", "role": "student"})
            self.assertEqual(status, 403)

    def test_close_all_saves_class_games_and_reports_failures(self):
        self.link("pico")
        self.link("donut")
        self.runtime.states["alley8"].update(proc=FakeProc(), started=1.0, scope=None)   # shared mode
        static_status = {"id": "shape-clippers", "title": "도형", "running": True, "owned": True, "phase": "healthy",
                         "scope": None, "metrics": {"rssBytes": None}, "uptimeSeconds": None}
        base_status = self.status
        self.status = lambda key: static_status if key == "shape-clippers" else base_status(key)
        def collect(key):
            if key == "donut":
                raise RuntimeErrorResponse("게임에서 결과를 받지 못했습니다.", 502)
            return export()
        with patch.object(self.runtime, "status", side_effect=self.status), \
             patch.object(self.runtime, "stop", side_effect=self.stopper), \
             patch.object(self.runtime, "collect_results", side_effect=collect):
            status, data = self.call("/api/games/close-all", {"id": "t", "role": "teacher"}, "POST", {})
        self.assertEqual(status, 200)
        result = {g["id"]: g for g in data["games"]}
        self.assertEqual((result["pico"]["ok"], result["pico"]["saved"]), (True, 1))
        self.assertTrue(result["alley8"]["ok"])
        self.assertFalse(result["donut"]["ok"])
        self.assertNotIn("shape-clippers", result, "an unlinked static game has no server to stop")
        self.assertFalse(data["success"])
        self.assertIsNone(self.runtime.states["pico"]["scope"], "the owner's lesson link is released")
        self.assertIsNone(self.runtime.states["donut"]["proc"].poll(), "a failed save keeps donut running")
        self.assertEqual(BOARD.current(self.class_id)["game_id"], "donut")


if __name__ == "__main__":
    unittest.main()
