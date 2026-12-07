# Claude review — teacher card menu: buttons that lead into a hidden card (2026-12-07)

Wave run with OpenCode 1.19.6 on xingchi `gpt-6.1-sol` (`.mece/tools/oc-cell-runner.mjs`, 5 slots; logs in
`.mece/runs/TSB-*/`). Every cell wrote only its `REPORT.md`; `git status` after the run showed no other file
changed by a cell. Run times: A 49 min, B 27, C 12, D 63 (one upstream retry), TEST-ENV 7.
The first attempt stalled because OpenCode kept its data inside the repo and snapshotted itself; the runner now
keeps it under the system temp folder.

| Cell | Paths into another top-level card | Not applicable | To check |
| --- | ---: | ---: | ---: |
| `TSB-JUMP-A-20261207` (essay.js) | 11 | 10 kinds | 0 |
| `TSB-JUMP-B-20261207` (12 essay-* files) | 7 | 22 groups | 1 (the sidebar already had reveal(); not a defect) |
| `TSB-JUMP-C-20261207` (inquiry, learning-ui, showcase) | 4 | 68 | 1 (`marketplace-share=problem` start-up: covered by reveal()) |
| `TSB-JUMP-D-20261207` (other cloud/site scripts) | 24 | 58 | 0 |
| `TSB-TESTENV-20261207` | both Python failures = missing setup (vote `npm ci`; Tesseract `kor` + Nanum font), not code defects; matches CI | | |

How each kind was handled (checked against the code; browser-checked where marked ✓):

1. **Focus / scrollIntoView / `#anchor` / opened `<details>` into a hidden card** (A: 익명 비교 화면, settings
   shortcuts ✓; B: problem edit ✓, video edit, template details; C: share auto-open) — general fix in
   `teacher-sidebar.js`: `reveal()` wraps `focus()` and `scrollIntoView()`, handles `hashchange`, in-page
   `#` link clicks and `open` set by code.
2. **A pressed button whose result lands in another card's list** — the action names that card with
   `TeacherSidebar.choose(title)` (shown now and after the redraw; wins over a fresh card once; '전체 보기' kept):
   A: invite accept, class restore, class archive, CSV import, assignment deploy ✓; C: copy into problem bank,
   reflection / remedial assignment, course create ✓; D: diagnostics path change / editor open / save, attendance
   load ✓ / apply notice, focus start, guardian weekly share, quest copy / hand-out, new vote.
3. **Left as is, by choice**: single student registration (the teacher usually registers several in a row; the
   credentials dialog shows the result), automatic refreshes and polling (D10 diagnostics poll, D18 vote refresh,
   attendance badges), date change, guardian approve/disconnect, quest share/unshare, wellbeing class change and
   record saves/deletes (a notice confirms; the teacher stays where they were working).
4. Also: picking a folded card (`foldCard`, e.g. 새 과제 배포) from the menu now opens it ✓.

Not browser-checked: video activities, lesson-template details, guardian, wellbeing, vote, diagnostics and quest
flows (no synthetic data for them in the local seed); covered by the static test in `tests/test_teacher_sidebar.js`.

# Codex review — UI navigation refresh

## Teacher map editing — city-building workflow (2026-10-28)

Cell `EW-CITY-EDITOR-20261028` is implemented in the EduWorld 3D prototype. Teachers can drag a hand-drawn spline road into the manual road graph, attach its endpoints to an existing road node or split a road segment at the chosen contact point, and choose a road width. Building placement now has an optional grid and a roadside alignment assist that uses the registered footprint and entrance direction; teachers can switch the assist off for unaligned free placement. A footprint and entrance marker previews the placement before the click. The editor, collision validator, and 3D foundation sampling now use the rendered model's Y-axis rotation convention for consistent orientation.

Limits: the road graph remains capped at 100 nodes and 120 segments, lessons at 64 KB, and existing terrain, water, slope, spawn-connectivity, destination-reachability, and asset-collision rules still apply. Switching from generated roads to manual mode imports spawn-to-destination routes and nearby connected roads that fit the graph limits; it cannot retain every generated road in large layouts. A geometric road crossing only becomes a connected junction when the new stroke snaps to the existing road. Bridges and indoor access are outside this cell. Existing saved lessons are not batch-converted.

Static source review only. No automated tests or browser/runtime validation were run. No commit, push, or deployment.

Details: `.mece/cells/EW-CITY-EDITOR-20261028/REPORT.md`.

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

## Codex final review — public home (2026-10-24)

Cell: `PUBLIC-HOME-20261024`. Result: **local implementation and final review complete; the new homepage is not deployed**.

Compared Zcode's task/report and actual changes against the source checksums and scoped copies saved before delegation. The initial changes to pre-existing files were limited to the Hosting root builder and foundation tests. Teacher/student credentials, QR entry, backend identity, login HTML, and popup source matched the saved baseline before Codex's follow-up corrections.

Codex reproduced and fixed narrow-phone/large-desktop headline word breaks, the mobile sticky-header anchor obstruction, misleading QR-or-credentials wording, insufficient small-text contrast, keyboard panel access and no-JS feature/menu access. Corrected the pre-existing teacher cloud login-context conversion and aligned stale student-login assertions with the already approved direct ID/6-digit-code contract. Added one early native-dialog capability guard to the existing common popup so its intended inline fallback works in unsupported environments; no authentication, saving or QR behavior was changed.

Independent checks: Foundation **14/14**, build source **3/3**, common assets **5/5**, Node UI **28/28**. Actual local Chrome behavior **54/54**, with **35 layout records across 11 viewport sizes** including 320/390px phone, tablet, short landscape, 1280/1440px PC and 1600/1920px desktop. Verified direct teacher/student links, 6-digit student input, PC/phone reauthentication dialogs and focus restoration, tabs, menus, reduced motion, no-JS content and absence of homepage API/external requests. Inspected final PC/tablet/phone captures. Hosting build: 304 files, 10,704,203 bytes. Whitespace check passed (line-ending notice only).

Evidence: `.mece/runs/public-home-20261024/codex-review/`; detailed findings, fixes, commands and limitations: `.mece/cells/PUBLIC-HOME-20261024/CODEX_REVIEW.md`. The original Zcode report records its earlier state and is preserved.

No commit, push, deployment, package installation or production-data access was performed. Browser checks used a loopback static server and synthetic API responses after granting local network access; the first sandbox-only socket failures are not counted as product failures. No physical-device, school-network, real-account, or actual browser-UI 200% zoom claim is made. The 640px reflow check is a CSS viewport equivalent only. No unresolved blocker was found within this local homepage scope.


## Authorized Hosting release — 2026-10-24

The user explicitly requested online deployment after final review. Codex directly deployed the prepared public homepage and teacher/student notice UI to `schoolclassscorecheck`, then the production-configured administrator notice UI to `thinkgrow-admin-schoolclassscorecheck`. This supersedes the earlier local-only status; Zcode did not deploy.

- Platform release: `sites/schoolclassscorecheck/releases/1792790495329000`.
- Administrator release: `sites/thinkgrow-admin-schoolclassscorecheck/releases/1792790530262000`.
- Rebuilt platform output: 304 files / 10,704,203 bytes. Administrator output: 4 files, built with the current production project's public Firebase configuration, not demo defaults. Existing admin HTML escaping test passed.
- Every published asset was downloaded and SHA-256 compared: **308/308 matched**. Public health/readiness and administrator health were healthy. Existing active backend revision `think-grow-api-00035-bfv` and image digest remained unchanged.
- Fresh anonymous Chrome checks: **33/33 passed**, zero JavaScript exceptions, zero mutation requests. Covered home at 1440/768/390px, feature tabs, mobile menu, teacher/student login paths, numeric six-digit student input and administrator popup rendering. The popup was triggered locally in the fresh browser; no real session was revoked. An initial browser-driver assertion used a nonexistent selector; corrected the driver to the existing login form, with no product source change.
- No production account/data changes, backend deployment, synthetic account creation, Git commit or push. No real-account login or physical-device validation was performed for this static UI release.

Receipt: `docs/public-home-release-2026-10-24.json`. Browser records and screenshots: `C:\Users\oswtv\Documents\Codex\2026-10-22\thinkgrow-handoff-2026-10-22\work\public-home-deploy-20261024`. Previous release identifiers/configuration are retained in the receipt for rollback.

## Marketplace follow-up — 2026-10-24

Cell: `MARKETPLACE-FOLLOWUP-20261024`. Result: **local marketplace follow-up complete; no online release was performed**.

Fixed stable multi-stream search pagination and cursor progress across filtered or revoked records; made subject/grade search independent of a partial first-page facet list; corrected typed detail links, browser back/forward behavior, and an unsupported sort choice. Added permission-checked, source-ZIP-only sharing for deployed server games with explicit rights/privacy confirmations and approval, image, archive generation, and package integrity checks. Unified question/static-game/server-game reports under the existing reviewer authorization, with type-aware moderation UI and withdrawal blocking future marketplace retrieval. The publisher history cap now selects the newest 200 problem shares deterministically. Added Firestore indexes and backup/audit collection rules.

Verification: marketplace **32**, server-game pipeline **43**, learning extensions **44**, question package sharing **13**, game package **9**, and essay asset checks passed; controlled cloud UI smoke **14/14**. The game-sharing suite had **1 pass / 15 skips** because its demo Firebase emulators were not running. Python/JavaScript syntax, index JSON, managed Hosting bundle asset checksums, and whitespace checks passed. Local Hosting bundle: **307 files / 10,756,988 bytes**.

No commit, push, deployment, emulator startup, package install, or production-data access. Firestore indexes remain undeployed, so the API/Hosting changes are not live. The server-game path is file-only; no marketplace install/run capability or live-account/browser flow was tested. Full detail: `.mece/cells/MARKETPLACE-FOLLOWUP-20261024/REPORT.md`.

## EduWorld integration — 2026-10-24

The user requested merging `codex/eduworld-stage4` into the ThinkGrow deployment checkout and ensuring EduWorld appears in the integrated game control room. Merge commit: `2e876d0` (`Merge EduWorld game integration`) on `codex/integrate-remote-main-20261019`. Existing unrelated local modifications were preserved and not included in the commit.

EduWorld 3D is registered as a built-in bundled game in the online teacher game control room, with student and teacher paths and the bundled-engine entry allowlist. The Cloud Run game gateway and local signed-identity relay are connected. The Firebase source allowlist and Docker context include the runtime and all 12 current GLB assets; future nested GLBs are selected safely.

Verification: ThinkGrow gateway/hub and EduWorld route checks **23/23**; online control-room catalog assertion **1/1**; EduWorld synthetic regression **95/95**; Firebase build-source selection **4/4**; synthetic local Python gateway passed. The first sandbox-only full-suite run was blocked by local socket and temporary-write restrictions; the same documented suite passed with loopback access authorized. No production account/data access, push, or deployment occurred. The local unsigned module remains uninstalled pending the normal signing process. Full cloud game-runtime suite still needs `교사용_프로그램/pico/node_modules/ws`; no dependency was installed.


## 2026-10-24 EduWorld / marketplace production release verification

The user explicitly approved the temporary maintenance impact, this exact synthetic signup decision, release activation, and cleanup. The candidate was first staged without production traffic. During the approval wait, traffic was returned to the prior active revision. The normal administrator UI approved the exact synthetic request; no approval or school policy was manufactured.

The immutable Cloud Run build is now active on `think-grow-api-00037-6dp` at 100% traffic. Hosting release `1792818016990000` serves all 307 prepared files (10,757,016 bytes), with every public SHA-256 and size matching the preparation manifest. The two additional Hosting files are Firebase-managed initialization endpoints. Three missing composite indexes were added and reached READY without modifying existing records or indexes. The marketplace module was added to both deployment-source and Docker allowlists after preparation caught its omission.

The actual synthetic signup release probe passed 51 checks across direct Cloud Run and Hosting endpoints, including unapproved signup denial, administrator approval, registration, login, session restoration, unconfirmed policy data denial, Origin rejection, active session revocation, and exact fixture cleanup. Auth/profile/request/school/invite cleanup was verified; audit/idempotency and hashed TTL records remain. The release health/readiness endpoints return 200; unauthenticated class and marketplace requests and the EduWorld engine route return 401.

