# DASHBOARD-OVERVIEW-20261023 report

Status: local implementation complete; synthetic browser and project verification passed. Not committed, pushed, or deployed.

## Scope and constraints

Changed the teacher dashboard into a program-state overview using existing APIs only. No server API, database schema, authentication, submission, grading, or publication behavior was changed. No commit, push, deployment, package installation, credential change, or production-data access occurred. The prior `UI-NAV-REFRESH-20261023` work and all of its uncommitted changes remain intact.

The dashboard uses the existing top navigation, class picker, feature routes, `beforeNavigate`, and `cleanup` behavior.

## Data sources, permissions, and scope

| Area | Existing source | Permission/scope used | Display rule |
|---|---|---|---|
| Accessible classes | `classes` | active classes where the teacher has roster/read access; includes co-teacher classes | class count and class scope; not school-wide |
| Students | `students?class_id=` | roster access through `class_access(..., roster=True)` | unique students deduplicated by user ID; class-membership total is shown separately because one student may belong to multiple classes |
| Active assignments | `assignments` | server already filters each assignment through `assignment_access` | only `state === 'active'` is in the core count, assignment chart, and pending counts; scheduled/closed/ended/draft are excluded and noted |
| Submission progress | `submissions?assignment_id=` | assignment read access; response roster already applies the assignment's class/target student scope | per-assignment target roster is the denominator; submitted = `submitted` or `resubmission_complete`; missing = target − submitted; pending = submitted answers whose grading status is not `graded`/`published` |
| Learning results | `statistics?class_id=` | only classes where the teacher is owner or has `analyze` | confirmed scores only; server groups by problem snapshot + evaluation mode + rubrics; no cross-group or cross-mode summation; no student names or individual scores rendered |
| Readiness | `teacher-setup` | account-scoped teacher data | self-reported device/network checks and policy confirmation; never presented as school approval or automated verification |
| Problem-bank count | `problems` | teacher-owned active problem bank | resource count, not feature usage |
| Feature usage | none | no usage-event API exists | `사용량 집계 데이터 없음`; menu presence and visits are not counted |

`classes` and `assignments` are the lists loaded by the existing `refresh()` at login. `students`, `submissions`, and `statistics` are fetched for the overview. The visible `현황 새로고침` button runs `refresh()` and reloads `teacher-setup` before re-rendering.

The dashboard explicitly states: "접근 가능한 활성 학급 전체" and does not claim school-wide coverage. Co-teacher classes are included only within the read/roster access already returned by `classes`; learning results exclude classes without `analyze` and show that exclusion count.

## Dashboard structure

1. **프로그램 전체 현황** — title, data-scope sentence, explanation that the top class picker is for detail navigation, and manual refresh.
2. **핵심 요약** — accessible classes, unique students (with membership total), active assignments, submitted, missing, pending grading.
3. **과제 진행** — per-active-assignment submission bars and grading bars with visible denominators, legend, per-row values, and clickable rows opening the existing submission/grading report.
4. **학습 결과** — class-scoped confirmed evaluation groups. Score groups show total and rubric means with maximum values; level groups show level distributions; feedback groups show confirmed feedback counts without a fabricated score. Each group links to the existing `학습 분석` screen.
5. **운영 준비 상태** — personal setup, physical-device check, school-network check, privacy policy, login measurement, and 35-device verification status. Self-reported values are labelled as such.
6. **기능 영역** — `수업하기`, `자료 준비`, `활동·기록`, `학급·설정` summaries with existing routes. Actual counts are shown only for assignments, problem-bank resources, and accessible classes; activity usage is explicitly "사용량 집계 데이터 없음".

### Graph denominators

- Assignment submission graph: each active assignment's own target roster (`submissions.students`). The aggregate submitted/missing figures are assignment-submission opportunities, not unique students.
- Grading graph: submitted answers for that assignment. Pending is a subset of submitted answers; pending + graded/public = submitted.
- Learning score graph: the server's per-group latest confirmed evaluation sample (`sample_students`); total mean and criterion means use the same group and maximum. No score from a different problem, mode, or rubric set is added.
- Level graph: the same group's latest confirmed sample; counts by level.
- No graph shows student names or individual scores.

## State handling

- Each dashboard section starts with a loading status.
- API failures are handled per section where possible. A partial class/assignment failure produces a warning and a partial label; unavailable summary values are shown as `—`, not `0`.
- Actual zero values remain `0`; for example, an active assignment with no submissions shows submitted 0 and missing equal to its target roster.
- "No active assignments", "no confirmed evaluation records", "no analysis permission", and "API loading error" are separate messages.
- Empty/no-data states do not get a fabricated trend or count.
- No API keys or secret values are read or rendered.

## Changed files

