# Teacher card menu: hidden-card jump audit (2026-12-07)

Prepared, **not run**: the xingchi account answers every call with `insufficient dedicated balance for this group`
(gpt-6.1-sol and gpt-6-astra, api.xingchiapi.com and api.xingchi.com). Nothing in the cells has been done yet.

| Cell | Scope (read only; writes only its REPORT.md) | Status |
| --- | --- | --- |
| `TSB-JUMP-A-20261207` | `학생용_프로그램/essay.js` | 대기 (xingchi 잔액) |
| `TSB-JUMP-B-20261207` | essay-dashboard / weekly-calendar / problem / ai-authoring / extra / toolkit / setup / foundation / curriculum / stage2·3·4 | 대기 |
| `TSB-JUMP-C-20261207` | `교사용_프로그램/inquiry.js`, `cloud/site/cloud-learning-ui.js`, `cloud/site/cloud-class-showcase-ui.js` | 대기 |
| `TSB-JUMP-D-20261207` | the other cloud/site scripts of the teacher bundle (`scripts/firebase_prepare.py`) | 대기 |
| `TSB-TESTENV-20261207` | read-only cross-check of the two Python test failures (fixed meanwhile by the CI setup steps) | 대기 |

Run (from the repo root, once the account works):
`node .mece/tools/oc-cell-runner.mjs 5 TSB-JUMP-A-20261207 TSB-JUMP-B-20261207 TSB-JUMP-C-20261207 TSB-JUMP-D-20261207 TSB-TESTENV-20261207`
(OpenCode 1.19.6, `.mece/tools/opencode.xingchi.json`; the key is added by the session proxy, never stored.)
An account error stops the runner at once (exit 2); upstream/rate-limit/stall errors retry up to 4 times.

# Teacher and student navigation refresh

Active cell: none. `EW-CITY-EDITOR-20261028` and `EW-CITY-WORLD-ANTIGRAVITY-20261028` — teacher map editing improvements and full city-world/roads/bridges/draft/demo integration by Antigravity — are implemented and verified below. Earlier waves remain as documented; this work is scoped to the EduWorld 3D prototype and does not modify student or teacher records, deployment, or existing saved lessons.

## Follow-up audit wave (2026-10-25)

Active cell: `A10-RATE-LIMIT-PRIVACY-20261025` is implemented and recorded; no
tests, commit, or deployment were run for this follow-up.

The earlier follow-up wave remains synthetically verified; nothing was
committed or deployed.

| Cell | Result | Notes |
| --- | --- | --- |
| `A03-SCHEDULE-20261025` | 완료 | Weekly timetable + dated game/inquiry schedules in the existing calendar; teacher CRUD, student read-only; `미정`/`일정 없음` preserved. |
| `A04-FLOW-RESUME-20261025` | 완료 (cloud) / 차단됨 (local launch) | Per-step persistence, replay, stale/in-progress detection, transactional resume, cloud `start_game` reuse; local `launch_room` reports blocked without artifacts. |
| `A10-PUBLIC-SAFETY-20261025` | 완료 + 후속 개인정보 보완 | Expiry≠deletion, pre-publish warning, exclusion/redaction, persistent SQLite + Firestore rate limiting; cloud limiter stores digests only and uses a configured Firestore TTL timestamp. Live TTL rollout and legacy-document cleanup remain unverified. |
| `A12-WORKSHEET-USABILITY-20261025` | 완료 (static/synthetic) | 0.5–3.0× zoom, page navigation, pointer/touch/pinch/keyboard, normalized overlays, local PDF only. Browser/touch unverified. |
| `A13-PAPER-CARD-SCAN-20261025` | 완료 (revised) | Server-backed class/activity sessions, opaque SHA-256 tokens, confirmation gating, duplicate/other-class warnings, `sessionStorage` pending; camera/printer unverified. |
| `A15-PUBLISHER-METADATA-20261025` | 완료 | Publisher minutes/standard IDs/devices/materials, `미기록` vs `필요 없음`, author vs reviewer provenance; reviewer fields forbidden. |
| `A16-COPY-AND-ASSIGN-20261025` | 완료 (revised) | Approved server games install via `install_server_game` then assign; distinct blocking codes; `install_contract`; runtime install-quota gap documented. |
| `A17-COEDITOR-MATERIALS-20261025` | 완료 | Co-editor sees own + owner-granted materials only; third-teacher material denied server-side; 409/history/restore preserved. |

Unverified/blocked after this wave: A05 official content (external governance),
A11 host reachability, A12 real browser/touch/keyboard, A13 camera/printer/QR,
A16 live Cloud Run install and per-teacher install quota policy, and all live
Firebase/staging/deployment checks.


