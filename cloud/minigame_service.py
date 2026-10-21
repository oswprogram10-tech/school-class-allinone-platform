"""Authenticated, ordered device-reported mini-game scores (never official grades)."""
from datetime import datetime, timezone
import hashlib
import json
import threading
import time

from .game_service import _safe_id
from .identity import IdentityError

MINIGAMES = frozenset({"fraction_blitz", "word_match"})
# Bound memory and reduce same-process contention on one Firestore room. The
# transaction remains the authority across processes/replicas, not these locks.
_ROOM_WRITES = tuple(threading.Lock() for _ in range(64))


def fail(message, code="MINIGAME_CONFLICT", status=409):
    raise IdentityError(message, status, code)


def score_payload(payload):
    allowed = {"class_id", "run_id", "sequence", "event_type", "score", "details"}
    if not isinstance(payload, dict) or set(payload) - allowed:
        fail("점수 요청 형식을 확인해 주세요.", "INVALID_REQUEST", 400)
    for key, lower, upper in (("sequence", 1, 4096), ("score", 0, 100000)):
        value = payload.get(key)
        if type(value) is not int or not lower <= value <= upper:
            fail("점수 또는 순서가 허용 범위를 넘었습니다.", "INVALID_REQUEST", 400)
    if payload.get("event_type") not in {"start", "score", "finish"}:
        fail("점수 이벤트 형식을 확인해 주세요.", "INVALID_REQUEST", 400)
    details = payload.get("details", {})
    if not isinstance(details, dict) or set(details) - {"combo", "matched", "lastAnswer", "finalTime"}:
        fail("점수 요약 형식을 확인해 주세요.", "INVALID_REQUEST", 400)
    for key, value in details.items():
        if key == "lastAnswer":
            if not isinstance(value, str) or len(value) > 40 or any(ord(c) < 32 for c in value):
                fail("답 요약 형식을 확인해 주세요.", "INVALID_REQUEST", 400)
        elif type(value) is not int or not 0 <= value <= 100000:
            fail("점수 요약 범위를 확인해 주세요.", "INVALID_REQUEST", 400)
    return {**payload, "class_id": _safe_id(payload.get("class_id"), "학급"),
            "run_id": _safe_id(payload.get("run_id"), "게임 실행"), "details": details}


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
        sid, cid, _ = self.context(actor, game_id, payload["class_id"])
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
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
                return {"status": "saved", "duplicate": True, "event_id": log_id, "sequence": payload["sequence"]}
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
            tx.set(log_ref, {"id": log_id, "game_id": game_id, "class_id": cid, "student_id": sid,
                "run_id": room["run_id"], "event_type": "minigame_" + payload["event_type"],
                "sequence": payload["sequence"], "payload_digest": digest, "created_at": stamp,
                "details": {**payload["details"], "score": payload["score"], "attempt": attempt,
                            "score_source": "student_device_report", "official_grade": False}})
            return {"status": "saved", "duplicate": False, "event_id": log_id, "sequence": payload["sequence"]}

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
