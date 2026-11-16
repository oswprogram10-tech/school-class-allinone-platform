"""Closing a game room reaches students who are already playing (GAME-STOP).

Two parts:
- Synthetic tests with an in-memory Firestore double (always run, no emulator).
- Emulator tests through the real HTTP routes (skipped unless the demo emulators are on).
"""
import copy
import os
import secrets
import sys
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cloud import game_service as gs
from cloud.engine_bridge import EngineBridge
from cloud.game_service import GameService, _clear_room_cache, _room_live
from cloud.identity import IdentityError, _digest

try:
    from game_emulator_fixture import (
        EMULATOR_REASON, EMULATOR_SETTINGS, GameEmulatorFixture, _package,
    )
except ImportError:
    from tests.game_emulator_fixture import (
        EMULATOR_REASON, EMULATOR_SETTINGS, GameEmulatorFixture, _package,
    )


# ---------------------------------------------------------------------------
# In-memory Firestore double that counts document reads.
# ---------------------------------------------------------------------------
class Snap:
    def __init__(self, doc_id, data):
        self.id, self.data, self.exists = doc_id, copy.deepcopy(data), data is not None

    def to_dict(self):
        return copy.deepcopy(self.data) if self.exists else None


class Doc:
    def __init__(self, db, name, doc_id):
        self.db, self.name, self.id = db, name, str(doc_id)

    @property
    def rows(self):
        return self.db.rows.setdefault(self.name, {})

    def get(self, transaction=None):
        self.db.reads[f"{self.name}/{self.id}"] = self.db.reads.get(f"{self.name}/{self.id}", 0) + 1
        return Snap(self.id, self.rows.get(self.id))

    def set(self, data, merge=False):
        self.rows[self.id] = {**self.rows.get(self.id, {}), **copy.deepcopy(data)} if merge else copy.deepcopy(data)

    def update(self, data):
        if self.id not in self.rows:
            raise KeyError(self.id)
        self.rows[self.id].update(copy.deepcopy(data))

    def delete(self):
        self.rows.pop(self.id, None)


class Collection:
    def __init__(self, db, name):
        self.db, self.name = db, name

    def document(self, doc_id):
        return Doc(self.db, self.name, doc_id)


class FakeDb:
    def __init__(self):
        self.rows, self.reads = {}, {}

    def collection(self, name):
        return Collection(self, name)

    def put(self, name, doc_id, data):
        self.rows.setdefault(name, {})[doc_id] = copy.deepcopy(data)

    def room_reads(self):
        return sum(count for key, count in self.reads.items() if key.startswith("gameRooms/"))


class FakeIdentity:
    def __init__(self, db):
        self.db = db
        self.settings = None

    def authorize_teacher_class(self, uid, class_id, action="read", subject=None, roster=False):
        cls = self.db.collection("classes").document(class_id).get()
        if not cls.exists or cls.to_dict().get("owner_id") != uid:
            raise IdentityError("class denied", 403, "CLASS_ACCESS_DENIED")


class FakeBlob:
    def __init__(self, files, name):
        self.files, self.name = files, name

    def exists(self):
        return self.name in self.files

    def download_as_bytes(self):
        return self.files[self.name]


class FakeBucket:
    def __init__(self, files):
        self.files = files

    def blob(self, name):
        return FakeBlob(self.files, name)


TEACHER = {"id": "t1", "role": "teacher", "name": "교사"}
S1 = {"id": "s1", "role": "student", "name": "학생1"}
S2 = {"id": "s2", "role": "student", "name": "학생2"}
S3 = {"id": "s3", "role": "student", "name": "다른학급"}
NOW = datetime.now(timezone.utc)


