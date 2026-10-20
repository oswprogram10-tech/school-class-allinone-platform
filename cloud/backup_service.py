"""Cloud backup, restore-preview, and rehearsal service (non-destructive).

This service copies a single teacher's Firestore documents and Storage object
bytes into a private backup bucket, verifies every piece by read-back, and
records an immutable manifest. It never deletes from the backup bucket (the
runtime IAM grants only create/get) and it never overwrites operating documents.

Guarantees and explicit limits:
- ``create_backup`` is chunked and resumable. Each call returns within the given
  deadline and persists its cursor in ``backupRuns``; a fresh process resumes.
- Every fragment and media object is written create-only, read back, and matched
  by SHA-256 before the run may become ``complete``.
- All source queries and document gets use one provider-issued Firestore
  read_time persisted on the run. Resumes reuse it and fail after one hour.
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
import mimetypes
import os
import re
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

POLICY_COLLECTION = "backupPolicies"
RUN_COLLECTION = "backupRuns"
REHEARSAL_COLLECTION = "backupRehearsals"

RUN_RUNNING = "running"
RUN_COMPLETE = "complete"
RUN_STALE = "stale"
RUN_FAILED = "failed"

LEASE_SECONDS = 120
DEFAULT_USER_DEADLINE = 25
DEFAULT_OPERATOR_DEADLINE = 40
MAX_IDS_PER_SET = 5000
MAX_TASKS = 110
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
                                                                       REHEARSAL_COLLECTION})
RESERVED_TARGETS = frozenset({"(default)", "default", "*", "all", "operational", "production"})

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
        except IdentityError as error:
            self._mark_failed(ref, error.code)
            raise
        finally:
            if token is not None:
                self._source_reader.reset(token)
        if result.get("status") == RUN_RUNNING:
            # Yield the lease so the same client (or a later scheduler tick) can
            # resume immediately; concurrent workers are still serialized by the
            # atomic transaction in _claim_lease.
            ref.update({"lease_expires_at": None})
        return result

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
        engine_sources = {}
        for row in self._where_in("engineStates", "class_id", owned_classes):
            try:
                source = S.engine_state_source(row.id, row.to_dict() or {})
            except S.ScopeError as error:
                raise IdentityError("엔진 체크포인트 정보가 올바르지 않습니다.", 503, error.code) from error
            if source["bytes"] > M.MAX_ENGINE_STATE_BYTES:
                raise IdentityError("엔진 체크포인트가 백업 한도를 초과했습니다.", 413, "BACKUP_TOO_LARGE")
            engine_sources[row.id] = source
        module_tasks = []
        for collection in ("gameModules", "gameModuleBackups", "gameShares", "gameSubmissions"):
            sources = {row.id: self._module_package_source(collection, row.id, row.to_dict() or {})
                       for row in self._where_in(collection, "owner_id", [owner_id])}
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
        inquiry_file_rows = self._where_in("inquiryFiles", "class_id", owned_classes)
        inquiry_file_ids = sorted(row.id for row in inquiry_file_rows)
        inquiry_active_file_ids = sorted(
            row.id for row in inquiry_file_rows if (row.to_dict() or {}).get("status") == "active")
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
                             ("inquiryFiles", inquiry_file_ids),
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
        if attachment_ids:
            media_tasks.append({"collection": "attachments", "ids": list(attachment_ids)})
        if media_ids:
            media_tasks.append({"collection": "answerMedia", "ids": list(media_ids)})
        if inquiry_active_file_ids:
            media_tasks.append({"collection": "inquiryFiles", "ids": list(inquiry_active_file_ids)})
        if engine_sources:
            media_tasks.append({"collection": "engineStates", "ids": sorted(engine_sources), "sources": engine_sources})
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
        }
        self._patch(ref, {"plan_object": entry["object"], "plan_sha256": entry["sha256"], "scope": scope,
                          "consistency": {"mode": SNAPSHOT_MODE, "epoch": epoch, "touched": []}})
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
        media_objects = int((ref.get().to_dict() or {}).get("counts", {}).get("media_objects", 0))
        self._patch(ref, {
            "cursor": {"task": task_index, "chunk": chunk_index,
                       "media": int(cursor.get("media", 0)), "verify": int(cursor.get("verify", 0))},
            "fragments": ordered, "next_seq": len(ordered),
            "counts": {"documents": sum(int(entry["count"]) for entry in ordered),
                       "media_objects": media_objects},
            "consistency": {"mode": SNAPSHOT_MODE, "epoch": epoch, "touched": touched},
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
                if collection == "engineStates":
                    if checkpoint is None:
                        raise IdentityError("엔진 백업 계획이 올바르지 않습니다.", 503, "BACKUP_STATE_INVALID")
                    raw = self._read_engine_checkpoint(source, checkpoint)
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
            if collection not in {"attachments", "answerMedia", "inquiryFiles"}:
                raise ValueError("unknown media family")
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
            if size > M.MAX_MEDIA_OBJECT_BYTES:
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
    def _read_engine_checkpoint(bucket, checkpoint):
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
                                "BACKUP_ENGINE_STATE_UNAVAILABLE") from error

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
        for snap in self.db.collection(POLICY_COLLECTION).where("enabled", "==", True).stream():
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
        return {"started": len(started), "runs": started, "skipped": skipped}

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
            "operational_activation": {
                "auth": "Firebase Auth 계정·비밀번호·세션은 Firestore 백업으로 복구되지 않는다. 필요 시 별도 운영자 절차.",
                "secret_manager": "AI API 키 복호화에는 Secret Manager의 마스터 키가 별도로 필요하다.",
                "runtime_state": "gameScopes/gameRooms 등 런타임 세션 문서는 복구 후 자동 활성화하지 않는다.",
                "identity": "teachers/uidMappings/teacherEmails/teacherRecovery의 인증 연결만 복구하며 비밀번호는 다루지 않는다.",
            },
            "allowlisted": "운영자 CLI는 (default) 또는 기존 자료가 있는 대상을 거부하고, 클라우드 자원을 생성하지 않는다.",
        }

    def restore_preview(self, actor, payload):
        owner_id = self._teacher(actor)
        payload = payload if isinstance(payload, dict) else {}
        run_id = payload.get("run_id")
        run = self._load_completed_run(owner_id, run_id)
        manifest = self._load_manifest(run)
        deep = payload.get("verify_hashes") is True
        report = self._verify_manifest_objects(manifest, deep)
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
        ]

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
                if entry["collection"] == "engineStates":
                    restored_engine_media[entry["id"]] = {"object": target_path,
                                                          "generation": int(generation)}
                result["media"].append({"id": entry["id"], "collection": entry["collection"],
                                        "object": target_path, "bytes": entry["bytes"], "verified": True})

            for collection, rows in records_by_collection.items():
                target = self._rehearsal_collection(namespace, collection)
                for ident, document in rows.items():
                    if collection == "engineStates":
                        document = {**document, **restored_engine_media[ident]}
                    if collection in {"gameModules", "gameModuleBackups", "gameShares", "gameSubmissions"}:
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
        engine_media = {entry["id"]: entry for entry in manifest.get("media", [])
                        if entry["collection"] == "engineStates"}
        engine_rows = records.get("engineStates", {})
        if set(engine_media) != set(engine_rows):
            return False
        for ident, row in engine_rows.items():
            try:
                source = S.engine_state_source(ident, row)
            except S.ScopeError:
                return False
            entry = engine_media[ident]
            if (entry.get("source_object") != source["object"]
                    or entry.get("source_generation") != source["generation"]
                    or entry.get("bytes") != source["bytes"] or entry.get("sha256") != source["sha256"]):
                return False
        for collection in ("gameModules", "gameModuleBackups", "gameShares", "gameSubmissions"):
            package_media = {entry["id"]: entry for entry in manifest.get("media", [])
                             if entry["collection"] == collection}
            if set(package_media) != set(records.get(collection, {})):
                return False
            for ident, row in records.get(collection, {}).items():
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
        owner = manifest.get("owner_id")
        classes = records.get("classes", {})
        students = records.get("students", {})
        inquiry_activities = records.get("inquiryActivities", {})
        inquiry_groups = records.get("inquiryGroups", {})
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
               S.WHERE_ACTIVITY: set(inquiry_activities), S.WHERE_GROUP: set(inquiry_groups)}
        relations = {"class_id": classes, "student_id": students, "assignment_id": assignments,
                     "answer_id": answers, "answer_version_id": versions, "version_id": versions,
                     "media_id": records.get("answerMedia", {}), "reviewer_id": students, "reviewee_id": students,
                     "activity_id": inquiry_activities, "group_id": inquiry_groups}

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
                    activity = inquiry_activities.get(activity_id)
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
