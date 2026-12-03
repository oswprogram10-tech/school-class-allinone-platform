"""Golden route table for the cloud game route dispatcher (plan 4-5, step b2).

tests/fixtures/game_routes_golden_4_5.json was recorded from
cloud.game_routes.dispatch_game_route before that function was split into
smaller module functions. Every known address (and unknown, prefix-only, wrong
part count, case and trailing-slash variants) under /api/games and
/api/game-modules is replayed with GET/HEAD/POST/PUT/DELETE as four callers,
plus single scenarios for the Origin check, request size and Content-Type,
server packages, content headers, query defaults and service errors
(tests/golden_game_routes.py). Each replay must return the same value and make
the same calls in the same order with the same response. The behavioural tests
of the dispatcher stay as they are. Synthetic data only.
"""
import json
import unittest

from golden_game_routes import (
    FIXTURE, METHODS, QUERY, WHO, SCENARIOS, expand, matrix_paths, matrix_spec, run_step, spec_from_args,
)


def load():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class GameRoutesGoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load()

    def outcome(self, number):
        return expand(self.data["outcomes"][number], self.data["parts"])

    def test_fixture_args_match_the_case_builders(self):
        matrix = self.data["matrix"]
        self.assertEqual((matrix["methods"], matrix["who"], matrix["query"]), (METHODS, WHO, QUERY))
        self.assertEqual(list(matrix["grid"]), matrix_paths())
        self.assertEqual([item["args"] for item in self.data["scenarios"]],
                         json.loads(json.dumps(SCENARIOS(), default=lambda raw: raw.hex())
                                    .replace('"raw":', '"raw_hex":')))

    def test_fixture_shape(self):
        outcomes = [self.outcome(number) for number in range(len(self.data["outcomes"]))]
        self.assertFalse([item for item in outcomes if "exception" in item])
        grid = self.data["matrix"]["grid"]
        # PUT and DELETE are never matched here: no call at all, return False.
        for path, cells in grid.items():
            if "/server-" in path:
                continue
            for method in ("PUT", "DELETE"):
                for number in cells[method]:
                    self.assertEqual(self.outcome(number)["calls"], [], (path, method))
        # The hand-offs reach the server game dispatcher for every method and caller.
        for path in ("/api/games/server-submissions", "/api/game-modules/server-sessions/ss-syn"):
            for method in METHODS:
                for number in grid[path][method]:
                    self.assertEqual(self.outcome(number)["calls"][0][0], "dispatch_server_game_route")
        codes = {entry[4] for item in outcomes for entry in item["calls"] if entry[0] == "identity_error"}
        self.assertEqual(codes, {"SYN_DENIED", None, "ENGINE_NOT_FOUND", "ENGINE_GAME_RETIRED"})
        statuses = {entry[1] for item in outcomes for entry in item["calls"] if entry[0] == "send_json"}
        self.assertEqual(statuses, {200, 400, 403, 413})

    def test_matrix_matches_recorded_outcomes(self):
        for path, cells in self.data["matrix"]["grid"].items():
            for method in METHODS:
                for who, number in zip(WHO, cells[method]):
                    with self.subTest(path=path, method=method, who=who):
                        self.assertEqual(run_step(matrix_spec(path, method, who)), self.outcome(number))

    def test_scenarios_match_recorded_outcomes(self):
        for item in self.data["scenarios"]:
            with self.subTest(name=item["args"]["name"]):
                self.assertEqual(run_step(spec_from_args(item["args"])), self.outcome(item["outcome"]))


if __name__ == "__main__":
    unittest.main()
