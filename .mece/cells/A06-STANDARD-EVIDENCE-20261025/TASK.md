# A06-STANDARD-EVIDENCE-20261025

## Goal

Implement only A06: replace the placeholder achievement-standard (성취기준) rows in the
teacher learning-analysis screen with real, evidence-based aggregation, and show it in the
existing screen.

The learning-analysis screen previously reported standards that were fabricated from the
teacher's curriculum release list (`assessed: True`, `assignment_count: 1`), regardless of
whether any assignment actually used the standard or any student submitted work.

A06 aggregates every achievement standard that is actually referenced by a real class
assignment, using only real assignment/submission/grading records, and presents the counts in
the existing learning-analysis view (`statisticsView()`). No new top-level menu.

## Approved file scope

- `cloud/learning_extensions.py` (the `get_learning_analysis` standards block)
- `서버/essay_stage2.py` (the `learning_analysis` standards block)
- `학생용_프로그램/essay-extra.js` (`statisticsView()` + new standards card)
- Related synthetic tests: `tests/test_essay_stage2.py`, `tests/test_firebase_learning_extensions.py`,
  `tests/test_firebase_cloud_ui.js`
- `.mece/WAVE.md`, `.mece/SYNTHESIS.md`, and this cell's records
- No other product files; no A01/A02/marketplace behavior changes

## Data-grounding rules (must hold)

- Standard linkage comes from the **saved snapshot on the assignment** (`snapshot.learning.standards`
  in cloud; `problem_learning_specs.document` in local), not from guessing against the live catalog.
- Never mix the `standards` and `curriculumStandards` collections. A06 uses `curriculumStandards`
  (teacher-owned, reviewed) only. `standards` is a legacy/shared catalog and is not consulted.
- Only the analyzing teacher's own, non-archived standards whose release is also owned and
  non-archived are eligible. Another teacher's standard linked into the class is never counted.
- Draft and archived assignments are not evidence. An assignment that links a standard but is
  `draft` contributes `assignment_count = 0` for that standard (the link is still shown).
- Only current submissions count. `revision_allowed` and previous-version grading are not
  "evaluation complete" and are not submitted evidence.
- No answer bodies, student names, or self-reflection notes in class-level aggregates.
- No field is fabricated: no `assessed`, no invented due date, no learning-level claim.

## Approved output fields (per standard)

`id`, `code`, `body`, `subject`, `grade_band`, `content_area`, `assignment_count`,
`submitted_count`, `evaluated_count`, `published_count`, `latest_submitted_at`,
`latest_evaluated_at`, `status`, `status_label`.

Statuses: `unlinked` 미연결·미평가, `awaiting_response` 과제 배정·응답 대기,
`pending_review` 응답 제출·교사 확인 전, `evaluated` 교사 평가 기록 있음.

## UI requirements

- Extend the existing `statisticsView()`; do not add a top-level menu.
- Clearly state that the date/student filters apply to the score records only, and that the
  standard aggregation is a class-wide cumulative total unaffected by those filters.
- Show loading, error, and legitimate empty states distinctly.
- Only link to an existing assignment/answer screen if a safe standard-scoped path exists;
  otherwise add no button and record why in the report.

## Permission / flow constraints

- Keep the existing class `analyze` permission check and roster requirement.
- Keep ownership/membership checks and all existing answer/grading flows unchanged.
- Align the cloud and local learning-analysis behavior contracts.

## Limits

- No DB schema migration, production data access/change, external service calls, package installs,
  deploy, push, commit, or merge.
- Verification uses synthetic tests only; run only the tests related to the changed scope.
