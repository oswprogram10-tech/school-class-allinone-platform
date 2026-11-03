# A08 online answer-record follow-up — 2026-10-25

## Goal

Resolve online-only A08 gaps found after the common game report review. Keep local game launch and
the on-premise game console outside the change.

## Authorized scope

- `cloud/minigame_service.py`: validate submitted answers for the two built-in question mini-games
  using server-owned answer contracts; keep device score fields explicitly self-reported.
- `cloud/site/game-sdk-cloud.js`: send answer events through the authenticated, ordered online queue.
- `게임_서버/games/fraction_blitz/index.html` and `word_match/index.html`: use answer events only
  when the online SDK provides them; preserve the local SDK path.
- `cloud/game_service.py`, `cloud/site/cloud-games.js`: show server-checked answer submissions as
  practice records, separately from finished server-graded content-game results and self-reported
  device scores.
- Related existing synthetic tests and `.mece` records.

## Limits

- A04 cloud launch was inspected: it already uses the room lifecycle and is covered by synthetic
  contract tests; no source defect requiring an online code change was found. No live Cloud Run
  launch was performed.
- Do not edit local `launch_room`, `교사용_프로그램/game-hub.*`, or other local-only paths.
- Do not call submitted answers official grades or evidence that a student personally solved a task.
- Other games without server-checkable question contracts remain participation/self-report only.
- No schema migration, production access, deployment, push, commit, merge, external call, or package
  installation.
