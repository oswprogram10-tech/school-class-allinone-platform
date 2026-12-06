"""Restore rehearsal of the backup service (isolated target, boundary checks), split out as a mixin.

``BackupService`` in ``cloud/backup_service.py`` inherits ``BackupRehearsalMixin``.
Rule: this module never imports ``cloud.backup_service`` (that module imports this one).
"""
import base64
import hmac
import json
import io
import mimetypes
import zipfile
from datetime import datetime

from . import backup_manifest as M
from . import backup_scope as S
from .identity import IdentityError, _email_key
from .backup_media import BackupMediaMixin
from .backup_shared import REHEARSAL_COLLECTION, _external_module_row, _now, validate_restore_target


class BackupRehearsalMixin:
    """Restore rehearsal methods of ``BackupService``."""

    def rehearse_restore(self, actor, payload):
        owner_id = self._teacher(actor)
        payload = payload if isinstance(payload, dict) else {}
        run_id = payload.get("run_id")
        run = self._load_completed_run(owner_id, run_id)
        manifest = self._load_manifest(run)
        report = self._verify_manifest_objects(manifest, True)
        if not report["verified"]:
            raise IdentityError("백업 조각 검증에 실패하여 복구 리허설을 중단했습니다.", 503, "BACKUP_VERIFICATION_FAILED")

        records_by_collection = self._rehearsal_read_records(run_id, manifest)

        namespace, marker_ref = self._rehearsal_claim_target(payload, owner_id, run_id, manifest)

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

            self._rehearsal_reference_check(manifest, records_by_collection, result)
        finally:
            if cleanup:
                result["cleanup"] = self._cleanup_rehearsal(namespace, created_collections, media_paths, marker_ref,
                                                            uncertain=uncertain)
        return result

    def _rehearsal_read_records(self, run_id, manifest):
        """Read every backup fragment and return its records by collection, checked against the manifest."""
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
        return records_by_collection

    def _rehearsal_claim_target(self, payload, owner_id, run_id, manifest):
        """Check that the rehearsal target is empty and create its marker document."""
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
        return namespace, marker_ref

    def _rehearsal_reference_check(self, manifest, records_by_collection, result):
        """Compare restored counts and the boundary with the manifest; record the check in result."""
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
                    source = BackupMediaMixin._module_package_source(collection, ident, row)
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
