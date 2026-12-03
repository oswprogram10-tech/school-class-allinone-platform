"""Minimal authenticated teacher lookup used by the school administrator API."""
import re
import uuid
from datetime import datetime, timezone

from .identity import IdentityError
from .internal_service_auth import require_admin_directory_service
from . import core_store


TEACHER_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def dispatch_admin_directory_route(handler, path, *, settings, identity_provider):
    prefix = "/api/internal/admin/teachers/"
    if not path.startswith(prefix):
        return False
    tail = path[len(prefix):]
    if tail.endswith("/membership"):
        if handler.command != "POST":
            handler.send_json(405, {"error": "Method not allowed", "code": "METHOD_NOT_ALLOWED"})
            return True
        return _dispatch_membership_link(handler, tail[:-len("/membership")], settings, identity_provider)
    if handler.command != "GET":
        handler.send_json(405, {"error": "Method not allowed", "code": "METHOD_NOT_ALLOWED"})
        return True
    teacher_id = tail
    if not TEACHER_ID.fullmatch(teacher_id):
        handler.send_json(404, {"error": "교사 계정을 찾을 수 없습니다.", "code": "TEACHER_NOT_FOUND"})
        return True
    try:
        require_admin_directory_service(handler.headers.get("Authorization", ""), settings)
        identity = identity_provider()
        teacher_snap = identity.db.collection("teachers").document(teacher_id).get()
        teacher = teacher_snap.to_dict() if teacher_snap.exists else None
        if not teacher:
            raise IdentityError("교사 계정을 찾을 수 없습니다.", 404, "TEACHER_NOT_FOUND")
        uid = teacher.get("uid")
        if not isinstance(uid, str) or not uid:
            raise IdentityError("교사 계정 연결을 확인할 수 없습니다.", 503, "TEACHER_DIRECTORY_UNAVAILABLE")
        profile = identity._teacher_profile(uid)
        try:
            auth_user = identity.auth.get_user(uid, app=identity.app)
        except identity.auth.UserNotFoundError:
            raise IdentityError("해당 교사 계정은 비활성화 상태입니다.", 409, "TEACHER_INACTIVE") from None
        if (auth_user.disabled or str(auth_user.email or "").casefold()
                != str(teacher.get("email", "")).casefold()):
            raise IdentityError("해당 교사 계정은 비활성화 상태입니다.", 409, "TEACHER_INACTIVE")
        handler.send_json(200, {
            "teacher_id": teacher_id, "uid": uid,
            "name": str(profile.get("name", ""))[:120],
            "email": str(profile.get("login", ""))[:254], "active": True,
        })
    except Exception as error:
        status = getattr(error, "status", 503)
        code = getattr(error, "code", "TEACHER_DIRECTORY_UNAVAILABLE")
        message = str(error) if hasattr(error, "status") else "교사 계정 확인 서비스를 사용할 수 없습니다."
        handler.send_json(status, {"error": message, "code": code})
    return True


MEMBERSHIP_KEYS = {"school_id", "school_name", "joined_at", "revision"}


def _invalid_request():
    return IdentityError("요청 형식을 확인해 주세요.", 400, "INVALID_REQUEST")


def _validate_membership_body(body):
    if set(body) != MEMBERSHIP_KEYS:
        raise _invalid_request()
    school_id, school_name = body["school_id"], body["school_name"]
    joined_at, revision = body["joined_at"], body["revision"]
    if not isinstance(school_id, str) or not TEACHER_ID.fullmatch(school_id):
        raise _invalid_request()
    if not isinstance(school_name, str) or not 1 <= len(school_name.strip()) <= 120:
        raise _invalid_request()
    if not isinstance(joined_at, str) or not joined_at.strip() or len(joined_at) > 200:
        raise _invalid_request()
    if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
        raise _invalid_request()
    return school_id, school_name.strip(), joined_at, revision


def _inactive():
    return IdentityError("해당 교사 계정은 비활성화 상태입니다.", 409, "TEACHER_INACTIVE")


