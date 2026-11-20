"""GAME-V4a: the per-game switch that retires an engine game.

``gamePlatform/builtinProducts.retired_engines`` names engine games (alley8, donut, pico,
edu-runner-3d, eduworld-3d) whose engine route is closed. An empty switch changes nothing.
All on the in-memory Firestore doubles; the script runs against them too (never a real project).
"""
from datetime import datetime, timedelta, timezone
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_game_builtin_products import (  # noqa: E402
    CLASS_B, STUDENT, TEACHER_B, BuiltinProductBase, script)
from cloud import game_service as gs  # noqa: E402
from cloud.engine_bridge import ENGINES, EngineBridge  # noqa: E402
from cloud.identity import IdentityError, _digest  # noqa: E402

RETIRED = (409, "ENGINE_GAME_RETIRED")
ENGINE_IDS = ["alley8", "donut", "pico", "edu-runner-3d", "eduworld-3d"]
CONFIG = (gs.BUILTIN_PRODUCT_CONFIG_COLLECTION, gs.BUILTIN_PRODUCT_CONFIG_DOC)


class RetireBase(BuiltinProductBase):
    def setUp(self):
        super().setUp()
        self.identity = mock.Mock(db=self.db)
        self.identity.settings.mode = "local"
        self.identity.settings.onboarding_required = False
        self.identity.auth.verify_session_cookie.return_value = {"uid": "u1", "auth_time": 100}
        self.identity.auth.get_user.return_value = mock.Mock(disabled=False, tokens_valid_after_timestamp=0)
        self.identity._teacher_profile.return_value = TEACHER_B
        self.identity._student_profile.return_value = (STUDENT, None)
        self.bridge = EngineBridge(self.identity, self.games)
        self.bridge.RETIRED_CACHE_SECONDS = 0  # these tests flip the switch and look at once
        env = mock.patch.dict(os.environ, {"THINKGROW_ENGINE_ORIGIN": "https://engine.example"})
        env.start()
        self.addCleanup(env.stop)

    def config_ref(self):
        return self.db.collection(*CONFIG[:1]).document(CONFIG[1])

    def put_config(self, data):
        self.config_ref().set(data)
        gs._clear_pointer_cache()

    def retire(self, *ids, **extra):
        self.put_config({"retired_engines": list(ids), **extra})

    def engine_room(self, game_id, student=True):
        """Open a room through start_game; optionally let the student into it."""
        self.start(TEACHER_B, CLASS_B, game_id)
        gs._clear_room_cache()
        if student:
            ref = self.db.collection("gameRooms").document(f"{game_id}__{CLASS_B}")
            data = ref.get().to_dict()
            data["participants"] = {STUDENT["id"]: {"joined_at": "2026-11-20T00:00:00+00:00"}}
            ref.set(data)
            gs._clear_room_cache()

    def listed_ids(self):
        return [g["id"] for g in self.games.get_status(TEACHER_B, CLASS_B)["games"]]

    def catalog_ids(self):
        return [row["id"] for row in self.games.get_status(TEACHER_B, CLASS_B)["builtin_catalog"]]

    def student_ids(self):
        return [g["id"] for g in self.games.get_participation({**STUDENT, "class_id": CLASS_B})["games"]]

    def market_ids(self):
        rows = self.market.search(TEACHER_B, {"type": ["game"], "page_size": ["50"]})["items"]
        return [row["builtin_game_id"] for row in rows if row.get("builtin_game_id")]

    def session_for(self, game_id, actor=TEACHER_B):
        role = actor["role"]
        run_id = self.db.collection("gameRooms").document(f"{game_id}__{CLASS_B}").get().to_dict()["run_id"]
        self.db.collection("uidMappings").document("u1").set(
            {"active": True, "app_user_id": actor["id"], "role": role})
        self.db.collection("engineSessions").document(_digest("s" * 40)).set({
            "actor_id": actor["id"], "role": role, "uid": "u1", "auth_time": 100,
            "game_id": game_id, "class_id": CLASS_B, "run_id": run_id,
            "expires_at": datetime.now(timezone.utc) + timedelta(hours=1)})
        return {"session": "s" * 40, "game_id": game_id, "runtime_id": "rt1", "load": False}

    def ticket(self, game_id, actor=TEACHER_B):
        return self.error_of(self.bridge.issue, actor, game_id, {"class_id": CLASS_B}, "cookie")


