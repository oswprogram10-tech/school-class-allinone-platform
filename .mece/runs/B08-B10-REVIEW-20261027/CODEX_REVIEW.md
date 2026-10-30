# B08–B10 Codex review — 2026-10-27

Result: changes required before completion or deployment. Product source was reviewed, not edited.

## Confirmed findings

1. **P1 — B10 module is omitted from the release source.** `cloud/identity.py:16` imports `cloud/picture_password.py`, but neither `scripts/firebase_deploy.py:32` (`SOURCE_FILES`) nor `.dockerignore` includes the new module. `build_source_files()` only adds game assets/runtime files beyond this allowlist. A release using these lists cannot import the identity service. Add the module to both lists and assert its presence in the release archive/import smoke test.

2. **P1 — B09 cannot reload its application while disconnected.** The new device-key path restores IndexedDB data only after the application scripts load; no service worker or explicit application-shell cache is registered. Hosting responses use `Cache-Control: no-cache` (`cloud/firebase.json:9`). A real installed Edge test, serving the actual generated student bundle with that header and synthetic IndexedDB data, reloaded successfully online but failed offline with `net::ERR_INTERNET_DISCONNECTED`. See `browser-offline.json`. Cache and version the student application shell, including its required resources, before advertising offline refresh/restart.

3. **P1 — B09 offline re-entry never transitions back to the online session.** `EssayOffline.resumeOffline()` sets `offlineMode=true`; `startOffline()` sets `offlineSession=true`. Both `syncOfflineDrafts()` and `refreshOfflineCourses()` return while this flag remains set (`학생용_프로그램/essay.js:620`–`646`), and the online listener only calls those functions. The synthetic scenario unlocked a student, stored one pending draft, resumed offline, then restored `navigator.onLine=true`: zero answer requests were sent and one pending draft remained. Revalidate the server session on reconnection, check that its student matches the local owner, reacquire/unlock the data key, and then synchronize. A failed or mismatched server session must require normal login and must not send local answers under another account.

4. **P2 — B08 reordering course items creates replacement assignments.** `_course_artifact_key()` includes the item's array index (`cloud/learning_extensions.py:4926`), and `_normalize_course_item()` discards any item identity. Publishing assignments `[p1,p2]` then republishing the same items as `[p2,p1]` created four assignments in an isolated execution of the actual materialization method. The republished course points to new assignment IDs; prior submissions remain on the old tasks and no longer contribute to that course's displayed progress. Give each course item a stable instance ID and use it across reordering, insertion, and republication. Two deliberate uses of the same problem must still have separate item IDs.

## Regression-test gap

The unmodified `test_essay_browser.js` now fails 3/31 tests (submission acknowledgement, multimodal submission, structured-answer submission). Its DOM harness has no `navigator`; the new offline-submit check accesses `navigator.onLine`. Executing the same tests with an in-memory-only harness change adding `navigator: {onLine: true}` passes 31/31. This establishes a missing test-environment update, not evidence that real online browsers cannot submit. Update the harness and retain separate explicit offline-submission coverage; do not remove assertions to hide the failures.

## Passing verification

- `test_firebase_learning_extensions.py`: 58 passed.
- Local `demo-think-grow` Auth/Firestore: course composition 5 passed, picture password integration 1 passed, existing lesson/offline-key integration 1 passed. Existing emulator services were reused; synthetic fixtures ran their cleanup. No production project was accessed.
- `test_essay_offline.js`: 19 passed using controlled IndexedDB and actual Web Crypto.
- `test_picture_password_ui.js`: four controlled UI scenarios passed.
- `test_firebase_cloud_ui.js`: 19 controlled UI scenarios passed.
- Student home/calendar regressions: 11 passed; unmodified student-controller suite: 28 passed, 3 failed as described above.
- Installed headless Edge: persistent non-extractable key could be read in a subsequent online page instance; offline page reload failed. No physical tablet or school network was tested.

## Scope and actions

The user-approved local device-key re-entry, 50MB/150MB/three-course/seven-day limits, draft-only automatic saving, and automatic content refresh were preserved as review requirements. This review does not reopen those decisions. It checked their implementation.

No product edits, commit, push, deployment, package installation, production account access, or production data changes were performed. B11–B13 should wait for these completion blockers to be corrected and reverified.
