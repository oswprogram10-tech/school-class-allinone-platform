"""Teacher sign-up decisions, deactivation and reactivation by a school administrator.

Teacher sign-up requests live in the school registry (the separately deployed
admin API). A school administrator decides them here; this service verifies the
administrator for their school and forwards the decision through the
authenticated registry bridge with ``school_id`` and the administrator ID.

Deactivating a teacher blocks sign-in and ends the school membership. Classes,
students, assignments and other records are kept so that the school can hand a
class over or reactivate the teacher later.
"""
import re
import uuid
from datetime import datetime, timezone

from .admin_application_bridge import AdminApplicationBridge
from .identity import IdentityError
from .school_admin import require_school_admin
from . import core_store

REQUEST_STATUSES = ("pending", "approved", "rejected", "revoked", "completed")
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
TEACHER_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
REASON_LIMIT = 500
MAX_TEACHERS = 300
REQUEST_FIELDS = ("request_id", "name", "email", "status", "created_at", "request_expires_at",
                  "approval_expires_at", "decided_at", "public_reason", "revision")


def _now():
    return datetime.now(timezone.utc)


def _iso(value):
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    return value if isinstance(value, str) else None


def _exists(snapshot):
    return snapshot.to_dict() if getattr(snapshot, "exists", False) else None


