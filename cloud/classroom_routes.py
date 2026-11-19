"""HTTP route dispatch for classroom and student records."""
from urllib.parse import parse_qs, urlsplit

from .classroom_data import ROSTER_IMPORT_MAX_BYTES


def dispatch_classroom_route(handler, path, *, settings, identity_provider, classroom_data_provider):
    reads = {"/api/essay/classes", "/api/essay/students"}
    writes = {"/api/essay/class", "/api/essay/class-update", "/api/essay/student", "/api/essay/class-academic-profile",
              "/api/essay/roster-import-preview", "/api/essay/roster-import-apply"}
    if (handler.command == "GET" and path not in reads) or (handler.command == "POST" and path not in writes):
        return False
    if handler.command not in {"GET", "POST"}:
        return False
    try:
        payload = {}
        if handler.command == "POST":
            if handler.headers.get("Origin", "") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True
            max_bytes = (ROSTER_IMPORT_MAX_BYTES + 64 * 1024
                         if path.startswith("/api/essay/roster-import-")
                         else 16 * 1024)
            payload = handler.read_json(max_bytes=max_bytes)
            if payload is None:
                return True
        service = identity_provider()
        actor = service.session(handler.cookie_value())
        data = classroom_data_provider()
        if path == "/api/essay/classes":
            result = data.list_classes(actor)
        elif path == "/api/essay/students":
            query = parse_qs(urlsplit(handler.path).query)
            result = data.list_students(actor, query.get("class_id", [""])[0])
        elif path == "/api/essay/class":
            result = data.create_class(actor, payload)
        elif path == "/api/essay/class-update":
            result = data.update_class(actor, payload)
        elif path == "/api/essay/class-academic-profile":
            result = data.save_academic_profile(actor, payload)
        elif path == "/api/essay/roster-import-preview":
            result = data.preview_roster_import(actor, payload)
        elif path == "/api/essay/roster-import-apply":
            result = data.apply_roster_import(actor, payload)
        else:
            result = data.save_student(actor, payload)
        handler.send_json(200, result)
    except Exception as error:
        handler.identity_error(error)
    return True
