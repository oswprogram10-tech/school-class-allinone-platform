# A10-ANONYMOUS-COMPARISON-20261025 report

Status: implementation and synthetic verification complete. Not committed, pushed,
merged, or deployed. No package, production data, real account, or live cloud
service was used.

## 1. Result

The existing teacher assignment report now has an `익명 답안 비교·큰 화면 (A10)`
panel. A teacher can:

1. see the submitted students and each current submitted version's word count;
2. select 1–40 answers;
3. set an optional title and a 5–120 minute lifetime (default 45);
4. create a shuffled anonymous presentation and open the one-time big-screen link;
5. preview the anonymous cards in the teacher panel; and
6. see recent sessions and revoke an active session.

The public big-screen page is read-only and opens with the token only. It shows
`답안 1`, `답안 2`, … and the answer bodies, not student names, student IDs,
scores, levels, private feedback, class/owner/assignment/session identifiers, or
the stored token hash.

This is a separate A10 feature from the already completed
`A10-INQUIRY-STUDENT-ACTIVITIES-20261025` cell. No inquiry code was changed.

## 2. Files changed

- `서버/essay_features.py`
  - additive `essay_anonymous_displays` table and owner index via
    `CREATE TABLE IF NOT EXISTS` / `CREATE INDEX IF NOT EXISTS`;
  - token/lifetime/card constants and the display notice;
  - card truncation at 4,000 characters;
  - `anonymous_compare()` teacher candidate/session listing;
  - `create_anonymous_display()`, `list_anonymous_displays()`,
    `revoke_anonymous_display()`;
  - `public_anonymous_compare()` on the read-only connection.
- `서버/essay_api.py`
  - authenticated reads `anonymous-compare` and `anonymous-displays`;
  - authenticated writes `anonymous-display-create` and
    `anonymous-display-revoke`;
  - unauthenticated `GET /api/essay/public-anonymous-compare` handled before the
    session check, with no-store/no-referrer/nosniff headers.
- `서버/start_server.py`
  - `json_response(status, data, headers=())` so the public route can send its
    response headers without changing existing callers.
- `cloud/learning_extensions.py`
  - `anonymous-compare` / `anonymous-displays` read actions and
    `anonymous-display-create` / `anonymous-display-revoke` write actions;
  - `anonymousDisplaySessions` collection, `ads_` document ids, digest-only
    token storage, expiry/revoke handling, card snapshot and public payload;
  - `anonymousDisplaySessions` added to the service collection list.
- `cloud/learning_routes.py`
  - unauthenticated `public-anonymous-compare` route before the session/origin
    checks, with `Cache-Control: no-store`.
- `cloud/backup_scope.py`
  - teacher-scoped `anonymousDisplaySessions` rule with `student_work` privacy
    and coverage entry. Coverage is now **124 known collections / 108 rules**.
- `학생용_프로그램/essay-extra.js`
  - `anonymousDisplayPanel()` with candidate checkboxes, title, expiry,
    one-time link/URL, anonymous preview, session list and revoke;
  - wired into `reportExtras()` only when the report has a class id.
- `학생용_프로그램/anonymous-display.html`
  - new public big-screen page; `no-referrer`, `noindex,nofollow`,
    textContent-only rendering, no-store fetch, refresh and fullscreen controls.
- `학생용_프로그램/essay.css`
  - candidate rows, link/URL row, preview cards, session rows, responsive rule.
- `tests/test_essay_extensions.py`
  - one new local A10 test, including the public HTTP route.
- `tests/test_firebase_learning_extensions.py`
  - one new cloud A10 scenario, including the public HTTP route.
- `tests/test_firebase_cloud_ui.js`
  - one new UI scenario and a harness attribute-selector improvement.

No existing table/collection was dropped or rebuilt. The local addition is
additive; no schema version constant was changed. No production route path
outside `/api/essay/` was added.

## 3. Behaviour detail

### Candidate selection and snapshot

- Candidates come from active class members who have an answer whose
  `submission_status` is `submitted` or `resubmission_complete`, and whose current
  version has a non-empty body and a submission timestamp.
- A targeted assignment is limited to its one assigned student.
- Candidate rows are teacher-only. They contain student ID, display name,
  number, current version, submission time, word count, and a truncation flag.
  Answer bodies are not returned by the candidate listing.
- At creation, the selected bodies are copied into the session. Later edits or
  resubmissions do not change an existing presentation.
