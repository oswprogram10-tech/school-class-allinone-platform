"""Built-in library, status and participation section of the game service, split out as a mixin.

``GameService`` in ``cloud/game_service.py`` inherits ``GameStatusMixin``.
Rule: this module never imports ``cloud.game_service`` (that module imports this one).
"""
from datetime import datetime, timezone
import os

from .identity import IdentityError

from .game_service_shared import (BUILTIN_GAMES, BUILTIN_MARKET_INFO, BUILTIN_PRODUCT_SOURCES,
                                  MERGED_BUILTIN_IDS, REMOVED_ENGINE_GAME_IDS,
                                  REMOVED_ENGINE_GAME_TITLES, TEACHER_GAME_LIBRARY, _is_pointer,
                                  _latest_approved_version, _load_builtin_config,
                                  _module_content_url, _resolve_pointer, _safe_id, _sdk_major_value,
                                  _sdk_permission_list, builtin_market_id, builtin_play_kind)
from . import core_store


class GameStatusMixin:
    """Built-in library, status and participation methods of ``GameService``."""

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

    def builtin_catalog(self, actor, library=None):
        """Every built-in with whether it is in this teacher's console."""
        library = set(self.builtin_library_ids(actor) if library is None else library)
        rows = []
        for game_id, spec in BUILTIN_GAMES.items():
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
        engine_configured = False  # GAME-V15: bundled engines no longer exist in the online image
        server_games_enabled = os.environ.get("THINKGROW_SERVER_GAMES_ENABLED", "0") in {"1", "true", "True"}

        # Combine builtins and installed modules
        games_list = []
        installed_docs = {d.id: d.to_dict() for d in self.db.collection("gameModules").where("owner_id", "==", actor["id"]).stream()}

        config = _load_builtin_config(self.db)
        library = self.builtin_library_ids(actor)
        all_keys = list(library)
        if class_id:
            # A room of a removed engine game that was left open in this class stays visible
            # (close-only card) so the teacher can close it.
            for key in REMOVED_ENGINE_GAME_TITLES:
                room_snap = self.db.collection("gameRooms").document(f"{key}__{class_id}").get()
                if room_snap.exists and (room_snap.to_dict() or {}).get("status") == "running":
                    all_keys.append(key)
        for k in installed_docs:
            if k not in all_keys and k not in BUILTIN_GAMES:
                all_keys.append(k)

        for key in all_keys:
            removed_engine = key in REMOVED_ENGINE_GAME_IDS
            spec = BUILTIN_GAMES.get(key)
            if removed_engine:
                spec = {"id": key, "title": REMOVED_ENGINE_GAME_TITLES[key], "runtime_type": "bundled-engine",
                        "student_path": None, "teacher_path": None, "is_builtin": True}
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
                student_path = (None if removed_engine
                                else self._builtin_student_path(key, running_room, config))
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
                **({"engine_retired": True} if removed_engine else {}),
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
            "builtin_catalog": self.builtin_catalog(actor, library),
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
            mems = core_store.class_membership_collection(self.db).where("student_id", "==", actor["id"]).stream()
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
        for r in rooms:
            data = r.to_dict()
            gid = data.get("game_id")
            if gid in REMOVED_ENGINE_GAME_IDS:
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
