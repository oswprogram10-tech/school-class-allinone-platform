# Codex review — UI navigation refresh

Review date: 2026-10-23 (Asia/Seoul)

Cell: `UI-NAV-REFRESH-20261023`

Outcome: **follow-up fixes verified**. The initial review found three reproducible UI regressions; the follow-up review below confirms that all three were corrected in the worktree at review time. The four teacher categories, three student categories, adjacent logo/navigation layout, and responsive shell remain implemented.

## Independent verification

- `node --test tests/test_essay_browser.js`: 23 passed.
- `python -B -m unittest discover -s tests -p test_essay_assets.py -v`: 5 passed.
- `python -B -m unittest discover -s tests -p test_firebase_foundation.py -v`: 13 passed. The initial sandbox attempt had five loopback socket permission errors; rerunning the same suite with loopback access passed all 13.
- `git diff --check`: passed; line-ending notices only.
- Inspected the implementation report and synthetic screenshots of teacher desktop/tablet and student answer screens.
- Independently exercised the actual local bundles in headless Chrome against `tests/device_server.py`, using its isolated synthetic SQLite fixture. No production data, credentials, or external service was used.
- Desktop/tablet document widths matched viewport widths at 1440, 1280, 1024, and 768 pixels.

Independent browser evidence: `.mece/runs/codex-nav-review-20261023/result.json`. A short-viewport screenshot is stored beside that result. The review driver is an intermediate file in the handoff workspace's `work/` directory.

## Findings

### P2 — Unavailable local diagnosis item opens unrelated settings

Location: `학생용_프로그램/essay.js:52`.

The new navigation model always includes `diagnostics`. In the actual local teacher bundle, `typeof classroomDiagnosisView` is `undefined`; its implementation is provided by a cloud-only script. Selecting the item shows the breadcrumb `수업하기 / 실시간 생각 진단` but renders headings including `자료 다운로드·운영 설정` and backup/privacy settings through the fallback at line 480. The previous navigation only included this destination when its view function existed. Restore capability-based visibility or connect a supported local destination without presenting a different screen as diagnosis.

### P2 — Switching dropdowns leaves invisible focusable controls

Locations: `학생용_프로그램/essay.js:254` and `:277`.

On a touch-enabled 768x1024 context, tap `수업하기`, then `자료 준비`. The outside pointer handler starts the old menu's delayed hide; opening the new menu cancels that shared timer. After 350ms the old menu still has `hidden=false`, opacity 0, and six focusable items. Shift+Tab from the new trigger moves focus to the invisible `기존 학급 화면` item. Complete hiding/inerting each closing menu independently, including rapid switches, while preserving the exit transition.

### P2 — Dropdown inner height ignores the wrapped header

Location: `학생용_프로그램/essay.css:776`.

At 768x400 the header wraps to approximately 122px, but `.nav-dropdown-inner` reserves only 88px from viewport height. After scrolling the dropdown to its end, its inner bottom is approximately 432px and the last item's bottom approximately 423px, outside the 400px viewport. The parent max-height computed in JavaScript does not constrain the overflowing scroll container. Derive the actual scroll container height from the dropdown's current viewport position and maintain access to the last item in short/zoomed windows.

## Scope of conclusions

The findings above record the initial review and are resolved by the follow-up fixes below. No deployment or physical-device test was performed.

## Follow-up verification

- `node --test tests/test_essay_browser.js`: 23 passed.
- `python -B -m unittest discover -s tests -p test_essay_assets.py -v`: 5 passed.
- `python -B -m unittest discover -s tests -p test_firebase_foundation.py -v`: 13 passed.
- An independent headless Chrome run against `tests/device_server.py` with synthetic data verified: the local diagnostics item is absent; a closing menu becomes hidden, inert, `aria-hidden`, and unfocusable while the next menu stays open; and at 768×300 the dropdown stays within the viewport and scrolls to its last item. No browser errors occurred.
- Browser evidence: `.mece/runs/codex-nav-fixes-review-20261023/result.json`; screenshot: `.mece/runs/codex-nav-fixes-review-20261023/teacher-768x300-menu.png`.
- Cloud diagnostics remains supplied by `cloud/site/cloud-classroom-diagnostics-ui.js`, which `scripts/firebase_prepare.py` appends to the cloud teacher bundle. The capability check in `teacherNavGroups()` therefore retains the cloud entry when that view is available. The existing cloud build suite passed; no live cloud deployment or production environment was exercised.
- `git diff --check`: passed; only a line-ending notice was reported.

## Codex review — dashboard overview and split login

Review date: 2026-10-23 (Asia/Seoul)

Cells: `DASHBOARD-OVERVIEW-20261023`, `LOGIN-SCREEN-20261023`.

Outcome: **the dashboard and login work are verified, and the previously reported dashboard collision is resolved by `TOOLKIT-DASHBOARD-OVERLAP-20261023`.** The dashboard aggregates accessible classes, active assignments, submissions, and confirmed learning-result groups using existing APIs; the login redesign retains the teacher/student auth forms and adds the requested split panels and transitions. No product source was edited during either Codex review.

### Review checks

- `node --test tests/test_essay_browser.js tests/test_email_verification_ui.js tests/test_firebase_cloud_ui.js`: **36 passed, 0 failed**.
- `python -B tests/test_essay_assets.py`: **passed**.
- `PYTHONPATH=. python -B tests/test_firebase_foundation.py`: **14 passed** after granting the test's local loopback-server access; the sandbox-only attempt had five `WinError 10013` connection errors.
- `git diff --check`: no whitespace errors; line-ending notices remain for two files.
- Reviewed desktop, tablet, and phone synthetic screenshots for the dashboard and login. The split panels stack at tablet/phone widths and the login controls remain reachable by scrolling. The dashboard separates assignment progress, learning-result groups, readiness, and feature links; its summary and chart counts match the documented denominators in the fixture.
- Reviewed auth boot/session restore, failure, successful login, reauthentication, registration, reduced-motion, and cloud HTML conversion paths in source. Existing automated UI coverage passes.

