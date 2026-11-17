"""Built-in games served from their platform products (GAME-T4).

Two parts:
- Synthetic unit tests on the in-memory Firestore/Storage doubles used by the other game
  tests (always run, no emulator).
- Emulator tests through the real HTTP routes (skipped unless the demo emulators are on),
  with the product packages built inside the test; ``THINKGROW_GAME_PACKAGE`` adds one
  more run with a real package zip.
"""
import base64
import io
import json
import os
import sys
import unittest
import uuid
import zipfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_game_products import CLASS_B, REVIEWER, ProductTestBase  # noqa: F401
from test_game_sdk_bridge import SdkBridgeBase, sdk_zip
from test_marketplace import STUDENT, TEACHER_A, TEACHER_B
from cloud import game_service as gs
from cloud.game_service import GAME_PACKAGE_REVIEWER_ENV
from cloud.identity import IdentityError

try:
    from game_emulator_fixture import EMULATOR_REASON, EMULATOR_SETTINGS, GameEmulatorFixture
except ImportError:
    from tests.game_emulator_fixture import EMULATOR_REASON, EMULATOR_SETTINGS, GameEmulatorFixture

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import builtin_products as script  # noqa: E402

SOURCES = gs.BUILTIN_PRODUCT_SOURCES
COPY_PATHS = {game_id: gs.BUILTIN_GAMES[game_id]["student_path"] for game_id in SOURCES}
TEACHER_C = {"id": "t_normal", "role": "teacher", "name": "일반 교사"}


class BuiltinProductBase(SdkBridgeBase):
    """In-memory base: TEACHER_A publishes the platform products, TEACHER_B runs the class."""

    def set_owner(self, owner_id="t_cloud_1"):
        self.db.collection(gs.BUILTIN_PRODUCT_CONFIG_COLLECTION).document(
            gs.BUILTIN_PRODUCT_CONFIG_DOC).set({"owner_id": owner_id})
        gs._clear_pointer_cache()

    def clear_owner(self):
        self.db.collection(gs.BUILTIN_PRODUCT_CONFIG_COLLECTION).document(
            gs.BUILTIN_PRODUCT_CONFIG_DOC).delete()
        gs._clear_pointer_cache()

    def release_product(self, game_id, version="1.0.0", **kwargs):
        """Submit and approve one version of a built-in's package as TEACHER_A; returns the submission id."""
        sub_id, _ = self.submit_sdk(SOURCES[game_id], version, **kwargs)
        return sub_id

    def room_doc(self, game_id):
        return self.db.collection("gameRooms").document(f"{game_id}__{CLASS_B}").get().to_dict()

    def open(self, game_id):
        self.install_id = game_id  # the SdkBridgeBase helpers address the room through this
        self.start(TEACHER_B, CLASS_B, game_id)
        gs._clear_room_cache()
        return self.room_doc(game_id)

    def listed(self, game_id, class_id=CLASS_B):
        rows = {g["id"]: g for g in self.games.get_status(TEACHER_B, class_id)["games"]}
        return rows[game_id]

    def student_list_path(self, game_id):
        data = self.games.get_participation({**STUDENT, "class_id": CLASS_B})
        return [g["path"] for g in data["games"] if g["id"] == game_id][0]

    def grant_for(self, game_id, actor=STUDENT, class_id=CLASS_B):
        return self.games.issue_content_grant(actor, game_id, {"class_id": class_id} if class_id else {})

    def content(self, game_id, path):
        return self.serve(game_id, path)

    def code_of(self, call, *args):
        return self.error_of(call, *args)


