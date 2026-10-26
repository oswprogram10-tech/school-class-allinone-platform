# A15 - 수업 적합성 중심 자료 검색

Date: 2026-10-25
Cell: `A15-CLASSROOM-FIT-SEARCH-20261025`
Status: implementation and synthetic verification complete; not committed or deployed.

## Goal

Extend the existing unified marketplace search with exact curriculum-standard,
duration, device/material and review-evidence filters, using only values the
publisher actually recorded. Missing data must remain visibly unknown; it must
never be guessed from title, subject or grade.

## Required behaviour

- Exact standard filtering by stored standard ID or code (no prefix/substring
  match).
- Duration buckets: `under20`, `20to40`, `over40`, `unknown`.
- Device/material filters distinguish "not recorded" from "recorded as none
  required".
- Review status plus review basis/history from existing evidence (publish
  checks, problem learning review, source approval). Never invent a reviewer,
  approval or verdict.
- Unknown values are selectable as `unknown` and are excluded from known-value
  filters.
- Preserve existing type, subject, grade, category, runtime, readiness, query,
  sort, page-size and cursor behaviour.

## Verification

Synthetic shares with explicit, empty and absent metadata; exact-standard
matching; each duration bucket; unknown-device/material vs recorded-empty;
review status filters; invalid filter values rejected; combined filters.
Backend search tests and JS syntax. No browser or production-data test.

## Out of scope / prohibited

No fabricated curriculum metadata, no new review workflow or schema/index
without impact review, no production data, real accounts, package installs,
commits, pushes, merges or deploys.
