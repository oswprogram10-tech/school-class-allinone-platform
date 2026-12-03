"""Route table golden for the classroom PC game API (plan 4-5, step b6).

tests/fixtures/game_api_local_golden_4_5.json was recorded from
``서버.game_api.dispatch`` before that function was split. Every address the
function names (times method and identity, plus a cross-site column) and a list
of targeted cases are replayed through the same function with recording fakes
(tests/golden_game_api_local.py); each step must produce the same ordered
calls, responses and return value or escaping exception. The behavioural game
tests stay as they are. Synthetic data only; no game process is started.
"""
import unittest

from golden_game_api_local import CASES, MATRIX_COLUMNS, expected, load, matrix_args, matrix_paths, run_case


class GameApiLocalGoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load()

    def steps(self):
        records = [int(ref) for refs in self.data["rows"].values() for ref in refs.split(" ")]
        records += [case["record"] for case in self.data["cases"]]
        return [expected(self.data, record) for record in records]

    def test_fixture_layout_matches_the_builders(self):
        self.assertEqual(self.data["columns"], MATRIX_COLUMNS)
        self.assertEqual(list(self.data["rows"]), matrix_paths())
        recorded = [{"name": case["name"], "args": case["args"]} for case in self.data["cases"]]
        self.assertEqual(recorded, CASES())

    def test_fixture_covers_statuses_and_escapes(self):
        events = [event for step in self.steps() for event in step]
        statuses = {event.split(" ")[1] for event in events if event.startswith("h.json ")}
        self.assertEqual(statuses, {"200", "400", "401", "403", "404", "405", "409", "413", "502", "503"})
        escapes = {event.split(":")[0] for event in events if event.startswith("raise ")}
        self.assertEqual(escapes, {"raise AttributeError", "raise KeyError", "raise OSError", "raise TypeError"})
        self.assertIn("return False", events)

    def test_cross_site_requests_are_refused_first(self):
        column = self.data["columns"].index("POST teacher cross-site")
        for path, refs in self.data["rows"].items():
            step = expected(self.data, int(refs.split(" ")[column]))
            if step[-1] != "return False":
                with self.subTest(path=path):
                    self.assertEqual(step[-3:-1], ["h.same_origin", step[-2]])
                    self.assertTrue(step[-2].startswith("h.json 403 "), step)

    def test_only_these_addresses_answer_without_a_login(self):
        opened = set()
        for path, refs in self.data["rows"].items():
            for column, ref in zip(self.data["columns"], refs.split(" ")):
                replies = [e for e in expected(self.data, int(ref)) if e.startswith("h.json ")]
                if column.endswith(" none") and replies and replies[-1].startswith("h.json 200 "):
                    opened.add((column.split(" ")[0], path))
        self.assertEqual(opened, {("GET", "/api/alley8/status"), ("GET", "/api/donut/status"),
                                  ("GET", "/api/modx/status")})

    def test_route_matrix_matches_recorded_steps(self):
        for path, refs in self.data["rows"].items():
            with self.subTest(path=path):
                for column, ref in zip(self.data["columns"], refs.split(" ")):
                    self.assertEqual(run_case(matrix_args(path, column)), expected(self.data, int(ref)),
                                     f"{path} [{column}]")

    def test_targeted_cases_match_recorded_steps(self):
        for case in self.data["cases"]:
            with self.subTest(name=case["name"]):
                self.assertEqual(run_case(case["args"]), expected(self.data, case["record"]))


if __name__ == "__main__":
    unittest.main()
