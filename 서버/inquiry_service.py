"""Together Inquiry Lab ('함께 탐구실') Group Collaborative Learning Service.

Provides normalized storage, group formation, role assignment/rotation,
optimistic locking for shared workspace, mission linking with graceful degradation,
group reflections, and strictly confidential individual exit tickets.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import random
import re
import secrets
import sqlite3
import uuid
import xml.etree.ElementTree as ET
import zipfile
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class InquiryError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ident() -> str:
    return uuid.uuid4().hex


def clean_text(value: Any, name: str, limit: int = 5000, required: bool = True) -> str:
    if value is None:
        if not required:
            return ""
        raise InquiryError(f"{name}을(를) 확인해 주세요.", 400)
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise InquiryError(f"{name}을(를) 확인해 주세요.", 400)
    return value.strip()


# Group color palette (calm, distinct, child-friendly)
GROUP_COLORS = [
    "#1E6B4B",  # Chalkboard Forest
    "#2563EB",  # Ocean Blue
    "#D97706",  # Warm Amber
    "#9333EA",  # Soft Violet
    "#DC2626",  # Rose Red
    "#0D9488",  # Pine Teal
    "#EA580C",  # Sunset Orange
    "#4F46E5",  # Royal Indigo
]

# Standard classroom collaborative roles
STANDARD_ROLES = ["진행자", "기록자", "발표자", "자료 탐색자"]
EXTENDED_ROLES = ["진행자", "기록자", "발표자", "자료 탐색자", "시간 지킴이", "나눔이"]

# O8: an activity's subject. Same elementary list and order as essay.js SUBJECT_OPTIONS.
INQUIRY_SUBJECTS = (
    "국어", "수학", "사회", "과학", "영어", "도덕", "실과", "체육", "음악", "미술",
    "바른 생활", "슬기로운 생활", "즐거운 생활",
)
DEFAULT_INQUIRY_SUBJECT = "과학"


def _inquiry_subject(value: Any) -> Optional[str]:
    """The subject when ``value`` names one in the list (spaces trimmed), otherwise None."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    return value if value in INQUIRY_SUBJECTS else None


def generate_entry_code() -> str:
    # 6-character uppercase alphanumeric without easily confused glyphs (0, O, 1, I)
    alphabet = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
    return "".join(secrets.choice(alphabet) for _ in range(6))


from .jigsaw_inquiry import JigsawInquiryLocalMixin


