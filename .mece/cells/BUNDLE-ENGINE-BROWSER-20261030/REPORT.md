# Bundled game browser verification — phase 2

Date: 2026-10-30
Scope: five bundled games, real teacher/student browser UI on loopback, synthetic identities only.

## Outcome

The complete five-engine run recorded **83/83 checks across all five games**, with zero failing checks and zero recorded runtime gaps. The checks covered class-scoped entry, real game input, teacher-visible state, reconnect/rejoin, stop behavior, old-code denial after stop where applicable, role/class boundaries, and teacher/student return navigation.

The authoritative result is the run from `2026-10-29T22:30:14.970Z` to `2026-10-29T22:32:23.076Z`. Its stored `environment` field says `local loopback headless Chrome`, which is the harness's old default label; the runner uses windowed Chrome by default (`THINKGROW_HEADLESS=0`) because Alley8 needs Pointer Lock. The run itself and all 83 checks are unchanged; only that metadata label is misleading.

| Game | Result | Transport and actual play | Reconnect / return / stop evidence |
|---|---:|---|---|
| Alley8 | 17/17 | Teacher/student WebSocket; WASD/Shift moved the player through the tutorial corridor and teacher progress advanced to stage 1. | Reload/rejoin restored stage 1; teacher stop ended the student session; old room code was denied; both return links navigated to their hubs. |
| Donut | 14/14 | HTTP + SSE; pointer movement moved the hole, a correct prop was swallowed, and the teacher leaderboard reflected one correct answer. | Student browser reload rejoined the same SSE room without a duplicate roster row; teacher end reached the result overlay; teacher and student return links navigated successfully. |
| Pico | 20/20 | WebSocket; teacher start/pause/resume/end, ArrowRight/KeyD movement, switch/door coordination, and stage clear with teacher record. | Student reload/rejoin returned to the same waiting group with one roster row; stop informed the student and the old code was rejected; teacher/student return links navigated successfully. |
| Edu-Runner 3D | 14/14 | Socket.IO; real arrow input changed lanes, a real O/X gate was answered, and teacher progress updated. | A loopback-only offline/online interruption reconnected the Socket.IO student to the same room; teacher stop ended the run; both return links navigated successfully. |
| EduWorld 3D | 18/18 | HTTP + SSE; teacher saved/published a synthetic lesson, started and paired a run, student movement changed server actor state, teacher monitor/freeze/end updated. | Student page reload restored the live class-room connection before the run; class B access was denied; teacher/student return links navigated successfully. |

Reconnect assertions intentionally test the behavior each game exposes: Alley8 verifies active-session stage restoration; Donut and Pico verify room rejoin/roster continuity; Edu-Runner verifies transport recovery with its reconnect token; EduWorld verifies room connection restoration. They do not claim full gameplay-progress restoration after a device or process restart for every game.

## Code changes in this cell

These changes are present in the branch (commit `9d21b364`, not part of the uncommitted evidence delta):

- `cloud/games_runtime.js`: release the class/game engine slot on child-process exit, even if that room is never requested again. Keep private/API/HTML responses `no-store`; preserve the upstream immutable cache header only for EduWorld GET requests to `.glb` assets when the child explicitly returns the exact public immutable policy.
- `교사용_프로그램/alley8/server.js` and `학생용_프로그램/alley8/js/game.js`: retain running room progress across the verified student reconnect and reject joining a teacher-stopped room using its old code.
- `교사용_프로그램/pico/server.js`, `교사용_프로그램/pico/dashboard.html`, `학생용_프로그램/pico/index.html`: teacher pause/resume/end, server-side elapsed-time accounting, closed-room rejoin denial, and a traversable two-cell obstacle route verified with real keyboard movement.
- `tests/run_bundled_engines_phase2.js`: full five-engine browser flows, including reconnect and actual teacher/student return navigation.
- `tests/game_execution_phase2_harness.js`: shared dependency-free Chrome/CDP test support.

## Re-run stability

Two later reruns attempted only to correct the metadata label and to tighten focus handling; neither is counted as pass evidence.

- `2026-10-30T02:10:03.400Z`–`02:14:39.825Z`: EduWorld failed at `real movement input changes the student actor state` with `before={x:0,z:0,online:true}` and `after={x:0,z:0,online:true}`. Preserved as `bundle-engines-rerun-failure-20261030.json` / `.md`.
- `2026-10-30T02:15:40.713Z`–`02:20:20.458Z`: after adding CDP focus emulation and a visibility assertion, the same EduWorld check failed earlier because the post-movement actor lookup returned `null`. Preserved as `bundle-engines-rerun-failure2-20261030.json` / `.md`.

The cause was not conclusively isolated. Possible contributors are window focus/visibility and an API/engine state race during the windowed run. The 83/83 artifact is a real completed run, but repeat-run stability is not proven. No assertion was deleted or skipped to obtain the 83/83 result; the later failures are retained rather than overwritten.

## Verification evidence

- `node tests/run_bundled_engines_phase2.js` — the recorded complete run passed 83/83; no gaps. Two later reruns failed as described above.
- `node --test tests/test_pico_phase2.js` — 1/1 passed.
- `node tests/test_alley8_reconnect_phase2.js` — passed in the earlier targeted run; the recorded five-game run also exercised Alley8 reconnect and old-code denial.
- Result files: `.mece/runs/game-execution-phase2-20261030/bundle-engines-result.json` and `.md`.
- Failure reruns: `.mece/runs/game-execution-phase2-20261030/bundle-engines-rerun-failure-20261030.*` and `bundle-engines-rerun-failure2-20261030.*`.
- Screenshots are under `.mece/runs/game-execution-phase2-20261030/screens/`. Some were overwritten by the later reruns, so they illustrate states rather than serve as per-run proof; the JSON/Markdown result files above are authoritative.

All browser traffic was confined to `127.0.0.1`. No production account, real classroom, Firebase/Cloud call, uploaded teacher package, deployment, or push was used.
