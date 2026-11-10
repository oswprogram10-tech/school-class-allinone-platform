"""Golden contract for the reflection summary and student support profiles (W3 step 5).

tests/fixtures/student_support_golden_w3.json was recorded from
LearningExtensionsService before the pure rules moved. Each case seeds a
synthetic class world and replays its steps through the same actions
(tests/golden_student_support.py, sharing the help-request harness), comparing
the result or error, the ordered storage writes and the audit calls of every
step. Synthetic data only.
"""
import ast
import json
import unittest
from pathlib import Path

from cloud import learning_extensions, student_support
from cloud.identity import IdentityError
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


class StudentSupportModuleBoundaryTests(unittest.TestCase):
    def test_module_has_no_storage_session_or_service_imports(self):
        # Rules only. Authorization, reads, the profile write, audit and the
        # clock stay in LearningExtensionsService.
        source = Path(student_support.__file__).read_text(encoding="utf-8")
        imported, from_names = set(), {}
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module or "")
                from_names.setdefault(node.module, set()).update(alias.name for alias in node.names)
        self.assertEqual(imported, {"identity", "learning_common"})
        self.assertEqual(from_names["identity"], {"IdentityError"})
        self.assertEqual(from_names["learning_common"], {"iso", "text"})

    def test_service_keeps_names_and_shares_constants(self):
        self.assertIs(learning_extensions.ALLOWED_RESPONSE_MODES, student_support.ALLOWED_RESPONSE_MODES)
        self.assertIs(learning_extensions.FORBIDDEN_CLINICAL_TERMS, student_support.FORBIDDEN_CLINICAL_TERMS)
        service = learning_extensions.LearningExtensionsService
        for name in ("get_reflections_summary", "save_support_profile", "get_support_profile"):
            self.assertTrue(callable(getattr(service, name)), name)

    def test_clinical_check_runs_on_every_value_before_mode(self):
        with self.assertRaises(IdentityError) as caught:
            student_support.check_no_clinical_label({"class_id": "c", "x": ["Syndrome"]})
        self.assertEqual(caught.exception.code, "CLINICAL_LABEL_FORBIDDEN")
        student_support.check_no_clinical_label({"preferred_response_mode": "nope"})
        with self.assertRaises(IdentityError):
            student_support.response_mode_from({"preferred_response_mode": "nope"})
        self.assertEqual(student_support.response_mode_from({}), "text")

    def test_summary_latest_choice_keeps_first_on_ties(self):
        refs = student_support.latest_reflection_per_student([
            {"student_id": "s", "understanding": "need_help", "created_at": "2026-11-11"},
            {"student_id": "s", "understanding": "confident", "created_at": "2026-11-11"},
            {"student_id": "", "understanding": "confident", "created_at": "2026-11-12"},
        ])
        summary = student_support.reflection_summary(1, refs, {"s": "학생"})
        self.assertEqual((summary["need_help_count"], summary["confident_count"], summary["unanswered_count"]),
                         (1, 0, 0))


if __name__ == "__main__":
    unittest.main()
