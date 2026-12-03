"""Firestore-backed Realtime Game Rooms, State Sync/Recovery, and Module Lifecycle Service for Phase 5.

Adheres to Cloud Run stateless constraints:
- Each class has an independent room.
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
from .game_service_status import GameStatusMixin
from .game_service_report import GameReportMixin
from .game_service_rooms import GameRoomsMixin
from .game_service_sdk import GameSdkMixin
from .game_service_packages import GamePackagesMixin
from .game_service_shares import GameSharesMixin
from .game_service_submissions import GameSubmissionsMixin

from .game_service_shared import (APPROVED_CATALOG, AdminReviewer, BUILTIN_GAMES,
                                  BUILTIN_MARKET_INFO, BUILTIN_MARKET_PREFIX,
                                  BUILTIN_MARKET_PUBLISHED_AT, BUILTIN_PRODUCT_CONFIG_COLLECTION,
                                  BUILTIN_PRODUCT_CONFIG_DOC, BUILTIN_PRODUCT_SOURCES,
                                  BUILTIN_PRODUCT_UNAVAILABLE_MESSAGE,
                                  DEFAULT_GAME_DAILY_DOWNLOAD_QUOTA_BYTES,
                                  DEFAULT_GAME_STORAGE_QUOTA_BYTES, ENGINE_GAME_RETIRED_MESSAGE,
                                  GAME_CONTENT_GRANTS, GAME_CONTENT_GRANT_SECONDS,
                                  GAME_DAILY_DOWNLOAD_QUOTA_ENV, GAME_PACKAGE_REVIEWER_ENV,
                                  GAME_PRODUCTS, GAME_REVOKED_MESSAGE,
                                  GAME_ROOM_REOPEN_REQUIRED_MESSAGE, GAME_SHARE_REPORTS,
                                  GAME_STORAGE_QUOTA_ENV, GAME_USAGE_DAILY, GAME_VERSIONS,
                                  MERGED_BUILTIN_IDS, PLACEHOLDER_CATALOG_REASON, POINTER_CACHE_MAX,
                                  POINTER_CACHE_SECONDS, PRODUCT_POINTER_LAYOUT,
                                  PROHIBITED_EXTENSIONS, REMOVED_ENGINE_GAME_IDS,
                                  REMOVED_ENGINE_GAME_TITLES, ROOM_LIVE_CACHE_MAX,
                                  ROOM_LIVE_CACHE_SECONDS, SDK_CHECK_LIMIT, SDK_CONTENT_ID,
                                  SDK_COUNT_LIMIT, SDK_DURATION_LIMIT_MS, SDK_PERMISSION_NAMES,
                                  SDK_PROGRESS_MIN_GAP_SECONDS, SDK_PROGRESS_STAGE_MAX,
                                  SDK_SCORE_LIMIT, SHARED_GAME_MAX_MANIFEST_BYTES,
                                  SHARED_GAME_MAX_PACKAGE_BYTES, SHARED_GAME_MAX_PREVIEW_FILES,
                                  SHARED_GAME_PREVIEW_BYTES, SHARED_GAME_TERMS_VERSION,
                                  SUBMISSION_MAX_REASON_CHARS, SUBMISSION_MAX_REQUEST_BYTES,
                                  SUBMISSION_TERMS_VERSION, TEACHER_GAME_LIBRARY,
                                  VERIFIED_CONTENT_SESSION_STATUSES, WINDOWS_DEVICE_NAMES,
                                  _CONTENT_HASH_RE, _GAME_FAILED_ATTEMPTS, _GAME_LOCK,
                                  _GRANT_TOKEN_RE, _MODULE_WRITES, _VERSION_RE,
                                  _builtin_product_module, _builtin_product_unavailable,
                                  _clear_pointer_cache, _clear_room_cache, _engine_game_retired,
                                  _extract_package_files, _game_report_label, _grant_doc_id,
                                  _install_id, _is_pointer, _latest_approved_version,
                                  _latest_product_version_id, _load_builtin_config,
                                  _manifest_runtime, _module_content_url, _module_grant_url,
                                  _module_storage_prefix, _parse_content_grant_path, _pointer_cache,
                                  _pointer_cached, _pointer_lock, _product_id, _report_earlier,
                                  _report_iso, _report_later, _report_sort_key,
                                  _require_no_inline_script, _resolve_pointer, _room_live,
                                  _room_live_cache, _room_live_lock, _safe_id, _sdk_alias,
                                  _sdk_content_scoring, _sdk_major_value, _sdk_number,
                                  _sdk_permission_list, _sdk_utcnow, _share_endpoints, _share_path,
                                  _share_permissions, _share_text, _share_transports,
                                  _shared_game_id, _shared_install_id, _timing_safe_match,
                                  _version_doc_id, _version_state, builtin_game_from_market_id,
                                  builtin_market_id, builtin_play_kind)


class GameService(GameStatusMixin, GameReportMixin, GameRoomsMixin, GameSdkMixin, GamePackagesMixin,
                  GameSharesMixin, GameSubmissionsMixin):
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