EduWorld runtime registration and 12 GLB assets are included. Live multiplayer classroom gameplay and production marketplace publish/download flows were not exercised: the synthetic teacher retained unconfirmed school policy and no student records were created. This release receipt does not upgrade prior local synthetic coverage to live feature-parity certification. No Git commit or push was performed.

Evidence: `.mece/runs/release-verification-20261024/final-live-verification.json`, `docs/live-school-signup-release-2026-10-22.json`, `cloud/DEPLOYMENT_REPORT.md`, and the `eduworld_marketplace_release` receipt in `cloud/deployment-state.json`.


## 2026-10-24 game admission origin correction

The reported live Alley8 teacher launch failed at the runtime's strict Origin check. A real-browser two-origin loopback reproduction showed that the Hosting document's `no-referrer` policy serialized the cross-origin form Origin as null. Document-level `strict-origin` metadata corrected the source Origin while exposing only the origin, with no change to server authentication or Origin allowlists. The two source entry pages and generated teacher game-hub alias were deployed in Hosting release `1792819259820000`; the remaining 304 built files and the active backend revision were unchanged.

Foundation regression: 14 passed. All three changed public file hashes matched, and actual runtime probes still denied null/foreign Origin (403) and invalid tickets (401). The user's existing Alley8 room successfully opened its real teacher host and showed `서버 연결됨` after the page refresh. No room restart or code rotation was performed. Student and multiplayer gameplay were not exercised. Evidence: `.mece/runs/engine-origin-20261024/REPORT.md` and `verification.json`.

## Codex review — A01 teacher integrated action list (2026-10-25)

Compared `.mece/cells/A01-TEACHER-ACTIONS-20261025/TASK.md` and `REPORT.md` with the current UI, service routes, authorization checks, and actual changes. Static review passed for the requested A01 scope: one dashboard list covers grading, missing submissions, general-task verification, peer-review moderation, and explicit help requests; existing dashboard charts remain; rows route to existing screens; no server/API/schema, authentication, database, or deployment changes were introduced. The dashboard uses existing scoped endpoints and does not use `analyze` permission for these action categories. Help-request detail reads only the latest explicit `need_help` reflection and remains inside the existing protected assignment report.

Independent checks: `node --check` passed for `학생용_프로그램/essay.js` and `essay-extra.js`; `git diff --check` passed for the three A01 UI files. No automated tests or browser/manual runtime checks were run, in line with the A01 cell constraint. The implementation is approved for static review only; local/online runtime behavior and real co-teacher permission combinations remain unverified.

Review note for a later A01 polish: grading, peer-review, and help-request rows currently display and sort using the underlying assignment due date. That date is a student assignment deadline, not necessarily a teacher processing deadline. The UI gives class/activity context, so this is not a blocker to proceeding with A02, but future copy/sorting should distinguish assignment deadline from the age of teacher work waiting.

## Codex review — A02 student integrated activity home (2026-10-25)

Compared `.mece/cells/A02-STUDENT-TODOS-20261025/TASK.md` and `REPORT.md` with the student-home implementation, game participation route, and current changes. The evaluation assignment, student-scoped general-task, and authenticated running-game cards use existing routes; announcements remain outside task counts; no server/API/schema/authentication change was made. Inquiry cards were intentionally omitted and the absence of a safe student-specific assignment listing is documented, as required by the task boundary.

Independent checks: `node --check` passed for `학생용_프로그램/essay.js`; `git diff --check` passed for the A02 UI files. No automated tests or browser/runtime checks were run, as required by the A02 cell.

Follow-up review: the scheduled-assignment filter correction is now present in `학생용_프로그램/essay.js`: scheduled activities remain discoverable in `전체 활동` and are excluded from `지금 할 일`. The same expected behavior is recorded in the A02 manual checklist. `node --check 학생용_프로그램/essay.js` and `git diff --check -- 학생용_프로그램/essay.js 학생용_프로그램/essay.css` pass. A02 passes static review within its approved no-API scope. Inquiry-assigned activity cards remain deferred because the existing API has no safe student-specific listing route; the existing inquiry navigation is preserved. This is a known unimplemented activity type, and runtime/browser behavior remains unverified.

## A06 achievement-standard evidence aggregation (2026-10-25)

Cell: `A06-STANDARD-EVIDENCE-20261025`. Result: **implemented and verified with synthetic tests; not committed or deployed**.

The teacher learning-analysis screen reported fabricated achievement-standard rows (every release standard emitted with `assessed: True` and `assignment_count: 1`). A06 replaced the standards block in both `cloud/learning_extensions.py` (`get_learning_analysis`) and `서버/essay_stage2.py` (`learning_analysis`) with evidence-based aggregation.

Aggregation contract (identical in both backends):

- Eligible standards are only the analyzing teacher's own, non-archived `curriculumStandards` whose release is owned and non-archived. The legacy `standards` collection is never mixed in.
- Linkage comes from each assignment's saved standard snapshot (`snapshot.learning.standards` in cloud; `problem_learning_specs.document` JSON matched by exact id in local), not from live-catalog guessing. The old local `LIKE '%' || id || '%'` match was removed.
- Draft and archived assignments are not evidence; a standard referenced only by a draft is reported with `assignment_count = 0`.
- `submitted_count` / `evaluated_count` / `published_count` count distinct active students on the current answer version (submitted_at present, `submission_status` ∈ {submitted, resubmission_complete}), with a confirmed grading, and with a public latest confirmed grading respectively. `revision_allowed` and previous-version grading do not count.
- Fields: `id`, `code`, `body`, `subject`, `grade_band`, `content_area`, `assignment_count`, `submitted_count`, `evaluated_count`, `published_count`, `latest_submitted_at`, `latest_evaluated_at`, `status`, `status_label`. The misleading `assessed` field was dropped; no answer bodies, student names, or reflection notes appear; no learning level is implied.
- Statuses: `unlinked` 미연결·미평가, `awaiting_response` 과제 배정·응답 대기, `pending_review` 응답 제출·교사 확인 전, `evaluated` 교사 평가 기록 있음. Rows are capped at 200, and both backends return `standards_scope_note`.

Permission boundaries are unchanged: cloud keeps `authorize_teacher_class(uid, class_id, action="analyze", roster=True)`; local keeps `role(... 'teacher')` + `class_access(db, actor, class_id, 'analyze')`. Standard/release ownership and class membership are re-checked inside the aggregation.

UI: the existing `statisticsView()` gained a scope note (the since/until/student filters apply to score records only; the standard aggregation is class-wide cumulative) and a new `standardsEvidenceCard()` with distinct loading/error/empty states and a results table. No top-level menu was added. No standard-scoped deep link into an assignment/answer screen exists, so no button was added.

Verification: `test_essay_stage2.py` **24 passed**; `test_firebase_learning_extensions.py` **45 passed**; `node --test tests/test_firebase_cloud_ui.js` **1 passed / 14 scenarios**; `node --check` on `essay-extra.js` and the UI test passed; `git diff --check` clean (line-ending notices only). A06 additionally repaired two pre-existing A02-caused mocks (`general-tasks`, `/api/games/participation`) in the shared UI smoke; no product code was changed for that. Full detail: `.mece/cells/A06-STANDARD-EVIDENCE-20261025/REPORT.md`. No DB migration, external service call, package install, commit, push, deploy, or production-data access. Verification is synthetic; no live cloud/Firebase or browser session was exercised.

Codex review independently confirmed that both backends use exact saved-standard IDs, active class membership, current submitted answer versions, and confirmed grading records while retaining the `analyze` permission gate. The local suite initially could not write to the sandbox system temp directory; rerunning with its synthetic temp files under `.mece/runs/a06-codex-verification-20261025/` passed all 24 tests. Cloud service tests passed 45/45 and cloud UI smoke passed 14/14 scenarios; JavaScript syntax and scoped whitespace checks passed. Codex corrected one misleading explanatory sentence in `학생용_프로그램/essay-extra.js` so it distinguishes assignment counts from distinct-student counts; the UI smoke passed again afterward. No live browser or production behavior was tested.

## A08 cross-game common learning report (2026-10-25)

Cell: `A08-GAME-COMMON-REPORT-20261025`. Result: **implemented and verified with synthetic tests; not committed or deployed**. A09 is out of scope.

The teacher found no single view of what actually happened per game in a class and how far the record could be trusted. A08 adds a read-only, evidence-only report to the **existing online teacher game console** (`cloud/site/cloud-games.html` + `cloud-games.js`, `수업 운영` panel), not the learning-analysis screen: the task names `cloud-games*.js`, the console already owns class selection and the per-class teacher permission, and A06 had just extended the learning-analysis screen.

Backend: new `GET /api/games/report?class_id=…` → `GameService.get_class_game_report(actor, class_id)`, gated by `_verify_class_access(..., required_role="teacher", action="read", roster=True)` (an additive `roster` kwarg was added; existing callers keep `roster=False`). The report streams only real, stably stored records scoped by `class_id` — no new event collection, game-engine edit, schema change, or migration.

Trust tiers stay separate, and a game appears only if it has at least one real record:

- **Participation** (`gameRooms`) = connection record only, restricted to active class members; never a play or result claim.
- **Self-report** (`gameActivityLogs`, where device minigame submissions land with `official_grade: False`) = `verified: false`, labelled as student self-report and never treated as a learning outcome.
- **Server-graded question results** (`gameContentSessions` + `gameContentProgress` + `gameContentAttempts`) = `verified: true`, and only for finished sessions (`status ∈ {completed, stopped, ended}`); a running session is still changing and is never evidence.

Per-student fields for question games are only those the record carries. `first_attempt_at` / `first_attempt_correct` / `latest_attempt_at` / `latest_attempt_correct` come from `gameContentAttempts`; when only the cumulative `attempts` count exists they stay `null` and the game gains the note that the first attempt is not shown — a first result is never fabricated. Each game carries `record_kind` (`verified_results` > `activity_log` > `participation` > `no_records`), `sources`, and provenance `notes`. No cross-game total, rank, grade, or learning level is computed; no game score is linked to official grades or class economy; reflection assignments are not linked because no stable game id exists. The response carries a `scope_note` stating all of this.

Frontend: `refreshStatus()` ends with `await refreshGameReport()`. `refreshGameReport()` shows a distinct loading state, a distinct fetch-error state ("게임별 리포트를 불러오지 못했습니다: …" — never rendered as 0-count or non-participation), and a distinct empty state ("이 학급에는 아직 저장된 게임 기록이 없습니다. 결과가 없다는 뜻이며 조회 오류가 아닙니다."). A monotonic request id prevents a stale class response from overwriting a newer one, and a `#game-report-refresh` button re-fetches on demand. There is no top-level menu.

Verification: `test_game_report.py` **9 passed**; `test_game_content.py` **7 passed**; `test_firebase_game_sharing.py` **16 passed / 15 skipped**; `node --test tests/test_firebase_game_sharing_ui.js` **1 passed / 0 failed** (report scenario asserts the class-scoped request, provenance labels, verified/self-report/participation separation, and the load/error/empty states); `node --check` on `cloud-games.js` and the UI test passed; Python AST parse of `game_service.py` and `game_routes.py` passed; `git diff --check` clean (line-ending notices only). Full detail: `.mece/cells/A08-GAME-COMMON-REPORT-20261025/REPORT.md`.

Known limits recorded in the cell report: the on-premise `교사용_프로그램/game-hub.*` console was deliberately not modified; non-question games currently have no trustworthy cloud result record, so they can never reach `verified_results` without a new game event contract (forbidden here); reflection-to-game linkage is deferred pending a stable identifier; performance was not load-tested; and verification is synthetic (in-memory `MockFirestore` + `vm` DOM harness, no live cloud/Firebase or browser). Separately, `node --test tests/test_cloud_games_runtime.js` fails because an earlier uncommitted cell changed `cloud/games_runtime.js` `rewriteHtml` to a 5-argument signature while that test still calls it with 4; this is not an A08 change and was left untouched. No schema migration, external service call, package install, commit, push, deploy, or production-data access.

