# A04-MULTI-ACTIVITY-LESSON-FLOW-20261025 report

Status: implementation and synthetic verification complete. Not committed, pushed,
merged, or deployed. No package install, production data, real account, or live
backend was used.

## 1. Result

A teacher can now store an ordered multi-activity flow on an existing lesson
template and re-run it in another class. The flow is an optional extension of the
current `lesson_templates` record, not a new lesson system, menu, or scheduling
engine.

Supported step kinds:

- `assignment` — deploy one existing teacher-owned problem to the target class;
- `inquiry` — clone the definition of one existing teacher-owned inquiry activity
  into the target class as a fresh waiting activity;
- `game` — create the existing game reflection assignment, either with an
  existing teacher-owned reflection problem or with the existing generated
  reflection problem.

Sources are referenced, never edited. The original problem, inquiry activity,
game, template sessions, and source class stay unchanged.

## 2. Implemented features

### 2.1 Local backend

- `lesson_templates.flow_json` added to the `CREATE TABLE` definition plus an
  additive `ALTER TABLE ... ADD COLUMN` for existing databases. Schema version was
  not bumped because the change is additive and the existing version checks stay
  meaningful.
- New `lesson_flow_runs` table with
  `UNIQUE(teacher_id, run_key)` and `status`, `draft`, `result_json`, timestamps.
- `LESSON_FLOW_MAX_STEPS = 12`.
- `_parse_lesson_flow` tolerates missing/malformed legacy JSON by treating it as an
  empty flow.
- `_normalize_lesson_flow` validates step kind, label length, source ownership,
  archived problems, optional game reflection problem, duplicate signatures, and
  the step cap.
- `list_lesson_templates` returns `has_flow`; `get_lesson_template` and
  `clone_lesson_template` carry the flow.
- `save_lesson_flow` works only on a teacher-owned, non-builtin template.
- `list_lesson_flow_runs` returns the teacher's latest 20 runs, optionally filtered
  by template.
- `run_lesson_flow` revalidates template, target class assign permission, dates,
  and run key; inserts the ledger row before executing steps; executes each step
  with the existing service contracts; stores per-step results; and returns
  `completed`, `partial`, or `failed`.
- Repeated `(teacher_id, run_key)` returns the stored result with
  `replayed: true`. A unique-index conflict during insert is re-read rather than
  surfacing a raw database error.
- `assign_game_reflection` now accepts additive `draft`, `starts_at`, and `due_at`
  options. Its default remains published, and it reports `assignment_status`.

### 2.2 Local inquiry clone

`clone_activity(actor, activity_id, target_class_id=None)` now:

- verifies the source activity belongs to the teacher;
- when a different target class is supplied, verifies the teacher owns that class;
- clones only the activity definition (title, goal, guide, duration, stages,
  mission/mode/jigsaw configuration) with a fresh entry code and `waiting` status;
- never copies groups, members, roles, notes, reflections, exit tickets, process
  events, or files.

### 2.3 Local API

New actions under the existing essay API:

- `GET lesson-flow-runs?template_id=…`
- `POST lesson-flow-save`
- `POST lesson-flow-run`

No authentication or permission contract was changed.

### 2.4 Cloud backend

`cloud/learning_extensions.py` mirrors the local contract:

- `lesson-flow-runs`, `lesson-flow-save`, `lesson-flow-run` actions and the
  `lessonFlowRuns` collection name;
- optional `inquiry_service_provider` constructor dependency, wired in
  `cloud/service_container.py` to the existing inquiry service;
- `LESSON_FLOW_MAX_STEPS = 12`;
- flow validation/save/list/run and per-step execution;
- `has_flow` in template listings and a normalized `flow` in template detail;
- flow copied by `clone_lesson_template`;
- game reflection assignment accepts `draft`/`starts_at`/`due_at` and reports the
  resulting status while preserving the published default;
- Cloud Firestore is used only through the existing service abstractions.

Idempotency uses a deterministic document id:
`lfr_` + the first 40 hex characters of SHA-256(`teacher_id` + newline + `run_key`).
`create()` is the claim; an existing document is returned with `replayed: true`.
Class access is enforced through the existing
`identity.authorize_teacher_class(..., action="assign")`.

### 2.5 Cloud inquiry clone

`clone_activity(actor, activity_id, target_class_id=None)` clones only the
definition and verifies teacher access to the target class. Authorized co-teacher
class access is allowed by the existing class-access contract, unlike the local
owner-only check; see limits.

### 2.6 Backup coverage

