"""Read-only projection of legacy manifest v1 data into the v2 planning vocabulary.

This adapter does not upgrade a package, assert platform support, or make it publishable.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from 서버.game_crypto import TRUSTED_SIGNING_KEYS, compute_package_digest, verify_package_signature
from 서버.game_manifest import validate_manifest_dict


def adapt_v1_manifest(manifest: dict[str, Any], module_dir: Path) -> dict[str, Any]:
    """Return a non-publishable compatibility view for one validated v1 package."""
    normalized = validate_manifest_dict(manifest)
    module_dir = Path(module_dir)
    digest = compute_package_digest(module_dir).hex()
    module_id = normalized["id"]
    version = normalized["version"]
    signature_status = "unsigned"
    if (module_dir / "package.sig").is_file():
        verified, _ = verify_package_signature(module_dir, trusted_keys=dict(TRUSTED_SIGNING_KEYS))
        signature_status = "verified" if verified else "invalid"

    return {
        "format": "thinkgrow.game-module.legacy-view.v1",
        "publishable": False,
        "identity": {
            "publisher_id": "legacy",
            "game_id": module_id,
            "version": version,
            "release_id": f"legacy/{module_id}@{version}",
            "package_sha256": digest,
            "signature_status": signature_status,
        },
        "runtime": {
            "type": normalized["runtime"]["type"],
            "entry_file": normalized["runtime"]["entry_file"],
        },
        "entrypoints": {
            "student": normalized["endpoints"]["student"],
            "teacher": normalized["endpoints"]["teacher"],
            "studio": normalized["endpoints"]["studio"],
            "health": normalized["endpoints"]["health"],
        },
        "declared_capabilities": {
            "scope_required": normalized["permissions"]["scope_required"],
            "allowed_roles": list(normalized["permissions"]["allowed_roles"]),
            "transports": list(normalized["transports"]),
        },
        "persistence": {
            "persists_data": normalized["storage"]["persists_data"],
            "data_dir": normalized["storage"]["data_dir"],
            "backup_supported": normalized["storage"]["backup_supported"],
        },
        "modes": {
            "cloud": "unverified",
            "classroom": "unverified",
            "solo": "unverified",
        },
        "limitations": [
            "v1 does not declare publisher-scoped identity or a content-addressed catalog release.",
            "v1 does not prove cloud, classroom, or solo compatibility.",
            "A static runtime does not imply offline solo support.",
        ],
    }