Completed prior cells: `UI-NAV-REFRESH-20261023`, `DASHBOARD-OVERVIEW-20261023`, `LOGIN-SCREEN-20261023`, `TOOLKIT-DASHBOARD-OVERLAP-20261023`, `PUBLIC-HOME-20261024`, `A01-TEACHER-ACTIONS-20261025`, `A02-STUDENT-TODOS-20261025`, `A06-STANDARD-EVIDENCE-20261025`, `A08-GAME-COMMON-REPORT-20261025`, `A09-HELP-REQUEST-QUEUE-20261025`, `A10-INQUIRY-STUDENT-ACTIVITIES-20261025`, `A14-MARKETPLACE-COLLECTIONS-20261025`, `A15-CLASSROOM-FIT-SEARCH-20261025`, `A16-COPY-AND-ASSIGN-20261025`, `A03-WEEKLY-CALENDAR-20261025`, `A07-CHOICE-DISTRIBUTIONS-20261025`, `A04-MULTI-ACTIVITY-LESSON-FLOW-20261025`, `A10-ANONYMOUS-COMPARISON-20261025`, `A11-VIDEO-TIMESTAMP-QUESTIONS-20261025`, `A12-WORKSHEET-ANNOTATIONS-20261025`, `A13-PAPER-CARD-SCAN-20261025`, and `A17-CO-TEACHER-LESSON-WORKSPACE-20261025`.

A01 status: teacher integrated processing list implementation and Codex static review complete. Existing scoped APIs are reused; no server API or schema change was required. No automated tests or runtime/browser checks were run. Not committed or deployed.

A02 status: static implementation review passes for evaluation assignments, assigned general tasks, and currently running games. The follow-up correction excludes scheduled assignments from `지금 할 일` while keeping them in `전체 활동`; syntax and whitespace checks pass. Inquiry assigned-activity cards remain deferred because no safe student-specific listing endpoint exists and the approved cell forbids API changes. No automated tests or browser checks were run. Not committed or deployed. Details and review are in `.mece/cells/A02-STUDENT-TODOS-20261025/REPORT.md` and `.mece/SYNTHESIS.md`. The deferred inquiry-card item is resolved by A10 (2026-10-25) through an authenticated student-assigned listing API and the `inquiry.html?activity_id=` resume path; A02's existing filters and per-source failure behavior are preserved.

A06 status: implementation and synthetic verification complete. The fabricated `assessed`/`assignment_count: 1` standards rows in the teacher learning-analysis screen (`get_learning_analysis` / `learning_analysis`) were replaced with evidence-based aggregation grounded in each assignment's saved standard snapshot and only the analyzing teacher's own, non-archived standards. The cloud and local contracts now agree on fields, statuses, scope note, and the 200-row cap. The existing `statisticsView()` screen shows the new `성취기준별 평가 증거` card with loading/error/empty states and an explicit class-wide-cumulative note; no top-level menu was added and no standard-scoped deep link exists, so none was invented. Verified: local suite 24 OK, cloud learning-extensions suite 45 OK, cloud UI smoke 1 pass/14 scenarios, `node --check` passed, `git diff --check` clean (line-ending notices only). A06 also repaired the two pre-existing A02-caused test mocks (`general-tasks`, `/api/games/participation`) in `tests/test_firebase_cloud_ui.js`; no product code was changed for that. No schema migration, external call, package install, commit, push, or deploy. Details are in `.mece/cells/A06-STANDARD-EVIDENCE-20261025/REPORT.md` and `.mece/SYNTHESIS.md`.

A08 status: implementation and synthetic verification complete. The online teacher game console (`cloud/site/cloud-games.html` + `cloud-games.js`, `수업 운영` panel) now shows a read-only `게임별 공통 학습 리포트` backed by a new `GET /api/games/report?class_id=…` → `GameService.get_class_game_report`. It lists only games with real records for the selected class and keeps participation (`gameRooms`), student self-report (`gameActivityLogs`, never verified), and server-graded question results (`gameContentProgress`/`gameContentAttempts`, finished sessions only) in separate trust tiers. Nothing is summed, ranked, or graded across games; a first attempt is shown only when `gameContentAttempts` exists (cumulative-only games get an explicit note); reflection assignments are not linked because no stable game id exists. The card has distinct loading/error/empty states. Permission = teacher + `action="read"` + `roster=True`, roster scoped to active `classMemberships`. Verified: `test_game_report.py` 10 OK, `test_game_content.py` 7 OK, `test_firebase_game_sharing.py` 16 OK (15 skipped), `node --test tests/test_firebase_game_sharing_ui.js` 1 pass/0 fail, `node --check` passed, `git diff --check` clean (line-ending notices only). The independent review found two edge cases, both now fixed with regressions: an empty `gameRooms` document with no active-roster participant no longer creates a report row on its own (a game with an empty room still appears from a real activity log or finished question results), and a class switch immediately invalidates an in-flight report and only renders when the captured request id and class id still match the current selection (deselecting the class clears the previous result). No schema migration, new event collection, game-engine edit, external call, package install, commit, push, or deploy. The on-premise `교사용_프로그램/game-hub.*` console was deliberately not modified. Details are in `.mece/cells/A08-GAME-COMMON-REPORT-20261025/REPORT.md` and `.mece/SYNTHESIS.md`.

