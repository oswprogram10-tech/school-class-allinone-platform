"""Minimal authenticated teacher lookup used by the school administrator API."""
import re

from .identity import IdentityError
from .internal_service_auth import require_admin_directory_service


TEACHER_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def dispatch_admin_directory_route(handler, path, *, settings, identity_provider):
    prefix = "/api/internal/admin/teachers/"
    if not path.startswith(prefix):
        return False
    if handler.command != "GET":
        handler.send_json(405, {"error": "Method not allowed", "code": "METHOD_NOT_ALLOWED"})
        return True
    teacher_id = path[len(prefix):]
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
