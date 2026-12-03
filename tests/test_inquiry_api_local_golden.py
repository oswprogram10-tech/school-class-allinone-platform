"""Route table golden for the classroom PC inquiry API (plan 4-5, step b4).

tests/fixtures/inquiry_api_local_golden_4_5.json was recorded from
``서버.inquiry_api.dispatch`` before that function was split. Every action the
function names (times method, identity, query, body and origin) and a list of
targeted cases are replayed through the same function with recording fakes
(tests/golden_inquiry_api_local.py); each step must produce the same ordered
calls, SQL reads, responses, headers and return value or escaping exception.
The behavioural inquiry tests stay as they are. Synthetic data only.
"""
import ast
import unittest
from pathlib import Path

from golden_inquiry_api_local import (ACTIONS, CASES, MATRIX_COLUMNS, P, expected, load, matrix_args,
                                      matrix_paths, run_case)

SOURCE = Path(__file__).resolve().parent.parent / "서버" / "inquiry_api.py"


def compared_actions():
    """Every string the module compares ``action`` with, in source order."""
    found = []
    for node in ast.walk(ast.parse(SOURCE.read_text(encoding="utf-8"))):
        if (isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == "action"
                and isinstance(node.ops[0], ast.Eq) and isinstance(node.comparators[0], ast.Constant)):
            found.append((node.lineno, node.comparators[0].value))
    return [value for _, value in sorted(found)]


class InquiryApiLocalGoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load()

    def steps(self):
        records = [int(ref) for refs in self.data["rows"].values() for ref in refs.split(" ")]
        records += [case["record"] for case in self.data["cases"]]
        return [expected(self.data, record) for record in records]

    def test_matrix_names_every_compared_action(self):
        self.assertEqual(sorted(set(compared_actions())), sorted(ACTIONS))
        self.assertEqual(len(ACTIONS), len(set(ACTIONS)))

    def test_fixture_layout_matches_the_builders(self):
        self.assertEqual(self.data["columns"], MATRIX_COLUMNS)
        self.assertEqual(list(self.data["rows"]), matrix_paths())
        recorded = [{"name": case["name"], "args": case["args"]} for case in self.data["cases"]]
        self.assertEqual(recorded, CASES())

    def test_fixture_covers_statuses_and_escapes(self):
        events = [event for step in self.steps() for event in step]
        statuses = {event.split(" ")[1] for event in events if event.startswith("h.json ")}
        statuses |= {event[len("h.send_response("):-1] for event in events if event.startswith("h.send_response(")}
        self.assertEqual(statuses, {"200", "201", "400", "401", "403", "404", "405", "409", "413", "429", "500"})
        escapes = {event.split(":")[0] for event in events if event.startswith("raise ")}
        self.assertEqual(escapes, {"raise RuntimeError", "raise BrokenPipeError"})
        self.assertIn("return False", events)

    def test_only_code_info_and_join_answer_without_a_cookie(self):
        opened = set()
        for path, refs in self.data["rows"].items():
            for column, ref in zip(self.data["columns"], refs.split(" ")):
                step = expected(self.data, int(ref))
                if not column.endswith(" none") or step == ["return False"]:
                    continue
                if not any(event.startswith("h.json 401 ") for event in step):
                    opened.add((column.split(" ")[0], path))
        inquiry = [path for path in matrix_paths() if path.startswith(P)]
        self.assertEqual(opened, {("GET", P + "code-info"), ("POST", P + "join")}
                         | {(method, path) for path in inquiry for method in ("HEAD", "PUT")})

    def test_route_matrix_matches_recorded_steps(self):
        for path, refs in self.data["rows"].items():
            with self.subTest(path=path):
                got = [run_case(matrix_args(path, column)) for column in self.data["columns"]]
                want = [expected(self.data, int(ref)) for ref in refs.split(" ")]
                for column, got_step, want_step in zip(self.data["columns"], got, want):
                    self.assertEqual(got_step, want_step, f"{path} [{column}]")

    def test_targeted_cases_match_recorded_steps(self):
        for case in self.data["cases"]:
            with self.subTest(name=case["name"]):
                self.assertEqual(run_case(case["args"]), expected(self.data, case["record"]))


if __name__ == "__main__":
    unittest.main()
