"""Manifest specification, schema v1.0 enforcement, and security verification for game modules."""
import json
import os
from pathlib import Path
import re
from typing import Optional, Dict

SUPPORTED_SCHEMA_VERSIONS = {"1.0", "2.0.0"}
SUPPORTED_RUNTIME_TYPES = {"static", "node_builtin", "node_packaged"}
SUPPORTED_TRANSPORTS = {"http", "websocket", "sse"}
SUPPORTED_ROLES = {"teacher", "student"}
RESERVED_IDS = {
    "admin", "api", "system", "vote", "static", "games", "play",
    "login", "logout", "classroom", "data", "module", "modules",
}

ID_REGEX = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")
VERSION_REGEX = re.compile(r"^\d+\.\d+\.\d+(-[a-zA-Z0-9.]+)?$")

PROHIBITED_EXTENSIONS = {
    ".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".ps1",
    ".vbs", ".sh", ".bin", ".msi", ".pif", ".scr", ".jar", ".com",
}

MAX_FILE_COUNT = 1000
MAX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024  # 200MB

class ManifestError(ValueError):
    """Raised when a module manifest violates schema or semantic requirements."""
    pass

class ManifestSecurityError(ManifestError):
    """Raised when a module package contains dangerous files, paths, or unverified code."""
    pass

def _check_safe_relative_file_path(path_str, field_name):
    if not isinstance(path_str, str) or not path_str.strip():
        raise ManifestError(f"'{field_name}' 필드는 비어있지 않은 문자열이어야 합니다.")
    cleaned = path_str.strip().replace("\\", "/")
    if cleaned.startswith("/") or cleaned.startswith("..") or "/../" in cleaned or cleaned.endswith("/.."):
        raise ManifestSecurityError(f"'{field_name}'에 상위 경로 탈출('..')이나 절대 경로는 허용되지 않습니다: {path_str}")
    if ":" in cleaned:
        raise ManifestSecurityError(f"'{field_name}'에 드라이브 문자나 특수 경로는 허용되지 않습니다: {path_str}")
    return cleaned

def _check_safe_endpoint_url_path(path_str, field_name):
    if not isinstance(path_str, str) or not path_str.strip():
        raise ManifestError(f"'{field_name}' 필드는 비어있지 않은 문자열이어야 합니다.")
    cleaned = path_str.strip().replace("\\", "/")
    if ".." in cleaned or "/../" in cleaned or cleaned.endswith("/.."):
        raise ManifestSecurityError(f"'{field_name}'에 상위 경로 탈출('..')은 허용되지 않습니다: {path_str}")
    if ":" in cleaned or cleaned.startswith("//"):
        raise ManifestSecurityError(f"'{field_name}'에 외부 프로토콜, 스키마, 특수 경로는 허용되지 않습니다: {path_str}")
    if not cleaned.startswith("/"):
        cleaned = "/" + cleaned
    return cleaned

