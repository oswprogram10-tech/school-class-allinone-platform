# Cell A — Bundled engine five-game browser play (2026-10-30)

## Goal

Replace the Playwright-only partial engine smoke test with a Chrome/CDP harness
that exercises real teacher and student browser sessions for `alley8`, `donut`,
`pico`, `edu-runner-3d`, and `eduworld-3d` through the real gateway.

## Owned files

- `tests/run_bundled_engines_phase2.js` (new)
- `tests/game_execution_phase2_harness.js` (new, shared read-only helper)
- `cloud/games_runtime.js` only for defects proven by the cell tests
- `.mece/cells/BUNDLE-ENGINE-BROWSER-20261030/**`
- `.mece/runs/game-execution-phase2-20261030/bundle-*`

Do not edit `tests/run_cloud_engines_browser.js`, EduWorld source, server-game
source, scripts, or `.mece/SYNTHESIS.md`.

## Required result

Per-engine row covering: start, teacher entry, student entry, one real UI
interaction, state change, teacher reflection, HTTP/WS/SSE/Socket.IO, reconnect,
stop, return, and authorization boundaries. A render-only page or a direct API
call is not a pass. Report each engine separately; never total a partial result
as five-engine success.
