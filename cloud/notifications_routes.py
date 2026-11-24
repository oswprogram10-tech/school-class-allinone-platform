"""Authenticated notification preferences and browser subscription routes."""


ROUTES = {
    "/api/essay/notifications/settings": "settings",
    "/api/essay/notifications/push-subscribe": "push-subscribe",
    "/api/essay/notifications/push-unsubscribe": "push-unsubscribe",
    "/api/essay/notifications/preferences": "preferences",
    "/api/essay/notifications/email-request": "email-request",
    "/api/essay/notifications/email-verify": "email-verify",
    "/api/essay/notifications/email-use-account": "email-use-account",
}


def dispatch_notifications_route(handler, path, *, settings, identity_provider,
                                 guardian_provider, notification_provider):
    action = ROUTES.get(path)
    if action is None:
        return False
    if handler.command not in {"GET", "HEAD", "POST"}:
        handler.send_json(405, {"error": "허용되지 않은 요청입니다."})
        return True
    if handler.command == "POST" and handler.headers.get("Origin", "") != settings.public_origin:
        handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
        return True
    if action != "settings" and handler.command != "POST":
        handler.send_json(405, {"error": "허용되지 않은 요청입니다."})
        return True
    if action == "settings" and handler.command not in {"GET", "HEAD"}:
        handler.send_json(405, {"error": "허용되지 않은 요청입니다."})
        return True

    try:
        actor = _session(identity_provider, guardian_provider, handler.cookie_value())
        service = notification_provider()
        if action == "settings":
            handler.send_json(200, service.settings(actor))
            return True
        payload = handler.read_json(16 * 1024)
        if payload is None:
            return True
        if action == "push-subscribe":
            result = service.subscribe(actor, payload)
        elif action == "push-unsubscribe":
            result = service.unsubscribe(actor, payload)
        elif action == "preferences":
            result = service.save_preferences(actor, payload)
        elif action == "email-request":
            result = service.request_email_verification(actor, payload)
        elif action == "email-use-account":
            result = service.use_account_email(actor, payload)
        else:
            result = service.verify_email(actor, payload)
        handler.send_json(200, result)
    except Exception as error:
        handler.identity_error(error)
    return True


def _session(identity_provider, guardian_provider, cookie):
    try:
        actor = identity_provider().session(cookie)
        if actor.get("role") in {"teacher", "student"}:
            return actor
    except Exception as identity_error:
        first_error = identity_error
    else:
        first_error = None
    try:
        actor = guardian_provider().session(cookie)
        if actor.get("role") == "guardian":
            return actor
    except Exception:
        if first_error is not None:
            raise first_error
        raise
    if first_error is not None:
        raise first_error
    from .identity import IdentityError
    raise IdentityError("교사·학생·보호자 계정으로 로그인해 주세요.", 403, "ACCESS_DENIED")
