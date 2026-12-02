"""Inspection and static security verification for uploaded server-type game modules.

Enforces strict isolation boundaries:
1. Strict manifest schema validation (engine whitelist, command whitelist, ports, lockfile).
2. Defense against Zip-Slip, symlinks, zip bombs, and prohibited binary files.
3. Secret and credential leak scanning in archive contents.
4. Resource limit caps (CPU, memory, timeout, concurrency, instances).
5. Immutable content hashing and quarantine classification.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import math
import os
import re
import stat
import zipfile
from typing import Any, Dict, List, Optional, Set, Tuple

from .identity import IdentityError
from .game_package import _content_digest

def validate_hashed_requirements(requirements):
    logical = re.sub(r'\\\r?\n', ' ', requirements)
    for line in logical.splitlines():
        line = line.strip()
        if line and not line.startswith('#') and not re.fullmatch(
                r'[A-Za-z0-9_.-]+(?:\[[A-Za-z0-9_,.-]+\])?==[A-Za-z0-9_.+!-]+(?:\s+--hash=sha256:[a-f0-9]{64})+', line):
            raise IdentityError('Python 의존성은 정확한 버전과 SHA-256 해시로 고정해 주세요.', 400, 'HASHED_REQUIREMENTS_REQUIRED')


# ------------------------------------------------------------------------------
# Whitelists and Constraints
# ------------------------------------------------------------------------------
SUPPORTED_SERVER_SCHEMA_VERSIONS = {"1.0"}
SUPPORTED_SERVER_RUNTIMES = {"server", "container", "node_server", "python_server"}
ALLOWED_SERVER_ENGINES = {"node:20", "node:22", "python:3.11", "python:3.12"}
ALLOWED_ENGINES = ALLOWED_SERVER_ENGINES

ALLOWED_TRANSPORTS = {"http", "https", "websocket", "wss", "sse"}
ALLOWED_ROLES = {"teacher", "student"}

# Contract v1 (GAME-V1). Realtime transports may hold one request open for up to an hour.
REALTIME_TRANSPORTS = {"websocket", "wss", "sse"}
MAX_TIMEOUT_SECONDS = 300
MAX_REALTIME_TIMEOUT_SECONDS = 3600
# A game that uses SSE stays at 300 s. Cloud Run's front end does not pass a closed page (or the
# gateway ending a stream) on to the game, so an SSE request lives until this timeout and keeps the
# instance running (2026-11-30 rehearsal). WebSocket closes do reach the game, so WebSocket-only
# games keep the hour. The gateway also ends each event stream after 5 minutes.
MAX_SSE_TIMEOUT_SECONDS = 300
MAX_CONCURRENCY = 250
# What the game server receives as the player's name. "display_name" also needs an
# operator-submitted package (enforced at approval, not here).
ALLOWED_IDENTITY_MODES = ("alias", "display_name")
# Iframe capabilities a manifest may request. Booleans only; the gateway maps each key
# to a fixed sandbox token, so no manifest text ever reaches an HTML attribute.
UI_PERMISSION_KEYS = ("modals", "pointer_lock", "fullscreen", "downloads")
# Asset packs (GAME-V5): public, content-addressed files that the launch page fetches for
# the game. The manifest names packs by id and version only; the bucket address comes
# from the operator's cloud/asset_packs.json, never from the manifest.
ASSET_PACK_ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]{1,40}")
ASSET_PACK_VERSION_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,32}")
MAX_ASSET_PACKS = 4
# Content sharing (GAME-S2): the kinds of content the game may share between teachers.
# Same rule as cloud/game_content_shares.KIND_RE.
CONTENT_SHARING_KIND_PATTERN = re.compile(r"[a-z][a-z0-9_]{1,30}")
MAX_CONTENT_SHARING_KINDS = 4

MAX_SERVER_PACKAGE_BYTES = 16 * 1024 * 1024      # Base64 JSON stays below Cloud Run's HTTP/1 request limit.
MAX_PACKAGE_SIZE_BYTES = MAX_SERVER_PACKAGE_BYTES
MAX_SERVER_FILE_COUNT = 500                      # 500 files
MAX_PACKAGE_FILES = MAX_SERVER_FILE_COUNT
MAX_SERVER_UNPACKED_BYTES = 100 * 1024 * 1024    # 100MB
MAX_UNPACKED_SIZE_BYTES = MAX_SERVER_UNPACKED_BYTES
MAX_ZIP_BOMB_RATIO = 10.0                        # 10x compression ratio cap
MAX_ENTRYPOINT_TOKENS = 10

PROHIBITED_EXTENSIONS = {
    ".exe", ".dll", ".so", ".dylib", ".bin", ".msi", ".scr", ".pif",
    ".bat", ".cmd", ".ps1", ".vbs", ".sh", ".bash", ".csh", ".zsh",
    ".jar", ".class", ".pyc", ".pyo", ".pyd", ".elf"
}

WINDOWS_DEVICE_NAMES = {
    "con", "prn", "aux", "nul",
    "com1", "com2", "com3", "com4", "com5", "com6", "com7", "com8", "com9",
    "lpt1", "lpt2", "lpt3", "lpt4", "lpt5", "lpt6", "lpt7", "lpt8", "lpt9",
}

RESERVED_MODULE_IDS = {
    "admin", "api", "system", "vote", "static", "games", "play",
    "login", "logout", "classroom", "data", "module", "modules",
    "internal", "health", "metrics", "engine", "engines", "quarantine"
}

MODULE_ID_REGEX = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")
SEMVER_REGEX = re.compile(r"^\d+\.\d+\.\d+(-[a-zA-Z0-9.]+)?$")

# Whitelist entrypoint command patterns (arbitrary shell strings are strictly prohibited)
NODE_ENTRY_PATTERNS = [
    re.compile(r"^node\s+[a-zA-Z0-9_./-]+\.js$"),
    re.compile(r"^npm\s+start$"),
]
PYTHON_ENTRY_PATTERNS = [
    re.compile(r"^python3?\s+-m\s+[a-zA-Z0-9_.]+$"),
    re.compile(r"^python3?\s+[a-zA-Z0-9_./-]+\.py$"),
    re.compile(r"^(?:uvicorn|gunicorn)\s+[a-zA-Z0-9_.:-]+(?:\s+.*)?$"),
]

SHELL_METACHRACTERS = set("&|;><$`\\\r\n\0(){}[]")

# Credential scanning regexes
SECRET_SCAN_PATTERNS = [
    ("OPENAI_API_KEY", re.compile(r"sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}")),
    ("PRIVATE_KEY", re.compile(r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----")),
    ("AWS_ACCESS_KEY", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("GOOGLE_SERVICE_ACCOUNT", re.compile(r'"type"\s*:\s*"service_account"|"private_key"\s*:\s*"-----BEGIN')),
]

SENSITIVE_FILENAMES = {
    ".env", ".env.local", ".env.production", ".env.development",
    "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", ".npmrc", ".netrc", ".pypirc", ".git-credentials",
    "credentials.json", "serviceaccountkey.json", "service-account.json"
}


# ------------------------------------------------------------------------------
# Resource Limit Parsers
# ------------------------------------------------------------------------------
def _parse_cpu_limit(cpu_val: Any) -> Tuple[bool, str, Optional[str]]:
    """This second-generation runtime profile uses one CPU."""
    if cpu_val is None:
        return True, "1.0", None
    val_str = str(cpu_val).strip()
    if not val_str:
        return True, "1.0", None
    try:
        if val_str.endswith("m"):
            millicores = float(val_str[:-1])
            cores = millicores / 1000.0
        else:
            cores = float(val_str)
        if not math.isfinite(cores) or cores != 1.0:
            return False, val_str, "현재 격리 실행 프로필은 CPU 1.0(1000m)을 사용합니다."
        return True, "1.0", None
    except (ValueError, TypeError):
        return False, val_str, f"유효하지 않은 CPU 형식입니다: '{val_str}'"


def _parse_memory_limit(mem_val: Any) -> Tuple[bool, str, Optional[str]]:
    """Parse and validate Memory limit. Max 1Gi (1024Mi), Min 128Mi."""
    if mem_val is None:
        return True, "512Mi", None
    val_str = str(mem_val).strip()
    if not val_str:
        return True, "512Mi", None
    match = re.match(r"^([1-9][0-9]*)(Mi|Gi|M|G)$", val_str)
    if not match:
        return False, val_str, f"유효하지 않은 메모리 형식입니다: '{val_str}' (예: 512Mi, 1Gi)"
    num = int(match.group(1))
    unit = match.group(2)
    mib = num * 1024 if unit in {"Gi", "G"} else num
    if mib < 512:
        return False, val_str, f"메모리 한도({val_str})는 최소 512Mi 이상이어야 합니다."
    if mib > 1024:
        return False, val_str, f"메모리 한도({val_str})는 최대 1Gi(1024Mi)를 초과할 수 없습니다."
    return True, val_str, None


def _safe_int_bound(val: Any, default: int, min_val: int, max_val: int, label: str) -> Tuple[bool, int, Optional[str]]:
    """Safely convert and range-check an integer."""
    if val is None:
        return True, default, None
    if isinstance(val, bool) or (isinstance(val, float) and not val.is_integer()):
        return False, default, f"{label} 값은 정수여야 합니다."
    try:
        val_int = int(val)
    except (ValueError, TypeError):
        return False, default, f"{label} 값은 유효한 정수여야 합니다: '{val}'"
    if val_int < min_val:
        return False, val_int, f"{label} 값({val_int})은 최소 {min_val} 이상이어야 합니다."
    if val_int > max_val:
        return False, val_int, f"{label} 값({val_int})은 최대 {max_val}을 초과할 수 없습니다."
    return True, val_int, None


# ------------------------------------------------------------------------------
# Manifest Validator
# ------------------------------------------------------------------------------
def validate_server_manifest(manifest: Any, archive_files: Optional[Set[str]] = None) -> Tuple[bool, List[str], List[str]]:
    """Validate server-type game module manifest against strict security rules.

    Returns:
        (is_valid: bool, reasons: List[str], warnings: List[str])
    """
    reasons: List[str] = []
    warnings: List[str] = []

    if not isinstance(manifest, dict):
        return False, ["manifest.json은 JSON 객체여야 합니다."], warnings

    # 1. schema_version
    schema_version = str(manifest.get("schema_version") or manifest.get("manifest_version") or "").strip()
    if schema_version and schema_version not in SUPPORTED_SERVER_SCHEMA_VERSIONS:
        reasons.append(f"지원하지 않는 schema_version입니다: {schema_version} (지원 버전: {SUPPORTED_SERVER_SCHEMA_VERSIONS})")

    # 2. id
    module_id = str(manifest.get("id") or "").strip()
    if not module_id or not MODULE_ID_REGEX.match(module_id):
        reasons.append(f"모듈 ID 형식이 올바르지 않습니다: '{module_id}'. (영문 소문자/숫자로 시작, 2~32자 영문소문자·숫자·하이픈·밑줄)")
    if module_id in RESERVED_MODULE_IDS:
        reasons.append(f"'{module_id}'는 시스템 예약어이므로 모듈 ID로 사용할 수 없습니다.")

    # 3. name, version, author, description, category
    name = str(manifest.get("name") or "").strip()
    if not name or len(name) > 100:
        reasons.append("모듈 이름('name')은 1~100자의 문자열이어야 합니다.")

    version = str(manifest.get("version") or "").strip()
    if not version or not SEMVER_REGEX.match(version):
        reasons.append(f"모듈 버전('version')이 유효한 SemVer 형식이 아닙니다: '{version}'")

    author = str(manifest.get("author") or "").strip()
    if author and len(author) > 100:
        reasons.append("제작자('author')는 100자 이하의 문자열이어야 합니다.")

    description = str(manifest.get("description") or "").strip()
    if len(description) > 1000:
        reasons.append("설명('description')은 최대 1000자까지 허용됩니다.")

    # 4. runtime specification
    runtime = manifest.get("runtime")
    if not isinstance(runtime, dict):
        reasons.append("'runtime' 필드는 JSON 객체여야 합니다.")
    else:
        runtime_type = str(runtime.get("type") or "").strip()
        if runtime_type not in SUPPORTED_SERVER_RUNTIMES:
            reasons.append(f"지원하지 않는 서버 런타임 유형입니다: '{runtime_type}' (지원 유형: {SUPPORTED_SERVER_RUNTIMES})")

        engine = str(runtime.get("engine") or "").strip()
        if not engine:
            reasons.append("서버 런타임 엔진('runtime.engine')이 필요합니다.")
        elif engine not in ALLOWED_SERVER_ENGINES:
            reasons.append(f"지원되지 않는 런타임 엔진입니다: '{engine}' (지원 엔진: {sorted(list(ALLOWED_SERVER_ENGINES))})")

        entrypoint = str(runtime.get("entrypoint") or "").strip()
        if not entrypoint:
            reasons.append("서버 진입 명령('runtime.entrypoint')이 필요합니다.")
        else:
            # Reject shell metacharacters in entrypoint
            if any(c in SHELL_METACHRACTERS for c in entrypoint):
                reasons.append(f"실행 명령에 위험한 셸 메타문자(&, |, ;, >, <, $, `, 개행 등)를 포함할 수 없습니다: '{entrypoint}'")

            tokens = entrypoint.split()
            if len(tokens) > MAX_ENTRYPOINT_TOKENS:
                reasons.append(f"진입점 명령어가 너무 깁니다 (최대 {MAX_ENTRYPOINT_TOKENS}개 토큰 허용).")

            # Validate entrypoint command against engine whitelist
            if engine.startswith("node:"):
                if not any(pattern.match(entrypoint) for pattern in NODE_ENTRY_PATTERNS):
                    reasons.append(f"Node 엔진 실행 명령은 'node <파일.js>' 또는 'npm start' 형식이어야 합니다: '{entrypoint}'")
            elif engine.startswith("python:"):
                if not any(pattern.match(entrypoint) for pattern in PYTHON_ENTRY_PATTERNS):
                    reasons.append(f"Python 엔진 실행 명령은 'python -m <모듈>' 또는 'python <파일.py>' 형식이어야 합니다: '{entrypoint}'")

        # Lockfile check
        lockfile_decl = str(manifest.get("lockfile") or "").strip()
        valid_node_locks = {"package-lock.json", "npm-shrinkwrap.json"}
        valid_python_locks = {"requirements.txt"}

        if archive_files is not None:
            if engine.startswith("node:"):
                has_lock = any(lf in archive_files for lf in valid_node_locks) or (lockfile_decl in archive_files and lockfile_decl in valid_node_locks)
                if not has_lock:
                    reasons.append("의존성 버전 고정을 위한 'package-lock.json' 또는 'npm-shrinkwrap.json'이 패키지에 포함되어야 합니다.")
            elif engine.startswith("python:"):
                has_lock = any(lf in archive_files for lf in valid_python_locks) or (lockfile_decl in archive_files and lockfile_decl in valid_python_locks)
                if not has_lock:
                    reasons.append("의존성 버전 고정을 위한 해시가 고정된 'requirements.txt'가 패키지에 포함되어야 합니다.")
        else:
            if not lockfile_decl:
                reasons.append("manifest.json에 의존성 락파일('lockfile') 정의가 필요합니다.")
            elif engine.startswith("node:") and lockfile_decl not in valid_node_locks:
                reasons.append(f"Node 엔진에는 {valid_node_locks} 중 하나의 lockfile이 지정되어야 합니다.")
            elif engine.startswith("python:") and lockfile_decl not in valid_python_locks:
                reasons.append(f"Python 엔진에는 {valid_python_locks} 중 하나의 lockfile이 지정되어야 합니다.")

        # Internal port
        port_raw = runtime.get("port", 8080)
        port_ok, port_num, port_err = _safe_int_bound(port_raw, 8080, 1024, 65535, "포트('runtime.port')")
        if not port_ok:
            reasons.append(port_err or "포트 범위 오류 (1024~65535)")

        # Health path
        health_path = str(runtime.get("health_path") or "/api/health").strip()
        if not health_path.startswith("/") or ".." in health_path or ":" in health_path:
            reasons.append("상태 확인 경로('runtime.health_path')는 '/'로 시작하는 안전한 내부 URL이어야 합니다.")

    # 5. endpoints (optional in manifest, checked if present)
    endpoints = manifest.get("endpoints")
    if endpoints is not None:
        if not isinstance(endpoints, dict):
            reasons.append("'endpoints' 필드는 JSON 객체여야 합니다.")
        else:
            for ep_name, ep_val in endpoints.items():
                if ep_val is not None:
                    ep_str = str(ep_val).strip()
                    if not ep_str.startswith("/") or ".." in ep_str or ":" in ep_str:
                        reasons.append(f"엔드포인트 '{ep_name}'는 '/'로 시작하는 안전한 상대 URL이어야 합니다.")

    # 6. transports
    transports = manifest.get("transports", ["http"])
    timeout_cap = _timeout_cap(transports)
    if not isinstance(transports, list) or not transports:
        reasons.append("'transports' 필드는 최소 1개 이상의 통신 방식을 포함해야 합니다.")
    else:
        for t in transports:
            if str(t).lower() not in ALLOWED_TRANSPORTS:
                reasons.append(f"지원하지 않는 전송 방식입니다: '{t}' (허용: {ALLOWED_TRANSPORTS})")

    # 7. permissions & egress
    permissions = manifest.get("permissions")
    if permissions is not None:
        if not isinstance(permissions, dict):
            reasons.append("'permissions' 필드는 JSON 객체여야 합니다.")
        else:
            network_egress = str(permissions.get("network_egress") or "none").strip().lower()
            if network_egress not in {"none", "restricted"}:
                reasons.append(f"네트워크 외부 접근 권한('permissions.network_egress')은 'none' 또는 'restricted'만 허용됩니다: '{network_egress}'")
            allowed_roles = permissions.get("allowed_roles", ["teacher", "student"])
            if not isinstance(allowed_roles, list) or not allowed_roles:
                reasons.append("'permissions.allowed_roles'는 최소 1개 이상의 역할을 포함해야 합니다.")
            else:
                for r in allowed_roles:
                    if str(r) not in ALLOWED_ROLES:
                        reasons.append(f"지원하지 않는 역할입니다: '{r}' (허용: {ALLOWED_ROLES})")
            if "identity" in permissions and permissions.get("identity") not in ALLOWED_IDENTITY_MODES:
                reasons.append("신원 권한('permissions.identity')은 'alias' 또는 'display_name'만 허용됩니다.")
            # GAME-S2: kinds of content the game may share between teachers.
            if "content_sharing" in permissions:
                reasons.extend(content_sharing_reasons(permissions.get("content_sharing")))

    # 7-1. iframe capabilities (contract v1)
    if "ui" in manifest:
        ui = manifest.get("ui")
        if not isinstance(ui, dict):
            reasons.append("'ui' 필드는 JSON 객체여야 합니다.")
        else:
            for key, value in ui.items():
                if key not in UI_PERMISSION_KEYS:
                    reasons.append(f"지원하지 않는 화면 권한입니다: 'ui.{str(key)[:40]}' (허용: {', '.join(UI_PERMISSION_KEYS)})")
                elif not isinstance(value, bool):
                    reasons.append(f"화면 권한 'ui.{key}' 값은 true 또는 false여야 합니다.")

    # 7-2. asset packs (GAME-V5). Shape only here; approval checks the server setting.
    if "asset_packs" in manifest:
        reasons.extend(asset_pack_reasons(manifest.get("asset_packs")))

    # 8. resource limits
    resources = manifest.get("resources")
    if resources is not None:
        if not isinstance(resources, dict):
            reasons.append("'resources' 필드는 JSON 객체여야 합니다.")
        else:
            cpu_ok, _, cpu_err = _parse_cpu_limit(resources.get("cpu"))
            if not cpu_ok:
                reasons.append(cpu_err or "CPU 한도 오류")

            mem_ok, _, mem_err = _parse_memory_limit(resources.get("memory"))
            if not mem_ok:
                reasons.append(mem_err or "메모리 한도 오류")

            to_ok, _, to_err = _safe_int_bound(resources.get("timeout_seconds"), 300, 1, timeout_cap, "타임아웃('resources.timeout_seconds')")
            if not to_ok:
                reasons.append(to_err or f"타임아웃 한도 초과 (최대 {timeout_cap}초)")

            conc_ok, _, conc_err = _safe_int_bound(resources.get("max_concurrency"), 80, 1, MAX_CONCURRENCY, "동시성('resources.max_concurrency')")
            if not conc_ok:
                reasons.append(conc_err or f"동시성 한도 초과 (최대 {MAX_CONCURRENCY})")

            inst_ok, _, inst_err = _safe_int_bound(resources.get("max_instances"), 1, 1, 2, "인스턴스 수('resources.max_instances')")
            if not inst_ok:
                reasons.append(inst_err or "인스턴스 수 한도 초과 (최대 2개)")

    return len(reasons) == 0, reasons, warnings


def _timeout_cap(transports: Any) -> int:
    names = {str(t).lower() for t in transports} if isinstance(transports, list) else set()
    if "sse" in names:
        return MAX_SSE_TIMEOUT_SECONDS
    if names & REALTIME_TRANSPORTS:
        return MAX_REALTIME_TIMEOUT_SECONDS
    return MAX_TIMEOUT_SECONDS


def deploy_timeout_seconds(manifest: Any) -> int:
    """The Cloud Run request timeout for an approved manifest, capped by today's rule, so a
    submission approved under an older, higher cap is still deployed within it."""
    manifest = manifest if isinstance(manifest, dict) else {}
    resources = manifest.get("resources") if isinstance(manifest.get("resources"), dict) else {}
    cap = _timeout_cap(manifest.get("transports", ["http"]))
    try:
        value = int(resources.get("timeout_seconds") or MAX_TIMEOUT_SECONDS)
    except (TypeError, ValueError):
        value = MAX_TIMEOUT_SECONDS
    return max(1, min(value, cap))


def normalize_identity(value: Any) -> str:
    """Approved identity mode; anything unknown falls back to the alias."""
    return value if value in ALLOWED_IDENTITY_MODES else "alias"


def normalize_ui(value: Any) -> Dict[str, bool]:
    """All four iframe capabilities, true only for an explicit boolean true."""
    source = value if isinstance(value, dict) else {}
    return {key: source.get(key) is True for key in UI_PERMISSION_KEYS}


def content_sharing_reasons(value: Any) -> List[str]:
    """Problems with ``permissions.content_sharing`` (GAME-S2). None or [] means "not used"."""
    if value is None:
        return []
    if not isinstance(value, list):
        return ["자료 나눔 권한('permissions.content_sharing')은 자료 종류 문자열의 배열이어야 합니다."]
    if len(value) > MAX_CONTENT_SHARING_KINDS:
        return [f"자료 나눔 권한('permissions.content_sharing')은 최대 {MAX_CONTENT_SHARING_KINDS}종류까지 적을 수 있습니다."]
    reasons: List[str] = []
    seen: Set[str] = set()
    for index, kind in enumerate(value):
        if not isinstance(kind, str) or CONTENT_SHARING_KIND_PATTERN.fullmatch(kind) is None:
            reasons.append(f"'permissions.content_sharing[{index}]'은 영문 소문자로 시작하고 영문 소문자·숫자·밑줄로 된 2~31자여야 합니다.")
        elif kind in seen:
            reasons.append(f"자료 종류 '{kind}'가 두 번 적혀 있습니다.")
        else:
            seen.add(kind)
    return reasons


def normalize_content_sharing(value: Any) -> List[str]:
    """Valid kind list only; anything malformed (or absent) yields an empty list."""
    if content_sharing_reasons(value) or not value:
        return []
    return list(value)


def is_asset_pack_id(value: Any) -> bool:
    return isinstance(value, str) and ASSET_PACK_ID_PATTERN.fullmatch(value) is not None


def is_asset_pack_version(value: Any) -> bool:
    # A version made only of dots would turn into "." or ".." inside the pack.json path.
    return (isinstance(value, str) and ASSET_PACK_VERSION_PATTERN.fullmatch(value) is not None
            and value.strip(".") != "")


def asset_pack_reasons(value: Any) -> List[str]:
    """Problems with a manifest's ``asset_packs`` value (an empty list means none)."""
    if value is None:
        return []
    if not isinstance(value, list):
        return ["'asset_packs' 필드는 배열이어야 합니다."]
    if len(value) > MAX_ASSET_PACKS:
        return [f"자료 묶음('asset_packs')은 최대 {MAX_ASSET_PACKS}개까지 쓸 수 있습니다."]
    reasons: List[str] = []
    seen: Set[str] = set()
    for index, item in enumerate(value):
        label = f"asset_packs[{index}]"
        if not isinstance(item, dict):
            reasons.append(f"'{label}' 항목은 {{\"id\", \"version\"}} 객체여야 합니다.")
            continue
        extra = sorted(str(key)[:40] for key in item if key not in ("id", "version"))
        if extra:
            reasons.append(f"'{label}'에 지원하지 않는 키가 있습니다: {', '.join(extra)} (허용: id, version)")
        pack_id, version = item.get("id"), item.get("version")
        if not is_asset_pack_id(pack_id):
            reasons.append(f"'{label}.id'는 영문 소문자·숫자·하이픈으로 된 2~41자여야 합니다.")
        elif pack_id in seen:
            reasons.append(f"자료 묶음 '{pack_id}'가 두 번 적혀 있습니다.")
        else:
            seen.add(pack_id)
        if not is_asset_pack_version(version):
            reasons.append(f"'{label}.version'은 영문·숫자·점·밑줄·하이픈으로 된 1~32자여야 합니다.")
    return reasons


