"""In-App Classroom Focus Mode Service (B19).

Provides teacher-guided classroom focus sessions strictly within the ThinkGrow app,
without coercive browser locking or surveillance (E05, C06).

Design Principles & Invariants:
1. In-App Scoping Only: Never locks the student's browser, other apps, or operating
   system. Never captures screens, keystrokes, webcam, microphone, or external tabs.
2. Clear Return Path: Students are never locked out of navigation, account settings,
   or help request queues (A09).
3. State Reconnect & Persistence: If a student refreshes or reconnects, the active
   focus session and guidance are immediately restored with a 1-click return shortcut.
4. Class-Scoped Authorization: Focus state is strictly isolated per class. Non-class
   students receive 403 CLASS_ACCESS_DENIED.
5. Teacher-Governed Session: Teacher can start, update, and end the session at any time.
"""
from datetime import datetime, timedelta, timezone
import copy
import uuid
from typing import Any, Dict, Optional

from .identity import IdentityError
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text

FOCUS_SESSIONS = "classFocusSessions"

VALID_ACTIVITY_TYPES = {"assignment", "quest", "inquiry", "game", "lesson", "custom"}
MAX_TITLE_LENGTH = 120
MAX_NOTE_LENGTH = 500
MIN_DURATION_MINUTES = 5
MAX_DURATION_MINUTES = 180


def _now():
    return datetime.now(timezone.utc)


class ClassFocusModeService:
    """Service managing non-intrusive, in-app classroom focus sessions."""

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

    def _require_teacher_class(self, actor: Dict[str, Any], class_id: str, action: str = "publish") -> str:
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

    def _audit(self, actor_id: str, action: str, target_type: str, target_id: str, details: Optional[Dict[str, Any]] = None):
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "details": details or {},
            "created_at": _now(),
        })

    def _class_assignment(self, class_id: str, assignment_id: str):
        assignment_id = _safe_id(assignment_id, "과제 ID")
        snap = self.db.collection("assignments").document(assignment_id).get()
        assignment = snap.to_dict() if snap.exists else None
        if (not assignment or assignment.get("class_id") != class_id
                or assignment.get("status") != "published"
                or assignment.get("student_id")):
            raise IdentityError("해당 학급 전체에 배정된 과제를 선택해 주세요.", 403, "FOCUS_ASSIGNMENT_DENIED")
        return assignment

    # -- Focus Session Operations ---------------------------------------------

    def start_session(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="publish")

        raw_type = payload.get("activity_type") or "custom"
        if raw_type not in VALID_ACTIVITY_TYPES:
            raise IdentityError("올바른 활동 유형을 선택해 주세요.", 400, "INVALID_ACTIVITY_TYPE")

        activity_id = _safe_id(payload["activity_id"], "활동 ID") if payload.get("activity_id") else ""
        if raw_type == "assignment":
            assignment = self._class_assignment(class_id, activity_id)
            self.identity.authorize_teacher_class(self._teacher_uid(actor), class_id, action="publish",
                                                  subject=(assignment.get("snapshot") or {}).get("subject"))
            activity_title = _text((assignment.get("snapshot") or {}).get("title") or "배정된 과제", "활동 제목", MAX_TITLE_LENGTH)
        else:
            activity_title = _text(payload.get("activity_title"), "활동 제목", MAX_TITLE_LENGTH)
        instruction_note = _text(payload.get("instruction_note") or "", "수업 안내", MAX_NOTE_LENGTH, required=False)
        allow_help = bool(payload.get("allow_help_requests", True))

        duration_mins = payload.get("duration_minutes")
        now = _now()
        ends_at = None
        if duration_mins is not None:
            try:
                dm = int(duration_mins)
                dm = max(MIN_DURATION_MINUTES, min(MAX_DURATION_MINUTES, dm))
                ends_at = now + timedelta(minutes=dm)
            except (TypeError, ValueError):
                pass

        ref = self.db.collection(FOCUS_SESSIONS).document(class_id)
        snap = ref.get()
        existing = snap.to_dict() or {} if snap.exists else {}
        revision = existing.get("revision", 0) + 1

        doc = {
            "id": class_id,
            "class_id": class_id,
            "teacher_id": teacher_id,
            "active": True,
            "activity_type": raw_type,
            "activity_id": activity_id,
            "activity_title": activity_title,
            "instruction_note": instruction_note,
            "allow_help_requests": allow_help,
            "duration_minutes": duration_mins,
            "started_at": now,
            "ends_at": ends_at,
            "ended_at": None,
            "revision": revision,
            "updated_at": now,
        }
        ref.set(doc)
        self._audit(teacher_id, "focus_session_start", "class_focus_session", class_id, {
            "activity_type": raw_type, "activity_title": activity_title, "revision": revision
        })

        return {
            "class_id": class_id,
            "active": True,
            "activity_title": activity_title,
            "started_at": _iso(now),
            "ends_at": _iso(ends_at),
            "revision": revision,
        }

    def end_session(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher_id(actor)
        class_id = self._require_teacher_class(actor, payload.get("class_id"), action="publish")

        ref = self.db.collection(FOCUS_SESSIONS).document(class_id)
        snap = ref.get()
        if not snap.exists:
            return {"class_id": class_id, "active": False, "status": "ended"}

        existing = snap.to_dict() or {}
        now = _now()
        revision = existing.get("revision", 0) + 1

        ref.update({
            "active": False,
            "ended_at": now,
            "revision": revision,
            "updated_at": now,
        })
        self._audit(teacher_id, "focus_session_end", "class_focus_session", class_id, {"revision": revision})

        return {"class_id": class_id, "active": False, "status": "ended", "revision": revision}

    def get_session_state(self, actor: Dict[str, Any], class_id: str) -> Dict[str, Any]:
        class_id = _safe_id(class_id, "학급 ID")
        role = actor.get("role")

        if role == "teacher":
            self._require_teacher_class(actor, class_id, action="read")
        elif role == "student":
            self._require_student_class(actor, class_id)
        else:
            raise IdentityError("권한이 없습니다.", 403, "ACCESS_DENIED")

        snap = self.db.collection(FOCUS_SESSIONS).document(class_id).get()
        if not snap.exists:
            return {"class_id": class_id, "active": False}

        doc = snap.to_dict() or {}
        now = _now()
        is_active = bool(doc.get("active"))
        ends_at = doc.get("ends_at")

        # Automatically inactive if expired
        if is_active and ends_at is not None:
            if isinstance(ends_at, datetime) and ends_at <= now:
                is_active = False

        if not is_active:
            return {"class_id": class_id, "active": False, "revision": doc.get("revision", 0)}

        activity_id = doc.get("activity_id", "")
        if doc.get("activity_type") == "assignment" and activity_id:
            try:
                self._class_assignment(class_id, activity_id)
            except IdentityError:
                activity_id = ""

        return {
            "class_id": class_id,
            "active": True,
            "activity_type": doc.get("activity_type", "custom"),
            "activity_id": activity_id,
            "activity_title": doc.get("activity_title", ""),
            "instruction_note": doc.get("instruction_note", ""),
            "allow_help_requests": doc.get("allow_help_requests", True),
            "started_at": _iso(doc.get("started_at")),
            "ends_at": _iso(doc.get("ends_at")),
            "revision": doc.get("revision", 0),
        }
