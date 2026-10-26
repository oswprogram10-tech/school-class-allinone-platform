# A06-STANDARD-EVIDENCE-20261025 report

Status: implementation complete and verified with synthetic tests. No commit, push, merge,
deploy, package install, or production-data access was performed.

## Summary

The teacher learning-analysis screen (`learning-analysis`, rendered by `statisticsView()`) used
to return fabricated achievement-standard rows: every standard in the teacher's curriculum
release list was emitted with `assessed: True` and `assignment_count: 1`, with no relation to any
real assignment, submission, or grading record.

A06 replaces that block in both backends with an evidence-based aggregation. A standard appears
only if a real class assignment links it through the assignment's saved standard snapshot, and
per-standard counts come from that assignment's current submissions and confirmed grading. The
existing screen now shows the aggregation in a new "성취기준별 평가 증거" card, with loading,
error, and empty states, and an explicit note that the date/student filters do not apply to it.

## Changed files

A06-specific changes (other pre-existing uncommitted cells remain untouched and are not part of A06):

| File | A06 change |
|---|---|
| `cloud/learning_extensions.py` | Rewrote the standards block of `get_learning_analysis` (own-standards map, release/membership caches, per-assignment snapshot linkage, current-version confirmed-grading evidence, new output fields + `standards_scope_note`). |
| `서버/essay_stage2.py` | Rewrote the standards block of `learning_analysis` (exact JSON standard-id match on `problem_learning_specs.document`, mirroring the cloud fields/status/note). `today_candidates` unchanged. |
| `학생용_프로그램/essay-extra.js` | Added the filter-scope note in `statisticsView()` and a new `standardsEvidenceCard(parent)` that renders the aggregation. |
| `tests/test_essay_stage2.py` | Added `test_learning_analysis_standard_evidence_aggregation`. |
| `tests/test_firebase_learning_extensions.py` | Added `test_learning_analysis_standard_evidence`; added `MockCollectionReference.limit` needed by a pre-existing sibling test. |
| `tests/test_firebase_cloud_ui.js` | Added `learning-analysis` and `reflections-summary` mocks and statistics-card assertions; repaired two pre-existing A02-broken mocks (`general-tasks`, `/api/games/participation`). |
| `.mece/cells/A06-STANDARD-EVIDENCE-20261025/{TASK.md,INPUT.txt,REPORT.md}` | This cell's records. |
| `.mece/WAVE.md`, `.mece/SYNTHESIS.md` | Status updates. |

Note: `cloud/learning_extensions.py` and `tests/test_firebase_learning_extensions.py` also contain
unrelated marketplace-cell edits that were already present in the dirty worktree; they are not part
of A06 and were not modified by A06 beyond the regions listed above.

## Aggregation rules

### Eligibility (which standards can appear)

1. Live standard set = `curriculumStandards` documents with `owner_id == analyzing teacher`,
   `archived != True`, whose `release_id` resolves to a `curriculumReleases` document that is
   owned by the same teacher and not archived.
2. The legacy `standards` collection is never consulted, and `standards` / `curriculumStandards`
   are never mixed.
3. Linkage is read from the assignment's saved snapshot:
   - cloud: `assignment.snapshot.learning.standards` (list of dicts with `id`, `release_id`,
     `code`, `body`, …);
   - local: `problem_learning_specs.document` JSON `standards` list, matched by exact `id`
     (replacing the fragile `document LIKE '%' || s.id || '%'` query).
4. A standard is reported if it is referenced by at least one non-archived class assignment.
   A standard referenced only by draft assignments is still reported, with `assignment_count = 0`.
5. Display metadata (`code`, `body`, `subject`, `grade_band`, `content_area`) prefers the saved
   snapshot value and falls back to the live catalog value.

### Per-standard counts

- `assignment_count` = distinct deployed assignments that link the standard, excluding `archived`
  and `draft` assignments.
- `submitted_count` = distinct active class members whose **current** answer version has
  `submitted_at` and whose `submission_status` ∈ {`submitted`, `resubmission_complete`}.
- `evaluated_count` = of those, distinct students that also have a **confirmed** `gradingResults`
  record on the current version.
- `published_count` = of the evaluated, distinct students whose latest confirmed grading has
  `public == True`.
- `latest_submitted_at` / `latest_evaluated_at` = the maximum observed `submitted_at` /
  confirmed-grading `created_at` for that standard.
- Counts are per-student, not per-answer: a student recorded across several assignments is counted
  once per standard.

### Status derivation

