"""Permission guards and the audit-log writer that several online services carried
as identical method copies, moved here unchanged as mixins. Services keep their own
differing variants as overrides. This module imports no service module.
"""
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from .identity import IdentityError
from .learning_common import safe_id as _safe_id
from . import core_store


def _now():
    return datetime.now(timezone.utc)


class ServiceAuditMixin:
    """Audit-log writer shared by the services (needs self.db)."""

    def _audit(self, actor_id: str, action: str, target_type: str, target_id: str, details: Optional[Dict[str, Any]] = None):
        core_store.audit_log_doc(self.db, uuid.uuid4().hex).set({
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
