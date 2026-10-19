"""Class-scoped classroom toolkit (공통 수업 도구) mixin.

Reusable teacher tools shared by 평가·탐구실·게임·투표 관리 screens:
timer, student picker, focus guide (집중 안내) and a simple drawing board (판서).

Design contract:
- One row per class for each resource; state is strictly class-scoped.
- ``get_toolkit_state`` is a pure read: it never writes, so per-second display
  refreshes never cause SQLite (or Firestore) writes.
- Only explicit teacher actions mutate a row and bump ``revision``.
- Students receive only the viewable timer/focus state and can never control it.

Lifetime / retention:
- Timer and focus guide are ephemeral: when the class no longer needs them the
  teacher stops/clears them. Focus guides auto-expire on the client and are
  reported inactive (without a write) once their end time has passed.
- The drawing board is persisted per class until the teacher explicitly clears
  it; it lives in the existing SQLite database and is therefore covered by the
  ordinary daily/upgrade backups (no separate retention pipeline).
- Picker state (excluded ids + last pick) is ephemeral convenience state.
"""
import json
import uuid
from datetime import datetime, timezone, timedelta

try:
    from .essay_store import utc_now
except ImportError:
    from essay_store import utc_now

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


def _now_dt():
    return datetime.now(timezone.utc)


def _iso(value):
    return value.isoformat() if isinstance(value, datetime) else value


