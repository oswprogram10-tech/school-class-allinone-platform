"""Ed25519 package verification and deterministic package integrity helpers."""
import hashlib
import json
import os
import stat
from pathlib import Path
from types import MappingProxyType
from typing import Dict, Optional, Tuple

# The previous trust anchor is revoked: its private seed was present in source.
# This project-owned public key has a new private key stored outside the repository
# with user-only filesystem permissions. It is not an education-office certificate.
PROJECT_SIGNING_KEY_ID = "think-grow-project-2026-10"
PROJECT_SIGNING_PUBLIC_KEY_HEX = "03e3f10d410859bf31f53024bdb84b2a20a0a429aa6df6f7f8ddb9aefd7edd00"
TRUSTED_SIGNING_KEYS = MappingProxyType({
    PROJECT_SIGNING_KEY_ID: PROJECT_SIGNING_PUBLIC_KEY_HEX,
})


class PackageIntegrityError(ValueError):
    """Raised when package contents cannot be safely and completely hashed."""


def _ed25519_types():
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import (
            Ed25519PrivateKey,
            Ed25519PublicKey,
        )
    except ImportError as exc:
        raise RuntimeError(
            "Ed25519 검증 의존성이 없습니다. requirements.txt의 cryptography를 설치하세요."
        ) from exc
    return Ed25519PrivateKey, Ed25519PublicKey


def ed25519_publickey(seed: bytes) -> bytes:
    """Return the raw Ed25519 public key for a 32-byte private seed."""
    if not isinstance(seed, bytes) or len(seed) != 32:
        raise ValueError("Ed25519 private seed must be exactly 32 bytes.")
    private_type, _ = _ed25519_types()
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    return private_type.from_private_bytes(seed).public_key().public_bytes(
        Encoding.Raw, PublicFormat.Raw
    )


def ed25519_sign(message: bytes, seed: bytes) -> bytes:
    """Sign message with a caller-supplied 32-byte seed; no key is embedded here."""
    if not isinstance(seed, bytes) or len(seed) != 32:
        raise ValueError("Ed25519 private seed must be exactly 32 bytes.")
    private_type, _ = _ed25519_types()
    return private_type.from_private_bytes(seed).sign(message)


def ed25519_verify(signature: bytes, message: bytes, public_key: bytes) -> bool:
    """Verify an Ed25519 signature using the vetted cryptography implementation."""
    if len(signature) != 64 or len(public_key) != 32:
        return False
    _, public_type = _ed25519_types()
    from cryptography.exceptions import InvalidSignature
    try:
        public_type.from_public_bytes(public_key).verify(signature, message)
        return True
    except (InvalidSignature, ValueError):
        return False


def compute_package_digest(module_dir: Path) -> bytes:
    """Hash every regular package file, including hidden files, except root package.sig.

    Paths and file sizes are length-prefixed to avoid ambiguous concatenations. Any
    symlink, special file, or read error fails closed instead of being omitted.
    """
    root = Path(module_dir).resolve()
    if not root.is_dir():
        raise PackageIntegrityError("모듈 경로가 디렉터리가 아닙니다.")

    files = []

    def walk_error(error):
        raise PackageIntegrityError(f"패키지 디렉터리를 읽을 수 없습니다: {error}")

    for current, dirs, names in os.walk(root, topdown=True, followlinks=False, onerror=walk_error):
        current_path = Path(current)
        for dirname in dirs:
            path = current_path / dirname
            if path.is_symlink():
                raise PackageIntegrityError(f"패키지에 디렉터리 심볼릭 링크가 있습니다: {path}")
        for name in names:
            path = current_path / name
            relative = path.relative_to(root).as_posix()
            if relative == "package.sig":
                continue
            try:
                info = path.lstat()
                if not stat.S_ISREG(info.st_mode):
                    raise PackageIntegrityError(f"일반 파일이 아닌 항목이 있습니다: {relative}")
                content = path.read_bytes()
            except OSError as exc:
                raise PackageIntegrityError(f"패키지 파일을 완전히 읽지 못했습니다 ({relative}): {exc}") from exc
            files.append((relative.encode("utf-8"), len(content), hashlib.sha256(content).digest()))

    digest = hashlib.sha256(b"think-grow-game-package-v1\0")
    for relative, size, content_hash in sorted(files, key=lambda item: item[0]):
        digest.update(len(relative).to_bytes(4, "big"))
        digest.update(relative)
        digest.update(size.to_bytes(8, "big"))
        digest.update(content_hash)
    return digest.digest()


def create_package_signature(module_dir: Path, seed: bytes, key_id: str) -> dict:
    """Create a signature document with an explicitly supplied signing key.

    This utility contains no private key. Production signing keys must be managed
    outside the application/repository by the publishing authority.
    """
    public_key = ed25519_publickey(seed)
    digest = compute_package_digest(module_dir)
    signature = ed25519_sign(digest, seed)
    document = {
        "key_id": key_id,
        "public_key": public_key.hex(),
        "signature": signature.hex(),
        "package_digest": digest.hex(),
    }
    (Path(module_dir) / "package.sig").write_text(
        json.dumps(document, indent=2), encoding="utf-8"
    )
    return document


