# LOGIN-SCREEN-20261023

## Goal

Redesign the teacher and student login screens as a calm split layout: a dark charcoal story panel on the left and a white sign-in panel on the right. Preserve all authentication, signup/recovery, student access-code, cloud email verification, and post-login routing behavior.

## Approved file scope

- `교사용_프로그램/essay.html`
- `학생용_프로그램/essay.html`
- `학생용_프로그램/essay.css`
- `학생용_프로그램/essay.js`
- `cloud/site/cloud-email-verification-ui.js` only to place the existing email-verification link inside the new sign-in panel
- `scripts/firebase_prepare.py` only if a cloud conversion string must be preserved or narrowly adjusted
- related UI/browser regression tests and `.mece` reports

## Required behavior

- Teacher: dark left story panel with ThinkGrow/생각쑥쑥 branding, factual program introduction, and three actual feature notes; white right login panel with title, guidance, existing form, account creation, recovery, privacy text.
- Student: same split structure with student-specific story; retain student ID/access-code login and no teacher signup/recovery.
- Initial auth display: left/right panels fade in with a short horizontal move and 100–160ms stagger.
- `prefers-reduced-motion`: no entry/leave animation, no hidden delay.
- Successful explicit login/registration after auth and initial data load: login screen fades/up and main screen appears without a blank gap; form remains until the transition is complete.
- Failed login/network error keeps the login screen and existing error notice.
- Session restore: never show the login screen and never play the login-success animation.
- Reauthentication preserves current existing behavior.
- Teacher login timing measurement must exclude the new visual transition duration.
- Session/role checks, login and register/recovery endpoints, form IDs/field names, student code login, cloud signup/email verification, and post-signup setup routing remain unchanged.
- Responsive: wide screens side-by-side; narrow or portrait screens stack story above login with page/panel scrolling; no clipped controls.
- Preserve keyboard focus, autocomplete, validation, error text, 44px targets, high-contrast/large-text behavior, and accessible main focus after login.

## Constraints

- No server API, database, auth-policy, submission, or grading changes.
- No commit, push, deployment, package installation, or production-data access.
- Use synthetic/local verification only.
- Preserve all existing uncommitted navigation/dashboard changes.