### A08 independent Codex review

The initial review reran the report, content, UI, syntax, and whitespace checks and found two gaps: empty rooms created a `no_records` row, and an old class response could render after a class switch. Product code was not changed during that review. The following scoped correction addressed both findings; the independent re-review below accepted A08.

### A08 review fixes applied (2026-10-25)

Both review findings were fixed within the approved A08 scope; no other cell or product behavior was touched.

1. **Empty room no longer creates a row.** `cloud/game_service.py` now skips a `gameRooms` document when it has no active-roster participant, before creating the game entry. A game with an otherwise empty room still appears if it has a self-report activity log or finished question results, and those sections render normally with `participation: null`. Regression `test_empty_rooms_do_not_create_rows_but_other_records_remain` covers `participants: {}` and inactive/unknown-only participants (excluded) plus an empty room with a real activity log (kept, `record_kind: "activity_log"`, `sources: ["activity_log"]`, `participation: null`); `test_only_games_with_records_appear` was updated alongside it.
2. **Class switch invalidates the pending report immediately.** `cloud/site/cloud-games.js` increments the report request id and clears the card to a neutral message in the class-change handler before `refreshStatus()` runs. `refreshGameReport()` now renders success or error only when both the captured request id and the captured class id still match the current selection; the no-class branch also invalidates the id. The UI harness defers class A's report, switches to B, returns A's report before B's status resolves, asserts A never renders, then completes B and asserts B renders; it also asserts deselecting the class clears the previous result.

Re-verification: `test_game_report.py` **10 passed**; `test_game_content.py` **7 passed**; `test_firebase_game_sharing.py` **16 run, 1 passed / 15 skipped** because the demo Auth+Firestore+Storage emulators are not running; `node --test tests/test_firebase_game_sharing_ui.js` **1 passed / 0 failed**; `node --check` on `cloud-games.js` and the UI test passed; Python AST parse of `game_service.py` and `game_routes.py` passed; `git diff --check` clean (line-ending notices only). Second independent review: **A08 accepted**. Still uncommitted and undeployed; no schema change or production-data access. A09 is unblocked for a separate scoped implementation task.

## A09 class-time help-request queue (2026-10-25)

Cell: `A09-HELP-REQUEST-QUEUE-20261025`. Result: **implemented and verified with synthetic tests; not committed or deployed**.

Students could mark `need_help` in a reflection (surfaced by A01 inside an assignment report), but there was no class-time request a student could explicitly raise from the assignment, inquiry, or game screen and no persisted acknowledgment/finish state. A09 adds that queue on the existing surfaces: the student widget on the assignment answer view, inquiry workspace, and local/cloud game content screen; the teacher's existing dashboard `도움 요청` filter; and a read-only card in the assignment report. No top-level menu or duplicate help list was added.

Backend (cloud `cloud/learning_extensions.py`, local `서버/essay_stage2.py`): one stable request per logical `(context_type, context_id, student_id)` with an opaque, collision-free id (`hr1_` + unpadded URL-safe base64 of the JSON tuple). Ids are never parsed by splitting; stored legacy `type__id__student` rows remain readable by exact id and are matched for dedupe/reopen by their `context_type`/`context_id`/`student_id` fields. Statuses are exactly `requested` -> `acknowledged` -> `resolved`; same-status changes are idempotent; any other transition is 409; only `acknowledged`/`resolved` are accepted targets. Every real change persists `acknowledged_at`/`acknowledged_by`/`acknowledged_by_id` or `resolved_at`/`resolved_by`/`resolved_by_id`, appends a history entry, and writes an audit record. Cloud storage is the `helpRequests` collection (also a class-scoped backup rule, not a restore target); the backup copies the whole request document — student id/name, class/context, status, handler/time, and history — and never reflection notes or answer text. Local storage is the `help_requests` table created with `CREATE TABLE IF NOT EXISTS`, so `STAGE2_SCHEMA_VERSION` remains `7` and the question-package format is unchanged.

Duplicate/repeat semantics: while a request is `requested` or `acknowledged`, a repeated click returns the existing row with `created: false` and does not start a new cycle. After `resolved`, the same student's next explicit request reopens the same row/row in place, increments `request_count`, clears the acknowledgment/resolution fields, and appends `requested`. Reads, page refreshes, and legacy reflection reads never reopen a request. Full history is retained; the stored status is always the latest.

Permissions: creation requires the authenticated student actor and active class membership, validated through the existing assignment authorization (published, assigned, active member) for assignments, the activity's class for inquiry, and (cloud) a running `gameRooms` row or (local) a known game/content session for games. A supplied class that disagrees with the derived class is 403. Teacher reads/status changes require the existing class `action="read"` + `roster=True` permission; no `analyze` permission is required, co-teacher read grants work, and revoked/foreign grants are denied. The student own view filters by the authenticated student id and active memberships; the widget further restricts to its own `context_type`/`context_id` and never falls back to another context. There is no anonymous or whole-class help endpoint, ranking, or score.

Legacy synthesis: only a student's latest reflection for an assignment is considered, and only when that latest explicit choice is `need_help`; a later `confident`/`confused` reflection supersedes an older help request. It is synthesized as a read-only `requested` row (`source: "reflection"`). Draft assignments are skipped; free text and `confused` never create a request. Nothing is materialized while reading. A teacher status change materializes the stable cloud document/local row, reusing an existing row for the same logical tuple (including a legacy-format id) rather than adding a duplicate; the reflection record is never modified. The note is never selected into the contract (the local query reads only student id/time; the cloud synthesis drops it), and tests assert the note and the `note` key never appear in teacher or student payloads.

Frontend: the shared `학생용_프로그램/help-request-widget.js` has distinct loading, empty, requested, acknowledged, resolved, load-error (with retry), and send-error states. It disables the button while sending or while a request is active and skips loads during a send. A monotonic load token invalidates older in-flight status reads when a send or newer load starts; stale success and stale error responses are ignored, so a just-submitted request cannot be visually reverted to empty. The assignment widget is available while answering, not only after submission. Status refresh is mount/action for assignments, every fourth 4-second poll for inquiry, and 20 seconds for game content. Teacher rows show requester, class, context, request time, status, and handler; `requested` rows offer `확인`, `acknowledged` rows offer `지원 완료`, and `resolved` rows show a read-only `처리 완료`. Resolved rows remain visible as history but no longer count as pending work. A failed class fetch sets the help count to `null` (`—`/`확인 실패`/`확인 불가`, never `0`) and surfaces the existing partial-failure warning.

Verification: `test_help_request_queue.py` **24 passed** (cloud + local creation/queue/own view, ordered status/handler/time/history/audit, duplicate and reopen, cross-class/role denial, co-teacher permission and revocation, legacy synthesis without note leakage, a later confident reflection superseding an older need_help, no request from free text, inquiry/game validation, student isolation, collision-free ids for delimiter-bearing components, delimiter-bearing and long ids end to end, and legacy-row reuse without duplication); `test_help_request_widget.js` **6 passed** (state transitions, load/send errors, strict own-context filtering, exact payload, double-click single POST, and stale success/error responses after a send); `test_essay_browser.js` **28 passed** (teacher row content, `확인` -> `지원 완료` payloads and reload, resolved read-only row, pending count); `test_essay_stage2.py` **24 passed**; `test_firebase_learning_extensions.py` **45 passed**; `test_firebase_backup_modules.py` **24 passed**; `test_firebase_backup.py` **43 passed**; `test_firebase_backup_consistency.py` **24 passed**; `test_essay_stage3.py` **13 passed**; `test_essay_stage4.py` **20 passed**; `test_question_package_sharing.py` **13 passed**; `node --test tests/test_firebase_cloud_ui.js` **1 passed / 14 checks**; `node --check` on all changed JavaScript passed; a temporary `scripts/firebase_prepare.py` build contained `help-request-widget.js`, referenced it from `essay.html`, and contained `help-request-status` in `essay-app.js`; `git diff --check` clean (line-ending notices only). Full detail and limits: `.mece/cells/A09-HELP-REQUEST-QUEUE-20261025/REPORT.md`.

Review follow-up: three findings were fixed with synthetic regressions: (1) the `helpRequests` backup note now describes the whole request document actually copied by `backup_service.py`, while noting that reflection notes and answer text are never part of it; (2) request ids are opaque `hr1_` base64url encodings and legacy rows are matched by stored fields, not `__` splitting; (3) the student widget ignores stale initial status success/error responses so a completed send is not visually erased.

Known limits recorded there: verification is synthetic (no live Firebase/Cloud Run, production data, real account, tablet, or browser session); there is no push notification (status is learned by polling/refresh); cloud requires a running game room while local accepts a known game/content session; resolved rows are not pruned and large-class performance was not load-tested; stored rows for a student who later left a class remain as teacher-readable history; `helpRequests` is backed up but not restored; the widget is mounted on the content game screen only; and the pre-existing unrelated `tests/test_cloud_games_runtime.js` `rewriteHtml` arity failure remains untouched. No commit, push, deploy, package install, schema-format bump, or production-data access.

## A10 assigned inquiry activities on the student home (2026-10-25)

Cell: `A10-INQUIRY-STUDENT-ACTIVITIES-20261025`. Result: **implemented and verified with synthetic tests; not committed or deployed**.

A02 deferred inquiry cards because no safe student-specific endpoint existed and the cell could not change APIs. A10 resolves that deferral with one read-only contract on both backends: `GET /api/inquiry/student-activities`. It returns `{"activities":[{"id","class_id","title","status"}]}` only. The local service and `CloudInquiryService` both derive the student from the authenticated session, reject non-students, require active account/class membership, and require an actual `inquiryGroupMembers`/`inquiry_group_members` link whose group belongs to the same activity and is not `inactive`. Local rows additionally require active `class_members` and `users`/`classes` rows. Deleted activities disappear; finished, paused, waiting, and in-progress activities keep their real status. No entry code, other student, group record, reflection, body, or settings field is returned.

Client behavior: `학생용_프로그램/essay.js` adds `탐구 활동` cards to the existing student home with independent `Promise.allSettled` handling. Inquiry failure leaves tasks/games cards intact, shows a partial-source warning, and says `확인된 활동이 없어요` rather than claiming zero assigned activities. No due date is invented. Activity status is never mapped to per-student completion, so inquiry cards never enter `완료한 활동`; `waiting` behaves like the existing scheduled-assignment rule, and `paused`/`finished` stay truthful and out of `지금 할 일`. Cards dedupe by activity and open `inquiry.html?activity_id=<encoded id>` with no code in the URL. `학생용_프로그램/inquiry.js` now handles `activity_id`, calls the existing student workspace API, lets the server re-authorize activity/group assignment, shows the existing login prompt on 401, and resumes the same activity after login. The `code=` join path is unchanged.

Verification: `test_inquiry_workflow.py` **22 passed** (assigned/other/teacher/unassigned/inactive-membership/inactive-account/inactive-group/inactive-class/deleted cases, minimal fields, finished/paused states, route contract, and tampered `activity_id`/foreign `group_id` denial); `test_firebase_inquiry.py` **20 passed** (service and HTTP equivalents, duplicate legacy membership dedupe, role/auth denial, inactive class restoration, tampered workspace denial); `test_jigsaw_inquiry.py` **9 passed**; `test_essay_assets.py` **5 passed**; `node --test tests/test_student_inquiry_home.js tests/test_inquiry_student_entry.js` **7 passed**; `node --test tests/test_essay_browser.js` **28 passed**; `node --check` on both changed JavaScript files and Python AST parsing on all four changed Python files passed; `git diff --check` clean except line-ending notices.

Known limits: no live cloud/Firebase/browser or real-account test; local membership is unique per `(activity_id, student_id)` so duplicate-link behavior is exercised in the cloud service test and the SQL still dedupes; the cloud listing performs per-membership document reads (small per-student lists, not load-tested); finished/paused cards remain openable for review because the workspace does not block them; and the unrelated pre-existing `tests/test_cloud_games_runtime.js` `rewriteHtml` arity failure remains untouched. No schema addition, production-data access, package install, commit, push, merge, or deploy.

