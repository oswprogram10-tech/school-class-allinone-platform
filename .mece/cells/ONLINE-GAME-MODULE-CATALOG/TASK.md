# Teacher game catalog and QR launch

Implement the missing online teacher workflow using existing game APIs: browse/install approved static catalog modules, view only the teacher own installs, start/stop/release class rooms and issue QR links; a student must first have a personal-QR-authenticated session to join. Preserve current teacher-only control-room gates, anonymous voting separation, student login QR flow, built-in static games, and bundled-engine ticket flow.

## Read scope
AGENTS.md, .mece/WAVE.md, this task, this cell input, README.md, cloud/site/cloud-games.html, cloud/site/cloud-games.js, cloud/site/game-entry.html, cloud/site/game-entry.js, cloud/game_service.py, cloud/api_server.py, tests/test_firebase_stage5.py, tests/run_firebase_preview.js.

## Edit scope only
cloud/site/cloud-games.html, cloud/site/cloud-games.js, cloud/site/game-entry.html, cloud/site/game-entry.js, cloud/game_service.py, tests/test_firebase_stage5.py, tests/run_firebase_preview.js, and this cell REPORT.md.
Preserve all preexisting dirty changes; do not reformat whole files.

## Requirements
1. Teacher-only page remains unavailable to guests and students.
2. Show approved catalog metadata from GET /api/games/catalog; install only with POST /api/games/install and catalog_id. Disable entries not installable or requiring operator approval.
3. Do not add ZIP/file upload, arbitrary code, remote executables, or trust/signature bypass. Keep server validation authoritative.
4. Refresh GET /api/games/status after install and show only the signed-in teacher modules, with version/status. Any uninstall button must pass keep_data:true; no deletion UI. Show rollback only when backend confirms a prior version.
5. Installed static games must support teacher room controls and QR/link data in URL fragment only; never expose credentials, one-time tokens, or student IDs in URLs/QRs.
6. Student room QR flow requires an authenticated student session. For installed static games, redirect only to the matching server-provided /api/games/<id>/content/... participation path. Preserve built-in game and engine behavior.
7. Add mocked regression coverage for guest hiding, catalog install, teacher-owned installs, room QR, student-session gate, installed-module participation path, and built-in/engine regressions.
8. Write the required report listing changes, added tests (not run), and remaining risks. Do not claim tests passed.

## Boundaries
OpenCode must not run shell/tool commands. No live cloud, deployment, real student data, migration/deletion, branch, commit, or push. If another file is required, stop and report it; do not widen scope.
