"""Pure validation and time calculations for scheduled backups."""

import re
from datetime import timedelta, timezone

from .identity import IdentityError


SCHEDULE_CADENCES = {"daily", "weekly"}
WEEKDAY_INDEX = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
DEFAULT_SCHEDULE = {"cadence": "daily", "timezone": "UTC", "time_of_day": "00:00", "weekday": "mon"}
TIME_OF_DAY_RE = re.compile(r"^([01][0-9]|2[0-3]):([0-5][0-9])$")
UTC_OFFSET_RE = re.compile(r"^UTC([+-])(\d{1,2})(?::?(\d{2}))?$")


def resolve_timezone(name):
    """Resolve UTC, an IANA zone, or a bounded explicit UTC offset."""
    text = str(name or "").strip()
    if text.upper() == "UTC":
        return timezone.utc
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(text)
    except Exception:
        pass
    match = UTC_OFFSET_RE.fullmatch(text)
    if match:
        sign = 1 if match.group(1) == "+" else -1
        hours = int(match.group(2))
        minutes = int(match.group(3) or 0)
        if minutes <= 59 and (hours < 14 or (hours == 14 and minutes == 0)):
            return timezone(sign * timedelta(hours=hours, minutes=minutes))
    raise IdentityError("자동 백업 시간대를 확인해 주세요.", 400, "BACKUP_SCHEDULE_INVALID")


def safe_schedule(raw):
    """Normalize stored schedule data; malformed legacy values fail safe."""
    raw = raw if isinstance(raw, dict) else {}
    cadence = raw.get("cadence")
    if not (isinstance(cadence, str) and cadence in SCHEDULE_CADENCES):
        cadence = DEFAULT_SCHEDULE["cadence"]
    weekday = raw.get("weekday")
    if not (isinstance(weekday, str) and weekday in WEEKDAY_INDEX):
        weekday = DEFAULT_SCHEDULE["weekday"]
    time_of_day = raw.get("time_of_day")
    if not (isinstance(time_of_day, str) and TIME_OF_DAY_RE.match(time_of_day)):
        time_of_day = DEFAULT_SCHEDULE["time_of_day"]
    timezone_name = raw.get("timezone")
    if not isinstance(timezone_name, str) or not timezone_name.strip():
        timezone_name = DEFAULT_SCHEDULE["timezone"]
    else:
        timezone_name = timezone_name.strip()
        try:
            resolve_timezone(timezone_name)
        except IdentityError:
            timezone_name = DEFAULT_SCHEDULE["timezone"]
    return {
        "cadence": cadence,
        "timezone": timezone_name,
        "time_of_day": time_of_day,
        "weekday": weekday,
    }


def validate_schedule(raw):
    """Strictly validate teacher-provided schedule data."""
    if raw is None:
        return dict(DEFAULT_SCHEDULE)
    if not isinstance(raw, dict):
        raise IdentityError("자동 백업 일정 형식을 확인해 주세요.", 400, "BACKUP_SCHEDULE_INVALID")
    cadence = raw.get("cadence", DEFAULT_SCHEDULE["cadence"])
    if not isinstance(cadence, str) or cadence not in SCHEDULE_CADENCES:
        raise IdentityError("자동 백업 주기는 매일 또는 매주 중에서 선택해 주세요.", 400, "BACKUP_SCHEDULE_INVALID")
    time_of_day = raw.get("time_of_day", DEFAULT_SCHEDULE["time_of_day"])
    if not isinstance(time_of_day, str) or not TIME_OF_DAY_RE.match(time_of_day):
        raise IdentityError("자동 백업 시각을 24시간 HH:MM 형식으로 입력해 주세요.", 400, "BACKUP_SCHEDULE_INVALID")
    weekday = raw.get("weekday", DEFAULT_SCHEDULE["weekday"])
    if not isinstance(weekday, str) or weekday not in WEEKDAY_INDEX:
        raise IdentityError("자동 백업 요일을 확인해 주세요.", 400, "BACKUP_SCHEDULE_INVALID")
    timezone_name = raw.get("timezone", DEFAULT_SCHEDULE["timezone"])
    if not isinstance(timezone_name, str) or not timezone_name.strip() or len(timezone_name.strip()) > 64:
        raise IdentityError("자동 백업 시간대를 확인해 주세요.", 400, "BACKUP_SCHEDULE_INVALID")
    resolve_timezone(timezone_name)
    return {
        "cadence": cadence,
        "timezone": timezone_name.strip(),
        "time_of_day": time_of_day,
        "weekday": weekday,
    }


def due_period(schedule, now):
    """Return whether the schedule is due and its local daily/weekly key."""
    tzinfo = resolve_timezone(schedule.get("timezone"))
    local = now.astimezone(tzinfo)
    match = TIME_OF_DAY_RE.match(str(schedule.get("time_of_day", DEFAULT_SCHEDULE["time_of_day"])))
    hour, minute = (int(match.group(1)), int(match.group(2))) if match else (0, 0)
    if schedule.get("cadence") == "weekly":
        target = WEEKDAY_INDEX.get(schedule.get("weekday"), WEEKDAY_INDEX[DEFAULT_SCHEDULE["weekday"]])
        if (local.weekday(), local.hour, local.minute) < (target, hour, minute):
            return False, None
        iso = local.isocalendar()
        return True, "week:%04dW%02d" % (iso[0], iso[1])
    if (local.hour, local.minute) < (hour, minute):
        return False, None
    return True, "day:" + local.strftime("%Y%m%d")
