"""Unified marketplace search, detail and file-download layer.

Reuses the existing problem-share and game-share contracts. This module never
creates a new storage system: it reads the already-published snapshots, enforces
teacher session / publish state / approval binding on every request, and serves
verified file bytes without exposing internal storage paths.
"""
import collections
import copy
import hashlib
import io
import json
import logging
import re
import unicodedata
import uuid
import zipfile
from datetime import datetime, timezone

from urllib.parse import parse_qs, urlsplit

from .assessment_data import REVIEW_KEYS
from .identity import IdentityError
from .marketplace_covers import MarketplaceCovers, MemoryBlobStore, drop_quietly
from .marketplace_payments import (has_active_entitlement, require_marketplace_access,
                                   test_price_krw)
from .marketplace_popular import (POPULAR_LIMIT, POPULAR_MIN_TEACHERS, WINDOW_DAYS,
                                  MarketplacePopularStore, as_datetime, mix_popular)

BUILTIN_GAME_VERSION = "1.0.0"


def _game_assignment_visible(assignment):
    """Game reflection assignments report ``assignment_status``, not ``status``."""
    status = assignment.get("assignment_status") or assignment.get("status")
    return status == "published"


def shared_game_storage_prefix(share_id, package_hash):
    """Shared game ZIP location; mirrors the existing game-service storage contract."""
    if not re.fullmatch(r"[0-9a-f]{32}", str(share_id or "")):
        raise IdentityError("공유 게임 ID가 올바르지 않습니다.", 500, "SHARED_GAME_STORAGE_INVALID")
    if not re.fullmatch(r"[0-9a-f]{64}", str(package_hash or "")):
        raise IdentityError("공유 게임 해시가 올바르지 않습니다.", 500, "SHARED_GAME_STORAGE_INVALID")
    return f"game-shares/{share_id}/{package_hash}/"


PAGE_SIZES = (10, 20, 50)
DEFAULT_PAGE_SIZE = 20
MAX_SCAN_PER_REQUEST = 400  # per-type scan bound per request; cursors continue across pages
READY_SOURCES = frozenset({"approved_catalog", "trusted_signature", "approved_submission"})

_SHARE_TEXT_LIMIT = 200

# Comparison-report A14/A16: teacher-private collections and the copy-and-assign
# idempotency ledger. Collection items only keep references and display metadata;
# every read and every copy revalidates the source through the normal share routes.
COLLECTION_KINDS = frozenset({"favorites", "folder", "lesson"})
COLLECTION_NAME_LIMIT = 80
COLLECTION_DESCRIPTION_LIMIT = 300
COLLECTION_ITEM_LIMIT = 500
COLLECTION_SCAN_LIMIT = 2000
COPY_JOB_PENDING_STALE_SECONDS = 600
COPY_JOB_KEY_PATTERN = re.compile(r"[A-Za-z0-9_.:-]{8,200}")
DURATION_FILTERS = frozenset({"", "unknown", "under20", "20to40", "over40"})
REVIEW_FILTERS = frozenset({"", "reviewed", "not_reviewed", "unknown", "pending_review"})


def _metadata_text_list(value):
    """Return a display list for optional classroom-fit metadata.

    ``None`` means the author did not record the field. An explicit empty list
    means the author recorded "none required"; the two states stay distinct so
    search never invents a value.
    """
    if value is None:
        return None
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return None
    result, seen = [], set()
    for item in value:
        if not isinstance(item, str):
            continue
        text = " ".join(item.split()).strip()
        key = text.casefold()
        if not text or len(text) > 100 or key in seen:
            continue
        seen.add(key)
        result.append(text)
    return result


def _metadata_minutes(value):
    if type(value) is int:
        return value if 1 <= value <= 600 else None
    if isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
        return number if 1 <= number <= 600 else None
    return None


def _duration_bucket(minutes):
    if minutes is None:
        return "unknown"
    if minutes <= 20:
        return "under20"
    if minutes <= 40:
        return "20to40"
    return "over40"


def normalize_search_text(*values):
    """Korean-friendly normalization: NFKC, lowercase, strip spaces/punctuation."""
    parts = []
    for value in values:
        if not value:
            continue
        if not isinstance(value, str):
            value = str(value)
        normalized = unicodedata.normalize("NFKC", value).lower()
        normalized = re.sub(r"[\s,.;:!?()\[\]{}<>'\"\-_/\\|]+", "", normalized)
        if normalized:
            parts.append(normalized)
    return " ".join(parts)


def search_blob_from_fields(title="", description="", subject="", grade_band="",
                            unit="", tags="", category="", problem_type=""):
    tags_text = " ".join(tags) if isinstance(tags, (list, tuple)) else (tags or "")
    return normalize_search_text(title, description, subject, grade_band, unit,
                                 tags_text, category, problem_type)


def _iso_text(value):
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


