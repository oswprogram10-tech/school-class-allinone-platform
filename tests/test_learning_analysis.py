"""Golden contract for the online learning response analysis (W3).

The expected values in tests/fixtures/learning_analysis_golden_w3.json were
recorded from LearningExtensionsService before the analysis was moved. They
cover option metadata, answer selection, per-format response snapshots and the
per-version summaries used by get_statistics. Synthetic inputs only; no
storage, network or real records are touched.
"""
import json
import unittest
from pathlib import Path

from cloud.learning_extensions import LearningExtensionsService

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "learning_analysis_golden_w3.json"
METHODS = {
    "question_config": "_question_config",
    "choice_options": "choice_options",
    "choice_selection": "choice_selection",
    "response_snapshot": "response_snapshot",
    "choice_summary": "choice_summary",
}


def load_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


def call(function, case):
    args = list(case["args"])
    if case["kind"] == "choice_summary":
        args[2] = set(args[2])
    return json.loads(json.dumps(function(*args), ensure_ascii=False))


class LearningAnalysisGoldenTests(unittest.TestCase):
    def test_fixture_covers_every_function_and_format(self):
        cases = load_cases()
        self.assertEqual({case["kind"] for case in cases}, set(METHODS))
        formats = {case["expected"]["format"] for case in cases if case["kind"] == "choice_summary"}
        self.assertEqual(formats, {"single_choice", "matching", "ordering", "short_answer",
                                   "fill_in_blank", "essay", "unsupported"})

    def test_service_methods_match_recorded_results(self):
        service = object.__new__(LearningExtensionsService)
        for index, case in enumerate(load_cases()):
            with self.subTest(index=index, kind=case["kind"], name=case["name"]):
                method = getattr(service, METHODS[case["kind"]])
                self.assertEqual(call(method, case), case["expected"])


if __name__ == "__main__":
    unittest.main()
