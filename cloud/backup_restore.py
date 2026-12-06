"""Restore section of the backup service (preview and active restore), split out as a mixin.

``BackupService`` in ``cloud/backup_service.py`` inherits ``BackupRestoreMixin``.
Rule: this module never imports ``cloud.backup_service`` (that module imports this one).
"""
import hashlib
import hmac
import json
import secrets

from . import backup_manifest as M
from . import backup_scope as S
from .identity import IdentityError
from .backup_shared import (MAX_ACTIVE_RESTORE_DOCUMENTS, MAX_ACTIVE_RESTORE_MEDIA_BYTES,
                            MAX_ACTIVE_RESTORE_MEDIA_OBJECTS, RESTORE_COLLECTIONS,
                            RESTORE_LOCK_COLLECTION, RESTORE_OPERATION_COLLECTION,
                            RESTORE_OPERATION_ID_RE, RESTORE_STATE_COLLECTIONS, RUN_COLLECTION,
                            RUN_COMPLETE, _now)
from . import core_store


class BackupRestoreMixin:
    """Restore preview and active restore methods of ``BackupService``."""

    # ---------------------------------------------------------------- restore
    def _load_completed_run(self, owner_id, run_id):
        if not isinstance(run_id, str) or not M.RUN_ID_RE.match(run_id):
            raise IdentityError("백업 실행 번호를 확인해 주세요.", 400, "BACKUP_REQUEST_INVALID")
        snap = self.db.collection(RUN_COLLECTION).document(run_id).get()
        if not snap.exists:
            raise IdentityError("백업을 찾을 수 없습니다.", 404, "BACKUP_NOT_FOUND")
        run = snap.to_dict() or {}
        if run.get("owner_id") != owner_id:
            raise IdentityError("본인 소유의 완료된 백업만 확인할 수 있습니다.", 403, "BACKUP_ACCESS_DENIED")
        if run.get("status") != RUN_COMPLETE:
            raise IdentityError("완료된 백업만 복구 계획을 만들 수 있습니다.", 409, "BACKUP_NOT_COMPLETE")
        return run

    def _load_manifest(self, run):
        path = run.get("manifest_object")
        if not path:
            raise IdentityError("백업 manifest를 찾을 수 없습니다.", 503, "BACKUP_STATE_INVALID")
        data, _ = self._read_object(self._backup_bucket(), path)
        if not hmac.compare_digest(M.sha256_hex(data), run.get("manifest_sha256") or ""):
            raise IdentityError("백업 manifest 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED")
        manifest = json.loads(data.decode("utf-8"))
        M.validate_manifest(manifest)
        if manifest.get("owner_id") != run.get("owner_id"):
            raise IdentityError("백업 소유 정보가 일치하지 않습니다.", 409, "BACKUP_ACCESS_DENIED")
        return manifest

    def _verify_manifest_objects(self, manifest, deep):
        bucket = self._backup_bucket()
        report = {"fragments_checked": 0, "media_checked": 0, "hash_verified": deep, "missing": [], "mismatched": []}
        for entry in manifest.get("fragments", []):
            blob = bucket.blob(entry["object"])
            if not blob.exists():
                report["missing"].append(entry["object"])
                continue
            blob.reload()
            if blob.size != entry["bytes"]:
                report["mismatched"].append(entry["object"])
                continue
            if deep:
                data = blob.download_as_bytes()
                if not hmac.compare_digest(M.sha256_hex(data), entry["sha256"]):
                    report["mismatched"].append(entry["object"])
                    continue
            report["fragments_checked"] += 1
        for entry in manifest.get("media", []):
            blob = bucket.blob(entry["object"])
            if not blob.exists():
                report["missing"].append(entry["object"])
                continue
            blob.reload()
            if blob.size != entry["bytes"]:
                report["mismatched"].append(entry["object"])
                continue
            if deep:
                data = blob.download_as_bytes()
                if not hmac.compare_digest(M.sha256_hex(data), entry["sha256"]):
                    report["mismatched"].append(entry["object"])
                    continue
            report["media_checked"] += 1
        report["verified"] = not report["missing"] and not report["mismatched"]
        return report

    @staticmethod
    def _activation_contract():
        return {
            "rehearsal_namespace": "격리 복구 대상. 운영 컬렉션을 수정하지 않는다.",
            "active_restore": "교사가 명시 확인한 누락 허용 자료만 create-only로 추가한다. 기존 값은 덮어쓰지 않고 지우지 않는다.",
            "excluded_from_active_restore": [
                "Firebase Auth 계정·비밀번호·세션 및 교사/학생 UID 연결",
                "학교 확인·개인정보 처리 승인·보존 정책·공동 교사 권한",
                "감사/검토/게시/철회 상태와 투표 상태",
                "활성 게임 방·게임 엔진 상태·일회용 접속 토큰",
            ],
            "secret_manager": "AI API 키 복호화에는 Secret Manager의 마스터 키가 별도로 필요하다.",
            "restore_guard": "실서비스에서는 유지보수 모드만 허용하며 충돌·한도 초과 시 전체 복구를 차단한다.",
            "allowlisted": "격리 CLI는 (default) 또는 기존 자료가 있는 대상을 거부하고, 클라우드 자원을 생성하지 않는다.",
        }

    def restore_preview(self, actor, payload):
        owner_id = self._teacher(actor)
        payload = payload if isinstance(payload, dict) else {}
        run_id = payload.get("run_id")
        run = self._load_completed_run(owner_id, run_id)
        manifest = self._load_manifest(run)
        deep = payload.get("verify_hashes") is True
        report = self._verify_manifest_objects(manifest, deep)
        restore_plan = None
        if deep and report["verified"]:
            limit_plan = self._restore_limit_plan(manifest)
            if limit_plan:
                restore_plan = limit_plan
            else:
                records = self._read_restore_records(manifest, run_id)
                if not self._boundary_ok(manifest, records):
                    raise IdentityError("백업 소유 경계 또는 문서 참조가 올바르지 않습니다.", 503,
                                        "REHEARSAL_BOUNDARY_INVALID")
                restore_plan = self._active_restore_plan(owner_id, run, manifest, records)
        return {
            "run_id": run_id,
            "owner_id": owner_id,
            "created_at": manifest.get("created_at"),
            "completed_at": manifest.get("completed_at"),
            "consistency": manifest.get("consistency"),
            "totals": manifest.get("totals"),
            "collections": manifest.get("scope", {}).get("collections", []),
            "excluded": manifest.get("scope", {}).get("excluded", []),
            "shared_dependencies": manifest.get("scope", {}).get("shared_dependencies", []),
            "external_dependencies": manifest.get("scope", {}).get("external_dependencies", []),
            "media": [{"id": entry["id"], "collection": entry["collection"], "bytes": entry["bytes"]}
                      for entry in manifest.get("media", [])],
            "verification": report,
            "restore_plan": restore_plan,
            "writes_performed": False,
            "activation": self._activation_contract(),
            "warnings": self._restore_warnings(),
        }

    @staticmethod
    def _restore_warnings():
        return [
            "Firebase Auth 계정과 비밀번호는 Firestore 백업으로 복구되지 않습니다.",
            "AI 암호문 복호화에는 Secret Manager의 마스터 키가 별도로 필요합니다.",
            "런타임 세션 컬렉션은 복구 미리보기에만 표시되고 자동 활성화되지 않습니다.",
            "운영 복구는 비어 있는 문서·파일만 채웁니다. 기존 자료 덮어쓰기·삭제는 지원하지 않습니다.",
            "계정·권한·개인정보 승인·검토/게시 상태·게임 런타임 자료는 자동 복구 대상에서 제외됩니다.",
        ]

    def _read_restore_records(self, manifest, run_id):
        records_by_collection = {}
        for entry in manifest.get("fragments", []):
            data, _ = self._read_object(self._backup_bucket(), entry["object"])
            if not hmac.compare_digest(M.sha256_hex(data), entry["sha256"]):
                raise IdentityError("백업 조각 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED")
            try:
                fragment = json.loads(data.decode("utf-8"))
                M.validate_fragment(fragment, run_id)
            except (ValueError, UnicodeDecodeError, M.ManifestError) as error:
                raise IdentityError("백업 조각 형식이 올바르지 않습니다.", 503, "BACKUP_STATE_INVALID") from error
            if fragment["collection"] != entry["collection"] or fragment["seq"] != entry["seq"]:
                raise IdentityError("백업 조각 목록이 일치하지 않습니다.", 503, "BACKUP_STATE_INVALID")
            rows = records_by_collection.setdefault(fragment["collection"], {})
            for record in fragment["records"]:
                if record["id"] in rows and rows[record["id"]] != record["data"]:
                    raise IdentityError("중복 백업 문서가 일치하지 않습니다.", 503, "BACKUP_STATE_INVALID")
                rows[record["id"]] = record["data"]
        return records_by_collection

    @staticmethod
    def _restore_limit_plan(manifest):
        total_documents = int((manifest.get("totals") or {}).get("documents", 0))
        eligible_media = [entry for entry in manifest.get("media", [])
                          if entry.get("collection") in {"attachments", "answerMedia", "inquiryFiles"}]
        media_bytes = sum(int(entry.get("bytes", 0)) for entry in eligible_media)
        blockers = []
        if total_documents > MAX_ACTIVE_RESTORE_DOCUMENTS:
            blockers.append("document_limit")
        if len(eligible_media) > MAX_ACTIVE_RESTORE_MEDIA_OBJECTS:
            blockers.append("media_object_limit")
        if media_bytes > MAX_ACTIVE_RESTORE_MEDIA_BYTES:
            blockers.append("media_byte_limit")
        if not blockers:
            return None
        return {
            "plan_sha256": None,
            "documents": {"total_in_backup": total_documents, "missing": None,
                          "identical": None, "conflicts": None, "by_collection": {}},
            "media": {"total_in_backup": len(eligible_media), "missing": None,
                      "identical": None, "conflict": None, "excluded": 0, "bytes": media_bytes},
            "overwrites": 0, "deletions": 0, "blocked": True, "blockers": blockers,
            "confirmation_required": True, "maintenance_required": True,
        }

    def _active_restore_plan(self, owner_id, run, manifest, records):
        """Plan a bounded create-only restore; existing data is never replaced."""
        uid, _ = self._teacher_uid(owner_id)
        teacher_row = records.get("teachers", {}).get(owner_id, {})
        if teacher_row.get("uid") != uid or teacher_row.get("active") is not True:
            raise IdentityError("현재 교사 계정과 백업의 소유 연결이 다릅니다.", 409, "RESTORE_IDENTITY_MISMATCH")
        mapping = self.db.collection("uidMappings").document(uid).get()
        mapping_row = mapping.to_dict() or {}
        if (not mapping.exists or mapping_row.get("app_user_id") != owner_id
                or mapping_row.get("role") != "teacher" or mapping_row.get("active") is not True):
            raise IdentityError("현재 교사 인증 연결을 확인할 수 없습니다.", 409, "RESTORE_IDENTITY_MISMATCH")

        document_states = {}
        by_collection = {}
        conflicts = []
        missing_total = 0
        for collection, rows in sorted(records.items()):
            if collection in RESTORE_STATE_COLLECTIONS:
                continue  # planned below by _server_state_plan
            counts = {"missing": 0, "identical": 0, "conflict": 0, "excluded": 0}
            restorable = collection in RESTORE_COLLECTIONS
            for ident, expected in sorted(rows.items()):
                if not restorable:
                    counts["excluded"] += 1
                    continue
                ref = self.db.collection(collection).document(ident)
                current = ref.get()
                if not current.exists:
                    state = "missing"
                    counts[state] += 1
                    missing_total += 1
                elif M.encode_document(current.to_dict() or {}) == expected:
                    state = "identical"
                    counts[state] += 1
                else:
                    state = "conflict"
                    counts[state] += 1
                    conflicts.append({"collection": collection, "id": ident})
                document_states[(collection, ident)] = state
            by_collection[collection] = counts

        server_states, server_summary = self._server_state_plan(owner_id, records, document_states)
        if server_states:
            by_collection["serverGameStates"] = {
                "missing": server_summary["missing"], "identical": 0, "conflict": 0,
                "excluded": server_summary["skipped"], "existing": server_summary["existing"]}

        media_states = {}
        media_summary = {"missing": 0, "identical": 0, "conflict": 0, "excluded": 0, "bytes": 0}
        pinned_generation_missing = False
        for entry in sorted(manifest.get("media", []), key=lambda item: (item["collection"], item["id"])):
            collection, ident = entry["collection"], entry["id"]
            if collection not in {"attachments", "answerMedia", "inquiryFiles"}:
                media_states[(collection, ident)] = "excluded"
                media_summary["excluded"] += 1
                continue
            source, _ = self._read_object(self._backup_bucket(), entry["object"])
            if len(source) != entry["bytes"] or not hmac.compare_digest(M.sha256_hex(source), entry["sha256"]):
                raise IdentityError("백업 첨부 파일 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED")
            path = S.STORAGE_PREFIXES[collection] + ident
            blob = self._media_bucket().blob(path)
            if not blob.exists():
                state = "missing"
                media_summary[state] += 1
                media_summary["bytes"] += len(source)
                media_doc = records.get(collection, {}).get(ident, {})
                if media_doc.get("storage_generation", media_doc.get("generation")) is not None:
                    pinned_generation_missing = True
            else:
                blob.reload()
                current = blob.download_as_bytes(if_generation_match=blob.generation)
                if hmac.compare_digest(M.sha256_hex(current), entry["sha256"]):
                    state = "identical"
                    media_summary[state] += 1
                else:
                    state = "conflict"
                    media_summary[state] += 1
                    conflicts.append({"collection": collection, "id": ident, "kind": "media"})
            media_states[(collection, ident)] = state

        blockers = []
        if missing_total > MAX_ACTIVE_RESTORE_DOCUMENTS:
            blockers.append("document_limit")
        if media_summary["missing"] + server_summary["bodies"] > MAX_ACTIVE_RESTORE_MEDIA_OBJECTS:
            blockers.append("media_object_limit")
        if media_summary["bytes"] + server_summary["bytes"] > MAX_ACTIVE_RESTORE_MEDIA_BYTES:
            blockers.append("media_byte_limit")
        if pinned_generation_missing:
            blockers.append("pinned_media_generation")
        if conflicts:
            blockers.append("existing_data_conflict")

        # References to identity and protected records must still resolve in
        # the live store; those records are intentionally never recreated.
        reference_fields = {
            "class_id": "classes", "student_id": "students", "assignment_id": "assignments",
            "answer_id": "answers", "answer_version_id": "answerVersions", "version_id": "answerVersions",
            "media_id": "answerMedia", "problem_id": "problems", "activity_id": "inquiryActivities",
            "group_id": "inquiryGroups",
        }
        for collection, rows in records.items():
            if collection not in RESTORE_COLLECTIONS:
                continue
            for ident, row in rows.items():
                if document_states.get((collection, ident)) != "missing":
                    continue
                for field, target_collection in reference_fields.items():
                    target_id = row.get(field)
                    if not isinstance(target_id, str) or not target_id:
                        continue
                    target_state = document_states.get((target_collection, target_id))
                    if target_state in {"missing", "identical"}:
                        continue
                    target = self.db.collection(target_collection).document(target_id).get()
                    if not target.exists:
                        blockers.append("missing_dependency")
                        break

        material = {
            "run_id": run.get("run_id") or manifest.get("run_id"),
            "manifest_sha256": run.get("manifest_sha256"),
            "documents": sorted((collection, ident, state) for (collection, ident), state in document_states.items()),
            "media": sorted((collection, ident, state) for (collection, ident), state in media_states.items()),
            "server_game_states": sorted(server_states.items()),
        }
        digest = M.sha256_hex(M.canonical_bytes(material))
        return {
            "plan_sha256": digest,
            "eligible_collections": sorted(RESTORE_COLLECTIONS),
            "documents": {"missing": missing_total,
                          "identical": sum(row["identical"] for row in by_collection.values()),
                          "conflicts": sum(row["conflict"] for row in by_collection.values()),
                          "by_collection": by_collection},
            "media": media_summary,
            "server_game_states": {key: server_summary[key] for key in
                                   ("missing", "bodies", "bytes", "existing", "skipped")},
            "overwrites": 0,
            "deletions": 0,
            "blocked": bool(blockers),
            "blockers": sorted(set(blockers)),
            "confirmation_required": True,
            "maintenance_required": True,
        }

    def _server_state_status(self, owner_id, ident, row, class_ok):
        """Classify one backed-up server game pointer for a create-only restore.

        Only a pointer that is still missing, belongs to this teacher
        (``owner_id``), names a class this teacher still owns, and binds
        exactly to its own ``<install>__<class>`` key and object prefix can
        be restored. An existing pointer is never touched, whatever its content.
        """
        try:
            S.server_game_state_source(ident, row)
        except S.ScopeError:
            return "invalid"
        if row.get("owner_id") != owner_id or not class_ok(row["class_id"]):
            return "not_owned"
        if self.db.collection("serverGameStates").document(ident).get().exists:
            return "existing"
        return "missing"

    def _live_class_owner_check(self, owner_id):
        cache = {}

        def class_ok(class_id):
            if class_id not in cache:
                snap = core_store.class_doc(self.db, class_id).get()
                cache[class_id] = bool(snap.exists and (snap.to_dict() or {}).get("owner_id") == owner_id)
            return cache[class_id]
        return class_ok

    def _server_state_plan(self, owner_id, records, document_states):
        rows = records.get("serverGameStates", {})
        summary = {"missing": 0, "bodies": 0, "bytes": 0, "existing": 0, "skipped": 0}
        states = {}
        if not rows:
            return states, summary
        live_ok = self._live_class_owner_check(owner_id)
        backup_classes = records.get("classes", {})

        def class_ok(class_id):
            # A class deleted since the backup is recreated earlier in the same
            # restore (create-only, from the owner's own backup row).
            if live_ok(class_id):
                return True
            return (document_states.get(("classes", class_id)) == "missing"
                    and backup_classes.get(class_id, {}).get("owner_id") == owner_id)

        for ident, row in sorted(rows.items()):
            state = self._server_state_status(owner_id, ident, row, class_ok)
            states[ident] = state
            if state == "missing":
                summary["missing"] += 1
                if row.get("object"):
                    summary["bodies"] += 1
                    summary["bytes"] += row["bytes"]
            elif state == "existing":
                summary["existing"] += 1
            else:
                summary["skipped"] += 1
        return states, summary

    def _restore_server_game_states(self, owner_id, manifest, records, tracker, result):
        """Create-only restore of serverGameStates pointers and their bodies (GAME-V3c).

        Every state is re-checked live. The body goes to a NEW object
        (``if_generation_match=0``, read back and hashed); the pointer is then
        created (never overwritten) with ``boot_id`` None, ``rev`` -1 and no
        retired objects, so the next ``state_load`` claims it normally. An item
        whose backup body fails verification is skipped and reported; other
        failures raise and the caller rolls everything back.
        """
        rows = records.get("serverGameStates", {})
        if not rows:
            return
        media = {entry["id"]: entry for entry in manifest.get("media", [])
                 if entry["collection"] == "serverGameStates"}
        backup_bucket = self._backup_bucket()
        media_bucket = self._media_bucket()
        class_ok = self._live_class_owner_check(owner_id)

        def fail(ident, code):
            result["failed_server_game_states"].append({"id": ident, "code": code})

        for ident, row in sorted(rows.items()):
            status = self._server_state_status(owner_id, ident, row, class_ok)
            if status == "existing":
                result["existing_server_game_states"] += 1
                continue
            if status != "missing":
                result["skipped_server_game_states"] += 1
                continue
            source = S.server_game_state_source(ident, row)
            body = None
            if source is not None:
                entry = media.get(ident)
                try:
                    if entry is None:
                        raise IdentityError("백업 게임 저장본을 찾을 수 없습니다.", 503, "BACKUP_MEDIA_UNAVAILABLE")
                    raw, _ = self._read_object(backup_bucket, entry["object"])
                    if (len(raw) != entry["bytes"] or entry["bytes"] != source["bytes"]
                            or not hmac.compare_digest(M.sha256_hex(raw), entry["sha256"])
                            or not hmac.compare_digest(entry["sha256"], source["sha256"])):
                        raise IdentityError("백업 게임 저장본의 해시가 일치하지 않습니다.", 503,
                                            "BACKUP_VERIFICATION_FAILED")
                    try:
                        parsed = json.loads(raw)
                    except (ValueError, UnicodeDecodeError) as error:
                        raise IdentityError("백업 게임 저장본 형식이 올바르지 않습니다.", 503,
                                            "BACKUP_VERIFICATION_FAILED") from error
                    if not isinstance(parsed, dict):
                        raise IdentityError("백업 게임 저장본 형식이 올바르지 않습니다.", 503,
                                            "BACKUP_VERIFICATION_FAILED")
                except IdentityError as error:
                    fail(ident, error.code)
                    continue
                body = self._create_server_state_object(media_bucket, row, raw, source, tracker)
                if body is None:
                    fail(ident, "BACKUP_VERIFICATION_FAILED")
                    continue
            document = {**self._to_firestore(row), "object": None, "generation": None,
                        "sha256": None, "bytes": 0, "boot_id": None, "rev": -1, "retired_objects": [],
                        "updated_at": _now()}
            if body is not None:
                document.update({"object": body["path"], "generation": body["generation"],
                                 "sha256": source["sha256"], "bytes": source["bytes"]})
            ref = self.db.collection("serverGameStates").document(ident)
            try:
                written = ref.create(document)
            except Exception as error:
                current = ref.get()
                theirs = current.to_dict() or {} if current.exists else None
                if theirs is not None and (body is None or theirs.get("object") != body["path"]):
                    # The game created the pointer first. Leave it alone; drop our body.
                    if body is not None:
                        self._drop_server_state_object(media_bucket, body, tracker)
                    result["existing_server_game_states"] += 1
                    continue
                tracker["uncertain"] = True
                raise IdentityError("복구 중 게임 저장본 문서 충돌이 발생했습니다. 변경 자료는 덮어쓰지 않았습니다.", 409,
                                    "RESTORE_DOCUMENT_CONFLICT") from error
            tracker["docs"].append((ident, getattr(written, "update_time", None)))
            restored = ref.get()
            if not restored.exists or M.encode_document(restored.to_dict() or {}) != M.encode_document(document):
                raise IdentityError("복구한 게임 저장본 문서의 재검증에 실패했습니다.", 503, "RESTORE_VERIFY_FAILED")
            result["restored_server_game_states"] += 1

    def _create_server_state_object(self, media_bucket, row, raw, source, tracker):
        """Upload ``raw`` as a brand-new body object and verify it; None if it does not verify."""
        path = f"server-game-states/{row['install_id']}/{row['class_id']}/{secrets.token_hex(16)}.json"
        blob = media_bucket.blob(path)
        try:
            blob.upload_from_string(raw, content_type="application/json", if_generation_match=0)
        except Exception as error:
            tracker["uncertain"] = True
            raise IdentityError("게임 저장본 복구 중 저장 충돌이 발생했습니다.", 409,
                                "RESTORE_MEDIA_CONFLICT") from error
        try:
            blob.reload()
            generation = int(blob.generation)
        except Exception as error:
            tracker["uncertain"] = True
            raise IdentityError("복구 파일의 저장 세대를 확인할 수 없습니다. 운영자 확인이 필요합니다.", 503,
                                "RESTORE_WRITE_UNCERTAIN") from error
        body = {"path": path, "generation": generation}
        tracker["objects"].append((path, generation))
        try:
            saved = blob.download_as_bytes(if_generation_match=generation)
            verified = hmac.compare_digest(M.sha256_hex(saved), source["sha256"])
        except Exception:
            verified = False
        if not verified:
            self._drop_server_state_object(media_bucket, body, tracker)
            return None
        return body

    @staticmethod
    def _drop_server_state_object(media_bucket, body, tracker):
        try:
            blob = media_bucket.blob(body["path"])
            if blob.exists():
                blob.delete(if_generation_match=body["generation"])
            if blob.exists():
                raise ValueError("object delete could not be verified")
        except Exception as error:
            tracker["uncertain"] = True
            raise IdentityError("복구하지 않은 게임 저장본 파일을 지우지 못했습니다. 운영자 확인이 필요합니다.", 503,
                                "RESTORE_WRITE_UNCERTAIN") from error
        tracker["objects"].remove((body["path"], body["generation"]))

    def restore_missing(self, actor, payload):
        """Restore absent allowlisted data only; conflict or failure never overwrites live data."""
        owner_id = self._teacher(actor)
        payload = payload if isinstance(payload, dict) else {}
        run_id = payload.get("run_id")
        if payload.get("confirm_run_id") != run_id:
            raise IdentityError("백업 실행 번호를 다시 확인해야 합니다.", 400, "RESTORE_CONFIRMATION_REQUIRED")
        expected_plan = payload.get("plan_sha256")
        operation_id = payload.get("operation_id")
        if (not isinstance(expected_plan, str) or not M.SHA256_RE.fullmatch(expected_plan)
                or not isinstance(operation_id, str) or not RESTORE_OPERATION_ID_RE.fullmatch(operation_id)):
            raise IdentityError("복구 확인 정보가 올바르지 않습니다.", 400, "RESTORE_CONFIRMATION_REQUIRED")
        if getattr(self.settings, "mode", None) != "emulator" and getattr(self.settings, "service_state", None) != "maintenance":
            raise IdentityError("실제 자료 복구는 서비스 유지보수 모드에서만 가능합니다.", 409,
                                "RESTORE_REQUIRES_MAINTENANCE")

        run, manifest, records, plan = self._restore_load_checked_plan(owner_id, run_id, expected_plan)
        if (not plan["documents"]["missing"] and not plan["media"]["missing"]
                and not plan["server_game_states"]["missing"]):
            return {"status": "nothing_missing", "run_id": run_id, "writes_performed": False,
                    "restored_documents": 0, "restored_media": 0, "restored_server_game_states": 0,
                    "plan_sha256": expected_plan}

        lock_ref, operation_ref = self._restore_acquire_lock(owner_id, run_id, expected_plan, operation_id, plan)

        created_docs = []
        created_media = []
        state_tracker = {"docs": [], "objects": [], "uncertain": False}
        rollback_ok = True
        uncertain_write = False
        result = {"status": "complete", "run_id": run_id, "operation_id": operation_id,
                  "plan_sha256": expected_plan, "restored_documents": 0, "restored_media": 0,
                  "restored_server_game_states": 0, "existing_server_game_states": 0,
                  "skipped_server_game_states": 0, "failed_server_game_states": [],
                  "skipped_protected_collections": sorted(set(records) - RESTORE_COLLECTIONS
                                                          - RESTORE_STATE_COLLECTIONS),
                  "overwrites": 0, "deletions": 0, "rollback": None}
        try:
            # Re-check after acquiring the owner lock; no snapshot data is
            # written if a concurrent change invalidated the teacher's review.
            fresh_plan = self._active_restore_plan(owner_id, run, manifest, records)
            if fresh_plan["plan_sha256"] != expected_plan or fresh_plan["blocked"]:
                raise IdentityError("확인 이후 자료가 달라져 복구를 중단했습니다.", 409, "RESTORE_PLAN_STALE")

            media_bucket = self._media_bucket()
            for entry in manifest.get("media", []):
                collection, ident = entry["collection"], entry["id"]
                if collection not in {"attachments", "answerMedia", "inquiryFiles"}:
                    continue
                path = S.STORAGE_PREFIXES[collection] + ident
                blob = media_bucket.blob(path)
                if blob.exists():
                    blob.reload()
                    present = blob.download_as_bytes(if_generation_match=blob.generation)
                    if hmac.compare_digest(M.sha256_hex(present), entry["sha256"]):
                        continue
                    raise IdentityError("복구 중 첨부 파일이 다른 내용으로 변경되어 중단했습니다.", 409,
                                        "RESTORE_MEDIA_CONFLICT")
                raw, _ = self._read_object(self._backup_bucket(), entry["object"])
                if len(raw) != entry["bytes"] or not hmac.compare_digest(M.sha256_hex(raw), entry["sha256"]):
                    raise IdentityError("복구할 첨부 파일의 해시가 일치하지 않습니다.", 503,
                                        "BACKUP_VERIFICATION_FAILED")
                try:
                    blob.upload_from_string(raw, content_type="application/octet-stream", if_generation_match=0)
                except Exception as error:
                    uncertain_write = True
                    raise IdentityError("첨부 파일 복구 중 저장 충돌이 발생했습니다.", 409,
                                        "RESTORE_MEDIA_CONFLICT") from error
                try:
                    blob.reload()
                    generation = int(blob.generation)
                except Exception as error:
                    uncertain_write = True
                    raise IdentityError("복구 파일의 저장 세대를 확인할 수 없습니다. 운영자 확인이 필요합니다.", 503,
                                        "RESTORE_WRITE_UNCERTAIN") from error
                created_media.append((path, generation))
                saved = blob.download_as_bytes(if_generation_match=generation)
                if not hmac.compare_digest(M.sha256_hex(saved), entry["sha256"]):
                    raise IdentityError("복구한 첨부 파일 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED")
                result["restored_media"] += 1

            for collection in sorted(RESTORE_COLLECTIONS):
                for ident, source_doc in sorted(records.get(collection, {}).items()):
                    ref = self.db.collection(collection).document(ident)
                    current = ref.get()
                    if current.exists:
                        if M.encode_document(current.to_dict() or {}) == source_doc:
                            continue
                        raise IdentityError("복구 중 문서가 다른 내용으로 변경되어 중단했습니다.", 409,
                                            "RESTORE_DOCUMENT_CONFLICT")
                    restored_document = self._to_firestore(source_doc)
                    try:
                        written = ref.create(restored_document)
                    except Exception as error:
                        uncertain_write = True
                        raise IdentityError("복구 중 문서 충돌이 발생했습니다. 변경 자료는 덮어쓰지 않았습니다.", 409,
                                            "RESTORE_DOCUMENT_CONFLICT") from error
                    update_time = getattr(written, "update_time", None)
                    created_docs.append((collection, ident, update_time))
                    restored = ref.get()
                    if not restored.exists or M.encode_document(restored.to_dict() or {}) != source_doc:
                        raise IdentityError("복구한 문서의 재검증에 실패했습니다.", 503, "RESTORE_VERIFY_FAILED")
                    result["restored_documents"] += 1

            self._restore_server_game_states(owner_id, manifest, records, state_tracker, result)
            if result["failed_server_game_states"]:
                result["status"] = "partial"
            operation_ref.update({"status": result["status"], "completed_at": _now(),
                                  "restored_documents": result["restored_documents"],
                                  "restored_media": result["restored_media"],
                                  "restored_server_game_states": result["restored_server_game_states"],
                                  "existing_server_game_states": result["existing_server_game_states"],
                                  "skipped_server_game_states": result["skipped_server_game_states"],
                                  "failed_server_game_states": result["failed_server_game_states"],
                                  "skipped_protected_collections": result["skipped_protected_collections"]})
            lock_ref.delete()
            return result
        except Exception as error:
            if state_tracker["uncertain"]:
                uncertain_write = True
            if uncertain_write:
                # A timed-out create/upload can have committed even if the
                # provider did not return its update time/generation. Keep the
                # owner lock until an operator reconciles that exact operation.
                rollback_ok = False
            rollback_ok = self._restore_roll_back_created(created_docs, created_media, state_tracker, rollback_ok)
            try:
                operation_ref.update({"status": "rolled_back" if rollback_ok else "rollback_failed",
                                      "completed_at": _now(), "error_code": getattr(error, "code", "RESTORE_FAILED"),
                                      "rollback_verified": rollback_ok,
                                      "restored_documents": result["restored_documents"],
                                      "restored_media": result["restored_media"],
                                      "restored_server_game_states": result["restored_server_game_states"]})
            except Exception:
                rollback_ok = False
            if rollback_ok:
                try:
                    lock_ref.delete()
                except Exception:
                    rollback_ok = False
            if isinstance(error, IdentityError):
                if not rollback_ok:
                    raise IdentityError("복구가 실패했고 자동 되돌림 검증도 끝나지 않았습니다. 잠금이 유지되어 운영자 조치가 필요합니다.",
                                        503, "RESTORE_ROLLBACK_REQUIRED") from error
                raise
            if not rollback_ok:
                raise IdentityError("복구가 실패했고 자동 되돌림 검증도 끝나지 않았습니다. 잠금이 유지되어 운영자 조치가 필요합니다.",
                                    503, "RESTORE_ROLLBACK_REQUIRED") from error
            raise IdentityError("복구를 중단하고 이번 작업에서 추가한 자료를 되돌렸습니다.", 503,
                                "RESTORE_ROLLED_BACK") from error

    def _restore_load_checked_plan(self, owner_id, run_id, expected_plan):
        """Load and verify the completed backup, then check its restore plan against the confirmed one."""
        run = self._load_completed_run(owner_id, run_id)
        manifest = self._load_manifest(run)
        verified = self._verify_manifest_objects(manifest, True)
        if not verified["verified"]:
            raise IdentityError("백업 무결성 검증에 실패했습니다.", 503, "BACKUP_VERIFICATION_FAILED")
        if self._restore_limit_plan(manifest):
            raise IdentityError("백업 자료가 현재 안전 복구 한도를 초과합니다.", 413, "RESTORE_LIMIT_EXCEEDED")
        records = self._read_restore_records(manifest, run_id)
        if not self._boundary_ok(manifest, records):
            raise IdentityError("백업 소유 경계 또는 문서 참조가 올바르지 않습니다.", 503,
                                "REHEARSAL_BOUNDARY_INVALID")
        plan = self._active_restore_plan(owner_id, run, manifest, records)
        if plan["plan_sha256"] != expected_plan:
            raise IdentityError("미리보기 이후 자료가 달라졌습니다. 복구 미리보기를 다시 확인해 주세요.", 409,
                                "RESTORE_PLAN_STALE")
        if plan["blocked"]:
            raise IdentityError("기존 자료 충돌 또는 복구 한도 때문에 안전하게 진행할 수 없습니다.", 409,
                                "RESTORE_PLAN_BLOCKED")
        return run, manifest, records, plan

    def _restore_acquire_lock(self, owner_id, run_id, expected_plan, operation_id, plan):
        """Create the owner restore lock, then the single-use operation record (lock released if that fails)."""
        operation_key = hashlib.sha256((owner_id + "|" + operation_id).encode("utf-8")).hexdigest()
        lock_ref = self.db.collection(RESTORE_LOCK_COLLECTION).document(owner_id)
        operation_ref = self.db.collection(RESTORE_OPERATION_COLLECTION).document(operation_key)
        lock_data = {"owner_id": owner_id, "operation_id": operation_id, "run_id": run_id,
                     "plan_sha256": expected_plan, "created_at": _now(), "status": "running"}
        try:
            lock_ref.create(lock_data)
        except Exception as error:
            raise IdentityError("이미 복구 작업 중이거나 이전 작업의 잠금이 남아 있습니다. 운영자 확인이 필요합니다.",
                                409, "RESTORE_IN_PROGRESS") from error
        try:
            operation_ref.create({**lock_data, "counts": plan, "restored_documents": 0,
                                  "restored_media": 0})
        except Exception as error:
            try:
                lock_ref.delete()
            except Exception:
                pass
            raise IdentityError("이 복구 확인 번호는 이미 사용되었습니다.", 409, "RESTORE_OPERATION_REPLAY") from error
        return lock_ref, operation_ref

    def _restore_roll_back_created(self, created_docs, created_media, state_tracker, rollback_ok):
        """Undo, newest first, only what this restore created; rollback_ok turns False on any unverified step."""
        state_bucket = self._media_bucket()
        for ident, update_time in reversed(state_tracker["docs"]):
            try:
                if update_time is None:
                    raise ValueError("missing document update_time")
                ref = self.db.collection("serverGameStates").document(ident)
                ref.delete(option=self.db.write_option(last_update_time=update_time))
                if ref.get().exists:
                    raise ValueError("document rollback could not be verified")
            except Exception:
                rollback_ok = False
        for path, generation in reversed(state_tracker["objects"]):
            try:
                blob = state_bucket.blob(path)
                if blob.exists():
                    blob.delete(if_generation_match=generation)
                if blob.exists():
                    raise ValueError("object rollback could not be verified")
            except Exception:
                rollback_ok = False
        for collection, ident, update_time in reversed(created_docs):
            try:
                if update_time is None:
                    raise ValueError("missing document update_time")
                ref = self.db.collection(collection).document(ident)
                ref.delete(option=self.db.write_option(last_update_time=update_time))
                if ref.get().exists:
                    raise ValueError("document rollback could not be verified")
            except Exception:
                rollback_ok = False
        media_bucket = self._media_bucket()
        for path, generation in reversed(created_media):
            try:
                blob = media_bucket.blob(path)
                if blob.exists():
                    blob.delete(if_generation_match=generation)
                if blob.exists():
                    raise ValueError("media rollback could not be verified")
            except Exception:
                rollback_ok = False
        return rollback_ok
