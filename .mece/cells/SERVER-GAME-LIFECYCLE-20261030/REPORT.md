# Server-game lifecycle work — 2026-10-30

## Outcome

The server-game lifecycle is verified with synthetic data at both the in-memory service layer and the local gateway/browser layer. **Real execution of an uploaded package remains BLOCKED / unverified** because the required sandbox guarantees have not been proven together.

The local browser run used one isolated Chrome process with separate teacher and student tabs. The default restricted runner could not connect to Chrome's loopback DevTools endpoint (`EACCES 127.0.0.1`); the final test was run with approved loopback-only access. The test made no request outside `127.0.0.1`.

## Scope and safety

- One synthetic ZIP is constructed in the Python test; it is statically inspected and carried through the lifecycle, never executed.
- Persistence and build/deploy clients are in-memory mocks. Mock build/deploy status and artifact digest are labelled `MOCK_PASS`.
- `THINKGROW_SERVER_GAMES_ENABLED` stayed disabled (`0`). Lifecycle calls that require the feature gate use an instance-local synthetic test stub.
- Synthetic build-isolation configuration is test-only input used to reach the mock build path; it does not prove real isolation.
- The browser run used synthetic tickets, synthetic teacher/student sessions, a synthetic local HTTP/WS upstream, and disposable Chrome profile/tabs.
- No Cloud Build, Cloud Run, Firebase, Docker, production account, or uploaded package was used.
- Server-game production changes included in the branch (commit `9d21b364`) were preserved; this cell's uncommitted delta is evidence only.

## Verification

| Check | Result | Evidence |
| --- | --- | --- |
| Package static validation and quarantine | PASS | Synthetic package accepted; ZIP-slip, symlink, prohibited binary, secret, and expansion-cap cases rejected. |
| Independent reviewer and self-review denial | PASS | Author and outsider denied; configured synthetic reviewer accepted. |
| Build and digest binding | MOCK_PASS | In-memory mock build digest bound to approval; mismatch blocks ticket issue. |
| Mock deployment and installation | MOCK_PASS | Deployment handled by `MockCloudClient`; installation follows deployed state. |
| Teacher/student ticket lifecycle | PASS | Scoped issue, one-time exchange, authorize, reuse/expiry/wrong-scope/tamper rejection, room stop, and revocation. |
| Python targeted suite | PASS | `python -B tests/test_server_game_lifecycle_phase2.py` — 3 tests passed. |
| Browser-runner syntax | PASS | `node --check tests/run_server_game_lifecycle_browser.js`. |
| Browser HTTP/WS UI exercise | PASS | `node tests/run_server_game_lifecycle_browser.js` — 17 synthetic Chrome/CDP checks passed. |
| Real isolated package execution | BLOCKED / unverified | Non-root, read-only rootfs, no host mount, private network namespace, CPU/memory/PID limits, and teardown are not proven together. |

### Browser checks covered

- Teacher and student ticket exchanges create distinct scoped sessions.
- Role-specific game UI appears in a sandboxed iframe; the iframe cannot reach parent DOM or read the parent's HttpOnly auth cookie; ticket values do not appear in the iframe URL.
- A student UI action traverses gateway HTTP and updates the teacher UI over WebSocket.
- Parent cookies and browser `Authorization` do not reach the upstream; only the scoped synthetic gateway token and class context do.
- Teacher stop is visible to the student over WebSocket; a later student HTTP request is denied before reaching the upstream; the revoked WebSocket closes after gateway reauthorization.
- Teacher and student return links reach their respective synthetic console/hub pages.

## Files

- `tests/test_server_game_lifecycle_phase2.py` — synthetic in-memory service lifecycle and boundary tests.
- `tests/run_server_game_lifecycle_browser.js` — synthetic local HTTP/WS gateway exercise using the existing dependency-free CDP helper.
- `.mece/runs/game-execution-phase2-20261030/server-game-lifecycle-result.md` and `.json` — Python run evidence.
- `.mece/runs/game-execution-phase2-20261030/server-game-browser-result.md` and `.json` — 17 passing browser checks and transport isolation evidence.
- `.mece/runs/game-execution-phase2-20261030/screens/server-game-teacher-stopped.png` and `server-game-student-revoked.png` — synthetic UI screenshots.

## Remaining limitation

- The Python lifecycle artifact records `started_at: null` because the test does not stamp a start time; only the file timestamp and captured test output identify when it ran.
- The exercise proves the mock lifecycle, gateway contract, browser isolation properties, and stop/revocation behavior for synthetic sessions. It does **not** prove that arbitrary submitted packages can be executed safely. Keep production execution disabled until the complete local/container isolation envelope is implemented and proven.