class SchoolAdminTeacherService:
    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db
        settings = getattr(identity_service, "settings", None)
        url = getattr(settings, "admin_api_url", "") if settings is not None else ""
        self.bridge = AdminApplicationBridge(settings) if url else None

    # ----------------------------------------------------------------- helpers
    def _actor(self, actor):
        membership, _school = require_school_admin(self.identity, actor)
        return {"school_id": membership["school_id"], "school_admin_id": actor["id"]}

    def _require_bridge(self):
        if self.bridge is None:
            raise IdentityError("학교 가입 승인 서비스가 아직 연결되지 않았습니다.", 503,
                                "ENROLLMENT_UNAVAILABLE")
        return self.bridge

    def _audit(self, actor, action, target_type, target_id, details):
        core_store.audit_log_doc(self.db, uuid.uuid4().hex).set({
            "actor_id": actor["id"], "actor_role": "school_admin", "action": action,
            "target_type": target_type, "target_id": target_id,
            "details": details, "created_at": _now(),
        })

    @staticmethod
    def _request_view(row):
        return {key: row.get(key) for key in REQUEST_FIELDS}

    # ------------------------------------------------------- sign-up requests
    def list_requests(self, actor, status="pending"):
        identity = self._actor(actor)
        status = status if status in REQUEST_STATUSES else "pending"
        result = self._require_bridge().school_admin_post("/join-requests/list",
                                                          {**identity, "status": status})
        rows = result.get("requests") if isinstance(result.get("requests"), list) else []
        return {"status": status,
                "pending_count": int(result.get("pending_count") or 0),
                "requests": [self._request_view(row) for row in rows if isinstance(row, dict)]}

    def decide_request(self, actor, payload):
        identity = self._actor(actor)
        payload = payload if isinstance(payload, dict) else {}
        request_id = payload.get("request_id")
        if not isinstance(request_id, str) or not REQUEST_ID_RE.fullmatch(request_id):
            raise IdentityError("가입 신청을 찾을 수 없습니다.", 404, "APPLICATION_NOT_FOUND")
        decision = payload.get("decision")
        if decision not in ("approve", "reject", "revoke"):
            raise IdentityError("처리 방법을 확인해 주세요.", 400, "INVALID_REQUEST")
        revision = payload.get("expected_revision")
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
            raise IdentityError("신청 정보를 새로 불러온 뒤 다시 처리해 주세요.", 400, "INVALID_REQUEST")
        body = {**identity, "expected_revision": revision}
        if decision == "reject":
            reason = payload.get("public_reason")
            reason = reason.strip() if isinstance(reason, str) else ""
            if len(reason) > REASON_LIMIT:
                raise IdentityError(f"반려 사유는 {REASON_LIMIT}자까지 쓸 수 있습니다.", 400,
                                    "INVALID_REQUEST")
            body["public_reason"] = reason or None
        path = {"approve": "approve", "reject": "reject", "revoke": "revoke-approval"}[decision]
        result = self._require_bridge().school_admin_post(
            f"/join-requests/{request_id}/{path}", body)
        self._audit(actor, f"school_admin.join_request.{decision}", "join_request", request_id,
                    {"school_id": identity["school_id"], "status": result.get("status")})
        return {"request": self._request_view(result)}

    # ---------------------------------------------------------------- teachers
    def _school_teacher(self, school_id, payload):
        """Find a teacher of this school by ``teacher_id`` in the request body."""
        teacher_id = payload.get("teacher_id") if isinstance(payload, dict) else None
        if not isinstance(teacher_id, str) or not TEACHER_ID_RE.fullmatch(teacher_id):
            raise IdentityError("교사를 찾을 수 없습니다.", 404, "TEACHER_NOT_FOUND")
        membership_ref = self.db.collection("schoolMemberships").document(teacher_id)
        membership = _exists(membership_ref.get())
        if not membership or membership.get("school_id") != school_id:
            raise IdentityError("이 학교의 교사를 찾을 수 없습니다.", 404, "TEACHER_NOT_FOUND")
        teacher_ref = self.db.collection("teachers").document(teacher_id)
        teacher = _exists(teacher_ref.get())
        if not teacher:
            raise IdentityError("이 학교의 교사를 찾을 수 없습니다.", 404, "TEACHER_NOT_FOUND")
        uid = teacher.get("uid")
        if not isinstance(uid, str) or not uid:
            raise IdentityError("교사 계정 연결을 확인할 수 없습니다.", 409, "ACCOUNT_INACTIVE")
        return teacher_id, membership_ref, membership, teacher_ref, teacher, uid

    def _registry_membership(self, teacher_id, action, identity):
        """Suspend or restore the registry membership (``action``: suspend|reactivate)."""
        if self.bridge is not None:
            try:
                self.bridge.school_admin_post(f"/teachers/{teacher_id}/{action}", identity)
            except IdentityError as error:
                # A teacher linked before the registry existed has no registry
                # membership; there is nothing to change there.
                if error.status != 404:
                    raise
        elif getattr(getattr(self.identity, "settings", None), "mode", "") == "cloud":
            self._require_bridge()

    def list_teachers(self, actor):
        identity = self._actor(actor)
        school_id = identity["school_id"]
        query = self.db.collection("schoolMemberships").where("school_id", "==", school_id)
        rows = []
        for snapshot in query.stream():
            membership = snapshot.to_dict() or {}
            teacher_id = membership.get("teacher_id") or snapshot.id
            state = membership.get("state")
            if state not in ("active", "suspended") or not isinstance(teacher_id, str):
                continue
            teacher_snapshot = self.db.collection("teachers").document(teacher_id).get()
            teacher = teacher_snapshot.to_dict() if getattr(teacher_snapshot, "exists", False) else None
            if not teacher:
                continue
            active = state == "active" and teacher.get("active") is True
            rows.append({
                "teacher_id": teacher_id,
                "name": teacher.get("name") or "교사",
                "email": teacher.get("email") or "",
                "state": "active" if active else "inactive",
                "deactivated_at": _iso(teacher.get("deactivated_at")),
            })
            if len(rows) >= MAX_TEACHERS:
                break
        rows.sort(key=lambda row: (row["state"] != "active", row["name"]))
        return {"teachers": rows}

    def deactivate_teacher(self, actor, payload):
        identity = self._actor(actor)
        school_id = identity["school_id"]
        teacher_id, membership_ref, membership, teacher_ref, teacher, uid = \
            self._school_teacher(school_id, payload)

        # The registry is authoritative for school membership: suspend it first
        # so a failure here leaves the teacher untouched and the call retryable.
        self._registry_membership(teacher_id, "suspend", identity)

        now = _now()
        mapping_ref = self.db.collection("uidMappings").document(uid)

        @self.identity._transactional
        def write(tx):
            mapping_snapshot = mapping_ref.get(transaction=tx)
            mapping = mapping_snapshot.to_dict() if getattr(mapping_snapshot, "exists", False) else None
            if mapping and (mapping.get("role") != "teacher" or mapping.get("app_user_id") not in (None, teacher_id)):
                raise IdentityError("교사 계정 역할을 확인할 수 없습니다.", 409, "ACCOUNT_ROLE_CONFLICT")
            if mapping:
                tx.update(mapping_ref, {"active": False, "updated_at": now})
            tx.update(teacher_ref, {"active": False, "deactivated_at": now,
                                    "deactivated_by": "school_admin:" + actor["id"],
                                    "updated_at": now})
            tx.update(membership_ref, {"state": "suspended", "updated_at": now})

        try:
            write(self.db.transaction())
            self.identity.auth.update_user(uid, disabled=True, app=self.identity.app)
            self.identity.auth.revoke_refresh_tokens(uid, app=self.identity.app)
        except IdentityError:
            raise
        except Exception:
            raise IdentityError("교사 계정을 비활성화하지 못했습니다. 다시 시도해 주세요.", 503,
                                "IDENTITY_UNAVAILABLE") from None
        self._audit(actor, "school_admin.teacher.deactivate", "teacher", teacher_id,
                    {"school_id": school_id})
        return {"teacher_id": teacher_id, "state": "inactive"}

    def reactivate_teacher(self, actor, payload):
        """Let a teacher this school deactivated sign in again.

        Only a deactivation made by a school administrator is undone here. The
        registry membership is restored first and the Firebase account is
        enabled before the local records, so a failure at any step leaves the
        teacher unable to sign in and the call can be retried.
        """
        identity = self._actor(actor)
        school_id = identity["school_id"]
        teacher_id, membership_ref, membership, teacher_ref, teacher, uid = \
            self._school_teacher(school_id, payload)
        if membership.get("state") == "active" and teacher.get("active") is True:
            return {"teacher_id": teacher_id, "state": "active"}
        if (membership.get("state") != "suspended"
                or not str(teacher.get("deactivated_by") or "").startswith("school_admin:")):
            raise IdentityError("학교 관리자가 비활성화한 교사만 다시 활성화할 수 있습니다.", 409,
                                "TEACHER_NOT_REACTIVATABLE")

        self._registry_membership(teacher_id, "reactivate", identity)
        try:
            self.identity.auth.update_user(uid, disabled=False, app=self.identity.app)
        except Exception:
            raise IdentityError("교사 계정을 다시 활성화하지 못했습니다. 다시 시도해 주세요.", 503,
                                "IDENTITY_UNAVAILABLE") from None

        now = _now()
        mapping_ref = self.db.collection("uidMappings").document(uid)

        @self.identity._transactional
        def write(tx):
            mapping = _exists(mapping_ref.get(transaction=tx))
            if mapping and (mapping.get("role") != "teacher" or mapping.get("app_user_id") not in (None, teacher_id)):
                raise IdentityError("교사 계정 역할을 확인할 수 없습니다.", 409, "ACCOUNT_ROLE_CONFLICT")
            if mapping:
                tx.update(mapping_ref, {"active": True, "updated_at": now})
            tx.update(teacher_ref, {"active": True, "reactivated_at": now,
                                    "reactivated_by": "school_admin:" + actor["id"],
                                    "updated_at": now})
            tx.update(membership_ref, {"state": "active", "updated_at": now})

        try:
            write(self.db.transaction())
        except IdentityError:
            raise
        except Exception:
            raise IdentityError("교사 계정을 다시 활성화하지 못했습니다. 다시 시도해 주세요.", 503,
                                "IDENTITY_UNAVAILABLE") from None
        self._audit(actor, "school_admin.teacher.reactivate", "teacher", teacher_id,
                    {"school_id": school_id})
        return {"teacher_id": teacher_id, "state": "active"}
