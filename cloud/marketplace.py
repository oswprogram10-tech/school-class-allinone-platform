"""Unified marketplace search, detail and file-download layer.

Reuses the existing problem-share and game-share contracts. This module never
creates a new storage system: it reads the already-published snapshots, enforces
teacher session / publish state / approval binding on every request, and serves
verified file bytes without exposing internal storage paths.
"""
import logging
import re
from datetime import datetime, timezone

from urllib.parse import parse_qs, urlsplit

from .identity import IdentityError
from .marketplace_collections import MarketplaceCollectionsMixin
from .marketplace_copy import MarketplaceCopyMixin
from .marketplace_covers import MarketplaceCovers, MemoryBlobStore
from .marketplace_detail import MarketplaceDetailMixin
from .marketplace_fit import MarketplaceFitMixin
from .marketplace_payments import (has_active_entitlement, require_marketplace_access,
                                   test_price_krw)
from .marketplace_ranking import MarketplaceRankingMixin
from .marketplace_reports import MarketplaceReportsMixin
from .marketplace_search import MarketplaceSearchMixin

from .marketplace_shared import (BUILTIN_GAME_VERSION, COLLECTION_DESCRIPTION_LIMIT,
                                 COLLECTION_ITEM_LIMIT, COLLECTION_KINDS, COLLECTION_NAME_LIMIT,
                                 COLLECTION_SCAN_LIMIT, COPY_JOB_KEY_PATTERN,
                                 COPY_JOB_PENDING_STALE_SECONDS, DEFAULT_PAGE_SIZE,
                                 DURATION_FILTERS, MAX_SCAN_PER_REQUEST, PAGE_SIZES, READY_SOURCES,
                                 REVIEW_FILTERS, _SHARE_TEXT_LIMIT, _duration_bucket,
                                 _game_assignment_visible, _iso_text, _metadata_minutes,
                                 _metadata_text_list, normalize_search_text,
                                 search_blob_from_fields, shared_game_storage_prefix)


