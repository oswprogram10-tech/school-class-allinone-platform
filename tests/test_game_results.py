"""Game results export, teacher-PC store and view API (plan 3.2, P3), synthetic data only."""
from contextlib import closing
import dataclasses
import io
import json
import os
import socket
import sqlite3
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import Mock, patch

from 서버 import essay_api, game_access, game_api
from 서버.class_signals import BOARD
from 서버.essay_service import EssayService
from 서버.game_results import GameResultsError, GameResultStore, normalize
from 서버.game_runtime import GAMES, GameRuntime, GameScopeStore, RuntimeErrorResponse, proxy_ticket

ROOT = Path(__file__).resolve().parents[1]
SCOPE = {"teacher_id": "t", "class_id": "c1"}


def export(rows=None, **extra):
    data = {"schema": "thinkgrow.game-results/1", "gameId": "pico", "instance": "i1", "title": "피코 파크",
            "collectedAt": "2026-11-13T00:00:00Z", "summary": {"groups": 1, "roomStates": {"1": "CLEARED"}},
            "columns": [{"key": "group", "label": "모둠"}, {"key": "cleared", "label": "클리어"}],
            "rows": rows if rows is not None else [{"id": "1", "group": "1모둠", "cleared": 2, "secret": "drop"}]}
    data.update(extra)
    return data


class NormalizeTests(unittest.TestCase):
    def test_keeps_only_declared_columns_and_scalars(self):
        result = normalize(export(rows=[{"id": "1", "group": "x" * 500, "cleared": {"nested": 1}, "other": 3}]))
        self.assertEqual(result["rows"], [{"id": "1", "group": "x" * 200}])
        self.assertEqual(result["summary"], {"groups": 1, "roomStates": {"1": "CLEARED"}})

    def test_rejects_an_export_without_a_table(self):
        with self.assertRaises(GameResultsError):
            normalize({"rows": []})
        with self.assertRaises(GameResultsError):
            normalize(export(columns=[{"label": "no key"}]))

    def test_caps_rows(self):
        result = normalize(export(rows=[{"id": str(i), "group": "g"} for i in range(1500)]))
        self.assertEqual(len(result["rows"]), 1000)
        self.assertTrue(result["truncated"])


class StoreTests(unittest.TestCase):
    def setUp(self):
        (ROOT / "tests/tmp").mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / "tests/tmp")
        self.db = Path(self.temp.name) / "synthetic.sqlite3"
        self.store = GameResultStore(self.db)

    def tearDown(self):
        self.temp.cleanup()

    def test_save_list_get_round_trip_per_class(self):
        first = self.store.save(SCOPE, "pico", export(), run="pico-1")
        second = self.store.save(SCOPE, "donut", export(title="도넛"), run=None)
        self.store.save({"teacher_id": "t2", "class_id": "c2"}, "pico", export())
        listed = self.store.list("c1")
        self.assertEqual([r["id"] for r in listed], [second["id"], first["id"]])
        record = self.store.get(first["id"])
        self.assertEqual((record["classId"], record["gameId"], record["run"]), ("c1", "pico", "pico-1"))
        self.assertEqual(record["rows"], [{"id": "1", "group": "1모둠", "cleared": 2}])
        self.assertIsNone(self.store.get("missing"))

    def test_needs_a_class_scope(self):
        with self.assertRaises(GameResultsError):
            self.store.save(None, "pico", export())

    def test_only_adds_its_own_table(self):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("CREATE TABLE existing(x)")
        self.store.save(SCOPE, "pico", export())
        with closing(sqlite3.connect(self.db)) as db:
            names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertEqual(names, {"existing", "game_results"})

    def test_missing_db_lists_nothing(self):
        self.assertEqual(GameResultStore(Path(self.temp.name) / "none.sqlite3").list("c1"), [])


