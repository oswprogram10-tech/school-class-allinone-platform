"""Teacher-entered daily attendance reference (B04).

This is an internal classroom reference, not an official attendance ledger.
Nothing is inferred from sign-ins, submissions, or game play, and no reason or
evidence document is stored. Each (class, date, student) pair has exactly one
current document; every status change appends a minimal audit row.
"""
import uuid
from datetime import date, datetime, timedelta, timezone

from .identity import IdentityError
from . import core_store


KST = timezone(timedelta(hours=9))
ATTENDANCE_STATUSES = {
    "present": "출석", "absent": "결석", "late": "지각", "early_leave": "조퇴",
}
MAX_DAY_ITEMS = 100
DISCLAIMER = ("이 출결 기록은 교사가 직접 입력한 내부 참고 자료이며 학교의 공식 출결 기록이 아닙니다. "
              "로그인·과제 제출·게임 참여 기록으로 출결을 자동 추정하지 않습니다.")


def _now():
    return datetime.now(timezone.utc)


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def today_kst():
    return datetime.now(KST).date()


def _parse_date(value):
    if value in (None, ""):
        return today_kst()
    if not isinstance(value, str):
        raise IdentityError("출결 날짜를 확인해 주세요.", 400, "INVALID_DATE")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise IdentityError("출결 날짜는 YYYY-MM-DD 형식이어야 합니다.", 400, "INVALID_DATE") from None
    if parsed.isoformat() != value:
        raise IdentityError("출결 날짜는 YYYY-MM-DD 형식이어야 합니다.", 400, "INVALID_DATE")
    if parsed.year < 2000 or parsed > today_kst():
        raise IdentityError("출결 날짜는 오늘(한국 시간) 이전 날짜로 입력해 주세요.", 400, "INVALID_DATE")
    return parsed


def _record_id(class_id, day, student_id):
    return f"{class_id}__{day}__{student_id}"


