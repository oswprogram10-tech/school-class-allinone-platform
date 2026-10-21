"""Offline regression tests for per-teacher daily/weekly scheduler dispatch."""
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

    def test_policy_disabled_during_account_check_is_rechecked_before_dispatch(self):
        original_teacher_uid = self.service._teacher_uid
        policy = self.db.collection("backupPolicies").document("t1")

        def disable_after_account_check(owner_id):
            result = original_teacher_uid(owner_id)
            policy.update({"enabled": False})
            return result

        with mock.patch.object(self.service, "_teacher_uid", side_effect=disable_after_account_check):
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

    def test_unconfirmed_policy_is_not_dispatched_even_when_due(self):
        policy = self.db.collection("backupPolicies").document("t1")
        original = policy.get().to_dict()
        policy.update({"retention": {"status": "undecided", "days": None, "basis": "", "manual_hold": False}})
        result = self.tick(self.day + timedelta(hours=5))
        self.assertEqual(result["started"], 0, result)
        self.assertEqual(result["skipped"][0]["reason"], "policy_not_confirmed")
        self.assertEqual(self.runs(), {})
        policy.set(original)


class WeeklyScheduleTests(unittest.TestCase):
    def setUp(self):
        self.service, self.db, self.backup, self.media = F.build_service()
        F.seed(self.db, self.media)
        self.actor = {"id": "t1", "role": "teacher"}
        payload = dict(F.FULL_POLICY)
        payload["schedule"] = {"cadence": "weekly", "weekday": "wed",
                               "time_of_day": "09:00", "timezone": "UTC"}
        self.service.save_policy(self.actor, payload)
        base = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        self.wednesday = base - timedelta(days=(base.weekday() - 2) % 7)

    def tick(self, instant, **kwargs):
        with mock.patch("cloud.backup_service._now", return_value=instant):
            return self.service.run_due(**kwargs)

    def runs(self):
        return {path: value for path, value in self.db.data.items() if path.startswith("backupRuns/")}

    def test_not_due_before_scheduled_moment_or_on_other_weekdays(self):
        earlier = self.tick(self.wednesday + timedelta(hours=8, minutes=59))
        self.assertEqual(earlier["started"], 0, earlier)
        self.assertEqual(earlier["skipped"][0]["reason"], "not_due")
        monday = self.tick(self.wednesday - timedelta(days=2) + timedelta(hours=12))
        self.assertEqual(monday["started"], 0, monday)
        self.assertEqual(monday["skipped"][0]["reason"], "not_due")
        self.assertEqual(self.runs(), {})

    def test_due_at_scheduled_moment_and_once_per_week(self):
        first = self.tick(self.wednesday + timedelta(hours=9))
        self.assertEqual(first["started"], 1, first)
        run_id = first["runs"][0]["run_id"]
        self.assertTrue(self.db.data["backupRuns/" + run_id]["idempotency_key"].startswith("week:"))
        later = self.tick(self.wednesday + timedelta(days=1, hours=10))
        self.assertEqual(later["started"], 0, later)
        self.assertEqual(later["skipped"][0]["reason"], "already_complete")
        next_week = self.tick(self.wednesday + timedelta(days=7, hours=9))
        self.assertEqual(next_week["started"], 1, next_week)
        self.assertNotEqual(next_week["runs"][0]["run_id"], run_id)
        self.assertEqual(len(self.runs()), 2)

    def test_weekly_unfinished_run_resumes_within_the_same_week(self):
        with mock.patch.object(self.service, "_advance_documents", return_value=False):
            first = self.tick(self.wednesday + timedelta(hours=9))
        self.assertEqual(first["runs"][0]["status"], "running")
        run_id = first["runs"][0]["run_id"]
        second = self.tick(self.wednesday + timedelta(days=2, hours=12))
        self.assertEqual(second["runs"][0]["run_id"], run_id)
        self.assertEqual(second["runs"][0]["status"], "complete")
        self.assertEqual(len(self.runs()), 1)


