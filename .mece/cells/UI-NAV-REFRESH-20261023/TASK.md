# UI-NAV-REFRESH-20261023

## Goal

Replace the teacher's long left menu and scattered header links with four adjacent top-level menus, add accessible hover/click/keyboard dropdowns, make the shell responsive, and simplify the student menu into three groups without changing feature behavior.

## Approved file scope

- `교사용_프로그램/essay.html`
- `학생용_프로그램/essay.html`
- `학생용_프로그램/essay.js`
- `학생용_프로그램/essay.css`
- `scripts/firebase_prepare.py`
- related UI/browser regression tests and `.mece` reports
- documentation only where the UI contract is described

## Required behavior

- Teacher top row: logo, 수업하기, 자료 준비, 활동·기록, 학급·설정, user/logout.
- Logo returns to the role home/dashboard.
- Existing menu destinations remain reachable, including legacy class links and online-only game/vote visibility.
- Dropdowns: hover for fine pointers, click/tap toggle, keyboard Tab/Enter/Space, Escape, outside click, one open at a time, no screen change on open.
- Class selector remains visible at the top of the workspace.
- Current category and screen name are visible.
- Student groups: 내 수업 / 함께 활동 / 내 기록·설정, connected to existing views and links.
- Preserve `beforeNavigate`, `cleanup`, autosave, submission, logout confirmation, role checks, QR entry, and publication rules.
- Responsive layouts must not create horizontal overflow or clip answer tools.
- Reduced-motion, high-contrast, large-text, and focus-visible behavior must remain.

## Verification

Use synthetic data and documented local checks. Do not deploy or use production data.
