"""Classroom Showcase & Moderated Student Comments Service (B17).

Exhibits teacher-curated student works strictly within their own classroom,
and moderates peer comments prior to publication (E07, E09, E11, C05).

Design Principles & Invariants:
1. Classroom-Scoped Exhibition: Only works selected and published by the teacher
   are visible to students in that class. Non-class students cannot view or comment.
2. Teacher Approval Gate for Works: Works default to draft/hidden. Only "published"
   items are accessible to students.
3. Teacher Moderation Gate for Comments: Comments default to "pending". Pending
   comments are visible ONLY to the author and the class teacher. Only "approved"
   comments become visible to peers.
4. No Competition / No Social Feed: No "likes", no upvotes, no star ratings, and
   no popularity sorting. Works are sorted neutrally by publication time.
5. Safe Text & Sanitization: Content and comments are strictly validated and length-capped.
6. Privacy & Isolation: Student grades, diagnostic scores, and internal portfolio
   trajectories are never exposed on the showcase.
"""
from datetime import datetime, timedelta, timezone
import base64
import binascii
import hashlib
import json
import copy
import re
import threading
import uuid
from typing import Any, Dict, List, Optional

from .identity import IdentityError
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text
from .class_materials import verify_file_signature
from .evaluation_media import validate_media_content
from .inquiry_pptx import extract_pptx_slides
try:
    from .class_exhibitions import ClassExhibitionService
except ImportError:  # pragma: no cover - flat import path used by the packaged server
    from class_exhibitions import ClassExhibitionService

SHOWCASE_ITEMS = "classShowcaseItems"
SHOWCASE_COMMENTS = "classShowcaseComments"
SHOWCASE_MEDIA = "classShowcaseMedia"
SHOWCASE_UPLOAD_SESSIONS = "classShowcaseUploadSessions"
MEDIA_PREFIX = "showcase-media/"

MAX_TITLE_LENGTH = 120
MAX_CONTENT_LENGTH = 50000  # Matches the existing answer text limit.
MAX_TEACHER_NOTE_LENGTH = 1000
MAX_COMMENT_LENGTH = 300
MAX_REVISION = 1_000_000

VALID_WORK_STATUSES = {"draft", "published", "hidden", "archived"}
VALID_MODERATION_ACTIONS = {"approve", "reject", "hide", "delete"}
VALID_LIST_VIEWS = {"active", "archived"}

# Showcase attachments (media). Every limit lives here so tests can patch it.
MB = 1024 * 1024
MAX_MEDIA_PER_ITEM = 6
MAX_SMALL_MEDIA_BYTES = 5 * MB          # image / audio / document, and the whole-file read threshold
MAX_VIDEO_BYTES = 50 * MB               # video only
CLASS_MEDIA_QUOTA_BYTES = 200 * MB      # active + pending attachments per class
OWNER_MEDIA_QUOTA_BYTES = 300 * MB      # across every class of the class owner
UPLOAD_CHUNK_BYTES = 2 * MB
RANGE_CHUNK_BYTES = 1 * MB
UPLOAD_SESSION_TTL = timedelta(hours=1)
PENDING_MEDIA_TTL = timedelta(hours=24)
CLEANUP_BATCH_LIMIT = 20
MAX_MEDIA_FILE_NAME = 150
MAX_SLIDES = 60
MAX_DURATION_SECONDS = 6 * 60 * 60      # browser-measured, display only
MAX_SLIDE_IMAGE_BYTES = 12 * MB
SLIDE_IMAGE_MIMES = frozenset({"image/png", "image/jpeg", "image/gif", "image/webp"})
SHA256_RE = re.compile(r"[0-9a-f]{64}")

# extension -> (kind, server-decided MIME, signature subtype for verify_file_signature)
MEDIA_EXTENSIONS = {
    ".png": ("image", "image/png", None),
    ".jpg": ("image", "image/jpeg", None),
    ".jpeg": ("image", "image/jpeg", None),
    ".webp": ("image", "image/webp", None),
    ".mp3": ("audio", "audio/mpeg", None),
    ".m4a": ("audio", "audio/mp4", None),
    ".wav": ("audio", "audio/wav", None),
    ".ogg": ("audio", "audio/ogg", None),
    ".webm": ("video", "video/webm", "video"),  # audio-only webm is chosen with payload kind="audio"
    ".mp4": ("video", "video/mp4", "video"),
    ".pdf": ("document", "application/pdf", "pdf"),
    ".hwp": ("document", "application/x-hwp", "hwp"),
    ".hwpx": ("document", "application/vnd.hancom.hwpx", "hwp"),
    ".pptx": ("document", "application/vnd.openxmlformats-officedocument.presentationml.presentation", "ppt"),
}
# Accepted spellings of a client-declared MIME (it is only cross-checked, never stored).
DECLARED_MIME_ALIASES = {
    "image/jpeg": {"image/jpeg", "image/jpg"},
    "audio/mpeg": {"audio/mpeg", "audio/mp3"},
    "audio/wav": {"audio/wav", "audio/x-wav", "audio/wave"},
    "audio/ogg": {"audio/ogg", "application/ogg"},
    "audio/mp4": {"audio/mp4", "audio/m4a", "audio/x-m4a"},
    "audio/webm": {"audio/webm", "video/webm"},
    "video/webm": {"video/webm", "audio/webm"},
    "application/x-hwp": {"application/x-hwp", "application/haansofthwp", "application/vnd.hancom.hwp"},
    "application/vnd.hancom.hwpx": {"application/vnd.hancom.hwpx", "application/haansofthwpx", "application/x-hwpx"},
}
SERVED_MIME_TYPES = frozenset(v[1] for v in MEDIA_EXTENSIONS.values()) | {"audio/webm"}

# answerMedia.media_type -> showcase kind. voice_feedback is the teacher's private feedback and is never shared.
ANSWER_MEDIA_KINDS = {"drawing": "image", "ocr_photo": "image", "image": "image",
                      "voice_answer": "audio", "audio": "audio"}


def _now():
    return datetime.now(timezone.utc)


