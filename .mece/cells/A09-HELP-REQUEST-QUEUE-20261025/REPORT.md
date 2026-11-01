# A09-HELP-REQUEST-QUEUE-20261025 report

Status: implementation and synthetic verification complete. No commit, push, merge, deploy,
package install, production-data access, or schema-format bump was performed.

## Summary

A01 already surfaced the latest explicit `need_help` reflection inside a protected assignment
report, but there was no class-time queue a student could explicitly raise from the assignment,
inquiry, or game screen, and no persisted acknowledgment/finish state with a handler and time.

A09 adds that queue on the **existing** surfaces:

- the student raises help from the existing assignment answer view, inquiry workspace, or game
  content screen through one shared widget (`학생용_프로그램/help-request-widget.js`);
- the teacher handles it in the existing A01 dashboard processing list (`도움 요청` filter), where
  each request is one row with requester, class, context, request time, status, and inline
  `확인` / `지원 완료` actions;
- the existing assignment report gains a read-only card for the same class queue;
- the student sees `도움 요청` -> `확인함` -> `지원 완료` on the screen where the request was made.

There is no second help list and no new top-level menu. A student only ever reads their own request
rows. Reflection records are never modified, and reflection notes are never rendered as request
content.

## Changed files

A09-specific changes; all other pre-existing uncommitted cells remain untouched.

| File | A09 change |
|---|---|
| `cloud/learning_extensions.py` | Added `help-requests` / `my-help-requests` read actions and `help-request` / `help-request-status` write actions; `helpRequests` in `COLLECTIONS`; `HELP_CONTEXT_TYPES`, `HELP_ACTIVE_STATUSES`, `HELP_STATUS_LABELS`, `HELP_ID_PREFIX`; the A09 service block (`_help_request_id`, `_help_request_key`, `_help_request_identity`, `_help_request_ref`, `_help_stored_request_id`, `_help_status_label`, `_help_context_title`, `_help_public`, `_help_active_memberships`, `_help_latest_reflections`, `_help_legacy_doc`, `_help_student_name`, `_help_context_for_student`, `get_help_requests`, `get_my_help_requests`, `create_student_help_request`, `update_help_request_status`), its dispatch entries, transactional writes, audit records, and legacy synthesis. |
| `cloud/backup_scope.py` | Added the class-scoped `helpRequests` backup rule (`privacy="student_work"`). The note now matches the full-document copy: student id/name, class/context, status, handler/time, and history; never reflection notes or answer text. Not a restore target. |
| `서버/essay_stage2.py` | Added the `help_requests` table and class/student indexes (created unconditionally with `CREATE TABLE IF NOT EXISTS`), `HELP_STATUS_LABELS` / `HELP_ACTIVE_STATUSES`, the local A09 methods (`_help_request_id`, `_help_request_key`, `_help_request_identity`, `_help_stored_request_id`, `_help_public`, `_help_student_name`, `_help_latest_reflections`, `_help_legacy_row`, `_help_insert`, `_help_context`, `get_help_requests`, `my_help_requests`, `create_help_request`, `update_help_request_status`), audit records, and legacy synthesis. |
| `서버/essay_api.py` | Added GET `help-requests`, GET `my-help-requests`, POST `help-request`, POST `help-request-status`. |
| `학생용_프로그램/help-request-widget.js` | New shared student widget: explicit request, own-status display, loading/error/empty states, pending-send guard, duplicate/active guard, resolved re-request. |
| `학생용_프로그램/essay.js` | Teacher dashboard: per-class `help-requests` fetch, `applyHelpData`, `loadHelpClass`, `changeHelpStatus`, `helpRequestRow`, `helpStatusMeta`, and per-request rows with inline actions. Student: widget mount in `studentAnswer`. Resolved requests stay visible read-only but are no longer counted as pending work. |
| `학생용_프로그램/essay-extra.js` | `renderHelpRequestsCard`: class-scoped, assignment-filtered read-only status card, no notes, linked to the teacher dashboard. Returns early without `classId`. |
| `학생용_프로그램/essay.css` | A09 teacher/student help styles and high-contrast rules. |
| `학생용_프로그램/essay.html` | Loads `help-request-widget.js` before the student bundle. |
| `학생용_프로그램/inquiry.html`, `inquiry.js` | Inquiry widget host/script, mount for the active activity, and a status refresh on every fourth inquiry poll. |
| `학생용_프로그램/game-content.html`, `game-content.js` | Local game-content widget host/script, mount for `game_id`/`class_id`, 20-second refresh. |
| `cloud/site/game-content-student.html`, `cloud/site/cloud-game-content-student.js` | Cloud game-content widget host/script and mount, 20-second refresh. |
| `tests/test_help_request_queue.py` | New synthetic cloud + local suite (24 tests). |
| `tests/test_help_request_widget.js` | New synthetic `vm` DOM suite for the student widget (6 tests). |
| `tests/test_essay_browser.js` | Added the teacher dashboard help-queue scenario (28 tests total): requester/context/time/status, `확인` -> `지원 완료`, reload, resolved read-only row, and pending-count behavior. |
| `.mece/cells/A09-HELP-REQUEST-QUEUE-20261025/{TASK.md,INPUT.txt,REPORT.md}` | This cell's records. |
| `.mece/WAVE.md`, `.mece/SYNTHESIS.md` | A09 status and verification records. |

