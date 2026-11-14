"""Public school-code signup with administrator approval and recoverable completion.

This service is used only by the online Firebase identity path. Local SQLite signup
continues to use its existing implementation.
"""
import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from .identity import IdentityError, _digest, _email_key, _password_hash
from .admin_application_bridge import AdminApplicationBridge


JOIN_REQUESTS = "teacherJoinRequests"
EMAIL_INDEX = "teacherJoinRequestEmailIndex"
INVITES = "schoolInvites"
SCHOOLS = "schools"
SIGNUP_JOBS = "schoolSignupRequests"
TEACHER_EMAILS = "teacherEmails"
TEACHERS = "teachers"
UID_MAPPINGS = "uidMappings"
TEACHER_RECOVERY = "teacherRecovery"
SCHOOL_MEMBERSHIPS = "schoolMemberships"
RATE_LIMITS = "publicSignupRateLimits"
ACTIVE_REQUEST_STATES = {"pending", "approved", "completing"}
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
INVITE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _now():
    return datetime.now(timezone.utc)


def _iso(value):
    return value.astimezone(timezone.utc).isoformat()


def _parse_time(value):
    try:
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, str) and value.strip():
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        else:
            return None
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def _school_projection(school_id, school_name, local_school):
    """Build the teacher runtime's school read model from the admin registry."""
    if local_school and local_school.get("school_id") not in (None, school_id):
        raise IdentityError("학교 자료가 기존 자료와 충돌합니다.", 409, "ENROLLMENT_DATA_CONFLICT")
    # The admin registry owns school names. A teacher signup must refresh a stale
    # local projection after an administrator renames the school.
    return {"school_id": school_id, "name": school_name, "status": "active"}


SCHOOL_APPLICATION_FIELDS = {
    "school_name": (120, "학교 이름을 확인해 주세요."),
    "region": (80, "지역을 확인해 주세요."),
    "applicant_name": (50, "신청자 이름을 확인해 주세요."),
    "applicant_email": (254, "이메일 주소를 확인해 주세요."),
}
INSTITUTION_CODE_RE = re.compile(r"[0-9A-Za-z-]{1,40}")


