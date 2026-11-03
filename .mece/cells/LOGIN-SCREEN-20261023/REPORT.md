# LOGIN-SCREEN-20261023 report

Status: local implementation complete; synthetic browser verification passed. Not committed, pushed, or deployed.

## Scope and constraints

Redesigned the teacher and student login presentation only. Authentication endpoints, session/role checks, password recovery, teacher registration, student access-code login, cloud signup/email verification, and post-login setup routing were not changed. No server API, database schema, auth policy, submission, or grading change was made. No commit, push, deployment, package installation, credential change, or production-data access occurred.

The prior `UI-NAV-REFRESH-20261023` and `DASHBOARD-OVERVIEW-20261023` work remains intact in the uncommitted worktree.

## Reference review

The supplied image `C:\Users\oswtv\AppData\Local\Temp\codex-clipboard-70644c6f-9021-4027-8da7-aa9b293c9072.png` was inspected. It shows a dark charcoal left panel with a small wordmark at the top-left, a restrained large copy block, and three small bordered feature cells near the bottom; the right half is white with a compact, vertically centered sign-in form. No reference product name or copy was reused.

## Teacher and student layout

### Teacher

- Left: `생각쑥쑥` / `교사 배움터`, a factual introduction to class operation, lesson material preparation, and activity/learning records, plus three actual feature notes: `학급·과제`, `수업 자료`, `활동·학습 기록`.
- Right: `교사 로그인`, guidance, existing login form, teacher account creation, password recovery, the existing online-scope/privacy context, and readable privacy text.
- Teacher-only account creation and recovery remain on this screen.

### Student

- Left: `생각쑥쑥` / `학생 배움터`, student-specific copy about checking assigned work, writing/submitting answers, and viewing published feedback, plus `과제·안내`, `답안 작성·제출`, `공개 피드백`.
- Right: existing student ID/access-code form, guidance, help text, and privacy text.
- No teacher account creation or recovery forms are rendered on the student page.

On wide screens the two panels are side by side. At `max-width: 900px` they stack with the story above the form; at `max-width: 600px` the feature cells stack. The auth shell scrolls internally when the viewport is short, and the login controls remain reachable.

## Motion conditions and transitions

### Initial auth display

- The page begins in a neutral `auth-booting` state so an authenticated session can be restored without exposing the login screen.
- An unauthenticated session removes the loading state and displays the split login shell.
- The story panel animates from `translateX(-12px)` with opacity; the login panel animates from `translateX(12px)` after a **130ms** delay. Both use a short 420ms calm ease.
- The form is usable during the animation; input is not held behind an animation delay.
- `prefers-reduced-motion: reduce` disables the story/panel animations and reveals the screen immediately.

### Successful login/registration

- `start()` performs the role check, data refresh, teacher setup fetch, and `render()` before starting the visual transition.
- Only after those steps succeed does `finishLoginView()` add the auth-leaving state.
- The login shell remains visible and the form remains in the DOM while the shell moves up/fades for 380ms.
- The main workspace is revealed at the same time behind the fixed login overlay; there is no blank interval.
- The shell is hidden after the transition and focus moves to the main heading (or navigation/brand fallback) for an accessible post-login flow.
- Login failure/network error stays on the login screen and uses the existing `#notice` live error.
- Session restore uses `finishLoginView({animate:false})`, hides the boot/login state, and does not replay the login animation.
- Local registration and cloud registration now pass the same animation/focus options and continue to the setup view.
- Reauthentication shows the login overlay without the initial entry animation, then restores the app and logout control after success.

### Teacher login timing

The teacher `login-measurement` request is sent after initial data/render succeed but **before** `finishLoginView` starts the visual transition. The animation duration is therefore excluded from the recorded teacher login latency.

## Preserved authentication and cloud behavior

- Form IDs and names remain: `#login-form`, `#register-form`, `#recovery-form`, `login`, `password`, `recovery_code`, `new_password`.
- Login, register, recover, session, logout, role checks, and error handling are unchanged.
- Existing autocomplete and required/minlength validation remain.
- `scripts/firebase_prepare.py` now matches the new markup when producing the cloud teacher copy and student QR guidance.
- Cloud teacher login input still becomes email; local teacher registration is still replaced with `#cloud-signup-ui`; cloud signup auto-login still routes to setup.
- Cloud student login form remains hidden until the QR flow; the QR guidance is retained.
- `cloud/site/cloud-email-verification-ui.js` now mounts the existing email-verification link inside `.login-panel-inner` when present, with the previous `#auth` append as fallback.

## Changed files

