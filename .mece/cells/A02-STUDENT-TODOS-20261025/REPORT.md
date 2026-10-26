# A02-STUDENT-TODOS-20261025 report

Status: implementation complete for static review. No automated tests or browser tests were added or executed, per the user's instruction.

## Scope

Implemented only A02 on the existing student home. The existing heading, answer screen path, assignment cards' `data-assignment-id`, answer/submission recovery, general-task/announcement utility path, navigation guards, and all prior cells are preserved. A01, the teacher dashboard, game engines, marketplace, student authentication, and QR flows were not modified.

No server API, database schema, authentication, game-assignment, inquiry-assignment, or deployment changes were made.

## Student activity data sources and state mapping

| Activity | Source | Fields / state used | Existing destination |
|---|---|---|---|
| 평가 과제 | Existing `assignments` student API | `state`, `submission_status`, `grading_status`, `due_at`, title | `studentAnswer()` / existing answer and feedback screen |
| 일반 과제 | Existing `general-tasks` student API | `record.status`, title, `due_at`, `revision_note` presence | Existing `studentTasksView` via the utility panel |
| 게임 활동 | Existing `/api/games/participation` | running-game entries returned for the authenticated student/class | Existing `game-entry.html` with `game_id`/`class_id`; existing ticket/auth path |
| 탐구 활동 | No safe student-specific listing endpoint found | — | Existing `inquiry.html` menu path remains; not represented as an assigned activity |
| 알림장 | Existing `studentTasksView` | Existing read/acknowledgement flow | Preserved in the existing general-task/announcement screen; not counted as a task |

### Evaluation assignment states

- No submission status: `아직 하지 않았어요` → write an answer.
- Draft: `쓰는 중이에요` → continue the draft.
- `revision_allowed`: `다시 고칠 수 있어요` → revise using teacher guidance.
- Submitted: completed filter; `제출했어요`; if `grading_status === published`, show published feedback, otherwise `선생님 확인을 기다려요`.\n- Resubmission complete: completed filter; explicitly `다시 제출했어요` so it is not conflated with a first submission.
- Scheduled: `아직 시작하지 않았어요`; no invented urgency. Scheduled assignments remain visible in `전체 활동` but are excluded from `지금 할 일` until they start.
- Closed/ended without a submission: kept in `전체 활동` as `마감된 과제예요`, not presented as a current todo.
- The action button always opens the existing answer/feedback screen.

### General-task states

- `assigned`: current; `아직 하지 않았어요` → existing task screen.
- `needs_revision`: current; `다시 해야 해요` → existing task screen.
- `completed`: completed filter; `선생님 확인을 기다려요`.
- `verified`: completed filter; `다 했어요`.
- `exempted` and `cancelled`: omitted from current and completed activities.
- The home only opens the existing task screen; it does not add a new completion/approval action.
- Announcements stay in the existing task/announcement screen and are not counted as activities.

### Game state

- Only entries returned by the existing authenticated `/api/games/participation` endpoint are shown.
- The all-games catalog, teacher console, installed-game catalog, and inferential game assignments are not used.
- A game is shown as `지금 참여할 수 있어요`; no fake completion state or due date.
- The button opens the existing `game-entry.html`; the existing student auth, participation check, room/ticket flow, and engine access remain authoritative.

## Inquiry activity limitation

`inquiry` exposes code-based joining and workspace APIs, but no endpoint that safely lists **currently assigned inquiry activities for the authenticated student**. `list_activities` is teacher-only. Showing the inquiry catalog or guessing assignments would violate the requested boundary, so no inquiry activity cards were fabricated.

The existing student navigation path to `inquiry.html` remains unchanged. A minimal safe next step would require a read-only student-assigned inquiry activity endpoint with class-membership and activity-assignment checks; that is **not implemented** in this task and leaves the inquiry portion of A02's completion criteria unmet.

## Unified home behavior

- Existing heading retained: `오늘의 과제·학습 기록`.
- One activity list, with `지금 할 일`, `완료한 활동`, and `전체 활동` filters. `전체 활동` remains the default so existing direct answer access (including submitted answers after reload) is not hidden.
- Current activities are sorted before completed activities; the `완료한 활동` filter provides the separate completed view.
- Activity cards show:
  - kind and title;
  - plain-text current state;
  - actual due date only when present;
  - an elementary-friendly next action;
  - one existing-screen button.
- Deduplication uses the authenticated student's ID plus a source-specific stable activity ID:
  - `<student_id>:assignment:<id>`
  - `<student_id>:general:<id>`
  - `<student_id>:game:<id>`
- This prevents duplicates within the current student's unified list; the source prefix keeps different activity types from colliding.
- The home does not mark anything complete just by opening it.
- No score/rank, penalty, streak, or urgency is added.
- The status is always written as text; color is not the sole status indicator.

## Loading, empty, and error states