Pre-existing unrelated working-tree changes (A01/A02/A06/A08/marketplace/public-home) are **not**
A09 work and were not reverted. In particular, the A06 additions in
`tests/test_essay_stage2.py` / `tests/test_firebase_learning_extensions.py` and the marketplace
entries in `cloud/backup_scope.py` remain as they were.

## Data flow

### Student creates a request

1. `help-request-widget.js` POSTs `/api/essay/help-request` with
   `{context_type, context_id, class_id?}`. `class_id` is optional on assignment/inquiry requests
   (the server derives it) and required on game requests.
2. The server authenticates the session actor and requires the student role.
3. Context validation:
   - **assignment** — reuses the existing student-assignment authorization: the assignment exists,
     is not `draft`, is assigned to this student, and the student is an active member of its class.
   - **inquiry** — the activity exists and is not `deleted`/`archived`; the student is an active
     member of the activity's class.
   - **game (cloud)** — the student is an active member of the requested class and a `gameRooms`
     document for that class/game is `running`.
   - **game (local)** — the student is an active member of the requested class and the id is a known
     game or has a `game_content_sessions` row for that class. The local surface has no running-room
     gate; this difference is recorded under Unresolved items.
   - A supplied `class_id` that disagrees with the derived class is denied with 403.
4. The stable document id is opaque and collision-free: `hr1_` + unpadded URL-safe base64 of
   `[context_type, context_id, student_id]`. No component is recovered by splitting the id, so a
   context id or student id containing `__` cannot collide with another tuple. Before writing, the
   server finds an existing stored row for the same logical tuple and reuses its exact document id
   (including legacy `type__id__student` ids), so old rows are never duplicated. The write is
   transactional:
   - no document -> create `requested` with `request_count = 1`;
   - active (`requested`/`acknowledged`) -> return the existing request with
     `created: false`; no new cycle;
   - `resolved` -> reopen the same document/row as `requested`, increment `request_count`, clear the
     acknowledgment/resolution fields, append a `requested` history entry;
   - any other stored status -> 409.
5. `help_request_create` or `help_request_reopen` is audited against the student actor.

### Teacher reads and changes status

1. The dashboard fetches `/api/essay/help-requests?class_id=…` for each class the teacher can read.
2. The teacher queue is class-scoped only. Each item carries the requester, class, context type/id/
   title, status, request time, acknowledgment/resolution time and handler, `active`, `request_count`,
   and history. Reflection notes are not part of the contract.
3. `확인` POSTs `{class_id, request_id, status: "acknowledged"}`;
   `지원 완료` POSTs `{..., status: "resolved"}`.
4. The service re-authorizes the teacher for that class and re-reads the request inside a
   transaction. Ordering is strictly `requested` -> `acknowledged` -> `resolved`. A same-status
   change is idempotent (no extra history entry, no extra audit). Any other transition is 409
   `HELP_STATUS_ORDER`; only `acknowledged`/`resolved` are accepted targets.