class ResultsApiTests(unittest.TestCase):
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
        BOARD.clear()

    def tearDown(self):
        BOARD.clear()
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

    def link_pico(self):
        self.runtime.states["pico"]["scope"] = {"teacher_id": "t", "class_id": self.class_id}
        BOARD.publish(self.class_id, "game_open", "pico")

    def test_save_then_list_and_view(self):
        self.link_pico()
        with patch.object(self.runtime, "collect_results", return_value=export()) as collect:
            status, saved = self.call("/api/games/pico/results", {"id": "t", "role": "teacher"}, "POST", {})
        collect.assert_called_once_with("pico")
        self.assertEqual(status, 200)
        self.assertEqual((saved["rowCount"], saved["run"]), (1, BOARD.current(self.class_id)["run"]))
        status, listed = self.call("/api/games/results?class_id=" + self.class_id, {"id": "t", "role": "teacher"})
        self.assertEqual([r["id"] for r in listed["results"]], [saved["id"]])
        status, record = self.call("/api/games/results/" + saved["id"], {"id": "t", "role": "teacher"})
        self.assertEqual((status, record["title"]), (200, "피코 파크"))

    def test_unlinked_game_cannot_save(self):
        with patch.object(self.runtime, "collect_results") as collect:
            status, body = self.call("/api/games/pico/results", {"id": "t", "role": "teacher"}, "POST", {})
        self.assertEqual(status, 409)
        collect.assert_not_called()

    def test_other_teachers_and_students_cannot_see_results(self):
        self.link_pico()
        with patch.object(self.runtime, "collect_results", return_value=export()):
            _, saved = self.call("/api/games/pico/results", {"id": "t", "role": "teacher"}, "POST", {})
        status, _ = self.call("/api/games/results?class_id=" + self.class_id, {"id": "other", "role": "teacher"})
        self.assertEqual(status, 403)
        status, _ = self.call("/api/games/results/" + saved["id"], {"id": "other", "role": "teacher"})
        self.assertEqual(status, 403)
        status, _ = self.call("/api/games/results?class_id=" + self.class_id, {"id": "s", "role": "student"})
        self.assertEqual(status, 403)
        status, _ = self.call("/api/games/pico/results", {"id": "other", "role": "teacher"}, "POST", {})
        self.assertEqual(status, 403)

    def test_engine_failure_is_reported_and_nothing_is_saved(self):
        self.link_pico()
        with patch.object(self.runtime, "collect_results", side_effect=RuntimeErrorResponse("게임에서 결과를 받지 못했습니다.", 502)):
            status, body = self.call("/api/games/pico/results", {"id": "t", "role": "teacher"}, "POST", {})
        self.assertEqual(status, 502)
        _, listed = self.call("/api/games/results?class_id=" + self.class_id, {"id": "t", "role": "teacher"})
        self.assertEqual(listed["results"], [])

    # P4: lesson end = game_closing -> save -> stop -> game_closed (plan 3.2).
    def close(self, user, body=None):
        seen = []
        stop = patch.object(self.runtime, "stop", side_effect=lambda key: seen.append(("stop", (BOARD.current(self.class_id) or {}).get("kind"))) or {"id": key, "running": False})
        release = patch.object(self.runtime, "release", side_effect=lambda key: seen.append(("release",)) or {"id": key, "running": False})
        with stop, release:
            status, data = self.call("/api/games/pico/close", user, "POST", body if body is not None else {})
        return status, data, seen

    def test_close_saves_before_stopping_and_announces_each_step(self):
        self.link_pico()
        kinds = []
        def collect(key):
            kinds.append(BOARD.current(self.class_id)["kind"])
            return export()
        with patch.object(self.runtime, "collect_results", side_effect=collect):
            status, data, seen = self.close({"id": "t", "role": "teacher"})
        self.assertEqual(status, 200)
        self.assertEqual(kinds, ["game_closing"], "students are told before results are read")
        self.assertEqual(data["saved"]["rowCount"], 1)
        self.assertEqual(seen, [("stop", "game_closing"), ("release",)])
        self.assertEqual(BOARD.current(self.class_id)["kind"], "game_closed")
        _, listed = self.call("/api/games/results?class_id=" + self.class_id, {"id": "t", "role": "teacher"})
        self.assertEqual(len(listed["results"]), 1)

    def test_close_keeps_the_game_running_when_saving_fails(self):
        self.link_pico()
        with patch.object(self.runtime, "collect_results", side_effect=RuntimeErrorResponse("게임에서 결과를 받지 못했습니다.", 502)):
            status, data, seen = self.close({"id": "t", "role": "teacher"})
        self.assertEqual(status, 502)
        self.assertEqual(seen, [], "the server must not stop without saved results")
        self.assertEqual(BOARD.current(self.class_id)["kind"], "game_closing")
        self.assertEqual(self.runtime.states["pico"]["scope"]["class_id"], self.class_id)

    def test_force_close_stops_without_asking_for_results(self):
        self.link_pico()
        with patch.object(self.runtime, "collect_results") as collect:
            status, data, seen = self.close({"id": "t", "role": "teacher"}, {"force": True})
        collect.assert_not_called()
        self.assertEqual((status, data["forced"], data["saved"]), (200, True, None))
        self.assertEqual(seen, [("stop", "game_closing"), ("release",)])
        self.assertEqual(BOARD.current(self.class_id)["kind"], "game_closed")

    def test_close_with_nothing_to_save_still_closes(self):
        self.link_pico()
        with patch.object(self.runtime, "collect_results", side_effect=RuntimeErrorResponse("게임 서버가 켜져 있을 때만 결과를 가져올 수 있습니다.", 409)):
            status, data, seen = self.close({"id": "t", "role": "teacher"})
        self.assertEqual((status, data["skipped"], data["saved"]), (200, "no_results", None))
        self.assertEqual(BOARD.current(self.class_id)["kind"], "game_closed")

    def test_other_teacher_and_student_cannot_close(self):
        self.link_pico()
        for user in ({"id": "other", "role": "teacher"}, {"id": "s", "role": "student"}):
            with patch.object(self.runtime, "collect_results", return_value=export()) as collect:
                status, _, seen = self.close(user)
            self.assertEqual(status, 403, user)
            self.assertEqual(seen, [])
            collect.assert_not_called()
        self.assertEqual(BOARD.current(self.class_id)["kind"], "game_open")

    def test_close_of_a_shared_game_just_stops_it(self):
        with patch.object(self.runtime, "collect_results") as collect:
            status, data, seen = self.close({"id": "t", "role": "teacher"})
        collect.assert_not_called()
        self.assertEqual((status, seen, data["saved"]), (200, [("stop", None)], None))

    def test_static_games_have_no_results(self):
        with self.assertRaises(RuntimeErrorResponse) as caught:
            self.runtime.collect_results("shape-clippers")
        self.assertEqual(caught.exception.status, 409)
        self.assertIn("정적 게임", str(caught.exception))


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


