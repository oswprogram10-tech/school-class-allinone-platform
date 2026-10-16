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
    ".woff", ".woff2", ".ttf", ".glb", ".gltf", ".md", ".txt", ".sig"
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
    if entry_file not in files_map:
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
    }


def install_module(
    source: Union[bytes, Path, str, io.BytesIO],
    project_root: Path,
    installed_dir: Optional[Path] = None,
    trusted_keys: Optional[Dict[str, str]] = None,
    is_operator: bool = False,
    runtime: Optional[Any] = None,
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

        # Atomically swap old module directory with backup rollback guarantee
        backup_dir = None
        if module_dest.exists():
            import time
            backup_dir = target_installed_dir / f".{module_id}.backup_{os.getpid()}_{int(time.time() * 1000)}"
            module_dest.rename(backup_dir)

        try:
            shutil.copytree(staging, module_dest)
            if backup_dir and backup_dir.exists():
                shutil.rmtree(backup_dir, ignore_errors=True)
        except Exception as exc:
            if module_dest.exists():
                shutil.rmtree(module_dest, ignore_errors=True)
            if backup_dir and backup_dir.exists():
                try:
                    backup_dir.rename(module_dest)
                except Exception:
                    shutil.copytree(backup_dir, module_dest)
                    shutil.rmtree(backup_dir, ignore_errors=True)
            raise RuntimeError(f"모듈 업데이트 설치 중 오류가 발생하여 이전 버전으로 복구되었습니다: {exc}") from exc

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
                try:
                    runtime.stop(module_id)
                except Exception:
                    pass
                try:
                    runtime.release(module_id)
                except Exception:
                    pass
                runtime.states.pop(module_id, None)
            runtime.locks.pop(module_id, None)

    # 2. Safely remove executable code directory
    if module_dest.exists():
        shutil.rmtree(module_dest)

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
) -> Dict[str, Any]:
    """Installs a curated pre-approved module from the built-in catalog."""
    target_item = next((item for item in APPROVED_CATALOG if item["id"] == module_id), None)
    if not target_item:
        raise ValueError(f"카탈로그에서 모듈을 찾을 수 없습니다: {module_id}")

    # Build zip buffer from catalog files
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for fname, fcontent in target_item["package_files"].items():
            zf.writestr(fname, fcontent)
    buf.seek(0)

    return install_module(
        buf,
        project_root=project_root,
        installed_dir=installed_dir,
        is_operator=True,  # Catalog items are pre-approved
        runtime=runtime,
    )
