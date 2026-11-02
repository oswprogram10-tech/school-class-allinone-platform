"""ADC-backed control-plane client. Construction performs no network requests."""
import os
import base64
import json
import re
import time
import threading
from typing import Any, Dict, Optional
from urllib.parse import urlsplit

from .identity import IdentityError

FORBIDDEN_RUNTIME_IAM_ROLES = {
    "roles/owner",
    "roles/editor",
    "roles/secretmanager.secretAccessor",
    "roles/secretmanager.admin",
    "roles/datastore.user",
    "roles/datastore.owner",
    "roles/firebase.admin",
    "roles/firebase.sdkAdminServiceAgent",
    "roles/storage.admin",
    "roles/resourcemanager.organizationAdmin",
    "roles/iam.serviceAccountTokenCreator",
    "roles/run.invoker",
}

MAX_ALLOWED_CPU = 2.0
MAX_ALLOWED_MEMORY_BYTES = 1024 * 1024 * 1024  # 1Gi
MAX_ALLOWED_INSTANCES = 2
MAX_ALLOWED_CONCURRENCY = 80
MAX_ALLOWED_TIMEOUT_SECONDS = 3600


class ServerGameCloudClient:
    HOSTS = {"run.googleapis.com", "cloudbuild.googleapis.com", "cloudresourcemanager.googleapis.com", "compute.googleapis.com"}

    def __init__(self, operator_account):
        self.operator_account = operator_account
        self._http = None

    @classmethod
    def from_environment(cls, project_id):
        if os.environ.get("THINKGROW_SERVER_GAME_CONTROL_PLANE_ENABLED") != "1":
            return None
        account = os.environ.get("THINKGROW_SERVER_GAME_OPERATOR_SA", "")
        if not re.fullmatch(r"[a-z][a-z0-9-]+@" + re.escape(project_id) + r"\.iam\.gserviceaccount\.com", account):
            raise IdentityError("서버형 게임 운영 서비스 계정 설정이 필요합니다.", 503, "SERVER_GAME_OPERATOR_NOT_CONFIGURED")
        return cls(account)

    def request(self, host, path, method="GET", payload=None):
        if host not in self.HOSTS or not path.startswith("/") or "\n" in path:
            raise ValueError("Cloud API destination refused")
        if self._http is None:
            import google.auth
            from google.auth import impersonated_credentials
            from google.auth.transport.requests import AuthorizedSession
            source, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
            credentials = impersonated_credentials.Credentials(
                source_credentials=source, target_principal=self.operator_account,
                target_scopes=["https://www.googleapis.com/auth/cloud-platform"], lifetime=900)
            self._http = AuthorizedSession(credentials)
        response = self._http.request(method, "https://" + host + path, json=payload,
                                      timeout=45, allow_redirects=False)
        if response.status_code >= 300:
            raise IdentityError("클라우드 게임 작업을 완료하지 못했습니다.",
                                404 if response.status_code == 404 else 502, "SERVER_GAME_CLOUD_ERROR")
        return response.json() if response.content else {}

    def optional(self, host, path):
        try:
            return self.request(host, path)
        except IdentityError as error:
            if error.status == 404:
                return None
            raise

    def wait(self, host, name, version="v1", timeout=600):
        if not re.fullmatch(r"[A-Za-z0-9_./-]+", name):
            raise ValueError("Invalid operation name")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            result = self.request(host, "/" + version + "/" + name)
            if result.get("done"):
                if result.get("error"):
                    raise IdentityError("클라우드 게임 작업이 실패했습니다.", 502, "SERVER_GAME_OPERATION_FAILED")
                return result.get("response", {})
            time.sleep(2)
        raise IdentityError("클라우드 게임 작업을 확인 중입니다. 작업 기록을 확인해 주세요.", 504, "SERVER_GAME_OPERATION_TIMEOUT")


_TOKENS = {}
_TOKEN_LOCK = threading.Lock()


