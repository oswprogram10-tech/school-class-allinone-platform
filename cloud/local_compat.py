"""Would the installed (school PC) version accept this game package? (plan P5)

The cloud image cannot import ``서버/``, so this module repeats the installed
version's package rules: ``서버/game_installer.inspect_package`` (file limits,
allowed/prohibited extensions, paths, entry file) and
``서버/game_manifest.validate_manifest_dict`` (manifest schema 1.0).
``tests/test_local_compat_parity.py`` keeps the two in step: it compares the
rule tables below with the local ones and runs both checkers on the same
synthetic packages. Change a rule here only together with the local checker.

The verdict is informational. Online review keeps its own rules; this only tells
teachers whether the same ZIP can be installed in the 설치판 as it is.
"""
import io
import json
from pathlib import PurePosixPath
import re
import stat
import zipfile

RULES_VERSION = "local-1"

MAX_ZIP_BYTES = 50 * 1024 * 1024
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
MAX_FILE_COUNT = 1000

# 서버/game_installer.py
PROHIBITED_EXTENSIONS = frozenset({
    ".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".ps1", ".vbs",
    ".sh", ".bin", ".msi", ".pif", ".scr", ".jar",
})
ALLOWED_EXTENSIONS = frozenset({
    ".html", ".css", ".js", ".mjs", ".json", ".png", ".jpg", ".jpeg",
    ".gif", ".svg", ".webp", ".ico", ".mp3", ".wav", ".ogg",
    ".woff", ".woff2", ".ttf", ".glb", ".gltf", ".md", ".txt", ".sig",
})
WINDOWS_DEVICE_NAMES = frozenset({
    "con", "prn", "aux", "nul",
    "com1", "com2", "com3", "com4", "com5", "com6", "com7", "com8", "com9",
    "lpt1", "lpt2", "lpt3", "lpt4", "lpt5", "lpt6", "lpt7", "lpt8", "lpt9",
})

# 서버/game_manifest.py
SUPPORTED_SCHEMA_VERSIONS = frozenset({"1.0"})
SUPPORTED_RUNTIME_TYPES = frozenset({"static", "node_builtin", "node_packaged"})
SUPPORTED_TRANSPORTS = frozenset({"http", "websocket", "sse"})
SUPPORTED_ROLES = frozenset({"teacher", "student"})
RESERVED_IDS = frozenset({
    "admin", "api", "system", "vote", "static", "games", "play",
    "login", "logout", "classroom", "data", "module", "modules",
})
ID_REGEX = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")
VERSION_REGEX = re.compile(r"^\d+\.\d+\.\d+(-[a-zA-Z0-9.]+)?$")


class _Incompatible(ValueError):
    pass


def _safe_package_path(path):
    if not path or path.startswith("/") or "\\" in path:
        raise _Incompatible(f"안전하지 않은 파일 경로 형식입니다: {path}")
    for part in path.split("/"):
        if not part or part in (".", ".."):
            raise _Incompatible(f"경로 순회(Zip Slip) 문자가 감지되었습니다: {path}")
        if ":" in part:
            raise _Incompatible(f"드라이브 문자 또는 콜론이 포함되었습니다: {path}")
        if part.split(".")[0].lower() in WINDOWS_DEVICE_NAMES:
            raise _Incompatible(f"Windows 시스템 예약 파일명입니다: {part}")


def _relative_file(value, field):
    if not isinstance(value, str) or not value.strip():
        raise _Incompatible(f"'{field}' 필드는 비어있지 않은 문자열이어야 합니다.")
    cleaned = value.strip().replace("\\", "/")
    if cleaned.startswith("/") or cleaned.startswith("..") or "/../" in cleaned or cleaned.endswith("/.."):
        raise _Incompatible(f"'{field}'에 상위 경로 탈출('..')이나 절대 경로는 허용되지 않습니다: {value}")
    if ":" in cleaned:
        raise _Incompatible(f"'{field}'에 드라이브 문자나 특수 경로는 허용되지 않습니다: {value}")
    return cleaned


