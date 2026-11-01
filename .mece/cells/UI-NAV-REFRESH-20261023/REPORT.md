# UI-NAV-REFRESH-20261023 report

Status: complete for local implementation and synthetic verification.

## Scope and constraints

This cell changed only the teacher/student UI shell, shared client CSS/JS, the online preparation conversion needed by that shell, and related UI/browser regression selectors. It did not change server APIs, the database schema, authentication behavior, Firebase/Cloud Run configuration, or production data.

No commit, push, branch creation, PR, Firebase deployment, package installation, credential change, or real school-data access was performed.

## Reference review

- Style reference inspected at `https://styles.refero.design/style/bb2e29c9-d20a-4b8d-8959-5b506f517ec4`. The extracted direction is a pale gray canvas, white surfaces, near-black text, sparse controls, and strong editorial spacing.
- The supplied video `C:\Users\oswtv\Desktop\56a7fee9-5711-4844-b21f-7d99e488b465.mp4` was inspected by extracting frames at 1, 5, 10, 18, and 25 seconds with local headless Chrome. It shows a thin white sticky header, a left wordmark, compact primary navigation, a right-side login action, pale gray bands, white content, and restrained hover/scroll movement. No video frame showing an unrelated application was substituted.

## Changed files

### UI and shell

- `교사용_프로그램/essay.html` — top navigation shell, wordmark, user/logout area.
- `학생용_프로그램/essay.html` — top navigation shell, wordmark, user/logout area.
- `학생용_프로그램/essay.js` — menu model, accessible dropdown controller, view context, navigation guards, student utility routing.
- `학생용_프로그램/essay.css` — light-gray canvas, white workspace, sticky header, responsive menu/tablet rules, 8px controls, focus/high-contrast/reduced-motion rules.
- `학생용_프로그램/essay-stage2.js` — removed an internal implementation marker from the accessibility panel title.
- `학생용_프로그램/essay-stage3.js` — removed visible implementation markers/emojis from student drawing/voice/photo headings and their primary actions.
- `학생용_프로그램/essay-stage4.js` — removed the visible stage number/emoji from the learning-observation heading.

### Online build conversion and tests

- `scripts/firebase_prepare.py` — the online teacher build now sets the post-login cloud activity flag and the old shared/static header anchors are no longer required. Signup/login conversion and hidden cloud game/vote behavior remain in the build path.
- `tests/run_browser_35.js` — teacher menu-item helper for the new top menus.
- `tests/run_curriculum_browser.js` — same menu helper.
- `tests/run_foundation_browser.js` — same menu helper.
- `tests/run_firebase_preview.js` — checks nav visibility before login and opens the activity menu before checking cloud game/vote links.
- `tests/run_online_stage2_browser.js` — checks the hidden nav and absent cloud items before login.
- `tests/test_firebase_foundation.py` — asserts the new nav shell and cloud bundle conversion markers.
- `tests/test_essay_browser.js` — multimodal tab selector no longer depends on an emoji in the photo tab label.

## Teacher menu mapping

| New top-level | New submenu | Existing destination |
|---|---|---|
| 수업하기 | 대시보드 | `dashboard` |
| 수업하기 | 과제·제출·채점 | `assignments` |
| 수업하기 | 실시간 생각 진단 | `diagnostics` |
| 수업하기 | 수업·공동 운영 | `foundation` |
| 수업하기 | 일반 과제·알림장 | `tasks` |
| 수업하기 | 기존 학급 화면 (local only) | `./` legacy class screen |
| 자료 준비 | 문제은행·출제 | `problems` |
| 자료 준비 | 교육과정 자료 | `curriculum` |
| 자료 준비 | 수업 템플릿·약속 | `templates` |
| 활동·기록 | 함께 탐구실 | `inquiry.html` |
| 활동·기록 | 통합 게임 관제실 | `game-hub.html` locally; `/cloud-games.html` online |
| 활동·기록 | 익명 투표·룰렛 | `vote.html` |
| 활동·기록 | 학습 분석 | `statistics` |
| 활동·기록 | 학습 확장·관측 | `stage4` |
| 학급·설정 | 학급·학생 관리 | `classes` |
| 학급·설정 | 자료·운영 설정 | `records` / `operationsView` |
| 학급·설정 | 내 운영 설정 | `setup` |
| 학급·설정 | 화면 맞춤·접근성 설정 | `renderViewSettingsPanel` |

