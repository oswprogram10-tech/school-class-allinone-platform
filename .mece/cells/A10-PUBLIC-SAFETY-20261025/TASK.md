# A10-PUBLIC-SAFETY-20261025

## Scope
Harden the anonymous answer comparison public link: expiry/deletion wording,
pre-publish warning, per-answer exclusion/redaction, and persistent request
limiting/abuse detection using existing Firestore/SQLite infrastructure.

## Owned files
- `서버/essay_features.py`
- `cloud/learning_extensions.py`
- `학생용_프로그램/essay-extra.js`
- `cloud/site/` public comparison page if present
- `tests/test_essay_extensions.py`
- `tests/test_firebase_learning_extensions.py`
- `tests/test_essay_browser.js`

## Rules
- Expiry means public-link access ends; it does not delete stored snapshots.
- Never claim automatic anonymization. Warn that free text may identify a student.
- A teacher can exclude a candidate or redact the displayed body before publishing.
- Rate limiting must be persistent, not Cloud Run instance memory. If the hosting
  edge cannot be configured here, report the exact setting and owner.
- Keep no-store, no-referrer, token secrecy, revoke, and expiry behaviour intact.
