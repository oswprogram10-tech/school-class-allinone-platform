"""HTTP dispatch for server-type game submissions, review, build, and session routing."""
from __future__ import annotations

import re
from urllib.parse import parse_qs, urlsplit
from typing import Any


def _request_integer(handler: Any, value: Any, field: str, *, default: Any = None):
    if value is None:
        value = default
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str) and re.fullmatch(r"0|[1-9][0-9]{0,8}", value):
        return int(value)
    handler.send_json(400, {"error": f"{field} 값은 정수여야 합니다.", "code": "INVALID_INTEGER"})
    return None


def dispatch_server_game_route(handler: Any, path: str, *, settings: Any, identity_provider: Any, server_game_service_provider: Any) -> bool:
    """Dispatches server-type game submission, review, build, and session requests."""
    norm_path = path.strip("/")
    parts = norm_path.split("/")

    is_server_submission = (len(parts) >= 3 and parts[0] == "api" and parts[1] == "games" and parts[2] == "server-submissions")
    is_server_session = (len(parts) >= 3 and parts[0] == "api" and parts[1] == "games" and parts[2] == "server-sessions")

    if not is_server_submission and not is_server_session:
        return False

    is_get = handler.command in {"GET", "HEAD"}
    is_post = handler.command == "POST"

    if not (is_get or is_post):
        handler.send_json(405, {"error": "허용되지 않은 HTTP 메서드입니다.", "code": "METHOD_NOT_ALLOWED"})
        return True

    # Actor extraction
    actor = None
    if handler.cookie_value():
        try:
            actor = identity_provider().session(handler.cookie_value())
        except Exception:
            actor = None

    svc = server_game_service_provider()

    # 1. GET requests
    if is_get:
        if is_server_submission:
            if len(parts) == 3:  # GET /api/games/server-submissions
                handler.send_json(200, svc.list_my_submissions(actor))
                return True
            elif len(parts) == 4 and parts[3] == "review":  # GET /api/games/server-submissions/review
                handler.send_json(200, svc.list_pending_submissions(actor))
                return True
            elif len(parts) == 4:  # GET /api/games/server-submissions/<id>
                handler.send_json(200, svc.get_submission(actor, parts[3]))
                return True
        elif is_server_session:
            if len(parts) == 4 and parts[3] == "connect":  # GET /api/games/server-sessions/connect?ticket=...
                query = parse_qs(urlsplit(handler.path).query)
                ticket = query.get("ticket", [""])[0]
                if not ticket:
                    handler.send_json(400, {"error": "ticket 매개변수가 필요합니다.", "code": "TICKET_REQUIRED"})
                    return True
                handler.send_json(410, {"error": "게임 입장 화면에서 다시 입장해 주세요.", "code": "POST_GAME_LAUNCH_REQUIRED"})
                return True
            elif len(parts) == 4 and parts[3] == "activity":  # GET teacher activity for a single run
                query = parse_qs(urlsplit(handler.path).query)
                class_id = query.get("class_id", [""])[0]
                game_id = query.get("game_id", [""])[0]
                run_id = query.get("run_id", [""])[0]
                limit = _request_integer(handler, query.get("limit", ["100"])[0], "limit", default=100)
                after_sequence = _request_integer(handler, query.get("after_sequence", ["0"])[0],
                                                  "after_sequence", default=0)
                if limit is None or after_sequence is None:
                    return True
                result = svc.list_run_activity(actor, class_id, game_id, run_id,
                                               limit=limit, after_sequence=after_sequence)
                handler.send_json(200, result)
                return True
            elif len(parts) >= 5 and parts[3] == "checkpoint" and parts[4] == "load":
                query = parse_qs(urlsplit(handler.path).query)
                run_id = query.get("run_id", [""])[0]
                worker_id = query.get("worker_id", [""])[0]
                fence = _request_integer(handler, query.get("fence", ["0"])[0], "fence")
                if fence is None:
                    return True
                res = svc.load_run_checkpoint(actor, run_id, worker_id, fence)
                handler.send_json(200, res)
                return True
        return False

    # 2. POST requests
    if is_post:
        if handler.headers.get("Origin", "") and handler.headers.get("Origin", "") != settings.public_origin:
            handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
            return True

        if is_server_session:
            if len(parts) == 4 and parts[3] == "ticket":  # POST /api/games/server-sessions/ticket
                payload = handler.read_json(max_bytes=16 * 1024)
                if payload is None:
                    return True
                game_id = payload.get("game_id", "")
                result = svc.issue_game_session_ticket(actor, game_id, payload, primary_cookie=handler.cookie_value())
                handler.send_json(200, result)
                return True
            elif len(parts) == 4 and parts[3] == "verify":  # POST /api/games/server-sessions/verify
                payload = handler.read_json(max_bytes=16 * 1024)
                if payload is None:
                    return True
                ticket = payload.get("ticket", "")
                expected_game_id = payload.get("expected_game_id", "")
                expected_class_id = payload.get("expected_class_id", "")
                result = svc.verify_game_session_ticket(ticket, expected_game_id=expected_game_id, expected_class_id=expected_class_id)
                handler.send_json(200, {"valid": True, "claims": result, "launch_url": svc.launch_url()})
                return True
            elif len(parts) == 4 and parts[3] == "exchange":  # POST /api/games/server-sessions/exchange
                # Ticket exchange is a gateway-to-API operation. This public route
                # would return the HttpOnly cookie secret in JSON to the caller.
                handler.send_json(404, {"error": "게임 입장 게이트웨이에서 다시 입장해 주세요.", "code": "INTERNAL_GATEWAY_REQUIRED"})
                return True
            elif len(parts) == 4 and parts[3] == "events":  # POST /api/games/server-sessions/events
                handler.send_json(404, {"error": "게임 입장 게이트웨이를 통해 기록해 주세요.", "code": "INTERNAL_GATEWAY_REQUIRED"})
                return True
            elif len(parts) == 4 and parts[3] == "prepare":
                payload = handler.read_json(max_bytes=16 * 1024)
                if payload is None:
                    return True
                result = svc.prepare_run_worker(actor, payload.get("class_id", ""),
                                                payload.get("game_id", ""), payload.get("run_id", ""))
                handler.send_json(200 if result["status"] == "ready" else 202, result)
                return True
            elif len(parts) >= 5 and parts[3] == "lease":  # POST /api/games/server-sessions/lease/<action>
                action = parts[4]
                payload = handler.read_json(max_bytes=16 * 1024) or {}
                if action == "acquire":
                    ttl = _request_integer(handler, payload.get("ttl_seconds"), "ttl_seconds", default=90)
                    if ttl is None:
                        return True
                    res = svc.acquire_run_lease(actor, payload.get("class_id", ""), payload.get("game_id", ""), payload.get("run_id", ""), payload.get("worker_id", ""), ttl_seconds=ttl)
                elif action == "renew":
                    fence = _request_integer(handler, payload.get("fence"), "fence", default=0)
                    ttl = _request_integer(handler, payload.get("ttl_seconds"), "ttl_seconds", default=90)
                    if fence is None or ttl is None:
                        return True
                    res = svc.renew_run_lease(actor, payload.get("run_id", ""), payload.get("worker_id", ""), fence, ttl_seconds=ttl)
                elif action == "terminate":
                    res = svc.terminate_run(actor, payload.get("class_id", ""), payload.get("game_id", ""), payload.get("run_id", ""), reason=payload.get("reason", "teacher_stop"))
                else:
                    return False
                handler.send_json(200, res)
                return True
            elif len(parts) >= 5 and parts[3] == "checkpoint":  # POST /api/games/server-sessions/checkpoint/save
                action = parts[4]
                payload = handler.read_json(max_bytes=256 * 1024) or {}
                if action == "save":
                    fence = _request_integer(handler, payload.get("fence"), "fence", default=0)
                    if fence is None:
                        return True
                    res = svc.save_run_checkpoint(actor, payload.get("run_id", ""), payload.get("worker_id", ""), fence, payload.get("checkpoint", {}))
                    handler.send_json(200, res)
                    return True
                return False
            return False

        if is_server_submission:
            if len(parts) == 3:  # POST /api/games/server-submissions
                payload = handler.read_json(max_bytes=70 * 1024 * 1024)
                if payload is None:
                    return True
                result = svc.submit_server_game(actor, payload)
                handler.send_json(200, result)
                return True
            elif len(parts) == 4 and parts[3] == "inspect":  # POST /api/games/server-submissions/inspect
                payload = handler.read_json(max_bytes=70 * 1024 * 1024)
                if payload is None:
                    return True
                result = svc.inspect_server_game(actor, payload)
                handler.send_json(200, result)
                return True
            elif len(parts) == 5:
                submission_id = parts[3]
                action = parts[4]
                payload = handler.read_json(max_bytes=64 * 1024) or {}
                if action == "review":
                    res = svc.review_submission(actor, submission_id, payload)
                elif action == "build":
                    res = svc.build_submission(actor, submission_id, payload)
                elif action == "approve":
                    res = svc.approve_submission(actor, submission_id, payload)
                elif action == "deploy":
                    res = svc.deploy_submission(actor, submission_id, payload)
                elif action == "revoke":
                    res = svc.revoke_submission(actor, submission_id, payload)
                elif action == "install":
                    res = svc.install_server_game(actor, submission_id, payload)
                elif action == "rollback":
                    res = svc.rollback_server_game(actor, submission_id, payload)
                elif action == "publish-share":
                    res = svc.publish_marketplace_share(actor, submission_id, payload)
                elif action == "withdraw-share":
                    res = svc.withdraw_marketplace_share(actor, submission_id)
                elif action == "verify-isolation":
                    res = svc.verify_isolation_preflight(actor, submission_id)
                else:
                    return False
                handler.send_json(200, res)
                return True

    return False