The logo is now the dashboard entry after login. The old long sidebar was removed from the DOM. The class picker remains at the top of the workspace, and a context line shows the current top-level and screen name.

## Student menu mapping

| New group | New item | Existing destination |
|---|---|---|
| 내 수업 | 과제 목록 | `studentHome` |
| 내 수업 | 기존 학급·게임 화면 | `./` legacy screen |
| 함께 활동 | 함께 탐구실 | `inquiry.html` |
| 함께 활동 | 학급 게임 참여 | `game-entry.html` |
| 내 기록·설정 | 내 성장 포트폴리오 | existing portfolio view |
| 내 기록·설정 | 내 할 일·알림장 | existing student tasks view |
| 내 기록·설정 | 개인정보 안내·내 요청 | existing privacy view |
| 내 기록·설정 | 화면 맞춤·접근성 설정 | existing accessibility panel |

## Dropdown and responsive behavior

- Fine-pointer hover opens a menu; click toggles it. Touch/click paths do not rely on hover.
- A hover-opened menu stays open on the first trigger click after hover; a second click closes it.
- Only one group can be open. Outside pointer down, Escape, item selection, page scroll, and resize close it.
- The menu uses `aria-expanded`, `aria-controls`, `aria-haspopup`, item `aria-current`, and description IDs.
- Button and menu-item minimum target height is 44px.
- Menus use a 180ms fade/vertical transition and are disabled by `prefers-reduced-motion`.
- At wide widths the logo and four groups share a row. At 1100px and below the groups move to a second row. At 700px and below the dropdown becomes an inset fixed panel with internal scrolling; the student answer layout remains usable.
- High-contrast and large-text modes were restyled for the new header and menu. The student step bar becomes one column below 460px.

## Navigation guard behavior

- Internal view changes go through `render()`, preserving `beforeNavigate()` and `cleanup()`.
- The logo and utility panels also call the existing save/cleanup path.
- External nav links call `beforeNavigate()` before `location.assign`; a failed save blocks navigation.
- Menu opening itself performs no fetch, save, or view change.
- Logout still confirms and saves through the existing handler.
- Login/logout, school setup state, role checks, QR entry, assignment autosave/submission, grading/publication separation, and teacher/student boundaries were not changed.

## Verification actually run

### Local synthetic browser (headless Chrome via CDP, device server fixture)

Result file: `C:\Users\oswtv\AppData\Local\Temp\opencode\nav_refresh_cdp_result.json`

- Hover open: pass
- Hover then click remains open: pass
- Hover leave closes when no focus: pass
- Click open/toggle: pass
- Outside pointer down closes: pass
- Escape closes and returns focus to trigger: pass
- One open group at a time: pass (1 open)
- `aria-controls` matches menu id: pass
- Menu opening causes no fetch/save request: pass
- Sticky header after scroll: pass
- 1440px, 1280px, 1024px landscape, 768px portrait: no horizontal overflow / no clipping: pass
- Tablet dropdown panel remains inside viewport: pass
- Font-large at 768px: pass
- High-contrast header surface: pass
- Reduced-motion computed transition: pass
- Student answer and drawing canvas remain within width at 1024px, 844px, 390px: pass
- External menu navigation with dirty answer saved before leaving: pass

### Project tests

- `node --test tests/test_essay_browser.js` — 23 tests, 23 pass, 0 fail.
- `python -B -m unittest discover -s tests -p test_essay_stage2.py -v` — 23 tests, all pass.
- `python -B -m unittest discover -s tests -p test_essay_stage4.py -v` — 20 tests, all pass.
- `python -B -m unittest discover -s tests -p test_essay_assets.py -v` — 5 tests, all pass.
- `python -B -m unittest discover -s tests -p test_firebase_foundation.py -v` — 13 tests, all pass.
- `python -B -m unittest discover -s tests -p test_prepare_online_release.py -v` — 9 tests, all pass.
- `node --check` on changed JavaScript and browser test scripts: pass.
- `python -B -m py_compile scripts/firebase_prepare.py tests/test_firebase_foundation.py`: pass.
- `git diff --check`: no whitespace errors (line-ending notices only).

### Online build inspection

`scripts.firebase_prepare.prepare()` generated a local staging bundle outside the repository (302 files, `production_ready: false`). Checks confirmed:

- Root teacher page contains the new `primary-nav` shell.
- Teacher and student bundles contain all four/three top-level labels.
- Cloud game/vote items contain their existing IDs and cloud paths.
- Cloud post-login flag is present.
- Local legacy menu entries are retained.
- No old static `cloud-game-link href="game-hub.html"` remains.

