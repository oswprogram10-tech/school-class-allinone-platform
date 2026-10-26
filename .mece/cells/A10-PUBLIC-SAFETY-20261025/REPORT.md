# A10-PUBLIC-SAFETY-20261025 — implementation report

Date: 2026-10-25
Cell: `A10-PUBLIC-SAFETY-20261025`
Result: **완료** for the requested local/cloud public-comparison hardening,
with a privacy/retention follow-up recorded in
`A10-RATE-LIMIT-PRIVACY-20261025`. Not committed, deployed, or validated
against a live hosting edge.

## 1. Scope delivered

The anonymous answer comparison link now:

- treats **expiry as end of public access, not deletion**;
- warns the teacher **before publishing** that free text may identify a student;
- lets the teacher **exclude** candidates and **redact** terms from the stored
  anonymous card copy;
- uses **persistent** request/failure limiting on both backends;
- keeps the existing `no-store`, `no-referrer`, token-secrecy, revoke, and
  expiry protections.

## 2. Backend

### Local (SQLite)

Files: `서버/essay_features.py`, `서버/essay_api.py`.

- Additive table `essay_anonymous_rate_limits` with a hashed key, attempt count,
  and update timestamp. It survives a process restart; it is not an in-memory
  dictionary.
- The existing comparison/display path applies the limiter before serving a
  public token and counts failures separately.
- Teacher `redact_terms` and candidate exclusion are applied when building the
  stored anonymous card copy. The original answer bodies are not modified.
- Expiry status is reported as `expired`; the stored snapshot remains.

### Cloud (Firestore)

Files: `cloud/learning_extensions.py`, `cloud/rate_limiter.py`.

- The shared `rateLimits` Firestore collection is used by the common
  `rate_limiter` helper, so limits are shared across stateless Cloud Run
  instances and restarts. A short process cache is only a fast path. The
  collection name is shared with other rate-limited routes; request keys are
  represented by a SHA-256 digest and are not stored in raw form.
- New ledger writes include a Firestore `delete_after` timestamp. The
  `cloud/firestore.indexes.json` field override enables TTL for this field;
  the policy takes effect only after Firestore configuration is deployed.
  Existing documents written before this fix may still contain the legacy
  `key_repr` field and are not scrubbed by this source-only change.
- Success and failure windows are separate (`ANONYMOUS_RATE_WINDOW_SECONDS`,
  `ANONYMOUS_RATE_MAX_REQUESTS`, `ANONYMOUS_RATE_FAILURE_WINDOW_SECONDS`,
  `ANONYMOUS_RATE_MAX_FAILURES`).
- `redact_terms` validation bounds count, per-term length, and duplicates.
- The public payload is built from the stored anonymous copy, so redaction
  applies to what a public viewer can see; the original answer text is
  untouched.
- `expiry_notice` states that expiry ends access and does not delete the stored
  snapshot; `warnings` and `redaction_note` explain the residual
  re-identification risk.

## 3. UI

`학생용_프로그램/essay-extra.js` (and the cloud public-comparison page where
present):

- pre-publish warning about free text;
- exclusion/redaction controls;
- explicit "만료 ≠ 삭제" notice;
- no claim of automatic anonymization.

## 4. Verification

- `python -B -m unittest discover -s tests -p test_essay_extensions.py`:
  **25 OK**, including
  `test_a10_redacts_terms_and_rate_limits_persist_across_restart` and
  `test_anonymous_comparison_separates_teacher_candidates_from_public_cards`.
- `python -B -m unittest discover -s tests -p test_firebase_learning_extensions.py`:
  **54 OK**, including the A10 additions inside
  `test_scenario_16_anonymous_comparison_public_payload_and_revocation`:
  - redaction removes the term from both the stored card copy and the public
    payload while the original answer is untouched;
  - expiry notice appears and the stored display still lists after expiry;
  - a pre-seeded failure window returns `TOO_MANY_ATTEMPTS`;
  - a repeated success request returns the limiter error;
  - overlong and too-many redaction terms are rejected;
  - revoke, unknown token, expired token, `Cache-Control: no-store`,
    `Referrer-Policy: no-referrer`, and GET-only public handling remain.
- `node --test tests/test_essay_browser.js` and related UI checks pass where
  run.

## 5. Limits / unverified

- **Hosting-edge rate limiting is not configured.** The application-level
  limiter is persistent, but a CDN/WAF/load-balancer limit would still be
  required for volumetric abuse. The owner of the hosting configuration must
  set it; this cell does not have access to that console.
- Persistent limiting is verified with SQLite and a mocked Firestore; no live
  multi-instance Cloud Run test was run.
- The TTL field override and raw-key removal were added in the follow-up cell;
  neither was deployed or exercised against live Firestore.
- Redaction is term-based, not a guarantee that no identifying text remains.
  The teacher still bears the reconciliation responsibility.
- No production data, real account, package install, commit, push, or deploy.
