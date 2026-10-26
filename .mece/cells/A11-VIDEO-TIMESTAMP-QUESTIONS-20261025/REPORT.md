# A11 — 영상 시간 위치 질문: implementation report

Date: 2026-10-25
Cell: `A11-VIDEO-TIMESTAMP-QUESTIONS-20261025`
Result: **implemented on local and cloud backends with a teacher view and a
standalone student page; synthetic tests pass; not committed or deployed.**

## Implemented behaviour

### Local backend (`서버/essay_features.py`, `서버/essay_api.py`)

- Additive tables `essay_video_activities` and `essay_video_responses` created
  with `CREATE TABLE IF NOT EXISTS`; no schema version bump. Responses are
  unique per `(activity_id, student_id, prompt_id, prompt_version)`.
- Constants: title 120, prompt 500, response 2000, 1–20 prompts, positions
  0–86400 seconds, prompt ids prefixed `vp_`.
- `video_activity_save`:
  - teacher role + class read access; create or own-activity edit only;
  - HTTPS-only URL and `rights_confirmed: true`;
  - normalize prompt positions and text; existing prompt ids are preserved when
    present, new ones are generated; prompt version increments on content change;
  - audit `video_activity_create` / `video_activity_update`.
- `list_video_activities`:
  - teacher: own class activities with response counts;
  - student: active class membership only, with prompt count and answered count;
    the list summary omits `video_url`.
- `video_activity_detail`:
  - teacher: all class responses with student name/number and prompt text;
  - student: own responses only; the detail summary now includes `video_url`
    solely so the student can open the media. Authorization is derived from the
    signed-in account, never from a supplied student id.
- `video_response_save`:
  - active student + membership; prompt must belong to the activity;
  - supplied `prompt_version` must equal the current version, otherwise 409;
  - response text and optional self-reported position; audit records prompt
    version, response length, and position, never a watch-time claim.
- Local API actions: `video-activities` (GET), `video-activity-detail` (GET),
  `video-activity-save` (POST), `video-response-save` (POST).

### Cloud backend (`cloud/learning_extensions.py`)

- Collections `videoActivities` and `videoResponses`; ids `va_` / `vr_`.
- Equivalent authorization and validation:
  - `_video_class_role` uses teacher class read permission or an active student
    membership;
  - `_video_link` accepts only absolute HTTPS URLs without credentials;
  - `_normalize_video_prompts` preserves valid existing prompt ids, increments
    version on prompt changes, and enforces the same bounds;
  - teacher responses include student names resolved through active membership;
  - student responses are filtered by the signed-in student id;
  - timestamps are converted with `_iso` so the payload stays JSON-serializable.
- Actions registered in `READ_ACTIONS` / `WRITE_ACTIONS`:
  `video-activities`, `video-activity-detail`, `video-activity-save`,
  `video-response-save`.
- Student detail exposes `video_url`; the list summary does not.
- Backup: `videoActivities` is teacher-owned (`owner_id`); `videoResponses` is
  linked through owned activity ids as `student_work`. Restore validation checks
  that a response's activity exists and the student is an active member of that
  activity's class. No video bytes are copied.

### Teacher UI (`학생용_프로그램/essay-extra.js`, `essay.js`)

- New `videos` view under `활동·기록` labelled `영상 질문 활동`.
- `videoActivityView` provides:
  - activity list with prompt count, prompt version, response count, and a
    `영상 열기` link;
  - create/edit form with title, HTTPS URL, rights checkbox, add/remove prompt
    rows (position seconds + prompt), and explicit no-hosting/no-download note;
  - response table with student, prompt position, prompt version, prompt text,
    response, student-reported position, and saved time;
  - a link back to the teacher-supplied video and the fixed note that watch time
    is not used to judge understanding.
- The view is registered in `teacherViewMeta` and the teacher render map.

### Student UI (`학생용_프로그램/video-activity.html`, `video-activity.js`)

- Standalone page linked from `함께 활동`.
- Session check requires a student account; 401 shows a login link; non-student
  accounts are told to sign in as a student.
