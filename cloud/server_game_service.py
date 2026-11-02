"""Lifecycle, quarantine, review, build, and deployment service for server-type games.

State Machine:
  제출(submitted) -> 격리·정적 검사(quarantined) -> 독립 검토(pending_review)
  -> 제한된 빌드(pending_build -> built) -> 불변 버전 승인(approved)
  -> 운영자 배포(deployed) -> 교사별 설치·업데이트·복원(installed / rollback)

Security Invariants:
1. Teacher-authored server code is NEVER executed on the main API server or games_runtime.js.
2. Builds use a dedicated restricted cloud identity, never the API's identity or database/secret permissions.
   If builder isolation is unverified, build is blocked and package remains quarantined.
3. Review and approval require configured reviewer UIDs and forbid self-approval.
4. Server game execution and deployment are disabled by default (THINKGROW_SERVER_GAMES_ENABLED="0").
5. Student/Teacher sessions are short-lived, scope-limited, HMAC-signed, verify class and installed module validity, and reject cross-access.
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
from typing import Any, Dict, List, Optional, Set, Tuple
import uuid
from urllib.parse import urlsplit

from .identity import IdentityError
from .marketplace_payments import require_marketplace_access
from .server_game_package import ALLOWED_SERVER_GAME_EVENTS, inspect_server_package
from .server_game_build import cleanup_build_context, prepare_build, verified_image
from .server_game_cloud import (
    ready_service, runtime_identity_token, runtime_state_exchange, v2_service,
    verify_server_game_isolation_config, verify_cloud_run_invoker_iam
)

SERVER_GAME_TERMS_VERSION = "teacher-server-game-submission-v1"
SUBMISSION_COLLECTION = "serverGameSubmissions"
MODULES_COLLECTION = "gameModules"
BACKUP_COLLECTION = "gameModuleBackups"
AUDIT_COLLECTION = "auditLogs"

REVIEWER_ENV_VAR = "THINKGROW_GAME_PACKAGE_REVIEWER_UIDS"
ENABLED_ENV_VAR = "THINKGROW_SERVER_GAMES_ENABLED"
BUILD_ISOLATION_ENV_VAR = "THINKGROW_BUILD_ISOLATION_VERIFIED"
SESSION_SECRET_ENV_VAR = "THINKGROW_GAME_SESSION_SECRET"
RUNTIME_NETWORK_ISOLATION_ENV_VAR = "THINKGROW_SERVER_GAME_NETWORK_ISOLATION_VERIFIED"
RUNTIME_NETWORK_ENV_VAR = "THINKGROW_UNTRUSTED_VPC_NETWORK"
RUNTIME_SUBNET_ENV_VAR = "THINKGROW_UNTRUSTED_VPC_SUBNET"
RUNTIME_NETWORK_TAG = "thinkgrow-untrusted-game"

DEFAULT_TICKET_TTL_SECONDS = 300  # 5 minutes


def _safe_id(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 200:
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    val = value.strip()
    if any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in val):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return val


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _install_id(owner_id: str, source_module_id: str) -> str:
    return "server-install-" + hashlib.sha256(f"{owner_id}:{source_module_id}".encode("utf-8")).hexdigest()[:32]


def _runtime_network_config() -> Tuple[str, str]:
    network = os.environ.get(RUNTIME_NETWORK_ENV_VAR, "").strip()
    subnet = os.environ.get(RUNTIME_SUBNET_ENV_VAR, "").strip()
    if (os.environ.get(RUNTIME_NETWORK_ISOLATION_ENV_VAR) != "1"
            or not re.fullmatch(r"[a-z][a-z0-9-]{0,61}[a-z0-9]", network)
            or not re.fullmatch(r"[a-z][a-z0-9-]{0,61}[a-z0-9]", subnet)):
        raise IdentityError(
            "서버형 게임 전용 VPC·서브넷과 차단 방화벽 검증 설정이 필요합니다.",
            503, "SERVER_GAME_NETWORK_NOT_CONFIGURED")
    return network, subnet


def render_server_game_template(project_id: str, region: str, module_id: str, image_digest: str,
                                 manifest: Optional[Dict[str, Any]] = None,
                                 owner_id: str = "release", vpc_network: Optional[str] = None,
                                 vpc_subnetwork: Optional[str] = None) -> Tuple[str, Dict[str, Any]]:
    """Render Knative / Cloud Run service descriptor for isolated server game container."""
    template_path = os.path.join(os.path.dirname(__file__), "run-server-game.template.yaml")
    template_content = ""
    if os.path.exists(template_path):
        with open(template_path, "r", encoding="utf-8") as f:
            template_content = f.read()
    else:
        template_content = """apiVersion: serving.knative.dev/v1
kind: Service
metadata:
  name: thinkgrow-game-untrusted-REPLACE_MODULE_ID
  labels:
    cloud.googleapis.com/location: us-central1
  annotations:
    run.googleapis.com/ingress: all
spec:
  template:
    metadata:
      annotations:
        run.googleapis.com/ingress: all
        autoscaling.knative.dev/minScale: '0'
        autoscaling.knative.dev/maxScale: '2'
        run.googleapis.com/execution-environment: gen2
        run.googleapis.com/network-interfaces: '[{"network":"REPLACE_WITH_UNTRUSTED_VPC_NETWORK","subnetwork":"REPLACE_WITH_UNTRUSTED_VPC_SUBNET","tags":"thinkgrow-untrusted-game"}]'
        run.googleapis.com/vpc-access-egress: all-traffic
    spec:
      serviceAccountName: tg-game-runtime@REPLACE_WITH_PROJECT_ID.iam.gserviceaccount.com
      containerConcurrency: 80
      timeoutSeconds: 300
      containers:
        - image: REPLACE_WITH_APPROVED_IMAGE_DIGEST
          ports:
            - containerPort: 8080
          resources:
            limits:
              cpu: '1.0'
              memory: 512Mi
