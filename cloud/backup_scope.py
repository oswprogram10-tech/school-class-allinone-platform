"""Declarative backup scope: which collections/objects belong to one teacher.

The scope is data, not code, so that a manifest can record exactly what was
intended to be captured and a reviewer can diff it against the live schema.
Every collection the cloud service currently reads or writes is classified
below; :func:`validate_coverage` fails if a collection is added to
:data:`KNOWN_COLLECTIONS` without a rule (the "omission check").

Ownership model (derived from the phase 3-7 services, see OPENCORE_RESULT.md):
- a teacher owns ``classes`` where ``owner_id`` is the teacher's app user id;
- assignment/answer/media/observation chains hang off an owned class;
- ``problems``, drafts, templates, curriculum releases, AI proposals, and audit
  entries are keyed directly by the teacher id;
- identity documents are keyed by the teacher's Auth uid or e-mail hash.

Co-taught classes are intentionally *not* expanded into a second teacher's
backup: only the grant relation itself is copied so a backup cannot silently
contain another owner's student work. Installed game-module registry, rollback
documents, and published game-share snapshots belong to their explicit owner_id.
Unattributed legacy module/share documents require operator review and are excluded;
ownership is never inferred. The shared BUILTIN_GAMES catalog lives in trusted
application code, not Firestore. The shared curriculum ``standards`` catalog is also
excluded. The administrator-owned ``schools`` directory,
``schoolMemberships``, and ``schoolAdminMemberships`` are authoritative shared
registries, not teacher-owned backup data; restoring them from an individual
teacher backup could recreate a school, silently reinstate/reassign a teacher,
or revive a revoked school-administrator role. School-administrator membership
is the source of truth for school-wide access, so it is never captured in a
teacher backup nor recreated by restore.
"""
import ast
from pathlib import Path
import re

# Link kinds understood by cloud.backup_service.
DOC_OWNER = "doc_owner"          # document id == teacher app user id
DOC_UID = "doc_uid"              # document id == an Auth uid (teacher or student)
DOC_TEACHER_UID = "doc_teacher_uid"  # document id == the teacher's Auth uid only
DOC_EMAIL = "doc_email"          # document id == sha256(casefolded e-mail)
DOC_CLASS = "doc_class"          # document id == an owned class id
DOC_STUDENT = "doc_student"      # document id == a student id in an owned class
WHERE_TEACHER = "where_teacher"  # where(field == teacher app user id)
WHERE_CLASS = "where_class"      # where(field in owned class ids)
WHERE_ASSIGNMENT = "where_assignment"  # where(field in owned assignment ids)
WHERE_VERSION = "where_version"  # where(field in owned answer-version ids)
WHERE_MEDIA = "where_media"      # where(field in owned media ids)
WHERE_STUDENT = "where_student"  # where(field in owned student ids)
WHERE_ACTIVITY = "where_activity"  # where(field in owned inquiry-activity ids)
WHERE_GROUP = "where_group"      # where(field in owned inquiry-group ids)
WHERE_VIDEO_ACTIVITY = "where_video_activity"  # where(field in owned video-activity ids)
WHERE_ATTACHMENT = "where_attachment"  # where(field in owned attachment ids)
WHERE_TEMPLATE = "where_template"  # where(field in owned lesson-template ids)


class ScopeError(ValueError):
    def __init__(self, message, code="SCOPE_INVALID"):
        super().__init__(message)
        self.code = code


class CollectionRule:
    __slots__ = ("collection", "links", "privacy", "runtime", "storage", "note")

    def __init__(self, collection, links, privacy="normal", runtime=False, storage=False, note=""):
        self.collection = collection
        self.links = tuple(links)
        self.privacy = privacy
        self.runtime = runtime
        self.storage = storage
        self.note = note

    def __repr__(self):  # pragma: no cover - debugging aid
        return f"CollectionRule({self.collection!r}, links={self.links!r})"


# --- Included, teacher-owned document collections -------------------------

