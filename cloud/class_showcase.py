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
from datetime import datetime, timezone
import hashlib
import json
import copy
import re
import uuid
from typing import Any, Dict, List, Optional

from .identity import IdentityError
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text

SHOWCASE_ITEMS = "classShowcaseItems"
SHOWCASE_COMMENTS = "classShowcaseComments"

MAX_TITLE_LENGTH = 120
MAX_CONTENT_LENGTH = 50000  # Matches the existing answer text limit.
MAX_TEACHER_NOTE_LENGTH = 1000
MAX_COMMENT_LENGTH = 300
MAX_REVISION = 1_000_000

VALID_WORK_STATUSES = {"draft", "published", "hidden", "archived"}
VALID_MODERATION_ACTIONS = {"approve", "reject", "hide", "delete"}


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

    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db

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
        content = _text(version.get("body"), "작품 내용", MAX_CONTENT_LENGTH)
        digest = hashlib.sha256(json.dumps([version_id, title, content], ensure_ascii=False,
                                           separators=(",", ":")).encode("utf-8")).hexdigest()
        return {"source_version_id": version_id, "assignment_id": assignment_id,
                "title": title, "content_text": content, "source_digest": digest}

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

    def list_showcase_items(self, actor: Dict[str, Any], class_id: str) -> List[Dict[str, Any]]:
        class_id = _safe_id(class_id, "학급 ID")
        role = actor.get("role")

        if role == "teacher":
            self._require_teacher_class(actor, class_id, action="read")
            items = []
            for snap in self.db.collection(SHOWCASE_ITEMS).where("class_id", "==", class_id).stream():
                doc = snap.to_dict() or {}
                if doc.get("status") == "archived" or not self._active_member(class_id, doc.get("student_id")):
                    continue
                items.append({
                    "id": snap.id,
                    "class_id": class_id,
                    "student_id": doc.get("student_id", ""),
                    "student_name": doc.get("student_name", "학생"),
                    "title": doc.get("title", ""),
                    "content_preview": (doc.get("content_text") or "")[:120],
                    "status": doc.get("status", "draft"),
                    "teacher_note": doc.get("teacher_note", ""),
                    "revision": doc.get("revision", 0),
                    "created_at": _iso(doc.get("created_at")),
                    "published_at": _iso(doc.get("published_at")),
                })
            # Neutral sort by publication or creation time (no likes or rankings)
            items.sort(key=lambda x: str(x.get("published_at") or x.get("created_at") or ""), reverse=True)
            return items

        elif role == "student":
            self._require_student_class(actor, class_id)
            items = []
            # Students can ONLY see published items
            for snap in self.db.collection(SHOWCASE_ITEMS).where("class_id", "==", class_id).where("status", "==", "published").stream():
                doc = snap.to_dict() or {}
                if not self._active_member(class_id, doc.get("student_id")):
                    continue
                items.append({
                    "id": snap.id,
                    "class_id": class_id,
                    "student_name": doc.get("student_name", "학생"),
                    "title": doc.get("title", ""),
                    "content_preview": (doc.get("content_text") or "")[:120],
                    "teacher_note": doc.get("teacher_note", ""),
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
        self._require_work_student(class_id, doc.get("student_id"))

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
                "student_id": doc.get("student_id", ""),
                "student_name": doc.get("student_name", "학생"),
                "title": doc.get("title", ""),
                "content_text": doc.get("content_text", ""),
                "media_urls": doc.get("media_urls") or [],
                "status": doc.get("status", "draft"),
                "teacher_note": doc.get("teacher_note", ""),
                "revision": doc.get("revision", 0),
                "created_at": _iso(doc.get("created_at")),
                "published_at": _iso(doc.get("published_at")),
                "comments": comments,
            }

        elif role == "student":
            self._require_student_class(actor, class_id)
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
                "student_name": doc.get("student_name", "학생"),
                "title": doc.get("title", ""),
                "content_text": doc.get("content_text", ""),
                "media_urls": doc.get("media_urls") or [],
                "teacher_note": doc.get("teacher_note", ""),
                "published_at": _iso(doc.get("published_at")),
                "comments": comments,
            }

        raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")

    def save_showcase_item(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="assign")

        student_id = _safe_id(payload.get("student_id"), "학생 ID")
        self._require_work_student(class_id, student_id)
        source = None
        if payload.get("source_version_id"):
            source = self._portfolio_work(actor, class_id, student_id, payload["source_version_id"])
            if payload.get("source_digest") != source["source_digest"]:
                raise IdentityError("작품이 변경되었습니다. 내용을 다시 확인해 주세요.", 409, "SHOWCASE_SOURCE_CHANGED")
            title, content_text = source["title"], source["content_text"]
        else:
            title = _text(payload.get("title"), "작품 제목", MAX_TITLE_LENGTH)
            content_text = _text(payload.get("content_text"), "작품 내용", MAX_CONTENT_LENGTH)
        teacher_note = _text(payload.get("teacher_note") or "", "교사 추천 메모", MAX_TEACHER_NOTE_LENGTH, required=False)

        raw_status = payload.get("status") or "draft"
        if raw_status not in VALID_WORK_STATUSES:
            raise IdentityError("올바른 전시 상태를 선택해 주세요.", 400, "INVALID_STATUS")

        # Fetch student name
        st_snap = self.db.collection("students").document(student_id).get()
        student_name = (st_snap.to_dict() or {}).get("name", "학생") if st_snap.exists else "학생"

        now = _now()
        showcase_id = payload.get("showcase_id")

        if showcase_id:
            showcase_id = _safe_id(showcase_id, "작품 ID")
            ref = self.db.collection(SHOWCASE_ITEMS).document(showcase_id)
            snap = ref.get()
            if not snap.exists:
                raise IdentityError("수정할 작품을 찾을 수 없습니다.", 404, "NOT_FOUND")
            existing = snap.to_dict() or {}
            if existing.get("class_id") != class_id:
                raise IdentityError("해당 학급의 작품만 수정할 수 있습니다.", 403, "SHOWCASE_ACCESS_DENIED")
            if existing.get("student_id") != student_id:
                raise IdentityError("원래 작품의 학생을 변경할 수 없습니다.", 403, "SHOWCASE_ACCESS_DENIED")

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
            ref.set(doc)
            self._audit(teacher_id, "showcase_item_update", "showcase_item", showcase_id, {"revision": revision, "status": raw_status})
        else:
            showcase_id = uuid.uuid4().hex
            ref = self.db.collection(SHOWCASE_ITEMS).document(showcase_id)
            revision = 0
            doc = {
                "id": showcase_id,
                "class_id": class_id,
                "teacher_id": teacher_id,
                "student_id": student_id,
                "student_name": student_name,
                "assignment_id": source["assignment_id"] if source else None,
                "source_version_id": source["source_version_id"] if source else None,
                "title": title,
                "content_text": content_text,
                "media_urls": payload.get("media_urls") or [],
                "teacher_note": teacher_note,
                "status": raw_status,
                "published_at": now if raw_status == "published" else None,
                "revision": revision,
                "created_at": now,
                "updated_at": now,
            }
            ref.set(doc)
            self._audit(teacher_id, "showcase_item_create", "showcase_item", showcase_id, {"status": raw_status})

        return {"id": showcase_id, "title": title, "status": raw_status, "revision": revision}

    def update_showcase_status(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="assign")
        showcase_id = _safe_id(payload.get("showcase_id"), "작품 ID")

        new_status = payload.get("status")
        if new_status not in VALID_WORK_STATUSES:
            raise IdentityError("올바른 전시 상태를 선택해 주세요.", 400, "INVALID_STATUS")

        ref = self.db.collection(SHOWCASE_ITEMS).document(showcase_id)
        snap = ref.get()
        if not snap.exists:
            raise IdentityError("전시 작품을 찾을 수 없습니다.", 404, "NOT_FOUND")
        existing = snap.to_dict() or {}
        if existing.get("class_id") != class_id:
            raise IdentityError("해당 학급의 작품만 변경할 수 있습니다.", 403, "SHOWCASE_ACCESS_DENIED")
        if new_status == "published":
            self._require_work_student(class_id, existing.get("student_id"))

        now = _now()
        published_at = existing.get("published_at")
        if new_status == "published" and not published_at:
            published_at = now

        revision = existing.get("revision", 0) + 1
        ref.update({
            "status": new_status,
            "published_at": published_at,
            "revision": revision,
            "updated_at": now,
        })
        self._audit(teacher_id, "showcase_status_update", "showcase_item", showcase_id, {"new_status": new_status})
        return {"id": showcase_id, "status": new_status, "revision": revision}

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
        self._require_work_student(class_id, sc_doc.get("student_id"))
        if sc_doc.get("status") != "published" and role != "teacher":
            raise IdentityError("공개된 작품에만 댓글을 남길 수 있습니다.", 400, "SHOWCASE_NOT_PUBLISHED")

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
