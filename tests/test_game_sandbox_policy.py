"""Sandbox, network-restriction, auth and revocation checks for game delivery paths.

Open holes are marked with @known_gap(step, reason) so CI stays green while they
stay visible; when a gap is closed the test fails until the mark is removed.
Emulator tests use demo-think-grow only and synthetic accounts.
"""
import json
import os
from pathlib import Path
import unittest
from unittest import mock
import uuid

try:
    from known_gap import known_gap
    from game_emulator_fixture import (
        EMULATOR_REASON, EMULATOR_SETTINGS, GameEmulatorFixture, _package,
    )
except ImportError:
    from tests.known_gap import known_gap
    from tests.game_emulator_fixture import (
        EMULATOR_REASON, EMULATOR_SETTINGS, GameEmulatorFixture, _package,
    )

from cloud.game_routes import GAME_CONTENT_HEADERS
from cloud.game_service import GameService, _parse_content_grant_path
from cloud.identity import IdentityError

ROOT = Path(__file__).resolve().parents[1]
FIREBASE_JSON = ROOT / "cloud" / "firebase.json"
FORBIDDEN_SANDBOX_TOKENS = ("allow-same-origin", "allow-top-navigation", "allow-popups-to-escape-sandbox")


def parse_csp(value):
    """Return {directive: [tokens]} with lower-cased directive names."""
    result = {}
    for part in value.split(";"):
        tokens = part.split()
        if tokens:
            result.setdefault(tokens[0].lower(), tokens[1:])
    return result


def gap_status(status, body, *, closed, open_=(200,)):
    """Classify a response for a known-gap test.

    closed status -> return (test passes, so known_gap reports the gap closed);
    open status -> AssertionError (known gap stays a skip);
    anything else -> RuntimeError so a broken setup shows as an error, not a skip.
    """
    if status in closed:
        return
    if status in open_:
        raise AssertionError(f"gap still open: status {status}")
    raise RuntimeError(f"unexpected status {status}: {body!r}")


def hosting_headers(source):
    """Headers for a hosting source: the global '**' rule overridden by the source rule.

    Returns None when no rule for `source` exists.
    """
    rules = json.loads(FIREBASE_JSON.read_text(encoding="utf-8"))["hosting"]["headers"]
    merged, found = {}, False
    for wanted in ("**", source):
        for rule in rules:
            if rule["source"] == wanted:
                found = found or wanted == source
                for header in rule["headers"]:
                    merged[header["key"].lower()] = header["value"]
    return merged if found or source == "**" else None


class KnownGapDecoratorTests(unittest.TestCase):
    def test_assertion_failure_becomes_skip_with_step(self):
        @known_gap("S9", "still open")
        def check():
            raise AssertionError("open")
        with self.assertRaises(unittest.SkipTest) as caught:
            check()
        self.assertIn("known gap S9", str(caught.exception))
        self.assertIn("still open", str(caught.exception))

    def test_other_exception_is_not_hidden(self):
        @known_gap("S9", "still open")
        def check():
            raise ValueError("setup bug")
        with self.assertRaises(ValueError):
            check()

    def test_passing_test_fails_with_remove_message(self):
        @known_gap("S9", "still open")
        def check():
            return None
        with self.assertRaises(AssertionError) as caught:
            check()
        self.assertIn("gap S9 is closed: remove @known_gap", str(caught.exception))


class GapStatusTests(unittest.TestCase):
    def test_closed_status_returns(self):
        self.assertIsNone(gap_status(401, b"", closed=(401,)))

    def test_open_status_is_assertion_error(self):
        with self.assertRaises(AssertionError):
            gap_status(200, b"", closed=(401,))

    def test_other_status_is_runtime_error(self):
        with self.assertRaises(RuntimeError):
            gap_status(500, b"boom", closed=(401,))


class ParseCspTests(unittest.TestCase):
    def test_splits_directives_and_lowercases_names(self):
        parsed = parse_csp("Sandbox allow-scripts; DEFAULT-SRC 'self' data:;  ")
        self.assertEqual(parsed, {"sandbox": ["allow-scripts"], "default-src": ["'self'", "data:"]})

    def test_bare_directive_has_no_tokens_and_first_wins(self):
        parsed = parse_csp("sandbox; connect-src 'none'; connect-src *")
        self.assertEqual(parsed["sandbox"], [])
        self.assertEqual(parsed["connect-src"], ["'none'"])