A09 status: implementation and synthetic verification complete. A class-time help-request queue now extends the existing A01 dashboard processing list without a new menu or a second list. Students raise an explicit request from the assignment answer view, inquiry workspace, or local/cloud game content screen through the shared `학생용_프로그램/help-request-widget.js`; the widget shows loading/error/empty states and the student's own `도움 요청` → `확인함` → `지원 완료` status, and a resolved request can be explicitly reopened. Teachers handle one row per request in the existing dashboard `도움 요청` filter with inline `확인` / `지원 완료` actions and a read-only resolved state; the assignment report shows a read-only class-scoped status card. One stable request per logical `(context_type, context_id, student_id)` prevents duplicate active requests, same-status actions are idempotent, transitions are strictly ordered, and every change persists the handler/time and is audited. Request ids are opaque, collision-free `hr1_` + base64url JSON encodings of that tuple; stored legacy-format rows are matched by their stored fields, never by splitting on `__`. Server-side checks require the signed-in student's active class membership for creation and the existing class `read` + roster permission for teacher reads/status changes; no `analyze` permission or public/class-wide list was added. Explicit latest `need_help` reflections are synthesized read-only (`source: "reflection"`) and materialized only when a teacher changes status; a later `confident`/`confused` reflection supersedes the request, reflection records are never modified, and notes/free text are never exposed. Cloud storage is `helpRequests` (also added to the class-scoped backup rules, which copy the whole request document — student id/name, class/context, status, handler/time, and history — but never reflection notes or answer text; not restore); local storage is the `help_requests` table created with `CREATE TABLE IF NOT EXISTS`, so `STAGE2_SCHEMA_VERSION` stays 7. The independent review's three findings were fixed with regressions: the backup note now matches the full-document copy in `backup_service.py`, request ids no longer rely on ambiguous `__` parsing, and the student widget ignores a stale initial status response so a just-submitted request is not visually erased. Verified: `test_help_request_queue.py` 24 OK, `test_help_request_widget.js` 6 pass, `test_essay_browser.js` 28 pass, `test_essay_stage2.py` 24 OK, `test_firebase_learning_extensions.py` 45 OK, `test_firebase_backup*.py` 24/43/24 OK, `test_essay_stage3.py` 13 OK, `test_essay_stage4.py` 20 OK, `test_question_package_sharing.py` 13 OK, cloud UI smoke 1 pass/14 checks, `node --check` passed, and a temporary `scripts/firebase_prepare.py` build contained the widget and status route. No commit, push, deploy, package install, schema-format bump, or production-data access. Details and limits are in `.mece/cells/A09-HELP-REQUEST-QUEUE-20261025/REPORT.md` and `.mece/SYNTHESIS.md`.
A03 status: implementation and synthetic verification complete for the weekly calendar comparison report. It is attached to the existing teacher `수업하기` and student `내 수업` areas and renders only stored schedule fields: assignment `starts_at`/`due_at`, general-task `due_at`, and published-announcement `published_at`. Teacher loads class-scoped general tasks and announcements per accessible class with independent failure handling; student uses the existing unscoped endpoints. Week navigation, missing-field reporting, partial/complete failure warnings, and explicit notes that inquiry, games, and timetable slots are not placed are implemented. No timetable schema or fabricated schedule was added; no server or cloud file changed. Verified: `node --test tests/test_week_calendar.js` 5 pass; A10 student-home + inquiry-entry 7 pass; `test_essay_browser.js` 28 pass; `node --check` and whitespace checks pass. No commit, push, merge, deploy, package install, production-data access, or real-account test. Details: `.mece/cells/A03-WEEKLY-CALENDAR-20261025/REPORT.md`. **Superseded in part by the follow-up wave:** `A03-SCHEDULE-20261025` now adds the weekly timetable and dated game/inquiry schedules inside the same calendar; see `.mece/cells/A03-SCHEDULE-20261025/REPORT.md`.

A10 status: implementation and synthetic verification complete. The deferred A02 inquiry item is resolved with a read-only authenticated listing on both backends, `GET /api/inquiry/student-activities`, and a direct-open path `inquiry.html?activity_id=<id>`. The server derives the student from the session, requires an active student account, active class membership, and an active `inquiry_group_members` link for the activity's group, and returns only `id`, `class_id`, `title`, and `status`. Finished/paused activities keep their real state and are never treated as per-student completion. The student home adds inquiry cards without due dates, deduplicates by activity, keeps independent per-source failures (inquiry failure never becomes zero activities), and preserves the `지금 할 일` / `완료한 활동` / `전체 활동` filters. `inquiry.js` opens `activity_id` through the existing workspace API, shows the existing login flow on 401, resumes the same activity after login, and leaves code joining unchanged. Verified: local inquiry workflow 22 OK; cloud inquiry service/HTTP 20 OK; jigsaw inquiry 9 OK; essay assets 5 OK; `node --test` student-home + inquiry-entry 7 pass; existing `test_essay_browser.js` 28 pass; JavaScript/Python syntax and whitespace checks pass. No schema change, production data access, real-account test, package install, commit, push, merge, or deploy. Details are in `.mece/cells/A10-INQUIRY-STUDENT-ACTIVITIES-20261025/REPORT.md` and `.mece/SYNTHESIS.md`.

