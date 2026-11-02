# Firebase identity, classroom, curriculum, core assessment, evaluation materials, and live services schema (phase 2 + 3 + 4 + 5)

Status: On 2026-10-19, the local demo-emulator smoke completed successfully: 22 checks passed and one Auth session-revocation sub-scenario remains unverified because the emulator accepted the session cookie after `revoke_refresh_tokens`. The current Phase 4 retention suite also verifies that class-linked AI authoring drafts are included in the dual-approval deletion preview and pre-deletion backup. Production-like verification remains required; deployment and real-data import are not approved by these local results.

All records below are accessed through the Admin SDK on the trusted API. Firestore client rules remain deny-all. The API must derive role and active state from these records on every request; Firebase custom claims are supplementary and never establish class access by themselves.

| Collection | Document ID | Minimum fields | Purpose |
|---|---|---|---|
| `uidMappings` | Firebase Auth UID | `app_user_id`, `role`, `active`, `created_at` | Connect Firebase UID to stable application identity |
| `teachers` | application teacher ID | `uid`, `email`, `name`, `active`, `created_at` | Authoritative teacher profile |
| `teacherEmails` | SHA-256 of trimmed, case-folded email | `uid`, `active` | Email-to-UID lookup without email in the document path |
| `teacherRecovery` | Firebase Auth UID | `salt`, `code_hash`, `revision`, `created_at` | One-time teacher recovery code; never store the code itself |
| `students` | stable application student ID | `uid` (same stable ID by default), `login`, `code_salt`, `code_hash`, `code_ciphertext`, `code_nonce`, `code_encryption_version`, `name`, `active` | Student credential and profile. Six-digit access codes are PBKDF2-HMAC-SHA256 hashed for login and AES-256-GCM encrypted with student-ID AAD for teacher-only explicit reveal. Class membership is stored separately so a student can join more than one class. Hash uses 210,000 rounds, matching the existing local credential format |
| `studentLogins` | SHA-256 of case-folded student login ID | `student_id` | Student login lookup |
| `guardianInvites` | SHA-256 of one-time random invitation code | `class_id`, `student_id`, `teacher_id`, SHA-256 email binding, status and expiry | One-use, seven-day account invitation; raw code and email are not stored. Backups archive it but active restore never replays it |
| `guardianLinks` | SHA-256 of guardian UID + class ID + student ID | guardian UID/email/name, class/student/teacher IDs, approval status and timestamps | Teacher-reviewed parent-to-child relationship. Only the owning teacher approves or revokes; archived links are never restored as active access |
| `guardianReports` | random report ID | class/student/guardian link IDs, week range, teacher-written summary, selected record IDs, status and timestamps | Read-only weekly share; selected learning excerpts are re-read from their source at access time and score/level/feedback fields are omitted. Archived with class backups but excluded from active restore so restoring a backup cannot revive guardian access or resurface old reports. Class retention deletion removes expired summaries |
| `classes` | stable class ID | `owner_id`, `name`, `grade`, `section`, `active`, `status`, `created_at` | Class boundary used by server-side authorization |
| `classTeacherGrants` | `<class_id>__<teacher_id>` | `class_id`, `teacher_id`, `actions`, `subjects`, `revoked`, optional `expires_at` | Optional, revocable and scope-limited co-teacher access. The class owner remains authoritative |
| `classMemberships` | `<class_id>__<student_id>` | `student_id`, `class_id`, `active`, `number`, `joined_at` | Server-verified current student membership; a student may have multiple membership documents |
| `curriculumReleases` | stable release ID | `owner_id`, `content_hash`, `document`, `reviewed_at`, `archived`, `standards_count`, `created_at`, `updated_at` | Teacher-reviewed curriculum package release catalog. Contains origin HTTPS URLs, license metadata, SHA-256 of source file, review notes, and status metadata (`review_status`, `license_status`, `errata_status`). Ownership-bound to authoring teacher |
| `curriculumStandards` | stable standard ID | `release_id`, `owner_id`, `code`, `body`, `subject`, `grade_band`, `content_area`, `source_location`, `archived`, `created_at` | Atomic curricular standards linked to a parent release. Filterable by code, subject, grade band, content area, and query keyword. Ownership-bound to authoring teacher |
| `problems` | stable problem-version ID | problem content, `author_id`, `version`, `status`, embedded `rubrics` (including `student_description`), optional `learning` specification, `created_at`, `updated_at` | Teacher-owned problem bank. An edit archives the old version and creates a new document. Supports teacher-reviewed curriculum standards (`learning`) and rubric student descriptions; core assessment evaluation and Phase 4 attachments enabled |
| `problemShares` | SHA-256 of teacher ID + ordered source problem IDs + content hash | `owner_id`, `source_problem_ids`, `status`, `problem_count`, immutable `package` snapshot, content hash/version, attachment snapshot references, reuse-terms version, rights/privacy attestations and timestamps | Teacher-only sharing catalog. Single questions and 2–30 question bundles are immutable content-addressed versions. Question attachments are copied to independent owner-scoped attachment records after size/hash verification; package metadata contains no student records. Import verifies the still-published exact snapshot and creates recipient-owned problems and attachment copies. Withdrawal is soft; original snapshots remain in the owner's backup. The fixed permission allows nonexclusive copying, editing, and classroom use, not external redistribution or sale. |
| `auditLogs` | random event ID | `actor_id`, `action`, `target_type`, `target_id`, `details`, `created_at` | Server-only audit trail for class, roster, curriculum, problem, assessment, media, retention, vote, and game operations; never includes student access codes or answer text |
| `lessons` | stable lesson ID | `class_id`, `active`, `expires_at`, `closed_at` | Class lesson lifecycle and optional end-of-lesson backup. Student login QR contains no lesson token and is independent of this record |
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
| `teacherAIAccounts` | teacher ID | `owner_id`, active `provider`, provider-specific `provider_keys` (AES-GCM ciphertext, nonce, model, AAD version), `enabled`, `revision`, `updated_at`; legacy OpenAI ciphertext remains readable | Teacher-owned OpenAI, Claude (Anthropic), or Gemini API credentials. New ciphertext is bound to `<teacher_id>:<provider_id>` as AES-256-GCM AAD; plaintext keys are never returned. Provider keys can be selected, tested, rotated, or removed independently |
| `studentProcessingPermissions` | `<class_id>__<student_id>__external_ai` | `class_id`, `student_id`, `purpose`, `state`, `evidence`, `policy_hash`, `revision`, `updated_at` | School and parent consent record required prior to external AI processing |
| `aiVirtualDeliberations` | stable deliberation ID | `assignment_id`, `student_id`, `teacher_id`, `perspective_a`, `perspective_b`, `is_simulated`, `status`, `created_at` | Multi-perspective AI virtual deliberations with verbatim quotation verification |
| `aiAuthoringJobs` | SHA-256 of teacher ID + request ID | `owner_id`, optional `class_id`, `request_id`, `request_fingerprint`, `status`, generated `items`, `usage`, timestamps | Teacher-owned, idempotent AI question drafts. Class-linked jobs are included in the class retention preview and dual-approval deletion backup; unlinked drafts remain teacher-managed. No automatic purge is performed |
| `aiAuthoringDailyUsage` | `<teacher_id>__<UTC date>` | `owner_id`, `date`, `count`, `updated_at` | Transactional daily AI-authoring quota ledger; operational counters are excluded from backup |
| `aiRequestMetrics` | SHA-256 of teacher ID + request ID | `actor_id`, `request_id`, `assignment_id`, optional `student_id`, `provider_id`, `model`, token counts, nullable estimated cost, `status`, `is_simulated`, `created_at` | Per-request observability. Request text and API keys are excluded. Provider-reported token usage is recorded; exact USD cost stays unknown unless a trusted pricing source is added |
| `aiProviderUsageDaily` | SHA-256 of teacher ID + `__` + UTC date | `owner_id`, `date`, `count`, `updated_at` | Transactionally reserved per-teacher daily AI request quota across Cloud Run instances; operational counter is excluded from backups/restores |
| `localEvidenceRecords` | stable evidence ID | `teacher_id`, `class_id`, `source_type`, `title`, `content`, `is_shared`, `status`, `created_at` | Teacher-curated local evidence records (exemplars, rubrics) scoped to class |
| `observations` | stable observation ID | `class_id`, `student_id`, `teacher_id`, `note_text`, `is_public`, `created_at` | Teacher observations with student privacy boundary (`is_public` filter) |
| `studentPortfolios` | `<class_id>__<student_id>` | `student_id`, `class_id`, `version_trajectories`, `saved_at` | Student growth portfolios with unassessed versions explicitly marked `'미평가'` |
| `schoolRecordDrafts` | `<class_id>__<student_id>__<subject>` | `student_id`, `class_id`, `teacher_id`, `subject`, `draft_text`, `guideline_warnings`, `approval_status`, `updated_at` | School record sentence drafts with MOE guideline validation and teacher approval gate |
| `retentionPolicies` | class ID | `class_id`, `teacher_id`, `retention_days`, `approver_2_id`, `status`, `approved_at`, `created_at`, `updated_at` | Dual-teacher approved retention policies with Firebase Auth password confirmation; class-linked AI authoring jobs are included in expiration previews and pre-deletion backups |
| `retentionDeletionLogs` | stable log ID | `class_id`, `teacher_id`, `approver_2_id`, `scope`, `deleted_counts`, `backup_snapshot_path`, `created_at` | Deletion audit records retaining pre-deletion snapshots before purging expired data |
| `polls` | stable poll ID | `id`, `class_id`, `created_by`, `title`, `description`, `options`, `allow_multiple`, `status`, `total_voters`, `show_results`, `join_code`, `created_at`, `updated_at` | Independent anonymous poll. 6-digit join code, options, tallies, and student view masking |
| `classroomDiagnosticClassState` | class ID | `class_id`, `active_session_id`, `last_session_id`, `updated_at` | Per-class active-session pointer; all mutations check the teacher/class owner and active student membership |
| `classroomDiagnosticSessions` | random session ID | `id`, `class_id`, `teacher_id`, `status`, `subject_code`, `subject`, `prompt`, `event_sequence`, `started_at`, `ended_at` | Teacher-started formative diagnosis session; one active session per class; answer text is not stored here |
| `classroomDiagnosticSubmissions` | `<session_id>__<student_id>` | `class_id`, `session_id`, `student_id`, server-derived `student_name`/`number`, `prompt_snapshot`, `answer`, `revision`, `request_id`, `submitted_at`, optional `resolved`/`teacher_memo` | Latest formative response per student/session; idempotent client request, no client-provided score or identity accepted, not an official grade |
| `classroomDiagnosticEvents` | `<session_id>__<12-digit sequence>` | `class_id`, `session_id`, `sequence`, `type`, minimal event fields, `target_student_id`, `created_at` | Cursor-paged, class-scoped relay for subject change, new-submission notice and targeted teacher feedback; answer text is never duplicated in the event |
| `pollVoterHashes` | `<poll_id>__<token_hash>` | `poll_id`, `token_hash`, `class_id`, `created_at` | SHA-256 single-direction device token hash preventing duplicate votes; no student personal identity stored |
| `pollRetentionPolicies` | class ID | `class_id`, `teacher_id`, `status`, `period`, `reason`, `auto_delete_enabled`, `updated_at`, `last_auto_purge_at`, `last_auto_purge_count` | Retention policy gate required before clearing voter hashes, supports auto-purge |
| `gameScopes` | `<game_id>__<class_id>` for current sessions; legacy game-ID documents are read during transition | `game_id`, `class_id`, `teacher_id`, `updated_at` | Per-class authorization and session boundary. Multiple classes can operate one bundled engine concurrently; each runtime has an isolated child process/port, lease, checkpoint, session cookie and class-scoped data. A configurable process cap bounds capacity |
| `gameRooms` | `<game_id>__<class_id>` | `game_id`, `class_id`, `teacher_id`, `room_code`, `status`, `state`, `participants`, `created_at`, `updated_at` | Per-class room state and participant list for Cloud Run reconnection recovery; operations on one class do not mutate another class's room |
| `gameResourcePackReleases/{game_id}` and `/versions/{version}` | Signed G1 v2 resource release registry for bundled cloud engines. The root document is the active version pointer (`status`, `version`, `release_id`, `package_sha256`); immutable version documents pin the verified index object generation and SHA-256, package digest, signature key ID, and publication status. Full file declarations stay in a generation-pinned Cloud Storage index to remain below Firestore document limits. Engine entry tickets pin the selected release version; each asset read rechecks the existing game session, class, run, and version status. No student data is stored here. |
| `gameModules` | `install-<32hex>` for new general installs; `share-<32hex>` for shared copies; legacy rows keep their original source ID | `id`, `install_id`, `source_module_id`, `owner_id`, `name`, `version`, `package_hash`, `content_hash`, `source_type` (`approved_catalog`/`trusted_signature`/`approved_submission`), optional `catalog_id`, `signature_status`, `storage_layout`, `storage_prefix`, `previous_version`, `installed_at`, optional `submission_id`/`submission_package_hash`/`submission_content_hash`, optional `shared_from{share_id,source_module_id,source_version,package_hash}` | Per-teacher static game installation registry. `source_module_id` is the ZIP manifest/catalog identity; `id`/`install_id` is the path, room, scope, backup, rollback, and API identity. Legacy rows without the split are read as `install_id = source_module_id = document id`. Existing rows are never reused or re-owned for another teacher. `approved_submission` installs remain valid after reviewer revocation, but cannot be newly published; existing shared copies are not deleted |
| `gameModuleBackups` | `<install_id>__<version>` | `id`, `install_id`, `source_module_id`, `name`, `version`, `package_hash`, `storage_layout`, `backed_up_at` | Owner-scoped previous installation version metadata and immutable package for rollback. Legacy rows without `install_id` use the document id as both identities |
| `gameSubmissions` | `sub-<random hex>` | `id`, `owner_id`, `status` (`pending_review`/`approved`/`rejected`/`revoked`), `source_module_id`, `title`, `version`, `manifest`, preview `files`, `package_hash`, `content_hash`, `package_bytes`, `unpacked_bytes`, `file_count`, `entry_file`, `signature_status`, `verification`, `storage_layout` (`submission-archive-v1`), `storage_prefix`, `archive_object`, `archive_generation`, `privacy_confirmed`, `approval{submission_id,reviewer_uid,approved_at,package_hash,content_hash,source_module_id,version,entry_file,archive_generation}`, review/rejection/revocation timestamps and reasons | Teacher-authored static game ZIP submitted for independent review. The original ZIP is immutable under `game-submissions/<submission_id>/<hash>/package.zip`; the owner-only submission list is visible to its submitter, while a server-configured reviewer gets a separate pending-review queue and detail view. Only the submitter can install an approved submission. Only a server-configured reviewer UID can approve/reject/revoke, and approval binds the submission ID, ZIP hash, normalized content hash, source identity, and archive generation. Rejected/revoked rows and archives are retained |
| `gameShares` | 32-hex SHA-256 of publisher ID + source module ID + package hash | `id`, `owner_id`, `source_module_id`, `status` (`published`/`withdrawn`), `title`, `description`, `category`, `version`, `package_hash`, `content_hash`, `source_type` (`approved_catalog`/`trusted_signature`/`approved_submission`), optional `catalog_id`, optional `source_submission_id`/`submission_package_hash`/`submission_content_hash`, `package_bytes`, `unpacked_bytes`, `file_count`, preview `files`, `manifest`, `verification`, `signature_status`, `storage_layout` (`share-archive-v1`), `storage_prefix`, `archive_object`, rights/privacy attestations and timestamps, `terms_version` | Teacher-only shared static game catalog. The archive is an immutable publish-time snapshot under `game-shares/<share_id>/<hash>/package.zip`; withdrawn snapshots remain for the publisher's backup and existing recipient copies. Publishing and importing both re-evaluate the current approved-catalog-content/trusted-signature source policy, or the current reviewer approval for an `approved_submission` source. Reviewer approval revocation soft-withdraws derived shares and blocks new installs/copies without deleting existing copies. Listings expose only safe metadata, never owner IDs or teacher e-mail |
| `gameShareReports` | SHA-256 of reporter teacher ID + share ID | `owner_id`, `reporter_id`, `reported_owner_id`, `share_id`, `reason`, `status`, `reviewer_uid`, review note/timestamps | One report per teacher/share. Only an independently configured reviewer may dismiss a report or atomically mark the published share withdrawn. Reports and reviewer decisions are audited and owner-scoped in backups. |
| `gameUsageDaily` | SHA-256 of teacher ID + UTC date | `owner_id`, `date`, `bytes_downloaded`, `request_count`, `updated_at` | Transactional daily per-publisher download counter; operational usage records are excluded from restore. |

