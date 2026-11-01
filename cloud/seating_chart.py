"""Teacher-controlled classroom seating and group plan (B12).

The plan is manual. The server never infers relationships, personality, grades
or support needs, and it never recommends a seating or group arrangement.
Random fill is a client-side convenience that must be labelled "random" and is
only stored after the teacher reviews and saves it.

Students see only their own seat and group. The teacher-only records contain no
medical, behavioural or personality notes, and the plan is not connected to
grades, points, assignments or support access.
"""
import uuid
from datetime import datetime, timezone

from .identity import IdentityError
from .learning_common import iso as _iso, safe_id as _safe_id, text as _text

PLANS = "seatingPlans"

MAX_ROWS = 12
MAX_COLS = 12
MAX_SEATS = 144
MAX_GROUPS = 12
MAX_STUDENTS = 200
MAX_HISTORY = 10
MAX_REVISION = 1_000_000
GROUP_NAME_LIMIT = 30


def _now():
    return datetime.now(timezone.utc)


def _int(value, label, minimum, maximum):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise IdentityError(f"{label}을(를) 숫자로 입력해 주세요.", 400, "INVALID_REQUEST")
    if isinstance(value, bool) or not (minimum <= number <= maximum):
        raise IdentityError(f"{label} 범위를 확인해 주세요.", 400, "INVALID_REQUEST")
    return number


def _seat(row, col):
    return {"row": row, "col": col}


def _seat_key(row, col):
    return f"{row}-{col}"


def _parse_seat_key(value, rows, cols):
    if not isinstance(value, str):
        raise IdentityError("빈 좌석 표시를 확인해 주세요.", 400, "INVALID_REQUEST")
    parts = value.split("-")
    if len(parts) != 2:
        raise IdentityError("빈 좌석 표시를 확인해 주세요.", 400, "INVALID_REQUEST")
    row = _int(parts[0], "행", 1, rows)
    col = _int(parts[1], "열", 1, cols)
    return row, col


