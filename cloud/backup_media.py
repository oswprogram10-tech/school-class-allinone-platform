"""Media phase of the backup service (Storage objects and module packages), split out as a mixin.

``BackupService`` in ``cloud/backup_service.py`` inherits ``BackupMediaMixin``.
Rule: this module never imports ``cloud.backup_service`` (that module imports this one).
"""
import hmac
import json
import io
import re
import time
import stat
import zipfile

from . import backup_manifest as M
from . import backup_scope as S
from .identity import IdentityError


class BackupMediaMixin:
    """Media phase methods of ``BackupService``."""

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
