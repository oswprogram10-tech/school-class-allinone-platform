"""Package submission and review section of the game service, split out as a mixin.

``GameService`` in ``cloud/game_service.py`` inherits ``GameSubmissionsMixin``.
Rule: this module never imports ``cloud.game_service`` (that module imports this one).
"""
from datetime import datetime, timezone
import hashlib
import hmac
import re
import uuid

from .identity import IdentityError
from .marketplace import search_blob_from_fields
from .marketplace_covers import drop_quietly
from .game_package import (
    inspect_package_signature as _inspect_package_signature,
    package_content_hash as _package_content_hash,
)
from . import game_scanning
from . import local_compat
from . import market_certificate

from .game_service_shared import (AdminReviewer, BUILTIN_GAMES, GAME_PRODUCTS, GAME_VERSIONS,
                                  SHARED_GAME_MAX_PREVIEW_FILES, SHARED_GAME_TERMS_VERSION,
                                  SUBMISSION_MAX_REASON_CHARS, SUBMISSION_TERMS_VERSION,
                                  _clear_pointer_cache, _manifest_runtime, _product_id,
                                  _require_no_inline_script, _safe_id, _share_path, _share_text,
                                  _shared_game_id, _version_doc_id)


class GameSubmissionsMixin:
    """Package submission and review methods of ``GameService``."""

    # --------------------------------------------------------------------------
    # Teacher-authored package submission and independent review
    # --------------------------------------------------------------------------
    def _record_game_scan(self, actor_id, target_type, target_id, report):
        """Audit one scan outcome (verdict and per-tool status only, never findings)."""
        if report.get("verdict") == "skipped":
            return
        try:
            self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
                "actor_id": actor_id, "action": "game_scan",
                "target_type": target_type, "target_id": target_id,
                "details": {"stage": report.get("stage"), "verdict": report.get("verdict"),
                            "package_sha256": report.get("package_sha256"),
                            "tools": {name: tool.get("status")
                                      for name, tool in (report.get("tools") or {}).items()}},
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
        except Exception:
            pass  # the scan decision stands even if the audit write fails

    def _scan_game_bytes(self, actor, source_bytes, *, stage, target_type, target_id=None,
                         blocked_status=400, audit_clean=True):
        """Scan raw package bytes and refuse blocked or unscannable packages.

        ``unavailable`` is a refusal, never a pass. Returns the stored report.
        """
        report = game_scanning.scan_package(source_bytes, stage=stage, settings=self.settings)
        verdict = report.get("verdict")
        if verdict != "skipped" and (verdict != "clean" or audit_clean):
            self._record_game_scan(actor["id"], target_type,
                                   target_id or str(report.get("package_sha256") or ""), report)
        if verdict == "blocked":
            tool, rule = game_scanning.blocking_reason(report)
            raise IdentityError(
                f"악성코드 검사에서 차단되었습니다 ({tool}: {rule or '검사 결과'}).",
                blocked_status, "GAME_SCAN_BLOCKED")
        if verdict not in {"clean", "skipped"}:
            raise IdentityError("악성코드 검사를 사용할 수 없어 처리할 수 없습니다. 잠시 후 다시 시도해 주세요.",
                                503, "GAME_SCAN_UNAVAILABLE")
        return report

    def _inspect_submission_bytes(self, source):
        """Inspect a teacher submission without treating it as approved yet."""
        inspection = self.inspect_package(source)
        if not inspection.get("valid"):
            reason = inspection["reasons"][0] if inspection.get("reasons") else "패키지 검사 실패"
            raise IdentityError(reason, 400, "PACKAGE_INSPECTION_FAILED")
        raw_source = inspection.get("_source_bytes")
        manifest = inspection.get("manifest") or {}
        source_module_id = _safe_id(manifest.get("id"), "모듈 ID")
        if len(source_module_id) > 200:
            raise IdentityError("모듈 ID가 제출 가능한 길이를 초과했습니다.", 400, "INVALID_MODULE_ID")
        if source_module_id in BUILTIN_GAMES:
            raise IdentityError("내장 게임 ID는 제출할 수 없습니다.", 400, "BUILTIN_CANNOT_BE_REPLACED")
        runtime = _manifest_runtime(manifest)
        if runtime["type"] != "static":
            raise IdentityError("정적 웹 모듈만 제출할 수 있습니다.", 400, "UNSUPPORTED_RUNTIME_TYPE")
        version = str(manifest.get("version") or "1.0.0").strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}", version):
            raise IdentityError("모듈 버전 형식이 올바르지 않습니다.", 400, "INVALID_MODULE_VERSION")
        entry_file = _share_path(runtime["entry_file"], "index.html")
        if entry_file != runtime["entry_file"]:
            raise IdentityError("모듈 시작 파일 경로가 올바르지 않습니다.", 400, "INVALID_ENTRY_FILE")
        _require_no_inline_script(raw_source)
        signature = _inspect_package_signature(raw_source, trusted_keys=self.trusted_keys)
        if signature["status"] == "invalid":
            raise IdentityError("패키지 서명이 유효하지 않습니다: "
                                + str(signature.get("reason") or "검증 실패"),
                                400, "PACKAGE_SIGNATURE_INVALID")
        if signature["status"] == "unavailable":
            raise IdentityError("서명 검증 도구를 사용할 수 없어 제출할 수 없습니다.",
                                503, "SIGNATURE_VERIFICATION_UNAVAILABLE")
        content_hash = _package_content_hash(raw_source)
        files, files_truncated, entry_preview, preview_truncated = self._share_file_index(
            raw_source, entry_file)
        storage_meta = manifest.get("storage") if isinstance(manifest.get("storage"), dict) else {}
        permissions = manifest.get("permissions") if isinstance(manifest.get("permissions"), dict) else {}
        name = _share_text(manifest.get("name"), 120, source_module_id)
        category = _share_text(manifest.get("category"), 60, "학습 게임")
        description = _share_text(manifest.get("description"), 1000, "")
        manifest_summary = {
            "schema_version": _share_text(manifest.get("schema_version"), 16, "1.0"),
            "name": name,
            "version": version,
            "category": category,
            "description": description,
            "runtime_type": "static",
            "entry_file": entry_file,
            "persists_data": bool(storage_meta.get("persists_data")),
            "allowed_roles": [role for role in ("teacher", "student")
                              if role in (permissions.get("allowed_roles") or [])],
        }
        verification = {
            "zip_inspection": "passed",
            "manifest_identity": "matched",
            "entry_file": "present",
            "sha256": "pinned",
            "content_hash": content_hash,
            "source": "teacher_submission",
            "signature": signature["status"],
            "signature_key_id": signature.get("key_id") if signature["status"] == "verified" else None,
        }
        return {
            "inspection": inspection,
            "source_bytes": raw_source,
            "package_hash": inspection["sha256"],
            "content_hash": content_hash,
            "source_module_id": source_module_id,
            "version": version,
            "entry_file": entry_file,
            "title": name,
            "category": category,
            "description": description,
            "manifest_summary": manifest_summary,
            "files": files[:SHARED_GAME_MAX_PREVIEW_FILES],
            "files_truncated": files_truncated,
            "entry_preview": entry_preview,
            "entry_preview_truncated": preview_truncated,
            "file_count": int(inspection.get("file_count") or 0),
            "package_bytes": len(raw_source),
            "unpacked_bytes": int(inspection.get("unpacked_size") or 0),
            "signature_status": signature["status"],
            "signature_key_id": signature.get("key_id") if signature["status"] == "verified" else None,
            "verification": verification,
            "local_compat": local_compat.check(raw_source),
        }

    @staticmethod
    def _submission_package_view(data):
        return {
            "title": data["title"],
            "version": data["version"],
            "category": data["category"],
            "description": data["description"],
            "package_hash": data["package_hash"],
            "content_hash": data["content_hash"],
            "package_bytes": data["package_bytes"],
            "unpacked_bytes": data["unpacked_bytes"],
            "file_count": data["file_count"],
            "entry_file": data["entry_file"],
            "signature_status": data["signature_status"],
            "signature_key_id": data["signature_key_id"],
            "source_type": "teacher_submission",
            "verification": data["verification"],
            "local_compat": data["local_compat"],
            "manifest": data["manifest_summary"],
            "files": data["files"],
            "files_truncated": data["files_truncated"],
            "entry_preview": data["entry_preview"],
            "entry_preview_truncated": data["entry_preview_truncated"],
            "terms_version": SUBMISSION_TERMS_VERSION,
        }

    def inspect_submission(self, actor, payload):
        self._teacher_uid(actor)
        return self._submission_package_view(self._inspect_submission_bytes(payload))

    def _load_submission(self, submission_id):
        submission_id = _safe_id(submission_id, "제출 ID")
        snap = self.db.collection("gameSubmissions").document(submission_id).get()
        if not snap.exists:
            raise IdentityError("게임 제출물을 찾을 수 없습니다.", 404, "SUBMISSION_NOT_FOUND")
        return snap, snap.to_dict() or {}

    @staticmethod
    def _submission_view(actor, submission_id, doc, *, reviewer_view=False, detail=False):
        is_owner = doc.get("owner_id") == actor["id"]
        status = doc.get("status")
        visibility = doc.get("visibility") or ("public" if doc.get("marketplace_shared") else "private")
        item = {
            "id": submission_id,
            "visibility": visibility,
            "rights_confirmed": bool(doc.get("rights_confirmed")),
            "marketplace_shared": bool(doc.get("marketplace_shared")),
            "marketplace_published_at": doc.get("marketplace_published_at"),
            "marketplace_share_id": doc.get("marketplace_share_id"),
            "withdrawn_at": None if bool(doc.get("marketplace_shared")) else doc.get("withdrawn_at"),
            "runtime_type": "static",
            "title": doc.get("title") or doc.get("source_module_id") or submission_id,
            "version": doc.get("version", ""),
            "category": doc.get("category", ""),
            "description": doc.get("description", ""),
            "status": status,
            "created_at": doc.get("created_at"),
            "updated_at": doc.get("updated_at"),
            "reviewed_at": doc.get("reviewed_at"),
            "rejection_reason": doc.get("rejection_reason"),
            "revoked_at": doc.get("revoked_at"),
            "revoke_reason": doc.get("revoke_reason"),
            "package_hash": doc.get("package_hash"),
            "content_hash": doc.get("content_hash"),
            "package_bytes": doc.get("package_bytes"),
            "unpacked_bytes": doc.get("unpacked_bytes"),
            "file_count": doc.get("file_count"),
            "entry_file": doc.get("entry_file"),
            "signature_status": doc.get("signature_status"),
            "local_compat": doc.get("local_compat"),
            "source_type": "teacher_submission",
            "is_owner": is_owner,
            "reviewer_view": bool(reviewer_view),
            "installable": bool(is_owner and status == "approved" and doc.get("approval")),
            "can_review": bool(reviewer_view and status == "pending_review" and not is_owner),
            "scan_status": game_scanning.scan_status(doc.get("scan_report")),
        }
        if detail:
            item["package"] = {
                "scan_report": doc.get("scan_report") or {},
                "manifest": doc.get("manifest", {}),
                "files": doc.get("files", []),
                "files_truncated": bool(doc.get("files_truncated")),
                "entry_preview": doc.get("entry_preview", ""),
                "entry_preview_truncated": bool(doc.get("entry_preview_truncated")),
                "verification": doc.get("verification", {}),
                "terms_version": doc.get("terms_version"),
            }
        return item

    def submit_game_package(self, actor, payload):
        self._teacher_uid(actor)
        if not isinstance(payload, dict) or payload.get("privacy_confirmed") is not True:
            raise IdentityError("학생 이름·답안·성적·학급 자료가 포함되지 않았음을 확인해야 제출할 수 있습니다.",
                                400, "SUBMISSION_PRIVACY_REQUIRED")
        visibility = payload.get("visibility")
        if visibility is not None:
            visibility = str(visibility).strip().lower()
            if visibility not in {"public", "private"}:
                raise IdentityError("올바른 공개 범위를 선택해 주세요 (public 또는 private).", 400, "INVALID_REQUEST")
        else:
            visibility = "private"
        rights_confirmed = payload.get("rights_confirmed") is True
        if visibility == "public" and not rights_confirmed:
            raise IdentityError("마켓플레이스 공개 제출에는 자료 공유 권리 확인이 필요합니다.",
                                400, "SUBMISSION_RIGHTS_REQUIRED")
        migration_key = payload.get("_migration_key")
        if migration_key is not None:
            if not isinstance(migration_key, str) or not re.fullmatch(r"[0-9a-f]{64}", migration_key):
                raise IdentityError("이관 중복 방지 키를 확인해 주세요.", 400, "INVALID_REQUEST")
            for existing in self.db.collection("gameSubmissions").where("_migration_key", "==", migration_key).limit(1).stream():
                doc = existing.to_dict() or {}
                if doc.get("owner_id") != actor["id"]:
                    raise IdentityError("다른 계정의 이관 게임 제출과 충돌했습니다.", 409, "MIGRATION_CONFLICT")
                return self._submission_view(actor, existing.id, doc, detail=True)
        data = self._inspect_submission_bytes(payload)
        # A version of a product is immutable: refuse a different package under the
        # same version string before spending a scan on it.
        product_id = _product_id(actor["id"], data["source_module_id"])
        version_id = _version_doc_id(product_id, data["version"])
        version_ref = self.db.collection(GAME_VERSIONS).document(version_id)
        product_ref = self.db.collection(GAME_PRODUCTS).document(product_id)
        existing_version_snap = version_ref.get()
        existing_version = existing_version_snap.to_dict() if existing_version_snap.exists else None
        if existing_version and existing_version.get("status") != "rejected":
            if existing_version.get("package_hash") == data["package_hash"]:
                prior = self.db.collection("gameSubmissions").document(
                    str(existing_version.get("submission_id"))).get()
                if prior.exists:
                    return self._submission_view(actor, prior.id, prior.to_dict() or {}, detail=True)
            raise IdentityError("이미 있는 버전입니다. manifest의 version을 올려 주세요.", 409,
                                "GAME_VERSION_EXISTS")
        # Scan before anything is written to Storage.
        # A clean result is audited once below, when the submission id exists.
        scan_report = self._scan_game_bytes(actor, data["source_bytes"], stage="upload",
                                            target_type="game_package", audit_clean=False)
        if not self.bucket:
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        submission_id = "sub-" + uuid.uuid4().hex
        prefix = f"game-submissions/{submission_id}/{data['package_hash']}/"
        archive_path = prefix + "package.zip"
        blob = self.bucket.blob(archive_path)
        try:
            blob.upload_from_string(data["source_bytes"], content_type="application/zip",
                                    if_generation_match=0)
            blob.reload()
            generation = int(blob.generation)
            if generation < 1:
                raise ValueError("missing generation")
            saved = blob.download_as_bytes(if_generation_match=generation, raw_download=True)
        except Exception as exc:
            raise IdentityError("제출 ZIP 저장에 실패했습니다.", 503, "SUBMISSION_STORAGE_FAILED") from exc
        if (len(saved) != len(data["source_bytes"])
                or not hmac.compare_digest(hashlib.sha256(saved).hexdigest(), data["package_hash"])):
            try:
                blob.delete(if_generation_match=generation)
            except Exception:
                pass
            raise IdentityError("제출 ZIP 저장 검증에 실패했습니다.", 503, "SUBMISSION_STORAGE_FAILED")
        now_iso = datetime.now(timezone.utc).isoformat()
        doc = {
            "id": submission_id,
            "owner_id": actor["id"],
            "status": "pending_review",
            "visibility": visibility,
            "rights_confirmed": rights_confirmed,
            "rights_confirmed_at": now_iso if rights_confirmed else None,
            "marketplace_shared": False,
            "marketplace_published_at": None,
            "marketplace_share_id": None,
            "withdrawn_at": None,
            "source_module_id": data["source_module_id"],
            "title": data["title"],
            "version": data["version"],
            "category": data["category"],
            "description": _share_text(payload.get("description"), 1000, data["description"]),
            "subject": _share_text(payload.get("subject"), 100, ""),
            "grade_band": _share_text(payload.get("grade_band"), 40, ""),
            "tags": [_share_text(tag, 30, "") for tag in (payload.get("tags") or []) if isinstance(tag, str)][:10],
            "entry_file": data["entry_file"],
            "manifest": data["manifest_summary"],
            "files": data["files"],
            "files_truncated": data["files_truncated"],
            "entry_preview": data["entry_preview"],
            "entry_preview_truncated": data["entry_preview_truncated"],
            "package_hash": data["package_hash"],
            "content_hash": data["content_hash"],
            "package_bytes": data["package_bytes"],
            "unpacked_bytes": data["unpacked_bytes"],
            "file_count": data["file_count"],
            "signature_status": data["signature_status"],
            "signature_key_id": data["signature_key_id"],
            "verification": data["verification"],
            "local_compat": data["local_compat"],
            "scan_report": {"upload": scan_report},
            "storage_layout": "submission-archive-v1",
            "storage_prefix": prefix,
            "archive_object": archive_path,
            "archive_generation": str(generation),
            "privacy_confirmed": True,
            "privacy_confirmed_at": now_iso,
            "terms_version": SUBMISSION_TERMS_VERSION,
            "approval": None,
            "reviewer_uid": None,
            "reviewed_at": None,
            "rejection_reason": None,
            "revoked_at": None,
            "revoke_reason": None,
            "product_id": product_id,
            "version_id": version_id,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        if migration_key is not None:
            doc["_migration_key"] = migration_key
        version_doc = self._new_version_doc(
            product_id, submission_id, doc,
            self._manifest_runtime_fields((data["inspection"] or {}).get("manifest")), now_iso)
        # The submission, its version and the product are written together.
        try:
            product_snap = product_ref.get()
            batch = self.db.batch()
            batch.create(self.db.collection("gameSubmissions").document(submission_id), doc)
            if existing_version:
                batch.set(version_ref, version_doc)  # a rejected version may be submitted again
            else:
                batch.create(version_ref, version_doc)
            if product_snap.exists:
                batch.update(product_ref, {"title": data["title"], "category": data["category"],
                                           "updated_at": now_iso})
            else:
                batch.create(product_ref, self._new_product_doc(
                    actor["id"], data["source_module_id"], product_id,
                    data["title"], data["category"], now_iso))
            batch.commit()
        except Exception as exc:
            try:
                blob.delete(if_generation_match=generation)
            except Exception:
                pass
            raced = version_ref.get()
            if raced.exists and not existing_version:
                raise IdentityError("이미 있는 버전입니다. manifest의 version을 올려 주세요.", 409,
                                    "GAME_VERSION_EXISTS") from exc
            raise IdentityError("제출 기록을 저장하지 못했습니다.", 503, "SUBMISSION_STORAGE_FAILED") from exc
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor["id"],
            "action": "game_submission_create",
            "target_type": "game_submission",
            "target_id": submission_id,
            "details": {"source_module_id": data["source_module_id"],
                        "version": data["version"], "package_hash": data["package_hash"],
                        "content_hash": data["content_hash"]},
            "created_at": now_iso,
        })
        self._record_game_scan(actor["id"], "game_submission", submission_id, scan_report)
        return self._submission_view(actor, submission_id, doc, detail=True)

    def list_my_submissions(self, actor):
        self._teacher_uid(actor)
        rows = []
        for snap in (self.db.collection("gameSubmissions")
                     .where("owner_id", "==", actor["id"]).limit(100).stream()):
            doc = snap.to_dict() or {}
            rows.append(self._submission_view(actor, snap.id, doc))
        rows.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return {"submissions": rows, "reviewer": self._is_reviewer(actor)}

    def list_pending_submissions(self, actor):
        self._reviewer_uid(actor)
        rows = []
        for snap in (self.db.collection("gameSubmissions")
                     .where("status", "==", "pending_review")
                     .order_by("created_at", direction="DESCENDING").limit(100).stream()):
            rows.append(self._submission_view(actor, snap.id, snap.to_dict() or {},
                                              reviewer_view=True))
        return {"submissions": rows, "reviewer": True}

    REVIEW_LIST_STATUSES = ("pending_review", "approved", "rejected")

    def list_submissions_for_review(self, actor, status="pending_review"):
        """Reviewer list by status; approved rows let the admin site revoke an approval."""
        self._reviewer_uid(actor)
        if status not in self.REVIEW_LIST_STATUSES:
            raise IdentityError("검토 목록 상태를 확인해 주세요.", 400, "INVALID_REQUEST")
        rows = []
        for snap in (self.db.collection("gameSubmissions")
                     .where("status", "==", status)
                     .order_by("created_at", direction="DESCENDING").limit(100).stream()):
            rows.append(self._submission_view(actor, snap.id, snap.to_dict() or {},
                                              reviewer_view=True))
        return {"submissions": rows, "reviewer": True, "status": status}

    def get_submission(self, actor, submission_id):
        if not isinstance(actor, AdminReviewer):
            self._teacher_uid(actor)
        snap, doc = self._load_submission(submission_id)
        owner = doc.get("owner_id") == actor["id"]
        reviewer = self._is_reviewer(actor)
        if not owner and not reviewer:
            raise IdentityError("게임 제출물을 찾을 수 없습니다.", 404, "SUBMISSION_NOT_FOUND")
        return self._submission_view(actor, snap.id, doc, reviewer_view=reviewer, detail=True)

    def _read_submission_archive(self, submission_id, doc):
        if not self.bucket:
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        package_hash = str(doc.get("package_hash") or "")
        prefix = f"game-submissions/{submission_id}/{package_hash}/"
        archive_path = prefix + "package.zip"
        if (doc.get("storage_layout") != "submission-archive-v1"
                or doc.get("storage_prefix") != prefix
                or doc.get("archive_object") != archive_path
                or not str(doc.get("archive_generation") or "").isdigit()
                or not re.fullmatch(r"[0-9a-f]{64}", package_hash)):
            raise IdentityError("제출 패키지 경로가 올바르지 않습니다.", 409,
                                "SUBMISSION_PACKAGE_TAMPERED")
        blob = self.bucket.blob(archive_path)
        if not blob.exists():
            raise IdentityError("제출 ZIP을 찾을 수 없습니다.", 409, "SUBMISSION_PACKAGE_TAMPERED")
        try:
            blob.reload()
            generation = int(blob.generation)
            recorded_generation = doc.get("archive_generation")
            if recorded_generation is not None and str(generation) != str(recorded_generation):
                raise IdentityError("제출 ZIP의 저장 세대가 제출 당시와 다릅니다.", 409,
                                    "SUBMISSION_PACKAGE_TAMPERED")
            raw = blob.download_as_bytes(if_generation_match=generation, raw_download=True)
        except IdentityError:
            raise
        except Exception as exc:
            raise IdentityError("제출 ZIP을 읽지 못했습니다.", 503,
                                "SUBMISSION_STORAGE_UNAVAILABLE") from exc
        if (len(raw) != self._kind_int(doc.get("package_bytes"))
                or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), package_hash)):
            raise IdentityError("제출 ZIP이 제출 당시 해시와 다릅니다.", 409,
                                "SUBMISSION_PACKAGE_TAMPERED")
        return raw

    def _approved_submission_assessment(self, submission_id, doc, source_bytes):
        approval = doc.get("approval")
        status = doc.get("status")
        if status != "approved" or not isinstance(approval, dict):
            raise IdentityError("승인되지 않았거나 철회된 게임 제출물입니다.", 409,
                                "SUBMISSION_APPROVAL_REQUIRED")
        package_hash = str(doc.get("package_hash") or "")
        content_hash = str(doc.get("content_hash") or "")
        if (approval.get("submission_id") != submission_id
                or approval.get("package_hash") != package_hash
                or approval.get("content_hash") != content_hash
                or approval.get("source_module_id") != doc.get("source_module_id")
                or approval.get("version") != doc.get("version")
                or approval.get("entry_file") != doc.get("entry_file")
                or approval.get("archive_generation") != doc.get("archive_generation")
                or not approval.get("reviewer_uid") or not approval.get("approved_at")):
            raise IdentityError("제출 승인 기록과 패키지 정보가 일치하지 않습니다.", 409,
                                "SUBMISSION_APPROVAL_INVALID")
        data = self._inspect_submission_bytes(source_bytes)
        if (data["source_bytes"] != source_bytes
                or data["package_hash"] != package_hash
                or data["content_hash"] != content_hash
                or data["source_module_id"] != doc.get("source_module_id")
                or data["version"] != doc.get("version")
                or data["entry_file"] != doc.get("entry_file")):
            raise IdentityError("승인된 제출 패키지와 실제 파일이 다릅니다.", 409,
                                "SUBMISSION_PACKAGE_TAMPERED")
        return {
            "inspection": data["inspection"],
            "content_hash": data["content_hash"],
            "source_type": "approved_submission",
            "catalog_id": None,
            "signature_status": data["signature_status"],
            "signature_key_id": data["signature_key_id"],
        }

    @staticmethod
    def _kind_int(value):
        return value if type(value) is int else 0

    @staticmethod
    def _market_cert_key():
        """승인 증명서 key, or None when the operator has not configured one (plan P6)."""
        try:
            return market_certificate.signing_key()
        except RuntimeError as exc:
            raise IdentityError("마켓 승인 증명서 서명 키 설정이 올바르지 않습니다.", 503,
                                "MARKET_CERT_KEY_MISCONFIGURED") from exc

    def _publish_approved_game_share(self, owner_id, submission_id, sub_doc, source_bytes,
                                    assessment, *, payload=None):
        if not self.bucket and not hasattr(self, "blobs"):
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        package_hash = sub_doc["package_hash"]
        source_module_id = sub_doc["source_module_id"]
        version = sub_doc["version"]
        entry_file = sub_doc.get("entry_file") or "index.html"
        files, files_truncated, entry_preview, preview_truncated = self._share_file_index(
            source_bytes, entry_file)
        payload = payload or {}
        description = _share_text(
            payload.get("description") or sub_doc.get("description"), 1000, "")
        subject = _share_text(
            payload.get("subject") or sub_doc.get("subject"), 100, "")
        grade_band = _share_text(
            payload.get("grade_band") or sub_doc.get("grade_band"), 40, "")
        raw_tags = payload.get("tags") if "tags" in payload else sub_doc.get("tags")
        tag_fields = [_share_text(tag, 30, "") for tag in (raw_tags or []) if isinstance(tag, str)][:10]
        title = sub_doc.get("title") or source_module_id
        category = sub_doc.get("category") or "학습 게임"

        manifest_summary = sub_doc.get("manifest") or {
            "schema_version": "1.0",
            "name": title,
            "version": version,
            "category": category,
            "description": description,
            "runtime_type": "static",
            "entry_file": entry_file,
            "persists_data": False,
            "allowed_roles": ["teacher", "student"],
        }
        verification = {
            "zip_inspection": "passed",
            "manifest_identity": "matched",
            "entry_file": "present",
            "sha256": "pinned",
            "content_hash": assessment["content_hash"],
            "source": assessment["source_type"],
            "catalog_id": assessment.get("catalog_id"),
            "signature": assessment.get("signature_status"),
            "signature_key_id": assessment.get("signature_key_id"),
        }
        share_id = _shared_game_id(owner_id, source_module_id, package_hash)
        archive_ref = f"game-shares/{share_id}/{package_hash}/"
        archive_path = archive_ref + "package.zip"
        approval_certificate = market_certificate.issue(
            share_id=share_id, game_id=source_module_id, version=version,
            package_sha256=package_hash,
            approved_at=(sub_doc.get("approval") or {}).get("approved_at"),
            key=self._market_cert_key())

        if self.bucket is not None:
            archive_blob = self.bucket.blob(archive_path)
            if not archive_blob.exists():
                try:
                    archive_blob.upload_from_string(
                        source_bytes, content_type="application/zip", if_generation_match=0)
                except Exception:
                    pass
            legacy_blob = self.bucket.blob(archive_ref + "__package.zip")
            if not legacy_blob.exists():
                try:
                    legacy_blob.upload_from_string(
                        source_bytes, content_type="application/zip", if_generation_match=0)
                except Exception:
                    pass
        elif hasattr(self, "blobs"):
            self.blobs[archive_path] = source_bytes
            self.blobs[archive_ref + "__package.zip"] = source_bytes

        now_iso = datetime.now(timezone.utc).isoformat()
        share_doc = {
            "id": share_id,
            "owner_id": owner_id,
            "source_module_id": source_module_id,
            "status": "published",
            "title": title,
            "description": description,
            "category": category,
            "version": version,
            "runtime_type": "static",
            "entry_file": entry_file,
            "package_hash": package_hash,
            "package_bytes": len(source_bytes),
            "unpacked_bytes": int(sub_doc.get("unpacked_bytes") or len(source_bytes)),
            "file_count": int(sub_doc.get("file_count") or len(files)),
            "files": files[:SHARED_GAME_MAX_PREVIEW_FILES],
            "files_truncated": files_truncated,
            "entry_preview": entry_preview,
            "entry_preview_truncated": preview_truncated,
            "manifest": manifest_summary,
            "verification": verification,
            "local_compat": local_compat.check(source_bytes),
            "approval_certificate": approval_certificate,
            "content_hash": assessment["content_hash"],
            "source_type": assessment["source_type"],
            "catalog_id": assessment.get("catalog_id"),
            "source_submission_id": submission_id,
            "submission_package_hash": package_hash,
            "submission_content_hash": assessment["content_hash"],
            "signature_status": assessment.get("signature_status"),
            "signature_key_id": assessment.get("signature_key_id"),
            "storage_layout": "share-archive-v1",
            "storage_prefix": archive_ref,
            "archive_object": archive_path,
            "rights_confirmed": True,
            "privacy_reviewed": True,
            "rights_confirmed_at": sub_doc.get("rights_confirmed_at") or now_iso,
            "privacy_reviewed_at": sub_doc.get("privacy_confirmed_at") or now_iso,
            "terms_version": SHARED_GAME_TERMS_VERSION,
            "created_at": now_iso,
            "published_at": now_iso,
            "updated_at": now_iso,
            "withdrawn_at": None,
            "subject": subject,
            "grade_band": grade_band,
            "tags": tag_fields,
            "search_blob": search_blob_from_fields(
                title, description, subject, grade_band, "", tag_fields, category),
        }
        self.db.collection("gameShares").document(share_id).set(share_doc)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": owner_id, "action": "game_share_publish",
            "target_type": "game_share", "target_id": share_id,
            "details": {"source_submission_id": submission_id, "package_hash": package_hash},
            "created_at": now_iso,
        })
        return share_doc

    def approve_submission(self, actor, submission_id):
        reviewer_uid = self._reviewer_uid(actor)
        snap, doc = self._load_submission(submission_id)
        if self._is_self_review(actor, doc):
            raise IdentityError("본인이 제출한 게임은 승인할 수 없습니다.", 403,
                                "SUBMISSION_SELF_REVIEW_DENIED")
        if doc.get("status") != "pending_review":
            raise IdentityError("검토 대기 중인 제출물만 승인할 수 있습니다.", 409,
                                "SUBMISSION_NOT_PENDING")
        raw = self._read_submission_archive(snap.id, doc)
        self._market_cert_key()  # fail before approval, not after, on a bad key setting
        assessment = self._approved_submission_assessment(
            snap.id, {**doc, "status": "approved",
                      "approval": {"submission_id": snap.id,
                                   "package_hash": doc.get("package_hash"),
                                   "content_hash": doc.get("content_hash"),
                                   "source_module_id": doc.get("source_module_id"),
                                   "version": doc.get("version"),
                                   "entry_file": doc.get("entry_file"),
                                   "archive_generation": doc.get("archive_generation"),
                                   "reviewer_uid": reviewer_uid,
                                   "approved_at": "pending"}}, raw)
        # Re-scan the verified archive with current definitions plus GuardDog and
        # retire.js; a blocked or unscannable package is never approved.
        review_report = self._scan_game_bytes(actor, raw, stage="review",
                                              target_type="game_submission", target_id=snap.id,
                                              blocked_status=409, audit_clean=False)
        now_iso = datetime.now(timezone.utc).isoformat()
        approval = {
            "submission_id": snap.id,
            "reviewer_uid": reviewer_uid,
            "approved_at": now_iso,
            "package_hash": doc.get("package_hash"),
            "content_hash": doc.get("content_hash"),
            "source_module_id": doc.get("source_module_id"),
            "version": doc.get("version"),
            "entry_file": doc.get("entry_file"),
            "archive_generation": doc.get("archive_generation"),
        }
        # The shared artifact is written before the approval is recorded: a failed
        # write leaves the submission pending, a failed approval leaves harmless
        # immutable objects that the next attempt reuses.
        product_id = doc.get("product_id") or _product_id(doc.get("owner_id"), doc.get("source_module_id"))
        version_id = doc.get("version_id") or _version_doc_id(product_id, doc.get("version"))
        self._enforce_artifact_quota(doc.get("owner_id"), self._kind_int(doc.get("package_bytes")))
        artifact_prefix, artifact_files = self._write_game_artifact(
            product_id, doc.get("version"), doc.get("content_hash"), raw, doc.get("entry_file"))
        runtime_fields = self._manifest_runtime_fields(assessment["inspection"].get("manifest"))
        version_ref = self.db.collection(GAME_VERSIONS).document(version_id)
        product_ref = self.db.collection(GAME_PRODUCTS).document(product_id)
        from google.cloud.firestore import transactional

        @transactional
        def _mark_approved(transaction):
            current_snap = snap.reference.get(transaction=transaction)
            current = current_snap.to_dict() if current_snap.exists else None
            if not current or current.get("status") != "pending_review":
                raise IdentityError("검토 대기 중인 제출물만 승인할 수 있습니다.", 409,
                                    "SUBMISSION_NOT_PENDING")
            if self._is_self_review(actor, current):
                raise IdentityError("본인이 제출한 게임은 승인할 수 없습니다.", 403,
                                    "SUBMISSION_SELF_REVIEW_DENIED")
            for key in ("package_hash", "content_hash", "source_module_id", "version",
                        "entry_file", "archive_generation"):
                if current.get(key) != doc.get(key):
                    raise IdentityError("검토 중 제출 패키지 정보가 바뀌었습니다.", 409,
                                        "SUBMISSION_PACKAGE_TAMPERED")
            version_snap = version_ref.get(transaction=transaction)
            version_current = version_snap.to_dict() if version_snap.exists else None
            product_snap = product_ref.get(transaction=transaction)
            product_current = product_snap.to_dict() if product_snap.exists else None
            if version_current and version_current.get("submission_id") != snap.id:
                raise IdentityError("같은 버전의 다른 제출물이 있습니다.", 409, "GAME_VERSION_EXISTS")
            merged_scan = {**(current.get("scan_report") or {}), "review": review_report}
            transaction.update(snap.reference, {
                "status": "approved", "reviewer_uid": reviewer_uid,
                "reviewed_at": now_iso, "rejection_reason": None,
                "approval": approval, "updated_at": now_iso,
                "scan_report": merged_scan,
                "product_id": product_id, "version_id": version_id,
            })
            version_changes = {
                "status": "approved", "approval": approval, "artifact_prefix": artifact_prefix,
                "artifact_files": artifact_files, "scan_report": merged_scan,
                "updated_at": now_iso,
            }
            if version_current:
                transaction.update(version_ref, version_changes)
            else:
                # Submitted before products existed: create its records now.
                transaction.set(version_ref, {
                    **self._new_version_doc(product_id, snap.id, current, runtime_fields, now_iso),
                    **version_changes})
            latest = {"latest_version": doc.get("version"), "latest_version_id": version_id,
                      "updated_at": now_iso}
            if product_current:
                transaction.update(product_ref, latest)
            else:
                transaction.set(product_ref, {
                    **self._new_product_doc(doc.get("owner_id"), doc.get("source_module_id"), product_id,
                                            current.get("title"), current.get("category"), now_iso),
                    **latest})

        _mark_approved(self.db.transaction())
        _clear_pointer_cache()
        self._record_game_scan(actor["id"], "game_submission", snap.id, review_report)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor["id"], "action": "game_submission_approve",
            "target_type": "game_submission", "target_id": snap.id,
            "details": {"package_hash": doc.get("package_hash"),
                        "content_hash": doc.get("content_hash")},
            "created_at": now_iso,
        })
        updated = {**doc, "status": "approved", "reviewer_uid": reviewer_uid,
                   "reviewed_at": now_iso, "approval": approval, "updated_at": now_iso,
                   "rejection_reason": None,
                   "scan_report": {**(doc.get("scan_report") or {}), "review": review_report}}
        if doc.get("visibility") == "public" and doc.get("rights_confirmed") is True:
            share_record = self._publish_approved_game_share(
                doc["owner_id"], snap.id, updated, raw, assessment
            )
            updated.update({
                "marketplace_shared": True,
                "marketplace_published_at": share_record.get("published_at"),
                "marketplace_share_id": share_record.get("id"),
            })
            snap.reference.update({
                "marketplace_shared": True,
                "marketplace_published_at": share_record.get("published_at"),
                "marketplace_share_id": share_record.get("id"),
            })
        return self._submission_view(actor, snap.id, updated, reviewer_view=True, detail=True)

    def reject_submission(self, actor, submission_id, payload):
        reviewer_uid = self._reviewer_uid(actor)
        snap, doc = self._load_submission(submission_id)
        if self._is_self_review(actor, doc):
            raise IdentityError("본인이 제출한 게임은 검토할 수 없습니다.", 403,
                                "SUBMISSION_SELF_REVIEW_DENIED")
        if doc.get("status") != "pending_review":
            raise IdentityError("검토 대기 중인 제출물만 거절할 수 있습니다.", 409,
                                "SUBMISSION_NOT_PENDING")
        reason = _share_text(payload.get("reason") if isinstance(payload, dict) else "",
                             SUBMISSION_MAX_REASON_CHARS, "")
        if not reason:
            raise IdentityError("거절 사유를 입력해 주세요.", 400, "SUBMISSION_REASON_REQUIRED")
        now_iso = datetime.now(timezone.utc).isoformat()
        from google.cloud.firestore import transactional

        @transactional
        def _mark_rejected(transaction):
            current_snap = snap.reference.get(transaction=transaction)
            current = current_snap.to_dict() if current_snap.exists else None
            if not current or current.get("status") != "pending_review":
                raise IdentityError("검토 대기 중인 제출물만 거절할 수 있습니다.", 409,
                                    "SUBMISSION_NOT_PENDING")
            if self._is_self_review(actor, current):
                raise IdentityError("본인이 제출한 게임은 검토할 수 없습니다.", 403,
                                    "SUBMISSION_SELF_REVIEW_DENIED")
            version_ref = self.db.collection(GAME_VERSIONS).document(
                current.get("version_id") or _version_doc_id(
                    current.get("product_id") or _product_id(current.get("owner_id"),
                                                             current.get("source_module_id")),
                    current.get("version")))
            version_snap = version_ref.get(transaction=transaction)
            transaction.update(snap.reference, {
                "status": "rejected", "reviewer_uid": reviewer_uid,
                "reviewed_at": now_iso, "rejection_reason": reason,
                "approval": None, "updated_at": now_iso,
            })
            if version_snap.exists and (version_snap.to_dict() or {}).get("submission_id") == snap.id:
                transaction.update(version_ref, {"status": "rejected", "approval": None,
                                                 "updated_at": now_iso})

        _mark_rejected(self.db.transaction())
        _clear_pointer_cache()
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor["id"], "action": "game_submission_reject",
            "target_type": "game_submission", "target_id": snap.id,
            "details": {"reason": reason}, "created_at": now_iso,
        })
        updated = {**doc, "status": "rejected", "reviewer_uid": reviewer_uid,
                   "reviewed_at": now_iso, "rejection_reason": reason,
                   "approval": None, "updated_at": now_iso}
        return self._submission_view(actor, snap.id, updated, reviewer_view=True, detail=True)

    def revoke_submission(self, actor, submission_id, payload):
        reviewer_uid = self._reviewer_uid(actor)
        snap, doc = self._load_submission(submission_id)
        if self._is_self_review(actor, doc):
            raise IdentityError("본인이 제출한 게임의 승인을 직접 철회할 수 없습니다.", 403,
                                "SUBMISSION_SELF_REVIEW_DENIED")
        if doc.get("status") != "approved":
            raise IdentityError("승인된 제출물만 승인 철회할 수 있습니다.", 409,
                                "SUBMISSION_NOT_APPROVED")
        reason = _share_text(payload.get("reason") if isinstance(payload, dict) else "",
                             SUBMISSION_MAX_REASON_CHARS, "")
        if not reason:
            raise IdentityError("승인 철회 사유를 입력해 주세요.", 400, "SUBMISSION_REASON_REQUIRED")
        now_iso = datetime.now(timezone.utc).isoformat()
        from google.cloud.firestore import transactional

        @transactional
        def _mark_revoked(transaction):
            current_snap = snap.reference.get(transaction=transaction)
            current = current_snap.to_dict() if current_snap.exists else None
            if not current or current.get("status") != "approved":
                raise IdentityError("승인된 제출물만 승인 철회할 수 있습니다.", 409,
                                    "SUBMISSION_NOT_APPROVED")
            if self._is_self_review(actor, current):
                raise IdentityError("본인이 제출한 게임의 승인을 직접 철회할 수 없습니다.", 403,
                                    "SUBMISSION_SELF_REVIEW_DENIED")
            source_updates = {
                "status": "revoked", "revoked_at": now_iso, "revoke_reason": reason,
                "reviewer_uid": reviewer_uid, "marketplace_shared": False,
                "updated_at": now_iso,
            }
            if current.get("marketplace_shared") is True:
                source_updates["withdrawn_at"] = now_iso
            product_id = current.get("product_id") or _product_id(
                current.get("owner_id"), current.get("source_module_id"))
            version_id = current.get("version_id") or _version_doc_id(product_id, current.get("version"))
            version_ref = self.db.collection(GAME_VERSIONS).document(version_id)
            product_ref = self.db.collection(GAME_PRODUCTS).document(product_id)
            version_snap = version_ref.get(transaction=transaction)
            product_snap = product_ref.get(transaction=transaction)
            product = product_snap.to_dict() if product_snap.exists else None
            is_version = (version_snap.exists
                          and (version_snap.to_dict() or {}).get("submission_id") == snap.id)
            fallback = None
            if is_version and product and product.get("latest_version_id") == version_id:
                # Newest of the remaining approved versions becomes the latest.
                remaining = [
                    (row.to_dict() or {}) for row in
                    self.db.collection(GAME_VERSIONS).where("product_id", "==", product_id)
                    .where("status", "==", "approved").stream(transaction=transaction)
                    if row.id != version_id]
                remaining.sort(key=lambda row: str((row.get("approval") or {}).get("approved_at") or ""),
                               reverse=True)
                fallback = remaining[0] if remaining else None
            transaction.update(snap.reference, {
                **source_updates,
            })
            if is_version:
                transaction.update(version_ref, {"status": "revoked", "revoked_at": now_iso,
                                                 "revoke_reason": reason, "updated_at": now_iso})
                if product and product.get("latest_version_id") == version_id:
                    transaction.update(product_ref, {
                        "latest_version": fallback.get("version") if fallback else None,
                        "latest_version_id": fallback.get("id") if fallback else None,
                        "updated_at": now_iso})

        _mark_revoked(self.db.transaction())
        _clear_pointer_cache()
        revoked_shares = 0
        for share in (self.db.collection("gameShares")
                      .where("source_submission_id", "==", snap.id).stream()):
            share_doc = share.to_dict() or {}
            if share_doc.get("status") != "withdrawn":
                share.reference.update({
                    "status": "withdrawn", "withdrawn_at": now_iso,
                    "withdrawn_reason": "submission_approval_revoked",
                    "updated_at": now_iso,
                })
                drop_quietly(getattr(self, "cover_drop", None), "game", share.id)  # MKCOVER
                revoked_shares += 1
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor["id"], "action": "game_submission_revoke",
            "target_type": "game_submission", "target_id": snap.id,
            "details": {"reason": reason, "revoked_shares": revoked_shares},
            "created_at": now_iso,
        })
        updated = {**doc, "status": "revoked", "revoked_at": now_iso,
                   "revoke_reason": reason, "reviewer_uid": reviewer_uid,
                   "marketplace_shared": False,
                   "withdrawn_at": now_iso if doc.get("marketplace_shared") is True else doc.get("withdrawn_at"),
                   "updated_at": now_iso}
        return self._submission_view(actor, snap.id, updated, reviewer_view=True, detail=True)
