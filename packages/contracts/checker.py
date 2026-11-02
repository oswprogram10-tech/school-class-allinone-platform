"""Fail-closed validation shared by game-module developer tools."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys
from typing import Any
from urllib.parse import urlsplit
import zipfile
import unicodedata

from jsonschema import Draft202012Validator, FormatChecker
from .native_module import validate_native_module

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from 서버.game_crypto import TRUSTED_SIGNING_KEYS, compute_package_digest, verify_package_signature
from 서버.game_manifest import load_and_validate_manifest, ManifestError
from packages.contracts.v1_adapter import adapt_v1_manifest

SCHEMA_PATH = ROOT / "packages" / "contracts" / "game-module-v2.schema.json"
LOCK_PATH = ROOT / "packages" / "contracts" / "release-lock.json"
INSTALLED_DIR = ROOT / "서버" / "installed_modules"
MAX_ARCHIVE_FILES = 1000
MAX_ARCHIVE_BYTES = 200 * 1024 * 1024
MAX_PACK_FILES = 800
MAX_PACK_UNPACKED_BYTES = 32 * 1024 * 1024  # 32 MiB
MAX_PACK_ARCHIVE_BYTES = 50 * 1024 * 1024   # 50 MiB
ALLOWED_RESOURCE_PACK_EXTENSIONS = {".glb", ".png", ".jpg", ".jpeg", ".webp", ".json"}
FORBIDDEN_PACKAGE_DIRS = {".git", "node_modules", "__pycache__"}
STATIC_FORBIDDEN_EXTENSIONS = {
    ".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".ps1", ".vbs",
    ".sh", ".bin", ".msi", ".pif", ".scr", ".jar", ".com",
}


class ModuleCheckError(ValueError):
    pass


def read_json(path: Path) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ModuleCheckError(f"JSON을 읽을 수 없습니다: {path}: {exc}") from exc


def load_v2_schema() -> dict[str, Any]:
    schema = read_json(SCHEMA_PATH)
    Draft202012Validator.check_schema(schema)
    return schema


def validate_v2_schema(manifest: dict[str, Any], schema: dict[str, Any] | None = None) -> None:
    validator = Draft202012Validator(schema or load_v2_schema(), format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(manifest), key=lambda error: tuple(str(part) for part in error.absolute_path))
    if errors:
        details = []
        for error in errors[:20]:
            location = "/".join(str(part) for part in error.absolute_path) or "<root>"
            details.append(f"{location}: {error.message}")
        if len(errors) > 20:
            details.append(f"외 {len(errors) - 20}개 오류")
        raise ModuleCheckError("v2 계약 위반: " + "; ".join(details))


def safe_relative_path(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 240:
        raise ModuleCheckError(f"{field}는 1~240자의 상대 경로여야 합니다.")
    if value.startswith("/") or "\\" in value or ":" in value or "\x00" in value:
        raise ModuleCheckError(f"{field}에 절대 경로·역슬래시·드라이브 경로가 있습니다: {value!r}")
    if re.search(r"%(?:2e|2f|5c)", value, re.IGNORECASE):
        raise ModuleCheckError(f"{field}에 인코딩된 경로 구분 또는 상위 경로가 있습니다: {value!r}")
    parts = value.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ModuleCheckError(f"{field}에 비정상 경로 요소가 있습니다: {value!r}")
    if unicodedata.normalize("NFC", value) != value:
        raise ModuleCheckError(f"{field}는 Unicode NFC 형식이어야 합니다.")
    reserved = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}
    for part in parts:
        if part.endswith((".", " ")) or part.split(".", 1)[0].upper() in reserved:
            raise ModuleCheckError(f"{field}에 Windows 예약 경로 요소가 있습니다: {part!r}")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        raise ModuleCheckError(f"{field}에 제어 문자가 있습니다.")
    return value


def _regular_files(root: Path, excluded_root_files: set[str]) -> list[tuple[bytes, int, bytes]]:
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ModuleCheckError(f"모듈 경로가 디렉터리가 아닙니다: {root}")
    rows: list[tuple[bytes, int, bytes]] = []
    for current, dirs, files in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        dirs.sort()
        for name in list(dirs):
            path = current_path / name
            if path.is_symlink():
                raise ModuleCheckError(f"디렉터리 심볼릭 링크는 허용되지 않습니다: {path.relative_to(root)}")
            if name.casefold() in FORBIDDEN_PACKAGE_DIRS:
                raise ModuleCheckError(f"개발·캐시 디렉터리는 패키지에 포함할 수 없습니다: {path.relative_to(root)}")
        files.sort()
        for name in files:
            path = current_path / name
            relative = path.relative_to(root).as_posix()
            if relative in excluded_root_files:
                continue
            try:
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode):
                    raise ModuleCheckError(f"일반 파일이 아닌 항목은 허용되지 않습니다: {relative}")
                content = path.read_bytes()
            except OSError as exc:
                raise ModuleCheckError(f"파일을 읽을 수 없습니다 ({relative}): {exc}") from exc
            rows.append((relative.encode("utf-8"), len(content), hashlib.sha256(content).digest()))
    return rows


def compute_content_sha256(module_dir: Path) -> str:
    """Hash payload files; manifest and package signature are separately bound by package.sig."""
    rows = _regular_files(Path(module_dir), {"manifest.json", "package.sig"})
    digest = hashlib.sha256(b"think-grow-game-content-v2\0")
    for relative, size, content_hash in sorted(rows, key=lambda item: item[0]):
        digest.update(len(relative).to_bytes(4, "big"))
        digest.update(relative)
        digest.update(size.to_bytes(8, "big"))
        digest.update(content_hash)
    return digest.hexdigest()


def _archive_names(archive_path: Path, *, static_client: bool) -> set[str]:
    try:
        with zipfile.ZipFile(archive_path) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_ARCHIVE_FILES:
                raise ModuleCheckError(f"아카이브 파일 수가 {MAX_ARCHIVE_FILES}개를 초과합니다: {archive_path}")
            total_bytes = 0
            names: set[str] = set()
            folded: set[str] = set()
            for info in infos:
                raw = info.filename.rstrip("/")
                if not raw:
                    continue
                name = safe_relative_path(raw, "archive path")
                mode = info.external_attr >> 16
                if stat.S_ISLNK(mode):
                    raise ModuleCheckError(f"아카이브에 심볼릭 링크가 있습니다: {name}")
                if info.is_dir():
                    continue
                if name.casefold() in folded:
                    raise ModuleCheckError(f"대소문자만 다른 중복 경로는 허용되지 않습니다: {name}")
                folded.add(name.casefold())
                total_bytes += info.file_size
                if total_bytes > MAX_ARCHIVE_BYTES:
                    raise ModuleCheckError(f"압축 해제 총 용량이 {MAX_ARCHIVE_BYTES}바이트를 초과합니다.")
                if static_client and Path(name).suffix.lower() in STATIC_FORBIDDEN_EXTENSIONS:
                    raise ModuleCheckError(f"정적 클라이언트 아카이브에 실행 파일이 있습니다: {name}")
                names.add(name)
            damaged = archive.testzip()
            if damaged:
                raise ModuleCheckError(f"아카이브 CRC 오류: {damaged}")
            return names
    except (OSError, RuntimeError, ValueError, zipfile.BadZipFile) as exc:
        raise ModuleCheckError(f"유효한 ZIP 아카이브가 아닙니다: {archive_path}: {exc}") from exc


def _validate_native_modules(archive_path: Path, archive_names: set[str], declarations: Any) -> None:
    if not isinstance(declarations, list):
        raise ModuleCheckError("windows_local_server.native_modules는 배열이어야 합니다.")
    actual = {name for name in archive_names if Path(name).suffix.casefold() == ".node"}
    declared: dict[str, dict[str, Any]] = {}
    folded: set[str] = set()
    for item in declarations:
        if not isinstance(item, dict):
            raise ModuleCheckError("네이티브 모듈 선언은 객체여야 합니다.")
        path = safe_relative_path(item.get("path"), "windows_local_server.native_modules.path")
        if path.casefold() in folded:
            raise ModuleCheckError("네이티브 모듈 경로가 중복 선언되었습니다.")
        folded.add(path.casefold())
        if path not in archive_names:
            raise ModuleCheckError("네이티브 모듈이 Windows 서버 ZIP에 없습니다: " + path)
        declared[path] = item
    if set(declared) != actual:
        raise ModuleCheckError("Windows 서버 ZIP의 .node 파일과 명시적 native_modules 선언이 일치하지 않습니다.")
    if not declared:
        return
    try:
        with zipfile.ZipFile(archive_path) as archive:
            infos = {info.filename.rstrip("/"): info for info in archive.infolist() if not info.is_dir()}
            for path, item in declared.items():
                validate_native_module(archive.read(infos[path]), item)
    except (KeyError, OSError, RuntimeError, ValueError, zipfile.BadZipFile) as exc:
        raise ModuleCheckError("Windows 네이티브 모듈 검증 실패: " + str(exc)) from exc


def compute_resource_pack_content_sha256(files: list[dict[str, Any]]) -> str:
    """Canonical digest of file metadata within a resource pack."""
    sorted_files = sorted(
        [{"bytes": f["bytes"], "path": f["path"], "sha256": f["sha256"]} for f in files],
        key=lambda item: item["path"]
    )
    return hashlib.sha256(
        json.dumps(sorted_files, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _inspect_resource_pack_archive(archive_path: Path) -> dict[str, dict[str, Any]]:
    """Strictly validates a resource pack ZIP archive, enforcing no-executable and bounded size invariants."""
    archive_path = Path(archive_path)
    if not archive_path.is_file():
        raise ModuleCheckError(f"자원팩 아카이브가 없습니다: {archive_path}")
    if archive_path.stat().st_size > MAX_PACK_ARCHIVE_BYTES:
        raise ModuleCheckError(f"자원팩 압축 용량이 {MAX_PACK_ARCHIVE_BYTES}바이트를 초과합니다: {archive_path.stat().st_size}")
    try:
        with zipfile.ZipFile(archive_path) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_PACK_FILES:
                raise ModuleCheckError(f"자원팩 파일 수가 {MAX_PACK_FILES}개를 초과합니다: {len(infos)}")

            # PASS 1: Strict metadata check BEFORE ANY DATA READ (R6)
            total_declared = 0
            folded: set[str] = set()
            valid_infos = []

            for info in infos:
                raw = info.filename.rstrip("/")
                if not raw:
                    continue
                if unicodedata.normalize("NFC", raw) != raw:
                    raise ModuleCheckError(f"자원팩 경로가 정규화된 Unicode NFC 형식이 아닙니다: {raw}")
                if any(part.endswith(".") or part.endswith(" ") for part in raw.split("/")):
                    raise ModuleCheckError(f"자원팩 경로에 후행 점 또는 공백이 포함되었습니다: {raw}")

                name = safe_relative_path(raw, "pack file path")
                if not name.startswith("assets/"):
                    raise ModuleCheckError(f"자원팩 파일은 assets/ 디렉터리 내에 있어야 합니다: {name}")

                mode = info.external_attr >> 16
                if stat.S_ISLNK(mode) or ((mode & 0o170000) == 0o120000):
                    raise ModuleCheckError(f"자원팩에 심볼릭 링크가 있습니다: {name}")
                if info.flag_bits & 0x1:
                    raise ModuleCheckError(f"자원팩에 암호화된 파일은 허용되지 않습니다: {name}")
                if info.is_dir():
                    continue
                if name.casefold() in folded:
                    raise ModuleCheckError(f"자원팩에 대소문자만 다른 중복 경로가 있습니다: {name}")
                folded.add(name.casefold())

                if info.file_size < 0 or info.file_size > MAX_PACK_UNPACKED_BYTES:
                    raise ModuleCheckError(f"자원팩 개별 파일 크기가 상한을 초과합니다: {name}")

                total_declared += info.file_size
                if total_declared > MAX_PACK_UNPACKED_BYTES:
                    raise ModuleCheckError(f"자원팩 압축 해제 총 용량이 {MAX_PACK_UNPACKED_BYTES}바이트를 초과합니다: {total_declared}")

                suffix = Path(name).suffix.lower()
                if suffix not in ALLOWED_RESOURCE_PACK_EXTENSIONS:
                    raise ModuleCheckError(f"자원팩에 허용되지 않은 파일 형식/실행 코드가 포함되었습니다: {name}")

                valid_infos.append((info, name))

            # PASS 2: Streaming decompression with byte budget
            results: dict[str, dict[str, Any]] = {}
            total_actual_bytes = 0

            for info, name in valid_infos:
                file_hasher = hashlib.sha256()
                file_bytes_read = 0
                with archive.open(info) as stream:
                    while True:
                        chunk = stream.read(65536)
                        if not chunk:
                            break
                        file_bytes_read += len(chunk)
                        total_actual_bytes += len(chunk)
                        if file_bytes_read > info.file_size:
                            raise ModuleCheckError(f"압축 해제 크기가 선언된 크기를 초과했습니다: {name}")
                        if total_actual_bytes > MAX_PACK_UNPACKED_BYTES:
                            raise ModuleCheckError(f"압축 해제 총 용량이 상한을 초과했습니다: {total_actual_bytes}")
                        file_hasher.update(chunk)

                if file_bytes_read != info.file_size:
                    raise ModuleCheckError(f"파일 크기 불일치: {name} (선언 {info.file_size}, 실제 {file_bytes_read})")
                results[name] = {"bytes": file_bytes_read, "sha256": file_hasher.hexdigest()}

            damaged = archive.testzip()
            if damaged:
                raise ModuleCheckError(f"자원팩 아카이브 CRC 오류: {damaged}")
            return results
    except (OSError, RuntimeError, ValueError, zipfile.BadZipFile) as exc:
        raise ModuleCheckError(f"유효한 자원팩 ZIP 아카이브가 아닙니다: {archive_path}: {exc}") from exc


def _check_artifact(module_dir: Path, artifact: dict[str, Any], field: str) -> Path:
    relative = safe_relative_path(artifact["path"], f"{field}.path")
    root = Path(module_dir).resolve(strict=True)
    target = (root / PurePosixPath(relative)).resolve(strict=True)
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ModuleCheckError(f"{field}.path가 모듈 루트 밖을 가리킵니다.") from exc
    if not target.is_file():
        raise ModuleCheckError(f"{field}.path가 일반 파일이 아닙니다: {relative}")
    content = target.read_bytes()
    if len(content) != artifact["bytes"]:
        raise ModuleCheckError(f"{field}.bytes와 실제 파일 크기가 다릅니다: {relative}")
    if hashlib.sha256(content).hexdigest() != artifact["sha256"]:
        raise ModuleCheckError(f"{field}.sha256와 실제 파일 해시가 다릅니다: {relative}")
    return target


def validate_v2_semantics(manifest: dict[str, Any], module_dir: Path | None = None) -> None:
    validate_v2_schema(manifest)
    identity = manifest["identity"]
    expected_release_id = f"{identity['publisher_id']}/{identity['game_id']}@{identity['version']}"
    if identity["release_id"] != expected_release_id:
        raise ModuleCheckError(f"release_id는 {expected_release_id!r}이어야 합니다.")

    allowed_architectures = {
        "windows": {"x64", "arm64"},
        "macos": {"x64", "arm64"},
        "android": {"arm64", "armv7"},
        "ios": {"arm64"},
        "web": {"wasm"},
    }
    for platform in manifest["compatibility"]["platforms"]:
        if platform["architecture"] not in allowed_architectures[platform["os"]]:
            combination = platform["os"] + "/" + platform["architecture"]
            raise ModuleCheckError("지원하지 않는 OS/architecture 조합입니다: " + combination)

    for mode_name, mode in manifest["modes"].items():
        availability = mode["availability"]
        verification = mode["verification"]
        reason = mode["reason"]
        if availability == "supported" and verification != "verified":
            raise ModuleCheckError(f"검증을 통과하지 않은 {mode_name} 모드는 supported로 선언할 수 없습니다.")
        if availability in {"unsupported", "unverified"} and not reason:
            raise ModuleCheckError(f"{mode_name} 모드가 {availability}인 이유를 적어야 합니다.")

    if manifest["modes"]["cloud"]["availability"] == "supported" and manifest["artifacts"]["cloud_server"] is None:
        raise ModuleCheckError("cloud 모드 지원에는 고정 digest의 cloud_server artifact가 필요합니다.")
    if manifest["modes"]["solo"]["availability"] == "supported" and manifest["artifacts"]["client"] is None:
        raise ModuleCheckError("solo 모드 지원에는 client artifact가 필요합니다.")
    if manifest["modes"]["classroom"]["availability"] == "supported" and (
        manifest["artifacts"]["client"] is None
        and manifest["artifacts"]["windows_local_server"] is None
        and manifest["artifacts"]["cloud_server"] is None
    ):
        raise ModuleCheckError("classroom 모드 지원에는 실행 artifact가 필요합니다.")

    path_fields = [
        ("artifacts.client.path", manifest["artifacts"]["client"]["path"]),
        ("entrypoints.student", manifest["entrypoints"]["student"]),
    ]
    for key in ("teacher", "static", "server", "server_health"):
        value = manifest["entrypoints"].get(key)
        if value is not None:
            path_fields.append((f"entrypoints.{key}", value))
    for value in path_fields:
        safe_relative_path(value[1], value[0])

    for path in manifest["capabilities"]["files"]:
        safe_relative_path(path, "capabilities.files")
    for item in manifest["rights"]["asset_licenses"]:
        safe_relative_path(item["path"], "rights.asset_licenses.path")

    for origin in manifest["capabilities"]["network_origins"]:
        parsed = urlsplit(origin)
        if parsed.scheme != "https" or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password:
            raise ModuleCheckError(f"network origin은 경로 없는 HTTPS origin이어야 합니다: {origin!r}")

    image = manifest["artifacts"]["cloud_server"]
    if image is not None and not image["image"].endswith("@" + image["digest"]):
        raise ModuleCheckError("cloud_server.image 뒤의 digest와 digest 필드가 일치해야 합니다.")

    resource_packs = manifest.get("resource_packs")
    if resource_packs is not None:
        if resource_packs.get("format") != "thinkgrow.resource-pack-manifest/1":
            raise ModuleCheckError("resource_packs.format은 'thinkgrow.resource-pack-manifest/1'이어야 합니다.")
        packs = resource_packs.get("packs")
        if not isinstance(packs, list):
            raise ModuleCheckError("resource_packs.packs는 배열이어야 합니다.")
        pack_ids: set[str] = set()
        seen_files: dict[str, str] = {}
        for pack in packs:
            pack_id = pack["id"]
            if pack_id in pack_ids:
                raise ModuleCheckError(f"중복된 resource pack id입니다: {pack_id}")
            pack_ids.add(pack_id)
            safe_relative_path(pack["artifact"]["path"], f"resource_packs.packs[{pack_id}].artifact.path")
            total_pack_file_bytes = 0
            if len(pack["files"]) > MAX_PACK_FILES:
                raise ModuleCheckError(f"자원팩 {pack_id}의 파일 수가 {MAX_PACK_FILES}개를 초과합니다: {len(pack['files'])}")
            for f in pack["files"]:
                safe_relative_path(f["path"], f"resource_packs.packs[{pack_id}].files.path")
                if not f["path"].startswith("assets/"):
                    raise ModuleCheckError(f"자원팩 {pack_id} 내 파일은 assets/로 시작해야 합니다: {f['path']}")
                if Path(f["path"]).suffix.lower() not in ALLOWED_RESOURCE_PACK_EXTENSIONS:
                    raise ModuleCheckError(f"자원팩 {pack_id}에 허용되지 않은 파일 형식/실행 코드가 있습니다: {f['path']}")
                if f["path"] in seen_files:
                    raise ModuleCheckError(f"파일 {f['path']}가 자원팩 {seen_files[f['path']]}와 {pack_id}에 중복 선언되었습니다.")
                seen_files[f["path"]] = pack_id
                total_pack_file_bytes += f["bytes"]
            if total_pack_file_bytes > MAX_PACK_UNPACKED_BYTES:
                raise ModuleCheckError(f"자원팩 {pack_id}의 총 용량이 {MAX_PACK_UNPACKED_BYTES}바이트를 초과합니다: {total_pack_file_bytes}")
            if pack["unpacked_bytes"] != total_pack_file_bytes:
                raise ModuleCheckError(f"자원팩 {pack_id}의 unpacked_bytes({pack['unpacked_bytes']})가 파일 합계({total_pack_file_bytes})와 다릅니다.")
            computed_pack_sha = compute_resource_pack_content_sha256(pack["files"])
            if pack["content_sha256"] != computed_pack_sha:
                raise ModuleCheckError(f"자원팩 {pack_id}의 content_sha256가 파일 목록 해시와 다릅니다.")

    if module_dir is None:
        return

    root = Path(module_dir).resolve(strict=True)
    client = manifest["artifacts"]["client"]
    client_names: set[str] = set()
    if client is not None:
        client_file = _check_artifact(root, client, "artifacts.client")
        client_names = _archive_names(client_file, static_client=True)
        required_entries = [manifest["entrypoints"]["student"]]
        required_entries.extend(
            path for path in (manifest["entrypoints"]["teacher"], manifest["entrypoints"]["static"])
            if path is not None
        )
        missing = [path for path in required_entries if path not in client_names]
        if missing:
            raise ModuleCheckError("client ZIP에서 진입 파일을 찾을 수 없습니다: " + ", ".join(missing))

    for path in manifest["capabilities"]["files"]:
        if client is not None and path not in client_names:
            raise ModuleCheckError(f"capabilities.files에 선언된 파일이 client ZIP에 없습니다: {path}")

    bundle_names: set[str] = set()
    windows_bundle = manifest["artifacts"]["windows_local_server"]
    if windows_bundle is not None:
        if not any(platform["os"] == "windows" for platform in manifest["compatibility"]["platforms"]):
            raise ModuleCheckError("windows_local_server artifact에는 Windows compatibility target가 필요합니다.")
        bundle_file = _check_artifact(root, windows_bundle, "artifacts.windows_local_server")
        bundle_names = _archive_names(bundle_file, static_client=False)
        server_entry = manifest["entrypoints"].get("server") or "server-entry.js"
        server_entry = safe_relative_path(server_entry, "entrypoints.server")
        if server_entry not in bundle_names:
            raise ModuleCheckError(f"Windows 서버 ZIP에서 서버 진입 파일을 찾을 수 없습니다: {server_entry}")
        _validate_native_modules(bundle_file, bundle_names, windows_bundle.get("native_modules", []))

    pack_names: set[str] = set()
    if resource_packs is not None:
        for pack in resource_packs.get("packs", []):
            pack_id = pack["id"]
            art_file = _check_artifact(root, pack["artifact"], f"resource_packs.packs[{pack_id}].artifact")
            inspected = _inspect_resource_pack_archive(art_file)
            declared_map = {f["path"]: f for f in pack["files"]}
            if set(inspected.keys()) != set(declared_map.keys()):
                missing = set(declared_map.keys()) - set(inspected.keys())
                extra = set(inspected.keys()) - set(declared_map.keys())
                raise ModuleCheckError(f"자원팩 {pack_id} ZIP 내용이 선언과 일치하지 않습니다. 누락: {missing}, 초과: {extra}")
            for path, file_info in inspected.items():
                decl = declared_map[path]
                if file_info["bytes"] != decl["bytes"]:
                    raise ModuleCheckError(f"자원팩 {pack_id}의 {path} 크기 불일치: 실제 {file_info['bytes']} != 선언 {decl['bytes']}")
                if file_info["sha256"] != decl["sha256"]:
                    raise ModuleCheckError(f"자원팩 {pack_id}의 {path} 해시 불일치: 실제 {file_info['sha256']} != 선언 {decl['sha256']}")
            pack_names.update(inspected.keys())

    declared_assets = {item["path"] for item in manifest["rights"]["asset_licenses"]}
    packaged_assets = client_names | bundle_names | pack_names
    missing_assets = sorted(declared_assets - packaged_assets)
    if missing_assets:
        raise ModuleCheckError("라이선스 정보에 선언했지만 artifact에 없는 자산: " + ", ".join(missing_assets))

    expected_content = identity["content_sha256"]
    actual_content = compute_content_sha256(root)
    if expected_content != actual_content:
        raise ModuleCheckError("identity.content_sha256가 payload digest와 다릅니다.")


def _load_lock(lock_path: Path = LOCK_PATH) -> dict[str, Any]:
    lock = read_json(lock_path)
    if not isinstance(lock, dict) or lock.get("format") != "thinkgrow.game-release-lock.v1":
        raise ModuleCheckError(f"release lock 형식이 올바르지 않습니다: {lock_path}")
    if not isinstance(lock.get("entries"), dict):
        raise ModuleCheckError("release lock entries는 JSON 객체여야 합니다.")
    return lock


def _verify_lock_entry(key: str, module_dir: Path, package_digest: str, lock: dict[str, Any]) -> None:
    entry = lock["entries"].get(key)
    if not isinstance(entry, dict):
        raise ModuleCheckError(f"불변 release lock 항목이 없습니다: {key}. 새 판본 등록을 검토해야 합니다.")
    expected_path = entry.get("path")
    actual_path = Path(module_dir).resolve().relative_to(ROOT).as_posix()
    if expected_path != actual_path:
        raise ModuleCheckError(f"{key}의 release lock 경로가 다릅니다: {actual_path}")
    if entry.get("package_sha256") != package_digest:
        raise ModuleCheckError(f"{key}의 package bytes가 잠긴 digest와 다릅니다. 같은 id/version을 덮어쓸 수 없습니다.")


def check_module(module_dir: Path, lock: dict[str, Any] | None = None) -> dict[str, Any]:
    module_dir = Path(module_dir).resolve(strict=True)
    if not module_dir.is_dir():
        raise ModuleCheckError(f"모듈 디렉터리가 아닙니다: {module_dir}")
    manifest_path = module_dir / "manifest.json"
    raw = read_json(manifest_path)
    lock = lock or _load_lock()
    if not isinstance(raw, dict):
        raise ModuleCheckError("manifest 루트는 JSON 객체여야 합니다.")
    schema_version = raw.get("schema_version")

    if schema_version == "1.0":
        try:
            normalized = load_and_validate_manifest(
                manifest_path,
                module_dir=module_dir,
                is_builtin=False,
                trusted_keys=dict(TRUSTED_SIGNING_KEYS),
            )
        except ManifestError as exc:
            raise ModuleCheckError(f"legacy v1 검증 실패: {exc}") from exc
        digest = compute_package_digest(module_dir).hex()
        module_id = normalized["id"]
        version = normalized["version"]
        key = f"legacy/{module_id}@{version}"
        _verify_lock_entry(key, module_dir, digest, lock)
        legacy_view = adapt_v1_manifest(raw, module_dir)
        return {
            "valid": True,
            "contract": "v1-legacy-view",
            "publishable": False,
            "id": module_id,
            "version": version,
            "package_sha256": digest,
            "modes": legacy_view["modes"],
        }

    if schema_version != "2.0.0":
        raise ModuleCheckError(f"지원하지 않는 manifest schema_version입니다: {schema_version!r}")
    validate_v2_semantics(raw, module_dir)

    signature_path = module_dir / "package.sig"
    if manifest_path.is_symlink() or signature_path.is_symlink():
        raise ModuleCheckError("manifest.json과 package.sig는 심볼릭 링크일 수 없습니다.")
    if not signature_path.is_file():
        raise ModuleCheckError("v2 release에는 신뢰키로 검증되는 package.sig가 필요합니다.")
    signature = read_json(signature_path)
    if not isinstance(signature, dict):
        raise ModuleCheckError("package.sig는 JSON 객체여야 합니다.")
    key_id = raw["identity"]["signing_key_id"]
    if signature.get("key_id") != key_id:
        raise ModuleCheckError("manifest signing_key_id와 package.sig key_id가 다릅니다.")
    signature_valid, signature_message = verify_package_signature(
        module_dir,
        trusted_keys=dict(TRUSTED_SIGNING_KEYS),
    )
    if not signature_valid:
        raise ModuleCheckError(f"신뢰된 Ed25519 package signature가 아닙니다: {signature_message}")

    package_digest = compute_package_digest(module_dir).hex()
    publisher = raw["identity"]["publisher_id"]
    game_id = raw["identity"]["game_id"]
    version = raw["identity"]["version"]
    key = f"{publisher}/{game_id}@{version}"
    _verify_lock_entry(key, module_dir, package_digest, lock)
    return {
        "valid": True,
        "contract": "v2",
        "publishable": True,
        "id": f"{publisher}/{game_id}",
        "version": version,
        "content_sha256": raw["identity"]["content_sha256"],
        "package_sha256": package_digest,
        "signature_status": "verified",
    }


def validate_contract_file(path: Path) -> dict[str, Any]:
    raw = read_json(path)
    if not isinstance(raw, dict):
        raise ModuleCheckError("manifest 루트는 JSON 객체여야 합니다.")
    if raw.get("schema_version") == "1.0":
        from 서버.game_manifest import validate_manifest_dict
        validate_manifest_dict(raw)
        return {"valid": True, "contract": "v1", "publishable": False}
    validate_v2_semantics(raw)
    return {"valid": True, "contract": "v2-schema-only", "publishable": False}
