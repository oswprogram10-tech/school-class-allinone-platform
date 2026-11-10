"""Golden contract for teacher lesson-flow save, run, resume and recovery (W3 step 3).

tests/fixtures/lesson_flows_golden_w3.json was recorded from
LearningExtensionsService before the pure lesson-flow rules moved. Each case is
replayed through the same service methods with in-memory fakes
(tests/golden_lesson_flows.py) and compares the result or error, the ordered
storage writes and every call into the assignment, inquiry and game services,
so duplicate assignments or rooms and changed persistence order are caught.
Synthetic data only.
"""
import ast
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cloud import learning_extensions, lesson_flows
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


class LessonFlowModuleBoundaryTests(unittest.TestCase):
    def test_module_has_no_storage_session_or_service_imports(self):
        # Rules only. Authorization, template access, source reads, assignment,
        # inquiry and game calls, run storage, the resume claim and audit stay in
        # LearningExtensionsService.
        tree = ast.parse(Path(lesson_flows.__file__).read_text(encoding="utf-8"))
        imported, from_names = set(), {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module or "")
                from_names.setdefault(node.module, set()).update(alias.name for alias in node.names)
        self.assertEqual(imported, {"hashlib", "re", "datetime", "identity", "learning_common"})
        self.assertEqual(from_names["identity"], {"IdentityError"})
        self.assertEqual(from_names["learning_common"], {"iso", "text"})

    def test_service_keeps_side_effects_and_delegates_rules(self):
        self.assertIs(learning_extensions.LESSON_FLOW_MAX_STEPS, lesson_flows.LESSON_FLOW_MAX_STEPS)
        service = learning_extensions.LearningExtensionsService
        # Tests and course publication replace or call these methods by name.
        for name in ("_run_lesson_flow_step", "_lesson_flow_execute", "_lesson_flow_launch_room",
                     "_lesson_flow_stale", "_lesson_flow_step_key", "_lesson_flow_run_response",
                     "_normalize_lesson_flow"):
            self.assertTrue(callable(getattr(service, name)), name)

    def test_normalize_reads_sources_only_through_lookups_in_step_order(self):
        seen = []

        def lookup(kind):
            def read(doc_id):
                seen.append((kind, doc_id))
                return {"author_id": "t1", "teacher_id": "t1"}
            return read
        flow = lesson_flows.normalize_lesson_flow(
            "t1", {"steps": [{"kind": "game", "game_id": "g", "reflection_problem_id": "p2"},
                             {"kind": "inquiry", "activity_id": "a"},
                             {"kind": "assignment", "problem_id": "p1"}]},
            None, lookup("problem"), lookup("activity"))
        self.assertEqual(seen, [("problem", "p2"), ("activity", "a"), ("problem", "p1")])
        self.assertEqual(len(flow["steps"]), 3)

    def test_stale_uses_the_given_clock(self):
        now = datetime(2026, 11, 10, 1, 0, tzinfo=timezone.utc)
        self.assertFalse(lesson_flows.is_stale(now - timedelta(minutes=10), now))
        self.assertTrue(lesson_flows.is_stale(now - timedelta(minutes=10, seconds=1), now))


if __name__ == "__main__":
    unittest.main()
