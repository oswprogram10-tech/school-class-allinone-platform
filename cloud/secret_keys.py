"""Shared server-only key material for cloud assessment services."""
import hashlib
import os
from pathlib import Path
import secrets
import threading


_KEY_LOCK = threading.Lock()


def master_key(settings):
    """Load the stable master key used by cloud services, creating only emulator state."""
    configured = os.environ.get("THINKGROW_SECRET_MASTER_KEY")
    if configured:
        return hashlib.sha256(configured.encode("utf-8")).digest()
    if getattr(settings, "mode", None) != "emulator":
        raise RuntimeError("THINKGROW_SECRET_MASTER_KEY is not configured")

    key_file = Path(__file__).resolve().parents[1] / "tmp" / "firebase-runtime" / "master.key"
    with _KEY_LOCK:
        key_file.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(key_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            key = secrets.token_bytes(32)
            with os.fdopen(fd, "wb") as stream:
                stream.write(key)
                stream.flush()
                os.fsync(stream.fileno())
        key = key_file.read_bytes()
        return key if len(key) == 32 else hashlib.sha256(key).digest()
