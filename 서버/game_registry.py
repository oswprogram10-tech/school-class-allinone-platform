"""Game Module Registry: discovery, validation, and metadata management."""
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
from typing import Dict, List, Optional, Any

from .game_manifest import (
    validate_manifest_dict,
    validate_module_files,
    load_and_validate_manifest,
    ManifestError,
    ManifestSecurityError,
)
from .game_ports import LEGACY_FIXED_PORTS, PortPool
from .game_artifact_runtime import installed_runtime_path, verify_extracted_windows_server


@dataclass(frozen=True)
class LegacyGameSpec:
    """Backward compatibility wrapper matching the original GameSpec class in game_runtime.py."""
    id: str
    title: str
    port: int
    teacher: str
    student: str
    transport: str


@dataclass
class GameModuleDescriptor:
    """Structured in-memory representation of an active game module."""
    id: str
    name: str
    version: str
    author: str
    description: str
    category: str
    runtime_type: str  # "static", "node_builtin", "node_packaged"
    entry_file: str
    endpoints: Dict[str, Optional[str]]
    transports: List[str]
    permissions: Dict[str, Any]
    storage: Dict[str, Any]
    is_builtin: bool
    module_dir: Optional[Path]
    manifest: Dict[str, Any]
    port: Optional[int] = None
    asset_manifest: Optional[Dict[str, str]] = None
    has_resource_packs: bool = False
    runtime_dir: Optional[Path] = None

    @property
    def title(self) -> str:
        return self.name

    @property
    def teacher(self) -> Optional[str]:
        return self.endpoints.get("teacher")

    @property
    def student(self) -> str:
        return self.endpoints.get("student", "/student/")

    @property
    def studio(self) -> Optional[str]:
        return self.endpoints.get("studio")

    @property
    def health(self) -> Optional[str]:
        return self.endpoints.get("health")

    @property
    def transport(self) -> str:
        return self.transports[0] if self.transports else "http"

    def to_legacy_spec(self) -> LegacyGameSpec:
        """Converts this descriptor to a LegacyGameSpec for backward-compatible consumers."""
        return LegacyGameSpec(
            id=self.id,
            title=self.name,
            port=self.port or 0,
            teacher=self.teacher or "",
            student=self.student,
            transport=self.transport,
        )


