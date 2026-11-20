"""HTTP routes for parent sign-in and explicitly approved guardian sharing."""
from urllib.parse import parse_qs, urlsplit


PUBLIC_POSTS = {
    "/api/essay/guardian/register", "/api/essay/guardian/login",
    "/api/essay/guardian/password-reset", "/api/essay/guardian/logout",
}
GUARDIAN_POSTS = {
    "/api/essay/guardian/accept-invite", "/api/essay/guardian/message-reply",
    "/api/essay/guardian/inbox-read", "/api/essay/guardian/notice-read",
    "/api/essay/guardian/notice-reply",
    "/api/essay/guardian/absence-notice", "/api/essay/guardian/absence-notice-cancel",
}
TEACHER_POSTS = {
    "/api/essay/guardian/invite", "/api/essay/guardian/link-decision",
    "/api/essay/guardian/portfolio", "/api/essay/guardian/report",
    "/api/essay/guardian/report-revoke", "/api/essay/guardian/message-send",
    "/api/essay/guardian/messages-read", "/api/essay/guardian/message-translate",
    "/api/essay/guardian/message-translation-preview",
    "/api/essay/guardian/message-translation-save", "/api/essay/guardian/notice-publish",
    "/api/essay/guardian/notice-revoke",
    "/api/essay/guardian/wellbeing-summary",
    "/api/essay/guardian/wellbeing-summary-revoke",
}
TEACHER_GETS = {
    "/api/essay/guardian/links", "/api/essay/guardian/reports",
    "/api/essay/guardian/messages", "/api/essay/guardian/notices",
    "/api/essay/guardian/wellbeing-summaries",
}
GUARDIAN_GETS = {"/api/essay/guardian/session", "/api/essay/guardian/home",
                 "/api/essay/guardian/inbox", "/api/essay/guardian/attendance",
                 "/api/essay/guardian/class-notes", "/api/essay/guardian/absence-notices"}


def dispatch_guardian_route(handler, path, *, settings, identity_provider,
                             service_provider, account_setup_provider,
                             engagement_provider=None, school_life_provider=None):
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
                if path == "/api/essay/guardian/accept-invite":
                    result = service.accept_invite(guardian, payload)
                elif path == "/api/essay/guardian/absence-notice":
                    result = _school_life(school_life_provider).create_notice(guardian, payload)
                elif path == "/api/essay/guardian/absence-notice-cancel":
                    result = _school_life(school_life_provider).cancel_notice(guardian, payload)
                elif path == "/api/essay/guardian/message-reply":
                    result = _engagement(engagement_provider).send_guardian_message(guardian, payload)
                elif path == "/api/essay/guardian/inbox-read":
                    result = _engagement(engagement_provider).mark_guardian_read(guardian, payload)
                elif path == "/api/essay/guardian/notice-read":
                    result = _engagement(engagement_provider).mark_notice_read(guardian, payload)
                else:
                    result = _engagement(engagement_provider).reply_notice(guardian, payload)
                handler.send_json(200, result)
            elif path in TEACHER_POSTS:
                actor = identity_provider().session(handler.cookie_value())
                if settings.onboarding_required:
                    account_setup_provider().require_access(actor)
                if path.startswith("/api/essay/guardian/message") or path.startswith("/api/essay/guardian/notice"):
                    engagement = _engagement(engagement_provider)
                    if path == "/api/essay/guardian/message-send":
                        result = engagement.send_message(actor, payload)
                    elif path == "/api/essay/guardian/messages-read":
                        result = engagement.mark_teacher_read(actor, payload)
                    elif path == "/api/essay/guardian/message-translate":
                        result = engagement.translate_message(actor, payload)
                    elif path == "/api/essay/guardian/message-translation-preview":
                        result = engagement.preview_translation(actor, payload)
                    elif path == "/api/essay/guardian/message-translation-save":
                        result = engagement.save_translation(actor, payload)
                    elif path == "/api/essay/guardian/notice-publish":
                        result = engagement.publish_notice(actor, payload)
                    else:
                        result = engagement.revoke_notice(actor, payload)
                elif path == "/api/essay/guardian/invite":
                    result = service.create_invite(actor, payload)
                elif path == "/api/essay/guardian/link-decision":
                    result = service.decide_link(actor, payload)
                elif path == "/api/essay/guardian/portfolio":
                    result = service.portfolio_for_teacher(actor, payload)
                elif path == "/api/essay/guardian/report":
                    result = service.publish_report(actor, payload)
                elif path == "/api/essay/guardian/wellbeing-summary":
                    result = service.publish_wellbeing_summary(actor, payload)
                elif path == "/api/essay/guardian/wellbeing-summary-revoke":
                    result = service.revoke_wellbeing_summary(actor, payload)
                else:
                    result = service.revoke_report(actor, payload)
                handler.send_json(200, result)
            return True

        if path == "/api/essay/guardian/session":
            handler.send_json(200, service.session(handler.cookie_value()))
        elif path == "/api/essay/guardian/home":
            handler.send_json(200, service.home(service.session(handler.cookie_value())))
        elif path in {"/api/essay/guardian/attendance", "/api/essay/guardian/class-notes",
                      "/api/essay/guardian/absence-notices"}:
            guardian = service.session(handler.cookie_value())
            query = parse_qs(urlsplit(handler.path).query)
            life = _school_life(school_life_provider)
            link_id = query.get("link_id", [""])[0]
            if path.endswith("/attendance"):
                handler.send_json(200, life.guardian_attendance(guardian, link_id, query.get("month", [""])[0]))
            elif path.endswith("/class-notes"):
                handler.send_json(200, life.guardian_class_notes(guardian, link_id))
            else:
                handler.send_json(200, life.guardian_notices(guardian, link_id))
        elif path == "/api/essay/guardian/inbox":
            engagement = _engagement(engagement_provider)
            handler.send_json(200, engagement.guardian_inbox(service.session(handler.cookie_value())))
        elif path in TEACHER_GETS:
            actor = identity_provider().session(handler.cookie_value())
            if settings.onboarding_required:
                account_setup_provider().require_access(actor)
            query = parse_qs(urlsplit(handler.path).query)
            class_id = query.get("class_id", [""])[0]
            if path.endswith("/messages"):
                handler.send_json(200, _engagement(engagement_provider).teacher_messages(
                    actor, query.get("link_id", [""])[0]))
            elif path.endswith("/notices"):
                handler.send_json(200, _engagement(engagement_provider).teacher_notices(actor, class_id))
            else:
                if path.endswith("/links"):
                    result = service.list_links(actor, class_id)
                elif path.endswith("/wellbeing-summaries"):
                    result = service.list_wellbeing_summaries(actor, class_id)
                else:
                    result = service.list_reports(actor, class_id)
                handler.send_json(200, result)
        return True
    except Exception as error:
        handler.identity_error(error)
        return True


def _engagement(provider):
    if provider is None:
        from .identity import IdentityError
        raise IdentityError("보호자 메시지·가정통신문 서비스를 사용할 수 없습니다.", 503, "SERVICE_UNAVAILABLE")
    return provider()


def _school_life(provider):
    if provider is None:
        from .identity import IdentityError
        raise IdentityError("보호자 출결·알림장 서비스를 사용할 수 없습니다.", 503, "SERVICE_UNAVAILABLE")
    return provider()
