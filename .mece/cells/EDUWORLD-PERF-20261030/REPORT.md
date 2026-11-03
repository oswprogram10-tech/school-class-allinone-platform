# EduWorld asset, first-load, and engine-capacity report — phase 2

Date: 2026-10-30

Status: local synthetic scope complete. The real isolated server-game runtime remains blocked/unverified in the separate server-game cell.

## Outcome

- Read-only asset inventory and Firebase source-selection measurement completed.
- The final loopback run completed **3 cold and 3 warm** first-screen samples with a measured synthetic lesson containing four real catalog GLBs. Its full raw per-request Chrome trace is preserved in `.mece/runs/game-execution-phase2-20261030/eduworld-perf-result.json`; `.md` is the human-readable summary (started `2026-10-30T02:03:37.961Z`, finished `2026-10-30T02:05:57.138Z`).
- Every sample requested 4 GLBs, finished 4/4, and recorded **0 failed requests**. Each cold sample transferred about 1,156,855 bytes of GLB; warm reloads transferred 0 GLB bytes with 4/4 GLB cache hits per sample.
- The direct EduWorld cache check passed 3/3 after the gateway cache fix.
- Engine-capacity and slot-recovery checks passed 15/15.
- No asset was deleted, renamed, or removed from the catalog. No cloud/container build was run. No production account, student record, or Firebase project was touched.
- The earlier summary-only run (`eduworld-perf-prior-success-summary.*`) is explicitly marked superseded; it measured no GLBs and its raw trace was lost. That file is retained only as history.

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

All extensions in the read-only source scan:

| Extension | Files | Bytes |
|---|---:|---:|
| `.glb` | 6,070 | 1,975,664,804 |
| `.png` | 11,030 | 468,069,589 |
| `.html` | 110 | 780,471,094 |
| `.json` | 5,918 | 48,472,140 |
| `.jpg` | 658 | 110,513,042 |
| `.md` | 657 | 2,433,933 |
| `.csv` | 28 | 3,459,784 |
| `.py` | 139 | 2,846,817 |
| `.pyc` | 41 | 1,576,377 |
| `.tsv` | 1 | 27,175 |
| `.cjs` | 27 | 165,594 |

Catalog entries by category:

| Category | Entries | Bytes |
|---|---:|---:|
| nature | 2,068 | 1,265,497,424 |
| building | 1,971 | 373,995,556 |
| prop | 1,967 | 329,369,712 |
| terrain | 25 | 1,338,276 |

The Firebase source selection contains the 6,070 selected `.glb` files, `asset-catalog.json`, and 37 runtime files; non-GLB files from the asset tree are excluded by the current selection path. The raw JSON also records 18,648 files / 1,423,499,381 bytes on disk that are not catalog entries. `catalog_entries_without_file` is 0.

## Measured lesson assets

The default synthetic lesson has `assets: []`, so measuring it would not load any model. The harness creates a synthetic English lesson through the real teacher API, marks it reviewed, publishes revision 1, and starts a non-practice run. Four catalog GLBs are placed off-road at the default seed and accepted by `Lessons.validateDraft`; no catalog entry was added, removed, or renamed.

| Asset id | Catalog asset | Position | File bytes |
|---|---|---|---:|
| `perf-pollination` | `model:ew3d-prop-edu-pollination-003` | (6, -6) | 499,644 |
| `perf-rhododendron` | `model:ew3d-nature-flower-groundcover-rhododendron-simsii-001-v1` | (-6, 6) | 344,876 |
| `perf-galanthus` | `model:ew3d-nature-flower-groundcover-galanthus-nivalis-002-v1` | (6, 6) | 199,520 |
| `perf-epilobium` | `model:ew3d-nature-landscape-plus-epilobium-hirsutum-001-v1` | (-6, -6) | 110,656 |

Total file bytes: 1,154,696. Observed cold transfer for the four GLB responses: 1,156,855 bytes including chunked-transfer overhead. The largest GLB response was about 500,225 bytes.

## First-screen samples

| Metric | Cold, n=3 median / p95 | Warm, n=3 median / p95 |
|---|---:|---:|
| Room document response end | 12.9 / 31.6 ms | 6.0 / 26.5 ms |
| DOMContentLoaded | 103.8 / 271.5 ms | 721.3 / 735.6 ms |
| Load event | 104.6 / 286.0 ms | 721.9 / 735.8 ms |
| Usable first screen | 744.8 / 2,185.8 ms | 1,123.1 / 1,180.8 ms |
| First 3D frame | 661.9 / 726.5 ms | 1,110.8 / 1,172.6 ms |
| First GLB request end (from room document start) | 546.2 / 608.2 ms | 935.4 / 1,038.4 ms |
| First GLB request duration | 18.6 / 21.6 ms | 4.7 / 5.7 ms |
| Catalog request duration | 25.8 / 26.5 ms | 22.9 / 39.4 ms |
| Transfer before first screen | 5,375,764 / 5,375,787 B | 4,218,932 / 4,218,932 B |
| GLB transfer | 1,156,855 / 1,156,859 B | 0 / 0 B |
| Failed requests | 0 | 0 |
| Cache hits | 0 | 4 per sample (12 total) |

