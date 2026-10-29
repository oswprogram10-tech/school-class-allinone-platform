# EduWorld asset, first-load, and engine-capacity report — phase 2

Date: 2026-10-30

## Outcome

- Read-only asset inventory and Firebase source-selection measurement completed.
- An earlier complete successful loopback run collected 3 cold and 3 warm first-screen samples. Its original raw JSON was overwritten by later unsuccessful diagnostic retries; a transparent summary reconstructed from the full terminal output is preserved at `.mece/runs/game-execution-phase2-20261030/eduworld-perf-prior-success-summary.json` and `.md`. The latest failed diagnostic is also preserved separately. This is an evidence-quality limitation: the successful run's raw per-request Chrome trace is not available in the workspace.
- The direct EduWorld cache check passed 3/3 after the gateway cache fix.
- Engine-capacity and slot-recovery checks passed 15/15.
- No asset was deleted, renamed, or removed from the catalog. No cloud/container build was run.

## Asset inventory and selected build inputs

| Scope | Files | Bytes | Notes |
|---|---:|---:|---|
| EduWorld asset directory | 24,679 | 3,393,700,349 | Read-only scan |
| GLB files in source directory | 6,070 | 1,975,664,804 | Catalog contains 6,031 entries; none reference missing files |
| PNG previews | 11,030 | 468,069,589 | Source inventory |
| Firebase source selection filtered to EduWorld prototype | 6,108 | 1,980,166,809 | Measured through `scripts/firebase_deploy.build_source_files()` |
| GLBs in Firebase selection | 6,070 | 1,975,664,804 | Assets are included by the current selection path |
| Catalog in Firebase selection | 1 | 3,252,661 | Runtime files: 37 / 1,249,344 bytes |
| Cloud container image | — | Unmeasured | Docker/Cloud Build/Run were not started |

The source directory is about 3.39 GB and Firebase's selected EduWorld input is about 1.98 GB. Neither value is a container image size.

## First-screen samples (summary from the prior complete run)

| Metric | Cold, n=3 median / p95 | Warm, n=3 median / p95 |
|---|---:|---:|
| Usable first screen | 2,623.4 / 5,988.4 ms | 3,663.0 / 3,798.2 ms |
| First 3D frame | 2,583.8 / 5,705.5 ms | 2,920.9 / 3,228.0 ms |
| Transfer before screen | 4,218,304 / 4,218,351 bytes | 4,218,312 / 4,218,362 bytes |
| Failed requests | 0 | 0 |
| GLB requests in sampled lesson | 0 | 0 |
| Browser cache hits in sampled lesson | 0 | 0 |

All six first-screen samples loaded no GLB, so they do not measure model-download/decode latency. With only three observations per group, p95 is highly sensitive to one run. Chrome used SwiftShader; these figures do not represent a physical GPU/tablet, school network, CDN, or TLS path.

## GLB cache recheck

`node tests/run_eduworld_cache_phase2.js` passed 3/3. A real bundled EduWorld static asset served through the synthetic gateway returned `public, max-age=31536000, immutable` on both requests. Teacher HTML continued to return `no-store`. The measured warm page reloads had no cache hits because that synthetic lesson fetched no GLBs and the remaining private responses stay uncached.

## Engine capacity

`node tests/run_engine_capacity_phase2.js` passed 15/15 with four real local child processes:

- The documented default cap is four concurrent engine processes in this instance.
- A fifth distinct room received HTTP 429 `GAME_RUNTIME_CAPACITY`; no hidden queue was created.
- Same-game/same-class entry reused its process.
- A crashed child released its slot without requesting the same room again, and a different class could claim the recovered slot.
- Cross-class cookie access and foreign-class EduWorld checkpoint restore were rejected; matching scope was accepted.

This proves the local synthetic behavior of the configured four-slot cap. It does not establish a production-safe number of simultaneous classes because cloud CPU/memory, deployment scaling, network, and user load were not measured.

## Diagnostic reruns and limits

Two later attempts to refresh the measurements failed before producing a complete sample set: one timed out waiting for an assigned first 3D frame; a subsequent run timed out while the student entry remained on the teacher-not-open notice. Their latest diagnostic JSON/Markdown are retained as `eduworld-perf-rerun-diagnostic-20261030.*`. The earlier successful 3+3 summary remains the performance evidence, but raw Chrome request traces were overwritten by those later attempts and could not be restored. The successful run also previously needed a manual interrupt after its output had been written; the revised cleanup was not verified on a new complete measurement run.

Cloud container size/cold start, physical device/GPU, school Wi-Fi/CDN/TLS, large-model cache download, and cloud concurrency remain unmeasured. No image was downloaded or built and no cloud service/configuration was touched.