- `학생용_프로그램/essay.js` — dashboard implementation, data loading, aggregation, charts, states, links.
- `학생용_프로그램/essay.css` — overview layout, bars, readiness/feature cards, responsive and high-contrast styles.
- `tests/test_essay_browser.js` — five dashboard regression tests added/updated: access scope, co-teacher class inclusion, zero-vs-no-data, report failure, and score/level separation with no student names.
- `tests/run_browser_35.js` — dashboard heading/metric waits updated for the new overview.
- `.mece/cells/DASHBOARD-OVERVIEW-20261023/TASK.md`
- `.mece/cells/DASHBOARD-OVERVIEW-20261023/INPUT.txt`
- `.mece/cells/DASHBOARD-OVERVIEW-20261023/REPORT.md`
- `.mece/WAVE.md`

`학생용_프로그램/essay-extra.js` was inspected for the statistics contract but was not modified. `scripts/firebase_prepare.py` was not changed by this cell; its existing bundle conversion was used and inspected.

## Verification executed

### Node UI regression

```text
node --test tests/test_essay_browser.js
```

Result: **27 tests passed, 0 failed**.

The dashboard tests cover:

- accessible-class scope and actual metrics;
- co-teacher class inclusion and analyze-permission exclusion;
- real zero vs missing data;
- submission API failure showing `—` and an error, not fake zero;
- score and level groups kept separate;
- no individual student names in the overview.

### Synthetic browser (local headless Chrome over CDP)

Fixture: local synthetic data only — one active class, 35 students, three active assignments, one submitted answer with a confirmed/published score. No production data was opened.

Checks, all true:

- scope mentions accessible classes and 35 unique students;
- summary values match the synthetic data (`1` class, `35` students, `3` active assignments, `1` submitted, `104` missing, `0` pending);
- three assignment chart rows and one confirmed score group (8.00/10, criteria 3/4 and 5/6);
- clicking a chart row opens the existing submission/grading view;
- closed-menu loading states clear;
- no student names or synthetic answer text in the dashboard;
- readiness displays self-report labels / untested states;
- activity usage is not fabricated;
- chart rows are labelled buttons; learning bars expose progressbar values; scope has `role=status`;
- no horizontal overflow at 1440, 1024, 768, and 390 px;
- high-contrast + large-text mode has no horizontal overflow.

Result: `C:\Users\oswtv\AppData\Local\Temp\opencode\dashboard_cdp_result.json` (`passed: true` after recomputing all recorded checks).

Screenshots:

- `tests/device-results/dashboard-overview/teacher-dashboard-desktop-full.png`
- `tests/device-results/dashboard-overview/teacher-dashboard-tablet-full.png`
- `tests/device-results/dashboard-overview/teacher-dashboard-phone-full.png`
- viewport captures for 1440, 1024, 768, and 390 px
- `tests/device-results/dashboard-overview/teacher-dashboard-high-contrast-large.png`

### Cloud build

```text
python -B -c "from pathlib import Path; from scripts.firebase_prepare import prepare; prepare(...)"
```

Staging bundle generated: **302 files**, `production_ready: false`. Static inspection confirmed the teacher bundle contains the dashboard title, accessible-class scope text, submissions/statistics calls, learning-group copy, and the "사용량 집계 데이터 없음" state. The bundle was not deployed.

### Other project checks

- `node --check 학생용_프로그램/essay.js` — pass.
- `node --check tests/run_browser_35.js` — pass.
- `node --check tests/test_essay_browser.js` — pass.
- `python -B tests/test_essay_assets.py` — exited 0.
- `$env:PYTHONPATH='.'; python -B tests/test_firebase_foundation.py` — **13 tests passed**.
- `git diff --check` — no whitespace errors (only the existing CRLF warning).

## Not verified / remaining limitations

- Playwright-based scripts (`run_browser_35.js`, cloud preview flows) were not executed because the Playwright package/browser is not installed and package installation was prohibited. The relevant local interaction was exercised through headless Chrome CDP instead.
- No physical tablet/Chromebook/phone, real touch hardware, camera/microphone, school Wi-Fi, or 35-device concurrent test was performed.
- No authenticated cloud page was opened in a browser and no Firebase deployment was performed; cloud verification is a generated-bundle static check.
- `classes` and `assignments` can become stale while the dashboard remains open until `현황 새로고침` or a new login/refresh. Student/submission/statistics calls are fetched on dashboard load.
- `problems.length` is the teacher's own problem-bank count, not all co-teachers' or all school resources.
- The synthetic fixture was seeded with one local answer/confirmed grade; this does not represent production data.
- Full repository-wide Python test discovery was not run; only the relevant asset, Firebase-foundation, and Node UI suites were run.