def build_world(status="running", run_id="run-1", game_id="fraction_blitz"):
    db = FakeDb()
    db.put("teachers", "t1", {"uid": "t1"})
    db.put("classes", "c1", {"owner_id": "t1", "active": True})
    for sid in ("s1", "s2"):
        db.put("classMemberships", f"c1__{sid}", {"active": True})
    db.put("classMemberships", "c2__s3", {"active": True})
    db.put("gameRooms", f"{game_id}__c1", {
        "game_id": game_id, "class_id": "c1", "teacher_id": "t1", "room_code": "1234", "run_id": run_id,
        "status": status, "state": {},
        "participants": {"s1": {"name": "학생1", "run_id": run_id, "state": {}},
                         "s2": {"name": "학생2", "run_id": "old-run", "state": {}}},
    })
    svc = GameService(FakeIdentity(db))
    svc.bucket = None
    return db, svc


class RoomLiveCacheTests(unittest.TestCase):
    def setUp(self):
        _clear_room_cache()
        self.addCleanup(_clear_room_cache)

    def test_second_check_reads_nothing_and_clear_forces_a_new_read(self):
        db, _ = build_world()
        self.assertEqual(_room_live(db, "fraction_blitz", "c1"), (True, "run-1"))
        self.assertEqual(_room_live(db, "fraction_blitz", "c1"), (True, "run-1"))
        self.assertEqual(db.room_reads(), 1)
        _clear_room_cache("fraction_blitz__c1")
        _room_live(db, "fraction_blitz", "c1")
        self.assertEqual(db.room_reads(), 2)
        _clear_room_cache()
        _room_live(db, "fraction_blitz", "c1")
        self.assertEqual(db.room_reads(), 3)

    def test_ttl_expires_after_five_seconds(self):
        db, _ = build_world()
        with mock.patch.object(gs.time, "monotonic", return_value=1000.0):
            _room_live(db, "fraction_blitz", "c1")
        with mock.patch.object(gs.time, "monotonic", return_value=1004.9):
            _room_live(db, "fraction_blitz", "c1")
        self.assertEqual(db.room_reads(), 1)
        with mock.patch.object(gs.time, "monotonic", return_value=1005.1):
            _room_live(db, "fraction_blitz", "c1")
        self.assertEqual(db.room_reads(), 2)

    def test_stopped_other_run_and_missing_room(self):
        db, _ = build_world(status="stopped")
        self.assertEqual(_room_live(db, "fraction_blitz", "c1"), (False, "run-1"))
        _clear_room_cache()
        db, _ = build_world()
        self.assertEqual(_room_live(db, "fraction_blitz", "c1", "run-1"), (True, "run-1"))
        self.assertEqual(_room_live(db, "fraction_blitz", "c1", "run-0"), (False, "run-1"))
        self.assertEqual(_room_live(db, "word_match", "c1"), (False, None))

    def test_size_is_capped_and_expired_entries_go_first(self):
        db, _ = build_world()
        for index in range(gs.ROOM_LIVE_CACHE_MAX + 40):
            _room_live(db, "g", f"class{index}")
        self.assertLessEqual(len(gs._room_live_cache), gs.ROOM_LIVE_CACHE_MAX)
        # The most recent room is still cached.
        before = sum(db.reads.values())
        _room_live(db, "g", f"class{gs.ROOM_LIVE_CACHE_MAX + 39}")
        self.assertEqual(sum(db.reads.values()), before)

    def test_stop_release_and_start_drop_the_cached_room(self):
        db, svc = build_world()
        db.put("gameModules", "mod1", {})  # unused; start of a built-in needs no module
        _room_live(db, "fraction_blitz", "c1")
        self.assertEqual(db.room_reads(), 1)
        svc.stop_game(TEACHER, "fraction_blitz", {"class_id": "c1"})
        reads_after_stop = db.room_reads()
        self.assertEqual(_room_live(db, "fraction_blitz", "c1"), (False, "run-1"))
        self.assertEqual(db.room_reads(), reads_after_stop + 1, "stop must drop the cache entry")
        # release_game on a room that is running again.
        db.put("gameRooms", "fraction_blitz__c1", {**db.rows["gameRooms"]["fraction_blitz__c1"], "status": "running"})
        _clear_room_cache()
        _room_live(db, "fraction_blitz", "c1")
        svc.release_game(TEACHER, "fraction_blitz", {"class_id": "c1"})
        before = db.room_reads()
        self.assertEqual(_room_live(db, "fraction_blitz", "c1")[0], False)
        self.assertEqual(db.room_reads(), before + 1, "release must drop the cache entry")