- Cards are shuffled with `SystemRandom` and relabeled sequentially, so the
  displayed order does not follow the roster or submission order.

### Identity and visibility boundaries

The public payload has exactly these top-level keys:

- `title`, `created_at`, `expires_at`, `cards`, `notice`.

Each card has exactly:

- `label`, `body`, `word_count`, `truncated`.

The public payload does not include student id/name/number, score, level,
feedback, class id, assignment id, owner/teacher id, session id, or token hash.
The public HTML sets `Referrer-Policy: no-referrer` and renders every value with
`textContent`; it has no `innerHTML` and no external script. The fetch uses
`cache: 'no-store'`, `credentials: 'omit'`, and the server sends no-store.

### Token and expiry

- Token: `secrets.token_urlsafe(32)`; only its SHA-256 hex digest is stored.
- Minimum 5 minutes, maximum 120 minutes, default 45.
- The plaintext token is returned only by the create response; list responses
  contain no token or hash.
- Owner-only revoke writes `revoked_at`. Revoked and expired sessions return 404
  from the public endpoint.
- Local timestamps are ISO-8601 UTC strings; cloud timestamps are timezone-aware
  datetimes. Both compare against the current time.
- Invalid, missing, over-long, unknown, revoked, or expired tokens get the same
  404 wording, so the public endpoint does not confirm whether a session exists.

### UI and warnings

- Every panel and public page states that names/IDs/scores/levels/feedback are
  not shown, and that an answer body itself can reveal a name, so the teacher
  must review before projecting.
- The created link is displayed once with a copyable text field and a
  `noopener noreferrer` link.
- The session list shows status (`진행 중`, `만료`, `종료`), card count, and
  expiry; revoke requires confirmation.
- The public page has refresh and fullscreen controls and a clear error state;
  it is not a live-updating or interactive student screen.

## 4. Verification

Synthetic only; no live Firebase, Cloud Run, browser, projector, or real account.

| Check | Result |
| --- | --- |
| `python -B -m unittest discover -s tests -p "test_essay_extensions.py"` | **19 passed** (1 new) |
| `python -B -m unittest discover -s tests -p "test_firebase_learning_extensions.py"` | **48 passed** (1 new) |
| `python -B -m unittest discover -s tests -p "test_essay_stage2.py"` | **25 passed** |
| `python -B -m unittest discover -s tests -p "test_essay_stage3.py"` | **13 passed** |
| `python -B -m unittest discover -s tests -p "test_essay_stage4.py"` | **20 passed** |
| `python -B -m unittest discover -s tests -p "test_firebase_backup*.py"` | **133 passed, 8 skipped** |
| `node tests/test_essay_browser.js` | **28 passed** |
| `node tests/test_firebase_cloud_ui.js` | **17 checks passed** (1 new) |
| `py_compile` on changed Python and tests | passed |
| `node --check` on changed JavaScript and UI test | passed |
| Backup coverage import | **124 collections / 108 rules** |
| UTF-8 BOM / U+FFFD scan on touched files | clean |
| Trailing-whitespace scan on touched files | clean |

The only trailing whitespace found was four pre-existing lines in
`서버/start_server.py` (306, 319, 345, 484); they were not touched by this cell.

The new local test covers:

- multiple students, one non-submitter, and a targeted/foreign teacher;
- candidate listing, duplicate/invalid selection, 4/121-minute bounds, title
  limit, and student denial;
- shuffled labels, exact public top-level/card keys, no student/class/assignment
  IDs, no score/level/feedback fields;
- digest-only storage and absence of the plaintext token in the stored payload;
- list without token, owner-only revoke, 404 after revoke, 404 after manual
  expiry, and foreign-teacher denial;
- the real `essay_api.dispatch` public route, status 200, and all three headers.

The new cloud test covers the same cases against MockFirestore, including a
confirmed public grade in the source data that must not appear in the public
payload, and the real `dispatch_learning_route` public route, 404, and POST
fall-through.

The new UI scenario covers candidate checkboxes, create payload, one-time URL,
text-only preview (`<b>` produces no element), truncation note, active-session
rendering, revoke payload, and a static check that the public HTML has
`no-referrer`, `public-anonymous-compare`, `textContent`, no `innerHTML`, and no
external script.