class NoProductFallbackTests(BuiltinProductBase):
    """Nothing published: the six built-ins keep running from their copies exactly as before."""

    def assert_runs_from_copy(self, game_id):
        self.assertEqual(self.listed(game_id)["studentPath"], COPY_PATHS[game_id])
        started = self.start(TEACHER_B, CLASS_B, game_id)
        self.assertEqual((started["status"], started["studentPath"]), ("running", COPY_PATHS[game_id]))
        gs._clear_room_cache()
        self.assertNotIn("content_version", self.room_doc(game_id))
        self.assertEqual(self.student_list_path(game_id), COPY_PATHS[game_id])
        self.assertEqual(self.listed(game_id)["studentPath"], COPY_PATHS[game_id])
        self.assertEqual(self.error_of(self.games.issue_content_grant, STUDENT, game_id, {"class_id": CLASS_B}),
                         (400, "CONTENT_GRANT_UNSUPPORTED"))
        self.assertEqual(self.error_of(self.games.issue_content_grant, TEACHER_B, game_id, {}),
                         (400, "CONTENT_GRANT_UNSUPPORTED"))
        self.db.collection("gameRooms").document(f"{game_id}__{CLASS_B}").update(
            {f"participants.{STUDENT['id']}": {"name": STUDENT["name"], "run_id": self.room_doc(game_id)["run_id"]}})
        self.assertEqual(self.games.get_room_status(STUDENT, game_id, CLASS_B), {"status": "running"})
        info = self.games.get_play_session(STUDENT, game_id, CLASS_B)
        self.assertEqual((info["sdk_major"], info["permissions"], info["game_version"]), (None, [], None))
        self.stop(TEACHER_B, CLASS_B, game_id)

    def test_no_setting_document_runs_every_builtin_from_its_copy(self):
        self.assertEqual(sorted(SOURCES), sorted(
            ["drawer-sort", "shape-clippers", "edu-road", "colorful-lab", "fraction_blitz", "word_match"]))
        for game_id in SOURCES:
            with self.subTest(game_id):
                self.assertIsNone(gs._builtin_product_module(self.db, game_id))
                self.assert_runs_from_copy(game_id)

    def test_setting_without_a_product_or_without_an_approved_version_runs_the_copy(self):
        self.set_owner("t_cloud_1")  # configured, but nothing published
        for game_id in SOURCES:
            self.assertIsNone(gs._builtin_product_module(self.db, game_id), game_id)
        sub_id, _ = self.submit_sdk(SOURCES["drawer-sort"], "1.0.0")  # approved...
        self.revoke(sub_id)  # ...then revoked: no approved version left
        gs._clear_pointer_cache()
        for game_id in SOURCES:
            with self.subTest(game_id):
                self.assert_runs_from_copy(game_id)

    def test_pending_submission_is_not_a_product_version(self):
        self.set_owner("t_cloud_1")
        raw = sdk_zip(SOURCES["word_match"], "1.0.0")
        self.games.submit_game_package(TEACHER_A, {
            "privacy_confirmed": True, "rights_confirmed": True, "visibility": "public",
            "package_base64": base64.b64encode(raw).decode("ascii")})
        gs._clear_pointer_cache()
        self.assertIsNone(gs._builtin_product_module(self.db, "word_match"))
        self.assert_runs_from_copy("word_match")

    def test_blank_or_malformed_owner_is_treated_as_no_setting(self):
        self.release_product("drawer-sort")
        for value in ("", "   ", None, 5, ["t_cloud_1"]):
            self.db.collection(gs.BUILTIN_PRODUCT_CONFIG_COLLECTION).document(
                gs.BUILTIN_PRODUCT_CONFIG_DOC).set({"owner_id": value})
            gs._clear_pointer_cache()
            self.assertIsNone(gs._builtin_product_module(self.db, "drawer-sort"), repr(value))

    def test_other_builtins_never_use_products(self):
        self.set_owner("t_cloud_1")
        for game_id in ("alley8", "donut", "pico", "edu-runner-3d", "eduworld-3d", "question-quiz"):
            self.assertIsNone(gs._builtin_product_module(self.db, game_id))
            self.assertEqual(self.error_of(self.games.issue_content_grant, TEACHER_B, game_id, {}),
                             (400, "CONTENT_GRANT_UNSUPPORTED"))
        self.assertEqual(self.listed("alley8")["studentPath"], "/play/alley8/student/")

    def test_a_read_failure_is_raised_not_turned_into_the_copy(self):
        class Boom:
            def collection(self, name):
                raise RuntimeError("synthetic firestore outage")
        with self.assertRaises(RuntimeError):
            gs._builtin_product_module(Boom(), "drawer-sort")


