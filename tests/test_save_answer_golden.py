"""Golden contract for the student answer save (plan 4-5, step a7).

tests/fixtures/save_answer_golden_4_5.json was recorded from
AssessmentDataService.save_answer before that method was split into smaller
private methods. Each case seeds a synthetic school world and replays its calls
through the same service method (tests/golden_save_answer.py), comparing the
result or error, the ordered storage calls and the changed documents of every
step. The behavioural tests that already exercise save_answer stay as they are.
Synthetic data only.
"""
import json
import unittest

from golden_save_answer import CASES, FIXTURE, args_digest, run_case


def load_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


class SaveAnswerGoldenTests(unittest.TestCase):
    def test_fixture_covers_errors_results_and_collections(self):
        steps = [step for case in load_cases() for step in case["expected"]]
        self.assertFalse([step for step in steps if "exception" in step])
        codes = {step["error"]["code"] for step in steps if "error" in step}
        self.assertEqual(codes, {
            "CLASS_ACCESS_DENIED", "INVALID_REQUEST", "MIGRATION_REVIEW_REQUIRED", "MIGRATION_HISTORY_READ_ONLY",
            "ASSIGNMENT_NOT_ACTIVE", "NOT_STARTED", "DEADLINE_EXCEEDED", "CONCURRENT_MODIFICATION",
            "ALREADY_SUBMITTED", "OFFLINE_CONFLICT", "OFFLINE_DEVICE_REVOKED"})
        statuses = {step["result"]["status"] for step in steps if "result" in step}
        self.assertEqual(statuses, {"draft", "submitted", "resubmission_complete"})
        self.assertTrue([step for step in steps if "result" in step and "receipt" in step["result"]])
        paths = {path.split("/")[0] for step in steps for path in step["docs_changed"]}
        self.assertEqual(paths, {
            "answers", "answerVersions", "answerVersionMedia", "answerMedia", "gradingResults", "auditLogs",
            "offlineSubmissionOperations"})
        # Every written step opens one transaction and commits it after its reads.
        for step in steps:
            if "tx.commit" in step["db_calls"]:
                self.assertEqual(step["db_calls"].count("transaction"), 1)
                self.assertLess(step["db_calls"].index("transaction"), step["db_calls"].index("tx.commit"))

    def test_fixture_args_match_the_case_builders(self):
        recorded = [{"name": case["name"], "args_sha256": case["args_sha256"]} for case in load_cases()]
        built = [{"name": case["name"], "args_sha256": args_digest(case["args"])} for case in CASES()]
        self.assertEqual(recorded, built)

    def test_service_matches_recorded_results(self):
        built = {case["name"]: case["args"] for case in CASES()}
        for index, case in enumerate(load_cases()):
            with self.subTest(index=index, name=case["name"]):
                self.assertEqual(run_case(built[case["name"]]), case["expected"])


if __name__ == "__main__":
    unittest.main()