class RoomStatusAndSyncTests(unittest.TestCase):
    def setUp(self):
        _clear_room_cache()
        self.addCleanup(_clear_room_cache)

    def test_room_status_returns_only_status(self):
        db, svc = build_world()
        result = svc.get_room_status(S1, "fraction_blitz", "c1")
        self.assertEqual(result, {"status": "running"})
        self.assertNotIn("1234", str(result))
        self.assertNotIn("학생", str(result))
        self.assertEqual(svc.get_room_status(TEACHER, "fraction_blitz", "c1"), {"status": "running"})

    def test_room_status_denials(self):
        db, svc = build_world()
        with self.assertRaises(IdentityError) as error:  # same class, never joined this run (stale run_id)
            svc.get_room_status(S2, "fraction_blitz", "c1")
        self.assertEqual((error.exception.status, error.exception.code), (403, "ROOM_NOT_JOINED"))
        with self.assertRaises(IdentityError) as error:  # other class
            svc.get_room_status(S3, "fraction_blitz", "c1")
        self.assertEqual(error.exception.status, 403)
        with self.assertRaises(IdentityError) as error:
            svc.get_room_status(S1, "word_match", "c1")
        self.assertEqual((error.exception.status, error.exception.code), (404, "ROOM_NOT_FOUND"))
        with self.assertRaises(IdentityError) as error:
            svc.get_room_status(None, "fraction_blitz", "c1")
        self.assertEqual(error.exception.status, 401)

    def test_room_status_after_stop_and_restart(self):
        db, svc = build_world()
        svc.stop_game(TEACHER, "fraction_blitz", {"class_id": "c1"})
        self.assertEqual(svc.get_room_status(S1, "fraction_blitz", "c1"), {"status": "stopped"})
        # A new run (new code) leaves the earlier participant behind.
        room = db.rows["gameRooms"]["fraction_blitz__c1"]
        room.update(status="running", run_id="run-2")
        with self.assertRaises(IdentityError) as error:
            svc.get_room_status(S1, "fraction_blitz", "c1")
        self.assertEqual(error.exception.code, "ROOM_NOT_JOINED")

    def test_room_status_revoked_shared_copy(self):
        db, svc = build_world(game_id="mod1")
        db.put("gameModules", "mod1", {"shared_from": {"share_id": "sh1"}})
        db.put("gameShares", "sh1", {"status": "withdrawn", "withdrawn_reason": "moderated_report"})
        with self.assertRaises(IdentityError) as error:
            svc.get_room_status(S1, "mod1", "c1")
        self.assertEqual((error.exception.status, error.exception.code), (403, "GAME_REVOKED"))

    def test_sync_room_stops_students_but_not_teachers(self):
        db, svc = build_world()
        self.assertTrue(svc.sync_room(S1, "fraction_blitz", {"class_id": "c1", "participant_state": {"a": 1}})["success"])
        svc.stop_game(TEACHER, "fraction_blitz", {"class_id": "c1"})
        with self.assertRaises(IdentityError) as error:
            svc.sync_room(S1, "fraction_blitz", {"class_id": "c1", "participant_state": {"a": 2}})
        self.assertEqual((error.exception.status, error.exception.code, str(error.exception)),
                         (400, "ROOM_STOPPED", "게임이 종료되었습니다."))
        result = svc.sync_room(TEACHER, "fraction_blitz", {"class_id": "c1", "state_delta": {"b": 1}})
        self.assertEqual(result["status"], "stopped")


