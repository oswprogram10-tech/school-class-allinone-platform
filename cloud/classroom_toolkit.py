"""Firestore-backed classroom toolkit (공통 수업 도구) for the cloud runtime.

One document per class in each collection so state is strictly class-scoped:
- classTimers   (doc id == class id)
- focusGuides   (doc id == class id)
- classBoards   (doc id == class id)
- classPickers  (doc id == class id)

The read path (``get_toolkit_state``) never writes, so a per-second display
refresh never produces a Firestore write. Only explicit teacher actions mutate
state, inside an atomic transaction that enforces optimistic concurrency on
``revision``. Students receive only the viewable timer/focus subset.
"""
import copy
import json

from .identity import IdentityError, _timestamp

TIMER_STATES = {"idle", "running", "paused"}
FOCUS_ACTIONS = {"publish", "clear"}
BOARD_ACTIONS = {"save", "clear"}
PICKER_ACTIONS = {"exclude", "include", "reset", "record"}
TIMER_MAX_SECONDS = 24 * 60 * 60
FOCUS_MIN_SECONDS = 5
FOCUS_MAX_SECONDS = 60 * 60
FOCUS_DEFAULT_SECONDS = 120
BOARD_MAX_STROKES = 4000
BOARD_MAX_POINTS = 60000
BOARD_COLORS = {"#1f2937", "#dc2626", "#2563eb", "#15803d", "#d97706", "#7c3aed"}


def _now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc)


def _iso(value):
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return value


def _seconds_left(ends_at, now):
    if ends_at is None:
        return 0
    end = _timestamp(ends_at)
    if end is None:
        return 0
    return max(0, int(end - now.timestamp()))