def _endpoint(value, field):
    if not isinstance(value, str) or not value.strip():
        raise _Incompatible(f"'{field}' 필드는 비어있지 않은 문자열이어야 합니다.")
    cleaned = value.strip().replace("\\", "/")
    if ".." in cleaned:
        raise _Incompatible(f"'{field}'에 상위 경로 탈출('..')은 허용되지 않습니다: {value}")
    if ":" in cleaned or cleaned.startswith("//"):
        raise _Incompatible(f"'{field}'에 외부 프로토콜, 스키마, 특수 경로는 허용되지 않습니다: {value}")
    return cleaned


def _manifest(raw):
    """Same checks, in the same order, as ``validate_manifest_dict``; returns runtime facts."""
    if not isinstance(raw, dict):
        raise _Incompatible("manifest는 JSON 객체(dict)여야 합니다.")
    schema_version = str(raw.get("schema_version", ""))
    if schema_version not in SUPPORTED_SCHEMA_VERSIONS:
        raise _Incompatible(f"지원하지 않는 schema_version입니다: {schema_version}")
    module_id = str(raw.get("id", "")).strip()
    if not module_id or not ID_REGEX.match(module_id):
        raise _Incompatible(f"모듈 ID 형식이 올바르지 않습니다: '{module_id}'. (영문 소문자, 숫자, 하이픈 3~32자)")
    if module_id in RESERVED_IDS:
        raise _Incompatible(f"'{module_id}'는 시스템 예약어이므로 모듈 ID로 사용할 수 없습니다.")
    name = str(raw.get("name", "")).strip()
    if not name or len(name) > 100:
        raise _Incompatible("모듈 이름('name')은 1~100자의 문자열이어야 합니다.")
    version = str(raw.get("version", "")).strip()
    if not version or not VERSION_REGEX.match(version):
        raise _Incompatible(f"모듈 버전('version')이 유효한 SemVer 형식이 아닙니다: '{version}'")
    author = str(raw.get("author", "")).strip()
    if not author or len(author) > 100:
        raise _Incompatible("제작자('author')는 1~100자의 문자열이어야 합니다.")
    if len(str(raw.get("description", "")).strip()) > 1000:
        raise _Incompatible("설명('description')은 최대 1000자까지 가능합니다.")
    runtime = raw.get("runtime")
    if not isinstance(runtime, dict):
        raise _Incompatible("'runtime' 필드는 객체여야 합니다.")
    runtime_type = str(runtime.get("type", "")).strip()
    if runtime_type not in SUPPORTED_RUNTIME_TYPES:
        raise _Incompatible(f"지원하지 않는 runtime.type입니다: '{runtime_type}'")
    entry_file = _relative_file(runtime.get("entry_file", ""), "runtime.entry_file")
    if runtime_type != "static":
        min_node = runtime.get("min_node_version")
        if min_node is not None and not isinstance(min_node, str):
            raise _Incompatible("runtime.min_node_version은 문자열이어야 합니다.")
        if runtime.get("bundled_dependencies") is not True:
            raise _Incompatible("오프라인 학교망 호환을 위해 runtime.bundled_dependencies는 반드시 true여야 합니다.")
    endpoints = raw.get("endpoints")
    if not isinstance(endpoints, dict):
        raise _Incompatible("'endpoints' 필드는 객체여야 합니다.")
    _endpoint(endpoints.get("student", ""), "endpoints.student")
    for optional in ("teacher", "studio", "health"):
        if endpoints.get(optional) is not None:
            _endpoint(endpoints.get(optional), f"endpoints.{optional}")
    transports = raw.get("transports")
    if not isinstance(transports, list) or not transports:
        raise _Incompatible("'transports' 필드는 최소 1개 이상의 전송 방식을 포함하는 리스트여야 합니다.")
    for item in transports:
        if item not in SUPPORTED_TRANSPORTS:
            raise _Incompatible(f"지원하지 않는 transport입니다: '{item}'")
    permissions = raw.get("permissions")
    if not isinstance(permissions, dict):
        raise _Incompatible("'permissions' 필드는 객체여야 합니다.")
    roles = permissions.get("allowed_roles")
    if not isinstance(roles, list) or not roles:
        raise _Incompatible("'permissions.allowed_roles'는 최소 1개 이상의 역할을 포함해야 합니다.")
    for role in roles:
        if role not in SUPPORTED_ROLES:
            raise _Incompatible(f"지원하지 않는 role입니다: '{role}'")
    storage = raw.get("storage")
    if not isinstance(storage, dict):
        raise _Incompatible("'storage' 필드는 객체여야 합니다.")
    data_dir = storage.get("data_dir", "data/")
    if data_dir is not None:
        _relative_file(data_dir, "storage.data_dir")
    return runtime_type, entry_file


