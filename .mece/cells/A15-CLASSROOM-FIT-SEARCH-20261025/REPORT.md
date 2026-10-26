# A15-CLASSROOM-FIT-SEARCH-20261025 report

Status: implementation and synthetic verification complete. Not committed,
pushed, merged or deployed. No production data or real account was used.

## 1. Existing search and the gap

`MarketplaceService.search` already supported type, free text, subject, grade,
question type, bundle, game category/runtime, readiness, cursor paging, and
stable (published_at, id) watermarks. It had no standard-level, duration,
device/material or review-evidence conditions, and share rows had no common
fit payload.

## 2. Implemented fit model

`cloud/marketplace.py` now builds a `fit` object for each problem, static game
and server game row and detail:

```json
{
  "standards": [{"id": "...", "code": "6과01-01"}],
  "standard_ids": ["..."],
  "standard_codes": ["6과01-01"],
  "estimated_minutes": 20,
  "duration_bucket": "under20",
  "required_devices": ["태블릿"],
  "required_materials": [],
  "devices_recorded": true,
  "materials_recorded": true,
  "review": {
    "status": "reviewed",
    "basis": "publish_and_learning_review",
    "checks": {"publish_review": "complete", "learning_review": "complete"},
    "history": [{"action": "rights_confirmed", "at": "..."}],
    "history_count": 1,
    "last_reviewed_at": "..."
  }
}
```

Sources are existing stored fields only:

- standards: `problemShares.package.learning_spec.standards` (single problem or
  `think-grow-problem-bundle/v1` items), plus legacy flat `standard_ids`;
- duration: `estimated_minutes` / `duration_minutes`;
- devices/materials: `required_devices` / `required_materials`;
- review: explicit `review_status` when present, otherwise evidence from
  `rights_confirmed` + `privacy_reviewed` (problem publish checks), each
  problem's `learning_spec.review` flags against `REVIEW_KEYS`, game
  `source_type` approval, and existing `review_history` / timestamp fields.

Review status values: `reviewed`, `approved`, `partial`, `unreviewed`,
`rejected`, `revoked`, `unknown`. `partial` covers "publish checks passed but
the learning review is missing/incomplete" and "review is still pending".
`unknown` means no usable evidence was recorded. The response always includes
`basis` and `checks`, so the UI does not turn a partial check into a claim of
full review.

## 3. Search contract

New query parameters, validated against fixed vocabularies:

| parameter | accepted values |
|---|---|
| `standard` | stored standard ID or code, exact match, <= 100 chars |
| `duration` | `""`, `unknown`, `under20`, `20to40`, `over40` |
| `device` | a recorded device label or `unknown` |
| `material` | a recorded material label or `unknown` |
| `review` | `""`, `reviewed`, `not_reviewed`, `unknown` |

Semantics:

- `unknown` matches only rows where the field was not recorded (`None`).
- A recorded empty list means "none required" and does **not** match `unknown`.
- A known-value filter never matches a missing value.
- Standard matching is exact by ID or code, case-insensitive; substring search
  still belongs to `q`, not `standard`.
- Filters compose with all existing filters and cursor pagination.
- Invalid duration/review values return 400 `INVALID_REQUEST`.

`item` detail responses include the same `fit` payload, so the detail view and
collection snapshots agree.

## 4. UI

`marketplace.html` adds a second filter row (성취기준, 소요 시간, 기기, 준비물,
검토 상태) whose values are mirrored in the URL hash. Cards show fit chips for
duration, standard count, review status and device/material recording state.
Unknown values are rendered as `미기록`, never as a guessed value. The detail
dialog adds a `수업 적합 정보` table with standards, minutes, devices,
materials, review status/basis, latest review date, review history and an
explicit reminder to check content before classroom use.

## 5. Verification

`tests/test_marketplace.py` 47 OK, including:

- exact standard ID and code matching, and rejection of a prefix;
- `under20` / `20to40` / `unknown` duration buckets;
- device/material known values, recorded-empty vs unknown, and no match for
  missing values under a known-value filter;
- `reviewed` / `not_reviewed` / `unknown` review filters;
- invalid duration/review values rejected without breaking other filters;
- fit payload on search rows and detail;
- all pre-existing search/pagination/report/download tests still pass.

Also: `node --check cloud/site/marketplace.js`, `py_compile`, backup suites
(24 + 43 OK), and `test_firebase_learning_extensions.py` 45 OK.

## 6. Limits and deferred items

- The marketplace has no authoring form for duration/devices/materials. Values
  are exposed only when a share already stores them; this cell deliberately
  did not invent defaults or add a schema migration.
- No composite Firestore index was added. Fit filtering is applied to the
  already-bounded per-type scan, so a very large marketplace may page through
  more candidates before filling a page; cursor correctness is preserved.
- Official curriculum content/edition governance is A05 and remains blocked
  (see that cell). This cell only reads stored standard identities.
- No browser or live-Firestore test was run.
