# A01-TEACHER-ACTIONS-20261025 report

Status: implementation complete for static review. No automated tests were added or executed, per the user's instruction.

## Scope

Implemented only A01, the teacher's integrated processing list. The existing dashboard summary, assignment graph, learning results, readiness, feature links, toolkit action, navigation, login, and all prior uncommitted work are preserved. No new top-level menu was added. A02 and later recommendations were not implemented.

No server API, database schema, authentication, deployment, package, or production-data changes were made.

## Verified data sources

| Category | Source | Fields used | Permission used |
|---|---|---|---|
| 채점 대기 | Existing `submissions?assignment_id=` for active accessible assignments | target roster, `submission_status`, `grading_status`, `submitted_at` | `grade` for owner/full-grade classes; no `analyze` |
| 미제출 | Same active assignment submission reports | target roster minus `submitted`/`resubmission_complete` | `read` |
| 일반 과제 확인 | Existing `general-tasks?class_id=` | published task, `stats.completed` (student completed, awaiting teacher confirmation), title, due date | class `grade` |
| 동료 피드백 검토 | Existing `peer-reviews-teacher?assignment_id=&status=pending_review` | pending review rows, `created_at`, assignment title/due | assignment `grade`; server re-checks |
| 도움 요청 | Existing `reflections-summary?assignment_id=` | latest explicit `understanding === 'need_help'` count and timestamps | assignment `read`; no `analyze` |

The dashboard does not fetch every student's answers or work history. It reuses the existing active-assignment submission reports and scoped summary endpoints. Only counts, class/activity names, due/wait timestamps, and target identifiers are displayed in the processing list.

## UI behavior

- Added `지금 처리할 일` after the existing summary card and before the assignment graph.
- One unified list; no five large panels.
- Category filters: `전체`, `채점 대기`, `미제출`, `일반 과제 확인`, `동료 피드백 검토`, `도움 요청`.
- Filter buttons show actual counts or `권한 없음` / `확인 실패`; failed/unavailable categories never become `0`.
- Rows show class, task/activity title, pending count, and due/wait information.
- Sort order:
  1. overdue due dates,
  2. upcoming due dates (nearest first),
  3. no due date but known wait time (oldest first),
  4. no due/wait information.
- Initial display is limited to 6 rows; `더 보기` expands only rows with exact existing targets.
- Rows are native buttons; filters are keyboard-accessible and expose `aria-pressed`.
- The row action for grading/missing opens the existing report with the relevant `pending`/`missing` filter.
- General-task rows open the existing `openTaskRecordsModal` confirmation screen.
- Peer-review rows open the existing assignment report, where the existing peer-review moderation panel is available.
- Help-request rows open the existing assignment report. A read-only help-request card was added to that existing report using `reflections-summary`; it displays only explicit `need_help` records, never other free-text reflections.
- No new grading, approval, resolution, or other workflow action was added.

## State handling

- Loading is shown inside the action card.
- A category is `available: false` when no accessible class has the required action permission; it is shown as `권한 없음`, not 0.
- Category API failures are tracked separately. If another category succeeds, its rows remain visible; the failed category shows `확인 실패` and a retry control.
- Partial failures show the known count plus a warning.
- Actual zero counts are shown as 0 when the category was successfully checked.
- If no items exist in successfully checked categories, the area says `지금 처리할 일이 없습니다.`
- `다시 확인` is available when a category failed or no action permission is available.

## Important limitations / design choices

- Scope is the **currently active assignments** plus published general tasks. Closed/ended historical work is not included; the card explicitly says this. This matches the existing dashboard's current-work scope and avoids silently treating historical work as current.
- For grading, the dashboard only includes owner classes or co-teacher classes with full-subject grade permission. A co-teacher with subject-restricted grade permission is not guessed from the assignment title; their grading category is conservatively omitted rather than exposing an unverified count. Peer-review rows still rely on the existing server-side `assignment_access(..., 'grade')` check.
- General-task rows use the existing aggregate `stats.completed`. When a task has no due date, no fabricated wait duration is shown.
- Peer/help counts are derived from existing scoped endpoints. The dashboard does not render student names, answer text, peer feedback text, or reflection notes; those remain in the existing report/detail screens under existing permissions.
- Help detail is an extension of the existing assignment report, not a new top-level screen or action.
- No unified summary endpoint was added because the existing scoped endpoints cover the required sources without changing server authorization or response contracts. This avoids local/cloud contract divergence.
- No `analyze` permission is used for any A01 category.

## Changed files

- `학생용_프로그램/essay.js`
- `학생용_프로그램/essay-extra.js`
- `학생용_프로그램/essay.css`
- `.mece/cells/A01-TEACHER-ACTIONS-20261025/TASK.md`
- `.mece/cells/A01-TEACHER-ACTIONS-20261025/INPUT.txt`
- `.mece/cells/A01-TEACHER-ACTIONS-20261025/REPORT.md`
- `.mece/WAVE.md`

No test files were changed.

## Static verification executed

- `node --check 학생용_프로그램/essay.js` — passed.
- `node --check 학생용_프로그램/essay-extra.js` — passed.
- `git diff --check` — no whitespace errors.
- Inspected the existing endpoint routes, service permission checks, and response shapes before implementing:
  - `general-tasks` requires class read; verification requires grade.
  - `peer-reviews-teacher` requires assignment grade.
  - `reflections-summary` requires assignment read and returns only latest per-student reflection.
  - `submissions` requires assignment read.
- Verified that no `analyze` call was added for the processing categories.

No automated tests or browser tests were run. No runtime/manual browser validation was performed in this task, as requested.

## Manual verification procedure

Use synthetic/local data only:

1. Start the local app with an isolated synthetic database. Sign in as a teacher with one class.
2. Create/publish an active assignment with at least one submitted student, one unsubmitted student, and one submitted but ungraded student.
3. Publish a general task, have a synthetic student mark it completed, and leave it unverified.
4. Create a peer-review task and submit one synthetic peer review so its status is `pending_review`.
5. Submit a student self-reflection with `understanding=need_help`; leave another reflection as `confident`/`confused` to confirm it is not counted.
6. Open the dashboard:
   - `채점 대기` count equals the submitted-but-ungraded answer count.
   - `미제출` count equals the active assignment's target roster minus submitted answers.
   - `일반 과제 확인` equals completed-but-unverified records.
   - `동료 피드백 검토` equals pending-review records.
   - `도움 요청` equals latest explicit `need_help` records only.
7. Check sort order with overdue, near-due, no-due-wait, and no-information items.
8. Select each filter and verify the single list changes without creating additional panels.
9. Click a grading/missing row and confirm the existing report opens with the relevant filter. Click a general-task row and confirm the existing task-records modal. Click peer/help and confirm the existing assignment report shows the existing peer panel/read-only help card.
10. Repeat with a co-teacher:
    - read-only: grading/peer/general should be unavailable, not 0; missing/help may appear only where read permission applies.
    - grade with limited subjects: do not assume full grade access.
11. Temporarily make one existing endpoint fail (without changing persisted data): confirm that category shows `확인 실패`, successful categories remain, and `다시 확인` is available; no failed category shows 0.
12. Check a class with genuinely no pending work: category shows 0; a failed/missing-permission category shows its distinct state.
13. Check 1440px desktop, 768px tablet, and 390px phone widths for horizontal overflow, keyboard-only filter/row use, focus visibility, and readable row wrapping.

## Not verified

- No automated tests or browser tests were run; the project test suites were intentionally not executed.
- No physical school device, school network, cloud-authenticated UI, or production data was used.
- No commit, push, deployment, or branch merge was performed.