def normalize_asset_packs(value: Any) -> List[Dict[str, str]]:
    """Valid ``[{id, version}]`` entries only; anything malformed yields an empty list."""
    if asset_pack_reasons(value) or not value:
        return []
    return [{"id": item["id"], "version": item["version"]} for item in value]


def parse_asset_pack_config(data: Any) -> Dict[str, Dict[str, Any]]:
    """Validated ``{pack id: {"base": ..., "versions": (...)}}``.

    A pack whose id, base or versions break the rules is left out, so a bad entry
    never stops the server; it simply cannot be approved or fetched.
    """
    result: Dict[str, Dict[str, Any]] = {}
    if not isinstance(data, dict):
        return result
    for pack_id, entry in data.items():
        if not is_asset_pack_id(pack_id) or not isinstance(entry, dict):
            continue
        base, versions = entry.get("base"), entry.get("versions")
        if not isinstance(base, str) or ASSET_PACK_BASE_PATTERN.fullmatch(base) is None:
            continue
        if not isinstance(versions, list) or not versions or not all(is_asset_pack_version(v) for v in versions):
            continue
        result[pack_id] = {"base": base, "versions": tuple(versions)}
    return result


# Only the public Cloud Storage host, one bucket, no trailing slash, query or fragment.
ASSET_PACK_BASE_PATTERN = re.compile(r"https://storage\.googleapis\.com/[a-z0-9][a-z0-9._-]{1,61}[a-z0-9]")
ASSET_PACK_CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "asset_packs.json")
_ASSET_PACK_CONFIG: Optional[Dict[str, Dict[str, Any]]] = None


