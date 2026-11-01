# EduWorld first-screen measurements — prior successful run summary

Status: **superseded** by `eduworld-perf-result.json` / `.md` (2026-10-30 four-GLB measured lesson with preserved raw per-request trace). This file remains as the record of the earlier successful loopback run whose original raw JSON was later overwritten by diagnostic retries. In that original run all 3 cold and 3 warm samples completed, but the lesson requested no GLBs. The values below were reconstructed from the complete terminal output inspected in this session; raw per-request traces could not be recovered. The most recent failed diagnostic from that period is preserved separately in `eduworld-perf-rerun-diagnostic-20261030.json`.

## Scope and inventory

- Real EduWorld child behind the local gateway; isolated Chrome profiles; loopback HTTP only.
- Production/cloud calls: none. Real accounts: none. Docker/Cloud Build/Run: not started.
- Asset inventory: 24,679 files / 3,393,700,349 bytes; GLB 6,070 / 1,975,664,804 bytes; PNG 11,030 / 468,069,589 bytes; 6,031 catalog entries and no missing catalog files.
- Firebase source selection: 6,108 files / 1,980,166,809 bytes, including the same 6,070 GLBs; catalog 3,252,661 bytes; container image unmeasured.

## Samples

| Group | Sample | Usable first screen | First 3D frame | Bytes before screen | GLB requests | Failed requests | Cache hits |
|---|---|---:|---:|---:|---:|---:|---:|
| Cold | 1 | 5,988.4 ms | 5,705.5 ms | 4,218,351 | 0 | 0 | 0 |
| Cold | 2 | 2,623.4 ms | 2,583.8 ms | 4,218,259 | 0 | 0 | 0 |
| Cold | 3 | 2,115.0 ms | 1,982.5 ms | 4,218,304 | 0 | 0 | 0 |
| Warm | 1 | 3,663.0 ms | 2,920.9 ms | 4,218,312 | 0 | 0 | 0 |
| Warm | 2 | 3,798.2 ms | 3,228.0 ms | 4,218,362 | 0 | 0 | 0 |
| Warm | 3 | 2,381.4 ms | 2,358.9 ms | 4,218,310 | 0 | 0 | 0 |

| Metric | Cold median / p95 | Warm median / p95 |
|---|---:|---:|
| Usable first screen | 2,623.4 / 5,988.4 ms | 3,663.0 / 3,798.2 ms |
| First 3D frame | 2,583.8 / 5,705.5 ms | 2,920.9 / 3,228.0 ms |
| Bytes before screen | 4,218,304 / 4,218,351 | 4,218,312 / 4,218,362 |

## Cache policy recheck

A later direct gateway test passed 3/3: scoped teacher exchange, public immutable GLB headers preserved as `public, max-age=31536000, immutable`, and teacher HTML kept `no-store`. The six measured first-screen samples loaded no GLB, so they do not represent model asset download performance. The previous wording that every response was forced to `no-store` is obsolete after the GLB allowlist fix.

## Measurement limits

- Loopback has no school Wi-Fi, CDN, TLS, or real-device latency.
- Chrome used SwiftShader; physical GPU and tablet performance are not represented.
- Three samples per group make p95 highly sensitive to individual runs.
- The successful raw trace was overwritten by later failed diagnostic retries. This summary is reconstructed and does not contain the original request-level data.
- Cloud container size and Cloud Build/Run cold start are unmeasured.
