"""Constants and module-level helpers shared by the game service modules.

This module must not import ``cloud.game_service`` or any of its split mixin modules
(keeps the split cycle-free).
"""
from datetime import datetime, timezone
import hashlib
import hmac
import io
import json
import mimetypes
import re
import threading
import time
import zipfile
from urllib.parse import quote, unquote

from .identity import IdentityError
from .game_package import package_inline_script_findings as _package_inline_script_findings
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


# GAME-V15: the five former bundled-engine games were removed from the online image. They are
# always treated as retired (no Firestore switch any more): they are not built-in games, they run
# only as marketplace server-game products (``tg-<id>``). Rooms that were left open in other
# classes stay visible to the teacher as close-only cards.
REMOVED_ENGINE_GAME_IDS = frozenset(("alley8", "donut", "pico", "edu-runner-3d", "eduworld-3d"))
REMOVED_ENGINE_GAME_TITLES = {
    "alley8": "8번 골목 (3D 루프 퍼즐)",
    "donut": "스마트 도넛 카운티 (2.5D 물리 배틀)",
    "pico": "에듀 파크 (2D 협동 액션)",
    "edu-runner-3d": "에듀런 3D",
    "eduworld-3d": "EduWorld 3D",
}
ENGINE_GAME_RETIRED_MESSAGE = "이 게임은 마켓에서 수업에 추가해 쓰도록 바뀌었습니다. 마켓에서 수업에 추가한 뒤 방을 다시 열어 주세요."


def _engine_game_retired():
    return IdentityError(ENGINE_GAME_RETIRED_MESSAGE, 409, "ENGINE_GAME_RETIRED")


def _load_builtin_config(db, tx=None):
    """The gamePlatform/builtinProducts document as a dict ({} when missing). One read.

    A Firestore read failure is raised, like every other read of this document.
    """
    snap = db.collection(BUILTIN_PRODUCT_CONFIG_COLLECTION).document(BUILTIN_PRODUCT_CONFIG_DOC).get(transaction=tx)
    return (snap.to_dict() or {}) if snap.exists else {}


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


PLACEHOLDER_CATALOG_REASON = "게임 콘텐츠가 아직 구현되지 않아 수업에 추가할 수 없습니다."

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
