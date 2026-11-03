"""Fail-closed Cloud Run OIDC authentication for admin-only API calls."""
from .identity import IdentityError


def require_admin_directory_service(authorization, settings):
    if settings.mode == "emulator":
        return
    expected_email = settings.admin_service_account_email
    audience = settings.service_url
    if not expected_email or not audience:
        raise IdentityError("관리자 연동이 아직 구성되지 않았습니다.", 503,
                            "ADMIN_DIRECTORY_UNAVAILABLE")
    if not isinstance(authorization, str) or not authorization.startswith("Bearer "):
        raise IdentityError("인증된 관리자 서비스 호출이 필요합니다.", 401,
                            "INTERNAL_AUTH_REQUIRED")
    token = authorization[7:].strip()
    if not token or len(token) > 8192:
        raise IdentityError("인증된 관리자 서비스 호출이 필요합니다.", 401,
                            "INTERNAL_AUTH_REQUIRED")
    try:
        from google.auth.transport.requests import Request as GoogleRequest
        from google.oauth2 import id_token

        claims = id_token.verify_oauth2_token(token, GoogleRequest(), audience=audience)
    except Exception:
        raise IdentityError("관리자 서비스 인증을 확인할 수 없습니다.", 401,
                            "INTERNAL_AUTH_INVALID") from None
    if (claims.get("email", "").lower() != expected_email or claims.get("email_verified") is not True
            or not claims.get("sub")):
        raise IdentityError("허용된 관리자 서비스가 아닙니다.", 403,
                            "INTERNAL_AUTH_FORBIDDEN")