class ProductFlowTests(BuiltinProductBase):
    def setUp(self):
        super().setUp()
        self.release_product("drawer-sort", "1.0.0")
        self.set_owner("t_cloud_1")

    def test_virtual_pointer_document(self):
        module = gs._builtin_product_module(self.db, "drawer-sort")
        self.assertEqual(module["storage_layout"], gs.PRODUCT_POINTER_LAYOUT)
        self.assertEqual(module["product_ref"], {
            "product_id": gs._product_id("t_cloud_1", "tg-drawer-sort"), "follow": "latest"})
        self.assertEqual((module["runtime_type"], module["status"], module["name"], module["builtin_product"]),
                         ("static", "installed", "서랍 정리", True))
        self.assertIsNone(gs._builtin_product_module(self.db, "shape-clippers"), "no product for the others")

    def test_list_path_room_pin_content_and_sdk_result(self):
        product_path = "/api/games/drawer-sort/content/index.html"
        self.assertEqual(self.listed("drawer-sort")["studentPath"], product_path)
        self.assertEqual(self.listed("shape-clippers")["studentPath"], COPY_PATHS["shape-clippers"])
        started = self.start(TEACHER_B, CLASS_B, "drawer-sort")
        self.assertEqual(started["studentPath"], product_path)
        gs._clear_room_cache()
        room = self.room_doc("drawer-sort")
        version = self.version_doc("tg-drawer-sort", "1.0.0")
        self.assertEqual(room["content_version"],
                         {"version_id": version["id"], "artifact_prefix": version["artifact_prefix"]})
        self.assertEqual(self.student_list_path("drawer-sort"), product_path)

        self.install_id = "drawer-sort"
        self.join()
        grant = self.grant_for("drawer-sort")
        self.assertTrue(grant["path"].startswith("/api/games/drawer-sort/content/g/"))
        self.assertIn("drawer-sort".replace("drawer-sort", "tg-drawer-sort"), self.content("drawer-sort", grant["path"]))
        stored = self.db.collection(gs.GAME_CONTENT_GRANTS).document(
            gs._grant_doc_id(grant["path"].split("/g/")[1].split("/")[0])).get().to_dict()
        self.assertEqual(stored["content_version"], room["content_version"])
        self.assertEqual(stored["run_id"], room["run_id"])

        session = self.games.get_play_session(STUDENT, "drawer-sort", CLASS_B)
        self.assertEqual((session["sdk_major"], session["permissions"], session["game_version"]),
                         (1, ["result", "progress", "save"], "1.0.0"))
        self.assertTrue(self.games.save_sdk_result(STUDENT, "drawer-sort", self.result_payload())["saved"])
        results = self.games.get_sdk_results(TEACHER_B, "drawer-sort", CLASS_B)["results"]
        self.assertEqual([(row["score"], row["max_score"], row["status"]) for row in results], [(3, 5, "finished")])
        stored_result = self.room_doc("drawer-sort")["participants"][STUDENT["id"]]["sdk_result"]
        self.assertEqual(stored_result["game_version"], "1.0.0")

    def test_teacher_preview_gets_a_ticket_without_a_room(self):
        grant = self.games.issue_content_grant(TEACHER_B, "drawer-sort", {})
        self.assertIn("tg-drawer-sort", self.content("drawer-sort", grant["path"]))
        self.db.collection("teacherGameLibrary").document(TEACHER_B["id"]).set({"builtin_ids": ["pico"]})
        self.assertEqual(self.error_of(self.games.issue_content_grant, TEACHER_B, "drawer-sort", {}),
                         (409, "BUILTIN_NOT_IN_LIBRARY"))

    def test_student_without_an_open_room_gets_the_room_errors(self):
        self.assertEqual(self.error_of(self.games.issue_content_grant, STUDENT, "drawer-sort", {"class_id": CLASS_B})[0],
                         404)

    def test_content_does_not_charge_a_teachers_download_quota(self):
        self.open("drawer-sort")
        self.join()
        grant = self.grant_for("drawer-sort")
        marker = "/api/games/drawer-sort/content/"
        with mock.patch.object(gs.GameService, "_record_game_download") as record:
            self.games.serve_module_content("drawer-sort", grant["path"][len(marker):])
        record.assert_not_called()

    def test_revoking_cuts_the_open_room_and_a_new_room_runs_the_copy(self):
        sub_id = self.db.collection("gameVersions").document(
            self.version_doc("tg-drawer-sort", "1.0.0")["id"]).get().to_dict()["submission_id"]
        self.open("drawer-sort")
        self.join()
        grant = self.grant_for("drawer-sort")
        self.assertIn("tg-drawer-sort", self.content("drawer-sort", grant["path"]))
        self.revoke(sub_id)
        self.assertEqual(self.error_of(self.content, "drawer-sort", grant["path"]), (403, "GAME_REVOKED"))
        self.assertEqual(self.error_of(self.games.get_play_session, STUDENT, "drawer-sort", CLASS_B),
                         (403, "GAME_REVOKED"))
        self.assertEqual(self.error_of(self.games.get_room_status, STUDENT, "drawer-sort", CLASS_B),
                         (403, "GAME_REVOKED"))
        self.assertEqual(self.error_of(self.games.save_sdk_result, STUDENT, "drawer-sort", self.result_payload()),
                         (403, "GAME_REVOKED"))
        self.assertEqual(self.error_of(self.games.issue_content_grant, STUDENT, "drawer-sort", {"class_id": CLASS_B}),
                         (403, "GAME_REVOKED"))
        self.stop(TEACHER_B, CLASS_B, "drawer-sort")
        gs._clear_room_cache()
        started = self.start(TEACHER_B, CLASS_B, "drawer-sort")
        self.assertEqual(started["studentPath"], COPY_PATHS["drawer-sort"])
        gs._clear_room_cache()
        self.assertNotIn("content_version", self.room_doc("drawer-sort"))
        self.assertEqual(self.student_list_path("drawer-sort"), COPY_PATHS["drawer-sort"])
        self.assertEqual(self.error_of(self.games.issue_content_grant, STUDENT, "drawer-sort", {"class_id": CLASS_B}),
                         (400, "CONTENT_GRANT_UNSUPPORTED"))

    def test_a_newer_approved_version_is_used_by_new_rooms_only(self):
        room = self.open("drawer-sort")
        self.join()
        old_grant = self.grant_for("drawer-sort")
        self.release_product("drawer-sort", "1.1.0")
        gs._clear_pointer_cache()
        self.assertIn("1.0.0", self.content("drawer-sort", old_grant["path"]))
        self.assertEqual(self.room_doc("drawer-sort")["content_version"], room["content_version"])
        self.stop(TEACHER_B, CLASS_B, "drawer-sort")
        gs._clear_room_cache()
        room = self.open("drawer-sort")
        self.assertEqual(room["content_version"]["version_id"], self.version_doc("tg-drawer-sort", "1.1.0")["id"])

    def test_another_teachers_product_with_the_same_source_id_is_not_used(self):
        raw = sdk_zip("tg-shape-clippers", "1.0.0")
        sub = self.games.submit_game_package(TEACHER_B, {
            "privacy_confirmed": True, "rights_confirmed": True, "visibility": "public",
            "package_base64": base64.b64encode(raw).decode("ascii")})
        self.approve(sub["id"])
        gs._clear_pointer_cache()
        self.assertTrue(self.db.collection(gs.GAME_PRODUCTS).document(
            gs._product_id("t_cloud_2", "tg-shape-clippers")).get().exists)
        self.assertIsNone(gs._builtin_product_module(self.db, "shape-clippers"))
        self.assertEqual(self.listed("shape-clippers")["studentPath"], COPY_PATHS["shape-clippers"])
        # pointing the setting at that teacher is what would switch it, and only for that teacher's product
        self.set_owner("t_cloud_2")
        self.assertIsNotNone(gs._builtin_product_module(self.db, "shape-clippers"))
        self.assertIsNone(gs._builtin_product_module(self.db, "drawer-sort"))

    def test_clearing_the_setting_keeps_an_open_room_on_its_version(self):
        room = self.open("drawer-sort")
        self.join()
        self.clear_owner()
        self.assertEqual(self.student_list_path("drawer-sort"), "/api/games/drawer-sort/content/index.html")
        grant = self.grant_for("drawer-sort")
        self.assertIn("tg-drawer-sort", self.content("drawer-sort", grant["path"]))
        self.assertEqual(self.games.get_play_session(STUDENT, "drawer-sort", CLASS_B)["sdk_major"], 1)
        self.assertEqual(self.room_doc("drawer-sort")["content_version"], room["content_version"])
        self.stop(TEACHER_B, CLASS_B, "drawer-sort")
        gs._clear_room_cache()
        self.assertEqual(self.start(TEACHER_B, CLASS_B, "drawer-sort")["studentPath"], COPY_PATHS["drawer-sort"])
        gs._clear_room_cache()
        self.assertNotIn("content_version", self.room_doc("drawer-sort"))
        self.assertEqual(self.student_list_path("drawer-sort"), COPY_PATHS["drawer-sort"])

    def test_a_room_opened_from_the_copy_stays_on_the_copy_when_a_product_appears(self):
        self.clear_owner()
        self.start(TEACHER_B, CLASS_B, "drawer-sort")
        gs._clear_room_cache()
        self.set_owner("t_cloud_1")
        self.assertEqual(self.student_list_path("drawer-sort"), COPY_PATHS["drawer-sort"])
        self.assertEqual(self.listed("drawer-sort")["studentPath"], COPY_PATHS["drawer-sort"])
        self.assertEqual(self.error_of(self.games.issue_content_grant, STUDENT, "drawer-sort", {"class_id": CLASS_B}),
                         (400, "CONTENT_GRANT_UNSUPPORTED"))
        self.assertIsNone(self.games.get_play_session.__self__._sdk_info("drawer-sort", self.room_doc("drawer-sort"))["sdk_major"])

    def test_a_grant_without_a_pinned_version_or_for_other_builtins_serves_nothing(self):
        self.open("drawer-sort")
        self.join()
        grant = self.grant_for("drawer-sort")
        token = grant["path"].split("/g/")[1].split("/")[0]
        ref = self.db.collection(gs.GAME_CONTENT_GRANTS).document(gs._grant_doc_id(token))
        data = ref.get().to_dict()
        data.pop("content_version")
        ref.set(data)
        marker = "/api/games/drawer-sort/content/"
        with self.assertRaises(IdentityError) as raised:
            self.games.serve_module_content("drawer-sort", grant["path"][len(marker):], record_download=False)
        self.assertEqual(raised.exception.code, "MODULE_NOT_FOUND")
        other = dict(data, module_id="pico", role="teacher", class_id=None, content_version={"version_id": "x", "artifact_prefix": "y/"})
        ref.set(other)
        with self.assertRaises(IdentityError) as raised:
            self.games.serve_module_content("pico", f"g/{token}/index.html", record_download=False)
        self.assertEqual(raised.exception.code, "MODULE_NOT_FOUND")

    def test_rejoining_a_minigame_run_keeps_the_sdk_record(self):
        self.release_product("fraction_blitz", "1.0.0")
        self.open("fraction_blitz")
        self.join()
        self.assertEqual(self.student_list_path("fraction_blitz"), "/api/games/fraction_blitz/content/index.html")
        self.games.save_sdk_result(STUDENT, "fraction_blitz", self.result_payload())
        code = self.room_doc("fraction_blitz")["room_code"]
        with mock.patch.object(gs, "check_rate_limit"):
            self.games.join_room(STUDENT, "fraction_blitz", {"class_id": CLASS_B, "room_code": code})
        self.assertIn("sdk_result", self.room_doc("fraction_blitz")["participants"][STUDENT["id"]])
        self.assertEqual(self.error_of(self.games.save_sdk_result, STUDENT, "fraction_blitz", self.result_payload(score=0)),
                         (409, "ALREADY_SUBMITTED"))


