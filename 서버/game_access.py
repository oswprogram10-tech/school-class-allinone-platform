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

def authorize(handler, runtime, key, control=False):
    scope = runtime.states[key]["scope"]
    user = actor(handler)
    if scope:
        if not user:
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
    if is_teacher(handler) or (handler.command in {"GET", "HEAD"} and handler.local_teacher()):
        return "teacher"
    if control:
        raise RuntimeErrorResponse("교사 권한이 필요합니다.", 403)
    return "student"  # Compatibility mode: original PIN/group validation remains in each engine.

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

