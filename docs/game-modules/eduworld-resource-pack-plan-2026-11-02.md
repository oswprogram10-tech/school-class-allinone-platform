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


## 2026-11-02 온라인 Cloud Run 연결 구현

온라인 경로에 필요한 클라우드 저장·릴리스 등록·게임 자산 응답을 연결했다.

- `cloud/resource_pack_release.py`는 로컬 G1 v2 릴리스의 스키마·각 ZIP·전체 payload digest·기존 프로젝트 Ed25519 서명을 확인한 뒤에만 업로드한다. 활성화는 `modes.cloud`가 `supported/verified`인 릴리스에만 허용한다. 자원 ZIP은 SHA-256 주소와 Cloud Storage generation으로 고정한다. 각 버전의 전체 파일 맵은 GCS index로 보관하고 Firestore에는 활성 포인터와 index generation/hash만 기록해 1MiB 문서 한도를 넘지 않는다. 같은 버전의 다른 바이트 덮어쓰기는 거절하며, 이전 버전 재활성화는 명시적 rollback 인자 없이는 거절한다. 기존 팩과 릴리스는 삭제하지 않는다.
- `cloud/resource_pack_service.py`, `cloud/engine_bridge.py`, `cloud/api_server.py`, `cloud/games_runtime.js`는 EduWorld 에셋 요청을 온라인 API로 연결한다. 발급된 교사·학생 세션에는 현재 자원 릴리스 버전을 고정한다. 파일을 제공할 때마다 기존 `EngineBridge.authorize`가 계정·학급·실행 회차를 재검사하고, 취소된 릴리스·미등록 경로·손상된 자료는 거절한다. Node 게임 프로세스에 GCS 권한은 주지 않는다. 필요한 파일 하나를 generation 고정 ZIP의 range read로 취득하고 파일 SHA를 확인한다.
- Cloud Run 컨테이너에 기존 자원팩 검증기를 포함했다. `scripts/publish_cloud_resource_packs.py`는 기본적으로 로컬 검증만 하며, `--register`가 있어야 GCS/Firestore를 변경하고 `--activate`가 있어야 온라인 활성 릴리스를 바꾼다.
- 61개 팩의 현재 생성물을 G1 v2 형식으로 검사해 unsigned 후보 `artifacts/eduworld-resource-packs/v1.0.0/manifest.json`을 준비했다. 현재 11,866개 파일의 아카이브·목록·해시·상한 검사는 통과했다. 후보에는 실행 게임이 아니라 자원만 든 부트스트랩 ZIP이 표시되어 있고 실행 모드는 미검증 상태다.

자동 합성 검사: 자원 ZIP 저장 4개, 서명 릴리스/권한 제공 5개, Node 게임 게이트웨이 2개 통과. 실제 Firestore·GCS·Cloud Run·브라우저 네트워크 차단 검사는 실행하지 않았다. 현재 G1 후보에는 신뢰된 `package.sig`가 없고 클라우드에도 등록되지 않았다. 따라서 실제 에듀월드 자원은 온라인에서 계속 fail-closed 상태이며 G4/5단계 완료나 최종 릴리스로 판정하지 않는다. 운영 배포·새 신뢰키 추가·서명키 열람·커밋을 하지 않았다. 기존 프로젝트의 승인된 서명자가 후보에 서명하고, 테스트/운영 대상으로 명시해 등록·활성화하고, 실제 브라우저 검수를 통과해야 다음 단계로 넘길 수 있다.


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


## 2026-11-02 서명된 G1 설치·실행 후속 검수

위에 기록한 최종 교사 호스트 설치·실행 조건은 2026-11-02에 별도로 충족했다. 실제 서명 EduWorld G1 후보와 61개 개별 자원팩을 임시 Windows 호스트에 설치하고, 분리된 실행 폴더에서 정상 기동·교사 및 학생 화면·401 미인증 차단·자식 종료 후 checkpoint 복구를 확인했다. 총 8개 검사가 통과했고 임시 설치·자원 자료는 제거했다. 상세 경계, 용량, 원문 결과는 `g1-windows-runtime-installation-2026-11-02.md`와 `.mece/runs/g4-resource-pack-install-20261102/final-teacher-host-install-results.json`에 기록했다.

이 후속 검수는 합성 신원만 썼으며 실제 Firebase 인증·55분 재인증·학교 LAN/기기·다른 게임 최종 릴리스 조건을 대신하지 않는다. 따라서 5단계는 계속 미완료이고 6단계는 시작하지 않았다.
