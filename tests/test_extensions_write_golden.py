"""Golden route table for the extensions write dispatcher (plan 4-5, step b9).

tests/fixtures/extensions_write_golden_4_5.json was recorded from
LearningExtensionsService.write before that dispatcher was split into smaller
private methods. Every step replays one (actor, action, payload) call through
the same method with recording fakes in place of its handlers
(tests/golden_extensions_write.py) and compares the ordered handler calls, the
result or the error that left write(), and, for the branch-order case, the
order in which the branches compared the action. The behavioural tests of the
handlers stay as they are. Synthetic data only.
"""
import json
import unittest

from cloud.learning_extensions import WRITE_ACTIONS
from golden_extensions_write import (
    ACTORS, CASES, FIXTURE, expected_steps, run_case, steps_sha256,
)


def load_fixture():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class ExtensionsWriteGoldenTests(unittest.TestCase):
    def test_fixture_covers_every_action_actor_and_error(self):
        data = load_fixture()
        self.assertEqual(data["write_actions"], sorted(WRITE_ACTIONS))
        self.assertEqual(len(data["write_actions"]), 101)
        by_name = {case["name"]: expected_steps(data, case) for case in data["cases"]}
        built = {case["name"]: case["steps"] for case in CASES()}
        # Every action routes to exactly one handler call for every actor, and the result is its return value.
        for actor in ACTORS:
            steps = by_name["actions_" + actor]
            self.assertEqual([args["action"] for args in built["actions_" + actor]], sorted(WRITE_ACTIONS))
            for step in steps:
                self.assertTrue(step["same_object"], step)
                self.assertEqual(len([c for c in step["calls"] if c.startswith("call:")]), 1, step)
        handlers = {[c for c in step["calls"] if c.startswith("call:")][0].split("(")[0]
                    for step in by_name["actions_teacher"]}
        self.assertEqual(len(handlers), 101)
        steps = [step for name in by_name for step in by_name[name]]
        codes = {step["error"]["code"] for step in steps if "error" in step}
        self.assertEqual(codes, {"ACTION_NOT_FOUND", "INVALID_REQUEST", "SYNTH_CONFLICT"})
        kinds = {step["exception"]["kind"] for step in steps if "exception" in step}
        self.assertEqual(kinds, {"AttributeError", "RuntimeError", "TypeError"})
        # A refused call reaches no handler.
        for name in ("payload_not_dict", "unknown_actions", "bad_action_types"):
            for step in by_name[name]:
                self.assertEqual(step["calls"], [], name)
        # The last branch (processing-save) compares the action once in WRITE_ACTIONS and once per branch.
        order = dict(zip([args["action"] for args in built["branch_order"]], by_name["branch_order"]))
        self.assertEqual(len(order["processing-save"]["compare_order"]), 102)
        self.assertEqual(order["processing-save"]["compare_order"][-1], "processing-save")

    def test_fixture_args_match_the_case_builders(self):
        recorded = [(case["name"], case["steps_sha256"], len(case["expected"]))
                    for case in load_fixture()["cases"]]
        built = [(case["name"], steps_sha256(case["steps"]), len(case["steps"])) for case in CASES()]
        self.assertEqual(recorded, built)

    def test_service_matches_recorded_route_table(self):
        data = load_fixture()
        for recorded, case in zip(data["cases"], CASES()):
            expected = expected_steps(data, recorded)
            actual = run_case(case)
            for index, (args, want, got) in enumerate(zip(case["steps"], expected, actual)):
                with self.subTest(case=case["name"], index=index, args=args):
                    self.assertEqual(got, want)
            self.assertEqual(len(actual), len(expected))


if __name__ == "__main__":
    unittest.main()