# Built-in definitions
BUILTIN_LEGACY_MODULES: Dict[str, Dict[str, Any]] = {
    "alley8": {
        "schema_version": "1.0",
        "id": "alley8",
        "name": "8번 골목",
        "version": "1.0.0",
        "author": "생각쑥쑥",
        "description": "골목을 탐험하며 문제를 해결하는 협동 런닝 게임",
        "category": "체육/모험",
        "runtime": {
            "type": "node_builtin",
            "entry_file": "server.js",
            "min_node_version": ">=22.5.0",
            "bundled_dependencies": True,
        },
        "endpoints": {
            "teacher": "/teacher/",
            "student": "/student/",
            "studio": None,
            "health": "/api/health",
        },
        "transports": ["websocket", "http"],
        "permissions": {
            "scope_required": True,
            "allowed_roles": ["teacher", "student"],
        },
        "storage": {
            "persists_data": True,
            "data_dir": "data/",
            "backup_supported": True,
        },
    },
    "donut": {
        "schema_version": "1.0",
        "id": "donut",
        "name": "도넛 카운티",
        "version": "1.0.0",
        "author": "생각쑥쑥",
        "description": "도넛 구멍을 키우며 미션을 달성하는 물리 퍼즐 게임",
        "category": "창의/퍼즐",
        "runtime": {
            "type": "node_builtin",
            "entry_file": "server.js",
            "min_node_version": ">=22.5.0",
            "bundled_dependencies": True,
        },
        "endpoints": {
            "teacher": "/teacher.html",
            "student": "/student.html",
            "studio": None,
            "health": "/api/health",
        },
        "transports": ["sse", "http"],
        "permissions": {
            "scope_required": True,
            "allowed_roles": ["teacher", "student"],
        },
        "storage": {
            "persists_data": True,
            "data_dir": "data/",
            "backup_supported": True,
        },
    },
    "pico": {
        "schema_version": "1.0",
        "id": "pico",
        "name": "피코 파크",
        "version": "1.0.0",
        "author": "생각쑥쑥",
        "description": "모둠 협동으로 퍼즐과 미로를 탈출하는 멀티플레이 게임",
        "category": "협동/퍼즐",
        "runtime": {
            "type": "node_builtin",
            "entry_file": "server.js",
            "min_node_version": ">=22.5.0",
            "bundled_dependencies": True,
        },
        "endpoints": {
            "teacher": "/dashboard",
            "student": "/student.html",
            "studio": "/play/pico/studio",
            "health": "/api/health",
        },
        "transports": ["websocket", "http"],
        "permissions": {
            "scope_required": True,
            "allowed_roles": ["teacher", "student"],
        },
        "storage": {
            "persists_data": True,
            "data_dir": "data/",
            "backup_supported": True,
        },
    },
    "edu-runner-3d": {
        "schema_version": "1.0",
        "id": "edu-runner-3d",
        "name": "에듀런 3D",
        "version": "1.0.0",
        "author": "사용자 제작 (Antigravity)",
        "description": "문제를 풀며 달리는 3D 협동 OX 러닝 게임",
        "category": "수학/과학/체육",
        "runtime": {
            "type": "node_builtin",
            "entry_file": "server.js",
            "min_node_version": ">=22.5.0",
            "bundled_dependencies": True,
        },
        "endpoints": {
            "teacher": "/teacher.html",
            "student": "/",
            "studio": None,
            "health": "/api/health",
        },
        "transports": ["http", "websocket"],
        "permissions": {
            "scope_required": True,
            "allowed_roles": ["teacher", "student"],
        },
        "storage": {
            "persists_data": True,
            "data_dir": "data/",
            "backup_supported": True,
        },
    },
    "fraction_blitz": {
        "schema_version": "1.0",
        "id": "fraction_blitz",
        "name": "분수 블리츠",
        "version": "1.0.0",
        "author": "생각쑥쑥",
        "description": "분수 덧셈과 뺄셈을 빠르게 계산하는 스피드 미니게임",
        "category": "수학",
        "runtime": {
            "type": "static",
            "entry_file": "index.html",
            "bundled_dependencies": True,
        },
        "endpoints": {
            "teacher": None,
            "student": "/index.html",
            "studio": None,
            "health": None,
        },
        "transports": ["http"],
        "permissions": {
            "scope_required": False,
            "allowed_roles": ["student"],
        },
        "storage": {
            "persists_data": False,
            "data_dir": "data/",
            "backup_supported": False,
        },
    },
    "word_match": {
        "schema_version": "1.0",
        "id": "word_match",
        "name": "어휘 매칭",
        "version": "1.0.0",
        "author": "생각쑥쑥",
        "description": "교과 단어와 뜻을 올바르게 연결하는 낱말 퍼즐 게임",
        "category": "국어/어휘",
        "runtime": {
            "type": "static",
            "entry_file": "index.html",
            "bundled_dependencies": True,
        },
        "endpoints": {
            "teacher": None,
            "student": "/index.html",
            "studio": None,
            "health": None,
        },
        "transports": ["http"],
        "permissions": {
            "scope_required": False,
            "allowed_roles": ["student"],
        },
        "storage": {
            "persists_data": False,
            "data_dir": "data/",
            "backup_supported": False,
        },
    },
}


