# Instructions — Cell B

1. Read-only asset inventory first. Do not delete, rename, re-ID, or hide any
   existing EduWorld asset or catalog entry.
2. Use existing Chrome/CDP only. Empty cache via a fresh profile for cold runs;
   warm runs reuse the same profile. Record raw samples.
3. Distinguish document/DOM, usable first screen, first GLB/3D frame, catalog
   request, failed requests, transfer/encoded/decoded bytes, total bytes before
   first screen, and selected GLB load time. Do not report 0 for unavailable
   memory APIs.
4. For capacity, use synthetic sessions and real gateway/engine processes on
   loopback. Confirm whether the fifth entry is rejected or queued by the
   current code; do not assume the documented number without observing it.
5. Fix only proven defects and keep the change minimal. Record any
   `games_runtime.js` change request for Cell A instead of editing it.
6. Never start Docker pulls/builds, Cloud Build/Run, or production calls.
7. Save logs and `REPORT.md` with raw data, medians, p95, sample count, and
   environment limits.
