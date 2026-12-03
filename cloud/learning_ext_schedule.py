"""Class timetable and dated schedule operations (A03) for ``LearningExtensionsService``.

``LearningExtensionsService`` in ``cloud/learning_extensions.py`` inherits ``ClassScheduleMixin``.
Rule: this module never imports ``cloud.learning_extensions`` (that module imports this one).
"""

import re
import uuid
from datetime import date, datetime, timezone

from .identity import IdentityError, grant_is_active
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text
from . import core_store


# A03 weekly timetable and dated activity schedules.
SCHEDULE_KINDS = frozenset({"timetable", "activity", "game", "inquiry", "academic"})
SCHEDULE_DATED_KINDS = frozenset({"activity", "game", "inquiry"})
# CALHOLI: school-calendar days (vacation, closure, ...). Date-only, teacher-only.
SCHEDULE_ALLDAY_KINDS = frozenset({"academic"})
ACADEMIC_TYPES = frozenset({"vacation", "closure", "anniversary", "term_start", "term_end", "other"})
SCHEDULE_ACADEMIC_MAX_DAYS = 120
SCHEDULE_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SCHEDULE_MAX_PERIOD = 12
SCHEDULE_TITLE_LIMIT = 120
SCHEDULE_NOTE_LIMIT = 1000
SCHEDULE_TIME_PATTERN = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")


