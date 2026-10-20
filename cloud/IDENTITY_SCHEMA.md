# Firebase identity, classroom, curriculum, core assessment, evaluation materials, and live services schema (phase 2 + 3 + 4 + 5)

Status: On 2026-10-19, the local demo-emulator smoke completed successfully: 22 checks passed and one Auth session-revocation sub-scenario remains unverified because the emulator accepted the session cookie after `revoke_refresh_tokens`. The current Phase 4 retention suite also verifies that class-linked AI authoring drafts are included in the dual-approval deletion preview and pre-deletion backup. Production-like verification remains required; deployment and real-data import are not approved by these local results.

All records below are accessed through the Admin SDK on the trusted API. Firestore client rules remain deny-all. The API must derive role and active state from these records on every request; Firebase custom claims are supplementary and never establish class access by themselves.

| Collection | Document ID | Minimum fields | Purpose |
|---|---|---|---|
| `uidMappings` | Firebase Auth UID | `app_user_id`, `role`, `active`, `created_at` | Connect Firebase UID to stable application identity |
| `teachers` | application teacher ID | `uid`, `email`, `name`, `active`, `created_at` | Authoritative teacher profile |
| `teacherEmails` | SHA-256 of trimmed, case-folded email | `uid`, `active` | Email-to-UID lookup without email in the document path |
| `teacherRecovery` | Firebase Auth UID | `salt`, `code_hash`, `revision`, `created_at` | One-time teacher recovery code; never store the code itself |
| `students` | stable application student ID | `uid` (same stable ID by default), `login`, `code_salt`, `code_hash`, `name`, `active` | Student credential and profile. Class membership is stored separately so a student can join more than one class. Hash uses PBKDF2-HMAC-SHA256, 210,000 rounds, matching the existing local credential format |
| `studentLogins` | SHA-256 of case-folded student login ID | `student_id` | Student login lookup |
| `classes` | stable class ID | `owner_id`, `name`, `grade`, `section`, `active`, `status`, `created_at` | Class boundary used by server-side authorization |
| `classTeacherGrants` | `<class_id>__<teacher_id>` | `class_id`, `teacher_id`, `actions`, `subjects`, `revoked`, optional `expires_at` | Optional, revocable and scope-limited co-teacher access. The class owner remains authoritative |
| `classMemberships` | `<class_id>__<student_id>` | `student_id`, `class_id`, `active`, `number`, `joined_at` | Server-verified current student membership; a student may have multiple membership documents |
| `curriculumReleases` | stable release ID | `owner_id`, `content_hash`, `document`, `reviewed_at`, `archived`, `standards_count`, `created_at`, `updated_at` | Teacher-reviewed curriculum package release catalog. Contains origin HTTPS URLs, license metadata, SHA-256 of source file, review notes, and status metadata (`review_status`, `license_status`, `errata_status`). Ownership-bound to authoring teacher |
| `curriculumStandards` | stable standard ID | `release_id`, `owner_id`, `code`, `body`, `subject`, `grade_band`, `content_area`, `source_location`, `archived`, `created_at` | Atomic curricular standards linked to a parent release. Filterable by code, subject, grade band, content area, and query keyword. Ownership-bound to authoring teacher |
| `problems` | stable problem-version ID | problem content, `author_id`, `version`, `status`, embedded `rubrics` (including `student_description`), optional `learning` specification, `created_at`, `updated_at` | Teacher-owned problem bank. An edit archives the old version and creates a new document. Supports teacher-reviewed curriculum standards (`learning`) and rubric student descriptions; core assessment evaluation and Phase 4 attachments enabled |
| `problemShares` | SHA-256 of teacher ID + ordered source problem IDs + content hash | `owner_id`, `source_problem_ids`, `status`, `problem_count`, immutable `package` snapshot, content hash/version, attachment snapshot references, reuse-terms version, rights/privacy attestations and timestamps | Teacher-only sharing catalog. Single questions and 2–30 question bundles are immutable content-addressed versions. Question attachments are copied to independent owner-scoped attachment records after size/hash verification; package metadata contains no student records. Import verifies the still-published exact snapshot and creates recipient-owned problems and attachment copies. Withdrawal is soft; original snapshots remain in the owner's backup. The fixed permission allows nonexclusive copying, editing, and classroom use, not external redistribution or sale. |
| `auditLogs` | random event ID | `actor_id`, `action`, `target_type`, `target_id`, `details`, `created_at` | Server-only audit trail for class, roster, curriculum, problem, assessment, media, retention, vote, and game operations; never includes student access codes or answer text |
| `lessons` | stable lesson ID | `class_id`, `active`, `expires_at`, `closed_at` | Active class lesson used for QR entry |
| `assignments` | stable assignment ID | `problem_id`, `class_id`, `author_id`, optional `bundle_id`/`bundle_index`, `starts_at`, `due_at`, `allow_late`, `status`, `snapshot`, `created_at`, `updated_at` | Teacher-created class/individual assignment with immutable problem snapshot |
| `assignmentBundles` | stable bundle ID | `id`, `title`, `class_id`, `author_id`, `student_id`, `starts_at`, `due_at`, `allow_late`, `status`, `created_at`, `updated_at` | Teacher-created multi-problem assignment bundle. Atomic creation and state propagation across child assignments |
| `answers` | `<assignment_id>__<student_id>` | `assignment_id`, `student_id`, `current_version`, `submission_status`, `grading_status`, `submitted_at`, `created_at`, `updated_at` | 1:1 assignment answer record per student. Tracks current active version and submission/grading lifecycles |
| `answerVersions` | stable version ID | `answer_id`, `version`, `body`, `input_mode`, `recorder_id`, `transcribed_at`, `saved_at`, optional `submitted_at` | Append-only immutable answer text revisions with input mode ('student_web', 'proxy_paper', 'proxy_oral') |
| `gradingResults` | stable grading ID | `answer_version_id`, `answer_id`, `grader_id`, `confirmed`, `scores`, `feedback`, `level`, `public`, `created_at`, `updated_at` | Teacher grading record. Always created with `public: false`; made public only via explicit publish action |
| `assignmentExceptions` | `<assignment_id>__<student_id>` | `assignment_id`, `student_id`, `due_at`, `allow_resubmission`, `updated_at` | Individual student deadline adjustments and resubmission permissions |
| `answerRevisions` | stable revision ID | `assignment_id`, `student_id`, `version_id`, `revision_points`, `next_action`, `reason`, `created_at` | Student self-revision commentary linking version updates to teacher guidance |
| `selfReflections` | `<assignment_id>__<student_id>__<version>` | `assignment_id`, `student_id`, `version_id`, `understanding`, `note`, `created_at` | Student metacognitive traffic-light reflection ('confident', 'confused', 'need_help') |
| `attachments` | stable attachment ID | `problem_id`, `owner_id`, `name`, `mime`, `storage_path`, `byte_size`, `sha256`, optional `shared_snapshot_id`, `created_at` | Teacher problem attachments (PNG, JPEG, PDF, TXT; 2MB/file). Shared snapshots and recipient imports receive independent immutable bytes and owner metadata; existing `attachments/{id}` storage objects are included in owner backups. |
| `answerMedia` | stable media ID | `student_id`, `assignment_id`, `media_type`, `file_name`, `mime_type`, `storage_path`, `size_bytes`, `sha256`, `created_at` | Student drawings & teacher voice feedback (5MB per-file, 15MB quota, SHA-256 deduplication) |
| `answerTranscripts` | stable transcript ID | `assignment_id`, `student_id`, `source_type`, `raw_transcript`, `edited_transcript`, `status`, `created_at`, `updated_at` | Non-destructive OCR & STT transcript drafts ('ocr', 'stt', 'manual') |
| `teacherAiAccounts` | teacher ID | `teacher_id`, `model`, `enabled`, `ciphertext`, `nonce`, `tag`, `masked_key`, `updated_at` | Teacher AI configuration with AES-256-GCM encrypted API key bound to teacher ID as AAD |
| `studentProcessingPermissions` | `<class_id>__<student_id>__external_ai` | `class_id`, `student_id`, `purpose`, `state`, `evidence`, `policy_hash`, `revision`, `updated_at` | School and parent consent record required prior to external AI processing |
| `aiVirtualDeliberations` | stable deliberation ID | `assignment_id`, `student_id`, `teacher_id`, `perspective_a`, `perspective_b`, `is_simulated`, `status`, `created_at` | Multi-perspective AI virtual deliberations with verbatim quotation verification |
| `aiAuthoringJobs` | SHA-256 of teacher ID + request ID | `owner_id`, optional `class_id`, `request_id`, `request_fingerprint`, `status`, generated `items`, `usage`, timestamps | Teacher-owned, idempotent AI question drafts. Class-linked jobs are included in the class retention preview and dual-approval deletion backup; unlinked drafts remain teacher-managed. No automatic purge is performed |
| `aiAuthoringDailyUsage` | `<teacher_id>__<UTC date>` | `owner_id`, `date`, `count`, `updated_at` | Transactional daily AI-authoring quota ledger; operational counters are excluded from backup |
| `aiRequestMetrics` | `<teacher_id>__<YYYY-MM-DD>` | `teacher_id`, `date`, `total_requests`, `real_requests`, `simulated_requests`, `estimated_cost_usd`, `tokens` | AI cost observability separating simulated from billable API calls |
| `localEvidenceRecords` | stable evidence ID | `teacher_id`, `class_id`, `source_type`, `title`, `content`, `is_shared`, `status`, `created_at` | Teacher-curated local evidence records (exemplars, rubrics) scoped to class |
| `observations` | stable observation ID | `class_id`, `student_id`, `teacher_id`, `note_text`, `is_public`, `created_at` | Teacher observations with student privacy boundary (`is_public` filter) |
| `studentPortfolios` | `<class_id>__<student_id>` | `student_id`, `class_id`, `version_trajectories`, `saved_at` | Student growth portfolios with unassessed versions explicitly marked `'미평가'` |
| `schoolRecordDrafts` | `<class_id>__<student_id>__<subject>` | `student_id`, `class_id`, `teacher_id`, `subject`, `draft_text`, `guideline_warnings`, `approval_status`, `updated_at` | School record sentence drafts with MOE guideline validation and teacher approval gate |
| `retentionPolicies` | class ID | `class_id`, `teacher_id`, `retention_days`, `approver_2_id`, `status`, `approved_at`, `created_at`, `updated_at` | Dual-teacher approved retention policies with Firebase Auth password confirmation; class-linked AI authoring jobs are included in expiration previews and pre-deletion backups |
| `retentionDeletionLogs` | stable log ID | `class_id`, `teacher_id`, `approver_2_id`, `scope`, `deleted_counts`, `backup_snapshot_path`, `created_at` | Deletion audit records retaining pre-deletion snapshots before purging expired data |
| `polls` | stable poll ID | `id`, `class_id`, `created_by`, `title`, `description`, `options`, `allow_multiple`, `status`, `total_voters`, `show_results`, `join_code`, `created_at`, `updated_at` | Independent anonymous poll. 6-digit join code, options, tallies, and student view masking |
| `pollVoterHashes` | `<poll_id>__<token_hash>` | `poll_id`, `token_hash`, `class_id`, `created_at` | SHA-256 single-direction device token hash preventing duplicate votes; no student personal identity stored |
| `pollRetentionPolicies` | class ID | `class_id`, `teacher_id`, `status`, `period`, `reason`, `auto_delete_enabled`, `updated_at`, `last_auto_purge_at`, `last_auto_purge_count` | Retention policy gate required before clearing voter hashes, supports auto-purge |
| `gameScopes` | game ID | `game_id`, `class_id`, `teacher_id`, `updated_at` | Enforces single-active-class-per-engine lock and owner-teacher release boundary |
| `gameRooms` | `<game_id>__<class_id>` | `game_id`, `class_id`, `teacher_id`, `room_code`, `status`, `state`, `participants`, `created_at`, `updated_at` | Realtime game room state and participant list for Cloud Run stateless reconnection recovery |
| `gameModules` | `install-<32hex>` for new general installs; `share-<32hex>` for shared copies; legacy rows keep their original source ID | `id`, `install_id`, `source_module_id`, `owner_id`, `name`, `version`, `package_hash`, `content_hash`, `source_type` (`approved_catalog`/`trusted_signature`/`approved_submission`), optional `catalog_id`, `signature_status`, `storage_layout`, `storage_prefix`, `previous_version`, `installed_at`, optional `submission_id`/`submission_package_hash`/`submission_content_hash`, optional `shared_from{share_id,source_module_id,source_version,package_hash}` | Per-teacher static game installation registry. `source_module_id` is the ZIP manifest/catalog identity; `id`/`install_id` is the path, room, scope, backup, rollback, and API identity. Legacy rows without the split are read as `install_id = source_module_id = document id`. Existing rows are never reused or re-owned for another teacher. `approved_submission` installs remain valid after reviewer revocation, but cannot be newly published; existing shared copies are not deleted |
| `gameModuleBackups` | `<install_id>__<version>` | `id`, `install_id`, `source_module_id`, `name`, `version`, `package_hash`, `storage_layout`, `backed_up_at` | Owner-scoped previous installation version metadata and immutable package for rollback. Legacy rows without `install_id` use the document id as both identities |
| `gameSubmissions` | `sub-<random hex>` | `id`, `owner_id`, `status` (`pending_review`/`approved`/`rejected`/`revoked`), `source_module_id`, `title`, `version`, `manifest`, preview `files`, `package_hash`, `content_hash`, `package_bytes`, `unpacked_bytes`, `file_count`, `entry_file`, `signature_status`, `verification`, `storage_layout` (`submission-archive-v1`), `storage_prefix`, `archive_object`, `archive_generation`, `privacy_confirmed`, `approval{submission_id,reviewer_uid,approved_at,package_hash,content_hash,source_module_id,version,entry_file,archive_generation}`, review/rejection/revocation timestamps and reasons | Teacher-authored static game ZIP submitted for independent review. The original ZIP is immutable under `game-submissions/<submission_id>/<hash>/package.zip`; the owner-only submission list is visible to its submitter, while a server-configured reviewer gets a separate pending-review queue and detail view. Only the submitter can install an approved submission. Only a server-configured reviewer UID can approve/reject/revoke, and approval binds the submission ID, ZIP hash, normalized content hash, source identity, and archive generation. Rejected/revoked rows and archives are retained |
| `gameShares` | 32-hex SHA-256 of publisher ID + source module ID + package hash | `id`, `owner_id`, `source_module_id`, `status` (`published`/`withdrawn`), `title`, `description`, `category`, `version`, `package_hash`, `content_hash`, `source_type` (`approved_catalog`/`trusted_signature`/`approved_submission`), optional `catalog_id`, optional `source_submission_id`/`submission_package_hash`/`submission_content_hash`, `package_bytes`, `unpacked_bytes`, `file_count`, preview `files`, `manifest`, `verification`, `signature_status`, `storage_layout` (`share-archive-v1`), `storage_prefix`, `archive_object`, rights/privacy attestations and timestamps, `terms_version` | Teacher-only shared static game catalog. The archive is an immutable publish-time snapshot under `game-shares/<share_id>/<hash>/package.zip`; withdrawn snapshots remain for the publisher's backup and existing recipient copies. Publishing and importing both re-evaluate the current approved-catalog-content/trusted-signature source policy, or the current reviewer approval for an `approved_submission` source. Reviewer approval revocation soft-withdraws derived shares and blocks new installs/copies without deleting existing copies. Listings expose only safe metadata, never owner IDs or teacher e-mail |
| `gameShareReports` | SHA-256 of reporter teacher ID + share ID | `owner_id`, `reporter_id`, `reported_owner_id`, `share_id`, `reason`, `status`, `reviewer_uid`, review note/timestamps | One report per teacher/share. Only an independently configured reviewer may dismiss a report or atomically mark the published share withdrawn. Reports and reviewer decisions are audited and owner-scoped in backups. |
| `gameUsageDaily` | SHA-256 of teacher ID + UTC date | `owner_id`, `date`, `bytes_downloaded`, `request_count`, `updated_at` | Transactional daily per-publisher download counter; operational usage records are excluded from restore. |

