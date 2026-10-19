"""Domain service mixin for General Tasks (일반 과제) and Announcements (알림장).

Provides independent tables, state transitions, idempotency, optimistic concurrency,
and role/class isolation without polluting essay assessments with dummy answers or zero scores.
"""
import json
import sqlite3
import uuid
from datetime import datetime, timezone

try:
    from .essay_store import utc_now
except ImportError:
    from essay_store import utc_now


def task_ident():
    return uuid.uuid4().hex


def clean_text(value, name, limit=10000, required=True):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise ValueError(f"{name}을(를) 확인해 주세요.")
    return value.strip()


def parse_iso_date(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError()
        return parsed.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, AttributeError):
        raise ValueError("시간대가 포함된 날짜가 필요합니다.")


class EssayTasksMixin:
    """Additive mixin providing general tasks and announcements for teachers and students."""

    def initialize_features(self):
        super().initialize_features()
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS general_tasks (
                    id TEXT PRIMARY KEY,
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    author_id TEXT NOT NULL REFERENCES users(id),
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    due_at TEXT,
                    target_type TEXT NOT NULL DEFAULT 'all',
                    target_student_ids TEXT NOT NULL DEFAULT '[]',
                    status TEXT NOT NULL DEFAULT 'draft',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_general_tasks_class ON general_tasks(class_id, status);

                CREATE TABLE IF NOT EXISTS general_task_records (
                    id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL REFERENCES general_tasks(id),
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    status TEXT NOT NULL DEFAULT 'assigned',
                    completed_at TEXT,
                    verified_at TEXT,
                    revision_requested_at TEXT,
                    revision_note TEXT NOT NULL DEFAULT '',
                    exemption_reason TEXT NOT NULL DEFAULT '',
                    revision INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_general_task_records_task ON general_task_records(task_id, student_id);
                CREATE INDEX IF NOT EXISTS idx_general_task_records_class ON general_task_records(class_id, student_id);

                CREATE TABLE IF NOT EXISTS announcements (
                    id TEXT PRIMARY KEY,
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    author_id TEXT NOT NULL REFERENCES users(id),
                    title TEXT NOT NULL,
                    content TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'draft',
                    version INTEGER NOT NULL DEFAULT 1,
                    require_recheck INTEGER NOT NULL DEFAULT 0,
                    published_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_announcements_class ON announcements(class_id, status);

                CREATE TABLE IF NOT EXISTS announcement_reads (
                    id TEXT PRIMARY KEY,
                    announcement_id TEXT NOT NULL REFERENCES announcements(id),
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    acknowledged_version INTEGER NOT NULL DEFAULT 0,
                    acknowledged_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_announcement_reads_announcement ON announcement_reads(announcement_id, student_id);
            """)

    # --------------------------------------------------------------------------
    # General Tasks (일반 과제) - Teacher
    # --------------------------------------------------------------------------

    def save_general_task(self, actor, payload):
        """Teacher creates or updates a general task."""
        if not isinstance(payload, dict):
            raise self.Error("입력 형식을 확인해 주세요.")
        class_id = payload.get("class_id")
        if not class_id or not isinstance(class_id, str):
            raise self.Error("학급을 확인해 주세요.")

        try:
            title = clean_text(payload.get("title"), "과제 제목", 200, True)
            description = clean_text(payload.get("description", ""), "과제 안내", 10000, False)
            due_at = parse_iso_date(payload.get("due_at"))
        except ValueError as exc:
            raise self.Error(str(exc))

        target_type = payload.get("target_type", "all")
        if target_type not in {"all", "selected"}:
            raise self.Error("배정 대상 유형을 확인해 주세요.")

        raw_targets = payload.get("target_student_ids", [])
        if target_type == "selected":
            if not isinstance(raw_targets, list) or not raw_targets:
                raise self.Error("선택 배정할 학생을 지정해 주세요.")
            target_student_ids = [str(sid).strip() for sid in raw_targets if str(sid).strip()]
        else:
            target_student_ids = []

        status = payload.get("status", "draft")
        if status not in {"draft", "published", "archived"}:
            raise self.Error("과제 상태를 확인해 주세요.")

        task_id = payload.get("id")
        now_str = utc_now()

        with self.connection() as db:
            self.role(db, actor, "teacher")
            self.class_access(db, actor, class_id, "assign")

            # Validate target students belong to the class
            if target_type == "selected":
                placeholders = ",".join("?" for _ in target_student_ids)
                active_members = {
                    r["student_id"] for r in db.execute(
                        f"SELECT student_id FROM class_members WHERE class_id=? AND status='active' AND student_id IN ({placeholders})",
                        (class_id, *target_student_ids)
                    )
                }
                invalid = set(target_student_ids) - active_members
                if invalid:
                    raise self.Error("해당 학급에 소속된 학생만 선택할 수 있습니다.", 403)

            if task_id:
                existing = db.execute("SELECT * FROM general_tasks WHERE id=?", (task_id,)).fetchone()
                if not existing:
                    raise self.Error("과제를 찾을 수 없습니다.", 404)
                if existing["class_id"] != class_id:
                    raise self.Error("학급 정보가 일치하지 않습니다.", 403)
                db.execute(
                    """UPDATE general_tasks SET title=?, description=?, due_at=?, target_type=?,
                       target_student_ids=?, status=?, updated_at=? WHERE id=?""",
                    (title, description, due_at, target_type, json.dumps(target_student_ids, ensure_ascii=False),
                     status, now_str, task_id)
                )
                self._audit(db, actor, "update_general_task", "general_task", task_id, {"status": status})
            else:
                task_id = task_ident()
                db.execute(
                    """INSERT INTO general_tasks(id, class_id, author_id, title, description, due_at,
                       target_type, target_student_ids, status, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (task_id, class_id, actor, title, description, due_at, target_type,
                     json.dumps(target_student_ids, ensure_ascii=False), status, now_str, now_str)
                )
                self._audit(db, actor, "create_general_task", "general_task", task_id, {"status": status})

            # If published, generate initial records for targeted students if not present
            if status == "published":
                self._ensure_general_task_records(db, task_id, class_id, target_type, target_student_ids)

            row = db.execute("SELECT * FROM general_tasks WHERE id=?", (task_id,)).fetchone()
            task_dict = dict(row)
            task_dict["target_student_ids"] = json.loads(task_dict["target_student_ids"])
            return task_dict

    def _ensure_general_task_records(self, db, task_id, class_id, target_type, target_student_ids):
        """Atomically ensures targeted students have an initial assigned record."""
        now_str = utc_now()
        if target_type == "selected":
            student_ids = target_student_ids
        else:
            student_ids = [
                r["student_id"] for r in db.execute(
                    "SELECT student_id FROM class_members WHERE class_id=? AND status='active'",
                    (class_id,)
                )
            ]

        for sid in student_ids:
            record_id = f"{task_id}__{sid}"
            db.execute(
                """INSERT OR IGNORE INTO general_task_records
                   (id, task_id, class_id, student_id, status, revision, created_at, updated_at)
                   VALUES (?, ?, ?, ?, 'assigned', 1, ?, ?)""",
                (record_id, task_id, class_id, sid, now_str, now_str)
            )

    def set_general_task_status(self, actor, payload):
        """Teacher changes general task status (draft, published, archived)."""
        if not isinstance(payload, dict):
            raise self.Error("입력 형식을 확인해 주세요.")
        task_id = payload.get("id")
        status = payload.get("status")
        if not task_id or status not in {"draft", "published", "archived"}:
            raise self.Error("과제 식별자와 변경할 상태를 확인해 주세요.")

        with self.connection() as db:
            self.role(db, actor, "teacher")
            task = db.execute("SELECT * FROM general_tasks WHERE id=?", (task_id,)).fetchone()
            if not task:
                raise self.Error("과제를 찾을 수 없습니다.", 404)
            self.class_access(db, actor, task["class_id"], "assign")

            now_str = utc_now()
            db.execute("UPDATE general_tasks SET status=?, updated_at=? WHERE id=?", (status, now_str, task_id))
            if status == "published":
                target_students = json.loads(task["target_student_ids"] or "[]")
                self._ensure_general_task_records(db, task_id, task["class_id"], task["target_type"], target_students)

            self._audit(db, actor, "set_general_task_status", "general_task", task_id, {"status": status})
            row = db.execute("SELECT * FROM general_tasks WHERE id=?", (task_id,)).fetchone()
            res = dict(row)
            res["target_student_ids"] = json.loads(res["target_student_ids"])
            return res

    def get_general_tasks(self, actor, class_id=None, status=None):
        """Lists tasks. If teacher: class tasks + stats. If student: personal assigned tasks."""
        with self.connection() as db:
            user = db.execute("SELECT * FROM users WHERE id=? AND status='active'", (actor,)).fetchone()
            if not user:
                raise self.Error("사용자를 찾을 수 없습니다.", 401)

            if user["role"] == "teacher":
                if not class_id:
                    raise self.Error("학급을 선택해 주세요.")
                self.class_access(db, actor, class_id, "read")
                query = "SELECT * FROM general_tasks WHERE class_id=?"
                params = [class_id]
                if status:
                    query += " AND status=?"
                    params.append(status)
                query += " ORDER BY created_at DESC"

                tasks = []
                for row in db.execute(query, params):
                    t = dict(row)
                    t["target_student_ids"] = json.loads(t["target_student_ids"] or "[]")
                    # Compute completion summary stats
                    stats = self._get_task_summary_stats(db, t["id"])
                    t["stats"] = stats
                    tasks.append(t)
                return tasks

            elif user["role"] == "student":
                # Find student's active classes
                if class_id:
                    member = db.execute(
                        "SELECT * FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                        (class_id, actor)
                    ).fetchone()
                    if not member:
                        raise self.Error("소속된 학급의 과제만 확인할 수 있습니다.", 403)
                    class_ids = [class_id]
                else:
                    class_ids = [
                        r["class_id"] for r in db.execute(
                            "SELECT class_id FROM class_members WHERE student_id=? AND status='active'",
                            (actor,)
                        )
                    ]

                if not class_ids:
                    return []

                placeholders = ",".join("?" for _ in class_ids)
                query = f"""SELECT * FROM general_tasks WHERE class_id IN ({placeholders})
                            AND status='published' ORDER BY created_at DESC"""
                candidate_tasks = [dict(r) for r in db.execute(query, class_ids)]

                student_tasks = []
                for t in candidate_tasks:
                    target_students = json.loads(t["target_student_ids"] or "[]")
                    if t["target_type"] == "selected" and actor not in target_students:
                        continue

                    # Fetch student's record
                    rec = db.execute(
                        "SELECT * FROM general_task_records WHERE task_id=? AND student_id=?",
                        (t["id"], actor)
                    ).fetchone()
                    if rec:
                        student_rec = dict(rec)
                    else:
                        student_rec = {
                            "id": f"{t['id']}__{actor}",
                            "task_id": t["id"],
                            "class_id": t["class_id"],
                            "student_id": actor,
                            "status": "assigned",
                            "completed_at": None,
                            "verified_at": None,
                            "revision_requested_at": None,
                            "revision_note": "",
                            "exemption_reason": "",
                            "revision": 1,
                        }

                    # Sanitize task fields: do NOT expose target_student_ids, target_type, or author_id
                    student_tasks.append({
                        "id": t["id"],
                        "class_id": t["class_id"],
                        "title": t["title"],
                        "description": t["description"],
                        "due_at": t["due_at"],
                        "status": t["status"],
                        "created_at": t["created_at"],
                        "record": student_rec,
                    })
                return student_tasks

            else:
                raise self.Error("접근 권한이 없습니다.", 403)

    def _get_task_summary_stats(self, db, task_id):
        rows = db.execute(
            "SELECT status, COUNT(*) AS count FROM general_task_records WHERE task_id=? GROUP BY status",
            (task_id,)
        ).fetchall()
        counts = {r["status"]: r["count"] for r in rows}
        return {
            "assigned": counts.get("assigned", 0),
            "completed": counts.get("completed", 0),
            "verified": counts.get("verified", 0),
            "needs_revision": counts.get("needs_revision", 0),
            "exempted": counts.get("exempted", 0),
            "cancelled": counts.get("cancelled", 0),
            "total_records": sum(counts.values()),
        }

    def get_general_task_records(self, actor, task_id):
        """Teacher views student records for a specific general task."""
        if not task_id:
            raise self.Error("과제 식별자를 확인해 주세요.")
        with self.connection() as db:
            self.role(db, actor, "teacher")
            task = db.execute("SELECT * FROM general_tasks WHERE id=?", (task_id,)).fetchone()
            if not task:
                raise self.Error("과제를 찾을 수 없습니다.", 404)
            self.class_access(db, actor, task["class_id"], "read")

            records = []
            query = """
                SELECT r.*, u.display_name AS student_name, m.number AS student_number
                FROM general_task_records r
                JOIN users u ON u.id = r.student_id
                LEFT JOIN class_members m ON m.class_id = r.class_id AND m.student_id = r.student_id
                WHERE r.task_id = ?
                ORDER BY CAST(m.number AS INTEGER), u.display_name
            """
            for row in db.execute(query, (task_id,)):
                records.append(dict(row))
            return {
                "task": {
                    "id": task["id"],
                    "class_id": task["class_id"],
                    "title": task["title"],
                    "due_at": task["due_at"],
                    "status": task["status"],
                },
                "records": records,
                "summary": self._get_task_summary_stats(db, task_id),
            }

    # --------------------------------------------------------------------------
    # General Tasks (일반 과제) - Student Actions
    # --------------------------------------------------------------------------

    def complete_general_task(self, actor, payload):
        """Student marks assigned general task as completed. Idempotent & concurrency-checked."""
        if not isinstance(payload, dict):
            raise self.Error("입력 형식을 확인해 주세요.")
        task_id = payload.get("task_id")
        if not task_id:
            raise self.Error("과제 식별자를 확인해 주세요.")
        expected_revision = payload.get("expected_revision")

        with self.connection() as db:
            self.role(db, actor, "student")
            task = db.execute("SELECT * FROM general_tasks WHERE id=?", (task_id,)).fetchone()
            if not task or task["status"] != "published":
                raise self.Error("진행 중인 과제만 완료 처리할 수 있습니다.", 404)

            # Check membership & target
            member = db.execute(
                "SELECT * FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                (task["class_id"], actor)
            ).fetchone()
            if not member:
                raise self.Error("소속된 학급의 과제만 완료할 수 있습니다.", 403)

            target_students = json.loads(task["target_student_ids"] or "[]")
            if task["target_type"] == "selected" and actor not in target_students:
                raise self.Error("본인에게 배정된 과제만 완료할 수 있습니다.", 403)

            record_id = f"{task_id}__{actor}"
            rec = db.execute("SELECT * FROM general_task_records WHERE id=?", (record_id,)).fetchone()
            now_str = utc_now()

            if not rec:
                # First time record creation and completion
                db.execute(
                    """INSERT INTO general_task_records
                       (id, task_id, class_id, student_id, status, completed_at, revision, created_at, updated_at)
                       VALUES (?, ?, ?, ?, 'completed', ?, 2, ?, ?)""",
                    (record_id, task_id, task["class_id"], actor, now_str, now_str, now_str)
                )
                self._audit(db, actor, "complete_general_task", "general_task_record", record_id)
                return {
                    "id": record_id,
                    "task_id": task_id,
                    "status": "completed",
                    "completed_at": now_str,
                    "revision": 2,
                    "already_completed": False,
                }

            current_rev = rec["revision"]
            if expected_revision is not None and int(expected_revision) != current_rev:
                raise self.Error("과제 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409)

            # If already completed or verified: Idempotent return
            if rec["status"] in {"completed", "verified"}:
                return {
                    "id": record_id,
                    "task_id": task_id,
                    "status": rec["status"],
                    "completed_at": rec["completed_at"],
                    "verified_at": rec["verified_at"],
                    "revision": current_rev,
                    "already_completed": True,
                }

            if rec["status"] in {"exempted", "cancelled"}:
                raise self.Error("면제되거나 취소된 과제는 완료 처리할 수 없습니다.", 400)

            new_revision = rec["revision"] + 1
            db.execute(
                """UPDATE general_task_records
                   SET status='completed', completed_at=?, revision=?, updated_at=?
                   WHERE id=?""",
                (now_str, new_revision, now_str, record_id)
            )
            self._audit(db, actor, "complete_general_task", "general_task_record", record_id)
            return {
                "id": record_id,
                "task_id": task_id,
                "status": "completed",
                "completed_at": now_str,
                "revision": new_revision,
                "already_completed": False,
            }

    # --------------------------------------------------------------------------
    # General Tasks (일반 과제) - Teacher Verification & Exemption
    # --------------------------------------------------------------------------

    def verify_general_task_record(self, actor, payload):
        """Teacher marks student completion as verified."""
        if not isinstance(payload, dict):
            raise self.Error("입력 형식을 확인해 주세요.")
        task_id = payload.get("task_id")
        student_id = payload.get("student_id")
        expected_revision = payload.get("expected_revision")
        if not task_id or not student_id:
            raise self.Error("과제 및 학생 식별자를 확인해 주세요.")

        with self.connection() as db:
            self.role(db, actor, "teacher")
            task = db.execute("SELECT * FROM general_tasks WHERE id=?", (task_id,)).fetchone()
            if not task:
                raise self.Error("과제를 찾을 수 없습니다.", 404)
            self.class_access(db, actor, task["class_id"], "grade")

            record_id = f"{task_id}__{student_id}"
            rec = db.execute("SELECT * FROM general_task_records WHERE id=?", (record_id,)).fetchone()
            if not rec:
                raise self.Error("해당 학생의 과제 기록을 찾을 수 없습니다.", 404)

            if expected_revision is not None and int(expected_revision) != rec["revision"]:
                raise self.Error("과제 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409)

            if rec["status"] == "verified":
                return dict(rec)

            if rec["status"] != "completed":
                if rec["status"] == "assigned":
                    raise self.Error("학생이 완료한 과제만 확인할 수 있습니다.", 400)
                if rec["status"] == "needs_revision":
                    raise self.Error("보완 후 학생이 재완료한 과제만 확인할 수 있습니다.", 400)
                raise self.Error("완료 상태인 과제만 확인할 수 있습니다.", 400)

            now_str = utc_now()
            new_revision = rec["revision"] + 1
            db.execute(
                """UPDATE general_task_records
                   SET status='verified', verified_at=?, revision=?, updated_at=?
                   WHERE id=?""",
                (now_str, new_revision, now_str, record_id)
            )
            self._audit(db, actor, "verify_general_task", "general_task_record", record_id,
                        {"student_id": student_id, "task_id": task_id})
            updated = db.execute("SELECT * FROM general_task_records WHERE id=?", (record_id,)).fetchone()
            return dict(updated)

    def request_general_task_revision(self, actor, payload):
        """Teacher requests student revision with guidance notes. Restricted to completed records."""
        if not isinstance(payload, dict):
            raise self.Error("입력 형식을 확인해 주세요.")
        task_id = payload.get("task_id")
        student_id = payload.get("student_id")
        expected_revision = payload.get("expected_revision")
        note = payload.get("revision_note", "")
        if not task_id or not student_id:
            raise self.Error("과제 및 학생 식별자를 확인해 주세요.")
        try:
            clean_note = clean_text(note, "재확인 안내 문구", 2000, True)
        except ValueError as exc:
            raise self.Error(str(exc))

        with self.connection() as db:
            self.role(db, actor, "teacher")
            task = db.execute("SELECT * FROM general_tasks WHERE id=?", (task_id,)).fetchone()
            if not task:
                raise self.Error("과제를 찾을 수 없습니다.", 404)
            self.class_access(db, actor, task["class_id"], "grade")

            record_id = f"{task_id}__{student_id}"
            rec = db.execute("SELECT * FROM general_task_records WHERE id=?", (record_id,)).fetchone()
            if not rec:
                raise self.Error("해당 학생의 과제 기록을 찾을 수 없습니다.", 404)

            if expected_revision is not None and int(expected_revision) != rec["revision"]:
                raise self.Error("과제 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409)

            if rec["status"] != "completed":
                if rec["status"] == "assigned":
                    raise self.Error("학생이 완료한 과제에만 보완을 요청할 수 있습니다.", 400)
                if rec["status"] == "needs_revision":
                    raise self.Error("이미 보완 요청 중인 과제입니다.", 400)
                if rec["status"] == "verified":
                    raise self.Error("확인 완료된 과제는 확인 취소 후 보완을 요청해 주세요.", 400)
                raise self.Error("완료 상태인 과제에만 보완을 요청할 수 있습니다.", 400)

            now_str = utc_now()
            new_revision = rec["revision"] + 1
            db.execute(
                """UPDATE general_task_records
                   SET status='needs_revision', revision_note=?, revision_requested_at=?,
                       revision=?, updated_at=? WHERE id=?""",
                (clean_note, now_str, new_revision, now_str, record_id)
            )
            self._audit(db, actor, "request_task_revision", "general_task_record", record_id,
                        {"student_id": student_id, "revision_note": clean_note})
            updated = db.execute("SELECT * FROM general_task_records WHERE id=?", (record_id,)).fetchone()
            return dict(updated)

    def reopen_general_task_record(self, actor, payload):
        """Teacher reopens or revokes verification of a task record with mandatory reason and audit."""
        if not isinstance(payload, dict):
            raise self.Error("입력 형식을 확인해 주세요.")
        task_id = payload.get("task_id")
        student_id = payload.get("student_id")
        expected_revision = payload.get("expected_revision")
        reason = payload.get("reason", "")
        target_status = payload.get("status", "completed")
        revision_note = payload.get("revision_note", "")

        if not task_id or not student_id:
            raise self.Error("과제 및 학생 식별자를 확인해 주세요.")
        try:
            clean_reason = clean_text(reason, "사유", 1000, True)
        except ValueError as exc:
            raise self.Error(str(exc))

        if target_status not in {"completed", "needs_revision", "assigned"}:
            raise self.Error("재개할 상태를 확인해 주세요.", 400)

        with self.connection() as db:
            self.role(db, actor, "teacher")
            task = db.execute("SELECT * FROM general_tasks WHERE id=?", (task_id,)).fetchone()
            if not task:
                raise self.Error("과제를 찾을 수 없습니다.", 404)
            self.class_access(db, actor, task["class_id"], "grade")

            record_id = f"{task_id}__{student_id}"
            rec = db.execute("SELECT * FROM general_task_records WHERE id=?", (record_id,)).fetchone()
            if not rec:
                raise self.Error("해당 학생의 과제 기록을 찾을 수 없습니다.", 404)

            if expected_revision is not None and int(expected_revision) != rec["revision"]:
                raise self.Error("과제 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409)

            if rec["status"] not in {"verified", "exempted", "cancelled"}:
                raise self.Error("확인 완료 또는 면제/취소된 과제만 재개할 수 있습니다.", 400)

            now_str = utc_now()
            new_revision = rec["revision"] + 1
            note_to_save = clean_text(revision_note, "보완 안내 문구", 2000, False) if revision_note else rec["revision_note"]

            db.execute(
                """UPDATE general_task_records
                   SET status=?, verified_at=NULL, revision_note=?,
                       revision_requested_at=?, exemption_reason='', revision=?, updated_at=?
                   WHERE id=?""",
                (target_status, note_to_save,
                 now_str if target_status == "needs_revision" else rec["revision_requested_at"],
                 new_revision, now_str, record_id)
            )
            self._audit(db, actor, "reopen_general_task", "general_task_record", record_id,
                        {"student_id": student_id, "task_id": task_id, "reason": clean_reason, "target_status": target_status})
            updated = db.execute("SELECT * FROM general_task_records WHERE id=?", (record_id,)).fetchone()
            return dict(updated)

    def exempt_general_task_record(self, actor, payload):
        """Teacher marks task record as exempted or cancelled with audited reason."""
        if not isinstance(payload, dict):
            raise self.Error("입력 형식을 확인해 주세요.")
        task_id = payload.get("task_id")
        student_id = payload.get("student_id")
        target_status = payload.get("status", "exempted")
        expected_revision = payload.get("expected_revision")
        reason = payload.get("reason", "")

        if not task_id or not student_id:
            raise self.Error("과제 및 학생 식별자를 확인해 주세요.")
        if target_status not in {"exempted", "cancelled"}:
            raise self.Error("면제 또는 취소 상태를 지정해 주세요.")
        try:
            clean_reason = clean_text(reason, "사유", 1000, True)
        except ValueError as exc:
            raise self.Error(str(exc))

        with self.connection() as db:
            self.role(db, actor, "teacher")
            task = db.execute("SELECT * FROM general_tasks WHERE id=?", (task_id,)).fetchone()
            if not task:
                raise self.Error("과제를 찾을 수 없습니다.", 404)
            self.class_access(db, actor, task["class_id"], "assign")

            record_id = f"{task_id}__{student_id}"
            rec = db.execute("SELECT * FROM general_task_records WHERE id=?", (record_id,)).fetchone()
            if not rec:
                raise self.Error("해당 학생의 과제 기록을 찾을 수 없습니다.", 404)

            if expected_revision is not None and int(expected_revision) != rec["revision"]:
                raise self.Error("과제 상태가 변경되었습니다. 새로고침 후 다시 시도해 주세요.", 409)

            now_str = utc_now()
            new_revision = rec["revision"] + 1
            db.execute(
                """UPDATE general_task_records
                   SET status=?, exemption_reason=?, revision=?, updated_at=?
                   WHERE id=?""",
                (target_status, clean_reason, new_revision, now_str, record_id)
            )
            self._audit(db, actor, "exempt_general_task", "general_task_record", record_id,
                        {"student_id": student_id, "status": target_status, "reason": clean_reason})
            updated = db.execute("SELECT * FROM general_task_records WHERE id=?", (record_id,)).fetchone()
            return dict(updated)

    # --------------------------------------------------------------------------
    # Announcements (알림장) - Teacher & Student
    # --------------------------------------------------------------------------

    def save_announcement(self, actor, payload):
        """Teacher creates or updates a class notice/announcement with version tracking."""
        if not isinstance(payload, dict):
            raise self.Error("입력 형식을 확인해 주세요.")
        class_id = payload.get("class_id")
        if not class_id or not isinstance(class_id, str):
            raise self.Error("학급을 확인해 주세요.")

        try:
            title = clean_text(payload.get("title"), "공지 제목", 200, True)
            content = clean_text(payload.get("content", ""), "공지 내용", 20000, False)
        except ValueError as exc:
            raise self.Error(str(exc))

        status = payload.get("status", "draft")
        if status not in {"draft", "published", "archived"}:
            raise self.Error("공지 상태를 확인해 주세요.")

        require_recheck = 1 if payload.get("require_recheck") is True else 0
        announcement_id = payload.get("id")
        now_str = utc_now()

        with self.connection() as db:
            self.role(db, actor, "teacher")
            self.class_access(db, actor, class_id, "publish")

            if announcement_id:
                existing = db.execute("SELECT * FROM announcements WHERE id=?", (announcement_id,)).fetchone()
                if not existing:
                    raise self.Error("공지를 찾을 수 없습니다.", 404)
                if existing["class_id"] != class_id:
                    raise self.Error("학급 정보가 일치하지 않습니다.", 403)

                # Increment version on edit if it is or was published
                new_version = existing["version"]
                if existing["status"] == "published" or status == "published":
                    if existing["title"] != title or existing["content"] != content or existing["require_recheck"] != require_recheck:
                        new_version += 1

                published_at = existing["published_at"]
                if status == "published" and not published_at:
                    published_at = now_str

                db.execute(
                    """UPDATE announcements
                       SET title=?, content=?, status=?, version=?, require_recheck=?,
                           published_at=?, updated_at=? WHERE id=?""",
                    (title, content, status, new_version, require_recheck, published_at, now_str, announcement_id)
                )
                self._audit(db, actor, "update_announcement", "announcement", announcement_id,
                            {"version": new_version, "status": status})
            else:
                announcement_id = task_ident()
                published_at = now_str if status == "published" else None
                db.execute(
                    """INSERT INTO announcements
                       (id, class_id, author_id, title, content, status, version, require_recheck,
                        published_at, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)""",
                    (announcement_id, class_id, actor, title, content, status, require_recheck,
                     published_at, now_str, now_str)
                )
                self._audit(db, actor, "create_announcement", "announcement", announcement_id,
                            {"version": 1, "status": status})

            row = db.execute("SELECT * FROM announcements WHERE id=?", (announcement_id,)).fetchone()
            res = dict(row)
            res["require_recheck"] = bool(res["require_recheck"])
            return res

    def set_announcement_status(self, actor, payload):
        """Teacher changes announcement status."""
        if not isinstance(payload, dict):
            raise self.Error("입력 형식을 확인해 주세요.")
        announcement_id = payload.get("id")
        status = payload.get("status")
        if not announcement_id or status not in {"draft", "published", "archived"}:
            raise self.Error("공지 식별자와 상태를 확인해 주세요.")

        with self.connection() as db:
            self.role(db, actor, "teacher")
            ann = db.execute("SELECT * FROM announcements WHERE id=?", (announcement_id,)).fetchone()
            if not ann:
                raise self.Error("공지를 찾을 수 없습니다.", 404)
            self.class_access(db, actor, ann["class_id"], "publish")

            now_str = utc_now()
            published_at = ann["published_at"]
            if status == "published" and not published_at:
                published_at = now_str

            db.execute(
                "UPDATE announcements SET status=?, published_at=?, updated_at=? WHERE id=?",
                (status, published_at, now_str, announcement_id)
            )
            self._audit(db, actor, "set_announcement_status", "announcement", announcement_id, {"status": status})
            updated = db.execute("SELECT * FROM announcements WHERE id=?", (announcement_id,)).fetchone()
            res = dict(updated)
            res["require_recheck"] = bool(res["require_recheck"])
            return res

    def get_announcements(self, actor, class_id=None):
        """Lists announcements for teacher (with read counts) or student (with ack status)."""
        with self.connection() as db:
            user = db.execute("SELECT * FROM users WHERE id=? AND status='active'", (actor,)).fetchone()
            if not user:
                raise self.Error("사용자를 찾을 수 없습니다.", 401)

            if user["role"] == "teacher":
                if not class_id:
                    raise self.Error("학급을 선택해 주세요.")
                self.class_access(db, actor, class_id, "read")
                total_students = db.execute(
                    "SELECT COUNT(*) AS c FROM class_members WHERE class_id=? AND status='active'",
                    (class_id,)
                ).fetchone()["c"]

                announcements = []
                for row in db.execute(
                    "SELECT * FROM announcements WHERE class_id=? ORDER BY created_at DESC",
                    (class_id,)
                ):
                    ann = dict(row)
                    ann["require_recheck"] = bool(ann["require_recheck"])
                    # Count students who acknowledged the current version
                    current_ack_count = db.execute(
                        """SELECT COUNT(*) AS c FROM announcement_reads
                           WHERE announcement_id=? AND acknowledged_version=?""",
                        (ann["id"], ann["version"])
                    ).fetchone()["c"]
                    ann["stats"] = {
                        "total_students": total_students,
                        "acknowledged_count": current_ack_count,
                        "unacknowledged_count": max(0, total_students - current_ack_count),
                    }
                    announcements.append(ann)
                return announcements

            elif user["role"] == "student":
                if class_id:
                    member = db.execute(
                        "SELECT * FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                        (class_id, actor)
                    ).fetchone()
                    if not member:
                        raise self.Error("소속된 학급의 공지만 확인할 수 있습니다.", 403)
                    class_ids = [class_id]
                else:
                    class_ids = [
                        r["class_id"] for r in db.execute(
                            "SELECT class_id FROM class_members WHERE student_id=? AND status='active'",
                            (actor,)
                        )
                    ]

                if not class_ids:
                    return []

                placeholders = ",".join("?" for _ in class_ids)
                query = f"""SELECT * FROM announcements WHERE class_id IN ({placeholders})
                            AND status='published' ORDER BY published_at DESC, created_at DESC"""
                announcements = []
                for row in db.execute(query, class_ids):
                    ann = dict(row)
                    ann["require_recheck"] = bool(ann["require_recheck"])
                    read_rec = db.execute(
                        "SELECT * FROM announcement_reads WHERE announcement_id=? AND student_id=?",
                        (ann["id"], actor)
                    ).fetchone()

                    ack_version = read_rec["acknowledged_version"] if read_rec else 0
                    ack_at = read_rec["acknowledged_at"] if read_rec else None

                    # If require_recheck is True and student acknowledged older version, or never acknowledged
                    needs_recheck = False
                    if ack_version == 0:
                        needs_recheck = True
                    elif ann["require_recheck"] and ack_version < ann["version"]:
                        needs_recheck = True

                    ann["read_status"] = {
                        "acknowledged": ack_version > 0,
                        "acknowledged_version": ack_version,
                        "acknowledged_at": ack_at,
                        "needs_recheck": needs_recheck,
                        "is_latest_version": ack_version == ann["version"],
                    }
                    announcements.append(ann)
                return announcements

            else:
                raise self.Error("접근 권한이 없습니다.", 403)

    def get_announcement_reads(self, actor, announcement_id):
        """Teacher inspects read/acknowledgment records of an announcement."""
        if not announcement_id:
            raise self.Error("공지 식별자를 확인해 주세요.")
        with self.connection() as db:
            self.role(db, actor, "teacher")
            ann = db.execute("SELECT * FROM announcements WHERE id=?", (announcement_id,)).fetchone()
            if not ann:
                raise self.Error("공지를 찾을 수 없습니다.", 404)
            self.class_access(db, actor, ann["class_id"], "read")

            reads = []
            query = """
                SELECT m.student_id, u.display_name AS student_name, m.number AS student_number,
                       r.acknowledged_version, r.acknowledged_at
                FROM class_members m
                JOIN users u ON u.id = m.student_id
                LEFT JOIN announcement_reads r ON r.announcement_id = ? AND r.student_id = m.student_id
                WHERE m.class_id = ? AND m.status = 'active'
                ORDER BY CAST(m.number AS INTEGER), u.display_name
            """
            for row in db.execute(query, (announcement_id, ann["class_id"])):
                item = dict(row)
                ack_v = item["acknowledged_version"] or 0
                item["acknowledged"] = ack_v > 0
                item["is_current_version"] = ack_v == ann["version"]
                reads.append(item)

            return {
                "announcement": {
                    "id": ann["id"],
                    "class_id": ann["class_id"],
                    "title": ann["title"],
                    "version": ann["version"],
                    "require_recheck": bool(ann["require_recheck"]),
                    "published_at": ann["published_at"],
                },
                "reads": reads,
            }

    def acknowledge_announcement(self, actor, payload):
        """Student marks a published announcement as read/acknowledged."""
        if not isinstance(payload, dict):
            raise self.Error("입력 형식을 확인해 주세요.")
        announcement_id = payload.get("announcement_id")
        if not announcement_id:
            raise self.Error("공지 식별자를 확인해 주세요.")

        with self.connection() as db:
            self.role(db, actor, "student")
            ann = db.execute("SELECT * FROM announcements WHERE id=?", (announcement_id,)).fetchone()
            if not ann or ann["status"] != "published":
                raise self.Error("게시 중인 공지만 확인할 수 있습니다.", 404)

            member = db.execute(
                "SELECT * FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                (ann["class_id"], actor)
            ).fetchone()
            if not member:
                raise self.Error("소속된 학급의 공지만 확인할 수 있습니다.", 403)

            read_id = f"{announcement_id}__{actor}"
            now_str = utc_now()
            db.execute(
                """INSERT OR REPLACE INTO announcement_reads
                   (id, announcement_id, class_id, student_id, acknowledged_version, acknowledged_at, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, COALESCE((SELECT created_at FROM announcement_reads WHERE id=?), ?), ?)""",
                (read_id, announcement_id, ann["class_id"], actor, ann["version"], now_str, read_id, now_str, now_str)
            )
            self._audit(db, actor, "acknowledge_announcement", "announcement_read", read_id,
                        {"announcement_id": announcement_id, "version": ann["version"]})
            return {
                "status": "acknowledged",
                "announcement_id": announcement_id,
                "acknowledged_version": ann["version"],
                "acknowledged_at": now_str,
            }
