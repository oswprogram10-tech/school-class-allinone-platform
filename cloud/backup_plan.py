"""Plan section of the backup service (owner-scoped id sets, access checks), split out as a mixin.

``BackupService`` in ``cloud/backup_service.py`` inherits ``BackupPlanMixin``.
Rule: this module never imports ``cloud.backup_service`` (that module imports this one).
"""
import hmac
import json

from . import backup_manifest as M
from . import backup_scope as S
from .backup_snapshot import MODE as SNAPSHOT_MODE
from .identity import IdentityError, _email_key
from .backup_shared import (MAX_GET_CHUNK, MAX_IDS_PER_SET, MAX_QUERY_CHUNK, MAX_TASKS,
                            _external_module_row, _in_chunks)
from . import core_store


class BackupPlanMixin:
    """Plan building methods of ``BackupService``."""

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
        # engineStates and serverGameStates documents each pin one private
        # Storage object (path, generation, SHA-256); both are planned the same way.
        state_sources = {collection: {} for collection in S.STATE_SOURCES}
        bodyless_state_documents = {}
        for collection, source_of in S.STATE_SOURCES.items():
            for row in self._where_in(collection, "class_id", owned_classes):
                try:
                    source = source_of(row.id, row.to_dict() or {})
                except S.ScopeError as error:
                    raise IdentityError("상태 저장본 정보가 올바르지 않습니다.", 503, error.code) from error
                if source is None:
                    # A pointer that never saved a body: the document alone is backed up.
                    bodyless_state_documents.setdefault(collection, []).append(row.id)
                    continue
                if source["bytes"] > M.MAX_ENGINE_STATE_BYTES:
                    raise IdentityError("상태 저장본이 백업 한도를 초과했습니다.", 413, "BACKUP_TOO_LARGE")
                state_sources[collection][row.id] = source
        bodyless_state_documents = {name: sorted(ids) for name, ids in bodyless_state_documents.items()}
        module_tasks = []
        external_module_documents = {}
        for collection in ("gameModules", "gameModuleBackups", "gameShares", "gameSubmissions"):
            owned_rows = list(self._where_in(collection, "owner_id", [owner_id]))
            if collection in {"gameModules", "gameModuleBackups"}:
                external_module_documents[collection] = sorted(row.id for row in owned_rows if _external_module_row(row.to_dict() or {}))
            sources = {row.id: self._module_package_source(collection, row.id, row.to_dict() or {})
                       for row in owned_rows if row.id not in external_module_documents.get(collection, [])}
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
        video_activity_ids = sorted(self._ids("videoActivities", "owner_id", [owner_id]))
        lesson_template_ids = sorted(self._ids("lessonTemplates", "created_by", [owner_id]))
        inquiry_file_rows = self._where_in("inquiryFiles", "class_id", owned_classes)
        inquiry_file_ids = sorted(row.id for row in inquiry_file_rows)
        inquiry_active_file_ids = sorted(
            row.id for row in inquiry_file_rows if (row.to_dict() or {}).get("status") == "active")
        showcase_media_rows = self._where_in("classShowcaseMedia", "class_id", owned_classes)
        showcase_media_ids = sorted(row.id for row in showcase_media_rows)
        showcase_active_media_ids = sorted(
            row.id for row in showcase_media_rows if (row.to_dict() or {}).get("status") == "active")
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
                             ("videoActivities", video_activity_ids), ("lessonTemplates", lesson_template_ids),
                             ("inquiryFiles", inquiry_file_ids),
                             ("classShowcaseMedia", showcase_media_ids),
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
            S.WHERE_VIDEO_ACTIVITY: video_activity_ids,
            S.WHERE_ATTACHMENT: attachment_ids,
            S.WHERE_TEMPLATE: lesson_template_ids,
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
        server_submissions = sorted(self._ids("serverGameSubmissions", "owner_id", [owner_id]))
        if server_submissions:
            media_tasks.append({"collection": "serverGameSubmissions", "ids": server_submissions})
        # Every game content share (published, withdrawn or hidden) keeps its JSON body;
        # the body is copied with the document, like a problem share keeps its package.
        game_content_shares = sorted(self._ids("gameContentShares", "owner_id", [owner_id]))
        if game_content_shares:
            media_tasks.append({"collection": "gameContentShares", "ids": game_content_shares})
        if attachment_ids:
            media_tasks.append({"collection": "attachments", "ids": list(attachment_ids)})
        if media_ids:
            media_tasks.append({"collection": "answerMedia", "ids": list(media_ids)})
        if inquiry_active_file_ids:
            media_tasks.append({"collection": "inquiryFiles", "ids": list(inquiry_active_file_ids)})
        if showcase_active_media_ids:
            media_tasks.append({"collection": "classShowcaseMedia", "ids": list(showcase_active_media_ids)})
        for collection, sources in state_sources.items():
            if sources:
                media_tasks.append({"collection": collection, "ids": sorted(sources), "sources": sources})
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
            "external_module_documents": external_module_documents,
            "bodyless_state_documents": bodyless_state_documents,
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
            "external_module_documents": plan["external_module_documents"],
            "bodyless_state_documents": plan["bodyless_state_documents"],
        }
        consistency = {"mode": SNAPSHOT_MODE, "epoch": epoch, "touched": []}
        restarts = int((run.get("consistency") or {}).get("restarts") or 0)
        if restarts:
            consistency["restarts"] = restarts
        self._patch(ref, {"plan_object": entry["object"], "plan_sha256": entry["sha256"], "scope": scope,
                          "consistency": consistency})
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
            refs = [core_store.class_doc(self.db, i) for i in ids]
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
