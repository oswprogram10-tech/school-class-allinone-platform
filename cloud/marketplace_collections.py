"""Private-collections (A14) section of the marketplace service, split out as a mixin.

``MarketplaceService`` in ``cloud/marketplace.py`` inherits ``MarketplaceCollectionsMixin``.
Rule: this module never imports ``cloud.marketplace`` (that module imports this one).
"""
import collections
import copy
import hashlib
import re
import uuid
from datetime import datetime, timezone

from .identity import IdentityError
from .marketplace_shared import (COLLECTION_DESCRIPTION_LIMIT, COLLECTION_ITEM_LIMIT,
                                 COLLECTION_KINDS, COLLECTION_NAME_LIMIT, COLLECTION_SCAN_LIMIT,
                                 _iso_text)


class MarketplaceCollectionsMixin:
    """Private-collection methods of ``MarketplaceService``."""

    # ------------------------------------------------ A14 private collections
    @staticmethod
    def _collection_name(value):
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > COLLECTION_NAME_LIMIT:
            raise IdentityError(f"컬렉션 이름은 1~{COLLECTION_NAME_LIMIT}자로 입력해 주세요.",
                                400, "INVALID_COLLECTION_NAME")
        return value.strip()

    @staticmethod
    def _collection_kind(value):
        kind = value if isinstance(value, str) and value else "folder"
        if kind not in COLLECTION_KINDS:
            raise IdentityError("컬렉션 종류를 확인해 주세요.", 400, "INVALID_COLLECTION_KIND")
        return kind

    @staticmethod
    def _collection_description(value):
        if value is None:
            return ""
        if not isinstance(value, str) or len(value.strip()) > COLLECTION_DESCRIPTION_LIMIT:
            raise IdentityError("컬렉션 설명은 300자 이내로 입력해 주세요.", 400, "INVALID_REQUEST")
        return value.strip()

    @staticmethod
    def _collection_id(value):
        collection_id = str(value or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", collection_id):
            raise IdentityError("컬렉션 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        return collection_id

    def _collection_doc(self, teacher_id, collection_id):
        collection_id = self._collection_id(collection_id)
        snap = self.learning.db.collection("teacherCollections").document(collection_id).get()
        doc = snap.to_dict() if snap.exists else None
        if (not doc or doc.get("owner_id") != teacher_id
                or doc.get("status") == "deleted"):
            # Same response for missing and other-owner collections: a teacher
            # cannot use this route to probe another teacher's private folders.
            raise IdentityError("내 컬렉션을 찾을 수 없습니다.", 404, "COLLECTION_NOT_FOUND")
        return doc

    def _owner_collection_items(self, teacher_id):
        rows, truncated = [], False
        for snap in (self.learning.db.collection("teacherCollectionItems")
                     .where("owner_id", "==", teacher_id)
                     .limit(COLLECTION_SCAN_LIMIT).stream()):
            row = snap.to_dict() or {}
            row["id"] = snap.id
            rows.append(row)
        if len(rows) >= COLLECTION_SCAN_LIMIT:
            truncated = True
        rows.sort(key=lambda row: (int(row.get("sort_order", 0) or 0),
                                   _iso_text(row.get("created_at")), row["id"]))
        return rows, truncated

    @staticmethod
    def _collection_summary(doc, items):
        return {
            "id": doc.get("id"),
            "name": doc.get("name", ""),
            "kind": doc.get("kind", "folder"),
            "description": doc.get("description", ""),
            "visibility": "private",
            "item_count": len(items),
            "problem_count": sum(1 for row in items if row.get("type") == "problem"),
            "game_count": sum(1 for row in items if row.get("type") == "game"),
            "created_at": _iso_text(doc.get("created_at")),
            "updated_at": _iso_text(doc.get("updated_at")),
        }

    def list_collections(self, actor):
        teacher_id = self._teacher(actor)
        all_items, truncated = self._owner_collection_items(teacher_id)
        by_collection = collections.defaultdict(list)
        for row in all_items:
            by_collection[row.get("collection_id")].append(row)
        rows = []
        for snap in (self.learning.db.collection("teacherCollections")
                     .where("owner_id", "==", teacher_id).limit(500).stream()):
            doc = snap.to_dict() or {}
            if doc.get("status") == "deleted":
                continue
            doc["id"] = snap.id
            rows.append(self._collection_summary(doc, by_collection.get(snap.id, [])))
        rows.sort(key=lambda row: (row.get("updated_at", ""), row.get("name", "")),
                  reverse=True)
        return {"collections": rows, "truncated": truncated}

    def create_collection(self, actor, payload):
        teacher_id = self._teacher(actor)
        if not isinstance(payload, dict):
            raise IdentityError("컬렉션 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
        name = self._collection_name(payload.get("name"))
        kind = self._collection_kind(payload.get("kind"))
        description = self._collection_description(payload.get("description"))
        wanted = name.casefold()
        for snap in (self.learning.db.collection("teacherCollections")
                     .where("owner_id", "==", teacher_id).limit(500).stream()):
            doc = snap.to_dict() or {}
            if (doc.get("status") != "deleted"
                    and str(doc.get("name", "")).strip().casefold() == wanted):
                raise IdentityError("같은 이름의 컬렉션이 있습니다.", 409,
                                    "DUPLICATE_COLLECTION_NAME")
        collection_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc)
        doc = {
            "id": collection_id, "owner_id": teacher_id, "name": name, "kind": kind,
            "description": description, "status": "active", "visibility": "private",
            "item_count": 0, "created_at": now, "updated_at": now,
        }
        self.learning.db.collection("teacherCollections").document(collection_id).create(doc)
        self.learning._create_audit(teacher_id, "marketplace_collection_create",
                                    "teacher_collection", collection_id,
                                    {"name": name, "kind": kind})
        return self._collection_summary(doc, [])

    def update_collection(self, actor, collection_id, payload):
        teacher_id = self._teacher(actor)
        current = self._collection_doc(teacher_id, collection_id)
        if not isinstance(payload, dict):
            raise IdentityError("컬렉션 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
        changes = {}
        if "name" in payload:
            changes["name"] = self._collection_name(payload.get("name"))
        if "kind" in payload:
            changes["kind"] = self._collection_kind(payload.get("kind"))
        if "description" in payload:
            changes["description"] = self._collection_description(payload.get("description"))
        if not changes:
            raise IdentityError("변경할 컬렉션 정보를 선택해 주세요.", 400, "INVALID_REQUEST")
        if "name" in changes:
            wanted = changes["name"].casefold()
            for snap in (self.learning.db.collection("teacherCollections")
                         .where("owner_id", "==", teacher_id).limit(500).stream()):
                doc = snap.to_dict() or {}
                if (snap.id != current["id"] and doc.get("status") != "deleted"
                        and str(doc.get("name", "")).strip().casefold() == wanted):
                    raise IdentityError("같은 이름의 컬렉션이 있습니다.", 409,
                                        "DUPLICATE_COLLECTION_NAME")
        changes["updated_at"] = datetime.now(timezone.utc)
        self.learning.db.collection("teacherCollections").document(
            current["id"]).update(changes)
        self.learning._create_audit(teacher_id, "marketplace_collection_update",
                                    "teacher_collection", current["id"],
                                    {"fields": sorted(key for key in changes if key != "updated_at")})
        all_items, _ = self._owner_collection_items(teacher_id)
        items = [row for row in all_items if row.get("collection_id") == current["id"]]
        return self._collection_summary({**current, **changes}, items)

    def delete_collection(self, actor, collection_id):
        teacher_id = self._teacher(actor)
        current = self._collection_doc(teacher_id, collection_id)
        all_items, _ = self._owner_collection_items(teacher_id)
        items = [row for row in all_items if row.get("collection_id") == current["id"]]
        for start in range(0, len(items), 400):
            batch = self.learning.db.batch()
            for row in items[start:start + 400]:
                batch.delete(self.learning.db.collection("teacherCollectionItems")
                             .document(row["id"]))
            batch.commit()
        self.learning.db.collection("teacherCollections").document(
            current["id"]).update({"status": "deleted",
                                   "updated_at": datetime.now(timezone.utc)})
        self.learning._create_audit(teacher_id, "marketplace_collection_delete",
                                    "teacher_collection", current["id"],
                                    {"name": current.get("name", ""), "item_count": len(items)})
        return {"id": current["id"], "deleted": True, "removed_items": len(items)}

    def _resolve_collection_source(self, actor, share_type, share_id):
        share_id = str(share_id or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", share_id):
            raise IdentityError("공유 자료 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        if share_type == "problem":
            share = self._problem_share_doc(share_id)
            if not share:
                raise IdentityError("게시 중인 문항을 찾을 수 없습니다.", 404,
                                    "SHARED_PROBLEM_NOT_FOUND")
            return "problem", share, self._fit(share, "problem"), {
                "title": share.get("title", ""), "version": share.get("version", ""),
                "content_sha256": share.get("content_sha256", ""),
                "published_at": _iso_text(share.get("published_at") or share.get("updated_at")),
                "subject": share.get("subject", ""), "grade_band": share.get("grade_band", ""),
            }
        if share_type != "game":
            raise IdentityError("컬렉션에는 문항과 게임만 담을 수 있습니다.", 400,
                                "INVALID_COLLECTION_ITEM_TYPE")
        share = self._game_share_doc(actor, share_id)
        if share:
            return "game_static", share, self._fit(share, "game"), {
                "title": share.get("title", ""), "version": share.get("version", ""),
                "content_sha256": share.get("package_hash", ""),
                "published_at": _iso_text(share.get("published_at") or share.get("updated_at")),
                "subject": share.get("subject", ""), "grade_band": share.get("grade_band", ""),
                "runtime": "static",
            }
        raw_snap = self.games.db.collection("gameShares").document(share_id).get()
        raw = raw_snap.to_dict() if raw_snap.exists else None
        if raw:
            if raw.get("status") != "published":
                raise IdentityError("철회된 공유 게임은 새로 담을 수 없습니다.", 409,
                                    "SHARED_GAME_WITHDRAWN")
            raise IdentityError("승인이 철회되었거나 변경된 공유 게임은 담을 수 없습니다.", 409,
                                "SHARED_GAME_APPROVAL_REVOKED")
        service = self._server_game_service()
        if service is not None:
            try:
                record = service.marketplace_share_record(actor, share_id)
            except IdentityError:
                record = None
            if record:
                doc, metadata = record["submission"], record["share"]
                share = {**doc, **metadata, "source_type": "approved_server_submission"}
                return "game_server", share, self._fit(share, "game"), {
                    "title": doc.get("title", ""), "version": doc.get("version", ""),
                    "content_sha256": doc.get("package_hash", ""),
                    "published_at": _iso_text(metadata.get("published_at")),
                    "subject": metadata.get("subject", ""),
                    "grade_band": metadata.get("grade_band", ""), "runtime": "server",
                }
        raise IdentityError("게시 중인 게임을 찾을 수 없습니다.", 404, "SHARED_GAME_NOT_FOUND")

    def _collection_item_state(self, actor, item):
        """Revalidate the live source without reading or serving its package."""
        source_kind = item.get("source_kind")
        share_id = item.get("share_id", "")
        state = {"available": False, "status": "not_found", "reason": "not_found",
                 "current_version": "", "current_sha256": ""}
        if source_kind == "problem":
            share = self._problem_share_doc(share_id)
            if share:
                state.update(available=True, status="available", reason="",
                             current_version=share.get("version", ""),
                             current_sha256=share.get("content_sha256", ""))
            else:
                raw_snap = self.learning.db.collection("problemShares").document(share_id).get()
                raw = raw_snap.to_dict() if raw_snap.exists else None
                if raw:
                    state.update(status="withdrawn", reason="withdrawn")
            fit = self._fit(share, "problem") if share else None
        elif source_kind == "game_static":
            share = self._game_share_doc(actor, share_id)
            if share:
                state.update(available=True, status="available", reason="",
                             current_version=share.get("version", ""),
                             current_sha256=share.get("package_hash", ""))
            else:
                raw_snap = self.games.db.collection("gameShares").document(share_id).get()
                raw = raw_snap.to_dict() if raw_snap.exists else None
                if raw:
                    if raw.get("status") != "published":
                        state.update(status="withdrawn", reason="withdrawn")
                    else:
                        state.update(status="approval_revoked", reason="approval_revoked")
            fit = self._fit(share, "game") if share else None
        elif source_kind == "game_server":
            service = self._server_game_service()
            share = None
            if service is not None:
                try:
                    record = service.marketplace_share_record(actor, share_id)
                except IdentityError:
                    record = None
                if record:
                    share = {**record["submission"], **record["share"],
                             "source_type": "approved_server_submission"}
            if share:
                state.update(available=True, status="available", reason="",
                             current_version=share.get("version", ""),
                             current_sha256=share.get("package_hash", ""))
            else:
                raw_snap = self.games.db.collection("serverGameSubmissions").document(share_id).get()
                raw = raw_snap.to_dict() if raw_snap.exists else None
                if raw:
                    meta = raw.get("marketplace_share") or {}
                    if meta.get("status") == "withdrawn":
                        state.update(status="withdrawn", reason="withdrawn")
                    else:
                        state.update(status="approval_revoked", reason="approval_revoked")
            fit = self._fit(share, "game") if share else None
        else:
            fit = None
        state["version_changed"] = bool(
            state["available"] and item.get("version")
            and (item.get("version") != state["current_version"]
                 or (item.get("content_sha256")
                     and item.get("content_sha256") != state["current_sha256"])))
        return state, fit

    def get_collection(self, actor, collection_id):
        teacher_id = self._teacher(actor)
        current = self._collection_doc(teacher_id, collection_id)
        all_items, truncated = self._owner_collection_items(teacher_id)
        items = [row for row in all_items if row.get("collection_id") == current["id"]]
        result = []
        for row in items:
            state, live_fit = self._collection_item_state(actor, row)
            stored_fit = row.get("fit") if isinstance(row.get("fit"), dict) else {}
            result.append({
                "id": row["id"],
                "type": row.get("type", "problem"),
                "source_kind": row.get("source_kind", ""),
                "share_id": row.get("share_id", ""),
                "title": row.get("title", ""),
                "version": row.get("version", ""),
                "content_sha256": row.get("content_sha256", ""),
                "published_at": _iso_text(row.get("published_at")),
                "added_at": _iso_text(row.get("created_at")),
                "sort_order": int(row.get("sort_order", 0) or 0),
                "available": state["available"],
                "availability": state,
                "version_changed": state["version_changed"],
                "fit": live_fit if state["available"] and live_fit is not None else stored_fit,
                "fit_stale": bool(state["available"] and stored_fit and live_fit != stored_fit),
            })
        return {
            **self._collection_summary(current, items),
            "items": result,
            "truncated": truncated,
            "source_policy": ("컬렉션은 게시 자료의 참조만 보관합니다. 철회·승인 취소·삭제된 "
                              "자료는 표시만 남고, 상세·복사·배정은 원본 권한 검사를 다시 통과해야 합니다."),
        }

    def add_collection_item(self, actor, collection_id, payload):
        teacher_id = self._teacher(actor)
        current = self._collection_doc(teacher_id, collection_id)
        if not isinstance(payload, dict):
            raise IdentityError("담을 자료를 확인해 주세요.", 400, "INVALID_REQUEST")
        share_type = payload.get("type")
        share_id = str(payload.get("id") or "")
        source_kind, share, fit, snapshot = self._resolve_collection_source(
            actor, share_type, share_id)
        item_id = hashlib.sha256(
            f"{teacher_id}:{current['id']}:{source_kind}:{share_id}".encode("utf-8")).hexdigest()[:32]
        item_ref = self.learning.db.collection("teacherCollectionItems").document(item_id)
        collection_ref = self.learning.db.collection("teacherCollections").document(current["id"])
        now = datetime.now(timezone.utc)
        db = self.learning.db
        outcome = {}

        @self.learning.identity._transactional
        def persist(transaction):
            collection_snap = collection_ref.get(transaction=transaction)
            collection = collection_snap.to_dict() if collection_snap.exists else None
            if (not collection or collection.get("owner_id") != teacher_id
                    or collection.get("status") == "deleted"):
                raise IdentityError("내 컬렉션을 찾을 수 없습니다.", 404, "COLLECTION_NOT_FOUND")
            existing_snap = item_ref.get(transaction=transaction)
            if existing_snap.exists:
                outcome.update(item=existing_snap.to_dict() or {}, already_added=True)
                return
            count = int(collection.get("item_count", 0) or 0)
            if count >= COLLECTION_ITEM_LIMIT:
                raise IdentityError(f"컬렉션에는 {COLLECTION_ITEM_LIMIT}개까지 담을 수 있습니다.",
                                    409, "COLLECTION_ITEM_LIMIT")
            transaction.create(item_ref, {
                "id": item_id, "owner_id": teacher_id, "collection_id": current["id"],
                "type": share_type, "source_kind": source_kind, "share_id": share_id,
                "title": snapshot["title"], "version": snapshot["version"],
                "content_sha256": snapshot["content_sha256"],
                "published_at": snapshot["published_at"],
                "subject": snapshot["subject"], "grade_band": snapshot["grade_band"],
                "runtime": snapshot.get("runtime", "static" if share_type == "game" else ""),
                "fit": copy.deepcopy(fit),
                "sort_order": count, "created_at": now, "updated_at": now,
            })
            transaction.update(collection_ref, {
                "item_count": count + 1, "updated_at": now})
            outcome.update(item={**{
                "id": item_id, "owner_id": teacher_id, "collection_id": current["id"],
                "type": share_type, "source_kind": source_kind, "share_id": share_id,
                "title": snapshot["title"], "version": snapshot["version"],
                "content_sha256": snapshot["content_sha256"],
                "published_at": snapshot["published_at"], "fit": fit,
                "sort_order": count, "created_at": now, "updated_at": now,
            }}, already_added=False)

        persist(db.transaction())
        if not outcome.get("already_added"):
            self._record_usage(teacher_id, share_type, share_id, "collection_add",
                               owner_id=share.get("owner_id"))
            self.learning._create_audit(teacher_id, "marketplace_collection_item_add",
                                        "teacher_collection", current["id"],
                                        {"share_type": share_type, "share_id": share_id,
                                         "source_kind": source_kind})
        return {"item": outcome.get("item", {}), "already_added": bool(outcome.get("already_added"))}

    def remove_collection_item(self, actor, collection_id, payload):
        teacher_id = self._teacher(actor)
        current = self._collection_doc(teacher_id, collection_id)
        if not isinstance(payload, dict):
            raise IdentityError("뺄 자료를 확인해 주세요.", 400, "INVALID_REQUEST")
        item_id = str(payload.get("item_id") or "")
        if not re.fullmatch(r"[0-9a-f]{32}", item_id):
            raise IdentityError("컬렉션 항목 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        item_ref = self.learning.db.collection("teacherCollectionItems").document(item_id)
        collection_ref = self.learning.db.collection("teacherCollections").document(current["id"])
        db = self.learning.db
        now = datetime.now(timezone.utc)

        @self.learning.identity._transactional
        def persist(transaction):
            collection_snap = collection_ref.get(transaction=transaction)
            collection = collection_snap.to_dict() if collection_snap.exists else None
            if (not collection or collection.get("owner_id") != teacher_id
                    or collection.get("status") == "deleted"):
                raise IdentityError("내 컬렉션을 찾을 수 없습니다.", 404, "COLLECTION_NOT_FOUND")
            item_snap = item_ref.get(transaction=transaction)
            item = item_snap.to_dict() if item_snap.exists else None
            if (not item or item.get("owner_id") != teacher_id
                    or item.get("collection_id") != current["id"]):
                raise IdentityError("컬렉션 항목을 찾을 수 없습니다.", 404,
                                    "COLLECTION_ITEM_NOT_FOUND")
            transaction.delete(item_ref)
            transaction.update(collection_ref, {
                "item_count": max(0, int(collection.get("item_count", 1) or 1) - 1),
                "updated_at": now})
            return item

        item = persist(db.transaction())
        self.learning._create_audit(teacher_id, "marketplace_collection_item_remove",
                                    "teacher_collection", current["id"],
                                    {"share_type": item.get("type"),
                                     "share_id": item.get("share_id")})
        return {"id": item_id, "removed": True}

    def reorder_collection_items(self, actor, collection_id, payload):
        teacher_id = self._teacher(actor)
        current = self._collection_doc(teacher_id, collection_id)
        if not isinstance(payload, dict):
            raise IdentityError("정렬 순서를 확인해 주세요.", 400, "INVALID_REQUEST")
        item_ids = payload.get("item_ids")
        if (not isinstance(item_ids, list) or not item_ids
                or len(item_ids) > COLLECTION_ITEM_LIMIT
                or any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{32}", value)
                       for value in item_ids)
                or len(set(item_ids)) != len(item_ids)):
            raise IdentityError("정렬할 컬렉션 항목을 확인해 주세요.", 400, "INVALID_REQUEST")
        all_items, _ = self._owner_collection_items(teacher_id)
        items = {row["id"]: row for row in all_items
                 if row.get("collection_id") == current["id"]}
        if set(item_ids) != set(items):
            raise IdentityError("현재 컬렉션의 모든 항목을 한 번씩 지정해 주세요.", 409,
                                "COLLECTION_ORDER_MISMATCH")
        now = datetime.now(timezone.utc)
        batch = self.learning.db.batch()
        for order, item_id in enumerate(item_ids):
            batch.update(self.learning.db.collection("teacherCollectionItems")
                         .document(item_id), {"sort_order": order, "updated_at": now})
        batch.update(self.learning.db.collection("teacherCollections")
                     .document(current["id"]), {"updated_at": now})
        batch.commit()
        self.learning._create_audit(teacher_id, "marketplace_collection_reorder",
                                    "teacher_collection", current["id"],
                                    {"item_count": len(item_ids)})
        return self.get_collection(actor, current["id"])
