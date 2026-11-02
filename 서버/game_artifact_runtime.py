"""Verified runtime extraction for signed G1 server artifacts.

The signed release directory remains byte-for-byte intact. Windows server ZIPs
are materialized beside it and checked against the signed artifact hash before
they are ever launched.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import unicodedata
import zipfile

from packages.contracts.native_module import validate_native_module

MAX_SERVER_ARCHIVE_BYTES = 50 * 1024 * 1024
MAX_SERVER_UNPACKED_BYTES = 200 * 1024 * 1024
MAX_SERVER_FILES = 1000
_HEX_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_FORBIDDEN_SUFFIXES = {
    ".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".ps1", ".vbs",
    ".sh", ".bin", ".msi", ".pif", ".scr", ".jar", ".com", ".node",
}
_WINDOWS_RESERVED = {"con", "prn", "aux", "nul"} | {
    f"{prefix}{number}" for prefix in ("com", "lpt") for number in range(1, 10)
}


class ServerArtifactError(ValueError):
    """A signed server archive or its extracted runtime is invalid."""


def _safe_zip_path(raw: str) -> str:
    if (not isinstance(raw, str) or not raw or "\\" in raw or "\x00" in raw
            or raw.startswith("/") or ":" in raw or unicodedata.normalize("NFC", raw) != raw
            or re.search(r"%(?:2e|2f|5c)", raw, re.IGNORECASE)):
        raise ServerArtifactError(f"서버 ZIP 경로 형식이 올바르지 않습니다: {raw!r}")
    parts = raw.split("/")
    for part in parts:
        if (part in ("", ".", "..") or part.endswith((".", " "))
                or part.split(".", 1)[0].casefold() in _WINDOWS_RESERVED
                or any(ord(char) < 32 or ord(char) == 127 for char in part)):
            raise ServerArtifactError(f"서버 ZIP 경로가 안전하지 않습니다: {raw!r}")
    if len(raw) > 240:
        raise ServerArtifactError("서버 ZIP 경로가 너무 깁니다.")
    return PurePosixPath(raw).as_posix()


def windows_server_artifact(manifest: dict):
    return (manifest.get("artifacts") or {}).get("windows_local_server")


def installed_runtime_path(installed_modules_dir: Path, manifest: dict) -> Path | None:
    artifact = windows_server_artifact(manifest)
    if not artifact:
        return None
    key = artifact.get("sha256", "")
    if not _HEX_SHA256.fullmatch(key):
        raise ServerArtifactError("서명된 Windows 서버 artifact 해시 형식이 올바르지 않습니다.")
    module_id = manifest.get("id", "")
    version = manifest.get("version", "")
    if not module_id or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{1,31}", module_id):
        raise ServerArtifactError("서버 모듈 ID 형식이 올바르지 않습니다.")
    if not version or not re.fullmatch(r"[0-9A-Za-z.+-]{1,80}", version):
        raise ServerArtifactError("서버 모듈 버전 형식이 올바르지 않습니다.")
    root = Path(installed_modules_dir).resolve().parent / "installed_runtimes"
    if root.is_symlink():
        raise ServerArtifactError("설치 런타임 저장소는 심볼릭 링크일 수 없습니다.")
    target = root / module_id / version / key
    try:
        target.resolve(strict=False).relative_to(root.resolve(strict=False))
    except ValueError as exc:
        raise ServerArtifactError("서버 실행 폴더가 설치 경로 밖을 가리킵니다.") from exc
    return target


def inspect_windows_server_artifact(module_dir: Path, manifest: dict) -> dict:
    artifact = windows_server_artifact(manifest)
    if not isinstance(artifact, dict):
        raise ServerArtifactError("Windows 서버 artifact가 선언되지 않았습니다.")
    relative = artifact.get("path")
    relative = _safe_zip_path(relative)
    expected_sha = artifact.get("sha256")
    expected_bytes = artifact.get("bytes")
    if not isinstance(expected_sha, str) or not _HEX_SHA256.fullmatch(expected_sha):
        raise ServerArtifactError("Windows 서버 artifact SHA-256 선언이 올바르지 않습니다.")
    if not isinstance(expected_bytes, int) or isinstance(expected_bytes, bool) or not 1 <= expected_bytes <= MAX_SERVER_ARCHIVE_BYTES:
        raise ServerArtifactError("Windows 서버 ZIP은 1~50 MiB여야 합니다.")
    root = Path(module_dir).resolve(strict=True)
    archive_path = (root / PurePosixPath(relative)).resolve(strict=True)
    try:
        archive_path.relative_to(root)
    except ValueError as exc:
        raise ServerArtifactError("Windows 서버 artifact 경로가 서명된 모듈 밖을 가리킵니다.") from exc
    if archive_path.is_symlink() or not archive_path.is_file():
        raise ServerArtifactError("Windows 서버 artifact는 일반 파일이어야 합니다.")
    if archive_path.stat().st_size != expected_bytes:
        raise ServerArtifactError("Windows 서버 ZIP 크기가 서명된 manifest와 다릅니다.")
    digest = hashlib.sha256()
    with archive_path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected_sha:
        raise ServerArtifactError("Windows 서버 ZIP 해시가 서명된 manifest와 다릅니다.")

    entry_file = (manifest.get("runtime") or {}).get("entry_file")
    entry_file = _safe_zip_path(entry_file)
    names: dict[str, zipfile.ZipInfo] = {}
    folded: set[str] = set()
    total_size = 0
    native_modules = artifact.get("native_modules", [])
    if not isinstance(native_modules, list) or len(native_modules) > 8:
        raise ServerArtifactError("Windows 서버 native_modules 선언이 올바르지 않습니다.")
    native_by_path: dict[str, dict] = {}
    native_folded: set[str] = set()
    for spec in native_modules:
        if not isinstance(spec, dict) or set(spec) != {"path", "sha256", "bytes", "architecture", "purpose"}:
            raise ServerArtifactError("Windows 서버 native_modules 선언 형식이 올바르지 않습니다.")
        native_path = _safe_zip_path(spec.get("path"))
        if native_path.casefold() in native_folded or Path(native_path).suffix.casefold() != ".node":
            raise ServerArtifactError("native_modules에는 중복되지 않은 .node 경로만 선언할 수 있습니다.")
        native_folded.add(native_path.casefold())
        native_by_path[native_path] = spec
    actual_native: set[str] = set()
    try:
        with zipfile.ZipFile(archive_path) as archive:
            infos = archive.infolist()
            if len(infos) > MAX_SERVER_FILES:
                raise ServerArtifactError(f"Windows 서버 ZIP 파일 수가 {MAX_SERVER_FILES}개를 초과합니다.")
            for info in infos:
                raw = info.filename.rstrip("/")
                if not raw:
                    continue
                name = _safe_zip_path(raw)
                mode = info.external_attr >> 16
                file_type = stat.S_IFMT(mode)
                if stat.S_ISLNK(mode) or file_type not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise ServerArtifactError(f"Windows 서버 ZIP에 특수 파일이 있습니다: {name}")
                if info.flag_bits & 0x1:
                    raise ServerArtifactError(f"암호화된 서버 ZIP 항목은 허용되지 않습니다: {name}")
                if info.is_dir():
                    continue
                if name.casefold() in folded:
                    raise ServerArtifactError(f"대소문자만 다른 중복 경로가 있습니다: {name}")
                folded.add(name.casefold())
                suffix = Path(name).suffix.casefold()
                if suffix == ".node":
                    spec = native_by_path.get(name)
                    if spec is None:
                        raise ServerArtifactError(f"명시적으로 승인되지 않은 네이티브 Node 모듈입니다: {name}")
                    try:
                        validate_native_module(archive.read(info), spec)
                    except ValueError as exc:
                        raise ServerArtifactError(f"서명된 네이티브 모듈 검증 실패 ({name}): {exc}") from exc
                    actual_native.add(name)
                elif suffix in _FORBIDDEN_SUFFIXES:
                    raise ServerArtifactError(f"Windows 실행 파일은 서버 ZIP에 포함할 수 없습니다: {name}")
                total_size += info.file_size
                if total_size > MAX_SERVER_UNPACKED_BYTES:
                    raise ServerArtifactError("Windows 서버 ZIP 압축 해제 용량이 200 MiB를 초과합니다.")
                names[name] = info
            if entry_file not in names:
                raise ServerArtifactError(f"서버 진입 파일이 Windows ZIP에 없습니다: {entry_file}")
            if Path(entry_file).suffix.casefold() not in {".js", ".cjs", ".mjs"}:
                raise ServerArtifactError("서버 진입 파일은 JavaScript 모듈이어야 합니다.")
            if "manifest.json" not in names or names["manifest.json"].file_size > 1024 * 1024:
                raise ServerArtifactError("Windows 서버 ZIP에 1 MiB 이하의 manifest.json이 필요합니다.")
            try:
                embedded_manifest = json.loads(archive.read(names["manifest.json"]).decode("utf-8"))
            except (UnicodeError, json.JSONDecodeError, OSError) as exc:
                raise ServerArtifactError(f"Windows 서버 manifest.json을 읽을 수 없습니다: {exc}") from exc
            if not isinstance(embedded_manifest, dict):
                raise ServerArtifactError("Windows 서버 manifest.json은 JSON 객체여야 합니다.")
            embedded_entry = (embedded_manifest.get("runtime") or {}).get("entry_file")
            if embedded_entry != entry_file:
                raise ServerArtifactError("Windows 서버 manifest의 진입 파일이 G1 계약과 다릅니다.")
            if embedded_manifest.get("native_modules", []) != native_modules:
                raise ServerArtifactError("Windows 서버 manifest와 G1 native_modules 선언이 다릅니다.")
            if actual_native != set(native_by_path):
                raise ServerArtifactError("Windows 서버 ZIP의 .node 파일과 native_modules 선언이 다릅니다.")
            damaged = archive.testzip()
            if damaged:
                raise ServerArtifactError(f"Windows 서버 ZIP CRC 검증에 실패했습니다: {damaged}")
    except (OSError, RuntimeError, zipfile.BadZipFile) as exc:
        raise ServerArtifactError(f"Windows 서버 ZIP을 읽을 수 없습니다: {exc}") from exc
    return {"archive": archive_path, "entry_file": entry_file, "files": names,
            "embedded_manifest": embedded_manifest, "native_modules": native_modules}


def extract_windows_server_artifact(module_dir: Path, manifest: dict, destination: Path) -> Path:
    inspected = inspect_windows_server_artifact(module_dir, manifest)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve(strict=True)
    if any(destination.iterdir()):
        raise ServerArtifactError("서버 실행 준비 폴더는 비어 있어야 합니다.")
    with zipfile.ZipFile(inspected["archive"]) as archive:
        for name, info in inspected["files"].items():
            target = (root / PurePosixPath(name)).resolve(strict=False)
            try:
                target.relative_to(root)
            except ValueError as exc:
                raise ServerArtifactError(f"압축 해제 경로가 실행 폴더 밖을 가리킵니다: {name}") from exc
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info, "r") as source, target.open("xb") as output:
                for chunk in iter(lambda: source.read(256 * 1024), b""):
                    output.write(chunk)
    return destination


def verify_extracted_windows_server(module_dir: Path, manifest: dict, runtime_dir: Path) -> bool:
    try:
        inspected = inspect_windows_server_artifact(module_dir, manifest)
        root = Path(runtime_dir)
        if root.is_symlink() or not root.is_dir():
            return False
        resolved = root.resolve(strict=True)
        expected_store = Path(module_dir).resolve().parent.parent / "installed_runtimes"
        if expected_store.is_symlink():
            return False
        resolved.relative_to(expected_store.resolve(strict=False))
        extracted: dict[str, Path] = {}
        for current, dirs, files in os.walk(resolved, followlinks=False):
            base = Path(current)
            for dirname in dirs:
                if (base / dirname).is_symlink():
                    return False
            for filename in files:
                path = base / filename
                if path.is_symlink() or not stat.S_ISREG(path.lstat().st_mode):
                    return False
                relative = path.relative_to(resolved).as_posix()
                _safe_zip_path(relative)
                extracted[relative] = path
        if set(extracted) != set(inspected["files"]):
            return False
        with zipfile.ZipFile(inspected["archive"]) as archive:
            for name, info in inspected["files"].items():
                path = extracted[name]
                if path.stat().st_size != info.file_size:
                    return False
                extracted_hash = hashlib.sha256()
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        extracted_hash.update(chunk)
                archive_hash = hashlib.sha256()
                with archive.open(info, "r") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        archive_hash.update(chunk)
                if extracted_hash.digest() != archive_hash.digest():
                    return False
        return True
    except (OSError, RuntimeError, ServerArtifactError, zipfile.BadZipFile):
        return False