Online mini-games (`fraction_blitz`, `word_match`) add an opaque `run_id` to each newly opened `gameRooms` document. A code-joined participant is bound to that run and owns server-managed `mini_progress` (ordered sequence, attempt, score/status and rate window). Generic room sync cannot overwrite that progress. Mini-game leave preserves progress but disables scoring until rejoin. Old rooms without a run ID require an explicit teacher reopen; no bulk migration runs. `gameActivityLogs` stores immutable, deterministic event IDs scoped to class/game/run/student/sequence. Mini-game records explicitly carry `score_source=student_device_report` and `official_grade=false`; they are class-scoped backup/timeline evidence, not trusted server-graded answers. Request-supplied student IDs are not accepted.

Problem-share attachment groups are stored as `attachment_source_refs: [{attachments: [reference, ...]}, ...]`. Firestore does not support directly nested arrays. Reads also normalize old flat single-problem references, empty attachment-free lists, and legacy mock snapshot groups; no existing share is rewritten automatically.

Teacher signup first creates an email/password Auth identity, then atomically creates its Firestore profile, UID mapping, email index, and recovery hash. If the Firestore write fails, the newly created Auth user is deleted as compensation. Cloud signup is closed unless `THINKGROW_TEACHER_SIGNUP_INVITE` is configured and matches the submitted invite code. Local emulator signup does not require an invite.

