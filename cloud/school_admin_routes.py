"""HTTP routes for the B05 school dashboard and its provisioning contract."""
from urllib.parse import parse_qs, urlsplit

from .internal_service_auth import require_admin_directory_service

DASHBOARD_PATH = "/api/essay/school-admin/dashboard"
CLASS_PATH = "/api/essay/school-admin/class"
SESSION_PATH = "/api/essay/school-admin/session"
LOGIN_PATH = "/api/essay/school-admin/login"
LOGOUT_PATH = "/api/essay/school-admin/logout"
PROVISION_PATH = "/api/internal/admin/school-admins"
HOSTS_PATH = "/api/essay/school-admin/external-hosts"
HOST_DECISION_PATH = "/api/essay/school-admin/external-hosts/decision"
HOST_REVOKE_PATH = "/api/essay/school-admin/external-hosts/revoke"
TEACHER_REQUESTS_PATH = "/api/essay/school-admin/teacher-requests"
TEACHER_DECISION_PATH = "/api/essay/school-admin/teacher-requests/decision"
TEACHERS_PATH = "/api/essay/school-admin/teachers"
TEACHER_DEACTIVATE_PATH = "/api/essay/school-admin/teachers/deactivate"
TEACHER_REACTIVATE_PATH = "/api/essay/school-admin/teachers/reactivate"

PUBLIC_PATHS = frozenset({DASHBOARD_PATH, CLASS_PATH, SESSION_PATH, LOGIN_PATH, LOGOUT_PATH})
HOST_PATHS = frozenset({HOSTS_PATH, HOST_DECISION_PATH, HOST_REVOKE_PATH})
TEACHER_READ_PATHS = frozenset({TEACHER_REQUESTS_PATH, TEACHERS_PATH})
TEACHER_WRITE_PATHS = frozenset({TEACHER_DECISION_PATH, TEACHER_DEACTIVATE_PATH,
                                 TEACHER_REACTIVATE_PATH})


def dispatch_school_admin_route(handler, path, *, settings, identity_provider,
                                dashboard_provider, provisioning_provider,
                                external_links_provider=None, teachers_provider=None):
    if path == PROVISION_PATH:
        return _provision(handler, settings, provisioning_provider)
    if path in TEACHER_READ_PATHS | TEACHER_WRITE_PATHS:
        return _teachers(handler, path, settings=settings, identity_provider=identity_provider,
                         teachers_provider=teachers_provider)
    if path in HOST_PATHS:
        return _external_hosts(handler, path, settings=settings,
                               identity_provider=identity_provider,
                               external_links_provider=external_links_provider)
    if path not in PUBLIC_PATHS:
        return False

    if path == LOGIN_PATH:
        if handler.command != "POST":
            handler.send_json(405, {"error": "Method not allowed", "code": "METHOD_NOT_ALLOWED"})
            return True
        if handler.headers.get("Origin", "") != settings.public_origin:
            handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.",
                                    "code": "ORIGIN_REJECTED"})
            return True
        payload = handler.read_json()
        if payload is None:
            return True
        try:
            profile, session = identity_provider().school_admin_login(
                payload, getattr(handler, "client_address", ("unknown", 0))[0])
            cookie = identity_provider().cookie_header(session, settings.mode == "cloud")
            handler.send_json(200, profile, (("Set-Cookie", cookie),))
        except Exception as error:
            handler.identity_error(error)
        return True

    if path == LOGOUT_PATH:
        if handler.command != "POST":
            handler.send_json(405, {"error": "Method not allowed", "code": "METHOD_NOT_ALLOWED"})
            return True
        if handler.headers.get("Origin", "") != settings.public_origin:
            handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.",
                                    "code": "ORIGIN_REJECTED"})
            return True
        cookie = identity_provider().cookie_header("", settings.mode == "cloud")
        handler.send_json(200, {}, (("Set-Cookie", cookie),))
        return True

    if handler.command not in {"GET", "HEAD"}:
        return False
    try:
        actor = identity_provider().session(handler.cookie_value())
        query = parse_qs(urlsplit(handler.path).query)
        if path == SESSION_PATH:
            handler.send_json(200, actor)
        elif path == CLASS_PATH:
            class_id = query.get("class_id", [""])[0]
            handler.send_json(200, dashboard_provider().class_detail(actor, class_id),
                              headers=(("Cache-Control", "no-store"),))
        else:
            days = query.get("days", ["28"])[0]
            handler.send_json(200, dashboard_provider().dashboard(actor, days))
    except Exception as error:
        handler.identity_error(error)
    return True


