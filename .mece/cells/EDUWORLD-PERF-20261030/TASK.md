# Cell B — EduWorld assets, first-load performance, engine capacity (2026-10-30)

## Goal

Measure the current EduWorld asset/build inputs and browser first-load metrics
without deleting or renaming assets, then measure the gateway's documented
4-engine cap, fifth-entry rejection, slot recovery, reuse, and class isolation.

## Owned files

- `tests/run_eduworld_perf_phase2.js` (new)
- `tests/run_engine_capacity_phase2.js` (new)
- `experiments/eduworld-3d-prototype/src/assets.js`,
  `integration/registry.js`, or `src/view.js` only if a measured bottleneck
  proves a minimal lazy-load/metric fix is required
- `.mece/cells/EDUWORLD-PERF-20261030/**`
- `.mece/runs/game-execution-phase2-20261030/eduworld-*` and `capacity-*`

Do not edit `cloud/games_runtime.js` (request Cell A), server-game files,
`scripts/firebase_*`, or `.mece/SYNTHESIS.md`.

## Required result

- Asset counts/bytes by extension and catalog category; exact Firebase
  prepare/deploy inclusion; build-input vs image size separated.
- Cold and warm first-load samples (>=3 each) with median/p95, explicit cache
  and loopback limitations; failed requests and transfer sizes.
- 5 concurrent engine entries against the default cap, documented rejection,
  stop/recovery, same-type and different-type reuse, and class/snapshot
  isolation.
- Recommendation grounded only in measured local values; mark container image,
  physical GPU, school network, and real-device numbers unmeasured.
