"""SDK bridge of the student game shell (GAME-S2R): manifest SDK fields, play-session,
sdk-progress, sdk-result and sdk-results on the room document.

Synthetic unit tests on the in-memory Firestore double (always run), plus emulator tests
through the real HTTP routes (skipped unless the demo emulators are on).
"""
import base64
import copy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_firebase_learning_extensions import MockCollectionReference
from test_game_products import CLASS_B, REVIEWER, ProductTestBase
from test_marketplace import STUDENT, TEACHER_A, TEACHER_B
from cloud import game_service as gs
from cloud.identity import IdentityError

try:
    from game_emulator_fixture import (
        EMULATOR_REASON, EMULATOR_SETTINGS, TEST_KEY_ID, TEST_SEED, GameEmulatorFixture,
    )
except ImportError:
    from tests.game_emulator_fixture import (
        EMULATOR_REASON, EMULATOR_SETTINGS, TEST_KEY_ID, TEST_SEED, GameEmulatorFixture,
    )
try:
    from game_service_patch import patch_game_global
except ImportError:
    from tests.game_service_patch import patch_game_global
try:
    from game_signing import create_package_signature
except ImportError:
    from tests.game_signing import create_package_signature

ROOT = Path(__file__).resolve().parents[1]

OTHER_STUDENT = {"id": "s_other", "role": "student", "name": "다른 학생"}
T0 = datetime(2026, 11, 17, 9, 0, 0, tzinfo=timezone.utc)


def sdk_manifest(module_id, version="1.0.0", sdk="1", permissions=("result", "progress", "save"), bare=False):
    """bare=True is the shape of the games repository example (no runtime block); the app's
    submission path still needs runtime.type "static", so bare manifests only go through inspection."""
    manifest = {"id": module_id, "name": "SDK 시험 게임", "version": version, "entry": "index.html",
                "author": "합성 제작자", "description": "SDK 시험용", "category": "예제"}
    if not bare:
        manifest.update({"schema_version": "1.0",
                         "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
                         "endpoints": {"student": "/index.html", "teacher": None}, "transports": ["http"],
                         "storage": {"persists_data": False, "backup_supported": False}})
    if sdk is not None:
        manifest["sdk"] = sdk
    if permissions is not None:
        manifest["permissions"] = list(permissions)
    return manifest


def sdk_zip(module_id, version="1.0.0", **kwargs):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(sdk_manifest(module_id, version, **kwargs), ensure_ascii=False))
        zf.writestr("index.html", f"<!doctype html><h1>{module_id} {version}</h1>")
    return buf.getvalue()


def dotted_update(self, doc_id, data):
    """Firestore update() semantics for dotted field paths (the shared double stores them flat)."""
    doc = self._docs.setdefault(doc_id, {})
    for key, value in copy.deepcopy(data).items():
        parts = key.split(".")
        node = doc
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = value
    self.db.revision += 1


class SdkBridgeBase(ProductTestBase):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(MockCollectionReference, "_update_data", dotted_update)
        patch.start()
        self.addCleanup(patch.stop)
        self.clock = {"now": T0}
        clock = patch_game_global("_sdk_utcnow", lambda: self.clock["now"])
        clock.start()
        self.addCleanup(clock.stop)
        self.db.collection("classMemberships").document(f"{CLASS_B}__s_other").set({"active": True})

    def submit_sdk(self, module_id, version="1.0.0", **kwargs):
        raw = sdk_zip(module_id, version, **kwargs)
        sub = self.games.submit_game_package(TEACHER_A, {
            "privacy_confirmed": True, "rights_confirmed": True, "visibility": "public",
            "package_base64": base64.b64encode(raw).decode("ascii")})
        approved = self.approve(sub["id"])
        return sub["id"], approved["marketplace_share_id"]

    def open_room(self, module_id="mod-sdk", **kwargs):
        sub_id, share_id = self.submit_sdk(module_id, **kwargs)
        self.install_id = self.install_share(TEACHER_B, share_id)["install_id"]
        self.sub_id = sub_id
        self.start(TEACHER_B, CLASS_B, self.install_id)
        return self.install_id

    def room_ref(self):
        return self.db.collection("gameRooms").document(f"{self.install_id}__{CLASS_B}")

    def run_id(self):
        return self.room_ref().get().to_dict()["run_id"]

    def join(self, student=STUDENT, run_id=None):
        self.room_ref().update({f"participants.{student['id']}": {
            "name": student["name"], "run_id": run_id or self.run_id()}})

    def result_payload(self, **overrides):
        payload = {"class_id": CLASS_B, "run_id": self.run_id(), "score": 3, "max_score": 5,
                   "correct": 3, "total": 5, "duration_ms": 12000}
        payload.update(overrides)
        return payload

    def progress_payload(self, **overrides):
        payload = {"class_id": CLASS_B, "run_id": self.run_id(), "value": 0.4, "stage": "문제 2"}
        payload.update(overrides)
        return payload

    def error_of(self, call, *args):
        with self.assertRaises(IdentityError) as raised:
            call(*args)
        return raised.exception.status, raised.exception.code


