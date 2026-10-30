# EduWorld assets / first-load performance (phase 2)

Started: 2026-10-30T02:03:37.961Z
Scope: loopback gateway + real eduworld-3d child + isolated Chrome profiles

## Asset inventory (read-only)

- Files: 24679
- Bytes: 3393700349
- Catalog entries: 6031

## Firebase source selection

- Files: 6108
- Bytes: 1980166809
- Asset GLBs: 6070 / 1975664804 bytes
- Asset catalog: 3252661 bytes
- Container image: unmeasured

## Measured lesson assets

Synthetic English lesson created through the teacher API with four catalog GLBs (no catalog change):

- perf-pollination: model:ew3d-prop-edu-pollination-003 at (6, -6); 499644 bytes; assets/library/educational-props/ew3d-prop-edu-pollination-003-v1.glb
- perf-rhododendron: model:ew3d-nature-flower-groundcover-rhododendron-simsii-001-v1 at (-6, 6); 344876 bytes; assets/library/nature-props/flowers-groundcovers/210-rhododendron-simsii/ew3d-nature-flower-groundcover-rhododendron-simsii-001-v1.glb
- perf-galanthus: model:ew3d-nature-flower-groundcover-galanthus-nivalis-002-v1 at (6, 6); 199520 bytes; assets/library/nature-props/flowers-groundcovers/127-galanthus-nivalis/ew3d-nature-flower-groundcover-galanthus-nivalis-002-v1.glb
- perf-epilobium: model:ew3d-nature-landscape-plus-epilobium-hirsutum-001-v1 at (-6, -6); 110656 bytes; assets/library/nature-props/landscape-wetland-expansion/241-epilobium-hirsutum/ew3d-nature-landscape-plus-epilobium-hirsutum-001-v1.glb

## cold samples

- cold-1: screen 539.3 ms, first frame 515 ms, first GLB end 356.46300000007614 ms, catalog 20.225000000209548 ms / 3253865 B, selected GLB 21.55499999935273 ms / 500225 B, GLB count 4, transfer-before-screen 5375787 B, failed 0, cache hits 0
- cold-2: screen 2185.8 ms, first frame 661.9000000022352 ms, first GLB end 546.2169999991602 ms, catalog 26.4549999992596 ms / 3253834 B, selected GLB 18.555999999080086 ms / 500223 B, GLB count 4, transfer-before-screen 5375749 B, failed 0, cache hits 0
- cold-3: screen 744.8 ms, first frame 726.5 ms, first GLB end 608.1850000009581 ms, catalog 25.8399999984249 ms / 3253838 B, selected GLB 16.751999999542022 ms / 500231 B, GLB count 4, transfer-before-screen 5375764 B, failed 0, cache hits 0

## warm samples

- warm-1: screen 1067.6 ms, first frame 1058 ms, first GLB end 884.7329999989597 ms, catalog 22.88100000077975 ms / 3253865 B, selected GLB 5.654999997204868 ms / 0 B, GLB count 4, transfer-before-screen 4218932 B, failed 0, cache hits 4
- warm-2: screen 1180.8 ms, first frame 1172.5999999977648 ms, first GLB end 1038.3829999991576 ms, catalog 39.35800000181189 ms / 3253865 B, selected GLB 4.668999998102663 ms / 0 B, GLB count 4, transfer-before-screen 4218932 B, failed 0, cache hits 4
- warm-3: screen 1123.1 ms, first frame 1110.800000000745 ms, first GLB end 935.365000001184 ms, catalog 18.045000000711298 ms / 3253833 B, selected GLB 4.350999999587657 ms / 0 B, GLB count 4, transfer-before-screen 4218900 B, failed 0, cache hits 4

## Statistics

### cold

