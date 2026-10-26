# A15-PUBLISHER-METADATA-20261025

## Scope
Let publishers enter estimated time, exact standard IDs, devices and materials on
the existing problem/game publish/edit screen. Keep `미기록` distinct from
`필요 없음`, and keep author input separate from reviewer-confirmed evidence.

## Owned files
- `cloud/marketplace.py`
- `cloud/learning_extensions.py` (share save path if needed)
- `cloud/site/marketplace.js`
- `tests/test_marketplace.py`

## Rules
- No defaults invented for missing metadata; missing stays `미기록`.
- An explicit empty device/material list means `필요 없음`.
- A publisher cannot set review status; reviewer evidence requires an authorized
  reviewer, time, and basis.
- Existing search, detail and pagination keep working.