Online mini-games (`fraction_blitz`, `word_match`) add an opaque `run_id` to each newly opened `gameRooms` document. A code-joined participant is bound to that run and owns server-managed `mini_progress` (ordered sequence, attempt, score/status and rate window). Generic room sync cannot overwrite that progress. Mini-game leave preserves progress but disables scoring until rejoin. Old rooms without a run ID require an explicit teacher reopen; no bulk migration runs. `gameActivityLogs` stores immutable, deterministic event IDs scoped to class/game/run/student/sequence. Mini-game records explicitly carry `score_source=student_device_report` and `official_grade=false`; they are class-scoped backup/timeline evidence, not trusted server-graded answers. Request-supplied student IDs are not accepted.

Problem-share attachment groups are stored as `attachment_source_refs: [{attachments: [reference, ...]}, ...]`. Firestore does not support directly nested arrays. Reads also normalize old flat single-problem references, empty attachment-free lists, and legacy mock snapshot groups; no existing share is rewritten automatically.

Local signup retains its existing email/password flow. Online teacher enrollment uses `THINKGROW_TEACHER_SIGNUP_MODE=school_approval` and `THINKGROW_ADMIN_API_URL`: the administrator API owns schools, invite codes, applications, approval audit, seat reservations, and resumable signup jobs in the dedicated `thinkgrow-school-registry` Firestore database. The teacher API calls only the administrator's internal OIDC-protected application endpoints. It creates Firebase Auth identities and teacher-owned profile data in the default database; a minimal school-name and active-membership projection is retained there because the teacher runtime needs it. No invite secret, application record, approval audit, or signup job is copied to the default database. Signup retries reuse the admin-reserved Auth UID and idempotently finalize the teacher profile. The shared `THINKGROW_TEACHER_SIGNUP_INVITE` is not a Cloud Run signup path and is removed from generated runtime configuration. Public rate-limit documents store only hashes and expire through the configured Firestore `delete_after` TTL policy.

