"""Test-only copy of the package-signing helpers."""

# Copied from 서버/game_crypto.py (origin/main 4abb3931) for card LANRM-2a, because 서버/ is being removed; cloud/ has no signer.
import hashlib
import json
import os
import stat
from pathlib import Path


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
