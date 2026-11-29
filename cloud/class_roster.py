"""Active class roster shared by class points and the seating chart (W4).

Moved unchanged from ClassPointStoreService._roster and
SeatingChartService._roster, which were identical. Callers authorize the
teacher for the class (roster access) before calling; this only reads
classMemberships and students. The roster helpers in wellbeing.py and
classroom_toolkit.py return a different shape and are deliberately separate.

The service guard mixins below were moved unchanged from methods that were
copied verbatim into several service classes: _audit (ai_tutoring,
class_focus_mode, class_showcase, interactive_materials, class_point_store,
seating_chart, wellbeing), the teacher/student guards of ai_tutoring,
class_focus_mode, class_showcase and interactive_materials, the class
guards of class_point_store and seating_chart, and the student/member guards
those two share with wellbeing. Each service keeps
its own differing variants (other defaults, other error codes) as overrides.
"""
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from .identity import IdentityError
from .learning_common import safe_id as _safe_id


def _now():
    return datetime.now(timezone.utc)


def active_roster(db, class_id):
    """Active members of active students: numbered first by number, then by name."""
    members = []
    for snap in db.collection("classMemberships").where("class_id", "==", class_id).stream():
        data = snap.to_dict() or {}
        if data.get("active") is not True:
            continue
        student_id = data.get("student_id")
        if not isinstance(student_id, str) or not student_id:
            continue
        student_snap = db.collection("students").document(student_id).get()
        student = student_snap.to_dict() if student_snap.exists else {}
        if (student or {}).get("active") is not True:
            continue
        members.append({"student_id": student_id, "name": student.get("name", "학생"),
                        "number": data.get("number", "")})

    def order(item):
        try:
            return (0, int(item["number"]), item["name"])
        except (TypeError, ValueError):
            return (1, 0, item["name"])

    members.sort(key=order)
    return members


class ServiceAuditMixin:
    """Audit-log writer shared by the services (needs self.db)."""

    def _audit(self, actor_id: str, action: str, target_type: str, target_id: str, details: Optional[Dict[str, Any]] = None):
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "details": details or {},
            "created_at": _now(),
        })


class TeacherStudentGuardMixin(ServiceAuditMixin):
    """TEACHER_REQUIRED / STUDENT_REQUIRED guards (needs self.db, self.identity)."""

    def _teacher_id(self, actor: Dict[str, Any]) -> str:
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        return str(actor["id"])

    def _teacher_uid(self, actor: Dict[str, Any]) -> str:
        tid = self._teacher_id(actor)
        profile = self.db.collection("teachers").document(tid).get()
        uid = (profile.to_dict() or {}).get("uid") if profile.exists else None
        return uid or tid

    def _require_teacher_class(self, actor: Dict[str, Any], class_id: str, action: str = "assign") -> str:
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


class ClassMemberGuardMixin(ServiceAuditMixin):
    """CLASS_ACCESS_DENIED student/member guards (needs self.db, self.identity)."""

    def _student_class(self, actor, class_id):
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        class_id = _safe_id(class_id, "학급")
        self.identity.authorize_student_class(actor["id"], class_id)
        return class_id

    def _member_ok(self, class_id, student_id, tx=None):
        ref = self.db.collection("classMemberships").document(f"{class_id}__{student_id}")
        snap = ref.get(transaction=tx) if tx is not None else ref.get()
        return snap.exists and (snap.to_dict() or {}).get("active") is True


class ClassRosterGuardMixin(ClassMemberGuardMixin):
    """CLASS_ACCESS_DENIED teacher/class guards on top of the member guards."""

    def _teacher_uid(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        profile = self.db.collection("teachers").document(actor["id"]).get()
        if not profile.exists:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return (profile.to_dict() or {}).get("uid") or actor["id"]

    def _teacher_class(self, actor, class_id, action="read"):
        class_id = _safe_id(class_id, "학급")
        uid = self._teacher_uid(actor)
        room = self.identity.authorize_teacher_class(uid, class_id, action=action, roster=True)
        return class_id, room or {}

    def _class_name(self, class_id):
        snap = self.db.collection("classes").document(class_id).get()
        return (snap.to_dict() or {}).get("name", "") if snap.exists else ""
