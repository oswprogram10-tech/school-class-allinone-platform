# A04-FLOW-RESUME-20261025 — implementation report

Date: 2026-10-25
Cell: `A04-FLOW-RESUME-20261025`
Result: **완료** for resumable/idempotent lesson-flow execution and approved
game launch on the cloud path; the local room-launch path is intentionally
**차단됨** because no safe local room/launch contract exists. Not committed or
deployed.

## 1. Scope delivered

- Lesson-flow runs persist per-step state and a run snapshot, so a completed
  step returns its stored result instead of executing twice.
- An interrupted `running` run can be resumed; a stale/in-progress run is
  detected and reported rather than silently restarted.
- Only failed/pending steps are re-run; completed steps are not repeated.
- An approved, installed, runnable cloud game can be launched through the
  existing `GameService.start_game` path before reflection assignment.
- An unapproved/unsupported game is reported as blocked and is never shown as
  executed.
- Concurrent duplicate execution is rejected.

## 2. Local backend

Files: `서버/essay_stage2.py`, `서버/essay_api.py`, `학생용_프로그램/essay-stage2.js`.

- Additive `context_json TEXT NOT NULL DEFAULT '{}'` on `lesson_flow_runs`, with
  an idempotent migration entry so an existing DB is upgraded in place; no
  schema version bump.
- Helpers for step keys, stored step results, stale-run detection, and
  in-progress detection.
- `run_lesson_flow` rewritten to persist each step result and the run context.
- `resume_lesson_flow` resumes inside a single `BEGIN IMMEDIATE` transaction so
  two devices cannot both resume and execute the same step.
- The local `launch_room` action returns an explicit blocked result. No local
  room artifact, fake session, or execution claim is created, because the local
  server has no approved room/launch contract equivalent to the cloud one.

## 3. Cloud backend

Files: `cloud/learning_extensions.py`, `cloud/game_service.py` (read-only reuse),
`cloud/site/cloud-learning-ui.js`.

- Run snapshot and per-step persistence on the existing run document.
- A game step calls the existing `GameService.start_game` approval/install/room
  gates; it does not invent a room API.
- The room/launch record is persisted before the reflection assignment is
  created.
- Stale and in-progress detection, plus a transactional
  `lesson-flow-resume` action that refuses a concurrent duplicate.
- A game step that cannot be launched is stored as `blocked`, with the reason,
  and is never rendered as executed.
- UI calls `lesson-flow-resume` after a run reports a resumable state.

## 4. Verification

- `python -B -m unittest discover -s tests -p test_essay_stage2.py`:
  **27 OK**
  - completed step replay returns the stored result;
  - only failed steps are re-run;
  - interrupted `running` resume;
  - concurrent duplicate resume rejected;
  - local launch reports blocked without artifacts.
- `python -B -m unittest discover -s tests -p test_firebase_learning_extensions.py`:
  **54 OK**, including
  `test_a04_lesson_flow_save_replay_and_source_isolation` and
  `test_a04_lesson_flow_resume_launch_and_concurrency_guards`.
- Cloud UI stub checks in the same suite / `test_firebase_cloud_ui.js` pass.
- `python -B -m py_compile` on the touched backend modules: passed.
- `node --check` on the touched flow UI script: passed.

## 5. Blocked / limits

- **Local `launch_room` remains blocked.** There is no local room/launch
  contract, so reporting a real execution would be false. This is recorded as a
  deliberate block, not a missing implementation to fake.
- Cloud launch is verified with mocks/stubs only; no live Cloud Run game, room,
  or browser session was started.
- A run snapshot stores the flow as submitted; live edits to a template do not
  retroactively change an in-flight run.
- No production data, real account, package install, commit, push, or deploy.
