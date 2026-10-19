"""HTTP route dispatch for first-run teacher and school policy setup."""


def dispatch_account_setup_route(handler, path, *, settings, identity_provider, setup_provider):
    reads = {"/api/essay/teacher-setup", "/api/essay/policy"}
    writes = {"/api/essay/teacher-setup-save", "/api/essay/login-measurement", "/api/essay/policy-save"}
    if not ((handler.command in {"GET", "HEAD"} and path in reads)
            or (handler.command == "POST" and path in writes)):
        return False
    try:
        payload = {}
        if handler.command == "POST":
            if handler.headers.get("Origin", "") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True
            payload = handler.read_json(64 * 1024)
            if payload is None:
                return True
        actor = identity_provider().session(handler.cookie_value())
        service = setup_provider()
        if path == "/api/essay/teacher-setup":
            result = service.get(actor)
        elif path == "/api/essay/teacher-setup-save":
            result = service.save(actor, payload)
        elif path == "/api/essay/login-measurement":
            result = service.measurement(actor, payload)
        elif path == "/api/essay/policy":
            result = service.policy_notice(actor)
        else:
            current = service.get(actor)
            result = service.save(actor, {"revision": current["revision"], "complete": current["completed"],
                "document": current["document"], "policy": payload.get("document", {}),
                "cloud_approvals": current["cloud_approvals"]})["policy"]
        handler.send_json(200, result)
    except Exception as error:
        handler.identity_error(error)
    return True
