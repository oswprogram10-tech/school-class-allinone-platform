# A17 — 공동 교사 수업자료 작업공간: implementation report

Date: 2026-10-25
Cell: `A17-CO-TEACHER-LESSON-WORKSPACE-20261025`
Result: **implemented on local and cloud backends with edit, owner-only sharing,
history, restore, and 409 guidance; synthetic tests pass; not committed or
deployed.**

## Implemented behaviour

### Local backend (`서버/essay_stage2.py`, `서버/essay_api.py`)

- Additive columns on `lesson_templates`: `revision` (default 1), `updated_at`,
  `updated_by`. Additive tables:
  - `lesson_template_editors(template_id, teacher_id, granted_by, created_at)`
    with a unique pair;
  - `lesson_template_revisions(id, template_id, revision, title, grade_band,
    subject, overview, sessions_json, ai_promise_json, flow_json, edited_by,
    created_at)` with a template/revision index.
  No schema version bump.
- `_lesson_template_access` returns `owner`, `editor`, or `builtin`; a missing
  grant is 403; built-ins cannot be edited.
- `share_lesson_template`:
  - owner-only; rejects built-ins and another owner's template;
  - accepts `teacher_ids` (existing) or `teacher_logins`, resolving a login
    through `essay_credentials` to an active teacher (`users.role='teacher'`,
    `status='active'`). This was corrected during verification: login lives in
    `essay_credentials`, not `users`.
  - replaces the editor list, excludes the owner, rejects duplicate/nonexistent
    teachers, caps at 20, and audits the editor ids.
- `save_lesson_template`:
  - owner/editor only; requires `expected_revision`;
  - stale revision → 409 `다른 교사가 먼저 저장했습니다…`;
  - title 200 / overview 5000; sessions ≤20; flow normalized with allowed
    authors `{editor, owner}`;
  - increments revision, writes a snapshot, audits role/revision.
- `lesson_template_revisions`: access-checked, newest-first, max 50, editor
  display name and `current` marker.
- `restore_lesson_template`: owner/editor, `expected_revision` check (409),
  snapshot must belong to the template (404 otherwise), restore creates a new
  revision and snapshot, audit `restored_from`.
- `lesson_template_save` response includes `{status, template}` with role and
  editors; list/detail are role-aware (`owner`/`editor`/`builtin`, `owner_name`).
- Existing flow save (`lesson-flow-save`) keeps working for a co-editor and can
  reference owner-owned problems/activities.

### Cloud backend (`cloud/learning_extensions.py`)

- `lessonTemplates` documents gain `revision`, `updated_at`, `updated_by`.
  New collections:
  - `lessonTemplateEditors` with deterministic `{template_id}__{teacher_id}` ids
    (avoids `array_contains`; MockQuery-compatible);
  - `lessonTemplateRevisions` with `ltr_` + digest ids.
- Equivalent access, share, save, list, history, and restore behavior.
- `share_lesson_template` now resolves `teacher_logins` through
  `teacherEmails` (`_email_key` → uid → active `teachers` where `uid`) and falls
  back to the stored `teachers.email`; unresolved login → 400. Explicit
  `teacher_ids` remain supported and must resolve to active teacher profiles.
- Revisions are queried with `template_id ==` + `revision DESCENDING` + limit 50;
  snapshots store title/grade/subject/overview/sessions/ai_promise/flow and
  editor. Restore validates current revision and snapshot ownership.
- Backup:
  - `lessonTemplateEditors` and `lessonTemplateRevisions` linked through
    owner-created template ids (`WHERE_TEMPLATE`);
  - `lessonTemplates` remains owner-scoped;
  - restore validation requires editor/revision template ids to exist in the
    owner's template set. Editor grants do not pull another teacher's private
    materials into the owner's backup.
- Current coverage after A11/A12/A17: **129 known collections / 113 included
  rules**; `MAX_TASKS` raised from 110 to 140. `test_firebase_backup.py` 43 OK and
  consistency 24 OK.

### UI (`학생용_프로그램/essay-stage2.js`)

- `lessonTemplatesView` list now shows `내가 만든 자료` / `공동 편집` / `기본 탑재`,
  subject/grade, current revision, and owner name for shared materials.
- `lessonTemplateEditPanel`:
  - loads current detail; edits title and overview;
  - sends `expected_revision`; on 409 reloads the latest content and tells the
    teacher another teacher saved first.