First-contentful-paint was reported for two cold samples (296 and 516 ms) and all three warm samples (688, 692, 736 ms). Encoded/transfer bytes are reported above. Decoded-byte totals are unavailable: all proxied bodies use chunked transfer and expose no `content-length`, so Chrome reported `decoded_bytes_known_count = 0`. This is an unavailable metric, not a measured zero.

Cold samples: 539.3, 2,185.8, 744.8 ms usable screen; 515.0, 661.9, 726.5 ms first 3D frame. Warm samples: 1,067.6, 1,180.8, 1,123.1 ms usable screen; 1,058.0, 1,172.6, 1,110.8 ms first 3D frame.

`usable_first_screen` is the in-page `performance.now()` at the snapshot taken after the harness observes room readiness; it therefore includes polling/CDP scheduling. The cold-2 screen value is inflated relative to its 661.9 ms first 3D frame. The first-3D-frame value is the in-page metric and is the more stable comparison here.

At the first-screen snapshot, 5 of 6 samples still had **4 GLBs pending**; only cold-2 had all four already loaded. A second snapshot 1.2 s later showed 4/4 loaded, 0 failed, and 1,154,696 loaded GLB bytes in every sample. The settled `glbLoadP95Ms` values were cold 316.8 / 864.4 / 875.6 ms (median 864.4, p95 875.6) and warm 333.2 / 763.2 / 812.7 ms (median 763.2, p95 812.7). The first-screen and first-3D-frame figures therefore measure the base scene before all lesson GLBs finish decoding; they are not "all assets settled" timings.

Warm reloads were **not faster** than cold loads in this run: median usable screen 1,123.1 ms warm versus 744.8 ms cold. With three samples per group, p95 is the maximum observation and the difference cannot be attributed reliably. The measured cause candidate is that only the immutable GLBs are cached; the remaining no-store payload is still fetched, and the first frame occurs before GLB decode in most samples.

## GLB cache behavior

`node tests/run_eduworld_cache_phase2.js` passed 3/3. A real bundled EduWorld static asset served through the synthetic gateway returned `public, max-age=31536000, immutable` on both requests, while teacher HTML continued to return `no-store`.

In the final samples:

- Cold: 4/4 GLB responses transferred 1,156,855 bytes; 0 cache hits.
- Warm: 4/4 GLBs were served from the same-profile HTTP cache with 0 bytes transferred and 4-6 ms request durations.
- The non-GLB volume did not fall: 4,218,909 bytes cold versus 4,218,932 bytes warm. The catalog alone is about 3.25 MB per load and remains `no-store`, as do HTML/module/API responses.

This confirms the gateway cache allowlist works for public GLBs. It does not show an end-to-end warm-load improvement, because most transferred bytes are outside that allowlist.

## Engine capacity

`node tests/run_engine_capacity_phase2.js` passed 15/15 with four real local child processes:

- The documented default cap is four concurrent engine processes in this instance.
- A fifth distinct room received HTTP 429 `GAME_RUNTIME_CAPACITY`; no hidden queue was created.
- Same-game/same-class entry reused its process.
- A crashed child released its slot without requesting the same room again, and a different class could claim the recovered slot.
- Cross-class cookie access and foreign-class EduWorld checkpoint restore were rejected; matching scope was accepted.

This proves the local synthetic behavior of the configured four-slot cap. It does not establish a production-safe number of simultaneous classes because cloud CPU/memory, deployment scaling, network, and user load were not measured.

## Harness iterations and failure transparency

An earlier four-GLB attempt kept the teacher studio and two student rooms resident while the measured room loaded. It timed out waiting for room readiness; the console trace showed one GLB request ending with `net::ERR_INCOMPLETE_CHUNKED_ENCODING` and `failedGlbModels: 4`, while the scene's `pageFirstFrameMs` was about 15.4 s. No sample was produced. That raw JSON was later replaced by a green run, so the surviving record of this attempt is the labeled note `eduworld-perf-harness-iterations-20261030.md`; it is not presented as a raw trace.

The harness was then changed to register the two synthetic students, start the run through the teacher API, and close the seed students and teacher studio before opening the measured browser. The teacher setup load remains separately recorded (11,621 ms in the final run, not included in cold/warm statistics). A 1-cold/1-warm debug run and the final 3+3 run then completed with 4/4 GLBs and 0 failed requests. An older pre-GLB failure is preserved in `eduworld-perf-rerun-diagnostic-20261030.*`.

## Recommendation and limits

- In the measured lesson, the four GLBs are about 1.16 MB of a 5.38 MB cold load; the 3.25 MB catalog is transferred on every cold and warm load because it is no-store. Any follow-up optimization should measure the catalog/module/base payload before changing GLB caching further.
- Do not generalize these loopback timings to a school network. Chrome used SwiftShader; physical GPU, tablet, school Wi-Fi/CDN/TLS, container image size, Cloud Run cold start, cloud CPU/memory, and real-device performance are unmeasured.
- Only the measured student browser was resident during sampling, so local SwiftShader scenes did not contend for CPU. This is a measurement control, not a claim about a real classroom where the teacher monitor may also be open.
- Three samples per group are sufficient for the required median/p95 report but not for a stable tail estimate.
