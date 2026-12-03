"""Firebase-backed identity for the cloud transition; never opens the legacy SQLite DB."""
import base64
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

from .picture_password import (
    CATALOG_VERSION,
    SEQUENCE_LENGTH,
    PicturePasswordError,
    normalize_sequence as _picture_sequence,
    secret as _picture_secret,
)


class IdentityError(Exception):
    def __init__(self, message, status=400, code="IDENTITY_ERROR"):
        super().__init__(message)
        self.status = status
        self.code = code


SESSION_COOKIE = "__session"
SESSION_SECONDS = 8 * 60 * 60
MAX_SECRET_LENGTH = 200
PBKDF2_ROUNDS = 210_000  # Matches the existing SQLite credential format.

# 3-c-1 measurement: how long the per-request session check takes.
# One line per call, and only on Cloud Run (K_SERVICE is set there); silent in tests and on the classroom PC.
_SESSION_TIMING = logging.getLogger("thinkgrow.session_timing")
if os.environ.get("K_SERVICE") and not _SESSION_TIMING.handlers:
    _timing_handler = logging.StreamHandler(sys.stdout)
    _timing_handler.setFormatter(logging.Formatter("%(message)s"))
    _SESSION_TIMING.addHandler(_timing_handler)
    _SESSION_TIMING.setLevel(logging.INFO)
    _SESSION_TIMING.propagate = False


def _log_session_timing(started, marks, profile):
    """Durations and the role only: no cookie, uid, name or error text."""
    try:
        ended = time.monotonic()
        verified = marks.get("verified")
        role = profile.get("role") if isinstance(profile, dict) else None
        _SESSION_TIMING.info(
            "session_check total_ms=%d verify_ms=%d lookup_ms=%d role=%s ok=%d",
            round((ended - started) * 1000),
            round(((verified if verified is not None else ended) - started) * 1000),
            round((ended - verified) * 1000) if verified is not None else 0,
            role if role in ("teacher", "student", "school_admin") else "none",
            1 if profile is not None else 0)
    except Exception:
        pass


def _field(value, name, limit, required=True):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise IdentityError(f"{name}을(를) 확인해 주세요.")
    return value.strip()


def _password_hash(secret, salt):
    return hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ROUNDS).hex()


def _email_key(email):
    return hashlib.sha256(email.strip().casefold().encode("utf-8")).hexdigest()


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _timestamp(value):
    if hasattr(value, "timestamp"):
        return value.timestamp()
    if isinstance(value, datetime):
        return value.replace(tzinfo=value.tzinfo or timezone.utc).timestamp()
    return value if isinstance(value, (int, float)) else None


def grant_is_active(grant, now_ts=None):
    """True only for a live co-teacher grant: not revoked, not expired, accepted.

    Grants written before invitations existed carry no ``status`` and count as active.
    """
    if not isinstance(grant, dict) or not grant:
        return False
    if grant.get("revoked") is True:
        return False
    if grant.get("status", "active") != "active":
        return False
    expires = _timestamp(grant.get("expires_at"))
    now_ts = time.time() if now_ts is None else now_ts
    return expires is None or expires > now_ts


