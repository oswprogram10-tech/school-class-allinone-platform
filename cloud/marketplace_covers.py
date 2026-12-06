"""Marketplace cover pictures (MKCOVER): one optional cover per shared material.

One helper serves the four kinds (``problem``, ``game``, ``class_material``,
``game_content``). A cover is made in the teacher's browser (webp, long side at most
960px, ratio between 2:3 and 4:3) and stored like the class exhibition covers: the
server only validates it with ``validate_media_content`` and the same size, hash and
integrity rules as ``ClassExhibitionService.set_cover`` / ``read_cover``.

Storage reuses the ``_write_bytes`` / ``_read_bytes`` / ``_delete_bytes`` helpers of
``ClassMaterialsService`` (the bucket the marketplace materials already use); the
helper only needs an object that offers those three methods.

Documents ``marketplaceCovers/<sha256(kind:share_id)[:32]>`` hold the metadata. No
client can read them (Firestore rules deny everything). Responses never carry the
owner id, the storage path or the hash; only ``cover: {w, h, v}``.
"""
import base64
import binascii
import hashlib
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .evaluation_media import validate_media_content
from .identity import IdentityError
from . import core_store

_LOG = logging.getLogger(__name__)

COLLECTION = "marketplaceCovers"
STORAGE_PREFIX = "marketplace-covers/"
KINDS = frozenset({"problem", "game", "class_material", "game_content"})
MAX_COVER_BYTES = 300 * 1024
MAX_LONG_SIDE = 960
COVER_FILE_NAME = "cover.webp"
COVER_MIME = "image/webp"
IN_QUERY_LIMIT = 30  # Firestore "in" takes at most 30 values
SHARE_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,200}")


def cover_doc_id(kind: str, share_id: str) -> str:
    return hashlib.sha256(f"{kind}:{share_id}".encode("utf-8")).hexdigest()[:32]


