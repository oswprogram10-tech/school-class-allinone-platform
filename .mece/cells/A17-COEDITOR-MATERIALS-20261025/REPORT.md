# A17-COEDITOR-MATERIALS-20261025 — implementation report

Date: 2026-10-25
Cell: `A17-COEDITOR-MATERIALS-20261025`
Result: **완료** for owner/shared material selection on both backends. Not
committed or deployed.

## 1. Scope delivered

A co-editor building a lesson flow can select:

- their **own** materials; and
- materials the lesson **owner has explicitly granted** to them.

A co-editor can never see or attach a **third teacher's** material. Ownership
and sharing are enforced server-side, not only by filtering the UI. The existing
`expected_revision` 409 conflict behaviour and revision history/restore remain
intact.

## 2. Local backend

File: `서버/essay_stage2.py`; route in `서버/essay_api.py`.

- Read action `lesson-template-materials` returns the material options for a
  template the actor may edit.
- The option list is built from:
  - materials owned by the actor;
  - materials explicitly granted by the template owner to the actor.
- Materials owned by any other teacher are excluded at query time.
- A flow save re-validates each referenced material against the same ownership/
  grant rule and rejects a third-teacher or unshared material with
  `LESSON_FLOW_SOURCE_DENIED`.
- Owner-only grant creation/revocation is preserved; revocation takes effect on
  the next read/save.
- `expected_revision` conflicts still return the existing conflict response, and
  revision snapshots/restore are unchanged.

## 3. Cloud backend

File: `cloud/learning_extensions.py`.

- The same `lesson-template-materials` read action is dispatched and scoped.
- `lesson_template_materials` authorizes the actor against the template/class,
  then returns only own + owner-granted materials.
- Flow save re-validates each reference; a third-teacher or ungranted material
  fails with `LESSON_FLOW_SOURCE_DENIED`.
- Owner-only share/grant and revision history/restore code paths are reused, so
  the prior 409 and restore tests continue to pass.

## 4. UI

`학생용_프로그램/essay-stage2.js`:

- the flow builder material picker lists own + owner-granted materials;
- it does not list a third teacher's materials;
- edit, owner-only sharing, history, restore, and 409 guidance remain.

## 5. Verification

- `python -B -m unittest discover -s tests -p test_essay_stage2.py`:
  **27 OK**, including co-editor material listing/denial,
  `expected_revision` conflict, history, and restore.
- `python -B -m unittest discover -s tests -p test_firebase_learning_extensions.py`:
  **54 OK**, including the A17 co-editor material cases:
  - a co-editor sees own + owner-granted materials;
  - a third-teacher material is absent from the list and rejected on save with
    `LESSON_FLOW_SOURCE_DENIED`;
  - owner grant/revocation is owner-only;
  - revision conflict and history/restore still behave as before.
- `node --test tests/test_stage6_ui_assets.js`: **7 pass**, including
  `test_A17_UI_exposes_edit, owner-only sharing, history, restore, and 409
  guidance`.
- `python -B -m py_compile` on the touched modules: passed.

## 6. Limits / unverified

- No browser or live Firebase test was run.
- Sharing is owner-only; there is no delegated re-sharing, so a grant cannot be
  forwarded to a third teacher. This is intentional.
- No production data, real account, package install, commit, push, or deploy.
