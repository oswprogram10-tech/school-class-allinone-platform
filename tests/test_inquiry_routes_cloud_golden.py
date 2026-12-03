"""Golden route table for the online inquiry routes (plan 4-5, step b3).

tests/fixtures/inquiry_routes_cloud_golden_4_5.json was recorded from
dispatch_inquiry_route (cloud/inquiry_routes.py) before that function was split
into smaller module functions. Every case replays one request through the same
function with recording fakes (tests/golden_inquiry_routes_cloud.py) and
compares, in order, the header/cookie/body reads, identity and inquiry service
calls, replies, error replies and the return value. The behavioural tests in
tests/test_firebase_inquiry.py stay as they are. Synthetic data only.
"""
import json
import re
import unittest

from golden_inquiry_routes_cloud import (
    ACTIONS, CASES, FIXTURE, IDENTITIES, METHODS, PATHS, Interner, args_digest, run_case,
)

BODY_REF = re.compile(r"body#(\d+)")


def load_fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def expand(events, bodies):
    return [BODY_REF.sub(lambda match: "body=" + bodies[int(match.group(1))], event) for event in events]


class InquiryRoutesGoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = load_fixture()
        cls.recorded = {name: expand(cls.fixture["outcomes"][index], cls.fixture["bodies"])
                        for name, index in cls.fixture["cases"]}

    def test_fixture_cases_match_the_case_builders(self):
        cases = CASES()
        self.assertEqual([name for name, _ in self.fixture["cases"]], [case["name"] for case in cases])
        self.assertEqual(self.fixture["args_sha256"], args_digest(cases))
        self.assertEqual(len(self.recorded), len(cases))
        self.assertEqual(len(ACTIONS), 42)
        self.assertEqual(len(PATHS) * len(METHODS) * len(IDENTITIES), 1040)

    def test_route_table_access_as_recorded(self):
        rec = self.recorded
        public = {("GET", "code-info"), ("HEAD", "code-info"), ("POST", "join")}
        for action in ACTIONS:
            path = f"/api/inquiry/{action}"
            self.assertEqual(rec[f"PUT {path} as none"], ["return False"])
            for method in ("GET", "HEAD", "POST"):
                events = rec[f"{method} {path} as none"]
                if (method, action) in public:
                    self.assertTrue([event for event in events if event.startswith("svc.join_activity_by_code(")])
                    self.assertEqual(events[-1], "return True")
                else:
                    # Without a login cookie the session check refuses before any service call.
                    self.assertFalse([event for event in events if event.startswith("svc.")], (method, path))
                    self.assertIn("code='AUTH_REQUIRED'", " ".join(events), (method, path))
        for path in ("/api/inquiry", "/api/inquiryx/classes", "/API/inquiry/classes", "/api/games/classes"):
            for method in METHODS:
                for who in IDENTITIES:
                    self.assertEqual(rec[f"{method} {path} as {who}"], ["return False"])
        # Recorded as is: the function never consults account_setup_provider.
        self.assertFalse([name for name, events in rec.items() if "account_setup()" in events])

    def test_route_matches_recorded_outcomes(self):
        bodies = Interner()
        for case in CASES():
            with self.subTest(name=case["name"]):
                events = run_case(case["args"], bodies)
                self.assertEqual(expand(events, bodies.items), self.recorded[case["name"]])


if __name__ == "__main__":
    unittest.main()
