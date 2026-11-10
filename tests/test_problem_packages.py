"""Golden contract for teacher problem share/package/rubric transforms (W3 step 2).

tests/fixtures/problem_packages_golden_w3.json was recorded from
LearningExtensionsService before the pure transforms moved. Each case is
replayed through the same public service methods with in-memory fakes
(tests/golden_problem_packages.py), so ownership checks, storage, attachment
reads and audit stay at the service boundary. Synthetic data only.
"""
import json
import unittest
from pathlib import Path

from golden_problem_packages import run_case

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "problem_packages_golden_w3.json"
KINDS = {"author_metadata", "export", "preview", "share_groups", "import", "publish", "rubric_templates"}


def load_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


class ProblemPackageGoldenTests(unittest.TestCase):
    def test_fixture_covers_every_transform_with_success_and_failure(self):
        cases = load_cases()
        self.assertEqual({case["kind"] for case in cases}, KINDS)
        for kind in KINDS - {"rubric_templates"}:
            outcomes = {"error" in case["expected"] for case in cases if case["kind"] == kind}
            self.assertEqual(outcomes, {True, False}, kind)

    def test_service_matches_recorded_results(self):
        for index, case in enumerate(load_cases()):
            with self.subTest(index=index, kind=case["kind"], name=case["name"]):
                self.assertEqual(run_case(case["kind"], case["args"]), case["expected"])


if __name__ == "__main__":
    unittest.main()
