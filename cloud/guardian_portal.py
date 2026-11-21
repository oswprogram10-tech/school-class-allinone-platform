"""Teacher-approved, read-only guardian access for published learning summaries."""
import hashlib
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from .identity import IdentityError, _email_key, _timestamp


EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
SAFE_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")
WELLBEING_SUMMARIES = "guardianWellbeingSummaries"
WELLBEING_SUMMARY_LIMIT = 1000


def _now():
    return datetime.now(timezone.utc)


def _safe(value, label, limit, *, required=True):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value.strip()


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def _link_id(uid, class_id, student_id):
    raw = f"{uid}\0{class_id}\0{student_id}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class GuardianPortalService:
    """Own guardian registration, relationship approval, and explicitly shared records."""

    def __init__(self, identity, evaluation_materials):
        self.identity = identity
        self.db = identity.db
        self.evaluation_materials = evaluation_materials

    def _guardian_profile(self, uid, *, require_verified=True):
        mapping_ref = self.db.collection("uidMappings").document(uid)
        mapping = mapping_ref.get()
        row = mapping.to_dict() if mapping.exists else None
        if (not row or row.get("role") not in {"guardian", "teacher"} or row.get("active") is not True
                or (row.get("role") == "guardian" and row.get("app_user_id") != uid)):
            raise IdentityError("보호자 계정을 확인할 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        try:
            user = self.identity.auth.get_user(uid, app=self.identity.app)
        except Exception:
            raise IdentityError("보호자 계정을 확인할 수 없습니다.", 403, "ACCOUNT_INACTIVE") from None
        if user.disabled or (row.get("email_hash") and _email_key(user.email or "") != row.get("email_hash")):
            raise IdentityError("보호자 계정이 비활성화되었습니다.", 403, "ACCOUNT_INACTIVE")
        if require_verified and not user.email_verified:
            raise IdentityError("보호자 이메일 인증을 먼저 완료해 주세요.", 403, "EMAIL_VERIFICATION_REQUIRED")
        if row.get("role") == "teacher":
            teacher = self.identity._teacher_profile(uid)
            if _email_key(teacher.get("login", "")) != _email_key(user.email or ""):
                raise IdentityError("보호자 계정 이메일을 확인할 수 없습니다.", 403, "ACCOUNT_INACTIVE")
            return {"id": uid, "role": "guardian", "name": teacher.get("name", "보호자"),
                    "login": user.email or ""}
        return {"id": uid, "role": "guardian", "name": "보호자", "login": user.email or ""}

    def session(self, cookie):
        if not cookie:
            raise IdentityError("보호자 로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        try:
            claims = self.identity.auth.verify_session_cookie(cookie, check_revoked=True,
                                                               app=self.identity.app)
            uid = claims.get("uid")
            if not isinstance(uid, str) or not uid:
                raise IdentityError("보호자 로그인이 필요합니다.", 401, "AUTH_REQUIRED")
            return self._guardian_profile(uid)
        except IdentityError:
            raise
        except Exception:
            raise IdentityError("로그인이 만료되었습니다. 다시 로그인해 주세요.", 401, "AUTH_REQUIRED") from None

    def register(self, payload, remote_addr=""):
        name = _safe(payload.get("name"), "보호자 이름", 80)
        email = _safe(payload.get("email"), "이메일", 254).casefold()
        password = _safe(payload.get("password"), "비밀번호", 200)
        code = _safe(payload.get("invite_code"), "초대 코드", 128)
        if not EMAIL_RE.fullmatch(email):
            raise IdentityError("이메일 주소를 확인해 주세요.", 400, "INVALID_REQUEST")
        if len(password) < 12:
            raise IdentityError("비밀번호는 12자 이상으로 설정해 주세요.", 400, "WEAK_PASSWORD")

        self.identity._throttle(email, remote_addr)
        invite_ref = self.db.collection("guardianInvites").document(hashlib.sha256(code.encode("utf-8")).hexdigest())
        invite_snap = invite_ref.get()
        invite = invite_snap.to_dict() if invite_snap.exists else None
        expires = _timestamp(invite.get("expires_at")) if invite else None
        if (not invite or invite.get("status") != "issued" or invite.get("email_hash") != _email_key(email)
                or not isinstance(expires, (int, float)) or expires <= _now().timestamp()):
            self.identity._failed(email, remote_addr)
            raise IdentityError("초대 코드가 만료되었거나 이메일과 일치하지 않습니다.", 400, "INVITE_INVALID")

        account = self.identity._auth_request("signUp", {
            "email": email, "password": password, "returnSecureToken": True,
        })
        uid = account.get("localId")
        if not isinstance(uid, str) or not uid:
            raise IdentityError("보호자 계정을 만들지 못했습니다.", 503, "IDENTITY_UNAVAILABLE")

        class_id, student_id, teacher_id = invite.get("class_id"), invite.get("student_id"), invite.get("teacher_id")
        if not all(isinstance(value, str) and SAFE_ID_RE.fullmatch(value)
                   for value in (class_id, student_id, teacher_id)):
            try:
                self.identity.auth.delete_user(uid, app=self.identity.app)
            except Exception:
                pass
            raise IdentityError("초대 정보를 확인할 수 없습니다.", 400, "INVITE_INVALID")

        mapping_ref = self.db.collection("uidMappings").document(uid)
        link_ref = self.db.collection("guardianLinks").document(_link_id(uid, class_id, student_id))
        class_ref = self.db.collection("classes").document(class_id)
        student_ref = self.db.collection("students").document(student_id)
        membership_ref = self.db.collection("classMemberships").document(class_id + "__" + student_id)
        teacher_ref = self.db.collection("teachers").document(teacher_id)
        transaction = self.db.transaction()
        created_at = _now()

        @self.identity._transactional
        def redeem(tx):
            current_invite = invite_ref.get(transaction=tx)
            current_class = class_ref.get(transaction=tx)
            current_student = student_ref.get(transaction=tx)
            membership = membership_ref.get(transaction=tx)
            teacher = teacher_ref.get(transaction=tx)
            mapping = mapping_ref.get(transaction=tx)
            link = link_ref.get(transaction=tx)
            invite_row = current_invite.to_dict() if current_invite.exists else None
            class_row = current_class.to_dict() if current_class.exists else None
            student_row = current_student.to_dict() if current_student.exists else None
            member_row = membership.to_dict() if membership.exists else None
            teacher_row = teacher.to_dict() if teacher.exists else None
            owner_uid = teacher_row.get("uid") if teacher_row else None
            owner_mapping = (self.db.collection("uidMappings").document(owner_uid).get(transaction=tx)
                             if isinstance(owner_uid, str) and owner_uid else None)
            owner_mapping_row = owner_mapping.to_dict() if owner_mapping and owner_mapping.exists else None
            invite_expiry = _timestamp(invite_row.get("expires_at")) if invite_row else None
            link_row = link.to_dict() if link.exists else None
            if (not invite_row or invite_row.get("status") != "issued"
                    or invite_row.get("email_hash") != _email_key(email)
                    or not isinstance(invite_expiry, (int, float)) or invite_expiry <= created_at.timestamp()
                    or not class_row or class_row.get("active") is not True or class_row.get("owner_id") != teacher_id
                    or not student_row or student_row.get("active") is not True
                    or not member_row or member_row.get("active") is not True
                    or not teacher_row or teacher_row.get("active") is not True
                    or not owner_mapping_row or owner_mapping_row.get("role") != "teacher"
                    or owner_mapping_row.get("active") is not True or owner_mapping_row.get("app_user_id") != teacher_id
                    or mapping.exists
                    or (link_row and link_row.get("status") in {"pending", "active"})):
                raise IdentityError("초대 코드가 만료되었거나 현재 학급 연결을 확인할 수 없습니다.",
                                    409, "INVITE_INVALID")
            tx.create(mapping_ref, {"app_user_id": uid, "role": "guardian", "active": True,
                                    "email_hash": _email_key(email), "created_at": created_at})
            link_doc = {
                "id": link_ref.id, "guardian_uid": uid, "guardian_email": email,
                "guardian_name": name, "class_id": class_id, "student_id": student_id,
                "teacher_id": teacher_id, "status": "pending", "requested_at": created_at,
                "link_revision": uuid.uuid4().hex,
                "created_at": created_at, "updated_at": created_at,
            }
            if link.exists:
                tx.set(link_ref, link_doc)
            else:
                tx.create(link_ref, link_doc)
            tx.update(invite_ref, {"status": "redeemed", "redeemed_at": created_at,
                                   "redeemed_by": uid})
            tx.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
                "actor_id": teacher_id, "action": "guardian_link_requested",
                "target_type": "guardian_link", "target_id": link_ref.id,
                "details": {"class_id": class_id, "student_id": student_id},
                "created_at": created_at,
            })

        try:
            redeem(transaction)
        except Exception as error:
            try:
                saved_mapping = mapping_ref.get()
                saved_link = link_ref.get()
                saved_invite = invite_ref.get()
                saved_link_row = saved_link.to_dict() if saved_link.exists else None
                saved_invite_row = saved_invite.to_dict() if saved_invite.exists else None
                committed = bool(
                    saved_mapping.exists and (saved_mapping.to_dict() or {}).get("role") == "guardian"
                    and saved_link_row and saved_link_row.get("guardian_uid") == uid
                    and saved_link_row.get("status") == "pending"
                    and saved_invite_row and saved_invite_row.get("status") == "redeemed"
                    and saved_invite_row.get("redeemed_by") == uid
                )
            except Exception:
                raise IdentityError("가입 저장 상태를 확인할 수 없습니다. 잠시 뒤 보호자 포털에서 이메일로 로그인해 주세요.",
                                    503, "REGISTRATION_STATUS_UNCERTAIN") from None
            if not committed:
                try:
                    self.identity.auth.delete_user(uid, app=self.identity.app)
                except Exception:
                    pass
                if isinstance(error, IdentityError):
                    raise
                raise IdentityError("보호자 가입 정보를 안전하게 저장하지 못했습니다. 다시 시도해 주세요.",
                                    503, "IDENTITY_UNAVAILABLE") from None

        try:
            self.identity._auth_request("sendOobCode", {
                "requestType": "VERIFY_EMAIL", "idToken": account.get("idToken", ""),
            })
            verification_sent = True
        except IdentityError:
            verification_sent = False
        self.identity._success(email, remote_addr)
        return {
            "status": "pending_email_verification", "verification_email_sent": verification_sent,
            "message": ("인증 메일을 보냈습니다. 이메일 인증을 마친 뒤 보호자 화면에서 로그인해 주세요. 교사 승인 후 자녀 기록을 볼 수 있습니다."
                        if verification_sent else
                        "계정은 만들어졌지만 인증 메일 전송을 확인하지 못했습니다. 이메일 인증 화면에서 다시 보내 주세요."),
        }

    def login(self, payload, remote_addr=""):
        email = _safe(payload.get("email"), "이메일", 254).casefold()
        password = _safe(payload.get("password"), "비밀번호", 200)
        if not EMAIL_RE.fullmatch(email):
            raise IdentityError("이메일 또는 비밀번호를 확인해 주세요.", 401, "INVALID_CREDENTIALS")
        self.identity._throttle(email, remote_addr)
        try:
            account = self.identity._auth_request("signInWithPassword", {
                "email": email, "password": password, "returnSecureToken": True,
            })
            profile = self._guardian_profile(account.get("localId", ""))
            cookie = self.identity._new_session_cookie(account["idToken"])
            self.identity._success(email, remote_addr)
            return profile, cookie
        except IdentityError as error:
            if error.status in {401, 403}:
                self.identity._failed(email, remote_addr)
            raise

    def password_reset(self, payload, remote_addr=""):
        email = _safe(payload.get("email"), "이메일", 254).casefold()
        if not EMAIL_RE.fullmatch(email):
            raise IdentityError("이메일 주소를 확인해 주세요.", 400, "INVALID_REQUEST")
        self.identity._throttle(email, remote_addr)
        try:
            self.identity._auth_request("sendOobCode", {"requestType": "PASSWORD_RESET", "email": email})
        except IdentityError:
            # Same response whether or not Firebase knows the address.
            pass
        # A reset request is not a failed sign-in. Keep the existing login
        # failure count intact so this endpoint cannot clear a sign-in block.
        return {"status": "accepted", "message": "해당 계정이 있으면 비밀번호 재설정 안내를 보냈습니다."}

    def accept_invite(self, guardian, payload):
        code = _safe(payload.get("invite_code"), "초대 코드", 128)
        code_hash = hashlib.sha256(code.encode("utf-8")).hexdigest()
        invite_ref = self.db.collection("guardianInvites").document(code_hash)
        invite_snap = invite_ref.get()
        invite = invite_snap.to_dict() if invite_snap.exists else None
        expires = _timestamp(invite.get("expires_at")) if invite else None
        email_hash = _email_key(guardian.get("login", ""))
        if (not invite or invite.get("status") != "issued" or invite.get("email_hash") != email_hash
                or not isinstance(expires, (int, float)) or expires <= _now().timestamp()):
            raise IdentityError("초대 코드가 만료되었거나 현재 이메일과 일치하지 않습니다.", 400, "INVITE_INVALID")
        class_id, student_id, teacher_id = invite.get("class_id"), invite.get("student_id"), invite.get("teacher_id")
        if not all(isinstance(value, str) and SAFE_ID_RE.fullmatch(value)
                   for value in (class_id, student_id, teacher_id)):
            raise IdentityError("초대 정보를 확인할 수 없습니다.", 400, "INVITE_INVALID")
        link_ref = self.db.collection("guardianLinks").document(_link_id(guardian["id"], class_id, student_id))
        class_ref = self.db.collection("classes").document(class_id)
        student_ref = self.db.collection("students").document(student_id)
        member_ref = self.db.collection("classMemberships").document(class_id + "__" + student_id)
        teacher_ref = self.db.collection("teachers").document(teacher_id)
        mapping_ref = self.db.collection("uidMappings").document(guardian["id"])
        now = _now()
        transaction = self.db.transaction()

        @self.identity._transactional
        def redeem(tx):
            current_invite = invite_ref.get(transaction=tx)
            room = class_ref.get(transaction=tx)
            student = student_ref.get(transaction=tx)
            member = member_ref.get(transaction=tx)
            teacher = teacher_ref.get(transaction=tx)
            mapping = mapping_ref.get(transaction=tx)
            existing = link_ref.get(transaction=tx)
            invite_row = current_invite.to_dict() if current_invite.exists else None
            expires_at = _timestamp(invite_row.get("expires_at")) if invite_row else None
            teacher_row = teacher.to_dict() if teacher.exists else None
            owner_uid = teacher_row.get("uid") if teacher_row else None
            owner_mapping = (self.db.collection("uidMappings").document(owner_uid).get(transaction=tx)
                             if isinstance(owner_uid, str) and owner_uid else None)
            owner_mapping_row = owner_mapping.to_dict() if owner_mapping and owner_mapping.exists else None
            if (not invite_row or invite_row.get("status") != "issued"
                    or invite_row.get("email_hash") != email_hash
                    or not isinstance(expires_at, (int, float)) or expires_at <= now.timestamp()
                    or not room.exists or (room.to_dict() or {}).get("owner_id") != teacher_id
                    or (room.to_dict() or {}).get("active") is not True
                    or not student.exists or (student.to_dict() or {}).get("active") is not True
                    or not member.exists or (member.to_dict() or {}).get("active") is not True
                    or not teacher_row or teacher_row.get("active") is not True
                    or not owner_mapping_row or owner_mapping_row.get("role") != "teacher"
                    or owner_mapping_row.get("active") is not True or owner_mapping_row.get("app_user_id") != teacher_id
                    or not mapping.exists or (mapping.to_dict() or {}).get("role") not in {"guardian", "teacher"}
                    or (mapping.to_dict() or {}).get("active") is not True
                    or (existing.exists and (existing.to_dict() or {}).get("status") in {"pending", "active"})):
                raise IdentityError("초대 코드가 만료되었거나 현재 학급 연결을 확인할 수 없습니다.",
                                    409, "INVITE_INVALID")
            name = guardian.get("name") or "보호자"
            link_doc = {"id": link_ref.id, "guardian_uid": guardian["id"],
                        "guardian_email": guardian.get("login", ""), "guardian_name": name,
                        "class_id": class_id, "student_id": student_id, "teacher_id": teacher_id,
                        "status": "pending", "requested_at": now, "link_revision": uuid.uuid4().hex,
                        "created_at": now, "updated_at": now}
            if existing.exists:
                tx.set(link_ref, link_doc)
            else:
                tx.create(link_ref, link_doc)
            tx.update(invite_ref, {"status": "redeemed", "redeemed_at": now, "redeemed_by": guardian["id"]})
            tx.create(self.db.collection("auditLogs").document(uuid.uuid4().hex), {
                "actor_id": teacher_id, "action": "guardian_link_requested", "target_type": "guardian_link",
                "target_id": link_ref.id, "details": {"class_id": class_id, "student_id": student_id},
                "created_at": now,
            })

        redeem(transaction)
        return {"status": "pending_teacher_approval", "message": "자녀 연결을 요청했습니다. 담당 교사의 승인을 기다려 주세요."}

    def create_invite(self, actor, payload):
        teacher_id = self._teacher(actor)
        class_id = _safe(payload.get("class_id"), "학급", 128)
        student_id = _safe(payload.get("student_id"), "학생", 128)
        email = _safe(payload.get("email"), "보호자 이메일", 254).casefold()
        if not EMAIL_RE.fullmatch(email):
            raise IdentityError("이메일 주소를 확인해 주세요.", 400, "INVALID_REQUEST")
        uid = self._teacher_uid(teacher_id)
        room = self.identity.authorize_teacher_class(uid, class_id, "assign", roster=True)
        if room.get("owner_id") != teacher_id:
            raise IdentityError("보호자 연결 초대는 학급 담당 교사만 만들 수 있습니다.", 403, "ROSTER_OWNER_REQUIRED")
        self.identity.authorize_student_class(student_id, class_id)
        student_snap = self.db.collection("students").document(student_id).get()
        student = student_snap.to_dict() if student_snap.exists else None
        if not student or student.get("active") is not True:
            raise IdentityError("활성 학생을 찾을 수 없습니다.", 404, "NOT_FOUND")

        live_invites = self.db.collection("guardianInvites").where("class_id", "==", class_id).where("student_id", "==", student_id).where("email_hash", "==", _email_key(email)).stream()
        if any((snap.to_dict() or {}).get("status") == "issued"
               and (_timestamp((snap.to_dict() or {}).get("expires_at")) or 0) > _now().timestamp()
               for snap in live_invites):
            raise IdentityError("이 이메일에 사용할 수 있는 초대가 이미 발급되어 있습니다. 기존 코드를 전달해 주세요.",
                                409, "INVITE_EXISTS")

        for snap in self.db.collection("guardianLinks").where("class_id", "==", class_id).where("student_id", "==", student_id).stream():
            link = snap.to_dict() or {}
            if (link.get("guardian_email") == email and link.get("status") in {"pending", "active"}
                    and link.get("teacher_id") == teacher_id):
                raise IdentityError("이 이메일에는 이미 보호자 연결이 대기 중이거나 승인되어 있습니다.",
                                    409, "LINK_EXISTS")

        raw_code = secrets.token_urlsafe(24)
        now = _now()
        expires = now + timedelta(days=7)
        invite_ref = self.db.collection("guardianInvites").document(hashlib.sha256(raw_code.encode("utf-8")).hexdigest())
        invite_ref.create({
            "id": invite_ref.id, "class_id": class_id, "student_id": student_id,
            "teacher_id": teacher_id, "email_hash": _email_key(email),
            "status": "issued", "created_at": now, "expires_at": expires,
        })
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "guardian_invite_created", "target_type": "student",
            "target_id": student_id, "details": {"class_id": class_id, "invite_id": invite_ref.id},
            "created_at": now,
        })
        return {"invite_code": raw_code, "student_name": student.get("name", "학생"),
                "guardian_email": email, "expires_at": expires.isoformat()}

    def list_links(self, actor, class_id):
        teacher_id = self._teacher(actor)
        class_id = _safe(class_id, "학급", 128)
        uid = self._teacher_uid(teacher_id)
        room = self.identity.authorize_teacher_class(uid, class_id, "read", roster=True)
        if room.get("owner_id") != teacher_id:
            raise IdentityError("보호자 연결 관리는 학급 담당 교사만 할 수 있습니다.", 403, "ROSTER_OWNER_REQUIRED")
        rows = []
        for snap in self.db.collection("guardianLinks").where("class_id", "==", class_id).where("teacher_id", "==", teacher_id).stream():
            row = snap.to_dict() or {}
            student = self.db.collection("students").document(row.get("student_id", "")).get()
            student_row = student.to_dict() if student.exists else {}
            rows.append({"id": snap.id, "student_id": row.get("student_id"),
                         "student_name": student_row.get("name", "학생"),
                         "guardian_name": row.get("guardian_name", "보호자"),
                         "guardian_email": row.get("guardian_email", ""),
                         "status": row.get("status"),
                         "email_verified": self._email_is_verified(row.get("guardian_uid")),
                         "requested_at": _iso(row.get("requested_at")),
                         "updated_at": _iso(row.get("updated_at"))})
        rows.sort(key=lambda row: (row["status"] != "pending", row["student_name"], row["guardian_name"]))
        return rows

    def decide_link(self, actor, payload):
        teacher_id = self._teacher(actor)
        link_id = _safe(payload.get("link_id"), "보호자 연결", 64)
        action = payload.get("action")
        if action not in {"approve", "reject", "revoke"}:
            raise IdentityError("처리 방식을 확인해 주세요.", 400, "INVALID_REQUEST")
        if action == "approve" and payload.get("relationship_verified") is not True:
            raise IdentityError("학교에서 확인한 보호자 관계를 확인해 주세요.", 400, "RELATIONSHIP_CONFIRMATION_REQUIRED")
        ref = self.db.collection("guardianLinks").document(link_id)
        snap = ref.get()
        row = snap.to_dict() if snap.exists else None
        if not row or row.get("teacher_id") != teacher_id:
            raise IdentityError("보호자 연결을 찾을 수 없습니다.", 404, "NOT_FOUND")
        class_id, student_id = row.get("class_id"), row.get("student_id")
        uid = self._teacher_uid(teacher_id)
        room = self.identity.authorize_teacher_class(uid, class_id, "assign", roster=True)
        if room.get("owner_id") != teacher_id:
            raise IdentityError("보호자 연결 관리는 학급 담당 교사만 할 수 있습니다.", 403, "ROSTER_OWNER_REQUIRED")
        if action == "approve":
            if row.get("status") != "pending":
                raise IdentityError("승인 대기 중인 연결만 승인할 수 있습니다.", 409, "LINK_STATE_CHANGED")
            self.identity.authorize_student_class(student_id, class_id)
            self._guardian_profile(row.get("guardian_uid", ""))
            status = "active"
        elif action == "reject":
            if row.get("status") != "pending":
                raise IdentityError("승인 대기 중인 연결만 거절할 수 있습니다.", 409, "LINK_STATE_CHANGED")
            status = "rejected"
        else:
            if row.get("status") not in {"pending", "active"}:
                raise IdentityError("현재 상태에서는 연결을 취소할 수 없습니다.", 409, "LINK_STATE_CHANGED")
            status = "revoked"
        now = _now()
        transaction = self.db.transaction()
        class_ref = self.db.collection("classes").document(class_id)
        student_ref = self.db.collection("students").document(student_id)
        membership_ref = self.db.collection("classMemberships").document(class_id + "__" + student_id)
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)

        @self.identity._transactional
        def decide(tx):
            current = ref.get(transaction=tx)
            current_row = current.to_dict() if current.exists else None
            current_class = class_ref.get(transaction=tx)
            class_row = current_class.to_dict() if current_class.exists else None
            if (not current_row or current_row.get("teacher_id") != teacher_id
                    or current_row.get("status") != row.get("status")
                    or not class_row or class_row.get("active") is not True
                    or class_row.get("owner_id") != teacher_id):
                raise IdentityError("보호자 연결이나 학급 상태가 바뀌었습니다. 화면을 새로고침해 주세요.",
                                    409, "LINK_STATE_CHANGED")
            if action == "approve":
                current_student = student_ref.get(transaction=tx)
                current_member = membership_ref.get(transaction=tx)
                if (not current_student.exists or (current_student.to_dict() or {}).get("active") is not True
                        or not current_member.exists or (current_member.to_dict() or {}).get("active") is not True):
                    raise IdentityError("현재 학급에 속한 활성 학생만 연결할 수 있습니다.", 409, "LINK_STATE_CHANGED")
            tx.update(ref, {"status": status, "decided_by": teacher_id,
                            "decided_at": now, "updated_at": now,
                            **({"relationship_verified": True, "relationship_verified_by": teacher_id}
                               if action == "approve" else {})})
            tx.create(audit_ref, {
                "actor_id": teacher_id, "action": f"guardian_link_{status}",
                "target_type": "guardian_link", "target_id": link_id,
                "details": {"class_id": class_id, "student_id": student_id,
                            "relationship_verified": action == "approve"}, "created_at": now,
            })

        decide(transaction)
        return {"status": status, "message": {"active": "보호자 연결을 승인했습니다.",
                                                  "rejected": "보호자 연결 요청을 거절했습니다.",
                                                  "revoked": "보호자 연결을 해제했습니다."}[status]}

    def portfolio_for_teacher(self, actor, payload):
        teacher_id = self._teacher(actor)
        class_id = _safe(payload.get("class_id"), "학급", 128)
        student_id = _safe(payload.get("student_id"), "학생", 128)
        uid = self._teacher_uid(teacher_id)
        room = self.identity.authorize_teacher_class(uid, class_id, "read", roster=True)
        if room.get("owner_id") != teacher_id:
            raise IdentityError("보호자 공유 자료는 학급 담당 교사만 선택할 수 있습니다.", 403, "ROSTER_OWNER_REQUIRED")
        self.identity.authorize_student_class(student_id, class_id)
        return self.evaluation_materials.generate_growth_portfolio(actor, class_id, student_id)

    def publish_report(self, actor, payload):
        teacher_id = self._teacher(actor)
        class_id = _safe(payload.get("class_id"), "학급", 128)
        student_id = _safe(payload.get("student_id"), "학생", 128)
        summary = _safe(payload.get("summary"), "주간 요약", 1000)
        week_start, week_end = _safe(payload.get("week_start"), "시작일", 10), _safe(payload.get("week_end"), "종료일", 10)
        try:
            start_date, end_date = datetime.fromisoformat(week_start).date(), datetime.fromisoformat(week_end).date()
        except ValueError:
            raise IdentityError("주간 날짜를 확인해 주세요.", 400, "INVALID_REQUEST") from None
        if start_date.isoformat() != week_start or end_date.isoformat() != week_end or end_date < start_date or (end_date - start_date).days > 13:
            raise IdentityError("주간 날짜 범위는 최대 14일로 입력해 주세요.", 400, "INVALID_REQUEST")
        selected = payload.get("record_ids")
        if (not isinstance(selected, list) or len(selected) > 15
                or any(not isinstance(value, str) or len(value) > 150 for value in selected)):
            raise IdentityError("공유할 학습 기록을 확인해 주세요.", 400, "INVALID_REQUEST")
        if payload.get("confirmed") is not True:
            raise IdentityError("보호자에게 공유할 자료를 확인해 주세요.", 400, "CONFIRMATION_REQUIRED")

        uid = self._teacher_uid(teacher_id)
        room = self.identity.authorize_teacher_class(uid, class_id, "publish", roster=True)
        if room.get("owner_id") != teacher_id:
            raise IdentityError("주간 공유는 학급 담당 교사만 할 수 있습니다.", 403, "ROSTER_OWNER_REQUIRED")
        self.identity.authorize_student_class(student_id, class_id)
        link_id = _safe(payload.get("guardian_link_id"), "보호자 연결", 64)
        link_ref = self.db.collection("guardianLinks").document(link_id)
        link_snap = link_ref.get() if link_ref else None
        link = link_snap.to_dict() if link_snap and link_snap.exists else None
        if (not link or link.get("teacher_id") != teacher_id or link.get("status") != "active"
                or link.get("student_id") != student_id or link.get("class_id") != class_id):
            raise IdentityError("승인된 보호자 연결을 확인할 수 없습니다.", 409, "ACTIVE_LINK_REQUIRED")

        if len(set(selected)) != len(selected):
            raise IdentityError("같은 기록이 두 번 선택되었습니다.", 400, "INVALID_REQUEST")
        portfolio = self.evaluation_materials.generate_growth_portfolio(actor, class_id, student_id)
        allowed = {"work:" + str(item.get("item_id")) for item in portfolio.get("version_trajectories", [])}
        allowed |= {"observation:" + str(item.get("observation_id")) for item in portfolio.get("public_observations", [])}
        if not set(selected).issubset(allowed):
            raise IdentityError("선택한 기록 중 현재 공유할 수 없는 자료가 있습니다. 목록을 새로고침해 주세요.",
                                409, "RECORD_CHANGED")

        report_id, now = uuid.uuid4().hex, _now()
        report = {
            "id": report_id, "class_id": class_id, "student_id": student_id,
            "teacher_id": teacher_id, "guardian_uid": link.get("guardian_uid"),
            "guardian_link_id": link_id, "week_start": week_start, "week_end": week_end,
            "guardian_link_revision": link.get("link_revision"),
            "summary": summary, "record_ids": selected, "status": "published",
            "created_at": now, "updated_at": now,
        }
        self.db.collection("guardianReports").document(report_id).create(report)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "guardian_report_published", "target_type": "guardian_report",
            "target_id": report_id, "details": {"class_id": class_id, "student_id": student_id,
                                                  "selected_record_count": len(selected)},
            "created_at": now,
        })
        return {"status": "published", "report_id": report_id, "message": "선택한 보호자에게 주간 요약을 공유했습니다."}

    def list_reports(self, actor, class_id):
        teacher_id = self._teacher(actor)
        class_id = _safe(class_id, "학급", 128)
        uid = self._teacher_uid(teacher_id)
        room = self.identity.authorize_teacher_class(uid, class_id, "read", roster=True)
        if room.get("owner_id") != teacher_id:
            raise IdentityError("보호자 공유 관리는 학급 담당 교사만 할 수 있습니다.", 403, "ROSTER_OWNER_REQUIRED")
        rows = []
        for snap in self.db.collection("guardianReports").where("class_id", "==", class_id).where("teacher_id", "==", teacher_id).stream():
            report = snap.to_dict() or {}
            if report.get("status") != "published":
                continue
            link = self.db.collection("guardianLinks").document(report.get("guardian_link_id", "")).get()
            link_row = link.to_dict() if link.exists else None
            if (not link_row or link_row.get("status") != "active"
                    or report.get("guardian_link_revision") != link_row.get("link_revision")):
                continue
            student = self.db.collection("students").document(report.get("student_id", "")).get()
            student_row = student.to_dict() if student.exists else {}
            rows.append({"id": snap.id, "student_id": report.get("student_id"),
                         "student_name": student_row.get("name", "학생"),
                         "guardian_name": (link_row or {}).get("guardian_name", "보호자"),
                         "guardian_email": (link_row or {}).get("guardian_email", ""),
                         "week_start": report.get("week_start"), "week_end": report.get("week_end"),
                         "summary": report.get("summary", ""), "created_at": _iso(report.get("created_at"))})
        rows.sort(key=lambda row: row.get("week_end") or "", reverse=True)
        return rows

    def revoke_report(self, actor, payload):
        teacher_id = self._teacher(actor)
        report_id = _safe(payload.get("report_id"), "주간 요약", 64)
        ref = self.db.collection("guardianReports").document(report_id)
        snap = ref.get()
        report = snap.to_dict() if snap.exists else None
        if not report or report.get("teacher_id") != teacher_id:
            raise IdentityError("공유 자료를 찾을 수 없습니다.", 404, "NOT_FOUND")
        class_id = report.get("class_id")
        uid = self._teacher_uid(teacher_id)
        room = self.identity.authorize_teacher_class(uid, class_id, "publish", roster=True)
        if room.get("owner_id") != teacher_id:
            raise IdentityError("학급 담당 교사만 공유를 취소할 수 있습니다.", 403, "ROSTER_OWNER_REQUIRED")
        now = _now()
        ref.update({"status": "revoked", "revoked_at": now, "updated_at": now})
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "guardian_report_revoked", "target_type": "guardian_report",
            "target_id": report_id, "details": {"class_id": class_id, "student_id": report.get("student_id")},
            "created_at": now,
        })
        return {"status": "revoked", "message": "보호자에게 공유한 주간 요약을 숨겼습니다."}

    def publish_wellbeing_summary(self, actor, payload):
        """Share a teacher-authored wellbeing summary, never raw check-ins."""
        teacher_id = self._teacher(actor)
        class_id = _safe(payload.get("class_id"), "학급", 128)
        student_id = _safe(payload.get("student_id"), "학생", 128)
        summary = _safe(payload.get("summary"), "마음 지원 요약", WELLBEING_SUMMARY_LIMIT)
        period_start, period_end = (_safe(payload.get("period_start"), "시작일", 10),
                                    _safe(payload.get("period_end"), "종료일", 10))
        try:
            start_date = datetime.fromisoformat(period_start).date()
            end_date = datetime.fromisoformat(period_end).date()
        except ValueError:
            raise IdentityError("공유 기간을 확인해 주세요.", 400, "INVALID_REQUEST") from None
        if (start_date.isoformat() != period_start or end_date.isoformat() != period_end
                or end_date < start_date or (end_date - start_date).days > 30):
            raise IdentityError("공유 기간은 최대 31일로 입력해 주세요.", 400, "INVALID_REQUEST")
        if payload.get("confirmed") is not True:
            raise IdentityError("보호자에게 공유할 요약을 확인해 주세요.", 400, "CONFIRMATION_REQUIRED")

        uid = self._teacher_uid(teacher_id)
        room = self.identity.authorize_teacher_class(uid, class_id, "publish", roster=True)
        if room.get("owner_id") != teacher_id:
            raise IdentityError("마음 지원 요약은 학급 담당 교사만 공유할 수 있습니다.",
                                403, "ROSTER_OWNER_REQUIRED")
        self.identity.authorize_student_class(student_id, class_id)
        link_id = _safe(payload.get("guardian_link_id"), "보호자 연결", 64)
        link_ref = self.db.collection("guardianLinks").document(link_id)
        link_snap = link_ref.get()
        link = link_snap.to_dict() if link_snap.exists else None
        if (not link or link.get("teacher_id") != teacher_id or link.get("status") != "active"
                or link.get("student_id") != student_id or link.get("class_id") != class_id):
            raise IdentityError("승인된 보호자 연결을 확인할 수 없습니다.", 409, "ACTIVE_LINK_REQUIRED")

        summary_id, now = uuid.uuid4().hex, _now()
        self.db.collection(WELLBEING_SUMMARIES).document(summary_id).create({
            "id": summary_id, "class_id": class_id, "student_id": student_id,
            "teacher_id": teacher_id, "guardian_uid": link.get("guardian_uid"),
            "guardian_link_id": link_id,
            "guardian_link_revision": link.get("link_revision"),
            "period_start": period_start, "period_end": period_end,
            "summary": summary, "status": "published",
            "created_at": now, "updated_at": now,
        })
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "guardian_wellbeing_summary_published",
            "target_type": "guardian_wellbeing_summary", "target_id": summary_id,
            "details": {"class_id": class_id, "student_id": student_id,
                        "period_start": period_start, "period_end": period_end},
            "created_at": now,
        })
        return {"status": "published", "summary_id": summary_id,
                "message": "선생님이 작성한 마음 지원 요약을 보호자에게 공유했습니다."}

    def list_wellbeing_summaries(self, actor, class_id):
        teacher_id = self._teacher(actor)
        class_id = _safe(class_id, "학급", 128)
        uid = self._teacher_uid(teacher_id)
        room = self.identity.authorize_teacher_class(uid, class_id, "read", roster=True)
        if room.get("owner_id") != teacher_id:
            raise IdentityError("마음 지원 요약 관리는 학급 담당 교사만 할 수 있습니다.",
                                403, "ROSTER_OWNER_REQUIRED")
        rows = []
        for snap in self.db.collection(WELLBEING_SUMMARIES).where(
                "class_id", "==", class_id).where("teacher_id", "==", teacher_id).stream():
            row = snap.to_dict() or {}
            if row.get("status") != "published":
                continue
            link = self.db.collection("guardianLinks").document(
                row.get("guardian_link_id", "")).get()
            link_row = link.to_dict() if link.exists else None
            if (not link_row or link_row.get("status") != "active"
                    or row.get("guardian_link_revision") != link_row.get("link_revision")):
                continue
            student = self.db.collection("students").document(row.get("student_id", "")).get()
            student_row = student.to_dict() if student.exists else {}
            rows.append({
                "id": snap.id, "student_id": row.get("student_id"),
                "student_name": student_row.get("name", "학생"),
                "guardian_name": link_row.get("guardian_name", "보호자"),
                "guardian_email": link_row.get("guardian_email", ""),
                "period_start": row.get("period_start"), "period_end": row.get("period_end"),
                "summary": row.get("summary", ""),
                "created_at": _iso(row.get("created_at")),
            })
        rows.sort(key=lambda row: str(row.get("period_end") or ""), reverse=True)
        return rows

    def revoke_wellbeing_summary(self, actor, payload):
        teacher_id = self._teacher(actor)
        summary_id = _safe(payload.get("summary_id"), "마음 지원 요약", 64)
        ref = self.db.collection(WELLBEING_SUMMARIES).document(summary_id)
        snap = ref.get()
        row = snap.to_dict() if snap.exists else None
        if not row or row.get("teacher_id") != teacher_id:
            raise IdentityError("공유한 마음 지원 요약을 찾을 수 없습니다.", 404, "NOT_FOUND")
        class_id = row.get("class_id")
        uid = self._teacher_uid(teacher_id)
        room = self.identity.authorize_teacher_class(uid, class_id, "publish", roster=True)
        if room.get("owner_id") != teacher_id:
            raise IdentityError("학급 담당 교사만 공유를 취소할 수 있습니다.",
                                403, "ROSTER_OWNER_REQUIRED")
        now = _now()
        ref.update({"status": "revoked", "revoked_at": now, "updated_at": now})
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": teacher_id, "action": "guardian_wellbeing_summary_revoked",
            "target_type": "guardian_wellbeing_summary", "target_id": summary_id,
            "details": {"class_id": class_id, "student_id": row.get("student_id")},
            "created_at": now,
        })
        return {"status": "revoked", "message": "보호자에게 공유한 마음 지원 요약을 숨겼습니다."}

    def _teacher(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        return actor["id"]

    def _teacher_uid(self, teacher_id):
        snap = self.db.collection("teachers").document(teacher_id).get()
        profile = snap.to_dict() if snap.exists else None
        if not profile or profile.get("active") is not True or not isinstance(profile.get("uid"), str):
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return profile["uid"]

    def _email_is_verified(self, uid):
        try:
            return self.identity.auth.get_user(uid, app=self.identity.app).email_verified is True
        except Exception:
            return False

    def _shared_records(self, report, teacher_id, portfolio=None):
        if portfolio is None:
            portfolio = self.evaluation_materials.generate_growth_portfolio(
                {"role": "teacher", "id": teacher_id}, report["class_id"], report["student_id"])
        selected = set(report.get("record_ids", []))
        result = []
        for item in portfolio.get("version_trajectories", []):
            key = "work:" + str(item.get("item_id"))
            if key in selected:
                result.append({"id": key, "type": "work", "title": str(item.get("assignment_title") or "학습 기록")[:120],
                               "subject": str(item.get("subject") or "")[:80],
                               "content": str(item.get("excerpt") or "")[:120],
                               "created_at": item.get("created_at")})
        for item in portfolio.get("public_observations", []):
            key = "observation:" + str(item.get("observation_id"))
            if key in selected:
                result.append({"id": key, "type": "observation", "title": "교사가 고른 관찰 기록",
                               "content": str(item.get("content") or "")[:300],
                               "created_at": item.get("observed_at") or item.get("created_at")})
        return result

    def _owner_ready(self, row, class_row):
        """Revalidate the owning class, teacher account, and school policy.

        The check runs for one guardian link at a time. A missing policy or a
        deactivated owner hides only that class; sibling classes stay visible.
        """
        class_id, teacher_id = row.get("class_id"), row.get("teacher_id")
        if (not isinstance(class_id, str) or not isinstance(teacher_id, str)
                or not class_row or class_row.get("active") is not True
                or class_row.get("owner_id") != teacher_id):
            return False
        teacher_snap = self.db.collection("teachers").document(teacher_id).get()
        teacher = teacher_snap.to_dict() if teacher_snap.exists else None
        if (not teacher or teacher.get("active") is not True
                or not isinstance(teacher.get("uid"), str)):
            return False
        mapping_snap = self.db.collection("uidMappings").document(teacher["uid"]).get()
        mapping = mapping_snap.to_dict() if mapping_snap.exists else None
        if (not mapping or mapping.get("role") != "teacher"
                or mapping.get("active") is not True
                or mapping.get("app_user_id") != teacher_id):
            return False
        settings = getattr(self.identity, "settings", None)
        if getattr(settings, "onboarding_required", False):
            from .account_setup import AccountSetupService
            try:
                AccountSetupService(self.identity).require_owners([teacher_id])
            except IdentityError:
                return False
        return True

    def home(self, guardian):
        links = []
        found_name = ""
        for snap in self.db.collection("guardianLinks").where("guardian_uid", "==", guardian["id"]).stream():
            row = snap.to_dict() or {}
            if not found_name:
                found_name = str(row.get("guardian_name") or "").strip()
            if row.get("status") not in {"pending", "active"}:
                continue
            class_snap = self.db.collection("classes").document(row.get("class_id", "")).get()
            student_snap = self.db.collection("students").document(row.get("student_id", "")).get()
            membership = self.db.collection("classMemberships").document(
                str(row.get("class_id", "")) + "__" + str(row.get("student_id", ""))).get()
            class_row = class_snap.to_dict() if class_snap.exists else None
            student = student_snap.to_dict() if student_snap.exists else None
            member = membership.to_dict() if membership.exists else None
            if (not class_row or class_row.get("active") is not True
                    or class_row.get("owner_id") != row.get("teacher_id") or not student
                    or student.get("active") is not True or not member or member.get("active") is not True
                    or not self._owner_ready(row, class_row)):
                continue
            link = {"id": snap.id, "class_id": row["class_id"], "student_id": row["student_id"],
                    "class_name": class_row.get("name", "학급"), "student_name": student.get("name", "학생"),
                    "status": row.get("status"), "reports": []}
            if row.get("status") == "active":
                report_snaps = list(self.db.collection("guardianReports").where("guardian_link_id", "==", snap.id).stream())
                eligible_reports = []
                for report_snap in report_snaps:
                    report = report_snap.to_dict() or {}
                    if (report.get("status") == "published"
                            and report.get("guardian_uid") == guardian["id"]
                            and report.get("guardian_link_revision") == row.get("link_revision")):
                        eligible_reports.append((report_snap, report))
                eligible_reports.sort(key=lambda item: str(item[1].get("week_end") or ""), reverse=True)
                portfolio = None
                for report_snap, report in eligible_reports[:12]:
                    if portfolio is None:
                        portfolio = self.evaluation_materials.generate_growth_portfolio(
                            {"role": "teacher", "id": row["teacher_id"]}, row["class_id"], row["student_id"])
                    shared = self._shared_records(report, row["teacher_id"], portfolio)
                    link["reports"].append({
                        "id": report_snap.id, "week_start": report.get("week_start"),
                        "week_end": report.get("week_end"), "summary": str(report.get("summary") or "")[:1000],
                        "created_at": _iso(report.get("created_at")), "records": shared,
                    })
                link["reports"].sort(key=lambda item: item.get("week_end") or "", reverse=True)
                wellbeing = []
                for summary_snap in self.db.collection(WELLBEING_SUMMARIES).where(
                        "guardian_link_id", "==", snap.id).stream():
                    summary = summary_snap.to_dict() or {}
                    if (summary.get("status") == "published"
                            and summary.get("guardian_uid") == guardian["id"]
                            and summary.get("guardian_link_revision") == row.get("link_revision")):
                        wellbeing.append({
                            "id": summary_snap.id,
                            "period_start": summary.get("period_start"),
                            "period_end": summary.get("period_end"),
                            "summary": str(summary.get("summary") or "")[:WELLBEING_SUMMARY_LIMIT],
                            "created_at": _iso(summary.get("created_at")),
                        })
                wellbeing.sort(key=lambda item: str(item.get("period_end") or ""), reverse=True)
                link["wellbeing_summaries"] = wellbeing[:6]
            links.append(link)
        links.sort(key=lambda item: (item["status"] != "active", item["student_name"], item["class_name"]))
        return {"guardian": {"name": found_name or guardian.get("name", "보호자"), "email": guardian.get("login", "")},
                "links": links}