def runtime_identity_token(audience):
    """Token stays on the gateway side; browser and game code never receive ADC."""
    from google.auth.transport.requests import Request
    from google.oauth2.id_token import fetch_id_token
    with _TOKEN_LOCK:
        cached = _TOKENS.get(audience)
        if cached and cached[1] > time.time():
            return cached[0]
        token = fetch_id_token(Request(), audience)
        payload = token.split(".")[1]
        expiration = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))["exp"]
        if len(_TOKENS) > 100:
            _TOKENS.clear()
        _TOKENS[audience] = (token, min(expiration - 60, time.time() + 2700))
        return token


def v2_service(knative):
    """Translate the operator's Knative descriptor into the Cloud Run v2 schema."""
    source = knative["spec"]["template"]
    spec, annotations = source["spec"], source["metadata"]["annotations"]
    try:
        network_interfaces = json.loads(annotations["run.googleapis.com/network-interfaces"])
    except (KeyError, TypeError, json.JSONDecodeError) as error:
        raise IdentityError("Direct VPC egress 네트워크 설정이 없습니다.", 500, "RUNTIME_CONFIGURATION_INVALID") from error
    if (not isinstance(network_interfaces, list) or len(network_interfaces) != 1
            or not isinstance(network_interfaces[0], dict)
            or not network_interfaces[0].get("network")
            or not network_interfaces[0].get("subnetwork")
            or network_interfaces[0].get("tags") != "thinkgrow-untrusted-game"
            or annotations.get("run.googleapis.com/vpc-access-egress") != "all-traffic"):
        raise IdentityError("Direct VPC egress 격리 설정이 올바르지 않습니다.", 500, "RUNTIME_CONFIGURATION_INVALID")
    return {
        "description": "Thinkgrow isolated server game",
        "labels": {"thinkgrow-managed-by": "operator", "thinkgrow-runtime": "isolated-server-game"},
        # Internal ingress would also require the existing API service to be attached to
        # this VPC. IAM remains the network-independent invocation boundary.
        "ingress": "INGRESS_TRAFFIC_ALL", "invokerIamDisabled": False,
        "template": {
            "serviceAccount": spec["serviceAccountName"],
            "executionEnvironment": "EXECUTION_ENVIRONMENT_GEN2",
            "timeout": str(spec["timeoutSeconds"]) + "s",
            "maxInstanceRequestConcurrency": spec["containerConcurrency"],
            "scaling": {"minInstanceCount": 0, "maxInstanceCount": int(annotations["autoscaling.knative.dev/maxScale"])},
            "vpcAccess": {
                "networkInterfaces": [{
                    "network": network_interfaces[0]["network"],
                    "subnetwork": network_interfaces[0]["subnetwork"],
                    "tags": ["thinkgrow-untrusted-game"],
                }],
                "egress": "ALL_TRAFFIC",
            },
            "containers": spec["containers"],
        },
    }


def _parse_memory_bytes(mem: str) -> int:
    mem = str(mem).strip()
    if mem.endswith("Gi"):
        return int(float(mem[:-2]) * 1024 * 1024 * 1024)
    if mem.endswith("Mi"):
        return int(float(mem[:-2]) * 1024 * 1024)
    if mem.endswith("Ki"):
        return int(float(mem[:-2]) * 1024)
    return int(mem)