Game-package review uses the server-only comma-separated Firebase Auth UID list `THINKGROW_GAME_PACKAGE_REVIEWER_UIDS`. It is empty by default; when empty or absent, all submission review/approval endpoints are denied. The server resolves the authenticated teacher's Auth UID from the session/profile, never from a request field. The submitter's application ID and the reviewer's Auth UID must identify different teacher accounts. `approved=true`, e-mail strings, app IDs, or client-supplied reviewer IDs are not authorization.

The Cloud Run template defaults to a 250 MiB per-teacher installed-game storage ceiling and a 1 GiB per-publisher daily content-download ceiling (UTC reset). Operators can override these nonnegative byte values using `THINKGROW_GAME_STORAGE_QUOTA_BYTES` and `THINKGROW_GAME_DAILY_DOWNLOAD_QUOTA_BYTES`. Each response is charged to the owner of the installed module; every content-file response reserves quota transactionally. Older installs without byte metadata are conservatively estimated at the 50 MiB package maximum. Current usage appears in the game dashboard.

Teacher login is verified by Firebase Auth email/password REST API; student ID and six-digit code login checks the stored PBKDF2 hash and membership, then mints and exchanges a Firebase custom token. Student login QR codes contain only the public student login-page URL; the legacy lesson-token endpoint remains available for compatibility but new student login QR codes never use it. Game-room QR codes remain separate and require an authenticated student session. Both produce an eight-hour Firebase session cookie named `__session`; local/emulator cookies use `HttpOnly`, `SameSite=Strict`, and `Path=/`, while cloud cookies use `Secure`, `HttpOnly`, `SameSite=Lax`, and `Path=/` so registered B21/B22 top-level OIDC callbacks can authenticate the existing session. Cookies remain host-only. Password recovery rotates the recovery code and revokes Auth refresh tokens.

