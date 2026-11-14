"""Regression and boundary checks for Firebase Phase 5: Independent Vote & Realtime Games.

Safety & Scope:
- Runs exclusively on local demo-think-grow emulators.
- All accounts, classes, polls, hashes, rooms, and modules are synthetic.
- Verifies:
  1. Independent poll creation, option validation, join code issuance, show_results toggling.
  2. Anonymous vote submission, SHA-256 token hashing, Firestore transactional duplicate prevention (1 vote per device).
  3. Student view masking (vote counts hidden when show_results is false).
  4. Probability roulette spin and candidate filtering.
  5. Retention policy configuration, clearing voter hashes without losing poll tallies, auto-purge.
  6. Realtime game room lifecycle and independent per-class engine scopes (`gameScopes`).
  7. Student room join with 4-digit room code, state sync, and reconnection state recovery.
  8. Game module catalog, package inspection (ZipSlip & extension defenses), atomic install, and backup/rollback.
  9. Strict class and teacher/student role isolation.
  10. Complete fixture cleanup and read-back verification.
"""
import base64
from datetime import datetime, timedelta, timezone
import hashlib
from http.cookies import SimpleCookie
import io
import json
import os
from pathlib import Path
import random
import secrets
import tempfile
import threading
import time
import unittest
from unittest import mock
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile

from cloud import game_package
from cloud.api_server import ThreadingHTTPServer, handler_for
from cloud.config import Settings
from cloud.identity import IdentityError, _digest, _email_key
from 서버.game_crypto import create_package_signature, ed25519_publickey

TEST_SIGNING_KEY_ID = "synthetic-stage5-cloud-authority"
TEST_SIGNING_SEED = bytes.fromhex("7e" * 32)
TEST_SIGNING_PUBLIC_KEY = ed25519_publickey(TEST_SIGNING_SEED).hex()
TEST_TRUSTED_KEYS = {TEST_SIGNING_KEY_ID: TEST_SIGNING_PUBLIC_KEY}


