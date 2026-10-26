# A14 - 개인 자료 컬렉션 (즐겨찾기·폴더·수업 묶음)

Date: 2026-10-25
Cell: `A14-MARKETPLACE-COLLECTIONS-20261025`
Status: implementation and synthetic verification complete; not committed or deployed.

## Goal

Add teacher-private collections that can hold both problem shares and game
shares, without becoming a second marketplace, a public shelf, or a way to
bypass the original share permission checks.

## Required behaviour

- Collection kinds: favourites, folder, lesson bundle. One teacher may create
  many named collections; names are unique per owner.
- Owner-only read/write. Missing and other-owner collections return the same
  404 so the route cannot be used to probe another teacher's folders.
- A collection item stores only a reference plus display snapshot (title,
  version, content hash, published time, classroom-fit metadata).
- Duplicate adds are idempotent; reorder requires the exact current item set;
  delete removes the reference list but never the published source.
- Every read revalidates the live source. Withdrawn, approval-revoked and
  deleted sources stay visible as unavailable and can never be opened,
  downloaded, copied or assigned through the collection.
- Version drift is flagged without silently replacing the stored reference.
- No package bytes, answers, rubrics or attachment content are copied into a
  collection listing.

## Verification

Synthetic tests for mixed problem/game collections, owner isolation, duplicate
add, reorder, remove, delete, withdrawal, approval revocation, version drift,
and the absence of package payloads. Backup scope coverage must accept the two
new collections. No browser or production-data test.

## Out of scope / prohibited

No public or cross-teacher collections, no new marketplace, no schema/index
addition without impact review, no production data, real accounts, package
installs, commits, pushes, merges or deploys.