class MarketplaceService:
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

    # ------------------------------------------------------ classroom-fit metadata
    @staticmethod
    def _learning_specs(share, kind):
        if kind != "problem":
            return []
        package = share.get("package") or {}
        items = (package.get("problems") if package.get("format") == "think-grow-problem-bundle/v1"
                 else [package])
        specs = []
        for item in items if isinstance(items, list) else []:
            spec = item.get("learning_spec") if isinstance(item, dict) else None
            if isinstance(spec, dict):
                specs.append(spec)
        return specs

    @classmethod
    def _standards(cls, share, kind):
        """Exact standard identities only, taken from stored package snapshots."""
        rows, seen = [], set()
        for spec in cls._learning_specs(share, kind):
            standards = spec.get("standards")
            for standard in standards if isinstance(standards, list) else []:
                if not isinstance(standard, dict):
                    continue
                standard_id = standard.get("id")
                code = standard.get("code")
                standard_id = standard_id.strip() if isinstance(standard_id, str) else ""
                code = code.strip() if isinstance(code, str) else ""
                key = (standard_id.casefold(), code.casefold())
                if not standard_id and not code:
                    continue
                if key in seen:
                    continue
                seen.add(key)
                rows.append({"id": standard_id, "code": code})
        # Publisher/reviewer metadata that is not part of the frozen package.
        for container in ("confirmed_metadata", "author_metadata"):
            meta = share.get(container)
            ids = meta.get("standard_ids") if isinstance(meta, dict) else None
            for standard_id in ids if isinstance(ids, list) else []:
                if isinstance(standard_id, str) and standard_id.strip():
                    key = (standard_id.strip().casefold(), "")
                    if key not in seen:
                        seen.add(key)
                        rows.append({"id": standard_id.strip(), "code": ""})
        # A few older shares stored flat metadata instead of a package snapshot.
        flat_ids = share.get("standard_ids")
        for standard_id in flat_ids if isinstance(flat_ids, list) else []:
            if isinstance(standard_id, str) and standard_id.strip():
                key = (standard_id.strip().casefold(), "")
                if key not in seen:
                    seen.add(key)
                    rows.append({"id": standard_id.strip(), "code": ""})
        rows.sort(key=lambda row: (row["code"].casefold(), row["id"].casefold()))
        return rows

    @staticmethod
    def _safe_review_history(value):
        if not isinstance(value, list):
            return []
        rows = []
        for entry in value[:50]:
            if not isinstance(entry, dict):
                continue
            row = {}
            for key in ("action", "kind", "decision", "version"):
                item = entry.get(key)
                if isinstance(item, str) and item.strip() and len(item.strip()) <= 80:
                    row[key] = item.strip()
            at = entry.get("at") or entry.get("reviewed_at")
            if at is not None:
                row["at"] = _iso_text(at)
            if row.get("at") or row.get("action") or row.get("decision"):
                rows.append(row)
        return rows

    @classmethod
    def _review(cls, share, kind):
        """Describe review evidence without inventing a reviewer or a verdict.

        Marketplace shares do not all carry a formal review field. We therefore
        report the evidence that exists (publisher checks, learning review flags,
        source approval) and use ``unknown`` when nothing was recorded.
        """
        explicit = share.get("review_status")
        status, basis = None, "recorded"
        if isinstance(explicit, str):
            normalized = explicit.strip().lower()
            status = {"pending": "partial"}.get(normalized, normalized)
            if status not in {"reviewed", "approved", "partial", "unreviewed",
                              "rejected", "revoked", "unknown"}:
                status = None
        checks = {}
        if kind == "problem":
            publish_known = any(key in share for key in ("rights_confirmed", "privacy_reviewed"))
            publish_ok = (share.get("rights_confirmed") is True
                          and share.get("privacy_reviewed") is True)
            checks["publish_review"] = ("complete" if publish_ok else
                                        "pending" if publish_known else "unknown")
            specs = cls._learning_specs(share, kind)
            learning_complete = None
            if specs:
                verdicts = []
                for spec in specs:
                    review = spec.get("review")
                    if not isinstance(review, dict):
                        verdicts.append(None)
                    else:
                        verdicts.append(all(review.get(key) is True for key in REVIEW_KEYS))
                learning_complete = (False if False in verdicts
                                     else True if verdicts and None not in verdicts else None)
            checks["learning_review"] = ("complete" if learning_complete is True else
                                         "incomplete" if learning_complete is False else
                                         "not_recorded" if specs else "not_applicable")
            if status is None:
                if publish_ok and learning_complete is True:
                    status, basis = "reviewed", "publish_and_learning_review"
                elif publish_ok and learning_complete is None and not specs:
                    status, basis = "reviewed", "publish_review"
                elif publish_ok and learning_complete is None:
                    status, basis = "partial", "publish_review_only"
                elif publish_ok and learning_complete is False:
                    status, basis = "partial", "learning_review_incomplete"
                elif publish_known or learning_complete is True:
                    status, basis = "partial", "review_incomplete"
                elif learning_complete is False:
                    status, basis = "unreviewed", "no_review_evidence"
                else:
                    status, basis = "unknown", "no_review_evidence"
        else:
            checks["source_approval"] = ("approved"
                                         if share.get("source_type") in READY_SOURCES
                                         else "not_recorded")
            if status is None:
                if share.get("source_type") in READY_SOURCES:
                    status, basis = "approved", "source_approval"
                else:
                    status, basis = "unknown", "no_review_evidence"
        history = cls._safe_review_history(share.get("review_history"))
        if kind == "problem":
            for key, label in (("rights_confirmed_at", "rights_confirmed"),
                               ("privacy_reviewed_at", "privacy_reviewed")):
                if share.get(key) is not None:
                    history.append({"action": label, "at": _iso_text(share.get(key))})
        else:
            for key in ("approved_at", "reviewed_at"):
                if share.get(key) is not None:
                    history.append({"action": key, "at": _iso_text(share.get(key))})
        history.sort(key=lambda row: row.get("at", ""), reverse=True)
        return {
            "status": status or "unknown",
            "basis": basis,
            "checks": checks,
            "history": history[:20],
            "history_count": len(history),
            "last_reviewed_at": history[0]["at"] if history else "",
        }

    @classmethod
    def _fit(cls, share, kind):
        standards = cls._standards(share, kind)
        author = share.get("author_metadata") if isinstance(share.get("author_metadata"), dict) else {}
        confirmed = (share.get("confirmed_metadata")
                     if isinstance(share.get("confirmed_metadata"), dict) else {})

        def pick(field):
            """Reviewer-confirmed value first; publisher input stays separate."""
            if field in confirmed:
                return confirmed.get(field), "reviewer"
            if field in author:
                return author.get(field), "author"
            if field in share and share.get(field) is not None:
                return share.get(field), "author"
            return None, "unrecorded"

        minutes_raw, minutes_source = pick("estimated_minutes")
        if minutes_source == "unrecorded" and share.get("duration_minutes") is not None:
            minutes_raw, minutes_source = share.get("duration_minutes"), "author"
        devices_raw, devices_source = pick("required_devices")
        materials_raw, materials_source = pick("required_materials")
        minutes = _metadata_minutes(minutes_raw)
        devices = _metadata_text_list(devices_raw)
        materials = _metadata_text_list(materials_raw)
        standards_source = "reviewer" if "standard_ids" in confirmed else (
            "author" if standards else "unrecorded")
        provenance = {
            "estimated_minutes": minutes_source,
            "standard_ids": standards_source,
            "required_devices": devices_source,
            "required_materials": materials_source,
        }
        sources = set(provenance.values())
        metadata_source = ("reviewer" if "reviewer" in sources else
                           "author" if "author" in sources else "unrecorded")
        return {
            "standards": standards,
            "standard_ids": [row["id"] for row in standards if row["id"]],
            "standard_codes": [row["code"] for row in standards if row["code"]],
            "estimated_minutes": minutes,
            "minutes_recorded": minutes_source != "unrecorded",
            "duration_bucket": _duration_bucket(minutes),
            "required_devices": devices,
            "required_materials": materials,
            "devices_recorded": devices is not None,
            "materials_recorded": materials is not None,
            "metadata_source": metadata_source,
            "metadata_provenance": provenance,
            "author_metadata": cls._safe_metadata(author),
            "confirmed_metadata": cls._safe_metadata(confirmed),
            "review": cls._review(share, kind),
        }

    @staticmethod
    def _safe_metadata(value):
        """Expose only published metadata fields, never internal identity fields."""
        if not isinstance(value, dict):
            return {}
        safe = {}
        if type(value.get("estimated_minutes")) is int:
            safe["estimated_minutes"] = value["estimated_minutes"]
        for field in ("standard_ids", "required_devices", "required_materials"):
            items = value.get(field)
            if isinstance(items, list):
                safe[field] = [item for item in items
                               if isinstance(item, str) and item.strip()][:50]
        return safe

    @staticmethod
    def _fit_matches(fit, filters):
        standard = filters.get("standard", "")
        if standard:
            wanted = standard.casefold()
            if wanted not in {row["id"].casefold() for row in fit["standards"]} \
                    and wanted not in {row["code"].casefold() for row in fit["standards"]}:
                return False
        duration = filters.get("duration", "")
        if duration == "unknown":
            if fit["estimated_minutes"] is not None:
                return False
        elif duration:
            if fit["duration_bucket"] != duration:
                return False
        for key, filter_key in (("required_devices", "device"),
                                ("required_materials", "material")):
            wanted = filters.get(filter_key, "")
            if not wanted:
                continue
            recorded = fit[key]
            if wanted == "unknown":
                if recorded is not None:
                    return False
                continue
            if recorded is None:
                return False
            normalized = wanted.casefold()
            if normalized not in {" ".join(value.split()).casefold() for value in recorded}:
                return False
        review = filters.get("review", "")
        if review:
            status = fit["review"]["status"]
            if review == "reviewed" and status not in {"reviewed", "approved"}:
                return False
            if review == "not_reviewed" and status in {"reviewed", "approved", "unknown"}:
                return False
            if review == "unknown" and status != "unknown":
                return False
        return True

    # ------------------------------------------------------------------ search
    def _problem_row(self, teacher_id, share_id, share):
        return {
            "type": "problem",
            "id": share_id,
            "title": share.get("title", ""),
            "description": share.get("description", ""),
            "subject": share.get("subject", ""),
            "grade_band": share.get("grade_band", ""),
            "unit": share.get("unit", ""),
            "tags": share.get("tags") if isinstance(share.get("tags"), list) else [],
            "bundle": share.get("problem_count", 1) > 1,
            "problem_count": share.get("problem_count", 1),
            "version": share.get("version", ""),
            "published_at": _iso_text(share.get("published_at") or share.get("updated_at")),
            "is_owner": share.get("owner_id") == teacher_id,
            "content_sha256": share.get("content_sha256", ""),
            "fit": self._fit(share, "problem"),
        }

    def _game_row(self, teacher_id, share_id, share):
        return {
            "type": "game",
            "id": share_id,
            "title": share.get("title", ""),
            "description": share.get("description", ""),
            "subject": share.get("subject", ""),
            "grade_band": share.get("grade_band", ""),
            "category": share.get("category", ""),
            "tags": share.get("tags") if isinstance(share.get("tags"), list) else [],
            "runtime": "static",
            "source_type": share.get("source_type", ""),
            "ready_to_run": share.get("source_type") in {"approved_catalog", "trusted_signature",
                                                         "approved_submission"},
            "is_published": True,
            "can_download": True,
            "can_run": share.get("source_type") in {"approved_catalog", "trusted_signature",
                                                     "approved_submission"},
            "not_ready_reason": None,
            "version": share.get("version", ""),
            "package_bytes": share.get("package_bytes"),
            "file_count": share.get("file_count"),
            "published_at": _iso_text(share.get("published_at") or share.get("updated_at")),
            "is_owner": share.get("owner_id") == teacher_id,
            "content_sha256": share.get("package_hash", ""),
            "fit": self._fit(share, "game"),
            # 설치판 호환 (P5): None for snapshots published before the check existed.
            "local_compat": share.get("local_compat") if isinstance(share.get("local_compat"), dict) else None,
        }

    def _server_game_row(self, teacher_id, share_id, share):
        return {
            "type": "game", "id": share_id, "title": share.get("title", ""),
            "description": share.get("description", ""), "subject": share.get("subject", ""),
            "grade_band": share.get("grade_band", ""), "category": share.get("category", "서버형 게임"),
            "tags": share.get("tags", []), "runtime": "server",
            "source_type": "approved_server_submission", "ready_to_run": False,
            "is_published": True, "can_download": True, "can_run": False,
            "not_ready_reason": "게임 관제실에서 학급에 설치한 뒤 실행 가능",
            "version": share.get("version", ""), "package_bytes": share.get("package_bytes"),
            "file_count": share.get("file_count"),
            "published_at": _iso_text(share.get("published_at")),
            "is_owner": share.get("owner_id") == teacher_id,
            "content_sha256": share.get("package_hash", ""),
            "fit": self._fit(share, "game"),
        }

    def _game_content_row(self, teacher_id, share_id, share):
        """Public fields only: no body, object path, generation or owner id."""
        return {
            "type": "game_content",
            "id": share_id,
            "title": share.get("title", ""),
            "description": share.get("description", ""),
            "subject": share.get("subject", ""),
            "grade_band": share.get("grade_band", ""),
            "tags": list(share.get("tags")) if isinstance(share.get("tags"), list) else [],
            "game_id": share.get("game_id", ""),
            "kind": share.get("kind", ""),
            "bytes": share.get("bytes"),
            "published_at": _iso_text(share.get("published_at")),
            "is_owner": share.get("owner_id") == teacher_id,
        }

    def _game_content_stream(self, cursor_pair=None):
        return self._typed_stream(self.learning.db.collection("gameContentShares"), cursor_pair)

    def _typed_stream(self, collection, cursor_pair, extra_filter=None):
        """Return a bounded, stable newest-first batch after a document watermark.

        Firestore resumes from the consumed snapshot, which includes its document
        name as a tie breaker. The in-memory fixture has no cursor API, so it sorts
        and filters by the same (timestamp, id) pair locally.
        """
        base = (collection.where("status", "==", "published")
                .order_by("published_at", direction="DESCENDING"))
        if hasattr(base, "start_after"):
            base = base.order_by("__name__", direction="DESCENDING")
            if cursor_pair:
                try:
                    snapshot = collection.document(cursor_pair[1]).get()
                    if not snapshot.exists:
                        raise ValueError("cursor document is unavailable")
                    base = base.start_after(snapshot)
                except Exception as exc:
                    raise IdentityError("페이지 위치를 확인해 주세요.", 400, "INVALID_REQUEST") from exc
            snapshots = list(base.limit(MAX_SCAN_PER_REQUEST).stream())
            has_more = len(snapshots) == MAX_SCAN_PER_REQUEST
        else:
            snapshots = list(base.stream())
            rows = []
            for snap in snapshots:
                share = snap.to_dict() or {}
                published = _iso_text(share.get("published_at") or share.get("updated_at"))
                pair = (published, snap.id)
                if cursor_pair and not pair < tuple(cursor_pair):
                    continue
                rows.append((pair, snap, share))
            rows.sort(key=lambda item: item[0], reverse=True)
            has_more = len(rows) > MAX_SCAN_PER_REQUEST
            snapshots = [(snap, share) for _, snap, share in rows[:MAX_SCAN_PER_REQUEST]]
            return [
                (snap.id, share, (_iso_text(share.get("published_at") or share.get("updated_at")), snap.id))
                for snap, share in snapshots
            ], has_more

        rows = []
        for snap in snapshots:
            share = snap.to_dict() or {}
            published = _iso_text(share.get("published_at") or share.get("updated_at"))
            rows.append((snap.id, share, (published, snap.id)))
        return rows, has_more

    def _problem_stream(self, cursor_pair=None):
        return self._typed_stream(self.learning.db.collection("problemShares"), cursor_pair)

    def _game_stream(self, cursor_pair=None):
        return self._typed_stream(self.games.db.collection("gameShares"), cursor_pair,
                                  extra_filter=self.games._share_submission_is_current)

    @staticmethod
    def _server_share_view(service, share_id, doc):
        """The public-share shape of a marketplace-shared server game submission."""
        share_current = service._marketplace_share_is_current(doc)
        share_meta = doc.get("marketplace_share") or {}
        return {
            "id": share_id, "status": "published", "owner_id": doc.get("owner_id"),
            "title": doc.get("title", ""), "description": share_meta.get("description", ""),
            "subject": share_meta.get("subject", ""), "grade_band": share_meta.get("grade_band", ""),
            "category": doc.get("category", "서버형 게임"),
            "tags": share_meta.get("tags") if isinstance(share_meta.get("tags"), list) else [],
            "version": doc.get("version", ""), "package_hash": doc.get("package_hash", ""),
            "package_bytes": doc.get("package_bytes"), "file_count": doc.get("file_count"),
            "published_at": doc.get("marketplace_published_at"),
            "test_price_krw": share_meta.get("test_price_krw"),
            "search_blob": share_meta.get("search_blob", ""),
            "source_type": "approved_server_submission", "runtime": "server",
            "_share_current": share_current,
        }

    def _server_stream(self, cursor_pair=None):
        service = self._server_game_service()
        if service is None:
            return [], False
        collection = service.db.collection("serverGameSubmissions")
        base = (collection.where("marketplace_shared", "==", True)
                .order_by("marketplace_published_at", direction="DESCENDING"))
        if hasattr(base, "start_after"):
            base = base.order_by("__name__", direction="DESCENDING")
            if cursor_pair:
                try:
                    snapshot = collection.document(cursor_pair[1]).get()
                    if not snapshot.exists:
                        raise ValueError("cursor document is unavailable")
                    base = base.start_after(snapshot)
                except Exception as exc:
                    raise IdentityError("페이지 위치를 확인해 주세요.", 400, "INVALID_REQUEST") from exc
            snapshots = list(base.limit(MAX_SCAN_PER_REQUEST).stream())
            has_more = len(snapshots) == MAX_SCAN_PER_REQUEST
        else:
            snapshots = list(base.stream())
            candidates = []
            for snap in snapshots:
                doc = snap.to_dict() or {}
                published = _iso_text(doc.get("marketplace_published_at"))
                pair = (published, snap.id)
                if cursor_pair and not pair < tuple(cursor_pair):
                    continue
                candidates.append((pair, snap, doc))
            candidates.sort(key=lambda item: item[0], reverse=True)
            has_more = len(candidates) > MAX_SCAN_PER_REQUEST
            snapshots = [(snap, doc) for _, snap, doc in candidates[:MAX_SCAN_PER_REQUEST]]
        rows = []
        items = ([(snap, snap.to_dict() or {}) for snap in snapshots]
                 if hasattr(base, "start_after") else snapshots)
        for snap, doc in items:
            share = self._server_share_view(service, snap.id, doc)
            pair = (_iso_text(share.get("published_at")), snap.id)
            rows.append((snap.id, share, pair))
        return rows, has_more

    @staticmethod
    def _parse_cursor(raw):
        if not raw:
            return {"p": None, "g": None, "s": None, "c": None, "done": set(), "no_c": False}
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            raise IdentityError("페이지 위치를 확인해 주세요.", 400, "INVALID_REQUEST")
        if (not isinstance(data, dict)
                or set(data) - {"p", "g", "s", "c", "done"}
                or any(data.get(key) is not None and not (
                    isinstance(data.get(key), list) and len(data.get(key)) == 2
                    and all(isinstance(part, str) for part in data.get(key)))
                    for key in ("p", "g", "s", "c"))
                or ("done" in data and (not isinstance(data["done"], list)
                    or any(key not in {"p", "g", "s", "c"} for key in data["done"])) )):
            raise IdentityError("페이지 위치를 확인해 주세요.", 400, "INVALID_REQUEST")
        return {"p": tuple(data["p"]) if data.get("p") else None,
                "g": tuple(data["g"]) if data.get("g") else None,
                "s": tuple(data["s"]) if data.get("s") else None,
                "c": tuple(data["c"]) if data.get("c") else None,
                "done": set(data.get("done") or []),
                # A cursor without the "c" slot was made before game content shares
                # existed (or for a search without them): it continues exactly as before.
                "no_c": "c" not in data}

    @staticmethod
    def _problem_question_type(share):
        stored = share.get("question_type")
        if isinstance(stored, str) and stored:
            return stored
        package = share.get("package") or {}
        if package.get("format") == "think-grow-problem-bundle/v1":
            return "bundle-mixed"
        problem = package.get("problem") or {}
        value = problem.get("question_type", "essay")
        return value if isinstance(value, str) and value else "essay"

    def search(self, actor, query):
        """Cursor-paginated unified search; every row carries ``cover`` (one batched read per page)."""
        result = self._search(actor, query)
        if isinstance(result, dict) and isinstance(result.get("items"), list):
            self._with_covers(result["items"])
        return result

    def _search(self, actor, query):
        """Cursor-paginated unified search.

        The cursor records the (published_at, id) watermark of the last consumed
        document per type, so publishes between pages never create gaps or
        duplicates and there is no per-type result cap.
        """
        teacher_id = self._teacher(actor)
        q = lambda key, default="": (query.get(key, [default])[0] if query.get(key) else default)
        needle = normalize_search_text(q("q"))
        kind = q("type", "all")
        if kind not in {"all", "problem", "game", "class_material", "game_content"}:
            raise IdentityError("자료 유형을 확인해 주세요.", 400, "INVALID_REQUEST")
        subject = normalize_search_text(q("subject"))
        grade = normalize_search_text(q("grade"))
        category = normalize_search_text(q("category"))
        runtime = q("runtime", "")
        bundle = q("bundle", "")
        qtype = q("qtype", "")
        ready = q("ready", "")
        if ready not in {"", "ready", "source"}:
            raise IdentityError("준비 상태 조건을 확인해 주세요.", 400, "INVALID_REQUEST")
        standard = q("standard", "").strip()
        if len(standard) > 100:
            raise IdentityError("성취기준 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        duration = q("duration", "")
        if duration not in DURATION_FILTERS:
            raise IdentityError("예상 소요 시간 조건을 확인해 주세요.", 400, "INVALID_REQUEST")
        device = q("device", "").strip()
        material = q("material", "").strip()
        if len(device) > 100 or len(material) > 100:
            raise IdentityError("기기·준비물 조건을 확인해 주세요.", 400, "INVALID_REQUEST")
        review = q("review", "")
        if review not in REVIEW_FILTERS:
            raise IdentityError("검토 상태 조건을 확인해 주세요.", 400, "INVALID_REQUEST")
        fit_filters = {"standard": standard, "duration": duration, "device": device,
                       "material": material, "review": review}
        sort = q("sort", "newest")
        if sort not in {"newest", "popular"}:
            raise IdentityError("정렬 조건을 확인해 주세요.", 400, "INVALID_REQUEST")
        try:
            page_size = int(q("page_size", str(DEFAULT_PAGE_SIZE)))
        except ValueError:
            raise IdentityError("페이지 크기를 확인해 주세요.", 400, "INVALID_REQUEST")
        page_size = min(max(page_size, 1), PAGE_SIZES[-1])
        if kind == "class_material" and sort != "popular":
            if self.class_materials is not None:
                res = self.class_materials.search(actor, query)
                items = res.get("items", [])
                return {"items": items[:page_size], "next_cursor": None, "page_size": page_size}
            return {"items": [], "next_cursor": None, "page_size": page_size}
        cursor = self._parse_cursor(q("cursor")) if sort != "popular" else None
        want_problems = kind in {"all", "problem"}
        want_games = kind in {"all", "game"}
        want_static_games = want_games and runtime in {"", "static"}
        want_server_games = want_games and runtime in {"", "server"}
        # Game content has no game/problem/classroom-fit metadata, so those filters skip it.
        want_game_content = (kind in {"all", "game_content"} and not category and not runtime
                             and not ready and not qtype and not bundle
                             and not any(fit_filters.values()))

        def game_content_matches(row, share):
            if needle and needle not in self._blob(share):
                return False
            if subject and subject not in normalize_search_text(row["subject"]):
                return False
            if grade and grade not in normalize_search_text(row["grade_band"]):
                return False
            return True

        def problem_matches(row, share):
            blob = self._blob(share)
            if needle and needle not in blob:
                return False
            if subject and subject not in normalize_search_text(row["subject"]):
                return False
            if grade and grade not in normalize_search_text(row["grade_band"]):
                return False
            if bundle == "single" and row["problem_count"] > 1:
                return False
            if bundle == "bundle" and row["problem_count"] <= 1:
                return False
            if qtype and row["question_type"] != qtype:
                return False
            if not self._fit_matches(row["fit"], fit_filters):
                return False
            return True

        def game_matches(row, share):
            blob = self._blob(share)
            if needle and needle not in blob:
                return False
            if subject and subject not in normalize_search_text(row["subject"]):
                return False
            if grade and grade not in normalize_search_text(row["grade_band"]):
                return False
            if category and category not in normalize_search_text(row["category"]):
                return False
            if runtime and row["runtime"] != runtime and not (
                    row["runtime"] == "builtin" and runtime == "static"
                    and row.get("play_kind") == "browser"):
                return False
            if ready == "ready" and not row["ready_to_run"]:
                return False
            if ready == "source" and row["ready_to_run"]:
                return False
            if not self._fit_matches(row["fit"], fit_filters):
                return False
            return True

        if sort == "popular":
            material_ids = []

            def popular_accepts(row_kind, row, share):
                """Same kind and condition filters as the newest-first search above."""
                if row_kind == "problem":
                    return want_problems and problem_matches(row, share)
                if row_kind == "game":
                    if not want_games:
                        return False
                    if row.get("runtime") == "builtin":
                        if qtype or bundle or any(fit_filters.values()):
                            return False
                    elif row.get("runtime") == "server" and not want_server_games:
                        return False
                    elif row.get("runtime") == "static" and not want_static_games:
                        return False
                    return game_matches(row, share)
                if row_kind == "game_content":
                    return want_game_content and game_content_matches(row, share)
                if row_kind == "class_material":
                    if kind not in {"all", "class_material"} or self.class_materials is None:
                        return False
                    if not material_ids:
                        material_ids.append({item.get("id") for item in
                                             self.class_materials.search(actor, query).get("items", [])})
                    return row.get("id") in material_ids[0]
                return False

            return self._search_popular(actor, teacher_id, q("cursor"), page_size, popular_accepts)

        streams = {}
        if want_problems and "p" not in cursor["done"]:
            streams["p"] = self._problem_stream(cursor["p"])
        if want_static_games and "g" not in cursor["done"]:
            streams["g"] = self._game_stream(cursor["g"])
        if want_server_games and self._server_games is not None and "s" not in cursor["done"]:
            streams["s"] = self._server_stream(cursor["s"])
        if want_game_content and not cursor["no_c"] and "c" not in cursor["done"]:
            streams["c"] = self._game_content_stream(cursor["c"])
        rows_by_type = {}
        batch_has_more = {}
        for key in streams:
            rows_by_type[key], batch_has_more[key] = streams[key]
        positions = {key: 0 for key in streams}
        scanned = {key: 0 for key in streams}
        safe_watermark = {key: cursor[key] for key in streams}
        ready_rows = {key: collections.deque() for key in streams}
        page_entries = []

        def pull(key):
            """Return the next matching row without advancing past it in the cursor."""
            if key not in streams:
                return None
            if ready_rows[key]:
                return ready_rows[key][0][0]
            while positions[key] < len(rows_by_type[key]) and scanned[key] < MAX_SCAN_PER_REQUEST:
                share_id, share, pair = rows_by_type[key][positions[key]]
                positions[key] += 1
                scanned[key] += 1
                if key == "c":
                    row = self._game_content_row(teacher_id, share_id, share)
                    if share.get("status") == "published" and game_content_matches(row, share):
                        ready_rows[key].append((row, pair))
                        return row
                    safe_watermark[key] = pair
                    continue
                row = (self._problem_row(teacher_id, share_id, share) if key == "p"
                       else self._game_row(teacher_id, share_id, share) if key == "g"
                       else self._server_game_row(teacher_id, share_id, share))
                if key == "p":
                    row["question_type"] = (row.get("question_type")
                                            or self._problem_question_type(share))
                row.update(self._payment_info(actor, row.get("type"), share_id, share,
                                              row.get("owner_id")))
                current = (self.games._share_submission_is_current(share) if key == "g"
                           else share.get("_share_current", False) if key == "s" else True)
                matches = (current and (problem_matches(row, share) if key == "p"
                           else game_matches(row, share)))
                if matches:
                    ready_rows[key].append((row, pair))
                    return row
                safe_watermark[key] = pair
            return None

        # Merge newest-first across the active streams; ID is the stable tie breaker.
        while len(page_entries) < page_size + 1:
            candidates = []
            for key in list(streams):
                row = pull(key)
                if row is not None:
                    candidates.append((row["published_at"], row["id"], key, row))
            if not candidates:
                break
            candidates.sort(key=lambda entry: (entry[0], entry[1]), reverse=True)
            winner_key = candidates[0][2]
            row, pair = ready_rows[winner_key].popleft()
            page_entries.append((winner_key, row, pair))

        has_more = len(page_entries) > page_size
        returned = page_entries[:page_size]
        page = [row for _, row, _ in returned]
        if kind == "all" and self.class_materials is not None and not cursor.get("p") and not cursor.get("g"):
            mat_res = self.class_materials.search(actor, query)
            page.extend(mat_res.get("items", []))
            page.sort(key=lambda r: r.get("published_at") or r.get("created_at") or "", reverse=True)
            page = page[:page_size]
        if (want_games and not q("cursor") and not qtype and not bundle
                and not any(fit_filters.values())):
            # Built-in games are a fixed set, listed once at the top of the first page.
            # They carry no problem or classroom-fit metadata, so those filters skip them.
            from .game_service import BUILTIN_GAMES
            library = set(self.games.builtin_library_ids(actor))
            builtin_rows = []
            retired = self.games.retired_engines()
            for game_id in BUILTIN_GAMES:
                if game_id in retired:
                    continue  # a retired engine game is found as its marketplace product instead
                row = self._builtin_row(game_id, library)
                if game_matches(row, self._builtin_share(game_id)):
                    builtin_rows.append(row)
            page = builtin_rows + page
        next_cursor = None
        returned_by_type = {
            key: [(row, pair) for entry_key, row, pair in returned if entry_key == key]
            for key in streams
        }
        more_possible = has_more or any(ready_rows[key] for key in streams)
        payload, done = {}, set(cursor["done"])
        for key in ("p", "g", "s", "c"):
            if key not in streams:
                if key in cursor["done"]:
                    done.add(key)
                continue
            won = returned_by_type[key]
            if (positions[key] >= len(rows_by_type[key]) and batch_has_more[key]):
                more_possible = True
            if won:
                payload[key] = list(won[-1][1])
            elif ready_rows[key]:
                payload[key] = list(safe_watermark[key]) if safe_watermark[key] else None
            else:
                payload[key] = list(safe_watermark[key]) if safe_watermark[key] else None
                exhausted = (positions[key] >= len(rows_by_type[key])
                             and not batch_has_more[key])
                if exhausted:
                    done.add(key)
                elif batch_has_more[key]:
                    more_possible = True
        if more_possible:
            if done:
                payload["done"] = sorted(done)
            next_cursor = json.dumps(payload, ensure_ascii=False)
        return {"items": page, "next_cursor": next_cursor, "page_size": page_size}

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
            logging.getLogger(__name__).warning("marketplace_usage_failed")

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
                if builtin_id not in self.games.retired_engines():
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
                           "import_guide": "이 자료는 게임 안에서 가져옵니다. 마켓에서 이 게임을 설치한 뒤, 게임의 교사 화면 '나눔' 탭에서 이 제목을 찾아 가져오세요."})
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
                if builtin_id in self.games.retired_engines():
                    raise IdentityError("공유 중인 게임을 찾을 수 없습니다.", 404, "SHARED_GAME_NOT_FOUND")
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
                    "not_ready_reason": "게임 관제실에서 학급에 설치한 뒤 실행 가능",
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

    # ---------------------------------------------------------- problem reports
    def report_problem_share(self, actor, share_id, payload):
        reporter_id = self._teacher(actor)
        share_id = str(share_id or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", share_id):
            raise IdentityError("공유 자료 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        reason = payload.get("reason") if isinstance(payload, dict) else None
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500:
            raise IdentityError("신고 사유는 1~500자로 입력해 주세요.", 400, "INVALID_REPORT_REASON")
        db = self.learning.db
        share_ref = db.collection("problemShares").document(share_id)
        report_id = hashlib.sha256(f"{reporter_id}:problem:{share_id}".encode("utf-8")).hexdigest()
        report_ref = db.collection("problemShareReports").document(report_id)
        audit_ref = db.collection("auditLogs").document(hashlib.sha256(
            f"problem-report:{report_id}".encode("utf-8")).hexdigest()[:32])
        now = datetime.now(timezone.utc)

        @self.learning.identity._transactional
        def submit(transaction):
            share_snap = share_ref.get(transaction=transaction)
            share = share_snap.to_dict() if share_snap.exists else None
            if not share or share.get("status") != "published":
                raise IdentityError("신고할 수 있는 게시 중인 문항을 찾을 수 없습니다.", 404,
                                    "SHARED_PROBLEM_NOT_FOUND")
            if share.get("owner_id") == reporter_id:
                raise IdentityError("본인이 게시한 문항은 신고할 수 없습니다. 게시 철회를 이용해 주세요.",
                                    400, "CANNOT_REPORT_OWN_PROBLEM")
            existing_snap = report_ref.get(transaction=transaction)
            existing = existing_snap.to_dict() if existing_snap.exists else None
            if existing:
                if (existing.get("reporter_id") != reporter_id
                        or existing.get("share_id") != share_id):
                    raise IdentityError("기존 신고 기록을 확인할 수 없습니다.", 409,
                                        "PROBLEM_REPORT_OWNER_MISMATCH")
                return {"id": report_id, "status": existing.get("status"), "already_reported": True}
            transaction.create(report_ref, {
                "id": report_id, "owner_id": reporter_id, "reporter_id": reporter_id,
                "reported_owner_id": share.get("owner_id"), "share_id": share_id,
                "share_title": share.get("title", ""), "reason": reason.strip(),
                "status": "open", "created_at": now, "updated_at": now,
                "reviewed_at": None, "reviewer_uid": None, "review_note": None,
            })
            transaction.create(audit_ref, {
                "actor_id": reporter_id, "action": "problem_share_report",
                "target_type": "problem_share", "target_id": share_id,
                "details": {"report_id": report_id}, "created_at": now,
            })
            return {"id": report_id, "status": "open", "already_reported": False}

        return submit(db.transaction())

    def list_problem_share_reports(self, actor):
        self._teacher(actor)
        try:
            self.games._reviewer_uid(actor)
        except IdentityError:
            return {"reports": [], "reviewer": False}
        rows = []
        for snap in (self.learning.db.collection("problemShareReports")
                     .where("status", "in", ["open", "dismissed", "withdrawn"])
                     .limit(200).stream()):
            row = snap.to_dict() or {}
            row["id"] = snap.id
            row["report_type"] = "problem"
            rows.append(row)
        for snap in (self.learning.db.collection("serverGameShareReports")
                     .where("status", "in", ["open", "dismissed", "withdrawn"])
                     .limit(200).stream()):
            row = snap.to_dict() or {}
            row["id"] = snap.id
            row["report_type"] = "server_game"
            rows.append(row)
        for snap in (self.learning.db.collection("gameContentShareReports")
                     .where("status", "in", ["open", "dismissed", "withdrawn"])
                     .limit(200).stream()):
            row = snap.to_dict() or {}
            row["id"] = snap.id
            row["report_type"] = "game_content"
            rows.append(row)
        for row in self.games.list_game_share_reports(actor).get("reports", []):
            rows.append({**row, "report_type": "game"})
        rows.sort(key=lambda row: _iso_text(row.get("created_at")), reverse=True)
        return {"reports": rows, "reviewer": True}

    def report_game_share(self, actor, share_id, payload):
        static_share = self._game_share_doc(actor, str(share_id or ""))
        if static_share:
            return self.games.report_game_share(actor, share_id, payload)
        service = self._server_game_service()
        if service is None:
            raise IdentityError("신고할 수 있는 게시 중인 게임을 찾을 수 없습니다.", 404,
                                "SHARED_GAME_NOT_FOUND")
        reporter_id = self._teacher(actor)
        record = service.marketplace_share_record(actor, share_id)
        doc, metadata = record["submission"], record["share"]
        if doc.get("owner_id") == reporter_id:
            raise IdentityError("본인이 게시한 게임은 신고할 수 없습니다. 게시 철회를 이용해 주세요.",
                                400, "CANNOT_REPORT_OWN_GAME")
        reason = payload.get("reason") if isinstance(payload, dict) else None
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500:
            raise IdentityError("신고 사유는 1~500자로 입력해 주세요.", 400, "INVALID_REPORT_REASON")
        db = self.learning.db
        report_id = hashlib.sha256(f"{reporter_id}:server_game:{share_id}".encode("utf-8")).hexdigest()
        report_ref = db.collection("serverGameShareReports").document(report_id)
        audit_ref = db.collection("auditLogs").document(hashlib.sha256(
            f"server-game-report:{report_id}".encode("utf-8")).hexdigest()[:32])
        now = datetime.now(timezone.utc)

        @self.learning.identity._transactional
        def submit(transaction):
            share_ref = db.collection("serverGameSubmissions").document(share_id)
            share_snap = share_ref.get(transaction=transaction)
            current = share_snap.to_dict() if share_snap.exists else None
            if not current or not service._marketplace_share_is_current(current):
                raise IdentityError("신고할 수 있는 게시 중인 게임을 찾을 수 없습니다.", 404,
                                    "SHARED_GAME_NOT_FOUND")
            existing_snap = report_ref.get(transaction=transaction)
            existing = existing_snap.to_dict() if existing_snap.exists else None
            if existing:
                if existing.get("reporter_id") != reporter_id or existing.get("share_id") != share_id:
                    raise IdentityError("기존 신고 기록을 확인할 수 없습니다.", 409,
                                        "GAME_REPORT_OWNER_MISMATCH")
                return {"id": report_id, "status": existing.get("status"), "already_reported": True}
            transaction.create(report_ref, {
                "id": report_id, "owner_id": reporter_id, "reporter_id": reporter_id,
                "reported_owner_id": current.get("owner_id"), "share_id": share_id,
                "share_type": "server_game", "share_title": current.get("title", ""),
                "reason": reason.strip(), "status": "open", "created_at": now,
                "updated_at": now, "reviewed_at": None, "reviewer_uid": None,
                "review_note": None,
            })
            transaction.create(audit_ref, {
                "actor_id": reporter_id, "action": "server_game_share_report",
                "target_type": "server_game_share", "target_id": share_id,
                "details": {"report_id": report_id}, "created_at": now,
            })
            return {"id": report_id, "status": "open", "already_reported": False}

        return submit(db.transaction())

    def report_game_content_share(self, actor, share_id, payload):
        """Same rules as the app API report (one report per teacher and share)."""
        reporter_id = self._teacher(actor)
        from .game_content_shares import report_share
        return report_share(self.learning.db, self.learning.identity._transactional,
                            reporter_id, share_id, payload)

    def review_problem_share_report(self, actor, report_id, payload):
        reviewer_uid = self.games._reviewer_uid(actor)
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", str(report_id or "")):
            raise IdentityError("신고 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        if not isinstance(payload, dict) or payload.get("decision") not in {"dismissed", "withdrawn"}:
            raise IdentityError("검토 결과를 선택해 주세요.", 400, "INVALID_REPORT_DECISION")
        note = payload.get("note", "")
        if not isinstance(note, str) or len(note.strip()) > 500:
            raise IdentityError("검토 메모는 500자 이내로 입력해 주세요.", 400, "INVALID_REPORT_NOTE")
        db = self.learning.db
        report_ref = db.collection("problemShareReports").document(report_id)
        server_report_ref = db.collection("serverGameShareReports").document(report_id)
        game_report_ref = db.collection("gameShareReports").document(report_id)
        content_report_ref = db.collection("gameContentShareReports").document(report_id)
        audit_ref = db.collection("auditLogs").document(hashlib.sha256(
            f"problem-report-review:{report_id}:{reviewer_uid}".encode("utf-8")).hexdigest()[:32])
        now = datetime.now(timezone.utc)
        decided = {}

        @self.learning.identity._transactional
        def decide(transaction):
            report_snap = report_ref.get(transaction=transaction)
            report_collection = "problemShareReports"
            if not report_snap.exists:
                report_snap = server_report_ref.get(transaction=transaction)
                report_ref_local = server_report_ref
                report_collection = "serverGameShareReports"
            else:
                report_ref_local = report_ref
            if not report_snap.exists:
                report_snap = game_report_ref.get(transaction=transaction)
                report_collection = "gameShareReports"
                report_ref_local = game_report_ref
            if not report_snap.exists:
                report_snap = content_report_ref.get(transaction=transaction)
                report_collection = "gameContentShareReports"
                report_ref_local = content_report_ref
            report = report_snap.to_dict() if report_snap.exists else None
            if not report:
                raise IdentityError("신고 기록을 찾을 수 없습니다.", 404, "MARKETPLACE_REPORT_NOT_FOUND")
            if report.get("status") != "open":
                raise IdentityError("이미 검토가 끝난 신고입니다.", 409, "MARKETPLACE_REPORT_ALREADY_REVIEWED")
            share_type = report.get("share_type") or (
                "server_game" if report_collection == "serverGameShareReports" else
                "game" if report_collection == "gameShareReports" else
                "game_content" if report_collection == "gameContentShareReports" else "problem")
            if (share_type == "game_content") != (report_collection == "gameContentShareReports"):
                raise IdentityError("신고 자료 유형을 확인할 수 없습니다.", 409,
                                    "MARKETPLACE_REPORT_TARGET_CHANGED")
            share_collection = {"problem": "problemShares", "game": "gameShares",
                                "server_game": "serverGameSubmissions",
                                "game_content": "gameContentShares"}.get(share_type)
            if not share_collection:
                raise IdentityError("신고 자료 유형을 확인할 수 없습니다.", 409,
                                    "MARKETPLACE_REPORT_TARGET_CHANGED")
            decided["kind"] = {"server_game": "game"}.get(share_type, share_type)
            share_ref = db.collection(share_collection).document(report.get("share_id", ""))
            share_snap = share_ref.get(transaction=transaction)
            share = share_snap.to_dict() if share_snap.exists else None
            current_share_status = None
            if share:
                current_share_status = ((share.get("marketplace_share") or {}).get("status")
                                        if share_type == "server_game" else share.get("status"))
            if not share or share.get("owner_id") != report.get("reported_owner_id"):
                raise IdentityError("신고 대상 공유 기록을 확인할 수 없습니다.", 409,
                                    "MARKETPLACE_REPORT_TARGET_CHANGED")
            if share_type == "game_content":
                # "withdrawn" from the reviewer hides game content: it leaves the lists and
                # the detail, the publisher sees it as hidden, and it cannot be published again.
                if payload["decision"] == "withdrawn" and current_share_status in {"published", "withdrawn"}:
                    transaction.update(share_ref, {"status": "hidden", "hidden_at": now,
                        "withdrawn_reason": "moderated_report", "updated_at": now})
            elif payload["decision"] == "withdrawn" and current_share_status == "published":
                if share_type == "server_game":
                    metadata = share.get("marketplace_share") or {}
                    transaction.update(share_ref, {"marketplace_share": {**metadata,
                        "status": "withdrawn", "withdrawn_at": now},
                        "marketplace_shared": False, "updated_at": now})
                else:
                    transaction.update(share_ref, {"status": "withdrawn", "withdrawn_at": now,
                        "withdrawn_reason": "moderated_report", "updated_at": now})
            transaction.update(report_ref_local, {
                "status": payload["decision"], "reviewer_uid": reviewer_uid,
                "reviewed_at": now, "review_note": note.strip(), "updated_at": now,
            })
            transaction.create(audit_ref, {
                "actor_id": actor["id"], "action": "marketplace_share_report_review",
                "target_type": "marketplace_share_report", "target_id": report_id,
                "details": {"decision": payload["decision"], "share_id": report["share_id"]},
                "created_at": now,
            })
            return {"id": report_id, "status": payload["decision"],
                    "share_id": report["share_id"]}

        result = decide(db.transaction())
        if payload["decision"] == "withdrawn" and decided.get("kind"):
            # The material left the lists, so its cover goes too. A failure never blocks the decision.
            drop_quietly(lambda kind, share_id: self.covers.drop(kind, share_id), decided["kind"],
                         result.get("share_id"))
        return result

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

    # ------------------------------------------------ A16 copy-and-assign
    @staticmethod
    def _copy_fingerprint(payload):
        keys = ("type", "id", "class_id", "student_id", "starts_at", "due_at",
                "title", "allow_late", "draft", "prompt", "source_version")
        selected = {key: payload.get(key) for key in keys}
        return hashlib.sha256(json.dumps(selected, sort_keys=True, ensure_ascii=False,
                                         separators=(",", ":")).encode("utf-8")).hexdigest()

    @staticmethod
    def _seconds_since(value):
        if isinstance(value, datetime):
            then = value
        elif isinstance(value, str):
            try:
                then = datetime.fromisoformat(value)
            except ValueError:
                return COPY_JOB_PENDING_STALE_SECONDS + 1
        else:
            return COPY_JOB_PENDING_STALE_SECONDS + 1
        if then.tzinfo is None:
            then = then.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - then).total_seconds()

    def _copy_job_ref(self, teacher_id, key):
        job_id = hashlib.sha256(f"{teacher_id}:{key}".encode("utf-8")).hexdigest()
        return self.learning.db.collection("marketplaceCopyJobs").document(job_id), job_id

    def _claim_copy_job(self, teacher_id, key, fingerprint):
        ref, job_id = self._copy_job_ref(teacher_id, key)
        db = self.learning.db
        now = datetime.now(timezone.utc)

        @self.learning.identity._transactional
        def claim(transaction):
            snap = ref.get(transaction=transaction)
            doc = snap.to_dict() if snap.exists else None
            if doc:
                if doc.get("owner_id") != teacher_id:
                    raise IdentityError("복사 작업 기록을 확인할 수 없습니다.", 409,
                                        "COPY_ASSIGN_CONFLICT")
                if doc.get("request_fingerprint") != fingerprint:
                    raise IdentityError("같은 중복 방지 키로 다른 요청을 보낼 수 없습니다.", 409,
                                        "COPY_ASSIGN_IDEMPOTENCY_CONFLICT")
                if doc.get("status") == "completed":
                    return {"duplicate": True, "result": doc.get("result") or {},
                            "job_id": job_id}
                if (doc.get("status") == "pending"
                        and self._seconds_since(doc.get("updated_at"))
                        < COPY_JOB_PENDING_STALE_SECONDS):
                    return {"in_progress": True, "job_id": job_id}
                transaction.update(ref, {
                    "status": "pending", "updated_at": now, "error_code": None})
                return {"job_id": job_id, "progress": doc.get("progress") or {}}
            transaction.create(ref, {
                "id": job_id, "owner_id": teacher_id, "key": key,
                "request_fingerprint": fingerprint, "status": "pending",
                "progress": {}, "result": None, "error_code": None,
                "created_at": now, "updated_at": now,
            })
            return {"job_id": job_id, "progress": {}}

        outcome = claim(db.transaction())
        if outcome.get("duplicate"):
            result = copy.deepcopy(outcome.get("result") or {})
            result["duplicate"] = True
            return {"duplicate": True, "result": result, "job_id": outcome["job_id"]}
        if outcome.get("in_progress"):
            raise IdentityError("같은 복사·배정 요청을 처리 중입니다. 잠시 후 새로 고쳐 확인해 주세요.",
                                409, "COPY_ASSIGN_IN_PROGRESS")
        return outcome

    def _set_copy_job(self, job_id, **changes):
        changes["updated_at"] = datetime.now(timezone.utc)
        self.learning.db.collection("marketplaceCopyJobs").document(job_id).update(changes)

    def _problem_copy_review(self, teacher_id, problem_ids):
        """Return whether every imported copy can be published without review."""
        review_required = False
        reason = ""
        for problem_id in problem_ids:
            snap = self.learning.db.collection("problems").document(problem_id).get()
            problem = snap.to_dict() if snap.exists else None
            if not problem or problem.get("author_id") != teacher_id:
                raise IdentityError("가져온 사본을 확인할 수 없습니다. 다시 시도해 주세요.", 409,
                                    "COPY_ASSIGN_COPY_MISSING")
            try:
                self.learning.assessment._require_learning_review(problem, teacher_id)
            except IdentityError as error:
                if error.status != 409:
                    raise
                review_required = True
                reason = reason or error.code
        return review_required, reason

    def _copy_problem_and_assign(self, actor, teacher_id, share_id, payload, job, key):
        progress = job.get("progress") or {}
        share = self._problem_share_doc(share_id)
        if not share:
            raise IdentityError("철회되었거나 게시 중이 아닌 문항은 복사할 수 없습니다.", 409,
                                "SHARED_PROBLEM_NOT_FOUND")
        if payload.get("source_version") and payload["source_version"] != share.get("version"):
            raise IdentityError("미리 본 자료 버전과 현재 게시 버전이 다릅니다. 새로 고쳐 주세요.",
                                409, "VERSION_MISMATCH")
        problem_ids = progress.get("problem_ids")
        if not isinstance(problem_ids, list) or not problem_ids:
            detail = self.learning.get_problem_share(actor, share_id)
            package = detail["package"]
            preview = self.learning.preview_problem_package(actor, package)
            imported = self.learning.import_problem_package(actor, {
                "package": package, "preview_hash": preview["preview_hash"],
                "reviewed": True, "share_id": share_id,
                "_migration_key": hashlib.sha256(
                    f"marketplace-copy:{teacher_id}:{key}:problem".encode("utf-8")).hexdigest(),
            })
            if isinstance(imported.get("problems"), list):
                problem_ids = [row.get("id") for row in imported["problems"]
                               if isinstance(row, dict) and row.get("id")]
            else:
                problem_ids = [imported.get("id")]
            problem_ids = [value for value in problem_ids if isinstance(value, str) and value]
            if not problem_ids:
                raise IdentityError("가져온 문항 사본을 확인할 수 없습니다.", 409,
                                    "COPY_ASSIGN_COPY_MISSING")
            now = datetime.now(timezone.utc)
            provenance = {
                "share_id": share_id, "share_version": share.get("version", ""),
                "content_sha256": share.get("content_sha256", ""),
                "imported_at": now, "review_status_at_import": self._review(share, "problem")["status"],
            }
            for problem_id in problem_ids:
                self.learning.db.collection("problems").document(problem_id).update(
                    {"marketplace_source": copy.deepcopy(provenance)})
            progress = {"problem_ids": problem_ids,
                        "problem_count": len(problem_ids),
                        "source": {"title": share.get("title", ""),
                                   "version": share.get("version", ""),
                                   "content_sha256": share.get("content_sha256", "")}}
            self._set_copy_job(job["job_id"], progress=progress)
        else:
            for problem_id in problem_ids:
                snap = self.learning.db.collection("problems").document(problem_id).get()
                if (not snap.exists
                        or (snap.to_dict() or {}).get("author_id") != teacher_id):
                    raise IdentityError("가져온 사본이 삭제되어 다시 가져와야 합니다.", 409,
                                        "COPY_ASSIGN_COPY_MISSING")

        review_required, review_reason = self._problem_copy_review(teacher_id, problem_ids)
        requested_draft = payload.get("draft")
        draft = review_required if requested_draft is None else requested_draft is True
        forced_draft = review_required and requested_draft is False
        if forced_draft:
            draft = True
        assignment_payload = {
            "class_id": payload.get("class_id"),
            "starts_at": payload.get("starts_at"),
            "due_at": payload.get("due_at"),
            "student_id": payload.get("student_id"),
            "allow_late": payload.get("allow_late") is True,
            "draft": draft,
        }
        assignment = progress.get("assignment")
        if not assignment:
            if len(problem_ids) == 1:
                assignment = self.learning.assessment.create_assignment(actor, {
                    **assignment_payload, "problem_id": problem_ids[0],
                    "_migration_key": hashlib.sha256(
                        f"marketplace-copy:{teacher_id}:{key}:assignment".encode("utf-8")).hexdigest(),
                })
            else:
                assignment = self.learning.assessment.create_bundle(actor, {
                    **assignment_payload, "problem_ids": problem_ids,
                    "title": payload.get("title") or share.get("title") or "가져온 문항 묶음",
                    "_migration_key": hashlib.sha256(
                        f"marketplace-copy:{teacher_id}:{key}:bundle".encode("utf-8")).hexdigest(),
                })
                assignment["status"] = "draft" if draft else "published"
            progress["assignment"] = assignment
            self._set_copy_job(job["job_id"], progress=progress)
        return {
            "type": "problem", "share_id": share_id,
            "source": progress.get("source") or {
                "title": share.get("title", ""), "version": share.get("version", ""),
                "content_sha256": share.get("content_sha256", "")},
            "copy": {"problem_ids": problem_ids, "problem_count": len(problem_ids),
                     "bundle": len(problem_ids) > 1},
            "assignment": assignment,
            "review": {
                "required": review_required, "draft": draft,
                "forced_draft": forced_draft,
                "reason": review_reason,
                "source_status": self._review(share, "problem")["status"],
                "message": ("가져온 사본은 교육과정·학생용 문장 검수가 끝나지 않아 초안으로 "
                            "배정했습니다. 검수를 마친 뒤 학생에게 공개해 주세요."
                            if review_required else
                            "검수 조건이 충족되어 선택한 상태로 배정했습니다."),
            },
            "visible_to_students": (assignment.get("status") == "published"),
        }

    def _copy_builtin_and_assign(self, actor, builtin_id, share_id, payload, job):
        """Add a built-in game to the teacher's console, then assign a reflection."""
        from .game_service import BUILTIN_GAMES
        title = BUILTIN_GAMES[builtin_id]["title"]
        if payload.get("source_version") and payload["source_version"] != BUILTIN_GAME_VERSION:
            raise IdentityError("미리 본 자료 버전과 현재 게시 버전이 다릅니다. 새로 고쳐 주세요.",
                                409, "VERSION_MISMATCH")
        progress = job.get("progress") or {}
        if not progress.get("module_id"):
            self.games.set_builtin_in_library(actor, builtin_id, True)
            progress = {"module_id": builtin_id,
                        "source": {"title": title, "version": BUILTIN_GAME_VERSION,
                                   "content_sha256": "", "source_module_id": builtin_id,
                                   "source_type": "builtin"}}
            self._set_copy_job(job["job_id"], progress=progress)
        assignment = progress.get("assignment")
        if not assignment:
            assignment = self.learning.assign_game_reflection(actor, {
                "class_id": payload.get("class_id"), "game_id": builtin_id,
                "title": payload.get("title") or "게임에서 배운 점",
                "prompt": payload.get("prompt") or "게임을 하면서 새롭게 알게 된 사실이나 친구와 협동한 경험을 적어 보세요.",
                "starts_at": payload.get("starts_at"), "due_at": payload.get("due_at"),
                "student_id": payload.get("student_id"),
                "allow_late": payload.get("allow_late") is True,
                "draft": payload.get("draft") is True,
            })
            progress["assignment"] = assignment
            self._set_copy_job(job["job_id"], progress=progress)
        return {
            "type": "game", "share_id": share_id, "source": progress["source"],
            "copy": {"module_id": builtin_id, "status": "installed", "runnable": True,
                     "approval_basis": "builtin", "install_contract": "builtin_library"},
            "assignment": assignment,
            "review": {
                "required": False, "draft": False, "forced_draft": False,
                "source_status": "approved",
                "message": "기본 제공 게임을 게임 관제실에 담고 성찰 활동을 학급에 배정했습니다.",
            },
            "visible_to_students": _game_assignment_visible(assignment),
        }

    def _copy_game_and_assign(self, actor, teacher_id, share_id, payload, job, key):
        builtin_id = self._builtin_game_id(share_id)
        if builtin_id:
            return self._copy_builtin_and_assign(actor, builtin_id, share_id, payload, job)
        share = self._game_share_doc(actor, share_id)
        server_source = None
        if not share:
            raw_snap = self.games.db.collection("gameShares").document(share_id).get()
            raw = raw_snap.to_dict() if raw_snap.exists else None
            if raw:
                if raw.get("status") != "published":
                    raise IdentityError("철회된 공유 게임은 복사할 수 없습니다.", 409,
                                        "SHARED_GAME_WITHDRAWN")
                raise IdentityError("승인이 취소되었거나 변경된 게임은 복사할 수 없습니다.", 409,
                                    "SHARED_GAME_APPROVAL_REVOKED")
            service = self._server_game_service()
            if service is None:
                raise IdentityError("공유 중인 게임을 찾을 수 없습니다.", 404,
                                    "SHARED_GAME_NOT_FOUND")
            # A16: a server game is copied by installing the approved immutable
            # runtime into the teacher's account; the bytes are not duplicated.
            # Revoked/unapproved/unrunnable sources fail here, not at launch.
            server_source = service.marketplace_install_source(actor, share_id)
            share = server_source["share"]
        if payload.get("source_version") and payload["source_version"] != share.get("version"):
            raise IdentityError("미리 본 자료 버전과 현재 게시 버전이 다릅니다. 새로 고쳐 주세요.",
                                409, "VERSION_MISMATCH")
        progress = job.get("progress") or {}
        module_id = progress.get("module_id")

        if server_source is not None:
            if not module_id:
                installed = service.install_server_game(actor, share_id, {"reviewed": True})
                module_id = installed.get("install_id") or installed.get("module_id")
                if not module_id:
                    raise IdentityError("서버형 게임 설치 결과를 확인할 수 없습니다.", 409,
                                        "SERVER_GAME_INSTALL_FAILED")
                progress = {
                    "module_id": module_id,
                    "source": {"title": server_source["submission"].get("title", ""),
                               "version": share.get("version", ""),
                               "content_sha256": share.get("package_hash", ""),
                               "source_module_id": server_source["submission"].get(
                                   "source_module_id"),
                               "source_type": "approved_server_submission"},
                    "approval_basis": "approved_server_submission",
                    "runnable": True,
                }
                self._set_copy_job(job["job_id"], progress=progress)
            else:
                module_snap = self.games.db.collection("gameModules").document(module_id).get()
                module = module_snap.to_dict() if module_snap.exists else {}
                if (not module or module.get("owner_id") != teacher_id
                        or module.get("status") != "installed"):
                    raise IdentityError("설치된 서버형 게임 사본을 확인할 수 없습니다. 다시 시도해 주세요.",
                                        409, "SERVER_GAME_MODULE_MISSING")
            assignment = progress.get("assignment")
            if not assignment:
                assignment = self.learning.assign_game_reflection(actor, {
                    "class_id": payload.get("class_id"), "game_id": module_id,
                    "title": payload.get("title") or "게임에서 배운 점",
                    "prompt": payload.get("prompt") or "게임을 하면서 새롭게 알게 된 사실이나 친구와 협동한 경험을 적어 보세요.",
                    "starts_at": payload.get("starts_at"), "due_at": payload.get("due_at"),
                    "student_id": payload.get("student_id"),
                    "allow_late": payload.get("allow_late") is True,
                    "draft": payload.get("draft") is True,
                })
                progress["assignment"] = assignment
                self._set_copy_job(job["job_id"], progress=progress)
            return {
                "type": "game", "share_id": share_id,
                "source": progress.get("source") or {
                    "title": server_source["submission"].get("title", ""),
                    "version": share.get("version", ""),
                    "content_sha256": share.get("package_hash", "")},
                "copy": {"module_id": module_id, "status": "installed", "runnable": True,
                         "approval_basis": "approved_server_submission",
                         "install_contract": "install_server_game"},
                "assignment": assignment,
                "review": {
                    "required": False, "draft": False, "forced_draft": False,
                    "source_status": "approved_server_submission",
                    "message": ("승인된 서버형 게임을 내 계정에 설치하고 성찰 활동을 학급에 "
                                "배정했습니다. 수업 시작은 기존 게임 운영실의 실행 경로에서 "
                                "이 설치 ID로 진행합니다."),
                },
                "visible_to_students": _game_assignment_visible(assignment),
            }

        if not module_id:
            installed = self.games.install_game_share(actor, share_id, {"reviewed": True})
            module_id = installed.get("module_id")
            progress = {"module_id": module_id,
                        "source": {"title": share.get("title", ""),
                                   "version": share.get("version", ""),
                                   "content_sha256": share.get("package_hash", ""),
                                   "source_module_id": installed.get("source_module_id"),
                                   "source_type": installed.get("source_type")}}
            self._set_copy_job(job["job_id"], progress=progress)
        assignment = progress.get("assignment")
        if not assignment:
            assignment = self.learning.assign_game_reflection(actor, {
                "class_id": payload.get("class_id"), "game_id": module_id,
                "title": payload.get("title") or "게임에서 배운 점",
                "prompt": payload.get("prompt") or "게임을 하면서 새롭게 알게 된 사실이나 친구와 협동한 경험을 적어 보세요.",
                "starts_at": payload.get("starts_at"), "due_at": payload.get("due_at"),
                "student_id": payload.get("student_id"),
                "allow_late": payload.get("allow_late") is True,
                "draft": payload.get("draft") is True,
            })
            progress["assignment"] = assignment
            self._set_copy_job(job["job_id"], progress=progress)
        runnable = bool(share.get("source_type") in READY_SOURCES)
        return {
            "type": "game", "share_id": share_id,
            "source": progress.get("source") or {
                "title": share.get("title", ""), "version": share.get("version", ""),
                "content_sha256": share.get("package_hash", "")},
            "copy": {"module_id": module_id, "status": "installed",
                     "runnable": runnable,
                     "approval_basis": share.get("source_type", "")},
            "assignment": assignment,
            "review": {
                "required": False, "draft": False, "forced_draft": False,
                "source_status": self._review(share, "game")["status"],
                "message": ("승인된 정적 게임을 내 게임 목록에 설치하고 성찰 활동을 "
                            "학급에 배정했습니다." if runnable else
                            "게임 사본을 설치했지만 승인 출처가 확인되지 않아 온라인 실행 "
                            "가능 여부를 보장하지 않습니다."),
            },
            "visible_to_students": _game_assignment_visible(assignment),
        }

    def copy_and_assign(self, actor, payload):
        """A16: copy one published share, then create a class activity immediately.

        The source snapshot, version and review evidence are preserved. An
        imported problem whose learning review is incomplete can only become a
        draft assignment; the response says so instead of claiming it is live.
        """
        teacher_id = self._teacher(actor)
        if not isinstance(payload, dict):
            raise IdentityError("복사·배정 요청을 확인해 주세요.", 400, "INVALID_REQUEST")
        if payload.get("reviewed") is not True:
            raise IdentityError("내용과 출처를 확인한 뒤 복사·배정할 수 있습니다.", 400,
                                "COPY_REVIEW_REQUIRED")
        idempotency_key = payload.get("idempotency_key")
        if not isinstance(idempotency_key, str) or not COPY_JOB_KEY_PATTERN.fullmatch(idempotency_key):
            raise IdentityError("중복 방지 키를 확인해 주세요.", 400, "IDEMPOTENCY_KEY_REQUIRED")
        share_type = payload.get("type")
        share_id = str(payload.get("id") or "")
        if share_type not in {"problem", "game"} or not re.fullmatch(
                r"[A-Za-z0-9_-]{1,200}", share_id):
            raise IdentityError("복사할 자료 유형과 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        if not isinstance(payload.get("class_id"), str) or not payload["class_id"].strip():
            raise IdentityError("배정할 학급을 선택해 주세요.", 400, "INVALID_REQUEST")
        self._require_share_access(actor, share_type, share_id)
        fingerprint = self._copy_fingerprint(payload)
        job = self._claim_copy_job(teacher_id, idempotency_key, fingerprint)
        if job.get("duplicate"):
            return job["result"]
        try:
            if share_type == "problem":
                result = self._copy_problem_and_assign(
                    actor, teacher_id, share_id, payload, job, idempotency_key)
            else:
                result = self._copy_game_and_assign(
                    actor, teacher_id, share_id, payload, job, idempotency_key)
            result["duplicate"] = False
            self._set_copy_job(job["job_id"], status="completed", result=result,
                               progress=None, error_code=None)
            self._record_usage(teacher_id, share_type, share_id, "copy_assign")
            return result
        except Exception as error:
            try:
                self._set_copy_job(job["job_id"], status="failed",
                                   error_code=getattr(error, "code", "COPY_ASSIGN_FAILED"))
            except Exception:
                pass
            raise

    @staticmethod
    def _file_stem(title):
        stem = re.sub(r"[^\w가-힣-]+", "-", str(title)[:60]).strip("-") or "share"
        return stem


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
