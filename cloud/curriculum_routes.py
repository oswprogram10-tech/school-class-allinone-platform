"""HTTP route dispatch for curriculum catalog endpoints."""
from urllib.parse import parse_qs, urlsplit


def dispatch_curriculum_route(handler, path, *, settings, identity_provider, data_provider):
    reads = {"/api/essay/curriculum"}
    writes = {
        "/api/essay/curriculum-preview",
        "/api/essay/curriculum-import",
        "/api/essay/curriculum-archive",
    }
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
            max_bytes = 256 * 1024 if path in {"/api/essay/curriculum-preview", "/api/essay/curriculum-import"} else 16 * 1024
            payload = handler.read_json(max_bytes=max_bytes)
            if payload is None:
                return True
        actor = identity_provider().session(handler.cookie_value())
        data = data_provider()
        if path == "/api/essay/curriculum":
            query = parse_qs(urlsplit(handler.path).query)
            result = data.curriculum_search(
                actor,
                query=query.get("query", [""])[0],
                subject=query.get("subject", [""])[0],
                grade_band=query.get("grade_band", [""])[0],
                release_id=query.get("release_id", [""])[0],
                offset=query.get("offset", ["0"])[0],
                selected=query.get("selected", [""])[0],
            )
        elif path == "/api/essay/curriculum-preview":
            result = data.curriculum_preview(actor, payload)
        elif path == "/api/essay/curriculum-import":
            result = data.curriculum_import(actor, payload)
        elif path == "/api/essay/curriculum-archive":
            result = data.curriculum_archive(actor, payload)
        else:
            return False
        handler.send_json(200, result)
    except Exception as error:
        handler.identity_error(error)
    return True