A10 anonymous comparison status: implementation and synthetic verification complete. This is a separate feature from the A10 inquiry cell above. The teacher assignment report now selects 1–40 submitted current versions and creates a shuffled, expiring anonymous presentation. Only a SHA-256 token digest is stored; the plaintext token is shown once. Sessions last 5–120 minutes (default 45), are owner-only revocable, and return 404 after revoke/expiry. The public payload contains only title/timestamps/label/body/word-count/truncation/notice — no student name or ID, score, level, feedback, class/owner/assignment/session identifier, or token hash. The public page uses textContent only, `no-referrer`, and no-store; both public routes are unauthenticated GET-only and send no-store/nosniff. Local storage is the additive `essay_anonymous_displays` table; cloud storage is `anonymousDisplaySessions` with a teacher-scoped backup rule (the A10 snapshot was **124 collections / 108 rules**; after A11/A12/A17 the current coverage is **129 collections / 113 rules**). Free text can still identify a student, so the UI requires teacher review and does not claim content redaction. Verified: `test_essay_extensions.py` 19 OK (1 new); `test_firebase_learning_extensions.py` 48 OK (1 new); `test_essay_stage2.py` 25 OK; stage3 13 OK; stage4 20 OK; backup suites 133 OK (8 skipped); `test_essay_browser.js` 28 pass; `test_firebase_cloud_ui.js` 17 checks (1 new); syntax/UTF-8/whitespace checks pass. Known limits: bearer link in URL/history, no QR/live refresh/per-card control, no automated retention purge, and no public-endpoint edge rate-limit or real-projector test. No licensed external content, schema version bump, package install, production-data access, real-account test, commit, push, merge, or deploy. Details: `.mece/cells/A10-ANONYMOUS-COMPARISON-20261025/REPORT.md`.

A07 status: implementation and synthetic verification complete. The existing teacher `학생·학급 학습 분석` screen now shows same-question-version choice distributions and a manual remediation group flow; no new menu or endpoint was added. The version signature now includes question type, stored question config, response schema version, and body in addition to problem/mode/rubrics, so an edited option set never merges with the old one. `multiple_choice` uses stored option IDs/text and the stored correct option ID; `true_false` uses 참/거짓 and the stored correct boolean; all other types return an explicit unsupported reason. Only stored values are shown and no answer key is invented. Counts use the latest submitted answer per active class member, including ungraded submissions; non-responses and out-of-option selections are counted separately, never as options, and submitters who are no longer active class members are excluded and reported. The existing confirmed-grade `records`, score/level means, and tables are unchanged. The UI shows option text, stored correct/incorrect badges or `정답 미기록`, counts and shares, stored `단원`/`문항 해설`, and a manual option → student → problem flow that reuses the existing `remedial-assign` endpoint; it does not auto-group, auto-assign, or create diagnostic labels, and it hides the distribution under a single-student filter with an explanation. Verified: `test_essay_extensions.py` 18 OK (2 new); `test_firebase_learning_extensions.py` 46 OK (1 new); `test_essay_foundation.py` 10 OK; `test_essay_stage2.py` 24 OK; `test_essay_question_types.py` 31 OK; `test_essay_browser.js` 28 pass; `test_firebase_cloud_ui.js` 15 checks pass including the new A07 scenario; `test_week_calendar.js` + `test_student_inquiry_home.js` 8 pass; `node --check` and `py_compile` pass; trailing-whitespace scan clean. No schema, endpoint, package install, production-data access, real-account test, commit, push, merge, or deploy. Details: `.mece/cells/A07-CHOICE-DISTRIBUTIONS-20261025/REPORT.md`.

A04 status: implementation and synthetic verification complete. An ordered multi-activity flow can now be saved on a teacher-owned lesson template and re-run in another class without editing the sources. Step kinds reuse existing contracts only: assignment (teacher-owned problem), inquiry (definition-only clone into the target class), and game (existing or generated reflection problem). Flows cap at 12 steps, reject duplicate sources, and cannot be saved on the builtin template. Runs use an idempotency ledger (`lesson_flow_runs` locally with `UNIQUE(teacher_id, run_key)`; `lessonFlowRuns` in Firestore with `lfr_` + SHA-256 ids) so a repeated key returns the stored result and never re-creates steps. Each step is recorded `created`/`failed`; a run is `completed`, `partial`, or `failed`, and failed steps are not auto-retried. The run default is published on the server, while both UIs default the draft checkbox to checked so existing learning-review gating applies. Local inquiry clone remains owner-only; cloud clone uses the existing authorized co-teacher class access. The cloud backup manifest adds a teacher-scoped `lessonFlowRuns` rule (coverage now 123 collections / 107 rules, no student work). Both teacher UIs add the A04 editor with saved-step rendering, add/remove, an unsaved-edit run guard, one run key held across a failed request, and per-step results. Verified: local stage2 25 OK (1 new), cloud learning 47 OK (1 new), cloud inquiry 21 OK (1 new), backup consistency 24 OK, backup 43 OK, essay extensions 18 OK, foundation 10 OK, question types 31 OK, cloud UI 16 checks (1 new), essay browser 28 pass, `node --check`/`py_compile`/whitespace checks clean. Known limits: a crash after the ledger claim leaves a stuck `running` run with no resume; a new key can duplicate completed steps; no per-step retry, schedule automation, flow history, flow sharing, or student flow view. No external licensed content was involved. No schema version bump, package install, production-data access, real-account test, commit, push, merge, or deploy. Details: `.mece/cells/A04-MULTI-ACTIVITY-LESSON-FLOW-20261025/REPORT.md`.