Game-package review uses the server-only comma-separated Firebase Auth UID list `THINKGROW_GAME_PACKAGE_REVIEWER_UIDS`. It is empty by default; when empty or absent, all submission review/approval endpoints are denied. The server resolves the authenticated teacher's Auth UID from the session/profile, never from a request field. The submitter's application ID and the reviewer's Auth UID must identify different teacher accounts. `approved=true`, e-mail strings, app IDs, or client-supplied reviewer IDs are not authorization.

The Cloud Run template defaults to a 250 MiB per-teacher installed-game storage ceiling and a 1 GiB per-publisher daily content-download ceiling (UTC reset). Operators can override these nonnegative byte values using `THINKGROW_GAME_STORAGE_QUOTA_BYTES` and `THINKGROW_GAME_DAILY_DOWNLOAD_QUOTA_BYTES`. Each response is charged to the owner of the installed module; every content-file response reserves quota transactionally. Older installs without byte metadata are conservatively estimated at the 50 MiB package maximum. Current usage appears in the game dashboard.

Teacher login is verified by Firebase Auth email/password REST API; student code login checks the stored PBKDF2 hash and membership, then mints and exchanges a Firebase custom token. Lesson QR login transactionally consumes the token only when its lesson and student/class relationship are active. Both produce an eight-hour Firebase session cookie named `__session`; production cookies are `Secure`, `HttpOnly`, `SameSite=Strict`, and `Path=/`. Password recovery rotates the recovery code and revokes Auth refresh tokens.

