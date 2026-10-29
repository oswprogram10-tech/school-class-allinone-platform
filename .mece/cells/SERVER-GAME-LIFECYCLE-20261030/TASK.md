# Cell C — Approved server-game synthetic package lifecycle (2026-10-30)

## Goal

Connect one synthetic server-game package through submit, static validation,
separate-reviewer approval, mock build/digest binding, ticket exchange, teacher
and student browser play, stop, and revocation. Keep mock build/run labelled
`mock`. Prove or explicitly block real isolated execution.

## Owned files

- `tests/test_server_game_lifecycle_phase2.py` (new)
- `tests/run_server_game_lifecycle_browser.js` (new)
- `cloud/server_game_service.py`, `cloud/server_game_gateway.js`,
  `cloud/server_game_build.py`, `cloud/server_game_package.py` only for a
  defect proven by the new tests and after recording the existing diff
- `.mece/cells/SERVER-GAME-LIFECYCLE-20261030/**`
- `.mece/runs/game-execution-phase2-20261030/server-game-*`

Do not edit bundled-engine/EduWorld files, scripts, or `.mece/SYNTHESIS.md`.

## Required result

Status table: submit, validation, reviewer separation, mock build, digest
binding, ticket exchange, browser HTTP/WS play, stop/revocation, negative
boundaries, and real-isolated-runtime (blocked/unverified unless proven).
Never enable `THINKGROW_SERVER_GAMES_ENABLED`, call Cloud Build/Run, or execute
uploaded code outside a proven isolated runtime.
