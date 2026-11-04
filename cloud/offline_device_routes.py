"""Cookie-authenticated code issuance; native redemption carries only a one-time code."""
import logging
from .identity import IdentityError
from .offline_submissions import receive


def _submission_error(handler, error):
    if error.code == "CONCURRENT_MODIFICATION":
        body = {"error": str(error), "code": error.code}
        try:
            handler.send_json(503, body, headers=(("Retry-After", "2"),))
        except TypeError:
            handler.send_json(503, body)
        return
    snapshot = getattr(error, "remote_snapshot", None)
    if snapshot is not None:
        handler.send_json(error.status, {"error": str(error), "code": error.code, "remote_snapshot": snapshot})
    else:
        handler.identity_error(error)


def dispatch_offline_device_route(handler, path, *, settings, identity_provider, guardian_provider, service_provider, role_provider=None):
    if path == "/api/offline/v1/submissions":
        if handler.command != "POST": handler.send_json(405, {"code":"METHOD_REJECTED"});return True
        if handler.headers.get("Origin", "") not in {"", settings.public_origin}:
            handler.send_json(403, {"code":"ORIGIN_REJECTED"});return True
        payload = handler.read_json(2621440)
        if payload is not None:
            try: handler.send_json(200, receive(service_provider(), payload))
            except IdentityError as error: _submission_error(handler, error)
            except Exception as error:
                logging.getLogger(__name__).warning("offline submission failed: %s", type(error).__name__)
                handler.send_json(503, {"code":"OFFLINE_SUBMISSION_UNAVAILABLE"})
        return True
    if path == "/api/offline/v1/roles/exchange":
        if handler.command != "POST": handler.send_json(405, {"code":"METHOD_REJECTED"});return True
        if handler.headers.get("Origin", "") not in {"", settings.public_origin}:
            handler.send_json(403, {"code":"ORIGIN_REJECTED"});return True
        payload = handler.read_json(262144)
        if payload is not None:
            try:
                if role_provider is None: raise IdentityError("역할 자료 연결을 준비 중입니다.", 503, "OFFLINE_NOT_CONFIGURED")
                handler.send_json(200, role_provider().exchange(payload))
            except IdentityError as error: handler.identity_error(error)
            except Exception: handler.send_json(503, {"code":"OFFLINE_ROLE_UNAVAILABLE"})
        return True
    if path == "/api/offline/v1/lessons/prepare":
        if handler.command != "POST": handler.send_json(405, {"error":"method rejected"});return True
        if handler.headers.get("Origin", "") not in {"", settings.public_origin}:
            handler.send_json(403, {"code":"ORIGIN_REJECTED"});return True
        payload=handler.read_json(131072)
        if payload is not None:
            try: handler.send_json(200, service_provider().prepare_lessons(payload))
            except IdentityError as error: handler.identity_error(error)
            except Exception: handler.send_json(503, {"code":"OFFLINE_LESSON_UNAVAILABLE"})
        return True
    if path == "/api/offline/v1/devices/assignments" and handler.command in {"GET", "HEAD"}:
        try: handler.send_json(200, service_provider().available_assignments(identity_provider().session(handler.cookie_value())))
        except IdentityError as error: handler.identity_error(error)
        except Exception: handler.send_json(503, {"code":"OFFLINE_LESSON_UNAVAILABLE"})
        return True
    if not path.startswith("/api/offline/v1/devices/"):
        return False
    if path == "/api/offline/v1/devices/capabilities" and handler.command in {"GET", "HEAD"}:
        try:
            handler.send_json(200, service_provider().capabilities())
        except Exception:
            handler.send_json(503, {"registration_enabled": False, "code": "OFFLINE_NOT_CONFIGURED"})
        return True
    if handler.command != "POST":
        handler.send_json(405, {"error": "허용되지 않은 요청입니다."})
        return True
    known = {"/api/offline/v1/devices/code", "/api/offline/v1/devices/redeem"}
    if path not in known:
        handler.send_json(404, {"error": "요청한 기능을 찾을 수 없습니다."})
        return True
    origin = handler.headers.get("Origin", "")
    if (path.endswith("/code") and origin != settings.public_origin) or (path.endswith("/redeem") and origin not in {"", settings.public_origin}):
        handler.send_json(403, {"error": "허용된 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
        return True
    payload = handler.read_json(16 * 1024)
    if payload is None:
        return True
    try:
        service = service_provider()
        service.ready()
        if path.endswith("/code"):
            app_id = payload.get("app_id") if isinstance(payload, dict) else None
            actor = guardian_provider().session(handler.cookie_value()) if app_id == "com.thinkgrow.offline.parent" else identity_provider().session(handler.cookie_value())
            result = service.issue_code(actor, payload)
        else:
            result = service.redeem(payload)
        handler.send_json(200, result)
    except IdentityError as error:
        handler.identity_error(error)
    except Exception:
        handler.send_json(503, {"error": "기기 등록을 완료하지 못했습니다. 같은 기기로 다시 시도해 주세요.", "code": "OFFLINE_DEVICE_UNAVAILABLE"})
    return True
