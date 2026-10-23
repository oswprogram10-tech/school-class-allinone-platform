# DASHBOARD-OVERVIEW-20261023

## Goal

Improve the teacher dashboard into an overview of the current program state: accessible classes and students, active assignment submission/grading progress, confirmed learning results, self-reported readiness, and the four feature areas. Preserve the existing navigation, class picker, and save/navigation behavior.

## Approved file scope

- `학생용_프로그램/essay.js`
- `학생용_프로그램/essay.css`
- `학생용_프로그램/essay-extra.js` only if a reusable statistics contract requires inspection; no behavior change unless necessary
- related UI/browser regression tests and `.mece` reports
- cloud bundle conversion inspection; no API/schema/auth changes

## Confirmed data sources and permissions

- `classes`: active classes where the teacher has `read` access, including co-teacher classes. Co-teacher `owner` and `permissions` are returned.
- `students?class_id=`: active roster; requires roster access through the same class permission.
- `assignments`: accessible assignments only; server filters each through `assignment_access`. `state` is derived by the server (`active`, `scheduled`, `closed`, `ended`, `draft`).
- `submissions?assignment_id=`: per-assignment roster and submission/grading statuses; requires assignment read access.
- `statistics?class_id=`: confirmed assessment records only, grouped by problem snapshot + evaluation mode + rubrics; requires class `analyze`. Individual records are not to be rendered in the overview.
- `teacher-setup`: account-scoped self-reported readiness and login measurements; never evidence of school approval, physical testing, or 35-device verification.
- `problems`: teacher-owned active problem bank; a resource count, not usage.
- There is no existing menu/visit usage event API. Do not infer feature usage from menu presence or render fabricated counts.

## Required behavior

- Show a clear `프로그램 전체 현황` title and explicit data scope.
- Use all accessible active classes when the existing APIs permit it; state the scope and any partial-loading limitation. Never imply school-wide data.
- Core summary: accessible classes, unique students + class membership total, active assignments, submitted, missing, and pending grading. Submission denominator is the per-assignment target roster; pending grading is submitted answers not graded/published.
- Assignment chart: per-active-assignment submitted/missing and grading progress, denominators in visible text, clickable to the existing assignment/report screen.
- Learning results: only confirmed statistics; show groups separately by problem/mode/rubric; never sum across groups or modes; no student names or individual scores. Link to existing `학습 분석`.
- Readiness: show personal setup, physical-device check, school-network check, privacy policy, login measurements, and 35-device verification status. Label teacher self-reports as self-reported; never present them as verified.
- Feature-area summary: link to existing areas. Show only real counts. Use `사용량 집계 데이터 없음` where no usage data exists.
- Distinguish loading, error, empty/no-data, and actual zero states. Do not render 0 for unknown or uncollected data.
- Responsive desktop/tablet layout with no horizontal overflow or overlapping cards; use HTML/CSS only, no external chart library.
- Keep color from being the only carrier of values/status; include headings, legends, numbers, and accessible labels.
- Preserve current top navigation, class picker, beforeNavigate/cleanup behavior, and existing feature routes.

## Constraints

- No server API, database schema, authentication, submission, or grading-flow changes.
- No commit, push, deployment, package installation, production data access, or credential changes.
- Preserve all existing uncommitted UI-navigation changes.
- Use synthetic/local data only for verification.
