"""Teacher-to-teacher sharing of server-game content (GAME-S1).

A teacher who installed a server game can share content the game made (an
Edu-Runner question set, an EduWorld lesson, ...) with every other teacher who
installed the same game. The rules follow the problem shares in
``learning_extensions`` (two confirmations, immutable snapshot, withdraw by the
publisher, report and operator review).

Storage
- Firestore ``gameContentShares/<id>``: public metadata, the owner, the body's
  object path, generation and SHA-256, and the status
  (``published`` / ``withdrawn`` / ``hidden``).
- Cloud Storage ``game-content-shares/<id>/<sha256>.json``: the body. It is the
  JSON object the game exported, serialized with sorted keys (at most 1 MB).
  The app never interprets it. It is uploaded, read back and verified.
- The document id is a hash of (owner, game, kind, content hash), so publishing
  the same content twice, even at the same moment, gives one document.

Access
- Teachers only. Listing and reading need the game installed by that teacher.
  Publishing also needs the install to list the kind in ``content_sharing``
  (filled from the approval record by GAME-S2; no install has it yet).
- Responses never carry the object path, the generation or the owner's id.
- Withdrawing or hiding never deletes the body: it stays for report review
  and backups, like a withdrawn problem share keeps its package.
"""
import base64
import hashlib
import hmac
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional, Set
from urllib.parse import parse_qs, urlsplit

from .identity import IdentityError
from .marketplace_covers import drop_quietly
from .marketplace_popular import MarketplacePopularStore
from . import core_store

COLLECTION = "gameContentShares"
REPORT_COLLECTION = "gameContentShareReports"
USAGE_COLLECTION = "gameContentShareUsage"
IMPORT_COLLECTION = "gameContentShareImports"
MODULES_COLLECTION = "gameModules"
OBJECT_PREFIX = "game-content-shares/"

MAX_BODY_BYTES = 1024 * 1024
MAX_PUBLISHED_PER_TEACHER = 200
MAX_PUBLISH_PER_DAY = 50
MAX_DETAIL_PER_DAY = 500
LIST_PAGE_SIZE = 30
LIST_SCAN_LIMIT = 300
MINE_LIMIT = 300
TITLE_MAX = 80
DESCRIPTION_MAX = 500
TAG_MAX_COUNT = 10
TAG_MAX_LENGTH = 20
AUTHOR_NAME_MAX = 40
REPORT_REASON_MAX = 500

# Same rule as a server game's manifest id (cloud/server_game_package.MODULE_ID_REGEX).
GAME_ID_RE = re.compile(r"[a-z0-9][a-z0-9_-]{1,31}")
KIND_RE = re.compile(r"[a-z][a-z0-9_]{1,30}")
SHARE_ID_RE = re.compile(r"[0-9a-f]{64}")
SHA256_RE = re.compile(r"[0-9a-f]{64}")

# Elementary-only choices. The server keeps no shared list for problem shares,
# so these are the lists the teacher screens offer (cloud/site
# cloud-adaptive-diagnostics-ui.js SUBJECTS / GRADE_BANDS). Empty means "not set".
SUBJECTS = ("국어", "수학", "사회", "과학", "영어", "도덕", "실과", "체육", "음악", "미술",
            "바른 생활", "슬기로운 생활", "즐거운 생활")
GRADE_BANDS = ("초등 1~2학년", "초등 3~4학년", "초등 5~6학년")

STATUSES = ("published", "withdrawn", "hidden")
REVIEWER_FIELDS = ("confirmed_metadata", "reviewer_id", "reviewed_by", "reviewer_uid", "review_status")

_LOG = logging.getLogger(__name__)


def canonical_body(data: Any) -> bytes:
    """Sorted-key compact JSON. Same content gives the same bytes and hash."""
    if not isinstance(data, dict):
        raise IdentityError("게임 자료 본문은 JSON 객체여야 합니다.", 400, "GAME_CONTENT_INVALID")
    try:
        raw = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
    except (TypeError, ValueError):
        raise IdentityError("게임 자료 본문은 JSON 객체여야 합니다.", 400, "GAME_CONTENT_INVALID")
    if len(raw) > MAX_BODY_BYTES:
        raise IdentityError("게임 자료 본문은 1MB까지입니다. 자료를 줄여 주세요.", 413, "GAME_CONTENT_TOO_LARGE")
    return raw


