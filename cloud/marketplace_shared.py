"""Constants and small pure helpers shared by the marketplace modules.

This module must not import any other ``marketplace*`` module (keeps the split cycle-free).
"""
import re
import unicodedata

from .identity import IdentityError


BUILTIN_GAME_VERSION = "1.0.0"


def _game_assignment_visible(assignment):
    """Game reflection assignments report ``assignment_status``, not ``status``."""
    status = assignment.get("assignment_status") or assignment.get("status")
    return status == "published"


def shared_game_storage_prefix(share_id, package_hash):
    """Shared game ZIP location; mirrors the existing game-service storage contract."""
    if not re.fullmatch(r"[0-9a-f]{32}", str(share_id or "")):
        raise IdentityError("공유 게임 ID가 올바르지 않습니다.", 500, "SHARED_GAME_STORAGE_INVALID")
    if not re.fullmatch(r"[0-9a-f]{64}", str(package_hash or "")):
        raise IdentityError("공유 게임 해시가 올바르지 않습니다.", 500, "SHARED_GAME_STORAGE_INVALID")
    return f"game-shares/{share_id}/{package_hash}/"


PAGE_SIZES = (10, 20, 50)
DEFAULT_PAGE_SIZE = 20
MAX_SCAN_PER_REQUEST = 400  # per-type scan bound per request; cursors continue across pages
READY_SOURCES = frozenset({"approved_catalog", "trusted_signature", "approved_submission"})

_SHARE_TEXT_LIMIT = 200

# Comparison-report A14/A16: teacher-private collections and the copy-and-assign
# idempotency ledger. Collection items only keep references and display metadata;
# every read and every copy revalidates the source through the normal share routes.
COLLECTION_KINDS = frozenset({"favorites", "folder", "lesson"})
COLLECTION_NAME_LIMIT = 80
COLLECTION_DESCRIPTION_LIMIT = 300
COLLECTION_ITEM_LIMIT = 500
COLLECTION_SCAN_LIMIT = 2000
COPY_JOB_PENDING_STALE_SECONDS = 600
COPY_JOB_KEY_PATTERN = re.compile(r"[A-Za-z0-9_.:-]{8,200}")
DURATION_FILTERS = frozenset({"", "unknown", "under20", "20to40", "over40"})
REVIEW_FILTERS = frozenset({"", "reviewed", "not_reviewed", "unknown", "pending_review"})


def _metadata_text_list(value):
    """Return a display list for optional classroom-fit metadata.

    ``None`` means the author did not record the field. An explicit empty list
    means the author recorded "none required"; the two states stay distinct so
    search never invents a value.
    """
    if value is None:
        return None
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return None
    result, seen = [], set()
    for item in value:
        if not isinstance(item, str):
            continue
        text = " ".join(item.split()).strip()
        key = text.casefold()
        if not text or len(text) > 100 or key in seen:
            continue
        seen.add(key)
        result.append(text)
    return result


def _metadata_minutes(value):
    if type(value) is int:
        return value if 1 <= value <= 600 else None
    if isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
        return number if 1 <= number <= 600 else None
    return None


def _duration_bucket(minutes):
    if minutes is None:
        return "unknown"
    if minutes <= 20:
        return "under20"
    if minutes <= 40:
        return "20to40"
    return "over40"


def normalize_search_text(*values):
    """Korean-friendly normalization: NFKC, lowercase, strip spaces/punctuation."""
    parts = []
    for value in values:
        if not value:
            continue
        if not isinstance(value, str):
            value = str(value)
        normalized = unicodedata.normalize("NFKC", value).lower()
        normalized = re.sub(r"[\s,.;:!?()\[\]{}<>'\"\-_/\\|]+", "", normalized)
        if normalized:
            parts.append(normalized)
    return " ".join(parts)


def search_blob_from_fields(title="", description="", subject="", grade_band="",
                            unit="", tags="", category="", problem_type=""):
    tags_text = " ".join(tags) if isinstance(tags, (list, tuple)) else (tags or "")
    return normalize_search_text(title, description, subject, grade_band, unit,
                                 tags_text, category, problem_type)


def _iso_text(value):
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)
