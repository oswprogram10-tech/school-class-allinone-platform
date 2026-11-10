"""Golden contract for teacher problem share/package/rubric transforms (W3 step 2).

tests/fixtures/problem_packages_golden_w3.json was recorded from
LearningExtensionsService before the pure transforms moved. Each case is
replayed through the same public service methods with in-memory fakes
(tests/golden_problem_packages.py), so ownership checks, storage, attachment
reads and audit stay at the service boundary. Synthetic data only.
"""
import ast
import json
import unittest
from pathlib import Path

from cloud import learning_extensions, problem_packages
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


class ProblemPackageModuleBoundaryTests(unittest.TestCase):
    def test_module_has_no_storage_session_or_marketplace_imports(self):
        # Error type, text check, review keys and question rules only; ownership,
        # marketplace access, storage and audit stay in LearningExtensionsService.
        tree = ast.parse(Path(problem_packages.__file__).read_text(encoding="utf-8"))
        imported, from_names = set(), {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module or "")
                from_names.setdefault(node.module, set()).update(alias.name for alias in node.names)
        self.assertEqual(imported, {"copy", "hashlib", "json", "re", "identity", "learning_common",
                                    "assessment_data", "question_types"})
        self.assertEqual(from_names["assessment_data"], {"REVIEW_KEYS"})
        self.assertEqual(from_names["identity"], {"IdentityError"})

    def test_service_names_point_at_the_single_definitions(self):
        for name in ("LEVEL_TEMPLATES", "PROBLEM_BUNDLE_FORMAT", "PROBLEM_BUNDLE_MAX_ITEMS",
                     "PROBLEM_SHARE_MAX_ATTACHMENT_BYTES"):
            self.assertIs(getattr(learning_extensions, name), getattr(problem_packages, name), name)
        self.assertIs(learning_extensions._canonical_json, problem_packages.canonical_json)

    def test_rubric_templates_are_independent_copies(self):
        first = problem_packages.rubric_templates()
        first["3_level"][0]["label"] = "바뀜"
        self.assertEqual(problem_packages.rubric_templates(), problem_packages.LEVEL_TEMPLATES)
        self.assertEqual(problem_packages.LEVEL_TEMPLATES["3_level"][0]["label"], "미도달")


if __name__ == "__main__":
    unittest.main()