def share_id_for(owner_id: str, game_id: str, kind: str, content_sha256: str) -> str:
    key = "\n".join((owner_id, game_id, kind, content_sha256))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def object_path_for(share_id: str, content_sha256: str) -> str:
    return f"{OBJECT_PREFIX}{share_id}/{content_sha256}.json"


def _iso(value: Any) -> str:
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _not_found() -> IdentityError:
    return IdentityError("나눔 중인 게임 자료를 찾을 수 없습니다.", 404, "GAME_CONTENT_SHARE_NOT_FOUND")


def _text(value: Any, label: str, limit: int, required: bool) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    value = value.strip()
    if (required and not value) or len(value) > limit:
        if required:
            raise IdentityError(f"{label}은(는) 1~{limit}자로 입력해 주세요.", 400, "INVALID_REQUEST")
        raise IdentityError(f"{label}은(는) {limit}자까지 입력할 수 있습니다.", 400, "INVALID_REQUEST")
    if any(ord(ch) < 32 and ch not in "\n\t" for ch in value):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


def _choice(value: Any, label: str, allowed) -> str:
    if value in (None, ""):
        return ""
    if not isinstance(value, str) or value.strip() not in allowed:
        raise IdentityError(f"{label}은(는) 초등 목록에 있는 값만 고를 수 있습니다.", 400, "INVALID_REQUEST")
    return value.strip()


def _tags(value: Any):
    if value is None:
        return []
    if (not isinstance(value, list) or len(value) > TAG_MAX_COUNT
            or any(not isinstance(tag, str) or not tag.strip() or len(tag.strip()) > TAG_MAX_LENGTH
                   for tag in value)):
        raise IdentityError(f"태그는 {TAG_MAX_LENGTH}자 이하 문자열 {TAG_MAX_COUNT}개까지 입력할 수 있습니다.",
                            400, "INVALID_REQUEST")
    tags = []
    for tag in value:
        tag = tag.strip()
        if tag not in tags:
            tags.append(tag)
    return tags


def _author_name(value: Any) -> str:
    """The publisher's display name at publish time, without control characters."""
    if not isinstance(value, str):
        return "선생님"
    cleaned = "".join(ch for ch in value if ord(ch) >= 32 and ch not in "  ").strip()
    return cleaned[:AUTHOR_NAME_MAX] or "선생님"


