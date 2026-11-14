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


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class GameContentAccessEmulatorTests(GameEmulatorFixture, unittest.TestCase):
    """Auth, class scope and revocation of /api/games/{id}/content/*.

    Fixtures are prepared once per class. Game A (never withdrawn) serves the
    access tests; game B is taken down by a reviewer during preparation and
    serves the revocation tests. Preparation uses plain asserts outside
    known_gap so a broken setup errors instead of looking like an open gap.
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
        cls.class_id = class_in["id"]
        cls.student_in = prep.create_student(receiver, class_in["id"])
        cls.student_out = prep.create_student(outsider, class_out["id"])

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

        _, cls.game_a = share_and_copy("a")
        share_b, cls.game_b = share_and_copy("b")
        prep.scopes.extend([cls.game_a, cls.game_b])
        prep.rooms.extend([f"{cls.game_a}__{cls.class_id}", f"{cls.game_b}__{cls.class_id}"])

        for game_id in (cls.game_a, cls.game_b):
            status, _, _ = prep.call(f"/api/games/{game_id}/content/index.html",
                                     cookie=cls.student_in["cookie"])
            prep.assertEqual(status, 200)
        status, submitted, _ = prep.call(
            f"/api/games/shares/{share_b}/report", "POST",
            {"reason": "합성 신고: 샌드박스 점검용 게시 중단"}, cookie=reporter["cookie"])
        prep.assertEqual(status, 200, submitted)
        prep.reports.append(submitted["id"])
        reviewer_uid = IdentityService(cls.settings).db.collection("teachers").document(
            reviewer["id"]).get().to_dict()["uid"]
        with mock.patch.dict(os.environ, {GAME_PACKAGE_REVIEWER_ENV: reviewer_uid}):
            status, decision, _ = prep.call(
                f"/api/games/reports/{submitted['id']}/review", "POST",
                {"decision": "withdrawn", "note": "합성 검토 결과 게시 중단"}, cookie=reviewer["cookie"])
        prep.assertEqual(status, 200, decision)
        prep.assertEqual(decision["status"], "withdrawn")
        prep.assertEqual(prep._share_doc(share_b).to_dict()["status"], "withdrawn")

    def setUp(self):
        # Fixtures are class-level; the mixin's per-test lists and cleanup are not needed.
        pass

    def content(self, game_id, cookie=None):
        return self.call(f"/api/games/{game_id}/content/index.html", cookie=cookie)

    def test_response_csp_matches_declared_headers(self):
        status, _, headers = self.content(self.game_a, self.student_in["cookie"])
        self.assertEqual(status, 200)
        for name, value in GAME_CONTENT_HEADERS:
            self.assertEqual(headers.get(name), value)

    def test_same_class_student_can_load_content(self):
        status, body, _ = self.content(self.game_a, self.student_in["cookie"])
        self.assertEqual(status, 200)
        self.assertIn(b"assets/game.js", body)

    @known_gap("S4", "content served without auth")
    def test_content_requires_login(self):
        status, body, _ = self.content(self.game_a)
        gap_status(status, body, closed=(401,))

    @known_gap("S4", "content not class-scoped")
    def test_content_is_class_scoped(self):
        status, body, _ = self.content(self.game_a, self.student_out["cookie"])
        gap_status(status, body, closed=(403, 404))

    @known_gap("S5", "reviewer takedown does not stop installed copies")
    def test_reviewer_takedown_blocks_new_start(self):
        status, body, _ = self.call(f"/api/games/{self.game_b}/start", "POST",
                                    {"class_id": self.class_id}, cookie=self.receiver["cookie"])
        gap_status(status, body, closed=(403, 404, 409, 410))

    @known_gap("S5", "reviewer takedown does not stop installed copies")
    def test_reviewer_takedown_blocks_content(self):
        status, body, _ = self.content(self.game_b, self.student_in["cookie"])
        gap_status(status, body, closed=(403, 404, 409, 410))


if __name__ == "__main__":
    unittest.main()
