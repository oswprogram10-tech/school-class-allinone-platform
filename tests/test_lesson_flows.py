"""Golden contract for teacher lesson-flow save, run, resume and recovery (W3 step 3).

tests/fixtures/lesson_flows_golden_w3.json was recorded from
LearningExtensionsService before the pure lesson-flow rules moved. Each case is
replayed through the same service methods with in-memory fakes
(tests/golden_lesson_flows.py) and compares the result or error, the ordered
storage writes and every call into the assignment, inquiry and game services,
so duplicate assignments or rooms and changed persistence order are caught.
Synthetic data only.
"""
import json
import unittest
from pathlib import Path

from golden_lesson_flows import run_case

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "lesson_flows_golden_w3.json"
KINDS = {"normalize", "stale", "step_key", "response", "save", "list", "run", "resume"}


def load_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


def failed(expected):
    return "error" in expected or "exception" in expected


class LessonFlowGoldenTests(unittest.TestCase):
    def test_fixture_covers_every_kind_with_success_and_failure(self):
        cases = load_cases()
        self.assertEqual({case["kind"] for case in cases}, KINDS)
        for kind in ("normalize", "save", "list", "run", "resume"):
            outcomes = {failed(case["expected"]) for case in cases if case["kind"] == kind}
            self.assertEqual(outcomes, {True, False}, kind)
        statuses = {case["expected"]["result"].get("status") for case in cases
                    if case["kind"] in {"run", "resume"} and "result" in case["expected"]}
        self.assertLessEqual({"completed", "partial", "failed", "running"}, statuses)

    def test_service_matches_recorded_results(self):
        for index, case in enumerate(load_cases()):
            with self.subTest(index=index, kind=case["kind"], name=case["name"]):
                self.assertEqual(run_case(case["kind"], case["args"]), case["expected"])


if __name__ == "__main__":
    unittest.main()
