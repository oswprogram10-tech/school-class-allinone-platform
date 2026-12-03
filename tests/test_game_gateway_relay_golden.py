"""Golden address table for the game gateway relay (plan 4-5, step b7).

tests/fixtures/game_gateway_relay_golden_4_5.json was recorded from
서버.game_gateway.relay before that function was split into smaller module
functions. Each case sends synthetic requests (route shapes x methods x identities,
static modules, process modules, edu-runner-3d cookies, eduworld-3d claims, SSE and
WebSocket relays, upstream failures) through relay with recording fakes
(tests/golden_game_gateway_relay.py) and compares, in order, every helper, runtime,
authorize, upstream and handler call, the return value or escaping exception, the
status, the body and the final handler state. The behavioural tests in
tests/test_review_game_regressions.py and the other game tests stay as they are.
Synthetic data only; no sockets, processes or network.
"""
import unittest

from golden_game_gateway_relay import (
    CASES, MATRIX_PATHS, METHODS, WHO, load_fixture, needs_symlinks, run_case, symlinks_available,
)


class GameGatewayRelayGoldenTests(unittest.TestCase):
    def test_fixture_covers_the_address_table(self):
        cases = load_fixture()
        steps = [line for case in cases for step in case["expected"] for line in step]
        matrix = [case for case in cases if case["name"].startswith("matrix ")]
        self.assertEqual([case["name"] for case in matrix], ["matrix " + path for path in MATRIX_PATHS])
        for case in matrix:
            self.assertEqual(len(case["expected"]), len(METHODS) * len(WHO))
        statuses = {line for line in steps if line.startswith("status ")}
        for status in (101, 200, 206, 400, 403, 404, 405, 413, 502, 503):
            self.assertIn("status %d" % status, statuses)
        self.assertIn("return false", steps)
        self.assertIn("raise RuntimeError() synthetic authorize failure", steps)
        # Every request that took a relay slot gave it back exactly once.
        for case in cases:
            for step in case["expected"]:
                taken = step.count("SLOTS.acquire false -> true")
                self.assertEqual(step.count("SLOTS.release"), taken, (case["name"], step[0]))

    def test_fixture_args_match_the_case_builders(self):
        recorded = [{"name": case["name"], "args": case["args"]} for case in load_fixture()]
        self.assertEqual(recorded, CASES())

    def test_relay_matches_recorded_routes(self):
        can_link = symlinks_available()
        for index, case in enumerate(load_fixture()):
            with self.subTest(index=index, name=case["name"]):
                if not can_link and needs_symlinks(case["args"]):
                    self.skipTest("this machine cannot create symbolic links")
                self.assertEqual(run_case(case["args"]), case["expected"])


if __name__ == "__main__":
    unittest.main()
