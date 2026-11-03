# A07-CHOICE-DISTRIBUTIONS-20261025 report

Status: implementation and synthetic verification complete. Not committed, pushed,
merged, or deployed. No schema, endpoint, dependency, production data, or real
account was added or used.

## 1. Result

The existing teacher `학생·학급 학습 분석` screen now shows, for the same
question version, the observed choice distribution and a manual remediation
group workflow. It is an extension of the current statistics payload and screen,
not a new menu or a second statistics implementation.

What a teacher sees per question version:

- the stored options with their stored text;
- `정답` / `오답` only when the stored config contains a correct choice, and
  `정답 미기록` otherwise;
- selected count and share per option;
- response count, non-response count, unrecognized-selection count, and the
  count of submitters who are no longer active class members;
- the stored `단원` and `문항 해설` as re-teaching evidence;
- a manual group builder: choose an option, tick individual responding students,
  choose an existing remedial problem, and assign it.

What it never does:

- create a diagnostic name, ability label, or inferred concept;
- treat a non-response or an unknown option ID as a chosen option;
- auto-group or auto-assign students;
- invent option text or a correct answer for a legacy/malformed config;
- show the distribution under a single-student filter.

## 2. Files changed

- `서버/essay_features.py`
  - `choice_options()` — stored MC/TF option metadata only;
  - `choice_selection()` — maps a submitted structured answer to an option,
    non-response, or unrecognized selection;
  - `choice_summary()` — per-version counts, shares, records, stored evidence,
    and the no-diagnosis note;
  - `statistics()` — question type/config/schema/body added to the group
    signature; active-member set; latest submitted choice per member; choice
    summary attached to each group; `comparison_rule` updated.
- `cloud/learning_extensions.py`
  - the same three helpers with Firestore shape handling;
  - `get_statistics()` — active `classMemberships` filtering, expanded version
    signature, latest submitted choice per active member, and choice summary
    attached per group.
- `학생용_프로그램/essay-extra.js`
  - `renderChoiceDistribution()` with option rows, stored correct badges, bars,
    stored unit/explanation, manual option → student → problem selection, and
    the existing `remedial-assign` call;
  - `statisticsView()` now renders a choice-question group even before any
    confirmed grade exists, guards score/level/table rendering on actual rows,
    hides the distribution under a student filter with an explanation, and keeps
    the existing empty-state logic.
- `학생용_프로그램/essay.css`
  - responsive `choice-*` distribution, badge, bar, evidence, group, and
    high-contrast styles.
- `tests/test_essay_extensions.py`
  - two new local tests.
- `tests/test_firebase_learning_extensions.py`
  - one new cloud scenario.
- `tests/test_firebase_cloud_ui.js`
  - one new UI scenario (distribution + manual remediation + filter hiding).

No route, schema, migration, bundle manifest, or package file was changed for
A07.

## 3. Behaviour detail

### Question-version signature

A group is the same question version only when all of these match:

- problem ID;
- evaluation mode;
- rubrics;
- question type;
- stored question config;
- response schema version;
- body.

An edited option set or explanation therefore creates a separate group instead
of mixing old and new choices. The report exposes a short `version_key` derived
from that signature.

### Choice mapping

- `multiple_choice`: `structured_answer.selected_option_id`. A missing value is
  a non-response; an ID not in the stored options is unrecognized.
- `true_false`: `structured_answer.selected` must be a real boolean. `true` maps
  to the stored `참`, `false` to `거짓`; a missing/non-boolean value is a
  non-response.
- All other question types return a `supported: false` summary with a reason and
  no options.

Option text and correct flags come only from the stored config. Duplicate or
malformed option entries are skipped; fewer than two usable options disables the
distribution.

### Counts and privacy

- `response_count`: sum of recognized selections.
- `non_response_count`: submitters with no usable selection.
- `unrecognized_count`: selections outside the stored option set (for example a
  removed option or a malformed client value).
- `excluded_inactive_count`: submitters who are not current active class members.
  These do not appear in option counts or the remediation student list.
- `records`: student ID, display name, option ID, submitted time, and answer
  version for recognized selections only. It contains no score, level, or
  private feedback; those stay in the existing confirmed-grade records.

The choice observation is independent of grading: a teacher can plan remediation
before grading. The existing `records` array still contains only confirmed
grading results, so score/level means and tables are unchanged.

### Latest answer rules

Only the latest submitted version per student is counted inside a version group.
Ordering uses the submitted timestamp and answer version as a tie-breaker. If a
student submits the same question version in two assignments, the latest
submission is the one counted in that distribution.

