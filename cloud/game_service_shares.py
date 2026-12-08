"""Teacher-to-teacher game sharing section of the game service, split out as a mixin.

``GameService`` in ``cloud/game_service.py`` inherits ``GameSharesMixin``.
Rule: this module never imports ``cloud.game_service`` (that module imports this one).
"""
from datetime import datetime, timezone
import hashlib
import hmac
import io
import re
import stat
import uuid
import zipfile

from .identity import IdentityError
from .marketplace import search_blob_from_fields, shared_game_storage_prefix as _shared_game_storage_prefix
from .marketplace_covers import drop_quietly
from .marketplace_payments import require_marketplace_access
from .game_package import package_content_hash as _package_content_hash
from . import local_compat

from .game_service_shared import (BUILTIN_GAMES, GAME_SHARE_REPORTS, SHARED_GAME_MAX_MANIFEST_BYTES,
                                  SHARED_GAME_MAX_PACKAGE_BYTES, SHARED_GAME_MAX_PREVIEW_FILES,
                                  SHARED_GAME_PREVIEW_BYTES, SHARED_GAME_TERMS_VERSION, _is_pointer,
                                  _manifest_runtime, _module_storage_prefix, _safe_id,
                                  _share_endpoints, _share_path, _share_permissions, _share_text,
                                  _share_transports, _shared_game_id, _shared_install_id)
from . import core_store


