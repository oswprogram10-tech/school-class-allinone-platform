"""Synthetic contract tests for online game execution capability reporting.

No emulator, network, production flag, or real account is used.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cloud.game_service import (
    APPROVED_CATALOG, BUILTIN_GAMES, PLACEHOLDER_CATALOG_REASON, GameService,
)
from cloud.identity import IdentityError
from scripts.firebase_prepare import inject_game_exit, prepare

try:
    from tests.test_firebase_learning_extensions import MockFirestore, MockIdentityService
except ImportError:
    from test_firebase_learning_extensions import MockFirestore, MockIdentityService


TEACHER = {"id": "t_exec_1", "role": "teacher", "name": "합성 담임"}


class GameExecutionStatusTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.service = GameService(self.identity)
        self.db.collection("teachers").document("t_exec_1").set(
            {"id": "t_exec_1", "uid": "uid_exec_1", "name": "합성 담임", "active": True})
        self.db.collection("classes").document("c_exec").set(
            {"id": "c_exec", "active": True, "owner_id": "t_exec_1"})

    def _status(self, env):
        with patch.dict(os.environ, env, clear=False):
            for name in ("THINKGROW_ENGINE_ORIGIN", "THINKGROW_ENGINE_BRIDGE_SECRET",
                         "THINKGROW_SERVER_GAMES_ENABLED"):
                if name not in env:
                    os.environ.pop(name, None)
            return self.service.get_status(TEACHER, "c_exec")

    def test_capabilities_fail_closed_when_execution_environment_is_absent(self):
        data = self._status({})
        self.assertEqual(data["capabilities"], {
            "bundled_engine": False, "server_games": False,
            "static_games": True, "content_games": True})
        for game in data["games"]:
            self.assertFalse(game["engine_configured"])
            self.assertFalse(game["server_games_enabled"])

    def test_capabilities_reflect_explicit_engine_and_server_flags(self):
        data = self._status({
            "THINKGROW_ENGINE_ORIGIN": "https://engine.invalid",
            "THINKGROW_ENGINE_BRIDGE_SECRET": "synthetic-bridge-secret",
            "THINKGROW_SERVER_GAMES_ENABLED": "1",
        })
        self.assertTrue(data["capabilities"]["bundled_engine"])
        self.assertTrue(data["capabilities"]["server_games"])
        for game in data["games"]:
            self.assertTrue(game["engine_configured"])
            self.assertTrue(game["server_games_enabled"])
        serialized = repr(data)
        self.assertNotIn("synthetic-bridge-secret", serialized)

    def test_every_in_scope_builtin_has_a_student_route_and_expected_runtime(self):
        data = self._status({})
        games = {game["id"]: game for game in data["games"]}
        expected = {
            "question-quiz": "content-game",
            "drawer-sort": "static", "shape-clippers": "static",
            "edu-road": "static", "colorful-lab": "static",
            "fraction_blitz": "static", "word_match": "static",
            "alley8": "bundled-engine", "donut": "bundled-engine", "pico": "bundled-engine",
            "edu-runner-3d": "bundled-engine", "eduworld-3d": "bundled-engine",
        }
        self.assertEqual({key: games[key]["runtime_type"] for key in expected}, expected)
        for key in expected:
            self.assertTrue(str(games[key]["studentPath"]).startswith("/"))
        self.assertEqual(set(BUILTIN_GAMES), set(expected))

    def test_static_preview_sources_exist_and_are_servable_paths(self):
        root = Path(__file__).resolve().parents[1]
        for module_id in ("drawer-sort", "shape-clippers", "edu-road", "colorful-lab"):
            self.assertTrue((root / "서버" / "installed_modules" / module_id / "index.html").is_file(), module_id)
        for module_id in ("fraction_blitz", "word_match"):
            self.assertTrue((root / "게임_서버" / "games" / module_id / "index.html").is_file(), module_id)

    def test_placeholder_catalog_is_visible_but_cannot_be_installed(self):
        catalog = {item["id"]: item for item in self.service.get_catalog()}
        for module_id in ("quiz-cards", "speed-math"):
            entry = catalog[module_id]
            self.assertFalse(entry["can_install"], module_id)
            self.assertEqual(entry["unavailable_reason"], PLACEHOLDER_CATALOG_REASON, module_id)
        self.assertFalse(next(item for item in APPROVED_CATALOG
                              if item["id"] == "quiz-cards")["can_install"])
        with self.assertRaises(IdentityError) as ctx:
            self.service.install_module(TEACHER, {"catalog_id": "quiz-cards"})
        self.assertEqual(ctx.exception.code, "CATALOG_GAME_UNAVAILABLE")
        self.assertEqual(ctx.exception.status, 403)


class GameHostingArtifactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1] / "dist")
        cls.result = prepare(Path(__file__).resolve().parents[1], Path(cls.temp.name))
        cls.public = Path(cls.temp.name) / "hosting"

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_exit_link_injection_is_idempotent_and_never_invents_a_body(self):
        page = b'<!doctype html><html><body class="g"><div id="root"></div></body></html>'
        once = inject_game_exit(page)
        self.assertEqual(once.count(b'id="thinkgrow-game-exit"'), 1)
        self.assertEqual(inject_game_exit(once), once)
        self.assertIn('href="/학생용_프로그램/essay.html"', once.decode("utf-8"))
        self.assertEqual(inject_game_exit(b'<p>fragment</p>'), b'<p>fragment</p>')

    def test_every_static_game_artifact_has_a_return_route(self):
        pages = sorted(self.public.glob("play/*/index.html")) + sorted(self.public.glob("games/*/index.html"))
        self.assertGreaterEqual(len(pages), 6)
        for page in pages:
            data = page.read_bytes()
            self.assertIn(b'id="thinkgrow-game-exit"', data, page)
            self.assertIn(b'!=="console"', data, page)

    def test_managed_hosting_includes_game_entry_surfaces(self):
        for name in ("cloud-games.html", "cloud-games.js", "game-entry.html", "game-entry.js",
                     "game-server-entry.html", "game-server-entry.js", "game-play.html", "game-play.js",
                     "game-content-teacher.html", "game-content-student.html",
                     "game_sdk.js", "game-gateway.js"):
            self.assertTrue((self.public / name).is_file(), name)
        self.assertGreater(self.result["files"], 300)
        self.assertFalse(self.result["production_ready"])


if __name__ == "__main__":
    unittest.main()