class HostingHeaderPolicyTests(unittest.TestCase):
    def play_csp(self):
        headers = hosting_headers("/play/**")
        self.assertIsNotNone(headers, "no /play/** rule")
        return parse_csp(headers["content-security-policy"])

    def test_play_is_sandboxed_without_escape_tokens(self):
        csp = self.play_csp()
        self.assertIn("sandbox", csp)
        for token in FORBIDDEN_SANDBOX_TOKENS:
            self.assertNotIn(token, csp["sandbox"])

    def test_play_connect_src_is_restricted(self):
        csp = self.play_csp()
        self.assertIn("connect-src", csp)
        for token in csp["connect-src"]:
            self.assertNotIn(token, ("*", "http:", "https:"))

    def test_play_frame_ancestors_is_self(self):
        self.assertEqual(self.play_csp().get("frame-ancestors"), ["'self'"])

    @known_gap("S3", "play default-src allows unsafe-inline")
    def test_play_default_src_has_no_unsafe_inline(self):
        self.assertNotIn("'unsafe-inline'", self.play_csp().get("default-src", []))

    @known_gap("S1", "/games/** served same-origin without sandbox")
    def test_games_route_is_sandboxed(self):
        headers = hosting_headers("/games/**")
        self.assertIsNotNone(headers, "no /games/** rule")
        self.assertIn("sandbox", parse_csp(headers["content-security-policy"]))


class ContentRouteHeaderTests(unittest.TestCase):
    def csp(self):
        return parse_csp(dict(GAME_CONTENT_HEADERS)["Content-Security-Policy"])

    def test_sandbox_without_same_origin_and_no_store(self):
        csp = self.csp()
        self.assertIn("sandbox", csp)
        self.assertNotIn("allow-same-origin", csp["sandbox"])
        self.assertEqual(dict(GAME_CONTENT_HEADERS)["Cache-Control"], "no-store")

    @known_gap("S3", "content route has no connect-src")
    def test_connect_src_is_none_or_self(self):
        values = self.csp().get("connect-src")
        self.assertTrue(values)
        self.assertTrue(set(values) <= {"'none'", "'self'"})

    @known_gap("S3", "content route has no default-src")
    def test_default_src_is_set(self):
        self.assertTrue(self.csp().get("default-src"))

    @known_gap("S3", "content route has no frame-ancestors")
    def test_frame_ancestors_is_set(self):
        self.assertTrue(self.csp().get("frame-ancestors"))


class ContentGrantPathTests(unittest.TestCase):
    def test_valid_path_splits_token_and_file(self):
        token = "a" * 32
        self.assertEqual(_parse_content_grant_path(f"g/{token}/assets/game.js"), (token, "assets/game.js"))

    def test_missing_grant_segment_is_required_error(self):
        for subpath in ("index.html", "assets/game.js", "", "x/abc/index.html", "g", "g/onlytoken"):
            with self.assertRaises(IdentityError) as caught:
                _parse_content_grant_path(subpath)
            self.assertEqual((caught.exception.status, caught.exception.code), (401, "CONTENT_GRANT_REQUIRED"), subpath)

    def test_empty_token_is_required_error(self):
        with self.assertRaises(IdentityError) as caught:
            _parse_content_grant_path("g//index.html")
        self.assertEqual(caught.exception.code, "CONTENT_GRANT_REQUIRED")

    def test_malformed_token_is_invalid_error(self):
        for token in ("short", "..", "a" * 65, "a" * 20 + "%2e"):
            with self.assertRaises(IdentityError) as caught:
                _parse_content_grant_path(f"g/{token}/index.html")
            self.assertEqual(caught.exception.code, "CONTENT_GRANT_INVALID", token)

    def test_dot_dot_stays_in_file_part_for_the_later_path_check(self):
        self.assertEqual(_parse_content_grant_path(f"g/{'b' * 24}/../secret.txt"), ("b" * 24, "../secret.txt"))


class _FakeSnap:
    def __init__(self, data):
        self.exists = data is not None
        self._data = data

    def to_dict(self):
        return self._data