## Screenshots

Saved locally under `tests/device-results/navigation-refresh/` (ignored by Git):

- `teacher-1440.png`
- `teacher-1280.png`
- `teacher-tablet-landscape.png` (1024x768)
- `teacher-tablet-portrait.png` (768x1024)
- `teacher-tablet-menu.png` (768px viewport, open menu)
- `student-answer-1024.png`
- `student-drawing-1024.png`
- `student-phone-portrait.png` (390x844)
- `student-phone-landscape.png` (844x390)

These are headless Chrome screenshots of a local synthetic fixture server, not physical school devices.

## Follow-up fixes (2026-10-23)

### 1. Local-only diagnostics menu

- Confirmed `classroomDiagnosisView` is defined only by `cloud/site/cloud-classroom-diagnostics-ui.js`, which is appended only to the online bundle.
- `teacherNavGroups()` now includes `실시간 생각 진단` only when `typeof classroomDiagnosisView === 'function'`.
- Local teacher navigation no longer exposes a menu that falls back to `recordsView`.
- The cloud bundle still appends `cloud-classroom-diagnostics-ui.js`; opening the cloud teacher `수업하기` menu retains the diagnostics item.
- A browser regression assertion was added to `tests/run_browser_35.js` for local absence and to `tests/run_firebase_preview.js` for cloud presence.

### 2. Closed-menu focus and cleanup race

- Replaced the single `navCloseTimer` with `navHoverCloseTimer` plus per-menu hide timers in a `WeakMap`.
- Existing close animations still run, but at close start the menu gets `inert`, `aria-hidden="true"`, and `tabindex="-1"` on its links/buttons; focus is moved to the trigger if it was inside.
- Opening another menu no longer cancels the previous menu's hide timer. After 190ms the previous menu receives `hidden` regardless of the new menu being open.
- Reopening the same menu clears only that menu's hide timer and restores its interactive state.

### 3. Short-viewport dropdown height

- `positionPrimaryMenu()` now computes the actual dropdown start:
  - desktop: `wrap.getBoundingClientRect().bottom + 8`
  - fixed mobile: the computed fixed top
- It sets `--nav-menu-inner-max-height` from `window.innerHeight - actualStart - 14`, and `.nav-dropdown-inner` consumes that variable.
- Removed the old fixed `100dvh - 88px` / mobile `100dvh - top - 20px` assumptions.
- Opening a menu resets its internal scroll position to the top.

### Follow-up verification run

Headless Chrome CDP, local synthetic device server:

- `local_diagnostics_absent: true`
- `diagnostics_condition_visible: true` after supplying a cloud-like `classroomDiagnosisView` function
- Closed-menu cleanup: `hidden`, `inert`, `aria-hidden`, `tabindex=-1`, focus outside, next menu still open — all true
- Short viewport 768x300: scrollable `true`, panel inside viewport `true`, last item reachable `true`
- Screenshot: `tests/device-results/navigation-refresh/teacher-short-menu.png`
- CDP result: `C:\Users\oswtv\AppData\Local\Temp\opencode\nav_fixes_cdp_result.json`

Project checks rerun after the fix:

- `node --test tests/test_essay_browser.js` — 23/23 pass
- `node --check` on `학생용_프로그램/essay.js`, `tests/run_browser_35.js`, `tests/run_firebase_preview.js` — pass
- Updated Playwright scripts were syntax-checked but not executed locally because Playwright is not installed; the equivalent interaction checks above were executed through CDP.

The online build was not redeployed. No authentication, API, database, or production data changes were made.

## Not verified / remaining checks

- The repository’s Playwright-based scripts (`run_browser_35.js`, `run_foundation_browser.js`, `run_curriculum_browser.js`, `run_firebase_preview.js`, `run_online_stage2_browser.js`) were updated for the new menu but were not executed locally because the Playwright module/browser package is not installed and package installation was prohibited. Their syntax was checked; the equivalent interaction/responsive checks were run through Chrome DevTools Protocol.
- No physical school tablet, Chromebook, phone, school Wi-Fi, camera/microphone, or production deployment was tested.
- The full Python test discovery suite was not run; the relevant UI, asset, online-build, stage2, and stage4 suites were run.
- The online bundle was generated and statically inspected, but not deployed to Firebase.
- A clean browser profile on the login screen hides the primary navigation until login; this is intentional for the new authenticated shell. Legacy non-navigation links in the authentication card remain available.
