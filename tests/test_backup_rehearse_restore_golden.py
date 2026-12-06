"""Golden contract for the backup restore rehearsal (plan 4-5, step c4).

tests/fixtures/backup_rehearse_restore_golden_4_5.json was recorded from
BackupRehearsalMixin.rehearse_restore before that method was split into smaller
private methods. Each case copies a real synthetic backup world, calls the
service once (tests/golden_backup_rehearse_restore.py) and compares every
storage read, write and delete in order, the arguments handed to the cleanup,
the result or error, and the end state. The failure sweep makes each storage
call of the normal run fail in turn (before it takes effect, and for writes
also after) and compares the same. The behavioural tests in
tests/test_firebase_backup*.py stay as they are. Synthetic data only.
"""
import json
import unittest

from golden_backup_rehearse_restore import (CASES, FIXTURE, REFERENCES, SWEEP_CASE, decode, outcome_of, run_case,
                                            sweep_calls, sweep_points)


def load():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class BackupRehearseRestoreGoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load()

    def test_fixture_args_match_the_case_builders(self):
        self.assertEqual([case["args"] for case in self.data["cases"]], CASES())
        self.assertEqual(self.data["sweep"]["case"], SWEEP_CASE)

    def test_fixture_covers_every_exit_and_keeps_operational_data(self):
        outcomes = [outcome_of(self.data, index) for index in range(len(self.data["outcomes"]))]
        # Nothing outside the rehearsal namespace ever changes, in any case or any fault.
        self.assertEqual([index for index, outcome in enumerate(outcomes) if not outcome["operational_unchanged"]], [])
        by_name = {case["name"]: outcome_of(self.data, case["outcome"]) for case in self.data["cases"]}
        codes = {outcome["error"].get("code") for outcome in by_name.values() if "error" in outcome}
        self.assertEqual(codes, {
            None, "TEACHER_REQUIRED", "ACCOUNT_INACTIVE", "BACKUP_REQUEST_INVALID", "BACKUP_NOT_FOUND",
            "BACKUP_ACCESS_DENIED", "BACKUP_NOT_COMPLETE", "BACKUP_VERIFICATION_FAILED", "BACKUP_STATE_INVALID",
            "REHEARSAL_BOUNDARY_INVALID", "RESTORE_TARGET_INVALID", "RESTORE_TARGET_RESERVED",
            "REHEARSAL_TARGET_IN_USE", "REHEARSAL_MISMATCH"})
        default = by_name["full_cleanup_default"]
        self.assertTrue(default["result"]["verified"])
        self.assertTrue(default["result"]["cleanup"]["verified"])
        self.assertEqual(default["end_changes"], {})
        kept = by_name["full_cleanup_off_keeps_rehearsal"]
        self.assertIsNone(kept["result"]["cleanup"])
        self.assertIn(f"backupRehearsals/{SWEEP_CASE['payload']['target_namespace']}", kept["end_changes"]["db"])

    def test_service_matches_recorded_cases(self):
        for case in self.data["cases"]:
            with self.subTest(name=case["name"]):
                calls, outcome, _ = run_case(case["args"])
                self.assertEqual(calls, decode(self.data, case["args"]["world"], case["calls"]))
                self.assertEqual(outcome, outcome_of(self.data, case["outcome"]))

    def test_failure_sweep_matches_recording(self):
        sweep = self.data["sweep"]
        base_calls, base_outcome, base_rec = run_case(sweep["case"])
        self.assertEqual(base_calls, decode(self.data, "full", [[0, len(self.data["references"]["full"])]]))
        self.assertEqual(base_outcome, outcome_of(self.data, sweep["base_outcome"]))
        recorded_points = [[k, run[2]] for run in sweep["runs"] for k in range(run[0], run[1] + 1)]
        self.assertEqual(sorted(recorded_points), sorted(sweep_points(base_rec.kinds)))
        for run in sweep["runs"]:
            for k in range(run[0], run[1] + 1):
                with self.subTest(k=k, mode=run[2]):
                    calls, outcome, _ = run_case(sweep["case"], (k, run[2]))
                    self.assertEqual(calls, sweep_calls(self.data, run, k))
                    self.assertEqual(outcome, outcome_of(self.data, run[4]))

    def test_references_are_the_normal_runs(self):
        names = {case["name"]: case for case in self.data["cases"]}
        for world, name in REFERENCES.items():
            self.assertEqual(names[name]["calls"], [[0, len(self.data["references"][world])]])


if __name__ == "__main__":
    unittest.main()