def validate_manifest_dict(raw: dict) -> dict:
    """Validates the in-memory manifest dictionary against schema v1.0."""
    if not isinstance(raw, dict):
        raise ManifestError("manifest는 JSON 객체(dict)여야 합니다.")

    # 1. schema_version
    schema_version = str(raw.get("schema_version", ""))
    if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        raise ManifestError(f"지원하지 않는 schema_version입니다: {schema_version} (지원 버전: {SUPPORTED_SCHEMA_VERSIONS})")

    # F5: Strict G1 v2 integration and rejection of resource_packs on v1 manifests
    if schema_version == "2.0.0":
        from packages.contracts.checker import validate_v2_schema, validate_v2_semantics
        from packages.contracts.v2_adapter import adapt_v2_manifest_to_host
        try:
            validate_v2_schema(raw)
            validate_v2_semantics(raw)
        except Exception as exc:
            raise ManifestError(f"G1 계약 v2 스키마/의미론 검증 실패: {exc}") from exc
        raw = adapt_v2_manifest_to_host(raw)

    # 2. id
    module_id = str(raw.get("id", "")).strip()
    if not module_id or not ID_REGEX.match(module_id):
        raise ManifestError(f"모듈 ID 형식이 올바르지 않습니다: '{module_id}'. (영문 소문자, 숫자, 하이픈 3~32자, 시작은 영문소문자/숫자)")
    if module_id in RESERVED_IDS:
        raise ManifestError(f"'{module_id}'는 시스템 예약어이므로 모듈 ID로 사용할 수 없습니다.")

    # 3. name, version, author, description, category
    name = str(raw.get("name", "")).strip()
    if not name or len(name) > 100:
        raise ManifestError("모듈 이름('name')은 1~100자의 문자열이어야 합니다.")

    version = str(raw.get("version", "")).strip()
    if not version or not VERSION_REGEX.match(version):
        raise ManifestError(f"모듈 버전('version')이 유효한 SemVer 형식이 아닙니다: '{version}'")

    author = str(raw.get("author", "")).strip()
    if not author or len(author) > 100:
        raise ManifestError("제작자('author')는 1~100자의 문자열이어야 합니다.")

    description = str(raw.get("description", "")).strip()
    if len(description) > 1000:
        raise ManifestError("설명('description')은 최대 1000자까지 가능합니다.")

    category = str(raw.get("category", "기타")).strip() or "기타"

    # 4. runtime
    runtime = raw.get("runtime")
    if not isinstance(runtime, dict):
        raise ManifestError("'runtime' 필드는 객체여야 합니다.")

    runtime_type = str(runtime.get("type", "")).strip()
    if runtime_type not in SUPPORTED_RUNTIME_TYPES:
        raise ManifestError(f"지원하지 않는 runtime.type입니다: '{runtime_type}' (지원 유형: {SUPPORTED_RUNTIME_TYPES})")

    entry_file = _check_safe_relative_file_path(runtime.get("entry_file", ""), "runtime.entry_file")

    min_node_version = runtime.get("min_node_version")
    if runtime_type in ("node_builtin", "node_packaged"):
        if min_node_version is not None and not isinstance(min_node_version, str):
            raise ManifestError("runtime.min_node_version은 문자열이어야 합니다.")
        bundled = runtime.get("bundled_dependencies")
        if bundled is not True:
            raise ManifestError("오프라인 학교망 호환을 위해 runtime.bundled_dependencies는 반드시 true여야 합니다.")

    managed_state = runtime.get("managed_state")
    if managed_state is not None and (not isinstance(managed_state, str)
            or managed_state != "thinkgrow.local-state/1"
            or runtime_type not in ("node_builtin", "node_packaged")):
        raise ManifestError("runtime.managed_state는 서버 모듈의 thinkgrow.local-state/1만 지원합니다.")

    # 5. endpoints
    endpoints = raw.get("endpoints")
    if not isinstance(endpoints, dict):
        raise ManifestError("'endpoints' 필드는 객체여야 합니다.")

    student_ep = _check_safe_endpoint_url_path(endpoints.get("student", ""), "endpoints.student")

    teacher_ep = endpoints.get("teacher")
    if teacher_ep is not None:
        teacher_ep = _check_safe_endpoint_url_path(teacher_ep, "endpoints.teacher")

    studio_ep = endpoints.get("studio")
    if studio_ep is not None:
        studio_ep = _check_safe_endpoint_url_path(studio_ep, "endpoints.studio")

    health_ep = endpoints.get("health")
    if health_ep is not None:
        health_ep = _check_safe_endpoint_url_path(health_ep, "endpoints.health")
    elif runtime_type in ("node_builtin", "node_packaged"):
        health_ep = "/api/health"

    # 6. transports
    transports = raw.get("transports")
    if not isinstance(transports, list) or not transports:
        raise ManifestError("'transports' 필드는 최소 1개 이상의 전송 방식을 포함하는 리스트여야 합니다.")
    for t in transports:
        if t not in SUPPORTED_TRANSPORTS:
            raise ManifestError(f"지원하지 않는 transport입니다: '{t}' (지원 항목: {SUPPORTED_TRANSPORTS})")

    # 7. permissions
    permissions = raw.get("permissions")
    if not isinstance(permissions, dict):
        raise ManifestError("'permissions' 필드는 객체여야 합니다.")
    scope_required = bool(permissions.get("scope_required", False))
    allowed_roles = permissions.get("allowed_roles")
    if not isinstance(allowed_roles, list) or not allowed_roles:
        raise ManifestError("'permissions.allowed_roles'는 최소 1개 이상의 역할을 포함해야 합니다.")
    for r in allowed_roles:
        if r not in SUPPORTED_ROLES:
            raise ManifestError(f"지원하지 않는 role입니다: '{r}' (지원 항목: {SUPPORTED_ROLES})")

    # 8. storage
    storage = raw.get("storage")
    if not isinstance(storage, dict):
        raise ManifestError("'storage' 필드는 객체여야 합니다.")
    persists_data = bool(storage.get("persists_data", False))
    data_dir = storage.get("data_dir", "data/")
    if data_dir is not None:
        data_dir = _check_safe_relative_file_path(data_dir, "storage.data_dir")
        if not data_dir.endswith("/"):
            data_dir += "/"
    backup_supported = bool(storage.get("backup_supported", False))

    # 9. optional resource_packs (G4 EduWorld contract extension)
    resource_packs = raw.get("resource_packs")
    if resource_packs is not None:
        if not isinstance(resource_packs, dict):
            raise ManifestError("'resource_packs'는 객체여야 합니다.")
        if resource_packs.get("format") != "thinkgrow.resource-pack-manifest/1":
            raise ManifestError("resource_packs.format은 'thinkgrow.resource-pack-manifest/1'이어야 합니다.")
        rights_notice = resource_packs.get("rights_notice")
        if not isinstance(rights_notice, str) or not rights_notice.strip():
            raise ManifestError("resource_packs.rights_notice는 비어있지 않은 문자열이어야 합니다.")
        packs = resource_packs.get("packs")
        if not isinstance(packs, list):
            raise ManifestError("resource_packs.packs는 리스트여야 합니다.")
        from .game_resource_packs import validate_resource_pack_decl
        for p in packs:
            validate_resource_pack_decl(p)

    # Cleaned structured manifest
    return {
        "schema_version": schema_version,
        "id": module_id,
        "name": name,
        "version": version,
        "author": author,
        "description": description,
        "category": category,
        "runtime": {
            "type": runtime_type,
            "entry_file": entry_file,
            "min_node_version": min_node_version,
            "bundled_dependencies": runtime.get("bundled_dependencies", False),
            **({"managed_state": managed_state} if managed_state is not None else {}),
        },
        "endpoints": {
            "student": student_ep,
            "teacher": teacher_ep,
            "studio": studio_ep,
            "health": health_ep,
        },
        "transports": list(transports),
        "permissions": {
            "scope_required": scope_required,
            "allowed_roles": list(allowed_roles),
        },
        "storage": {
            "persists_data": persists_data,
            "data_dir": data_dir,
            "backup_supported": backup_supported,
        },
        **({
            "artifacts": raw.get("artifacts", {}),
            "entrypoints": raw.get("entrypoints", {}),
        } if schema_version in ("2.0", "2.0.0") else {}),
        **({"resource_packs": resource_packs} if resource_packs is not None else {}),
    }