class MarketplaceService(MarketplaceFitMixin, MarketplaceSearchMixin, MarketplaceRankingMixin,
                         MarketplaceDetailMixin, MarketplaceReportsMixin,
                         MarketplaceCollectionsMixin, MarketplaceCopyMixin):
    """Read-only unified view over existing published shares."""

    def __init__(self, learning_service, game_service, server_game_service=None,
                 payment_service=None, class_materials_service=None, cover_storage=None):
        self.learning = learning_service
        self.games = game_service
        self._server_games = server_game_service
        self.payment_service = payment_service
        self.class_materials = class_materials_service
        self._clock = lambda: datetime.now(timezone.utc)  # tests may replace it
        self._popular_store_value = None
        self._cover_storage = cover_storage
        self._covers_value = None
        # GAME-S1 game content shares need no service here: search and item read the
        # gameContentShares collection directly (public fields only), and a report uses
        # cloud.game_content_shares.report_share, the same rules as the app API.

    def _server_game_service(self):
        if self._server_games is None:
            return None
        return self._server_games() if callable(self._server_games) else self._server_games

    # ---------------------------------------------------------------- helpers
    def _teacher(self, actor):
        teacher_id = self.learning._teacher(actor)  # same guard as both share services
        return teacher_id

    # ------------------------------------------------------------ covers (MKCOVER)
    @property
    def covers(self):
        """Cover documents and bytes. Bytes live in the marketplace materials' bucket when present."""
        if self._covers_value is None:
            storage = self._cover_storage or self.class_materials or MemoryBlobStore()
            self._cover_storage = storage
            self._covers_value = MarketplaceCovers(self.learning.db, storage, self,
                                                   lambda: self._clock())
        return self._covers_value

    def _cover_owner(self, kind, share_id):
        """Owner id of a material that is currently shared (or, for class materials, not withdrawn).

        None when the material does not exist or is not in a shared state. Only used to decide
        who may change a cover; it never reaches a response.
        """
        try:
            share_id = str(share_id or "")
            if kind == "problem":
                return (self._problem_share_doc(share_id) or {}).get("owner_id")
            if kind == "game":
                share = self._game_share_doc(None, share_id)
                if share:
                    return share.get("owner_id")
                service = self._server_game_service()
                if service is not None:
                    snap = service.db.collection("serverGameSubmissions").document(share_id).get()
                    doc = snap.to_dict() if snap.exists else None
                    if doc and doc.get("marketplace_shared") is True:
                        return doc.get("owner_id")
                return None
            if kind == "game_content":
                if not re.fullmatch(r"[0-9a-f]{64}", share_id):
                    return None
                snap = self.learning.db.collection("gameContentShares").document(share_id).get()
                share = snap.to_dict() if snap.exists else None
                return share.get("owner_id") if share and share.get("status") == "published" else None
            if kind == "class_material" and self.class_materials is not None:
                snap = self.class_materials.db.collection("classMaterials").document(share_id).get()
                share = snap.to_dict() if snap.exists else None
                if share and share.get("review_status") != "withdrawn":
                    return share.get("owner_id")
        except IdentityError:
            raise
        except Exception:
            return None
        return None

    def _with_covers(self, rows):
        if getattr(self.learning, "db", None) is None:
            for row in rows:
                if isinstance(row, dict):
                    row["cover"] = None
            return rows
        try:
            self.covers.attach(rows)
        except Exception:
            logging.getLogger(__name__).warning("marketplace_cover_lookup_failed")
        return rows

    def cover_save(self, actor, payload):
        return self.covers.save(actor, payload)

    def cover_read(self, actor, kind, share_id):
        return self.covers.read(actor, kind, share_id)

    def cover_remove(self, actor, payload):
        return self.covers.remove_by_reviewer(actor, payload)

    def covers_mine(self, actor):
        return self.covers.mine(actor)

    def _payment_info(self, actor, kind, share_id, share, owner_id=None):
        teacher_id = self._teacher(actor)
        owner = owner_id or (share.get("owner_id") if isinstance(share, dict) else None)
        if self.payment_service is not None:
            return self.payment_service.access_info(actor, kind, share_id, share, owner)
        price = test_price_krw(share)
        if price is None:
            return {"payment_required": False, "can_access": True,
                    "purchase_available": False, "price_krw": None,
                    "payment_status": "free"}
        entitled = owner == teacher_id or has_active_entitlement(
            self.learning.db, teacher_id, kind, share_id)
        return {"payment_required": owner != teacher_id, "can_access": entitled,
                "purchase_available": False, "price_krw": price,
                "payment_status": "owned" if owner == teacher_id else
                "purchased" if entitled else "test_purchase_required"}

    def _require_share_access(self, actor, kind, share_id):
        teacher_id = self._teacher(actor)
        share = None
        if kind == "problem":
            share = self._problem_share_doc(share_id)
        elif kind == "game":
            share = self._game_share_doc(actor, share_id)
            if share is None:
                snap = self.learning.db.collection("serverGameSubmissions").document(share_id).get()
                share = snap.to_dict() if snap.exists else None
        if share is not None:
            require_marketplace_access(self.learning.db, teacher_id, kind, share_id, share)

    def _problem_share_doc(self, share_id):
        snap = self.learning.db.collection("problemShares").document(share_id).get()
        share = snap.to_dict() if snap.exists else None
        if not share or share.get("status") != "published":
            return None
        return share

    def _game_share_doc(self, actor, share_id):
        """Game shares additionally fail closed on revoked approvals."""
        snap = self.games.db.collection("gameShares").document(share_id).get()
        share = snap.to_dict() if snap.exists else None
        if (not share or share.get("status") != "published"
                or not self.games._share_submission_is_current(share)):
            return None
        return share

    # ------------------------------------------------------- built-in games
    @staticmethod
    def _builtin_game_id(share_id):
        from .game_service import builtin_game_from_market_id
        return builtin_game_from_market_id(share_id)

    @staticmethod
    def _builtin_share(game_id):
        from .game_service import BUILTIN_GAMES, BUILTIN_MARKET_INFO, BUILTIN_MARKET_PUBLISHED_AT
        spec = BUILTIN_GAMES[game_id]
        description, category = BUILTIN_MARKET_INFO.get(game_id, ("", ""))
        tags = ["기본 제공"]
        return {"title": spec["title"], "description": description, "category": category,
                "subject": "", "grade_band": "", "unit": "", "tags": tags,
                "review_status": "approved", "source_type": "builtin",
                "published_at": BUILTIN_MARKET_PUBLISHED_AT,
                "search_blob": search_blob_from_fields(spec["title"], description, "", "", "",
                                                       tags, category)}

    def _builtin_row(self, game_id, library):
        from .game_service import BUILTIN_GAMES, builtin_market_id, builtin_play_kind
        share = self._builtin_share(game_id)
        return {
            "type": "game", "id": builtin_market_id(game_id), "builtin_game_id": game_id,
            "title": share["title"], "description": share["description"],
            "subject": "", "grade_band": "", "category": share["category"],
            "tags": list(share["tags"]), "runtime": "builtin",
            "play_kind": builtin_play_kind(BUILTIN_GAMES[game_id]),
            "source_type": "builtin", "ready_to_run": True, "is_published": True,
            "can_download": False, "can_run": True, "not_ready_reason": None,
            "version": BUILTIN_GAME_VERSION, "package_bytes": None, "file_count": None,
            "published_at": share["published_at"], "is_owner": False, "content_sha256": "",
            "fit": self._fit(share, "game"), "in_library": game_id in library,
            "payment_required": False, "can_access": True, "purchase_available": False,
            "price_krw": None, "payment_status": "free",
        }

    @staticmethod
    def _blob(share):
        stored = share.get("search_blob")
        if isinstance(stored, str) and stored:
            return stored
        # Backward-compatible fallback for documents published before the
        # search-field backfill; computed only from existing public metadata.
        tags = share.get("tags") if isinstance(share.get("tags"), list) else []
        return search_blob_from_fields(
            share.get("title", ""), share.get("description", ""), share.get("subject", ""),
            share.get("grade_band", ""), share.get("unit", ""), tags,
            share.get("category", ""))


