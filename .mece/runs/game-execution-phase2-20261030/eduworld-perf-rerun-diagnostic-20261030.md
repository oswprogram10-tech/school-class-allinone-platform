# EduWorld assets / first-load performance (phase 2)

Started: 2026-10-29T22:13:15.968Z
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

## cold samples


## warm samples



Error: timeout waiting for eduworld room navigation

## Limitations

- Loopback HTTP has no school Wi-Fi, CDN, TLS, or real device latency.
- Chrome uses SwiftShader; physical GPU and tablet performance are not represented.
- Container image size and Cloud Build/Run cold start are unmeasured because Cloud Build/Run is forbidden.