### Date filter

The existing `since`/`until` parameters now also filter choice observations by
the submission day. A period with no submissions shows zero responses rather
than reusing old choices.

### UI

- The distribution is rendered below the existing score/level analysis of the
  same group.
- It appears even when the group has no confirmed grade yet, because the
  remediation decision should not wait for grading.
- Option rows show text, stored correct state, selected count, share, and a bar.
- `다시 설명할 근거` shows only the stored unit/explanation. If neither exists, it
  states that no concept or diagnosis is created from the selection alone.
- The manual group builder lists only the students whose latest response was the
  chosen option. Checkboxes start unchecked; the assign button requires at least
  one checked student and a chosen problem.
- The remedial problem list is filtered to the teacher's own problems with
  rubrics; the server still revalidates ownership, class assign permission,
  learning review, and duplicate detection in the existing `remedial-assign`
  endpoint.
- Selecting a student in the analysis filter hides distributions and shows a
  note to clear the filter for a class-wide view.

## 4. Verification

Synthetic only; no live Firebase, Cloud Run, browser, or real account.

| Check | Result |
| --- | --- |
| `python -B -m unittest discover -s tests -p "test_essay_extensions.py"` | **18 passed** (2 new) |
| `python -B -m unittest discover -s tests -p "test_firebase_learning_extensions.py"` | **46 passed** (1 new) |
| `python -B -m unittest discover -s tests -p "test_essay_foundation.py"` | **10 passed** |
| `python -B -m unittest discover -s tests -p "test_essay_stage2.py"` | **24 passed** |
| `python -B -m unittest discover -s tests -p "test_essay_question_types.py"` | **31 passed** |
| `node --test tests/test_essay_browser.js` | **28 passed** |
| `node --test tests/test_firebase_cloud_ui.js` | **15 checks passed**, including the new A07 scenario |
| `node --test tests/test_week_calendar.js tests/test_student_inquiry_home.js` | **8 passed** |
| `node --check 학생용_프로그램/essay-extra.js` | passed |
| `py_compile` on both backend files and both Python tests | passed |
| Trailing-whitespace scan on all touched text files | clean |

The new tests cover:

1. local: stored option text/correct flags, latest resubmission wins, non-response
   and unrecognized counts, inactive-member exclusion, ungraded observations,
   confirmed-grade records staying separate, stored unit/explanation, no
   diagnostic fields, and date filtering;
2. local: changed option sets produce separate groups, the same version across
   two assignments stays one group, true/false distribution, and a non-choice
   essay group reporting `supported: false`;
3. cloud: the same cases against Firestore-shaped fixtures, including an
   answer from a student who belongs to another class and a changed snapshot;
4. UI: distribution text, correct/incorrect badges, counts, inactive note,
   stored evidence, no checkbox before choosing an option, one checkbox for the
   chosen option, manual remediation request payload, and distribution hiding
   under the student filter.

Whitespace note: `서버/essay_features.py`, `학생용_프로그램/essay-extra.js`, and
`학생용_프로그램/essay.css` are untracked files in this existing integration
worktree, so `git diff --check` does not see them. A direct trailing-whitespace
scan was used for those files; tracked tests also pass `git diff --check` with
only Git's CRLF notice.

## 5. Known limits and deferred items

- Only single-choice `multiple_choice` and `true_false` are distributed.
  Matching, ordering, short answer, fill-in-the-blank, and essay items return an
  explicit unsupported reason; they are not forced into an option chart.
- No automatic concept mapping: the `다시 설명할 근거` section only repeats stored
  `unit` and `explanation`. Linking to official curriculum content remains A05.
- No automatic grouping or assignment. The teacher must choose the option,
  tick students, and pick the remedial problem. This is deliberate.
- The remediation list depends on the existing problems payload and server
  revalidation; a problem that is not authored by the teacher, has no rubrics, or
  fails learning review is still rejected by `remedial-assign`.
- Distribution records show student names because the teacher must select
  individual students. They are teacher-only and omit scores and feedback, but
  this is not an anonymous comparison view (that is A10).
- A student who submits the same version in two assignments is counted once, by
  the latest submission. There is no per-assignment distribution split.
- Period filtering uses the submission day, while the existing score records are
  filtered the same way; no separate grading-date filter was added.
- No CSV/histogram export, question-bank deep link, or printable remediation
  sheet was added.
- No real-browser, live-backend, screen-reader, or tablet check was run; CSS and
  DOM behaviour are verified only by the controlled harness.
- No commit, push, merge, deploy, package install, production-data access, or
  real-account test.