def dispatch_marketplace_route(handler, path, *, settings, identity_provider,
                               marketplace_provider):
    if not path.startswith("/api/marketplace/"):
        return False
    action = path.removeprefix("/api/marketplace/").strip("/")
    is_get = handler.command in {"GET", "HEAD"}
    parts = action.split("/") if action else []
    report_post = (handler.command == "POST" and len(parts) == 3 and (
        (parts[0] == "problem" and parts[2] == "report")
        or (parts[0] == "game" and parts[2] == "report")
        or (parts[0] == "game_content" and parts[2] == "report")
        or (parts[0] == "reports" and parts[2] == "review")))
    collection_post = (handler.command == "POST" and (
        action in {"collections", "copy-and-assign"}
        or (len(parts) == 2 and parts[0] == "collections")
        or (len(parts) == 3 and parts[0] == "collections"
            and parts[2] in {"delete", "items"})
        or (len(parts) == 4 and parts[0] == "collections" and parts[2] == "items"
            and parts[3] in {"remove", "reorder"})))
    featured_post = handler.command == "POST" and action in {"featured/save", "featured/remove"}
    cover_post = handler.command == "POST" and action in {"cover/save", "cover/remove"}
    payment_post = handler.command == "POST" and action in {
        "price", "payments/orders", "payments/complete", "payments/refund"}
    webhook_post = handler.command == "POST" and action == "webhooks/portone"
    matched = ((is_get and action in {"search", "item", "download", "reports",
                                      "collections", "collection", "payments/config",
                                      "payments/orders", "popular", "featured",
                                      "cover", "covers/mine"})
               or report_post or collection_post or payment_post or webhook_post
               or featured_post or cover_post)
    if not matched:
        return False
    try:
        if (handler.command == "POST" and handler.headers.get("Origin", "")
                and handler.headers.get("Origin", "") != settings.public_origin):
            handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.",
                                    "code": "ORIGIN_REJECTED"})
            return True
        if payment_post and handler.headers.get("Origin", "") != settings.public_origin:
            handler.send_json(403, {"error": "결제 작업은 생각쑥쑥 사이트에서만 요청할 수 있습니다.",
                                    "code": "ORIGIN_REJECTED"})
            return True
        if webhook_post:
            try:
                length = int(handler.headers.get("Content-Length", "0"))
            except (TypeError, ValueError):
                handler.send_json(400, {"error": "웹훅 요청 크기를 확인할 수 없습니다.",
                                        "code": "PORTONE_WEBHOOK_INVALID"})
                return True
            if length <= 0 or length > 256 * 1024 or handler.headers.get("Transfer-Encoding"):
                handler.send_json(413, {"error": "웹훅 요청 크기가 허용 범위를 넘었습니다.",
                                        "code": "REQUEST_TOO_LARGE"})
                return True
            raw_body = handler.rfile.read(length)
            service = marketplace_provider()
            if service.payment_service is None:
                raise IdentityError("결제 서비스가 준비되지 않았습니다.", 503,
                                    "MARKETPLACE_TEST_PAYMENT_DISABLED")
            headers = {key.lower(): value for key, value in handler.headers.items()}
            handler.send_json(200, service.payment_service.handle_webhook(raw_body, headers))
            return True
        actor = identity_provider().session(handler.cookie_value())
        service = marketplace_provider()
        query = parse_qs(urlsplit(handler.path).query)
        if handler.command == "POST":
            # A cover travels as base64 (300KB of webp), the other bodies stay small.
            payload = handler.read_json(max_bytes=512 * 1024 if action == "cover/save" else 64 * 1024)
            if payload is None:
                return True
            if action == "copy-and-assign":
                handler.send_json(200, service.copy_and_assign(actor, payload))
            elif action == "featured/save":
                handler.send_json(200, service.featured_save(actor, payload))
            elif action == "featured/remove":
                handler.send_json(200, service.featured_remove(actor, payload))
            elif action == "cover/save":
                handler.send_json(200, service.cover_save(actor, payload))
            elif action == "cover/remove":
                handler.send_json(200, service.cover_remove(actor, payload))
            elif action == "price":
                handler.send_json(200, service.payment_service.set_price(actor, payload))
            elif action == "payments/orders":
                handler.send_json(200, service.payment_service.create_order(actor, payload))
            elif action == "payments/complete":
                handler.send_json(200, service.payment_service.complete_order(actor, payload))
            elif action == "payments/refund":
                handler.send_json(200, service.payment_service.refund_order(actor, payload))
            elif action == "collections":
                handler.send_json(200, service.create_collection(actor, payload))
            elif len(parts) == 2 and parts[0] == "collections":
                handler.send_json(200, service.update_collection(actor, parts[1], payload))
            elif len(parts) == 3 and parts[0] == "collections" and parts[2] == "delete":
                handler.send_json(200, service.delete_collection(actor, parts[1]))
            elif len(parts) == 3 and parts[0] == "collections" and parts[2] == "items":
                handler.send_json(200, service.add_collection_item(actor, parts[1], payload))
            elif (len(parts) == 4 and parts[0] == "collections"
                  and parts[2] == "items" and parts[3] == "remove"):
                handler.send_json(200, service.remove_collection_item(
                    actor, parts[1], payload))
            elif (len(parts) == 4 and parts[0] == "collections"
                  and parts[2] == "items" and parts[3] == "reorder"):
                handler.send_json(200, service.reorder_collection_items(
                    actor, parts[1], payload))
            elif len(parts) == 3 and parts[0] == "problem" and parts[2] == "report":
                handler.send_json(200, service.report_problem_share(actor, parts[1], payload))
            elif len(parts) == 3 and parts[0] == "game" and parts[2] == "report":
                handler.send_json(200, service.report_game_share(actor, parts[1], payload))
            elif len(parts) == 3 and parts[0] == "game_content" and parts[2] == "report":
                handler.send_json(200, service.report_game_content_share(actor, parts[1], payload))
            elif len(parts) == 3 and parts[0] == "reports" and parts[2] == "review":
                handler.send_json(200, service.review_problem_share_report(actor, parts[1], payload))
            return True
        if action == "search":
            handler.send_json(200, service.search(actor, query))
        elif action == "popular":
            handler.send_json(200, service.popular(actor))
        elif action == "featured":
            handler.send_json(200, service.featured_list(actor))
        elif action == "covers/mine":
            handler.send_json(200, service.covers_mine(actor))
        elif action == "cover":
            result = service.cover_read(actor, query.get("kind", [""])[0], query.get("id", [""])[0])
            handler.reply(200, result["data"], result["content_type"], headers=(
                ("Cache-Control", "private, max-age=86400"),
                ("Content-Disposition", 'inline; filename="' + result["filename"] + '"'),
            ))
        elif action == "reports":
            handler.send_json(200, service.list_problem_share_reports(actor))
        elif action == "collections":
            handler.send_json(200, service.list_collections(actor))
        elif action == "collection":
            handler.send_json(200, service.get_collection(
                actor, query.get("id", [""])[0]))
        elif action == "payments/config":
            handler.send_json(200, service.payment_service.public_config())
        elif action == "payments/orders":
            handler.send_json(200, service.payment_service.list_orders(actor))
        elif action == "item":
            handler.send_json(200, service.item(
                actor, query.get("type", [""])[0], query.get("id", [""])[0]))
        elif action == "download":
            result = service.download(
                actor, query.get("type", [""])[0], query.get("id", [""])[0],
                query.get("version", [""])[0])
            from urllib.parse import quote as _header_quote
            ascii_fallback = result["filename"].encode("ascii", "ignore").decode("ascii") or "download"
            handler.reply(200, result["data"], result["content_type"], headers=(
                ("Content-Disposition",
                 f'attachment; filename="{ascii_fallback}"; '
                 f"filename*=UTF-8''{_header_quote(result['filename'])}"),
                ("X-Content-SHA256", result["sha256"]),
                ("X-Content-Length", str(result["size"])),
            ))
    except IdentityError as error:
        handler.identity_error(error)
    except Exception as error:
        # Keep user data and raw dependency errors out of responses and logs.
        logging.getLogger(__name__).error(
            "marketplace_request_failed action=%s error_type=%s",
            parts[0], type(error).__name__)
        handler.send_json(503, {
            "error": "자료 마켓플레이스를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.",
            "code": "MARKETPLACE_UNAVAILABLE",
        })
    return True
