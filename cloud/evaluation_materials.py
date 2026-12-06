"""Evaluation service for Phase 4: OCR, AI workflows, evidence, portfolios,
school record drafts, and retention/deletion workflows in Firebase.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone

from .identity import IdentityError, _email_key, _timestamp
from .evaluation_common import _iso, _text
from .evaluation_exports import EvaluationExportsMixin
from .evaluation_ai import EvaluationAIMixin
from .evaluation_ai_workflow import EvaluationAIWorkflowMixin
from .evaluation_ai_live import EvaluationAILiveWorkflowMixin
from .evaluation_media import EvaluationMediaMixin
from .evaluation_ocr import EvaluationOCRMixin
from .evaluation_growth import EvaluationGrowthMixin
from .evaluation_retention_logic import retention_deletion_preview_hash
from . import core_store


def _is_before_retention_cutoff(value, cutoff_iso):
    """Fail closed for missing or malformed timestamps in linked AI draft history."""
    normalized = _iso(value)
    if not isinstance(normalized, str) or not normalized.strip():
        return False
    try:
        created_at = datetime.fromisoformat(normalized.replace("Z", "+00:00"))
        cutoff = datetime.fromisoformat(cutoff_iso.replace("Z", "+00:00"))
        if created_at.tzinfo is None or cutoff.tzinfo is None:
            return False
        return created_at.astimezone(timezone.utc) < cutoff.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return False


def _expired_game_content_records(db, class_id, cutoff_iso):
    """Collect only closed game sessions and their student result documents."""
    result = {"gameContentSessions": [], "gameContentAttempts": [], "gameContentProgress": [], "gameRooms": [],
              "gameSdkContentProgress": []}
    for snap in db.collection("gameContentSessions").where("class_id", "==", class_id).stream():
        session = snap.to_dict() or {}
        if session.get("status") not in {"stopped", "completed", "ended"}:
            continue
        if not _is_before_retention_cutoff(session.get("ended_at") or session.get("completed_at") or session.get("created_at"), cutoff_iso):
            continue
        result["gameContentSessions"].append({"id": snap.id, **session})
        for collection in ("gameContentAttempts", "gameContentProgress"):
            for child in db.collection(collection).where("session_id", "==", snap.id).stream():
                row = child.to_dict() or {}
                if row.get("class_id") == class_id:
                    result[collection].append({"id": child.id, **row})
    # Pairs found by students of SDK games that used a content set: expired by their last check, never
    # while their run is still the running one of its room.
    running = {(data.get("game_id"), data.get("run_id")) for data in
               (room.to_dict() or {} for room in db.collection("gameRooms").where("class_id", "==", class_id).stream())
               if data.get("status") == "running"}
    for child in db.collection("gameSdkContentProgress").where("class_id", "==", class_id).stream():
        row = child.to_dict() or {}
        if (row.get("game_id"), row.get("run_id")) in running:
            continue
        if _is_before_retention_cutoff(row.get("updated_at"), cutoff_iso):
            result["gameSdkContentProgress"].append({"id": child.id, **row})
    expired_session_ids = {row["id"] for row in result["gameContentSessions"]}
    if expired_session_ids:
        # The existing game room stores student display names for reconnection.
        # Remove only rooms explicitly linked to these expired content sessions;
        # independent game room state remains outside this retention action.
        for room in db.collection("gameRooms").where("class_id", "==", class_id).stream():
            data = room.to_dict() or {}
            if data.get("content_session_id") in expired_session_ids:
                result["gameRooms"].append({"id": room.id, **data})
    return result


def _game_content_record_ids(records):
    return [f"{collection}:{row['id']}" for collection, rows in records.items() for row in rows]


def _expired_classroom_diagnostic_records(db, class_id, cutoff_iso):
    """Collect only closed, expired diagnosis sessions and their dependent records.

    The per-class pointer is deliberately preserved: it is small routing state,
    may have changed concurrently, and an ended session referenced as
    ``last_session_id`` is harmless when its session document is absent.
    """
    result = {
        "classroomDiagnosticSessions": [],
        "classroomDiagnosticSubmissions": [],
        "classroomDiagnosticEvents": [],
    }
    for snap in db.collection("classroomDiagnosticSessions").where("class_id", "==", class_id).stream():
        session = snap.to_dict() or {}
        # Never delete active sessions, and fail closed if the end timestamp is
        # missing or malformed rather than substituting a creation timestamp.
        if session.get("status") != "ended" or not _is_before_retention_cutoff(session.get("ended_at"), cutoff_iso):
            continue
        result["classroomDiagnosticSessions"].append({"id": snap.id, **session})
        for collection in ("classroomDiagnosticSubmissions", "classroomDiagnosticEvents"):
            for child in db.collection(collection).where("session_id", "==", snap.id).stream():
                row = child.to_dict() or {}
                if row.get("class_id") == class_id:
                    # Preserve the source record's ``id`` value (event records
                    # use a numeric sequence) while retaining its Firestore key.
                    result[collection].append({**row, "document_id": child.id})
    return result


def _classroom_diagnostic_record_ids(records):
    return [f"{collection}:{row.get('document_id') or row['id']}"
            for collection, rows in records.items() for row in rows]


def _expired_guardian_reports(db, class_id, cutoff_iso):
    """Collect class-scoped parent summaries past the approved retention cutoff."""
    rows = []
    for snap in db.collection("guardianReports").where("class_id", "==", class_id).stream():
        report = snap.to_dict() or {}
        if _is_before_retention_cutoff(report.get("created_at"), cutoff_iso):
            rows.append({"id": snap.id, **report})
    return rows


# B02/B03/B04 records follow the same approved class retention period as the
# guardian summaries they belong to. The first present timestamp is used and
# malformed/missing values fail closed (they are never deleted automatically).
# Mutable heads use their last update so a recent edit/correction cannot be
# deleted while its older children remain. Immutable history uses its own
# event time.
_GUARDIAN_ENGAGEMENT_RETENTION_FIELDS = (
    ("guardianMessages", ("created_at",)),
    ("guardianTranslationDrafts", ("created_at",)),
    ("guardianNotices", ("updated_at", "created_at")),
    ("guardianNoticeVersions", ("published_at",)),
    ("guardianNoticeReads", ("first_read_at", "read_at")),
    ("guardianNoticeReplies", ("created_at",)),
    ("attendanceRecords", ("updated_at", "created_at")),
    ("attendanceChanges", ("changed_at",)),
    ("guardianAbsenceNotices", ("updated_at", "created_at")),
)


def _expired_guardian_engagement(db, class_id, cutoff_iso):
    """Collect expired messages, notices, replies, and attendance for a class.

    A notice head that is past the cutoff takes its version snapshots, reads and
    replies with it even if one of those child rows was touched recently. This
    avoids leaving orphaned consent/read state after the notice itself is gone.
    """
    result = {collection: [] for collection, _ in _GUARDIAN_ENGAGEMENT_RETENTION_FIELDS}
    expired_notice_ids = set()
    for snap in db.collection("guardianNotices").where("class_id", "==", class_id).stream():
        row = snap.to_dict() or {}
        if _is_before_retention_cutoff(row.get("updated_at") or row.get("created_at"), cutoff_iso):
            result["guardianNotices"].append({"id": snap.id, **row})
            expired_notice_ids.add(snap.id)
    for collection, fields in _GUARDIAN_ENGAGEMENT_RETENTION_FIELDS:
        if collection == "guardianNotices":
            continue
        for snap in db.collection(collection).where("class_id", "==", class_id).stream():
            row = snap.to_dict() or {}
            stamp = next((row.get(field) for field in fields if row.get(field) is not None), None)
            if row.get("notice_id") in expired_notice_ids or _is_before_retention_cutoff(stamp, cutoff_iso):
                result[collection].append({"id": snap.id, **row})
    return result


def _guardian_engagement_record_ids(records):
    return [f"{collection}:{row['id']}" for collection, rows in records.items() for row in rows]


# Server-type game saves and engine checkpoints (GAME-V3d). The id formats are the
# same ones cloud/backup_scope.py checks before touching Storage.
_STATE_INSTALL_ID = re.compile(r"[A-Za-z0-9_-]{1,200}")
_STATE_GAME_ID = re.compile(r"[A-Za-z0-9_-]{1,100}")
_STATE_CLASS_ID = re.compile(r"[A-Za-z0-9_.:-]{1,200}")


def _game_state_scope(collection, doc_id, row, class_id):
    """Return the Storage prefix of one state pointer, or None if it cannot be proven.

    The prefix is built only from values that agree with each other: the document
    id, the ids stored in the document, and the class being deleted. A class id
    made of dots (a path segment like ``..``) is refused.
    """
    if not isinstance(class_id, str) or not _STATE_CLASS_ID.fullmatch(class_id) or ".." in class_id \
            or class_id.strip(".") == "":
        return None
    if row.get("class_id") != class_id or not isinstance(doc_id, str):
        return None
    if collection == "serverGameStates":
        owner = row.get("install_id")
        pattern, root = _STATE_INSTALL_ID, "server-game-states"
    else:
        owner = row.get("game_id")
        pattern, root = _STATE_GAME_ID, "engines"
    if not isinstance(owner, str) or not pattern.fullmatch(owner) or doc_id != owner + "__" + class_id:
        return None
    return f"{root}/{owner}/{class_id}/"


def _expired_game_states(db, class_id, cutoff_iso):
    """Collect expired game save pointers of one class (Firestore only, no Storage).

    A pointer is expired when its ``updated_at`` is before the cutoff; a save newer
    than the cutoff, or with a missing or malformed time, is never collected.
    Pointers whose id and stored values disagree are not collected either and are
    listed in ``needs_review`` (ids only, never contents).
    """
    result = {"serverGameStates": [], "engineStates": [], "engineLeases": [], "needs_review": []}
    for collection in ("serverGameStates", "engineStates"):
        for snap in db.collection(collection).where("class_id", "==", class_id).stream():
            row = snap.to_dict() or {}
            prefix = _game_state_scope(collection, snap.id, row, class_id)
            if prefix is None:
                result["needs_review"].append({"collection": collection, "id": snap.id, "reason": "id_mismatch"})
                continue
            if not _is_before_retention_cutoff(row.get("updated_at"), cutoff_iso):
                continue
            result[collection].append({"id": snap.id, "prefix": prefix})
            if collection == "engineStates":
                lease = db.collection("engineLeases").document(snap.id).get()
                if lease.exists and (lease.to_dict() or {}).get("class_id") == class_id:
                    result["engineLeases"].append({"id": snap.id})
    return result


def _game_state_record_ids(records):
    return [f"{collection}:{row['id']}" for collection in ("serverGameStates", "engineStates", "engineLeases")
            for row in records[collection]]


class EvaluationMaterialsService(EvaluationExportsMixin, EvaluationOCRMixin, EvaluationAILiveWorkflowMixin, EvaluationAIMixin, EvaluationMediaMixin, EvaluationAIWorkflowMixin, EvaluationGrowthMixin):
    """Composes Phase 4 evaluation workflows while keeping shared data and auth state.
    """

    def __init__(self, identity_service, assessment_service=None):
        self.identity = identity_service
        self.db = identity_service.db
        self.settings = identity_service.settings
        self.assessment = assessment_service
        self._retention_recovery_lock = threading.Lock()
        self._retention_last_recovery_at = 0.0
        try:
            if self.settings.mode == "emulator":
                storage_host = os.environ.get("STORAGE_EMULATOR_HOST") or os.environ.get("FIREBASE_STORAGE_EMULATOR_HOST", "127.0.0.1:9199")
                if not storage_host.startswith("http"):
                    storage_host = f"http://{storage_host}"
                os.environ["STORAGE_EMULATOR_HOST"] = storage_host
                from google.auth.credentials import AnonymousCredentials
                from google.cloud import storage as gcs
                gcs_client = gcs.Client(project=self.settings.project_id, credentials=AnonymousCredentials())
                self.bucket = gcs_client.bucket(f"{self.settings.project_id}.appspot.com")
            else:
                from firebase_admin import storage
                self.storage = storage
                self.bucket = storage.bucket(os.environ.get("THINKGROW_MEDIA_BUCKET") or f"{self.settings.project_id}.appspot.com", app=identity_service.app)
        except Exception as error:
            raise IdentityError("Firebase Storage 연동 구성 요소가 설정되지 않았습니다.", 503, "STORAGE_UNAVAILABLE") from error

    def _retention_backup_bucket(self):
        """Return a dedicated, retention-locked backup bucket; emulator uses its isolated bucket."""
        if self.settings.mode == "emulator":
            return self.bucket

        bucket_name = os.environ.get("THINKGROW_RETENTION_BACKUP_BUCKET", "").strip()
        if not bucket_name:
            raise IdentityError(
                "삭제 전 백업용 Cloud Storage 버킷이 설정되지 않았습니다.",
                503, "BACKUP_BUCKET_NOT_CONFIGURED"
            )
        if bucket_name == getattr(self.bucket, "name", None):
            raise IdentityError(
                "보존 백업은 학생 미디어와 분리된 전용 버킷이어야 합니다.",
                503, "BACKUP_BUCKET_MUST_BE_SEPARATE"
            )

        backup_bucket = self.storage.bucket(bucket_name, app=self.identity.app)
        try:
            backup_bucket.reload()
        except Exception as error:
            raise IdentityError(
                "보존 백업 버킷을 확인할 수 없습니다.", 503, "BACKUP_BUCKET_UNAVAILABLE"
            ) from error

        effective_time = getattr(backup_bucket, "retention_policy_effective_time", None)
        effective_timestamp = _timestamp(effective_time) if effective_time else None
        if (getattr(backup_bucket, "retention_policy_locked", False) is not True
                or type(getattr(backup_bucket, "retention_period", None)) is not int
                or backup_bucket.retention_period < 1
                or effective_timestamp is None
                or effective_timestamp > time.time()):
            raise IdentityError(
                "보존 백업 버킷에 유효한 잠금형 보존 정책이 설정되지 않았습니다.",
                503, "BACKUP_BUCKET_NOT_LOCKED"
            )
        return backup_bucket

    def _store_retention_backup(self, backup_bucket, backup_path, backup_content):
        payload = json.dumps(backup_content, ensure_ascii=False, default=str).encode("utf-8")
        expected_hash = hashlib.sha256(payload).hexdigest()
        blob = backup_bucket.blob(backup_path)
        try:
            # Generation precondition makes this key create-only even if an ID collision occurs.
            blob.upload_from_string(payload, content_type="application/json", if_generation_match=0)
            blob.reload()
            if blob.size != len(payload) or not blob.generation:
                raise ValueError("backup object size or generation did not verify")
            saved = blob.download_as_bytes()
            if not hmac.compare_digest(hashlib.sha256(saved).hexdigest(), expected_hash):
                raise ValueError("backup object checksum did not verify")
        except Exception as error:
            raise IdentityError(
                "삭제 전 백업을 안전하게 저장·검증하지 못해 삭제를 중단했습니다.",
                500, "BACKUP_VERIFICATION_FAILED"
            ) from error
        return blob

    def _delete_retention_blob(self, item):
        media_id = item.get("id")
        if not media_id:
            raise ValueError("retention journal contains a media item without an id")
        blob = self.bucket.blob(f"media/{media_id}")
        if not blob.exists():
            return
        generation = item.get("storage_generation")
        try:
            if generation is not None:
                blob.delete(if_generation_match=int(generation))
            else:
                blob.delete()
        except Exception:
            # A concurrent retry may have removed the same object already.
            if blob.exists():
                raise

    def _delete_retention_object(self, name):
        """Delete one Storage object by full name; a missing object is not an error.

        Same failure handling as ``_delete_retention_blob`` (which is fixed to the
        ``media/`` prefix): a failed delete is raised unless the object is gone.
        Returns True when this call deleted it.
        """
        blob = self.bucket.blob(name)
        if not blob.exists():
            return False
        try:
            blob.delete()
        except Exception:
            # A concurrent retry may have removed the same object already.
            if blob.exists():
                raise
            return False
        return True

    def _purge_expired_game_states(self, class_id, cutoff_iso, expired):
        """Delete the Storage objects of each expired game save, one pointer at a time.

        Every pointer is read again first and must still be this class's and still
        be older than the cutoff. Objects are listed only under the prefix built from
        the validated pointer, and a name outside that prefix is never deleted.
        A pointer whose objects cannot all be deleted is held back (its documents are
        left for the next run). Returns ``(purged, objects_deleted, held)``; only
        ``purged`` pointers may have their documents deleted.
        """
        purged = {"serverGameStates": [], "engineStates": [], "engineLeases": []}
        held = []
        objects_deleted = 0
        lease_ids = {item["id"] for item in expired["engineLeases"]}
        for collection in ("serverGameStates", "engineStates"):
            for item in expired[collection]:
                snap = self.db.collection(collection).document(item["id"]).get()
                if not snap.exists:
                    continue
                row = snap.to_dict() or {}
                prefix = item["prefix"]
                if (_game_state_scope(collection, item["id"], row, class_id) != prefix
                        or not _is_before_retention_cutoff(row.get("updated_at"), cutoff_iso)):
                    held.append({"collection": collection, "id": item["id"], "reason": "changed_since_preview"})
                    continue
                names = set()
                if collection == "serverGameStates":
                    pointers = [row.get("object")]
                    for retired in row.get("retired_objects") or []:
                        pointers.append(retired.get("object") if isinstance(retired, dict) else None)
                    names.update(name for name in pointers if isinstance(name, str) and name.startswith(prefix))
                try:
                    names.update(blob.name for blob in self.bucket.list_blobs(prefix=prefix)
                                 if isinstance(blob.name, str) and blob.name.startswith(prefix))
                    for name in sorted(names):
                        if self._delete_retention_object(name):
                            objects_deleted += 1
                except Exception:
                    held.append({"collection": collection, "id": item["id"], "reason": "object_delete_failed"})
                    continue
                purged[collection].append(item)
                if collection == "engineStates" and item["id"] in lease_ids:
                    purged["engineLeases"].append({"id": item["id"]})
        return purged, objects_deleted, held

    def _complete_retention_storage_cleanup(self, operation_ref, operation):
        failed = []
        for item in operation.get("media_blobs", []):
            try:
                self._delete_retention_blob(item)
            except Exception as error:
                failed.append({"media_id": item.get("id"), "error_type": type(error).__name__})

        if failed:
            now = datetime.now(timezone.utc)
            attempt = int(operation.get("cleanup_attempts", 0)) + 1
            update = {
                "status": "pending_storage_cleanup",
                "executed": False,
                "cleanup_attempts": attempt,
                "failed_media": failed,
                "last_attempt_at": now,
            }
            try:
                operation_ref.update(update)
            except Exception as error:
                self._retention_last_recovery_at = 0.0
                raise IdentityError(
                    f"Storage 정리 결과를 작업 기록에 저장하지 못했습니다. 작업 번호 {operation_ref.id}를 확인해 주세요.",
                    503, "RETENTION_CLEANUP_JOURNAL_FAILED"
                ) from error
            self._retention_last_recovery_at = 0.0
            return False

        now = datetime.now(timezone.utc)
        completed = {
            "status": "completed",
            "executed": True,
            "cleanup_attempts": int(operation.get("cleanup_attempts", 0)) + 1,
            "failed_media": [],
            "completed_at": now,
        }
        try:
            operation_ref.update(completed)
        except Exception as error:
            self._retention_last_recovery_at = 0.0
            raise IdentityError(
                f"Storage 정리는 완료됐지만 완료 상태를 기록하지 못했습니다. 작업 번호 {operation_ref.id}를 확인해 주세요.",
                503, "RETENTION_CLEANUP_JOURNAL_FAILED"
            ) from error
        return True

    @staticmethod
    def _commit_retention_batch(batch):
        batch.commit()

    def recover_pending_retention_deletions(self, force=False):
        """Resume persisted cleanup jobs after a restart; all blob deletes are idempotent."""
        if not self._retention_recovery_lock.acquire(blocking=False):
            return {"recovered": 0, "pending": 0, "busy": True}
        try:
            now_mono = time.monotonic()
            if not force and now_mono - self._retention_last_recovery_at < 30:
                return {"recovered": 0, "pending": 0, "throttled": True}
            self._retention_last_recovery_at = now_mono

            recovered = 0
            pending = 0
            logs = self.db.collection("retentionDeletionLogs")
            for snap in logs.where("status", "==", "prepared").stream():
                # The Firestore delete batch and transition to pending are atomic.
                # A still-prepared journal therefore means no records were deleted.
                try:
                    snap.reference.update({
                        "status": "aborted",
                        "executed": False,
                        "recovery_note": "중단된 사전 준비 작업을 안전하게 취소했습니다.",
                        "updated_at": datetime.now(timezone.utc),
                    })
                except Exception as error:
                    raise IdentityError(
                        f"삭제 준비 작업의 상태를 정리하지 못했습니다. 작업 번호 {snap.id}를 확인해 주세요.",
                        503, "RETENTION_RECOVERY_JOURNAL_FAILED"
                    ) from error
            for snap in logs.where("status", "==", "pending_storage_cleanup").stream():
                operation = snap.to_dict() or {}
                if self._complete_retention_storage_cleanup(snap.reference, operation):
                    recovered += 1
                else:
                    pending += 1
            return {"recovered": recovered, "pending": pending, "busy": False}
        finally:
            self._retention_recovery_lock.release()

    def _teacher(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        return actor["id"]

    def _student(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        return actor["id"]

    def _teacher_uid(self, actor):
        teacher_id = self._teacher(actor)
        teacher = core_store.teacher_doc(self.db, teacher_id).get()
        profile = teacher.to_dict() if teacher.exists else None
        uid = profile.get("uid") if profile else None
        if not isinstance(uid, str) or not uid:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return uid

    # --------------------------------------------------------------------------
    # 5. Local Evidence Search & Registration
    # --------------------------------------------------------------------------
    def search_local_evidence(self, actor, payload):
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        actor_id = actor["id"]
        role = actor.get("role")
        query = _text(payload.get("query", ""), "검색어", 200)
        class_id = payload.get("class_id")
        subject = payload.get("subject")

        results = []
        # 1. Search standards in curriculum
        standards_query = self.db.collection("standards")
        if subject:
            standards_query = standards_query.where("subject", "==", subject)
        for doc in standards_query.stream():
            row = doc.to_dict()
            comb = f"{row.get('content_area', '')} {row.get('body', '')}"
            if query.lower() in comb.lower():
                idx = comb.lower().find(query.lower())
                start = max(0, idx - 40)
                end = min(len(comb), idx + len(query) + 40)
                results.append({
                    "source_type": "curriculum",
                    "source_id": row.get("code", doc.id),
                    "version": "2022_revised",
                    "title": f"[{row.get('code')}] {row.get('content_area')}",
                    "excerpt": comb[start:end],
                    "verbatim_match": True,
                    "access_scope": "public_curriculum",
                    "reviewer_id": "moe",
                    "used_at": datetime.now(timezone.utc).isoformat(),
                })

        # 2. Search local evidence records (exemplars)
        for doc in self.db.collection("localEvidenceRecords").where("status", "==", "active").stream():
            row = doc.to_dict()
            can_read = (row.get("author_id") == actor_id) or (row.get("is_shared") is True)
            if can_read and query.lower() in (row.get("content", "").lower() + " " + row.get("title", "").lower()):
                results.append({
                    "source_type": row.get("source_type", "exemplar"),
                    "source_id": doc.id,
                    "version": "1",
                    "title": row.get("title", "모범 답안"),
                    "excerpt": row.get("content", "")[:150],
                    "verbatim_match": True,
                    "access_scope": "shared_exemplar" if row.get("is_shared") else "private_exemplar",
                    "reviewer_id": row.get("author_id"),
                    "used_at": datetime.now(timezone.utc).isoformat(),
                })

        # 3. Search class student answers
        if class_id and role == "teacher" and self.assessment:
            uid = self._teacher_uid(actor)
            self.identity.authorize_teacher_class(uid, class_id, action="read")
            for a_snap in self.db.collection("assignments").where("class_id", "==", class_id).stream():
                aid = a_snap.id
                prob_title = a_snap.to_dict().get("snapshot", {}).get("title", "")
                for v_snap in self.db.collection("answerVersions").where("assignment_id", "==", aid).stream():
                    v = v_snap.to_dict()
                    body = v.get("body", "")
                    if query.lower() in body.lower():
                        results.append({
                            "source_type": "class_answer",
                            "source_id": v["id"],
                            "version": str(v.get("version", 1)),
                            "title": f"{prob_title} - 학생 답안",
                            "excerpt": body[:150],
                            "verbatim_match": True,
                            "access_scope": f"class:{class_id}",
                            "reviewer_id": actor_id,
                            "used_at": datetime.now(timezone.utc).isoformat(),
                        })

        has_evidence = len(results) > 0
        return {
            "query": query,
            "results": results,
            "has_evidence": has_evidence,
            "status": "found" if has_evidence else "no_evidence",
            "fallback": "근거 없음 (교사 직접 검토 경로를 이용해 주세요.)" if not has_evidence else None,
        }

    def register_local_evidence(self, actor, payload):
        teacher_id = self._teacher(actor)
        source_type = payload.get("source_type", "exemplar")
        title = _text(payload.get("title"), "근거 제목", 200)
        content = _text(payload.get("content"), "근거 내용", 10000)
        class_id = payload.get("class_id")
        is_shared = payload.get("is_shared") is True

        if class_id:
            uid = self._teacher_uid(actor)
            self.identity.authorize_teacher_class(uid, class_id, action="read")

        eid = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        doc = {
            "id": eid,
            "source_type": source_type,
            "source_id": eid,
            "title": title,
            "content": content,
            "class_id": class_id,
            "author_id": teacher_id,
            "is_shared": is_shared,
            "status": "active",
            "created_at": now,
        }
        self.db.collection("localEvidenceRecords").document(eid).set(doc)
        core_store.audit_log_doc(self.db, uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "register_evidence", "target_type": "local_evidence",
            "target_id": eid, "details": {"title": title, "is_shared": is_shared}, "created_at": now
        })
        return {"status": "registered", "evidence_id": eid}

    def revoke_local_evidence(self, actor, evidence_id):
        teacher_id = self._teacher(actor)
        doc_ref = self.db.collection("localEvidenceRecords").document(evidence_id)
        snap = doc_ref.get()
        if not snap.exists:
            raise IdentityError("근거 자료를 찾을 수 없습니다.", 404, "NOT_FOUND")
        if snap.to_dict().get("author_id") != teacher_id:
            raise IdentityError("본인이 등록한 근거 자료만 철회할 수 있습니다.", 403, "ACCESS_DENIED")

        now = datetime.now(timezone.utc)
        doc_ref.update({"status": "revoked", "revoked_at": now})
        core_store.audit_log_doc(self.db, uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "revoke_evidence", "target_type": "local_evidence",
            "target_id": evidence_id, "created_at": now
        })
        return {"status": "revoked", "evidence_id": evidence_id}

    # --------------------------------------------------------------------------





    # --------------------------------------------------------------------------
    # 9. Retention & Deletion Policy
    # --------------------------------------------------------------------------
    def get_retention_policy(self, actor, class_id):
        self._teacher(actor)
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="read")

        pol_snap = self.db.collection("retentionPolicies").document(class_id).get()
        if not pol_snap.exists:
            return {
                "class_id": class_id,
                "status": "unconfigured",
                "retention_days": None,
                "message": "학교 보존·삭제 정책이 아직 설정되지 않았습니다. 학사 및 개인정보 처리 기준이 확정되기 전에는 보존 기간이 지정되지 않으며 자동 삭제는 실행되지 않습니다.",
                "backup_rule": "separate_locked_bucket_required",
                "scopes": {}
            }
        return pol_snap.to_dict()

    def save_retention_policy(self, actor, payload):
        teacher_id = self._teacher(actor)
        self._teacher_uid(actor)
        class_id = _text(payload.get("class_id"), "학급 ID", 64)
        c_snap = core_store.class_doc(self.db, class_id).get()
        if not c_snap.exists or c_snap.to_dict().get("owner_id") != teacher_id:
            raise IdentityError("본인의 학급에 대해서만 보존 정책을 설정할 수 있습니다.", 403, "ACCESS_DENIED")

        raw_days = payload.get("retention_days")
        if raw_days is None:
            raise IdentityError("보존 기간(일)을 명시적으로 입력해 주세요.", 400, "INVALID_REQUEST")
        try:
            retention_days = int(raw_days)
        except (ValueError, TypeError):
            raise IdentityError("보존 기간(일)을 숫자로 입력해 주세요.", 400, "INVALID_REQUEST")
        if retention_days < 1:
            raise IdentityError("보존 기간은 1일 이상이어야 합니다.", 400, "INVALID_REQUEST")

        external_ai_approved = bool(payload.get("external_ai_approved") is True)

        approver_2 = payload.get("approver_2") or payload.get("approver_2_id")
        if not approver_2:
            raise IdentityError("2차 승인자(동료 교사 또는 관리자)를 지정해야 합니다.", 400, "INVALID_REQUEST")

        # Resolve approver 2
        app2_snap = core_store.teacher_doc(self.db, approver_2).get()
        if not app2_snap.exists:
            # Maybe provided email
            email_key = _email_key(approver_2)
            idx = self.db.collection("teacherEmails").document(email_key).get()
            if idx.exists:
                app2_uid = idx.to_dict().get("uid")
                m_snap = self.db.collection("uidMappings").document(app2_uid).get()
                app2_id = (m_snap.to_dict() or {}).get("app_user_id")
                app2_snap = core_store.teacher_doc(self.db, app2_id).get() if app2_id else None
        if not app2_snap or not app2_snap.exists or app2_snap.to_dict().get("active") is not True:
            raise IdentityError("유효한 2차 승인자(교사)를 찾을 수 없습니다.", 404, "NOT_FOUND")

        app2_id = app2_snap.id
        if app2_id == teacher_id:
            raise IdentityError("1차 승인자와 2차 승인자는 서로 다른 교사여야 합니다.", 400, "INVALID_REQUEST")

        status = "pending_second_approval"
        now = datetime.now(timezone.utc)
        doc = {
            "class_id": class_id,
            "retention_days": retention_days,
            "external_ai_approved": external_ai_approved,
            "status": status,
            "policy_version": 1,
            "approver_1": teacher_id,
            "approver_2": app2_id,
            "approved_at": None,
            "backup_retention_rule": "locked_bucket_retention",
            "scope_breakdown": {"db": True, "media": True, "transcripts": True, "ai_authoring_jobs": True},
            "updated_at": now,
        }
        self.db.collection("retentionPolicies").document(class_id).set(doc)
        core_store.audit_log_doc(self.db, uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "save_retention_policy", "target_type": "retention_policy",
            "target_id": class_id, "details": {"status": status, "approver_1": teacher_id, "approver_2": app2_id, "external_ai_approved": external_ai_approved},
            "created_at": now
        })
        return {
            "status": status,
            "class_id": class_id,
            "approver_1": teacher_id,
            "approver_2": app2_id,
            "external_ai_approved": external_ai_approved,
            "message": "보유 정책 초안이 저장되었습니다. 2차 승인자의 비밀번호 확인 인증 후 최종 승인 상태로 전환됩니다."
        }

    def confirm_retention_policy(self, actor, payload):
        teacher_id = self._teacher(actor)
        class_id = _text(payload.get("class_id"), "학급 ID", 64)
        password = payload.get("password")
        if not password:
            raise IdentityError("2차 승인을 위해 비밀번호를 입력해 주세요.", 400, "INVALID_REQUEST")

        pol_ref = self.db.collection("retentionPolicies").document(class_id)
        pol_snap = pol_ref.get()
        if not pol_snap.exists:
            raise IdentityError("해당 학급의 보존 정책이 존재하지 않습니다.", 404, "NOT_FOUND")
        pol = pol_snap.to_dict()
        if pol.get("approver_2") != teacher_id:
            raise IdentityError("지정된 2차 승인자 본인만 정책을 승인할 수 있습니다.", 403, "ACCESS_DENIED")

        # Verify password via Firebase Auth
        t_snap = core_store.teacher_doc(self.db, teacher_id).get()
        email = (t_snap.to_dict() or {}).get("email")
        try:
            self.identity._auth_request("signInWithPassword", {"email": email, "password": password, "returnSecureToken": True})
        except Exception:
            raise IdentityError("2차 승인자의 비밀번호가 일치하지 않습니다.", 403, "INVALID_CREDENTIALS")

        now = datetime.now(timezone.utc)
        pol_ref.update({
            "status": "approved",
            "approved_at": now,
            "updated_at": now,
        })
        core_store.audit_log_doc(self.db, uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "confirm_retention_policy", "target_type": "retention_policy",
            "target_id": class_id, "details": {"status": "approved"}, "created_at": now
        })
        return {
            "status": "approved",
            "class_id": class_id,
            "external_ai_approved": pol.get("external_ai_approved") is True,
            "approved_at": _iso(now),
            "message": "2차 승인이 완료되어 보유·삭제 정책이 확정되었습니다."
        }

    def preview_retention_deletion(self, actor, class_id):
        self._teacher(actor)
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="read")

        pol_snap = self.db.collection("retentionPolicies").document(class_id).get()
        if not pol_snap.exists or pol_snap.to_dict().get("status") != "approved":
            return {
                "class_id": class_id,
                "can_execute": False,
                "reason": "보유·삭제 정책이 확정 및 2인 승인되지 않아 삭제 대상을 계산할 수 없습니다.",
                "expired_items_count": 0,
                "details": []
            }
        pol = pol_snap.to_dict()
        days = pol.get("retention_days")
        if not days or days < 1:
            return {
                "class_id": class_id,
                "can_execute": False,
                "reason": "보존 기간이 올바르게 설정되지 않았습니다.",
                "expired_items_count": 0,
                "details": []
            }
        cutoff_sec = time.time() - (days * 86400)
        cutoff_iso = datetime.fromtimestamp(cutoff_sec, timezone.utc).isoformat()

        # Find expired answer versions
        expired_versions = []
        distinct_answers = set()
        v_ids = set()
        for asgn_snap in self.db.collection("assignments").where("class_id", "==", class_id).stream():
            aid = asgn_snap.id
            prob_title = asgn_snap.to_dict().get("snapshot", {}).get("title", "")
            seen_vids = set()
            v_snaps = list(self.db.collection("answerVersions").where("assignment_id", "==", aid).stream())
            for a_snap in self.db.collection("answers").where("assignment_id", "==", aid).stream():
                for v in self.db.collection("answerVersions").where("answer_id", "==", a_snap.id).stream():
                    if v.id not in seen_vids:
                        seen_vids.add(v.id)
                        v_snaps.append(v)
            for v_snap in v_snaps:
                v = v_snap.to_dict()
                saved_at = str(v.get("saved_at", ""))
                if saved_at < cutoff_iso:
                    vid = v["id"]
                    if vid not in v_ids:
                        v_ids.add(vid)
                        expired_versions.append({
                            "version_id": vid,
                            "answer_id": v.get("answer_id"),
                            "version_number": v.get("version", 1),
                            "assignment_id": aid,
                            "assignment_title": prob_title,
                            "saved_at": saved_at,
                        })
                        # Same rule as the deletion: a version without an answer id links no answer.
                        if v.get("answer_id"):
                            distinct_answers.add(v["answer_id"])

        # Find linked gradings and deliberations
        grading_ids = set()
        deliberation_ids = set()
        for vid in v_ids:
            for g in self.db.collection("gradingResults").where("answer_version_id", "==", vid).stream():
                grading_ids.add(g.id)
            for d in self.db.collection("aiVirtualDeliberations").where("version_id", "==", vid).stream():
                deliberation_ids.add(d.id)

        # Find media and transcripts
        expired_media = set()
        version_media_ids = set()
        for vid in v_ids:
            for avm in self.db.collection("answerVersionMedia").where("version_id", "==", vid).stream():
                version_media_ids.add(avm.id)
                mid = avm.to_dict().get("media_id")
                if mid:
                    expired_media.add(mid)

        # Check if media is referenced by other versions
        truly_expired_media = set()
        for mid in expired_media:
            other_refs = [l for l in self.db.collection("answerVersionMedia").where("media_id", "==", mid).stream()
                          if l.to_dict().get("version_id") not in v_ids]
            if not other_refs:
                truly_expired_media.add(mid)

        transcript_ids = set()
        for vid in v_ids:
            for tr in self.db.collection("answerTranscripts").where("version_id", "==", vid).stream():
                transcript_ids.add(tr.id)
        existing_expired_media = set()
        for mid in truly_expired_media:
            # Same rule as the deletion: only an existing media document is counted.
            if self.db.collection("answerMedia").document(mid).get().exists:
                existing_expired_media.add(mid)
            for tr in self.db.collection("answerTranscripts").where("media_id", "==", mid).stream():
                transcript_ids.add(tr.id)

        # Find orphaned answers (answers with no non-expired versions surviving)
        orphaned_answers = set()
        for ans_id in distinct_answers:
            surviving_v = [v for v in self.db.collection("answerVersions").where("answer_id", "==", ans_id).stream()
                           if v.id not in v_ids]
            if not surviving_v:
                # Same rule as the deletion: only an existing answer document is a target.
                if self.db.collection("answers").document(ans_id).get().exists:
                    orphaned_answers.add(ans_id)

        # AI authoring jobs explicitly linked to this class follow its approved
        # retention period. Unlinked teacher drafts remain owner-managed.
        expired_ai_jobs = [
            snap for snap in self.db.collection("aiAuthoringJobs").where("class_id", "==", class_id).stream()
            if _is_before_retention_cutoff((snap.to_dict() or {}).get("created_at"), cutoff_iso)
        ]
        expired_ai_job_ids = {snap.id for snap in expired_ai_jobs}
        expired_game_content = _expired_game_content_records(self.db, class_id, cutoff_iso)
        expired_diagnostics = _expired_classroom_diagnostic_records(self.db, class_id, cutoff_iso)
        expired_guardian_reports = _expired_guardian_reports(self.db, class_id, cutoff_iso)
        expired_guardian_engagement = _expired_guardian_engagement(self.db, class_id, cutoff_iso)
        expired_game_states = _expired_game_states(self.db, class_id, cutoff_iso)

        preview_hash = retention_deletion_preview_hash(
            class_id, v_ids, orphaned_answers, truly_expired_media, transcript_ids,
            grading_ids, deliberation_ids, version_media_ids, expired_ai_job_ids,
            # Game saves ride in the game-content group: no new hash slot, and the
            # fingerprint is unchanged when a class has none.
            _game_content_record_ids(expired_game_content) + _game_state_record_ids(expired_game_states),
            _classroom_diagnostic_record_ids(expired_diagnostics),
            [row["id"] for row in expired_guardian_reports],
            _guardian_engagement_record_ids(expired_guardian_engagement),
        )

        return {
            "class_id": class_id,
            "can_execute": True,
            "preview_hash": preview_hash,
            "retention_days": days,
            "cutoff_date": cutoff_iso,
            "expired_answers_count": len(orphaned_answers),
            "expired_versions_count": len(expired_versions),
            "expired_media_count": len(existing_expired_media),
            "preserved_media_count": len(expired_media) - len(truly_expired_media),
            "expired_transcripts_count": len(transcript_ids),
            "expired_gradings_count": len(grading_ids),
            "expired_deliberations_count": len(deliberation_ids),
            "expired_version_media_count": len(version_media_ids),
            "expired_ai_authoring_jobs_count": len(expired_ai_jobs),
            "expired_game_content_sessions_count": len(expired_game_content["gameContentSessions"]),
            "expired_game_content_attempts_count": len(expired_game_content["gameContentAttempts"]),
            "expired_game_content_progress_count": len(expired_game_content["gameContentProgress"]),
            "expired_game_content_rooms_count": len(expired_game_content["gameRooms"]),
            "expired_game_sdk_content_progress_count": len(expired_game_content["gameSdkContentProgress"]),
            "expired_classroom_diagnostic_sessions_count": len(expired_diagnostics["classroomDiagnosticSessions"]),
            "expired_classroom_diagnostic_submissions_count": len(expired_diagnostics["classroomDiagnosticSubmissions"]),
            "expired_classroom_diagnostic_events_count": len(expired_diagnostics["classroomDiagnosticEvents"]),
            "expired_guardian_reports_count": len(expired_guardian_reports),
            "expired_guardian_messages_count": len(expired_guardian_engagement["guardianMessages"]),
            "expired_guardian_translation_drafts_count": len(expired_guardian_engagement["guardianTranslationDrafts"]),
            "expired_guardian_notices_count": len(expired_guardian_engagement["guardianNotices"]),
            "expired_guardian_notice_versions_count": len(expired_guardian_engagement["guardianNoticeVersions"]),
            "expired_guardian_notice_reads_count": len(expired_guardian_engagement["guardianNoticeReads"]),
            "expired_guardian_notice_replies_count": len(expired_guardian_engagement["guardianNoticeReplies"]),
            "expired_attendance_records_count": len(expired_guardian_engagement["attendanceRecords"]),
            "expired_attendance_changes_count": len(expired_guardian_engagement["attendanceChanges"]),
            "expired_guardian_absence_notices_count": len(expired_guardian_engagement["guardianAbsenceNotices"]),
            "expired_server_game_states_count": len(expired_game_states["serverGameStates"]),
            "expired_engine_game_states_count": len(expired_game_states["engineStates"]),
            "game_state_needs_review_count": len(expired_game_states["needs_review"]),
            "expired_ai_authoring_jobs": [
                {
                    "job_id": snap.id,
                    "question_type": (snap.to_dict() or {}).get("question_type"),
                    "count": (snap.to_dict() or {}).get("count"),
                    "created_at": (snap.to_dict() or {}).get("created_at"),
                }
                for snap in expired_ai_jobs
            ],
            "details": expired_versions,
            "notice": "학급에 연결된 AI 초안, 종료된 문항 게임 결과, 보호자 주간 요약·메시지·가정통신문·구조화 회신·읽음, 교사 입력 출결 참고 기록, 해당 세션의 실시간 생각 진단 답안·이벤트는 확정된 보존 기간과 2인 승인 삭제 절차를 따릅니다. 재사용 문항 세트와 원본 문제, 독립 게임방, 잠금형 백업, 과제 스냅샷 및 진단 학급 포인터는 삭제 대상에서 제외됩니다."
        }

    def execute_retention_deletion(self, actor, payload):
        teacher_id = self._teacher(actor)
        class_id = _text(payload.get("class_id"), "학급 ID", 64)
        c_snap = core_store.class_doc(self.db, class_id).get()
        if not c_snap.exists or c_snap.to_dict().get("owner_id") != teacher_id:
            raise IdentityError("본인의 학급에 대해서만 삭제를 실행할 수 있습니다.", 403, "ACCESS_DENIED")

        app2_id, days, cutoff_iso = self._retention_deletion_approval(payload, class_id)

        # Find target expired items
        expired_versions, affected_answer_ids, v_ids = self._retention_expired_versions(class_id, cutoff_iso)

        # Gather related items for backup & deletion
        gradings_to_delete, deliberations_to_delete, transcripts_to_delete, avm_to_delete, truly_orphaned_media_ids, media_docs_to_delete, answers_to_delete = self._retention_related_records(affected_answer_ids, v_ids)

        expired_ai_job_snaps = [
            snap for snap in self.db.collection("aiAuthoringJobs").where("class_id", "==", class_id).stream()
            if _is_before_retention_cutoff((snap.to_dict() or {}).get("created_at"), cutoff_iso)
        ]
        ai_jobs_to_delete = []
        for job_snap in expired_ai_job_snaps:
            job_doc = job_snap.to_dict() or {}
            job_doc["id"] = job_snap.id
            ai_jobs_to_delete.append(job_doc)

        expired_game_content = _expired_game_content_records(self.db, class_id, cutoff_iso)
        expired_diagnostics = _expired_classroom_diagnostic_records(self.db, class_id, cutoff_iso)
        expired_guardian_reports = _expired_guardian_reports(self.db, class_id, cutoff_iso)
        expired_guardian_engagement = _expired_guardian_engagement(self.db, class_id, cutoff_iso)
        expired_game_states = _expired_game_states(self.db, class_id, cutoff_iso)

        # Deduplicate
        tr_map = {t["id"]: t for t in transcripts_to_delete}
        transcripts_to_delete = list(tr_map.values())
        g_map = {g["id"]: g for g in gradings_to_delete}
        gradings_to_delete = list(g_map.values())
        d_map = {d["id"]: d for d in deliberations_to_delete}
        deliberations_to_delete = list(d_map.values())
        ans_map = {a["id"]: a for a in answers_to_delete}
        answers_to_delete = list(ans_map.values())
        avm_map = {avm["id"]: avm for avm in avm_to_delete}
        avm_to_delete = list(avm_map.values())

        # Check comprehensive preview hash match across all target resources
        current_hash = retention_deletion_preview_hash(
            class_id, v_ids, ans_map.keys(), truly_orphaned_media_ids, tr_map.keys(),
            g_map.keys(), d_map.keys(), avm_map.keys(),
            (job["id"] for job in ai_jobs_to_delete),
            _game_content_record_ids(expired_game_content) + _game_state_record_ids(expired_game_states),
            _classroom_diagnostic_record_ids(expired_diagnostics),
            [row["id"] for row in expired_guardian_reports],
            _guardian_engagement_record_ids(expired_guardian_engagement),
        )

        req_hash = payload.get("preview_hash")
        if not req_hash:
            raise IdentityError("삭제 미리보기 확인(preview_hash)이 누락되었습니다. 먼저 삭제 미리보기를 조회해 주세요.", 400, "PREVIEW_HASH_REQUIRED")
        if req_hash != current_hash:
            raise IdentityError("삭제 미리보기 생성 시점과 현재 만료 대상 자료가 일치하지 않습니다. 미리보기를 다시 확인해 주세요.", 409, "PREVIEW_MISMATCH")

        deleted_game_content_counts = {collection: len(rows) for collection, rows in expired_game_content.items()}
        if sum(deleted_game_content_counts.values()) > 350:
            raise IdentityError("문항 게임 보존 대상이 한 번에 안전하게 처리할 수 있는 범위를 넘었습니다. 먼저 대상 수를 줄여 다시 검토해 주세요.", 413, "RETENTION_BATCH_TOO_LARGE")

        # Firestore batches are capped at 500 operations. Keep room below the
        # hard limit for the operation journal and audit entry, and fail before
        # writing the protected snapshot if the full plan cannot be committed.
        planned_deletes = (
            len(gradings_to_delete) + len(deliberations_to_delete) + len(transcripts_to_delete)
            + len(avm_to_delete) + len(media_docs_to_delete) + len(expired_versions)
            + len(answers_to_delete) + len(ai_jobs_to_delete)
            + sum(deleted_game_content_counts.values())
            + sum(len(rows) for rows in expired_diagnostics.values())
            + len(expired_guardian_reports)
            + sum(len(rows) for rows in expired_guardian_engagement.values())
            + sum(len(expired_game_states[key]) for key in ("serverGameStates", "engineStates", "engineLeases"))
        )
        if planned_deletes + 2 > 450:
            raise IdentityError("보존 만료 대상이 한 번에 안전하게 처리할 수 있는 범위를 넘었습니다. 먼저 대상 수를 줄여 다시 검토해 주세요.", 413, "RETENTION_BATCH_TOO_LARGE")

        # ======================================================================
        # VERIFIED, RETENTION-PROTECTED PRE-DELETION BACKUP
        # ======================================================================
        media_blobs, now, lid, backup_path = self._retention_pre_deletion_backup(teacher_id, class_id, app2_id, days, cutoff_iso, expired_versions, gradings_to_delete, deliberations_to_delete, transcripts_to_delete, avm_to_delete, media_docs_to_delete, answers_to_delete, ai_jobs_to_delete, expired_game_content, expired_diagnostics, expired_guardian_reports, expired_guardian_engagement, expired_game_states, current_hash)

        # Objects first, documents later (in the batch below). A pointer whose objects
        # cannot all be deleted keeps its documents so the next run can retry it.
        purged_game_states, deleted_game_state_objects, held_game_states = self._purge_expired_game_states(
            class_id, cutoff_iso, expired_game_states)
        deleted_game_state_counts = {
            "server_game_states": len(purged_game_states["serverGameStates"]),
            "engine_game_states": len(purged_game_states["engineStates"]),
            "engine_leases": len(purged_game_states["engineLeases"]),
            "objects": deleted_game_state_objects,
            "held": len(held_game_states),
            "needs_review": len(expired_game_states["needs_review"]),
        }

        deleted_versions_cnt = len(expired_versions)
        deleted_answers_cnt = len(answers_to_delete)
        deleted_media_cnt = len(media_docs_to_delete)
        deleted_transcripts_cnt = len(transcripts_to_delete)
        deleted_gradings_cnt = len(gradings_to_delete)
        deleted_deliberations_cnt = len(deliberations_to_delete)
        deleted_version_media_cnt = len(avm_to_delete)
        deleted_ai_authoring_jobs_cnt = len(ai_jobs_to_delete)
        deleted_guardian_engagement_counts = {
            collection: len(rows) for collection, rows in expired_guardian_engagement.items()
        }
        operation_ref = self.db.collection("retentionDeletionLogs").document(lid)
        operation_doc = {
            "id": lid,
            "class_id": class_id,
            "requested_by": teacher_id,
            "approver_2": app2_id,
            "scope": "expired_records",
            "preview_hash": current_hash,
            "pre_deletion_backup": backup_path,
            "media_blobs": media_blobs,
            "deleted_counts": {
                "versions": deleted_versions_cnt,
                "answers": deleted_answers_cnt,
                "media": deleted_media_cnt,
                "transcripts": deleted_transcripts_cnt,
                "gradings": deleted_gradings_cnt,
                "deliberations": deleted_deliberations_cnt,
                "version_media": deleted_version_media_cnt,
                "ai_authoring_jobs": deleted_ai_authoring_jobs_cnt,
                "game_content_sessions": deleted_game_content_counts["gameContentSessions"],
                "game_content_attempts": deleted_game_content_counts["gameContentAttempts"],
                "game_content_progress": deleted_game_content_counts["gameContentProgress"],
                "classroom_diagnostic_sessions": len(expired_diagnostics["classroomDiagnosticSessions"]),
                "classroom_diagnostic_submissions": len(expired_diagnostics["classroomDiagnosticSubmissions"]),
                "classroom_diagnostic_events": len(expired_diagnostics["classroomDiagnosticEvents"]),
                "guardian_reports": len(expired_guardian_reports),
                "guardian_engagement": deleted_guardian_engagement_counts,
                "game_states": deleted_game_state_counts,
            },
            "cleanup_attempts": 0,
            "executed": False,
            "dual_confirmed": True,
            "status": "prepared",
            "created_at": now,
        }
        try:
            operation_ref.create(operation_doc)
        except Exception as error:
            raise IdentityError(
                "삭제 작업 기록을 안전하게 준비하지 못해 삭제를 중단했습니다.",
                503, "RETENTION_JOURNAL_FAILED"
            ) from error

        # Firestore data and the durable cleanup journal transition atomically.
        batch, pending_doc = self._retention_deletion_batch(teacher_id, class_id, expired_versions, gradings_to_delete, deliberations_to_delete, transcripts_to_delete, avm_to_delete, media_docs_to_delete, answers_to_delete, ai_jobs_to_delete, expired_game_content, expired_diagnostics, expired_guardian_reports, expired_guardian_engagement, now, lid, backup_path, purged_game_states, operation_ref, operation_doc)

        self._retention_commit_or_abort(lid, operation_ref, batch)

        return self._retention_deletion_result(expired_diagnostics, expired_guardian_reports, expired_game_states, deleted_game_content_counts, lid, backup_path, held_game_states, deleted_game_state_counts, deleted_versions_cnt, deleted_answers_cnt, deleted_media_cnt, deleted_transcripts_cnt, deleted_gradings_cnt, deleted_deliberations_cnt, deleted_version_media_cnt, deleted_ai_authoring_jobs_cnt, deleted_guardian_engagement_counts, operation_ref, pending_doc)

    def _retention_deletion_approval(self, payload, class_id):
        """Check the approved policy and the second approver; return the approver id, days and cutoff."""
        pol_snap = self.db.collection("retentionPolicies").document(class_id).get()
        if not pol_snap.exists or pol_snap.to_dict().get("status") != "approved":
            raise IdentityError("보유·삭제 정책이 확정 및 2인 승인되지 않아 실제 삭제를 실행할 수 없습니다.", 400, "INVALID_REQUEST")
        pol = pol_snap.to_dict()

        if payload.get("dual_confirmed") is not True:
            raise IdentityError("삭제 실행을 위해서는 관리자의 2차 승인 확인이 필수입니다.", 400, "INVALID_REQUEST")

        app2_id = payload.get("approver_2_id") or payload.get("approver_2")
        app2_pwd = payload.get("approver_2_password")
        if not app2_id or not app2_pwd:
            raise IdentityError("2차 승인자의 확인 계정과 비밀번호가 필요합니다.", 400, "INVALID_REQUEST")

        if pol.get("approver_2") != app2_id:
            raise IdentityError("지정된 2차 승인자와 일치하지 않습니다.", 403, "ACCESS_DENIED")

        # Verify approver 2 password
        t_snap = core_store.teacher_doc(self.db, app2_id).get()
        email = (t_snap.to_dict() or {}).get("email")
        try:
            self.identity._auth_request("signInWithPassword", {"email": email, "password": app2_pwd, "returnSecureToken": True})
        except Exception:
            raise IdentityError("2차 승인자의 비밀번호가 일치하지 않아 삭제를 실행할 수 없습니다.", 403, "INVALID_CREDENTIALS")

        days = pol.get("retention_days")
        if not days or days < 1:
            raise IdentityError("학급의 보존 기간이 설정되지 않아 삭제를 실행할 수 없습니다.", 400, "INVALID_REQUEST")
        cutoff_sec = time.time() - (days * 86400)
        cutoff_iso = datetime.fromtimestamp(cutoff_sec, timezone.utc).isoformat()
        return app2_id, days, cutoff_iso

    def _retention_expired_versions(self, class_id, cutoff_iso):
        """Collect the answer versions of the class saved before the cutoff."""
        expired_versions = []
        affected_answer_ids = set()
        v_ids = set()
        for asgn_snap in self.db.collection("assignments").where("class_id", "==", class_id).stream():
            aid = asgn_snap.id
            seen_vids = set()
            v_snaps = list(self.db.collection("answerVersions").where("assignment_id", "==", aid).stream())
            for a_snap in self.db.collection("answers").where("assignment_id", "==", aid).stream():
                for v in self.db.collection("answerVersions").where("answer_id", "==", a_snap.id).stream():
                    if v.id not in seen_vids:
                        seen_vids.add(v.id)
                        v_snaps.append(v)
            for v_snap in v_snaps:
                v = v_snap.to_dict()
                if str(v.get("saved_at", "")) < cutoff_iso:
                    vid = v["id"]
                    if vid not in v_ids:
                        expired_versions.append(v)
                        v_ids.add(vid)
                        if v.get("answer_id"):
                            affected_answer_ids.add(v["answer_id"])
        return expired_versions, affected_answer_ids, v_ids

    def _retention_related_records(self, affected_answer_ids, v_ids):
        """Collect gradings, deliberations, transcripts, media links, orphaned media and answers of the expired versions."""
        gradings_to_delete = []
        deliberations_to_delete = []
        transcripts_to_delete = []
        avm_to_delete = []
        media_candidate_ids = set()

        for vid in v_ids:
            for g in self.db.collection("gradingResults").where("answer_version_id", "==", vid).stream():
                g_dict = g.to_dict()
                g_dict["id"] = g.id
                gradings_to_delete.append(g_dict)
            for d in self.db.collection("aiVirtualDeliberations").where("version_id", "==", vid).stream():
                d_dict = d.to_dict()
                d_dict["id"] = d.id
                deliberations_to_delete.append(d_dict)
            for tr in self.db.collection("answerTranscripts").where("version_id", "==", vid).stream():
                tr_dict = tr.to_dict()
                tr_dict["id"] = tr.id
                transcripts_to_delete.append(tr_dict)
            for avm in self.db.collection("answerVersionMedia").where("version_id", "==", vid).stream():
                avm_dict = avm.to_dict()
                avm_dict["id"] = avm.id
                avm_to_delete.append(avm_dict)
                if avm_dict.get("media_id"):
                    media_candidate_ids.add(avm_dict["media_id"])

        # Check orphaned media
        truly_orphaned_media_ids = set()
        for mid in media_candidate_ids:
            surviving = [l for l in self.db.collection("answerVersionMedia").where("media_id", "==", mid).stream()
                         if l.to_dict().get("version_id") not in v_ids]
            if not surviving:
                truly_orphaned_media_ids.add(mid)

        media_docs_to_delete = []
        for mid in truly_orphaned_media_ids:
            m_snap = self.db.collection("answerMedia").document(mid).get()
            if m_snap.exists:
                m_dict = m_snap.to_dict()
                m_dict["id"] = m_snap.id
                media_docs_to_delete.append(m_dict)
            for tr in self.db.collection("answerTranscripts").where("media_id", "==", mid).stream():
                tr_dict = tr.to_dict()
                tr_dict["id"] = tr.id
                transcripts_to_delete.append(tr_dict)

        # Check orphaned answers
        answers_to_delete = []
        for aid in affected_answer_ids:
            surviving_v = [v for v in self.db.collection("answerVersions").where("answer_id", "==", aid).stream()
                           if v.id not in v_ids]
            if not surviving_v:
                ans_snap = self.db.collection("answers").document(aid).get()
                if ans_snap.exists:
                    ans_dict = ans_snap.to_dict()
                    ans_dict["id"] = ans_snap.id
                    answers_to_delete.append(ans_dict)
        return gradings_to_delete, deliberations_to_delete, transcripts_to_delete, avm_to_delete, truly_orphaned_media_ids, media_docs_to_delete, answers_to_delete

    def _retention_pre_deletion_backup(self, teacher_id, class_id, app2_id, days, cutoff_iso, expired_versions, gradings_to_delete, deliberations_to_delete, transcripts_to_delete, avm_to_delete, media_docs_to_delete, answers_to_delete, ai_jobs_to_delete, expired_game_content, expired_diagnostics, expired_guardian_reports, expired_guardian_engagement, expired_game_states, current_hash):
        """Store and verify the protected pre-deletion backup; return media blobs, time, operation id and backup path."""
        backup_bucket = self._retention_backup_bucket()
        media_backup_records = []
        media_blobs = []
        for m in media_docs_to_delete:
            mid = m["id"]
            m_rec = dict(m)
            blob = self.bucket.blob(f"media/{mid}")
            if blob.exists():
                blob.reload()
                m_rec["storage_generation"] = str(blob.generation) if blob.generation is not None else None
                raw_media = blob.download_as_bytes()
                m_rec["bytes_b64"] = base64.b64encode(raw_media).decode("ascii")
                media_blobs.append({"id": mid, "storage_generation": m_rec["storage_generation"]})
            media_backup_records.append(m_rec)

        now = datetime.now(timezone.utc)
        lid = uuid.uuid4().hex
        backup_id = f"{now.strftime('%Y%m%dT%H%M%SZ')}-before-deletion-{lid}"
        backup_path = f"backups/retention/{backup_id}.json"
        backup_content = {
            "class_id": class_id,
            "executed_by": teacher_id,
            "approver_2": app2_id,
            "retention_days": days,
            "cutoff_date": cutoff_iso,
            "preview_hash": current_hash,
            "created_at": now.isoformat(),
            "versions": expired_versions,
            "gradings": gradings_to_delete,
            "deliberations": deliberations_to_delete,
            "transcripts": transcripts_to_delete,
            "version_media": avm_to_delete,
            "media": media_backup_records,
            "answers": answers_to_delete,
            "ai_authoring_jobs": ai_jobs_to_delete,
            "game_content": expired_game_content,
            "classroom_diagnostics": expired_diagnostics,
            "guardian_reports": expired_guardian_reports,
            "guardian_engagement": expired_guardian_engagement,
            # Ids and Storage prefixes only. Game save contents are deleted without a
            # copy: they are runtime state and would otherwise outlive the retention period.
            "game_states": expired_game_states,
        }
        self._store_retention_backup(backup_bucket, backup_path, backup_content)
        return media_blobs, now, lid, backup_path

    def _retention_deletion_batch(self, teacher_id, class_id, expired_versions, gradings_to_delete, deliberations_to_delete, transcripts_to_delete, avm_to_delete, media_docs_to_delete, answers_to_delete, ai_jobs_to_delete, expired_game_content, expired_diagnostics, expired_guardian_reports, expired_guardian_engagement, now, lid, backup_path, purged_game_states, operation_ref, operation_doc):
        """Fill the batch that deletes every target and moves the journal to pending cleanup."""
        batch = self.db.batch()
        for g in gradings_to_delete:
            batch.delete(self.db.collection("gradingResults").document(g["id"]))
        for d in deliberations_to_delete:
            batch.delete(self.db.collection("aiVirtualDeliberations").document(d["id"]))
        for tr in transcripts_to_delete:
            batch.delete(self.db.collection("answerTranscripts").document(tr["id"]))
        for avm in avm_to_delete:
            batch.delete(self.db.collection("answerVersionMedia").document(avm["id"]))
        for m in media_docs_to_delete:
            batch.delete(self.db.collection("answerMedia").document(m["id"]))
        for v in expired_versions:
            batch.delete(self.db.collection("answerVersions").document(v["id"]))
        for ans in answers_to_delete:
            batch.delete(self.db.collection("answers").document(ans["id"]))
        for job in ai_jobs_to_delete:
            batch.delete(self.db.collection("aiAuthoringJobs").document(job["id"]))
        for collection, rows in expired_game_content.items():
            for row in rows:
                batch.delete(self.db.collection(collection).document(row["id"]))
        for collection, rows in expired_diagnostics.items():
            for row in rows:
                batch.delete(self.db.collection(collection).document(row.get("document_id") or row["id"]))
        for report in expired_guardian_reports:
            batch.delete(self.db.collection("guardianReports").document(report["id"]))
        for collection, rows in expired_guardian_engagement.items():
            for row in rows:
                batch.delete(self.db.collection(collection).document(row["id"]))
        for collection, rows in purged_game_states.items():
            for row in rows:
                batch.delete(self.db.collection(collection).document(row["id"]))
        pending_doc = dict(operation_doc, status="pending_storage_cleanup", storage_cleanup_started_at=now)
        batch.set(operation_ref, pending_doc)
        batch.set(core_store.audit_log_doc(self.db, uuid.uuid4().hex), {
            "actor_id": teacher_id,
            "action": "retention_deletion_started",
            "target_type": "class",
            "target_id": class_id,
            "details": {"log_id": lid, "pre_deletion_backup": backup_path},
            "created_at": now,
        })
        return batch, pending_doc

    def _retention_commit_or_abort(self, lid, operation_ref, batch):
        """Commit the deletion batch; on failure read the journal and mark it aborted if nothing was committed."""
        try:
            self._commit_retention_batch(batch)
        except Exception as error:
            # A timeout can happen after the server commits. Read the journal before deciding.
            try:
                after = operation_ref.get()
                committed = after.exists and (after.to_dict() or {}).get("status") == "pending_storage_cleanup"
            except Exception as read_error:
                raise IdentityError(
                    f"삭제 진행 상태를 확인할 수 없습니다. 작업 번호 {lid}를 확인하고 재시도해 주세요.",
                    503, "FIRESTORE_COMMIT_UNCERTAIN"
                ) from read_error
            if not committed:
                try:
                    operation_ref.update({
                        "status": "aborted",
                        "executed": False,
                        "last_error_type": type(error).__name__,
                        "updated_at": datetime.now(timezone.utc),
                    })
                except Exception as journal_error:
                    raise IdentityError(
                        f"삭제가 커밋되지 않았는지 확인할 수 없습니다. 작업 번호 {lid}를 확인해 주세요.",
                        503, "FIRESTORE_COMMIT_UNCERTAIN"
                    ) from journal_error
                raise IdentityError(
                    "데이터베이스 삭제가 커밋되지 않아 자료는 변경되지 않았습니다. 백업은 남아 있으며 다시 시도할 수 있습니다.",
                    503, "FIRESTORE_COMMIT_FAILED"
                ) from error

    def _retention_deletion_result(self, expired_diagnostics, expired_guardian_reports, expired_game_states, deleted_game_content_counts, lid, backup_path, held_game_states, deleted_game_state_counts, deleted_versions_cnt, deleted_answers_cnt, deleted_media_cnt, deleted_transcripts_cnt, deleted_gradings_cnt, deleted_deliberations_cnt, deleted_version_media_cnt, deleted_ai_authoring_jobs_cnt, deleted_guardian_engagement_counts, operation_ref, pending_doc):
        """Finish the Storage cleanup and return the deletion result."""
        current_operation = operation_ref.get().to_dict() or pending_doc
        if not self._complete_retention_storage_cleanup(operation_ref, current_operation):
            return {
                "status": "cleanup_pending",
                "operation_id": lid,
                "pre_deletion_backup": backup_path,
                "deleted_versions_count": deleted_versions_cnt,
                "deleted_answers_count": deleted_answers_cnt,
                "deleted_media_count": deleted_media_cnt,
                "deleted_transcripts_count": deleted_transcripts_cnt,
                "deleted_gradings_count": deleted_gradings_cnt,
                "deleted_deliberations_count": deleted_deliberations_cnt,
                "deleted_version_media_count": deleted_version_media_cnt,
                "deleted_ai_authoring_jobs_count": deleted_ai_authoring_jobs_cnt,
                "deleted_guardian_reports_count": len(expired_guardian_reports),
                "deleted_guardian_engagement_counts": deleted_guardian_engagement_counts,
                "deleted_game_content_counts": deleted_game_content_counts,
                "deleted_game_state_counts": deleted_game_state_counts,
                "game_state_held": held_game_states,
                "game_state_needs_review": expired_game_states["needs_review"],
                "deleted_classroom_diagnostic_counts": {
                    collection: len(rows) for collection, rows in expired_diagnostics.items()
                },
                "preserved_snapshots": True,
                "preserved_backups": True,
                "message": "Firestore 자료는 삭제됐지만 Storage 정리가 아직 끝나지 않았습니다. 복구 작업이 재시도되며 작업 번호를 기록해 주세요.",
            }

        return {
            "status": "executed",
            "log_id": lid,
            "pre_deletion_backup": backup_path,
            "deleted_versions_count": deleted_versions_cnt,
            "deleted_answers_count": deleted_answers_cnt,
            "deleted_media_count": deleted_media_cnt,
            "deleted_transcripts_count": deleted_transcripts_cnt,
            "deleted_gradings_count": deleted_gradings_cnt,
            "deleted_deliberations_count": deleted_deliberations_cnt,
            "deleted_version_media_count": deleted_version_media_cnt,
            "deleted_ai_authoring_jobs_count": deleted_ai_authoring_jobs_cnt,
            "deleted_guardian_reports_count": len(expired_guardian_reports),
            "deleted_guardian_engagement_counts": deleted_guardian_engagement_counts,
            "deleted_game_content_counts": deleted_game_content_counts,
            "deleted_game_state_counts": deleted_game_state_counts,
            "game_state_held": held_game_states,
            "game_state_needs_review": expired_game_states["needs_review"],
            "deleted_classroom_diagnostic_counts": {
                collection: len(rows) for collection, rows in expired_diagnostics.items()
            },
            "preserved_snapshots": True,
            "preserved_backups": True,
            "message": f"보존 기한이 지난 자료를 삭제했습니다. 복구 가능한 보호 백업은 {backup_path}에 보관되어 있습니다."
                       + (f" 게임 저장본 {len(held_game_states)}건은 지우지 못해 남겼습니다. 다시 실행해 주세요." if held_game_states else ""),
        }