def _as_datetime(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None


def cover_version(doc: Dict[str, Any]) -> str:
    """Short value that changes whenever the cover is replaced (cache buster)."""
    stamp = _as_datetime(doc.get("updated_at"))
    return format(int(stamp.timestamp() * 1000), "x") if stamp else "0"


def ratio_in_range(width: int, height: int) -> bool:
    """Height over width between 0.75 (4:3 wide) and 1.5 (2:3 tall), both included."""
    return 4 * height >= 3 * width and 2 * height <= 3 * width


def webp_dimensions(content: bytes):
    """``(width, height)`` from a webp header, or None when it cannot be read."""
    try:
        if len(content) < 30 or content[:4] != b"RIFF" or content[8:12] != b"WEBP":
            return None
        kind = content[12:16]
        if kind == b"VP8X":
            width = 1 + int.from_bytes(content[24:27], "little")
            height = 1 + int.from_bytes(content[27:30], "little")
            return width, height
        if kind == b"VP8 ":
            if content[23:26] != b"\x9d\x01\x2a":
                return None
            return (int.from_bytes(content[26:28], "little") & 0x3FFF,
                    int.from_bytes(content[28:30], "little") & 0x3FFF)
        if kind == b"VP8L":
            if content[20] != 0x2F:
                return None
            bits = int.from_bytes(content[21:25], "little")
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    except (IndexError, ValueError):
        return None
    return None


class MemoryBlobStore:
    """Tiny in-memory stand-in with the three storage helpers (tests and bucket-less runs)."""

    def __init__(self):
        self.blobs: Dict[str, bytes] = {}

    def _write_bytes(self, path, data):
        self.blobs[path] = data

    def _read_bytes(self, path):
        return self.blobs.get(path)

    def _delete_bytes(self, path):
        self.blobs.pop(path, None)


def drop_quietly(hook, kind: str, share_id: str) -> None:
    """Call a ``cover_drop(kind, share_id)`` hook; a failure never reaches the caller.

    The log line carries no id, title or error text.
    """
    if not callable(hook):
        return
    try:
        hook(kind, share_id)
    except Exception:
        _LOG.warning("marketplace_cover_drop_failed")


class MarketplaceCovers:
    """Cover documents and bytes. ``market`` is the MarketplaceService (owner, visibility, reviewer)."""

    def __init__(self, db, storage, market=None, clock=None):
        self.db = db
        self.storage = storage
        self.market = market
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    # ------------------------------------------------------------------ helpers
    def _ref(self, kind, share_id):
        return self.db.collection(COLLECTION).document(cover_doc_id(kind, share_id))

    def _load(self, kind, share_id):
        snap = self._ref(kind, share_id).get()
        return (snap.to_dict() or {}) if snap.exists else None

    @staticmethod
    def _kind_and_id(kind, share_id, status=400, code="INVALID_REQUEST"):
        if kind not in KINDS or not isinstance(share_id, str) or not SHARE_ID_RE.fullmatch(share_id):
            raise IdentityError("자료 종류와 ID를 확인해 주세요.", status, code)
        return kind, share_id

    def _audit(self, action, kind, share_id, actor_key, actor_value, now):
        core_store.audit_log_doc(self.db, uuid.uuid4().hex).set({
            "action": action, "kind": kind, "share_id": share_id, actor_key: actor_value, "at": now})

    def _delete_file(self, path):
        if isinstance(path, str) and path.startswith(STORAGE_PREFIX):
            self.storage._delete_bytes(path)

    # --------------------------------------------------------------------- save
    def save(self, actor: Dict[str, Any], payload: Any) -> Dict[str, Any]:
        teacher_id = self.market._teacher(actor)
        if not isinstance(payload, dict):
            raise IdentityError("표지 요청을 확인해 주세요.", 400, "INVALID_REQUEST")
        kind, share_id = self._kind_and_id(payload.get("kind"), payload.get("share_id"))
        if kind == "game" and self.market._builtin_game_id(share_id):
            raise IdentityError("기본 제공 자료에는 표지를 올릴 수 없습니다.", 400, "COVER_BUILTIN_NOT_ALLOWED")
        owner_id = self.market._cover_owner(kind, share_id)
        if owner_id is None:
            raise IdentityError("표지를 넣을 자료를 찾을 수 없습니다.", 404, "MARKETPLACE_ITEM_NOT_FOUND")
        if owner_id != teacher_id:
            raise IdentityError("자료를 올린 교사만 표지를 바꿀 수 있습니다.", 403, "ACCESS_DENIED")
        now = self._clock()
        existing = self._load(kind, share_id)
        if payload.get("clear") is True:
            if existing:
                self._delete_file(existing.get("media_path"))
                self._ref(kind, share_id).delete()
            self._audit("marketplace_cover_clear", kind, share_id, "actor_id", teacher_id, now)
            return {"kind": kind, "share_id": share_id, "cover": None}
        data_b64 = payload.get("data_base64")
        if not isinstance(data_b64, str) or not data_b64 or len(data_b64) > (MAX_COVER_BYTES * 4) // 3 + 16:
            raise IdentityError("표지 그림은 300KB 이하여야 합니다.", 413, "REQUEST_TOO_LARGE")
        try:
            content = base64.b64decode(data_b64, validate=True)
        except (binascii.Error, ValueError):
            raise IdentityError("표지 그림 데이터를 확인해 주세요.", 400, "INVALID_REQUEST")
        if len(content) > MAX_COVER_BYTES:
            raise IdentityError("표지 그림은 300KB 이하여야 합니다.", 413, "REQUEST_TOO_LARGE")
        validate_media_content(content, COVER_FILE_NAME, COVER_MIME, "image")
        width, height = payload.get("width"), payload.get("height")
        if (type(width) is not int or type(height) is not int or width < 1 or height < 1
                or max(width, height) > MAX_LONG_SIDE):
            raise IdentityError("표지 그림 크기는 긴 변 960픽셀 이하의 정수여야 합니다.", 400, "COVER_SIZE_INVALID")
        if not ratio_in_range(width, height):
            raise IdentityError("표지 비율은 2:3(세로로 긴 그림)에서 4:3(가로로 긴 그림) 사이여야 합니다.", 400,
                                "COVER_RATIO_INVALID")
        real = webp_dimensions(content)
        if real is not None and real != (width, height):
            raise IdentityError("표지 그림의 실제 크기가 알린 크기와 다릅니다.", 400, "COVER_SIZE_MISMATCH")
        path = STORAGE_PREFIX + uuid.uuid4().hex + ".webp"
        self.storage._write_bytes(path, content)
        doc = {"kind": kind, "share_id": share_id, "owner_id": teacher_id, "media_path": path,
               "byte_size": len(content), "sha256": hashlib.sha256(content).hexdigest(),
               "width": width, "height": height, "status": "active",
               "created_at": (existing or {}).get("created_at") or now, "updated_at": now}
        try:
            self._ref(kind, share_id).set(doc)
        except Exception:
            self._delete_file(path)
            raise
        if existing and existing.get("media_path") != path:
            self._delete_file(existing.get("media_path"))
        self._audit("marketplace_cover_set", kind, share_id, "actor_id", teacher_id, now)
        return {"kind": kind, "share_id": share_id,
                "cover": {"w": width, "h": height, "v": cover_version(doc)}, "byte_size": len(content)}

    # --------------------------------------------------------------------- read
    def read(self, actor: Dict[str, Any], kind: Any, share_id: Any) -> Dict[str, Any]:
        teacher_id = self.market._teacher(actor)
        missing = IdentityError("표지를 찾을 수 없습니다.", 404, "MARKETPLACE_COVER_MISSING")
        try:
            kind, share_id = self._kind_and_id(kind, share_id)
        except IdentityError:
            raise missing
        if kind == "game" and self.market._builtin_game_id(share_id):
            raise missing
        doc = self._load(kind, share_id)
        if not doc or doc.get("status") != "active" or not doc.get("media_path"):
            raise missing
        shown = self.market._visible_row(actor, teacher_id, kind, share_id) is not None
        if not shown and self.market._cover_owner(kind, share_id) != teacher_id:
            raise missing
        path = doc["media_path"]
        if not isinstance(path, str) or not path.startswith(STORAGE_PREFIX):
            raise missing
        data = self.storage._read_bytes(path)
        if data is None:
            raise missing
        size = doc.get("byte_size")
        if (type(size) is not int or len(data) != size or len(data) > MAX_COVER_BYTES
                or (doc.get("sha256") and hashlib.sha256(data).hexdigest() != doc["sha256"])):
            raise IdentityError("표지 파일의 무결성을 확인하지 못했습니다.", 409, "MARKETPLACE_COVER_TAMPERED")
        return {"data": data, "content_type": COVER_MIME, "filename": COVER_FILE_NAME,
                "version": cover_version(doc)}

    # ----------------------------------------------------------------- reviewer
    def remove_by_reviewer(self, actor: Dict[str, Any], payload: Any) -> Dict[str, Any]:
        reviewer_uid = self.market.games._reviewer_uid(actor)
        if not isinstance(payload, dict):
            raise IdentityError("표지 요청을 확인해 주세요.", 400, "INVALID_REQUEST")
        kind, share_id = self._kind_and_id(payload.get("kind"), payload.get("share_id"))
        doc = self._load(kind, share_id)
        if not doc or doc.get("status") != "active":
            raise IdentityError("내릴 표지가 없습니다.", 404, "MARKETPLACE_COVER_MISSING")
        now = self._clock()
        self._delete_file(doc.get("media_path"))
        self._ref(kind, share_id).update({"status": "removed", "media_path": None, "removed_by": reviewer_uid,
                                          "updated_at": now})
        self._audit("marketplace_cover_moderated", kind, share_id, "reviewer_uid", reviewer_uid, now)
        return {"kind": kind, "share_id": share_id, "removed": True}

    # --------------------------------------------------------------------- drop
    def drop(self, kind: str, share_id: str) -> bool:
        """Erase a cover (document and file) when its material is withdrawn or deleted.

        Never raises: a failure here must not block the withdrawal. The log line carries
        no id, title or error text.
        """
        try:
            if kind not in KINDS or not isinstance(share_id, str) or not share_id:
                return False
            doc = self._load(kind, share_id)
            if doc is None:
                return False
            self._delete_file(doc.get("media_path"))
            self._ref(kind, share_id).delete()
            return True
        except Exception:
            _LOG.warning("marketplace_cover_drop_failed")
            return False

    # --------------------------------------------------------------- list rows
    def attach(self, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Set ``row["cover"] = {w, h, v} | None`` on every row, one batched read per kind.

        Rows are the search/detail/popular rows (``type`` and ``id``). Built-in games have no
        cover. A failure leaves ``cover`` empty and never breaks the list.
        """
        wanted: Dict[str, List[str]] = {}
        for row in rows:
            if not isinstance(row, dict):
                continue
            row["cover"] = None
            kind, share_id = row.get("type"), row.get("id")
            if (kind in KINDS and isinstance(share_id, str) and share_id
                    and row.get("runtime") != "builtin" and row.get("source_type") != "builtin"):
                wanted.setdefault(kind, [])
                if share_id not in wanted[kind]:
                    wanted[kind].append(share_id)
        found: Dict[Any, Dict[str, Any]] = {}
        try:
            for kind, ids in wanted.items():
                for start in range(0, len(ids), IN_QUERY_LIMIT):
                    chunk = ids[start:start + IN_QUERY_LIMIT]
                    query = (self.db.collection(COLLECTION).where("kind", "==", kind)
                             .where("share_id", "in", chunk))
                    for snap in query.stream():
                        doc = snap.to_dict() or {}
                        if (doc.get("status") == "active" and doc.get("media_path")
                                and type(doc.get("width")) is int and type(doc.get("height")) is int):
                            found[(kind, doc.get("share_id"))] = {
                                "w": doc["width"], "h": doc["height"], "v": cover_version(doc)}
        except Exception:
            _LOG.warning("marketplace_cover_lookup_failed")
            return rows
        for row in rows:
            if isinstance(row, dict):
                row["cover"] = found.get((row.get("type"), row.get("id")))
        return rows

    def mine(self, actor: Dict[str, Any]) -> Dict[str, Any]:
        """The covers this teacher owns (for the 'my materials' list)."""
        teacher_id = self.market._teacher(actor)
        items = []
        for snap in self.db.collection(COLLECTION).where("owner_id", "==", teacher_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("status") == "active" and doc.get("media_path"):
                items.append({"kind": doc.get("kind"), "share_id": doc.get("share_id"),
                              "cover": {"w": doc.get("width"), "h": doc.get("height"),
                                        "v": cover_version(doc)}})
        return {"items": items}
