"""Golden contract for AI authoring item normalization (W4).

tests/fixtures/authoring_item_golden_w4.json was recorded from
cloud/ai_authoring.py and 서버/essay_ai_authoring.py before the two identical
copies of _normalize_authoring_item became one shared function; the recorder
required both copies to agree on every case. Synthetic inputs only.
"""
import copy
import json
import unittest
from pathlib import Path

from cloud import ai_authoring, authoring_items
import 서버.essay_ai_authoring as essay_ai_authoring

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "authoring_item_golden_w4.json"


def load_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


def run(function, case):
    item, q_type = copy.deepcopy(case["args"])
    try:
        return {"result": json.loads(json.dumps(function(item, q_type), ensure_ascii=False))}
    except Exception as exc:
        return {"error": {"type": type(exc).__name__, "message": str(exc)}}


class AuthoringItemGoldenTests(unittest.TestCase):
    def test_fixture_covers_every_type_and_error(self):
        cases = load_cases()
        succeeded = {case["args"][1] for case in cases if "result" in case["expected"]}
        self.assertLessEqual(set(ai_authoring.QUESTION_TYPES), succeeded)
        self.assertGreaterEqual(len({case["expected"]["error"]["message"]
                                     for case in cases if "error" in case["expected"]}), 8)

    def test_online_and_local_match_recorded_results(self):
        for side in (ai_authoring, essay_ai_authoring):
            for index, case in enumerate(load_cases()):
                with self.subTest(side=side.__name__, index=index, name=case["name"]):
                    self.assertEqual(run(side._normalize_authoring_item, case), case["expected"])

    def test_both_servers_use_the_shared_function(self):
        self.assertIs(ai_authoring._normalize_authoring_item, authoring_items.normalize_authoring_item)
        self.assertIs(essay_ai_authoring._normalize_authoring_item, authoring_items.normalize_authoring_item)

    def test_module_imports_only_json_and_question_rules(self):
        import ast
        tree = ast.parse(Path(authoring_items.__file__).read_text(encoding="utf-8"))
        modules = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        modules |= {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        self.assertEqual(modules, {"__future__", "json", "typing", "question_types"})


if __name__ == "__main__":
    unittest.main()