- `교사용_프로그램/essay.html`
- `학생용_프로그램/essay.html`
- `학생용_프로그램/essay.css`
- `학생용_프로그램/essay.js`
- `cloud/site/cloud-email-verification-ui.js`
- `scripts/firebase_prepare.py`
- `tests/run_browser_35.js`
- `tests/run_curriculum_browser.js`
- `tests/run_foundation_browser.js`
- `tests/run_online_stage2_browser.js`
- `tests/test_email_verification_ui.js`
- `tests/test_firebase_foundation.py`
- `.mece/cells/LOGIN-SCREEN-20261023/TASK.md`
- `.mece/cells/LOGIN-SCREEN-20261023/INPUT.txt`
- `.mece/cells/LOGIN-SCREEN-20261023/REPORT.md`
- `.mece/WAVE.md`

Browser helpers that immediately checked login now wait for the login overlay to finish hiding before interacting with the main screen. Existing Playwright scripts were syntax-checked; they were not executed because Playwright is not installed.

## Verification executed

### Headless Chrome CDP, local synthetic data

Result: `C:\Users\oswtv\AppData\Local\Temp\opencode\login_cdp_result.json` — all checks passed.

Checks:

- teacher and student split story/login panels rendered;
- initial CSS animation is present and panel delay is `0.13s`;
- login form, registration, and recovery are present for teacher; student has neither teacher form;
- autocomplete attributes and required fields preserved;
- failed login stays on the login view with the existing error;
- successful login trace contains an `auth-leaving` state while the form is not hidden, then hides the shell;
- workspace is revealed before the shell finishes hiding, so there is no blank transition;
- focus moves to the main heading after successful login;
- session restore has `auth.hidden === true` with no login animation and no early auth visibility;
- reduced-motion mode has no entry animation;
- no horizontal overflow at 1440, 1024, 768, and 390px;
- 768/390 stacked layout and panel controls are reachable after scrolling;
- student phone layout has no overflow and the form is reachable;
- high-contrast + large-text layout has no horizontal overflow.

Screenshots:

- `tests/device-results/login-refresh/teacher-login-desktop.png`
- `tests/device-results/login-refresh/teacher-login-tablet.png`
- `tests/device-results/login-refresh/teacher-login-tablet-portrait.png`
- `tests/device-results/login-refresh/teacher-login-tablet-portrait-panel.png`
- `tests/device-results/login-refresh/teacher-login-phone.png`
- `tests/device-results/login-refresh/teacher-login-phone-panel.png`
- `tests/device-results/login-refresh/student-login-desktop.png`
- `tests/device-results/login-refresh/student-login-phone.png`
- `tests/device-results/login-refresh/teacher-login-high-contrast-large.png`

### Additional synthetic browser checks

- Student access-code login reached the student home; logout remained visible.
- A newly registered synthetic teacher auto-logged into first-run setup; recovery code section was visible; auth shell hid after transition.
- Reauthentication showed the login overlay and restored the app/logout after success.
- Teacher login measurement check:
  - recorded elapsed: **347.9ms**
  - wall time until auth hidden: **865.6ms**
  - remaining margin excluding the transition: **517.7ms**
  - animation excluded: **true**

### Project tests

```text
node --test tests/test_essay_browser.js tests/test_email_verification_ui.js tests/test_firebase_cloud_ui.js
```

Result: **36 tests passed, 0 failed**. This includes 27 essay UI tests, 8 email-verification UI tests, and the cloud UI smoke test.

```text
python -B tests/test_essay_assets.py
```

Exited 0.

```text
$env:PYTHONPATH='.'; python -B tests/test_firebase_foundation.py
```

Result: **14 tests passed**, including new split-login/cloud-conversion assertions.

### Cloud bundle

```text
python -B -c "from pathlib import Path; from scripts.firebase_prepare import prepare; prepare(...)"
```

Staging bundle: **302 files**, `production_ready: false`.

Static checks of the generated bundle:

- teacher and student split login markup;
- teacher cloud copy and cloud email input;
- local register removed and `#cloud-signup-ui` mounted;
- cloud student QR copy and hidden login form;
- login transition code, cloud signup animation call, and email link panel target.

## Not verified / remaining limitations

- Playwright browser suites were **not executed** because Playwright is not installed and package installation was prohibited. Updated selectors/wait conditions were syntax-checked; equivalent interaction checks were run through headless Chrome CDP.
- Physical school tablets, Chromebooks, phones, real touch hardware, and school Wi-Fi were not tested.
- No authenticated cloud/Firebase login screen was opened in a browser; cloud verification is a generated-bundle/static check plus unit tests.
- No deployment, production-data access, or production performance test was performed.
- Password recovery was not exercised end-to-end (the form is present and its existing handler was not changed); recovery requires a real/synthetic issued recovery code.
- Visual screenshot review is headless Chrome evidence, not a physical-school-device review.
