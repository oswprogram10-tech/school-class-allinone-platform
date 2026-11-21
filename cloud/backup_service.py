"""Cloud backup, restore-preview, rehearsal, and approved expiry service.

This service copies a single teacher's Firestore documents and Storage object
bytes into a private backup bucket, verifies every piece by read-back, and
records an immutable manifest. It never deletes automatically. A teacher may
explicitly approve deletion only after their confirmed retention period and the
locked Storage object's own retention deadline have both elapsed.

Guarantees and explicit limits:
- ``create_backup`` is chunked and resumable. Each call returns within the given
  deadline and persists its cursor in ``backupRuns``; a fresh process resumes.
- Every fragment and media object is written create-only, read back, and matched
  by SHA-256 before the run may become ``complete``.
- All source queries and document gets use one provider-issued Firestore
  read_time persisted on the run. Resumes reuse it and fail after one hour.
  Exception: while a run is still in the ``plan`` phase with nothing written
  (no plan object, no document fragments, nothing touched), an expired read_time
  is replaced by a fresh one and the run continues. This is recorded in
  ``consistency.restarts`` and allowed at most 3 times per run. Expiry in the
  ``documents`` phase or later still fails the run so consistency is kept.
- An unexpected (non-``IdentityError``) exception in a step is logged with its
  traceback and surfaced as a retryable 503 ``BACKUP_STEP_FAILED`` without
  failing the run; the next scheduler tick resumes it. ``run_due`` isolates each
  teacher, so one teacher's error never turns the whole tick into a 503.
- ``run_due`` is the operator-only entry point. Teacher clients can only create
  and read their own runs.
- Passwords, session cookies, plaintext AI keys, the master key, and service
  account credentials are never copied. Salted hashes and AES-GCM ciphertext are
  copied only where they are already stored, and the master key remains a
  Secret Manager dependency that a Firestore backup cannot satisfy.
"""
import base64
import hashlib
import hmac
import json
import io
import logging
import mimetypes
import os
import re
import secrets
import threading
import time
import stat
import zipfile
from contextvars import ContextVar
from datetime import datetime, timedelta, timezone

from . import backup_manifest as M
from . import backup_scope as S
from .backup_schedule import (
    DEFAULT_SCHEDULE,
    SCHEDULE_CADENCES,
    TIME_OF_DAY_RE,
    UTC_OFFSET_RE,
    WEEKDAY_INDEX,
    due_period as _schedule_due_period,
    resolve_timezone as _resolve_schedule_timezone,
    safe_schedule as _safe_schedule,
    validate_schedule as _validate_schedule,
)
from .backup_snapshot import MODE as SNAPSHOT_MODE, SnapshotReader, epoch_string
from .backup_oidc import verify_scheduler_request  # re-exported per the shared contract
from .identity import IdentityError, _email_key, _timestamp

_LOGGER = logging.getLogger(__name__)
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

__all__ = ["BackupService", "verify_scheduler_request", "validate_restore_target"]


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


