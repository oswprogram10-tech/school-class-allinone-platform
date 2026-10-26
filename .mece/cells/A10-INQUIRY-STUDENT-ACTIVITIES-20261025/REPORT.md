# A10-INQUIRY-STUDENT-ACTIVITIES-20261025 report

Status: implementation and synthetic verification complete. Not committed, pushed,
merged, or deployed. No schema was added and no production data or real account
was used.

## 1. What A02 deferred and how A10 resolves it

A02 added the unified student home for evaluation assignments, general tasks, and
currently running games, but deliberately left inquiry cards out. Its report said
there was no safe student-specific listing endpoint and the approved cell
forbade server API changes; it also warned that class-membership plus
activity-assignment checks would be required.

A10 adds that missing read-only endpoint on both backends and a matching client
path. The deferral is resolved without exposing class-wide activities or relying
on a join code:

- the server derives the student from the authenticated session;
- the student must be active and belong to the activity's active class;
- an actual `inquiry_group_members` (`inquiryGroupMembers`) assignment must exist
  and link to an active group belonging to the same activity;
- only card fields are returned;
- the home opens `inquiry.html?activity_id=<id>` and the existing workspace API
  re-authorizes the activity and group on every open.

## 2. Local and cloud response contract

Endpoint (same name and shape on both backends):

```http
GET /api/inquiry/student-activities
```

Authentication: the existing student session cookie. No `student_id`, `class_id`,
`activity_id`, or `code` query parameter is accepted or trusted for identity.

Success:

```json
{
  "activities": [
    {
      "id": "inq_...",
      "class_id": "class_...",
      "title": "빛과 렌즈 모둠 탐구",
      "status": "in_progress"
    }
  ]
}
```

- `status` is the real activity status: `waiting`, `in_progress`, `paused`, or
  `finished`.
- No `entry_code`, `code_active`, teacher ID, learning goal, guide, settings,
  groups, members, notes, cards, reflections, or body is returned.
- Ordering is in-progress, waiting, paused, finished, then newest first.
- Deleted activities have no row/document and therefore do not appear.
- Non-students receive 403; no valid session receives 401; inactive student
  accounts receive 401 on-premise and 403 in the cloud.
- A student with no assignment receives `{"activities": []}` rather than an
  error.

## 3. Server implementation

### Local (`서버/inquiry_service.py`, `서버/inquiry_api.py`)

`InquiryService.list_student_activities(actor)`:

- loads `users` with `status='active'` and requires `role='student'`;
- selects memberships for that student joined to `inquiry_activities`,
  `classes`, active `class_members`, and active `users`;
- requires `classes.status='active'`;
- requires `EXISTS` an `inquiry_groups` row for the same activity linked by
  `group_id`, `home_group_id`, or `expert_group_id`, with a non-inactive status;
- returns `DISTINCT` activity ID/class/title/status and never reads the entry
  code or inquiry content.

The existing authenticated dispatcher now handles

```text
GET /api/inquiry/student-activities
```

before the teacher routes and wraps the result as `{"activities": [...]}`.

Local membership is unique per `(activity_id, student_id)`, so the database
already prevents two local links for one activity; the query also uses
`DISTINCT` for legacy/corrupt rows.

### Cloud (`cloud/inquiry_service.py`, `cloud/inquiry_routes.py`)

`CloudInquiryService.list_student_activities(actor)`:

- requires an actor ID and `role='student'`, rejects an explicitly inactive
  `students/{id}` document, and relies on the identity session for active login;
- streams `inquiryGroupMembers` by the session `student_id`;
- for each membership, verifies the activity still exists and is not archived,
  the class exists and is not inactive, and an active `classMemberships`
  document exists for `class_id__student_id`;
- verifies at least one linked group (`group_id`, `home_group_id`,
  `expert_group_id`) exists, belongs to that activity, and is not `inactive`;
- deduplicates by activity ID in memory and returns only the four card fields.

The cloud route returns the same `{"activities": [...]}` wrapper. This is a
read-only addition; neither backend writes during the listing.

## 4. Student home behavior (`학생용_프로그램/essay.js`)

`sourceErrors` now has `tasks`, `games`, and `inquiry`. All three sources load
with `Promise.allSettled`, so one failure cannot erase the others.

| Activity status | Card state text | `지금 할 일` | `완료한 활동` | `전체 활동` |
|---|---|---|---|---|
| `in_progress` | 지금 참여할 수 있어요 | shown | never | shown |
| `waiting` | 아직 시작하지 않았어요 | excluded (like a scheduled assignment) | never | shown |
| `paused` | 일시 정지된 활동이에요 | excluded | never | shown |
| `finished` | 끝난 활동이에요 | excluded | never | shown |

- `complete` is always `false`. There is no trustworthy per-student inquiry
  completion source, so activity status is never presented as completion.
- No due date is shown or invented, even if a response carries an unexpected
  `due_at`; the synthetic UI test covers this.
- Inquiry cards are keyed by student and activity and deduplicated client-side
  as well as server-side.
- The button navigates to `inquiry.html?activity_id=<encoded id>`. No entry code
  is placed in the URL and no join request is made.
- Inquiry failure leaves tasks/games cards visible, renders a partial-source
  warning with the inquiry-specific message, and shows `확인된 활동이 없어요.`
  (not `아직 배정된 활동이 없어요.`) when no other confirmed card exists.