class ManifestFieldTests(SdkBridgeBase):
    def test_sdk_example_manifest_passes_inspection_and_reaches_the_version_doc(self):
        report = self.games.inspect_package(sdk_zip("mod-insp", bare=True))
        self.assertTrue(report["valid"], report["reasons"])
        self.assertEqual(gs.GameService._manifest_runtime_fields(report["manifest"])["sdk_major"], 1)
        sub_id, _ = self.submit_sdk("mod-insp")
        version = self.version_doc("mod-insp", "1.0.0")
        self.assertEqual(version["sdk_major"], 1)
        self.assertEqual(version["sdk_permissions"], ["result", "progress", "save"])

    def test_manifest_field_parsing(self):
        fields = gs.GameService._manifest_runtime_fields
        self.assertEqual(fields({"sdk": "1"})["sdk_major"], 1)
        self.assertEqual(fields({"sdk": 2})["sdk_major"], 2)
        self.assertEqual(fields({"sdk": "999"})["sdk_major"], 999)
        for bad in ("0", "1000", "01", "1.0", "", " 1", True, False, 1.5, None, [], {}, "abc", 0, -1):
            self.assertIsNone(fields({"sdk": bad})["sdk_major"], repr(bad))
        self.assertIsNone(fields({})["sdk_major"])
        self.assertEqual(fields({"permissions": ["progress", "result", "progress", "save", "evil", 5]})["sdk_permissions"],
                         ["progress", "result", "save"])
        self.assertEqual(fields({"permissions": {"scope_required": True, "allowed_roles": ["student"]}})["sdk_permissions"], [])
        self.assertEqual(fields({})["sdk_permissions"], [])

    def test_object_permissions_keep_working_and_a_list_does_not_break_share_permissions(self):
        fields = gs.GameService._manifest_runtime_fields
        self.assertEqual(fields({"permissions": {"scope_required": True, "allowed_roles": ["student", "x"]}})["permissions"],
                         {"scope_required": True, "allowed_roles": ["student"]})
        self.assertEqual(fields({"permissions": ["result"]})["permissions"],
                         {"scope_required": False, "allowed_roles": []})
        self.assertEqual(gs._share_permissions({"permissions": ["result", "progress"]}),
                         {"scope_required": False, "allowed_roles": []})

    def test_status_lists_sdk_major_for_games_and_none_for_built_ins(self):
        self.open_room()
        listed = {g["id"]: g for g in self.games.get_status(TEACHER_B)["games"]}
        self.assertEqual(listed[self.install_id]["sdk_major"], 1)
        for game in self.games.get_status(TEACHER_B)["games"]:
            if game["is_builtin"]:
                self.assertIsNone(game["sdk_major"])


