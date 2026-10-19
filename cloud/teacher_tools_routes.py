"""HTTP route dispatch for teacher drafts, libraries, and archived problems."""
from urllib.parse import parse_qs, urlsplit


def dispatch_teacher_tools_route(handler, path, *, settings, identity_provider, tools_provider):
    action = path.removeprefix("/api/essay/")
    reads = {"drafts", "library", "archived-problems"}
    writes = {"problem-draft", "library-save", "problem-archive"}
    if not ((handler.command == "GET" and action in reads) or (handler.command == "POST" and action in writes)):
        return False
    try:
        actor = identity_provider().session(handler.cookie_value())
        if handler.command == "POST":
            if handler.headers.get("Origin", "") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True
            payload = handler.read_json(256 * 1024)
            if payload is None:
                return True
            result = tools_provider().write(actor, action, payload)
        else:
            result = tools_provider().read(actor, action, parse_qs(urlsplit(handler.path).query))
        handler.send_json(200, result)
    except Exception as error:
        handler.identity_error(error)
    return True
