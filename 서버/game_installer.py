"""Game Module Packaging, Inspection, Installation, and Lifecycle Management.

Enforces strict containment, Zip-Slip prevention, signature verification,
operator/teacher permission tiers, and data lifecycle separation.
"""
from datetime import datetime
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import time
from typing import Any, Dict, List, Optional, Tuple, Union
import zipfile

from .game_crypto import verify_package_signature, PackageIntegrityError
from .game_manifest import validate_manifest_dict, ManifestError, ManifestSecurityError

MAX_ZIP_BYTES = 50 * 1024 * 1024       # 50 MB
MAX_UNPACKED_BYTES = 200 * 1024 * 1024  # 200 MB
MAX_FILE_COUNT = 1000

PROHIBITED_EXTENSIONS = {
    ".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".ps1", ".vbs",
    ".sh", ".bin", ".msi", ".pif", ".scr", ".jar"
}

ALLOWED_EXTENSIONS = {
    ".html", ".css", ".js", ".mjs", ".json", ".png", ".jpg", ".jpeg",
    ".gif", ".svg", ".webp", ".ico", ".mp3", ".wav", ".ogg",
    ".woff", ".woff2", ".ttf", ".glb", ".gltf", ".md", ".txt", ".sig", ".zip"
}

WINDOWS_DEVICE_NAMES = {
    "con", "prn", "aux", "nul",
    "com1", "com2", "com3", "com4", "com5", "com6", "com7", "com8", "com9",
    "lpt1", "lpt2", "lpt3", "lpt4", "lpt5", "lpt6", "lpt7", "lpt8", "lpt9",
}


class PackageInspectionError(ValueError):
    """Raised when package structure violates security constraints."""


def _check_posix_path_safe(posix_path: str):
    """Verifies that a relative POSIX file path does not escape or use reserved names."""
    if not posix_path or posix_path.startswith("/") or "\\" in posix_path:
        raise PackageInspectionError(f"안전하지 않은 파일 경로 형식입니다: {posix_path}")
    parts = posix_path.split("/")
    for part in parts:
        if not part or part == "." or part == "..":
            raise PackageInspectionError(f"경로 순회(Zip Slip) 문자가 감지되었습니다: {posix_path}")
        if ":" in part:
            raise PackageInspectionError(f"드라이브 문자 또는 콜론이 포함되었습니다: {posix_path}")
        base_name = part.split(".")[0].lower()
        if base_name in WINDOWS_DEVICE_NAMES:
            raise PackageInspectionError(f"Windows 시스템 예약 파일명입니다: {part}")


