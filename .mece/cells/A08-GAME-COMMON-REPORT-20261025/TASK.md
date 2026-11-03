# A08-GAME-COMMON-REPORT-20261025

## Goal

Implement only A08: a cross-game common learning report for teachers, shown inside an existing
teacher surface. The report organizes each game's **real** records (participation vs learning
results) with explicit provenance, and never fabricates a result, sum, rank, or grade.

A09 (in-class help-request queue) is out of scope.

## Approved file scope

- `cloud/game_service.py` (new `get_class_game_report` + report helpers; additive `roster` kwarg
  on `_verify_class_access`)
- `cloud/game_routes.py` (new `GET /api/games/report`)
- `cloud/site/cloud-games.html`, `cloud/site/cloud-games.js`, `cloud/site/cloud-games.css`
  (new `게임별 공통 학습 리포트` card in the existing `수업 운영` panel)
- Related synthetic tests: `tests/test_game_report.py` (new),
  `tests/test_firebase_game_sharing_ui.js` (report scenario)
- `.mece/WAVE.md`, `.mece/SYNTHESIS.md`, and this cell's records
- No other product files; no A01/A02/A06 behavior changes

## UI location decision

The report is placed in the **online teacher game console**
(`cloud/site/cloud-games.html` + `cloud-games.js`, the `수업 운영` panel), not the
learning-analysis screen. Reasons:

- The task names `cloud/site/cloud-games*.js` explicitly.
- The console already owns class selection and the per-class teacher permission, so the report
  reuses that scope without adding a new surface or menu.
- A06 just extended the learning-analysis screen; game records belong next to the game console.

The on-premise local console (`교사용_프로그램/game-hub.*`) is a separate surface and was
deliberately not modified. Aligning it is listed as a follow-up in the report.

## Data-grounding rules (must hold)

- Only **real, stably stored** records are read; no new event collection, no game-engine edit, no
  DB schema change, no migration.
- Record kinds and trust levels stay separate:
  - `gameRooms` participants = participation / connection record only (not a play or result claim).
  - `gameActivityLogs` = student self-report (includes device-reported minigame scores,
    `official_grade: False`) → never a verified result.
  - `gameContentSessions` + `gameContentProgress` + `gameContentAttempts` = server-graded
    question-game results, included only for sessions the teacher already finished
    (`status ∈ {completed, stopped, ended}`).
- A game appears only if it has at least one real record for the selected class.
- Never sum, rank, or grade across games; never link a game score to official grades or class
  economy; never infer a learning level from score/time/repeat count.
- Show a first attempt / latest attempt / repeat count only when the original record carries it.
  When only the cumulative `attempts` count exists, do not fabricate a first result.
- Do **not** link reflection assignments to games by title/time/student-name similarity: no stable
  game identifier exists on reflection assignments, so this linkage is omitted and documented.

## Approved output (per game)

`game_id`, `title`, `subject`, `participation`, `content_results`, `activity`, `notes`,
`sources`, `record_kind`.

`record_kind` priority: `verified_results` > `activity_log` > `participation` > `no_records`.

Report envelope: `class_id`, `generated_at`, `games`, `scope_note`.

## Permission / flow constraints

- Keep the existing class selection and teacher permission checks.
- Report requires teacher role + `action="read"` + `roster=True`; only active students of the
  selected class are included; foreign/inactive participants are excluded.
- Student detail only within the existing roster permission; no cross-student ranking and no
  student-public data.

## UI requirements

- Add the card to the existing console panel; do not add a top-level menu.
- Show loading, fetch-error, and legitimate empty states **distinctly**; never render an error as
  a 0-count or non-participation result.
- Label every value with its provenance and trust level.

## Limits

- No DB schema migration, production data access/change, external service calls, package installs,
  deploy, push, commit, or merge.
- Verification uses synthetic tests only; run only the tests related to the changed scope.
