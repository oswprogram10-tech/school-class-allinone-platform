"""HTTP route dispatch for the classroom toolkit (공통 수업 도구) API."""
from urllib.parse import parse_qs, urlsplit

READ_ACTIONS = frozenset({
    "toolkit-state",
})

WRITE_ACTIONS = frozenset({
    "toolkit-timer",
    "toolkit-focus",
    "toolkit-board",
    "toolkit-picker",
})


def dispatch_classroom_toolkit_route(handler, path, *, settings, identity_provider,
                                     classroom_toolkit_provider):
    if not path.startswith("/api/essay/"):
        return False
    action = path.removeprefix("/api/essay/")
    read = handler.command in {"GET", "HEAD"} and action in READ_ACTIONS
    write = handler.command == "POST" and action in WRITE_ACTIONS
    if not (read or write):
        return False

    try:
        actor = identity_provider().session(handler.cookie_value())
        service = classroom_toolkit_provider()
        if write:
            if handler.headers.get("Origin", "") and handler.headers.get("Origin", "") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True
            payload = handler.read_json(512 * 1024)
            if payload is None:
                return True
            if action == "toolkit-timer":
                res = service.toolkit_timer(actor, payload)
            elif action == "toolkit-focus":
                res = service.toolkit_focus(actor, payload)
            elif action == "toolkit-board":
                res = service.toolkit_board(actor, payload)
            elif action == "toolkit-picker":
                res = service.toolkit_picker(actor, payload)
            else:
                return False
            handler.send_json(200, res)
        else:
            query = parse_qs(urlsplit(handler.path).query)
            class_id = query.get("class_id", [""])[0] or None
            handler.send_json(200, service.get_toolkit_state(actor, class_id))
    except Exception as error:
        handler.identity_error(error)
    return True
