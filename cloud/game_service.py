"""Firestore-backed Realtime Game Rooms, State Sync/Recovery, and Module Lifecycle Service for Phase 5.

Adheres to Cloud Run stateless constraints:
- Single active class per engine (scope locking in Firestore `gameScopes`).
- Game room and participant states persisted in Firestore `gameRooms` for seamless reconnection recovery.
- Cloud Run allows static educational modules and approved catalog installations; rejects arbitrary executables.
- Atomic module installation with previous-version rollback.
"""
from datetime import datetime, timezone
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
from .rate_limiter import check_rate_limit, record_failed_attempt, clear_failed_attempts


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


BUILTIN_GAMES = {
    **{key: {"id": key, "title": title, "runtime_type": "static",
             "student_path": f"/play/{key}/index.html", "teacher_path": None, "is_builtin": True}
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
    "fraction_blitz": {
        "id": "fraction_blitz",
        "title": "분수 연산 스피드 챌린지",
        "runtime_type": "static",
        "student_path": "/games/fraction_blitz/index.html",
        "teacher_path": None,
        "is_builtin": True,
    },
    "word_match": {
        "id": "word_match",
        "title": "교과 핵심 어휘 매칭",
        "runtime_type": "static",
        "student_path": "/games/word_match/index.html",
        "teacher_path": None,
        "is_builtin": True,
    },
}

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
        "can_install": True,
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
        "can_install": True,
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

    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db
        self.settings = getattr(identity_service, "settings", None)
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

    def _verify_class_access(self, actor, class_id, required_role="any", action="read"):
        if not isinstance(actor, dict) or not actor.get("id"):
            raise IdentityError("로그인이 필요합니다.", 401, "AUTH_REQUIRED")

        class_id = _safe_id(class_id, "학급 ID")
        role = actor.get("role")

        if role == "teacher":
            uid = self._teacher_uid(actor)
            try:
                self.identity.authorize_teacher_class(uid, class_id, action, roster=False)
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

    def get_status(self, actor, class_id=None):
        uid = self._teacher_uid(actor)
        if class_id:
            class_id = _safe_id(class_id, "학급 ID")
            self._verify_class_access(actor, class_id, required_role="teacher", action="read")

        # Combine builtins and installed modules
        games_list = []
        installed_docs = {d.id: d.to_dict() for d in self.db.collection("gameModules").where("owner_id", "==", actor["id"]).stream()}

        all_keys = list(BUILTIN_GAMES.keys())
        for k in installed_docs:
            if k not in all_keys:
                all_keys.append(k)

        for key in all_keys:
            spec = BUILTIN_GAMES.get(key)
            installed = installed_docs.get(key)

            title = spec["title"] if spec else (installed.get("name") if installed else key)
            if spec:
                student_path = spec["student_path"]
                teacher_path = spec.get("teacher_path")
            elif installed:
                endpoints = installed.get("endpoints", {})
                student_path = _module_content_url(key, endpoints.get("student") or installed.get("entry_file"))
                teacher_endpoint = endpoints.get("teacher")
                teacher_path = _module_content_url(key, teacher_endpoint) if teacher_endpoint else None
            else:
                student_path = f"/games/{key}/index.html"
                teacher_path = None

            # Check scope
            scope_snap = self.db.collection("gameScopes").document(key).get()
            scope_data = scope_snap.to_dict() if scope_snap.exists else None

            # Check room for this class
            room_data = None
            if class_id:
                room_snap = self.db.collection("gameRooms").document(f"{key}__{class_id}").get()
                room_data = room_snap.to_dict() if room_snap.exists else None

            is_running = bool(room_data and room_data.get("status") == "running")
            scope_matches_class = bool(class_id and scope_data and scope_data.get("class_id") == class_id)
            is_owned = bool(scope_matches_class and scope_data.get("teacher_id") == actor["id"])
            module_status = "built-in" if spec else (installed.get("status", "installed") if installed else "not-installed")
            previous_version = installed.get("previous_version") if installed and module_status == "installed" else None
            has_rollback = False
            if previous_version and previous_version != installed.get("version"):
                backup = self.db.collection("gameModuleBackups").document(f"{key}__{previous_version}").get()
                has_rollback = backup.exists

            games_list.append({
                "id": key,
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
                "engine_configured": bool(os.environ.get("THINKGROW_ENGINE_ORIGIN") and os.environ.get("THINKGROW_ENGINE_BRIDGE_SECRET")),
            })

        return {
            "games": games_list,
            "scopeMode": "single-active-class-per-engine",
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
        for r in rooms:
            data = r.to_dict()
            gid = data.get("game_id")
            spec = BUILTIN_GAMES.get(gid)
            if spec:
                title = spec["title"]
                path = spec["student_path"]
                runtime_type = spec.get("runtime_type", "static")
            else:
                module_snap = self.db.collection("gameModules").document(gid).get()
                module_doc = module_snap.to_dict() if module_snap.exists else {}
                if not module_snap.exists or module_doc.get("status") != "installed":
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
                "mode": "학급 제한",
            })

        return {"games": entries}

    # --------------------------------------------------------------------------
    # Game Room Lifecycle (Teacher)
    # --------------------------------------------------------------------------
    def start_game(self, actor, game_id, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="game")
        game_id = _safe_id(game_id, "게임 ID")

        if game_id not in BUILTIN_GAMES:
            module = self._owned_module(actor, game_id)
            if module.get("status") != "installed":
                raise IdentityError("설치된 게임만 열 수 있습니다.", 409, "MODULE_NOT_INSTALLED")

        from google.cloud.firestore import transactional

        scope_ref = self.db.collection("gameScopes").document(game_id)
        room_ref = self.db.collection("gameRooms").document(f"{game_id}__{class_id}")
        now_iso = datetime.now(timezone.utc).isoformat()
        room_code = self._generate_room_code()

        @transactional
        def _execute_start(transaction):
            scope_snap = scope_ref.get(transaction=transaction)
            room_snap = room_ref.get(transaction=transaction)

            if scope_snap.exists:
                scope_data = scope_snap.to_dict()
                if scope_data.get("class_id") != class_id:
                    raise IdentityError(
                        "다른 학급에서 이미 실행 중인 게임입니다.",
                        409,
                        "SCOPE_CONFLICT"
                    )

            participants = room_snap.to_dict().get("participants", {}) if room_snap.exists else {}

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
                "status": "running",
                "state": {},
                "participants": participants,
                "created_at": now_iso,
                "updated_at": now_iso,
            })

        transaction = self.db.transaction()
        _execute_start(transaction)

        spec = BUILTIN_GAMES.get(game_id, {})
        return {
            "success": True,
            "game_id": game_id,
            "class_id": class_id,
            "room_code": room_code,
            "status": "running",
            "teacherPath": spec.get("teacher_path"),
            "studentPath": spec.get("student_path"),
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
        return {"success": True, "status": "stopped"}

    def release_game(self, actor, game_id, payload):
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        self._verify_class_access(actor, class_id, required_role="teacher", action="game")
        game_id = _safe_id(game_id, "게임 ID")

        scope_ref = self.db.collection("gameScopes").document(game_id)
        scope_snap = scope_ref.get()
        if scope_snap.exists:
            scope_data = scope_snap.to_dict()
            if scope_data.get("teacher_id") != actor["id"]:
                raise IdentityError("담당 교사만 학급 연결을 해제할 수 있습니다.", 403, "RELEASE_DENIED")
            scope_ref.delete()

        room_ref = self.db.collection("gameRooms").document(f"{game_id}__{class_id}")
        if room_ref.get().exists:
            now_iso = datetime.now(timezone.utc).isoformat()
            room_ref.update({"status": "stopped", "updated_at": now_iso})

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
        snap = room_ref.get()
        if not snap.exists:
            raise IdentityError("진행 중인 게임 룸을 찾을 수 없습니다.", 404, "ROOM_NOT_FOUND")

        data = snap.to_dict()
        if data.get("status") != "running":
            raise IdentityError("게임이 종료되었습니다.", 400, "ROOM_STOPPED")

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
        participants[student_id] = {
            "name": student_name,
            "joined_at": participants.get(student_id, {}).get("joined_at") or now_iso,
            "last_seen_at": now_iso,
            "state": participants.get(student_id, {}).get("state") or {},
        }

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
            changes[f"participants.{actor_id}"] = participants[actor_id]
        else:
            changes["state"] = state
        room_ref.update(changes)

        return {
            "success": True,
            "state": state,
            "participants": participants,
            "status": data.get("status"),
        }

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
                "requires_operator_approval": item["requires_operator_approval"],
                "persists_data": item["persists_data"],
                "transports": item["transports"],
                "endpoints": item["endpoints"],
            })
        return catalog

    def inspect_package(self, payload_or_bytes):
        reasons = []
        warnings = []
        manifest_data = None
        source_bytes = None

        if isinstance(payload_or_bytes, (bytes, bytearray)):
            source_bytes = payload_or_bytes
        elif isinstance(payload_or_bytes, dict):
            if "catalog_id" in payload_or_bytes:
                cid = payload_or_bytes["catalog_id"]
                item = next((c for c in APPROVED_CATALOG if c["id"] == cid), None)
                if not item:
                    raise IdentityError("카탈로그 항목을 찾을 수 없습니다.", 404, "CATALOG_NOT_FOUND")
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w") as zf:
                    for fn, fc in item["package_files"].items():
                        zf.writestr(fn, fc)
                source_bytes = buf.getvalue()
            elif "package_base64" in payload_or_bytes:
                import base64
                try:
                    source_bytes = base64.b64decode(payload_or_bytes["package_base64"])
                except Exception:
                    raise IdentityError("올바른 Base64 패키지가 아닙니다.", 400, "INVALID_PACKAGE")
            else:
                raise IdentityError("올바른 패키지 데이터 또는 catalog_id가 필요합니다.", 400, "INVALID_REQUEST")
        else:
            raise IdentityError("지원하지 않는 패키지 형식입니다.", 400, "INVALID_REQUEST")

        if len(source_bytes) > 50 * 1024 * 1024:
            raise IdentityError("패키지 용량이 최대 허용치(50MB)를 초과했습니다.", 413, "PACKAGE_TOO_LARGE")

        total_unpacked_size = 0
        file_count = 0

        try:
            with zipfile.ZipFile(io.BytesIO(source_bytes)) as zf:
                infolist = zf.infolist()
                if len(infolist) > 1000:
                    raise IdentityError("파일 개수(1,000개)를 초과했습니다.", 400, "FILE_COUNT_EXCEEDED")

                for info in infolist:
                    norm_path = info.filename.replace("\\", "/").rstrip("/")
                    if not norm_path:
                        continue

                    # Zip-Slip defense
                    parts = norm_path.split("/")
                    if any(p in {".", ".."} or ":" in p for p in parts):
                        raise IdentityError(f"경로 순회 문자가 감지되었습니다: {norm_path}", 400, "ZIP_SLIP_DETECTED")

                    for p in parts:
                        base = p.split(".")[0].lower()
                        if base in WINDOWS_DEVICE_NAMES:
                            raise IdentityError(f"예약 파일명입니다: {p}", 400, "RESERVED_DEVICE_NAME")

                    if info.is_dir():
                        continue

                    file_count += 1
                    total_unpacked_size += info.file_size
                    if total_unpacked_size > 200 * 1024 * 1024:
                        raise IdentityError("압축 해제 용량이 200MB를 초과했습니다.", 400, "UNPACKED_SIZE_EXCEEDED")

                    # Check forbidden extension
                    suffix = "." + norm_path.split(".")[-1].lower() if "." in norm_path else ""
                    if suffix in PROHIBITED_EXTENSIONS:
                        reasons.append(f"금지된 실행 파일 확장자입니다: {norm_path}")

                    if norm_path == "manifest.json":
                        try:
                            manifest_data = json.loads(zf.read(info).decode("utf-8"))
                        except Exception:
                            reasons.append("manifest.json 파일 형식이 올바르지 않습니다.")

        except zipfile.BadZipFile:
            raise IdentityError("손상되었거나 유효하지 않은 ZIP 아카이브입니다.", 400, "BAD_ZIP_FILE")

        if not manifest_data:
            reasons.append("manifest.json 파일이 누락되었습니다.")

        is_valid = len(reasons) == 0
        sha256_hash = hashlib.sha256(source_bytes).hexdigest()

        return {
            "valid": is_valid,
            "reasons": reasons,
            "warnings": warnings,
            "file_count": file_count,
            "unpacked_size": total_unpacked_size,
            "sha256": sha256_hash,
            "manifest": manifest_data,
            "_source_bytes": source_bytes,
        }

    def install_module(self, actor, payload):
        self._teacher_uid(actor)
        inspection = self.inspect_package(payload)
        if not inspection.get("valid"):
            err_msg = inspection["reasons"][0] if inspection.get("reasons") else "패키지 검사 실패"
            raise IdentityError(err_msg, 400, "PACKAGE_INSPECTION_FAILED")

        manifest = inspection["manifest"]
        module_id = _safe_id(manifest.get("id"), "모듈 ID")
        if module_id in BUILTIN_GAMES:
            raise IdentityError("내장 게임 ID는 교체할 수 없습니다.", 400, "BUILTIN_CANNOT_BE_REPLACED")
        self._owned_module(actor, module_id, required=False)

        # In cloud mode, only static modules are permitted
        runtime_type = manifest.get("runtime", {}).get("type", "static")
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
        entry_file = str(manifest.get("runtime", {}).get("entry_file") or "index.html")
        entry_file = entry_file.replace("\\", "/").lstrip("/")
        entry_parts = entry_file.split("/")
        if not entry_file or any(part in {"", ".", ".."} or ":" in part for part in entry_parts):
            raise IdentityError("모듈 시작 파일 경로가 올바르지 않습니다.", 400, "INVALID_ENTRY_FILE")

        if not self.bucket or not source_bytes:
            raise IdentityError("모듈 파일 스토리지가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")

        module_ref = self.db.collection("gameModules").document(module_id)
        version_prefix = f"game-modules/{module_id}/versions/{version}/{package_hash}/"
        staged_names = []
        try:
            with zipfile.ZipFile(io.BytesIO(source_bytes)) as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    norm_path = info.filename.replace("\\", "/").lstrip("/")
                    file_bytes = zf.read(info)
                    content_type = mimetypes.guess_type(norm_path)[0] or "application/octet-stream"
                    self.bucket.blob(version_prefix + norm_path).upload_from_string(
                        file_bytes, content_type=content_type
                    )
                    staged_names.append(norm_path)

            if entry_file not in staged_names:
                raise IdentityError("모듈 시작 파일이 패키지에 없습니다.", 400, "ENTRY_FILE_MISSING")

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

        now_iso = datetime.now(timezone.utc).isoformat()

        doc_data = {
            "id": module_id,
            "owner_id": actor["id"],
            "name": manifest.get("name", module_id),
            "version": version,
            "author": manifest.get("author", ""),
            "category": manifest.get("category", "학습 게임"),
            "description": manifest.get("description", ""),
            "runtime_type": runtime_type,
            "entry_file": entry_file,
            "endpoints": manifest.get("endpoints", {}),
            "transports": manifest.get("transports", ["http"]),
            "permissions": manifest.get("permissions", {}),
            "is_builtin": False,
            "status": "installed",
            "package_hash": package_hash,
            "storage_layout": "versioned",
            "installed_at": now_iso,
        }
        audit_ref = self.db.collection("auditLogs").document(uuid.uuid4().hex)

        from google.cloud.firestore import transactional

        @transactional
        def _switch_active_version(transaction):
            current_snap = module_ref.get(transaction=transaction)
            current_doc = current_snap.to_dict() if current_snap.exists else None
            if current_doc and current_doc.get("owner_id") != actor["id"]:
                raise IdentityError("다른 계정의 모듈은 교체할 수 없습니다.", 403, "MODULE_OWNER_REQUIRED")
            old_version = current_doc.get("version") if current_doc else None
            old_hash = current_doc.get("package_hash") if current_doc else None
            old_backup_ref = None
            old_backup_snap = None
            if current_doc and old_version:
                if old_version == version and old_hash != package_hash:
                    raise IdentityError("같은 모듈 버전에 다른 파일을 덮어쓸 수 없습니다.", 409, "MODULE_VERSION_CONFLICT")
                old_backup_ref = self.db.collection("gameModuleBackups").document(f"{module_id}__{old_version}")
                old_backup_snap = old_backup_ref.get(transaction=transaction)
                if old_backup_snap.exists:
                    backed_up_hash = (old_backup_snap.to_dict() or {}).get("package_hash")
                    if backed_up_hash != old_hash:
                        raise IdentityError("기존 모듈 버전 기록과 충돌합니다.", 409, "MODULE_VERSION_CONFLICT")

            if current_doc and old_version and old_version != version and not old_backup_snap.exists:
                transaction.set(old_backup_ref, {**current_doc, "backed_up_at": now_iso})
            doc_data["previous_version"] = old_version
            transaction.set(module_ref, doc_data)
            transaction.set(audit_ref, {
                "actor_id": actor["id"],
                "action": "game_module_install",
                "target_type": "game_module",
                "target_id": module_id,
                "details": {"version": version, "hash": package_hash},
                "created_at": now_iso,
            })

        _switch_active_version(self.db.transaction())

        return {
            "success": True,
            "module_id": module_id,
            "version": doc_data["version"],
            "status": "installed",
        }

    def serve_module_content(self, game_id, subpath):
        game_id = _safe_id(game_id, "모듈 ID")
        clean_path = unquote(subpath).replace("\\", "/").lstrip("/")
        parts = clean_path.split("/")
        if any(p in {".", ".."} or ":" in p for p in parts):
            raise IdentityError("유효하지 않은 파일 경로입니다.", 400, "INVALID_PATH")

        if not self.bucket:
            raise IdentityError("스토리지 서비스가 준비되지 않았습니다.", 503, "STORAGE_UNAVAILABLE")
        module_snap = self.db.collection("gameModules").document(game_id).get()
        if not module_snap.exists or (module_snap.to_dict() or {}).get("status") != "installed":
            raise IdentityError("설치된 모듈을 찾을 수 없습니다.", 404, "MODULE_NOT_FOUND")
        module_doc = module_snap.to_dict() or {}
        blob = self.bucket.blob(_module_storage_prefix(game_id, module_doc) + clean_path)
        if not blob.exists():
            raise IdentityError("요청한 모듈 파일을 찾을 수 없습니다.", 404, "FILE_NOT_FOUND")

        data = blob.download_as_bytes()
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
        self._owned_module(actor, game_id)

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

        _switch_rollback_pointer(self.db.transaction())

        return {
            "success": True,
            "module_id": game_id,
            "restored_version": target_version,
            "status": "installed",
        }

    def uninstall_module(self, actor, game_id, payload):
        self._teacher_uid(actor)
        game_id = _safe_id(game_id, "모듈 ID")

        if game_id in BUILTIN_GAMES:
            raise IdentityError("기본 내장 게임은 제거할 수 없습니다.", 400, "BUILTIN_CANNOT_BE_UNINSTALLED")
        self._owned_module(actor, game_id)

        # Stop and release any scope
        scope_ref = self.db.collection("gameScopes").document(game_id)
        if scope_ref.get().exists:
            scope_ref.delete()

        # Delete module metadata
        module_ref = self.db.collection("gameModules").document(game_id)
        if not module_ref.get().exists:
            raise IdentityError("설치된 모듈을 찾을 수 없습니다.", 404, "MODULE_NOT_FOUND")

        keep_data = bool(payload.get("keep_data", True))
        if keep_data:
            module_ref.update({"status": "uninstalled", "uninstalled_at": datetime.now(timezone.utc).isoformat()})
        else:
            module_ref.delete()
            if self.bucket:
                prefix = f"game-modules/{game_id}/"
                for b in list(self.bucket.list_blobs(prefix=prefix)):
                    b.delete()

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
