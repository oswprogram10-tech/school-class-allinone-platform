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
from .game_service_installs import GameInstallsMixin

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
from . import core_store


class GameService(GameStatusMixin, GameReportMixin, GameRoomsMixin, GameSdkMixin, GamePackagesMixin,
                  GameSharesMixin, GameSubmissionsMixin, GameInstallsMixin):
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
            mem_doc = core_store.class_membership_doc(self.db, f"{class_id}__{student_id}").get()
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