- Existing retry, empty, high-contrast, and responsive card styles are reused;
  `essay.css` did not need a new style.

## 5. Direct entry (`학생용_프로그램/inquiry.js`)

- `init()` reads `activity_id` first. If present, it calls
  `attemptActivity(id)`, which loads
  `/api/inquiry/workspace?activity_id=<encoded id>` through the existing student
  workspace API.
- `activity_id` takes precedence over a `code` parameter, so a crafted URL cannot
  combine a direct-open attempt with a code join.
- On 401 the existing student login form/prompt is shown. After a successful
  login, the same URL's `activity_id` is resumed; the page is not arbitrarily
  reloaded and no code join is attempted.
- On 403 (not assigned, wrong group, inactive membership) the server message is
  shown and the workspace stays closed. The client performs no permission
  decision of its own.
- The existing `code=` auto-join path and the join form are unchanged. Login,
  QR entry, and the logout flow were not modified.
- `loadWorkspace()` now rethrows after showing the server message so direct entry
  can distinguish 401 from denial and avoid revealing the workspace on failure.
  Existing callers still show the same notice text and all other calls are inside
  `try/catch`; the asynchronous upload `xhr.onload` refresh is wrapped locally so
  a failed refresh after a successful upload cannot become an unhandled
  rejection.

## 6. Synthetic verification

Executed from the repository root:

| Command | Result |
|---|---|
| `python -B -m unittest discover -s tests -p "test_inquiry_workflow.py"` | 22 passed |
| `python -B -m unittest discover -s tests -p "test_firebase_inquiry.py"` | 20 passed |
| `python -B -m unittest discover -s tests -p "test_jigsaw_inquiry.py"` | 9 passed |
| `python -B -m unittest discover -s tests -p "test_essay_assets.py"` | 5 passed |
| `node --test tests/test_student_inquiry_home.js tests/test_inquiry_student_entry.js` | 7 passed |
| `node --test tests/test_essay_browser.js` | 28 passed |
| `node --check` on `essay.js` and `inquiry.js` | passed |
| Python AST parse on the four changed Python files | passed |
| `git diff --check` | clean except line-ending notices |

Coverage added or extended:

- Local service: assigned student sees own activity; another assigned student
  sees only theirs; teacher and unknown session are rejected; unassigned
  activity, inactive membership, inactive account, inactive group, inactive
  class, and deleted activity are excluded; paused/finished/waiting statuses are
  returned truthfully; response keys are exactly the four card fields.
- Local HTTP dispatch: `student-activities` returns the wrapper, rejects a
  teacher and anonymous request, and a tampered `activity_id` or foreign
  `group_id` on `workspace` is denied.
- Cloud service: the same permission matrix, duplicate legacy membership dedupe,
  inactive class hide/restore, and no field leakage.
- Cloud HTTP: authenticated card response, teacher/anonymous denial, and a
  tampered `activity_id` workspace denial.
- Student home UI: four inquiry states, no due date, `now`/`done`/`all` filters,
  no completion implication, code-free direct link, response dedupe, inquiry
  failure with other cards, failure-only empty wording, and clean empty state.
- Inquiry entry UI: direct `activity_id` uses the workspace API only; 401 shows
  the login prompt; 403 keeps the workspace closed; login resumes the same ID;
  the existing `code=` join path still posts the same join payload.

The pre-existing unrelated failure in `tests/test_cloud_games_runtime.js`
(`rewriteHtml` arity) was not run or modified.

## 7. Files changed by A10

- `서버/inquiry_service.py` — student-assigned listing.
- `서버/inquiry_api.py` — authenticated GET route.
- `cloud/inquiry_service.py` — mirrored listing and authorization.
- `cloud/inquiry_routes.py` — authenticated GET route.
- `학생용_프로그램/essay.js` — inquiry source, cards, status mapping, filters,
  independent failure handling, direct link.
- `학생용_프로그램/inquiry.js` — `activity_id` entry, login resume, workspace
  rethrow; code join preserved.
- `tests/test_inquiry_workflow.py` — local service and route coverage.
- `tests/test_firebase_inquiry.py` — cloud service and HTTP coverage.
- `tests/test_student_inquiry_home.js` — new student-home UI harness/tests.
- `tests/test_inquiry_student_entry.js` — new inquiry-entry UI tests.
- `.mece/cells/A10-INQUIRY-STUDENT-ACTIVITIES-20261025/{TASK.md,INPUT.txt,REPORT.md}`.
- `.mece/WAVE.md`, `.mece/SYNTHESIS.md`.

`essay.css` was not changed; existing card, warning, empty, high-contrast, and
mobile rules already cover the new `inquiry` kind.

## 8. Known limits

- Verification is synthetic: no live Firebase/Cloud Run, production data, real
  account, physical device, or real browser session.
- Cloud listing performs a few document reads per membership. It is scoped to
  one student and was not load-tested.
- Local duplicate memberships cannot be inserted because of the existing unique
  constraint; duplicate handling is regression-tested in the cloud fake and the
  local query still uses `DISTINCT`.
- Finished and paused cards remain openable for review. The activity status is
  shown as-is; no student completion claim is made.
- No notification is added. The home refreshes on load or through the existing
  `활동 새로고침` button.
- The unrelated `tests/test_cloud_games_runtime.js` arity failure remains as
  before and was not touched.
