# A10 rate-limit privacy and retention follow-up — report

Date: 2026-10-25
Result: source and documentation correction completed; not deployed.

## Changes

- `cloud/rate_limiter.py` no longer writes `key_repr`. It keeps the SHA-256
  key/document digest required for lookup and removes raw request context from
  new Firestore records.
- New limiter records include a UTC Firestore Timestamp `delete_after` set to
  the active window. The existing `expires_at` field remains for
  compatibility with the rate-limit ledger.
- `cloud/firestore.indexes.json` enables Firestore TTL on `rateLimits.delete_after`.
- The A10 report and synthesis now accurately say that anonymous comparisons use
  the shared `rateLimits` collection, rather than a separate
  `anonymousRateLimits` collection.
- The backup scope documents the shared ledger as ephemeral and TTL-expired;
  it remains excluded from backups.

## Boundaries

- No production Firestore data was read or changed, and no deployment was run.
- Firestore applies the TTL only after the updated index configuration is
  deployed. Existing documents with a legacy `key_repr` are not removed by this
  source change; a separate, authorized data cleanup would be needed to scrub
  such records already stored in a live project.
- Tests were not run in this correction turn.

## Verification added (2026-10-25 follow-up)

A dedicated offline regression now covers the privacy contract without an
emulator or project: `tests/test_cloud_rate_limit_privacy.py` (**5 OK**).

It drives the real `cloud/rate_limiter.py` through a small in-memory Firestore
stand-in, with `google.cloud.firestore.transactional` replaced by a pass-through
so no network is touched. Assertions:

- only the 32-character SHA-256 digest is persisted (`key_hash == document id`);
  the raw value (`IP|class|paper-token`) appears nowhere in the stored document,
  and the legacy `key_repr` field is absent;
- `delete_after` is a timezone-aware `datetime` inside the active window, and
  `expires_at` stays consistent with it;
- five attempts raise `IdentityError(429, "TOO_MANY_ATTEMPTS")` for the same key
  while a different key is unaffected;
- `clear_failed_attempts()` deletes the digest document;
- an empty key is ignored and never creates a document;
- the raw key is never used as a document id.

Still an operational dependency (unchanged): Firestore TTL only acts after
`firestore.indexes.json` is deployed, and existing live documents that already
contain a legacy `key_repr` need a separate authorized cleanup. Edge/CDN
rate limiting (Cloud Armor / load balancer) is not configured and remains an
ops decision; the application-level ledger is the only limit today.