class SchoolEnrollmentService:
    """Implements teacher application, status, withdrawal and approved signup."""

    def __init__(self, identity):
        self.identity = identity
        self.db = identity.db
        self.auth = identity.auth
        self.app = identity.app
        self.admin = (AdminApplicationBridge(identity.settings)
                      if identity.settings.admin_api_url else None)

    def _run(self, callback):
        @self.identity._transactional
        def run(transaction):
            return callback(transaction)

        try:
            return run(self.db.transaction())
        except IdentityError:
            raise
        except Exception:
            raise IdentityError("가입 정보를 안전하게 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.",
                                503, "IDENTITY_UNAVAILABLE") from None

    def _require_registry_bridge(self):
        if self.identity.settings.mode == "cloud" and self.admin is None:
            raise IdentityError("학교 가입 승인 서비스가 아직 연결되지 않았습니다.", 503,
                                "ENROLLMENT_UNAVAILABLE")

    @staticmethod
    def _invite_parts(raw_code):
        if not isinstance(raw_code, str) or len(raw_code) > 200:
            return None
        parts = raw_code.strip().split(".")
        if (len(parts) != 3 or parts[0] != "SGI1"
                or not INVITE_ID_RE.fullmatch(parts[1])
                or not re.fullmatch(r"[A-Za-z0-9_-]{32,64}", parts[2])):
            return None
        return parts[1], hashlib.sha256(raw_code.strip().encode("utf-8")).hexdigest()

    @staticmethod
    def _active_invite(invite, token_hash, now):
        expiry = _parse_time(invite.get("expires_at"))
        return (hmac.compare_digest(str(invite.get("token_hash", "")), token_hash)
                and invite.get("hash_version") == "sha256-v1"
                and invite.get("status") == "active" and expiry is not None and expiry > now)

    def _rate_limit(self, action, remote_addr, limit, window_seconds, subject=""):
        # The database key is a digest: raw IP addresses, e-mails and invite codes are
        # never persisted. The TTL timestamp lets the operator configure Firestore TTL.
        actor_hash = _digest(str(remote_addr or "unknown"))
        key = _digest(action + "\0" + actor_hash + "\0" + str(subject))
        ref = self.db.collection(RATE_LIMITS).document("rl_" + key)
        now = _now()

        def reserve(transaction):
            snap = ref.get(transaction=transaction)
            row = snap.to_dict() if snap.exists else {}
            started = _parse_time(row.get("window_started_at"))
            count = int(row.get("count", 0)) if started and now - started < timedelta(seconds=window_seconds) else 0
            if count >= limit:
                raise IdentityError("요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.", 429, "RATE_LIMITED")
            started = started if count else now
            transaction.set(ref, {
                "schema_version": 1,
                "action": action,
                "actor_hash": actor_hash,
                "subject_hash": _digest(str(subject)) if subject else None,
                "count": count + 1,
                "window_started_at": _iso(started),
                "delete_after": started + timedelta(seconds=window_seconds * 2),
                "updated_at": _iso(now),
            })

        self._run(reserve)

    @staticmethod
    def _request_id(value):
        if not isinstance(value, str) or not REQUEST_ID_RE.fullmatch(value):
            raise IdentityError("신청 번호와 확인 키를 확인해 주세요.", 400, "INVALID_APPLICATION")
        return value

    @staticmethod
    def _verify_key(request, applicant_key):
        stored = request.get("applicant_key_hash")
        if (not isinstance(applicant_key, str) or not 32 <= len(applicant_key) <= 128
                or not isinstance(stored, str)
                or not hmac.compare_digest(stored, _digest(applicant_key))):
            raise IdentityError("신청 번호 또는 확인 키가 일치하지 않습니다.", 404, "APPLICATION_NOT_FOUND")

    def preview_school(self, payload, remote_addr=""):
        self._require_registry_bridge()
        if set(payload) != {"invite_code"}:
            raise IdentityError("요청 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        self._rate_limit("preview", remote_addr, 20, 60)
        if self.admin:
            try:
                preview = self.admin.preview(payload.get("invite_code"))
            except IdentityError as error:
                if error.status in {400, 404, 409}:
                    return {"school_name": "", "region": "", "can_signup": False}
                raise
            return {"school_name": preview.get("school_name", ""),
                    "region": preview.get("region", ""), "can_signup": True}
        parts = self._invite_parts(payload.get("invite_code"))
        if not parts:
            return {"school_name": "", "region": "", "can_signup": False}
        invite_id, token_hash = parts
        invite_snap = self.db.collection(INVITES).document(invite_id).get()
        invite = invite_snap.to_dict() if invite_snap.exists else None
        if not invite or not self._active_invite(invite, token_hash, _now()):
            return {"school_name": "", "region": "", "can_signup": False}
        school_snap = self.db.collection(SCHOOLS).document(invite.get("school_id", "_")).get()
        school = school_snap.to_dict() if school_snap.exists else None
        available = (school is not None and school.get("status") == "active"
                     and int(invite.get("successful_uses", 0)) + int(invite.get("reserved_uses", 0))
                     < int(invite.get("max_uses", 0)))
        return {"school_name": school.get("name", "") if school else "",
                "region": school.get("region", "") if school else "", "can_signup": bool(available)}

    def submit_school_application(self, payload, remote_addr=""):
        """Forward a school's request to use the service to the operator registry.

        The applicant becomes the school administrator once an operator approves
        the request. Nothing is stored here except digest-keyed rate-limit counters.
        """
        if self.admin is None:
            raise IdentityError("지금은 학교 이용 신청을 받을 수 없습니다. 운영자에게 문의해 주세요.", 503,
                                "ENROLLMENT_UNAVAILABLE")
        if "password" in payload:
            raise IdentityError("신청 단계에서는 비밀번호를 입력하지 않습니다.", 400, "PASSWORD_NOT_ALLOWED")
        required = set(SCHOOL_APPLICATION_FIELDS)
        if not required <= set(payload) <= required | {"institution_code"}:
            raise IdentityError("요청 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        clean = {}
        for key, (limit, message) in SCHOOL_APPLICATION_FIELDS.items():
            value = payload.get(key)
            if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
                raise IdentityError(message, 400, "INVALID_REQUEST")
            clean[key] = value.strip()
        clean["applicant_email"] = clean["applicant_email"].casefold()
        if not EMAIL_RE.fullmatch(clean["applicant_email"]):
            raise IdentityError("이메일 주소를 확인해 주세요.", 400, "INVALID_REQUEST")
        code = payload.get("institution_code")
        if code not in (None, ""):
            if not isinstance(code, str) or not INSTITUTION_CODE_RE.fullmatch(code.strip()):
                raise IdentityError("학교 기관 코드는 영문·숫자로 40자 이내입니다.", 400, "INVALID_REQUEST")
            clean["institution_code"] = code.strip()
        self._rate_limit("school-application-ip", remote_addr, 5, 3600)
        self._rate_limit("school-application-email", "", 3, 86400, _email_key(clean["applicant_email"]))
        self.admin.submit_school_application(clean)
        return {"status": "pending"}

    def submit_request(self, payload, remote_addr=""):
        self._require_registry_bridge()
        if "password" in payload:
            raise IdentityError("승인 요청 단계에서는 비밀번호를 입력하지 않습니다.", 400, "PASSWORD_NOT_ALLOWED")
        if set(payload) != {"invite_code", "name", "email"}:
            raise IdentityError("요청 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        name = payload.get("name")
        email = payload.get("email")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 50:
            raise IdentityError("이름을 확인해 주세요.", 400, "INVALID_REQUEST")
        if not isinstance(email, str) or len(email.strip()) > 254:
            raise IdentityError("이메일 주소를 확인해 주세요.", 400, "INVALID_REQUEST")
        email = email.strip().casefold()
        if not EMAIL_RE.fullmatch(email):
            raise IdentityError("이메일 주소를 확인해 주세요.", 400, "INVALID_REQUEST")
        code = payload.get("invite_code")
        parts = self._invite_parts(code)
        if not parts:
            raise IdentityError("학교 초대 코드를 확인해 주세요.", 403, "INVITE_UNAVAILABLE")
        invite_id, token_hash = parts
        email_hash = _email_key(email)
        self._rate_limit("application-ip", remote_addr, 6, 3600)
        self._rate_limit("application-email", "", 3, 3600, email_hash)
        if self.admin:
            result = self.admin.submit({"invite_code": code, "name": name.strip(), "email": email})
            return {"request_id": result["request_id"], "applicant_key": result["applicant_key"],
                    "status": result.get("status", "pending"),
                    "expires_at": result.get("request_expires_at", result.get("expires_at"))}
        request_id = uuid.uuid4().hex
        applicant_key = secrets.token_urlsafe(32)
        now = _now()
        expires = now + timedelta(days=7)
        req_ref = self.db.collection(JOIN_REQUESTS).document(request_id)
        school_ref = None
        invite_ref = self.db.collection(INVITES).document(invite_id)
        email_ref = self.db.collection(EMAIL_INDEX).document(email_hash)
        teacher_email_ref = self.db.collection(TEACHER_EMAILS).document(email_hash)

        def create_request(transaction):
            invite_snap = invite_ref.get(transaction=transaction)
            invite = invite_snap.to_dict() if invite_snap.exists else None
            if not invite or not self._active_invite(invite, token_hash, now):
                raise IdentityError("학교 초대 코드가 만료되었거나 사용할 수 없습니다.", 403, "INVITE_UNAVAILABLE")
            school_id = invite.get("school_id")
            if not isinstance(school_id, str) or not school_id:
                raise IdentityError("학교 가입 정보를 확인할 수 없습니다.", 503, "ENROLLMENT_UNAVAILABLE")
            school_ref_local = self.db.collection(SCHOOLS).document(school_id)
            school_snap = school_ref_local.get(transaction=transaction)
            school = school_snap.to_dict() if school_snap.exists else None
            index_snap = email_ref.get(transaction=transaction)
            teacher_snap = teacher_email_ref.get(transaction=transaction)
            old_request_ref = None
            old_request = None
            old_invite_ref = None
            old_invite = None
            index = index_snap.to_dict() if index_snap.exists else None
            if index and isinstance(index.get("active_request_id"), str):
                old_request_ref = self.db.collection(JOIN_REQUESTS).document(index["active_request_id"])
                old_snap = old_request_ref.get(transaction=transaction)
                old_request = old_snap.to_dict() if old_snap.exists else None
                if old_request and old_request.get("status") == "approved" and old_request.get("capacity_reserved"):
                    old_invite_ref = self.db.collection(INVITES).document(old_request.get("invite_id", "_"))
                    old_invite_snap = old_invite_ref.get(transaction=transaction)
                    old_invite = old_invite_snap.to_dict() if old_invite_snap.exists else None

            if not school or school.get("status") != "active":
                raise IdentityError("학교에서 현재 신규 가입을 받고 있지 않습니다.", 403, "SCHOOL_ENROLLMENT_CLOSED")
            if teacher_snap.exists:
                raise IdentityError("이 이메일로는 새 가입 요청을 만들 수 없습니다.", 409, "EMAIL_UNAVAILABLE")
            expire_old = False
            if old_request and old_request.get("status") in ACTIVE_REQUEST_STATES:
                status = old_request.get("status")
                expiry_field = "request_expires_at" if status == "pending" else "approval_expires_at"
                old_expiry = _parse_time(old_request.get(expiry_field))
                if status == "completing" or old_expiry is None or old_expiry > now:
                    raise IdentityError("이 이메일에는 이미 진행 중인 가입 요청이 있습니다.", 409, "APPLICATION_ALREADY_EXISTS")
                expire_old = True
                if old_request.get("capacity_reserved"):
                    if not old_invite or int(old_invite.get("reserved_uses", 0)) < 1:
                        raise IdentityError("기존 신청의 예약 상태를 확인할 수 없습니다.", 503, "ENROLLMENT_UNAVAILABLE")

            if not self._active_invite(invite, token_hash, now):
                raise IdentityError("학교 초대 코드를 사용할 수 없습니다.", 403, "INVITE_UNAVAILABLE")
            if int(invite.get("successful_uses", 0)) + int(invite.get("reserved_uses", 0)) >= int(invite.get("max_uses", 0)):
                raise IdentityError("이 학교 코드의 가입 가능 인원이 모두 사용되었습니다.", 409, "INVITE_CAPACITY_REACHED")

            if expire_old:
                old_updated = dict(old_request)
                old_updated.update(status="expired", capacity_reserved=False,
                                   revision=int(old_request.get("revision", 0)) + 1, updated_at=_iso(now))
                transaction.set(old_request_ref, old_updated)
                if old_request.get("capacity_reserved"):
                    old_invite_updated = dict(old_invite)
                    old_invite_updated.update(reserved_uses=int(old_invite["reserved_uses"]) - 1,
                                              revision=int(old_invite.get("revision", 0)) + 1,
                                              updated_at=_iso(now))
                    transaction.set(old_invite_ref, old_invite_updated)

            request = {
                "schema_version": 1,
                "request_id": request_id,
                "school_id": school_id,
                "invite_id": invite_id,
                "invite_generation": int(invite.get("generation", 0)),
                "name": name.strip(),
                "email": email,
                "email_hash": email_hash,
                "applicant_key_hash": _digest(applicant_key),
                "status": "pending",
                "request_expires_at": _iso(expires),
                "approval_expires_at": None,
                "approval_revision": None,
                "decided_by_admin_uid": None,
                "decided_at": None,
                "public_reason": None,
                "internal_note": None,
                "capacity_reserved": False,
                "completed_teacher_id": None,
                "revision": 1,
                "created_at": _iso(now),
                "updated_at": _iso(now),
            }
            transaction.create(req_ref, request)
            transaction.set(email_ref, {"schema_version": 1, "email_hash": email_hash,
                                        "active_request_id": request_id, "school_id": school_id,
                                        "status": "pending", "updated_at": _iso(now)})
            return request

        request = self._run(create_request)
        return {"request_id": request_id, "applicant_key": applicant_key,
                "status": "pending", "expires_at": request["request_expires_at"]}

    def _expire_or_invalidate_approval(self, transaction, request_ref, request, invite_ref, invite,
                                       email_ref, email_index, school, now, reason):
        if request.get("status") != "approved" or not request.get("capacity_reserved"):
            return request
        if not invite or int(invite.get("reserved_uses", 0)) < 1:
            raise IdentityError("가입 승인 예약을 확인할 수 없습니다.", 503, "ENROLLMENT_UNAVAILABLE")
        updated_invite = dict(invite)
        updated_invite.update(reserved_uses=int(invite["reserved_uses"]) - 1,
                              revision=int(invite.get("revision", 0)) + 1, updated_at=_iso(now))
        expired = reason == "expired"
        updated = dict(request)
        updated.update(status="expired" if expired else "revoked", capacity_reserved=False,
                       public_reason="가입 승인 유효기간이 지났습니다." if expired else "학교 가입 조건이 변경되어 승인이 취소되었습니다.",
                       revision=int(request.get("revision", 0)) + 1, updated_at=_iso(now))
        transaction.set(invite_ref, updated_invite)
        transaction.set(request_ref, updated)
        if email_index and email_index.get("active_request_id") == request.get("request_id"):
            transaction.delete(email_ref)
        return updated

    def public_status(self, payload, remote_addr=""):
        self._require_registry_bridge()
        if set(payload) != {"request_id", "applicant_key"}:
            raise IdentityError("요청 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        self._rate_limit("status", remote_addr, 30, 60)
        request_id = self._request_id(payload.get("request_id"))
        applicant_key = payload.get("applicant_key")
        if self.admin:
            if not isinstance(applicant_key, str) or not 32 <= len(applicant_key) <= 128:
                raise IdentityError("신청 번호 또는 확인 키가 일치하지 않습니다.", 404, "APPLICATION_NOT_FOUND")
            state = self.admin.status(request_id, applicant_key)
            if state.get("status") == "completing":
                state["status"] = "approved"
            elif state.get("status") == "completed":
                teacher_id = state.get("completed_teacher_id")
                profile = self.db.collection(TEACHERS).document(teacher_id).get() if teacher_id else None
                if not profile or not profile.exists:
                    state["status"] = "approved"
            return state
        ref = self.db.collection(JOIN_REQUESTS).document(request_id)
        now = _now()

        def get_status(transaction):
            snap = ref.get(transaction=transaction)
            request = snap.to_dict() if snap.exists else None
            if not request:
                raise IdentityError("신청 번호 또는 확인 키가 일치하지 않습니다.", 404, "APPLICATION_NOT_FOUND")
            self._verify_key(request, applicant_key)
            school_ref = self.db.collection(SCHOOLS).document(request.get("school_id", "_"))
            invite_ref = self.db.collection(INVITES).document(request.get("invite_id", "_"))
            email_ref = self.db.collection(EMAIL_INDEX).document(request.get("email_hash", "_"))
            school_snap = school_ref.get(transaction=transaction)
            invite_snap = invite_ref.get(transaction=transaction)
            email_snap = email_ref.get(transaction=transaction)
            school = school_snap.to_dict() if school_snap.exists else None
            invite = invite_snap.to_dict() if invite_snap.exists else None
            email_index = email_snap.to_dict() if email_snap.exists else None

            status = request.get("status")
            if status == "pending" and (_parse_time(request.get("request_expires_at")) or now) <= now:
                updated = dict(request)
                updated.update(status="expired", capacity_reserved=False,
                               public_reason="가입 신청 유효기간이 지났습니다.",
                               revision=int(request.get("revision", 0)) + 1, updated_at=_iso(now))
                transaction.set(ref, updated)
                if email_index and email_index.get("active_request_id") == request_id:
                    transaction.delete(email_ref)
                request = updated
            elif status == "pending":
                invite_expiry = _parse_time(invite.get("expires_at")) if invite else None
                # Keep the condition explicit; malformed or rotated codes fail closed.
                invalid = (school is None or school.get("status") != "active" or invite is None
                           or invite.get("status") != "active"
                           or invite.get("school_id") != request.get("school_id")
                           or invite.get("generation") != request.get("invite_generation")
                           or invite_expiry is None or invite_expiry <= now)
                if invalid:
                    updated = dict(request)
                    updated.update(status="revoked", capacity_reserved=False,
                                   public_reason="학교 가입 코드 또는 가입 가능 상태가 변경되었습니다.",
                                   revision=int(request.get("revision", 0)) + 1, updated_at=_iso(now))
                    transaction.set(ref, updated)
                    if email_index and email_index.get("active_request_id") == request_id:
                        transaction.delete(email_ref)
                    request = updated
            elif status == "approved":
                approval_expiry = _parse_time(request.get("approval_expires_at"))
                invalid = (school is None or school.get("status") != "active" or invite is None
                           or invite.get("status") != "active"
                           or invite.get("school_id") != request.get("school_id")
                           or invite.get("generation") != request.get("invite_generation")
                           or not _parse_time(invite.get("expires_at"))
                           or _parse_time(invite.get("expires_at")) <= now)
                if approval_expiry is None or approval_expiry <= now or invalid:
                    reason = "expired" if approval_expiry is None or approval_expiry <= now else "revoked"
                    request = self._expire_or_invalidate_approval(
                        transaction, ref, request, invite_ref, invite, email_ref, email_index, school, now, reason)
            return {"request_id": request_id, "status": request.get("status"),
                    "school_name": (school or {}).get("name", ""),
                    "public_reason": request.get("public_reason"),
                    "approval_expires_at": request.get("approval_expires_at"),
                    "approval_revision": request.get("approval_revision")}

        return self._run(get_status)

    def withdraw_request(self, payload, remote_addr=""):
        self._require_registry_bridge()
        if set(payload) != {"request_id", "applicant_key"}:
            raise IdentityError("요청 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        self._rate_limit("withdraw", remote_addr, 8, 3600)
        request_id = self._request_id(payload.get("request_id"))
        applicant_key = payload.get("applicant_key")
        if self.admin:
            if not isinstance(applicant_key, str) or not 32 <= len(applicant_key) <= 128:
                raise IdentityError("신청 번호 또는 확인 키가 일치하지 않습니다.", 404, "APPLICATION_NOT_FOUND")
            return self.admin.withdraw(request_id, applicant_key)
        ref = self.db.collection(JOIN_REQUESTS).document(request_id)
        now = _now()

        def withdraw(transaction):
            snap = ref.get(transaction=transaction)
            request = snap.to_dict() if snap.exists else None
            if not request:
                raise IdentityError("신청 번호 또는 확인 키가 일치하지 않습니다.", 404, "APPLICATION_NOT_FOUND")
            self._verify_key(request, applicant_key)
            status = request.get("status")
            if status not in {"pending", "approved"}:
                raise IdentityError("현재 상태에서는 신청을 취소할 수 없습니다.", 409, "APPLICATION_NOT_WITHDRAWABLE")
            invite_ref = self.db.collection(INVITES).document(request.get("invite_id", "_"))
            email_ref = self.db.collection(EMAIL_INDEX).document(request.get("email_hash", "_"))
            invite_snap = invite_ref.get(transaction=transaction) if status == "approved" else None
            email_snap = email_ref.get(transaction=transaction)
            invite = invite_snap.to_dict() if invite_snap and invite_snap.exists else None
            email_index = email_snap.to_dict() if email_snap.exists else None
            if request.get("capacity_reserved") and (not invite or int(invite.get("reserved_uses", 0)) < 1):
                raise IdentityError("가입 승인 예약을 확인할 수 없습니다.", 503, "ENROLLMENT_UNAVAILABLE")
            updated = dict(request)
            updated.update(status="withdrawn", capacity_reserved=False,
                           revision=int(request.get("revision", 0)) + 1, updated_at=_iso(now))
            if request.get("capacity_reserved"):
                invite_updated = dict(invite)
                invite_updated.update(reserved_uses=int(invite["reserved_uses"]) - 1,
                                      revision=int(invite.get("revision", 0)) + 1, updated_at=_iso(now))
                transaction.set(invite_ref, invite_updated)
            transaction.set(ref, updated)
            if email_index and email_index.get("active_request_id") == request_id:
                transaction.delete(email_ref)
            return {"success": True, "status": "withdrawn"}

        return self._run(withdraw)

    def _start_signup(self, payload):
        request_id = self._request_id(payload.get("request_id"))
        applicant_key = payload.get("applicant_key")
        approval_revision = payload.get("approval_revision")
        supplied_email = payload.get("email")
        if not isinstance(approval_revision, int) or isinstance(approval_revision, bool) or approval_revision < 1:
            raise IdentityError("가입 승인 정보를 확인해 주세요.", 400, "INVALID_APPLICATION")
        job_id = "signup_" + _digest(request_id + ":" + str(approval_revision))[:40]
        req_ref = self.db.collection(JOIN_REQUESTS).document(request_id)
        job_ref = self.db.collection(SIGNUP_JOBS).document(job_id)
        email_hash = None
        now = _now()

        def start(transaction):
            snap = req_ref.get(transaction=transaction)
            request = snap.to_dict() if snap.exists else None
            if not request:
                raise IdentityError("신청 번호 또는 확인 키가 일치하지 않습니다.", 404, "APPLICATION_NOT_FOUND")
            self._verify_key(request, applicant_key)
            if request.get("status") == "completed":
                raise IdentityError("이미 가입이 완료되었습니다. 로그인 화면으로 이동해 주세요.", 409, "REGISTRATION_COMPLETED")
            if request.get("status") not in {"approved", "completing"}:
                raise IdentityError("학교 관리자 승인 후 가입을 완료할 수 있습니다.", 403, "SIGNUP_APPROVAL_REQUIRED")
            if request.get("approval_revision") != approval_revision:
                raise IdentityError("가입 승인 정보가 변경되었습니다. 신청 상태를 다시 확인해 주세요.", 409, "APPROVAL_REVISION_MISMATCH")
            if request.get("capacity_reserved") is not True:
                raise IdentityError("가입 승인 예약을 확인할 수 없습니다.", 409, "APPROVAL_RESERVATION_MISSING")
            school_ref = self.db.collection(SCHOOLS).document(request.get("school_id", "_"))
            invite_ref = self.db.collection(INVITES).document(request.get("invite_id", "_"))
            email_ref = self.db.collection(EMAIL_INDEX).document(request.get("email_hash", "_"))
            teacher_email_ref = self.db.collection(TEACHER_EMAILS).document(request.get("email_hash", "_"))
            school_snap = school_ref.get(transaction=transaction)
            invite_snap = invite_ref.get(transaction=transaction)
            email_snap = email_ref.get(transaction=transaction)
            teacher_email_snap = teacher_email_ref.get(transaction=transaction)
            job_snap = job_ref.get(transaction=transaction)
            school = school_snap.to_dict() if school_snap.exists else None
            invite = invite_snap.to_dict() if invite_snap.exists else None
            email_index = email_snap.to_dict() if email_snap.exists else None
            job = job_snap.to_dict() if job_snap.exists else None
            if supplied_email is not None and supplied_email.strip().casefold() != request.get("email"):
                raise IdentityError("승인 신청에 사용한 이메일 주소와 일치하지 않습니다.", 409, "APPROVED_EMAIL_MISMATCH")
            approval_expiry = _parse_time(request.get("approval_expires_at"))
            invite_expiry = _parse_time(invite.get("expires_at")) if invite else None
            invalid_invite = (not invite or invite.get("status") != "active"
                              or invite.get("school_id") != request.get("school_id")
                              or invite.get("generation") != request.get("invite_generation")
                              or invite_expiry is None or invite_expiry <= now)
            invalid_school = not school or school.get("status") != "active"
            if approval_expiry is None or approval_expiry <= now or invalid_invite or invalid_school:
                if request.get("status") == "completing" and job and job.get("auth_candidate_uid"):
                    if job.get("status") == "cleanup_pending":
                        return {"action": "cleanup_pending", "job_id": job_id,
                                "uid": job["auth_candidate_uid"], "email": request.get("email")}
                    lease = _parse_time(job.get("processing_until"))
                    if job.get("status") == "auth_created" or (lease is not None and lease <= now):
                        return {"action": "invalid_completing", "status": "revoked", "job_id": job_id,
                                "uid": job["auth_candidate_uid"], "email": request.get("email")}
                    return {"action": "busy", "job_id": job_id}
                reason = "expired" if approval_expiry is None or approval_expiry <= now else "revoked"
                updated = self._expire_or_invalidate_approval(
                    transaction, req_ref, request, invite_ref, invite, email_ref, email_index, school, now, reason)
                return {"action": "invalid", "status": updated.get("status")}
            if int(invite.get("reserved_uses", 0)) < 1:
                raise IdentityError("초대 코드 예약 정원을 확인할 수 없습니다.", 503, "ENROLLMENT_UNAVAILABLE")
            if teacher_email_snap.exists:
                raise IdentityError("이 이메일로는 가입을 완료할 수 없습니다. 관리자에게 문의해 주세요.", 409, "EMAIL_UNAVAILABLE")
            if not email_index or email_index.get("active_request_id") != request_id:
                raise IdentityError("신청 확인 정보를 다시 검증할 수 없습니다.", 409, "APPLICATION_INDEX_MISMATCH")
            if job and job.get("status") == "completed":
                return {"action": "completed", "job_id": job_id}
            if job and job.get("status") == "cleanup_pending":
                return {"action": "cleanup_pending", "job_id": job_id,
                        "uid": job.get("auth_candidate_uid"), "email": request.get("email")}
            lease = _parse_time(job.get("processing_until")) if job else None
            if job and job.get("status") in {"processing", "auth_created"} and lease and lease > now:
                return {"action": "busy", "job_id": job_id}
            if request.get("status") == "completing" and not job:
                raise IdentityError("가입 처리 상태를 확인할 수 없습니다. 관리자에게 문의해 주세요.", 503, "SIGNUP_RECOVERY_PENDING")
            if job and job.get("status") in {"processing", "auth_created"}:
                candidate_uid = job.get("auth_candidate_uid")
            else:
                candidate_uid = uuid.uuid4().hex
            if not isinstance(candidate_uid, str) or not candidate_uid:
                raise IdentityError("가입 처리 상태를 확인할 수 없습니다.", 503, "SIGNUP_RECOVERY_PENDING")
            new_job = {
                "schema_version": 1,
                "signup_request_id": job_id,
                "join_request_id": request_id,
                "approval_revision": approval_revision,
                "email_hash": request["email_hash"],
                "request_fingerprint": _digest("\0".join((request_id, str(approval_revision), request["email_hash"], request["school_id"]))),
                "invite_id": request["invite_id"],
                "school_id": request["school_id"],
                "status": "auth_created" if job and job.get("status") == "auth_created" else "processing",
                "processing_until": _iso(now + timedelta(minutes=10)),
                "auth_candidate_uid": candidate_uid,
                "cleanup_status": None,
                "created_at": (job or {}).get("created_at", _iso(now)),
                "updated_at": _iso(now),
            }
            transaction.set(job_ref, new_job)
            if request.get("status") == "approved":
                updated_request = dict(request)
                updated_request.update(status="completing", revision=int(request.get("revision", 0)) + 1,
                                       updated_at=_iso(now))
                transaction.set(req_ref, updated_request)
            transaction.set(email_ref, {**email_index, "status": "completing", "updated_at": _iso(now)})
            return {"action": "resume" if new_job["status"] == "auth_created" else "create",
                    "job_id": job_id, "uid": candidate_uid, "request": request,
                    "school": school, "invite": invite}

        return self._run(start)

    def _reset_failed_attempt(self, job_id, request_id, candidate_uid, code):
        job_ref = self.db.collection(SIGNUP_JOBS).document(job_id)
        req_ref = self.db.collection(JOIN_REQUESTS).document(request_id)
        now = _now()

        def reset(transaction):
            job_snap = job_ref.get(transaction=transaction)
            req_snap = req_ref.get(transaction=transaction)
            job = job_snap.to_dict() if job_snap.exists else None
            request = req_snap.to_dict() if req_snap.exists else None
            if not job or not request or job.get("status") == "completed":
                return
            if job.get("auth_candidate_uid") != candidate_uid or request.get("status") != "completing":
                return
            updated_job = dict(job)
            updated_job.update(status="failed", cleanup_status=code[:200], updated_at=_iso(now))
            updated_request = dict(request)
            updated_request.update(status="approved", revision=int(request.get("revision", 0)) + 1,
                                   updated_at=_iso(now))
            email_ref = self.db.collection(EMAIL_INDEX).document(request["email_hash"])
            email_snap = email_ref.get(transaction=transaction)
            email_index = email_snap.to_dict() if email_snap.exists else None
            transaction.set(job_ref, updated_job)
            transaction.set(req_ref, updated_request)
            if email_index and email_index.get("active_request_id") == request_id:
                transaction.set(email_ref, {**email_index, "status": "approved", "updated_at": _iso(now)})

        self._run(reset)

    def _mark_auth_created(self, job_id, candidate_uid):
        ref = self.db.collection(SIGNUP_JOBS).document(job_id)
        now = _now()

        def mark(transaction):
            snap = ref.get(transaction=transaction)
            job = snap.to_dict() if snap.exists else None
            if not job or job.get("auth_candidate_uid") != candidate_uid or job.get("status") == "completed":
                raise IdentityError("가입 처리 상태가 변경되었습니다. 다시 확인해 주세요.", 409, "SIGNUP_STATE_CONFLICT")
            transaction.set(ref, {**job, "status": "auth_created", "updated_at": _iso(now)})

        self._run(mark)

    def _finalize_signup(self, job_id, request_id, applicant_key, approval_revision, candidate_uid):
        job_ref = self.db.collection(SIGNUP_JOBS).document(job_id)
        req_ref = self.db.collection(JOIN_REQUESTS).document(request_id)
        now = _now()
        recovery_code = secrets.token_urlsafe(24)
        recovery_salt = secrets.token_hex(16)
        teacher_id = _digest("thinkgrow-school-teacher\0" + candidate_uid)[:32]
        result = {}

        def finalize(transaction):
            job_snap = job_ref.get(transaction=transaction)
            req_snap = req_ref.get(transaction=transaction)
            job = job_snap.to_dict() if job_snap.exists else None
            request = req_snap.to_dict() if req_snap.exists else None
            if not job or not request:
                raise IdentityError("가입 처리 자료를 확인할 수 없습니다.", 503, "SIGNUP_RECOVERY_PENDING")
            if job.get("status") == "completed" or request.get("status") == "completed":
                raise IdentityError("이미 가입이 완료되었습니다. 로그인 화면으로 이동해 주세요.", 409, "REGISTRATION_COMPLETED")
            self._verify_key(request, applicant_key)
            if (job.get("status") != "auth_created" or job.get("auth_candidate_uid") != candidate_uid
                    or job.get("approval_revision") != approval_revision
                    or request.get("status") != "completing"
                    or request.get("approval_revision") != approval_revision
                    or request.get("capacity_reserved") is not True):
                raise IdentityError("가입 승인 상태가 변경되었습니다.", 409, "SIGNUP_STATE_CONFLICT")
            school_ref = self.db.collection(SCHOOLS).document(request["school_id"])
            invite_ref = self.db.collection(INVITES).document(request["invite_id"])
            email_idx_ref = self.db.collection(EMAIL_INDEX).document(request["email_hash"])
            email_ref = self.db.collection(TEACHER_EMAILS).document(request["email_hash"])
            mapping_ref = self.db.collection(UID_MAPPINGS).document(candidate_uid)
            teacher_ref = self.db.collection(TEACHERS).document(teacher_id)
            recovery_ref = self.db.collection(TEACHER_RECOVERY).document(candidate_uid)
            membership_ref = self.db.collection(SCHOOL_MEMBERSHIPS).document(teacher_id)
            school_snap = school_ref.get(transaction=transaction)
            invite_snap = invite_ref.get(transaction=transaction)
            email_idx_snap = email_idx_ref.get(transaction=transaction)
            email_snap = email_ref.get(transaction=transaction)
            mapping_snap = mapping_ref.get(transaction=transaction)
            teacher_snap = teacher_ref.get(transaction=transaction)
            recovery_snap = recovery_ref.get(transaction=transaction)
            membership_snap = membership_ref.get(transaction=transaction)
            school = school_snap.to_dict() if school_snap.exists else None
            invite = invite_snap.to_dict() if invite_snap.exists else None
            email_index = email_idx_snap.to_dict() if email_idx_snap.exists else None
            invite_expiry = _parse_time(invite.get("expires_at")) if invite else None
            approval_expiry = _parse_time(request.get("approval_expires_at"))
            if (not school or school.get("status") != "active" or not invite
                    or invite.get("status") != "active" or invite.get("school_id") != request["school_id"]
                    or invite.get("generation") != request.get("invite_generation")
                    or invite_expiry is None or invite_expiry <= now
                    or approval_expiry is None or approval_expiry <= now):
                raise IdentityError("학교 또는 가입 코드의 승인 조건이 변경되어 가입을 완료할 수 없습니다.",
                                    409, "ENROLLMENT_NO_LONGER_VALID")
            if (not email_index or email_index.get("active_request_id") != request_id
                    or email_snap.exists or mapping_snap.exists or teacher_snap.exists
                    or recovery_snap.exists or membership_snap.exists):
                raise IdentityError("가입 자료가 이미 존재하거나 일치하지 않습니다. 관리자에게 문의해 주세요.",
                                    409, "ENROLLMENT_DATA_CONFLICT")
            if not request.get("capacity_reserved") or int(invite.get("reserved_uses", 0)) < 1:
                raise IdentityError("가입 코드의 예약 정원을 확인할 수 없습니다.", 503, "ENROLLMENT_UNAVAILABLE")

            updated_invite = dict(invite)
            updated_invite.update(reserved_uses=int(invite["reserved_uses"]) - 1,
                                  successful_uses=int(invite.get("successful_uses", 0)) + 1,
                                  revision=int(invite.get("revision", 0)) + 1, updated_at=_iso(now))
            teacher = {"uid": candidate_uid, "email": request["email"], "name": request["name"],
                       "active": True, "school_id": request["school_id"], "school_name": school["name"],
                       "created_at": now}
            membership = {"schema_version": 1, "teacher_id": teacher_id, "uid": candidate_uid,
                          "school_id": request["school_id"], "state": "active", "joined_at": _iso(now),
                          "invite_id": request["invite_id"], "display_name": request["name"],
                          "masked_email": _mask_email(request["email"]), "revision": 1, "updated_at": _iso(now)}
            updated_request = dict(request)
            updated_request.update(status="completed", capacity_reserved=False,
                                   completed_teacher_id=teacher_id,
                                   revision=int(request.get("revision", 0)) + 1, updated_at=_iso(now))
            updated_job = dict(job)
            updated_job.update(status="completed", cleanup_status=None, updated_at=_iso(now))
            transaction.set(invite_ref, updated_invite)
            transaction.create(mapping_ref, {"app_user_id": teacher_id, "role": "teacher", "active": True,
                                             "created_at": now})
            transaction.create(teacher_ref, teacher)
            # New teachers add built-in games from the marketplace (see game_service).
            transaction.set(self.db.collection("teacherGameLibrary").document(teacher_id),
                            {"builtin_ids": [], "created_at": _iso(now), "updated_at": _iso(now)})
            transaction.create(email_ref, {"uid": candidate_uid, "active": True})
            transaction.create(recovery_ref, {"salt": recovery_salt,
                                               "code_hash": _password_hash(recovery_code, recovery_salt),
                                               "revision": 1, "created_at": now})
            transaction.create(membership_ref, membership)
            transaction.set(req_ref, updated_request)
            transaction.delete(email_idx_ref)
            transaction.set(job_ref, updated_job)
            result.update({"success": True, "id": teacher_id, "name": request["name"],
                           "recovery_code": recovery_code, "school_id": request["school_id"],
                           "school_name": school["name"]})

        self._run(finalize)
        return result

    def _cleanup_invalid_signup(self, job_id, request_id, candidate_uid, email, reason):
        job_ref = self.db.collection(SIGNUP_JOBS).document(job_id)
        req_ref = self.db.collection(JOIN_REQUESTS).document(request_id)
        now = _now()

        def claim(transaction):
            job_snap = job_ref.get(transaction=transaction)
            req_snap = req_ref.get(transaction=transaction)
            job = job_snap.to_dict() if job_snap.exists else None
            request = req_snap.to_dict() if req_snap.exists else None
            if not job or not request or job.get("status") == "completed":
                return False
            if job.get("auth_candidate_uid") != candidate_uid:
                return False
            transaction.set(job_ref, {**job, "status": "cleanup_pending", "cleanup_status": reason[:200],
                                      "updated_at": _iso(now)})
            return True

        if not self._run(claim):
            return False
        try:
            auth_user = self.auth.get_user(candidate_uid, app=self.app)
            if str(auth_user.email or "").casefold() != email.casefold():
                return False
            self.auth.delete_user(candidate_uid, app=self.app)
        except self.auth.UserNotFoundError:
            pass
        except Exception:
            return False

        def finish(transaction):
            job_snap = job_ref.get(transaction=transaction)
            req_snap = req_ref.get(transaction=transaction)
            job = job_snap.to_dict() if job_snap.exists else None
            request = req_snap.to_dict() if req_snap.exists else None
            if not job or not request or job.get("status") != "cleanup_pending" or job.get("auth_candidate_uid") != candidate_uid:
                return False
            invite_ref = self.db.collection(INVITES).document(request.get("invite_id", "_"))
            email_idx_ref = self.db.collection(EMAIL_INDEX).document(request.get("email_hash", "_"))
            invite_snap = invite_ref.get(transaction=transaction) if request.get("capacity_reserved") else None
            email_snap = email_idx_ref.get(transaction=transaction)
            invite = invite_snap.to_dict() if invite_snap and invite_snap.exists else None
            email_index = email_snap.to_dict() if email_snap.exists else None
            if request.get("capacity_reserved") and (not invite or int(invite.get("reserved_uses", 0)) < 1):
                return False
            updated_request = dict(request)
            approval_expiry = _parse_time(request.get("approval_expires_at"))
            terminal_status = "expired" if approval_expiry is None or approval_expiry <= now else "revoked"
            updated_request.update(status=terminal_status, capacity_reserved=False,
                                   public_reason="학교 가입 조건이 변경되어 가입이 완료되지 않았습니다.",
                                   revision=int(request.get("revision", 0)) + 1, updated_at=_iso(now))
            updated_job = dict(job)
            updated_job.update(status="failed", cleanup_status="auth_candidate_removed", updated_at=_iso(now))
            if request.get("capacity_reserved"):
                invite_updated = dict(invite)
                invite_updated.update(reserved_uses=int(invite["reserved_uses"]) - 1,
                                      revision=int(invite.get("revision", 0)) + 1, updated_at=_iso(now))
                transaction.set(invite_ref, invite_updated)
            transaction.set(req_ref, updated_request)
            transaction.set(job_ref, updated_job)
            if email_index and email_index.get("active_request_id") == request_id:
                transaction.delete(email_idx_ref)
            return True

        try:
            return bool(self._run(finish))
        except IdentityError:
            return False

    def _complete_registration_via_admin(self, payload, remote_addr=""):
        if set(payload) - {"request_id", "applicant_key", "approval_revision", "email", "password"}:
            raise IdentityError("승인된 신청 정보로만 가입을 완료할 수 있습니다.", 400,
                                "APPROVED_APPLICATION_REQUIRED")
        password = payload.get("password")
        if not isinstance(password, str) or not 12 <= len(password) <= 200:
            raise IdentityError("비밀번호는 12자 이상으로 설정해 주세요.", 400, "INVALID_PASSWORD")
        request_id = self._request_id(payload.get("request_id"))
        applicant_key = payload.get("applicant_key")
        approval_revision = payload.get("approval_revision")
        if not isinstance(approval_revision, int) or isinstance(approval_revision, bool) or approval_revision < 1:
            raise IdentityError("가입 승인 정보를 확인해 주세요.", 400, "INVALID_APPLICATION")
        if not isinstance(applicant_key, str) or not 32 <= len(applicant_key) <= 128:
            raise IdentityError("신청 번호 또는 확인 키가 일치하지 않습니다.", 404, "APPLICATION_NOT_FOUND")
        supplied_email = payload.get("email")
        if supplied_email is not None and (not isinstance(supplied_email, str)
                                           or not EMAIL_RE.fullmatch(supplied_email.strip().casefold())):
            raise IdentityError("이메일 주소를 확인해 주세요.", 400, "INVALID_REQUEST")
        self._rate_limit("registration", remote_addr, 8, 3600, request_id)

        claim = self.admin.claim(request_id, applicant_key,
                                 supplied_email.strip().casefold() if supplied_email else "",
                                 approval_revision)
        email = claim.get("email", "").strip().casefold()
        name = claim.get("name", "").strip()
        school_id = claim.get("school_id", "")
        school_name = claim.get("school_name", "").strip()
        candidate_uid = claim.get("auth_candidate_uid", "")
        claim_id = claim.get("claim_id", "")
        if (not EMAIL_RE.fullmatch(email) or not name or not school_id or not school_name
                or not candidate_uid or not isinstance(claim_id, str) or len(claim_id) != 64
                or claim.get("approval_revision") != approval_revision):
            raise IdentityError("관리자 승인 자료를 확인할 수 없습니다.", 503, "SIGNUP_RECOVERY_PENDING")
        if supplied_email is not None and supplied_email.strip().casefold() != email:
            raise IdentityError("승인 신청에 사용한 이메일 주소와 일치하지 않습니다.", 409,
                                "APPROVED_EMAIL_MISMATCH")

        try:
            try:
                auth_user = self.auth.get_user(candidate_uid, app=self.app)
            except self.auth.UserNotFoundError:
                auth_user = None
            if auth_user is not None and str(auth_user.email or "").casefold() != email:
                raise IdentityError("가입 처리 계정을 검증할 수 없습니다. 관리자 확인이 필요합니다.", 503,
                                    "SIGNUP_RECOVERY_PENDING")
            if auth_user is None:
                self.auth.create_user(uid=candidate_uid, email=email, password=password, app=self.app)
            else:
                # Retries reuse only the UID reserved by the admin database.
                self.auth.update_user(candidate_uid, password=password, app=self.app)
            auth_user = self.auth.get_user(candidate_uid, app=self.app)
            if auth_user.disabled or str(auth_user.email or "").casefold() != email:
                raise IdentityError("가입 처리 계정을 확인할 수 없습니다.", 503, "SIGNUP_RECOVERY_PENDING")
        except self.auth.EmailAlreadyExistsError:
            raise IdentityError("이 이메일은 이미 사용 중입니다. 기존 계정으로 로그인해 주세요.", 409,
                                "ACCOUNT_EXISTS") from None
        except IdentityError:
            raise
        except Exception:
            raise IdentityError("계정 생성 결과를 확인할 수 없습니다. 잠시 후 다시 시도해 주세요.",
                                503, "SIGNUP_RECOVERY_PENDING") from None

        self.admin.auth_created(request_id, applicant_key, claim_id, candidate_uid)
        teacher_id = _digest("thinkgrow-school-teacher\0" + candidate_uid)[:32]
        try:
            completed = self.admin.complete(request_id, applicant_key, claim_id,
                                            teacher_id, candidate_uid, email)
            if completed.get("status") != "completed" or completed.get("school_id") != school_id:
                raise IdentityError("가입 완료 상태를 확인할 수 없습니다.", 503, "SIGNUP_RECOVERY_PENDING")
        except IdentityError:
            raise

        # The dedicated school registry is authoritative. These minimal local
        # projections are needed by the teacher runtime and are written only after
        # the admin transaction has atomically completed the invite and membership.
        now = _now()
        recovery_code = secrets.token_urlsafe(24)
        recovery_salt = secrets.token_hex(16)
        email_hash = _email_key(email)
        teacher_ref = self.db.collection(TEACHERS).document(teacher_id)
        mapping_ref = self.db.collection(UID_MAPPINGS).document(candidate_uid)
        email_ref = self.db.collection(TEACHER_EMAILS).document(email_hash)
        recovery_ref = self.db.collection(TEACHER_RECOVERY).document(candidate_uid)
        membership_ref = self.db.collection(SCHOOL_MEMBERSHIPS).document(teacher_id)
        school_ref = self.db.collection(SCHOOLS).document(school_id)

        def save_local_projection(transaction):
            teacher_snap = teacher_ref.get(transaction=transaction)
            mapping_snap = mapping_ref.get(transaction=transaction)
            email_snap = email_ref.get(transaction=transaction)
            recovery_snap = recovery_ref.get(transaction=transaction)
            membership_snap = membership_ref.get(transaction=transaction)
            school_snap = school_ref.get(transaction=transaction)
            teacher = teacher_snap.to_dict() if teacher_snap.exists else None
            mapping = mapping_snap.to_dict() if mapping_snap.exists else None
            email_row = email_snap.to_dict() if email_snap.exists else None
            recovery_row = recovery_snap.to_dict() if recovery_snap.exists else None
            membership = membership_snap.to_dict() if membership_snap.exists else None
            local_school = school_snap.to_dict() if school_snap.exists else None
            if teacher and (teacher.get("uid") != candidate_uid or teacher.get("email") != email
                            or teacher.get("school_id") != school_id):
                raise IdentityError("교사 계정 자료가 기존 자료와 충돌합니다.", 409, "ENROLLMENT_DATA_CONFLICT")
            if mapping and (mapping.get("app_user_id") != teacher_id or mapping.get("role") != "teacher"):
                raise IdentityError("교사 계정 연결 자료가 기존 자료와 충돌합니다.", 409, "ENROLLMENT_DATA_CONFLICT")
            if email_row and email_row.get("uid") != candidate_uid:
                raise IdentityError("이 이메일은 이미 다른 교사 계정에 연결되어 있습니다.", 409,
                                    "ENROLLMENT_DATA_CONFLICT")
            if membership and (membership.get("uid") != candidate_uid or membership.get("school_id") != school_id):
                raise IdentityError("교사 학교 소속 자료가 기존 자료와 충돌합니다.", 409,
                                    "ENROLLMENT_DATA_CONFLICT")
            transaction.set(school_ref, {**_school_projection(school_id, school_name, local_school),
                                         "updated_at": now})
            transaction.set(teacher_ref, {"uid": candidate_uid, "email": email, "name": name,
                                          "active": True, "school_id": school_id,
                                          "school_name": school_name,
                                          "created_at": (teacher or {}).get("created_at", now)})
            transaction.set(mapping_ref, {"app_user_id": teacher_id, "role": "teacher",
                                          "active": True,
                                          "created_at": (mapping or {}).get("created_at", now)})
            transaction.set(email_ref, {"uid": candidate_uid, "active": True})
            transaction.set(recovery_ref, {"salt": recovery_salt,
                                           "code_hash": _password_hash(recovery_code, recovery_salt),
                                           "revision": int((recovery_row or {}).get("revision", 0)) + 1,
                                           "created_at": now})
            transaction.set(membership_ref, {"schema_version": 1, "teacher_id": teacher_id,
                                             "uid": candidate_uid, "school_id": school_id,
                                             "state": "active", "joined_at": now,
                                             "display_name": name, "revision": 1,
                                             "updated_at": now})

        try:
            @self.identity._transactional
            def commit(transaction):
                save_local_projection(transaction)
            commit(self.db.transaction())
        except IdentityError:
            raise
        except Exception:
            raise IdentityError("학교 가입은 승인되었지만 교사 계정 준비를 마치지 못했습니다. 신청 상태를 다시 확인해 주세요.",
                                503, "SIGNUP_RECOVERY_PENDING") from None
        return {"success": True, "id": teacher_id, "name": name,
                "recovery_code": recovery_code, "school_id": school_id,
                "school_name": school_name}

    def complete_registration(self, payload, remote_addr=""):
        self._require_registry_bridge()
        if self.admin:
            return self._complete_registration_via_admin(payload, remote_addr)
        if set(payload) - {"request_id", "applicant_key", "approval_revision", "email", "password"}:
            raise IdentityError("승인된 신청 정보로만 가입을 완료할 수 있습니다.", 400, "APPROVED_APPLICATION_REQUIRED")
        password = payload.get("password")
        if not isinstance(password, str) or not 12 <= len(password) <= 200:
            raise IdentityError("비밀번호는 12자 이상으로 설정해 주세요.", 400, "INVALID_PASSWORD")
        request_id = self._request_id(payload.get("request_id"))
        applicant_key = payload.get("applicant_key")
        approval_revision = payload.get("approval_revision")
        supplied_email = payload.get("email")
        if supplied_email is not None and (not isinstance(supplied_email, str)
                                           or not EMAIL_RE.fullmatch(supplied_email.strip().casefold())):
            raise IdentityError("승인된 이메일 주소를 확인해 주세요.", 400, "INVALID_REQUEST")
        self._rate_limit("registration", remote_addr, 8, 3600, request_id)
        started = self._start_signup(payload)
        if started["action"] == "invalid":
            status = started.get("status")
            raise IdentityError("가입 승인 기간이 지났거나 학교 가입 조건이 변경되었습니다.", 409,
                                "APPROVAL_EXPIRED" if status == "expired" else "ENROLLMENT_NO_LONGER_VALID")
        if started["action"] == "invalid_completing":
            self._cleanup_invalid_signup(started["job_id"], request_id, started["uid"],
                                         started.get("email", ""), "ENROLLMENT_NO_LONGER_VALID")
            raise IdentityError("학교 가입 조건이 변경되어 가입을 완료할 수 없습니다.", 409,
                                "ENROLLMENT_NO_LONGER_VALID")
        if started["action"] == "cleanup_pending":
            cleaned = self._cleanup_invalid_signup(started["job_id"], request_id, started.get("uid", ""),
                                                   started.get("email", ""), "SIGNUP_RECOVERY_PENDING")
            if cleaned:
                raise IdentityError("계정 생성이 안전하게 취소되었습니다. 관리자 승인 상태를 다시 확인해 주세요.",
                                    409, "ENROLLMENT_NO_LONGER_VALID")
            raise IdentityError("가입 자료 복구 확인 중입니다. 잠시 후 다시 시도해 주세요.",
                                503, "SIGNUP_RECOVERY_PENDING")
        if started["action"] == "completed":
            raise IdentityError("이미 가입이 완료되었습니다. 로그인 화면으로 이동해 주세요.", 409, "REGISTRATION_COMPLETED")
        if started["action"] == "busy":
            raise IdentityError("가입 처리가 진행 중입니다. 잠시 후 상태를 다시 확인해 주세요.", 409, "SIGNUP_IN_PROGRESS")
        job_id, candidate_uid = started["job_id"], started["uid"]
        email = started["request"]["email"]

        try:
            try:
                auth_user = self.auth.get_user(candidate_uid, app=self.app)
            except self.auth.UserNotFoundError:
                auth_user = None
            if auth_user is not None and str(auth_user.email or "").casefold() != email.casefold():
                raise IdentityError("가입 처리 계정을 검증할 수 없습니다. 관리자 확인이 필요합니다.", 503,
                                    "SIGNUP_RECOVERY_PENDING")
            if auth_user is None:
                try:
                    self.auth.create_user(uid=candidate_uid, email=email, password=password, app=self.app)
                except self.auth.EmailAlreadyExistsError:
                    self._reset_failed_attempt(job_id, request_id, candidate_uid, "auth_email_exists")
                    raise IdentityError("이 이메일은 이미 사용 중입니다. 기존 계정으로 로그인하거나 관리자에게 문의해 주세요.",
                                        409, "ACCOUNT_EXISTS") from None
                except Exception:
                    try:
                        auth_user = self.auth.get_user(candidate_uid, app=self.app)
                    except self.auth.UserNotFoundError:
                        self._reset_failed_attempt(job_id, request_id, candidate_uid, "auth_create_failed")
                        raise IdentityError("계정 생성 서비스를 사용할 수 없습니다. 잠시 후 다시 시도해 주세요.",
                                            503, "IDENTITY_UNAVAILABLE") from None
                    except Exception:
                        raise IdentityError("계정 생성 결과를 확인 중입니다. 잠시 후 다시 시도해 주세요.",
                                            503, "SIGNUP_RECOVERY_PENDING") from None
                    if str(auth_user.email or "").casefold() != email.casefold():
                        raise IdentityError("가입 처리 계정을 검증할 수 없습니다. 관리자 확인이 필요합니다.",
                                            503, "SIGNUP_RECOVERY_PENDING")
            else:
                # A retry after an ambiguous timeout reuses only the UID reserved by this job.
                self.auth.update_user(candidate_uid, password=password, app=self.app)
            auth_user = self.auth.get_user(candidate_uid, app=self.app)
            if auth_user.disabled:
                raise IdentityError("가입 처리 계정이 비활성화되어 있습니다. 관리자 확인이 필요합니다.",
                                    503, "SIGNUP_AUTH_INVALID")
        except IdentityError as error:
            if error.code == "SIGNUP_AUTH_INVALID":
                self._cleanup_invalid_signup(job_id, request_id, candidate_uid, email, error.code)
            raise
        except Exception:
            raise IdentityError("계정 생성 결과를 확인할 수 없습니다. 잠시 후 다시 시도해 주세요.",
                                503, "SIGNUP_RECOVERY_PENDING") from None

        self._mark_auth_created(job_id, candidate_uid)
        try:
            return self._finalize_signup(job_id, request_id, applicant_key, approval_revision, candidate_uid)
        except IdentityError as error:
            if error.code in {"ENROLLMENT_NO_LONGER_VALID", "ENROLLMENT_DATA_CONFLICT", "SIGNUP_STATE_CONFLICT"}:
                self._cleanup_invalid_signup(job_id, request_id, candidate_uid, email, error.code)
            raise
        except Exception:
            # Leave the pre-recorded UID and auth_created task recoverable. Never
            # delete an account after an indeterminate Firestore commit outcome.
            raise IdentityError("가입 마무리 결과를 확인 중입니다. 잠시 후 신청 상태를 확인해 주세요.",
                                503, "SIGNUP_RECOVERY_PENDING") from None


def _mask_email(email):
    local, _, domain = email.partition("@")
    if not domain:
        return ""
    visible = local[:1] if len(local) < 3 else local[:2]
    return visible + "***@" + domain
