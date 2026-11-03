# A09-HELP-REQUEST-QUEUE-20261025

## Goal

Implement only A09: an in-class, class-time help-request queue that extends the existing A01
teacher processing list. During a lesson a student can explicitly ask the teacher for help from the
assignment, inquiry, or game screen; the teacher sees the request in the existing dashboard help
area and moves it `확인` -> `지원 완료`; the student sees the acknowledgment and the final status.

No new top-level menu, no duplicate help list, and no class-wide public view. A10 and later cells are
out of scope.

## Approved file scope

- `cloud/learning_extensions.py` — A09 actions, constants, and service methods (create / teacher
  queue / student own view / status change), audit, legacy `need_help` synthesis, and the
  `helpRequests` collection name.
- `cloud/backup_scope.py` — `helpRequests` in the backup scope and known-collection list (backup
  only; not a restore target).
- `서버/essay_stage2.py` — local `help_requests` table/indexes and the same four service methods,
  audit, legacy `need_help` synthesis.
- `서버/essay_api.py` — GET `help-requests`, GET `my-help-requests`, POST `help-request`, POST
  `help-request-status` route mappings.
- `학생용_프로그램/help-request-widget.js` — new shared student widget (explicit request, own
  status, loading/error/empty, duplicate guard).
- `학생용_프로그램/essay.js` — teacher dashboard per-request rows and inline status actions; student
  assignment-screen widget mount; help rows excluded from the work count once resolved.
- `학생용_프로그램/essay-extra.js` — read-only assignment-report help card for the same queue.
- `학생용_프로그램/essay.css` — A09 teacher/student help styles, including high-contrast rules.
- `학생용_프로그램/essay.html`, `inquiry.html`, `inquiry.js` — widget script/mount and periodic
  status refresh on the inquiry screen.
- `학생용_프로그램/game-content.html`, `game-content.js` — widget mount on the local game content
  screen.
- `cloud/site/game-content-student.html`, `cloud/site/cloud-game-content-student.js` — widget mount
  on the cloud game content screen.
- Related synthetic tests: `tests/test_help_request_queue.py` (new), `tests/test_help_request_widget.js`
  (new), and the teacher help-queue scenario in `tests/test_essay_browser.js`.
- `.mece/WAVE.md`, `.mece/SYNTHESIS.md`, and this cell's records.

No other product file is part of A09. All pre-existing uncommitted cells (A01, A02, A06, A08,
marketplace, login/public-home work) remain untouched and their behavior is preserved.

## Required behavior

- Reuse the existing A01 dashboard help area, the existing reflection understanding value
  `need_help`, the existing inquiry/game student screens, and the existing class permission checks.
- Teacher sees requester, class, assignment/inquiry/game context, request time, and status; status
  changes persist with the handling teacher and timestamp.
- Student sees an acknowledgment and the current status on the screen where the request was made.
- A student can create and read only their own requests. Other students' names, content, or status
  are never exposed on a student or public game screen.
- Do not modify reflection records and do not infer a request from free text. Reflection notes are
  never rendered as request content.
- Repeated clicks must not create duplicate active requests. The latest status wins; a resolved
  request is reopened only by a new explicit request from the same student.
- The server verifies the signed-in student identity and active class membership for creation, and
  the existing class permission for teacher reads/status changes. Hiding a UI control is not
  authorization.
- Audit status changes. No whole-class public view, ranking, or scoring.
- Loading, error, and empty states are distinct; a failed fetch is never shown as zero requests.
- Preserve A01/A02/A06/A08 behavior. Synthetic verification only; no commit, push, deploy, package
  install, production-data access, or schema-format bump.

## Data and UI decisions

- One stable request per logical `(context_type, context_id, student_id)`:
  opaque `hr1_` + unpadded URL-safe base64 of JSON
  `[context_type, context_id, student_id]`. The id is never parsed by splitting; legacy
  `type__id__student` rows are read by exact id and matched for dedupe/reopen by stored fields.
- Statuses are exactly `requested` -> `acknowledged` -> `resolved`. Same-status changes are
  idempotent. A resolved request is reopened in place with `request_count + 1` and a new history
  entry.
- Cloud storage is the `helpRequests` collection; local storage is the `help_requests` SQLite table.
- Cloud backup copies the whole request document (student id/name, class/context, status,
  handler/time, history); the `backup_scope.py` note must say so and note that reflection notes and
  answer text are not part of the document.
- Legacy explicit `need_help` reflections are synthesized as read-only `requested` rows for the
  teacher queue and the student's own view. A teacher status change materializes the stable request
  document/row; the reflection itself is never edited.
- The teacher dashboard renders one row per request with inline actions. The assignment report help
  card is a read-only filter of the same class-scoped queue.
- The student widget is mounted once per screen and never reads another context or another student.
  A monotonic load token invalidates older in-flight status reads when a send starts or a newer load
  begins, so a stale success or error response cannot overwrite the submitted request.
