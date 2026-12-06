"""Retention review and approved expiry deletion of the backup service, split out as a mixin.

``BackupService`` in ``cloud/backup_service.py`` inherits ``BackupRetentionMixin``.
Rule: this module never imports ``cloud.backup_service`` (that module imports this one).
"""
import copy
import hmac
from datetime import datetime, timedelta, timezone

from . import backup_manifest as M
from .identity import IdentityError, _timestamp
from .backup_shared import (POLICY_COLLECTION, RUN_COLLECTION, RUN_COMPLETE, RUN_DELETED,
                            RUN_DELETING, _now)


class BackupRetentionMixin:
    """Retention review and approved expiry deletion methods of ``BackupService``."""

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
