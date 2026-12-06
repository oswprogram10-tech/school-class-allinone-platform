"""Constants and small helpers shared by the backup service modules.

This module must not import ``cloud.backup_service`` or any of its mixin modules
(keeps the split cycle-free).
"""
import logging
import re
from datetime import datetime, timezone

from . import backup_scope as S
from .identity import IdentityError


_LOGGER = logging.getLogger("cloud.backup_service")
MAX_SNAPSHOT_RESTARTS = 3

POLICY_COLLECTION = "backupPolicies"
RUN_COLLECTION = "backupRuns"
REHEARSAL_COLLECTION = "backupRehearsals"
RESTORE_LOCK_COLLECTION = "backupRestoreLocks"
RESTORE_OPERATION_COLLECTION = "backupRestoreOperations"

RUN_RUNNING = "running"
RUN_COMPLETE = "complete"
RUN_STALE = "stale"
RUN_FAILED = "failed"
RUN_DELETING = "deleting"
RUN_DELETED = "deleted"

LEASE_SECONDS = 120
DEFAULT_USER_DEADLINE = 25
DEFAULT_OPERATOR_DEADLINE = 40
MAX_IDS_PER_SET = 5000
# The current scope has 152 included collections and 153 (collection, link)
# pairs, so a plan needs at most 153 tasks once a synthetic class/student/media
# set exists (a teacher with no classes needs only 44). The limit bounds plan
# shape, not data volume: ids per task are capped by MAX_IDS_PER_SET, reads are
# chunked by MAX_QUERY_CHUNK, and execution persists a cursor/deadline so a
# request never has to finish every task. 160 keeps a small headroom above the
# structural maximum; tests pin the invariant so new scope families are
# reviewed instead of silently exceeding a guessed cap.
MAX_TASKS = 166  # EXHIBIT added the classExhibitions family; Z7 added guardianAbsenceNotices; GAME-V3 added serverGameStates; GAME-S1 added gameContentShares and gameContentShareReports; SDK content sets added gameSdkContentProgress (162 structural links, 4 spare)
MAX_QUERY_CHUNK = 30
MAX_GET_CHUNK = 300
RETENTION_STATUSES = {"undecided", "confirmed"}
PRIVACY_STATUSES = {"undecided", "confirmed"}
CONFIRMATION_STATUSES = {"unknown", "confirmed", "withdrawn"}
# Backward-compatible default: daily at UTC midnight behaves exactly like the
# previous "once per UTC day" scheduler, so legacy policy documents never run
# more often than before and never bypass the confirmation gates.
NAMESPACE_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{3,31}$")

OPERATIONAL_COLLECTIONS = frozenset(S.KNOWN_COLLECTIONS) | frozenset({POLICY_COLLECTION, RUN_COLLECTION,
                                                                       REHEARSAL_COLLECTION,
                                                                       RESTORE_LOCK_COLLECTION,
                                                                       RESTORE_OPERATION_COLLECTION})
RESERVED_TARGETS = frozenset({"(default)", "default", "*", "all", "operational", "production"})

# Active restore deliberately supports only owner-scoped learning records and
# their ordinary attachments. Identity, permissions, privacy decisions,
# moderation/audit state and live game/session state are never replayed.
RESTORE_COLLECTIONS = frozenset({
    "problems", "attachments", "classes", "classMemberships", "assignments", "assignmentBundles",
    "assignmentExceptions", "answers", "answerVersions", "answerRevisions", "answerMedia",
    "answerTranscripts", "selfReflections", "gradingResults", "answerVersionMedia",
    "aiVirtualDeliberations", "teacherVoiceFeedbacks", "studentPortfolios", "schoolRecordDrafts",
    "lessons", "observations", "inquiryActivities", "inquiryGroups", "inquiryGroupMembers",
    "inquiryGroupHistory", "inquirySharedNotes", "inquiryGroupReflections", "inquiryExitTickets",
    "inquiryTeacherNotes", "inquiryPersonalSummaries", "inquiryProcessEvents", "inquiryFiles",
    "generalTasks", "generalTaskRecords", "announcements", "announcementReads", "lessonTemplates",
    "classBoards", "aiProposals", "aiAuthoringJobs", "teacherDrafts", "teacherLibraries",
    "localEvidenceRecords", "curriculumReleases", "curriculumStandards",
})
# GAME-V3c: server game saves are restored by their own create-only path (pointer
# document + a fresh body object), never by the generic document loop. engineStates
# is deliberately absent.
RESTORE_STATE_COLLECTIONS = frozenset({"serverGameStates"})
MAX_ACTIVE_RESTORE_DOCUMENTS = 300
MAX_ACTIVE_RESTORE_MEDIA_OBJECTS = 100
MAX_ACTIVE_RESTORE_MEDIA_BYTES = 50 * 1024 * 1024
RESTORE_OPERATION_ID_RE = re.compile(r"^[0-9a-f]{32}$")


def validate_restore_target(target):
    """Return a safe isolation namespace or raise. Never accepts operational names.

    The operator CLI and rehearsal path both funnel through here, so a request to
    overwrite the live ``(default)`` dataset or a real collection is refused
    before any read or write against Firestore/Storage.
    """
    if not isinstance(target, str):
        raise IdentityError("복구 대상 이름을 입력해 주세요.", 400, "RESTORE_TARGET_INVALID")
    candidate = target.strip()
    if candidate.startswith("reh_"):
        candidate = candidate[4:]
    if not candidate or candidate.casefold() in RESERVED_TARGETS or candidate in OPERATIONAL_COLLECTIONS:
        raise IdentityError("운영 데이터나 기본 대상을 복구 대상으로 지정할 수 없습니다.", 403, "RESTORE_TARGET_RESERVED")
    if not NAMESPACE_RE.match(candidate):
        raise IdentityError("복구 대상은 영문 소문자·숫자·-·_ 조합 4~32자여야 합니다.", 400, "RESTORE_TARGET_INVALID")
    return candidate


def _external_module_row(row):
    """Module rows backed up as documents only: server games and product pointers."""
    return row.get("runtime_type") == "server" or row.get("storage_layout") == "product-pointer-v1"


def _now():
    return datetime.now(timezone.utc)


def _in_chunks(items, size):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def _default_policy(owner_id):
    return {
        "owner_id": owner_id,
        "revision": 0,
        "enabled": False,
        "backup_on_lesson_close": False,
        "retention": {"status": "undecided", "days": None, "basis": "", "manual_hold": False},
        "privacy_basis": {"status": "undecided", "note": ""},
        "school_confirmation": {"status": "unknown", "confirmed_at": None, "source": ""},
        "updated_at": None,
    }
