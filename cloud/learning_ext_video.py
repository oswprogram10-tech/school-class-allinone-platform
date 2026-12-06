"""Video timestamp prompt operations (A11) for ``LearningExtensionsService``.

``LearningExtensionsService`` in ``cloud/learning_extensions.py`` inherits ``VideoActivitiesMixin``.
Rule: this module never imports ``cloud.learning_extensions`` (that module imports this one).
"""

import re
import uuid
from datetime import datetime, timezone
from urllib.parse import urlsplit

from .identity import IdentityError, _digest
from .learning_common import iso as _iso, text as _text
from .learning_common import created_at_sort_key as _created_at_sort_key
from . import core_store


VIDEO_ACTIVITY_MAX_PROMPTS = 20
VIDEO_ACTIVITY_MAX_TITLE = 120
VIDEO_ACTIVITY_MAX_PROMPT = 500
VIDEO_ACTIVITY_MAX_RESPONSE = 2000
VIDEO_ACTIVITY_MAX_SECONDS = 24 * 60 * 60
VIDEO_PROMPT_PREFIX = "vp_"
VIDEO_NOTICE = ("시청 시간은 이해도로 판정하지 않습니다. 학생이 직접 입력한 답변과 "
                "스스로 적은 영상 위치만 기록합니다.")


