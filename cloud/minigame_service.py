"""Authenticated, ordered device-reported mini-game scores (never official grades)."""
from datetime import datetime, timezone
import hashlib
import json
import threading
import time

from .game_service import _safe_id
from .identity import IdentityError

MINIGAMES = frozenset({"fraction_blitz", "word_match"})
MINIGAME_ANSWER_KEYS = {
    "fraction_blitz": {
        0: {"correct": "1/6", "options": {"1/6", "2/5", "1/5", "2/6"}},
        1: {"correct": "1/2", "options": {"1/2", "5/7", "6/12", "2/7"}},
        2: {"correct": "1/8", "options": {"1/8", "2/6", "1/6", "2/8"}},
        3: {"correct": "1/5", "options": {"1/5", "3/15", "4/8", "1/8"}},
        4: {"correct": "1/2", "options": {"1/2", "5/7", "6/7", "3/6"}},
        5: {"correct": "1/10", "options": {"1/10", "3/9", "2/9", "1/20"}},
    },
    # The built-in word game uses stable pair ids 1..4 on both tile types.
    "word_match": {pair_id: pair_id for pair_id in range(1, 5)},
}
MINIGAME_VERIFICATION_CONTRACT = "mini-answer-v1"
# Bound memory and reduce same-process contention on one Firestore room. The
# transaction remains the authority across processes/replicas, not these locks.
_ROOM_WRITES = tuple(threading.Lock() for _ in range(64))


def fail(message, code="MINIGAME_CONFLICT", status=409):
    raise IdentityError(message, status, code)


def score_payload(payload):
    allowed = {"class_id", "run_id", "sequence", "event_type", "score", "details", "question_id", "answer"}
    if not isinstance(payload, dict) or set(payload) - allowed:
        fail("점수 요청 형식을 확인해 주세요.", "INVALID_REQUEST", 400)
    for key, lower, upper in (("sequence", 1, 4096), ("score", 0, 100000)):
        value = payload.get(key)
        if type(value) is not int or not lower <= value <= upper:
            fail("점수 또는 순서가 허용 범위를 넘었습니다.", "INVALID_REQUEST", 400)
    event_type = payload.get("event_type")
    if event_type not in {"start", "score", "finish", "answer"}:
        fail("점수 이벤트 형식을 확인해 주세요.", "INVALID_REQUEST", 400)
    if event_type == "answer":
        if "question_id" not in payload or "answer" not in payload:
            fail("문제와 답 정보를 확인해 주세요.", "INVALID_REQUEST", 400)
        if type(payload.get("question_id")) is not int:
            fail("문제 번호를 확인해 주세요.", "INVALID_REQUEST", 400)
    elif "question_id" in payload or "answer" in payload:
        fail("답안 정보는 답 제출 이벤트에만 넣을 수 있습니다.", "INVALID_REQUEST", 400)
    details = payload.get("details", {})
    if not isinstance(details, dict) or set(details) - {"combo", "matched", "finalTime"}:
        fail("점수 요약 형식을 확인해 주세요.", "INVALID_REQUEST", 400)
    for key, value in details.items():
        if type(value) is not int or not 0 <= value <= 100000:
            fail("점수 요약 범위를 확인해 주세요.", "INVALID_REQUEST", 400)
    return {**payload, "class_id": _safe_id(payload.get("class_id"), "학급"),
            "run_id": _safe_id(payload.get("run_id"), "게임 실행"), "details": details}


def verify_minigame_answer(game_id, payload):
    """Validate a submitted answer against the server-owned built-in answer key."""
    bank = MINIGAME_ANSWER_KEYS.get(game_id)
    question_id = payload.get("question_id")
    answer = payload.get("answer")
    if not bank or question_id not in bank:
        fail("현재 게임에서 확인할 수 없는 문제입니다.", "INVALID_ANSWER", 400)
    if game_id == "fraction_blitz":
        options = bank[question_id]["options"]
        if not isinstance(answer, str) or len(answer) > 40 or answer not in options:
            fail("제시된 보기 중에서 답을 선택해 주세요.", "INVALID_ANSWER", 400)
        return answer == bank[question_id]["correct"]
    if not isinstance(answer, dict) or set(answer) != {"pair_id", "first_type", "second_type"}:
        fail("짝 카드 번호를 확인해 주세요.", "INVALID_ANSWER", 400)
    first_type, second_type = answer.get("first_type"), answer.get("second_type")
    if (type(answer.get("pair_id")) is not int or answer["pair_id"] not in bank
            or not isinstance(first_type, str) or first_type not in {"term", "def"}
            or not isinstance(second_type, str) or second_type not in {"term", "def"}):
        fail("짝 카드 번호를 확인해 주세요.", "INVALID_ANSWER", 400)
    return (answer["pair_id"] == bank[question_id]
            and {first_type, second_type} == {"term", "def"})