def validate_module_files(module_dir: Path, manifest: dict, is_builtin: bool = False,
                          trusted_keys: Optional[dict] = None):
    """Performs filesystem security scans on an installed module directory."""
    module_dir = Path(module_dir).resolve()
    if not module_dir.is_dir():
        raise ManifestError(f"모듈 디렉터리가 존재하지 않습니다: {module_dir}")

    # Server code cryptographic signature enforcement (Phase 1 contract Section 3.5 & 8.1)
    runtime_type = manifest["runtime"]["type"]
    has_windows_artifact = bool((manifest.get("artifacts") or {}).get("windows_local_server"))
    if runtime_type in ("node_builtin", "node_packaged") and not is_builtin:
        from .game_crypto import verify_package_signature
        is_valid, reason = verify_package_signature(module_dir, trusted_keys=trusted_keys)
        if not is_valid:
            raise ManifestSecurityError(
                f"표준 데스크톱 환경에서는 미서명 서버형 모듈('{manifest['id']}')의 실행이 원천 차단됩니다. "
                f"서버형 코드는 프로젝트 신뢰 공개키로 서명된 Ed25519 서명 검증을 통과해야 합니다: {reason}"
            )

    # A G1 release keeps its executable inside the signed Windows ZIP. Validate
    # that archive in place; installation extracts it to a separate runtime dir.
    if has_windows_artifact:
        if runtime_type not in ("node_builtin", "node_packaged"):
            raise ManifestError("Windows server artifact에는 서버형 runtime이 필요합니다.")
        from .game_artifact_runtime import ServerArtifactError, inspect_windows_server_artifact
        try:
            inspect_windows_server_artifact(module_dir, manifest)
        except ServerArtifactError as exc:
            raise ManifestSecurityError(str(exc)) from exc
    else:
        entry_path = (module_dir / manifest["runtime"]["entry_file"]).resolve()
        try:
            entry_path.relative_to(module_dir)
        except ValueError:
            raise ManifestSecurityError("entry_file이 모듈 루트 디렉터리 외부에 위치합니다.")
        if not entry_path.is_file():
            raise ManifestError(f"진입 파일이 존재하지 않습니다: {manifest['runtime']['entry_file']}")

    # 3. File scan: count, size, prohibited extensions, symlink traversal
    file_count = 0
    total_bytes = 0
    # Resource ZIPs are bounded and verified individually by the resource-pack
    # contract. Do not charge their aggregate archive bytes to the 200 MiB code
    # bundle limit; a release may contain many independently downloadable packs.
    external_resource_archives = {
        pack.get("artifact", {}).get("path")
        for pack in ((manifest.get("resource_packs") or {}).get("packs") or [])
        if isinstance(pack, dict) and isinstance(pack.get("artifact"), dict)
    }

    for root, dirs, files in os.walk(module_dir):
        root_path = Path(root)
        for name in files:
            file_count += 1
            if file_count > MAX_FILE_COUNT:
                raise ManifestSecurityError(f"패키지 내 파일 수가 상한({MAX_FILE_COUNT}개)을 초과했습니다.")

            file_path = root_path / name
            # Check symlink
            if file_path.is_symlink():
                target = file_path.resolve()
                try:
                    target.relative_to(module_dir)
                except ValueError:
                    raise ManifestSecurityError(f"모듈 디렉터리 외부를 가리키는 심볼릭 링크가 감지되었습니다: {name}")

            # Check size
            try:
                size = file_path.stat().st_size
                relative = file_path.relative_to(module_dir).as_posix()
                if relative not in external_resource_archives:
                    total_bytes += size
                    if total_bytes > MAX_UNCOMPRESSED_BYTES:
                        raise ManifestSecurityError(f"압축 해제 총 용량이 상한({MAX_UNCOMPRESSED_BYTES // (1024 * 1024)}MB)을 초과했습니다.")
            except OSError:
                pass

            # Check prohibited binary/script extensions
            ext = file_path.suffix.lower()
            if ext in PROHIBITED_EXTENSIONS:
                raise ManifestSecurityError(f"실행 금지된 확장자 파일('{name}')이 포함되어 있습니다: {ext}")

