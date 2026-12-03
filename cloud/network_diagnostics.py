"""Teacher-owned, short-lived school-network and multi-device diagnostics."""
import hashlib
import math
import secrets
from datetime import datetime, timedelta, timezone

from .identity import IdentityError
from . import core_store


RUNS = "networkDiagnosticRuns"
MAX_DEVICES = 35
RUN_MINUTES = 15
DEVICE_TYPES = {"pc", "phone", "chromebook", "tablet", "other"}
PROBES = {"health", "ready", "api"}


def _hash(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _now():
    return datetime.now(timezone.utc)


def _valid_secret(value):
    return isinstance(value, str) and 32 <= len(value) <= 128


class NetworkDiagnosticsService:
    """Runs only synthetic health probes; it never touches classroom data."""

    def __init__(self, identity):
        self.identity, self.db = identity, identity.db

    def _teacher(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher":
            raise IdentityError("교사 계정으로 설정해 주세요.", 403, "TEACHER_REQUIRED")
        snap = core_store.teacher_doc(self.db, actor["id"]).get()
        if not snap.exists:
            raise IdentityError("교사 계정을 확인해 주세요.", 403, "ACCOUNT_INACTIVE")
        self.identity._teacher_profile(snap.to_dict()["uid"])
        return actor["id"]

    def create(self, actor, payload):
        owner = self._teacher(actor)
        limit = payload.get("max_devices", MAX_DEVICES) if isinstance(payload, dict) else MAX_DEVICES
        if type(limit) is not int or not 2 <= limit <= MAX_DEVICES:
            raise IdentityError("시험 기기는 2~35대로 설정해 주세요.")
        now = _now()
        # Remove only this teacher's expired diagnostic artifacts before creating
        # another short-lived run. No classroom or student collection is touched.
        for old in self.db.collection(RUNS).where("owner_id", "==", owner).stream():
            old_row = old.to_dict() or {}
            if isinstance(old_row.get("expires_at"), datetime) and old_row["expires_at"] > now:
                raise IdentityError("진행 중인 기기 점검을 먼저 종료해 주세요.", 409, "DIAGNOSTIC_ACTIVE_RUN")
            if isinstance(old_row.get("expires_at"), datetime) and old_row["expires_at"] <= now:
                self._delete_run(old.reference)
        run_id, join_token = secrets.token_urlsafe(12), secrets.token_urlsafe(32)
        expires = now + timedelta(minutes=RUN_MINUTES)
        start_at = now + timedelta(seconds=90)
        self.db.collection(RUNS).document(run_id).create({
            "owner_id": owner, "join_token_hash": _hash(join_token), "state": "waiting",
            "max_devices": limit, "participant_count": 0, "report_count": 0, "created_at": now,
            "start_at": start_at, "expires_at": expires,
        })
        return {"run_id": run_id, "join_token": join_token, "max_devices": limit,
                "start_at": start_at.isoformat(), "expires_at": expires.isoformat(),
                "status": "waiting"}

    def _session(self, run_id, *, allow_expired=False):
        if not isinstance(run_id, str) or not 12 <= len(run_id) <= 40:
            raise IdentityError("시험 세션을 확인해 주세요.")
        ref = self.db.collection(RUNS).document(run_id)
        snap = ref.get()
        if not snap.exists:
            raise IdentityError("시험 세션이 없거나 종료되었습니다.", 404, "DIAGNOSTIC_NOT_FOUND")
        row = snap.to_dict() or {}
        if not isinstance(row.get("expires_at"), datetime):
            raise IdentityError("시험 세션 정보를 확인해 주세요.", 503, "DIAGNOSTIC_STATE_INVALID")
        if not allow_expired and row["expires_at"] <= _now():
            raise IdentityError("시험 시간이 만료되었습니다. 새 시험을 시작해 주세요.", 410, "DIAGNOSTIC_EXPIRED")
        return ref, row

    def join(self, payload):
        if not isinstance(payload, dict):
            raise IdentityError("시험 참여 정보를 확인해 주세요.")
        run_id, join_token = payload.get("run_id"), payload.get("join_token")
        device_type = payload.get("device_type")
        if not _valid_secret(join_token) or device_type not in DEVICE_TYPES:
            raise IdentityError("시험 참여 정보가 올바르지 않습니다.", 403, "DIAGNOSTIC_TOKEN_INVALID")
        ref, row = self._session(run_id)
        if not secrets.compare_digest(row.get("join_token_hash", ""), _hash(join_token)):
            raise IdentityError("시험 참여 주소가 올바르지 않습니다.", 403, "DIAGNOSTIC_TOKEN_INVALID")
        if row.get("state") != "waiting" or _now() >= row.get("start_at"):
            raise IdentityError("기기 참여 시간이 끝났습니다.", 410, "DIAGNOSTIC_JOIN_CLOSED")
        participant_id, participant_token = secrets.token_urlsafe(12), secrets.token_urlsafe(32)
        participant_ref = ref.collection("participants").document(participant_id)
        transaction = self.db.transaction()

        @self.identity._transactional
        def add_participant(tx):
            current = ref.get(transaction=tx)
            if not current.exists:
                raise IdentityError("시험 세션이 종료되었습니다.", 404, "DIAGNOSTIC_NOT_FOUND")
            current_row = current.to_dict() or {}
            if (current_row.get("state") != "waiting" or current_row.get("expires_at") <= _now()
                    or _now() >= current_row.get("start_at")):
                raise IdentityError("기기 참여 시간이 끝났습니다.", 410, "DIAGNOSTIC_JOIN_CLOSED")
            if current_row.get("participant_count", 0) >= current_row.get("max_devices", MAX_DEVICES):
                raise IdentityError("설정한 기기 수에 도달했습니다.", 409, "DIAGNOSTIC_CAP_REACHED")
            tx.create(participant_ref, {"device_type": device_type, "token_hash": _hash(participant_token),
                       "joined_at": _now(), "report": None, "api_pings": 0})
            tx.update(ref, {"participant_count": current_row.get("participant_count", 0) + 1})
        add_participant(transaction)
        return {"run_id": run_id, "participant_id": participant_id,
                "participant_token": participant_token, "start_at": row["start_at"].isoformat(),
                "start_in_seconds": max(0, math.ceil((row["start_at"] - _now()).total_seconds())),
                "device_type": device_type}

    def _participant(self, payload, *, ping=False):
        if not isinstance(payload, dict):
            raise IdentityError("시험 참여 정보를 확인해 주세요.")
        run_id, participant_id, token = (payload.get("run_id"), payload.get("participant_id"),
                                         payload.get("participant_token"))
        if (not isinstance(participant_id, str) or not 12 <= len(participant_id) <= 40
                or not _valid_secret(token)):
            raise IdentityError("시험 참여 정보가 올바르지 않습니다.", 403, "DIAGNOSTIC_TOKEN_INVALID")
        run_ref, run = self._session(run_id)
        if run.get("state") not in {"waiting", "running"}:
            raise IdentityError("시험 세션이 종료되었습니다.", 410, "DIAGNOSTIC_CLOSED")
        if _now() < run.get("start_at"):
            raise IdentityError("시험 시작 시각 전입니다.", 409, "DIAGNOSTIC_NOT_STARTED")
        if run.get("state") == "waiting":
            run_ref.update({"state": "running"})
        participant_ref = run_ref.collection("participants").document(participant_id)
        snap = participant_ref.get()
        if not snap.exists or not secrets.compare_digest((snap.to_dict() or {}).get("token_hash", ""), _hash(token)):
            raise IdentityError("시험 참여 정보가 올바르지 않습니다.", 403, "DIAGNOSTIC_TOKEN_INVALID")
        if ping:
            transaction = self.db.transaction()

            @self.identity._transactional
            def count_ping(tx):
                current = participant_ref.get(transaction=tx)
                data = current.to_dict() if current.exists else {}
                if not data or not secrets.compare_digest(data.get("token_hash", ""), _hash(token)):
                    raise IdentityError("시험 참여 정보가 올바르지 않습니다.", 403, "DIAGNOSTIC_TOKEN_INVALID")
                if data.get("api_pings", 0) >= 3:
                    raise IdentityError("API 점검 횟수가 끝났습니다.", 429, "DIAGNOSTIC_PING_LIMIT")
                tx.update(participant_ref, {"api_pings": data.get("api_pings", 0) + 1})
            count_ping(transaction)
        return run_ref, run, participant_ref, snap.to_dict()

    def ping(self, payload):
        self._participant(payload, ping=True)
        return {"ok": True, "source": "synthetic_network_probe"}

    @staticmethod
    def _clean_report(report):
        if not isinstance(report, dict) or set(report) != PROBES:
            raise IdentityError("시험 결과 형식을 확인해 주세요.")
        result = {}
        for key, item in report.items():
            if not isinstance(item, dict):
                raise IdentityError("시험 결과 형식을 확인해 주세요.")
            count, failures, samples = item.get("count"), item.get("failures"), item.get("samples_ms")
            if (type(count) is not int or count != 3 or type(failures) is not int or not 0 <= failures <= count
                    or not isinstance(samples, list) or len(samples) != count):
                raise IdentityError("시험 결과 수치를 확인해 주세요.")
            clean_samples = []
            for value in samples:
                if type(value) not in {int, float} or not math.isfinite(value) or not 0 <= value <= 60000:
                    raise IdentityError("시험 응답 시간을 확인해 주세요.")
                clean_samples.append(round(float(value), 1))
            result[key] = {"count": count, "failures": failures, "samples_ms": clean_samples}
        return result

    def report(self, payload):
        run_ref, _, participant_ref, participant = self._participant(payload)
        if participant.get("report") is not None:
            raise IdentityError("이미 결과를 제출했습니다.", 409, "DIAGNOSTIC_REPORT_EXISTS")
        clean = self._clean_report(payload.get("results"))
        transaction = self.db.transaction()

        @self.identity._transactional
        def save_report(tx):
            current_person = participant_ref.get(transaction=tx)
            person = current_person.to_dict() if current_person.exists else {}
            if not person or person.get("report") is not None:
                raise IdentityError("이미 결과를 제출했거나 참여 정보가 만료되었습니다.", 409, "DIAGNOSTIC_REPORT_EXISTS")
            current_run = run_ref.get(transaction=tx)
            run = current_run.to_dict() if current_run.exists else {}
            if not run or run.get("state") not in {"waiting", "running"}:
                raise IdentityError("시험 세션이 종료되었습니다.", 410, "DIAGNOSTIC_CLOSED")
            reports = run.get("report_count", 0) + 1
            state = "complete" if reports >= run.get("participant_count", 0) else "running"
            tx.update(participant_ref, {"report": clean, "reported_at": _now()})
            tx.update(run_ref, {"report_count": reports, "state": state})
        save_report(transaction)
        return {"saved": True}

    def status(self, actor, run_id):
        owner = self._teacher(actor)
        ref, row = self._session(run_id, allow_expired=True)
        if row.get("owner_id") != owner:
            raise IdentityError("다른 교사의 시험 결과입니다.", 403, "DIAGNOSTIC_OWNER_MISMATCH")
        if row.get("state") == "waiting" and _now() >= row.get("start_at"):
            ref.update({"state": "running"})
            row["state"] = "running"
        people = [snap.to_dict() or {} for snap in ref.collection("participants").stream()]
        reports = []
        for index, person in enumerate(people, 1):
            result = {"device": index, "device_type": person.get("device_type", "other"),
                      "reported": isinstance(person.get("report"), dict)}
            if result["reported"]:
                result["results"] = person["report"]
            reports.append(result)
        return {"run_id": run_id, "state": row.get("state"), "participant_count": len(people),
                "max_devices": row.get("max_devices", MAX_DEVICES), "reports": reports,
                "start_at": row.get("start_at").isoformat(), "expires_at": row.get("expires_at").isoformat()}

    def close(self, actor, payload):
        owner = self._teacher(actor)
        run_id = payload.get("run_id") if isinstance(payload, dict) else None
        ref, row = self._session(run_id, allow_expired=True)
        if row.get("owner_id") != owner:
            raise IdentityError("다른 교사의 시험 결과입니다.", 403, "DIAGNOSTIC_OWNER_MISMATCH")
        ref.update({"state": "closed"})
        participants = self._delete_run(ref)
        return {"closed": True, "deleted_reports": len(participants)}

    @staticmethod
    def _delete_run(ref):
        participants = list(ref.collection("participants").stream())
        for participant in participants:
            participant.reference.delete()
        ref.delete()
        return participants