def inspect_package(
    source: Union[bytes, Path, str, io.BytesIO],
    trusted_keys: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Inspects a zip archive or directory without installing, returning a structured report.

    Validates file sizes, extension whitelist, path traversal, manifest schema,
    entry file presence, and cryptographic signatures.
    """
    reasons = []
    warnings = []
    total_unpacked_size = 0
    file_count = 0
    manifest_data = None
    files_map = {}

    try:
        if isinstance(source, (bytes, bytearray)):
            if len(source) > MAX_ZIP_BYTES:
                raise PackageInspectionError(f"패키지 용량이 최대 허용치(50MB)를 초과했습니다: {len(source)} bytes")
            zip_obj = zipfile.ZipFile(io.BytesIO(source))
        elif isinstance(source, io.BytesIO):
            zip_obj = zipfile.ZipFile(source)
        elif isinstance(source, (str, Path)) and Path(source).is_file():
            path_obj = Path(source)
            if path_obj.stat().st_size > MAX_ZIP_BYTES:
                raise PackageInspectionError(f"패키지 용량이 최대 허용치(50MB)를 초과했습니다: {path_obj.stat().st_size} bytes")
            zip_obj = zipfile.ZipFile(path_obj)
        elif isinstance(source, (str, Path)) and Path(source).is_dir():
            # Directory inspection
            return _inspect_directory(Path(source), trusted_keys=trusted_keys)
        else:
            raise PackageInspectionError("지원하지 않는 패키지 소스 형식입니다.")

        with zip_obj as zf:
            infolist = zf.infolist()
            if len(infolist) > MAX_FILE_COUNT:
                raise PackageInspectionError(f"패키지 내 파일 개수({len(infolist)})가 상한(1,000개)을 초과했습니다.")

            for info in infolist:
                # Check for symlinks
                mode = info.external_attr >> 16
                if stat.S_ISLNK(mode):
                    raise PackageInspectionError(f"심볼릭 링크는 보안상 패키지에 포함할 수 없습니다: {info.filename}")

                norm_path = info.filename.replace("\\", "/").rstrip("/")
                if not norm_path:
                    continue
                _check_posix_path_safe(norm_path)

                if info.is_dir():
                    continue

                file_count += 1
                total_unpacked_size += info.file_size
                if total_unpacked_size > MAX_UNPACKED_BYTES:
                    raise PackageInspectionError("압축 해제 용량이 200MB를 초과하여 처리를 중단했습니다 (압축 폭탄 방지).")

                suffix = Path(norm_path).suffix.lower()
                if suffix in PROHIBITED_EXTENSIONS:
                    raise PackageInspectionError(f"실행 금지된 확장자 파일이 포함되어 있습니다: {norm_path}")
                if suffix and suffix not in ALLOWED_EXTENSIONS:
                    raise PackageInspectionError(f"허용되지 않은 파일 형식입니다 ({suffix}): {norm_path}")

                content = zf.read(info)
                files_map[norm_path] = content

                if norm_path == "manifest.json":
                    try:
                        manifest_data = json.loads(content.decode("utf-8"))
                    except Exception as e:
                        raise PackageInspectionError(f"manifest.json 파싱 실패: {e}")

    except (zipfile.BadZipFile, PackageInspectionError) as exc:
        return {
            "valid": False,
            "can_install": False,
            "requires_operator_approval": False,
            "signature_status": "invalid",
            "reasons": [str(exc)],
            "warnings": warnings,
            "manifest": None,
        }

    if not manifest_data:
        return {
            "valid": False,
            "can_install": False,
            "requires_operator_approval": False,
            "signature_status": "invalid",
            "reasons": ["패키지 루트에 manifest.json 파일이 없습니다."],
            "warnings": warnings,
            "manifest": None,
        }

    # Validate manifest dictionary
    try:
        validated_manifest = validate_manifest_dict(manifest_data)
    except ManifestError as exc:
        return {
            "valid": False,
            "can_install": False,
            "requires_operator_approval": False,
            "signature_status": "invalid",
            "reasons": [f"manifest.json 규격 위반: {exc}"],
            "warnings": warnings,
            "manifest": manifest_data,
        }

    # Verify entry file exists
    entry_file = validated_manifest["runtime"]["entry_file"]
    windows_artifact = (validated_manifest.get("artifacts") or {}).get("windows_local_server")
    archive_entry = bool(windows_artifact and windows_artifact.get("path") in files_map)
    if entry_file not in files_map and not archive_entry:
        return {
            "valid": False,
            "can_install": False,
            "requires_operator_approval": False,
            "signature_status": "invalid",
            "reasons": [f"선언된 진입 파일({entry_file})이 패키지에 존재하지 않습니다."],
            "warnings": warnings,
            "manifest": validated_manifest,
        }

    # Check external CDN warnings in static HTML/JS
    for fname, fcontent in files_map.items():
        if fname.endswith((".html", ".js")):
            if b"http://" in fcontent or b"https://" in fcontent:
                if re.search(rb"https?://(?:cdn|unpkg|cdnjs|jsdelivr)", fcontent):
                    warnings.append(f"외부 CDN 참조가 감지되었습니다 ({fname}): 폐쇄망 환경에서는 동작하지 않을 수 있습니다.")

    # Signature and tier check
    runtime_type = validated_manifest["runtime"]["type"]
    can_install = False
    requires_operator_approval = False
    signature_status = "unsigned"

    if runtime_type == "static":
        signature_status = "static"
        can_install = True
        requires_operator_approval = False
    else:
        # Server module (node_builtin, node_packaged)
        if "package.sig" not in files_map:
            signature_status = "unsigned"
            can_install = False
            requires_operator_approval = True
            reasons.append("미서명 서버형 모듈은 일반 교사가 직접 설치할 수 없습니다. 시스템 운영자의 프로젝트 신뢰 서명 또는 승인이 필요합니다.")
        else:
            # Check signature via temporary extraction
            import tempfile
            with tempfile.TemporaryDirectory() as tmp_dir:
                tmp_path = Path(tmp_dir)
                for fpath, fbytes in files_map.items():
                    target = tmp_path / fpath
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(fbytes)
                valid, msg = verify_package_signature(tmp_path, trusted_keys=trusted_keys)
                if valid:
                    try:
                        from .game_manifest import validate_module_files
                        validate_module_files(tmp_path, validated_manifest, trusted_keys=trusted_keys)
                    except (ManifestError, ManifestSecurityError) as exc:
                        signature_status = "invalid_package"
                        requires_operator_approval = True
                        reasons.append(f"서명된 패키지 구조 검증 실패: {exc}")
                    else:
                        signature_status = "verified"
                        can_install = True
                        requires_operator_approval = False
                else:
                    signature_status = "invalid_signature"
                    can_install = False
                    requires_operator_approval = True
                    reasons.append(f"디지털 서명 검증 실패: {msg}")

    return {
        "valid": len(reasons) == 0,
        "can_install": can_install,
        "requires_operator_approval": requires_operator_approval,
        "signature_status": signature_status,
        "id": validated_manifest["id"],
        "name": validated_manifest["name"],
        "version": validated_manifest["version"],
        "author": validated_manifest["author"],
        "description": validated_manifest["description"],
        "category": validated_manifest["category"],
        "runtime_type": runtime_type,
        "endpoints": validated_manifest["endpoints"],
        "transports": validated_manifest["transports"],
        "permissions": validated_manifest["permissions"],
        "storage": validated_manifest["storage"],
        "file_count": file_count,
        "total_size": total_unpacked_size,
        "reasons": reasons,
        "warnings": warnings,
        "manifest": validated_manifest,
        "has_resource_packs": bool(validated_manifest and "resource_packs" in validated_manifest),
        "resource_packs": validated_manifest.get("resource_packs") if validated_manifest else None,
    }


def _inspect_directory(dir_path: Path, trusted_keys: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Inspects an unpacked module directory."""
    manifest_file = dir_path / "manifest.json"
    if not manifest_file.is_file():
        return {
            "valid": False, "can_install": False, "requires_operator_approval": False,
            "signature_status": "invalid", "reasons": ["manifest.json 파일이 없습니다."],
            "warnings": [], "manifest": None,
        }
    try:
        manifest_data = json.loads(manifest_file.read_text(encoding="utf-8"))
        validated = validate_manifest_dict(manifest_data)
    except Exception as exc:
        return {
            "valid": False, "can_install": False, "requires_operator_approval": False,
            "signature_status": "invalid", "reasons": [str(exc)],
            "warnings": [], "manifest": None,
        }

    runtime_type = validated["runtime"]["type"]
    reasons = []
    warnings = []
    can_install = False
    requires_operator_approval = False
    signature_status = "unsigned"

    if runtime_type == "static":
        signature_status = "static"
        can_install = True
    else:
        sig_file = dir_path / "package.sig"
        if not sig_file.is_file():
            signature_status = "unsigned"
            requires_operator_approval = True
            reasons.append("미서명 서버형 모듈은 일반 교사가 설치할 수 없습니다.")
        else:
            valid, msg = verify_package_signature(dir_path, trusted_keys=trusted_keys)
            if valid:
                try:
                    from .game_manifest import validate_module_files
                    validate_module_files(dir_path, validated, trusted_keys=trusted_keys)
                except (ManifestError, ManifestSecurityError) as exc:
                    signature_status = "invalid_package"
                    requires_operator_approval = True
                    reasons.append(f"서명된 패키지 구조 검증 실패: {exc}")
                else:
                    signature_status = "verified"
                    can_install = True
            else:
                signature_status = "invalid_signature"
                requires_operator_approval = True
                reasons.append(f"서명 검증 실패: {msg}")

    return {
        "valid": len(reasons) == 0,
        "can_install": can_install,
        "requires_operator_approval": requires_operator_approval,
        "signature_status": signature_status,
        "id": validated["id"],
        "name": validated["name"],
        "version": validated["version"],
        "author": validated["author"],
        "description": validated["description"],
        "category": validated["category"],
        "runtime_type": runtime_type,
        "endpoints": validated["endpoints"],
        "transports": validated["transports"],
        "permissions": validated["permissions"],
        "storage": validated["storage"],
        "file_count": sum(1 for _ in dir_path.rglob("*") if _.is_file()),
        "total_size": sum(_.stat().st_size for _ in dir_path.rglob("*") if _.is_file()),
        "reasons": reasons,
        "warnings": warnings,
        "manifest": validated,
        "has_resource_packs": bool(validated and "resource_packs" in validated),
        "resource_packs": validated.get("resource_packs") if validated else None,
    }


def install_module(
    source: Union[bytes, Path, str, io.BytesIO],
    project_root: Path,
    installed_dir: Optional[Path] = None,
    trusted_keys: Optional[Dict[str, str]] = None,
    is_operator: bool = False,
    runtime: Optional[Any] = None,
    resource_packs_dir: Optional[Union[Path, str]] = None,
    resource_pack_archives: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Safely unpacks and registers a verified module into installed_modules."""
    inspection = inspect_package(source, trusted_keys=trusted_keys)
    if not inspection["valid"]:
        raise ValueError(inspection["reasons"][0] if inspection["reasons"] else "패키지 검증에 실패했습니다.")

    # Even for operators, server modules cannot bypass cryptographic signature verification
    if inspection.get("runtime_type") != "static" and inspection.get("signature_status") != "verified":
        raise ValueError("미서명 또는 서명 검증에 실패한 서버형 모듈은 설치할 수 없습니다. 프로젝트 신뢰 서명이 필수입니다.")

    if inspection.get("requires_operator_approval") and not is_operator:
        raise PermissionError(
            "미서명 또는 비인가 서버형 모듈은 일반 교사가 설치할 수 없습니다. 시스템 운영자 승인이 필요합니다."
        )

    module_id = inspection["id"]
    root = Path(project_root).resolve()
    target_installed_dir = (
        Path(installed_dir).resolve() if installed_dir else root / "서버" / "installed_modules"
    )
    target_installed_dir.mkdir(parents=True, exist_ok=True)
    module_dest = target_installed_dir / module_id

    # If module already exists, stop running instance first
    if runtime and hasattr(runtime, "stop"):
        try:
            runtime.stop(module_id)
        except Exception:
            pass

    # Extract or copy into temporary location first, then atomically swap
    import tempfile
    with tempfile.TemporaryDirectory() as tmp_work:
        staging = Path(tmp_work) / module_id
        staging.mkdir(parents=True, exist_ok=True)

        if isinstance(source, (str, Path)) and Path(source).is_dir():
            # Copy directory
            for item in Path(source).iterdir():
                if item.name == "__pycache__":
                    continue
                dest = staging / item.name
                if item.is_dir():
                    shutil.copytree(item, dest)
                else:
                    shutil.copy2(item, dest)
        else:
            # Unpack zip
            if isinstance(source, (bytes, bytearray)):
                zf = zipfile.ZipFile(io.BytesIO(source))
            elif isinstance(source, io.BytesIO):
                zf = zipfile.ZipFile(source)
            else:
                zf = zipfile.ZipFile(Path(source))

            with zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    norm = info.filename.replace("\\", "/").rstrip("/")
                    _check_posix_path_safe(norm)
                    dest = staging / norm
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(zf.read(info))

        # Handle resource packs if declared
        has_resource_packs = inspection.get("has_resource_packs", False)
        resource_packs_decl = inspection.get("resource_packs")
        staged_pack_keys = []
        pack_mgr = None
        release_id = f"{module_id}@{inspection['version']}"

        if has_resource_packs and resource_packs_decl:
            from .game_resource_packs import ResourcePackManager, ResourcePackError
            pack_mgr = ResourcePackManager(root / "서버" / "data")
            staged_packs_dir = Path(tmp_work) / "staged_packs"
            staged_packs_dir.mkdir(parents=True, exist_ok=True)

            def find_archive(p_decl):
                pid = p_decl["id"]
                c_sha = p_decl["content_sha256"]
                art = p_decl.get("artifact", {})
                a_sha = art.get("sha256") or art.get("archive_sha256") or ""
                mod_ver = inspection.get("version", "1.0.0")

                if resource_pack_archives:
                    for lookup_key in (pid, c_sha, a_sha, f"{pid}.zip"):
                        if lookup_key and lookup_key in resource_pack_archives:
                            return resource_pack_archives[lookup_key]

                search_dirs = []
                if resource_packs_dir:
                    search_dirs.append(Path(resource_packs_dir))
                # Standard release and test search locations (automatic discovery for normal users)
                search_dirs.extend([
                    root / "artifacts" / "eduworld-resource-packs" / f"v{mod_ver}" / "packs",
                    root / "artifacts" / "eduworld-resource-packs" / "v1.0.0" / "packs",
                    root / "artifacts" / "eduworld-resource-packs" / "packs",
                    root / "artifacts" / "resource_packs" / f"v{mod_ver}" / "packs",
                    root / "artifacts" / "resource_packs" / "packs",
                    root / "artifacts" / "resource_packs",
                    staging / "packs",
                    pack_mgr.archives_dir,
                ])
                for sdir in search_dirs:
                    if sdir and sdir.is_dir():
                        for fname in (f"{pid}.zip", f"{a_sha}.zip", f"{c_sha}.zip"):
                            if fname:
                                cand = sdir / fname
                                if cand.is_file():
                                    return cand
                return None

            for p in resource_packs_decl.get("packs", []):
                pkey = pack_mgr.pack_key(p["id"], p["version"], p["content_sha256"])
                # R4: Strict content SHA-256 verification to detect tampered/corrupt cached packs
                is_valid_on_disk = pack_mgr.verify_installed_pack_integrity(pkey, p)
                if is_valid_on_disk:
                    staged_pack_keys.append(pkey)
                else:
                    archive = find_archive(p)
                    if not archive:
                        if pack_mgr.is_pack_installed(pkey):
                            raise ResourcePackError(f"기존 설치된 자원팩 '{pkey}' 내용이 변조되었습니다 (해시 불일치). 복원 아카이브가 필요합니다.")
                        raise ResourcePackError(f"필수 자원팩 아카이브를 찾을 수 없습니다: {p['id']} (v{p['version']})")
                    key, _ = pack_mgr.stage_and_verify_pack(staged_packs_dir, p, archive)
                    staged_pack_keys.append(key)

        # Keep the signed G1 release untouched. Materialize its executable
        # Windows server bundle into a separately verified, versioned runtime.
        from .game_artifact_runtime import (
            extract_windows_server_artifact,
            installed_runtime_path,
            verify_extracted_windows_server,
            windows_server_artifact,
        )
        runtime_dest = installed_runtime_path(target_installed_dir, inspection["manifest"])
        runtime_staging = None
        runtime_backup = None
        runtime_committed = False
        if runtime_dest:
            runtime_dest.parent.mkdir(parents=True, exist_ok=True)
            if not verify_extracted_windows_server(staging, inspection["manifest"], runtime_dest):
                runtime_staging = Path(tempfile.mkdtemp(prefix=".staging-", dir=runtime_dest.parent))
                try:
                    extract_windows_server_artifact(staging, inspection["manifest"], runtime_staging)
                except Exception:
                    shutil.rmtree(runtime_staging, ignore_errors=True)
                    raise

        # Atomically swap old module directory with backup rollback guarantee (F1)
        backup_dir = None
        prior_ver = None
        backup_asset_manifest = None
        backup_version_manifest = None

        if module_dest.exists():
            import time
            try:
                prior_manifest = json.loads((module_dest / "manifest.json").read_text(encoding="utf-8"))
                prior_ver = prior_manifest.get("version", "unknown")
            except Exception:
                prior_ver = "unknown"

            # F1: Backup previous asset mappings to guarantee rollback atomicity
            if pack_mgr:
                prior_cur_path = pack_mgr.get_asset_manifest_path(module_id)
                if prior_cur_path and prior_cur_path.is_file():
                    backup_asset_manifest = prior_cur_path.read_text(encoding="utf-8")
                prior_ver_path = pack_mgr.mappings_dir / f"{module_id}@{prior_ver}.asset_manifest.json"
                if prior_ver_path.is_file():
                    backup_version_manifest = prior_ver_path.read_text(encoding="utf-8")

            backup_dir = target_installed_dir / f".{module_id}.backup_{os.getpid()}_{int(time.time() * 1000)}"
            module_dest.rename(backup_dir)

        committed_pack_keys = []
        try:
            if pack_mgr and staged_pack_keys:
                committed_pack_keys = pack_mgr.commit_packs(staged_packs_dir, release_id, staged_pack_keys)

            # F3: Build and save enriched asset_manifest mapping with metadata ONLY AFTER packs are committed
            if pack_mgr and has_resource_packs and resource_packs_decl:
                asset_manifest = pack_mgr.build_asset_manifest(resource_packs_decl)
                pack_mgr.save_asset_manifest(module_id, inspection["version"], asset_manifest)

            if runtime_staging:
                if runtime_dest.exists() or runtime_dest.is_symlink():
                    runtime_backup = runtime_dest.with_name(
                        f".{runtime_dest.name}.backup_{os.getpid()}_{int(time.time() * 1000)}"
                    )
                    runtime_dest.rename(runtime_backup)
                runtime_staging.rename(runtime_dest)
                runtime_committed = True

            shutil.copytree(staging, module_dest)
            if backup_dir and backup_dir.exists():
                # Archive prior release for rollback support
                try:
                    prior_manifest = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
                    prior_ver = prior_manifest.get("version", "unknown")
                    archived_release_dir = root / "서버" / "installed_modules_archived" / f"{module_id}@{prior_ver}"
                    archived_release_dir.parent.mkdir(parents=True, exist_ok=True)
                    if archived_release_dir.exists():
                        shutil.rmtree(archived_release_dir)
                    shutil.copytree(backup_dir, archived_release_dir)
                except Exception:
                    pass
                shutil.rmtree(backup_dir, ignore_errors=True)
        except Exception as exc:
            # F1: Guaranteed Atomic Rollback for both files and host mappings
            if pack_mgr:
                if committed_pack_keys:
                    try:
                        # Undo only references introduced by this attempt.
                        pack_mgr.release_packs(release_id, only_pack_keys=set(committed_pack_keys))
                    except Exception:
                        pass

                # Rollback asset manifest mappings
                new_ver_path = pack_mgr.mappings_dir / f"{module_id}@{inspection['version']}.asset_manifest.json"
                new_ver_path.unlink(missing_ok=True)

                if backup_asset_manifest is not None:
                    # Restore prior current mapping
                    cur_path = pack_mgr.mappings_dir / f"{module_id}.asset_manifest.json"
                    cur_path.write_text(backup_asset_manifest, encoding="utf-8")
                    if backup_version_manifest is not None and prior_ver:
                        ver_path = pack_mgr.mappings_dir / f"{module_id}@{prior_ver}.asset_manifest.json"
                        ver_path.write_text(backup_version_manifest, encoding="utf-8")
                else:
                    # If this was a fresh install (not an update), clean up
                    try:
                        pack_mgr.remove_asset_manifest(module_id)
                    except Exception:
                        pass

            if module_dest.exists():
                shutil.rmtree(module_dest, ignore_errors=True)
            if backup_dir and backup_dir.exists():
                try:
                    backup_dir.rename(module_dest)
                except Exception:
                    shutil.copytree(backup_dir, module_dest)
                    shutil.rmtree(backup_dir, ignore_errors=True)
            if runtime_committed and (runtime_dest.exists() or runtime_dest.is_symlink()):
                if runtime_dest.is_symlink() or not runtime_dest.is_dir():
                    runtime_dest.unlink(missing_ok=True)
                else:
                    shutil.rmtree(runtime_dest, ignore_errors=True)
            if runtime_backup and (runtime_backup.exists() or runtime_backup.is_symlink()):
                runtime_backup.rename(runtime_dest)
            if runtime_staging and (runtime_staging.exists() or runtime_staging.is_symlink()):
                if runtime_staging.is_symlink() or not runtime_staging.is_dir():
                    runtime_staging.unlink(missing_ok=True)
                else:
                    shutil.rmtree(runtime_staging, ignore_errors=True)
            raise RuntimeError(f"모듈 업데이트 설치 중 오류가 발생하여 이전 버전으로 복구되었습니다: {exc}") from exc

        if runtime_backup:
            if runtime_backup.is_symlink() or not runtime_backup.is_dir():
                try:
                    runtime_backup.unlink(missing_ok=True)
                except OSError:
                    pass
            else:
                shutil.rmtree(runtime_backup, ignore_errors=True)


    # Initialize data directory if persists_data is True
    if inspection.get("storage", {}).get("persists_data"):
        data_dir = root / "서버" / "data" / "modules" / module_id
        data_dir.mkdir(parents=True, exist_ok=True)

    # Refresh runtime registry if provided
    if runtime and hasattr(runtime, "registry") and runtime.registry:
        runtime.registry.reload()
        if hasattr(runtime, "_ensure_game"):
            runtime._ensure_game(module_id)

    return {
        "success": True,
        "module_id": module_id,
        "name": inspection["name"],
        "version": inspection["version"],
        "category": inspection["category"],
        "runtime_type": inspection["runtime_type"],
        "signature_status": inspection["signature_status"],
        "has_resource_packs": bool(inspection.get("has_resource_packs")),
    }


def uninstall_module(
    module_id: str,
    project_root: Path,
    installed_dir: Optional[Path] = None,
    runtime: Optional[Any] = None,
    keep_data: bool = True,
) -> Dict[str, Any]:
    """Safely uninstalls an installed module, enforcing data lifecycle separation.

    Default policy keeps saved student/game data intact (or archives it) unless
    the teacher explicitly confirms keep_data=False.
    """
    from .game_registry import BUILTIN_LEGACY_MODULES

    if module_id in BUILTIN_LEGACY_MODULES:
        raise ValueError("기본 내장 게임은 제거할 수 없습니다.")

    root = Path(project_root).resolve()
    target_installed_dir = (
        Path(installed_dir).resolve() if installed_dir else root / "서버" / "installed_modules"
    )
    module_dest = target_installed_dir / module_id

    # 1. Stop running instance and release scope in runtime
    if runtime:
        if hasattr(runtime, "locks") and module_id in runtime.locks:
            with runtime.locks[module_id]:
                runtime.stop(module_id)
                runtime.release(module_id)
                runtime.states.pop(module_id, None)
            runtime.locks.pop(module_id, None)

    # 2. Release resource packs if present
    try:
        manifest_file = module_dest / "manifest.json"
        if manifest_file.is_file():
            mdata = json.loads(manifest_file.read_text(encoding="utf-8"))
            mver = mdata.get("version", "unknown")
            from .game_resource_packs import ResourcePackManager
            pack_mgr = ResourcePackManager(root / "서버" / "data")
            pack_mgr.release_packs(f"{module_id}@{mver}")
            pack_mgr.remove_asset_manifest(module_id)
    except Exception:
        pass

    # 3. Safely remove executable code directory
    if module_dest.exists():
        shutil.rmtree(module_dest)

    runtime_root = target_installed_dir.parent / "installed_runtimes"
    runtime_code_dir = runtime_root / module_id
    if runtime_root.is_symlink():
        raise ValueError("설치 런타임 저장소는 심볼릭 링크일 수 없습니다.")
    try:
        runtime_code_dir.resolve(strict=False).relative_to(runtime_root.resolve(strict=False))
    except ValueError as exc:
        raise ValueError("설치된 실행 파일 경로가 런타임 저장소 밖을 가리킵니다.") from exc
    if runtime_code_dir.is_symlink() or (runtime_code_dir.exists() and not runtime_code_dir.is_dir()):
        runtime_code_dir.unlink(missing_ok=True)
    elif runtime_code_dir.exists():
        shutil.rmtree(runtime_code_dir)

    # 3. Handle data directory with strict lifecycle separation
    data_dir = root / "서버" / "data" / "modules" / module_id
    archived_path = None
    data_removed = False

    if data_dir.exists():
        if keep_data:
            # Move to archived modules directory
            archived_dir = root / "서버" / "data" / "modules_archived"
            archived_dir.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target_archive = archived_dir / f"{module_id}_{timestamp}"
            shutil.move(str(data_dir), str(target_archive))
            archived_path = str(target_archive.relative_to(root)).replace("\\", "/")
        else:
            # Explicit confirmation to purge data
            shutil.rmtree(data_dir)
            data_removed = True

    # 4. Refresh registry
    if runtime and hasattr(runtime, "registry") and runtime.registry:
        runtime.registry.reload()

    return {
        "success": True,
        "module_id": module_id,
        "data_kept": keep_data,
        "data_archived": archived_path,
        "data_purged": data_removed,
    }


# Approved educational sample catalog
APPROVED_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "quiz-cards",
        "name": "플래시 퀴즈 카드",
        "version": "1.0.0",
        "author": "한국교육학술정보원",
        "category": "종합 퀴즈",
        "description": "다양한 교과 플래시 퀴즈를 직접 만들고 푸는 가벼운 정적 학습 게임",
        "runtime_type": "static",
        "signature_status": "static",
        "can_install": True,
        "requires_operator_approval": False,
        "persists_data": False,
        "transports": ["http"],
        "endpoints": {"student": "/index.html", "teacher": "/teacher.html"},
        "package_files": {
            "manifest.json": json.dumps({
                "schema_version": "1.0",
                "id": "quiz-cards",
                "name": "플래시 퀴즈 카드",
                "version": "1.0.0",
                "author": "한국교육학술정보원",
                "category": "종합 퀴즈",
                "description": "다양한 교과 플래시 퀴즈를 직접 만들고 푸는 가벼운 정적 학습 게임",
                "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
                "endpoints": {"student": "/index.html", "teacher": "/teacher.html", "studio": None, "health": None},
                "transports": ["http"],
                "permissions": {"scope_required": False, "allowed_roles": ["teacher", "student"]},
                "storage": {"persists_data": False, "backup_supported": False},
            }, indent=2),
            "index.html": "<!doctype html><meta charset='utf-8'><title>퀴즈 카드</title><h1>플래시 퀴즈 카드 (학생용)</h1><p>카드를 뒤집어 퀴즈를 풀어보세요.</p>",
            "teacher.html": "<!doctype html><meta charset='utf-8'><title>퀴즈 카드 관리</title><h1>플래시 퀴즈 카드 (교사용)</h1><p>문제를 출제하고 카드 세트를 설정합니다.</p>",
        },
    },
    {
        "id": "speed-math",
        "name": "스피드 연산 마스터",
        "version": "1.0.0",
        "author": "전국수학교사모임",
        "category": "수학",
        "description": "제한 시간 내 사칙연산을 빠르게 해결하는 1:1 연산 레이싱 웹 모듈",
        "runtime_type": "static",
        "signature_status": "static",
        "can_install": True,
        "requires_operator_approval": False,
        "persists_data": False,
        "transports": ["http"],
        "endpoints": {"student": "/index.html", "teacher": None},
        "package_files": {
            "manifest.json": json.dumps({
                "schema_version": "1.0",
                "id": "speed-math",
                "name": "스피드 연산 마스터",
                "version": "1.0.0",
                "author": "전국수학교사모임",
                "category": "수학",
                "description": "제한 시간 내 사칙연산을 빠르게 해결하는 1:1 연산 레이싱 웹 모듈",
                "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
                "endpoints": {"student": "/index.html", "teacher": None, "studio": None, "health": None},
                "transports": ["http"],
                "permissions": {"scope_required": False, "allowed_roles": ["student"]},
                "storage": {"persists_data": False, "backup_supported": False},
            }, indent=2),
            "index.html": "<!doctype html><meta charset='utf-8'><title>스피드 연산</title><h1>스피드 연산 마스터</h1><p>화면에 나타나는 문제를 빠르게 계산하세요.</p>",
        },
    },
]


def get_catalog(registry: Optional[Any] = None) -> List[Dict[str, Any]]:
    """Returns available catalog modules with their current installation status."""
    catalog = []
    installed_keys = set(registry.keys()) if registry else set()
    for item in APPROVED_CATALOG:
        entry = {k: v for k, v in item.items() if k != "package_files"}
        entry["installed"] = entry["id"] in installed_keys
        catalog.append(entry)
    return catalog


def install_from_catalog(
    module_id: str,
    project_root: Path,
    installed_dir: Optional[Path] = None,
    runtime: Optional[Any] = None,
    resource_pack_archives: Optional[Any] = None,
) -> Dict[str, Any]:
    """Installs a curated pre-approved module from the built-in catalog (F5)."""
    target_item = next((item for item in APPROVED_CATALOG if item["id"] == module_id), None)
    if not target_item:
        raise ValueError(f"카탈로그에서 모듈을 찾을 수 없습니다: {module_id}")

    # Build zip buffer from catalog files
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname, fcontent in target_item["package_files"].items():
            zf.writestr(fname, fcontent)
    buf.seek(0)

    archives = resource_pack_archives or target_item.get("resource_pack_archives")
    return install_module(
        buf,
        project_root=project_root,
        installed_dir=installed_dir,
        is_operator=True,  # Catalog items are pre-approved
        runtime=runtime,
        resource_pack_archives=archives,
    )


def rollback_module(
    module_id: str,
    target_version: str,
    project_root: Path,
    installed_dir: Optional[Path] = None,
    runtime: Optional[Any] = None,
) -> Dict[str, Any]:
    """Rolls back an installed module to a previously archived version, preserving student data."""
    root = Path(project_root).resolve()
    target_installed_dir = Path(installed_dir).resolve() if installed_dir else root / "서버" / "installed_modules"
    module_dest = target_installed_dir / module_id
    archived_dir = root / "서버" / "installed_modules_archived" / f"{module_id}@{target_version}"

    if not archived_dir.is_dir():
        raise ValueError(f"이전 릴리스 복구 아카이브를 찾을 수 없습니다: {module_id}@{target_version}")

    if runtime and hasattr(runtime, "stop"):
        try:
            runtime.stop(module_id)
        except Exception:
            pass

    current_manifest = None
    current_ver = "unknown"
    if (module_dest / "manifest.json").is_file():
        try:
            current_manifest = json.loads((module_dest / "manifest.json").read_text(encoding="utf-8"))
            current_ver = current_manifest.get("version", "unknown")
        except Exception:
            pass

    # Swap directories with atomic rollback guarantee
    current_backup = target_installed_dir / f".{module_id}.pre_rollback_{int(time.time()*1000)}"
    if module_dest.exists():
        module_dest.rename(current_backup)

    try:
        shutil.copytree(archived_dir, module_dest)
        from .game_resource_packs import ResourcePackManager
        pack_mgr = ResourcePackManager(root / "서버" / "data")

        # Adjust pack references: release current_ver, retain target_ver
        if current_manifest and "resource_packs" in current_manifest:
            try:
                pack_mgr.release_packs(f"{module_id}@{current_ver}")
            except Exception:
                pass

        # Re-activate host asset manifest mapping for target version
        version_mapping_file = pack_mgr.mappings_dir / f"{module_id}@{target_version}.asset_manifest.json"
        if version_mapping_file.is_file():
            shutil.copy2(version_mapping_file, pack_mgr.mappings_dir / f"{module_id}.asset_manifest.json")

        if current_backup.exists():
            shutil.rmtree(current_backup, ignore_errors=True)
    except Exception as exc:
        if module_dest.exists():
            shutil.rmtree(module_dest, ignore_errors=True)
        if current_backup.exists():
            current_backup.rename(module_dest)
        raise RuntimeError(f"롤백 중 오류가 발생하여 기존 버전으로 복구되었습니다: {exc}") from exc

    if runtime and hasattr(runtime, "registry") and runtime.registry:
        runtime.registry.reload()

    return {
        "success": True,
        "module_id": module_id,
        "version": target_version,
        "action": "rollback",
    }
