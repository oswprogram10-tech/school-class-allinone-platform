# A03-WEEKLY-CALENDAR-20261025 report

Status: implementation and synthetic verification complete. Not committed, pushed,
merged, or deployed. No schema, endpoint, dependency, production data, or real
account was added or used.

## 1. Result

A weekly calendar now exists for both roles inside the existing shells:

- Teacher: `수업하기 → 주간 수업 달력` (`view: 'calendar'`).
- Student: `내 수업 → 주간 일정` (`view: 'calendar'`).

It is a real-data week view, not a timetable grid. It renders only stored
schedule fields and explicitly refuses to fill empty days:

| Source | Field used | Notes |
| --- | --- | --- |
| Evaluation assignment | `starts_at` (과제 시작), `due_at` (과제 마감) | Existing computed `state` is shown as the status label |
| General task | `due_at` (일반 과제 마감) | Teacher rows additionally show the task status |
| Announcement | `published_at` (알림장 게시) | Only `status === 'published'` is placed |

Deliberately not placed:

- inquiry activities and games — neither stores a start/deadline timestamp;
- class timetable, periods, subject slots, or lesson plans — no such model
  exists in the local or cloud backend.

The screen states this in its own copy, so an empty week is not presented as a
complete class schedule.

## 2. Files changed

- `학생용_프로그램/essay.js`
  - `teacherViewMeta.calendar`;
  - teacher nav item under `수업하기`, student nav item under `내 수업`;
  - student render branch for `calendar`, teacher view-map entry for `calendar`;
  - `weeklyCalendarDate`, `weeklyCalendarDayKey`, `weeklyCalendarTime`,
    `weeklyCalendarWeekStart`, `weeklyCalendarRangeLabel`, and
    `weeklyCalendarView`.
- `학생용_프로그램/essay.css`
  - responsive `week-calendar-*` and `week-event-*` styles, legend keys,
    warning/empty/notes styles, and high-contrast overrides.
- `tests/test_week_calendar.js` (new)
  - five synthetic Node tests using the real `essay.js` controller.

No server, cloud service, route, schema, migration, bundle, or package file was
modified for A03.

## 3. Behaviour detail

### Loading

- Assignments: the existing `api('assignments')` call. Teachers receive the
  assignments they can already access; students receive their own visible
  assignments.
- General tasks and announcements:
  - teacher: one `?class_id=`-scoped call per accessible class, merged with
    `Promise.allSettled`;
  - student: the existing unscoped calls, whose server response is already limited
    by active class membership.
- The three sources load independently. A failed source adds a warning and keeps
  the other rows; a failed class is named in the warning.
- A source failure is never converted into "0 events" or an empty week.
- The refresh button re-runs the same load and preserves the selected week.

### Week rendering

- Weeks start Monday; `이전 주`, `이번 주`, and `다음 주` move by seven days.
- Events are filtered to `[week start, week start + 7 days)` in local time.
- Seven day columns are always rendered; days without stored rows say
  `저장된 일정 없음`.
- Rows are sorted by time, then title, and show `HH:MM`, source label, title,
  status, class name when known, and an open button.
- Today is marked; the summary counts total events and each source kind.
- A missing schedule field is counted and reported (`과제 N개`, `일반 과제 N개`,
  `알림장 N개`) rather than discarded silently.

### Existing-screen reuse

- Assignment open: teacher → `render('assignments')`; student → existing
  `studentAnswer()`.
- General tasks / announcements: teacher → `render('tasks')`; student → the
  existing `openUtilityPanel('tasks', …)` student task/announcement view.
- No new detail API or duplicate task/announcement screen was created.

## 4. Verification

Synthetic only; no live Firebase, Cloud Run, browser, or real account.

| Check | Result |
| --- | --- |
| `node --test tests/test_week_calendar.js` | **5 passed / 0 failed** |
| `node --test tests/test_student_inquiry_home.js tests/test_inquiry_student_entry.js` | **7 passed / 0 failed** |
| `node --test tests/test_essay_browser.js` | **28 passed / 0 failed** |
| `node --check 학생용_프로그램/essay.js` | passed |
| `node --check tests/test_week_calendar.js` | passed |
| `git diff --check` on touched text files | no whitespace errors (only Git's CRLF notice) |

The new tests cover:

1. teacher week uses only stored assignment/task/announcement fields, filters a
   next-week event out, skips a draft announcement, dedupes the per-class fetch,
   reports the missing-date assignment, and keeps the exclusion notes;
2. student week shows own task/announcement sources and never calls the
   class-scoped teacher endpoints;
3. week navigation moves the range without inventing events and returns to the
   current week correctly;
4. partial source failure keeps the successful event and shows a warning instead
   of an empty week;
5. complete source failure shows an explicit warning and does not claim an empty
   week.

Test harness note: the fake server filters `general-tasks`/`announcements` by
`class_id`, mirroring the real teacher endpoint, so a per-class fetch cannot
accidentally duplicate rows in the test.

## 5. Known limits and deferred items

- No timetable/period model was added, so the calendar cannot show "3rd period
  science" or a planned weekly timetable. Adding one requires a schema and a
  product decision, not a UI change.
- Inquiry activities and games have no stored schedule timestamps; they remain
  absent until a schedule field exists.
- The teacher view aggregates every accessible class and ignores the toolbar
  class picker by design; per-class filtering would be a later, explicit change.
- No authoring of calendar-only events was added, so all rows remain traceable to
  an existing assignment, task, or announcement.
- No browser, live-backend, timezone-crossing, or daylight-saving runtime test was
  run. Timestamps are rendered with the browser's local timezone.
- No commit, push, merge, deploy, package install, production-data access, or
  real-account test.