class TimezoneScheduleTests(unittest.TestCase):
    def setUp(self):
        self.service, self.db, self.backup, self.media = F.build_service()
        F.seed(self.db, self.media)
        self.actor = {"id": "t1", "role": "teacher"}
        payload = dict(F.FULL_POLICY)
        payload["schedule"] = {"cadence": "daily", "timezone": "UTC+09:00",
                               "time_of_day": "09:00", "weekday": "mon"}
        self.service.save_policy(self.actor, payload)

    def tick(self, instant, **kwargs):
        with mock.patch("cloud.backup_service._now", return_value=instant):
            return self.service.run_due(**kwargs)

    def test_local_time_and_day_boundary(self):
        before = datetime(2026, 10, 16, 23, 59, tzinfo=timezone.utc)  # 10-17 08:59 local
        due = datetime(2026, 10, 17, 0, 0, tzinfo=timezone.utc)       # 10-17 09:00 local
        result = self.tick(before)
        self.assertEqual(result["started"], 0, result)
        self.assertEqual(result["skipped"][0]["reason"], "not_due")
        result = self.tick(due)
        self.assertEqual(result["started"], 1, result)
        run_id = result["runs"][0]["run_id"]
        self.assertEqual(self.db.data["backupRuns/" + run_id]["idempotency_key"], "day:20261017")


class TeacherIsolationTests(unittest.TestCase):
    def setUp(self):
        self.service, self.db, self.backup, self.media = F.build_service()
        F.seed(self.db, self.media)
        self.db.collection("teachers").document("t2").set(
            {"uid": "uid-t2", "name": "T2", "active": True, "email": "t2@example.com", "updated_at": F.NOW})
        self.db.collection("classes").document("c9").set({"owner_id": "t2", "name": "C9", "updated_at": F.NOW})
        self.service.save_policy({"id": "t1", "role": "teacher"}, dict(F.FULL_POLICY))
        late = dict(F.FULL_POLICY)
        late["schedule"] = {"cadence": "daily", "timezone": "UTC", "time_of_day": "23:00", "weekday": "mon"}
        self.service.save_policy({"id": "t2", "role": "teacher"}, late)
        self.noon = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)

    def tick(self, instant, **kwargs):
        with mock.patch("cloud.backup_service._now", return_value=instant):
            return self.service.run_due(**kwargs)

    def runs(self):
        return {path: value for path, value in self.db.data.items() if path.startswith("backupRuns/")}

    def test_only_the_due_teacher_is_dispatched(self):
        result = self.tick(self.noon)
        self.assertEqual(result["started"], 1, result)
        self.assertEqual({item["owner_id"]: item["reason"] for item in result["skipped"]}, {"t2": "not_due"})
        rows = self.runs()
        self.assertEqual(len(rows), 1)
        self.assertEqual(next(iter(rows.values()))["owner_id"], "t1")

    def test_each_teacher_gets_their_own_period_run(self):
        self.tick(self.noon)
        result = self.tick(self.noon.replace(hour=23))
        self.assertEqual(result["started"], 1, result)
        run_id = result["runs"][0]["run_id"]
        self.assertEqual(self.db.data["backupRuns/" + run_id]["owner_id"], "t2")
        self.assertEqual(len(self.runs()), 2)


