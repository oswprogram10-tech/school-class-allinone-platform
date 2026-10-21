"""HTTP routes for the legacy-classroom diagnostic migration."""
from urllib.parse import parse_qs, urlsplit
import uuid


READ_ACTIONS = frozenset({
    "diagnostic-state", "diagnostic-sessions", "diagnostic-events", "diagnostic-submissions",
})
WRITE_ACTIONS = frozenset({
    "diagnostic-session", "diagnostic-submit", "diagnostic-message",
})


def dispatch_classroom_diagnostic_route(handler, path, *, settings, identity_provider,
                                        service_provider):
    legacy_poll = path == "/api/poll" and handler.command in {"GET", "HEAD"}
    legacy_message = path == "/api/message" and handler.command == "POST"
    if not path.startswith("/api/essay/") and not (legacy_poll or legacy_message):
        return False
    action = path.removeprefix("/api/essay/") if path.startswith("/api/essay/") else path
    read = handler.command in {"GET", "HEAD"} and action in READ_ACTIONS
    write = handler.command == "POST" and action in WRITE_ACTIONS
    read = read or legacy_poll
    write = write or legacy_message
    if not (read or write):
        return False
    try:
        actor = identity_provider().session(handler.cookie_value())
        service = service_provider()
        if write:
            origin = handler.headers.get("Origin", "")
            if origin != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True
            payload = handler.read_json(24 * 1024)
            if payload is None:
                return True
            if legacy_message:
                message_type = payload.get("type")
                if message_type == "STUDENT_SUBMIT":
                    report = payload.get("report")
                    answer = report.get("student_submission") if isinstance(report, dict) else None
                    if not isinstance(answer, str):
                        handler.send_json(400, {"error": "학생 제출 내용이 필요합니다.", "code": "INVALID_REQUEST"})
                        return True
                    request_id = payload.get("request_id")
                    if not isinstance(request_id, str) or not request_id:
                        request_id = uuid.uuid5(uuid.NAMESPACE_URL,
                            str(payload.get("session_id", "")) + "\0"
                            + str(actor.get("id", "")) + "\0" + answer).hex
                    result = service.submit(actor, {
                        "class_id": payload.get("class_id"),
                        "session_id": payload.get("session_id"),
                        "request_id": request_id,
                        "answer": answer,
                    })
                else:
                    result = service.message(actor, payload)
                handler.send_json(200, {"status": "received", "id": result.get("event_id"), **result})
                return True
            if action == "diagnostic-session":
                if payload.get("action") == "start":
                    result = service.start_session(actor, payload)
                elif payload.get("action") == "end":
                    result = service.end_session(actor, payload)
                else:
                    handler.send_json(400, {"error": "수업 진단 동작을 확인해 주세요.", "code": "INVALID_ACTION"})
                    return True
            elif action == "diagnostic-submit":
                result = service.submit(actor, payload)
            else:
                result = service.message(actor, payload)
            handler.send_json(200, result)
            return True

        query = parse_qs(urlsplit(handler.path).query)
        value = lambda name: query.get(name, [""])[0]
        if legacy_poll:
            result = service.get_events(actor, value("class_id"), value("session_id"), value("since") or 0)
            handler.send_json(200, {"messages": result["events"], "next_cursor": result["next_cursor"]})
            return True
        if action == "diagnostic-state":
            result = service.get_state(actor, value("class_id") or None)
        elif action == "diagnostic-sessions":
            if actor.get("role") != "student":
                handler.send_json(403, {"error": "학생 권한이 필요합니다.", "code": "STUDENT_REQUIRED"})
                return True
            result = service.get_state(actor)
        elif action == "diagnostic-events":
            result = service.get_events(actor, value("class_id"), value("session_id"), value("since") or 0)
        else:
            result = service.get_submissions(actor, value("class_id"), value("session_id"))
        handler.send_json(200, result)
    except Exception as error:
        handler.identity_error(error)
    return True