class SwitchConstantTests(unittest.TestCase):
    def test_allowed_ids_equal_the_engine_table(self):
        self.assertEqual(set(gs.ENGINE_GAME_IDS), set(ENGINES))
        self.assertEqual(len(gs.ENGINE_GAME_IDS), len(set(gs.ENGINE_GAME_IDS)))
        for game_id in gs.ENGINE_GAME_IDS:
            self.assertIn(game_id, gs.BUILTIN_GAMES)
            self.assertEqual(gs.BUILTIN_GAMES[game_id]["runtime_type"], "bundled-engine")

    def test_reading_ignores_anything_unexpected(self):
        read = gs.retired_engine_ids
        self.assertEqual(read({}), frozenset())
        self.assertEqual(read(None), frozenset())
        self.assertEqual(read({"retired_engines": "donut"}), frozenset())
        self.assertEqual(read({"retired_engines": {"donut": True}}), frozenset())
        self.assertEqual(read({"retired_engines": ["nope", 5, None, ["donut"], "tg-donut", "fraction_blitz"]}),
                         frozenset())
        self.assertEqual(read({"retired_engines": ["nope", "donut", 7, "pico", "donut"]}),
                         frozenset({"donut", "pico"}))


class EmptySwitchTests(RetireBase):
    """No document, no field, an empty array or odd values: everything is as before."""

    NEUTRAL = (None, {}, {"owner_id": "t_cloud_1"}, {"retired_engines": []}, {"retired_engines": "donut"},
               {"retired_engines": 5}, {"retired_engines": {"donut": True}}, {"retired_engines": ["nope", 3, None]},
               {"retired_engines": ["tg-donut", "fraction_blitz"]})

    def test_lists_room_opening_and_admission_are_unchanged(self):
        for config in self.NEUTRAL:
            with self.subTest(config=config):
                self.clear_owner()
                if config is not None:
                    self.put_config(config)
                for key in ("donut", "alley8"):
                    self.db.collection("gameRooms").document(f"{key}__{CLASS_B}").delete()
                self.assertEqual([g for g in self.listed_ids() if g in ENGINE_IDS], ENGINE_IDS)
                self.assertEqual([g for g in self.catalog_ids() if g in ENGINE_IDS], ENGINE_IDS)
                self.assertEqual([g for g in self.market_ids() if g in ENGINE_IDS], ENGINE_IDS)
                self.engine_room("donut")
                self.assertIn("donut", self.student_ids())
                self.assertEqual(self.bridge._scope(TEACHER_B, "donut", CLASS_B)["status"], "running")
                self.assertEqual(self.bridge.issue(TEACHER_B, "donut", {"class_id": CLASS_B}, "c")["expires_in"], 60)
                self.games.stop_game(TEACHER_B, "donut", {"class_id": CLASS_B})

    def test_a_read_failure_is_raised_not_read_as_retired(self):
        real = self.db.collection

        class Boom:
            def get(self, transaction=None):
                raise RuntimeError("firestore down")

        def collection(name):
            if name == gs.BUILTIN_PRODUCT_CONFIG_COLLECTION:
                return mock.Mock(document=lambda _id: Boom())
            return real(name)

        with mock.patch.object(self.db, "collection", side_effect=collection):
            with self.assertRaises(RuntimeError):
                self.games.get_status(TEACHER_B, CLASS_B)
            with self.assertRaises(RuntimeError):
                self.games.start_game(TEACHER_B, "donut", {"class_id": CLASS_B})
            with self.assertRaises(RuntimeError):
                self.bridge._scope(TEACHER_B, "donut", CLASS_B)


