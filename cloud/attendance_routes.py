"""HTTP routes for teacher-entered daily attendance references (B04)."""
from urllib.parse import parse_qs, urlsplit


TEACHER_GETS = {"/api/essay/attendance"}
TEACHER_POSTS = {"/api/essay/attendance-save"}


def dispatch_attendance_route(handler, path, *, settings, identity_provider,
                              service_provider):
    if not path.startswith("/api/essay/attendance"):
        return False
    if path not in TEACHER_GETS | TEACHER_POSTS:
        handler.send_json(404, {"error": "요청한 화면을 찾을 수 없습니다."})
        return True
    if handler.command not in {"GET", "HEAD", "POST"}:
        handler.send_json(405, {"error": "허용되지 않은 요청입니다."})
        return True
    if (handler.command == "POST") != (path in TEACHER_POSTS):
        handler.send_json(405, {"error": "허용되지 않은 요청입니다."})
        return True
    if handler.command == "POST" and handler.headers.get("Origin", "") != settings.public_origin:
        handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
        return True
    try:
        actor = identity_provider().session(handler.cookie_value())
        service = service_provider()
        if handler.command == "POST":
            payload = handler.read_json(16 * 1024)
            if payload is None:
                return True
            handler.send_json(200, service.save(actor, payload))
        else:
            query = parse_qs(urlsplit(handler.path).query)
            handler.send_json(200, service.day(actor, query.get("class_id", [""])[0],
                                               query.get("date", [""])[0]))
        return True
    except Exception as error:
        handler.identity_error(error)
        return True
