"""Worksheet annotation operations (A12) for ``LearningExtensionsService``.

``LearningExtensionsService`` in ``cloud/learning_extensions.py`` inherits ``WorksheetAnnotationsMixin``.
Rule: this module never imports ``cloud.learning_extensions`` (that module imports this one).
"""

import uuid
from datetime import datetime, timezone

from .identity import IdentityError
from .learning_common import iso as _iso, text as _text


WORKSHEET_ANNOTATION_KINDS = frozenset({"text", "drawing", "teacher_feedback"})
WORKSHEET_VISIBILITIES = frozenset({"student", "teacher"})
WORKSHEET_ANNOTATION_MAX_BODY = 2000
WORKSHEET_ANNOTATION_MAX_PAGE = 500


class WorksheetAnnotationsMixin:
    """Worksheet annotations; authorization helpers and audit remain service-owned."""

    # ------------------------------------------------------------------
    # A12 Worksheet annotations
    # ------------------------------------------------------------------
    def _worksheet_context(self, actor, attachment_id, assignment_id=None):
        attachment_id = _text(attachment_id, "활동지 파일 ID", 128)
        att_snap = self.db.collection("attachments").document(attachment_id).get()
        if not att_snap.exists:
            raise IdentityError("활동지 파일을 찾을 수 없습니다.", 404, "NOT_FOUND")
        att = att_snap.to_dict() or {}
        problem_snap = self.db.collection("problems").document(att.get("problem_id", "")).get()
        if not problem_snap.exists:
            raise IdentityError("활동지의 문제를 찾을 수 없습니다.", 404, "NOT_FOUND")
        problem = problem_snap.to_dict() or {}
        problem["id"] = problem_snap.id
        if actor.get("role") == "teacher":
            authorized = att.get("owner_id") == actor.get("id")
            if not authorized and assignment_id and self.assessment:
                assignment, _ = self.assessment._authorize_teacher_assignment(
                    actor, assignment_id, action="read")
                ids = {item.get("id") for item in assignment.get("snapshot", {}).get("attachments", [])}
                authorized = attachment_id in ids
            if not authorized:
                raise IdentityError("이 활동지에 주석을 달 권한이 없습니다.", 403, "ACCESS_DENIED")
        else:
            if not assignment_id or not self.assessment:
                raise IdentityError("과제 ID가 필요합니다.", 400, "INVALID_REQUEST")
            assignment, _ = self.assessment._authorize_student_assignment(actor, assignment_id)
            ids = {item.get("id") for item in assignment.get("snapshot", {}).get("attachments", [])}
            if attachment_id not in ids:
                raise IdentityError("이 과제의 활동지가 아닙니다.", 403, "ACCESS_DENIED")
        return attachment_id, att, problem

    @staticmethod
    def _annotation_row(doc, actor_id):
        return {"id": doc.get("id"), "attachment_id": doc.get("attachment_id"),
                "problem_id": doc.get("problem_id"), "page": doc.get("page"),
                "x": doc.get("x"), "y": doc.get("y"), "width": doc.get("width"),
                "height": doc.get("height"), "kind": doc.get("kind"), "body": doc.get("body"),
                "visibility": doc.get("visibility"), "created_at": _iso(doc.get("created_at")),
                "updated_at": _iso(doc.get("updated_at")),
                "author_role": doc.get("author_role", "student"),
                "mine": doc.get("author_id") == actor_id}

    def list_worksheet_annotations(self, actor, attachment_id, problem_id=None, assignment_id=None):
        attachment_id, att, problem = self._worksheet_context(actor, attachment_id, assignment_id)
        if problem_id and problem_id != problem.get("id"):
            raise IdentityError("활동지와 문제가 일치하지 않습니다.", 400, "INVALID_REQUEST")
        anns = []
        for snap in (self.db.collection("worksheetAnnotations")
                     .where("attachment_id", "==", attachment_id).stream()):
            doc = snap.to_dict() or {}
            doc["id"] = snap.id
            if actor.get("role") == "student":
                if doc.get("author_id") != actor.get("id"):
                    if doc.get("visibility") != "student" or doc.get("author_role") != "teacher":
                        continue
            anns.append(doc)
        anns.sort(key=lambda item: (item.get("page", 1), str(item.get("created_at", ""))))
        return {"role": actor.get("role"), "attachment": {"id": attachment_id, "name": att.get("name", ""),
                "mime": att.get("mime", "")}, "problem": {"id": problem.get("id"),
                "title": problem.get("title", "")},
                "annotations": [self._annotation_row(doc, actor.get("id")) for doc in anns],
                "notice": ("좌표는 페이지 기준 0~1 비율입니다. 학생 공개 주석과 교사 전용 주석을 구분합니다."
                           if actor.get("role") == "teacher" else
                           "선생님이 공개한 주석과 내가 남긴 주석만 보입니다. 다른 학생의 주석은 보이지 않습니다.")}

    def save_worksheet_annotation(self, actor, payload):
        attachment_id, att, problem = self._worksheet_context(
            actor, payload.get("attachment_id"), payload.get("assignment_id"))
        kind = payload.get("kind") or "text"
        if kind not in WORKSHEET_ANNOTATION_KINDS:
            raise IdentityError("주석 종류를 확인해 주세요.", 400, "INVALID_REQUEST")
        visibility = payload.get("visibility") or "teacher"
        if visibility not in WORKSHEET_VISIBILITIES:
            raise IdentityError("공개 범위를 확인해 주세요.", 400, "INVALID_REQUEST")
        if actor.get("role") == "student" and kind == "teacher_feedback":
            raise IdentityError("교사 피드백 종류는 교사만 만들 수 있습니다.", 403, "ACCESS_DENIED")
        body = _text(payload.get("body"), "주석 내용", WORKSHEET_ANNOTATION_MAX_BODY)
        try:
            page = int(payload.get("page", 1))
            x, y = float(payload.get("x")), float(payload.get("y"))
        except (TypeError, ValueError):
            raise IdentityError("주석 위치를 확인해 주세요.", 400, "INVALID_REQUEST")
        if not 1 <= page <= WORKSHEET_ANNOTATION_MAX_PAGE or not (0 <= x <= 1 and 0 <= y <= 1):
            raise IdentityError("주석 위치를 확인해 주세요.", 400, "INVALID_REQUEST")
        try:
            width = None if payload.get("width") in (None, "") else float(payload.get("width"))
            height = None if payload.get("height") in (None, "") else float(payload.get("height"))
        except (TypeError, ValueError):
            raise IdentityError("주석 크기를 확인해 주세요.", 400, "INVALID_REQUEST")
        if width is not None and not 0 < width <= 1:
            raise IdentityError("주석 크기를 확인해 주세요.", 400, "INVALID_REQUEST")
        if height is not None and not 0 < height <= 1:
            raise IdentityError("주석 크기를 확인해 주세요.", 400, "INVALID_REQUEST")
        annotation_id = str(payload.get("id") or "").strip()
        now = datetime.now(timezone.utc)
        data = {"attachment_id": attachment_id, "problem_id": problem["id"], "page": page,
                "x": x, "y": y, "width": width, "height": height, "kind": kind, "body": body,
                "visibility": visibility, "author_id": actor.get("id"),
                "author_role": actor.get("role"), "updated_at": now}
        if annotation_id:
            snap = self.db.collection("worksheetAnnotations").document(annotation_id).get()
            if not snap.exists:
                raise IdentityError("주석을 찾을 수 없습니다.", 404, "NOT_FOUND")
            existing = snap.to_dict() or {}
            if existing.get("author_id") != actor.get("id") and actor.get("role") != "teacher":
                raise IdentityError("내 주석만 수정할 수 있습니다.", 403, "ACCESS_DENIED")
            if existing.get("attachment_id") != attachment_id:
                raise IdentityError("주석의 활동지를 바꿀 수 없습니다.", 400, "INVALID_REQUEST")
            self.db.collection("worksheetAnnotations").document(annotation_id).update(data)
        else:
            annotation_id = uuid.uuid4().hex
            data.update({"id": annotation_id, "created_at": now})
            self.db.collection("worksheetAnnotations").document(annotation_id).set(data)
        self._create_audit(actor.get("id"), "worksheet_annotation_save", "problem", problem["id"],
                           {"annotation_id": annotation_id, "kind": kind, "visibility": visibility})
        saved = self.db.collection("worksheetAnnotations").document(annotation_id).get().to_dict() or {}
        saved["id"] = annotation_id
        return {"annotation": self._annotation_row(saved, actor.get("id"))}

    def delete_worksheet_annotation(self, actor, payload):
        annotation_id = _text(payload.get("id"), "주석 ID", 128)
        snap = self.db.collection("worksheetAnnotations").document(annotation_id).get()
        if not snap.exists:
            raise IdentityError("주석을 찾을 수 없습니다.", 404, "NOT_FOUND")
        doc = snap.to_dict() or {}
        if doc.get("author_id") != actor.get("id") and actor.get("role") != "teacher":
            raise IdentityError("내 주석만 삭제할 수 있습니다.", 403, "ACCESS_DENIED")
        if actor.get("role") == "teacher" and doc.get("author_id") != actor.get("id"):
            self._worksheet_context(actor, doc.get("attachment_id"), payload.get("assignment_id"))
        self.db.collection("worksheetAnnotations").document(annotation_id).delete()
        self._create_audit(actor.get("id"), "worksheet_annotation_delete", "problem",
                           doc.get("problem_id", ""), {"annotation_id": annotation_id})
        return {"id": annotation_id, "status": "deleted"}