class BackupService:
    def __init__(self, identity, materials=None):
        self.identity = identity
        self.materials = materials
        self.db = identity.db
        self.settings = identity.settings
        self._lock = threading.Lock()
        self._bucket_cache = {}
        self._storage = None
        self._source_reader = ContextVar("backup_source_reader", default=None)

    # ------------------------------------------------------------------ auth
    def _teacher(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        teacher_id = actor["id"]
        profile = self.db.collection("teachers").document(teacher_id).get()
        if not profile.exists or (profile.to_dict() or {}).get("active") is not True:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return teacher_id

    def _teacher_uid(self, teacher_id):
        profile = self.db.collection("teachers").document(teacher_id).get()
        data = profile.to_dict() if profile.exists else None
        uid = data.get("uid") if data else None
        if not isinstance(uid, str) or not uid or data.get("active") is not True:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return uid, data

    # --------------------------------------------------------------- storage
    def _storage_client(self):
        if self.settings.mode == "emulator":
            from google.auth.credentials import AnonymousCredentials
            from google.cloud import storage as gcs
            host = os.environ.get("STORAGE_EMULATOR_HOST") or os.environ.get("FIREBASE_STORAGE_EMULATOR_HOST", "127.0.0.1:9199")
            if not host.startswith("http"):
                host = "http://" + host
            os.environ["STORAGE_EMULATOR_HOST"] = host
            self._storage = gcs.Client(project=self.settings.project_id, credentials=AnonymousCredentials())
            return self._storage
        from firebase_admin import storage
        return storage

    def _bucket_object(self, name):
        cached = self._bucket_cache.get(name)
        if cached is not None:
            return cached
        if self.settings.mode == "emulator":
            bucket = self._storage_client().bucket(name)
        else:
            from firebase_admin import storage
            bucket = storage.bucket(name, app=self.identity.app)
        self._bucket_cache[name] = bucket
        return bucket

    def _media_bucket(self):
        if self.materials is not None and getattr(self.materials, "bucket", None) is not None:
            return self.materials.bucket
        name = os.environ.get("THINKGROW_MEDIA_BUCKET") or f"{self.settings.project_id}.appspot.com"
        return self._bucket_object(name)

    def _backup_bucket_name(self):
        name = (os.environ.get("THINKGROW_BACKUP_BUCKET") or os.environ.get("THINKGROW_RETENTION_BACKUP_BUCKET") or "").strip()
        if not name:
            if self.settings.mode == "emulator":
                name = f"{self.settings.project_id}.appspot.com"
            else:
                raise IdentityError("백업 버킷이 설정되지 않았습니다.", 503, "BACKUP_BUCKET_NOT_CONFIGURED")
        if self.settings.mode != "emulator":
            media_name = getattr(self._media_bucket(), "name", None)
            if media_name and name == media_name:
                raise IdentityError("백업은 학생 미디어와 분리된 전용 버킷을 사용해야 합니다.", 503,
                                    "BACKUP_BUCKET_MUST_BE_SEPARATE")
        return name

    def _backup_bucket(self):
        name = self._backup_bucket_name()
        bucket = self._bucket_object(name)
        if self.settings.mode != "emulator" and not self._bucket_cache.get("__reloaded__" + name):
            try:
                bucket.reload()
            except Exception as error:
                raise IdentityError("백업 버킷을 확인할 수 없습니다.", 503, "BACKUP_BUCKET_UNAVAILABLE") from error
            self._bucket_cache["__reloaded__" + name] = True
        if self.settings.mode != "emulator":
            effective = _timestamp(getattr(bucket, "retention_policy_effective_time", None))
            if (getattr(bucket, "retention_policy_locked", False) is not True
                    or type(getattr(bucket, "retention_period", None)) is not int
                    or bucket.retention_period < 1 or not effective or effective > time.time()):
                raise IdentityError("백업 버킷에 잠금형 보존 정책이 필요합니다.", 503, "BACKUP_BUCKET_NOT_LOCKED")
        return bucket

    def _write_object_once(self, bucket, path, payload, content_type):
        """Create-only upload with size + SHA-256 read-back verification.

        If the object already exists with identical content and generation, the
        write is treated as an idempotent retry (resume after a restart) and the
        existing verified object is reused. Anything else is a hard failure, so a
        retry can never silently overwrite committed backup data.
        """
        expected = M.sha256_hex(payload)
        blob = bucket.blob(path)
        try:
            blob.upload_from_string(payload, content_type=content_type, if_generation_match=0)
        except Exception as error:
            try:
                blob.reload()
                existing = blob.download_as_bytes()
                if blob.size == len(payload) and hmac.compare_digest(M.sha256_hex(existing), expected):
                    return {"object": path, "bytes": len(payload), "sha256": expected,
                            "generation": str(blob.generation)}
            except Exception:
                pass
            raise IdentityError("백업 객체를 안전하게 저장하지 못했습니다.", 503, "BACKUP_UPLOAD_FAILED") from error
        try:
            blob.reload()
            if blob.size != len(payload) or not blob.generation:
                raise ValueError("size/generation mismatch")
            saved = blob.download_as_bytes()
            if not hmac.compare_digest(M.sha256_hex(saved), expected):
                raise ValueError("checksum mismatch")
        except Exception as error:
            raise IdentityError("백업 객체 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED") from error
        return {"object": path, "bytes": len(payload), "sha256": expected, "generation": str(blob.generation)}

    def _read_object(self, bucket, path):
        blob = bucket.blob(path)
        if not blob.exists():
            raise IdentityError("백업 객체를 찾을 수 없습니다.", 404, "BACKUP_OBJECT_MISSING")
        blob.reload()
        data = blob.download_as_bytes()
        return data, blob

    # ---------------------------------------------------------------- policy
    def _normalize_policy(self, raw, owner_id):
        policy = _default_policy(owner_id)
        raw_schedule = raw.get("schedule") if isinstance(raw, dict) else None
        if isinstance(raw, dict):
            policy["enabled"] = raw.get("enabled") is True
            policy["backup_on_lesson_close"] = raw.get("backup_on_lesson_close") is True
            policy["revision"] = int(raw.get("revision", 0) or 0)
            retention = raw.get("retention") if isinstance(raw.get("retention"), dict) else {}
            policy["retention"] = {
                "status": retention.get("status", "undecided"),
                "days": retention.get("days"),
                "basis": str(retention.get("basis", "") or ""),
                "manual_hold": retention.get("manual_hold") is True,
            }
            privacy = raw.get("privacy_basis") if isinstance(raw.get("privacy_basis"), dict) else {}
            policy["privacy_basis"] = {
                "status": privacy.get("status", "undecided"),
                "note": str(privacy.get("note", "") or ""),
            }
            confirmation = raw.get("school_confirmation") if isinstance(raw.get("school_confirmation"), dict) else {}
            policy["school_confirmation"] = {
                "status": confirmation.get("status", "unknown"),
                "confirmed_at": confirmation.get("confirmed_at"),
                "source": str(confirmation.get("source", "") or ""),
            }
            policy["updated_at"] = M._iso(raw.get("updated_at"))
        policy["schedulable"] = self._policy_schedulable(policy)
        configured = self._safe_schedule(raw_schedule)
        policy["schedule"] = {
            **configured,
            "status": "enabled" if policy["schedulable"] else "disabled",
            "frequency": configured["cadence"],
            "note": "정책이 미확정이면 자동 실행과 자동 삭제를 활성화하지 않습니다.",
        }
        return policy

    @staticmethod
    def _policy_schedulable(policy):
        retention = policy.get("retention", {})
        privacy = policy.get("privacy_basis", {})
        confirmation = policy.get("school_confirmation", {})
        return bool(
            policy.get("enabled") is True
            and retention.get("status") == "confirmed"
            and isinstance(retention.get("days"), int) and retention["days"] >= 1
            and str(retention.get("basis", "")).strip()
            and privacy.get("status") == "confirmed"
            and str(privacy.get("note", "")).strip()
            and confirmation.get("status") == "confirmed"
        )

    @staticmethod
    def _resolve_timezone(name):
        """Resolve "UTC", an IANA zone when available, or an explicit UTC offset."""
        return _resolve_schedule_timezone(name)

    def _safe_schedule(self, raw):
        """Operational schedule for a stored policy; corrupt/legacy data fails safe."""
        return _safe_schedule(raw)

    def _validate_schedule(self, raw):
        """Strictly validate a teacher's schedule input and return explicit values."""
        return _validate_schedule(raw)

    def _due_period(self, schedule):
        """Return ``(is_due, idempotency_key)`` for the teacher's own local period.

        The key is scoped to the teacher (via ``_run_id_for``) and to the local
        daily/weekly period, so a retry in the same period resumes the identical
        run while the next period starts exactly once.
        """
        return _schedule_due_period(schedule, _now())

    def _validate_policy_input(self, payload, owner_id):
        current = self._normalize_policy(payload, owner_id)
        current["schedule"] = self._validate_schedule(payload.get("schedule"))
        retention = current["retention"]
        privacy = current["privacy_basis"]
        confirmation = current["school_confirmation"]
        if retention["status"] not in RETENTION_STATUSES:
            raise IdentityError("백업 보존 정책 상태를 확인해 주세요.", 400, "BACKUP_POLICY_INVALID")
        if privacy["status"] not in PRIVACY_STATUSES:
            raise IdentityError("개인정보 근거 상태를 확인해 주세요.", 400, "BACKUP_POLICY_INVALID")
        if confirmation["status"] not in CONFIRMATION_STATUSES:
            raise IdentityError("학교 확인 상태를 확인해 주세요.", 400, "BACKUP_POLICY_INVALID")
        if type(current.get("backup_on_lesson_close")) is not bool:
            raise IdentityError("수업 종료 백업 설정을 확인해 주세요.", 400, "BACKUP_POLICY_INVALID")
        if retention["status"] == "confirmed":
            if not isinstance(retention["days"], int) or retention["days"] < 1:
                raise IdentityError("확정 보존 기간을 1일 이상의 정수로 입력해 주세요.", 400, "BACKUP_POLICY_INVALID")
            if not retention["basis"].strip():
                raise IdentityError("보존 기간의 정책 근거를 입력해 주세요.", 400, "BACKUP_POLICY_INVALID")
        else:
            retention["days"] = None
        if privacy["status"] == "confirmed" and not privacy["note"].strip():
            raise IdentityError("개인정보 처리 근거를 입력해 주세요.", 400, "BACKUP_POLICY_INVALID")
        if current["enabled"] and not self._policy_schedulable(current):
            raise IdentityError("백업 사용, 확정 보존 기간, 개인정보 근거, 학교 확인이 모두 있어야 사용할 수 있습니다.",
                                400, "BACKUP_POLICY_NOT_CONFIRMED")
        return current

    def get_policy(self, actor):
        owner_id = self._teacher(actor)
        snap = self.db.collection(POLICY_COLLECTION).document(owner_id).get()
        raw = snap.to_dict() if snap.exists else None
        policy = self._normalize_policy(raw or {}, owner_id)
        policy["configured"] = snap.exists
        return policy

    def save_policy(self, actor, payload):
        owner_id = self._teacher(actor)
        if not isinstance(payload, dict):
            raise IdentityError("백업 설정 형식을 확인해 주세요.", 400, "BACKUP_POLICY_INVALID")
        candidate = self._validate_policy_input(payload, owner_id)
        expected = payload.get("revision")
        ref = self.db.collection(POLICY_COLLECTION).document(owner_id)
        if type(expected) is not int or expected < 0:
            raise IdentityError("백업 설정 버전을 확인해 주세요.", 400, "BACKUP_POLICY_INVALID")
        document = {
            "owner_id": owner_id,
            "revision": expected + 1,
            "enabled": candidate["enabled"],
            "backup_on_lesson_close": candidate["backup_on_lesson_close"],
            "retention": candidate["retention"],
            "privacy_basis": candidate["privacy_basis"],
            "school_confirmation": candidate["school_confirmation"],
            "schedule": candidate["schedule"],
            "updated_at": _now(),
        }
        @self.identity._transactional
        def save(tx):
            snap = ref.get(transaction=tx)
            revision = (snap.to_dict() or {}).get("revision", 0) if snap.exists else 0
            if expected != revision:
                raise IdentityError("백업 설정이 다른 곳에서 변경되었습니다. 다시 확인해 주세요.", 409, "BACKUP_POLICY_CONFLICT")
            tx.set(ref, document)
        save(self.db.transaction())
        normalized = self._normalize_policy(document, owner_id)
        normalized["configured"] = True
        return normalized

    # ------------------------------------------------------------------- runs
    def list_backups(self, actor):
        owner_id = self._teacher(actor)
        rows = []
        for snap in self.db.collection(RUN_COLLECTION).where("owner_id", "==", owner_id).stream():
            rows.append(self._run_summary(snap.to_dict() or {}, snap.id))
        rows.sort(key=lambda item: item.get("created_at") or "", reverse=True)
        return rows

    @staticmethod
    def _as_utc_datetime(value):
        if isinstance(value, datetime):
            return value.replace(tzinfo=value.tzinfo or timezone.utc).astimezone(timezone.utc)
        if isinstance(value, str):
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                return parsed.replace(tzinfo=parsed.tzinfo or timezone.utc).astimezone(timezone.utc)
            except ValueError:
                return None
        if isinstance(value, (int, float)):
            try:
                return datetime.fromtimestamp(value, timezone.utc)
            except (OverflowError, OSError, ValueError):
                return None
        return None

    @staticmethod
    def _deletion_plan_hash(owner_id, run_id, run, policy, objects):
        payload = {
            "owner_id": owner_id,
            "run_id": run_id,
            "manifest_sha256": run.get("manifest_sha256"),
            "policy_revision": int(policy.get("revision", 0)),
            "retention_days": policy.get("retention", {}).get("days"),
            "objects": objects,
        }
        return M.sha256_hex(M.canonical_bytes(payload))

    def _retention_object_deadline(self, blob):
        value = getattr(blob, "retention_expiration_time", None)
        deadline = _timestamp(value)
        if deadline is None:
            retention = getattr(blob, "retention", None)
            deadline = _timestamp(getattr(retention, "retention_expiration_time", None))
        return deadline

    def _backup_expiry_objects(self, bucket, run, run_id):
        """Validate exact manifest-owned paths and return generation-pinned objects."""
        prefix = M.OBJECT_PREFIX + run_id + "/"
        manifest_path = run.get("manifest_object")
        expected_manifest = M.manifest_object_path(run_id)
        if manifest_path != expected_manifest:
            raise IdentityError("백업 경로가 올바르지 않아 삭제를 막았습니다.", 409, "BACKUP_DELETE_PATH_INVALID")

        if run.get("deletion_status") in {"deleting", "partial"}:
            stored = run.get("deletion_objects")
            if not isinstance(stored, list) or not stored:
                raise IdentityError("진행 중인 백업 삭제 기록을 확인할 수 없습니다.", 409,
                                    "BACKUP_DELETE_STATE_INVALID")
            entries = copy.deepcopy(stored)
            for entry in entries:
                if (not isinstance(entry, dict) or not isinstance(entry.get("object"), str)
                        or not entry["object"].startswith(prefix)
                        or not isinstance(entry.get("generation"), str)
                        or not entry["generation"].isdigit()):
                    raise IdentityError("백업 삭제 기록의 경로·세대를 확인할 수 없습니다.", 409,
                                        "BACKUP_DELETE_STATE_INVALID")
            return entries

        manifest = self._load_manifest(run)
        plan_path = run.get("plan_object")
        if plan_path != M.plan_object_path(run_id):
            raise IdentityError("백업 계획 경로가 올바르지 않아 삭제를 막았습니다.", 409,
                                "BACKUP_DELETE_PATH_INVALID")
        plan_blob = bucket.blob(plan_path)
        if not plan_blob.exists():
            raise IdentityError("백업 계획 객체가 없어 삭제 전 검증을 중단했습니다.", 409,
                                "BACKUP_DELETE_OBJECT_MISSING")
        plan_blob.reload()
        plan_bytes = plan_blob.download_as_bytes(if_generation_match=int(plan_blob.generation))
        if not hmac.compare_digest(M.sha256_hex(plan_bytes), run.get("plan_sha256") or ""):
            raise IdentityError("백업 계획 검증에 실패했습니다.", 409, "BACKUP_VERIFICATION_FAILED")
        run_generations = {}
        for kind in ("fragments", "media"):
            for row in run.get(kind) or []:
                if isinstance(row, dict) and isinstance(row.get("object"), str):
                    run_generations[row["object"]] = row.get("generation")

        manifest_blob = bucket.blob(manifest_path)
        manifest_blob.reload()
        paths = [(plan_path, str(plan_blob.generation or "")),
                 (manifest_path, str(manifest_blob.generation or ""))]
        paths.extend((row.get("object"), run_generations.get(row.get("object")))
                     for group in (manifest.get("fragments", []), manifest.get("media", []))
                     for row in group if isinstance(row, dict))
        unique = {}
        for path, generation in paths:
            if not isinstance(path, str) or not path.startswith(prefix):
                raise IdentityError("백업 manifest가 해당 실행의 경로만 가리키지 않아 삭제를 막았습니다.",
                                    409, "BACKUP_DELETE_PATH_INVALID")
            if path in unique:
                raise IdentityError("백업 manifest에 중복 객체가 있어 삭제를 막았습니다.",
                                    409, "BACKUP_DELETE_PATH_INVALID")
            blob = bucket.blob(path)
            if not blob.exists():
                if allow_missing:
                    continue
                raise IdentityError("백업 객체가 없어 삭제 전 검증을 중단했습니다.", 409,
                                    "BACKUP_DELETE_OBJECT_MISSING")
            blob.reload()
            current_generation = str(blob.generation or "")
            if not current_generation or (generation is not None and str(generation) != current_generation):
                raise IdentityError("백업 객체 세대가 바뀌어 삭제를 막았습니다.", 409,
                                    "BACKUP_DELETE_GENERATION_CHANGED")
            deadline = self._retention_object_deadline(blob)
            if deadline is None:
                raise IdentityError("저장소의 객체 보존 만료 시각을 확인할 수 없어 삭제를 막았습니다.",
                                    409, "BACKUP_STORAGE_RETENTION_UNKNOWN")
            if getattr(blob, "temporary_hold", False) or getattr(blob, "event_based_hold", False):
                raise IdentityError("저장소 객체 보류 상태가 있어 삭제할 수 없습니다.",
                                    409, "BACKUP_STORAGE_HOLD")
            unique[path] = {"object": path, "generation": current_generation,
                            "retain_until": datetime.fromtimestamp(deadline, timezone.utc).isoformat()}
        if not unique:
            raise IdentityError("삭제할 백업 객체를 찾을 수 없습니다.", 409, "BACKUP_DELETE_OBJECT_MISSING")
        return [unique[path] for path in sorted(unique)]

    def retention_review(self, actor):
        """List expired backups; this read-only operation never deletes anything."""
        owner_id = self._teacher(actor)
        policy_snap = self.db.collection(POLICY_COLLECTION).document(owner_id).get()
        policy = self._normalize_policy(policy_snap.to_dict() if policy_snap.exists else {}, owner_id)
        retention = policy.get("retention") or {}
        days = retention.get("days") if retention.get("status") == "confirmed" else None
        valid_days = type(days) is int and days >= 1 and bool(str(retention.get("basis") or "").strip())
        now = _now()
        candidates = []
        for snap in self.db.collection(RUN_COLLECTION).where("owner_id", "==", owner_id).stream():
            run_id = snap.id
            run = snap.to_dict() or {}
            if run.get("status") not in {RUN_COMPLETE, RUN_DELETING}:
                continue
            if run.get("deletion_status") == "complete":
                continue
            if not valid_days:
                continue
            completed_at = self._as_utc_datetime(run.get("completed_at") or run.get("created_at"))
            if completed_at is None:
                continue
            expires_at = completed_at + timedelta(days=days)
            if expires_at > now:
                continue
            item = {"run_id": run_id, "status": run.get("status"),
                    "completed_at": completed_at.isoformat(), "expired_at": expires_at.isoformat(),
                    "retention_days": days, "documents": int((run.get("counts") or {}).get("documents", 0)),
                    "media_objects": int((run.get("counts") or {}).get("media_objects", 0)),
                    "ready": False, "reason": None, "object_count": 0, "plan_sha256": None,
                    "blocked_until": None}
            if retention.get("manual_hold") is True:
                item["reason"] = "manual_hold"
                candidates.append(item)
                continue
            try:
                bucket = self._backup_bucket()
                objects = self._backup_expiry_objects(bucket, run, run_id)
            except IdentityError as error:
                item["reason"] = error.code
                candidates.append(item)
                continue
            except Exception:
                item["reason"] = "BACKUP_STORAGE_CHECK_FAILED"
                candidates.append(item)
                continue
            item["object_count"] = len(objects)
            item["blocked_until"] = max((entry["retain_until"] for entry in objects), default=None)
            item["plan_sha256"] = self._deletion_plan_hash(owner_id, run_id, run, policy, objects)
            if run.get("deletion_status") in {"deleting", "partial"}:
                previous_hash = run.get("deletion_plan_sha256")
                if (previous_hash != item["plan_sha256"]
                        or run.get("deletion_policy_revision") != policy.get("revision", 0)):
                    item["reason"] = "BACKUP_DELETE_POLICY_CHANGED"
                    candidates.append(item)
                    continue
            if retention.get("manual_hold") is True:
                item["reason"] = "manual_hold"
            elif any((self._as_utc_datetime(entry["retain_until"]) or now) > now for entry in objects):
                item["reason"] = "storage_retention_active"
            else:
                item["ready"] = True
                item["reason"] = "teacher_approval_required"
            candidates.append(item)
        candidates.sort(key=lambda item: item["expired_at"])
        return {"retention_status": retention.get("status", "undecided"),
                "retention_days": days, "policy_revision": int(policy.get("revision", 0)),
                "manual_hold": retention.get("manual_hold") is True,
                "configured": valid_days, "items": candidates,
                "automatic_deletion": False}

    def delete_expired_backup(self, actor, payload):
        """Delete one exact expired run after a teacher re-confirms its preview."""
        owner_id = self._teacher(actor)
        run_id = payload.get("run_id")
        if not isinstance(run_id, str) or not M.RUN_ID_RE.fullmatch(run_id):
            raise IdentityError("백업 실행 번호를 확인해 주세요.", 400, "BACKUP_REQUEST_INVALID")
        if payload.get("confirmed") is not True:
            raise IdentityError("백업별 삭제 확인이 필요합니다.", 400, "BACKUP_DELETE_CONFIRMATION_REQUIRED")
        review = self.retention_review(actor)
        candidate = next((item for item in review["items"] if item["run_id"] == run_id), None)
        if not candidate:
            raise IdentityError("만료된 본인 백업을 찾을 수 없습니다.", 404, "BACKUP_NOT_EXPIRED")
        if not candidate.get("ready"):
            raise IdentityError("현재 보존·저장소 조건에서는 이 백업을 삭제할 수 없습니다.",
                                409, candidate.get("reason") or "BACKUP_DELETE_BLOCKED")
        if not hmac.compare_digest(str(payload.get("plan_sha256") or ""), candidate["plan_sha256"]):
            raise IdentityError("미리보기 후 백업 또는 보존 설정이 바뀌었습니다. 다시 확인해 주세요.",
                                409, "BACKUP_DELETE_PREVIEW_CHANGED")

        ref = self.db.collection(RUN_COLLECTION).document(run_id)
        run = ref.get().to_dict() or {}
        if run.get("owner_id") != owner_id:
            raise IdentityError("본인 백업만 삭제할 수 있습니다.", 403, "BACKUP_ACCESS_DENIED")
        objects = self._backup_expiry_objects(self._backup_bucket(), run, run_id)
        plan_hash = self._deletion_plan_hash(owner_id, run_id, run, {
            "revision": review["policy_revision"], "retention": {"days": review["retention_days"]}}, objects)
        if not hmac.compare_digest(plan_hash, candidate["plan_sha256"]):
            raise IdentityError("삭제 대상 객체가 바뀌었습니다. 다시 검토해 주세요.", 409,
                                "BACKUP_DELETE_PREVIEW_CHANGED")
        now = _now()
        if run.get("deletion_status") not in {"deleting", "partial"}:
            ref.update({"status": RUN_DELETING, "deletion_status": "deleting",
                        "deletion_plan_sha256": plan_hash, "deletion_objects": objects,
                        "deletion_policy_revision": review["policy_revision"],
                        "deletion_retention_days": review["retention_days"],
                        "deletion_approved_by": owner_id, "deletion_approved_at": now,
                        "updated_at": now})
        try:
            bucket = self._backup_bucket()
            for entry in objects:
                blob = bucket.blob(entry["object"])
                if not blob.exists():
                    continue
                blob.reload()
                if str(blob.generation or "") != entry["generation"]:
                    raise IdentityError("삭제 직전 백업 객체 세대가 바뀌었습니다.", 409,
                                        "BACKUP_DELETE_GENERATION_CHANGED")
                deadline = self._retention_object_deadline(blob)
                if deadline is None or deadline > _now().timestamp():
                    raise IdentityError("Cloud Storage 보존 기간이 아직 끝나지 않았습니다.", 409,
                                        "BACKUP_STORAGE_RETENTION_ACTIVE")
                if getattr(blob, "temporary_hold", False) or getattr(blob, "event_based_hold", False):
                    raise IdentityError("Cloud Storage 보류 상태가 있어 삭제할 수 없습니다.", 409,
                                        "BACKUP_STORAGE_HOLD")
                blob.delete(if_generation_match=int(entry["generation"]))
        except Exception as error:
            ref.update({"status": RUN_DELETING, "deletion_status": "partial",
                        "deletion_error_code": getattr(error, "code", "BACKUP_DELETE_FAILED"),
                        "updated_at": _now()})
            if isinstance(error, IdentityError):
                raise
            raise IdentityError("일부 백업 객체 삭제가 끝나지 않았습니다. 상태를 확인하고 다시 시도해 주세요.",
                                503, "BACKUP_DELETE_PARTIAL") from error
        ref.update({"status": RUN_DELETED, "phase": "deleted", "deletion_status": "complete",
                    "deleted_by": owner_id, "deleted_at": _now(), "deletion_error_code": None,
                    "deletion_object_count": len(objects), "updated_at": _now()})
        return {"run_id": run_id, "status": "deleted", "deleted_objects": len(objects),
                "retention_days": review["retention_days"],
                "note": "Cloud Storage가 Soft Delete를 사용 중이면 제공자 보유 기간 동안 복구 가능 상태가 남을 수 있습니다."}

    def _run_summary(self, run, run_id):
        return {
            "run_id": run_id,
            "status": run.get("status"),
            "phase": run.get("phase"),
            "created_at": M._iso(run.get("created_at")),
            "completed_at": M._iso(run.get("completed_at")),
            "documents": int((run.get("counts") or {}).get("documents", 0)),
            "media_objects": int((run.get("counts") or {}).get("media_objects", 0)),
            "manifest_sha256": run.get("manifest_sha256"),
            "idempotency_key": run.get("idempotency_key"),
            "error_code": run.get("error_code"),
            "source": run.get("source"),
            "attempts": int(run.get("attempts", 0)),
            "deletion_status": run.get("deletion_status"),
            "deleted_at": M._iso(run.get("deleted_at")),
        }

    def _idempotency_key(self, payload):
        key = payload.get("idempotency_key")
        if isinstance(key, str) and key.strip():
            if len(key) > 200:
                raise IdentityError("백업 요청 키를 확인해 주세요.", 400, "BACKUP_REQUEST_INVALID")
            return key.strip()
        return "hour:" + _now().strftime("%Y%m%dT%H")

    @staticmethod
    def _run_id_for(owner_id, idempotency_key):
        return hashlib.sha256((owner_id + "|" + idempotency_key).encode("utf-8")).hexdigest()[:32]

    def _deadline(self, value, default):
        if value is None:
            return default
        try:
            seconds = int(value)
        except (TypeError, ValueError):
            raise IdentityError("백업 기한 값을 확인해 주세요.", 400, "BACKUP_REQUEST_INVALID")
        if seconds < 1 or seconds > 55:
            raise IdentityError("백업 기한은 1~55초 사이여야 합니다.", 400, "BACKUP_REQUEST_INVALID")
        return seconds

    def create_backup(self, actor, payload):
        payload = payload if isinstance(payload, dict) else {}
        owner_id = self._teacher(actor)
        policy = self.get_policy(actor)
        if not policy.get("schedulable"):
            raise IdentityError("백업 정책이 확정되지 않아 백업을 만들 수 없습니다.", 400, "BACKUP_POLICY_NOT_CONFIRMED")
        deadline = self._deadline(payload.get("deadline_seconds"), DEFAULT_USER_DEADLINE)
        idempotency_key = self._idempotency_key(payload)
        run_id = payload.get("run_id") or self._run_id_for(owner_id, idempotency_key)
        if not isinstance(run_id, str) or not M.RUN_ID_RE.match(run_id):
            raise IdentityError("백업 실행 번호를 확인해 주세요.", 400, "BACKUP_REQUEST_INVALID")
        return self._run_for_owner(owner_id, source="teacher", deadline=deadline, run_id=run_id,
                                   idempotency_key=idempotency_key)

    def _run_for_owner(self, owner_id, *, source, deadline, run_id, idempotency_key):
        uid, _teacher_row = self._teacher_uid(owner_id)
        ref = self.db.collection(RUN_COLLECTION).document(run_id)
        snap = ref.get()
        if snap.exists:
            run = snap.to_dict() or {}
            if run.get("owner_id") != owner_id:
                raise IdentityError("백업 실행 소유자가 일치하지 않습니다.", 403, "BACKUP_ACCESS_DENIED")
            if run.get("status") == RUN_COMPLETE:
                return self._progress(ref, RUN_COMPLETE)
            if run.get("status") == RUN_STALE:
                raise IdentityError("원본이 변경된 백업입니다. 새 요청 키로 다시 시작해 주세요.", 409, "BACKUP_STALE")
        else:
            document = {
                "id": run_id,
                "owner_id": owner_id,
                "teacher_uid": uid,
                "idempotency_key": idempotency_key,
                "source": source,
                "status": RUN_RUNNING,
                "phase": "plan",
                "cursor": {"task": 0, "chunk": 0, "media": 0, "verify": 0},
                "next_seq": 0,
                "fragments": [],
                "media": [],
                "counts": {"documents": 0, "media_objects": 0},
                "scope": {"collections": [], "excluded": [], "owned_classes": [], "granted_classes": [],
                          "runtime_collections": [], "storage_prefixes": dict(S.STORAGE_PREFIXES)},
                "consistency": {"mode": SNAPSHOT_MODE, "epoch": None, "touched": []},
                "plan_object": None,
                "plan_sha256": None,
                "manifest_object": None,
                "manifest_sha256": None,
                "created_at": _now(),
                "updated_at": _now(),
                "completed_at": None,
                "lease_expires_at": None,
                "attempts": 0,
                "resume_count": 0,
                "error_code": None,
            }
            try:
                ref.create(document)
            except Exception:
                if not ref.get().exists:
                    raise
        return self._advance_run(ref, owner_id, deadline)

    # ------------------------------------------------------------ run engine
    def _patch(self, ref, update):
        update = dict(update)
        update["updated_at"] = _now()
        ref.update(update)
        return ref.get().to_dict() or {}

    def _claim_lease(self, ref):
        now = _now()
        state = {"busy": False, "complete": False}

        @self.identity._transactional
        def claim(transaction):
            snap = ref.get(transaction=transaction)
            if not snap.exists:
                raise IdentityError("백업 실행을 찾을 수 없습니다.", 404, "BACKUP_RUN_NOT_FOUND")
            data = snap.to_dict() or {}
            if data.get("status") == RUN_COMPLETE:
                state["complete"] = True
                return
            lease = _timestamp(data.get("lease_expires_at"))
            if data.get("status") == RUN_RUNNING and lease and lease > time.time():
                state["busy"] = True
                return
            transaction.update(ref, {"lease_expires_at": now + timedelta(seconds=LEASE_SECONDS),
                                     "attempts": int(data.get("attempts", 0)) + 1})

        claim(self.db.transaction())
        if state["busy"]:
            raise IdentityError("다른 백업 작업이 진행 중입니다. 잠시 후 다시 시도해 주세요.", 409, "BACKUP_BUSY")
        return state["complete"]

    def _progress(self, ref, status):
        run = ref.get().to_dict() or {}
        effective = status or run.get("status")
        return {
            "run_id": ref.id,
            "status": effective,
            "phase": run.get("phase"),
            "documents": int((run.get("counts") or {}).get("documents", 0)),
            "media_objects": int((run.get("counts") or {}).get("media_objects", 0)),
            "manifest_sha256": run.get("manifest_sha256"),
            "error_code": run.get("error_code"),
            "resumable": effective == RUN_RUNNING,
        }

    def _advance_run(self, ref, owner_id, deadline):
        start = time.monotonic()
        if self._claim_lease(ref):
            return self._progress(ref, RUN_COMPLETE)
        try:
            while True:
                token = None
                try:
                    snap = ref.get()
                    run = snap.to_dict() or {}
                    consistency = run.get("consistency") or {}
                    epoch = consistency.get("epoch")
                    if consistency.get("mode") != SNAPSHOT_MODE:
                        raise IdentityError("기존 백업은 고정 시점을 보장하지 않습니다. 새 백업을 시작해 주세요.", 409,
                                            "BACKUP_SNAPSHOT_UNAVAILABLE")
                    if not epoch:
                        epoch = epoch_string(getattr(snap, "read_time", None))
                        self._patch(ref, {"consistency": {"mode": SNAPSHOT_MODE, "epoch": epoch, "touched": []}})
                    token = self._source_reader.set(SnapshotReader(self.db, epoch))
                    self._check_current_access(owner_id, run.get("scope", {}).get("owned_classes", []))
                    result = self._advance_loop(ref, owner_id, start, deadline)
                    break
                except IdentityError as error:
                    if error.code == "BACKUP_SNAPSHOT_EXPIRED" and self._restart_plan_snapshot(ref):
                        continue
                    raise
                finally:
                    if token is not None:
                        self._source_reader.reset(token)
        except IdentityError as error:
            self._mark_failed(ref, error.code)
            raise
        except Exception as error:
            phase = None
            try:
                phase = (ref.get().to_dict() or {}).get("phase")
            except Exception:
                pass
            _LOGGER.exception("Backup step failed run_id=%s phase=%s error_class=%s",
                              getattr(ref, "id", None), phase, type(error).__name__)
            # Not marked failed: release the lease so the next tick retries at once.
            try:
                ref.update({"lease_expires_at": None})
            except Exception:
                pass
            raise IdentityError("백업 단계를 처리하지 못했습니다. 잠시 후 다시 시도됩니다.", 503,
                                "BACKUP_STEP_FAILED") from error
        if result.get("status") == RUN_RUNNING:
            # Yield the lease so the same client (or a later scheduler tick) can
            # resume immediately; concurrent workers are still serialized by the
            # atomic transaction in _claim_lease.
            ref.update({"lease_expires_at": None})
        return result

    def _restart_plan_snapshot(self, ref):
        """Re-take the read time when a run expired before writing anything."""
        snap = ref.get()
        run = snap.to_dict() or {}
        consistency = run.get("consistency") or {}
        if run.get("status") != RUN_RUNNING or run.get("phase") != "plan":
            return False
        if (int((run.get("counts") or {}).get("documents", 0)) != 0 or consistency.get("touched")
                or run.get("plan_object") or run.get("plan_sha256") or run.get("fragments")):
            return False
        restarts = int(consistency.get("restarts") or 0)
        if restarts >= MAX_SNAPSHOT_RESTARTS:
            return False
        epoch = epoch_string(getattr(snap, "read_time", None))
        _LOGGER.warning("Backup plan snapshot expired; restarting run_id=%s restart=%d",
                        getattr(ref, "id", None), restarts + 1)
        self._patch(ref, {"consistency": {"mode": SNAPSHOT_MODE, "epoch": epoch, "touched": [],
                                          "restarts": restarts + 1}})
        return True

    def _advance_loop(self, ref, owner_id, start, deadline):
        plan_cache = None
        while True:
            self._source_reader.get().check_age()
            run = ref.get().to_dict() or {}
            if run.get("status") == RUN_STALE:
                return self._progress(ref, RUN_STALE)
            if time.monotonic() - start >= deadline:
                return self._progress(ref, RUN_RUNNING)
            phase = run.get("phase")
            if phase == "plan":
                plan_cache = self._build_plan(ref, run, owner_id)
                self._patch(ref, {"phase": "documents"})
            elif phase == "documents":
                plan_cache = plan_cache or self._load_plan(ref, run)
                if not self._advance_documents(ref, run, plan_cache, start, deadline):
                    return self._progress(ref, RUN_RUNNING)
                if (ref.get().to_dict() or {}).get("status") == RUN_STALE:
                    return self._progress(ref, RUN_STALE)
                self._patch(ref, {"phase": "media"})
            elif phase == "media":
                plan_cache = plan_cache or self._load_plan(ref, run)
                if not self._advance_media(ref, run, plan_cache, start, deadline):
                    return self._progress(ref, RUN_RUNNING)
                self._patch(ref, {"phase": "verify"})
            elif phase == "verify":
                if not self._advance_verify(ref, run, start, deadline):
                    return self._progress(ref, RUN_RUNNING)
                self._patch(ref, {"phase": "manifest"})
            elif phase == "manifest":
                self._finalize_manifest(ref)
                return self._progress(ref, RUN_COMPLETE)
            else:
                raise IdentityError("백업 실행 상태를 확인할 수 없습니다.", 503, "BACKUP_STATE_INVALID")

    def _mark_failed(self, ref, code):
        try:
            ref.update({"status": RUN_FAILED, "error_code": code or "BACKUP_FAILED",
                        "lease_expires_at": None, "updated_at": _now()})
        except Exception:
            pass

    # ------------------------------------------------------------------- plan
    def _where_in(self, collection, field, ids):
        snaps = []
        seen = set()
        for chunk in _in_chunks(ids, MAX_QUERY_CHUNK):
            reader = self._source_reader.get()
            rows = (reader.query(collection, field, "in", chunk) if reader is not None
                    else self.db.collection(collection).where(field, "in", chunk).stream())
            for snap in rows:
                if snap.id not in seen:
                    seen.add(snap.id)
                    snaps.append(snap)
        return snaps

    def _get_all(self, collection, ids):
        snaps = []
        for chunk in _in_chunks(ids, MAX_GET_CHUNK):
            reader = self._source_reader.get()
            if reader is not None:
                snaps.extend(reader.get_all(collection, chunk))
            else:
                refs = [self.db.collection(collection).document(item) for item in chunk]
                snaps.extend(self.db.get_all(refs))
        return snaps

    def _ids(self, collection, field, values):
        if not values:
            return []
        return [snap.id for snap in self._where_in(collection, field, values)]

    def _build_plan(self, ref, run, owner_id):
        S.validate_coverage()
        reader = self._source_reader.get()
        if reader is None:
            raise IdentityError("고정 시점 읽기가 필요합니다.", 503, "BACKUP_SNAPSHOT_UNAVAILABLE")
        epoch = reader.epoch
        teacher_snap = self._get_all("teachers", [owner_id])[0]
        teacher_row = teacher_snap.to_dict() or {}
        uid = teacher_row.get("uid")
        if not uid or teacher_row.get("active") is not True or self._teacher_uid(owner_id)[0] != uid:
            raise IdentityError("백업 계정 연결이 변경되었습니다.", 403, "BACKUP_ACCESS_CHANGED")
        owned_classes = sorted(self._ids("classes", "owner_id", [owner_id]))
        self._check_current_access(owner_id, owned_classes)
        # engineStates and serverGameStates documents each pin one private
        # Storage object (path, generation, SHA-256); both are planned the same way.
        state_sources = {collection: {} for collection in S.STATE_SOURCES}
        bodyless_state_documents = {}
        for collection, source_of in S.STATE_SOURCES.items():
            for row in self._where_in(collection, "class_id", owned_classes):
                try:
                    source = source_of(row.id, row.to_dict() or {})
                except S.ScopeError as error:
                    raise IdentityError("상태 저장본 정보가 올바르지 않습니다.", 503, error.code) from error
                if source is None:
                    # A pointer that never saved a body: the document alone is backed up.
                    bodyless_state_documents.setdefault(collection, []).append(row.id)
                    continue
                if source["bytes"] > M.MAX_ENGINE_STATE_BYTES:
                    raise IdentityError("상태 저장본이 백업 한도를 초과했습니다.", 413, "BACKUP_TOO_LARGE")
                state_sources[collection][row.id] = source
        bodyless_state_documents = {name: sorted(ids) for name, ids in bodyless_state_documents.items()}
        module_tasks = []
        external_module_documents = {}
        for collection in ("gameModules", "gameModuleBackups", "gameShares", "gameSubmissions"):
            owned_rows = list(self._where_in(collection, "owner_id", [owner_id]))
            if collection in {"gameModules", "gameModuleBackups"}:
                external_module_documents[collection] = sorted(row.id for row in owned_rows if _external_module_row(row.to_dict() or {}))
            sources = {row.id: self._module_package_source(collection, row.id, row.to_dict() or {})
                       for row in owned_rows if row.id not in external_module_documents.get(collection, [])}
            if sources:
                module_tasks.append({"collection": collection, "ids": sorted(sources), "sources": sources})
        teacher_grants = self._where_in("classTeacherGrants", "teacher_id", [owner_id])
        grant_classes = sorted({(g.to_dict() or {}).get("class_id") for g in teacher_grants
                                if (g.to_dict() or {}).get("class_id")})
        grant_targets = {row.id: {"owner_id": (row.to_dict() or {}).get("owner_id")}
                         for row in self._get_all("classes", grant_classes) if row.exists}
        granted_classes = sorted({
            (g.to_dict() or {}).get("class_id")
            for g in teacher_grants
            if (g.to_dict() or {}).get("revoked") is not True and (g.to_dict() or {}).get("class_id")
        })
        assignment_ids = sorted(self._ids("assignments", "class_id", owned_classes))
        version_ids = sorted(self._ids("answerVersions", "assignment_id", assignment_ids))
        media_ids = sorted(self._ids("answerMedia", "assignment_id", assignment_ids))
        inquiry_activity_ids = sorted(self._ids("inquiryActivities", "class_id", owned_classes))
        inquiry_group_ids = sorted(self._ids("inquiryGroups", "activity_id", inquiry_activity_ids))
        video_activity_ids = sorted(self._ids("videoActivities", "owner_id", [owner_id]))
        lesson_template_ids = sorted(self._ids("lessonTemplates", "created_by", [owner_id]))
        inquiry_file_rows = self._where_in("inquiryFiles", "class_id", owned_classes)
        inquiry_file_ids = sorted(row.id for row in inquiry_file_rows)
        inquiry_active_file_ids = sorted(
            row.id for row in inquiry_file_rows if (row.to_dict() or {}).get("status") == "active")
        showcase_media_rows = self._where_in("classShowcaseMedia", "class_id", owned_classes)
        showcase_media_ids = sorted(row.id for row in showcase_media_rows)
        showcase_active_media_ids = sorted(
            row.id for row in showcase_media_rows if (row.to_dict() or {}).get("status") == "active")
        attachment_ids = sorted(self._ids("attachments", "owner_id", [owner_id]))
        student_ids = sorted({
            (m.to_dict() or {}).get("student_id")
            for m in (self._where_in("classMemberships", "class_id", owned_classes) if owned_classes else [])
            if (m.to_dict() or {}).get("student_id")
        })
        student_uids = sorted({
            (row.to_dict() or {}).get("uid")
            for row in (self._get_all("students", student_ids) if student_ids else [])
            if (row.to_dict() or {}).get("uid")
        })

        for label, items in (("classes", owned_classes), ("assignments", assignment_ids),
                             ("answerVersions", version_ids), ("answerMedia", media_ids),
                             ("inquiryActivities", inquiry_activity_ids), ("inquiryGroups", inquiry_group_ids),
                             ("videoActivities", video_activity_ids), ("lessonTemplates", lesson_template_ids),
                             ("inquiryFiles", inquiry_file_ids),
                             ("classShowcaseMedia", showcase_media_ids),
                             ("attachments", attachment_ids), ("students", student_ids)):
            if len(items) > MAX_IDS_PER_SET:
                raise IdentityError(f"백업 대상({label})이 너무 많습니다.", 413, "BACKUP_TOO_LARGE")

        uid_mappings_ids = sorted({uid, *student_uids})
        id_sets = {
            S.DOC_OWNER: [owner_id],
            S.DOC_UID: uid_mappings_ids,
            S.DOC_TEACHER_UID: [uid],
            S.DOC_EMAIL: [_email_key(teacher_row.get("email", ""))],
            S.DOC_CLASS: owned_classes,
            S.DOC_STUDENT: student_ids,
            S.WHERE_TEACHER: [owner_id],
            S.WHERE_CLASS: owned_classes,
            S.WHERE_ASSIGNMENT: assignment_ids,
            S.WHERE_VERSION: version_ids,
            S.WHERE_MEDIA: media_ids,
            S.WHERE_STUDENT: student_ids,
            S.WHERE_ACTIVITY: inquiry_activity_ids,
            S.WHERE_GROUP: inquiry_group_ids,
            S.WHERE_VIDEO_ACTIVITY: video_activity_ids,
            S.WHERE_ATTACHMENT: attachment_ids,
            S.WHERE_TEMPLATE: lesson_template_ids,
        }
        tasks = []
        for rule in S.included_rules():
            for link, field in rule.links:
                ids = id_sets.get(link)
                if not ids:
                    continue
                tasks.append({"collection": rule.collection, "link": link, "field": field,
                              "ids": list(ids), "runtime": rule.runtime})
                if rule.collection == "classTeacherGrants" and link == S.WHERE_TEACHER:
                    tasks[-1]["exclude_owned_classes"] = owned_classes
        if len(tasks) > MAX_TASKS:
            raise IdentityError("백업 작업 수가 너무 많습니다.", 413, "BACKUP_TOO_LARGE")

        media_tasks = list(module_tasks)
        server_submissions = sorted(self._ids("serverGameSubmissions", "owner_id", [owner_id]))
        if server_submissions:
            media_tasks.append({"collection": "serverGameSubmissions", "ids": server_submissions})
        # Every game content share (published, withdrawn or hidden) keeps its JSON body;
        # the body is copied with the document, like a problem share keeps its package.
        game_content_shares = sorted(self._ids("gameContentShares", "owner_id", [owner_id]))
        if game_content_shares:
            media_tasks.append({"collection": "gameContentShares", "ids": game_content_shares})
        if attachment_ids:
            media_tasks.append({"collection": "attachments", "ids": list(attachment_ids)})
        if media_ids:
            media_tasks.append({"collection": "answerMedia", "ids": list(media_ids)})
        if inquiry_active_file_ids:
            media_tasks.append({"collection": "inquiryFiles", "ids": list(inquiry_active_file_ids)})
        if showcase_active_media_ids:
            media_tasks.append({"collection": "classShowcaseMedia", "ids": list(showcase_active_media_ids)})
        for collection, sources in state_sources.items():
            if sources:
                media_tasks.append({"collection": collection, "ids": sorted(sources), "sources": sources})
        if sum(len(task["ids"]) for task in media_tasks) > M.MAX_MEDIA_OBJECTS:
            raise IdentityError("백업 미디어 수가 한도를 초과했습니다.", 413, "BACKUP_TOO_LARGE")

        plan = {
            "schema": M.PLAN_SCHEMA,
            "run_id": ref.id,
            "owner_id": owner_id,
            "epoch": epoch,
            "teacher_uid": uid,
            "owned_classes": owned_classes,
            "granted_classes": granted_classes,
            "grant_targets": grant_targets,
            "student_ids": student_ids,
            "tasks": tasks,
            "media_tasks": media_tasks,
            "excluded": ([{"collection": rule.collection, "reason": rule.note} for rule in S.excluded_rules()]
                         + [dict(item) for item in S.DOCUMENT_EXCLUSIONS]),
            "shared_dependencies": [dict(item) for item in S.SHARED_DEPENDENCIES],
            "external_dependencies": [dict(item) for item in S.EXTERNAL_DEPENDENCIES],
            "external_module_documents": external_module_documents,
            "bodyless_state_documents": bodyless_state_documents,
            "runtime_collections": sorted({r.collection for r in S.included_rules() if r.runtime}),
            "storage_prefixes": dict(S.STORAGE_PREFIXES),
        }
        M.validate_plan(plan, ref.id)
        payload = M.canonical_bytes(plan)
        entry = self._write_object_once(self._backup_bucket(), M.plan_object_path(ref.id), payload, "application/json")
        scope = {
            "collections": [],
            "excluded": plan["excluded"],
            "owned_classes": owned_classes,
            "granted_classes": granted_classes,
            "grant_targets": grant_targets,
            "runtime_collections": plan["runtime_collections"],
            "storage_prefixes": plan["storage_prefixes"],
            "shared_dependencies": plan["shared_dependencies"],
            "external_dependencies": plan["external_dependencies"],
            "external_module_documents": plan["external_module_documents"],
            "bodyless_state_documents": plan["bodyless_state_documents"],
        }
        consistency = {"mode": SNAPSHOT_MODE, "epoch": epoch, "touched": []}
        restarts = int((run.get("consistency") or {}).get("restarts") or 0)
        if restarts:
            consistency["restarts"] = restarts
        self._patch(ref, {"plan_object": entry["object"], "plan_sha256": entry["sha256"], "scope": scope,
                          "consistency": consistency})
        return plan

    def _load_plan(self, ref, run):
        path = run.get("plan_object")
        if not path:
            raise IdentityError("백업 계획을 찾을 수 없습니다.", 503, "BACKUP_STATE_INVALID")
        data, _ = self._read_object(self._backup_bucket(), path)
        if not hmac.compare_digest(M.sha256_hex(data), run.get("plan_sha256") or ""):
            raise IdentityError("백업 계획 검증에 실패했습니다.", 503, "BACKUP_STATE_INVALID")
        plan = json.loads(data.decode("utf-8"))
        M.validate_plan(plan, ref.id)
        if plan.get("epoch") != self._source_reader.get().epoch:
            raise IdentityError("백업 계획의 읽기 시점이 다릅니다.", 503, "BACKUP_STATE_INVALID")
        return plan

    def _check_current_access(self, owner_id, class_ids):
        self._teacher_uid(owner_id)
        # Authorization uses live data; backup content always uses the pinned reader.
        for ids in _in_chunks(class_ids, MAX_GET_CHUNK):
            refs = [self.db.collection("classes").document(i) for i in ids]
            rows = list(self.db.get_all(refs))
            if len(rows) != len(ids) or any(not row.exists or (row.to_dict() or {}).get("owner_id") != owner_id
                                            for row in rows):
                raise IdentityError("백업 학급 소유 권한이 변경되었습니다.", 403, "BACKUP_ACCESS_CHANGED")

    def _records_for_ids(self, task, ids):
        link = task["link"]
        if link in {S.DOC_OWNER, S.DOC_UID, S.DOC_TEACHER_UID, S.DOC_EMAIL, S.DOC_CLASS, S.DOC_STUDENT}:
            snaps = self._get_all(task["collection"], ids)
        else:
            snaps = self._where_in(task["collection"], task["field"], ids)
        records = []
        for snap in snaps:
            if not snap.exists:
                continue
            if (snap.to_dict() or {}).get("class_id") in task.get("exclude_owned_classes", []):
                continue
            records.append({"id": snap.id, "data": M.encode_document(snap.to_dict() or {})})
        records.sort(key=lambda item: item["id"])
        return records

    @staticmethod
    def _change_token(data):
        return M.canonical_json(data.get("updated_at") or data.get("created_at") or "")

    def _fingerprint(self, records):
        return M.sha256_hex(M.canonical_bytes(sorted(records, key=lambda item: item["id"])))

    @staticmethod
    def _chunk_offsets(plan):
        offsets = []
        total = 0
        for task in plan["tasks"]:
            offsets.append(total)
            total += len(list(_in_chunks(task["ids"], MAX_QUERY_CHUNK))) if task.get("ids") else 0
        return offsets, total

    def _advance_documents(self, ref, run, plan, start, deadline):
        tasks = plan["tasks"]
        offsets, _total = self._chunk_offsets(plan)
        cursor = run.get("cursor") or {}
        task_index = int(cursor.get("task", 0))
        chunk_index = int(cursor.get("chunk", 0))
        fragments = {int(entry["seq"]): entry for entry in (run.get("fragments") or [])}
        epoch = (run.get("consistency") or {}).get("epoch")
        touched = list((run.get("consistency") or {}).get("touched") or [])

        while task_index < len(tasks):
            if time.monotonic() - start >= deadline:
                self._persist_documents(ref, task_index, chunk_index, cursor, fragments, epoch, touched)
                return False
            task = tasks[task_index]
            chunks = list(_in_chunks(task["ids"], MAX_QUERY_CHUNK)) if task.get("ids") else []
            if chunk_index >= len(chunks):
                task_index += 1
                chunk_index = 0
                continue
            seq = offsets[task_index] + chunk_index
            if seq not in fragments:
                records = self._records_for_ids(task, chunks[chunk_index])
                _fragment, payload = M.build_fragment(ref.id, seq, "documents", task["collection"], records,
                                                      created_at=plan["epoch"])
                entry = self._write_object_once(self._backup_bucket(), M.fragment_object_path(ref.id, seq), payload,
                                                "application/json")
                entry.update({"seq": seq, "collection": task["collection"], "kind": "documents", "count": len(records)})
                fragments[seq] = entry
                if self._fingerprint(self._records_for_ids(task, chunks[chunk_index])) != self._fingerprint(records):
                    touched.append({"collection": task["collection"], "detected_at": M._iso(_now())})
                    self._persist_documents(ref, task_index, chunk_index, cursor, fragments, epoch, touched)
                    self._patch(ref, {"status": RUN_STALE, "phase": "stale"})
                    return True
            chunk_index += 1
            self._persist_documents(ref, task_index, chunk_index, cursor, fragments, epoch, touched)
        return True

    def _persist_documents(self, ref, task_index, chunk_index, cursor, fragments, epoch, touched):
        ordered = [fragments[key] for key in sorted(fragments)]
        current = ref.get().to_dict() or {}
        media_objects = int((current.get("counts") or {}).get("media_objects", 0))
        consistency = {"mode": SNAPSHOT_MODE, "epoch": epoch, "touched": touched}
        restarts = int((current.get("consistency") or {}).get("restarts") or 0)
        if restarts:
            consistency["restarts"] = restarts
        self._patch(ref, {
            "cursor": {"task": task_index, "chunk": chunk_index,
                       "media": int(cursor.get("media", 0)), "verify": int(cursor.get("verify", 0))},
            "fragments": ordered, "next_seq": len(ordered),
            "counts": {"documents": sum(int(entry["count"]) for entry in ordered),
                       "media_objects": media_objects},
            "consistency": consistency,
        })

    def _advance_media(self, ref, run, plan, start, deadline):
        queue = []
        for task in plan.get("media_tasks") or []:
            for media_id in task["ids"]:
                queue.append((task["collection"], media_id, (task.get("sources") or {}).get(media_id)))
        media_map = {(entry["collection"], entry["id"]): entry for entry in (run.get("media") or [])}
        cursor = run.get("cursor") or {}
        media_cursor = int(cursor.get("media", 0))
        documents = int((run.get("counts") or {}).get("documents", 0))
        source = self._media_bucket()
        destination = self._backup_bucket()

        while media_cursor < len(queue):
            if time.monotonic() - start >= deadline:
                self._persist_media(ref, plan, media_cursor, cursor, media_map, documents)
                return False
            collection, media_id, checkpoint = queue[media_cursor]
            if (collection, media_id) not in media_map:
                if collection in {"gameModules", "gameModuleBackups", "gameShares", "gameSubmissions"}:
                    if checkpoint is None:
                        raise IdentityError("모듈 패키지 백업 계획이 올바르지 않습니다.", 503, "BACKUP_STATE_INVALID")
                    progress = (ref.get().to_dict() or {}).get("module_verification") or {}
                    verification_key = {"collection": collection, "id": media_id, "sha256": checkpoint["sha256"]}
                    file_cursor = progress.get("file", 0) if all(progress.get(k) == v for k, v in verification_key.items()) else 0

                    def save_file_cursor(position):
                        self._patch(ref, {"module_verification": {**verification_key, "file": position}})

                    verified = self._read_module_package(source, checkpoint, start=start, deadline=deadline,
                                                         cursor=file_cursor, on_progress=save_file_cursor)
                    if verified is None:
                        return False
                    raw, generation, package = verified
                    entry = self._write_object_once(destination, M.media_object_path(ref.id, collection, media_id),
                                                    raw, "application/zip")
                    entry.update({"id": media_id, "collection": collection, "source_object": checkpoint["object"],
                                  "source_generation": str(generation), "module_package": package})
                    media_map[(collection, media_id)] = entry
                    media_cursor += 1
                    self._persist_media(ref, plan, media_cursor, cursor, media_map, documents)
                    self._patch(ref, {"module_verification": None})
                    continue
                if collection in S.STATE_SOURCES:
                    if checkpoint is None:
                        raise IdentityError("엔진 백업 계획이 올바르지 않습니다.", 503, "BACKUP_STATE_INVALID")
                    raw = self._read_engine_checkpoint(source, checkpoint, S.STATE_OBJECT_ERRORS[collection])
                    entry = self._write_object_once(destination, M.media_object_path(ref.id, collection, media_id),
                                                    raw, "application/json")
                    entry.update({"id": media_id, "collection": collection,
                                  "source_object": checkpoint["object"], "source_generation": checkpoint["generation"]})
                    media_map[(collection, media_id)] = entry
                    media_cursor += 1
                    self._persist_media(ref, plan, media_cursor, cursor, media_map, documents)
                    continue
                # Metadata is also read at the run's Firestore epoch. A live
                # metadata change must not bless replacement Storage bytes.
                rows = self._get_all(collection, [media_id])
                if len(rows) != 1 or not rows[0].exists:
                    raise IdentityError("참조된 백업 미디어 정보를 찾을 수 없습니다.", 503, "BACKUP_MEDIA_UNAVAILABLE")
                raw, generation = self._read_referenced_media(source, collection, media_id, rows[0].to_dict() or {})
                entry = self._write_object_once(destination, M.media_object_path(ref.id, collection, media_id), raw,
                                                "application/octet-stream")
                entry.update({"id": media_id, "collection": collection, "source_generation": str(generation)})
                media_map[(collection, media_id)] = entry
            media_cursor += 1
            self._persist_media(ref, plan, media_cursor, cursor, media_map, documents)
        return True

    @staticmethod
    def _module_package_source(collection, ident, row):
        """Use the runtime's immutable path contract, after strict identity checks.

        ``install_id`` selects the Storage path and backup document; the ZIP's
        internal manifest id remains ``module_id`` (the source game id). Legacy
        rows lack the split fields, so their document id is used for both.
        """
        if collection not in {"gameModules", "gameModuleBackups", "gameShares", "gameSubmissions"}:
            raise IdentityError("기존 모듈 패키지는 소유권·불변 버전 경로를 운영자가 확인해야 합니다.", 409,
                                "BACKUP_MODULE_PACKAGE_OPERATOR_REVIEW")
        version = row.get("version")
        package_hash = row.get("package_hash")
        row_id = row.get("id")
        if (not isinstance(row_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", row_id)
                or not isinstance(version, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}", version)
                or row.get("is_builtin") is True
                or not isinstance(package_hash, str) or not M.SHA256_RE.fullmatch(package_hash)):
            raise IdentityError("기존 모듈 패키지는 소유권·불변 버전 경로를 운영자가 확인해야 합니다.", 409,
                                "BACKUP_MODULE_PACKAGE_OPERATOR_REVIEW")
        if collection == "gameSubmissions":
            if (row.get("storage_layout") != "submission-archive-v1" or ident != row_id
                    or not isinstance(row.get("source_module_id"), str)
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", row["source_module_id"])):
                raise IdentityError("게임 제출물 패키지의 소유권·경로를 운영자가 확인해야 합니다.", 409,
                                    "BACKUP_MODULE_PACKAGE_OPERATOR_REVIEW")
            prefix = f"game-submissions/{ident}/{package_hash}/"
            object_path = prefix + "package.zip"
            if (row.get("storage_prefix") != prefix
                    or row.get("archive_object") != object_path):
                raise IdentityError("게임 제출물 패키지 경로가 기록과 다릅니다.", 409,
                                    "BACKUP_MODULE_PACKAGE_OPERATOR_REVIEW")
            return {"module_id": row["source_module_id"], "version": version, "prefix": prefix,
                    "object": object_path, "sha256": package_hash,
                    "entry_file": row.get("entry_file") or "index.html",
                    "submission_id": ident, "archive_only": True, "media_id": ident}
        if collection == "gameShares":
            if (row.get("storage_layout") != "share-archive-v1" or ident != row_id
                    or not isinstance(row.get("source_module_id"), str)
                    or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", row["source_module_id"])):
                raise IdentityError("공유 게임 스냅샷의 소유권·경로를 운영자가 확인해야 합니다.", 409,
                                    "BACKUP_MODULE_PACKAGE_OPERATOR_REVIEW")
            prefix = f"game-shares/{ident}/{package_hash}/"
            object_path = prefix + "package.zip"
            if (row.get("storage_prefix") not in (None, prefix)
                    or row.get("archive_object") not in (None, object_path)):
                raise IdentityError("공유 게임 스냅샷 경로가 기록과 다릅니다.", 409,
                                    "BACKUP_MODULE_PACKAGE_OPERATOR_REVIEW")
            return {"module_id": row["source_module_id"], "version": version, "prefix": prefix,
                    "object": object_path, "sha256": package_hash,
                    "entry_file": row.get("entry_file") or "index.html",
                    "share_id": ident, "archive_only": True, "media_id": ident}
        install_id = row.get("install_id") or row_id
        shared_from = row.get("shared_from") if isinstance(row.get("shared_from"), dict) else {}
        source_module_id = row.get("source_module_id") or shared_from.get("source_module_id") or row_id
        if (not isinstance(install_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", install_id)
                or not isinstance(source_module_id, str)
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", source_module_id)
                or row.get("storage_layout") != "versioned"
                or ident != (install_id if collection == "gameModules"
                             else install_id + "__" + version)):
            raise IdentityError("기존 모듈 패키지는 소유권·불변 버전 경로를 운영자가 확인해야 합니다.", 409,
                                "BACKUP_MODULE_PACKAGE_OPERATOR_REVIEW")
        from .game_service import _module_storage_prefix
        prefix = _module_storage_prefix(install_id, row)
        return {"module_id": source_module_id, "install_id": install_id,
                "media_id": ident, "version": version, "prefix": prefix,
                "object": prefix + "__package.zip", "sha256": package_hash,
                "entry_file": row.get("entry_file") or "index.html"}

    @staticmethod
    def _module_archive_index(raw, source):
        """Bound and validate ZIP paths without extracting to the local filesystem."""
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            infos = archive.infolist()
            if len(infos) > M.MAX_MODULE_FILES:
                raise ValueError("module ZIP contains too many entries")
            files = []
            seen = set()
            unpacked = 0
            for info in infos:
                path = info.filename.replace("\\", "/")
                parts = path.rstrip("/").split("/")
                mode = info.external_attr >> 16
                if (not path or path.startswith("/") or any(part in {"", ".", ".."} or ":" in part for part in parts)
                        or any(ord(char) < 32 for char in path) or stat.S_ISLNK(mode) or info.flag_bits & 1):
                    raise ValueError("unsafe module ZIP entry")
                if info.is_dir():
                    continue
                if path == "__package.zip" or path in seen:
                    raise ValueError("duplicate or reserved module ZIP path")
                seen.add(path)
                unpacked += info.file_size
                if unpacked > M.MAX_MODULE_UNPACKED_BYTES:
                    raise ValueError("module ZIP expands beyond the backup limit")
                files.append({"path": path, "zip_name": info.filename, "bytes": info.file_size})
            if source["entry_file"] not in seen or "manifest.json" not in seen:
                raise ValueError("module ZIP entry point or manifest missing")
            manifest_info = next(item for item in files if item["path"] == "manifest.json")
            if manifest_info["bytes"] > M.MAX_MANIFEST_BYTES:
                raise ValueError("module package manifest too large")
            manifest = json.loads(archive.read(manifest_info["zip_name"]).decode("utf-8"))
            runtime = manifest.get("runtime") or {}
            if (manifest.get("id") != source["module_id"] or manifest.get("version") != source["version"]
                    or runtime.get("entry_file", "index.html") != source["entry_file"]):
                raise ValueError("module ZIP identity differs from the pinned metadata")
            return {"files": files, "unpacked_bytes": unpacked}

    @classmethod
    def _read_module_package(cls, bucket, source, *, start=None, deadline=None, cursor=0, on_progress=None):
        """Keep the original ZIP and prove it reconstructs every live version blob.

        Each serving file is compared with its ZIP member at a pinned Storage
        generation. Extra or missing objects fail closed. One verified archive
        then preserves the exact bytes and relative paths of all those files.
        """
        try:
            blob = bucket.blob(source["object"])
            blob.reload()
            size = blob.size
            generation = int(blob.generation)
            if type(size) is not int or size < 1 or generation < 1:
                raise ValueError("module ZIP storage metadata missing")
            if size > M.MAX_MODULE_PACKAGE_BYTES:
                raise IdentityError("모듈 ZIP이 백업 용량 한도를 초과했습니다.", 413, "BACKUP_TOO_LARGE")
            raw = blob.download_as_bytes(if_generation_match=generation, raw_download=True)
            if len(raw) != size or not hmac.compare_digest(M.sha256_hex(raw), source["sha256"]):
                raise ValueError("module ZIP hash differs from the pinned package_hash")
            index = cls._module_archive_index(raw, source)
            if type(cursor) is not int or not 0 <= cursor <= len(index["files"]):
                raise ValueError("module package verification cursor invalid")
            if source.get("archive_only"):
                expected_names = {source["object"]}
            else:
                expected_names = {source["prefix"] + item["path"] for item in index["files"]} | {source["object"]}
            actual_names = {item.name for item in bucket.list_blobs(prefix=source["prefix"],
                                                                  max_results=M.MAX_MODULE_FILES + 2)}
            if actual_names != expected_names:
                raise ValueError("module version contains missing or untracked package files")
            if not source.get("archive_only"):
                with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                    for position in range(cursor, len(index["files"])):
                        if start is not None and time.monotonic() - start >= deadline:
                            if on_progress:
                                on_progress(position)
                            return None
                        item = index["files"][position]
                        expected = archive.read(item["zip_name"])
                        stored = bucket.blob(source["prefix"] + item["path"])
                        stored.reload()
                        file_generation = int(stored.generation)
                        if stored.size != item["bytes"] or len(expected) != item["bytes"] or file_generation < 1:
                            raise ValueError("module serving file size mismatch")
                        saved = stored.download_as_bytes(if_generation_match=file_generation, raw_download=True)
                        if not hmac.compare_digest(M.sha256_hex(saved), M.sha256_hex(expected)):
                            raise ValueError("module serving file differs from its immutable ZIP")
                        if on_progress and (position + 1) % 20 == 0:
                            on_progress(position + 1)
            package = {key: source[key] for key in ("module_id", "version", "prefix", "entry_file")}
            package.update(files=len(index["files"]), unpacked_bytes=index["unpacked_bytes"])
            if source.get("install_id"):
                package["install_id"] = source["install_id"]
            if source.get("share_id"):
                package["share_id"] = source["share_id"]
            if source.get("submission_id"):
                package["submission_id"] = source["submission_id"]
            return raw, generation, package
        except IdentityError:
            raise
        except Exception as error:
            raise IdentityError("모듈 패키지 원본 ZIP·실행 파일 검증에 실패했습니다.", 503,
                                "BACKUP_MODULE_PACKAGE_UNAVAILABLE") from error

    @staticmethod
    def _read_referenced_media(bucket, collection, media_id, row):
        """Read required media once at a known generation; never skip a missing object."""
        try:
            if collection not in {"attachments", "answerMedia", "inquiryFiles", "serverGameSubmissions",
                                  "classShowcaseMedia", "gameContentShares"}:
                raise ValueError("unknown media family")
            if collection == "gameContentShares":
                # game-content-shares/<share id>/<content sha256>.json, pinned by generation.
                digest = row.get("content_sha256", "")
                if (not isinstance(digest, str) or not M.SHA256_RE.fullmatch(digest)
                        or not re.fullmatch(r"[0-9a-f]{64}", media_id)):
                    raise ValueError("invalid game content share identity")
                path = f"{S.STORAGE_PREFIXES[collection]}{media_id}/{digest}.json"
                if row.get("object") != path:
                    raise ValueError("game content share points outside the expected object")
                row = {"storage_generation": row.get("generation"), "byte_size": row.get("bytes"),
                       "sha256": digest}
            elif collection == "serverGameSubmissions":
                digest = row.get("package_hash", "")
                if not M.SHA256_RE.fullmatch(digest) or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", media_id):
                    raise ValueError("invalid quarantined archive identity")
                path = f"server-game-quarantine/{media_id}/{digest}/package.zip"
                row = {**row, "storage_generation": row.get("archive_generation"),
                       "byte_size": row.get("package_bytes"), "sha256": digest}
            else:
                path = S.STORAGE_PREFIXES[collection] + media_id
            if row.get("storage_path") is not None and row["storage_path"] != path:
                raise ValueError("media metadata points outside the expected object")
            recorded_generation = row.get("storage_generation", row.get("generation"))
            if recorded_generation is not None:
                if (isinstance(recorded_generation, bool)
                        or not re.fullmatch(r"[1-9][0-9]*", str(recorded_generation))):
                    raise ValueError("invalid recorded media generation")
                blob = bucket.blob(path, generation=int(recorded_generation))
            else:
                blob = bucket.blob(path)
            if not blob.exists():
                raise ValueError("referenced media object missing")
            blob.reload()
            generation = int(blob.generation)
            size = blob.size
            if generation < 1 or type(size) is not int or size < 0:
                raise ValueError("media storage metadata missing")
            if recorded_generation is not None and generation != int(recorded_generation):
                raise ValueError("media generation differs from the pinned document")
            limit = (M.MAX_MODULE_PACKAGE_BYTES if collection in {"serverGameSubmissions", "classShowcaseMedia"}
                     else M.MAX_MEDIA_OBJECT_BYTES)
            if size > limit:
                raise IdentityError("미디어 파일이 백업 한도를 초과했습니다.", 413, "BACKUP_TOO_LARGE")
            for field in ("byte_size", "bytes", "file_size"):
                expected_size = row.get(field)
                if expected_size is not None and (type(expected_size) is not int or expected_size != size):
                    raise ValueError("media size differs from the pinned document")
            expected_hash = row.get("sha256")
            if expected_hash is not None and (not isinstance(expected_hash, str)
                                               or not M.SHA256_RE.fullmatch(expected_hash.lower())):
                raise ValueError("invalid media checksum metadata")
            raw = blob.download_as_bytes(if_generation_match=generation, raw_download=True)
            if len(raw) != size or (expected_hash is not None
                                   and not hmac.compare_digest(M.sha256_hex(raw), expected_hash.lower())):
                raise ValueError("media content differs from the verified source metadata")
            return raw, generation
        except IdentityError:
            raise
        except Exception as error:
            raise IdentityError("참조된 백업 미디어의 세대·크기·해시 검증에 실패했습니다.", 503,
                                "BACKUP_MEDIA_UNAVAILABLE") from error

    @staticmethod
    def _read_engine_checkpoint(bucket, checkpoint, code="BACKUP_ENGINE_STATE_UNAVAILABLE"):
        """Read the exact object version named by the pinned Firestore document."""
        try:
            generation = int(checkpoint["generation"])
            blob = bucket.blob(checkpoint["object"], generation=generation)
            blob.reload()
            if str(blob.generation) != checkpoint["generation"]:
                raise ValueError("checkpoint generation mismatch")
            if blob.size != checkpoint["bytes"] or blob.size > M.MAX_ENGINE_STATE_BYTES:
                raise ValueError("checkpoint size mismatch")
            raw = blob.download_as_bytes(if_generation_match=generation, raw_download=True)
            if len(raw) != checkpoint["bytes"] or not hmac.compare_digest(M.sha256_hex(raw), checkpoint["sha256"]):
                raise ValueError("checkpoint checksum mismatch")
            return raw
        except Exception as error:
            raise IdentityError("엔진 체크포인트 원본 세대·크기·해시 검증에 실패했습니다.", 503,
                                code) from error

    def _persist_media(self, ref, plan, media_cursor, cursor, media_map, documents):
        ordered = sorted(media_map.values(), key=lambda entry: (entry["collection"], entry["id"]))
        if sum(entry["bytes"] for entry in ordered) > M.MAX_RUN_MEDIA_BYTES:
            raise IdentityError("백업 미디어 총 용량이 한도를 초과했습니다.", 413, "BACKUP_TOO_LARGE")
        if sum(entry.get("module_package", {}).get("unpacked_bytes", 0) for entry in ordered) > M.MAX_RUN_MEDIA_BYTES:
            raise IdentityError("모듈 복원 파일 총 용량이 한도를 초과했습니다.", 413, "BACKUP_TOO_LARGE")
        self._patch(ref, {"media": ordered,
                          "counts": {"documents": documents, "media_objects": len(ordered)},
                          "cursor": {"task": len(plan["tasks"]), "chunk": 0, "media": media_cursor,
                                     "verify": int(cursor.get("verify", 0))}})

    def _advance_verify(self, ref, run, start, deadline):
        entries = []
        for entry in run.get("fragments") or []:
            entries.append(("fragment", entry))
        for entry in run.get("media") or []:
            entries.append(("media", entry))
        verify_cursor = int((run.get("cursor") or {}).get("verify", 0))
        bucket = self._backup_bucket()
        while verify_cursor < len(entries):
            if time.monotonic() - start >= deadline:
                self._patch(ref, {"cursor": {"task": int((run.get("cursor") or {}).get("task", 0)),
                                             "chunk": int((run.get("cursor") or {}).get("chunk", 0)),
                                             "media": int((run.get("cursor") or {}).get("media", 0)),
                                             "verify": verify_cursor}})
                return False
            kind, entry = entries[verify_cursor]
            data, blob = self._read_object(bucket, entry["object"])
            if blob.size != entry["bytes"] or not hmac.compare_digest(M.sha256_hex(data), entry["sha256"]):
                raise IdentityError("백업 조각 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED")
            verify_cursor += 1
            self._patch(ref, {"cursor": {"task": int((run.get("cursor") or {}).get("task", 0)),
                                         "chunk": int((run.get("cursor") or {}).get("chunk", 0)),
                                         "media": int((run.get("cursor") or {}).get("media", 0)),
                                         "verify": verify_cursor}})
        return True

    def _finalize_manifest(self, ref):
        run = ref.get().to_dict() or {}
        self._source_reader.get().check_age()
        self._check_current_access(run["owner_id"], run.get("scope", {}).get("owned_classes", []))
        consistency = run.get("consistency") or {"mode": "read_once_and_reverify", "epoch": None, "touched": []}
        fragments = sorted(run.get("fragments") or [], key=lambda entry: int(entry["seq"]))
        media = sorted(run.get("media") or [], key=lambda entry: (entry["collection"], entry["id"]))
        counts_by_collection = {}
        for entry in fragments:
            counts_by_collection[entry["collection"]] = counts_by_collection.get(entry["collection"], 0) + int(entry["count"])
        scope = dict(run.get("scope") or {})
        scope["collections"] = sorted(
            ({"collection": name, "expected_documents": count} for name, count in counts_by_collection.items()),
            key=lambda item: item["collection"])
        manifest = M.build_manifest(ref.id, run["owner_id"], fragments, media,
                                    scope, consistency, run.get("created_at"), _now())
        M.validate_manifest(manifest)
        payload = M.canonical_bytes(manifest)
        entry = self._write_object_once(self._backup_bucket(), M.manifest_object_path(ref.id), payload,
                                        "application/json")
        self._patch(ref, {"manifest_object": entry["object"], "manifest_sha256": entry["sha256"],
                          "status": RUN_COMPLETE, "phase": "done", "completed_at": _now(), "lease_expires_at": None})

    # ------------------------------------------------------------- scheduling
    def run_lesson_backup(self, actor, lesson_id, *, deadline_seconds=3):
        """Advance a durable lesson-close request without reopening the lesson."""
        owner_id = self._teacher(actor)
        if not isinstance(lesson_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", lesson_id):
            raise IdentityError("수업 ID를 확인해 주세요.", 400, "BACKUP_REQUEST_INVALID")
        ref = self.db.collection("lessons").document(lesson_id)
        lesson = ref.get().to_dict() or {}
        room = self.db.collection("classes").document(str(lesson.get("class_id") or "missing")).get().to_dict() or {}
        if lesson.get("teacher_id") != owner_id or room.get("owner_id") != owner_id:
            raise IdentityError("본인 수업의 백업만 진행할 수 있습니다.", 403, "BACKUP_ACCESS_DENIED")
        result = {"backup": lesson.get("backup_state", "not_created"),
                  "backup_run_id": lesson.get("backup_run_id"),
                  "backup_error": lesson.get("backup_error"),
                  "backup_pending": lesson.get("backup_pending") is True}
        if not lesson.get("closed_at") or lesson.get("backup_pending") is not True:
            return result
        policy = self.get_policy(actor)
        if not policy.get("schedulable") or policy.get("backup_on_lesson_close") is not True:
            return {**result, "backup_error": "BACKUP_POLICY_NOT_CONFIRMED"}
        if self.settings.onboarding_required:
            from .account_setup import AccountSetupService
            AccountSetupService(self.identity).require_owners([owner_id])
        if (_timestamp(lesson.get("backup_retry_after")) or 0) > time.time():
            return result
        key = "lesson-close:" + lesson_id
        run_id = self._run_id_for(owner_id, key)
        state, error_code, pending = "pending", None, True
        try:
            progress = self._run_for_owner(owner_id, source="lesson-close",
                                           deadline=self._deadline(deadline_seconds, 3),
                                           run_id=run_id, idempotency_key=key)
            if progress.get("status") == RUN_COMPLETE:
                state, pending = "saved", False
            elif progress.get("status") == RUN_STALE:
                state, pending, error_code = "failed", False, "BACKUP_STALE"
        except IdentityError as error:
            state, error_code = "failed", error.code
            pending = error.status >= 500 or error.code == "BACKUP_BUSY"
        except Exception:
            state, error_code = "failed", "BACKUP_UNAVAILABLE"

        @self.identity._transactional
        def record(tx):
            current = ref.get(transaction=tx).to_dict() or {}
            run = self.db.collection(RUN_COLLECTION).document(run_id).get(transaction=tx).to_dict() or {}
            # A concurrent worker can complete between our request and this
            # write. The ledger wins; never regress a completed status.
            effective_state, effective_pending, effective_error = state, pending, error_code
            if current.get("backup_state") == "saved" or (run.get("owner_id") == owner_id and run.get("status") == RUN_COMPLETE):
                effective_state, effective_pending, effective_error = "saved", False, None
            attempts = int(current.get("backup_attempts", 0)) + 1
            retry_after = (_now() + timedelta(seconds=min(900, 30 * 2 ** min(attempts - 1, 5)))) if effective_error and effective_pending else None
            tx.update(ref, {"backup_state": effective_state, "backup_pending": effective_pending,
                            "backup_run_id": run_id, "backup_error": effective_error,
                            "backup_attempts": attempts, "backup_retry_after": retry_after,
                            "backup_updated_at": _now()})
            return {"backup": effective_state, "backup_pending": effective_pending,
                    "backup_run_id": run_id, "backup_error": effective_error}
        return record(self.db.transaction())

    def run_due(self, *, deadline_seconds=DEFAULT_OPERATOR_DEADLINE):
        """Operator-only: advance at most one run per teacher's own local period.

        The global scheduler tick is unchanged and runs at least hourly. For each
        enabled policy this rechecks the *current* policy and dispatches only when
        the teacher's own cadence (daily/weekly), timezone and time-of-day say the
        local period is due. Retries in the same period reuse the identical run id
        and resume the same unfinished run; a completed run is skipped. An expired
        snapshot fails closed under the same period key rather than starting
        another snapshot and claiming success.
        """
        try:
            deadline = int(deadline_seconds)
        except (TypeError, ValueError):
            raise IdentityError("정기 실행 기한을 확인해 주세요.", 400, "BACKUP_REQUEST_INVALID")
        deadline = max(1, min(deadline, 55))
        start = time.monotonic()
        started = []
        skipped = []
        lesson_results = []
        # These requests are independent of the teacher's daily/weekly clock.
        # Only outstanding lessons are scanned; completion removes the queue flag.
        for snap in self.db.collection("lessons").where("backup_pending", "==", True).stream():
            remaining = int(deadline - (time.monotonic() - start))
            if remaining < 3:
                break
            row = snap.to_dict() or {}
            try:
                result = self.run_lesson_backup({"id": row.get("teacher_id"), "role": "teacher"},
                                                snap.id, deadline_seconds=min(remaining, 10))
                lesson_results.append({"lesson_id": snap.id, **result})
            except Exception as error:
                lesson_results.append({"lesson_id": snap.id, "backup": "pending",
                                       "backup_error": getattr(error, "code", "BACKUP_UNAVAILABLE")})
        for snap in self.db.collection(POLICY_COLLECTION).where("enabled", "==", True).stream():
            run_id = None
            try:
                owner_id = snap.id
                if int(deadline - (time.monotonic() - start)) < 3:
                    skipped.append({"owner_id": owner_id, "reason": "deadline"})
                    break
                # The listing may be older than a withdrawal/deletion. Gate every
                # tick with the current policy, including retries of existing runs.
                current = self.db.collection(POLICY_COLLECTION).document(owner_id).get()
                policy = self._normalize_policy(current.to_dict() or {}, owner_id)
                if not policy.get("schedulable"):
                    skipped.append({"owner_id": owner_id, "reason": "policy_not_confirmed"})
                    continue
                due, idempotency_key = self._due_period(policy["schedule"])
                if not due:
                    skipped.append({"owner_id": owner_id, "reason": "not_due"})
                    continue
                try:
                    self._teacher_uid(owner_id)
                except IdentityError as error:
                    skipped.append({"owner_id": owner_id, "reason": error.code})
                    continue
                if self.settings.onboarding_required:
                    try:
                        from .account_setup import AccountSetupService
                        AccountSetupService(self.identity).require_owners([owner_id])
                    except IdentityError:
                        skipped.append({"owner_id": owner_id, "reason": "school_confirmation_withdrawn"})
                        continue
                remaining = int(deadline - (time.monotonic() - start))
                if remaining < 3:
                    skipped.append({"owner_id": owner_id, "reason": "deadline"})
                    break
                # Re-read after account/school gates and immediately before deriving
                # the run key. A policy change during those checks must stop dispatch.
                latest = self.db.collection(POLICY_COLLECTION).document(owner_id).get()
                if not latest.exists:
                    skipped.append({"owner_id": owner_id, "reason": "policy_not_confirmed"})
                    continue
                latest_policy = self._normalize_policy(latest.to_dict() or {}, owner_id)
                if not latest_policy.get("schedulable"):
                    skipped.append({"owner_id": owner_id, "reason": "policy_not_confirmed"})
                    continue
                latest_due, latest_key = self._due_period(latest_policy["schedule"])
                if not latest_due:
                    skipped.append({"owner_id": owner_id, "reason": "not_due"})
                    continue
                if latest_key != idempotency_key:
                    skipped.append({"owner_id": owner_id, "reason": "policy_changed"})
                    continue
                policy = latest_policy
                run_id = self._run_id_for(owner_id, idempotency_key)
                existing = self.db.collection(RUN_COLLECTION).document(run_id).get()
                previous = existing.to_dict() or {}
                if previous.get("owner_id") == owner_id and previous.get("status") == RUN_COMPLETE:
                    skipped.append({"owner_id": owner_id, "run_id": run_id, "reason": "already_complete"})
                    continue
                try:
                    started.append(self._run_for_owner(owner_id, source="scheduler", deadline=remaining,
                                                       run_id=run_id, idempotency_key=idempotency_key))
                except IdentityError as error:
                    skipped.append({"owner_id": owner_id, "reason": error.code})
            except Exception as error:
                if isinstance(error, IdentityError):
                    code = error.code
                else:
                    code = "BACKUP_UNAVAILABLE"
                    _LOGGER.exception("Scheduled backup failed owner_id=%s run_id=%s error_class=%s",
                                      owner_id, run_id, type(error).__name__)
                skipped.append({"owner_id": owner_id, "run_id": run_id, "reason": code})
        return {"started": len(started), "runs": started, "skipped": skipped,
                "lesson_backups": lesson_results}

    # ---------------------------------------------------------------- restore
    def _load_completed_run(self, owner_id, run_id):
        if not isinstance(run_id, str) or not M.RUN_ID_RE.match(run_id):
            raise IdentityError("백업 실행 번호를 확인해 주세요.", 400, "BACKUP_REQUEST_INVALID")
        snap = self.db.collection(RUN_COLLECTION).document(run_id).get()
        if not snap.exists:
            raise IdentityError("백업을 찾을 수 없습니다.", 404, "BACKUP_NOT_FOUND")
        run = snap.to_dict() or {}
        if run.get("owner_id") != owner_id:
            raise IdentityError("본인 소유의 완료된 백업만 확인할 수 있습니다.", 403, "BACKUP_ACCESS_DENIED")
        if run.get("status") != RUN_COMPLETE:
            raise IdentityError("완료된 백업만 복구 계획을 만들 수 있습니다.", 409, "BACKUP_NOT_COMPLETE")
        return run

    def _load_manifest(self, run):
        path = run.get("manifest_object")
        if not path:
            raise IdentityError("백업 manifest를 찾을 수 없습니다.", 503, "BACKUP_STATE_INVALID")
        data, _ = self._read_object(self._backup_bucket(), path)
        if not hmac.compare_digest(M.sha256_hex(data), run.get("manifest_sha256") or ""):
            raise IdentityError("백업 manifest 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED")
        manifest = json.loads(data.decode("utf-8"))
        M.validate_manifest(manifest)
        if manifest.get("owner_id") != run.get("owner_id"):
            raise IdentityError("백업 소유 정보가 일치하지 않습니다.", 409, "BACKUP_ACCESS_DENIED")
        return manifest

    def _verify_manifest_objects(self, manifest, deep):
        bucket = self._backup_bucket()
        report = {"fragments_checked": 0, "media_checked": 0, "hash_verified": deep, "missing": [], "mismatched": []}
        for entry in manifest.get("fragments", []):
            blob = bucket.blob(entry["object"])
            if not blob.exists():
                report["missing"].append(entry["object"])
                continue
            blob.reload()
            if blob.size != entry["bytes"]:
                report["mismatched"].append(entry["object"])
                continue
            if deep:
                data = blob.download_as_bytes()
                if not hmac.compare_digest(M.sha256_hex(data), entry["sha256"]):
                    report["mismatched"].append(entry["object"])
                    continue
            report["fragments_checked"] += 1
        for entry in manifest.get("media", []):
            blob = bucket.blob(entry["object"])
            if not blob.exists():
                report["missing"].append(entry["object"])
                continue
            blob.reload()
            if blob.size != entry["bytes"]:
                report["mismatched"].append(entry["object"])
                continue
            if deep:
                data = blob.download_as_bytes()
                if not hmac.compare_digest(M.sha256_hex(data), entry["sha256"]):
                    report["mismatched"].append(entry["object"])
                    continue
            report["media_checked"] += 1
        report["verified"] = not report["missing"] and not report["mismatched"]
        return report

    @staticmethod
    def _activation_contract():
        return {
            "rehearsal_namespace": "격리 복구 대상. 운영 컬렉션을 수정하지 않는다.",
            "active_restore": "교사가 명시 확인한 누락 허용 자료만 create-only로 추가한다. 기존 값은 덮어쓰지 않고 지우지 않는다.",
            "excluded_from_active_restore": [
                "Firebase Auth 계정·비밀번호·세션 및 교사/학생 UID 연결",
                "학교 확인·개인정보 처리 승인·보존 정책·공동 교사 권한",
                "감사/검토/게시/철회 상태와 투표 상태",
                "활성 게임 방·게임 엔진 상태·일회용 접속 토큰",
            ],
            "secret_manager": "AI API 키 복호화에는 Secret Manager의 마스터 키가 별도로 필요하다.",
            "restore_guard": "실서비스에서는 유지보수 모드만 허용하며 충돌·한도 초과 시 전체 복구를 차단한다.",
            "allowlisted": "격리 CLI는 (default) 또는 기존 자료가 있는 대상을 거부하고, 클라우드 자원을 생성하지 않는다.",
        }

    def restore_preview(self, actor, payload):
        owner_id = self._teacher(actor)
        payload = payload if isinstance(payload, dict) else {}
        run_id = payload.get("run_id")
        run = self._load_completed_run(owner_id, run_id)
        manifest = self._load_manifest(run)
        deep = payload.get("verify_hashes") is True
        report = self._verify_manifest_objects(manifest, deep)
        restore_plan = None
        if deep and report["verified"]:
            limit_plan = self._restore_limit_plan(manifest)
            if limit_plan:
                restore_plan = limit_plan
            else:
                records = self._read_restore_records(manifest, run_id)
                if not self._boundary_ok(manifest, records):
                    raise IdentityError("백업 소유 경계 또는 문서 참조가 올바르지 않습니다.", 503,
                                        "REHEARSAL_BOUNDARY_INVALID")
                restore_plan = self._active_restore_plan(owner_id, run, manifest, records)
        return {
            "run_id": run_id,
            "owner_id": owner_id,
            "created_at": manifest.get("created_at"),
            "completed_at": manifest.get("completed_at"),
            "consistency": manifest.get("consistency"),
            "totals": manifest.get("totals"),
            "collections": manifest.get("scope", {}).get("collections", []),
            "excluded": manifest.get("scope", {}).get("excluded", []),
            "shared_dependencies": manifest.get("scope", {}).get("shared_dependencies", []),
            "external_dependencies": manifest.get("scope", {}).get("external_dependencies", []),
            "media": [{"id": entry["id"], "collection": entry["collection"], "bytes": entry["bytes"]}
                      for entry in manifest.get("media", [])],
            "verification": report,
            "restore_plan": restore_plan,
            "writes_performed": False,
            "activation": self._activation_contract(),
            "warnings": self._restore_warnings(),
        }

    @staticmethod
    def _restore_warnings():
        return [
            "Firebase Auth 계정과 비밀번호는 Firestore 백업으로 복구되지 않습니다.",
            "AI 암호문 복호화에는 Secret Manager의 마스터 키가 별도로 필요합니다.",
            "런타임 세션 컬렉션은 복구 미리보기에만 표시되고 자동 활성화되지 않습니다.",
            "운영 복구는 비어 있는 문서·파일만 채웁니다. 기존 자료 덮어쓰기·삭제는 지원하지 않습니다.",
            "계정·권한·개인정보 승인·검토/게시 상태·게임 런타임 자료는 자동 복구 대상에서 제외됩니다.",
        ]

    def _read_restore_records(self, manifest, run_id):
        records_by_collection = {}
        for entry in manifest.get("fragments", []):
            data, _ = self._read_object(self._backup_bucket(), entry["object"])
            if not hmac.compare_digest(M.sha256_hex(data), entry["sha256"]):
                raise IdentityError("백업 조각 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED")
            try:
                fragment = json.loads(data.decode("utf-8"))
                M.validate_fragment(fragment, run_id)
            except (ValueError, UnicodeDecodeError, M.ManifestError) as error:
                raise IdentityError("백업 조각 형식이 올바르지 않습니다.", 503, "BACKUP_STATE_INVALID") from error
            if fragment["collection"] != entry["collection"] or fragment["seq"] != entry["seq"]:
                raise IdentityError("백업 조각 목록이 일치하지 않습니다.", 503, "BACKUP_STATE_INVALID")
            rows = records_by_collection.setdefault(fragment["collection"], {})
            for record in fragment["records"]:
                if record["id"] in rows and rows[record["id"]] != record["data"]:
                    raise IdentityError("중복 백업 문서가 일치하지 않습니다.", 503, "BACKUP_STATE_INVALID")
                rows[record["id"]] = record["data"]
        return records_by_collection

    @staticmethod
    def _restore_limit_plan(manifest):
        total_documents = int((manifest.get("totals") or {}).get("documents", 0))
        eligible_media = [entry for entry in manifest.get("media", [])
                          if entry.get("collection") in {"attachments", "answerMedia", "inquiryFiles"}]
        media_bytes = sum(int(entry.get("bytes", 0)) for entry in eligible_media)
        blockers = []
        if total_documents > MAX_ACTIVE_RESTORE_DOCUMENTS:
            blockers.append("document_limit")
        if len(eligible_media) > MAX_ACTIVE_RESTORE_MEDIA_OBJECTS:
            blockers.append("media_object_limit")
        if media_bytes > MAX_ACTIVE_RESTORE_MEDIA_BYTES:
            blockers.append("media_byte_limit")
        if not blockers:
            return None
        return {
            "plan_sha256": None,
            "documents": {"total_in_backup": total_documents, "missing": None,
                          "identical": None, "conflicts": None, "by_collection": {}},
            "media": {"total_in_backup": len(eligible_media), "missing": None,
                      "identical": None, "conflict": None, "excluded": 0, "bytes": media_bytes},
            "overwrites": 0, "deletions": 0, "blocked": True, "blockers": blockers,
            "confirmation_required": True, "maintenance_required": True,
        }

    def _active_restore_plan(self, owner_id, run, manifest, records):
        """Plan a bounded create-only restore; existing data is never replaced."""
        uid, _ = self._teacher_uid(owner_id)
        teacher_row = records.get("teachers", {}).get(owner_id, {})
        if teacher_row.get("uid") != uid or teacher_row.get("active") is not True:
            raise IdentityError("현재 교사 계정과 백업의 소유 연결이 다릅니다.", 409, "RESTORE_IDENTITY_MISMATCH")
        mapping = self.db.collection("uidMappings").document(uid).get()
        mapping_row = mapping.to_dict() or {}
        if (not mapping.exists or mapping_row.get("app_user_id") != owner_id
                or mapping_row.get("role") != "teacher" or mapping_row.get("active") is not True):
            raise IdentityError("현재 교사 인증 연결을 확인할 수 없습니다.", 409, "RESTORE_IDENTITY_MISMATCH")

        document_states = {}
        by_collection = {}
        conflicts = []
        missing_total = 0
        for collection, rows in sorted(records.items()):
            if collection in RESTORE_STATE_COLLECTIONS:
                continue  # planned below by _server_state_plan
            counts = {"missing": 0, "identical": 0, "conflict": 0, "excluded": 0}
            restorable = collection in RESTORE_COLLECTIONS
            for ident, expected in sorted(rows.items()):
                if not restorable:
                    counts["excluded"] += 1
                    continue
                ref = self.db.collection(collection).document(ident)
                current = ref.get()
                if not current.exists:
                    state = "missing"
                    counts[state] += 1
                    missing_total += 1
                elif M.encode_document(current.to_dict() or {}) == expected:
                    state = "identical"
                    counts[state] += 1
                else:
                    state = "conflict"
                    counts[state] += 1
                    conflicts.append({"collection": collection, "id": ident})
                document_states[(collection, ident)] = state
            by_collection[collection] = counts

        server_states, server_summary = self._server_state_plan(owner_id, records, document_states)
        if server_states:
            by_collection["serverGameStates"] = {
                "missing": server_summary["missing"], "identical": 0, "conflict": 0,
                "excluded": server_summary["skipped"], "existing": server_summary["existing"]}

        media_states = {}
        media_summary = {"missing": 0, "identical": 0, "conflict": 0, "excluded": 0, "bytes": 0}
        pinned_generation_missing = False
        for entry in sorted(manifest.get("media", []), key=lambda item: (item["collection"], item["id"])):
            collection, ident = entry["collection"], entry["id"]
            if collection not in {"attachments", "answerMedia", "inquiryFiles"}:
                media_states[(collection, ident)] = "excluded"
                media_summary["excluded"] += 1
                continue
            source, _ = self._read_object(self._backup_bucket(), entry["object"])
            if len(source) != entry["bytes"] or not hmac.compare_digest(M.sha256_hex(source), entry["sha256"]):
                raise IdentityError("백업 첨부 파일 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED")
            path = S.STORAGE_PREFIXES[collection] + ident
            blob = self._media_bucket().blob(path)
            if not blob.exists():
                state = "missing"
                media_summary[state] += 1
                media_summary["bytes"] += len(source)
                media_doc = records.get(collection, {}).get(ident, {})
                if media_doc.get("storage_generation", media_doc.get("generation")) is not None:
                    pinned_generation_missing = True
            else:
                blob.reload()
                current = blob.download_as_bytes(if_generation_match=blob.generation)
                if hmac.compare_digest(M.sha256_hex(current), entry["sha256"]):
                    state = "identical"
                    media_summary[state] += 1
                else:
                    state = "conflict"
                    media_summary[state] += 1
                    conflicts.append({"collection": collection, "id": ident, "kind": "media"})
            media_states[(collection, ident)] = state

        blockers = []
        if missing_total > MAX_ACTIVE_RESTORE_DOCUMENTS:
            blockers.append("document_limit")
        if media_summary["missing"] + server_summary["bodies"] > MAX_ACTIVE_RESTORE_MEDIA_OBJECTS:
            blockers.append("media_object_limit")
        if media_summary["bytes"] + server_summary["bytes"] > MAX_ACTIVE_RESTORE_MEDIA_BYTES:
            blockers.append("media_byte_limit")
        if pinned_generation_missing:
            blockers.append("pinned_media_generation")
        if conflicts:
            blockers.append("existing_data_conflict")

        # References to identity and protected records must still resolve in
        # the live store; those records are intentionally never recreated.
        reference_fields = {
            "class_id": "classes", "student_id": "students", "assignment_id": "assignments",
            "answer_id": "answers", "answer_version_id": "answerVersions", "version_id": "answerVersions",
            "media_id": "answerMedia", "problem_id": "problems", "activity_id": "inquiryActivities",
            "group_id": "inquiryGroups",
        }
        for collection, rows in records.items():
            if collection not in RESTORE_COLLECTIONS:
                continue
            for ident, row in rows.items():
                if document_states.get((collection, ident)) != "missing":
                    continue
                for field, target_collection in reference_fields.items():
                    target_id = row.get(field)
                    if not isinstance(target_id, str) or not target_id:
                        continue
                    target_state = document_states.get((target_collection, target_id))
                    if target_state in {"missing", "identical"}:
                        continue
                    target = self.db.collection(target_collection).document(target_id).get()
                    if not target.exists:
                        blockers.append("missing_dependency")
                        break

        material = {
            "run_id": run.get("run_id") or manifest.get("run_id"),
            "manifest_sha256": run.get("manifest_sha256"),
            "documents": sorted((collection, ident, state) for (collection, ident), state in document_states.items()),
            "media": sorted((collection, ident, state) for (collection, ident), state in media_states.items()),
            "server_game_states": sorted(server_states.items()),
        }
        digest = M.sha256_hex(M.canonical_bytes(material))
        return {
            "plan_sha256": digest,
            "eligible_collections": sorted(RESTORE_COLLECTIONS),
            "documents": {"missing": missing_total,
                          "identical": sum(row["identical"] for row in by_collection.values()),
                          "conflicts": sum(row["conflict"] for row in by_collection.values()),
                          "by_collection": by_collection},
            "media": media_summary,
            "server_game_states": {key: server_summary[key] for key in
                                   ("missing", "bodies", "bytes", "existing", "skipped")},
            "overwrites": 0,
            "deletions": 0,
            "blocked": bool(blockers),
            "blockers": sorted(set(blockers)),
            "confirmation_required": True,
            "maintenance_required": True,
        }

    def _server_state_status(self, owner_id, ident, row, class_ok):
        """Classify one backed-up server game pointer for a create-only restore.

        Only a pointer that is still missing, belongs to this teacher
        (``owner_id``), names a class this teacher still owns, and binds
        exactly to its own ``<install>__<class>`` key and object prefix can
        be restored. An existing pointer is never touched, whatever its content.
        """
        try:
            S.server_game_state_source(ident, row)
        except S.ScopeError:
            return "invalid"
        if row.get("owner_id") != owner_id or not class_ok(row["class_id"]):
            return "not_owned"
        if self.db.collection("serverGameStates").document(ident).get().exists:
            return "existing"
        return "missing"

    def _live_class_owner_check(self, owner_id):
        cache = {}

        def class_ok(class_id):
            if class_id not in cache:
                snap = self.db.collection("classes").document(class_id).get()
                cache[class_id] = bool(snap.exists and (snap.to_dict() or {}).get("owner_id") == owner_id)
            return cache[class_id]
        return class_ok

    def _server_state_plan(self, owner_id, records, document_states):
        rows = records.get("serverGameStates", {})
        summary = {"missing": 0, "bodies": 0, "bytes": 0, "existing": 0, "skipped": 0}
        states = {}
        if not rows:
            return states, summary
        live_ok = self._live_class_owner_check(owner_id)
        backup_classes = records.get("classes", {})

        def class_ok(class_id):
            # A class deleted since the backup is recreated earlier in the same
            # restore (create-only, from the owner's own backup row).
            if live_ok(class_id):
                return True
            return (document_states.get(("classes", class_id)) == "missing"
                    and backup_classes.get(class_id, {}).get("owner_id") == owner_id)

        for ident, row in sorted(rows.items()):
            state = self._server_state_status(owner_id, ident, row, class_ok)
            states[ident] = state
            if state == "missing":
                summary["missing"] += 1
                if row.get("object"):
                    summary["bodies"] += 1
                    summary["bytes"] += row["bytes"]
            elif state == "existing":
                summary["existing"] += 1
            else:
                summary["skipped"] += 1
        return states, summary

    def _restore_server_game_states(self, owner_id, manifest, records, tracker, result):
        """Create-only restore of serverGameStates pointers and their bodies (GAME-V3c).

        Every state is re-checked live. The body goes to a NEW object
        (``if_generation_match=0``, read back and hashed); the pointer is then
        created (never overwritten) with ``boot_id`` None, ``rev`` -1 and no
        retired objects, so the next ``state_load`` claims it normally. An item
        whose backup body fails verification is skipped and reported; other
        failures raise and the caller rolls everything back.
        """
        rows = records.get("serverGameStates", {})
        if not rows:
            return
        media = {entry["id"]: entry for entry in manifest.get("media", [])
                 if entry["collection"] == "serverGameStates"}
        backup_bucket = self._backup_bucket()
        media_bucket = self._media_bucket()
        class_ok = self._live_class_owner_check(owner_id)

        def fail(ident, code):
            result["failed_server_game_states"].append({"id": ident, "code": code})

        for ident, row in sorted(rows.items()):
            status = self._server_state_status(owner_id, ident, row, class_ok)
            if status == "existing":
                result["existing_server_game_states"] += 1
                continue
            if status != "missing":
                result["skipped_server_game_states"] += 1
                continue
            source = S.server_game_state_source(ident, row)
            body = None
            if source is not None:
                entry = media.get(ident)
                try:
                    if entry is None:
                        raise IdentityError("백업 게임 저장본을 찾을 수 없습니다.", 503, "BACKUP_MEDIA_UNAVAILABLE")
                    raw, _ = self._read_object(backup_bucket, entry["object"])
                    if (len(raw) != entry["bytes"] or entry["bytes"] != source["bytes"]
                            or not hmac.compare_digest(M.sha256_hex(raw), entry["sha256"])
                            or not hmac.compare_digest(entry["sha256"], source["sha256"])):
                        raise IdentityError("백업 게임 저장본의 해시가 일치하지 않습니다.", 503,
                                            "BACKUP_VERIFICATION_FAILED")
                    try:
                        parsed = json.loads(raw)
                    except (ValueError, UnicodeDecodeError) as error:
                        raise IdentityError("백업 게임 저장본 형식이 올바르지 않습니다.", 503,
                                            "BACKUP_VERIFICATION_FAILED") from error
                    if not isinstance(parsed, dict):
                        raise IdentityError("백업 게임 저장본 형식이 올바르지 않습니다.", 503,
                                            "BACKUP_VERIFICATION_FAILED")
                except IdentityError as error:
                    fail(ident, error.code)
                    continue
                body = self._create_server_state_object(media_bucket, row, raw, source, tracker)
                if body is None:
                    fail(ident, "BACKUP_VERIFICATION_FAILED")
                    continue
            document = {**self._to_firestore(row), "object": None, "generation": None,
                        "sha256": None, "bytes": 0, "boot_id": None, "rev": -1, "retired_objects": [],
                        "updated_at": _now()}
            if body is not None:
                document.update({"object": body["path"], "generation": body["generation"],
                                 "sha256": source["sha256"], "bytes": source["bytes"]})
            ref = self.db.collection("serverGameStates").document(ident)
            try:
                written = ref.create(document)
            except Exception as error:
                current = ref.get()
                theirs = current.to_dict() or {} if current.exists else None
                if theirs is not None and (body is None or theirs.get("object") != body["path"]):
                    # The game created the pointer first. Leave it alone; drop our body.
                    if body is not None:
                        self._drop_server_state_object(media_bucket, body, tracker)
                    result["existing_server_game_states"] += 1
                    continue
                tracker["uncertain"] = True
                raise IdentityError("복구 중 게임 저장본 문서 충돌이 발생했습니다. 변경 자료는 덮어쓰지 않았습니다.", 409,
                                    "RESTORE_DOCUMENT_CONFLICT") from error
            tracker["docs"].append((ident, getattr(written, "update_time", None)))
            restored = ref.get()
            if not restored.exists or M.encode_document(restored.to_dict() or {}) != M.encode_document(document):
                raise IdentityError("복구한 게임 저장본 문서의 재검증에 실패했습니다.", 503, "RESTORE_VERIFY_FAILED")
            result["restored_server_game_states"] += 1

    def _create_server_state_object(self, media_bucket, row, raw, source, tracker):
        """Upload ``raw`` as a brand-new body object and verify it; None if it does not verify."""
        path = f"server-game-states/{row['install_id']}/{row['class_id']}/{secrets.token_hex(16)}.json"
        blob = media_bucket.blob(path)
        try:
            blob.upload_from_string(raw, content_type="application/json", if_generation_match=0)
        except Exception as error:
            tracker["uncertain"] = True
            raise IdentityError("게임 저장본 복구 중 저장 충돌이 발생했습니다.", 409,
                                "RESTORE_MEDIA_CONFLICT") from error
        try:
            blob.reload()
            generation = int(blob.generation)
        except Exception as error:
            tracker["uncertain"] = True
            raise IdentityError("복구 파일의 저장 세대를 확인할 수 없습니다. 운영자 확인이 필요합니다.", 503,
                                "RESTORE_WRITE_UNCERTAIN") from error
        body = {"path": path, "generation": generation}
        tracker["objects"].append((path, generation))
        try:
            saved = blob.download_as_bytes(if_generation_match=generation)
            verified = hmac.compare_digest(M.sha256_hex(saved), source["sha256"])
        except Exception:
            verified = False
        if not verified:
            self._drop_server_state_object(media_bucket, body, tracker)
            return None
        return body

    @staticmethod
    def _drop_server_state_object(media_bucket, body, tracker):
        try:
            blob = media_bucket.blob(body["path"])
            if blob.exists():
                blob.delete(if_generation_match=body["generation"])
            if blob.exists():
                raise ValueError("object delete could not be verified")
        except Exception as error:
            tracker["uncertain"] = True
            raise IdentityError("복구하지 않은 게임 저장본 파일을 지우지 못했습니다. 운영자 확인이 필요합니다.", 503,
                                "RESTORE_WRITE_UNCERTAIN") from error
        tracker["objects"].remove((body["path"], body["generation"]))

    def restore_missing(self, actor, payload):
        """Restore absent allowlisted data only; conflict or failure never overwrites live data."""
        owner_id = self._teacher(actor)
        payload = payload if isinstance(payload, dict) else {}
        run_id = payload.get("run_id")
        if payload.get("confirm_run_id") != run_id:
            raise IdentityError("백업 실행 번호를 다시 확인해야 합니다.", 400, "RESTORE_CONFIRMATION_REQUIRED")
        expected_plan = payload.get("plan_sha256")
        operation_id = payload.get("operation_id")
        if (not isinstance(expected_plan, str) or not M.SHA256_RE.fullmatch(expected_plan)
                or not isinstance(operation_id, str) or not RESTORE_OPERATION_ID_RE.fullmatch(operation_id)):
            raise IdentityError("복구 확인 정보가 올바르지 않습니다.", 400, "RESTORE_CONFIRMATION_REQUIRED")
        if getattr(self.settings, "mode", None) != "emulator" and getattr(self.settings, "service_state", None) != "maintenance":
            raise IdentityError("실제 자료 복구는 서비스 유지보수 모드에서만 가능합니다.", 409,
                                "RESTORE_REQUIRES_MAINTENANCE")

        run = self._load_completed_run(owner_id, run_id)
        manifest = self._load_manifest(run)
        verified = self._verify_manifest_objects(manifest, True)
        if not verified["verified"]:
            raise IdentityError("백업 무결성 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED")
        if self._restore_limit_plan(manifest):
            raise IdentityError("백업 자료가 현재 안전 복구 한도를 초과합니다.", 413, "RESTORE_LIMIT_EXCEEDED")
        records = self._read_restore_records(manifest, run_id)
        if not self._boundary_ok(manifest, records):
            raise IdentityError("백업 소유 경계 또는 문서 참조가 올바르지 않습니다.", 503,
                                "REHEARSAL_BOUNDARY_INVALID")
        plan = self._active_restore_plan(owner_id, run, manifest, records)
        if plan["plan_sha256"] != expected_plan:
            raise IdentityError("미리보기 이후 자료가 달라졌습니다. 복구 미리보기를 다시 확인해 주세요.", 409,
                                "RESTORE_PLAN_STALE")
        if plan["blocked"]:
            raise IdentityError("기존 자료 충돌 또는 복구 한도 때문에 안전하게 진행할 수 없습니다.", 409,
                                "RESTORE_PLAN_BLOCKED")
        if (not plan["documents"]["missing"] and not plan["media"]["missing"]
                and not plan["server_game_states"]["missing"]):
            return {"status": "nothing_missing", "run_id": run_id, "writes_performed": False,
                    "restored_documents": 0, "restored_media": 0, "restored_server_game_states": 0,
                    "plan_sha256": expected_plan}

        operation_key = hashlib.sha256((owner_id + "|" + operation_id).encode("utf-8")).hexdigest()
        lock_ref = self.db.collection(RESTORE_LOCK_COLLECTION).document(owner_id)
        operation_ref = self.db.collection(RESTORE_OPERATION_COLLECTION).document(operation_key)
        lock_data = {"owner_id": owner_id, "operation_id": operation_id, "run_id": run_id,
                     "plan_sha256": expected_plan, "created_at": _now(), "status": "running"}
        try:
            lock_ref.create(lock_data)
        except Exception as error:
            raise IdentityError("이미 복구 작업 중이거나 이전 작업의 잠금이 남아 있습니다. 운영자 확인이 필요합니다.",
                                409, "RESTORE_IN_PROGRESS") from error
        try:
            operation_ref.create({**lock_data, "counts": plan, "restored_documents": 0,
                                  "restored_media": 0})
        except Exception as error:
            try:
                lock_ref.delete()
            except Exception:
                pass
            raise IdentityError("이 복구 확인 번호는 이미 사용되었습니다.", 409, "RESTORE_OPERATION_REPLAY") from error

        created_docs = []
        created_media = []
        state_tracker = {"docs": [], "objects": [], "uncertain": False}
        rollback_ok = True
        uncertain_write = False
        result = {"status": "complete", "run_id": run_id, "operation_id": operation_id,
                  "plan_sha256": expected_plan, "restored_documents": 0, "restored_media": 0,
                  "restored_server_game_states": 0, "existing_server_game_states": 0,
                  "skipped_server_game_states": 0, "failed_server_game_states": [],
                  "skipped_protected_collections": sorted(set(records) - RESTORE_COLLECTIONS
                                                          - RESTORE_STATE_COLLECTIONS),
                  "overwrites": 0, "deletions": 0, "rollback": None}
        try:
            # Re-check after acquiring the owner lock; no snapshot data is
            # written if a concurrent change invalidated the teacher's review.
            fresh_plan = self._active_restore_plan(owner_id, run, manifest, records)
            if fresh_plan["plan_sha256"] != expected_plan or fresh_plan["blocked"]:
                raise IdentityError("확인 이후 자료가 달라져 복구를 중단했습니다.", 409, "RESTORE_PLAN_STALE")

            media_bucket = self._media_bucket()
            for entry in manifest.get("media", []):
                collection, ident = entry["collection"], entry["id"]
                if collection not in {"attachments", "answerMedia", "inquiryFiles"}:
                    continue
                path = S.STORAGE_PREFIXES[collection] + ident
                blob = media_bucket.blob(path)
                if blob.exists():
                    blob.reload()
                    present = blob.download_as_bytes(if_generation_match=blob.generation)
                    if hmac.compare_digest(M.sha256_hex(present), entry["sha256"]):
                        continue
                    raise IdentityError("복구 중 첨부 파일이 다른 내용으로 변경되어 중단했습니다.", 409,
                                        "RESTORE_MEDIA_CONFLICT")
                raw, _ = self._read_object(self._backup_bucket(), entry["object"])
                if len(raw) != entry["bytes"] or not hmac.compare_digest(M.sha256_hex(raw), entry["sha256"]):
                    raise IdentityError("복구할 첨부 파일의 해시가 일치하지 않습니다.", 503,
                                        "BACKUP_VERIFICATION_FAILED")
                try:
                    blob.upload_from_string(raw, content_type="application/octet-stream", if_generation_match=0)
                except Exception as error:
                    uncertain_write = True
                    raise IdentityError("첨부 파일 복구 중 저장 충돌이 발생했습니다.", 409,
                                        "RESTORE_MEDIA_CONFLICT") from error
                try:
                    blob.reload()
                    generation = int(blob.generation)
                except Exception as error:
                    uncertain_write = True
                    raise IdentityError("복구 파일의 저장 세대를 확인할 수 없습니다. 운영자 확인이 필요합니다.", 503,
                                        "RESTORE_WRITE_UNCERTAIN") from error
                created_media.append((path, generation))
                saved = blob.download_as_bytes(if_generation_match=generation)
                if not hmac.compare_digest(M.sha256_hex(saved), entry["sha256"]):
                    raise IdentityError("복구한 첨부 파일 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED")
                result["restored_media"] += 1

            for collection in sorted(RESTORE_COLLECTIONS):
                for ident, source_doc in sorted(records.get(collection, {}).items()):
                    ref = self.db.collection(collection).document(ident)
                    current = ref.get()
                    if current.exists:
                        if M.encode_document(current.to_dict() or {}) == source_doc:
                            continue
                        raise IdentityError("복구 중 문서가 다른 내용으로 변경되어 중단했습니다.", 409,
                                            "RESTORE_DOCUMENT_CONFLICT")
                    restored_document = self._to_firestore(source_doc)
                    try:
                        written = ref.create(restored_document)
                    except Exception as error:
                        uncertain_write = True
                        raise IdentityError("복구 중 문서 충돌이 발생했습니다. 변경 자료는 덮어쓰지 않았습니다.", 409,
                                            "RESTORE_DOCUMENT_CONFLICT") from error
                    update_time = getattr(written, "update_time", None)
                    created_docs.append((collection, ident, update_time))
                    restored = ref.get()
                    if not restored.exists or M.encode_document(restored.to_dict() or {}) != source_doc:
                        raise IdentityError("복구한 문서의 재검증에 실패했습니다.", 503, "RESTORE_VERIFY_FAILED")
                    result["restored_documents"] += 1

            self._restore_server_game_states(owner_id, manifest, records, state_tracker, result)
            if result["failed_server_game_states"]:
                result["status"] = "partial"
            operation_ref.update({"status": result["status"], "completed_at": _now(),
                                  "restored_documents": result["restored_documents"],
                                  "restored_media": result["restored_media"],
                                  "restored_server_game_states": result["restored_server_game_states"],
                                  "existing_server_game_states": result["existing_server_game_states"],
                                  "skipped_server_game_states": result["skipped_server_game_states"],
                                  "failed_server_game_states": result["failed_server_game_states"],
                                  "skipped_protected_collections": result["skipped_protected_collections"]})
            lock_ref.delete()
            return result
        except Exception as error:
            if state_tracker["uncertain"]:
                uncertain_write = True
            if uncertain_write:
                # A timed-out create/upload can have committed even if the
                # provider did not return its update time/generation. Keep the
                # owner lock until an operator reconciles that exact operation.
                rollback_ok = False
            state_bucket = self._media_bucket()
            for ident, update_time in reversed(state_tracker["docs"]):
                try:
                    if update_time is None:
                        raise ValueError("missing document update_time")
                    ref = self.db.collection("serverGameStates").document(ident)
                    ref.delete(option=self.db.write_option(last_update_time=update_time))
                    if ref.get().exists:
                        raise ValueError("document rollback could not be verified")
                except Exception:
                    rollback_ok = False
            for path, generation in reversed(state_tracker["objects"]):
                try:
                    blob = state_bucket.blob(path)
                    if blob.exists():
                        blob.delete(if_generation_match=generation)
                    if blob.exists():
                        raise ValueError("object rollback could not be verified")
                except Exception:
                    rollback_ok = False
            for collection, ident, update_time in reversed(created_docs):
                try:
                    if update_time is None:
                        raise ValueError("missing document update_time")
                    ref = self.db.collection(collection).document(ident)
                    ref.delete(option=self.db.write_option(last_update_time=update_time))
                    if ref.get().exists:
                        raise ValueError("document rollback could not be verified")
                except Exception:
                    rollback_ok = False
            media_bucket = self._media_bucket()
            for path, generation in reversed(created_media):
                try:
                    blob = media_bucket.blob(path)
                    if blob.exists():
                        blob.delete(if_generation_match=generation)
                    if blob.exists():
                        raise ValueError("media rollback could not be verified")
                except Exception:
                    rollback_ok = False
            try:
                operation_ref.update({"status": "rolled_back" if rollback_ok else "rollback_failed",
                                      "completed_at": _now(), "error_code": getattr(error, "code", "RESTORE_FAILED"),
                                      "rollback_verified": rollback_ok,
                                      "restored_documents": result["restored_documents"],
                                      "restored_media": result["restored_media"],
                                      "restored_server_game_states": result["restored_server_game_states"]})
            except Exception:
                rollback_ok = False
            if rollback_ok:
                try:
                    lock_ref.delete()
                except Exception:
                    rollback_ok = False
            if isinstance(error, IdentityError):
                if not rollback_ok:
                    raise IdentityError("복구가 실패했고 자동 되돌림 검증도 끝나지 않았습니다. 잠금이 유지되어 운영자 조치가 필요합니다.",
                                        503, "RESTORE_ROLLBACK_REQUIRED") from error
                raise
            if not rollback_ok:
                raise IdentityError("복구가 실패했고 자동 되돌림 검증도 끝나지 않았습니다. 잠금이 유지되어 운영자 조치가 필요합니다.",
                                    503, "RESTORE_ROLLBACK_REQUIRED") from error
            raise IdentityError("복구를 중단하고 이번 작업에서 추가한 자료를 되돌렸습니다.", 503,
                                "RESTORE_ROLLED_BACK") from error

    def rehearse_restore(self, actor, payload):
        owner_id = self._teacher(actor)
        payload = payload if isinstance(payload, dict) else {}
        run_id = payload.get("run_id")
        run = self._load_completed_run(owner_id, run_id)
        manifest = self._load_manifest(run)
        report = self._verify_manifest_objects(manifest, True)
        if not report["verified"]:
            raise IdentityError("백업 조각 검증에 실패하여 복구 리허설을 중단했습니다.", 503, "BACKUP_VERIFICATION_FAILED")

        records_by_collection = {}
        for entry in manifest.get("fragments", []):
            data, _ = self._read_object(self._backup_bucket(), entry["object"])
            if not hmac.compare_digest(M.sha256_hex(data), entry["sha256"]):
                raise IdentityError("백업 조각 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED")
            fragment = json.loads(data.decode("utf-8"))
            M.validate_fragment(fragment, run_id)
            if fragment["collection"] != entry["collection"] or fragment["seq"] != entry["seq"]:
                raise IdentityError("백업 조각 목록이 일치하지 않습니다.", 503, "BACKUP_STATE_INVALID")
            rows = records_by_collection.setdefault(fragment["collection"], {})
            for record in fragment["records"]:
                if record["id"] in rows and rows[record["id"]] != record["data"]:
                    raise IdentityError("중복 백업 문서가 일치하지 않습니다.", 503, "BACKUP_STATE_INVALID")
                rows[record["id"]] = record["data"]
        if not self._boundary_ok(manifest, records_by_collection):
            raise IdentityError("백업 소유 경계 또는 문서 참조가 올바르지 않습니다.", 503, "REHEARSAL_BOUNDARY_INVALID")

        namespace = validate_restore_target(payload.get("target_namespace"))
        for item in manifest.get("scope", {}).get("collections", []):
            target = self._rehearsal_collection(namespace, item["collection"])
            if next(iter(self.db.collection(target).limit(1).stream()), None) is not None:
                raise IdentityError("복구 대상은 비어 있어야 합니다. 기존 자료는 변경하지 않습니다.", 409, "REHEARSAL_TARGET_IN_USE")
        marker_ref = self.db.collection(REHEARSAL_COLLECTION).document(namespace)
        try:
            marker_ref.create({"namespace": namespace, "run_id": run_id, "owner_id": owner_id,
                               "created_at": _now()})
        except Exception:
            if marker_ref.get().exists:
                raise IdentityError("이미 사용 중인 복구 리허설 대상입니다.", 409, "REHEARSAL_TARGET_IN_USE")
            raise

        cleanup = payload.get("cleanup") is not False
        result = {"namespace": namespace, "run_id": run_id, "writes_performed": True,
                  "collections": {}, "media": [], "reference_check": {}, "cleanup": None}
        created_collections = {collection: {} for collection in records_by_collection}
        bucket = self._backup_bucket()
        media_bucket = self._media_bucket()
        media_paths = []
        restored_engine_media = {}
        restored_module_media = {}
        restored_server_generations = {}
        restored_module_prefixes = set()
        result["module_files"] = []
        uncertain = False

        def restore_object(path, raw, content_type):
            nonlocal uncertain
            blob = media_bucket.blob(path)
            try:
                blob.upload_from_string(raw, content_type=content_type, if_generation_match=0)
            except Exception:
                uncertain = True
                raise
            # Track before verification; cleanup only deletes this exact generation.
            generation = blob.generation
            media_paths.append((path, generation))
            blob.reload()
            saved = blob.download_as_bytes(if_generation_match=generation)
            if len(saved) != len(raw) or not hmac.compare_digest(M.sha256_hex(saved), M.sha256_hex(raw)):
                raise IdentityError("복구한 미디어 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED")
            return generation

        try:
            # Media first: isolated engine documents must name their own newly
            # created object generation, never the operational checkpoint path.
            for entry in manifest.get("media", []):
                raw, _ = self._read_object(bucket, entry["object"])
                if len(raw) != entry["bytes"] or not hmac.compare_digest(M.sha256_hex(raw), entry["sha256"]):
                    raise IdentityError("백업 미디어가 복구 중 변조되었습니다.", 503, "BACKUP_VERIFICATION_FAILED")
                target_path = f"rehearsal/{namespace}/{entry['collection']}/{entry['id']}"
                if entry["collection"] in {"gameModules", "gameModuleBackups", "gameShares", "gameSubmissions"}:
                    package = entry["module_package"]
                    index = self._module_archive_index(raw, package)
                    if len(index["files"]) != package["files"] or index["unpacked_bytes"] != package["unpacked_bytes"]:
                        raise IdentityError("모듈 ZIP 복원 목록이 다릅니다.", 503, "BACKUP_VERIFICATION_FAILED")
                    if entry["collection"] == "gameSubmissions":
                        isolated_id = f"reh_{namespace}__{package['submission_id']}"
                        prefix = f"game-submissions/{isolated_id}/{entry['sha256']}/"
                        target_path = prefix + "package.zip"
                        if prefix not in restored_module_prefixes:
                            if next(iter(media_bucket.list_blobs(prefix=prefix, max_results=1)), None) is not None:
                                uncertain = True
                                raise IdentityError("게임 제출물 복구 파일 대상은 비어 있어야 합니다.", 409,
                                                    "REHEARSAL_TARGET_IN_USE")
                            restore_object(target_path, raw, "application/zip")
                            restored_module_prefixes.add(prefix)
                        restored_module_media[(entry["collection"], entry["id"])] = {
                            "id": isolated_id,
                            "backup_original_submission_id": package["submission_id"],
                            "backup_original_module_id": package["module_id"],
                            "backup_package_object": target_path}
                    elif entry["collection"] == "gameShares":
                        isolated_id = f"reh_{namespace}__{package['share_id']}"
                        prefix = f"game-shares/{isolated_id}/{entry['sha256']}/"
                        target_path = prefix + "package.zip"
                        if prefix not in restored_module_prefixes:
                            if next(iter(media_bucket.list_blobs(prefix=prefix, max_results=1)), None) is not None:
                                uncertain = True
                                raise IdentityError("공유 게임 복구 파일 대상은 비어 있어야 합니다.", 409,
                                                    "REHEARSAL_TARGET_IN_USE")
                            restore_object(target_path, raw, "application/zip")
                            restored_module_prefixes.add(prefix)
                        restored_module_media[(entry["collection"], entry["id"])] = {
                            "id": isolated_id, "backup_original_share_id": package["share_id"],
                            "backup_package_object": target_path}
                    else:
                        # The runtime path helper will resolve this isolated id to
                        # these objects. No operational registry document is changed.
                        original_install_id = package.get("install_id") or package["module_id"]
                        isolated_id = f"reh_{namespace}__{original_install_id}"
                        from .game_service import _module_storage_prefix
                        prefix = _module_storage_prefix(isolated_id, {"version": package["version"],
                            "package_hash": entry["sha256"], "storage_layout": "versioned"})
                        target_path = prefix + "__package.zip"
                        if prefix not in restored_module_prefixes:
                            if next(iter(media_bucket.list_blobs(prefix=prefix, max_results=1)), None) is not None:
                                uncertain = True
                                raise IdentityError("모듈 복구 파일 대상은 비어 있어야 합니다.", 409, "REHEARSAL_TARGET_IN_USE")
                            restore_object(target_path, raw, "application/zip")
                            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                                for item in index["files"]:
                                    path = prefix + item["path"]
                                    payload_bytes = archive.read(item["zip_name"])
                                    generation = restore_object(path, payload_bytes,
                                        mimetypes.guess_type(item["path"])[0] or "application/octet-stream")
                                    result["module_files"].append({"object": path, "generation": str(generation),
                                        "bytes": len(payload_bytes), "sha256": M.sha256_hex(payload_bytes)})
                            restored_module_prefixes.add(prefix)
                        restored_module_media[(entry["collection"], entry["id"])] = {
                            "id": isolated_id,
                            "backup_original_install_id": original_install_id,
                            "backup_original_module_id": package["module_id"],
                            "backup_package_object": target_path}
                else:
                    generation = restore_object(target_path, raw, "application/octet-stream")
                if entry["collection"] == "serverGameSubmissions":
                    restored_server_generations[entry["id"]] = str(generation)
                if entry["collection"] in S.STATE_SOURCES:
                    restored_engine_media[(entry["collection"], entry["id"])] = {
                        "object": target_path, "generation": int(generation)}
                result["media"].append({"id": entry["id"], "collection": entry["collection"],
                                        "object": target_path, "bytes": entry["bytes"], "verified": True})

            for collection, rows in records_by_collection.items():
                target = self._rehearsal_collection(namespace, collection)
                for ident, document in rows.items():
                    if collection in S.STATE_SOURCES and (collection, ident) in restored_engine_media:
                        document = {**document, **restored_engine_media[(collection, ident)]}
                    if collection == "serverGameSubmissions":
                        media = next((item for item in manifest.get("media", []) if item["collection"] == collection and item["id"] == ident), None)
                        if media is None:
                            raise IdentityError("서버 게임 원본 백업이 없습니다.", 503, "BACKUP_MEDIA_UNAVAILABLE")
                        document = {**document, "backup_original_status": document.get("status"),
                                    "backup_original_submission_id": ident, "status": "quarantined_restored",
                                    "build": None, "approval": None, "deployment": None, "review": None,
                                    "storage_path": f"rehearsal/{namespace}/{collection}/{ident}",
                                    "archive_generation": restored_server_generations[ident]}
                    elif collection in {"gameModules", "gameModuleBackups"} and document.get("runtime_type") == "server":
                        document = {**document, "backup_original_status": document.get("status"),
                                    "status": "requires_operator_deployment"}
                    elif collection in {"gameModules", "gameModuleBackups"} and _external_module_row(document):
                        pass  # a product pointer carries no package; the document goes back as it was
                    elif collection in {"gameModules", "gameModuleBackups", "gameShares", "gameSubmissions"}:
                        document = {**document, **restored_module_media[(collection, ident)]}
                    ref = self.db.collection(target).document(ident)
                    try:
                        written = ref.create(self._to_firestore(document, namespace))
                    except Exception:
                        # A timed-out create may have committed. Never guess ownership.
                        uncertain = True
                        raise
                    created_collections[collection][ident] = getattr(written, "update_time", None)
                    restored = ref.get()
                    expected = M.encode_document(self._to_firestore(document, namespace))
                    if not restored.exists or M.encode_document(restored.to_dict()) != expected:
                        raise IdentityError("복구 문서 내용이 원본과 다릅니다.", 503, "REHEARSAL_MISMATCH")
                result["collections"][collection] = len(rows)

            expected = {item["collection"]: item.get("expected_documents", 0)
                        for item in manifest.get("scope", {}).get("collections", [])}
            mismatches = {name: {"expected": expected.get(name), "restored": count}
                          for name, count in result["collections"].items()
                          if expected and expected.get(name) != count}
            result["reference_check"] = {
                "document_total": sum(result["collections"].values()),
                "manifest_total": manifest.get("totals", {}).get("documents"),
                "count_mismatches": mismatches,
                "boundary_ok": self._boundary_ok(manifest, records_by_collection),
            }
            result["verified"] = bool(
                not mismatches
                and result["reference_check"]["document_total"] == manifest.get("totals", {}).get("documents")
                and result["reference_check"]["boundary_ok"]
            )
            if not result["verified"]:
                raise IdentityError("복구 리허설 비교에 실패했습니다.", 503, "REHEARSAL_MISMATCH")
        finally:
            if cleanup:
                result["cleanup"] = self._cleanup_rehearsal(namespace, created_collections, media_paths, marker_ref,
                                                            uncertain=uncertain)
        return result

    @staticmethod
    def _rehearsal_collection(namespace, collection):
        return f"reh_{namespace}__{collection}"

    @staticmethod
    def _boundary_ok(manifest, records=None):
        scope = manifest.get("scope", {})
        if records is None:
            return False
        for state_collection, source_of in S.STATE_SOURCES.items():
            state_media = {entry["id"]: entry for entry in manifest.get("media", [])
                           if entry["collection"] == state_collection}
            state_rows = records.get(state_collection, {})
            declared_bodyless = set((scope.get("bodyless_state_documents") or {}).get(state_collection, []))
            actual_bodyless = set()
            for ident, row in state_rows.items():
                try:
                    source = source_of(ident, row)
                except S.ScopeError:
                    return False
                if source is None:
                    actual_bodyless.add(ident)
                    continue
                entry = state_media.get(ident)
                if (entry is None or entry.get("source_object") != source["object"]
                        or entry.get("source_generation") != source["generation"]
                        or entry.get("bytes") != source["bytes"] or entry.get("sha256") != source["sha256"]):
                    return False
            if declared_bodyless != actual_bodyless or set(state_media) != set(state_rows) - actual_bodyless:
                return False
        for collection in ("gameModules", "gameModuleBackups", "gameShares", "gameSubmissions"):
            rows = records.get(collection, {})
            external_ids = set(scope.get("external_module_documents", {}).get(collection, []))
            actual_external = {ident for ident, row in rows.items() if collection in {"gameModules", "gameModuleBackups"} and _external_module_row(row)}
            if external_ids != actual_external:
                return False
            package_media = {entry["id"]: entry for entry in manifest.get("media", [])
                             if entry["collection"] == collection}
            if set(package_media) != set(rows) - external_ids:
                return False
            for ident, row in rows.items():
                if ident in external_ids:
                    continue
                try:
                    source = BackupService._module_package_source(collection, ident, row)
                except IdentityError:
                    return False
                entry = package_media[ident]
                package = dict(entry.get("module_package") or {})
                keys = ("module_id", "version", "prefix", "entry_file")
                if collection == "gameShares":
                    keys = keys + ("share_id",)
                elif collection == "gameSubmissions":
                    keys = keys + ("submission_id",)
                elif source.get("install_id"):
                    # Older manifests recorded only the source id; their
                    # install id was implicitly the same value.
                    package.setdefault("install_id", package.get("module_id"))
                    keys = keys + ("install_id",)
                if (entry.get("source_object") != source["object"] or entry.get("sha256") != source["sha256"]
                        or any(package.get(key) != source[key] for key in keys)):
                    return False
        server_archives = {item["id"]: item for item in manifest.get("media", []) if item["collection"] == "serverGameSubmissions"}
        if set(server_archives) != set(records.get("serverGameSubmissions", {})):
            return False
        for ident, row in records.get("serverGameSubmissions", {}).items():
            archive = server_archives[ident]
            if archive["sha256"] != row.get("package_hash") or archive["bytes"] != row.get("package_bytes") or archive.get("source_generation") != str(row.get("archive_generation")):
                return False
        owner = manifest.get("owner_id")
        classes = records.get("classes", {})
        students = records.get("students", {})
        inquiry_activities = records.get("inquiryActivities", {})
        inquiry_groups = records.get("inquiryGroups", {})
        video_activities = records.get("videoActivities", {})
        lesson_templates = records.get("lessonTemplates", {})
        attachments = records.get("attachments", {})
        assignments = records.get("assignments", {})
        versions = records.get("answerVersions", {})
        answers = records.get("answers", {})
        teachers = records.get("teachers", {})
        teacher = teachers.get(owner, {})
        if not teacher.get("uid") or set(teachers) != {owner} or set(classes) != set(scope.get("owned_classes", [])):
            return False
        if any(row.get("owner_id") != owner for row in classes.values()):
            return False
        memberships = {(r.get("class_id"), r.get("student_id")) for r in records.get("classMemberships", {}).values()}
        if {student for _, student in memberships} != set(students):
            return False
        uid_ids = {teacher["uid"]} | {r.get("uid") for r in students.values() if r.get("uid")}
        ids = {S.DOC_OWNER: {owner}, S.DOC_UID: uid_ids, S.DOC_TEACHER_UID: {teacher["uid"]},
               S.DOC_EMAIL: {_email_key(teacher.get("email", ""))}, S.DOC_CLASS: set(classes),
               S.DOC_STUDENT: set(students), S.WHERE_TEACHER: {owner}, S.WHERE_CLASS: set(classes),
               S.WHERE_ASSIGNMENT: set(assignments), S.WHERE_VERSION: set(versions),
               S.WHERE_MEDIA: set(records.get("answerMedia", {})), S.WHERE_STUDENT: set(students),
               S.WHERE_ACTIVITY: set(inquiry_activities), S.WHERE_GROUP: set(inquiry_groups),
               S.WHERE_VIDEO_ACTIVITY: set(video_activities),
               S.WHERE_ATTACHMENT: set(attachments), S.WHERE_TEMPLATE: set(lesson_templates)}
        relations = {"class_id": classes, "student_id": students, "assignment_id": assignments,
                     "answer_id": answers, "answer_version_id": versions, "version_id": versions,
                     "media_id": records.get("answerMedia", {}), "reviewer_id": students, "reviewee_id": students,
                     "activity_id": {**inquiry_activities, **video_activities},
                     "group_id": inquiry_groups}

        def references_exist(value):
            if isinstance(value, list):
                return all(references_exist(item) for item in value)
            if not isinstance(value, dict):
                return True
            if set(value) == {M.REFERENCE_MARK}:
                path = value[M.REFERENCE_MARK]
                parts = path.split("/") if isinstance(path, str) else []
                return len(parts) == 2 and parts[1] in records.get(parts[0], {})
            return all(references_exist(item) for item in value.values())

        for collection, rows in records.items():
            try:
                rule = S.rule_for(collection)
            except S.ScopeError:
                return False
            if not rule.links:
                return False
            for ident, row in rows.items():
                if not any((row.get(field) if field else ident) in ids[link] for link, field in rule.links):
                    return False
                external_grant = collection == "classTeacherGrants" and row.get("teacher_id") == owner
                for field, targets in relations.items():
                    if external_grant and field == "class_id":
                        if row.get(field) not in set(scope.get("grant_targets", {})) | set(classes):
                            return False
                        continue
                    if row.get(field) is not None and row[field] not in targets:
                        return False
                assignment = assignments.get(row.get("assignment_id"))
                class_id = row.get("class_id") or (assignment or {}).get("class_id")
                if assignment and row.get("class_id") and row["class_id"] != assignment.get("class_id"):
                    return False
                if class_id and row.get("student_id") and (class_id, row["student_id"]) not in memberships:
                    return False
                activity_id = row.get("activity_id")
                if activity_id and row.get("student_id"):
                    activity = inquiry_activities.get(activity_id) or video_activities.get(activity_id)
                    if not activity or (activity.get("class_id"), row["student_id"]) not in memberships:
                        return False
                group_id = row.get("group_id")
                if group_id and activity_id and (inquiry_groups.get(group_id) or {}).get("activity_id") != activity_id:
                    return False
                uploader_id = row.get("uploader_id")
                if activity_id and uploader_id in students:
                    activity = inquiry_activities.get(activity_id)
                    if not activity or (activity.get("class_id"), uploader_id) not in memberships:
                        return False
                for field, targets in (("answer_id", answers), ("answer_version_id", versions), ("version_id", versions)):
                    related = targets.get(row.get(field))
                    if related and any(row.get(key) is not None and related.get(key) is not None
                                       and row[key] != related[key] for key in ("assignment_id", "student_id", "answer_id")):
                        return False
                if not references_exist(row):
                    return False
        return True

    def _cleanup_rehearsal(self, namespace, created_collections, media_paths, marker_ref, *, uncertain=False):
        deleted = 0
        failures = 0
        for collection in sorted(created_collections):
            target = self._rehearsal_collection(namespace, collection)
            for ident, update_time in created_collections[collection].items():
                try:
                    if update_time is None:
                        raise ValueError("missing successful create update_time")
                    ref = self.db.collection(target).document(ident)
                    option = self.db.write_option(last_update_time=update_time)
                    ref.delete(option=option)
                    deleted += 1
                except Exception:
                    failures += 1
        media_bucket = self._media_bucket()
        media_deleted = 0
        remaining_media = []
        for path, generation in media_paths:
            try:
                if generation is None:
                    raise ValueError("missing successful upload generation")
                blob = media_bucket.blob(path)
                if blob.exists():
                    blob.delete(if_generation_match=int(generation))
                    media_deleted += 1
                if blob.exists():
                    remaining_media.append(path)
            except Exception:
                remaining_media.append(path)
        remaining = sum(1 for collection in created_collections
                        if next(iter(self.db.collection(self._rehearsal_collection(namespace, collection)).limit(1).stream()), None))
        if not remaining_media and not remaining and not failures and not uncertain:
            marker_ref.delete()
        return {"documents_deleted": deleted, "media_deleted": media_deleted,
                "marker_removed": not marker_ref.get().exists, "remaining_documents": remaining,
                "remaining_media": len(remaining_media),
                "verified": remaining == 0 and not remaining_media and not failures and not uncertain
                            and not marker_ref.get().exists}

    def _to_firestore(self, value, namespace=None):
        if isinstance(value, dict):
            keys = set(value.keys())
            if keys == {M.TIMESTAMP_MARK}:
                return datetime.fromisoformat(value[M.TIMESTAMP_MARK])
            if keys == {M.BYTES_MARK}:
                return base64.b64decode(value[M.BYTES_MARK])
            if keys == {M.GEOPOINT_MARK}:
                from google.cloud.firestore import GeoPoint
                point = value[M.GEOPOINT_MARK]
                return GeoPoint(point["latitude"], point["longitude"])
            if keys == {M.REFERENCE_MARK}:
                path = value[M.REFERENCE_MARK]
                if namespace:
                    collection, ident = path.split("/")
                    path = self._rehearsal_collection(namespace, collection) + "/" + ident
                return self.db.document(path)
            return {key: self._to_firestore(item, namespace) for key, item in value.items()}
        if isinstance(value, list):
            return [self._to_firestore(item, namespace) for item in value]
        return value