`cloud/backup_scope.py` adds a teacher-scoped `lessonFlowRuns` rule and includes it
in `KNOWN_COLLECTIONS`. Coverage is now 123 known collections and 107 rules; the
collection stores source reference ids and step results only, with no student work.
The local ledger is covered by the existing SQLite backup.

### 2.7 Teacher UI (local and cloud)

Both `학생용_프로그램/essay-stage2.js` and `cloud/site/cloud-learning-ui.js` add a
`수업 흐름 저장·재실행 (A04)` button on teacher-owned templates and a hint on the
builtin template. The editor:

- loads the saved flow and the teacher's problems/classes;
- renders numbered saved steps with source titles;
- adds `assignment`, `inquiry`, or `game` steps; inquiry activities are loaded
  from the existing `/api/inquiry/activities` endpoint;
- removes steps;
- saves through `lesson-flow-save`;
- requires unsaved edits to be saved before running (dirty guard);
- runs through `lesson-flow-run` with target class, optional start/due, and a draft
  checkbox defaulting to checked;
- keeps one generated run key across a failed HTTP request so a retry cannot
  duplicate a partial run; after a successful response the next run uses a new key;
- renders per-step success/failure, assignment/activity ids, and the inquiry entry
  code without HTML injection;
- states explicitly that a new key re-executes all steps, so completed steps may
  be duplicated and must be checked.

## 3. Files changed

Local backend:

- `서버/essay_stage2.py`
- `서버/inquiry_service.py`
- `서버/essay_api.py`

Cloud backend:

- `cloud/learning_extensions.py`
- `cloud/inquiry_service.py`
- `cloud/service_container.py`
- `cloud/backup_scope.py`

Teacher UI:

- `학생용_프로그램/essay-stage2.js`
- `cloud/site/cloud-learning-ui.js`

Tests:

- `tests/test_essay_stage2.py` (one new local scenario)
- `tests/test_firebase_learning_extensions.py` (one new cloud scenario)
- `tests/test_firebase_inquiry.py` (one new cross-class clone scenario)
- `tests/test_firebase_cloud_ui.js` (one new UI scenario)
- `tests/test_firebase_backup.py` / `tests/test_firebase_backup_consistency.py`
  were run unchanged to confirm coverage.

No new dependency, package file, migration version, public route, or menu was
added.

## 4. Behaviour detail

### 4.1 Validation order

Save validates the template owner first, then each source, then duplicate
signatures. Run validates the run key, dates, saved flow, and class permission
before claiming the ledger row. A failed validation therefore does not create a
run record.

### 4.2 Duplicate rules

Duplicates are rejected by source signature:

- assignment: `(assignment, problem_id)`;
- inquiry: `(inquiry, activity_id)`;
- game: `(game, game_id, reflection_problem_id)`.

The same problem may appear once as an assignment and once as a game reflection
problem because they are different steps.

### 4.3 Step transaction behaviour

Each step uses the existing service's own transaction:

- direct assignment uses the existing assignment creation contract, including
  learning-review gating when `draft` is false;
- inquiry uses `clone_activity` with the target class;
- game with a reflection problem uses the existing assignment contract;
- game without one uses `assign_game_reflection`.

A later step failure does not roll back earlier successful steps. This is
intentional: the teacher sees exactly what exists and can fix the source before a
separate new run.

### 4.4 Draft default

The server default is published (`draft` must be exactly `true` to draft), matching
the existing assignment contract. The UI defaults the checkbox to draft to avoid
accidentally bypassing review. Non-draft assignment creation still enforces the
existing learning-review requirement.

### 4.5 Inquiry clone semantics

The clone copies the activity definition and generates a new entry code. It does
not copy student groups, members, roles, notes, reflections, exit tickets, process
events, or uploaded files. The source activity keeps its own class and state.

## 5. Verification

Synthetic only; no live Firebase, Cloud Run, browser, physical device, or real
account.

| Check | Result |
| --- | --- |
| `python -B -m unittest discover -s tests -p "test_essay_stage2.py"` | **25 passed** (1 new) |
| `python -B -m unittest discover -s tests -p "test_firebase_learning_extensions.py"` | **47 passed** (1 new) |
| `python -B -m unittest discover -s tests -p "test_firebase_inquiry.py"` | **21 passed** (1 new) |
| `python -B -m unittest discover -s tests -p "test_firebase_backup_consistency.py"` | **24 passed** |
| `python -B -m unittest discover -s tests -p "test_firebase_backup.py"` | **43 passed** |
| `python -B -m unittest discover -s tests -p "test_essay_extensions.py"` | **18 passed** |
| `python -B -m unittest discover -s tests -p "test_essay_foundation.py"` | **10 passed** |
| `python -B -m unittest discover -s tests -p "test_essay_question_types.py"` | **31 passed** |
| `node --test tests/test_firebase_cloud_ui.js` | **16 checks passed** (1 new) |
| `node --test tests/test_essay_browser.js` | **28 passed** |
| `node --check` on both teacher UI files and the UI test | passed |
| `python -B -m py_compile` on all changed Python files | passed |
| `git diff --check` on all touched tracked files | clean (CRLF notices only) |
| Trailing-whitespace scan on touched files | no new whitespace |

