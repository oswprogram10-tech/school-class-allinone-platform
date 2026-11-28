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
from collections import deque
from datetime import datetime, timezone
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple
import unicodedata
import uuid
from urllib.parse import urlsplit

from .identity import IdentityError, grant_is_active
from .marketplace_covers import drop_quietly
from .marketplace_payments import require_marketplace_access
from .server_game_package import (asset_pack_reasons, inspect_server_package, is_asset_pack_id, is_asset_pack_version,
                                  load_asset_pack_config, normalize_asset_packs, normalize_content_sharing,
                                  normalize_identity, normalize_ui, parse_asset_pack_config)
from .server_game_build import cleanup_build_context, prepare_build, verified_image
from .server_game_cloud import ready_service, runtime_identity_token, v2_service

SERVER_GAME_TERMS_VERSION = "teacher-server-game-submission-v1"
SUBMISSION_COLLECTION = "serverGameSubmissions"
MODULES_COLLECTION = "gameModules"
BACKUP_COLLECTION = "gameModuleBackups"
AUDIT_COLLECTION = "auditLogs"
# GAME-V4b: Cloud Run services that no install points at any more wait here before they are deleted.
CLEANUP_COLLECTION = "serverGameServiceCleanup"
CLEANUP_MIN_AGE_SECONDS = 600            # a room fixes its service address when it opens: give it time
CLEANUP_IN_USE_DROP_SECONDS = 86400      # still pointed at after a day: it is in use again, forget the entry
CLEANUP_MAX_ATTEMPTS = 5
CLEANUP_CLAIM_SECONDS = 300              # a claim younger than this means a delete may be on its way
CLEANUP_REASONS = {"updated", "uninstalled", "revoked", "rolled_back"}
CLEANUP_SERVICE_PREFIX = "tg-game-"
CLEANUP_SERVICE_NAME = re.compile(r"[a-z][a-z0-9-]{0,62}")
RUNTIME_LABEL_KEY = "thinkgrow-runtime"   # put on every service by v2_service()
RUNTIME_LABEL_VALUE = "isolated-server-game"
RUNTIME_ACCOUNT_NAME = "tg-game-runtime"  # service account of the game runtime (render_server_game_template)

REVIEWER_ENV_VAR = "THINKGROW_GAME_PACKAGE_REVIEWER_UIDS"
ENABLED_ENV_VAR = "THINKGROW_SERVER_GAMES_ENABLED"
BUILD_ISOLATION_ENV_VAR = "THINKGROW_BUILD_ISOLATION_VERIFIED"
SESSION_SECRET_ENV_VAR = "THINKGROW_GAME_SESSION_SECRET"
RUNTIME_NETWORK_ISOLATION_ENV_VAR = "THINKGROW_SERVER_GAME_NETWORK_ISOLATION_VERIFIED"
RUNTIME_NETWORK_ENV_VAR = "THINKGROW_UNTRUSTED_VPC_NETWORK"
RUNTIME_SUBNET_ENV_VAR = "THINKGROW_UNTRUSTED_VPC_SUBNET"
RUNTIME_NETWORK_TAG = "thinkgrow-untrusted-game"

DEFAULT_TICKET_TTL_SECONDS = 300  # 5 minutes
# The name a game server receives (x-thinkgrow-context display_name) is cut to this length.
DISPLAY_NAME_MAX_LENGTH = 40
TEACHER_ALIAS = "선생님"
# GAME-S2: requests a game screen may make to teacher content sharing through the gateway.
LIBRARY_OPS = ("list", "get", "publish", "withdraw", "mine", "report")
LIBRARY_PUBLISH_KEYS = ("kind", "title", "description", "subject", "grade_band", "tags", "data",
                        "rights_confirmed", "privacy_reviewed")
LIBRARY_REQUESTS_PER_MINUTE = 60
LIBRARY_RATE_MAX_SESSIONS = 5000

_LOGGER = logging.getLogger(__name__)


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


def _server_games_enabled() -> bool:
    return os.environ.get(ENABLED_ENV_VAR, "0") in {"1", "true", "True"}


def _parse_iso(value: Any) -> Optional[datetime]:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def queue_retired_service(db: Any, service_name: Any, owner_id: Any, module_id: Any, reason: str) -> bool:
    """Write a service that no install should point at any more into the cleanup list (GAME-V4b).

    Nothing is deleted here. Does nothing while the server game switch is off. The document id is
    the service name. Returns True when an entry was written.
    """
    if not _server_games_enabled() or reason not in CLEANUP_REASONS:
        return False
    if not isinstance(service_name, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", service_name):
        return False
    db.collection(CLEANUP_COLLECTION).document(service_name).set({
        "service_name": service_name,
        "owner_id": owner_id if isinstance(owner_id, str) else None,
        "module_id": module_id if isinstance(module_id, str) else None,
        "reason": reason,
        "queued_at": _now_iso(),
        "attempts": 0,
        "last_error_code": None,
        "blocked_reason": None,
        "claimed_at": None,
        "last_checked_at": None,
    })
    return True


def _storage_flags(storage: Any) -> Dict[str, bool]:
    storage = storage if isinstance(storage, dict) else {}
    return {"persists_data": storage.get("persists_data") is True,
            "backup_supported": storage.get("backup_supported") is True}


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
    )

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
                                {"name": "PORT", "value": str(port)},
                                {"name": "THINKGROW_RUNTIME_ISOLATION", "value": "1"},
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


