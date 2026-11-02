"""Adapter projecting G1 contract v2 manifests into host game module descriptor format (F5)."""
from __future__ import annotations
from typing import Any, Dict


def adapt_v2_manifest_to_host(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Projects a validated G1 contract v2 manifest dictionary into host registry/installer format."""
    identity = raw.get("identity", {})
    game_id = identity.get("game_id", raw.get("id", ""))
    version = identity.get("version", raw.get("version", "1.0.0"))
    publisher_id = identity.get("publisher_id", raw.get("author", "unknown"))

    entrypoints = raw.get("entrypoints", {})
    artifacts = raw.get("artifacts", {})
    runtimes = raw.get("compatibility", {}).get("runtimes", [])

    # Determine host runtime type
    if (
        artifacts.get("windows_local_server")
        or artifacts.get("cloud_server")
        or raw.get("runtime", {}).get("type") in ("node_builtin", "node_packaged")
    ):
        runtime_type = raw.get("runtime", {}).get("type", "node_packaged")
    elif any(r.get("type") == "webview" for r in runtimes) or raw.get("runtime", {}).get("type") == "static":
        runtime_type = "static"
    else:
        runtime_type = raw.get("runtime", {}).get("type", "node_packaged")

    entry_file = (
        raw.get("runtime", {}).get("entry_file")
        or entrypoints.get("server")
        or ("server-entry.js" if artifacts.get("windows_local_server") else None)
        or entrypoints.get("static")
        or entrypoints.get("student")
        or "server.js"
    )

    endpoints = {
        "student": entrypoints.get("student") or "/index.html",
        "teacher": entrypoints.get("teacher") or "/teacher.html",
        "studio": entrypoints.get("studio") or "/studio.html",
        "health": entrypoints.get("server_health") or "/api/health",
    }
    if not endpoints["student"].startswith("/"):
        endpoints["student"] = "/" + endpoints["student"]
    if not endpoints["teacher"].startswith("/"):
        endpoints["teacher"] = "/" + endpoints["teacher"]
    if not endpoints["health"].startswith("/"):
        endpoints["health"] = "/" + endpoints["health"]

    caps = raw.get("capabilities", {})
    transports = list(raw.get("transports") or ["http"])
    if "websocket" in caps.get("network_origins", []) or "websocket" in transports:
        if "websocket" not in transports:
            transports.append("websocket")
    if "sse" not in transports:
        transports.append("sse")

    persistence = raw.get("persistence", {})
    storage = {
        "persists_data": True if persistence else raw.get("storage", {}).get("persists_data", False),
        "data_dir": f"data/{game_id}",
        "backup_supported": True,
    }

    permissions = {
        "scope_required": True,
        "allowed_roles": ["teacher", "student"],
    }

    adapted = dict(raw)
    adapted.update({
        "schema_version": raw.get("schema_version", "2.0"),
        "id": game_id,
        "name": raw.get("name", game_id),
        "version": version,
        "author": raw.get("author", publisher_id),
        "description": raw.get("description", ""),
        "category": raw.get("category", "학습 게임"),
        "runtime": {
            "type": runtime_type,
            "entry_file": entry_file,
            "bundled_dependencies": True,
            "managed_state": "thinkgrow.local-state/1" if runtime_type in ("node_builtin", "node_packaged") else None,
        },
        "endpoints": endpoints,
        "transports": transports,
        "permissions": permissions,
        "storage": storage,
    })
    return adapted
