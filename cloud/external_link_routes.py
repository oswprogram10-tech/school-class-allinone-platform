"""HTTP routes for B20 class external lesson links."""
from urllib.parse import parse_qs, urlsplit

READ_PATH = "/api/essay/external-links"
STUDENT_READ_PATH = "/api/essay/external-links-student"
WRITE_PATHS = {
    "/api/essay/external-links-create",
    "/api/essay/external-links-update",
    "/api/essay/external-links-revoke",
    "/api/essay/external-links-host-request",
    "/api/essay/external-links-open",
}


def dispatch_external_link_route(handler, path, *, settings, identity_provider,
                                 service_provider):
    if path in {READ_PATH, STUDENT_READ_PATH}:
        if handler.command not in {"GET", "HEAD"}:
            return False
    elif path in WRITE_PATHS:
        if handler.command != "POST":
            return False
    else:
        return False
    try:
        payload = {}
        if handler.command == "POST":
            if handler.headers.get("Origin", "") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.",
                                        "code": "ORIGIN_REJECTED"})
                return True
            payload = handler.read_json(max_bytes=32 * 1024)
            if payload is None:
                return True
        actor = identity_provider().session(handler.cookie_value())
        service = service_provider()
        if path == READ_PATH:
            class_id = parse_qs(urlsplit(handler.path).query).get("class_id", [""])[0]
            result = service.teacher_state(actor, class_id)
        elif path == STUDENT_READ_PATH:
            class_id = parse_qs(urlsplit(handler.path).query).get("class_id", [""])[0]
            result = service.student_links(actor, class_id)
        elif path == "/api/essay/external-links-create":
            result = service.create_link(actor, payload)
        elif path == "/api/essay/external-links-update":
            result = service.update_link(actor, payload)
        elif path == "/api/essay/external-links-revoke":
            result = service.revoke_link(actor, payload)
        elif path == "/api/essay/external-links-host-request":
            result = service.request_host(actor, payload)
        else:
            result = service.open_link(actor, payload)
        handler.send_json(200, result, headers=(("Cache-Control", "no-store"),))
    except Exception as error:
        handler.identity_error(error)
    return True
