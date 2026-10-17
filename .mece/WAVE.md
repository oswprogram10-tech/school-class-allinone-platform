# MECE Wave: Teacher-Controlled Online Backup Policy

## Active task

This is the only active MECE wave. The historical connection-test wave and its smoke cells are complete and are not instructions for this task. The user has authorized work on teacher-configurable backup scheduling and retention settings.

- Cell: `TEACHER-BACKUP-POLICY`
- Task: `.mece/cells/TEACHER-BACKUP-POLICY/TASK.md`
- Input: `.mece/cells/TEACHER-BACKUP-POLICY/INPUT.txt`
- Report: `.mece/cells/TEACHER-BACKUP-POLICY/REPORT.md`
- Model: use the project-configured OpenCode account/model; do not request or expose credentials.

## Scope and execution

Read `AGENTS.md`, this wave, the cell task and input, `README.md`, and only the service/UI/test files named in the task. Edit only the four approved source/test files and the cell report. Run one cell in one OpenCode session from the repository root.

The task is approved for implementation. Do not ask whether to implement or design: implement the requirements in the task within its explicit scope. If a required file is denied, stop and report the exact file and permission error; do not explore unrelated project files or request broader access.

From the repository root, start the single cell with:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .mece/Run-Feature-Cell.ps1 TEACHER-BACKUP-POLICY
```

## Hard boundaries

- No shell/tool command from the OpenCode agent; the parent runs all checks.
- No Firebase/Google Cloud access or changes, deployment, IAM/bucket-lock changes, real student data, data migration/deletion, backup-object deletion, commit, push, or branch operation.
- Do not alter this wave, `.opencode/opencode.json`, historical cells/reports, or unrelated files.
- The globally locked production retention policy remains authoritative; teacher-selected retention must not be described as physical deletion of locked objects.
- The report must exist at the exact path above. A missing report means the cell failed or is incomplete.

## Parent verification

After OpenCode returns, inspect the report and diff, verify only approved files changed, run the focused regression tests, and record actual results in `.mece/SYNTHESIS.md`. Do not claim completion or passing tests before these checks.
