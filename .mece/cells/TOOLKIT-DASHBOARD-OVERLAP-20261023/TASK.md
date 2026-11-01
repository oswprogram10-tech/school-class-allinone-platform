# TOOLKIT-DASHBOARD-OVERLAP-20261023

## Goal

Prevent the fixed common `수업 도구` launcher from covering teacher dashboard metrics, charts, and controls while keeping the toolkit usable. Preserve dashboard data, login, navigation, and the toolkit functionality.

## Approved file scope

- `학생용_프로그램/essay.js` — dashboard-specific toolkit action and dashboard-view lifecycle class.
- `학생용_프로그램/essay.css` — hide the fixed launcher only while the dashboard is active; style the in-flow dashboard action if needed.
- related UI/browser regression tests and `.mece` reports.
- inspection of `학생용_프로그램/essay-toolkit.js`; no behavior change unless the existing public `open()` API is insufficient.

## Required behavior

- On the teacher dashboard, the fixed `.toolkit-launcher` must not cover summary metrics, assignment graph, or controls.
- A visible `수업 도구` control remains available in the dashboard's normal flow and opens the existing toolkit.
- Other views retain the existing fixed launcher behavior.
- Do not change dashboard aggregation, authentication/session handling, navigation, or toolkit data/API behavior.
- Verify at 1440, 1024, 768, and 390px widths with synthetic/local data and screenshots.
- No commit, push, deployment, package installation, or production-data access.

## Verification

- Inspect the launcher's computed placement and bounding boxes against dashboard controls at all four widths.
- Confirm the dashboard toolkit action opens the existing panel.
- Run relevant Node/browser regression tests; report executed and unexecuted checks separately.
