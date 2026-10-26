# A16-COPY-AND-ASSIGN-20261025 report

Status: implementation and synthetic verification complete. Not committed,
pushed, merged or deployed. No production data or real account was used.

## 1. What already existed

- `import_problem_package` requires `reviewed: true` and a matching
  `preview_hash`, creates independent teacher-owned problem copies, resets the
  learning review/standards, and rejects a bundle without a valid share source.
- `create_assignment` / `create_bundle` create class activities and honour
  `draft`; `create_assignment` also supports `_migration_key`.
- `install_game_share` requires `reviewed: true`, a configured storage bucket,
  a published share and a current approval.
- `assign_game_reflection` created a published reflection assignment for a
  class but had no start/due/student/allow-late inputs.

## 2. Implemented orchestration

New route:

```http
POST /api/marketplace/copy-and-assign
```

Required body:

```json
{
  "type": "problem|game",
  "id": "<share id>",
  "reviewed": true,
  "idempotency_key": "8..200 chars of [A-Za-z0-9_.:-]",
  "class_id": "<class>",
  "source_version": "<version the teacher previewed>",
  "starts_at": "...", "due_at": "...", "student_id": "...",
  "draft": false, "title": "...", "prompt": "..."
}
```

`source_version` is optional. When supplied and different from the live share,
the request fails with `VERSION_MISMATCH` (409) so a teacher cannot copy a
different snapshot than the one reviewed.

### Problem path

1. Re-read the live problem share; a withdrawn/missing share returns
   `SHARED_PROBLEM_NOT_FOUND` (409).
2. `get_problem_share` -> `preview_problem_package` -> `import_problem_package`
   with `reviewed: true`, the preview hash, the original share ID and a
   deterministic import migration key. This reuses the existing copy-on-write
   import and never touches the original problem documents.
3. Add `marketplace_source` provenance to each imported copy: share ID,
   share version, content hash, import time and the source review status at
   import time.
4. Check `_require_learning_review` for every imported copy. If any copy is not
   fully reviewed, the assignment is forced to `draft` with
   `review.reason = <existing review error code>` (currently
   `CURRICULUM_REVIEW_INCOMPLETE`); the response sets
   `visible_to_students: false`. A teacher's explicit `draft: false` cannot
   override this.
5. One imported problem -> `create_assignment`; several (bundle) ->
   `create_bundle`. Both receive the class, schedule, student, late policy and
   draft flag.

### Static game path

1. Re-read the live static game share and its approval binding.
2. `install_game_share` with `reviewed: true`; the existing install contract
   still performs the approval check, quota update, versioned storage and
   audit.
3. `assign_game_reflection` creates the class reflection activity. It now
   accepts optional `starts_at`, `due_at`, `student_id` and `allow_late`
   (default behaviour is unchanged when they are omitted) and validates the
   student's active membership before writing.
4. `copy.runnable` is true only when the share's `source_type` is in
   `READY_SOURCES`. Otherwise the package is installed but the response says
   online runnability is not guaranteed.

### Server-game shares

Server games now use the existing approval/install contract rather than a
source-only refusal:

- `ServerGameService.marketplace_install_source` revalidates the live share and
  returns distinct blocking codes:
  - `SERVER_GAME_SHARE_NOT_FOUND` (404) — not a published share;
  - `SERVER_GAME_APPROVAL_REVOKED` (409) — status `revoked` or a revocation
    timestamp;
  - `SERVER_GAME_NOT_APPROVED` (409) — not `deployed`;
  - `SERVER_GAME_APPROVAL_INVALID` (409) — approval/deployment hashes no longer
    match;
  - `SERVER_GAME_NOT_RUNNABLE` (409) — `deployment.cloud_run_url` is missing, not
    HTTPS, or still a placeholder.
- On success, `_copy_game_and_assign` calls
  `ServerGameService.install_server_game(actor, share_id, {"reviewed": True})`.
  The approved immutable runtime is installed into the teacher's account; the
  bytes are not duplicated.
- The response reports
  `copy.status = "installed"`, `copy.runnable = true`,
  `copy.approval_basis = "approved_server_submission"`, and
  `copy.install_contract = "install_server_game"`.
- The existing game-reflection assignment is created with the same optional
  start/due/student/allow-late inputs as the static-game path. The response says
  class start happens in the existing game control room with this install ID; it
  does **not** claim that a launch occurred.
- The idempotency ledger stores the installed `module_id` and a source record
  (title, version, package hash, source module, `source_type`) so a retry
  revalidates the installed module owner/status instead of installing twice.
  A missing/invalid installed module returns `SERVER_GAME_MODULE_MISSING`; an
  install without an ID returns `SERVER_GAME_INSTALL_FAILED`.

### Idempotency and recovery

- `marketplaceCopyJobs` is a teacher-scoped ledger keyed by
  `sha256(teacher_id:key)`.
- The ledger stores the request fingerprint, status (`pending`, `completed`,
  `failed`), partial progress (imported problem IDs, installed module ID,
  assignment), the final result and an error code.
