"""Versioned problem snapshots and server-graded classroom game sessions.

Question keys remain in Firestore and never cross the student projection. This
service deliberately reuses the existing assessment validator/grader and game
room authorization rather than trusting a browser score or question payload.
"""
from __future__ import annotations

from datetime import datetime, timezone
import copy
import hashlib
import json
import re
import uuid

from .identity import IdentityError
from .game_service import _clear_room_cache
from .assessment_data import student_problem
from .question_types import QuestionValidationError, auto_grade_answer, validate_question_config
from . import core_store


AUTOGRADED_TYPES = (
    "true_false", "multiple_choice", "matching", "ordering", "short_answer", "fill_in_blank",
)
CONTENT_GAME_ID = "question-quiz"
# One question game, two modes chosen when the room opens.
MODES = {
    "quiz": {"title": "개인전", "summary": "학생마다 점수와 진행을 따로 기록합니다."},
    "class_goal": {"title": "학급 공동 목표", "summary": "한 학생이 한 문항당 1회씩 학급 목표에 기여합니다."},
}
# "class-goal" was a separate game before the two were merged. Rooms and records
# that already carry that id keep working; new rooms always use CONTENT_GAME_ID.
LEGACY_GAME_MODES = {"class-goal": "class_goal"}
GAME_MODES = {
    CONTENT_GAME_ID: {"mode": "quiz", "title": "공통 문항 퀴즈"},
    "class-goal": {"mode": "class_goal", "title": "학급 공동 목표"},
}
MAX_QUESTIONS = 30
MAX_ATTEMPTS = 3
ATTACHMENT_UNSUPPORTED = ("첨부 자료가 있는 문항은 게임 화면에 표시할 수 없습니다. "
                          "첨부를 제거하거나 첨부가 없는 문항을 선택해 주세요.")


def _safe_id(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value.strip()):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value.strip()


def _digest(*parts):
    return hashlib.sha256(":".join(str(part) for part in parts).encode("utf-8")).hexdigest()


def _now():
    return datetime.now(timezone.utc).isoformat()


