"""Dedicated migration-only transport; ordinary session APIs never accept its tokens."""
from urllib.parse import parse_qs, urlsplit
from .direct_migration import fail


def dispatch_direct_migration(handler, path, *, services, settings):
    prefix = "/api/migration/v3/"
    if not path.startswith(prefix):
        return False
    try:
        if handler.command != "POST":
            fail("POST 요청만 허용됩니다.", "METHOD_NOT_ALLOWED", 405)
        if settings.service_state != "active":
            fail("점검 중에는 이관할 수 없습니다.", "MAINTENANCE_READ_ONLY", 503)
        action = path[len(prefix):]
        if action == "file-chunk":
            query = parse_qs(urlsplit(handler.path).query)
            payload = {k: v[0] for k, v in query.items()}
        else:
            payload = handler.read_json(512*1024)
            if payload is None:
                return True
        if not isinstance(payload, dict):
            fail("요청 형식을 확인해 주세요.")
        service = services.direct_migration()
        if action == "pair-start":
            result = service.pair_start(payload, handler.client_address[0])
        elif action == "exchange":
            result = service.exchange(payload)
        else:
            authorization = handler.headers.get("Authorization", "")
            if action in {"approve", "review", "cleanup"} or (action == "status" and not authorization):
                if handler.headers.get("Origin", "") != settings.public_origin:
                    fail("허용된 사이트에서 요청해 주세요.", "ORIGIN_REJECTED", 403)
                actor = services.identity().session(handler.cookie_value())
                service.teacher(actor)
            else:
                actor = service.token_actor(authorization, payload.get("job_id"))
            if settings.onboarding_required:
                services.account_setup().require_access(actor)
            if action == "approve":
                import hashlib
                expected = hashlib.sha256(str(payload.get("pair_id", "")).encode()).hexdigest()[:8].upper()
                if payload.get("verification_code") != expected:
                    fail("로컬 앱에 표시된 확인 코드를 입력해 주세요.")
                result = service.approve(actor, payload)
            elif action == "choices":
                rooms = [c for c in services.classroom_data().list_classes(actor) if c.get("owner_id") == actor["id"]]
                students = []
                if payload.get("class_id"):
                    if payload["class_id"] not in {c["id"] for c in rooms}:
                        fail("담당 학급만 선택할 수 있습니다.", "ACCESS_DENIED", 403)
                    students = services.classroom_data().list_students(actor, payload["class_id"])
                result = {"classes": [{k:c.get(k) for k in ("id","name")} for c in rooms],
                          "students": [{k:s.get(k) for k in ("id","name","number")} for s in students]}
            elif action == "file-chunk":
                try:
                    length = int(handler.headers.get("Content-Length", "0"))
                    offset = int(payload.get("offset", "-1"))
                except (ValueError, TypeError):
                    fail("파일 전송 길이를 확인해 주세요.")
                if not 0 < length <= 1024*1024:
                    fail("파일 청크는 1MiB 이내여야 합니다.", status=413)
                content = handler.rfile.read(length)
                if len(content) != length:
                    fail("전송 파일이 중간에 끊겼습니다.")
                result = service.file_chunk(actor, payload["job_id"], payload.get("file_id"), offset, content)
            elif action == "status":
                result = service.status(actor, payload.get("job_id"), payload.get("after_assignment"))
            elif action in {"upload", "preview", "confirm", "step", "cancel", "review", "cleanup"}:
                result = getattr(service, action)(actor, payload)
            else:
                fail("지원하지 않는 이관 경로입니다.", "NOT_FOUND", 404)
        handler.send_json(200, result, headers=(("Cache-Control", "no-store"),))
    except Exception as error:
        handler.identity_error(error)
    return True
