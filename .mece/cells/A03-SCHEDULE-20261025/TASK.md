# A03-SCHEDULE-20261025

## Scope
Extend the existing weekly calendar with a weekly timetable and dated game/inquiry
schedules. Additive, backward-compatible storage on both backends.

## Owned files
- `서버/essay_features.py`
- `서버/essay_api.py`
- `cloud/learning_extensions.py`
- `학생용_프로그램/essay.js`
- `학생용_프로그램/essay.css`
- `tests/test_schedule_entries.py` (new)
- `tests/test_firebase_schedule_entries.py` (new)
- `tests/test_week_calendar.js`

## Rules
- No new top-level menu. The timetable and dated schedules render inside the
  existing `calendar` view.
- Teachers CRUD only for classes they can `assign`; students read only classes
  they are active members of. Enforced server-side, not only in the UI.
- Timetable rows are weekly (weekday + period) and dated rows have an ISO
  `starts_at`. Missing dates are never invented: `미정` / `일정 없음`.
- Duplicate timetable slots and duplicate dated references are rejected.
- Date boundaries use the stored ISO timestamp; a dated entry belongs to the
  local calendar week of its own timestamp.
- No schema version bump, dependency, production data, commit, or deploy.
