"""Route table golden for the classroom PC essay API (plan 4-5, step b5).

tests/fixtures/essay_api_local_golden_4_5.json was recorded from
``서버.essay_api.dispatch`` before that function was split. Every address the
function names (times method, identity, query and origin) and a list of
targeted cases are replayed through the same function with recording fakes
(tests/golden_essay_api_local.py); each step must produce the same ordered
calls, responses, headers and return value or escaping exception. The
behavioural essay tests stay as they are. Synthetic data only.
"""
import unittest

from golden_essay_api_local import (CASES, MATRIX_COLUMNS, expected, load, matrix_args, matrix_paths,
                                    run_case)


class EssayApiLocalGoldenTests(unittest.TestCase):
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
        statuses |= {event[len("h.send_response("):-1] for event in events if event.startswith("h.send_response(")}
        self.assertEqual(statuses, {"200", "201", "400", "401", "403", "404", "405", "409", "413", "503"})
        escapes = {event.split(":")[0] for event in events if event.startswith("raise ")}
        self.assertEqual(escapes, {"raise RuntimeError", "raise AttributeError"})
        self.assertIn("return False", events)

    def test_only_these_addresses_answer_without_a_cookie(self):
        columns = self.data["columns"]
        opened = set()
        for path, refs in self.data["rows"].items():
            for column, ref in zip(columns, refs.split(" ")):
                step = expected(self.data, int(ref))
                if column.endswith(" none") and step != ["return False"] and "svc.authenticate('')" not in step:
                    opened.add((column.split(" ")[0], path))
        essay = "/api/essay/"
        self.assertEqual(opened, {
            ("GET", essay + "public-anonymous-compare"), ("GET", essay + "restore-backup"),
            ("HEAD", essay + "restore-backup"), ("POST", essay + "restore-backup"), ("PUT", essay + "restore-backup"),
            ("HEAD", essay + "public-anonymous-compare"), ("POST", essay + "public-anonymous-compare"),
            ("PUT", essay + "public-anonymous-compare"),
            ("POST", essay + "register"), ("POST", essay + "login"), ("POST", essay + "lesson-login"),
            ("POST", essay + "recover"),
        } | {(method, path) for path in matrix_paths() for method in ("HEAD", "PUT")
             if path.startswith(("/api/essay/", "/api/games/content-")) and not path.endswith("/restore-backup")})

    def test_route_matrix_matches_recorded_steps(self):
        for path, refs in self.data["rows"].items():
            with self.subTest(path=path):
                got = [run_case(matrix_args(path, column)) for column in self.data["columns"]]
                want = [expected(self.data, int(ref)) for ref in refs.split(" ")]
                for column, got_step, want_step in zip(self.data["columns"], got, want):
                    self.assertEqual(got_step, want_step, f"{path} [{column}]")

    def test_removed_education_office_addresses_answer_like_unknown_actions(self):
        unknown = [expected(self.data, int(ref)) for ref in self.data["rows"]["/api/essay/unknown-action"].split(" ")]
        for action in ("education-office-csv-preview", "education-office-csv-download"):
            path = "/api/essay/" + action
            self.assertNotIn(path, self.data["rows"])
            got = [run_case(matrix_args(path, column)) for column in self.data["columns"]]
            self.assertEqual(got, unknown, path)

    def test_targeted_cases_match_recorded_steps(self):
        for case in self.data["cases"]:
            with self.subTest(name=case["name"]):
                self.assertEqual(run_case(case["args"]), expected(self.data, case["record"]))


if __name__ == "__main__":
    unittest.main()