## A14/A15/A16 marketplace comparison report (2026-10-25)

Cells: `A14-MARKETPLACE-COLLECTIONS-20261025`, `A15-CLASSROOM-FIT-SEARCH-20261025`, `A16-COPY-AND-ASSIGN-20261025`. Result: **implemented and verified with synthetic tests; not committed or deployed**.

**A14 private collections.** The cloud marketplace now stores teacher-private `teacherCollections` and `teacherCollectionItems` for mixed problem/game references. Owner-only reads, per-owner unique names, idempotent duplicate adds, bounded item counts, exact-set reorder, and reference-only delete are enforced server-side. Each read revalidates the live share and reports `available`, `withdrawn`, `approval_revoked` or `not_found`; unavailable items remain listed but can never be opened, downloaded, copied or assigned through the collection. Version drift is flagged without overwriting the stored reference. Listings contain no package bytes, answers, rubrics or attachments. There is no public or cross-teacher collection. The marketplace is cloud-only because the local server has no marketplace/share subsystem, so no duplicate local marketplace was built. UI: `내 컴렉션` and `컴렉션에 담기`.

**A15 classroom-fit search.** Search adds exact stored standard ID/code matching, duration buckets (`under20`, `20to40`, `over40`, `unknown`), device/material filters, and review status/history. Values come only from existing stored metadata (`package.learning_spec.standards`, `estimated_minutes`/`duration_minutes`, `required_devices`/`required_materials`, publish and learning-review evidence, approval source, review history). Missing data stays `unknown`; a recorded empty list means "none required" and never matches `unknown`; no value or reviewer is invented. Search rows and detail use the same `fit` payload and existing filters/cursor paging still work. The UI adds the fit filter row, card chips, and a `수업 적합 정보` table with explicit `미기록` labels.

**A16 copy-and-assign.** `POST /api/marketplace/copy-and-assign` requires explicit review consent and an idempotency key, revalidates the live share and previewed version, and reuses the existing problem preview/import and assignment/bundle contracts. It records provenance on copied problems. If an imported copy's learning review is incomplete, the assignment is forced to draft and the response says `visible_to_students: false`; `draft: false` cannot override the review gate. Static games reuse `install_game_share` and the existing game-reflection assignment, which now accepts optional start/due/student/allow-late while keeping default behaviour. Server-game shares remain source-only (`SERVER_GAME_SOURCE_ONLY`). The teacher-scoped `marketplaceCopyJobs` ledger returns a stored completed result on retry, rejects a changed request under the same key (`COPY_ASSIGN_IDEMPOTENCY_CONFLICT`), reports an active job as in progress, and permits retry after a recorded failure. UI: `복사 후 바로 배정` with class, schedule, draft, consent, fresh idempotency key, and explicit published/draft messaging.

Verification: `test_marketplace.py` **47 passed**; `test_firebase_learning_extensions.py` **45 passed**; `test_firebase_backup_consistency.py` **24 passed**; `test_firebase_backup.py` **43 passed**; `test_question_package_sharing.py` **13 passed**; `python -m py_compile` on touched modules passed; `node --check cloud/site/marketplace.js` passed; `validate_coverage()` passed with 122 classified collections.

Known limits: no browser, live Firebase/Cloud Run, production-data or real-account test; marketplace is cloud-only; A15 has no authoring form for duration/devices/materials and added no composite index; ~~A16 bundle retry has a small crash window because `create_bundle` has no migration key~~ (fixed 2026-10-25: `create_bundle` now takes the same 64-hex `_migration_key` as `create_assignment` and returns the existing bundle on retry); the game reflection assignment is always published and the response only claims the static game package is installed, never that an unapproved game can run. Full detail: the three cell `REPORT.md` files. No schema migration, package install, commit, push, merge, deploy, or production-data access.

## A03 weekly calendar comparison report (2026-10-25)

Cell: `A03-WEEKLY-CALENDAR-20261025`. Result: **implemented and verified with synthetic tests; not committed or deployed**.

A weekly calendar is attached to the existing teacher `수업하기` (`주간 수업 달력`) and student `내 수업` (`주간 일정`) areas. It uses only stored schedule fields: assignment `starts_at`/`due_at`, general-task `due_at`, and published-announcement `published_at`. Teacher requests general tasks and announcements per accessible class with independent `Promise.allSettled` handling; students use the existing unscoped endpoints. The screen provides previous/this/next week navigation, local times, source labels, class names, real statuses, per-source counts, missing-schedule counts, partial and complete failure warnings, and explicit notes that inquiry, games, and timetable slots are not placed. A failed source is never rendered as an empty week or zero activities.

No timetable, period, subject-slot, or calendar-event schema was added; no server or cloud file changed. Empty weeks stay empty by design. A small CSS block adds responsive and high-contrast styles. Assignment/task/announcement actions reuse the existing teacher and student screens.

