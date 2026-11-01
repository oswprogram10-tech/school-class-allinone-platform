# A16 - 자료실에서 복사 후 바로 수업에 배정

Date: 2026-10-25
Cell: `A16-COPY-AND-ASSIGN-20261025`
Status: implementation and synthetic verification complete; not committed or deployed.

## Goal

Turn the existing separate "copy to my materials" and "assign to a class"
steps into one continuous marketplace path while preserving the published
source snapshot, version, review state and the original author's material.

## Required behaviour

- Explicit teacher consent that the detail/source/review state was reviewed.
- Server revalidates the live share (published, approval current, version).
- Copy problems through the existing preview-hash + import contract; copy a
  static game through the existing install contract.
- Install an approved server game through the existing
  `ServerGameService.install_server_game` contract and then assign the existing
  game-reflection activity. Never invent a room/launch API and never duplicate the
  server runtime bytes.
- Create the class activity immediately with optional start/due/student and
  late policy.
- If the imported problem's learning review is incomplete, create a draft
  assignment and say so; never claim it is visible to students.
- Preserve provenance (share ID, version, content hash, import time, source
  review status) on copied problems.
- Never modify the original share, the original problems, or an already
  installed copy's semantics.
- Idempotency key required; retries of the same request must not duplicate the
  copy, install or assignment. A changed request under the same key must fail.
- Server-game shares are installed and assigned only when the share is published,
  the submission is `deployed`, the approval/deployment hashes match, and the
  deployment exposes a real HTTPS `cloud_run_url`. Revoked, unapproved, changed,
  or unrunnable sources fail with distinct blocking codes and are never shown as
  executed.

## Verification

Synthetic single-problem, bundle, static-game and server-game paths; idempotent
retry; key conflict; incomplete-review draft fallback; forced draft; schedule
and student propagation; failure recorded then retry; original-problem
immutability; no second install; server-game approval/deployment/URL blocking
codes and `install_contract`. Backup-scope coverage. No browser or
production-data test.

## Out of scope / prohibited

No server-game byte duplication or invented room/launch API, no automatic review
bypass, no schema migration without impact review, no production data, real
accounts, package installs, commits, pushes, merges or deploys.
