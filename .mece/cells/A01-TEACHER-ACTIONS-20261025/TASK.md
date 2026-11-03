# A01-TEACHER-ACTIONS-20261025

## Goal

Implement only A01 '교사 통합 처리 목록' on the existing teacher dashboard.

Add one '지금 처리할 일' area without removing existing dashboard graphs/statistics. It has five categories (채점 대기, 미제출, 일반 과제 확인, 동료 피드백 검토, 도움 요청), one unified list, and category count/filter controls. Every item opens an existing processing screen with the correct class/assignment/task context.

## Approved file scope

- `학생용_프로그램/essay.js`
- `학생용_프로그램/essay-extra.js` only for the existing report's read-only help-request detail
- `학생용_프로그램/essay.css`
- `.mece/WAVE.md` and this cell's records
- No test files, no test runs (user explicitly prohibited automatic test addition/execution)
- No server API, database, authentication, deployment, or package changes

## Data sources verified

- `submissions?assignment_id=` — existing submitted/missing/grading statuses for active accessible assignments.
- `general-tasks?class_id=` — existing `stats.completed` (student completed, teacher confirmation pending); teacher verification requires `grade`.
- `peer-reviews-teacher?assignment_id=&status=pending_review` — existing pending peer-review records; requires assignment `grade`.
- `reflections-summary?assignment_id=` — existing latest self-reflection per student; `need_help_count` and `items[].understanding === 'need_help'`; requires assignment `read`.
- Do not use `analyze` for grading/missing/general-task/peer-review/help categories.
- Dashboard only displays counts/context; no student names or answer text. The existing assignment report may display help detail because it is an existing protected processing screen.

## Required behavior

- Add a single list with category count/filter controls; no five large panels.
- Sort overdue first, then near due, then oldest waiting; no invented urgency without due/wait data.
- Limit initial row count with a more control; all rows have exact existing targets.
- Preserve the existing summary, graphs, links, login, permissions, and toolkit behavior.
- Distinguish loading, no items, actual zero, unavailable permission, partial failure, and total failure.
- Keyboard-accessible filters and rows; responsive without horizontal overflow.
- Do not create new grading/approval/mark-resolved actions.
- If any out-of-scope API/data change would be required, stop and report instead of implementing it.

## Verification constraint

User explicitly prohibited adding or running automated tests. Perform static review only and record a manual verification checklist in `REPORT.md`.