class VideoActivitiesMixin:
    """Video activities and responses; authorization helpers and audit remain service-owned."""

    # ------------------------------------------------------------------
    # A11 Video timestamp prompts and per-student responses
    # ------------------------------------------------------------------
    @staticmethod
    def _video_link(value):
        if not isinstance(value, str) or len(value) > 2000 or any(ch in value for ch in " \t\r\n"):
            raise IdentityError("영상 주소를 확인해 주세요.", 400, "INVALID_VIDEO_URL")
        value = value.strip()
        parts = urlsplit(value)
        if (parts.scheme.lower() != "https" or not parts.hostname
                or parts.username is not None or parts.password is not None):
            raise IdentityError("HTTPS 영상 주소만 사용할 수 있습니다.", 400, "INVALID_VIDEO_URL")
        return value

    @staticmethod
    def _video_seconds(value, label, required=False):
        if value in (None, "") and not required:
            return None
        if isinstance(value, bool):
            raise IdentityError(f"{label}을 0~86400초 사이로 입력해 주세요.", 400, "INVALID_VIDEO_PROMPT")
        try:
            seconds = int(value)
        except (TypeError, ValueError):
            raise IdentityError(f"{label}을 0~86400초 사이로 입력해 주세요.", 400, "INVALID_VIDEO_PROMPT")
        if not 0 <= seconds <= VIDEO_ACTIVITY_MAX_SECONDS:
            raise IdentityError(f"{label}을 0~86400초 사이로 입력해 주세요.", 400, "INVALID_VIDEO_PROMPT")
        return seconds

    def _normalize_video_prompts(self, raw):
        if not isinstance(raw, list) or not 1 <= len(raw) <= VIDEO_ACTIVITY_MAX_PROMPTS:
            raise IdentityError("영상 질문을 1~20개 입력해 주세요.", 400, "INVALID_VIDEO_PROMPT")
        prompts, seen = [], set()
        for index, item in enumerate(raw, 1):
            if not isinstance(item, dict):
                raise IdentityError(f"{index}번째 질문 형식을 확인해 주세요.", 400, "INVALID_VIDEO_PROMPT")
            prompt = _text(item.get("prompt"), f"{index}번째 질문", VIDEO_ACTIVITY_MAX_PROMPT)
            position = self._video_seconds(item.get("position_seconds"), f"{index}번째 질문 위치", True)
            prompt_id = item.get("id")
            if prompt_id is not None:
                if (not isinstance(prompt_id, str) or not re.fullmatch(r"vp_[0-9a-f]{32}", prompt_id)
                        or prompt_id in seen):
                    raise IdentityError(f"{index}번째 질문 ID를 확인해 주세요.", 400, "INVALID_VIDEO_PROMPT")
            else:
                prompt_id = VIDEO_PROMPT_PREFIX + uuid.uuid4().hex
            seen.add(prompt_id)
            prompts.append({"id": prompt_id, "position_seconds": position, "prompt": prompt})
        prompts.sort(key=lambda item: item["position_seconds"])
        return prompts

    @staticmethod
    def _video_prompts(doc):
        raw = doc.get("prompts") if isinstance(doc.get("prompts"), list) else []
        return [{"id": item.get("id"), "position_seconds": item.get("position_seconds"),
                 "prompt": item.get("prompt")} for item in raw if isinstance(item, dict)]

    def _video_class_role(self, actor, class_id):
        if actor.get("role") == "teacher":
            self.identity.authorize_teacher_class(self._teacher_uid(actor), class_id, action="read")
            return "teacher"
        student_id = self._student(actor)
        found = None
        for snap in core_store.class_membership_collection(self.db).where("student_id", "==", student_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("class_id") == class_id and doc.get("active") is True:
                found = doc
                break
        if not found:
            raise IdentityError("이 학급의 활동을 열람할 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        room = core_store.class_doc(self.db, class_id).get()
        room_doc = room.to_dict() if room.exists else {}
        if room_doc.get("active") is not True or room_doc.get("status") == "archived":
            raise IdentityError("이 학급의 활동을 열람할 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        return "student"

    def _video_activity(self, activity_id):
        activity_id = _text(activity_id, "영상 활동 ID", 128)
        snap = self.db.collection("videoActivities").document(activity_id).get()
        if not snap.exists:
            raise IdentityError("영상 활동을 찾을 수 없습니다.", 404, "VIDEO_ACTIVITY_NOT_FOUND")
        doc = snap.to_dict() or {}
        doc["id"] = snap.id
        return doc

    def _video_summary(self, doc, role, response_count=None, answered=None):
        prompts = self._video_prompts(doc)
        item = {"id": doc["id"], "class_id": doc.get("class_id"), "title": doc.get("title", ""),
                "created_at": _iso(doc.get("created_at")), "updated_at": _iso(doc.get("updated_at")),
                "prompt_version": doc.get("prompt_version", 1), "prompt_count": len(prompts)}
        if role == "teacher":
            item["video_url"] = doc.get("video_url")
        if response_count is not None:
            item["response_count"] = response_count
        if answered is not None:
            item["answered_prompts"] = answered
        return item

    def _video_responses(self, activity_id, student_id=None):
        responses = []
        for snap in self.db.collection("videoResponses").where("activity_id", "==", activity_id).stream():
            doc = snap.to_dict() or {}
            if student_id and doc.get("student_id") != student_id:
                continue
            student = self.db.collection("students").document(doc.get("student_id", "")).get()
            student_doc = student.to_dict() if student.exists else {}
            doc["student_name"] = student_doc.get("name", "")
            doc["submitted_at"] = _iso(doc.get("submitted_at"))
            doc["updated_at"] = _iso(doc.get("updated_at"))
            responses.append(doc)
        responses.sort(key=lambda item: (item.get("position_seconds", 0), item.get("student_name", ""),
                                        str(item.get("submitted_at", ""))))
        return responses

    def save_video_activity(self, actor, payload):
        teacher_id = self._teacher(actor)
        title = _text(payload.get("title"), "활동 제목", VIDEO_ACTIVITY_MAX_TITLE)
        class_id = _text(payload.get("class_id"), "학급 ID", 128)
        video_url = self._video_link(payload.get("video_url"))
        if payload.get("rights_confirmed") is not True:
            raise IdentityError("영상 사용 권한을 확인해 주세요.", 400, "VIDEO_RIGHTS_REQUIRED")
        prompts = self._normalize_video_prompts(payload.get("prompts"))
        self.identity.authorize_teacher_class(self._teacher_uid(actor), class_id, action="assign")
        activity_id = str(payload.get("id") or "").strip()
        now = datetime.now(timezone.utc)
        if activity_id:
            doc = self._video_activity(activity_id)
            if doc.get("owner_id") != teacher_id:
                raise IdentityError("내가 만든 영상 활동만 편집할 수 있습니다.", 403, "VIDEO_ACTIVITY_DENIED")
            if doc.get("class_id") != class_id:
                raise IdentityError("활동의 학급은 바꿀 수 없습니다.", 400, "INVALID_REQUEST")
            version = int(doc.get("prompt_version", 1)) + 1
            self.db.collection("videoActivities").document(activity_id).update({
                "title": title, "video_url": video_url, "rights_confirmed": True,
                "prompts": prompts, "prompt_version": version, "updated_at": now})
            self._create_audit(teacher_id, "video_activity_update", "video_activity", activity_id,
                               {"prompt_version": version, "prompt_count": len(prompts)})
        else:
            activity_id = uuid.uuid4().hex
            version = 1
            self.db.collection("videoActivities").document(activity_id).set({
                "id": activity_id, "owner_id": teacher_id, "class_id": class_id, "title": title,
                "video_url": video_url, "rights_confirmed": True, "prompts": prompts,
                "prompt_version": version, "created_at": now, "updated_at": now})
            self._create_audit(teacher_id, "video_activity_create", "video_activity", activity_id,
                               {"prompt_count": len(prompts), "class_id": class_id})
        doc = self._video_activity(activity_id)
        return {"activity": self._video_summary(doc, "teacher"), "prompts": prompts,
                "notice": VIDEO_NOTICE}

    def list_video_activities(self, actor):
        if actor.get("role") == "teacher":
            teacher_id = self._teacher(actor)
            activities = []
            # Single-field filter only: a composite owner_id+created_at index is not
            # deployed, so sort newest-first in Python. Missing or odd created_at last.
            rows = []
            for snap in self.db.collection("videoActivities").where("owner_id", "==", teacher_id).stream():
                doc = snap.to_dict() or {}
                doc["id"] = snap.id
                rows.append(doc)
            rows.sort(key=_created_at_sort_key, reverse=True)
            for doc in rows[:50]:
                count = sum(1 for _ in self.db.collection("videoResponses")
                            .where("activity_id", "==", doc["id"]).stream())
                activities.append(self._video_summary(doc, "teacher", response_count=count))
            return {"role": "teacher", "activities": activities}
        student_id = self._student(actor)
        class_ids = []
        for snap in core_store.class_membership_collection(self.db).where("student_id", "==", student_id).stream():
            doc = snap.to_dict() or {}
            if doc.get("active") is True and doc.get("class_id"):
                room = core_store.class_doc(self.db, doc["class_id"]).get()
                room_doc = room.to_dict() if room.exists else {}
                if room_doc.get("active") is True and room_doc.get("status") == "active":
                    class_ids.append(doc["class_id"])
        activities = []
        for snap in self.db.collection("videoActivities").stream():
            doc = snap.to_dict() or {}
            if doc.get("class_id") not in class_ids:
                continue
            doc["id"] = snap.id
            answered = len({item.get("prompt_id") for item in self._video_responses(snap.id, student_id)
                            if item.get("prompt_version") == doc.get("prompt_version")})
            activities.append(self._video_summary(doc, "student", answered=answered))
        activities.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
        return {"role": "student", "activities": activities[:50]}

    def get_video_activity_detail(self, actor, activity_id):
        doc = self._video_activity(activity_id)
        role = self._video_class_role(actor, doc.get("class_id"))
        if role == "teacher":
            return {"role": "teacher", "activity": self._video_summary(doc, "teacher"),
                    "prompts": self._video_prompts(doc), "responses": self._video_responses(doc["id"]),
                    "notice": VIDEO_NOTICE}
        student_id = self._student(actor)
        student_activity = self._video_summary(doc, "student")
        # The class needs the teacher-supplied link to open the video; the list
        # endpoint still omits it so browsing does not leak it.
        student_activity["video_url"] = doc.get("video_url")
        return {"role": "student", "activity": student_activity,
                "prompts": self._video_prompts(doc),
                "responses": self._video_responses(doc["id"], student_id),
                "notice": ("영상은 새 창에서 열립니다. 질문 위치로 이동한 뒤 직접 답을 적어 주세요. "
                           "영상 시청 시간은 이해도 평가에 사용하지 않습니다.")}

    def save_video_response(self, actor, payload):
        student_id = self._student(actor)
        activity_id = _text(payload.get("activity_id"), "영상 활동 ID", 128)
        prompt_id = _text(payload.get("prompt_id"), "질문 ID", 64)
        response = _text(payload.get("response"), "답변", VIDEO_ACTIVITY_MAX_RESPONSE)
        try:
            prompt_version = int(payload.get("prompt_version"))
        except (TypeError, ValueError):
            raise IdentityError("질문 버전을 확인해 주세요.", 400, "INVALID_VIDEO_PROMPT")
        video_position = self._video_seconds(payload.get("video_position_seconds"), "영상 위치")
        doc = self._video_activity(activity_id)
        if self._video_class_role(actor, doc.get("class_id")) != "student":
            raise IdentityError("학생만 답변을 저장할 수 있습니다.", 403, "CLASS_ACCESS_DENIED")
        if prompt_version != doc.get("prompt_version", 1):
            raise IdentityError("질문이 수정되었습니다. 새 질문을 확인한 뒤 다시 답해 주세요.", 409,
                                "VIDEO_PROMPT_CHANGED")
        prompt = next((item for item in self._video_prompts(doc) if item["id"] == prompt_id), None)
        if not prompt:
            raise IdentityError("영상 질문을 찾을 수 없습니다.", 404, "VIDEO_PROMPT_NOT_FOUND")
        response_id = "vr_" + _digest(f"{activity_id}|{prompt_id}|{student_id}|{prompt_version}")[:40]
        now = datetime.now(timezone.utc)
        self.db.collection("videoResponses").document(response_id).set({
            "id": response_id, "activity_id": activity_id, "prompt_id": prompt_id,
            "student_id": student_id, "prompt_version": prompt_version,
            "position_seconds": prompt["position_seconds"], "prompt_text": prompt["prompt"],
            "response": response, "video_position_seconds": video_position,
            "submitted_at": now, "updated_at": now})
        self._create_audit(student_id, "video_response_save", "video_activity", activity_id,
                           {"prompt_id": prompt_id, "prompt_version": prompt_version})
        return {"response": {"id": response_id, "activity_id": activity_id, "prompt_id": prompt_id,
                             "student_id": student_id, "prompt_version": prompt_version,
                             "position_seconds": prompt["position_seconds"], "prompt_text": prompt["prompt"],
                             "response": response, "video_position_seconds": video_position,
                             "submitted_at": _iso(now), "updated_at": _iso(now)},
                "notice": "답변을 저장했습니다. 시청 시간은 이해도 판정에 사용하지 않습니다."}