Regressions: A04 lesson flow, A07 statistics, A03 calendar, inquiry, essay
workflow, stage 2/3/4, cloud learning, backup scope/consistency/IAM/schedule/
media/modules, cloud UI and essay browser suites remain green. The known
unrelated `tests/test_cloud_games_runtime.js` `rewriteHtml` arity failure was not
touched.

## 5. Known limits and deferred items

- **Free-text self-identification is not removed.** The feature is anonymous by
  construction (no identity metadata), not by content redaction. The teacher must
  review projected text. Any automatic name detection/redaction would be a
  separate, error-prone feature and is not claimed.
- **The token is a bearer link.** Anyone who obtains it before expiry can view
  the read-only cards. The page suppresses referrers and the API sends no-store,
  but browser history, a shared screen, a copied URL, or a proxy could still
  expose it. There is no viewer login, one-time view consumption, watermark, or
  per-viewer audit.
- **No QR code, printer view, live refresh/polling, slide controls, per-card
  hide/reveal, or timed card progression.** Refresh reloads the current
  snapshot; fullscreen uses the browser API.
- **No post-creation editing.** To change selected answers or lifetime, revoke
  and create a new session. A lost token cannot be recovered; create a new one.
- **Retention is not automated.** Local rows and cloud
  `anonymousDisplaySessions` remain after expiry/revoke so the owner can see
  status and backups remain consistent. The answer snapshot contains student
  work and is included in the teacher-scoped backup rule. A school retention
  decision is still needed for how long expired/revoked snapshots are kept and
  whether an operator cleanup job should purge them. Until then, do not treat
  expiry as deletion.
- **No public-endpoint rate limiting beyond token entropy and expiry.** The
  token has high entropy and the endpoint is read-only, but a deployment should
  still confirm edge rate limits/abuse monitoring and that CDNs do not cache the
  response.
- **No formal accessibility audit.** The page uses semantic headings, a status
  region, high-contrast-friendly colors, and printable styles, but screen-reader,
  zoom, projector contrast, and actual classroom big-screen checks were not run.
- **No real-browser, live-backend, physical-device, or production test.** The UI
  is verified only by the controlled Node VM harness and static file checks.
- **No commit, push, merge, deploy, package install, production-data access, or
  real-account test.**

## 6. Operational checks still needed before classroom use

1. Verify the local teacher PC and cloud Hosting both serve
   `/학생용_프로그램/anonymous-display.html` and the public API with no cache.
2. Confirm the school's projector/browser fullscreen, zoom, and contrast
   behaviour on the actual classroom device.
3. Decide and document the retention/purge policy for expired/revoked answer
   snapshots, including backup restore implications.
4. Confirm edge/proxy rate limits and monitoring for the unauthenticated
   endpoint, and that tokens are not logged in URLs by any reverse proxy.
5. Brief teachers that they must scan answer text for names before projecting
   and that the link should not be posted in a public channel.
6. Verify backup restore ordering and the `anonymousDisplaySessions` rule in a
   staging project before relying on restore.

No external licensed content, media, textbook text, or third-party asset was
used by this cell.

## 7. Public-page behaviour regression (2026-10-25 follow-up)

`tests/test_anonymous_display_ui.js` (**8 pass**) executes the real inline
controller of `학생용_프로그램/anonymous-display.html` in a `vm` sandbox with a
small DOM and a stubbed `fetch`. Nothing is loaded from the network and no
student data is used. Covered states:

- **loading** — `답안을 불러오는 중입니다.` is shown before the first response;
- **success** — only `label` / `body` are rendered; injected `student_id`,
  `student_name`, `score`, `level`, `feedback`, `teacher_note` never reach the
  DOM; the truncation note and `notice` render; `meta` shows the expiry text and
  the card count;
- **empty** — `표시할 답안이 없습니다.` plus `만료 시간 확인 필요` for an
  unparsable expiry;
- **server error** — error tone, server message, cleared cards, empty `meta`;
- **network failure** — error tone and the token is never echoed;
- **no token** — an explicit message and **zero** network calls;
- **refresh / fullscreen** — both buttons invoke their handlers;
- **large screen** — the page keeps `auto-fit`/`clamp()` responsive sizing and a
  print stylesheet rather than a fixed-width projector layout.

The test also asserts the request uses `cache: 'no-store'`,
`credentials: 'omit'`, and that the document keeps
`<meta name="referrer" content="no-referrer">`.

Unchanged operational gap: the anonymous token still travels in the URL, so a
reverse proxy or browser history can retain it, and there is still no automated
retention purge or real projector test.
