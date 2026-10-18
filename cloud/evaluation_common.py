"""Small shared validation and serialization helpers for evaluation services."""
import json

from .identity import IdentityError


def _text(value, label, limit, required=True):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value.strip()


def _iso(value):
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def _canonical(data):
    def _default(obj):
        if hasattr(obj, "isoformat"):
            return obj.isoformat()
        if isinstance(obj, set):
            return sorted(list(obj))
        return str(obj)
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=_default)
