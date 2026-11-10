"""Golden contract for the reflection summary and student support profiles (W3 step 5).

tests/fixtures/student_support_golden_w3.json was recorded from
LearningExtensionsService before the pure rules moved. Each case seeds a
synthetic class world and replays its steps through the same actions
(tests/golden_student_support.py, sharing the help-request harness), comparing
the result or error, the ordered storage writes and the audit calls of every
step. Synthetic data only.
"""
import json
import unittest
from pathlib import Path

from golden_student_support import run_case

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "student_support_golden_w3.json"


def load_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


class StudentSupportGoldenTests(unittest.TestCase):
    def test_fixture_covers_both_features_errors_and_writes(self):
        steps = [step for case in load_cases() for step in case["expected"]]
        codes = {step["error"]["code"] for step in steps if "error" in step}
        self.assertLessEqual({"CLINICAL_LABEL_FORBIDDEN", "SUPPORT_ACCESS_DENIED", "CLASS_ACCESS_DENIED",
                              "INVALID_REQUEST", "AUTH_REQUIRED", "ASSIGNMENT_NOT_FOUND"}, codes)
        self.assertTrue(any("answered_count" in step.get("result", {}) for step in steps))
        audited = {step["audits"][0][1] for step in steps if step["audits"]}
        self.assertEqual(audited, {"support_profile_saved"})
        for step in steps:
            self.assertEqual(bool(step["writes"]), bool(step["audits"]))
            for write in step["writes"]:
                self.assertEqual(write[:2], ["set", "supportProfiles"])

    def test_service_matches_recorded_results(self):
        for index, case in enumerate(load_cases()):
            with self.subTest(index=index, name=case["name"]):
                self.assertEqual(run_case(case["args"]), case["expected"])


if __name__ == "__main__":
    unittest.main()
