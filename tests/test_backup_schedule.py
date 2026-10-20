from datetime import datetime, timezone
import unittest

from cloud.backup_schedule import due_period, resolve_timezone, safe_schedule, validate_schedule
from cloud.identity import IdentityError


class BackupScheduleTests(unittest.TestCase):
    def test_timezone_supports_utc_iana_and_explicit_offsets(self):
        self.assertEqual(resolve_timezone("UTC"), timezone.utc)
        self.assertEqual(resolve_timezone("UTC-05:30").utcoffset(None).total_seconds(), -(5 * 60 + 30) * 60)
        try:
            iana = resolve_timezone("Asia/Seoul")
        except IdentityError:
            self.skipTest("This runtime does not provide an IANA timezone database")
        # ZoneInfo requires a date; unlike fixed offsets utcoffset(None) is None.
        self.assertEqual(datetime(2026, 10, 20, tzinfo=iana).utcoffset().total_seconds(), 9 * 60 * 60)

    def test_timezone_rejects_out_of_range_offsets(self):
        for name in ("UTC+14:01", "UTC-15:00", "not/a-timezone"):
            with self.subTest(name=name):
                with self.assertRaises(IdentityError) as raised:
                    resolve_timezone(name)
                self.assertEqual(raised.exception.code, "BACKUP_SCHEDULE_INVALID")

    def test_stored_malformed_schedule_fails_safe_to_backward_compatible_default(self):
        self.assertEqual(safe_schedule({
            "cadence": "monthly", "timezone": "Invalid/Zone", "time_of_day": "25:72", "weekday": "funday",
        }), {"cadence": "daily", "timezone": "UTC", "time_of_day": "00:00", "weekday": "mon"})

    def test_valid_schedule_normalizes_timezone_whitespace(self):
        self.assertEqual(validate_schedule({
            "cadence": "weekly", "timezone": " UTC+09:00 ", "time_of_day": "09:15", "weekday": "fri",
        }), {"cadence": "weekly", "timezone": "UTC+09:00", "time_of_day": "09:15", "weekday": "fri"})

    def test_invalid_teacher_schedule_is_rejected(self):
        for schedule in (
            "daily",
            {"cadence": "monthly"},
            {"time_of_day": "9:00"},
            {"weekday": "Friday"},
            {"timezone": "UTC+14:01"},
        ):
            with self.subTest(schedule=schedule):
                with self.assertRaises(IdentityError) as raised:
                    validate_schedule(schedule)
                self.assertEqual(raised.exception.code, "BACKUP_SCHEDULE_INVALID")

    def test_daily_due_period_uses_local_calendar_date_and_time(self):
        schedule = {"cadence": "daily", "timezone": "UTC+09:00", "time_of_day": "09:00"}
        before = datetime(2026, 10, 16, 23, 59, tzinfo=timezone.utc)
        due = datetime(2026, 10, 17, 0, 0, tzinfo=timezone.utc)
        self.assertEqual(due_period(schedule, before), (False, None))
        self.assertEqual(due_period(schedule, due), (True, "day:20261017"))

    def test_weekly_due_period_uses_iso_week_key(self):
        schedule = {"cadence": "weekly", "timezone": "UTC", "weekday": "wed", "time_of_day": "09:00"}
        before = datetime(2026, 10, 21, 8, 59, tzinfo=timezone.utc)
        due = datetime(2026, 10, 21, 9, 0, tzinfo=timezone.utc)
        self.assertEqual(due_period(schedule, before), (False, None))
        self.assertEqual(due_period(schedule, due), (True, "week:2026W43"))


if __name__ == "__main__":
    unittest.main()
