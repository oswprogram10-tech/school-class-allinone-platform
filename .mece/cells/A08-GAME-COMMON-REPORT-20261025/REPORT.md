# A08-GAME-COMMON-REPORT-20261025 report

Status: implementation complete and verified with synthetic tests. No commit, push, merge,
deploy, package install, schema migration, or production-data access was performed.

## Summary

Teachers had no single view that reported, per game, what actually happened in a class and how far
the record could be trusted. Existing surfaces mixed student self-report and participation with
server-graded results and risked presenting either as a learning outcome.

A08 adds a read-only, evidence-only cross-game report to the **existing online teacher game
console** (`cloud/site/cloud-games.html` + `cloud-games.js`, the `수업 운영` panel). It lists only
games that have at least one real record for the selected class, keeps participation /
self-reported activity / server-graded results in separate trust tiers, and states its own limits
in the response and the UI. Nothing is summed, ranked, or graded across games, and no per-game
field is invented when the underlying record does not carry it.

## Changed files

A08-specific changes (other pre-existing uncommitted cells remain untouched and are not part of
A08):

| File | A08 change |
|---|---|
| `cloud/game_service.py` | Imported `KNOWN_GAMES`; added `VERIFIED_CONTENT_SESSION_STATUSES` and the report helpers (`_report_iso`, `_report_sort_key`, `_report_later`, `_report_earlier`, `_game_report_label`); added an additive `roster=False` kwarg to `_verify_class_access`; added `_class_roster` and `get_class_game_report`. |
| `cloud/game_routes.py` | Added `/api/games/report` to the GET route set and its handler (`class_id` query → `svc.get_class_game_report(actor, class_id)`). |
| `cloud/site/cloud-games.html` | Added the `#game-report-section` card (heading, refresh button, description, `#game-report` container) to the `수업 운영` panel. |
| `cloud/site/cloud-games.js` | Added `reportKindLabel`, request-cancellation guard, time/correctness formatters, `reportTable`, `renderGameReport`, `refreshGameReport`, the `#game-report-refresh` binding, and an `await refreshGameReport()` at the end of `refreshStatus`. |
| `cloud/site/cloud-games.css` | Added `.game-report-card` / `.game-report-table` rules. |
| `tests/test_game_report.py` | New synthetic suite (9 tests) for the backend aggregation. |
| `tests/test_firebase_game_sharing_ui.js` | Added the A08 report scenario (mock `/api/games/report`, provenance assertions, load/error/empty states) and a `search` field on the recorded call for class-scope assertions. |
| `.mece/cells/A08-GAME-COMMON-REPORT-20261025/{TASK.md,INPUT.txt,REPORT.md}` | This cell's records. |
| `.mece/WAVE.md`, `.mece/SYNTHESIS.md` | Status updates. |

No other A08 product file was changed. A06 standards aggregation, A02 student home, and A01 teacher
action list were not touched.

## UI location decision

The report lives in the **online teacher game console**, not the learning-analysis screen:

- the task explicitly names `cloud/site/cloud-games*.js`;
- the console already owns class selection and the per-class teacher permission, so the report
  reuses that scope without a new surface or menu;
- A06 just extended the learning-analysis screen, so game records belong next to the game console.

The on-premise local console (`교사용_프로그램/game-hub.html` / `game-hub.js`) is a separate surface
and was deliberately **not** modified (see Unresolved items).

## Aggregation rules

`GET /api/games/report?class_id=<id>` → `GameService.get_class_game_report(actor, class_id)`.

### Record sources and trust tiers

1. **Participation / connection record** — `gameRooms` where `class_id == class_id`. Each
   participant is included only if the student id is an active class member. Emits
   `{source: "gameRooms", room_status, joined_count, students:[{student_id, name, joined_at, last_seen_at}]}`.
   A room with zero active-roster participants does **not** create a report row on its own: an empty
   room document is not evidence. The game still appears if it has a self-report activity log or
   finished question results, and those sections render normally (the empty room simply contributes
   no `participation` section). This is a connection record only; it is never presented as a play or
   a result.
