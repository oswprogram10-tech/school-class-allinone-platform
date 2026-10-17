CELL=TEACHER-BACKUP-POLICY
INPUT=.mece/cells/TEACHER-BACKUP-POLICY/INPUT.txt

# TEACHER-BACKUP-POLICY report

## Changed paths
- `cloud/backup_service.py`
- `cloud/site/cloud-backup-ui.js`
- `tests/test_firebase_backup.py`
- `tests/test_firebase_backup_schedule.py`
- `.mece/cells/TEACHER-BACKUP-POLICY/REPORT.md` (this file)

No other file was edited. No shell/tool command was run from this agent.

## Behavior

### Per-teacher schedule inside the existing `backupPolicies/{teacher_id}` document
- Added an explicit `schedule` block to the saved policy document:
  `{"cadence": "daily"|"weekly", "timezone": <string>, "time_of_day": "HH:MM", "weekday": "mon".."sun"}`.
- `_normalize_policy` reads the stored `schedule` through `_safe_schedule`, which fails safe to the
  backward-compatible default (`daily`, `UTC`, `00:00`, `mon`) when a legacy or corrupt document is
  missing or malformed values.
- `save_policy` now persists the schedule explicitly (never left implicit), while keeping the existing
  ownership check (`_teacher`), revision-conflict check (transactional `BACKUP_POLICY_CONFLICT`), and
  the existing school/privacy/retention confirmation gates (`BACKUP_POLICY_NOT_CONFIRMED`).
- `_validate_schedule` strictly rejects bad input with `BACKUP_SCHEDULE_INVALID`: unknown cadence,
  non-`HH:MM` time, unknown weekday, empty/oversized/unresolvable timezone, or a non-object schedule.
- Timezone resolution accepts `UTC`, an explicit UTC offset such as `UTC+09:00`, or an IANA name when
  the platform time-zone database is available (`zoneinfo`).

### Dispatch (`run_due`, global Cloud Scheduler tick unchanged)
- The global tick is untouched and still lists `backupPolicies` with `enabled == True`. No scheduler
  resource, cadence, or frequency was changed.
- For every listed teacher the loop re-reads the *current* policy document, then a new `_due_period`
  check decides whether that teacher's own local cadence is due:
  - daily: due at/after the teacher's local `time_of_day`;
  - weekly: due at/after the teacher's local `weekday` + `time_of_day`, with catch-up later in the
    same ISO week.
- Teachers whose period is not yet due are skipped with reason `not_due` and never dispatched.
- Idempotency is scoped to the teacher plus the local due period: the key is
  `day:YYYYMMDD` (local date) or `week:YYYYWww` (local ISO week), combined with `owner_id` in
  `_run_id_for`. Retries in the same period reuse the identical run id and resume the same unfinished
  run; a completed run is skipped as `already_complete`; the next period starts exactly once.
- Existing gates are preserved and still run before dispatch: policy confirmed, active teacher
  account (`ACCOUNT_INACTIVE`), and school confirmation (`onboarding_required`).
- Manual `create_backup` (including its `hour:` key and resume/restore behavior) is unchanged.

### Teacher UI (`cloud/site/cloud-backup-ui.js`)
- Shows the automation cadence (daily/weekly), timezone, weekday (used for weekly), and local
  execution time, and saves them with the policy.
- States that the server checks run often but the teacher's own period runs once per local period.
- Separates the teacher's own retention days/basis from actual deletion: it states the production
  backup store uses a globally locked retention policy, so the selected period does **not** physically
  delete locked objects, and that real expiry deletion needs a separate school/operator procedure.
- Relabels manual hold as a request that does not change the global locked retention policy.
- Makes clear that saved values are the teacher's own choice and are not school approval, that the
  school-confirmation status cannot be self-created, and that withdrawal stops automation.

## Tests added (NOT run by this agent)
`tests/test_firebase_backup.py` (PolicyTests):
- schedule defaults are backward-compatible and persisted explicitly;
- weekly cadence with a UTC-offset timezone is accepted and saved;
- bad schedule inputs (cadence, time, timezone, weekday, non-object) raise `BACKUP_SCHEDULE_INVALID`
  and write no policy document;
- a legacy stored policy without a `schedule` block still reads as daily/UTC/00:00 and schedulable.

`tests/test_firebase_backup_schedule.py`:
- `DailyScheduleTests.test_unconfirmed_policy_is_not_dispatched_even_when_due`;
- `WeeklyScheduleTests`: not due before the scheduled moment or on other weekdays; due at the moment
  and once per ISO week; unfinished weekly run resumes within the same week;
- `TimezoneScheduleTests.test_local_time_and_day_boundary`: `UTC+09:00` local time/day boundary with
  the expected `day:20261017` key;
- `TeacherIsolationTests`: only the due teacher is dispatched and each teacher gets their own period
  run.

Existing daily scheduling, resume, stale, expired-snapshot, deadline, withdrawal, inactive, and
missing-policy tests were kept intact and are expected to still pass (daily/UTC/00:00 default is
equivalent to the previous once-per-UTC-day behavior).

## Safety limitations
- No deploy, Firebase/Google Cloud access, IAM or bucket-lock change, real student data, migration,
  source-data deletion, backup-object deletion, commit, push, or branch operation was performed.
- The global locked retention policy remains authoritative. This change does not implement per-teacher
  deletion of locked backup objects; the UI and this report state that limitation instead of implying
  a teacher-selected period physically deletes them.
- Timezone validation depends on the platform time-zone data when an IANA zone name is used; `UTC` and
  explicit `UTC±HH:MM` offsets always resolve. If the deployment lacks `zoneinfo`/`tzdata`, IANA names
  would be rejected and teachers can use `UTC` or an offset.

## Unresolved issues
- Tests were not executed by this agent (no shell/tool commands allowed); the parent agent must run the
  focused regression tests and record the actual results in `.mece/SYNTHESIS.md`.
- The stored policy document gains one additive `schedule` key. Code or tests outside the approved
  four files that compare the whole `backupPolicies` document for exact equality would need review;
  no such out-of-scope file was inspected or changed here.
- The UI offers `UTC` and `UTC+09:00`; full IANA zone names are accepted by the service but are not
  offered as UI dropdown options.
- Actual expiry/deletion of locked backup objects remains out of scope per the task boundaries.
