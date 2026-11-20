"""Yearly class exhibitions (EXHIBIT): a class owns several exhibitions, each holding showcase works.

Invariants:
1. The server decides what a student may see. Students only reach exhibitions that are
   "open" or "closed"; "draft" and "archived" exhibitions answer 404 as if they did not exist.
2. Works that predate exhibitions (no ``exhibition_id``) belong to the virtual, unsaved
   exhibition ``"unsorted"`` ("모아 둔 작품"), which counts as open.
3. Covers are made in the teacher's browser (480px webp) and stored as ``classShowcaseMedia``
   rows with ``source == "cover"``; the server only validates them. Quota, byte storage and
   cleanup reuse the SHOW code paths of ``ClassShowcaseService``.
"""
from datetime import date, datetime, timezone
import base64
import binascii
import hashlib
import re
import uuid
from typing import Any, Dict, List, Optional

from .identity import IdentityError
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text
from .evaluation_media import validate_media_content

# Every limit lives here so tests can patch it.
EXHIBITIONS = "classExhibitions"
UNSORTED_ID = "unsorted"
UNSORTED_TITLE = "모아 둔 작품"
MAX_EXHIBITIONS_PER_CLASS = 24          # archived ones included
MAX_COVER_BYTES = 300 * 1024
MAX_TITLE_LENGTH = 40
MAX_DESCRIPTION_LENGTH = 300
THEMES = ("violet", "pink", "coral", "green", "blue", "amber", "teal", "gray")
DEFAULT_THEME = "violet"
VALID_STATUSES = {"draft", "open", "closed", "archived"}
STUDENT_VISIBLE_STATUSES = frozenset({"open", "closed"})
ACTIVE_STATUSES = frozenset({"draft", "open", "closed"})
VALID_LIST_VIEWS = {"active", "archived"}
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
COVER_FILE_NAME = "cover.webp"
COVER_MIME = "image/webp"


def _now():
    return datetime.now(timezone.utc)


def _date_or_none(value: Any, label: str) -> Optional[str]:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_DATE")
    try:
        date.fromisoformat(value)
    except ValueError:
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_DATE")
    return value


def month_label(starts_on: Any) -> str:
    if isinstance(starts_on, str) and DATE_RE.fullmatch(starts_on):
        return f"{int(starts_on[5:7])}월"
    return ""


def _sort_key(row: Dict[str, Any]):
    starts = row.get("starts_on")
    return (0 if starts else 1, starts or "", str(row.get("created_at") or ""), row.get("id") or "")