class GameRegistry:
    """Central registry of discovered and built-in game modules."""

    def __init__(self, project_root: Path,
                 installed_modules_dir: Optional[Path] = None,
                 port_pool: Optional[PortPool] = None,
                 load_builtins: bool = True,
                 trusted_keys: Optional[Dict[str, str]] = None):
        self.project_root = Path(project_root).resolve()
        self.installed_dir = (
            Path(installed_modules_dir).resolve()
            if installed_modules_dir is not None
            else self.project_root / "서버" / "installed_modules"
        )
        self.port_pool = port_pool or PortPool()
        self.modules: Dict[str, GameModuleDescriptor] = {}
        self.load_builtins = load_builtins
        # Optional trust injection is for controlled tests/embedding only. The
        # application default remains the built-in public-key trust store.
        self.trusted_keys = trusted_keys
        self.reload()

    def reload(self):
        """Scans installed modules and built-ins, rebuilding the module catalog."""
        new_modules = {}

        # 1. Load built-ins
        if self.load_builtins:
            for key, raw in BUILTIN_LEGACY_MODULES.items():
                # Determine built-in directory
                if raw["runtime"]["type"] == "static":
                    module_dir = self.project_root / "게임_서버" / "games" / key
                else:
                    module_dir = self.project_root / "교사용_프로그램" / key

                # Check if on-disk manifest.json exists and load it
                manifest_file = module_dir / "manifest.json"
                if manifest_file.is_file():
                    try:
                        validated = load_and_validate_manifest(module_dir, is_builtin=True)
                    except Exception:
                        validated = validate_manifest_dict(raw)
                else:
                    validated = validate_manifest_dict(raw)

                port = LEGACY_FIXED_PORTS.get(key)
                if port is None and validated["runtime"]["type"] in ("node_builtin", "node_packaged"):
                    try:
                        port = self.port_pool.get_port(key)
                    except OSError:
                        # Keep the catalog available when the configured range is temporarily full;
                        # the runtime retries allocation when the teacher starts this module.
                        port = None
                new_modules[key] = GameModuleDescriptor(
                    id=key,
                    name=validated["name"],
                    version=validated["version"],
                    author=validated["author"],
                    description=validated["description"],
                    category=validated["category"],
                    runtime_type=validated["runtime"]["type"],
                    entry_file=validated["runtime"]["entry_file"],
                    endpoints=validated["endpoints"],
                    transports=validated["transports"],
                    permissions=validated["permissions"],
                    storage=validated["storage"],
                    is_builtin=True,
                    module_dir=module_dir if module_dir.exists() else None,
                    manifest=validated,
                    port=port,
                )

        # 2. Discover installed modules in installed_dir
        if self.installed_dir.is_dir():
            for item in sorted(self.installed_dir.iterdir()):
                if not item.is_dir():
                    continue
                manifest_file = item / "manifest.json"
                if not manifest_file.is_file():
                    continue

                try:
                    manifest = load_and_validate_manifest(
                        manifest_file,
                        module_dir=item,
                        is_builtin=False,
                        trusted_keys=self.trusted_keys,
                    )
                    module_id = manifest["id"]
                    runtime_dir = installed_runtime_path(self.installed_dir, manifest)
                    if runtime_dir and not verify_extracted_windows_server(item, manifest, runtime_dir):
                        raise ManifestSecurityError("분리된 서버 실행 파일이 서명된 Windows artifact와 다르거나 설치되지 않았습니다.")

                    # Duplicate check
                    if module_id in new_modules:
                        # Skip duplicate with warning
                        continue

                    # Allocate loopback port if server runtime
                    port = None
                    if manifest["runtime"]["type"] in ("node_builtin", "node_packaged"):
                        try:
                            port = self.port_pool.get_port(module_id, legacy=False)
                        except OSError:
                            port = None

                    asset_manifest = None
                    has_resource_packs = "resource_packs" in manifest
                    # R1: Check host-managed mappings first (outside signed package)
                    host_mapping_file = self.project_root / "서버" / "data" / "resource_packs" / "mappings" / f"{module_id}.asset_manifest.json"
                    if host_mapping_file.is_file():
                        try:
                            asset_manifest = json.loads(host_mapping_file.read_text(encoding="utf-8"))
                            has_resource_packs = True
                        except (OSError, json.JSONDecodeError):
                            pass
                    elif (item / "asset_manifest.json").is_file():
                        try:
                            asset_manifest = json.loads((item / "asset_manifest.json").read_text(encoding="utf-8"))
                            has_resource_packs = True
                        except (OSError, json.JSONDecodeError):
                            pass

                    new_modules[module_id] = GameModuleDescriptor(
                        id=module_id,
                        name=manifest["name"],
                        version=manifest["version"],
                        author=manifest["author"],
                        description=manifest["description"],
                        category=manifest["category"],
                        runtime_type=manifest["runtime"]["type"],
                        entry_file=manifest["runtime"]["entry_file"],
                        endpoints=manifest["endpoints"],
                        transports=manifest["transports"],
                        permissions=manifest["permissions"],
                        storage=manifest["storage"],
                        is_builtin=False,
                        module_dir=item,
                        manifest=manifest,
                        port=port,
                        asset_manifest=asset_manifest,
                        has_resource_packs=has_resource_packs,
                        runtime_dir=runtime_dir,
                    )
                except (ManifestError, ManifestSecurityError):
                    # Bad or unverified manifest: safely skip without crashing registry
                    continue

        self.modules = new_modules

    def get(self, module_id: str) -> Optional[GameModuleDescriptor]:
        return self.modules.get(module_id)

    def __getitem__(self, module_id: str) -> GameModuleDescriptor:
        return self.modules[module_id]

    def __contains__(self, module_id: str) -> bool:
        return module_id in self.modules

    def keys(self):
        return self.modules.keys()

    def values(self):
        return self.modules.values()

    def items(self):
        return self.modules.items()

    def __iter__(self):
        return iter(self.modules)

    def __len__(self):
        return len(self.modules)

    def to_legacy_games_dict(self) -> Dict[str, LegacyGameSpec]:
        """Provides a dictionary mapping compatible with the legacy GAMES constant."""
        result = {}
        for k, v in self.modules.items():
            # Legacy GAMES were server-based games with ports
            if v.port is not None and v.port > 0:
                result[k] = v.to_legacy_spec()
        return result
