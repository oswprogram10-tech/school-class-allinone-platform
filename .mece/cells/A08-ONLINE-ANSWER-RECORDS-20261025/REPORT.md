# A08 online answer-record follow-up

Status: online source changes implemented. Static syntax and whitespace checks only; behavior tests
were not run in this turn. No deployment or production access.

## Scope and decision

Only online A04/A08 behavior was considered. The A04 cloud route already uses the existing
teacher-owned room lifecycle and had synthetic coverage in the earlier A04 cell. No source defect
was identified for that path, so no A04 code was changed. A live Cloud Run launch remains unverified.

The actionable A08 gap was that two online fixed-question mini-games wrote only device-reported
scores. Fraction Blitz and Word Match now submit each resolved answer through the existing
authenticated, ordered online mini-game endpoint. The backend compares the submitted value against
its server-owned answer contract and stores only the question id, correctness, contract/source
markers, and non-grade marker. It does not store the answer value in the answer event or its
idempotency digest, which is derived from the server verdict instead of the finite-choice value.

## Changes

- `cloud/minigame_service.py`
  - Added fixed server answer contracts for Fraction Blitz question ids 0–5 and Word Match pair ids
    1–4.
  - Added `answer` events to the existing ordered submission path. Unsupported question ids and
    malformed values are rejected; retries are idempotent and return the stored server verdict.
  - Rejects raw `lastAnswer` fields from online score details. All other score reports remain marked
    `student_device_report` and `official_grade: false`.
- `cloud/site/game-sdk-cloud.js`
  - Added `submitAnswer()` using the existing authenticated queue; the UI distinguishes server
    answer checking from student-device score reporting.
- `게임_서버/games/fraction_blitz/index.html`, `word_match/index.html`
  - Online builds send answer details; local builds keep their prior SDK path.
  - Word Match now requires one term card and one definition card for an online match, so a
    same-type pair cannot receive a matching answer verdict.
- `cloud/game_service.py`, `cloud/site/cloud-games.js`
  - The teacher report exposes `server_checked_answers` with a distinct record kind when no
    server-graded content result exists.
  - The UI states that the server compares student-device submissions with the answer key and that
    this does not confirm the student personally solved the task. These practice signals are never
    presented as official grades or learning-level decisions.
- Related synthetic-test expectations were updated in `tests/test_firebase_stage5.py`,
  `tests/test_game_report.py`, and `tests/test_firebase_game_sharing_ui.js`.

## Trust limits

The server verifies the submitted answer against its key; it does not prove who supplied the answer
or that the student solved it independently. Those records are therefore labelled as checked
practice answers, separate from both server-graded content-game sessions and device-reported scores.
Alley8, Donut, Pico, and other games without a server-checkable question contract continue to show
participation and/or self-reported activity only. Reflection assignment linkage still requires a
stable game identifier.

## Checks and release state

- Python/JavaScript syntax checks and `git diff --check`: run after edits (results recorded in the
  completion message).
- Behavior tests: not run in this turn.
- No live Cloud Run/Firebase check, deployment, push, commit, merge, package installation, or
  production-data access.