5. The change persists `acknowledged_at` / `acknowledged_by` / `acknowledged_by_id` or
   `resolved_at` / `resolved_by` / `resolved_by_id`, appends history, and writes
   `help_request_acknowledged` / `help_request_resolved` with the teacher actor.

### Student reads status

1. The widget GETs `/api/essay/my-help-requests?context_type=…&context_id=…[&class_id=…]`.
2. The server filters stored rows by the authenticated student id and the student's active classes;
   a supplied foreign `class_id` is denied with 403.
3. The widget keeps only the row matching **its own** `context_type`/`context_id`; it never falls
   back to another activity's row.
4. Statuses render as `도움 요청` (with request time), `확인함` (with acknowledgment time and
   teacher), or `지원 완료` (with resolution time and teacher). A resolved request offers an explicit
   re-request; an active request disables the button.

### Legacy `need_help` reflections

- Only a student's latest reflection for an assignment is considered, and only when that latest
  explicit choice is `need_help`. A later `confident`/`confused` reflection supersedes the earlier
  help request, matching the local backend.
- The teacher queue and the student's own view synthesize a read-only `requested` row with
  `source: "reflection"`; nothing is written while reading.
- Draft assignments are skipped.
- Free text (`confused`, a note, an answer body) never creates a request.
- The note is never selected into the public shape. The local query selects only `student_id` and
  `created_at`; the cloud synthesis drops `note`; tests assert the note and the `note` key never
  appear in teacher or student payloads.
- The reflection record is never updated. A teacher status change materializes the stable
  `helpRequests` document from the synthesized row, after which the queue uses the stored request.
  If a stored row already exists for the same logical tuple (including a legacy-format id), it is
  reused instead of creating a second row.

## Permission boundaries

| Operation | Server check |
|---|---|
| Student create | Authenticated student actor; assignment/inquiry/game context authorization plus active class membership; supplied class must match the derived class. |
| Teacher queue read | Authenticated teacher actor; existing `authorize_teacher_class(uid, class_id, action="read", roster=True)` (cloud) / `role(... 'teacher')` + `class_access(db, actor, class_id, 'read', roster=True)` (local). No `analyze` requirement. Co-teacher `read` grants work; revoked/foreign grants are denied. |
| Teacher status change | Same teacher + class `read`/`roster` check, plus the stored request must belong to that class. A student actor is denied. |
| Student own view | Authenticated student actor; only active memberships of that student; results filtered by `student_id`; foreign `class_id` denied. |
| Public / class-wide view | None. There is no anonymous or whole-class help endpoint, ranking, or score. |

The student dashboard list is built only from the per-class teacher endpoint. The student widget
renders only the signed-in student's own rows for its own context. Hiding a button is not relied on
for authorization; every operation re-checks identity and class access on the server.

## Frontend behavior

### Teacher dashboard

- Uses the existing A01 action-center shape and `도움 요청` filter; no new menu or separate list.
- One row per request: `{student} · {context_title}`, then `{class} · {과제|탐구 활동|게임} ·
  {요청|확인|지원 완료} time [· handler]`.
- `requested` rows offer `확인`; `acknowledged` rows offer `지원 완료`; `resolved` rows show
  `처리 완료` read-only. An assignment row also offers the existing `과제 화면` link.
- Buttons disable while saving and the class queue is reloaded after a status change, so the next
  status comes from the server.
- A failed class fetch is recorded in `actionErrors.help`, which makes the help count `null`
  (rendered as `—`/`확인 실패`/`확인 불가`, never `0`) and shows the existing partial-failure warning.
  An empty successful queue renders the normal "no work" state.
- Resolved rows remain visible as status history but contribute `0` to the processing count; only
  `requested`/`acknowledged` rows count as pending work.

### Assignment report card

- `renderHelpRequestsCard` fetches the same class-scoped queue, filters to the assignment, and shows
  each student's current status and time/handler.
- It never renders a reflection note or answer text, and it links back to the teacher dashboard for
  status changes. It returns early when no `classId` is available (no unscoped fetch).

### Student widget

- One mount per screen (`assignment` answer view, inquiry workspace, local game content, cloud game
  content); the assignment widget is available while answering, not only after submission.
