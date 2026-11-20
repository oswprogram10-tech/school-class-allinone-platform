"""One-use game admission and fenced durable checkpoints for trusted bundled engines.

Browser admission secrets are posted in a form body, never in URLs. Runtime
sessions contain UID/auth_time, not Firebase cookies, passwords or API keys.
Internal calls are available only to the gateway's per-process random secret.
"""
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from .identity import IdentityError, _digest, _timestamp
from .game_service import _engine_game_retired, _load_builtin_config, _safe_id, retired_engine_ids

ENGINES = {
    "alley8": {"teacher": "/teacher/", "student": "/student/"},
    "pico": {"teacher": "/dashboard", "student": "/student.html"},
    "donut": {"teacher": "/teacher.html", "student": "/student.html"},
    "edu-runner-3d": {"teacher": "/teacher.html", "student": "/"},
    "eduworld-3d": {"teacher": "/teacher.html", "student": "/student.html"},
}


class EngineBridge:
    # The engine gateway asks ``authorize`` for every proxied request, so the retire switch
    # is read at most once in this many seconds per process. Retiring a game therefore takes
    # effect within a few seconds, not instantly.
    RETIRED_CACHE_SECONDS = 5.0

    def __init__(self, identity, games, materials=None):
        self.identity, self.db, self.games, self.materials = identity, identity.db, games, materials
        self._retired_cache = None  # (monotonic deadline, frozenset of retired engine ids)

    def _retired_engines(self):
        now = time.monotonic()
        cached = self._retired_cache
        if cached is not None and now < cached[0]:
            return cached[1]
        # A read failure is raised and nothing stale is served.
        self._retired_cache = None
        retired = retired_engine_ids(_load_builtin_config(self.db))
        if self.RETIRED_CACHE_SECONDS > 0:
            self._retired_cache = (now + self.RETIRED_CACHE_SECONDS, retired)
        return retired

    @staticmethod
    def require_internal(authorization):
        secret = os.environ.get("THINKGROW_ENGINE_BRIDGE_SECRET", "")
        if not secret or len(secret) < 32:
            raise IdentityError("게임 게이트웨이가 구성되지 않았습니다.", 503, "ENGINE_NOT_CONFIGURED")
        if not hmac.compare_digest(authorization, "Bearer " + secret):
            raise IdentityError("서버 호출 인증이 필요합니다.", 401, "ENGINE_BRIDGE_AUTH_REQUIRED")

    def _scope(self, actor, game_id, class_id):
        if not isinstance(actor, dict) or actor.get("role") not in {"teacher", "student"} or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        if game_id not in ENGINES:
            raise IdentityError("허용된 내장 게임만 실행할 수 있습니다.", 404, "ENGINE_NOT_FOUND")
        class_id = _safe_id(class_id, "학급")
        self.games._verify_class_access(actor, class_id, action="game" if actor["role"] == "teacher" else "read")
        # GAME-V4a: a retired engine game is closed on every admission path (issue, exchange,
        # authorize, lease all pass through here), including rooms opened before it was retired.
        if game_id in self._retired_engines():
            raise _engine_game_retired()
        room = self.db.collection("gameRooms").document(game_id + "__" + class_id).get()
        if not room.exists or room.to_dict().get("status") != "running":
            raise IdentityError("선생님이 이 학급의 게임 방을 열어 주세요.", 409, "ENGINE_ROOM_CLOSED")
        if actor["role"] == "student":
            self.identity.authorize_student_class(actor["id"], class_id)
            if actor["id"] not in room.to_dict().get("participants", {}):
                raise IdentityError("안내받은 방 코드로 먼저 참여해 주세요.", 403, "ROOM_NOT_JOINED")
        return room.to_dict()

    def issue(self, actor, game_id, payload, cookie):
        origin = os.environ.get("THINKGROW_ENGINE_ORIGIN", "")
        parsed = urlsplit(origin)
        if (not origin or parsed.scheme not in {"https", "http"} or not parsed.hostname
                or parsed.username or parsed.password or parsed.query or parsed.fragment
                or parsed.path not in {"", "/"}):
            raise IdentityError("온라인 게임 실행 주소가 아직 구성되지 않았습니다.", 503, "ENGINE_NOT_CONFIGURED")
        if self.identity.settings.mode == "cloud" and parsed.scheme != "https":
            raise IdentityError("게임 실행에는 HTTPS가 필요합니다.", 503, "ENGINE_NOT_CONFIGURED")
        room = self._scope(actor, game_id, payload.get("class_id"))
        claims = self.identity.auth.verify_session_cookie(cookie, check_revoked=True, app=self.identity.app)
        token = secrets.token_urlsafe(32); now = datetime.now(timezone.utc)
        self.db.collection("engineEntryTokens").document(_digest(token)).create({
            "actor_id": actor["id"], "role": actor["role"], "uid": claims["uid"],
            "auth_time": claims["auth_time"], "game_id": game_id, "class_id": payload["class_id"],
            "run_id": room["run_id"],
            "created_at": now, "expires_at": now + timedelta(seconds=60), "consumed": False})
        return {"launch_url": origin.rstrip("/") + "/engine-launch", "token": token, "expires_in": 60}

    def _actor(self, row):
        user = self.identity.auth.get_user(row["uid"], app=self.identity.app)
        if user.disabled or row["auth_time"] < user.tokens_valid_after_timestamp / 1000:
            raise IdentityError("게임 입장 인증이 만료되었습니다.", 401, "ENGINE_SESSION_REVOKED")
        mapping = self.db.collection("uidMappings").document(row["uid"]).get()
        if (not mapping.exists or mapping.to_dict().get("active") is not True
                or mapping.to_dict().get("app_user_id") != row["actor_id"] or mapping.to_dict().get("role") != row["role"]):
            raise IdentityError("게임 계정 권한이 없습니다.", 401, "ENGINE_SESSION_REVOKED")
        actor = self.identity._teacher_profile(row["uid"]) if row["role"] == "teacher" else self.identity._student_profile(row["actor_id"])[0]
        if self.identity.settings.onboarding_required:
            from .account_setup import AccountSetupService
            AccountSetupService(self.identity).require_access(actor)
        room = self._scope(actor, row["game_id"], row["class_id"])
        if row.get("run_id") != room.get("run_id"):
            raise IdentityError("새 게임 방이 열렸습니다. 새 QR로 입장해 주세요.", 401, "ENGINE_SESSION_REVOKED")
        return {**actor, "engine_room_code": room["room_code"]}

    def exchange(self, payload):
        token = payload.get("token", "")
        if not isinstance(token, str) or not 30 <= len(token) <= 200:
            raise IdentityError("입장 정보를 확인해 주세요.", 401, "ENGINE_ENTRY_INVALID")
        ref = self.db.collection("engineEntryTokens").document(_digest(token)); snap = ref.get()
        row = snap.to_dict() if snap.exists else {}
        if not row or row.get("consumed") or (_timestamp(row.get("expires_at")) or 0) <= time.time():
            raise IdentityError("입장 정보가 만료되었거나 이미 사용되었습니다.", 401, "ENGINE_ENTRY_INVALID")
        actor = self._actor(row); session = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        session_row = {key: row[key] for key in ("actor_id", "role", "uid", "auth_time", "game_id", "class_id", "run_id")}
        session_row.update(created_at=now, expires_at=now + timedelta(hours=8))
        @self.identity._transactional
        def consume(tx):
            current = ref.get(transaction=tx)
            if not current.exists or current.to_dict().get("consumed") or (_timestamp(current.to_dict().get("expires_at")) or 0) <= time.time():
                raise IdentityError("입장 정보를 다시 발급받아 주세요.", 401, "ENGINE_ENTRY_INVALID")
            tx.update(ref, {"consumed": True, "consumed_at": now})
            tx.create(self.db.collection("engineSessions").document(_digest(session)), session_row)
        consume(self.db.transaction())
        return {"session": session, **self._public_context(session_row, actor)}

    @staticmethod
    def _public_context(row, actor):
        return {"game_id": row["game_id"], "class_id": row["class_id"], "role": row["role"],
                "actor_id": actor["id"], "display_name": actor["name"],
                "room_code": actor["engine_room_code"],
                "entry": ENGINES[row["game_id"]][row["role"]]}

    def authorize(self, payload):
        secret = payload.get("session", "")
        if not isinstance(secret, str) or not 30 <= len(secret) <= 200:
            raise IdentityError("게임 입장이 필요합니다.", 401, "ENGINE_AUTH_REQUIRED")
        snap = self.db.collection("engineSessions").document(_digest(secret)).get()
        row = snap.to_dict() if snap.exists else {}
        if (not row or (_timestamp(row.get("expires_at")) or 0) <= time.time()
                or row.get("game_id") != payload.get("game_id")):
            raise IdentityError("게임 입장이 만료되었습니다.", 401, "ENGINE_AUTH_REQUIRED")
        return self._public_context(row, self._actor(row))

    def lease(self, payload):
        ctx = self.authorize(payload)
        runtime = _safe_id(payload.get("runtime_id"), "실행 ID")
        lease_id = ctx["game_id"] + "__" + ctx["class_id"]
        ref = self.db.collection("engineLeases").document(lease_id)
        now = datetime.now(timezone.utc)
        @self.identity._transactional
        def claim(tx):
            snap = ref.get(transaction=tx); previous = snap.to_dict() if snap.exists else {}
            if previous.get("runtime_id") != runtime and (_timestamp(previous.get("expires_at")) or 0) > now.timestamp():
                raise IdentityError("게임 실행 서버를 복구 중입니다. 잠시 후 다시 입장해 주세요.", 409, "ENGINE_LEASE_BUSY")
            same = previous.get("runtime_id") == runtime and previous.get("class_id") == ctx["class_id"]
            fence = previous.get("fence", 0) + (0 if same else 1)
            tx.set(ref, {"runtime_id": runtime, "class_id": ctx["class_id"], "fence": fence,
                         "expires_at": now + timedelta(seconds=30)})
            return fence
        fence = claim(self.db.transaction())
        state_ref = self.db.collection("engineStates").document(ctx["game_id"] + "__" + ctx["class_id"])
        state = state_ref.get()
        snapshot = None
        if payload.get("load") is True and state.exists:
            record = state.to_dict(); blob = self.materials.bucket.blob(record["object"])
            raw = blob.download_as_bytes(if_generation_match=record["generation"])
            if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), record["sha256"]):
                raise IdentityError("게임 복구 자료 검증에 실패했습니다.", 503, "ENGINE_CHECKPOINT_INVALID")
            snapshot = json.loads(raw)
        room = self.db.collection('gameRooms').document(lease_id).get().to_dict() or {}
        return {"fence": fence, "state": snapshot, "run_id": room.get('run_id')}

    def renew_lease(self, payload):
        """Internal-only renewal for an existing fenced class runtime."""
        gid, cid = payload.get('game_id'), _safe_id(payload.get('class_id'), '학급')
        if gid not in ENGINES:
            raise IdentityError('게임을 확인해 주세요.', 404, 'ENGINE_NOT_FOUND')
        runtime = _safe_id(payload.get('runtime_id'), '실행 ID')
        ref = self.db.collection('engineLeases').document(gid + '__' + cid)
        room_ref = self.db.collection('gameRooms').document(gid + '__' + cid)
        now = datetime.now(timezone.utc)
        @self.identity._transactional
        def renew(tx):
            snap, room = ref.get(transaction=tx), room_ref.get(transaction=tx)
            lease, state = (snap.to_dict() or {}), (room.to_dict() or {})
            if (not snap.exists or lease.get('runtime_id') != runtime
                    or lease.get('fence') != payload.get('fence')
                    or (_timestamp(lease.get('expires_at')) or 0) <= now.timestamp()
                    or not room.exists or state.get('status') != 'running'
                    or state.get('run_id') != payload.get('run_id')):
                raise IdentityError('게임 실행 권한이 종료되었습니다.', 409, 'ENGINE_LEASE_LOST')
            tx.update(ref, {'expires_at': now + timedelta(seconds=30)})
            return {'fence': lease['fence']}
        return renew(self.db.transaction())

    def checkpoint(self, payload):
        gid = payload.get("game_id"); cid = _safe_id(payload.get("class_id"), "학급")
        if gid not in ENGINES or not isinstance(payload.get("state"), dict):
            raise IdentityError("게임 상태를 확인해 주세요.", 400, "ENGINE_CHECKPOINT_INVALID")
        raw = json.dumps(payload["state"], ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
        if len(raw) > 12 * 1024 * 1024:
            raise IdentityError("게임 상태 저장 용량을 초과했습니다.", 413, "ENGINE_CHECKPOINT_TOO_LARGE")
        lease_ref = self.db.collection("engineLeases").document(gid + "__" + cid)
        def valid(data):
            return (data.get("runtime_id") == payload.get("runtime_id") and data.get("fence") == payload.get("fence")
                    and data.get("class_id") == cid and (_timestamp(data.get("expires_at")) or 0) > time.time())
        current = lease_ref.get()
        if not current.exists or not valid(current.to_dict()):
            raise IdentityError("게임 실행 소유권이 종료되었습니다.", 409, "ENGINE_LEASE_LOST")
        path = f"engines/{gid}/{cid}/{secrets.token_hex(16)}.json"
        blob = self.materials.bucket.blob(path); blob.upload_from_string(raw, content_type="application/json", if_generation_match=0)
        blob.reload(); digest = hashlib.sha256(raw).hexdigest()
        if hashlib.sha256(blob.download_as_bytes(if_generation_match=blob.generation)).hexdigest() != digest:
            raise IdentityError("게임 상태 저장 검증에 실패했습니다.", 503, "ENGINE_CHECKPOINT_INVALID")
        @self.identity._transactional
        def save(tx):
            lease = lease_ref.get(transaction=tx)
            if not lease.exists or not valid(lease.to_dict()):
                raise IdentityError("게임 실행 소유권이 종료되었습니다.", 409, "ENGINE_LEASE_LOST")
            tx.set(self.db.collection("engineStates").document(gid + "__" + cid), {
                "game_id": gid, "class_id": cid, "object": path, "generation": blob.generation,
                "sha256": digest, "bytes": len(raw), "updated_at": datetime.now(timezone.utc)})
        save(self.db.transaction())
        return {"saved": True, "sha256": digest}