Stage 4 marketplace comparison report (2026-10-25): implementation and synthetic verification complete for A14, A15 and A16; not committed or deployed.

A14 status: teacher-private marketplace collections now exist on the cloud backend (`teacherCollections`, `teacherCollectionItems`) with mixed problem/game items, owner-only access, per-owner unique names, duplicate-add idempotency, bounded item counts, exact-set reorder, reference-only delete, live revalidation (`available` / `withdrawn` / `approval_revoked` / `not_found`), and version-drift flagging without silently rewriting the stored reference. Collection listings never contain package payloads, answers or attachments, and no public/cross-teacher collection exists. The marketplace stays cloud-only because the local server has no marketplace/share subsystem; no duplicate local marketplace was built. The UI adds `내 컴렉션` and `컴렉션에 담기`. Verified in `test_marketplace.py` 47 OK, including owner isolation, withdrawal, approval revocation, reorder/remove/delete, and version drift. Details: `.mece/cells/A14-MARKETPLACE-COLLECTIONS-20261025/REPORT.md`.

A15 status: marketplace search now supports exact stored standard ID/code, duration buckets (`under20`, `20to40`, `over40`, `unknown`), device/material filters, and review status/history, all derived only from existing stored metadata. Missing values remain `unknown`; a recorded empty device/material list means "none required" and never matches `unknown`; no standard, duration, device, material or reviewer is fabricated. Search rows and detail share the same `fit` payload, and existing filters/cursor paging are preserved. The UI adds the fit filter row, card chips, and a `수업 적합 정보` detail table with explicit `미기록` labels. Verified in `test_marketplace.py` 47 OK plus JS syntax checks. Details: `.mece/cells/A15-CLASSROOM-FIT-SEARCH-20261025/REPORT.md`.

A16 status: `POST /api/marketplace/copy-and-assign` now performs copy-then-assign in one continuous path. It requires explicit teacher review consent and an idempotency key, revalidates the live share/version, reuses `preview_problem_package` + `import_problem_package` and `create_assignment`/`create_bundle`, and records provenance on copied problems. Imported copies with incomplete learning review are forced to draft with an explicit message and `visible_to_students: false`; a teacher's `draft: false` cannot override that. Static games reuse `install_game_share` and create the existing reflection assignment (now accepting optional start/due/student/allow-late while preserving defaults). **Revised in the follow-up wave:** approved server-game shares now install the immutable runtime through `ServerGameService.install_server_game` and then assign the reflection activity, returning `install_contract: install_server_game`; revoked/unapproved/hash-mismatched/unrunnable sources return distinct blocking codes instead of `SERVER_GAME_SOURCE_ONLY`. A teacher-scoped `marketplaceCopyJobs` ledger makes retries idempotent, returns the stored result, rejects a changed request under the same key, and allows retry after a recorded failure. Verified in `test_marketplace.py` 49 OK (single/bundle/game/server install+retry/idempotency/draft fallback/blocking codes), `test_marketplace_ui.js` 3 pass, `test_firebase_learning_extensions.py` 57 OK, backup suites 24 + 43 OK, `test_question_package_sharing.py` 13 OK, `py_compile`, and `node --check cloud/site/marketplace.js`. **Bundle retry window fixed (2026-10-25):** `create_bundle` now accepts the same 64-hex `_migration_key` as `create_assignment`, stores `problem_ids`/`assignment_ids`, returns the existing bundle for an identical retry, and raises `MIGRATION_CONFLICT` for a changed request; `marketplace.py` derives `marketplace-copy:{teacher}:{key}:bundle`. Remaining limit: `install_server_game` has no per-teacher install quota (it does not duplicate bytes), which is documented rather than invented. Details: `.mece/cells/A16-COPY-AND-ASSIGN-20261025/REPORT.md`.

Historical status from the previous navigation wave (2026-10-23): dashboard toolkit-overlap fix complete for local/synthetic verification at 1440, 1024, 768, and 390px. Commit `62a9b63` was pushed to `codex/integrate-remote-main-20261019`. A 302-file Cloud Hosting bundle was generated locally. At that checkpoint, production deployment was waiting for live synthetic-school signup and administrator approval; Playwright and physical-device checks were not executed. This paragraph is not the current deployment status.

Scope: local UI-shell changes for the teacher and student `essay.html` applications, the shared `essay.css` / `essay.js`, and only the online-build conversion needed to keep the new shell working. Preserve authentication, class permissions, student QR entry, autosave/submission, grading publication, and `beforeNavigate` / `cleanup` behavior.