class PlaySessionTests(SdkBridgeBase):
    def test_teacher_is_refused(self):
        self.open_room()
        self.assertEqual(self.error_of(self.games.get_play_session, TEACHER_B, self.install_id, CLASS_B),
                         (403, "STUDENT_ONLY"))

    def test_closed_room_and_unjoined_or_old_run_students_are_refused(self):
        self.open_room()
        self.join()
        self.assertEqual(self.error_of(self.games.get_play_session, OTHER_STUDENT, self.install_id, CLASS_B),
                         (403, "ROOM_NOT_JOINED"))
        self.join(OTHER_STUDENT, run_id="an-older-run")
        self.assertEqual(self.error_of(self.games.get_play_session, OTHER_STUDENT, self.install_id, CLASS_B),
                         (403, "ROOM_NOT_JOINED"))
        self.assertEqual(self.games.get_play_session(STUDENT, self.install_id, CLASS_B)["run_id"], self.run_id())
        self.stop(TEACHER_B, CLASS_B, self.install_id)
        self.assertEqual(self.error_of(self.games.get_play_session, STUDENT, self.install_id, CLASS_B),
                         (400, "ROOM_STOPPED"))

    def test_no_room_and_bad_class_are_refused(self):
        self.open_room()
        self.join()
        self.assertEqual(self.error_of(self.games.get_play_session, STUDENT, "other-game", CLASS_B), (404, "ROOM_NOT_FOUND"))
        self.assertEqual(self.error_of(self.games.get_play_session, STUDENT, self.install_id, "c-unknown")[1],
                         "CLASS_ACCESS_DENIED")

    def test_alias_has_no_name_and_is_stable_per_run(self):
        self.open_room()
        self.join()
        self.join(OTHER_STUDENT)
        first = self.games.get_play_session(STUDENT, self.install_id, CLASS_B)
        again = self.games.get_play_session(STUDENT, self.install_id, CLASS_B)
        other = self.games.get_play_session(OTHER_STUDENT, self.install_id, CLASS_B)
        self.assertEqual(first, again)
        self.assertRegex(first["alias"], r"^플레이어-[0-9a-f]{4}$")
        self.assertNotIn("합성 학생", json.dumps(first, ensure_ascii=False))
        self.assertNotIn(STUDENT["id"], json.dumps(first))
        self.assertEqual(set(first), {"run_id", "alias", "game_version", "sdk_major", "permissions"})
        self.assertEqual((first["sdk_major"], first["permissions"], first["game_version"]),
                         (1, ["result", "progress", "save"], "1.0.0"))
        self.assertNotEqual(first["alias"], other["alias"])
        self.assertEqual(first["alias"], gs._sdk_alias(first["run_id"], STUDENT["id"]))
        # a new run gives a new alias
        self.stop(TEACHER_B, CLASS_B, self.install_id)
        self.start(TEACHER_B, CLASS_B, self.install_id)
        self.join()
        renewed = self.games.get_play_session(STUDENT, self.install_id, CLASS_B)
        self.assertNotEqual(renewed["run_id"], first["run_id"])
        self.assertNotEqual(renewed["alias"], first["alias"])

    def test_pointer_install_reports_the_pinned_versions_sdk_fields(self):
        sub1, share1 = self.submit_sdk("mod-pin", "1.0.0", permissions=("result",))
        self.install_id = self.install_share(TEACHER_B, share1)["install_id"]
        self.submit_sdk("mod-pin", "1.1.0", sdk=None, permissions=None)
        self.games.set_module_version(TEACHER_B, self.install_id, {"pin": "1.0.0"})
        self.start(TEACHER_B, CLASS_B, self.install_id)
        self.join()
        gs._clear_pointer_cache()
        pinned = self.games.get_play_session(STUDENT, self.install_id, CLASS_B)
        self.assertEqual((pinned["sdk_major"], pinned["permissions"], pinned["game_version"]), (1, ["result"], "1.0.0"))
        # following latest points at 1.1.0, which has no SDK
        self.stop(TEACHER_B, CLASS_B, self.install_id)
        self.games.set_module_version(TEACHER_B, self.install_id, {"follow": "latest"})
        gs._clear_pointer_cache()
        self.start(TEACHER_B, CLASS_B, self.install_id)
        self.join()
        latest = self.games.get_play_session(STUDENT, self.install_id, CLASS_B)
        self.assertEqual((latest["sdk_major"], latest["permissions"], latest["game_version"]), (None, [], "1.1.0"))

    def test_built_in_game_has_no_sdk(self):
        # An engine game (the product built-ins run only from a pinned product version since T5).
        db_room = self.db.collection("gameRooms").document(f"pico__{CLASS_B}")
        db_room.set({"status": "running", "run_id": "run-b", "participants": {STUDENT["id"]: {"name": "합성 학생", "run_id": "run-b"}}})
        info = self.games.get_play_session(STUDENT, "pico", CLASS_B)
        self.assertEqual((info["sdk_major"], info["permissions"], info["game_version"]), (None, [], None))


