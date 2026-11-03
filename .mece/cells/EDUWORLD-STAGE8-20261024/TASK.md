# TASK: EduWorld stage 8 — Thinkgrow integration and release preparation

Human authorization: “8단계 해줘.”

## Scope

- Apply and review the prepared local gateway and online game-registration changes in this worktree only.
- Ensure existing EduWorld runtime files are included in both local packaging and the online build allowlist, with future `.glb` files under `experiments/eduworld-3d-prototype/assets/` discovered recursively on the next build.
- Keep app tests/data, local module-signature enforcement, production state, and the separate Thinkgrow worktree intact.
- Document regression coverage and rollback instructions; prepare unsigned local artifacts for review only.

## Completion checks

- Existing-game/Thinkgrow gateway and EduWorld synthetic teacher/student/class isolation checks pass.
- New nested GLB fixture is added to the build source list; non-runtime files remain excluded.
- The local module remains unsigned and is not installed. No online deployment, commit, push, or merge occurs.
- Record exact commands, results, limitations, and changed paths in `integration/STAGE8_REPORT.md` and `.mece/SYNTHESIS.md`.

## Workflow note

The repository instructions refer to `.mece/Run-Cell.ps1`, but that runner is absent from this worktree. The user directly authorized this stage, so Codex performs the scoped change and records its own review evidence here.


## Follow-up authorization (2026-10-24)

The user subsequently requested merging `codex/eduworld-stage4` into the ThinkGrow deployment checkout and ensuring EduWorld appears in the integrated game control room. That follow-up supersedes the original no-merge scope. Online push and deployment were not requested.