class GameSharesMixin:
    """Teacher-to-teacher sharing methods of ``GameService``."""

    # --------------------------------------------------------------------------
    # Teacher-to-teacher sharing of verified static modules
    # --------------------------------------------------------------------------
    @staticmethod
    def _share_public(actor, share_id, share):
        return {
            "id": share_id,
            "title": share.get("title", ""),
            "description": share.get("description", ""),
            "category": share.get("category", ""),
            "version": share.get("version", ""),
            "published_at": share.get("published_at"),
            "is_owner": share.get("owner_id") == actor["id"],
            "package_hash": share.get("package_hash"),
            "package_bytes": share.get("package_bytes"),
            "unpacked_bytes": share.get("unpacked_bytes"),
            "file_count": share.get("file_count"),
            "entry_file": share.get("entry_file"),
            "signature_status": share.get("signature_status", "not_present"),
            "local_compat": share.get("local_compat"),
            "approval_certificate": share.get("approval_certificate"),
            "source_type": share.get("source_type"),
            "catalog_id": share.get("catalog_id"),
        }

    @staticmethod
    def _submission_share_binding_matches(submission_id, submission, share, *, allow_private_source=False):
        """Return whether a shared snapshot still matches its current approval."""
        if (not submission or not share or share.get("status") != "published"
                or share.get("source_type") != "approved_submission"
                or share.get("source_submission_id") != submission_id
                or submission.get("status") != "approved"):
            return False
        # Legacy published shares have no visibility field. Preserve those
        # share records, while an explicitly private new submission stays
        # inaccessible unless the owner is performing the explicit publish
        # action that changes its visibility in the transaction below.
        if not allow_private_source:
            if submission.get("visibility") not in (None, "public"):
                return False
            if submission.get("rights_confirmed") is False:
                return False
        approval = submission.get("approval")
        if not isinstance(approval, dict):
            return False
        pairs = (
            (submission.get("package_hash"), share.get("package_hash")),
            (submission.get("package_hash"), share.get("submission_package_hash")),
            (submission.get("content_hash"), share.get("content_hash")),
            (submission.get("content_hash"), share.get("submission_content_hash")),
            (submission.get("source_module_id"), share.get("source_module_id")),
            (submission.get("version"), share.get("version")),
            (submission.get("entry_file"), share.get("entry_file")),
            (submission.get("package_hash"), approval.get("package_hash")),
            (submission.get("content_hash"), approval.get("content_hash")),
            (submission.get("source_module_id"), approval.get("source_module_id")),
            (submission.get("version"), approval.get("version")),
            (submission.get("entry_file"), approval.get("entry_file")),
            (submission.get("archive_generation"), approval.get("archive_generation")),
            (submission.get("reviewer_uid"), approval.get("reviewer_uid")),
            (submission.get("reviewed_at"), approval.get("approved_at")),
        )
        return (approval.get("submission_id") == submission_id
                and all(left is not None and left == right for left, right in pairs))

    def _share_submission_is_current(self, share):
        """Fail closed if an approval-backed share has been revoked or changed."""
        submission_id = share.get("source_submission_id")
        if share.get("source_type") != "approved_submission":
            return not submission_id
        if not isinstance(submission_id, str) or not submission_id:
            return False
        try:
            submission_id = _safe_id(submission_id, "제출 ID")
        except IdentityError:
            return False
        snap = self.db.collection("gameSubmissions").document(submission_id).get()
        submission = snap.to_dict() if snap.exists else None
        return self._submission_share_binding_matches(submission_id, submission, share)

    def list_game_shares(self, actor):
        """Published shared-game metadata; teacher role is checked server-side."""
        self._teacher_uid(actor)
        query = (
            self.db.collection("gameShares")
            .where("status", "==", "published")
            .order_by("published_at", direction="DESCENDING")
            .limit(100)
        )
        rows = []
        for snap in query.stream():
            share = snap.to_dict() or {}
            if self._share_submission_is_current(share):
                rows.append(self._share_public(actor, snap.id, share))
        return rows

    def list_my_game_shares(self, actor):
        """The publisher's own listings, including withdrawn snapshots."""
        self._teacher_uid(actor)
        rows = []
        for snap in (self.db.collection("gameShares")
                     .where("owner_id", "==", actor["id"]).limit(100).stream()):
            share = snap.to_dict() or {}
            item = self._share_public(actor, snap.id, share)
            effective_status = share.get("status")
            source_current = self._share_submission_is_current(share)
            if effective_status == "published" and not source_current:
                effective_status = "withdrawn"
            item.update({
                "status": effective_status,
                "withdrawn_at": share.get("withdrawn_at"),
                "withdrawn_reason": (share.get("withdrawn_reason")
                                     or ("submission_approval_revoked"
                                         if not source_current else None)),
                "updated_at": share.get("updated_at"),
            })
            rows.append(item)
        rows.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return rows

    def get_game_share(self, actor, share_id):
        self._teacher_uid(actor)
        share_id = _safe_id(share_id, "공유 게임 ID")
        snap = self.db.collection("gameShares").document(share_id).get()
        share = snap.to_dict() if snap.exists else None
        if (not share or share.get("status") != "published"
                or not self._share_submission_is_current(share)):
            raise IdentityError("공유 중인 게임을 찾을 수 없습니다.", 404, "SHARED_GAME_NOT_FOUND")
        require_marketplace_access(self.db, actor.get("id"), "game", share_id, share)
        item = self._share_public(actor, share_id, share)
        item["package"] = {
            "manifest": share.get("manifest", {}),
            "files": share.get("files", []),
            "files_truncated": bool(share.get("files_truncated")),
            "entry_preview": share.get("entry_preview", ""),
            "entry_preview_truncated": bool(share.get("entry_preview_truncated")),
            "verification": share.get("verification", {}),
            "terms_version": share.get("terms_version"),
        }
        return item

    def report_game_share(self, actor, share_id, payload):
        reporter_id = actor.get("id") if isinstance(actor, dict) else None
        self._teacher_uid(actor)
        share_id = _safe_id(share_id, "공유 게임 ID")
        if not isinstance(payload, dict):
            raise IdentityError("신고 내용을 확인해 주세요.", 400, "INVALID_REQUEST")
        reason = payload.get("reason")
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500:
            raise IdentityError("신고 사유는 1~500자로 입력해 주세요.", 400, "INVALID_REPORT_REASON")
        share_ref = self.db.collection("gameShares").document(share_id)
        report_id = hashlib.sha256(f"{reporter_id}:{share_id}".encode("utf-8")).hexdigest()
        ref = self.db.collection(GAME_SHARE_REPORTS).document(report_id)
        audit_ref = core_store.audit_log_doc(self.db, uuid.uuid4().hex)
        now = datetime.now(timezone.utc)
        from google.cloud.firestore import transactional

        @transactional
        def submit(transaction):
            share_snap = share_ref.get(transaction=transaction)
            share = share_snap.to_dict() if share_snap.exists else None
            if (not share or share.get("status") != "published"
                    or not self._share_submission_is_current(share)):
                raise IdentityError("신고할 수 있는 게시 중인 게임을 찾을 수 없습니다.", 404,
                                    "SHARED_GAME_NOT_FOUND")
            if share.get("owner_id") == reporter_id:
                raise IdentityError("본인이 게시한 게임은 신고할 수 없습니다. 게시 철회 기능을 이용해 주세요.",
                                    400, "CANNOT_REPORT_OWN_GAME")
            current = ref.get(transaction=transaction)
            existing = current.to_dict() if current.exists else None
            if existing:
                if existing.get("reporter_id") != reporter_id or existing.get("share_id") != share_id:
                    raise IdentityError("기존 신고 기록의 소유권을 확인할 수 없습니다.", 409,
                                        "GAME_REPORT_OWNER_MISMATCH")
                return {"id": report_id, "status": existing.get("status"), "already_reported": True}
            transaction.create(ref, {
                "id": report_id, "owner_id": reporter_id, "reporter_id": reporter_id,
                "reported_owner_id": share.get("owner_id"), "share_id": share_id,
                "share_title": share.get("title", ""), "reason": reason.strip(),
                "status": "open", "created_at": now, "updated_at": now,
                "reviewed_at": None, "reviewer_uid": None, "review_note": None,
            })
            transaction.create(audit_ref, {
                "actor_id": reporter_id, "action": "game_share_report", "target_type": "game_share",
                "target_id": share_id, "details": {"report_id": report_id}, "created_at": now,
            })
            return {"id": report_id, "status": "open", "already_reported": False}

        return submit(self.db.transaction())

    def list_game_share_reports(self, actor):
        self._reviewer_uid(actor)
        rows = []
        for snap in self.db.collection(GAME_SHARE_REPORTS).limit(200).stream():
            row = snap.to_dict() or {}
            row["id"] = snap.id
            rows.append(row)
        rows.sort(key=lambda row: str(row.get("created_at") or ""), reverse=True)
        return {"reports": rows, "reviewer": True}

    def review_game_share_report(self, actor, report_id, payload):
        reviewer_uid = self._reviewer_uid(actor)
        report_id = _safe_id(report_id, "신고 ID")
        if not isinstance(payload, dict) or payload.get("decision") not in {"dismissed", "withdrawn"}:
            raise IdentityError("검토 결과를 선택해 주세요.", 400, "INVALID_REPORT_DECISION")
        note = payload.get("note", "")
        if not isinstance(note, str) or len(note.strip()) > 500:
            raise IdentityError("검토 메모는 500자 이내로 입력해 주세요.", 400, "INVALID_REPORT_NOTE")
        ref = self.db.collection(GAME_SHARE_REPORTS).document(report_id)
        now = datetime.now(timezone.utc)
        audit_ref = core_store.audit_log_doc(self.db, uuid.uuid4().hex)
        from google.cloud.firestore import transactional

        @transactional
        def decide(transaction):
            snap = ref.get(transaction=transaction)
            report = snap.to_dict() if snap.exists else None
            if not report:
                raise IdentityError("신고 기록을 찾을 수 없습니다.", 404, "GAME_REPORT_NOT_FOUND")
            if report.get("status") != "open":
                raise IdentityError("이미 검토가 끝난 신고입니다.", 409, "GAME_REPORT_ALREADY_REVIEWED")
            share_ref = self.db.collection("gameShares").document(report["share_id"])
            if payload["decision"] == "withdrawn":
                share_snap = share_ref.get(transaction=transaction)
                share = share_snap.to_dict() if share_snap.exists else None
                if not share or share.get("owner_id") != report.get("reported_owner_id"):
                    raise IdentityError("신고 대상 공유 기록을 확인할 수 없습니다.", 409, "GAME_REPORT_TARGET_CHANGED")
                if share.get("status") == "published":
                    transaction.update(share_ref, {
                        "status": "withdrawn", "withdrawn_at": now,
                        "withdrawn_reason": "moderated_report", "updated_at": now,
                    })
            transaction.update(ref, {
                "status": payload["decision"], "reviewer_uid": reviewer_uid,
                "reviewed_at": now, "review_note": note.strip(), "updated_at": now,
            })
            transaction.set(audit_ref, {
                "actor_id": actor["id"], "action": "game_share_report_review",
                "target_type": "game_share_report", "target_id": report_id,
                "details": {"decision": payload["decision"], "share_id": report["share_id"]},
                "created_at": now,
            })
            return {"id": report_id, "status": payload["decision"], "share_id": report["share_id"]}

        result = decide(self.db.transaction())
        if payload["decision"] == "withdrawn":
            drop_quietly(getattr(self, "cover_drop", None), "game", result.get("share_id"))  # MKCOVER
        return result

    @staticmethod
    def _share_file_index(source_bytes, entry_file):
        files = []
        seen = set()
        preview = ""
        preview_truncated = False
        with zipfile.ZipFile(io.BytesIO(source_bytes)) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                path = info.filename.replace("\\", "/").lstrip("/")
                parts = path.split("/")
                mode = info.external_attr >> 16
                if (not path or any(part in {"", ".", ".."} or ":" in part for part in parts)
                        or path in seen or path == "__package.zip"
                        or stat.S_ISLNK(mode) or info.flag_bits & 1
                        or any(ord(ch) < 32 for ch in path)):
                    raise IdentityError("공유 패키지에 유효하지 않은 파일 경로가 있습니다.", 409,
                                        "SHARED_GAME_PACKAGE_INVALID")
                seen.add(path)
                if path == "manifest.json" and info.file_size > SHARED_GAME_MAX_MANIFEST_BYTES:
                    raise IdentityError("공유 패키지의 매니페스트가 너무 큽니다.", 409,
                                        "SHARED_GAME_MANIFEST_TOO_LARGE")
                files.append({"path": path, "bytes": info.file_size})
                if path == entry_file and info.file_size <= 32 * 1024:
                    try:
                        text = archive.read(info).decode("utf-8")
                    except (UnicodeError, zipfile.BadZipFile):
                        text = ""
                    preview = text[:SHARED_GAME_PREVIEW_BYTES]
                    preview_truncated = len(text) > SHARED_GAME_PREVIEW_BYTES
        if "manifest.json" not in seen or entry_file not in seen:
            raise IdentityError("공유 패키지의 매니페스트 또는 시작 파일이 없습니다.", 409,
                                "SHARED_GAME_PACKAGE_INVALID")
        files.sort(key=lambda item: item["path"])
        return files, len(files) > SHARED_GAME_MAX_PREVIEW_FILES, preview, preview_truncated

    def publish_game_share(self, actor, payload):
        """Copy one owned, currently installed static module into a shared snapshot."""
        self._teacher_uid(actor)
        if payload.get("rights_confirmed") is not True or payload.get("privacy_reviewed") is not True:
            raise IdentityError("공유 권리와 개인정보·학생자료 없음 확인이 모두 필요합니다.",
                                400, "SHARE_REVIEW_REQUIRED")
        submission_id = payload.get("submission_id")
        if submission_id:
            return self._publish_submission_share(actor, payload, submission_id)
        module_id = _safe_id(payload.get("module_id"), "모듈 ID")
        if module_id in BUILTIN_GAMES:
            raise IdentityError("기본 내장 게임은 공유할 수 없습니다.", 400, "BUILTIN_CANNOT_BE_SHARED")
        module = self._owned_module(actor, module_id)
        if module.get("status") != "installed":
            raise IdentityError("현재 수업에 추가된 게임만 공유할 수 있습니다.", 409, "MODULE_NOT_INSTALLED")
        if module.get("runtime_type") != "static":
            raise IdentityError("정적 게임 모듈만 공유할 수 있습니다.", 400, "UNSUPPORTED_RUNTIME_TYPE")
        if _is_pointer(module):
            return self._publish_pointer_share(actor, payload, module)
        source_module_id, version, package_hash, source_bytes = self._share_source_package(module_id, module)

        raw_tags = payload.get("tags") if isinstance(payload, dict) else None
        if raw_tags is None:
            raw_tags = []
        if (not isinstance(raw_tags, list) or len(raw_tags) > 10
                or any(not isinstance(tag, str) or not tag.strip() or len(tag.strip()) > 30 for tag in raw_tags)):
            raise IdentityError("태그는 30자 이하 문자열 10개까지 입력할 수 있습니다.", 400, "INVALID_REQUEST")
        tag_fields = [_share_text(tag, 30, "") for tag in raw_tags]
        subject_field = _share_text(payload.get("subject") if isinstance(payload, dict) else None, 100, "")
        grade_field = _share_text(payload.get("grade_band") if isinstance(payload, dict) else None, 40, "")
        assessment, source_submission, source_submission_id = self._share_source_assessment(actor, module, module_id, source_bytes)
        inspection = assessment["inspection"]
        manifest = inspection.get("manifest") or {}
        runtime = _manifest_runtime(manifest)
        entry_file = _share_path(runtime["entry_file"], "index.html")
        if (manifest.get("id") != source_module_id or str(manifest.get("version") or "") != version
                or runtime["type"] != "static" or entry_file != (
                    str(module.get("entry_file") or "index.html").replace("\\", "/").lstrip("/"))):
            raise IdentityError("추가한 게임 ZIP의 매니페스트가 현재 모듈 정보와 다릅니다.", 409,
                                "SHARED_GAME_SOURCE_MISMATCH")
        files, files_truncated, entry_preview, preview_truncated = self._share_file_index(
            source_bytes, entry_file)
        name, category, description_override, manifest_summary, verification = self._share_manifest_fields(
            payload, module, module_id, manifest, entry_file, version, assessment)
        share_id, archive_ref, archive_path, archive_blob, archive_created_generation = self._share_store_archive(
            actor, source_module_id, package_hash, source_bytes)

        now_iso = datetime.now(timezone.utc).isoformat()
        ref = self.db.collection("gameShares").document(share_id)
        record = {
            "id": share_id,
            "owner_id": actor["id"],
            "source_module_id": source_module_id,
            "status": "published",
            "title": name,
            "description": description_override,
            "category": category,
            "version": version,
            "runtime_type": "static",
            "entry_file": entry_file,
            "package_hash": package_hash,
            "package_bytes": len(source_bytes),
            "unpacked_bytes": int(inspection.get("unpacked_size") or 0),
            "file_count": int(inspection.get("file_count") or 0),
            "files": files[:SHARED_GAME_MAX_PREVIEW_FILES],
            "files_truncated": files_truncated,
            "entry_preview": entry_preview,
            "entry_preview_truncated": preview_truncated,
            "manifest": manifest_summary,
            "verification": verification,
            "local_compat": local_compat.check(source_bytes),
            "content_hash": assessment["content_hash"],
            "source_type": assessment["source_type"],
            "catalog_id": assessment["catalog_id"],
            "source_submission_id": source_submission_id,
            "submission_package_hash": (source_submission.get("package_hash")
                                        if source_submission else None),
            "submission_content_hash": (source_submission.get("content_hash")
                                        if source_submission else None),
            "signature_status": assessment["signature_status"],
            "signature_key_id": assessment["signature_key_id"],
            "storage_layout": "share-archive-v1",
            "storage_prefix": archive_ref,
            "archive_object": archive_path,
            "rights_confirmed": True,
            "privacy_reviewed": True,
            "rights_confirmed_at": now_iso,
            "privacy_reviewed_at": now_iso,
            "terms_version": SHARED_GAME_TERMS_VERSION,
            "created_at": now_iso,
            "published_at": now_iso,
            "updated_at": now_iso,
            "withdrawn_at": None,
            "subject": subject_field,
            "grade_band": grade_field,
            "tags": tag_fields,
            "search_blob": search_blob_from_fields(
                name, description_override, subject_field, grade_field, "", tag_fields, category),
        }
        audit_ref = core_store.audit_log_doc(self.db, uuid.uuid4().hex)

        from google.cloud.firestore import transactional

        @transactional
        def _commit_publish(transaction):
            current_submission = None
            if source_submission_id:
                current_submission_snap = self.db.collection("gameSubmissions").document(
                    source_submission_id).get(transaction=transaction)
                current_submission = (current_submission_snap.to_dict()
                                      if current_submission_snap.exists else None)
                if not self._submission_share_binding_matches(
                        source_submission_id, current_submission, record,
                        allow_private_source=True):
                    raise IdentityError("승인이 철회되었거나 변경된 제출물은 공유할 수 없습니다.",
                                        409, "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")

            current_snap = ref.get(transaction=transaction)
            existing = current_snap.to_dict() if current_snap.exists else None
            if existing and existing.get("owner_id") != actor["id"]:
                raise IdentityError("공유 게임 소유자를 확인할 수 없습니다.", 409,
                                    "SHARED_GAME_OWNER_MISMATCH")
            if existing and existing.get("package_hash") != package_hash:
                raise IdentityError("게시된 스냅샷은 수정할 수 없습니다.", 409,
                                    "SHARED_GAME_IMMUTABLE")
            if existing and existing.get("status") == "published":
                if source_submission_id:
                    transaction.update(current_submission_snap.reference, {
                        "visibility": "public", "rights_confirmed": True,
                        "marketplace_shared": True, "marketplace_published_at": now_iso,
                        "marketplace_share_id": share_id, "withdrawn_at": None,
                        "updated_at": now_iso,
                    })
                return {"id": share_id, "status": "published",
                        "title": existing.get("title", name),
                        "version": existing.get("version", version),
                        "source_type": existing.get("source_type"),
                        "already_published": True}
            if existing and existing.get("status") != "withdrawn":
                raise IdentityError("기존 공유 게임 상태를 확인할 수 없습니다.", 409,
                                    "SHARED_GAME_STATE_INVALID")
            if source_submission_id:
                transaction.update(current_submission_snap.reference, {
                    "visibility": "public", "rights_confirmed": True,
                    "marketplace_shared": True, "marketplace_published_at": now_iso,
                    "marketplace_share_id": share_id, "withdrawn_at": None,
                    "updated_at": now_iso,
                })
            if existing:
                transaction.update(ref, {
                    "status": "published",
                    "rights_confirmed": True,
                    "privacy_reviewed": True,
                    "rights_confirmed_at": now_iso,
                    "privacy_reviewed_at": now_iso,
                    "terms_version": SHARED_GAME_TERMS_VERSION,
                    "published_at": now_iso,
                    "updated_at": now_iso,
                    "withdrawn_at": None,
                    "withdrawn_reason": None,
                    "subject": subject_field,
                    "grade_band": grade_field,
                    "tags": tag_fields,
                    "description": description_override,
                    "search_blob": search_blob_from_fields(
                        name, description_override, subject_field, grade_field,
                        "", tag_fields, category),
                })
            else:
                transaction.create(ref, record)
            transaction.set(audit_ref, {
                "actor_id": actor["id"],
                "action": "game_share_publish",
                "target_type": "game_share",
                "target_id": share_id,
                "details": {"module_id": source_module_id,
                            "version": version, "hash": package_hash},
                "created_at": now_iso,
            })
            return {"id": share_id, "status": "published", "title": name,
                    "version": version, "source_type": assessment["source_type"]}

        try:
            return _commit_publish(self.db.transaction())
        except IdentityError as exc:
            if (exc.code == "SHARED_GAME_SOURCE_APPROVAL_REQUIRED"
                    and archive_created_generation is not None):
                try:
                    archive_blob.delete(if_generation_match=int(archive_created_generation))
                except Exception:
                    pass
            raise

    def _publish_submission_share(self, actor, payload, submission_id):
        """Publish an approved submission of the calling teacher as a shared game."""
        snap, sub_doc = self._load_submission(submission_id)
        if sub_doc.get("owner_id") != actor["id"]:
            raise IdentityError("본인의 게임 제출물만 공유할 수 있습니다.", 403, "SUBMISSION_OWNER_REQUIRED")
        if sub_doc.get("status") != "approved":
            raise IdentityError("승인된 제출물만 마켓플레이스에 공개할 수 있습니다.", 409, "SUBMISSION_NOT_APPROVED")
        raw = self._read_submission_archive(snap.id, sub_doc)
        assessment = self._approved_submission_assessment(snap.id, sub_doc, raw)
        # Revoked while the package was being checked: write nothing.
        _, latest_doc = self._load_submission(snap.id)
        if (latest_doc.get("status") != "approved"
                or latest_doc.get("approval") != sub_doc.get("approval")):
            raise IdentityError("승인이 철회되었거나 변경된 제출물은 공개할 수 없습니다.", 409,
                                "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")
        share_record = self._publish_approved_game_share(
            actor["id"], snap.id, sub_doc, raw, assessment, payload=payload)
        now_iso = datetime.now(timezone.utc).isoformat()
        snap.reference.update({
            "visibility": "public",
            "rights_confirmed": True,
            "rights_confirmed_at": now_iso,
            "marketplace_shared": True,
            "marketplace_published_at": share_record["published_at"],
            "marketplace_share_id": share_record["id"],
            "withdrawn_at": None,
            "updated_at": now_iso,
        })
        return {"id": share_record["id"], "status": "published", "title": share_record["title"],
                "version": share_record["version"], "source_type": share_record["source_type"]}

    def _publish_pointer_share(self, actor, payload, module):
        """Publish a pointer install from the approved submission it came from."""
        # A pointer install has no files of its own: publish from the approved
        # submission it came from, which must be this teacher's own.
        origin_id = module.get("submission_id")
        origin = None
        if isinstance(origin_id, str) and origin_id:
            origin_snap = self.db.collection("gameSubmissions").document(origin_id).get()
            origin = origin_snap.to_dict() if origin_snap.exists else None
        if not origin or origin.get("owner_id") != actor["id"]:
            raise IdentityError("이 게임은 본인의 승인된 제출물에서 온 것이 아니라 직접 공유할 수 없습니다.",
                                409, "SHARED_GAME_SOURCE_UNAVAILABLE")
        return self.publish_game_share(actor, {**payload, "submission_id": origin_id})

    def _share_source_package(self, module_id, module):
        """Read and verify the installed ZIP that is about to be shared."""
        shared_from = module.get("shared_from") if isinstance(module.get("shared_from"), dict) else {}
        source_module_id = module.get("source_module_id") or module_id
        if shared_from.get("share_id"):
            # A shared copy keeps its original manifest id; re-sharing must not
            # pretend the recipient-scoped local document id is that manifest id.
            source_module_id = shared_from.get("source_module_id") or source_module_id
        source_module_id = _safe_id(source_module_id, "원본 모듈 ID")
        if len(source_module_id) > 200:
            raise IdentityError("모듈 ID가 공유 가능한 길이를 초과했습니다.", 400,
                                "SHARED_GAME_INVALID")
        version = str(module.get("version") or "").strip()
        package_hash = str(module.get("package_hash") or "").strip()
        if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}", version)
                or not re.fullmatch(r"[0-9a-f]{64}", package_hash)):
            raise IdentityError("수업에 추가된 모듈의 버전·해시 정보를 확인할 수 없습니다.", 409,
                                "SHARED_GAME_SOURCE_INVALID")
        if not self.bucket:
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")

        source_prefix = _module_storage_prefix(module_id, module)
        source_blob = self.bucket.blob(source_prefix + "__package.zip")
        if not source_blob.exists():
            raise IdentityError(
                "현재 추가한 게임의 검증된 ZIP 원본이 없어 공유할 수 없습니다. 같은 검증 패키지를 다시 수업에 추가한 뒤 게시해 주세요.",
                409, "SHARED_GAME_SOURCE_UNAVAILABLE")
        try:
            source_blob.reload()
            source_size = int(source_blob.size)
            source_generation = int(source_blob.generation)
            if source_size < 1 or source_generation < 1:
                raise ValueError("missing source metadata")
            if source_size > SHARED_GAME_MAX_PACKAGE_BYTES:
                raise IdentityError("공유할 ZIP 원본이 최대 허용치(50MB)를 초과했습니다.", 413,
                                    "SHARED_GAME_PACKAGE_TOO_LARGE")
            source_bytes = source_blob.download_as_bytes(if_generation_match=source_generation,
                                                         raw_download=True)
        except IdentityError:
            raise
        except Exception as exc:
            raise IdentityError("추가한 게임 ZIP 원본을 읽지 못했습니다.", 503,
                                "SHARED_GAME_SOURCE_UNAVAILABLE") from exc
        if (len(source_bytes) != source_size
                or not hmac.compare_digest(hashlib.sha256(source_bytes).hexdigest(), package_hash)):
            raise IdentityError("추가한 게임 ZIP 원본이 기록된 해시와 다릅니다. 다시 수업에 추가한 뒤 시도해 주세요.",
                                409, "SHARED_GAME_SOURCE_TAMPERED")
        return source_module_id, version, package_hash, source_bytes

    def _share_source_assessment(self, actor, module, module_id, source_bytes):
        """Assess the installed package against its approval or the source policy and scan."""
        source_submission = None
        source_submission_id = None
        if module.get("source_type") == "approved_submission":
            submission_id = _safe_id(module.get("submission_id"), "제출 ID")
            _, source_submission = self._load_submission(submission_id)
            source_submission_id = submission_id
            assessment = self._approved_submission_assessment(
                submission_id, source_submission, source_bytes)
            if (module.get("package_hash") != source_submission.get("package_hash")
                    or module.get("content_hash") != source_submission.get("content_hash")
                    or module.get("source_module_id") != source_submission.get("source_module_id")):
                raise IdentityError("추가한 게임과 승인된 제출물의 해시가 다릅니다.", 409,
                                    "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")
        else:
            assessment = self._assess_package_source(source_bytes)
            # No reviewer-approved submission backs this copy, so scan it here.
            self._scan_game_bytes(actor, source_bytes, stage="upload",
                                  target_type="game_module", target_id=module_id)
        return assessment, source_submission, source_submission_id

    def _share_manifest_fields(self, payload, module, module_id, manifest, entry_file, version, assessment):
        """Build the manifest summary and verification fields of the share."""
        name = _share_text(manifest.get("name"), 120, module.get("name") or module_id)
        category = _share_text(manifest.get("category"), 60, module.get("category") or "학습 게임")
        description = _share_text(manifest.get("description"), 1000,
                                  module.get("description") or "")
        description_override = _share_text(
            payload.get("description") if isinstance(payload, dict) else None, 1000, "") or description
        storage_meta = manifest.get("storage") if isinstance(manifest.get("storage"), dict) else {}
        permissions = manifest.get("permissions") if isinstance(manifest.get("permissions"), dict) else {}
        allowed_roles = [role for role in ("teacher", "student")
                         if role in (permissions.get("allowed_roles") or [])]
        manifest_summary = {
            "schema_version": _share_text(manifest.get("schema_version"), 16, "1.0"),
            "name": name,
            "version": version,
            "category": category,
            "description": description,
            "runtime_type": "static",
            "entry_file": entry_file,
            "persists_data": bool(storage_meta.get("persists_data")),
            "allowed_roles": allowed_roles,
        }
        verification = {
            "zip_inspection": "passed",
            "manifest_identity": "matched",
            "entry_file": "present",
            "sha256": "pinned",
            "content_hash": assessment["content_hash"],
            "source": assessment["source_type"],
            "catalog_id": assessment["catalog_id"],
            "signature": assessment["signature_status"],
            "signature_key_id": assessment["signature_key_id"],
        }
        return name, category, description_override, manifest_summary, verification

    def _share_store_archive(self, actor, source_module_id, package_hash, source_bytes):
        """Save or verify the immutable share snapshot in the bucket."""
        share_id = _shared_game_id(actor["id"], source_module_id, package_hash)
        archive_ref = f"game-shares/{share_id}/{package_hash}/"
        archive_path = archive_ref + "package.zip"
        archive_blob = self.bucket.blob(archive_path)
        archive_created_generation = None
        if archive_blob.exists():
            try:
                archive_blob.reload()
                saved_size = int(archive_blob.size)
                saved_generation = int(archive_blob.generation)
                if saved_size < 1 or saved_generation < 1 or saved_size > SHARED_GAME_MAX_PACKAGE_BYTES:
                    raise ValueError("invalid saved snapshot metadata")
                saved = archive_blob.download_as_bytes(if_generation_match=saved_generation,
                                                       raw_download=True)
            except Exception as exc:
                raise IdentityError("공유 스냅샷을 확인하지 못했습니다.", 503,
                                    "SHARED_GAME_SNAPSHOT_UNAVAILABLE") from exc
            if (len(saved) != saved_size or len(saved) != len(source_bytes)
                    or not hmac.compare_digest(hashlib.sha256(saved).hexdigest(), package_hash)):
                raise IdentityError("이미 저장된 공유 스냅샷이 원본과 다릅니다.", 409,
                                    "SHARED_GAME_SNAPSHOT_TAMPERED")
        else:
            try:
                archive_blob.upload_from_string(source_bytes, content_type="application/zip",
                                                if_generation_match=0)
                archive_created_generation = archive_blob.generation
            except Exception:
                # A concurrent publish may have created the exact immutable
                # object; accept only the identical bytes.
                if not archive_blob.exists():
                    raise IdentityError("공유 스냅샷 저장에 실패했습니다.", 503,
                                        "SHARED_GAME_SNAPSHOT_UNAVAILABLE")
                archive_blob.reload()
                saved_size = int(archive_blob.size)
                saved_generation = int(archive_blob.generation)
                if saved_size < 1 or saved_generation < 1 or saved_size > SHARED_GAME_MAX_PACKAGE_BYTES:
                    raise IdentityError("공유 스냅샷 저장 결과를 확인할 수 없습니다.", 409,
                                        "SHARED_GAME_SNAPSHOT_TAMPERED")
                saved = archive_blob.download_as_bytes(if_generation_match=saved_generation,
                                                       raw_download=True)
                if (len(saved) != saved_size or len(saved) != len(source_bytes)
                        or not hmac.compare_digest(hashlib.sha256(saved).hexdigest(), package_hash)):
                    raise IdentityError("공유 스냅샷 저장 결과가 원본과 다릅니다.", 409,
                                        "SHARED_GAME_SNAPSHOT_TAMPERED")
        return share_id, archive_ref, archive_path, archive_blob, archive_created_generation

    def withdraw_game_share(self, actor, payload):
        self._teacher_uid(actor)
        raw_id = payload.get("id") or payload.get("submission_id") or payload.get("share_id")
        share_id = _safe_id(raw_id, "공유 게임 ID")
        ref = self.db.collection("gameShares").document(share_id)
        snap = ref.get()
        share = snap.to_dict() if snap.exists else None
        if not share:
            for candidate in self.db.collection("gameShares").where("source_submission_id", "==", share_id).limit(1).stream():
                share = candidate.to_dict() or {}
                ref = candidate.reference
                share_id = candidate.id
                break
        if not share or share.get("owner_id") != actor["id"]:
            raise IdentityError("본인이 게시한 공유 게임만 철회할 수 있습니다.", 404,
                                "SHARED_GAME_NOT_FOUND")
        if share.get("status") == "withdrawn":
            return {"id": share_id, "status": "withdrawn", "already_withdrawn": True}
        now_iso = datetime.now(timezone.utc).isoformat()
        ref.update({"status": "withdrawn", "withdrawn_at": now_iso, "updated_at": now_iso})
        sub_id = share.get("source_submission_id")
        if sub_id:
            try:
                self.db.collection("gameSubmissions").document(sub_id).update({
                    "marketplace_shared": False, "withdrawn_at": now_iso, "updated_at": now_iso
                })
            except Exception:
                pass
        core_store.audit_log_doc(self.db, uuid.uuid4().hex).set({
            "actor_id": actor["id"],
            "action": "game_share_withdraw",
            "target_type": "game_share",
            "target_id": share_id,
            "details": {"source_submission_id": sub_id},
            "created_at": now_iso,
        })
        drop_quietly(getattr(self, "cover_drop", None), "game", share_id)  # MKCOVER
        return {"id": share_id, "status": "withdrawn"}

    def install_game_share(self, actor, share_id, payload=None):
        """Copy one published snapshot into the receiving teacher's own module list."""
        self._teacher_uid(actor)
        if not isinstance(payload, dict) or payload.get("reviewed") is not True:
            raise IdentityError("상세 내용과 검증 결과를 확인한 뒤 수업에 추가할 수 있습니다.", 400,
                                "SHARED_GAME_REVIEW_REQUIRED")
        share_id = _safe_id(share_id, "공유 게임 ID")
        share_ref = self.db.collection("gameShares").document(share_id)
        share_snap = share_ref.get()
        share = share_snap.to_dict() if share_snap.exists else None
        if not share:
            raise IdentityError("공유 게임을 찾을 수 없습니다.", 404, "SHARED_GAME_NOT_FOUND")
        if share.get("status") != "published":
            raise IdentityError("철회된 공유 게임은 새로 수업에 추가할 수 없습니다.", 409,
                                "SHARED_GAME_WITHDRAWN")
        require_marketplace_access(self.db, actor.get("id"), "game", share_id, share)
        package_hash = str(share.get("package_hash") or "")
        version = str(share.get("version") or "")
        source_module_id = _safe_id(share.get("source_module_id"), "원본 모듈 ID")
        if (len(source_module_id) > 200
                or not re.fullmatch(r"[0-9a-f]{64}", package_hash)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}", version)):
            raise IdentityError("공유 게임의 버전·해시 정보를 확인할 수 없습니다.", 409,
                                "SHARED_GAME_INVALID")
        if share.get("source_submission_id"):
            pointer_result = self._install_share_as_pointer(
                actor, share_id, share, share_ref, source_module_id)
            if pointer_result is not None:
                return pointer_result
        source_bytes = self._shared_archive_bytes(share, share_id, package_hash)
        source_submission = None
        if share.get("source_submission_id"):
            submission_id = _safe_id(share.get("source_submission_id"), "제출 ID")
            _, source_submission = self._load_submission(submission_id)
            if (share.get("package_hash") != source_submission.get("package_hash")
                    or share.get("content_hash") != source_submission.get("content_hash")):
                raise IdentityError("공유 스냅샷과 승인된 제출물의 해시가 다릅니다.", 409,
                                    "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")
            assessment = self._approved_submission_assessment(
                submission_id, source_submission, source_bytes)
            if assessment["content_hash"] != share.get("content_hash"):
                raise IdentityError("공유 스냅샷의 내용 해시가 승인 기록과 다릅니다.", 409,
                                    "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")
        else:
            assessment = self._assess_package_source(source_bytes)
        manifest, entry_file = self._shared_install_manifest(share, assessment, source_bytes, source_module_id, version)

        publisher_id = _safe_id(share.get("owner_id"), "게시자 ID")
        local_id = _shared_install_id(actor["id"], publisher_id, source_module_id)
        if local_id in BUILTIN_GAMES:
            raise IdentityError("공유 게임 ID가 내장 게임과 충돌합니다.", 409, "SHARED_GAME_ID_CONFLICT")
        self._enforce_game_storage_quota(actor, local_id, version, package_hash, len(source_bytes))
        version_prefix = self._stage_package_bytes(local_id, version, package_hash,
                                                   source_bytes, entry_file)
        now_iso = datetime.now(timezone.utc).isoformat()
        doc_data = {
            "id": local_id,
            "install_id": local_id,
            "source_module_id": source_module_id,
            "owner_id": actor["id"],
            "name": share.get("title") or manifest.get("name") or source_module_id,
            "version": version,
            "author": "",
            "category": share.get("category") or "학습 게임",
            "description": share.get("description") or "",
            "runtime_type": "static",
            "entry_file": entry_file,
            "endpoints": _share_endpoints(manifest),
            "transports": _share_transports(manifest),
            "permissions": _share_permissions(manifest),
            "is_builtin": False,
            "status": "installed",
            "package_hash": package_hash,
            "package_bytes": len(source_bytes),
            "content_hash": assessment["content_hash"],
            "source_type": assessment["source_type"],
            "catalog_id": assessment["catalog_id"],
            "submission_id": source_submission.get("id") if source_submission else None,
            "submission_package_hash": (source_submission.get("package_hash")
                                        if source_submission else None),
            "submission_content_hash": (source_submission.get("content_hash")
                                        if source_submission else None),
            "storage_layout": "versioned",
            "storage_prefix": version_prefix,
            "installed_at": now_iso,
            "shared_from": {
                "share_id": share_id,
                "source_module_id": source_module_id,
                "source_version": version,
                "package_hash": package_hash,
                "installed_at": now_iso,
            },
        }
        local_ref = self.db.collection("gameModules").document(local_id)
        audit_ref = core_store.audit_log_doc(self.db, uuid.uuid4().hex)

        from google.cloud.firestore import transactional

        @transactional
        def _install_shared(transaction):
            current_share_snap = share_ref.get(transaction=transaction)
            current_local_snap = local_ref.get(transaction=transaction)
            current_share = current_share_snap.to_dict() if current_share_snap.exists else None
            if (not current_share or current_share.get("status") != "published"
                    or current_share.get("package_hash") != package_hash):
                raise IdentityError("철회되었거나 변경된 공유 게임은 수업에 추가할 수 없습니다.", 409,
                                    "SHARED_GAME_WITHDRAWN")
            if source_submission is not None:
                submission_id = share.get("source_submission_id")
                if (not isinstance(submission_id, str)
                        or submission_id != source_submission.get("id")):
                    raise IdentityError("공유 게임의 제출물 연결이 변경되었습니다.", 409,
                                        "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")
                current_submission_snap = self.db.collection("gameSubmissions").document(
                    submission_id).get(transaction=transaction)
                current_submission = (current_submission_snap.to_dict()
                                      if current_submission_snap.exists else None)
                if not self._submission_share_binding_matches(
                        submission_id, current_submission, current_share):
                    raise IdentityError("승인이 철회되었거나 변경된 제출물의 공유 사본은 수업에 추가할 수 없습니다.",
                                        409, "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")
            current_doc = current_local_snap.to_dict() if current_local_snap.exists else None
            if current_doc:
                if current_doc.get("owner_id") != actor["id"]:
                    raise IdentityError("다른 계정이 추가한 게임은 덮어쓸 수 없습니다.", 403,
                                        "MODULE_OWNER_REQUIRED")
                if (current_doc.get("version") == version
                        and current_doc.get("package_hash") != package_hash):
                    raise IdentityError("같은 모듈 버전에 다른 파일을 덮어쓸 수 없습니다.", 409,
                                        "MODULE_VERSION_CONFLICT")
                if (current_doc.get("status") == "installed"
                        and current_doc.get("package_hash") == package_hash):
                    return {"already_installed": True}
            self._require_module_stopped(transaction, local_id)
            quota_ref, quota_data = self._storage_commit_guard(
                transaction, actor, local_id, version, package_hash, len(source_bytes))
            old_version = current_doc.get("version") if current_doc else None
            if current_doc and old_version and old_version != version:
                old_backup_ref = self.db.collection("gameModuleBackups").document(
                    f"{local_id}__{old_version}")
                old_backup_snap = old_backup_ref.get(transaction=transaction)
                if old_backup_snap.exists and (
                        old_backup_snap.to_dict() or {}).get("package_hash") != current_doc.get("package_hash"):
                    raise IdentityError("기존 추가 버전 기록과 충돌합니다.", 409,
                                        "MODULE_VERSION_CONFLICT")
                if not old_backup_snap.exists:
                    transaction.set(old_backup_ref, {**current_doc, "backed_up_at": now_iso})
            doc_data["previous_version"] = old_version
            transaction.set(quota_ref, quota_data)
            transaction.set(local_ref, doc_data)
            transaction.set(audit_ref, {
                "actor_id": actor["id"],
                "action": "game_share_install",
                "target_type": "game_module",
                "target_id": local_id,
                "details": {"share_id": share_id, "version": version, "hash": package_hash,
                            "reviewed": True},
                "created_at": now_iso,
            })
            return {"already_installed": False}

        outcome = self._module_commit(actor, _install_shared) or {}
        return {
            "success": True,
            "module_id": local_id,
            "install_id": local_id,
            "source_module_id": source_module_id,
            "share_id": share_id,
            "version": version,
            "source_type": assessment["source_type"],
            "submission_id": source_submission.get("id") if source_submission else None,
            "status": "installed",
            "already_installed": bool(outcome.get("already_installed")),
        }

    def _shared_archive_bytes(self, share, share_id, package_hash):
        """Read the saved snapshot of a share and verify its size and hash."""
        if not self.bucket:
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        archive_path = _shared_game_storage_prefix(share_id, package_hash) + "package.zip"
        if share.get("archive_object") not in (None, archive_path):
            raise IdentityError("공유 게임 스냅샷 경로가 기록과 다릅니다.", 409,
                                "SHARED_GAME_SNAPSHOT_UNAVAILABLE")
        blob = self.bucket.blob(archive_path)
        if not blob.exists():
            raise IdentityError("공유 게임 스냅샷을 찾을 수 없습니다.", 409,
                                "SHARED_GAME_SNAPSHOT_UNAVAILABLE")
        try:
            blob.reload()
            source_size = int(blob.size)
            source_generation = int(blob.generation)
            if source_size < 1 or source_generation < 1:
                raise ValueError("missing snapshot metadata")
            if source_size > SHARED_GAME_MAX_PACKAGE_BYTES:
                raise IdentityError("공유 게임 스냅샷이 최대 허용치(50MB)를 초과했습니다.", 413,
                                    "SHARED_GAME_PACKAGE_TOO_LARGE")
            source_bytes = blob.download_as_bytes(if_generation_match=source_generation,
                                                  raw_download=True)
        except IdentityError:
            raise
        except Exception as exc:
            raise IdentityError("공유 게임 스냅샷을 읽지 못했습니다.", 503,
                                "SHARED_GAME_SNAPSHOT_UNAVAILABLE") from exc
        if (len(source_bytes) != source_size
                or not hmac.compare_digest(hashlib.sha256(source_bytes).hexdigest(), package_hash)):
            raise IdentityError("공유 게임 스냅샷이 게시 당시 해시와 다릅니다.", 409,
                                "SHARED_GAME_PACKAGE_TAMPERED")
        return source_bytes

    def _shared_install_manifest(self, share, assessment, source_bytes, source_module_id, version):
        """Check the snapshot manifest against the share record."""
        inspection = assessment["inspection"]
        manifest = inspection.get("manifest") or {}
        runtime = _manifest_runtime(manifest)
        entry_file = _share_path(runtime["entry_file"], "index.html")
        if (manifest.get("id") != source_module_id or str(manifest.get("version") or "") != version
                or runtime["type"] != "static"
                or entry_file != share.get("entry_file")
                or share.get("package_bytes") not in (None, len(source_bytes))
                or share.get("file_count") not in (None, inspection.get("file_count"))
                or share.get("unpacked_bytes") not in (None, inspection.get("unpacked_size"))
                or share.get("content_hash") not in (None, assessment["content_hash"])
                or (share.get("signature_status") == "verified"
                    and assessment["signature_status"] != "verified")):
            raise IdentityError("공유 게임 패키지가 게시 정보와 다릅니다.", 409,
                                "SHARED_GAME_PACKAGE_MISMATCH")
        return manifest, entry_file

    def _installed_archive_content_hash(self, install_id, module_doc):
        """Read an existing immutable archive to compare legacy rows stably."""
        if not self.bucket:
            return None
        try:
            blob = self.bucket.blob(_module_storage_prefix(install_id, module_doc) + "__package.zip")
            if not blob.exists():
                return None
            return _package_content_hash(blob.download_as_bytes())
        except Exception:
            return None