class ClassroomToolkitService:
    """Manages the reusable teacher classroom toolkit in Cloud Firestore."""

    def __init__(self, identity_service, classroom_data_service=None):
        self.identity = identity_service
        self.classroom = classroom_data_service
        self.db = identity_service.db

    # -- guards ---------------------------------------------------------------

    def _teacher_check(self, actor, class_id, action="read"):
        if not isinstance(actor, dict) or actor.get("role") != "teacher" or not actor.get("id"):
            raise IdentityError("교사 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        teacher_doc = self.db.collection("teachers").document(actor["id"]).get()
        if not teacher_doc.exists:
            raise IdentityError("활성 교사 계정을 찾을 수 없습니다.", 403, "ACCOUNT_INACTIVE")
        uid = (teacher_doc.to_dict() or {}).get("uid") or actor["id"]
        return self.identity.authorize_teacher_class(uid, class_id, action=action)

    def _student_class_ids(self, actor, class_id=None):
        if not isinstance(actor, dict) or actor.get("role") != "student" or not actor.get("id"):
            raise IdentityError("학생 권한이 필요합니다.", 403, "CLASS_ACCESS_DENIED")
        if class_id:
            self.identity.authorize_student_class(actor["id"], class_id)
            return [class_id]
        class_ids = []
        for snap in self.db.collection("classMemberships").where("student_id", "==", actor["id"]).stream():
            data = snap.to_dict() or {}
            if data.get("active") is True and data.get("class_id"):
                class_ids.append(data["class_id"])
        return class_ids

    def _audit(self, actor_id, action, target_type, target_id, details=None):
        import uuid
        self.db.collection("auditLogs").document(uuid.uuid4().hex).set({
            "actor_id": actor_id,
            "action": action,
            "target_type": target_type,
            "target_id": target_id,
            "details": details or {},
            "created_at": _now(),
        })

    def _roster(self, class_id):
        members = []
        for snap in self.db.collection("classMemberships").where("class_id", "==", class_id).stream():
            data = snap.to_dict() or {}
            if data.get("active") is not True:
                continue
            sid = data.get("student_id")
            if not isinstance(sid, str) or not sid:
                continue
            student_snap = self.db.collection("students").document(sid).get()
            student = student_snap.to_dict() if student_snap.exists else {}
            if (student or {}).get("active") is not True:
                continue
            members.append({"id": sid, "name": student.get("name", "학생"),
                            "number": data.get("number", "")})

        def order(item):
            try:
                return (0, int(item["number"]), item["name"])
            except (TypeError, ValueError):
                return (1, 0, item["name"])

        members.sort(key=order)
        return members

    def _member_ok(self, class_id, student_id):
        snap = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
        return snap.exists and (snap.to_dict() or {}).get("active") is True

    # -- views ----------------------------------------------------------------

    def _timer_view(self, data, now):
        data = data or {}
        state = data.get("state") or "idle"
        left = _seconds_left(data.get("ends_at"), now) if state == "running" else 0
        return {
            "state": state,
            "active": state == "running" and left > 0,
            "duration_seconds": int(data.get("duration_seconds") or 0),
            "remaining_seconds": int(data.get("remaining_seconds") or 0),
            "seconds_left": left,
            "ends_at": _iso(data.get("ends_at")),
            "revision": int(data.get("revision") or 1),
        }

    def _focus_view(self, data, now):
        data = data or {}
        active = bool(data.get("active")) and not (
            data.get("ends_at") is not None and _seconds_left(data.get("ends_at"), now) <= 0)
        return {
            "active": active,
            "message": data.get("message") or "",
            "page_scope": data.get("page_scope") or "all",
            "seconds_left": _seconds_left(data.get("ends_at"), now) if data.get("ends_at") else 0,
            "ends_at": _iso(data.get("ends_at")),
            "revision": int(data.get("revision") or 1),
        }

    def _board_view(self, data):
        data = data or {}
        strokes = data.get("strokes") or []
        if not isinstance(strokes, list):
            strokes = []
        return {"strokes": strokes, "revision": int(data.get("revision") or 1)}

    def _picker_view(self, data, class_id):
        data = data or {}
        excluded = data.get("excluded_ids") or []
        if not isinstance(excluded, list):
            excluded = []
        excluded_set = set(excluded)
        roster = self._roster(class_id)
        for member in roster:
            member["excluded"] = member["id"] in excluded_set
        return {
            "roster": roster,
            "excluded_ids": excluded,
            "last_picked_id": data.get("last_picked_id"),
            "revision": int(data.get("revision") or 1),
        }

    # -- read -----------------------------------------------------------------

    def get_toolkit_state(self, actor, class_id=None):
        if not isinstance(actor, dict) or not actor.get("role"):
            raise IdentityError("인증 정보가 필요합니다.", 401, "UNAUTHORIZED")
        now = _now()

        if actor["role"] == "teacher":
            if not class_id:
                raise IdentityError("학급을 선택해 주세요.", 400, "INVALID_REQUEST")
            room = self._teacher_check(actor, class_id, "read")
            return {
                "class_id": class_id,
                "class_name": (room or {}).get("name", ""),
                "server_now": _iso(now),
                "timer": self._timer_view(self._read_state("classTimers", class_id), now),
                "focus": self._focus_view(self._read_state("focusGuides", class_id), now),
                "board": self._board_view(self._read_state("classBoards", class_id)),
                "picker": self._picker_view(self._read_state("classPickers", class_id), class_id),
            }

        if actor["role"] == "student":
            views = []
            for cid in self._student_class_ids(actor, class_id):
                room_snap = self.db.collection("classes").document(cid).get()
                views.append({
                    "class_id": cid,
                    "class_name": (room_snap.to_dict() or {}).get("name", "") if room_snap.exists else "",
                    "server_now": _iso(now),
                    "timer": self._timer_view(self._read_state("classTimers", cid), now),
                    "focus": self._focus_view(self._read_state("focusGuides", cid), now),
                })
            return views

        raise IdentityError("접근 권한이 없습니다.", 403, "ACCESS_DENIED")

    def _read_state(self, collection, class_id):
        snap = self.db.collection(collection).document(class_id).get()
        return snap.to_dict() if snap.exists else {}

    # -- writes ---------------------------------------------------------------

    def _conflict(self, expected_revision, current_revision):
        if expected_revision is not None and int(expected_revision) != int(current_revision):
            raise IdentityError("도구 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409, "CONCURRENCY_CONFLICT")

    def toolkit_timer(self, actor, payload):
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        class_id = payload.get("class_id")
        action = payload.get("action")
        if not class_id:
            raise IdentityError("학급을 확인해 주세요.", 400, "INVALID_REQUEST")
        if action not in {"start", "pause", "resume", "stop", "reset"}:
            raise IdentityError("타이머 동작을 확인해 주세요.", 400, "INVALID_REQUEST")
        self._teacher_check(actor, class_id, "assign")

        doc_ref = self.db.collection("classTimers").document(class_id)
        now = _now()
        transaction = self.db.transaction()

        @self.identity._transactional
        def run(tx):
            snap = doc_ref.get(transaction=tx)
            data = snap.to_dict() if snap.exists else {}
            view = self._timer_view(data, now)
            self._conflict(payload.get("expected_revision"), view["revision"])

            state = view["state"]
            duration = view["duration_seconds"]
            remaining = view["remaining_seconds"]
            ends_at = None
            if action == "start":
                raw = payload.get("duration_seconds")
                try:
                    duration = int(raw)
                except (TypeError, ValueError):
                    raise IdentityError("타이머 시간을 분 단위로 확인해 주세요.", 400, "INVALID_REQUEST")
                if not (1 <= duration <= TIMER_MAX_SECONDS):
                    raise IdentityError("타이머 시간을 확인해 주세요.", 400, "INVALID_REQUEST")
                state, remaining = "running", duration
                ends_at = now + _timedelta(duration)
            elif action == "pause":
                if state != "running":
                    raise IdentityError("진행 중인 타이머만 일시정지할 수 있습니다.", 400, "INVALID_STATE")
                remaining = _seconds_left(data.get("ends_at"), now)
                state, ends_at = "paused", None
            elif action == "resume":
                if state != "paused":
                    raise IdentityError("일시정지된 타이머만 재개할 수 있습니다.", 400, "INVALID_STATE")
                if remaining <= 0:
                    raise IdentityError("남은 시간이 없습니다. 다시 시작해 주세요.", 400, "INVALID_STATE")
                state = "running"
                ends_at = now + _timedelta(remaining)
            elif action == "stop":
                state, remaining, ends_at = "idle", 0, None
            else:
                state, duration, remaining, ends_at = "idle", 0, 0, None

            revision = view["revision"] + 1
            doc_data = {
                "class_id": class_id, "state": state, "duration_seconds": duration,
                "ends_at": ends_at, "remaining_seconds": remaining, "revision": revision,
                "updated_by": actor["id"], "updated_at": now,
            }
            if snap.exists:
                tx.update(doc_ref, doc_data)
            else:
                tx.set(doc_ref, doc_data)
            return {"state": state, "duration_seconds": duration, "ends_at": ends_at,
                    "remaining_seconds": remaining, "revision": revision, "_audit": True}

        res = run(transaction)
        if res.pop("_audit", False):
            self._audit(actor["id"], "toolkit_timer_" + action, "class_tool_timer", class_id,
                        {"action": action, "revision": res["revision"]})
        return self._timer_view(res, now)

    def toolkit_focus(self, actor, payload):
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        class_id = payload.get("class_id")
        action = payload.get("action")
        if not class_id:
            raise IdentityError("학급을 확인해 주세요.", 400, "INVALID_REQUEST")
        if action not in FOCUS_ACTIONS:
            raise IdentityError("집중 안내 동작을 확인해 주세요.", 400, "INVALID_REQUEST")
        self._teacher_check(actor, class_id, "publish")

        doc_ref = self.db.collection("focusGuides").document(class_id)
        now = _now()
        transaction = self.db.transaction()

        @self.identity._transactional
        def run(tx):
            snap = doc_ref.get(transaction=tx)
            data = snap.to_dict() if snap.exists else {}
            view = self._focus_view(data, now)
            self._conflict(payload.get("expected_revision"), view["revision"])

            message = data.get("message", "") or ""
            page_scope = data.get("page_scope", "all") or "all"
            ends_at = None
            if action == "publish":
                raw_message = payload.get("message", "")
                if not isinstance(raw_message, str) or not raw_message.strip():
                    raise IdentityError("집중 안내 문구를 입력해 주세요.", 400, "INVALID_REQUEST")
                message = raw_message.strip()[:500]
                raw_scope = payload.get("page_scope", "all")
                page_scope = raw_scope if raw_scope in {"all", "assessment", "inquiry", "game"} else "all"
                raw_duration = payload.get("duration_seconds", FOCUS_DEFAULT_SECONDS)
                try:
                    duration = int(raw_duration)
                except (TypeError, ValueError):
                    raise IdentityError("집중 안내 시간을 확인해 주세요.", 400, "INVALID_REQUEST")
                duration = max(FOCUS_MIN_SECONDS, min(FOCUS_MAX_SECONDS, duration))
                ends_at = now + _timedelta(duration)
                active = True
            else:
                active = False

            revision = view["revision"] + 1
            doc_data = {
                "class_id": class_id, "active": active, "message": message,
                "page_scope": page_scope, "ends_at": ends_at, "revision": revision,
                "updated_by": actor["id"], "updated_at": now,
            }
            if snap.exists:
                tx.update(doc_ref, doc_data)
            else:
                tx.set(doc_ref, doc_data)
            return {"active": active, "message": message, "page_scope": page_scope,
                    "ends_at": ends_at, "revision": revision, "_audit": True}

        res = run(transaction)
        if res.pop("_audit", False):
            self._audit(actor["id"], "toolkit_focus_" + action, "class_focus_guide", class_id,
                        {"action": action, "revision": res["revision"]})
        return self._focus_view(res, now)

    def toolkit_board(self, actor, payload):
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        class_id = payload.get("class_id")
        action = payload.get("action")
        if not class_id:
            raise IdentityError("학급을 확인해 주세요.", 400, "INVALID_REQUEST")
        if action not in BOARD_ACTIONS:
            raise IdentityError("판서 동작을 확인해 주세요.", 400, "INVALID_REQUEST")
        self._teacher_check(actor, class_id, "assign")

        doc_ref = self.db.collection("classBoards").document(class_id)
        now = _now()
        transaction = self.db.transaction()

        @self.identity._transactional
        def run(tx):
            snap = doc_ref.get(transaction=tx)
            data = snap.to_dict() if snap.exists else {}
            view = self._board_view(data)
            self._conflict(payload.get("expected_revision"), view["revision"])

            if action == "save":
                stored = _clean_strokes(payload.get("strokes", []))
            else:
                stored = []
            revision = view["revision"] + 1
            doc_data = {"class_id": class_id, "strokes": stored, "revision": revision,
                        "updated_by": actor["id"], "updated_at": now}
            if snap.exists:
                tx.update(doc_ref, doc_data)
            else:
                tx.set(doc_ref, doc_data)
            return {"strokes": stored, "revision": revision, "_audit": True}

        res = run(transaction)
        if res.pop("_audit", False):
            self._audit(actor["id"], "toolkit_board_" + action, "class_board", class_id,
                        {"action": action, "revision": res["revision"]})
        return self._board_view(res)

    def toolkit_picker(self, actor, payload):
        if not isinstance(payload, dict):
            raise IdentityError("입력 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        class_id = payload.get("class_id")
        action = payload.get("action")
        if not class_id:
            raise IdentityError("학급을 확인해 주세요.", 400, "INVALID_REQUEST")
        if action not in PICKER_ACTIONS:
            raise IdentityError("학생 뽑기 동작을 확인해 주세요.", 400, "INVALID_REQUEST")
        self._teacher_check(actor, class_id, "read")

        student_id = payload.get("student_id")
        if action in {"exclude", "include", "record"}:
            if not student_id or not self._member_ok(class_id, student_id):
                raise IdentityError("해당 학급에 소속된 학생만 선택할 수 있습니다.", 403, "CLASS_ACCESS_DENIED")

        doc_ref = self.db.collection("classPickers").document(class_id)
        now = _now()
        transaction = self.db.transaction()

        @self.identity._transactional
        def run(tx):
            snap = doc_ref.get(transaction=tx)
            data = snap.to_dict() if snap.exists else {}
            current = self._picker_view(data, class_id)
            self._conflict(payload.get("expected_revision"), current["revision"])

            excluded = list(current["excluded_ids"])
            last_picked = current["last_picked_id"]
            if action == "exclude":
                if student_id not in excluded:
                    excluded.append(student_id)
            elif action == "include":
                excluded = [sid for sid in excluded if sid != student_id]
            elif action == "reset":
                excluded = []
            elif action == "record":
                last_picked = student_id

            revision = current["revision"] + 1
            doc_data = {"class_id": class_id, "excluded_ids": excluded,
                        "last_picked_id": last_picked, "revision": revision,
                        "updated_by": actor["id"], "updated_at": now}
            if snap.exists:
                tx.update(doc_ref, doc_data)
            else:
                tx.set(doc_ref, doc_data)
            return {"excluded_ids": excluded, "last_picked_id": last_picked,
                    "revision": revision, "_audit": True}

        res = run(transaction)
        if res.pop("_audit", False):
            self._audit(actor["id"], "toolkit_picker_" + action, "class_picker", class_id,
                        {"action": action, "revision": res["revision"]})
        return self._picker_view(res, class_id)


def _timedelta(seconds):
    from datetime import timedelta
    return timedelta(seconds=seconds)


def _clean_strokes(strokes):
    if not isinstance(strokes, list) or len(strokes) > BOARD_MAX_STROKES:
        raise IdentityError("판서 내용이 너무 많습니다. 일부 지우고 다시 저장해 주세요.", 400, "INVALID_REQUEST")
    total_points = 0
    cleaned = []
    for stroke in strokes:
        if not isinstance(stroke, dict):
            raise IdentityError("판서 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        points = stroke.get("points", [])
        if not isinstance(points, list):
            raise IdentityError("판서 형식을 확인해 주세요.", 400, "INVALID_REQUEST")
        total_points += len(points)
        if total_points > BOARD_MAX_POINTS:
            raise IdentityError("판서 내용이 너무 많습니다. 일부 지우고 다시 저장해 주세요.", 400, "INVALID_REQUEST")
        mode = stroke.get("mode", "pen")
        if mode not in {"pen", "eraser"}:
            mode = "pen"
        color = stroke.get("color", "#1f2937")
        if color not in BOARD_COLORS:
            color = "#1f2937"
        try:
            width = float(stroke.get("width", 3))
        except (TypeError, ValueError):
            width = 3
        width = max(1.0, min(40.0, width))
        safe_points = []
        for point in points:
            if (isinstance(point, (list, tuple)) and len(point) == 2
                    and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in point)):
                safe_points.append([round(float(point[0]), 4), round(float(point[1]), 4)])
        cleaned.append({"points": safe_points, "mode": mode, "color": color, "width": width})
    return copy.deepcopy(cleaned)
