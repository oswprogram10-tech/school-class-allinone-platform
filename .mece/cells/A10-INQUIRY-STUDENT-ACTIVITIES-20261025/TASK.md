# A10 — 학생 홈의 배정된 탐구 활동 표시 및 바로 열기

Date: 2026-10-25
Cell: `A10-INQUIRY-STUDENT-ACTIVITIES-20261025`
Status: implementation and synthetic verification complete; not committed or deployed.

## Goal

Close A02's deferred inquiry-card item. Only a signed-in student who is actually
assigned to an activity through `inquiry_group_members` may see that activity on
the student home and open it directly. A join code being active is not enough,
and a class's full activity list must never be returned.

## Required server rules

- Derive the student ID from the authenticated session; never trust a
  request-supplied `student_id`.
- Require the student role, an active account, active class membership, and an
  actual activity assignment through an active group in the same activity.
- Handle deleted, finished, paused, waiting, and in-progress activities, plus
  inactive memberships/groups/classes, without confusing activity status with
  individual completion.
- Return only activity ID, class ID, title, and display state. Never return entry
  codes, other students, group records, personal reflections, inquiry body, or
  settings.
- Dedupe to one card per activity.
- Expose the same read-only contract from local and cloud backends. No schema
  addition.

## Required student UI

- Add inquiry cards to the existing `학생용_프로그램/essay.js` student home.
- Preserve `지금 할 일`, `완료한 활동`, `전체 활동`, and independent per-source
  failure handling. An inquiry failure must not become zero activities or hide
  other cards.
- Do not invent a due date. Do not classify an inquiry as completed without
  trustworthy per-student completion data.
- Open `inquiry.html?activity_id=<id>` without a code in the URL and without
  re-running code joining.
- `학생용_프로그램/inquiry.js` must handle `activity_id`, call the existing
  student workspace API, rely on server re-authorization, and resume the same
  activity after the existing login flow. Keep code joining unchanged.

## Verification

Synthetic local/cloud permissions, dedupe, status display, home cards/filters/
empty/error/direct link, tampered `activity_id`, and existing code-join/A02
regressions. Run syntax and whitespace checks.

## Out of scope / prohibited

No production data, real accounts, package installs, schema additions, commits,
pushes, merges, or deploys. Preserve A01/A02/A06/A08/A09 and teacher screens.