class ClassExhibitionService:
    """Exhibition documents plus the visibility rules the showcase service asks about."""

    def __init__(self, showcase):
        self.showcase = showcase
        self.db = showcase.db

    # -- Documents --------------------------------------------------------------

    def _ref(self, exhibition_id: str):
        return self.db.collection(EXHIBITIONS).document(exhibition_id)

    def _load(self, class_id: str, exhibition_id: Any) -> Dict[str, Any]:
        """Return the stored exhibition of this class or raise 404 (also for another class's id)."""
        exhibition_id = _safe_id(exhibition_id, "전시회 ID")
        snap = self._ref(exhibition_id).get()
        doc = snap.to_dict() if snap.exists else None
        if not doc or doc.get("class_id") != class_id:
            raise IdentityError("전시회를 찾을 수 없습니다.", 404, "EXHIBITION_NOT_FOUND")
        return {**doc, "id": exhibition_id}

    def _class_docs(self, class_id: str) -> List[Dict[str, Any]]:
        return [{**(snap.to_dict() or {}), "id": snap.id}
                for snap in self.db.collection(EXHIBITIONS).where("class_id", "==", class_id).stream()]

    @staticmethod
    def effective_id(item: Dict[str, Any]) -> str:
        value = (item or {}).get("exhibition_id")
        return value if isinstance(value, str) and value else UNSORTED_ID

    @staticmethod
    def student_can_see_doc(doc: Optional[Dict[str, Any]]) -> bool:
        return bool(doc) and doc.get("status") in STUDENT_VISIBLE_STATUSES

    def exhibition_for_item(self, class_id: str, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """The stored exhibition an item belongs to, or None for the virtual unsorted one or a dangling id."""
        exhibition_id = self.effective_id(item)
        if exhibition_id == UNSORTED_ID:
            return None
        snap = self._ref(exhibition_id).get()
        doc = snap.to_dict() if snap.exists else None
        if not doc or doc.get("class_id") != class_id:
            return None
        return {**doc, "id": exhibition_id}

    def item_status_for_student(self, class_id: str, item: Dict[str, Any]) -> str:
        """'open' or 'closed' when a student may reach the item's exhibition, otherwise ''."""
        if self.effective_id(item) == UNSORTED_ID:
            return "open"
        doc = self.exhibition_for_item(class_id, item)
        return doc["status"] if self.student_can_see_doc(doc) else ""

    def require_student_item_visible(self, class_id: str, item: Dict[str, Any]) -> str:
        status = self.item_status_for_student(class_id, item)
        if not status:
            raise IdentityError("전시회를 찾을 수 없습니다.", 404, "EXHIBITION_NOT_FOUND")
        return status

    def require_comment_open(self, class_id: str, item: Dict[str, Any]):
        if self.require_student_item_visible(class_id, item) != "open":
            raise IdentityError("끝난 전시회라 댓글을 더 쓸 수 없어요.", 409, "EXHIBITION_CLOSED")

    def resolve_for_listing(self, actor: Dict[str, Any], class_id: str, exhibition_id: Any) -> Dict[str, Any]:
        """Authorize a work-list request. Returns {'id', 'doc'}; doc is None for the virtual unsorted exhibition."""
        exhibition_id = _safe_id(exhibition_id, "전시회 ID")
        if exhibition_id == UNSORTED_ID:
            return {"id": UNSORTED_ID, "doc": None}
        doc = self._load(class_id, exhibition_id)
        if actor.get("role") == "student" and not self.student_can_see_doc(doc):
            raise IdentityError("전시회를 찾을 수 없습니다.", 404, "EXHIBITION_NOT_FOUND")
        return {"id": exhibition_id, "doc": doc}

    def require_assignable(self, class_id: str, exhibition_id: Any) -> Dict[str, Any]:
        """A stored, non-archived exhibition of this class that works may be placed into."""
        if exhibition_id == UNSORTED_ID:
            raise IdentityError("모아 둔 작품에는 작품을 새로 걸 수 없습니다. 전시회를 골라 주세요.", 400, "EXHIBITION_REQUIRED")
        doc = self._load(class_id, exhibition_id)
        if doc.get("status") == "archived":
            raise IdentityError("보관된 전시회에는 작품을 걸 수 없습니다.", 409, "EXHIBITION_ARCHIVED")
        return doc

    # -- Public views -----------------------------------------------------------

    def _item_counts(self, actor: Dict[str, Any], class_id: str) -> Dict[str, int]:
        """Works the requester can see, per exhibition id (legacy works count under 'unsorted')."""
        counts: Dict[str, int] = {}
        student = actor.get("role") == "student"
        query = self.db.collection(self.showcase_items_name).where("class_id", "==", class_id)
        if student:
            query = query.where("status", "==", "published")
        for snap in query.stream():
            doc = snap.to_dict() or {}
            if not student and doc.get("status") == "archived":
                continue
            if not self.showcase._item_visible_author(class_id, doc):
                continue
            key = self.effective_id(doc)
            counts[key] = counts.get(key, 0) + 1
        return counts

    @property
    def showcase_items_name(self) -> str:
        return "classShowcaseItems"

    @staticmethod
    def public(doc: Dict[str, Any], item_count: int = 0) -> Dict[str, Any]:
        return {"id": doc["id"], "title": doc.get("title", ""), "description": doc.get("description", ""),
                "starts_on": doc.get("starts_on"), "ends_on": doc.get("ends_on"),
                "month_label": month_label(doc.get("starts_on")), "theme": doc.get("theme") or DEFAULT_THEME,
                "status": doc.get("status", "draft"), "item_count": item_count,
                "has_cover": bool(doc.get("cover_media_id")), "archived_at": _iso(doc.get("archived_at"))}

    def list_exhibitions(self, actor: Dict[str, Any], class_id: str, view: str = "active") -> List[Dict[str, Any]]:
        class_id = _safe_id(class_id, "학급 ID")
        role = actor.get("role") if isinstance(actor, dict) else None
        view = view or "active"
        if view not in VALID_LIST_VIEWS:
            raise IdentityError("올바른 목록 보기를 선택해 주세요.", 400, "INVALID_VIEW")
        if role == "teacher":
            self.showcase._require_teacher_class(actor, class_id, action="read")
            statuses = {"archived"} if view == "archived" else ACTIVE_STATUSES
        elif role == "student":
            self.showcase._require_student_class(actor, class_id)
            if view == "archived":
                raise IdentityError("교사만 볼 수 있는 목록입니다.", 403, "TEACHER_REQUIRED")
            statuses = STUDENT_VISIBLE_STATUSES
        else:
            raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")
        counts = self._item_counts(actor, class_id)
        rows = sorted((d for d in self._class_docs(class_id) if d.get("status") in statuses), key=_sort_key)
        result = [self.public(doc, counts.get(doc["id"], 0)) for doc in rows]
        if view == "active" and counts.get(UNSORTED_ID, 0) > 0:
            result.append({"id": UNSORTED_ID, "title": UNSORTED_TITLE, "description": "", "starts_on": None,
                           "ends_on": None, "month_label": "", "theme": "gray", "status": "open",
                           "item_count": counts[UNSORTED_ID], "has_cover": False, "archived_at": None})
        return result

    # -- Teacher writes ---------------------------------------------------------

    def save_exhibition(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self.showcase._teacher_id(actor)
        class_id = self.showcase._require_teacher_class(actor, payload.get("class_id"), action="assign")
        title = _text(payload.get("title"), "전시회 이름", MAX_TITLE_LENGTH)
        description = _text(payload.get("description") or "", "전시회 설명", MAX_DESCRIPTION_LENGTH, required=False)
        starts_on = _date_or_none(payload.get("starts_on"), "시작일")
        ends_on = _date_or_none(payload.get("ends_on"), "끝나는 날")
        if starts_on and ends_on and ends_on < starts_on:
            raise IdentityError("끝나는 날은 시작일보다 빠를 수 없습니다.", 400, "INVALID_DATE")
        theme = payload.get("theme") or DEFAULT_THEME
        if theme not in THEMES:
            raise IdentityError("올바른 색을 선택해 주세요.", 400, "INVALID_THEME")
        now = _now()
        exhibition_id = payload.get("exhibition_id")
        if exhibition_id:
            existing = self._load(class_id, exhibition_id)
            if existing.get("status") == "archived":
                raise IdentityError("보관된 전시회는 먼저 복원해 주세요.", 409, "EXHIBITION_ARCHIVED")
            doc = {**existing, "title": title, "description": description, "starts_on": starts_on,
                   "ends_on": ends_on, "theme": theme, "updated_at": now}
            doc.pop("id", None)
            self._ref(existing["id"]).set({**doc, "id": existing["id"]})
            self.showcase._audit(teacher_id, "showcase_exhibition_update", "showcase_exhibition", existing["id"], {})
            return self.public({**doc, "id": existing["id"]})
        if len(self._class_docs(class_id)) >= MAX_EXHIBITIONS_PER_CLASS:
            raise IdentityError(f"전시회는 학급당 {MAX_EXHIBITIONS_PER_CLASS}개까지 만들 수 있습니다.", 409, "EXHIBITION_LIMIT")
        exhibition_id = uuid.uuid4().hex
        doc = {"id": exhibition_id, "class_id": class_id, "title": title, "description": description,
               "starts_on": starts_on, "ends_on": ends_on, "theme": theme, "cover_media_id": None,
               "status": "draft", "archived_from": None, "archived_at": None, "created_by": teacher_id,
               "created_at": now, "updated_at": now}
        self._ref(exhibition_id).set(doc)
        self.showcase._audit(teacher_id, "showcase_exhibition_create", "showcase_exhibition", exhibition_id, {})
        return self.public(doc)

    def update_status(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self.showcase._teacher_id(actor)
        class_id = self.showcase._require_teacher_class(actor, payload.get("class_id"), action="assign")
        new_status = payload.get("status")
        if new_status not in VALID_STATUSES and new_status != "restore":
            raise IdentityError("올바른 전시회 상태를 선택해 주세요.", 400, "INVALID_STATUS")
        existing = self._load(class_id, payload.get("exhibition_id"))
        current = existing.get("status") or "draft"
        now = _now()
        changes: Dict[str, Any] = {}
        if current == "archived":
            if new_status != "restore":
                raise IdentityError("보관된 전시회는 복원한 뒤에 바꿀 수 있습니다.", 409, "EXHIBITION_ARCHIVED")
            previous = existing.get("archived_from")
            result = previous if previous in ACTIVE_STATUSES else "draft"
            changes.update({"archived_from": None, "archived_at": None})
        else:
            if new_status == "restore":
                raise IdentityError("보관된 전시회만 복원할 수 있습니다.", 409, "EXHIBITION_NOT_ARCHIVED")
            result = new_status
            if new_status == "archived":
                changes.update({"archived_from": current if current in ACTIVE_STATUSES else "draft", "archived_at": now})
        self._ref(existing["id"]).update({**changes, "status": result, "updated_at": now})
        self.showcase._audit(teacher_id, "showcase_exhibition_status", "showcase_exhibition", existing["id"],
                             {"new_status": result, "requested": new_status})
        return {"id": existing["id"], "status": result}

    def delete_exhibition(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self.showcase._teacher_id(actor)
        class_id = self.showcase._require_teacher_class(actor, payload.get("class_id"), action="assign")
        existing = self._load(class_id, payload.get("exhibition_id"))
        for snap in self.db.collection(self.showcase_items_name).where("class_id", "==", class_id).stream():
            if (snap.to_dict() or {}).get("exhibition_id") == existing["id"]:
                raise IdentityError("작품이 있는 전시회는 지울 수 없습니다. 작품을 옮기거나 지운 뒤 다시 시도해 주세요.",
                                    409, "EXHIBITION_NOT_EMPTY")
        if existing.get("cover_media_id"):
            self._drop_cover_row(existing["cover_media_id"])
        self._ref(existing["id"]).delete()
        self.showcase._audit(teacher_id, "showcase_exhibition_delete", "showcase_exhibition", existing["id"], {})
        return {"id": existing["id"], "deleted": True}

    # -- Covers -----------------------------------------------------------------

    def _drop_cover_row(self, media_id: str):
        """Mark a cover row deleted and erase its bytes (same pattern as discarding an attachment)."""
        ref = self.db.collection(self.showcase_media_name).document(media_id)
        snap = ref.get()
        row = snap.to_dict() if snap.exists else None
        if not row or row.get("source") != "cover":
            return
        self.showcase._delete_bytes(row.get("storage_path") or "showcase-media/" + media_id)
        ref.update({"status": "deleted", "updated_at": _now()})

    @property
    def showcase_media_name(self) -> str:
        return "classShowcaseMedia"

    def set_cover(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self.showcase._teacher_id(actor)
        class_id = self.showcase._require_teacher_class(actor, payload.get("class_id"), action="assign")
        existing = self._load(class_id, payload.get("exhibition_id"))
        if existing.get("status") == "archived":
            raise IdentityError("보관된 전시회는 먼저 복원해 주세요.", 409, "EXHIBITION_ARCHIVED")
        old_id = existing.get("cover_media_id")
        now = _now()
        if payload.get("clear") is True:
            if old_id:
                self._drop_cover_row(old_id)
            self._ref(existing["id"]).update({"cover_media_id": None, "updated_at": now})
            return {"id": existing["id"], "has_cover": False}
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
        self.showcase._check_quota(class_id, len(content), exclude_media_id=old_id)
        media_id = uuid.uuid4().hex
        path = "showcase-media/" + media_id
        generation = self.showcase._write_bytes(path, content)
        row = {"id": media_id, "class_id": class_id, "uploaded_by": teacher_id, "showcase_id": None,
               "exhibition_id": existing["id"], "source": "cover", "kind": "image", "file_name": COVER_FILE_NAME,
               "mime_type": COVER_MIME, "extension": ".webp", "byte_size": len(content),
               "sha256": hashlib.sha256(content).hexdigest(), "storage_path": path, "status": "active",
               "created_at": now, "updated_at": now}
        if generation is not None:
            row["storage_generation"] = int(generation)
        self.db.collection(self.showcase_media_name).document(media_id).set(row)
        self._ref(existing["id"]).update({"cover_media_id": media_id, "updated_at": now})
        if old_id:
            self._drop_cover_row(old_id)
        self.showcase._audit(teacher_id, "showcase_exhibition_cover", "showcase_exhibition", existing["id"],
                             {"byte_size": len(content)})
        return {"id": existing["id"], "has_cover": True, "media_id": media_id, "byte_size": len(content)}

    def read_cover(self, actor: Dict[str, Any], class_id: Any, exhibition_id: Any) -> Dict[str, Any]:
        class_id = _safe_id(class_id, "학급 ID")
        role = actor.get("role") if isinstance(actor, dict) else None
        if role == "teacher":
            self.showcase._require_teacher_class(actor, class_id, action="read")
        elif role == "student":
            self.showcase._require_student_class(actor, class_id)
        else:
            raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")
        exhibition_id = _safe_id(exhibition_id, "전시회 ID")
        if exhibition_id == UNSORTED_ID:
            raise IdentityError("표지가 없습니다.", 404, "EXHIBITION_COVER_MISSING")
        doc = self._load(class_id, exhibition_id)
        if role == "student" and not self.student_can_see_doc(doc):
            raise IdentityError("전시회를 찾을 수 없습니다.", 404, "EXHIBITION_NOT_FOUND")
        media_id = doc.get("cover_media_id")
        missing = IdentityError("표지를 찾을 수 없습니다.", 404, "EXHIBITION_COVER_MISSING")
        if not media_id:
            raise missing
        snap = self.db.collection(self.showcase_media_name).document(media_id).get()
        row = snap.to_dict() if snap.exists else None
        path = "showcase-media/" + media_id
        if (not row or row.get("class_id") != class_id or row.get("source") != "cover"
                or row.get("exhibition_id") != exhibition_id or row.get("status") != "active"
                or row.get("storage_path") != path):
            raise missing
        data = self.showcase._read_bytes(path)
        if data is None:
            raise missing
        size = row.get("byte_size")
        if (type(size) is not int or len(data) != size or len(data) > MAX_COVER_BYTES
                or (row.get("sha256") and hashlib.sha256(data).hexdigest() != row["sha256"])):
            raise IdentityError("표지 파일의 무결성을 확인하지 못했습니다.", 409, "EXHIBITION_COVER_TAMPERED")
        return {"data": data, "content_type": COVER_MIME, "filename": COVER_FILE_NAME}