The API checks the exact configured `Origin` on every identity POST, limits request bodies, and never logs request URLs or bodies. The in-memory login throttle is a secondary guard only; it is not a distributed rate limiter and must be replaced or supplemented before a public launch. Firebase Auth and Cloud Run protections remain necessary.

## Classroom and roster authorization (phase 3A)

- A class owner can list and manage their own class and roster.
- A co-teacher with a live `read` grant can list the class and view its roster. A grant limited to particular subjects does not permit reading assessment data for a different subject; roster access is separate from subject assessment access.
- Student roster creation, update, and membership changes are owner-only, even if a co-teacher has an `assign` grant. This matches the current local application's class-owner boundary; the grant does not silently broaden roster administration.
- Student access codes are never included in roster reads or audit records. A class owner can explicitly reveal a code through an authenticated action; the server decrypts the AES-GCM copy and writes an audit record without the code. Code resets replace both the hash and encrypted copy. Existing accounts created before encrypted copies were added remain hash-only and must have their code reset before it can be revealed. Code reveal depends on the configured stable cloud master key.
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


## 2026-11-02 온라인 자원팩 구현 후 상태
Cloud Run 경로 구현: 서명된 G1 v2 릴리스 검증 후 GCS immutable pack + generation-pinned index 등록, Firestore 버전 포인터, 검증된 Cloud mode만 활성화, EngineBridge 세션/학급/실행 회차 확인, Node gateway asset streaming, Cloud Run image validator 포함. 합성 테스트 11개 통과(저장 4, 릴리스/세션 5, gateway 2). 61개 생성 pack의 G1 계약/ZIP 검사 통과, unsigned release candidate 준비.

미완료: candidate에는 trusted package.sig가 없으며 GCS/Firestore에 등록하지 않았고 Cloud Run 배포와 실제 브라우저 검수를 하지 않았다. 운영 자원 제공은 계속 fail-closed다. `phase5_complete=false`; `phase6_started=false`.


## 2026-11-02 실제 자원 저장소 후속 검수

사용자가 승인한 시험 자원 범위에서 `schoolclassscorecheck-server-game-build` 버킷의 고유 `g4-resource-validation/<run>/` 경로와 `g4ResourcePackValidation/<run>/gameResourcePackReleases` 하위 문서만 사용했다. 기존 운영 릴리스·계정·수업 자료는 읽거나 수정하지 않았다. 임의 생성한 메모리 내 시험 서명키의 공개키를 이 시험 publisher에만 주입했으며, 앱 신뢰키와 실제 후보 서명은 변경하지 않았다.

실제 후보의 최소/최대 크기 자원 ZIP 2개(합계 8,134,761 bytes)로 10개 검사가 통과했다: 미검증 모드 활성화 거절, 실제 서명 릴리스 등록, 동일 릴리스 재등록, 두 팩의 generation 고정 range read와 SHA 확인, HEAD, 잘못된 세션 거절, 미등록 경로 거절, 캐시된 index 사용 중에도 철회 재확인, 활성 포인터 미변경. 세션 인증 자체는 합성 주입이므로 실제 Firebase 계정·HTTPS 쿠키·브라우저·Cloud Run 전체 검수를 대신하지 않는다. 61팩 전체 업로드 검수도 아니다.

최초 실검수는 Firestore SDK의 `Transaction not in progress`로 실패했다. 실패 기록은 `live-resource-results-attempt1.json`에 보존했다. `cloud/resource_pack_release.py`를 SDK `transactional` 실행 방식으로 수정해 자동 시작·재시도를 적용했다. 수정 후 결과는 `live-resource-results.json`이며 시험 GCS 객체 3개와 격리 문서를 정리했고 남은 객체 0개를 확인했다.

배포 준비에서도 누락을 수정했다. `scripts/firebase_deploy.py`의 명시적 압축 목록에 `cloud/resource_pack_store.py`, `cloud/resource_pack_service.py`, `서버/game_resource_packs.py`를 추가했다. GLB가 기본 컨테이너에 다시 포함되던 선택 규칙과 Docker 예외를 제거해 모델은 자원팩 제공 경로를 사용하도록 했다. 기본 catalog는 계속 포함한다. 자원팩 자동 검사 9개와 배포 범위 검사 4개가 통과했다.

사용자는 기존 서명 도구/키 위치를 모른다고 답했다. 현재 저장소의 배포 자동화에도 게임 서명 생성 경로를 찾지 못했다. 기존 공개키만으로 개인키를 복원할 수 없으므로 새 서명 수단 설정에 관한 사용자 결정을 요청했다. 후보는 여전히 unsigned/unverified이며 정식 등록·활성화·Cloud Run 배포·브라우저 실검수는 남아 있다. `phase5_complete=false`; `phase6_started=false`.


## 2026-11-02 새 서명 수단과 전체 팩 실검수

사용자가 기존 서명 수단을 모른다고 답한 뒤 새 Windows 보호 키 생성과 공개키 추가를 승인했다. `scripts/sign_game_release_windows.py`를 구현했고 기존 프로젝트 공개키를 보존했다. 개인키는 Windows current-user DPAPI로 저장소 밖에 암호화 보관했다. `docs/game-modules/windows-game-signing-2026-11-02.md`에 경로·공개키·복구 제한·연구 근거를 기록했다. 61팩 후보의 `package.sig`를 생성하고 신뢰키 검증을 통과했다. 기본 팩 생성/후보 준비 도구는 이 새 게임 릴리스 키 ID를 사용한다.