class ContentGrantTests(unittest.TestCase):
    def setUp(self):
        _clear_room_cache()
        self.addCleanup(_clear_room_cache)
        self.db, self.svc = build_world(game_id="mod1")
        self.db.put("gameModules", "mod1", {
            "id": "mod1", "status": "installed", "version": "1.0.0", "owner_id": "t1",
            "entry_file": "index.html", "endpoints": {}})
        self.svc.bucket = FakeBucket({"game-modules/mod1/content/index.html": b"<p>hi</p>"})

    def grant(self, role, class_id="c1", run_id=None, expires=3600):
        token = secrets.token_urlsafe(24)
        row = {"module_id": "mod1", "actor_id": "x", "role": role, "class_id": class_id,
               "expires_at": (NOW + timedelta(seconds=expires)).isoformat()}
        if run_id:
            row["run_id"] = run_id
        self.db.put("gameContentGrants", gs._grant_doc_id(token), row)
        return f"g/{token}/index.html"

    def serve(self, subpath):
        return self.svc.serve_module_content("mod1", subpath, record_download=False)

    def test_student_grant_follows_room_state(self):
        path = self.grant("student", run_id="run-1")
        self.assertEqual(self.serve(path)[0], b"<p>hi</p>")
        self.svc.stop_game(TEACHER, "mod1", {"class_id": "c1"})
        with self.assertRaises(IdentityError) as error:
            self.serve(path)
        self.assertEqual((error.exception.status, error.exception.code), (403, "ROOM_STOPPED"))

    def test_student_grant_from_an_older_run_is_refused_after_reopen(self):
        path = self.grant("student", run_id="run-1")
        self.db.rows["gameRooms"]["mod1__c1"].update(run_id="run-2")
        _clear_room_cache()
        with self.assertRaises(IdentityError) as error:
            self.serve(path)
        self.assertEqual(error.exception.code, "ROOM_STOPPED")
        self.assertEqual(self.serve(self.grant("student", run_id="run-2"))[0], b"<p>hi</p>")

    def test_teacher_grant_ignores_room_state(self):
        path = self.grant("teacher", class_id=None)
        self.svc.stop_game(TEACHER, "mod1", {"class_id": "c1"})
        self.assertEqual(self.serve(path)[0], b"<p>hi</p>")

    def test_issue_grant_stores_the_room_run_id_for_students_only(self):
        grant = self.svc.issue_content_grant(S1, "mod1", {"class_id": "c1"})
        token = grant["path"].split("/g/")[1].split("/")[0]
        self.assertEqual(self.db.rows["gameContentGrants"][gs._grant_doc_id(token)]["run_id"], "run-1")
        grant = self.svc.issue_content_grant(TEACHER, "mod1", {"class_id": "c1"})
        token = grant["path"].split("/g/")[1].split("/")[0]
        self.assertNotIn("run_id", self.db.rows["gameContentGrants"][gs._grant_doc_id(token)])


class EngineAuthorizeTests(unittest.TestCase):
    def setUp(self):
        _clear_room_cache()
        self.addCleanup(_clear_room_cache)
        self.db, self.svc = build_world(game_id="alley8")
        self.bridge = EngineBridge(FakeIdentity(self.db), self.svc)
        self.actor_patch = mock.patch.object(
            EngineBridge, "_actor", lambda _self, row: {"id": row["actor_id"], "name": "이름", "engine_room_code": "1234"})
        self.actor_patch.start()
        self.addCleanup(self.actor_patch.stop)

    def session(self, role="student", run_id="run-1"):
        secret = secrets.token_urlsafe(32)
        self.db.put("engineSessions", _digest(secret), {
            "actor_id": "s1" if role == "student" else "t1", "role": role, "uid": "u", "auth_time": 1,
            "game_id": "alley8", "class_id": "c1", "run_id": run_id,
            "expires_at": datetime.now(timezone.utc) + timedelta(hours=1)})
        return {"session": secret, "game_id": "alley8", "runtime_id": "rt1"}

    def test_student_session_passes_while_running(self):
        self.assertEqual(self.bridge.authorize(self.session())["role"], "student")

    def test_student_session_is_refused_when_closed_and_lease_follows(self):
        request = self.session()
        self.svc.stop_game(TEACHER, "alley8", {"class_id": "c1"})
        for call in (self.bridge.authorize, self.bridge.lease):
            with self.assertRaises(IdentityError) as error:
                call(request)
            self.assertEqual((error.exception.status, error.exception.code, str(error.exception)),
                             (403, "ROOM_STOPPED", "선생님이 게임을 종료했습니다."))

    def test_student_session_from_an_older_run_is_refused_after_reopen(self):
        request = self.session(run_id="run-1")
        self.db.rows["gameRooms"]["alley8__c1"].update(run_id="run-2", status="running")
        _clear_room_cache()
        with self.assertRaises(IdentityError) as error:
            self.bridge.authorize(request)
        self.assertEqual(error.exception.code, "ROOM_STOPPED")

    def test_teacher_session_never_takes_the_new_branch(self):
        request = self.session(role="teacher")
        self.assertEqual(self.bridge.authorize(request)["role"], "teacher")
        self.svc.stop_game(TEACHER, "alley8", {"class_id": "c1"})
        # The teacher path is unchanged: the existing _actor/_scope room check (patched out here) decides.
        self.assertEqual(self.bridge.authorize(request)["role"], "teacher")


