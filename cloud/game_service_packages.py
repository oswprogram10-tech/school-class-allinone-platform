"""Module catalog, package inspection and shared product artifact section of the game service,
split out as a mixin.

``GameService`` in ``cloud/game_service.py`` inherits ``GamePackagesMixin``.
Rule: this module never imports ``cloud.game_service`` (that module imports this one).
"""
import hashlib
import hmac

from .identity import IdentityError
from .game_package import (
    inspect_package as _inspect_game_package,
    inspect_package_signature as _inspect_package_signature,
    package_content_hash as _package_content_hash,
    package_content_hash_from_files as _package_content_hash_from_files,
)

from .game_service_shared import (APPROVED_CATALOG, DEFAULT_GAME_STORAGE_QUOTA_BYTES,
                                  GAME_STORAGE_QUOTA_ENV, PROHIBITED_EXTENSIONS,
                                  WINDOWS_DEVICE_NAMES, _CONTENT_HASH_RE, _extract_package_files,
                                  _sdk_content_scoring, _sdk_major_value, _sdk_permission_list,
                                  _share_endpoints, _share_permissions, _share_transports,
                                  _version_doc_id)


class GamePackagesMixin:
    """Catalog, package inspection and product artifact methods of ``GameService``."""

    # --------------------------------------------------------------------------
    # Module Catalog, Inspection, Installation & Rollback
    # --------------------------------------------------------------------------
    def get_catalog(self):
        catalog = []
        for item in APPROVED_CATALOG:
            catalog.append({
                "id": item["id"],
                "name": item["name"],
                "version": item["version"],
                "author": item["author"],
                "category": item["category"],
                "description": item["description"],
                "runtime_type": item["runtime_type"],
                "signature_status": item["signature_status"],
                "can_install": item["can_install"],
                "unavailable_reason": item.get("unavailable_reason"),
                "requires_operator_approval": item["requires_operator_approval"],
                "persists_data": item["persists_data"],
                "transports": item["transports"],
                "endpoints": item["endpoints"],
            })
        return catalog

    def inspect_package(self, payload_or_bytes):
        return _inspect_game_package(
            payload_or_bytes,
            approved_catalog=APPROVED_CATALOG,
            prohibited_extensions=PROHIBITED_EXTENSIONS,
            windows_device_names=WINDOWS_DEVICE_NAMES,
        )

    def _approved_catalog_by_hash(self):
        result = {}
        for item in APPROVED_CATALOG:
            try:
                digest = _package_content_hash_from_files(item.get("package_files") or {})
            except IdentityError:
                continue
            result.setdefault(digest, item)
        return result

    def _assess_package_source(self, source_bytes, *, catalog_id=None):
        """Apply the current server-side source policy to an inspected archive.

        Allowed sources are exactly: byte-for-byte stable content matching a
        server-managed approved catalog entry, or a package carrying a valid
        signature from the configured trusted key set. Client claims such as
        ``approved``, ``signature_status``, or a bare catalog ID are never used.
        """
        inspection = self.inspect_package(source_bytes)
        if not inspection.get("valid"):
            reason = inspection["reasons"][0] if inspection.get("reasons") else "패키지 검사 실패"
            raise IdentityError(reason, 400, "PACKAGE_INSPECTION_FAILED")
        raw_source = inspection.get("_source_bytes")
        content_hash = _package_content_hash(raw_source)
        signature = _inspect_package_signature(raw_source, trusted_keys=self.trusted_keys)
        if signature["status"] == "invalid":
            raise IdentityError(
                "패키지 서명이 유효하지 않습니다: " + str(signature.get("reason") or "검증 실패"),
                400, "PACKAGE_SIGNATURE_INVALID")
        if signature["status"] == "unavailable":
            raise IdentityError("서명 검증 도구를 사용할 수 없어 패키지를 신뢰할 수 없습니다.",
                                503, "SIGNATURE_VERIFICATION_UNAVAILABLE")
        approved = self._approved_catalog_by_hash().get(content_hash)
        catalog_installable = bool(
            approved is not None
            and approved.get("can_install") is True
            and approved.get("requires_operator_approval") is not True
        )
        if approved is not None and catalog_id is not None:
            if approved.get("id") != catalog_id or not catalog_installable:
                raise IdentityError("카탈로그 항목과 패키지 내용이 일치하지 않거나 추가 승인이 필요합니다.",
                                    403, "PACKAGE_SOURCE_NOT_APPROVED")
            source_type = "approved_catalog"
        elif catalog_installable:
            source_type = "approved_catalog"
        elif signature["status"] == "verified":
            approved = None
            source_type = "trusted_signature"
        else:
            raise IdentityError(
                "승인 카탈로그의 실제 내용과 일치하지 않고 신뢰된 서명도 없는 패키지입니다.",
                403, "PACKAGE_SOURCE_NOT_APPROVED")
        return {
            "inspection": inspection,
            "content_hash": content_hash,
            "source_type": source_type,
            "catalog_id": approved.get("id") if approved else None,
            "signature_status": signature["status"],
            "signature_key_id": signature.get("key_id") if signature["status"] == "verified" else None,
        }

    def _stage_package_bytes(self, module_id, version, package_hash, source_bytes, entry_file):
        """Stage an already inspected archive under an immutable local prefix."""
        if not self.bucket or not source_bytes:
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        version_prefix = f"game-modules/{module_id}/versions/{version}/{package_hash}/"
        staged_names = []
        try:
            for norm_path, file_bytes, content_type in _extract_package_files(source_bytes, entry_file):
                self.bucket.blob(version_prefix + norm_path).upload_from_string(
                    file_bytes, content_type=content_type
                )
                staged_names.append(norm_path)
            self.bucket.blob(version_prefix + "__package.zip").upload_from_string(
                source_bytes, content_type="application/zip"
            )
            for name in staged_names:
                if not self.bucket.blob(version_prefix + name).exists():
                    raise IdentityError("모듈 파일 스토리지 스테이징 검증에 실패했습니다.", 500, "STORAGE_STAGING_FAILED")
        except IdentityError:
            raise
        except Exception as exc:
            # Partially uploaded immutable blobs are unreachable until the Firestore pointer
            # switches; keep them for safe retry/cleanup instead of touching live content.
            raise IdentityError("모듈 파일 스테이징에 실패했습니다. 기존 버전은 유지됩니다.", 503, "STORAGE_STAGING_FAILED") from exc
        return version_prefix

    # --------------------------------------------------------------------------
    # Shared product artifacts (one immutable copy per approved version)
    # --------------------------------------------------------------------------
    def _write_game_artifact(self, product_id, version, content_hash, source_bytes, entry_file):
        """Write the approved version's files once; returns ``(prefix, file_count)``.

        Objects are created with ``if_generation_match=0``. A retry finds the same
        bytes already there and passes; different bytes under the same path fail.
        """
        if not self.bucket:
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        if not isinstance(content_hash, str) or not _CONTENT_HASH_RE.fullmatch(content_hash):
            raise IdentityError("제출물의 내용 식별자를 확인할 수 없습니다.", 409, "SUBMISSION_PACKAGE_TAMPERED")
        prefix = f"game-artifacts/{product_id}/{version}/{content_hash}/"
        files = _extract_package_files(source_bytes, entry_file)
        for path, data, content_type in files:
            blob = self.bucket.blob(prefix + path)
            try:
                blob.upload_from_string(data, content_type=content_type, if_generation_match=0)
                continue
            except Exception:
                pass
            try:
                same = blob.exists() and hmac.compare_digest(
                    hashlib.sha256(blob.download_as_bytes()).hexdigest(),
                    hashlib.sha256(data).hexdigest())
            except Exception:
                same = False
            if not same:
                raise IdentityError("공유 게임 파일을 저장하지 못했습니다. 잠시 후 다시 시도해 주세요.", 503,
                                    "ARTIFACT_WRITE_FAILED")
        return prefix, len(files)

    def _enforce_artifact_quota(self, owner_id, new_bytes):
        """Shared artifacts count once, against the product owner."""
        limit = self._configured_nonnegative_limit(GAME_STORAGE_QUOTA_ENV, DEFAULT_GAME_STORAGE_QUOTA_BYTES)
        used = self._game_storage_used(owner_id)
        if used + new_bytes > limit:
            raise IdentityError(
                f"게임 저장 한도를 넘습니다 (현재 {used}바이트 / 한도 {limit}바이트). 승인 전에 제출자의 저장 공간을 정리해야 합니다.",
                413, "GAME_STORAGE_QUOTA_EXCEEDED")

    @staticmethod
    def _manifest_runtime_fields(manifest):
        manifest = manifest if isinstance(manifest, dict) else {}
        return {"endpoints": _share_endpoints(manifest),
                "transports": _share_transports(manifest),
                "permissions": _share_permissions(manifest),
                "sdk_major": _sdk_major_value(manifest.get("sdk")),
                "sdk_permissions": _sdk_permission_list(manifest.get("permissions")),
                "sdk_content_scoring": _sdk_content_scoring(
                    manifest.get("contentScoring"), _sdk_permission_list(manifest.get("permissions")))}

    @staticmethod
    def _new_product_doc(owner_id, source_module_id, product_id, title, category, now_iso):
        return {
            "id": product_id, "owner_id": owner_id, "source_module_id": source_module_id,
            "title": title, "category": category,
            "latest_version": None, "latest_version_id": None,
            "status": "active", "created_at": now_iso, "updated_at": now_iso,
        }

    @staticmethod
    def _new_version_doc(product_id, submission_id, sub_doc, runtime_fields, now_iso):
        version = sub_doc["version"]
        return {
            "id": _version_doc_id(product_id, version),
            "product_id": product_id,
            "version": version,
            "owner_id": sub_doc.get("owner_id"),
            "submission_id": submission_id,
            "package_hash": sub_doc.get("package_hash"),
            "content_hash": sub_doc.get("content_hash"),
            "entry_file": sub_doc.get("entry_file"),
            "manifest": sub_doc.get("manifest"),
            **runtime_fields,
            "package_bytes": sub_doc.get("package_bytes"),
            "file_count": sub_doc.get("file_count"),
            "unpacked_bytes": sub_doc.get("unpacked_bytes"),
            "scan_report": sub_doc.get("scan_report") or {},
            "status": "in_review",
            "artifact_prefix": None,
            "artifact_files": 0,
            "approval": None,
            "revoked_at": None,
            "revoke_reason": None,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