ENGINES = {
    "alley8": ("교사용_프로그램/alley8/server.js", "CLASSROOM_GAME_PORT"),
    "donut": ("교사용_프로그램/donut/server.js", "CLASSROOM_GAME_PORT"),
    "pico": ("교사용_프로그램/pico/server.js", "PICO_PORT"),
}


@unittest.skipUnless((ROOT / "교사용_프로그램/pico/node_modules/ws").is_dir(), "pico dependency (ws) is not installed")
class EngineExportTests(unittest.TestCase):
    """Runs the real engines on free ports and reads them through GameRuntime.collect_results."""

    def setUp(self):
        self.runtime = GameRuntime(ROOT, "synthetic-secret", lambda: {}, lambda: "http", lambda: None)
        self.procs = []

    def tearDown(self):
        for proc in self.procs:
            proc.kill()
            proc.wait(10)

    def launch(self, key, scope=SCOPE):
        script, port_env = ENGINES[key]
        port = free_port()
        instance = "inst-" + key
        env = {k: v for k, v in os.environ.items() if not k.startswith("CLASSROOM_")}
        env.update({"CLASSROOM_AUTH_SECRET": "synthetic-secret", "CLASSROOM_GAME_ID": key,
                    "CLASSROOM_GAME_INSTANCE": instance, port_env: str(port),
                    "CLASSROOM_GAME_SCOPE": json.dumps(scope, separators=(",", ":"))})
        proc = subprocess.Popen(["node", str(ROOT / script)], cwd=ROOT, env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.procs.append(proc)
        self.runtime.states[key].update(proc=proc, instance=instance, scope=scope)
        patcher = patch.dict(GAMES, {key: dataclasses.replace(GAMES[key], port=port)})
        patcher.start()
        self.addCleanup(patcher.stop)
        deadline = time.time() + 15
        while time.time() < deadline:
            if self.runtime.health(key):
                return port
            time.sleep(.2)
        self.fail(key + " did not become healthy")

    def request(self, key, port, role, method, path, body=None):
        headers = {"X-Classroom-Proxy": proxy_ticket("synthetic-secret", key, "inst-" + key, SCOPE, role, method, path),
                   "Content-Type": "application/json"}
        data = json.dumps(body).encode() if body is not None else None
        with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data,
                                                           method=method, headers=headers), timeout=5) as response:
            return json.loads(response.read())

    def assert_refused(self, port, headers):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/results", headers=headers), timeout=5)
        self.assertEqual(caught.exception.code, 403)

    def test_each_engine_exports_the_shared_table_only_to_the_runtime(self):
        for key in ENGINES:
            with self.subTest(key):
                port = self.launch(key)
                data = self.runtime.collect_results(key)
                self.assertEqual((data["schema"], data["gameId"], data["instance"]),
                                 ("thinkgrow.game-results/1", key, "inst-" + key))
                self.assertTrue(data["columns"])
                self.assertIsInstance(data["rows"], list)
                normalize(data)
                self.assert_refused(port, {})
                for role in ("teacher", "student", "health"):
                    self.assert_refused(port, {"X-Classroom-Proxy": proxy_ticket(
                        "synthetic-secret", key, "inst-" + key, SCOPE, role, "GET", "/api/results")})
                self.assert_refused(port, {"X-Classroom-Proxy": proxy_ticket(
                    "wrong-secret", key, "inst-" + key, SCOPE, "results", "GET", "/api/results")})

    def test_donut_export_lists_joined_students(self):
        port = self.launch("donut")
        room = self.request("donut", port, "teacher", "POST", "/api/room/create", {"title": "합성 퀴즈"})
        self.request("donut", port, "student", "POST", "/api/room/join",
                     {"pin": room["pin"], "studentName": "합성학생", "studentId": "syn-1"})
        self.request("donut", port, "student", "POST", "/api/student/update",
                     {"pin": room["pin"], "studentId": "syn-1", "radius": 55, "stage": 2, "correctCount": 3, "wrongCount": 1})
        data = self.runtime.collect_results("donut")
        self.assertEqual([(r["name"], r["stage"], r["correct"], r["wrong"]) for r in data["rows"]],
                         [("합성학생", 2, 3, 1)])

    def test_stopped_engine_cannot_be_asked(self):
        self.runtime.states["donut"].update(proc=None, instance="x")
        with self.assertRaises(RuntimeErrorResponse) as caught:
            self.runtime.collect_results("donut")
        self.assertEqual(caught.exception.status, 409)


class EduRunnerContractTests(unittest.TestCase):
    def test_edu_runner_exposes_the_same_guarded_export(self):
        source = (ROOT / "교사용_프로그램/edu-runner-3d/server.js").read_text(encoding="utf-8")
        self.assertIn("app.get('/api/results'", source)
        self.assertIn("security.sendResults(req, res,", source)


if __name__ == "__main__":
    unittest.main()