Reference inputs:
- Style reference: https://styles.refero.design/style/bb2e29c9-d20a-4b8d-8959-5b506f517ec4
- Motion/layout video: `C:\Users\oswtv\Desktop\56a7fee9-5711-4844-b21f-7d99e488b465.mp4` (28.1s, 1600x1000; frames inspected locally)
- Repository: `C:\Users\oswtv\Documents\Codex\thinkgrow-platform-integration`
- Branch: `codex/integrate-remote-main-20261019`

Constraints: no commit, push, deployment, production data access, package installation, server API/schema changes, or authentication changes. Verification uses synthetic data and local/mock browser tooling only.

## Public home page (2026-10-24)

Active cell: `PUBLIC-HOME-20261024` in `.mece/cells/PUBLIC-HOME-20261024/` (implementation and Codex final review complete).

Scope: new pre-login public home page for the online Hosting root (`cloud/site/index.html`, `public-home.css`, `public-home.js`), plus the minimal build change in `scripts/firebase_prepare.py` so the Hosting root `index.html` now serves the public home page instead of a copy of the teacher login page. Existing teacher/student entry paths (`/교사용_프로그램/essay.html`, `/학생용_프로그램/essay.html`), student QR direct entry, 6-digit codes, autosave, and relogin popup flows are unchanged.

Final verification: Hosting bundle rebuilt locally (304 files). Codex corrected headline wrapping, the mobile anchor offset, QR instructions, small-text contrast, keyboard/no-JS access, and the pre-existing teacher login-context build mismatch. Student login assertions now verify the approved visible ID/6-digit-code flow. Python suites passed 14/14 + 3/3 + 5/5; Node UI passed 28/28; independent browser behavior passed 54/54 and 35 layout records were checked across 11 viewport sizes. The common popup gained one early capability guard for environments without native dialogs; authentication logic was not changed. See `.mece/cells/PUBLIC-HOME-20261024/CODEX_REVIEW.md`. No commit, push, production data access, deployment, or package installation. Browser viewport reflow checks do not claim physical-device or actual browser-UI zoom verification.

## Marketplace follow-up (2026-10-24)

Active cell: `MARKETPLACE-FOLLOWUP-20261024` in `.mece/cells/MARKETPLACE-FOLLOWUP-20261024/` (local implementation and final review complete). The user authorized direct implementation of the remaining review findings. Scope is recorded in `TASK.md`; results, verification, and release limits are in `REPORT.md`. No push or deployment was performed.

Repository instruction references `.mece/Run-Cell.ps1`, but that runner is absent in this checkout. Codex is executing the already-authorized scoped edits directly and recording the outcome here and in `SYNTHESIS.md`.

## Feature-gap audit A01–A17 (2026-10-25 follow-up wave)

Reference: the user's ThinkGrow feature-gap document (A01–A17). Every item was
re-audited against the current worktree; already-implemented work was verified
and skipped, and only the remaining feasible gaps were changed. No official
curriculum text, answer key, score, provenance record, reviewer identity, or
licence was invented, imported, or scraped.

### Implemented in this wave

| Area | Change | Files |
| --- | --- | --- |
| A01 | Separate `마감` and `교사 처리 대기`, four sort modes, and `권한 없음`/`확인 실패` instead of a false `0` for under-permissioned co-teachers | `학생용_프로그램/essay.js`, `essay.css` |
| A05 | `official_approved` normalized to `reviewed`; unverified standards refused at link/publish/AI-load time and excluded from achievement analysis; review/licence/errata state shown with an explicit "not certified official" note; teacher-supplied material warning on catalog and preview, with separate review/responsibility acknowledgements required to save | `서버/essay_stage2.py`, `서버/essay_curriculum.py`, `cloud/curriculum_data.py`, `cloud/assessment_data.py`, `cloud/ai_authoring.py`, `cloud/learning_extensions.py`, `학생용_프로그램/essay-curriculum.js`, `essay.css`, `tests/test_essay_browser.js` |
| A10 | Digest-only rate-limit ledger regression; public projector page regression for loading/success/empty/server-error/network-error/no-token/refresh/fullscreen and injected identity fields | `tests/test_cloud_rate_limit_privacy.py` (new), `tests/test_anonymous_display_ui.js` (new) |
| A13 | Four-item teacher acknowledgement checklist; CSV export disabled until complete and re-checked at click time; page states hardware/accuracy are not verified | `교사용_프로그램/paper-card-scan.html`, `paper-card-scan.js`, `tests/test_paper_card_scan.js` |
| A16 | `create_bundle` idempotency key closes the crash window between bundle creation and copy-job progress storage | `cloud/assessment_data.py`, `cloud/marketplace.py`, `tests/test_firebase_learning_extensions.py` |

### Policy decisions recorded

- `review_status='unverified'` is a hard block; `license_status` and
  `errata_status` remain warnings because the app cannot verify a licence.
- A01 co-teacher grading stays limited to the owner or a full-subject `grade`
  grant; unavailable categories render a reason, never a zero.
- A07 summaries add no diagnostic labels and no automatic grouping; essay
  summaries expose counts only.
- A08 keeps participation, self-report, and server-graded results in separate
  trust tiers and never sums, ranks, or grades across games.
