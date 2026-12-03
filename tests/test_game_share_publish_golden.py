"""Golden contract for publishing a game share (plan 4-5, step a2).

tests/fixtures/game_share_publish_golden_4_5.json was recorded from
GameSharesMixin.publish_game_share before that method was split into smaller private
methods. Each case seeds a synthetic world (tests/golden_game_share_publish.py) and replays its
steps through the same service method, comparing the result or error, the ordered Firestore and
bucket calls of every step, and the storage state each step changed. The behavioural tests in
tests/test_firebase_game_sharing.py and tests/test_game_visibility_integration.py stay as they
are. Synthetic data only.
"""
import json
import unittest

from golden_game_share_publish import CASES, FIXTURE, args_digest, run_publish_case


def load_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


class GameSharePublishGoldenTests(unittest.TestCase):
    def test_fixture_covers_results_and_error_codes(self):
        steps = [step for case in load_cases() for step in case["expected"]]
        self.assertFalse([step for step in steps if "exception" in step and "synthetic download" not in
                          step["exception"]["message"]])
        codes = {step["error"]["code"] for step in steps if "error" in step}
        for code in ("SHARE_REVIEW_REQUIRED", "SUBMISSION_OWNER_REQUIRED", "SUBMISSION_NOT_APPROVED",
                     "SHARED_GAME_SOURCE_APPROVAL_REQUIRED", "BUILTIN_CANNOT_BE_SHARED", "MODULE_NOT_INSTALLED",
                     "UNSUPPORTED_RUNTIME_TYPE", "SHARED_GAME_SOURCE_UNAVAILABLE", "SHARED_GAME_INVALID",
                     "SHARED_GAME_SOURCE_INVALID", "STORAGE_UNAVAILABLE", "SHARED_GAME_PACKAGE_TOO_LARGE",
                     "SHARED_GAME_SOURCE_TAMPERED", "INVALID_REQUEST", "GAME_SCAN_BLOCKED", "GAME_SCAN_UNAVAILABLE",
                     "SHARED_GAME_SOURCE_MISMATCH", "SHARED_GAME_SNAPSHOT_TAMPERED",
                     "SHARED_GAME_SNAPSHOT_UNAVAILABLE", "SHARED_GAME_OWNER_MISMATCH", "SHARED_GAME_IMMUTABLE",
                     "SHARED_GAME_STATE_INVALID", "PACKAGE_SOURCE_NOT_APPROVED", "MODULE_STORAGE_INVALID"):
            self.assertIn(code, codes)
        results = [step["result"] for step in steps if "result" in step]
        self.assertTrue([item for item in results if item.get("already_published")])
        self.assertTrue([item for item in results if not item.get("already_published")])
        # Storage calls of one step are recorded in one list: Firestore and bucket calls interleaved.
        mixed = [step for step in steps if any(call.startswith("bucket.upload:") for call in step["calls"])
                 and any(call.startswith("tx.commit") for call in step["calls"])]
        self.assertTrue(mixed)
        for step in mixed:
            calls = step["calls"]
            self.assertLess(next(i for i, call in enumerate(calls) if call.startswith("bucket.upload:")),
                            calls.index("tx.commit"))
        # A revoked approval inside the transaction removes the snapshot the call had just created.
        self.assertTrue([step for step in steps if any(call.startswith("bucket.delete:") for call in step["calls"])])

    def test_fixture_cases_match_the_case_builders(self):
        recorded = [{"name": case["name"], "args_digest": case["args_digest"]} for case in load_cases()]
        self.assertEqual(recorded, [{"name": case["name"], "args_digest": args_digest(case["args"])}
                                    for case in CASES()])

    def test_service_matches_recorded_results(self):
        recorded = {case["name"]: case for case in load_cases()}
        for index, case in enumerate(CASES()):
            with self.subTest(index=index, name=case["name"]):
                self.assertEqual(run_publish_case(case["args"]), recorded[case["name"]]["expected"])


if __name__ == "__main__":
    unittest.main()
