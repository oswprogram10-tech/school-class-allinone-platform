# A13 — 종이 카드 스캔 (서버 기반 v2): implementation report

Date: 2026-10-25
Cell: `A13-PAPER-CARD-SCAN-20261025`
Result: **server-backed class/activity card sessions implemented and
synthetically tested on both the local SQLite and cloud Firestore backends. Not
committed, deployed, or validated on a real camera, printer, or QR scanner.**

This report supersedes the earlier offline-prototype report. The offline v1
prototype (synthetic `S01` labels, no roster, no backend) was replaced because it
could not satisfy the requirement that cards belong to a teacher-selected
authorized class/activity and that a card be non-reusable.

## 1. Implemented behaviour

### Files

- `교사용_프로그램/paper-card-scan.html` — teacher page: class/activity
  selection, server session creation, printing, camera/image/manual reading,
  confirmation queue, confirmed results, CSV.
- `교사용_프로그램/paper-card-scan-core.js` — pure payload helpers for the v2
  opaque student token and the v1 class-wide answer card, strict parsing, bounded
  label generation, duplicate-aware display tally.
- `교사용_프로그램/paper-card-scan.js` — same-origin `/api/essay` controller for
  session creation, token resolution, confirmation, refresh, warnings, and
  `sessionStorage` pending retention.
- `서버/essay_features.py` — additive local tables
  `essay_paper_card_sessions`, `essay_paper_card_cards`,
  `essay_paper_card_responses`, plus the session/mint/resolve/confirm methods.
- `서버/essay_api.py` — routes `paper-card-session-create`,
  `paper-card-session`, `paper-card-resolve`, `paper-card-confirm`.
- `cloud/learning_extensions.py` — `paperCardSessions` / `paperCardTokens` actions
  and dispatch.
- `cloud/backup_scope.py` — backup classification for `paperCardSessions` and
  `paperCardTokens`.
- `학생용_프로그램/essay.js` — teacher `자료 준비` navigation entry.
- Tests: `tests/test_paper_card_scan.js`,
  `tests/test_essay_extensions.py`, `tests/test_firebase_learning_extensions.py`,
  `tests/test_stage6_ui_assets.js`.

### Class/activity authorization

- The teacher selects a class from their own `/api/essay/classes` list and may
  link an activity from `/api/essay/assignments`. The activity must belong to the
  selected class.
- The server calls the existing class authorization path (`class_access` locally,
  `authorize_teacher_class` in the cloud) before minting anything. A teacher who
  is not the owner and has no active grant is rejected with 403; a student cannot
  create, read, resolve, or confirm a session.
- A session stores the class, optional assignment, title, creator, and roster
  snapshot. The UI is not the authorization boundary.

### Opaque, non-reusable tokens

- One card is minted per active student. The printable QR is exactly
  `{"v":2,"kind":"student","t":"<opaque token>"}`. It carries no name, student
  number, class, score, or answer.
- The local backend stores the token digest; the cloud backend uses
  `SHA-256(token)` as the `paperCardTokens` document id. `paperCardTokens` stores
  only `class_id`, `session_id`, `student_id`, `used_at`, and `created_at`.
- The readable token is returned once in the creation response so the teacher can
  print, and is never returned again by session reads.
- Confirmation consumes the token atomically. A second confirmation with the same
  token and same idempotency key/answer is reported as `duplicate: true` and does
  not add a second response. Reusing the token with a different key or answer is
  rejected.
- Answer cards keep the class-wide v1 payload and are reusable by design.

### Scanned result retention and confirmation

- `paper-card-resolve` only resolves a token to the session's student and returns
  an explicit result code; it does not save anything. The session's
  `confirmed_count` and `used_count` remain unchanged.
- The browser keeps unconfirmed scans in `sessionStorage` under the current tab.
  They are not written to `localStorage` or IndexedDB, and they disappear when the
  tab closes.
- Only the teacher `확인` action calls `paper-card-confirm`. Confirmed results and
  the token consumption are transactional (local `BEGIN IMMEDIATE`; cloud
  `_transactional` plus a Firestore transaction).
- Confirmed rows are read back from the server, so a tab reload restores the
  confirmed result list without re-using tokens.

### Warnings and fallbacks

- Unknown token → `PAPER_CARD_TOKEN_UNKNOWN`.
- Token belongs to another class/session → `PAPER_CARD_OTHER_CLASS`.
- Token already consumed → `PAPER_CARD_TOKEN_USED`.
- Missing session → `PAPER_CARD_SESSION_NOT_FOUND`; mismatched activity →
  `PAPER_CARD_ACTIVITY_NOT_FOUND`; empty roster → `PAPER_CARD_EMPTY_ROSTER`; too
  many cards → `PAPER_CARD_TOO_MANY_CARDS`.
- The UI shows explicit Korean warnings for duplicate/misread/other-class/used
  cards and requires the teacher to reconcile against the physical cards.
- Camera uses `getUserMedia` + `BarcodeDetector` when available. If
  `BarcodeDetector` is absent, the camera/image buttons are disabled and manual
  paste of the QR text is the fallback. Camera tracks are stopped on stop and on
  unload.
- No OCR, handwriting recognition, external upload, external URL, or third-party
  card service is used. All requests are same-origin relative `/api/essay/...`.

## 2. Persistence, backup, and migration scope

- The three local tables are additive (`CREATE TABLE IF NOT EXISTS`); no existing
  schema or version was changed.