def verify_package_signature(
    module_dir: Path,
    trusted_keys: Optional[Dict[str, str]] = None,
) -> Tuple[bool, str]:
    """Verify the package against the immutable-by-default trusted public keys."""
    keys = TRUSTED_SIGNING_KEYS if trusted_keys is None else trusted_keys
    signature_file = Path(module_dir) / "package.sig"
    try:
        raw = signature_file.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (json.JSONDecodeError, OSError, UnicodeError):
        return False, "package.sig 파일이 없거나 올바른 JSON이 아닙니다."
    if not isinstance(data, dict):
        return False, "package.sig 내용은 JSON 객체여야 합니다."

    key_id = data.get("key_id")
    public_hex = data.get("public_key")
    signature_hex = data.get("signature")
    claimed_digest = data.get("package_digest")
    if not all(isinstance(value, str) and value for value in (key_id, public_hex, signature_hex, claimed_digest)):
        return False, "package.sig에 필수 필드가 누락되었거나 형식이 올바르지 않습니다."
    if key_id not in keys:
        return False, f"신뢰할 수 없는 서명 키 ID입니다: '{key_id}'"
    expected_hex = keys[key_id]
    if not isinstance(expected_hex, str) or public_hex.lower() != expected_hex.lower():
        return False, f"공개키 불일치: key_id '{key_id}'에 등록된 신뢰 공개키와 일치하지 않습니다."

    try:
        public_key = bytes.fromhex(public_hex)
        signature = bytes.fromhex(signature_hex)
        claimed = bytes.fromhex(claimed_digest)
        computed = compute_package_digest(module_dir)
    except (ValueError, PackageIntegrityError, OSError) as exc:
        return False, f"패키지 무결성 검사에 실패했습니다: {exc}"
    if len(public_key) != 32 or len(signature) != 64 or len(claimed) != 32:
        return False, "공개키·서명·다이제스트의 길이가 올바르지 않습니다."
    if claimed != computed:
        return False, "패키지 내용이 서명 생성 이후 변조되었습니다 (패키지 다이제스트 불일치)."
    try:
        if not ed25519_verify(signature, computed, public_key):
            return False, "Ed25519 디지털 서명 검증에 실패했습니다."
    except RuntimeError as exc:
        return False, str(exc)
    return True, key_id


# ---------------------------------------------------------------------------
# 승인 증명서 (plan P6): the online marketplace signs what its reviewers approved.
# ---------------------------------------------------------------------------
# Marketplace-only public keys, separate from the project package-signing key above.
# Empty until the operator creates the marketplace key and adds its public half here
# (key id -> 32-byte public key hex). While empty every certificate is refused.
MARKET_CERT_FORMAT = "thinkgrow-market-cert-1"
TRUSTED_MARKET_CERT_KEYS = MappingProxyType({})
MARKET_CERT_FIELDS = ("format", "key_id", "share_id", "game_id", "version", "package_sha256",
                      "runtime_type", "approved_at")


def market_certificate_payload_bytes(payload: dict) -> bytes:
    """The exact signed bytes; must match ``cloud/market_certificate.canonical_payload``."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def verify_market_certificate(
    certificate,
    package_bytes: bytes,
    *,
    expected_game_id: Optional[str] = None,
    expected_version: Optional[str] = None,
    trusted_keys: Optional[Dict[str, str]] = None,
) -> Tuple[bool, str]:
    """Check that the online service approved exactly these package bytes.

    Returns ``(True, key_id)`` or ``(False, reason)``. Never raises on bad input.
    """
    keys = TRUSTED_MARKET_CERT_KEYS if trusted_keys is None else trusted_keys
    if not isinstance(certificate, dict):
        return False, "승인 증명서가 없습니다."
    payload = certificate.get("payload")
    signature_hex = certificate.get("signature")
    if not isinstance(payload, dict) or not isinstance(signature_hex, str):
        return False, "승인 증명서 형식이 올바르지 않습니다."
    if set(payload) != set(MARKET_CERT_FIELDS) or not all(
            isinstance(payload[name], str) and payload[name] for name in MARKET_CERT_FIELDS):
        return False, "승인 증명서 항목이 올바르지 않습니다."
    if payload["format"] != MARKET_CERT_FORMAT:
        return False, f"지원하지 않는 승인 증명서 형식입니다: {payload['format']}"
    if payload["runtime_type"] != "static":
        return False, "승인 증명서는 정적 게임에만 발급됩니다."
    key_id = payload["key_id"]
    public_hex = keys.get(key_id)
    if not isinstance(public_hex, str):
        return False, f"신뢰할 수 없는 마켓 서명 키입니다: '{key_id}'"
    try:
        public_key = bytes.fromhex(public_hex)
        signature = bytes.fromhex(signature_hex)
    except ValueError:
        return False, "승인 증명서 서명 형식이 올바르지 않습니다."
    try:
        if not ed25519_verify(signature, market_certificate_payload_bytes(payload), public_key):
            return False, "승인 증명서 서명 검증에 실패했습니다."
    except RuntimeError as exc:
        return False, str(exc)
    if not isinstance(package_bytes, (bytes, bytearray)):
        return False, "확인할 패키지가 없습니다."
    if hashlib.sha256(bytes(package_bytes)).hexdigest() != payload["package_sha256"]:
        return False, "내려받은 패키지가 승인된 패키지와 다릅니다 (SHA-256 불일치)."
    if expected_game_id is not None and payload["game_id"] != expected_game_id:
        return False, "승인 증명서의 게임 ID가 패키지와 다릅니다."
    if expected_version is not None and payload["version"] != expected_version:
        return False, "승인 증명서의 버전이 패키지와 다릅니다."
    return True, key_id