def _game_id(value: Any) -> str:
    if not isinstance(value, str) or not GAME_ID_RE.fullmatch(value):
        raise IdentityError("게임 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


def _kind(value: Any) -> str:
    if not isinstance(value, str) or not KIND_RE.fullmatch(value):
        raise IdentityError("자료 종류를 확인해 주세요.", 400, "INVALID_REQUEST")
    return value


def _share_id(value: Any) -> str:
    if not isinstance(value, str) or not SHARE_ID_RE.fullmatch(value):
        raise _not_found()
    return value


def public_row(share_id: str, share: Dict[str, Any], teacher_id: str) -> Dict[str, Any]:
    """Public fields only. Never the object path, generation or owner id."""
    tags = share.get("tags") if isinstance(share.get("tags"), list) else []
    count = share.get("import_count")
    return {
        "id": share_id,
        "game_id": share.get("game_id", ""),
        "kind": share.get("kind", ""),
        "title": share.get("title", ""),
        "description": share.get("description", ""),
        "subject": share.get("subject", ""),
        "grade_band": share.get("grade_band", ""),
        "tags": list(tags),
        "author_name": share.get("author_name", ""),
        "game_version": share.get("game_version", ""),
        "bytes": share.get("bytes"),
        "content_sha256": share.get("content_sha256", ""),
        "import_count": count if type(count) is int and count >= 0 else 0,
        "published_at": _iso(share.get("published_at")),
        "is_owner": share.get("owner_id") == teacher_id,
    }


def search_blob(title, description, subject, grade_band, tags, kind):
    from .marketplace import search_blob_from_fields
    return search_blob_from_fields(title, description, subject, grade_band, "", tags, kind)


def report_share(db, transactional, reporter_id: str, share_id: Any, payload: Any) -> Dict[str, Any]:
    """Record one report per (teacher, share). Shared by the app API and the marketplace route."""
    share_id = _share_id(share_id)
    reason = payload.get("reason") if isinstance(payload, dict) else None
    if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > REPORT_REASON_MAX:
        raise IdentityError("신고 사유는 1~500자로 입력해 주세요.", 400, "INVALID_REPORT_REASON")
    share_ref = db.collection(COLLECTION).document(share_id)
    report_id = hashlib.sha256(f"{reporter_id}:game_content:{share_id}".encode("utf-8")).hexdigest()
    report_ref = db.collection(REPORT_COLLECTION).document(report_id)
    audit_ref = core_store.audit_log_doc(db, hashlib.sha256(
        f"game-content-report:{report_id}".encode("utf-8")).hexdigest()[:32])
    now = datetime.now(timezone.utc)

    def submit(transaction):
        share_snap = share_ref.get(transaction=transaction)
        share = share_snap.to_dict() if share_snap.exists else None
        if not share or share.get("status") != "published":
            raise IdentityError("신고할 수 있는 나눔 중인 게임 자료를 찾을 수 없습니다.", 404,
                                "GAME_CONTENT_SHARE_NOT_FOUND")
        if share.get("owner_id") == reporter_id:
            raise IdentityError("본인이 올린 게임 자료는 신고할 수 없습니다. 나눔 철회를 이용해 주세요.",
                                400, "CANNOT_REPORT_OWN_GAME_CONTENT")
        existing_snap = report_ref.get(transaction=transaction)
        existing = existing_snap.to_dict() if existing_snap.exists else None
        if existing:
            if existing.get("reporter_id") != reporter_id or existing.get("share_id") != share_id:
                raise IdentityError("기존 신고 기록을 확인할 수 없습니다.", 409,
                                    "GAME_CONTENT_REPORT_OWNER_MISMATCH")
            return {"id": report_id, "status": existing.get("status"), "already_reported": True}
        transaction.create(report_ref, {
            "id": report_id, "owner_id": reporter_id, "reporter_id": reporter_id,
            "reported_owner_id": share.get("owner_id"), "share_id": share_id,
            "share_type": "game_content", "share_title": share.get("title", ""),
            "game_id": share.get("game_id", ""), "kind": share.get("kind", ""),
            "reason": reason.strip(), "status": "open", "created_at": now, "updated_at": now,
            "reviewed_at": None, "reviewer_uid": None, "review_note": None,
        })
        transaction.create(audit_ref, {
            "actor_id": reporter_id, "action": "game_content_share_report",
            "target_type": "game_content_share", "target_id": share_id,
            "details": {"report_id": report_id}, "created_at": now,
        })
        return {"id": report_id, "status": "open", "already_reported": False}

    return transactional(submit)(db.transaction())


class GameContentShareService:
    def __init__(self, db: Any, bucket: Any = None, *, identity: Any = None,
                 run_transaction: Optional[Callable] = None,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        self.db = db
        self.bucket = bucket
        self.identity = identity
        self._run_transaction = run_transaction
        self._clock = clock

    # ------------------------------------------------------------------ helpers
    def _transactional(self, fn):
        if self._run_transaction is not None:
            return lambda transaction: self._run_transaction(fn)
        if self.identity is not None:
            return self.identity._transactional(fn)
        from google.cloud.firestore import transactional
        return transactional(fn)

    def _transaction(self, fn):
        return self._transactional(fn)(self.db.transaction())

    @staticmethod
    def _teacher(actor: Any) -> str:
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        return actor["id"]

    def _installed_game(self, teacher_id: str, game_id: str) -> Optional[Dict[str, Any]]:
        """The teacher's own active install of this server game, or None."""
        from .server_game_service import _install_id

        def usable(row):
            return (isinstance(row, dict) and row.get("owner_id") == teacher_id
                    and row.get("status") == "installed" and row.get("runtime_type") == "server"
                    and row.get("source_module_id") == game_id)

        snap = self.db.collection(MODULES_COLLECTION).document(_install_id(teacher_id, game_id)).get()
        row = snap.to_dict() if snap.exists else None
        if usable(row):
            return row
        for snap in (self.db.collection(MODULES_COLLECTION).where("owner_id", "==", teacher_id)
                     .limit(200).stream()):
            row = snap.to_dict() or {}
            if usable(row):
                return row
        return None

    def _require_installed(self, teacher_id: str, game_id: str) -> Dict[str, Any]:
        install = self._installed_game(teacher_id, game_id)
        if install is None:
            raise IdentityError("이 게임을 수업에 추가한 교사만 게임 자료 나눔을 이용할 수 있습니다.", 403,
                                "GAME_NOT_INSTALLED")
        return install

    def _sharing_kinds(self, teacher_id: str, game_id: str) -> Set[str]:
        """Kinds this teacher's install of the game may share (approval record via GAME-S2)."""
        install = self._installed_game(teacher_id, game_id)
        if install is None:
            return set()
        kinds = install.get("content_sharing")
        if not isinstance(kinds, list):
            return set()
        return {kind for kind in kinds if isinstance(kind, str) and KIND_RE.fullmatch(kind)}

    def _audit(self, actor_id: str, action: str, share_id: str, details: Dict[str, Any]) -> None:
        try:
            core_store.audit_log_doc(self.db, uuid.uuid4().hex).set({
                "actor_id": actor_id, "action": action, "target_type": "game_content_share",
                "target_id": share_id, "details": details, "created_at": self._clock(),
            })
        except Exception:
            pass

    def _usage_ref(self, teacher_id: str, now: datetime):
        day = now.date().isoformat()
        return self.db.collection(USAGE_COLLECTION).document(
            hashlib.sha256(f"{teacher_id}:{day}".encode("utf-8")).hexdigest()), day

    def _reserve(self, teacher_id: str, field: str, limit: int, message: str, code: str) -> int:
        now = self._clock()
        ref, day = self._usage_ref(teacher_id, now)

        def reserve(transaction):
            snap = ref.get(transaction=transaction)
            row = (snap.to_dict() or {}) if snap.exists else {}
            used = row.get(field, 0)
            if type(used) is not int or used < 0:
                raise IdentityError("게임 자료 사용량 기록이 올바르지 않습니다.", 503, "GAME_CONTENT_USAGE_INVALID")
            if used + 1 > limit:
                raise IdentityError(message, 429, code)
            transaction.set(ref, {**row, "owner_id": teacher_id, "date": day, field: used + 1,
                                  "updated_at": now})
            return used + 1

        return self._transaction(reserve)

    # ------------------------------------------------------------------ body
    def _store_body(self, share_id: str, sha: str, raw: bytes) -> Dict[str, Any]:
        if self.bucket is None:
            raise IdentityError("게임 자료 저장소가 구성되지 않았습니다.", 503, "GAME_CONTENT_STORAGE_UNAVAILABLE")
        path = object_path_for(share_id, sha)
        blob = self.bucket.blob(path)
        try:
            blob.upload_from_string(raw, content_type="application/json", if_generation_match=0)
        except Exception:
            # The same path already holds a body (an identical concurrent publish, or an
            # earlier attempt). It is accepted only after the check below.
            pass
        try:
            blob.reload()
            verified = blob.download_as_bytes(if_generation_match=blob.generation)
        except Exception as error:
            raise IdentityError("게임 자료 저장 검증에 실패했습니다.", 503, "GAME_CONTENT_STORE_FAILED") from error
        if not hmac.compare_digest(hashlib.sha256(verified).hexdigest(), sha):
            raise IdentityError("게임 자료 저장 검증에 실패했습니다.", 503, "GAME_CONTENT_STORE_FAILED")
        generation = blob.generation
        if isinstance(generation, bool) or not isinstance(generation, int) or generation < 1:
            raise IdentityError("게임 자료 저장 검증에 실패했습니다.", 503, "GAME_CONTENT_STORE_FAILED")
        return {"object": path, "generation": generation}

    def _read_body(self, share_id: str, share: Dict[str, Any]) -> Dict[str, Any]:
        broken = IdentityError("게임 자료 본문을 확인하지 못했습니다.", 503, "GAME_CONTENT_BODY_INVALID")
        sha = share.get("content_sha256")
        path = share.get("object")
        if (self.bucket is None or not isinstance(sha, str) or not SHA256_RE.fullmatch(sha)
                or path != object_path_for(share_id, sha)):
            raise broken
        generation = share.get("generation")
        try:
            raw = self.bucket.blob(path).download_as_bytes(if_generation_match=generation)
        except Exception as error:
            raise broken from error
        if len(raw) > MAX_BODY_BYTES or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), sha):
            raise broken
        try:
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as error:
            raise broken from error
        if not isinstance(data, dict):
            raise broken
        return data

    # ------------------------------------------------------------------ publish
    def publish(self, actor: Any, payload: Any) -> Dict[str, Any]:
        teacher_id = self._teacher(actor)
        if not isinstance(payload, dict):
            raise IdentityError("요청 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        if payload.get("rights_confirmed") is not True or payload.get("privacy_reviewed") is not True:
            raise IdentityError("공유 권리와 개인정보가 없음을 각각 확인해야 게시할 수 있습니다.", 400,
                                "SHARE_REVIEW_REQUIRED")
        if any(payload.get(key) is not None for key in REVIEWER_FIELDS):
            raise IdentityError("검토자 확인 정보는 게시자가 입력할 수 없습니다.", 403,
                                "REVIEWER_METADATA_FORBIDDEN")
        game_id = _game_id(payload.get("game_id"))
        kind = _kind(payload.get("kind"))
        install = self._installed_game(teacher_id, game_id)
        if install is None:
            raise IdentityError("이 게임을 수업에 추가한 교사만 게임 자료를 올릴 수 있습니다.", 403, "GAME_NOT_INSTALLED")
        if kind not in self._sharing_kinds(teacher_id, game_id):
            raise IdentityError("이 게임은 이 종류의 자료를 나눌 수 없습니다.", 403,
                                "GAME_CONTENT_SHARING_NOT_ALLOWED")
        title = _text(payload.get("title"), "제목", TITLE_MAX, True)
        description = _text(payload.get("description"), "설명", DESCRIPTION_MAX, False)
        subject = _choice(payload.get("subject"), "교과", SUBJECTS)
        grade_band = _choice(payload.get("grade_band"), "학년군", GRADE_BANDS)
        tags = _tags(payload.get("tags"))
        raw = canonical_body(payload.get("data"))
        sha = hashlib.sha256(raw).hexdigest()
        share_id = share_id_for(teacher_id, game_id, kind, sha)
        ref = self.db.collection(COLLECTION).document(share_id)
        snap = ref.get()
        existing = snap.to_dict() if snap.exists else None
        if existing:
            if existing.get("owner_id") != teacher_id or existing.get("content_sha256") != sha:
                raise IdentityError("게임 자료 소유자를 확인할 수 없습니다.", 409, "GAME_CONTENT_OWNER_MISMATCH")
            status = existing.get("status")
            if status == "published":
                return {"id": share_id, "status": "published", "already_published": True,
                        "revived": False, "content_sha256": sha, "bytes": existing.get("bytes")}
            if status == "hidden":
                raise IdentityError("운영자가 숨긴 자료는 다시 올릴 수 없습니다.", 409, "GAME_CONTENT_SHARE_HIDDEN")
            if status != "withdrawn":
                raise IdentityError("기존 게임 자료 상태를 확인할 수 없습니다.", 409, "GAME_CONTENT_STATE_INVALID")

        published = list(self.db.collection(COLLECTION).where("owner_id", "==", teacher_id)
                         .where("status", "==", "published").limit(MAX_PUBLISHED_PER_TEACHER).stream())
        if len(published) >= MAX_PUBLISHED_PER_TEACHER:
            raise IdentityError(f"나눔 중인 게임 자료는 {MAX_PUBLISHED_PER_TEACHER}개까지입니다. 철회한 뒤 다시 올려 주세요.",
                                429, "GAME_CONTENT_SHARE_LIMIT")
        self._reserve(teacher_id, "publish_count", MAX_PUBLISH_PER_DAY,
                      f"게임 자료는 하루 {MAX_PUBLISH_PER_DAY}개까지 올릴 수 있습니다. 내일 다시 올려 주세요.",
                      "GAME_CONTENT_DAILY_PUBLISH_LIMIT")
        now = self._clock()
        author_name = _author_name(actor.get("name"))
        game_version = install.get("version") if isinstance(install.get("version"), str) else ""
        metadata = {
            "title": title, "description": description, "subject": subject, "grade_band": grade_band,
            "tags": tags, "author_name": author_name, "game_version": game_version[:64],
            "rights_confirmed": True, "privacy_reviewed": True,
            "rights_confirmed_at": now, "privacy_reviewed_at": now,
            "search_blob": search_blob(title, description, subject, grade_band, tags, kind),
        }
        if existing:
            body = self._store_body(share_id, sha, raw)
            if body["object"] != existing.get("object"):
                raise IdentityError("게임 자료 본문 기록이 다릅니다.", 409, "GAME_CONTENT_STATE_INVALID")

            def revive(transaction):
                current_snap = ref.get(transaction=transaction)
                current = current_snap.to_dict() if current_snap.exists else None
                if not current or current.get("owner_id") != teacher_id or current.get("content_sha256") != sha:
                    raise IdentityError("게임 자료 소유자를 확인할 수 없습니다.", 409, "GAME_CONTENT_OWNER_MISMATCH")
                if current.get("status") == "hidden":
                    raise IdentityError("운영자가 숨긴 자료는 다시 올릴 수 없습니다.", 409, "GAME_CONTENT_SHARE_HIDDEN")
                if current.get("status") == "published":
                    return True
                transaction.update(ref, {**metadata, "status": "published", "published_at": now,
                                         "withdrawn_at": None, "updated_at": now,
                                         "generation": body["generation"]})
                return False

            already = self._transaction(revive)
            if not already:
                self._audit(teacher_id, "game_content_share_publish", share_id,
                            {"game_id": game_id, "kind": kind, "revived": True})
            return {"id": share_id, "status": "published", "already_published": already,
                    "revived": not already, "content_sha256": sha, "bytes": len(raw)}

        body = self._store_body(share_id, sha, raw)
        record = {
            "id": share_id, "owner_id": teacher_id, "game_id": game_id, "kind": kind,
            **metadata,
            "bytes": len(raw), "content_sha256": sha,
            "object": body["object"], "generation": body["generation"],
            "status": "published", "published_at": now, "withdrawn_at": None,
            "created_at": now, "updated_at": now, "import_count": 0,
        }
        try:
            ref.create(record)
        except Exception:
            # Firestore create is atomic: an identical concurrent publish won.
            concurrent_snap = ref.get()
            concurrent = concurrent_snap.to_dict() if concurrent_snap.exists else None
            if (concurrent and concurrent.get("owner_id") == teacher_id
                    and concurrent.get("content_sha256") == sha and concurrent.get("status") == "published"):
                return {"id": share_id, "status": "published", "already_published": True,
                        "revived": False, "content_sha256": sha, "bytes": len(raw)}
            raise
        self._audit(teacher_id, "game_content_share_publish", share_id, {"game_id": game_id, "kind": kind})
        return {"id": share_id, "status": "published", "already_published": False, "revived": False,
                "content_sha256": sha, "bytes": len(raw)}

    # ------------------------------------------------------------------ withdraw
    def withdraw(self, actor: Any, payload: Any) -> Dict[str, Any]:
        teacher_id = self._teacher(actor)
        share_id = _share_id((payload or {}).get("id") if isinstance(payload, dict) else None)
        ref = self.db.collection(COLLECTION).document(share_id)
        now = self._clock()

        def change(transaction):
            snap = ref.get(transaction=transaction)
            share = snap.to_dict() if snap.exists else None
            if not share or share.get("owner_id") != teacher_id:
                raise IdentityError("본인이 올린 게임 자료만 철회할 수 있습니다.", 404, "GAME_CONTENT_SHARE_NOT_FOUND")
            status = share.get("status")
            if status != "published":
                # Withdrawn stays withdrawn; hidden stays hidden (an owner cannot turn a
                # moderated item into a withdrawn one and publish it again).
                return status
            transaction.update(ref, {"status": "withdrawn", "withdrawn_at": now, "updated_at": now})
            return "withdrawn"

        status = self._transaction(change)
        self._audit(teacher_id, "game_content_share_withdraw", share_id, {})
        if status == "withdrawn":
            drop_quietly(getattr(self, "cover_drop", None), "game_content", share_id)  # MKCOVER
        return {"id": share_id, "status": status}

    # ------------------------------------------------------------------ read
    def mine(self, actor: Any, query: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        teacher_id = self._teacher(actor)
        game_filter = (query or {}).get("game_id") or ""
        if game_filter:
            game_filter = _game_id(game_filter)
        rows = []
        for snap in (self.db.collection(COLLECTION).where("owner_id", "==", teacher_id)
                     .order_by("published_at", direction="DESCENDING").limit(MINE_LIMIT).stream()):
            share = snap.to_dict() or {}
            if game_filter and share.get("game_id") != game_filter:
                continue
            row = public_row(snap.id, share, teacher_id)
            status = share.get("status") if share.get("status") in STATUSES else "withdrawn"
            row.update({"status": status, "hidden": status == "hidden",
                        "withdrawn_at": _iso(share.get("withdrawn_at")) or None})
            rows.append(row)
        return {"items": rows}

    @staticmethod
    def _encode_cursor(pair) -> str:
        raw = json.dumps([pair[0], pair[1]], separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    @staticmethod
    def _decode_cursor(text: Any):
        bad = IdentityError("페이지 위치를 확인해 주세요.", 400, "INVALID_REQUEST")
        if not text:
            return None
        if not isinstance(text, str) or len(text) > 400:
            raise bad
        try:
            data = json.loads(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise bad
        if (not isinstance(data, list) or len(data) != 2 or not isinstance(data[0], str)
                or len(data[0]) > 64 or not isinstance(data[1], str) or not SHARE_ID_RE.fullmatch(data[1])):
            raise bad
        return (data[0], data[1])

    def _published_batch(self, game_id: str, cursor):
        collection = self.db.collection(COLLECTION)
        base = (collection.where("game_id", "==", game_id).where("status", "==", "published")
                .order_by("published_at", direction="DESCENDING"))
        if hasattr(base, "start_after"):
            base = base.order_by("__name__", direction="DESCENDING")
            if cursor:
                snapshot = collection.document(cursor[1]).get()
                if not snapshot.exists:
                    raise IdentityError("페이지 위치를 확인해 주세요.", 400, "INVALID_REQUEST")
                base = base.start_after(snapshot)
            snaps = list(base.limit(LIST_SCAN_LIMIT).stream())
            rows = [(snap.id, snap.to_dict() or {}) for snap in snaps]
            return rows, len(snaps) == LIST_SCAN_LIMIT
        # In-memory fixture: same newest-first order with the id as tie breaker.
        rows = []
        for snap in base.stream():
            share = snap.to_dict() or {}
            pair = (_iso(share.get("published_at")), snap.id)
            if cursor and not pair < tuple(cursor):
                continue
            rows.append((pair, snap.id, share))
        rows.sort(key=lambda item: item[0], reverse=True)
        return [(ident, share) for _, ident, share in rows[:LIST_SCAN_LIMIT]], len(rows) > LIST_SCAN_LIMIT

    def list(self, actor: Any, query: Dict[str, Any]) -> Dict[str, Any]:
        teacher_id = self._teacher(actor)
        query = query or {}
        game_id = _game_id(query.get("game_id"))
        kind = _kind(query.get("kind")) if query.get("kind") else ""
        needle_raw = query.get("q") or ""
        if not isinstance(needle_raw, str) or len(needle_raw) > 100:
            raise IdentityError("검색어를 확인해 주세요.", 400, "INVALID_REQUEST")
        from .marketplace import normalize_search_text
        needle = normalize_search_text(needle_raw)
        subject = _choice(query.get("subject"), "교과", SUBJECTS)
        grade_band = _choice(query.get("grade_band"), "학년군", GRADE_BANDS)
        cursor = self._decode_cursor(query.get("cursor"))
        self._require_installed(teacher_id, game_id)

        rows, more_batch = self._published_batch(game_id, cursor)
        items, last_pair, stopped_at = [], None, None
        for index, (ident, share) in enumerate(rows):
            last_pair = (_iso(share.get("published_at")), ident)
            if (share.get("status") != "published" or share.get("game_id") != game_id
                    or (kind and share.get("kind") != kind)
                    or (subject and share.get("subject") != subject)
                    or (grade_band and share.get("grade_band") != grade_band)):
                continue
            if needle:
                blob = share.get("search_blob") if isinstance(share.get("search_blob"), str) else ""
                if needle not in blob:
                    continue
            items.append(public_row(ident, share, teacher_id))
            if len(items) >= LIST_PAGE_SIZE:
                stopped_at = index
                break
        more = more_batch or (stopped_at is not None and stopped_at < len(rows) - 1)
        next_cursor = self._encode_cursor(last_pair) if (more and last_pair) else None
        return {"items": items, "next_cursor": next_cursor}

    def get(self, actor: Any, share_id: Any, purpose: Any = "") -> Dict[str, Any]:
        teacher_id = self._teacher(actor)
        share_id = _share_id(share_id)
        if purpose not in ("", None, "view", "import"):
            raise IdentityError("요청 목적을 확인해 주세요.", 400, "INVALID_REQUEST")
        snap = self.db.collection(COLLECTION).document(share_id).get()
        share = snap.to_dict() if snap.exists else None
        if not share:
            raise _not_found()
        is_owner = share.get("owner_id") == teacher_id
        status = share.get("status")
        if not (status == "published" or (status == "withdrawn" and is_owner)):
            raise _not_found()
        game_id = share.get("game_id")
        if not isinstance(game_id, str) or self._installed_game(teacher_id, game_id) is None:
            # A teacher without the game never receives the body (public metadata is in
            # the marketplace search anyway).
            raise IdentityError("이 게임을 수업에 추가한 교사만 게임 자료를 볼 수 있습니다.", 403, "GAME_NOT_INSTALLED")
        from .marketplace_payments import require_marketplace_access
        require_marketplace_access(self.db, teacher_id, "game_content", share_id, share)
        self._reserve(teacher_id, "detail_count", MAX_DETAIL_PER_DAY,
                      f"게임 자료는 하루 {MAX_DETAIL_PER_DAY}번까지 열어 볼 수 있습니다. 내일 다시 이용해 주세요.",
                      "GAME_CONTENT_DAILY_READ_LIMIT")
        data = self._read_body(share_id, share)
        row = public_row(share_id, share, teacher_id)
        row["status"] = status
        if purpose == "import" and status == "published" and not is_owner:
            if self._count_import(teacher_id, share_id):
                row["import_count"] = row["import_count"] + 1
            # MKPOP: the import also counts as a use for the popularity ranking (never blocks).
            MarketplacePopularStore(self.db, self._clock).record_usage(
                "game_content", share_id, teacher_id, "import", now=self._clock())
        row["data"] = data
        return row

    def _count_import(self, teacher_id: str, share_id: str) -> bool:
        """At most one import per teacher, share and day. Returns True when counted."""
        now = self._clock()
        day = now.date().isoformat()
        marker = self.db.collection(IMPORT_COLLECTION).document(
            hashlib.sha256(f"{teacher_id}:{share_id}:{day}".encode("utf-8")).hexdigest())
        ref = self.db.collection(COLLECTION).document(share_id)

        def count(transaction):
            marker_snap = marker.get(transaction=transaction)
            share_snap = ref.get(transaction=transaction)
            if marker_snap.exists or not share_snap.exists:
                return False
            share = share_snap.to_dict() or {}
            if share.get("status") != "published":
                return False
            current = share.get("import_count")
            current = current if type(current) is int and current >= 0 else 0
            transaction.create(marker, {"date": day, "created_at": now})
            transaction.update(ref, {"import_count": current + 1})
            return True

        try:
            return bool(self._transaction(count))
        except IdentityError:
            raise
        except Exception:
            # Counting is a statistic. A failure never blocks the teacher's import.
            _LOG.warning("game_content_import_count_failed")
            return False

    # ------------------------------------------------------------------ report
    def report(self, actor: Any, share_id: Any, payload: Any) -> Dict[str, Any]:
        reporter_id = self._teacher(actor)
        return report_share(self.db, self._transactional, reporter_id, share_id, payload)


# ---------------------------------------------------------------------- HTTP
GET_ACTIONS = {"game-content-shares", "my-game-content-shares", "game-content-share-detail"}
POST_ACTIONS = {"game-content-share-publish", "game-content-share-withdraw", "game-content-share-report"}
PUBLISH_REQUEST_MAX_BYTES = 3 * 1024 * 1024


def dispatch_game_content_share_route(handler, path, *, settings, identity_provider, service_provider):
    """``/api/essay/<action>`` for game content shares. Teacher session required."""
    if not path.startswith("/api/essay/"):
        return False
    action = path.removeprefix("/api/essay/").strip("/")
    is_get = handler.command in {"GET", "HEAD"}
    is_post = handler.command == "POST"
    if not ((is_get and action in GET_ACTIONS) or (is_post and action in POST_ACTIONS)):
        return False
    try:
        if is_post and handler.headers.get("Origin", "") and handler.headers.get("Origin", "") != settings.public_origin:
            handler.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
            return True
        actor = identity_provider().session(handler.cookie_value())
        GameContentShareService._teacher(actor)
        service = service_provider()
        if is_get:
            query = {key: values[0] for key, values in parse_qs(urlsplit(handler.path).query).items() if values}
            if action == "game-content-shares":
                handler.send_json(200, service.list(actor, query))
            elif action == "my-game-content-shares":
                handler.send_json(200, service.mine(actor, query))
            else:
                handler.send_json(200, service.get(actor, query.get("id", ""), query.get("purpose", "")))
            return True
        payload = handler.read_json(max_bytes=PUBLISH_REQUEST_MAX_BYTES if action.endswith("publish") else 16 * 1024)
        if payload is None:
            return True
        if action == "game-content-share-publish":
            handler.send_json(200, service.publish(actor, payload))
        elif action == "game-content-share-withdraw":
            handler.send_json(200, service.withdraw(actor, payload))
        else:
            handler.send_json(200, service.report(actor, payload.get("id") if isinstance(payload, dict) else None,
                                                  payload))
    except IdentityError as error:
        handler.identity_error(error)
    except Exception as error:
        logging.getLogger(__name__).error("game_content_share_request_failed action=%s error_type=%s",
                                          action, type(error).__name__)
        handler.send_json(503, {"error": "게임 자료 나눔을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.",
                                "code": "GAME_CONTENT_SHARE_UNAVAILABLE"})
    return True