def load_asset_pack_config() -> Dict[str, Dict[str, Any]]:
    """cloud/asset_packs.json, read once per process. A missing or broken file means no packs."""
    global _ASSET_PACK_CONFIG
    if _ASSET_PACK_CONFIG is None:
        try:
            with open(ASSET_PACK_CONFIG_PATH, encoding="utf-8") as handle:
                _ASSET_PACK_CONFIG = parse_asset_pack_config(json.load(handle))
        except (OSError, ValueError):
            _ASSET_PACK_CONFIG = {}
    return _ASSET_PACK_CONFIG


def normalize_server_manifest(manifest: Dict[str, Any]) -> Dict[str, Any]:
    """Return clean, sanitized manifest data.

    ``permissions.identity`` and ``ui`` appear only when the manifest declares them, so
    a manifest from before contract v1 normalizes to exactly the same document.
    """
    runtime = manifest.get("runtime") or {}
    resources = manifest.get("resources") or {}
    permissions = manifest.get("permissions") or {}
    endpoints = manifest.get("endpoints") or {}
    storage = manifest.get("storage") or {}

    _, cpu_val, _ = _parse_cpu_limit(resources.get("cpu"))
    _, mem_val, _ = _parse_memory_limit(resources.get("memory"))
    _, to_val, _ = _safe_int_bound(resources.get("timeout_seconds"), 300, 1, _timeout_cap(manifest.get("transports", ["http"])), "")
    _, conc_val, _ = _safe_int_bound(resources.get("max_concurrency"), 80, 1, MAX_CONCURRENCY, "")
    _, inst_val, _ = _safe_int_bound(resources.get("max_instances"), 1, 1, 2, "")
    _, port_val, _ = _safe_int_bound(runtime.get("port"), 8080, 1024, 65535, "")

    normalized = {
        "manifest_version": "1.0",
        "id": str(manifest.get("id") or "").strip(),
        "name": str(manifest.get("name") or "").strip(),
        "version": str(manifest.get("version") or "").strip(),
        "author": str(manifest.get("author") or "").strip(),
        "category": str(manifest.get("category") or "학습 게임").strip() or "학습 게임",
        "description": str(manifest.get("description") or "").strip(),
        "runtime": {
            "type": str(runtime.get("type") or "server").strip(),
            "engine": str(runtime.get("engine") or "node:20").strip(),
            "entrypoint": str(runtime.get("entrypoint") or "").strip(),
            "port": port_val,
            "health_path": str(runtime.get("health_path") or "/api/health").strip(),
        },
        "endpoints": {
            "student": str(endpoints.get("student") or "/").strip(),
            "teacher": str(endpoints.get("teacher") or "/").strip() if endpoints.get("teacher") else None,
            "health": str(runtime.get("health_path") or "/api/health").strip(),
        },
        "transports": [str(t).lower() for t in manifest.get("transports", ["http"])],
        "permissions": {
            "scope_required": True,
            "allowed_roles": [str(r) for r in permissions.get("allowed_roles", ["teacher", "student"])],
            "network_egress": str(permissions.get("network_egress") or "none").strip().lower(),
        },
        "resources": {
            "cpu": cpu_val,
            "memory": mem_val,
            "timeout_seconds": to_val,
            "max_concurrency": conc_val,
            "max_instances": inst_val,
        },
        "storage": {
            "persists_data": bool(storage.get("persists_data", False)),
            "backup_supported": bool(storage.get("backup_supported", False)),
        },
    }
    if "identity" in permissions:
        normalized["permissions"]["identity"] = normalize_identity(permissions.get("identity"))
    # Absent or empty means "no content sharing" and leaves the document (and its hash) as before.
    content_sharing = normalize_content_sharing(permissions.get("content_sharing"))
    if content_sharing:
        normalized["permissions"]["content_sharing"] = content_sharing
    if "ui" in manifest:
        normalized["ui"] = normalize_ui(manifest.get("ui"))
    # Absent or empty means "no asset packs" and leaves the document (and its hash) as before.
    asset_packs = normalize_asset_packs(manifest.get("asset_packs"))
    if asset_packs:
        normalized["asset_packs"] = asset_packs
    return normalized


