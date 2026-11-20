"""Durable state for server-type games (contract: GAME-V3).

A server game instance starts with empty memory. The gateway keeps the game's
state for it: it reads the state from the game (``GET /__thinkgrow/state``),
saves it here, and loads it back into a fresh instance (``PUT``).

Storage
- Body: Cloud Storage ``server-game-states/<install>/<class>/<random 32 hex>.json``
  (at most 12 MB of serialized JSON). Uploaded, then read back and verified.
- Pointer: Firestore ``serverGameStates/<install>__<class>``.

Fencing
- ``state_load`` moves the pointer to the loading instance's ``boot_id``, raises
  ``fence`` and resets ``rev`` to -1. From then on saves from any other boot are
  refused, so an old or empty instance can never overwrite the good copy.
- ``state_save`` is accepted only for the current ``boot_id`` and a ``rev`` that
  does not go backwards. The condition is checked again inside the transaction
  that moves the pointer.

Access
- Only the gateway calls these (internal route + bridge secret). Each call also
  carries a state token issued by ``authorize_gateway``: an HMAC over the key and
  an expiry, with its own purpose string, so a game ticket is never accepted.

Nothing here logs state contents or tokens.
"""
import base64
import hashlib
import hmac
import json
import re
import secrets
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional

from .identity import IdentityError

STATE_COLLECTION = "serverGameStates"
STATE_OBJECT_PREFIX = "server-game-states/"
MAX_STATE_BYTES = 12 * 1024 * 1024
STATE_TOKEN_PURPOSE = "server-game-state"
# A replaced body stays this long before it is deleted. A backup pins the body's exact
# generation when it plans and copies it a little later; a game that saves every few seconds
# would otherwise delete that body under the backup and fail it.
RETIRED_BODY_GRACE_SECONDS = 10 * 60
RETIRED_BODY_MAX = 120
STATE_TOKEN_TTL_SECONDS = 2 * 60 * 60
MIN_SECRET_LENGTH = 16

_ID = re.compile(r"[A-Za-z0-9_-]{1,200}")
_BOOT_ID = re.compile(r"[A-Za-z0-9_.:-]{8,128}")
_HEX64 = re.compile(r"[0-9a-f]{64}")


