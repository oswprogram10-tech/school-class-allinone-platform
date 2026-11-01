# EduWorld perf harness iterations — 2026-10-30

This note records the harness failures and controls that led to the final green run. It is not a substitute for the raw trace. The failed attempt's generated JSON was later overwritten by a successful run, so the values below are transcribed from the console output that was read while the attempt was running. Only the final run's raw JSON (`eduworld-perf-result.json`) is presented as raw evidence.

## Attempt 1 — four GLBs with three resident SwiftShader pages

Setup: teacher studio open, the warm student room open, the second seed student room open, then the synthetic four-GLB lesson started through the teacher API.

Observed console data at timeout:

- Wait result: `timeout waiting for eduworld room ready and first 3D frame` after the 45 s readiness wait.
- Room document: `room.html?class=synthetic-class-a`, 1 view, canvas 1280x800.
- Metrics: `rendererFirstFrameMs` 13,711.4, `pageFirstFrameMs` 15,357.3, `fps` 1.92, `loadedGlbModels` 0, `pendingGlbModels` 0, `failedGlbModels` 4, `glbLoadedBytes` 0.
- Trace: 26 requests before screen, 4,282,823 bytes before screen, 0 cache hits, GLB count 4, GLB finished 0.
- One failed GLB request was reported: `net::ERR_INCOMPLETE_CHUNKED_ENCODING` for `assets/library/educational-props/ew3d-prop-edu-pollination-003-v1.glb` (`canceled: false`).
- Catalog: HTTP 200, 390.1 ms, 3,253,805 bytes.
- No cold or warm sample was recorded.

All four GLBs subsequently failed to build, and the page did not satisfy the room-ready condition. The attempt was stopped. A direct Node HTTP probe through the same gateway path later returned all four GLBs with status 200 and exact byte counts (499,644 / 344,876 / 199,520 / 110,656), so the failure was transient in the browser/load path, not a wrong route or missing file.

## Change

The roster is fixed at run start, so the two seed students only need to join before `start`. The harness now registers both, starts the run through the real teacher API, then closes the seed students and the teacher studio before opening the measured browser. The run is not tied to a teacher studio stream, and the teacher setup load is recorded separately. This leaves only the measured SwiftShader scene resident and removes local CPU contention between multiple 3D pages.

## Attempt 2 — 1 cold / 1 warm debug

- Completed both samples.
- Cold: usable screen 2,444.5 ms, first 3D frame 782.9 ms, 4/4 GLBs, 0 failed, 1,156,854 GLB bytes, 0 cache hits.
- Warm: usable screen 1,104.3 ms, first 3D frame 1,097.5 ms, 4/4 GLBs, 0 failed, 0 GLB bytes, 4 cache hits.
- Result files were replaced by the final 3+3 run.

## Attempt 3 — final 3 cold / 3 warm

Completed without error; see `eduworld-perf-result.json` / `.md`. Every sample finished 4/4 GLBs with 0 failed requests; warm reloads served all four GLBs from cache.

The `View settlement` paragraph in `eduworld-perf-result.md` was inserted from the final raw JSON after the run. The generator was extended to emit the same section on future runs after that artifact was written, so the stored raw JSON remains the authoritative source for those values. No measurement was re-run to regenerate the Markdown.