서명된 61팩 전체(299,405,205 archive bytes)를 격리된 실제 GCS/Firestore 경로에 등록했다. 각 팩마다 파일 1개를 generation 고정 range read로 취득해 SHA를 대조했으며, 활성화 거절·HEAD·잘못된 세션·미등록 경로·철회·활성 포인터 보존을 포함한 68개 검사가 통과했다. 각 ZIP의 모든 파일 검사는 로컬 G1/아카이브 검사와 업로드 검증에서 수행했고, 온라인 조회는 팩별 대표 파일 61개다. `live-resource-full-results.json`에 원문과 객체 62개 삭제/남은 객체 0개/격리 문서 삭제를 기록했다. 운영 릴리스 목록은 수정하지 않았다.

실제 Chrome CDP에서 loopback 게이트웨이→실제 `cloud/api_server.py`→자원 제공기→GCS 경로를 확인했다. 파일 SHA, HEAD 원래 크기/빈 본문, private cache, CORS 헤더 미허용, 비로그인 401, 다른 반 403, 미등록 자원 404를 검사했다. 신원 인증은 합성 세션이며 실제 Firebase 계정 검수가 아니다. Playwright 미설치에 따른 최초 하네스 실패를 보존하고 기존 Chrome CDP 방식으로 전환했다. 후속 통과 결과는 `live-resource-results.json`과 `live-resource-browser-bridge-results.json`에 있다. 첫 실제 API 하네스에서 favicon 경로에 fixture 설정 필드가 없던 오류도 기록했으며 Settings dataclass를 사용하도록 보정했다.

HTTP HEAD의 내부 POST 응답에서 빈 본문에 원래 에셋 Content-Length를 붙이던 오류를 수정했다. 내부 Content-Length는 실제 전송 바이트로, X-Resource-Content-Length는 원본 크기로 분리하고 게이트웨이가 최종 HEAD 헤더를 복원한다. 과거 통합 패치 생성 도구도 GLB를 기본 이미지에 다시 포함하지 않도록 맞췄다.

검증: 자원팩 관련 기존 회귀 42개, Cloud 자원 제공기 9개, Windows 서명 3개, 게임 계약 10개, 배포 범위 4개, Node 게이트웨이 2개가 통과했다. 서명 자체가 Cloud mode 검증을 뜻하지 않으므로 정식 후보의 mode는 계속 unverified이며 운영 등록/활성화하지 않았다. 별도 Cloud Run 시험 서비스에서 HTTPS 경로를 검수 중이다. `phase5_complete=false`; `phase6_started=false`.


## 2026-11-02 Cloud Run 자원팩 HTTPS 실검수 완료

전용 비공개 시험 서비스 `tg-g4-resource-d500ac09837c`에서 실제 Cloud Run → 기존 Node gateway → 실제 Python API 처리 함수 → 자원 제공기 → GCS의 Chrome HTTPS 검수가 통과했다. 전용 풀 빌드 `93030de4-8e94-4e16-b505-19110375f39b`, 이미지 `us-central1-docker.pkg.dev/schoolclassscorecheck/server-game-images/tg-g4-resource-d500ac09837c@sha256:759a21c7a131fb9ab7a4e0444b80dedca710a786092c4d1fa8045696921694f2`다. 익명 Cloud Run 호출을 거절했고 허용된 운영자 신원 아래에서 합성 게임 세션으로 파일 SHA·HEAD·private cache·CORS 미허용·비로그인/다른 반/미등록 자원 차단을 확인했다.

시험 서비스의 게임 신원은 합성이며 registry는 공개 메타데이터의 읽기 전용 시험 스냅샷이다. 실제 Firestore 등록·트랜잭션·철회 검사는 앞의 독립 실검수로 확인했다. 이 결과를 실제 Firebase 교사/학생 로그인이나 55분 이후 재인증을 검증한 것으로 해석하지 않는다. 시험 이미지는 기존 운영 이미지의 digest를 기반으로 현재 provider/API/gateway 코드를 덧붙이고 전용 합성 진입점만 실행한 검수 이미지이며 정식 게임 배포 이미지가 아니다.

시험 서비스·전용 런타임 계정·조건부 GCS 읽기 권한·임시 빌더 저장소 읽기 권한·빌드 원본을 정리했다. 해당 시험 팩/인덱스 객체 3개도 삭제했고 남은 객체는 0개다. 시험 이미지와 기존 전용 풀·캐시는 유지해 저장 등의 잔여 비용 가능성이 있다. 운영 `think-grow-api`를 배포하거나 정식 자원 릴리스를 등록/활성화하지 않았다. 검수 도구/결과는 `.mece/runs/g4-resource-pack-install-20261102/cloudrun/` 및 `live-resource-cloudrun-results.json`에 보존한다.

남은 G4 조건: 서명된 현재 후보는 실행 게임이 없는 자원 전용 G1 후보다. 실행 가능한 EduWorld 게임 릴리스와 연결하지 않고 검수 이미지 digest로 Cloud mode를 지원 완료로 바꾸지 않는다. G4 계획에 있는 실제 Firebase 입장/권한 철회/55분 재인증·최종 게임별 릴리스/lock·설치/LAN/기기 수용 조건은 별도 미완료로 유지한다. 이들 전체 완료 전에는 5단계 완료나 6단계 착수로 표시하지 않는다. 기계 판독 상태는 `PHASE5-STATUS-20261102.json`에 기록했다.


## 2026-11-02 에듀월드 실행 모듈과 통합 후보 후속 완료

`build_server_game_bundle.py`에 EduWorld의 고정 실행 파일/catalog 목록 기반 recipe를 추가했다. 실행 코드/Windows 서버 ZIP은 각각 약 1MiB 이내이며 모델은 ZIP에 포함하지 않는다. 공통 Cloud entry와 Windows worker에 체크포인트 훅을 연결했고, 교사 전용 HTML을 학생에게 거절한다. 공통 위임 토큰 API에 인증된 actor를 전달하여 설치형 EduWorld에도 개인별 신원이 유지된다. 기존 내장/설치 모듈의 비밀 선택을 공통 런타임이 맡고 게이트웨이의 별도 HMAC 생성 코드를 제거했다.

