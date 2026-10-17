# Cell FIX-AUDIO-DUE — resolve two review findings

Implement both issues in INPUT.txt against the current code. The user explicitly approved sending the listed repository files to their authenticated OpenCode model for this bounded implementation.

## Allowed product and test files

Read/edit only:
- `cloud/api_server.py`
- `cloud/site/cloud-learning-ui.js`
- `cloud/learning_extensions.py`
- `cloud/assessment_data.py`
- `tests/test_firebase_cloud_ui.js`
- `tests/test_firebase_assessment_data.py`
- `tests/test_firebase_learning_extensions.py`
- this cell's `REPORT.md`

You may read only these additional instruction files: `AGENTS.md`, `.mece/WAVE.md`, this `TASK.md`, and this cell's `INPUT.txt`. Do not inspect secrets, databases, student/teacher records, local credentials, generated build output, or any other repository files. Do not use shell commands, network, package installation, or other tools. Do not edit project configuration, docs outside this cell, deployment, CI, or unrelated behavior. If a permission check denies an action, stop and report it; do not seek broader access.

## Required behavior and regression coverage

1. Preserve an 8 MiB maximum for decoded raw voice media. Make the JSON request limit large enough for an 8 MiB base64 payload plus bounded metadata/text overhead. Keep or add server-side decoded-size validation at 8 MiB. Cover near-cap and over-cap behavior with tests where practical.
2. Tie a teacher's due-date extension to the exact assignment and student using the existing `/api/essay/exception` endpoint and `assignmentExceptions` document. Remove the `supportProfiles.extended_due_at` fallback from assignment detail, normal answer save, and revision submission so legacy profile values cannot extend unrelated assignments. Do not delete or rewrite existing profile data. Keep support preferences working.
3. When updating an exception's due date, do not accidentally revoke or reset an existing `allow_resubmission` value merely because the UI is changing the date. Validate the due-date input using existing validation conventions and preserve assignment/student authorization.
4. Add backend and UI regression tests proving an extension for assignment A does not affect assignment B for the same student, support-profile preference updates do not alter assignment exceptions, and the UI submits the assignment ID to the exception endpoint.

Do not weaken security checks or modify unrelated behavior. If a safe change cannot fit the allowed paths, stop and explain the blocker rather than expanding the scope.

## Required report

Create `.mece/cells/FIX-AUDIO-DUE/REPORT.md` containing:
- `CELL=FIX-AUDIO-DUE`
- `INPUT=.mece/cells/FIX-AUDIO-DUE/INPUT.txt`
- changed file paths and concise implementation summary
- tests added, tests actually run (if any), and recommended Codex verification commands
- remaining risks or blockers

Never claim a test passed unless you executed it. Do not overwrite other files.