def _teachers(handler, path, *, settings, identity_provider, teachers_provider):
    """Teacher sign-up decisions, deactivation and reactivation for one school."""
    if path in TEACHER_READ_PATHS and handler.command not in {"GET", "HEAD"}:
        return False
    if path in TEACHER_WRITE_PATHS and handler.command != "POST":
        return False
    if teachers_provider is None:
        handler.send_json(503, {"error": "교사 관리 기능을 사용할 수 없습니다.",
                                "code": "SCHOOL_ADMIN_TEACHERS_UNAVAILABLE"})
        return True
    try:
        payload = {}
        if handler.command == "POST":
            if handler.headers.get("Origin", "") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.",
                                        "code": "ORIGIN_REJECTED"})
                return True
            payload = handler.read_json(max_bytes=16 * 1024)
            if payload is None:
                return True
        actor = identity_provider().session(handler.cookie_value())
        service = teachers_provider()
        if path == TEACHER_REQUESTS_PATH:
            status = parse_qs(urlsplit(handler.path).query).get("status", ["pending"])[0]
            result = service.list_requests(actor, status)
        elif path == TEACHERS_PATH:
            result = service.list_teachers(actor)
        elif path == TEACHER_DECISION_PATH:
            result = service.decide_request(actor, payload)
        elif path == TEACHER_REACTIVATE_PATH:
            result = service.reactivate_teacher(actor, payload)
        else:
            result = service.deactivate_teacher(actor, payload)
        handler.send_json(200, result, headers=(("Cache-Control", "no-store"),))
    except Exception as error:
        handler.identity_error(error)
    return True


def _external_hosts(handler, path, *, settings, identity_provider,
                    external_links_provider):
    if path == HOSTS_PATH and handler.command not in {"GET", "HEAD"}:
        return False
    if path != HOSTS_PATH and handler.command != "POST":
        return False
    if external_links_provider is None:
        handler.send_json(503, {"error": "외부 사이트 승인 기능을 사용할 수 없습니다.",
                                "code": "EXTERNAL_LINKS_UNAVAILABLE"})
        return True
    try:
        payload = {}
        if handler.command == "POST":
            if handler.headers.get("Origin", "") != settings.public_origin:
                handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.",
                                        "code": "ORIGIN_REJECTED"})
                return True
            payload = handler.read_json(max_bytes=16 * 1024)
            if payload is None:
                return True
        actor = identity_provider().session(handler.cookie_value())
        service = external_links_provider()
        if path == HOSTS_PATH:
            result = service.admin_hosts(actor)
        elif path == HOST_DECISION_PATH:
            result = service.admin_decide(actor, payload)
        else:
            result = service.admin_revoke(actor, payload)
        handler.send_json(200, result, headers=(("Cache-Control", "no-store"),))
    except Exception as error:
        handler.identity_error(error)
    return True


def _provision(handler, settings, provisioning_provider):
    if handler.command != "POST":
        handler.send_json(405, {"error": "Method not allowed", "code": "METHOD_NOT_ALLOWED"})
        return True
    try:
        require_admin_directory_service(handler.headers.get("Authorization", ""), settings)
        payload = handler.read_json()
        if payload is None:
            return True
        action = payload.get("action", "provision")
        if action == "provision" and getattr(settings, "service_state", "active") != "active":
            handler.send_json(503, {"error": "서비스 점검 중에는 계정을 지정할 수 없습니다.",
                                    "code": "MAINTENANCE_READ_ONLY"})
            return True
        service = provisioning_provider()
        if action == "provision":
            result = service.provision(payload)
        elif action == "deactivate":
            result = service.deactivate(payload)
        elif action == "list":
            result = service.list_admins(payload)
        else:
            handler.send_json(400, {"error": "처리 작업을 확인해 주세요.",
                                    "code": "INVALID_REQUEST"})
            return True
        handler.send_json(200, result)
    except Exception as error:
        handler.identity_error(error)
    return True