def load_and_validate_manifest(manifest_path: Path, module_dir: Path = None, is_builtin: bool = False, trusted_keys: Optional[dict] = None) -> dict:
    """Loads manifest.json from disk and validates schema and directory contents."""
    manifest_path = Path(manifest_path).resolve()
    if not manifest_path.is_file():
        raise ManifestError(f"manifest.json을 찾을 수 없습니다: {manifest_path}")

    try:
        content = manifest_path.read_text(encoding="utf-8")
        raw = json.loads(content)
    except json.JSONDecodeError as e:
        raise ManifestError(f"manifest.json JSON 문법 오류: {e}")
    except OSError as e:
        raise ManifestError(f"manifest.json 읽기 오류: {e}")

    validated = validate_manifest_dict(raw)

    target_dir = module_dir if module_dir is not None else manifest_path.parent
    validate_module_files(target_dir, validated, is_builtin=is_builtin, trusted_keys=trusted_keys)

    # G1 entrypoints describe files inside client artifacts. The signed server
    # bundle's own manifest carries the actual HTTP routes used by its runtime.
    if str(raw.get("schema_version", "")) in ("2.0", "2.0.0") and (validated.get("artifacts") or {}).get("windows_local_server"):
        from .game_artifact_runtime import inspect_windows_server_artifact
        try:
            embedded = inspect_windows_server_artifact(target_dir, validated)["embedded_manifest"]
            embedded_validated = validate_manifest_dict(embedded)
        except (ManifestError, OSError, ValueError) as exc:
            raise ManifestSecurityError(f"Windows 서버의 내부 manifest를 검증하지 못했습니다: {exc}") from exc
        if embedded_validated["runtime"]["entry_file"] != validated["runtime"]["entry_file"]:
            raise ManifestSecurityError("G1과 Windows 서버 내부 manifest의 진입 파일이 일치하지 않습니다.")
        validated["endpoints"] = embedded_validated["endpoints"]

    return validated