class AttendanceService:
    """Manual present/absent/late/early-leave entry for an owned class."""

    def __init__(self, identity):
        self.identity = identity
        self.db = identity.db

    def _teacher(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "TEACHER_REQUIRED")
        return actor["id"]

    def _teacher_class(self, actor, class_id):
        teacher_id = self._teacher(actor)
        if not isinstance(class_id, str) or not 1 <= len(class_id) <= 128:
            raise IdentityError("학급을 확인해 주세요.", 400, "INVALID_REQUEST")
        snap = self.db.collection("teachers").document(teacher_id).get()
        profile = snap.to_dict() if snap.exists else None
        if not profile or profile.get("active") is not True or not isinstance(profile.get("uid"), str):
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        room = self.identity.authorize_teacher_class(profile["uid"], class_id, "read", roster=True)
        if room.get("owner_id") != teacher_id:
            raise IdentityError("출결 입력은 학급 담당 교사만 할 수 있습니다.", 403, "ROSTER_OWNER_REQUIRED")
        return teacher_id

    def _students(self, class_id):
        students = []
        for member in core_store.class_membership_collection(self.db).where("class_id", "==", class_id).stream():
            row = member.to_dict() or {}
            if row.get("active") is not True:
                continue
            student_id = row.get("student_id")
            if not isinstance(student_id, str) or not student_id:
                continue
            snap = self.db.collection("students").document(student_id).get()
            student = snap.to_dict() if snap.exists else None
            if not student or student.get("active") is not True:
                continue
            students.append({"student_id": student_id,
                             "name": student.get("name") or row.get("name") or "학생",
                             "number": str(row.get("number") or student.get("number") or "")})
        students.sort(key=lambda row: (row["number"].zfill(4), row["name"], row["student_id"]))
        return students

    def day(self, actor, class_id, day_value=None):
        teacher_id = self._teacher_class(actor, class_id)
        day = _parse_date(day_value).isoformat()
        students = self._students(class_id)
        allowed = {row["student_id"] for row in students}
        records = {}
        for snap in self.db.collection("attendanceRecords").where(
                "class_id", "==", class_id).where("date", "==", day).stream():
            row = snap.to_dict() or {}
            if row.get("teacher_id") != teacher_id or row.get("student_id") not in allowed:
                continue
            records[row.get("student_id")] = row
        rows = []
        for student in students:
            record = records.get(student["student_id"])
            rows.append({**student, "status": (record or {}).get("status"),
                         "status_label": ATTENDANCE_STATUSES.get((record or {}).get("status")),
                         "recorded_at": _iso((record or {}).get("updated_at")),
                         "revision": int((record or {}).get("revision", 0) or 0)})
        return {"class_id": class_id, "date": day, "students": rows,
                "statuses": [{"value": value, "label": label}
                             for value, label in ATTENDANCE_STATUSES.items()],
                "recorded_count": sum(1 for row in rows if row["status"]),
                "unrecorded_count": sum(1 for row in rows if not row["status"]),
                "disclaimer": DISCLAIMER}

    @staticmethod
    def _write_status_tx(tx, *, teacher_id, class_id, day, student_id, student_name, status,
                         row, ref, change_ref, now):
        """Write one attendance document and its change row inside an open transaction.

        ``row`` is the current document read earlier in the same transaction. Both the
        teacher's save and the guardian-notice apply step use this, so a document always has
        the same shape, one ``attendanceChanges`` row and ``revision + 1``.
        """
        previous = (row or {}).get("status")
        revision = int((row or {}).get("revision", 0) or 0) + 1
        tx.set(ref, {"id": ref.id, "class_id": class_id, "teacher_id": teacher_id,
                     "date": day, "student_id": student_id,
                     "student_name": student_name,
                     "status": status, "revision": revision,
                     "created_at": (row or {}).get("created_at", now), "updated_at": now,
                     "updated_by": teacher_id, "reference_only": True})
        tx.set(change_ref, {
            "id": change_ref.id, "record_id": ref.id, "class_id": class_id,
            "teacher_id": teacher_id, "date": day, "student_id": student_id,
            "previous_status": previous, "new_status": status,
            "changed_by": teacher_id, "changed_at": now})
        return {"student_id": student_id, "revision": revision,
                "previous_status": previous, "new_status": status}

    def save(self, actor, payload):
        class_id = payload.get("class_id")
        teacher_id = self._teacher_class(actor, class_id)
        day = _parse_date(payload.get("date")).isoformat()
        items = payload.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_DAY_ITEMS:
            raise IdentityError("저장할 출결 항목을 확인해 주세요.", 400, "INVALID_REQUEST")
        students = {row["student_id"]: row for row in self._students(class_id)}
        seen, normalized = set(), []
        for item in items:
            if not isinstance(item, dict):
                raise IdentityError("출결 항목 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
            student_id = item.get("student_id")
            status = item.get("status")
            revision = item.get("revision")
            if not isinstance(student_id, str) or student_id not in students:
                raise IdentityError("현재 학급 학생만 출결을 기록할 수 있습니다.", 403, "CLASS_ACCESS_DENIED")
            if status not in ATTENDANCE_STATUSES:
                raise IdentityError("출석·결석·지각·조퇴 중에서 선택해 주세요.", 400, "ATTENDANCE_STATUS_INVALID")
            if type(revision) is not int or revision < 0:
                raise IdentityError("화면에서 읽은 출결 기록 차수를 함께 보내 주세요. 새로고침한 뒤 다시 시도해 주세요.",
                                    400, "EXPECTED_REVISION_REQUIRED")
            if student_id in seen:
                raise IdentityError("같은 학생의 출결이 두 번 포함되었습니다.", 400, "DUPLICATE_ATTENDANCE")
            seen.add(student_id)
            normalized.append((student_id, status, revision))

        now = _now()
        audit_ref = core_store.audit_log_doc(self.db, uuid.uuid4().hex)
        refs = {student_id: self.db.collection("attendanceRecords").document(
                    _record_id(class_id, day, student_id))
                for student_id, _, _ in normalized}
        change_refs = {student_id: self.db.collection("attendanceChanges").document(uuid.uuid4().hex)
                       for student_id, _, _ in normalized}
        outcome = {"saved": [], "unchanged": 0}

        @self.identity._transactional
        def apply(tx):
            # Read every record before writing so a stale revision in any row
            # rejects the whole save instead of leaving a partial update.
            outcome["saved"] = []
            outcome["unchanged"] = 0
            current = {}
            for student_id, _, expected in normalized:
                snap = refs[student_id].get(transaction=tx)
                row = snap.to_dict() if snap.exists else None
                if row and row.get("teacher_id") != teacher_id:
                    raise IdentityError("출결 기록 소유자를 확인할 수 없습니다.", 409, "ATTENDANCE_OWNER_CONFLICT")
                current_revision = int((row or {}).get("revision", 0) or 0)
                if current_revision != expected:
                    raise IdentityError(
                        "다른 창에서 출결이 바뀌었습니다. 최신 기록을 다시 확인한 뒤 저장해 주세요.",
                        409, "ATTENDANCE_REVISION_CONFLICT")
                current[student_id] = row
            for student_id, status, _ in normalized:
                row = current[student_id]
                previous = (row or {}).get("status")
                if previous == status:
                    outcome["unchanged"] += 1
                    continue
                outcome["saved"].append(self._write_status_tx(
                    tx, teacher_id=teacher_id, class_id=class_id, day=day, student_id=student_id,
                    student_name=students[student_id].get("name", "학생"), status=status,
                    row=row, ref=refs[student_id], change_ref=change_refs[student_id], now=now))
            if outcome["saved"]:
                tx.create(audit_ref, {
                    "actor_id": teacher_id, "action": "attendance_day_saved",
                    "target_type": "attendance_day", "target_id": f"{class_id}__{day}",
                    "details": {"class_id": class_id, "date": day,
                                "saved_count": len(outcome["saved"]),
                                "unchanged_count": outcome["unchanged"],
                                "records_reference_only": True},
                    "created_at": now,
                })

        apply(self.db.transaction())
        return {"status": "saved", "saved_count": len(outcome["saved"]),
                "unchanged_count": outcome["unchanged"],
                "date": day, "disclaimer": DISCLAIMER,
                "records": outcome["saved"],
                "message": "출결 참고 기록을 저장했습니다. 학교의 공식 출결 시스템에는 반영되지 않습니다."}