class InquiryService(JigsawInquiryLocalMixin):
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = str(
            db_path
            or os.environ.get(
                "ESSAY_DB_PATH",
                os.path.join(os.path.dirname(__file__), "data", "essay_assessment.sqlite3"),
            )
        )
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize_tables()

    @contextmanager
    def connection(self):
        conn = sqlite3.connect(self.db_path, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @contextmanager
    def read_connection(self):
        if self.db_path == ":memory:":
            with self.connection() as db:
                yield db
            return
        uri = Path(self.db_path).absolute().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=15)) as conn:
            conn.row_factory = sqlite3.Row
            yield conn

    def _initialize_tables(self) -> None:
        with self.connection() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS inquiry_activities (
                    id TEXT PRIMARY KEY,
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    teacher_id TEXT NOT NULL REFERENCES users(id),
                    title TEXT NOT NULL,
                    learning_goal TEXT NOT NULL,
                    guide TEXT NOT NULL DEFAULT '',
                    expected_duration INTEGER NOT NULL DEFAULT 40,
                    stages TEXT NOT NULL DEFAULT '["문제 탐색", "모둠 토의", "결론 도출", "공유 및 성찰"]',
                    current_stage_index INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'waiting',
                    entry_code TEXT NOT NULL UNIQUE,
                    code_active INTEGER NOT NULL DEFAULT 1,
                    mission_config TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    closed_at TEXT DEFAULT NULL
                );

                CREATE TABLE IF NOT EXISTS inquiry_groups (
                    id TEXT PRIMARY KEY,
                    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    color TEXT NOT NULL DEFAULT '#1E6B4B',
                    order_index INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS inquiry_group_members (
                    id TEXT PRIMARY KEY,
                    group_id TEXT NOT NULL REFERENCES inquiry_groups(id) ON DELETE CASCADE,
                    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
                    student_id TEXT NOT NULL REFERENCES users(id),
                    role TEXT NOT NULL DEFAULT '진행자',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(activity_id, student_id)
                );

                CREATE TABLE IF NOT EXISTS inquiry_shared_notes (
                    id TEXT PRIMARY KEY,
                    group_id TEXT NOT NULL UNIQUE REFERENCES inquiry_groups(id) ON DELETE CASCADE,
                    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
                    version INTEGER NOT NULL DEFAULT 1,
                    cards_json TEXT NOT NULL DEFAULT '[]',
                    conclusion TEXT NOT NULL DEFAULT '',
                    checklist_json TEXT NOT NULL DEFAULT '[]',
                    mission_progress_json TEXT NOT NULL DEFAULT '{}',
                    updated_by TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS inquiry_group_reflections (
                    id TEXT PRIMARY KEY,
                    group_id TEXT NOT NULL UNIQUE REFERENCES inquiry_groups(id) ON DELETE CASCADE,
                    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
                    collaboration_praise TEXT NOT NULL DEFAULT '',
                    evidence_used TEXT NOT NULL DEFAULT '',
                    next_improvements TEXT NOT NULL DEFAULT '',
                    updated_by TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS inquiry_exit_tickets (
                    id TEXT PRIMARY KEY,
                    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
                    group_id TEXT NOT NULL REFERENCES inquiry_groups(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    my_contribution TEXT NOT NULL DEFAULT '',
                    learned_new TEXT NOT NULL DEFAULT '',
                    remaining_questions TEXT NOT NULL DEFAULT '',
                    submitted_at TEXT NOT NULL,
                    UNIQUE(activity_id, student_id)
                );

                CREATE TABLE IF NOT EXISTS inquiry_teacher_notes (
                    id TEXT PRIMARY KEY,
                    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
                    group_id TEXT NOT NULL REFERENCES inquiry_groups(id) ON DELETE CASCADE,
                    teacher_id TEXT NOT NULL REFERENCES users(id),
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(activity_id, group_id)
                );

                CREATE TABLE IF NOT EXISTS inquiry_group_history (
                    id TEXT PRIMARY KEY,
                    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
                    snapshot_type TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS inquiry_files (
                    id TEXT PRIMARY KEY,
                    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
                    group_id TEXT NOT NULL REFERENCES inquiry_groups(id) ON DELETE CASCADE,
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    file_name TEXT NOT NULL,
                    file_type TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    uploader_id TEXT NOT NULL REFERENCES users(id),
                    uploader_name TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    file_blob BLOB
                );

                CREATE TABLE IF NOT EXISTS inquiry_personal_summaries (
                    id TEXT PRIMARY KEY,
                    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
                    student_id TEXT NOT NULL REFERENCES users(id),
                    topic_id TEXT NOT NULL,
                    summary_text TEXT NOT NULL DEFAULT '',
                    key_points TEXT NOT NULL DEFAULT '[]',
                    updated_at TEXT NOT NULL,
                    UNIQUE(activity_id, student_id)
                );

                CREATE TABLE IF NOT EXISTS inquiry_process_events (
                    id TEXT PRIMARY KEY,
                    activity_id TEXT NOT NULL REFERENCES inquiry_activities(id) ON DELETE CASCADE,
                    class_id TEXT NOT NULL,
                    group_id TEXT,
                    student_id TEXT,
                    event_type TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_inquiry_act_class ON inquiry_activities(class_id);
                CREATE INDEX IF NOT EXISTS idx_inquiry_act_teacher ON inquiry_activities(teacher_id);
                CREATE INDEX IF NOT EXISTS idx_inquiry_act_code ON inquiry_activities(entry_code);
                CREATE INDEX IF NOT EXISTS idx_inquiry_grp_act ON inquiry_groups(activity_id);
                CREATE INDEX IF NOT EXISTS idx_inquiry_mem_act_std ON inquiry_group_members(activity_id, student_id);
                CREATE INDEX IF NOT EXISTS idx_inquiry_ticket_act_std ON inquiry_exit_tickets(activity_id, student_id);
                CREATE INDEX IF NOT EXISTS idx_inquiry_hist_act ON inquiry_group_history(activity_id);
                CREATE INDEX IF NOT EXISTS idx_inquiry_files_act_grp ON inquiry_files(activity_id, group_id);
                CREATE INDEX IF NOT EXISTS idx_inquiry_ps_act_std ON inquiry_personal_summaries(activity_id, student_id);
                CREATE INDEX IF NOT EXISTS idx_inquiry_pe_act ON inquiry_process_events(activity_id);
                """
            )
            for col_sql in (
                "ALTER TABLE inquiry_groups ADD COLUMN status TEXT NOT NULL DEFAULT 'active'",
                "ALTER TABLE inquiry_activities ADD COLUMN mode TEXT NOT NULL DEFAULT 'standard'",
                "ALTER TABLE inquiry_activities ADD COLUMN jigsaw_config TEXT NOT NULL DEFAULT '{}'",
                "ALTER TABLE inquiry_groups ADD COLUMN group_type TEXT NOT NULL DEFAULT 'standard'",
                "ALTER TABLE inquiry_groups ADD COLUMN topic_id TEXT",
                "ALTER TABLE inquiry_group_members ADD COLUMN home_group_id TEXT",
                "ALTER TABLE inquiry_group_members ADD COLUMN expert_group_id TEXT",
                "ALTER TABLE inquiry_group_members ADD COLUMN topic_id TEXT",
                "ALTER TABLE inquiry_group_members ADD COLUMN explanation_status TEXT NOT NULL DEFAULT 'pending'",
                "ALTER TABLE inquiry_group_members ADD COLUMN explanation_note TEXT NOT NULL DEFAULT ''",
                "ALTER TABLE inquiry_group_members ADD COLUMN teacher_confirmed INTEGER NOT NULL DEFAULT 0",
                "ALTER TABLE inquiry_activities ADD COLUMN subject TEXT NOT NULL DEFAULT '과학'",
            ):
                try:
                    db.execute(col_sql)
                except sqlite3.OperationalError:
                    pass

    # ---------------------------------------------------------
    # Authorization & Validation Helpers
    # ---------------------------------------------------------
    def _verify_group_in_activity(
        self, db: sqlite3.Connection, group_id: str, activity_id: str
    ) -> Dict[str, Any]:
        grp = db.execute(
            "SELECT * FROM inquiry_groups WHERE id=? AND activity_id=?",
            (group_id, activity_id),
        ).fetchone()
        if not grp:
            raise InquiryError("해당 활동에 속한 모둠을 찾을 수 없습니다.", 404)
        return dict(grp)
    def _verify_teacher(self, db: sqlite3.Connection, actor_id: str) -> Dict[str, Any]:
        user = db.execute(
            "SELECT * FROM users WHERE id=? AND status='active'", (actor_id,)
        ).fetchone()
        if not user or user["role"] != "teacher":
            raise InquiryError("교사 권한이 필요합니다.", 403)
        return dict(user)

    def _verify_class_owner(
        self, db: sqlite3.Connection, actor_id: str, class_id: str
    ) -> Dict[str, Any]:
        self._verify_teacher(db, actor_id)
        room = db.execute(
            "SELECT * FROM classes WHERE id=? AND teacher_id=? AND status='active'",
            (class_id, actor_id),
        ).fetchone()
        if not room:
            raise InquiryError("담당 학급만 활동을 관리할 수 있습니다.", 403)
        return dict(room)

    def _get_activity_row(
        self, db: sqlite3.Connection, activity_id: str
    ) -> sqlite3.Row:
        row = db.execute(
            "SELECT * FROM inquiry_activities WHERE id=?", (activity_id,)
        ).fetchone()
        if not row:
            raise InquiryError("활동을 찾을 수 없습니다.", 404)
        return row

    def _verify_activity_owner(
        self, db: sqlite3.Connection, actor_id: str, activity_id: str
    ) -> Dict[str, Any]:
        self._verify_teacher(db, actor_id)
        row = self._get_activity_row(db, activity_id)
        if row["teacher_id"] != actor_id:
            raise InquiryError("해당 활동에 대한 관리 권한이 없습니다.", 403)
        return dict(row)

    def _verify_student_in_class(
        self, db: sqlite3.Connection, student_id: str, class_id: str
    ) -> Dict[str, Any]:
        member = db.execute(
            """
            SELECT u.id, u.display_name, m.number, c.name AS class_name
            FROM class_members m
            JOIN users u ON u.id=m.student_id
            JOIN classes c ON c.id=m.class_id
            WHERE m.class_id=? AND m.student_id=? AND m.status='active'
              AND u.status='active' AND c.status='active'
            """,
            (class_id, student_id),
        ).fetchone()
        if not member:
            raise InquiryError("해당 학급 학생만 참여할 수 있습니다.", 403)
        return dict(member)

    def list_student_activities(self, actor: str) -> List[Dict[str, Any]]:
        """Return only the activities this authenticated student is assigned to.

        The caller must pass the session user ID. The query re-checks the active
        account, student role, active class membership, and an active group
        membership before exposing the minimal card fields. Finished or paused
        activities remain visible as their real status; they are not treated as
        per-student completion.
        """
        with self.read_connection() as db:
            user = db.execute(
                "SELECT id, role FROM users WHERE id=? AND status='active'", (actor,)
            ).fetchone()
            if not user:
                raise InquiryError("사용자 정보가 유효하지 않습니다.", 401)
            if user["role"] != "student":
                raise InquiryError("학생만 자신의 탐구 활동을 조회할 수 있습니다.", 403)

            rows = db.execute(
                """
                SELECT DISTINCT a.id, a.class_id, a.title, a.status, a.created_at
                FROM inquiry_group_members m
                JOIN inquiry_activities a ON a.id=m.activity_id
                JOIN classes c ON c.id=a.class_id
                JOIN class_members cm
                  ON cm.class_id=a.class_id AND cm.student_id=m.student_id
                 AND cm.status='active'
                JOIN users u ON u.id=m.student_id AND u.status='active'
                WHERE m.student_id=? AND c.status='active'
                  AND EXISTS (
                      SELECT 1 FROM inquiry_groups g
                      WHERE g.activity_id=a.id
                        AND (g.id=m.group_id OR g.id=m.home_group_id OR g.id=m.expert_group_id)
                        AND (g.status IS NULL OR g.status!='inactive')
                  )
                ORDER BY
                  CASE a.status
                    WHEN 'in_progress' THEN 0
                    WHEN 'waiting' THEN 1
                    WHEN 'paused' THEN 2
                    WHEN 'finished' THEN 3
                    ELSE 4
                  END,
                  a.created_at DESC,
                  a.title
                """,
                (actor,),
            ).fetchall()
            return [
                {
                    "id": row["id"],
                    "class_id": row["class_id"],
                    "title": row["title"],
                    "status": row["status"],
                }
                for row in rows
            ]

    def list_class_students(self, actor: str, class_id: str) -> List[Dict[str, Any]]:
        with self.read_connection() as db:
            self._verify_class_owner(db, actor, class_id)
            rows = db.execute(
                """
                SELECT u.id, u.display_name, cm.number, cm.status
                FROM class_members cm
                JOIN users u ON u.id=cm.student_id
                WHERE cm.class_id=? AND cm.status='active' AND u.status='active'
                ORDER BY CAST(cm.number AS INTEGER), u.display_name
                """,
                (class_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    # ---------------------------------------------------------
    # Activity CRUD
    # ---------------------------------------------------------
    def create_activity(self, actor: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        class_id = clean_text(payload.get("class_id"), "학급 ID", 64)
        title = clean_text(payload.get("title"), "활동 제목", 100)
        learning_goal = clean_text(payload.get("learning_goal"), "학습 목표", 500)
        guide = str(payload.get("guide") or "").strip()
        expected_duration = int(payload.get("expected_duration") or 40)
        if not (5 <= expected_duration <= 240):
            expected_duration = 40

        stages = payload.get("stages")
        if not isinstance(stages, list) or len(stages) < 2:
            stages = ["문제 탐색", "모둠 토의", "결론 도출", "공유 및 성찰"]
        stages_json = json.dumps([str(s).strip() for s in stages if str(s).strip()], ensure_ascii=False)

        mission_config = payload.get("mission_config") or {}
        if not isinstance(mission_config, dict):
            mission_config = {}
        mission_json = json.dumps(mission_config, ensure_ascii=False)

        mode = str(payload.get("mode") or "standard").strip().lower()
        if mode not in ("standard", "jigsaw"):
            mode = "standard"

        jigsaw_config = payload.get("jigsaw_config") or {}
        if not isinstance(jigsaw_config, dict):
            jigsaw_config = {}
        if mode == "jigsaw":
            jigsaw_config.setdefault("stage", "home_prep")
            jigsaw_config.setdefault("revision", 1)
            jigsaw_config.setdefault("topics", [])
            jigsaw_config.setdefault("exemptions", [])
        jigsaw_json = json.dumps(jigsaw_config, ensure_ascii=False)
        subject = _inquiry_subject(payload.get("subject")) or DEFAULT_INQUIRY_SUBJECT

        activity_id = ident()
        now = utc_now()

        with self.connection() as db:
            self._verify_class_owner(db, actor, class_id)
            # Ensure unique entry code
            for _ in range(10):
                entry_code = generate_entry_code()
                exists = db.execute(
                    "SELECT 1 FROM inquiry_activities WHERE entry_code=?", (entry_code,)
                ).fetchone()
                if not exists:
                    break
            else:
                entry_code = secrets.token_hex(3).upper()

            db.execute(
                """
                INSERT INTO inquiry_activities (
                    id, class_id, teacher_id, title, learning_goal, guide,
                    expected_duration, stages, current_stage_index, status,
                    entry_code, code_active, mission_config, mode, jigsaw_config, subject, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 'waiting', ?, 1, ?, ?, ?, ?, ?, ?)
                """,
                (
                    activity_id,
                    class_id,
                    actor,
                    title,
                    learning_goal,
                    guide,
                    expected_duration,
                    stages_json,
                    entry_code,
                    mission_json,
                    mode,
                    jigsaw_json,
                    subject,
                    now,
                    now,
                ),
            )

        return self.get_activity(actor, activity_id)

    def list_activities(
        self, actor: str, class_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        with self.connection() as db:
            self._verify_teacher(db, actor)
            query = """
                SELECT a.*, c.name AS class_name,
                       (SELECT COUNT(*) FROM inquiry_groups g WHERE g.activity_id=a.id AND (g.status IS NULL OR g.status != 'inactive')) AS group_count,
                       (SELECT COUNT(*) FROM inquiry_group_members m WHERE m.activity_id=a.id) AS member_count
                FROM inquiry_activities a
                JOIN classes c ON c.id=a.class_id
                WHERE a.teacher_id=?
            """
            params: List[Any] = [actor]
            if class_id:
                query += " AND a.class_id=?"
                params.append(class_id)
            query += " ORDER BY a.created_at DESC"

            rows = db.execute(query, params).fetchall()
            result = []
            for r in rows:
                item = dict(r)
                item["stages"] = json.loads(item["stages"])
                item["mission_config"] = json.loads(item["mission_config"])
                result.append(item)
            return result

    def get_activity(self, actor: str, activity_id: str) -> Dict[str, Any]:
        with self.connection() as db:
            row = self._get_activity_row(db, activity_id)
            act = dict(row)
            act["stages"] = json.loads(act["stages"])
            act["mission_config"] = json.loads(act["mission_config"])
            if act.get("mode") == "jigsaw":
                act["jigsaw_config"] = json.loads(act["jigsaw_config"]) if isinstance(act.get("jigsaw_config"), str) else (act.get("jigsaw_config") or {})
                act["mode"] = "jigsaw"
            else:
                act["jigsaw_config"] = None

            # Check if actor is teacher or student
            user = db.execute(
                "SELECT * FROM users WHERE id=? AND status='active'", (actor,)
            ).fetchone()
            if not user:
                raise InquiryError("사용자 정보를 확인할 수 없습니다.", 401)

            if user["role"] == "teacher":
                if act["teacher_id"] != actor:
                    raise InquiryError("해당 활동에 대한 접근 권한이 없습니다.", 403)
                # Fetch groups and member summary
                groups = self._fetch_activity_groups_detail(db, activity_id)
                act["groups"] = groups
                m_rows = db.execute(
                    """SELECT m.id, m.group_id, m.home_group_id, m.expert_group_id, m.topic_id,
                              m.student_id, m.role, m.explanation_status, m.explanation_note, m.teacher_confirmed,
                              u.display_name as student_name
                       FROM inquiry_group_members m
                       LEFT JOIN users u ON u.id = m.student_id
                       WHERE m.activity_id=?""",
                    (activity_id,),
                ).fetchall()
                act["members"] = [dict(r) for r in m_rows]
                act["is_teacher"] = True
                act["mission_status"] = self._resolve_mission_status(db, act["mission_config"])
                return act
            else:
                # Student check
                self._verify_student_in_class(db, actor, act["class_id"])
                # Find student's group
                mem = db.execute(
                    """
                    SELECT m.group_id, m.home_group_id, m.expert_group_id, m.topic_id, m.role,
                           m.explanation_status, m.explanation_note, m.teacher_confirmed
                    FROM inquiry_group_members m
                    WHERE m.activity_id=? AND m.student_id=?
                    """,
                    (activity_id, actor),
                ).fetchone()

                my_group = None
                if mem:
                    m_data = dict(mem)
                    target_gid = m_data.get("group_id")
                    if act.get("mode") == "jigsaw":
                        j_stage = (act.get("jigsaw_config") or {}).get("stage", "home_prep")
                        if j_stage == "expert_inquiry":
                            target_gid = m_data.get("expert_group_id") or target_gid
                        else:
                            target_gid = m_data.get("home_group_id") or target_gid

                    g_row = db.execute("SELECT name, color FROM inquiry_groups WHERE id=?", (target_gid,)).fetchone() if target_gid else None
                    g_data = dict(g_row) if g_row else {}
                    my_group = {
                        "group_id": target_gid,
                        "home_group_id": m_data.get("home_group_id"),
                        "expert_group_id": m_data.get("expert_group_id"),
                        "topic_id": m_data.get("topic_id"),
                        "role": m_data.get("role", "진행자"),
                        "group_name": g_data.get("name", ""),
                        "group_color": g_data.get("color", "#1E6B4B"),
                        "explanation_status": m_data.get("explanation_status", "pending"),
                        "explanation_note": m_data.get("explanation_note", ""),
                        "teacher_confirmed": bool(m_data.get("teacher_confirmed", 0)),
                    }
                    if act.get("mode") == "jigsaw":
                        act["jigsaw_info"] = {
                            "mode": "jigsaw",
                            "stage": (act.get("jigsaw_config") or {}).get("stage", "home_prep"),
                            "active_group_id": target_gid,
                            "home_group_id": m_data.get("home_group_id"),
                            "expert_group_id": m_data.get("expert_group_id"),
                            "topic_id": m_data.get("topic_id"),
                        }

                act["is_teacher"] = False
                act["my_group"] = my_group
                act["mission_status"] = self._resolve_mission_status(db, act["mission_config"])
                return act

    def update_activity(
        self, actor: str, activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        with self.connection() as db:
            activity = self._verify_activity_owner(db, actor, activity_id)
            if activity.get("status") == "finished":
                raise InquiryError("종료된 활동은 수정할 수 없습니다.", 403)
            title = clean_text(payload.get("title"), "활동 제목", 100)
            learning_goal = clean_text(payload.get("learning_goal"), "학습 목표", 500)
            guide = str(payload.get("guide") or "").strip()
            expected_duration = int(payload.get("expected_duration") or 40)
            if not (5 <= expected_duration <= 240):
                expected_duration = 40

            stages = payload.get("stages")
            if not isinstance(stages, list) or len(stages) < 2:
                stages = ["문제 탐색", "모둠 토의", "결론 도출", "공유 및 성찰"]
            stages_json = json.dumps([str(s).strip() for s in stages if str(s).strip()], ensure_ascii=False)

            mission_config = payload.get("mission_config") or {}
            if not isinstance(mission_config, dict):
                mission_config = {}
            mission_json = json.dumps(mission_config, ensure_ascii=False)

            now = utc_now()
            # A request without a known subject (e.g. from an older screen) keeps the stored one.
            subject = _inquiry_subject(payload.get("subject"))
            if subject:
                db.execute(
                    """
                UPDATE inquiry_activities
                SET title=?, learning_goal=?, guide=?, expected_duration=?,
                    stages=?, mission_config=?, subject=?, updated_at=?
                WHERE id=?
                """,
                    (title, learning_goal, guide, expected_duration, stages_json, mission_json, subject, now, activity_id),
                )
            else:
                db.execute(
                    """
                UPDATE inquiry_activities
                SET title=?, learning_goal=?, guide=?, expected_duration=?,
                    stages=?, mission_config=?, updated_at=?
                WHERE id=?
                """,
                    (title, learning_goal, guide, expected_duration, stages_json, mission_json, now, activity_id),
                )

        return self.get_activity(actor, activity_id)

    def set_activity_status(
        self, actor: str, activity_id: str, status: str
    ) -> Dict[str, Any]:
        valid_statuses = ("waiting", "in_progress", "paused", "finished")
        if status not in valid_statuses:
            raise InquiryError("유효한 활동 상태가 아닙니다.", 400)

        with self.connection() as db:
            self._verify_activity_owner(db, actor, activity_id)
            now = utc_now()
            closed_at = now if status == "finished" else None
            code_active = 0 if status == "finished" else 1

            db.execute(
                """
                UPDATE inquiry_activities
                SET status=?, code_active=?, closed_at=?, updated_at=?
                WHERE id=?
                """,
                (status, code_active, closed_at, now, activity_id),
            )

        return self.get_activity(actor, activity_id)

    def set_activity_stage(
        self, actor: str, activity_id: str, stage_index: int
    ) -> Dict[str, Any]:
        with self.connection() as db:
            act = self._verify_activity_owner(db, actor, activity_id)
            stages = json.loads(act["stages"])
            if not (0 <= stage_index < len(stages)):
                raise InquiryError("유효한 단계 번호가 아닙니다.", 400)

            db.execute(
                "UPDATE inquiry_activities SET current_stage_index=?, updated_at=? WHERE id=?",
                (stage_index, utc_now(), activity_id),
            )

        return self.get_activity(actor, activity_id)

    def clone_activity(
        self, actor: str, activity_id: str, target_class_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Clones the activity definition only.

        Supplying ``target_class_id`` creates a fresh waiting activity in another
        class the same teacher owns. Groups, members, notes, reflections, exit
        tickets, and files are intentionally never copied.
        """
        target_class_id = (
            clean_text(target_class_id, "학급 ID", 64) if target_class_id else None
        )
        with self.connection() as db:
            original = self._verify_activity_owner(db, actor, activity_id)
            class_id = original["class_id"]
            if target_class_id and target_class_id != class_id:
                self._verify_class_owner(db, actor, target_class_id)
                class_id = target_class_id
            new_id = ident()
            now = utc_now()
            for _ in range(10):
                entry_code = generate_entry_code()
                if not db.execute(
                    "SELECT 1 FROM inquiry_activities WHERE entry_code=?", (entry_code,)
                ).fetchone():
                    break
            else:
                entry_code = secrets.token_hex(3).upper()

            db.execute(
                """
                INSERT INTO inquiry_activities (
                    id, class_id, teacher_id, title, learning_goal, guide,
                    expected_duration, stages, current_stage_index, status,
                    entry_code, code_active, mission_config, mode, jigsaw_config, subject, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, 'waiting', ?, 1, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id,
                    class_id,
                    actor,
                    f"{original['title']} (복사본)",
                    original["learning_goal"],
                    original["guide"],
                    original["expected_duration"],
                    original["stages"],
                    entry_code,
                    original["mission_config"],
                    original.get("mode", "standard"),
                    original.get("jigsaw_config", "{}"),
                    _inquiry_subject(original.get("subject")) or DEFAULT_INQUIRY_SUBJECT,
                    now,
                    now,
                ),
            )

        return self.get_activity(actor, new_id)

    def delete_activity(self, actor: str, activity_id: str) -> Dict[str, Any]:
        with self.connection() as db:
            self._verify_activity_owner(db, actor, activity_id)
            db.execute("DELETE FROM inquiry_activities WHERE id=?", (activity_id,))
        return {"deleted": True, "activity_id": activity_id}

    # ---------------------------------------------------------
    # Group Formation & Role Assignment
    # ---------------------------------------------------------
    def _fetch_activity_groups_detail(
        self, db: sqlite3.Connection, activity_id: str
    ) -> List[Dict[str, Any]]:
        groups = db.execute(
            "SELECT * FROM inquiry_groups WHERE activity_id=? AND (status IS NULL OR status != 'inactive') ORDER BY order_index, created_at",
            (activity_id,),
        ).fetchall()

        result = []
        for g in groups:
            group_dict = dict(g)
            g_type = group_dict.get("group_type", "standard")
            if g_type == "expert":
                where_clause = "m.expert_group_id=?"
            elif g_type == "home":
                where_clause = "(m.home_group_id=? OR (m.group_id=? AND m.home_group_id IS NULL))"
            else:
                where_clause = "(m.group_id=? OR m.home_group_id=?)"

            where_params = (g["id"],) if g_type == "expert" else (g["id"], g["id"])
            members = db.execute(
                f"""
                SELECT m.id AS member_id, m.student_id, m.role, u.display_name, cm.number,
                       m.home_group_id, m.expert_group_id, m.topic_id,
                       m.explanation_status, m.explanation_note, m.teacher_confirmed
                FROM inquiry_group_members m
                JOIN users u ON u.id=m.student_id
                JOIN inquiry_activities a ON a.id=m.activity_id
                LEFT JOIN class_members cm ON cm.class_id=a.class_id AND cm.student_id=m.student_id
                WHERE {where_clause}
                ORDER BY CAST(cm.number AS INTEGER), u.display_name
                """,
                where_params,
            ).fetchall()
            group_dict["members"] = [dict(m) for m in members]

            # Notes summary
            note = db.execute(
                "SELECT version, updated_at, conclusion, cards_json, checklist_json, mission_progress_json FROM inquiry_shared_notes WHERE group_id=?",
                (g["id"],),
            ).fetchone()
            if note:
                cards = json.loads(note["cards_json"])
                checklist = json.loads(note["checklist_json"])
                mp = json.loads(note["mission_progress_json"])
                group_dict["notes_summary"] = {
                    "version": note["version"],
                    "cards_count": len(cards),
                    "conclusion_preview": note["conclusion"][:120] if note["conclusion"] else "",
                    "checklist_done": sum(1 for c in checklist if c.get("checked")),
                    "checklist_total": len(checklist),
                    "mission_status": mp.get("status", "pending"),
                    "mission_score": mp.get("score"),
                    "self_reported_score": mp.get("self_reported_score"),
                    "consensus_answer": mp.get("consensus_answer", ""),
                    "mission_strategy": mp.get("strategy_note", ""),
                    "submission_type": mp.get("submission_type", ""),
                    "submitted_at": mp.get("submitted_at") or mp.get("reported_at", ""),
                    "updated_at": note["updated_at"],
                }
            else:
                group_dict["notes_summary"] = None

            # Reflection summary (full content included)
            ref = db.execute(
                "SELECT collaboration_praise, evidence_used, next_improvements, updated_at FROM inquiry_group_reflections WHERE group_id=?",
                (g["id"],),
            ).fetchone()
            if ref:
                completed = bool(ref["collaboration_praise"] or ref["evidence_used"] or ref["next_improvements"])
                group_dict["reflection"] = {
                    "completed": completed,
                    "collaboration_praise": ref["collaboration_praise"],
                    "evidence_used": ref["evidence_used"],
                    "next_improvements": ref["next_improvements"],
                    "updated_at": ref["updated_at"],
                }
            else:
                group_dict["reflection"] = {
                    "completed": False,
                    "collaboration_praise": "",
                    "evidence_used": "",
                    "next_improvements": "",
                    "updated_at": "",
                }
            group_dict["reflection_completed"] = group_dict["reflection"]["completed"]

            # Teacher note
            t_note = db.execute(
                "SELECT note, updated_at FROM inquiry_teacher_notes WHERE activity_id=? AND group_id=?",
                (activity_id, g["id"]),
            ).fetchone()
            group_dict["teacher_note"] = t_note["note"] if t_note else ""

            # Group submitted files (PDF/PPTX)
            group_files = db.execute(
                """
                SELECT id, activity_id, group_id, class_id, file_name, file_type, file_size, sha256,
                       uploader_id, uploader_name, status, created_at AS uploaded_at
                FROM inquiry_files
                WHERE activity_id=? AND group_id=? AND status='active'
                ORDER BY created_at ASC
                """,
                (activity_id, g["id"]),
            ).fetchall()
            group_dict["files"] = [dict(f) for f in group_files]

            result.append(group_dict)
        return result

    def auto_assign_groups(
        self,
        actor: str,
        activity_id: str,
        group_size: int = 4,
        method: str = "random",
    ) -> List[Dict[str, Any]]:
        if not (2 <= group_size <= 10):
            group_size = 4

        with self.connection() as db:
            act = self._verify_activity_owner(db, actor, activity_id)
            # Fetch active students in class
            students = db.execute(
                """
                SELECT u.id, u.display_name, m.number
                FROM class_members m
                JOIN users u ON u.id=m.student_id
                WHERE m.class_id=? AND m.status='active' AND u.status='active'
                ORDER BY CAST(m.number AS INTEGER), u.display_name
                """,
                (act["class_id"],),
            ).fetchall()

            student_list = [dict(s) for s in students]
            if not student_list:
                raise InquiryError("학급에 배정할 활성 학생이 없습니다.", 400)

            if method == "random":
                random.shuffle(student_list)

            # Divide into chunks
            chunks = self._split_into_group_chunks(student_list, group_size)

            # Snapshot existing state before modifying
            existing_detail = self._fetch_activity_groups_detail(db, activity_id)
            if existing_detail:
                snapshot_data = json.dumps(
                    {"action": "auto_assign", "timestamp": utc_now(), "groups": existing_detail},
                    ensure_ascii=False,
                )
                db.execute(
                    "INSERT INTO inquiry_group_history (id, activity_id, snapshot_type, data_json, created_at) VALUES (?, ?, ?, ?, ?)",
                    (ident(), activity_id, "auto_assign", snapshot_data, utc_now()),
                )

            # Preserve existing groups by order_index so notes & reflections are not lost
            existing_groups = db.execute(
                "SELECT id, order_index FROM inquiry_groups WHERE activity_id=? ORDER BY order_index",
                (activity_id,),
            ).fetchall()
            existing_map = {row["order_index"]: row["id"] for row in existing_groups}

            # Clear old memberships only
            db.execute("DELETE FROM inquiry_group_members WHERE activity_id=?", (activity_id,))

            now = utc_now()
            assigned_group_ids = set()
            for idx, chunk in enumerate(chunks):
                if not chunk:
                    continue
                group_name = f"{idx + 1}모둠"
                color = GROUP_COLORS[idx % len(GROUP_COLORS)]

                if idx in existing_map:
                    group_id = existing_map[idx]
                    db.execute(
                        "UPDATE inquiry_groups SET name=?, color=?, status='active' WHERE id=?",
                        (group_name, color, group_id),
                    )
                else:
                    group_id = ident()
                    db.execute(
                        """
                        INSERT INTO inquiry_groups (id, activity_id, name, color, order_index, status, created_at)
                        VALUES (?, ?, ?, ?, ?, 'active', ?)
                        """,
                        (group_id, activity_id, group_name, color, idx, now),
                    )
                    db.execute(
                        """
                        INSERT INTO inquiry_shared_notes (
                            id, group_id, activity_id, version, cards_json, conclusion,
                            checklist_json, mission_progress_json, updated_by, updated_at
                        ) VALUES (?, ?, ?, 1, '[]', '', '[]', '{}', ?, ?)
                        """,
                        (ident(), group_id, activity_id, actor, now),
                    )
                    db.execute(
                        """
                        INSERT INTO inquiry_group_reflections (
                            id, group_id, activity_id, collaboration_praise, evidence_used,
                            next_improvements, updated_by, updated_at
                        ) VALUES (?, ?, ?, '', '', '', ?, ?)
                        """,
                        (ident(), group_id, activity_id, actor, now),
                    )

                assigned_group_ids.add(group_id)

                # Assign members and standard roles
                for m_idx, st in enumerate(chunk):
                    role = STANDARD_ROLES[m_idx % len(STANDARD_ROLES)]
                    db.execute(
                        """
                        INSERT INTO inquiry_group_members (
                            id, group_id, activity_id, student_id, role, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (ident(), group_id, activity_id, st["id"], role, now, now),
                    )

            # Clean up surplus groups if count decreased (non-destructive preservation)
            for row in existing_groups:
                if row["id"] not in assigned_group_ids:
                    db.execute("UPDATE inquiry_groups SET status='inactive' WHERE id=?", (row["id"],))

            db.execute(
                "UPDATE inquiry_activities SET updated_at=? WHERE id=?",
                (now, activity_id),
            )

        return self._fetch_activity_groups_detail_public(activity_id)

    @staticmethod
    def _split_into_group_chunks(student_list, group_size):
        """학생 목록을 모둠 수에 맞춰 고르게 나눈다(순서대로 돌아가며 배분)."""
        num_students = len(student_list)
        num_groups = max(1, (num_students + group_size - 1) // group_size)
        # Rebalance so groups are relatively even
        chunks: List[List[Dict[str, Any]]] = [[] for _ in range(num_groups)]
        for i, st in enumerate(student_list):
            chunks[i % num_groups].append(st)
        return chunks

    def manual_assign_groups(
        self, actor: str, activity_id: str, groups_data: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        if not isinstance(groups_data, list) or not groups_data:
            raise InquiryError("모둠 구성 데이터가 필요합니다.", 400)

        with self.connection() as db:
            act = self._verify_activity_owner(db, actor, activity_id)
            # Verify all students belong to class
            all_student_ids = []
            for g in groups_data:
                for m in g.get("members", []):
                    s_id = m.get("student_id")
                    if s_id:
                        all_student_ids.append(s_id)

            if len(all_student_ids) != len(set(all_student_ids)):
                raise InquiryError("한 학생이 여러 모둠에 중복 배정될 수 없습니다.", 400)

            for s_id in all_student_ids:
                self._verify_student_in_class(db, s_id, act["class_id"])

            # Snapshot existing state before modifying
            existing_detail = self._fetch_activity_groups_detail(db, activity_id)
            if existing_detail:
                snapshot_data = json.dumps(
                    {"action": "manual_assign", "timestamp": utc_now(), "groups": existing_detail},
                    ensure_ascii=False,
                )
                db.execute(
                    "INSERT INTO inquiry_group_history (id, activity_id, snapshot_type, data_json, created_at) VALUES (?, ?, ?, ?, ?)",
                    (ident(), activity_id, "manual_assign", snapshot_data, utc_now()),
                )

            # Preserve existing groups by order_index so notes & reflections are retained
            existing_groups = db.execute(
                "SELECT id, order_index FROM inquiry_groups WHERE activity_id=? ORDER BY order_index",
                (activity_id,),
            ).fetchall()
            existing_map = {row["order_index"]: row["id"] for row in existing_groups}

            # Clear old memberships only
            db.execute("DELETE FROM inquiry_group_members WHERE activity_id=?", (activity_id,))

            now = utc_now()
            assigned_group_ids = set()
            for idx, g in enumerate(groups_data):
                group_name = str(g.get("name") or f"{idx + 1}모둠").strip()
                color = str(g.get("color") or GROUP_COLORS[idx % len(GROUP_COLORS)]).strip()

                if idx in existing_map:
                    group_id = existing_map[idx]
                    db.execute(
                        "UPDATE inquiry_groups SET name=?, color=?, status='active' WHERE id=?",
                        (group_name, color, group_id),
                    )
                else:
                    group_id = ident()
                    db.execute(
                        """
                        INSERT INTO inquiry_groups (id, activity_id, name, color, order_index, status, created_at)
                        VALUES (?, ?, ?, ?, ?, 'active', ?)
                        """,
                        (group_id, activity_id, group_name, color, idx, now),
                    )
                    db.execute(
                        """
                        INSERT INTO inquiry_shared_notes (
                            id, group_id, activity_id, version, cards_json, conclusion,
                            checklist_json, mission_progress_json, updated_by, updated_at
                        ) VALUES (?, ?, ?, 1, '[]', '', '[]', '{}', ?, ?)
                        """,
                        (ident(), group_id, activity_id, actor, now),
                    )
                    db.execute(
                        """
                        INSERT INTO inquiry_group_reflections (
                            id, group_id, activity_id, collaboration_praise, evidence_used,
                            next_improvements, updated_by, updated_at
                        ) VALUES (?, ?, ?, '', '', '', ?, ?)
                        """,
                        (ident(), group_id, activity_id, actor, now),
                    )

                assigned_group_ids.add(group_id)

                members = g.get("members", [])
                for m_idx, m in enumerate(members):
                    s_id = m.get("student_id")
                    role = str(m.get("role") or STANDARD_ROLES[m_idx % len(STANDARD_ROLES)]).strip()
                    db.execute(
                        """
                        INSERT INTO inquiry_group_members (
                            id, group_id, activity_id, student_id, role, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (ident(), group_id, activity_id, s_id, role, now, now),
                    )

            # Clean up surplus groups (non-destructive preservation)
            for row in existing_groups:
                if row["id"] not in assigned_group_ids:
                    db.execute("UPDATE inquiry_groups SET status='inactive' WHERE id=?", (row["id"],))

            db.execute(
                "UPDATE inquiry_activities SET updated_at=? WHERE id=?",
                (now, activity_id),
            )

        return self._fetch_activity_groups_detail_public(activity_id)

    def rotate_group_roles(
        self, actor: str, activity_id: str, group_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        with self.connection() as db:
            self._verify_activity_owner(db, actor, activity_id)
            if group_id:
                self._verify_group_in_activity(db, group_id, activity_id)
            query = "SELECT id FROM inquiry_groups WHERE activity_id=?"
            params = [activity_id]
            if group_id:
                query += " AND id=?"
                params.append(group_id)
            groups = db.execute(query, params).fetchall()

            now = utc_now()
            for g in groups:
                mems = db.execute(
                    """
                    SELECT m.id, m.role FROM inquiry_group_members m
                    JOIN inquiry_activities a ON a.id=m.activity_id
                    LEFT JOIN class_members cm ON cm.class_id=a.class_id AND cm.student_id=m.student_id
                    WHERE m.group_id=?
                    ORDER BY CAST(cm.number AS INTEGER), m.id
                    """,
                    (g["id"],),
                ).fetchall()
                if len(mems) <= 1:
                    continue
                # Shift roles by 1
                roles = [m["role"] for m in mems]
                rotated_roles = [roles[-1]] + roles[:-1]
                for m, new_role in zip(mems, rotated_roles):
                    db.execute(
                        "UPDATE inquiry_group_members SET role=?, updated_at=? WHERE id=?",
                        (new_role, now, m["id"]),
                    )

            db.execute(
                "UPDATE inquiry_activities SET updated_at=? WHERE id=?",
                (now, activity_id),
            )

        return self._fetch_activity_groups_detail_public(activity_id)

    def _fetch_activity_groups_detail_public(self, activity_id: str) -> List[Dict[str, Any]]:
        with self.connection() as db:
            return self._fetch_activity_groups_detail(db, activity_id)

    def get_group_history(self, actor: str, activity_id: str) -> List[Dict[str, Any]]:
        with self.read_connection() as db:
            self._verify_activity_owner(db, actor, activity_id)
            rows = db.execute(
                """
                SELECT id, activity_id, snapshot_type, data_json, created_at
                FROM inquiry_group_history
                WHERE activity_id=?
                ORDER BY created_at DESC
                """,
                (activity_id,),
            ).fetchall()
            results = []
            for r in rows:
                try:
                    data = json.loads(r["data_json"])
                except Exception:
                    data = {}
                results.append({
                    "id": r["id"],
                    "activity_id": r["activity_id"],
                    "snapshot_type": r["snapshot_type"],
                    "created_at": r["created_at"],
                    "snapshot": data,
                })
            return results

    def restore_group_snapshot(
        self, actor: str, activity_id: str, history_id: str
    ) -> List[Dict[str, Any]]:
        with self.connection() as db:
            self._verify_activity_owner(db, actor, activity_id)
            row = db.execute(
                "SELECT * FROM inquiry_group_history WHERE id=? AND activity_id=?",
                (history_id, activity_id),
            ).fetchone()
            if not row:
                raise InquiryError("편성 이력 스냅샷을 찾을 수 없습니다.", 404)
            try:
                snap_data = json.loads(row["data_json"])
            except Exception:
                raise InquiryError("스냅샷 데이터를 해석할 수 없습니다.", 400)

            groups = snap_data.get("groups", [])
            if not groups:
                raise InquiryError("스냅샷에 모둠 구성 정보가 없습니다.", 400)

            restored_groups_data = []
            for g in groups:
                members = []
                for m in g.get("members", []):
                    s_id = m.get("student_id") or m.get("id")
                    if s_id:
                        members.append({
                            "student_id": s_id,
                            "role": m.get("role", "진행자"),
                        })
                restored_groups_data.append({
                    "name": g.get("name"),
                    "color": g.get("color"),
                    "members": members,
                })

        return self.manual_assign_groups(actor, activity_id, restored_groups_data)

    # ---------------------------------------------------------
    # Join By Code / QR
    # ---------------------------------------------------------
    def join_activity_by_code(
        self, code: str, student_id: Optional[str] = None
    ) -> Dict[str, Any]:
        code = str(code or "").strip().upper()
        if not code:
            raise InquiryError("참여 코드를 입력해 주세요.", 400)

        with self.connection() as db:
            act = db.execute(
                "SELECT * FROM inquiry_activities WHERE entry_code=?", (code,)
            ).fetchone()
            if not act:
                raise InquiryError("참여 코드와 일치하는 활동이 없습니다.", 404)

            if act["status"] == "finished" or act["code_active"] == 0 or act["closed_at"]:
                raise InquiryError("종료되었거나 만료된 참여 코드입니다.", 403)

            if act["status"] == "paused":
                raise InquiryError("활동이 현재 일시 정지 상태입니다. 선생님의 안내를 기다려 주세요.", 403)

            result: Dict[str, Any] = {
                "activity_id": act["id"],
                "class_id": act["class_id"],
                "title": act["title"],
                "status": act["status"],
                "entry_code": act["entry_code"],
            }

            if student_id:
                self._verify_student_in_class(db, student_id, act["class_id"])
                mem = db.execute(
                    """
                    SELECT m.group_id, m.home_group_id, m.expert_group_id, m.topic_id, m.role, g.name AS group_name, g.color AS group_color
                    FROM inquiry_group_members m
                    JOIN inquiry_groups g ON g.id=m.group_id
                    WHERE m.activity_id=? AND m.student_id=?
                    """,
                    (act["id"], student_id),
                ).fetchone()
                if mem:
                    mem_dict = dict(mem)
                    if act["mode"] == "jigsaw":
                        j_cfg = json.loads(act["jigsaw_config"]) if act["jigsaw_config"] else {}
                        stg = j_cfg.get("stage", "home_prep")
                        mem_dict["active_group_id"] = mem_dict.get("expert_group_id") if stg == "expert_inquiry" else (mem_dict.get("home_group_id") or mem_dict.get("group_id"))
                    result["my_group"] = mem_dict
                else:
                    result["my_group"] = None
                result["requires_login"] = False
            else:
                result["requires_login"] = True
                result["my_group"] = None

            return result

    # ---------------------------------------------------------
    # Group Workspace (Shared Notes, Optimistic Lock, Reflection)
    # ---------------------------------------------------------
    def get_group_workspace(
        self, actor: str, activity_id: str, group_id: Optional[str] = None
    ) -> Dict[str, Any]:
        with self.connection() as db:
            user = db.execute(
                "SELECT * FROM users WHERE id=? AND status='active'", (actor,)
            ).fetchone()
            if not user:
                raise InquiryError("사용자 정보가 유효하지 않습니다.", 401)

            act = self._get_activity_row(db, activity_id)
            is_teacher = user["role"] == "teacher"

            if is_teacher:
                if act["teacher_id"] != actor:
                    raise InquiryError("해당 활동의 담당 교사만 열람할 수 있습니다.", 403)
                if not group_id:
                    # Default to first group
                    first_g = db.execute(
                        "SELECT id FROM inquiry_groups WHERE activity_id=? ORDER BY order_index LIMIT 1",
                        (activity_id,),
                    ).fetchone()
                    if not first_g:
                        raise InquiryError("구성된 모둠이 없습니다.", 404)
                    group_id = first_g["id"]
                else:
                    self._verify_group_in_activity(db, group_id, activity_id)
            else:
                self._verify_student_in_class(db, actor, act["class_id"])
                # Student: must determine or verify group
                my_membership = db.execute(
                    "SELECT group_id, home_group_id, expert_group_id, role, topic_id FROM inquiry_group_members WHERE activity_id=? AND student_id=?",
                    (activity_id, actor),
                ).fetchone()
                if not my_membership:
                    raise InquiryError("아직 모둠에 배정되지 않았습니다. 선생님께 문의해 주세요.", 403)

                if act["mode"] == "jigsaw":
                    jigsaw_cfg = json.loads(act["jigsaw_config"]) if act["jigsaw_config"] else {}
                    stage = jigsaw_cfg.get("stage", "home_prep")
                    allowed_group = my_membership["expert_group_id"] if stage == "expert_inquiry" else (my_membership["home_group_id"] or my_membership["group_id"])
                    if group_id and group_id != allowed_group:
                        stage_name = "전문가 탐구" if stage == "expert_inquiry" else "모집단"
                        raise InquiryError(f"현재 {stage_name} 단계에서는 지정된 모둠에만 접근할 수 있습니다.", 403)
                    group_id = allowed_group
                else:
                    if group_id and group_id != my_membership["group_id"]:
                        raise InquiryError("다른 모둠의 탐구실에는 접근할 수 없습니다.", 403)
                    group_id = my_membership["group_id"]

            # Load group details
            grp = self._verify_group_in_activity(db, group_id, activity_id)

            members = db.execute(
                """
                SELECT m.student_id, m.role, m.home_group_id, m.expert_group_id, m.topic_id, u.display_name, cm.number
                FROM inquiry_group_members m
                JOIN users u ON u.id=m.student_id
                LEFT JOIN class_members cm ON cm.class_id=? AND cm.student_id=m.student_id
                WHERE (m.group_id=? OR m.home_group_id=? OR m.expert_group_id=?) AND m.activity_id=?
                ORDER BY CAST(cm.number AS INTEGER), u.display_name
                """,
                (act["class_id"], group_id, group_id, group_id, activity_id),
            ).fetchall()

            # Shared notes
            note = db.execute(
                "SELECT * FROM inquiry_shared_notes WHERE group_id=?", (group_id,)
            ).fetchone()
            if not note:
                # auto-create if missing
                now = utc_now()
                note_id = ident()
                db.execute(
                    """
                    INSERT INTO inquiry_shared_notes (
                        id, group_id, activity_id, version, cards_json, conclusion,
                        checklist_json, mission_progress_json, updated_by, updated_at
                    ) VALUES (?, ?, ?, 1, '[]', '', '[]', '{}', ?, ?)
                    """,
                    (note_id, group_id, activity_id, actor, now),
                )
                note = db.execute(
                    "SELECT * FROM inquiry_shared_notes WHERE id=?", (note_id,)
                ).fetchone()

            # Group reflection
            reflection = db.execute(
                "SELECT * FROM inquiry_group_reflections WHERE group_id=?", (group_id,)
            ).fetchone()
            if not reflection:
                now = utc_now()
                ref_id = ident()
                db.execute(
                    """
                    INSERT INTO inquiry_group_reflections (
                        id, group_id, activity_id, collaboration_praise, evidence_used,
                        next_improvements, updated_by, updated_at
                    ) VALUES (?, ?, ?, '', '', '', ?, ?)
                    """,
                    (ref_id, group_id, activity_id, actor, now),
                )
                reflection = db.execute(
                    "SELECT * FROM inquiry_group_reflections WHERE id=?", (ref_id,)
                ).fetchone()

            # Student exit ticket: strictly private to this student!
            my_exit_ticket = None
            if not is_teacher:
                exit_row = db.execute(
                    "SELECT * FROM inquiry_exit_tickets WHERE activity_id=? AND student_id=?",
                    (activity_id, actor),
                ).fetchone()
                if exit_row:
                    my_exit_ticket = dict(exit_row)

            # Teacher note for this group
            t_note = db.execute(
                "SELECT note FROM inquiry_teacher_notes WHERE activity_id=? AND group_id=?",
                (activity_id, group_id),
            ).fetchone()

            mission_config = json.loads(act["mission_config"])
            mission_status = self._resolve_mission_status(db, mission_config)

            jigsaw_data = None
            if act["mode"] == "jigsaw":
                j_cfg = json.loads(act["jigsaw_config"]) if act["jigsaw_config"] else {}
                jigsaw_data = {
                    "mode": "jigsaw",
                    "stage": j_cfg.get("stage", "home_prep"),
                    "topics": j_cfg.get("topics", []),
                }

            return self._build_group_workspace_response(
                actor, activity_id, group_id, act, grp, members, note, reflection,
                my_exit_ticket, t_note, mission_config, mission_status, jigsaw_data, is_teacher,
            )

    def _build_group_workspace_response(
        self, actor, activity_id, group_id, act, grp, members, note, reflection,
        my_exit_ticket, t_note, mission_config, mission_status, jigsaw_data, is_teacher,
    ):
        """get_group_workspace의 응답 dict를 조립한다."""
        return {
            "activity": {
                "id": act["id"],
                "class_id": act["class_id"],
                "title": act["title"],
                "learning_goal": act["learning_goal"],
                "guide": act["guide"],
                "expected_duration": act["expected_duration"],
                "stages": json.loads(act["stages"]),
                "current_stage_index": act["current_stage_index"],
                "status": act["status"],
                "mission_config": mission_config,
                "mission_status": mission_status,
            },
            "group": {
                "id": grp["id"],
                "name": grp["name"],
                "color": grp["color"],
                "members": [dict(m) for m in members],
            },
            "shared_notes": {
                "version": note["version"],
                "cards": json.loads(note["cards_json"]),
                "conclusion": note["conclusion"],
                "checklist": json.loads(note["checklist_json"]),
                "mission_progress": json.loads(note["mission_progress_json"]),
                "updated_by": note["updated_by"],
                "updated_at": note["updated_at"],
            },
            "reflection": {
                "collaboration_praise": reflection["collaboration_praise"],
                "evidence_used": reflection["evidence_used"],
                "next_improvements": reflection["next_improvements"],
                "updated_at": reflection["updated_at"],
            },
            "my_exit_ticket": my_exit_ticket,
            "teacher_note": t_note["note"] if (t_note and is_teacher) else "",
            "files": self.list_group_files(actor, activity_id, group_id),
            "is_teacher": is_teacher,
            "jigsaw": jigsaw_data,
        }

    def sync_shared_notes(
        self,
        actor: str,
        activity_id: str,
        group_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        with self.connection() as db:
            act = self._get_activity_row(db, activity_id)
            self._verify_group_in_activity(db, group_id, activity_id)
            if act["status"] == "finished":
                raise InquiryError("종료된 활동은 수정할 수 없습니다.", 403)
            if act["status"] == "paused":
                raise InquiryError("활동이 일시 정지되었습니다. 잠시 후 다시 시도해 주세요.", 403)

            user = db.execute("SELECT * FROM users WHERE id=?", (actor,)).fetchone()
            if not user:
                raise InquiryError("인증 정보가 없습니다.", 401)

            if user["role"] == "student":
                mem = db.execute(
                    "SELECT group_id, home_group_id, expert_group_id FROM inquiry_group_members WHERE activity_id=? AND student_id=?",
                    (activity_id, actor),
                ).fetchone()
                if not mem:
                    raise InquiryError("소속 모둠의 공유 기록만 수정할 수 있습니다.", 403)
                if act["mode"] == "jigsaw":
                    jigsaw_cfg = json.loads(act["jigsaw_config"]) if act["jigsaw_config"] else {}
                    stage = jigsaw_cfg.get("stage", "home_prep")
                    allowed_group = mem["expert_group_id"] if stage == "expert_inquiry" else (mem["home_group_id"] or mem["group_id"])
                    if group_id != allowed_group:
                        stage_name = "전문가 탐구" if stage == "expert_inquiry" else "모집단"
                        raise InquiryError(f"현재 {stage_name} 단계에서 허용된 모둠의 공유 기록만 수정할 수 있습니다.", 403)
                else:
                    if mem["group_id"] != group_id:
                        raise InquiryError("소속 모둠의 공유 기록만 수정할 수 있습니다.", 403)
            elif user["role"] == "teacher":
                if act["teacher_id"] != actor:
                    raise InquiryError("담당 교사만 수정할 수 있습니다.", 403)
            else:
                raise InquiryError("수정 권한이 없습니다.", 403)

            note = db.execute(
                "SELECT * FROM inquiry_shared_notes WHERE group_id=?", (group_id,)
            ).fetchone()
            if not note:
                raise InquiryError("모둠 기록을 찾을 수 없습니다.", 404)

            current_version = note["version"]
            expected_version = payload.get("expected_version")

            # Optimistic lock check
            if expected_version is not None and expected_version != current_version:
                return {
                    "conflict": True,
                    "current_version": current_version,
                    "shared_notes": {
                        "version": current_version,
                        "cards": json.loads(note["cards_json"]),
                        "conclusion": note["conclusion"],
                        "checklist": json.loads(note["checklist_json"]),
                        "mission_progress": json.loads(note["mission_progress_json"]),
                        "updated_by": note["updated_by"],
                        "updated_at": note["updated_at"],
                    },
                    "message": "다른 모둠원이 내용을 먼저 저장했습니다. 최신 내용을 확인하세요.",
                }

            new_version = current_version + 1
            now = utc_now()

            # Update contents
            cards = payload.get("cards")
            cards_json = json.dumps(cards, ensure_ascii=False) if isinstance(cards, list) else note["cards_json"]

            conclusion = payload.get("conclusion")
            conclusion_text = clean_text(conclusion, "결론 내용", 10000, False) if conclusion is not None else note["conclusion"]

            checklist = payload.get("checklist")
            checklist_json = json.dumps(checklist, ensure_ascii=False) if isinstance(checklist, list) else note["checklist_json"]

            prev_mp = json.loads(note["mission_progress_json"]) if note["mission_progress_json"] else {}
            incoming_mp = payload.get("mission_progress")
            if isinstance(incoming_mp, dict):
                clean_mp = dict(prev_mp)
                if user["role"] == "student":
                    if "status" in incoming_mp:
                        raw_st = str(incoming_mp.get("status") or "").strip()
                        clean_mp["status"] = raw_st if raw_st in ("in_progress", "submitted") else prev_mp.get("status", "in_progress")
                    if "submission_type" in incoming_mp:
                        clean_mp["submission_type"] = str(incoming_mp.get("submission_type") or "").strip()[:32]
                    if "consensus_answer" in incoming_mp:
                        clean_mp["consensus_answer"] = clean_text(incoming_mp.get("consensus_answer"), "모둠 합의 답안", 2000, False)
                    if "strategy_note" in incoming_mp:
                        clean_mp["strategy_note"] = clean_text(incoming_mp.get("strategy_note"), "전략 및 탐구 노트", 1000, False)
                    if "self_reported_score" in incoming_mp:
                        srs = incoming_mp.get("self_reported_score")
                        if srs is not None and str(srs).strip() != "":
                            try:
                                int_srs = int(srs)
                                if int_srs < 0 or int_srs > 100:
                                    raise InquiryError("점수는 0에서 100 사이여야 합니다.", 400)
                                clean_mp["self_reported_score"] = int_srs
                            except (ValueError, TypeError):
                                raise InquiryError("점수는 0에서 100 사이의 숫자여야 합니다.", 400)
                        else:
                            clean_mp["self_reported_score"] = None
                    clean_mp["submitted_at"] = incoming_mp.get("submitted_at") or now
                    clean_mp["submitted_by"] = actor
                    # Official score & teacher feedback remain strictly untouched by students
                    if "score" in prev_mp:
                        clean_mp["score"] = prev_mp["score"]
                    else:
                        clean_mp.pop("score", None)
                elif user["role"] == "teacher":
                    if "score" in incoming_mp:
                        sc = incoming_mp.get("score")
                        if sc is not None and str(sc).strip() != "":
                            try:
                                int_sc = int(sc)
                            except (ValueError, TypeError):
                                raise InquiryError("평가 점수는 0에서 100 사이의 숫자여야 합니다.", 400)
                            if int_sc < 0 or int_sc > 100:
                                raise InquiryError("평가 점수는 0에서 100 사이여야 합니다.", 400)
                            clean_mp["score"] = int_sc
                        else:
                            clean_mp["score"] = None
                    if "teacher_feedback" in incoming_mp:
                        clean_mp["teacher_feedback"] = clean_text(incoming_mp.get("teacher_feedback"), "교사 피드백", 1000, False)
                    if "status" in incoming_mp:
                        clean_mp["status"] = str(incoming_mp.get("status") or "done").strip()[:32]
                    if "strategy_note" in incoming_mp:
                        clean_mp["strategy_note"] = clean_text(incoming_mp.get("strategy_note"), "전략 및 탐구 노트", 1000, False)
                    clean_mp["reviewed_at"] = now
                    clean_mp["reviewed_by"] = actor
                mission_progress = clean_mp
            else:
                mission_progress = prev_mp
            mission_json = json.dumps(mission_progress, ensure_ascii=False)

            db.execute(
                """
                UPDATE inquiry_shared_notes
                SET version=?, cards_json=?, conclusion=?, checklist_json=?,
                    mission_progress_json=?, updated_by=?, updated_at=?
                WHERE group_id=?
                """,
                (new_version, cards_json, conclusion_text, checklist_json, mission_json, actor, now, group_id),
            )

            if act["mode"] == "jigsaw":
                self.record_process_event(
                    activity_id=activity_id,
                    class_id=act["class_id"],
                    group_id=group_id,
                    student_id=actor if user["role"] == "student" else None,
                    event_type="artifact_version",
                    details={"version": new_version, "cards_count": len(json.loads(cards_json)), "action": "sync_notes"},
                    db=db,
                )

            return {
                "conflict": False,
                "version": new_version,
                "shared_notes": {
                    "version": new_version,
                    "cards": json.loads(cards_json),
                    "conclusion": conclusion_text,
                    "checklist": json.loads(checklist_json),
                    "mission_progress": json.loads(mission_json),
                    "updated_by": actor,
                    "updated_at": now,
                },
            }

    def add_idea_card(
        self,
        actor: str,
        activity_id: str,
        group_id: str,
        card_payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        text = clean_text(card_payload.get("text"), "아이디어 카드 내용", 1000)
        category = str(card_payload.get("category") or "생각").strip()[:30]

        with self.connection() as db:
            act = self._get_activity_row(db, activity_id)
            self._verify_group_in_activity(db, group_id, activity_id)
            if act["status"] in ("finished", "paused"):
                raise InquiryError("현재 상태에서는 아이디어를 추가할 수 없습니다.", 403)

            user = db.execute("SELECT * FROM users WHERE id=?", (actor,)).fetchone()
            if not user:
                raise InquiryError("사용자 정보가 필요합니다.", 401)

            role = "학생"
            if user["role"] == "student":
                mem = db.execute(
                    "SELECT role, group_id, home_group_id, expert_group_id FROM inquiry_group_members WHERE activity_id=? AND student_id=?",
                    (activity_id, actor),
                ).fetchone()
                if not mem:
                    raise InquiryError("해당 모둠의 학생만 카드를 추가할 수 있습니다.", 403)
                if act["mode"] == "jigsaw":
                    jigsaw_cfg = json.loads(act["jigsaw_config"]) if act["jigsaw_config"] else {}
                    stage = jigsaw_cfg.get("stage", "home_prep")
                    allowed_group = mem["expert_group_id"] if stage == "expert_inquiry" else (mem["home_group_id"] or mem["group_id"])
                    if group_id != allowed_group:
                        stage_name = "전문가 탐구" if stage == "expert_inquiry" else "모집단"
                        raise InquiryError(f"현재 {stage_name} 단계에서 허용된 모둠에만 카드를 추가할 수 있습니다.", 403)
                else:
                    if mem["group_id"] != group_id:
                        raise InquiryError("해당 모둠의 학생만 카드를 추가할 수 있습니다.", 403)
                role = mem["role"]
            elif user["role"] == "teacher":
                if act["teacher_id"] != actor:
                    raise InquiryError("해당 활동의 담당 교사만 카드를 추가할 수 있습니다.", 403)
                role = "선생님"
            else:
                raise InquiryError("카드를 추가할 권한이 없습니다.", 403)

            note = db.execute(
                "SELECT * FROM inquiry_shared_notes WHERE group_id=?", (group_id,)
            ).fetchone()
            if not note:
                raise InquiryError("공유 기록을 찾을 수 없습니다.", 404)

            cards = json.loads(note["cards_json"])
            now = utc_now()
            new_card = {
                "id": ident(),
                "student_id": actor,
                "author_name": user["display_name"],
                "role": role,
                "text": text,
                "category": category,
                "created_at": now,
            }
            cards.append(new_card)

            new_version = note["version"] + 1
            cards_json = json.dumps(cards, ensure_ascii=False)
            db.execute(
                """
                UPDATE inquiry_shared_notes
                SET version=?, cards_json=?, updated_by=?, updated_at=?
                WHERE group_id=?
                """,
                (new_version, cards_json, actor, now, group_id),
            )

            if act["mode"] == "jigsaw":
                self.record_process_event(
                    activity_id=activity_id,
                    class_id=act["class_id"],
                    group_id=group_id,
                    student_id=actor if user["role"] == "student" else None,
                    event_type="artifact_version",
                    details={"action": "add_card", "card_id": new_card["id"], "category": category},
                    db=db,
                )

            return {
                "card": new_card,
                "version": new_version,
                "cards_count": len(cards),
            }

    def update_group_reflection(
        self,
        actor: str,
        activity_id: str,
        group_id: str,
        payload: Dict[str, Any],
    ) -> Dict[str, Any]:
        with self.connection() as db:
            act = self._get_activity_row(db, activity_id)
            self._verify_group_in_activity(db, group_id, activity_id)
            if act["status"] == "finished":
                raise InquiryError("종료된 활동은 성찰을 수정할 수 없습니다.", 403)

            user = db.execute("SELECT * FROM users WHERE id=?", (actor,)).fetchone()
            if not user:
                raise InquiryError("사용자 정보가 필요합니다.", 401)

            if user["role"] == "student":
                mem = db.execute(
                    "SELECT 1 FROM inquiry_group_members WHERE group_id=? AND student_id=? AND activity_id=?",
                    (group_id, actor, activity_id),
                ).fetchone()
                if not mem:
                    raise InquiryError("해당 모둠원만 성찰을 작성할 수 있습니다.", 403)
            elif user["role"] == "teacher":
                if act["teacher_id"] != actor:
                    raise InquiryError("해당 활동의 담당 교사만 성찰을 수정할 수 있습니다.", 403)
            else:
                raise InquiryError("성찰을 수정할 권한이 없습니다.", 403)

            praise = clean_text(payload.get("collaboration_praise"), "협력 칭찬", 2000, False)
            evidence = clean_text(payload.get("evidence_used"), "탐구 근거", 2000, False)
            improvements = clean_text(payload.get("next_improvements"), "개선점", 2000, False)
            now = utc_now()

            db.execute(
                """
                INSERT INTO inquiry_group_reflections (
                    id, group_id, activity_id, collaboration_praise, evidence_used,
                    next_improvements, updated_by, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(group_id) DO UPDATE SET
                    collaboration_praise=excluded.collaboration_praise,
                    evidence_used=excluded.evidence_used,
                    next_improvements=excluded.next_improvements,
                    updated_by=excluded.updated_by,
                    updated_at=excluded.updated_at
                """,
                (ident(), group_id, activity_id, praise, evidence, improvements, actor, now),
            )

            return {
                "saved": True,
                "collaboration_praise": praise,
                "evidence_used": evidence,
                "next_improvements": improvements,
                "updated_at": now,
            }

    # ---------------------------------------------------------
    # Exit Tickets (Strict Individual Privacy)
    # ---------------------------------------------------------
    def submit_exit_ticket(
        self, actor: str, activity_id: str, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        with self.connection() as db:
            user = db.execute("SELECT * FROM users WHERE id=?", (actor,)).fetchone()
            if not user or user["role"] != "student":
                raise InquiryError("출구 티켓은 학생만 제출할 수 있습니다.", 403)

            act = self._get_activity_row(db, activity_id)
            self._verify_student_in_class(db, actor, act["class_id"])

            mem = db.execute(
                "SELECT group_id FROM inquiry_group_members WHERE activity_id=? AND student_id=?",
                (activity_id, actor),
            ).fetchone()
            group_id = mem["group_id"] if mem else None
            if not group_id:
                # If unassigned, find first group or error
                raise InquiryError("모둠에 배정된 후 출구 티켓을 제출할 수 있습니다.", 400)

            contribution = clean_text(payload.get("my_contribution"), "내가 기여한 점", 2000)
            learned = clean_text(payload.get("learned_new"), "새롭게 알게 된 점", 2000)
            questions = clean_text(payload.get("remaining_questions"), "더 알고 싶은 점", 2000, False)
            now = utc_now()

            ticket_id = ident()
            db.execute(
                """
                INSERT INTO inquiry_exit_tickets (
                    id, activity_id, group_id, student_id, my_contribution,
                    learned_new, remaining_questions, submitted_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(activity_id, student_id) DO UPDATE SET
                    group_id=excluded.group_id,
                    my_contribution=excluded.my_contribution,
                    learned_new=excluded.learned_new,
                    remaining_questions=excluded.remaining_questions,
                    submitted_at=excluded.submitted_at
                """,
                (ticket_id, activity_id, group_id, actor, contribution, learned, questions, now),
            )

            return {
                "submitted": True,
                "activity_id": activity_id,
                "student_id": actor,
                "submitted_at": now,
            }

    # ---------------------------------------------------------
    # Teacher Observation Notes & Activity Summary
    # ---------------------------------------------------------
    def save_teacher_note(
        self, actor: str, activity_id: str, group_id: str, note: str
    ) -> Dict[str, Any]:
        with self.connection() as db:
            self._verify_activity_owner(db, actor, activity_id)
            self._verify_group_in_activity(db, group_id, activity_id)
            note_text = clean_text(note, "교사 관찰 기록", 5000, False)
            now = utc_now()

            db.execute(
                """
                INSERT INTO inquiry_teacher_notes (
                    id, activity_id, group_id, teacher_id, note, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(activity_id, group_id) DO UPDATE SET
                    note=excluded.note,
                    updated_at=excluded.updated_at
                """,
                (ident(), activity_id, group_id, actor, note_text, now, now),
            )

            return {"saved": True, "note": note_text, "updated_at": now}

    def get_activity_summary(
        self, actor: str, activity_id: str
    ) -> Dict[str, Any]:
        with self.connection() as db:
            act = self._verify_activity_owner(db, actor, activity_id)
            groups = self._fetch_activity_groups_detail(db, activity_id)

            # Collect exit tickets across all groups for teacher
            exit_tickets = db.execute(
                """
                SELECT t.*, u.display_name AS student_name, cm.number AS student_number, g.name AS group_name
                FROM inquiry_exit_tickets t
                JOIN users u ON u.id=t.student_id
                JOIN inquiry_groups g ON g.id=t.group_id
                LEFT JOIN class_members cm ON cm.class_id=? AND cm.student_id=t.student_id
                WHERE t.activity_id=?
                ORDER BY g.order_index, CAST(cm.number AS INTEGER), u.display_name
                """,
                (act["class_id"], activity_id),
            ).fetchall()

            total_students = db.execute(
                "SELECT COUNT(*) FROM inquiry_group_members WHERE activity_id=?",
                (activity_id,),
            ).fetchone()[0]

            mission_config = json.loads(act["mission_config"])
            mission_status = self._resolve_mission_status(db, mission_config)

            return {
                "activity": {
                    "id": act["id"],
                    "class_id": act["class_id"],
                    "title": act["title"],
                    "learning_goal": act["learning_goal"],
                    "status": act["status"],
                    "entry_code": act["entry_code"],
                    "code_active": bool(act["code_active"]),
                    "stages": json.loads(act["stages"]),
                    "current_stage_index": act["current_stage_index"],
                    "expected_duration": act["expected_duration"],
                    "created_at": act["created_at"],
                    "mission_config": mission_config,
                    "mission_status": mission_status,
                },
                "stats": {
                    "group_count": len(groups),
                    "total_members": total_students,
                    "exit_tickets_count": len(exit_tickets),
                },
                "groups": groups,
                "exit_tickets": [dict(t) for t in exit_tickets],
            }

    # ---------------------------------------------------------
    # Mission Status with Graceful Degradation
    # ---------------------------------------------------------
    def _resolve_mission_status(
        self, db: sqlite3.Connection, mission_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Verify linked quiz problem or game module without ever crashing."""
        if not mission_config:
            return {"enabled": False}

        mission_type = mission_config.get("type") or "custom"
        result: Dict[str, Any] = {
            "enabled": True,
            "type": mission_type,
            "description": mission_config.get("description", ""),
            "target": mission_config.get("target", ""),
            "available": True,
        }

        if mission_type == "quiz":
            problem_id = mission_config.get("problem_id")
            if not problem_id:
                result["available"] = False
                result["message"] = "연결된 퀴즈 문항 ID가 없습니다."
                return result

            problem = db.execute(
                "SELECT id, title, body, evaluation_mode FROM problems WHERE id=?",
                (problem_id,),
            ).fetchone()
            if problem:
                result["available"] = True
                result["problem_id"] = problem["id"]
                result["title"] = problem["title"]
                result["prompt"] = problem["body"]
                result["evaluation_mode"] = problem["evaluation_mode"]
            else:
                result["available"] = False
                result["message"] = "선택한 퀴즈 문항을 찾을 수 없습니다. (삭제되었거나 접근 불가)"
                result["fallback_title"] = mission_config.get("title", "연결된 퀴즈")

        elif mission_type == "game":
            game_id = mission_config.get("game_id")
            if not game_id:
                result["available"] = False
                result["message"] = "연결된 게임 모듈 ID가 없습니다."
                return result

            # Known standard games in repo
            known_games = {
                "fraction_blitz": "⚡ 분수 연산 스피드 챌린지 (수학)",
                "word_match": "🧩 교과 핵심 어휘 매칭 (다교과)",
                "alley8": "🏮 8번 골목 (우리 동네 안심 귀갓길 3D 루프)",
                "donut": "🍩 스마트 도넛 카운티 (2.5D 물리 흡수 퀴즈 배틀)",
                "pico": "🐾 에듀 파크 (2D 교과 연계 협동 퍼즐 액션)",
            }
            if game_id in known_games:
                result["available"] = True
                result["game_id"] = game_id
                result["title"] = known_games[game_id]
            else:
                result["available"] = False
                result["message"] = f"지정된 학습 게임('{game_id}')을 현재 서버에서 찾을 수 없습니다."
                result["fallback_title"] = mission_config.get("title", f"게임 ({game_id})")

        return result

    def verify_game_launch(
        self, actor: str, activity_id: str, game_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Validate activity-class-game-group binding and student membership before game launch."""
        with self.connection() as db:
            act = self._get_activity_row(db, activity_id)
            if act["status"] == "finished":
                raise InquiryError("종료된 활동입니다.", 403)
            if act["status"] == "paused":
                raise InquiryError("활동이 현재 일시 정지 상태입니다. 선생님의 안내를 기다려 주세요.", 403)

            user = db.execute(
                "SELECT * FROM users WHERE id=? AND status='active'", (actor,)
            ).fetchone()
            if not user:
                raise InquiryError("사용자 정보가 유효하지 않습니다.", 401)

            group_id = None
            group_name = None
            if user["role"] == "student":
                self._verify_student_in_class(db, actor, act["class_id"])
                mem = db.execute(
                    """
                    SELECT m.group_id, g.name AS group_name
                    FROM inquiry_group_members m
                    JOIN inquiry_groups g ON g.id = m.group_id
                    WHERE m.activity_id = ? AND m.student_id = ?
                    """,
                    (activity_id, actor),
                ).fetchone()
                if not mem:
                    raise InquiryError("아직 모둠에 배정되지 않았습니다. 선생님께 문의해 주세요.", 403)
                group_id = mem["group_id"]
                group_name = mem["group_name"]
            elif user["role"] == "teacher":
                if act["teacher_id"] != actor:
                    raise InquiryError("해당 활동의 담당 교사만 열람할 수 있습니다.", 403)
                group_name = "교사 확인"
            else:
                raise InquiryError("접근 권한이 없습니다.", 403)

            mission_config = json.loads(act["mission_config"]) if act["mission_config"] else {}
            if mission_config.get("type") != "game":
                raise InquiryError("이 활동의 협력 미션은 학습 게임이 아닙니다.", 400)

            expected_game_id = mission_config.get("game_id")
            if not expected_game_id:
                raise InquiryError("활동에 연계된 게임 정보가 없습니다.", 400)

            if game_id and game_id != expected_game_id:
                raise InquiryError("요청한 게임이 활동의 연계 게임과 일치하지 않습니다.", 400)

            mission_status = self._resolve_mission_status(db, mission_config)
            game_title = mission_status.get("title") or mission_config.get("title") or expected_game_id

            is_running = False
            try:
                from .game_runtime import runtime as local_runtime
                if local_runtime and hasattr(local_runtime, "status"):
                    st = local_runtime.status(expected_game_id)
                    is_running = bool(st and st.get("running"))
            except Exception:
                pass

            return {
                "verified": True,
                "activity_id": act["id"],
                "class_id": act["class_id"],
                "group_id": group_id,
                "group_name": group_name,
                "game_id": expected_game_id,
                "game_title": game_title,
                "room_mode": "shared_class",
                "is_running": is_running,
                "room_notice": "학급 공용 게임 방에 모둠 협력으로 참여합니다.",
                "launch_url": f"/학생용_프로그램/game-entry.html?activity_id={act['id']}&game_id={expected_game_id}",
            }

    # ---------------------------------------------------------
    # Group File Submission & In-App Presentation (PDF & PPTX)
    # ---------------------------------------------------------
    MAX_FILE_BYTES = 20 * 1024 * 1024          # 20 MiB
    MAX_UNCOMPRESSED_BYTES = 60 * 1024 * 1024    # 60 MiB
    MAX_GROUP_FILES = 5

    def _sanitize_pdf(self, file_bytes: bytes) -> None:
        if not file_bytes.startswith(b"%PDF-"):
            raise InquiryError("파일 내용이 올바른 PDF 형식이 아닙니다.", 400)
        if len(file_bytes) < 32:
            raise InquiryError("손상되었거나 너무 짧은 PDF 파일입니다.", 400)

    def _sanitize_pptx(self, file_bytes: bytes) -> None:
        try:
            zf = zipfile.ZipFile(io.BytesIO(file_bytes))
        except Exception as e:
            raise InquiryError("손상되었거나 올바르지 않은 PPTX 파일입니다.", 400) from e

        with zf:
            infolist = zf.infolist()
            if not infolist:
                raise InquiryError("비어 있는 프레젠테이션 파일입니다.", 400)

            total_uncompressed = 0
            total_compressed = 0
            disallowed_extensions = (
                ".bin", ".exe", ".dll", ".bat", ".cmd", ".msi", ".vbs", ".js", ".ps1", ".scr", ".com", ".pif"
            )

            for info in infolist:
                filename = info.filename
                if ".." in filename or filename.startswith("/") or filename.startswith("\\") or filename.startswith("~"):
                    raise InquiryError("보안상 안전하지 않은 파일 경로가 포함되어 있습니다.", 400)

                lower_name = filename.lower()
                if "vbaproject.bin" in lower_name or any(lower_name.endswith(ext) for ext in disallowed_extensions):
                    raise InquiryError("매크로 또는 실행 파일이 포함된 프레젠테이션은 업로드할 수 없습니다.", 400)

                total_uncompressed += info.file_size
                total_compressed += info.compress_size

                if info.file_size > 30 * 1024 * 1024:
                    raise InquiryError("단일 슬라이드 또는 내부 파일 크기가 너무 큽니다.", 413)

                if lower_name.endswith(".xml") or lower_name.endswith(".rels"):
                    entry_bytes = zf.read(info)
                    entry_upper = entry_bytes.upper()
                    if b"<!DOCTYPE" in entry_upper or b"<!ENTITY" in entry_upper:
                        raise InquiryError("보안상 안전하지 않은 XML 선언(DTD/ENTITY)이 포함되어 있습니다.", 400)

            if total_uncompressed > self.MAX_UNCOMPRESSED_BYTES:
                raise InquiryError("압축 해제 크기가 안전 기준(60MB)을 초과했습니다.", 413)

            ratio = total_uncompressed / max(1, total_compressed)
            if ratio > 100.0 and total_uncompressed > 1024 * 1024:
                raise InquiryError("압축률이 비정상적으로 높아 업로드할 수 없습니다.", 400)

    def _validate_file_upload(self, filename: str, file_bytes: bytes) -> Tuple[str, str]:
        if not file_bytes or len(file_bytes) == 0:
            raise InquiryError("파일 내용이 비어 있습니다.", 400)

        if len(file_bytes) > self.MAX_FILE_BYTES:
            raise InquiryError("파일 크기가 허용 범위(20MB)를 초과했습니다.", 413)

        clean_name = os.path.basename(filename.strip().replace("\\", "/"))
        if not clean_name or len(clean_name) > 150:
            raise InquiryError("파일 이름을 확인해 주세요.", 400)

        if any(c in clean_name for c in "\r\n\x00"):
            raise InquiryError("파일 이름에 유효하지 않은 문자가 포함되어 있습니다.", 400)

        if "." not in clean_name:
            raise InquiryError("파일 확장자가 누락되었습니다.", 400)

        ext = clean_name.rsplit(".", 1)[-1].lower()

        if ext == "ppt":
            raise InquiryError(
                "옛날 PPT 형식(.ppt)은 지원되지 않습니다. PowerPoint에서 '다른 이름으로 저장'을 눌러 .pptx 또는 .pdf로 변환한 후 올려주세요.",
                400,
            )

        if ext not in ("pdf", "pptx"):
            raise InquiryError(
                "PDF(.pdf) 또는 PowerPoint(.pptx) 파일만 제출할 수 있습니다.",
                400,
            )

        if ext == "pdf":
            self._sanitize_pdf(file_bytes)
            file_type = "pdf"
        elif ext == "pptx":
            if not file_bytes.startswith(b"PK\x03\x04"):
                raise InquiryError("파일 내용이 올바른 PPTX 형식이 아닙니다.", 400)
            self._sanitize_pptx(file_bytes)
            file_type = "pptx"

        return clean_name, file_type

    def _extract_pptx_slides(self, file_bytes: bytes) -> List[Dict[str, Any]]:
        slides_data = []
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            slide_filenames = [
                f for f in zf.namelist()
                if re.match(r"^ppt/slides/slide\d+\.xml$", f)
            ]
            def _slide_sort_key(name):
                match = re.search(r"slide(\d+)\.xml$", name)
                return int(match.group(1)) if match else 999999

            slide_filenames.sort(key=_slide_sort_key)

            slide_filenames = self._order_pptx_slide_filenames(zf, slide_filenames)

            for idx, slide_name in enumerate(slide_filenames, start=1):
                slide_xml_bytes = zf.read(slide_name)
                slide_root = ET.fromstring(slide_xml_bytes)

                slide_title, paragraphs, formatted_paragraphs = self._parse_pptx_slide_text(slide_root, idx)

                image_rels, notes = self._read_pptx_slide_notes_and_image_rels(zf, slide_name, idx)

                slide_images = self._read_pptx_slide_images(zf, slide_root, image_rels)

                slides_data.append({
                    "index": idx,
                    "title": slide_title,
                    "paragraphs": paragraphs,
                    "formatted_paragraphs": formatted_paragraphs,
                    "images": slide_images,
                    "notes": notes,
                })

        return slides_data

    @staticmethod
    def _order_pptx_slide_filenames(zf, slide_filenames):
        """presentation.xml 순서대로 슬라이드 파일 목록을 정렬한다. 실패하면 입력 순서를 유지한다."""
        try:
            if "ppt/presentation.xml" in zf.namelist() and "ppt/_rels/presentation.xml.rels" in zf.namelist():
                rels_root = ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
                rid_to_target = {}
                for rel in rels_root:
                    rid = rel.attrib.get("Id")
                    target = rel.attrib.get("Target", "")
                    if target.startswith("slides/"):
                        rid_to_target[rid] = f"ppt/{target}"
                    elif target.startswith("/ppt/slides/"):
                        rid_to_target[rid] = target.lstrip("/")

                pres_root = ET.fromstring(zf.read("ppt/presentation.xml"))
                ordered_slides = []
                for elem in pres_root.iter():
                    if elem.tag.endswith("sldId"):
                        rid = elem.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id") or elem.attrib.get("id")
                        if rid in rid_to_target and rid_to_target[rid] in zf.namelist():
                            ordered_slides.append(rid_to_target[rid])
                if ordered_slides:
                    slide_filenames = ordered_slides
        except Exception:
            pass
        return slide_filenames

    @staticmethod
    def _parse_pptx_slide_text(slide_root, idx):
        """슬라이드 XML에서 (제목, 문단, 서식 문단)을 뽑는다."""
        slide_title = ""
        paragraphs = []
        formatted_paragraphs = []

        for sp in slide_root.iter():
            if sp.tag.endswith("}sp"):
                is_title = False
                for ph in sp.iter():
                    if ph.tag.endswith("}ph"):
                        ph_type = ph.attrib.get("type", "")
                        if ph_type in ("title", "ctrTitle"):
                            is_title = True
                            break

                shape_paras = []
                shape_rich = []
                for p in sp.iter():
                    if p.tag.endswith("}p"):
                        align = "left"
                        for child in p:
                            if child.tag.endswith("}pPr"):
                                algn = child.attrib.get("algn", "")
                                if algn == "ctr":
                                    align = "center"
                                elif algn in ("r", "dist"):
                                    align = "right"
                                elif algn == "l":
                                    align = "left"
                        runs = []
                        for r in p:
                            if r.tag.endswith("}r"):
                                run_text = ""
                                bold = False
                                italic = False
                                color = None
                                for elem in r:
                                    if elem.tag.endswith("}rPr"):
                                        bold = elem.attrib.get("b") in ("1", "true")
                                        italic = elem.attrib.get("i") in ("1", "true")
                                        for c in elem.iter():
                                            if c.tag.endswith("}srgbClr"):
                                                color = "#" + c.attrib.get("val", "")
                                    elif elem.tag.endswith("}t") and elem.text:
                                        run_text += elem.text
                                if run_text:
                                    runs.append({"text": run_text, "bold": bold, "italic": italic, "color": color})
                        full_line = "".join(r["text"] for r in runs).strip()
                        if full_line:
                            shape_paras.append(full_line)
                            shape_rich.append({"text": full_line, "runs": runs, "align": align})

                if shape_paras:
                    if is_title and not slide_title:
                        slide_title = shape_paras[0]
                        if len(shape_paras) > 1:
                            paragraphs.extend(shape_paras[1:])
                            formatted_paragraphs.extend(shape_rich[1:])
                    else:
                        paragraphs.extend(shape_paras)
                        formatted_paragraphs.extend(shape_rich)

        if not slide_title:
            if paragraphs:
                slide_title = paragraphs[0]
                paragraphs = paragraphs[1:]
                if formatted_paragraphs:
                    formatted_paragraphs = formatted_paragraphs[1:]
            else:
                slide_title = f"슬라이드 {idx}"
        return slide_title, paragraphs, formatted_paragraphs

    @staticmethod
    def _read_pptx_slide_notes_and_image_rels(zf, slide_name, idx):
        """슬라이드의 이미지 관계(rId→경로)와 발표자 노트를 읽는다."""
        image_rels = {}
        notes = ""
        base_name = slide_name.split("/")[-1]
        slide_rels_path = f"ppt/slides/_rels/{base_name}.rels"
        if slide_rels_path in zf.namelist():
            try:
                srels_root = ET.fromstring(zf.read(slide_rels_path))
                for rel in srels_root:
                    rel_type = rel.attrib.get("Type", "")
                    target = rel.attrib.get("Target", "")
                    rid = rel.attrib.get("Id", "")
                    if "notesSlide" in rel_type:
                        note_path = f"ppt/{target}" if not target.startswith("ppt/") else target
                        note_path = note_path.replace("slides/../", "")
                        if note_path in zf.namelist():
                            note_root = ET.fromstring(zf.read(note_path))
                            note_lines = []
                            for t in note_root.iter():
                                if t.tag.endswith("}t") and t.text:
                                    note_lines.append(t.text)
                            notes = " ".join(note_lines).strip()
                    elif "image" in rel_type:
                        img_path = target.replace("../", "ppt/")
                        if not img_path.startswith("ppt/"):
                            img_path = f"ppt/{img_path.lstrip('/')}"
                        if img_path in zf.namelist():
                            image_rels[rid] = img_path
            except Exception:
                pass

        if not notes:
            direct_note_path = f"ppt/notesSlides/notesSlide{idx}.xml"
            if direct_note_path in zf.namelist():
                try:
                    note_root = ET.fromstring(zf.read(direct_note_path))
                    note_lines = []
                    for t in note_root.iter():
                        if t.tag.endswith("}t") and t.text:
                            note_lines.append(t.text)
                    notes = " ".join(note_lines).strip()
                except Exception:
                    pass
        return image_rels, notes

    @staticmethod
    def _read_pptx_slide_images(zf, slide_root, image_rels):
        """슬라이드에 삽입된 이미지(4MB 이하)를 data URL로 읽는다."""
        slide_images = []
        used_rids = set()
        for blip in slide_root.iter():
            if blip.tag.endswith("}blip"):
                for k, v in blip.attrib.items():
                    if k.endswith("}embed") and v in image_rels and v not in used_rids:
                        used_rids.add(v)
                        img_path = image_rels[v]
                        try:
                            img_bytes = zf.read(img_path)
                            if len(img_bytes) <= 4 * 1024 * 1024:
                                ext = img_path.split(".")[-1].lower()
                                mime = {
                                    "png": "image/png",
                                    "jpg": "image/jpeg",
                                    "jpeg": "image/jpeg",
                                    "gif": "image/gif",
                                    "webp": "image/webp",
                                    "svg": "image/svg+xml",
                                }.get(ext, "image/png")
                                b64 = base64.b64encode(img_bytes).decode("ascii")
                                slide_images.append({
                                    "rId": v,
                                    "name": img_path.split("/")[-1],
                                    "mime": mime,
                                    "data_url": f"data:{mime};base64,{b64}",
                                })
                        except Exception:
                            pass
        return slide_images

    def upload_group_file(
        self, actor: str, activity_id: str, group_id: str, filename: str, file_bytes: bytes, mime_type: Optional[str] = None
    ) -> Dict[str, Any]:
        with self.connection() as db:
            user = db.execute("SELECT * FROM users WHERE id=?", (actor,)).fetchone()
            if not user:
                raise InquiryError("로그인이 필요합니다.", 401)

            act = self._get_activity_row(db, activity_id)
            if act["status"] == "finished":
                raise InquiryError("종료된 활동에는 자료를 제출할 수 없습니다.", 403)
            if act["status"] == "paused":
                raise InquiryError("활동이 일시 정지되어 자료를 업로드할 수 없습니다.", 403)

            self._verify_group_in_activity(db, group_id, activity_id)

            role = user["role"]
            uploader_name = user["display_name"] or actor
            if role == "teacher":
                if act["teacher_id"] != actor:
                    raise InquiryError("해당 활동의 담당 교사만 자료를 업로드할 수 있습니다.", 403)
            elif role == "student":
                self._verify_student_in_class(db, actor, act["class_id"])
                mem = db.execute(
                    "SELECT group_id, home_group_id, expert_group_id FROM inquiry_group_members WHERE activity_id=? AND student_id=?",
                    (activity_id, actor),
                ).fetchone()
                if not mem:
                    raise InquiryError("소속 모둠에만 자료를 제출할 수 있습니다.", 403)
                if act["mode"] == "jigsaw":
                    jigsaw_cfg = json.loads(act["jigsaw_config"]) if act["jigsaw_config"] else {}
                    stage = jigsaw_cfg.get("stage", "home_prep")
                    allowed_group = mem["expert_group_id"] if stage == "expert_inquiry" else (mem["home_group_id"] or mem["group_id"])
                    if group_id != allowed_group:
                        stage_name = "전문가 탐구" if stage == "expert_inquiry" else "모집단"
                        raise InquiryError(f"현재 {stage_name} 단계에서 허용된 모둠에만 자료를 제출할 수 있습니다.", 403)
                else:
                    if mem["group_id"] != group_id:
                        raise InquiryError("소속 모둠에만 자료를 제출할 수 있습니다.", 403)
            else:
                raise InquiryError("유효한 역할이 아닙니다.", 403)

            clean_filename, file_type = self._validate_file_upload(filename, file_bytes)

            # Quota check: max 5 active files per group
            row = db.execute(
                "SELECT COUNT(*) as cnt FROM inquiry_files WHERE activity_id=? AND group_id=? AND status='active'",
                (activity_id, group_id),
            ).fetchone()
            if row and row["cnt"] >= self.MAX_GROUP_FILES:
                raise InquiryError("모둠당 최대 5개까지만 제출할 수 있습니다. 기존 파일을 삭제한 후 다시 시도해 주세요.", 400)

            file_id = ident()
            sha256 = hashlib.sha256(file_bytes).hexdigest()
            now = utc_now()

            db.execute(
                """
                INSERT INTO inquiry_files (
                    id, activity_id, group_id, class_id, file_name, file_type, file_size,
                    sha256, uploader_id, uploader_name, status, created_at, file_blob
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
                """,
                (
                    file_id, activity_id, group_id, act["class_id"], clean_filename, file_type,
                    len(file_bytes), sha256, actor, uploader_name, now, file_bytes,
                ),
            )

            file_meta = {
                "id": file_id,
                "activity_id": activity_id,
                "group_id": group_id,
                "class_id": act["class_id"],
                "file_name": clean_filename,
                "file_type": file_type,
                "file_size": len(file_bytes),
                "sha256": sha256,
                "uploader_id": actor,
                "uploader_name": uploader_name,
                "uploaded_at": now,
                "status": "active",
            }

            if act["mode"] == "jigsaw":
                self.record_process_event(
                    activity_id=activity_id,
                    class_id=act["class_id"],
                    group_id=group_id,
                    student_id=actor if role == "student" else None,
                    event_type="artifact_version",
                    details={"action": "file_upload", "file_id": file_id, "file_name": clean_filename, "file_type": file_type},
                    db=db,
                )

            return {"ok": True, "file": file_meta}

    def list_group_files(
        self, actor: str, activity_id: str, group_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        with self.read_connection() as db:
            user = db.execute("SELECT * FROM users WHERE id=?", (actor,)).fetchone()
            if not user:
                raise InquiryError("로그인이 필요합니다.", 401)

            act = self._get_activity_row(db, activity_id)
            role = user["role"]
            if role == "teacher":
                if act["teacher_id"] != actor:
                    raise InquiryError("해당 활동의 담당 교사만 열람할 수 있습니다.", 403)
            elif role == "student":
                self._verify_student_in_class(db, actor, act["class_id"])
                mem = db.execute(
                    "SELECT group_id, home_group_id, expert_group_id FROM inquiry_group_members WHERE activity_id=? AND student_id=?",
                    (activity_id, actor),
                ).fetchone()
                if not mem:
                    raise InquiryError("아직 모둠에 배정되지 않았습니다.", 403)
                if act["mode"] == "jigsaw":
                    jigsaw_cfg = json.loads(act["jigsaw_config"]) if act["jigsaw_config"] else {}
                    stage = jigsaw_cfg.get("stage", "home_prep")
                    allowed_groups = {mem["home_group_id"], mem["expert_group_id"], mem["group_id"]} - {None}
                    if stage in ("home_sharing", "final_submission"):
                        home_grp = mem["home_group_id"]
                        if home_grp:
                            peers = db.execute(
                                "SELECT expert_group_id FROM inquiry_group_members WHERE activity_id=? AND home_group_id=?",
                                (activity_id, home_grp),
                            ).fetchall()
                            for p in peers:
                                if p["expert_group_id"]:
                                    allowed_groups.add(p["expert_group_id"])
                    if group_id and group_id not in allowed_groups:
                        raise InquiryError("다른 모둠의 자료에는 접근할 수 없습니다.", 403)
                    if not group_id:
                        group_id = mem["expert_group_id"] if stage == "expert_inquiry" else (mem["home_group_id"] or mem["group_id"])
                else:
                    my_grp = mem["group_id"]
                    if group_id and group_id != my_grp:
                        raise InquiryError("다른 모둠의 자료에는 접근할 수 없습니다.", 403)
                    group_id = my_grp
            else:
                raise InquiryError("유효한 역할이 아닙니다.", 403)

            query = "SELECT id, activity_id, group_id, class_id, file_name, file_type, file_size, sha256, uploader_id, uploader_name, status, created_at AS uploaded_at FROM inquiry_files WHERE activity_id=? AND status='active'"
            params = [activity_id]
            if group_id:
                query += " AND group_id=?"
                params.append(group_id)
            query += " ORDER BY created_at ASC"

            rows = db.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def get_group_file(self, actor: str, file_id: str) -> Tuple[bytes, str, str, str]:
        with self.read_connection() as db:
            user = db.execute("SELECT * FROM users WHERE id=?", (actor,)).fetchone()
            if not user:
                raise InquiryError("로그인이 필요합니다.", 401)

            file_row = db.execute(
                "SELECT * FROM inquiry_files WHERE id=?", (file_id,)
            ).fetchone()
            if not file_row:
                raise InquiryError("파일을 찾을 수 없습니다.", 404)

            if file_row["status"] != "active":
                raise InquiryError("삭제되었거나 사용할 수 없는 파일입니다.", 404)

            activity_id = file_row["activity_id"]
            group_id = file_row["group_id"]
            act = self._get_activity_row(db, activity_id)

            role = user["role"]
            if role == "teacher":
                if act["teacher_id"] != actor:
                    raise InquiryError("해당 활동의 담당 교사만 열람할 수 있습니다.", 403)
            elif role == "student":
                self._verify_student_in_class(db, actor, act["class_id"])
                mem = db.execute(
                    "SELECT group_id, home_group_id, expert_group_id FROM inquiry_group_members WHERE activity_id=? AND student_id=?",
                    (activity_id, actor),
                ).fetchone()
                if not mem:
                    raise InquiryError("소속 모둠의 파일만 열람할 수 있습니다.", 403)
                if act["mode"] == "jigsaw":
                    jigsaw_cfg = json.loads(act["jigsaw_config"]) if act["jigsaw_config"] else {}
                    stage = jigsaw_cfg.get("stage", "home_prep")
                    allowed_groups = {mem["home_group_id"], mem["expert_group_id"], mem["group_id"]} - {None}
                    if stage in ("home_sharing", "final_submission"):
                        home_grp = mem["home_group_id"]
                        if home_grp:
                            peers = db.execute(
                                "SELECT expert_group_id FROM inquiry_group_members WHERE activity_id=? AND home_group_id=?",
                                (activity_id, home_grp),
                            ).fetchall()
                            for p in peers:
                                if p["expert_group_id"]:
                                    allowed_groups.add(p["expert_group_id"])
                    if group_id not in allowed_groups:
                        raise InquiryError("소속 모둠의 파일만 열람할 수 있습니다.", 403)
                else:
                    if mem["group_id"] != group_id:
                        raise InquiryError("소속 모둠의 파일만 열람할 수 있습니다.", 403)
            else:
                raise InquiryError("유효한 역할이 아닙니다.", 403)

            file_bytes = file_row["file_blob"]
            if not file_bytes:
                raise InquiryError("파일 본문 데이터를 불러올 수 없습니다.", 404)

            file_type = file_row["file_type"]
            mime = "application/pdf" if file_type == "pdf" else "application/vnd.openxmlformats-officedocument.presentationml.presentation"
            return file_bytes, file_row["file_name"], mime, file_type

    def get_group_file_slides(self, actor: str, file_id: str) -> Dict[str, Any]:
        file_bytes, file_name, _, file_type = self.get_group_file(actor, file_id)
        if file_type != "pptx":
            raise InquiryError("PPTX 파일만 슬라이드 내용을 추출할 수 있습니다.", 400)

        slides = self._extract_pptx_slides(file_bytes)
        return {
            "file_id": file_id,
            "file_name": file_name,
            "file_type": "pptx",
            "total_slides": len(slides),
            "slides": slides,
        }

    def delete_group_file(self, actor: str, file_id: str) -> Dict[str, Any]:
        with self.connection() as db:
            user = db.execute("SELECT * FROM users WHERE id=?", (actor,)).fetchone()
            if not user:
                raise InquiryError("로그인이 필요합니다.", 401)

            file_row = db.execute(
                "SELECT * FROM inquiry_files WHERE id=?", (file_id,)
            ).fetchone()
            if not file_row:
                raise InquiryError("파일을 찾을 수 없습니다.", 404)

            if file_row["status"] != "active":
                raise InquiryError("이미 삭제된 파일입니다.", 404)

            activity_id = file_row["activity_id"]
            group_id = file_row["group_id"]
            act = self._get_activity_row(db, activity_id)

            role = user["role"]
            if role == "teacher":
                if act["teacher_id"] != actor:
                    raise InquiryError("해당 활동의 담당 교사만 삭제할 수 있습니다.", 403)
            elif role == "student":
                self._verify_student_in_class(db, actor, act["class_id"])
                mem = db.execute(
                    "SELECT group_id FROM inquiry_group_members WHERE activity_id=? AND student_id=?",
                    (activity_id, actor),
                ).fetchone()
                if not mem or mem["group_id"] != group_id:
                    raise InquiryError("소속 모둠의 파일만 삭제할 수 있습니다.", 403)
            else:
                raise InquiryError("유효한 역할이 아닙니다.", 403)

            db.execute(
                "UPDATE inquiry_files SET status='deleted' WHERE id=?", (file_id,)
            )
            return {"ok": True, "deleted": True, "file_id": file_id}

