"""Routes for short-lived, synthetic-only network diagnostic sessions."""
from urllib.parse import parse_qs, urlsplit


TEACHER_WRITES = {
    "/api/essay/network-test-create": "create",
    "/api/essay/network-test-close": "close",
}
PUBLIC_WRITES = {
    "/api/essay/network-test-join": "join",
    "/api/essay/network-test-ping": "ping",
    "/api/essay/network-test-report": "report",
}


def dispatch_network_diagnostics_route(handler, path, *, settings, identity_provider, service_provider):
    if path == "/api/essay/network-test-status" and handler.command == "GET":
        try:
            actor = identity_provider().session(handler.cookie_value())
            run_id = parse_qs(urlsplit(handler.path).query).get("run_id", [""])[0]
            handler.send_json(200, service_provider().status(actor, run_id))
        except Exception as error:
            handler.identity_error(error)
        return True
    if handler.command != "POST" or path not in TEACHER_WRITES | PUBLIC_WRITES:
        return False
    if handler.headers.get("Origin", "") != settings.public_origin:
        handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
        return True
    payload = handler.read_json(16 * 1024)
    if payload is None:
        return True
    try:
        service = service_provider()
        if path in TEACHER_WRITES:
            actor = identity_provider().session(handler.cookie_value())
            result = getattr(service, TEACHER_WRITES[path])(actor, payload)
        else:
            result = getattr(service, PUBLIC_WRITES[path])(payload)
        handler.send_json(200, result)
    except Exception as error:
        handler.identity_error(error)
    return True