# ---------------------------------------------------------------------------
# Emulator tests through the real routes.
# ---------------------------------------------------------------------------
@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class RoomStopEmulatorTests(GameEmulatorFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        _clear_room_cache()
        self.addCleanup(_clear_room_cache)

    def world(self, game_id="fraction_blitz"):
        teacher = self.register_teacher("stop")
        room = self.create_class(teacher)
        student = self.create_student(teacher, room["id"], name="합성 학생 하나", number="01")
        other = self.create_student(teacher, room["id"], name="합성 학생 둘", number="02")
        self.rooms.append(f"{game_id}__{room['id']}")
        self.scopes.append(f"{game_id}__{room['id']}")
        return teacher, room["id"], student, other

    def start(self, teacher, class_id, game_id="fraction_blitz"):
        status, started, _ = self.call(f"/api/games/{game_id}/start", "POST", {"class_id": class_id}, teacher["cookie"])
        self.assertEqual(status, 200, started)
        return started

    def join(self, student, class_id, code, game_id="fraction_blitz"):
        status, joined, _ = self.call(f"/api/games/{game_id}/join", "POST",
                                      {"class_id": class_id, "room_code": code}, student["cookie"])
        self.assertEqual(status, 200, joined)

    def room_status(self, actor, class_id, game_id="fraction_blitz"):
        return self.call(f"/api/games/{game_id}/room-status?class_id={class_id}", cookie=actor["cookie"])

    def test_room_status_for_joined_unjoined_and_other_class_students(self):
        teacher, class_id, student, other = self.world()
        self.assertEqual(self.room_status(student, class_id)[0], 404)
        started = self.start(teacher, class_id)
        self.join(student, class_id, started["room_code"])
        status, body, _ = self.room_status(student, class_id)
        self.assertEqual((status, body), (200, {"status": "running"}))
        self.assertNotIn(started["room_code"], str(body))
        self.assertNotIn("합성", str(body))
        status, body, _ = self.room_status(other, class_id)
        self.assertEqual((status, body.get("code")), (403, "ROOM_NOT_JOINED"))
        outsider_teacher = self.register_teacher("stop-out")
        outside_class = self.create_class(outsider_teacher)
        outsider = self.create_student(outsider_teacher, outside_class["id"], name="합성 다른 학급")
        self.assertEqual(self.room_status(outsider, class_id)[0], 403)
        status, _, _ = self.call(f"/api/games/fraction_blitz/room-status?class_id={class_id}")
        self.assertEqual(status, 401)

    def test_closing_the_room_reaches_a_joined_student_and_a_reopen_leaves_them_behind(self):
        teacher, class_id, student, _ = self.world()
        started = self.start(teacher, class_id)
        self.join(student, class_id, started["room_code"])
        self.assertEqual(self.call(f"/api/games/fraction_blitz/stop", "POST", {"class_id": class_id}, teacher["cookie"])[0], 200)
        status, body, _ = self.room_status(student, class_id)
        self.assertEqual((status, body), (200, {"status": "stopped"}))
        status, body, _ = self.call("/api/games/fraction_blitz/sync", "POST",
                                    {"class_id": class_id, "participant_state": {"x": 1}}, student["cookie"])
        self.assertEqual((status, body.get("code")), (400, "ROOM_STOPPED"))
        status, _, _ = self.call("/api/games/fraction_blitz/sync", "POST", {"class_id": class_id}, teacher["cookie"])
        self.assertEqual(status, 200)
        self.start(teacher, class_id)  # new run_id and code
        status, body, _ = self.room_status(student, class_id)
        self.assertEqual((status, body.get("code")), (403, "ROOM_NOT_JOINED"))

    def test_uploaded_game_files_stop_when_the_room_closes_and_after_a_reopen(self):
        teacher, class_id, student, _ = self.world()
        module_id = f"room-stop-{uuid.uuid4().hex[:10]}"
        self.modules.append(module_id)
        status, installed, _ = self.install(teacher, _package(module_id, body="닫기 시험"))
        self.assertEqual(status, 200, installed)
        install_id = installed["module_id"]
        self.modules.append(install_id)
        self.rooms.append(f"{install_id}__{class_id}")
        self.scopes.append(f"{install_id}__{class_id}")
        started = self.start(teacher, class_id, install_id)
        self.join(student, class_id, started["room_code"], install_id)

        def fetch(actor, grant_class=True):
            status, grant, _ = self.call(f"/api/games/{install_id}/content-grant", "POST",
                                         {"class_id": class_id} if grant_class else {}, cookie=actor["cookie"])
            self.assertEqual(status, 200, grant)
            return grant["path"]

        student_path = fetch(student)
        teacher_path = fetch(teacher, grant_class=False)
        self.assertEqual(self.call(student_path)[0], 200)
        self.assertEqual(self.call(f"/api/games/{install_id}/stop", "POST", {"class_id": class_id}, teacher["cookie"])[0], 200)
        status, body, _ = self.call(student_path)
        self.assertEqual((status, body.get("code")), (403, "ROOM_STOPPED"))
        self.assertEqual(self.call(teacher_path)[0], 200)
        self.start(teacher, class_id, install_id)
        status, body, _ = self.call(student_path)
        self.assertEqual((status, body.get("code")), (403, "ROOM_STOPPED"), "ticket from the earlier run")
        self.assertEqual(self.call(teacher_path)[0], 200)

    def test_engine_session_is_refused_after_close_and_after_reopen(self):
        from cloud.engine_bridge import EngineBridge
        from cloud.evaluation_materials import EvaluationMaterialsService
        from cloud.identity import IdentityService
        teacher, class_id, student, _ = self.world("alley8")
        identity = IdentityService(self.settings)
        bridge = EngineBridge(identity, GameService(identity), EvaluationMaterialsService(identity))
        actor = identity.session(student["cookie"])
        self.assertEqual(self.call("/api/games/alley8/library-add", "POST", {}, teacher["cookie"])[0], 200)
        started = self.start(teacher, class_id, "alley8")
        self.join(student, class_id, started["room_code"], "alley8")
        self.addCleanup(lambda: [r.reference.delete() for coll in ("engineEntryTokens", "engineSessions")
                                 for r in identity.db.collection(coll).where("class_id", "==", class_id).stream()])
        with mock.patch.dict("os.environ", {"THINKGROW_ENGINE_ORIGIN": "http://127.0.0.1:19876"}):
            ticket = bridge.issue(actor, "alley8", {"class_id": class_id}, student["cookie"])
        session = bridge.exchange({"token": ticket["token"]})
        request = {"session": session["session"], "game_id": "alley8", "runtime_id": "stop-runtime"}
        self.assertEqual(bridge.authorize(request)["actor_id"], student["id"])
        self.assertEqual(self.call("/api/games/alley8/stop", "POST", {"class_id": class_id}, teacher["cookie"])[0], 200)
        with self.assertRaises(IdentityError) as error:
            bridge.authorize(request)
        self.assertEqual(error.exception.code, "ROOM_STOPPED")
        self.start(teacher, class_id, "alley8")
        with self.assertRaises(IdentityError) as error:
            bridge.authorize(request)
        self.assertEqual(error.exception.code, "ROOM_STOPPED")


if __name__ == "__main__":
    unittest.main()
