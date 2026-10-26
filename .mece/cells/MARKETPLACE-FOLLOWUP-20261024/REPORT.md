# Marketplace follow-up report — 2026-10-24

## Result

**Local implementation and source review complete.** The user authorized the remaining marketplace fixes directly. This work improves the question and game marketplace, including server-submitted games and the shared report queue. It does not publish changes online.

## Completed

- Made search pagination stable when multiple records have the same publication time. Each source now has its own cursor, bounded 400-record scan, and stable document-name tie breaker. Search continues across pages when records are filtered out, withdrawn, or no longer have a valid approval.
- Preserved the content type in detail links, synchronized filters and detail dialogs with browser back/forward, removed the unsupported title-sort choice, and changed subject and grade filters to free-text fields so older and less common values are searchable without relying on the newest 50 results.
- Added opt-in marketplace source ZIP sharing for server games only after deployment, immutable approval/package/version linkage, and isolated runtime image verification. The publisher must affirm sharing rights and recheck privacy before posting. Marketplace detail/download paths recheck approval, package hashes, quarantine object generation, and package safety. Server games are explicitly source-only: they cannot be installed or run from the marketplace.
- Added question, static-game, and server-game reports to one reviewer queue. Decisions require the existing reviewer authorization; a withdrawal blocks subsequent marketplace search, detail, and download. The UI now labels the reported material by type.
- Ordered the publisher's question-history cap by publication time so the displayed latest 200 records are deterministic; added the corresponding Firestore composite index. Added report collections to backup/audit scope.
- Rebuilt the managed Hosting preview. It contains 307 files / 10,756,988 bytes; marketplace HTML, CSS, and JavaScript checksums match the build manifest.

## Verification

- Marketplace synthetic tests: **32 passed**.
- Server-game pipeline: **43 passed**.
- Firebase learning extensions: **44 passed**.
- Question package sharing: **13 passed** (run with the temporary directory redirected into the workspace because the sandbox denied the default Windows temp location).
- Game package: **9 passed**.
- Existing game-sharing suite: **1 passed, 15 skipped**; the skipped tests require the demo Auth, Firestore, and Storage emulators, which were not running.
- Essay asset check: **passed**.
- Controlled cloud UI smoke: **14 scenarios passed**; this harness uses mock APIs and is not a live marketplace browser test.
- Python compilation, JavaScript syntax checks, Firestore index JSON parsing, Hosting manifest/checksum checks, and `git diff --check`: **passed**. Git emitted a line-ending notice for `.mece/WAVE.md`, not a whitespace error.

## Release limits

- No commit, push, deployment, production-data access, emulator startup, or package installation was performed.
- The new composite indexes are present in source configuration but have not been deployed. The backend and Hosting build therefore remain local until a separately authorized release applies the indexes and deploys the API/Hosting changes.
- No real account, live marketplace workflow, physical device, or production download was exercised. Server-game sharing deliberately provides files only and does not enable online execution or installation.

The repository's documented `.mece/Run-Cell.ps1` runner is absent from this checkout, so the already-authorized work was executed directly and recorded here.