# ------------------------------------------------------------------------------
# Archive Static Inspection & Quarantine
# ------------------------------------------------------------------------------
def inspect_server_package(payload_or_bytes: Any) -> Dict[str, Any]:
    """Inspect and quarantine a server-type game package."""
    reasons: List[str] = []
    warnings: List[str] = []

    if isinstance(payload_or_bytes, (bytes, bytearray)):
        source_bytes = bytes(payload_or_bytes)
    elif isinstance(payload_or_bytes, dict) and "package_base64" in payload_or_bytes:
        try:
            source_bytes = base64.b64decode(payload_or_bytes["package_base64"])
        except Exception as exc:
            raise IdentityError("올바른 Base64 패키지가 아닙니다.", 400, "INVALID_PACKAGE") from exc
    else:
        raise IdentityError("올바른 패키지 데이터(바이트 또는 package_base64)가 필요합니다.", 400, "INVALID_REQUEST")

    # Compressed size check
    if len(source_bytes) > MAX_SERVER_PACKAGE_BYTES:
        raise IdentityError(
            f"서버형 패키지 용량({len(source_bytes)} bytes)이 최대 허용치(16MiB)를 초과했습니다.",
            413, "PACKAGE_TOO_LARGE"
        )

    file_count = 0
    total_unpacked_size = 0
    archive_files: Set[str] = set()
    manifest_raw: Optional[Dict[str, Any]] = None
    manifest_validated: Optional[Dict[str, Any]] = None
    requirements_bytes = None

    try:
        with zipfile.ZipFile(io.BytesIO(source_bytes)) as archive:
            infolist = archive.infolist()
            if len(infolist) > MAX_SERVER_FILE_COUNT:
                raise IdentityError(
                    f"파일 개수({len(infolist)}개)가 서버형 패키지 최대 허용치({MAX_SERVER_FILE_COUNT}개)를 초과했습니다.",
                    400, "FILE_COUNT_EXCEEDED"
                )

            for info in infolist:
                norm_path = info.filename.replace("\\", "/").rstrip("/")
                if not norm_path:
                    continue
                if (not info.is_dir() and norm_path.casefold() in {name.casefold() for name in archive_files}) or "\0" in norm_path:
                    raise IdentityError("중복되거나 모호한 패키지 파일 경로입니다.", 400, "DUPLICATE_ARCHIVE_PATH")

                # 1. Zip-Slip Defense
                parts = norm_path.split("/")
                if any(p in {".", ".."} or ":" in p or p.startswith("/") for p in parts) or norm_path.startswith("/"):
                    raise IdentityError(
                        f"경로 순회(Zip-Slip) 문자가 감지되었습니다: {norm_path}",
                        400, "ZIP_SLIP_DETECTED"
                    )

                # 2. Windows reserved device names
                for part in parts:
                    base_name = part.split(".")[0].lower()
                    if base_name in WINDOWS_DEVICE_NAMES:
                        raise IdentityError(f"예약된 장치 파일명입니다: {part}", 400, "RESERVED_DEVICE_NAME")

                # 3. Symlink / Unsupported entry defense
                mode = info.external_attr >> 16
                if stat.S_ISLNK(mode) or (info.flag_bits & 1):
                    raise IdentityError(
                        f"심볼릭 링크 또는 암호화된 파일은 허용되지 않습니다: {norm_path}",
                        400, "SYMLINK_REJECTED"
                    )

                if info.is_dir():
                    continue

                file_count += 1
                total_unpacked_size += info.file_size
                archive_files.add(norm_path)

                # 4. Unpacked size limit
                if total_unpacked_size > MAX_SERVER_UNPACKED_BYTES:
                    raise IdentityError(
                        f"압축 해제 총 용량이 허용치({MAX_SERVER_UNPACKED_BYTES // (1024 * 1024)}MB)를 초과했습니다.",
                        400, "UNPACKED_SIZE_EXCEEDED"
                    )

                # 5. Sensitive filenames
                filename_lower = parts[-1].lower()
                if filename_lower in SENSITIVE_FILENAMES or filename_lower.startswith(".env.") or filename_lower.endswith(".pem") or filename_lower.endswith(".key"):
                    reasons.append(f"민감 파일 또는 비밀 정보 자격 증명 파일이 포함되어 있습니다: {norm_path}")

                # 6. Prohibited binaries
                suffix = "." + parts[-1].split(".")[-1].lower() if "." in parts[-1] else ""
                if suffix in PROHIBITED_EXTENSIONS:
                    reasons.append(f"금지된 바이너리/실행 파일 확장자입니다: {norm_path}")

                # Read and check content for manifest and secrets
                file_bytes = archive.read(info)

                if norm_path == "requirements.txt":
                    requirements_bytes = file_bytes
                if norm_path == "manifest.json":
                    try:
                        manifest_raw = json.loads(file_bytes.decode("utf-8"))
                    except Exception:
                        reasons.append("manifest.json 파일이 올바른 JSON 형식이 아닙니다.")

                # The archive's total expanded-byte cap bounds this scan; large/renamed files are not exempt.
                if file_bytes:
                    try:
                        text_sample = file_bytes.decode("utf-8", errors="ignore")
                        for secret_label, secret_re in SECRET_SCAN_PATTERNS:
                            if secret_re.search(text_sample):
                                reasons.append(f"잠재적 비밀키/자격증명이 감지되었습니다 ({secret_label}): {norm_path}")
                                break
                    except Exception:
                        pass

            # 7. Zip bomb ratio defense
            if len(source_bytes) > 0 and (total_unpacked_size / len(source_bytes)) > MAX_ZIP_BOMB_RATIO and total_unpacked_size > 10 * 1024 * 1024:
                raise IdentityError(
                    f"비정상적인 압축률(압축 해제 비율 {total_unpacked_size / len(source_bytes):.1f}배)이 감지되었습니다 (ZIP 폭탄 방어).",
                    400, "ZIP_BOMB_DETECTED"
                )

    except zipfile.BadZipFile as exc:
        raise IdentityError("손상되었거나 유효하지 않은 ZIP 아카이브입니다.", 400, "BAD_ZIP_FILE") from exc

    # Manifest presence check
    if not manifest_raw:
        reasons.append("manifest.json 파일이 누락되었습니다.")
    else:
        m_valid, m_reasons, m_warnings = validate_server_manifest(manifest_raw, archive_files)
        if not m_valid:
            reasons.extend(m_reasons)
        warnings.extend(m_warnings)
        if m_valid and str(manifest_raw.get('runtime', {}).get('engine', '')).startswith('python:'):
            try:
                if requirements_bytes is None: raise ValueError('requirements.txt')
                validate_hashed_requirements(requirements_bytes.decode('utf-8'))
            except (IdentityError, UnicodeDecodeError, ValueError):
                reasons.append('Python 패키지는 정확한 버전과 SHA-256 해시를 지정한 requirements.txt가 필요합니다.')
                m_valid = False
        if m_valid:
            manifest_validated = normalize_server_manifest(manifest_raw)

    package_hash = hashlib.sha256(source_bytes).hexdigest()

    # Canonical content digest
    try:
        with zipfile.ZipFile(io.BytesIO(source_bytes)) as archive:
            items = []
            for info in archive.infolist():
                if info.is_dir():
                    continue
                p = info.filename.replace("\\", "/").rstrip("/")
                if p and p != "package.sig":
                    items.append((p.encode("utf-8"), archive.read(info)))
            content_hash = _content_digest(items).hex()
    except Exception:
        content_hash = package_hash

    is_valid = len(reasons) == 0

    return {
        "valid": is_valid,
        "status": "quarantined_verified" if is_valid else "quarantined_rejected",
        "reasons": reasons,
        "warnings": warnings,
        "file_count": file_count,
        "package_bytes": len(source_bytes),
        "unpacked_bytes": total_unpacked_size,
        "package_hash": package_hash,
        "content_hash": content_hash,
        "manifest": manifest_validated or manifest_raw,
        "archive_files": sorted(list(archive_files))[:200],
        "_source_bytes": source_bytes,
    }