def verify_server_game_isolation_config(knative_dict: Dict[str, Any], *, client: Any = None, project_id: Optional[str] = None) -> Dict[str, Any]:
    """Pre-flight check of isolated runtime configuration before deployment (Fail-closed)."""
    v2_spec = v2_service(knative_dict)
    template = v2_spec.get("template", {})

    # 1. Verify runtime service account naming convention
    sa = template.get("serviceAccount", "")
    if not sa or not re.fullmatch(r"tg-game-runtime@[a-z0-9-]+\.iam\.gserviceaccount\.com", sa):
        raise IdentityError(
            f"서버형 게임 런타임 서비스 계정('{sa}')이 허용된 격리 계정 형식이 아닙니다.",
            403, "INVALID_RUNTIME_SERVICE_ACCOUNT"
        )

    # 2. Verify Direct VPC egress and isolation tags
    vpc_access = template.get("vpcAccess", {})
    if vpc_access.get("egress") != "ALL_TRAFFIC":
        raise IdentityError("Direct VPC egress가 ALL_TRAFFIC으로 설정되지 않았습니다.", 403, "VPC_EGRESS_NOT_ISOLATED")
    interfaces = vpc_access.get("networkInterfaces", [])
    if not interfaces or "thinkgrow-untrusted-game" not in interfaces[0].get("tags", []):
        raise IdentityError("격리 태그(thinkgrow-untrusted-game)가 Direct VPC 설정에 없습니다.", 403, "VPC_TAG_MISSING")

    # 3. Verify Resource Limits
    containers = template.get("containers", [])
    if not containers:
        raise IdentityError("컨테이너 사양이 비어 있습니다.", 400, "INVALID_CONTAINER_SPEC")
    resources = containers[0].get("resources", {}).get("limits", {})

    cpu_str = str(resources.get("cpu", "1.0"))
    try:
        cpu = float(cpu_str)
        if cpu > MAX_ALLOWED_CPU or cpu <= 0:
            raise ValueError()
    except Exception:
        raise IdentityError(f"CPU 한도({cpu_str})가 플랫폼 허용 기준(최대 {MAX_ALLOWED_CPU})을 초과합니다.", 400, "CPU_LIMIT_EXCEEDED")

    mem_str = str(resources.get("memory", "512Mi"))
    try:
        mem_bytes = _parse_memory_bytes(mem_str)
        if mem_bytes > MAX_ALLOWED_MEMORY_BYTES or mem_bytes <= 0:
            raise ValueError()
    except Exception:
        raise IdentityError(f"메모리 한도({mem_str})가 플랫폼 허용 기준(최대 1Gi)을 초과합니다.", 400, "MEMORY_LIMIT_EXCEEDED")

    scaling = template.get("scaling", {})
    max_scale = int(scaling.get("maxInstanceCount", 2))
    if max_scale > MAX_ALLOWED_INSTANCES or max_scale <= 0:
        raise IdentityError(f"최대 인스턴스 수({max_scale})가 플랫폼 허용 기준(최대 {MAX_ALLOWED_INSTANCES})을 초과합니다.", 400, "SCALE_LIMIT_EXCEEDED")

    concurrency = int(template.get("maxInstanceRequestConcurrency", 80))
    if concurrency > MAX_ALLOWED_CONCURRENCY or concurrency <= 0:
        raise IdentityError(f"동시 요청 수({concurrency})가 플랫폼 허용 기준(최대 {MAX_ALLOWED_CONCURRENCY})을 초과합니다.", 400, "CONCURRENCY_LIMIT_EXCEEDED")

    timeout_str = template.get("timeout", "300s").rstrip("s")
    if int(timeout_str) > MAX_ALLOWED_TIMEOUT_SECONDS:
        raise IdentityError(f"요청 제한시간({timeout_str}s)이 플랫폼 허용 기준(최대 {MAX_ALLOWED_TIMEOUT_SECONDS}s)을 초과합니다.", 400, "TIMEOUT_LIMIT_EXCEEDED")

    # 4. Live GCP IAM Checks (if client available)
    live_checks = {
        "iam_roles_verified": False,
        "mode": "synthetic_mock",
        "scope": "direct_project_policy",
        "inherited_org_folder_iam_verified": False
    }

    if client:
        project = project_id or sa.split("@")[1].split(".")[0]
        try:
            iam_policy = client.request("cloudresourcemanager.googleapis.com", f"/v1/projects/{project}:getIamPolicy", "POST")
            sa_member = f"serviceAccount:{sa}"
            for binding in iam_policy.get("bindings", []):
                role = binding.get("role", "")
                if any(member in {"allUsers", "allAuthenticatedUsers"} for member in binding.get("members", [])):
                    raise IdentityError("프로젝트의 공개 IAM 바인딩으로 격리 경계를 확인할 수 없습니다.",
                                        403, "PROJECT_PUBLIC_BINDING_FORBIDDEN")
                if sa_member in binding.get("members", []):
                    raise IdentityError(
                        f"서버형 게임 런타임 서비스 계정에 금지된 GCP 역할('{role}')이 부여되어 있습니다.",
                        403, "EXCESSIVE_IAM_ROLE"
                    )
            live_checks["iam_roles_verified"] = True
            live_checks["mode"] = "live_gcp"
        except IdentityError:
            raise
        except Exception as e:
            # If cloud client was provided but inspection call failed, fail-closed
            raise IdentityError(f"GCP IAM 권한 사전 점검 중 오류가 발생했습니다: {e}", 502, "IAM_PREFLIGHT_FAILED")

    return {
        "valid": True,
        "service_account": sa,
        "vpc_access": vpc_access,
        "resources": {
            "cpu": cpu_str,
            "memory": mem_str,
            "max_instances": max_scale,
            "concurrency": concurrency,
        },
        "live_checks": live_checks,
    }


