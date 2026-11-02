"""Validation for architecture-bound Node native modules in signed game artifacts."""
from __future__ import annotations
import hashlib
import re
import struct
from typing import Any

PE_MACHINES = {"win-x64": 0x8664, "win-arm64": 0xAA64}
_HEX_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def pe_machine(data: bytes) -> int:
    if not isinstance(data, (bytes, bytearray)) or len(data) < 0x40 or data[:2] != b"MZ":
        raise ValueError("Native Node module must be a PE executable image")
    header = struct.unpack_from("<I", data, 0x3C)[0]
    if header > len(data) - 6 or data[header:header + 4] != b"PE\0\0":
        raise ValueError("Native Node module has no valid PE header")
    return struct.unpack_from("<H", data, header + 4)[0]


def validate_native_module(data: bytes, spec: dict[str, Any]) -> None:
    required = {"path", "sha256", "bytes", "architecture", "purpose"}
    if not isinstance(spec, dict) or set(spec) != required:
        raise ValueError("Native module declaration has unexpected fields")
    if not isinstance(spec["path"], str) or not spec["path"].lower().endswith(".node"):
        raise ValueError("Only .node modules may be declared as native modules")
    if (not isinstance(spec["bytes"], int) or isinstance(spec["bytes"], bool)
            or spec["bytes"] != len(data) or spec["bytes"] < 1):
        raise ValueError("Native module byte length does not match its declaration")
    if not isinstance(spec["sha256"], str) or not _HEX_SHA256.fullmatch(spec["sha256"]):
        raise ValueError("Native module SHA-256 declaration is invalid")
    if hashlib.sha256(data).hexdigest() != spec["sha256"]:
        raise ValueError("Native module SHA-256 does not match its declaration")
    if spec["architecture"] not in PE_MACHINES:
        raise ValueError("Native module architecture is unsupported")
    if pe_machine(data) != PE_MACHINES[spec["architecture"]]:
        raise ValueError("Native module PE architecture does not match its declaration")
    if not isinstance(spec["purpose"], str) or not spec["purpose"].strip() or len(spec["purpose"]) > 200:
        raise ValueError("Native module purpose must be documented")
