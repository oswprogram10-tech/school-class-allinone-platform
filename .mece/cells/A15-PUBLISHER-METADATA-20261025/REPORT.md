# A15-PUBLISHER-METADATA-20261025 — implementation report

Date: 2026-10-25
Cell: `A15-PUBLISHER-METADATA-20261025`
Result: **완료** for publisher-entered classroom-fit metadata and separate
reviewer-confirmed metadata. Not committed or deployed.

## 1. Scope delivered

Publishers can now enter, on the existing publish/edit screen:

- estimated time in minutes;
- exact standard IDs (not fuzzy names);
- required devices;
- required materials.

The implementation keeps the three states distinct:

- **omitted** → `미기록` (field absent);
- **explicit empty list** → `필요 없음` (recorded as `[]`);
- **recorded values** → the entered list.

Author input is stored separately from reviewer-confirmed metadata, and a
publisher cannot set reviewer fields.

## 2. Backend

File: `cloud/learning_extensions.py` (`_publish_author_metadata`,
`publish_problem_share` / `publish_game_share`), `cloud/marketplace.py`
(`_fit`, detail projection).

- `_publish_author_metadata` validates and normalizes:
  - `estimated_minutes`: integer 1–600; booleans rejected;
  - `standard_ids`: list up to 50, each non-empty, max 100 chars, trimmed and
    de-duplicated case-insensitively;
  - `required_devices` / `required_materials`: list up to 30, each non-empty,
    max 100 chars, trimmed and de-duplicated.
- Omitted fields stay absent. An explicit `[]` is stored as `[]` so
  `필요 없음` is distinguishable from `미기록`.
- Author metadata records `submitted_at` and `submitted_by` when anything was
  entered.
- A payload containing reviewer-only fields (`confirmed_metadata`,
  `reviewer_id`, `reviewed_by`) is rejected with
  **403 `REVIEWER_METADATA_FORBIDDEN`**. Reviewer-confirmed metadata can only be
  written by the existing reviewer path with a basis/time.
- `_fit` builds `metadata_provenance` per field (`author` / `confirmed` /
  absent) and exposes sanitized `author_metadata` and `confirmed_metadata`.
  Missing values are reported as unknown, not invented.
- Search/detail/pagination continue to work; standard-ID filters read both the
  frozen package and the author/confirmed metadata containers.

## 3. UI

- `cloud/site/marketplace.js` publisher form: minutes, standard IDs, devices,
  materials with an explicit "필요 없음" affordance.
- Marketplace detail: each field is labelled `게시자 입력` or `검토자 확인` from
  `metadata_provenance`; an unrecorded field shows `미기록`.

## 4. Verification

- `python -B -m unittest discover -s tests -p test_marketplace.py`:
  **49 OK**, including
  `test_publisher_fit_metadata_none_vs_unrecorded_and_reviewer_separation`,
  `test_missing_metadata_is_reported_as_unknown_not_invented`, and
  `test_fit_filters_reject_unknown_values_without_breaking_other_filters`:
  - author metadata stored separately;
  - explicit empty device list preserved as `[]` (`필요 없음`);
  - reviewer fields rejected with `REVIEWER_METADATA_FORBIDDEN`;
  - confirmed metadata written only by the reviewer path;
  - missing metadata reported as unknown;
  - search/detail still return the expected rows and pagination.
- `node --test tests/test_marketplace_ui.js`: **3 pass**, including
  `test_A15_marketplace_detail_separates_recorded "none" from unrecorded
  metadata`.
- `node --test tests/test_firebase_cloud_ui.js`: pass.
- `node --check cloud/site/marketplace.js`: passed.

## 5. Limits / unverified

- No browser or live Firebase test was run; the UI is statically checked.
- Exact standard IDs are validated as bounded strings, not looked up against a
  live curriculum release at publish time. A non-existent ID is not silently
  corrected; the reviewer/detail surfaces still show it as entered.
- No new metadata versioning beyond the existing share revision model.
- No production data, real account, package install, commit, push, or deploy.
