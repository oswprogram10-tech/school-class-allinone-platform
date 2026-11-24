"""Firestore-backed Realtime Game Rooms, State Sync/Recovery, and Module Lifecycle Service for Phase 5.

Adheres to Cloud Run stateless constraints:
- Each class has an independent room and bundled-engine runtime lease.
- Game room and participant states persisted in Firestore `gameRooms` for seamless reconnection recovery.
- Cloud Run allows static educational modules whose stable content matches the
  server-managed approved catalog or whose package carries a valid signature
  from the current trusted key set; arbitrary executables are rejected.
- Per-teacher installation IDs keep rooms, versions, backups, and rollback
  history isolated while preserving legacy source-id rows.
- Atomic module installation with previous-version rollback.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import io
import json
import mimetypes
import os
import random
import re
import secrets
import stat
import threading
import time
import uuid
import zipfile
from urllib.parse import quote, unquote

from firebase_admin import storage

from .identity import IdentityError, _timestamp
from .marketplace import search_blob_from_fields, shared_game_storage_prefix as _shared_game_storage_prefix
from .marketplace_covers import drop_quietly
from .marketplace_payments import require_marketplace_access
from .game_package import (
    inspect_package as _inspect_game_package,
    inspect_package_signature as _inspect_package_signature,
    package_content_hash as _package_content_hash,
    package_content_hash_from_files as _package_content_hash_from_files,
    package_inline_script_findings as _package_inline_script_findings,
)
from . import game_scanning
from . import local_compat
from . import market_certificate
from .rate_limiter import check_rate_limit, record_failed_attempt, clear_failed_attempts
from .growth_timeline import KNOWN_GAMES as _KNOWN_GAMES

# Server-graded question-game results are only reported from sessions the
# teacher has finished. A running session is still changing and is not evidence.
VERIFIED_CONTENT_SESSION_STATUSES = frozenset({"completed", "stopped", "ended"})


def _report_iso(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    return str(value)


def _report_sort_key(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.timestamp()
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.timestamp()


def _report_later(current, candidate):
    """True when candidate is a strictly later, comparable timestamp."""
    candidate_key = _report_sort_key(candidate)
    if candidate_key is None:
        return False
    current_key = _report_sort_key(current)
    return current_key is None or candidate_key > current_key


def _report_earlier(current, candidate):
    """True when candidate is a strictly earlier, comparable timestamp."""
    candidate_key = _report_sort_key(candidate)
    if candidate_key is None:
        return False
    current_key = _report_sort_key(current)
    return current_key is None or candidate_key < current_key


def _game_report_label(game_id):
    known = _KNOWN_GAMES.get(game_id)
    if known:
        return known[0], known[1]
    spec = BUILTIN_GAMES.get(game_id)
    if spec:
        return spec.get("title") or game_id, None
    return game_id, None


def _safe_id(value, label):
    if not isinstance(value, str) or not value.strip():
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    val = value.strip()
    if any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in val):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return val


def _timing_safe_match(a, b):
    if not isinstance(a, str) or not isinstance(b, str):
        return False
    return hmac.compare_digest(a.strip(), b.strip())


def _module_content_url(module_id, path):
    candidate = str(path or "index.html").replace("\\", "/").lstrip("/")
    parts = candidate.split("/")
    if not candidate or any(part in {"", ".", ".."} or ":" in part for part in parts):
        candidate = "index.html"
    return f"/api/games/{module_id}/content/{quote(candidate, safe='/')}"


GAME_CONTENT_GRANTS = "gameContentGrants"
GAME_CONTENT_GRANT_SECONDS = 2 * 60 * 60
GAME_REVOKED_MESSAGE = "검토 결과 이 게임의 사용이 중단되었습니다."
_GRANT_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{16,64}")

# Short in-process cache of room status for the student "is my game still open?"
# checks. One Firestore read per room per TTL instead of one per student poll.
ROOM_LIVE_CACHE_SECONDS = 5.0
ROOM_LIVE_CACHE_MAX = 512
_room_live_cache = {}
_room_live_lock = threading.Lock()


def _clear_room_cache(doc_id=None):
    """Drop one room (doc id ``{game_id}__{class_id}``) or every room from the cache."""
    with _room_live_lock:
        if doc_id is None:
            _room_live_cache.clear()
        else:
            _room_live_cache.pop(doc_id, None)


def _room_live(db, game_id, class_id, run_id=None):
    """(running, room_run_id) for a room, cached for a few seconds.

    ``run_id`` given: running is also False when the room now belongs to another run.
    A missing room counts as not running.
    """
    doc_id = f"{game_id}__{class_id}"
    now = time.monotonic()
    with _room_live_lock:
        hit = _room_live_cache.get(doc_id)
        if hit and hit[0] <= now:
            hit = None
    if hit is not None:
        status, room_run_id = hit[1], hit[2]
    else:
        snap = db.collection("gameRooms").document(doc_id).get()
        data = (snap.to_dict() or {}) if snap.exists else {}
        status, room_run_id = data.get("status"), data.get("run_id")
        with _room_live_lock:
            if len(_room_live_cache) >= ROOM_LIVE_CACHE_MAX and doc_id not in _room_live_cache:
                for key in [k for k, v in _room_live_cache.items() if v[0] <= now]:
                    del _room_live_cache[key]
                while len(_room_live_cache) >= ROOM_LIVE_CACHE_MAX:
                    _room_live_cache.pop(next(iter(_room_live_cache)))
            _room_live_cache[doc_id] = (now + ROOM_LIVE_CACHE_SECONDS, status, room_run_id)
    running = status == "running" and (run_id is None or run_id == room_run_id)
    return running, room_run_id


def _module_grant_url(module_id, token, path):
    """Content URL that carries the grant token as a path segment.

    The content response is CSP-sandboxed (opaque origin), so session cookies are
    not sent with sub-requests; relative assets follow this path prefix instead.
    """
    plain = _module_content_url(module_id, path)
    prefix = f"/api/games/{module_id}/content/"
    return f"{prefix}g/{token}/{plain[len(prefix):]}"


def _grant_doc_id(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _parse_content_grant_path(subpath):
    """Split 'g/{token}/{file}' into (token, file); raise 401 when absent/invalid."""
    clean = unquote(subpath).replace("\\", "/").lstrip("/")
    parts = clean.split("/")
    if parts[0] != "g" or len(parts) < 3 or not parts[1]:
        raise IdentityError("게임 파일을 열려면 입장권이 필요합니다.", 401, "CONTENT_GRANT_REQUIRED")
    token = parts[1]
    if not _GRANT_TOKEN_RE.fullmatch(token):
        raise IdentityError("입장권이 올바르지 않습니다.", 401, "CONTENT_GRANT_INVALID")
    return token, "/".join(parts[2:])


def _module_storage_prefix(module_id, module_doc):
    version = str(module_doc.get("version") or "")
    package_hash = str(module_doc.get("package_hash") or "")
    layout = module_doc.get("storage_layout")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}", version):
        raise IdentityError("모듈 버전 정보가 올바르지 않습니다.", 500, "MODULE_STORAGE_INVALID")
    if layout == "versioned":
        if not re.fullmatch(r"[0-9a-f]{64}", package_hash):
            raise IdentityError("모듈 파일 버전 정보가 올바르지 않습니다.", 500, "MODULE_STORAGE_INVALID")
        return f"game-modules/{module_id}/versions/{version}/{package_hash}/"
    if package_hash:
        # Compatibility for packages installed before content was made immutable.
        return f"game-modules/{module_id}/versions/{version}/"
    return f"game-modules/{module_id}/content/"


def _install_id(owner_id, source_module_id):
    """Stable per-teacher installation identity for an approved source game."""
    return "install-" + hashlib.sha256(
        f"{owner_id}:{source_module_id}".encode("utf-8")
    ).hexdigest()[:32]


def _shared_game_id(owner_id, module_id, package_hash):
    return hashlib.sha256(
        f"{owner_id}:{module_id}:{package_hash}".encode("utf-8")
    ).hexdigest()[:32]


def _shared_install_id(owner_id, publisher_id, source_module_id):
    # Namespacing every copy by recipient, publisher, and source module keeps
    # different publishers of the same module id isolated while letting a
    # later version from the same publisher update this local copy and create
    # the normal rollback backup instead of silently forking it.
    return "share-" + hashlib.sha256(
        f"{owner_id}:{publisher_id}:{source_module_id}".encode("utf-8")
    ).hexdigest()[:32]


GAME_PRODUCTS = "gameProducts"
GAME_VERSIONS = "gameVersions"
PRODUCT_POINTER_LAYOUT = "product-pointer-v1"
_VERSION_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}")
_CONTENT_HASH_RE = re.compile(r"[0-9a-f]{64}")


def _product_id(owner_id, source_module_id):
    """Stable product identity: one owner + one manifest id is one product."""
    return "prd-" + hashlib.sha256(
        f"{owner_id}\0{source_module_id}".encode("utf-8")
    ).hexdigest()[:32]


def _version_doc_id(product_id, version):
    return f"{product_id}__{version}"


def _is_pointer(module_doc):
    return isinstance(module_doc, dict) and module_doc.get("storage_layout") == PRODUCT_POINTER_LAYOUT


def _extract_package_files(source_bytes, entry_file):
    """Unpack an already inspected archive into ``[(path, bytes, content_type)]``.

    The one place that decides file names and content types, shared by the
    per-copy staging path and the shared artifact path.
    """
    files = []
    names = set()
    with zipfile.ZipFile(io.BytesIO(source_bytes)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            norm_path = info.filename.replace("\\", "/").lstrip("/")
            content_type = mimetypes.guess_type(norm_path)[0] or "application/octet-stream"
            files.append((norm_path, zf.read(info), content_type))
            names.add(norm_path)
    if entry_file not in names:
        raise IdentityError("모듈 시작 파일이 패키지에 없습니다.", 400, "ENTRY_FILE_MISSING")
    return files


# Short in-process cache of product/version state, like the room cache above: one
# Firestore read per record per TTL instead of one per content request or poll.
# Anything this process changes (approve, reject, revoke, version choice, migration)
# clears it, so a revocation made here takes effect at once. Reads inside a
# transaction never use it.
POINTER_CACHE_SECONDS = 5.0
POINTER_CACHE_MAX = 1024
_pointer_cache = {}
_pointer_lock = threading.Lock()


def _clear_pointer_cache():
    with _pointer_lock:
        _pointer_cache.clear()


def _pointer_cached(db, kind, doc_id, loader, tx=None):
    if tx is not None:
        return loader()
    key = (id(db), kind, doc_id)
    now = time.monotonic()
    with _pointer_lock:
        hit = _pointer_cache.get(key)
        if hit and hit[0] > now:
            return hit[1]
    value = loader()
    with _pointer_lock:
        if len(_pointer_cache) >= POINTER_CACHE_MAX and key not in _pointer_cache:
            for old in [k for k, v in _pointer_cache.items() if v[0] <= now]:
                del _pointer_cache[old]
            while len(_pointer_cache) >= POINTER_CACHE_MAX:
                _pointer_cache.pop(next(iter(_pointer_cache)))
        _pointer_cache[key] = (now + POINTER_CACHE_SECONDS, value)
    return value


def _version_state(db, version_id, tx=None):
    """``{status, artifact_prefix, product_id, version, sdk_major, sdk_permissions}`` of a version, or None. Cached."""
    def load():
        snap = db.collection(GAME_VERSIONS).document(version_id).get(transaction=tx)
        row = snap.to_dict() if snap.exists else None
        if not row:
            return None
        state = {key: row.get(key) for key in ("status", "artifact_prefix", "product_id", "version")}
        state["sdk_major"] = _sdk_major_value(row.get("sdk_major"))
        state["sdk_permissions"] = _sdk_permission_list(row.get("sdk_permissions"))
        state["sdk_content_scoring"] = _sdk_content_scoring(row.get("sdk_content_scoring"), state["sdk_permissions"])
        return state
    return _pointer_cached(db, "version", version_id, load, tx)


def _latest_product_version_id(db, product_id, tx=None):
    def load_latest():
        product_snap = db.collection(GAME_PRODUCTS).document(product_id).get(transaction=tx)
        return (product_snap.to_dict() or {}).get("latest_version_id") if product_snap.exists else None
    return _pointer_cached(db, "product", product_id, load_latest, tx)


def _latest_approved_version(db, product_id):
    """Newest approved version string of a product (cached reads), or None."""
    version_id = _latest_product_version_id(db, product_id)
    if not isinstance(version_id, str) or not version_id:
        return None
    state = _version_state(db, version_id)
    if (not state or state.get("status") != "approved" or state.get("product_id") != product_id):
        return None
    return state.get("version")


def _resolve_pointer(db, module_doc, tx=None, full=True):
    """Version a product-pointer install currently points at.

    ``latest`` follows the product's newest approved version, ``pinned`` the
    chosen one. A missing, unapproved or revoked version is 403 GAME_REVOKED.
    ``full=False`` returns only the cached state (``id`` plus the fields of
    ``_version_state``); ``full=True`` returns the whole version document.
    """
    def revoked():
        return IdentityError(GAME_REVOKED_MESSAGE, 403, "GAME_REVOKED")

    ref = module_doc.get("product_ref") if isinstance(module_doc, dict) else None
    ref = ref if isinstance(ref, dict) else {}
    product_id = ref.get("product_id")
    follow = ref.get("follow")
    if not isinstance(product_id, str) or not product_id or follow not in ("latest", "pinned"):
        raise revoked()
    if follow == "pinned":
        pinned = ref.get("pinned_version")
        if not isinstance(pinned, str) or not _VERSION_RE.fullmatch(pinned):
            raise revoked()
        version_id = _version_doc_id(product_id, pinned)
    else:
        version_id = _latest_product_version_id(db, product_id, tx)
        if not isinstance(version_id, str) or not version_id:
            raise revoked()
    state = _version_state(db, version_id, tx)
    if (not state or state.get("status") != "approved"
            or state.get("product_id") != product_id or not state.get("artifact_prefix")):
        raise revoked()
    if not full:
        return {**state, "id": version_id}
    version_snap = db.collection(GAME_VERSIONS).document(version_id).get(transaction=tx)
    version = version_snap.to_dict() if version_snap.exists else None
    if not version or version.get("status") != "approved":
        raise revoked()
    return {**version, "id": version_snap.id}


def _share_text(value, limit, default=""):
    if not isinstance(value, str):
        return default
    cleaned = "".join(
        ch for ch in value
        if ch in {"\n", "\t"} or ord(ch) >= 32
    ).strip()
    return cleaned[:limit]


def _share_path(value, default=""):
    candidate = _share_text(value, 300, default).replace("\\", "/").lstrip("/")
    if not candidate:
        return default
    parts = candidate.split("/")
    if any(part in {"", ".", ".."} or ":" in part for part in parts):
        return default
    return candidate


def _manifest_runtime(manifest):
    """Normalise ``runtime`` for submit and install: ``{"type", "entry_file"}``.

    A manifest without ``runtime`` (game-repository format) is static. The entry
    file may come from ``runtime.entry_file`` and/or top-level ``entry``; if both
    are given they must agree.
    """
    manifest = manifest if isinstance(manifest, dict) else {}
    runtime = manifest.get("runtime")
    if runtime is None:
        runtime = {}
    elif not isinstance(runtime, dict):
        raise IdentityError("manifest의 runtime 형식이 올바르지 않습니다.", 400, "INVALID_MANIFEST")
    candidates = []
    for value in (runtime.get("entry_file"), manifest.get("entry")):
        if value is None:
            continue
        if not isinstance(value, str):
            raise IdentityError("모듈 시작 파일 경로가 올바르지 않습니다.", 400, "INVALID_ENTRY_FILE")
        candidates.append(value.replace("\\", "/").lstrip("/"))
    if len(set(candidates)) > 1:
        raise IdentityError("runtime.entry_file과 entry가 서로 다릅니다.", 400, "INVALID_ENTRY_FILE")
    runtime_type = runtime.get("type")
    return {"type": "static" if runtime_type is None else runtime_type,
            "entry_file": candidates[0] if candidates else "index.html"}


def _require_no_inline_script(source_bytes):
    for path, found in _package_inline_script_findings(source_bytes):
        raise IdentityError(
            f"인라인 스크립트는 쓸 수 없습니다(파일: {path}). 스크립트는 .js 파일로 빼 주세요. {found[0]}",
            400, "INLINE_SCRIPT_NOT_ALLOWED")


SHARED_GAME_TERMS_VERSION = "teacher-classroom-game-reuse-v1"
SHARED_GAME_MAX_PACKAGE_BYTES = 50 * 1024 * 1024
SHARED_GAME_MAX_MANIFEST_BYTES = 256 * 1024
SHARED_GAME_MAX_PREVIEW_FILES = 200
SHARED_GAME_PREVIEW_BYTES = 8 * 1024
SUBMISSION_TERMS_VERSION = "teacher-game-submission-v1"
SUBMISSION_MAX_REASON_CHARS = 500
SUBMISSION_MAX_REQUEST_BYTES = 70 * 1024 * 1024
GAME_PACKAGE_REVIEWER_ENV = "THINKGROW_GAME_PACKAGE_REVIEWER_UIDS"


class AdminReviewer(dict):
    """A platform administrator reviewing game submissions from the admin site.

    Only ``admin_game_review_routes`` builds one, after verifying the admin service's
    OIDC token. A plain dict from a teacher session can never pass ``isinstance``.
    """

    def __init__(self, admin_uid):
        if not isinstance(admin_uid, str) or not re.fullmatch(r"[A-Za-z0-9:_-]{1,128}", admin_uid):
            raise IdentityError("관리자 계정 정보를 확인할 수 없습니다.", 400, "INVALID_REQUEST")
        super().__init__(id="admin:" + admin_uid, role="platform_admin")
        self.admin_uid = admin_uid
        self.reviewer_uid = "admin:" + admin_uid
GAME_STORAGE_QUOTA_ENV = "THINKGROW_GAME_STORAGE_QUOTA_BYTES"
GAME_DAILY_DOWNLOAD_QUOTA_ENV = "THINKGROW_GAME_DAILY_DOWNLOAD_QUOTA_BYTES"
DEFAULT_GAME_STORAGE_QUOTA_BYTES = 250 * 1024 * 1024
DEFAULT_GAME_DAILY_DOWNLOAD_QUOTA_BYTES = 1024 * 1024 * 1024
GAME_SHARE_REPORTS = "gameShareReports"
GAME_USAGE_DAILY = "gameUsageDaily"


def _share_endpoints(manifest):
    raw = manifest.get("endpoints") if isinstance(manifest.get("endpoints"), dict) else {}
    result = {}
    for key in ("student", "teacher"):
        value = _share_path(raw.get(key), "")
        if value:
            result[key] = value
    return result


def _share_transports(manifest):
    raw = manifest.get("transports")
    if not isinstance(raw, list):
        return ["http"]
    allowed = {"http", "https", "websocket", "wss"}
    result = []
    for value in raw[:8]:
        if isinstance(value, str) and value.lower() in allowed and value.lower() not in result:
            result.append(value.lower())
    return result or ["http"]


def _share_permissions(manifest):
    raw = manifest.get("permissions") if isinstance(manifest.get("permissions"), dict) else {}
    return {
        "scope_required": bool(raw.get("scope_required")),
        "allowed_roles": [role for role in ("teacher", "student")
                          if role in (raw.get("allowed_roles") or [])],
    }


SDK_PERMISSION_NAMES = ("result", "progress", "save", "content")
SDK_PROGRESS_MIN_GAP_SECONDS = 0.9
SDK_PROGRESS_STAGE_MAX = 64
SDK_SCORE_LIMIT = 1_000_000
SDK_DURATION_LIMIT_MS = 86_400_000
SDK_COUNT_LIMIT = 10_000
SDK_CHECK_LIMIT = 600
SDK_CONTENT_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


def _sdk_major_value(raw):
    """Integer SDK major (1..999) from a manifest ``sdk`` value, else None."""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        value = raw
    elif isinstance(raw, str) and re.fullmatch(r"[1-9][0-9]{0,2}", raw):
        value = int(raw)
    else:
        return None
    return value if 1 <= value <= 999 else None


def _sdk_content_scoring(raw, permissions):
    """``{"points_per_pair", "points_per_miss"}`` from a manifest ``contentScoring`` object (or a stored copy
    with the snake_case keys), or None. Only a game with the "content" permission may declare one."""
    if "content" not in (permissions or []) or not isinstance(raw, dict):
        return None
    pair = raw.get("pointsPerPair", raw.get("points_per_pair"))
    miss = raw.get("pointsPerMiss", raw.get("points_per_miss"))
    if type(pair) is not int or type(miss) is not int or not 1 <= pair <= 1000 or not 0 <= miss <= 1000:
        return None
    return {"points_per_pair": pair, "points_per_miss": miss}


def _sdk_permission_list(raw):
    """result/progress/save/content entries of a manifest permission list, without duplicates."""
    if not isinstance(raw, list):
        return []
    found = []
    for item in raw:
        if isinstance(item, str) and item in SDK_PERMISSION_NAMES and item not in found:
            found.append(item)
    return found


def _sdk_utcnow():
    return datetime.now(timezone.utc)


def _sdk_number(value, label, *, minimum=0, maximum=SDK_SCORE_LIMIT, exclusive_min=False, integer=False):
    bad = IdentityError(f"{label} 값이 올바르지 않습니다.", 400, "INVALID_PAYLOAD")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise bad
    if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
        raise bad
    if integer and not isinstance(value, int):
        raise bad
    if value > maximum or (value <= minimum if exclusive_min else value < minimum):
        raise bad
    return value


def _sdk_alias(run_id, student_id):
    return "플레이어-" + hashlib.sha256(f"{run_id}:{student_id}".encode("utf-8")).hexdigest()[:4]


BUILTIN_GAMES = {
    "question-quiz": {
        "id": "question-quiz", "title": "공통 문항 퀴즈", "runtime_type": "content-game",
        "student_path": "/game-content-student.html", "teacher_path": "/game-content-teacher.html",
        "is_builtin": True, "content_mode": True,
    },
    **{key: {"id": key, "title": title, "runtime_type": "static",
             "teacher_path": None, "is_builtin": True}
       for key, title in (("drawer-sort", "서랍 정리"), ("shape-clippers", "도형 자르기"),
                          ("edu-road", "배움길 교통 설계"), ("colorful-lab", "컬러풀 랩"))},
    "alley8": {
        "id": "alley8",
        "title": "8번 골목 (3D 루프 퍼즐)",
        "runtime_type": "bundled-engine",
        "student_path": "/play/alley8/student/",
        "teacher_path": "/play/alley8/teacher/",
        "is_builtin": True,
    },
    "donut": {
        "id": "donut",
        "title": "스마트 도넛 카운티 (2.5D 물리 배틀)",
        "runtime_type": "bundled-engine",
        "student_path": "/play/donut/student.html",
        "teacher_path": "/play/donut/teacher.html",
        "is_builtin": True,
    },
    "pico": {
        "id": "pico",
        "title": "에듀 파크 (2D 협동 액션)",
        "runtime_type": "bundled-engine",
        "student_path": "/play/pico/student.html",
        "teacher_path": "/play/pico/dashboard",
        "is_builtin": True,
    },
    "edu-runner-3d": {
        "id": "edu-runner-3d", "title": "에듀런 3D", "runtime_type": "bundled-engine",
        "student_path": "/play/edu-runner-3d/", "teacher_path": "/play/edu-runner-3d/teacher.html", "is_builtin": True,
    },
    "eduworld-3d": {"id": "eduworld-3d", "title": "EduWorld 3D", "runtime_type": "bundled-engine",
        "student_path": "/play/eduworld-3d/student.html", "teacher_path": "/play/eduworld-3d/teacher.html", "is_builtin": True},
    "fraction_blitz": {
        "id": "fraction_blitz",
        "title": "분수 연산 스피드 챌린지",
        "runtime_type": "static",
        "teacher_path": None,
        "is_builtin": True,
    },
    "word_match": {
        "id": "word_match",
        "title": "교과 핵심 어휘 매칭",
        "runtime_type": "static",
        "teacher_path": None,
        "is_builtin": True,
    },
}

# Built-in games that can run from a platform product (the same package route as an
# uploaded game). ``gamePlatform/builtinProducts.owner_id`` names the teacher account
# that published them; only scripts/builtin_products.py writes that document.
# These six have no copy any more (T5): without a published, approved product they cannot be
# opened (BUILTIN_PRODUCT_UNAVAILABLE).
BUILTIN_PRODUCT_SOURCES = {
    "drawer-sort": "tg-drawer-sort", "shape-clippers": "tg-shape-clippers",
    "edu-road": "tg-edu-road", "colorful-lab": "tg-colorful-lab",
    "fraction_blitz": "tg-fraction-blitz", "word_match": "tg-word-match",
}
BUILTIN_PRODUCT_CONFIG_COLLECTION = "gamePlatform"
BUILTIN_PRODUCT_CONFIG_DOC = "builtinProducts"


BUILTIN_PRODUCT_UNAVAILABLE_MESSAGE = "기본 게임을 준비 중입니다. 잠시 뒤 다시 시도해 주세요."
GAME_ROOM_REOPEN_REQUIRED_MESSAGE = "이 방은 이전 방식으로 열렸습니다. 선생님이 게임을 닫고 다시 열어 주세요."


def _builtin_product_unavailable():
    return IdentityError(BUILTIN_PRODUCT_UNAVAILABLE_MESSAGE, 409, "BUILTIN_PRODUCT_UNAVAILABLE")


# Server-run engine games (cloud/engine_bridge.py ENGINES keys). ``retired_engines`` in the
# builtinProducts document names the ones whose engine route is closed (GAME-V4a): a retired
# game leaves the built-in list and can only be installed from the marketplace (``tg-<id>``).
ENGINE_GAME_IDS = ("alley8", "donut", "pico", "edu-runner-3d", "eduworld-3d")
ENGINE_GAME_RETIRED_MESSAGE = "이 게임은 마켓에서 설치해 쓰도록 바뀌었습니다. 마켓에서 설치한 뒤 방을 다시 열어 주세요."


def _engine_game_retired():
    return IdentityError(ENGINE_GAME_RETIRED_MESSAGE, 409, "ENGINE_GAME_RETIRED")


def _load_builtin_config(db, tx=None):
    """The gamePlatform/builtinProducts document as a dict ({} when missing). One read.

    A Firestore read failure is raised, like every other read of this document.
    """
    snap = db.collection(BUILTIN_PRODUCT_CONFIG_COLLECTION).document(BUILTIN_PRODUCT_CONFIG_DOC).get(transaction=tx)
    return (snap.to_dict() or {}) if snap.exists else {}


def retired_engine_ids(config):
    """Engine game ids switched off in a loaded config. Anything unexpected means none."""
    raw = config.get("retired_engines") if isinstance(config, dict) else None
    if not isinstance(raw, list):
        return frozenset()
    return frozenset(item for item in raw if isinstance(item, str) and item in ENGINE_GAME_IDS)


def _builtin_product_module(db, game_id, tx=None, config=None):
    """Virtual pointer install of a built-in game's platform product, or None.

    None means "unavailable": no configured publisher, no product, or no approved
    version. There is no copy to fall back to; callers refuse with BUILTIN_PRODUCT_UNAVAILABLE.
    A Firestore read failure is raised. ``config`` is an already loaded
    builtinProducts document (saves a second read).
    """
    source = BUILTIN_PRODUCT_SOURCES.get(game_id)
    if source is None:
        return None
    if config is None:
        config = _load_builtin_config(db, tx)
    owner_id = config.get("owner_id")
    if not isinstance(owner_id, str) or not owner_id.strip():
        return None
    module = {
        "id": game_id, "status": "installed", "storage_layout": PRODUCT_POINTER_LAYOUT,
        "product_ref": {"product_id": _product_id(owner_id.strip(), source), "follow": "latest"},
        "runtime_type": "static", "name": BUILTIN_GAMES[game_id]["title"],
        "source_module_id": game_id, "builtin_product": True,
    }
    try:
        _resolve_pointer(db, module, tx, full=False)
    except IdentityError as exc:
        if exc.code == "GAME_REVOKED":
            return None
        raise
    return module


# Built-in games reach a teacher's game console through the marketplace.
# ``teacherGameLibrary/{teacher_id}.builtin_ids`` lists the built-ins a teacher
# has added. Accounts created before the library existed have no document and
# keep every built-in; new accounts start with an empty document.
TEACHER_GAME_LIBRARY = "teacherGameLibrary"
# Built-in ids that were folded into another built-in. A console that held the
# old id now holds the game it became ("class-goal" is a mode of question-quiz).
MERGED_BUILTIN_IDS = {"class-goal": "question-quiz"}
BUILTIN_MARKET_PREFIX = "builtin-"
BUILTIN_MARKET_PUBLISHED_AT = "2026-11-14T00:00:00+00:00"
BUILTIN_MARKET_INFO = {
    "question-quiz": ("교사가 준비한 문항 세트로 푸는 퀴즈입니다. 방을 열 때 개인전 또는 학급 공동 목표 모드를 고릅니다.", "문항 활동"),
    "drawer-sort": ("단어와 사물을 알맞은 서랍에 정리하는 게임입니다.", "브라우저 게임"),
    "shape-clippers": ("도형을 잘라 맞추는 초등 수학 도형 퍼즐입니다.", "브라우저 게임"),
    "edu-road": ("우리 고장의 길과 교통망을 설계하는 사회·실과 시뮬레이션입니다.", "브라우저 게임"),
    "colorful-lab": ("마법 물감으로 과학 연구소를 되살리는 게임입니다.", "브라우저 게임"),
    "alley8": ("학급 방을 열고 함께 하는 3D 루프 퍼즐 게임입니다.", "함께 하는 게임"),
    "donut": ("학급 방을 열고 함께 하는 2.5D 물리 배틀 게임입니다.", "함께 하는 게임"),
    "pico": ("학급 방을 열고 친구들과 협동하는 2D 액션 게임입니다.", "함께 하는 게임"),
    "edu-runner-3d": ("학급 방을 열고 함께 하는 3D 달리기 게임입니다.", "함께 하는 게임"),
    "eduworld-3d": ("학급 방을 열고 함께 하는 3D 게임입니다.", "함께 하는 게임"),
    "fraction_blitz": ("제한 시간 안에 분수 계산 문제를 빠르게 푸는 게임입니다.", "브라우저 게임"),
    "word_match": ("교과 핵심 개념과 뜻을 짝짓는 게임입니다.", "브라우저 게임"),
}


def builtin_market_id(game_id):
    return BUILTIN_MARKET_PREFIX + game_id


def builtin_game_from_market_id(market_id):
    """Return the built-in game id for a marketplace id, or None."""
    text = str(market_id or "")
    if not text.startswith(BUILTIN_MARKET_PREFIX):
        return None
    game_id = text[len(BUILTIN_MARKET_PREFIX):]
    return game_id if game_id in BUILTIN_GAMES else None


def builtin_play_kind(spec):
    if spec.get("content_mode"):
        return "content"
    if spec.get("runtime_type") in {"bundled-engine", "server"}:
        return "together"
    return "browser"


PLACEHOLDER_CATALOG_REASON = "게임 콘텐츠가 아직 구현되지 않아 설치할 수 없습니다."

APPROVED_CATALOG = [
    {
        "id": "quiz-cards",
        "name": "플래시 퀴즈 카드",
        "version": "1.0.0",
        "author": "생각쑥쑥 내장 예제",
        "category": "종합 퀴즈",
        "description": "다양한 교과 플래시 퀴즈를 직접 만들고 푸는 가벼운 정적 학습 게임",
        "runtime_type": "static",
        "signature_status": "static",
        "can_install": False,
        "unavailable_reason": PLACEHOLDER_CATALOG_REASON,
        "requires_operator_approval": False,
        "persists_data": False,
        "transports": ["http"],
        "endpoints": {"student": "/index.html", "teacher": "/teacher.html"},
        "package_files": {
            "manifest.json": json.dumps({
                "schema_version": "1.0",
                "id": "quiz-cards",
                "name": "플래시 퀴즈 카드",
                "version": "1.0.0",
                "author": "생각쑥쑥 내장 예제",
                "category": "종합 퀴즈",
                "description": "다양한 교과 플래시 퀴즈를 직접 만들고 푸는 가벼운 정적 학습 게임",
                "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
                "endpoints": {"student": "/index.html", "teacher": "/teacher.html", "studio": None, "health": None},
                "transports": ["http"],
                "permissions": {"scope_required": True, "allowed_roles": ["teacher", "student"]},
                "storage": {"persists_data": False, "backup_supported": False},
            }, indent=2),
            "index.html": "<!doctype html><meta charset='utf-8'><title>퀴즈 카드</title><h1>플래시 퀴즈 카드 (학생용)</h1>",
            "teacher.html": "<!doctype html><meta charset='utf-8'><title>퀴즈 카드 관리</title><h1>플래시 퀴즈 카드 (교사용)</h1>",
        },
    },
    {
        "id": "speed-math",
        "name": "스피드 연산 마스터",
        "version": "1.0.0",
        "author": "전국수학교사모임",
        "category": "수학",
        "description": "제한 시간 내 사칙연산 문제를 빠르게 맞추는 스피드 퀴즈 게임",
        "runtime_type": "static",
        "signature_status": "static",
        "can_install": False,
        "unavailable_reason": PLACEHOLDER_CATALOG_REASON,
        "requires_operator_approval": False,
        "persists_data": False,
        "transports": ["http"],
        "endpoints": {"student": "/index.html", "teacher": "/teacher.html"},
        "package_files": {
            "manifest.json": json.dumps({
                "schema_version": "1.0",
                "id": "speed-math",
                "name": "스피드 연산 마스터",
                "version": "1.0.0",
                "author": "전국수학교사모임",
                "category": "수학",
                "description": "제한 시간 내 사칙연산 문제를 빠르게 맞추는 스피드 퀴즈 게임",
                "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
                "endpoints": {"student": "/index.html", "teacher": "/teacher.html", "studio": None, "health": None},
                "transports": ["http"],
                "permissions": {"scope_required": True, "allowed_roles": ["teacher", "student"]},
                "storage": {"persists_data": False, "backup_supported": False},
            }, indent=2),
            "index.html": "<!doctype html><meta charset='utf-8'><title>스피드 연산</title><h1>스피드 연산 마스터 (학생용)</h1>",
            "teacher.html": "<!doctype html><meta charset='utf-8'><title>스피드 연산 관리</title><h1>스피드 연산 마스터 (교사용)</h1>",
        },
    },
]

PROHIBITED_EXTENSIONS = {
    ".exe", ".dll", ".so", ".dylib", ".bat", ".cmd", ".ps1", ".vbs",
    ".sh", ".bin", ".msi", ".pif", ".scr", ".jar"
}

WINDOWS_DEVICE_NAMES = {
    "con", "prn", "aux", "nul",
    "com1", "com2", "com3", "com4", "com5", "com6", "com7", "com8", "com9",
    "lpt1", "lpt2", "lpt3", "lpt4", "lpt5", "lpt6", "lpt7", "lpt8", "lpt9",
}


_GAME_LOCK = threading.Lock()
_GAME_FAILED_ATTEMPTS = {}
_MODULE_WRITES = tuple(threading.Lock() for _ in range(64))


def _record_game_failed_attempt(key, window_seconds=300, max_attempts=5):
    now = time.time()
    with _GAME_LOCK:
        attempts = [t for t in _GAME_FAILED_ATTEMPTS.get(key, []) if now - t < window_seconds]
        attempts.append(now)
        _GAME_FAILED_ATTEMPTS[key] = attempts
        return len(attempts) >= max_attempts


def _check_game_rate_limit(key, window_seconds=300, max_attempts=5):
    now = time.time()
    with _GAME_LOCK:
        attempts = [t for t in _GAME_FAILED_ATTEMPTS.get(key, []) if now - t < window_seconds]
        _GAME_FAILED_ATTEMPTS[key] = attempts
        if len(attempts) >= max_attempts:
            raise IdentityError("게임 참여 코드 입력 시도 횟수를 초과했습니다. 잠시 후 다시 시도해 주세요.", 429, "TOO_MANY_ATTEMPTS")


def _clear_game_failed_attempts(key):
    with _GAME_LOCK:
        _GAME_FAILED_ATTEMPTS.pop(key, None)


class GameService:
    """Manages Game scopes, realtime room state synchronization, and module packages."""

    def __init__(self, identity_service, trusted_keys=None):
        self.identity = identity_service
        self.db = identity_service.db
        self.settings = getattr(identity_service, "settings", None)
        self.trusted_keys = trusted_keys
        try:
            if self.settings and getattr(self.settings, "mode", None) == "emulator":
                storage_host = os.environ.get("FIREBASE_STORAGE_EMULATOR_HOST", "127.0.0.1:9199")
                if not storage_host.startswith("http"):
                    storage_host = f"http://{storage_host}"
                os.environ["STORAGE_EMULATOR_HOST"] = storage_host
                from google.auth.credentials import AnonymousCredentials
                from google.cloud import storage as gcs
                gcs_client = gcs.Client(project=self.settings.project_id, credentials=AnonymousCredentials())
                self.bucket = gcs_client.bucket(f"{self.settings.project_id}.appspot.com")
            else:
                from firebase_admin import storage
                self.bucket = storage.bucket(os.environ.get("THINKGROW_MEDIA_BUCKET") or f"{identity_service.settings.project_id}.appspot.com", app=identity_service.app)
        except Exception:
            self.bucket = None

    def _teacher_uid(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        teacher = self.db.collection("teachers").document(actor["id"]).get()
        profile = teacher.to_dict() if teacher.exists else None
        uid = profile.get("uid") if profile else None
        if not isinstance(uid, str) or not uid:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return uid

    def _reviewer_uids(self):
        raw = os.environ.get(GAME_PACKAGE_REVIEWER_ENV, "")
        return frozenset(part.strip() for part in raw.split(",") if part.strip())

    def _reviewer_uid(self, actor):
        if isinstance(actor, AdminReviewer):
            # Built only by the OIDC-authenticated admin-service route (admin_game_review_routes).
            return actor.reviewer_uid
        uid = self._teacher_uid(actor)
        if uid not in self._reviewer_uids():
            raise IdentityError("게임 패키지 검토자 권한이 없습니다.", 403, "GAME_REVIEWER_REQUIRED")
        return uid

    def _is_self_review(self, actor, doc):
        """True when the reviewer is the submitter, by teacher id or by Firebase account."""
        owner_id = doc.get("owner_id")
        if owner_id == actor["id"]:
            return True
        if isinstance(actor, AdminReviewer) and owner_id:
            owner = self.db.collection("teachers").document(str(owner_id)).get()
            owner_uid = (owner.to_dict() or {}).get("uid") if owner.exists else None
            return owner_uid == actor.admin_uid
        return False

    def _is_reviewer(self, actor):
        try:
            self._reviewer_uid(actor)
            return True
        except IdentityError:
            return False

    @staticmethod
    def _configured_nonnegative_limit(env_name, default):
        raw = os.environ.get(env_name)
        if raw is None or not raw.strip():
            return default
        try:
            value = int(raw)
        except (TypeError, ValueError):
            raise IdentityError(f"서버 사용량 제한 설정을 확인해 주세요: {env_name}", 503, "GAME_QUOTA_CONFIG_INVALID")
        if value < 0:
            raise IdentityError(f"서버 사용량 제한 설정은 0 이상이어야 합니다: {env_name}", 503, "GAME_QUOTA_CONFIG_INVALID")
        return value

    def _game_storage_used(self, owner_id):
        """Count immutable module versions once, including versions retained for rollback."""
        entries = {}
        for collection in ("gameModules", "gameModuleBackups"):
            for snap in self.db.collection(collection).where("owner_id", "==", owner_id).stream():
                row = snap.to_dict() or {}
                if _is_pointer(row):
                    continue  # a pointer holds no files of its own
                install_id = row.get("install_id") or row.get("id") or snap.id.split("__", 1)[0]
                version = row.get("version")
                package_hash = row.get("package_hash")
                if not version:
                    continue
                if not package_hash:
                    package_hash = "legacy-" + snap.id
                key = (install_id, version, package_hash)
                size = row.get("package_bytes")
                if type(size) is not int or size < 0:
                    size = SHARED_GAME_MAX_PACKAGE_BYTES
                entries[key] = max(entries.get(key, 0), size)
        # Shared product artifacts are counted once, against the product owner.
        for snap in self.db.collection(GAME_VERSIONS).where("owner_id", "==", owner_id).stream():
            row = snap.to_dict() or {}
            if not row.get("artifact_prefix"):
                continue
            size = row.get("package_bytes")
            if type(size) is not int or size < 0:
                size = SHARED_GAME_MAX_PACKAGE_BYTES
            entries[("artifact", snap.id)] = size
        return sum(entries.values())

    def _enforce_game_storage_quota(self, actor, install_id, version, package_hash, package_bytes):
        limit = self._configured_nonnegative_limit(GAME_STORAGE_QUOTA_ENV, DEFAULT_GAME_STORAGE_QUOTA_BYTES)
        existing = False
        for collection in ("gameModules", "gameModuleBackups"):
            for snap in (self.db.collection(collection).where("owner_id", "==", actor["id"]).stream()):
                row = snap.to_dict() or {}
                if _is_pointer(row):
                    continue
                current_id = row.get("install_id") or row.get("id") or snap.id.split("__", 1)[0]
                if (current_id == install_id and row.get("version") == version
                        and row.get("package_hash") == package_hash):
                    existing = True
                    break
            if existing:
                break
        used = self._game_storage_used(actor["id"])
        if not existing and used + package_bytes > limit:
            raise IdentityError(
                f"게임 저장 한도를 넘습니다 (현재 {used}바이트 / 한도 {limit}바이트). 이전 버전을 정리하거나 관리자에게 한도 조정을 요청해 주세요.",
                413, "GAME_STORAGE_QUOTA_EXCEEDED")

    def _module_commit(self, actor, callback):
        # Process-local contention reduction only; cross-process safety is
        # provided by the Firestore reads/writes in the same transaction.
        slot = int(hashlib.sha256(actor["id"].encode()).hexdigest()[:8], 16) % len(_MODULE_WRITES)
        with _MODULE_WRITES[slot]:
            return callback(self.db.transaction())

    def _require_module_stopped(self, transaction, game_id):
        rooms = self.db.collection("gameRooms").where("game_id", "==", game_id).stream(transaction=transaction)
        if any((room.to_dict() or {}).get("status") == "running" for room in rooms):
            raise IdentityError("한 곳 이상에서 게임을 실행 중입니다. 모든 학급 방을 닫은 뒤 업데이트·복원해 주세요.",
                                409, "MODULE_IN_USE")

    def _storage_commit_guard(self, transaction, actor, install_id, version, package_hash, package_bytes):
        """Recheck installed-version quota atomically, including concurrent installs.

        The operational guard is NOT a byte counter/source of truth and is not
        restored. Actual module/rollback rows are always measured at commit.
        """
        owner_id = actor["id"]
        guard_id = "storage-guard-" + hashlib.sha256(owner_id.encode()).hexdigest()
        ref = self.db.collection(GAME_USAGE_DAILY).document(guard_id)
        snap = ref.get(transaction=transaction)
        previous = snap.to_dict() or {}
        if previous and previous.get("owner_id") != owner_id:
            raise IdentityError("저장 한도 잠금의 소유자를 확인할 수 없습니다.", 409, "GAME_QUOTA_OWNER_CONFLICT")
        entries = {}
        for collection in ("gameModules", "gameModuleBackups"):
            query = self.db.collection(collection).where("owner_id", "==", owner_id)
            for row_snap in query.stream(transaction=transaction):
                row = row_snap.to_dict() or {}
                if _is_pointer(row):
                    continue
                row_version = row.get("version")
                if not row_version:
                    continue
                row_id = row.get("install_id") or row.get("id") or row_snap.id.split("__", 1)[0]
                row_hash = row.get("package_hash") or "legacy-" + row_snap.id
                size = row.get("package_bytes")
                if type(size) is not int or size < 0:
                    size = SHARED_GAME_MAX_PACKAGE_BYTES
                key = (row_id, row_version, row_hash)
                entries[key] = max(entries.get(key, 0), size)
        used = sum(entries.values())
        growth = 0 if (install_id, version, package_hash) in entries else package_bytes
        limit = self._configured_nonnegative_limit(GAME_STORAGE_QUOTA_ENV, DEFAULT_GAME_STORAGE_QUOTA_BYTES)
        if used + growth > limit:
            raise IdentityError("동시에 설치된 버전을 포함하면 게임 저장 한도를 넘습니다.", 413, "GAME_STORAGE_QUOTA_EXCEEDED")
        return ref, {"owner_id": owner_id, "kind": "storage_commit_guard",
                     "revision": int(previous.get("revision", 0)) + 1,
                     "updated_at": datetime.now(timezone.utc).isoformat()}

    def _record_game_download(self, owner_id, byte_count):
        if type(byte_count) is not int or byte_count < 0:
            raise IdentityError("게임 파일 크기를 확인할 수 없습니다.", 500, "GAME_CONTENT_INVALID")
        limit = self._configured_nonnegative_limit(GAME_DAILY_DOWNLOAD_QUOTA_ENV,
                                                   DEFAULT_GAME_DAILY_DOWNLOAD_QUOTA_BYTES)
        today = datetime.now(timezone.utc).date().isoformat()
        usage_id = hashlib.sha256(f"{owner_id}:{today}".encode("utf-8")).hexdigest()
        ref = self.db.collection(GAME_USAGE_DAILY).document(usage_id)
        from google.cloud.firestore import transactional

        @transactional
        def reserve(transaction):
            snap = ref.get(transaction=transaction)
            data = snap.to_dict() if snap.exists else {}
            used = data.get("bytes_downloaded", 0)
            if type(used) is not int or used < 0:
                raise IdentityError("게임 다운로드 사용량 기록이 올바르지 않습니다.", 503, "GAME_USAGE_INVALID")
            if used + byte_count > limit:
                raise IdentityError("오늘의 게임 다운로드 한도에 도달했습니다. 내일 다시 이용해 주세요.",
                                    429, "GAME_DAILY_DOWNLOAD_QUOTA_EXCEEDED")
            transaction.set(ref, {
                "owner_id": owner_id, "date": today, "bytes_downloaded": used + byte_count,
                "request_count": int(data.get("request_count", 0)) + 1,
                "updated_at": datetime.now(timezone.utc),
            }, merge=True)
            return used + byte_count

        return reserve(self.db.transaction())

    def get_game_usage(self, actor):
        self._teacher_uid(actor)
        owner_id = actor["id"]
        storage_limit = self._configured_nonnegative_limit(GAME_STORAGE_QUOTA_ENV,
                                                           DEFAULT_GAME_STORAGE_QUOTA_BYTES)
        download_limit = self._configured_nonnegative_limit(GAME_DAILY_DOWNLOAD_QUOTA_ENV,
                                                            DEFAULT_GAME_DAILY_DOWNLOAD_QUOTA_BYTES)
        today = datetime.now(timezone.utc).date().isoformat()
        usage_id = hashlib.sha256(f"{owner_id}:{today}".encode("utf-8")).hexdigest()
        usage_snap = self.db.collection(GAME_USAGE_DAILY).document(usage_id).get()
        usage = usage_snap.to_dict() if usage_snap.exists else {}
        estimated = False
        for collection in ("gameModules", "gameModuleBackups"):
            for snap in self.db.collection(collection).where("owner_id", "==", owner_id).stream():
                row = snap.to_dict() or {}
                if not _is_pointer(row) and type(row.get("package_bytes")) is not int:
                    estimated = True
                    break
        return {
            "storage_bytes": self._game_storage_used(owner_id),
            "storage_limit_bytes": storage_limit,
            "storage_estimated_for_legacy_installs": estimated,
            "daily_download_bytes": int(usage.get("bytes_downloaded", 0)) if usage else 0,
            "daily_download_limit_bytes": download_limit,
            "date_utc": today,
        }

    def _verify_class_access(self, actor, class_id, required_role="any", action="read", roster=False):
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

        class_id = _safe_id(class_id, "학급 ID")
        role = actor.get("role")

        if role == "teacher":
            uid = self._teacher_uid(actor)
            try:
                self.identity.authorize_teacher_class(uid, class_id, action, roster=roster)
            except IdentityError:
                raise IdentityError("해당 학급에 대한 교사 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
            return "teacher"
        elif role == "student":
            if required_role == "teacher":
                raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
            student_id = actor.get("id")
            mem_doc = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
            if not mem_doc.exists or not (mem_doc.to_dict() or {}).get("active"):
                raise IdentityError("해당 학급의 학생 멤버십이 확인되지 않았습니다.", 403, "CLASS_ACCESS_DENIED")
            return "student"
        else:
            raise IdentityError("유효한 역할이 아닙니다.", 403, "CLASS_ACCESS_DENIED")

    def _moderation_block(self, module_doc, tx=None):
        """True when this install must not run: its product version is no longer
        approved, or its copy came from a share a reviewer took down after a report."""
        if _is_pointer(module_doc):
            try:
                _resolve_pointer(self.db, module_doc, tx, full=False)
            except IdentityError as exc:
                if exc.code == "GAME_REVOKED":
                    return True
                raise
        shared_from = (module_doc or {}).get("shared_from")
        share_id = shared_from.get("share_id") if isinstance(shared_from, dict) else None
        if not share_id:
            return False
        snap = self.db.collection("gameShares").document(share_id).get(transaction=tx)
        share = snap.to_dict() if snap.exists else None
        return bool(share and share.get("status") == "withdrawn"
                    and share.get("withdrawn_reason") == "moderated_report")

    def _open_room(self, game_id, class_id):
        """Room document data when the class has a running room for this game."""
        room_ref = self.db.collection("gameRooms").document(f"{game_id}__{class_id}")
        snap = room_ref.get()
        if not snap.exists:
            raise IdentityError("진행 중인 게임 룸을 찾을 수 없습니다.", 404, "ROOM_NOT_FOUND")
        data = snap.to_dict()
        if data.get("status") != "running":
            raise IdentityError("게임이 종료되었습니다.", 400, "ROOM_STOPPED")
        return data

    def issue_content_grant(self, actor, game_id, payload):
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        payload = payload if isinstance(payload, dict) else {}
        game_id = _safe_id(game_id, "게임 ID")
        if game_id in BUILTIN_GAMES:
            return self._issue_builtin_content_grant(actor, game_id, payload)
        role = actor.get("role")
        if role == "teacher":
            module = self._owned_module(actor, game_id)
        elif role == "student":
            snap = self.db.collection("gameModules").document(game_id).get()
            module = snap.to_dict() if snap.exists else None
            if not module:
                raise IdentityError("설치된 모듈을 찾을 수 없습니다.", 404, "MODULE_NOT_FOUND")
        else:
            raise IdentityError("유효한 역할이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
        if module.get("runtime_type") == "server":
            raise IdentityError("서버 게임은 입장권이 필요하지 않습니다.", 400, "CONTENT_GRANT_UNSUPPORTED")
        if module.get("status") != "installed":
            raise IdentityError("설치된 모듈을 찾을 수 없습니다.", 404, "MODULE_NOT_FOUND")
        if self._moderation_block(module):
            raise IdentityError(GAME_REVOKED_MESSAGE, 403, "GAME_REVOKED")

        class_id = payload.get("class_id")
        grant_run_id = None
        content_version = None
        pointer_version = None
        if _is_pointer(module):
            # Teacher previews resolve the version now; students get the version
            # their room was opened with.
            pointer_version = _resolve_pointer(self.db, module)
        if role == "student":
            class_id = _safe_id(class_id, "학급 ID")
            self._verify_class_access(actor, class_id, action="read")
            room = self._open_room(game_id, class_id)
            grant_run_id = room.get("run_id")
            if pointer_version is not None:
                content_version = self._room_content_version(room, pointer_version)
        elif class_id:
            class_id = _safe_id(class_id, "학급 ID")
            self._verify_class_access(actor, class_id, required_role="teacher", action="read")
        else:
            class_id = None
        if pointer_version is not None and content_version is None:
            content_version = {"version_id": pointer_version["id"],
                               "artifact_prefix": pointer_version["artifact_prefix"]}

        token, expires_at = self._store_content_grant(
            game_id, actor, role, class_id, grant_run_id, content_version)
        if content_version:
            # The version the grant is bound to decides which entry file to open.
            entry_source = pointer_version
            if content_version["version_id"] != pointer_version["id"]:
                snap = self.db.collection(GAME_VERSIONS).document(content_version["version_id"]).get()
                entry_source = snap.to_dict() or {}
            endpoints = entry_source.get("endpoints") or {}
            module = {**module, "entry_file": entry_source.get("entry_file")}
        else:
            endpoints = module.get("endpoints") or {}
        entry = endpoints.get("student") or module.get("entry_file")
        if role == "teacher" and payload.get("view") == "teacher" and endpoints.get("teacher"):
            entry = endpoints["teacher"]
        return {"path": _module_grant_url(game_id, token, entry), "expires_at": expires_at}

    def _store_content_grant(self, game_id, actor, role, class_id, grant_run_id, content_version):
        token = secrets.token_urlsafe(24)
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(seconds=GAME_CONTENT_GRANT_SECONDS)).isoformat()
        self.db.collection(GAME_CONTENT_GRANTS).document(_grant_doc_id(token)).set({
            "module_id": game_id, "actor_id": actor["id"], "role": role, "class_id": class_id,
            "created_at": now.isoformat(), "expires_at": expires_at,
            **({"run_id": grant_run_id} if role == "student" and grant_run_id else {}),
            **({"content_version": content_version} if content_version else {}),
        })
        return token, expires_at

    def _issue_builtin_content_grant(self, actor, game_id, payload):
        """Admission ticket of a built-in game that runs from its platform product.

        A student gets the version the room was opened with; a room opened before T5
        (no pinned version) must be opened again. A built-in without a product is
        unavailable.
        """
        unsupported = IdentityError("이 게임은 입장권이 필요하지 않습니다.", 400, "CONTENT_GRANT_UNSUPPORTED")
        if game_id not in BUILTIN_PRODUCT_SOURCES:
            raise unsupported
        role = actor.get("role")
        class_id = payload.get("class_id")
        grant_run_id = None
        if role == "student":
            class_id = _safe_id(class_id, "학급 ID")
            self._verify_class_access(actor, class_id, action="read")
            try:
                room = self._open_room(game_id, class_id)
            except IdentityError:
                if _builtin_product_module(self.db, game_id) is None:
                    raise _builtin_product_unavailable()
                raise
            self._assert_room_reopened(game_id, room)
            content_version = self._room_content_version(room, None)
            grant_run_id = room.get("run_id")
        elif role == "teacher":
            virtual = _builtin_product_module(self.db, game_id)
            if virtual is None:
                raise _builtin_product_unavailable()
            self._require_builtin_in_library(actor, game_id)
            if class_id:
                class_id = _safe_id(class_id, "학급 ID")
                self._verify_class_access(actor, class_id, required_role="teacher", action="read")
            else:
                class_id = None
            try:
                resolved = _resolve_pointer(self.db, virtual, full=False)
            except IdentityError as exc:
                if exc.code == "GAME_REVOKED":  # revoked between the two reads
                    raise _builtin_product_unavailable()
                raise
            content_version = {"version_id": resolved["id"], "artifact_prefix": resolved["artifact_prefix"]}
        else:
            raise IdentityError("유효한 역할이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
        token, expires_at = self._store_content_grant(
            game_id, actor, role, class_id, grant_run_id, content_version)
        entry = self._version_entry_file(content_version["version_id"])
        return {"path": _module_grant_url(game_id, token, entry), "expires_at": expires_at}

    def _version_entry_file(self, version_id):
        snap = self.db.collection(GAME_VERSIONS).document(str(version_id)).get()
        row = snap.to_dict() if snap.exists else None
        row = row or {}
        return (row.get("endpoints") or {}).get("student") or row.get("entry_file")

    def _builtin_product_version(self, game_id, room=None, config=None):
        """Version id a built-in product runs from, or None when it cannot run.

        A running room decides by the version it was opened with (None for a room opened
        before T5, which has none); with no running room (teacher preview, list before
        opening) the configured product decides. There is no copy to fall back to.
        """
        if game_id not in BUILTIN_PRODUCT_SOURCES:
            return None
        if isinstance(room, dict):
            pinned = room.get("content_version")
            if isinstance(pinned, dict) and pinned.get("version_id"):
                return str(pinned["version_id"])
            return None
        virtual = _builtin_product_module(self.db, game_id, config=config)
        if virtual is None:
            return None
        try:
            return _resolve_pointer(self.db, virtual, full=False)["id"]
        except IdentityError as exc:
            if exc.code == "GAME_REVOKED":
                return None
            raise

    def _builtin_student_path(self, game_id, room=None, config=None):
        """Student path of a built-in: its product content path, or None when it cannot run
        (product unavailable, or a room opened before T5 that must be opened again). Engine
        games keep their own ``/play/<id>/...`` path."""
        if game_id not in BUILTIN_PRODUCT_SOURCES:
            return BUILTIN_GAMES[game_id].get("student_path")
        version_id = self._builtin_product_version(game_id, room, config)
        if version_id is None:
            return None
        return _module_content_url(game_id, self._version_entry_file(version_id))

    def _assert_room_reopened(self, game_id, room):
        """409 GAME_ROOM_REOPEN_REQUIRED for a product built-in's room opened before T5.

        Such a room has no ``content_version``: it ran from a Hosting copy that no longer
        exists. Only the teacher's stop still works on it.
        """
        if game_id not in BUILTIN_PRODUCT_SOURCES:
            return
        pinned = room.get("content_version") if isinstance(room, dict) else None
        if not isinstance(pinned, dict) or not pinned.get("version_id"):
            raise IdentityError(GAME_ROOM_REOPEN_REQUIRED_MESSAGE, 409, "GAME_ROOM_REOPEN_REQUIRED")

    def _room_content_version(self, room, fallback_version):
        """Version a running room was opened with, if it is still approved.

        Rooms opened before the module became a pointer carry none; they use the
        version resolved now. A room whose own version was revoked is 403.
        """
        content_version = room.get("content_version")
        if not isinstance(content_version, dict) or not content_version.get("version_id"):
            return {"version_id": fallback_version["id"],
                    "artifact_prefix": fallback_version["artifact_prefix"]}
        version = _version_state(self.db, content_version["version_id"])
        if (not version or version.get("status") != "approved"
                or version.get("artifact_prefix") != content_version.get("artifact_prefix")):
            raise IdentityError(GAME_REVOKED_MESSAGE, 403, "GAME_REVOKED")
        return {"version_id": content_version["version_id"],
                "artifact_prefix": content_version["artifact_prefix"]}

    def _generate_room_code(self):
        return f"{secrets.randbelow(9000) + 1000}"

    # --------------------------------------------------------------------------
    # Status & Participation
    # --------------------------------------------------------------------------
    def _owned_module(self, actor, game_id, *, required=True, tx=None):
        self._teacher_uid(actor)
        snap = self.db.collection("gameModules").document(game_id).get(transaction=tx)
        if not snap.exists:
            if required:
                raise IdentityError("설치된 모듈을 찾을 수 없습니다.", 404, "MODULE_NOT_FOUND")
            return None
        module = snap.to_dict() or {}
        if module.get("owner_id") != actor["id"]:
            raise IdentityError("내 계정에 설치한 모듈만 관리할 수 있습니다. 소유자 미지정 모듈은 운영자 확인이 필요합니다.",
                                403, "MODULE_OWNER_REQUIRED")
        return module

    # --------------------------------------------------------------------------
    # Built-in game library (which built-ins appear in a teacher's console)
    # --------------------------------------------------------------------------
    def builtin_library_ids(self, actor):
        """Built-in game ids in this teacher's console, in BUILTIN_GAMES order."""
        snap = self.db.collection(TEACHER_GAME_LIBRARY).document(actor["id"]).get()
        if not snap.exists:
            # Accounts from before the library existed keep every built-in.
            return list(BUILTIN_GAMES)
        stored = (snap.to_dict() or {}).get("builtin_ids")
        stored = {MERGED_BUILTIN_IDS.get(game_id, game_id) for game_id in stored} if isinstance(stored, list) else set()
        return [game_id for game_id in BUILTIN_GAMES if game_id in stored]

    def builtin_in_library(self, actor, game_id):
        return game_id in self.builtin_library_ids(actor)

    def _require_builtin_in_library(self, actor, game_id):
        if game_id in BUILTIN_GAMES and not self.builtin_in_library(actor, game_id):
            raise IdentityError("마켓플레이스에서 이 게임을 게임 관제실에 담은 뒤 수업을 열 수 있습니다.",
                                409, "BUILTIN_NOT_IN_LIBRARY")

    def set_builtin_in_library(self, actor, game_id, present):
        """Add a built-in to (or remove it from) the teacher's game console."""
        self._teacher_uid(actor)
        game_id = _safe_id(game_id, "게임 ID")
        if game_id not in BUILTIN_GAMES:
            raise IdentityError("기본 제공 게임을 찾을 수 없습니다.", 404, "BUILTIN_GAME_NOT_FOUND")
        if present and game_id in self.retired_engines():
            raise _engine_game_retired()
        if not present:
            running = (self.db.collection("gameRooms")
                       .where("teacher_id", "==", actor["id"])
                       .where("game_id", "==", game_id)
                       .where("status", "==", "running").limit(1).stream())
            if any(True for _ in running):
                raise IdentityError("진행 중인 학급 방을 먼저 닫은 뒤 관제실에서 뺄 수 있습니다.",
                                    409, "GAME_ROOM_RUNNING")
        current = set(self.builtin_library_ids(actor))
        already = game_id in current
        if present:
            current.add(game_id)
        else:
            current.discard(game_id)
        now_iso = datetime.now(timezone.utc).isoformat()
        library_ref = self.db.collection(TEACHER_GAME_LIBRARY).document(actor["id"])
        library_snap = library_ref.get()
        created_at = ((library_snap.to_dict() or {}).get("created_at")
                      if library_snap.exists else None) or now_iso
        library_ref.set({
            "builtin_ids": [key for key in BUILTIN_GAMES if key in current],
            "created_at": created_at, "updated_at": now_iso,
        })
        return {"game_id": game_id, "in_library": bool(present),
                "changed": already != bool(present),
                "title": BUILTIN_GAMES[game_id]["title"]}

    def retired_engines(self, config=None):
        """Engine games whose engine route is closed (one read of the switch document)."""
        return retired_engine_ids(_load_builtin_config(self.db) if config is None else config)

    def builtin_catalog(self, actor, library=None, retired=frozenset()):
        """Every built-in (retired engine games excluded) with whether it is in this teacher's console."""
        library = set(self.builtin_library_ids(actor) if library is None else library)
        rows = []
        for game_id, spec in BUILTIN_GAMES.items():
            if game_id in retired:
                continue
            description, category = BUILTIN_MARKET_INFO.get(game_id, ("", ""))
            rows.append({
                "id": game_id, "market_id": builtin_market_id(game_id),
                "title": spec["title"], "description": description, "category": category,
                "runtime_type": spec.get("runtime_type", "static"),
                "play_kind": builtin_play_kind(spec),
                "content_mode": bool(spec.get("content_mode")),
                "in_library": game_id in library,
            })
        return rows

    def get_status(self, actor, class_id=None):
        uid = self._teacher_uid(actor)
        if class_id:
            class_id = _safe_id(class_id, "학급 ID")
            self._verify_class_access(actor, class_id, required_role="teacher", action="read")
        engine_configured = bool(os.environ.get("THINKGROW_ENGINE_ORIGIN") and os.environ.get("THINKGROW_ENGINE_BRIDGE_SECRET"))
        server_games_enabled = os.environ.get("THINKGROW_SERVER_GAMES_ENABLED", "0") in {"1", "true", "True"}

        # Combine builtins and installed modules
        games_list = []
        installed_docs = {d.id: d.to_dict() for d in self.db.collection("gameModules").where("owner_id", "==", actor["id"]).stream()}

        config = _load_builtin_config(self.db)
        retired = retired_engine_ids(config)
        library = self.builtin_library_ids(actor)
        all_keys = [key for key in library if key not in retired]
        if retired and class_id:
            # A room opened before the game was retired stays visible so the teacher can close it.
            for key in library:
                if key in retired:
                    room_snap = self.db.collection("gameRooms").document(f"{key}__{class_id}").get()
                    if room_snap.exists and (room_snap.to_dict() or {}).get("status") == "running":
                        all_keys.append(key)
        for k in installed_docs:
            if k not in all_keys and k not in BUILTIN_GAMES:
                all_keys.append(k)

        for key in all_keys:
            spec = BUILTIN_GAMES.get(key)
            installed = installed_docs.get(key)

            title = spec["title"] if spec else (installed.get("name") if installed else key)
            sdk_major = None
            sdk_permissions = []
            installed_shared = installed.get("shared_from") if installed and isinstance(
                installed.get("shared_from"), dict) else {}
            source_module_id = spec["id"] if spec else (
                installed.get("source_module_id") if installed else None
            )
            if not source_module_id and installed_shared.get("source_module_id"):
                source_module_id = installed_shared.get("source_module_id")
            if not source_module_id:
                # Legacy rows were keyed directly by the manifest/source id.
                source_module_id = key
            if spec:
                # A product built-in lists the product path (None = preparing, cannot run);
                # the running room (not today's setting) decides while one is open.
                running_room = None
                if class_id and key in BUILTIN_PRODUCT_SOURCES:
                    status_room_snap = self.db.collection("gameRooms").document(f"{key}__{class_id}").get()
                    status_room = status_room_snap.to_dict() if status_room_snap.exists else None
                    if status_room and status_room.get("status") == "running":
                        running_room = status_room
                student_path = self._builtin_student_path(key, running_room, config)
                teacher_path = spec.get("teacher_path")
            elif installed:
                endpoints = installed.get("endpoints", {})
                if _is_pointer(installed):
                    try:
                        pointed = _resolve_pointer(self.db, installed)
                        endpoints = pointed.get("endpoints") or endpoints
                        installed = {**installed, "entry_file": pointed.get("entry_file"),
                                     "version": pointed.get("version")}
                        sdk_major = _sdk_major_value(pointed.get("sdk_major"))
                        sdk_permissions = _sdk_permission_list(pointed.get("sdk_permissions"))
                    except IdentityError:
                        pass  # revoked: module_status below says so
                else:
                    sdk_major = _sdk_major_value(installed.get("sdk_major"))
                    sdk_permissions = _sdk_permission_list(installed.get("sdk_permissions"))
                student_path = _module_content_url(key, endpoints.get("student") or installed.get("entry_file"))
                teacher_endpoint = endpoints.get("teacher")
                teacher_path = _module_content_url(key, teacher_endpoint) if teacher_endpoint else None
            else:
                student_path = None
                teacher_path = None

            # Scope records are class-specific; a global dashboard never
            # exposes another class's current room.
            scope_snap = (self.db.collection("gameScopes").document(f"{key}__{class_id}").get()
                          if class_id else None)
            scope_data = scope_snap.to_dict() if scope_snap and scope_snap.exists else None

            # Check room for this class
            room_data = None
            if class_id:
                room_snap = self.db.collection("gameRooms").document(f"{key}__{class_id}").get()
                room_data = room_snap.to_dict() if room_snap.exists else None

            is_running = bool(room_data and room_data.get("status") == "running")
            scope_matches_class = bool(class_id and scope_data and scope_data.get("class_id") == class_id)
            is_owned = bool(scope_matches_class and scope_data.get("teacher_id") == actor["id"])
            module_status = "built-in" if spec else (installed.get("status", "installed") if installed else "not-installed")
            if installed and not spec and module_status == "installed" and self._moderation_block(installed):
                module_status = "revoked"
            is_pointer = _is_pointer(installed)
            previous_version = (installed.get("previous_version")
                                if installed and module_status == "installed" and not is_pointer else None)
            has_rollback = False
            if previous_version and previous_version != installed.get("version"):
                backup = self.db.collection("gameModuleBackups").document(f"{key}__{previous_version}").get()
                has_rollback = backup.exists
            legacy_private = bool(
                installed and not spec and installed.get("runtime_type", "static") == "static"
                and not is_pointer and installed.get("source_type") != "approved_catalog"
                and not installed.get("catalog_id")  # old catalog copies may lack source_type
                and (installed.get("legacy_private")
                     or (not installed.get("submission_id") and not installed.get("shared_from"))))
            shared_from = installed.get("shared_from") if installed else None
            shared_share_id = shared_from.get("share_id") if isinstance(shared_from, dict) else None

            games_list.append({
                # ``id`` is the installation id used by every room/rollback/
                # uninstall API. Catalog matching must use source_module_id.
                "id": key,
                "install_id": key,
                "source_module_id": source_module_id,
                "title": title,
                "is_builtin": bool(spec),
                "module_status": module_status,
                "version": installed.get("version") if installed else None,
                "previous_version": previous_version if has_rollback else None,
                "has_rollback": has_rollback,
                "running": is_running,
                "owned": is_owned,
                # A global dashboard must not reveal another class's identity or owner.
                "scope": {"class_id": class_id} if scope_matches_class else None,
                "room_code": room_data.get("room_code") if room_data else None,
                "participant_count": len(room_data.get("participants", {})) if room_data else 0,
                "studentPath": student_path,
                "teacherPath": teacher_path,
                "runtime_type": spec.get("runtime_type", "static") if spec else installed.get("runtime_type", "static"),
                "source_type": installed.get("source_type") if installed else None,
                "catalog_id": installed.get("catalog_id") if installed else None,
                "content_mode": bool(spec and spec.get("content_mode")),
                "sdk_major": sdk_major,
                "sdk_permissions": sdk_permissions,
                "content_set": ({"id": room_data["content_set_id"], "title": room_data.get("content_set_title") or ""}
                                if is_running and room_data.get("content_set_id") else None),
                # The share id is a non-owner-derived snapshot id; it lets the UI
                # mark an installed copy without exposing the publisher's id.
                "shared": bool(shared_share_id),
                "shared_share_id": shared_share_id,
                "engine_configured": engine_configured,
                "server_games_enabled": server_games_enabled,
                **({"engine_retired": True} if key in retired else {}),
                **({"follow": (installed.get("product_ref") or {}).get("follow"),
                    "pinned_version": (installed.get("product_ref") or {}).get("pinned_version")}
                   if is_pointer else {}),
                **({"latest_version": _latest_approved_version(
                        self.db, (installed.get("product_ref") or {}).get("product_id"))
                    if isinstance((installed.get("product_ref") or {}).get("product_id"), str) else None}
                   if is_pointer else {}),
                **({"legacy_private": True} if legacy_private else {}),
            })

        return {
            "games": games_list,
            "builtin_catalog": self.builtin_catalog(actor, library, retired),
            "scopeMode": "multiple-classes-per-engine",
            "capabilities": {
                "bundled_engine": engine_configured,
                "server_games": server_games_enabled,
                "static_games": True,
                "content_games": True,
            },
        }

    def get_participation(self, actor):
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("먼저 생각쑥쑥 또는 학급 화면에 로그인하세요.", 401, "AUTH_REQUIRED")

        class_id = actor.get("class_id")
        if not class_id and actor.get("role") == "student":
            # Lookup student membership
            mems = self.db.collection("classMemberships").where("student_id", "==", actor["id"]).stream()
            for m in mems:
                if (m.to_dict() or {}).get("active"):
                    class_id = (m.to_dict() or {}).get("class_id")
                    break

        if not class_id:
            return {"games": []}

        # Find running rooms for this class
        rooms = (
            self.db.collection("gameRooms")
            .where("class_id", "==", class_id)
            .where("status", "==", "running")
            .stream()
        )

        entries = []
        config = _load_builtin_config(self.db)
        retired = retired_engine_ids(config)
        for r in rooms:
            data = r.to_dict()
            gid = data.get("game_id")
            if gid in retired:
                continue  # a retired engine game is not offered to students any more
            spec = BUILTIN_GAMES.get(gid)
            if spec:
                title = spec["title"]
                path = self._builtin_student_path(gid, data, config)
                runtime_type = spec.get("runtime_type", "static")
            else:
                module_snap = self.db.collection("gameModules").document(gid).get()
                module_doc = module_snap.to_dict() if module_snap.exists else {}
                if not module_snap.exists or module_doc.get("status") != "installed":
                    continue
                if self._moderation_block(module_doc):
                    continue
                title = module_doc.get("name") or gid
                path = _module_content_url(
                    gid,
                    (module_doc.get("endpoints") or {}).get("student") or module_doc.get("entry_file"),
                )
                runtime_type = module_doc.get("runtime_type", "static")
            entries.append({
                "id": gid,
                "title": title,
                "path": path,
                "class_id": class_id,
                "runtime_type": runtime_type,
                "version": (data.get("runtime_snapshot") or {}).get("version"),
                "content_mode": bool(spec and spec.get("content_mode")),
                "content_session_id": data.get("content_session_id") if spec and spec.get("content_mode") else None,
                "mode": "학급 제한",
            })

        return {"games": entries}

    # --------------------------------------------------------------------------
    # Class-wide game report (read-only, evidence-grounded)
    # --------------------------------------------------------------------------
    def _class_roster(self, class_id):
        """Active students of one class, resolved to display names.

        Mirrors the roster authority used elsewhere: a membership is the
        enrolment record, and the student profile only supplies the name.
        """
        roster = {}
        members = self.db.collection("classMemberships").where("class_id", "==", class_id).stream()
        for member in members:
            data = member.to_dict() or {}
            if data.get("active") is not True:
                continue
            student_id = data.get("student_id")
            if not isinstance(student_id, str) or not student_id:
                continue
            profile = self.db.collection("students").document(student_id).get()
            profile_data = profile.to_dict() if profile.exists else None
            roster[student_id] = (profile_data or {}).get("name") or "학생"
        return roster

    def get_class_game_report(self, actor, class_id):
        """Per-game class report built only from records that actually exist.

        Record sources and their trust levels are kept separate:
        - `gameRooms` participants = participation/connection record only.
        - `gameActivityLogs` = student self-report, never a verified result.
        - `gameContentProgress`/`gameContentAttempts` = server-graded question-game
          results, included only for sessions the teacher already finished.
        Nothing is summed, ranked, or graded across games, and no per-game field is
        invented when the underlying record does not carry it.
        """
        class_id = _safe_id(class_id, "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="read", roster=True)

        roster = self._class_roster(class_id)
        games = {}

        def game_entry(game_id):
            game_id = str(game_id)
            entry = games.get(game_id)
            if entry is None:
                title, subject = _game_report_label(game_id)
                if title == game_id and game_id not in BUILTIN_GAMES:
                    # An installed game: its own name, not the install id.
                    module = self.db.collection("gameModules").document(game_id).get()
                    name = (module.to_dict() or {}).get("name") if module.exists else None
                    if isinstance(name, str) and name.strip():
                        title = name.strip()[:100]
                entry = {
                    "game_id": game_id,
                    "title": title,
                    "subject": subject,
                    "participation": None,
                    "content_results": None,
                    "server_checked_answers": None,
                    "sdk_results": None,
                    "activity": None,
                    "notes": [],
                }
                games[game_id] = entry
            return entry

        # 1. Participation / connection record (never a play or result claim).
        rooms = self.db.collection("gameRooms").where("class_id", "==", class_id).stream()
        for snap in rooms:
            data = snap.to_dict() or {}
            game_id = data.get("game_id") or str(snap.id).split("__")[0]
            participants = data.get("participants") or {}
            rows = []
            for student_id, player in participants.items():
                if student_id not in roster:
                    continue
                player = player if isinstance(player, dict) else {}
                rows.append({
                    "student_id": student_id,
                    "name": roster[student_id],
                    "joined_at": _report_iso(player.get("joined_at")),
                    "last_seen_at": _report_iso(player.get("last_seen_at")),
                })
            rows.sort(key=lambda row: (row["name"], row["student_id"]))
            # A room document alone is not evidence: when no active student of the
            # selected class joined it, the room must not create a report row. If
            # the same game has other real records (activity log or finished
            # question results), those sections still create and populate the row.
            if not rows:
                continue
            game_entry(game_id)["participation"] = {
                "source": "gameRooms",
                "room_status": data.get("status"),
                "joined_count": len(rows),
                "students": rows,
            }
            # Results an SDK game stored for the room's last run (sdk-result). With a teacher content set
            # the server checked every pair and computed them; otherwise they are the device's report.
            sdk_rows = []
            for student_id, player in participants.items():
                result = (player or {}).get("sdk_result") if isinstance(player, dict) else None
                if student_id not in roster or not isinstance(result, dict) or result.get("run_id") != data.get("run_id"):
                    continue
                check = result.get("content_check") if isinstance(result.get("content_check"), dict) else {}
                sdk_rows.append({
                    "student_id": student_id, "name": roster[student_id],
                    "score": result.get("score"), "max_score": result.get("max_score"),
                    "correct": result.get("correct"), "total": result.get("total"),
                    "mistakes": check.get("mistakes") if check else None,
                    "at": _report_iso(result.get("at")),
                })
            if sdk_rows:
                sdk_rows.sort(key=lambda row: (row["name"], row["student_id"]))
                game_entry(game_id)["sdk_results"] = {
                    "source": "gameRooms.sdk_result",
                    "server_checked": bool(data.get("content_set_id")),
                    "content_set_title": str(data.get("content_set_title") or "")[:100],
                    "room_status": data.get("status"),
                    "student_count": len(sdk_rows),
                    "students": sdk_rows,
                }

        # 2. Server-validated answers for the built-in static question mini-games.
        # Older/device-reported score events remain in the self-report section below.
        verified_minigame = {}
        activity = {}
        logs = self.db.collection("gameActivityLogs").where("class_id", "==", class_id).stream()
        for snap in logs:
            data = snap.to_dict() or {}
            game_id = data.get("game_id")
            student_id = data.get("student_id")
            if not isinstance(game_id, str) or not game_id or student_id not in roster:
                continue
            created = data.get("created_at")
            event_type = data.get("event_type")
            is_verified_minigame_answer = (
                game_id in {"fraction_blitz", "word_match"}
                and event_type == "minigame_answer"
                and data.get("verification_contract") == "mini-answer-v1"
                and data.get("score_source") == "server_answer_validation"
                and data.get("official_grade") is False
                and type(data.get("question_id")) is int
                and type(data.get("answer_correct")) is bool
            )
            if is_verified_minigame_answer:
                record = verified_minigame.setdefault(game_id, {
                    "answer_count": 0, "correct_count": 0,
                    "latest_answer_at": None, "students": {},
                })
                record["answer_count"] += 1
                record["correct_count"] += int(data["answer_correct"])
                if _report_later(record["latest_answer_at"], created):
                    record["latest_answer_at"] = _report_iso(created)
                student = record["students"].setdefault(student_id, {
                    "student_id": student_id, "name": roster[student_id],
                    "answer_count": 0, "correct_count": 0, "latest_answer_at": None,
                })
                student["answer_count"] += 1
                student["correct_count"] += int(data["answer_correct"])
                if _report_later(student["latest_answer_at"], created):
                    student["latest_answer_at"] = _report_iso(created)
                continue
            record = activity.setdefault(game_id, {
                "event_count": 0, "latest_event_at": None, "latest_event_type": None, "students": {},
            })
            record["event_count"] += 1
            if _report_later(record["latest_event_at"], created):
                record["latest_event_at"] = _report_iso(created)
                record["latest_event_type"] = event_type
            student = record["students"].setdefault(student_id, {
                "student_id": student_id, "name": roster[student_id],
                "event_count": 0, "latest_event_at": None, "latest_event_type": None,
            })
            student["event_count"] += 1
            if _report_later(student["latest_event_at"], created):
                student["latest_event_at"] = _report_iso(created)
                student["latest_event_type"] = event_type
        for game_id, record in activity.items():
            record["students"] = sorted(
                record["students"].values(), key=lambda row: (row["name"], row["student_id"]))
            game_entry(game_id)["activity"] = {
                "verified": False,
                "source": "gameActivityLogs",
                "event_count": record["event_count"],
                "student_count": len(record["students"]),
                "latest_event_at": record["latest_event_at"],
                "latest_event_type": record["latest_event_type"],
                "students": record["students"],
            }
        for game_id, record in verified_minigame.items():
            record["students"] = sorted(
                record["students"].values(), key=lambda row: (row["name"], row["student_id"]))
            game_entry(game_id)["server_checked_answers"] = {
                "server_checked": True,
                "source": "gameActivityLogs:mini-answer-v1",
                "answer_count": record["answer_count"],
                "correct_count": record["correct_count"],
                "latest_answer_at": record["latest_answer_at"],
                "student_count": len(record["students"]),
                "students": record["students"],
            }

        # 3. Server-graded question-game results, only from finished sessions.
        sessions = {}
        session_docs = self.db.collection("gameContentSessions").where("class_id", "==", class_id).stream()
        for snap in session_docs:
            data = snap.to_dict() or {}
            if data.get("status") not in VERIFIED_CONTENT_SESSION_STATUSES:
                continue
            sessions[str(snap.id)] = data

        if sessions:
            progress_by_game = {}
            for game_id in {s.get("game_id") for s in sessions.values()
                            if isinstance(s.get("game_id"), str) and s.get("game_id")}:
                progress_by_game[game_id] = {}

            progress_docs = self.db.collection("gameContentProgress").where("class_id", "==", class_id).stream()
            for snap in progress_docs:
                data = snap.to_dict() or {}
                session = sessions.get(str(data.get("session_id")))
                student_id = data.get("student_id")
                if session is None or student_id not in roster:
                    continue
                game_id = data.get("game_id") or session.get("game_id")
                if not isinstance(game_id, str) or not game_id:
                    continue
                student = progress_by_game.setdefault(game_id, {}).setdefault(student_id, {
                    "problems_attempted": 0, "problems_solved": 0,
                    "score_total": 0, "max_score_total": 0, "attempt_count": 0,
                    "latest_result_at": None,
                })
                student["problems_attempted"] += 1
                student["problems_solved"] += int(data.get("solved") is True)
                student["score_total"] += int(data.get("score") or 0)
                student["max_score_total"] += int(data.get("max_score") or 0)
                student["attempt_count"] += int(data.get("attempts") or 0)
                if _report_later(student["latest_result_at"], data.get("updated_at")):
                    student["latest_result_at"] = _report_iso(data.get("updated_at"))

            attempts_by_game = {}
            attempt_docs = self.db.collection("gameContentAttempts").where("class_id", "==", class_id).stream()
            for snap in attempt_docs:
                data = snap.to_dict() or {}
                session = sessions.get(str(data.get("session_id")))
                student_id = data.get("student_id")
                if session is None or student_id not in roster:
                    continue
                game_id = data.get("game_id") or session.get("game_id")
                if not isinstance(game_id, str) or not game_id:
                    continue
                student = attempts_by_game.setdefault(game_id, {}).setdefault(student_id, {
                    "attempt_records": 0,
                    "first_attempt_at": None, "first_attempt_correct": None,
                    "latest_attempt_at": None, "latest_attempt_correct": None,
                })
                created = data.get("created_at")
                student["attempt_records"] += 1
                if _report_earlier(student["first_attempt_at"], created):
                    student["first_attempt_at"] = _report_iso(created)
                    student["first_attempt_correct"] = data.get("is_correct") is True
                if _report_later(student["latest_attempt_at"], created):
                    student["latest_attempt_at"] = _report_iso(created)
                    student["latest_attempt_correct"] = data.get("is_correct") is True

            for game_id, students in progress_by_game.items():
                game_sessions = [s for s in sessions.values() if s.get("game_id") == game_id]
                latest_session = None
                for session in game_sessions:
                    if latest_session is None or _report_later(latest_session.get("created_at"), session.get("created_at")):
                        latest_session = session
                attempt_students = attempts_by_game.get(game_id, {})
                rows = []
                for student_id, student in students.items():
                    attempt = attempt_students.get(student_id, {})
                    student.update({
                        "student_id": student_id,
                        "name": roster[student_id],
                        "first_attempt_at": attempt.get("first_attempt_at"),
                        "first_attempt_correct": attempt.get("first_attempt_correct"),
                        "latest_attempt_at": attempt.get("latest_attempt_at"),
                        "latest_attempt_correct": attempt.get("latest_attempt_correct"),
                    })
                    rows.append(student)
                rows.sort(key=lambda row: (row["name"], row["student_id"]))
                latest_result_at = None
                for row in rows:
                    if _report_later(latest_result_at, row.get("latest_result_at")):
                        latest_result_at = row.get("latest_result_at")
                game_entry(game_id)["content_results"] = {
                    "verified": True,
                    "source": "gameContentProgress",
                    "session_count": len(game_sessions),
                    "latest_session_id": str(latest_session.get("id")) if latest_session else None,
                    "latest_result_at": latest_result_at,
                    "student_count": len(rows),
                    "students": rows,
                }

        # 4. Classification, provenance notes, and stable ordering.
        for entry in games.values():
            sources = []
            if entry["content_results"]:
                sources.append("content_results")
            if entry["server_checked_answers"]:
                sources.append("server_checked_answers")
            if entry["sdk_results"]:
                sources.append("sdk_results")
            if entry["activity"]:
                sources.append("activity_log")
            if entry["participation"] and entry["participation"]["joined_count"] > 0:
                sources.append("participation")
            entry["sources"] = sources

            if entry["content_results"]:
                entry["record_kind"] = "verified_results"
            elif entry["sdk_results"] and entry["sdk_results"]["server_checked"]:
                entry["record_kind"] = "sdk_server_checked"
            elif entry["server_checked_answers"]:
                entry["record_kind"] = "server_checked_answers"
            else:
                entry["record_kind"] = "activity_log" if entry["activity"] else (
                    "sdk_device_report" if entry["sdk_results"] else ("participation" if sources else "no_records"))
            if entry["content_results"]:
                entry["notes"].append(
                    "서버가 채점한 문항 게임 결과입니다. 완료·종료된 세션만 포함하며 "
                    "공식 성적이나 학급 경제 점수와 연결되지 않습니다.")
                students = entry["content_results"]["students"]
                if students and not any(row.get("first_attempt_at") for row in students):
                    entry["notes"].append(
                        "이 게임은 누적 시도 수만 남아 있어 최초 시도 결과를 표시하지 않습니다.")
            if entry["server_checked_answers"]:
                entry["notes"].append(
                    "학생 기기에서 보낸 답안을 서버 정답표와 대조한 연습 기록입니다. 실제로 직접 풀이했는지는 확인할 수 없으며 공식 성적이나 학습 수준 판정이 아닙니다.")

            if entry["activity"]:
                entry["notes"].append(
                    "학생이 기기에서 직접 보고한 활동 기록입니다. 서버가 정답이나 학습 성과를 검증하지 않았습니다.")
            if entry["sdk_results"]:
                sdk = entry["sdk_results"]
                entry["notes"].append(
                    (f"선생님 문항 세트 「{sdk['content_set_title']}」로 연 방의 결과입니다. " if sdk["content_set_title"] else
                     "선생님 문항 세트로 연 방의 결과입니다. ")
                    + "짝 판정과 점수는 서버가 확인했습니다. 공식 성적이 아닙니다."
                    if sdk["server_checked"] else
                    "게임이 학생 기기에서 보고한 점수입니다. 서버가 정답을 확인하지 않았으며 공식 성적이 아닙니다.")
            if entry["participation"] and not entry["content_results"] and not entry["activity"] and not entry["sdk_results"]:
                entry["notes"].append("게임 방 참여(연결) 기록만 있고 학습 결과 자료는 없습니다.")

        return {
            "class_id": class_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "games": sorted(games.values(), key=lambda entry: (entry["title"], entry["game_id"])),
            "scope_note": (
                "게임별 기록 출처가 다릅니다. 문항 게임 결과는 서버가 채점한 값으로 완료·종료된 세션만 "
                "반영합니다. 분수 스피드·단어 매칭 미니게임은 학생 기기 제출값을 서버 정답표와 대조한 연습 답안으로 "
                "별도 기록하며 직접 풀이 여부를 보증하지 않습니다. 그 밖의 미니게임 점수와 활동 로그는 학생 기기 보고로 "
                "학습 성과가 아닙니다. 업로드한 게임을 선생님 문항 세트로 열면 짝 판정과 점수를 서버가 확인합니다. 게임 간 점수 "
                "합산·순위·등급은 만들지 않으며 점수·시간·반복 횟수만으로 학습 수준을 판단하지 않습니다. "
                "게임 성찰 과제는 문제·과제 기록에 게임 식별자가 없어 게임 기록에 연결하지 않았습니다."
            ),
        }

    # --------------------------------------------------------------------------
    # Game Room Lifecycle (Teacher)
    # --------------------------------------------------------------------------
    def _start_content_set(self, actor, game_id, class_id, payload):
        """Validated ``{id, version, title}`` of the optional ``content_set_id`` of a start, or None.
        Only an installed SDK game with the "content" permission may carry a set, and the set must be the
        teacher's own, of this class, with at least one matching item. Sets are immutable snapshots."""
        set_id = payload.get("content_set_id")
        if set_id is None or set_id == "":
            return None
        if not isinstance(set_id, str) or not SDK_CONTENT_ID.fullmatch(set_id):
            raise IdentityError("문항 세트 ID를 확인해 주세요.", 400, "INVALID_PAYLOAD")
        if game_id in BUILTIN_GAMES or "content" not in self._sdk_info(game_id)["sdk_permissions"]:
            raise IdentityError("이 게임은 문항 세트를 사용할 수 없습니다.", 400, "CONTENT_NOT_SUPPORTED")
        snap = self.db.collection("gameContentSets").document(set_id).get()
        row = snap.to_dict() if snap.exists else None
        if not row or row.get("owner_id") != actor["id"] or row.get("class_id") != class_id:
            raise IdentityError("문항 세트를 찾을 수 없습니다.", 404, "CONTENT_SET_NOT_FOUND")
        if not self._matching_items(row):
            raise IdentityError("이 문항 세트에는 연결형 문항이 없어 이 게임에서 쓸 수 없습니다.", 409, "CONTENT_SET_NO_MATCHING")
        return {"id": set_id, "version": row.get("version", 1), "title": str(row.get("title") or "")[:100]}

    @staticmethod
    def _matching_items(content_set):
        """The items an SDK content run uses, as ``[(item, pairs)]``: matching items only, the first 30,
        one per source problem, with 2..8 non-empty cards a side, and ``pairs`` the set of
        ``(left_id, right_id)`` of the item that point at existing cards (1..8 of them).
        sdk-content shows exactly these, sdk-check accepts exactly these and the result counts exactly
        these, so the verified total is always reachable."""
        items = content_set.get("items") if isinstance(content_set, dict) else None
        out, seen = [], set()
        for item in (items if isinstance(items, list) else []):
            if len(out) >= 30:
                break
            if (not isinstance(item, dict) or item.get("question_type") != "matching"
                    or not isinstance(item.get("question_config"), dict)
                    or not isinstance(item.get("source_problem_id"), str)
                    or not SDK_CONTENT_ID.fullmatch(item["source_problem_id"])
                    or item["source_problem_id"] in seen):
                continue
            config = item["question_config"]
            sides = []
            for side in ("left_items", "right_items"):
                cards = config.get(side)
                ok = (isinstance(cards, list) and 2 <= len(cards) <= 8
                      and all(isinstance(c, dict) and str(c.get("text") or "").strip() and c.get("id") is not None
                              for c in cards))
                sides.append({str(c.get("id")) for c in cards} if ok else None)
            if sides[0] is None or sides[1] is None:
                continue
            pairs = {(str(p.get("left_id")), str(p.get("right_id"))) for p in (config.get("pairs") or [])
                     if isinstance(p, dict) and str(p.get("left_id")) in sides[0] and str(p.get("right_id")) in sides[1]}
            if not 1 <= len(pairs) <= 8:
                continue
            seen.add(item["source_problem_id"])
            out.append((item, pairs))
        return out

    def start_game(self, actor, game_id, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="game")
        game_id = _safe_id(game_id, "게임 ID")

        if BUILTIN_GAMES.get(game_id, {}).get("content_mode"):
            raise IdentityError("문항 게임은 교사 문항 세트와 모드를 선택해 시작해 주세요.", 409, "CONTENT_SESSION_REQUIRED")
        if game_id in ENGINE_GAME_IDS and game_id in self.retired_engines():
            raise _engine_game_retired()
        self._require_builtin_in_library(actor, game_id)

        if game_id not in BUILTIN_GAMES:
            module = self._owned_module(actor, game_id)
            if module.get("status") != "installed":
                raise IdentityError("설치된 게임만 열 수 있습니다.", 409, "MODULE_NOT_INSTALLED")

        from google.cloud.firestore import transactional

        scope_ref = self.db.collection("gameScopes").document(f"{game_id}__{class_id}")
        room_ref = self.db.collection("gameRooms").document(f"{game_id}__{class_id}")
        now_iso = datetime.now(timezone.utc).isoformat()
        room_code = self._generate_room_code()
        run_id = secrets.token_urlsafe(18)

        content_set = self._start_content_set(actor, game_id, class_id, payload)

        started = {}

        @transactional
        def _execute_start(transaction):
            runtime_snapshot = None
            content_version = None
            room_snap = room_ref.get(transaction=transaction)
            if game_id not in BUILTIN_GAMES:
                # Serialize start with module updates/rollback; an outside
                # preflight alone permits a stale version to start mid-update.
                current_module = self._owned_module(actor, game_id, tx=transaction)
                if current_module.get("status") != "installed":
                    raise IdentityError("설치된 게임만 열 수 있습니다.", 409, "MODULE_NOT_INSTALLED")
                if self._moderation_block(current_module, tx=transaction):
                    raise IdentityError(GAME_REVOKED_MESSAGE, 403, "GAME_REVOKED")
                if _is_pointer(current_module):
                    # The room keeps this version until it is opened again, even if
                    # a newer one is approved in the meantime.
                    opened = _resolve_pointer(self.db, current_module, transaction)
                    content_version = {"version_id": opened["id"],
                                       "artifact_prefix": opened["artifact_prefix"]}
                if current_module.get("runtime_type") == "server":
                    runtime_snapshot = {key: current_module.get(key) for key in (
                        "id", "runtime_type", "owner_id", "source_module_id", "submission_id", "version",
                        "image_digest", "service_name", "cloud_run_url", "endpoints", "permissions",
                        "identity", "ui", "storage", "asset_packs", "content_sharing")}
                    source = self.db.collection("serverGameSubmissions").document(current_module["submission_id"]).get(transaction=transaction)
                    if not source.exists or (source.to_dict() or {}).get("status") != "deployed":
                        raise IdentityError("이 게임의 실행 승인이 철회되었습니다.", 403, "GAME_REVOKED")

            else:
                if game_id in BUILTIN_PRODUCT_SOURCES:
                    virtual = _builtin_product_module(self.db, game_id, transaction)
                    if virtual is None:
                        raise _builtin_product_unavailable()
                    # Same as a pointer install: the room keeps this version.
                    try:
                        opened = _resolve_pointer(self.db, virtual, transaction)
                    except IdentityError as exc:
                        if exc.code != "GAME_REVOKED":
                            raise
                        raise _builtin_product_unavailable()  # revoked between the two reads
                    content_version = {"version_id": opened["id"],
                                       "artifact_prefix": opened["artifact_prefix"]}
            started["content_version"] = content_version

            # A new room code/run invalidates all participants and sessions
            # from the previous run in this classroom.
            participants = {}

            # All writes must strictly follow all reads in Firestore transactions
            transaction.set(scope_ref, {
                "game_id": game_id,
                "class_id": class_id,
                "teacher_id": actor["id"],
                "updated_at": now_iso,
            })

            transaction.set(room_ref, {
                "game_id": game_id,
                "class_id": class_id,
                "teacher_id": actor["id"],
                "room_code": room_code,
                "run_id": run_id,
                "status": "running",
                "state": {},
                "participants": participants,
                "runtime_snapshot": runtime_snapshot,
                **({"content_version": content_version} if content_version else {}),
                **({"content_set_id": content_set["id"], "content_set_version": content_set["version"],
                    "content_set_title": content_set["title"]} if content_set else {}),
                "created_at": now_iso,
                "updated_at": now_iso,
            })

        transaction = self.db.transaction()
        try:
            _execute_start(transaction)
        finally:
            _clear_room_cache(f"{game_id}__{class_id}")

        spec = BUILTIN_GAMES.get(game_id, {})
        student_path = spec.get("student_path")
        pinned = started.get("content_version")
        if game_id in BUILTIN_GAMES and pinned:
            student_path = _module_content_url(game_id, self._version_entry_file(pinned["version_id"]))
        return {
            "success": True,
            "game_id": game_id,
            "class_id": class_id,
            "room_code": room_code,
            "status": "running",
            "teacherPath": spec.get("teacher_path"),
            "studentPath": student_path,
        }

    def stop_game(self, actor, game_id, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="game")
        game_id = _safe_id(game_id, "게임 ID")

        room_ref = self.db.collection("gameRooms").document(f"{game_id}__{class_id}")
        snap = room_ref.get()
        if not snap.exists:
            raise IdentityError("게임 룸을 찾을 수 없습니다.", 404, "ROOM_NOT_FOUND")

        now_iso = datetime.now(timezone.utc).isoformat()
        room_ref.update({"status": "stopped", "updated_at": now_iso})
        _clear_room_cache(f"{game_id}__{class_id}")
        content_session_id = (snap.to_dict() or {}).get("content_session_id")
        if content_session_id:
            self.db.collection("gameContentSessions").document(content_session_id).update(
                {"status": "stopped", "ended_at": now_iso, "updated_at": now_iso})
        return {"success": True, "status": "stopped"}

    def release_game(self, actor, game_id, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="game")
        game_id = _safe_id(game_id, "게임 ID")

        scope_ref = self.db.collection("gameScopes").document(f"{game_id}__{class_id}")
        scope_snap = scope_ref.get()
        if scope_snap.exists:
            scope_data = scope_snap.to_dict()
            if scope_data.get("teacher_id") != actor["id"]:
                raise IdentityError("담당 교사만 학급 연결을 해제할 수 있습니다.", 403, "RELEASE_DENIED")
            scope_ref.delete()

        # Remove the pre-multi-class record only when it belongs to this class.
        legacy_scope_ref = self.db.collection("gameScopes").document(game_id)
        legacy_scope = legacy_scope_ref.get()
        if legacy_scope.exists and (legacy_scope.to_dict() or {}).get("class_id") == class_id:
            legacy_scope_ref.delete()

        room_ref = self.db.collection("gameRooms").document(f"{game_id}__{class_id}")
        room_snap = room_ref.get()
        if room_snap.exists:
            now_iso = datetime.now(timezone.utc).isoformat()
            room_ref.update({"status": "stopped", "updated_at": now_iso})
            _clear_room_cache(f"{game_id}__{class_id}")
            content_session_id = (room_snap.to_dict() or {}).get("content_session_id")
            if content_session_id:
                self.db.collection("gameContentSessions").document(content_session_id).update(
                    {"status": "stopped", "ended_at": now_iso, "updated_at": now_iso})

        return {"success": True, "released": True}

    # --------------------------------------------------------------------------
    # Realtime Room State Synchronization & Reconnection (Student & Teacher)
    # --------------------------------------------------------------------------
    def join_room(self, actor, game_id, payload, client_ip=""):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, action="read")
        game_id = _safe_id(game_id, "게임 ID")
        room_code = str(payload.get("room_code", "")).strip()

        rate_key = f"game_{game_id}_{class_id}_{client_ip}"
        check_rate_limit(self.db, rate_key, error_message="게임 참여 코드 입력 시도 횟수를 초과했습니다. 잠시 후 다시 시도해 주세요.")

        room_ref = self.db.collection("gameRooms").document(f"{game_id}__{class_id}")
        data = self._open_room(game_id, class_id)
        if game_id not in BUILTIN_GAMES:
            module_snap = self.db.collection("gameModules").document(game_id).get()
            if module_snap.exists and self._moderation_block(module_snap.to_dict() or {}):
                raise IdentityError(GAME_REVOKED_MESSAGE, 403, "GAME_REVOKED")
        else:
            self._assert_room_reopened(game_id, data)
            self._assert_room_not_revoked(game_id, data)

        if not _timing_safe_match(room_code, data.get("room_code", "")):
            record_failed_attempt(self.db, rate_key)
            raise IdentityError("참여 코드가 일치하지 않습니다.", 400, "INVALID_ROOM_CODE")

        clear_failed_attempts(self.db, rate_key)

        # Resolve student name
        student_id = actor["id"]
        student_name = actor.get("name", "학생")
        if actor.get("role") == "student":
            s_snap = self.db.collection("students").document(student_id).get()
            if s_snap.exists:
                student_name = s_snap.to_dict().get("name", student_name)

        now_iso = datetime.now(timezone.utc).isoformat()
        participants = data.get("participants", {})
        if game_id in {"fraction_blitz", "word_match"}:
            from google.cloud.firestore import transactional
            @transactional
            def join_mini(tx):
                current = room_ref.get(transaction=tx).to_dict() or {}
                if current.get("status") != "running" or not _timing_safe_match(room_code, current.get("room_code", "")):
                    raise IdentityError("방이 변경되었습니다. 새 QR로 입장해 주세요.", 409, "MINIGAME_RUN_CHANGED")
                old = current.get("participants", {}).get(student_id, {})
                player = {"name": student_name, "run_id": current.get("run_id"),
                          "joined_at": old.get("joined_at") or now_iso, "last_seen_at": now_iso,
                          "state": old.get("state", {})}
                if old.get("run_id") == current.get("run_id"):
                    # A product game's SDK record survives coming back into the same run.
                    for key in ("sdk_progress", "sdk_result"):
                        if isinstance(old.get(key), dict):
                            player[key] = old[key]
                tx.update(room_ref, {f"participants.{student_id}": player, "updated_at": now_iso})
                return {**current.get("participants", {}), student_id: player}
            participants = join_mini(self.db.transaction())
            return {"success": True, "game_id": game_id, "class_id": class_id,
                    "room_code": data["room_code"], "state": data.get("state", {}), "participants": participants}
        previous = participants.get(student_id, {})
        participants[student_id] = {
            "name": student_name,
            "run_id": data.get("run_id"),
            "joined_at": participants.get(student_id, {}).get("joined_at") or now_iso,
            "last_seen_at": now_iso,
            "state": participants.get(student_id, {}).get("state") or {},
        }
        if previous.get("run_id") == data.get("run_id"):
            # Coming back into the same run must not give a second result chance.
            for key in ("sdk_progress", "sdk_result"):
                if isinstance(previous.get(key), dict):
                    participants[student_id][key] = previous[key]

        # Updating the whole roster loses other pupils when several join at once.
        # The actor ID is generated by this service (never supplied by the client).
        room_ref.update({f"participants.{student_id}": participants[student_id], "updated_at": now_iso})

        return {
            "success": True,
            "game_id": game_id,
            "class_id": class_id,
            "room_code": data["room_code"],
            "state": data.get("state", {}),
            "participants": participants,
        }

    def sync_room(self, actor, game_id, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, action="read")
        game_id = _safe_id(game_id, "게임 ID")

        room_ref = self.db.collection("gameRooms").document(f"{game_id}__{class_id}")
        snap = room_ref.get()
        if not snap.exists:
            raise IdentityError("게임 룸을 찾을 수 없습니다.", 404, "ROOM_NOT_FOUND")

        data = snap.to_dict()
        now_iso = datetime.now(timezone.utc).isoformat()
        state = data.get("state", {})
        participants = data.get("participants", {})
        role = actor.get("role")
        actor_id = actor["id"]

        if role == "student":
            # 0. A closed room stops students that are already playing (teacher sync is unaffected).
            if data.get("status") != "running":
                raise IdentityError("게임이 종료되었습니다.", 400, "ROOM_STOPPED")
            # 1. Student MUST be joined
            if actor_id not in participants:
                raise IdentityError("게임 룸에 먼저 입장(join)해야 합니다.", 403, "ROOM_NOT_JOINED")

            # 2. Student cannot mutate global room state_delta!
            if "state_delta" in payload and payload["state_delta"] is not None:
                raise IdentityError("학생은 게임 룸의 전역 상태를 임의로 변경할 수 없습니다.", 403, "GLOBAL_STATE_MUTATION_DENIED")

            # 3. Student can only update their own participant_state
            p_state = payload.get("participant_state")
            if isinstance(p_state, dict):
                clean_p_state = {}
                for k, v in list(p_state.items())[:20]:
                    k_str = str(k)[:50]
                    if isinstance(v, (str, int, float, bool)):
                        clean_p_state[k_str] = v
                participants[actor_id].setdefault("state", {}).update(clean_p_state)
            participants[actor_id]["last_seen_at"] = now_iso

        elif role == "teacher":
            # Teacher can update room state_delta
            state_delta = payload.get("state_delta")
            if isinstance(state_delta, dict):
                state.update(state_delta)

        changes = {"updated_at": now_iso}
        if role == "student":
            # Generic state synchronization must not replace server-owned score
            # progress or roll it back from a stale participant snapshot.
            changes[f"participants.{actor_id}.state"] = participants[actor_id].get("state", {})
            changes[f"participants.{actor_id}.last_seen_at"] = now_iso
        else:
            changes["state"] = state
        room_ref.update(changes)

        return {
            "success": True,
            "state": state,
            "participants": participants,
            "status": data.get("status"),
        }

    def get_room_status(self, actor, game_id, class_id):
        """Room status only, for the student shell's periodic "still open?" check."""
        class_id = _safe_id(class_id, "학급 ID")
        role = self._verify_class_access(actor, class_id, action="read")
        game_id = _safe_id(game_id, "게임 ID")
        snap = self.db.collection("gameRooms").document(f"{game_id}__{class_id}").get()
        if not snap.exists:
            raise IdentityError("게임 룸을 찾을 수 없습니다.", 404, "ROOM_NOT_FOUND")
        data = snap.to_dict() or {}
        if role == "student" and data.get("status") == "running":
            # A closed pre-T5 room still answers "stopped" so a game left open on a student's screen ends cleanly.
            self._assert_room_reopened(game_id, data)
        self._assert_room_not_revoked(game_id, data)
        if role == "student":
            mine = (data.get("participants") or {}).get(actor["id"])
            if not isinstance(mine, dict) or mine.get("run_id") != data.get("run_id"):
                raise IdentityError("게임 룸에 먼저 입장(join)해야 합니다.", 403, "ROOM_NOT_JOINED")
        return {"status": data.get("status")}

    def _assert_room_not_revoked(self, game_id, room_data):
        """403 GAME_REVOKED when the installed copy or the room's pinned version was taken down."""
        if game_id in BUILTIN_GAMES:
            pinned = room_data.get("content_version") if game_id in BUILTIN_PRODUCT_SOURCES else None
            if isinstance(pinned, dict) and pinned.get("version_id"):
                # The room runs from a product version: if it was taken down the room stops.
                version_state = _version_state(self.db, str(pinned["version_id"]))
                if not version_state or version_state.get("status") != "approved":
                    raise IdentityError(GAME_REVOKED_MESSAGE, 403, "GAME_REVOKED")
            return
        module_snap = self.db.collection("gameModules").document(game_id).get()
        if module_snap.exists and self._moderation_block(module_snap.to_dict() or {}):
            raise IdentityError(GAME_REVOKED_MESSAGE, 403, "GAME_REVOKED")
        if (module_snap.exists and _is_pointer(module_snap.to_dict())
                and isinstance(room_data.get("content_version"), dict)):
            # A fallback to an older version must not keep a room on a revoked one.
            version_state = _version_state(self.db, str(room_data["content_version"].get("version_id")))
            if not version_state or version_state.get("status") != "approved":
                raise IdentityError(GAME_REVOKED_MESSAGE, 403, "GAME_REVOKED")

    # --------------------------------------------------------------------------
    # SDK bridge (plan R): the student shell relays what a game reports through
    # the postMessage SDK. Everything lives in the room document under
    # participants.{student}.sdk_progress / sdk_result; no collection is added.
    # --------------------------------------------------------------------------
    def _sdk_info(self, game_id, room_data=None):
        """``{sdk_major, sdk_permissions, version}`` of the installed copy (pointer installs
        use the version they currently point at). Built-in games have no SDK, except one
        running from its platform product: that is the version its room was opened with."""
        none = {"sdk_major": None, "sdk_permissions": [], "version": None, "content_scoring": None}
        if game_id in BUILTIN_GAMES:
            version_id = self._builtin_product_version(game_id, room_data or {})
            state = _version_state(self.db, version_id) if version_id else None
            if not state:
                return none
            permissions = _sdk_permission_list(state.get("sdk_permissions"))
            return {"sdk_major": _sdk_major_value(state.get("sdk_major")), "sdk_permissions": permissions,
                    "version": state.get("version") if isinstance(state.get("version"), str) else None,
                    "content_scoring": _sdk_content_scoring(state.get("sdk_content_scoring"), permissions)}
        snap = self.db.collection("gameModules").document(game_id).get()
        module = snap.to_dict() if snap.exists else None
        if not module:
            return none
        if _is_pointer(module):
            source = _resolve_pointer(self.db, module, full=False)
        else:
            source = module
        permissions = _sdk_permission_list(source.get("sdk_permissions"))
        return {"sdk_major": _sdk_major_value(source.get("sdk_major")), "sdk_permissions": permissions,
                "version": source.get("version") if isinstance(source.get("version"), str) else None,
                "content_scoring": _sdk_content_scoring(source.get("sdk_content_scoring"), permissions)}

    def _sdk_student_context(self, actor, game_id, class_id, *, run_id=None, check_run=False, permission=None):
        """Common checks of the student SDK calls. Returns (room_ref, room_data, sdk_info)."""
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        if actor.get("role") == "teacher":
            raise IdentityError("학생만 사용할 수 있습니다.", 403, "STUDENT_ONLY")
        class_id = _safe_id(class_id, "학급 ID")
        game_id = _safe_id(game_id, "게임 ID")
        self._verify_class_access(actor, class_id, action="read")
        room_ref = self.db.collection("gameRooms").document(f"{game_id}__{class_id}")
        snap = room_ref.get()
        if not snap.exists:
            raise IdentityError("게임 룸을 찾을 수 없습니다.", 404, "ROOM_NOT_FOUND")
        data = snap.to_dict() or {}
        if data.get("status") != "running":
            raise IdentityError("게임이 종료되었습니다.", 400, "ROOM_STOPPED")
        mine = (data.get("participants") or {}).get(actor["id"])
        if not isinstance(mine, dict) or mine.get("run_id") != data.get("run_id"):
            raise IdentityError("게임 룸에 먼저 입장(join)해야 합니다.", 403, "ROOM_NOT_JOINED")
        self._assert_room_reopened(game_id, data)
        self._assert_room_not_revoked(game_id, data)
        if check_run and run_id != data.get("run_id"):
            raise IdentityError("게임이 다시 시작되었습니다. 화면을 새로 열어 주세요.", 409, "RUN_CHANGED")
        info = self._sdk_info(game_id, data)
        if permission is not None and (info["sdk_major"] is None or permission not in info["sdk_permissions"]):
            raise IdentityError("이 게임은 해당 기능을 사용할 수 없습니다.", 403, "PERMISSION_DENIED")
        return room_ref, data, info

    def get_play_session(self, actor, game_id, class_id):
        """What the shell needs to start the SDK bridge. No name, student id, session or ticket."""
        room_ref, data, info = self._sdk_student_context(actor, game_id, class_id)
        return {"run_id": data.get("run_id"), "alias": _sdk_alias(data.get("run_id"), actor["id"]),
                "game_version": info["version"], "sdk_major": info["sdk_major"],
                "permissions": info["sdk_permissions"]}

    def _matching_secret(self):
        """Same key the assessment service uses for matching card ids."""
        if self.settings is None:
            raise IdentityError("연결형 문항 보안 키를 사용할 수 없습니다.", 503, "SECRET_KEY_NOT_CONFIGURED")
        from .secret_keys import master_key
        try:
            return master_key(self.settings)
        except RuntimeError as error:
            raise IdentityError("연결형 문항 보안 키가 구성되지 않았습니다.", 503, "SECRET_KEY_NOT_CONFIGURED") from error

    def _room_content_set(self, room_data):
        set_id = room_data.get("content_set_id")
        if not isinstance(set_id, str) or not set_id:
            return None, None
        snap = self.db.collection("gameContentSets").document(set_id).get()
        return set_id, (snap.to_dict() if snap.exists else None)

    def get_sdk_content(self, actor, game_id, class_id, run_id):
        """The matching items of the room's content set as cards with per-student opaque ids; no answers."""
        from .question_types import QuestionValidationError, sanitize_question_for_student
        room_ref, data, info = self._sdk_student_context(
            actor, game_id, class_id, run_id=run_id, check_run=True, permission="content")
        set_id, content_set = self._room_content_set(data)
        items = self._matching_items(content_set) if content_set else []
        if not items:
            return {"set": None}
        secret = self._matching_secret()
        out = []
        for item, pairs in items:
            try:
                safe = sanitize_question_for_student(
                    {**item, "id": item["source_problem_id"]}, actor["id"], data.get("run_id"), secret)
            except QuestionValidationError:
                continue
            config = safe.get("question_config") or {}
            sides = {}
            for side in ("left_items", "right_items"):
                cards = [{"id": str(card.get("id")), "text": str(card.get("text") or "")[:500]}
                         for card in config.get(side, []) if isinstance(card, dict)]
                if not 2 <= len(cards) <= 8 or any(not c["text"] or not SDK_CONTENT_ID.fullmatch(c["id"]) for c in cards):
                    cards = None
                sides[side] = cards
            if not sides["left_items"] or not sides["right_items"]:
                continue
            out.append({"id": item["source_problem_id"], "type": "matching", "title": str(item.get("title") or "")[:200],
                        "pairCount": len(pairs), "left": sides["left_items"], "right": sides["right_items"]})
        if not out:
            return {"set": None}
        return {"set": {"id": set_id, "title": str(content_set.get("title") or "")[:100], "items": out}}

    def check_sdk_pair(self, actor, game_id, payload):
        """Is (left card, right card) a pair of the item? Records the student's found pairs and mistakes."""
        from .question_types import QuestionValidationError, get_matching_student_id_maps
        payload = payload if isinstance(payload, dict) else {}
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        room_ref, data, info = self._sdk_student_context(
            actor, game_id, class_id, run_id=payload.get("run_id"), check_run=True, permission="content")
        game_id = _safe_id(game_id, "게임 ID")
        ids = [payload.get(key) for key in ("item_id", "left_id", "right_id")]
        if any(not isinstance(value, str) or not SDK_CONTENT_ID.fullmatch(value) for value in ids):
            raise IdentityError("카드 정보가 올바르지 않습니다.", 400, "INVALID_PAYLOAD")
        item_id, left_id, right_id = ids
        _, content_set = self._room_content_set(data)
        item, pairs = next(((row, pairs) for row, pairs in self._matching_items(content_set)
                            if row["source_problem_id"] == item_id), (None, None)) if content_set else (None, None)
        if item is None:
            raise IdentityError("이 게임에 포함되지 않은 문항입니다.", 403, "QUESTION_NOT_IN_SESSION")
        config = item["question_config"]
        try:
            _, _, sl_to_orig, sr_to_orig = get_matching_student_id_maps(
                config, student_id=actor["id"], assignment_id=data.get("run_id"), problem_id=item_id,
                id_secret=self._matching_secret())
        except QuestionValidationError as error:
            raise IdentityError(str(error), 400, "INVALID_PAYLOAD") from None
        orig_left, orig_right = sl_to_orig.get(left_id), sr_to_orig.get(right_id)
        if orig_left is None or orig_right is None:
            raise IdentityError("카드 정보가 올바르지 않습니다.", 400, "INVALID_PAYLOAD")
        correct = (str(orig_left), str(orig_right)) in pairs
        sid, run_id = actor["id"], data.get("run_id")
        key = f"{item_id}:{orig_left}:{orig_right}"
        ref = self.db.collection("gameSdkContentProgress").document(f"{game_id}__{class_id}__{run_id}__{sid}")
        now_iso = _sdk_utcnow().isoformat()
        from google.cloud.firestore import transactional

        @transactional
        def _record(transaction):
            # The room may have been stopped or restarted since the check above: decide inside the transaction.
            current = room_ref.get(transaction=transaction).to_dict() or {}
            if current.get("status") != "running":
                raise IdentityError("게임이 종료되었습니다.", 400, "ROOM_STOPPED")
            if current.get("run_id") != run_id:
                raise IdentityError("게임이 다시 시작되었습니다. 화면을 새로 열어 주세요.", 409, "RUN_CHANGED")
            snap = ref.get(transaction=transaction)
            row = snap.to_dict() if snap.exists else {}
            checks = int(row.get("checks") or 0)
            if checks >= SDK_CHECK_LIMIT:
                raise IdentityError("확인 횟수가 너무 많습니다.", 429, "RATE_LIMITED")
            found = sorted(set(row.get("found") or []) | ({key} if correct else set()))
            transaction.set(ref, {
                "game_id": game_id, "class_id": class_id, "run_id": run_id, "student_id": sid,
                "found": found, "mistakes": int(row.get("mistakes") or 0) + (0 if correct else 1),
                "checks": checks + 1, "updated_at": now_iso})

        _record(self.db.transaction())
        return {"correct": correct}

    def save_sdk_progress(self, actor, game_id, payload):
        payload = payload if isinstance(payload, dict) else {}
        room_ref, data, info = self._sdk_student_context(
            actor, game_id, payload.get("class_id"), run_id=payload.get("run_id"), check_run=True, permission="progress")
        value = _sdk_number(payload.get("value"), "진행도", minimum=0, maximum=1)
        stage = payload.get("stage")
        if stage is not None and (not isinstance(stage, str) or len(stage) > SDK_PROGRESS_STAGE_MAX):
            raise IdentityError("진행 단계 값이 올바르지 않습니다.", 400, "INVALID_PAYLOAD")
        sid = actor["id"]
        now = _sdk_utcnow()
        last = ((data.get("participants") or {}).get(sid) or {}).get("sdk_progress")
        if isinstance(last, dict) and last.get("run_id") == data.get("run_id"):
            try:
                last_at = datetime.fromisoformat(str(last.get("at")))
            except ValueError:
                last_at = None
            if last_at is not None and 0 <= (now - last_at).total_seconds() < SDK_PROGRESS_MIN_GAP_SECONDS:
                return {"success": True, "saved": False, "throttled": True}
        room_ref.update({f"participants.{sid}.sdk_progress": {
            "value": value, "stage": stage or "", "run_id": data.get("run_id"), "at": now.isoformat()}})
        return {"success": True, "saved": True}

    def save_sdk_result(self, actor, game_id, payload):
        payload = payload if isinstance(payload, dict) else {}
        room_ref, data, info = self._sdk_student_context(
            actor, game_id, payload.get("class_id"), run_id=payload.get("run_id"), check_run=True, permission="result")
        score = _sdk_number(payload.get("score"), "점수", minimum=0, maximum=SDK_SCORE_LIMIT)
        max_score = _sdk_number(payload.get("max_score"), "만점", minimum=0, maximum=SDK_SCORE_LIMIT, exclusive_min=True)
        duration = _sdk_number(payload.get("duration_ms"), "걸린 시간", minimum=0, maximum=SDK_DURATION_LIMIT_MS, integer=True)
        correct = total = None
        if payload.get("correct") is not None:
            correct = _sdk_number(payload.get("correct"), "맞힌 수", minimum=0, maximum=SDK_COUNT_LIMIT, integer=True)
        if payload.get("total") is not None:
            total = _sdk_number(payload.get("total"), "문항 수", minimum=0, maximum=SDK_COUNT_LIMIT, integer=True)
        if score > max_score:
            raise IdentityError("점수가 만점보다 큽니다.", 400, "INVALID_PAYLOAD")
        if correct is not None and total is not None and correct > total:
            raise IdentityError("맞힌 수가 문항 수보다 큽니다.", 400, "INVALID_PAYLOAD")
        sid = actor["id"]
        run_id = data.get("run_id")
        now_iso = _sdk_utcnow().isoformat()
        content_check = None
        set_id, content_set = self._room_content_set(data)
        if set_id:
            # The server-verified pair count replaces what the browser claims.
            class_id = data.get("class_id")
            items = self._matching_items(content_set) if content_set else []
            valid = {f"{item['source_problem_id']}:{left}:{right}" for item, pairs in items for left, right in pairs}
            total = len(valid)
            progress = self.db.collection("gameSdkContentProgress").document(
                f"{game_id}__{class_id}__{run_id}__{sid}").get()
            row = (progress.to_dict() or {}) if progress.exists else {}
            # Only pairs of the items this run shows count (duplicates and stray keys cannot add up).
            correct = len(valid & set(row.get("found") or []))
            mistakes = int(row.get("mistakes") or 0)
            scoring = info.get("content_scoring")
            if scoring and total:
                # The game declared its formula (manifest contentScoring): the server computes the score from
                # what it saw, so neither a forged score nor trying every pair helps.
                client_score = score
                max_score = scoring["points_per_pair"] * total
                score = max(0, scoring["points_per_pair"] * correct - scoring["points_per_miss"] * mistakes)
                capped = score != client_score
            else:
                # No declared formula: score <= max_score * correct / total, compared without division so a
                # full score is never cut by rounding.
                capped = score * total > max_score * correct if total else score > 0
                if capped:
                    score = max_score * correct / total if total else 0
            content_check = {"correct": correct, "total": total, "mistakes": mistakes, "capped": capped,
                             "scoring": "manifest" if scoring and total else "cap"}
            if content_set is None:
                content_check["set_missing"] = True  # the set is gone: nothing can be verified, so the score is 0
        result_doc = {"score": score, "max_score": max_score, "correct": correct, "total": total,
                      "duration_ms": duration, "run_id": run_id, "game_version": info["version"], "at": now_iso,
                      **({"content_check": content_check} if content_check else {})}
        from google.cloud.firestore import transactional

        @transactional
        def _save(transaction):
            current = room_ref.get(transaction=transaction).to_dict() or {}
            if current.get("status") != "running":
                raise IdentityError("게임이 종료되었습니다.", 400, "ROOM_STOPPED")
            mine = (current.get("participants") or {}).get(sid)
            if not isinstance(mine, dict) or mine.get("run_id") != current.get("run_id"):
                raise IdentityError("게임 룸에 먼저 입장(join)해야 합니다.", 403, "ROOM_NOT_JOINED")
            if current.get("run_id") != run_id:
                raise IdentityError("게임이 다시 시작되었습니다. 화면을 새로 열어 주세요.", 409, "RUN_CHANGED")
            previous = mine.get("sdk_result")
            if isinstance(previous, dict) and previous.get("run_id") == run_id:
                raise IdentityError("이번 판의 결과는 이미 저장되었습니다.", 409, "ALREADY_SUBMITTED")
            transaction.update(room_ref, {f"participants.{sid}.sdk_result": result_doc, "updated_at": now_iso})

        _save(self.db.transaction())
        return {"success": True, "saved": True}

    def get_sdk_results(self, actor, game_id, class_id):
        """Teacher view of the progress and results students' devices reported for the current run."""
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")
        class_id = _safe_id(class_id, "학급 ID")
        game_id = _safe_id(game_id, "게임 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="read")
        snap = self.db.collection("gameRooms").document(f"{game_id}__{class_id}").get()
        if not snap.exists:
            raise IdentityError("게임 룸을 찾을 수 없습니다.", 404, "ROOM_NOT_FOUND")
        data = snap.to_dict() or {}
        run_id = data.get("run_id")
        rows = []
        for entry in (data.get("participants") or {}).values():
            if not isinstance(entry, dict) or entry.get("run_id") != run_id:
                continue
            progress = entry.get("sdk_progress") if isinstance(entry.get("sdk_progress"), dict) else {}
            result = entry.get("sdk_result") if isinstance(entry.get("sdk_result"), dict) else {}
            has_progress = progress.get("run_id") == run_id
            has_result = result.get("run_id") == run_id
            check = result.get("content_check") if has_result and isinstance(result.get("content_check"), dict) else {}
            rows.append({
                "mistakes": check.get("mistakes") if check else None,
                "name": str(entry.get("name") or "학생")[:80],
                "progress": progress.get("value") if has_progress else None,
                "stage": progress.get("stage") if has_progress else None,
                "score": result.get("score") if has_result else None,
                "max_score": result.get("max_score") if has_result else None,
                "correct": result.get("correct") if has_result else None,
                "total": result.get("total") if has_result else None,
                "status": "finished" if has_result else "playing",
            })
        rows.sort(key=lambda row: row["name"])
        checked = bool(data.get("content_set_id"))
        return {"success": True, "game_id": game_id, "class_id": class_id, "results": rows,
                # With a teacher content set the server checked every pair and computed the score.
                "score_source": "server_checked_content" if checked else "student_device_report",
                "content_set": ({"id": data["content_set_id"], "title": str(data.get("content_set_title") or "")[:100]}
                                if checked else None),
                "official_grade": False}

    def get_room_state(self, actor, game_id, class_id):
        class_id = _safe_id(class_id, "학급 ID")
        self._verify_class_access(actor, class_id, action="read")
        game_id = _safe_id(game_id, "게임 ID")

        room_ref = self.db.collection("gameRooms").document(f"{game_id}__{class_id}")
        snap = room_ref.get()
        if not snap.exists:
            raise IdentityError("게임 룸을 찾을 수 없습니다.", 404, "ROOM_NOT_FOUND")

        data = snap.to_dict()
        is_teacher = (actor.get("role") == "teacher")
        participants = data.get("participants", {})
        if not is_teacher:
            student_id = actor.get("id")
            if student_id not in participants:
                raise IdentityError("게임 룸에 먼저 참여(입장)해야 합니다.", 403, "ROOM_NOT_JOINED")

        res = {
            "success": True,
            "game_id": game_id,
            "class_id": class_id,
            "status": data.get("status"),
            "state": data.get("state", {}),
            "participants": participants,
            "updated_at": data.get("updated_at"),
        }
        if is_teacher:
            res["room_code"] = data.get("room_code")
        return res

    def leave_room(self, actor, game_id, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, action="read")
        game_id = _safe_id(game_id, "게임 ID")

        room_ref = self.db.collection("gameRooms").document(f"{game_id}__{class_id}")
        snap = room_ref.get()
        if snap.exists:
            data = snap.to_dict()
            participants = data.get("participants", {})
            student_id = actor["id"]
            if student_id in participants:
                if game_id in {"fraction_blitz", "word_match"}:
                    # Keep the participant (and its SDK record) across leave/rejoin; a leave only
                    # stamps left_at until a new code join.
                    now_iso = datetime.now(timezone.utc).isoformat()
                    room_ref.update({f"participants.{student_id}.left_at": now_iso, "updated_at": now_iso})
                    return {"success": True, "left": True}
                del participants[student_id]
                now_iso = datetime.now(timezone.utc).isoformat()
                from google.cloud.firestore import DELETE_FIELD
                room_ref.update({f"participants.{student_id}": DELETE_FIELD, "updated_at": now_iso})

        return {"success": True}

    # --------------------------------------------------------------------------
    # Module Catalog, Inspection, Installation & Rollback
    # --------------------------------------------------------------------------
    def get_catalog(self):
        catalog = []
        for item in APPROVED_CATALOG:
            catalog.append({
                "id": item["id"],
                "name": item["name"],
                "version": item["version"],
                "author": item["author"],
                "category": item["category"],
                "description": item["description"],
                "runtime_type": item["runtime_type"],
                "signature_status": item["signature_status"],
                "can_install": item["can_install"],
                "unavailable_reason": item.get("unavailable_reason"),
                "requires_operator_approval": item["requires_operator_approval"],
                "persists_data": item["persists_data"],
                "transports": item["transports"],
                "endpoints": item["endpoints"],
            })
        return catalog

    def inspect_package(self, payload_or_bytes):
        return _inspect_game_package(
            payload_or_bytes,
            approved_catalog=APPROVED_CATALOG,
            prohibited_extensions=PROHIBITED_EXTENSIONS,
            windows_device_names=WINDOWS_DEVICE_NAMES,
        )

    def _approved_catalog_by_hash(self):
        result = {}
        for item in APPROVED_CATALOG:
            try:
                digest = _package_content_hash_from_files(item.get("package_files") or {})
            except IdentityError:
                continue
            result.setdefault(digest, item)
        return result

    def _assess_package_source(self, source_bytes, *, catalog_id=None):
        """Apply the current server-side source policy to an inspected archive.

        Allowed sources are exactly: byte-for-byte stable content matching a
        server-managed approved catalog entry, or a package carrying a valid
        signature from the configured trusted key set. Client claims such as
        ``approved``, ``signature_status``, or a bare catalog ID are never used.
        """
        inspection = self.inspect_package(source_bytes)
        if not inspection.get("valid"):
            reason = inspection["reasons"][0] if inspection.get("reasons") else "패키지 검사 실패"
            raise IdentityError(reason, 400, "PACKAGE_INSPECTION_FAILED")
        raw_source = inspection.get("_source_bytes")
        content_hash = _package_content_hash(raw_source)
        signature = _inspect_package_signature(raw_source, trusted_keys=self.trusted_keys)
        if signature["status"] == "invalid":
            raise IdentityError(
                "패키지 서명이 유효하지 않습니다: " + str(signature.get("reason") or "검증 실패"),
                400, "PACKAGE_SIGNATURE_INVALID")
        if signature["status"] == "unavailable":
            raise IdentityError("서명 검증 도구를 사용할 수 없어 패키지를 신뢰할 수 없습니다.",
                                503, "SIGNATURE_VERIFICATION_UNAVAILABLE")
        approved = self._approved_catalog_by_hash().get(content_hash)
        catalog_installable = bool(
            approved is not None
            and approved.get("can_install") is True
            and approved.get("requires_operator_approval") is not True
        )
        if approved is not None and catalog_id is not None:
            if approved.get("id") != catalog_id or not catalog_installable:
                raise IdentityError("카탈로그 항목과 패키지 내용이 일치하지 않거나 설치 승인이 필요합니다.",
                                    403, "PACKAGE_SOURCE_NOT_APPROVED")
            source_type = "approved_catalog"
        elif catalog_installable:
            source_type = "approved_catalog"
        elif signature["status"] == "verified":
            approved = None
            source_type = "trusted_signature"
        else:
            raise IdentityError(
                "승인 카탈로그의 실제 내용과 일치하지 않고 신뢰된 서명도 없는 패키지입니다.",
                403, "PACKAGE_SOURCE_NOT_APPROVED")
        return {
            "inspection": inspection,
            "content_hash": content_hash,
            "source_type": source_type,
            "catalog_id": approved.get("id") if approved else None,
            "signature_status": signature["status"],
            "signature_key_id": signature.get("key_id") if signature["status"] == "verified" else None,
        }

    def _stage_package_bytes(self, module_id, version, package_hash, source_bytes, entry_file):
        """Stage an already inspected archive under an immutable local prefix."""
        if not self.bucket or not source_bytes:
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        version_prefix = f"game-modules/{module_id}/versions/{version}/{package_hash}/"
        staged_names = []
        try:
            for norm_path, file_bytes, content_type in _extract_package_files(source_bytes, entry_file):
                self.bucket.blob(version_prefix + norm_path).upload_from_string(
                    file_bytes, content_type=content_type
                )
                staged_names.append(norm_path)
            self.bucket.blob(version_prefix + "__package.zip").upload_from_string(
                source_bytes, content_type="application/zip"
            )
            for name in staged_names:
                if not self.bucket.blob(version_prefix + name).exists():
                    raise IdentityError("모듈 파일 스토리지 스테이징 검증에 실패했습니다.", 500, "STORAGE_STAGING_FAILED")
        except IdentityError:
            raise
        except Exception as exc:
            # Partially uploaded immutable blobs are unreachable until the Firestore pointer
            # switches; keep them for safe retry/cleanup instead of touching live content.
            raise IdentityError("모듈 파일 스테이징에 실패했습니다. 기존 버전은 유지됩니다.", 503, "STORAGE_STAGING_FAILED") from exc
        return version_prefix

    # --------------------------------------------------------------------------
    # Shared product artifacts (one immutable copy per approved version)
    # --------------------------------------------------------------------------
    def _write_game_artifact(self, product_id, version, content_hash, source_bytes, entry_file):
        """Write the approved version's files once; returns ``(prefix, file_count)``.

        Objects are created with ``if_generation_match=0``. A retry finds the same
        bytes already there and passes; different bytes under the same path fail.
        """
        if not self.bucket:
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        if not isinstance(content_hash, str) or not _CONTENT_HASH_RE.fullmatch(content_hash):
            raise IdentityError("제출물의 내용 식별자를 확인할 수 없습니다.", 409, "SUBMISSION_PACKAGE_TAMPERED")
        prefix = f"game-artifacts/{product_id}/{version}/{content_hash}/"
        files = _extract_package_files(source_bytes, entry_file)
        for path, data, content_type in files:
            blob = self.bucket.blob(prefix + path)
            try:
                blob.upload_from_string(data, content_type=content_type, if_generation_match=0)
                continue
            except Exception:
                pass
            try:
                same = blob.exists() and hmac.compare_digest(
                    hashlib.sha256(blob.download_as_bytes()).hexdigest(),
                    hashlib.sha256(data).hexdigest())
            except Exception:
                same = False
            if not same:
                raise IdentityError("공유 게임 파일을 저장하지 못했습니다. 잠시 후 다시 시도해 주세요.", 503,
                                    "ARTIFACT_WRITE_FAILED")
        return prefix, len(files)

    def _enforce_artifact_quota(self, owner_id, new_bytes):
        """Shared artifacts count once, against the product owner."""
        limit = self._configured_nonnegative_limit(GAME_STORAGE_QUOTA_ENV, DEFAULT_GAME_STORAGE_QUOTA_BYTES)
        used = self._game_storage_used(owner_id)
        if used + new_bytes > limit:
            raise IdentityError(
                f"게임 저장 한도를 넘습니다 (현재 {used}바이트 / 한도 {limit}바이트). 승인 전에 제출자의 저장 공간을 정리해야 합니다.",
                413, "GAME_STORAGE_QUOTA_EXCEEDED")

    @staticmethod
    def _manifest_runtime_fields(manifest):
        manifest = manifest if isinstance(manifest, dict) else {}
        return {"endpoints": _share_endpoints(manifest),
                "transports": _share_transports(manifest),
                "permissions": _share_permissions(manifest),
                "sdk_major": _sdk_major_value(manifest.get("sdk")),
                "sdk_permissions": _sdk_permission_list(manifest.get("permissions")),
                "sdk_content_scoring": _sdk_content_scoring(
                    manifest.get("contentScoring"), _sdk_permission_list(manifest.get("permissions")))}

    @staticmethod
    def _new_product_doc(owner_id, source_module_id, product_id, title, category, now_iso):
        return {
            "id": product_id, "owner_id": owner_id, "source_module_id": source_module_id,
            "title": title, "category": category,
            "latest_version": None, "latest_version_id": None,
            "status": "active", "created_at": now_iso, "updated_at": now_iso,
        }

    @staticmethod
    def _new_version_doc(product_id, submission_id, sub_doc, runtime_fields, now_iso):
        version = sub_doc["version"]
        return {
            "id": _version_doc_id(product_id, version),
            "product_id": product_id,
            "version": version,
            "owner_id": sub_doc.get("owner_id"),
            "submission_id": submission_id,
            "package_hash": sub_doc.get("package_hash"),
            "content_hash": sub_doc.get("content_hash"),
            "entry_file": sub_doc.get("entry_file"),
            "manifest": sub_doc.get("manifest"),
            **runtime_fields,
            "package_bytes": sub_doc.get("package_bytes"),
            "file_count": sub_doc.get("file_count"),
            "unpacked_bytes": sub_doc.get("unpacked_bytes"),
            "scan_report": sub_doc.get("scan_report") or {},
            "status": "in_review",
            "artifact_prefix": None,
            "artifact_files": 0,
            "approval": None,
            "revoked_at": None,
            "revoke_reason": None,
            "created_at": now_iso,
            "updated_at": now_iso,
        }

    # --------------------------------------------------------------------------
    # Teacher-to-teacher sharing of verified static modules
    # --------------------------------------------------------------------------
    @staticmethod
    def _share_public(actor, share_id, share):
        return {
            "id": share_id,
            "title": share.get("title", ""),
            "description": share.get("description", ""),
            "category": share.get("category", ""),
            "version": share.get("version", ""),
            "published_at": share.get("published_at"),
            "is_owner": share.get("owner_id") == actor["id"],
            "package_hash": share.get("package_hash"),
            "package_bytes": share.get("package_bytes"),
            "unpacked_bytes": share.get("unpacked_bytes"),
            "file_count": share.get("file_count"),
            "entry_file": share.get("entry_file"),
            "signature_status": share.get("signature_status", "not_present"),
            "local_compat": share.get("local_compat"),
            "approval_certificate": share.get("approval_certificate"),
            "source_type": share.get("source_type"),
            "catalog_id": share.get("catalog_id"),
        }

    @staticmethod
    def _submission_share_binding_matches(submission_id, submission, share, *, allow_private_source=False):
        """Return whether a shared snapshot still matches its current approval."""
        if (not submission or not share or share.get("status") != "published"
                or share.get("source_type") != "approved_submission"
                or share.get("source_submission_id") != submission_id
                or submission.get("status") != "approved"):
            return False
        # Legacy published shares have no visibility field. Preserve those
        # share records, while an explicitly private new submission stays
        # inaccessible unless the owner is performing the explicit publish
        # action that changes its visibility in the transaction below.
        if not allow_private_source:
            if submission.get("visibility") not in (None, "public"):
                return False
            if submission.get("rights_confirmed") is False:
                return False
        approval = submission.get("approval")
        if not isinstance(approval, dict):
            return False
        pairs = (
            (submission.get("package_hash"), share.get("package_hash")),
            (submission.get("package_hash"), share.get("submission_package_hash")),
            (submission.get("content_hash"), share.get("content_hash")),
            (submission.get("content_hash"), share.get("submission_content_hash")),
            (submission.get("source_module_id"), share.get("source_module_id")),
            (submission.get("version"), share.get("version")),
            (submission.get("entry_file"), share.get("entry_file")),
            (submission.get("package_hash"), approval.get("package_hash")),
            (submission.get("content_hash"), approval.get("content_hash")),
            (submission.get("source_module_id"), approval.get("source_module_id")),
            (submission.get("version"), approval.get("version")),
            (submission.get("entry_file"), approval.get("entry_file")),
            (submission.get("archive_generation"), approval.get("archive_generation")),
            (submission.get("reviewer_uid"), approval.get("reviewer_uid")),
            (submission.get("reviewed_at"), approval.get("approved_at")),
        )
        return (approval.get("submission_id") == submission_id
                and all(left is not None and left == right for left, right in pairs))

    def _share_submission_is_current(self, share):
        """Fail closed if an approval-backed share has been revoked or changed."""
        submission_id = share.get("source_submission_id")
        if share.get("source_type") != "approved_submission":
            return not submission_id
        if not isinstance(submission_id, str) or not submission_id:
            return False
        try:
            submission_id = _safe_id(submission_id, "제출 ID")
        except IdentityError:
            return False
        snap = self.db.collection("gameSubmissions").document(submission_id).get()
        submission = snap.to_dict() if snap.exists else None
        return self._submission_share_binding_matches(submission_id, submission, share)

    def list_game_shares(self, actor):
        """Published shared-game metadata; teacher role is checked server-side."""
        self._teacher_uid(actor)
        query = (
            self.db.collection("gameShares")
            .where("status", "==", "published")
            .order_by("published_at", direction="DESCENDING")
            .limit(100)
        )
        rows = []
        for snap in query.stream():
            share = snap.to_dict() or {}
            if self._share_submission_is_current(share):
                rows.append(self._share_public(actor, snap.id, share))
        return rows

    def list_my_game_shares(self, actor):
        """The publisher's own listings, including withdrawn snapshots."""
        self._teacher_uid(actor)
        rows = []
        for snap in (self.db.collection("gameShares")
                     .where("owner_id", "==", actor["id"]).limit(100).stream()):
            share = snap.to_dict() or {}
            item = self._share_public(actor, snap.id, share)
            effective_status = share.get("status")
            source_current = self._share_submission_is_current(share)
            if effective_status == "published" and not source_current:
                effective_status = "withdrawn"
            item.update({
                "status": effective_status,
                "withdrawn_at": share.get("withdrawn_at"),
                "withdrawn_reason": (share.get("withdrawn_reason")
                                     or ("submission_approval_revoked"
                                         if not source_current else None)),
                "updated_at": share.get("updated_at"),
            })
            rows.append(item)
        rows.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return rows

    def get_game_share(self, actor, share_id):
        self._teacher_uid(actor)
        share_id = _safe_id(share_id, "공유 게임 ID")
        snap = self.db.collection("gameShares").document(share_id).get()
        share = snap.to_dict() if snap.exists else None
        if (not share or share.get("status") != "published"
                or not self._share_submission_is_current(share)):
            raise IdentityError("공유 중인 게임을 찾을 수 없습니다.", 404, "SHARED_GAME_NOT_FOUND")
        require_marketplace_access(self.db, actor.get("id"), "game", share_id, share)
        item = self._share_public(actor, share_id, share)
        item["package"] = {
            "manifest": share.get("manifest", {}),
            "files": share.get("files", []),
            "files_truncated": bool(share.get("files_truncated")),
            "entry_preview": share.get("entry_preview", ""),
            "entry_preview_truncated": bool(share.get("entry_preview_truncated")),
            "verification": share.get("verification", {}),
            "terms_version": share.get("terms_version"),
        }
        return item

    def report_game_share(self, actor, share_id, payload):
        reporter_id = actor.get("id") if isinstance(actor, dict) else None
        self._teacher_uid(actor)
        share_id = _safe_id(share_id, "공유 게임 ID")
        if not isinstance(payload, dict):
            raise IdentityError("신고 내용을 확인해 주세요.", 400, "INVALID_REQUEST")
        reason = payload.get("reason")
        if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 500:
            raise IdentityError("신고 사유는 1~500자로 입력해 주세요.", 400, "INVALID_REPORT_REASON")
        share_ref = self.db.collection("gameShares").document(share_id)
        report_id = hashlib.sha256(f"{reporter_id}:{share_id}".encode("utf-8")).hexdigest()
        ref = self.db.collection(GAME_SHARE_REPORTS).document(report_id)
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        now = datetime.now(timezone.utc)
        from google.cloud.firestore import transactional

        @transactional
        def submit(transaction):
            share_snap = share_ref.get(transaction=transaction)
            share = share_snap.to_dict() if share_snap.exists else None
            if (not share or share.get("status") != "published"
                    or not self._share_submission_is_current(share)):
                raise IdentityError("신고할 수 있는 게시 중인 게임을 찾을 수 없습니다.", 404,
                                    "SHARED_GAME_NOT_FOUND")
            if share.get("owner_id") == reporter_id:
                raise IdentityError("본인이 게시한 게임은 신고할 수 없습니다. 게시 철회 기능을 이용해 주세요.",
                                    400, "CANNOT_REPORT_OWN_GAME")
            current = ref.get(transaction=transaction)
            existing = current.to_dict() if current.exists else None
            if existing:
                if existing.get("reporter_id") != reporter_id or existing.get("share_id") != share_id:
                    raise IdentityError("기존 신고 기록의 소유권을 확인할 수 없습니다.", 409,
                                        "GAME_REPORT_OWNER_MISMATCH")
                return {"id": report_id, "status": existing.get("status"), "already_reported": True}
            transaction.create(ref, {
                "id": report_id, "owner_id": reporter_id, "reporter_id": reporter_id,
                "reported_owner_id": share.get("owner_id"), "share_id": share_id,
                "share_title": share.get("title", ""), "reason": reason.strip(),
                "status": "open", "created_at": now, "updated_at": now,
                "reviewed_at": None, "reviewer_uid": None, "review_note": None,
            })
            transaction.create(audit_ref, {
                "actor_id": reporter_id, "action": "game_share_report", "target_type": "game_share",
                "target_id": share_id, "details": {"report_id": report_id}, "created_at": now,
            })
            return {"id": report_id, "status": "open", "already_reported": False}

        return submit(self.db.transaction())

    def list_game_share_reports(self, actor):
        self._reviewer_uid(actor)
        rows = []
        for snap in self.db.collection(GAME_SHARE_REPORTS).limit(200).stream():
            row = snap.to_dict() or {}
            row["id"] = snap.id
            rows.append(row)
        rows.sort(key=lambda row: str(row.get("created_at") or ""), reverse=True)
        return {"reports": rows, "reviewer": True}

    def review_game_share_report(self, actor, report_id, payload):
        reviewer_uid = self._reviewer_uid(actor)
        report_id = _safe_id(report_id, "신고 ID")
        if not isinstance(payload, dict) or payload.get("decision") not in {"dismissed", "withdrawn"}:
            raise IdentityError("검토 결과를 선택해 주세요.", 400, "INVALID_REPORT_DECISION")
        note = payload.get("note", "")
        if not isinstance(note, str) or len(note.strip()) > 500:
            raise IdentityError("검토 메모는 500자 이내로 입력해 주세요.", 400, "INVALID_REPORT_NOTE")
        ref = self.db.collection(GAME_SHARE_REPORTS).document(report_id)
        now = datetime.now(timezone.utc)
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        from google.cloud.firestore import transactional

        @transactional
        def decide(transaction):
            snap = ref.get(transaction=transaction)
            report = snap.to_dict() if snap.exists else None
            if not report:
                raise IdentityError("신고 기록을 찾을 수 없습니다.", 404, "GAME_REPORT_NOT_FOUND")
            if report.get("status") != "open":
                raise IdentityError("이미 검토가 끝난 신고입니다.", 409, "GAME_REPORT_ALREADY_REVIEWED")
            share_ref = self.db.collection("gameShares").document(report["share_id"])
            if payload["decision"] == "withdrawn":
                share_snap = share_ref.get(transaction=transaction)
                share = share_snap.to_dict() if share_snap.exists else None
                if not share or share.get("owner_id") != report.get("reported_owner_id"):
                    raise IdentityError("신고 대상 공유 기록을 확인할 수 없습니다.", 409, "GAME_REPORT_TARGET_CHANGED")
                if share.get("status") == "published":
                    transaction.update(share_ref, {
                        "status": "withdrawn", "withdrawn_at": now,
                        "withdrawn_reason": "moderated_report", "updated_at": now,
                    })
            transaction.update(ref, {
                "status": payload["decision"], "reviewer_uid": reviewer_uid,
                "reviewed_at": now, "review_note": note.strip(), "updated_at": now,
            })
            transaction.set(audit_ref, {
                "actor_id": actor["id"], "action": "game_share_report_review",
                "target_type": "game_share_report", "target_id": report_id,
                "details": {"decision": payload["decision"], "share_id": report["share_id"]},
                "created_at": now,
            })
            return {"id": report_id, "status": payload["decision"], "share_id": report["share_id"]}

        result = decide(self.db.transaction())
        if payload["decision"] == "withdrawn":
            drop_quietly(getattr(self, "cover_drop", None), "game", result.get("share_id"))  # MKCOVER
        return result

    @staticmethod
    def _share_file_index(source_bytes, entry_file):
        files = []
        seen = set()
        preview = ""
        preview_truncated = False
        with zipfile.ZipFile(io.BytesIO(source_bytes)) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                path = info.filename.replace("\\", "/").lstrip("/")
                parts = path.split("/")
                mode = info.external_attr >> 16
                if (not path or any(part in {"", ".", ".."} or ":" in part for part in parts)
                        or path in seen or path == "__package.zip"
                        or stat.S_ISLNK(mode) or info.flag_bits & 1
                        or any(ord(ch) < 32 for ch in path)):
                    raise IdentityError("공유 패키지에 유효하지 않은 파일 경로가 있습니다.", 409,
                                        "SHARED_GAME_PACKAGE_INVALID")
                seen.add(path)
                if path == "manifest.json" and info.file_size > SHARED_GAME_MAX_MANIFEST_BYTES:
                    raise IdentityError("공유 패키지의 매니페스트가 너무 큽니다.", 409,
                                        "SHARED_GAME_MANIFEST_TOO_LARGE")
                files.append({"path": path, "bytes": info.file_size})
                if path == entry_file and info.file_size <= 32 * 1024:
                    try:
                        text = archive.read(info).decode("utf-8")
                    except (UnicodeError, zipfile.BadZipFile):
                        text = ""
                    preview = text[:SHARED_GAME_PREVIEW_BYTES]
                    preview_truncated = len(text) > SHARED_GAME_PREVIEW_BYTES
        if "manifest.json" not in seen or entry_file not in seen:
            raise IdentityError("공유 패키지의 매니페스트 또는 시작 파일이 없습니다.", 409,
                                "SHARED_GAME_PACKAGE_INVALID")
        files.sort(key=lambda item: item["path"])
        return files, len(files) > SHARED_GAME_MAX_PREVIEW_FILES, preview, preview_truncated

    def publish_game_share(self, actor, payload):
        """Copy one owned, currently installed static module into a shared snapshot."""
        self._teacher_uid(actor)
        if payload.get("rights_confirmed") is not True or payload.get("privacy_reviewed") is not True:
            raise IdentityError("공유 권리와 개인정보·학생자료 없음 확인이 모두 필요합니다.",
                                400, "SHARE_REVIEW_REQUIRED")
        submission_id = payload.get("submission_id")
        if submission_id:
            snap, sub_doc = self._load_submission(submission_id)
            if sub_doc.get("owner_id") != actor["id"]:
                raise IdentityError("본인의 게임 제출물만 공유할 수 있습니다.", 403, "SUBMISSION_OWNER_REQUIRED")
            if sub_doc.get("status") != "approved":
                raise IdentityError("승인된 제출물만 마켓플레이스에 공개할 수 있습니다.", 409, "SUBMISSION_NOT_APPROVED")
            raw = self._read_submission_archive(snap.id, sub_doc)
            assessment = self._approved_submission_assessment(snap.id, sub_doc, raw)
            # Revoked while the package was being checked: write nothing.
            _, latest_doc = self._load_submission(snap.id)
            if (latest_doc.get("status") != "approved"
                    or latest_doc.get("approval") != sub_doc.get("approval")):
                raise IdentityError("승인이 철회되었거나 변경된 제출물은 공개할 수 없습니다.", 409,
                                    "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")
            share_record = self._publish_approved_game_share(
                actor["id"], snap.id, sub_doc, raw, assessment, payload=payload)
            now_iso = datetime.now(timezone.utc).isoformat()
            snap.reference.update({
                "visibility": "public",
                "rights_confirmed": True,
                "rights_confirmed_at": now_iso,
                "marketplace_shared": True,
                "marketplace_published_at": share_record["published_at"],
                "marketplace_share_id": share_record["id"],
                "withdrawn_at": None,
                "updated_at": now_iso,
            })
            return {"id": share_record["id"], "status": "published", "title": share_record["title"],
                    "version": share_record["version"], "source_type": share_record["source_type"]}
        module_id = _safe_id(payload.get("module_id"), "모듈 ID")
        if module_id in BUILTIN_GAMES:
            raise IdentityError("기본 내장 게임은 공유할 수 없습니다.", 400, "BUILTIN_CANNOT_BE_SHARED")
        module = self._owned_module(actor, module_id)
        if module.get("status") != "installed":
            raise IdentityError("현재 설치된 게임만 공유할 수 있습니다.", 409, "MODULE_NOT_INSTALLED")
        if module.get("runtime_type") != "static":
            raise IdentityError("정적 게임 모듈만 공유할 수 있습니다.", 400, "UNSUPPORTED_RUNTIME_TYPE")
        if _is_pointer(module):
            # A pointer install has no files of its own: publish from the approved
            # submission it came from, which must be this teacher's own.
            origin_id = module.get("submission_id")
            origin = None
            if isinstance(origin_id, str) and origin_id:
                origin_snap = self.db.collection("gameSubmissions").document(origin_id).get()
                origin = origin_snap.to_dict() if origin_snap.exists else None
            if not origin or origin.get("owner_id") != actor["id"]:
                raise IdentityError("이 설치본은 본인의 승인된 제출물에서 온 것이 아니라 직접 공유할 수 없습니다.",
                                    409, "SHARED_GAME_SOURCE_UNAVAILABLE")
            return self.publish_game_share(actor, {**payload, "submission_id": origin_id})
        shared_from = module.get("shared_from") if isinstance(module.get("shared_from"), dict) else {}
        source_module_id = module.get("source_module_id") or module_id
        if shared_from.get("share_id"):
            # A shared copy keeps its original manifest id; re-sharing must not
            # pretend the recipient-scoped local document id is that manifest id.
            source_module_id = shared_from.get("source_module_id") or source_module_id
        source_module_id = _safe_id(source_module_id, "원본 모듈 ID")
        if len(source_module_id) > 200:
            raise IdentityError("모듈 ID가 공유 가능한 길이를 초과했습니다.", 400,
                                "SHARED_GAME_INVALID")
        version = str(module.get("version") or "").strip()
        package_hash = str(module.get("package_hash") or "").strip()
        if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}", version)
                or not re.fullmatch(r"[0-9a-f]{64}", package_hash)):
            raise IdentityError("설치된 모듈의 버전·해시 정보를 확인할 수 없습니다.", 409,
                                "SHARED_GAME_SOURCE_INVALID")
        if not self.bucket:
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")

        source_prefix = _module_storage_prefix(module_id, module)
        source_blob = self.bucket.blob(source_prefix + "__package.zip")
        if not source_blob.exists():
            raise IdentityError(
                "현재 설치본의 검증된 ZIP 원본이 없어 공유할 수 없습니다. 같은 검증 패키지를 다시 설치한 뒤 게시해 주세요.",
                409, "SHARED_GAME_SOURCE_UNAVAILABLE")
        try:
            source_blob.reload()
            source_size = int(source_blob.size)
            source_generation = int(source_blob.generation)
            if source_size < 1 or source_generation < 1:
                raise ValueError("missing source metadata")
            if source_size > SHARED_GAME_MAX_PACKAGE_BYTES:
                raise IdentityError("공유할 ZIP 원본이 최대 허용치(50MB)를 초과했습니다.", 413,
                                    "SHARED_GAME_PACKAGE_TOO_LARGE")
            source_bytes = source_blob.download_as_bytes(if_generation_match=source_generation,
                                                         raw_download=True)
        except IdentityError:
            raise
        except Exception as exc:
            raise IdentityError("설치본 ZIP 원본을 읽지 못했습니다.", 503,
                                "SHARED_GAME_SOURCE_UNAVAILABLE") from exc
        if (len(source_bytes) != source_size
                or not hmac.compare_digest(hashlib.sha256(source_bytes).hexdigest(), package_hash)):
            raise IdentityError("설치본 ZIP 원본이 기록된 해시와 다릅니다. 다시 설치한 뒤 시도해 주세요.",
                                409, "SHARED_GAME_SOURCE_TAMPERED")

        raw_tags = payload.get("tags") if isinstance(payload, dict) else None
        if raw_tags is None:
            raw_tags = []
        if (not isinstance(raw_tags, list) or len(raw_tags) > 10
                or any(not isinstance(tag, str) or not tag.strip() or len(tag.strip()) > 30 for tag in raw_tags)):
            raise IdentityError("태그는 30자 이하 문자열 10개까지 입력할 수 있습니다.", 400, "INVALID_REQUEST")
        tag_fields = [_share_text(tag, 30, "") for tag in raw_tags]
        subject_field = _share_text(payload.get("subject") if isinstance(payload, dict) else None, 100, "")
        grade_field = _share_text(payload.get("grade_band") if isinstance(payload, dict) else None, 40, "")
        source_submission = None
        source_submission_id = None
        if module.get("source_type") == "approved_submission":
            submission_id = _safe_id(module.get("submission_id"), "제출 ID")
            _, source_submission = self._load_submission(submission_id)
            source_submission_id = submission_id
            assessment = self._approved_submission_assessment(
                submission_id, source_submission, source_bytes)
            if (module.get("package_hash") != source_submission.get("package_hash")
                    or module.get("content_hash") != source_submission.get("content_hash")
                    or module.get("source_module_id") != source_submission.get("source_module_id")):
                raise IdentityError("설치본과 승인된 제출물의 해시가 다릅니다.", 409,
                                    "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")
        else:
            assessment = self._assess_package_source(source_bytes)
            # No reviewer-approved submission backs this copy, so scan it here.
            self._scan_game_bytes(actor, source_bytes, stage="upload",
                                  target_type="game_module", target_id=module_id)
        inspection = assessment["inspection"]
        manifest = inspection.get("manifest") or {}
        runtime = _manifest_runtime(manifest)
        entry_file = _share_path(runtime["entry_file"], "index.html")
        if (manifest.get("id") != source_module_id or str(manifest.get("version") or "") != version
                or runtime["type"] != "static" or entry_file != (
                    str(module.get("entry_file") or "index.html").replace("\\", "/").lstrip("/"))):
            raise IdentityError("설치본 ZIP의 매니페스트가 현재 모듈 정보와 다릅니다.", 409,
                                "SHARED_GAME_SOURCE_MISMATCH")
        files, files_truncated, entry_preview, preview_truncated = self._share_file_index(
            source_bytes, entry_file)
        name = _share_text(manifest.get("name"), 120, module.get("name") or module_id)
        category = _share_text(manifest.get("category"), 60, module.get("category") or "학습 게임")
        description = _share_text(manifest.get("description"), 1000,
                                  module.get("description") or "")
        description_override = _share_text(
            payload.get("description") if isinstance(payload, dict) else None, 1000, "") or description
        storage_meta = manifest.get("storage") if isinstance(manifest.get("storage"), dict) else {}
        permissions = manifest.get("permissions") if isinstance(manifest.get("permissions"), dict) else {}
        allowed_roles = [role for role in ("teacher", "student")
                         if role in (permissions.get("allowed_roles") or [])]
        manifest_summary = {
            "schema_version": _share_text(manifest.get("schema_version"), 16, "1.0"),
            "name": name,
            "version": version,
            "category": category,
            "description": description,
            "runtime_type": "static",
            "entry_file": entry_file,
            "persists_data": bool(storage_meta.get("persists_data")),
            "allowed_roles": allowed_roles,
        }
        verification = {
            "zip_inspection": "passed",
            "manifest_identity": "matched",
            "entry_file": "present",
            "sha256": "pinned",
            "content_hash": assessment["content_hash"],
            "source": assessment["source_type"],
            "catalog_id": assessment["catalog_id"],
            "signature": assessment["signature_status"],
            "signature_key_id": assessment["signature_key_id"],
        }
        share_id = _shared_game_id(actor["id"], source_module_id, package_hash)
        archive_ref = f"game-shares/{share_id}/{package_hash}/"
        archive_path = archive_ref + "package.zip"
        archive_blob = self.bucket.blob(archive_path)
        archive_created_generation = None
        if archive_blob.exists():
            try:
                archive_blob.reload()
                saved_size = int(archive_blob.size)
                saved_generation = int(archive_blob.generation)
                if saved_size < 1 or saved_generation < 1 or saved_size > SHARED_GAME_MAX_PACKAGE_BYTES:
                    raise ValueError("invalid saved snapshot metadata")
                saved = archive_blob.download_as_bytes(if_generation_match=saved_generation,
                                                       raw_download=True)
            except Exception as exc:
                raise IdentityError("공유 스냅샷을 확인하지 못했습니다.", 503,
                                    "SHARED_GAME_SNAPSHOT_UNAVAILABLE") from exc
            if (len(saved) != saved_size or len(saved) != len(source_bytes)
                    or not hmac.compare_digest(hashlib.sha256(saved).hexdigest(), package_hash)):
                raise IdentityError("이미 저장된 공유 스냅샷이 원본과 다릅니다.", 409,
                                    "SHARED_GAME_SNAPSHOT_TAMPERED")
        else:
            try:
                archive_blob.upload_from_string(source_bytes, content_type="application/zip",
                                                if_generation_match=0)
                archive_created_generation = archive_blob.generation
            except Exception:
                # A concurrent publish may have created the exact immutable
                # object; accept only the identical bytes.
                if not archive_blob.exists():
                    raise IdentityError("공유 스냅샷 저장에 실패했습니다.", 503,
                                        "SHARED_GAME_SNAPSHOT_UNAVAILABLE")
                archive_blob.reload()
                saved_size = int(archive_blob.size)
                saved_generation = int(archive_blob.generation)
                if saved_size < 1 or saved_generation < 1 or saved_size > SHARED_GAME_MAX_PACKAGE_BYTES:
                    raise IdentityError("공유 스냅샷 저장 결과를 확인할 수 없습니다.", 409,
                                        "SHARED_GAME_SNAPSHOT_TAMPERED")
                saved = archive_blob.download_as_bytes(if_generation_match=saved_generation,
                                                       raw_download=True)
                if (len(saved) != saved_size or len(saved) != len(source_bytes)
                        or not hmac.compare_digest(hashlib.sha256(saved).hexdigest(), package_hash)):
                    raise IdentityError("공유 스냅샷 저장 결과가 원본과 다릅니다.", 409,
                                        "SHARED_GAME_SNAPSHOT_TAMPERED")

        now_iso = datetime.now(timezone.utc).isoformat()
        ref = self.db.collection("gameShares").document(share_id)
        record = {
            "id": share_id,
            "owner_id": actor["id"],
            "source_module_id": source_module_id,
            "status": "published",
            "title": name,
            "description": description_override,
            "category": category,
            "version": version,
            "runtime_type": "static",
            "entry_file": entry_file,
            "package_hash": package_hash,
            "package_bytes": len(source_bytes),
            "unpacked_bytes": int(inspection.get("unpacked_size") or 0),
            "file_count": int(inspection.get("file_count") or 0),
            "files": files[:SHARED_GAME_MAX_PREVIEW_FILES],
            "files_truncated": files_truncated,
            "entry_preview": entry_preview,
            "entry_preview_truncated": preview_truncated,
            "manifest": manifest_summary,
            "verification": verification,
            "local_compat": local_compat.check(source_bytes),
            "content_hash": assessment["content_hash"],
            "source_type": assessment["source_type"],
            "catalog_id": assessment["catalog_id"],
            "source_submission_id": source_submission_id,
            "submission_package_hash": (source_submission.get("package_hash")
                                        if source_submission else None),
            "submission_content_hash": (source_submission.get("content_hash")
                                        if source_submission else None),
            "signature_status": assessment["signature_status"],
            "signature_key_id": assessment["signature_key_id"],
            "storage_layout": "share-archive-v1",
            "storage_prefix": archive_ref,
            "archive_object": archive_path,
            "rights_confirmed": True,
            "privacy_reviewed": True,
            "rights_confirmed_at": now_iso,
            "privacy_reviewed_at": now_iso,
            "terms_version": SHARED_GAME_TERMS_VERSION,
            "created_at": now_iso,
            "published_at": now_iso,
            "updated_at": now_iso,
            "withdrawn_at": None,
            "subject": subject_field,
            "grade_band": grade_field,
            "tags": tag_fields,
            "search_blob": search_blob_from_fields(
                name, description_override, subject_field, grade_field, "", tag_fields, category),
        }
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)

        from google.cloud.firestore import transactional

        @transactional
        def _commit_publish(transaction):
            current_submission = None
            if source_submission_id:
                current_submission_snap = self.db.collection("gameSubmissions").document(
                    source_submission_id).get(transaction=transaction)
                current_submission = (current_submission_snap.to_dict()
                                      if current_submission_snap.exists else None)
                if not self._submission_share_binding_matches(
                        source_submission_id, current_submission, record,
                        allow_private_source=True):
                    raise IdentityError("승인이 철회되었거나 변경된 제출물은 공유할 수 없습니다.",
                                        409, "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")

            current_snap = ref.get(transaction=transaction)
            existing = current_snap.to_dict() if current_snap.exists else None
            if existing and existing.get("owner_id") != actor["id"]:
                raise IdentityError("공유 게임 소유자를 확인할 수 없습니다.", 409,
                                    "SHARED_GAME_OWNER_MISMATCH")
            if existing and existing.get("package_hash") != package_hash:
                raise IdentityError("게시된 스냅샷은 수정할 수 없습니다.", 409,
                                    "SHARED_GAME_IMMUTABLE")
            if existing and existing.get("status") == "published":
                if source_submission_id:
                    transaction.update(current_submission_snap.reference, {
                        "visibility": "public", "rights_confirmed": True,
                        "marketplace_shared": True, "marketplace_published_at": now_iso,
                        "marketplace_share_id": share_id, "withdrawn_at": None,
                        "updated_at": now_iso,
                    })
                return {"id": share_id, "status": "published",
                        "title": existing.get("title", name),
                        "version": existing.get("version", version),
                        "source_type": existing.get("source_type"),
                        "already_published": True}
            if existing and existing.get("status") != "withdrawn":
                raise IdentityError("기존 공유 게임 상태를 확인할 수 없습니다.", 409,
                                    "SHARED_GAME_STATE_INVALID")
            if source_submission_id:
                transaction.update(current_submission_snap.reference, {
                    "visibility": "public", "rights_confirmed": True,
                    "marketplace_shared": True, "marketplace_published_at": now_iso,
                    "marketplace_share_id": share_id, "withdrawn_at": None,
                    "updated_at": now_iso,
                })
            if existing:
                transaction.update(ref, {
                    "status": "published",
                    "rights_confirmed": True,
                    "privacy_reviewed": True,
                    "rights_confirmed_at": now_iso,
                    "privacy_reviewed_at": now_iso,
                    "terms_version": SHARED_GAME_TERMS_VERSION,
                    "published_at": now_iso,
                    "updated_at": now_iso,
                    "withdrawn_at": None,
                    "withdrawn_reason": None,
                    "subject": subject_field,
                    "grade_band": grade_field,
                    "tags": tag_fields,
                    "description": description_override,
                    "search_blob": search_blob_from_fields(
                        name, description_override, subject_field, grade_field,
                        "", tag_fields, category),
                })
            else:
                transaction.create(ref, record)
            transaction.set(audit_ref, {
                "actor_id": actor["id"],
                "action": "game_share_publish",
                "target_type": "game_share",
                "target_id": share_id,
                "details": {"module_id": source_module_id,
                            "version": version, "hash": package_hash},
                "created_at": now_iso,
            })
            return {"id": share_id, "status": "published", "title": name,
                    "version": version, "source_type": assessment["source_type"]}

        try:
            return _commit_publish(self.db.transaction())
        except IdentityError as exc:
            if (exc.code == "SHARED_GAME_SOURCE_APPROVAL_REQUIRED"
                    and archive_created_generation is not None):
                try:
                    archive_blob.delete(if_generation_match=int(archive_created_generation))
                except Exception:
                    pass
            raise

    def withdraw_game_share(self, actor, payload):
        self._teacher_uid(actor)
        raw_id = payload.get("id") or payload.get("submission_id") or payload.get("share_id")
        share_id = _safe_id(raw_id, "공유 게임 ID")
        ref = self.db.collection("gameShares").document(share_id)
        snap = ref.get()
        share = snap.to_dict() if snap.exists else None
        if not share:
            for candidate in self.db.collection("gameShares").where("source_submission_id", "==", share_id).limit(1).stream():
                share = candidate.to_dict() or {}
                ref = candidate.reference
                share_id = candidate.id
                break
        if not share or share.get("owner_id") != actor["id"]:
            raise IdentityError("본인이 게시한 공유 게임만 철회할 수 있습니다.", 404,
                                "SHARED_GAME_NOT_FOUND")
        if share.get("status") == "withdrawn":
            return {"id": share_id, "status": "withdrawn", "already_withdrawn": True}
        now_iso = datetime.now(timezone.utc).isoformat()
        ref.update({"status": "withdrawn", "withdrawn_at": now_iso, "updated_at": now_iso})
        sub_id = share.get("source_submission_id")
        if sub_id:
            try:
                self.db.collection("gameSubmissions").document(sub_id).update({
                    "marketplace_shared": False, "withdrawn_at": now_iso, "updated_at": now_iso
                })
            except Exception:
                pass
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor["id"],
            "action": "game_share_withdraw",
            "target_type": "game_share",
            "target_id": share_id,
            "details": {"source_submission_id": sub_id},
            "created_at": now_iso,
        })
        drop_quietly(getattr(self, "cover_drop", None), "game", share_id)  # MKCOVER
        return {"id": share_id, "status": "withdrawn"}

    def install_game_share(self, actor, share_id, payload=None):
        """Copy one published snapshot into the receiving teacher's own module list."""
        self._teacher_uid(actor)
        if not isinstance(payload, dict) or payload.get("reviewed") is not True:
            raise IdentityError("상세 내용과 검증 결과를 확인한 뒤 설치할 수 있습니다.", 400,
                                "SHARED_GAME_REVIEW_REQUIRED")
        share_id = _safe_id(share_id, "공유 게임 ID")
        share_ref = self.db.collection("gameShares").document(share_id)
        share_snap = share_ref.get()
        share = share_snap.to_dict() if share_snap.exists else None
        if not share:
            raise IdentityError("공유 게임을 찾을 수 없습니다.", 404, "SHARED_GAME_NOT_FOUND")
        if share.get("status") != "published":
            raise IdentityError("철회된 공유 게임은 새로 설치할 수 없습니다.", 409,
                                "SHARED_GAME_WITHDRAWN")
        require_marketplace_access(self.db, actor.get("id"), "game", share_id, share)
        package_hash = str(share.get("package_hash") or "")
        version = str(share.get("version") or "")
        source_module_id = _safe_id(share.get("source_module_id"), "원본 모듈 ID")
        if (len(source_module_id) > 200
                or not re.fullmatch(r"[0-9a-f]{64}", package_hash)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}", version)):
            raise IdentityError("공유 게임의 버전·해시 정보를 확인할 수 없습니다.", 409,
                                "SHARED_GAME_INVALID")
        if share.get("source_submission_id"):
            pointer_result = self._install_share_as_pointer(
                actor, share_id, share, share_ref, source_module_id)
            if pointer_result is not None:
                return pointer_result
        if not self.bucket:
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        archive_path = _shared_game_storage_prefix(share_id, package_hash) + "package.zip"
        if share.get("archive_object") not in (None, archive_path):
            raise IdentityError("공유 게임 스냅샷 경로가 기록과 다릅니다.", 409,
                                "SHARED_GAME_SNAPSHOT_UNAVAILABLE")
        blob = self.bucket.blob(archive_path)
        if not blob.exists():
            raise IdentityError("공유 게임 스냅샷을 찾을 수 없습니다.", 409,
                                "SHARED_GAME_SNAPSHOT_UNAVAILABLE")
        try:
            blob.reload()
            source_size = int(blob.size)
            source_generation = int(blob.generation)
            if source_size < 1 or source_generation < 1:
                raise ValueError("missing snapshot metadata")
            if source_size > SHARED_GAME_MAX_PACKAGE_BYTES:
                raise IdentityError("공유 게임 스냅샷이 최대 허용치(50MB)를 초과했습니다.", 413,
                                    "SHARED_GAME_PACKAGE_TOO_LARGE")
            source_bytes = blob.download_as_bytes(if_generation_match=source_generation,
                                                  raw_download=True)
        except IdentityError:
            raise
        except Exception as exc:
            raise IdentityError("공유 게임 스냅샷을 읽지 못했습니다.", 503,
                                "SHARED_GAME_SNAPSHOT_UNAVAILABLE") from exc
        if (len(source_bytes) != source_size
                or not hmac.compare_digest(hashlib.sha256(source_bytes).hexdigest(), package_hash)):
            raise IdentityError("공유 게임 스냅샷이 게시 당시 해시와 다릅니다.", 409,
                                "SHARED_GAME_PACKAGE_TAMPERED")
        source_submission = None
        if share.get("source_submission_id"):
            submission_id = _safe_id(share.get("source_submission_id"), "제출 ID")
            _, source_submission = self._load_submission(submission_id)
            if (share.get("package_hash") != source_submission.get("package_hash")
                    or share.get("content_hash") != source_submission.get("content_hash")):
                raise IdentityError("공유 스냅샷과 승인된 제출물의 해시가 다릅니다.", 409,
                                    "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")
            assessment = self._approved_submission_assessment(
                submission_id, source_submission, source_bytes)
            if assessment["content_hash"] != share.get("content_hash"):
                raise IdentityError("공유 스냅샷의 내용 해시가 승인 기록과 다릅니다.", 409,
                                    "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")
        else:
            assessment = self._assess_package_source(source_bytes)
        inspection = assessment["inspection"]
        manifest = inspection.get("manifest") or {}
        runtime = _manifest_runtime(manifest)
        entry_file = _share_path(runtime["entry_file"], "index.html")
        if (manifest.get("id") != source_module_id or str(manifest.get("version") or "") != version
                or runtime["type"] != "static"
                or entry_file != share.get("entry_file")
                or share.get("package_bytes") not in (None, len(source_bytes))
                or share.get("file_count") not in (None, inspection.get("file_count"))
                or share.get("unpacked_bytes") not in (None, inspection.get("unpacked_size"))
                or share.get("content_hash") not in (None, assessment["content_hash"])
                or (share.get("signature_status") == "verified"
                    and assessment["signature_status"] != "verified")):
            raise IdentityError("공유 게임 패키지가 게시 정보와 다릅니다.", 409,
                                "SHARED_GAME_PACKAGE_MISMATCH")

        publisher_id = _safe_id(share.get("owner_id"), "게시자 ID")
        local_id = _shared_install_id(actor["id"], publisher_id, source_module_id)
        if local_id in BUILTIN_GAMES:
            raise IdentityError("공유 설치 ID가 내장 게임과 충돌합니다.", 409, "SHARED_GAME_ID_CONFLICT")
        self._enforce_game_storage_quota(actor, local_id, version, package_hash, len(source_bytes))
        version_prefix = self._stage_package_bytes(local_id, version, package_hash,
                                                   source_bytes, entry_file)
        now_iso = datetime.now(timezone.utc).isoformat()
        doc_data = {
            "id": local_id,
            "install_id": local_id,
            "source_module_id": source_module_id,
            "owner_id": actor["id"],
            "name": share.get("title") or manifest.get("name") or source_module_id,
            "version": version,
            "author": "",
            "category": share.get("category") or "학습 게임",
            "description": share.get("description") or "",
            "runtime_type": "static",
            "entry_file": entry_file,
            "endpoints": _share_endpoints(manifest),
            "transports": _share_transports(manifest),
            "permissions": _share_permissions(manifest),
            "is_builtin": False,
            "status": "installed",
            "package_hash": package_hash,
            "package_bytes": len(source_bytes),
            "content_hash": assessment["content_hash"],
            "source_type": assessment["source_type"],
            "catalog_id": assessment["catalog_id"],
            "submission_id": source_submission.get("id") if source_submission else None,
            "submission_package_hash": (source_submission.get("package_hash")
                                        if source_submission else None),
            "submission_content_hash": (source_submission.get("content_hash")
                                        if source_submission else None),
            "storage_layout": "versioned",
            "storage_prefix": version_prefix,
            "installed_at": now_iso,
            "shared_from": {
                "share_id": share_id,
                "source_module_id": source_module_id,
                "source_version": version,
                "package_hash": package_hash,
                "installed_at": now_iso,
            },
        }
        local_ref = self.db.collection("gameModules").document(local_id)
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)

        from google.cloud.firestore import transactional

        @transactional
        def _install_shared(transaction):
            current_share_snap = share_ref.get(transaction=transaction)
            current_local_snap = local_ref.get(transaction=transaction)
            current_share = current_share_snap.to_dict() if current_share_snap.exists else None
            if (not current_share or current_share.get("status") != "published"
                    or current_share.get("package_hash") != package_hash):
                raise IdentityError("철회되었거나 변경된 공유 게임은 설치할 수 없습니다.", 409,
                                    "SHARED_GAME_WITHDRAWN")
            if source_submission is not None:
                submission_id = share.get("source_submission_id")
                if (not isinstance(submission_id, str)
                        or submission_id != source_submission.get("id")):
                    raise IdentityError("공유 게임의 제출물 연결이 변경되었습니다.", 409,
                                        "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")
                current_submission_snap = self.db.collection("gameSubmissions").document(
                    submission_id).get(transaction=transaction)
                current_submission = (current_submission_snap.to_dict()
                                      if current_submission_snap.exists else None)
                if not self._submission_share_binding_matches(
                        submission_id, current_submission, current_share):
                    raise IdentityError("승인이 철회되었거나 변경된 제출물의 공유 사본은 설치할 수 없습니다.",
                                        409, "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")
            current_doc = current_local_snap.to_dict() if current_local_snap.exists else None
            if current_doc:
                if current_doc.get("owner_id") != actor["id"]:
                    raise IdentityError("다른 계정의 설치본은 덮어쓸 수 없습니다.", 403,
                                        "MODULE_OWNER_REQUIRED")
                if (current_doc.get("version") == version
                        and current_doc.get("package_hash") != package_hash):
                    raise IdentityError("같은 모듈 버전에 다른 파일을 덮어쓸 수 없습니다.", 409,
                                        "MODULE_VERSION_CONFLICT")
                if (current_doc.get("status") == "installed"
                        and current_doc.get("package_hash") == package_hash):
                    return {"already_installed": True}
            self._require_module_stopped(transaction, local_id)
            quota_ref, quota_data = self._storage_commit_guard(
                transaction, actor, local_id, version, package_hash, len(source_bytes))
            old_version = current_doc.get("version") if current_doc else None
            if current_doc and old_version and old_version != version:
                old_backup_ref = self.db.collection("gameModuleBackups").document(
                    f"{local_id}__{old_version}")
                old_backup_snap = old_backup_ref.get(transaction=transaction)
                if old_backup_snap.exists and (
                        old_backup_snap.to_dict() or {}).get("package_hash") != current_doc.get("package_hash"):
                    raise IdentityError("기존 설치 버전 기록과 충돌합니다.", 409,
                                        "MODULE_VERSION_CONFLICT")
                if not old_backup_snap.exists:
                    transaction.set(old_backup_ref, {**current_doc, "backed_up_at": now_iso})
            doc_data["previous_version"] = old_version
            transaction.set(quota_ref, quota_data)
            transaction.set(local_ref, doc_data)
            transaction.set(audit_ref, {
                "actor_id": actor["id"],
                "action": "game_share_install",
                "target_type": "game_module",
                "target_id": local_id,
                "details": {"share_id": share_id, "version": version, "hash": package_hash,
                            "reviewed": True},
                "created_at": now_iso,
            })
            return {"already_installed": False}

        outcome = self._module_commit(actor, _install_shared) or {}
        return {
            "success": True,
            "module_id": local_id,
            "install_id": local_id,
            "source_module_id": source_module_id,
            "share_id": share_id,
            "version": version,
            "source_type": assessment["source_type"],
            "submission_id": source_submission.get("id") if source_submission else None,
            "status": "installed",
            "already_installed": bool(outcome.get("already_installed")),
        }

    def _installed_archive_content_hash(self, install_id, module_doc):
        """Read an existing immutable archive to compare legacy rows stably."""
        if not self.bucket:
            return None
        try:
            blob = self.bucket.blob(_module_storage_prefix(install_id, module_doc) + "__package.zip")
            if not blob.exists():
                return None
            return _package_content_hash(blob.download_as_bytes())
        except Exception:
            return None

    # --------------------------------------------------------------------------
    # Teacher-authored package submission and independent review
    # --------------------------------------------------------------------------
    def _record_game_scan(self, actor_id, target_type, target_id, report):
        """Audit one scan outcome (verdict and per-tool status only, never findings)."""
        if report.get("verdict") == "skipped":
            return
        try:
            self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
                "actor_id": actor_id, "action": "game_scan",
                "target_type": target_type, "target_id": target_id,
                "details": {"stage": report.get("stage"), "verdict": report.get("verdict"),
                            "package_sha256": report.get("package_sha256"),
                            "tools": {name: tool.get("status")
                                      for name, tool in (report.get("tools") or {}).items()}},
                "created_at": datetime.now(timezone.utc).isoformat(),
            })
        except Exception:
            pass  # the scan decision stands even if the audit write fails

    def _scan_game_bytes(self, actor, source_bytes, *, stage, target_type, target_id=None,
                         blocked_status=400, audit_clean=True):
        """Scan raw package bytes and refuse blocked or unscannable packages.

        ``unavailable`` is a refusal, never a pass. Returns the stored report.
        """
        report = game_scanning.scan_package(source_bytes, stage=stage, settings=self.settings)
        verdict = report.get("verdict")
        if verdict != "skipped" and (verdict != "clean" or audit_clean):
            self._record_game_scan(actor["id"], target_type,
                                   target_id or str(report.get("package_sha256") or ""), report)
        if verdict == "blocked":
            tool, rule = game_scanning.blocking_reason(report)
            raise IdentityError(
                f"악성코드 검사에서 차단되었습니다 ({tool}: {rule or '검사 결과'}).",
                blocked_status, "GAME_SCAN_BLOCKED")
        if verdict not in {"clean", "skipped"}:
            raise IdentityError("악성코드 검사를 사용할 수 없어 처리할 수 없습니다. 잠시 후 다시 시도해 주세요.",
                                503, "GAME_SCAN_UNAVAILABLE")
        return report

    def _inspect_submission_bytes(self, source):
        """Inspect a teacher submission without treating it as approved yet."""
        inspection = self.inspect_package(source)
        if not inspection.get("valid"):
            reason = inspection["reasons"][0] if inspection.get("reasons") else "패키지 검사 실패"
            raise IdentityError(reason, 400, "PACKAGE_INSPECTION_FAILED")
        raw_source = inspection.get("_source_bytes")
        manifest = inspection.get("manifest") or {}
        source_module_id = _safe_id(manifest.get("id"), "모듈 ID")
        if len(source_module_id) > 200:
            raise IdentityError("모듈 ID가 제출 가능한 길이를 초과했습니다.", 400, "INVALID_MODULE_ID")
        if source_module_id in BUILTIN_GAMES:
            raise IdentityError("내장 게임 ID는 제출할 수 없습니다.", 400, "BUILTIN_CANNOT_BE_REPLACED")
        runtime = _manifest_runtime(manifest)
        if runtime["type"] != "static":
            raise IdentityError("정적 웹 모듈만 제출할 수 있습니다.", 400, "UNSUPPORTED_RUNTIME_TYPE")
        version = str(manifest.get("version") or "1.0.0").strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}", version):
            raise IdentityError("모듈 버전 형식이 올바르지 않습니다.", 400, "INVALID_MODULE_VERSION")
        entry_file = _share_path(runtime["entry_file"], "index.html")
        if entry_file != runtime["entry_file"]:
            raise IdentityError("모듈 시작 파일 경로가 올바르지 않습니다.", 400, "INVALID_ENTRY_FILE")
        _require_no_inline_script(raw_source)
        signature = _inspect_package_signature(raw_source, trusted_keys=self.trusted_keys)
        if signature["status"] == "invalid":
            raise IdentityError("패키지 서명이 유효하지 않습니다: "
                                + str(signature.get("reason") or "검증 실패"),
                                400, "PACKAGE_SIGNATURE_INVALID")
        if signature["status"] == "unavailable":
            raise IdentityError("서명 검증 도구를 사용할 수 없어 제출할 수 없습니다.",
                                503, "SIGNATURE_VERIFICATION_UNAVAILABLE")
        content_hash = _package_content_hash(raw_source)
        files, files_truncated, entry_preview, preview_truncated = self._share_file_index(
            raw_source, entry_file)
        storage_meta = manifest.get("storage") if isinstance(manifest.get("storage"), dict) else {}
        permissions = manifest.get("permissions") if isinstance(manifest.get("permissions"), dict) else {}
        name = _share_text(manifest.get("name"), 120, source_module_id)
        category = _share_text(manifest.get("category"), 60, "학습 게임")
        description = _share_text(manifest.get("description"), 1000, "")
        manifest_summary = {
            "schema_version": _share_text(manifest.get("schema_version"), 16, "1.0"),
            "name": name,
            "version": version,
            "category": category,
            "description": description,
            "runtime_type": "static",
            "entry_file": entry_file,
            "persists_data": bool(storage_meta.get("persists_data")),
            "allowed_roles": [role for role in ("teacher", "student")
                              if role in (permissions.get("allowed_roles") or [])],
        }
        verification = {
            "zip_inspection": "passed",
            "manifest_identity": "matched",
            "entry_file": "present",
            "sha256": "pinned",
            "content_hash": content_hash,
            "source": "teacher_submission",
            "signature": signature["status"],
            "signature_key_id": signature.get("key_id") if signature["status"] == "verified" else None,
        }
        return {
            "inspection": inspection,
            "source_bytes": raw_source,
            "package_hash": inspection["sha256"],
            "content_hash": content_hash,
            "source_module_id": source_module_id,
            "version": version,
            "entry_file": entry_file,
            "title": name,
            "category": category,
            "description": description,
            "manifest_summary": manifest_summary,
            "files": files[:SHARED_GAME_MAX_PREVIEW_FILES],
            "files_truncated": files_truncated,
            "entry_preview": entry_preview,
            "entry_preview_truncated": preview_truncated,
            "file_count": int(inspection.get("file_count") or 0),
            "package_bytes": len(raw_source),
            "unpacked_bytes": int(inspection.get("unpacked_size") or 0),
            "signature_status": signature["status"],
            "signature_key_id": signature.get("key_id") if signature["status"] == "verified" else None,
            "verification": verification,
            "local_compat": local_compat.check(raw_source),
        }

    @staticmethod
    def _submission_package_view(data):
        return {
            "title": data["title"],
            "version": data["version"],
            "category": data["category"],
            "description": data["description"],
            "package_hash": data["package_hash"],
            "content_hash": data["content_hash"],
            "package_bytes": data["package_bytes"],
            "unpacked_bytes": data["unpacked_bytes"],
            "file_count": data["file_count"],
            "entry_file": data["entry_file"],
            "signature_status": data["signature_status"],
            "signature_key_id": data["signature_key_id"],
            "source_type": "teacher_submission",
            "verification": data["verification"],
            "local_compat": data["local_compat"],
            "manifest": data["manifest_summary"],
            "files": data["files"],
            "files_truncated": data["files_truncated"],
            "entry_preview": data["entry_preview"],
            "entry_preview_truncated": data["entry_preview_truncated"],
            "terms_version": SUBMISSION_TERMS_VERSION,
        }

    def inspect_submission(self, actor, payload):
        self._teacher_uid(actor)
        return self._submission_package_view(self._inspect_submission_bytes(payload))

    def _load_submission(self, submission_id):
        submission_id = _safe_id(submission_id, "제출 ID")
        snap = self.db.collection("gameSubmissions").document(submission_id).get()
        if not snap.exists:
            raise IdentityError("게임 제출물을 찾을 수 없습니다.", 404, "SUBMISSION_NOT_FOUND")
        return snap, snap.to_dict() or {}

    @staticmethod
    def _submission_view(actor, submission_id, doc, *, reviewer_view=False, detail=False):
        is_owner = doc.get("owner_id") == actor["id"]
        status = doc.get("status")
        visibility = doc.get("visibility") or ("public" if doc.get("marketplace_shared") else "private")
        item = {
            "id": submission_id,
            "visibility": visibility,
            "rights_confirmed": bool(doc.get("rights_confirmed")),
            "marketplace_shared": bool(doc.get("marketplace_shared")),
            "marketplace_published_at": doc.get("marketplace_published_at"),
            "marketplace_share_id": doc.get("marketplace_share_id"),
            "withdrawn_at": None if bool(doc.get("marketplace_shared")) else doc.get("withdrawn_at"),
            "runtime_type": "static",
            "title": doc.get("title") or doc.get("source_module_id") or submission_id,
            "version": doc.get("version", ""),
            "category": doc.get("category", ""),
            "description": doc.get("description", ""),
            "status": status,
            "created_at": doc.get("created_at"),
            "updated_at": doc.get("updated_at"),
            "reviewed_at": doc.get("reviewed_at"),
            "rejection_reason": doc.get("rejection_reason"),
            "revoked_at": doc.get("revoked_at"),
            "revoke_reason": doc.get("revoke_reason"),
            "package_hash": doc.get("package_hash"),
            "content_hash": doc.get("content_hash"),
            "package_bytes": doc.get("package_bytes"),
            "unpacked_bytes": doc.get("unpacked_bytes"),
            "file_count": doc.get("file_count"),
            "entry_file": doc.get("entry_file"),
            "signature_status": doc.get("signature_status"),
            "local_compat": doc.get("local_compat"),
            "source_type": "teacher_submission",
            "is_owner": is_owner,
            "reviewer_view": bool(reviewer_view),
            "installable": bool(is_owner and status == "approved" and doc.get("approval")),
            "can_review": bool(reviewer_view and status == "pending_review" and not is_owner),
            "scan_status": game_scanning.scan_status(doc.get("scan_report")),
        }
        if detail:
            item["package"] = {
                "scan_report": doc.get("scan_report") or {},
                "manifest": doc.get("manifest", {}),
                "files": doc.get("files", []),
                "files_truncated": bool(doc.get("files_truncated")),
                "entry_preview": doc.get("entry_preview", ""),
                "entry_preview_truncated": bool(doc.get("entry_preview_truncated")),
                "verification": doc.get("verification", {}),
                "terms_version": doc.get("terms_version"),
            }
        return item

    def submit_game_package(self, actor, payload):
        self._teacher_uid(actor)
        if not isinstance(payload, dict) or payload.get("privacy_confirmed") is not True:
            raise IdentityError("학생 이름·답안·성적·학급 자료가 포함되지 않았음을 확인해야 제출할 수 있습니다.",
                                400, "SUBMISSION_PRIVACY_REQUIRED")
        visibility = payload.get("visibility")
        if visibility is not None:
            visibility = str(visibility).strip().lower()
            if visibility not in {"public", "private"}:
                raise IdentityError("올바른 공개 범위를 선택해 주세요 (public 또는 private).", 400, "INVALID_REQUEST")
        else:
            visibility = "private"
        rights_confirmed = payload.get("rights_confirmed") is True
        if visibility == "public" and not rights_confirmed:
            raise IdentityError("마켓플레이스 공개 제출에는 자료 공유 권리 확인이 필요합니다.",
                                400, "SUBMISSION_RIGHTS_REQUIRED")
        migration_key = payload.get("_migration_key")
        if migration_key is not None:
            if not isinstance(migration_key, str) or not re.fullmatch(r"[0-9a-f]{64}", migration_key):
                raise IdentityError("이관 중복 방지 키를 확인해 주세요.", 400, "INVALID_REQUEST")
            for existing in self.db.collection("gameSubmissions").where("_migration_key", "==", migration_key).limit(1).stream():
                doc = existing.to_dict() or {}
                if doc.get("owner_id") != actor["id"]:
                    raise IdentityError("다른 계정의 이관 게임 제출과 충돌했습니다.", 409, "MIGRATION_CONFLICT")
                return self._submission_view(actor, existing.id, doc, detail=True)
        data = self._inspect_submission_bytes(payload)
        # A version of a product is immutable: refuse a different package under the
        # same version string before spending a scan on it.
        product_id = _product_id(actor["id"], data["source_module_id"])
        version_id = _version_doc_id(product_id, data["version"])
        version_ref = self.db.collection(GAME_VERSIONS).document(version_id)
        product_ref = self.db.collection(GAME_PRODUCTS).document(product_id)
        existing_version_snap = version_ref.get()
        existing_version = existing_version_snap.to_dict() if existing_version_snap.exists else None
        if existing_version and existing_version.get("status") != "rejected":
            if existing_version.get("package_hash") == data["package_hash"]:
                prior = self.db.collection("gameSubmissions").document(
                    str(existing_version.get("submission_id"))).get()
                if prior.exists:
                    return self._submission_view(actor, prior.id, prior.to_dict() or {}, detail=True)
            raise IdentityError("이미 있는 버전입니다. manifest의 version을 올려 주세요.", 409,
                                "GAME_VERSION_EXISTS")
        # Scan before anything is written to Storage.
        # A clean result is audited once below, when the submission id exists.
        scan_report = self._scan_game_bytes(actor, data["source_bytes"], stage="upload",
                                            target_type="game_package", audit_clean=False)
        if not self.bucket:
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        submission_id = "sub-" + uuid.uuid4().hex
        prefix = f"game-submissions/{submission_id}/{data['package_hash']}/"
        archive_path = prefix + "package.zip"
        blob = self.bucket.blob(archive_path)
        try:
            blob.upload_from_string(data["source_bytes"], content_type="application/zip",
                                    if_generation_match=0)
            blob.reload()
            generation = int(blob.generation)
            if generation < 1:
                raise ValueError("missing generation")
            saved = blob.download_as_bytes(if_generation_match=generation, raw_download=True)
        except Exception as exc:
            raise IdentityError("제출 ZIP 저장에 실패했습니다.", 503, "SUBMISSION_STORAGE_FAILED") from exc
        if (len(saved) != len(data["source_bytes"])
                or not hmac.compare_digest(hashlib.sha256(saved).hexdigest(), data["package_hash"])):
            try:
                blob.delete(if_generation_match=generation)
            except Exception:
                pass
            raise IdentityError("제출 ZIP 저장 검증에 실패했습니다.", 503, "SUBMISSION_STORAGE_FAILED")
        now_iso = datetime.now(timezone.utc).isoformat()
        doc = {
            "id": submission_id,
            "owner_id": actor["id"],
            "status": "pending_review",
            "visibility": visibility,
            "rights_confirmed": rights_confirmed,
            "rights_confirmed_at": now_iso if rights_confirmed else None,
            "marketplace_shared": False,
            "marketplace_published_at": None,
            "marketplace_share_id": None,
            "withdrawn_at": None,
            "source_module_id": data["source_module_id"],
            "title": data["title"],
            "version": data["version"],
            "category": data["category"],
            "description": _share_text(payload.get("description"), 1000, data["description"]),
            "subject": _share_text(payload.get("subject"), 100, ""),
            "grade_band": _share_text(payload.get("grade_band"), 40, ""),
            "tags": [_share_text(tag, 30, "") for tag in (payload.get("tags") or []) if isinstance(tag, str)][:10],
            "entry_file": data["entry_file"],
            "manifest": data["manifest_summary"],
            "files": data["files"],
            "files_truncated": data["files_truncated"],
            "entry_preview": data["entry_preview"],
            "entry_preview_truncated": data["entry_preview_truncated"],
            "package_hash": data["package_hash"],
            "content_hash": data["content_hash"],
            "package_bytes": data["package_bytes"],
            "unpacked_bytes": data["unpacked_bytes"],
            "file_count": data["file_count"],
            "signature_status": data["signature_status"],
            "signature_key_id": data["signature_key_id"],
            "verification": data["verification"],
            "local_compat": data["local_compat"],
            "scan_report": {"upload": scan_report},
            "storage_layout": "submission-archive-v1",
            "storage_prefix": prefix,
            "archive_object": archive_path,
            "archive_generation": str(generation),
            "privacy_confirmed": True,
            "privacy_confirmed_at": now_iso,
            "terms_version": SUBMISSION_TERMS_VERSION,
            "approval": None,
            "reviewer_uid": None,
            "reviewed_at": None,
            "rejection_reason": None,
            "revoked_at": None,
            "revoke_reason": None,
            "product_id": product_id,
            "version_id": version_id,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        if migration_key is not None:
            doc["_migration_key"] = migration_key
        version_doc = self._new_version_doc(
            product_id, submission_id, doc,
            self._manifest_runtime_fields((data["inspection"] or {}).get("manifest")), now_iso)
        # The submission, its version and the product are written together.
        try:
            product_snap = product_ref.get()
            batch = self.db.batch()
            batch.create(self.db.collection("gameSubmissions").document(submission_id), doc)
            if existing_version:
                batch.set(version_ref, version_doc)  # a rejected version may be submitted again
            else:
                batch.create(version_ref, version_doc)
            if product_snap.exists:
                batch.update(product_ref, {"title": data["title"], "category": data["category"],
                                           "updated_at": now_iso})
            else:
                batch.create(product_ref, self._new_product_doc(
                    actor["id"], data["source_module_id"], product_id,
                    data["title"], data["category"], now_iso))
            batch.commit()
        except Exception as exc:
            try:
                blob.delete(if_generation_match=generation)
            except Exception:
                pass
            raced = version_ref.get()
            if raced.exists and not existing_version:
                raise IdentityError("이미 있는 버전입니다. manifest의 version을 올려 주세요.", 409,
                                    "GAME_VERSION_EXISTS") from exc
            raise IdentityError("제출 기록을 저장하지 못했습니다.", 503, "SUBMISSION_STORAGE_FAILED") from exc
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor["id"],
            "action": "game_submission_create",
            "target_type": "game_submission",
            "target_id": submission_id,
            "details": {"source_module_id": data["source_module_id"],
                        "version": data["version"], "package_hash": data["package_hash"],
                        "content_hash": data["content_hash"]},
            "created_at": now_iso,
        })
        self._record_game_scan(actor["id"], "game_submission", submission_id, scan_report)
        return self._submission_view(actor, submission_id, doc, detail=True)

    def list_my_submissions(self, actor):
        self._teacher_uid(actor)
        rows = []
        for snap in (self.db.collection("gameSubmissions")
                     .where("owner_id", "==", actor["id"]).limit(100).stream()):
            doc = snap.to_dict() or {}
            rows.append(self._submission_view(actor, snap.id, doc))
        rows.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return {"submissions": rows, "reviewer": self._is_reviewer(actor)}

    def list_pending_submissions(self, actor):
        self._reviewer_uid(actor)
        rows = []
        for snap in (self.db.collection("gameSubmissions")
                     .where("status", "==", "pending_review")
                     .order_by("created_at", direction="DESCENDING").limit(100).stream()):
            rows.append(self._submission_view(actor, snap.id, snap.to_dict() or {},
                                              reviewer_view=True))
        return {"submissions": rows, "reviewer": True}

    REVIEW_LIST_STATUSES = ("pending_review", "approved", "rejected")

    def list_submissions_for_review(self, actor, status="pending_review"):
        """Reviewer list by status; approved rows let the admin site revoke an approval."""
        self._reviewer_uid(actor)
        if status not in self.REVIEW_LIST_STATUSES:
            raise IdentityError("검토 목록 상태를 확인해 주세요.", 400, "INVALID_REQUEST")
        rows = []
        for snap in (self.db.collection("gameSubmissions")
                     .where("status", "==", status)
                     .order_by("created_at", direction="DESCENDING").limit(100).stream()):
            rows.append(self._submission_view(actor, snap.id, snap.to_dict() or {},
                                              reviewer_view=True))
        return {"submissions": rows, "reviewer": True, "status": status}

    def get_submission(self, actor, submission_id):
        if not isinstance(actor, AdminReviewer):
            self._teacher_uid(actor)
        snap, doc = self._load_submission(submission_id)
        owner = doc.get("owner_id") == actor["id"]
        reviewer = self._is_reviewer(actor)
        if not owner and not reviewer:
            raise IdentityError("게임 제출물을 찾을 수 없습니다.", 404, "SUBMISSION_NOT_FOUND")
        return self._submission_view(actor, snap.id, doc, reviewer_view=reviewer, detail=True)

    def _read_submission_archive(self, submission_id, doc):
        if not self.bucket:
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        package_hash = str(doc.get("package_hash") or "")
        prefix = f"game-submissions/{submission_id}/{package_hash}/"
        archive_path = prefix + "package.zip"
        if (doc.get("storage_layout") != "submission-archive-v1"
                or doc.get("storage_prefix") != prefix
                or doc.get("archive_object") != archive_path
                or not str(doc.get("archive_generation") or "").isdigit()
                or not re.fullmatch(r"[0-9a-f]{64}", package_hash)):
            raise IdentityError("제출 패키지 경로가 올바르지 않습니다.", 409,
                                "SUBMISSION_PACKAGE_TAMPERED")
        blob = self.bucket.blob(archive_path)
        if not blob.exists():
            raise IdentityError("제출 ZIP을 찾을 수 없습니다.", 409, "SUBMISSION_PACKAGE_TAMPERED")
        try:
            blob.reload()
            generation = int(blob.generation)
            recorded_generation = doc.get("archive_generation")
            if recorded_generation is not None and str(generation) != str(recorded_generation):
                raise IdentityError("제출 ZIP의 저장 세대가 제출 당시와 다릅니다.", 409,
                                    "SUBMISSION_PACKAGE_TAMPERED")
            raw = blob.download_as_bytes(if_generation_match=generation, raw_download=True)
        except IdentityError:
            raise
        except Exception as exc:
            raise IdentityError("제출 ZIP을 읽지 못했습니다.", 503,
                                "SUBMISSION_STORAGE_UNAVAILABLE") from exc
        if (len(raw) != self._kind_int(doc.get("package_bytes"))
                or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), package_hash)):
            raise IdentityError("제출 ZIP이 제출 당시 해시와 다릅니다.", 409,
                                "SUBMISSION_PACKAGE_TAMPERED")
        return raw

    def _approved_submission_assessment(self, submission_id, doc, source_bytes):
        approval = doc.get("approval")
        status = doc.get("status")
        if status != "approved" or not isinstance(approval, dict):
            raise IdentityError("승인되지 않았거나 철회된 게임 제출물입니다.", 409,
                                "SUBMISSION_APPROVAL_REQUIRED")
        package_hash = str(doc.get("package_hash") or "")
        content_hash = str(doc.get("content_hash") or "")
        if (approval.get("submission_id") != submission_id
                or approval.get("package_hash") != package_hash
                or approval.get("content_hash") != content_hash
                or approval.get("source_module_id") != doc.get("source_module_id")
                or approval.get("version") != doc.get("version")
                or approval.get("entry_file") != doc.get("entry_file")
                or approval.get("archive_generation") != doc.get("archive_generation")
                or not approval.get("reviewer_uid") or not approval.get("approved_at")):
            raise IdentityError("제출 승인 기록과 패키지 정보가 일치하지 않습니다.", 409,
                                "SUBMISSION_APPROVAL_INVALID")
        data = self._inspect_submission_bytes(source_bytes)
        if (data["source_bytes"] != source_bytes
                or data["package_hash"] != package_hash
                or data["content_hash"] != content_hash
                or data["source_module_id"] != doc.get("source_module_id")
                or data["version"] != doc.get("version")
                or data["entry_file"] != doc.get("entry_file")):
            raise IdentityError("승인된 제출 패키지와 실제 파일이 다릅니다.", 409,
                                "SUBMISSION_PACKAGE_TAMPERED")
        return {
            "inspection": data["inspection"],
            "content_hash": data["content_hash"],
            "source_type": "approved_submission",
            "catalog_id": None,
            "signature_status": data["signature_status"],
            "signature_key_id": data["signature_key_id"],
        }

    @staticmethod
    def _kind_int(value):
        return value if type(value) is int else 0

    @staticmethod
    def _market_cert_key():
        """승인 증명서 key, or None when the operator has not configured one (plan P6)."""
        try:
            return market_certificate.signing_key()
        except RuntimeError as exc:
            raise IdentityError("마켓 승인 증명서 서명 키 설정이 올바르지 않습니다.", 503,
                                "MARKET_CERT_KEY_MISCONFIGURED") from exc

    def _publish_approved_game_share(self, owner_id, submission_id, sub_doc, source_bytes,
                                    assessment, *, payload=None):
        if not self.bucket and not hasattr(self, "blobs"):
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        package_hash = sub_doc["package_hash"]
        source_module_id = sub_doc["source_module_id"]
        version = sub_doc["version"]
        entry_file = sub_doc.get("entry_file") or "index.html"
        files, files_truncated, entry_preview, preview_truncated = self._share_file_index(
            source_bytes, entry_file)
        payload = payload or {}
        description = _share_text(
            payload.get("description") or sub_doc.get("description"), 1000, "")
        subject = _share_text(
            payload.get("subject") or sub_doc.get("subject"), 100, "")
        grade_band = _share_text(
            payload.get("grade_band") or sub_doc.get("grade_band"), 40, "")
        raw_tags = payload.get("tags") if "tags" in payload else sub_doc.get("tags")
        tag_fields = [_share_text(tag, 30, "") for tag in (raw_tags or []) if isinstance(tag, str)][:10]
        title = sub_doc.get("title") or source_module_id
        category = sub_doc.get("category") or "학습 게임"

        manifest_summary = sub_doc.get("manifest") or {
            "schema_version": "1.0",
            "name": title,
            "version": version,
            "category": category,
            "description": description,
            "runtime_type": "static",
            "entry_file": entry_file,
            "persists_data": False,
            "allowed_roles": ["teacher", "student"],
        }
        verification = {
            "zip_inspection": "passed",
            "manifest_identity": "matched",
            "entry_file": "present",
            "sha256": "pinned",
            "content_hash": assessment["content_hash"],
            "source": assessment["source_type"],
            "catalog_id": assessment.get("catalog_id"),
            "signature": assessment.get("signature_status"),
            "signature_key_id": assessment.get("signature_key_id"),
        }
        share_id = _shared_game_id(owner_id, source_module_id, package_hash)
        archive_ref = f"game-shares/{share_id}/{package_hash}/"
        archive_path = archive_ref + "package.zip"
        approval_certificate = market_certificate.issue(
            share_id=share_id, game_id=source_module_id, version=version,
            package_sha256=package_hash,
            approved_at=(sub_doc.get("approval") or {}).get("approved_at"),
            key=self._market_cert_key())

        if self.bucket is not None:
            archive_blob = self.bucket.blob(archive_path)
            if not archive_blob.exists():
                try:
                    archive_blob.upload_from_string(
                        source_bytes, content_type="application/zip", if_generation_match=0)
                except Exception:
                    pass
            legacy_blob = self.bucket.blob(archive_ref + "__package.zip")
            if not legacy_blob.exists():
                try:
                    legacy_blob.upload_from_string(
                        source_bytes, content_type="application/zip", if_generation_match=0)
                except Exception:
                    pass
        elif hasattr(self, "blobs"):
            self.blobs[archive_path] = source_bytes
            self.blobs[archive_ref + "__package.zip"] = source_bytes

        now_iso = datetime.now(timezone.utc).isoformat()
        share_doc = {
            "id": share_id,
            "owner_id": owner_id,
            "source_module_id": source_module_id,
            "status": "published",
            "title": title,
            "description": description,
            "category": category,
            "version": version,
            "runtime_type": "static",
            "entry_file": entry_file,
            "package_hash": package_hash,
            "package_bytes": len(source_bytes),
            "unpacked_bytes": int(sub_doc.get("unpacked_bytes") or len(source_bytes)),
            "file_count": int(sub_doc.get("file_count") or len(files)),
            "files": files[:SHARED_GAME_MAX_PREVIEW_FILES],
            "files_truncated": files_truncated,
            "entry_preview": entry_preview,
            "entry_preview_truncated": preview_truncated,
            "manifest": manifest_summary,
            "verification": verification,
            "local_compat": local_compat.check(source_bytes),
            "approval_certificate": approval_certificate,
            "content_hash": assessment["content_hash"],
            "source_type": assessment["source_type"],
            "catalog_id": assessment.get("catalog_id"),
            "source_submission_id": submission_id,
            "submission_package_hash": package_hash,
            "submission_content_hash": assessment["content_hash"],
            "signature_status": assessment.get("signature_status"),
            "signature_key_id": assessment.get("signature_key_id"),
            "storage_layout": "share-archive-v1",
            "storage_prefix": archive_ref,
            "archive_object": archive_path,
            "rights_confirmed": True,
            "privacy_reviewed": True,
            "rights_confirmed_at": sub_doc.get("rights_confirmed_at") or now_iso,
            "privacy_reviewed_at": sub_doc.get("privacy_confirmed_at") or now_iso,
            "terms_version": SHARED_GAME_TERMS_VERSION,
            "created_at": now_iso,
            "published_at": now_iso,
            "updated_at": now_iso,
            "withdrawn_at": None,
            "subject": subject,
            "grade_band": grade_band,
            "tags": tag_fields,
            "search_blob": search_blob_from_fields(
                title, description, subject, grade_band, "", tag_fields, category),
        }
        self.db.collection("gameShares").document(share_id).set(share_doc)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": owner_id, "action": "game_share_publish",
            "target_type": "game_share", "target_id": share_id,
            "details": {"source_submission_id": submission_id, "package_hash": package_hash},
            "created_at": now_iso,
        })
        return share_doc

    def approve_submission(self, actor, submission_id):
        reviewer_uid = self._reviewer_uid(actor)
        snap, doc = self._load_submission(submission_id)
        if self._is_self_review(actor, doc):
            raise IdentityError("본인이 제출한 게임은 승인할 수 없습니다.", 403,
                                "SUBMISSION_SELF_REVIEW_DENIED")
        if doc.get("status") != "pending_review":
            raise IdentityError("검토 대기 중인 제출물만 승인할 수 있습니다.", 409,
                                "SUBMISSION_NOT_PENDING")
        raw = self._read_submission_archive(snap.id, doc)
        self._market_cert_key()  # fail before approval, not after, on a bad key setting
        assessment = self._approved_submission_assessment(
            snap.id, {**doc, "status": "approved",
                      "approval": {"submission_id": snap.id,
                                   "package_hash": doc.get("package_hash"),
                                   "content_hash": doc.get("content_hash"),
                                   "source_module_id": doc.get("source_module_id"),
                                   "version": doc.get("version"),
                                   "entry_file": doc.get("entry_file"),
                                   "archive_generation": doc.get("archive_generation"),
                                   "reviewer_uid": reviewer_uid,
                                   "approved_at": "pending"}}, raw)
        # Re-scan the verified archive with current definitions plus GuardDog and
        # retire.js; a blocked or unscannable package is never approved.
        review_report = self._scan_game_bytes(actor, raw, stage="review",
                                              target_type="game_submission", target_id=snap.id,
                                              blocked_status=409, audit_clean=False)
        now_iso = datetime.now(timezone.utc).isoformat()
        approval = {
            "submission_id": snap.id,
            "reviewer_uid": reviewer_uid,
            "approved_at": now_iso,
            "package_hash": doc.get("package_hash"),
            "content_hash": doc.get("content_hash"),
            "source_module_id": doc.get("source_module_id"),
            "version": doc.get("version"),
            "entry_file": doc.get("entry_file"),
            "archive_generation": doc.get("archive_generation"),
        }
        # The shared artifact is written before the approval is recorded: a failed
        # write leaves the submission pending, a failed approval leaves harmless
        # immutable objects that the next attempt reuses.
        product_id = doc.get("product_id") or _product_id(doc.get("owner_id"), doc.get("source_module_id"))
        version_id = doc.get("version_id") or _version_doc_id(product_id, doc.get("version"))
        self._enforce_artifact_quota(doc.get("owner_id"), self._kind_int(doc.get("package_bytes")))
        artifact_prefix, artifact_files = self._write_game_artifact(
            product_id, doc.get("version"), doc.get("content_hash"), raw, doc.get("entry_file"))
        runtime_fields = self._manifest_runtime_fields(assessment["inspection"].get("manifest"))
        version_ref = self.db.collection(GAME_VERSIONS).document(version_id)
        product_ref = self.db.collection(GAME_PRODUCTS).document(product_id)
        from google.cloud.firestore import transactional

        @transactional
        def _mark_approved(transaction):
            current_snap = snap.reference.get(transaction=transaction)
            current = current_snap.to_dict() if current_snap.exists else None
            if not current or current.get("status") != "pending_review":
                raise IdentityError("검토 대기 중인 제출물만 승인할 수 있습니다.", 409,
                                    "SUBMISSION_NOT_PENDING")
            if self._is_self_review(actor, current):
                raise IdentityError("본인이 제출한 게임은 승인할 수 없습니다.", 403,
                                    "SUBMISSION_SELF_REVIEW_DENIED")
            for key in ("package_hash", "content_hash", "source_module_id", "version",
                        "entry_file", "archive_generation"):
                if current.get(key) != doc.get(key):
                    raise IdentityError("검토 중 제출 패키지 정보가 바뀌었습니다.", 409,
                                        "SUBMISSION_PACKAGE_TAMPERED")
            version_snap = version_ref.get(transaction=transaction)
            version_current = version_snap.to_dict() if version_snap.exists else None
            product_snap = product_ref.get(transaction=transaction)
            product_current = product_snap.to_dict() if product_snap.exists else None
            if version_current and version_current.get("submission_id") != snap.id:
                raise IdentityError("같은 버전의 다른 제출물이 있습니다.", 409, "GAME_VERSION_EXISTS")
            merged_scan = {**(current.get("scan_report") or {}), "review": review_report}
            transaction.update(snap.reference, {
                "status": "approved", "reviewer_uid": reviewer_uid,
                "reviewed_at": now_iso, "rejection_reason": None,
                "approval": approval, "updated_at": now_iso,
                "scan_report": merged_scan,
                "product_id": product_id, "version_id": version_id,
            })
            version_changes = {
                "status": "approved", "approval": approval, "artifact_prefix": artifact_prefix,
                "artifact_files": artifact_files, "scan_report": merged_scan,
                "updated_at": now_iso,
            }
            if version_current:
                transaction.update(version_ref, version_changes)
            else:
                # Submitted before products existed: create its records now.
                transaction.set(version_ref, {
                    **self._new_version_doc(product_id, snap.id, current, runtime_fields, now_iso),
                    **version_changes})
            latest = {"latest_version": doc.get("version"), "latest_version_id": version_id,
                      "updated_at": now_iso}
            if product_current:
                transaction.update(product_ref, latest)
            else:
                transaction.set(product_ref, {
                    **self._new_product_doc(doc.get("owner_id"), doc.get("source_module_id"), product_id,
                                            current.get("title"), current.get("category"), now_iso),
                    **latest})

        _mark_approved(self.db.transaction())
        _clear_pointer_cache()
        self._record_game_scan(actor["id"], "game_submission", snap.id, review_report)
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor["id"], "action": "game_submission_approve",
            "target_type": "game_submission", "target_id": snap.id,
            "details": {"package_hash": doc.get("package_hash"),
                        "content_hash": doc.get("content_hash")},
            "created_at": now_iso,
        })
        updated = {**doc, "status": "approved", "reviewer_uid": reviewer_uid,
                   "reviewed_at": now_iso, "approval": approval, "updated_at": now_iso,
                   "rejection_reason": None,
                   "scan_report": {**(doc.get("scan_report") or {}), "review": review_report}}
        if doc.get("visibility") == "public" and doc.get("rights_confirmed") is True:
            share_record = self._publish_approved_game_share(
                doc["owner_id"], snap.id, updated, raw, assessment
            )
            updated.update({
                "marketplace_shared": True,
                "marketplace_published_at": share_record.get("published_at"),
                "marketplace_share_id": share_record.get("id"),
            })
            snap.reference.update({
                "marketplace_shared": True,
                "marketplace_published_at": share_record.get("published_at"),
                "marketplace_share_id": share_record.get("id"),
            })
        return self._submission_view(actor, snap.id, updated, reviewer_view=True, detail=True)

    def reject_submission(self, actor, submission_id, payload):
        reviewer_uid = self._reviewer_uid(actor)
        snap, doc = self._load_submission(submission_id)
        if self._is_self_review(actor, doc):
            raise IdentityError("본인이 제출한 게임은 검토할 수 없습니다.", 403,
                                "SUBMISSION_SELF_REVIEW_DENIED")
        if doc.get("status") != "pending_review":
            raise IdentityError("검토 대기 중인 제출물만 거절할 수 있습니다.", 409,
                                "SUBMISSION_NOT_PENDING")
        reason = _share_text(payload.get("reason") if isinstance(payload, dict) else "",
                             SUBMISSION_MAX_REASON_CHARS, "")
        if not reason:
            raise IdentityError("거절 사유를 입력해 주세요.", 400, "SUBMISSION_REASON_REQUIRED")
        now_iso = datetime.now(timezone.utc).isoformat()
        from google.cloud.firestore import transactional

        @transactional
        def _mark_rejected(transaction):
            current_snap = snap.reference.get(transaction=transaction)
            current = current_snap.to_dict() if current_snap.exists else None
            if not current or current.get("status") != "pending_review":
                raise IdentityError("검토 대기 중인 제출물만 거절할 수 있습니다.", 409,
                                    "SUBMISSION_NOT_PENDING")
            if self._is_self_review(actor, current):
                raise IdentityError("본인이 제출한 게임은 검토할 수 없습니다.", 403,
                                    "SUBMISSION_SELF_REVIEW_DENIED")
            version_ref = self.db.collection(GAME_VERSIONS).document(
                current.get("version_id") or _version_doc_id(
                    current.get("product_id") or _product_id(current.get("owner_id"),
                                                             current.get("source_module_id")),
                    current.get("version")))
            version_snap = version_ref.get(transaction=transaction)
            transaction.update(snap.reference, {
                "status": "rejected", "reviewer_uid": reviewer_uid,
                "reviewed_at": now_iso, "rejection_reason": reason,
                "approval": None, "updated_at": now_iso,
            })
            if version_snap.exists and (version_snap.to_dict() or {}).get("submission_id") == snap.id:
                transaction.update(version_ref, {"status": "rejected", "approval": None,
                                                 "updated_at": now_iso})

        _mark_rejected(self.db.transaction())
        _clear_pointer_cache()
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor["id"], "action": "game_submission_reject",
            "target_type": "game_submission", "target_id": snap.id,
            "details": {"reason": reason}, "created_at": now_iso,
        })
        updated = {**doc, "status": "rejected", "reviewer_uid": reviewer_uid,
                   "reviewed_at": now_iso, "rejection_reason": reason,
                   "approval": None, "updated_at": now_iso}
        return self._submission_view(actor, snap.id, updated, reviewer_view=True, detail=True)

    def revoke_submission(self, actor, submission_id, payload):
        reviewer_uid = self._reviewer_uid(actor)
        snap, doc = self._load_submission(submission_id)
        if self._is_self_review(actor, doc):
            raise IdentityError("본인이 제출한 게임의 승인을 직접 철회할 수 없습니다.", 403,
                                "SUBMISSION_SELF_REVIEW_DENIED")
        if doc.get("status") != "approved":
            raise IdentityError("승인된 제출물만 승인 철회할 수 있습니다.", 409,
                                "SUBMISSION_NOT_APPROVED")
        reason = _share_text(payload.get("reason") if isinstance(payload, dict) else "",
                             SUBMISSION_MAX_REASON_CHARS, "")
        if not reason:
            raise IdentityError("승인 철회 사유를 입력해 주세요.", 400, "SUBMISSION_REASON_REQUIRED")
        now_iso = datetime.now(timezone.utc).isoformat()
        from google.cloud.firestore import transactional

        @transactional
        def _mark_revoked(transaction):
            current_snap = snap.reference.get(transaction=transaction)
            current = current_snap.to_dict() if current_snap.exists else None
            if not current or current.get("status") != "approved":
                raise IdentityError("승인된 제출물만 승인 철회할 수 있습니다.", 409,
                                    "SUBMISSION_NOT_APPROVED")
            if self._is_self_review(actor, current):
                raise IdentityError("본인이 제출한 게임의 승인을 직접 철회할 수 없습니다.", 403,
                                    "SUBMISSION_SELF_REVIEW_DENIED")
            source_updates = {
                "status": "revoked", "revoked_at": now_iso, "revoke_reason": reason,
                "reviewer_uid": reviewer_uid, "marketplace_shared": False,
                "updated_at": now_iso,
            }
            if current.get("marketplace_shared") is True:
                source_updates["withdrawn_at"] = now_iso
            product_id = current.get("product_id") or _product_id(
                current.get("owner_id"), current.get("source_module_id"))
            version_id = current.get("version_id") or _version_doc_id(product_id, current.get("version"))
            version_ref = self.db.collection(GAME_VERSIONS).document(version_id)
            product_ref = self.db.collection(GAME_PRODUCTS).document(product_id)
            version_snap = version_ref.get(transaction=transaction)
            product_snap = product_ref.get(transaction=transaction)
            product = product_snap.to_dict() if product_snap.exists else None
            is_version = (version_snap.exists
                          and (version_snap.to_dict() or {}).get("submission_id") == snap.id)
            fallback = None
            if is_version and product and product.get("latest_version_id") == version_id:
                # Newest of the remaining approved versions becomes the latest.
                remaining = [
                    (row.to_dict() or {}) for row in
                    self.db.collection(GAME_VERSIONS).where("product_id", "==", product_id)
                    .where("status", "==", "approved").stream(transaction=transaction)
                    if row.id != version_id]
                remaining.sort(key=lambda row: str((row.get("approval") or {}).get("approved_at") or ""),
                               reverse=True)
                fallback = remaining[0] if remaining else None
            transaction.update(snap.reference, {
                **source_updates,
            })
            if is_version:
                transaction.update(version_ref, {"status": "revoked", "revoked_at": now_iso,
                                                 "revoke_reason": reason, "updated_at": now_iso})
                if product and product.get("latest_version_id") == version_id:
                    transaction.update(product_ref, {
                        "latest_version": fallback.get("version") if fallback else None,
                        "latest_version_id": fallback.get("id") if fallback else None,
                        "updated_at": now_iso})

        _mark_revoked(self.db.transaction())
        _clear_pointer_cache()
        revoked_shares = 0
        for share in (self.db.collection("gameShares")
                      .where("source_submission_id", "==", snap.id).stream()):
            share_doc = share.to_dict() or {}
            if share_doc.get("status") != "withdrawn":
                share.reference.update({
                    "status": "withdrawn", "withdrawn_at": now_iso,
                    "withdrawn_reason": "submission_approval_revoked",
                    "updated_at": now_iso,
                })
                drop_quietly(getattr(self, "cover_drop", None), "game", share.id)  # MKCOVER
                revoked_shares += 1
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor["id"], "action": "game_submission_revoke",
            "target_type": "game_submission", "target_id": snap.id,
            "details": {"reason": reason, "revoked_shares": revoked_shares},
            "created_at": now_iso,
        })
        updated = {**doc, "status": "revoked", "revoked_at": now_iso,
                   "revoke_reason": reason, "reviewer_uid": reviewer_uid,
                   "marketplace_shared": False,
                   "withdrawn_at": now_iso if doc.get("marketplace_shared") is True else doc.get("withdrawn_at"),
                   "updated_at": now_iso}
        return self._submission_view(actor, snap.id, updated, reviewer_view=True, detail=True)

    def _select_install_ref(self, actor, source_module_id):
        """``(install_id, module_ref)`` for this teacher's install of a source game."""
        generated_id = _install_id(actor["id"], source_module_id)
        legacy_ref = self.db.collection("gameModules").document(source_module_id)
        legacy_snap = legacy_ref.get()
        legacy_doc = legacy_snap.to_dict() if legacy_snap.exists else None
        if legacy_doc and legacy_doc.get("owner_id") == actor["id"]:
            return source_module_id, legacy_ref
        return generated_id, self.db.collection("gameModules").document(generated_id)

    def _submission_pointer_source(self, submission_id, sub_doc):
        """Approved version record of a submission, or None (not on products yet)."""
        if not sub_doc or sub_doc.get("status") != "approved" or not isinstance(sub_doc.get("approval"), dict):
            return None
        product_id = sub_doc.get("product_id") or _product_id(
            sub_doc.get("owner_id"), sub_doc.get("source_module_id"))
        version_id = sub_doc.get("version_id") or _version_doc_id(product_id, sub_doc.get("version"))
        snap = self.db.collection(GAME_VERSIONS).document(version_id).get()
        version = snap.to_dict() if snap.exists else None
        if (not version or version.get("status") != "approved" or not version.get("artifact_prefix")
                or version.get("product_id") != product_id
                or version.get("submission_id") != submission_id
                or version.get("package_hash") != sub_doc.get("package_hash")
                or version.get("content_hash") != sub_doc.get("content_hash")):
            return None
        return {**version, "id": snap.id}

    @staticmethod
    def _submission_still_approved(snap_id, approval, current):
        approval_now = current.get("approval") or {}
        keys = ("package_hash", "content_hash", "source_module_id", "version", "entry_file",
                "archive_generation")
        return (current.get("status") == "approved"
                and all(current.get(key) == approval.get(key) for key in keys)
                and approval_now.get("submission_id") == snap_id
                and all(approval_now.get(key) == approval.get(key) for key in keys))

    def _install_submission_pointer(self, actor, snap, doc, version_doc, extra):
        approval = doc.get("approval") or {}
        if not self._submission_still_approved(snap.id, approval, doc):
            raise IdentityError("제출 승인 기록과 패키지 정보가 일치하지 않습니다.", 409,
                                "SUBMISSION_APPROVAL_INVALID")
        source_module_id = doc.get("source_module_id")
        if source_module_id in BUILTIN_GAMES:
            raise IdentityError("내장 게임 ID는 교체할 수 없습니다.", 400, "BUILTIN_CANNOT_BE_REPLACED")
        install_id, module_ref = self._select_install_ref(actor, source_module_id)

        def tx_guard(transaction):
            guard_snap = snap.reference.get(transaction=transaction)
            guard_data = guard_snap.to_dict() if guard_snap.exists else None
            if not guard_data or not self._submission_still_approved(snap.id, approval, guard_data):
                raise IdentityError("승인이 철회되었거나 변경된 제출물은 설치할 수 없습니다.",
                                    409, "SUBMISSION_APPROVAL_REVOKED")

        done = self._install_pointer(
            actor, install_id, module_ref, version_doc,
            {"source_module_id": source_module_id, "name": doc.get("title"),
             "category": doc.get("category"), "description": doc.get("description"),
             "extra": {**extra, "signature_status": doc.get("signature_status")}},
            tx_guard, "game_module_install",
            {"source_module_id": source_module_id, "hash": doc.get("package_hash"),
             "content_hash": doc.get("content_hash"), "source_type": "approved_submission",
             "submission_id": snap.id})
        return {
            "success": True,
            "module_id": install_id,
            "install_id": install_id,
            "source_module_id": source_module_id,
            "catalog_id": None,
            "source_type": "approved_submission",
            "signature_status": doc.get("signature_status"),
            "content_hash": doc.get("content_hash"),
            "version": version_doc["version"],
            "status": "installed",
            "previous_version": done["previous_version"],
            "already_installed": bool(done["outcome"].get("already_installed")),
            "submission_id": snap.id,
            "storage_layout": PRODUCT_POINTER_LAYOUT,
        }

    def _install_share_as_pointer(self, actor, share_id, share, share_ref, source_module_id):
        """Pointer install of a published share backed by an approved submission.

        Returns None when the share is not (yet) on product versions, so the caller
        falls back to copying the snapshot like before.
        """
        submission_id = _safe_id(share.get("source_submission_id"), "제출 ID")
        _, submission = self._load_submission(submission_id)
        version_doc = self._submission_pointer_source(submission_id, submission)
        if (version_doc is None
                or not self._submission_share_binding_matches(submission_id, submission, share)
                or version_doc.get("version") != share.get("version")
                or version_doc.get("package_hash") != share.get("package_hash")
                or version_doc.get("content_hash") != share.get("content_hash")
                or version_doc.get("entry_file") != share.get("entry_file")
                or submission.get("source_module_id") != source_module_id):
            return None
        publisher_id = _safe_id(share.get("owner_id"), "게시자 ID")
        local_id = _shared_install_id(actor["id"], publisher_id, source_module_id)
        if local_id in BUILTIN_GAMES:
            raise IdentityError("공유 설치 ID가 내장 게임과 충돌합니다.", 409, "SHARED_GAME_ID_CONFLICT")
        local_ref = self.db.collection("gameModules").document(local_id)
        now_iso = datetime.now(timezone.utc).isoformat()
        package_hash = share.get("package_hash")

        def tx_guard(transaction):
            current_share_snap = share_ref.get(transaction=transaction)
            current_share = current_share_snap.to_dict() if current_share_snap.exists else None
            if (not current_share or current_share.get("status") != "published"
                    or current_share.get("package_hash") != package_hash):
                raise IdentityError("철회되었거나 변경된 공유 게임은 설치할 수 없습니다.", 409,
                                    "SHARED_GAME_WITHDRAWN")
            sub_snap = self.db.collection("gameSubmissions").document(submission_id).get(
                transaction=transaction)
            current_submission = sub_snap.to_dict() if sub_snap.exists else None
            if not self._submission_share_binding_matches(submission_id, current_submission, current_share):
                raise IdentityError("승인이 철회되었거나 변경된 제출물의 공유 사본은 설치할 수 없습니다.",
                                    409, "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")

        done = self._install_pointer(
            actor, local_id, local_ref, version_doc,
            {"source_module_id": source_module_id,
             "name": share.get("title") or submission.get("title") or source_module_id,
             "category": share.get("category"), "description": share.get("description"),
             "extra": {
                 "submission_id": submission_id,
                 "submission_package_hash": submission.get("package_hash"),
                 "submission_content_hash": submission.get("content_hash"),
                 "shared_from": {"share_id": share_id, "source_module_id": source_module_id,
                                 "source_version": share.get("version"), "package_hash": package_hash,
                                 "installed_at": now_iso}}},
            tx_guard, "game_share_install",
            {"share_id": share_id, "hash": package_hash, "reviewed": True})
        return {
            "success": True,
            "module_id": local_id,
            "install_id": local_id,
            "source_module_id": source_module_id,
            "share_id": share_id,
            "version": version_doc["version"],
            "source_type": "approved_submission",
            "submission_id": submission_id,
            "status": "installed",
            "already_installed": bool(done["outcome"].get("already_installed")),
            "storage_layout": PRODUCT_POINTER_LAYOUT,
        }

    def _install_pointer(self, actor, install_id, module_ref, version_doc, fields, tx_guard,
                         audit_action, audit_details):
        """Install a product version as a pointer document; no files are copied.

        ``fields`` are the document fields that differ per entry path; ``tx_guard``
        re-checks the approval inside the transaction (reads only).
        """
        product_id = version_doc["product_id"]
        version_ref = self.db.collection(GAME_VERSIONS).document(version_doc["id"])
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        now_iso = datetime.now(timezone.utc).isoformat()
        doc_data = {
            "id": install_id,
            "install_id": install_id,
            "source_module_id": fields["source_module_id"],
            "owner_id": actor["id"],
            "name": fields.get("name") or fields["source_module_id"],
            "version": version_doc["version"],
            "author": "",
            "category": fields.get("category") or "학습 게임",
            "description": fields.get("description") or "",
            "runtime_type": "static",
            "entry_file": version_doc.get("entry_file"),
            "endpoints": version_doc.get("endpoints") or {},
            "transports": version_doc.get("transports") or ["http"],
            "permissions": version_doc.get("permissions") or {},
            "is_builtin": False,
            "status": "installed",
            "package_hash": version_doc.get("package_hash"),
            "content_hash": version_doc.get("content_hash"),
            "source_type": "approved_submission",
            "catalog_id": None,
            "storage_layout": PRODUCT_POINTER_LAYOUT,
            "product_ref": {"product_id": product_id, "follow": "latest", "pinned_version": None},
            "installed_at": now_iso,
            **fields.get("extra", {}),
        }
        from google.cloud.firestore import transactional

        @transactional
        def _switch(transaction):
            current_snap = module_ref.get(transaction=transaction)
            current_doc = current_snap.to_dict() if current_snap.exists else None
            tx_guard(transaction)
            version_snap = version_ref.get(transaction=transaction)
            current_version = version_snap.to_dict() if version_snap.exists else None
            if (not current_version or current_version.get("status") != "approved"
                    or not current_version.get("artifact_prefix")):
                raise IdentityError("승인이 철회되었거나 변경된 제출물은 설치할 수 없습니다.",
                                    409, "SUBMISSION_APPROVAL_REVOKED")
            if current_doc and current_doc.get("owner_id") != actor["id"]:
                raise IdentityError("다른 계정의 모듈은 교체할 수 없습니다.", 403, "MODULE_OWNER_REQUIRED")
            if (current_doc and current_doc.get("status") == "installed" and _is_pointer(current_doc)
                    and (current_doc.get("product_ref") or {}).get("product_id") == product_id):
                return {"already_installed": True}
            self._require_module_stopped(transaction, install_id)
            doc_data["previous_version"] = current_doc.get("version") if current_doc else None
            transaction.set(module_ref, doc_data)
            transaction.set(audit_ref, {
                "actor_id": actor["id"], "action": audit_action,
                "target_type": "game_module", "target_id": install_id,
                "details": {**audit_details, "install_id": install_id,
                            "product_id": product_id, "version": version_doc["version"],
                            "layout": PRODUCT_POINTER_LAYOUT},
                "created_at": now_iso,
            })
            return {"already_installed": False}

        outcome = self._module_commit(actor, _switch) or {}
        return {
            "outcome": outcome,
            "previous_version": None if outcome.get("already_installed") else doc_data.get("previous_version"),
        }

    def install_submission(self, actor, submission_id, payload):
        self._teacher_uid(actor)
        if not isinstance(payload, dict) or payload.get("reviewed") is not True:
            raise IdentityError("제출 내용과 검증 결과를 확인한 뒤 설치할 수 있습니다.", 400,
                                "SUBMISSION_REVIEW_REQUIRED")
        snap, doc = self._load_submission(submission_id)
        if doc.get("owner_id") != actor["id"]:
            raise IdentityError("본인이 제출한 승인 게임만 설치할 수 있습니다.", 403,
                                "SUBMISSION_OWNER_REQUIRED")
        approval = doc.get("approval") or {}
        extra = {
            "submission_id": snap.id,
            "submission_package_hash": approval.get("package_hash"),
            "submission_content_hash": approval.get("content_hash"),
        }
        pointer_source = self._submission_pointer_source(snap.id, doc)
        if pointer_source is not None:
            return self._install_submission_pointer(actor, snap, doc, pointer_source, extra)
        # Not on product versions yet (approved before products existed): copy as before.
        raw = self._read_submission_archive(snap.id, doc)
        assessment = self._approved_submission_assessment(snap.id, doc, raw)

        def _still_approved(current):
            approval_now = current.get("approval") or {}
            return (current.get("status") == "approved"
                    and current.get("package_hash") == approval.get("package_hash")
                    and current.get("content_hash") == approval.get("content_hash")
                    and current.get("source_module_id") == approval.get("source_module_id")
                    and current.get("version") == approval.get("version")
                    and current.get("entry_file") == approval.get("entry_file")
                    and current.get("archive_generation") == approval.get("archive_generation")
                    and approval_now.get("submission_id") == snap.id
                    and approval_now.get("package_hash") == approval.get("package_hash")
                    and approval_now.get("content_hash") == approval.get("content_hash")
                    and approval_now.get("source_module_id") == approval.get("source_module_id")
                    and approval_now.get("version") == approval.get("version")
                    and approval_now.get("entry_file") == approval.get("entry_file")
                    and approval_now.get("archive_generation") == approval.get("archive_generation"))

        result = self.install_module(
            actor, {}, assessment_override=assessment, extra_fields=extra,
            guard_ref=snap.reference, guard_ok=_still_approved)
        result["submission_id"] = snap.id
        return result

    def install_module(self, actor, payload, *, assessment_override=None, extra_fields=None,
                       guard_ref=None, guard_ok=None):
        self._teacher_uid(actor)
        requested_catalog = payload.get("catalog_id") if isinstance(payload, dict) else None
        if requested_catalog and assessment_override is None:
            for item in APPROVED_CATALOG:
                if item["id"] == requested_catalog and item.get("can_install") is not True:
                    raise IdentityError(
                        item.get("unavailable_reason") or "현재 설치할 수 없는 카탈로그 항목입니다.",
                        403, "CATALOG_GAME_UNAVAILABLE")
        if assessment_override is None:
            assessment = self._assess_package_source(payload, catalog_id=requested_catalog)
        else:
            # Internal-only path used after a reviewer-approved submission has
            # been re-hashed and re-inspected by install_submission().
            assessment = assessment_override
        inspection = assessment["inspection"]
        manifest = inspection["manifest"]
        source_module_id = _safe_id(manifest.get("id"), "모듈 ID")
        if len(source_module_id) > 200:
            raise IdentityError("모듈 ID가 설치 가능한 길이를 초과했습니다.", 400, "INVALID_MODULE_ID")
        if source_module_id in BUILTIN_GAMES:
            raise IdentityError("내장 게임 ID는 교체할 수 없습니다.", 400, "BUILTIN_CANNOT_BE_REPLACED")

        runtime_info = _manifest_runtime(manifest)
        runtime_type = runtime_info["type"]
        if runtime_type != "static":
            raise IdentityError(
                "클라우드 실행 환경에서는 정적 웹 모듈(static)만 설치할 수 있습니다.",
                400,
                "UNSUPPORTED_RUNTIME_TYPE"
            )

        source_bytes = inspection.get("_source_bytes")
        version = str(manifest.get("version", "1.0.0")).strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}", version):
            raise IdentityError("모듈 버전 형식이 올바르지 않습니다.", 400, "INVALID_MODULE_VERSION")
        package_hash = inspection["sha256"]
        content_hash = assessment["content_hash"]
        entry_file = runtime_info["entry_file"]
        entry_parts = entry_file.split("/")
        if not entry_file or any(part in {"", ".", ".."} or ":" in part for part in entry_parts):
            raise IdentityError("모듈 시작 파일 경로가 올바르지 않습니다.", 400, "INVALID_ENTRY_FILE")

        # New installations are keyed by owner + source game. A pre-existing
        # legacy row (keyed directly by the source id) is reused only when this
        # same teacher owns it; another teacher's row is never touched.
        install_id, module_ref = self._select_install_ref(actor, source_module_id)

        initial_snap = module_ref.get()
        initial_doc = initial_snap.to_dict() if initial_snap.exists else None
        legacy_same_content = False
        if (initial_doc and initial_doc.get("version") == version
                and initial_doc.get("content_hash") is None
                and initial_doc.get("package_hash") != package_hash):
            legacy_same_content = (
                self._installed_archive_content_hash(install_id, initial_doc) == content_hash)

        if (assessment_override is None and isinstance(payload, dict)
                and "package_base64" in payload and not requested_catalog):
            # Direct upload of new bytes (catalog installs and approved-submission
            # installs are already pinned by hash and are not rescanned).
            _require_no_inline_script(source_bytes)
            self._scan_game_bytes(actor, source_bytes, stage="upload",
                                  target_type="game_module", target_id=install_id)
        self._enforce_game_storage_quota(actor, install_id, version, package_hash, len(source_bytes))
        version_prefix = self._stage_package_bytes(
            install_id, version, package_hash, source_bytes, entry_file)
        now_iso = datetime.now(timezone.utc).isoformat()

        doc_data = {
            "id": install_id,
            "install_id": install_id,
            "source_module_id": source_module_id,
            "owner_id": actor["id"],
            "name": manifest.get("name", source_module_id),
            "version": version,
            "author": manifest.get("author", ""),
            "category": manifest.get("category", "학습 게임"),
            "description": manifest.get("description", ""),
            "runtime_type": runtime_type,
            "entry_file": entry_file,
            "endpoints": manifest.get("endpoints", {}),
            "transports": manifest.get("transports", ["http"]),
            "permissions": manifest.get("permissions", {}),
            "sdk_major": _sdk_major_value(manifest.get("sdk")),
            "sdk_permissions": _sdk_permission_list(manifest.get("permissions")),
            "sdk_content_scoring": _sdk_content_scoring(
                manifest.get("contentScoring"), _sdk_permission_list(manifest.get("permissions"))),
            "is_builtin": False,
            "status": "installed",
            "package_hash": package_hash,
            "package_bytes": len(source_bytes),
            "content_hash": content_hash,
            "source_type": assessment["source_type"],
            "catalog_id": assessment["catalog_id"],
            "signature_status": assessment["signature_status"],
            "storage_layout": "versioned",
            "storage_prefix": version_prefix,
            "installed_at": now_iso,
            **dict(extra_fields or {}),
        }
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)

        from google.cloud.firestore import transactional

        @transactional
        def _switch_active_version(transaction):
            current_snap = module_ref.get(transaction=transaction)
            current_doc = current_snap.to_dict() if current_snap.exists else None
            if guard_ref is not None:
                guard_snap = guard_ref.get(transaction=transaction)
                guard_data = guard_snap.to_dict() if guard_snap.exists else None
                if not guard_data or not guard_ok or not guard_ok(guard_data):
                    raise IdentityError("승인이 철회되었거나 변경된 제출물은 설치할 수 없습니다.",
                                        409, "SUBMISSION_APPROVAL_REVOKED")
            if current_doc and current_doc.get("owner_id") != actor["id"]:
                raise IdentityError("다른 계정의 모듈은 교체할 수 없습니다.", 403, "MODULE_OWNER_REQUIRED")
            old_version = current_doc.get("version") if current_doc else None
            old_hash = current_doc.get("package_hash") if current_doc else None
            old_content_hash = current_doc.get("content_hash") if current_doc else None
            old_backup_ref = None
            old_backup_snap = None
            if current_doc and old_version:
                same_content = (
                    old_content_hash == content_hash
                    or (old_content_hash is None and (
                        old_hash == package_hash or legacy_same_content))
                )
                if old_version == version:
                    if same_content and current_doc.get("status") == "installed":
                        return {"already_installed": True}
                    if not same_content:
                        raise IdentityError("같은 모듈 버전에 다른 파일을 덮어쓸 수 없습니다.", 409,
                                            "MODULE_VERSION_CONFLICT")
                old_backup_ref = self.db.collection("gameModuleBackups").document(
                    f"{install_id}__{old_version}")
                old_backup_snap = old_backup_ref.get(transaction=transaction)
                if old_backup_snap.exists:
                    backed_up_hash = (old_backup_snap.to_dict() or {}).get("package_hash")
                    if backed_up_hash != old_hash:
                        raise IdentityError("기존 모듈 버전 기록과 충돌합니다.", 409,
                                            "MODULE_VERSION_CONFLICT")

            self._require_module_stopped(transaction, install_id)
            quota_ref, quota_data = self._storage_commit_guard(
                transaction, actor, install_id, version, package_hash, len(source_bytes))
            if current_doc and old_version and old_version != version and not old_backup_snap.exists:
                transaction.set(old_backup_ref, {**current_doc, "backed_up_at": now_iso})
            doc_data["previous_version"] = old_version
            transaction.set(quota_ref, quota_data)
            transaction.set(module_ref, doc_data)
            transaction.set(audit_ref, {
                "actor_id": actor["id"],
                "action": "game_module_install",
                "target_type": "game_module",
                "target_id": install_id,
                "details": {"install_id": install_id, "source_module_id": source_module_id,
                            "version": version, "hash": package_hash,
                            "content_hash": content_hash,
                            "source_type": assessment["source_type"],
                            "submission_id": (extra_fields or {}).get("submission_id")},
                "created_at": now_iso,
            })
            return {"already_installed": False}

        outcome = self._module_commit(actor, _switch_active_version) or {}
        return {
            "success": True,
            "module_id": install_id,
            "install_id": install_id,
            "source_module_id": source_module_id,
            "catalog_id": assessment["catalog_id"],
            "source_type": assessment["source_type"],
            "signature_status": assessment["signature_status"],
            "content_hash": content_hash,
            "version": version,
            "status": "installed",
            "previous_version": None if outcome.get("already_installed") else doc_data.get("previous_version"),
            "already_installed": bool(outcome.get("already_installed")),
            "submission_id": (extra_fields or {}).get("submission_id"),
            **({"legacy_private": True} if (assessment_override is None
                                           and assessment["source_type"] != "approved_catalog") else {}),
        }

    def serve_module_content(self, game_id, subpath, *, record_download=True):
        game_id = _safe_id(game_id, "모듈 ID")
        token, clean_path = _parse_content_grant_path(subpath)
        clean_path = clean_path.replace("\\", "/").lstrip("/")
        parts = clean_path.split("/")
        if any(p in {".", ".."} or ":" in p for p in parts):
            raise IdentityError("유효하지 않은 파일 경로입니다.", 400, "INVALID_PATH")
        grant_snap = self.db.collection(GAME_CONTENT_GRANTS).document(_grant_doc_id(token)).get()
        grant = grant_snap.to_dict() if grant_snap.exists else None
        try:
            expired = not grant or datetime.fromisoformat(grant["expires_at"]) <= datetime.now(timezone.utc)
        except (KeyError, TypeError, ValueError):
            expired = True
        if expired or grant.get("module_id") != game_id:
            raise IdentityError("입장권이 만료되었거나 올바르지 않습니다.", 401, "CONTENT_GRANT_INVALID")
        if grant.get("role") == "student":
            running, _ = _room_live(self.db, game_id, grant.get("class_id"), grant.get("run_id"))
            if not running:
                raise IdentityError("게임이 종료되었습니다.", 403, "ROOM_STOPPED")

        if not self.bucket:
            raise IdentityError("스토리지 서비스가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        builtin_product = game_id in BUILTIN_GAMES
        if builtin_product:
            # A built-in game's grant carries the version its room (or the teacher
            # preview) was bound to; the setting itself is not read again.
            module_doc = {"id": game_id, "status": "installed", "builtin_product": True}
            if game_id not in BUILTIN_PRODUCT_SOURCES or not isinstance(grant.get("content_version"), dict):
                raise IdentityError("설치된 모듈을 찾을 수 없습니다.", 404, "MODULE_NOT_FOUND")
        else:
            module_snap = self.db.collection("gameModules").document(game_id).get()
            if not module_snap.exists or (module_snap.to_dict() or {}).get("status") != "installed":
                raise IdentityError("설치된 모듈을 찾을 수 없습니다.", 404, "MODULE_NOT_FOUND")
            module_doc = module_snap.to_dict() or {}
            if self._moderation_block(module_doc):
                raise IdentityError(GAME_REVOKED_MESSAGE, 403, "GAME_REVOKED")
        if builtin_product or _is_pointer(module_doc):
            # Checked on every request: a revoked version stops even a grant that
            # was issued before the revocation.
            content_version = grant.get("content_version")
            if not isinstance(content_version, dict) or not content_version.get("version_id"):
                if builtin_product:
                    raise IdentityError(GAME_REVOKED_MESSAGE, 403, "GAME_REVOKED")
                resolved = _resolve_pointer(self.db, module_doc, full=False)
                content_version = {"version_id": resolved["id"],
                                   "artifact_prefix": resolved["artifact_prefix"]}
            version_doc = _version_state(self.db, str(content_version["version_id"]))
            artifact_prefix = (version_doc or {}).get("artifact_prefix")
            if (not version_doc or version_doc.get("status") != "approved"
                    or not artifact_prefix or artifact_prefix != content_version.get("artifact_prefix")):
                raise IdentityError(GAME_REVOKED_MESSAGE, 403, "GAME_REVOKED")
            storage_prefix = artifact_prefix
        else:
            storage_prefix = _module_storage_prefix(game_id, module_doc)
        blob = self.bucket.blob(storage_prefix + clean_path)
        if not blob.exists():
            raise IdentityError("요청한 모듈 파일을 찾을 수 없습니다.", 404, "FILE_NOT_FOUND")

        data = blob.download_as_bytes()
        if record_download and not builtin_product:
            # Platform-published built-ins are not charged to a teacher's daily quota.
            owner_id = module_doc.get("owner_id")
            if not isinstance(owner_id, str) or not owner_id:
                raise IdentityError("설치 게임의 소유자를 확인할 수 없습니다.", 503, "GAME_OWNER_UNKNOWN")
            self._record_game_download(owner_id, len(data))
        ct = mimetypes.guess_type(clean_path)[0] or "application/octet-stream"
        if clean_path.endswith(".html"):
            ct = "text/html; charset=utf-8"
        elif clean_path.endswith(".js"):
            ct = "application/javascript; charset=utf-8"
        elif clean_path.endswith(".css"):
            ct = "text/css; charset=utf-8"
        elif clean_path.endswith(".json"):
            ct = "application/json; charset=utf-8"

        return data, ct

    def rollback_module(self, actor, game_id, payload=None):
        self._teacher_uid(actor)
        game_id = _safe_id(game_id, "모듈 ID")
        if game_id in BUILTIN_GAMES:
            raise IdentityError("기본 내장 게임은 롤백할 수 없습니다.", 400, "BUILTIN_CANNOT_BE_ROLLED_BACK")
        if _is_pointer(self._owned_module(actor, game_id)):
            raise IdentityError("이 게임은 제품 버전으로 설치되어 있습니다. 버전 고정 기능으로 이전 버전을 선택해 주세요.",
                                409, "USE_VERSION_PIN")

        payload = payload or {}
        target_version = payload.get("target_version")

        if target_version:
            target_version = str(target_version).strip()
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}", target_version):
                raise IdentityError("모듈 버전 형식이 올바르지 않습니다.", 400, "INVALID_MODULE_VERSION")
            backup_ref = self.db.collection("gameModuleBackups").document(f"{game_id}__{target_version}")
            snap = backup_ref.get()
            if not snap.exists:
                raise IdentityError(f"버전 {target_version}의 백업을 찾을 수 없습니다.", 404, "BACKUP_NOT_FOUND")
            backup_doc = snap.to_dict()
        else:
            backups = (
                self.db.collection("gameModuleBackups")
                .where("id", "==", game_id)
                .order_by("backed_up_at", direction="DESCENDING")
                .limit(1)
                .stream()
            )
            backup_doc = None
            for b in backups:
                backup_doc = b.to_dict()
                backup_ref = b.reference
                break
            if not backup_doc:
                raise IdentityError("복원할 이전 버전 백업이 없습니다.", 404, "BACKUP_NOT_FOUND")
            target_version = backup_doc.get("version")

        if (not isinstance(target_version, str)
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}", target_version)
                or backup_doc.get("version") != target_version):
            raise IdentityError("백업의 모듈 버전 정보가 올바르지 않습니다.", 409, "BACKUP_CONTENT_UNAVAILABLE")

        current_ref = self.db.collection("gameModules").document(game_id)
        if backup_doc.get("owner_id") != actor["id"]:
            raise IdentityError("다른 계정의 모듈 백업은 사용할 수 없습니다.", 403, "MODULE_OWNER_REQUIRED")
        backup_layout = backup_doc.get("storage_layout")
        if not self.bucket:
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        if backup_layout == "versioned":
            target_prefix = _module_storage_prefix(game_id, backup_doc)
        elif backup_doc.get("package_hash"):
            # Old installs have immutable version/{version}/ files without a hash segment.
            target_prefix = f"game-modules/{game_id}/versions/{target_version}/"
        else:
            raise IdentityError("이전 모듈 버전의 불변 파일을 확인할 수 없습니다.", 409, "BACKUP_CONTENT_UNAVAILABLE")
        entry_file = str(backup_doc.get("entry_file") or "index.html").replace("\\", "/").lstrip("/")
        if any(part in {"", ".", ".."} or ":" in part for part in entry_file.split("/")):
            raise IdentityError("백업의 시작 파일 경로가 올바르지 않습니다.", 409, "BACKUP_CONTENT_UNAVAILABLE")
        if not self.bucket.blob(target_prefix + entry_file).exists():
            raise IdentityError("복원할 모듈 파일을 찾을 수 없습니다.", 409, "BACKUP_CONTENT_UNAVAILABLE")

        now_iso = datetime.now(timezone.utc).isoformat()
        restored_data = {**backup_doc, "status": "installed", "rolled_back_at": now_iso}
        restored_data.pop("backed_up_at", None)
        if backup_layout != "versioned":
            restored_data["storage_layout"] = "legacy-versioned"
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        backup_ref = self.db.collection("gameModuleBackups").document(f"{game_id}__{target_version}")

        from google.cloud.firestore import transactional

        @transactional
        def _switch_rollback_pointer(transaction):
            current_snap = current_ref.get(transaction=transaction)
            saved_snap = backup_ref.get(transaction=transaction)
            self._require_module_stopped(transaction, game_id)
            if not saved_snap.exists:
                raise IdentityError("복원할 모듈 백업이 사라졌습니다.", 404, "BACKUP_NOT_FOUND")
            current_doc = current_snap.to_dict() if current_snap.exists else None
            if not current_doc or current_doc.get("owner_id") != actor["id"] or (saved_snap.to_dict() or {}).get("owner_id") != actor["id"]:
                raise IdentityError("내 계정의 모듈과 백업만 복원할 수 있습니다.", 403, "MODULE_OWNER_REQUIRED")
            current_version = current_doc.get("version") if current_doc else None
            current_hash = current_doc.get("package_hash") if current_doc else None
            current_backup_ref = None
            current_backup_snap = None
            if current_doc and current_version:
                current_backup_ref = self.db.collection("gameModuleBackups").document(f"{game_id}__{current_version}")
                current_backup_snap = current_backup_ref.get(transaction=transaction)
                if current_backup_snap.exists and (current_backup_snap.to_dict() or {}).get("package_hash") != current_hash:
                    raise IdentityError("현재 모듈 버전 기록과 충돌합니다.", 409, "MODULE_VERSION_CONFLICT")
            if current_doc and current_version and current_version != target_version and not current_backup_snap.exists:
                transaction.set(current_backup_ref, {**current_doc, "backed_up_at": now_iso})
            restored_data["previous_version"] = current_version
            transaction.set(current_ref, restored_data)
            transaction.set(audit_ref, {
                "actor_id": actor["id"],
                "action": "game_module_rollback",
                "target_type": "game_module",
                "target_id": game_id,
                "details": {"restored_version": target_version, "previous_version": current_version},
                "created_at": now_iso,
            })

        self._module_commit(actor, _switch_rollback_pointer)

        return {
            "success": True,
            "module_id": game_id,
            "restored_version": target_version,
            "status": "installed",
        }

    # --------------------------------------------------------------------------
    # Product version choice (latest vs pinned) for pointer installs
    # --------------------------------------------------------------------------
    def _owned_pointer_module(self, actor, game_id):
        self._teacher_uid(actor)
        game_id = _safe_id(game_id, "모듈 ID")
        if game_id in BUILTIN_GAMES:
            raise IdentityError("기본 내장 게임에는 버전을 고를 수 없습니다.", 400, "BUILTIN_HAS_NO_VERSIONS")
        module = self._owned_module(actor, game_id)
        if not _is_pointer(module):
            raise IdentityError("이 게임은 제품 버전으로 설치된 게임이 아닙니다.", 409, "NOT_PRODUCT_POINTER")
        product_id = (module.get("product_ref") or {}).get("product_id")
        if not isinstance(product_id, str) or not product_id:
            raise IdentityError("이 게임의 제품 정보를 확인할 수 없습니다.", 409, "NOT_PRODUCT_POINTER")
        return game_id, module, product_id

    def set_module_version(self, actor, game_id, payload):
        """Follow the product's latest approved version, or pin one approved version."""
        game_id, module, product_id = self._owned_pointer_module(actor, game_id)
        payload = payload if isinstance(payload, dict) else {}
        pin = payload.get("pin")
        follow = payload.get("follow")
        if (pin is None) == (follow is None) or (follow is not None and follow != "latest") \
                or (pin is not None and (not isinstance(pin, str) or not _VERSION_RE.fullmatch(pin.strip()))):
            raise IdentityError('{"follow": "latest"} 또는 {"pin": "버전"} 중 하나만 보내 주세요.', 400,
                                "INVALID_REQUEST")
        pinned_version = pin.strip() if pin is not None else None
        module_ref = self.db.collection("gameModules").document(game_id)
        product_ref = self.db.collection(GAME_PRODUCTS).document(product_id)
        now_iso = datetime.now(timezone.utc).isoformat()
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)
        from google.cloud.firestore import transactional

        @transactional
        def _switch(transaction):
            current_snap = module_ref.get(transaction=transaction)
            current = current_snap.to_dict() if current_snap.exists else None
            if not current or current.get("owner_id") != actor["id"]:
                raise IdentityError("내 계정에 설치한 모듈만 관리할 수 있습니다.", 403, "MODULE_OWNER_REQUIRED")
            if not _is_pointer(current) or (current.get("product_ref") or {}).get("product_id") != product_id:
                raise IdentityError("이 게임은 제품 버전으로 설치된 게임이 아닙니다.", 409, "NOT_PRODUCT_POINTER")
            if pinned_version is not None:
                version_snap = self.db.collection(GAME_VERSIONS).document(
                    _version_doc_id(product_id, pinned_version)).get(transaction=transaction)
                target = version_snap.to_dict() if version_snap.exists else None
                if (not target or target.get("status") != "approved" or not target.get("artifact_prefix")
                        or target.get("product_id") != product_id):
                    raise IdentityError("고정할 수 있는 승인된 버전을 찾을 수 없습니다.", 404, "VERSION_NOT_FOUND")
            else:
                product_snap = product_ref.get(transaction=transaction)
                latest_id = (product_snap.to_dict() or {}).get("latest_version_id") if product_snap.exists else None
                target = None
                if latest_id:
                    latest_snap = self.db.collection(GAME_VERSIONS).document(latest_id).get(
                        transaction=transaction)
                    candidate = latest_snap.to_dict() if latest_snap.exists else None
                    if candidate and candidate.get("status") == "approved" and candidate.get("artifact_prefix"):
                        target = candidate
            self._require_module_stopped(transaction, game_id)
            changes = {
                "product_ref": {"product_id": product_id,
                                "follow": "pinned" if pinned_version is not None else "latest",
                                "pinned_version": pinned_version},
                "updated_at": now_iso,
            }
            if target:
                changes.update({
                    "version": target.get("version"), "package_hash": target.get("package_hash"),
                    "content_hash": target.get("content_hash"), "entry_file": target.get("entry_file"),
                    "endpoints": target.get("endpoints") or {},
                })
            transaction.update(module_ref, changes)
            transaction.set(audit_ref, {
                "actor_id": actor["id"], "action": "game_module_version_choice",
                "target_type": "game_module", "target_id": game_id,
                "details": {"product_id": product_id, "follow": changes["product_ref"]["follow"],
                            "pinned_version": pinned_version},
                "created_at": now_iso,
            })
            return changes["product_ref"], target

        ref, target = self._module_commit(actor, _switch)
        _clear_pointer_cache()
        return {
            "success": True, "module_id": game_id, "follow": ref["follow"],
            "pinned_version": ref["pinned_version"],
            "version": target.get("version") if target else None,
        }

    def list_module_versions(self, actor, game_id):
        """Approved versions of the product behind a pointer install (no review data)."""
        game_id, module, product_id = self._owned_pointer_module(actor, game_id)
        rows = []
        for snap in (self.db.collection(GAME_VERSIONS).where("product_id", "==", product_id)
                     .where("status", "==", "approved").stream()):
            row = snap.to_dict() or {}
            rows.append({"version": row.get("version"),
                         "approved_at": (row.get("approval") or {}).get("approved_at"),
                         "file_count": row.get("file_count")})
        rows.sort(key=lambda item: str(item.get("approved_at") or ""), reverse=True)
        ref = module.get("product_ref") or {}
        return {"module_id": game_id, "follow": ref.get("follow"),
                "pinned_version": ref.get("pinned_version"), "versions": rows}

    def uninstall_module(self, actor, game_id, payload):
        self._teacher_uid(actor)
        game_id = _safe_id(game_id, "모듈 ID")

        if game_id in BUILTIN_GAMES:
            raise IdentityError("기본 내장 게임은 제거할 수 없습니다.", 400, "BUILTIN_CANNOT_BE_UNINSTALLED")
        owned_module = self._owned_module(actor, game_id)

        # Stop and release any scope/room belonging to this exact install id.
        now_iso = datetime.now(timezone.utc).isoformat()
        for scope_snap in self.db.collection("gameScopes").where("game_id", "==", game_id).stream():
            scope_snap.reference.delete()
        legacy_scope_ref = self.db.collection("gameScopes").document(game_id)
        if legacy_scope_ref.get().exists:
            legacy_scope_ref.delete()
        for room_snap in self.db.collection("gameRooms").where("game_id", "==", game_id).stream():
            room = room_snap.to_dict() or {}
            if room.get("status") == "running":
                room_snap.reference.update({"status": "stopped", "updated_at": now_iso})
                _clear_room_cache(room_snap.id)
            content_session_id = room.get("content_session_id")
            if content_session_id:
                self.db.collection("gameContentSessions").document(content_session_id).update(
                    {"status": "stopped", "ended_at": now_iso, "updated_at": now_iso})

        # Delete module metadata
        module_ref = self.db.collection("gameModules").document(game_id)
        if not module_ref.get().exists:
            raise IdentityError("설치된 모듈을 찾을 수 없습니다.", 404, "MODULE_NOT_FOUND")

        keep_data = bool(payload.get("keep_data", True))
        if keep_data:
            module_ref.update({"status": "uninstalled", "uninstalled_at": now_iso})
        else:
            module_ref.delete()
            if self.bucket:
                prefix = f"game-modules/{game_id}/"
                for b in list(self.bucket.list_blobs(prefix=prefix)):
                    b.delete()

        # GAME-V4b: a server game's own Cloud Run service goes on the cleanup list (nothing is deleted
        # here; the list is worked off later). This never changes the result of the uninstall.
        if owned_module.get("runtime_type") == "server" and owned_module.get("service_name"):
            try:
                from .server_game_service import queue_retired_service
                queue_retired_service(self.db, owned_module.get("service_name"), owned_module.get("owner_id"),
                                      game_id, "uninstalled")
            except Exception:
                pass

        return {
            "success": True,
            "module_id": game_id,
            "data_kept": keep_data,
        }

    def get_module_data(self, actor, game_id):
        self._teacher_uid(actor)
        game_id = _safe_id(game_id, "모듈 ID")
        if game_id not in BUILTIN_GAMES:
            self._owned_module(actor, game_id)
        module_snap = self.db.collection("gameModules").document(game_id).get()
        exists = module_snap.exists or game_id in BUILTIN_GAMES
        return {
            "id": game_id,
            "has_data": exists,
            "backup_supported": True,
        }
