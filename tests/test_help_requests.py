"""Golden contract for the class-time help-request queue (W3 step 4).

tests/fixtures/help_requests_golden_w3.json was recorded from
LearningExtensionsService before the pure help-request rules moved. Each case
seeds a synthetic class world and replays its steps through the same actions or
helper methods (tests/golden_help_requests.py), comparing the result or error,
the ordered storage writes and the audit calls of every step. The behavioural
tests in tests/test_help_request_queue.py stay as they are. Synthetic data only.
"""
import ast
import json
import unittest
from pathlib import Path

from cloud import help_requests, learning_extensions
from cloud.identity import IdentityError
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


class HelpRequestModuleBoundaryTests(unittest.TestCase):
    def test_module_has_no_storage_session_or_service_imports(self):
        # Rules only. Authorization, context lookups, helpRequests/selfReflections
        # reads, both transactions and audit stay in LearningExtensionsService.
        tree = ast.parse(Path(help_requests.__file__).read_text(encoding="utf-8"))
        imported, from_names = set(), {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add(node.module or "")
                from_names.setdefault(node.module, set()).update(alias.name for alias in node.names)
        self.assertEqual(imported, {"base64", "json", "identity", "learning_common"})
        self.assertEqual(from_names["identity"], {"IdentityError"})
        self.assertEqual(from_names["learning_common"], {"iso", "text"})
        self.assertNotIn("datetime", Path(help_requests.__file__).read_text(encoding="utf-8").split('"""', 2)[2])

    def test_service_keeps_names_and_shares_constants(self):
        for name in ("HELP_CONTEXT_TYPES", "HELP_ACTIVE_STATUSES", "HELP_STATUS_LABELS", "HELP_ID_PREFIX"):
            self.assertIs(getattr(learning_extensions, name), getattr(help_requests, name), name)
        service = learning_extensions.LearningExtensionsService
        for name in ("_help_request_id", "_help_request_key", "_help_request_identity", "_help_request_ref",
                     "_help_stored_request_id", "_help_status_label", "_help_context_title", "_help_public",
                     "_help_active_memberships", "_help_latest_reflections", "_help_legacy_doc",
                     "_help_student_name", "_help_context_for_student", "get_help_requests",
                     "get_my_help_requests", "create_student_help_request", "update_help_request_status"):
            self.assertTrue(callable(getattr(service, name)), name)

    def test_status_change_follows_the_order_and_never_mutates_its_input(self):
        doc = {"id": "h", "class_id": "c", "status": "requested", "history": []}
        snapshot = json.dumps(doc, sort_keys=True)
        new_doc, view = help_requests.status_change(doc, "h", "c", "acknowledged", "t", "교사", "반", "now")
        self.assertEqual((new_doc["status"], new_doc["acknowledged_by_id"], view["class_name"]),
                         ("acknowledged", "t", "반"))
        self.assertEqual(json.dumps(doc, sort_keys=True), snapshot)
        self.assertEqual(help_requests.status_change(new_doc, "h", "c", "acknowledged", "t", "교사", "반", "later")[0],
                         None)
        with self.assertRaises(IdentityError) as caught:
            help_requests.status_change(doc, "h", "c", "resolved", "t", "교사", "반", "now")
        self.assertEqual(caught.exception.code, "HELP_STATUS_ORDER")

    def test_latest_need_help_breaks_ties_by_document_id(self):
        same = "2026-11-11T00:00:00+00:00"
        latest = help_requests.latest_need_help([
            ("b", {"student_id": "s", "understanding": "need_help", "created_at": same}),
            ("a", {"student_id": "s", "understanding": "confident", "created_at": same}),
            ("c", {"student_id": "", "understanding": "need_help", "created_at": same}),
        ])
        self.assertEqual(list(latest), ["s"])
        self.assertEqual(latest["s"]["understanding"], "need_help")


if __name__ == "__main__":
    unittest.main()
