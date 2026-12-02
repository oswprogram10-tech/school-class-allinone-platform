"""Shared validation and timestamp helpers for learning services."""

from datetime import datetime

from .identity import IdentityError


def text(value, label, limit=2000, required=True):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value.strip()


def safe_id(value, label):
    val = text(value, label, 128)
    if any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for char in val):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return val


def iso(value):
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def created_at_sort_key(row):
    """Sort key for newest-first lists: documents without a usable created_at sort last."""
    value = row.get("created_at")
    try:
        if hasattr(value, "timestamp"):
            return (1, float(value.timestamp()))
        if isinstance(value, str) and value:
            return (1, datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())
    except (TypeError, ValueError, OverflowError, OSError):
        pass
    return (0, 0.0)