The API checks the exact configured `Origin` on every identity POST, limits request bodies, and never logs request URLs or bodies. The in-memory login throttle is a secondary guard only; it is not a distributed rate limiter and must be replaced or supplemented before a public launch. Firebase Auth and Cloud Run protections remain necessary.

## Classroom and roster authorization (phase 3A)

- A class owner can list and manage their own class and roster.
- A co-teacher with a live `read` grant can list the class and view its roster. A grant limited to particular subjects does not permit reading assessment data for a different subject; roster access is separate from subject assessment access.
- Student roster creation, update, and membership changes are owner-only, even if a co-teacher has an `assign` grant. This matches the current local application's class-owner boundary; the grant does not silently broaden roster administration.
- The student access code is returned only when a student is first created. Later roster reads and updates never return it. Only salted PBKDF2 hashes are stored, and audit entries exclude the code.
- Student credentials and class membership are separate records, so the data model can represent one stable student in multiple classes. The current roster API only creates a new student in one class; linking an existing student to another class is not implemented yet.

## Problem-bank and curriculum criteria boundary (phase 3B/3C)

- Authenticated teachers can list only their own problem documents and create or revise their own problems.
- Revision is copy-on-write: the prior document is marked archived and retained, and a new document with incremented version and newly generated rubric IDs is created transactionally with its audit entry.
- Curriculum package management (`curriculumReleases`, `curriculumStandards`) is teacher-owned and verified server-side:
  - Format `think-grow-curriculum/v1` with 1~500 standards, <= 180KB package payload.
  - HTTPS origin and license URLs without userinfo or fragments, lowercase 64-char SHA-256 hash.
  - Dual preview/import verification with teacher-bound SHA-256 preview hash and `reviewed == True` guard.
  - New release IDs are deterministic 32-hex hashes of the teacher ID and content hash. A transaction checks that identity so concurrent imports create exactly one release and audit event. Existing randomly assigned releases remain valid and are recognized by their owner/content hash.
  - Release metadata, up to 500 standards, and the audit event are committed in one transaction. There is no multi-batch publication or best-effort compensating deletion.
  - Archive/unarchive reads the release and its standards within one transaction, then atomically changes the release, every child standard, and the audit event. Active teacher ownership is checked again inside each transaction.
  - The former 500-write Commit/transaction limit was removed in 2023; request-size and time limits still apply. Packages remain bounded to 180KB and 500 standards. See [Firestore release notes](https://docs.cloud.google.com/firestore/docs/release-notes#March_29_2023) and [quotas](https://firebase.google.com/docs/firestore/quotas).
- Problems can link teacher-reviewed curriculum standards (`learning`) and rubric-level `student_description`:
  - Every referenced standard must be owned by the teacher, unarchived, and belong to an unarchived release.
  - Standard subject must strictly match the problem's subject.
  - Review flags must contain all four boolean keys: `alignment`, `language`, `evidence`, `fairness`.
  - Optional writing scaffold (`keywords`, `graphic_organizer`, `sentence_starters`, `approved`, `teacher_memo`) is validated and stored.
  - Problem revision with pre-existing learning criteria requires `learning` in the update payload (`CURRICULUM_SPEC_REQUIRED` 409) to avoid silent criteria loss.
- Core assessment APIs (assignments, answers, grading, publication, revisions, reflections), Phase 4 evaluation materials (attachments, multimedia, OCR, AI deliberation, portfolios, CSV exports, dual-approval retention), and Phase 5 independent voting/roulette and realtime game scopes/rooms/modules are implemented in the cloud foundation with server-side authorization. `/readyz` remains 503 (`ready: false`) pending production infrastructure deployment and live token revocation verification.

## Core assessment and evaluation workflow boundary (phase 3 core evaluation)

- **Immutable Assignment Snapshot**: At assignment creation time, a deep snapshot of the authored problem, rubrics, and reviewed learning criteria is embedded directly into the assignment document. Subsequent edits or archiving of the author's problem do not retroactively alter the assigned criteria or rubrics.
- **Student View Masking (`student_problem`)**:
  - Teacher-only fields (`model_answer`, `author_id`, `teacher_memo`, unapproved scaffolds) are stripped before sending to students.
  - Hints are blanked if `show_hint` is false.
  - Curriculum release `review_note` is excluded from the student view.
  - Rubric descriptions and level guides are hidden; students receive only element labels, max scores, and `student_description`.
- **Append-only Answer Versions & Concurrency Control**:
  - Each student response creates an immutable record in `answerVersions`.
  - Students must provide `expected_version` matching the current version; concurrent modifications result in a 409 `CONCURRENT_MODIFICATION` error.
  - Resubmission of the exact same text for an already submitted answer returns the existing submission idempotently without duplicating versions or raising errors. Modifying submitted text without permission is rejected with 409 `ALREADY_SUBMITTED`.
- **Strict Separation of Grading and Publication**:
  - Teacher evaluations (`POST /api/essay/grade`) create private `gradingResults` records with `public: false`.
  - Students querying assignment detail or history cannot see unconfirmed or unpublished evaluations (`result: None`).
  - Only an explicit `POST /api/essay/publish` operation flips `public: true` and updates the answer's `grading_status: 'published'`.
- **Teacher Proxy Input & Revision Loops**:
  - Teachers with `grade` permission can record paper or oral responses (`input_mode: 'proxy_paper' | 'proxy_oral'`), storing the teacher ID in `recorder_id`.
  - Structured revision guidance (1~2 revision points, 1 next action) sets `allow_resubmission` and updates the answer to `revision_allowed`.
  - Student revisions document the addressed points and rationale, resetting the resubmission grant to prevent duplicate submissions.
- **Audit Trails**: All assignment creations, state transitions, proxy inputs, submissions, grading, publishing, guidance, media, and retention events record server-side audit logs with actor and target references, strictly omitting sensitive student passwords and answer bodies.

## Evaluation materials and data governance boundary (phase 4 evaluation materials)

- **Problem Attachments & Answer Media Storage**:
  - Teacher problem attachments (`POST /api/essay/attachment-add`, `GET /api/essay/attachment`) allow PNG, JPEG, PDF, and TXT (up to 2MB). Author-only upload; assigned students access via immutable snapshot linkage with secure download disposition headers (`nosniff`, `private, no-store`).
  - Student media uploads (`POST /api/essay/media-upload`, `GET /api/essay/media-download`) strictly prohibit SVG formats (preventing stored XSS). Supports drawings and audio/voice recordings (PNG, JPEG, WebP, MP3, WAV, M4A, OGG, WebM) with a 5MB per-file limit and a 15MB total student quota.
  - Idempotent deduplication uses SHA-256 content hashing to avoid redundant Storage blob uploads (`reused: True`).
  - Downloads enforce sandboxed headers: `Content-Security-Policy: default-src 'none'; sandbox`, `X-Content-Type-Options: nosniff`, and `Cache-Control: private, no-store`.
  - Media integrity checks (`GET /api/essay/media-integrity`) verify SHA-256 hash consistency and report corruption or missing blobs.

- **Non-Destructive OCR & Transcript Drafts**:
  - Engine availability (`GET /api/essay/ocr-available`) verifies local Tesseract installation and Korean (`kor`) language pack availability. If uninstalled, returns `available: false` and `ocr-recognize` responds with 501 `NOT_IMPLEMENTED`.
  - Transcript saving (`POST /api/essay/transcript-save`, `GET /api/essay/transcripts`) preserves raw and edited transcripts separately in `answerTranscripts` as non-destructive drafts without overwriting original student response text.

- **Teacher AI Account Encryption & Student Consent Gates**:
  - AI API keys (`POST /api/essay/ai-account-save`, `GET /api/essay/ai-settings`) are encrypted at rest using authenticated encryption with associated data (AES-256-GCM), cryptographically binding `teacher_id` as AAD to prevent cross-account key reuse. Raw API keys are never stored or returned to clients in plaintext; only masked keys (last 4 characters) are visible.
  - External AI deliberation and batch proposals strictly require both school retention policy approval and individual student/parent consent records (`studentProcessingPermissions` with `purpose: 'external_ai'`). Requests without verified consent are rejected with 403 `CONSENT_REQUIRED`.

- **Multi-Perspective AI Virtual Deliberation & Observability**:
  - Deliberation previews (`POST /api/essay/ai-deliberation-preview`, `POST /api/essay/ai-deliberation-confirm`) generate dual perspectives (`perspective_a`, `perspective_b`) and verify that verbatim citations appear in the student's submitted text. Quotation mismatches trigger automated fallback to teacher direct scoring.
  - AI observability (`GET /api/essay/ai-cost-observability`) cleanly separates simulated local requests from actual billable external provider requests, tracking request volume and estimated tokens without mingling simulation with production billing.

- **Classroom Local Evidence & Isolation**:
  - Local evidence registration (`POST /api/essay/evidence-register`, `POST /api/essay/evidence-revoke`, `GET /api/essay/evidence-search`) supports exemplars, rubric criteria, and class answer banks strictly partitioned by teacher and class boundary. Revoked evidence is immediately excluded from active search results.

- **Growth Portfolios & School Record Drafts**:
  - Portfolios (`GET /api/essay/portfolio`, `POST /api/essay/portfolio-save`) track score and feedback trajectories across answer revisions. Unassessed submissions are explicitly displayed as `'미평가'` and are never converted to 0.
  - Classroom observations (`POST /api/essay/observation-create`, `GET /api/essay/observations`) enforce student privacy: only observations flagged with `is_public: 1` are visible to students; private notes remain teacher-only.
  - School record sentence generation (`GET /api/essay/school-record-draft`, `POST /api/essay/school-record-save`) inspects text against Ministry of Education guidelines to detect dogmatic/speculative language and issues warnings. Final approval requires explicit teacher confirmation (`is_approved: True`); drafts cannot silently become approved records.

- **CSV Formula Injection Defense & UTF-8-SIG BOM**:
  - Education office CSV exports (`GET /api/essay/education-office-csv-preview`, `GET /api/essay/education-office-csv-download`) and standard assessment exports (`GET /api/essay/export`) prefix user-controlled text cells starting with formula trigger characters (`=`, `+`, `-`, `@`, `\t`, `\r`) with a single quotation mark `'` to prevent DDE/formula injection in spreadsheet software.
  - All CSV files are served with UTF-8-SIG byte order mark (`\ufeff`) for seamless Excel/Hangul compatibility without encoding corruption.

- **Dual-Approval Retention & Secure Deletion**:
  - Retention policies (`GET /api/essay/retention-policy`, `POST /api/essay/retention-policy-save`, `POST /api/essay/retention-policy-confirm`) require two independent teachers. Second approver confirmation requires re-authenticating with their Firebase Auth password.
  - Deletion previews (`GET /api/essay/retention-delete-preview`) compute exact expiration scopes and deletion candidate counts.
  - Deletion execution (`POST /api/essay/retention-delete-execute`) requires dual confirmation and password re-entry, creating a permanent audit log and preserving pre-deletion backup snapshots before purging expired data.

## Remaining gates before production use

- Verify Firebase session-cookie revocation against a production-like Auth project or a supported dedicated integration environment; do not weaken `check_revoked=True` to accommodate the emulator result.
- Operational readiness `/readyz` remains 503 (`ready: false`) pending production infrastructure deployment and live token revocation verification.
- Phase 5 features (independent voting/roulette, realtime game scopes/rooms, static module lifecycle and rollback) are fully implemented and verified in the local emulator environment. Real production project connection, Cloud Run container build, and live deployment are pending.
- Have the project owner register the Firebase web app, enable Email/Password Auth, create/confirm the Firestore database in the selected region, configure Cloud Run's service identity for Firestore/Auth and custom-token signing, and set a signup invite secret before any live deployment.
- Add Firebase Hosting `/api/**` rewrite only after a Cloud Run service has been provisioned and its exact region/name confirmed.

The smoke test used only disposable synthetic users and records in `demo-think-grow`; its cleanup removes the teacher/student Auth users and Firestore fixtures. No real Firebase account, project, collection, database, Hosting rewrite, secret, or deployment was changed.