class ClassIdQueryTests(unittest.TestCase):
    """The old cookie SDK's class_id query is added to the copy paths only."""

    def read(self, name):
        with open(os.path.join(ROOT, "cloud", "site", name), encoding="utf-8") as handle:
            return handle.read()

    def test_entry_and_shell_add_class_id_only_for_games_copies(self):
        entry = self.read("game-entry.js")
        play = self.read("game-play.js")
        self.assertIn("(id==='fraction_blitz'||id==='word_match')&&path.startsWith('/games/')", entry)
        self.assertIn("(target.game_id==='fraction_blitz'||target.game_id==='word_match')&&target.path.startsWith('/games/')", play)
        self.assertNotIn("if(id==='fraction_blitz'||id==='word_match')", entry)
        self.assertNotIn("if(target.game_id==='fraction_blitz'||target.game_id==='word_match')", play)

    def test_node_check_of_the_path_rule(self):
        import shutil
        import subprocess
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        code = (
            "const f=(id,path)=>(id==='fraction_blitz'||id==='word_match')&&path.startsWith('/games/');"
            "console.log(JSON.stringify([f('fraction_blitz','/games/fraction_blitz/index.html'),"
            "f('word_match','/api/games/word_match/content/g/tok/index.html'),"
            "f('drawer-sort','/games/x/index.html')]))")
        out = subprocess.run([node, "-e", code], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [True, False, False])


