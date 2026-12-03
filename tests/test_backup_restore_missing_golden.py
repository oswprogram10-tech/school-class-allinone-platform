"""Golden contract for the active restore (plan 4-5, step c3).

tests/fixtures/backup_restore_missing_golden_4_5.json was recorded from
BackupRestoreMixin.restore_missing before that method was split into smaller
private methods. Each case copies a synthetic world built by the real backup
code, runs the restore through recording proxies (tests/golden_backup_restore_missing.py)
and compares the ordered storage calls, the result or error, and every
document and object that changed. The sweeps fail each storage call in turn
(before or after it takes effect) and fix the rollback that follows: its call
order, the operation record, whether the owner lock is kept, and what is left.
The behavioural tests in tests/test_firebase_backup*.py stay as they are.
Synthetic data only.
"""
import json
import unittest

from golden_backup_restore_missing import (CASES, FIXTURE, SWEEPS, case_calls, fixture_outcome, run_case,
                                           sweep_args, sweep_runs, unpack)


def load():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class BackupRestoreMissingGoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = load()
        cls.calls = {case["name"]: case_calls(cls.fixture, case["name"]) for case in cls.fixture["cases"]}

    def outcomes(self):
        fixture = self.fixture
        found = [fixture_outcome(fixture, case["outcome"]) for case in fixture["cases"]]
        found += [fixture_outcome(fixture, run[3]) for sweep in fixture["sweeps"] for run in sweep["runs"]]
        return found

    def test_fixture_args_match_the_case_builders(self):
        recorded = [{"name": case["name"], "args": case["args"]} for case in self.fixture["cases"]]
        self.assertEqual(recorded, CASES())
        self.assertEqual([{key: sweep[key] for key in ("name", "base", "range")} for sweep in self.fixture["sweeps"]],
                         SWEEPS())

    def test_sweeps_cover_every_injectable_call_of_their_base(self):
        args = {case["name"]: case["args"] for case in self.fixture["cases"]}
        for sweep in self.fixture["sweeps"]:
            with self.subTest(sweep=sweep["name"]):
                expected = sweep_runs(sweep, args[sweep["base"]], self.calls[sweep["base"]])
                self.assertEqual([(k, mode) for k, mode, _suffix, _outcome in sweep["runs"]], expected)
        main = next(sweep for sweep in self.fixture["sweeps"] if sweep["name"] == "main")
        self.assertGreater(len({run[0] for run in main["runs"]}), 1000)
        # The rollback sweep's base fails the final operation update of a full restore.
        base = self.calls["final_update_fails_and_everything_is_rolled_back"]
        self.assertTrue([line for line in base if line.startswith("update backupRestoreOperations/$op")
                         and line.endswith("!raise")])

    def test_fixture_covers_every_exit_of_the_restore(self):
        outcomes = self.outcomes()
        codes = {item["error"].get("code") for item in outcomes if "error" in item}
        self.assertTrue({"TEACHER_REQUIRED", "ACCOUNT_INACTIVE", "RESTORE_CONFIRMATION_REQUIRED",
                         "RESTORE_REQUIRES_MAINTENANCE", "BACKUP_REQUEST_INVALID", "BACKUP_NOT_FOUND",
                         "BACKUP_VERIFICATION_FAILED", "RESTORE_LIMIT_EXCEEDED", "REHEARSAL_BOUNDARY_INVALID",
                         "RESTORE_PLAN_STALE", "RESTORE_PLAN_BLOCKED", "RESTORE_IN_PROGRESS",
                         "RESTORE_OPERATION_REPLAY", "RESTORE_MEDIA_CONFLICT", "RESTORE_DOCUMENT_CONFLICT",
                         "RESTORE_ROLLED_BACK", "RESTORE_ROLLBACK_REQUIRED"} <= codes, codes)
        statuses = {item["result"]["status"] for item in outcomes if "result" in item}
        self.assertEqual(statuses, {"complete", "partial", "nothing_missing"})
        operations = {(item["summary"].get("operation") or {}).get("status") for item in outcomes}
        self.assertTrue({"rolled_back", "rollback_failed", "complete", "partial"} <= operations, operations)
        self.assertEqual({item["summary"]["lock_left"] for item in outcomes}, {True, False})
        # Raw (non-IdentityError) failures before the lock escape as they are.
        self.assertIn("InjectedFailure", {item["error"]["type"] for item in outcomes if "error" in item})

    def test_cases_match_the_recorded_calls_and_outcomes(self):
        for case in self.fixture["cases"]:
            with self.subTest(case=case["name"]):
                calls, _kinds, outcome = run_case(case["args"])
                self.assertEqual(calls, self.calls[case["name"]])
                self.assertEqual(outcome, fixture_outcome(self.fixture, case["outcome"]))

    def test_sweeps_match_the_recorded_calls_and_outcomes(self):
        args = {case["name"]: case["args"] for case in self.fixture["cases"]}
        lines = self.fixture["lines"]
        for sweep in self.fixture["sweeps"]:
            base_args, base_calls = args[sweep["base"]], self.calls[sweep["base"]]
            for k, mode, suffix, outcome_index in sweep["runs"]:
                with self.subTest(sweep=sweep["name"], k=k, mode=mode):
                    calls, _kinds, outcome = run_case(sweep_args(base_args, k, mode))
                    self.assertEqual(calls[:k], base_calls[:k])
                    self.assertEqual(calls[k:], [base_calls[k].split(" -> ")[0] + " !" + mode]
                                     + [lines[i] for i in unpack(suffix)])
                    self.assertEqual(outcome, fixture_outcome(self.fixture, outcome_index))


if __name__ == "__main__":
    unittest.main()
