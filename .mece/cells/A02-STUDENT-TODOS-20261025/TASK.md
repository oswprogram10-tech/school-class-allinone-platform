# A02-STUDENT-TODOS-20261025

## Goal

Implement only A02: improve the existing student home into a unified 'now do' view for evaluation assignments, assigned general tasks, currently available games, and any safely verifiable inquiry assignment.

Preserve existing student detail routes, autosave/submission recovery, navigation guards, announcements, and all prior cells (including A01). Do not add a new top-level menu.

## Approved file scope

- `학생용_프로그램/essay.js`
- `학생용_프로그램/essay.css`
- `.mece/WAVE.md` and this cell's records
- No test files, no test execution
- No server API, database, authentication, game engine, login/QR, or A01 changes

## Verified student data paths

- Evaluation assignments: `assignments` (student-specific rows include `state`, `submission_status`, `grading_status`, `due_at`).
- General tasks: `general-tasks` (student-specific rows; `record.status` is assigned/completed/verified/needs_revision/exempted/cancelled).
- Announcements: existing `studentTasksView`; do not count them as tasks.
- Available games: existing `/api/games/participation`; returns only running games available to the authenticated student/class. Link through existing `game-entry.html`; do not use the all-games catalog or teacher console.
- Inquiry: `inquiry` has join-by-code/workspace APIs, but no safe student-specific endpoint that lists assigned/current inquiry activities. Do not guess or display all activities. Existing inquiry navigation remains.

## Required behavior

- One student home with simple filters for current/completed/all.
- Cards show verified kind, title, status, optional due date, next action, and a button to the existing answer/task/game screen.
- Use short elementary-friendly Korean; status conveyed by text, not color/icon alone.
- Do not mark an activity complete by opening the home.
- Distinguish evaluation submission states; distinguish general-task assigned/completed/verified/needs_revision; omit exempted/cancelled tasks from current/completed activities.
- Keep completed activities in a separate filter or collapsible region.
- Deduplicate by activity type + stable ID.
- No invented due date or urgency.
- Preserve announcement read/confirmation flow and do not add announcements to task counts.
- Loading, no activity, partial source failure, and total source failure are distinct; API failure is never shown as zero or complete.
- Reuse existing APIs; avoid a new endpoint and avoid fetching every student's records.
- Preserve `beforeNavigate`, `cleanup`, save/submission recovery, and existing navigation.
- Responsive PC/tablet/laptop; keyboard/touch accessible.

## Limits

- No external packages.
- No automated tests added or run.
- No production data, commit, push, merge, deployment, or package installation.
- If a safe data path is absent, leave that activity type unimplemented and report why. Do not add APIs or game/inquiry assignment features.