def check(source):
    """Return ``{"compatible", "reasons", "rules"}`` for a ZIP (bytes) as the 설치판 would judge it.

    Like the local installer this stops at the first problem, so ``reasons`` holds
    at most one entry.
    """
    def verdict(reason=None):
        return {"compatible": reason is None, "reasons": [reason] if reason else [], "rules": RULES_VERSION}

    if not isinstance(source, (bytes, bytearray)):
        return verdict("패키지 원본을 읽을 수 없습니다.")
    names, manifest_data = set(), None
    try:
        if len(source) > MAX_ZIP_BYTES:
            raise _Incompatible(f"패키지 용량이 최대 허용치(50MB)를 초과했습니다: {len(source)} bytes")
        with zipfile.ZipFile(io.BytesIO(source)) as zf:
            infolist = zf.infolist()
            if len(infolist) > MAX_FILE_COUNT:
                raise _Incompatible(f"패키지 내 파일 개수({len(infolist)})가 상한(1,000개)을 초과했습니다.")
            unpacked = 0
            for info in infolist:
                if stat.S_ISLNK(info.external_attr >> 16):
                    raise _Incompatible(f"심볼릭 링크는 보안상 패키지에 포함할 수 없습니다: {info.filename}")
                path = info.filename.replace("\\", "/").rstrip("/")
                if not path:
                    continue
                _safe_package_path(path)
                if info.is_dir():
                    continue
                unpacked += info.file_size
                if unpacked > MAX_UNPACKED_BYTES:
                    raise _Incompatible("압축 해제 용량이 200MB를 초과하여 처리를 중단했습니다 (압축 폭탄 방지).")
                suffix = PurePosixPath(path).suffix.lower()
                if suffix in PROHIBITED_EXTENSIONS:
                    raise _Incompatible(f"실행 금지된 확장자 파일이 포함되어 있습니다: {path}")
                if suffix and suffix not in ALLOWED_EXTENSIONS:
                    raise _Incompatible(f"허용되지 않은 파일 형식입니다 ({suffix}): {path}")
                content = zf.read(info)   # the installer reads every file; a bad CRC fails there too
                names.add(path)
                if path == "manifest.json":
                    try:
                        manifest_data = json.loads(content.decode("utf-8"))
                    except Exception as exc:
                        raise _Incompatible(f"manifest.json 파싱 실패: {exc}")
    except _Incompatible as exc:
        return verdict(str(exc))
    except (zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError, NotImplementedError, EOFError) as exc:
        return verdict(f"ZIP 파일을 읽을 수 없습니다: {exc}")
    if not manifest_data:
        return verdict("패키지 루트에 manifest.json 파일이 없습니다.")
    try:
        runtime_type, entry_file = _manifest(manifest_data)
    except _Incompatible as exc:
        return verdict(f"manifest.json 규격 위반: {exc}")
    if entry_file not in names:
        return verdict(f"선언된 진입 파일({entry_file})이 패키지에 존재하지 않습니다.")
    if runtime_type != "static":
        # The installer needs a project signature for server modules; online sharing is static only.
        return verdict("서버형 모듈은 설치판에서 프로젝트 서명을 확인해야 설치할 수 있습니다.")
    return verdict()
