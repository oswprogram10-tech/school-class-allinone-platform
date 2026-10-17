# Teacher-controlled backup scheduling and retention settings

Implement per-teacher online backup scheduling and make the teacher's retention-period choice and confirmation clear.

## Approved file scope
Read the project instructions and the listed service, UI, and regression-test files. Edit only:
- `cloud/backup_service.py`
- `cloud/site/cloud-backup-ui.js`
- `tests/test_firebase_backup.py`
- `tests/test_firebase_backup_schedule.py`
- `.mece/cells/TEACHER-BACKUP-POLICY/REPORT.md`

Do not run shell commands; the parent agent will run tests. Do not request broader file or command access. If a required file is outside this scope, report it before proceeding.

## Requirements
- Add at least daily and weekly cadence selection under the authenticated teacher's existing `backupPolicies/{teacher_id}` document. Keep the global Cloud Scheduler tick unchanged; it should dispatch only teachers whose own settings are due.
- Preserve per-teacher ownership checks, revision conflict checks, existing school/privacy confirmation gates, active-account checks, and manual backup/restore behavior.
- Keep legacy policy documents backward-compatible and do not make existing teachers run more often or bypass confirmation.
- If schedule timezone/time/day settings are introduced, validate them and save them explicitly; use a safe backward-compatible default. Scope idempotency to teacher plus local due period. Retries must resume the same unfinished run, and current policy must be rechecked just before dispatch.
- In the teacher UI, make automation cadence, retention days and basis, school/privacy confirmations, and manual hold clear. Do not imply that a teacher's selection is itself school approval.
- Add focused regression tests for due scheduling, timezone/day boundaries if applicable, idempotency/resume, bad inputs, inactive/withdrawn/unconfirmed policies, and teacher isolation.

## Safety boundaries
- No deploy, Firebase/Google Cloud resource or IAM change, bucket lock change, real student-data access, migration, source-data deletion, backup-object deletion, commit, push, or branch operation.
- Production backup storage uses a globally locked retention policy. Do not claim that a teacher-selected period physically deletes locked objects. If safe per-teacher deletion cannot work with this architecture, state that limitation clearly in the UI/report and do not implement deletion.
- Do not edit `.opencode/opencode.json`, `.mece/WAVE.md`, or unrelated files.

## Report
Create the required report with these exact first two lines:
`CELL=TEACHER-BACKUP-POLICY`
`INPUT=.mece/cells/TEACHER-BACKUP-POLICY/INPUT.txt`

Then include changed paths, behavior, tests added (not run), safety limitations, and unresolved issues. No claim of passing tests unless actually run by the parent agent.
