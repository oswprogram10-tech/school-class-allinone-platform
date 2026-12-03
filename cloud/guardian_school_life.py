"""Guardian view of attendance and class notes, and guardian-sent absence notices (Z7).

Online only. Every guardian read starts at ``GuardianEngagementService._require_guardian_link`` and
uses only that link's class, student and teacher. Responses never carry scores, teacher feedback,
other students, absence reasons or who recorded an attendance row.

A guardian notice never changes attendance by itself. The class owner confirms it and, only on the
explicit apply step, one transaction writes the attendance document (same shape as
``AttendanceService.save``), appends one ``attendanceChanges`` row and marks the notice applied.
"""
import re
import unicodedata
import uuid
from datetime import date, datetime, timedelta, timezone

from .attendance import (ATTENDANCE_STATUSES, DISCLAIMER as ATTENDANCE_DISCLAIMER, KST,
                         AttendanceService, _record_id, today_kst)
from .identity import IdentityError
from . import core_store


NOTICE_KINDS = {"absent": "결석", "late": "지각", "early_leave": "조퇴"}
NOTICE_STATUS_LABELS = {"submitted": "보냄", "acknowledged": "선생님 확인",
                        "applied": "출결 반영됨", "cancelled": "취소함"}
OPEN_STATUSES = ("submitted", "acknowledged")
NOTE_MAX = 200
DAILY_NOTICE_LIMIT = 5
NOTICE_PAST_DAYS = 7
NOTICE_FUTURE_DAYS = 30
MAX_RANGE_DAYS = 62
MAX_TEACHER_ROWS = 500
MONTHS_BACK = 6
NOTES_DAYS = 30
TASK_DUE_GRACE_DAYS = 14
MAX_NOTE_ROWS = 30
ANNOUNCEMENT_BODY_MAX = 2000
TASK_DESCRIPTION_MAX = 1000
RECENT_NOTICE_DAYS = 60
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
MONTH_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
TASK_STATE_LABELS = {"assigned": "해야 함", "completed": "완료", "verified": "완료",
                     "needs_revision": "다시 하기", "exempted": "면제", "cancelled": "면제"}


def _now():
    return datetime.now(timezone.utc)


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else value


def _as_datetime(value):
    """Firestore timestamps and ISO strings both become aware datetimes; anything else is None."""
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str) and value:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None


def _kst_date(value):
    stamp = _as_datetime(value)
    return stamp.astimezone(KST).date() if stamp else None


def _parse_day(value, label="날짜"):
    if not isinstance(value, str):
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_DATE")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise IdentityError(f"{label}은(는) YYYY-MM-DD 형식이어야 합니다.", 400, "INVALID_DATE") from None
    if parsed.isoformat() != value:
        raise IdentityError(f"{label}은(는) YYYY-MM-DD 형식이어야 합니다.", 400, "INVALID_DATE")
    return parsed


def _notice_window():
    today = today_kst()
    return today - timedelta(days=NOTICE_PAST_DAYS), today + timedelta(days=NOTICE_FUTURE_DAYS)


def _id(value, label):
    if not isinstance(value, str) or not 1 <= len(value) <= 128:
        raise IdentityError(f"{label}을(를) 확인해 주세요.", 400, "INVALID_REQUEST")
    return value.strip()


def _revision(value):
    if type(value) is not int or value < 0:
        raise IdentityError("화면에서 읽은 차수를 함께 보내 주세요. 새로고침한 뒤 다시 시도해 주세요.",
                            400, "EXPECTED_REVISION_REQUIRED")
    return value


def _note(value):
    if value in (None, ""):
        return ""
    if not isinstance(value, str) or len(value.strip()) > NOTE_MAX:
        raise IdentityError(f"메모는 {NOTE_MAX}자 이하로 적어 주세요.", 400, "INVALID_REQUEST")
    if any(unicodedata.category(char) == "Cc" for char in value):
        raise IdentityError("메모에는 줄바꿈이나 제어 문자를 넣을 수 없습니다.", 400, "INVALID_REQUEST")
    return value.strip()


