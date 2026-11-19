"""Minimal first-party OIDC provider for the approved B21/B22 app clients.

The provider issues only authorization-code flow tokens. Users and claims are
resolved from IdentityService's verified ThinkGrow session; request fields can
never select a subject, role, or school.
"""
import base64
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, quote, unquote_plus, urlencode, urlsplit, urlunsplit

from .identity import IdentityError

AUTH_CODE_SECONDS = 60
ACCESS_TOKEN_SECONDS = 300
SUPPORTED_SCOPES = {"openid", "profile"}


def _b64(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _expires_in(value):
    if hasattr(value, "timestamp"):
        return value.timestamp()
    return float(value or 0)


def _json(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _public_origin(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.path not in {"", "/"} or parsed.query or parsed.fragment):
        raise IdentityError("OIDC 공개 주소 설정을 확인해 주세요.", 503, "OIDC_NOT_CONFIGURED")
    return f"https://{parsed.netloc}"


def _runtime(settings):
    if os.environ.get("THINKGROW_OIDC_ENABLED") != "1" or settings.mode != "cloud":
        raise IdentityError("ThinkGrow 앱 로그인 연동이 아직 설정되지 않았습니다.", 503, "OIDC_NOT_CONFIGURED")
    origin = _public_origin(settings.public_origin)
    issuer = origin + "/api/oidc"
    kid = os.environ.get("THINKGROW_OIDC_KEY_ID", "").strip()
    pem = os.environ.get("THINKGROW_OIDC_SIGNING_KEY", "")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", kid) or not pem:
        raise IdentityError("ThinkGrow OIDC 서명 키 설정을 확인해 주세요.", 503, "OIDC_NOT_CONFIGURED")
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        private_key = serialization.load_pem_private_key(pem.encode("utf-8"), password=None)
        if not isinstance(private_key, rsa.RSAPrivateKey) or private_key.key_size < 2048:
            raise ValueError("RSA key too small")
    except Exception:
        raise IdentityError("ThinkGrow OIDC 서명 키 설정을 확인해 주세요.", 503, "OIDC_NOT_CONFIGURED") from None

    clients = {}
    for app_id in ("b21", "b22"):
        prefix = f"THINKGROW_OIDC_{app_id.upper()}_"
        client_id = os.environ.get(prefix + "CLIENT_ID", "").strip()
        secret = os.environ.get(prefix + "CLIENT_SECRET", "")
        redirect = os.environ.get(prefix + "REDIRECT_URI", "").strip()
        parsed = urlsplit(redirect)
        if (not client_id or not secret or parsed.scheme != "https" or not parsed.hostname
                or parsed.username or parsed.password or parsed.query or parsed.fragment
                or parsed.path != "/api/auth/oidc/callback"):
            raise IdentityError("B21·B22 OIDC 클라이언트 설정이 올바르지 않습니다.", 503, "OIDC_NOT_CONFIGURED")
        if client_id in clients:
            raise IdentityError("OIDC 클라이언트 ID가 중복되었습니다.", 503, "OIDC_NOT_CONFIGURED")
        clients[client_id] = {"id": client_id, "secret": secret, "redirect": redirect, "app": app_id}
    return issuer, kid, private_key, clients


def _sign_id_token(issuer, kid, private_key, client, claims):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import padding
    header = _b64(_json({"alg": "RS256", "kid": kid, "typ": "JWT"}))
    payload = _b64(_json(claims))
    signing_input = f"{header}.{payload}".encode("ascii")
    signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{header}.{payload}.{_b64(signature)}"


def _claims_for(profile, app):
    role = profile.get("role")
    if role == "teacher":
        if profile.get("membership_status") != "active" or not profile.get("school_id"):
            raise IdentityError("활성 학교 소속이 확인된 교사 계정만 앱에 연결할 수 있습니다.", 403, "OIDC_MEMBERSHIP_REQUIRED")
        # B21 staff delegation is not connected to the production OIDC claim
        # source, so a teacher claim can never open B21.
        allowed = {"b22"}
    elif role == "school_admin":
        allowed = {"b21"}
    elif role == "student":
        allowed = {"b22"}
    else:
        allowed = set()
    if app not in allowed:
        raise IdentityError("현재 계정 역할은 이 앱을 이용할 수 없습니다.", 403, "OIDC_ROLE_NOT_ALLOWED")
    claims = {"sub": str(profile.get("id") or ""), "name": str(profile.get("name") or ""), "role": role}
    if not claims["sub"] or not claims["name"]:
        raise IdentityError("계정 정보를 확인할 수 없습니다.", 403, "OIDC_IDENTITY_INVALID")
    school_id = profile.get("school_id")
    if isinstance(school_id, str) and school_id:
        claims["school_id"] = school_id
    return claims


_TEACHER_LOGIN = "/교사용_프로그램/essay.html"
_STUDENT_LOGIN = "/학생용_프로그램/essay.html"  # the student login screen has no `next` support
_ERROR_PAGE_HEADERS = (
    ("Cache-Control", "no-store"),
    ("X-Frame-Options", "DENY"),
    ("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
                                 "form-action 'none'; frame-ancestors 'none'"),
)


def _error_page_spec(code, authorize_path):
    """Return (title, message, [(label, href), ...]) for a failed authorize request."""
    if code == "AUTH_REQUIRED":
        return ("생각쑥쑥에 먼저 로그인해 주세요",
                "이 앱은 생각쑥쑥 계정으로 들어갑니다. 로그인한 뒤 다시 열어 주세요.",
                [("교사로 로그인", _TEACHER_LOGIN + "?next=" + quote(authorize_path, safe="")),
                 ("학생으로 로그인", _STUDENT_LOGIN)])
    if code == "OIDC_MEMBERSHIP_REQUIRED":
        return ("학교 소속 확인이 필요합니다",
                "이 앱은 학교 소속이 확인된 선생님만 쓸 수 있습니다. 생각쑥쑥 교사 로그인 화면의 '학교 가입 신청'에서 "
                "학교 가입을 신청하고 학교 관리자의 승인을 받은 뒤 다시 열어 주세요.",
                [("생각쑥쑥으로 돌아가기", _TEACHER_LOGIN)])
    if code == "OIDC_ROLE_NOT_ALLOWED":
        return ("이 계정으로는 열 수 없는 앱입니다", "선생님과 학생 계정만 이 앱을 쓸 수 있습니다.",
                [("앱 목록으로", "/apps.html")])
    return ("앱을 열 수 없습니다", "잠시 뒤 다시 시도해 주세요. 계속되면 학교 관리자에게 알려 주세요.",
            [("앱 목록으로", "/apps.html")])


def _authorize_error_html(code, authorize_path):
    title, message, links = _error_page_spec(code, authorize_path)
    buttons = "".join(f'<a class="btn" href="{html.escape(href, quote=True)}">{html.escape(label)}</a>' for label, href in links)
    page = (
        '<!doctype html><html lang="ko"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{html.escape(title)}</title><style>"
        "html{background:#f6f8f4}body{margin:0;padding:24px 16px;font-family:system-ui,'Malgun Gothic',sans-serif;"
        "color:#1f2a24;background:#f6f8f4}main{max-width:480px;margin:8vh auto 0;background:#fff;border:1px solid #d5ddd2;"
        "border-radius:12px;padding:24px;box-sizing:border-box}h1{font-size:1.3rem;margin:0 0 12px}"
        "p{line-height:1.6;margin:0 0 20px;overflow-wrap:anywhere}.btns{display:flex;flex-wrap:wrap;gap:10px}"
        ".btn{display:inline-block;padding:10px 16px;border-radius:8px;background:#2f6b3f;color:#fff;text-decoration:none;"
        "font-weight:600}.btn:focus-visible{outline:3px solid #1f2a24;outline-offset:2px}"
        f'</style></head><body><main><h1>{html.escape(title)}</h1><p>{html.escape(message)}</p>'
        f'<div class="btns">{buttons}</div></main></body></html>')
    return page.encode("utf-8")


def _send_authorize_error(handler, error):
    if "text/html" in (handler.headers.get("Accept", "") or "").lower():
        split = urlsplit(handler.path)
        path = split.path + ("?" + split.query if split.query else "")
        handler.reply(error.status, _authorize_error_html(error.code, path), "text/html; charset=utf-8", _ERROR_PAGE_HEADERS)
    else:
        handler.send_json(error.status, {"error": error.code, "error_description": str(error)})


def _unique_query(query):
    parsed = parse_qs(query, keep_blank_values=True, strict_parsing=False, max_num_fields=24)
    if any(len(values) != 1 for values in parsed.values()):
        raise IdentityError("OIDC 요청에 중복 매개변수가 있습니다.", 400, "OIDC_INVALID_REQUEST")
    return {key: values[0] for key, values in parsed.items()}


def _token_endpoint(handler, settings, identity_provider):
    if handler.command != "POST":
        handler.send_json(405, {"error": "unsupported_method"}); return
    if handler.headers.get("Origin"):
        handler.send_json(400, {"error": "invalid_request"}); return
    content_type = handler.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/x-www-form-urlencoded":
        handler.send_json(415, {"error": "invalid_request"}); return
    try:
        length = int(handler.headers.get("Content-Length", "0"))
        if length < 0 or length > 16_384 or handler.headers.get("Transfer-Encoding"):
            raise ValueError()
        form = _unique_query(handler.rfile.read(length).decode("utf-8"))
        issuer, kid, private_key, clients = _runtime(settings)
        auth = handler.headers.get("Authorization", "")
        if not auth.startswith("Basic "):
            handler.send_json(401, {"error": "invalid_client"}); return
        try:
            decoded = base64.b64decode(auth[6:], validate=True).decode("utf-8")
            client_id, client_secret = decoded.split(":", 1)
            # RFC 6749 section 2.3.1: Basic credentials are individually
            # form-encoded before Base64 (oauth4webapi also encodes hyphens).
            client_id = unquote_plus(client_id, encoding="utf-8", errors="strict")
            client_secret = unquote_plus(client_secret, encoding="utf-8", errors="strict")
        except Exception:
            handler.send_json(401, {"error": "invalid_client"}); return
        client = clients.get(client_id)
        if not client or not hmac.compare_digest(client["secret"], client_secret):
            handler.send_json(401, {"error": "invalid_client"}); return
        code = form.get("code", "")
        verifier = form.get("code_verifier", "")
        if (form.get("grant_type") != "authorization_code" or form.get("redirect_uri") != client["redirect"]
                or not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", verifier)):
            handler.send_json(400, {"error": "invalid_grant"}); return
        code_ref = identity_provider().db.collection("oidcAuthorizationCodes").document(_digest(code))
        token = secrets.token_urlsafe(32)
        access_ref = identity_provider().db.collection("oidcAccessTokens").document(_digest(token))
        db = identity_provider().db
        from google.cloud.firestore import transactional
        tx = db.transaction()

        @transactional
        def exchange(transaction):
            snap = code_ref.get(transaction=transaction)
            item = snap.to_dict() if snap.exists else None
            if (not item or item.get("client_id") != client_id or item.get("redirect_uri") != client["redirect"]
                    or _expires_in(item.get("expires_at")) <= time.time()):
                return None
            expected = _b64(hashlib.sha256(verifier.encode("ascii")).digest())
            if not hmac.compare_digest(expected, item.get("code_challenge", "")):
                return None
            transaction.delete(code_ref)
            transaction.create(access_ref, {"client_id": client_id, "claims": item["claims"],
                                             "expires_at": datetime.now(timezone.utc) + timedelta(seconds=ACCESS_TOKEN_SECONDS)})
            return item

        item = exchange(tx)
        if not item:
            handler.send_json(400, {"error": "invalid_grant"}); return
        now = int(time.time())
        id_claims = {**item["claims"], "iss": issuer, "aud": client_id,
                     "iat": now, "exp": now + ACCESS_TOKEN_SECONDS,
                     "auth_time": int(item.get("auth_time", now)), "nonce": item["nonce"]}
        id_token = _sign_id_token(issuer, kid, private_key, client, id_claims)
        handler.send_json(200, {"access_token": token, "token_type": "Bearer", "expires_in": ACCESS_TOKEN_SECONDS,
                                "id_token": id_token, "scope": "openid profile"})
    except IdentityError as error:
        handler.send_json(error.status, {"error": "server_error", "error_description": str(error)})
    except Exception:
        handler.send_json(400, {"error": "invalid_grant"})


def dispatch_oidc_route(handler, path, *, settings, identity_provider):
    if not path.startswith("/api/oidc/"):
        return False
    try:
        issuer, kid, private_key, clients = _runtime(settings)
        if path == "/api/oidc/.well-known/openid-configuration" and handler.command in {"GET", "HEAD"}:
            handler.send_json(200, {
                "issuer": issuer,
                "authorization_endpoint": issuer + "/authorize",
                "token_endpoint": issuer + "/token",
                "userinfo_endpoint": issuer + "/userinfo",
                "jwks_uri": issuer + "/jwks",
                "response_types_supported": ["code"],
                "subject_types_supported": ["public"],
                "id_token_signing_alg_values_supported": ["RS256"],
                "scopes_supported": ["openid", "profile"],
                "grant_types_supported": ["authorization_code"],
                "token_endpoint_auth_methods_supported": ["client_secret_basic"],
                "code_challenge_methods_supported": ["S256"]
            }); return True
        if path == "/api/oidc/jwks" and handler.command in {"GET", "HEAD"}:
            from cryptography.hazmat.primitives.asymmetric import rsa
            numbers = private_key.public_key().public_numbers()
            if not isinstance(private_key.public_key(), rsa.RSAPublicKey):
                raise IdentityError("OIDC 서명 키 형식이 올바르지 않습니다.", 503, "OIDC_NOT_CONFIGURED")
            handler.send_json(200, {"keys": [{"kty": "RSA", "use": "sig", "alg": "RS256", "kid": kid,
                                                    "n": _b64(numbers.n.to_bytes((numbers.n.bit_length()+7)//8, "big")),
                                                    "e": _b64(numbers.e.to_bytes((numbers.e.bit_length()+7)//8, "big"))}]})
            return True
        if path == "/api/oidc/authorize" and handler.command == "GET":
            try:
                params = _unique_query(urlsplit(handler.path).query)
                client = clients.get(params.get("client_id", ""))
                if (not client or params.get("redirect_uri") != client["redirect"]
                        or params.get("response_type") != "code" or not params.get("state")
                        or not params.get("nonce") or set(params.get("scope", "").split()) != SUPPORTED_SCOPES
                        or params.get("code_challenge_method") != "S256"
                        or not re.fullmatch(r"[A-Za-z0-9_-]{43}", params.get("code_challenge", ""))
                        or not 16 <= len(params["state"]) <= 512 or not 16 <= len(params["nonce"]) <= 512):
                    handler.send_json(400, {"error": "invalid_request"}); return True
                profile = identity_provider().session(handler.cookie_value())
                claims = _claims_for(profile, client["app"])
                code = secrets.token_urlsafe(32)
                now = time.time()
                identity_provider().db.collection("oidcAuthorizationCodes").document(_digest(code)).create({
                    "client_id": client["id"], "redirect_uri": client["redirect"], "claims": claims,
                    "nonce": params["nonce"], "state": params["state"],
                    "code_challenge": params["code_challenge"], "auth_time": now,
                    "expires_at": datetime.now(timezone.utc) + timedelta(seconds=AUTH_CODE_SECONDS),
                    "created_at": datetime.now(timezone.utc)
                })
                split = urlsplit(client["redirect"])
                query = parse_qs(split.query)
                query.update({"code": [code], "state": [params["state"]]})
                location = urlunsplit((split.scheme, split.netloc, split.path, urlencode(query, doseq=True), ""))
                handler.reply(302, b"", "text/plain; charset=utf-8", (("Location", location),))
            except IdentityError as error:
                if error.status == 400:
                    handler.send_json(error.status, {"error": error.code, "error_description": str(error)})
                else:
                    _send_authorize_error(handler, error)
            except Exception:
                handler.send_json(400, {"error": "invalid_request"})
            return True
        if path == "/api/oidc/token":
            _token_endpoint(handler, settings, identity_provider); return True
        if path in {"/api/oidc/userinfo", "/api/oidc/b22-roster"} and handler.command == "GET":
            auth = handler.headers.get("Authorization", "")
            if not auth.startswith("Bearer "):
                handler.send_json(401, {"error": "invalid_token"}); return True
            token = auth[7:].strip()
            row = identity_provider().db.collection("oidcAccessTokens").document(_digest(token)).get()
            item = row.to_dict() if row.exists else None
            if not item or _expires_in(item.get("expires_at")) <= time.time():
                handler.send_json(401, {"error": "invalid_token"}); return True
            if path.endswith("/b22-roster"):
                client = clients.get(item.get("client_id"))
                if handler.headers.get("Origin") or not client or client["app"] != "b22" or item["claims"].get("role") != "teacher":
                    handler.send_json(403, {"error": "roster_access_denied"}); return True
                from .classroom_data import ClassroomDataService
                identity = identity_provider()
                actor = {"id": item["claims"]["sub"], "role": "teacher", "school_id": item["claims"].get("school_id")}
                handler.send_json(200, {"sub": actor["id"], **ClassroomDataService(identity).transition_roster(actor)}); return True
            handler.send_json(200, item["claims"]); return True
        handler.send_json(404, {"error": "not_found"})
        return True
    except IdentityError as error:
        handler.send_json(error.status, {"error": error.code, "error_description": str(error)})
        return True
    except Exception:
        handler.send_json(503, {"error": "OIDC_UNAVAILABLE"})
        return True