| Condition | `status` | `status_label` |
|---|---|---|
| `assignment_count <= 0` | `unlinked` | 미연결·미평가 |
| `submitted_count <= 0` | `awaiting_response` | 과제 배정·응답 대기 |
| `evaluated_count <= 0` | `pending_review` | 응답 제출·교사 확인 전 |
| otherwise | `evaluated` | 교사 평가 기록 있음 |

### Deliberate omissions

- The legacy `assessed` field was removed (it implied achievement from linkage alone).
- No answer body, student name, or self-reflection note enters a class-level aggregate.
- No learning level is derived from scores or counts.
- `revision_allowed` answers are neither submitted nor evaluated evidence; previous-version
  grading is ignored because only the current version is inspected.
- Output is capped at 200 standards (`standards_progress[:200]`) in both backends.
- Both backends return `standards_scope_note` describing the cumulative class-wide scope.

## Permission boundaries

- Cloud: `get_learning_analysis` keeps its first line
  `authorize_teacher_class(uid, class_id, action="analyze", roster=True)`. The standards block runs
  only after this check; no new permission was added and none was relaxed.
- Local: `learning_analysis` keeps `role(db, actor, 'teacher')` and
  `class_access(db, actor, class_id, 'analyze')`.
- Standard/release ownership is enforced again inside the aggregation (own + non-archived standard +
  non-archived release), so a teammate's standard linked into the class is never exposed.
- Membership of answer authors is re-checked against the class roster (`classMemberships` /
  `class_members` with `active`), so former or foreign students are not counted.
- Existing answer/save/grade/publish flows were not modified.

## Frontend behavior

- `statisticsView()` now begins with a note: the since/until/student filters apply only to score and
  level records; the standard aggregation is a class-wide cumulative total unaffected by them.
- New `standardsEvidenceCard(parent)` renders after the score groups and:
  - shows a loading message while fetching;
  - shows a distinct error state ("성취기준 증거를 불러오지 못했습니다…") on API failure;
  - shows a distinct empty state when no standard is linked to the class;
  - renders a table of 성취기준 / 교과·영역 / 배정 과제 / 제출 / 평가 / 공개 / 최근 제출 / 최근 평가 / 상태;
  - carries the `standards_scope_note` from the server and clarifies that submitted/evaluated/
    published are distinct-student counts.
- No per-standard assignment button is provided: there is no safe standard-scoped deep link into an
  assignment/answer review screen, so none was invented (see Unresolved items).

## Verification performed

Run from the repository root on 2026-10-25:

- `python -B -m unittest discover -s tests -p "test_essay_stage2.py"` → **Ran 24 tests, OK**
  (includes the new `test_learning_analysis_standard_evidence_aggregation`).
- `python -B -m unittest discover -s tests -p "test_firebase_learning_extensions.py"` →
  **Ran 45 tests, OK** (includes the new `test_learning_analysis_standard_evidence`).
- `node --test tests/test_firebase_cloud_ui.js` → **1 pass, 0 fail, 14 scenarios**
  (statistics scenario now asserts the standards card and its status label).
- `node --check "학생용_프로그램/essay-extra.js"` → passed.
- `node --check tests/test_firebase_cloud_ui.js` → passed.
- `git diff --check` → no whitespace errors (line-ending notices only).

The two Python suites exercise: draft/archived exclusion, another teacher's standard exclusion,
archived-release exclusion, current-version-only evidence, confirmed-grading counting, publishing,
`revision_allowed` non-counting, no leaked answer text/student names, no `assessed` field, the
status transitions, and the `analyze` permission denial for a non-owner teacher.

## Unresolved items

- No safe standard-scoped deep link exists from a standard row to a filtered assignment/answer
  review screen, so no navigation button was added. A future, explicitly approved cell could add a
  read-only route that filters an assignment's submissions by standard id.
- The cloud `get_learning_analysis` reads assignments/answers with per-document queries; correctness
  is verified, but no performance/load test was run against a large class.
- Verification is synthetic (in-memory MockFirestore and in-memory SQLite). No live cloud/Firebase,
  production data, real account, or browser session was exercised.
- `tests/test_firebase_cloud_ui.js` was already failing before A06 because the pre-existing A02
  student-home work calls `general-tasks` and `/api/games/participation`, which the shared UI smoke
  did not mock. A06 repaired only those two test fixtures (no product code was changed for this);
  the suite is green again.
- Work remains uncommitted on branch `codex/integrate-remote-main-20261019`.