"""

    configured_network, configured_subnet = _runtime_network_config()
    network = vpc_network or configured_network
    subnet = vpc_subnetwork or configured_subnet
    if (not re.fullmatch(r"[a-z][a-z0-9-]{0,61}[a-z0-9]", network)
            or not re.fullmatch(r"[a-z][a-z0-9-]{0,61}[a-z0-9]", subnet)):
        raise IdentityError("서버형 게임 VPC·서브넷 이름이 올바르지 않습니다.", 503, "SERVER_GAME_NETWORK_NOT_CONFIGURED")
    clean_module_id = re.sub(r"[^a-z0-9-]", "-", module_id.lower()).strip("-")[:40]

    rendered_yaml = template_content.replace(
        "REPLACE_MODULE_ID", clean_module_id
    ).replace(
        "REPLACE_WITH_PROJECT_ID", project_id
    ).replace(
        "REPLACE_WITH_APPROVED_IMAGE_DIGEST", image_digest
    ).replace(
        "REPLACE_WITH_UNTRUSTED_VPC_NETWORK", network
    ).replace(
        "REPLACE_WITH_UNTRUSTED_VPC_SUBNET", subnet
    ).replace("REPLACE_WITH_SOURCE_GAME_ID", module_id)

    resources = (manifest or {}).get("resources") or {}
    runtime = (manifest or {}).get("runtime") or {}

    cpu = str(resources.get("cpu") or "1.0")
    memory = str(resources.get("memory") or "512Mi")
    timeout = int(resources.get("timeout_seconds") or 300)
    concurrency = int(resources.get("max_concurrency") or 80)
    max_scale = str(resources.get("max_instances") or "2")
    port = int(runtime.get("port") or 8080)
    health_path = str(runtime.get("health_path") or "/api/health")

    scope_hash = hashlib.sha256(f"{owner_id}:{module_id}:{image_digest}".encode()).hexdigest()[:24]
    service_name = f"tg-game-{clean_module_id[:16]}-{scope_hash}"
    service_dict = {
        "apiVersion": "serving.knative.dev/v1",
        "kind": "Service",
        "metadata": {
            "name": service_name,
            "labels": {
                "cloud.googleapis.com/location": region,
                "app.kubernetes.io/managed-by": "thinkgrow-operator",
                "thinkgrow.school/runtime-boundary": "isolated-server-game",
            },
            "annotations": {
                "run.googleapis.com/ingress": "all",
            },
        },
        "spec": {
            "template": {
                "metadata": {
                    "annotations": {
                        "run.googleapis.com/ingress": "all",
                        "autoscaling.knative.dev/minScale": "0",
                        "autoscaling.knative.dev/maxScale": max_scale,
                        "run.googleapis.com/execution-environment": "gen2",
                        "run.googleapis.com/cpu-throttling": "true",
                        "run.googleapis.com/network-interfaces": json.dumps([{
                            "network": network,
                            "subnetwork": subnet,
                            "tags": RUNTIME_NETWORK_TAG,
                        }], separators=(",", ":")),
                        "run.googleapis.com/vpc-access-egress": "all-traffic",
                    },
                },
                "spec": {
                    "serviceAccountName": f"tg-game-runtime@{project_id}.iam.gserviceaccount.com",
                    "containerConcurrency": concurrency,
                    "timeoutSeconds": timeout,
                    "containers": [
                        {
                            "image": image_digest,
                            "ports": [{"containerPort": port}],
                            "resources": {
                                "limits": {
                                    "cpu": cpu,
                                    "memory": memory,
                                },
                            },
                            "env": [
                                {"name": "NODE_ENV", "value": "production"},
                                {"name": "THINKGROW_RUNTIME_ISOLATION", "value": "1"},
                                {"name": "THINKGROW_GAME_ID", "value": module_id},
                                {"name": "THINKGROW_CLASS_ID", "value": "release-probe"},
                                {"name": "THINKGROW_RUN_ID", "value": "release-probe"},
                                {"name": "THINKGROW_RUNTIME_MODE", "value": "release-probe"},
                            ],
                            "startupProbe": {
                                "httpGet": {"path": health_path, "port": port},
                                "initialDelaySeconds": 2,
                                "periodSeconds": 5,
                                "failureThreshold": 10,
                            },
                            "livenessProbe": {
                                "httpGet": {"path": health_path, "port": port},
                                "periodSeconds": 15,
                            },
                        }
                    ],
                },
            },
        },
    }

    # JSON is also valid YAML; this keeps the operator receipt identical to the actual spec.
    return json.dumps(service_dict, ensure_ascii=False, indent=2), service_dict


def notify_gateway_terminate_run(run_id: str, *, reason: str = "run_terminated") -> int:
    """Best-effort same-instance notice; persisted session invalidation remains authoritative."""
    gateway_url = os.environ.get("THINKGROW_GATEWAY_CONTROL_URL", "").rstrip("/")
    control_secret = os.environ.get("THINKGROW_GATEWAY_CONTROL_SECRET", "")
    try:
        parsed = urlsplit(gateway_url)
        local_gateway = (parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
                         and parsed.port is not None and not parsed.username and not parsed.password
                         and not parsed.path and not parsed.query and not parsed.fragment)
    except ValueError:
        local_gateway = False
    if not local_gateway or len(control_secret) < 32:
        return 0
    endpoint = f"{gateway_url}/api/games/server-sessions/control/terminate-run"
    try:
        import urllib.request
        req = urllib.request.Request(
            endpoint,
            data=json.dumps({"run_id": run_id, "reason": reason}).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {control_secret}"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return int(data.get("sockets_closed", 0))
    except Exception:
        return 0


class ServerGameService:
    """Service managing the secure lifecycle of server-type games."""

    def __init__(self, db: Any, bucket: Any = None, identity: Any = None, *, build_bucket: Any = None,
                 session_secret: Optional[str] = None, cloud_client: Any = None, runtime_token_provider=None, runtime_state_client=None):
        self.db = db
        self.bucket = bucket
        self.build_bucket = build_bucket
        self.identity = identity
        self.cloud_client = cloud_client
        self.runtime_token_provider = runtime_token_provider or runtime_identity_token
        self.runtime_state_client = runtime_state_client or (lambda origin, payload: runtime_state_exchange(origin, payload, self.runtime_token_provider))
        # Safe-by-default: Explicitly passed session_secret takes precedence;
        # otherwise dynamic lookup from environment. Never fall back to an insecure hardcoded secret.
        self._session_secret = session_secret
        self._activity_roster_cache = {}
        self._login_check_cache = {}

    def _login_context(self, actor, primary_cookie):
        if self.identity is None:
            return {}
        if not primary_cookie:
            raise IdentityError("원래 로그인 화면에서 게임에 다시 입장해 주세요.", 401, "AUTH_REQUIRED")
        try:
            claims = self.identity.auth.verify_session_cookie(primary_cookie, check_revoked=True, app=self.identity.app)
            uid, auth_time = claims.get("uid"), claims.get("auth_time")
            if (not isinstance(uid, str) or not uid or isinstance(auth_time, bool)
                    or not isinstance(auth_time, (int, float))):
                raise ValueError()
            context = {"auth_uid": uid, "auth_time": auth_time}
            self._verify_login_context({**context, "actor_id": actor["id"], "role": actor["role"]})
            return context
        except IdentityError:
            raise
        except Exception:
            raise IdentityError("로그인을 확인할 수 없습니다.", 401, "AUTH_REQUIRED") from None

    def _verify_login_context(self, claims):
        if self.identity is None:
            return
        uid, auth_time = claims.get("auth_uid"), claims.get("auth_time")
        if (not isinstance(uid, str) or not uid or isinstance(auth_time, bool)
                or not isinstance(auth_time, (int, float))):
            raise IdentityError("원래 로그인 화면에서 게임에 다시 입장해 주세요.", 401, "GAME_LOGIN_CONTEXT_REQUIRED")
        key = (uid, auth_time, claims.get("actor_id"), claims.get("role"))
        now = time.monotonic()
        if self._login_check_cache.get(key, 0) > now:
            return
        try:
            user = self.identity.auth.get_user(uid, app=self.identity.app)
            mapping = self.db.collection("uidMappings").document(uid).get().to_dict() or {}
            if (user.disabled or auth_time < user.tokens_valid_after_timestamp / 1000
                    or mapping.get("active") is not True or mapping.get("role") != claims.get("role")
                    or mapping.get("app_user_id") != claims.get("actor_id")):
                raise ValueError()
        except Exception:
            raise IdentityError("게임 로그인 권한이 만료되었습니다. 다시 로그인해 주세요.", 401, "GAME_SESSION_REVOKED") from None
        if len(self._login_check_cache) >= 1024:
            self._login_check_cache.pop(next(iter(self._login_check_cache)))
        self._login_check_cache[key] = now + 5

    def _get_session_secret(self) -> str:
        if self._session_secret is not None:
            return self._session_secret
        return os.environ.get(SESSION_SECRET_ENV_VAR, "")

    # --------------------------------------------------------------------------
    # Security & Role Helpers
    # --------------------------------------------------------------------------
    def _is_server_games_enabled(self) -> bool:
        """Check if server games execution and deployment are explicitly enabled."""
        return os.environ.get(ENABLED_ENV_VAR, "0") in {"1", "true", "True"}

    def _get_reviewer_uids(self) -> Set[str]:
        raw = os.environ.get(REVIEWER_ENV_VAR, "")
        if not raw:
            return set()
        return {uid.strip() for uid in raw.split(",") if uid.strip()}

    def _is_reviewer(self, actor: Dict[str, Any]) -> bool:
        if not isinstance(actor, dict) or actor.get("role") != "teacher":
            return False
        uid = self._actor_uid(actor)
        reviewers = self._get_reviewer_uids()
        return bool(uid and uid in reviewers)

    def _require_reviewer(self, actor: Dict[str, Any]) -> str:
        if not isinstance(actor, dict) or actor.get("role") != "teacher":
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        reviewers = self._get_reviewer_uids()
        if not reviewers:
            raise IdentityError(
                "검토자 계정(THINKGROW_GAME_PACKAGE_REVIEWER_UIDS)이 설정되지 않아 서버형 게임 검토 및 승인을 진행할 수 없습니다.",
                403, "REVIEW_DISABLED_NO_REVIEWERS"
            )
        uid = self._actor_uid(actor)
        if not uid or uid not in reviewers:
            raise IdentityError("서버형 게임 검토 권한이 없습니다.", 403, "REVIEWER_PERMISSION_REQUIRED")
        return uid

    def _actor_uid(self, actor):
        if self.identity and actor.get("role") == "teacher":
            profile = self.db.collection("teachers").document(actor["id"]).get()
            return (profile.to_dict() or {}).get("uid", "") if profile.exists else ""
        return actor.get("uid") or actor.get("id")

    def _require_teacher(self, actor: Dict[str, Any]) -> str:
        if not isinstance(actor, dict) or actor.get("role") != "teacher":
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        return actor["id"]

    def _record_audit(self, actor_id: str, action: str, target_id: str, details: Dict[str, Any]) -> None:
        try:
            self.db.collection(AUDIT_COLLECTION).document(uuid.uuid4().hex).set({
                "actor_id": actor_id,
                "action": action,
                "target_type": "server_game_submission",
                "target_id": target_id,
                "details": details,
                "created_at": _now_iso(),
            })
        except Exception:
            pass

    def _run_db_transaction(self, operation):
        """Run a Firestore transaction; simple test doubles use the callback directly."""
        transaction_factory = getattr(self.db, "transaction", None)
        if not callable(transaction_factory):
            return operation(None)
        try:
            from google.cloud.firestore import transactional
        except ImportError as exc:
            raise IdentityError("회차 잠금을 원자적으로 확인할 수 없습니다.", 503, "TRANSACTION_UNAVAILABLE") from exc
        transaction = transaction_factory()

        @transactional
        def commit(tx):
            return operation(tx)

        return commit(transaction)

    def _authorize_run_control(self, actor, class_id, game_id, run_id, *, require_running=True):
        """Only a class teacher may control a server-game execution run."""
        self._require_teacher(actor)
        if require_running:
            return self._live_runtime(actor, game_id, class_id, run_id=run_id)
        class_doc = self._authorize_actor_class(actor, class_id)
        self._verify_game_installed_for_class(class_doc, game_id)
        return None

    @staticmethod
    def _validate_lease_ttl(ttl_seconds):
        if isinstance(ttl_seconds, bool) or not isinstance(ttl_seconds, int) or not 15 <= ttl_seconds <= 300:
            raise IdentityError("실행 임대 시간은 15초에서 300초 사이여야 합니다.", 400, "INVALID_LEASE_TTL")
        return ttl_seconds

    @staticmethod
    def _validate_fence(fence):
        if isinstance(fence, bool) or not isinstance(fence, int) or fence < 1:
            raise IdentityError("실행 펜스 값이 올바르지 않습니다.", 400, "INVALID_FENCE")
        return fence

    @staticmethod
    def _assert_run_scope(data, class_id, game_id):
        if data and (data.get("class_id") != class_id or data.get("game_id") != game_id):
            raise IdentityError("실행 회차가 요청한 게임·학급에 속하지 않습니다.", 409, "RUN_SCOPE_CONFLICT")

    def _pseudonymous_actor_id(self, actor_id: str, run_id: str) -> str:
        secret = self._get_session_secret()
        if not secret or len(secret) < 16:
            raise IdentityError("게임 세션 서명 비밀키 설정을 확인해 주세요.", 503, "SESSION_SECRET_NOT_CONFIGURED")
        value = f"{run_id}\0{actor_id}".encode("utf-8")
        digest = hmac.new(secret.encode("utf-8"), value, hashlib.sha256).hexdigest()[:24]
        return "actor-" + digest

    def _game_host_context(self, claims: Dict[str, Any], runtime: Dict[str, Any]) -> Dict[str, Any]:
        owner_id = str(runtime.get("owner_id") or claims.get("owner_id") or "")
        source_module_id = str(runtime.get("source_module_id") or claims.get("game_id") or "")
        version = str(runtime.get("version") or claims.get("version") or "")
        content_sha256 = str(runtime.get("content_hash") or "")
        if not content_sha256:
            digest = str(runtime.get("image_digest") or claims.get("image_digest") or "")
            if "@sha256:" in digest:
                content_sha256 = digest.split("@sha256:", 1)[1]
            elif ":sha256:" in digest:
                content_sha256 = digest.split(":sha256:", 1)[1]
            else:
                content_sha256 = hashlib.sha256(f"{owner_id}:{source_module_id}:{version}".encode("utf-8")).hexdigest()
        install_id = str(runtime.get("install_id") or runtime.get("id") or _install_id(owner_id, source_module_id))
        if (not owner_id or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,31}", source_module_id)
                or not version or not re.fullmatch(r"[0-9a-f]{64}", content_sha256)
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", install_id)):
            raise IdentityError("G1 게임 host identity를 승인 버전에서 구성할 수 없습니다.", 409, "GAME_HOST_CONTEXT_INVALID")
        publisher_id = "server-" + hashlib.sha256(owner_id.encode("utf-8")).hexdigest()[:24]
        scope = {"class_id": claims["class_id"]}
        if claims.get("role") == "student":
            scope["student_id"] = self._pseudonymous_actor_id(claims["actor_id"], claims["run_id"])
        permissions = runtime.get("permissions") or {}
        events = permissions.get("events", [])
        if (not isinstance(events, list)
                or any(not isinstance(event, str) or event not in ALLOWED_SERVER_GAME_EVENTS for event in events)):
            raise IdentityError("승인된 게임 이벤트 capability를 확인할 수 없습니다.", 409, "GAME_EVENT_CAPABILITY_INVALID")
        return {
            "publisher_id": publisher_id,
            "game_id": source_module_id,
            "game_release": f"{publisher_id}/{source_module_id}@{version}",
            "content_sha256": content_sha256,
            "install_id": install_id,
            "run_id": claims["run_id"],
            "credential_epoch": 0,
            "source": "cloud_server",
            "scope": scope,
            "capabilities": {"events": list(dict.fromkeys(events)), "checkpoint": "none"},
        }

    # --------------------------------------------------------------------------
    # 1. Submission & Static Inspection
    # --------------------------------------------------------------------------
    def submit_server_game(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        """Submit a server game package.

        The package is quarantined immediately without running or unpacking onto
        the live server. Static checks are executed to classify whether it meets
        manifest, archive, and credential security requirements.
        """
        teacher_id = self._require_teacher(actor)
        if not isinstance(payload, dict) or payload.get("privacy_confirmed") is not True:
            raise IdentityError(
                "학생 개인정보·학급 자료가 포함되지 않았음을 확인해야 제출할 수 있습니다.",
                400, "SUBMISSION_PRIVACY_REQUIRED"
            )
        visibility = payload.get("visibility")
        if visibility is not None:
            visibility = str(visibility).strip().lower()
            if visibility not in {"public", "private"}:
                raise IdentityError("올바른 공개 범위를 선택해 주세요 (public 또는 private).", 400, "INVALID_REQUEST")
        else:
            visibility = "private"
        rights_confirmed = payload.get("rights_confirmed") is True
        if visibility == "public" and not rights_confirmed:
            raise IdentityError("마켓플레이스 공개 제출에는 자료 공유 권리 확인이 필요합니다.",
                                400, "SUBMISSION_RIGHTS_REQUIRED")
        migration_key = payload.get("_migration_key")
        if migration_key is not None:
            if not isinstance(migration_key, str) or not re.fullmatch(r"[0-9a-f]{64}", migration_key):
                raise IdentityError("이관 중복 방지 키를 확인해 주세요.", 400, "INVALID_REQUEST")
            existing_rows = self.db.collection(SUBMISSION_COLLECTION).where(
                "_migration_key", "==", migration_key).limit(1).stream()
            for existing in existing_rows:
                doc = existing.to_dict() or {}
                if doc.get("owner_id") != teacher_id:
                    raise IdentityError("다른 계정의 이관 게임 제출과 충돌했습니다.", 409, "MIGRATION_CONFLICT")
                return self._submission_view(actor, existing.id, doc, detail=True)

        inspection = inspect_server_package(payload)
        submission_id = "sub-srv-" + uuid.uuid4().hex
        now = _now_iso()
        source_bytes = inspection["_source_bytes"]
        manifest = inspection.get("manifest") or {}

        storage_path = f"server-game-quarantine/{submission_id}/{inspection['package_hash']}/package.zip"
        generation = 1
        if self.bucket:
            try:
                blob = self.bucket.blob(storage_path)
                blob.upload_from_string(source_bytes, content_type="application/zip", if_generation_match=0)
                blob.reload()
                generation = int(blob.generation or 1)
            except Exception as exc:
                raise IdentityError("격리 스토리지에 패키지를 저장하지 못했습니다.", 503, "QUARANTINE_STORAGE_FAILED") from exc

        # Determine initial status based on inspection
        if inspection["valid"]:
            status = "pending_review"
            quarantine_status = "quarantined_verified"
        else:
            status = "quarantined_rejected"
            quarantine_status = "quarantined_rejected"

        doc = {
            "id": submission_id,
            "owner_id": teacher_id,
            "runtime_type": "server",
            "status": status,
            "quarantine_status": quarantine_status,
            "visibility": visibility,
            "rights_confirmed": rights_confirmed,
            "rights_confirmed_at": now if rights_confirmed else None,
            "marketplace_shared": False,
            "marketplace_published_at": None,
            "source_module_id": manifest.get("id") or "unknown-module",
            "title": manifest.get("name") or manifest.get("id") or submission_id,
            "version": manifest.get("version") or "0.0.0",
            "category": manifest.get("category") or "학습 게임",
            "description": payload.get("description") or manifest.get("description") or "",
            "subject": payload.get("subject", ""),
            "grade_band": payload.get("grade_band", ""),
            "tags": [t.strip() for t in payload.get("tags", []) if isinstance(t, str)][:10],
            "manifest": manifest,
            "inspection_reasons": inspection["reasons"],
            "inspection_warnings": inspection["warnings"],
            "package_hash": inspection["package_hash"],
            "content_hash": inspection["content_hash"],
            "package_bytes": len(source_bytes),
            "unpacked_bytes": inspection["unpacked_bytes"],
            "file_count": inspection["file_count"],
            "storage_path": storage_path,
            "archive_generation": str(generation),
            "privacy_confirmed": True,
            "terms_version": SERVER_GAME_TERMS_VERSION,
            "review": None,
            "build": None,
            "approval": None,
            "deployment": None,
            "revocation": None,
            "created_at": now,
            "updated_at": now,
        }
        if migration_key is not None:
            doc["_migration_key"] = migration_key

        self.db.collection(SUBMISSION_COLLECTION).document(submission_id).set(doc)
        self._record_audit(teacher_id, "server_game_submit", submission_id, {
            "source_module_id": doc["source_module_id"],
            "version": doc["version"],
            "package_hash": doc["package_hash"],
            "inspection_valid": inspection["valid"],
        })

        return self._submission_view(actor, submission_id, doc, detail=True)

    def inspect_server_game(self, actor: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
        """Inspect a server game package without persisting it."""
        self._require_teacher(actor)
        res = inspect_server_package(payload)
        return {
            "valid": res["valid"],
            "status": res["status"],
            "reasons": res["reasons"],
            "warnings": res["warnings"],
            "package_hash": res["package_hash"],
            "content_hash": res["content_hash"],
            "file_count": res["file_count"],
            "package_bytes": res["package_bytes"],
            "unpacked_bytes": res["unpacked_bytes"],
            "manifest": res["manifest"],
        }

    # --------------------------------------------------------------------------
    # Listing & Detail Views
    # --------------------------------------------------------------------------
    def _submission_view(self, actor: Dict[str, Any], submission_id: str, doc: Dict[str, Any],
                         reviewer_view: bool = False, detail: bool = False) -> Dict[str, Any]:
        is_owner = doc.get("owner_id") == actor.get("id")
        share = doc.get("marketplace_share") or {}
        visibility = doc.get("visibility") or ("public" if doc.get("marketplace_shared") else "private")
        view = {
            "id": submission_id,
            "title": doc.get("title"),
            "source_module_id": doc.get("source_module_id"),
            "version": doc.get("version"),
            "runtime_type": "server",
            "category": doc.get("category"),
            "status": doc.get("status"),
            "visibility": visibility,
            "rights_confirmed": bool(doc.get("rights_confirmed")),
            "marketplace_shared": bool(doc.get("marketplace_shared")),
            "marketplace_published_at": doc.get("marketplace_published_at") or share.get("published_at"),
            "withdrawn_at": None if (doc.get("marketplace_shared") or share.get("status") == "published") else (share.get("withdrawn_at") or doc.get("withdrawn_at")),
            "quarantine_status": doc.get("quarantine_status"),
            "package_hash": doc.get("package_hash"),
            "content_hash": doc.get("content_hash"),
            "package_bytes": doc.get("package_bytes"),
            "file_count": doc.get("file_count"),
            "is_owner": is_owner,
            "reviewer_view": reviewer_view or self._is_reviewer(actor),
            "created_at": doc.get("created_at"),
            "updated_at": doc.get("updated_at"),
            "installable": doc.get("status") == "deployed",
            "marketplace_share": {
                "status": (doc.get("marketplace_share") or {}).get("status"),
                "description": (doc.get("marketplace_share") or {}).get("description", ""),
                "tags": (doc.get("marketplace_share") or {}).get("tags", []),
                "subject": (doc.get("marketplace_share") or {}).get("subject", ""),
                "grade_band": (doc.get("marketplace_share") or {}).get("grade_band", ""),
                "published_at": (doc.get("marketplace_share") or {}).get("published_at"),
            },
        }
        if detail:
            view.update({
                "description": doc.get("description"),
                "manifest": doc.get("manifest"),
                "inspection_reasons": doc.get("inspection_reasons", []),
                "inspection_warnings": doc.get("inspection_warnings", []),
                "storage_path": doc.get("storage_path"),
                "review": doc.get("review"),
                "build": doc.get("build"),
                "approval": doc.get("approval"),
                "deployment": doc.get("deployment"),
                "revocation": doc.get("revocation"),
            })
        return view

    def _load_submission(self, submission_id: str) -> Tuple[Any, Dict[str, Any]]:
        clean_id = _safe_id(submission_id, "제출 ID")
        snap = self.db.collection(SUBMISSION_COLLECTION).document(clean_id).get()
        if not snap.exists:
            raise IdentityError("서버형 게임 제출물을 찾을 수 없습니다.", 404, "SUBMISSION_NOT_FOUND")
        return snap, snap.to_dict() or {}

    def get_submission(self, actor: Dict[str, Any], submission_id: str) -> Dict[str, Any]:
        self._require_teacher(actor)
        snap, doc = self._load_submission(submission_id)
        is_owner = doc.get("owner_id") == actor["id"]
        is_rev = self._is_reviewer(actor)
        if not is_owner and not is_rev:
            raise IdentityError("제출물에 접근할 권한이 없습니다.", 404, "SUBMISSION_NOT_FOUND")
        return self._submission_view(actor, snap.id, doc, reviewer_view=is_rev, detail=True)

    @staticmethod
    def _approval_deployment_is_current(doc: Dict[str, Any]) -> bool:
        approval = doc.get("approval") or {}
        deployment = doc.get("deployment") or {}
        if not isinstance(approval, dict) or not isinstance(deployment, dict):
            return False
        digest = approval.get("build_artifact_digest")
        return bool(
            doc.get("status") == "deployed"
            and approval.get("submission_id") == doc.get("id")
            and approval.get("package_hash") == doc.get("package_hash")
            and approval.get("content_hash") == doc.get("content_hash")
            and approval.get("version") == doc.get("version")
            and approval.get("source_module_id") == doc.get("source_module_id")
            and isinstance(digest, str) and digest
            and deployment.get("runtime_boundary") == "isolated-cloud-run"
            and deployment.get("image_digest") == digest
        )

    @classmethod
    def _marketplace_share_is_current(cls, doc: Dict[str, Any]) -> bool:
        share = doc.get("marketplace_share") or {}
        if not isinstance(share, dict):
            return False
        visibility = doc.get("visibility")
        # Legacy published records have no explicit visibility field; their
        # existing published state remains valid. New private records fail
        # closed even if a stale share marker is accidentally left behind.
        if visibility not in (None, "public"):
            return False
        if doc.get("rights_confirmed") is False:
            return False
        return bool(
            doc.get("marketplace_shared") is True
            and share.get("status") == "published"
            and share.get("package_hash") == doc.get("package_hash")
            and share.get("content_hash") == doc.get("content_hash")
            and share.get("version") == doc.get("version")
            and cls._approval_deployment_is_current(doc)
        )

    def publish_marketplace_share(self, actor, submission_id, payload):
        teacher_id = self._require_teacher(actor)
        snap, doc = self._load_submission(submission_id)
        if doc.get("owner_id") != teacher_id:
            raise IdentityError("본인이 제출한 서버형 게임만 공유할 수 있습니다.", 404,
                                "SUBMISSION_NOT_FOUND")
        if doc.get("status") != "deployed":
            raise IdentityError("격리 검토와 운영 배포가 완료된 서버형 게임만 파일 공유할 수 있습니다.",
                                409, "SERVER_GAME_NOT_DEPLOYED")
        if not isinstance(payload, dict) or payload.get("rights_confirmed") is not True \
                or payload.get("privacy_reviewed") is not True:
            raise IdentityError("공유 권리와 개인정보 검토를 모두 확인해야 합니다.", 400,
                                "SERVER_SHARE_CONFIRMATION_REQUIRED")
        # Approval/deployment linkage is required even before the first share.
        if not self._approval_deployment_is_current({**doc, "id": snap.id}):
            raise IdentityError("승인·배포 해시 연결을 확인할 수 없습니다.", 409,
                                "SERVER_GAME_APPROVAL_INVALID")
        previous = doc.get("marketplace_share") or {}
        if previous.get("status") == "published" and self._marketplace_share_is_current(doc):
            return {"id": snap.id, "status": "published", "already_published": True}

        description = payload.get("description", doc.get("description", ""))
        if not isinstance(description, str) or len(description.strip()) > 1000:
            raise IdentityError("설명은 1000자 이내로 입력해 주세요.", 400, "INVALID_REQUEST")
        tags = payload.get("tags", [])
        if (not isinstance(tags, list) or len(tags) > 10
                or any(not isinstance(tag, str) or not tag.strip() or len(tag.strip()) > 30
                       for tag in tags)):
            raise IdentityError("태그는 30자 이하 문자열 10개까지 입력할 수 있습니다.",
                                400, "INVALID_REQUEST")
        subject = payload.get("subject", "")
        grade_band = payload.get("grade_band", "")
        if (not isinstance(subject, str) or len(subject.strip()) > 100
                or not isinstance(grade_band, str) or len(grade_band.strip()) > 40):
            raise IdentityError("교과 또는 학년 정보의 길이를 확인해 주세요.", 400,
                                "INVALID_REQUEST")
        now = _now_iso()
        from .marketplace import search_blob_from_fields
        share = {
            "status": "published", "description": description.strip(),
            "tags": [tag.strip() for tag in tags], "subject": subject.strip(),
            "grade_band": grade_band.strip(), "version": doc.get("version"),
            "package_hash": doc.get("package_hash"), "content_hash": doc.get("content_hash"),
            "published_at": now, "withdrawn_at": None, "terms_version": "teacher-server-game-source-share-v1",
            "search_blob": search_blob_from_fields(
                doc.get("title", ""), description.strip(), subject.strip(), grade_band.strip(),
                category=doc.get("category", ""), tags=tags),
        }
        snap.reference.update({
            "marketplace_share": share, "marketplace_shared": True,
            "marketplace_published_at": now, "visibility": "public",
            "rights_confirmed": True, "rights_confirmed_at": now,
            "withdrawn_at": None, "updated_at": now,
        })
        self._record_audit(teacher_id, "server_game_marketplace_publish", snap.id, {
            "version": doc.get("version"), "package_hash": doc.get("package_hash")})
        return {"id": snap.id, "status": "published", "already_published": False}

    def withdraw_marketplace_share(self, actor, submission_id):
        teacher_id = self._require_teacher(actor)
        snap, doc = self._load_submission(submission_id)
        if doc.get("owner_id") != teacher_id:
            raise IdentityError("본인이 게시한 서버형 게임만 철회할 수 있습니다.", 404,
                                "SUBMISSION_NOT_FOUND")
        share = doc.get("marketplace_share") or {}
        if share.get("status") == "withdrawn":
            return {"id": snap.id, "status": "withdrawn", "already_withdrawn": True}
        if share.get("status") != "published":
            raise IdentityError("게시 중인 서버형 공유 자료를 찾을 수 없습니다.", 404,
                                "SERVER_GAME_SHARE_NOT_FOUND")
        now = _now_iso()
        snap.reference.update({"marketplace_share": {**share, "status": "withdrawn",
                                                       "withdrawn_at": now},
                               "marketplace_shared": False, "withdrawn_at": now, "updated_at": now})
        self._record_audit(teacher_id, "server_game_marketplace_withdraw", snap.id, {
            "version": doc.get("version"), "package_hash": doc.get("package_hash")})
        return {"id": snap.id, "status": "withdrawn"}

    def marketplace_share_record(self, actor, submission_id):
        self._require_teacher(actor)
        snap, doc = self._load_submission(submission_id)
        if not self._marketplace_share_is_current(doc):
            raise IdentityError("공유 중인 서버형 게임을 찾을 수 없습니다.", 404,
                                "SERVER_GAME_SHARE_NOT_FOUND")
        return {"id": snap.id, "submission": doc, "share": doc["marketplace_share"]}

    def marketplace_install_source(self, actor, submission_id):
        """Resolve a marketplace server game that may be installed into a class.

        This is stricter than a marketplace file download: the share must still
        be published, the independent approval must still match the deployed
        immutable image, and the deployment must expose the Cloud Run URL that
        the existing room/launch path uses. Revoked, unapproved, changed or
        unrunnable sources are reported with distinct codes instead of being
        silently installed.
        """
        teacher_id = self._require_teacher(actor)
        snap, doc = self._load_submission(submission_id)
        share = doc.get("marketplace_share") or {}
        if not isinstance(share, dict) or share.get("status") != "published":
            raise IdentityError("공유 중인 서버형 게임을 찾을 수 없습니다.", 404,
                                "SERVER_GAME_SHARE_NOT_FOUND")
        status = doc.get("status")
        if status == "revoked" or (doc.get("revocation") or {}).get("revoked_at"):
            raise IdentityError("승인이 철회된 서버형 게임은 설치·배정할 수 없습니다.", 409,
                                "SERVER_GAME_APPROVAL_REVOKED")
        if status != "deployed":
            raise IdentityError("운영 배포가 완료되지 않은 서버형 게임은 설치·배정할 수 없습니다.",
                                409, "SERVER_GAME_NOT_APPROVED")
        if not self._marketplace_share_is_current(doc):
            raise IdentityError("공유 중인 서버형 게임을 찾을 수 없습니다.", 404,
                                "SERVER_GAME_SHARE_NOT_FOUND")
        require_marketplace_access(self.db, teacher_id, "game", submission_id,
                                   {"owner_id": doc.get("owner_id"),
                                    "marketplace_share": share})
        if not self._approval_deployment_is_current({**doc, "id": snap.id}):
            raise IdentityError("승인·배포 해시 연결을 확인할 수 없어 설치·배정할 수 없습니다.",
                                409, "SERVER_GAME_APPROVAL_INVALID")
        deployment = doc.get("deployment") or {}
        url = deployment.get("cloud_run_url")
        if not isinstance(url, str) or not url.startswith("https://") or "REPLACE_" in url:
            raise IdentityError("실행 가능한 운영 배포 주소를 확인할 수 없습니다.", 409,
                                "SERVER_GAME_NOT_RUNNABLE")
        return {"id": snap.id, "submission": doc, "share": share,
                "owner_id": doc.get("owner_id"), "installer_id": teacher_id}

    def read_marketplace_archive(self, submission_id, doc):
        package_hash = str(doc.get("package_hash") or "")
        expected_path = f"server-game-quarantine/{submission_id}/{package_hash}/package.zip"
        generation_text = str(doc.get("archive_generation") or "")
        if (doc.get("storage_path") != expected_path
                or not re.fullmatch(r"[0-9a-f]{64}", package_hash)
                or not re.fullmatch(r"[0-9]{1,20}", generation_text)):
            raise IdentityError("서버형 게임 파일 연결을 확인할 수 없습니다.", 409,
                                "SERVER_GAME_ARCHIVE_INVALID")
        expected_generation = int(generation_text)
        if expected_generation < 1:
            raise IdentityError("서버형 게임 파일 연결을 확인할 수 없습니다.", 409,
                                "SERVER_GAME_ARCHIVE_INVALID")
        if self.bucket is None:
            raise IdentityError("서버형 게임 원본 저장소를 사용할 수 없습니다.", 503,
                                "SERVER_GAME_ARCHIVE_UNAVAILABLE")
        try:
            blob = self.bucket.blob(expected_path)
            blob.reload()
            generation = int(blob.generation or 0)
            if not generation or generation != expected_generation:
                raise IdentityError("서버형 게임 파일 버전이 게시 기록과 다릅니다.", 409,
                                    "SERVER_GAME_ARCHIVE_CHANGED")
            size = int(blob.size or 0)
            if size < 1 or size > 16 * 1024 * 1024:
                raise IdentityError("서버형 게임 파일 크기를 확인할 수 없습니다.", 409,
                                    "SERVER_GAME_ARCHIVE_INVALID")
            data = blob.download_as_bytes(if_generation_match=generation, raw_download=True)
        except IdentityError:
            raise
        except Exception as exc:
            raise IdentityError("서버형 게임 원본을 읽지 못했습니다.", 503,
                                "SERVER_GAME_ARCHIVE_UNAVAILABLE") from exc
        from .server_game_package import inspect_server_package
        inspected = inspect_server_package(data)
        if (len(data) != size or inspected.get("valid") is not True
                or inspected.get("package_hash") != package_hash
                or inspected.get("content_hash") != doc.get("content_hash")):
            raise IdentityError("서버형 게임 파일의 해시 또는 안전 검사 결과가 게시 기록과 다릅니다.",
                                409, "SERVER_GAME_ARCHIVE_TAMPERED")
        return data

    def list_my_submissions(self, actor: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._require_teacher(actor)
        rows = []
        for snap in (self.db.collection(SUBMISSION_COLLECTION)
                     .where("owner_id", "==", teacher_id).limit(100).stream()):
            rows.append(self._submission_view(actor, snap.id, snap.to_dict() or {}))
        rows.sort(key=lambda x: x.get("updated_at") or "", reverse=True)
        return {"submissions": rows, "reviewer": self._is_reviewer(actor)}

    def list_pending_submissions(self, actor: Dict[str, Any]) -> Dict[str, Any]:
        self._require_reviewer(actor)
        rows = []
        for snap in (self.db.collection(SUBMISSION_COLLECTION)
                     .where("status", "in", ["pending_review", "pending_build", "built", "pending_approval", "approved", "deployed"])
                     .limit(100).stream()):
            rows.append(self._submission_view(actor, snap.id, snap.to_dict() or {}, reviewer_view=True, detail=True))
        rows.sort(key=lambda x: x.get("created_at") or "", reverse=True)
        return {"submissions": rows, "reviewer": True}

    # --------------------------------------------------------------------------
    # 2. Independent Review
    # --------------------------------------------------------------------------
    def review_submission(self, actor: Dict[str, Any], submission_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Reviewer decision on the static package."""
        self._require_teacher(actor)
        snap, doc = self._load_submission(submission_id)

        # Invariant: Submitter cannot self-review
        actor_id = actor.get("id") or actor.get("uid")
        if doc.get("owner_id") in {actor_id, actor.get("id"), actor.get("uid")}:
            raise IdentityError("본인이 제출한 게임은 직접 검토할 수 없습니다.", 403, "SUBMISSION_SELF_REVIEW_DENIED")

        reviewer_uid = self._require_reviewer(actor)

        if doc.get("status") != "pending_review":
            raise IdentityError("검토 대기(pending_review) 상태의 제출물만 검토할 수 있습니다.", 409, "SUBMISSION_NOT_PENDING_REVIEW")

        decision = str(payload.get("decision") or "").strip().lower()
        now = _now_iso()

        if decision == "approve_for_build":
            new_status = "pending_build"
            review_info = {
                "reviewer_uid": reviewer_uid,
                "reviewed_at": now,
                "decision": "approved_for_build",
                "notes": str(payload.get("notes") or "")[:500],
            }
        elif decision == "reject":
            reason = str(payload.get("reason") or "").strip()
            if not reason:
                raise IdentityError("거절 사유를 입력해 주세요.", 400, "REJECTION_REASON_REQUIRED")
            new_status = "rejected"
            review_info = {
                "reviewer_uid": reviewer_uid,
                "reviewed_at": now,
                "decision": "rejected",
                "reason": reason[:500],
            }
        else:
            raise IdentityError("유효하지 않은 검토 결정입니다 ('approve_for_build' 또는 'reject').", 400, "INVALID_REVIEW_DECISION")

        updates = {
            "status": new_status,
            "review": review_info,
            "updated_at": now,
        }
        snap.reference.update(updates)
        self._record_audit(actor["id"], f"server_game_review_{decision}", snap.id, review_info)
        return self._submission_view(actor, snap.id, {**doc, **updates}, reviewer_view=True, detail=True)

    # --------------------------------------------------------------------------
    # 3. Restricted Build (Builder Sandbox Isolation)
    # --------------------------------------------------------------------------
    def build_submission(self, actor: Dict[str, Any], submission_id: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Trigger restricted, isolated build for an approved-for-build submission.

        Build is treated as untrusted code execution.
        Security check:
        - If THINKGROW_BUILD_ISOLATION_VERIFIED is not '1', the builder cannot verify
          complete credential and network isolation. The build is BLOCKED, and the
          package remains quarantined.
        - Fail-closed: Cloud Build client must be explicitly configured and connected.
        """
        snap, doc = self._load_submission(submission_id)

        actor_id = actor.get("id") or actor.get("uid")
        if doc.get("owner_id") in {actor_id, actor.get("id"), actor.get("uid")}:
            raise IdentityError("본인이 제출한 게임은 직접 빌드할 수 없습니다.", 403, "SUBMISSION_SELF_REVIEW_DENIED")

        reviewer_uid = self._require_reviewer(actor)

        if doc.get("status") != "pending_build":
            raise IdentityError("빌드 대기(pending_build) 상태의 제출물만 빌드할 수 있습니다.", 409, "SUBMISSION_NOT_PENDING_BUILD")

        # Invariant: Builder isolation verification
        build_isolation_verified = os.environ.get(BUILD_ISOLATION_ENV_VAR, "0") in {"1", "true", "True"}
        now = _now_iso()

        if not build_isolation_verified:
            fail_record = {
                "status": "build_failed",
                "quarantine_status": "quarantined_build_blocked",
                "build": {
                    "builder": "isolated-sandbox-builder",
                    "attempted_at": now,
                    "success": False,
                    "error_code": "BUILD_ISOLATION_UNVERIFIED",
                    "message": "신뢰할 수 있는 빌더 격리 환경(네트워크 제한, 키/자격증명 배제, 샌드박스)을 확인할 수 없어 패키지를 격리 상태로 유지하고 빌드를 차단합니다.",
                },
                "updated_at": now,
            }
            snap.reference.update(fail_record)
            self._record_audit(actor["id"], "server_game_build_blocked", snap.id, fail_record["build"])
            raise IdentityError(
                "안전한 빌드 격리 환경을 확인할 수 없어 빌드가 차단되었습니다 (패키지 격리 유지).",
                412, "BUILD_ISOLATION_UNVERIFIED"
            )

        if not self.cloud_client:
            fail_record = {
                "status": "build_failed",
                "quarantine_status": "quarantined_build_blocked",
                "build": {
                    "builder": "isolated-sandbox-builder",
                    "attempted_at": now,
                    "success": False,
                    "error_code": "BUILD_CLIENT_NOT_CONFIGURED",
                    "message": "격리 빌드 인프라(Cloud Build 클라이언트)가 구성되지 않아 빌드를 진행할 수 없습니다 (패키지 격리 유지).",
                },
                "updated_at": now,
            }
            snap.reference.update(fail_record)
            self._record_audit(actor["id"], "server_game_build_blocked", snap.id, fail_record["build"])
            raise IdentityError(
                "격리 빌드 인프라(Cloud Build 클라이언트)가 연결되지 않아 빌드를 진행할 수 없습니다 (패키지 격리 유지).",
                503, "BUILD_CLIENT_NOT_CONFIGURED"
            )

        runtime = doc["manifest"]["runtime"]
        project_id, region = self._cloud_location()
        build_context = None
        build_terminal = False
        try:
            image_tag, build_spec, dockerfile_content, build_context = prepare_build(
                self.bucket, self.build_bucket, doc, project_id, region)
            build_op = self.cloud_client.request("cloudbuild.googleapis.com", f"/v1/projects/{project_id}/locations/{region}/builds", "POST", build_spec)
            snap.reference.update({"build_operation": build_op["name"]})
            res = self.cloud_client.wait("cloudbuild.googleapis.com", build_op["name"])
            build_terminal = True
            build_artifact_digest = verified_image(res, image_tag)
        except Exception as exc:
            snap.reference.update({"status": "build_failed", "updated_at": _now_iso(),
                                   "build": {"success": False, "error_code": getattr(exc, "code", "BUILD_EXECUTION_FAILED")}})
            if isinstance(exc, IdentityError):
                raise
            raise IdentityError("Cloud Build 빌드를 완료하지 못했습니다.", 502, "BUILD_EXECUTION_FAILED") from exc
        finally:
            # Keep the source available if submission/wait timed out: Cloud Build may
            # still be reading it. The dedicated bucket lifecycle removes leftovers.
            if build_terminal:
                cleanup_build_context(build_context)

        build_record = {
            "builder": "isolated-sandbox-builder",
            "built_at": now,
            "engine": runtime["engine"],
            "entrypoint": runtime.get("entrypoint"),
            "dockerfile": dockerfile_content,
            "build_artifact_digest": build_artifact_digest,
            "success": True,
            "isolation_verified": True,
            "operation": build_op["name"],
        }

        updates = {
            "status": "built",
            "build": build_record,
            "updated_at": now,
        }
        snap.reference.update(updates)
        self._record_audit(actor["id"], "server_game_build_success", snap.id, build_record)
        return self._submission_view(actor, snap.id, {**doc, **updates}, reviewer_view=True, detail=True)

    # --------------------------------------------------------------------------
    # 4. Immutable Version Approval
    # --------------------------------------------------------------------------
    def approve_submission(self, actor: Dict[str, Any], submission_id: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Final approval of the built immutable version by an independent reviewer."""
        self._require_teacher(actor)
        snap, doc = self._load_submission(submission_id)

        # Invariant: Submitter cannot self-approve
        actor_id = actor.get("id") or actor.get("uid")
        if doc.get("owner_id") in {actor_id, actor.get("id"), actor.get("uid")}:
            raise IdentityError("본인이 제출한 게임은 직접 승인할 수 없습니다.", 403, "SUBMISSION_SELF_REVIEW_DENIED")

        reviewer_uid = self._require_reviewer(actor)

        if doc.get("status") not in {"built", "pending_approval"}:
            raise IdentityError("빌드가 완료된(built) 제출물만 승인할 수 있습니다.", 409, "SUBMISSION_NOT_BUILT")

        build = doc.get("build")
        if not isinstance(build, dict) or not build.get("build_artifact_digest"):
            raise IdentityError("빌드 아티팩트 정보가 올바르지 않습니다.", 409, "BUILD_ARTIFACT_MISSING")

        now = _now_iso()
        manifest = doc.get("manifest") or {}
        manifest_hash = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode("utf-8")).hexdigest()

        approval_record = {
            "submission_id": snap.id,
            "reviewer_uid": reviewer_uid,
            "approved_at": now,
            "source_module_id": doc.get("source_module_id"),
            "version": doc.get("version"),
            "package_hash": doc.get("package_hash"),
            "content_hash": doc.get("content_hash"),
            "manifest_hash": manifest_hash,
            "build_artifact_digest": build.get("build_artifact_digest"),
            "resources": manifest.get("resources", {}),
            "permissions": manifest.get("permissions", {}),
        }

        updates = {
            "status": "approved",
            "approval": approval_record,
            "updated_at": now,
        }
        snap.reference.update(updates)
        self._record_audit(actor["id"], "server_game_approve", snap.id, approval_record)
        return self._submission_view(actor, snap.id, {**doc, **updates}, reviewer_view=True, detail=True)

    # --------------------------------------------------------------------------
    # 5. Operator Deployment
    # --------------------------------------------------------------------------
    def _cloud_location(self):
        project = os.environ.get("THINKGROW_GCP_PROJECT") or getattr(getattr(self.identity, "settings", None), "project_id", "") or os.environ.get("GCLOUD_PROJECT", "")
        region = os.environ.get("THINKGROW_GCP_REGION", "us-central1")
        if not re.fullmatch(r"[a-z][a-z0-9-]{4,61}[a-z0-9]", project) or not re.fullmatch(r"[a-z]+-[a-z]+[0-9]", region):
            raise IdentityError("명시적인 클라우드 프로젝트·리전 설정이 필요합니다.", 503, "CLOUD_LOCATION_REQUIRED")
        return project, region

    def _deploy_runtime(self, doc, owner_id, progress_ref=None):
        if not self._is_server_games_enabled():
            raise IdentityError("서버형 게임 실행이 비활성화되어 있습니다.", 403, "SERVER_GAMES_DISABLED")
        if not self.cloud_client:
            raise IdentityError("Cloud Run 배포 클라이언트 설정이 필요합니다.", 503, "DEPLOYMENT_CLIENT_NOT_CONFIGURED")
        image = (doc.get("approval") or {}).get("build_artifact_digest")
        if isinstance(image, str) and "REPLACE_" in image:
            raise IdentityError("이미지 자리표시자가 남아 있습니다.", 500, "UNRESOLVED_TEMPLATE_PLACEHOLDERS")
        project, region = self._cloud_location()
        if not isinstance(image, str) or not re.fullmatch(re.escape(region + "-docker.pkg.dev/" + project) + r"/[a-z0-9-]+/[a-z0-9/-]+@sha256:[a-f0-9]{64}", image):
            raise IdentityError("승인한 불변 이미지 주소가 올바르지 않습니다.", 409, "BUILD_ARTIFACT_INVALID")
        receipt, knative = render_server_game_template(project, region, doc["source_module_id"], image,
                                                      doc["manifest"], owner_id=owner_id)
        # Pre-flight check of runtime boundary isolation before deployment (Fail-closed)
        isolation_receipt = verify_server_game_isolation_config(knative, client=self.cloud_client, project_id=project)
        spec = v2_service(knative)
        service_name = knative["metadata"]["name"]
        base = f"/v2/projects/{project}/locations/{region}/services/{service_name}"
        existing = self.cloud_client.optional("run.googleapis.com", base)
        operation = None
        if not existing:
            created = self.cloud_client.request("run.googleapis.com", f"/v2/projects/{project}/locations/{region}/services?serviceId={service_name}", "POST", spec)
            operation = created["name"]
            if progress_ref is not None:
                progress_ref.update({"deployment_operation": operation})
            self.cloud_client.wait("run.googleapis.com", operation, version="v2")
        deployed = self.cloud_client.request("run.googleapis.com", base)
        uri = ready_service(deployed, image, spec["template"]["serviceAccount"])
        actual_template = deployed["template"]
        for field in ("vpcAccess", "executionEnvironment", "timeout", "maxInstanceRequestConcurrency", "scaling"):
            observed = actual_template.get(field)
            if field == "scaling":
                observed = {"minInstanceCount": 0, **(observed or {})}
            if observed != spec["template"][field]:
                raise IdentityError("실행 서비스의 격리·자원 설정이 승인 내용과 다릅니다.", 502, "RUNTIME_CONFIGURATION_MISMATCH")
        if actual_template["containers"][0].get("resources") != spec["template"]["containers"][0]["resources"]:
            raise IdentityError("실행 서비스의 자원 한도가 다릅니다.", 502, "RUNTIME_CONFIGURATION_MISMATCH")
        policy = self.cloud_client.request("run.googleapis.com", base + ":getIamPolicy")
        bindings = [item for item in policy.get("bindings", []) if item.get("role") != "roles/run.invoker"]
        bindings.append({"role": "roles/run.invoker", "members": [f"serviceAccount:think-grow-api-sa@{project}.iam.gserviceaccount.com"]})
        self.cloud_client.request("run.googleapis.com", base + ":setIamPolicy", "POST", {
            "policy": {"version": policy.get("version", 1), "etag": policy.get("etag", ""), "bindings": bindings}})
        verify_cloud_run_invoker_iam({"bindings": bindings}, allowed_invoker_sa=f"think-grow-api-sa@{project}.iam.gserviceaccount.com")
        return {"deployed_at": _now_iso(), "owner_id": owner_id, "service_name": service_name,
                "cloud_run_url": uri, "image_digest": image, "runtime_boundary": "isolated-cloud-run",
                "service_account": spec["template"]["serviceAccount"], "ingress": "all-iam-restricted",
                "vpc_access": spec["template"]["vpcAccess"], "manifest_yaml": receipt,
                "isolation_receipt": isolation_receipt,
                "ready_revision": deployed["latestReadyRevision"], "operation": operation}

    def verify_isolation_preflight(self, actor: Dict[str, Any], submission_id: str) -> Dict[str, Any]:
        """Pre-flight validation of isolation configuration before deployment."""
        self._require_teacher(actor)
        _, doc = self._load_submission(submission_id)
        if doc.get("status") not in {"approved", "deployed"}:
            raise IdentityError("승인(approved) 또는 배포(deployed) 상태의 게임만 격리 설정을 점검할 수 있습니다.", 409, "SUBMISSION_NOT_APPROVED")
        image = (doc.get("approval") or {}).get("build_artifact_digest")
        project, region = self._cloud_location()
        receipt, knative = render_server_game_template(project, region, doc["source_module_id"], image,
                                                      doc["manifest"], owner_id=doc.get("owner_id", "release"))
        return verify_server_game_isolation_config(knative, client=self.cloud_client, project_id=project)

    def deploy_submission(self, actor: Dict[str, Any], submission_id: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Deploy an approved server game to an isolated runtime boundary."""
        self._require_teacher(actor)
        snap, doc = self._load_submission(submission_id)

        # Invariant: Server games feature flag
        if not self._is_server_games_enabled():
            raise IdentityError(
                "서버형 게임 운영 배포 및 실행이 현재 비활성화되어 있습니다 (THINKGROW_SERVER_GAMES_ENABLED=0). 운영 환경 승인이 필요합니다.",
                403, "SERVER_GAMES_DISABLED"
            )

        operator_uid = self._require_reviewer(actor)

        # Fail-closed: Cloud Run client must be explicitly configured and connected
        if not self.cloud_client:
            raise IdentityError(
                "Cloud Run 배포 클라이언트(cloud_client)가 구성되지 않아 운영 배포를 진행할 수 없습니다.",
                503, "DEPLOYMENT_CLIENT_NOT_CONFIGURED"
            )

        if doc.get("status") != "approved":
            raise IdentityError("승인된(approved) 제출물만 배포할 수 있습니다.", 409, "SUBMISSION_NOT_APPROVED")

        approval = doc.get("approval")
        if not isinstance(approval, dict):
            raise IdentityError("승인 기록이 올바르지 않습니다.", 409, "SUBMISSION_APPROVAL_INVALID")

        now = _now_iso()
        deployment_record = self._deploy_runtime(doc, doc["owner_id"], snap.reference)
        deployment_record["deployed_by"] = operator_uid

        updates = {
            "status": "deployed",
            "deployment": deployment_record,
            "updated_at": now,
        }
        if doc.get("visibility") == "public" and doc.get("rights_confirmed") is True:
            from .marketplace import search_blob_from_fields
            description = doc.get("description", "")
            tags = doc.get("tags", [])
            subject = doc.get("subject", "")
            grade_band = doc.get("grade_band", "")
            share = {
                "status": "published",
                "description": description.strip() if isinstance(description, str) else "",
                "tags": [tag.strip() for tag in tags if isinstance(tag, str)],
                "subject": subject.strip() if isinstance(subject, str) else "",
                "grade_band": grade_band.strip() if isinstance(grade_band, str) else "",
                "version": doc.get("version"),
                "package_hash": doc.get("package_hash"),
                "content_hash": doc.get("content_hash"),
                "published_at": now,
                "withdrawn_at": None,
                "terms_version": "teacher-server-game-source-share-v1",
                "search_blob": search_blob_from_fields(
                    doc.get("title", ""), description, subject, grade_band,
                    category=doc.get("category", ""), tags=tags),
            }
            updates["marketplace_share"] = share
            updates["marketplace_shared"] = True
            updates["marketplace_published_at"] = now
            updates["withdrawn_at"] = None
            self._record_audit(doc["owner_id"], "server_game_marketplace_publish", snap.id, {
                "version": doc.get("version"), "package_hash": doc.get("package_hash"),
                "automated": True,
            })
        snap.reference.update(updates)
        self._record_audit(actor["id"], "server_game_deploy", snap.id, deployment_record)
        return self._submission_view(actor, snap.id, {**doc, **updates}, reviewer_view=True, detail=True)

    # --------------------------------------------------------------------------
    # 6. Revocation
    # --------------------------------------------------------------------------
    def revoke_submission(self, actor: Dict[str, Any], submission_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Revoke approval or deployment of a server game."""
        self._require_teacher(actor)
        snap, doc = self._load_submission(submission_id)

        actor_id = actor.get("id") or actor.get("uid")
        if doc.get("owner_id") in {actor_id, actor.get("id"), actor.get("uid")}:
            raise IdentityError("본인이 제출한 게임의 승인을 직접 철회할 수 없습니다.", 403, "SUBMISSION_SELF_REVIEW_DENIED")

        reviewer_uid = self._require_reviewer(actor)

        if doc.get("status") not in {"approved", "deployed"}:
            raise IdentityError("승인되었거나 배포된 제출물만 철회할 수 있습니다.", 409, "SUBMISSION_NOT_REVOCABLE")

        reason = str(payload.get("reason") or "").strip()
        if not reason:
            raise IdentityError("승인 철회 사유를 입력해 주세요.", 400, "REVOCATION_REASON_REQUIRED")

        now = _now_iso()
        revocation_record = {
            "revoked_by": reviewer_uid,
            "revoked_at": now,
            "reason": reason[:500],
        }

        updates = {
            "status": "revoked",
            "revocation": revocation_record,
            "updated_at": now,
        }
        # Persist revocation first so in-flight prepare/authorize calls fail closed.
        snap.reference.update(updates)
        for room in self.db.collection("gameRooms").where("runtime_snapshot.submission_id", "==", snap.id).stream():
            data = room.to_dict() or {}
            if data.get("status") == "running" and data.get("run_id"):
                self.terminate_run({"id": reviewer_uid, "role": "system"},
                                   data["class_id"], data["game_id"], data["run_id"],
                                   reason="game_revoked", _internal=True)
        share = doc.get("marketplace_share") or {}
        if share.get("status") == "published":
            updates["marketplace_share"] = {**share, "status": "withdrawn", "withdrawn_at": now}
            updates["marketplace_shared"] = False
            updates["withdrawn_at"] = now
        snap.reference.update(updates)
        self._record_audit(actor["id"], "server_game_revoke", snap.id, revocation_record)
        return self._submission_view(actor, snap.id, {**doc, **updates}, reviewer_view=True, detail=True)

    # --------------------------------------------------------------------------
    # 7. Per-Teacher Installation, Update & Rollback
    # --------------------------------------------------------------------------
    def install_server_game(self, actor: Dict[str, Any], submission_id: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Teacher installs a deployed server game to their account."""
        teacher_id = self._require_teacher(actor)
        snap, doc = self._load_submission(submission_id)

        if doc.get("status") != "deployed":
            raise IdentityError("운영자에 의해 배포 완료(deployed)된 게임만 설치할 수 있습니다.", 409, "SERVER_GAME_NOT_DEPLOYED")

        # The direct submission-ID install endpoint is available to the owner
        # for private games. Other teachers must reach the same item through a
        # currently published share; knowing or guessing the submission ID is
        # not an access grant.
        is_owner = doc.get("owner_id") == teacher_id
        if not is_owner and not self._marketplace_share_is_current(doc):
            raise IdentityError("비공개 또는 철회된 서버형 게임은 설치할 수 없습니다.",
                                404, "SERVER_GAME_SHARE_NOT_FOUND")
        if not self._approval_deployment_is_current({**doc, "id": snap.id}):
            raise IdentityError("승인·배포 기록을 확인할 수 없어 설치할 수 없습니다.",
                                409, "SERVER_GAME_APPROVAL_INVALID")

        source_module_id = doc.get("source_module_id")
        install_id = _install_id(teacher_id, source_module_id)
        version = doc.get("version")
        manifest = doc.get("manifest") or {}
        now = _now_iso()

        module_ref = self.db.collection(MODULES_COLLECTION).document(install_id)
        current_snap = module_ref.get()
        current_doc = current_snap.to_dict() if current_snap.exists else None

        if current_doc and (current_doc.get("source_owner_id", doc["owner_id"]) != doc["owner_id"]
                            or (current_doc.get("version") == version and current_doc.get("package_hash") != doc["package_hash"])):
            raise IdentityError("동일한 게임·버전의 원본을 다른 패키지로 바꿀 수 없습니다.", 409, "IMMUTABLE_VERSION_CONFLICT")
        deployment = doc.get("deployment") or {}
        if deployment.get("owner_id") != teacher_id:
            deployment = self._deploy_runtime(doc, teacher_id)

        old_version = current_doc.get("version") if current_doc else None
        if current_doc and old_version and old_version != version:
            backup_ref = self.db.collection(BACKUP_COLLECTION).document(f"{install_id}__{old_version}")
            if not backup_ref.get().exists:
                backup_ref.set({**current_doc, "backed_up_at": now})

        install_data = {
            "id": install_id,
            "install_id": install_id,
            "source_module_id": source_module_id,
            "source_owner_id": doc["owner_id"],
            "submission_id": snap.id,
            "owner_id": teacher_id,
            "name": doc.get("title"),
            "version": version,
            "runtime_type": "server",
            "status": "installed",
            "package_hash": doc.get("package_hash"),
            "content_hash": doc.get("content_hash"),
            "image_digest": deployment.get("image_digest"),
            "service_name": deployment.get("service_name"),
            "cloud_run_url": deployment.get("cloud_run_url"),
            "endpoints": manifest.get("endpoints", {}),
            "transports": manifest.get("transports", ["http"]),
            "permissions": manifest.get("permissions", {}),
            "previous_version": old_version,
            "installed_at": now,
            "updated_at": now,
        }

        module_ref.set(install_data)
        self._record_audit(teacher_id, "server_game_install", install_id, {"submission_id": snap.id, "version": version})

        return {
            "success": True,
            "install_id": install_id,
            "source_module_id": source_module_id,
            "version": version,
            "status": "installed",
            "previous_version": old_version,
        }

    def rollback_server_game(self, actor: Dict[str, Any], install_id: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Rollback a server game to its previously backed-up version."""
        teacher_id = self._require_teacher(actor)
        clean_install_id = _safe_id(install_id, "설치 ID")

        module_ref = self.db.collection(MODULES_COLLECTION).document(clean_install_id)
        current_snap = module_ref.get()
        if not current_snap.exists:
            raise IdentityError("설치된 모듈을 찾을 수 없습니다.", 404, "MODULE_NOT_FOUND")

        current_doc = current_snap.to_dict() or {}
        if current_doc.get("owner_id") != teacher_id:
            raise IdentityError("본인 계정에 설치된 모듈만 롤백할 수 있습니다.", 403, "MODULE_OWNER_REQUIRED")

        target_version = (payload or {}).get("target_version") or current_doc.get("previous_version")
        if not target_version:
            raise IdentityError("복원할 이전 버전 정보가 없습니다.", 404, "BACKUP_NOT_FOUND")

        backup_ref = self.db.collection(BACKUP_COLLECTION).document(f"{clean_install_id}__{target_version}")
        backup_snap = backup_ref.get()
        if not backup_snap.exists:
            raise IdentityError(f"버전 {target_version}의 백업을 찾을 수 없습니다.", 404, "BACKUP_NOT_FOUND")

        backup_doc = backup_snap.to_dict() or {}
        _, source = self._load_submission(backup_doc.get("submission_id", ""))
        if source.get("status") != "deployed":
            raise IdentityError("철회되거나 배포되지 않은 게임 버전으로 복원할 수 없습니다.", 409, "GAME_REVOKED")
        now = _now_iso()
        current_backup = self.db.collection(BACKUP_COLLECTION).document(f"{clean_install_id}__{current_doc['version']}")
        if not current_backup.get().exists:
            current_backup.set({**current_doc, "backed_up_at": now})
        restored = {
            **backup_doc,
            "status": "installed",
            "previous_version": current_doc.get("version"),
            "rolled_back_at": now,
            "updated_at": now,
        }
        restored.pop("backed_up_at", None)

        module_ref.set(restored)
        self._record_audit(teacher_id, "server_game_rollback", clean_install_id, {
            "restored_version": target_version, "from_version": current_doc.get("version")
        })

        return {
            "success": True,
            "install_id": clean_install_id,
            "restored_version": target_version,
            "status": "installed",
        }

    # --------------------------------------------------------------------------
    # 8. Scope-Limited, Short-Lived Session Tickets (Gateway Isolation)
    # --------------------------------------------------------------------------
    def _authorize_actor_class(self, actor: Dict[str, Any], class_id: str) -> Dict[str, Any]:
        """Authorize teacher or student for a class, returning the class document data."""
        role = actor.get("role", "student")
        actor_id = actor.get("id") or actor.get("uid")

        if self.identity:
            try:
                if role == "teacher":
                    uid = self._actor_uid(actor)
                    return self.identity.authorize_teacher_class(uid, class_id, action="game")
                elif role == "student":
                    self.identity.authorize_student_class(actor_id, class_id)
                    class_snap = self.db.collection("classes").document(class_id).get()
                    if not class_snap.exists:
                        raise IdentityError("학급을 찾을 수 없습니다.", 404, "CLASS_NOT_FOUND")
                    return class_snap.to_dict() or {}
            except IdentityError:
                raise
            except Exception as exc:
                raise IdentityError(f"학급 권한 확인 실패: {exc}", 403, "CLASS_ACCESS_DENIED") from exc

        # Direct Firestore check fallback
        class_snap = self.db.collection("classes").document(class_id).get()
        if not class_snap.exists:
            raise IdentityError("학급을 찾을 수 없습니다.", 404, "CLASS_ACCESS_DENIED")
        class_doc = class_snap.to_dict() or {}
        if not class_doc.get("active"):
            raise IdentityError("비활성화된 학급입니다.", 403, "CLASS_ACCESS_DENIED")

        if role == "teacher":
            owner_id = class_doc.get("owner_id")
            if owner_id != actor_id:
                grant_snap = self.db.collection("classTeacherGrants").document(f"{class_id}__{actor_id}").get()
                grant = grant_snap.to_dict() if grant_snap.exists else None
                if not grant or grant.get("revoked") is True or "game" not in grant.get("actions", []):
                    raise IdentityError("학급 교사 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        elif role == "student":
            member_snap = self.db.collection("classMemberships").document(f"{class_id}__{actor_id}").get()
            if not member_snap.exists or not (member_snap.to_dict() or {}).get("active"):
                raise IdentityError("해당 학급에 소속된 학생이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
        else:
            raise IdentityError("유효하지 않은 계정 역할입니다.", 403, "CLASS_ACCESS_DENIED")

        return class_doc

    def _verify_game_installed_for_class(self, class_doc: Dict[str, Any], game_id: str) -> Dict[str, Any]:
        """Verify that game_id is an approved, active, installed game module for the class owner."""
        class_owner = class_doc.get("owner_id")
        if not class_owner:
            raise IdentityError("학급 담당 교사 정보를 확인할 수 없습니다.", 403, "CLASS_ACCESS_DENIED")

        candidate_ids = [
            _install_id(class_owner, game_id),
            game_id,
            f"{class_owner}__{game_id}"
        ]
        found_module = None
        for cid in candidate_ids:
            snap = self.db.collection(MODULES_COLLECTION).document(cid).get()
            if snap.exists:
                data = snap.to_dict() or {}
                if data.get("owner_id") == class_owner and data.get("status") == "installed":
                    found_module = data
                    break

        if not found_module:
            for snap in self.db.collection(MODULES_COLLECTION).where("owner_id", "==", class_owner).stream():
                data = snap.to_dict() or {}
                if (data.get("source_module_id") == game_id or data.get("id") == game_id) and data.get("status") == "installed":
                    found_module = data
                    break

        if not found_module:
            raise IdentityError(
                f"해당 학급에 설치되어 활성화된 서버형 게임('{game_id}')을 찾을 수 없습니다.",
                404, "GAME_NOT_INSTALLED"
            )

        return found_module

    def _live_runtime(self, actor, game_id, class_id, room_code=None, run_id=None):
        class_doc = self._authorize_actor_class(actor, class_id)
        self._verify_game_installed_for_class(class_doc, game_id)
        room = self.db.collection("gameRooms").document(game_id + "__" + class_id).get()
        data = room.to_dict() if room.exists else {}
        if (data.get("status") != "running" or (room_code and data.get("room_code") != room_code)
                or (run_id and data.get("run_id") != run_id)):
            raise IdentityError("게임 방이 종료되었거나 참여 코드가 변경되었습니다.", 403, "GAME_ROOM_CLOSED")
        if actor["role"] == "student" and actor["id"] not in data.get("participants", {}):
            raise IdentityError("참여 코드로 게임 방에 먼저 입장해 주세요.", 403, "ROOM_MEMBERSHIP_REQUIRED")
        if data.get("run_id"):
            run_snap = self.db.collection("serverGameRuns").document(data["run_id"]).get()
            if run_snap.exists and (run_snap.to_dict() or {}).get("status") == "stopped":
                raise IdentityError("해당 실행 회차(run)가 종료되었습니다.", 403, "GAME_ROOM_CLOSED")
        runtime = data.get("runtime_snapshot") or {}
        if runtime.get("runtime_type") != "server" or runtime.get("owner_id") != class_doc["owner_id"]:
            raise IdentityError("실행 버전 정보가 없습니다. 교사가 게임 방을 다시 열어 주세요.", 409, "RUNTIME_SNAPSHOT_REQUIRED")
        _, source = self._load_submission(runtime.get("submission_id", ""))
        if source.get("status") != "deployed":
            raise IdentityError("이 게임의 실행 승인이 철회되었습니다.", 403, "GAME_REVOKED")
        if runtime.get("image_digest") != (source.get("approval") or {}).get("build_artifact_digest"):
            raise IdentityError("게임 실행 이미지가 승인 내용과 다릅니다.", 403, "RUNTIME_IMAGE_MISMATCH")
        if actor["role"] not in (runtime.get("permissions") or {}).get("allowed_roles", ["teacher", "student"]):
            raise IdentityError("이 게임 화면을 사용할 권한이 없습니다.", 403, "GAME_ROLE_DENIED")
        if not runtime.get("content_hash") and source.get("content_hash"):
            runtime["content_hash"] = source.get("content_hash")
        if not runtime.get("source_module_id") and source.get("source_module_id"):
            runtime["source_module_id"] = source.get("source_module_id")
        if not runtime.get("install_id"):
            runtime["install_id"] = source.get("install_id") or runtime.get("id") or _install_id(runtime.get("owner_id") or class_doc["owner_id"], game_id)
        if not runtime.get("permissions") and (source.get("manifest", {}).get("permissions") or source.get("permissions")):
            runtime["permissions"] = source.get("manifest", {}).get("permissions") or source.get("permissions")
        return data, runtime

    def prepare_run_worker(self, actor, class_id, game_id, run_id):
        """Reconcile one run-specific service without waiting on a Cloud Run operation."""
        if not self._is_server_games_enabled():
            raise IdentityError("서버형 게임 실행이 비활성화되어 있습니다.", 403, "SERVER_GAMES_DISABLED")
        class_id, game_id, run_id = (_safe_id(v, label) for v, label in (
            (class_id, "학급 ID"), (game_id, "게임 ID"), (run_id, "실행 회차 ID")))
        _, runtime = self._authorize_run_control(actor, class_id, game_id, run_id)
        if not self.cloud_client:
            raise IdentityError("회차 서버 관리 설정이 필요합니다.", 503, "DEPLOYMENT_CLIENT_NOT_CONFIGURED")
        _, source = self._load_submission(runtime["submission_id"])
        project, region = self._cloud_location()
        image = runtime["image_digest"]
        if not re.fullmatch(re.escape(region + "-docker.pkg.dev/" + project) +
                            r"/[a-z0-9-]+/[a-z0-9/-]+@sha256:[a-f0-9]{64}", image):
            raise IdentityError("승인된 회차 이미지가 아닙니다.", 409, "BUILD_ARTIFACT_INVALID")
        scope = {"class_id": class_id, "game_id": game_id, "module_digest": image}
        digest = hashlib.sha256(json.dumps({**scope, "run_id": run_id}, sort_keys=True).encode()).hexdigest()
        name = "tg-run-" + digest[:40]
        base = f"/v2/projects/{project}/locations/{region}/services/{name}"
        _, knative = render_server_game_template(project, region, source["source_module_id"],
                                                image, source["manifest"], owner_id=runtime["owner_id"])
        knative["spec"]["template"]["metadata"]["annotations"]["autoscaling.knative.dev/maxScale"] = "1"
        spec = v2_service(knative)
        spec["labels"]["thinkgrow-run"] = digest[:40]
        environment = spec["template"]["containers"][0]["env"]
        environment[:] = [row for row in environment if row["name"] not in {"THINKGROW_RUN_ID", "THINKGROW_RUNTIME_MODE", "THINKGROW_CLASS_ID"}]
        environment.extend([{"name": "THINKGROW_RUN_ID", "value": run_id},
                            {"name": "THINKGROW_CLASS_ID", "value": class_id},
                            {"name": "THINKGROW_RUNTIME_MODE", "value": "run"}])
        verify_server_game_isolation_config(knative, client=self.cloud_client, project_id=project)
        ref = self.db.collection("serverGameRuns").document(run_id)
        token = secrets.token_hex(16)

        def reserve(tx):
            snap = ref.get(transaction=tx) if tx else ref.get()
            data = snap.to_dict() or {}
            self._assert_run_scope(data, class_id, game_id)
            if data.get("status") == "stopped":
                raise IdentityError("종료된 실행 회차입니다.", 403, "RUN_ALREADY_STOPPED")
            if data.get("module_digest", image) != image:
                raise IdentityError("회차 이미지가 다릅니다.", 409, "RUN_SCOPE_CONFLICT")
            worker = data.get("worker") or {}
            if worker.get("lock_until", 0) > time.time() or worker.get("controller_until", 0) > time.time():
                return False
            updates = {**scope, "run_id": run_id, "status": data.get("status", "active"),
                       "updated_at": _now_iso(),
                        "worker": {**worker, "service_name": name, "project": project, "region": region, "requires_lease": True,
                                  "lock_token": token, "lock_until": time.time() + 180,
                                  "status": "ready" if worker.get("status") == "ready" else "preparing"}}
            if tx:
                tx.set(ref, updates, merge=True)
            else:
                ref.set(updates, merge=True)
            return True

        if not self._run_db_transaction(reserve):
            return {"status": "preparing", "run_id": run_id}

        def finish(status, **fields):
            def commit(tx):
                snap = ref.get(transaction=tx) if tx else ref.get()
                data = snap.to_dict() or {}
                worker = data.get("worker") or {}
                if worker.get("lock_token") != token or data.get("status") == "stopped":
                    return False
                worker = {**worker, **fields, "status": status, "lock_until": 0}
                if tx:
                    tx.update(ref, {"worker": worker})
                else:
                    ref.update({"worker": worker})
                return True
            return self._run_db_transaction(commit)

        try:
            deployed = self.cloud_client.optional("run.googleapis.com", base)
            if not deployed:
                # Deterministic service ID recovers an accepted create whose response was lost.
                self.cloud_client.request("run.googleapis.com",
                    f"/v2/projects/{project}/locations/{region}/services?serviceId={name}", "POST", spec)
                finish("preparing")
                return {"status": "preparing", "run_id": run_id}
            if deployed.get("labels", {}).get("thinkgrow-run") != digest[:40]:
                raise IdentityError("회차 서버 소유 범위가 다릅니다.", 409, "RUN_SCOPE_CONFLICT")
            if deployed.get("reconciling"):
                finish("preparing")
                return {"status": "preparing", "run_id": run_id}
            uri = ready_service(deployed, image, spec["template"]["serviceAccount"])
            actual = deployed["template"]
            for key in ("vpcAccess", "executionEnvironment", "timeout", "maxInstanceRequestConcurrency", "scaling"):
                observed = actual.get(key)
                if key == "scaling":
                    observed = {"minInstanceCount": 0, **(observed or {})}
                if observed != spec["template"][key]:
                    raise IdentityError("회차 서버 격리 설정이 다릅니다.", 502, "RUNTIME_CONFIGURATION_MISMATCH")
            container = actual["containers"][0]
            if (container.get("resources") != spec["template"]["containers"][0]["resources"]
                    or container.get("env") != spec["template"]["containers"][0]["env"]):
                raise IdentityError("회차 서버 실행 설정이 다릅니다.", 502, "RUNTIME_CONFIGURATION_MISMATCH")
            policy = self.cloud_client.request("run.googleapis.com", base + ":getIamPolicy")
            invoker = f"think-grow-api-sa@{project}.iam.gserviceaccount.com"
            bindings = [b for b in policy.get("bindings", []) if b.get("role") != "roles/run.invoker"]
            bindings.append({"role": "roles/run.invoker", "members": ["serviceAccount:" + invoker]})
            self.cloud_client.request("run.googleapis.com", base + ":setIamPolicy", "POST", {
                "policy": {"version": policy.get("version", 1), "etag": policy.get("etag", ""), "bindings": bindings}})
            verified = self.cloud_client.request("run.googleapis.com", base + ":getIamPolicy")
            verify_cloud_run_invoker_iam(verified, allowed_invoker_sa=invoker)
            if not any(b.get("role") == "roles/run.invoker" and b.get("members") == ["serviceAccount:" + invoker]
                       and not b.get("condition") for b in verified.get("bindings", [])):
                raise IdentityError("회차 서버 호출 권한을 확인할 수 없습니다.", 502, "RUNTIME_IAM_NOT_READY")
            # A teacher may have stopped/replaced the room while the cloud request was pending.
            self._authorize_run_control(actor, class_id, game_id, run_id)
            maintenance = self.maintain_run_worker(actor, class_id, game_id, run_id, origin=uri, preparing_token=token)
            if maintenance.get("status") == "busy":
                finish("preparing")
                return {"status": "preparing", "run_id": run_id}
            if not finish("ready", origin=uri, ready_revision=deployed["latestReadyRevision"]):
                raise IdentityError("회차 서버 준비가 취소되었습니다.", 409, "RUN_PREPARATION_CANCELLED")
            return {"status": "ready", "run_id": run_id}
        except Exception:
            finish("failed")
            try:
                self.cleanup_run_worker(run_id)
            except Exception:
                logging.getLogger(__name__).exception("Cancelled worker cleanup deferred for %s", run_id)
            raise

    def maintain_run_worker(self, actor, class_id, game_id, run_id, *, origin=None, preparing_token=None):
        """Serialize bounded controller ticks across API instances."""
        self._authorize_run_control(actor, class_id, game_id, run_id)
        ref = self.db.collection("serverGameRuns").document(run_id)
        token = secrets.token_hex(16)
        def claim(tx):
            data = (ref.get(transaction=tx) if tx else ref.get()).to_dict() or {}
            worker = data.get("worker") or {}
            now = time.time()
            if (worker.get("controller_until", 0) > now or
                    (worker.get("lock_until", 0) > now and worker.get("lock_token") != preparing_token)):
                return False
            worker = {**worker, "controller_token": token, "controller_until": now + 90}
            if tx:
                tx.update(ref, {"worker": worker})
            else:
                ref.update({"worker": worker})
            return True
        if not self._run_db_transaction(claim):
            return {"status": "busy", "run_id": run_id}
        try:
            return self._maintain_run_worker_locked(actor, class_id, game_id, run_id, origin=origin, controller_token=token)
        finally:
            def release(tx):
                data = (ref.get(transaction=tx) if tx else ref.get()).to_dict() or {}
                worker = data.get("worker") or {}
                if worker.get("controller_token") == token:
                    worker = {**worker, "controller_until": 0}
                    if tx:
                        tx.update(ref, {"worker": worker})
                    else:
                        ref.update({"worker": worker})
            self._run_db_transaction(release)

    def _maintain_run_worker_locked(self, actor, class_id, game_id, run_id, *, origin=None, controller_token=None):
        """Each management epoch takes a higher fence, including lease refreshes."""
        _, runtime = self._authorize_run_control(actor, class_id, game_id, run_id)
        ref = self.db.collection("serverGameRuns").document(run_id)
        data = ref.get().to_dict() or {}
        worker = data.get("worker") or {}
        name = _safe_id(worker.get("service_name"), "회차 서버")
        target = origin or worker.get("origin", "")
        lease = self.acquire_run_lease(actor, class_id, game_id, run_id, name, ttl_seconds=180)
        fence = lease["fence"]

        def observe(status, instance=None):
            def update(tx):
                snap = ref.get(transaction=tx) if tx else ref.get()
                live = snap.to_dict() or {}
                room_ref = self.db.collection("gameRooms").document(game_id + "__" + class_id)
                room = (room_ref.get(transaction=tx) if tx else room_ref.get()).to_dict() or {}
                if (live.get("status") != "active" or live.get("lease_owner") != name or live.get("fence") != fence
                        or (live.get("worker") or {}).get("controller_token") != controller_token
                        or live.get("lease_expires_at", 0) <= time.time() or room.get("status") != "running"
                        or room.get("run_id") != run_id):
                    raise IdentityError("회차 서버의 저장 권한이 바뀌었습니다.", 409, "STALE_FENCE_REJECTED")
                observed = {**(live.get("worker") or {}), "status": status, "requires_lease": True,
                            "origin": target, "heartbeat_at": time.time()}
                if instance is not None:
                    observed["instance_id"] = instance
                if tx:
                    tx.update(ref, {"worker": observed})
                else:
                    ref.update({"worker": observed})
            self._run_db_transaction(update)

        _, source = self._load_submission(runtime["submission_id"])
        protocol = (source.get("manifest", {}).get("runtime") or {}).get("state_protocol", "none")
        if protocol == "none":
            observe("ready")
            return {"run_id": run_id, "fence": fence, "state_protocol": "none"}
        if protocol != "thinkgrow.server-state/1":
            raise IdentityError("지원하지 않는 회차 상태 규격입니다.", 409, "STATE_PROTOCOL_UNSUPPORTED")

        def exchange(operation, checkpoint=None):
            payload = {"protocol": protocol, "operation": operation, "run_id": run_id, "fence": fence}
            if checkpoint is not None:
                payload["checkpoint"] = checkpoint
            response = self.runtime_state_client(target, payload)
            instance = response.get("instance_id")
            if (response.get("protocol") != protocol or response.get("run_id") != run_id
                    or response.get("fence") != fence or isinstance(response.get("fence"), bool)
                    or not isinstance(instance, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", instance)):
                raise IdentityError("회차 상태 응답 범위가 다릅니다.", 502, "CHECKPOINT_RESPONSE_INVALID")
            return response

        try:
            snapshot = exchange("snapshot")
            instance = snapshot["instance_id"]
            if worker.get("instance_id") != instance:
                observe("recovering")
                saved = self.load_run_checkpoint(actor, run_id, name, fence)["checkpoint"]
                initial = saved if saved is not None else snapshot.get("checkpoint")
                if not isinstance(initial, dict):
                    raise IdentityError("게임 상태는 객체여야 합니다.", 502, "CHECKPOINT_RESPONSE_INVALID")
                # Even a first run must explicitly restore/activate its initial state.
                # The SDK rejects player traffic until this controller handshake.
                restored = exchange("restore", initial)
                if restored.get("restored") is not True or restored["instance_id"] != instance:
                    raise IdentityError("같은 회차 프로세스에 복원하지 못했습니다.", 502, "CHECKPOINT_RESTORE_FAILED")
                snapshot = exchange("snapshot")
                if snapshot["instance_id"] != instance:
                    raise IdentityError("복원 중 회차 프로세스가 바뀌었습니다.", 502, "CHECKPOINT_RESTORE_FAILED")
            checkpoint = snapshot.get("checkpoint")
            if not isinstance(checkpoint, dict):
                raise IdentityError("게임 상태는 객체여야 합니다.", 502, "CHECKPOINT_RESPONSE_INVALID")
            self.save_run_checkpoint(actor, run_id, name, fence, checkpoint)
            observe("ready", instance)
            return {"run_id": run_id, "fence": fence, "state_protocol": protocol, "instance_id": instance}
        except Exception:
            # Prevent a new instance from admitting players with empty/foreign state.
            observe("recovering")
            raise

    def cleanup_run_worker(self, run_id):
        """Retry deletion of a stopped run; never infer a service path from client input."""
        ref = self.db.collection("serverGameRuns").document(_safe_id(run_id, "실행 회차 ID"))
        data = ref.get().to_dict() or {}
        worker = data.get("worker") or {}
        if data.get("status") != "stopped" or not worker:
            return False
        if not self.cloud_client:
            return False
        project, region = self._cloud_location()
        scope = {key: data[key] for key in ("class_id", "game_id", "module_digest")}
        digest = hashlib.sha256(json.dumps({**scope, "run_id": run_id}, sort_keys=True).encode()).hexdigest()
        name = "tg-run-" + digest[:40]
        if worker.get("service_name") != name or worker.get("project") != project or worker.get("region") != region:
            raise IdentityError("정리할 회차 서버 범위가 다릅니다.", 409, "RUN_SCOPE_CONFLICT")
        if not self.cloud_client:
            return False
        base = f"/v2/projects/{project}/locations/{region}/services/{name}"
        deployed = self.cloud_client.optional("run.googleapis.com", base)
        if deployed:
            if deployed.get("labels", {}).get("thinkgrow-run") != digest[:40]:
                raise IdentityError("정리할 서버 소유 범위가 다릅니다.", 409, "RUN_SCOPE_CONFLICT")
            if not deployed.get("deleteTime"):
                self.cloud_client.request("run.googleapis.com", base, "DELETE")
            return False
        # Keep tombstone identity for a create request accepted after this deletion check.
        return True

    def _run_worker_origin(self, claims):
        snap = self.db.collection("serverGameRuns").document(claims["run_id"]).get()
        data = snap.to_dict() or {}
        worker = data.get("worker") or {}
        if (data.get("status") != "active" or data.get("class_id") != claims["class_id"]
                or data.get("game_id") != claims["game_id"] or data.get("module_digest") != claims["image_digest"]
                or worker.get("status") != "ready"):
            raise IdentityError("교사가 회차 서버 준비를 완료한 뒤 다시 입장해 주세요.", 503, "RUN_WORKER_NOT_READY")
        if worker.get("requires_lease") and (
                data.get("lease_owner") != worker.get("service_name")
                or data.get("lease_expires_at", 0) <= time.time()):
            raise IdentityError("회차 서버 실행 권한을 갱신 중입니다.", 503, "RUN_WORKER_LEASE_EXPIRED")
        return worker.get("origin", "")

    def launch_url(self):
        origin = os.environ.get("THINKGROW_ENGINE_ORIGIN", "").rstrip("/")
        parsed = urlsplit(origin)
        if (parsed.scheme != "https" or not (parsed.hostname or "").endswith(".run.app")
                or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment or parsed.port):
            raise IdentityError("게임 게이트웨이 주소를 설정해 주세요.", 503, "GAME_GATEWAY_NOT_CONFIGURED")
        return origin + "/server-game-launch"

    def issue_game_session_ticket(self, actor: Dict[str, Any], game_id: str, payload: Dict[str, Any],
                                  ttl_seconds: int = DEFAULT_TICKET_TTL_SECONDS, *, primary_cookie=None) -> Dict[str, Any]:
        """Issue an HMAC-signed, scope-limited ticket for accessing the game container."""
        if not self._is_server_games_enabled():
            raise IdentityError("서버형 게임 세션이 비활성화되어 있습니다.", 403, "SERVER_GAMES_DISABLED")

        if not isinstance(actor, dict) or not (actor.get("id") or actor.get("uid")):
            raise IdentityError("인증 세션이 필요합니다.", 401, "AUTH_REQUIRED")

        # Invariant: Secret key fail-closed
        secret = self._get_session_secret()
        if not secret or len(secret) < 16:
            raise IdentityError(
                "운영 세션 서명 비밀키(THINKGROW_GAME_SESSION_SECRET)가 설정되지 않았거나 유효하지 않아 세션 티켓을 발급할 수 없습니다.",
                503, "SESSION_SECRET_NOT_CONFIGURED"
            )

        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        game_id = _safe_id(game_id, "게임 ID")

        login_context = self._login_context(actor, primary_cookie)
        # Verify class membership / teacher ownership
        room, module_data = self._live_runtime(actor, game_id, class_id, payload.get("room_code"))
        if payload.get("run_id") and payload["run_id"] != room["run_id"]:
            raise IdentityError("게임 실행 회차가 바뀌었습니다. 새 입장 경로를 사용해 주세요.", 409, "GAME_ROOM_CLOSED")
        self._run_worker_origin({"run_id": room["run_id"], "game_id": game_id,
                                 "class_id": class_id, "image_digest": module_data["image_digest"]})
        version = module_data["version"]
        if payload.get("version") and payload["version"] != version:
            raise IdentityError("진행 중인 방의 게임 버전이 다릅니다.", 409, "GAME_VERSION_MISMATCH")
        room_code = room["room_code"]

        now = time.time()
        expires_at = now + ttl_seconds
        ticket_id = secrets.token_hex(16)

        claims = {
            **login_context,
            "ticket_id": ticket_id,
            "actor_id": actor["id"],
            "role": actor.get("role", "student"),
            "game_id": game_id,
            "version": version,
            "class_id": class_id,
            "room_code": room_code,
            "run_id": room["run_id"],
            "submission_id": module_data["submission_id"],
            "image_digest": module_data["image_digest"],
            "issued_at": int(now),
            "expires_at": int(expires_at),
        }

        claims_json = json.dumps(claims, sort_keys=True)
        signature = hmac.new(secret.encode("utf-8"), claims_json.encode("utf-8"), hashlib.sha256).hexdigest()
        ticket_token = f"{base64.urlsafe_b64encode(claims_json.encode('utf-8')).decode('utf-8')}.{signature}"

        return {
            "success": True,
            "ticket": ticket_token,
            "launch_url": self.launch_url(),
            "expires_at": datetime.fromtimestamp(expires_at, timezone.utc).isoformat(),
            "scope": {
                "class_id": class_id,
                "game_id": game_id,
                "version": version,
                "role": claims["role"],
            },
        }

    def verify_game_session_ticket(self, ticket_token: str, *, expected_game_id: str, expected_class_id: str) -> Dict[str, Any]:
        """Verify ticket authenticity, expiration, and strict scope matching."""
        if not self._is_server_games_enabled():
            raise IdentityError("서버형 게임 실행이 중지되었습니다.", 403, "SERVER_GAMES_DISABLED")
        secret = self._get_session_secret()
        if not secret or len(secret) < 16:
            raise IdentityError(
                "운영 세션 서명 비밀키(THINKGROW_GAME_SESSION_SECRET)가 설정되지 않았거나 유효하지 않아 세션 티켓을 검증할 수 없습니다.",
                503, "SESSION_SECRET_NOT_CONFIGURED"
            )

        if not ticket_token or "." not in ticket_token:
            raise IdentityError("올바르지 않은 게임 세션 티켓 형식입니다.", 401, "INVALID_SESSION_TICKET")

        parts = ticket_token.split(".", 1)
        try:
            claims_bytes = base64.urlsafe_b64decode(parts[0])
            claims = json.loads(claims_bytes.decode("utf-8"))
        except Exception as exc:
            raise IdentityError("세션 티켓 복호화 실패", 401, "INVALID_SESSION_TICKET") from exc

        # Verify HMAC signature
        expected_sig = hmac.new(secret.encode("utf-8"), claims_bytes, hashlib.sha256).hexdigest()
        actual_sig = parts[1]
        if not hmac.compare_digest(expected_sig, actual_sig):
            alt_sig = hmac.new(secret.encode("utf-8"), json.dumps(claims, sort_keys=True).encode("utf-8"), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(alt_sig, actual_sig):
                raise IdentityError("게임 세션 티켓 서명이 위조되었거나 일치하지 않습니다.", 403, "SESSION_SIGNATURE_INVALID")

        # Expiration check
        now = time.time()
        if now > claims.get("expires_at", 0):
            raise IdentityError("게임 세션 티켓이 만료되었습니다.", 403, "EXPIRED_SESSION")

        # Scope enforcement (cross-class and cross-game access denial)
        if claims.get("game_id") != expected_game_id:
            raise IdentityError(
                f"접근 게임 불일치: {claims.get('game_id')} != {expected_game_id}",
                403, "SCOPE_MISMATCH"
            )
        if claims.get("class_id") != expected_class_id:
            raise IdentityError(
                f"접근 학급 불일치: {claims.get('class_id')} != {expected_class_id}",
                403, "SCOPE_MISMATCH"
            )

        self._verify_login_context(claims)
        actor = {"id": claims["actor_id"], "role": claims["role"]}
        _, runtime = self._live_runtime(actor, claims["game_id"], claims["class_id"], claims["room_code"], claims["run_id"])
        if claims.get("image_digest") != runtime["image_digest"] or claims.get("version") != runtime["version"]:
            raise IdentityError("발급된 게임 실행 버전이 변경되었습니다.", 403, "GAME_VERSION_MISMATCH")
        return claims

    def exchange_gateway_ticket(self, payload):
        ticket = payload.get("ticket", "")
        try:
            data = json.loads(base64.urlsafe_b64decode(ticket.split(".", 1)[0]))
        except Exception as error:
            raise IdentityError("게임 입장 티켓 형식이 잘못되었습니다.", 401, "INVALID_SESSION_TICKET") from error
        claims = self.verify_game_session_ticket(ticket, expected_game_id=data.get("game_id"), expected_class_id=data.get("class_id"))
        session = secrets.token_urlsafe(32)
        _, runtime = self._live_runtime({"id": claims["actor_id"], "role": claims["role"]}, claims["game_id"], claims["class_id"], claims["room_code"], claims["run_id"])
        host_context = self._game_host_context(claims, runtime)
        record = {**claims, "owner_id": self._authorize_actor_class({"id": claims["actor_id"], "role": claims["role"]}, claims["class_id"])["owner_id"],
                  "session_hash": hashlib.sha256(session.encode()).hexdigest(), "expires_at": int(time.time()) + 3600,
                  "host_context": host_context}
        try:
            self.db.collection("serverGameSessions").document(claims["ticket_id"]).create(record)
        except Exception as error:
            raise IdentityError("이미 사용한 게임 입장 티켓입니다. 다시 입장해 주세요.", 403, "GAME_TICKET_USED") from error
        entry = runtime.get("endpoints", {}).get(claims["role"]) or "/"
        cookie_path = f"/api/games/server-sessions/play/{claims['ticket_id']}/"
        return {
            "session_id": claims["ticket_id"],
            "session": session,
            "cookie_name": "tg_server_game_session",
            "cookie_value": f"{claims['ticket_id']}.{session}",
            "cookie_path": cookie_path,
            "entry": entry,
            "ttl": 3600,
            "role": claims.get("role"),
            "class_id": claims.get("class_id"),
            "game_id": claims.get("game_id"),
            "run_id": claims.get("run_id"),
            "host_context": host_context,
        }

    def authorize_gateway(self, payload):
        if not self._is_server_games_enabled():
            raise IdentityError("서버형 게임 실행이 중지되었습니다.", 403, "SERVER_GAMES_DISABLED")
        session_id, token = payload.get("session_id", ""), payload.get("session", "")
        if not re.fullmatch(r"[a-f0-9]{32}", session_id) or not isinstance(token, str) or len(token) > 100:
            raise IdentityError("게임 연결을 확인해 주세요.", 401, "GAME_SESSION_INVALID")
        if "." in token:
            parts = token.split(".", 1)
            if parts[0] == session_id:
                token = parts[1]
        snap = self.db.collection("serverGameSessions").document(session_id).get()
        claims = snap.to_dict() if snap.exists else {}
        if (claims.get("expires_at", 0) <= time.time() or not hmac.compare_digest(
                claims.get("session_hash", ""), hashlib.sha256(token.encode()).hexdigest())):
            raise IdentityError("게임 연결이 만료되었습니다. 다시 입장해 주세요.", 401, "GAME_SESSION_INVALID")
        self._verify_login_context(claims)
        actor = {"id": claims["actor_id"], "role": claims["role"]}
        _, runtime = self._live_runtime(actor, claims["game_id"], claims["class_id"], claims["room_code"], claims["run_id"])
        if runtime["image_digest"] != claims["image_digest"]:
            raise IdentityError("실행 버전이 다릅니다.", 403, "GAME_VERSION_MISMATCH")
        origin = self._run_worker_origin(claims)
        parsed = urlsplit(origin)
        if parsed.scheme != "https" or not (parsed.hostname or "").endswith(".run.app") or parsed.path or parsed.query or parsed.port or parsed.username or parsed.password:
            raise IdentityError("검증된 게임 실행 주소가 없습니다.", 503, "RUNTIME_NOT_READY")
        public_context = {key: claims[key] for key in ("role", "game_id", "class_id", "room_code", "run_id", "version", "actor_id")}
        public_context["source_module_id"] = runtime.get("source_module_id") or claims["game_id"]
        public_context["pseudonymous_actor_id"] = self._pseudonymous_actor_id(claims["actor_id"], claims["run_id"])
        current_host_context = self._game_host_context(claims, runtime)
        if claims.get("host_context") != current_host_context:
            raise IdentityError("게임 세션의 G1 host context가 승인된 설치 버전과 다릅니다.",
                                403, "GAME_HOST_CONTEXT_MISMATCH")
        return {"origin": origin, "id_token": self.runtime_token_provider(origin),
                "context": public_context, "host_context": current_host_context}

    # --------------------------------------------------------------------------
    # 7. Run Lease, Fence & Checkpoints (Scope: (module_digest, class_id, run_id))
    # --------------------------------------------------------------------------
    def acquire_run_lease(self, actor: Dict[str, Any], class_id: str, game_id: str, run_id: str, worker_id: str,
                          *, ttl_seconds: int = 90) -> Dict[str, Any]:
        """Acquire a single active lease and monotonic fence for an execution run (module_digest, class_id, run_id)."""
        if not self._is_server_games_enabled():
            raise IdentityError("서버형 게임 실행이 비활성화되어 있습니다.", 403, "SERVER_GAMES_DISABLED")
        if not worker_id or not isinstance(worker_id, str) or len(worker_id) > 100:
            raise IdentityError("워커 식별자가 올바르지 않습니다.", 400, "INVALID_WORKER_ID")
        ttl_seconds = self._validate_lease_ttl(ttl_seconds)

        class_id = _safe_id(class_id, "학급 ID")
        game_id = _safe_id(game_id, "게임 ID")
        run_id = _safe_id(run_id, "실행 회차 ID")

        room, runtime = self._authorize_run_control(actor, class_id, game_id, run_id)
        module_digest = runtime.get("image_digest", "")
        run_ref = self.db.collection("serverGameRuns").document(run_id)

        def reserve(transaction):
            snap = run_ref.get(transaction=transaction) if transaction else run_ref.get()
            data = snap.to_dict() if snap.exists else {}
            if data.get("status") == "stopped":
                raise IdentityError("이미 종료된 실행 회차입니다.", 403, "RUN_ALREADY_STOPPED")
            if snap.exists and any(data.get(key) != value for key, value in {
                    "class_id": class_id, "game_id": game_id, "module_digest": module_digest}.items()):
                raise IdentityError("실행 회차 ID가 다른 게임·학급·버전에 이미 사용 중입니다.", 409, "RUN_SCOPE_CONFLICT")

            now = time.time()
            current_owner = data.get("lease_owner")
            try:
                expires_at = float(data.get("lease_expires_at", 0) or 0)
                current_fence = data.get("fence", 0)
                if isinstance(current_fence, bool) or not isinstance(current_fence, int) or current_fence < 0:
                    raise ValueError()
            except (TypeError, ValueError):
                raise IdentityError("실행 임대 상태를 확인할 수 없습니다.", 409, "RUN_STATE_INVALID")
            if current_owner and current_owner != worker_id and now < expires_at and data.get("status", "active") == "active":
                raise IdentityError("다른 활성 워커가 실행 임대를 보유하고 있어 중복 실행이 거부되었습니다.", 409, "RUN_LEASE_CONFLICT")

            new_fence = current_fence + 1
            lease_expires = now + ttl_seconds
            record = {
                "run_id": run_id,
                "class_id": class_id,
                "game_id": game_id,
                "module_digest": module_digest,
                "lease_owner": worker_id,
                "fence": new_fence,
                "status": "active",
                "lease_expires_at": lease_expires,
                "heartbeat_at": now,
                "last_checkpoint": data.get("last_checkpoint"),
                "checkpoint_saved_at": data.get("checkpoint_saved_at"),
                "checkpoint_version": data.get("checkpoint_version", 0),
                "updated_at": _now_iso(),
            }
            if not snap.exists:
                record["created_at"] = _now_iso()
            if transaction:
                transaction.set(run_ref, record, merge=True)
            elif snap.exists:
                run_ref.update(record)
            else:
                run_ref.set(record)
            return {
                "run_id": run_id, "fence": new_fence, "lease_owner": worker_id,
                "ttl": ttl_seconds,
                "expires_at": datetime.fromtimestamp(lease_expires, timezone.utc).isoformat(),
                "status": "active",
            }

        result = self._run_db_transaction(reserve)
        self._record_audit(actor["id"], "server_game_lease_acquire", run_id, {
            "worker_id": worker_id, "fence": result["fence"], "ttl": ttl_seconds,
        })
        return result

    def renew_run_lease(self, actor: Dict[str, Any], run_id: str, worker_id: str, fence: int,
                        *, ttl_seconds: int = 90) -> Dict[str, Any]:
        """Renew an active run lease. Rejects stale fence or expired lease."""
        if not self._is_server_games_enabled():
            raise IdentityError("서버형 게임 실행이 비활성화되어 있습니다.", 403, "SERVER_GAMES_DISABLED")
        run_id = _safe_id(run_id, "실행 회차 ID")
        fence = self._validate_fence(fence)
        ttl_seconds = self._validate_lease_ttl(ttl_seconds)
        run_ref = self.db.collection("serverGameRuns").document(run_id)
        snap = run_ref.get()
        if not snap.exists:
            raise IdentityError("실행 회차를 찾을 수 없습니다.", 404, "RUN_NOT_FOUND")
        data = snap.to_dict() or {}
        self._authorize_run_control(actor, data.get("class_id", ""), data.get("game_id", ""), run_id)

        def renew(transaction):
            current = run_ref.get(transaction=transaction) if transaction else run_ref.get()
            current_data = current.to_dict() or {}
            self._assert_run_scope(current_data, data.get("class_id"), data.get("game_id"))
            if current_data.get("status") != "active":
                raise IdentityError("활성 상태가 아닌 회차는 임대를 갱신할 수 없습니다.", 403, "RUN_NOT_ACTIVE")
            if current_data.get("lease_owner") != worker_id or current_data.get("fence") != fence:
                raise IdentityError("만료되었거나 일치하지 않는 실행 펜스(stale fence)입니다.", 409, "STALE_FENCE_REJECTED")
            now = time.time()
            if now >= float(current_data.get("lease_expires_at", 0) or 0):
                raise IdentityError("임대가 만료되어 갱신할 수 없습니다. 다시 획득해 주세요.", 409, "LEASE_EXPIRED")
            lease_expires = now + ttl_seconds
            updates = {"lease_expires_at": lease_expires, "heartbeat_at": now, "updated_at": _now_iso()}
            if transaction:
                transaction.update(run_ref, updates)
            else:
                run_ref.update(updates)
            return {"run_id": run_id, "fence": fence, "renewed": True,
                    "expires_at": datetime.fromtimestamp(lease_expires, timezone.utc).isoformat()}

        return self._run_db_transaction(renew)

    def save_run_checkpoint(self, actor: Dict[str, Any], run_id: str, worker_id: str, fence: int,
                            checkpoint_data: Dict[str, Any]) -> Dict[str, Any]:
        """Persist state checkpoint for the run, gated by single active lease and fence."""
        if not self._is_server_games_enabled():
            raise IdentityError("서버형 게임 실행이 비활성화되어 있습니다.", 403, "SERVER_GAMES_DISABLED")
        run_id = _safe_id(run_id, "실행 회차 ID")
        fence = self._validate_fence(fence)
        if not isinstance(checkpoint_data, dict):
            raise IdentityError("체크포인트 데이터는 객체(dict) 형식이어야 합니다.", 400, "INVALID_CHECKPOINT_DATA")

        try:
            serialized = json.dumps(checkpoint_data, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError):
            raise IdentityError("체크포인트에는 유효한 JSON 값만 저장할 수 있습니다.", 400, "INVALID_CHECKPOINT_DATA") from None
        if len(serialized.encode("utf-8")) > 128 * 1024:
            raise IdentityError("체크포인트 크기가 허용 한도(128KB)를 초과합니다.", 413, "CHECKPOINT_TOO_LARGE")

        run_ref = self.db.collection("serverGameRuns").document(run_id)
        snap = run_ref.get()
        if not snap.exists:
            raise IdentityError("실행 회차를 찾을 수 없습니다.", 404, "RUN_NOT_FOUND")
        data = snap.to_dict() or {}
        self._authorize_run_control(actor, data.get("class_id", ""), data.get("game_id", ""), run_id)

        def save(transaction):
            current = run_ref.get(transaction=transaction) if transaction else run_ref.get()
            current_data = current.to_dict() or {}
            self._assert_run_scope(current_data, data.get("class_id"), data.get("game_id"))
            if current_data.get("status") != "active":
                raise IdentityError("활성 상태가 아닌 회차에는 체크포인트를 저장할 수 없습니다.", 403, "RUN_NOT_ACTIVE")
            if current_data.get("lease_owner") != worker_id or current_data.get("fence") != fence:
                raise IdentityError("만료되었거나 일치하지 않는 실행 펜스로 저장이 거부되었습니다.", 409, "STALE_FENCE_REJECTED")
            now_str = _now_iso()
            if time.time() >= float(current_data.get("lease_expires_at", 0) or 0):
                raise IdentityError("임대가 만료되어 체크포인트를 저장할 수 없습니다.", 403, "LEASE_EXPIRED")
            current_version = current_data.get("checkpoint_version", 0)
            if isinstance(current_version, bool) or not isinstance(current_version, int) or current_version < 0:
                raise IdentityError("체크포인트 버전을 확인할 수 없습니다.", 409, "RUN_STATE_INVALID")
            new_version = current_version + 1
            updates = {"last_checkpoint": checkpoint_data, "checkpoint_saved_at": now_str,
                       "checkpoint_version": new_version, "updated_at": now_str}
            if transaction:
                transaction.update(run_ref, updates)
            else:
                run_ref.update(updates)
            return {"run_id": run_id, "fence": fence,
                    "checkpoint_version": new_version, "saved_at": now_str}

        return self._run_db_transaction(save)

    def load_run_checkpoint(self, actor: Dict[str, Any], run_id: str, worker_id: str, fence: int) -> Dict[str, Any]:
        """Load the latest reliable controller checkpoint for resuming after timeout/reconnection."""
        if not self._is_server_games_enabled():
            raise IdentityError("서버형 게임 실행이 비활성화되어 있습니다.", 403, "SERVER_GAMES_DISABLED")
        run_id = _safe_id(run_id, "실행 회차 ID")
        fence = self._validate_fence(fence)
        run_ref = self.db.collection("serverGameRuns").document(run_id)
        snap = run_ref.get()
        if not snap.exists:
            raise IdentityError("실행 회차를 찾을 수 없습니다.", 404, "RUN_NOT_FOUND")
        data = snap.to_dict() or {}
        self._authorize_run_control(actor, data.get("class_id", ""), data.get("game_id", ""), run_id)
        if data.get("status") != "active" or time.time() >= float(data.get("lease_expires_at", 0) or 0):
            raise IdentityError("활성이고 임대 시간이 남은 회차만 체크포인트를 읽을 수 있습니다.", 403, "RUN_NOT_ACTIVE")
        if data.get("lease_owner") != worker_id or data.get("fence") != fence:
            raise IdentityError("일치하지 않는 실행 펜스(stale fence)로 읽기가 거부되었습니다.", 409, "STALE_FENCE_REJECTED")

        return {
            "run_id": run_id,
            "fence": fence,
            "checkpoint": data.get("last_checkpoint"),
            "checkpoint_version": data.get("checkpoint_version", 0),
            "saved_at": data.get("checkpoint_saved_at"),
        }

    def terminate_run(self, actor: Dict[str, Any], class_id: str, game_id: str, run_id: str,
                      *, reason: str = "teacher_stop", _internal: bool = False) -> Dict[str, Any]:
        """Stop an execution run, invalidate active lease and terminate active sessions."""
        class_id = _safe_id(class_id, "학급 ID")
        game_id = _safe_id(game_id, "게임 ID")
        run_id = _safe_id(run_id, "실행 회차 ID")
        if not _internal:
            self._authorize_run_control(actor, class_id, game_id, run_id)
        elif not isinstance(actor, dict) or actor.get("role") != "system":
            raise IdentityError("내부 회차 종료 요청만 허용됩니다.", 403, "INTERNAL_CONTROL_REQUIRED")

        now_str = _now_iso()
        run_ref = self.db.collection("serverGameRuns").document(run_id)
        def stop(transaction):
            snap = run_ref.get(transaction=transaction) if transaction else run_ref.get()
            data = snap.to_dict() if snap.exists else {}
            self._assert_run_scope(data, class_id, game_id)
            updates = {"run_id": run_id, "class_id": class_id, "game_id": game_id,
                       "status": "stopped", "terminated_at": now_str,
                       "termination_reason": str(reason)[:100], "lease_owner": None,
                       "lease_expires_at": 0, "updated_at": now_str}
            if not snap.exists:
                updates["created_at"] = now_str
            if transaction:
                transaction.set(run_ref, updates, merge=True)
            elif snap.exists:
                run_ref.update(updates)
            else:
                run_ref.set(updates)

        self._run_db_transaction(stop)

        room_ref = self.db.collection("gameRooms").document(game_id + "__" + class_id)
        room_snap = room_ref.get()
        if room_snap.exists:
            room_data = room_snap.to_dict() or {}
            if room_data.get("run_id") == run_id:
                room_ref.update({"status": "closed", "closed_at": now_str})

        self._record_audit(actor.get("id", "system"), "server_game_run_terminate", run_id, {
            "reason": reason, "class_id": class_id, "game_id": game_id,
        })
        # Best-effort same-instance socket closure (up to 2 seconds); persisted session invalidation is authoritative.
        closed_sockets = notify_gateway_terminate_run(run_id, reason=reason)
        try:
            self.cleanup_run_worker(run_id)
        except Exception:
            logging.getLogger(__name__).exception("Run worker cleanup deferred for %s", run_id)
        return {
            "run_id": run_id,
            "status": "stopped",
            "terminated_at": now_str,
            "reason": reason,
            "sockets_closed": closed_sockets,
        }

    def check_run_idle(self, class_id: str, game_id: str, run_id: str,
                       *, idle_timeout_seconds: int = 600) -> bool:
        """Check an idle room and terminate it. A scheduler/caller must invoke this method."""
        room_ref = self.db.collection("gameRooms").document(game_id + "__" + class_id)
        room_snap = room_ref.get()
        if not room_snap.exists:
            return False
        room_data = room_snap.to_dict() or {}
        if room_data.get("run_id") != run_id or room_data.get("status") != "running":
            return False

        participants = room_data.get("participants", {})
        if not participants:
            last_activity = (room_data.get("last_participant_left_at")
                             or room_data.get("created_at")
                             or room_data.get("opened_at"))
            if last_activity is None:
                return False
            if isinstance(last_activity, str):
                try:
                    last_ts = datetime.fromisoformat(last_activity.replace("Z", "+00:00")).timestamp()
                except Exception:
                    return False
            else:
                try:
                    last_ts = float(last_activity)
                except (TypeError, ValueError):
                    return False
            if time.time() - last_ts >= idle_timeout_seconds:
                self.terminate_run({"id": "system", "role": "system"}, class_id, game_id, run_id,
                                   reason="idle_timeout", _internal=True)
                return True
        return False

    def sweep_idle_runs(self, *, idle_timeout_seconds: int = 600, max_runs: int = 500) -> Dict[str, Any]:
        """Stop idle server-game rooms from a bounded, authenticated scheduler tick."""
        if not self._is_server_games_enabled():
            return {"status": "disabled", "checked": 0, "terminated": 0, "errors": 0}
        if isinstance(idle_timeout_seconds, bool) or not isinstance(idle_timeout_seconds, int) or not 60 <= idle_timeout_seconds <= 86400:
            raise IdentityError("유휴 종료 시간은 60초에서 24시간 사이여야 합니다.", 400, "INVALID_IDLE_TIMEOUT")
        if isinstance(max_runs, bool) or not isinstance(max_runs, int) or not 1 <= max_runs <= 2000:
            raise IdentityError("회차 점검 상한은 1~2000이어야 합니다.", 400, "INVALID_SWEEP_LIMIT")
        # Reconcile orphaned/revoked runs even when a stop request or API process was interrupted.
        active_runs = list(self.db.collection("serverGameRuns").where("status", "==", "active")
                           .order_by("updated_at").limit(max_runs).stream())
        maintenance_deadline = time.monotonic() + 20
        maintained = maintenance_errors = 0
        for active in active_runs:
            if time.monotonic() >= maintenance_deadline:
                break
            data = active.to_dict() or {}
            try:
                room = self.db.collection("gameRooms").document(
                    str(data.get("game_id", "")) + "__" + str(data.get("class_id", ""))).get().to_dict() or {}
                runtime = room.get("runtime_snapshot") or {}
                source_id = runtime.get("submission_id")
                source = (self.db.collection(SUBMISSION_COLLECTION).document(source_id).get().to_dict()
                          if source_id else {}) or {}
                if (room.get("status") != "running" or room.get("run_id") != active.id
                        or source.get("status") != "deployed"):
                    self.terminate_run({"id": "system", "role": "system"}, data["class_id"], data["game_id"],
                                       active.id, reason="orphaned_or_revoked", _internal=True)
                elif ((data.get("worker") or {}).get("requires_lease")
                        and (data.get("worker") or {}).get("status") in {"ready", "recovering"}
                        and (data.get("worker") or {}).get("origin")):
                    class_doc = self.db.collection("classes").document(data["class_id"]).get().to_dict() or {}
                    maintenance = self.maintain_run_worker({"id": class_doc.get("owner_id"), "role": "teacher"},
                                                          data["class_id"], data["game_id"], active.id)
                    if maintenance.get("status") != "busy":
                        maintained += 1
            except Exception:
                maintenance_errors += 1
                logging.getLogger(__name__).exception("Active worker reconciliation failed for %s", active.id)
            finally:
                active.reference.update({"updated_at": _now_iso()})
        # Stopped tombstones remain retryable when a Cloud API response or process was lost.
        stopped_runs = list(self.db.collection("serverGameRuns").where("status", "==", "stopped")
                            .order_by("updated_at").limit(max_runs).stream())
        for stopped in stopped_runs:
            try:
                self.cleanup_run_worker(stopped.id)
            except Exception:
                logging.getLogger(__name__).exception("Stopped worker cleanup deferred for %s", stopped.id)
            finally:
                # Rotate the bounded batch, including failures, so old tombstones cannot starve later runs.
                stopped.reference.update({"updated_at": _now_iso()})
        snapshots = list(self.db.collection("gameRooms").where("status", "==", "running")
                         .where("runtime_snapshot.runtime_type", "==", "server")
                         .limit(max_runs + 1).stream())
        truncated = len(snapshots) > max_runs
        rooms_scanned = checked = terminated = errors = 0
        for snap in snapshots[:max_runs]:
            rooms_scanned += 1
            data = snap.to_dict() or {}
            runtime = data.get("runtime_snapshot") or {}
            if not isinstance(runtime, dict) or runtime.get("runtime_type") != "server":
                continue
            class_id = data.get("class_id")
            game_id = data.get("game_id")
            run_id = data.get("run_id")
            if not all(isinstance(value, str) and value for value in (class_id, game_id, run_id)):
                errors += 1
                continue
            checked += 1
            try:
                if self.check_run_idle(class_id, game_id, run_id, idle_timeout_seconds=idle_timeout_seconds):
                    terminated += 1
            except Exception:
                errors += 1
                logging.getLogger(__name__).exception("Idle server-game sweep failed for run %s", run_id)
        return {"status": "completed", "rooms_scanned": rooms_scanned, "checked": checked,
                 "terminated": terminated, "errors": errors, "truncated": truncated,
                "maintained": maintained, "maintenance_errors": maintenance_errors}

    # --------------------------------------------------------------------------
    # 8. Learning Activity Records & Event Verification (G1-compatible subset)
    # --------------------------------------------------------------------------
    ALLOWED_EVENT_TYPES = ALLOWED_SERVER_GAME_EVENTS

    def record_game_event(self, session_id: str, session_token: str,
                          event_envelope: Dict[str, Any]) -> Dict[str, Any]:
        """Store a bounded, session-bound game event as untrusted learning activity."""
        if (not isinstance(session_id, str) or not re.fullmatch(r"[a-f0-9]{32}", session_id)
                or not isinstance(session_token, str)):
            raise IdentityError("게임 연결을 확인해 주세요.", 401, "GAME_SESSION_INVALID")
        authorized = self.authorize_gateway({"session_id": session_id, "session": session_token})
        session_snap = self.db.collection("serverGameSessions").document(session_id).get()
        claims = session_snap.to_dict() if session_snap.exists else {}
        actor_id = claims.get("actor_id", "")
        role = claims.get("role", "")
        class_id = claims.get("class_id", "")
        game_id = claims.get("game_id", "")
        run_id = claims.get("run_id", "")
        host = authorized.get("host_context") or {}
        if role not in {"teacher", "student"} or not all(isinstance(value, str) and value for value in
                                                           (actor_id, class_id, game_id, run_id)):
            raise IdentityError("게임 세션의 활동 범위를 확인할 수 없습니다.", 401, "GAME_SESSION_INVALID")
        if claims.get("host_context") != host:
            raise IdentityError("게임 세션 host context가 일치하지 않습니다.", 403, "GAME_HOST_CONTEXT_MISMATCH")

        expected_keys = {
            "type", "event_id", "sequence", "publisher_id", "game_id", "game_release",
            "content_sha256", "install_id", "run_id", "credential_epoch", "source", "scope",
            "event_type", "payload", "client_claimed_at",
        }
        if not isinstance(event_envelope, dict) or set(event_envelope) != expected_keys:
            raise IdentityError("G1 이벤트 봉투 형식이 올바르지 않습니다.", 400, "INVALID_EVENT_ENVELOPE")
        if event_envelope.get("type") != "THINKGROW_GAME_EVENT":
            raise IdentityError("G1 이벤트 종류를 확인할 수 없습니다.", 400, "INVALID_EVENT_ENVELOPE")

        event_id = event_envelope.get("event_id")
        if not isinstance(event_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", event_id):
            raise IdentityError("이벤트 식별자(event_id)가 올바르지 않습니다.", 400, "INVALID_EVENT_ID")
        client_sequence = event_envelope.get("sequence")
        if isinstance(client_sequence, bool) or not isinstance(client_sequence, int) or not 1 <= client_sequence <= 2**53 - 1:
            raise IdentityError("이벤트 시퀀스 번호가 올바르지 않습니다.", 400, "INVALID_SEQUENCE")

        event_type = event_envelope.get("event_type")
        capabilities = host.get("capabilities") if isinstance(host, dict) else None
        allowed_events = capabilities.get("events", []) if isinstance(capabilities, dict) else []
        if not isinstance(event_type, str) or event_type not in self.ALLOWED_EVENT_TYPES or event_type not in allowed_events:
            raise IdentityError("승인된 게임 capability에 없는 이벤트입니다.", 403, "EVENT_CAPABILITY_DENIED")

        expected_scope = host.get("scope") if isinstance(host, dict) else None
        if not isinstance(expected_scope, dict):
            raise IdentityError("승인된 게임 host context가 없습니다.", 409, "GAME_HOST_CONTEXT_INVALID")
        identity_fields = {
            "publisher_id": host.get("publisher_id"),
            "game_id": host.get("game_id"),
            "game_release": host.get("game_release"),
            "content_sha256": host.get("content_sha256"),
            "install_id": host.get("install_id"),
            "run_id": run_id,
            "credential_epoch": host.get("credential_epoch"),
            "source": host.get("source"),
            "scope": expected_scope,
        }
        for field, expected in identity_fields.items():
            if event_envelope.get(field) != expected:
                raise IdentityError(f"G1 host identity field '{field}'이 세션과 일치하지 않습니다.",
                                    403, "EVENT_IDENTITY_MISMATCH")
        if not host.get("install_id"):
            raise IdentityError("승인된 게임 설치 ID가 없습니다.", 409, "GAME_HOST_CONTEXT_INVALID")

        payload = event_envelope.get("payload")
        if not isinstance(payload, dict) or any(not isinstance(key, str) for key in payload):
            raise IdentityError("이벤트 페이로드는 JSON 객체여야 합니다.", 400, "INVALID_EVENT_PAYLOAD")
        serialized_payload = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        if len(serialized_payload.encode("utf-8")) > 64 * 1024:
            raise IdentityError("이벤트 페이로드 크기가 허용 한도(64KB)를 초과합니다.", 413, "EVENT_PAYLOAD_TOO_LARGE")
        reserved = {"actor_id", "role", "class_id", "game_id", "run_id", "publisher_id", "game_release",
                    "content_sha256", "install_id", "credential_epoch", "scope", "actor"}
        for key in payload:
            if key.startswith("__thinkgrow") or key in reserved:
                raise IdentityError(f"예약된 키('{key}')는 페이로드에 포함할 수 없습니다.", 400, "RESERVED_KEY_OVERRIDE")
        claimed_at = event_envelope.get("client_claimed_at")
        if not isinstance(claimed_at, str) or not claimed_at or len(claimed_at) > 64:
            raise IdentityError("client_claimed_at 형식이 올바르지 않습니다.", 400, "INVALID_EVENT_TIME")

        event_hash = hashlib.sha256(json.dumps(event_envelope, ensure_ascii=False, sort_keys=True,
                                                separators=(",", ":")).encode("utf-8")).hexdigest()
        identity_key = f"{run_id}\0{actor_id}"
        record_id = hashlib.sha256(f"{identity_key}\0{event_id}".encode("utf-8")).hexdigest()
        sequence_id = hashlib.sha256(run_id.encode("utf-8")).hexdigest()
        rate_id = "rate_" + hashlib.sha256(identity_key.encode("utf-8")).hexdigest()
        records = self.db.collection("gameActivityRecords")
        runs = self.db.collection("serverGameRuns")
        sequences = self.db.collection("gameEventSequences")
        limits = self.db.collection("gameEventRateLimits")
        record_ref = records.document(record_id)
        run_ref = runs.document(run_id)
        sequence_ref = sequences.document(sequence_id)
        rate_ref = limits.document(rate_id)
        now = time.time()
        now_iso = _now_iso()

        def commit(transaction):
            def get(ref):
                return ref.get(transaction=transaction) if transaction else ref.get()

            record_snap = get(record_ref)
            run_snap = get(run_ref)
            sequence_snap = get(sequence_ref)
            rate_snap = get(rate_ref)
            if record_snap.exists:
                existing = record_snap.to_dict() or {}
                if existing.get("event_hash") != event_hash:
                    raise IdentityError("같은 event_id가 서로 다른 이벤트 내용에 사용되었습니다.", 409, "EVENT_ID_CONFLICT")
                return {"status": "deduplicated", "event_id": event_id,
                        "sequence": existing.get("sequence"), "run_sequence": existing.get("run_sequence")}

            run_data = run_snap.to_dict() if run_snap.exists else {}
            module_digest = claims.get("image_digest", "")
            if run_snap.exists and any(run_data.get(key) != expected for key, expected in {
                    "class_id": class_id, "game_id": game_id, "module_digest": module_digest}.items()):
                raise IdentityError("실행 회차가 다른 학급·게임·버전에 이미 사용되었습니다.", 409, "RUN_SCOPE_CONFLICT")
            if run_data.get("status") == "stopped":
                raise IdentityError("종료된 실행 회차에는 이벤트를 저장할 수 없습니다.", 403, "RUN_ALREADY_STOPPED")

            rate_data = rate_snap.to_dict() if rate_snap.exists else {}
            try:
                window_start = float(rate_data.get("window_start", 0) or 0)
                event_count = rate_data.get("count", 0)
                if isinstance(event_count, bool) or not isinstance(event_count, int) or event_count < 0:
                    raise ValueError()
            except (TypeError, ValueError):
                raise IdentityError("이벤트 속도 제한 상태를 확인할 수 없습니다.", 409, "RATE_LIMIT_STATE_INVALID")
            if 0 <= now - window_start < 1.0:
                if event_count >= 20:
                    raise IdentityError("이벤트 전송 빈도가 너무 높습니다 (최대 20건/초).", 429, "RATE_LIMIT_EXCEEDED")
                rate_record = {"window_start": window_start, "count": event_count + 1}
            else:
                rate_record = {"window_start": now, "count": 1}

            seq_data = sequence_snap.to_dict() if sequence_snap.exists else {}
            last_sequence = seq_data.get("last_sequence", 0)
            if isinstance(last_sequence, bool) or not isinstance(last_sequence, int) or last_sequence < 0:
                raise IdentityError("이벤트 시퀀스 상태를 확인할 수 없습니다.", 409, "EVENT_SEQUENCE_STATE_INVALID")
            run_sequence = last_sequence + 1
            record = {
                "id": record_id,
                "event_id": event_id,
                "event_hash": event_hash,
                "event_type": event_type,
                "sequence": run_sequence,
                "run_sequence": run_sequence,
                "client_sequence": client_sequence,
                "payload": payload,
                "actor_id": actor_id,
                "role": role,
                "class_id": class_id,
                "game_id": game_id,
                "module_game_id": host.get("game_id"),
                "run_id": run_id,
                "publisher_id": host.get("publisher_id"),
                "game_release": host.get("game_release"),
                "content_sha256": host.get("content_sha256"),
                "install_id": host.get("install_id"),
                "source": host.get("source"),
                "scope": expected_scope,
                "client_claimed_at": claimed_at,
                "created_at": now_iso,
                "record_type": "learning_activity",
                "is_official_grade": False,
            }
            run_record = {
                "run_id": run_id, "class_id": class_id, "game_id": game_id,
                "module_digest": module_digest, "status": run_data.get("status", "active"),
                "last_event_at": now_iso, "last_event_sequence": run_sequence, "updated_at": now_iso,
            }
            if not run_snap.exists:
                run_record["created_at"] = now_iso
            writes = [
                ("set", rate_ref, rate_record),
                ("set", sequence_ref, {"last_sequence": run_sequence, "updated_at": now_iso}),
                ("set", record_ref, record),
            ]
            if run_snap.exists:
                writes.append(("update", run_ref, run_record))
            else:
                writes.append(("set", run_ref, run_record))
            for method, ref, value in writes:
                if transaction:
                    getattr(transaction, method)(ref, value)
                elif method == "update" and ref.get().exists:
                    ref.update(value)
                else:
                    ref.set(value)
            return {"status": "recorded", "event_id": event_id,
                    "sequence": run_sequence, "run_sequence": run_sequence}

        return self._run_db_transaction(commit)

    def list_run_activity(self, actor: Dict[str, Any], class_id: str, game_id: str,
                          run_id: str, *, limit: int = 100, after_sequence: int = 0) -> Dict[str, Any]:
        """Return recent activity for a teacher authorized for the run's class."""
        self._require_teacher(actor)
        class_id = _safe_id(class_id, "학급 ID")
        game_id = _safe_id(game_id, "게임 ID")
        run_id = _safe_id(run_id, "실행 회차 ID")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise IdentityError("조회 건수는 1~200 사이여야 합니다.", 400, "INVALID_ACTIVITY_LIMIT")
        if isinstance(after_sequence, bool) or not isinstance(after_sequence, int) or after_sequence < 0:
            raise IdentityError("활동 커서가 올바르지 않습니다.", 400, "INVALID_ACTIVITY_CURSOR")
        self._authorize_actor_class(actor, class_id)
        run_snap = self.db.collection("serverGameRuns").document(run_id).get()
        if run_snap.exists:
            run_data = run_snap.to_dict() or {}
            if run_data.get("class_id") != class_id or run_data.get("game_id") != game_id:
                raise IdentityError("실행 회차가 요청한 학급·게임에 속하지 않습니다.", 403, "RUN_SCOPE_CONFLICT")
        else:
            room_snap = self.db.collection("gameRooms").document(f"{game_id}__{class_id}").get()
            room_data = room_snap.to_dict() if room_snap.exists else {}
            if room_data.get("status") != "running" or room_data.get("run_id") != run_id:
                raise IdentityError("실행 회차를 찾을 수 없습니다.", 404, "RUN_NOT_FOUND")
            run_data = {"status": "active"}

        query = self.db.collection("gameActivityRecords").where("run_id", "==", run_id)
        if after_sequence:
            query = (query.where("run_sequence", ">", after_sequence)
                     .order_by("run_sequence").limit(limit))
        else:
            query = query.order_by("run_sequence", direction="DESCENDING").limit(limit)
        events = []
        for snap in query.stream():
            item = snap.to_dict() or {}
            if item.get("class_id") == class_id and item.get("game_id") == game_id:
                item.pop("event_hash", None)
                item.pop("id", None)
                events.append(item)
        events.sort(key=lambda item: int(item.get("run_sequence", 0) or 0))
        if after_sequence:
            events = [item for item in events if int(item.get("run_sequence", 0) or 0) > after_sequence]
        else:
            events = events[-limit:]
        next_sequence = max((int(item.get("run_sequence", 0) or 0) for item in events), default=after_sequence)
        names = self._activity_student_names(class_id)
        public_events = []
        for item in events:
            actor_id = item.pop("actor_id", None)
            item["actor_name"] = names.get(actor_id, "학생") if item.get("role") == "student" else "교사"
            item.pop("payload", None)
            public_events.append(item)
        return {"run_id": run_id, "class_id": class_id, "game_id": game_id,
                "status": run_data.get("status", "active"), "events": public_events,
                "next_sequence": next_sequence}

    def _activity_student_names(self, class_id: str) -> Dict[str, str]:
        """Resolve active roster names for teacher activity views, cached briefly per class."""
        now = time.monotonic()
        cached = self._activity_roster_cache.get(class_id)
        if cached and now - cached[0] < 60:
            return cached[1]
        names = {}
        members = self.db.collection("classMemberships").where("class_id", "==", class_id).stream()
        for member in members:
            data = member.to_dict() or {}
            student_id = data.get("student_id")
            if data.get("active") is not True or not isinstance(student_id, str) or not student_id:
                continue
            profile = self.db.collection("students").document(student_id).get()
            profile_data = profile.to_dict() if profile.exists else None
            names[student_id] = (profile_data or {}).get("name") or "학생"
        self._activity_roster_cache[class_id] = (now, names)
        return names