class ClassScheduleMixin:
    """Class schedules; authorization helpers and audit remain service-owned."""

    # ------------------------------------------------------------------
    # A03 weekly timetable and dated activity schedules
    # ------------------------------------------------------------------
    def _schedule_clock(self, value, label):
        if value in (None, ""):
            return None
        if not isinstance(value, str) or not SCHEDULE_TIME_PATTERN.match(value):
            raise IdentityError(f"{label}을 HH:MM 형식으로 입력해 주세요.", 400, "INVALID_REQUEST")
        return value

    def _schedule_timestamp(self, value, label, required=False):
        if value in (None, ""):
            if required:
                raise IdentityError(f"{label}을 입력해 주세요.", 400, "INVALID_REQUEST")
            return None
        if isinstance(value, datetime):
            parsed = value
        elif isinstance(value, str) and len(value) <= 40:
            try:
                parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            except ValueError:
                raise IdentityError(f"{label}을 ISO 8601 형식으로 입력해 주세요.", 400, "INVALID_REQUEST")
        else:
            raise IdentityError(f"{label}을 확인해 주세요.", 400, "INVALID_REQUEST")
        if parsed.tzinfo is None:
            raise IdentityError(f"{label}에는 시간대를 포함해 주세요.", 400, "INVALID_REQUEST")
        return parsed.astimezone(timezone.utc)

    def _schedule_view(self, doc_id, data, class_name=""):
        return {
            "id": doc_id,
            "class_id": data.get("class_id", ""),
            "class_name": class_name,
            "kind": data.get("kind", ""),
            "title": data.get("title", ""),
            "weekday": data.get("weekday"),
            "period": data.get("period"),
            "start_time": data.get("start_time"),
            "end_time": data.get("end_time"),
            "starts_at": _iso(data.get("starts_at")),
            "ends_at": _iso(data.get("ends_at")),
            "academic_type": data.get("academic_type"),
            "starts_on": data.get("starts_on"),
            "ends_on": data.get("ends_on"),
            "activity_id": data.get("activity_id"),
            "notes": data.get("notes", ""),
            "created_at": _iso(data.get("created_at")),
            "updated_at": _iso(data.get("updated_at")),
        }

    def _schedule_day(self, value, label, required=False):
        if value in (None, ""):
            if required:
                raise IdentityError(f"{label}을 입력해 주세요.", 400, "INVALID_REQUEST")
            return None
        if not isinstance(value, str) or not SCHEDULE_DATE_PATTERN.match(value.strip()):
            raise IdentityError(f"{label}을 YYYY-MM-DD 형식으로 입력해 주세요.", 400, "INVALID_REQUEST")
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            raise IdentityError(f"{label}을 확인해 주세요.", 400, "INVALID_REQUEST")

    def _schedule_teacher_classes(self, actor):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        found = {}
        for snap in core_store.class_collection(self.db).where("owner_id", "==", teacher_id).stream():
            room = snap.to_dict() or {}
            if room.get("active") is True and room.get("status") != "archived":
                found[snap.id] = room
        for snap in (self.db.collection("classTeacherGrants")
                     .where("teacher_id", "==", teacher_id).stream()):
            grant = snap.to_dict() or {}
            class_id = grant.get("class_id")
            if not class_id or class_id in found or not grant_is_active(grant):
                continue
            try:
                found[class_id] = self.identity.authorize_teacher_class(
                    uid, class_id, action="read")
            except IdentityError:
                continue
        return found

    def _schedule_student_classes(self, actor):
        student_id = self._student(actor)
        found = {}
        for snap in (core_store.class_membership_collection(self.db)
                     .where("student_id", "==", student_id).stream()):
            member = snap.to_dict() or {}
            if member.get("active") is not True:
                continue
            class_id = member.get("class_id")
            if not class_id or class_id in found:
                continue
            room_snap = core_store.class_doc(self.db, class_id).get()
            room = room_snap.to_dict() if room_snap.exists else None
            if room and room.get("active") is True and room.get("status") == "active":
                self.identity.authorize_student_class(student_id, class_id)
                found[class_id] = room
        return found

    def list_class_schedules(self, actor, class_id=None):
        class_id = (class_id or "").strip() or None
        if class_id:
            class_id = _safe_id(class_id, "학급")
        role = actor.get("role") if isinstance(actor, dict) else None
        if role == "teacher":
            rooms = self._schedule_teacher_classes(actor)
            if class_id:
                if class_id not in rooms:
                    self._teacher(actor)
                    self.identity.authorize_teacher_class(
                        self._teacher_uid(actor), class_id, action="read")
                rooms = {class_id: rooms.get(class_id) or core_store.class_doc(self.db, class_id).get().to_dict()}
        elif role == "student":
            rooms = self._schedule_student_classes(actor)
            if class_id:
                if class_id not in rooms:
                    raise IdentityError("이 학급의 일정을 볼 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
                rooms = {class_id: rooms[class_id]}
        else:
            raise IdentityError("로그인이 필요합니다.", 401, "UNAUTHENTICATED")

        entries = []
        for cid, room in rooms.items():
            for snap in (self.db.collection("classScheduleEntries")
                         .where("class_id", "==", cid).stream()):
                data = snap.to_dict() or {}
                if role == "student" and data.get("kind") in SCHEDULE_ALLDAY_KINDS:
                    continue  # school-calendar days are a teacher-only view
                entries.append(self._schedule_view(
                    snap.id, data, (room or {}).get("name", "")))
        entries.sort(key=lambda item: (
            item.get("kind") or "", item.get("weekday") or 0, item.get("period") or 0,
            str(item.get("starts_at") or ""), str(item.get("starts_on") or ""),
            str(item.get("created_at") or "")))
        kinds = SCHEDULE_KINDS if role == "teacher" else SCHEDULE_KINDS - SCHEDULE_ALLDAY_KINDS
        limits = {
            "max_period": SCHEDULE_MAX_PERIOD,
            "title_limit": SCHEDULE_TITLE_LIMIT,
            "note_limit": SCHEDULE_NOTE_LIMIT,
            "kinds": sorted(kinds),
            "dated_kinds": sorted(SCHEDULE_DATED_KINDS),
        }
        if role == "teacher":
            limits["allday_kinds"] = sorted(SCHEDULE_ALLDAY_KINDS)
            limits["academic_types"] = sorted(ACADEMIC_TYPES)
            limits["academic_max_days"] = SCHEDULE_ACADEMIC_MAX_DAYS
        return {
            "entries": entries,
            "classes": [{"id": cid, "name": (room or {}).get("name", "")}
                        for cid, room in rooms.items()],
            "limits": limits,
        }

    def _schedule_academic_fields(self, payload):
        """Validate an academic entry; returns (academic_type, starts_on, ends_on) (save_class_schedule)."""
        academic_type = payload.get("academic_type")
        if not isinstance(academic_type, str) or academic_type not in ACADEMIC_TYPES:
            raise IdentityError("학사 일정의 세부 종류를 확인해 주세요.", 400, "INVALID_REQUEST")
        first_day = self._schedule_day(payload.get("starts_on"), "시작 날짜", True)
        last_day = self._schedule_day(payload.get("ends_on"), "끝 날짜") or first_day
        if last_day < first_day:
            raise IdentityError("끝 날짜는 시작 날짜와 같거나 이후여야 합니다.", 400, "INVALID_REQUEST")
        if (last_day - first_day).days + 1 > SCHEDULE_ACADEMIC_MAX_DAYS:
            raise IdentityError(f"학사 일정은 최대 {SCHEDULE_ACADEMIC_MAX_DAYS}일까지 넣을 수 있습니다.", 400, "INVALID_REQUEST")
        starts_on, ends_on = first_day.isoformat(), last_day.isoformat()
        return academic_type, starts_on, ends_on

    def _schedule_timetable_fields(self, payload):
        """Validate a timetable entry; returns (weekday, period, start_time, end_time, activity_id) (save_class_schedule)."""
        if type(payload.get("weekday")) is not int or not 1 <= payload["weekday"] <= 7:
            raise IdentityError("요일을 월요일부터 일요일 사이에서 선택해 주세요.", 400, "INVALID_REQUEST")
        if type(payload.get("period")) is not int or not 1 <= payload["period"] <= SCHEDULE_MAX_PERIOD:
            raise IdentityError(f"교시를 1~{SCHEDULE_MAX_PERIOD} 사이에서 선택해 주세요.", 400, "INVALID_REQUEST")
        weekday, period = payload["weekday"], payload["period"]
        start_time = self._schedule_clock(payload.get("start_time"), "시작 시각")
        end_time = self._schedule_clock(payload.get("end_time"), "종료 시각")
        if (start_time is None) != (end_time is None):
            raise IdentityError("시간표 시작과 종료 시각을 함께 입력해 주세요.", 400, "INVALID_REQUEST")
        if start_time and end_time <= start_time:
            raise IdentityError("종료 시각은 시작 시각 이후여야 합니다.", 400, "INVALID_REQUEST")
        activity_id = (payload.get("activity_id") or "").strip()[:128] or None
        return weekday, period, start_time, end_time, activity_id

    def _schedule_event_fields(self, payload):
        """Validate a timed entry; returns (starts_at, ends_at, activity_id) (save_class_schedule)."""
        starts_at = self._schedule_timestamp(payload.get("starts_at"), "일정 시작 시각", True)
        ends_at = self._schedule_timestamp(payload.get("ends_at"), "일정 종료 시각")
        if ends_at and ends_at <= starts_at:
            raise IdentityError("일정 종료 시각은 시작 시각 이후여야 합니다.", 400, "INVALID_REQUEST")
        raw_activity = payload.get("activity_id")
        if raw_activity is not None and not isinstance(raw_activity, str):
            raise IdentityError("연결 활동 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        activity_id = (raw_activity or "").strip()[:128] or None
        return starts_at, ends_at, activity_id

    def _check_schedule_duplicate(self, collection, class_id, kind, entry_id, title, academic_type,
                                  starts_on, weekday, period, starts_at, activity_id):
        """Refuse an entry that duplicates an existing one in the class (save_class_schedule)."""
        if kind == "academic":
            for snap in (collection.where("class_id", "==", class_id)
                         .where("kind", "==", "academic").stream()):
                data = snap.to_dict() or {}
                if (snap.id != entry_id and data.get("academic_type") == academic_type
                        and data.get("starts_on") == starts_on and data.get("title") == title):
                    raise IdentityError("같은 날짜에 동일한 학사 일정이 이미 있습니다.", 409, "CONFLICT")
        elif kind == "timetable":
            for snap in (collection.where("class_id", "==", class_id)
                         .where("kind", "==", "timetable").stream()):
                data = snap.to_dict() or {}
                if snap.id != entry_id and data.get("weekday") == weekday and data.get("period") == period:
                    raise IdentityError("같은 요일·교시에 이미 일정이 있습니다.", 409, "CONFLICT")
        else:
            for snap in (collection.where("class_id", "==", class_id)
                         .where("kind", "==", kind).stream()):
                data = snap.to_dict() or {}
                if snap.id == entry_id:
                    continue
                if _iso(data.get("starts_at")) != starts_at.isoformat():
                    continue
                if (activity_id and data.get("activity_id") == activity_id) or (
                        not activity_id and data.get("title") == title):
                    raise IdentityError("같은 시각에 동일한 일정이 이미 있습니다.", 409, "CONFLICT")

    def save_class_schedule(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        self.identity.authorize_teacher_class(uid, class_id, action="assign")
        kind = payload.get("kind")
        if kind not in SCHEDULE_KINDS:
            raise IdentityError("일정 종류를 확인해 주세요.", 400, "INVALID_REQUEST")
        title = _text(payload.get("title"), "일정 제목", SCHEDULE_TITLE_LIMIT)
        notes = payload.get("notes") or ""
        if not isinstance(notes, str) or len(notes) > SCHEDULE_NOTE_LIMIT:
            raise IdentityError("일정 메모를 확인해 주세요.", 400, "INVALID_REQUEST")
        entry_id = (payload.get("id") or "").strip() or None
        if entry_id is not None:
            entry_id = _safe_id(entry_id, "일정")

        weekday = period = None
        start_time = end_time = starts_at = ends_at = activity_id = None
        academic_type = starts_on = ends_on = None
        if kind == "academic":
            academic_type, starts_on, ends_on = self._schedule_academic_fields(payload)
        elif kind == "timetable":
            weekday, period, start_time, end_time, activity_id = self._schedule_timetable_fields(payload)
        else:
            starts_at, ends_at, activity_id = self._schedule_event_fields(payload)

        now = datetime.now(timezone.utc)
        collection = self.db.collection("classScheduleEntries")
        existing = collection.document(entry_id).get() if entry_id else None
        existing_data = existing.to_dict() if existing and existing.exists else None
        if entry_id and not existing_data:
            raise IdentityError("수정할 일정을 찾을 수 없습니다.", 404, "NOT_FOUND")
        if existing_data and existing_data.get("class_id") != class_id:
            raise IdentityError("일정의 학급을 변경할 수 없습니다.", 409, "CONFLICT")
        self._check_schedule_duplicate(
            collection, class_id, kind, entry_id, title, academic_type,
            starts_on, weekday, period, starts_at, activity_id)
        saved_id = entry_id or uuid.uuid4().hex
        record = {
            "class_id": class_id,
            "owner_id": (existing_data or {}).get("owner_id") or teacher_id,
            "created_by": (existing_data or {}).get("created_by") or teacher_id,
            "kind": kind,
            "title": title,
            "weekday": weekday,
            "period": period,
            "start_time": start_time,
            "end_time": end_time,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "academic_type": academic_type,
            "starts_on": starts_on,
            "ends_on": ends_on,
            "activity_id": activity_id,
            "notes": notes,
            "created_at": (existing_data or {}).get("created_at") or now,
            "updated_at": now,
        }
        collection.document(saved_id).set(record)
        self._create_audit(teacher_id, "schedule_save", "class", class_id,
                           {"schedule_id": saved_id, "kind": kind})
        room = self.identity.authorize_teacher_class(uid, class_id, action="read")
        return {"id": saved_id, "entry": self._schedule_view(saved_id, record, room.get("name", ""))}

    def delete_class_schedule(self, actor, payload):
        teacher_id = self._teacher(actor)
        uid = self._teacher_uid(actor)
        class_id = _safe_id(payload.get("class_id"), "학급")
        self.identity.authorize_teacher_class(uid, class_id, action="assign")
        entry_id = _safe_id(payload.get("id"), "일정")
        snap = self.db.collection("classScheduleEntries").document(entry_id).get()
        data = snap.to_dict() if snap.exists else None
        if not data or data.get("class_id") != class_id:
            raise IdentityError("삭제할 일정을 찾을 수 없습니다.", 404, "NOT_FOUND")
        snap.reference.delete()
        self._create_audit(teacher_id, "schedule_delete", "class", class_id,
                           {"schedule_id": entry_id, "kind": data.get("kind")})
        return {"id": entry_id, "status": "deleted"}
