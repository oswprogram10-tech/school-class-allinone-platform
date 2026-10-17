"""Fail-closed verification of Cloud Scheduler -> Cloud Run OIDC calls.

Cloud Scheduler can attach a Google-signed OIDC ID token to its HTTP requests.
The token is the only thing this module trusts: a raw ``X-...-Email`` header, a
teacher session cookie, or an ad-hoc shared secret must never be accepted as an
operator identity.

Verification requires all of: a valid Google signature, the exact configured
audience, a Google issuer, a verified e-mail claim, and that the verified e-mail
equals the dedicated Scheduler service account. If OIDC is not configured, or
anything fails, the request is rejected. There is no permissive fallback.
"""
import time

from .identity import IdentityError

GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}


def _google_verifier(token, audience, clock_skew_seconds=10):
    """Verify with Google's public keys. Imported lazily so offline tests skip it."""
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token as google_id_token
    except ImportError as error:  # pragma: no cover - dependency guard
        raise IdentityError("Scheduler OIDC 검증 구성 요소가 설치되지 않았습니다.", 503,
                            "SCHEDULER_NOT_CONFIGURED") from error
    request = google_requests.Request()
    return google_id_token.verify_oauth2_token(token, request, audience, clock_skew_in_seconds=clock_skew_seconds)


def _bearer_token(authorization):
    if not isinstance(authorization, str):
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


def verify_scheduler_request(authorization, expected_audience, expected_email, *, verifier=None):
    """Validate a Scheduler OIDC request; return normalized claims or raise IdentityError.

    ``verifier`` is injectable for offline tests. It receives ``(token, audience)``
    and must return a claims mapping or raise. The default verifier uses Google's
    public keys over the network.
    """
    if not expected_audience or not expected_email:
        raise IdentityError("Scheduler OIDC 대상이 설정되지 않았습니다.", 503, "SCHEDULER_NOT_CONFIGURED")
    if expected_audience != expected_audience.strip() or expected_email != expected_email.strip():
        raise IdentityError("Scheduler OIDC 설정 값에 공백이 있습니다.", 503, "SCHEDULER_NOT_CONFIGURED")

    token = _bearer_token(authorization)
    if not token:
        raise IdentityError("Scheduler 인증 헤더가 필요합니다.", 401, "SCHEDULER_UNAUTHORIZED")

    verify = verifier or _google_verifier
    try:
        claims = verify(token, expected_audience)
    except IdentityError:
        raise
    except Exception:
        # Any signature/format/expiry/network failure is a hard rejection.
        raise IdentityError("Scheduler OIDC 토큰을 검증하지 못했습니다.", 401, "SCHEDULER_UNAUTHORIZED") from None
    if not isinstance(claims, dict):
        raise IdentityError("Scheduler OIDC 토큰 형식을 확인할 수 없습니다.", 401, "SCHEDULER_UNAUTHORIZED")

    audience = claims.get("aud") or claims.get("audience")
    if audience != expected_audience:
        raise IdentityError("Scheduler OIDC 대상(audience)이 일치하지 않습니다.", 403, "SCHEDULER_AUDIENCE_MISMATCH")
    issuer = claims.get("iss")
    if issuer not in GOOGLE_ISSUERS:
        raise IdentityError("Scheduler OIDC 발급자를 신뢰할 수 없습니다.", 403, "SCHEDULER_ISSUER_MISMATCH")
    if claims.get("email_verified") is not True:
        raise IdentityError("Scheduler OIDC 이메일이 검증되지 않았습니다.", 403, "SCHEDULER_EMAIL_UNVERIFIED")
    email = claims.get("email")
    if not isinstance(email, str) or email.strip().casefold() != expected_email.strip().casefold():
        raise IdentityError("허용된 Scheduler 서비스 계정이 아닙니다.", 403, "SCHEDULER_EMAIL_MISMATCH")
    subject = claims.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise IdentityError("Scheduler OIDC 주체(sub)가 없습니다.", 403, "SCHEDULER_SUBJECT_MISSING")

    expires = claims.get("exp")
    if isinstance(expires, (int, float)) and expires < time.time() - 10:
        raise IdentityError("Scheduler OIDC 토큰이 만료되었습니다.", 401, "SCHEDULER_UNAUTHORIZED")

    return {
        "email": email.strip(),
        "audience": expected_audience,
        "issuer": issuer,
        "subject": subject,
        "expires_at": expires if isinstance(expires, (int, float)) else None,
    }