- Assignment cards can render immediately from the already-loaded student assignment list.
- General tasks and game participation load in parallel; while loading, the summary says it is checking general tasks and games.
- A general-task source failure and a game source failure are tracked independently.
- If one source fails, activity cards from the other source remain visible, with `일부 활동을 확인하지 못했어요`, a source-specific warning, and `다시 확인`; it is not shown as zero/no activity.
- If both fail, the summary says `일반 과제와 게임 정보를 모두 확인하지 못했어요`; confirmed assignment cards remain, and the UI does not claim completion or no activity.
- A successfully checked empty source contributes to the normal empty state:
  - current: `지금 할 일이 없어요.`
  - completed: `완료한 활동이 아직 없어요.`
  - all: `아직 배정된 활동이 없어요.`
- When no activity is visible but a source failed, the message depends on the filter: `확인된 지금 할 일이 없어요.`, `확인된 완료 활동이 없어요.`, or `확인된 활동이 없어요.` plus the failure warning. A failed source is never presented as a normal zero result.
- The existing answer/task/game routes are opened only through existing navigation functions; `beforeNavigate`, `cleanup`, and answer save/submission recovery are untouched.

## Responsive and interaction design

- Activity cards use a responsive grid (`minmax(255px, 1fr)`), collapsing to one column below 600px.
- Filter and action controls are native form/browser controls, keyboard accessible, and have 44px targets through the existing app rules.
- No essential action is hover-only.
- High-contrast styles cover the new activity cards and warnings.
- The home's existing utility buttons (privacy, general tasks/announcements, portfolio, view settings) and diagnostic student section remain available.
- The new styles use the existing light-gray canvas, white surfaces, restrained accent, and borders.

## Changed files

- `학생용_프로그램/essay.js`
- `학생용_프로그램/essay.css`
- `.mece/cells/A02-STUDENT-TODOS-20261025/TASK.md`
- `.mece/cells/A02-STUDENT-TODOS-20261025/INPUT.txt`
- `.mece/cells/A02-STUDENT-TODOS-20261025/REPORT.md`
- `.mece/WAVE.md`

No test files were changed. `essay-extra.js` was not modified.

## Verification actually performed

Static review and syntax/whitespace checks only:

- `node --check 학생용_프로그램/essay.js` — passed.
- `node --check 학생용_프로그램/essay-extra.js` — passed (unchanged, checked for surrounding compatibility).
- `git diff --check` — no whitespace errors.
- Reviewed existing routes, permission checks, and response fields before using them:
  - student `assignments` response;
  - student `general-tasks` response and record states;
  - `/api/games/participation` authenticated running-game response;
  - inquiry API surface; confirmed no safe student-assigned list endpoint.
- Confirmed no backward dependency on A01 code or teacher-only changes.
- No automated test suite, Playwright script, or browser run was executed.

## Manual verification checklist

Use synthetic/local data only:

1. Create a synthetic student membership and one active class.
2. Create evaluation assignments in each state: no submission, draft, submitted awaiting grading, submitted with published feedback, revision allowed, scheduled, and closed/ended without submission.
3. Create general tasks with assigned, needs_revision, completed, verified, exempted, and cancelled records.
4. Start a running class game that the student's class is authorized to join.
5. Create an inquiry activity with a join code but no student-assignment list; confirm the home does not invent an inquiry card; confirm the existing inquiry navigation still works.
6. Sign in as the synthetic student and open the existing home:
   - the default `전체 활동` view shows current items first, then completed items;
   - a scheduled assignment (`아직 시작하지 않았어요`) appears in `전체 활동` but not in `지금 할 일`;
   - selecting `지금 할 일` shows current assignments, assigned/needs-revision general tasks, and running games;
   - `완료한 활동` contains submitted/resubmission-complete assignments and completed/verified general tasks; this classification is unchanged by the scheduled-assignment filter;
   - exempted/cancelled general tasks do not appear;
   - announcements are not counted and remain available through the existing task/announcement screen.
7. Verify each card's status, due date, next action, and button target:
   - assignment opens `studentAnswer`;
   - general task opens the existing task screen;
   - game opens `game-entry.html` and preserves existing student participation auth.
8. Verify no duplicate cards for repeated data IDs and no fake due dates.
9. Simulate general-task API failure while game/assignment data succeeds, then the reverse. Confirm successful cards remain and the failed source is marked, not shown as zero/complete.
10. Verify the empty states for a student with no current activities and a student with only completed activities.
11. Check widths around 1440px, 768px, and 390px for horizontal overflow, readable card wrapping, keyboard focus, touch-sized buttons, and no hover-only action.
12. Confirm the student answer page still autosaves, submits, handles reauthentication, and uses existing `beforeNavigate`/`cleanup` after navigating from the new home.
13. Confirm A01 and teacher dashboard files were not modified.

## Limits

- Inquiry assigned/current activity listing is not implemented because the existing API surface has no safe student-specific list. The existing inquiry navigation remains; this is an unfulfilled A02 activity type.
- No physical school device, school network, production account, or authenticated cloud UI was tested.
- No automated tests or browser tests were run. No commit, push, merge, deployment, or package installation was performed.
- `.mece/Run-Cell.ps1` is absent in this checkout; work was recorded directly in this cell without deleting or bypassing any other project file.
