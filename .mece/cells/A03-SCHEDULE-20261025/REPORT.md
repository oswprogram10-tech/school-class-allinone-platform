# A03-SCHEDULE-20261025 — implementation report

Date: 2026-10-25
Cell: `A03-SCHEDULE-20261025`
Result: **완료** for the requested scope on both backends. Not committed,
deployed, or validated against a live Firebase/school calendar.

## 1. Scope delivered

The existing weekly calendar now shows:

- a **weekly timetable** (weekday + period) for a class;
- **dated schedules** for game and inquiry activities, each with an ISO
  `starts_at`;
- teacher CRUD for classes they can `assign`;
- student read-only access limited to their own active class.

No new top-level menu or view was added. Everything renders inside the existing
`calendar` view, so the prior week navigation, assignment/task/announcement
sources, and student calendar keep working.

## 2. Storage and API

### Local (SQLite)

- `essay_class_schedules` in `서버/essay_features.py`: additive
  `CREATE TABLE IF NOT EXISTS` with `kind` (`timetable` / `dated`), `class_id`,
  `title`, `weekday`, `period`, `start_time`, `starts_at`, `activity_id`,
  `activity_kind`, creator/audit fields.
- Unique partial index `essay_class_schedules_slot` on
  `(class_id, weekday, period) WHERE kind='timetable'` prevents duplicate
  timetable slots.
- Duplicate dated entries with the same class/activity/start are rejected in
  code.
- Routes in `서버/essay_api.py`: `schedule-save`, `schedule-delete`; reads use
  the existing schedule listing path.
- Timestamps are normalized to UTC on write and exposed as ISO text.

### Cloud (Firestore)

- `schedules` collection, class-scoped.
- Actions `schedule-save` / `schedule-delete` are dispatched in
  `cloud/learning_extensions.py`; a `classScheduleEntries` read is used by the
  calendar.
- Every write calls `authorize_teacher_class(..., action="assign")`; a student
  actor is rejected. Reads call the read authorization for the student's own
  class only.
- `expected_revision`/conflict behaviour follows the existing course patterns;
  the calendar never invents a missing date.

## 3. UI

- `학생용_프로그램/essay.js` and `essay.css` render the timetable and dated
  game/inquiry rows inside the weekly calendar.
- The editor is only shown to a teacher with assign rights for the selected
  class.
- Missing values are shown as `미정` / `일정 없음`; the UI never fabricates a
  placeholder date or time.
- A save sends only the entered values plus a stable edit id.
- Student rendering is read-only and never shows another class's schedule.

## 4. Verification

- `python -B -m unittest discover -s tests -p test_schedule_entries.py`:
  **4 OK**
  - teacher CRUD and student read-only;
  - server-side permission denial for a non-authorized teacher;
  - duplicate timetable slots and duplicate dated entries rejected;
  - missing/invalid dates are not invented.
- `python -B -m unittest discover -s tests -p test_firebase_learning_extensions.py`:
  **54 OK**, including
  `test_A03_weekly_timetable_and_dated_schedules_are_class_scoped`.
- `node --test tests/test_week_calendar.js`: A03 cases pass (6 A03 tests in the
  A03 run), including:
  - teacher timetable and dated game/inquiry schedules render inside the
    calendar;
  - student calendar is read-only and class-scoped;
  - week controls move the range without inventing events;
  - partial source failure keeps successful events and reports the failure;
  - complete source failure is an explicit warning, not a zero-event claim;
  - save sends only entered values and a stable edit id.

## 5. Limits / unverified

- No live Firebase, school calendar, timezone/DST, or browser test was run.
- Recurring exceptions, holiday calendars, drag-and-drop, and external calendar
  sync are out of scope.
- The timetable is a school-week display, not an attendance or official
  timetable record.
- No schema version bump, package install, production data, commit, push, or
  deploy.