### P2 — Fixed classroom-tool launcher covers dashboard content (resolved)

Location: `학생용_프로그램/essay.css:604` (`.toolkit-launcher`, `position: fixed; right: 20px; bottom: 20px`).

The initial synthetic dashboard screenshots showed the floating `수업 도구` launcher covering dashboard content at desktop, tablet, and phone widths, including the summary/assignment area. This was a shared pre-existing launcher, not part of the dashboard aggregation code, but it was present on the new overview and obscured data teachers came to inspect. The follow-up cell now hides the fixed launcher only while the dashboard is active and provides an in-flow dashboard action to open the same toolkit.

Evidence: `tests/device-results/dashboard-overview/teacher-dashboard-desktop-full.png`, `teacher-dashboard-tablet-full.png`, and `teacher-dashboard-phone-full.png`.

### Follow-up verification — TOOLKIT-DASHBOARD-OVERLAP-20261023

- Independently reran `node --test tests/test_essay_browser.js`: **27 passed, 0 failed**.
- Independently reran `PYTHONPATH=. python -B tests/test_classroom_toolkit.py`: **17 passed**; `python -B tests/test_essay_assets.py` and `git diff --check` also passed. Only line-ending notices were emitted for two existing files.
- Reviewed the follow-up source: `body.dashboard-view` is added on dashboard entry and removed by its cleanup; the fixed launcher is hidden only in that state; the dashboard's in-flow button uses the existing toolkit public `open()` path, with initialization fallback.
- Visually reviewed updated desktop and phone captures. The fixed launcher no longer covers the summary or chart; the in-flow button is visible in the dashboard intro.
- OpenCode's local CDP report records non-overlap and action-open/close checks at 1440, 1024, 768, and 390px, and restoration of the fixed launcher after navigating to assignments. Those reported browser checks were not independently rerun in this review.
- Follow-up screenshots: `tests/device-results/toolkit-dashboard-overlap/teacher-dashboard-toolkit-desktop.png` and `teacher-dashboard-toolkit-phone-full.png`.

## Release status — 2026-10-23

- Commit `62a9b63acaefdfc5fd360ce81449ea753120b191` (`feat: refresh teacher and student learning UI`) was pushed to `codex/integrate-remote-main-20261019`; GitHub compare confirmed the remote branch matches the commit.
- `python -B scripts/firebase_prepare.py` generated a local Hosting bundle with 302 files and 10,660,341 bytes. No production deployment was run.
- Focused checks: Node UI suites **36 passed**; `python -B tests/test_essay_assets.py` exited successfully; `PYTHONPATH=.` Firebase foundation suite **14 passed** after allowing its local loopback server.
- The broader Node run had **70 passed and 1 failed** because `ws` is not installed locally. The full Python discovery was stopped after sandbox loopback failures appeared; its total result is incomplete.
- Production Hosting deployment is waiting on the repository's live school signup gate. `scripts/firebase_deploy.py` makes `verify-app` stop until a one-seat synthetic-school invitation is issued and an actual administrator approves the synthetic signup through the live probe. No invitation code or administrator decision was supplied or simulated.
- Synthetic credential fixtures, temporary SQLite files, and local preview server logs remain outside the pushed commit.

### Limits

- Browser evidence is synthetic; no live cloud/Firebase login, deployment, production data, or physical device was tested.
- Password recovery was not exercised end-to-end. The existing Playwright browser suites were syntax-checked but not run because Playwright is unavailable; interactions are covered by the project's UI tests and the implementation report's local CDP run.
- The dashboard remains a long scrolling overview and refreshes class/assignment lists only on manual refresh or a new session, as documented in its report.

## EduWorld stage 8 — Thinkgrow integration (2026-10-24)

- Applied the reviewed local and online integration patches only in `thinkgrow-platform-integration-new-game` on `codex/eduworld-stage4`. The separate Thinkgrow working checkout and live Firebase service were left untouched.
- Online game catalog, class-scoped entry, runtime, and positive source allowlist now include EduWorld. The source selector discovers future nested regular `.glb` files below the game `assets/` directory and excludes tests/reports/non-GLB files and symlinks. Docker context patterns allow nested GLBs.
- Local Thinkgrow gateway signs actor/class/method/path claims for this game after existing authorization. The module package remains unsigned and the existing signature gate correctly rejects it.
- Independently checked Thinkgrow gateway/hub 21 tests, cloud EduWorld route/claim 2 tests, EduWorld gateway 3 tests, local gateway synthetic teacher + two students, build-source 4 tests, and the full EduWorld 0–7 suite (95 tests). Package review verified 82 classroom ZIP files, 46 unsigned module files, 44 runtime files, startup health, and signature rejection.
- Build inventory: 176 source files, 44 EduWorld runtime files, 12 current GLBs. Future GLBs use the same recursive selector on a later build.
- Limitation: existing `tests/test_cloud_games_runtime.js` cannot start because this checkout lacks `교사용_프로그램/pico/node_modules/ws`; no dependency installation was made. Full app browser regression requiring that dependency, physical devices, school network, signed local installation, and live Firebase were not tested.
- Rollback uses reverse application of the two patches only; no broad reset. Runner `.mece/Run-Cell.ps1` is missing from this worktree; user direct authorization was recorded in the task file. No deployment, merge, commit, push, or external service change occurred.