class MiniGameService:
    def __init__(self, identity, games):
        self.identity, self.games, self.db = identity, games, identity.db

    def context(self, actor, game_id, class_id=None):
        if game_id not in MINIGAMES:
            fail("지원하지 않는 미니게임입니다.", "GAME_NOT_FOUND", 404)
        if not actor or actor.get("role") != "student":
            fail("학생 로그인이 필요합니다.", "AUTH_REQUIRED", 401 if not actor else 403)
        student_id = _safe_id(actor.get("id"), "학생")
        if not class_id:
            memberships = [
                (snap.to_dict() or {}).get("class_id")
                for snap in self.db.collection("classMemberships").where("student_id", "==", student_id).stream()
                if (snap.to_dict() or {}).get("active") is True
            ]
            active_rooms = [cid for cid in set(memberships) if cid and
                            (self.db.collection("gameRooms").document(f"{game_id}__{cid}").get().to_dict() or {}).get("status") == "running"]
            if len(active_rooms) > 1:
                fail("여러 학급에서 게임이 진행 중입니다. 학급을 선택해 주세요.", "CLASS_REQUIRED", 400)
            class_id = active_rooms[0] if active_rooms else None
        class_id = _safe_id(class_id, "학급")
        profile = self.identity.authorize_student_class(student_id, class_id)
        return student_id, class_id, profile

    def room(self, game_id, class_id, student_id, tx=None):
        ref = self.db.collection("gameRooms").document(f"{game_id}__{class_id}")
        snap = ref.get(transaction=tx)
        member = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get(transaction=tx)
        if not member.exists or (member.to_dict() or {}).get("active") is not True:
            fail("현재 학급의 학생 계정이 아닙니다.", "CLASS_ACCESS_DENIED", 403)
        room = snap.to_dict() or {}
        if room.get("status") != "running":
            fail("선생님이 게임 방을 닫았습니다. 새 QR을 요청해 주세요.", "ROOM_STOPPED")
        if not room.get("run_id"):
            fail("온라인 점수 저장을 위해 선생님이 방을 다시 열어야 합니다.", "MINIGAME_RESTART_REQUIRED")
        participant = room.get("participants", {}).get(student_id, {})
        if participant.get("run_id") != room["run_id"] or participant.get("left_at"):
            fail("이 실행의 참여 QR로 먼저 입장해 주세요.", "MINIGAME_JOIN_REQUIRED", 403)
        return ref, room, participant

    def session(self, actor, game_id, class_id=None):
        sid, cid, profile = self.context(actor, game_id, class_id)
        _, room, player = self.room(game_id, cid, sid)
        progress = player.get("mini_progress", {})
        return {"game_id": game_id, "class_id": cid, "run_id": room["run_id"],
                "student_name": profile.get("name", "학생"), "next_sequence": progress.get("sequence", 0) + 1,
                "progress": progress, "score_source": "student_device_report"}

    def submit(self, actor, game_id, payload):
        payload = score_payload(payload)
        answer_correct = verify_minigame_answer(game_id, payload) if payload["event_type"] == "answer" else None
        sid, cid, _ = self.context(actor, game_id, payload["class_id"])
        digest_payload = payload
        if answer_correct is not None:
            # The idempotency digest must not make a finite-choice answer
            # recoverable by trying the known options against its SHA-256.
            digest_payload = {key: value for key, value in payload.items() if key != "answer"}
            digest_payload["answer_correct"] = answer_correct
        digest = hashlib.sha256(
            json.dumps(digest_payload, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
        log_id = hashlib.sha256(f"mini:{game_id}:{cid}:{payload['run_id']}:{sid}:{payload['sequence']}".encode()).hexdigest()
        log_ref = self.db.collection("gameActivityLogs").document(log_id)
        from google.cloud.firestore import transactional

        @transactional
        def save(tx):
            ref, room, player = self.room(game_id, cid, sid, tx)
            previous = log_ref.get(transaction=tx)
            if room["run_id"] != payload["run_id"]:
                fail("게임 방이 새로 열렸습니다. 새 QR로 입장해 주세요.", "MINIGAME_RUN_CHANGED")
            if previous.exists:
                if (previous.to_dict() or {}).get("payload_digest") != digest:
                    fail("같은 순서에 다른 점수를 보낼 수 없습니다.", "MINIGAME_SEQUENCE_CONFLICT")
                old = previous.to_dict() or {}
                response = {"status": "saved", "duplicate": True, "event_id": log_id, "sequence": payload["sequence"]}
                if old.get("verification_contract") == MINIGAME_VERIFICATION_CONTRACT:
                    response.update({"verified": True, "is_correct": old.get("answer_correct") is True})
                return response
            progress = player.get("mini_progress", {})
            if payload["sequence"] != progress.get("sequence", 0) + 1:
                fail("이전 점수 저장을 먼저 완료해 주세요.", "MINIGAME_SEQUENCE_CONFLICT")
            start = payload["event_type"] == "start"
            if start and (payload["score"] != 0 or progress.get("status") == "playing"):
                fail("진행 중인 게임은 다시 시작할 수 없습니다.")
            if not start and progress.get("status") != "playing":
                fail("게임 시작 기록을 먼저 저장해 주세요.")
            attempt = progress.get("attempt", 0) + int(start)
            if attempt > 50:
                fail("이 방의 반복 횟수를 초과했습니다. 새 방을 요청해 주세요.", "MINIGAME_LIMIT", 429)
            now = time.time()
            window = progress.get("rate_window", now)
            count = progress.get("rate_count", 0) if now - window < 60 else 0
            if count >= 120:
                fail("점수 전송이 너무 잦습니다. 잠시 후 다시 저장해 주세요.", "MINIGAME_LIMIT", 429)
            stamp = datetime.now(timezone.utc)
            updated = {"sequence": payload["sequence"], "score": payload["score"], "attempt": attempt,
                       "status": "finished" if payload["event_type"] == "finish" else "playing",
                       "updated_at": stamp.isoformat(), "rate_window": window if count else now, "rate_count": count + 1}
            # All reads precede writes. Roster fields owned by other pupils are never replaced.
            tx.update(ref, {f"participants.{sid}.mini_progress": updated, "updated_at": stamp.isoformat()})
            event = {"id": log_id, "game_id": game_id, "class_id": cid, "student_id": sid,
                     "run_id": room["run_id"], "event_type": "minigame_" + payload["event_type"],
                     "sequence": payload["sequence"], "payload_digest": digest, "created_at": stamp}
            if answer_correct is not None:
                # Store only the server-computed outcome; do not persist the raw answer.
                event.update({"verification_contract": MINIGAME_VERIFICATION_CONTRACT,
                              "score_source": "server_answer_validation", "official_grade": False,
                              "question_id": payload["question_id"], "answer_correct": answer_correct,
                              "details": {"question_id": payload["question_id"],
                                          "score_source": "server_answer_validation", "official_grade": False}})
            else:
                event["details"] = {**payload["details"], "score": payload["score"], "attempt": attempt,
                                    "score_source": "student_device_report", "official_grade": False}
            tx.set(log_ref, event)
            response = {"status": "saved", "duplicate": False, "event_id": log_id, "sequence": payload["sequence"]}
            if answer_correct is not None:
                response.update({"verified": True, "is_correct": answer_correct})
            return response

        from google.api_core.exceptions import Aborted, DeadlineExceeded, ServiceUnavailable
        lock_key = int(hashlib.sha256(f"{game_id}:{cid}".encode()).hexdigest()[:8], 16) % len(_ROOM_WRITES)
        try:
            with _ROOM_WRITES[lock_key]:
                return save(self.db.transaction())
        except (Aborted, DeadlineExceeded, ServiceUnavailable):
            fail("점수 저장이 일시적으로 지연되었습니다. 같은 기록을 다시 저장해 주세요.", "MINIGAME_STORAGE_BUSY", 503)
        except ValueError as error:
            # Firestore wraps exhausted optimistic transaction retries in
            # ValueError, retaining Aborted as the cause. Do not mask other bugs.
            if isinstance(error.__cause__, Aborted):
                fail("점수 저장 충돌이 계속되었습니다. 같은 기록을 다시 저장해 주세요.", "MINIGAME_STORAGE_BUSY", 503)
            raise

    def scores(self, actor, game_id, class_id):
        if game_id not in MINIGAMES:
            fail("지원하지 않는 미니게임입니다.", "GAME_NOT_FOUND", 404)
        cid = _safe_id(class_id, "학급")
        self.games._verify_class_access(actor, cid, required_role="teacher", action="game")
        snap = self.db.collection("gameRooms").document(f"{game_id}__{cid}").get()
        room = snap.to_dict() or {}
        rows = [{"student_id": sid, "name": player.get("name", "학생"), **player["mini_progress"]}
                for sid, player in room.get("participants", {}).items()
                if player.get("run_id") == room.get("run_id") and player.get("mini_progress")]
        return {"game_id": game_id, "class_id": cid, "run_id": room.get("run_id"), "scores": rows,
                "score_source": "student_device_report", "official_grade": False}
