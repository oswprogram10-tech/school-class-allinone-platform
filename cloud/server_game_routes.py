"""HTTP dispatch for server-type game submissions, review, build, and session routing."""
from __future__ import annotations

from urllib.parse import parse_qs, urlsplit
from typing import Any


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

    try:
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
                    result = svc.issue_game_session_ticket(actor, game_id, payload)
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
                    elif action == "build-status":
                        res = svc.check_build(actor, submission_id)
                    elif action == "approve":
                        res = svc.approve_submission(actor, submission_id, payload)
                    elif action == "deploy":
                        res = svc.deploy_submission(actor, submission_id, payload)
                    elif action == "deploy-status":
                        res = svc.check_deploy(actor, submission_id)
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
                    else:
                        return False
                    handler.send_json(200, res)
                    return True

        return False
    except Exception as error:
        handler.identity_error(error)
        return True