class _FakeDb:
    def __init__(self, shares):
        self.shares = shares

    def collection(self, name):
        assert name == "gameShares"
        return self

    def document(self, doc_id):
        self.doc_id = doc_id
        return self

    def get(self, transaction=None):
        return _FakeSnap(self.shares.get(self.doc_id))


class ModerationBlockTests(unittest.TestCase):
    def block(self, module, shares):
        service = GameService.__new__(GameService)
        service.db = _FakeDb(shares)
        return service._moderation_block(module)

    def test_only_moderated_withdrawal_blocks(self):
        module = {"shared_from": {"share_id": "s1"}}
        self.assertTrue(self.block(module, {"s1": {"status": "withdrawn", "withdrawn_reason": "moderated_report"}}))
        self.assertFalse(self.block(module, {"s1": {"status": "withdrawn"}}))
        self.assertFalse(self.block(module, {"s1": {"status": "withdrawn", "withdrawn_reason": None}}))
        self.assertFalse(self.block(module, {"s1": {"status": "published", "withdrawn_reason": "moderated_report"}}))
        self.assertFalse(self.block(module, {}))

    def test_non_shared_copy_is_never_blocked(self):
        self.assertFalse(self.block({}, {}))
        self.assertFalse(self.block({"shared_from": None}, {}))
        self.assertFalse(self.block({"shared_from": {}}, {}))


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class GameContentAccessEmulatorTests(GameEmulatorFixture, unittest.TestCase):
    """Grant-gated content, class scope and revocation of /api/games/{id}/content/*.

    Fixtures are prepared once per class:
    - game A: never withdrawn, room open (access tests)
    - game B: room open and a student grant issued, then a reviewer takes the share
      down (moderated); serves the revocation tests
    - game C: the owner withdraws the share themselves (must keep working)
    Preparation uses plain asserts so a broken setup errors instead of looking like a gap.
    """

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.prep = cls("runTest")  # holder for fixture lists and cleanup
        GameEmulatorFixture.setUp(cls.prep)
        try:
            cls._prepare(cls.prep)
        except BaseException:
            cls.prep.doCleanups()
            super().tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.prep.doCleanups()
        super().tearDownClass()

    @classmethod
    def _prepare(cls, prep):
        from cloud.game_service import GAME_PACKAGE_REVIEWER_ENV
        from cloud.identity import IdentityService
        owner = prep.register_teacher("gate-owner")
        receiver = prep.register_teacher("gate-receiver")
        outsider = prep.register_teacher("gate-outsider")
        reporter = prep.register_teacher("gate-reporter")
        reviewer = prep.register_teacher("gate-reviewer")
        class_in = prep.create_class(receiver)
        class_out = prep.create_class(outsider)
        cls.receiver = receiver
        cls.outsider = outsider
        cls.class_id = class_in["id"]
        cls.other_class_id = class_out["id"]
        cls.student_in = prep.create_student(receiver, class_in["id"])
        cls.student_out = prep.create_student(outsider, class_out["id"])
        cls.admin = IdentityService(cls.settings)

        def share_and_copy(label):
            source = f"gate-{label}-{uuid.uuid4().hex[:8]}"
            prep.modules.append(source)
            status, installed, _ = prep.install(owner, _package(source, body=f"gate {label}"))
            prep.assertEqual(status, 200, installed)
            prep.modules.append(installed["module_id"])
            status, published, _ = prep.publish(owner, installed["module_id"])
            prep.assertEqual(status, 200, published)
            prep.shares.append(published["id"])
            status, copied, _ = prep.call(f"/api/games/shares/{published['id']}/install", "POST",
                                          {"reviewed": True}, cookie=receiver["cookie"])
            prep.assertEqual(status, 200, copied)
            prep.modules.append(copied["module_id"])
            return published["id"], copied["module_id"]

        def open_room(game_id):
            prep.scopes.append(game_id)
            prep.rooms.append(f"{game_id}__{cls.class_id}")
            status, room, _ = prep.call(f"/api/games/{game_id}/start", "POST",
                                        {"class_id": cls.class_id}, cookie=receiver["cookie"])
            prep.assertEqual(status, 200, room)
            return room["room_code"]

        _, cls.game_a = share_and_copy("a")
        share_b, cls.game_b = share_and_copy("b")
        share_c, cls.game_c = share_and_copy("c")
        open_room(cls.game_a)
        cls.room_code_b = open_room(cls.game_b)
        open_room(cls.game_c)

        # A grant for B issued before the takedown must stop working afterwards.
        status, grant, _ = prep.call(f"/api/games/{cls.game_b}/content-grant", "POST",
                                     {"class_id": cls.class_id}, cookie=cls.student_in["cookie"])
        prep.assertEqual(status, 200, grant)
        cls.early_grant_b = grant["path"]
        status, _, _ = prep.call(cls.early_grant_b)
        prep.assertEqual(status, 200)

        status, submitted, _ = prep.call(
            f"/api/games/shares/{share_b}/report", "POST",
            {"reason": "합성 신고: 샌드박스 점검용 게시 중단"}, cookie=reporter["cookie"])
        prep.assertEqual(status, 200, submitted)
        prep.reports.append(submitted["id"])
        reviewer_uid = cls.admin.db.collection("teachers").document(reviewer["id"]).get().to_dict()["uid"]
        with mock.patch.dict(os.environ, {GAME_PACKAGE_REVIEWER_ENV: reviewer_uid}):
            status, decision, _ = prep.call(
                f"/api/games/reports/{submitted['id']}/review", "POST",
                {"decision": "withdrawn", "note": "합성 검토 결과 게시 중단"}, cookie=reviewer["cookie"])
        prep.assertEqual(status, 200, decision)
        prep.assertEqual(decision["status"], "withdrawn")
        prep.assertEqual(prep._share_doc(share_b).to_dict()["withdrawn_reason"], "moderated_report")

        # The owner withdrawing their own share is intended to leave copies working.
        status, withdrawn, _ = prep.call("/api/games/shares/withdraw", "POST",
                                         {"id": share_c}, cookie=owner["cookie"])
        prep.assertEqual(status, 200, withdrawn)
        prep.assertNotEqual(prep._share_doc(share_c).to_dict().get("withdrawn_reason"), "moderated_report")

    def setUp(self):
        # Fixtures are class-level; the mixin's per-test lists and cleanup are not needed.
        pass

    def grant(self, game_id, actor, class_id=None):
        payload = {"class_id": class_id} if class_id else {}
        return self.call(f"/api/games/{game_id}/content-grant", "POST", payload, cookie=actor["cookie"])

    def test_response_csp_matches_declared_headers(self):
        status, _, headers = self.content_via_grant(self.game_a, self.student_in, class_id=self.class_id)
        self.assertEqual(status, 200)
        for name, value in GAME_CONTENT_HEADERS:
            self.assertEqual(headers.get(name), value)

    def test_content_without_grant_is_401_even_with_session_cookie(self):
        for cookie in (None, self.student_in["cookie"], self.receiver["cookie"]):
            status, body, _ = self.call(f"/api/games/{self.game_a}/content/index.html", cookie=cookie)
            self.assertEqual(status, 401, body)
            self.assertEqual(body.get("code"), "CONTENT_GRANT_REQUIRED")

    def test_same_class_student_gets_grant_and_files(self):
        status, body, _ = self.content_via_grant(self.game_a, self.student_in, class_id=self.class_id)
        self.assertEqual(status, 200)
        self.assertIn(b"assets/game.js", body)
        status, script, _ = self.content_via_grant(
            self.game_a, self.student_in, "assets/game.js", class_id=self.class_id)
        self.assertEqual(status, 200)
        self.assertIn(b"sharedSynthetic", script)

    def test_other_class_student_cannot_get_grant(self):
        status, body, _ = self.grant(self.game_a, self.student_out, self.class_id)
        self.assertEqual(status, 403, body)
        # Their own class has no open room for this game.
        status, body, _ = self.grant(self.game_a, self.student_out, self.other_class_id)
        self.assertEqual(status, 404, body)
        status, body, _ = self.grant(self.game_a, self.student_out)
        self.assertEqual(status, 400, body)

    def test_grant_requires_login_and_owner_teacher(self):
        status, body, _ = self.call(f"/api/games/{self.game_a}/content-grant", "POST", {})
        self.assertEqual(status, 401, body)
        status, body, _ = self.grant(self.game_a, self.outsider)
        self.assertEqual(status, 403, body)
        self.assertEqual(body.get("code"), "MODULE_OWNER_REQUIRED")

    def test_grant_for_builtin_game_is_unsupported(self):
        status, body, _ = self.grant("drawer-sort", self.receiver)
        self.assertEqual(status, 400, body)
        self.assertEqual(body.get("code"), "CONTENT_GRANT_UNSUPPORTED")

    def test_grant_is_stored_hashed_and_bound_to_its_module(self):
        status, grant, _ = self.grant(self.game_a, self.student_in, self.class_id)
        self.assertEqual(status, 200, grant)
        marker = f"/api/games/{self.game_a}/content/g/"
        token = grant["path"][len(marker):].split("/")[0]
        import hashlib
        docs = self.admin.db.collection("gameContentGrants")
        self.assertFalse(docs.document(token).get().exists)
        stored = docs.document(hashlib.sha256(token.encode("utf-8")).hexdigest()).get().to_dict()
        self.assertEqual(stored["module_id"], self.game_a)
        self.assertEqual(stored["role"], "student")
        self.assertEqual(stored["class_id"], self.class_id)
        # The same token must not open another module.
        status, body, _ = self.call(f"/api/games/{self.game_c}/content/g/{token}/index.html")
        self.assertEqual(status, 401, body)
        self.assertEqual(body.get("code"), "CONTENT_GRANT_INVALID")

    def test_expired_grant_is_401(self):
        status, grant, _ = self.grant(self.game_a, self.student_in, self.class_id)
        self.assertEqual(status, 200, grant)
        marker = f"/api/games/{self.game_a}/content/g/"
        token = grant["path"][len(marker):].split("/")[0]
        import hashlib
        from datetime import datetime, timedelta, timezone
        self.admin.db.collection("gameContentGrants").document(
            hashlib.sha256(token.encode("utf-8")).hexdigest()).update(
            {"expires_at": (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()})
        status, body, _ = self.call(grant["path"])
        self.assertEqual(status, 401, body)
        self.assertEqual(body.get("code"), "CONTENT_GRANT_INVALID")

    def test_reviewer_takedown_blocks_new_start(self):
        status, body, _ = self.call(f"/api/games/{self.game_b}/start", "POST",
                                    {"class_id": self.class_id}, cookie=self.receiver["cookie"])
        self.assertEqual(status, 403, body)
        self.assertEqual(body.get("code"), "GAME_REVOKED")

    def test_reviewer_takedown_blocks_join_and_grants(self):
        status, body, _ = self.call(f"/api/games/{self.game_b}/join", "POST",
                                    {"class_id": self.class_id, "room_code": self.room_code_b},
                                    cookie=self.student_in["cookie"])
        self.assertEqual(status, 403, body)
        self.assertEqual(body.get("code"), "GAME_REVOKED")
        status, body, _ = self.grant(self.game_b, self.student_in, self.class_id)
        self.assertEqual(status, 403, body)
        self.assertEqual(body.get("code"), "GAME_REVOKED")
        status, body, _ = self.grant(self.game_b, self.receiver)
        self.assertEqual(status, 403, body)

    def test_reviewer_takedown_blocks_grant_issued_before_it(self):
        status, body, _ = self.call(self.early_grant_b)
        self.assertEqual(status, 403, body)
        self.assertEqual(body.get("code"), "GAME_REVOKED")

    def test_reviewer_takedown_shows_revoked_in_teacher_status(self):
        status, listing, _ = self.call(f"/api/games/status?class_id={self.class_id}",
                                       cookie=self.receiver["cookie"])
        self.assertEqual(status, 200, listing)
        rows = {row["id"]: row for row in listing["games"]}
        self.assertEqual(rows[self.game_b]["module_status"], "revoked")
        self.assertEqual(rows[self.game_a]["module_status"], "installed")

    def test_owner_self_withdrawal_keeps_copy_working(self):
        status, body, _ = self.content_via_grant(self.game_c, self.student_in, class_id=self.class_id)
        self.assertEqual(status, 200)
        self.assertIn(b"assets/game.js", body)
        status, body, _ = self.content_via_grant(self.game_c, self.receiver)
        self.assertEqual(status, 200)


if __name__ == "__main__":
    unittest.main()