class SdkResultTests(SdkBridgeBase):
    def setUp(self):
        super().setUp()
        self.open_room()
        self.join()

    def participant(self, student=STUDENT):
        return self.room_ref().get().to_dict()["participants"][student["id"]]

    def test_result_is_stored_once(self):
        self.assertEqual(self.games.save_sdk_result(STUDENT, self.install_id, self.result_payload()),
                         {"success": True, "saved": True})
        stored = self.participant()["sdk_result"]
        self.assertEqual(stored, {"score": 3, "max_score": 5, "correct": 3, "total": 5, "duration_ms": 12000,
                                  "run_id": self.run_id(), "game_version": "1.0.0", "at": T0.isoformat()})
        self.assertEqual(self.participant()["name"], "합성 학생")
        self.assertEqual(self.error_of(self.games.save_sdk_result, STUDENT, self.install_id, self.result_payload(score=1)),
                         (409, "ALREADY_SUBMITTED"))
        self.assertEqual(self.participant()["sdk_result"]["score"], 3)

    def test_result_without_optional_counts(self):
        payload = self.result_payload()
        del payload["correct"], payload["total"]
        self.games.save_sdk_result(STUDENT, self.install_id, payload)
        stored = self.participant()["sdk_result"]
        self.assertIsNone(stored["correct"])
        self.assertIsNone(stored["total"])

    def test_rejoining_the_same_run_keeps_the_result_so_it_cannot_be_sent_twice(self):
        self.games.save_sdk_result(STUDENT, self.install_id, self.result_payload())
        with patch_game_global("check_rate_limit"):
            self.games.join_room(STUDENT, self.install_id, {
                "class_id": CLASS_B, "room_code": self.room_ref().get().to_dict()["room_code"]})
        self.assertIn("sdk_result", self.participant())
        self.assertEqual(self.error_of(self.games.save_sdk_result, STUDENT, self.install_id, self.result_payload(score=0)),
                         (409, "ALREADY_SUBMITTED"))

    def test_a_new_run_allows_a_new_result(self):
        self.games.save_sdk_result(STUDENT, self.install_id, self.result_payload())
        self.stop(TEACHER_B, CLASS_B, self.install_id)
        self.start(TEACHER_B, CLASS_B, self.install_id)
        self.join()
        self.assertTrue(self.games.save_sdk_result(STUDENT, self.install_id, self.result_payload())["saved"])

    def test_value_checks(self):
        bad = [
            {"score": 6}, {"score": -1}, {"score": True}, {"score": "3"}, {"score": None}, {"score": float("nan")},
            {"score": 1_000_001, "max_score": 1_000_000}, {"max_score": 0}, {"max_score": -5}, {"max_score": True},
            {"max_score": 1_000_001}, {"duration_ms": -1}, {"duration_ms": 86_400_001}, {"duration_ms": 1.5},
            {"duration_ms": True}, {"duration_ms": None}, {"correct": 6}, {"correct": -1}, {"correct": 1.5},
            {"correct": True}, {"total": 10_001, "correct": 1}, {"total": True}, {"total": 2, "correct": 3},
        ]
        for overrides in bad:
            self.assertEqual(self.error_of(self.games.save_sdk_result, STUDENT, self.install_id,
                                           self.result_payload(**overrides)), (400, "INVALID_PAYLOAD"), overrides)
        self.assertNotIn("sdk_result", self.participant())
        # boundaries pass
        ok = self.result_payload(score=1_000_000, max_score=1_000_000, duration_ms=86_400_000, correct=10_000, total=10_000)
        self.assertTrue(self.games.save_sdk_result(STUDENT, self.install_id, ok)["saved"])

    def test_score_equal_to_max_and_zero_score_pass(self):
        self.assertTrue(self.games.save_sdk_result(STUDENT, self.install_id, self.result_payload(score=0, correct=0, duration_ms=0))["saved"])

    def test_permission_and_run_checks(self):
        self.assertEqual(self.error_of(self.games.save_sdk_result, STUDENT, self.install_id,
                                       self.result_payload(run_id="old-run")), (409, "RUN_CHANGED"))
        self.assertEqual(self.error_of(self.games.save_sdk_result, STUDENT, self.install_id,
                                       self.result_payload(run_id=None)), (409, "RUN_CHANGED"))
        self.assertEqual(self.error_of(self.games.save_sdk_result, TEACHER_B, self.install_id, self.result_payload()),
                         (403, "STUDENT_ONLY"))
        self.assertEqual(self.error_of(self.games.save_sdk_result, OTHER_STUDENT, self.install_id, self.result_payload()),
                         (403, "ROOM_NOT_JOINED"))
        self.assertEqual(self.error_of(self.games.save_sdk_result, STUDENT, self.install_id,
                                       self.result_payload(class_id="")), (400, "INVALID_REQUEST"))

    def test_game_without_result_permission_is_refused(self):
        self.stop(TEACHER_B, CLASS_B, self.install_id)
        self.open_room("mod-noperm", permissions=("progress",))
        self.join()
        self.assertEqual(self.error_of(self.games.save_sdk_result, STUDENT, self.install_id, self.result_payload()),
                         (403, "PERMISSION_DENIED"))
        self.assertTrue(self.games.save_sdk_progress(STUDENT, self.install_id, self.progress_payload())["saved"])

    def test_game_without_sdk_is_refused(self):
        self.stop(TEACHER_B, CLASS_B, self.install_id)
        self.open_room("mod-nosdk", sdk=None, permissions=None)
        self.join()
        self.assertEqual(self.error_of(self.games.save_sdk_result, STUDENT, self.install_id, self.result_payload()),
                         (403, "PERMISSION_DENIED"))
        self.assertEqual(self.error_of(self.games.save_sdk_progress, STUDENT, self.install_id, self.progress_payload()),
                         (403, "PERMISSION_DENIED"))

    def test_closed_room_is_refused(self):
        payload = self.result_payload()
        self.stop(TEACHER_B, CLASS_B, self.install_id)
        self.assertEqual(self.error_of(self.games.save_sdk_result, STUDENT, self.install_id, payload), (400, "ROOM_STOPPED"))

    def test_revoked_version_is_refused(self):
        self.games.save_sdk_progress(STUDENT, self.install_id, self.progress_payload())
        self.revoke(self.sub_id)
        gs._clear_pointer_cache()
        self.assertEqual(self.error_of(self.games.save_sdk_result, STUDENT, self.install_id, self.result_payload()),
                         (403, "GAME_REVOKED"))
        self.assertEqual(self.error_of(self.games.save_sdk_progress, STUDENT, self.install_id, self.progress_payload()),
                         (403, "GAME_REVOKED"))
        self.assertEqual(self.error_of(self.games.get_play_session, STUDENT, self.install_id, CLASS_B), (403, "GAME_REVOKED"))

    def test_result_write_rechecks_the_room_inside_the_transaction(self):
        """A room closed after the first read must not take the result."""
        original = self.games._sdk_student_context

        def stale(*args, **kwargs):
            out = original(*args, **kwargs)
            self.room_ref().update({"status": "stopped"})
            return out
        with mock.patch.object(self.games, "_sdk_student_context", stale):
            self.assertEqual(self.error_of(self.games.save_sdk_result, STUDENT, self.install_id, self.result_payload()),
                             (400, "ROOM_STOPPED"))
        self.assertNotIn("sdk_result", self.participant())