class RetireDonutTests(RetireBase):
    def test_retired_donut_leaves_every_list_and_cannot_open(self):
        self.retire("donut")
        self.assertNotIn("donut", self.listed_ids())
        self.assertNotIn("donut", self.catalog_ids())
        self.assertNotIn("donut", self.market_ids())
        self.assertEqual(self.error_of(self.games.start_game, TEACHER_B, "donut", {"class_id": CLASS_B}), RETIRED)
        self.assertFalse(self.db.collection("gameRooms").document(f"donut__{CLASS_B}").get().exists)
        with self.assertRaises(IdentityError) as raised:
            self.games.start_game(TEACHER_B, "donut", {"class_id": CLASS_B})
        self.assertEqual(str(raised.exception),
                         "이 게임은 마켓에서 설치해 쓰도록 바뀌었습니다. 마켓에서 설치한 뒤 방을 다시 열어 주세요.")
        self.assertEqual(self.error_of(self.games.set_builtin_in_library, TEACHER_B, "donut", True), RETIRED)
        self.assertEqual(self.error_of(self.market.item, TEACHER_B, "game", "builtin-donut")[0], 404)

    def test_the_other_four_are_untouched(self):
        self.retire("donut")
        for game_id in ("alley8", "pico", "edu-runner-3d", "eduworld-3d"):
            self.assertIn(game_id, self.listed_ids())
            self.assertIn(game_id, self.catalog_ids())
            self.assertIn(game_id, self.market_ids())
            self.start(TEACHER_B, CLASS_B, game_id)
            self.assertEqual(self.bridge._scope(TEACHER_B, game_id, CLASS_B)["status"], "running")
            self.assertEqual(self.bridge.issue(TEACHER_B, game_id, {"class_id": CLASS_B}, "c")["expires_in"], 60)

    def test_a_room_opened_before_is_refused_at_every_engine_check_but_can_be_closed(self):
        self.engine_room("donut")
        self.assertIn("donut", self.student_ids())
        self.retire("donut")
        self.assertEqual(self.ticket("donut"), RETIRED)
        self.assertEqual(self.ticket("donut", STUDENT), RETIRED)
        payload = self.session_for("donut")
        self.assertEqual(self.error_of(self.bridge.authorize, payload), RETIRED)
        self.assertEqual(self.error_of(self.bridge.lease, payload), RETIRED)
        self.assertEqual(self.error_of(self.bridge.exchange, {"token": "x" * 40}), (401, "ENGINE_ENTRY_INVALID"))
        # students no longer see it; the teacher still sees the open room so it can be closed
        self.assertNotIn("donut", self.student_ids())
        row = self.listed("donut")
        self.assertTrue(row["running"] and row["engine_retired"])
        self.assertNotIn("donut", self.catalog_ids())
        self.games.stop_game(TEACHER_B, "donut", {"class_id": CLASS_B})
        self.assertEqual(self.room_doc("donut")["status"], "stopped")
        self.assertNotIn("donut", self.listed_ids())

    def test_the_engine_check_reads_the_switch_once_per_cache_window(self):
        # The engine gateway authorizes every proxied request: the switch must not cost a read each time.
        self.engine_room("alley8")
        self.bridge.RETIRED_CACHE_SECONDS = 5.0
        reads = []
        with mock.patch("cloud.engine_bridge._load_builtin_config",
                        side_effect=lambda db: reads.append(1) or {"retired_engines": []}):
            with mock.patch("cloud.engine_bridge.time.monotonic", return_value=100.0):
                for _ in range(50):
                    self.assertEqual(self.bridge._scope(TEACHER_B, "alley8", CLASS_B)["status"], "running")
            self.assertEqual(len(reads), 1)
            with mock.patch("cloud.engine_bridge.time.monotonic", return_value=104.9):
                self.bridge._scope(TEACHER_B, "alley8", CLASS_B)
            self.assertEqual(len(reads), 1)
            with mock.patch("cloud.engine_bridge.time.monotonic", return_value=105.0):
                self.bridge._scope(TEACHER_B, "alley8", CLASS_B)
            self.assertEqual(len(reads), 2)
        # After the window a retired game is refused; a failed read is raised and nothing stale is served.
        with mock.patch("cloud.engine_bridge._load_builtin_config", return_value={"retired_engines": ["alley8"]}):
            with mock.patch("cloud.engine_bridge.time.monotonic", return_value=200.0):
                self.assertEqual(self.error_of(self.bridge._scope, TEACHER_B, "alley8", CLASS_B), RETIRED)
        with mock.patch("cloud.engine_bridge._load_builtin_config", side_effect=RuntimeError("firestore down")):
            with mock.patch("cloud.engine_bridge.time.monotonic", return_value=300.0):
                with self.assertRaises(RuntimeError):
                    self.bridge._scope(TEACHER_B, "alley8", CLASS_B)
        with mock.patch("cloud.engine_bridge._load_builtin_config", return_value={}):
            with mock.patch("cloud.engine_bridge.time.monotonic", return_value=300.5):
                self.assertEqual(self.bridge._scope(TEACHER_B, "alley8", CLASS_B)["status"], "running")

    def test_restoring_opens_the_engine_route_again(self):
        self.engine_room("donut")
        payload = self.session_for("donut")
        self.assertEqual(self.bridge.authorize(payload)["game_id"], "donut")
        self.retire("donut")
        self.assertEqual(self.error_of(self.bridge.authorize, payload), RETIRED)
        self.retire()  # emptied again
        self.assertEqual(self.bridge.authorize(payload)["game_id"], "donut")
        self.bridge.lease(payload)  # the transaction is a mock here; it only must not be refused as retired
        self.assertIn("donut", self.listed_ids())
        self.assertIn("donut", self.catalog_ids())
        self.assertIn("donut", self.market_ids())
        self.games.stop_game(TEACHER_B, "donut", {"class_id": CLASS_B})
        self.start(TEACHER_B, CLASS_B, "donut")

    def test_a_marketplace_install_with_a_tg_id_is_not_affected(self):
        self.retire(*ENGINE_IDS)
        self.db.collection("gameModules").document("tg-donut").set({
            "id": "tg-donut", "owner_id": TEACHER_B["id"], "status": "installed", "name": "마켓 도넛",
            "runtime_type": "static", "endpoints": {"student": "/index.html"}, "version": "1.0.0",
            "source_module_id": "tg-donut"})
        self.assertIn("tg-donut", self.listed_ids())
        for game_id in ENGINE_IDS:
            self.assertNotIn(game_id, self.listed_ids())
        started = self.start(TEACHER_B, CLASS_B, "tg-donut")
        self.assertEqual(started["status"], "running")
        self.assertEqual(self.room_doc("tg-donut")["status"], "running")
        self.assertIn("tg-donut", self.student_ids())

    def test_the_browser_builtins_and_the_owner_are_unaffected(self):
        self.set_owner()
        self.release_product("drawer-sort")
        before = self.listed("drawer-sort")["studentPath"]
        self.assertTrue(before)
        self.retire(*ENGINE_IDS, owner_id="t_cloud_1")
        self.assertEqual(self.listed("drawer-sort")["studentPath"], before)
        self.assertEqual(script.status(self.games)["owner_id"], "t_cloud_1")
        for game_id in gs.BUILTIN_PRODUCT_SOURCES:
            self.assertIn(game_id, self.catalog_ids())

    def test_one_read_of_the_switch_document_per_list_call(self):
        self.set_owner()
        self.retire("donut", owner_id="t_cloud_1")
        for call in (lambda: self.games.get_status(TEACHER_B, CLASS_B),
                     lambda: self.games.get_participation({**STUDENT, "class_id": CLASS_B})):
            with mock.patch.object(gs, "_load_builtin_config", wraps=gs._load_builtin_config) as loader:
                call()
            self.assertEqual(loader.call_count, 1)


