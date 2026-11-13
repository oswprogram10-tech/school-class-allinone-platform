"""승인 증명서 (plan P6): the online service signs what it approved for the 설치판.

When an approved static game is published to the marketplace, the service signs a
small certificate (game id, version, package SHA-256, runtime type, approval time)
with the marketplace-only Ed25519 key. The 설치판 verifies it with the public key in
``서버/game_crypto.py`` (``verify_market_certificate``) before installing a game it
downloaded, so it can tell "the online service approved exactly these bytes".

The private key is never in the repository. The operator creates it and supplies the
32-byte seed (hex) through ``THINKGROW_MARKET_CERT_SEED`` with its id in
``THINKGROW_MARKET_CERT_KEY_ID``. Without both, no certificate is issued and approval
still works; the share simply carries ``approval_certificate: None``.

``canonical_payload`` must stay byte-identical to the 설치판 copy; the parity test in
``tests/test_market_certificate.py`` signs here and verifies there.
"""
import json
import os
import re

CERTIFICATE_FORMAT = "thinkgrow-market-cert-1"
KEY_ID_ENV = "THINKGROW_MARKET_CERT_KEY_ID"
SEED_ENV = "THINKGROW_MARKET_CERT_SEED"
_KEY_ID = re.compile(r"[a-z0-9][a-z0-9._-]{2,63}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
PAYLOAD_FIELDS = ("format", "key_id", "share_id", "game_id", "version", "package_sha256",
                  "runtime_type", "approved_at")


def canonical_payload(payload):
    """The exact bytes that are signed: sorted keys, no spaces, UTF-8."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def signing_key(environment=None):
    """Return ``(key_id, seed)`` from the environment, or ``None`` when not configured.

    A half or malformed configuration raises so an operator mistake is not silently
    treated as "certificates switched off".
    """
    env = os.environ if environment is None else environment
    key_id = (env.get(KEY_ID_ENV) or "").strip()
    seed_hex = (env.get(SEED_ENV) or "").strip()
    if not key_id and not seed_hex:
        return None
    if not _KEY_ID.fullmatch(key_id):
        raise RuntimeError(f"{KEY_ID_ENV} must be set with a lowercase key id when {SEED_ENV} is set")
    try:
        seed = bytes.fromhex(seed_hex)
    except ValueError:
        seed = b""
    if len(seed) != 32:
        raise RuntimeError(f"{SEED_ENV} must be a 32-byte Ed25519 seed in hex")
    return key_id, seed


def issue(*, share_id, game_id, version, package_sha256, approved_at, key):
    """Sign one certificate for an approved static game. ``key`` is ``(key_id, seed)``."""
    if key is None:
        return None
    key_id, seed = key
    if not _SHA256.fullmatch(str(package_sha256 or "")):
        raise ValueError("package_sha256 must be a lowercase SHA-256 hex digest")
    for name, value in (("share_id", share_id), ("game_id", game_id), ("version", version),
                        ("approved_at", approved_at)):
        if not isinstance(value, str) or not value:
            raise ValueError(f"{name} is required for an approval certificate")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    payload = {
        "format": CERTIFICATE_FORMAT,
        "key_id": key_id,
        "share_id": share_id,
        "game_id": game_id,
        "version": version,
        "package_sha256": package_sha256,
        "runtime_type": "static",
        "approved_at": approved_at,
    }
    signature = Ed25519PrivateKey.from_private_bytes(seed).sign(canonical_payload(payload))
    return {"payload": payload, "signature": signature.hex()}