class SdkProgressTests(SdkBridgeBase):
    def setUp(self):
        super().setUp()
        self.open_room()
        self.join()

    def stored(self):
        return self.room_ref().get().to_dict()["participants"][STUDENT["id"]].get("sdk_progress")

    def test_progress_is_stored_and_repeats_inside_09_seconds_are_throttled(self):
        self.assertEqual(self.games.save_sdk_progress(STUDENT, self.install_id, self.progress_payload()),
                         {"success": True, "saved": True})
        self.assertEqual(self.stored(), {"value": 0.4, "stage": "문제 2", "run_id": self.run_id(), "at": T0.isoformat()})
        self.clock["now"] = T0 + timedelta(milliseconds=899)
        self.assertEqual(self.games.save_sdk_progress(STUDENT, self.install_id, self.progress_payload(value=0.9)),
                         {"success": True, "saved": False, "throttled": True})
        self.assertEqual(self.stored()["value"], 0.4)
        self.clock["now"] = T0 + timedelta(milliseconds=900)
        self.assertTrue(self.games.save_sdk_progress(STUDENT, self.install_id, self.progress_payload(value=0.9))["saved"])
        self.assertEqual(self.stored()["value"], 0.9)

    def test_stage_is_optional_and_value_bounds(self):
        payload = self.progress_payload(value=0)
        del payload["stage"]
        self.assertTrue(self.games.save_sdk_progress(STUDENT, self.install_id, payload)["saved"])
        self.clock["now"] += timedelta(seconds=2)
        self.assertTrue(self.games.save_sdk_progress(STUDENT, self.install_id, self.progress_payload(value=1, stage="x" * 64))["saved"])

    def test_out_of_range_and_bad_values_are_refused(self):
        for overrides in ({"value": 1.01}, {"value": -0.01}, {"value": True}, {"value": "0.5"}, {"value": None},
                          {"value": float("inf")}, {"stage": "x" * 65}, {"stage": 5}, {"stage": []}):
            self.assertEqual(self.error_of(self.games.save_sdk_progress, STUDENT, self.install_id,
                                           self.progress_payload(**overrides)), (400, "INVALID_PAYLOAD"), overrides)
        self.assertIsNone(self.stored())

    def test_run_mismatch_and_non_students_are_refused(self):
        self.assertEqual(self.error_of(self.games.save_sdk_progress, STUDENT, self.install_id,
                                       self.progress_payload(run_id="old")), (409, "RUN_CHANGED"))
        self.assertEqual(self.error_of(self.games.save_sdk_progress, TEACHER_B, self.install_id, self.progress_payload()),
                         (403, "STUDENT_ONLY"))

    def test_progress_from_an_older_run_does_not_throttle(self):
        self.games.save_sdk_progress(STUDENT, self.install_id, self.progress_payload())
        self.stop(TEACHER_B, CLASS_B, self.install_id)
        self.start(TEACHER_B, CLASS_B, self.install_id)
        self.join()
        self.assertTrue(self.games.save_sdk_progress(STUDENT, self.install_id, self.progress_payload())["saved"])