The local scenario covers: builtin template rejection, clone, flow save,
`has_flow`, three step kinds, draft assignments in the target class, cross-class
inquiry clone with no groups, source activity/class unchanged, replay returning
the stored result without new assignments, a deleted source producing a `partial`
run with a failed step, and a foreign teacher's problem being rejected.

The cloud scenario covers: teacher-owned flow save, list/detail `has_flow`, three
step kinds, two draft assignments, inquiry clone with a recorded target class,
replay without duplication, deleted-source partial failure, builtin write denial,
and class-assign denial with `CLASS_ACCESS_DENIED`.

The inquiry scenario covers: cloning into another owned class, a fresh waiting
activity with no groups/members, unchanged original groups/members, same-class
clone when no target is given, and denial when a non-owner clones into the class.

The UI scenario covers: only teacher-owned templates expose the A04 button, the
builtin hint, loading saved steps, adding a source, the unsaved-run guard, save,
run with the current run key and draft default, completed rendering with entry
code, a second run with a new key, partial failure rendering, safe text, and no
API failures.

## 6. External licensing conditions

None. A04 introduces no external content, media, curriculum text, or third-party
asset. It references only records the teacher already owns.

## 7. Deferred items and known limits

- **Crash during a run.** If the process dies after the ledger claim and before
  the final update, the run stays `running` with no steps. A replay with the same
  key returns that stored state rather than retrying. There is no background
  reconciliation or resume. A new key would re-execute all steps and can duplicate
  completed ones; the UI warns about this. This is recorded rather than adding a
  job system.
- **No per-step retry.** Failed steps are not retried automatically and there is no
  "retry only this step" action. The teacher must fix the source and start a new
  run.
- **No schedule automation.** Start/due times are passed to created assignments;
  the flow itself is not opened, closed, or sequenced by time.
- **Source ownership only.** A flow step must reference the acting teacher's own
  problem, inquiry activity, and optional reflection problem. Co-teachers cannot
  use another teacher's source even if they can assign in that class.
- **Local/cloud inquiry access asymmetry.** Local inquiry cloning requires the
  teacher to own the target class; cloud cloning permits the existing authorized
  co-teacher class access. The local restriction was kept to match
  `InquiryService` ownership rules rather than widening permissions in this cell.
- **Game step execution.** A game step creates the reflection assignment but does
  not install, start, or verify a game. Server/static game availability remains the
  existing game subsystem's responsibility.
- **No flow sharing or library.** Flows are private to the template owner. There is
  no cross-teacher flow marketplace, public feed, or student messaging.
- **No flow version history.** Editing a saved flow overwrites the stored steps;
  only the run ledger records executions. A previous flow cannot be restored.
- **No per-class flow variants.** One template owns one flow; target-class-specific
  overrides are not stored.
- **No student-facing flow view.** Students see the resulting assignments,
  inquiry activity, or game reflection through existing screens; the flow itself is
  teacher-only.
- **No drag-and-drop ordering.** Steps are appended and can be removed; reorder
  requires removing and re-adding within the 12-step cap.
- **Ledger query limits.** Run history returns the latest 20 entries and is not
  paginated.
- **No real-browser, live-backend, timezone, screen-reader, or tablet test.**
- No commit, push, merge, deploy, package install, production-data access, or
  real-account test.

## 8. Operational verification still needed

Before production use:

1. Run the A04 flow against a staging Firebase project with real Firestore
   transaction semantics and confirm the `lfr_` claim truly prevents duplicates
   under two concurrent requests.
2. Verify backup export/restore ordering for `lessonFlowRuns` and confirm restored
   runs stay read-only history.
3. Confirm a school's learning-review policy blocks non-draft flow runs as
   expected for each step kind.
4. Test the editor on the supported school browsers/tablets, including the
   `datetime-local` controls and inquiry activity list shape.
5. Decide whether a stuck `running` run needs an operator recovery action before
   enabling the feature broadly.
6. Confirm co-teacher expectations: local owner-only inquiry cloning versus cloud
   grant-based cloning.
