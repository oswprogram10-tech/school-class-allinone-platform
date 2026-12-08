"""Game room lifecycle and realtime room state section of the game service, split out as a mixin.

``GameService`` in ``cloud/game_service.py`` inherits ``GameRoomsMixin``.
Rule: this module never imports ``cloud.game_service`` (that module imports this one).
"""
from datetime import datetime, timezone
import secrets

from .identity import IdentityError
from .rate_limiter import check_rate_limit, record_failed_attempt, clear_failed_attempts

from .game_service_shared import (BUILTIN_GAMES, BUILTIN_PRODUCT_SOURCES, GAME_REVOKED_MESSAGE,
                                  REMOVED_ENGINE_GAME_IDS, SDK_CONTENT_ID, _builtin_product_module,
                                  _builtin_product_unavailable, _clear_room_cache,
                                  _engine_game_retired, _is_pointer, _module_content_url,
                                  _resolve_pointer, _safe_id, _timing_safe_match, _version_state)


class GameRoomsMixin:
    """Room lifecycle and realtime room state methods of ``GameService``."""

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
        if game_id in REMOVED_ENGINE_GAME_IDS:
            raise _engine_game_retired()
        self._require_builtin_in_library(actor, game_id)

        if game_id not in BUILTIN_GAMES:
            module = self._owned_module(actor, game_id)
            if module.get("status") != "installed":
                raise IdentityError("수업에 추가된 게임만 열 수 있습니다.", 409, "MODULE_NOT_INSTALLED")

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
                    raise IdentityError("수업에 추가된 게임만 열 수 있습니다.", 409, "MODULE_NOT_INSTALLED")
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
