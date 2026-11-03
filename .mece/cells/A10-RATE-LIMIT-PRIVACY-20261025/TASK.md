# A10 rate-limit privacy and retention follow-up

Date: 2026-10-25
Status: user-authorized source correction.

## User authorization

After review found that the cloud rate limiter persisted the raw request key
and that the A10 report named a Firestore collection not used by the code, the
user asked Codex to fix the remaining issues directly.

## Scope

- Stop writing caller-supplied rate-limit keys in clear text. Preserve stable
  SHA-256 document IDs and the existing shared `rateLimits` collection so
  current rate-limit behavior remains compatible.
- Add a Firestore Timestamp field for expiration and configure TTL for the
  shared rate-limit collection.
- Correct the A10 report, synthesis, and wave status to match the implementation.
- Do not query or modify production Firestore records; do not deploy or push.

## Acceptance

- New Firestore writes contain no raw key or IP field.
- New documents have a Timestamp-valued `delete_after` field, and the Firestore
  index configuration enables TTL for it.
- Documentation identifies the actual `rateLimits` collection and states the
  limits of source-only changes for existing documents and live TTL rollout.
