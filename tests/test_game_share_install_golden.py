"""Golden contract for installing a shared game (plan 4-5, step a3).

tests/fixtures/game_share_install_golden_4_5.json was recorded from
GameSharesMixin.install_game_share before that method was split into smaller private
methods. Each case seeds a synthetic world (tests/golden_game_share_install.py, built on the
publish golden harness) and replays its steps through the same service method, comparing the
result or error, the ordered Firestore and bucket calls of every step, and the storage state
each step changed. The behavioural tests in tests/test_firebase_game_sharing.py,
tests/test_game_products.py and tests/test_game_visibility_integration.py stay as they are.
Synthetic data only.
"""
import json
import unittest

from golden_game_share_install import CASES, FIXTURE, args_digest, run_install_case


def load_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


class GameShareInstallGoldenTests(unittest.TestCase):
    def test_fixture_covers_results_and_error_codes(self):
        steps = [step for case in load_cases() for step in case["expected"]]
        self.assertFalse([step for step in steps if "exception" in step])
        codes = {step["error"]["code"] for step in steps if "error" in step}
        for code in ("SHARED_GAME_REVIEW_REQUIRED", "SHARED_GAME_NOT_FOUND", "SHARED_GAME_WITHDRAWN",
                     "MARKETPLACE_PAYMENT_REQUIRED", "SHARED_GAME_INVALID", "SHARED_GAME_STORAGE_INVALID",
                     "STORAGE_UNAVAILABLE", "SHARED_GAME_SNAPSHOT_UNAVAILABLE", "SHARED_GAME_PACKAGE_TOO_LARGE",
                     "SHARED_GAME_PACKAGE_TAMPERED", "SHARED_GAME_SOURCE_APPROVAL_REQUIRED",
                     "SUBMISSION_APPROVAL_REQUIRED", "SUBMISSION_NOT_FOUND", "INVALID_REQUEST",
                     "PACKAGE_SOURCE_NOT_APPROVED", "SHARED_GAME_PACKAGE_MISMATCH", "SHARED_GAME_ID_CONFLICT",
                     "GAME_STORAGE_QUOTA_EXCEEDED", "STORAGE_STAGING_FAILED", "MODULE_VERSION_CONFLICT",
                     "MODULE_OWNER_REQUIRED", "MODULE_IN_USE"):
            self.assertIn(code, codes)
        results = [step["result"] for step in steps if "result" in step]
        self.assertTrue([item for item in results if item["already_installed"]])
        self.assertTrue([item for item in results if not item["already_installed"]])
        self.assertTrue([item for item in results if item.get("storage_layout") == "product-pointer-v1"])
        self.assertTrue([item for item in results if item.get("submission_id")])
        # A copy install reads the snapshot, stages files, then commits: bucket and Firestore calls interleave.
        for step in steps:
            calls = step["calls"]
            if "result" in step and any(call.startswith("bucket.upload:") for call in calls):
                self.assertLess(next(i for i, call in enumerate(calls) if call.startswith("bucket.download:")),
                                next(i for i, call in enumerate(calls) if call.startswith("bucket.upload:")))
                self.assertLess(next(i for i, call in enumerate(calls) if call.startswith("bucket.upload:")),
                                calls.index("tx.commit"))

    def test_fixture_cases_match_the_case_builders(self):
        recorded = [{"name": case["name"], "args_digest": case["args_digest"]} for case in load_cases()]
        self.assertEqual(recorded, [{"name": case["name"], "args_digest": args_digest(case["args"])}
                                    for case in CASES()])

    def test_service_matches_recorded_results(self):
        recorded = {case["name"]: case for case in load_cases()}
        for index, case in enumerate(CASES()):
            with self.subTest(index=index, name=case["name"]):
                self.assertEqual(run_install_case(case["args"]), recorded[case["name"]]["expected"])


if __name__ == "__main__":
    unittest.main()
