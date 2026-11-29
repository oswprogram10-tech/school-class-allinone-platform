"""ADC-backed control-plane client. Construction performs no network requests."""
import os
import base64
import json
import re
import time
import threading
from urllib.parse import urlsplit

from .identity import IdentityError


class ServerGameCloudClient:
    HOSTS = {"run.googleapis.com", "cloudbuild.googleapis.com"}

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
        """Poll a long-running operation. Not for regional Cloud Build builds (the global operations URL is 404): read builds/{id} instead."""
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
            # cpu-throttling=true in the Knative descriptor is cpuIdle in v2; Cloud Run returns it explicitly.
            "containers": [{**container, "resources": {**(container.get("resources") or {}), "cpuIdle": True}}
                           for container in spec["containers"]],
        },
    }


def _cpu_amount(value):
    text = str(value or "").strip()
    try:
        return float(text[:-1]) / 1000 if text.endswith("m") else float(text)
    except ValueError:
        return None


def _last_segment(value):
    return str(value or "").rstrip("/").rsplit("/", 1)[-1]


def _comparable_template(template):
    """Reduce a v2 service template to the isolation and resource fields, in the form Cloud Run returns them.

    Cloud Run omits zero values (minInstanceCount 0), writes cpu as "1" for "1.0", and may return the
    network and subnetwork as full resource names, so a literal comparison would reject a correct service.
    """
    template = template or {}
    scaling = template.get("scaling") or {}
    vpc = template.get("vpcAccess") or {}
    interfaces = [{"network": _last_segment(item.get("network")), "subnetwork": _last_segment(item.get("subnetwork")),
                   "tags": sorted(item.get("tags") or [])} for item in vpc.get("networkInterfaces") or []]
    containers = template.get("containers") or [{}]
    resources = containers[0].get("resources") or {}
    limits = resources.get("limits") or {}
    return {
        "executionEnvironment": template.get("executionEnvironment"),
        "timeout": template.get("timeout"),
        "maxInstanceRequestConcurrency": int(template.get("maxInstanceRequestConcurrency") or 0),
        "scaling": (int(scaling.get("minInstanceCount") or 0), int(scaling.get("maxInstanceCount") or 0)),
        "vpcAccess": (interfaces, vpc.get("egress")),
        "cpu": _cpu_amount(limits.get("cpu")),
        "memory": str(limits.get("memory") or ""),
        "cpuIdle": bool(resources.get("cpuIdle")),
    }


def runtime_template_matches(actual_template, expected_template):
    return _comparable_template(actual_template) == _comparable_template(expected_template)


def ready_service(service, expected_image, expected_account):
    condition = service.get("terminalCondition") or {}
    containers = (service.get("template") or {}).get("containers") or []
    parsed = urlsplit(service.get("uri", ""))
    if (service.get("reconciling") or condition.get("state") != "CONDITION_SUCCEEDED"
            or not service.get("latestReadyRevision") or not containers or containers[0].get("image") != expected_image
            or (service.get("template") or {}).get("serviceAccount") != expected_account
            # Cloud Run omits false booleans, so a missing invokerIamDisabled means the IAM check is on.
            or service.get("ingress") != "INGRESS_TRAFFIC_ALL" or service.get("invokerIamDisabled", False) is not False
            or parsed.scheme != "https" or not (parsed.hostname or "").endswith(".run.app")
            or parsed.username or parsed.password or parsed.port or parsed.path not in {"", "/"} or parsed.query or parsed.fragment):
        raise IdentityError("실제 게임 서비스의 이미지·격리 설정·준비 상태를 확인할 수 없습니다.", 502, "RUNTIME_NOT_READY")
    return service["uri"].rstrip("/")