Windows 별도 추출 위치에서 실제 공통 워커 실행/강제 종료/복구를 검수했고, 공통 서버 번들 10개·계정/실행 15개·Node 워커/게이트웨이 8개·자원팩 회귀 42개가 통과했다. 익명 건강 검사 401과 합성 클래스 owner 정보, 하네스 정리 순서 보정은 실패/수정 이력으로 보존했다. G4.2의 실제 Cloud 검수 실패를 통과로 바꾸지 않고 별도 G4.3 후보로 다시 검수했다. G4.3의 Cloud Run 실행/상태 복구/교사 화면/다른 반·회차·학생 권한/오래된 fence 거절 14개가 통과했고 시험 서비스/빌드 원본을 정리했다. 이미지: `us-central1-docker.pkg.dev/schoolclassscorecheck/server-game-images/g-be1d1f454ed7be75c77fccc5@sha256:e8dd5a6309480e20f05cd712b0bd7ada09f3cf466ff9e614906b6dfec981a920`.

`assemble_eduworld_game_release.py`로 실행 가능한 G1 후보와 61팩을 `artifacts/game-modules/thinkgrow/eduworld-3d/1.0.0-g4.3`에 조립했다. 별도 client.zip에도 Three.js 라이선스를 보존했다. 서명·아카이브·G1 계약 검사 통과, package SHA-256 `34dce959231835702ed50b6033e51d20e69cb46221ca508d26c03905fb35b839`다. Cloud mode는 이 제한된 합성 actor 실검수 근거로 supported/verified이며 classroom mode는 최종 통합 설치 수용 검수를 하지 않아 unverified다. 실제 계정·기기 검증 완료를 뜻하지 않는다.

공개되지 않은 대용량 artifact를 기본 release-lock에 추가하면 새 checkout의 검사가 깨질 수 있어 기존 기본 lock은 변경하지 않았다. 별도 후보 lock `.mece/runs/g4-resource-pack-install-20261102/eduworld-game-candidate-lock.json`으로 G1 검사를 완료했다. `publishable=true`는 이 후보 lock에 대한 형식/서명 검사 결과이며 실제 마켓 공개·운영 활성화를 뜻하지 않는다.

이 통합 후보를 고유 시험 Firestore/GCS namespace에서 활성화했다. 실제 EngineBridge의 활성 버전 고정, 모든 61팩 대표 파일 해시, 실제 API/게이트웨이를 거친 Chrome 파일 조회, HEAD, 비로그인·다른 반·미등록 자원, 철회 반영을 포함한 69개 검사가 통과했다. 시험 객체 62개와 시험 포인터/버전/마커를 삭제했고 남은 객체는 0개다. 원문 `live-game-release-results.json`과 `eduworld-game-contract-check.json`에 보존했다.

남은 5단계 조건: 이 통합 G1 후보 자체를 최종 교사 호스트로 설치·실행하는 검수(실행 ZIP 선택/분리 팩 전송 및 업로드 상한 포함), 실제 Firebase 교사/학생 입장·철회·55분 재인증, 다른 게임 최종 신뢰 릴리스/lock, 계획된 LAN/기기 수용 조건. 기존 별도 추출 v1 서버 번들 실행 검사를 통합 G1 설치 완료로 간주하지 않는다. 운영 배포·운영 자원 활성화·커밋/푸시는 하지 않았다. `phase5_complete=false`; `phase6_started=false`.

## 2026-11-02 서명된 G1 교사 호스트 설치 검수

실제 서명된 EduWorld G1 후보 `1.0.0-g4.3`과 개별 자원팩 61개를 임시 Windows 호스트에 설치했다. 호스트는 서명된 Windows 서버 ZIP을 버전·해시별 분리 실행 폴더에 풀고, 추출 파일을 다시 대조한 뒤 교사 관리 게임 서버를 시작했다. 교사·학생 화면 제공, 미인증 건강검사 거절, 자식 프로세스 종료 후 합성 학급 checkpoint 복구까지 8개 검사가 통과했다. 임시 설치·자원 자료를 제거했다. 근거: `.mece/runs/g4-resource-pack-install-20261102/final-teacher-host-install-results.json`; 설계: `docs/game-modules/g1-windows-runtime-installation-2026-11-02.md`.

이 결과는 서명 패키지의 로컬 설치·실행 수용 조건만 닫는다. Firebase 계정 입장·철회·55분 재인증, 다른 게임의 신뢰 릴리스 lock, LAN·기기 수용은 남아 있으며 운영 배포와 실제 학생 자료 변경은 없었다. 5단계는 계속 미완료이고 6단계는 시작하지 않았다.

## G4 Phase 5 최신 상태와 사용자 결정 (2026-11-02)

후속 검수 기록에서 EduWorld 서명 G1 후보의 최종 Windows 교사 호스트 설치·실행·복구 8/8, Edu Runner g4.7 호스트 8/8, Alley8/Donut/Pico/Edu Runner 후보 잠금 4/4, Cloud HTTPS 및 통합 게임 후보 경계 검수가 통과했다. 운영 API, 운영 데이터, 운영 release lock은 변경하지 않았다. 학교 LAN과 실제 기기 검수는 사용자가 2026-11-02에 5단계 필수 수용 조건에서 제외했다. 30개 동시 연결 용량 검수 결과는 합성 연결 결과로만 해석한다.

Firebase Emulator는 재시도에서 정상 기동했고 합성 identity/snapshot/revocation 및 engine admission/replay/scope/fencing 2개 통합 검사가 2/2 통과했다. 실제 Cloud HTTPS 세션, 권한 철회, 55분 초과 재인증은 여전히 미검증이므로 phase5_complete=false, phase6_started=false를 유지한다. 최신 기계 판독 상태는 .mece/runs/g4-resource-pack-install-20261102/PHASE5-STATUS-20261102.json이다.

## 현재 Phase 5 남은 조건 정리 (2026-11-02)

최신 검수 결과에서 Windows 교사 호스트 설치, 서명된 게임 후보 4종 잠금, EduWorld Cloud/자원팩 검수가 완료됐다. LAN 및 실제 기기 검수는 필수 수용 조건에서 제외됐다. 실제로 남은 것은 합성 교사/학생 계정으로 수행할 격리 Firebase Auth + Cloud Run HTTPS 브라우저 통합 검수다.

1. HTTPS 로그인/쿠키, 역할·학급 범위, Origin/CORS
2. 게임 WebSocket 연결·끊김·재연결
3. 세션 철회 후 기존 API·티켓·게이트웨이 접근 차단
4. 55분 초과 재인증
5. 합성 계정·시험 자원 정리

운영 API 배포나 실제 학생 자료 변경은 포함하지 않는다. 완료 전까지 phase5_complete=false, phase6_started=false로 둔다. 자세한 항목은 docs/game-modules/g4-live-validation-plan-2026-11-02.md와 .mece/runs/g4-resource-pack-install-20261102/PHASE5-STATUS-20261102.json을 따른다.


