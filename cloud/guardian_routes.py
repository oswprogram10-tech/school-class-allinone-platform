"""HTTP routes for parent sign-in and explicitly approved guardian sharing."""
from urllib.parse import parse_qs, urlsplit


PUBLIC_POSTS = {
    "/api/essay/guardian/register", "/api/essay/guardian/login",
    "/api/essay/guardian/password-reset", "/api/essay/guardian/logout",
}
GUARDIAN_POSTS = {"/api/essay/guardian/accept-invite"}
TEACHER_POSTS = {
    "/api/essay/guardian/invite", "/api/essay/guardian/link-decision",
    "/api/essay/guardian/portfolio", "/api/essay/guardian/report",
    "/api/essay/guardian/report-revoke",
}
TEACHER_GETS = {"/api/essay/guardian/links", "/api/essay/guardian/reports"}
GUARDIAN_GETS = {"/api/essay/guardian/session", "/api/essay/guardian/home"}


def dispatch_guardian_route(handler, path, *, settings, identity_provider,
                             service_provider, account_setup_provider):
    if not path.startswith("/api/essay/guardian/"):
        return False
    if handler.command not in {"GET", "HEAD", "POST"}:
        handler.send_json(405, {"error": "허용되지 않은 요청입니다."})
        return True
    if handler.command == "POST" and path not in PUBLIC_POSTS | GUARDIAN_POSTS | TEACHER_POSTS:
        handler.send_json(404, {"error": "요청한 화면을 찾을 수 없습니다."})
        return True
    if handler.command in {"GET", "HEAD"} and path not in GUARDIAN_GETS | TEACHER_GETS:
        handler.send_json(404, {"error": "요청한 화면을 찾을 수 없습니다."})
        return True
    if handler.command == "POST" and handler.headers.get("Origin", "") != settings.public_origin:
        handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
        return True

    try:
        service = service_provider()
        if handler.command == "POST":
            payload = handler.read_json(16 * 1024)
            if payload is None:
                return True
            remote = handler.client_address[0]
            if path == "/api/essay/guardian/register":
                handler.send_json(201, service.register(payload, remote))
            elif path == "/api/essay/guardian/login":
                profile, cookie = service.login(payload, remote)
                handler.send_json(200, profile, (("Set-Cookie", service.identity.cookie_header(cookie, settings.mode == "cloud")),))
            elif path == "/api/essay/guardian/password-reset":
                handler.send_json(200, service.password_reset(payload, remote))
            elif path == "/api/essay/guardian/logout":
                handler.send_json(200, {}, (("Set-Cookie", service.identity.cookie_header("", settings.mode == "cloud")),))
            elif path in GUARDIAN_POSTS:
                guardian = service.session(handler.cookie_value())
                handler.send_json(200, service.accept_invite(guardian, payload))
            elif path in TEACHER_POSTS:
                actor = identity_provider().session(handler.cookie_value())
                if settings.onboarding_required:
                    account_setup_provider().require_access(actor)
                if path == "/api/essay/guardian/invite":
                    result = service.create_invite(actor, payload)
                elif path == "/api/essay/guardian/link-decision":
                    result = service.decide_link(actor, payload)
                elif path == "/api/essay/guardian/portfolio":
                    result = service.portfolio_for_teacher(actor, payload)
                elif path == "/api/essay/guardian/report":
                    result = service.publish_report(actor, payload)
                else:
                    result = service.revoke_report(actor, payload)
                handler.send_json(200, result)
            return True

        if path == "/api/essay/guardian/session":
            handler.send_json(200, service.session(handler.cookie_value()))
        elif path == "/api/essay/guardian/home":
            handler.send_json(200, service.home(service.session(handler.cookie_value())))
        elif path in TEACHER_GETS:
            actor = identity_provider().session(handler.cookie_value())
            if settings.onboarding_required:
                account_setup_provider().require_access(actor)
            query = parse_qs(urlsplit(handler.path).query)
            class_id = query.get("class_id", [""])[0]
            result = (service.list_links(actor, class_id) if path.endswith("/links")
                      else service.list_reports(actor, class_id))
            handler.send_json(200, result)
        return True
    except Exception as error:
        handler.identity_error(error)
        return True