COLLECTION_RULES = (
    # Identity anchors (documents keyed by Auth uid / e-mail hash).
    CollectionRule("teachers", ((DOC_OWNER, None),), privacy="identity"),
    CollectionRule("uidMappings", ((DOC_UID, None),), privacy="identity"),
    CollectionRule("teacherEmails", ((DOC_EMAIL, None),), privacy="identity"),
    CollectionRule("teacherRecovery", ((DOC_TEACHER_UID, None),), privacy="auth_hash",
                   note="salt+hash+revision only; the recovery code itself is never stored"),
    CollectionRule("teacherSetups", ((DOC_OWNER, None),)),
    CollectionRule("teacherPolicies", ((DOC_OWNER, None),)),
    CollectionRule("teacherGameLibrary", ((DOC_OWNER, None),),
                   note="built-in games the teacher added to the game console; ids only"),
    CollectionRule("teacherAIAccounts", ((DOC_OWNER, None),), privacy="encrypted_secret",
                   note="AES-GCM ciphertext+nonce and owner AAD only; the master key stays in Secret Manager"),
    # Owner-keyed work products.
    CollectionRule("problems", ((WHERE_TEACHER, "author_id"),)),
    CollectionRule("problemShares", ((WHERE_TEACHER, "owner_id"),),
                   note="teacher-authored shared problem snapshots; withdrawn records are retained for owner backup and auditability"),
    CollectionRule("attachments", ((WHERE_TEACHER, "owner_id"),), storage=True,
                   note="also copies the attachments/{id} object bytes"),
    CollectionRule("aiProposals", ((WHERE_TEACHER, "owner_id"),)),
    CollectionRule("aiAuthoringJobs", ((WHERE_TEACHER, "owner_id"),),
                   note="owner-scoped drafts; class-linked jobs follow the explicitly approved class retention preview, dual-approval deletion, and pre-deletion locked backup; unlinked drafts remain teacher-managed; no automatic deletion"),
    CollectionRule("aiRequestMetrics", ((WHERE_TEACHER, "actor_id"),)),
    CollectionRule("teacherDrafts", ((WHERE_TEACHER, "owner_id"),)),
    CollectionRule("teacherLibraries", ((WHERE_TEACHER, "owner_id"),)),
    CollectionRule("localEvidenceRecords", ((WHERE_TEACHER, "author_id"),)),
    CollectionRule("curriculumReleases", ((WHERE_TEACHER, "owner_id"),)),
    CollectionRule("curriculumStandards", ((WHERE_TEACHER, "owner_id"),)),
    CollectionRule("observations", ((WHERE_TEACHER, "teacher_id"),)),
    CollectionRule("auditLogs", ((WHERE_TEACHER, "actor_id"),), privacy="audit"),
    CollectionRule("migrationImports", ((WHERE_TEACHER, "owner_id"),), privacy="audit",
                   note="migration receipt and idempotency ledger; no source identity map retained after completion"),
    CollectionRule("migrationRecords", ((WHERE_TEACHER, "owner_id"),), privacy="student_work",
                   note="teacher-private, imported historical student/extension records; never activated by restore"),
    CollectionRule("migrationV3Jobs", ((WHERE_TEACHER, "owner_id"),), privacy="student_work", runtime=True,
                   note="teacher-owned direct-migration job ledger with source/target class and student map; "
                        "imported results also live in the authoritative collections; the job document is kept so a "
                        "restored assignment stays reviewable, but an in-progress upload is never resumed by restore "
                        "and its nested items/chunks/mappings staging is excluded"),
    CollectionRule("gameModules", ((WHERE_TEACHER, "owner_id"),), storage=True,
                   note="owner-scoped install metadata (install_id/source_module_id split) plus verified immutable package ZIP containing every serving file"),
    CollectionRule("gameModuleBackups", ((WHERE_TEACHER, "owner_id"),), storage=True,
                   note="owner-scoped rollback metadata and install/source identity plus verified immutable package ZIP; legacy rows fall back to document id; never infer ownership"),
    CollectionRule("gameShares", ((WHERE_TEACHER, "owner_id"),), storage=True,
                   note="publisher-owned immutable shared-game snapshot and verified package ZIP; withdrawn records stay in the owner's backup"),
    CollectionRule("gameShareReports", ((WHERE_TEACHER, "owner_id"),), privacy="audit",
                   note="teacher-submitted reports and reviewer decisions; each reporting teacher owns their report record"),
    CollectionRule("problemShareReports", ((WHERE_TEACHER, "owner_id"),), privacy="audit",
                   note="teacher-submitted marketplace question reports and reviewer decisions"),
    CollectionRule("teacherCollections", ((WHERE_TEACHER, "owner_id"),),
                   note="teacher-private named marketplace collections; never published or shown in search"),
    CollectionRule("teacherCollectionItems", ((WHERE_TEACHER, "owner_id"),),
                   note="owner-scoped references and display snapshots; source access is revalidated on every read, copy or assignment"),
    CollectionRule("marketplaceCopyJobs", ((WHERE_TEACHER, "owner_id"),), privacy="audit",
                   note="copy-and-assign idempotency ledger and partial progress; no student data or package bytes"),
    CollectionRule("serverGameShareReports", ((WHERE_TEACHER, "owner_id"),), privacy="audit",
                   note="teacher-submitted server-game source reports and reviewer decisions"),
    CollectionRule("gameContentShares", ((WHERE_TEACHER, "owner_id"),), storage=True,
                   note="publisher-owned immutable game content snapshot (GAME-S1) and its verified JSON body "
                        "game-content-shares/<id>/<sha256>.json; withdrawn and hidden records stay in the owner's backup"),
    CollectionRule("gameContentShareReports", ((WHERE_TEACHER, "owner_id"),), privacy="audit",
                   note="teacher-submitted game content reports and reviewer decisions; each reporting teacher owns their report"),
    CollectionRule("gameSubmissions", ((WHERE_TEACHER, "owner_id"),), storage=True,
                   note="teacher-owned original package submission, review metadata, and immutable ZIP; review state changes never delete the original"),
    CollectionRule("serverGameSubmissions", ((WHERE_TEACHER, "owner_id"),), storage=True, runtime=True,
                   note="teacher-owned server game submission, review/build metadata, and quarantined ZIP"),
    CollectionRule("classMaterials", ((WHERE_TEACHER, "owner_id"),),
                   note="teacher-owned class materials metadata; file bytes are in Cloud Storage and excluded from database snapshot"),
    # Classes owned by the teacher and everything keyed to them.
    CollectionRule("classes", ((DOC_CLASS, None),)),
    CollectionRule("classMemberships", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("classTeacherGrants", ((WHERE_CLASS, "class_id"), (WHERE_TEACHER, "teacher_id")),
                   note="owner-side grants plus grants where the teacher is the co-teacher"),
    CollectionRule("assignments", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("assignmentBundles", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("assignmentExceptions", ((WHERE_ASSIGNMENT, "assignment_id"),)),
    CollectionRule("answers", ((WHERE_ASSIGNMENT, "assignment_id"),)),
    CollectionRule("answerVersions", ((WHERE_ASSIGNMENT, "assignment_id"),)),
    CollectionRule("answerRevisions", ((WHERE_ASSIGNMENT, "assignment_id"),)),
    CollectionRule("answerMedia", ((WHERE_ASSIGNMENT, "assignment_id"),), storage=True,
                   note="also copies the media/{id} object bytes"),
    CollectionRule("answerTranscripts", ((WHERE_ASSIGNMENT, "assignment_id"),)),
    CollectionRule("selfReflections", ((WHERE_ASSIGNMENT, "assignment_id"),)),
    CollectionRule("helpRequests", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="copies the whole request document: student id/name, class and activity "
                        "context, status, handler/timestamps and status history; never reflection "
                        "notes or answer text"),
    CollectionRule("gradingResults", ((WHERE_VERSION, "answer_version_id"),)),
    CollectionRule("answerVersionMedia", ((WHERE_VERSION, "version_id"),)),
    CollectionRule("aiVirtualDeliberations", ((WHERE_VERSION, "version_id"),)),
    CollectionRule("teacherVoiceFeedbacks", ((WHERE_MEDIA, "media_id"),)),
    CollectionRule("students", ((DOC_STUDENT, None),), privacy="student_identity",
                   note="salted code hash, never a plaintext code"),
    CollectionRule("studentLogins", ((WHERE_STUDENT, "student_id"),), privacy="identity"),
    CollectionRule("studentProcessingPermissions", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("guardianInvites", ((WHERE_CLASS, "class_id"),), privacy="identity", runtime=True,
                   note="single-use email-bound invitation digests; archived in backups but never auto-restored as access capabilities"),
    CollectionRule("guardianLinks", ((WHERE_CLASS, "class_id"),), privacy="identity", runtime=True,
                   note="guardian-to-child relationship approvals; archived for the teacher but never auto-restored or reactivated"),
    CollectionRule("guardianReports", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="teacher-authored summaries and selected record IDs; archived but excluded from active restore; parent access is revalidated live and records follow approved class retention"),
    CollectionRule("guardianMessages", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="plain teacher/guardian messages tied to one approved link revision; archived but excluded from active restore; no attachments or delivery metadata"),
    CollectionRule("guardianTranslationDrafts", ((WHERE_CLASS, "class_id"),), privacy="student_work", runtime=True,
                   note="short-lived AI translation drafts with a TTL; archived only if present, never restored or reactivated"),
    CollectionRule("guardianNotices", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="published notice head and current version pointer; archived but excluded from active restore"),
    CollectionRule("guardianNoticeVersions", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="immutable notice version snapshots and target link revisions; prior versions never count as current replies"),
    CollectionRule("guardianNoticeReads", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="explicit read receipts separate from consent; current link revision required; never restored"),
    CollectionRule("guardianNoticeReplies", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="structured 확인/동의/미동의 replies per notice version; read alone is not consent; never restored"),
    CollectionRule("attendanceRecords", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="teacher-entered internal attendance reference; one document per class/date/student; never an official record and excluded from active restore"),
    CollectionRule("attendanceChanges", ((WHERE_CLASS, "class_id"),), privacy="audit",
                   note="minimal previous/new status, changer and time only; no reasons or evidence; excluded from active restore"),
    CollectionRule("guardianAbsenceNotices", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="guardian-submitted absence/late/early-leave notices; archived but excluded from active restore; attendance is changed only by the teacher's apply step"),
    CollectionRule("wellbeingCheckins", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="fixed emotion choice and optional 200-character memo; homeroom owner and explicit support grant only; no diagnosis or score; archived but never auto-restored; eligible for deletion 30 days after semester end and purged on the next wellbeing request, or immediately by the owner"),
    CollectionRule("wellbeingCases", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="teacher-authored support status, action and next step; no diagnosis or risk score; archived but never auto-restored; eligible after the same 30-day semester retention and purged on the next wellbeing request, or immediately by the owner"),
    CollectionRule("classWellbeingGrants", ((WHERE_CLASS, "class_id"),), privacy="identity", runtime=True,
                   note="class-owner-managed support staff grants separate from classTeacherGrants; archived but never auto-restored or reactivated"),
    CollectionRule("wellbeingSettings", ((DOC_CLASS, None),),
                   note="teacher-recorded semester end and the derived 30-day retention end date; purged on the next wellbeing request after expiry; no student content; copied but not auto-activated"),
    CollectionRule("guardianWellbeingSummaries", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="teacher-authored guardian wellbeing summaries only; no raw check-ins or case notes; live link revision required; archived but never auto-restored; eligible after the same 30-day semester retention and purged on the next wellbeing request, or immediately by the owner"),
    CollectionRule("studentPortfolios", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("schoolRecordDrafts", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("lessons", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("classroomDiagnosticClassState", ((WHERE_CLASS, "class_id"),), runtime=True,
                   note="class-scoped current-session pointer captured with its matching session"),
    CollectionRule("classroomDiagnosticSessions", ((WHERE_CLASS, "class_id"),), runtime=True,
                   note="class-scoped formative diagnosis session metadata and live cursor"),
    CollectionRule("classroomDiagnosticEvents", ((WHERE_CLASS, "class_id"),), privacy="student_work", runtime=True,
                   note="class-scoped subject changes, submission notices and targeted teacher feedback; event payloads exclude answer text"),
    CollectionRule("classroomDiagnosticSubmissions", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="latest student formative response per student/session; teacher-visible, not an official grade"),
    CollectionRule("polls", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("pollVoterHashes", ((WHERE_CLASS, "class_id"),), privacy="pseudonymous",
                   note="one-way SHA-256 device tokens only; no identities"),
    CollectionRule("pollRetentionPolicies", ((DOC_CLASS, None),)),
    CollectionRule("retentionPolicies", ((DOC_CLASS, None),)),
    CollectionRule("retentionDeletionLogs", ((WHERE_CLASS, "class_id"),)),
    # Live session state; copied for completeness but never auto-activated on restore.
    CollectionRule("gameScopes", ((WHERE_CLASS, "class_id"),), runtime=True),
    CollectionRule("gameRooms", ((WHERE_CLASS, "class_id"),), runtime=True),
    CollectionRule("serverGameSessions", ((WHERE_CLASS, "class_id"),), privacy="student_work", runtime=True,
                   note="one-use game launch tickets and scoped gateway sessions; never reactivated on restore"),
    CollectionRule("engineStates", ((WHERE_CLASS, "class_id"),), runtime=True, storage=True,
                   note="checkpoint document plus its exact private Storage object generation and SHA-256"),
    CollectionRule("serverGameStates", ((WHERE_CLASS, "class_id"),), privacy="student_work", runtime=True, storage=True,
                   note="server game state pointer (install + class) with its private Storage object generation and SHA-256; "
                        "game state may hold student names and work"),
    CollectionRule("studentOfflineKeys", ((DOC_STUDENT, None),), privacy="encrypted_secret"),
    CollectionRule("privacyRequests", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("commonFeedbackReceipts", ((WHERE_TEACHER, "owner_id"),)),
    CollectionRule("scaffoldUsageLogs", ((WHERE_ASSIGNMENT, "assignment_id"),)),
    CollectionRule("lessonTemplates", ((WHERE_TEACHER, "created_by"),)),
    CollectionRule("lessonTemplateEditors", ((WHERE_TEMPLATE, "template_id"),),
                   note="editor grants on owner-created lesson materials; sharing stays owner-only"),
    CollectionRule("lessonTemplateRevisions", ((WHERE_TEMPLATE, "template_id"),),
                   note="immutable revision snapshots of owner-created lesson materials"),
    CollectionRule("lessonFlowRuns", ((WHERE_TEACHER, "teacher_id"),),
                   note="teacher-owned run ledger with source reference IDs only; no student work"),
    CollectionRule("anonymousDisplaySessions", ((WHERE_TEACHER, "teacher_id"),), privacy="student_work",
                   note="expiring anonymous answer snapshots; token hash only, no student IDs, names, scores, or feedback"),
    CollectionRule("videoActivities", ((WHERE_TEACHER, "owner_id"),),
                   note="teacher-supplied video link and timestamp prompts; no video bytes are copied"),
    CollectionRule("videoResponses", ((WHERE_VIDEO_ACTIVITY, "activity_id"),), privacy="student_work",
                   note="student answers with self-reported video position; never used as watch-time or comprehension evidence"),
    CollectionRule("worksheetAnnotations", ((WHERE_ATTACHMENT, "attachment_id"),), privacy="student_work",
                   note="normalized page/coordinate annotations on owner attachments; private student notes stay class-scoped"),
    CollectionRule("classScheduleEntries", ((WHERE_CLASS, "class_id"),),
                   note="teacher-authored weekly timetable and dated activity schedules; no student work"),
    CollectionRule("paperCardSessions", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="paper-card scan sessions with confirmed answers; token digests only, no raw card tokens"),
    CollectionRule("paperCardTokens", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="single-use token index for cards; SHA-256 digests and used state only"),
    CollectionRule("classroomAiPromises", ((DOC_CLASS, None),)),
    CollectionRule("studentAiAcknowledgments", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("gameActivityLogs", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("gameContentSets", ((WHERE_CLASS, "class_id"),),
                   note="teacher-authored immutable question snapshots; answer keys remain server-side"),
    CollectionRule("gameContentSessions", ((WHERE_CLASS, "class_id"),),
                   note="class-scoped game session lifecycle; runtime is not replayed on restore"),
    CollectionRule("gameContentAttempts", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="verified correctness and score only; raw student answer text is not stored"),
    CollectionRule("gameContentProgress", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="verified per-student item progress; excluded from official grades"),
    CollectionRule("gameSdkContentProgress", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="server-checked pairs and mistakes of an SDK game run with a content set; no answer text"),
    CollectionRule("supportProfiles", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("voiceFeedbacks", ((WHERE_ASSIGNMENT, "assignment_id"),)),
    CollectionRule("peerReviewPairs", ((WHERE_ASSIGNMENT, "assignment_id"),)),
    CollectionRule("peerReviews", ((WHERE_ASSIGNMENT, "assignment_id"),)),
    CollectionRule("backupPolicies", ((DOC_OWNER, None),)),
    CollectionRule("schoolDecisions", ((DOC_OWNER, None),)),
    # Together Inquiry: activities are class-owned; all child work is linked
    # through activity/group ids derived only from activities in owned classes.
    CollectionRule("inquiryActivities", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("inquiryGroups", ((WHERE_ACTIVITY, "activity_id"),)),
    CollectionRule("inquiryGroupMembers", ((WHERE_ACTIVITY, "activity_id"),), privacy="student_assignment",
                   note="student-to-group membership and assigned classroom roles"),
    CollectionRule("inquiryGroupHistory", ((WHERE_ACTIVITY, "activity_id"),), privacy="student_work",
                   note="group assignment snapshots can contain student names and learning work"),
    CollectionRule("inquirySharedNotes", ((WHERE_ACTIVITY, "activity_id"),),
                   privacy="student_work", note="shared student ideas and group conclusions"),
    CollectionRule("inquiryGroupReflections", ((WHERE_ACTIVITY, "activity_id"),),
                   privacy="student_work", note="group reflection content"),
    CollectionRule("inquiryExitTickets", ((WHERE_ACTIVITY, "activity_id"),), privacy="student_private",
                   note="individual student reflection; included only in that teacher's class backup"),
    CollectionRule("inquiryTeacherNotes", ((WHERE_ACTIVITY, "activity_id"),), privacy="teacher_notes"),
    CollectionRule("inquiryFiles", ((WHERE_CLASS, "class_id"),), privacy="student_work", storage=True,
                   note="copies exact inquiry_materials/{id} bytes for active files; retains deleted-file metadata only"),
    CollectionRule("inquiryPersonalSummaries", ((WHERE_ACTIVITY, "activity_id"),), privacy="student_work",
                   note="individual student subtopic summaries"),
    CollectionRule("inquiryProcessEvents", ((WHERE_ACTIVITY, "activity_id"),), privacy="student_work",
                   note="purposeful process events ledger without surveillance"),
    CollectionRule("generalTasks", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("generalTaskRecords", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="general task completion and verification records"),
    CollectionRule("announcements", ((WHERE_CLASS, "class_id"),)),
    CollectionRule("announcementReads", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="student announcement acknowledgment records"),
    # Classroom toolkit (공통 수업 도구): one document per class in each collection.
    CollectionRule("classTimers", ((WHERE_CLASS, "class_id"),), runtime=True,
                   note="class-scoped live timer end time and revision; copied but never auto-activated"),
    CollectionRule("focusGuides", ((WHERE_CLASS, "class_id"),), runtime=True,
                   note="class-scoped transient focus guide; copied but never auto-activated or replayed"),
    CollectionRule("classBoards", ((WHERE_CLASS, "class_id"),),
                   note="class-scoped persisted teacher drawing board strokes; cleared only by explicit teacher action"),
    CollectionRule("classPickers", ((WHERE_CLASS, "class_id"),), runtime=True,
                   note="class-scoped picker exclusions and last pick; ephemeral convenience state"),
    # B11 classroom positive-behaviour point store. The store never feeds grades,
    # assignments or support access; all records are class-scoped.
    CollectionRule("classPointSettings", ((DOC_CLASS, None),),
                   note="teacher-enabled store flag and student notice only"),
    CollectionRule("classPointBehaviors", ((WHERE_CLASS, "class_id"),),
                   note="teacher-defined positive behaviour labels with fixed 1-5 point values"),
    CollectionRule("classPointRewards", ((WHERE_CLASS, "class_id"),),
                   note="teacher-defined classroom rewards, announced cost, optional stock and per-student limit"),
    CollectionRule("classPointAccounts", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="per-student balance and held amount; derived from the append-only ledger and "
                        "excluded from active restore so restore cannot desynchronise balances"),
    CollectionRule("classPointEntries", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="append-only award/hold/refund/reversal ledger with actor and reason; "
                        "never used for grades, rankings or support eligibility; the class owner can "
                        "explicitly reset student records, while archiving alone never deletes them; "
                        "excluded from active restore"),
    CollectionRule("classPointRequests", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="student reward requests and teacher decisions; excluded from active restore"),
    # B12 teacher-controlled seating and group plan. One document per class holds
    # seat coordinates, group membership and at most ten prior revisions. No
    # personality, relationship, medical or behavioural notes are stored.
    CollectionRule("seatingPlans", ((DOC_CLASS, None),),
                   note="manual seat coordinates and group membership per class; last ten revisions kept; "
                        "not connected to grades, points, ranking or support access; the class owner can "
                        "explicitly reset the plan, while archiving alone never deletes it; "
                        "excluded from active restore"),
    # B08 course publication references are class-scoped; the assignment service
    # owns any created assignment documents, so this row is reference-only.
    CollectionRule("courseOfferings", ((WHERE_CLASS, "class_id"),),
                   note="published course/unit/session references per class; no answers or grades; "
                        "excluded from active restore to avoid replaying publication"),
    # B14 Adaptive Diagnostics and Personalized Learning Paths
    CollectionRule("adaptiveDiagnosticPaths", ((WHERE_TEACHER, "owner_id"),),
                   note="teacher-authored diagnostic paths with achievement standard links and node graphs"),
    CollectionRule("adaptivePathRuns", ((WHERE_CLASS, "class_id"),),
                   note="class-scoped diagnostic runs"),
    CollectionRule("adaptiveStudentProgress", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="student diagnostic progress and teacher-approved learning steps"),
    # B15 Socratic Student AI Tutor
    CollectionRule("aiTutoringActivities", ((WHERE_CLASS, "class_id"),),
                   note="teacher-governed Socratic AI tutoring activities and limits"),
    CollectionRule("aiTutoringSessions", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="student tutoring dialogue and reflection; class-private, purgeable immediately by teacher"),
    # B16 Visual Interactive Branching Materials and Quests
    CollectionRule("interactiveMaterials", ((WHERE_TEACHER, "owner_id"),),
                   note="teacher-authored interactive quest materials and card branch graphs"),
    CollectionRule("interactiveMaterialRuns", ((WHERE_CLASS, "class_id"),),
                   note="class-assigned interactive quest snapshot runs"),
    CollectionRule("interactiveStudentProgress", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="student progress and attempts in interactive branching quests"),
    # B17 Classroom Showcase and Moderated Comments
    CollectionRule("classShowcaseItems", ((WHERE_CLASS, "class_id"),),
                   note="teacher-curated student works exhibited strictly within their class"),
    CollectionRule("classShowcaseComments", ((WHERE_CLASS, "class_id"),), privacy="student_work",
                   note="moderated student peer comments on exhibited works"),
    CollectionRule("classShowcaseMedia", ((WHERE_CLASS, "class_id"),), privacy="student_work", storage=True,
                   note="teacher-uploaded showcase attachments; copies showcase-media/{id} bytes for active rows only"),
    CollectionRule("classExhibitions", ((WHERE_CLASS, "class_id"),), storage=False, privacy="class_content",
                   note="yearly class exhibitions; works link to them by exhibition_id, covers are classShowcaseMedia rows"),
    # B19 In-App Classroom Focus Mode
    CollectionRule("classFocusSessions", ((WHERE_CLASS, "class_id"),), runtime=True,
                   note="class-scoped active focus session guide and activity link; transient"),
)

# --- Deliberately excluded collections ------------------------------------

EXCLUDED_RULES = (
    CollectionRule("appConversionHostingSlots", (), note="live isolated hosting allocation authority; never restore from teacher backup"),
    CollectionRule("appConversions", (), note="app conversion build jobs; sources and outputs live in isolated build storage and are rebuilt, not restored"),
    CollectionRule("appConversionClaims", (), runtime=True, note="conversion worker lease; never restore"),
    CollectionRule("appConversionPreviews", (), runtime=True, note="per-viewer preview acknowledgement of a build hash; never restore"),
    CollectionRule("appConversionQuotas", (), note="daily conversion rate ledger; never restore"),
    CollectionRule("offlineDeviceCodes", (), note="one-time device enrollment capability; never restore"),
    CollectionRule("offlineDeviceIssuance", (), note="device code issuance rate ledger; never restore"),
    CollectionRule("offlineDevices", (), note="live device epoch and revocation authority; never restore from teacher backup"),
    CollectionRule("offlineGradingOperations", (), note="atomic delivery deduplication ledger; never replay on restore"),
    CollectionRule("offlineSubmissionOperations", (), note="installed-app submission deduplication ledger with signed receipts; never replay on restore"),
    CollectionRule("offlineGameAssignments", (), note="live game distribution authorization; reissue after restore"),
    CollectionRule("classMaterialUploadSessions", (), runtime=True,
                   note="ephemeral chunked upload session state; excluded from backup so restore never revives dead sessions"),
    CollectionRule("classShowcaseUploadSessions", (), runtime=True,
                   note="operational chunked-upload sessions; quarantine chunks are never backed up or restored"),
    CollectionRule("offlineClassMaterialAssignments", (), note="live class material distribution authorization; reissue after restore"),
    CollectionRule("serverGameServiceCleanup", (),
                   note="operator work list of retired Cloud Run game services waiting to be deleted (GAME-V4b); "
                        "never restore, a restored list would try to delete services that are in use again"),
    CollectionRule("engineLeases", (), note="ephemeral fenced runtime leases; never replay"),
    CollectionRule("engineSessions", (), note="ephemeral runtime credentials; never replay"),
    CollectionRule("engineEntryTokens", (), note="one-time runtime entry capabilities; never replay"),
    CollectionRule("backupRuns", (), note="backup execution ledger, not source application data"),
    CollectionRule("backupRehearsals", (), note="isolation namespace ownership ledger, never restore as source data"),
    CollectionRule("backupRestoreLocks", (), note="active restore mutual-exclusion lock; never restore as source data"),
    CollectionRule("backupRestoreOperations", (), note="active restore audit ledger; never restore as source data"),
    CollectionRule("participants", (), note="temporary school-network diagnostic participants; never restore as student records"),
    CollectionRule("lessonEntryTokens", (),
                   note="one-time lesson entry capability; excluded so a backup cannot replay entry"),
    CollectionRule("classSigninLinks", (),
                   note="class sign-in link capability keyed by token digest; excluded so a restore never revives a stopped link (teacher reissues)"),
    CollectionRule("rateLimits", (),
                   note="ephemeral shared rate-limit ledger; new records store only key digests and have a configured TTL"),
    CollectionRule("aiAuthoringDailyUsage", (),
                   note="ephemeral daily quota tracking ledger; resets daily and never replayed on restore"),
    CollectionRule("aiProviderUsageDaily", (),
                   note="atomic external AI daily request limit ledger; never replayed on restore"),
    CollectionRule("gameContentShareUsage", (),
                   note="operational per-teacher daily publish/read counters for game content shares; never replayed on restore"),
    CollectionRule("gameContentShareImports", (),
                   note="one-per-day import markers behind the public import count; statistics only, never restored"),
    CollectionRule("marketplaceUsage", (), privacy="identity",
                   note="per-teacher marketplace use records behind the popular ranking; statistics only, never restored"),
    CollectionRule("marketplacePopular", (),
                   note="daily computed popular ranking cache; recomputed from usage, never restored"),
    CollectionRule("marketplaceFeatured", (),
                   note="operator-curated marketplace picks; reviewer-managed, recreated by reviewers, never restored from a teacher backup"),
    CollectionRule("marketplaceCovers", (),
                   note="optional cover picture metadata of a shared material (MKCOVER); the cover bytes live under "
                        "marketplace-covers/<uuid>.webp, which the per-teacher storage copy does not cover, so the "
                        "document is excluded too. The shared material itself stays in the owner's backup and the "
                        "teacher can add the cover again; no student data, never restored"),
    CollectionRule("gameUsageDaily", (),
                   note="operational per-teacher daily download counters and storage-commit guards; never replayed on restore"),
    CollectionRule("standards", (),
                   note="shared reference curriculum catalog; not per-teacher data"),
    CollectionRule("schools", (),
                   note="administrator-owned authoritative school directory; never copied or recreated from a teacher backup"),
    CollectionRule("schoolMemberships", (),
                   note="administrator-owned authoritative teacher-school affiliation; never restored from a teacher backup"),
    CollectionRule("schoolAdminMemberships", (), privacy="identity",
                   note="school-registry-owned authoritative school-administrator role and school affiliation; "
                        "excluded so a teacher backup cannot recreate an administrator or revive a disabled role"),
    CollectionRule("oidcAuthorizationCodes", (), privacy="identity", runtime=True,
                   note="short-lived single-use OIDC authorization credentials; excluded so backup cannot replay a login flow"),
    CollectionRule("oidcAccessTokens", (), privacy="identity", runtime=True,
                   note="short-lived OIDC access credentials; excluded so backup cannot restore or revive a login token"),
    CollectionRule("schoolExternalHosts", (),
                   note="B20 school-administrator-owned exact-host approvals; excluded so a teacher backup "
                        "cannot recreate an approval or revive a revoked host"),
    CollectionRule("classExternalLinks", (),
                   note="B20 expiring class external links contain full URLs; excluded from teacher backups and "
                        "never restored so old backups cannot revive expired or revoked links"),
    CollectionRule("classExternalLinkTombstones", (),
                   note="B20 URL-free purge tombstones are operational revocation state; excluded and never restored"),
    # Direct-migration staging and short-lived connectivity state. The job
    # ledger itself is teacher-owned and included above; these are either nested
    # under it, one-time capabilities, or expiring rate/pairing records.
    CollectionRule("items", (), privacy="student_work",
                   note="nested migrationV3Jobs upload staging; imported results live in the authoritative "
                        "collections, so raw staging is never replayed by restore"),
    CollectionRule("chunks", (),
                   note="nested migrationV3Jobs file-chunk staging; transient upload queue, never replayed"),
    CollectionRule("mappings", (),
                   note="nested migrationV3Jobs source-to-target id map; deterministic staging data, never replayed"),
    CollectionRule("migrationV3Pairs", (), runtime=True,
                   note="short-lived device-pairing approvals for direct migration; never replayed"),
    CollectionRule("migrationV3Rates", (), runtime=True,
                   note="ephemeral direct-migration pairing rate limits; never replayed"),
    CollectionRule("migrationV3Sources", (), runtime=True,
                   note="direct-migration completion lock; operational mutual exclusion, never restored"),
    CollectionRule("migrationV3Tokens", (), privacy="identity", runtime=True,
                   note="15-minute direct-migration access capabilities; excluded so a backup cannot replay a connection"),
    # Notification delivery state. Preferences are account-scoped (keyed by a
    # role+id hash) and delivery rows are queues; restoring either could re-enable
    # consent, resend e-mail/push, or revive a verified address.
    CollectionRule("notificationSettings", (), privacy="identity",
                   note="account-scoped opt-in e-mail/push preferences keyed by a role+id hash; never restored so a "
                        "backup cannot re-enable consent or revive a verified address"),
    CollectionRule("pushSubscriptions", (), privacy="identity", runtime=True,
                   note="per-device push endpoints and keys; never restored so a backup cannot send pushes to a device"),
    CollectionRule("notificationEmailChallenges", (), privacy="identity", runtime=True,
                   note="short-lived e-mail verification OTP digest and attempt counter; never restored"),
    CollectionRule("notificationRateLimits", (), runtime=True,
                   note="ephemeral notification request-rate ledger with TTL; never replayed"),
    CollectionRule("notificationJobs", (), runtime=True,
                   note="queued deadline-notification deliveries; excluded so restore cannot resend notices"),
    CollectionRule("notificationEmailDigests", (), runtime=True,
                   note="queued daily e-mail digests and event ids; excluded so restore cannot resend e-mail"),
    CollectionRule("marketplacePaymentOrders", (), privacy="audit",
                   note="PortOne TEST-only order ledger; no real charges or settlement are supported; excluded from teacher data backup"),
    CollectionRule("marketplaceEntitlements", (), privacy="identity", runtime=True,
                   note="PortOne TEST-only access capabilities; never restored or reactivated from backup"),
    CollectionRule("marketplacePaymentActiveOrders", (), runtime=True,
                   note="ephemeral one-active-checkout-per-share guard; never replayed on restore"),
    CollectionRule("marketplacePaymentWebhooks", (), privacy="audit", runtime=True,
                   note="PortOne TEST webhook replay ledger; excluded from restore so event IDs are never replayed"),
)

# These are document-level exclusions within included collections, not rules
# excluding those collections wholesale. No global enumeration is required and
# no unknown or foreign document ids/content are exposed to a teacher's backup.
DOCUMENT_EXCLUSIONS = tuple({
    "collection": collection,
    "predicate": "owner_id missing, empty, or invalid",
    "reason": "unattributed module/share metadata is excluded; ownership requires operator review",
    "status": "operator_review",
    "enumerated": False,
    "action": "preserve_source",
} for collection in ("gameModules", "gameModuleBackups", "gameShares", "gameSubmissions", "serverGameSubmissions"))

SHARED_DEPENDENCIES = ({
    "source": "cloud.game_service.BUILTIN_GAMES",
    "kind": "trusted_application_catalog",
    "firestore_collection": False,
    "included": False,
},)

EXTERNAL_DEPENDENCIES = ({
    "source": "serverGameSubmissions / gameModules",
    "kind": "approved_container_images_and_isolated_cloud_run_services",
    "included": False,
    "note": "metadata/quarantined sources are backed up; container registries, IAM and network resources need operator-managed preservation and are never deployed by restore",
},)

# Every collection this cloud package currently touches. A rule (included or
# excluded) must exist for each name or validate_coverage() fails.
KNOWN_COLLECTIONS = (
    "classMaterials", "classMaterialUploadSessions", "offlineClassMaterialAssignments",
    "offlineDeviceCodes", "offlineDeviceIssuance", "offlineDevices", "offlineGradingOperations", "offlineSubmissionOperations", "offlineGameAssignments",
    "appConversionHostingSlots", "appConversions", "appConversionClaims", "appConversionPreviews", "appConversionQuotas",
    "engineStates", "engineLeases", "engineSessions", "engineEntryTokens", "schoolDecisions",
    "serverGameStates", "serverGameServiceCleanup",
    "schools", "schoolMemberships", "schoolAdminMemberships",
    "oidcAuthorizationCodes", "oidcAccessTokens",
    "backupRuns", "backupRehearsals", "backupRestoreLocks", "backupRestoreOperations", "participants",
    "studentOfflineKeys", "privacyRequests", "commonFeedbackReceipts", "scaffoldUsageLogs",
    "lessonTemplates", "lessonFlowRuns", "lessonTemplateEditors", "lessonTemplateRevisions",
    "anonymousDisplaySessions", "videoActivities", "videoResponses", "worksheetAnnotations",
    "classScheduleEntries", "paperCardSessions", "paperCardTokens",
    "classroomAiPromises", "studentAiAcknowledgments", "gameActivityLogs",
    "supportProfiles", "voiceFeedbacks", "peerReviewPairs", "peerReviews", "backupPolicies",
    "aiProposals", "aiRequestMetrics", "aiVirtualDeliberations", "answerMedia",
    "migrationImports", "migrationRecords",
    "migrationV3Jobs", "items", "chunks", "mappings",
    "migrationV3Pairs", "migrationV3Rates", "migrationV3Sources", "migrationV3Tokens",
    "notificationSettings", "pushSubscriptions", "notificationEmailChallenges",
    "notificationRateLimits", "notificationJobs", "notificationEmailDigests",
    "answerRevisions", "answers", "answerTranscripts", "answerVersionMedia",
    "answerVersions", "assignmentBundles", "assignmentExceptions", "assignments",
    "attachments", "auditLogs", "classes", "classMemberships", "classTeacherGrants",
    "curriculumReleases", "curriculumStandards", "gameModuleBackups", "gameModules",
    "gameShares", "gameShareReports", "problemShareReports", "serverGameShareReports", "gameUsageDaily",
    "gameContentShares", "gameContentShareReports", "gameContentShareUsage", "gameContentShareImports", "gameSubmissions", "serverGameSubmissions", "serverGameSessions", "gameRooms", "gameScopes", "gradingResults",
    "lessonEntryTokens", "classSigninLinks", "lessons", "classroomDiagnosticClassState", "classroomDiagnosticSessions",
    "classroomDiagnosticEvents", "classroomDiagnosticSubmissions",
    "localEvidenceRecords", "observations", "pollRetentionPolicies", "polls",
    "pollVoterHashes", "problems", "rateLimits", "retentionDeletionLogs",
    "retentionPolicies", "schoolRecordDrafts", "selfReflections", "problemShares", "standards",
    "helpRequests",
    "studentLogins", "studentPortfolios", "studentProcessingPermissions", "students",
    "teacherAIAccounts", "teacherDrafts", "teacherEmails", "teacherLibraries",
    "teacherCollections", "teacherCollectionItems", "marketplaceCopyJobs",
    "marketplacePaymentOrders", "marketplaceEntitlements", "marketplacePaymentActiveOrders",
    "marketplacePaymentWebhooks",
    "marketplaceUsage", "marketplacePopular", "marketplaceFeatured", "marketplaceCovers",
    "teacherPolicies", "teacherRecovery", "teachers", "teacherSetups", "teacherGameLibrary",
    "teacherVoiceFeedbacks", "uidMappings", "inquiryActivities", "inquiryExitTickets",
    "inquiryFiles", "inquiryGroupHistory", "inquiryGroupMembers", "inquiryGroupReflections",
    "inquiryGroups", "inquirySharedNotes", "inquiryTeacherNotes",
    "inquiryPersonalSummaries", "inquiryProcessEvents",
    "generalTasks", "generalTaskRecords", "announcements", "announcementReads",
    "classTimers", "focusGuides", "classBoards", "classPickers",
    "aiAuthoringJobs", "aiAuthoringDailyUsage", "aiProviderUsageDaily",
    "gameContentSets", "gameContentSessions", "gameContentAttempts", "gameContentProgress", "gameSdkContentProgress",
    "guardianInvites", "guardianLinks", "guardianReports",
    "guardianMessages", "guardianTranslationDrafts", "guardianNotices",
    "guardianNoticeVersions", "guardianNoticeReads", "guardianNoticeReplies",
    "attendanceRecords", "attendanceChanges", "guardianAbsenceNotices",
    "wellbeingCheckins", "wellbeingCases", "classWellbeingGrants",
    "wellbeingSettings", "guardianWellbeingSummaries",
    "schoolExternalHosts", "classExternalLinks", "classExternalLinkTombstones",
    "classPointSettings", "classPointBehaviors", "classPointRewards",
    "classPointAccounts", "classPointEntries", "classPointRequests",
    "seatingPlans",
    "courseOfferings",
    "adaptiveDiagnosticPaths", "adaptivePathRuns", "adaptiveStudentProgress",
    "aiTutoringActivities", "aiTutoringSessions",
    "interactiveMaterials", "interactiveMaterialRuns", "interactiveStudentProgress",
    "classShowcaseItems", "classShowcaseComments", "classFocusSessions",
    "classShowcaseMedia", "classShowcaseUploadSessions",
    "classExhibitions",
)

# Storage object families. Keys are collection rules whose documents point at an
# object; the value is the object prefix inside the media bucket.
STORAGE_PREFIXES = {
    "attachments": "attachments/",
    "answerMedia": "media/",
    "engineStates": "engines/",
    "serverGameStates": "server-game-states/",
    "gameModules": "game-modules/",
    "gameModuleBackups": "game-modules/",
    "gameShares": "game-shares/",
    "gameContentShares": "game-content-shares/",
    "gameSubmissions": "game-submissions/",
    "serverGameSubmissions": "server-game-quarantine/",
    "inquiryFiles": "inquiry_materials/",
    "classShowcaseMedia": "showcase-media/",
}


def engine_state_source(ident, row):
    """Validate a checkpoint's object binding before any Storage access."""
    game = row.get("game_id")
    class_id = row.get("class_id")
    if (not isinstance(game, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", game)
            or not isinstance(class_id, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,200}", class_id)
            or ident != game + "__" + class_id):
        raise ScopeError("invalid engine checkpoint identity", "BACKUP_ENGINE_STATE_INVALID")
    path = row.get("object")
    prefix = f"engines/{game}/{class_id}/"
    generation = row.get("generation")
    if (not isinstance(path, str) or not re.fullmatch(re.escape(prefix) + r"[0-9a-f]{32}\.json", path)
            or isinstance(generation, bool) or not isinstance(generation, (int, str))
            or not re.fullmatch(r"[1-9][0-9]*", str(generation))
            or not isinstance(row.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
            or type(row.get("bytes")) is not int or row["bytes"] < 0):
        raise ScopeError("invalid engine checkpoint object binding", "BACKUP_ENGINE_STATE_INVALID")
    return {"object": path, "generation": str(generation), "sha256": row["sha256"], "bytes": row["bytes"]}


def server_game_state_source(ident, row):
    """Validate a server game state pointer's object binding before any Storage access.

    Returns ``None`` for a pointer with no body yet (``object`` empty: created
    by a load that was never followed by a save); such a document is backed up
    on its own, with no Storage object. Any other shape must bind exactly to
    ``server-game-states/<install id>/<class id>/<32 hex>.json``.
    """
    install_id = row.get("install_id")
    class_id = row.get("class_id")
    if (not isinstance(install_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", install_id)
            or not isinstance(class_id, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,200}", class_id)
            or ident != install_id + "__" + class_id):
        raise ScopeError("invalid server game state identity", "BACKUP_SERVER_GAME_STATE_INVALID")
    path = row.get("object")
    if path in (None, ""):
        if row.get("generation") is not None or row.get("sha256") is not None or row.get("bytes") not in (None, 0):
            raise ScopeError("invalid server game state object binding", "BACKUP_SERVER_GAME_STATE_INVALID")
        return None
    prefix = f"server-game-states/{install_id}/{class_id}/"
    generation = row.get("generation")
    if (not isinstance(path, str) or not re.fullmatch(re.escape(prefix) + r"[0-9a-f]{32}\.json", path)
            or isinstance(generation, bool) or not isinstance(generation, (int, str))
            or not re.fullmatch(r"[1-9][0-9]*", str(generation))
            or not isinstance(row.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
            or type(row.get("bytes")) is not int or row["bytes"] < 0):
        raise ScopeError("invalid server game state object binding", "BACKUP_SERVER_GAME_STATE_INVALID")
    return {"object": path, "generation": str(generation), "sha256": row["sha256"], "bytes": row["bytes"]}


# Collections whose documents pin one private Storage object (path, generation,
# SHA-256). Both are runtime state: copied into the backup and verified. An active
# restore never replays engineStates; serverGameStates is recreated create-only by
# BackupService._restore_server_game_states (GAME-V3c), never overwritten.
STATE_SOURCES = {
    "engineStates": engine_state_source,
    "serverGameStates": server_game_state_source,
}
STATE_OBJECT_ERRORS = {
    "engineStates": "BACKUP_ENGINE_STATE_UNAVAILABLE",
    "serverGameStates": "BACKUP_SERVER_GAME_STATE_UNAVAILABLE",
}


def collection_literals(source):
    """Inventory literal .collection('name') calls without importing services."""
    return {node.args[0].value for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and node.func.attr == "collection" and node.args
            and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)}


def source_collection_literals():
    result = set()
    # This service package is flat; bundled node_modules/site assets are not
    # Python service sources and must not be traversed at runtime.
    for path in Path(__file__).parent.glob("*.py"):
        result.update(collection_literals(path.read_text(encoding="utf-8-sig")))
    return result


def included_rules():
    return tuple(rule for rule in COLLECTION_RULES if rule.links)


def excluded_rules():
    return tuple(rule for rule in COLLECTION_RULES if not rule.links) + EXCLUDED_RULES


def rule_for(collection):
    for rule in COLLECTION_RULES:
        if rule.collection == collection:
            return rule
    for rule in EXCLUDED_RULES:
        if rule.collection == collection:
            return rule
    raise ScopeError("unknown collection: " + str(collection), "SCOPE_UNKNOWN_COLLECTION")


def classified_collections():
    return {rule.collection for rule in COLLECTION_RULES} | {rule.collection for rule in EXCLUDED_RULES}


def validate_coverage(source_collections=None):
    """Fail if any known collection lacks exactly one rule (the omission check)."""
    seen = {}
    for rule in tuple(COLLECTION_RULES) + tuple(EXCLUDED_RULES):
        if rule.collection in seen:
            raise ScopeError("duplicate scope rule for " + rule.collection, "SCOPE_DUPLICATE")
        seen[rule.collection] = rule
    missing = sorted(set(KNOWN_COLLECTIONS) - set(seen))
    extra = sorted(set(seen) - set(KNOWN_COLLECTIONS))
    if missing:
        raise ScopeError("unclassified collections: " + ", ".join(missing), "SCOPE_OMISSION")
    if extra:
        raise ScopeError("scope rules for unknown collections: " + ", ".join(extra), "SCOPE_EXTRA")
    unclassified = set(source_collection_literals() if source_collections is None else source_collections) - set(seen)
    if unclassified:
        raise ScopeError("unclassified source collections: " + ", ".join(sorted(unclassified)), "SCOPE_OMISSION")
    return True
