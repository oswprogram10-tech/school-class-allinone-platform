"""Popularity and operator-picks sections of the marketplace service, split out as a mixin.

``MarketplaceService`` in ``cloud/marketplace.py`` inherits ``MarketplaceRankingMixin``.
Rule: this module never imports ``cloud.marketplace`` (that module imports this one).
"""
import logging
import re

from .identity import IdentityError
from .marketplace_popular import (POPULAR_LIMIT, POPULAR_MIN_TEACHERS, WINDOW_DAYS,
                                  MarketplacePopularStore, as_datetime, mix_popular)
from .marketplace_shared import _iso_text


class MarketplaceRankingMixin:
    """Popularity and operator-picks methods of ``MarketplaceService``."""

    # ------------------------------------------------------------ popularity (MKPOP)
    @property
    def _popular_store(self):
        if self._popular_store_value is None:
            self._popular_store_value = MarketplacePopularStore(
                self.learning.db, lambda: self._clock())
        return self._popular_store_value

    def _usage_owner(self, kind, share_id):
        """Owner of a published share, read only to keep owners' own use out of the records."""
        try:
            if kind == "problem":
                return (self._problem_share_doc(share_id) or {}).get("owner_id")
            if kind == "game":
                snap = self.games.db.collection("gameShares").document(share_id).get()
                if snap.exists:
                    return (snap.to_dict() or {}).get("owner_id")
                snap = self.learning.db.collection("serverGameSubmissions").document(share_id).get()
                return (snap.to_dict() or {}).get("owner_id") if snap.exists else None
        except Exception:
            return None
        return None

    def _record_usage(self, teacher_id, kind, share_id, action, owner_id=None):
        """Remember a teacher's use. A failure never touches the request that triggered it."""
        try:
            if owner_id is None:
                owner_id = self._usage_owner(kind, share_id)
            self._popular_store.record_usage(kind, share_id, teacher_id, action, owner_id=owner_id)
        except Exception:
            logging.getLogger("cloud.marketplace").warning("marketplace_usage_failed")

    def _visible_row(self, actor, teacher_id, kind, share_id):
        """The search row and share of a material other teachers can currently see, else None.

        Uses the same published/current conditions and row builders as search and item.
        A material whose review is rejected or revoked is not shown either.
        """
        share_id = str(share_id or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", share_id):
            return None
        row = share = None
        if kind == "problem":
            share = self._problem_share_doc(share_id)
            if share:
                row = self._problem_row(teacher_id, share_id, share)
                row["question_type"] = (row.get("question_type")
                                        or self._problem_question_type(share))
                row.update(self._payment_info(actor, "problem", share_id, share,
                                              row.get("owner_id")))
        elif kind == "game":
            builtin_id = self._builtin_game_id(share_id)
            if builtin_id:
                row = self._builtin_row(builtin_id, set(self.games.builtin_library_ids(actor)))
                share = self._builtin_share(builtin_id)
            else:
                share = self._game_share_doc(actor, share_id)
                if share:
                    row = self._game_row(teacher_id, share_id, share)
                else:
                    service = self._server_game_service()
                    if service is not None:
                        snap = service.db.collection("serverGameSubmissions").document(share_id).get()
                        doc = snap.to_dict() if snap.exists else None
                        if doc and doc.get("marketplace_shared") is True:
                            share = self._server_share_view(service, snap.id, doc)
                            if share.get("_share_current"):
                                row = self._server_game_row(teacher_id, share_id, share)
                            else:
                                share = None
                if row is not None and share is not None and row.get("runtime") != "builtin":
                    row.update(self._payment_info(actor, "game", share_id, share,
                                                  row.get("owner_id")))
        elif kind == "game_content":
            snap = self.learning.db.collection("gameContentShares").document(share_id).get()
            share = snap.to_dict() if snap.exists else None
            if share and share.get("status") == "published":
                row = self._game_content_row(teacher_id, share_id, share)
            else:
                share = None
        elif kind == "class_material" and self.class_materials is not None:
            snap = self.class_materials.db.collection("classMaterials").document(share_id).get()
            share = snap.to_dict() if snap.exists else None
            if (share and share.get("review_status") == "approved"
                    and self.class_materials._security_current(share)):
                row = self.class_materials._sanitize_summary(share)
            else:
                share = None
        if row is None or share is None:
            return None
        review = (row.get("fit") or {}).get("review") or {}
        if review.get("status") in {"rejected", "revoked"}:
            return None
        return row, share

    @staticmethod
    def _source_label(row):
        return ("생각쑥쑥 기본 제공"
                if row.get("runtime") == "builtin" or row.get("source_type") == "builtin"
                else "선생님 공유")

    def popular(self, actor):
        """Ten popular materials; every row carries ``cover`` (one batched read)."""
        result = self._popular(actor)
        self._with_covers(result["items"])
        return result

    def _popular(self, actor):
        """Ten popular materials: automatic ranking mixed with the operator's picks."""
        teacher_id = self._teacher(actor)
        now = self._clock()
        computed_at, counts = self._popular_store.counts(now)
        rows = {}

        def visible(kind, share_id):
            key = (kind, share_id)
            if key not in rows:
                rows[key] = self._visible_row(actor, teacher_id, kind, share_id)
            return rows[key]

        auto = []
        for entry in counts:
            if len(auto) >= POPULAR_LIMIT:
                break
            if (type(entry.get("teachers")) is not int
                    or entry["teachers"] < POPULAR_MIN_TEACHERS):
                continue
            if visible(entry.get("kind"), entry.get("share_id")) is not None:
                auto.append({"kind": entry["kind"], "share_id": entry["share_id"],
                             "teachers": entry["teachers"]})
        featured = [{"kind": doc["kind"], "share_id": doc["share_id"]}
                    for doc in self._popular_store.featured_docs()
                    if self._popular_store.featured_active(doc, now)
                    and visible(doc["kind"], doc["share_id"]) is not None]
        items = []
        for entry in mix_popular(auto, featured, POPULAR_LIMIT):
            row = dict(visible(entry["kind"], entry["share_id"])[0])
            row["popular"] = {"rank": entry["rank"], "teachers": entry["teachers"],
                              "featured": entry["featured"]}
            row["source_label"] = self._source_label(row)
            items.append(row)
        return {"items": items, "computed_at": _iso_text(computed_at), "count": len(items)}

    def _search_popular(self, actor, teacher_id, raw_cursor, page_size, accepts):
        """sort=popular: materials used by at least one teacher in the last 30 days."""
        offset = 0
        if raw_cursor:
            text = str(raw_cursor)
            if not re.fullmatch(r"p:[0-9]{1,6}", text):
                raise IdentityError("페이지 위치를 확인해 주세요.", 400, "INVALID_REQUEST")
            offset = int(text[2:])
        _, counts = self._popular_store.counts(self._clock())
        matched, skipped, has_more = [], 0, False
        for entry in counts:
            if type(entry.get("teachers")) is not int or entry["teachers"] < 1:
                continue
            found = self._visible_row(actor, teacher_id, entry.get("kind"), entry.get("share_id"))
            if found is None or not accepts(entry["kind"], found[0], found[1]):
                continue
            if skipped < offset:
                skipped += 1
                continue
            if len(matched) >= page_size:
                has_more = True
                break
            row = dict(found[0])
            row["popular"] = {"teachers": entry["teachers"]}
            matched.append(row)
        return {"items": matched, "next_cursor": f"p:{offset + page_size}" if has_more else None,
                "page_size": page_size, "popular_window_days": WINDOW_DAYS}

    # --------------------------------------------------- operator picks (reviewers only)
    @staticmethod
    def _featured_input(payload):
        if not isinstance(payload, dict):
            raise IdentityError("추천 자료를 확인해 주세요.", 400, "INVALID_REQUEST")
        kind, share_id = payload.get("kind"), payload.get("share_id")
        if kind not in {"problem", "game", "class_material", "game_content"} or not (
                isinstance(share_id, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,200}", share_id)):
            raise IdentityError("추천 자료 종류와 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        return kind, share_id

    def _reviewer_teacher_id(self, actor):
        """Reviewer check first (403 for anyone else); then the teacher id for row building."""
        self.games._reviewer_uid(actor)
        try:
            return self._teacher(actor)
        except IdentityError:
            return ""

    def featured_list(self, actor):
        teacher_id = self._reviewer_teacher_id(actor)
        now = self._clock()
        items = []
        for doc in self._popular_store.featured_docs():
            found = self._visible_row(actor, teacher_id, doc["kind"], doc["share_id"])
            ends = as_datetime(doc.get("ends_at"))
            items.append({
                "kind": doc["kind"], "share_id": doc["share_id"],
                "order": doc.get("order") if type(doc.get("order")) is int else 0,
                "ends_at": _iso_text(ends) if ends else None,
                "expired": not self._popular_store.featured_active(doc, now),
                "title": (found[0].get("title", "") if found else ""),
                "visible": found is not None,
                "added_at": _iso_text(doc.get("added_at")),
                "updated_at": _iso_text(doc.get("updated_at")),
            })
        return {"items": items, "count": len(items)}

    def featured_save(self, actor, payload):
        reviewer_uid = self.games._reviewer_uid(actor)
        teacher_id = self._reviewer_teacher_id(actor)
        kind, share_id = self._featured_input(payload)
        now = self._clock()
        store = self._popular_store
        existing = store.featured_get(kind, share_id)
        order = payload.get("order")
        if order is not None and (type(order) is not int or not 0 <= order <= 9999):
            raise IdentityError("추천 순서는 0에서 9999 사이의 정수여야 합니다.", 400, "INVALID_REQUEST")
        ends_at = as_datetime(existing.get("ends_at")) if existing else None
        if "ends_at" in payload:
            raw = payload.get("ends_at")
            if raw is None:
                ends_at = None
            else:
                ends_at = as_datetime(raw)
                if ends_at is None:
                    raise IdentityError("끝나는 시각을 확인해 주세요.", 400, "INVALID_REQUEST")
                if ends_at <= now:
                    raise IdentityError("끝나는 시각은 지금보다 뒤여야 합니다.", 400,
                                        "FEATURED_ENDS_AT_PAST")
        if self._visible_row(actor, teacher_id, kind, share_id) is None:
            raise IdentityError("추천할 자료를 찾을 수 없습니다.", 404, "MARKETPLACE_ITEM_NOT_FOUND")
        if order is None:
            order = (existing.get("order") if existing and type(existing.get("order")) is int
                     else max([d["order"] for d in store.featured_docs()
                               if type(d.get("order")) is int] or [-1]) + 1)
        doc = {"kind": kind, "share_id": share_id, "order": order, "ends_at": ends_at,
               "added_by": (existing or {}).get("added_by") or reviewer_uid,
               "added_at": (existing or {}).get("added_at") or now, "updated_at": now}
        store.featured_set(doc)
        store.audit("marketplace_featured_update" if existing else "marketplace_featured_add",
                    kind, share_id, reviewer_uid, now)
        return {"kind": kind, "share_id": share_id, "order": order,
                "ends_at": _iso_text(ends_at) if ends_at else None, "updated": bool(existing)}

    def featured_remove(self, actor, payload):
        reviewer_uid = self.games._reviewer_uid(actor)
        kind, share_id = self._featured_input(payload)
        store = self._popular_store
        if store.featured_get(kind, share_id) is None:
            raise IdentityError("추천 목록에 없는 자료입니다.", 404, "FEATURED_NOT_FOUND")
        store.featured_delete(kind, share_id)
        store.audit("marketplace_featured_remove", kind, share_id, reviewer_uid, self._clock())
        return {"kind": kind, "share_id": share_id, "removed": True}
