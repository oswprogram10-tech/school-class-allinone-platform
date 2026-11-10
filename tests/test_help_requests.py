"""Golden contract for the class-time help-request queue (W3 step 4).

tests/fixtures/help_requests_golden_w3.json was recorded from
LearningExtensionsService before the pure help-request rules moved. Each case
seeds a synthetic class world and replays its steps through the same actions or
helper methods (tests/golden_help_requests.py), comparing the result or error,
the ordered storage writes and the audit calls of every step. The behavioural
tests in tests/test_help_request_queue.py stay as they are. Synthetic data only.
"""
import json
import unittest
from pathlib import Path

from golden_help_requests import run_case

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "help_requests_golden_w3.json"


def load_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


class HelpRequestGoldenTests(unittest.TestCase):
    def test_fixture_covers_transitions_errors_and_writes(self):
        steps = [step for case in load_cases() for step in case["expected"]]
        codes = {step["error"]["code"] for step in steps if "error" in step}
        self.assertLessEqual({"HELP_STATUS_ORDER", "HELP_STATUS_INVALID", "HELP_REQUEST_NOT_FOUND",
                              "CLASS_ACCESS_DENIED", "INVALID_REQUEST", "GAME_NOT_RUNNING",
                              "ACTIVITY_NOT_FOUND", "ACCOUNT_INACTIVE"}, codes)
        audited = {step["audits"][0][1] for step in steps if step["audits"]}
        self.assertEqual(audited, {"help_request_create", "help_request_reopen",
                                   "help_request_acknowledged", "help_request_resolved"})
        # A step that writes is audited and a step that does not write is not.
        for step in steps:
            self.assertEqual(bool(step["writes"]), bool(step["audits"]))
        self.assertFalse([step for step in steps if "exception" in step])

    def test_service_matches_recorded_results(self):
        for index, case in enumerate(load_cases()):
            with self.subTest(index=index, name=case["name"]):
                self.assertEqual(run_case(case["args"]), case["expected"])


if __name__ == "__main__":
    unittest.main()