def state_key(install_id: str, class_id: str) -> str:
    return install_id + "__" + class_id


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(secret: str, body: str) -> str:
    # The purpose string is part of the signed message, so this signature can never
    # equal a game ticket signature (those sign the bare claims JSON).
    message = (STATE_TOKEN_PURPOSE + "." + body).encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def issue_state_token(secret: str, *, install_id: str, class_id: str, owner_id: str, game_id: str,
                      now: Optional[float] = None) -> Dict[str, str]:
    """Return ``{"key", "token"}`` for one class of one install."""
    if not secret or len(secret) < MIN_SECRET_LENGTH:
        raise IdentityError("게임 상태 보관 서명 키가 설정되지 않았습니다.", 503, "SESSION_SECRET_NOT_CONFIGURED")
    for value in (install_id, class_id, owner_id, game_id):
        if not isinstance(value, str) or not _ID.fullmatch(value):
            raise IdentityError("게임 상태 보관 대상을 확인할 수 없습니다.", 409, "SERVER_GAME_STATE_SCOPE_INVALID")
    issued = int(time.time() if now is None else now)
    claims = {"p": STATE_TOKEN_PURPOSE, "i": install_id, "c": class_id, "o": owner_id, "g": game_id,
              "e": issued + STATE_TOKEN_TTL_SECONDS}
    body = _b64(json.dumps(claims, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return {"key": state_key(install_id, class_id), "token": body + "." + _sign(secret, body)}


def verify_state_token(secret: str, token: Any, key: Any, now: Optional[float] = None) -> Dict[str, Any]:
    """Check signature, purpose, expiry and that the token belongs to ``key``."""
    if not secret or len(secret) < MIN_SECRET_LENGTH:
        raise IdentityError("게임 상태 보관 서명 키가 설정되지 않았습니다.", 503, "SESSION_SECRET_NOT_CONFIGURED")
    denied = IdentityError("게임 상태 보관 권한을 확인할 수 없습니다.", 403, "SERVER_GAME_STATE_TOKEN_INVALID")
    if not isinstance(token, str) or not isinstance(key, str) or len(token) > 2048 or token.count(".") != 1:
        raise denied
    body, signature = token.split(".", 1)
    if not hmac.compare_digest(_sign(secret, body), signature):
        raise denied
    try:
        claims = json.loads(_unb64(body).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise denied
    if not isinstance(claims, dict) or claims.get("p") != STATE_TOKEN_PURPOSE:
        raise denied
    expires = claims.get("e")
    if isinstance(expires, bool) or not isinstance(expires, int) or expires <= (time.time() if now is None else now):
        raise IdentityError("게임 상태 보관 권한이 만료되었습니다.", 403, "SERVER_GAME_STATE_TOKEN_EXPIRED")
    for name in ("i", "c", "o", "g"):
        if not isinstance(claims.get(name), str) or not _ID.fullmatch(claims[name]):
            raise denied
    if not hmac.compare_digest(state_key(claims["i"], claims["c"]), key):
        raise denied
    return {"install_id": claims["i"], "class_id": claims["c"], "owner_id": claims["o"], "game_id": claims["g"],
            "key": key}


def serialize_state(state: Any) -> bytes:
    """Same serialization as the engine checkpoint path."""
    if not isinstance(state, dict):
        raise IdentityError("게임 상태 형식을 확인해 주세요.", 400, "SERVER_GAME_STATE_INVALID")
    try:
        raw = json.dumps(state, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    except (TypeError, ValueError):
        raise IdentityError("게임 상태 형식을 확인해 주세요.", 400, "SERVER_GAME_STATE_INVALID")
    if len(raw) > MAX_STATE_BYTES:
        raise IdentityError("게임 상태 저장 용량(12MB)을 초과했습니다.", 413, "SERVER_GAME_STATE_TOO_LARGE")
    return raw


def _stale() -> IdentityError:
    return IdentityError("다른 게임 실행이 이미 상태를 이어받았습니다.", 409, "SERVER_GAME_STATE_STALE")


def _invalid() -> IdentityError:
    # Never answered with an empty state: the game would start empty and later
    # overwrite the good copy.
    return IdentityError("게임 저장본을 확인하지 못했습니다. 잠시 후 다시 시도해 주세요.", 503, "SERVER_GAME_STATE_INVALID")


class ServerGameStateService:
    def __init__(self, db: Any, bucket: Any = None, *, secret_provider: Callable[[], str],
                 enabled_provider: Callable[[], bool], run_transaction: Optional[Callable] = None,
                 identity: Any = None, clock: Callable[[], float] = time.time):
        self.db = db
        self.bucket = bucket
        self.identity = identity
        self._secret = secret_provider
        self._enabled = enabled_provider
        self._run_transaction = run_transaction
        self._clock = clock

    # ------------------------------------------------------------------ helpers
    def _transaction(self, fn):
        if self._run_transaction is not None:
            return self._run_transaction(fn)
        if self.identity is not None:
            return self.identity._transactional(fn)(self.db.transaction())
        from google.cloud.firestore import transactional
        return transactional(fn)(self.db.transaction())

    def _authorize(self, payload: Any) -> Dict[str, Any]:
        if not self._enabled():
            raise IdentityError("서버형 게임 실행이 중지되었습니다.", 403, "SERVER_GAMES_DISABLED")
        if not isinstance(payload, dict):
            raise IdentityError("요청 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        claims = verify_state_token(self._secret(), payload.get("token"), payload.get("key"), self._clock())
        boot_id = payload.get("boot_id")
        if not isinstance(boot_id, str) or not _BOOT_ID.fullmatch(boot_id):
            raise IdentityError("게임 실행 번호를 확인해 주세요.", 400, "SERVER_GAME_STATE_INVALID")
        claims["boot_id"] = boot_id
        return claims

    def _object_prefix(self, claims: Dict[str, Any]) -> str:
        return f"{STATE_OBJECT_PREFIX}{claims['install_id']}/{claims['class_id']}/"

    def _ref(self, claims: Dict[str, Any]):
        return self.db.collection(STATE_COLLECTION).document(claims["key"])

    @staticmethod
    def _now():
        return datetime.now(timezone.utc)

    # ------------------------------------------------------------------ load
    def state_load(self, payload: Any) -> Dict[str, Any]:
        claims = self._authorize(payload)
        ref = self._ref(claims)
        identity = {"install_id": claims["install_id"], "class_id": claims["class_id"],
                    "owner_id": claims["owner_id"], "game_id": claims["game_id"]}

        def claim(tx):
            snap = ref.get(transaction=tx)
            row = (snap.to_dict() or {}) if snap.exists else {}
            fence = int(row.get("fence") or 0) + 1
            change = {"boot_id": claims["boot_id"], "rev": -1, "fence": fence, "updated_at": self._now()}
            if snap.exists:
                tx.update(ref, change)
            else:
                tx.set(ref, {**identity, "object": None, "generation": None, "sha256": None, "bytes": 0,
                             "digest": None, **change})
            return {**row, **change}

        record = self._transaction(claim)
        fence = record["fence"]
        path = record.get("object")
        if not path:
            return {"state": None, "fence": fence}
        if (not isinstance(path, str) or not path.startswith(self._object_prefix(claims))
                or not isinstance(record.get("sha256"), str) or self.bucket is None):
            raise _invalid()
        try:
            raw = self.bucket.blob(path).download_as_bytes(if_generation_match=record.get("generation"))
        except Exception as error:
            raise _invalid() from error
        if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), record["sha256"]):
            raise _invalid()
        try:
            state = json.loads(raw)
        except (ValueError, UnicodeDecodeError) as error:
            raise _invalid() from error
        if not isinstance(state, dict):
            raise _invalid()
        return {"state": state, "fence": fence}

    # ------------------------------------------------------------------ save
    def state_save(self, payload: Any) -> Dict[str, Any]:
        claims = self._authorize(payload)
        rev = payload.get("rev")
        if isinstance(rev, bool) or not isinstance(rev, int) or rev < 0:
            raise IdentityError("게임 상태 순번을 확인해 주세요.", 400, "SERVER_GAME_STATE_INVALID")
        raw = serialize_state(payload.get("state"))
        sha = hashlib.sha256(raw).hexdigest()
        # The game's own digest is recorded only. The trusted value is ``sha``.
        reported = payload.get("digest") if isinstance(payload.get("digest"), str) and _HEX64.fullmatch(payload["digest"]) else None
        ref = self._ref(claims)

        def check(snap) -> Dict[str, Any]:
            row = (snap.to_dict() or {}) if snap.exists else {}
            if not snap.exists or row.get("boot_id") != claims["boot_id"]:
                raise _stale()
            stored = row.get("rev")
            if not isinstance(stored, int) or isinstance(stored, bool) or rev < stored:
                raise _stale()
            return row

        row = check(ref.get())
        if rev == row.get("rev") and row.get("sha256") == sha and row.get("object"):
            return {"saved": True, "changed": False, "sha256": sha, "fence": row.get("fence")}

        if row.get("sha256") == sha and row.get("object"):
            # Same content under a newer rev: move the rev only, keep the verified object.
            def bump(tx):
                current = check(ref.get(transaction=tx))
                if current.get("sha256") != sha or not current.get("object"):
                    raise _stale()
                tx.update(ref, {"rev": rev, "digest": reported, "updated_at": self._now()})
                return current.get("fence")
            return {"saved": True, "changed": False, "sha256": sha, "fence": self._transaction(bump)}

        if self.bucket is None:
            raise IdentityError("게임 상태 저장소가 구성되지 않았습니다.", 503, "SERVER_GAME_STATE_NOT_CONFIGURED")
        path = self._object_prefix(claims) + secrets.token_hex(16) + ".json"
        blob = self.bucket.blob(path)
        blob.upload_from_string(raw, content_type="application/json", if_generation_match=0)
        try:
            blob.reload()
            verified = blob.download_as_bytes(if_generation_match=blob.generation)
        except Exception as error:
            self._delete(path)
            raise IdentityError("게임 상태 저장 검증에 실패했습니다.", 503, "SERVER_GAME_STATE_INVALID") from error
        if hashlib.sha256(verified).hexdigest() != sha:
            self._delete(path)
            raise IdentityError("게임 상태 저장 검증에 실패했습니다.", 503, "SERVER_GAME_STATE_INVALID")

        replaced = {}
        prefix = self._object_prefix(claims)

        def save(tx):
            current = check(ref.get(transaction=tx))
            now = self._clock()
            kept, expired = [], []
            for item in current.get("retired_objects") or []:
                name = item.get("object") if isinstance(item, dict) else None
                at = item.get("at") if isinstance(item, dict) else None
                if not isinstance(name, str) or not name.startswith(prefix) or name == path:
                    continue
                if isinstance(at, (int, float)) and not isinstance(at, bool) and 0 <= now - at < RETIRED_BODY_GRACE_SECONDS:
                    kept.append({"object": name, "at": at})
                else:
                    expired.append(name)
            old = current.get("object")
            if isinstance(old, str) and old != path and old.startswith(prefix):
                kept.append({"object": old, "at": now})
            while len(kept) > RETIRED_BODY_MAX:
                expired.append(kept.pop(0)["object"])
            replaced["expired"] = expired
            tx.update(ref, {"object": path, "generation": blob.generation, "sha256": sha, "bytes": len(raw),
                            "rev": rev, "digest": reported, "updated_at": self._now(),
                            "retired_objects": kept})
            return current.get("fence")

        try:
            fence = self._transaction(save)
        except Exception:
            self._delete(path)
            raise
        # Bodies replaced more than the grace period ago. The pointer no longer lists them;
        # a failure here leaves an orphan object only.
        for old in replaced.get("expired") or []:
            self._delete(old)
        return {"saved": True, "changed": True, "sha256": sha, "fence": fence}

    def _delete(self, path: str) -> None:
        try:
            self.bucket.blob(path).delete()
        except Exception:
            pass