- Activity list shows prompt and answered counts without leaking the URL.
- Detail view shows each prompt at its timestamp, a textarea, an optional
  self-reported position, a per-prompt `이 위치에서 영상 열기` link using `#t=`,
  and a save button. A 409 reloads the latest prompts and explains that the
  question changed.
- `referrer` is `no-referrer`; every value is rendered with text nodes. No
  `innerHTML`, no third-party script, no external font/CDN, no upload.

## Changed files

- `서버/essay_features.py`
- `서버/essay_api.py`
- `cloud/learning_extensions.py`
- `cloud/backup_scope.py`
- `cloud/backup_service.py`
- `학생용_프로그램/essay-extra.js`
- `학생용_프로그램/essay.js`
- `학생용_프로그램/video-activity.html` (new)
- `학생용_프로그램/video-activity.js` (new)
- `tests/test_essay_extensions.py`
- `tests/test_firebase_learning_extensions.py`
- `tests/test_stage6_ui_assets.js` (new)

## Verification

- `python -B -m py_compile` on all touched Python files: passed.
- `python -B -m unittest discover -s tests -p test_essay_extensions.py`: **21 OK**.
  New coverage includes teacher create/list/detail, student own-response detail,
  `video_url` availability only in detail, prompt-version conflict, non-HTTPS
  rejection, rights requirement, another teacher's activity, non-member student,
  and a student seeing no other student's response.
- `python -B -m unittest discover -s tests -p test_firebase_learning_extensions.py`:
  **50 OK**. Equivalent cloud coverage plus HTTP/provider-level read/write action
  registration.
- `python -B -m unittest discover -s tests -p test_firebase_backup.py`: **43 OK**;
  `test_firebase_backup_consistency.py`: **24 OK** (new collection links and
  restore relationships included).
- `python -B -m unittest discover -s tests -p test_essay_stage2.py`: **26 OK**;
  `test_essay_assets.py`: **5 OK** (teacher/student bundles compile).
- `node --test tests/test_essay_browser.js`: **28 pass**.
- `node --test tests/test_stage6_ui_assets.js`: **6 pass**, including A11 page
  action names, self-reported position, 409 reload, no `innerHTML`, and no
  external script.
- `node --check` on `essay.js`, `essay-extra.js`, `essay-stage2.js`,
  `video-activity.js`, `worksheet.js`, and the paper-card scripts: passed.
- `node --test tests/test_firebase_cloud_ui.js`: **1 suite pass / 17 checks**,
  no regression in the existing cloud UI scenarios.

## Known limits and operational checks

- No live camera/browser, real school video host, school network filter, or
  licensed-content test was performed. The teacher must verify URL reachability
  and classroom-use rights before assigning.
- The platform does not detect whether the video actually played, how long it
  played, or whether the student watched. Self-reported position is user input
  and must not be treated as evidence of watching.
- Prompt editing keeps old responses under their old version; there is no
  side-by-side version comparison, per-prompt analytics, transcript, subtitles,
  or download.
- No activity-level publish/close window, class-wide publication, QR entry, or
  notification was added; students see activities for classes they belong to as
  soon as the teacher saves them.
- A student who leaves the class loses access on the next membership check, but
  already stored responses remain for the owning teacher and backup.
- No rate limiting, retention purge, audit export, accessibility review with a
  screen reader, or tablet test.
- Backup restore is verified with synthetic data only. A production restore must
  confirm video activity/response ordering and class-membership consistency.

## External licensing / content conditions

The video is third-party media. The teacher must confirm that classroom use,
linking, and any display are permitted; this feature does not grant a license,
copy bytes, or bypass a paywall/DRM. Do not upload licensed video files to the
repository or Hosting build.

## Deferred items and decisions needed

- School decision: approved video hosts, network allow-list, and whether
  off-campus access is permitted.
- Product decision: whether activities need explicit open/close dates and
  publication approval before students can see them.
- Technical decision: whether self-reported position should be removed entirely
  in a future version to avoid misinterpretation; it is retained here only as
  explicitly labelled user input.

No commit, push, merge, deploy, package install, production-data access, or real
account test was performed.