class ScriptRetireTests(RetireBase):
    def retired(self):
        return (script.read_config(self.db) or {}).get("retired_engines")

    def test_ids_outside_the_five_are_refused(self):
        for bad in ("tg-donut", "drawer-sort", "", "DONUT", "donut2", None):
            self.assertEqual(script.set_engine_retired(self.games, bad, True), {"error": "invalid_engine_id"}, bad)
            self.assertEqual(script.set_engine_retired(self.games, bad, False), {"error": "invalid_engine_id"}, bad)
        self.assertIsNone(script.read_config(self.db))

    def test_retire_creates_the_document_keeps_other_fields_and_is_idempotent(self):
        first = script.set_engine_retired(self.games, "donut", True)
        self.assertEqual((first["previous"], first["new"], first["written"]), ([], ["donut"], True))
        self.assertEqual(script.read_config(self.db), {"retired_engines": ["donut"]})
        self.assertEqual(script.set_owner(self.games, "t_cloud_1")["written"], True)
        self.assertEqual(self.retired(), ["donut"])  # set-owner keeps the switch
        before = script.read_config(self.db)
        revision = self.db.revision
        again = script.set_engine_retired(self.games, "donut", True)
        self.assertEqual((again["written"], again["new"]), (False, ["donut"]))
        self.assertEqual(self.db.revision, revision)  # nothing written
        self.assertEqual(script.set_engine_retired(self.games, "pico", True)["new"], ["donut", "pico"])
        after = script.read_config(self.db)
        self.assertEqual(after["owner_id"], before["owner_id"])
        self.assertEqual(after["updated_at"], before["updated_at"])  # only retired_engines changed
        self.assertEqual(script.set_engine_retired(self.games, "donut", False)["new"], ["pico"])
        revision = self.db.revision
        self.assertFalse(script.set_engine_retired(self.games, "donut", False)["written"])
        self.assertEqual(self.db.revision, revision)
        self.assertEqual(script.set_engine_retired(self.games, "pico", False)["new"], [])
        self.assertEqual(script.read_config(self.db)["owner_id"], "t_cloud_1")

    def test_clear_owner_keeps_the_switch(self):
        script.set_owner(self.games, "t_cloud_1")
        script.set_engine_retired(self.games, "donut", True)
        cleared = script.clear_owner(self.games)
        self.assertEqual(cleared["new"], {"retired_engines": ["donut"]})
        self.assertEqual(script.read_config(self.db), {"retired_engines": ["donut"]})

    def test_status_shows_every_engine_game_and_writes_nothing(self):
        script.set_engine_retired(self.games, "pico", True)
        revision = self.db.revision
        report = script.status(self.games)
        self.assertEqual(self.db.revision, revision)
        self.assertEqual([row["game_id"] for row in report["engines"]], ENGINE_IDS)
        modes = {row["game_id"]: row["mode"] for row in report["engines"]}
        self.assertEqual(modes["pico"], script.ENGINE_RETIRED)
        self.assertEqual([modes[i] for i in ENGINE_IDS if i != "pico"], [script.ENGINE_RUNNING] * 4)
        text = script.format_status(report)
        self.assertIn("엔진으로 실행 중", text)
        self.assertIn("은퇴함(마켓에서 설치)", text)
        self.assertEqual(len(report["games"]), 6)

    def test_command_needs_the_project_confirm_and_warns_on_retire(self):
        from cloud import identity
        fake = mock.Mock(db=self.db)
        for argv in (["--retire-engine", "donut"], ["--restore-engine", "donut"],
                     ["--retire-engine", "donut", "--project-confirm", "other"]):
            with mock.patch.dict(os.environ, {"GCLOUD_PROJECT": "proj-a"}), \
                    mock.patch.object(identity, "IdentityService", side_effect=AssertionError("client built")):
                os.environ.pop("FIRESTORE_EMULATOR_HOST", None)
                self.assertEqual(script.main(argv), 2, argv)
        self.assertIsNone(script.read_config(self.db))
        with mock.patch.dict(os.environ, {"GCLOUD_PROJECT": "proj-a"}), \
                mock.patch.object(identity, "IdentityService"), mock.patch.object(gs, "GameService", return_value=fake), \
                mock.patch("cloud.config.Settings"):
            os.environ.pop("FIRESTORE_EMULATOR_HOST", None)
            with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                self.assertEqual(script.main(["--retire-engine", "donut", "--project-confirm", "proj-a"]), 0)
            self.assertIn("tg-donut", out.getvalue())
            self.assertIn("승인·배포되어 있는지 확인했습니까?", out.getvalue())
            self.assertEqual(self.retired(), ["donut"])
            with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                self.assertEqual(script.main(["--retire-engine", "donut", "--project-confirm", "proj-a"]), 0)
            self.assertIn("nothing written", out.getvalue())
            self.assertEqual(script.main(["--retire-engine", "tg-donut", "--project-confirm", "proj-a"]), 2)
            self.assertEqual(self.retired(), ["donut"])
            self.assertEqual(script.main(["--restore-engine", "donut", "--project-confirm", "proj-a"]), 0)
            self.assertEqual(self.retired(), [])
            with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
                self.assertEqual(script.main(["--status", "--json"]), 0)
            self.assertEqual(len(json.loads(out.getvalue())["engines"]), 5)


class ScreenFollowsServerTests(unittest.TestCase):
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def read(self, name):
        with open(os.path.join(self.ROOT, "cloud", "site", name), encoding="utf-8") as handle:
            return handle.read()

    def test_teacher_list_comes_from_the_server_and_a_retired_open_room_cannot_relaunch(self):
        console = self.read("cloud-games.js")
        self.assertIn("(status.games||[]).filter(game=>game.is_builtin||game.module_status==='installed')", console)
        self.assertIn("game.engine_retired", console)
        self.assertIn("!game.engine_retired)more.append(action('학급 방 다시 열기", console)
        # the id set only routes an open engine game to its launcher; no list is built from it
        self.assertNotIn("engines.forEach", console)

    def test_student_list_comes_from_participation(self):
        entry = self.read("game-entry.js")
        self.assertIn("api('games/participation')", entry)
        self.assertIn("game.id===id&&game.class_id===classId", entry)


if __name__ == "__main__":
    unittest.main()