- A completed retry returns the stored result with `duplicate: true`.
- A pending job younger than 10 minutes returns
  `COPY_ASSIGN_IN_PROGRESS`; a stale pending/failed job can be retried and
  reuses any recorded progress, so an import or install is not repeated.
- The same key with a different fingerprint fails with
  `COPY_ASSIGN_IDEMPOTENCY_CONFLICT`.
- A failed job is updated with the error code and can be retried with the same
  key after the external condition is fixed.

## 3. UI

`marketplace.js` adds a `복사 후 바로 배정` dialog on problem and static-game
details, and a `설치 후 바로 배정` action on an approved server-game detail:

- source title/version and review status shown before the action;
- class selector from the existing `/api/essay/classes`;
- optional start/due (datetime-local), optional draft, and a required
  "내용·출처·검토 상태를 확인했습니다" checkbox;
- a fresh idempotency key per submission;
- result text distinguishes published vs draft, reports imported problem count
  or installed module, and never claims a server game or unapproved game can
  run;
- the server branch keeps the download option, explains that only games whose
  approval/deployment hashes match are installed, and after success shows that
  class start happens in the game control room with the returned install ID.
  It does not call the lower-level `/install` route directly from the
  marketplace.

## 4. Verification

`tests/test_marketplace.py` **49 OK**, including:

- single problem: source version/hash preserved, provenance written, original
  problem untouched, assignment schedule saved, retry returns the same
  assignment with `duplicate: true` and creates no second copy;
- same key with a changed due date -> `COPY_ASSIGN_IDEMPOTENCY_CONFLICT`;
- incomplete learning review -> draft with `CURRICULUM_REVIEW_INCOMPLETE`, and
  an explicit `draft: false` is still forced to draft;
- bundle: all imported problems assigned, originals have no
  `marketplace_source`, retry does not duplicate;
- static game: one install call, reflection assignment with start/due/student,
  `runnable` true for an approved source;
- unapproved static game: copied but `runnable: false` and an explicit
  non-guarantee message;
- server game: approved/deployed matching source installs through
  `install_server_game`, returns `install_contract`, assigns the reflection
  activity, and retries without a second install;
- server game blocking: unpublished share, revoked approval, not-deployed,
  invalid approval/deployment hash, and a placeholder/non-HTTPS `cloud_run_url`
  each return their distinct code;
- withdrawn source failure recorded in the ledger, then a successful retry with
  the same key;
- missing consent -> `COPY_REVIEW_REQUIRED`; missing/malformed key ->
  `IDEMPOTENCY_KEY_REQUIRED`; class authorization failure preserved.

Also: `tests/test_marketplace_ui.js` **3 pass** (including the server
`설치 후 바로 배정` branch and `install_contract` display),
`test_firebase_learning_extensions.py` **54 OK**,
`test_firebase_backup_consistency.py` **24 OK**, `test_firebase_backup.py`
**43 OK**, `test_question_package_sharing.py` **13 OK**, `py_compile`, and
`node --check cloud/site/marketplace.js`.

## 5. Limits and deferred items

- `create_bundle` has no `_migration_key`; bundle retry safety depends on the
  `marketplaceCopyJobs` progress record. If a job failed after the bundle was
  created but before progress was stored, a retry could create another bundle.
  The window is small and is recorded here rather than changing the bundle
  schema in this cell.

  **Fixed (2026-10-25 follow-up):** `AssessmentDataService.create_bundle()` now
  accepts the same 64-hex `_migration_key` contract as `create_assignment()`,
  stores it plus `problem_ids` / `assignment_ids` on the bundle document, and
  returns the existing bundle on a retry after validating author, class,
  student, problem set and `allow_late`. A different request under the same key
  raises `MIGRATION_CONFLICT` (409). `cloud/marketplace.py` now derives
  `marketplace-copy:{teacher}:{key}:bundle` for the bundle branch, so a crash
  between bundle creation and `marketplaceCopyJobs` progress storage is
  idempotent instead of duplicating the bundle. Regression:
  `test_a16_bundle_creation_is_idempotent_for_a_copy_retry` in
  `tests/test_firebase_learning_extensions.py` (57 OK total).
- The game reflection activity is always created as `published`; there is no
  game-specific draft/review state. The response only claims the approved server
  runtime is installed and the reflection activity exists, not that a class
  session has started.
- **Runtime-contract gap (not fixed here):**
  `ServerGameService.install_server_game` has no per-teacher install quota, and a
  server install does not pass through
  `GameService._enforce_game_storage_quota` (that quota counts static package
  bytes). The install does not duplicate bytes, so the storage quota is not the
  right control; inventing a new numeric install quota without an approved
  policy would be worse than documenting the gap. Product/ops must decide the
  intended per-teacher server-game install limit.
- The server-game branch requires a configured storage bucket and a real
  deployment URL for a live install; tests mock these. No live Firebase,
  storage-bucket, Cloud Run, or browser test was run.
- No package install, commit, push or deploy.