def _dispatch_membership_link(handler, teacher_id, settings, identity_provider):
    """Project an admin-registry membership link into the teacher runtime.

    Only schools, schoolMemberships, the teacher profile school fields and one
    audit row are written. Classes and student data are never touched.
    """
    if not TEACHER_ID.fullmatch(teacher_id):
        handler.send_json(404, {"error": "교사 계정을 찾을 수 없습니다.", "code": "TEACHER_NOT_FOUND"})
        return True
    try:
        require_admin_directory_service(handler.headers.get("Authorization", ""), settings)
        body = handler.read_json(4096)
        if body is None:
            return True
        school_id, school_name, joined_at, revision = _validate_membership_body(body)
        identity = identity_provider()
        db = identity.db
        teacher_ref = db.collection("teachers").document(teacher_id)
        teacher_snap = teacher_ref.get()
        teacher = teacher_snap.to_dict() if teacher_snap.exists else None
        if not teacher:
            raise IdentityError("교사 계정을 찾을 수 없습니다.", 404, "TEACHER_NOT_FOUND")
        uid = teacher.get("uid")
        if teacher.get("active") is not True or not isinstance(uid, str) or not uid:
            raise _inactive()
        try:
            auth_user = identity.auth.get_user(uid, app=identity.app)
        except identity.auth.UserNotFoundError:
            raise _inactive() from None
        if (auth_user.disabled or str(auth_user.email or "").casefold()
                != str(teacher.get("email", "")).casefold()):
            raise _inactive()
        membership_ref = db.collection("schoolMemberships").document(teacher_id)
        school_ref = db.collection("schools").document(school_id)
        audit_ref = core_store.audit_log_doc(db, uuid.uuid4().hex)
        outcome = {}

        @identity._transactional
        def commit(transaction):
            teacher_row = teacher_ref.get(transaction=transaction)
            membership_row = membership_ref.get(transaction=transaction)
            school_row = school_ref.get(transaction=transaction)
            current = teacher_row.to_dict() if teacher_row.exists else None
            if not current:
                raise IdentityError("교사 계정을 찾을 수 없습니다.", 404, "TEACHER_NOT_FOUND")
            if current.get("active") is not True or current.get("uid") != uid:
                raise _inactive()
            membership = membership_row.to_dict() if membership_row.exists else None
            local_school = school_row.to_dict() if school_row.exists else None
            if membership and membership.get("state") == "active" and membership.get("school_id") != school_id:
                raise IdentityError("이미 다른 학교에 소속된 교사입니다.", 409, "TEACHER_ALREADY_AFFILIATED")
            if local_school and local_school.get("school_id") not in (None, school_id):
                raise IdentityError("학교 자료가 기존 자료와 충돌합니다.", 409, "SCHOOL_DATA_CONFLICT")
            same = (
                membership is not None and membership.get("state") == "active"
                and membership.get("school_id") == school_id and membership.get("uid") == uid
                and membership.get("joined_at") == joined_at and membership.get("revision") == revision
                and membership.get("display_name") == current.get("name")
                and local_school is not None and local_school.get("school_id") == school_id
                and local_school.get("name") == school_name and local_school.get("status") == "active"
                and current.get("school_id") == school_id and current.get("school_name") == school_name)
            if same:
                outcome["updated"] = False
                return
            now = datetime.now(timezone.utc).isoformat()
            transaction.set(school_ref, {"school_id": school_id, "name": school_name,
                                         "status": "active", "updated_at": now}, merge=True)
            transaction.set(membership_ref, {
                "schema_version": 1, "teacher_id": teacher_id, "uid": uid, "school_id": school_id,
                "state": "active", "joined_at": joined_at, "display_name": current.get("name"),
                "revision": revision, "updated_at": now, "source": "admin_membership_link"})
            transaction.set(teacher_ref, {"school_id": school_id, "school_name": school_name}, merge=True)
            transaction.set(audit_ref, {"action": "school_membership_link", "teacher_id": teacher_id,
                                        "school_id": school_id, "source": "admin_service", "at": now})
            outcome["updated"] = True

        commit(db.transaction())
        handler.send_json(200, {"teacher_id": teacher_id, "school_id": school_id,
                                "school_name": school_name, "state": "active",
                                "updated": outcome["updated"]})
    except Exception as error:
        status = getattr(error, "status", 503)
        code = getattr(error, "code", "TEACHER_DIRECTORY_UNAVAILABLE")
        message = str(error) if hasattr(error, "status") else "교사 계정 확인 서비스를 사용할 수 없습니다."
        handler.send_json(status, {"error": message, "code": code})
    return True