def verify_cloud_run_invoker_iam(policy: Dict[str, Any], allowed_invoker_sa: str) -> None:
    """Verify that Cloud Run service does NOT allow unauthenticated allUsers invocation."""
    for binding in policy.get("bindings", []):
        if binding.get("role") == "roles/run.invoker":
            members = binding.get("members", [])
            if "allUsers" in members or "allAuthenticatedUsers" in members:
                raise IdentityError("Cloud Run 서비스에 allUsers 호출 권한이 허용되어 있습니다.", 403, "PUBLIC_INVOCATION_FORBIDDEN")
            for member in members:
                if member != f"serviceAccount:{allowed_invoker_sa}":
                    raise IdentityError(f"허용되지 않은 호출자 계정('{member}')이 바인딩되어 있습니다.", 403, "UNAPPROVED_INVOKER_MEMBER")


def ready_service(service, expected_image, expected_account):
    condition = service.get("terminalCondition") or {}
    containers = (service.get("template") or {}).get("containers") or []
    parsed = urlsplit(service.get("uri", ""))
    if (service.get("reconciling") or condition.get("state") != "CONDITION_SUCCEEDED"
            or not service.get("latestReadyRevision") or not containers or containers[0].get("image") != expected_image
            or (service.get("template") or {}).get("serviceAccount") != expected_account
            or service.get("ingress") != "INGRESS_TRAFFIC_ALL" or service.get("invokerIamDisabled", False) is not False
            or parsed.scheme != "https" or not (parsed.hostname or "").endswith(".run.app")
            or parsed.username or parsed.password or parsed.port or parsed.path not in {"", "/"} or parsed.query or parsed.fragment):
        raise IdentityError("실제 게임 서비스의 이미지·격리 설정·준비 상태를 확인할 수 없습니다.", 502, "RUNTIME_NOT_READY")
    return service["uri"].rstrip("/")


def runtime_state_exchange(origin, payload, token_provider):
    """Bounded control-plane call to one IAM-protected, approved Cloud Run origin."""
    parsed = urlsplit(origin)
    if (parsed.scheme != "https" or not (parsed.hostname or "").endswith(".run.app")
            or parsed.path or parsed.query or parsed.fragment or parsed.port or parsed.username or parsed.password):
        raise IdentityError("검증된 회차 서버 주소가 아닙니다.", 503, "RUNTIME_NOT_READY")
    raw = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
    if len(raw) > 144 * 1024:
        raise IdentityError("회차 상태 요청이 너무 큽니다.", 413, "CHECKPOINT_TOO_LARGE")
    import urllib.request
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    request = urllib.request.Request(origin + "/__thinkgrow_runtime/state", data=raw, method="POST",
        headers={"Content-Type": "application/json", "Accept-Encoding": "identity",
                 "X-Serverless-Authorization": "Bearer " + token_provider(origin)})
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=4) as response:
        if response.headers.get("Content-Encoding", "identity") != "identity":
            raise IdentityError("회차 상태 인코딩을 확인할 수 없습니다.", 502, "CHECKPOINT_RESPONSE_INVALID")
        data = response.read(144 * 1024 + 1)
    if len(data) > 144 * 1024:
        raise IdentityError("회차 상태 응답이 너무 큽니다.", 413, "CHECKPOINT_TOO_LARGE")
    value = json.loads(data)
    if not isinstance(value, dict):
        raise IdentityError("회차 상태 응답을 확인할 수 없습니다.", 502, "CHECKPOINT_RESPONSE_INVALID")
    return value