def _parse_iso(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _seconds_left(ends_at, now):
    end = _parse_iso(ends_at)
    if end is None:
        return 0
    return max(0, int((end - now).total_seconds()))


class EssayToolkitMixin:
    """Additive mixin providing the reusable teacher classroom toolkit."""

    def initialize_features(self):
        super().initialize_features()
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS class_tool_timers (
                    class_id TEXT PRIMARY KEY REFERENCES classes(id),
                    state TEXT NOT NULL DEFAULT 'idle',
                    duration_seconds INTEGER NOT NULL DEFAULT 0,
                    ends_at TEXT,
                    remaining_seconds INTEGER NOT NULL DEFAULT 0,
                    revision INTEGER NOT NULL DEFAULT 1,
                    updated_by TEXT REFERENCES users(id),
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS class_focus_guides (
                    class_id TEXT PRIMARY KEY REFERENCES classes(id),
                    active INTEGER NOT NULL DEFAULT 0,
                    message TEXT NOT NULL DEFAULT '',
                    page_scope TEXT NOT NULL DEFAULT 'all',
                    ends_at TEXT,
                    revision INTEGER NOT NULL DEFAULT 1,
                    updated_by TEXT REFERENCES users(id),
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS class_boards (
                    class_id TEXT PRIMARY KEY REFERENCES classes(id),
                    strokes TEXT NOT NULL DEFAULT '[]',
                    revision INTEGER NOT NULL DEFAULT 1,
                    updated_by TEXT REFERENCES users(id),
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS class_pickers (
                    class_id TEXT PRIMARY KEY REFERENCES classes(id),
                    excluded_ids TEXT NOT NULL DEFAULT '[]',
                    last_picked_id TEXT,
                    revision INTEGER NOT NULL DEFAULT 1,
                    updated_by TEXT REFERENCES users(id),
                    updated_at TEXT NOT NULL
                );
            """)

    # -- shared helpers -------------------------------------------------------

    def _toolkit_row(self, db, table, class_id):
        row = db.execute(f"SELECT * FROM {table} WHERE class_id=?", (class_id,)).fetchone()
        return dict(row) if row else None

    def _toolkit_roster(self, db, class_id):
        return [
            {"id": r["id"], "name": r["name"], "number": r["number"] or ""}
            for r in db.execute(
                "SELECT u.id, u.display_name AS name, m.number AS number "
                "FROM class_members m JOIN users u ON u.id=m.student_id "
                "WHERE m.class_id=? AND m.status='active' "
                "ORDER BY CAST(m.number AS INTEGER), u.display_name",
                (class_id,),
            )
        ]

    def _toolkit_member(self, db, class_id, student_id):
        return db.execute(
            "SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
            (class_id, student_id),
        ).fetchone()

    def _timer_view(self, row, now):
        row = row or {"state": "idle", "duration_seconds": 0, "ends_at": None,
                      "remaining_seconds": 0, "revision": 1}
        state = row.get("state") or "idle"
        left = _seconds_left(row.get("ends_at"), now) if state == "running" else 0
        active = state == "running" and left > 0
        return {
            "state": state,
            "active": active,
            "duration_seconds": int(row.get("duration_seconds") or 0),
            "remaining_seconds": int(row.get("remaining_seconds") or 0),
            "seconds_left": left,
            "ends_at": _iso(row.get("ends_at")),
            "revision": int(row.get("revision") or 1),
        }

    def _focus_view(self, row, now):
        row = row or {"active": 0, "message": "", "page_scope": "all",
                      "ends_at": None, "revision": 1}
        active = bool(row.get("active")) and not (
            row.get("ends_at") is not None and _seconds_left(row.get("ends_at"), now) <= 0)
        return {
            "active": active,
            "message": row.get("message") or "",
            "page_scope": row.get("page_scope") or "all",
            "seconds_left": _seconds_left(row.get("ends_at"), now) if row.get("ends_at") else 0,
            "ends_at": _iso(row.get("ends_at")),
            "revision": int(row.get("revision") or 1),
        }

    def _board_view(self, row):
        strokes = []
        if row and row.get("strokes"):
            try:
                strokes = json.loads(row["strokes"]) or []
            except (ValueError, TypeError):
                strokes = []
        return {
            "strokes": strokes,
            "revision": int((row or {}).get("revision") or 1),
        }

    def _picker_view(self, db, row, class_id):
        excluded = []
        if row and row.get("excluded_ids"):
            try:
                excluded = json.loads(row["excluded_ids"]) or []
            except (ValueError, TypeError):
                excluded = []
        roster = self._toolkit_roster(db, class_id)
        excluded_set = set(excluded)
        for member in roster:
            member["excluded"] = member["id"] in excluded_set
        return {
            "roster": roster,
            "excluded_ids": excluded,
            "last_picked_id": (row or {}).get("last_picked_id"),
            "revision": int((row or {}).get("revision") or 1),
        }

    # -- reads ----------------------------------------------------------------

    def get_toolkit_state(self, actor, class_id=None):
        """Read-only toolkit state. Teachers get full state, students a view subset."""
        with self.connection() as db:
            user = db.execute(
                "SELECT * FROM users WHERE id=? AND status='active'", (actor,)
            ).fetchone()
            if not user:
                raise self.Error("사용자를 찾을 수 없습니다.", 401)
            now = _now_dt()

            if user["role"] == "teacher":
                if not class_id:
                    raise self.Error("학급을 선택해 주세요.")
                room = self.class_access(db, actor, class_id, "read")
                return self._toolkit_teacher_view(db, class_id, room, now)

            if user["role"] == "student":
                if class_id:
                    member = self._toolkit_member(db, class_id, actor)
                    if not member:
                        raise self.Error("소속된 학급의 수업 도구만 확인할 수 있습니다.", 403)
                    class_ids = [class_id]
                else:
                    class_ids = [
                        r["class_id"] for r in db.execute(
                            "SELECT class_id FROM class_members WHERE student_id=? AND status='active'",
                            (actor,),
                        )
                    ]
                views = []
                for cid in class_ids:
                    room = db.execute("SELECT name FROM classes WHERE id=?", (cid,)).fetchone()
                    views.append({
                        "class_id": cid,
                        "class_name": room["name"] if room else "",
                        "server_now": _iso(now),
                        "timer": self._timer_view(self._toolkit_row(db, "class_tool_timers", cid), now),
                        "focus": self._focus_view(self._toolkit_row(db, "class_focus_guides", cid), now),
                    })
                return views

            raise self.Error("접근 권한이 없습니다.", 403)

    def _toolkit_teacher_view(self, db, class_id, room, now):
        return {
            "class_id": class_id,
            "class_name": room.get("name", ""),
            "server_now": _iso(now),
            "timer": self._timer_view(self._toolkit_row(db, "class_tool_timers", class_id), now),
            "focus": self._focus_view(self._toolkit_row(db, "class_focus_guides", class_id), now),
            "board": self._board_view(self._toolkit_row(db, "class_boards", class_id)),
            "picker": self._picker_view(db, self._toolkit_row(db, "class_pickers", class_id), class_id),
        }

    # -- writes ---------------------------------------------------------------

    def _toolkit_guard(self, db, actor, class_id, action):
        self.role(db, actor, "teacher")
        return self.class_access(db, actor, class_id, action)

    def _toolkit_conflict(self, expected_revision, current_revision):
        if expected_revision is not None and int(expected_revision) != int(current_revision):
            raise self.Error("도구 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409)

    def _toolkit_upsert(self, db, table, class_id, values):
        existing = self._toolkit_row(db, table, class_id)
        if existing is None:
            values = dict(values)
            values["class_id"] = class_id
            columns = ", ".join(values.keys())
            placeholders = ", ".join("?" for _ in values)
            db.execute(f"INSERT INTO {table}({columns}) VALUES ({placeholders})",
                       tuple(values.values()))
        else:
            assignments = ", ".join(f"{key}=?" for key in values)
            db.execute(f"UPDATE {table} SET {assignments} WHERE class_id=?",
                       (*values.values(), class_id))

    def toolkit_timer(self, actor, payload):
        if not isinstance(payload, dict):
            raise self.Error("입력 형식을 확인해 주세요.")
        class_id = payload.get("class_id")
        action = payload.get("action")
        if not class_id:
            raise self.Error("학급을 확인해 주세요.")
        if action not in {"start", "pause", "resume", "stop", "reset"}:
            raise self.Error("타이머 동작을 확인해 주세요.")

        with self.connection() as db:
            self._toolkit_guard(db, actor, class_id, "assign")
            row = self._toolkit_row(db, "class_tool_timers", class_id)
            current = self._timer_view(row, _now_dt())
            self._toolkit_conflict(payload.get("expected_revision"), current["revision"])

            now = _now_dt()
            state = current["state"]
            duration = current["duration_seconds"]
            remaining = current["remaining_seconds"]
            ends_at = None

            if action == "start":
                raw = payload.get("duration_seconds")
                try:
                    duration = int(raw)
                except (TypeError, ValueError):
                    raise self.Error("타이머 시간을 분 단위로 확인해 주세요.")
                if not (1 <= duration <= TIMER_MAX_SECONDS):
                    raise self.Error("타이머 시간을 확인해 주세요.")
                state, remaining = "running", duration
                ends_at = _iso(now + timedelta(seconds=duration))
            elif action == "pause":
                if state != "running":
                    raise self.Error("진행 중인 타이머만 일시정지할 수 있습니다.", 400)
                remaining = _seconds_left(current["ends_at"], now)
                state, ends_at = "paused", None
            elif action == "resume":
                if state != "paused":
                    raise self.Error("일시정지된 타이머만 재개할 수 있습니다.", 400)
                if remaining <= 0:
                    raise self.Error("남은 시간이 없습니다. 다시 시작해 주세요.", 400)
                state = "running"
                ends_at = _iso(now + timedelta(seconds=remaining))
            elif action == "stop":
                state, remaining, ends_at = "idle", 0, None
            else:  # reset
                state, duration, remaining, ends_at = "idle", 0, 0, None

            revision = current["revision"] + 1
            self._toolkit_upsert(db, "class_tool_timers", class_id, {
                "state": state, "duration_seconds": duration, "ends_at": ends_at,
                "remaining_seconds": remaining, "revision": revision,
                "updated_by": actor, "updated_at": utc_now(),
            })
            self._audit(db, actor, "toolkit_timer_" + action, "class_tool_timer", class_id,
                        {"action": action, "revision": revision})
            return self._timer_view(self._toolkit_row(db, "class_tool_timers", class_id), now)

    def toolkit_focus(self, actor, payload):
        if not isinstance(payload, dict):
            raise self.Error("입력 형식을 확인해 주세요.")
        class_id = payload.get("class_id")
        action = payload.get("action")
        if not class_id:
            raise self.Error("학급을 확인해 주세요.")
        if action not in FOCUS_ACTIONS:
            raise self.Error("집중 안내 동작을 확인해 주세요.")

        with self.connection() as db:
            self._toolkit_guard(db, actor, class_id, "publish")
            row = self._toolkit_row(db, "class_focus_guides", class_id)
            current = self._focus_view(row, _now_dt())
            self._toolkit_conflict(payload.get("expected_revision"), current["revision"])

            now = _now_dt()
            message = (row or {}).get("message", "") or ""
            page_scope = (row or {}).get("page_scope", "all") or "all"
            if action == "publish":
                raw_message = payload.get("message", "")
                if not isinstance(raw_message, str) or not raw_message.strip():
                    raise self.Error("집중 안내 문구를 입력해 주세요.")
                message = raw_message.strip()[:500]
                raw_scope = payload.get("page_scope", "all")
                page_scope = raw_scope if raw_scope in {"all", "assessment", "inquiry", "game"} else "all"
                raw_duration = payload.get("duration_seconds", FOCUS_DEFAULT_SECONDS)
                try:
                    duration = int(raw_duration)
                except (TypeError, ValueError):
                    raise self.Error("집중 안내 시간을 확인해 주세요.")
                duration = max(FOCUS_MIN_SECONDS, min(FOCUS_MAX_SECONDS, duration))
                ends_at = _iso(now + timedelta(seconds=duration))
                active = 1
            else:  # clear
                ends_at, active = None, 0

            revision = current["revision"] + 1
            self._toolkit_upsert(db, "class_focus_guides", class_id, {
                "active": active, "message": message, "page_scope": page_scope,
                "ends_at": ends_at, "revision": revision,
                "updated_by": actor, "updated_at": utc_now(),
            })
            self._audit(db, actor, "toolkit_focus_" + action, "class_focus_guide", class_id,
                        {"action": action, "revision": revision})
            return self._focus_view(self._toolkit_row(db, "class_focus_guides", class_id), now)

    def toolkit_board(self, actor, payload):
        if not isinstance(payload, dict):
            raise self.Error("입력 형식을 확인해 주세요.")
        class_id = payload.get("class_id")
        action = payload.get("action")
        if not class_id:
            raise self.Error("학급을 확인해 주세요.")
        if action not in BOARD_ACTIONS:
            raise self.Error("판서 동작을 확인해 주세요.")

        with self.connection() as db:
            self._toolkit_guard(db, actor, class_id, "assign")
            row = self._toolkit_row(db, "class_boards", class_id)
            current = self._board_view(row)
            self._toolkit_conflict(payload.get("expected_revision"), current["revision"])

            if action == "save":
                strokes = payload.get("strokes", [])
                if not isinstance(strokes, list) or len(strokes) > BOARD_MAX_STROKES:
                    raise self.Error("판서 내용이 너무 많습니다. 일부 지우고 다시 저장해 주세요.")
                total_points = 0
                cleaned = []
                for stroke in strokes:
                    if not isinstance(stroke, dict):
                        raise self.Error("판서 형식을 확인해 주세요.")
                    points = stroke.get("points", [])
                    if not isinstance(points, list):
                        raise self.Error("판서 형식을 확인해 주세요.")
                    total_points += len(points)
                    if total_points > BOARD_MAX_POINTS:
                        raise self.Error("판서 내용이 너무 많습니다. 일부 지우고 다시 저장해 주세요.")
                    mode = stroke.get("mode", "pen")
                    if mode not in {"pen", "eraser"}:
                        mode = "pen"
                    color = stroke.get("color", "#1f2937")
                    if color not in BOARD_COLORS:
                        color = "#1f2937"
                    width = stroke.get("width", 3)
                    try:
                        width = float(width)
                    except (TypeError, ValueError):
                        width = 3
                    width = max(1.0, min(40.0, width))
                    safe_points = []
                    for point in points:
                        if (isinstance(point, (list, tuple)) and len(point) == 2
                                and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                                        for v in point)):
                            safe_points.append([round(float(point[0]), 4), round(float(point[1]), 4)])
                    cleaned.append({"points": safe_points, "mode": mode, "color": color, "width": width})
                stored = json.dumps(cleaned, ensure_ascii=False, separators=(",", ":"))
            else:  # clear
                stored = "[]"

            revision = current["revision"] + 1
            self._toolkit_upsert(db, "class_boards", class_id, {
                "strokes": stored, "revision": revision,
                "updated_by": actor, "updated_at": utc_now(),
            })
            self._audit(db, actor, "toolkit_board_" + action, "class_board", class_id,
                        {"action": action, "revision": revision})
            return self._board_view(self._toolkit_row(db, "class_boards", class_id))

    def toolkit_picker(self, actor, payload):
        if not isinstance(payload, dict):
            raise self.Error("입력 형식을 확인해 주세요.")
        class_id = payload.get("class_id")
        action = payload.get("action")
        if not class_id:
            raise self.Error("학급을 확인해 주세요.")
        if action not in PICKER_ACTIONS:
            raise self.Error("학생 뽑기 동작을 확인해 주세요.")

        with self.connection() as db:
            self._toolkit_guard(db, actor, class_id, "read")
            row = self._toolkit_row(db, "class_pickers", class_id)
            current = self._picker_view(db, row, class_id)
            self._toolkit_conflict(payload.get("expected_revision"), current["revision"])

            excluded = list(current["excluded_ids"])
            last_picked = current["last_picked_id"]
            student_id = payload.get("student_id")

            if action in {"exclude", "include", "record"}:
                if not student_id or not self._toolkit_member(db, class_id, student_id):
                    raise self.Error("해당 학급에 소속된 학생만 선택할 수 있습니다.", 403)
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
            self._toolkit_upsert(db, "class_pickers", class_id, {
                "excluded_ids": json.dumps(excluded, ensure_ascii=False),
                "last_picked_id": last_picked, "revision": revision,
                "updated_by": actor, "updated_at": utc_now(),
            })
            self._audit(db, actor, "toolkit_picker_" + action, "class_picker", class_id,
                        {"action": action, "revision": revision})
            return self._picker_view(db, self._toolkit_row(db, "class_pickers", class_id), class_id)