class ScriptTests(BuiltinProductBase):
    def test_status_before_and_after_a_publisher_is_set(self):
        report = script.status(self.games)
        self.assertIsNone(report["owner_id"])
        self.assertEqual([row["mode"] for row in report["games"]], [script.USES_COPY] * 6)
        self.assertEqual([row["game_id"] for row in report["games"]], list(SOURCES))
        self.release_product("drawer-sort", "1.0.0", permissions=("result",))
        self.release_product("word_match", "1.2.0")
        self.assertEqual(script.set_owner(self.games, "t_cloud_1")["written"], True)
        report = script.status(self.games)
        rows = {row["game_id"]: row for row in report["games"]}
        self.assertEqual(report["owner_id"], "t_cloud_1")
        self.assertEqual((rows["drawer-sort"]["mode"], rows["drawer-sort"]["latest_version"],
                          rows["drawer-sort"]["sdk_major"], rows["drawer-sort"]["sdk_permissions"],
                          rows["drawer-sort"]["product_id"]),
                         (script.USES_PRODUCT, "1.0.0", 1, ["result"], gs._product_id("t_cloud_1", "tg-drawer-sort")))
        self.assertEqual(rows["word_match"]["latest_version"], "1.2.0")
        self.assertEqual(rows["edu-road"]["mode"], script.USES_COPY)
        text = script.format_status(report)
        self.assertIn("t_cloud_1", text)
        self.assertIn(script.USES_PRODUCT, text)

    def test_status_writes_nothing(self):
        before = self.db.revision
        script.status(self.games)
        self.assertEqual(self.db.revision, before)

    def test_set_owner_rejects_non_teachers_and_bad_ids(self):
        self.db.collection("students").document("s_cloud_1").set({"id": "s_cloud_1"})
        for bad, code in (("s_cloud_1", "teacher_not_found"), ("nobody", "teacher_not_found"),
                          ("bad id!", "invalid_teacher_id"), ("", "invalid_teacher_id"), (None, "invalid_teacher_id")):
            self.assertEqual(script.set_owner(self.games, bad), {"error": code}, bad)
        self.db.collection("teachers").document("t_gone").set({"id": "t_gone", "uid": "u", "active": False})
        self.db.collection("teachers").document("t_nologin").set({"id": "t_nologin", "active": True})
        self.assertEqual(script.set_owner(self.games, "t_gone"), {"error": "teacher_inactive"})
        self.assertEqual(script.set_owner(self.games, "t_nologin"), {"error": "teacher_has_no_login"})
        self.assertIsNone(script.read_config(self.db))

    def test_set_owner_reports_previous_and_new_and_clear_restores_the_copy(self):
        self.release_product("drawer-sort")
        first = script.set_owner(self.games, "t_cloud_1")
        self.assertIsNone(first["previous"])
        second = script.set_owner(self.games, "t_cloud_2")
        self.assertEqual(second["previous"]["owner_id"], "t_cloud_1")
        self.assertEqual(script.read_config(self.db)["owner_id"], "t_cloud_2")
        self.assertEqual(set(script.read_config(self.db)), {"owner_id", "updated_at", "updated_by"})
        script.set_owner(self.games, "t_cloud_1")
        self.assertEqual(self.listed("drawer-sort")["studentPath"], "/api/games/drawer-sort/content/index.html")
        cleared = script.clear_owner(self.games)
        self.assertEqual((cleared["previous"]["owner_id"], cleared["new"]), ("t_cloud_1", None))
        self.assertIsNone(script.read_config(self.db))
        self.assertEqual(self.listed("drawer-sort")["studentPath"], COPY_PATHS["drawer-sort"])
        self.assertFalse(script.clear_owner(self.games)["written"])

    def test_writing_to_a_real_project_needs_a_matching_project_confirm(self):
        from cloud import identity
        for argv in (["--set-owner", "t1"], ["--set-owner", "t1", "--project-confirm", "proj-b"],
                     ["--clear-owner"], ["--clear-owner", "--project-confirm", "proj-b"]):
            with mock.patch.dict(os.environ, {"GCLOUD_PROJECT": "proj-a"}), \
                    mock.patch.object(identity, "IdentityService",
                                      side_effect=AssertionError("client built")) as built, \
                    mock.patch.object(script, "set_owner") as setter, mock.patch.object(script, "clear_owner") as clearer:
                os.environ.pop("FIRESTORE_EMULATOR_HOST", None)
                self.assertEqual(script.main(argv), 2, argv)
                built.assert_not_called()
                setter.assert_not_called()
                clearer.assert_not_called()

    def test_status_and_confirmed_writes_go_through_and_a_bad_teacher_exits_2(self):
        from cloud import identity
        fake = mock.Mock(db=self.db)
        with mock.patch.dict(os.environ, {"GCLOUD_PROJECT": "proj-a"}), \
                mock.patch.object(identity, "IdentityService"), mock.patch.object(gs, "GameService", return_value=fake), \
                mock.patch("cloud.config.Settings"):
            os.environ.pop("FIRESTORE_EMULATOR_HOST", None)
            self.assertEqual(script.main(["--status"]), 0)
            self.assertEqual(script.main(["--status", "--json"]), 0)
            self.assertEqual(script.main(["--set-owner", "t_cloud_1", "--project-confirm", "proj-a"]), 0)
            self.assertEqual(script.read_config(self.db)["owner_id"], "t_cloud_1")
            self.assertEqual(script.main(["--set-owner", "s_cloud_1", "--project-confirm", "proj-a"]), 2)
            self.assertEqual(script.read_config(self.db)["owner_id"], "t_cloud_1")
            self.assertEqual(script.main(["--clear-owner", "--project-confirm", "proj-a"]), 0)
            self.assertIsNone(script.read_config(self.db))

    def test_refuses_to_run_without_an_explicit_target(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            for name in ("FIRESTORE_EMULATOR_HOST", "GCLOUD_PROJECT"):
                os.environ.pop(name, None)
            self.assertEqual(script.main(["--status"]), 2)


# ---------------------------------------------------------------------- emulator
def _product_zip(source_id, version="1.0.0", body="제품 기본 게임"):
    manifest = {
        "id": source_id, "name": "기본 게임 제품", "version": version, "entry": "index.html",
        "author": "합성 플랫폼", "description": "기본 게임 제품 시험", "category": "예제",
        "schema_version": "1.0",
        "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
        "endpoints": {"student": "/index.html", "teacher": None}, "transports": ["http"],
        "storage": {"persists_data": False, "backup_supported": False},
        "sdk": "1", "permissions": ["result", "progress"],
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False))
        archive.writestr("index.html", f"<!doctype html><h1>{body}</h1>")
    return buffer.getvalue()


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class BuiltinProductEmulatorTests(GameEmulatorFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        gs._clear_room_cache()
        gs._clear_pointer_cache()
        self.addCleanup(gs._clear_room_cache)
        self.addCleanup(gs._clear_pointer_cache)
        self.products = []
        self.submissions = []
        self.addCleanup(self._cleanup_builtin)

    def _admin(self):
        from cloud.identity import IdentityService
        return IdentityService(self.settings)

    def _cleanup_builtin(self):
        admin = self._admin()
        try:
            admin.db.collection(gs.BUILTIN_PRODUCT_CONFIG_COLLECTION).document(gs.BUILTIN_PRODUCT_CONFIG_DOC).delete()
        except Exception:
            pass
        for submission_id in self.submissions:
            try:
                admin.db.collection("gameSubmissions").document(submission_id).delete()
            except Exception:
                pass
        for product_id in self.products:
            try:
                for version in admin.db.collection("gameVersions").where("product_id", "==", product_id).stream():
                    version.reference.delete()
                admin.db.collection("gameProducts").document(product_id).delete()
                for blob in list(self._bucket().list_blobs(prefix=f"game-artifacts/{product_id}/")):
                    blob.delete()
            except Exception:
                pass
        for game_id in SOURCES:
            for class_id in self.classes:
                for collection in ("gameRooms", "gameScopes"):
                    try:
                        admin.db.collection(collection).document(f"{game_id}__{class_id}").delete()
                    except Exception:
                        pass

    def _set_owner(self, teacher_id):
        from cloud.identity import IdentityService
        service = gs.GameService(IdentityService(self.settings))
        result = script.set_owner(service, teacher_id)
        self.assertTrue(result.get("written"), result)

    def _publish(self, owner, reviewer_uid, game_id, raw):
        status, submitted, _ = self.call("/api/games/submissions", "POST", {
            "package_base64": base64.b64encode(raw).decode("ascii"),
            "privacy_confirmed": True, "rights_confirmed": True, "visibility": "private"},
            cookie=owner["cookie"])
        self.assertEqual(status, 200, submitted)
        self.submissions.append(submitted["id"])
        self.products.append(gs._product_id(owner["id"], SOURCES[game_id]))
        return submitted["id"]

    def _approve(self, reviewer, submission_id):
        status, approved, _ = self.call(f"/api/games/submissions/{submission_id}/approve", "POST", {},
                                        cookie=reviewer["cookie"])
        self.assertEqual(status, 200, approved)
        if approved.get("marketplace_share_id"):
            self.shares.append(approved["marketplace_share_id"])

    def _reviewer_uid(self, teacher):
        profile = self._admin().db.collection("teachers").document(teacher["id"]).get()
        return (profile.to_dict() or {}).get("uid")

    def _run_flow(self, game_id, raw, expect_text):
        publisher = self.register_teacher("builtin-pub")
        reviewer = self.register_teacher("builtin-rev")
        classroom_teacher = self.register_teacher("builtin-class")
        room = self.create_class(classroom_teacher)
        student = self.create_student(classroom_teacher, room["id"], name="합성 학생 기본")
        env = {GAME_PACKAGE_REVIEWER_ENV: self._reviewer_uid(reviewer), "THINKGROW_GAME_SCAN_MODE": "off"}
        self.rooms.append(f"{game_id}__{room['id']}")
        self.scopes.append(f"{game_id}__{room['id']}")
        with mock.patch.dict(os.environ, env):
            status, added, _ = self.call(f"/api/games/{game_id}/library-add", "POST", {},
                                         cookie=classroom_teacher["cookie"])
            self.assertEqual(status, 200, added)
            # No setting yet: the copy path and no admission ticket.
            status, listing, _ = self.call(f"/api/games/status?class_id={room['id']}", cookie=classroom_teacher["cookie"])
            self.assertEqual(status, 200, listing)
            row = [g for g in listing["games"] if g["id"] == game_id][0]
            self.assertEqual(row["studentPath"], COPY_PATHS[game_id])
            status, started, _ = self.call(f"/api/games/{game_id}/start", "POST", {"class_id": room["id"]},
                                           cookie=classroom_teacher["cookie"])
            self.assertEqual((status, started["studentPath"]), (200, COPY_PATHS[game_id]), started)
            status, denied, _ = self.call(f"/api/games/{game_id}/content-grant", "POST", {"class_id": room["id"]},
                                          cookie=student["cookie"])
            self.assertEqual((status, denied.get("code")), (400, "CONTENT_GRANT_UNSUPPORTED"))
            self.call(f"/api/games/{game_id}/stop", "POST", {"class_id": room["id"]}, cookie=classroom_teacher["cookie"])
            gs._clear_room_cache()

            # Publish the product, set the publisher, open a new room.
            submission_id = self._publish(publisher, "", game_id, raw)
            self._approve(reviewer, submission_id)
            self._set_owner(publisher["id"])
            status, started, _ = self.call(f"/api/games/{game_id}/start", "POST", {"class_id": room["id"]},
                                           cookie=classroom_teacher["cookie"])
            self.assertEqual(status, 200, started)
            self.assertEqual(started["studentPath"], f"/api/games/{game_id}/content/index.html")
            gs._clear_room_cache()
            status, joined, _ = self.call(f"/api/games/{game_id}/join", "POST", {
                "class_id": room["id"], "room_code": started["room_code"]}, cookie=student["cookie"])
            self.assertEqual(status, 200, joined)
            status, grant, _ = self.call(f"/api/games/{game_id}/content-grant", "POST", {"class_id": room["id"]},
                                         cookie=student["cookie"])
            self.assertEqual(status, 200, grant)
            status, body, headers = self.call(grant["path"])
            self.assertEqual(status, 200)
            self.assertIn(expect_text.encode("utf-8"), body)
            csp = headers.get("Content-Security-Policy", "")
            self.assertIn("sandbox", csp)
            self.assertIn("connect-src 'none'", csp)

            status, session, _ = self.call(f"/api/games/{game_id}/play-session?class_id={room['id']}",
                                           cookie=student["cookie"])
            self.assertEqual((status, session["sdk_major"]), (200, 1), session)
            status, saved, _ = self.call(f"/api/games/{game_id}/sdk-result", "POST", {
                "class_id": room["id"], "run_id": session["run_id"], "score": 4, "max_score": 5,
                "correct": 4, "total": 5, "duration_ms": 9000}, cookie=student["cookie"])
            self.assertEqual((status, saved.get("saved")), (200, True), saved)
            status, results, _ = self.call(f"/api/games/{game_id}/sdk-results?class_id={room['id']}",
                                           cookie=classroom_teacher["cookie"])
            self.assertEqual(status, 200, results)
            self.assertEqual([(r["score"], r["status"]) for r in results["results"]], [(4, "finished")])

            # Revoking cuts the open room; the next room falls back to the copy.
            status, revoked, _ = self.call(f"/api/games/submissions/{submission_id}/revoke", "POST",
                                           {"reason": "합성 철회"}, cookie=reviewer["cookie"])
            self.assertEqual(status, 200, revoked)
            status, body, _ = self.call(grant["path"])
            self.assertEqual((status, body.get("code")), (403, "GAME_REVOKED"))
            status, body, _ = self.call(f"/api/games/{game_id}/play-session?class_id={room['id']}",
                                        cookie=student["cookie"])
            self.assertEqual((status, body.get("code")), (403, "GAME_REVOKED"))
            self.call(f"/api/games/{game_id}/stop", "POST", {"class_id": room["id"]}, cookie=classroom_teacher["cookie"])
            gs._clear_room_cache()
            status, started, _ = self.call(f"/api/games/{game_id}/start", "POST", {"class_id": room["id"]},
                                           cookie=classroom_teacher["cookie"])
            self.assertEqual((status, started["studentPath"]), (200, COPY_PATHS[game_id]), started)

    def test_drawer_sort_product_flow_with_a_synthetic_package(self):
        self._run_flow("drawer-sort", _product_zip("tg-drawer-sort", body="서랍 제품 첫 판"), "서랍 제품 첫 판")

    def test_fraction_blitz_product_flow_with_a_synthetic_package(self):
        self._run_flow("fraction_blitz", _product_zip("tg-fraction-blitz", body="분수 제품 첫 판"), "분수 제품 첫 판")

    @unittest.skipUnless(os.environ.get("THINKGROW_GAME_PACKAGE"), "THINKGROW_GAME_PACKAGE is not set")
    def test_flow_with_the_real_package_zip(self):
        path = os.environ["THINKGROW_GAME_PACKAGE"]
        with open(path, "rb") as handle:
            raw = handle.read()
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
        game_id = next((game for game, source in SOURCES.items() if source == manifest.get("id")), None)
        if game_id is None:
            self.skipTest("the package is not one of the six built-in products")
        self._run_flow(game_id, raw, "<")


if __name__ == "__main__":
    unittest.main()