Verification: `node --test tests/test_week_calendar.js` **5 passed**; `test_student_inquiry_home.js` + `test_inquiry_student_entry.js` **7 passed**; `tests/test_essay_browser.js` **28 passed**; `node --check` on the controller and new test passed; `git diff --check` on touched files reported no whitespace errors (only Git's CRLF notice).

Known limits: no timetable or calendar-only event authoring; inquiry and game records have no stored schedule timestamps; no browser/live-backend/timezone or daylight-saving runtime test; teacher view intentionally aggregates all accessible classes rather than the toolbar class picker. No schema migration, package install, production-data access, real-account test, commit, push, merge, or deploy. Full detail: `.mece/cells/A03-WEEKLY-CALENDAR-20261025/REPORT.md`.

## A07 choice distribution and remediation comparison report (2026-10-25)

Cell: `A07-CHOICE-DISTRIBUTIONS-20261025`. Result: **implemented and verified with synthetic tests; not committed or deployed**.

The existing teacher `학생·학급 학습 분석` screen now shows, for the same question version, the observed choice distribution and a manual remediation group flow. No new menu, endpoint, or schema was added. The statistics group signature now includes question type, stored question config, response schema version, and body in addition to problem/mode/rubrics, so an edited option set forms a separate group instead of mixing old and new choices. `multiple_choice` uses stored option IDs/text and the stored correct option ID; `true_false` uses 참/거짓 and the stored correct boolean; other question types return an explicit unsupported reason and no invented options.

Counts use the latest submitted answer per active class member, including ungraded submissions, and the existing confirmed-grade `records`, score/level means, and tables are unchanged. Non-responses and out-of-option selections are counted separately and never become choices. Submitters who are no longer active class members are excluded from option counts and the remediation list, and the excluded count is shown. The period filter applies to the submission day.

The UI shows option text, `정답`/`오답` only when the stored config has a correct choice (`정답 미기록` otherwise), counts and shares, stored `단원`/`문항 해설`, and a manual option → responding-student → remedial-problem flow. Assignment reuses the existing `remedial-assign` endpoint, so ownership, class assign permission, rubrics, learning review, and duplicate checks are revalidated server-side. There is no auto-grouping, auto-assignment, diagnostic label, ability label, or inferred concept name. A single-student filter hides the distribution and explains how to restore the class-wide view.

Verification: `test_essay_extensions.py` **18 passed** (2 new); `test_firebase_learning_extensions.py` **46 passed** (1 new); `test_essay_foundation.py` **10 passed**; `test_essay_stage2.py` **24 passed**; `test_essay_question_types.py` **31 passed**; `tests/test_essay_browser.js` **28 passed**; `tests/test_firebase_cloud_ui.js` **15 checks passed** including the new A07 scenario; `test_week_calendar.js` + `test_student_inquiry_home.js` **8 passed**; `node --check` and `py_compile` passed; trailing-whitespace scan clean.

Known limits: only single-choice `multiple_choice` and `true_false` are distributed; matching, ordering, short answer, fill-in-the-blank, and essay items show an unsupported reason. Evidence is limited to stored `unit`/`explanation`; official curriculum linkage remains A05. The remediation list depends on the existing problems payload and server checks. Distribution records show student names because the teacher selects individuals (this is not the A10 anonymous view). A student who submits the same version in two assignments is counted once by the latest submission, and no per-assignment split or CSV export was added. No real-browser, live-backend, screen-reader, or tablet test. No schema migration, package install, production-data access, real-account test, commit, push, merge, or deploy. Full detail: `.mece/cells/A07-CHOICE-DISTRIBUTIONS-20261025/REPORT.md`.

## A04 multi-activity lesson flow comparison report (2026-10-25)

Cell: `A04-MULTI-ACTIVITY-LESSON-FLOW-20261025`. Result: **implemented and verified with synthetic tests; not committed or deployed**.

A teacher can store an ordered lesson flow on an existing teacher-owned lesson template and re-run it in another class without changing the original problems, inquiry activities, games, or template sessions. This extends the current `lesson_templates` record rather than adding a parallel lesson system or menu. Steps are `assignment` (deploy one teacher-owned problem), `inquiry` (clone the activity definition into the target class at run time), and `game` (create the existing game reflection assignment with an existing teacher-owned reflection problem or the generated one). Flows are capped at 12 steps, reject duplicate source signatures, and cannot be saved on the builtin template; the builtin must be cloned first.

Sources are validated as teacher-owned and non-archived at save time. Inquiry cloning copies only the activity definition and a fresh entry code; it never copies groups, members, roles, notes, reflections, exit tickets, process events, or files. Local cloning requires target-class ownership, while cloud cloning uses the existing authorized co-teacher class access. Original records and the source class remain unchanged.

Runs are idempotent. Locally, `lesson_flow_runs` has `UNIQUE(teacher_id, run_key)`; in Firestore, the document id is `lfr_` plus a SHA-256 prefix and `create()` is the claim. A repeated key returns the stored result with `replayed: true` and creates nothing new. Each step is recorded as `created` or `failed`; the run is `completed`, `partial`, or `failed`. A failed step is not retried automatically, and a later failure does not roll back earlier successful steps. Server default is published; both UIs default the draft checkbox to checked so existing learning-review gating applies. The UI also holds one generated run key across a failed HTTP request, requires unsaved edits to be saved before running, and warns that a new key can re-create completed steps.

The cloud backup manifest adds a teacher-scoped `lessonFlowRuns` rule; coverage is now 123 known collections and 107 rules, and the documented content is source references plus step results with no student work.

Verification: `test_essay_stage2.py` **25 passed** (1 new); `test_firebase_learning_extensions.py` **47 passed** (1 new); `test_firebase_inquiry.py` **21 passed** (1 new); `test_firebase_backup_consistency.py` **24 passed**; `test_firebase_backup.py` **43 passed**; `test_essay_extensions.py` **18 passed**; `test_essay_foundation.py` **10 passed**; `test_essay_question_types.py` **31 passed**; `tests/test_firebase_cloud_ui.js` **16 checks passed** (1 new); `tests/test_essay_browser.js` **28 passed**; `node --check` and `py_compile` passed; `git diff --check` clean (CRLF notices only); no new trailing whitespace.

Known limits: a crash after the ledger claim leaves a `running` run with no resume, and replay returns that state; a new key can duplicate completed steps. There is no per-step retry, background reconciliation, schedule automation, flow version history/restore, per-class flow variant, drag-and-drop ordering, flow sharing, public feed, student messaging, or student flow view. Run history is capped at 20 and unpaginated. No external licensed content was involved. No schema version bump, new endpoint family outside the existing essay API, package install, production-data access, real-account test, commit, push, merge, or deploy. Operational checks still needed: staging concurrency of the idempotency claim, backup restore ordering, learning-review enforcement per step kind, supported school browsers/tablets, and an operator decision for stuck runs. Full detail: `.mece/cells/A04-MULTI-ACTIVITY-LESSON-FLOW-20261025/REPORT.md`.

## A10 anonymous answer comparison and big-screen view (2026-10-25)

Cell: `A10-ANONYMOUS-COMPARISON-20261025`. Result: **implemented and verified with synthetic tests; not committed or deployed**.

This is a separate A10 feature from `A10-INQUIRY-STUDENT-ACTIVITIES-20261025`; no inquiry code was changed. The existing teacher assignment report now lets a teacher select 1–40 submitted current versions, set a title and a 5–120 minute lifetime (default 45), and create a shuffled anonymous presentation. The snapshot is taken at creation, so later student edits do not change an existing session. Candidate rows and the teacher preview are teacher-only and may show names; the public payload never does.

The public payload has exactly `title`, `created_at`, `expires_at`, `cards`, and `notice`, and each card has only `label`, `body`, `word_count`, and `truncated`. It contains no student name/ID/number, score, level, feedback, class/owner/assignment/session identifier, or token hash. Cards are labeled `답안 1`, `답안 2`, … after a secure shuffle. The public page renders with `textContent` only, sets `no-referrer`/`noindex`, fetches with no-store/omit credentials, and has no `innerHTML` or external script. Both public routes are unauthenticated GET-only and send `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, and `Referrer-Policy: no-referrer`; the local route is handled before the session check.

The token is `secrets.token_urlsafe(32)` and only its SHA-256 digest is stored. It is shown once at creation and never returned by list responses. Only the owner teacher can revoke; revoked, expired, unknown, missing, or malformed tokens all return the same 404. Local storage is the additive `essay_anonymous_displays` table with an owner/assignment index and `CREATE TABLE IF NOT EXISTS` (no schema version bump). Cloud storage is `anonymousDisplaySessions` with `ads_` ids and a teacher-scoped `student_work` backup rule; coverage at the time of this cell was **124 known collections / 108 rules**. After the later A11/A12/A17 additions the current coverage is **129 known collections / 113 rules**.

Verification: `test_essay_extensions.py` **19 passed** (1 new); `test_firebase_learning_extensions.py` **48 passed** (1 new); `test_essay_stage2.py` **25 passed**; `test_essay_stage3.py` **13 passed**; `test_essay_stage4.py` **20 passed**; `test_firebase_backup*.py` **133 passed, 8 skipped**; `tests/test_essay_browser.js` **28 passed**; `tests/test_firebase_cloud_ui.js` **17 checks passed** (1 new); `node --check` and `py_compile` passed; UTF-8/BOM/U+FFFD and trailing-whitespace scans were clean (four pre-existing trailing-space lines in `서버/start_server.py` were left untouched). The new local/cloud tests cover candidate selection, duplicates and bounds, targeted/foreign teacher denial, shuffled labels, exact public key sets, absence of IDs/scores/feedback, digest-only storage, one-time token, revoke, manual expiry, and the real public route headers. The UI test covers select → create → one-time URL/preview → revoke and the public-page static safety checks.

Known limits: free-text answers can still contain a name, so the feature is anonymous by metadata construction, not content redaction; the teacher must review before projecting. The token is a bearer link and can leak through browser history, a shared screen, a copied URL, or a proxy. There is no viewer login, one-time view consumption, watermark, view audit, QR/print view, live refresh, per-card reveal, or post-creation edit. Expiry is not deletion: local rows and cloud snapshots remain for status/history and backup consistency, so a school retention/purge decision and an operator cleanup job are still needed. There is no public-endpoint edge rate-limit implementation, real-projector/accessibility test, live Firebase/browser test, or production validation. Operational checks before classroom use: confirm no-cache hosting on both targets, projector/fullscreen/contrast behaviour, retention and backup-restore implications, proxy URL logging/rate limits, and teacher briefing on reviewing free text. No external licensed content, package install, production-data access, real-account test, commit, push, merge, or deploy. Full detail: `.mece/cells/A10-ANONYMOUS-COMPARISON-20261025/REPORT.md`.

## Stage 5–6 implementation wave (2026-10-25)

Cells: `A11-VIDEO-TIMESTAMP-QUESTIONS-20261025`, `A12-WORKSHEET-ANNOTATIONS-20261025`, `A13-PAPER-CARD-SCAN-20261025`, `A17-CO-TEACHER-LESSON-WORKSPACE-20261025`. Result: **all four implemented and verified with synthetic tests; not committed or deployed**. `A05-CURRICULUM-GOVERNANCE-20261025` remains blocked with no code change.

### A11 video time-anchored questions

A teacher can attach 1–20 timestamp-positioned prompts to a teacher-supplied HTTPS video URL after an explicit rights attestation, and each student answers per prompt. A response stores the student, prompt id, prompt version, submission time, and the student's own self-reported position; a stale `prompt_version` returns 409 and the page reloads the current prompts. The student list never exposes the URL; only the per-activity detail does, so the student can open it with `#t=<seconds>` in a new window. The platform does not host, embed, download, proxy, or transcode the media, and the UI states that watch time is never judged as comprehension. Local tables are `essay_video_activities`/`essay_video_responses`; cloud collections are `videoActivities`/`videoResponses`; backup treats the activity as teacher-owned and the response as student work bound to an owned activity and active class membership. Verification: `test_essay_extensions.py` 21 OK, `test_firebase_learning_extensions.py` 50 OK, backup 43 OK / consistency 24 OK, `test_essay_browser.js` 28 pass, stage asset checks 6 pass, syntax and encoding checks clean. Limits: no live video host, school filter, or licensed-content test; no open/close window, notification, transcript, analytics, or watch-time measurement. Full detail: `.mece/cells/A11-VIDEO-TIMESTAMP-QUESTIONS-20261025/REPORT.md`.

### A12 PDF and worksheet annotations

Annotations attach to an existing authorized attachment with optional problem/assignment scope, page (1–500), normalized 0..1 coordinates, kind (`text`/`drawing`/`teacher_feedback`), body ≤2000 characters, and visibility (`student`/`teacher`). Students create notes and see their own annotations plus teacher annotations marked for students; they never see another student's marks and cannot edit teacher feedback. Teachers see all annotations on an attachment they may read. The workspace renders PDFs locally through the already-vendored PDF.js at `/vendor/pdfjs/` (local mount added in `서버/start_server.py`, `.mjs` MIME) or images directly, with click text notes and drag region marks. No PDF bytes are modified, uploaded, or sent to an external annotation service. The shared attachment helper links to the absolute `/학생용_프로그램/worksheet.html?...` path so the same link works on teacher pages; a relative href resolved under `/교사용_프로그램/` and returned 404 (corrected during the post-wave audit). Local storage is `essay_worksheet_annotations`; cloud storage is `worksheetAnnotations`; backup links annotations through owned attachments. Verification: `test_essay_extensions.py` 21 OK, `test_firebase_learning_extensions.py` 50 OK, backup 43 OK / consistency 24 OK, asset checks 6 pass, syntax and encoding checks clean. Limits: PDF.js rendering was not exercised in a real browser; no zoom, continuous scroll, OCR, handwriting recognition, export, or edit conflict detection; normalized coordinates are not print-registration calibration. Full detail: `.mece/cells/A12-WORKSHEET-ANNOTATIONS-20261025/REPORT.md`.

### A13 standalone synthetic paper-card prototype

A teacher-device-only page (`교사용_프로그램/paper-card-scan.html`) prints synthetic student and answer QR cards with the existing local `qrcode.min.js`, reads them via `getUserMedia` + `BarcodeDetector`, an image file, or manual paste, requires an explicit teacher confirmation before a scan enters the result, and exports confirmed rows as a local CSV. The parser rejects wrong versions, unknown kinds, malformed JSON, arrays, and empty/overlong fields instead of guessing. There is no `fetch`, upload, WebSocket, storage API, account link, external script, or student-record access; camera tracks are stopped on pause/unload. The page states prominently that accuracy is not guaranteed and that the result is not an official grade or record. Verification: `tests/test_paper_card_scan.js` 6 pass (payload validation, bounded card sets, duplicate-aware tally, offline/no-upload static guarantees, camera release, confirmation gating); asset checks 6 pass; syntax and encoding checks clean. Limits: no real camera, printer, QR, or spreadsheet test; `BarcodeDetector` support varies by browser; accuracy, range, and false reads are unmeasured; no persistence or account integration. Full detail: `.mece/cells/A13-PAPER-CARD-SCAN-20261025/REPORT.md`.

### A17 co-teacher lesson-material workspace

Existing lesson templates now carry `revision`, `updated_at`, and `updated_by`, plus owner-only editor grants and immutable revision snapshots. Sharing accepts explicit teacher ids or teacher login ids resolved server-side (local `essay_credentials`, cloud `teacherEmails` → uid → active `teachers`) and replaces the editor list; the owner cannot be removed. Owner and editor may list/detail/edit, save requires `expected_revision` and returns 409 on a stale version, and every save/restore writes a snapshot and audit entry; restore creates a new revision rather than deleting history. A co-editor's flow may reference the owner's materials but not a third teacher's private material. Cloud uses separate `lessonTemplateEditors` documents (MockQuery has no `array_contains`) and `lessonTemplateRevisions`. There is no public feed, class feed, student messaging, chat, comment, notification, ownership transfer, or granular per-editor permission. Verification: `test_essay_stage2.py` 26 OK, `test_firebase_learning_extensions.py` 50 OK, backup 43 OK / consistency 24 OK, `test_essay_assets.py` 5 OK, asset checks 6 pass, `test_essay_browser.js` 28 pass, syntax and encoding checks clean. Limits: no browser or live-Firestore run of the new panels; conflict detection is last-write-wins per revision, not field merge; history is capped at 50 and unpaginated; the co-editor flow builder still lists only the editor's own problems, although the backend accepts owner-owned references. Full detail: `.mece/cells/A17-CO-TEACHER-LESSON-WORKSPACE-20261025/REPORT.md`.

### A05 curriculum governance

Still blocked, no code or official content added. Needed before implementation: an approved official source and edition, permission to reuse and display it, an authorized reviewer role with evidence, and an errata/edition-retirement policy. Details: `.mece/cells/A05-CURRICULUM-GOVERNANCE-20261025/REPORT.md`.

### Backup impact of this wave

Adding A11/A12/A17 rules and collections raised coverage from the A10 snapshot of **124 known collections / 108 rules** to **129 known collections / 113 rules**; `MAX_TASKS` is 140. `test_firebase_backup.py` 43 OK and `test_firebase_backup_consistency.py` 24 OK. A13 is client-only and adds no backup rule.

## Follow-up audit wave (2026-10-25)

Cells: `A03-SCHEDULE-20261025`, `A04-FLOW-RESUME-20261025`,
`A10-PUBLIC-SAFETY-20261025`, `A12-WORKSHEET-USABILITY-20261025`,
`A15-PUBLISHER-METADATA-20261025`, `A17-COEDITOR-MATERIALS-20261025`, plus
revised `A13-PAPER-CARD-SCAN-20261025` and `A16-COPY-AND-ASSIGN-20261025`.
Result: **all requested gaps are implemented and synthetically verified on the
local SQLite and/or cloud Firestore backends; nothing was committed, pushed,
deployed, or run against production data.** A05 remains blocked on external
governance.

### A03 weekly timetable and dated schedules

`essay_class_schedules` (local, additive `CREATE TABLE IF NOT EXISTS` with
`kind`, `class_id`, `weekday`, `period`, `start_time`, `starts_at`,
`activity_id`/`activity_kind`, creator) and the cloud `schedules` collection add
a weekly timetable and dated game/inquiry schedules to the **existing** weekly
calendar. Teacher CRUD requires the class `assign` permission; students read
only their own active class. A unique partial index rejects duplicate timetable
slots, and duplicate dated references are rejected in code. Timestamps are
normalized to UTC; missing values stay `미정` / `일정 없음`. No date is invented.
UI: `학생용_프로그램/essay.js`/`essay.css` render the timetable and dated rows
inside the calendar, with a teacher-only editor. Verification:
`test_schedule_entries.py` 4 OK; `test_firebase_learning_extensions.py` 54 OK
including the A03 case; `test_week_calendar.js` A03 cases pass (6).

### A04 resumable, idempotent lesson flows

The local flow run gains an additive `context_json` column and a run snapshot;
`run_lesson_flow` persists each step result and `resume_lesson_flow` runs in one
`BEGIN IMMEDIATE` transaction. Completed steps replay from storage, only
failed/pending steps re-run, a stale/in-progress `running` run is detected, and
a concurrent duplicate resume is rejected. The cloud path stores the run
snapshot and per-step state, calls the existing `GameService.start_game`
approval/install/room gates, persists the room before the reflection
assignment, and exposes a transactional `lesson-flow-resume` action. An
unsupported/unapproved game step is stored `blocked` and never shown as
executed. **Local `launch_room` is intentionally 차단됨:** there is no local
room/launch contract, so no artifact or execution claim is created.
Verification: `test_essay_stage2.py` 27 OK;
`test_firebase_learning_extensions.py` 54 OK including the two A04 cases;
cloud UI stubs and syntax checks pass.

### A10 public comparison safety

The anonymous comparison now treats expiry as an access boundary, not deletion:
the stored snapshot remains and the response carries an explicit expiry notice.
Before publishing, the teacher gets a free-text re-identification warning and
can exclude candidates or supply `redact_terms`; redaction applies to the stored
anonymous card copy, never to the original answer body. Limiting is persistent:
local `essay_anonymous_rate_limits` (hashed key, attempts, timestamp) and the
shared cloud `rateLimits` collection through `cloud/rate_limiter.py`, shared
across Cloud Run instances/restarts. Cloud writes retain only the key digest,
attempt timestamps, and a Firestore `delete_after` timestamp; a TTL field
override is configured in `cloud/firestore.indexes.json`. The TTL takes effect
after Firestore configuration deployment. Existing legacy documents may still
contain `key_repr` until they are overwritten or separately scrubbed. Success
and failure windows are separate. Revoke, expiry, `no-store`, `no-referrer`,
token secrecy, and GET-only public routes are
unchanged. Verification: `test_essay_extensions.py` 25 OK (includes the A10
persistence test); `test_firebase_learning_extensions.py` 54 OK (A10 redaction,
exclusion, expiry-not-deletion, and both rate-limit windows). **Limit:** the
hosting-edge/CDN limit still needs the hosting owner; the application limiter is
persistent but not a volumetric edge control.

**A10 privacy follow-up (2026-10-25):** `record_failed_attempt` no longer
persists `key_repr`; new Firestore records retain only the digest and rate-limit
timestamps, and carry `delete_after` as a UTC Firestore Timestamp at the end of
the active window. The shared
`rateLimits.delete_after` TTL field override is configured. This corrects the
older report's mistaken `anonymousRateLimits` name. The new TTL config is not
live until deployed, and existing records that still carry `key_repr` have not
been scrubbed. No tests, production-data access, commit, push, or deployment
were run for this correction; details are in
`.mece/cells/A10-RATE-LIMIT-PRIVACY-20261025/REPORT.md`.

### A12 worksheet page/zoom/touch/keyboard

The existing local worksheet gains page navigation and a 0.5–3.0× zoom applied
as `fitScale * zoom`, pointer/touch/pen drawing, pinch zoom, and keyboard paging/
zoom (ignored while typing). Annotations remain normalized 0..1 and re-render on
the correct page after paging and zooming. PDFs are still rendered locally; no
OCR, handwriting recognition, export, or upload was added. Verification:
`test_essay_extensions.py` 25 OK and `test_firebase_learning_extensions.py` 54 OK
with synthetic 3-page PDF + PNG data; `test_stage6_ui_assets.js` 7 pass (three
A12 cases). **Unverified:** real-browser PDF.js, touch/pinch, and physical
keyboard.

### A13 server-backed paper-card sessions (revision)

The offline prototype was superseded. A teacher selects one of their authorized
classes and may link an activity from that class; the server mints one opaque
token per active student. The QR is only
`{"v":2,"kind":"student","t":"<token>"}`; the server stores a SHA-256 digest
(`paperCardTokens`) and never returns the token again. Resolution does not save;
the teacher's `확인` performs a transactional confirmation that consumes the
token. Unconfirmed scans live only in `sessionStorage` for the tab; confirmed
results are read from the server. Unknown, other-class, used, duplicate, and
misread cards surface explicit warnings. `BarcodeDetector`, camera, image file,
and manual paste remain, with manual fallback when detection is unavailable; no
OCR/upload/external URL. Local tables are
`essay_paper_card_sessions`/`_cards`/`_responses`; cloud collections are
`paperCardSessions`/`paperCardTokens`. Verification:
`test_paper_card_scan.js` 12 pass; `test_essay_extensions.py` 25 OK (2 new);
`test_firebase_learning_extensions.py` 54 OK (2 new); asset checks 7 pass.
**Unverified:** camera, printer, physical QR, and `BarcodeDetector` matrix.

### A15 publisher metadata

Publishers can enter estimated minutes (1–600), exact standard IDs (≤50),
devices (≤30), and materials (≤30). Omitted stays `미기록`; an explicit empty list
is `필요 없음`. Author metadata is stored separately from reviewer-confirmed
metadata; a publisher payload containing `confirmed_metadata`, `reviewer_id`, or
`reviewed_by` is rejected with 403 `REVIEWER_METADATA_FORBIDDEN`. `_fit` and the
detail response expose per-field `metadata_provenance` plus sanitized
`author_metadata`/`confirmed_metadata`; search, detail, and pagination are
preserved. UI: publisher form fields and `게시자 입력`/`검토자 확인` labels in
`cloud/site/marketplace.js`. Verification: `test_marketplace.py` 49 OK;
`test_marketplace_ui.js` 3 pass; `test_firebase_cloud_ui.js` pass.

### A16 server-game install-and-assign (revision)

Approved server-game shares no longer return `SERVER_GAME_SOURCE_ONLY`.
`ServerGameService.marketplace_install_source` requires a published share, a
`deployed` submission, a current approval/deployment hash match, and a real
HTTPS `cloud_run_url`, returning distinct codes for each failure
(`SERVER_GAME_SHARE_NOT_FOUND`, `SERVER_GAME_APPROVAL_REVOKED`,
`SERVER_GAME_NOT_APPROVED`, `SERVER_GAME_APPROVAL_INVALID`,
`SERVER_GAME_NOT_RUNNABLE`). On success `_copy_game_and_assign` calls the
existing `install_server_game` (installing the immutable runtime into the
teacher's account rather than duplicating bytes) and then creates the existing
reflection assignment. The response reports
`install_contract: install_server_game` and `runnable: true`, and the ledger
stores the installed module so a retry revalidates rather than re-installs. UI
adds `설치 후 바로 배정`, keeps download, and does not call the lower-level
`/install` route directly. Verification: `test_marketplace.py` 49 OK;
`test_marketplace_ui.js` 3 pass. **Documented runtime gap:**
`install_server_game` has no per-teacher install quota and does not pass through
the static-package byte quota; the correct policy must be decided by product/ops,
not invented here. **Unverified:** live Cloud Run install and storage bucket.

### A17 co-editor material ownership

The flow-builder material list now returns a co-editor's own materials plus
materials the lesson owner explicitly granted, on both backends. Third-teacher
materials are excluded at query time and rejected on save with
`LESSON_FLOW_SOURCE_DENIED`. Owner-only grant/revocation, `expected_revision`
409 conflicts, and revision history/restore are preserved. The UI exposes the
owner-granted list. Verification: `test_essay_stage2.py` 27 OK;
`test_firebase_learning_extensions.py` 54 OK; `test_stage6_ui_assets.js` 7 pass.

### Backup impact

`paperCardSessions` and `paperCardTokens` were added to the cloud backup scope,
raising coverage to **132 known collections / 116 included rules** with no
unclassified collection. The local A13 tables are intentionally outside
`MIGRATION_RECORD_RULES` (the migration package is a scoped content transfer,
not a DB clone); local SQLite backups copy the whole database. Backup suites:
`test_firebase_backup.py` 43 OK, `test_firebase_backup_consistency.py` 24 OK.

### Consolidated verification

`test_essay_extensions.py` 25 OK, `test_firebase_learning_extensions.py` 54 OK,
`test_essay_stage2.py` 27 OK, `test_schedule_entries.py` 4 OK,
`test_marketplace.py` 49 OK, `test_firebase_backup.py` 43 OK,
`test_firebase_backup_consistency.py` 24 OK, `test_paper_card_scan.js` 12 pass,
`test_marketplace_ui.js` 3 pass, `test_week_calendar.js` A03 cases pass (run
total 30 with the other suites), `test_stage6_ui_assets.js` 7 pass,
`test_firebase_cloud_ui.js` pass, `node --check` on all touched JS,
`py_compile` on all touched Python, and UTF-8/BOM/U+FFFD/whitespace scans.
`test_firebase_learning_security.py` remains 8 skipped (live-only).

### Remaining blocked / unverified

- **A05** official content: blocked on approved source/edition/hash,
  reuse/display license, authorized reviewer identity/evidence, and errata/
  edition-retirement policy. No content imported.
- **A11** still needs school network/host rights/URL reachability verification.
- **A12** PDF.js browser, touch/pinch, and physical keyboard.
- **A13** camera, printer, physical QR, and `BarcodeDetector` matrix.
- **A16** live Cloud Run install and the per-teacher install-quota policy.
- All live Firebase/staging/deployment/browser checks. No commit, push, deploy,
  package install, or production-data access was performed.

## Final feature-gap audit A01–A17 (2026-10-25 follow-up wave)

Reference: the user's ThinkGrow feature-gap document (A01–A17) supplied as
`C:\Users\oswtv\.codex\attachments\e6d80af4-4523-4ddd-a3d1-198f33fcf480\붙여넣은 텍스트.txt`.
Every item was checked against the current worktree. No official curriculum
text, score, provenance record, reviewer identity, or licence was invented. Work
remains uncommitted and undeployed.

### Classification

| # | Feature | 판정 | Evidence / remaining limit |
| --- | --- | --- | --- |
| A01 | 교사 통합 처리 목록 | 구현됨 | `학생용_프로그램/essay.js` separates `마감` from `교사 처리 대기`, adds `priority`/`due`/`wait`/`class` sorting, and shows `권한 없음`/`확인 실패` instead of `0` for under-permissioned co-teachers. `tests/test_essay_browser.js` 31 pass. |
| A02 | 학생 할 일 | 구현됨 | Implemented on the student home in `A02-STUDENT-TODOS-20261025`; that cell was static-review only, so no automated browser regression exists yet. |
| A03 | 일정·주간 캘린더 | 구현됨 | `A03-SCHEDULE-20261025` + `A03-WEEKLY-CALENDAR-20261025`; `test_schedule_entries.py` 4 OK and the calendar JS cases pass. |
| A04 | 멀티 활동 수업 흐름 | 구현됨 | Ordered flow, idempotent `lessonFlowRuns`, save/replay/resume. Local `launch_room` is **deliberately blocked** and reports the blocked state instead of faking a room. `test_essay_stage2.py` 27 OK. |
| A05 | 교육과정 출처·검수·정오표 | **부분 구현** | Governance enforcement and status display implemented (see below). The teacher catalog and preview state that the teacher supplies the file and is fully responsible for checking its source, edition, accuracy, rights and use; saving requires separate review and responsibility acknowledgements. Official content import stays blocked: needs an approved source/edition/hash, a reuse/display licence, an authorized reviewer identity/evidence, and an errata/edition-retirement policy. |
| A06 | 성취기준 근거 분석 | 구현됨 | `student_evidence` rows, 600-row cap + truncation note, deterministic order, class-wide aggregate unaffected by filters, submitted/teacher-confirmed/published distinguished, `과제·답안 열기` link. Local 27 OK / cloud 57 OK. |
| A07 | 문항 형식별 요약 | 구현됨 | Format-aware summaries for single-choice/matching/ordering/short-answer/fill-blank/essay, same-question-version only, no diagnosis labels, no auto-grouping, essay counts only. `test_essay_extensions.py` 28 OK; cloud UI + A07 scenario pass. |
| A08 | 게임 공통 리포트 | **부분 구현** | Cloud console unifies only real records, separates participation/self-report/server-graded, shows `기록 없음`/`지원되지 않음`, never sums or ranks across games. The on-premise `game-hub` console is not yet aligned, non-question games have no trustworthy result contract, and reflection linking waits for a stable game identifier. |
| A09 | 도움 요청 큐 | 구현됨 | `A09-HELP-REQUEST-QUEUE-20261025`, `test_help_request_queue.py` and `test_help_request_widget.js` pass. |
| A10 | 익명 비교·공개 안전·레이트리밋 | 구현됨 | Public payload hides name/student number/grade/notes, token digest only, revoke/expiry, no-store/no-referrer, free-text re-identification warning. New: rate-limit digest-only regression (5 OK) and public-page loading/error/empty/expiry/privacy test (8 pass). Edge/CDN rate limiting remains an ops dependency. |
| A11 | 영상 시간 위치 질문 | 구현됨 | `A11-VIDEO-TIMESTAMP-QUESTIONS-20261025`; still needs real school network/host rights/URL reachability validation. |
| A12 | PDF·활동지 주석 | 구현됨 | `A12-WORKSHEET-ANNOTATIONS-20261025` + `A12-WORKSHEET-USABILITY-20261025`; PDF.js browser, touch/pinch and physical keyboard remain unverified. |
| A13 | 종이 카드 스캔 | 구현됨 | Server-backed class/activity sessions, opaque v2 tokens consumed on confirmation, duplicate/other-class/misread handling, camera→image→manual fallback without `BarcodeDetector`. New teacher checklist gates CSV export. Camera/printer/QR hardware remains unverified. |
| A14 | 마켓플레이스 컬렉션 | 구현됨 | Owner-only `teacherCollections`/`teacherCollectionItems`, live revalidation, version drift. `test_marketplace.py` 49 OK. |
| A15 | 교실 적합성 검색·메타데이터 | 구현됨 | Exact standard, duration bucket, device/material filters, review status; `unknown` never guessed. `test_marketplace.py` 49 OK. |
| A16 | 복사·배정 | 구현됨 | Idempotent `marketplaceCopyJobs`, share revalidation, consent, provenance, forced draft for unreviewed copies, server-game install path. Bundle retry window fixed this wave. Per-teacher server-game install quota still undecided (policy). |
| A17 | 공동 교사 수업자료 작업공간 | 구현됨 | Local+cloud edit, owner-only sharing, coeditor material selection. |

### Added in this wave

1. **A05 governance** — `official_approved` is normalized to `reviewed`
   (`서버/essay_stage2.py`, `cloud/curriculum_data.py`); `review_status='unverified'`
   is refused when linking a standard, when publishing, and when an AI job loads
   standards (`서버/essay_curriculum.py`, `cloud/assessment_data.py`,
   `cloud/ai_authoring.py`); unverified releases are excluded from
   `learning-analysis` (`서버/essay_stage2.py`, `cloud/learning_extensions.py`).
   The teacher UI shows review/licence/errata state
   (`학생용_프로그램/essay-curriculum.js`, `essay.css`). It also warns that
   teachers supply and own responsibility for imported material; saving
   requires both the source-review and responsibility acknowledgements.
2. **A16 bundle idempotency** — `create_bundle()` accepts the 64-hex
   `_migration_key`, stores `problem_ids`/`assignment_ids`, returns the existing
   bundle on retry, and raises `MIGRATION_CONFLICT` for a changed request.
   `cloud/marketplace.py` derives the key for the bundle branch.
3. **A10 rate-limit privacy regression** — `tests/test_cloud_rate_limit_privacy.py`
   proves only the digest is persisted, `delete_after` is set, and `key_repr`
   is gone.
4. **A10 public-page regression** — `tests/test_anonymous_display_ui.js` drives
   the real inline controller through loading, success, empty, server error,
   network error, missing token, refresh and fullscreen, and asserts injected
   identity/grading fields never render.
5. **A13 teacher checklist** — four acknowledgement boxes; CSV export is
   disabled until all are checked and re-checks at click time. The page states
   that hardware and accuracy are not verified.
6. **Corruption repair** — see the A05 report §8.5. The corrupted test file was
   reconstructed from the recorded edit log; a repo-wide scan confirms no other
   file contains `U+FFFD`.

### Consolidated verification (this wave)

`test_firebase_learning_extensions.py` 57 OK · `test_essay_curriculum.py` 12 OK ·
`test_essay_extensions.py` 28 OK · `test_essay_stage2.py` 27 OK ·
`test_essay_stage3.py` 13 OK · `test_essay_stage4.py` 20 OK ·
`test_essay_foundation.py` 10 OK · `test_marketplace.py` 49 OK ·
`test_question_package_sharing.py` 13 OK · `test_firebase_backup.py` 43 OK ·
`test_firebase_backup_consistency.py` 24 OK ·
`test_cloud_rate_limit_privacy.py` 5 OK ·
`test_firebase_stage4.py` 14 (9 skipped) · `test_firebase_assessment_data.py`
14 skipped (emulator) · `test_firebase_curriculum_data.py` 12 skipped
(emulator) · JS: `test_anonymous_display_ui.js` 8 pass,
`test_paper_card_scan.js` 13 pass, `test_essay_browser.js` 31 pass,
`test_firebase_cloud_ui.js`, `test_marketplace_ui.js` 3 pass,
`test_stage6_ui_assets.js` 7 pass.

### Not run / needs a real environment

- Live Firebase/Auth/Firestore/Storage emulator or staging; Cloud Run
  deployment; live server-game install.
- Physical camera, printer, printed cards, QR scanning, `BarcodeDetector`
  browser matrix, real projector/fullscreen, touch/pinch and physical keyboard.
- School network, host rights, and URL reachability for A11.
- Edge/CDN rate limiting and Firestore TTL deployment plus cleanup of legacy
  `key_repr` documents.
- A16 per-teacher server-game install quota (product/ops decision).

No commit, push, merge, deployment, package installation, production-data
access, or real-account test was performed.

## Online-only A04/A08 follow-up (2026-10-25)

Cell: `A08-ONLINE-ANSWER-RECORDS-20261025`. The A04 cloud room-launch route was reviewed and no
online source defect was identified; live Cloud Run behavior remains unverified. For A08,
Fraction Blitz and Word Match now submit answers through the authenticated online mini-game queue,
where the server compares them against fixed server-owned answer contracts. Raw answer values are
not written to answer events or their idempotency digests, and online score details reject
`lastAnswer`; client-reported scores remain separately labelled self-report. The teacher report
calls these `서버 확인 답안 연습 기록`,
uses a separate `server_checked_answers` record kind, and states that server comparison does not
prove the student personally solved the task. Same-type Word Match cards cannot produce a successful
server match. Other games without a server-checkable answer contract remain participation and/or
self-report only. Local A04 launch and the on-premise game console were not changed. Static syntax
and whitespace checks were run; behavior tests were not run in this turn. No production data,
deployment, push, commit, merge, migration, or package installation.

## A06/A07 recheck and A10 edge request limit (2026-10-25)

Revalidation on the current online code passed with synthetic inputs: A06 local stage-2 27/27; shared Cloud learning-extension 57/57 (A06 and A07 cases); A07 local extensions 28/28, including five focused format/distribution tests; online browser suite 31/31; and Cloud controlled DOM/VM smoke 18/18. No live Firebase, real account, production data, or GCP setting was accessed.

A10 still has persistent application-layer limiting in Firestore (180 requests/300 seconds and a separate 40 failures/600 seconds). It has no Cloud Armor edge limit. The production config sends Firebase Hosting /api/** rewrites directly to Cloud Run, and the direct Cloud Run origin is a public route. A policy on a new load balancer alone could be bypassed. Changing the current service ingress could also interrupt Hosting rewrites.

Recorded a concrete candidate rule and the required architecture/owners in `.mece/cells/A10-EDGE-RATE-LIMIT-20261025/REPORT.md`: use a dedicated, owner-controlled API host and Cloud Run service behind an HTTPS external Application Load Balancer/serverless NEG; apply a Cloud Armor backend rule to GET/HEAD /api/essay/public-anonymous-compare, IP throttle 180 per 300 seconds, 429 on excess, preview first; block direct-origin bypass and keep the existing app limiter. The candidate must be tuned from traffic logs and reviewed for shared-school-IP impact before enforcement.

Outstanding decisions are custom domain/DNS, GCP security/network operator, billing approval, and rollout window. No application source or production configuration was changed, no deployment was run. Exact command results: `.mece/runs/a06-a07-recheck-20261025/verification.json`.

2026-10-26 update: the user confirmed they do not currently own a domain for the API host. Cloud Armor edge enforcement remains deferred until a domain and DNS owner are available; the application Firestore limiter remains active. No fake load-balancer policy was created.

## EduWorld building entry · 2026-10-26

User-approved recommended first stage completed in `experiments/eduworld-3d-prototype` only. Three single-floor pilot interiors share server-authoritative spaces per class/run/building instance, with exploration mode, enter/exit/cancel/recovery, teacher observation/gathering and separate editor preview. Optional versioned data preserves legacy lesson behavior. Existing Three r128 and HTTP/SSE remain; no dependency or external source code added.

Cross-checked the cell scope and results: feature tests 14/14; an additional 30-actor indoor/outdoor 360-move scenario passes; real isolated-browser flows 11/11 with no uncaught page errors; legacy core 48/48 and remaining suite 46/47. One existing test requires an exact gateway return string that no longer matches the independently modified platform exit-link branch; this task preserved that platform source and test. Actual cloud gateway fixture and Python local gateway flow pass. Isolated packaging verifies 43 runtime files including six models, transformed JS/server boot and offline resources. School devices/network and full-library redeployment remain unverified. No production access or deployment occurred. Evidence and delivery paths: `.mece/cells/EW-BUILDING-ENTRY-20261026/REPORT.md`.

## EW-BULK-ENTRY-20261026 검토

현재 건물 GLB 175종을 공통 실내 12종 및 기존 전용 3종에 연결했다. 새 배치 자동 연결과 기존 지도 일괄 연결을 실제 편집 흐름에 통합했으며, 입구 메타데이터 없는 외관은 추정 표시와 직접 수정 기능을 제공한다. 기존 v1 시범 연결의 문 앞 좌표와 별도 건물 인스턴스 공간 격리를 유지한다. 실제 런타임 GLB 파싱·출구 도달·서버 이동/출입·보존/저장 실패·입구 좌표 범위·JSON 왕복·실패 보고·되돌리기를 확인했다. 합성 69개, 브라우저 11개 점검 묶음, 격리 패키지 검증 통과. 모든 검증은 사용자의 명시적 승인 후 합성 자료로 수행했다. 전체 운영 배포, 실물 기기 성능, 다층 이동은 수행하지 않았으며 완료로 표시하지 않는다. 결과와 근거는 `.mece/cells/EW-BULK-ENTRY-20261026/REPORT.md` 및 `.mece/runs/EW-BULK-ENTRY-20261026/`에 있다.


## 농촌 주거 첫 제작 검토 · 2026-10-26

EW-RURAL-HOUSING-20261026의 산출물과 요청을 대조했다. 신규 독립 GLB 60개는 6군 각 10개이며 색을 제외한 형상 해시가 모두 다르다. 전체 60개의 실제 게임 GLB 로드·카탈로그·안전한 육상 출입 연결·JSON 복원을 확인했고, 기존 235종 출입 포함 14개 회귀가 통과했다. 별도 승인 조건의 세트 제작은 하지 않았다. 중요한 한계: 환경 대응 외형을 제작한 것으로 수면 고정·절벽 접지·지형 매립·높이별 실외 보행은 아직 미구현이다. 공통 단층 실내는 계단 아래 지상 포털로 연결한다. 세부 검증 및 브라우저 증거는 셀 REPORT.md와 .mece/runs/EW-RURAL-HOUSING-20261026/browser/에 있다.


## 상업·문화·교통 건물 분류 검토 · 2026-10-26

EW-BUILDING-TAXONOMY-20261026 산출물은 요청한 세 분야를 60개 중분류, 고유 명칭/ID 650개로 세분화했다. 상업·생활 268, 문화·여가 216, 교통 166. 공식 분류의 인용과 게임용 세분화를 명확히 구분하고, 점포 용도 수가 외형 모델 수를 의미하지 않음을 표기했다. 기존 보유 모델은 미대조. 범주별 출처와 외형 바리에이션·제작 규칙을 함께 제공했다. 검색/필터와 수량·ID 중복 없음은 브라우저 및 산출물 점검으로 확인했다. 게임/기존 에셋 변경 없음.


## 랜드마크 레퍼런스 검토 · 2026-10-26

EW-LANDMARK-REFERENCES-20261026의 64개 후보는 실루엣 차이와 게임 제작 효율을 기준으로 선정했다. 설계사·운영기관·문화유산 자료와 실제 구글 검색을 병행했으며 개별 이름/위치/형태와 제작 제안·정성 난이도를 구분했다. 원본 사진이나 메시를 복제하지 않았다. 복합단지는 본체와 전체 세트를 구분하고 기능 미구현을 완료로 표현하지 않았다. 후보/고유 ID 64, 직접 참조 링크64, 합계 및 HTML JS 구문 확인. 로컬 file:// UI 확인은 URL 정책 차단으로 생략하고 브라우저 기능 검증을 주장하지 않았다.


## 1300개 건물/시설 에셋 제작 검토 · 2026-10-27

EW-BUILDINGS-650X2-20261026 산출물은 조사 원본650개 ID 모두에 A/B 두 모델이 대응하며 GLB1300·사양1300·앞뒤PNG2600을 갖는다. 공통 건물 원형에 업종/기능 디테일과 구조 변형을 조합한 모델로 실측 복원·수작업1300종으로 표현하지 않았다. 초기 중복8개는 곡물 호퍼·레저 장비랙·보관대·냉각설비 등 용도 차이로 해소했다. 실제 GLB1300건 형상/재질/치수/등록/배치가 통과하고 닫힌1278개는 공통 실내 바인딩/JSON 복원, 열린22개는 자동 실내 제외를 확인했다. 기존 관련32검사도 통과했으며 전체1513개 출입 대상에 합성 연결이 가능했다. 실제 브라우저에서 검색·GPU뷰·게임자동출입과 진입/퇴장을 확인했다. 큰 건물은 축척0.4~0.6 또는 넓은 블록을 요구한다. 별도 서비스 업무/탑승/다층·수면·철도 연결은 미구현으로 명시했다. 운영/실제 기록/기존 에셋 변경 없이 새 컬렉션과 카탈로그·제외 규칙·문서를 갱신했다.


## 인물·동물 전체 형태 보강 · 2026-10-27

EW-PEOPLE-ANIMALS-20261027: 인물276(사람261·마스코트15), 동물172 = 기존448 GLB 전량 형태 보강. 원본 ZIP 보존, 경로/선택ID 유지. 전체 구조·노드·해시·게임 로더·합성 배치448/448, 회귀10/10, 갤러리와 실제 게임 렌더링19표본 통과. 통합 전후/측면 갤러리·38시트·최신 보고서 갱신. 정적 저폴리곤 한계 및 용량 증가/미검증 동시배치 성능은 셀 REPORT.md. 운영 배포 없음.


## 동물 다리 자세 재수정 · 2026-10-27

EW-ANIMAL-STANCE-20261027: 과한 공통 관절 굴곡을 7가지 종류별 지지 자세로 교체. 네발 포유류 등 기존57 GLB 갱신, 다른391 GLB 해시 보존, 원본 별도 ZIP. 자세/접지57, 전체 파서·배치448, 회귀10 통과. 직전/수정 후 갤러리57개 및 실제3D24표본 확인. 경로/선택ID·전체수량 유지. 셀 REPORT.md 참고. 운영 배포 없음.


## 동물별 얼굴 데포르메 계획 · 2026-10-27

EW-ANIMAL-FACE-PLAN-20261027: 확장160유형과 기존12개, 총172개 동물 모델별 눈·얼굴, 구분 특징, 주의사항 계획. 검색·분류·현재 미리보기 표와 10개 대표 시안 제안. 구조가 다른 생물은 사람 얼굴 임의 추가 금지. 입력·ID·파일 링크 및 합성 브라우저 검증 통과. 계획만 작성, 모델/게임/배포 변경 없음. 셀 REPORT.md 참고.


## 동물 얼굴 데포르메 적용 · 2026-10-27

EW-ANIMAL-FACE-APPLY-20261027: 승인한172개 동물 얼굴/윤곽 계획을 기존 경로·ID에 적용. 인물276해시와 다리 상대 자세 보존, 직전 ZIP 보관. 324눈 기준점 가림·계획·크기 검사, 전체448 게임 파서/배치, 회귀10, 실제 게임35표본 통과. 직전/적용 후172개 갤러리·10개 얼굴 확대 제공. 셀 REPORT.md 참고. 운영 배포 없음.


## 랜드마크 구현 계획 · 2026-10-27

EW-LANDMARK-PLAN-20261027: 기존64개 후보별 제작법·범위·출입·경로·검토 기준 작성. 대표8개 시범 후23/23/10개 확장 제안. 복합체 범위 승인 및 교량 통행·다층 이동 별도 기능 명시. 기존 보유 대조는 제작 준비 단계에서 수행. 계획 문서만 작성, 모델·게임·배포 변경 없음. 셀 REPORT.md 참고.


## 랜드마크 시범8개 · 2026-10-27

EW-LANDMARK-PILOT-20261027: 승인 계획의 첫8개 GLB·자료카드·3방향·3D갤러리·동일축척판·게임체험본 제작/등록. 닫힌5공통실내, 열린3제외. 실제 파서/개방광선·64배치·기존5442해시/5403ID 보존, 회귀32 및 브라우저8·부하0/1/8/16 통과. 첫8개는 사용자 시각 검토 전이며 나머지56개 미제작. 셀 REPORT.md 참고. 운영 배포 없음.


## 루브르 입구·경회루 계단 보강 · 2026-10-27

EW-LANDMARK-ENTRANCES-20261027: 루브르 전실/양개문/진입부, 경회루 계단1개20단·마루 보행·인스턴스별 지붕 걷기 구현. 기존ID/다른5448GLB 보존.15회전/배율 보행·새5검사/기존50검사,8GLB/64배치와 실제 키보드 상승·난간·하강/5실내 출입 통과. 제한은 셀 REPORT.md·에셋 README 참고. 운영 배포 없음.


## 랜드마크2차23개 · 2026-10-27

EW-LANDMARK-PHASE2-20261027: 계획2차23개 독립 GLB·3방향·설계 카드와 통합31개 갤러리/3D·실제GLB축척·31개 체험 지도 제작·등록. 기존5450 GLB/5411ID 보존,31파서·248배치·24출입·기존50검사·실제31렌더/24진입퇴장/경회루 계단 통과. 전체선택5447. 다음3차23+4차10=33개 미제작. 셀 REPORT.md 참고. 운영 배포 없음.


## 도시 주거134종·미보유 시설 조사 통합 · 2026-10-27

EW-URBAN-HOUSING-134-20261027 보고서와 검증근거 확인: 사용자 명시 실행 승인한40유형134종 GLB/사양134·3뷰402·로컬3D/축척·게임출입체험 완료. 실제134파서/배치/저장복원/메모리서버출입,40대표3D·13대표UI출입,기존출입22회귀 통과. 공통단층실내만 지원하며 외관계단/상층 보행은 미포함. 부모 랜드마크3차 완료 후 최종 카탈로그 재생성으로 통합.

EW-MISSING-FACILITIES-20261027 보고서·구조화자료430행/공식출처30개 확인: 산업100/해양80/의료80/과학90/교통80. 이름·명세상 미보유 후보160와 기존 세분화270을 구분. 독립건물210/한정부지세트121/옥외설비40/실내모듈49/부속옥외10. 전수메시 육안미확인,절대미보유나모두독립건물로판정하지않음. 조사스냅샷은도시134등록이전이므로 태그된고령자/공동생활중복은제작전재대조필요. 모델제작/게임등록은이조사에포함하지않음.


## 랜드마크3차23개 · 2026-10-27

EW-LANDMARK-PHASE3-20261027: 신규23개·통합54개GLB/갤러리/원본축척/별도23개체험등록. 실제파서54·432배치·새18UI출입·기존경회루계단·회귀50통과. 기존5473GLB/5568ID보존. 총선택5609/생성5591/GLB5630,도시134포함. 마지막4차10개남음. 교량정적/공통단층실내/실측복원아님. 셀REPORT참고. 운영배포없음.


## 랜드마크 최종4차·64개 완료 · 2026-10-28

EW-LANDMARK-PHASE4-20261028:마지막10개독립GLB/설계/3뷰/게임렌더/검토·축척/10개체험제작. 64/64제작·등록완료,사용자시각검토대기. 전체파서64/512배치/새10UI출입/경회루보행/기존50회귀통과,기존6060GLB/6021ID보존. 전체선택6049(GLB6044+내장5),생성6031,원본GLB6070. 공통단층52/외관전시12,교량정적. 상층이동/실측복원/운영배포없음. 셀REPORT와RUNsummary참고.


## 랜드마크 개별 출입구 보강 · 2026-10-28

EW-LANDMARK-DOORS-20261028: 공통문51개를 본체에 부착한 개별 디자인으로 교체. 루브르 전실1/열린12개 보존. 본체352488삼각형 원본일치(구 단독출입 아치 제외), 접촉점726/문면2499표본 통과. 전체64파서·512배치·52UI출입·64렌더/51입구렌더·경회루보행·기존50검사 통과. 다른6006GLB+보존13/기존6031ID 보존. 선택6049 유지. 갤러리/설계표/확대/전후비교/체험본 갱신. 공통단층실내, 실측복원·상층보행·운영배포 없음. 셀REPORT와RUNsummary 참고.


## B21/B22 OIDC·Firestore 운영 준비 · 2026-10-28

APP-SSO-FIRESTORE-20261028: 사용자 선택(Cloud Run 앱별 origin, Seoul named DB, cloud `__session` Lax)을 반영해 ThinkGrow OIDC issuer, B21/B22 RP·전용 Firestore adapter, 역할 경계, 조건부 IAM/TTL/Secret Manager 배포 절차를 준비했다. 최종 B21 54/54, B22 36/36, ThinkGrow OIDC 정책 4/4, 앱 런처 27개 합성 시나리오 통과; JS/Python syntax와 diff whitespace 확인. 앱 런처 안내를 SSO 코드와 일치시켜 상시적인 “SSO 미연결/별도 로그인” 오안내를 제거했다. B21 식단 슬롯·삭제 감사 트랜잭션과 Docker 의존성 설치도 보강했다. 실제 GCP 자원·비밀·운영 데이터·서비스·카탈로그 공개·배포·push/commit은 변경하지 않았다. 운영 통합 검증은 별도 운영 승인과 비용 검토 후 남아 있다. 셀 REPORT 및 runs log 참고.

## 전체 게임 실행 보완 2차 · 2026-10-30

다섯 번들 게임의 최종 loopback 브라우저 묶음은 83/83 통과(Alley8 17, Donut 14, Pico 20, Edu-Runner 14, EduWorld 18), gap 0. 교사/학생 실제 UI 입력, 교사 상태 반영, 재접속, 종료, 학급 경계, 양쪽 복귀 동작을 확인했다. 엔진 슬롯 15/15(기본 4, 다섯 번째 429, 비정상 종료 후 회수·재사용), EduWorld 공개 immutable GLB/교사 HTML cache 3/3. 서버 게임 합성 정적·mock lifecycle 3 Python tests, 로컬 HTTP/WS 브라우저 17/17. 실제 업로드 패키지 격리 실행은 non-root/read-only/no-host-mount/private-network/자원 제한/teardown 경계를 입증할 런타임이 없어 차단·미검증으로 유지하며, Cloud Build/Run·Docker·운영·배포·push를 하지 않았다. EduWorld 3 cold/3 warm 성공 측정 수치는 보존 요약으로 재구성; 후속 진단이 원시 JSON을 덮어써 raw trace 분실을 명시했다. 컨테이너 이미지, 실물 태블릿·학교망·cloud cold start 미측정. 상세: `docs/game-modules/phase2-completion-report-2026-10-30.md` 및 셀 REPORT 3종.
