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
import hashlib
import hmac
import os
import threading
import time
from contextvars import ContextVar

from . import backup_manifest as M
from . import backup_scope as S
from .backup_schedule import (
    DEFAULT_SCHEDULE,
    SCHEDULE_CADENCES,
    TIME_OF_DAY_RE,
    UTC_OFFSET_RE,
    WEEKDAY_INDEX,
    due_period as _schedule_due_period,
    safe_schedule as _safe_schedule,
    validate_schedule as _validate_schedule,
)
from .backup_snapshot import MODE as SNAPSHOT_MODE
from .backup_oidc import verify_scheduler_request  # re-exported per the shared contract
from .identity import IdentityError, _timestamp

from .backup_due_runs import BackupDueRunsMixin
from .backup_media import BackupMediaMixin
from .backup_plan import BackupPlanMixin
from .backup_rehearsal import BackupRehearsalMixin
from .backup_restore import BackupRestoreMixin
from .backup_retention import BackupRetentionMixin
from .backup_run_engine import BackupRunEngineMixin
from .backup_shared import (CONFIRMATION_STATUSES, DEFAULT_OPERATOR_DEADLINE, DEFAULT_USER_DEADLINE,
                            LEASE_SECONDS, MAX_ACTIVE_RESTORE_DOCUMENTS,
                            MAX_ACTIVE_RESTORE_MEDIA_BYTES, MAX_ACTIVE_RESTORE_MEDIA_OBJECTS,
                            MAX_GET_CHUNK, MAX_IDS_PER_SET, MAX_QUERY_CHUNK, MAX_SNAPSHOT_RESTARTS,
                            MAX_TASKS, NAMESPACE_RE, OPERATIONAL_COLLECTIONS, POLICY_COLLECTION,
                            PRIVACY_STATUSES, REHEARSAL_COLLECTION, RESERVED_TARGETS,
                            RESTORE_COLLECTIONS, RESTORE_LOCK_COLLECTION,
                            RESTORE_OPERATION_COLLECTION, RESTORE_OPERATION_ID_RE,
                            RESTORE_STATE_COLLECTIONS, RETENTION_STATUSES, RUN_COLLECTION,
                            RUN_COMPLETE, RUN_DELETED, RUN_DELETING, RUN_FAILED, RUN_RUNNING,
                            RUN_STALE, _LOGGER, _default_policy, _external_module_row, _in_chunks,
                            _now, validate_restore_target)
from . import core_store

__all__ = ["BackupService", "verify_scheduler_request", "validate_restore_target"]


class BackupService(BackupRetentionMixin, BackupRunEngineMixin, BackupPlanMixin, BackupMediaMixin,
                    BackupDueRunsMixin, BackupRestoreMixin, BackupRehearsalMixin):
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
        profile = core_store.teacher_doc(self.db, teacher_id).get()
        if not profile.exists or (profile.to_dict() or {}).get("active") is not True:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return teacher_id

    def _teacher_uid(self, teacher_id):
        profile = core_store.teacher_doc(self.db, teacher_id).get()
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