class GameContentService:
    """Teacher-authorized immutable content sets and two classroom game modes."""

    def __init__(self, identity, assessment, games):
        self.identity = identity
        self.assessment = assessment
        self.games = games
        self.db = identity.db

    def capabilities(self):
        return {
            "game_id": CONTENT_GAME_ID,
            "modes": {
                mode: {"title": spec["title"], "summary": spec["summary"],
                       "question_types": list(AUTOGRADED_TYPES), "essay": False}
                for mode, spec in MODES.items()
            },
            "unsupported": {"essay": "서술형은 자동 정오 보상 대상으로 사용하지 않습니다."},
            "scoring": "서버 채점 결과만 반영하며 공식 성적이나 학급 경제와 연결하지 않습니다.",
        }

    def _teacher_class(self, actor, class_id, subject=None):
        teacher_id = self.assessment._teacher(actor)
        uid = self.assessment._teacher_uid(actor)
        self.identity.authorize_teacher_class(uid, class_id, action="game", subject=subject)
        return teacher_id

    def library(self, actor, class_id):
        class_id = _safe_id(class_id, "학급 ID")
        self._teacher_class(actor, class_id)
        rows = []
        for problem in self.assessment.list_problems(actor):
            q_type = problem.get("question_type", "essay")
            supported = q_type in AUTOGRADED_TYPES
            if supported and problem.get("attachments"):
                supported = False
                reason = ATTACHMENT_UNSUPPORTED
            elif supported:
                reason = None
            else:
                reason = self.capabilities()["unsupported"].get(q_type, "지원하지 않는 문항 유형입니다.")
            try:
                self.identity.authorize_teacher_class(
                    self.assessment._teacher_uid(actor), class_id, action="game",
                    subject=problem.get("subject"),
                )
            except IdentityError:
                continue
            rows.append({
                "id": problem["id"], "title": problem.get("title", ""),
                "subject": problem.get("subject", ""), "grade": problem.get("grade", ""),
                "version": int(problem.get("version", 1)), "question_type": q_type,
                "eligible": supported, "reason": reason,
                "attachment_count": len(problem.get("attachments") or []),
            })
        return {"problems": rows, "capabilities": self.capabilities()}

    def create_set(self, actor, payload):
        if not isinstance(payload, dict) or set(payload) - {"class_id", "title", "problem_ids"}:
            raise IdentityError("문항 세트 입력을 확인해 주세요.", 400, "INVALID_REQUEST")
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        title = payload.get("title")
        problem_ids = payload.get("problem_ids")
        if not isinstance(title, str) or not title.strip() or len(title.strip()) > 100:
            raise IdentityError("문항 세트 이름은 1~100자로 입력해 주세요.", 400, "INVALID_REQUEST")
        if (not isinstance(problem_ids, list) or not 1 <= len(problem_ids) <= MAX_QUESTIONS
                or any(not isinstance(pid, str) or not pid for pid in problem_ids)
                or len(set(problem_ids)) != len(problem_ids)):
            raise IdentityError(f"문항은 중복 없이 1~{MAX_QUESTIONS}개 선택해 주세요.", 400, "INVALID_REQUEST")

        teacher_id = self._teacher_class(actor, class_id)
        owned = {problem["id"]: problem for problem in self.assessment.list_problems(actor)}
        if any(problem_id not in owned for problem_id in problem_ids):
            raise IdentityError("본인이 작성한 사용 가능한 문항만 선택할 수 있습니다.", 403, "PROBLEM_ACCESS_DENIED")

        snapshots = []
        for position, problem_id in enumerate(problem_ids):
            source = owned[problem_id]
            q_type = source.get("question_type", "essay")
            if q_type not in AUTOGRADED_TYPES:
                raise IdentityError("서술형 또는 지원하지 않는 문항은 게임 자동 채점 세트에 넣을 수 없습니다.", 409, "QUESTION_TYPE_UNSUPPORTED")
            if source.get("attachments"):
                raise IdentityError(ATTACHMENT_UNSUPPORTED, 409, "QUESTION_ATTACHMENT_UNSUPPORTED")
            self.identity.authorize_teacher_class(
                self.assessment._teacher_uid(actor), class_id, action="game", subject=source.get("subject"),
            )
            if source.get("learning"):
                self.assessment._require_learning_review(source, teacher_id)
            try:
                clean_config = validate_question_config(q_type, source.get("question_config"), source.get("body", ""))
            except QuestionValidationError as error:
                raise IdentityError(str(error), 409, "QUESTION_INVALID") from None
            snapshots.append({
                "position": position, "source_problem_id": problem_id,
                "source_version": int(source.get("version", 1)), "title": source.get("title", ""),
                "subject": source.get("subject", ""), "grade": source.get("grade", ""),
                "unit": source.get("unit", ""), "body": source.get("body", ""),
                "hint": source.get("hint", "") if source.get("show_hint", True) else "",
                "show_hint": source.get("show_hint", True) is True,
                "question_type": q_type, "question_config": clean_config,
            })
        set_id = uuid.uuid4().hex
        now = _now()
        document = {
            "id": set_id, "owner_id": teacher_id, "class_id": class_id,
            "title": title.strip(), "version": 1, "immutable": True,
            "items": snapshots, "question_count": len(snapshots),
            "subjects": sorted({item["subject"] for item in snapshots}),
            "source_versions": [{"problem_id": item["source_problem_id"], "version": item["source_version"]}
                                for item in snapshots],
            "created_at": now, "updated_at": now,
        }
        set_ref = self.db.collection("gameContentSets").document(set_id)
        audit_ref = core_store.audit_log_doc(self.db, uuid.uuid4().hex)
        transaction = self.db.transaction()

        @self.identity._transactional
        def persist(tx):
            tx.create(set_ref, document)
            tx.create(audit_ref, {
            "actor_id": teacher_id, "action": "create_game_content_set", "target_type": "game_content_set",
            "target_id": set_id, "details": {"class_id": class_id, "question_count": len(snapshots)},
            "created_at": now,
            })
        persist(transaction)
        return self._set_summary(document)

    @staticmethod
    def _set_summary(document):
        return {key: document.get(key) for key in
                ("id", "class_id", "title", "version", "question_count", "subjects", "created_at", "immutable")}

    def list_sets(self, actor, class_id):
        class_id = _safe_id(class_id, "학급 ID")
        teacher_id = self._teacher_class(actor, class_id)
        rows = []
        for snap in self.db.collection("gameContentSets").where("class_id", "==", class_id).stream():
            row = snap.to_dict() or {}
            if row.get("owner_id") == teacher_id:
                rows.append(self._set_summary({**row, "id": snap.id}))
        return sorted(rows, key=lambda row: str(row.get("created_at") or ""), reverse=True)

    def start(self, actor, payload):
        if not isinstance(payload, dict) or set(payload) - {"class_id", "set_id", "game_id", "mode", "goal_target"}:
            raise IdentityError("게임 시작 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        set_id = _safe_id(payload.get("set_id"), "문항 세트 ID")
        requested_game = _safe_id(payload.get("game_id", CONTENT_GAME_ID), "게임 ID")
        if requested_game != CONTENT_GAME_ID and requested_game not in LEGACY_GAME_MODES:
            raise IdentityError("지원하지 않는 문항 게임입니다.", 400, "GAME_MODE_UNSUPPORTED")
        # Older clients sent the mode as a separate game id ("class-goal").
        mode = payload.get("mode", LEGACY_GAME_MODES.get(requested_game, "quiz"))
        if not isinstance(mode, str) or mode not in MODES or (requested_game in LEGACY_GAME_MODES and mode != LEGACY_GAME_MODES[requested_game]):
            raise IdentityError("지원하지 않는 문항 게임 모드입니다.", 400, "GAME_MODE_UNSUPPORTED")
        game_id = CONTENT_GAME_ID
        class_goal = mode == "class_goal"
        teacher_id = self._teacher_class(actor, class_id)
        if hasattr(self.games, "builtin_in_library") and not self.games.builtin_in_library(actor, game_id):
            raise IdentityError("마켓플레이스에서 이 게임을 게임 관제실에 담은 뒤 수업을 열 수 있습니다.",
                                409, "BUILTIN_NOT_IN_LIBRARY")
        set_ref = self.db.collection("gameContentSets").document(set_id)
        set_snap = set_ref.get()
        content_set = set_snap.to_dict() if set_snap.exists else None
        if not content_set or content_set.get("owner_id") != teacher_id or content_set.get("class_id") != class_id:
            raise IdentityError("이 학급에서 사용할 수 있는 문항 세트를 찾을 수 없습니다.", 404, "CONTENT_SET_NOT_FOUND")
        target = payload.get("goal_target", len(content_set.get("items", [])))
        if type(target) is not int or not 1 <= target <= 10000:
            raise IdentityError("학급 목표는 1~10000 사이의 정수여야 합니다.", 400, "INVALID_REQUEST")
        roster = list(self.db.collection("classMemberships").where("class_id", "==", class_id).stream())
        roster_size = sum(1 for member in roster if (member.to_dict() or {}).get("active") is True)
        if class_goal and target > max(1, roster_size) * len(content_set.get("items", [])):
            raise IdentityError("목표가 가능한 총 기여 수보다 큽니다. 모든 학생이 문항별 1회씩 기여할 수 있는 범위로 설정해 주세요.", 400, "GOAL_TARGET_UNREACHABLE")

        scope_ref = self.db.collection("gameScopes").document(f"{game_id}__{class_id}")
        room_ref = self.db.collection("gameRooms").document(f"{game_id}__{class_id}")
        session_id = uuid.uuid4().hex
        session_ref = self.db.collection("gameContentSessions").document(session_id)
        now = _now()
        room_code = self.games._generate_room_code()
        transaction = self.db.transaction()

        @self.identity._transactional
        def persist(tx):
            room_snap = room_ref.get(transaction=tx)
            old_session_id = (room_snap.to_dict() or {}).get("content_session_id") if room_snap.exists else None
            old_session_ref = self.db.collection("gameContentSessions").document(old_session_id) if old_session_id else None
            old_session = old_session_ref.get(transaction=tx) if old_session_ref else None
            if old_session_ref and old_session and old_session.exists:
                tx.update(old_session_ref, {"status": "stopped", "ended_at": now, "updated_at": now})
            tx.set(scope_ref, {"game_id": game_id, "class_id": class_id, "teacher_id": teacher_id, "updated_at": now})
            tx.set(session_ref, {
                "id": session_id, "set_id": set_id, "owner_id": teacher_id, "class_id": class_id,
                "game_id": game_id, "mode": mode, "status": "running",
                "goal_target": target if class_goal else None, "team_progress": 0,
                "question_count": len(content_set["items"]), "created_at": now, "updated_at": now,
            })
            tx.set(room_ref, {
                "game_id": game_id, "class_id": class_id, "teacher_id": teacher_id,
                "room_code": room_code, "status": "running", "state": {}, "participants": {},
                "content_session_id": session_id, "content_mode": mode, "created_at": now, "updated_at": now,
            })

        try:
            persist(transaction)
        finally:
            _clear_room_cache(f"{game_id}__{class_id}")
        return {"success": True, "game_id": game_id, "class_id": class_id,
                "session_id": session_id, "room_code": room_code, "status": "running",
                "mode": mode, "goal_target": target if class_goal else None}

    def stop(self, actor, payload):
        if not isinstance(payload, dict) or set(payload) != {"class_id", "game_id"}:
            raise IdentityError("게임 종료 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        game_id = _safe_id(payload.get("game_id"), "게임 ID")
        if game_id not in GAME_MODES:
            raise IdentityError("지원하지 않는 문항 게임입니다.", 400, "GAME_MODE_UNSUPPORTED")
        self._teacher_class(actor, class_id)
        return self.games.stop_game(actor, game_id, {"class_id": class_id})

    def _active_session(self, actor, game_id, class_id, allow_closed=False):
        if actor.get("role") != "student":
            raise IdentityError("학생 계정으로 참여해 주세요.", 403, "STUDENT_REQUIRED")
        if game_id not in GAME_MODES:
            raise IdentityError("지원하지 않는 문항 게임입니다.", 404, "GAME_NOT_FOUND")
        self.identity.authorize_student_class(actor["id"], class_id)
        room_ref = self.db.collection("gameRooms").document(f"{game_id}__{class_id}")
        room_snap = room_ref.get()
        room = room_snap.to_dict() if room_snap.exists else None
        if not room or (room.get("status") != "running" and not allow_closed):
            raise IdentityError("진행 중인 게임 방이 없습니다.", 409, "ROOM_STOPPED")
        if actor["id"] not in (room.get("participants") or {}):
            raise IdentityError("게임 QR과 방 코드로 먼저 입장해 주세요.", 403, "GAME_JOIN_REQUIRED")
        session_id = room.get("content_session_id")
        session_ref = self.db.collection("gameContentSessions").document(str(session_id or ""))
        session_snap = session_ref.get()
        session = session_snap.to_dict() if session_snap.exists else None
        allowed_session_states = {"running", "completed", "stopped", "ended"} if allow_closed else {"running"}
        if not session or session.get("status") not in allowed_session_states or session.get("class_id") != class_id or session.get("game_id") != game_id:
            raise IdentityError("문항 게임 세션이 종료되었거나 올바르지 않습니다.", 409, "SESSION_CLOSED")
        set_snap = self.db.collection("gameContentSets").document(session["set_id"]).get()
        content_set = set_snap.to_dict() if set_snap.exists else None
        if not content_set or content_set.get("class_id") != class_id:
            raise IdentityError("문항 세트를 찾을 수 없습니다.", 409, "CONTENT_SET_MISSING")
        return room_ref, room, session_ref, session, content_set

    @staticmethod
    def _session_mode(session):
        mode = session.get("mode")
        if mode in MODES:
            return mode
        return LEGACY_GAME_MODES.get(session.get("game_id"), "quiz")

    @staticmethod
    def _progress_id(session_id, student_id, problem_id):
        return _digest(session_id, student_id, problem_id)

    def run(self, actor, game_id, class_id):
        game_id, class_id = _safe_id(game_id, "게임 ID"), _safe_id(class_id, "학급 ID")
        room_ref, room, _, session, content_set = self._active_session(actor, game_id, class_id, allow_closed=True)
        student_id = actor["id"]
        progress_docs = self.db.collection("gameContentProgress")
        solved = 0
        selected = None
        score = 0
        attempts_used = 0
        for item in content_set.get("items", []):
            progress_ref = progress_docs.document(self._progress_id(session["id"], student_id, item["source_problem_id"]))
            snap = progress_ref.get()
            state = snap.to_dict() if snap.exists else {}
            solved += int(state.get("solved") is True)
            if selected is None and state.get("solved") is not True and int(state.get("attempts", 0)) < MAX_ATTEMPTS:
                selected, attempts_used = item, int(state.get("attempts", 0))
            score += int(state.get("score", 0))
        response = {
            "session_id": session["id"], "game_id": game_id, "class_id": class_id,
            "mode": self._session_mode(session), "question_index": solved + 1,
            "question_count": len(content_set.get("items", [])), "student_score": score,
            "student_solved": solved, "attempts_used": attempts_used, "attempt_limit": MAX_ATTEMPTS,
            "class_progress": int(session.get("team_progress", 0)),
            "goal_target": session.get("goal_target"),
            "completed": selected is None or session.get("status") != "running",
        }
        if selected is not None and session.get("status") == "running":
            projection_source = {**selected, "id": selected["source_problem_id"]}
            projection = student_problem(projection_source, student_id, session["id"], self.assessment.matching_id_secret())
            response["question"] = {key: projection.get(key) for key in
                ("id", "title", "subject", "grade", "unit", "body", "hint", "question_type", "question_config")}
            response["question"]["id"] = selected["source_problem_id"]
        else:
            response["message"] = ("게임이 종료되었습니다. 결과는 공식 성적이 아닙니다."
                                    if session.get("status") != "running"
                                    else "풀 수 있는 문항이 모두 끝났습니다. 결과는 공식 성적이 아닙니다.")
        return response

    @staticmethod
    def _validate_answer(question_type, answer):
        shapes = {
            "true_false": {"selected"}, "multiple_choice": {"selected_option_id"},
            "matching": {"pairs"}, "ordering": {"ordered_ids"}, "short_answer": {"text"},
            "fill_in_blank": {"blanks"},
        }
        if not isinstance(answer, dict) or set(answer) != shapes.get(question_type):
            raise IdentityError("답안 형식이 문항과 일치하지 않습니다.", 400, "INVALID_ANSWER")
        if question_type == "true_false" and type(answer.get("selected")) is not bool:
            raise IdentityError("참·거짓 답을 선택해 주세요.", 400, "INVALID_ANSWER")
        if question_type == "multiple_choice" and (not isinstance(answer.get("selected_option_id"), str) or len(answer["selected_option_id"]) > 128):
            raise IdentityError("보기를 선택해 주세요.", 400, "INVALID_ANSWER")
        if question_type == "matching":
            pairs = answer.get("pairs")
            if not isinstance(pairs, list) or not 2 <= len(pairs) <= 8 or any(
                not isinstance(pair, dict) or set(pair) != {"left_id", "right_id"}
                or any(not isinstance(pair.get(key), str) or len(pair[key]) > 128 for key in ("left_id", "right_id"))
                for pair in pairs
            ):
                raise IdentityError("연결형 답안 구성을 확인해 주세요.", 400, "INVALID_ANSWER")
        if question_type == "ordering" and (not isinstance(answer.get("ordered_ids"), list) or len(answer["ordered_ids"]) > 8
                or any(not isinstance(value, str) or len(value) > 128 for value in answer["ordered_ids"])):
            raise IdentityError("배열 답안 구성을 확인해 주세요.", 400, "INVALID_ANSWER")
        if question_type == "short_answer" and (not isinstance(answer.get("text"), str) or len(answer["text"]) > 2000):
            raise IdentityError("단답형 답안은 2000자 이내로 입력해 주세요.", 400, "INVALID_ANSWER")
        if question_type == "fill_in_blank" and (not isinstance(answer.get("blanks"), dict) or len(answer["blanks"]) > 10
                or any(not isinstance(key, str) or not isinstance(value, str) or len(value) > 500
                       for key, value in answer["blanks"].items())):
            raise IdentityError("빈칸 답안 구성을 확인해 주세요.", 400, "INVALID_ANSWER")

    def submit_answer(self, actor, payload):
        if not isinstance(payload, dict) or set(payload) - {"class_id", "game_id", "problem_id", "request_id", "answer"}:
            raise IdentityError("답안 제출 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        game_id = _safe_id(payload.get("game_id"), "게임 ID")
        problem_id = _safe_id(payload.get("problem_id"), "문항 ID")
        request_id = payload.get("request_id")
        if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,100}", request_id):
            raise IdentityError("답안 요청 번호를 확인해 주세요.", 400, "INVALID_REQUEST")
        room_ref, _, session_ref, session, content_set = self._active_session(actor, game_id, class_id, allow_closed=True)
        item = next((row for row in content_set.get("items", []) if row.get("source_problem_id") == problem_id), None)
        if not item or item.get("question_type") not in AUTOGRADED_TYPES:
            raise IdentityError("이 세션에 포함되지 않은 문항입니다.", 403, "QUESTION_NOT_IN_SESSION")
        answer = payload.get("answer")
        self._validate_answer(item["question_type"], answer)
        class_goal = self._session_mode(session) == "class_goal"
        fingerprint = hashlib.sha256(json.dumps(answer, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
        try:
            grade = auto_grade_answer(
                item["question_type"], item["question_config"], answer, student_id=actor["id"],
                assignment_id=session["id"], problem_id=problem_id,
                matching_id_secret=self.assessment.matching_id_secret(),
            )
        except QuestionValidationError as error:
            raise IdentityError(str(error), 400, "INVALID_ANSWER") from None
        now = _now()
        progress_ref = self.db.collection("gameContentProgress").document(self._progress_id(session["id"], actor["id"], problem_id))
        attempt_id = _digest(session["id"], actor["id"], problem_id, request_id)
        attempt_ref = self.db.collection("gameContentAttempts").document(attempt_id)
        contribution_ref = progress_ref
        member_ref = self.db.collection("classMemberships").document(f"{class_id}__{actor['id']}")
        class_ref = self.db.collection("classes").document(class_id)
        room_snap_ref = room_ref
        transaction = self.db.transaction()
        answer_grade = {"is_correct": bool(grade.get("is_correct")), "score": int(grade.get("score", 0)),
                        "max_score": int(grade.get("max_score", 0))}

        @self.identity._transactional
        def persist(tx):
            latest_session_snap = session_ref.get(transaction=tx)
            latest_room_snap = room_snap_ref.get(transaction=tx)
            membership_snap = member_ref.get(transaction=tx)
            class_snap = class_ref.get(transaction=tx)
            attempt_snap = attempt_ref.get(transaction=tx)
            progress_snap = progress_ref.get(transaction=tx)
            current_session = latest_session_snap.to_dict() if latest_session_snap.exists else None
            current_room = latest_room_snap.to_dict() if latest_room_snap.exists else None
            member = membership_snap.to_dict() if membership_snap.exists else None
            if attempt_snap.exists:
                old_attempt = attempt_snap.to_dict() or {}
                if old_attempt.get("request_fingerprint") != fingerprint:
                    raise IdentityError("같은 요청 번호로 다른 답안을 제출할 수 없습니다.", 409, "IDEMPOTENCY_CONFLICT")
                saved = old_attempt.get("result") or {}
                saved["idempotent_replay"] = True
                return saved
            if (not current_session or current_session.get("status") != "running"
                    or not current_room or current_room.get("status") != "running"
                    or current_room.get("content_session_id") != session["id"]
                    or not member or member.get("active") is not True
                    or not class_snap.exists or (class_snap.to_dict() or {}).get("active") is not True
                    or actor["id"] not in (current_room.get("participants") or {})):
                raise IdentityError("게임 참여 권한이 종료되었거나 철회되었습니다.", 403, "GAME_ACCESS_REVOKED")
            progress = progress_snap.to_dict() if progress_snap.exists else {}
            if progress.get("solved") is True:
                raise IdentityError("이 문항은 이미 해결했습니다.", 409, "QUESTION_ALREADY_SOLVED")
            attempts = int(progress.get("attempts", 0))
            if attempts >= MAX_ATTEMPTS:
                raise IdentityError("이 문항의 재도전 횟수를 모두 사용했습니다.", 409, "ATTEMPTS_EXHAUSTED")
            solved = answer_grade["is_correct"]
            old_score = int(progress.get("score", 0))
            new_score = max(old_score, answer_grade["score"])
            progress_document = {
                "class_id": class_id, "session_id": session["id"], "set_id": session["set_id"],
                "game_id": game_id, "owner_id": session["owner_id"], "student_id": actor["id"],
                "problem_id": problem_id, "question_type": item["question_type"],
                "subject": item.get("subject", ""), "attempts": attempts + 1,
                "solved": solved, "score": new_score, "max_score": answer_grade["max_score"],
                "team_contributed": bool(progress.get("team_contributed") or (class_goal and solved)),
                "updated_at": now,
            }
            result = {"accepted": True, "is_correct": solved, "score": answer_grade["score"],
                      "student_score": new_score, "attempts_used": attempts + 1,
                      "attempt_limit": MAX_ATTEMPTS, "next_question": True,
                      "message": "정답입니다." if solved else "다시 생각해 보세요. 정답은 공개하지 않아요."}
            tx.set(attempt_ref, {
                "class_id": class_id, "session_id": session["id"], "set_id": session["set_id"],
                "game_id": game_id, "owner_id": session["owner_id"], "student_id": actor["id"],
                "problem_id": problem_id, "request_fingerprint": fingerprint,
                **answer_grade, "attempt_number": attempts + 1, "created_at": now, "result": result,
            })
            tx.set(progress_ref, progress_document)
            if class_goal and solved and not progress.get("team_contributed"):
                new_team_progress = int(current_session.get("team_progress", 0)) + 1
                session_update = {"team_progress": new_team_progress, "updated_at": now}
                room_update = {"updated_at": now}
                if new_team_progress >= int(current_session.get("goal_target", 1)):
                    session_update.update({"status": "completed", "completed_at": now})
                    room_update["status"] = "completed"
                tx.update(session_ref, session_update)
                tx.update(room_ref, room_update)
                result["class_progress"] = new_team_progress
                result["goal_target"] = int(current_session.get("goal_target", 1))
                result["goal_completed"] = new_team_progress >= int(current_session.get("goal_target", 1))
                tx.set(attempt_ref, {"result": result}, merge=True)
            return result

        return persist(transaction)

    def teacher_session(self, actor, class_id, game_id):
        class_id, game_id = _safe_id(class_id, "학급 ID"), _safe_id(game_id, "게임 ID")
        self._teacher_class(actor, class_id)
        room = self.db.collection("gameRooms").document(f"{game_id}__{class_id}").get()
        room_data = room.to_dict() if room.exists else None
        session_id = (room_data or {}).get("content_session_id")
        if not session_id:
            return {"session": None}
        snap = self.db.collection("gameContentSessions").document(session_id).get()
        session = snap.to_dict() if snap.exists else None
        if not session or session.get("class_id") != class_id:
            return {"session": None}
        summary = {key: session.get(key) for key in
                   ("id", "set_id", "class_id", "game_id", "status", "goal_target", "team_progress", "question_count", "created_at", "completed_at")}
        summary["mode"] = self._session_mode(session)
        summary["room_code"] = room_data.get("room_code")
        summary["participant_count"] = len((room_data.get("participants") or {}))
        return {"session": summary}
