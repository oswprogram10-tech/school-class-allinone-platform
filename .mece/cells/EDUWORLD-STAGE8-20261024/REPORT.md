# Report: EduWorld stage 8 — Thinkgrow integration

Status: **implemented in this worktree; local and synthetic verification passed. Production/release gates remain.**

## Result

- Applied both prepared Thinkgrow integration patches on `codex/eduworld-stage4`: online catalog/engine/Cloud Run/source allowlist registration and local gateway signed-identity support.
- Updated the online allowlist so each future regular `.glb` under `experiments/eduworld-3d-prototype/assets/` is recursively added on the next build. Non-GLB assets, symlinks, tests, and reports are excluded.
- Updated patch fixtures to accept already-integrated sources, added app gateway and future-GLB tests, and generated local review artifacts plus source inventory.
- Did not edit the other Thinkgrow checkout, install the unsigned module, access accounts/databases/secrets, contact Firebase, deploy, merge, commit, or push.

## Verification

- Thinkgrow gateway/hub: **21 passed**.
- Direct Thinkgrow EduWorld route and signed claim checks: **2 passed**.
- EduWorld online gateway fixture: **3 passed**.
- EduWorld stages 0–7 regression: **95 passed**.
- Local Python gateway with synthetic teacher + two students: **passed**.
- Firebase build source allowlist: **4 passed**, including nested future GLB inclusion and non-runtime exclusion.
- Package check: **82 classroom ZIP files**, **46 unsigned-module files**, **44 runtime files**; hashes, embedded references, server health, and unsigned-install rejection passed.
- Local build inventory: **176 total source files**, **44 EduWorld runtime files**, **12 GLBs**.
- `tests/test_cloud_games_runtime.js` could not start because `교사용_프로그램/pico/node_modules/ws` is absent. No dependencies were installed. Other real-gateway synthetic fixtures and direct route tests passed.

## Limitations and rollback

The repository's `.mece/Run-Cell.ps1` runner is absent in this worktree; work proceeded under the user's direct stage-8 request. Hardware, school network, real Thinkgrow accounts, locally signed installation, full app browser regression requiring `ws`, and Firebase service tests were not performed.

The app-only integration can be reversed using the two `git apply -R` commands in `experiments/eduworld-3d-prototype/integration/STAGE8_REPORT.md`. Do not reset the worktree; it contains prior EduWorld work.
