"""GAME-V3: API side of the server game state contract (cloud/server_game_state.py).

In-memory Firestore and Storage stand-ins only. No Google credentials, no network.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import hmac
import json
import os
import threading
import unittest
from unittest.mock import patch

from cloud.identity import IdentityError
import cloud.server_game_state as state_module
from cloud.server_game_state import (MAX_STATE_BYTES, STATE_COLLECTION, ServerGameStateService, issue_state_token,
                                     serialize_state, verify_state_token)

SECRET = "synthetic-state-secret-32-bytes!!"
INSTALL = "server-install-" + "a" * 32
CLASS_A, CLASS_B = "class_a", "class_b"


class Snap:
    def __init__(self, data):
        self._data = copy.deepcopy(data)
        self.exists = data is not None

    def to_dict(self):
        return copy.deepcopy(self._data)


class Ref:
    def __init__(self, db, collection, doc_id):
        self.db, self.collection, self.id = db, collection, doc_id

    def get(self, transaction=None):
        return Snap(self.db.rows.get((self.collection, self.id)))


class Collection:
    def __init__(self, db, name):
        self.db, self.name = db, name

    def document(self, doc_id):
        return Ref(self.db, self.name, doc_id)


class Tx:
    def __init__(self, db):
        self.db = db

    def set(self, ref, data):
        self.db.rows[(ref.collection, ref.id)] = copy.deepcopy(data)

    def update(self, ref, data):
        row = self.db.rows[(ref.collection, ref.id)]
        row.update(copy.deepcopy(data))


class DB:
    def __init__(self):
        self.rows = {}
        self.lock = threading.RLock()
        self.before_commit = None  # hook: runs once inside the next transaction, before its writes

    def collection(self, name):
        return Collection(self, name)

    def run(self, fn):
        with self.lock:
            hook, self.before_commit = self.before_commit, None
            if hook:
                hook()
            return fn(Tx(self))


class Blob:
    def __init__(self, bucket, name):
        self.bucket, self.name, self.generation = bucket, name, None

    def upload_from_string(self, raw, content_type=None, if_generation_match=None):
        if if_generation_match == 0 and self.name in self.bucket.objects:
            raise RuntimeError("exists")
        self.bucket.counter += 1
        self.bucket.objects[self.name] = (bytes(raw), self.bucket.counter)
        self.bucket.uploads.append(self.name)
        if self.bucket.after_upload:
            hook, self.bucket.after_upload = self.bucket.after_upload, None
            hook(self.name)

    def reload(self):
        self.generation = self.bucket.objects[self.name][1]

    def download_as_bytes(self, if_generation_match=None):
        if self.name not in self.bucket.objects:
            raise RuntimeError("missing")
        raw, generation = self.bucket.objects[self.name]
        if if_generation_match is not None and if_generation_match != generation:
            raise RuntimeError("generation mismatch")
        return raw

    def delete(self):
        self.bucket.deleted.append(self.name)
        self.bucket.objects.pop(self.name, None)


class Bucket:
    def __init__(self):
        self.objects, self.uploads, self.deleted, self.counter, self.after_upload = {}, [], [], 0, None

    def blob(self, name):
        return Blob(self, name)


def key(class_id=CLASS_A, install=INSTALL):
    return install + "__" + class_id


def grant(class_id=CLASS_A, install=INSTALL, now=None):
    return issue_state_token(SECRET, install_id=install, class_id=class_id, owner_id="teacher_1",
                             game_id="quiz-srv", now=now)


class ServerGameStateTests(unittest.TestCase):
    def setUp(self):
        self.db, self.bucket = DB(), Bucket()
        self.enabled = True
        self.service = ServerGameStateService(self.db, self.bucket, secret_provider=lambda: SECRET,
                                              enabled_provider=lambda: self.enabled, run_transaction=self.db.run)
        self.a = grant(CLASS_A)

    def load(self, boot, g=None):
        g = g or self.a
        return self.service.state_load({"key": g["key"], "token": g["token"], "boot_id": boot})

    def save(self, boot, rev, state, g=None):
        g = g or self.a
        return self.service.state_save({"key": g["key"], "token": g["token"], "boot_id": boot, "rev": rev,
                                        "digest": "f" * 64, "state": state})

    def pointer(self, k=None):
        return self.db.rows.get((STATE_COLLECTION, k or self.a["key"]))

    def code(self, fn, *args):
        with self.assertRaises(IdentityError) as caught:
            fn(*args)
        return caught.exception.status, caught.exception.code

    # 1, 4 -------------------------------------------------------------
    def test_restart_restores_saved_state_and_empty_start_is_null(self):
        first = self.load("boot-one-0001")
        self.assertEqual(first, {"state": None, "fence": 1})
        row = self.pointer()
        self.assertEqual((row["install_id"], row["class_id"], row["owner_id"], row["game_id"]),
                         (INSTALL, CLASS_A, "teacher_1", "quiz-srv"))
        self.assertEqual((row["boot_id"], row["rev"], row["object"]), ("boot-one-0001", -1, None))
        saved = self.save("boot-one-0001", 0, {"items": ["가"], "n": 1})
        self.assertTrue(saved["changed"])
        row = self.pointer()
        self.assertTrue(row["object"].startswith(f"server-game-states/{INSTALL}/{CLASS_A}/"))
        self.assertRegex(row["object"].rsplit("/", 1)[1], r"^[0-9a-f]{32}\.json$")
        raw = self.bucket.objects[row["object"]][0]
        self.assertEqual(row["sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(row["bytes"], len(raw))
        self.assertEqual(row["digest"], "f" * 64)  # recorded only
        # Same serialization as the engine checkpoint path (non-ASCII kept, no spaces).
        self.assertEqual(raw, json.dumps({"items": ["가"], "n": 1}, ensure_ascii=False, separators=(",", ":")).encode())
        # The game restarts with a new boot id.
        second = self.load("boot-two-0002")
        self.assertEqual(second, {"state": {"items": ["가"], "n": 1}, "fence": 2})
        self.assertEqual((self.pointer()["boot_id"], self.pointer()["rev"]), ("boot-two-0002", -1))

    # 3, 6 -------------------------------------------------------------
    def test_broken_or_unreadable_body_is_an_error_never_null(self):
        self.load("boot-one-0001")
        self.save("boot-one-0001", 0, {"items": [1]})
        path = self.pointer()["object"]
        raw, generation = self.bucket.objects[path]
        self.bucket.objects[path] = (raw.replace(b"1", b"2"), generation)
        self.assertEqual(self.code(self.load, "boot-two-0002"), (503, "SERVER_GAME_STATE_INVALID"))
        # Missing object, wrong generation: the same error.
        self.bucket.objects[path] = (raw, generation + 5)
        self.assertEqual(self.code(self.load, "boot-two-0003"), (503, "SERVER_GAME_STATE_INVALID"))
        del self.bucket.objects[path]
        self.assertEqual(self.code(self.load, "boot-two-0004"), (503, "SERVER_GAME_STATE_INVALID"))
        # A pointer naming another class's object is refused before any download.
        self.db.rows[(STATE_COLLECTION, self.a["key"])]["object"] = f"server-game-states/{INSTALL}/{CLASS_B}/{'0' * 32}.json"
        self.assertEqual(self.code(self.load, "boot-two-0005"), (503, "SERVER_GAME_STATE_INVALID"))

    def test_size_limit_and_shape(self):
        self.load("boot-one-0001")
        big = {"blob": "x" * (MAX_STATE_BYTES - 10)}
        self.assertEqual(len(json.dumps(big, separators=(",", ":")).encode()), MAX_STATE_BYTES + 1)
        self.assertEqual(self.code(self.save, "boot-one-0001", 0, big), (413, "SERVER_GAME_STATE_TOO_LARGE"))
        exact = {"blob": "x" * (MAX_STATE_BYTES - 11)}
        self.assertEqual(len(serialize_state(exact)), MAX_STATE_BYTES)
        self.assertTrue(self.save("boot-one-0001", 0, exact)["saved"])
        for bad in (None, [], "text", 3):
            self.assertEqual(self.code(self.save, "boot-one-0001", 1, bad)[0], 400)
        self.assertEqual(self.code(self.save, "boot-one-0001", 1, {"x": float("nan")})[0], 400)
        for rev in (-1, True, 1.5, "2", None):
            self.assertEqual(self.code(self.save, "boot-one-0001", rev, {"a": 1})[0], 400)
        for boot in ("", "short", "x" * 129, "bad boot id", None, 7):
            with self.subTest(boot=boot):
                self.assertEqual(self.code(self.load, boot)[0], 400)

    # 7 ----------------------------------------------------------------
    def test_fencing_by_boot_id_and_rev(self):
        self.assertEqual(self.code(self.save, "boot-one-0001", 0, {"a": 1}), (409, "SERVER_GAME_STATE_STALE"))
        self.load("boot-one-0001")
        self.save("boot-one-0001", 3, {"a": 3})
        # A lower rev from the same boot is refused; the same rev and content writes nothing.
        self.assertEqual(self.code(self.save, "boot-one-0001", 2, {"a": 2}), (409, "SERVER_GAME_STATE_STALE"))
        uploads = len(self.bucket.uploads)
        self.assertFalse(self.save("boot-one-0001", 3, {"a": 3})["changed"])
        self.assertEqual(len(self.bucket.uploads), uploads)
        # Same content under a newer rev moves the rev only.
        self.assertFalse(self.save("boot-one-0001", 4, {"a": 3})["changed"])
        self.assertEqual((self.pointer()["rev"], len(self.bucket.uploads)), (4, uploads))
        # A new instance loads: the old boot can no longer save, even with a higher rev.
        self.load("boot-two-0002")
        self.assertEqual(self.code(self.save, "boot-one-0001", 99, {"a": "old"}), (409, "SERVER_GAME_STATE_STALE"))
        self.assertEqual(self.load("boot-three-03")["state"], {"a": 3})

    def test_a_replaced_body_outlives_the_grace_period_then_is_deleted(self):
        # A backup pins the body's generation when it plans and copies it a little later, so a
        # replaced body must still be there for a while.
        clock = {"now": 1_000_000.0}
        self.service._clock = lambda: clock["now"]
        self.a = grant(CLASS_A, now=clock["now"])
        self.load("boot-one-0001")
        self.save("boot-one-0001", 0, {"v": 0})
        first = self.pointer()["object"]
        clock["now"] += 10
        self.save("boot-one-0001", 1, {"v": 1})
        second = self.pointer()["object"]
        self.assertIn(first, self.bucket.objects, "the replaced body is kept during the grace period")
        self.assertEqual([item["object"] for item in self.pointer()["retired_objects"]], [first])
        clock["now"] += 10
        self.save("boot-one-0001", 2, {"v": 2})
        self.assertEqual(set(self.bucket.objects), {first, second, self.pointer()["object"]})
        # Past the grace period the oldest go, at the next save.
        clock["now"] += state_module.RETIRED_BODY_GRACE_SECONDS
        self.save("boot-one-0001", 3, {"v": 3})
        third = [item["object"] for item in self.pointer()["retired_objects"]]
        self.assertNotIn(first, self.bucket.objects)
        self.assertNotIn(second, self.bucket.objects)
        self.assertIn(first, self.bucket.deleted)
        self.assertEqual(len(third), 1)
        self.assertEqual(set(self.bucket.objects), {third[0], self.pointer()["object"]})
        # A failing delete still leaves the save successful.
        clock["now"] += state_module.RETIRED_BODY_GRACE_SECONDS
        with patch.object(Blob, "delete", side_effect=RuntimeError("storage down")):
            self.assertTrue(self.save("boot-one-0001", 4, {"v": 4})["changed"])
        self.assertEqual(self.load("boot-two-0002")["state"], {"v": 4})

    def test_kept_bodies_are_capped_and_foreign_paths_are_never_deleted(self):
        self.load("boot-one-0001")
        self.save("boot-one-0001", 0, {"v": 0})
        key = (STATE_COLLECTION, self.a["key"])
        # A tampered list: a path outside this class's prefix must not be deleted or kept.
        self.db.rows[key]["retired_objects"] = [{"object": "engines/donut/c1/" + "a" * 32 + ".json", "at": 0},
                                                 {"object": "server-game-states/other/x/" + "b" * 32 + ".json", "at": 0},
                                                 "junk", {"object": 5}]
        with patch.object(state_module, "RETIRED_BODY_MAX", 3):
            for rev in range(1, 8):
                self.save("boot-one-0001", rev, {"v": rev})
        self.assertFalse([name for name in self.bucket.deleted if not name.startswith("server-game-states/")])
        self.assertNotIn("server-game-states/other/x/" + "b" * 32 + ".json", self.bucket.deleted)
        self.assertEqual(len(self.pointer()["retired_objects"]), 3)
        self.assertEqual(len(self.bucket.objects), 4)

    def test_overlapping_saves_keep_the_newest(self):
        self.load("boot-one-0001")
        # Gateway A uploads rev 5; before its transaction, gateway B saves rev 7 completely.
        self.bucket.after_upload = lambda name: self.save("boot-one-0001", 7, {"v": 7})
        self.assertEqual(self.code(self.save, "boot-one-0001", 5, {"v": 5}), (409, "SERVER_GAME_STATE_STALE"))
        self.assertEqual(self.pointer()["rev"], 7)
        self.assertEqual(self.load("boot-two-0002")["state"], {"v": 7})
        # A's uploaded body was removed, only the pointer's object remains.
        self.assertEqual(list(self.bucket.objects), [self.pointer()["object"]])

    def test_new_boot_between_upload_and_commit_is_refused(self):
        self.load("boot-one-0001")
        self.save("boot-one-0001", 0, {"v": 0})
        # The game restarts and another gateway restores it while this save is uploading.
        self.bucket.after_upload = lambda name: self.load("boot-two-0002")
        self.assertEqual(self.code(self.save, "boot-one-0001", 1, {"v": "late"}), (409, "SERVER_GAME_STATE_STALE"))
        self.assertEqual(self.load("boot-three-03")["state"], {"v": 0})

    # 5, 10 ------------------------------------------------------------
    def test_classes_and_installs_are_separate(self):
        b = grant(CLASS_B)
        self.load("boot-one-0001")
        self.save("boot-one-0001", 0, {"class": "A"})
        self.assertIsNone(self.load("boot-one-0001", b)["state"])
        self.save("boot-one-0001", 0, {"class": "B"}, b)
        self.assertEqual(self.load("boot-two-0002")["state"], {"class": "A"})
        self.assertEqual(self.load("boot-two-0002", b)["state"], {"class": "B"})
        # A's token never opens B's key, nor another install's key for the same class.
        for target in (key(CLASS_B), key(CLASS_A, "server-install-" + "b" * 32)):
            forged = {"key": target, "token": self.a["token"]}
            self.assertEqual(self.code(self.load, "boot-x-00001", forged), (403, "SERVER_GAME_STATE_TOKEN_INVALID"))
            self.assertEqual(self.code(self.save, "boot-x-00001", 9, {"x": 1}, forged), (403, "SERVER_GAME_STATE_TOKEN_INVALID"))

    def test_token_expiry_signature_and_ticket_confusion(self):
        now = 1_800_000_000
        token = grant(now=now)
        self.assertEqual(verify_state_token(SECRET, token["token"], token["key"], now + 7199)["class_id"], CLASS_A)
        expired = self.code(verify_state_token, SECRET, token["token"], token["key"], now + 7200)
        self.assertEqual(expired, (403, "SERVER_GAME_STATE_TOKEN_EXPIRED"))
        body, signature = token["token"].split(".")
        flipped = signature[:-1] + ("0" if signature[-1] != "0" else "1")
        self.assertEqual(self.code(verify_state_token, SECRET, body + "." + flipped, token["key"], now)[1],
                         "SERVER_GAME_STATE_TOKEN_INVALID")
        self.assertEqual(self.code(verify_state_token, "another-secret-of-32-bytes-length", token["token"],
                                   token["key"], now)[1], "SERVER_GAME_STATE_TOKEN_INVALID")
        # Changing the claims (e.g. the class) breaks the signature.
        claims = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        claims["c"] = CLASS_B
        moved = base64.urlsafe_b64encode(json.dumps(claims, sort_keys=True, separators=(",", ":")).encode()).decode().rstrip("=")
        self.assertEqual(self.code(verify_state_token, SECRET, moved + "." + signature, key(CLASS_B), now)[1],
                         "SERVER_GAME_STATE_TOKEN_INVALID")
        # A game ticket (base64 claims + HMAC of the claims JSON, same secret) is not a state token.
        ticket_claims = {"ticket_id": "t" * 32, "class_id": CLASS_A, "game_id": "quiz-srv", "expires_at": now + 300,
                         "i": INSTALL, "c": CLASS_A, "o": "teacher_1", "g": "quiz-srv", "e": now + 300}
        claims_json = json.dumps(ticket_claims, sort_keys=True)
        ticket = (base64.urlsafe_b64encode(claims_json.encode()).decode() + "." +
                  hmac.new(SECRET.encode(), claims_json.encode(), hashlib.sha256).hexdigest())
        self.assertEqual(self.code(verify_state_token, SECRET, ticket, key(), now)[1], "SERVER_GAME_STATE_TOKEN_INVALID")
        # Purpose present but signed without the purpose prefix: refused.
        bare = base64.urlsafe_b64encode(json.dumps({**claims, "c": CLASS_A, "p": "server-game-state"}).encode()).decode().rstrip("=")
        bare_sig = hmac.new(SECRET.encode(), bare.encode(), hashlib.sha256).hexdigest()
        self.assertEqual(self.code(verify_state_token, SECRET, bare + "." + bare_sig, key(), now)[1],
                         "SERVER_GAME_STATE_TOKEN_INVALID")
        for junk in (None, "", "no-dot", "a.b.c", 7):
            self.assertEqual(self.code(verify_state_token, SECRET, junk, key(), now)[1], "SERVER_GAME_STATE_TOKEN_INVALID")
        # Short or missing secrets fail closed.
        self.assertEqual(self.code(verify_state_token, "short", token["token"], token["key"], now)[1],
                         "SESSION_SECRET_NOT_CONFIGURED")
        with self.assertRaises(IdentityError) as caught:
            issue_state_token("", install_id=INSTALL, class_id=CLASS_A, owner_id="t", game_id="g")
        self.assertEqual(caught.exception.code, "SESSION_SECRET_NOT_CONFIGURED")

    def test_expired_token_is_refused_by_load_and_save(self):
        old = grant(now=1_000_000)
        self.assertEqual(self.code(self.load, "boot-one-0001", old), (403, "SERVER_GAME_STATE_TOKEN_EXPIRED"))
        self.assertEqual(self.code(self.save, "boot-one-0001", 0, {"a": 1}, old), (403, "SERVER_GAME_STATE_TOKEN_EXPIRED"))
        self.assertIsNone(self.pointer())

    # 12 ---------------------------------------------------------------
    def test_switch_off_refuses_both(self):
        self.enabled = False
        self.assertEqual(self.code(self.load, "boot-one-0001"), (403, "SERVER_GAMES_DISABLED"))
        self.assertEqual(self.code(self.save, "boot-one-0001", 0, {"a": 1}), (403, "SERVER_GAMES_DISABLED"))
        self.assertEqual(self.db.rows, {})

    def test_switch_reads_the_same_environment_variable_as_authorize(self):
        from cloud.server_game_service import ENABLED_ENV_VAR, ServerGameService
        games = ServerGameService(self.db, self.bucket, session_secret=SECRET)
        service = ServerGameStateService(self.db, self.bucket, secret_provider=games._get_session_secret,
                                         enabled_provider=games._is_server_games_enabled, run_transaction=self.db.run)
        with patch.dict(os.environ, {ENABLED_ENV_VAR: "0"}):
            with self.assertRaises(IdentityError) as caught:
                service.state_load({"key": self.a["key"], "token": self.a["token"], "boot_id": "boot-one-0001"})
            self.assertEqual(caught.exception.code, "SERVER_GAMES_DISABLED")
        with patch.dict(os.environ, {ENABLED_ENV_VAR: "1"}):
            self.assertIsNone(service.state_load({"key": self.a["key"], "token": self.a["token"],
                                                  "boot_id": "boot-one-0001"})["state"])

    def test_errors_do_not_echo_tokens_or_state(self):
        self.load("boot-one-0001")
        secret_text = "학생작품-비밀-내용"
        for call in (lambda: self.save("boot-one-0001", 0, {"x": float("inf"), "t": secret_text}),
                     lambda: self.service.state_load({"key": key(CLASS_B), "token": self.a["token"], "boot_id": "boot-1-00001"})):
            with self.assertRaises(IdentityError) as caught:
                call()
            self.assertNotIn(secret_text, str(caught.exception))
            self.assertNotIn(self.a["token"], str(caught.exception))


class InternalRouteTests(unittest.TestCase):
    """Real loopback HTTP through cloud.api_server: bridge secret, switch, maintenance and body limit."""

    def serve(self, settings, service):
        from cloud.api_server import ThreadingHTTPServer, handler_for
        from cloud.service_container import CloudServices
        patcher = patch.object(CloudServices, "server_game_state", lambda _self: service)
        patcher.start()
        self.addCleanup(patcher.stop)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(settings))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close(), worker.join(timeout=5)))
        return server.server_address[1]

    def post(self, port, action, body, auth=True, method="POST", claimed_length=None):
        from http.client import HTTPConnection
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        headers = {"Content-Type": "application/json", "Content-Length": str(claimed_length or len(raw))}
        if auth:
            headers["Authorization"] = "Bearer " + "b" * 40
        connection = HTTPConnection("127.0.0.1", port, timeout=30)
        try:
            connection.request(method, "/internal/server-games/" + action, body=raw, headers=headers)
            response = connection.getresponse()
            data = response.read()
            return response.status, (json.loads(data) if data else None)
        finally:
            connection.close()

    def test_internal_routes(self):
        from dataclasses import replace
        from cloud.config import Settings
        db, bucket, state = DB(), Bucket(), {"enabled": True}
        service = ServerGameStateService(db, bucket, secret_provider=lambda: SECRET,
                                         enabled_provider=lambda: state["enabled"], run_transaction=db.run)
        a = grant(CLASS_A)
        with patch.dict(os.environ, {"THINKGROW_ENGINE_BRIDGE_SECRET": "b" * 40}):
            settings = Settings.load({})
            port = self.serve(settings, service)
            load = {"key": a["key"], "token": a["token"], "boot_id": "boot-one-0001"}
            self.assertEqual(self.post(port, "state_load", load, auth=False)[0], 401)
            self.assertEqual(self.post(port, "state_load", load, method="GET")[0], 404)
            self.assertEqual(self.post(port, "state_other", load)[0], 404)
            self.assertEqual(self.post(port, "state_load", load), (200, {"state": None, "fence": 1}))
            # A state of several MB passes the route; the service applies the 12 MB limit.
            save = {**load, "rev": 0, "digest": None, "state": {"blob": "x" * (3 * 1024 * 1024)}}
            status, body = self.post(port, "state_save", save)
            self.assertEqual((status, body["saved"]), (200, True))
            status, body = self.post(port, "state_save", {**save, "state": {"blob": "x" * (MAX_STATE_BYTES + 1)}})
            self.assertEqual((status, body["code"]), (413, "SERVER_GAME_STATE_TOO_LARGE"))
            # Over the 16 MB route limit: refused from the header, before the body is read.
            status, body = self.post(port, "state_save", b"", claimed_length=16 * 1024 * 1024 + 1)
            self.assertEqual((status, body["code"]), (413, "REQUEST_TOO_LARGE"))
            # authorize keeps its small body limit.
            self.assertEqual(self.post(port, "authorize", b"", claimed_length=16385)[0], 413)
            state["enabled"] = False
            status, body = self.post(port, "state_load", load)
            self.assertEqual((status, body["code"]), (403, "SERVER_GAMES_DISABLED"))
            status, body = self.post(port, "state_save", save)
            self.assertEqual((status, body["code"]), (403, "SERVER_GAMES_DISABLED"))
        with patch.dict(os.environ, {"THINKGROW_ENGINE_BRIDGE_SECRET": "b" * 40}):
            state["enabled"] = True
            port = self.serve(replace(settings, service_state="maintenance"), service)
            # Small bodies: the maintenance answer is sent without reading the body.
            for action, body in (("state_load", load), ("state_save", {**save, "state": {"a": 1}})):
                self.assertEqual(self.post(port, action, body)[0], 503)


class ScopeAndRulesTests(unittest.TestCase):
    def test_backup_scope_registers_states_like_engine_states(self):
        from cloud import backup_scope as S
        rules = {rule.collection: rule for rule in S.COLLECTION_RULES}
        rule, engine = rules[STATE_COLLECTION], rules["engineStates"]
        self.assertEqual((rule.runtime, rule.storage), (engine.runtime, engine.storage))
        self.assertEqual((rule.runtime, rule.storage, rule.privacy), (True, True, "student_work"))
        self.assertEqual(rule.links, ((S.WHERE_CLASS, "class_id"),))
        self.assertEqual(S.STORAGE_PREFIXES[STATE_COLLECTION], "server-game-states/")
        self.assertIn(STATE_COLLECTION, S.KNOWN_COLLECTIONS)
        self.assertTrue(S.validate_coverage())

    def test_clients_cannot_read_the_new_collection_or_objects(self):
        root = os.path.join(os.path.dirname(__file__), "..", "cloud")
        for name in ("firestore.rules", "storage.rules"):
            text = open(os.path.join(root, name), encoding="utf-8").read()
            self.assertIn("allow read, write: if false;", text)
            self.assertNotIn("if true", text)
            self.assertNotIn(STATE_COLLECTION, text)

    def test_new_files_ship_with_the_api_image(self):
        root = os.path.join(os.path.dirname(__file__), "..")
        from scripts.firebase_deploy import SOURCE_FILES
        ignore = open(os.path.join(root, ".dockerignore"), encoding="utf-8").read().splitlines()
        for name in ("cloud/server_game_state.py", "cloud/server_game_state_sync.js"):
            self.assertIn(name, SOURCE_FILES)
            self.assertIn("!" + name, ignore)


if __name__ == "__main__":
    unittest.main()