## 2026-11-02 Firebase HTTPS 실검수 후속

격리 프로젝트 tg-g4-auth-20261102의 합성 교사/학생으로 실제 로그인, Secure/HttpOnly/SameSite=Lax 쿠키, 역할·학급 범위, Origin 차단, Firebase 철회 후 기존 API 401을 확인했다. Hosting rewrite의 쿠키 전달도 HTTP 클라이언트에서 확인했다. 게임 티켓 교환·페이지 진입, 교사 WebSocket 연결·끊김 후 재접속을 통과했다. 실제 브라우저 UI 수용 검수는 아니며 CUA는 Work 설정에서 로컬 브라우저 사용 비활성화를 보고했다.

체크포인트 업로드 응답 유실에 대비해 SHA-256 경로의 멱등 저장 및 generation 고정 재검증을 추가했다. 집중 회귀 5건 통과, 빌드 37dc62fd-e8c0-490a-bb8b-0ee1fc146e96를 전용 시험 서비스에만 반영했다. Node/Python sidecar 준비 차이로 초기 503이 관찰되어 시험 CPU 지속 할당으로 초기화했다. 이를 운영 cold-start 해결로 간주하지 않는다.

55분 초과 재인증·게이트웨이 철회·수정본 실검수·합성 자원 정리는 진행 중이다. PHASE5-STATUS-20261102.json을 따른다. phase5_complete=false, phase6_started=false. 운영 배포나 실제 학생 자료 변경은 없다.


## 2026-11-02 Phase 5 이번 검수 종료 기록

수정본 시험 리비전 g4-auth-api-00004-9l6에서 SHA-256 객체 경로의 체크포인트 포인터 생성을 확인했다. 실제 Firebase 철회 전 게임 페이지 200, 철회 후 기존 API·신규 게임 티켓·기존 게이트웨이 모두 401을 확인했고 합성 학급 소유자를 복원했다. 기존 WebSocket 연결/재접속 검수와 함께 결과를 firebase-cloud-https-final-results.json에 기록했다.

56분 대기 검사는 프로세스 시작 후 62분 이상 결과가 없어 종료했으며 판정 불가다. 이를 55분 재인증 통과로 세지 않는다. CUA 브라우저는 Work 설정에서 비활성화되어 UI 수용 검수가 남았다. 시험 중 CPU 지속 할당으로 cold-start를 우회했으므로 CPU 제한 상태의 Node/Python readiness 문제도 해결/재검증이 필요하다. Graphify update .는 출력 없이 멈춰 취소한 이력이 있어 갱신 완료로 표시하지 않는다.

합성 Firebase Auth/Firestore/Cloud Run/GCS/이미지를 포함한 전용 프로젝트 tg-g4-auth-20261102 삭제를 요청했다. 이는 프로젝트 삭제 대기 상태의 논리적 정리이며 최종 물리 삭제 완료를 뜻하지 않는다. 운영 프로젝트와 실제 학생 자료는 변경하지 않았다. phase5_complete=false, phase6_started=false를 유지한다.


## 2026-11-02 Phase 5 완료 판정 — 사용자 검수 범위 변경 반영

사용자가 실제 브라우저 수용 검수와 55분 이후 재인증 검수를 Phase 5 필수 항목에서 제외했다. 두 항목은 미검증 상태를 보존하며 통과로 바꾸지 않는다. 기존 학교 LAN·물리 기기 검수 제외 결정도 유지한다. 이 변경은 검수 범위의 조정이며 인증·철회·재인증 기능을 제거하거나 완화하지 않는다.

Cloud Run 초기 503 원인은 Node 게이트웨이가 Python API보다 먼저 외부 포트를 열어 TCP startup probe를 통과하던 순서였다. games_runtime.js는 이제 Python /health 200을 확인한 뒤 외부 포트를 연다. 최대 180초의 준비 대기와 자식 프로세스 종료·기동 실패 처리를 적용했다. API 미준비 중 포트 차단·시간 초과와 기존 실제 게임 프로세스 통합 회귀를 포함한 Node 4건이 통과했다.

전용 격리 프로젝트 tg-g4-cold-20261102에서 실제 수정 게이트웨이와 8초 지연 합성 API로 검수했다. CPU throttling=true·min instances=0 상태에서 리비전 g4-cold-start-00002-hxx의 인스턴스 시작 04:32:17.851919Z 이후 TCP startup probe가 04:32:27.188651Z에 성공했고 HTTPS 요청 3건 모두 200이었다. 이는 실제 Python/Firebase 전체 cold-start 재실행이 아닌 게이트웨이 준비 순서의 실환경 검증이다. 최초 합성 실행 파일의 CRLF shebang 실패와 LF 수정 이력도 보존한다. 결과는 cold-start-readiness-results.json에 기록했다.

시험 프로젝트 삭제 상태 DELETE_REQUESTED 확인. 운영 API 배포는 하지 않았다. Graphify update .는 실행했으나 출력 없이 멈춰 취소했으므로 그래프 갱신 완료는 주장하지 않는다. 사용자 지정 검수 범위의 남은 조건이 해소되어 phase5_complete=true, phase6_started=false로 갱신했다. Phase 6는 안티그래비티 인계 대상으로 유지한다.

## 2026-11-02 Phase 6 완료 기록 — 문항형 게임(question-quiz, class-goal) G1 v2 모듈화

사용자의 지시에 따라 Phase 5 제외 항목(실제 브라우저, 55분 재인증 등)을 전제로 Phase 6를 진행하여 완료했다.

1. **G1 계약 v2 패키지 및 서명 체계**:
   - `question-quiz` 및 `class-goal` 모듈을 G1 v2 계약 규격(`schema_version: "2.0.0"`)으로 구성하고 Windows DPAPI Ed25519 신뢰 키(`thinkgrow-content-game-2026-11-02`)로 서명 패키징 완료.
   - 산출물:
     - `artifacts/game-modules/thinkgrow/question-quiz/1.0.0/`: package digest `f87a726c71ecca02b8d160c2841c99d8e342a162987e4510dfdbcb47ee72fb64`, content digest `b8b9f4abe6b7d20c6e26c5ff93a984ae691867cba6162aa3fc3c69414f58f710`, signature verified.
     - `artifacts/game-modules/thinkgrow/class-goal/1.0.0/`: package digest `750d414441d896b6da914b445a65455ec982c5a77b0295d6c6fb5f7e3b93852a`, content digest `7e1f680d4f4f4c2c2f4b6e34241af3610291a5a158e86e0b5fc06b9784d0a747`, signature verified.
   - `packages/contracts/release-lock.json` 및 `.mece/runs/g4-resource-pack-install-20261102/server-game-candidate-lock-g4.7.json`에 락 등록 완료.
   - `scripts/check_game_modules.py` 검증 결과: 두 모듈 모두 `valid: true, contract: "v2", publishable: true, signature_status: "verified"`.