class IdentityService:
    """Keep credentials server-side and derive roles from Firestore, never request fields."""

    def __init__(self, settings):
        self.settings = settings
        self._attempts = {}
        self._attempt_lock = threading.Lock()
        try:
            import firebase_admin
            from firebase_admin import credentials, firestore
        except ImportError as error:
            raise IdentityError("서버 인증 구성 요소가 설치되지 않았습니다.", 503, "IDENTITY_NOT_CONFIGURED") from error

        try:
            self.app = firebase_admin.get_app()
            if self.app.project_id != settings.project_id:
                raise IdentityError("Firebase 프로젝트 설정이 일치하지 않습니다.", 503, "IDENTITY_NOT_CONFIGURED")
        except ValueError:
            options = {"projectId": settings.project_id}
            if settings.mode == "emulator":
                # A throw-away signer lets the Auth emulator exercise custom-token flows.
                # It is generated in memory, never written to disk, and is forbidden in cloud mode.
                from cryptography.hazmat.primitives import serialization
                from cryptography.hazmat.primitives.asymmetric import rsa
                private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
                pem = private_key.private_bytes(serialization.Encoding.PEM,
                                                serialization.PrivateFormat.PKCS8,
                                                serialization.NoEncryption()).decode("ascii")
                fake_account = {
                    "type": "service_account", "project_id": settings.project_id,
                    "private_key_id": "local-emulator-only", "private_key": pem,
                    "client_email": f"emulator-admin@{settings.project_id}.iam.gserviceaccount.com",
                    "client_id": "0", "token_uri": "http://127.0.0.1/token",
                }
                self.app = firebase_admin.initialize_app(credentials.Certificate(fake_account), options=options)
            else:
                # Cloud Run uses its attached service identity through Application Default Credentials.
                self.app = firebase_admin.initialize_app(options=options)
        self.firestore = firestore
        self.db = firestore.client(app=self.app)
        self.auth = __import__("firebase_admin.auth", fromlist=["auth"])

    def _auth_base(self):
        if self.settings.mode == "emulator":
            return "http://" + self.settings.auth_emulator_host + "/identitytoolkit.googleapis.com/v1"
        return "https://identitytoolkit.googleapis.com/v1"

    def _web_key(self):
        key = "demo-local-only" if self.settings.mode == "emulator" else self.settings.firebase_web_api_key
        if not key:
            raise IdentityError("Firebase 웹 앱 설정이 아직 완료되지 않았습니다.", 503, "IDENTITY_NOT_CONFIGURED")
        return key

    def _auth_request(self, action, payload):
        url = self._auth_base() + "/accounts:" + action + "?key=" + urllib.parse.quote(self._web_key(), safe="")
        request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
                                        headers={"Content-Type": "application/json"}, method="POST")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}) if self.settings.mode == "emulator"
                                             else urllib.request.ProxyHandler())
        try:
            with opener.open(request, timeout=12) as response:
                return json.loads(response.read(64 * 1024))
        except urllib.error.HTTPError as error:
            try:
                message = json.loads(error.read(16 * 1024)).get("error", {}).get("message", "")
            except (ValueError, AttributeError):
                message = ""
            if message in {"EMAIL_EXISTS", "EMAIL_ALREADY_EXISTS"}:
                raise IdentityError("이미 등록된 이메일입니다.", 409, "ACCOUNT_EXISTS") from None
            if message in {"INVALID_LOGIN_CREDENTIALS", "EMAIL_NOT_FOUND", "INVALID_PASSWORD", "USER_DISABLED"}:
                raise IdentityError("로그인 정보가 일치하지 않습니다.", 401, "INVALID_CREDENTIALS") from None
            if message == "TOO_MANY_ATTEMPTS_TRY_LATER":
                raise IdentityError("잠시 후 다시 시도해 주세요.", 429, "RATE_LIMITED") from None
            if message in {"OPERATION_NOT_ALLOWED", "CONFIGURATION_NOT_FOUND"}:
                raise IdentityError("Firebase 이메일·비밀번호 로그인이 아직 활성화되지 않았습니다.", 503, "IDENTITY_NOT_CONFIGURED") from None
            raise IdentityError("Firebase 인증 요청을 완료하지 못했습니다.", 503, "IDENTITY_UNAVAILABLE") from None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            raise IdentityError("Firebase 인증 서비스에 연결하지 못했습니다.", 503, "IDENTITY_UNAVAILABLE") from None

    def _throttle(self, login, remote_addr):
        # Hash identifiers rather than retaining raw email/student codes in memory.
        key = _digest((login.casefold() + "\0" + (remote_addr or "unknown"))[:300])
        now = time.monotonic()
        with self._attempt_lock:
            failures, blocked_until = self._attempts.get(key, (0, 0.0))
            if blocked_until > now:
                raise IdentityError("잠시 후 다시 시도해 주세요.", 429, "RATE_LIMITED")
            self._attempts[key] = (failures, now)

    def _failed(self, login, remote_addr):
        key = _digest((login.casefold() + "\0" + (remote_addr or "unknown"))[:300])
        now = time.monotonic()
        with self._attempt_lock:
            failures, _ = self._attempts.get(key, (0, 0.0))
            failures += 1
            self._attempts[key] = (failures, now + 300 if failures >= 5 else now)

    def _success(self, login, remote_addr):
        key = _digest((login.casefold() + "\0" + (remote_addr or "unknown"))[:300])
        with self._attempt_lock:
            self._attempts.pop(key, None)

    def _teacher_profile(self, uid):
        mapping_ref = self.db.collection("uidMappings").document(uid)
        mapping = mapping_ref.get()
        if not mapping.exists:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        data = mapping.to_dict() or {}
        if data.get("role") != "teacher" or data.get("active") is not True:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        app_user_id = data.get("app_user_id")
        if not isinstance(app_user_id, str) or not app_user_id:
            raise IdentityError("교사 계정 연결을 확인할 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        user_ref = self.db.collection("teachers").document(app_user_id)
        user = user_ref.get()
        profile = user.to_dict() if user.exists else None
        if not profile or profile.get("active") is not True or profile.get("uid") != uid:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        result = {"id": app_user_id, "role": "teacher", "name": profile["name"],
                  "login": profile["email"]}

        # Stage 4: Authoritative school membership lookup from schoolMemberships/{teacher_id}
        membership_ref = self.db.collection("schoolMemberships").document(app_user_id)
        membership_snap = membership_ref.get()
        membership = membership_snap.to_dict() if membership_snap.exists else None

        if membership and membership.get("state") == "active":
            school_id = membership.get("school_id")
            if not isinstance(school_id, str) or not school_id.strip():
                raise IdentityError("교사의 학교 소속 정보를 확인할 수 없습니다.", 503,
                                    "SCHOOL_MEMBERSHIP_UNAVAILABLE")
            school_snap = self.db.collection("schools").document(school_id).get()
            school_data = school_snap.to_dict() if school_snap.exists else None
            school_name = school_data.get("name") if school_data else None
            if not isinstance(school_name, str) or not school_name.strip():
                raise IdentityError("교사의 학교 소속 정보를 확인할 수 없습니다.", 503,
                                    "SCHOOL_MEMBERSHIP_UNAVAILABLE")
            result["school_id"] = school_id
            result["school_name"] = school_name
            result["membership_status"] = "active"
        elif membership and membership.get("state"):
            result["school_id"] = None
            result["school_name"] = None
            result["membership_status"] = membership.get("state")
        else:
            result["school_id"] = None
            result["school_name"] = None
            result["membership_status"] = "legacy_unassigned"

        return result

    def _school_admin_profile(self, uid):
        """Resolve a distinct school-unit administrator role.

        This role is deliberately separate from teacher, student, guardian, and
        platform-operator roles. The authoritative link is
        ``schoolAdminMemberships/{admin_id}``; a teacher membership is never
        reused for school-wide access.
        """
        mapping_ref = self.db.collection("uidMappings").document(uid)
        mapping = mapping_ref.get()
        data = mapping.to_dict() if mapping.exists else None
        if not data or data.get("role") != "school_admin" or data.get("active") is not True:
            raise IdentityError("활성 학교 관리자 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        admin_id = data.get("app_user_id")
        if not isinstance(admin_id, str) or not admin_id:
            raise IdentityError("학교 관리자 계정 연결을 확인할 수 없습니다.", 403,
                                "ACCOUNT_INACTIVE")
        membership_snap = self.db.collection("schoolAdminMemberships").document(admin_id).get()
        membership = membership_snap.to_dict() if membership_snap.exists else None
        if (not membership or membership.get("uid") != uid
                or membership.get("state") != "active"):
            raise IdentityError("활성 학교 관리자 소속을 확인할 수 없습니다.", 403,
                                "ACCOUNT_INACTIVE")
        school_id = membership.get("school_id")
        if not isinstance(school_id, str) or not school_id.strip():
            raise IdentityError("학교 관리자 소속 학교를 확인할 수 없습니다.", 503,
                                "SCHOOL_MEMBERSHIP_UNAVAILABLE")
        school_snap = self.db.collection("schools").document(school_id).get()
        school = school_snap.to_dict() if school_snap.exists else None
        if not school or school.get("status") != "active":
            raise IdentityError("활성 학교 정보를 확인할 수 없습니다.", 503,
                                "SCHOOL_MEMBERSHIP_UNAVAILABLE")
        return {
            "id": admin_id,
            "role": "school_admin",
            "name": membership.get("display_name") or "학교 관리자",
            "login": membership.get("email") or "",
            "school_id": school_id,
            "school_name": school.get("name") or "",
            "membership_status": "active",
        }

    def _student_profile(self, student_id):
        student_ref = self.db.collection("students").document(student_id)
        student_snap = student_ref.get()
        student = student_snap.to_dict() if student_snap.exists else None
        if not student or student.get("active") is not True:
            raise IdentityError("로그인 정보가 일치하지 않습니다.", 401, "INVALID_CREDENTIALS")
        memberships = self.db.collection("classMemberships").where("student_id", "==", student_id).stream()
        active_membership = False
        for member in memberships:
            row = member.to_dict() or {}
            if row.get("active") is not True or not isinstance(row.get("class_id"), str):
                continue
            room = self.db.collection("classes").document(row["class_id"]).get()
            if room.exists and (room.to_dict() or {}).get("active") is True:
                active_membership = True
                break
        if not active_membership:
            raise IdentityError("현재 학급의 학생 계정이 아닙니다.", 403, "ACCOUNT_INACTIVE")
        uid = student.get("uid") or student_id
        if not isinstance(uid, str) or not uid or len(uid) > 128:
            raise IdentityError("학생 계정 연결을 확인할 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        mapping_ref = self.db.collection("uidMappings").document(uid)
        mapping = mapping_ref.get()
        if mapping.exists:
            mapped = mapping.to_dict() or {}
            if mapped.get("role") != "student" or mapped.get("active") is not True or mapped.get("app_user_id") != student_id:
                raise IdentityError("학생 계정 연결을 확인할 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        else:
            mapping_ref.set({"app_user_id": student_id, "role": "student", "active": True,
                             "created_at": datetime.now(timezone.utc)})
        if not student.get("uid"):
            student_ref.update({"uid": uid})
        try:
            auth_user = self.auth.get_user(uid, app=self.app)
        except self.auth.UserNotFoundError:
            auth_user = self.auth.create_user(uid=uid, app=self.app)
        if auth_user.disabled:
            raise IdentityError("학생 로그인이 정지되었습니다.", 403, "ACCOUNT_INACTIVE")
        return {"id": student_id, "role": "student", "name": student.get("name", "학생"), "login": student.get("login", "")}, uid

    def authorize_teacher_class(self, uid, class_id, action="read", subject=None, roster=False):
        """Server-side class gate shared by phase-3 assessment APIs."""
        teacher = self._teacher_profile(uid)
        if not isinstance(class_id, str) or not class_id or action not in {"read", "assign", "grade", "publish", "export", "analyze", "game", "vote"}:
            raise IdentityError("학급 또는 작업 권한을 확인해 주세요.", 403, "CLASS_ACCESS_DENIED")
        room_ref = self.db.collection("classes").document(class_id)
        room_snap = room_ref.get()
        room = room_snap.to_dict() if room_snap.exists else None
        if not room or room.get("active") is not True:
            raise IdentityError("활성 학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        self._require_school_decision(room)
        if room.get("owner_id") == teacher["id"]:
            return room
        grant_ref = self.db.collection("classTeacherGrants").document(class_id + "__" + teacher["id"])
        grant_snap = grant_ref.get()
        grant = grant_snap.to_dict() if grant_snap.exists else None
        subjects = grant.get("subjects", []) if grant else []
        actions = grant.get("actions", []) if grant else []
        if (not grant_is_active(grant)
                or not isinstance(actions, list) or action not in actions
                or not isinstance(subjects, list) or (subjects and not roster and subject not in subjects)):
            raise IdentityError("이 학급 또는 작업의 권한이 없거나 종료되었습니다.", 403, "CLASS_ACCESS_DENIED")
        return room

    def authorize_student_class(self, student_id, class_id):
        """Require a live student record, UID mapping, class, and exact membership."""
        profile, _ = self._student_profile(student_id)
        if not isinstance(class_id, str) or not class_id:
            raise IdentityError("학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        member_ref = self.db.collection("classMemberships").document(class_id + "__" + student_id)
        member = member_ref.get()
        room = self.db.collection("classes").document(class_id).get()
        if (not member.exists or (member.to_dict() or {}).get("active") is not True
                or not room.exists or (room.to_dict() or {}).get("active") is not True):
            raise IdentityError("현재 학급의 학생 계정이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
        self._require_school_decision(room.to_dict())
        return profile

    def _require_school_decision(self, room):
        if self.settings.onboarding_required:
            # A co-teacher's own approval cannot override the class owner's withdrawal.
            from .account_setup import AccountSetupService
            AccountSetupService(self).require_owners([room.get("owner_id")])

    def _new_session_cookie(self, id_token):
        try:
            return self.auth.create_session_cookie(id_token, expires_in=timedelta(seconds=SESSION_SECONDS), app=self.app)
        except Exception:
            raise IdentityError("인증 세션을 안전하게 만들지 못했습니다.", 503, "IDENTITY_UNAVAILABLE") from None

    def _student_token_session(self, profile, uid):
        try:
            custom_token = self.auth.create_custom_token(uid, {"role": "student"}, app=self.app)
            if isinstance(custom_token, bytes):
                custom_token = custom_token.decode("utf-8")
            identity = self._auth_request("signInWithCustomToken", {"token": custom_token, "returnSecureToken": True})
            cookie = self._new_session_cookie(identity["idToken"])
            return profile, cookie
        except IdentityError:
            raise
        except Exception:
            raise IdentityError("학생 입장을 완료하지 못했습니다.", 503, "IDENTITY_UNAVAILABLE") from None

    def _teacher_register(self, payload):
        if self.settings.teacher_signup_mode == "school_approval":
            from .school_enrollment import SchoolEnrollmentService
            return SchoolEnrollmentService(self).complete_registration(payload)
        name = _field(payload.get("name"), "이름", 80)
        email = _field(payload.get("login"), "이메일", 254).casefold()
        password = _field(payload.get("password"), "비밀번호", MAX_SECRET_LENGTH)
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
            raise IdentityError("이메일 주소를 확인해 주세요.")
        if len(password) < 12:
            raise IdentityError("비밀번호는 12자 이상으로 설정해 주세요.")
        if self.settings.mode == "cloud":
            invite = self.settings.teacher_signup_invite
            provided = payload.get("signup_invite", "")
            if not invite or not isinstance(provided, str) or not hmac.compare_digest(invite, provided):
                raise IdentityError("교사 가입은 학교에서 받은 초대 코드가 필요합니다.", 403, "INVITE_REQUIRED")
        self._web_key()
        account = self._auth_request("signUp", {"email": email, "password": password, "returnSecureToken": True})
        uid = account.get("localId")
        if not isinstance(uid, str) or not uid:
            raise IdentityError("교사 계정을 만들지 못했습니다.", 503, "IDENTITY_UNAVAILABLE")
        app_user_id = uuid.uuid4().hex
        recovery_code = secrets.token_urlsafe(24)
        salt = secrets.token_hex(16)
        created_at = datetime.now(timezone.utc)
        try:
            mapping_ref = self.db.collection("uidMappings").document(uid)
            teacher_ref = self.db.collection("teachers").document(app_user_id)
            email_ref = self.db.collection("teacherEmails").document(_email_key(email))
            recovery_ref = self.db.collection("teacherRecovery").document(uid)
            # New teachers add built-in games from the marketplace (see game_service).
            library_ref = self.db.collection("teacherGameLibrary").document(app_user_id)
            transaction = self.db.transaction()

            @self._transactional
            def create_profile(tx):
                tx.create(mapping_ref, {"app_user_id": app_user_id, "role": "teacher", "active": True,
                                        "created_at": created_at})
                tx.create(teacher_ref, {"uid": uid, "email": email, "name": name, "active": True,
                                        "created_at": created_at})
                tx.create(email_ref, {"uid": uid, "active": True})
                tx.create(recovery_ref, {"salt": salt, "code_hash": _password_hash(recovery_code, salt),
                                         "revision": 1, "created_at": created_at})
                tx.set(library_ref, {"builtin_ids": [], "created_at": created_at.isoformat(),
                                     "updated_at": created_at.isoformat()})

            create_profile(transaction)
        except Exception:
            try:
                self.auth.delete_user(uid, app=self.app)
            except Exception:
                pass
            raise IdentityError("교사 계정 정보를 안전하게 저장하지 못했습니다. 다시 시도해 주세요.", 503, "IDENTITY_UNAVAILABLE") from None
        return {"id": app_user_id, "name": name, "recovery_code": recovery_code}

    def _teacher_login(self, email, password, remote_addr):
        self._throttle(email, remote_addr)
        try:
            account = self._auth_request("signInWithPassword", {"email": email, "password": password, "returnSecureToken": True})
            profile = self._teacher_profile(account["localId"])
            cookie = self._new_session_cookie(account["idToken"])
            self._success(email, remote_addr)
            return profile, cookie
        except IdentityError as error:
            if error.status in {401, 403}:
                self._failed(email, remote_addr)
            raise

    def _school_admin_login(self, email, password, remote_addr):
        self._throttle(email, remote_addr)
        try:
            account = self._auth_request(
                "signInWithPassword",
                {"email": email, "password": password, "returnSecureToken": True})
            profile = self._school_admin_profile(account["localId"])
            cookie = self._new_session_cookie(account["idToken"])
            self._success(email, remote_addr)
            return profile, cookie
        except IdentityError as error:
            if error.status in {401, 403}:
                self._failed(email, remote_addr)
            raise

    def school_admin_login(self, payload, remote_addr=""):
        login = _field(payload.get("login"), "이메일", 254).casefold()
        secret = _field(payload.get("password"), "비밀번호", MAX_SECRET_LENGTH)
        return self._school_admin_login(login, secret, remote_addr)

    def _student_login(self, login, code, remote_addr):
        self._throttle(login, remote_addr)
        if not re.fullmatch(r"[0-9]{6}", code):
            self._failed(login, remote_addr)
            raise IdentityError("로그인 정보가 일치하지 않습니다.", 401, "INVALID_CREDENTIALS")
        login_key = hashlib.sha256(login.casefold().encode("utf-8")).hexdigest()
        index = self.db.collection("studentLogins").document(login_key).get()
        if not index.exists:
            self._failed(login, remote_addr)
            raise IdentityError("로그인 정보가 일치하지 않습니다.", 401, "INVALID_CREDENTIALS")
        student_id = (index.to_dict() or {}).get("student_id")
        if not isinstance(student_id, str) or not student_id:
            raise IdentityError("로그인 정보가 일치하지 않습니다.", 401, "INVALID_CREDENTIALS")
        student = self.db.collection("students").document(student_id).get()
        data = student.to_dict() if student.exists else None
        if not data or data.get("active") is not True or data.get("login") != login:
            self._failed(login, remote_addr)
            raise IdentityError("로그인 정보가 일치하지 않습니다.", 401, "INVALID_CREDENTIALS")
        salt, expected = data.get("code_salt"), data.get("code_hash")
        if not isinstance(salt, str) or not isinstance(expected, str) or not hmac.compare_digest(_password_hash(code, salt), expected):
            self._failed(login, remote_addr)
            raise IdentityError("로그인 정보가 일치하지 않습니다.", 401, "INVALID_CREDENTIALS")
        try:
            profile, uid = self._student_profile(student_id)
            profile, cookie = self._student_token_session(profile, uid)
            self._success(login, remote_addr)
            return profile, cookie
        except IdentityError as error:
            if error.status in {401, 403}:
                self._failed(login, remote_addr)
            raise

    def _student_record(self, login):
        """Return (student_id, data) only for an active student with this login."""
        login_key = hashlib.sha256(login.casefold().encode("utf-8")).hexdigest()
        index = self.db.collection("studentLogins").document(login_key).get()
        if not index.exists:
            return None
        student_id = (index.to_dict() or {}).get("student_id")
        if not isinstance(student_id, str) or not student_id:
            return None
        student = self.db.collection("students").document(student_id).get()
        data = student.to_dict() if student.exists else None
        if not data or data.get("active") is not True or data.get("login") != login:
            return None
        return student_id, data

    def _picture_valid(self, data, sequence):
        salt, expected = data.get("picture_salt"), data.get("picture_hash")
        if not isinstance(salt, str) or not isinstance(expected, str):
            return False
        if (data.get("picture_length") != SEQUENCE_LENGTH
                or data.get("picture_catalog_version") != CATALOG_VERSION):
            return False
        return hmac.compare_digest(_password_hash(_picture_secret(sequence), salt), expected)

    def picture_login(self, payload, remote_addr=""):
        """Optional alternative student login. The numeric code is never removed."""
        login = _field(payload.get("login"), "학생 ID", 254)
        self._throttle(login, remote_addr)
        try:
            sequence = _picture_sequence(payload.get("sequence"))
        except PicturePasswordError:
            self._failed(login, remote_addr)
            raise IdentityError("그림 비밀번호가 일치하지 않습니다.", 401, "INVALID_CREDENTIALS") from None
        record = self._student_record(login)
        if not record or not self._picture_valid(record[1], sequence):
            self._failed(login, remote_addr)
            raise IdentityError("그림 비밀번호가 일치하지 않습니다.", 401, "INVALID_CREDENTIALS")
        try:
            profile, uid = self._student_profile(record[0])
            profile, cookie = self._student_token_session(profile, uid)
            self._success(login, remote_addr)
            return profile, cookie
        except IdentityError as error:
            if error.status in {401, 403}:
                self._failed(login, remote_addr)
            raise

    # ----- class sign-in link: pick your number, then tap the 6-digit code -----
    # The link only narrows who can sign in; the numeric code is still checked
    # by _student_login, so throttling and account checks are shared.
    def _class_link(self, payload):
        token = _field(payload.get("token"), "반 로그인 링크", 200)
        snap = self.db.collection("classSigninLinks").document(_digest(token)).get()
        link = snap.to_dict() if snap.exists else None
        if not link or link.get("active") is not True or not isinstance(link.get("class_id"), str):
            raise IdentityError("반 로그인 링크가 멈췄거나 바뀌었습니다. 선생님께 새 링크를 받아 주세요.", 404, "CLASS_LINK_INVALID")
        room_snap = self.db.collection("classes").document(link["class_id"]).get()
        room = room_snap.to_dict() if room_snap.exists else None
        if not room or room.get("active") is not True or room.get("status") == "archived":
            raise IdentityError("반 로그인 링크가 멈췄거나 바뀌었습니다. 선생님께 새 링크를 받아 주세요.", 404, "CLASS_LINK_INVALID")
        return token, link["class_id"], room

    @staticmethod
    def _class_member_key(token, student_id):
        return hmac.new(token.encode("utf-8"), student_id.encode("utf-8"), hashlib.sha256).hexdigest()[:24]

    def _class_link_members(self, token, class_id):
        members = []
        for snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
            row = snap.to_dict() or {}
            sid = row.get("student_id")
            if row.get("active") is not True or not isinstance(sid, str) or not sid:
                continue
            student_snap = self.db.collection("students").document(sid).get()
            student = student_snap.to_dict() if student_snap.exists else None
            if not student or student.get("active") is not True or not isinstance(student.get("login"), str):
                continue
            number = str(row.get("number") or student.get("number") or "").strip()[:8]
            members.append({"key": self._class_member_key(token, sid), "number": number,
                            "student_id": sid, "login": student["login"]})
        members.sort(key=lambda m: (int(m["number"]) if m["number"].isdigit() else 999999, m["number"], m["key"]))
        return members

    def class_roster(self, payload, remote_addr=""):
        """Numbers only: no names, IDs or student identifiers leave the server."""
        self._throttle("class-link", remote_addr)
        try:
            token, class_id, room = self._class_link(payload)
        except IdentityError:
            self._failed("class-link", remote_addr)
            raise
        members = self._class_link_members(token, class_id)
        return {"class_name": str(room.get("name") or "")[:80],
                "students": [{"key": m["key"], "number": m["number"]} for m in members]}

    def class_login(self, payload, remote_addr=""):
        token, class_id, _room = self._class_link(payload)
        key = _field(payload.get("key"), "번호", 64)
        code = _field(payload.get("code"), "접속 코드", MAX_SECRET_LENGTH)
        member = next((m for m in self._class_link_members(token, class_id) if hmac.compare_digest(m["key"], key)), None)
        if member is None:
            self._throttle("class-link", remote_addr)
            self._failed("class-link", remote_addr)
            raise IdentityError("번호나 접속 코드를 확인해 주세요.", 401, "INVALID_CREDENTIALS")
        try:
            return self._student_login(member["login"], code, remote_addr)
        except IdentityError as error:
            if error.code == "INVALID_CREDENTIALS":
                raise IdentityError("번호나 접속 코드를 확인해 주세요.", 401, "INVALID_CREDENTIALS") from None
            raise

    def update_student_picture(self, actor, payload):
        """Student-owned picture password. Setting or clearing requires the code."""
        if actor.get("role") != "student":
            raise IdentityError("학생 권한이 필요합니다.", 403, "STUDENT_REQUIRED")
        student_ref = self.db.collection("students").document(actor["id"])
        student = student_ref.get().to_dict()
        if not student or student.get("active") is not True:
            raise IdentityError("학생 계정을 확인해 주세요.", 403, "ACCOUNT_INACTIVE")
        action = payload.get("action")
        if action == "status":
            enabled = bool(student.get("picture_hash"))
            return {"enabled": enabled,
                    "length": SEQUENCE_LENGTH if enabled else 0,
                    "catalog_version": CATALOG_VERSION}
        if action not in {"set", "disable"}:
            raise IdentityError("그림 비밀번호 작업을 확인해 주세요.")
        login = student.get("login", "")
        self._throttle(login, "")
        code = _field(payload.get("password"), "현재 접속 코드", MAX_SECRET_LENGTH)
        salt, expected = student.get("code_salt"), student.get("code_hash")
        if (not re.fullmatch(r"[0-9]{6}", code) or not isinstance(salt, str)
                or not isinstance(expected, str)
                or not hmac.compare_digest(_password_hash(code, salt), expected)):
            self._failed(login, "")
            raise IdentityError("현재 접속 코드를 확인해 주세요.", 401, "INVALID_CREDENTIALS")
        now = datetime.now(timezone.utc)
        if action == "set":
            try:
                sequence = _picture_sequence(payload.get("sequence"))
            except PicturePasswordError as error:
                raise IdentityError(str(error)) from None
            picture_salt = secrets.token_hex(16)
            update = {
                "picture_salt": picture_salt,
                "picture_hash": _password_hash(_picture_secret(sequence), picture_salt),
                "picture_length": SEQUENCE_LENGTH,
                "picture_catalog_version": CATALOG_VERSION,
                "picture_updated_at": now,
                "updated_at": now,
            }
            audit_action = "set_student_picture_password"
        else:
            update = {
                "picture_salt": self.firestore.DELETE_FIELD,
                "picture_hash": self.firestore.DELETE_FIELD,
                "picture_length": self.firestore.DELETE_FIELD,
                "picture_catalog_version": self.firestore.DELETE_FIELD,
                "picture_updated_at": now,
                "updated_at": now,
            }
            audit_action = "disable_student_picture_password"
        student_ref.update(update)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor["id"], "action": audit_action,
            "target_type": "user", "target_id": actor["id"],
            "details": {"catalog_version": CATALOG_VERSION}, "created_at": now,
        })
        self._success(login, "")
        return {"enabled": action == "set", "length": SEQUENCE_LENGTH if action == "set" else 0}

    def login(self, payload, remote_addr=""):
        login = _field(payload.get("login"), "로그인 ID", 254)
        secret = _field(payload.get("password"), "비밀번호 또는 접속 코드", MAX_SECRET_LENGTH)
        if "@" in login:
            return self._teacher_login(login.casefold(), secret, remote_addr)
        return self._student_login(login, secret, remote_addr)

    def new_student_access_code(self, student_id):
        """Generate a child-friendly PIN and persist a hash plus an encrypted copy."""
        code = f"{secrets.randbelow(1_000_000):06d}"
        salt = secrets.token_hex(16)
        fields = {"code_salt": salt, "code_hash": _password_hash(code, salt)}
        fields.update(self._encrypt_student_access_code(student_id, code))
        return code, fields

    def _student_code_key(self):
        from .secret_keys import master_key
        try:
            root_key = master_key(self.settings)
        except RuntimeError:
            raise IdentityError("학생 접속 코드 보호 키가 준비되지 않았습니다.", 503,
                                "STUDENT_CODE_KEY_UNAVAILABLE") from None
        # Domain separation keeps student PIN encryption independent from AI keys.
        return hmac.new(root_key, b"thinkgrow/student-access-code/v1", hashlib.sha256).digest()

    def _encrypt_student_access_code(self, student_id, code):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        nonce = secrets.token_bytes(12)
        aad = ("thinkgrow/student-access-code/v1:" + student_id).encode("utf-8")
        ciphertext = AESGCM(self._student_code_key()).encrypt(nonce, code.encode("utf-8"), aad)
        return {
            "code_ciphertext": base64.b64encode(ciphertext).decode("ascii"),
            "code_nonce": base64.b64encode(nonce).decode("ascii"),
            "code_encryption_version": 1,
        }

    def _decrypt_student_access_code(self, student_id, student):
        ciphertext = student.get("code_ciphertext")
        nonce = student.get("code_nonce")
        version = student.get("code_encryption_version")
        if not ciphertext or not nonce or version is None:
            return None
        if version != 1:
            raise IdentityError("학생 접속 코드 암호화 형식을 확인할 수 없습니다.", 503,
                                "STUDENT_CODE_FORMAT_UNAVAILABLE")
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            aad = ("thinkgrow/student-access-code/v1:" + student_id).encode("utf-8")
            return AESGCM(self._student_code_key()).decrypt(
                base64.b64decode(nonce, validate=True),
                base64.b64decode(ciphertext, validate=True), aad,
            ).decode("utf-8")
        except IdentityError:
            raise
        except Exception:
            raise IdentityError("학생 접속 코드를 안전하게 확인할 수 없습니다.", 503,
                                "STUDENT_CODE_UNAVAILABLE") from None

    def register_teacher(self, payload, remote_addr=""):
        if self.settings.teacher_signup_mode == "school_approval":
            from .school_enrollment import SchoolEnrollmentService
            return SchoolEnrollmentService(self).complete_registration(payload, remote_addr)
        return self._teacher_register(payload)

    def signup_school_preview(self, payload, remote_addr=""):
        from .school_enrollment import SchoolEnrollmentService
        return SchoolEnrollmentService(self).preview_school(payload, remote_addr)

    def submit_join_request(self, payload, remote_addr=""):
        from .school_enrollment import SchoolEnrollmentService
        return SchoolEnrollmentService(self).submit_request(payload, remote_addr)

    def submit_school_application(self, payload, remote_addr=""):
        from .school_enrollment import SchoolEnrollmentService
        return SchoolEnrollmentService(self).submit_school_application(payload, remote_addr)

    def public_join_request_status(self, payload, remote_addr=""):
        from .school_enrollment import SchoolEnrollmentService
        return SchoolEnrollmentService(self).public_status(payload, remote_addr)

    def withdraw_join_request(self, payload, remote_addr=""):
        from .school_enrollment import SchoolEnrollmentService
        return SchoolEnrollmentService(self).withdraw_request(payload, remote_addr)

    def update_account(self, actor, payload):
        if actor.get("role") != "teacher":
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        teacher = self.db.collection("teachers").document(actor["id"]).get()
        if not teacher.exists:
            raise IdentityError("교사 계정을 확인해 주세요.", 403, "ACCOUNT_INACTIVE")
        row = teacher.to_dict(); uid = row["uid"]
        self._teacher_profile(uid)
        action = payload.get("action")
        if action == "view-class-codes":
            # Printable code cards for the whole class: owner only, one audit row.
            class_id = _field(payload.get("class_id"), "학급", 128)
            room = self.authorize_teacher_class(uid, class_id, action="assign", roster=True)
            if room.get("owner_id") != actor["id"]:
                raise IdentityError("학생 접속 정보는 담당 교사만 열람·변경할 수 있습니다.", 403,
                                    "ROSTER_OWNER_REQUIRED")
            cards = []
            for snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
                member = snap.to_dict() or {}
                sid = member.get("student_id")
                if member.get("active") is not True or not isinstance(sid, str) or not sid:
                    continue
                student_snap = self.db.collection("students").document(sid).get()
                student = student_snap.to_dict() if student_snap.exists else None
                if not student or student.get("active") is not True:
                    continue
                code = self._decrypt_student_access_code(sid, student)
                cards.append({"number": str(member.get("number") or student.get("number") or ""),
                              "name": student.get("name", "학생"), "login": student.get("login", ""),
                              "code": code, "reset_required": code is None})
            cards.sort(key=lambda c: (int(c["number"]) if c["number"].isdigit() else 999999, c["number"], c["name"]))
            self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
                "actor_id": actor["id"], "action": "view_class_access_codes",
                "target_type": "class", "target_id": class_id,
                "details": {"count": len(cards)}, "created_at": datetime.now(timezone.utc),
            })
            return {"class_name": str(room.get("name") or ""), "cards": cards}
        if action in {"view-code", "reissue", "deactivate"}:
            class_id = _field(payload.get("class_id"), "학급", 128)
            room = self.authorize_teacher_class(uid, class_id, action="assign", roster=True)
            if room.get("owner_id") != actor["id"]:
                raise IdentityError("학생 접속 정보는 담당 교사만 열람·변경할 수 있습니다.", 403,
                                    "ROSTER_OWNER_REQUIRED")
            student_id = _field(payload.get("student_id"), "학생", 128)
            self.authorize_student_class(student_id, class_id)
            ref = self.db.collection("students").document(student_id)
            student = ref.get().to_dict()
            if action == "view-code":
                code = self._decrypt_student_access_code(student_id, student)
                self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
                    "actor_id": actor["id"], "action": "view_student_access_code",
                    "target_type": "user", "target_id": student_id,
                    "details": {"class_id": class_id, "available": code is not None},
                    "created_at": datetime.now(timezone.utc),
                })
                return {"login": student["login"], "code": code,
                        "reset_required": code is None}
            update = {"updated_at": datetime.now(timezone.utc)}
            code = None
            if action == "reissue":
                code, credential_fields = self.new_student_access_code(student_id)
                update.update(credential_fields)
                # A new numeric code invalidates the optional picture credential
                # too, so a lost device cannot keep the old picture login.
                update.update({
                    "picture_salt": self.firestore.DELETE_FIELD,
                    "picture_hash": self.firestore.DELETE_FIELD,
                    "picture_length": self.firestore.DELETE_FIELD,
                    "picture_catalog_version": self.firestore.DELETE_FIELD,
                    "picture_updated_at": datetime.now(timezone.utc),
                })
            else:
                update["active"] = False
            audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
            batch = self.db.batch()
            batch.update(ref, update)
            batch.set(audit_ref, {
                "actor_id": actor["id"],
                "action": "reset_student_access_code" if action == "reissue" else "deactivate_student_login",
                "target_type": "user", "target_id": student_id,
                "details": {"class_id": class_id}, "created_at": datetime.now(timezone.utc),
            })
            batch.commit()
            if student.get("uid"):
                self.auth.revoke_refresh_tokens(student["uid"], app=self.app)
            return {"login": student["login"], **({"code": code} if code else {}), "saved": True}
        if action not in {"password", "issue-recovery", "revoke"}:
            raise IdentityError("계정 작업을 확인해 주세요.")
        result = {"logged_out": True}
        if action in {"password", "issue-recovery"}:
            password = _field(payload.get("current_password"), "현재 비밀번호", MAX_SECRET_LENGTH)
            account = self._auth_request("signInWithPassword", {"email": row["email"], "password": password, "returnSecureToken": True})
            if account.get("localId") != uid:
                raise IdentityError("계정 확인에 실패했습니다.", 403, "INVALID_CREDENTIALS")
            if action == "password":
                new_password = _field(payload.get("new_password"), "새 비밀번호", MAX_SECRET_LENGTH)
                if len(new_password) < 12:
                    raise IdentityError("비밀번호는 12자 이상으로 설정해 주세요.")
                self.auth.update_user(uid, password=new_password, app=self.app)
            else:
                code = secrets.token_urlsafe(24); salt = secrets.token_hex(16)
                recovery = self.db.collection("teacherRecovery").document(uid)
                tx = self.db.transaction()
                @self._transactional
                def rotate(transaction):
                    snap = recovery.get(transaction=transaction)
                    revision = (snap.to_dict() or {}).get("revision", 0) if snap.exists else 0
                    transaction.set(recovery, {"salt": salt, "code_hash": _password_hash(code, salt),
                        "revision": revision + 1, "created_at": datetime.now(timezone.utc)})
                rotate(tx)
                result["recovery_code"] = code
        self.auth.revoke_refresh_tokens(uid, app=self.app)
        return result

    def recover_teacher(self, payload):
        email = _field(payload.get("login"), "이메일", 254).casefold()
        code = _field(payload.get("recovery_code"), "복구 코드", 200)
        password = _field(payload.get("new_password"), "새 비밀번호", MAX_SECRET_LENGTH)
        if len(password) < 12:
            raise IdentityError("비밀번호는 12자 이상으로 설정해 주세요.")
        mapping = self.db.collection("teacherEmails").document(_email_key(email)).get()
        if not mapping.exists or (mapping.to_dict() or {}).get("active") is not True:
            raise IdentityError("이메일 또는 복구 코드가 일치하지 않습니다.", 401, "INVALID_RECOVERY")
        uid = (mapping.to_dict() or {}).get("uid")
        ref = self.db.collection("teacherRecovery").document(uid)
        snapshot = ref.get()
        current = snapshot.to_dict() if snapshot.exists else None
        if not current or not hmac.compare_digest(_password_hash(code, current.get("salt", "")), current.get("code_hash", "")):
            raise IdentityError("이메일 또는 복구 코드가 일치하지 않습니다.", 401, "INVALID_RECOVERY")
        lease = secrets.token_urlsafe(18)
        transaction = self.db.transaction()

        @self._transactional
        def claim(tx):
            latest = ref.get(transaction=tx)
            data = latest.to_dict() if latest.exists else None
            lease_until = data.get("recovery_lease_until") if data else None
            if hasattr(lease_until, "timestamp"):
                lease_until = lease_until.timestamp()
            elif isinstance(lease_until, datetime):
                lease_until = lease_until.replace(tzinfo=lease_until.tzinfo or timezone.utc).timestamp()
            lease_active = data and data.get("recovery_lease") and isinstance(lease_until, (int, float)) and lease_until > time.time()
            if (not data or data.get("revision") != current.get("revision")
                    or data.get("code_hash") != current.get("code_hash") or lease_active):
                raise IdentityError("복구 코드가 이미 사용되었거나 변경되었습니다.", 409, "RECOVERY_CONFLICT")
            tx.update(ref, {"recovery_lease": lease, "recovery_lease_until": datetime.now(timezone.utc) + timedelta(minutes=2)})

        claim(transaction)
        new_code = secrets.token_urlsafe(24)
        new_salt = secrets.token_hex(16)
        try:
            self.auth.update_user(uid, password=password, app=self.app)
            self.auth.revoke_refresh_tokens(uid, app=self.app)
            transaction = self.db.transaction()

            @self._transactional
            def finish(tx):
                latest = ref.get(transaction=tx)
                data = latest.to_dict() if latest.exists else None
                if not data or data.get("recovery_lease") != lease:
                    raise IdentityError("복구 확인이 만료되었습니다. 다시 시도해 주세요.", 409, "RECOVERY_CONFLICT")
                tx.update(ref, {"salt": new_salt, "code_hash": _password_hash(new_code, new_salt),
                                "revision": int(data.get("revision", 0)) + 1,
                                "recovery_lease": self.firestore.DELETE_FIELD,
                                "recovery_lease_until": self.firestore.DELETE_FIELD,
                                "updated_at": datetime.now(timezone.utc)})

            finish(transaction)
        except IdentityError:
            raise
        except Exception:
            try:
                ref.update({"recovery_lease": self.firestore.DELETE_FIELD,
                            "recovery_lease_until": self.firestore.DELETE_FIELD})
            except Exception:
                pass
            raise IdentityError("계정 복구를 완료하지 못했습니다. 학교 담당자에게 문의해 주세요.", 503, "IDENTITY_UNAVAILABLE") from None
        return {"recovery_code": new_code}

    @property
    def _transactional(self):
        from google.cloud.firestore import transactional
        return transactional

    def lesson_login(self, payload, remote_addr=""):
        token = _field(payload.get("token"), "수업 입장 카드", 500)
        token_ref = self.db.collection("lessonEntryTokens").document(_digest(token))
        snapshot = token_ref.get()
        row = snapshot.to_dict() if snapshot.exists else None
        if not row or row.get("consumed") is True:
            raise IdentityError("수업 입장 카드가 만료되었거나 이미 사용되었습니다.", 401, "LESSON_TOKEN_INVALID")
        student_id = row.get("student_id")
        if not isinstance(student_id, str) or not student_id:
            raise IdentityError("수업 입장 카드가 올바르지 않습니다.", 401, "LESSON_TOKEN_INVALID")
        if self.settings.student_qr_login_required:
            login = _field(payload.get("login"), "학생 ID", 254)
            code = _field(payload.get("password"), "학생 접속 코드", MAX_SECRET_LENGTH)
            self._throttle(login, remote_addr)
            login_key = hashlib.sha256(login.casefold().encode("utf-8")).hexdigest()
            index = self.db.collection("studentLogins").document(login_key).get()
            student_snap = self.db.collection("students").document(student_id).get()
            student_data = student_snap.to_dict() if student_snap.exists else None
            if (not index.exists or (index.to_dict() or {}).get("student_id") != student_id
                    or not student_data or student_data.get("active") is not True
                    or student_data.get("login") != login):
                self._failed(login, remote_addr)
                raise IdentityError("학생 ID와 접속 코드를 확인해 주세요.", 401, "INVALID_CREDENTIALS")
            salt, expected = student_data.get("code_salt"), student_data.get("code_hash")
            if (not isinstance(salt, str) or not isinstance(expected, str)
                    or not hmac.compare_digest(_password_hash(code, salt), expected)):
                self._failed(login, remote_addr)
                raise IdentityError("학생 ID와 접속 코드를 확인해 주세요.", 401, "INVALID_CREDENTIALS")
        profile, uid = self._student_profile(student_id)
        lesson_id = row.get("lesson_id")
        if not isinstance(lesson_id, str) or not lesson_id:
            raise IdentityError("수업 입장 카드가 올바르지 않습니다.", 401, "LESSON_TOKEN_INVALID")
        lesson_ref = self.db.collection("lessons").document(lesson_id)
        student_ref = self.db.collection("students").document(student_id)
        transaction = self.db.transaction()

        @self._transactional
        def consume(tx):
            entry = token_ref.get(transaction=tx)
            lesson = lesson_ref.get(transaction=tx)
            student = student_ref.get(transaction=tx)
            entry_data = entry.to_dict() if entry.exists else None
            lesson_data = lesson.to_dict() if lesson.exists else None
            student_data = student.to_dict() if student.exists else None
            expires = _timestamp(lesson_data.get("expires_at")) if lesson_data else None
            class_id = lesson_data.get("class_id") if lesson_data else None
            member = self.db.collection("classMemberships").document(class_id + "__" + student_id).get(transaction=tx) if isinstance(class_id, str) else None
            valid = (entry_data and entry_data.get("consumed") is not True and lesson_data
                     and lesson_data.get("active") is True and lesson_data.get("closed_at") is None
                     and isinstance(expires, (int, float)) and expires > time.time()
                     and student_data and student_data.get("active") is True
                     and member and member.exists and (member.to_dict() or {}).get("active") is True
                     and entry_data.get("class_id") == class_id)
            if not valid:
                raise IdentityError("수업 입장 카드가 만료되었거나 사용할 수 없습니다.", 401, "LESSON_TOKEN_INVALID")
            tx.update(token_ref, {"consumed": True, "consumed_at": datetime.now(timezone.utc)})

        consume(transaction)
        profile, cookie = self._student_token_session(profile, uid)
        if self.settings.student_qr_login_required:
            self._success(login, remote_addr)
        return profile, cookie

    def session(self, cookie):
        if not cookie:
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        if not _SESSION_TIMING.isEnabledFor(logging.INFO):
            return self._session_profile(cookie, None)
        marks = {}
        started = time.monotonic()
        profile = None
        try:
            profile = self._session_profile(cookie, marks)
            return profile
        finally:
            _log_session_timing(started, marks, profile)

    def _session_profile(self, cookie, marks):
        try:
            claims = self.auth.verify_session_cookie(cookie, check_revoked=True, app=self.app)
            if marks is not None:
                marks["verified"] = time.monotonic()
            uid = claims.get("uid")
            if not isinstance(uid, str) or not uid:
                raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
            mapping = self.db.collection("uidMappings").document(uid).get()
            data = mapping.to_dict() if mapping.exists else None
            if not data or data.get("active") is not True:
                raise IdentityError("계정이 비활성화되었습니다.", 401, "ACCOUNT_INACTIVE")
            if data.get("role") == "teacher":
                return self._teacher_profile(uid)
            if data.get("role") == "school_admin":
                return self._school_admin_profile(uid)
            if data.get("role") == "student":
                profile, _ = self._student_profile(data.get("app_user_id", ""))
                if profile["id"] != data.get("app_user_id"):
                    raise IdentityError("학생 계정 연결을 확인할 수 없습니다.", 403, "ACCOUNT_INACTIVE")
                return profile
            raise IdentityError("계정 역할을 확인할 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        except IdentityError:
            raise
        except Exception:
            raise IdentityError("로그인이 만료되었습니다. 다시 로그인해 주세요.", 401, "AUTH_REQUIRED") from None

    @staticmethod
    def cookie_header(value, secure):
        # Cloud's OIDC top-level authorization callback must receive the verified
        # ThinkGrow session cookie. Local/emulator behavior remains Strict.
        same_site = "Lax" if secure else "Strict"
        flags = f"; Path=/; HttpOnly; SameSite={same_site}"
        if secure:
            flags += "; Secure"
        if value:
            return f"{SESSION_COOKIE}={value}; Max-Age={SESSION_SECONDS}" + flags
        return f"{SESSION_COOKIE}=; Max-Age=0; Expires=Thu, 01 Jan 1970 00:00:00 GMT" + flags