- The local A13 tables are not added to `MIGRATION_RECORD_RULES`, because the
  migration package is a scoped content transfer, not a database clone. Local
  SQLite backups copy the whole database file via the SQLite backup API, so the
  tables are still backed up.
- Cloud backup scope now reports **132 known collections / 116 included** after
  adding `paperCardSessions` and `paperCardTokens`.
- `paperCardTokens` intentionally does not contain readable tokens or student
  names.

## 3. Verification

- `node --test tests/test_paper_card_scan.js`: **12 pass / 0 fail**.
  - v2 student payload carries only an opaque token and no name/id;
  - answer cards keep the v1 class-wide payload;
  - legacy v1 name cards still parse but expose no token;
  - invalid/foreign payloads (wrong version, wrong kind, empty/short token,
    malformed JSON, arrays, non-objects) are rejected;
  - bounded label generation;
  - duplicate-aware display tally;
  - class/activity selection calls the same-origin APIs and never constructs a
    student token in the browser;
  - scans resolve server-side, stay unconfirmed, and use `sessionStorage` only;
  - duplicate/other-class/used/unknown warnings exist;
  - `BarcodeDetector` fallback, camera track release, and manual input exist;
  - no OCR/upload/`innerHTML`/external URL and all `fetch` targets are relative
    `/api/essay/` paths;
  - every element id used by the script exists in the HTML.
- `python -B -m unittest discover -s tests -p test_essay_extensions.py`:
  **25 OK**, including two new A13 tests:
  - class-scoped session, opaque payload, 403 for another teacher, resolve does
    not save, confirmation is idempotent and consumes the token, a second answer
    is rejected, and session reads do not leak the token;
  - other-class token, unknown token, mismatched activity, and empty roster are
    rejected without confirming anything.
- `python -B -m unittest discover -s tests -p test_firebase_learning_extensions.py`:
  **54 OK**, including two new A13 tests covering the same boundaries plus
  digest-only `paperCardTokens`, `PAPER_CARD_TOKEN_USED`, foreign-teacher 403, and
  `PAPER_CARD_ACTIVITY_NOT_FOUND` / `PAPER_CARD_EMPTY_ROSTER`.
- `node --test tests/test_stage6_ui_assets.js`: **7 pass**, including the teacher
  navigation entry and asset reachability.
- `node --check` on `paper-card-scan-core.js`, `paper-card-scan.js`, and
  `cloud/site/marketplace.js`: passed.
- `python -B -m py_compile` on `서버/essay_features.py`, `서버/essay_api.py`,
  `cloud/learning_extensions.py`, `cloud/backup_scope.py`: passed.
- Backup suites `test_firebase_backup.py` (43 OK) and
  `test_firebase_backup_consistency.py` (24 OK) pass with the new collections.

## 4. Unverified / blocked operational checks

- **No physical camera, printer, printed card, QR scan, or CSV-in-spreadsheet
  test was run.**
- `BarcodeDetector` support varies by browser (notably absent in some desktop
  browsers). Manual paste is the tested-in-code fallback, but the actual
  camera/tablet matrix is unverified.
- Recognition accuracy, print size, card durability, lighting/angle tolerance,
  and false-read rate are unmeasured. There is no confidence score, image
  preprocessing, rotation handling, or multi-card-per-frame support.
- Duplicate and other-class warnings rely on the teacher reconciling against the
  physical cards; there is no automatic identity proof.
- No accessibility/screen-reader test, no official gradebook/attendance export,
  and no multi-device sync.
- No live Firebase, deployment, or production-data test. No package install,
  commit, push, merge, or deploy.

## 5. Decision needed

- A real rollout would require a privacy/retention review, supported-browser and
  tablet decision, card-stock/print settings, and an accuracy-validation plan
  before this is treated as more than a teacher convenience.

## 6. Follow-up added (2026-10-25): teacher checklist

Because the app cannot verify the camera, printer, print scale or card stock, the
teacher page now carries an explicit acknowledgement checklist instead of
implying hardware validation:

- `교사용_프로그램/paper-card-scan.html` adds card **4. 교사 확인 체크리스트**
  (results renumbered to 5) with four checkboxes:
  `check-physical`, `check-duplicates`, `check-no-hardware`, `check-not-official`.
  The notice states that the screen cannot verify camera/printer/QR print state
  or recognition accuracy, and that results must not be moved straight into
  official grades or attendance.
- `교사용_프로그램/paper-card-scan.js` adds `CHECKLIST_IDS` /
  `checklistComplete()` / `syncChecklist()`. `export-csv` stays disabled until
  there is at least one confirmed result **and** all four boxes are checked, and
  `exportCsv()` re-checks at click time so a stale disabled flag cannot bypass
  it. A missing checkbox element fails closed (export stays disabled).
- `tests/test_paper_card_scan.js` gains
  `A13 teacher checklist gates export and never claims hardware validation`
  (**13 pass total**, including the existing camera → image → manual
  `BarcodeDetector` fallback, track-release and no-OCR/no-upload cases).

The checklist is an acknowledgement, not a validation. It does not scan, weigh,
verify or grade anything, and it does not change the server confirmation flow.

## 7. Still unverified after this follow-up

- No physical camera, printer, printed card, QR scan, or real tablet test.
- `BarcodeDetector` availability still varies by browser; manual paste remains
  the only tested fallback.
- No screen-reader/accessibility audit and no live Firebase/deployment check.
