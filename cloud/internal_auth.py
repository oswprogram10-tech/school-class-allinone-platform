"""Bearer check for the Node gateway's internal calls (``/internal/server-games/``).

The gateway generates a per-process random secret and passes it to this API process through
``THINKGROW_ENGINE_BRIDGE_SECRET``. The variable name and the error codes are kept from the
removed engine bridge because the live service settings and ``server_game_service`` use them.
"""
import hmac
import os

from .identity import IdentityError


def require_internal_bearer(authorization):
    secret = os.environ.get("THINKGROW_ENGINE_BRIDGE_SECRET", "")
    if not secret or len(secret) < 32:
        raise IdentityError("게임 게이트웨이가 구성되지 않았습니다.", 503, "ENGINE_NOT_CONFIGURED")
    if not hmac.compare_digest(authorization.encode("utf-8", "surrogatepass"), ("Bearer " + secret).encode("utf-8")):
        raise IdentityError("서버 호출 인증이 필요합니다.", 401, "ENGINE_BRIDGE_AUTH_REQUIRED")