2. **Student self-report** — `gameActivityLogs` where `class_id == class_id` and the author is an
   active class member. Emits `{verified: false, source: "gameActivityLogs", event_count,
   student_count, latest_event_at, latest_event_type, students:[…]}`. Minigame device reports land
   here (`official_grade: False`), so this tier is labelled as self-report and never verified.
3. **Server-graded question results** — `gameContentSessions` where `class_id == class_id` **and**
   `status ∈ {completed, stopped, ended}`. Only progress rows whose `session_id` is one of those
   finished sessions, and whose `student_id` is an active class member, are aggregated. Attempt
   timestamps/correctness come from `gameContentAttempts` for the same finished sessions. Emits
   `{verified: true, source: "gameContentProgress", session_count, latest_session_id,
   latest_result_at, student_count, students:[…]}`.

A running content session is still changing and is never counted as evidence.

### Per-student fields (question games only, from real records)

`problems_attempted`, `problems_solved`, `score_total`, `max_score_total`, `attempt_count`
(sum of the cumulative per-problem `attempts`), `latest_result_at`, and — **only when
`gameContentAttempts` records exist** — `first_attempt_at`, `first_attempt_correct`,
`latest_attempt_at`, `latest_attempt_correct`. When only the cumulative `attempts` count exists,
the first/latest attempt fields stay `null` and the game gains the note
"이 게임은 누적 시도 수만 남아 있어 최초 시도 결과를 표시하지 않습니다." — a first result is never
fabricated.

### Classification, provenance, ordering

- `sources` lists which record kinds exist (ordered `content_results`, `activity_log`,
  `participation`).
- `record_kind` = `verified_results` if server-graded results exist, else `activity_log` if
  self-report exists, else `participation` if any active-roster participant exists, else
  `no_records`.
- `notes` always states the trust level: server-graded results are "공식 성적이나 학급 경제 점수와
  연결되지 않습니다"; self-report is "서버가 정답이나 학습 성과를 검증하지 않았습니다";
  participation-only is "게임 방 참여(연결) 기록만 있고 학습 결과 자료는 없습니다."
- Games are ordered by `(title, game_id)`; students within a game are ordered by `(name,
  student_id)`. Games with no records do not appear (so `no_records` is a classification value, not
  a row in the default response).

### Deliberate omissions

- No cross-game total, rank, grade, or learning level is computed or returned.
- No game score is linked to official grades or class economy.
- Reflection assignments are **not** linked to games: reflection assignments carry no stable game
  identifier, and title/time/student-name matching is forbidden. This is stated in `scope_note`.
- The response carries `scope_note` describing all of the above, and `generated_at`.

## Permission boundaries

- The report requires a teacher actor and `_verify_class_access(..., required_role="teacher",
  action="read", roster=True)`. `_verify_class_access` gained an additive `roster` kwarg that is
  forwarded to the existing `IdentityService.authorize_teacher_class`; existing callers keep
  `roster=False`, so no other path changes behavior.
- Membership authority is `classMemberships` with `active is True`; the name resolves from
  `students.<id>.name` (fallback "학생"). Inactive members, foreign students, and non-roster room
  participants are excluded.
- A non-owner teacher without a grant is denied (403); a student actor is denied (403).
- No cross-student ranking and no student-public data are produced; the report is a single-class
  teacher read only.
- Existing class selection and permission checks in the console are unchanged.

## Frontend behavior

- `refreshStatus()` ends with `await refreshGameReport()`, so the card refreshes with the console
  status using the currently selected class.
- `refreshGameReport()`:
  - shows "게임별 리포트를 불러오는 중입니다." while fetching;
  - on failure shows "게임별 리포트를 불러오지 못했습니다: …" and **never** a 0-count or
    non-participation result;
  - when `class_id` is unset shows "학급을 선택하면 게임별 리포트를 볼 수 있습니다.";
  - uses a monotonically increasing request id so a stale response cannot overwrite a newer class;
  - additionally requires the request's class id to still equal the currently selected class id
    before rendering either success **or** failure, so a response for an old class can never be
    shown after switching.
