"""Persistent storage for the 생각쑥쑥 essay-assessment MVP.

The store is deliberately independent from the existing in-memory classroom
bus. Existing game/session data remains untouched while essay records gain
stable IDs, versioned answers, separate submission/grading/publication states,
and audit history.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


SCHEMA_VERSION = 1


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class EssayStore:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=15)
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

    def _initialize(self) -> None:
        if self.path != ":memory:":
            # WAL lets the classroom server's read-only lookups (session checks, login
            # hashing reads) proceed while one writer commits, so 35 students logging in
            # at once no longer queue every request behind the rollback-journal lock.
            # The setting is stored in the database file and survives restarts.
            with closing(sqlite3.connect(self.path, timeout=15)) as db:
                db.execute("PRAGMA journal_mode=WAL")
        with self.connection() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS schema_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                INSERT INTO schema_meta(key, value) VALUES ('schema_version', '1')
                    ON CONFLICT(key) DO NOTHING;

                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    role TEXT NOT NULL CHECK(role IN ('teacher', 'student')),
                    display_name TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS classes (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    grade TEXT,
                    section TEXT,
                    teacher_id TEXT NOT NULL REFERENCES users(id),
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS class_members (
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    status TEXT NOT NULL DEFAULT 'active',
                    joined_at TEXT NOT NULL,
                    PRIMARY KEY(class_id, student_id)
                );

                CREATE TABLE IF NOT EXISTS problems (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    grade TEXT,
                    subject TEXT NOT NULL,
                    unit TEXT,
                    body TEXT NOT NULL,
                    model_answer TEXT,
                    hint TEXT,
                    author_id TEXT NOT NULL REFERENCES users(id),
                    version INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL DEFAULT 'draft',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rubrics (
                    id TEXT PRIMARY KEY,
                    problem_id TEXT NOT NULL REFERENCES problems(id),
                    label TEXT NOT NULL,
                    description TEXT,
                    max_score INTEGER NOT NULL CHECK(max_score >= 0),
                    level_guide TEXT NOT NULL DEFAULT '{}',
                    position INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS assignments (
                    id TEXT PRIMARY KEY,
                    problem_id TEXT NOT NULL REFERENCES problems(id),
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    student_id TEXT REFERENCES users(id),
                    starts_at TEXT,
                    due_at TEXT,
                    allow_late BOOLEAN NOT NULL DEFAULT 0,
                    allow_resubmission BOOLEAN NOT NULL DEFAULT 0,
                    result_public BOOLEAN NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'published',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS answers (
                    id TEXT PRIMARY KEY,
                    assignment_id TEXT NOT NULL REFERENCES assignments(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    submission_status TEXT NOT NULL DEFAULT 'not_started',
                    grading_status TEXT NOT NULL DEFAULT 'ungraded',
                    submitted_at TEXT,
                    current_version INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(assignment_id, student_id)
                );

                CREATE TABLE IF NOT EXISTS answer_versions (
                    id TEXT PRIMARY KEY,
                    answer_id TEXT NOT NULL REFERENCES answers(id),
                    version INTEGER NOT NULL,
                    body TEXT NOT NULL,
                    saved_at TEXT NOT NULL,
                    submitted_at TEXT,
                    UNIQUE(answer_id, version)
                );

                CREATE TABLE IF NOT EXISTS grading_results (
                    id TEXT PRIMARY KEY,
                    answer_version_id TEXT NOT NULL REFERENCES answer_versions(id),
                    grader_id TEXT REFERENCES users(id),
                    ai_suggestion TEXT,
                    confirmed INTEGER NOT NULL DEFAULT 0,
                    total_score INTEGER,
                    key_issues TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS grading_scores (
                    grading_id TEXT NOT NULL REFERENCES grading_results(id),
                    rubric_id TEXT NOT NULL REFERENCES rubrics(id),
                    score INTEGER NOT NULL CHECK(score >= 0),
                    PRIMARY KEY(grading_id, rubric_id)
                );

                CREATE TABLE IF NOT EXISTS feedback (
                    id TEXT PRIMARY KEY,
                    grading_id TEXT NOT NULL REFERENCES grading_results(id),
                    body TEXT NOT NULL,
                    public INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor_id TEXT,
                    action TEXT NOT NULL,
                    target_type TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                """
            )
            def _ensure_col(table: str, col: str, col_type: str) -> None:
                cols = [r[1] for r in db.execute(f"PRAGMA table_info({table})").fetchall()]
                if col not in cols:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_type}")

            _ensure_col("problems", "question_type", "TEXT DEFAULT 'essay'")
            _ensure_col("problems", "question_config", "TEXT DEFAULT '{}'")
            _ensure_col("problems", "response_schema_version", "INTEGER DEFAULT 1")
            _ensure_col("answer_versions", "structured_answer", "TEXT DEFAULT '{}'")
            _ensure_col("grading_results", "auto_graded", "INTEGER DEFAULT 0")
            _ensure_col("grading_results", "grading_details", "TEXT DEFAULT '{}'")

    def _audit(self, db: sqlite3.Connection, actor_id: str | None, action: str,
               target_type: str, target_id: str, details: dict[str, Any] | None = None) -> None:
        db.execute(
            "INSERT INTO audit_logs(actor_id, action, target_type, target_id, details, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (actor_id, action, target_type, target_id, json.dumps(details or {}, ensure_ascii=False), utc_now()),
        )

    def create_user(self, user_id: str, role: str, display_name: str) -> dict[str, Any]:
        if role not in {"teacher", "student"}:
            raise ValueError("role must be teacher or student")
        with self.connection() as db:
            db.execute("INSERT INTO users(id, role, display_name, created_at) VALUES (?, ?, ?, ?)",
                       (user_id, role, display_name.strip(), utc_now()))
        return {"id": user_id, "role": role, "display_name": display_name.strip()}

    def create_class(self, class_id: str, name: str, teacher_id: str, grade: str = "", section: str = "") -> dict[str, Any]:
        if not name.strip():
            raise ValueError("class name is required")
        with self.connection() as db:
            db.execute("INSERT INTO classes(id, name, grade, section, teacher_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                       (class_id, name.strip(), grade, section, teacher_id, utc_now()))
            self._audit(db, teacher_id, "create", "class", class_id)
        return {"id": class_id, "name": name.strip(), "grade": grade, "section": section, "teacher_id": teacher_id}

    def add_member(self, class_id: str, student_id: str, actor_id: str | None = None) -> None:
        with self.connection() as db:
            db.execute("INSERT INTO class_members(class_id, student_id, joined_at) VALUES (?, ?, ?)",
                       (class_id, student_id, utc_now()))
            self._audit(db, actor_id, "add_member", "class", class_id, {"student_id": student_id})

    def create_problem(self, problem: dict[str, Any], rubrics: list[dict[str, Any]], author_id: str) -> dict[str, Any]:
        required = ["id", "title", "subject", "body"]
        if any(not str(problem.get(key, "")).strip() for key in required):
            raise ValueError("title, subject, body and id are required")
        now = utc_now()
        q_type = problem.get("question_type", "essay") or "essay"
        q_conf = problem.get("question_config", {})
        if not isinstance(q_conf, str):
            q_conf = json.dumps(q_conf, ensure_ascii=False)
        schema_ver = int(problem.get("response_schema_version", 1) or 1)
        with self.connection() as db:
            db.execute(
                "INSERT INTO problems(id, title, grade, subject, unit, body, model_answer, hint, author_id, created_at, updated_at, question_type, question_config, response_schema_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (problem["id"], problem["title"].strip(), problem.get("grade", ""), problem["subject"],
                 problem.get("unit", ""), problem["body"], problem.get("model_answer", ""), problem.get("hint", ""),
                 author_id, now, now, q_type, q_conf, schema_ver),
            )
            for position, rubric in enumerate(rubrics):
                if int(rubric.get("max_score", 0)) < 0:
                    raise ValueError("max_score must be non-negative")
                db.execute(
                    "INSERT INTO rubrics(id, problem_id, label, description, max_score, level_guide, position) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (rubric["id"], problem["id"], rubric["label"], rubric.get("description", ""), int(rubric["max_score"]),
                     json.dumps(rubric.get("level_guide", {}), ensure_ascii=False), position),
                )
            self._audit(db, author_id, "create", "problem", problem["id"])
        return {"id": problem["id"], "title": problem["title"], "rubric_count": len(rubrics)}

    def create_assignment(self, assignment: dict[str, Any], actor_id: str) -> None:
        with self.connection() as db:
            db.execute(
                "INSERT INTO assignments(id, problem_id, class_id, student_id, starts_at, due_at, allow_late, allow_resubmission, result_public, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (assignment["id"], assignment["problem_id"], assignment["class_id"], assignment.get("student_id"),
                 assignment.get("starts_at"), assignment.get("due_at"), int(bool(assignment.get("allow_late"))),
                 int(bool(assignment.get("allow_resubmission"))), int(bool(assignment.get("result_public"))), utc_now()),
            )
            self._audit(db, actor_id, "publish", "assignment", assignment["id"])

    def save_answer(self, answer_id: str, assignment_id: str, student_id: str, body: str,
                    submit: bool = False, structured_answer: dict[str, Any] | None = None) -> dict[str, Any]:
        with self.connection() as db:
            existing = db.execute("SELECT * FROM answers WHERE id = ?", (answer_id,)).fetchone()
            if existing and existing["submission_status"] in {"submitted", "resubmission_complete"} and not submit:
                raise ValueError("submitted answer cannot be edited")
            if not existing:
                db.execute("INSERT INTO answers(id, assignment_id, student_id) VALUES (?, ?, ?)",
                           (answer_id, assignment_id, student_id))
                version = 1
            else:
                version = int(existing["current_version"]) + 1
            now = utc_now()
            version_id = f"{answer_id}:v{version}"
            struct_json = json.dumps(structured_answer or {}, ensure_ascii=False)
            db.execute("INSERT INTO answer_versions(id, answer_id, version, body, saved_at, submitted_at, structured_answer) VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (version_id, answer_id, version, body, now, now if submit else None, struct_json))
            status = "submitted" if submit else "draft"
            db.execute("UPDATE answers SET submission_status = ?, current_version = ?, submitted_at = COALESCE(?, submitted_at) WHERE id = ?",
                       (status, version, now if submit else None, answer_id))
            return {"answer_id": answer_id, "version_id": version_id, "version": version, "submission_status": status}

    def grade_answer(self, grading_id: str, answer_version_id: str, grader_id: str,
                     scores: dict[str, int], feedback_body: str = "", publish: bool = False,
                     key_issues: str = "") -> dict[str, Any]:
        with self.connection() as db:
            version = db.execute(
                "SELECT av.answer_id, a.assignment_id FROM answer_versions av JOIN answers a ON a.id = av.answer_id WHERE av.id = ?",
                (answer_version_id,),
            ).fetchone()
            if not version:
                raise ValueError("answer version does not exist")
            rubric_rows = db.execute(
                "SELECT id, max_score FROM rubrics WHERE problem_id = (SELECT problem_id FROM assignments WHERE id = ?)",
                (version["assignment_id"],),
            ).fetchall()
            limits = {row["id"]: row["max_score"] for row in rubric_rows}
            if set(scores) - set(limits):
                raise ValueError("unknown rubric")
            if any(int(score) < 0 or int(score) > limits[rubric_id] for rubric_id, score in scores.items()):
                raise ValueError("score is outside rubric range")
            now = utc_now()
            total = sum(int(score) for score in scores.values())
            db.execute(
                "INSERT INTO grading_results(id, answer_version_id, grader_id, confirmed, total_score, key_issues, created_at, updated_at) VALUES (?, ?, ?, 1, ?, ?, ?, ?)",
                (grading_id, answer_version_id, grader_id, total, key_issues, now, now),
            )
            for rubric_id, score in scores.items():
                db.execute("INSERT INTO grading_scores(grading_id, rubric_id, score) VALUES (?, ?, ?)",
                           (grading_id, rubric_id, int(score)))
            if feedback_body:
                db.execute(
                    "INSERT INTO feedback(id, grading_id, body, public, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (f"{grading_id}:feedback", grading_id, feedback_body, int(publish), now, now),
                )
            db.execute("UPDATE answers SET grading_status = 'graded' WHERE id = ?", (version["answer_id"],))
            self._audit(db, grader_id, "grade", "answer", version["answer_id"], {"grading_id": grading_id, "published": publish})
            return {"grading_id": grading_id, "total_score": total, "published": publish}

    def publish_result(self, grading_id: str, actor_id: str) -> None:
        with self.connection() as db:
            updated = db.execute("UPDATE feedback SET public = 1, updated_at = ? WHERE grading_id = ?", (utc_now(), grading_id))
            if updated.rowcount != 1:
                raise ValueError("feedback does not exist")
            self._audit(db, actor_id, "publish_result", "grading", grading_id)