class LessonCloseQueueTests(unittest.TestCase):
    def setUp(self):
        self.service, self.db, self.backup, self.media = F.build_service()
        F.seed(self.db, self.media)
        self.actor = {"id": "t1", "role": "teacher"}
        policy = {**F.FULL_POLICY, "backup_on_lesson_close": True,
                  "schedule": {"cadence": "daily", "timezone": "UTC", "time_of_day": "23:30", "weekday": "mon"}}
        self.service.save_policy(self.actor, policy)
        self.ref = self.db.collection("lessons").document("closed1")
        self.ref.set({"teacher_id": "t1", "class_id": "c1", "closed_at": datetime.now(timezone.utc),
                      "active": False, "backup_state": "pending", "backup_pending": True,
                      "backup_requested": True})

    def test_scheduler_resumes_close_backup_before_daily_schedule_and_is_idempotent(self):
        with mock.patch.object(self.service, "_due_period", return_value=(False, None)):
            with mock.patch.object(self.service, "_advance_documents", return_value=False):
                first = self.service.run_due()
            self.assertEqual(first["lesson_backups"][0]["backup"], "pending")
            run_id = first["lesson_backups"][0]["backup_run_id"]
            second = self.service.run_due()
            self.assertEqual(second["lesson_backups"][0]["backup"], "saved")
            self.assertEqual(second["lesson_backups"][0]["backup_run_id"], run_id)
            self.assertEqual(self.service.run_due()["lesson_backups"], [])
        run = self.db.data["backupRuns/" + run_id]
        self.assertEqual(run["source"], "lesson-close")
        self.assertEqual(run["idempotency_key"], "lesson-close:closed1")
        self.assertFalse(self.ref.get().to_dict()["backup_pending"])
        self.assertEqual(len([key for key in self.db.data if key.startswith("backupRuns/")]), 1)

    def test_storage_failure_retries_same_key_and_records_attempts(self):
        with mock.patch.object(self.service, "_run_for_owner", side_effect=RuntimeError("storage outage")):
            failed = self.service.run_lesson_backup(self.actor, "closed1")
        self.assertEqual(failed["backup"], "failed")
        self.assertTrue(failed["backup_pending"])
        row = self.ref.get().to_dict()
        self.assertEqual(row["backup_attempts"], 1)
        self.assertGreater(row["backup_retry_after"], datetime.now(timezone.utc))
        with mock.patch.object(self.service, "_run_for_owner") as work:
            self.service.run_lesson_backup(self.actor, "closed1")
            work.assert_not_called()
        self.ref.update({"backup_retry_after": None})
        done = self.service.run_lesson_backup(self.actor, "closed1", deadline_seconds=25)
        self.assertEqual(done["backup"], "saved")
        self.assertEqual(done["backup_run_id"], failed["backup_run_id"])
        self.assertEqual(self.ref.get().to_dict()["backup_attempts"], 2)
        self.assertIsNone(self.ref.get().to_dict()["backup_error"])

    def test_opt_out_policy_withdrawal_and_foreign_owner_prevent_work(self):
        for patch in ({"backup_on_lesson_close": False}, {"enabled": False},
                      {"school_confirmation": {"status": "withdrawn"}},
                      {"retention": {"status": "undecided"}}):
            self.db.collection("backupPolicies").document("t1").set({**F.FULL_POLICY, "backup_on_lesson_close": True, **patch})
            with mock.patch.object(self.service, "_run_for_owner") as work:
                self.service.run_lesson_backup(self.actor, "closed1")
                work.assert_not_called()
        F.seed(self.db, self.media, teacher_id="t2", uid="uid-t2", email="second@example.com")
        with self.assertRaises(IdentityError) as ctx:
            self.service.run_lesson_backup({"id": "t2", "role": "teacher"}, "closed1")
        self.assertEqual(ctx.exception.code, "BACKUP_ACCESS_DENIED")

    def test_concurrent_completion_does_not_regress_and_stale_is_not_retried(self):
        def finish(*args, **kwargs):
            self.db.collection("backupRuns").document(kwargs["run_id"]).set({"owner_id": "t1", "status": "complete"})
            raise IdentityError("busy", 409, "BACKUP_BUSY")
        with mock.patch.object(self.service, "_run_for_owner", side_effect=finish):
            result = self.service.run_lesson_backup(self.actor, "closed1")
        self.assertEqual(result["backup"], "saved")
        self.assertFalse(result["backup_pending"])
        self.ref.update({"backup_pending": True, "backup_state": "pending"})
        self.db.collection("backupRuns").document(result["backup_run_id"]).delete()
        with mock.patch.object(self.service, "_run_for_owner", side_effect=IdentityError("stale", 409, "BACKUP_STALE")):
            stale = self.service.run_lesson_backup(self.actor, "closed1")
        self.assertFalse(stale["backup_pending"])
        self.assertEqual(stale["backup_error"], "BACKUP_STALE")


if __name__ == "__main__":
    unittest.main()
