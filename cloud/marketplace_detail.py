"""Detail and download sections of the marketplace service, split out as a mixin.

``MarketplaceService`` in ``cloud/marketplace.py`` inherits ``MarketplaceDetailMixin``.
Rule: this module never imports ``cloud.marketplace`` (that module imports this one).
"""
import hashlib
import io
import json
import re
import zipfile

from .identity import IdentityError
from .marketplace_shared import READY_SOURCES, _iso_text, shared_game_storage_prefix


class MarketplaceDetailMixin:
    """Detail and download methods of ``MarketplaceService``."""

    # ------------------------------------------------------------------ detail
    def item(self, actor, kind, share_id):
        detail = self._item(actor, kind, share_id)
        if isinstance(detail, dict):
            detail.setdefault("type", kind)
            self._with_covers([detail])
        return detail

    def _item(self, actor, kind, share_id):
        teacher_id = self._teacher(actor)
        if kind == "class_material":
            if self.class_materials is not None:
                return self.class_materials.item(actor, share_id)
            raise IdentityError("수업 자료 서비스를 불러올 수 없습니다.", 503, "SERVICE_UNAVAILABLE")
        if kind == "game_content":
            # Public fields only. The body is taken inside the game (GAME-S2), never here.
            share_id = str(share_id or "")
            snap = (self.learning.db.collection("gameContentShares").document(share_id).get()
                    if re.fullmatch(r"[0-9a-f]{64}", share_id) else None)
            share = snap.to_dict() if snap is not None and snap.exists else None
            if not share or share.get("status") != "published":
                raise IdentityError("나눔 중인 게임 자료를 찾을 수 없습니다.", 404, "GAME_CONTENT_SHARE_NOT_FOUND")
            detail = self._game_content_row(teacher_id, share_id, share)
            detail.update({"author_name": share.get("author_name", ""),
                           "game_version": share.get("game_version", ""),
                           "content_sha256": share.get("content_sha256", ""),
                           "import_count": share.get("import_count") if type(share.get("import_count")) is int else 0,
                           "can_download": False,
                           "import_guide": "이 자료는 게임 안에서 가져옵니다. 마켓에서 이 게임을 수업에 추가한 뒤, 게임의 교사 화면 '나눔' 탭에서 이 제목을 찾아 가져오세요."})
            return detail
        if kind == "problem":
            share = self._problem_share_doc(str(share_id or ""))
            if not share:
                raise IdentityError("공유 중인 문제를 찾을 수 없습니다.", 404, "SHARED_PROBLEM_NOT_FOUND")
            payment = self._payment_info(actor, kind, share_id, share)
            if not payment["can_access"]:
                return {"id": share_id, "type": "problem", "title": share.get("title", ""),
                        "description": share.get("description", ""), "subject": share.get("subject", ""),
                        "unit": share.get("unit", ""), "grade_band": share.get("grade_band", ""),
                        "tags": share.get("tags", []), "problem_count": share.get("problem_count", 1),
                        "version": share.get("version", ""), "published_at": _iso_text(share.get("published_at")),
                        "is_owner": share.get("owner_id") == teacher_id,
                        "content_sha256": share.get("content_sha256", ""),
                        "fit": self._fit(share, "problem"), **payment}
            detail = self.learning.get_problem_share(actor, share_id)
            detail["type"] = "problem"
            detail["runtime"] = None
            detail["ready_to_run"] = None
            detail["fit"] = self._fit(share or {}, "problem")
            detail.update(payment)
            return detail
        if kind == "game":
            builtin_id = self._builtin_game_id(share_id)
            if builtin_id:
                detail = self._builtin_row(builtin_id, self.games.builtin_library_ids(actor))
                detail["package"] = None
                detail["problem_count"] = None
                return detail
            share = self._game_share_doc(actor, str(share_id or ""))
            if share:
                payment = self._payment_info(actor, kind, share_id, share)
                if not payment["can_access"]:
                    return {"id": share_id, "type": "game", "runtime": "static",
                            "title": share.get("title", ""), "description": share.get("description", ""),
                            "subject": share.get("subject", ""), "grade_band": share.get("grade_band", ""),
                            "category": share.get("category", ""), "tags": share.get("tags", []),
                            "version": share.get("version", ""), "published_at": _iso_text(share.get("published_at")),
                            "is_owner": share.get("owner_id") == teacher_id, "is_published": True,
                            "can_download": False, "can_run": False, **payment}
                detail = self.games.get_game_share(actor, share_id)
                detail["type"] = "game"
                detail["subject"] = share.get("subject", "")
                detail["grade_band"] = share.get("grade_band", "")
                detail["runtime"] = "static"
                detail["ready_to_run"] = share.get("source_type") in READY_SOURCES
                detail["is_published"] = True
                detail["can_download"] = True
                detail["can_run"] = detail["ready_to_run"]
                detail["not_ready_reason"] = None
                detail["fit"] = self._fit(share, "game")
                detail.update(payment)
                return detail
            service = self._server_game_service()
            if service is not None:
                record = service.marketplace_share_record(actor, share_id)
                doc, metadata = record["submission"], record["share"]
                payment = self._payment_info(actor, kind, share_id,
                                             {"marketplace_share": metadata,
                                              "owner_id": doc.get("owner_id")}, doc.get("owner_id"))
                if not payment["can_access"]:
                    return {"id": share_id, "type": "game", "runtime": "server",
                            "title": doc.get("title", ""), "description": metadata.get("description", ""),
                            "subject": metadata.get("subject", ""), "grade_band": metadata.get("grade_band", ""),
                            "category": doc.get("category", "서버형 게임"), "tags": metadata.get("tags", []),
                            "version": doc.get("version", ""),
                            "published_at": metadata.get("published_at"),
                            "is_owner": doc.get("owner_id") == teacher_id, "is_published": True,
                            "can_download": False, "can_run": False, **payment}
                raw = service.read_marketplace_archive(share_id, doc)
                from .server_game_package import inspect_server_package
                inspected = inspect_server_package(raw)
                with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                    files = [{"path": info.filename, "size": info.file_size}
                             for info in archive.infolist() if not info.is_dir()]
                server_share = {
                    "id": share_id, "type": "game", "runtime": "server",
                    "title": doc.get("title", ""), "description": metadata.get("description", ""),
                    "subject": metadata.get("subject", ""), "grade_band": metadata.get("grade_band", ""),
                    "category": doc.get("category", "서버형 게임"),
                    "tags": metadata.get("tags", []), "version": doc.get("version", ""),
                    "published_at": metadata.get("published_at"), "package_bytes": len(raw),
                    "file_count": len(files), "package_hash": doc.get("package_hash"),
                    "content_sha256": doc.get("content_hash"), "source_type": "approved_server_submission",
                    "ready_to_run": False, "is_owner": doc.get("owner_id") == self._teacher(actor),
                    "is_published": True, "can_download": True, "can_run": False,
                    "not_ready_reason": "게임 관제실에서 수업에 추가한 뒤 실행 가능",
                    "problem_count": None,
                    "package": {"manifest": inspected.get("manifest", {}), "files": files,
                                "files_truncated": False, "verification": {"sha256": "pinned",
                                "zip_inspection": "passed", "source": "approved_server_submission"},
                                "terms_version": metadata.get("terms_version")},
                }
                server_share["fit"] = self._fit({**doc, **metadata,
                                                 "source_type": "approved_server_submission"}, "game")
                server_share.update(payment)
                return server_share
            raise IdentityError("공유 중인 게임을 찾을 수 없습니다.", 404, "SHARED_GAME_NOT_FOUND")
        raise IdentityError("자료 유형을 확인해 주세요.", 400, "INVALID_REQUEST")

    # ---------------------------------------------------------------- download
    def _zip_bytes(self, rows, manifest_text, read_attachment):
        """Safe ZIP: fixed members, forward-slash names, no escapes, size caps."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("manifest.json", manifest_text)
            for name, data in rows:
                safe = str(name).replace("\\", "/").lstrip("/")
                safe = "/".join(part for part in safe.split("/") if part not in {"", ".", ".."})
                if not safe or safe.startswith("/") or ":" in safe:
                    raise IdentityError("첨부 파일 이름이 올바르지 않습니다.", 400, "INVALID_REQUEST")
                archive.writestr(safe, data)
        return buffer.getvalue()

    def _problem_package_bytes(self, actor, share_id, share, package):
        manifest = package.get("manifest") or {}
        manifest_text = json.dumps(manifest, ensure_ascii=False, sort_keys=True)
        package_json = json.dumps(package, ensure_ascii=False, sort_keys=True)
        attachments = []
        for item in (package.get("problems") or [package]):
            for row in (item.get("problem", {}).get("attachments") or []):
                attachments.append(row)
        if not attachments:
            return (package_json + "\n").encode("utf-8"), "application/json", "json"
        expected = {row.get("sha256") for row in attachments if isinstance(row, dict)}
        files, seen = [], set()
        for group in (share.get("attachment_source_refs") or []):
            for ref in (group.get("attachments") or []):
                meta, content = self.learning._read_problem_attachment(
                    ref.get("owner_id"), ref.get("problem_id"), ref.get("id"))
                if meta["sha256"] not in expected:
                    continue
                if meta["sha256"] in seen:
                    continue
                digest = hashlib.sha256(content).hexdigest()
                if digest != meta["sha256"]:
                    raise IdentityError("첨부 무결성 검증에 실패했습니다. 자료를 다시 게시해 주세요.",
                                        409, "ATTACHMENT_HASH_MISMATCH")
                seen.add(meta["sha256"])
                files.append((meta["name"], content))
        if not files:
            raise IdentityError("첨부 원본을 찾을 수 없습니다. 자료를 다시 게시해 주세요.",
                                404, "ATTACHMENT_UNAVAILABLE")
        if len(seen) != len(expected):
            raise IdentityError("첨부 목록과 원본이 일치하지 않습니다. 자료를 다시 게시해 주세요.",
                                409, "ATTACHMENT_HASH_MISMATCH")
        zip_bytes = self._zip_bytes([("package.json", package_json.encode("utf-8"))] + files,
                                    manifest_text, None)
        return zip_bytes, "application/zip", "zip"

    def download(self, actor, kind, share_id, expected_version=""):
        result = self._download(actor, kind, share_id, expected_version)
        if kind in {"problem", "game"}:  # class materials record inside their own service
            self._record_usage(self._teacher(actor), kind, str(share_id or ""), "download")
        return result

    def _download(self, actor, kind, share_id, expected_version=""):
        teacher_id = self._teacher(actor)
        share_id = str(share_id or "")
        expected_version = str(expected_version or "")
        if kind == "class_material":
            if self.class_materials is not None:
                return self.class_materials.download(actor, share_id, expected_version=expected_version)
            raise IdentityError("수업 자료 서비스를 불러올 수 없습니다.", 503, "SERVICE_UNAVAILABLE")
        if kind == "game_content":
            raise IdentityError("게임 자료는 파일로 내려받지 않습니다. 이 게임을 열어 '나눔에서 가져오기'에서 받으세요.",
                                409, "GAME_CONTENT_IMPORT_IN_GAME")
        if kind == "problem":
            share = self._problem_share_doc(share_id)
            if not share:
                raise IdentityError("공유 중인 문제를 찾을 수 없습니다.", 404, "SHARED_PROBLEM_NOT_FOUND")
            self._require_share_access(actor, kind, share_id)
            if expected_version and share.get("version") != expected_version:
                raise IdentityError("요청한 버전이 현재 게시 버전과 다릅니다. 상세 화면을 새로 고쳐 주세요.",
                                    409, "VERSION_MISMATCH")
            package = share.get("package")
            if not isinstance(package, dict):
                raise IdentityError("공유 자료를 확인할 수 없습니다.", 409, "SHARED_PROBLEM_INVALID")
            data, content_type, suffix = self._problem_package_bytes(
                actor, share_id, share, package)
            stem = self._file_stem(share.get("title") or share_id)
            filename = f"thinkgrow-problems-{stem}-{share.get('version', 'v1')}.{suffix}"
            digest = hashlib.sha256(data).hexdigest()
            return {"data": data, "filename": filename, "content_type": content_type,
                    "sha256": digest, "size": len(data)}

        if kind == "game" and self._builtin_game_id(share_id):
            raise IdentityError("기본 제공 게임은 파일로 내려받지 않고 게임 관제실에 담아 사용합니다.",
                                400, "BUILTIN_DOWNLOAD_UNSUPPORTED")
        if kind == "game":
            share = self._game_share_doc(actor, share_id)
            if share:
                self._require_share_access(actor, kind, share_id)
                if expected_version and share.get("version") != expected_version:
                    raise IdentityError("요청한 버전이 현재 게시 버전과 다릅니다. 상세 화면을 새로 고쳐 주세요.",
                                        409, "VERSION_MISMATCH")
                package_hash = share.get("package_hash")
                prefix = shared_game_storage_prefix(share_id, package_hash)
                blob = None
                bucket = getattr(self.games, "bucket", None)
                if bucket is not None:
                    candidate = bucket.blob(prefix + "__package.zip")
                    if not candidate.exists():
                        candidate = bucket.blob(prefix + "package.zip")
                    if candidate.exists():
                        blob = candidate
                if blob is None:
                    blobs = getattr(self.games, "blobs", None)
                    content = (blobs or {}).get(prefix + "__package.zip")
                    if content is None:
                        content = (blobs or {}).get(prefix + "package.zip")
                    if content is None:
                        raise IdentityError("게시된 게임 ZIP 원본을 찾을 수 없습니다.", 404,
                                            "SHARED_GAME_PACKAGE_UNAVAILABLE")
                    data = content
                else:
                    data = blob.download_as_bytes()
                if not data or hashlib.sha256(data).hexdigest() != package_hash:
                    raise IdentityError("게시된 게임 ZIP이 기록된 해시와 다릅니다.", 409,
                                        "SHARED_GAME_TAMPERED")
                # The existing daily download quota is applied exactly once here.
                self.games._record_game_download(teacher_id, len(data))
                stem = self._file_stem(share.get("title") or share_id)
                filename = f"thinkgrow-game-{stem}-{share.get('version', 'v1')}.zip"
                return {"data": data, "filename": filename, "content_type": "application/zip",
                        "sha256": package_hash, "size": len(data)}
            service = self._server_game_service()
            if service is not None:
                record = service.marketplace_share_record(actor, share_id)
                doc, metadata = record["submission"], record["share"]
                self._require_share_access(actor, kind, share_id)
                if expected_version and doc.get("version") != expected_version:
                    raise IdentityError("요청한 버전이 현재 게시 버전과 다릅니다. 상세 화면을 새로 고쳐 주세요.",
                                        409, "VERSION_MISMATCH")
                data = service.read_marketplace_archive(share_id, doc)
                self.games._record_game_download(teacher_id, len(data))
                stem = self._file_stem(doc.get("title") or share_id)
                filename = f"thinkgrow-server-game-{stem}-{doc.get('version', 'v1')}.zip"
                return {"data": data, "filename": filename, "content_type": "application/zip",
                        "sha256": doc.get("package_hash"), "size": len(data)}
            raise IdentityError("공유 중인 게임을 찾을 수 없습니다.", 404, "SHARED_GAME_NOT_FOUND")
        raise IdentityError("자료 유형을 확인해 주세요.", 400, "INVALID_REQUEST")

    @staticmethod
    def _file_stem(title):
        stem = re.sub(r"[^\w가-힣-]+", "-", str(title)[:60]).strip("-") or "share"
        return stem