class SdkResultsTeacherTests(SdkBridgeBase):
    def setUp(self):
        super().setUp()
        self.open_room()
        self.join()
        self.join(OTHER_STUDENT)

    def test_only_the_classs_teacher_sees_current_run_rows(self):
        self.games.save_sdk_progress(STUDENT, self.install_id, self.progress_payload(value=0.5))
        self.games.save_sdk_result(OTHER_STUDENT, self.install_id, self.result_payload())
        # an old-run participant must not show
        self.room_ref().update({"participants.s_old": {"name": "지난 판 학생", "run_id": "old-run",
                                                          "sdk_result": {"run_id": "old-run", "score": 1, "max_score": 1}}})
        out = self.games.get_sdk_results(TEACHER_B, self.install_id, CLASS_B)
        self.assertEqual(out["score_source"], "student_device_report")
        self.assertIs(out["official_grade"], False)
        rows = {row["name"]: row for row in out["results"]}
        self.assertEqual(set(rows), {"합성 학생", "다른 학생"})
        self.assertEqual((rows["합성 학생"]["status"], rows["합성 학생"]["progress"], rows["합성 학생"]["score"]),
                         ("playing", 0.5, None))
        self.assertEqual((rows["다른 학생"]["status"], rows["다른 학생"]["score"], rows["다른 학생"]["max_score"],
                          rows["다른 학생"]["correct"], rows["다른 학생"]["total"]), ("finished", 3, 5, 3, 5))
        for row in out["results"]:
            # mistakes: set only when the server checked a content set (None for device reports).
            self.assertEqual(set(row), {"name", "progress", "stage", "score", "max_score", "correct", "total", "mistakes", "status"})

    def test_students_and_other_teachers_are_refused(self):
        self.assertEqual(self.error_of(self.games.get_sdk_results, STUDENT, self.install_id, CLASS_B)[1], "CLASS_ACCESS_DENIED")
        self.assertEqual(self.error_of(self.games.get_sdk_results, TEACHER_A, self.install_id, CLASS_B)[1], "CLASS_ACCESS_DENIED")
        self.assertEqual(self.error_of(self.games.get_sdk_results, TEACHER_B, "nothing", CLASS_B), (404, "ROOM_NOT_FOUND"))


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class SdkBridgeEmulatorTests(GameEmulatorFixture, unittest.TestCase):
    """Real HTTP routes and real Firestore transactions."""

    def setUp(self):
        super().setUp()
        gs._clear_room_cache()
        self.addCleanup(gs._clear_room_cache)

    @staticmethod
    def signed_sdk_package(module_id, permissions=("result", "progress", "save")):
        manifest = sdk_manifest(module_id, permissions=permissions)
        files = {"manifest.json": json.dumps(manifest, ensure_ascii=False),
                 "index.html": "<!doctype html><h1>sdk emulator</h1>"}
        with tempfile.TemporaryDirectory(dir=ROOT) as raw:
            folder = Path(raw)
            for name, content in files.items():
                (folder / name).write_text(content, encoding="utf-8")
            create_package_signature(folder, TEST_SEED, TEST_KEY_ID)
            files["package.sig"] = (folder / "package.sig").read_text(encoding="utf-8")
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, content in files.items():
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, content)
        return base64.b64encode(buffer.getvalue()).decode("ascii")

    def world(self, permissions=("result", "progress", "save")):
        teacher = self.register_teacher("sdk")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"], name="합성 학생 하나", number="01")
        other = self.create_student(teacher, room["id"], name="합성 학생 둘", number="02")
        module_id = f"sdk-emu-{uuid.uuid4().hex[:10]}"
        self.modules.append(module_id)
        status, installed, _ = self.install(teacher, self.signed_sdk_package(module_id, permissions))
        self.assertEqual(status, 200, installed)
        game_id = installed["module_id"]
        self.modules.append(game_id)
        self.rooms.append(f"{game_id}__{room['id']}")
        self.scopes.append(f"{game_id}__{room['id']}")
        status, started, _ = self.call(f"/api/games/{game_id}/start", "POST", {"class_id": room["id"]}, teacher["cookie"])
        self.assertEqual(status, 200, started)
        for who in (student, other):
            status, joined, _ = self.call(f"/api/games/{game_id}/join", "POST",
                                          {"class_id": room["id"], "room_code": started["room_code"]}, who["cookie"])
            self.assertEqual(status, 200, joined)
        return teacher, room["id"], student, other, game_id

    def test_installed_document_keeps_the_sdk_fields(self):
        teacher, class_id, student, other, game_id = self.world()
        from cloud.identity import IdentityService
        doc = IdentityService(self.settings).db.collection("gameModules").document(game_id).get().to_dict()
        self.assertEqual((doc["sdk_major"], doc["sdk_permissions"]), (1, ["result", "progress", "save"]))
        status, body, _ = self.call(f"/api/games/status?class_id={class_id}", cookie=teacher["cookie"])
        self.assertEqual(status, 200, body)
        self.assertEqual({g["id"]: g["sdk_major"] for g in body["games"]}[game_id], 1)

    def test_play_session_progress_and_result_through_the_routes(self):
        teacher, class_id, student, other, game_id = self.world()
        status, info, _ = self.call(f"/api/games/{game_id}/play-session?class_id={class_id}", cookie=student["cookie"])
        self.assertEqual(status, 200, info)
        self.assertEqual((info["sdk_major"], info["permissions"]), (1, ["result", "progress", "save"]))
        self.assertRegex(info["alias"], r"^플레이어-[0-9a-f]{4}$")
        self.assertNotIn("합성", json.dumps(info, ensure_ascii=False))
        self.assertNotIn(student["id"], json.dumps(info))
        self.assertEqual(self.call(f"/api/games/{game_id}/play-session?class_id={class_id}", cookie=teacher["cookie"])[1].get("code"),
                         "STUDENT_ONLY")
        run_id = info["run_id"]
        status, saved, _ = self.call(f"/api/games/{game_id}/sdk-progress", "POST",
                                     {"class_id": class_id, "run_id": run_id, "value": 0.5, "stage": "중간"}, student["cookie"])
        self.assertEqual((status, saved["saved"]), (200, True), saved)
        status, saved, _ = self.call(f"/api/games/{game_id}/sdk-progress", "POST",
                                     {"class_id": class_id, "run_id": run_id, "value": 0.6}, student["cookie"])
        self.assertEqual((status, saved.get("throttled")), (200, True), saved)
        status, bad, _ = self.call(f"/api/games/{game_id}/sdk-progress", "POST",
                                   {"class_id": class_id, "run_id": run_id, "value": 7}, student["cookie"])
        self.assertEqual((status, bad.get("code")), (400, "INVALID_PAYLOAD"))
        result = {"class_id": class_id, "run_id": run_id, "score": 4, "max_score": 5, "correct": 4, "total": 5, "duration_ms": 9000}
        status, saved, _ = self.call(f"/api/games/{game_id}/sdk-result", "POST", result, student["cookie"])
        self.assertEqual((status, saved["saved"]), (200, True), saved)
        status, again, _ = self.call(f"/api/games/{game_id}/sdk-result", "POST", result, student["cookie"])
        self.assertEqual((status, again.get("code")), (409, "ALREADY_SUBMITTED"))
        status, rows, _ = self.call(f"/api/games/{game_id}/sdk-results?class_id={class_id}", cookie=teacher["cookie"])
        self.assertEqual(status, 200, rows)
        self.assertEqual((rows["score_source"], rows["official_grade"]), ("student_device_report", False))
        by_name = {row["name"]: row for row in rows["results"]}
        self.assertEqual((by_name["합성 학생 하나"]["status"], by_name["합성 학생 하나"]["score"]), ("finished", 4))
        self.assertEqual(by_name["합성 학생 둘"]["status"], "playing")
        self.assertEqual(self.call(f"/api/games/{game_id}/sdk-results?class_id={class_id}", cookie=student["cookie"])[0], 403)

    def test_parallel_results_store_exactly_one(self):
        teacher, class_id, student, other, game_id = self.world()
        run_id = self.call(f"/api/games/{game_id}/play-session?class_id={class_id}", cookie=student["cookie"])[1]["run_id"]
        outcomes = []

        def send(score):
            # A busy machine can make the identity lookup time out (503); that call never reached the
            # result code, so it is repeated. Everything that did reach it must be 200 or 409.
            for _ in range(6):
                answer = self.call(f"/api/games/{game_id}/sdk-result", "POST",
                                   {"class_id": class_id, "run_id": run_id, "score": score, "max_score": 10, "duration_ms": 1},
                                   student["cookie"])[:2]
                if answer[0] != 503:
                    break
            outcomes.append(answer)
        workers = [threading.Thread(target=send, args=(score,)) for score in range(6)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        statuses = sorted(status for status, _ in outcomes)
        self.assertEqual(statuses, [200] + [409] * 5, outcomes)

    def test_game_without_permission_and_closed_room(self):
        teacher, class_id, student, other, game_id = self.world(permissions=("progress",))
        info = self.call(f"/api/games/{game_id}/play-session?class_id={class_id}", cookie=student["cookie"])[1]
        self.assertEqual(info["permissions"], ["progress"])
        status, body, _ = self.call(f"/api/games/{game_id}/sdk-result", "POST",
                                    {"class_id": class_id, "run_id": info["run_id"], "score": 1, "max_score": 2, "duration_ms": 1},
                                    student["cookie"])
        self.assertEqual((status, body.get("code")), (403, "PERMISSION_DENIED"))
        self.assertEqual(self.call(f"/api/games/{game_id}/stop", "POST", {"class_id": class_id}, teacher["cookie"])[0], 200)
        status, body, _ = self.call(f"/api/games/{game_id}/sdk-progress", "POST",
                                    {"class_id": class_id, "run_id": info["run_id"], "value": 0.1}, student["cookie"])
        self.assertEqual((status, body.get("code")), (400, "ROOM_STOPPED"))

    def test_unauthenticated_and_foreign_origin_calls(self):
        self.assertEqual(self.call("/api/games/x/play-session?class_id=c1")[0], 401)
        self.assertEqual(self.call("/api/games/x/sdk-results?class_id=c1")[0], 401)
        self.assertEqual(self.call("/api/games/x/sdk-result", "POST", {}, origin="https://evil.example")[0], 403)
        self.assertEqual(self.call("/api/games/x/sdk-progress", "POST", {})[0], 401)


if __name__ == "__main__":
    unittest.main()