- usable_first_screen_ms: n=3, median=744.8000000007451, p95=2185.800000000745, min=539.3000000007451, max=2185.800000000745
- first_3d_frame_ms: n=3, median=661.9000000022352, p95=726.5, min=515, max=726.5
- first_glb_end_ms: n=3, median=546.2169999991602, p95=608.1850000009581, min=356.46300000007614, max=608.1850000009581
- first_glb_duration_ms: n=3, median=18.555999999080086, p95=21.55499999935273, min=16.751999999542022, max=21.55499999935273
- selected_glb_duration_ms: n=3, median=18.555999999080086, p95=21.55499999935273, min=16.751999999542022, max=21.55499999935273
- selected_glb_bytes: n=3, median=500225, p95=500231, min=500223, max=500231
- catalog_duration_ms: n=3, median=25.8399999984249, p95=26.4549999992596, min=20.225000000209548, max=26.4549999992596
- catalog_bytes: n=3, median=3253838, p95=3253865, min=3253834, max=3253865
- glb_count: n=3, median=4, p95=4, min=4, max=4
- transfer_bytes_before_screen: n=3, median=5375764, p95=5375787, min=5375749, max=5375787
- transfer_bytes_total: n=3, median=5375764, p95=5375787, min=5375749, max=5375787
- glb_transfer_bytes: n=3, median=1156855, p95=1156859, min=1156848, max=1156859
- failed_count: n=3, median=0, p95=0, min=0, max=0
- cache_hits: n=3, median=0, p95=0, min=0, max=0

### warm

- usable_first_screen_ms: n=3, median=1123.1000000014901, p95=1180.800000000745, min=1067.6000000014901, max=1180.800000000745
- first_3d_frame_ms: n=3, median=1110.800000000745, p95=1172.5999999977648, min=1058, max=1172.5999999977648
- first_glb_end_ms: n=3, median=935.365000001184, p95=1038.3829999991576, min=884.7329999989597, max=1038.3829999991576
- first_glb_duration_ms: n=3, median=4.668999998102663, p95=5.654999997204868, min=4.350999999587657, max=5.654999997204868
- selected_glb_duration_ms: n=3, median=4.668999998102663, p95=5.654999997204868, min=4.350999999587657, max=5.654999997204868
- selected_glb_bytes: n=3, median=0, p95=0, min=0, max=0
- catalog_duration_ms: n=3, median=22.88100000077975, p95=39.35800000181189, min=18.045000000711298, max=39.35800000181189
- catalog_bytes: n=3, median=3253865, p95=3253865, min=3253833, max=3253865
- glb_count: n=3, median=4, p95=4, min=4, max=4
- transfer_bytes_before_screen: n=3, median=4218932, p95=4218932, min=4218900, max=4218932
- transfer_bytes_total: n=3, median=4218932, p95=4218932, min=4218900, max=4218932
- glb_transfer_bytes: n=3, median=0, p95=0, min=0, max=0
- failed_count: n=3, median=0, p95=0, min=0, max=0
- cache_hits: n=3, median=4, p95=4, min=4, max=4

## View settlement

At the first-screen snapshot, 5 of 6 samples still had 4 GLBs pending; only cold-2 had loaded all four. The second snapshot 1.2 s later reported 4/4 loaded, 0 failed, and 1,154,696 loaded GLB bytes in every sample. Settled `glbLoadP95Ms`: cold 316.8 / 864.4 / 875.6 ms (median 864.4, p95 875.6); warm 333.2 / 763.2 / 812.7 ms (median 763.2, p95 812.7). The first-screen and first-3D-frame metrics therefore describe the base scene before all lesson GLBs finish decoding.

## Cache finding

cold median 5375764 B before screen (1156855 B GLB), warm median 4218932 B (0 B GLB); cache hits (all requests) cold=0 warm=12, GLB cache hits cold=0 warm=12. Warm reloads reused the four public lesson GLBs from the same-profile HTTP cache (0 B transferred), so the measured GLB byte volume falls by the cold median 1156855 B. The non-GLB response volume did not fall: warm 4218932 B versus cold 4218909 B, because the 3.25 MB catalog plus HTML/module/API responses stay no-store. Usable first screen was 744.8000000007451 ms cold vs 1123.1000000014901 ms warm; this run shows no warm speedup, and the three-sample groups are too small to attribute the difference. See eduworld-cache-result.md for the direct GLB header check.


## Limitations

- Loopback HTTP has no school Wi-Fi, CDN, TLS, or real device latency.
- Chrome uses SwiftShader; physical GPU and tablet performance are not represented.
- Cold and warm student samples were collected with only the measured browser resident. The teacher studio and the two seed students were closed after the run started so their local SwiftShader scenes would not contend for CPU; teacher setup is reported separately.
- Each group has three samples, so p95 is the maximum observed value and is not a stable percentile.
- Container image size and Cloud Build/Run cold start are unmeasured because Cloud Build/Run is forbidden.