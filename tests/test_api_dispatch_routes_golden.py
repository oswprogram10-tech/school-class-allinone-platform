"""Golden route table for the cloud API dispatcher (plan 4-5, step b1).

tests/fixtures/api_dispatch_routes_golden_4_5.json was recorded from
``handler_for(...).Handler.dispatch`` (cloud/api_server.py) before that method
was split. Every case replays one synthetic request through the same handler
(tests/golden_api_dispatch_routes.py) and compares the ordered sub-dispatcher /
service calls, the HTTP status line and headers, the body and any exception that
left dispatch. The behavioural tests that already use handler_for stay as they
are. Synthetic data only; no socket, network or real credential.
"""
import hashlib
import json
import tempfile
import unittest

from golden_api_dispatch_routes import (
    CASES, FIXTURE, MODULE_DISPATCHERS, PATHS, ROUTE_METHODS, Tables, case_key, describe, expand,
    outcome_record, run_case)


def load():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class ApiDispatchRoutesGoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = load()
        cls.keys = CASES()
        cls.tables = Tables(cls.fixture["heads"], cls.fixture["bodies"], cls.fixture["outcomes"],
                            cls.fixture["calls"])
        cls.cases = expand(cls.fixture["cases"])

    def outcome(self, key):
        value = self.fixture["outcomes"][self.cases[self.keys.index(key)]]
        return [self.fixture["calls"][ref] for ref in value[0]], self.fixture["heads"][value[1]], \
            self.fixture["bodies"][value[2]], value[3] if len(value) > 3 else None

    def test_fixture_matches_the_case_builder(self):
        self.assertLessEqual(FIXTURE.stat().st_size, 150 * 1024)
        self.assertEqual(self.fixture["paths"], list(PATHS))
        self.assertEqual(self.fixture["case_count"], len(self.keys))
        self.assertEqual(len(self.cases), len(self.keys))
        self.assertEqual(self.fixture["case_keys_sha256"],
                         hashlib.sha256("\n".join(self.keys).encode("utf-8")).hexdigest())

    def test_fixture_records_the_gates(self):
        # No cookie + onboarding: a gated path is refused before any feature route ...
        calls, head, body, _ = self.outcome(case_key("GET", "/api/essay/unknown-feature", "-", 2))
        self.assertIn("identity_error(IdentityError:401:AUTH_REQUIRED)", calls)
        self.assertFalse([entry for entry in calls if entry.startswith("account_setup_route")])
        self.assertEqual(head[0], "HTTP/1.0 401 Unauthorized")
        # ... while the anonymous vote / inquiry paths and the identity paths pass through.
        for path in ("/api/vote/submit", "/vote/api/verify-code", "/api/inquiry/join", "/api/essay/login"):
            calls, _, _, _ = self.outcome(case_key("POST", path, "-", 3))
            self.assertFalse([entry for entry in calls if entry.startswith(("identity.", "account_setup."))], path)
            self.assertIn("backup_route(@) -> False", calls, path)
        # A teacher whose setup is incomplete is refused on a gated path.
        calls, head, _, _ = self.outcome(case_key("GET", "/api/essay/unknown-feature", "teacher", 3))
        self.assertIn("account_setup.require_access(t-synthetic) [deny]", calls)
        self.assertEqual(head[0], "HTTP/1.0 409 Conflict")
        # Maintenance refuses writes before any route; internal routes need their bearer / OIDC check.
        calls, head, _, _ = self.outcome(case_key("POST", "/api/essay/unknown-feature", "teacher", 1))
        self.assertEqual((calls, head[0]), ([], "HTTP/1.0 503 Service Unavailable"))
        for path in ("/internal/server-games/exchange", "/internal/backup/run-due"):
            calls, head, _, _ = self.outcome(case_key("POST", path))
            self.assertEqual(head[0], "HTTP/1.0 401 Unauthorized", path)
            self.assertFalse([entry for entry in calls if entry.startswith("services.")], path)
        calls, head, _, _ = self.outcome(case_key("GET", "/a/../health"))
        self.assertEqual((calls, head[0]), ([], "HTTP/1.0 404 Not Found"))

    def test_every_sub_dispatcher_answers_true_somewhere(self):
        answered = {name.split("#", 1)[0] for _, script, _ in self.fixture["variants"]
                    for name, mode in script.items() if mode == "true"}
        self.assertEqual(answered, set(ROUTE_METHODS) | set(MODULE_DISPATCHERS))

    def assert_replay(self, items):
        mismatches = []
        with tempfile.TemporaryDirectory() as tmp:
            for label, key, script, expected in items:
                result = run_case(key, script, tmp=tmp)
                if outcome_record(result, self.tables, add=False) != expected:
                    mismatches.append((label, key, script, describe(result)))
        if mismatches:
            label, key, script, got = mismatches[0]
            self.fail("%d case(s) differ from the recording; first: %s %s %s\ngot: %s" % (
                len(mismatches), label, key, script, json.dumps(got, ensure_ascii=False, indent=1)))

    def test_dispatch_matches_recorded_route_table(self):
        self.assert_replay([("case %d" % index, key, None, self.cases[index])
                            for index, key in enumerate(self.keys)])

    def test_dispatch_matches_recorded_sub_dispatcher_answers(self):
        self.assert_replay([("variant %d" % index, self.keys[base], script, expected)
                            for index, (base, script, expected) in enumerate(self.fixture["variants"])])


if __name__ == "__main__":
    unittest.main()
