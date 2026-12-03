"""SDK bridge section of the game service, split out as a mixin.

``GameService`` in ``cloud/game_service.py`` inherits ``GameSdkMixin``.
Rule: this module never imports ``cloud.game_service`` (that module imports this one).
"""
from datetime import datetime, timezone

from .identity import IdentityError

from .game_service_shared import (BUILTIN_GAMES, SDK_CHECK_LIMIT, SDK_CONTENT_ID, SDK_COUNT_LIMIT,
                                  SDK_DURATION_LIMIT_MS, SDK_PROGRESS_MIN_GAP_SECONDS,
                                  SDK_PROGRESS_STAGE_MAX, SDK_SCORE_LIMIT, _is_pointer,
                                  _resolve_pointer, _safe_id, _sdk_alias, _sdk_content_scoring,
                                  _sdk_major_value, _sdk_number, _sdk_permission_list, _sdk_utcnow,
                                  _version_state)


class GameSdkMixin:
    """SDK bridge methods of ``GameService``."""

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
