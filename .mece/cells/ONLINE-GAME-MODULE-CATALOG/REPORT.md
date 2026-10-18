# Online game catalog and QR launch — review report

CELL=ONLINE-GAME-MODULE-CATALOG  
INPUT=.mece/cells/ONLINE-GAME-MODULE-CATALOG/INPUT.txt  
RESULT=COMPLETED_BY_CODEX_AFTER_OPENCODE_STALL

## Handoff

OpenCode produced no output, product changes, run log, or cell report during approximately nine minutes of execution. At the user's direction, the OpenCode runner was interrupted and Codex completed the bounded implementation. This report is Codex's record, not an OpenCode-authored report.

## Changes

- Added teacher-facing approved static catalog browsing and install by `catalog_id`; the UI does not add ZIP upload, arbitrary code, or executable runtimes.
- Added teacher-owned module status/version and backend-confirmed rollback display. No uninstall/data deletion control was added.
- Included built-in and installed static games in the teacher room dashboard with class selection, room controls, QR, and fragment-only join context. Bundled engine ticket POST flow remains in place.
- Expanded status data with built-in/module status, version, and verified rollback availability. Student participation now includes the active class and runtime type and excludes stale/uninstalled module rooms.
- Updated student QR entry to require the signed-in student's active participation record and use only the server-provided same-origin static-module content path. Built-in and bundled-engine flows remain supported.
- Fixed the legacy full-page game hub's release request to send the currently scoped class ID; the old client omitted it and server-side release failed.
- Updated online-scope and deployment notes to distinguish deployed pilot behavior from local-only unreleased changes.
- Existing access-control and user changes were preserved. No student or production data was changed.

## Verification actually run

- `python -B scripts/firebase_local.py test` — success on local `demo-think-grow`; 22 smoke checks passed, 1 Auth Emulator refresh-token revocation limitation unverified, 204 tests passed with 0 failures/errors/skips. `production_ready=false`.
- `node tests/run_firebase_preview.js` — passed with mocked APIs; includes teacher-only catalog install/status, built-in and installed module QR, student-session gate and server-provided module path, vote flow, and four isolated static games.
- `node tests/test_firebase_cloud_ui.js` — 13 scenarios passed (VM/mock only).
- `node --test tests/test_game_gateway.js` — 9 passed.
- `node --test tests/test_cloud_games_runtime.js` — 2 passed.
- `node --test tests/test_game_hub.js` — 11 passed, including class-ID release payload.
- `node tests/run_cloud_engines_browser.js` — passed for four bundled engines and WebSocket using synthetic identity/storage; no physical devices.
- `RUN_GAME_HUB_INTEGRATION=1 node tests/run_game_hub_browser.js` — 9 browser stages passed on locally owned synthetic services.
- `node --check` for edited JavaScript and Python AST parsing — passed; `git diff --check` — passed at the time of check.
- `python -B scripts/firebase_prepare.py` — generated 86 allowlisted Hosting files, `production_ready=false`.

## Remaining risks and release gates

- This source update is reflected on GitHub `main`; it has not been deployed to Firebase Hosting/Cloud Run.
- Firebase production inspection could not refresh the Firebase CLI login. Reauthentication is required before live inspection/deployment; no credentials should be pasted into chat.
- Docker CLI is not installed, so a local container image build was not verified.
- Physical phone/tablet, school Wi-Fi, 35-device use, 3-second login p95, production Auth revocation, actual paid OpenAI quality, and live game concurrency were not tested.
- Anonymous voting remains a bearer QR flow. Static assets can be downloaded from Hosting, while data/control authorization remains server-side.
- No Git commit/push, cloud deployment, resource creation, or live data changes were performed.
