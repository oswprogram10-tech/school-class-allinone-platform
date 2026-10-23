# TOOLKIT-DASHBOARD-OVERLAP-20261023 report

Status: local implementation complete; synthetic browser verification passed at 1440, 1024, 768, and 390px. Not committed, pushed, or deployed.

## Scope and constraints

Fixed the overlap between the common fixed `수업 도구` launcher and the teacher dashboard. Dashboard aggregation, login/session behavior, navigation, toolkit API/data behavior, and all prior uncommitted work were preserved.

No server API, database schema, authentication change, commit, push, deployment, package installation, or production-data access occurred.

## Root cause

`essay-toolkit.js` mounts `#toolkit-launcher` under `document.body` and `.toolkit-launcher` uses:

```css
position: fixed;
right: 20px;
bottom: 20px;
```

A fixed element remains over the dashboard at every scroll position, so it covered summary metrics and chart rows, especially near the bottom-right of the viewport.

## Fix

- The dashboard adds `dashboard-view` to `body` while its view is active and removes it from the dashboard cleanup function.
- Dashboard-specific CSS hides only the fixed launcher:

```css
body.dashboard-view .toolkit-launcher { display: none !important; }
```

- The dashboard intro now includes an in-flow `수업 도구` action with an accessible name, `공통 수업 도구 열기`.
- Clicking the dashboard action:
  - waits for the existing `EssayToolkit.ready` promise when available;
  - initializes the existing toolkit via its public `_init()` if the panel is not mounted yet (for a fresh login where the toolkit probe ran before authentication);
  - opens the existing toolkit with `EssayToolkit.open()`;
  - falls back to clicking an existing launcher if needed;
  - shows an existing error notice if the toolkit cannot be loaded.
- No toolkit behavior or REST call was changed.
- Other views keep the original fixed launcher. Navigating away from the dashboard restores it.

The dashboard action is in the normal document flow, so it cannot cover the metrics, assignment graph, readiness cards, or feature controls.

## Changed files

- `학생용_프로그램/essay.js`
- `학생용_프로그램/essay.css`
- `tests/run_browser_35.js`
- `tests/test_essay_browser.js`
- `.mece/cells/TOOLKIT-DASHBOARD-OVERLAP-20261023/TASK.md`
- `.mece/cells/TOOLKIT-DASHBOARD-OVERLAP-20261023/INPUT.txt`
- `.mece/cells/TOOLKIT-DASHBOARD-OVERLAP-20261023/REPORT.md`
- `.mece/WAVE.md`

`학생용_프로그램/essay-toolkit.js` was inspected but not modified.

## Verification executed

### Headless Chrome CDP — synthetic local dashboard

Result: `C:\Users\oswtv\AppData\Local\Temp\opencode\toolkit_overlap_result.json` — all checks passed.

At **1440, 1024, 768, and 390px**:

- `body.dashboard-view` was active on the dashboard;
- fixed `#toolkit-launcher` computed `display: none`;
- the in-flow `수업 도구` action was visible;
- the action's bounding box did not intersect summary metric cards;
- the action's bounding box did not intersect assignment chart rows/list;
- no horizontal overflow occurred.

Additional checks:

- The in-flow action initialized and opened the existing toolkit panel after a fresh login;
- closing the existing panel worked;
- the fixed launcher returned after navigating to the assignments view;
- the action has `aria-label="공통 수업 도구 열기"`;
- no dashboard aggregation or login steps were changed or re-run as data mutations.

Screenshots:

- `tests/device-results/toolkit-dashboard-overlap/teacher-dashboard-toolkit-desktop.png`
- `tests/device-results/toolkit-dashboard-overlap/teacher-dashboard-toolkit-desktop-full.png`
- `tests/device-results/toolkit-dashboard-overlap/teacher-dashboard-toolkit-tablet-wide.png`
- `tests/device-results/toolkit-dashboard-overlap/teacher-dashboard-toolkit-tablet-wide-full.png`
- `tests/device-results/toolkit-dashboard-overlap/teacher-dashboard-toolkit-tablet.png`
- `tests/device-results/toolkit-dashboard-overlap/teacher-dashboard-toolkit-tablet-full.png`
- `tests/device-results/toolkit-dashboard-overlap/teacher-dashboard-toolkit-phone.png`
- `tests/device-results/toolkit-dashboard-overlap/teacher-dashboard-toolkit-phone-full.png`

### Project tests

```text
node --test tests/test_essay_browser.js
```

Result: **27 tests passed, 0 failed**.

The dashboard UI test now asserts that the in-flow `dashboard-toolkit-action` exists.

```text
$env:PYTHONPATH='.'; python -B tests/test_classroom_toolkit.py
```

Result: **17 tests passed**.

```text
python -B tests/test_essay_assets.py
```

Exited 0.

```text
$env:PYTHONPATH='.'; python -B tests/test_firebase_foundation.py
```

Result: **14 tests passed**.

### Build inspection

Online staging bundle generated with `scripts/firebase_prepare.py`: **302 files**, `production_ready: false`.

Static checks confirmed the built teacher bundle includes:

- `dashboard-toolkit-action`;
- the `dashboard-view` lifecycle class;
- the `_init` fallback used by the dashboard action.

The built shared CSS includes `body.dashboard-view .toolkit-launcher` and the original fixed-launcher rule. Nothing was deployed.

`tests/run_browser_35.js` was updated to assert the hidden dashboard launcher and open/close the toolkit from the in-flow action. It was syntax-checked but **not executed** because Playwright is not installed.

## Not verified / remaining limitations

- Playwright browser suites were not executed (package/browser absent); equivalent layout/action checks ran through headless Chrome CDP.
- No physical PC/tablet/phone touch, school Wi-Fi, or authenticated cloud/Firebase browser session was tested.
- No deployment or production data was accessed.
- Keyboard focus was not separately exercised in this follow-up; the new action is a native button and inherits existing focus-visible behavior. The pre-existing login/navigation/dashboard test suites were run.
