# EduWorld 3D stage 8 — Thinkgrow integration and release preparation

Status: **integration changes and local release artifacts prepared in `codex/eduworld-stage4`; not deployed, merged, or pushed.** Review date: 2026-10-24.

The separate `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration` checkout and live Firebase services were not modified. Thinkgrow assessment databases, accounts, credentials, and backups were not read or changed.

## Integrated paths

- Online catalog and entry allowlists register `eduworld-3d`; the Cloud Run gateway starts the bundled `experiments/eduworld-3d-prototype/server.cjs` per class. Existing `/engine-launch`, session authorization, role checks, class scope, and state checkpoint services remain the authority.
- EduWorld HTML is served without the legacy gateway script injection. The game's same-origin relative API paths and short-lived signed gateway claims bind each request to the game, instance, class, actor, role, method, and path.
- The local gateway sends that signed identity only after its existing Thinkgrow authorization. The child process uses HTTP on loopback behind the existing HTTPS parent; other game transports retain their prior behavior.
- The local module package remains unsigned. Thinkgrow's trusted signature check still rejects it until the normal signing step. No install or signature bypass was performed.
- `scripts/firebase_deploy.py` selects explicit EduWorld runtime files and recursively includes regular `.glb` files under `experiments/eduworld-3d-prototype/assets/`. It rejects symlinks and excludes unrelated reports, tests, maps, and local data. The Docker context exceptions also permit nested GLBs while retaining explicit runtime selection.
- `tools/package.py` creates standalone previews, classroom ZIP, unsigned local module ZIP, checksums, and stage reports. Newly added GLBs flow into these packages at the next package build.

## Open-source comparison

The proxy design was compared against actively maintained GitHub projects with clear licenses:

| Project | Relevant design and constraint | Decision |
| --- | --- | --- |
| [node-http-proxy](https://github.com/http-party/node-http-proxy) — MIT | General Node HTTP/WebSocket proxy; upstream repository showed 2026 activity. | Do not add a new dependency: Thinkgrow already has a gateway enforcing signed identity, class scope, and lifecycle checks. Preserve that existing path. |
| [http-proxy-middleware](https://github.com/chimurai/http-proxy-middleware) — MIT, v4.2.0 release | Connect/Express-style middleware; the project documents an IPv6 `localhost` connection issue (#705), and it adds a middleware dependency layer. | Not a fit for the current Node built-in HTTP and Python local gateway stack. No code copied. |
| [@fastify/http-proxy](https://github.com/fastify/fastify-http-proxy) — MIT | Requires Fastify 5 and documents partial WebSocket support, including forwarding only the first subprotocol. | Not compatible with the existing gateway stack or its authorization hooks. No code copied. |

No new runtime dependency was installed. The change extends Thinkgrow's existing local and cloud gateway conventions.

## Verification

| Check | Result |
| --- | --- |
| `git apply --check` for both prepared Thinkgrow patches, before applying them | Passed |
| `node --test tests/test_game_gateway.js tests/test_game_hub.js` | **21 passed**; existing gateway authorization, scope, and hub regressions |
| `node --test tests/test_cloud_eduworld_registration.js` | **2 passed**; actual Thinkgrow route registration, unchanged relative HTML, and signed class/actor/role/method/path claim |
| `node --test experiments/eduworld-3d-prototype/tests/gateway.test.cjs` | **3 passed**; future nested GLB discovery, idempotent registration fixture, synthetic online gateway with teacher and two students, class isolation, role denial, replay denial, and checkpoint restore |
| EduWorld Node regression command in `tests/README.md` | **95 passed, 0 failed**, including 30 synthetic students, 15 runners, and 360 movement requests; no physical devices or school Wi-Fi were involved |
| `python -B experiments/eduworld-3d-prototype/tests/local_gateway.test.py` | **Passed**; synthetic teacher and two students through the actual local Python relay and EduWorld child, class isolation, private goals, teacher-only control denial, lesson publish/start, and server judgment |
| `python -B -m unittest discover -s tests -p test_firebase_build_source.py -v` | **4 passed**; current deployment source selection and a nested future GLB fixture; reports/tests/non-GLB files excluded |
| `python -B -m py_compile ...` for integration generators and `scripts/firebase_deploy.py` | Passed |
| `python experiments/eduworld-3d-prototype/tools/package.py` and `tools/check_release.py` using `outputs/stage8-2026-10-24` | Passed: checksums and embedded references verified; classroom ZIP has 82 files; unsigned module ZIP has 46 files; 44 runtime paths; local server health succeeded; unsigned module rejection succeeded |
| Local Thinkgrow build source inventory | **176 selected files**, including 44 EduWorld runtime files and all 12 current GLBs. Inventory is at `outputs/stage8-2026-10-24/Thinkgrow_Online_Source_Inventory_2026-10-24.json`; no cloud upload was started. |
| `node --test tests/test_cloud_games_runtime.js` | Not run to completion: the checkout lacks `교사용_프로그램/pico/node_modules/ws`. No package was installed. The independent EduWorld cloud gateway fixture above passed. |
| Physical device, school network, production Firebase, live login, signed local installation | Not performed |

The repo's `.mece/Run-Cell.ps1` runner is absent from this worktree; the user directly authorized the stage and the task/report record the scoped review and commands. The prepared artifacts are under `C:\Users\oswtv\Documents\Codex\2026-10-23\thinkgrow-game-development\outputs\stage8-2026-10-24\`.

## Rollback and remaining release gates

To remove only the Thinkgrow integration from this branch while preserving EduWorld work, reverse the applied patches in this order:

```powershell
git apply -R experiments/eduworld-3d-prototype/integration/thinkgrow-local-gateway.patch
git apply -R experiments/eduworld-3d-prototype/integration/thinkgrow-registration.patch
```

This rollback has not been executed. Do not use a whole-worktree reset because the branch contains unrelated EduWorld stage changes.

Before release, still perform the existing Thinkgrow app's full game catalog/teacher-room/student-entry regressions with its available `ws` dependency, the trusted local module signing/install flow, reviewer-approved preparation environment checks, full-data backup and restore rehearsal, and final patch review. Actual tablet/Chromebook and school-network checks remain a later field stage. No production deployment or irreversible action is part of this report.