- A13's checklist is an acknowledgement, not hardware validation.
- A16's per-teacher server-game install quota stays **undecided**; options are
  documented instead of inventing a number.
- A10 edge/CDN rate limiting is documented in `A10-EDGE-RATE-LIMIT-20261025`
  but awaits the API hostname, GCP network/security owner, and billing/rollout
  decision; Firestore TTL rollout and cleanup of legacy `key_repr` documents
  also remain operational.

### Still blocked or unverified

- **A05 official content import** — needs an approved source/edition/hash, a
  reuse/display licence, an authorized reviewer identity/evidence, and an
  errata/edition-retirement policy. No content was imported.
- **A04 local `launch_room`** — no safe local room/launch contract exists, so it
  reports a blocked state rather than fabricating rooms or results.
- **A08** — the on-premise `game-hub` console is not aligned, non-question games
  lack a trustworthy result contract, and reflection linking needs a stable game
  identifier.
- **A11/A12/A13/A16** — school network/host reachability, PDF.js/touch/keyboard,
  camera/printer/QR/`BarcodeDetector`, and live Cloud Run install all need real
  hardware or a deployed environment.
- All live Firebase/staging/deployment checks. A02 remains static-review only
  (no automated browser regression).

### Consolidated verification

`test_firebase_learning_extensions.py` 57 OK · `test_essay_curriculum.py` 12 OK ·
`test_essay_extensions.py` 28 OK · `test_essay_stage2.py` 27 OK ·
`test_essay_stage3.py` 13 OK · `test_essay_stage4.py` 20 OK ·
`test_essay_foundation.py` 10 OK · `test_marketplace.py` 49 OK ·
`test_question_package_sharing.py` 13 OK · `test_firebase_backup.py` 43 OK ·
`test_firebase_backup_consistency.py` 24 OK ·
`test_cloud_rate_limit_privacy.py` 5 OK · `test_firebase_stage4.py` 14 (9
skipped) · `test_firebase_assessment_data.py` 14 skipped (emulator) ·
`test_firebase_curriculum_data.py` 12 skipped (emulator). JS
`test_anonymous_display_ui.js` 8 pass · `test_paper_card_scan.js` 13 pass ·
`test_essay_browser.js` 31 pass · `test_marketplace_ui.js` 3 pass ·
`test_stage6_ui_assets.js` 7 pass · `test_firebase_cloud_ui.js` pass.

Incident: a PowerShell `Get-Content`/`Set-Content` rewrite corrupted
`tests/test_firebase_learning_extensions.py` (646 `U+FFFD`). It was rebuilt from
the recorded `edit`/`write` log against `HEAD` (3206 lines, 0 `U+FFFD`, 1404
insertions / 0 deletions); a repo-wide scan found no other affected file. Rule:
never rewrite Korean source files with PowerShell text cmdlets.

No commit, push, merge, deployment, package installation, production-data
access, or real-account test was performed.

## Online-only A04/A08 follow-up (2026-10-25)

Cell: `A08-ONLINE-ANSWER-RECORDS-20261025`. The online A04 room-launch path was reviewed and had
no source defect requiring a fix; its synthetic coverage remains the available evidence, while a
live Cloud Run launch is still unverified. The online A08 gap was corrected for Fraction Blitz and
Word Match: answer submissions are checked against server-owned fixed answer contracts and shown
as checked practice answers, distinct from device-reported scores and server-graded content-game
results. The report explicitly says this does not confirm that the student personally solved the
task. Other games with no answer contract remain participation/self-report only. No local launch,
local game console, production data, deployment, push, commit, merge, schema migration, or package
installation was touched. Static syntax and whitespace checks were run; behavior tests were not.
Details: `.mece/cells/A08-ONLINE-ANSWER-RECORDS-20261025/REPORT.md`.

## A06/A07 online recheck and A10 edge-rate-limit handoff (2026-10-25)