def _layout(value):
    if not isinstance(value, dict):
        raise IdentityError("좌석 배치 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
    rows = _int(value.get("rows"), "행", 1, MAX_ROWS)
    cols = _int(value.get("cols"), "열", 1, MAX_COLS)
    if rows * cols > MAX_SEATS:
        raise IdentityError(f"좌석은 한 학급에 {MAX_SEATS}개까지 만들 수 있습니다.",
                            400, "SEATING_LIMIT_REACHED")
    blocked_value = value.get("blocked") or []
    if not isinstance(blocked_value, list):
        raise IdentityError("빈 좌석 표시를 확인해 주세요.", 400, "INVALID_REQUEST")
    blocked = []
    for item in blocked_value:
        row, col = _parse_seat_key(item, rows, cols)
        blocked.append(_seat_key(row, col))
    blocked.sort(key=lambda key: tuple(int(part) for part in key.split("-")))
    return {"rows": rows, "cols": cols, "blocked": list(dict.fromkeys(blocked))}


def _assignments(value, layout):
    if not isinstance(value, list) or len(value) > MAX_STUDENTS:
        raise IdentityError(f"좌석 배정은 {MAX_STUDENTS}명까지 저장할 수 있습니다.",
                            400, "SEATING_LIMIT_REACHED")
    blocked = set(layout["blocked"])
    students, seats, rows = set(), set(), []
    for item in value:
        if not isinstance(item, dict):
            raise IdentityError("좌석 배정 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
        student_id = _safe_id(item.get("student_id"), "학생 ID")
        row = _int(item.get("row"), "행", 1, layout["rows"])
        col = _int(item.get("col"), "열", 1, layout["cols"])
        key = _seat_key(row, col)
        if key in blocked:
            raise IdentityError("빈 좌석으로 표시한 자리에는 학생을 배치할 수 없습니다.",
                                400, "SEATING_SEAT_BLOCKED")
        if student_id in students:
            raise IdentityError("한 학생은 한 좌석에만 배치할 수 있습니다.",
                                400, "SEATING_DUPLICATE_STUDENT")
        if key in seats:
            raise IdentityError("한 좌석에는 한 학생만 배치할 수 있습니다.",
                                400, "SEATING_DUPLICATE_SEAT")
        students.add(student_id)
        seats.add(key)
        rows.append({"student_id": student_id, "row": row, "col": col})
    return rows


def _groups(value):
    if not isinstance(value, list) or len(value) > MAX_GROUPS:
        raise IdentityError(f"모둠은 한 학급에 {MAX_GROUPS}개까지 만들 수 있습니다.",
                            400, "SEATING_LIMIT_REACHED")
    names, ids, members = set(), set(), set()
    rows = []
    for item in value:
        if not isinstance(item, dict):
            raise IdentityError("모둠 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
        name = _text(item.get("name"), "모둠 이름", GROUP_NAME_LIMIT)
        if name.casefold() in names:
            raise IdentityError("같은 이름의 모둠을 두 번 만들 수 없습니다.",
                                400, "SEATING_DUPLICATE_GROUP")
        names.add(name.casefold())
        group_id = item.get("id")
        group_id = _safe_id(group_id, "모둠 ID") if group_id else uuid.uuid4().hex
        if group_id in ids:
            raise IdentityError("모둠 ID를 확인해 주세요.", 400, "INVALID_REQUEST")
        ids.add(group_id)
        member_value = item.get("student_ids") or []
        if not isinstance(member_value, list) or len(member_value) > MAX_STUDENTS:
            raise IdentityError("모둠 학생 정보를 확인해 주세요.", 400, "INVALID_REQUEST")
        group_members = []
        for student_id in member_value:
            student_id = _safe_id(student_id, "학생 ID")
            if student_id in members:
                raise IdentityError("한 학생은 한 모둠에만 속할 수 있습니다.",
                                    400, "SEATING_DUPLICATE_GROUP_MEMBER")
            members.add(student_id)
            group_members.append(student_id)
        rows.append({"id": group_id, "name": name, "student_ids": group_members})
    return rows


def _snapshot(data):
    return {
        "revision": int((data or {}).get("revision") or 0),
        "layout": (data or {}).get("layout") or {},
        "assignments": (data or {}).get("assignments") or [],
        "groups": (data or {}).get("groups") or [],
        "randomized": (data or {}).get("randomized") is True,
        "saved_by": (data or {}).get("updated_by") or "",
        "saved_by_name": (data or {}).get("updated_by_name") or "",
        "saved_at": _iso((data or {}).get("updated_at")),
    }


def _history(current, incoming=None):
    rows = []
    if current:
        rows.append(_snapshot(current))
    for item in incoming or []:
        if isinstance(item, dict):
            rows.append(item)
    return rows[:MAX_HISTORY]


class SeatingChartService:
    """Manual, teacher-owned seating and group plan for one class."""

    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db

    # -- guards ---------------------------------------------------------------

    def _teacher_uid(self, actor):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        profile = self.db.collection("teachers").document(actor["id"]).get()
        if not profile.exists:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        return (profile.to_dict() or {}).get("uid") or actor["id"]

    def _teacher_class(self, actor, class_id, action="read"):
        class_id = _safe_id(class_id, "학급")
        uid = self._teacher_uid(actor)
        room = self.identity.authorize_teacher_class(uid, class_id, action=action, roster=True)
        return class_id, room or {}

    def _owner_class(self, actor, class_id):
        """Class-scoped cleanup is limited to the owner, never a co-teacher."""
        class_id, room = self._teacher_class(actor, class_id, "assign")
        if room.get("owner_id") != actor["id"]:
            raise IdentityError("학급 담당 교사만 좌석표를 정리할 수 있습니다.",
                                403, "ROSTER_OWNER_REQUIRED")
        return class_id, room

    def _student_class(self, actor, class_id):
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        class_id = _safe_id(class_id, "학급")
        self.identity.authorize_student_class(actor["id"], class_id)
        return class_id

    def _class_name(self, class_id):
        snap = self.db.collection("classes").document(class_id).get()
        return (snap.to_dict() or {}).get("name", "") if snap.exists else ""

    def _roster(self, class_id):
        members = []
        for snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
            data = snap.to_dict() or {}
            if data.get("active") is not True:
                continue
            student_id = data.get("student_id")
            if not isinstance(student_id, str) or not student_id:
                continue
            student_snap = self.db.collection("students").document(student_id).get()
            student = student_snap.to_dict() if student_snap.exists else {}
            if (student or {}).get("active") is not True:
                continue
            members.append({"student_id": student_id, "name": student.get("name", "학생"),
                            "number": data.get("number", "")})

        def order(item):
            try:
                return (0, int(item["number"]), item["name"])
            except (TypeError, ValueError):
                return (1, 0, item["name"])

        members.sort(key=order)
        return members

    def _member_ok(self, class_id, student_id, tx=None):
        ref = self.db.collection("classMemberships").document(f"{class_id}__{student_id}")
        snap = ref.get(transaction=tx) if tx is not None else ref.get()
        return snap.exists and (snap.to_dict() or {}).get("active") is True

    def _audit(self, actor_id, action, target_type, target_id, details=None):
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "details": details or {},
            "created_at": _now(),
        })

    # -- views ----------------------------------------------------------------

    def _plan_doc(self, class_id):
        return self.db.collection(PLANS).document(class_id)

    def _layout_view(self, layout):
        layout = layout or {}
        return {
            "rows": int(layout.get("rows") or 5),
            "cols": int(layout.get("cols") or 6),
            "blocked": [key for key in (layout.get("blocked") or []) if isinstance(key, str)],
        }

    def _teacher_state(self, class_id, data, roster):
        data = data or {}
        layout = self._layout_view(data.get("layout"))
        members = {row["student_id"]: row for row in roster}
        assigned = {item.get("student_id"): item for item in (data.get("assignments") or [])
                    if isinstance(item, dict) and item.get("student_id") in members}
        groups = [item for item in (data.get("groups") or []) if isinstance(item, dict)]
        group_of = {}
        for group in groups:
            for student_id in group.get("student_ids") or []:
                if student_id in members:
                    group_of.setdefault(student_id, group.get("id"))
        assignments = []
        for student_id, item in assigned.items():
            member = members.get(student_id, {})
            assignments.append({
                "student_id": student_id,
                "name": member.get("name", "학생"),
                "number": member.get("number", ""),
                "row": int(item.get("row") or 0),
                "col": int(item.get("col") or 0),
            })
        assignments.sort(key=lambda row: (row["row"], row["col"]))
        history = []
        for item in (data.get("history") or [])[:MAX_HISTORY]:
            if not isinstance(item, dict):
                continue
            history.append({
                "revision": int(item.get("revision") or 0),
                "saved_at": _iso(item.get("saved_at")),
                "saved_by_name": item.get("saved_by_name") or "",
                "randomized": item.get("randomized") is True,
                "assignment_count": len(item.get("assignments") or []),
                "group_count": len(item.get("groups") or []),
            })
        group_views = []
        for group in groups:
            group_members = []
            active_ids = [student_id for student_id in group.get("student_ids") or []
                          if student_id in members]
            for student_id in active_ids:
                member = members.get(student_id)
                if member:
                    group_members.append({"student_id": student_id, "name": member["name"],
                                          "number": member.get("number", "")})
            group_views.append({"id": group.get("id"), "name": group.get("name") or "",
                                "student_ids": active_ids,
                                "members": group_members})
        roster_rows = []
        for member in roster:
            student_id = member["student_id"]
            seat = assigned.get(student_id) or {}
            roster_rows.append({
                "student_id": student_id,
                "name": member["name"],
                "number": member.get("number", ""),
                "row": int(seat.get("row") or 0) or None,
                "col": int(seat.get("col") or 0) or None,
                "group_id": group_of.get(student_id),
            })
        return {
            "role": "teacher",
            "class_id": class_id,
            "class_name": self._class_name(class_id),
            "layout": layout,
            "assignments": assignments,
            "groups": group_views,
            "roster": roster_rows,
            "revision": int(data.get("revision") or 0),
            "randomized": data.get("randomized") is True,
            "updated_at": _iso(data.get("updated_at")),
            "history": history,
        }

    def _student_state(self, class_id, data, student_id):
        data = data or {}
        seat = next((item for item in (data.get("assignments") or [])
                     if isinstance(item, dict) and item.get("student_id") == student_id), None)
        group = next((item for item in (data.get("groups") or [])
                      if isinstance(item, dict) and student_id in (item.get("student_ids") or [])), None)
        return {
            "role": "student",
            "class_id": class_id,
            "class_name": self._class_name(class_id),
            "seat": (_seat(int(seat.get("row") or 0), int(seat.get("col") or 0)) if seat else None),
            "group": ({"id": group.get("id"), "name": group.get("name") or ""} if group else None),
            "randomized": data.get("randomized") is True,
            "updated_at": _iso(data.get("updated_at")),
        }

    # -- reads ----------------------------------------------------------------

    def get_state(self, actor, class_id):
        if not isinstance(actor, dict) or not actor.get("role"):
            raise IdentityError("인증 정보가 필요합니다.", 401, "UNAUTHORIZED")
        class_id = _safe_id(class_id, "학급")
        if actor.get("role") == "teacher":
            class_id, _ = self._teacher_class(actor, class_id, "read")
            snap = self._plan_doc(class_id).get()
            return self._teacher_state(class_id, snap.to_dict() if snap.exists else None,
                                       self._roster(class_id))
        if actor.get("role") == "student":
            class_id = self._student_class(actor, class_id)
            snap = self._plan_doc(class_id).get()
            return self._student_state(class_id, snap.to_dict() if snap.exists else None, actor["id"])
        raise IdentityError("권한이 없습니다.", 403, "AUTH_REQUIRED")

    # -- writes ---------------------------------------------------------------

    def save_plan(self, actor, payload):
        class_id, _ = self._teacher_class(actor, payload.get("class_id"), "assign")
        layout = _layout(payload.get("layout"))
        assignments = _assignments(payload.get("assignments") or [], layout)
        groups = _groups(payload.get("groups") or [])
        expected = _int(payload.get("expected_revision"), "배치 버전", 0, MAX_REVISION)
        randomized = payload.get("randomized") is True
        referenced = {item["student_id"] for item in assignments}
        for group in groups:
            referenced.update(group["student_ids"])
        row = {
            "id": class_id,
            "class_id": class_id,
            "layout": layout,
            "assignments": assignments,
            "groups": groups,
            "randomized": randomized,
            "updated_by": actor["id"],
            "updated_by_name": actor.get("name", ""),
            "updated_at": _now(),
        }
        now_row = dict(row)
        ref = self._plan_doc(class_id)
        transaction = self.db.transaction()

        @self.identity._transactional
        def run(tx):
            snap = ref.get(transaction=tx)
            current = snap.to_dict() if snap.exists else {}
            revision = int(current.get("revision") or 0)
            if expected != revision:
                raise IdentityError(
                    f"다른 화면에서 먼저 저장했습니다. 현재 버전은 {revision}입니다. 새로 고친 뒤 다시 저장해 주세요.",
                    409, "SEATING_REVISION_CONFLICT")
            for student_id in referenced:
                if not self._member_ok(class_id, student_id, tx=tx):
                    raise IdentityError("현재 학급 학생이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
            now_row["revision"] = revision + 1
            now_row["history"] = _history(current, current.get("history"))
            tx.set(ref, now_row)

        run(transaction)
        self._audit(actor["id"], "seating_plan_saved", "class", class_id,
                    {"revision": now_row["revision"], "assignment_count": len(assignments),
                     "group_count": len(groups), "randomized": randomized})
        return {"status": "saved", "revision": now_row["revision"],
                "randomized": randomized,
                "state": self.get_state(actor, class_id)}

    def restore_plan(self, actor, payload):
        class_id, _ = self._teacher_class(actor, payload.get("class_id"), "assign")
        expected = _int(payload.get("expected_revision"), "배치 버전", 0, MAX_REVISION)
        source = _int(payload.get("revision"), "복원 버전", 1, MAX_REVISION)
        ref = self._plan_doc(class_id)
        result = {}
        transaction = self.db.transaction()

        @self.identity._transactional
        def run(tx):
            snap = ref.get(transaction=tx)
            current = snap.to_dict() if snap.exists else {}
            revision = int(current.get("revision") or 0)
            if expected != revision:
                raise IdentityError(
                    f"다른 화면에서 먼저 저장했습니다. 현재 버전은 {revision}입니다. 새로 고친 뒤 다시 시도해 주세요.",
                    409, "SEATING_REVISION_CONFLICT")
            target = next((item for item in (current.get("history") or [])
                           if isinstance(item, dict) and int(item.get("revision") or 0) == source), None)
            if not target:
                raise IdentityError("복원할 배치 기록을 찾을 수 없습니다.",
                                    404, "SEATING_REVISION_NOT_FOUND")
            layout = _layout(target.get("layout") or {})
            assignments = _assignments(target.get("assignments") or [], layout)
            groups = _groups(target.get("groups") or [])
            referenced = {item["student_id"] for item in assignments}
            for group in groups:
                referenced.update(group["student_ids"])
            for student_id in referenced:
                if not self._member_ok(class_id, student_id, tx=tx):
                    raise IdentityError("이 배치에 현재 학급 학생이 아닌 학생이 있습니다. "
                                        "현재 명부로 다시 배치해 주세요.",
                                        409, "SEATING_STALE_REVISION")
            row = {
                "id": class_id,
                "class_id": class_id,
                "layout": layout,
                "assignments": assignments,
                "groups": groups,
                "randomized": target.get("randomized") is True,
                "updated_by": actor["id"],
                "updated_by_name": actor.get("name", ""),
                "updated_at": _now(),
                "revision": revision + 1,
                "history": _history(current, current.get("history")),
            }
            tx.set(ref, row)
            result.update({"revision": row["revision"], "source_revision": source})

        run(transaction)
        self._audit(actor["id"], "seating_plan_restored", "class", class_id,
                    {"revision": result["revision"], "source_revision": source})
        return {"status": "restored", "revision": result["revision"],
                "source_revision": source, "state": self.get_state(actor, class_id)}

    def reset_plan(self, actor, payload):
        """Delete the class plan, groups and its revision history.

        The student roster and class membership are untouched. This is an
        explicit owner action; archiving a class never deletes the plan.
        """
        class_id, _ = self._owner_class(actor, payload.get("class_id"))
        if payload.get("confirmed") is not True:
            raise IdentityError("정리할 좌석표 범위를 확인해 주세요.",
                                400, "CONFIRMATION_REQUIRED")
        ref = self._plan_doc(class_id)
        snap = ref.get()
        deleted = 0
        if snap.exists:
            ref.delete()
            deleted = 1
        self._audit(actor["id"], "seating_plan_reset", "class", class_id,
                    {"plans": deleted})
        return {
            "status": "deleted",
            "class_id": class_id,
            "counts": {"plans": deleted},
            "message": "이 학급의 좌석표·모둠·변경 이력을 삭제했습니다.",
        }
