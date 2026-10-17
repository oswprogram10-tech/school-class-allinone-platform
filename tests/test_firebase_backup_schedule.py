"""Offline regression tests for daily backups driven by hourly scheduler ticks."""
from datetime import datetime, timedelta, timezone
import unittest
from unittest import mock

import test_firebase_backup as F
from cloud.identity import IdentityError


class DailyScheduleTests(unittest.TestCase):
    def setUp(self):
        self.service, self.db, self.backup, self.media = F.build_service()
        F.seed(self.db, self.media)
        self.actor = {"id": "t1", "role": "teacher"}
        self.service.save_policy(self.actor, dict(F.FULL_POLICY))
        self.day = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    def tick(self, instant, **kwargs):
        with mock.patch("cloud.backup_service._now", return_value=instant):
            return self.service.run_due(**kwargs)

    def runs(self):
        return {path: value for path, value in self.db.data.items() if path.startswith("backupRuns/")}

    def test_same_day_completed_repeats_are_skipped_and_next_day_creates_once(self):
        first = self.tick(self.day)
        self.assertEqual(first["started"], 1, first)
        run_id = first["runs"][0]["run_id"]
        before = dict(self.db.data["backupRuns/" + run_id])
        for hour in (1, 12, 23):
            repeated = self.tick(self.day + timedelta(hours=hour))
            self.assertEqual(repeated["started"], 0, repeated)
            self.assertEqual(repeated["skipped"][0]["reason"], "already_complete")
            self.assertEqual(repeated["skipped"][0]["run_id"], run_id)
            self.assertEqual(self.db.data["backupRuns/" + run_id], before)
        second = self.tick(self.day + timedelta(days=1))
        self.assertEqual(second["started"], 1, second)
        self.assertNotEqual(second["runs"][0]["run_id"], run_id)
        self.assertEqual(len(self.runs()), 2)
        self.assertEqual(self.tick(self.day + timedelta(days=1, hours=1))["started"], 0)
        self.assertEqual({row["idempotency_key"] for row in self.runs().values()},
                         {"day:" + self.day.strftime("%Y%m%d"),
                          "day:" + (self.day + timedelta(days=1)).strftime("%Y%m%d")})

    def test_same_day_unfinished_run_resumes_with_identical_key_and_epoch(self):
        with mock.patch.object(self.service, "_advance_documents", return_value=False):
            first = self.tick(self.day)
        self.assertEqual(first["runs"][0]["status"], "running")
        run_id = first["runs"][0]["run_id"]
        epoch = self.db.data["backupRuns/" + run_id]["consistency"]["epoch"]
        second = self.tick(self.day + timedelta(hours=1))
        self.assertEqual(second["runs"][0]["run_id"], run_id)
        self.assertEqual(second["runs"][0]["status"], "complete")
        self.assertEqual(self.db.data["backupRuns/" + run_id]["consistency"]["epoch"], epoch)
        self.assertEqual(len(self.runs()), 1)

    def test_missing_policy_cannot_start_or_resume(self):
        self.db.collection("backupPolicies").document("t1").delete()
        self.assertEqual(self.tick(self.day)["started"], 0)
        self.assertEqual(self.runs(), {})
        self.service.save_policy(self.actor, dict(F.FULL_POLICY))
        with mock.patch.object(self.service, "_advance_documents", return_value=False):
            self.tick(self.day)
        before = dict(next(iter(self.runs().values())))
        self.db.collection("backupPolicies").document("t1").delete()
        self.assertEqual(self.tick(self.day + timedelta(hours=1))["started"], 0)
        self.assertEqual(next(iter(self.runs().values())), before)

    def test_policy_deleted_after_listing_is_rechecked_before_dispatch(self):
        original = F.FakeQuery.stream

        def delete_after_listing(query):
            rows = list(original(query))
            if query.collection == "backupPolicies":
                self.db.collection("backupPolicies").document("t1").delete()
            return iter(rows)

        with mock.patch.object(F.FakeQuery, "stream", delete_after_listing):
            result = self.tick(self.day)
        self.assertEqual(result["started"], 0)
        self.assertEqual(result["skipped"][0]["reason"], "policy_not_confirmed")
        self.assertEqual(self.runs(), {})

    def test_current_policy_and_active_account_gate_resumes(self):
        with mock.patch.object(self.service, "_advance_documents", return_value=False):
            self.tick(self.day)
        before = dict(next(iter(self.runs().values())))
        policy = self.db.collection("backupPolicies").document("t1")
        original = policy.get().to_dict()
        policy.update({"school_confirmation": {"status": "withdrawn"}})
        result = self.tick(self.day + timedelta(hours=1))
        self.assertEqual(result["started"], 0)
        self.assertEqual(result["skipped"][0]["reason"], "policy_not_confirmed")
        policy.set(original)
        self.db.collection("teachers").document("t1").update({"active": False})
        result = self.tick(self.day + timedelta(hours=2))
        self.assertEqual(result["started"], 0)
        self.assertEqual(result["skipped"][0]["reason"], "ACCOUNT_INACTIVE")
        self.assertEqual(next(iter(self.runs().values())), before)

    def test_school_withdrawal_gate_is_checked_on_repeat(self):
        self.tick(self.day)
        self.service.settings.onboarding_required = True
        with mock.patch("cloud.account_setup.AccountSetupService.require_owners",
                        side_effect=IdentityError("withdrawn", 403, "SCHOOL_CONFIRMATION_WITHDRAWN")):
            result = self.tick(self.day + timedelta(hours=1))
        self.assertEqual(result["started"], 0)
        self.assertEqual(result["skipped"][0]["reason"], "school_confirmation_withdrawn")
        self.assertEqual(len(self.runs()), 1)

    def test_expired_same_day_snapshot_flags_failure_without_restarting(self):
        with mock.patch.object(self.service, "_advance_documents", return_value=False):
            first = self.tick(self.day)
        run_id = first["runs"][0]["run_id"]
        ref = self.db.collection("backupRuns").document(run_id)
        ref.update({"consistency": {"mode": "firestore_read_time", "touched": [],
                                   "epoch": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()}})
        for hour in (1, 2):
            result = self.tick(self.day + timedelta(hours=hour))
            self.assertEqual(result["started"], 0, result)
            self.assertEqual(result["skipped"][0]["reason"], "BACKUP_SNAPSHOT_EXPIRED")
            run = ref.get().to_dict()
            self.assertEqual(run["status"], "failed")
            self.assertEqual(run["error_code"], "BACKUP_SNAPSHOT_EXPIRED")
            self.assertIsNone(run["manifest_object"])
            self.assertEqual(len(self.runs()), 1)

    def test_short_remaining_deadline_does_not_dispatch(self):
        result = self.tick(self.day, deadline_seconds=2)
        self.assertEqual(result["started"], 0)
        self.assertEqual(result["skipped"][0]["reason"], "deadline")
        self.assertEqual(self.runs(), {})


if __name__ == "__main__":
    unittest.main()
