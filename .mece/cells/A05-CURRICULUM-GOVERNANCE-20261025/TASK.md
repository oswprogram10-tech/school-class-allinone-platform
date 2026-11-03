# A05 — 검수된 공식 교육과정 데이터

Date: 2026-10-25
Cell: `A05-CURRICULUM-GOVERNANCE-20261025`
Status: **blocked on external source, licensing, reviewer authority, and errata
governance**. No official content was loaded. No code was changed in this cell.

## Goal

Load reviewed official Korean curriculum data with source, license, edition, and
errata governance, then use it for problem alignment and evidence without
overstating official status.

## What is already implemented

- A versioned curriculum package format with a required release record: title,
  edition, source title, HTTPS source URL, source file SHA-256, license name,
  HTTPS license URL, and review note.
- Teacher-owned releases and standards, duplicate-content detection by content
  hash, archive/restore, bounded package size/count, and source location per
  standard.
- Optional governance metadata: `review_status`, `license_status`,
  `errata_status`, validated and defaulted conservatively.
- A preview acknowledgement that source, current edition, text match, and terms
  were checked, plus an explicit notice that the app does not auto-certify
  official status.
- Existing standard selection and evidence aggregation (A06) read only stored
  releases the teacher owns.

## Required behaviour (not yet satisfiable)

- Load an approved official edition with a stable source identity and edition.
- Permit `official_approved` only from an authorized reviewer with stored evidence,
  not from a teacher self-declaration.
- Tie license status to actual reuse permission for storage/display.
- Record errata checks and retire superseded editions without breaking existing
  alignments.
- Show these states accurately wherever standards are selected or reported.

## Blocking decisions

1. Approved official source and edition (URL plus file hash).
2. License or written permission covering storage, display, excerpts, and derived
   metadata.
3. Authorized reviewer role, approval evidence, and revocation path.
4. Errata owner, review cadence, and superseded-edition migration policy.

## Out of scope / prohibited

No official text import, scrape, transcription, or bundled content. No
`official_approved` claim. No authentication, permission, privacy, or schema
change. No production data, real account, package install, commit, push, merge, or
deploy. Preserve A06/A07 evidence behaviour.

## Verification for this blocked record

Existing synthetic suites still describe the implemented metadata contract:
`test_essay_stage2.py` (W07 curriculum status hardening) and the curriculum
suites. No new test was added because no new behaviour was implemented.
