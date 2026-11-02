"""HTTP adapter for common question-set game modes."""
from urllib.parse import parse_qs, urlsplit


GET_ACTIONS = {"content-library", "content-sets", "content-run", "content-session"}
POST_ACTIONS = {"content-sets", "content-start", "content-stop", "content-answer", "content-sync"}


def dispatch_game_content_route(handler, path, *, settings, identity_provider, service_provider):
    prefix = "/api/games/"
    if not path.startswith(prefix):
        return False
    action = path[len(prefix):]
    allowed = GET_ACTIONS if handler.command in {"GET", "HEAD"} else POST_ACTIONS if handler.command == "POST" else set()
    if action not in allowed:
        return False
    try:
        actor = identity_provider().session(handler.cookie_value())
        service = service_provider()
        if handler.command in {"GET", "HEAD"}:
            query = parse_qs(urlsplit(handler.path).query)
            value = lambda name: query.get(name, [""])[0]
            if action == "content-library":
                result = service.library(actor, value("class_id"))
            elif action == "content-sets":
                result = {"sets": service.list_sets(actor, value("class_id"))}
            elif action == "content-run":
                result = service.run(actor, value("game_id"), value("class_id"))
            else:
                result = service.teacher_session(actor, value("class_id"), value("game_id"))
            handler.send_json(200, result)
            return True

        if handler.headers.get("Origin", "") and handler.headers.get("Origin", "") != settings.public_origin:
            handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
            return True
        payload = handler.read_json(512 * 1024)
        if payload is None:
            return True
        if action == "content-sets":
            result = service.create_set(actor, payload)
        elif action == "content-start":
            result = service.start(actor, payload)
        elif action == "content-stop":
            result = service.stop(actor, payload)
        elif action == "content-sync":
            result = service.sync_records(actor, payload.get("class_id"), payload)
        else:
            result = service.submit_answer(actor, payload)
        handler.send_json(200, result)
        return True
    except Exception as error:
        handler.identity_error(error)
        return True