class ServerGameService:
    """Service managing the secure lifecycle of server-type games."""

    def __init__(self, db: Any, bucket: Any = None, identity: Any = None, *, build_bucket: Any = None,
                 session_secret: Optional[str] = None, cloud_client: Any = None, runtime_token_provider=None,
                 asset_packs: Optional[Dict[str, Any]] = None):
        self.db = db
        # Asset pack setting (GAME-V5): cloud/asset_packs.json, read once per process.
        # Tests pass the raw setting here; it goes through the same checks as the file.
        self.asset_pack_config = (parse_asset_pack_config(asset_packs) if asset_packs is not None
                                  else load_asset_pack_config())
        self.bucket = bucket
        self.build_bucket = build_bucket
        self.identity = identity
        self.cloud_client = cloud_client
        self.runtime_token_provider = runtime_token_provider or runtime_identity_token
        # Safe-by-default: Explicitly passed session_secret takes precedence;
        # otherwise dynamic lookup from environment. Never fall back to an insecure hardcoded secret.
        self._session_secret = session_secret
        # GAME-S2 per-session request window (tests replace the clock).
        self._library_hits: Dict[str, Any] = {}
        self._library_lock = threading.Lock()
        self._library_clock = time.monotonic

    def _get_session_secret(self) -> str:
        if self._session_secret is not None:
            return self._session_secret
        return os.environ.get(SESSION_SECRET_ENV_VAR, "")

    # --------------------------------------------------------------------------
    # Security & Role Helpers
    # --------------------------------------------------------------------------
    def _is_server_games_enabled(self) -> bool:
        """Check if server games execution and deployment are explicitly enabled."""
        return _server_games_enabled()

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

    def _is_platform_operator(self, teacher_id: Any) -> bool:
        """True only for the publisher of the built-in game products.

        ``gamePlatform/builtinProducts.owner_id`` (read by the built-in product code in
        game_service). When it is not configured nobody is the operator.
        """
        from .game_service import BUILTIN_PRODUCT_CONFIG_COLLECTION, BUILTIN_PRODUCT_CONFIG_DOC
        if not isinstance(teacher_id, str) or not teacher_id:
            return False
        config = self.db.collection(BUILTIN_PRODUCT_CONFIG_COLLECTION).document(BUILTIN_PRODUCT_CONFIG_DOC).get()
        owner_id = (config.to_dict() or {}).get("owner_id") if config.exists else None
        return isinstance(owner_id, str) and bool(owner_id.strip()) and owner_id.strip() == teacher_id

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
                "deployment_error": doc.get("deployment_error"),
                "revocation": doc.get("revocation"),
            })
            # Lets the review screen say up front that a real-name or sharing request from a
            # non-operator will be refused at approval. Left out when it cannot be read.
            if is_owner or view["reviewer_view"]:
                try:
                    view["owner_is_operator"] = self._is_platform_operator(doc.get("owner_id"))
                except Exception:
                    pass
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
        drop_quietly(getattr(self, "cover_drop", None), "game", snap.id)  # MKCOVER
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
                     .where("status", "in", ["pending_review", "pending_build", "building", "build_failed", "built",
                               "pending_approval", "approved", "deploying", "deploy_failed", "deployed"])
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
        self._require_teacher(actor)
        snap, doc = self._load_submission(submission_id)

        actor_id = actor.get("id") or actor.get("uid")
        if doc.get("owner_id") in {actor_id, actor.get("id"), actor.get("uid")}:
            raise IdentityError("본인이 제출한 게임은 직접 빌드할 수 없습니다.", 403, "SUBMISSION_SELF_REVIEW_DENIED")

        reviewer_uid = self._require_reviewer(actor)

        if doc.get("status") not in {"pending_build", "build_failed"}:
            raise IdentityError("빌드 대기 또는 빌드 실패 상태의 제출물만 빌드할 수 있습니다.", 409, "SUBMISSION_NOT_PENDING_BUILD")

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

        project_id, region = self._cloud_location()
        build_context = None
        try:
            image_tag, build_spec, dockerfile_content, build_context = prepare_build(
                self.bucket, self.build_bucket, doc, project_id, region)
            build_op = self.cloud_client.request("cloudbuild.googleapis.com", f"/v1/projects/{project_id}/locations/{region}/builds", "POST", build_spec)
        except Exception as exc:
            # The build did not start: the uploaded source is not needed any more.
            cleanup_build_context(build_context)
            snap.reference.update({"status": "build_failed", "updated_at": _now_iso(),
                                   "build": {"success": False, "error_code": getattr(exc, "code", "BUILD_EXECUTION_FAILED")}})
            if isinstance(exc, IdentityError):
                raise
            raise IdentityError("Cloud Build 빌드를 시작하지 못했습니다.", 502, "BUILD_EXECUTION_FAILED") from exc

        # Never wait here: the request path is cut at 60s and a build takes minutes. The regional
        # build operation name cannot be polled (404); check_build reads builds/{id} instead.
        build_id = ((build_op.get("metadata") or {}).get("build") or {}).get("id") if isinstance(build_op, dict) else None
        if not isinstance(build_id, str) or not re.fullmatch(r"[a-f0-9-]{36}", build_id):
            cleanup_build_context(build_context)
            snap.reference.update({"status": "build_failed", "updated_at": _now_iso(),
                                   "build": {"success": False, "error_code": "BUILD_ID_MISSING"}})
            raise IdentityError("빌드 식별자를 확인하지 못했습니다.", 502, "BUILD_ID_MISSING")

        updates = {
            "status": "building",
            "updated_at": now,
            "build_operation": build_op.get("name"),
            "build_job": {
                "build_id": build_id,
                "image_tag": image_tag,
                "dockerfile": dockerfile_content,
                "started_at": now,
                "context_object": build_context["blob"].name,
                "context_generation": build_context["generation"],
            },
            "build": {"builder": "isolated-sandbox-builder", "started_at": now, "success": None},
        }
        snap.reference.update(updates)
        self._record_audit(actor["id"], "server_game_build_started", snap.id,
                           {"builder": "isolated-sandbox-builder", "build_id": build_id})
        return self._submission_view(actor, snap.id, {**doc, **updates}, reviewer_view=True, detail=True)

    def _cleanup_build_job_context(self, job: Dict[str, Any]) -> None:
        name, generation = job.get("context_object"), job.get("context_generation")
        if not name or not isinstance(generation, int) or not self.build_bucket:
            return
        cleanup_build_context({"blob": self.build_bucket.blob(name), "generation": generation})

    def check_build(self, actor: Dict[str, Any], submission_id: str) -> Dict[str, Any]:
        """Ask Cloud Build once about a started build and finish the submission if it ended."""
        self._require_teacher(actor)
        snap, doc = self._load_submission(submission_id)
        self._require_reviewer(actor)
        if doc.get("status") != "building":
            return self._submission_view(actor, snap.id, doc, reviewer_view=True, detail=True)
        if not self.cloud_client:
            raise IdentityError("격리 빌드 인프라(Cloud Build 클라이언트)가 연결되지 않아 빌드를 확인할 수 없습니다.",
                                503, "BUILD_CLIENT_NOT_CONFIGURED")
        job = doc.get("build_job") if isinstance(doc.get("build_job"), dict) else {}
        build_id = job.get("build_id")
        now = _now_iso()
        if not isinstance(build_id, str) or not re.fullmatch(r"[a-f0-9-]{36}", build_id):
            updates = {"status": "build_failed", "updated_at": now, "build_job": None,
                       "build": {"success": False, "error_code": "BUILD_ID_MISSING"}}
            snap.reference.update(updates)
            self._record_audit(actor["id"], "server_game_build_failed", snap.id, updates["build"])
            return self._submission_view(actor, snap.id, {**doc, **updates}, reviewer_view=True, detail=True)
        project_id, region = self._cloud_location()
        # A cloud lookup error is left to the caller: the build may still be running.
        result = self.cloud_client.request(
            "cloudbuild.googleapis.com", f"/v1/projects/{project_id}/locations/{region}/builds/{build_id}")
        status = (result or {}).get("status") or "STATUS_UNKNOWN"
        if status in {"STATUS_UNKNOWN", "PENDING", "QUEUED", "WORKING"}:
            view = self._submission_view(actor, snap.id, doc, reviewer_view=True, detail=True)
            view["build_progress"] = status
            return view

        runtime = (doc.get("manifest") or {}).get("runtime") or {}
        try:
            digest, error_code = verified_image(result, job.get("image_tag")), None
        except IdentityError as exc:
            digest, error_code = None, exc.code
        if digest:
            build_record = {
                "builder": "isolated-sandbox-builder",
                "built_at": now,
                "engine": runtime.get("engine"),
                "entrypoint": runtime.get("entrypoint"),
                "dockerfile": job.get("dockerfile"),
                "build_artifact_digest": digest,
                "success": True,
                "isolation_verified": True,
                "operation": doc.get("build_operation"),
                "build_id": build_id,
            }
            updates = {"status": "built", "build": build_record, "build_job": None, "updated_at": now}
            audit_action = "server_game_build_success"
        else:
            build_record = {"success": False, "error_code": error_code or "BUILD_NOT_SUCCESSFUL",
                            "cloud_status": status, "build_id": build_id}
            updates = {"status": "build_failed", "build": build_record, "build_job": None, "updated_at": now}
            audit_action = "server_game_build_failed"
        snap.reference.update(updates)
        self._cleanup_build_job_context(job)
        self._record_audit(actor["id"], audit_action, snap.id, build_record)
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
        manifest_permissions = manifest.get("permissions") or {}
        identity_mode = normalize_identity(manifest_permissions.get("identity"))
        if identity_mode == "display_name" and not self._is_platform_operator(doc.get("owner_id")):
            raise IdentityError(
                "학생 실명을 받는 게임(permissions.identity: display_name)은 운영자가 제출한 게임만 승인할 수 있습니다. "
                "제작자에게 alias로 바꿔 다시 제출해 달라고 알려 주세요.",
                409, "SERVER_GAME_IDENTITY_OPERATOR_ONLY")
        # GAME-S2: teacher-to-teacher content sharing is granted on the same terms as real names.
        content_sharing = normalize_content_sharing(manifest_permissions.get("content_sharing"))
        if content_sharing and not self._is_platform_operator(doc.get("owner_id")):
            raise IdentityError(
                "교사들 사이에 게임 자료를 나누는 게임(permissions.content_sharing)은 운영자가 제출한 게임만 승인할 수 있습니다. "
                "제작자에게 content_sharing을 빼고 다시 제출해 달라고 알려 주세요.",
                409, "SERVER_GAME_CONTENT_SHARING_OPERATOR_ONLY")
        asset_packs = self._approvable_asset_packs(manifest.get("asset_packs"))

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
            # Execution trusts only these two approved values, never the manifest again.
            "permissions": {**manifest.get("permissions", {}),
                            "identity": identity_mode, "ui": normalize_ui(manifest.get("ui")),
                            "asset_packs": asset_packs},
        }
        # Only a game that uses sharing gets the key, so other approval records stay as before.
        approval_record["permissions"].pop("content_sharing", None)
        if content_sharing:
            approval_record["permissions"]["content_sharing"] = content_sharing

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

    def _deploy_runtime(self, doc, owner_id, progress_ref=None, wait=True):
        """Create (if missing), verify and open the isolated Cloud Run service.

        wait=False returns {"pending": True, ...} right after the create call instead of waiting for
        the Cloud Run operation; check_deploy later calls this again once the service exists.
        """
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
        # Execution trusts the approved resource limits (approval.resources), not the manifest again.
        # An approval record without them (older record) falls back to the manifest as before.
        manifest = doc["manifest"]
        approved_resources = (doc.get("approval") or {}).get("resources")
        if isinstance(approved_resources, dict) and approved_resources:
            manifest = {**manifest, "resources": approved_resources}
        receipt, knative = render_server_game_template(project, region, doc["source_module_id"], image,
                                                      manifest, owner_id=owner_id)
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
            if not wait:
                return {"pending": True, "operation": operation, "service_name": service_name}
            self.cloud_client.wait("run.googleapis.com", operation, version="v2")
        deployed = self.cloud_client.request("run.googleapis.com", base)
        uri = ready_service(deployed, image, spec["template"]["serviceAccount"])
        actual_template = deployed["template"]
        for field in ("vpcAccess", "executionEnvironment", "timeout", "maxInstanceRequestConcurrency", "scaling"):
            if actual_template.get(field) != spec["template"][field]:
                raise IdentityError("실행 서비스의 격리·자원 설정이 승인 내용과 다릅니다.", 502, "RUNTIME_CONFIGURATION_MISMATCH")
        if actual_template["containers"][0].get("resources") != spec["template"]["containers"][0]["resources"]:
            raise IdentityError("실행 서비스의 자원 한도가 다릅니다.", 502, "RUNTIME_CONFIGURATION_MISMATCH")
        policy = self.cloud_client.request("run.googleapis.com", base + ":getIamPolicy")
        bindings = [item for item in policy.get("bindings", []) if item.get("role") != "roles/run.invoker"]
        bindings.append({"role": "roles/run.invoker", "members": [f"serviceAccount:think-grow-api-sa@{project}.iam.gserviceaccount.com"]})
        self.cloud_client.request("run.googleapis.com", base + ":setIamPolicy", "POST", {
            "policy": {"version": policy.get("version", 1), "etag": policy.get("etag", ""), "bindings": bindings}})
        return {"deployed_at": _now_iso(), "owner_id": owner_id, "service_name": service_name,
                "cloud_run_url": uri, "image_digest": image, "runtime_boundary": "isolated-cloud-run",
                "service_account": spec["template"]["serviceAccount"], "ingress": "all-iam-restricted",
                "vpc_access": spec["template"]["vpcAccess"], "manifest_yaml": receipt,
                "ready_revision": deployed["latestReadyRevision"], "operation": operation}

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

        if doc.get("status") not in {"approved", "deploy_failed"}:
            raise IdentityError("승인된(approved) 또는 배포 실패 상태의 제출물만 배포할 수 있습니다.", 409, "SUBMISSION_NOT_APPROVED")

        approval = doc.get("approval")
        if not isinstance(approval, dict):
            raise IdentityError("승인 기록이 올바르지 않습니다.", 409, "SUBMISSION_APPROVAL_INVALID")

        now = _now_iso()
        # The Cloud Run create call can take close to the 60s request limit, so start it and let
        # check_deploy finish the job. An already existing service is verified right away.
        record = self._deploy_runtime(doc, doc["owner_id"], None, wait=False)
        if record.get("pending"):
            updates = {"status": "deploying", "deployment_operation": record["operation"],
                       "deploy_started_at": now, "deployment_error": None, "updated_at": now}
            snap.reference.update(updates)
            self._record_audit(actor["id"], "server_game_deploy_started", snap.id,
                               {"service_name": record.get("service_name")})
            return self._submission_view(actor, snap.id, {**doc, **updates}, reviewer_view=True, detail=True)
        return self._finish_deploy(actor, snap, doc, record, operator_uid)

    def _finish_deploy(self, actor: Dict[str, Any], snap: Any, doc: Dict[str, Any],
                       deployment_record: Dict[str, Any], operator_uid: str) -> Dict[str, Any]:
        now = _now_iso()
        deployment_record["deployed_by"] = operator_uid

        updates = {
            "status": "deployed",
            "deployment": deployment_record,
            "updated_at": now,
        }
        if doc.get("deployment_error"):
            updates["deployment_error"] = None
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

    def check_deploy(self, actor: Dict[str, Any], submission_id: str) -> Dict[str, Any]:
        """Ask Cloud Run once about a started deployment and finish the submission if it ended."""
        self._require_teacher(actor)
        snap, doc = self._load_submission(submission_id)
        if not self._is_server_games_enabled():
            raise IdentityError("서버형 게임 운영 배포 및 실행이 현재 비활성화되어 있습니다 (THINKGROW_SERVER_GAMES_ENABLED=0). 운영 환경 승인이 필요합니다.",
                                403, "SERVER_GAMES_DISABLED")
        operator_uid = self._require_reviewer(actor)
        if doc.get("status") != "deploying":
            return self._submission_view(actor, snap.id, doc, reviewer_view=True, detail=True)
        if not self.cloud_client:
            raise IdentityError("Cloud Run 배포 클라이언트(cloud_client)가 구성되지 않아 배포를 확인할 수 없습니다.",
                                503, "DEPLOYMENT_CLIENT_NOT_CONFIGURED")
        operation = doc.get("deployment_operation")
        now = _now_iso()

        def failed(code: str) -> Dict[str, Any]:
            updates = {"status": "deploy_failed", "deployment_error": {"code": code, "at": now}, "updated_at": now}
            snap.reference.update(updates)
            self._record_audit(actor["id"], "server_game_deploy_failed", snap.id, {"code": code})
            return self._submission_view(actor, snap.id, {**doc, **updates}, reviewer_view=True, detail=True)

        if not isinstance(operation, str) or not re.fullmatch(r"projects/[A-Za-z0-9_.-]+/locations/[a-z0-9-]+/operations/[A-Za-z0-9_.-]+", operation):
            return failed("DEPLOYMENT_OPERATION_MISSING")
        # A cloud lookup error is left to the caller: the deployment may still be running.
        result = self.cloud_client.request("run.googleapis.com", "/v2/" + operation)
        if not (result or {}).get("done"):
            view = self._submission_view(actor, snap.id, doc, reviewer_view=True, detail=True)
            view["deploy_progress"] = "running"
            return view
        if result.get("error"):
            return failed("SERVER_GAME_OPERATION_FAILED")
        try:
            record = self._deploy_runtime(doc, doc["owner_id"], None, wait=False)
        except Exception as exc:
            return failed(getattr(exc, "code", "DEPLOYMENT_VERIFY_FAILED"))
        if record.get("pending"):
            # The service vanished after the operation finished; keep waiting on the new operation.
            updates = {"deployment_operation": record["operation"], "updated_at": now}
            snap.reference.update(updates)
            view = self._submission_view(actor, snap.id, {**doc, **updates}, reviewer_view=True, detail=True)
            view["deploy_progress"] = "running"
            return view
        record["operation"] = operation
        return self._finish_deploy(actor, snap, doc, record, operator_uid)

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
        share = doc.get("marketplace_share") or {}
        if share.get("status") == "published":
            updates["marketplace_share"] = {**share, "status": "withdrawn", "withdrawn_at": now}
            updates["marketplace_shared"] = False
            updates["withdrawn_at"] = now
        snap.reference.update(updates)
        if "marketplace_share" in updates:
            drop_quietly(getattr(self, "cover_drop", None), "game", snap.id)  # MKCOVER
        self._record_audit(actor["id"], "server_game_revoke", snap.id, revocation_record)
        try:
            self._queue_revoked_services(snap.id, doc)
        except Exception as error:  # the revocation itself is already saved
            self._record_audit("system", "server_game_cleanup_error", snap.id, {"stage": "queue", "error": type(error).__name__})
        self._sweep_quietly()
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

        approved_permissions = (doc.get("approval") or {}).get("permissions") or {}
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
            # Copied from the approval record; the room snapshot pins them at open time.
            "identity": normalize_identity(approved_permissions.get("identity")),
            "ui": normalize_ui(approved_permissions.get("ui")),
            # [{id, version}] from the approval record. The bucket address is looked up at run time.
            "asset_packs": normalize_asset_packs(approved_permissions.get("asset_packs")),
            # GAME-S2: kinds this game may share, from the approval record (read by game_content_shares).
            "content_sharing": normalize_content_sharing(approved_permissions.get("content_sharing")),
            # From the approved manifest (pinned by manifest_hash). The room snapshot copies it.
            "storage": _storage_flags(manifest.get("storage")),
            # Asking again for the version that is already installed must not turn "previous" into the
            # current version (that would break the rollback button after a retried install).
            "previous_version": ((current_doc or {}).get("previous_version") if old_version == version else old_version),
            "installed_at": now,
            "updated_at": now,
        }

        module_ref.set(install_data)
        # The install now points at deployment["service_name"]: take it off the cleanup list, and put the
        # service it used before there. A failure of the cleanup bookkeeping never fails the install.
        self._switch_install_service(module_ref, current_doc, install_data, "updated")
        self._record_audit(teacher_id, "server_game_install", install_id, {"submission_id": snap.id, "version": version})
        self._sweep_quietly()

        return {
            "success": True,
            "install_id": install_id,
            "source_module_id": source_module_id,
            "version": version,
            "status": "installed",
            "previous_version": install_data["previous_version"],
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
        self._switch_install_service(module_ref, current_doc, restored, "rolled_back")
        self._record_audit(teacher_id, "server_game_rollback", clean_install_id, {
            "restored_version": target_version, "from_version": current_doc.get("version")
        })
        self._sweep_quietly()

        return {
            "success": True,
            "install_id": clean_install_id,
            "restored_version": target_version,
            "status": "installed",
        }

    # --------------------------------------------------------------------------
    # 7b. Retired Cloud Run service cleanup (GAME-V4b)
    # --------------------------------------------------------------------------
    # Every install gets its own service and a new image makes a new service, so old ones pile up
    # (1,000 per region). A service nobody points at is written to ``serverGameServiceCleanup``
    # and deleted later by ``sweep_retired_services``. Only the Cloud Run service is deleted: never the
    # saved game state, the image, the submission or an install document.
    def _cleanup_audit(self, action: str, target: str, details: Dict[str, Any]) -> None:
        self._record_audit("system", action, target, details)

    def _cancel_retirement(self, service_name: str) -> bool:
        """An install is about to use ``service_name``: take its cleanup entry away.

        Returns True when a sweep has claimed the entry a moment ago (a delete may already be on its
        way), in which case the caller must not keep pointing an install at the service.
        """
        ref = self.db.collection(CLEANUP_COLLECTION).document(service_name)
        snap = ref.get()
        if not snap.exists:
            return False
        claimed = _parse_iso((snap.to_dict() or {}).get("claimed_at"))
        if claimed and (datetime.now(timezone.utc) - claimed).total_seconds() < CLEANUP_CLAIM_SECONDS:
            return True
        ref.delete()
        return False

    def _switch_install_service(self, module_ref: Any, previous_doc: Optional[Dict[str, Any]],
                                new_doc: Dict[str, Any], reason: str) -> None:
        """After an install document was written: new service off the list, previous service on it.

        Order matters (it closes the race with a running sweep): the install document is written first,
        then the entry is looked at. A sweep checks the install documents *after* it claims the entry, so
        either it sees this install and leaves the service alone, or this call sees its claim.
        """
        if not _server_games_enabled():
            return
        new_name = new_doc.get("service_name")
        old_name = (previous_doc or {}).get("service_name")
        if isinstance(new_name, str) and new_name:
            try:
                in_flight = self._cancel_retirement(new_name)
            except Exception as error:
                in_flight = False
                self._cleanup_audit("server_game_cleanup_error", new_name, {"stage": "cancel", "error": type(error).__name__})
            if in_flight:
                if previous_doc is not None:
                    module_ref.set(previous_doc)
                else:
                    module_ref.delete()
                raise IdentityError("이전 게임 서버를 정리하는 중입니다. 잠시 후 다시 시도해 주세요.",
                                    409, "SERVER_GAME_CLEANUP_IN_PROGRESS")
        if isinstance(old_name, str) and old_name and old_name != new_name:
            try:
                queue_retired_service(self.db, old_name, new_doc.get("owner_id"), new_doc.get("id"), reason)
            except Exception as error:
                self._cleanup_audit("server_game_cleanup_error", old_name, {"stage": "queue", "error": type(error).__name__})

    def _queue_revoked_services(self, submission_id: str, submission: Dict[str, Any]) -> None:
        """Revocation: the services of every install made from this submission, and its own deployment."""
        if not _server_games_enabled():
            return
        queued = set()
        for snap in self.db.collection(MODULES_COLLECTION).where("submission_id", "==", submission_id).stream():
            data = snap.to_dict() or {}
            name = data.get("service_name")
            if isinstance(name, str) and name and name not in queued:
                queued.add(name)
                queue_retired_service(self.db, name, data.get("owner_id"), data.get("id") or snap.id, "revoked")
        name = (submission.get("deployment") or {}).get("service_name")
        if isinstance(name, str) and name and name not in queued:
            queue_retired_service(self.db, name, submission.get("owner_id"), submission.get("source_module_id"), "revoked")

    def _sweep_quietly(self) -> None:
        """Run a small sweep at the end of a request; whatever happens, the request's result stays."""
        try:
            self.sweep_retired_services(limit=2)
        except Exception as error:
            self._cleanup_audit("server_game_cleanup_error", "sweep", {"stage": "sweep", "error": type(error).__name__})

    def _service_users(self, service_name: str) -> Dict[str, List[str]]:
        """What still points at ``service_name`` (conditions 3 and 4). Reads only."""
        installs: List[str] = []
        for snap in self.db.collection(MODULES_COLLECTION).where("service_name", "==", service_name).stream():
            data = snap.to_dict() or {}
            if data.get("status") != "installed":
                continue  # uninstalled: no room can be opened from it
            source = self.db.collection(SUBMISSION_COLLECTION).document(str(data.get("submission_id") or "-")).get()
            if source.exists and (source.to_dict() or {}).get("status") == "revoked":
                continue  # a revoked install cannot open a room any more
            installs.append(snap.id)
        deployments: List[str] = []
        for snap in self.db.collection(SUBMISSION_COLLECTION).where("deployment.service_name", "==", service_name).stream():
            if (snap.to_dict() or {}).get("status") == "deployed":
                deployments.append(snap.id)  # the owner's own install may reuse this deployment record
        rooms: List[str] = []
        for snap in self.db.collection("gameRooms").where("status", "==", "running").stream():
            room = snap.to_dict() or {}
            if (room.get("runtime_snapshot") or {}).get("service_name") == service_name:
                rooms.append(snap.id)
        return {"installs": installs, "deployments": deployments, "rooms": rooms}

    def _retirement_verdict(self, entry_id: str, entry: Dict[str, Any], now: datetime) -> Dict[str, Any]:
        """Conditions 1 to 4. ``verdict``: terminal | young | invalid | in_use | ready."""
        name = entry.get("service_name")
        if entry.get("blocked_reason") or int(entry.get("attempts") or 0) >= CLEANUP_MAX_ATTEMPTS:
            return {"verdict": "terminal", "users": {}}
        queued = _parse_iso(entry.get("queued_at"))
        if queued is None or (now - queued).total_seconds() < CLEANUP_MIN_AGE_SECONDS:
            return {"verdict": "young", "users": {}}                                              # 1
        if (name != entry_id or not isinstance(name, str) or not name.startswith(CLEANUP_SERVICE_PREFIX)
                or not CLEANUP_SERVICE_NAME.fullmatch(name)):
            return {"verdict": "invalid", "users": {}}                                            # 2
        users = self._service_users(name)
        if users["installs"] or users["deployments"] or users["rooms"]:                           # 3, 4
            return {"verdict": "in_use", "users": users, "queued": queued}
        return {"verdict": "ready", "users": users, "queued": queued}

    def cleanup_status(self) -> List[Dict[str, Any]]:
        """Waiting entries and whether each could be deleted now (conditions 1 to 4). Reads only."""
        now = datetime.now(timezone.utc)
        rows = []
        for snap in self.db.collection(CLEANUP_COLLECTION).stream():
            entry = snap.to_dict() or {}
            verdict = self._retirement_verdict(snap.id, entry, now)
            queued = _parse_iso(entry.get("queued_at"))
            rows.append({
                "service_name": snap.id, "owner_id": entry.get("owner_id"), "module_id": entry.get("module_id"),
                "reason": entry.get("reason"), "queued_at": entry.get("queued_at"),
                "age_seconds": int((now - queued).total_seconds()) if queued else None,
                "attempts": int(entry.get("attempts") or 0), "last_error_code": entry.get("last_error_code"),
                "blocked_reason": entry.get("blocked_reason"),
                "verdict": verdict["verdict"], "deletable_now": verdict["verdict"] == "ready",
                "used_by": verdict["users"],
            })
        rows.sort(key=lambda row: str(row["queued_at"] or ""))
        return rows

    def sweep_retired_services(self, limit: int = 2) -> Dict[str, Any]:
        """Delete queued Cloud Run services that pass every condition (GAME-V4b 2.).

        Looks at the entries least recently checked first and handles at most ``limit`` of those that are
        old enough. A delete is only *requested* (no waiting for it to finish). The caller decides what to
        do with an error from the setup; a single entry's failure is written on the entry.
        """
        report: Dict[str, Any] = {"enabled": _server_games_enabled(), "deleted": [], "already_gone": [],
                                  "waiting": [], "blocked": [], "failed": [], "dropped": []}
        if not report["enabled"] or not self.cloud_client:
            return report
        limit = max(0, min(int(limit), 200))
        project, region = self._cloud_location()
        now = datetime.now(timezone.utc)
        entries = [(snap.id, snap.to_dict() or {}) for snap in self.db.collection(CLEANUP_COLLECTION).stream()]
        entries.sort(key=lambda item: str(item[1].get("last_checked_at") or item[1].get("queued_at") or ""))
        handled = 0
        for entry_id, entry in entries:
            if handled >= limit:
                break
            judged = self._retirement_verdict(entry_id, entry, now)
            verdict = judged["verdict"]
            ref = self.db.collection(CLEANUP_COLLECTION).document(entry_id)
            if verdict in {"terminal", "young"}:
                continue
            handled += 1
            if verdict == "invalid":  # condition 2: a person looks at it, no retry
                ref.update({"blocked_reason": "SERVICE_NAME_REFUSED", "last_checked_at": _now_iso()})
                self._cleanup_audit("server_game_service_cleanup_refused", str(entry_id)[:200], {"reason": "SERVICE_NAME_REFUSED"})
                report["blocked"].append(entry_id)
                continue
            if verdict == "in_use":
                if (now - judged["queued"]).total_seconds() >= CLEANUP_IN_USE_DROP_SECONDS:
                    ref.delete()  # used again: no longer something to clean up
                    self._cleanup_audit("server_game_service_cleanup_dropped", entry_id, {"used_by": judged["users"]})
                    report["dropped"].append(entry_id)
                else:
                    ref.update({"last_checked_at": _now_iso()})
                    report["waiting"].append(entry_id)
                continue
            report[self._delete_retired_service(entry_id, entry, ref, project, region)].append(entry_id)
        return report

    def _delete_retired_service(self, name: str, entry: Dict[str, Any], ref: Any, project: str, region: str) -> str:
        """Claim, check once more, look at the real service, request the delete. Returns the report bucket."""
        def release() -> None:
            try:
                ref.update({"claimed_at": None, "last_checked_at": _now_iso()})
            except Exception:
                pass

        def failed(code: str) -> str:
            attempts = int(entry.get("attempts") or 0) + 1
            try:
                ref.update({"attempts": attempts, "last_error_code": code, "claimed_at": None,
                            "last_checked_at": _now_iso()})
            except Exception:
                pass
            self._cleanup_audit("server_game_service_cleanup_failed", name, {"error_code": code, "attempts": attempts})
            return "failed"

        def refused(code: str) -> str:  # conditions 2 and 5: no retry, a person looks at it
            try:
                ref.update({"blocked_reason": code, "claimed_at": None, "last_checked_at": _now_iso()})
            except Exception:
                pass
            self._cleanup_audit("server_game_service_cleanup_refused", name, {"reason": code})
            return "blocked"

        # Claim first, then look at the installs and rooms again. An install that is written after this
        # point sees the claim (_switch_install_service); one written before is seen here.
        current = ref.get()
        claimed = _parse_iso((current.to_dict() or {}).get("claimed_at")) if current.exists else None
        if not current.exists or (claimed and (datetime.now(timezone.utc) - claimed).total_seconds() < CLEANUP_CLAIM_SECONDS):
            return "waiting"  # gone, or another sweep is on it
        ref.update({"claimed_at": _now_iso()})
        again = self._retirement_verdict(name, entry, datetime.now(timezone.utc))
        if again["verdict"] != "ready" or not ref.get().exists:
            release()
            return "waiting"
        base = f"/v2/projects/{project}/locations/{region}/services/{name}"
        try:
            service = self.cloud_client.optional("run.googleapis.com", base)
        except Exception as error:
            return failed(getattr(error, "code", None) or type(error).__name__)
        if service is None:  # 404: it is gone already
            ref.delete()
            self._cleanup_audit("server_game_service_retired", name, {"already_gone": True, "reason": entry.get("reason")})
            return "already_gone"
        labels = service.get("labels")
        if not isinstance(labels, dict) or labels.get(RUNTIME_LABEL_KEY) != RUNTIME_LABEL_VALUE:   # 5
            return refused("RUNTIME_LABEL_MISSING")
        template = service.get("template")
        account = template.get("serviceAccount") if isinstance(template, dict) else None
        if account != f"{RUNTIME_ACCOUNT_NAME}@{project}.iam.gserviceaccount.com":                  # 5
            return refused("RUNTIME_ACCOUNT_MISMATCH")
        if service.get("name") is not None and service.get("name") != base.removeprefix("/v2/"):   # 2
            return refused("SERVICE_LOCATION_MISMATCH")
        try:
            self.cloud_client.request("run.googleapis.com", base, "DELETE")
        except Exception as error:
            return failed(getattr(error, "code", None) or type(error).__name__)
        ref.delete()
        self._cleanup_audit("server_game_service_retired", name, {"reason": entry.get("reason"),
                                                                    "owner_id": entry.get("owner_id"),
                                                                    "module_id": entry.get("module_id")})
        return "deleted"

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
                if not grant_is_active(grant) or "game" not in grant.get("actions", []):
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
        return data, runtime

    def launch_url(self):
        origin = os.environ.get("THINKGROW_ENGINE_ORIGIN", "").rstrip("/")
        parsed = urlsplit(origin)
        if (parsed.scheme != "https" or not (parsed.hostname or "").endswith(".run.app")
                or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment or parsed.port):
            raise IdentityError("게임 게이트웨이 주소를 설정해 주세요.", 503, "GAME_GATEWAY_NOT_CONFIGURED")
        return origin + "/server-game-launch"

    def issue_game_session_ticket(self, actor: Dict[str, Any], game_id: str, payload: Dict[str, Any],
                                  ttl_seconds: int = DEFAULT_TICKET_TTL_SECONDS) -> Dict[str, Any]:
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

        # Verify class membership / teacher ownership
        room, module_data = self._live_runtime(actor, game_id, class_id, payload.get("room_code"))
        version = module_data["version"]
        if payload.get("version") and payload["version"] != version:
            raise IdentityError("진행 중인 방의 게임 버전이 다릅니다.", 409, "GAME_VERSION_MISMATCH")
        room_code = room["room_code"]

        now = time.time()
        expires_at = now + ttl_seconds
        ticket_id = secrets.token_hex(16)

        claims = {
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
        _, runtime = self._live_runtime({"id": claims["actor_id"], "role": claims["role"]}, claims["game_id"], claims["class_id"], claims["room_code"], claims["run_id"])
        display_name = self._context_display_name(claims, runtime)
        session = secrets.token_urlsafe(32)
        record = {**claims, "owner_id": self._authorize_actor_class({"id": claims["actor_id"], "role": claims["role"]}, claims["class_id"])["owner_id"],
                  "session_hash": hashlib.sha256(session.encode()).hexdigest(), "expires_at": int(time.time()) + 3600,
                  "display_name": display_name}
        try:
            self.db.collection("serverGameSessions").document(claims["ticket_id"]).create(record)
        except Exception as error:
            raise IdentityError("이미 사용한 게임 입장 티켓입니다. 다시 입장해 주세요.", 403, "GAME_TICKET_USED") from error
        entry = runtime.get("endpoints", {}).get(claims["role"]) or "/"
        return {"session_id": claims["ticket_id"], "session": session, "entry": entry, "ttl": 3600,
                "role": claims.get("role"), "class_id": claims.get("class_id"),
                "ui": normalize_ui(runtime.get("ui")),
                "asset_packs": self._runtime_asset_packs(runtime),
                "content_sharing": self._runtime_content_sharing(runtime, claims.get("role"))}

    @staticmethod
    def _alias(role: Any, run_id: Any, actor_id: Any) -> str:
        from .game_service import _sdk_alias
        return TEACHER_ALIAS if role == "teacher" else _sdk_alias(run_id, actor_id)

    @staticmethod
    def _clean_display_name(value: Any) -> str:
        if not isinstance(value, str):
            return ""
        # Drop line breaks and every control, format and separator character except
        # the plain space, then cut to the limit.
        kept = "".join(ch for ch in value if ch == " " or unicodedata.category(ch)[0] not in {"C", "Z"})
        return kept.strip()[:DISPLAY_NAME_MAX_LENGTH].strip()

    def _real_name(self, actor_id: str, role: str) -> str:
        """The same lookup as the engine bridge's _actor: teacher profile or class roster."""
        if self.identity:
            if role == "teacher":
                profile = self.identity._teacher_profile(self._actor_uid({"id": actor_id, "role": "teacher"}))
            else:
                profile = self.identity._student_profile(actor_id)[0]
            return (profile or {}).get("name") or ""
        snap = self.db.collection("teachers" if role == "teacher" else "students").document(actor_id).get()
        return ((snap.to_dict() or {}).get("name") or "") if snap.exists else ""

    def _context_display_name(self, claims: Dict[str, Any], runtime: Dict[str, Any]) -> str:
        """Real name only when both the room snapshot and the live approval record say so."""
        alias = self._alias(claims.get("role"), claims.get("run_id"), claims.get("actor_id"))
        if runtime.get("identity") != "display_name":
            return alias
        _, source = self._load_submission(runtime.get("submission_id", ""))
        approved = ((source.get("approval") or {}).get("permissions") or {}).get("identity")
        if normalize_identity(approved) != "display_name":
            return alias
        return self._clean_display_name(self._real_name(claims["actor_id"], claims["role"])) or alias

    def _gateway_session(self, payload: Any) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """The stored claims and the live room snapshot of one gateway session, checked again."""
        if not self._is_server_games_enabled():
            raise IdentityError("서버형 게임 실행이 중지되었습니다.", 403, "SERVER_GAMES_DISABLED")
        if not isinstance(payload, dict):
            raise IdentityError("게임 연결을 확인해 주세요.", 401, "GAME_SESSION_INVALID")
        session_id, token = payload.get("session_id", ""), payload.get("session", "")
        if (not isinstance(session_id, str) or not re.fullmatch(r"[a-f0-9]{32}", session_id)
                or not isinstance(token, str) or len(token) > 100):
            raise IdentityError("게임 연결을 확인해 주세요.", 401, "GAME_SESSION_INVALID")
        snap = self.db.collection("serverGameSessions").document(session_id).get()
        claims = snap.to_dict() if snap.exists else {}
        if (claims.get("expires_at", 0) <= time.time() or not hmac.compare_digest(
                claims.get("session_hash", ""), hashlib.sha256(token.encode()).hexdigest())):
            raise IdentityError("게임 연결이 만료되었습니다. 다시 입장해 주세요.", 401, "GAME_SESSION_INVALID")
        actor = {"id": claims["actor_id"], "role": claims["role"]}
        _, runtime = self._live_runtime(actor, claims["game_id"], claims["class_id"], claims["room_code"], claims["run_id"])
        if runtime["image_digest"] != claims["image_digest"]:
            raise IdentityError("실행 버전이 다릅니다.", 403, "GAME_VERSION_MISMATCH")
        return claims, runtime

    def _runtime_content_sharing(self, runtime: Dict[str, Any], role: Any) -> List[str]:
        """Kinds a session may share (GAME-S2): teachers only, and only kinds that both the
        room snapshot and the current approval record allow (the same double check as real names)."""
        if role != "teacher":
            return []
        pinned = normalize_content_sharing(runtime.get("content_sharing"))
        if not pinned:
            return []
        _, source = self._load_submission(runtime.get("submission_id", ""))
        approved = normalize_content_sharing(
            ((source.get("approval") or {}).get("permissions") or {}).get("content_sharing"))
        return [kind for kind in pinned if kind in approved]

    def authorize_gateway(self, payload):
        claims, runtime = self._gateway_session(payload)
        origin = runtime.get("cloud_run_url", "")
        parsed = urlsplit(origin)
        if parsed.scheme != "https" or not (parsed.hostname or "").endswith(".run.app") or parsed.path or parsed.query or parsed.port or parsed.username or parsed.password:
            raise IdentityError("검증된 게임 실행 주소가 없습니다.", 503, "RUNTIME_NOT_READY")
        context = {key: claims[key] for key in ("actor_id", "role", "game_id", "class_id", "room_code", "run_id", "version")}
        # Sessions exchanged before contract v1 carry no stored name: they get the alias.
        context["display_name"] = (self._clean_display_name(claims.get("display_name"))
                                   or self._alias(claims["role"], claims["run_id"], claims["actor_id"]))
        return {"origin": origin, "id_token": self.runtime_token_provider(origin),
                "context": context, "ui": normalize_ui(runtime.get("ui")),
                "state": self._state_grant(runtime, claims),
                "asset_packs": self._runtime_asset_packs(runtime),
                "content_sharing": self._runtime_content_sharing(runtime, claims["role"])}

    def library_gateway(self, payload: Any, shares_provider: Callable[[], Any]) -> Dict[str, Any]:
        """GAME-S2: one content-sharing request from a game screen, forwarded by the gateway.

        The gateway's word is never trusted: the session is checked again here, the teacher and
        the game come from that session, and ``args.game_id`` is always replaced.
        """
        if not isinstance(payload, dict):
            raise IdentityError("요청 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        op, args = payload.get("op"), payload.get("args")
        if args is None:
            args = {}
        if op not in LIBRARY_OPS or not isinstance(args, dict):
            raise IdentityError("요청 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        claims, runtime = self._gateway_session(payload)
        if claims.get("role") != "teacher":
            raise IdentityError("게임 자료 나눔은 교사만 이용할 수 있습니다.", 403, "TEACHER_REQUIRED")
        kinds = self._runtime_content_sharing(runtime, "teacher")
        game_id = runtime.get("source_module_id")
        if not kinds or not isinstance(game_id, str) or not game_id:
            raise IdentityError("찾을 수 없는 게임 경로입니다.", 404, "NOT_FOUND")
        self._library_rate_check(payload["session_id"])
        actor = {"id": claims["actor_id"], "role": "teacher",
                 "name": self._clean_display_name(self._real_name(claims["actor_id"], "teacher"))}
        shares = shares_provider()
        try:
            return self._library_call(shares, actor, game_id, kinds, op, args)
        except IdentityError:
            raise
        except Exception as error:
            _LOGGER.error("server_game_library_failed op=%s error_type=%s", op, type(error).__name__)
            raise IdentityError("게임 자료 나눔을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.",
                                503, "GAME_CONTENT_SHARE_UNAVAILABLE") from error

    def _library_rate_check(self, session_id: str) -> None:
        """At most LIBRARY_REQUESTS_PER_MINUTE requests per session in any 60 seconds (per process)."""
        now = self._library_clock()
        with self._library_lock:
            if len(self._library_hits) > LIBRARY_RATE_MAX_SESSIONS:
                for key in [key for key, hits in self._library_hits.items() if not hits or now - hits[-1] >= 60]:
                    del self._library_hits[key]
            hits = self._library_hits.setdefault(session_id, deque())
            while hits and now - hits[0] >= 60:
                hits.popleft()
            if len(hits) >= LIBRARY_REQUESTS_PER_MINUTE:
                raise IdentityError("게임 자료 나눔 요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.",
                                    429, "GAME_CONTENT_RATE_LIMITED")
            hits.append(now)

    def _library_share_of_game(self, share_id: Any, game_id: str, kinds: List[str]) -> str:
        """The share id, when that share belongs to this game and an allowed kind; 404 otherwise."""
        from .game_content_shares import COLLECTION, SHARE_ID_RE, _not_found
        if not isinstance(share_id, str) or not SHARE_ID_RE.fullmatch(share_id):
            raise _not_found()
        snap = self.db.collection(COLLECTION).document(share_id).get()
        share = (snap.to_dict() or {}) if snap.exists else {}
        if share.get("game_id") != game_id or share.get("kind") not in kinds:
            raise _not_found()
        return share_id

    def _library_call(self, shares: Any, actor: Dict[str, Any], game_id: str, kinds: List[str],
                      op: str, args: Dict[str, Any]) -> Dict[str, Any]:
        from .game_content_shares import _not_found
        not_allowed = IdentityError("이 게임은 이 종류의 자료를 나눌 수 없습니다.", 403,
                                    "GAME_CONTENT_SHARING_NOT_ALLOWED")
        if op == "publish":
            if args.get("kind") not in kinds:
                raise not_allowed
            item = {key: args[key] for key in LIBRARY_PUBLISH_KEYS if key in args}
            item["game_id"] = game_id
            return shares.publish(actor, item)
        if op == "list":
            kind = args.get("kind")
            if kind not in (None, "") and kind not in kinds:
                raise not_allowed
            query = {key: args[key] for key in ("q", "subject", "grade_band", "cursor") if key in args}
            query["game_id"] = game_id
            if kind or len(kinds) == 1:
                query["kind"] = kind or kinds[0]
            result = shares.list(actor, query)
            items = [row for row in result.get("items") or [] if row.get("game_id") == game_id
                     and row.get("kind") in kinds]
            return {**result, "items": items}
        if op == "mine":
            result = shares.mine(actor, {"game_id": game_id})
            items = [row for row in result.get("items") or [] if row.get("game_id") == game_id
                     and row.get("kind") in kinds]
            return {**result, "items": items}
        share_id = self._library_share_of_game(args.get("id"), game_id, kinds)
        if op == "get":
            row = shares.get(actor, share_id, args.get("purpose") or "")
            # Checked again on the answer: a share of another game is never handed over.
            if row.get("game_id") != game_id or row.get("kind") not in kinds:
                raise _not_found()
            return row
        if op == "withdraw":
            return shares.withdraw(actor, {"id": share_id})
        return shares.report(actor, share_id, {"reason": args.get("reason")})

    def _approvable_asset_packs(self, value: Any) -> List[Dict[str, str]]:
        """The manifest's asset packs, each of which must be in the server setting right now."""
        if asset_pack_reasons(value):
            raise IdentityError("자료 묶음('asset_packs') 형식이 올바르지 않습니다. 다시 제출해 주세요.",
                                409, "SERVER_GAME_ASSET_PACK_INVALID")
        packs = normalize_asset_packs(value)
        missing = [f"{pack['id']}@{pack['version']}" for pack in packs
                   if pack["version"] not in (self.asset_pack_config.get(pack["id"]) or {}).get("versions", ())]
        if missing:
            raise IdentityError(
                "이 게임이 쓰는 자료 묶음이 서버 설정(cloud/asset_packs.json)에 없습니다: " + ", ".join(missing)
                + ". 운영자가 자료 묶음을 올리고 설정에 적은 뒤 다시 승인해 주세요.",
                409, "SERVER_GAME_ASSET_PACK_UNKNOWN")
        return packs

    def _runtime_asset_packs(self, runtime: Dict[str, Any]) -> List[Dict[str, str]]:
        """The room's pinned [{id, version}] resolved with the current setting to [{id, version, base}].

        A pack that is no longer in the setting is left out: the room still opens, the game
        just cannot fetch that pack.
        """
        result = []
        for pack in runtime.get("asset_packs") or []:
            if not isinstance(pack, dict):
                continue
            pack_id, version = pack.get("id"), pack.get("version")
            if not is_asset_pack_id(pack_id) or not is_asset_pack_version(version):
                continue
            entry = self.asset_pack_config.get(pack_id)
            if entry and version in entry["versions"] and all(item["id"] != pack_id for item in result):
                result.append({"id": pack_id, "version": version, "base": entry["base"]})
        return result

    def _state_grant(self, runtime: Dict[str, Any], claims: Dict[str, Any]) -> Optional[Dict[str, str]]:
        """State keeping (GAME-V3) only for rooms whose snapshot says persists_data is true.

        The key is ``<install id>__<class>``. The install id comes from teacher + module,
        so it stays the same when the version changes.
        """
        if (runtime.get("storage") or {}).get("persists_data") is not True:
            return None
        from .server_game_state import issue_state_token
        install_id = runtime.get("id")
        if not isinstance(install_id, str) or not install_id:
            install_id = _install_id(runtime.get("owner_id") or "", runtime.get("source_module_id") or "")
        return issue_state_token(self._get_session_secret(), install_id=install_id, class_id=claims["class_id"],
                                 owner_id=runtime.get("owner_id") or "", game_id=claims["game_id"])