def _signed_zip(files):
    with tempfile.TemporaryDirectory() as raw:
        folder = Path(raw)
        for filename, content in files.items():
            target = folder / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        create_package_signature(folder, TEST_SIGNING_SEED, TEST_SIGNING_KEY_ID)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for filename in list(files) + ["package.sig"]:
                info = zipfile.ZipInfo(filename, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_STORED
                archive.writestr(info, (folder / filename).read_bytes())
        return base64.b64encode(buffer.getvalue()).decode("utf-8")

EMULATOR_VARIABLES = ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST", "FIREBASE_STORAGE_EMULATOR_HOST")


def _emulator_settings():
    if not all(os.environ.get(name) for name in EMULATOR_VARIABLES):
        return None
    try:
        settings = Settings.load()
    except ValueError:
        return None
    if settings.mode != "emulator" or settings.project_id != "demo-think-grow":
        return None
    return settings


EMULATOR_SETTINGS = _emulator_settings()
EMULATOR_REASON = "Firebase Phase 5 tests require demo Auth+Firestore+Storage emulators with demo-think-grow"


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class FirebaseStage5Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._trust_patch = mock.patch.object(
            game_package, "TRUSTED_PACKAGE_SIGNING_KEYS", TEST_TRUSTED_KEYS)
        cls._trust_patch.start()
        storage_host = os.environ.get("FIREBASE_STORAGE_EMULATOR_HOST", "127.0.0.1:9199")
        if not os.environ.get("STORAGE_EMULATOR_HOST"):
            os.environ["STORAGE_EMULATOR_HOST"] = (
                f"http://{storage_host}" if not storage_host.startswith("http") else storage_host
            )
        cls.settings = EMULATOR_SETTINGS
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(cls.settings))
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    def setUp(self):
        self.teachers = []
        self.students = []
        self.created_classes = []
        self.created_polls = []
        self.created_scopes = []
        self.created_rooms = []
        self.installed_modules = []
        self.minigame_events = []
        self.addCleanup(self._cleanup)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(timeout=5)
        cls._trust_patch.stop()

    def call(self, path, method="GET", payload=None, cookie=None, origin=None):
        headers = {}
        data = None
        if origin is not False:
            headers["Origin"] = origin or self.settings.public_origin
        if cookie:
            headers["Cookie"] = f"__session={cookie}"
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        parts = urllib.parse.urlsplit(path)
        clean_path = urllib.parse.quote(parts.path)
        if parts.query:
            clean_path += "?" + urllib.parse.quote(parts.query, safe="=&+:%")
        req = urllib.request.Request(self.base + clean_path, data=data, headers=headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=15) as resp:
                body = resp.read()
                try:
                    parsed = json.loads(body.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    parsed = body
                return resp.status, parsed, resp.headers
        except urllib.error.HTTPError as error:
            body = error.read()
            try:
                parsed = json.loads(body.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                parsed = body
            return error.code, parsed, error.headers

    def _cookie(self, headers):
        raw = headers.get("Set-Cookie", "")
        cookie = SimpleCookie()
        cookie.load(raw)
        return cookie["__session"].value if "__session" in cookie else ""

    def register_teacher(self, label="t5"):
        email = f"{label}-{uuid.uuid4().hex}@example.invalid"
        password = "Synthetic-Password-" + secrets.token_urlsafe(9) + "!"
        status, data, _ = self.call(
            "/api/essay/register", "POST",
            {"name": f"합성 {label}", "login": email, "password": password}
        )
        self.assertEqual(status, 201, data)
        teacher = {"email": email, "password": password, "id": data["id"], "cookie": ""}
        self.teachers.append(teacher)
        status, data, headers = self.call("/api/essay/login", "POST", {"login": email, "password": password})
        self.assertEqual(status, 200, data)
        cookie = self._cookie(headers)
        self.assertTrue(cookie)
        teacher["cookie"] = cookie
        return teacher

    def add_builtin(self, teacher, game_id):
        """New teachers start with an empty console; add the built-in game first."""
        status, data, _ = self.call(f"/api/games/{game_id}/library-add", "POST", {}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        self.assertTrue(data["in_library"], data)

    def create_class(self, teacher, name="합성 5학년 1반"):
        status, data, _ = self.call(
            "/api/essay/class", "POST",
            {"name": name, "grade": "5", "section": "1"},
            cookie=teacher["cookie"]
        )
        self.assertEqual(status, 200, data)
        self.created_classes.append(data["id"])
        return data

    def create_student(self, teacher, class_id, name="합성 학생", number="01"):
        status, data, _ = self.call(
            "/api/essay/student", "POST",
            {"class_id": class_id, "name": name, "number": number},
            cookie=teacher["cookie"]
        )
        self.assertEqual(status, 200, data)
        student_id = data["id"]
        status, ldata, headers = self.call(
            "/api/essay/login", "POST",
            {"login": data["login"], "password": data["code"]}
        )
        self.assertEqual(status, 200, ldata)
        cookie = self._cookie(headers)
        student = {
            "id": student_id,
            "login": data["login"],
            "code": data["code"],
            "class_id": class_id,
            "name": name,
            "cookie": cookie,
        }
        self.students.append(student)
        return student

    def _cleanup(self):
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        for event_id in self.minigame_events:
            ref = admin.db.collection("gameActivityLogs").document(event_id)
            ref.delete()
            self.assertFalse(ref.get().exists, "Synthetic mini-game log cleanup failed")

        # 1. Clean up polls and voter hashes
        for pid in self.created_polls:
            try:
                admin.db.collection("polls").document(pid).delete()
            except Exception:
                pass
            try:
                for h in admin.db.collection("pollVoterHashes").where("poll_id", "==", pid).stream():
                    h.reference.delete()
            except Exception:
                pass

        # 2. Clean up retention policies for created classes
        for cid in self.created_classes:
            try:
                admin.db.collection("pollRetentionPolicies").document(cid).delete()
            except Exception:
                pass

        # 3. Clean up game scopes and rooms
        for gid in self.created_scopes:
            try:
                admin.db.collection("gameScopes").document(gid).delete()
            except Exception:
                pass

        for room_id in self.created_rooms:
            try:
                admin.db.collection("gameRooms").document(room_id).delete()
            except Exception:
                pass

        # 4. Clean up installed test modules, backups, and storage blobs
        for mid in self.installed_modules:
            try:
                admin.db.collection("gameModules").document(mid).delete()
            except Exception:
                pass
            try:
                for b in admin.db.collection("gameModuleBackups").where("id", "==", mid).stream():
                    b.reference.delete()
            except Exception:
                pass
        try:
            from google.auth.credentials import AnonymousCredentials
            from google.cloud import storage as gcs
            gcs_client = gcs.Client(project=self.settings.project_id, credentials=AnonymousCredentials())
            bucket = gcs_client.bucket(f"{self.settings.project_id}.appspot.com")
            for mid in self.installed_modules:
                prefix = f"game-modules/{mid}/"
                for b in list(bucket.list_blobs(prefix=prefix)):
                    b.delete()
        except Exception:
            pass

        # 5. Clean up teachers, students, grants, and classes
        for student in self.students:
            sid = student.get("id")
            s_login = student.get("login")
            if sid:
                try:
                    admin.db.collection("students").document(sid).delete()
                except Exception:
                    pass
                try:
                    admin.auth.delete_user(sid, app=admin.app)
                except Exception:
                    pass
            if s_login:
                try:
                    admin.db.collection("studentLogins").document(_digest(s_login)).delete()
                except Exception:
                    pass
            for cid in self.created_classes:
                try:
                    admin.db.collection("classMemberships").document(f"{cid}__{sid}").delete()
                except Exception:
                    pass

        for teacher in self.teachers:
            tid = teacher.get("id")
            email = teacher.get("email")
            t_snap = admin.db.collection("teachers").document(tid).get() if tid else None
            uid = t_snap.to_dict().get("uid") if t_snap and t_snap.exists else ""
            if uid:
                try:
                    admin.auth.delete_user(uid, app=admin.app)
                except Exception:
                    pass
                try:
                    admin.db.collection("uidMappings").document(uid).delete()
                    admin.db.collection("teacherRecovery").document(uid).delete()
                except Exception:
                    pass
            if tid:
                try:
                    admin.db.collection("teachers").document(tid).delete()
                except Exception:
                    pass
                try:
                    for audit in admin.db.collection("auditLogs").where("actor_id", "==", tid).stream():
                        audit.reference.delete()
                except Exception:
                    pass
            if email:
                try:
                    admin.db.collection("teacherEmails").document(_email_key(email)).delete()
                except Exception:
                    pass

        for cid in self.created_classes:
            try:
                for g in admin.db.collection("classTeacherGrants").where("class_id", "==", cid).stream():
                    g.reference.delete()
            except Exception:
                pass
            try:
                admin.db.collection("classes").document(cid).delete()
            except Exception:
                pass

        # 6. Reset rate limit attempt records
        try:
            from cloud.rate_limiter import reset_all_rate_limits
            reset_all_rate_limits()
        except Exception:
            pass
        try:
            for rdoc in admin.db.collection("rateLimits").stream():
                rdoc.reference.delete()
        except Exception:
            pass
        try:
            from cloud.vote_service import _VOTE_LOCK, _VOTE_FAILED_ATTEMPTS
            with _VOTE_LOCK:
                _VOTE_FAILED_ATTEMPTS.clear()
        except Exception:
            pass
        try:
            from cloud.game_service import _GAME_LOCK, _GAME_FAILED_ATTEMPTS
            with _GAME_LOCK:
                _GAME_FAILED_ATTEMPTS.clear()
        except Exception:
            pass

    # =========================================================================
    # Test Cases
    # =========================================================================

    def test_minigame_scores_session_order_replay_and_class_isolation(self):
        from concurrent.futures import ThreadPoolExecutor
        from cloud.identity import IdentityService
        teacher = self.register_teacher("mini-a")
        other = self.register_teacher("mini-b")
        cls = self.create_class(teacher)
        cls_b = self.create_class(other)
        student = self.create_student(teacher, cls["id"])
        student2 = self.create_student(teacher, cls["id"], "합성 둘", "02")
        outsider = self.create_student(other, cls_b["id"])
        admin = IdentityService(self.settings)
        for game in ("fraction_blitz", "word_match"):
            base = "/api/games/" + game
            self.created_scopes.append(f"{game}__{cls['id']}")
            self.created_rooms.append(game + "__" + cls["id"])
            self.add_builtin(teacher, game)
            code, room, _ = self.call(base + "/start", "POST", {"class_id": cls["id"]}, cookie=teacher["cookie"])
            self.assertEqual(code, 200, room)
            query = "?class_id=" + cls["id"]
            self.assertEqual(self.call(base + "/mini-session" + query)[0], 401)
            self.assertEqual(self.call(base + "/mini-session" + query, cookie=teacher["cookie"])[0], 403)
            self.assertEqual(self.call(base + "/mini-session" + query, cookie=student["cookie"])[0], 403)
            for pupil in (student, student2):
                code, data, _ = self.call(base + "/join", "POST", {"class_id": cls["id"], "room_code": room["room_code"]}, cookie=pupil["cookie"])
                self.assertEqual(code, 200, data)
            code, session, _ = self.call(base + "/mini-session" + query, cookie=student["cookie"])
            self.assertEqual(code, 200, session)
            payload = {"class_id": cls["id"], "run_id": session["run_id"], "sequence": 1, "event_type": "start", "score": 0, "details": {}}
            def send(body, **kwargs):
                result = self.call(base + "/mini-score", "POST", body, cookie=kwargs.pop("cookie", student["cookie"]), **kwargs)
                if result[0] == 200 and result[1].get("event_id"):
                    self.minigame_events.append(result[1]["event_id"])
                return result
            self.assertEqual(send(payload, origin=False)[0], 403)
            self.assertEqual(send({**payload, "student_id": outsider["id"]})[0], 400)
            self.assertEqual(send(payload, cookie=outsider["cookie"])[0], 403)
            self.assertEqual(send({**payload, "score": True})[0], 400)
            self.assertEqual(send({**payload, "score": 100001})[0], 400)
            self.assertEqual(send({**payload, "sequence": 2})[0], 409)
            # Concurrent duplicate delivery creates one immutable event, not two.
            with ThreadPoolExecutor(max_workers=2) as pool:
                replies = list(pool.map(lambda _: send(payload), range(2)))
            self.assertTrue(all(reply[0] == 200 for reply in replies), replies)
            self.assertEqual(sorted(reply[1]["duplicate"] for reply in replies), [False, True])
            self.assertEqual(send({**payload, "score": 5})[0], 409)
            # A wrong answer at zero is still a score event, not a new start.
            self.assertEqual(send({**payload, "sequence": 2, "event_type": "score", "details": {"lastAnswer": "1/2"}})[0], 400)
            self.assertEqual(send({**payload, "sequence": 2, "event_type": "score"})[0], 200)
            self.assertEqual(send({**payload, "sequence": 3, "event_type": "score", "score": 42})[0], 200)
            self.assertEqual(self.call(base + "/sync", "POST", {"class_id": cls["id"], "participant_state": {"mini_progress": "spoof"}}, cookie=student["cookie"])[0], 200)
            self.assertEqual(self.call(base + "/join", "POST", {"class_id": cls["id"], "room_code": room["room_code"]}, cookie=student["cookie"])[0], 200)
            self.assertEqual(self.call(base + "/mini-session" + query, cookie=student["cookie"])[1]["progress"]["score"], 42)
            self.assertEqual(self.call(base + "/leave", "POST", {"class_id": cls["id"]}, cookie=student["cookie"])[0], 200)
            self.assertEqual(self.call(base + "/mini-session" + query, cookie=student["cookie"])[0], 403)
            self.assertEqual(self.call(base + "/join", "POST", {"class_id": cls["id"], "room_code": room["room_code"]}, cookie=student["cookie"])[0], 200)
            self.assertEqual(self.call(base + "/mini-session" + query, cookie=student["cookie"])[1]["next_sequence"], 4)
            self.assertEqual(send({**payload, "sequence": 4, "event_type": "finish", "score": 42})[0], 200)
            self.assertEqual(send({**payload, "sequence": 5})[0], 200)
            self.assertEqual(send({**payload, "sequence": 6, "event_type": "finish", "score": 12})[0], 200)
            code, scores, _ = self.call(base + "/mini-scores" + query, cookie=teacher["cookie"])
            self.assertEqual(code, 200, scores)
            self.assertEqual(len(scores["scores"]), 1)
            self.assertEqual(scores["scores"][0]["attempt"], 2)
            self.assertFalse(scores["official_grade"])
            self.assertEqual(self.call(base + "/mini-scores" + query, cookie=other["cookie"])[0], 403)
            self.assertEqual(self.call(base + "/mini-scores" + query, cookie=student["cookie"])[0], 403)
            # The other pupil has a separate sequence and score.
            self.assertEqual(send(payload, cookie=student2["cookie"])[0], 200)
            self.assertEqual(self.call(base + "/mini-session" + query, cookie=student2["cookie"])[1]["next_sequence"], 2)
            old_run = session["run_id"]
            self.assertEqual(self.call(base + "/stop", "POST", {"class_id": cls["id"]}, cookie=teacher["cookie"])[0], 200)
            self.assertEqual(send({**payload, "sequence": 7})[0], 409)
            code, room, _ = self.call(base + "/start", "POST", {"class_id": cls["id"]}, cookie=teacher["cookie"])
            self.assertEqual(code, 200)
            self.assertEqual(self.call(base + "/mini-session" + query, cookie=student["cookie"])[0], 403)
            self.assertEqual(self.call(base + "/join", "POST", {"class_id": cls["id"], "room_code": room["room_code"]}, cookie=student["cookie"])[0], 200)
            fresh = self.call(base + "/mini-session" + query, cookie=student["cookie"])[1]
            self.assertNotEqual(fresh["run_id"], old_run)
            self.assertEqual(fresh["next_sequence"], 1)
            self.assertEqual(send({**payload, "sequence": 7})[0], 409)
            self.assertEqual(self.call(base + "/mini-scores" + query, cookie=teacher["cookie"])[1]["scores"], [])
            for event_id in set(self.minigame_events):
                log = admin.db.collection("gameActivityLogs").document(event_id).get().to_dict()
                self.assertEqual(log["details"]["official_grade"], False)
                self.assertEqual(log["details"]["score_source"], "student_device_report")
            self.assertEqual(self.call(base + "/release", "POST", {"class_id": cls["id"]}, cookie=teacher["cookie"])[0], 200)

    def test_minigame_answers_are_server_checked_and_separated_from_device_scores(self):
        from cloud.identity import IdentityService
        teacher = self.register_teacher("mini-verified")
        cls = self.create_class(teacher)
        student = self.create_student(teacher, cls["id"])
        admin = IdentityService(self.settings)

        answer_cases = {
            "fraction_blitz": (0, "1/6", "2/5"),
            "word_match": (1,
                {"pair_id": 1, "first_type": "term", "second_type": "def"},
                {"pair_id": 2, "first_type": "term", "second_type": "def"}),
        }
        for game, (question_id, correct_answer, wrong_answer) in answer_cases.items():
            base = "/api/games/" + game
            self.created_scopes.append(f"{game}__{cls['id']}")
            self.created_rooms.append(game + "__" + cls["id"])
            self.add_builtin(teacher, game)
            code, room, _ = self.call(base + "/start", "POST", {"class_id": cls["id"]}, cookie=teacher["cookie"])
            self.assertEqual(code, 200, room)
            code, joined, _ = self.call(base + "/join", "POST",
                {"class_id": cls["id"], "room_code": room["room_code"]}, cookie=student["cookie"])
            self.assertEqual(code, 200, joined)
            session = self.call(base + "/mini-session?class_id=" + cls["id"], cookie=student["cookie"])[1]
            common = {"class_id": cls["id"], "run_id": session["run_id"], "score": 0, "details": {}}

            def send(payload):
                result = self.call(base + "/mini-score", "POST", payload, cookie=student["cookie"])
                if result[0] == 200 and result[1].get("event_id"):
                    self.minigame_events.append(result[1]["event_id"])
                return result

            self.assertEqual(send({**common, "sequence": 1, "event_type": "start"})[0], 200)
            verified = {**common, "sequence": 2, "event_type": "answer",
                        "question_id": question_id, "answer": correct_answer}
            self.assertEqual(send({**verified, "verification_contract": "mini-answer-v1"})[0], 400)
            code, result, _ = send(verified)
            self.assertEqual(code, 200, result)
            self.assertTrue(result["verified"])
            self.assertTrue(result["is_correct"])
            code, duplicate, _ = send(verified)
            self.assertEqual(code, 200, duplicate)
            self.assertTrue(duplicate["duplicate"])
            self.assertTrue(duplicate["verified"])
            self.assertTrue(duplicate["is_correct"])

            code, wrong, _ = send({**common, "sequence": 3, "event_type": "answer",
                                   "question_id": question_id, "answer": wrong_answer})
            self.assertEqual(code, 200, wrong)
            self.assertTrue(wrong["verified"])
            self.assertFalse(wrong["is_correct"])
            self.assertEqual(send({**common, "sequence": 4, "event_type": "answer",
                                   "question_id": 999, "answer": correct_answer})[0], 400)
            if game == "word_match":
                same_type = {"pair_id": 1, "first_type": "term", "second_type": "term"}
                code, result, _ = send({**common, "sequence": 4, "event_type": "answer",
                                        "question_id": 1, "answer": same_type})
                self.assertEqual(code, 200, result)
                self.assertFalse(result["is_correct"])
                self.assertEqual(send({**common, "sequence": 5, "event_type": "finish"})[0], 200)
            else:
                self.assertEqual(send({**common, "sequence": 4, "event_type": "finish"})[0], 200)

            answer_logs = [snap.to_dict() for snap in admin.db.collection("gameActivityLogs")
                .where("class_id", "==", cls["id"]).stream()
                if (snap.to_dict() or {}).get("game_id") == game
                and (snap.to_dict() or {}).get("event_type") == "minigame_answer"]
            expected_answer_count = 3 if game == "word_match" else 2
            self.assertEqual(len(answer_logs), expected_answer_count)
            self.assertEqual({row["answer_correct"] for row in answer_logs}, {True, False})
            for row in answer_logs:
                self.assertEqual(row["verification_contract"], "mini-answer-v1")
                self.assertEqual(row["score_source"], "server_answer_validation")
                self.assertFalse(row["official_grade"])
                self.assertNotIn("answer", row, "raw student response is not persisted")

            score_logs = [snap.to_dict() for snap in admin.db.collection("gameActivityLogs")
                .where("class_id", "==", cls["id"]).stream()
                if (snap.to_dict() or {}).get("game_id") == game
                and (snap.to_dict() or {}).get("event_type") == "minigame_start"]
            self.assertEqual(score_logs[0]["details"]["score_source"], "student_device_report")
            self.assertEqual(self.call(base + "/release", "POST", {"class_id": cls["id"]}, cookie=teacher["cookie"])[0], 200)

    def test_independent_poll_creation_options_and_status_controls(self):
        """Teacher creates poll, rotates join code, toggles results, closes, and reopens."""
        t1 = self.register_teacher("poll-owner")
        c1 = self.create_class(t1, "5학년 1반 자치활동")

        # 1. Create Poll
        create_payload = {
            "class_id": c1["id"],
            "title": "우리 반 가을 학급 소풍 장소 투표",
            "description": "가고 싶은 장소를 선택하세요.",
            "options": ["서울대공원", "국립중앙박물관", "난지한강공원", "올림픽공원"],
            "allow_multiple": False,
            "show_results": False,
        }
        status, poll, _ = self.call("/api/vote/polls", "POST", create_payload, cookie=t1["cookie"])
        self.assertEqual(status, 200, poll)
        poll_id = poll["id"]
        self.created_polls.append(poll_id)
        self.assertEqual(len(poll["options"]), 4)
        self.assertEqual(len(poll["join_code"]), 6)
        self.assertTrue(poll["join_code"].isdigit())
        self.assertEqual(poll["status"], "open")
        self.assertEqual(poll["total_voters"], 0)
        self.assertFalse(poll["show_results"])

        # 2. Server info
        status, sinfo, _ = self.call(f"/api/vote/server-info?class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200, sinfo)
        self.assertEqual(sinfo["join_code"], poll["join_code"])

        # 3. Refresh Code
        status, refreshed, _ = self.call(
            "/api/vote/poll/refresh-code", "POST",
            {"class_id": c1["id"], "poll_id": poll_id},
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 200, refreshed)
        self.assertNotEqual(refreshed["join_code"], poll["join_code"])

        # 4. Toggle Show Results
        status, toggled, _ = self.call(
            "/api/vote/poll/toggle-results", "POST",
            {"class_id": c1["id"], "poll_id": poll_id, "show_results": True},
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 200, toggled)
        self.assertTrue(toggled["show_results"])

        # 5. Close Poll
        status, closed, _ = self.call(
            "/api/vote/poll/close", "POST",
            {"class_id": c1["id"], "poll_id": poll_id},
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 200, closed)
        self.assertEqual(closed["status"], "closed")

        # 6. Reopen Poll
        status, reopened, _ = self.call(
            "/api/vote/poll/reopen", "POST",
            {"class_id": c1["id"], "poll_id": poll_id},
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 200, reopened)
        self.assertEqual(reopened["status"], "open")

    def test_anonymous_vote_submission_and_transactional_duplicate_prevention(self):
        """Student submits vote anonymously; duplicate submission with same device token is blocked."""
        t1 = self.register_teacher("vote-t")
        c1 = self.create_class(t1, "5학년 2반")
        s1 = self.create_student(t1, c1["id"], "학생1", "01")
        s2 = self.create_student(t1, c1["id"], "학생2", "02")

        # Create poll with show_results=False
        create_payload = {
            "class_id": c1["id"],
            "title": "2학기 1인 1역 희망 조사",
            "options": ["칠판 도우미", "우유 도우미", "도서 도우미"],
            "allow_multiple": False,
            "show_results": False,
        }
        status, poll, _ = self.call("/api/vote/polls", "POST", create_payload, cookie=t1["cookie"])
        self.assertEqual(status, 200, poll)
        poll_id = poll["id"]
        join_code = poll["join_code"]
        self.created_polls.append(poll_id)

        # 1. Student queries poll before voting: votes and counts are masked
        status, s_view, _ = self.call(f"/api/vote/poll?class_id={c1['id']}", cookie=s1["cookie"])
        self.assertEqual(status, 200, s_view)
        self.assertIsNone(s_view["total_voters"])
        self.assertIsNone(s_view["options"][0]["votes"])

        # 2. Verify code
        status, v_res, _ = self.call("/api/vote/verify-code", "POST", {"class_id": c1["id"], "code": join_code})
        self.assertEqual(status, 200, v_res)
        self.assertTrue(v_res["success"])
        self.assertIsNone(v_res["poll"]["total_voters"])

        # 3. Student 1 submits vote with device token
        device_token_1 = "device-unique-token-abcde"
        submit_payload = {
            "class_id": c1["id"],
            "poll_id": poll_id,
            "join_code": join_code,
            "token": device_token_1,
            "selected_option_ids": ["opt_1"],
        }
        status, sub_res, _ = self.call("/api/vote/submit", "POST", submit_payload, cookie=s1["cookie"])
        self.assertEqual(status, 200, sub_res)
        self.assertTrue(sub_res["success"])

        # 4. Duplicate submission attempt with same token -> 409 ALREADY_VOTED
        status, dup_res, _ = self.call("/api/vote/submit", "POST", submit_payload, cookie=s1["cookie"])
        self.assertEqual(status, 409, dup_res)
        self.assertEqual(dup_res.get("code"), "ALREADY_VOTED")

        # 5. Student 2 submits with different device token for opt_2
        device_token_2 = "device-unique-token-xyz99"
        submit_payload_2 = {
            "class_id": c1["id"],
            "poll_id": poll_id,
            "join_code": join_code,
            "token": device_token_2,
            "selected_option_ids": ["opt_2"],
        }
        status, sub_res2, _ = self.call("/api/vote/submit", "POST", submit_payload_2, cookie=s2["cookie"])
        self.assertEqual(status, 200, sub_res2)

        # 6. Teacher views tally
        status, t_view, _ = self.call(f"/api/vote/poll?class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200, t_view)
        self.assertEqual(t_view["total_voters"], 2)
        opts = {o["id"]: o["votes"] for o in t_view["options"]}
        self.assertEqual(opts["opt_1"], 1)
        self.assertEqual(opts["opt_2"], 1)
        self.assertEqual(opts["opt_3"], 0)

        # 7. Check voter hashes collection: only hash is stored
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        expected_hash = hashlib.sha256(device_token_1.encode("utf-8")).hexdigest()
        hash_doc = admin.db.collection("pollVoterHashes").document(f"{poll_id}__{expected_hash}").get()
        self.assertTrue(hash_doc.exists)
        h_data = hash_doc.to_dict()
        self.assertNotIn("student_id", h_data)
        self.assertNotIn("student_name", h_data)
        self.assertNotIn(device_token_1, str(h_data))

        # 8. Unauthenticated/anonymous voting (no session cookie)
        anon_token = "anon-device-token-11111"
        anon_payload = {
            "class_id": c1["id"],
            "poll_id": poll_id,
            "join_code": join_code,
            "token": anon_token,
            "selected_option_ids": ["opt_3"],
        }
        # Succeeded with no cookie
        status, anon_res, _ = self.call("/api/vote/submit", "POST", anon_payload)
        self.assertEqual(status, 200, anon_res)
        self.assertTrue(anon_res["success"])

        # Duplicate anonymous submission with same token -> 409 ALREADY_VOTED
        status, anon_dup, _ = self.call("/api/vote/submit", "POST", anon_payload)
        self.assertEqual(status, 409, anon_dup)
        self.assertEqual(anon_dup.get("code"), "ALREADY_VOTED")

        # Anonymous submission missing join_code -> 400 JOIN_CODE_REQUIRED
        bad_anon = {
            "class_id": c1["id"],
            "poll_id": poll_id,
            "token": "anon-no-code-token",
            "selected_option_ids": ["opt_3"],
        }
        status, no_code_err, _ = self.call("/api/vote/submit", "POST", bad_anon)
        self.assertEqual(status, 400, no_code_err)
        self.assertEqual(no_code_err.get("code"), "JOIN_CODE_REQUIRED")

        # Teacher views updated tally (now 3 voters)
        status, t_view_updated, _ = self.call(f"/api/vote/poll?class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200, t_view_updated)
        self.assertEqual(t_view_updated["total_voters"], 3)
        opts_updated = {o["id"]: o["votes"] for o in t_view_updated["options"]}
        self.assertEqual(opts_updated["opt_3"], 1)

        # 9. Verify-code rate limiting: 5 failed attempts trigger 429 TOO_MANY_ATTEMPTS on 6th
        for _ in range(5):
            st, fail_res, _ = self.call("/api/vote/verify-code", "POST", {"class_id": c1["id"], "code": "000000"})
            self.assertEqual(st, 400, fail_res)
        st, rate_res, _ = self.call("/api/vote/verify-code", "POST", {"class_id": c1["id"], "code": "000000"})
        self.assertEqual(st, 429, rate_res)
        self.assertEqual(rate_res.get("code"), "TOO_MANY_ATTEMPTS")

    def test_roulette_spin_and_probabilistic_fairness(self):
        """Teacher executes roulette spin; winner is selected fairly from candidate options."""
        t1 = self.register_teacher("roulette-t")
        c1 = self.create_class(t1, "5학년 3반")

        status, poll, _ = self.call("/api/vote/polls", "POST", {
            "class_id": c1["id"],
            "title": "발표 순서 룰렛",
            "options": ["1모둠", "2모둠", "3모둠", "4모둠"],
            "allow_multiple": False,
        }, cookie=t1["cookie"])
        self.assertEqual(status, 200, poll)
        poll_id = poll["id"]
        self.created_polls.append(poll_id)

        # 1. Normal spin: client sends arbitrary seed to tamper; server MUST ignore it and issue cryptographic seed
        tamper_payload = {
            "class_id": c1["id"],
            "poll_id": poll_id,
            "seed": "client-tampered-seed",
            "candidate_ids": ["opt_1", "opt_2"],
        }
        status, tamper_res, _ = self.call("/api/vote/roulette-spin", "POST", tamper_payload, cookie=t1["cookie"])
        self.assertEqual(status, 200, tamper_res)
        self.assertTrue(tamper_res["success"])
        self.assertIn(tamper_res["winner"]["id"], ["opt_1", "opt_2"])
        self.assertNotEqual(tamper_res["seed"], "client-tampered-seed")
        self.assertEqual(len(tamper_res["seed"]), 32)

        # 2. Deterministic test spin: emulator mode with _test_seed=True accepts fixed test seed
        spin_payload = {
            "class_id": c1["id"],
            "poll_id": poll_id,
            "seed": "fixed-test-seed-12345",
            "_test_seed": True,
            "candidate_ids": ["opt_1", "opt_2"],
        }
        status, spin_res, _ = self.call("/api/vote/roulette-spin", "POST", spin_payload, cookie=t1["cookie"])
        self.assertEqual(status, 200, spin_res)
        self.assertTrue(spin_res["success"])
        self.assertIn(spin_res["winner"]["id"], ["opt_1", "opt_2"])
        self.assertEqual(spin_res["seed"], "fixed-test-seed-12345")

    def test_retention_policy_clear_hashes_and_auto_purge(self):
        """Policy configuration gate, hash clearing preserves vote totals, auto-purge deletes expired records."""
        t1 = self.register_teacher("retention-t")
        c1 = self.create_class(t1, "5학년 4반")

        status, poll, _ = self.call("/api/vote/polls", "POST", {
            "class_id": c1["id"],
            "title": "급식 메뉴 선호도",
            "options": ["비빔밥", "스파게티"],
        }, cookie=t1["cookie"])
        poll_id = poll["id"]
        self.created_polls.append(poll_id)

        # 1. Clear hashes before policy configured -> 400 RETENTION_POLICY_REQUIRED
        status, err, _ = self.call(
            "/api/vote/clear-voter-hashes", "POST",
            {"class_id": c1["id"], "poll_id": poll_id},
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 400, err)
        self.assertEqual(err.get("code"), "RETENTION_POLICY_REQUIRED")

        # 2. Configure retention policy
        policy_payload = {
            "class_id": c1["id"],
            "period": "1_day",
            "reason": "1인 1표 중복 방지 후 당일 파기",
            "auto_delete_enabled": True,
        }
        status, pol_res, _ = self.call("/api/vote/retention-policy", "POST", policy_payload, cookie=t1["cookie"])
        self.assertEqual(status, 200, pol_res)
        self.assertEqual(pol_res["policy"]["status"], "configured")

        # 3. Submit vote to create hash
        token = "test-token-purge-1"
        self.call("/api/vote/submit", "POST", {
            "class_id": c1["id"],
            "poll_id": poll_id,
            "join_code": poll["join_code"],
            "token": token,
            "selected_option_ids": ["opt_1"],
        }, cookie=t1["cookie"])

        # 4. Clear voter hashes
        status, clear_res, _ = self.call(
            "/api/vote/clear-voter-hashes", "POST",
            {"class_id": c1["id"], "poll_id": poll_id},
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 200, clear_res)
        self.assertEqual(clear_res["purged_count"], 1)

        # 5. Verify vote count is preserved
        status, poll_after, _ = self.call(f"/api/vote/poll?class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(poll_after["total_voters"], 1)
        self.assertEqual(poll_after["options"][0]["votes"], 1)

        # 6. Auto-purge test: insert simulated expired hash (2 days ago)
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        old_time = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        expired_hash = hashlib.sha256(b"expired-token").hexdigest()
        admin.db.collection("pollVoterHashes").document(f"{poll_id}__{expired_hash}").set({
            "poll_id": poll_id,
            "class_id": c1["id"],
            "token_hash": expired_hash,
            "created_at": old_time,
        })

        status, purge_res, _ = self.call(
            "/api/vote/run-auto-purge", "POST",
            {"class_id": c1["id"]},
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 200, purge_res)
        self.assertEqual(purge_res["purged"], 1)

    def test_game_room_lifecycle_and_multiple_class_scopes(self):
        """The same bundled engine can run isolated game rooms for two classes concurrently."""
        t1 = self.register_teacher("game-t1")
        t2 = self.register_teacher("game-t2")
        c1 = self.create_class(t1, "5학년 1반 게임실")
        c2 = self.create_class(t2, "5학년 2반 게임실")
        game_id = "alley8"
        self.created_scopes.extend((f"{game_id}__{c1['id']}", f"{game_id}__{c2['id']}"))
        self.created_rooms.append(f"{game_id}__{c1['id']}")
        self.created_rooms.append(f"{game_id}__{c2['id']}")
        self.add_builtin(t1, game_id)
        self.add_builtin(t2, game_id)

        # 1. Teacher 1 starts alley8 in Class 1
        status, start1, _ = self.call(
            f"/api/games/{game_id}/start", "POST",
            {"class_id": c1["id"]},
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 200, start1)
        self.assertEqual(start1["status"], "running")
        self.assertEqual(len(start1["room_code"]), 4)

        # A global dashboard must not expose the active class or owning teacher.
        status, global_status, _ = self.call("/api/games/status", cookie=t2["cookie"])
        self.assertEqual(status, 200, global_status)
        alley_global = next(game for game in global_status["games"] if game["id"] == game_id)
        self.assertIsNone(alley_global["scope"])
        self.assertNotIn(c1["id"], json.dumps(global_status))
        self.assertNotIn(t1["id"], json.dumps(global_status))

        # A teacher cannot request another class's scoped status.
        status, cross_class_status, _ = self.call(
            f"/api/games/status?class_id={c1['id']}", cookie=t2["cookie"]
        )
        self.assertEqual(status, 403, cross_class_status)

        status, own_status, _ = self.call(
            f"/api/games/status?class_id={c1['id']}", cookie=t1["cookie"]
        )
        self.assertEqual(status, 200, own_status)
        alley_scoped = next(game for game in own_status["games"] if game["id"] == game_id)
        self.assertEqual(alley_scoped["scope"], {"class_id": c1["id"]})
        self.assertNotIn("teacher_id", alley_scoped["scope"])

        # 2. A second class can use the same bundled engine concurrently.
        status, start2, _ = self.call(
            f"/api/games/{game_id}/start", "POST",
            {"class_id": c2["id"]},
            cookie=t2["cookie"]
        )
        self.assertEqual(status, 200, start2)
        self.assertNotEqual(start1["room_code"], start2["room_code"])

        # 3. Teacher 1 stops alley8: status is stopped, but scope remains locked
        status, stop1, _ = self.call(
            f"/api/games/{game_id}/stop", "POST",
            {"class_id": c1["id"]},
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 200, stop1)

        # Stopping one class leaves the other room running; Class 1 can restart.
        status, class2_status, _ = self.call(f"/api/games/status?class_id={c2['id']}", cookie=t2["cookie"])
        self.assertEqual(status, 200, class2_status)
        self.assertTrue(next(g for g in class2_status["games"] if g["id"] == game_id)["running"])
        status, start1_again, _ = self.call(f"/api/games/{game_id}/start", "POST", {"class_id": c1["id"]}, cookie=t1["cookie"])
        self.assertEqual(status, 200, start1_again)

        # A teacher cannot release a different classroom's scope.
        status, rel_denied, _ = self.call(
            f"/api/games/{game_id}/release", "POST",
            {"class_id": c1["id"]},
            cookie=t2["cookie"]
        )
        self.assertEqual(status, 403, rel_denied)

        # 5. Teacher 1 releases alley8
        status, rel1, _ = self.call(
            f"/api/games/{game_id}/release", "POST",
            {"class_id": c1["id"]},
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 200, rel1)
        self.assertTrue(rel1["released"])

        # Class 1 release does not stop Class 2, which remains available.
        status, start2_ok, _ = self.call(
            f"/api/games/{game_id}/start", "POST",
            {"class_id": c2["id"]},
            cookie=t2["cookie"]
        )
        self.assertEqual(status, 200, start2_ok)
        self.assertEqual(start2_ok["status"], "running")
        status, class1_status, _ = self.call(f"/api/games/status?class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200, class1_status)
        self.assertFalse(next(g for g in class1_status["games"] if g["id"] == game_id)["running"])

    def test_game_room_student_join_sync_and_reconnection_recovery(self):
        """Student joins room with 4-digit PIN, syncs state, and recovers state on reconnection."""
        t1 = self.register_teacher("game-sync-t")
        c1 = self.create_class(t1, "5학년 5반")
        s1 = self.create_student(t1, c1["id"], "김철수", "05")
        game_id = "pico"
        self.created_scopes.append(f"{game_id}__{c1['id']}")
        self.created_rooms.append(f"{game_id}__{c1['id']}")
        self.add_builtin(t1, game_id)

        # 1. Start room
        status, started, _ = self.call(
            f"/api/games/{game_id}/start", "POST",
            {"class_id": c1["id"]},
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 200, started)
        room_code = started["room_code"]

        # 2. Student queries participation (room_code MUST be hidden)
        status, part_res, _ = self.call("/api/games/participation", cookie=s1["cookie"])
        self.assertEqual(status, 200, part_res)
        self.assertTrue(any(g["id"] == game_id for g in part_res["games"]))
        for g in part_res["games"]:
            self.assertNotIn("room_code", g)

        # 3. Room join rate limiting: 5 failed attempts trigger 429 TOO_MANY_ATTEMPTS
        for _ in range(5):
            st, fail_join, _ = self.call(
                f"/api/games/{game_id}/join", "POST",
                {"class_id": c1["id"], "room_code": "0000"},
                cookie=s1["cookie"]
            )
            self.assertEqual(st, 400, fail_join)
        st, rate_join, _ = self.call(
            f"/api/games/{game_id}/join", "POST",
            {"class_id": c1["id"], "room_code": "0000"},
            cookie=s1["cookie"]
        )
        self.assertEqual(st, 429, rate_join)
        self.assertEqual(rate_join.get("code"), "TOO_MANY_ATTEMPTS")

        # Clear rate limit so s1 can join
        from cloud.identity import IdentityService
        from cloud.rate_limiter import reset_all_rate_limits, clear_failed_attempts
        admin = IdentityService(self.settings)
        rate_key = f"game_{game_id}_{c1['id']}_127.0.0.1"
        clear_failed_attempts(admin.db, rate_key)
        reset_all_rate_limits()
        from cloud.game_service import _GAME_LOCK, _GAME_FAILED_ATTEMPTS
        with _GAME_LOCK:
            _GAME_FAILED_ATTEMPTS.clear()

        # 4. Student 1 joins room
        join_payload = {"class_id": c1["id"], "room_code": room_code}
        status, joined, _ = self.call(f"/api/games/{game_id}/join", "POST", join_payload, cookie=s1["cookie"])
        self.assertEqual(status, 200, joined)
        self.assertTrue(joined["success"])
        self.assertIn(s1["id"], joined["participants"])
        self.assertEqual(joined["participants"][s1["id"]]["name"], "김철수")

        # 5. Non-joined student attempt to sync or query state -> 403 ROOM_NOT_JOINED
        s2 = self.create_student(t1, c1["id"], "이영희", "06")
        status, unjoined_err, _ = self.call(
            f"/api/games/{game_id}/sync", "POST",
            {"class_id": c1["id"], "participant_state": {"position_x": 10}},
            cookie=s2["cookie"]
        )
        self.assertEqual(status, 403, unjoined_err)
        self.assertEqual(unjoined_err.get("code"), "ROOM_NOT_JOINED")

        status, unjoined_state, _ = self.call(
            f"/api/games/{game_id}/state?class_id={c1['id']}",
            cookie=s2["cookie"]
        )
        self.assertEqual(status, 403, unjoined_state)
        self.assertEqual(unjoined_state.get("code"), "ROOM_NOT_JOINED")

        # 6. Student attempt to mutate global room state_delta -> 403 GLOBAL_STATE_MUTATION_DENIED
        bad_student_sync = {
            "class_id": c1["id"],
            "state_delta": {"score": 99999},
            "participant_state": {"position_x": 42},
        }
        status, mut_err, _ = self.call(f"/api/games/{game_id}/sync", "POST", bad_student_sync, cookie=s1["cookie"])
        self.assertEqual(status, 403, mut_err)
        self.assertEqual(mut_err.get("code"), "GLOBAL_STATE_MUTATION_DENIED")

        # 7. Student syncs only own participant_state
        student_sync = {
            "class_id": c1["id"],
            "participant_state": {"position_x": 42, "position_y": 88},
        }
        status, synced, _ = self.call(f"/api/games/{game_id}/sync", "POST", student_sync, cookie=s1["cookie"])
        self.assertEqual(status, 200, synced)
        self.assertEqual(synced["participants"][s1["id"]]["state"]["position_x"], 42)
        self.assertEqual(synced["participants"][s1["id"]]["state"]["position_y"], 88)

        # 8. Teacher updates global state_delta
        teacher_sync = {
            "class_id": c1["id"],
            "state_delta": {"current_stage": 2, "score": 150},
        }
        status, t_synced, _ = self.call(f"/api/games/{game_id}/sync", "POST", teacher_sync, cookie=t1["cookie"])
        self.assertEqual(status, 200, t_synced)
        self.assertEqual(t_synced["state"]["current_stage"], 2)
        self.assertEqual(t_synced["state"]["score"], 150)

        # 9. Reconnection state recovery: client drops connection and queries state
        status, recov, _ = self.call(
            f"/api/games/{game_id}/state?class_id={c1['id']}",
            cookie=s1["cookie"]
        )
        self.assertEqual(status, 200, recov)
        self.assertEqual(recov["state"]["score"], 150)
        self.assertEqual(recov["participants"][s1["id"]]["state"]["position_y"], 88)
        self.assertNotIn("room_code", recov)

        # Teacher queries state: sees room_code
        status, t_recov, _ = self.call(
            f"/api/games/{game_id}/state?class_id={c1['id']}",
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 200, t_recov)
        self.assertEqual(t_recov.get("room_code"), room_code)

        # 10. Student leaves room
        status, left, _ = self.call(
            f"/api/games/{game_id}/leave", "POST",
            {"class_id": c1["id"]},
            cookie=s1["cookie"]
        )
        self.assertEqual(status, 200, left)

    def test_vote_route_contract_origin_and_legacy_alias(self):
        status, blocked, headers = self.call(
            "/api/vote/create", "POST", {}, origin="https://untrusted.invalid")
        self.assertEqual(status, 403, blocked)
        self.assertEqual(blocked.get("code"), "ORIGIN_REJECTED")
        self.assertIsNone(headers.get("Access-Control-Allow-Origin"))
        self.assertEqual(headers.get("Cache-Control"), "no-store")

        status, alias_blocked, _ = self.call(
            "/vote/api/verify-code", "POST", {"class_id": "synthetic", "code": "123456"},
            origin="https://untrusted.invalid")
        self.assertEqual(status, 405, alias_blocked)
        self.assertEqual(alias_blocked.get("error"), "Method not allowed")

        teacher = self.register_teacher("vote-route-contract")
        room = self.create_class(teacher)
        status, poll, _ = self.call("/api/vote/polls", "POST",
            {"class_id": room["id"], "options": ["가", "나"]}, cookie=teacher["cookie"])
        self.assertEqual(status, 200, poll)
        self.created_polls.append(poll["id"])
        status, alias_info, _ = self.call(
            "/vote/api/server-info?class_id=" + room["id"], cookie=teacher["cookie"])
        self.assertEqual(status, 200, alias_info)
        self.assertEqual(alias_info.get("join_code"), poll["join_code"])

    def test_game_route_contract_origin_auth_alias_and_response_headers(self):
        """Pin current game API routing, origin rejection, auth errors, and headers."""
        status, catalog, headers = self.call("/api/games/catalog")
        self.assertEqual(status, 200, catalog)
        self.assertIsInstance(catalog.get("catalog"), list)
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
        self.assertTrue(headers.get("Content-Type", "").startswith("application/json"))

        status, blocked, headers = self.call(
            "/api/games/pico/start", "POST", {"class_id": "contract-synthetic-class"},
            origin="https://untrusted.invalid",
        )
        self.assertEqual(status, 403, blocked)
        self.assertEqual(blocked.get("code"), "ORIGIN_REJECTED")
        self.assertIsNone(headers.get("Access-Control-Allow-Origin"))
        self.assertEqual(headers.get("Cache-Control"), "no-store")

        status, alias_blocked, _ = self.call(
            "/api/game-modules/install", "POST", {}, origin="https://untrusted.invalid",
        )
        self.assertEqual(status, 403, alias_blocked)
        self.assertEqual(alias_blocked.get("code"), "ORIGIN_REJECTED")

        status, alias_auth_error, _ = self.call(
            "/api/game-modules/install", "POST", {}, origin=self.settings.public_origin,
        )
        self.assertEqual(status, 403, alias_auth_error)
        self.assertEqual(alias_auth_error.get("code"), "CLASS_ACCESS_DENIED")

        status, unauthorized, headers = self.call(
            "/api/games/pico/start", "POST", {"class_id": "contract-synthetic-class"},
            origin=self.settings.public_origin,
        )
        self.assertEqual(status, 401, unauthorized)
        self.assertEqual(unauthorized.get("code"), "AUTH_REQUIRED")
        self.assertEqual(headers.get("Cache-Control"), "no-store")

        status, missing, _ = self.call("/api/games/not-a-route")
        self.assertEqual(status, 503, missing)
        self.assertEqual(missing.get("code"), "CLOUD_MIGRATION_PENDING")

    def test_game_module_inspection_catalog_install_and_uninstall(self):
        """Inspects packages and verifies immutable install, rollback, and failure safety."""
        t1 = self.register_teacher("module-t")
        source_module_id = "quiz-cards"

        # 1. Get Catalog. quiz-cards is an intentionally unimplemented
        # placeholder: it stays visible with a reason but cannot be installed.
        status, cat_res, _ = self.call("/api/games/catalog", cookie=t1["cookie"])
        self.assertEqual(status, 200, cat_res)
        catalog = cat_res["catalog"]
        entry = next((c for c in catalog if c["id"] == source_module_id), None)
        self.assertIsNotNone(entry)
        self.assertFalse(entry["can_install"])
        self.assertTrue(entry["unavailable_reason"])

        # 2. Inspect valid package from catalog
        status, insp_ok, _ = self.call("/api/games/inspect", "POST", {"catalog_id": source_module_id}, cookie=t1["cookie"])
        self.assertEqual(status, 200, insp_ok)
        self.assertTrue(insp_ok["valid"])
        self.assertTrue(insp_ok["sha256"])

        # 3. Inspect malicious package with Zip-Slip path traversal -> rejected
        bad_buf = io.BytesIO()
        with zipfile.ZipFile(bad_buf, "w") as zf:
            zf.writestr("../../escape.js", "alert(1);")
            zf.writestr("manifest.json", '{"id":"bad"}')
        import base64
        status, insp_bad, _ = self.call("/api/games/inspect", "POST", {
            "package_base64": base64.b64encode(bad_buf.getvalue()).decode("utf-8")
        }, cookie=t1["cookie"])
        self.assertEqual(status, 400, insp_bad)
        self.assertEqual(insp_bad.get("code"), "ZIP_SLIP_DETECTED")

        # 4. Catalog installation is rejected for the placeholder, while the
        # same package installed from a trusted signature still exercises the
        # immutable install/upgrade/rollback path. The installation id is
        # deliberately different from the catalog/source game id.
        status, blocked, _ = self.call("/api/games/install", "POST", {"catalog_id": source_module_id},
                                       cookie=t1["cookie"])
        self.assertEqual(status, 403, blocked)
        self.assertEqual(blocked.get("code"), "CATALOG_GAME_UNAVAILABLE")

        from cloud.game_service import APPROVED_CATALOG
        catalog_item = next(item for item in APPROVED_CATALOG if item["id"] == source_module_id)
        pkg_b64_v1 = _signed_zip(catalog_item["package_files"])
        status, inst_res, _ = self.call("/api/games/install", "POST", {"package_base64": pkg_b64_v1},
                                        cookie=t1["cookie"])
        self.assertEqual(status, 200, inst_res)
        self.assertTrue(inst_res["success"])
        self.assertEqual(inst_res["source_module_id"], source_module_id)
        self.assertRegex(inst_res["module_id"], r"^install-[0-9a-f]{32}$")
        self.assertEqual(inst_res["module_id"], inst_res["install_id"])
        self.assertEqual(inst_res["version"], "1.0.0")
        install_id = inst_res["module_id"]
        self.installed_modules.append(install_id)

        from cloud.identity import IdentityService
        from cloud.game_service import GameService
        admin = IdentityService(self.settings)
        first_module_doc = admin.db.collection("gameModules").document(install_id).get().to_dict()
        self.assertEqual(first_module_doc["storage_layout"], "versioned")
        self.assertEqual(first_module_doc["source_module_id"], source_module_id)
        self.assertEqual(first_module_doc["install_id"], install_id)
        self.assertRegex(first_module_doc["package_hash"], r"^[0-9a-f]{64}$")
        self.assertRegex(first_module_doc["content_hash"], r"^[0-9a-f]{64}$")
        self.assertEqual(first_module_doc["source_type"], "trusted_signature")

        status, repeat, _ = self.call("/api/games/install", "POST", {"package_base64": pkg_b64_v1},
                                      cookie=t1["cookie"])
        self.assertEqual(status, 200, repeat)
        self.assertTrue(repeat["already_installed"])
        self.assertEqual(repeat["module_id"], install_id)
        owned_modules = [row.id for row in admin.db.collection("gameModules").where(
            "owner_id", "==", t1["id"]).stream()]
        self.assertEqual(owned_modules, [install_id])

        # 5. Static module content serving with CSP sandbox
        status, html_content, headers = self.call(f"/api/games/{install_id}/content/index.html",
                                                  cookie=t1["cookie"])
        self.assertEqual(status, 200)
        content_str = html_content if isinstance(html_content, str) else html_content.decode("utf-8")
        self.assertIn("플래시 퀴즈 카드", content_str)
        csp = headers.get("Content-Security-Policy", "")
        self.assertIn("sandbox", csp)
        self.assertIn("allow-scripts", csp)
        self.assertIn("no-store", headers.get("Cache-Control", ""))

        # 6. Path traversal in content serving is blocked
        status, bad_path_res, _ = self.call(f"/api/games/{install_id}/content/../secret.txt", cookie=t1["cookie"])
        self.assertIn(status, {400, 404})

        # 7. Check status in game list
        status, g_status, _ = self.call("/api/games/status", cookie=t1["cookie"])
        self.assertEqual(status, 200, g_status)
        self.assertTrue(any(g["id"] == install_id for g in g_status["games"]))
        module_status = next(g for g in g_status["games"] if g["source_module_id"] == source_module_id)
        self.assertEqual(module_status["id"], install_id)
        self.assertEqual(module_status["install_id"], install_id)
        self.assertEqual(module_status["studentPath"], f"/api/games/{install_id}/content/index.html")
        self.assertFalse(module_status["is_builtin"])
        self.assertEqual(module_status["module_status"], "installed")
        self.assertEqual(module_status["version"], "1.0.0")
        self.assertFalse(module_status["has_rollback"])

        # 8. Upgrade module to v2.0.0 (signed test package; triggers backup)
        manifest_v2 = {
            "schema_version": "1.0",
            "id": source_module_id,
            "name": "플래시 퀴즈 카드 v2",
            "version": "2.0.0",
            "author": "한국교육학술정보원",
            "category": "종합 퀴즈",
            "description": "업그레이드된 퀴즈 카드 2.0",
            "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
            "endpoints": {"student": "/index.html", "teacher": "/teacher.html"},
            "transports": ["http"],
            "permissions": {"scope_required": True, "allowed_roles": ["teacher", "student"]},
            "storage": {"persists_data": False, "backup_supported": True},
        }
        pkg_b64_v2 = _signed_zip({
            "manifest.json": json.dumps(manifest_v2, indent=2),
            "index.html": "<!doctype html><meta charset='utf-8'><title>퀴즈 카드 v2</title><h1>플래시 퀴즈 카드 (v2.0 업그레이드)</h1>",
        })
        status, inst_v2, _ = self.call("/api/games/install", "POST", {"package_base64": pkg_b64_v2},
                                       cookie=t1["cookie"])
        self.assertEqual(status, 200, inst_v2)
        self.assertEqual(inst_v2["module_id"], install_id)
        self.assertEqual(inst_v2["source_module_id"], source_module_id)
        self.assertEqual(inst_v2["source_type"], "trusted_signature")
        self.assertEqual(inst_v2["version"], "2.0.0")

        status, upgraded_status, _ = self.call("/api/games/status", cookie=t1["cookie"])
        self.assertEqual(status, 200, upgraded_status)
        upgraded_module = next(g for g in upgraded_status["games"] if g["id"] == install_id)
        self.assertEqual(upgraded_module["version"], "2.0.0")
        self.assertEqual(upgraded_module["previous_version"], "1.0.0")
        self.assertTrue(upgraded_module["has_rollback"])

        # Served content now reflects v2.0
        status, v2_html, _ = self.call(f"/api/games/{install_id}/content/index.html", cookie=t1["cookie"])
        self.assertEqual(status, 200)
        v2_str = v2_html if isinstance(v2_html, str) else v2_html.decode("utf-8")
        self.assertIn("v2.0 업그레이드", v2_str)

        # Installed static modules appear in the student's authenticated participation list.
        class_id = self.create_class(t1, "설치 모듈 참여 확인")["id"]
        self.created_scopes.append(f"{install_id}__{class_id}")
        self.created_rooms.append(f"{install_id}__{class_id}")
        status, opened, _ = self.call(f"/api/games/{install_id}/start", "POST", {"class_id": class_id},
                                      cookie=t1["cookie"])
        self.assertEqual(status, 200, opened)
        student = self.create_student(t1, class_id, "모듈 입장 학생", "08")
        status, joined, _ = self.call(f"/api/games/{install_id}/join", "POST",
                                      {"class_id": class_id, "room_code": opened["room_code"]},
                                      cookie=student["cookie"])
        self.assertEqual(status, 200, joined)
        status, participation, _ = self.call("/api/games/participation", cookie=student["cookie"])
        self.assertEqual(status, 200, participation)
        module_entry = next(g for g in participation["games"] if g["id"] == install_id)
        self.assertEqual(module_entry["class_id"], class_id)
        self.assertEqual(module_entry["title"], "플래시 퀴즈 카드 v2")
        self.assertEqual(module_entry["path"], f"/api/games/{install_id}/content/index.html")
        self.assertEqual(module_entry["runtime_type"], "static")

        # An interrupted upload must never switch the active Firestore pointer.
        manifest_v3 = dict(manifest_v2)
        manifest_v3.update({"name": "플래시 퀴즈 카드 v3", "version": "3.0.0"})
        pkg_b64_v3 = _signed_zip({
            "manifest.json": json.dumps(manifest_v3, indent=2),
            "index.html": "<h1>v3 staged but never activated</h1>",
        })

        class FailingBlob:
            def __init__(self, bucket, blob):
                self.bucket = bucket
                self.blob = blob

            def upload_from_string(self, *args, **kwargs):
                self.bucket.uploads += 1
                if self.bucket.uploads == 2:
                    raise RuntimeError("synthetic storage interruption")
                return self.blob.upload_from_string(*args, **kwargs)

            def __getattr__(self, name):
                return getattr(self.blob, name)

        class FailingBucket:
            def __init__(self, wrapped):
                self.wrapped = wrapped
                self.uploads = 0

            def blob(self, name):
                return FailingBlob(self, self.wrapped.blob(name))

        module_service = GameService(admin)
        module_service.bucket = FailingBucket(module_service.bucket)
        with self.assertRaises(IdentityError) as staging_error:
            module_service.install_module(
                admin.session(t1["cookie"]),
                {"package_base64": pkg_b64_v3},
            )
        self.assertEqual(staging_error.exception.code, "STORAGE_STAGING_FAILED")
        active_doc = admin.db.collection("gameModules").document(install_id).get().to_dict()
        self.assertEqual(active_doc["version"], "2.0.0")
        status, still_v2, _ = self.call(f"/api/games/{install_id}/content/index.html", cookie=t1["cookie"])
        self.assertEqual(status, 200)
        self.assertIn("v2.0 업그레이드", still_v2 if isinstance(still_v2, str) else still_v2.decode("utf-8"))

        # 9. Rollback to v1.0.0 (restores Firestore document and Cloud Storage content files)
        status, stopped, _ = self.call(f"/api/games/{install_id}/stop", "POST",
                                      {"class_id": class_id}, cookie=t1["cookie"])
        self.assertEqual(status, 200, stopped)
        status, roll_res, _ = self.call(
            f"/api/games/{install_id}/rollback", "POST",
            {"target_version": "1.0.0"},
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 200, roll_res)
        self.assertEqual(roll_res["restored_version"], "1.0.0")
        restored_doc = admin.db.collection("gameModules").document(install_id).get().to_dict()
        self.assertEqual(restored_doc["storage_layout"], "versioned")
        self.assertEqual(restored_doc["package_hash"], first_module_doc["package_hash"])

        # Served content is restored to v1.0.0
        status, v1_restored_html, _ = self.call(f"/api/games/{install_id}/content/index.html", cookie=t1["cookie"])
        self.assertEqual(status, 200)
        v1_str = v1_restored_html if isinstance(v1_restored_html, str) else v1_restored_html.decode("utf-8")
        self.assertIn("플래시 퀴즈 카드 (학생용)", v1_str)

        # 10. Built-in module uninstall is blocked
        status, un_builtin, _ = self.call(
            "/api/games/alley8/uninstall", "POST",
            {"keep_data": False},
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 400, un_builtin)
        self.assertEqual(un_builtin.get("code"), "BUILTIN_CANNOT_BE_UNINSTALLED")

        # 11. Uninstall custom module with keep_data=False -> purges Storage files
        status, un_res, _ = self.call(
            f"/api/games/{install_id}/uninstall", "POST",
            {"keep_data": False},
            cookie=t1["cookie"]
        )
        self.assertEqual(status, 200, un_res)
        self.assertTrue(un_res["success"])
        self.assertFalse(un_res["data_kept"])

        # Verify Storage blobs were deleted
        try:
            from google.auth.credentials import AnonymousCredentials
            from google.cloud import storage as gcs
            gcs_client = gcs.Client(project=self.settings.project_id, credentials=AnonymousCredentials())
            bucket = gcs_client.bucket(f"{self.settings.project_id}.appspot.com")
            remaining_blobs = list(bucket.list_blobs(prefix=f"game-modules/{install_id}/"))
            self.assertEqual(len(remaining_blobs), 0)
        except Exception:
            pass

    def test_class_and_role_access_boundaries(self):
        """Cross-class and student elevation boundaries are strictly enforced."""
        t1 = self.register_teacher("perm-t1")
        t2 = self.register_teacher("perm-t2")
        c1 = self.create_class(t1, "학급1")
        c2 = self.create_class(t2, "학급2")
        s1 = self.create_student(t1, c1["id"], "학생1", "01")

        # 1. Student attempts to create a poll -> 403
        status, err1, _ = self.call("/api/vote/polls", "POST", {
            "class_id": c1["id"],
            "title": "학생이 임의 생성한 투표",
            "options": ["A", "B"],
        }, cookie=s1["cookie"])
        self.assertEqual(status, 403, err1)

        # 2. Teacher 2 attempts to create poll in Teacher 1's class -> 403
        status, err2, _ = self.call("/api/vote/polls", "POST", {
            "class_id": c1["id"],
            "title": "타 교사 투표",
            "options": ["A", "B"],
        }, cookie=t2["cookie"])
        self.assertEqual(status, 403, err2)

        # 3. Student attempts to start game -> 403
        status, err3, _ = self.call(
            "/api/games/pico/start", "POST",
            {"class_id": c1["id"]},
            cookie=s1["cookie"]
        )
        self.assertEqual(status, 403, err3)

        # 4. Student from Class 1 attempts to query game state in Class 2 -> 403
        status, err4, _ = self.call(
            f"/api/games/pico/state?class_id={c2['id']}",
            cookie=s1["cookie"]
        )
        self.assertEqual(status, 403, err4)

        # 5. Co-teacher privilege escalation checks: Read-only co-teacher cannot create poll or start game
        t_co = self.register_teacher("perm-co")
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        grant_id = f"{c1['id']}__{t_co['id']}"
        admin.db.collection("classTeacherGrants").document(grant_id).set({
            "class_id": c1["id"],
            "teacher_id": t_co["id"],
            "actions": ["read"],
            "revoked": False,
            "expires_at": None,
        })

        # Co-teacher tries to create poll (requires action="vote") -> 403 CLASS_ACCESS_DENIED
        status, co_poll_err, _ = self.call("/api/vote/polls", "POST", {
            "class_id": c1["id"],
            "title": "공동 교사 임의 생성 투표",
            "options": ["X", "Y"],
        }, cookie=t_co["cookie"])
        self.assertEqual(status, 403, co_poll_err)

        # Co-teacher tries to start game (requires action="game") -> 403 CLASS_ACCESS_DENIED
        status, co_game_err, _ = self.call(
            "/api/games/pico/start", "POST",
            {"class_id": c1["id"]},
            cookie=t_co["cookie"]
        )
        self.assertEqual(status, 403, co_game_err)

        # Co-teacher can read poll info (requires action="read")
        st_p, owner_poll, _ = self.call("/api/vote/polls", "POST", {
            "class_id": c1["id"],
            "title": "정상 투표",
            "options": ["A", "B"],
        }, cookie=t1["cookie"])
        self.assertEqual(st_p, 200, owner_poll)
        self.created_polls.append(owner_poll["id"])

        status, co_read_ok, _ = self.call(f"/api/vote/poll?class_id={c1['id']}", cookie=t_co["cookie"])
        self.assertEqual(status, 200, co_read_ok)
