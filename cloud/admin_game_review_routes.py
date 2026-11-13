"""Game-submission review from the platform admin site (thinkgrow-admin).

Reviewers are platform administrators, not teachers. The admin API checks the
operator's session and ``games.review`` permission, then calls this route with its
Cloud Run OIDC identity and the administrator's Firebase UID. This service trusts the
UID only because the call itself is authenticated as the admin service.
"""
from .game_service import AdminReviewer
from .identity import IdentityError
from .internal_service_auth import require_admin_directory_service

PATH = "/api/internal/admin/game-reviews"
WRITE_ACTIONS = frozenset({"approve", "reject", "revoke"})


def dispatch_admin_game_review_route(handler, path, *, settings, game_service_provider):
    if path != PATH:
        return False
    if handler.command != "POST":
        handler.send_json(405, {"error": "Method not allowed", "code": "METHOD_NOT_ALLOWED"})
        return True
    try:
        require_admin_directory_service(handler.headers.get("Authorization", ""), settings)
        payload = handler.read_json()
        if payload is None:
            return True
        if not isinstance(payload, dict):
            raise IdentityError("요청 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        action = payload.get("action")
        if action in WRITE_ACTIONS and getattr(settings, "service_state", "active") != "active":
            handler.send_json(503, {"error": "서비스 점검 중에는 검토 결과를 저장할 수 없습니다.",
                                    "code": "MAINTENANCE_READ_ONLY"})
            return True
        reviewer = AdminReviewer(payload.get("admin_uid"))
        service = game_service_provider()
        submission_id = payload.get("submission_id")
        if action == "list":
            result = service.list_submissions_for_review(reviewer, payload.get("status", "pending_review"))
        elif action == "get":
            result = service.get_submission(reviewer, submission_id)
        elif action == "approve":
            result = service.approve_submission(reviewer, submission_id)
        elif action == "reject":
            result = service.reject_submission(reviewer, submission_id, {"reason": payload.get("reason", "")})
        elif action == "revoke":
            result = service.revoke_submission(reviewer, submission_id, {"reason": payload.get("reason", "")})
        else:
            raise IdentityError("처리 작업을 확인해 주세요.", 400, "INVALID_REQUEST")
        handler.send_json(200, result)
    except Exception as error:
        handler.identity_error(error)
    return True