- A06 recheck: local stage-2 suite 27/27, Cloud learning-extension suite 57/57, and browser/UI checks 31/31 plus 18/18 passed with synthetic fixtures.
- A07 recheck: local extensions 28/28 passed, including five targeted format/distribution regressions; the same Cloud 57/57 and UI 18/18 suites include A07 scenarios.
- A10 application limiter remains present. Edge limiting is not deployed: current Firebase Hosting rewrites /api/** directly to Cloud Run, while the public Cloud Run origin is a bypass route. A safe Cloud Armor rollout needs an owner-controlled API hostname, load balancer/serverless NEG, and bypass blocking.
- Initial rule candidate: GET/HEAD /api/essay/public-anonymous-compare, throttle by IP at 180 requests per 300 seconds, return 429, start in preview and tune from logs. This is a proposal only; no live policy was created.
- User confirmed on 2026-10-26 that no owned domain is currently available, so the API hostname/TLS prerequisite is not met. Pending: acquire/assign a domain, GCP security/network operator, billing approval, and preview/enforcement window. Detailed findings: `.mece/cells/A10-EDGE-RATE-LIMIT-20261025/REPORT.md`.

## EduWorld building entry (2026-10-26)

Cell EW-BUILDING-ENTRY-20261026: user-approved first-stage implementation. Scoped exclusively to experiments/eduworld-3d-prototype; Codex direct implementation. Instructions: .mece/cells/EW-BUILDING-ENTRY-20261026/INSTRUCTIONS.md. Existing platform waves and their results are preserved.

Completed: three pilot shared interiors, exploration mode, teacher controls, editor preview, bounded resource lifecycle and packaging. Feature tests 14/14; browser flows 11/11; existing core 48/48; remaining regression 46/47 with one pre-existing gateway exact-string mismatch. Python gateway and isolated package checks pass. Report: .mece/cells/EW-BUILDING-ENTRY-20261026/REPORT.md. No deployment or live data access.


## EduWorld 건물 출입 일괄 확장 · 2026-10-26

`EW-BULK-ENTRY-20261026` 구현·합성 검증 완료. 사용자 승인으로 건물 175종 유형 매핑, 공통 실내 12종, 62종 입구 메타데이터, 새 배치 자동 연결·기존 지도 일괄 연결·입구 수정·실패 보고를 적용했다. 합성 69/69, 브라우저 7+4 점검 묶음, 격리 패키지 검증 통과. 운영 배포는 수행하지 않았다. 세부 결과는 해당 셀의 REPORT.md에 기록했다.


## EduWorld 농촌·기후·지형 주거 첫 제작 · 2026-10-26

EW-RURAL-HOUSING-20261026: 사용자 착수 승인에 따라 독립 모델 60종·미리보기 120개·게임 카탈로그 등록·60바인딩 육상 출입 체험 지도 제작. 실제 GLB/합성 출입 60/60 및 기존 회귀 14/14. 수상·특수 경사·지하·공중 전용 배치 기능은 후속 구현으로 명시. 결과는 해당 셀 REPORT.md. 운영 배포 없음.


## 건물 용도 분류 조사 · 2026-10-26

EW-BUILDING-TAXONOMY-20261026: 상업·생활 268개, 문화·여가 216개, 교통 166개 = 60군/650개 세부 후보 분류. 공식 기관의 분류/시설 안내를 참고한 게임용 편집 목록으로 점포·부속동·복합시설을 구분했다. 전체 표·검색 HTML·JSON 작성 및 필터/ID 수량 확인 완료. 신규 모델 제작이나 게임 코드/카탈로그 변경 없음. 셀 REPORT.md 참고.


## 랜드마크·마천루 레퍼런스 · 2026-10-26

EW-LANDMARK-REFERENCES-20261026: 구글 검색/이미지와 공식·참여기관 자료로 64개 후보 비교표 작성. 고층24·전망탑8·현대문화12·역사14·교통6. 형태 사실/게임 제안/난이도/추천/제작범위 분리 및 직접 출처·구글 이미지 링크 제공. 수량·ID·구문 확인. 게임/에셋 변경 없음. 셀 REPORT.md 참고.


## 650개 세부 후보 × 2 제작 완료 · 2026-10-27

EW-BUILDINGS-650X2-20261026: 상업·생활536, 문화·여가432, 교통332 = GLB1300개 제작 및 게임 등록. 각 입력 ID650개에 A/B 두 구조 변형 대응, 색 제외 형상1300개 고유. 닫힌1278개 공통 실내 연결, 열린/설비22개 명시적 제외. 실제 GLB·입력 대조·배치 검증1300/1300, 관련 회귀32/32. 실제 IAB에서 갤러리 검색/3D와 게임 배치/자동 출입/진입·퇴장 확인. 전체 선택 모델5416개. 세부 범위와 미구현 서비스 동작은 셀 REPORT.md. 운영 배포 없음.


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


## EduWorld 3D 도시형 월드·도로·교량·교사 체험 및 공유 시연 · 2026-10-28

EW-CITY-WORLD-ANTIGRAVITY-20261028: 확정 요구사항(A~F) 전체 구현 완료. 새 맵 생성 모드(town/nature) 및 PRNG 난수 소비 순서 100% 보존, 자동 자연물(나무) 충돌 정리 및 clearedTrees 영구 유지(교량 하부 통과 보존), 미완성 초안 저장/검증(validateDraft)과 수업 시작/공개 엄격 검증(checkReadiness/validate) 분리, 시티즈 스타일 도로 도구(직선/곡선/연속/스냅4종/실시간미리보기/자동교차로 분할·병합/구획도구), 교량·고가 및 자동 경사로(최대 경사 55% 제약, roadGraph v2 및 v1 하위호환, 수면 위 교량 보행 허용, 3D 상판/난간/교각 렌더링), 교사 개인 체험(편집기/map-lab 직접 걸어보기) 및 교실 수업 공유 시연(교사 전용 보라색 아바타+라벨, 실시간 위치 동기화, 학생 30명 자리/과제 비침범, 학생 선택형 교사 따라 보기, 서버 속도·표면 검증 및 15초 단절 정리). 단위 및 통합 테스트 83개 PASS, Python local gateway 통과. 셀 REPORT.md 및 .mece/runs/EW-CITY-WORLD-ANTIGRAVITY-20261028/ 참고. 커밋·배포 없음.