- Changing the class selector immediately increments the request id and clears the card to a
  neutral message (`학급을 바꾸어 게임별 리포트를 다시 불러옵니다.`), so an in-flight response for the
  previous class is invalidated at once, even before the new class's status lookup finishes.
  Deselecting the class clears the previous result and shows the class-selection prompt.
- `renderGameReport()` begins with the server `scope_note`, then renders one card per game
  (title, `subject · record_kind` label), a participation paragraph + table (labelled "연결
  기록이며 학습 결과가 아님"), a server-graded results paragraph + per-student table
  (해결 문항 / 획득 점수 / 누적 시도 / 최초 시도 / 최근 시도 / 최근 기록), and a self-report
  paragraph + table (이벤트 수 / 최근 이벤트), then the game notes.
- When there are no games: "이 학급에는 아직 저장된 게임 기록이 없습니다. 결과가 없다는 뜻이며
  조회 오류가 아닙니다." — explicitly distinct from the error state.
- A `#game-report-refresh` button re-fetches on demand.

## Verification performed

Run from the repository root on 2026-10-25:

- `python -B -m unittest discover -s tests -p "test_game_report.py"` → **Ran 10 tests, OK**.
- `python -B -m unittest discover -s tests -p "test_game_content.py"` → **Ran 7 tests, OK**.
- `python -B -m unittest discover -s tests -p "test_firebase_game_sharing.py"` →
  **Ran 16 tests, OK (skipped=15)**.
- `node --test tests/test_firebase_game_sharing_ui.js` → **1 pass, 0 fail** (report scenario
  included: class-scoped request, provenance labels, verified/self-report/participation
  separation, load/error/empty states, the empty-room exclusion, and the class-switch race).
- `node --check cloud/site/cloud-games.js` → passed; `node --check tests/test_firebase_game_sharing_ui.js` → passed.
- Python AST parse of `cloud/game_service.py` and `cloud/game_routes.py` → passed.
- `git diff --check` → no whitespace errors (line-ending notices only).

`test_game_report.py` exercises: teacher-only and roster-only permission boundaries (student 403,
foreign teacher 403); only games with records appear; provenance split by `record_kind`; roster
scoping of participation (inactive member and unknown participant excluded); empty rooms alone do
not create a row while a game with an empty room and a real activity log still appears from that log;
only finished content sessions used; per-student attempt/time rollup; that missing attempt records
do **not** fabricate a first result (and produce the note); that self-report is labelled and never
verified; and that no cross-game aggregation field (rank/grade/level/total) is emitted.

`test_firebase_game_sharing_ui.js` also covers the review fix: a delayed class-A report is returned
after switching to class B but before B's status lookup finishes, and must not render; B then renders
normally; deselecting the class clears the previous result.

## Codex review

Independent review: **not ready to pass**. The reported synthetic suites were rerun: `test_game_report.py`
9/9 passed; `test_game_content.py` 7/7 passed; `test_firebase_game_sharing.py` 1 passed / 15
skipped because the demo Auth+Firestore+Storage emulators are not running; the game-sharing UI
suite passed 1/1; JavaScript/Python syntax and `git diff --check` passed. No production or live
browser data was accessed.

Two A08 edge cases need correction before acceptance:

1. **Empty room becomes a `no_records` report row.** The aggregation creates a game entry for every
   `gameRooms` document before checking whether any participant belongs to the active class roster.
   A synthetic room with `participants: {}` produces a visible row with `record_kind: "no_records"`,
   `sources: []`, and `joined_count: 0`. That conflicts with the requirement to list only games with
   real records and with the report's own claim that `no_records` is not a row. Skip a room as a
   participation source when it has no active-roster participants, and ensure such an otherwise
   empty game does not appear. Add a regression test.
2. **Previous-class report can render after switching classes.** The report request counter only
   advances when `refreshGameReport()` starts. The class selector first awaits status and usage
   requests before starting the new report request, so a pending old-class report can finish during
   that gap and render while the selector already names the new class. Compare the captured class
   with the current class before both success and error rendering, and invalidate the pending report
   immediately on class change (or equivalent). Add a deterministic delayed-response regression
   test.

Per `AGENTS.md`, this review did not modify product source. Re-review A08 after both fixes and their
tests pass; do not advance to A09 yet. See the independent-review entry in `.mece/SYNTHESIS.md`.

### Review fixes applied

Both review findings were corrected within the A08 scope; no other cell or product behavior was
touched.

1. **Empty room no longer creates a row** (`cloud/game_service.py`). The participation loop now
   `continue`s when the room has no active-roster participant, before `game_entry(game_id)` is
   called. A game with an otherwise empty room still appears if it has a self-report activity log or
   finished question results, and those sections render normally with `participation: null`.
   Regression: `test_empty_rooms_do_not_create_rows_but_other_records_remain` (plus the updated
   `test_only_games_with_records_appear`) covers `participants: {}` and inactive/unknown-only
   participants (excluded), and an empty room with a real activity log (kept, `record_kind:
   "activity_log"`, `sources: ["activity_log"]`, `participation: null`).
2. **Class switch invalidates the pending report immediately** (`cloud/site/cloud-games.js`). The
   class-change handler now increments the report request id and clears the card to a neutral
   message before `refreshStatus()` runs. `refreshGameReport()` captures the requested class and
   renders success **or** error only when both the request id and the captured class id still match
   the current selection; the no-class branch also invalidates the id. Regression: the UI harness
   defers class A's status → report, resolves A's report after switching to B but before B's status
   resolves, asserts A never renders, then completes B and asserts B renders; it also asserts
   deselecting the class clears the previous result.

Re-verification after the fixes: `test_game_report.py` **10 passed**; `test_game_content.py`
**7 passed**; `test_firebase_game_sharing.py` **16 run, 1 passed / 15 skipped** because the demo
Auth+Firestore+Storage emulators are not running; `node --test tests/test_firebase_game_sharing_ui.js`
**1 passed / 0 failed**; `node --check` on `cloud-games.js` and the UI test passed; Python AST parse
of `game_service.py` and `game_routes.py` passed; `git diff --check` clean (line-ending notices
only).

Second independent review: **A08 accepted**. The empty-room and class-switch regressions were
inspected in code and exercised by their new synthetic tests. The suite results above were rerun by
Codex. No live cloud/Firebase, production account, or real browser session was used. A09 is
unblocked for its own scoped implementation task.

## Unresolved items

- **On-premise local console not aligned.** `교사용_프로그램/game-hub.html` / `game-hub.js` is a
  separate local surface with its own class/status model. A08 targets the online cloud console only;
  aligning the local console (or sharing an adapter) is a follow-up needing its own approved scope.
- **Games without trustworthy data.** Non-question games (e.g. `alley8`, `donut`, `pico`) currently
  have only participation and/or self-report records in the cloud data model, so they can never
  reach `verified_results`. Adding trustworthy results for them would require a new game event
  contract, which this cell forbids.
- **Reflection linkage deferred.** Reflection assignments cannot be linked to games without a
  stable identifier; a future cell would need to persist one.
- **Performance not load-tested.** The report streams `gameRooms`, `gameActivityLogs`,
  `gameContentSessions`, `gameContentProgress`, and `gameContentAttempts` scoped by `class_id`.
  Correctness is verified; no large-class performance test was run.
- **Verification is synthetic.** In-memory `MockFirestore` and a `vm` DOM harness were used; no live
  cloud/Firebase, production data, real account, or browser session was exercised.
- **Pre-existing unrelated failure.** `node --test tests/test_cloud_games_runtime.js` fails because
  an earlier uncommitted cell changed `cloud/games_runtime.js` `rewriteHtml` to a 5-argument
  signature while that test still calls it with 4 arguments. This is **not** an A08 change and was
  left untouched.
- Work remains uncommitted on branch `codex/integrate-remote-main-20261019`.