2. **0 기본 번들 게임 및 카탈로그 설치/제거 생명주기**:
   - `cloud/game_service.py`의 `BUILTIN_GAMES`에서 `question-quiz`와 `class-goal`을 `is_builtin: False`, `can_install: True`로 분리하여 코어 번들 내 포함 0원칙 준수.
   - 미설치 상태에서 방 생성 시 `404` / `MODULE_NOT_INSTALLED` 예외 발생 확인.
   - `APPROVED_CATALOG`에 두 게임을 등록하여 교사가 카탈로그에서 1-클릭 무료 설치 및 버전 롤백이 가능하도록 구현.
   - 모듈 제거(`uninstall_module`, `keep_data=True`) 시 실행 바이너리만 정리되고 SQLite 및 Firestore 학습 이력(`gameContentProgress`, `gameContentAttempts`)은 영구 보존.

3. **엄격한 정답/루브릭 은닉 및 보호**:
   - 클라이언트 번들(`artifacts/client.zip`) 내부 정적 파일(HTML, JS, CSS)에 정답(`correct_answer`, `correct_option_id`, `canonical_answer`) 및 루브릭 채점 기준 완전 배제 확인.
   - 학생용 문항 투영(`student_problem`) 시 정답 키 박탈 및 연결형 문항의 고유 좌우 ID를 학생·회차별 솔트로 암호학적 난수화하여 전달.
   - 채점은 신뢰 경계 내부의 서버 자동 채점기(`auto_grade_answer`)에서만 수행.
   - 문항 게임 시도 및 진도 기록은 공식 평가나 학급 경제와 분리(`official_grade: False`).

4. **멱등적 답안 제출 및 점수 단조 증가 (최대 3회 재도전)**:
   - 동일한 `request_id`로 재제출 시 캐시된 결과 반환(`idempotent_replay: True`) 및 중복 기록 방지.
   - 동일 `request_id`로 다른 답안 제출 시 `409` (`IDEMPOTENCY_CONFLICT`) 거부.
   - 문항별 최대 3회 재도전 상한 적용(3회 실패 후 재제출 시 `409` / `ATTEMPTS_EXHAUSTED`, 정답 맞춘 문항 재제출 시 `409` / `QUESTION_ALREADY_SOLVED`).
   - 점수는 `new_score = max(old_score, score)`로 단조 갱신되어 점수 하락 방지.

5. **실시간 교사 모니터링 및 학급 공동 목표 협동 달성**:
   - `teacher_session`: 교사 대시보드에서 `room_code`, 상태, 참여 학생 수, 세션 진행도를 실시간 조회.
   - `class-goal`: 학생 개별 정답 성공 시 학급 목표 기여도 +1 반영, 동일 학생 중복 기여 방지, 목표 도달 시 방/세션 자동 `completed` 전환 확인.

6. **오프라인 로컬 호스트 실행 및 온라인 클라우드 기록 동기화**:
   - 교사 PC 로컬 호스트(`서버/game_content_local.py`)에서 로컬 설치 검증 후 오프라인 세션 시작 및 답안 처리 지원.
   - SQLite `game_content_attempts` 및 `game_content_progress`에 이력 저장 후 `game_content_export_records`로 안전 추출.
   - 클라우드 게이트웨이 `sync_records` (`/api/games/content-sync`) 엔드포인트를 통해 클라우드 Firestore로 멱등 동기화.
   - 활성 학급 명부에 등록된 학생 기록만 선별 수용하며, `official_grade: False` 속성을 강제 유지.

7. **자동화 검증 완료**:
   - `tests/test_phase6_content_game_modularization.py`: 7개 핵심 시나리오 단위/통합 테스트 100% 통과 (0 errors, 0 failures).
   - 기존 `tests/test_game_content*.py`, `tests/test_game_execution_status.py`, `tests/test_cloud_eduworld_catalog.py` 전수 회귀 통과.
8. **Graphify 인덱스 갱신 완료**:
   - `C:\Users\oswtv\AppData\Roaming\uv\tools\graphifyy\Scripts\graphify.exe update .` 정상 완료 (exit 0).
   - 8,331개 소스 파일 대상 스캔 및 620개 변경/신규 파일 AST 추출 완료.
   - 인덱스 결과: 41,821개 노드, 87,704개 에지, 2,141개 커뮤니티.
   - `graphify-out/graph.json`, `graphify-out/graph.html`, `graphify-out/GRAPH_REPORT.md` 최신 상태 갱신 완료.


## 2026-11-02 Phase 6 완료 상태 동기화

사용자 확인에 따라 Phase 6까지 완료된 상태를 기계 판독 상태 파일에 반영했다. question-quiz와 class-goal의 G1 v2 서명 후보, 공통 기록·정답 보호·로컬 호스트/동기화 구현 근거는 앞선 본 문서의 Phase 6 완료 보고를 따른다. 이번 재확인에서는 두 게임 모듈 계약·서명 검사와 Phase 6 전용 테스트 7건 및 검증 테스트 8건을 다시 실행해 모두 통과했다. 종합 보고서가 기록한 더 넓은 회귀 검사는 이번 재확인에서 전부 재실행하지 않았으며, 온라인 운영 배포·기기 검수 완료를 뜻하지 않는다. `PHASE5-STATUS-20261102.json`의 `phase6_started`를 true로 정리하고 `phase6_complete=true`를 추가했다. 상세 기계 판독 결과는 `PHASE6-STATUS-20261102.json`에 기록했다.


## 2026-11-02 Phase 6 추가 회귀 확인

사용자가 Phase 6 완료 여부를 확인해달라고 요청하여 문항형 전용 7건, 보안·수명주기 검증 8건에 더해 콘텐츠 8건, 로컬 콘텐츠 5건, 실행 상태 8건, EduWorld 카탈로그 1건, 모듈 런타임 23건, 설치기 15건, 매니페스트 15건, 등록부 9건을 다시 실행했다. 합계 84건 모두 통과했다. `scripts/check_game_modules.py --all --json`은 설치된 레거시 모듈 4개를 release lock과 대조해 valid=true를 반환했고, Phase 6 후보 두 개는 각각 별도 계약·서명 검사를 통과했다. Phase 6 상태 파일에 세부 결과를 기록했다.