- `lessonTemplateCollabPanel`:
  - lists editors; owners get a comma-separated login field and a save button
    that replaces the editor list (empty = revoke all);
  - editors see a read-only explanation that only the owner can change sharing;
  - revision table (version, editor, saved time, current/previous) with
    `이 버전으로 복원` for non-current versions;
  - restore sends `expected_revision` and `revision_id`; 409 reloads history;
  - explains that restore itself becomes a new revision.
- Buttons are only shown for non-built-in templates; built-ins retain
  clone-then-edit guidance.
- No public/class/student surface and no messaging field was added.

## Changed files

- `서버/essay_stage2.py`
- `서버/essay_api.py`
- `cloud/learning_extensions.py`
- `cloud/backup_scope.py`
- `cloud/backup_service.py`
- `학생용_프로그램/essay-stage2.js`
- `tests/test_essay_stage2.py`
- `tests/test_firebase_learning_extensions.py`
- `tests/test_stage6_ui_assets.js` (new)

## Verification

- `python -B -m py_compile` on touched Python files: passed.
- `python -B -m unittest discover -s tests -p test_essay_stage2.py`: **26 OK**.
  Covers clone ownership, editor list before/after sharing, `teacher_ids` and
  `teacher_logins` sharing, unresolved login rejection, co-editor save, 409 stale
  save, outsider denial, non-owner share denial, co-editor flow using owner
  material, revision order/current marker/editor name, restore, and outsider
  restore denial.
- `python -B -m unittest discover -s tests -p test_firebase_learning_extensions.py`:
  **50 OK**; equivalent cloud coverage including `teacher_logins` resolution and
  unresolved-login 400.
- `python -B -m unittest discover -s tests -p test_firebase_backup.py`: **43 OK**;
  `test_firebase_backup_consistency.py`: **24 OK**.
- `python -B -m unittest discover -s tests -p test_essay_assets.py`: **5 OK**
  (both role bundles compile with the new stage2 code).
- `node --test tests/test_stage6_ui_assets.js`: **6 pass**, including edit/share/
  history/restore action names, `expected_revision`, 409 handling, and the
  read-only editor-sharing note.
- `node --test tests/test_essay_browser.js`: **28 pass**; `node --test
  tests/test_firebase_cloud_ui.js`: **1 suite pass / 17 checks**.
- `node --check` on `essay-stage2.js` and the bundled app: passed.

## Known limits and operational checks

- **No real-browser or live-Firestore test of the new A17 panels was run.** The
  UI is statically checked; a browser smoke test and a two-account concurrency
  rehearsal are still needed.
- Conflict detection is last-write-wins per revision, not field-level merge. Two
  simultaneous editors can both save if they reload between saves; history keeps
  every version, but there is no automatic merge.
- Sharing replaces the entire editor list; there is no incremental add/remove
  API, invitation, notification, expiry, or pending-acceptance state.
- History is capped at 50 revisions, unpaginated, and stores JSON snapshots; no
  diff view, size cap beyond the existing template fields, or purge policy.
- Restore always creates a new revision; it does not roll back the audit log.
- Ownership transfer, template deletion/archive, editor removal by the editor,
  per-editor permissions, comments, chat, and student access are not supported.
- The co-editor flow builder still lists only the editor's own problems
  (`api('problems')` is owner-scoped). The backend accepts owner-owned problem
  references, but the UI cannot browse the owner's problem bank. This is a
  convenience limitation, not a blocker for shared template/flow editing:
  co-editors can use flow steps that already exist and can save a flow built from
  their own materials. A shared picker would be a separate change because it
  narrows the owner's private problem bank to named co-editors and needs a
  product/privacy decision.
- No accessibility/screen-reader review or mobile layout check for the new
  panels.
- Backup restore is synthetically verified; a production restore must confirm
  editor/revision ordering and that no co-editor's private material enters the
  owner's backup.

## External licensing / operational conditions

No external content, marketplace package, or textbook material was used. Lesson
templates remain teacher-authored or the existing built-in template. No license
change was required.

## Deferred items and decisions needed

- Product decision: whether editor invitations/notifications or an incremental
  editor API are needed; current sharing is owner-managed and silent.
- Product decision: whether co-editors need a shared problem/material picker; the
  backend supports owner-owned references, but the UI currently lists only the
  editor's own problems.
- Operational decision: revision retention/purge and whether owners need an
  export of history.
- Privacy decision: whether co-editor names in history should be visible to all
  editors or only the owner.

No commit, push, merge, deploy, package install, production-data access, or real
account test was performed.
