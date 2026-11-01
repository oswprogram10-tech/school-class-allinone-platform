# A14-MARKETPLACE-COLLECTIONS-20261025 report

Status: implementation and synthetic verification complete. Not committed,
pushed, merged or deployed. No production data or real account was used.

## 1. What was missing

The marketplace already had unified search, detail, download, report and
copy-to-account. It had no way to keep a named private list of mixed problem
and game shares, so a teacher had to search again for the same lesson set.

## 2. Implemented contract

New Firestore collections:

- `teacherCollections`: `owner_id`, `name`, `kind` (`favorites`, `folder`,
  `lesson`), `description`, `status` (`active` / `deleted`), `visibility`
  (`private`), `item_count`, timestamps.
- `teacherCollectionItems`: `owner_id`, `collection_id`, `type`
  (`problem` / `game`), `source_kind` (`problem`, `game_static`,
  `game_server`), `share_id`, display snapshot (title, version,
  content hash, published time, subject, grade band, runtime) and the
  classroom-fit snapshot from A15.

Routes (all teacher-session protected):

```http
GET  /api/marketplace/collections
POST /api/marketplace/collections
POST /api/marketplace/collections/{id}
POST /api/marketplace/collections/{id}/delete
GET  /api/marketplace/collection?id={id}
POST /api/marketplace/collections/{id}/items
POST /api/marketplace/collections/{id}/items/remove
POST /api/marketplace/collections/{id}/items/reorder
```

Rules implemented in `cloud/marketplace.py`:

- The collection lookup requires `owner_id == actor` and a non-deleted
  collection; missing and other-owner IDs both return
  `COLLECTION_NOT_FOUND` (404).
- Names are trimmed, limited to 80 characters and unique per owner
  (`DUPLICATE_COLLECTION_NAME`).
- A collection holds at most 500 items (`COLLECTION_ITEM_LIMIT`). Duplicate
  `(collection, source_kind, share_id)` adds return `already_added: true`
  instead of creating a second row.
- Reorder requires every current item exactly once and writes the new order in
  one batch (`COLLECTION_ORDER_MISMATCH` otherwise).
- Delete soft-deletes the collection and hard-deletes only its reference rows;
  the published problem/game share is never touched.
- Add and remove use the existing transactional helper
  (`identity._transactional`) so the item row and the collection count cannot
  diverge.
- Audit entries: `marketplace_collection_create`, `..._update`, `..._delete`,
  `..._item_add`, `..._item_remove`, `..._reorder`.

### Live availability

`get_collection` re-resolves each item against the existing share routes:

| status | meaning |
|---|---|
| `available` | the source is still published and approval-bound |
| `withdrawn` | the publisher withdrew the share |
| `approval_revoked` | the game submission approval was revoked/changed |
| `not_found` | the share document is gone or no longer accessible |

Unavailable items remain listed with their stored display snapshot. The
response also reports `version_changed` when the live version or content hash
differs from the saved reference; the stored reference is not silently
rewritten. Detail, download, copy and assignment continue to use the normal
share routes, so a collection can never widen access.

### UI

`cloud/site/marketplace.html` / `marketplace.js` / `marketplace.css` add a
`내 컬렉션` dialog with create, list, open, delete, item reorder and remove.
A `컬렉션에 담기` control appears on every share detail. The dialog shows the
availability state, version drift, fit chips and the privacy/source-policy
note. No public collection view and no share-to-other-teacher action exist.

### Backup scope

`cloud/backup_scope.py` classifies both new collections as owner-scoped:
`teacherCollections` and `teacherCollectionItems`. The copy jobs from A16 are
also classified as audit data. `validate_coverage()` passes (122 classified
collections).

## 3. Verification

- `tests/test_marketplace.py`: 47 OK, including:
  - mixed problem + static game collection, duplicate add, no package payload
    in the listing;
  - other-teacher list/get/add/remove denied with the same 404;
  - withdrawn problem and approval-revoked game stay listed but unavailable,
    and detail/download are still blocked;
  - reorder, remove, delete and post-delete empty list;
  - version drift flagged while the stored version is preserved.
- `tests/test_firebase_learning_extensions.py`: 45 OK (shared fixtures).
- `tests/test_firebase_backup_consistency.py`: 24 OK.
- `tests/test_firebase_backup.py`: 43 OK.
- `tests/test_question_package_sharing.py`: 13 OK.
- `node --check cloud/site/marketplace.js`: OK.
- `python -m py_compile` on the touched Python modules: OK.

## 4. Limits and deferred items

- Collections are private by design. Sharing a collection with a co-teacher or
  publishing it is not implemented and would need a separate permission model.
- The owner-scoped scans use existing single-field lookups; no composite index
  was added. Reads are bounded by `COLLECTION_SCAN_LIMIT` (2000 rows), and the
  listing reports `truncated` when the bound is hit.
- No browser click-through or live Firestore test was run; only synthetic data.
- The marketplace remains a cloud-only subsystem; the local server has no
  marketplace, so no local duplicate was created.