def _revision(value: Any) -> int:
    if type(value) is not int or value < 0 or value > MAX_REVISION:
        raise IdentityError("버전 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


def _sanitize_comment_text(raw_text: Any) -> str:
    cleaned = _text(raw_text, "댓글 내용", MAX_COMMENT_LENGTH)
    # Strip dangerous HTML/script tags if present
    cleaned = re.sub(r"<[^>]*>", "", cleaned).strip()
    if not cleaned:
        raise IdentityError("유효한 댓글 내용을 입력해 주세요.", 400, "INVALID_REQUEST")
    return cleaned


class ClassShowcaseService:
    """Service managing teacher-curated classroom exhibition and moderated student comments."""

    def __init__(self, identity_service, bucket_provider=None):
        self.identity = identity_service
        self.db = identity_service.db
        self.bucket_provider = bucket_provider
        self.blobs = {}  # In-memory byte store used when no bucket is configured (tests/emulator).
        self._range_verified = {}
        self._range_lock = threading.Lock()
        self.exhibitions = ClassExhibitionService(self)

    # -- Guards ---------------------------------------------------------------

    def _teacher_id(self, actor: Dict[str, Any]) -> str:
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        return str(actor["id"])

    def _teacher_uid(self, actor: Dict[str, Any]) -> str:
        tid = self._teacher_id(actor)
        profile = self.db.collection("teachers").document(tid).get()
        uid = (profile.to_dict() or {}).get("uid") if profile.exists else None
        return uid or tid

    def _require_teacher_class(self, actor: Dict[str, Any], class_id: str, action: str = "read") -> str:
        class_id = _safe_id(class_id, "학급 ID")
        uid = self._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action=action)
        return class_id

    def _require_student_class(self, actor: Dict[str, Any], class_id: str) -> str:
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 권한이 필요합니다.", 403, "STUDENT_REQUIRED")
        class_id = _safe_id(class_id, "학급 ID")
        self.identity.authorize_student_class(actor["id"], class_id)
        return class_id

    def _active_member(self, class_id: str, student_id: str) -> bool:
        if not isinstance(student_id, str) or not student_id:
            return False
        member = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
        student = self.db.collection("students").document(student_id).get()
        member_data = member.to_dict() or {} if member.exists else {}
        return (member.exists and member_data.get("active") is True
                and member_data.get("class_id") == class_id and member_data.get("student_id") == student_id
                and student.exists and (student.to_dict() or {}).get("active") is True)

    def _require_work_student(self, class_id: str, student_id: str):
        if not self._active_member(class_id, student_id):
            raise IdentityError("현재 학급에 소속된 학생의 작품을 선택해 주세요.", 403, "CLASS_ACCESS_DENIED")

    @staticmethod
    def _author_kind(doc: Dict[str, Any]) -> str:
        return "teacher" if (doc or {}).get("author_kind") == "teacher" else "student"

    def _item_visible_author(self, class_id: str, doc: Dict[str, Any]) -> bool:
        """Teacher-authored works have no student; student works need a live class member."""
        if self._author_kind(doc) == "teacher":
            return True
        return self._active_member(class_id, doc.get("student_id"))

    def _require_item_author(self, class_id: str, doc: Dict[str, Any]):
        if not self._item_visible_author(class_id, doc):
            raise IdentityError("현재 학급에 소속된 학생의 작품을 선택해 주세요.", 403, "CLASS_ACCESS_DENIED")

    @staticmethod
    def _author_label(doc: Dict[str, Any]) -> str:
        if (doc or {}).get("author_kind") == "teacher":
            return "선생님"
        return doc.get("student_name") or "학생"

    def _portfolio_work(self, actor, class_id, student_id, version_id):
        """Resolve a selected answer from the student's existing portfolio on the server."""
        self._require_teacher_class(actor, class_id, action="read")
        self._require_work_student(class_id, student_id)
        version_id = _safe_id(version_id, "작품 ID")
        version_snap = self.db.collection("answerVersions").document(version_id).get()
        version = version_snap.to_dict() if version_snap.exists else None
        if not version:
            raise IdentityError("선택한 작품을 찾을 수 없습니다.", 404, "SHOWCASE_SOURCE_NOT_FOUND")
        assignment_id = _safe_id(version.get("assignment_id"), "과제 ID")
        answer_id = version.get("answer_id")
        if answer_id != f"{assignment_id}__{student_id}":
            raise IdentityError("이 학급 학생의 작품만 선택할 수 있습니다.", 403, "SHOWCASE_SOURCE_DENIED")
        answer_snap = self.db.collection("answers").document(answer_id).get()
        assignment_snap = self.db.collection("assignments").document(assignment_id).get()
        answer = answer_snap.to_dict() if answer_snap.exists else None
        assignment = assignment_snap.to_dict() if assignment_snap.exists else None
        if (not answer or not assignment or answer_id != f"{assignment_id}__{student_id}"
                or answer.get("student_id") != student_id or answer.get("assignment_id") != assignment_id
                or assignment.get("class_id") != class_id or assignment.get("status") == "archived"
                or (assignment.get("student_id") and assignment.get("student_id") != student_id)):
            raise IdentityError("이 학급 학생의 작품만 선택할 수 있습니다.", 403, "SHOWCASE_SOURCE_DENIED")
        if assignment.get("migration_job_id") and not assignment.get("migration_reviewed"):
            raise IdentityError("먼저 이관 자료를 검토해 주세요.", 409, "MIGRATION_REVIEW_REQUIRED")
        self.identity.authorize_teacher_class(self._teacher_uid(actor), class_id, action="read",
                                              subject=(assignment.get("snapshot") or {}).get("subject"))
        title = _text((assignment.get("snapshot") or {}).get("title") or "학생 작품", "작품 제목", MAX_TITLE_LENGTH)
        body = version.get("body")
        content = _text(body if isinstance(body, str) else "", "작품 내용", MAX_CONTENT_LENGTH, required=False)
        media = self._answer_media_candidates(student_id, assignment_id, version_id)
        if not content and not media:
            raise IdentityError("전시할 글이나 미디어가 없는 답안입니다.", 400, "INVALID_REQUEST")
        digest = hashlib.sha256(json.dumps([version_id, title, content, sorted(m["id"] for m in media)],
                                           ensure_ascii=False,
                                           separators=(",", ":")).encode("utf-8")).hexdigest()
        return {"source_version_id": version_id, "assignment_id": assignment_id,
                "title": title, "content_text": content, "source_digest": digest, "media": media}

    # -- Answer media references (never copied) --------------------------------

    @staticmethod
    def _answer_media_entry(media_id: str, row: Dict[str, Any]) -> Dict[str, Any]:
        return {"id": media_id, "kind": ANSWER_MEDIA_KINDS[row.get("media_type")],
                "file_name": str(row.get("file_name") or "")[:MAX_MEDIA_FILE_NAME],
                "mime_type": str(row.get("mime_type") or ""),
                "byte_size": row.get("byte_size") if type(row.get("byte_size")) is int else 0}

    def _answer_media_row(self, student_id, assignment_id, version_id, media_id, *, reading=False):
        """Return the answerMedia row only while it is still a shareable answer of this student/version."""
        gone = IdentityError("원본 답안 자료가 삭제되었습니다.", 404, "SHOWCASE_MEDIA_GONE")
        denied = gone if reading else IdentityError("전시할 수 없는 답안 미디어입니다.", 403, "SHOWCASE_MEDIA_DENIED")
        if not isinstance(media_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", media_id):
            raise denied
        snap = self.db.collection("answerMedia").document(media_id).get()
        if not snap.exists:
            raise gone
        row = snap.to_dict() or {}
        if (row.get("media_type") not in ANSWER_MEDIA_KINDS or row.get("media_type") == "voice_feedback"
                or not student_id or row.get("student_id") != student_id
                or not assignment_id or row.get("assignment_id") != assignment_id or not version_id):
            raise denied
        linked = self.db.collection("answerVersionMedia").document(f"{version_id}__{media_id}").get().exists
        if not linked and row.get("answer_version_id") != version_id:
            raise denied
        return row

    def _answer_media_candidates(self, student_id, assignment_id, version_id) -> List[Dict[str, Any]]:
        result = []
        query = (self.db.collection("answerMedia").where("assignment_id", "==", assignment_id)
                 .where("student_id", "==", student_id))
        for snap in query.stream():
            row = snap.to_dict() or {}
            if row.get("media_type") not in ANSWER_MEDIA_KINDS:
                continue
            try:
                self._answer_media_row(student_id, assignment_id, version_id, snap.id)
            except IdentityError:
                continue
            result.append(self._answer_media_entry(snap.id, row))
        result.sort(key=lambda m: m["id"])
        return result

    def preview_portfolio_work(self, actor, class_id, student_id, version_id):
        class_id = _safe_id(class_id, "학급 ID")
        student_id = _safe_id(student_id, "학생 ID")
        return self._portfolio_work(actor, class_id, student_id, version_id)

    def _audit(self, actor_id: str, action: str, target_type: str, target_id: str, details: Optional[Dict[str, Any]] = None):
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "details": details or {},
            "created_at": _now(),
        })

    # -- Showcase Item Operations ---------------------------------------------

    @staticmethod
    def _public_media(media: Any) -> List[Dict[str, Any]]:
        """Client view of the attachment list: never exposes storage paths or hashes."""
        result = []
        for m in (media if isinstance(media, list) else []):
            if not isinstance(m, dict):
                continue
            entry = {"id": m.get("id", ""), "source": m.get("source", "upload"), "kind": m.get("kind", ""),
                     "file_name": m.get("file_name", ""), "mime_type": m.get("mime_type", ""),
                     "byte_size": m.get("byte_size", 0), "alt_text": m.get("alt_text", "")}
            if m.get("duration_seconds"):
                entry["duration_seconds"] = m["duration_seconds"]
            result.append(entry)
        return result

    @staticmethod
    def _cover(media: Any) -> Optional[Dict[str, Any]]:
        for m in (media if isinstance(media, list) else []):
            if isinstance(m, dict) and m.get("kind") == "image":
                return {"id": m.get("id", ""), "kind": "image"}
        return None

    @staticmethod
    def _video_seconds(media: Any) -> Optional[int]:
        for m in (media if isinstance(media, list) else []):
            if isinstance(m, dict) and m.get("kind") == "video":
                return m.get("duration_seconds") or None
        return None

    @staticmethod
    def _media_kinds(media: Any) -> List[str]:
        """Distinct attachment kinds in order of first appearance (lets the wall pick an icon card)."""
        kinds: List[str] = []
        for m in (media if isinstance(media, list) else []):
            if isinstance(m, dict) and m.get("kind") and m["kind"] not in kinds:
                kinds.append(m["kind"])
        return kinds

    def list_showcase_items(self, actor: Dict[str, Any], class_id: str, view: str = "active",
                            exhibition_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """List works. ``exhibition_id`` narrows to one exhibition ('unsorted' = legacy works); without it every
        work the requester may see is returned (students still only get works of open/closed exhibitions)."""
        class_id = _safe_id(class_id, "학급 ID")
        role = actor.get("role")
        wanted = None
        if exhibition_id is not None:
            if role == "teacher":
                self._require_teacher_class(actor, class_id, action="read")
            elif role == "student":
                self._require_student_class(actor, class_id)
            wanted = self.exhibitions.resolve_for_listing(actor, class_id, exhibition_id)["id"]

        if role == "teacher":
            view = view or "active"
            if view not in VALID_LIST_VIEWS:
                raise IdentityError("올바른 목록 보기를 선택해 주세요.", 400, "INVALID_VIEW")
            self._require_teacher_class(actor, class_id, action="read")
            items = []
            for snap in self.db.collection(SHOWCASE_ITEMS).where("class_id", "==", class_id).stream():
                doc = snap.to_dict() or {}
                archived = doc.get("status") == "archived"
                if archived != (view == "archived") or not self._item_visible_author(class_id, doc):
                    continue
                if wanted is not None and self.exhibitions.effective_id(doc) != wanted:
                    continue
                media = doc.get("media") if isinstance(doc.get("media"), list) else []
                item = {
                    "id": snap.id,
                    "class_id": class_id,
                    "exhibition_id": self.exhibitions.effective_id(doc),
                    "student_id": doc.get("student_id") or "",
                    "student_name": doc.get("student_name", "학생") if self._author_kind(doc) == "student" else "",
                    "author_kind": self._author_kind(doc),
                    "author_label": self._author_label(doc),
                    "title": doc.get("title", ""),
                    "content_preview": (doc.get("content_text") or "")[:120],
                    "status": doc.get("status", "draft"),
                    "teacher_note": doc.get("teacher_note", ""),
                    "revision": doc.get("revision", 0),
                    "media_count": len(media),
                    "media_kinds": self._media_kinds(media),
                    "video_seconds": self._video_seconds(media),
                    "cover": self._cover(media),
                    "created_at": _iso(doc.get("created_at")),
                    "published_at": _iso(doc.get("published_at")),
                }
                if archived:
                    item["archived_at"] = _iso(doc.get("archived_at"))
                items.append(item)
            # Neutral sort by publication or creation time (no likes or rankings)
            if view == "archived":
                items.sort(key=lambda x: str(x.get("archived_at") or ""), reverse=True)
            else:
                items.sort(key=lambda x: str(x.get("published_at") or x.get("created_at") or ""), reverse=True)
            return items

        elif role == "student":
            self._require_student_class(actor, class_id)
            items = []
            visible_cache: Dict[str, bool] = {}
            # Students can ONLY see published items of open/closed exhibitions
            for snap in self.db.collection(SHOWCASE_ITEMS).where("class_id", "==", class_id).where("status", "==", "published").stream():
                doc = snap.to_dict() or {}
                key = self.exhibitions.effective_id(doc)
                if wanted is not None and key != wanted:
                    continue
                if key not in visible_cache:
                    visible_cache[key] = bool(self.exhibitions.item_status_for_student(class_id, doc))
                if not visible_cache[key] or not self._item_visible_author(class_id, doc):
                    continue
                media = doc.get("media") if isinstance(doc.get("media"), list) else []
                items.append({
                    "id": snap.id,
                    "class_id": class_id,
                    "exhibition_id": key,
                    "student_name": doc.get("student_name", "학생") if self._author_kind(doc) == "student" else "",
                    "author_kind": self._author_kind(doc),
                    "author_label": self._author_label(doc),
                    "title": doc.get("title", ""),
                    "content_preview": (doc.get("content_text") or "")[:120],
                    "teacher_note": doc.get("teacher_note", ""),
                    "media_count": len(media),
                    "media_kinds": self._media_kinds(media),
                    "video_seconds": self._video_seconds(media),
                    "cover": self._cover(media),
                    "published_at": _iso(doc.get("published_at")),
                })
            items.sort(key=lambda x: str(x.get("published_at") or ""), reverse=True)
            return items

        raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")

    def get_showcase_item(self, actor: Dict[str, Any], class_id: str, showcase_id: str) -> Dict[str, Any]:
        class_id = _safe_id(class_id, "학급 ID")
        showcase_id = _safe_id(showcase_id, "작품 ID")
        role = actor.get("role")

        snap = self.db.collection(SHOWCASE_ITEMS).document(showcase_id).get()
        if not snap.exists:
            raise IdentityError("전시 작품을 찾을 수 없습니다.", 404, "NOT_FOUND")
        doc = snap.to_dict() or {}
        if doc.get("class_id") != class_id:
            raise IdentityError("해당 학급의 작품이 아닙니다.", 403, "SHOWCASE_ACCESS_DENIED")
        self._require_item_author(class_id, doc)

        if role == "teacher":
            self._require_teacher_class(actor, class_id, action="read")
            # Teacher gets all comments including pending and rejected
            comments = []
            for c_snap in self.db.collection(SHOWCASE_COMMENTS).where("showcase_id", "==", showcase_id).stream():
                c_doc = c_snap.to_dict() or {}
                if c_doc.get("status") == "deleted":
                    continue
                comments.append({
                    "id": c_snap.id,
                    "author_id": c_doc.get("author_id"),
                    "author_name": c_doc.get("author_name", "학생"),
                    "author_role": c_doc.get("author_role", "student"),
                    "content": c_doc.get("content", ""),
                    "status": c_doc.get("status", "pending"),
                    "teacher_moderation_note": c_doc.get("teacher_moderation_note", ""),
                    "created_at": _iso(c_doc.get("created_at")),
                })
            comments.sort(key=lambda c: str(c.get("created_at") or ""))

            return {
                "id": snap.id,
                "class_id": class_id,
                "exhibition_id": self.exhibitions.effective_id(doc),
                "student_id": doc.get("student_id") or "",
                "student_name": doc.get("student_name", "학생") if self._author_kind(doc) == "student" else "",
                "author_kind": self._author_kind(doc),
                "author_label": self._author_label(doc),
                "title": doc.get("title", ""),
                "content_text": doc.get("content_text", ""),
                "media": self._public_media(doc.get("media")),
                "status": doc.get("status", "draft"),
                "teacher_note": doc.get("teacher_note", ""),
                "revision": doc.get("revision", 0),
                "created_at": _iso(doc.get("created_at")),
                "published_at": _iso(doc.get("published_at")),
                "archived_at": _iso(doc.get("archived_at")),
                "comments": comments,
            }

        elif role == "student":
            self._require_student_class(actor, class_id)
            exhibition_status = self.exhibitions.require_student_item_visible(class_id, doc)
            if doc.get("status") != "published":
                raise IdentityError("공개 승인된 작품만 열람할 수 있습니다.", 404, "SHOWCASE_NOT_PUBLISHED")

            student_id = str(actor["id"])
            # Student gets all approved comments + their own pending comment
            comments = []
            for c_snap in self.db.collection(SHOWCASE_COMMENTS).where("showcase_id", "==", showcase_id).stream():
                c_doc = c_snap.to_dict() or {}
                c_status = c_doc.get("status", "pending")
                is_author = (c_doc.get("author_id") == student_id)

                if c_status == "approved":
                    comments.append({
                        "id": c_snap.id,
                        "author_name": c_doc.get("author_name", "동료"),
                        "author_role": c_doc.get("author_role", "student"),
                        "content": c_doc.get("content", ""),
                        "status": "approved",
                        "created_at": _iso(c_doc.get("created_at")),
                    })
                elif is_author and c_status in {"pending", "rejected"}:
                    # Author sees their own pending/rejected comment with moderation note
                    comments.append({
                        "id": c_snap.id,
                        "author_name": "나",
                        "author_role": "student",
                        "content": c_doc.get("content", ""),
                        "status": c_status,
                        "teacher_moderation_note": c_doc.get("teacher_moderation_note", ""),
                        "created_at": _iso(c_doc.get("created_at")),
                    })

            comments.sort(key=lambda c: str(c.get("created_at") or ""))

            return {
                "id": snap.id,
                "class_id": class_id,
                "exhibition_id": self.exhibitions.effective_id(doc),
                "exhibition_status": exhibition_status,
                "student_name": doc.get("student_name", "학생") if self._author_kind(doc) == "student" else "",
                "author_kind": self._author_kind(doc),
                "author_label": self._author_label(doc),
                "title": doc.get("title", ""),
                "content_text": doc.get("content_text", ""),
                "media": self._public_media(doc.get("media")),
                "teacher_note": doc.get("teacher_note", ""),
                "published_at": _iso(doc.get("published_at")),
                "comments": comments,
            }

        raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")

    def _validated_media_ids(self, payload: Dict[str, Any], key: str) -> List[str]:
        raw = payload.get(key)
        if raw is None:
            return []
        if not isinstance(raw, list) or len(raw) > MAX_MEDIA_PER_ITEM:
            raise IdentityError(f"첨부는 작품당 {MAX_MEDIA_PER_ITEM}개까지 선택할 수 있습니다.", 400, "SHOWCASE_MEDIA_LIMIT")
        return [_safe_id(value, "첨부 ID") for value in raw]

    def _build_media(self, teacher_id, class_id, payload, source, student_id):
        """Resolve the attachments of a new work. Returns (media entries, pending media refs to activate)."""
        answer_ids = self._validated_media_ids(payload, "answer_media_ids")
        upload_ids = self._validated_media_ids(payload, "upload_media_ids")
        all_ids = answer_ids + upload_ids
        if len(all_ids) > MAX_MEDIA_PER_ITEM:
            raise IdentityError(f"첨부는 작품당 {MAX_MEDIA_PER_ITEM}개까지 선택할 수 있습니다.", 400, "SHOWCASE_MEDIA_LIMIT")
        if len(set(all_ids)) != len(all_ids):
            raise IdentityError("같은 첨부를 두 번 선택할 수 없습니다.", 400, "INVALID_REQUEST")
        media, pending = [], []
        if answer_ids:
            if not source:
                raise IdentityError("답안 미디어는 학생 작품을 선택했을 때만 전시할 수 있습니다.", 400, "SHOWCASE_MEDIA_DENIED")
            for media_id in answer_ids:
                row = self._answer_media_row(student_id, source["assignment_id"], source["source_version_id"], media_id)
                entry = self._answer_media_entry(media_id, row)
                entry.update({"source": "answer", "alt_text": ""})
                media.append({key: entry[key] for key in ("id", "source", "kind", "file_name", "mime_type",
                                                          "byte_size", "alt_text")})
        for media_id in upload_ids:
            ref = self.db.collection(SHOWCASE_MEDIA).document(media_id)
            snap = ref.get()
            row = snap.to_dict() if snap.exists else None
            if (not row or row.get("class_id") != class_id or row.get("uploaded_by") != teacher_id
                    or row.get("status") not in {"pending", "active"}):
                raise IdentityError("첨부 파일을 찾을 수 없습니다. 다시 올려 주세요.", 404, "SHOWCASE_MEDIA_NOT_FOUND")
            if row.get("status") != "pending" or row.get("showcase_id"):
                raise IdentityError("이미 다른 작품에 사용 중인 첨부입니다.", 409, "SHOWCASE_MEDIA_IN_USE")
            entry = {"id": media_id, "source": "upload", "kind": row.get("kind"),
                     "file_name": row.get("file_name", ""), "mime_type": row.get("mime_type", ""),
                     "byte_size": row.get("byte_size", 0), "alt_text": ""}
            if row.get("duration_seconds"):
                entry["duration_seconds"] = row["duration_seconds"]
            media.append(entry)
            pending.append(ref)
        return media, pending

    def save_showcase_item(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="assign")

        author_kind = payload.get("author_kind") or "student"
        if author_kind not in {"student", "teacher"}:
            raise IdentityError("올바른 작성 방식을 선택해 주세요.", 400, "INVALID_REQUEST")
        raw_status = payload.get("status") or "draft"
        if raw_status not in VALID_WORK_STATUSES or raw_status == "archived":
            # Archiving (and restoring) goes through update_showcase_status only.
            raise IdentityError("올바른 전시 상태를 선택해 주세요.", 400, "INVALID_STATUS")
        showcase_id = payload.get("showcase_id")
        teacher_note = _text(payload.get("teacher_note") or "", "교사 추천 메모", MAX_TEACHER_NOTE_LENGTH, required=False)
        now = _now()

        if showcase_id:
            return self._update_showcase_item(actor, teacher_id, class_id, payload, author_kind, raw_status, teacher_note, now)

        exhibition_id = payload.get("exhibition_id")
        if not isinstance(exhibition_id, str) or not exhibition_id:
            raise IdentityError("작품을 걸 전시회를 골라 주세요.", 400, "EXHIBITION_REQUIRED")
        exhibition_id = _safe_id(exhibition_id, "전시회 ID")
        self.exhibitions.require_assignable(class_id, exhibition_id)

        source = None
        student_id = None
        student_name = ""
        if author_kind == "teacher":
            title = _text(payload.get("title"), "작품 제목", MAX_TITLE_LENGTH)
            content_text = _text(payload.get("content_text") or "", "작품 내용", MAX_CONTENT_LENGTH, required=False)
        else:
            student_id = _safe_id(payload.get("student_id"), "학생 ID")
            self._require_work_student(class_id, student_id)
            if payload.get("source_version_id"):
                source = self._portfolio_work(actor, class_id, student_id, payload["source_version_id"])
                if payload.get("source_digest") != source["source_digest"]:
                    raise IdentityError("작품이 변경되었습니다. 내용을 다시 확인해 주세요.", 409, "SHOWCASE_SOURCE_CHANGED")
                title, content_text = source["title"], source["content_text"]
            else:
                title = _text(payload.get("title"), "작품 제목", MAX_TITLE_LENGTH)
                content_text = _text(payload.get("content_text"), "작품 내용", MAX_CONTENT_LENGTH)
            st_snap = self.db.collection("students").document(student_id).get()
            student_name = (st_snap.to_dict() or {}).get("name", "학생") if st_snap.exists else "학생"

        media, pending_refs = self._build_media(teacher_id, class_id, payload, source, student_id)
        if not content_text and not media:
            raise IdentityError("작품 내용이나 첨부 중 하나는 있어야 합니다.", 400, "INVALID_REQUEST")

        showcase_id = uuid.uuid4().hex
        ref = self.db.collection(SHOWCASE_ITEMS).document(showcase_id)
        revision = 0
        doc = {
            "id": showcase_id,
            "class_id": class_id,
            "exhibition_id": exhibition_id,
            "teacher_id": teacher_id,
            "author_kind": author_kind,
            "student_id": student_id,
            "student_name": student_name,
            "assignment_id": source["assignment_id"] if source else None,
            "source_version_id": source["source_version_id"] if source else None,
            "title": title,
            "content_text": content_text,
            "media": media,
            "teacher_note": teacher_note,
            "status": raw_status,
            "published_at": now if raw_status == "published" else None,
            "revision": revision,
            "created_at": now,
            "updated_at": now,
        }
        batch = self.db.batch()
        batch.set(ref, doc)
        for media_ref in pending_refs:
            batch.update(media_ref, {"status": "active", "showcase_id": showcase_id, "updated_at": now})
        batch.commit()
        self._audit(teacher_id, "showcase_item_create", "showcase_item", showcase_id,
                    {"status": raw_status, "author_kind": author_kind, "media_count": len(media)})

        return {"id": showcase_id, "title": title, "status": raw_status, "revision": revision,
                "media_count": len(media)}

    def _update_showcase_item(self, actor, teacher_id, class_id, payload, author_kind, raw_status, teacher_note, now):
        """Edit path: text, note and status only. Author, student and attachments never change here."""
        showcase_id = _safe_id(payload.get("showcase_id"), "작품 ID")
        if payload.get("answer_media_ids") or payload.get("upload_media_ids"):
            raise IdentityError("작품을 수정할 때는 첨부를 바꿀 수 없습니다.", 400, "SHOWCASE_MEDIA_IMMUTABLE")
        ref = self.db.collection(SHOWCASE_ITEMS).document(showcase_id)
        snap = ref.get()
        if not snap.exists:
            raise IdentityError("수정할 작품을 찾을 수 없습니다.", 404, "NOT_FOUND")
        existing = snap.to_dict() or {}
        if existing.get("class_id") != class_id:
            raise IdentityError("해당 학급의 작품만 수정할 수 있습니다.", 403, "SHOWCASE_ACCESS_DENIED")
        if self._author_kind(existing) != author_kind:
            raise IdentityError("원래 작품의 작성 방식을 변경할 수 없습니다.", 403, "SHOWCASE_ACCESS_DENIED")
        if existing.get("status") == "archived":
            raise IdentityError("보관된 작품은 먼저 복원해 주세요.", 409, "SHOWCASE_ARCHIVED")

        source = None
        if author_kind == "teacher":
            title = _text(payload.get("title"), "작품 제목", MAX_TITLE_LENGTH)
            content_text = _text(payload.get("content_text") or "", "작품 내용", MAX_CONTENT_LENGTH, required=False)
            if not content_text and not existing.get("media"):
                raise IdentityError("작품 내용이나 첨부 중 하나는 있어야 합니다.", 400, "INVALID_REQUEST")
        else:
            student_id = _safe_id(payload.get("student_id"), "학생 ID")
            self._require_work_student(class_id, student_id)
            if existing.get("student_id") != student_id:
                raise IdentityError("원래 작품의 학생을 변경할 수 없습니다.", 403, "SHOWCASE_ACCESS_DENIED")
            if payload.get("source_version_id"):
                source = self._portfolio_work(actor, class_id, student_id,
                                              payload["source_version_id"])
                if payload.get("source_digest") != source["source_digest"]:
                    raise IdentityError("작품이 변경되었습니다. 내용을 다시 확인해 주세요.", 409, "SHOWCASE_SOURCE_CHANGED")
                title, content_text = source["title"], source["content_text"]
            else:
                title = _text(payload.get("title"), "작품 제목", MAX_TITLE_LENGTH)
                content_text = _text(payload.get("content_text"), "작품 내용", MAX_CONTENT_LENGTH)

        expected_rev = _revision(payload.get("expected_revision"))
        current_rev = existing.get("revision", 0)
        if current_rev != expected_rev:
            raise IdentityError("다른 기기나 창에서 먼저 수정되었습니다. 새로고침 후 다시 시도해 주세요.",
                                409, "SHOWCASE_REVISION_CONFLICT")

        revision = current_rev + 1
        published_at = existing.get("published_at")
        if raw_status == "published" and not published_at:
            published_at = now

        doc = {
            **existing,
            "title": title,
            "content_text": content_text,
            "teacher_note": teacher_note,
            **({"source_version_id": source["source_version_id"], "assignment_id": source["assignment_id"]} if source else {}),
            "status": raw_status,
            "published_at": published_at,
            "revision": revision,
            "updated_at": now,
        }
        doc.pop("media_urls", None)  # Legacy client-supplied URLs are dropped for good.
        ref.set(doc)
        self._audit(teacher_id, "showcase_item_update", "showcase_item", showcase_id, {"revision": revision, "status": raw_status})
        return {"id": showcase_id, "title": title, "status": raw_status, "revision": revision,
                "media_count": len(existing.get("media") or [])}

    def update_showcase_status(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="assign")
        showcase_id = _safe_id(payload.get("showcase_id"), "작품 ID")

        new_status = payload.get("status")
        if new_status not in VALID_WORK_STATUSES and new_status != "restore":
            raise IdentityError("올바른 전시 상태를 선택해 주세요.", 400, "INVALID_STATUS")

        ref = self.db.collection(SHOWCASE_ITEMS).document(showcase_id)
        snap = ref.get()
        if not snap.exists:
            raise IdentityError("전시 작품을 찾을 수 없습니다.", 404, "NOT_FOUND")
        existing = snap.to_dict() or {}
        if existing.get("class_id") != class_id:
            raise IdentityError("해당 학급의 작품만 변경할 수 있습니다.", 403, "SHOWCASE_ACCESS_DENIED")
        current = existing.get("status") or "draft"

        now = _now()
        changes: Dict[str, Any] = {}
        if current == "archived":
            if new_status != "restore":
                raise IdentityError("보관된 작품은 복원한 뒤에 바꿀 수 있습니다.", 409, "SHOWCASE_ARCHIVED")
            previous = existing.get("archived_from")
            # A work that was visible to students comes back hidden so it never reappears unannounced.
            result_status = "hidden" if previous == "published" else (previous if previous in {"draft", "hidden"} else "draft")
            changes.update({"archived_from": None, "archived_at": None})
        else:
            if new_status == "restore":
                raise IdentityError("보관된 작품만 복원할 수 있습니다.", 409, "SHOWCASE_NOT_ARCHIVED")
            result_status = new_status
            if new_status == "published":
                self._require_item_author(class_id, existing)
            if new_status == "archived":
                changes.update({"archived_from": current if current in {"draft", "published", "hidden"} else "draft",
                                "archived_at": now})

        published_at = existing.get("published_at")
        if result_status == "published" and not published_at:
            published_at = now

        revision = existing.get("revision", 0) + 1
        ref.update({
            **changes,
            "status": result_status,
            "published_at": published_at,
            "revision": revision,
            "updated_at": now,
        })
        self._audit(teacher_id, "showcase_status_update", "showcase_item", showcase_id,
                    {"new_status": result_status, "requested": new_status})
        return {"id": showcase_id, "status": result_status, "revision": revision}

    def move_showcase_item(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        """Move a work into another stored, non-archived exhibition of the same class."""
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="assign")
        showcase_id = _safe_id(payload.get("showcase_id"), "작품 ID")
        target = payload.get("exhibition_id")
        if not isinstance(target, str) or not target:
            raise IdentityError("옮길 전시회를 골라 주세요.", 400, "EXHIBITION_REQUIRED")
        ref = self.db.collection(SHOWCASE_ITEMS).document(showcase_id)
        snap = ref.get()
        if not snap.exists:
            raise IdentityError("전시 작품을 찾을 수 없습니다.", 404, "NOT_FOUND")
        existing = snap.to_dict() or {}
        if existing.get("class_id") != class_id:
            raise IdentityError("해당 학급의 작품만 옮길 수 있습니다.", 403, "SHOWCASE_ACCESS_DENIED")
        if existing.get("status") == "archived":
            raise IdentityError("보관된 작품은 먼저 복원해 주세요.", 409, "SHOWCASE_ARCHIVED")
        target = _safe_id(target, "전시회 ID")
        self.exhibitions.require_assignable(class_id, target)
        now = _now()
        revision = existing.get("revision", 0) + 1
        ref.update({"exhibition_id": target, "revision": revision, "updated_at": now})
        self._audit(teacher_id, "showcase_item_move", "showcase_item", showcase_id, {"exhibition_id": target})
        return {"id": showcase_id, "exhibition_id": target, "revision": revision}

    # -- Showcase attachment storage -------------------------------------------

    def _bucket(self):
        return self.bucket_provider() if self.bucket_provider else None

    def _write_bytes(self, path: str, data: bytes):
        bucket = self._bucket()
        if bucket is not None:
            blob = bucket.blob(path)
            blob.upload_from_string(data)
            return getattr(blob, "generation", None)
        self.blobs[path] = data
        return None

    def _read_bytes(self, path: str):
        bucket = self._bucket()
        if bucket is not None:
            blob = bucket.blob(path)
            if not blob.exists():
                return None
            return blob.download_as_bytes()
        return self.blobs.get(path)

    def _delete_bytes(self, path: str):
        bucket = self._bucket()
        if bucket is not None:
            blob = bucket.blob(path)
            if blob.exists():
                blob.delete()
        else:
            self.blobs.pop(path, None)

    @staticmethod
    def _quarantine_path(session_id: str, index: int) -> str:
        return f"{MEDIA_PREFIX}quarantine/{session_id}/chunk_{index:05d}"

    @staticmethod
    def _as_datetime(value: Any) -> Optional[datetime]:
        if isinstance(value, datetime):
            return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        if isinstance(value, str):
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
            except ValueError:
                return None
        return None

    @staticmethod
    def _media_file_name(value: Any) -> str:
        if (not isinstance(value, str) or not value.strip() or len(value) > MAX_MEDIA_FILE_NAME
                or any(c in value for c in "/\\\r\n\x00") or any(ord(c) < 32 for c in value)
                or value.startswith(".") or value != value.strip()):
            raise IdentityError("파일 이름을 확인해 주세요.", 400, "INVALID_FILENAME")
        return value

    @staticmethod
    def _classify(file_name: str, declared_kind: Any, declared_mime: Any):
        """Decide kind, MIME and size limit from the extension. The client's MIME is only cross-checked."""
        ext = ("." + file_name.rsplit(".", 1)[-1].lower()) if "." in file_name else ""
        if ext == ".svg":
            raise IdentityError("보안 정책상 SVG 형식은 지원하지 않습니다.", 400, "UNSUPPORTED_EXTENSION")
        if ext not in MEDIA_EXTENSIONS:
            raise IdentityError("올릴 수 없는 파일 형식입니다. 그림, 소리, 영상, PDF·한글·PPTX 문서만 올릴 수 있습니다.",
                                400, "UNSUPPORTED_EXTENSION")
        kind, mime, subtype = MEDIA_EXTENSIONS[ext]
        if ext == ".webm" and declared_kind == "audio":
            kind, mime, subtype = "audio", "audio/webm", None
        if declared_mime not in (None, ""):
            allowed = DECLARED_MIME_ALIASES.get(mime, {mime})
            if not isinstance(declared_mime, str) or declared_mime.lower().strip() not in allowed:
                raise IdentityError("파일 확장자와 형식이 맞지 않습니다.", 400, "MIME_MISMATCH")
        limit = MAX_VIDEO_BYTES if kind == "video" else MAX_SMALL_MEDIA_BYTES
        return ext, kind, mime, subtype, limit

    def _media_docs(self, **filters):
        query = self.db.collection(SHOWCASE_MEDIA)
        for field, value in filters.items():
            query = query.where(field, "==", value)
        return query.stream()

    def _check_quota(self, class_id: str, added_bytes: int, exclude_media_id: Optional[str] = None):
        def used(cid: str) -> int:
            total = 0
            for snap in self._media_docs(class_id=cid):
                row = snap.to_dict() or {}
                if snap.id != exclude_media_id and row.get("status") in {"pending", "active"}:
                    total += int(row.get("byte_size") or 0)
            return total

        class_used = used(class_id)
        if class_used + added_bytes > CLASS_MEDIA_QUOTA_BYTES:
            raise IdentityError(f"학급 전시 첨부 용량({CLASS_MEDIA_QUOTA_BYTES // MB}MB)을 넘습니다.", 413, "SHOWCASE_MEDIA_QUOTA")
        room = (self.db.collection("classes").document(class_id).get().to_dict() or {})
        owner_id = room.get("owner_id")
        owner_used, seen_current = 0, False
        if owner_id:
            for snap in self.db.collection("classes").where("owner_id", "==", owner_id).stream():
                seen_current = seen_current or snap.id == class_id
                owner_used += class_used if snap.id == class_id else used(snap.id)
        if not seen_current:
            owner_used += class_used
        if owner_used + added_bytes > OWNER_MEDIA_QUOTA_BYTES:
            raise IdentityError(f"담임 선생님의 전시 첨부 전체 용량({OWNER_MEDIA_QUOTA_BYTES // MB}MB)을 넘습니다.",
                                413, "SHOWCASE_MEDIA_QUOTA")

    def _cleanup_expired(self, teacher_id: str):
        """Best-effort sweep of this teacher's stale pending attachments and expired upload sessions."""
        now = _now()
        budget = CLEANUP_BATCH_LIMIT
        try:
            for snap in self.db.collection(SHOWCASE_UPLOAD_SESSIONS).where("teacher_id", "==", teacher_id) \
                    .where("status", "==", "uploading").stream():
                if budget <= 0:
                    return
                row = snap.to_dict() or {}
                created = self._as_datetime(row.get("created_at"))
                if created is not None and now - created > UPLOAD_SESSION_TTL:
                    for index in range(int(row.get("total_chunks") or 0)):
                        self._delete_bytes(self._quarantine_path(snap.id, index))
                    self.db.collection(SHOWCASE_UPLOAD_SESSIONS).document(snap.id).update(
                        {"status": "aborted", "aborted_at": now})
                    budget -= 1
            for snap in self._media_docs(uploaded_by=teacher_id, status="pending"):
                if budget <= 0:
                    return
                row = snap.to_dict() or {}
                created = self._as_datetime(row.get("created_at"))
                if created is not None and now - created > PENDING_MEDIA_TTL and not row.get("showcase_id"):
                    self._delete_bytes(row.get("storage_path") or MEDIA_PREFIX + snap.id)
                    self.db.collection(SHOWCASE_MEDIA).document(snap.id).update({"status": "deleted", "updated_at": now})
                    budget -= 1
        except IdentityError:
            raise
        except Exception:
            # A failed sweep must never block a new upload; leftovers are collected next time.
            return

    # -- Chunked upload (teacher) ----------------------------------------------

    @staticmethod
    def _duration_seconds(value: Any, kind: str) -> Optional[int]:
        """Browser-measured length of a video/audio file, kept for display only. Ignored for other kinds."""
        if value is None or kind not in ("video", "audio"):
            return None
        invalid = IdentityError("재생 길이를 확인해 주세요.", 400, "INVALID_DURATION")
        if type(value) not in (int, float) or value != value or value in (float("inf"), float("-inf")):
            raise invalid
        if not 0 < value <= MAX_DURATION_SECONDS:
            raise invalid
        return max(1, round(value))

    def upload_start(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="assign")
        file_name = self._media_file_name(payload.get("file_name"))
        ext, kind, mime, _subtype, limit = self._classify(file_name, payload.get("kind"), payload.get("mime_type"))
        size = payload.get("size")
        if type(size) is not int or size <= 0 or size > limit:
            raise IdentityError(f"{'영상은 50MB' if kind == 'video' else '그림·소리·문서는 5MB'} 이하, 1바이트 이상이어야 합니다.",
                                413, "REQUEST_TOO_LARGE")
        sha256 = str(payload.get("sha256") or "").lower().strip()
        if not SHA256_RE.fullmatch(sha256):
            raise IdentityError("파일 SHA-256 해시를 확인해 주세요.", 400, "INVALID_SHA256")
        duration = self._duration_seconds(payload.get("duration_seconds"), kind)
        self._check_quota(class_id, size)
        self._cleanup_expired(teacher_id)

        chunk_size = UPLOAD_CHUNK_BYTES
        total_chunks = (size + chunk_size - 1) // chunk_size
        session_id = f"smup_{uuid.uuid4().hex}"
        self.db.collection(SHOWCASE_UPLOAD_SESSIONS).document(session_id).set({
            "session_id": session_id, "class_id": class_id, "teacher_id": teacher_id, "kind": kind,
            "file_name": file_name, "extension": ext, "mime_type": mime,
            "declared_mime": str(payload.get("mime_type") or "")[:100],
            "expected_size": size, "expected_sha256": sha256, "chunk_size": chunk_size,
            "total_chunks": total_chunks, "received_chunks": [], "status": "uploading", "created_at": _now(),
            **({"duration_seconds": duration} if duration is not None else {}),
        })
        return {"session_id": session_id, "chunk_size": chunk_size, "total_chunks": total_chunks}

    def _own_session(self, actor: Dict[str, Any], session_id: Any, *, require_uploading: bool = True):
        teacher_id = self._teacher_id(actor)
        session_id = _safe_id(session_id, "업로드 세션 ID")
        snap = self.db.collection(SHOWCASE_UPLOAD_SESSIONS).document(session_id).get()
        if not snap.exists:
            raise IdentityError("업로드 세션을 찾을 수 없습니다. 처음부터 다시 시도해 주세요.", 404, "SESSION_NOT_FOUND")
        session = snap.to_dict() or {}
        if session.get("teacher_id") != teacher_id:
            raise IdentityError("업로드를 시작한 선생님만 이어서 올릴 수 있습니다.", 403, "SESSION_ACCESS_DENIED")
        # The teacher must still be allowed to write to this class.
        self._require_teacher_class(actor, session.get("class_id"), action="assign")
        if require_uploading:
            if session.get("status") != "uploading":
                raise IdentityError("이미 끝났거나 취소된 업로드입니다.", 409, "SESSION_NOT_ACTIVE")
            created = self._as_datetime(session.get("created_at"))
            if created is None or _now() - created > UPLOAD_SESSION_TTL:
                raise IdentityError("업로드 시간이 지났습니다. 처음부터 다시 시도해 주세요.", 409, "SESSION_EXPIRED")
        return session_id, session

    def upload_chunk(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id, session = self._own_session(actor, payload.get("session_id"))
        index = payload.get("chunk_index")
        total = int(session["total_chunks"])
        if type(index) is not int or not 0 <= index < total:
            raise IdentityError("조각 번호를 확인해 주세요.", 400, "INVALID_CHUNK_INDEX")
        data_b64 = payload.get("data_b64")
        if not isinstance(data_b64, str) or len(data_b64) > (UPLOAD_CHUNK_BYTES * 4) // 3 + 16:
            raise IdentityError("조각 데이터를 확인해 주세요.", 413, "REQUEST_TOO_LARGE")
        try:
            chunk = base64.b64decode(data_b64, validate=True)
        except (binascii.Error, ValueError):
            raise IdentityError("조각 데이터를 확인해 주세요.", 400, "INVALID_REQUEST")
        expected = (int(session["expected_size"]) - index * int(session["chunk_size"])
                    if index == total - 1 else int(session["chunk_size"]))
        if not chunk or len(chunk) > UPLOAD_CHUNK_BYTES or len(chunk) != expected:
            raise IdentityError("조각 크기가 예상과 다릅니다.", 400, "CHUNK_SIZE_MISMATCH")
        declared = str(payload.get("chunk_sha256") or "").lower().strip()
        if declared and declared != hashlib.sha256(chunk).hexdigest():
            raise IdentityError("조각 해시가 일치하지 않습니다.", 400, "CHUNK_HASH_MISMATCH")
        self._write_bytes(self._quarantine_path(session_id, index), chunk)
        received = sorted(set(session.get("received_chunks") or []) | {index})
        self.db.collection(SHOWCASE_UPLOAD_SESSIONS).document(session_id).update({"received_chunks": received})
        return {"session_id": session_id, "chunk_index": index, "received_count": len(received),
                "total_chunks": total, "is_complete": len(received) == total}

    def _validate_media_bytes(self, content: bytes, session: Dict[str, Any]):
        kind, ext, mime = session["kind"], session["extension"], session["mime_type"]
        file_name = session["file_name"]
        if kind in ("image", "audio"):
            validate_media_content(content, file_name, mime, kind)
        else:
            detected = verify_file_signature(content, ext, MEDIA_EXTENSIONS[ext][2])
            if detected != mime:
                raise IdentityError("파일 확장자와 실제 형식이 맞지 않습니다.", 400, "INVALID_FILE_SIGNATURE")

    def upload_complete(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        session_id, session = self._own_session(actor, payload.get("session_id"))
        total = int(session["total_chunks"])
        missing = sorted(set(range(total)) - set(session.get("received_chunks") or []))
        if missing:
            raise IdentityError(f"아직 올라오지 않은 조각이 있습니다: {missing[:5]}", 400, "CHUNKS_INCOMPLETE")
        assembled = bytearray()
        for index in range(total):
            chunk = self._read_bytes(self._quarantine_path(session_id, index))
            if chunk is None:
                raise IdentityError(f"조각 {index}을(를) 읽을 수 없습니다. 다시 올려 주세요.", 409, "CHUNK_DATA_MISSING")
            assembled.extend(chunk)
        content = bytes(assembled)
        if len(content) != int(session["expected_size"]):
            raise IdentityError("합친 파일 크기가 예상과 다릅니다.", 400, "SIZE_MISMATCH")
        digest = hashlib.sha256(content).hexdigest()
        if digest != session["expected_sha256"]:
            raise IdentityError("합친 파일의 SHA-256 해시가 일치하지 않습니다.", 400, "HASH_MISMATCH")
        self._validate_media_bytes(content, session)
        class_id = session["class_id"]
        media_id = uuid.uuid4().hex
        self._check_quota(class_id, len(content))

        storage_path = MEDIA_PREFIX + media_id
        generation = self._write_bytes(storage_path, content)
        now = _now()
        row = {"id": media_id, "class_id": class_id, "uploaded_by": session["teacher_id"], "showcase_id": None,
               "kind": session["kind"], "file_name": session["file_name"], "mime_type": session["mime_type"],
               "extension": session["extension"], "byte_size": len(content), "sha256": digest,
               "storage_path": storage_path, "status": "pending", "created_at": now, "updated_at": now}
        if generation is not None:
            row["storage_generation"] = int(generation)
        if session.get("duration_seconds"):
            row["duration_seconds"] = session["duration_seconds"]
        self.db.collection(SHOWCASE_MEDIA).document(media_id).set(row)
        for index in range(total):
            self._delete_bytes(self._quarantine_path(session_id, index))
        self.db.collection(SHOWCASE_UPLOAD_SESSIONS).document(session_id).update(
            {"status": "completed", "media_id": media_id, "completed_at": now})
        self._audit(session["teacher_id"], "showcase_media_upload", "showcase_media", media_id,
                    {"kind": session["kind"], "byte_size": len(content)})
        return {"media_id": media_id, "kind": session["kind"], "file_name": session["file_name"],
                "mime_type": session["mime_type"], "byte_size": len(content)}

    def discard_media(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="assign")
        media_id = _safe_id(payload.get("media_id"), "첨부 ID")
        ref = self.db.collection(SHOWCASE_MEDIA).document(media_id)
        snap = ref.get()
        row = snap.to_dict() if snap.exists else None
        if not row or row.get("class_id") != class_id or row.get("uploaded_by") != teacher_id:
            raise IdentityError("첨부 파일을 찾을 수 없습니다.", 404, "SHOWCASE_MEDIA_NOT_FOUND")
        if row.get("status") == "deleted":
            return {"media_id": media_id, "status": "deleted"}
        if row.get("status") != "pending" or row.get("showcase_id"):
            raise IdentityError("이미 작품에 붙은 첨부는 지울 수 없습니다.", 409, "SHOWCASE_MEDIA_IN_USE")
        self._delete_bytes(row.get("storage_path") or MEDIA_PREFIX + media_id)
        ref.update({"status": "deleted", "updated_at": _now()})
        return {"media_id": media_id, "status": "deleted"}

    # -- Serving attachments ---------------------------------------------------

    def _resolve_media(self, actor: Dict[str, Any], class_id: Any, showcase_id: Any, media_id: Any) -> Dict[str, Any]:
        """Authorize and locate one attachment of a work. Run on every request; nothing is cached."""
        class_id = _safe_id(class_id, "학급 ID")
        showcase_id = _safe_id(showcase_id, "작품 ID")
        media_id = _safe_id(media_id, "첨부 ID")
        role = actor.get("role") if isinstance(actor, dict) else None
        if role == "teacher":
            self._require_teacher_class(actor, class_id, action="read")
        elif role == "student":
            self._require_student_class(actor, class_id)
        else:
            raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")
        snap = self.db.collection(SHOWCASE_ITEMS).document(showcase_id).get()
        if not snap.exists:
            raise IdentityError("전시 작품을 찾을 수 없습니다.", 404, "NOT_FOUND")
        item = snap.to_dict() or {}
        if item.get("class_id") != class_id:
            raise IdentityError("해당 학급의 작품이 아닙니다.", 403, "SHOWCASE_ACCESS_DENIED")
        self._require_item_author(class_id, item)
        if role == "student":
            self.exhibitions.require_student_item_visible(class_id, item)
        if role == "student" and item.get("status") != "published":
            raise IdentityError("공개 승인된 작품만 열람할 수 있습니다.", 404, "SHOWCASE_NOT_PUBLISHED")
        entry = next((m for m in (item.get("media") or []) if isinstance(m, dict) and m.get("id") == media_id), None)
        if entry is None:
            raise IdentityError("첨부를 찾을 수 없습니다.", 404, "SHOWCASE_MEDIA_NOT_FOUND")

        if entry.get("source") == "answer":
            row = self._answer_media_row(item.get("student_id"), item.get("assignment_id"),
                                         item.get("source_version_id"), media_id, reading=True)
            if self._author_kind(item) != "student" or ANSWER_MEDIA_KINDS[row["media_type"]] != entry.get("kind"):
                raise IdentityError("원본 답안 자료가 삭제되었습니다.", 404, "SHOWCASE_MEDIA_GONE")
            path = "media/" + media_id
            if row.get("storage_path") not in (None, path):
                raise IdentityError("원본 답안 자료가 삭제되었습니다.", 404, "SHOWCASE_MEDIA_GONE")
            mime = str(row.get("mime_type") or "").lower()
            kind = entry["kind"]
            file_name = row.get("file_name") or entry.get("file_name") or "media"
            generation = row.get("storage_generation", row.get("generation"))
            missing = IdentityError("원본 답안 자료가 삭제되었습니다.", 404, "SHOWCASE_MEDIA_GONE")
        else:
            row_snap = self.db.collection(SHOWCASE_MEDIA).document(media_id).get()
            row = row_snap.to_dict() if row_snap.exists else None
            path = MEDIA_PREFIX + media_id
            if (not row or row.get("class_id") != class_id or row.get("showcase_id") != showcase_id
                    or row.get("status") != "active" or row.get("storage_path") != path):
                raise IdentityError("첨부 파일을 찾을 수 없습니다.", 404, "SHOWCASE_MEDIA_MISSING")
            mime = str(row.get("mime_type") or "").lower()
            kind = row.get("kind")
            file_name = row.get("file_name") or entry.get("file_name") or "media"
            generation = row.get("storage_generation")
            missing = IdentityError("첨부 파일을 찾을 수 없습니다.", 404, "SHOWCASE_MEDIA_MISSING")
        if mime not in SERVED_MIME_TYPES:
            mime = "application/octet-stream"
        size = row.get("byte_size")
        if type(size) is not int or size <= 0:
            raise IdentityError("첨부 파일 정보를 확인할 수 없습니다.", 409, "SHOWCASE_MEDIA_TAMPERED")
        return {"item": item, "entry": entry, "row": row, "path": path, "mime": mime, "kind": kind,
                "file_name": str(file_name), "size": size, "sha256": row.get("sha256"),
                "generation": generation, "missing": missing, "source": entry.get("source")}

    def _verify_whole(self, res: Dict[str, Any], data: Optional[bytes]) -> bytes:
        if data is None:
            raise res["missing"]
        if len(data) != res["size"] or (res["sha256"] and hashlib.sha256(data).hexdigest() != res["sha256"]):
            raise IdentityError("첨부 파일의 무결성을 확인하지 못했습니다.", 409, "SHOWCASE_MEDIA_TAMPERED")
        return data

    def _read_whole(self, res: Dict[str, Any]) -> bytes:
        if res["size"] > MAX_VIDEO_BYTES:
            raise IdentityError("첨부 파일 크기가 올바르지 않습니다.", 409, "SHOWCASE_MEDIA_TAMPERED")
        return self._verify_whole(res, self._read_bytes(res["path"]))

    @staticmethod
    def _parse_range(range_header: str, size: int):
        header = (range_header or "").strip() or "bytes=0-"
        match = re.fullmatch(r"bytes=(\d{0,15})-(\d{0,15})", header)
        invalid = IdentityError("요청한 범위를 확인해 주세요.", 416, "SHOWCASE_RANGE_INVALID")
        if not match or (not match.group(1) and not match.group(2)):
            raise invalid
        if not match.group(1):
            length = int(match.group(2))
            if length <= 0:
                raise invalid
            start, end = max(0, size - length), size - 1
        else:
            start = int(match.group(1))
            end = int(match.group(2)) if match.group(2) else size - 1
            if match.group(2) and end < start:
                raise invalid
        if start >= size:
            raise invalid
        return start, min(end, size - 1, start + RANGE_CHUNK_BYTES - 1)

    def _verified_storage_range(self, bucket, res: Dict[str, Any], start: int, end: int) -> bytes:
        """Serve a bounded slice of a large object pinned to one generation, hash-checked once per generation."""
        blob = bucket.blob(res["path"])
        if not blob.exists():
            raise res["missing"]
        blob.reload()
        size, generation = int(blob.size), int(blob.generation)
        recorded = res.get("generation")
        if size != res["size"] or (recorded is not None and int(recorded) != generation):
            raise IdentityError("첨부 파일의 무결성을 확인하지 못했습니다.", 409, "SHOWCASE_MEDIA_TAMPERED")
        pinned = bucket.blob(res["path"], generation=generation)
        key = (res["path"], generation, res["sha256"])
        with self._range_lock:
            if key not in self._range_verified:
                digest, count = hashlib.sha256(), 0
                with pinned.open("rb", chunk_size=4 * MB, if_generation_match=generation, raw_download=True) as reader:
                    while block := reader.read(4 * MB):
                        count += len(block)
                        if count > size:
                            raise IdentityError("첨부 파일의 무결성을 확인하지 못했습니다.", 409, "SHOWCASE_MEDIA_TAMPERED")
                        digest.update(block)
                if count != size or (res["sha256"] and digest.hexdigest() != res["sha256"]):
                    raise IdentityError("첨부 파일의 무결성을 확인하지 못했습니다.", 409, "SHOWCASE_MEDIA_TAMPERED")
                if len(self._range_verified) >= 128:
                    self._range_verified.pop(next(iter(self._range_verified)))
                self._range_verified[key] = True
        chunk = pinned.download_as_bytes(start=start, end=end, if_generation_match=generation, raw_download=True)
        if len(chunk) != end - start + 1:
            raise IdentityError("첨부 파일 조각이 불완전합니다.", 409, "SHOWCASE_MEDIA_TAMPERED")
        return chunk

    def read_showcase_media(self, actor: Dict[str, Any], class_id: str, showcase_id: str, media_id: str,
                            range_header: str = "") -> Dict[str, Any]:
        res = self._resolve_media(actor, class_id, showcase_id, media_id)
        size = res["size"]
        base = {"filename": res["file_name"], "content_type": res["mime"], "kind": res["kind"], "size": size}
        big = size > MAX_SMALL_MEDIA_BYTES
        if not big and not (range_header or "").strip():
            return {**base, "data": self._read_whole(res), "range": None, "is_partial": False}
        start, end = self._parse_range(range_header, size)
        bucket = self._bucket()
        if big and bucket is not None:
            data = self._verified_storage_range(bucket, res, start, end)
        else:
            data = self._read_whole(res)[start:end + 1]
        return {**base, "data": data, "range": (start, end, size), "is_partial": True}

    def read_showcase_slides(self, actor: Dict[str, Any], class_id: str, showcase_id: str, media_id: str) -> Dict[str, Any]:
        res = self._resolve_media(actor, class_id, showcase_id, media_id)
        if res["kind"] != "document" or not str(res["file_name"]).lower().endswith(".pptx"):
            raise IdentityError("슬라이드를 볼 수 없는 첨부입니다.", 400, "SHOWCASE_SLIDES_UNSUPPORTED")
        data = self._read_whole(res)
        try:
            extracted = extract_pptx_slides(data)
        except Exception:
            raise IdentityError("슬라이드를 읽을 수 없습니다. 내려받아 확인해 주세요.", 422, "SHOWCASE_SLIDES_UNAVAILABLE")
        slides, image_bytes, truncated = [], 0, False
        for slide in extracted[:MAX_SLIDES]:
            images = []
            for image in (slide.get("images") or []):
                mime = str(image.get("mime") or "").lower()
                data_url = image.get("data_url")
                if mime not in SLIDE_IMAGE_MIMES or not isinstance(data_url, str) \
                        or not data_url.startswith(f"data:{mime};base64,"):
                    continue
                if truncated or image_bytes + len(data_url) > MAX_SLIDE_IMAGE_BYTES:
                    truncated = True
                    continue
                image_bytes += len(data_url)
                images.append({"name": str(image.get("name") or "")[:150], "mime": mime, "data_url": data_url})
            slides.append({"index": slide.get("index"), "title": str(slide.get("title") or ""),
                           "paragraphs": [str(p) for p in (slide.get("paragraphs") or [])][:200],
                           "images": images})
        result = {"slides": slides, "total_slides": len(extracted)}
        if truncated:
            result["images_truncated"] = True
        return result

    # -- Comment Operations (Approval-Gated) ----------------------------------

    def submit_comment(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        class_id = payload.get("class_id")
        showcase_id = _safe_id(payload.get("showcase_id"), "작품 ID")
        content = _sanitize_comment_text(payload.get("content"))

        role = actor.get("role")
        if role == "student":
            self._require_student_class(actor, class_id)
            author_id = str(actor["id"])
            st_snap = self.db.collection("students").document(author_id).get()
            author_name = (st_snap.to_dict() or {}).get("name", "학생") if st_snap.exists else "학생"
            author_role = "student"
            initial_status = "pending"  # Must be approved by teacher
        elif role == "teacher":
            self._require_teacher_class(actor, class_id, action="assign")
            author_id = self._teacher_id(actor)
            t_snap = self.db.collection("teachers").document(author_id).get()
            author_name = (t_snap.to_dict() or {}).get("name", "선생님") if t_snap.exists else "선생님"
            author_role = "teacher"
            initial_status = "approved"  # Teacher comment is automatically approved
        else:
            raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")

        # Verify showcase item exists and is published
        sc_snap = self.db.collection(SHOWCASE_ITEMS).document(showcase_id).get()
        if not sc_snap.exists:
            raise IdentityError("전시 작품을 찾을 수 없습니다.", 404, "NOT_FOUND")
        sc_doc = sc_snap.to_dict() or {}
        if sc_doc.get("class_id") != class_id:
            raise IdentityError("해당 학급의 작품에만 댓글을 작성할 수 있습니다.", 403, "SHOWCASE_ACCESS_DENIED")
        self._require_item_author(class_id, sc_doc)
        if sc_doc.get("status") == "archived":
            raise IdentityError("보관된 작품에는 댓글을 남길 수 없습니다.", 409, "SHOWCASE_ARCHIVED")
        if role == "student":
            self.exhibitions.require_student_item_visible(class_id, sc_doc)
        if sc_doc.get("status") != "published" and role != "teacher":
            raise IdentityError("공개된 작품에만 댓글을 남길 수 있습니다.", 400, "SHOWCASE_NOT_PUBLISHED")
        if role == "student":
            self.exhibitions.require_comment_open(class_id, sc_doc)

        now = _now()
        comment_id = uuid.uuid4().hex
        comment_doc = {
            "id": comment_id,
            "showcase_id": showcase_id,
            "class_id": class_id,
            "author_id": author_id,
            "author_name": author_name,
            "author_role": author_role,
            "content": content,
            "status": initial_status,
            "teacher_moderation_note": "",
            "moderated_by": author_id if role == "teacher" else None,
            "moderated_at": now if role == "teacher" else None,
            "created_at": now,
            "updated_at": now,
        }
        self.db.collection(SHOWCASE_COMMENTS).document(comment_id).set(comment_doc)
        self._audit(author_id, "showcase_comment_submit", "showcase_comment", comment_id, {"status": initial_status})

        return {
            "id": comment_id,
            "status": initial_status,
            "message": "선생님의 확인 후 게시됩니다." if initial_status == "pending" else "댓글이 등록되었습니다.",
        }

    def moderate_comment(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="assign")
        comment_id = _safe_id(payload.get("comment_id"), "댓글 ID")
        action = payload.get("action")

        if action not in VALID_MODERATION_ACTIONS:
            raise IdentityError("올바른 검토 동작(approve, reject, hide, delete)을 선택해 주세요.", 400, "INVALID_ACTION")

        teacher_note = _text(payload.get("teacher_moderation_note") or "", "지도 메모", 500, required=False)

        c_ref = self.db.collection(SHOWCASE_COMMENTS).document(comment_id)
        snap = c_ref.get()
        if not snap.exists:
            raise IdentityError("댓글을 찾을 수 없습니다.", 404, "NOT_FOUND")
        c_doc = snap.to_dict() or {}
        if c_doc.get("class_id") != class_id:
            raise IdentityError("해당 학급의 댓글만 검토할 수 있습니다.", 403, "SHOWCASE_ACCESS_DENIED")

        status_map = {
            "approve": "approved",
            "reject": "rejected",
            "hide": "hidden",
            "delete": "deleted",
        }
        new_status = status_map[action]
        now = _now()

        c_ref.update({
            "status": new_status,
            "teacher_moderation_note": teacher_note,
            "moderated_by": teacher_id,
            "moderated_at": now,
            "updated_at": now,
        })
        self._audit(teacher_id, "showcase_comment_moderate", "showcase_comment", comment_id, {"action": action, "new_status": new_status})

        return {"id": comment_id, "action": action, "status": new_status}
