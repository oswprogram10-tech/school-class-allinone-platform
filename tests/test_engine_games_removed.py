"""GAME-V15: the five engine games (alley8, donut, pico, edu-runner-3d, eduworld-3d) are gone.

They are always retired: not built-in games, not in the marketplace built-in row, a new room is
refused with 409 ENGINE_GAME_RETIRED. A room left open in another class stays visible to the
teacher as a close-only card and closing it must work. In-memory Firestore doubles only.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_game_builtin_products import CLASS_B, STUDENT, TEACHER_B, BuiltinProductBase  # noqa: E402
from cloud import game_service as gs  # noqa: E402
from cloud.identity import IdentityError  # noqa: E402

RETIRED = (409, "ENGINE_GAME_RETIRED")
ENGINE_IDS = ["alley8", "donut", "pico", "edu-runner-3d", "eduworld-3d"]
CONFIG = (gs.BUILTIN_PRODUCT_CONFIG_COLLECTION, gs.BUILTIN_PRODUCT_CONFIG_DOC)


class RemovedBase(BuiltinProductBase):
    def old_engine_room(self, game_id, student=True):
        """A running room that was opened before V15 (start_game refuses new ones now)."""
        self.db.collection("gameRooms").document(f"{game_id}__{CLASS_B}").set({
            "game_id": game_id, "class_id": CLASS_B, "teacher_id": TEACHER_B["id"], "room_code": "1234",
            "run_id": "old-run", "status": "running", "state": {},
            "participants": {STUDENT["id"]: {"joined_at": "2026-11-20T00:00:00+00:00"}} if student else {},
            "runtime_snapshot": None, "created_at": "2026-11-17T00:00:00+00:00",
            "updated_at": "2026-11-17T00:00:00+00:00"})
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


class ConstantTests(unittest.TestCase):
    def test_the_five_are_a_constant_set_and_not_builtin_games(self):
        self.assertEqual(set(gs.REMOVED_ENGINE_GAME_IDS), set(ENGINE_IDS))
        self.assertEqual(set(gs.REMOVED_ENGINE_GAME_TITLES), set(ENGINE_IDS))
        for game_id in ENGINE_IDS:
            self.assertNotIn(game_id, gs.BUILTIN_GAMES)
            self.assertNotIn(game_id, gs.BUILTIN_MARKET_INFO)
        self.assertFalse(hasattr(gs, "retired_engine_ids"))
        self.assertFalse(hasattr(gs.GameService, "retired_engines"))


class RemovedGameTests(RemovedBase):
    def test_a_new_room_is_refused_even_when_the_old_switch_field_is_empty_or_missing(self):
        for config in (None, {}, {"retired_engines": []}, {"retired_engines": ["nope"]}):
            with self.subTest(config=config):
                self.clear_owner()
                if config is not None:
                    self.db.collection(CONFIG[0]).document(CONFIG[1]).set(config)
                    gs._clear_pointer_cache()
                for game_id in ENGINE_IDS:
                    self.assertEqual(
                        self.error_of(self.games.start_game, TEACHER_B, game_id, {"class_id": CLASS_B}), RETIRED)
                    self.assertFalse(self.db.collection("gameRooms").document(f"{game_id}__{CLASS_B}").get().exists)

    def test_the_message_and_the_library_and_market_paths(self):
        with self.assertRaises(IdentityError) as raised:
            self.games.start_game(TEACHER_B, "donut", {"class_id": CLASS_B})
        self.assertEqual(str(raised.exception),
                         "이 게임은 마켓에서 수업에 추가해 쓰도록 바뀌었습니다. 마켓에서 수업에 추가한 뒤 방을 다시 열어 주세요.")
        for present in (True, False):
            self.assertEqual(self.error_of(self.games.set_builtin_in_library, TEACHER_B, "donut", present),
                             (404, "BUILTIN_GAME_NOT_FOUND"))
        self.assertEqual(self.error_of(self.market.item, TEACHER_B, "game", "builtin-donut")[0], 404)
        for game_id in ENGINE_IDS:
            self.assertNotIn(game_id, self.listed_ids())
            self.assertNotIn(game_id, self.catalog_ids())
            self.assertNotIn(game_id, self.market_ids())

    def test_status_flags_the_engine_runtime_as_not_configured(self):
        status = self.games.get_status(TEACHER_B, CLASS_B)
        self.assertFalse(status["capabilities"]["bundled_engine"])
        self.assertTrue(all(row["engine_configured"] is False for row in status["games"]))

    def test_a_room_left_open_shows_as_a_close_only_card_and_can_be_closed(self):
        for game_id in ("alley8", "eduworld-3d"):
            self.old_engine_room(game_id)
            self.assertNotIn(game_id, self.student_ids())  # students no longer see it
            self.assertNotIn(game_id, self.catalog_ids())
            row = self.listed(game_id)
            self.assertEqual(row["title"], gs.REMOVED_ENGINE_GAME_TITLES[game_id])
            self.assertEqual(row["runtime_type"], "bundled-engine")
            self.assertTrue(row["running"] and row["engine_retired"] and row["is_builtin"])
            self.assertIsNone(row["studentPath"])
            self.assertIsNone(row["teacherPath"])
            self.games.stop_game(TEACHER_B, game_id, {"class_id": CLASS_B})  # no KeyError
            self.assertEqual(self.room_doc(game_id)["status"], "stopped")
            self.assertNotIn(game_id, self.listed_ids())

    def test_a_closed_old_room_and_another_class_are_not_listed(self):
        self.old_engine_room("pico")
        self.games.stop_game(TEACHER_B, "pico", {"class_id": CLASS_B})
        self.assertNotIn("pico", self.listed_ids())
        # without a class the global list never shows engine rooms
        self.old_engine_room("pico")
        self.assertNotIn("pico", [g["id"] for g in self.games.get_status(TEACHER_B)["games"]])

    def test_releasing_an_old_room_scope_works(self):
        self.old_engine_room("donut")
        self.assertEqual(self.games.release_game(TEACHER_B, "donut", {"class_id": CLASS_B})["released"], True)
        self.assertEqual(self.room_doc("donut")["status"], "stopped")

    def test_a_marketplace_install_with_a_tg_id_is_not_affected(self):
        self.db.collection("gameModules").document("tg-donut").set({
            "id": "tg-donut", "owner_id": TEACHER_B["id"], "status": "installed", "name": "마켓 도넛",
            "runtime_type": "static", "endpoints": {"student": "/index.html"}, "version": "1.0.0",
            "source_module_id": "tg-donut"})
        self.assertIn("tg-donut", self.listed_ids())
        started = self.start(TEACHER_B, CLASS_B, "tg-donut")
        self.assertEqual(started["status"], "running")
        self.assertIn("tg-donut", self.student_ids())

    def test_the_browser_builtins_are_unaffected(self):
        for game_id in gs.BUILTIN_PRODUCT_SOURCES:
            self.assertIn(game_id, self.catalog_ids())


if __name__ == "__main__":
    unittest.main()
