"""Synthetic durable restart checks; never uses the app's real data directory."""
from contextlib import closing
import json
import os
from pathlib import Path
import socket
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from 서버.game_checkpoints import GameCheckpointStore, CheckpointError, StaleCheckpointError
from 서버.game_runtime import GameRuntime, GameSpec, GAMES, RuntimeErrorResponse

ROOT = Path(__file__).resolve().parents[1]
REVISION = "a" * 64
SCOPE = {"teacher_id": "synthetic-teacher", "class_id": "synthetic-class"}

class CheckpointStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = GameCheckpointStore(Path(self.temp.name) / "checkpoints.sqlite3")

    def test_scope_and_version_separation_survives_store_recreation(self):
        generation, state = self.store.claim("pico", SCOPE, REVISION)
        self.assertIsNone(state)
        self.store.save("pico", SCOPE, REVISION, generation, {"stage": 3})
        recreated = GameCheckpointStore(self.store.path)
        self.assertEqual(recreated.claim("pico", SCOPE, REVISION)[1], {"stage": 3})
        self.assertIsNone(recreated.claim("pico", {**SCOPE, "class_id": "other"}, REVISION)[1])
        self.assertIsNone(recreated.claim("pico", SCOPE, "b" * 64)[1])

    def test_old_manager_cannot_overwrite_new_generation(self):
        old, _ = self.store.claim("pico", SCOPE, REVISION)
        self.store.save("pico", SCOPE, REVISION, old, {"stage": 3})
        new, _ = self.store.claim("pico", SCOPE, REVISION)
        with self.assertRaises(StaleCheckpointError):
            self.store.save("pico", SCOPE, REVISION, old, {"stage": 99})
        self.store.save("pico", SCOPE, REVISION, new, {"stage": 4})
        self.assertEqual(self.store.claim("pico", SCOPE, REVISION)[1]["stage"], 4)

    def test_corruption_or_oversize_retains_previous_state(self):
        generation, _ = self.store.claim("pico", SCOPE, REVISION)
        self.store.save("pico", SCOPE, REVISION, generation, {"stage": 3})
        with self.assertRaises(CheckpointError):
            self.store.save("pico", SCOPE, REVISION, generation, {"huge": "x" * (1024 * 1024)})
        self.assertEqual(self.store.claim("pico", SCOPE, REVISION)[1], {"stage": 3})
        with closing(sqlite3.connect(self.store.path)) as db:
            db.execute("UPDATE game_checkpoints SET payload=?", (b"corrupt",))
            db.commit()
        with self.assertRaises(CheckpointError):
            self.store.claim("pico", SCOPE, REVISION)

def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

class RuntimeCheckpointTests(unittest.TestCase):
    def environment(self):
        return {key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "TEMP", "TMP") if key in os.environ}

    def make_runtime(self, directory):
        runtime = GameRuntime(ROOT, "synthetic-controller-secret", self.environment,
                              lambda: "http", lambda: None,
                              checkpoint_store=GameCheckpointStore(Path(directory) / "checkpoints.sqlite3"),
                              data_root=Path(directory) / "modules", checkpoint_interval=1)
        self.addCleanup(runtime.close)
        return runtime

    def test_four_engines_restore_memory_after_owned_process_crash(self):
        for game in ("alley8", "donut", "pico", "edu-runner-3d"):
            with self.subTest(game=game), tempfile.TemporaryDirectory() as directory:
                port = free_port()
                existing = GAMES.get(game)
                spec = GameSpec(game, game, port, existing.teacher if existing else "/teacher.html",
                                existing.student if existing else "/", existing.transport if existing else "websocket")
                with patch.dict(GAMES, {game: spec}):
                    first = self.make_runtime(directory)
                    first.start(game, SCOPE)
                    state = first._checkpoint_request(game, "snapshot")
                    if game == "pico":
                        state["sessionState"]["groups"]["1"]["currentStage"] = 3
                    elif game == "alley8":
                        state["roomCode"] = "SYNTHETIC"
                    elif game == "donut":
                        state["rooms"]["SYNTHETIC"] = {"pin": "SYNTHETIC", "state": "lobby", "students": {}}
                    else:
                        self.assertNotIn("database", state)
                        state["rooms"] = [["SYNTHETIC", {"players": [], "createdAt": time.time() * 1000}]]
                    first._checkpoint_request(game, "restore", state)
                    first.checkpoint(game)
                    first.states[game]["proc"].kill()
                    first.states[game]["proc"].wait(timeout=5)
                    first.close()
                    second = self.make_runtime(directory)
                    second.start(game, SCOPE)
                    restored = second._checkpoint_request(game, "snapshot")
                    if game == "pico":
                        self.assertEqual(restored["sessionState"]["groups"]["1"]["currentStage"], 3)
                    elif game == "alley8":
                        self.assertEqual(restored["roomCode"], "SYNTHETIC")
                    elif game == "donut":
                        self.assertIn("SYNTHETIC", restored["rooms"])
                    else:
                        self.assertEqual(restored["rooms"][0][0], "SYNTHETIC")
                    second.close()

    def test_old_live_manager_stops_when_checkpoint_ownership_is_taken(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(GAMES, {
                "pico": GameSpec("pico", "pico", free_port(), "/dashboard", "/student.html", "websocket")}):
            runtime = self.make_runtime(directory)
            runtime.start("pico", SCOPE)
            state = runtime.states["pico"]
            owner, saved = runtime.checkpoint_store.claim("pico", SCOPE, state["checkpoint_revision"])
            saved["sessionState"]["groups"]["1"]["currentStage"] = 7
            runtime.checkpoint_store.save("pico", SCOPE, state["checkpoint_revision"], owner, saved)
            state["proc"].wait(timeout=6)
            self.assertIsNotNone(state["proc"].poll())
            self.assertEqual(runtime.checkpoint_store.claim("pico", SCOPE, state["checkpoint_revision"])[1]
                             ["sessionState"]["groups"]["1"]["currentStage"], 7)
            runtime.close()

    def test_periodic_save_and_private_gateway_boundary(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(GAMES, {
                "pico": GameSpec("pico", "pico", free_port(), "/dashboard", "/student.html", "websocket")}):
            runtime = self.make_runtime(directory)
            runtime.start("pico", SCOPE)
            import urllib.request, urllib.error
            forbidden = urllib.request.Request(
                "http://127.0.0.1:" + str(GAMES["pico"].port) + "/__thinkgrow_runtime/snapshot",
                data=b"{}", method="POST")
            with self.assertRaises(urllib.error.HTTPError) as denied:
                urllib.request.urlopen(forbidden)
            self.assertEqual(denied.exception.code, 403)
            state = runtime._checkpoint_request("pico", "snapshot")
            state["sessionState"]["groups"]["1"]["currentStage"] = 4
            runtime._checkpoint_request("pico", "restore", state)
            deadline = time.monotonic() + 6
            stage = None
            while time.monotonic() < deadline:
                with closing(sqlite3.connect(runtime.checkpoint_store.path)) as db:
                    row = db.execute("SELECT payload FROM game_checkpoints").fetchone()
                    if row and row[0]:
                        stage = json.loads(row[0])["sessionState"]["groups"]["1"]["currentStage"]
                if stage == 4:
                    break
                time.sleep(.05)
            self.assertEqual(stage, 4)
            from 서버.game_gateway import resolve_route
            for target in ("/play/pico/__thinkgrow_runtime/snapshot", "/play/pico/%5f%5fthinkgrow_runtime/restore"):
                with self.assertRaises(RuntimeErrorResponse):
                    resolve_route(target)
            runtime.close()

if __name__ == "__main__":
    unittest.main()
