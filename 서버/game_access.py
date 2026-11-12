"""Account/class reservations for single-instance legacy game engines."""
from . import essay_api
from .game_runtime import RuntimeErrorResponse

def actor(handler):
    token = essay_api.cookie_token(handler)
    if not token:
        return None
    try:
        return essay_api.store().authenticate(token)
    except essay_api.EssayError:
        return None

def is_teacher(handler):
    user = actor(handler)
    return handler.has_session("teacher") or bool(user and user["role"] == "teacher")

def _has_expired_session_cookie(handler):
    from http.cookies import SimpleCookie, CookieError
    import time
    raw_cookie = handler.headers.get("Cookie", "") if hasattr(handler, "headers") else ""
    if not raw_cookie:
        return False
    try:
        cookies = SimpleCookie(raw_cookie)
    except CookieError:
        return False
    now = int(time.time())
    for name in ("classroom_teacher", "classroom_student"):
        if name in cookies:
            parts = cookies[name].value.split(".")
            if len(parts) == 3 and parts[0] in ("teacher", "student") and parts[1].isdigit():
                if int(parts[1]) <= now:
                    return True
    return False

def authorize(handler, runtime, key, control=False):
    if hasattr(runtime, "_ensure_game"):
        runtime._ensure_game(key)
    scope = runtime.states[key]["scope"]
    user = actor(handler)
    if scope:
        if not user:
            if _has_expired_session_cookie(handler):
                raise RuntimeErrorResponse("세션 권한이 만료되었습니다. 다시 로그인해 주세요.", 403)
            raise RuntimeErrorResponse("생각쑥쑥에 로그인한 담당 학급만 접근할 수 있습니다.", 403)
        if control and user['role']=='teacher' and user['id']==scope['teacher_id']:
            return 'teacher'  # Owner may stop/release an archived reservation safely.
        with essay_api.store().read_connection() as db:
            room = db.execute("SELECT teacher_id FROM classes WHERE id=? AND status='active'",
                              (scope["class_id"],)).fetchone()
            if not room or room["teacher_id"] != scope["teacher_id"]:
                raise RuntimeErrorResponse("연결한 학급이 비활성 상태입니다.", 403)
            if user["role"] == "teacher" and user["id"] == scope["teacher_id"]:
                return "teacher"
            if user['role']=='teacher':
                try:
                    essay_api.store().class_access(db,user['id'],scope['class_id'],'game')
                    return 'teacher'
                except essay_api.EssayError:
                    pass
            member = db.execute("SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                                (scope["class_id"], user["id"])).fetchone()
            if not control and user["role"] == "student" and member:
                return "student"
        raise RuntimeErrorResponse("다른 교사·학급의 게임에는 접근할 수 없습니다.", 403)
    if _has_expired_session_cookie(handler) and not is_teacher(handler) and not handler.has_session("student") and not user:
        raise RuntimeErrorResponse("세션 권한이 만료되었습니다. 다시 로그인해 주세요.", 403)
    if is_teacher(handler) or (handler.command in {"GET", "HEAD"} and handler.local_teacher()):
        return "teacher"
    if control:
        raise RuntimeErrorResponse("교사 권한이 필요합니다.", 403)
    return "student"  # Compatibility mode: original PIN/group validation remains in each engine.

def student_class_ids(user):
    """Active classes of a logged-in student account (empty for other roles)."""
    if not user or user.get("role") != "student":
        return []
    with essay_api.store().read_connection() as db:
        rows = db.execute("SELECT m.class_id FROM class_members m JOIN classes c ON c.id=m.class_id "
                          "WHERE m.student_id=? AND m.status='active' AND c.status='active'",
                          (user["id"],)).fetchall()
    return [row["class_id"] for row in rows]

def class_scope(handler, class_id):
    if not class_id:
        return None
    user = actor(handler)
    if not user or user["role"] != "teacher":
        raise RuntimeErrorResponse("학급 연결은 생각쑥쑥 교사 로그인이 필요합니다.", 403)
    try:
        with essay_api.store().read_connection() as db:
            room=essay_api.store().class_access(db,user['id'],class_id,'game')
    except essay_api.EssayError as error:
        raise RuntimeErrorResponse(str(error),error.status)
    return {"teacher_id": room['teacher_id'], "class_id": class_id}

