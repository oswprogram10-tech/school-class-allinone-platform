# A04-FLOW-RESUME-20261025

## Scope
Make lesson-flow execution resumable and idempotent per step, connect approved
runnable games to the existing room/launch path, reject unsupported games before
claiming execution, and recover interrupted `running` runs.

## Owned files
- `서버/essay_stage2.py`
- `cloud/learning_extensions.py`
- `cloud/game_service.py` (read-only inspection unless a safe room entry is added)
- `학생용_프로그램/essay-stage2.js`
- `cloud/site/learning-tools.js` / the active cloud flow UI file
- `tests/test_essay_stage2.py`
- `tests/test_firebase_learning_extensions.py`
- `tests/test_stage6_ui_assets.js`

## Rules
- Reuse cloud `GameService.start_game` and its approval/install gates; never
  invent a room API.
- A game step that cannot be run safely is reported as blocked and is never shown
  as executed.
- Stable per-step idempotency keys. Re-running a completed step returns its stored
  result. Concurrent duplicate execution must be prevented.
- Interrupted `running` runs can be resumed; only failed/pending steps run again.
- Existing learning-review and draft rules are preserved.