- Distinct states: loading ("도움 요청 상태를 확인하는 중입니다."), empty ("아직 도움 요청을 보내지
  않았습니다."), requested, acknowledged, resolved, load error with `다시 확인`, and send error with
  the server message.
- While a send is pending, the button is disabled and further loads are skipped. An active request
  also disables the button. After a resolution the student may explicitly re-request.
- A monotonic load token makes every response carry the sequence that started it. Starting a send,
  or a newer load, invalidates older in-flight loads; a stale success **or error** response is
  ignored, so a just-submitted request is never visually reverted to empty or replaced by a delayed
  failure. Regression tests resolve an older empty response and an older failure after the POST
  completes.
- Status refresh: assignment on mount/action, inquiry on every fourth 4-second poll, game content
  every 20 seconds.

## Duplicate and repeat-request semantics

- The stable logical key `(context_type, context_id, student_id)` makes repeated clicks idempotent:
  while `requested` or `acknowledged`, the server returns the existing row with `created: false`.
  Lookup uses stored fields, not the id format, so legacy rows keep working.
- Same-status teacher actions are idempotent: the response is the current row, with no extra history
  or audit entry.
- After `resolved`, the same student's next explicit request reopens the same row
  (`request_count + 1`, history appended, acknowledgment/resolution cleared). A resolved request is
  never reopened by a page refresh, a read, or a legacy reflection read.
- Full history is retained; the stored `status` is always the latest status.

## Backup and schema notes

- Cloud backup includes `helpRequests` scoped by `class_id` with `privacy="student_work"`. The
  backup copies the **whole request document** (as `backup_service.py` does for every collection):
  student id/name, class and activity context, current status, handler and timestamps, request
  count, and status history. The `backup_scope.py` note now says exactly that. Reflection notes and
  answer text are never part of the request document, so they are not copied here. It is not in the
  restore collection set, and the local full-database backup is unchanged.
- Local `help_requests` is created with `CREATE TABLE IF NOT EXISTS` during feature initialization,
  so existing databases gain it without a migration. `STAGE2_SCHEMA_VERSION` intentionally remains
  `7`: the question-package format did not change. (`SCHEMA_VERSION` is stage 4's `9`.)
- No new event collection, ranking, scoring, or per-class public listing was added.

## Verification performed

Run from the repository root on 2026-10-25:

| Command | Result |
|---|---|
| `python -B -m unittest discover -s tests -p "test_help_request_queue.py"` | **24 passed** |
| `python -B -m unittest discover -s tests -p "test_essay_stage2.py"` | **24 passed** |
| `python -B -m unittest discover -s tests -p "test_firebase_learning_extensions.py"` | **45 passed** |
| `python -B -m unittest discover -s tests -p "test_firebase_backup_modules.py"` | **24 passed** |
| `python -B -m unittest discover -s tests -p "test_firebase_backup.py"` | **43 passed** |
| `python -B -m unittest discover -s tests -p "test_firebase_backup_consistency.py"` | **24 passed** |
| `python -B -m unittest discover -s tests -p "test_essay_stage3.py"` | **13 passed** |
| `python -B -m unittest discover -s tests -p "test_essay_stage4.py"` | **20 passed** |
| `python -B -m unittest discover -s tests -p "test_question_package_sharing.py"` | **13 passed** |
| `node --test tests/test_help_request_widget.js` | **6 passed / 0 failed** |
| `node --test tests/test_essay_browser.js` | **28 passed / 0 failed** |
| `node --test tests/test_firebase_cloud_ui.js` | **1 passed / 14 checks** |
| `node --check` on all changed JavaScript (`essay.js`, `essay-extra.js`, `help-request-widget.js`, `inquiry.js`, `game-content.js`, `cloud-game-content-student.js`) | passed |
| `python -B scripts/firebase_prepare.py --output <temp>` | succeeded; generated hosting contains `help-request-widget.js`, `essay.html` references it, and `essay-app.js` contains `help-request-status` |
| `git diff --check` | passed; line-ending notices only |

`test_help_request_queue.py` covers: cloud request/queue/own-view with requester, class, context,
title, and time; ordered status changes, persistence of handler/time, history, and audit; duplicate
clicks; resolved reopen; cross-class/role denial; co-teacher `read` permission (and revocation);
legacy `need_help` synthesis without note leakage; a later `confident` reflection superseding an
older `need_help`; no materialization on read; no request from `confused` or free text;
inquiry/game context validation; student isolation; opaque id collision checks for components
containing `__`; an assignment id containing `__` end to end; a long opaque id (>128 chars) still
updatable; a stored legacy-format row reused (not duplicated) by identity, reopened, and updated
through a new-format id; and the same core behavior locally (including
`help_request_create` / `_acknowledged` / `_resolved` / `_reopen` audit rows and a legacy local row).

`test_help_request_widget.js` covers: loading -> empty -> requested -> acknowledged -> resolved
transitions; a failed load shown as an error with retry and no fabricated zero; a failed send shown
as an error without success; strict own-context filtering (an inquiry row does not satisfy an
assignment widget); the exact POST payload; a double click producing only one POST; and stale initial
loads (both success and failure) resolving after a completed send without overwriting it.

`test_essay_browser.js` covers: one class help row with requester/context/time/status, `확인` ->
`지원 완료` with the exact payloads, server reload between transitions, resolved row shown read-only,
and the pending count dropping to `0` after resolution while the row remains visible.

Regression suites preserve A01/A06/A08 and local/cloud behavior. The previously known unrelated
failure remains out of scope (see below).

## Review status

A review pass raised three findings; all three are fixed and covered synthetically:

1. **Backup scope wording.** `cloud/backup_service.py` copies the whole request document, so the
   `backup_scope.py` note was corrected to describe student id/name, class/context, status,
   handler/time, and history, and to say that reflection notes and answer text are never included.
   The full-document copy is intentional; fields were not truncated at backup time.
2. **Ambiguous request ids.** New ids are opaque `hr1_` + URL-safe base64 of the JSON tuple, never
   parsed by splitting. Legacy stored ids remain readable by exact id, and all dedupe/reopen/status
   lookup uses stored `(context_type, context_id, student_id)` fields. Collision, delimiter-bearing
   context, long-id, and legacy-row regressions were added.
3. **Initial-load/send race.** The widget now uses a monotonic load token; starting a send
   invalidates older loads, and stale success/error responses are ignored. Two deferred-response
   regressions cover both stale outcomes.

The checks above are implementation-side synthetic verification. The cell remains uncommitted, so a
later reviewer can inspect the same diff without any release side effects.

## Unresolved items

- **Synthetic verification only.** In-memory `MockFirestore`, temporary SQLite, and a `vm` DOM
  harness were used. No live Firebase/Cloud Run, production data, real account, tablet, or real
  browser session was exercised.
- **No notification channel.** Students learn about acknowledgment through polling/refresh; there
  is no push or in-app alert. The inquiry cadence is about 16 seconds, the game cadence 20 seconds.
- **Game context parity.** The cloud game request requires a running `gameRooms` row; the local
  implementation accepts a known game id or an existing `game_content_sessions` row because the
  local runtime does not expose the same running-room state. A future cell could align this if the
  local runtime gains an authoritative running state.
- **Historical rows are not pruned.** Resolved requests remain in the teacher queue indefinitely as
  read-only history, with no archive/pagination beyond the existing six-row "더 보기" behavior.
  Large-class performance was not load-tested.
- **Former members.** Stored request rows for a student who later left the class remain readable by
  the teacher as history; the requester name is resolved from the student record. New creation is
  always membership-checked. No retention rule was added because A09 forbids a retention-policy
  change.
- **Backup restore.** `helpRequests` is included in cloud backups but is not a restore target; a
  restore will not recreate help-request status. This is recorded deliberately rather than silently
  omitted.
- **Student game coverage.** The widget is mounted on the cloud/local **content** game screen, not on
  every possible external game surface. A game surface without the widget cannot raise an A09
  request.
- **Pre-existing unrelated failure.** `node --test tests/test_cloud_games_runtime.js` fails because
  an earlier uncommitted cell changed `cloud/games_runtime.js` `rewriteHtml` to a five-argument
  signature while that test still calls it with four. This is not an A09 change and was left
  untouched.
- **No commit/push/deploy.** All A09 changes remain uncommitted on top of the prior uncommitted
  cells.