class GuardianSchoolLifeService:
    """Attendance and class-note views for guardians plus the notice workflow for the teacher."""

    def __init__(self, identity, guardian_engagement, attendance=None):
        self.identity = identity
        self.db = identity.db
        self.engagement = guardian_engagement
        self.attendance = attendance or AttendanceService(identity)

    # ------------------------------------------------------------------
    # Guardian: attendance by month
    # ------------------------------------------------------------------

    def _month_range(self, value):
        today = today_kst()
        if value in (None, ""):
            year, month = today.year, today.month
        else:
            match = MONTH_RE.match(value) if isinstance(value, str) else None
            if not match:
                raise IdentityError("월은 YYYY-MM 형식이어야 합니다.", 400, "INVALID_MONTH")
            year, month = int(match.group(1)), int(match.group(2))
        back = (today.year * 12 + today.month) - (year * 12 + month)
        if not 0 <= back <= MONTHS_BACK:
            raise IdentityError("이번 달부터 6개월 전까지만 볼 수 있습니다.", 400, "INVALID_MONTH")
        return f"{year:04d}-{month:02d}"

    def guardian_attendance(self, guardian, link_id, month=None):
        link = self.engagement._require_guardian_link(guardian, link_id)
        month = self._month_range(month)
        days = []
        for snap in self.db.collection("attendanceRecords").where(
                "class_id", "==", link["class_id"]).stream():
            row = snap.to_dict() or {}
            if (row.get("student_id") != link["student_id"]
                    or row.get("teacher_id") != link["teacher_id"]
                    or row.get("status") not in ATTENDANCE_STATUSES
                    or not isinstance(row.get("date"), str) or not row["date"].startswith(month + "-")):
                continue
            days.append({"date": row["date"], "status": row["status"],
                         "status_label": ATTENDANCE_STATUSES[row["status"]]})
        days.sort(key=lambda item: item["date"])
        counts = {status: 0 for status in ("absent", "late", "early_leave", "present")}
        for item in days:
            counts[item["status"]] += 1
        return {"month": month, "days": days, "counts": counts, "disclaimer": ATTENDANCE_DISCLAIMER}

    # ------------------------------------------------------------------
    # Guardian: announcements and task guidance
    # ------------------------------------------------------------------

    def guardian_class_notes(self, guardian, link_id):
        link = self.engagement._require_guardian_link(guardian, link_id)
        class_id, student_id = link["class_id"], link["student_id"]
        now = _now()
        recent_cutoff = now - timedelta(days=NOTES_DAYS)
        announcements = []
        for snap in self.db.collection("announcements").where("class_id", "==", class_id).stream():
            row = snap.to_dict() or {}
            published = _as_datetime(row.get("published_at"))
            if row.get("status") != "published" or not published or published < recent_cutoff:
                continue
            announcements.append((published, {
                "id": snap.id, "title": str(row.get("title") or "")[:200],
                "body": str(row.get("content") or "")[:ANNOUNCEMENT_BODY_MAX],
                "published_at": published.isoformat()}))
        announcements.sort(key=lambda pair: pair[0], reverse=True)

        due_cutoff = now - timedelta(days=TASK_DUE_GRACE_DAYS)
        tasks = []
        for snap in self.db.collection("generalTasks").where("class_id", "==", class_id).stream():
            row = snap.to_dict() or {}
            if row.get("status") != "published":
                continue
            if row.get("target_type") == "selected" and student_id not in (row.get("target_student_ids") or []):
                continue
            due = _as_datetime(row.get("due_at"))
            if due and due < due_cutoff:
                continue
            record_snap = self.db.collection("generalTaskRecords").document(f"{snap.id}__{student_id}").get()
            record = record_snap.to_dict() if record_snap.exists else None
            state = TASK_STATE_LABELS.get((record or {}).get("status", "assigned"), "해야 함")
            tasks.append((due, {
                "id": snap.id, "title": str(row.get("title") or "")[:200],
                "description": str(row.get("description") or "")[:TASK_DESCRIPTION_MAX],
                "due_at": due.isoformat() if due else None, "student_state": state}))
        tasks.sort(key=lambda pair: (pair[0] is None, pair[0] or now))
        return {"announcements": [item for _, item in announcements[:MAX_NOTE_ROWS]],
                "tasks": [item for _, item in tasks[:MAX_NOTE_ROWS]]}

    # ------------------------------------------------------------------
    # Guardian: absence / late / early-leave notices
    # ------------------------------------------------------------------

    def _guardian_view(self, row, notice_id):
        status = row.get("status")
        return {"id": notice_id, "kind": row.get("kind"), "kind_label": NOTICE_KINDS.get(row.get("kind")),
                "date": row.get("date"), "time": row.get("time"), "note": row.get("note") or "",
                "status": status, "status_label": NOTICE_STATUS_LABELS.get(status, ""),
                "revision": int(row.get("revision", 0) or 0),
                "created_at": _iso(row.get("created_at")),
                "can_cancel": status in OPEN_STATUSES}

    def create_notice(self, guardian, payload):
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        link = self.engagement._require_guardian_link(guardian, payload.get("link_id"))
        kind = payload.get("kind")
        if kind not in NOTICE_KINDS:
            raise IdentityError("결석·지각·조퇴 중에서 선택해 주세요.", 400, "INVALID_REQUEST")
        day = _parse_day(payload.get("date"))
        first, last = _notice_window()
        if not first <= day <= last:
            raise IdentityError("오늘 7일 전부터 30일 뒤까지의 날짜만 알릴 수 있습니다.", 400, "INVALID_DATE")
        time_value = None
        if kind in {"late", "early_leave"} and payload.get("time") not in (None, ""):
            time_value = payload.get("time")
            if not isinstance(time_value, str) or not TIME_RE.match(time_value):
                raise IdentityError("시각은 HH:MM 형식으로 적어 주세요.", 400, "INVALID_REQUEST")
        note = _note(payload.get("note"))
        now = _now()
        today = today_kst()
        notice_id = uuid.uuid4().hex
        ref = self.db.collection("guardianAbsenceNotices").document(notice_id)
        query = self.db.collection("guardianAbsenceNotices").where("link_id", "==", link["id"])
        row = {"id": notice_id, "link_id": link["id"], "link_revision": link.get("link_revision"),
               "guardian_uid": link["guardian_uid"], "class_id": link["class_id"],
               "student_id": link["student_id"], "teacher_id": link["teacher_id"],
               "kind": kind, "date": day.isoformat(), "time": time_value, "note": note,
               "status": "submitted", "revision": 1, "created_at": now, "updated_at": now,
               "acknowledged_at": None, "acknowledged_by": None, "applied_at": None,
               "applied_by": None, "cancelled_at": None}

        @self.identity._transactional
        def write(tx):
            sent_today = 0
            for snap in query.stream(transaction=tx):
                other = snap.to_dict() or {}
                if _kst_date(other.get("created_at")) == today:
                    sent_today += 1
                if (other.get("date") == row["date"] and other.get("kind") == kind
                        and other.get("status") in OPEN_STATUSES):
                    raise IdentityError("같은 날 같은 알림이 이미 있습니다.", 409, "NOTICE_DUPLICATE")
            if sent_today >= DAILY_NOTICE_LIMIT:
                raise IdentityError("하루에 보낼 수 있는 알림은 5건까지입니다. 내일 다시 보내거나 메시지로 알려 주세요.",
                                    429, "NOTICE_RATE_LIMIT")
            tx.create(ref, row)

        write(self.db.transaction())
        return {"status": "submitted", "notice": self._guardian_view(row, notice_id),
                "message": "선생님께 알렸습니다. 선생님이 확인하면 상태가 바뀝니다."}

    def guardian_notices(self, guardian, link_id):
        link = self.engagement._require_guardian_link(guardian, link_id)
        cutoff = _now() - timedelta(days=RECENT_NOTICE_DAYS)
        rows = []
        for snap in self.db.collection("guardianAbsenceNotices").where("link_id", "==", link["id"]).stream():
            row = snap.to_dict() or {}
            created = _as_datetime(row.get("created_at"))
            if (row.get("link_revision") != link.get("link_revision")
                    or row.get("guardian_uid") != guardian.get("id") or not created or created < cutoff):
                continue
            rows.append((created, self._guardian_view(row, snap.id)))
        rows.sort(key=lambda pair: pair[0], reverse=True)
        return {"notices": [item for _, item in rows]}

    def cancel_notice(self, guardian, payload):
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        notice_id = _id(payload.get("id"), "알림")
        revision = _revision(payload.get("revision"))
        ref = self.db.collection("guardianAbsenceNotices").document(notice_id)
        snap = ref.get()
        row = snap.to_dict() if snap.exists else None
        if not row or row.get("guardian_uid") != guardian.get("id"):
            raise IdentityError("알림을 찾을 수 없습니다.", 404, "NOT_FOUND")
        link = self.engagement._require_guardian_link(guardian, row.get("link_id"))
        if row.get("link_revision") != link.get("link_revision"):
            raise IdentityError("알림을 찾을 수 없습니다.", 404, "NOT_FOUND")
        now = _now()
        out = {}

        @self.identity._transactional
        def write(tx):
            current_snap = ref.get(transaction=tx)
            current = current_snap.to_dict() if current_snap.exists else None
            if not current:
                raise IdentityError("알림을 찾을 수 없습니다.", 404, "NOT_FOUND")
            if current.get("status") == "applied":
                raise IdentityError("선생님이 이미 출결에 반영했습니다. 메시지로 알려 주세요.",
                                    409, "NOTICE_ALREADY_APPLIED")
            if current.get("status") != "submitted" and current.get("status") != "acknowledged":
                raise IdentityError("이미 취소한 알림입니다.", 409, "NOTICE_STATE_CHANGED")
            if int(current.get("revision", 0) or 0) != revision:
                raise IdentityError("알림 상태가 바뀌었습니다. 새로고침한 뒤 다시 시도해 주세요.",
                                    409, "NOTICE_REVISION_CONFLICT")
            updated = {**current, "status": "cancelled", "cancelled_at": now, "updated_at": now,
                       "revision": revision + 1}
            tx.update(ref, {"status": "cancelled", "cancelled_at": now, "updated_at": now,
                            "revision": revision + 1})
            out["row"] = updated

        write(self.db.transaction())
        return {"status": "cancelled", "notice": self._guardian_view(out["row"], notice_id)}

    # ------------------------------------------------------------------
    # Teacher (class owner only)
    # ------------------------------------------------------------------

    def _owner(self, actor, class_id):
        return self.attendance._teacher_class(actor, class_id)

    def _active_link(self, row):
        snap = self.db.collection("guardianLinks").document(str(row.get("link_id") or "-")).get()
        link = snap.to_dict() if snap.exists else None
        return bool(link and link.get("status") == "active"
                    and link.get("link_revision") == row.get("link_revision")
                    and link.get("class_id") == row.get("class_id")
                    and link.get("student_id") == row.get("student_id")
                    and link.get("guardian_uid") == row.get("guardian_uid"))

    def _teacher_view(self, row, notice_id, student_name):
        return {"id": notice_id, "student_id": row.get("student_id"), "student_name": student_name,
                "kind": row.get("kind"), "kind_label": NOTICE_KINDS.get(row.get("kind")),
                "date": row.get("date"), "time": row.get("time"), "note": row.get("note") or "",
                "status": row.get("status"), "status_label": NOTICE_STATUS_LABELS.get(row.get("status"), ""),
                "created_at": _iso(row.get("created_at")),
                "revision": int(row.get("revision", 0) or 0)}

    def teacher_notices(self, actor, class_id, from_value=None, to_value=None):
        teacher_id = self._owner(actor, class_id)
        first, last = _notice_window()
        start = _parse_day(from_value, "시작 날짜") if from_value not in (None, "") else first
        end = _parse_day(to_value, "끝 날짜") if to_value not in (None, "") else last
        if end < start or (end - start).days > MAX_RANGE_DAYS:
            raise IdentityError("조회 기간은 62일 이내여야 합니다.", 400, "INVALID_DATE")
        names = {row["student_id"]: row["name"] for row in self.attendance._students(class_id)}
        link_ok = {}
        rows = []
        for snap in self.db.collection("guardianAbsenceNotices").where("class_id", "==", class_id).stream():
            row = snap.to_dict() or {}
            if (row.get("teacher_id") != teacher_id or row.get("status") == "cancelled"
                    or row.get("student_id") not in names or not isinstance(row.get("date"), str)
                    or not start.isoformat() <= row["date"] <= end.isoformat()):
                continue
            link_id = row.get("link_id")
            if link_id not in link_ok:
                link_ok[link_id] = self._active_link(row)
            if not link_ok[link_id]:
                continue
            rows.append(self._teacher_view(row, snap.id, names[row["student_id"]]))
        rows.sort(key=lambda item: (item["date"], str(item["created_at"] or "")))
        return {"class_id": class_id, "from": start.isoformat(), "to": end.isoformat(),
                "notices": rows[:MAX_TEACHER_ROWS]}

    def _load_for_teacher(self, actor, payload):
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        notice_id = _id(payload.get("id"), "알림")
        revision = _revision(payload.get("revision"))
        ref = self.db.collection("guardianAbsenceNotices").document(notice_id)
        snap = ref.get()
        row = snap.to_dict() if snap.exists else None
        if not row:
            raise IdentityError("알림을 찾을 수 없습니다.", 404, "NOT_FOUND")
        teacher_id = self._owner(actor, row.get("class_id"))
        if row.get("teacher_id") != teacher_id:
            raise IdentityError("알림을 찾을 수 없습니다.", 404, "NOT_FOUND")
        if not self._active_link(row):
            raise IdentityError("보호자 연결이 더 이상 활성 상태가 아닙니다.", 409, "LINK_STATE_CHANGED")
        return ref, row, teacher_id, revision

    def acknowledge(self, actor, payload):
        ref, _, teacher_id, revision = self._load_for_teacher(actor, payload)
        now = _now()

        @self.identity._transactional
        def write(tx):
            snap = ref.get(transaction=tx)
            current = snap.to_dict() if snap.exists else None
            if not current or current.get("teacher_id") != teacher_id:
                raise IdentityError("알림을 찾을 수 없습니다.", 404, "NOT_FOUND")
            if int(current.get("revision", 0) or 0) != revision or current.get("status") != "submitted":
                raise IdentityError("알림 상태가 바뀌었습니다. 새로고침한 뒤 다시 시도해 주세요.",
                                    409, "NOTICE_REVISION_CONFLICT")
            tx.update(ref, {"status": "acknowledged", "acknowledged_at": now, "acknowledged_by": teacher_id,
                            "updated_at": now, "revision": revision + 1})

        write(self.db.transaction())
        return {"status": "acknowledged", "revision": revision + 1}

    def apply(self, actor, payload):
        ref, row, teacher_id, revision = self._load_for_teacher(actor, payload)
        attendance_revision = payload.get("attendance_revision")
        if type(attendance_revision) is not int or attendance_revision < 0:
            raise IdentityError("화면에서 읽은 출결 기록 차수를 함께 보내 주세요. 새로고침한 뒤 다시 시도해 주세요.",
                                400, "EXPECTED_REVISION_REQUIRED")
        day = _parse_day(row.get("date"))
        if day > today_kst():
            raise IdentityError("알림 날짜가 지나야 출결에 반영할 수 있습니다.", 409, "NOTICE_DATE_NOT_REACHED")
        class_id, student_id, kind = row["class_id"], row["student_id"], row["kind"]
        if kind not in ATTENDANCE_STATUSES:
            raise IdentityError("알림 종류를 확인할 수 없습니다.", 409, "NOTICE_STATE_CHANGED")
        student = next((item for item in self.attendance._students(class_id)
                        if item["student_id"] == student_id), None)
        if not student:
            raise IdentityError("현재 학급 학생만 출결을 기록할 수 있습니다.", 403, "CLASS_ACCESS_DENIED")
        day_text = day.isoformat()
        now = _now()
        record_ref = self.db.collection("attendanceRecords").document(_record_id(class_id, day_text, student_id))
        change_ref = self.db.collection("attendanceChanges").document(uuid.uuid4().hex)
        audit_ref = core_store.audit_log_doc(self.db, uuid.uuid4().hex)
        outcome = {}

        @self.identity._transactional
        def write(tx):
            outcome.clear()
            # All reads first: a stale notice or attendance revision rejects the whole apply.
            notice_snap = ref.get(transaction=tx)
            current = notice_snap.to_dict() if notice_snap.exists else None
            if not current or current.get("teacher_id") != teacher_id:
                raise IdentityError("알림을 찾을 수 없습니다.", 404, "NOT_FOUND")
            if (int(current.get("revision", 0) or 0) != revision
                    or current.get("status") not in OPEN_STATUSES):
                raise IdentityError("알림 상태가 바뀌었습니다. 새로고침한 뒤 다시 시도해 주세요.",
                                    409, "NOTICE_REVISION_CONFLICT")
            record_snap = record_ref.get(transaction=tx)
            record = record_snap.to_dict() if record_snap.exists else None
            if record and record.get("teacher_id") != teacher_id:
                raise IdentityError("출결 기록 소유자를 확인할 수 없습니다.", 409, "ATTENDANCE_OWNER_CONFLICT")
            if int((record or {}).get("revision", 0) or 0) != attendance_revision:
                raise IdentityError("다른 창에서 출결이 바뀌었습니다. 최신 기록을 다시 확인한 뒤 반영해 주세요.",
                                    409, "ATTENDANCE_REVISION_CONFLICT")
            if (record or {}).get("status") != kind:
                outcome["record"] = self.attendance._write_status_tx(
                    tx, teacher_id=teacher_id, class_id=class_id, day=day_text, student_id=student_id,
                    student_name=student["name"], status=kind, row=record, ref=record_ref,
                    change_ref=change_ref, now=now)
            tx.update(ref, {"status": "applied", "applied_at": now, "applied_by": teacher_id,
                            "updated_at": now, "revision": revision + 1})
            tx.create(audit_ref, {
                "actor_id": teacher_id, "action": "absence_notice_applied",
                "target_type": "guardian_absence_notice", "target_id": ref.id,
                "details": {"class_id": class_id, "student_id": student_id, "date": day_text,
                            "kind": kind, "attendance_changed": "record" in outcome,
                            "records_reference_only": True},
                "created_at": now})

        write(self.db.transaction())
        changed = outcome.get("record")
        return {"status": "applied", "revision": revision + 1, "date": day_text,
                "attendance_changed": bool(changed),
                "attendance_revision": (changed or {}).get("revision", attendance_revision),
                "disclaimer": ATTENDANCE_DISCLAIMER,
                "message": "출결 참고 기록에 반영했습니다. 학교의 공식 출결 시스템에는 반영되지 않습니다."}
