"""SQLite-backed common question content for the built-in classroom game modes.

This storage is additive and intentionally independent from game module/runtime
state. Student identity continues to come from the existing essay session;
the short room code only confirms participation in a teacher-opened session.
"""
from __future__ import annotations
from pathlib import Path

import hashlib
import json
import re
import secrets

try:
    from .essay_store import utc_now
    from .essay_questions import QuestionValidationError, auto_grade_answer, validate_question_config
except ImportError:
    from essay_store import utc_now
    from essay_questions import QuestionValidationError, auto_grade_answer, validate_question_config


AUTOGRADED_TYPES = (
    "true_false", "multiple_choice", "matching", "ordering", "short_answer", "fill_in_blank",
)
GAME_MODES = {"question-quiz", "class-goal"}
MAX_QUESTIONS = 30
MAX_ATTEMPTS = 3


def _safe_id(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value.strip()):
        raise ValueError(f"{label}을(를) 확인해 주세요.")
    return value.strip()


def _fingerprint(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _actor_id(actor):
    return actor.get("id") if isinstance(actor, dict) else actor


class GameContentLocalMixin:
    def initialize_features(self):
        super().initialize_features()
        with self.connection() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS game_content_sets (
                    id TEXT PRIMARY KEY, class_id TEXT NOT NULL REFERENCES classes(id),
                    teacher_id TEXT NOT NULL REFERENCES users(id), title TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1, items_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS game_content_sets_class_owner
                    ON game_content_sets(class_id, teacher_id, created_at);
                CREATE TABLE IF NOT EXISTS game_content_sessions (
                    id TEXT PRIMARY KEY, set_id TEXT NOT NULL REFERENCES game_content_sets(id),
                    class_id TEXT NOT NULL REFERENCES classes(id), teacher_id TEXT NOT NULL REFERENCES users(id),
                    game_id TEXT NOT NULL CHECK(game_id IN ('question-quiz','class-goal')),
                    room_code TEXT NOT NULL, goal_target INTEGER, goal_progress INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL CHECK(status IN ('active','completed','stopped')),
                    started_at TEXT NOT NULL, closed_at TEXT
                );
                CREATE INDEX IF NOT EXISTS game_content_sessions_scope
                    ON game_content_sessions(class_id, game_id, status, started_at);
                CREATE TABLE IF NOT EXISTS game_content_participants (
                    session_id TEXT NOT NULL REFERENCES game_content_sessions(id),
                    student_id TEXT NOT NULL REFERENCES users(id), joined_at TEXT NOT NULL,
                    PRIMARY KEY(session_id, student_id)
                );
                CREATE TABLE IF NOT EXISTS game_content_progress (
                    session_id TEXT NOT NULL REFERENCES game_content_sessions(id),
                    set_id TEXT NOT NULL REFERENCES game_content_sets(id),
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    teacher_id TEXT NOT NULL REFERENCES users(id), student_id TEXT NOT NULL REFERENCES users(id),
                    problem_id TEXT NOT NULL, question_type TEXT NOT NULL, subject TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0, solved INTEGER NOT NULL DEFAULT 0,
                    score INTEGER NOT NULL DEFAULT 0, max_score INTEGER NOT NULL DEFAULT 0,
                    team_contributed INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL,
                    PRIMARY KEY(session_id, student_id, problem_id)
                );
                CREATE INDEX IF NOT EXISTS game_content_progress_class_student
                    ON game_content_progress(class_id, student_id, updated_at);
                CREATE TABLE IF NOT EXISTS game_content_attempts (
                    id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES game_content_sessions(id),
                    set_id TEXT NOT NULL REFERENCES game_content_sets(id),
                    class_id TEXT NOT NULL REFERENCES classes(id),
                    student_id TEXT NOT NULL REFERENCES users(id), problem_id TEXT NOT NULL,
                    request_id TEXT NOT NULL, fingerprint TEXT NOT NULL, score INTEGER NOT NULL,
                    max_score INTEGER NOT NULL, is_correct INTEGER NOT NULL, attempt_number INTEGER NOT NULL,
                    result_json TEXT NOT NULL, created_at TEXT NOT NULL,
                    UNIQUE(session_id, student_id, request_id),
                    UNIQUE(session_id, student_id, problem_id, attempt_number)
                );
                CREATE INDEX IF NOT EXISTS game_content_attempts_class_student
                    ON game_content_attempts(class_id, student_id, created_at);
            ''')

    @staticmethod
    def game_content_capabilities():
        return {
            "modes": {
                "question-quiz": {"title": "공통 문항 퀴즈", "question_types": list(AUTOGRADED_TYPES)},
                "class-goal": {"title": "학급 공동 목표", "question_types": list(AUTOGRADED_TYPES)},
            },
            "essay": "서술형은 자동 정오 보상 대상으로 사용하지 않습니다.",
            "scoring": "서버 채점만 사용하며 공식 성적이나 학급 경제와 연결하지 않습니다.",
        }

    @staticmethod
    def _set_summary(row):
        items = json.loads(row["items_json"])
        return {"id": row["id"], "class_id": row["class_id"], "title": row["title"],
                "version": row["version"], "question_count": len(items), "created_at": row["created_at"],
                "immutable": True}

    def game_content_library(self, actor, class_id):
        class_id = _safe_id(class_id, "학급 ID")
        teacher_id = _actor_id(actor)
        rows = []
        with self.read_connection() as db:
            self.class_access(db, teacher_id, class_id, "game")
            problem_ids = [row["id"] for row in db.execute(
                "SELECT id FROM problems WHERE author_id=? AND status!='archived' ORDER BY created_at DESC",
                (teacher_id,))]
            for problem_id in problem_ids:
                problem = self.problem_data(db, problem_id)
                try:
                    self.class_access(db, teacher_id, class_id, "game", problem.get("subject"))
                except self.Error:
                    continue
                q_type = problem.get("question_type", "essay")
                rows.append({"id": problem["id"], "title": problem.get("title", ""),
                             "subject": problem.get("subject", ""), "grade": problem.get("grade", ""),
                             "version": int(problem.get("version", 1)), "question_type": q_type,
                             "eligible": q_type in AUTOGRADED_TYPES,
                             "reason": None if q_type in AUTOGRADED_TYPES else self.game_content_capabilities()["essay"]})
        return {"problems": rows, "capabilities": self.game_content_capabilities()}

    def game_content_create_set(self, actor, payload):
        if not isinstance(payload, dict) or set(payload) - {"class_id", "title", "problem_ids"}:
            raise self.Error("문항 세트 입력을 확인해 주세요.")
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        title = payload.get("title")
        problem_ids = payload.get("problem_ids")
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 100:
            raise self.Error("문항 세트 이름은 1~100자로 입력해 주세요.")
        if (not isinstance(problem_ids, list) or not 1 <= len(problem_ids) <= MAX_QUESTIONS
                or any(not isinstance(pid, str) for pid in problem_ids) or len(set(problem_ids)) != len(problem_ids)):
            raise self.Error(f"문항은 중복 없이 1~{MAX_QUESTIONS}개 선택해 주세요.")
        self._safe_game_content_ids(problem_ids)
        teacher_id = actor["id"] if isinstance(actor, dict) else actor
        source = {row["id"]: row for row in self.problems(teacher_id)}
        set_id = self._new_game_content_id()
        snapshots = []
        with self.connection() as db:
            self.class_access(db, teacher_id, class_id, "game")
            for position, problem_id in enumerate(problem_ids):
                problem = source.get(problem_id)
                if not problem:
                    raise self.Error("본인이 작성한 문항만 게임 세트에 넣을 수 있습니다.", 403)
                q_type = problem.get("question_type", "essay")
                if q_type not in AUTOGRADED_TYPES:
                    raise self.Error("서술형 또는 지원하지 않는 문항은 자동 채점 게임에 넣을 수 없습니다.", 409)
                self.class_access(db, teacher_id, class_id, "game", problem.get("subject"))
                if problem.get("learning"):
                    self.require_learning_review(db, problem)
                try:
                    config = validate_question_config(q_type, problem.get("question_config"), problem.get("body", ""))
                except QuestionValidationError as error:
                    raise self.Error(str(error), 409) from None
                snapshots.append({
                    "position": position, "source_problem_id": problem_id,
                    "source_version": int(problem.get("version", 1)), "title": problem.get("title", ""),
                    "subject": problem.get("subject", ""), "grade": problem.get("grade", ""),
                    "unit": problem.get("unit", ""), "body": problem.get("body", ""),
                    "hint": problem.get("hint", "") if problem.get("show_hint", True) else "",
                    "question_type": q_type, "question_config": config,
                })
            now = utc_now()
            db.execute("INSERT INTO game_content_sets(id,class_id,teacher_id,title,version,items_json,created_at) VALUES (?,?,?,?,1,?,?)",
                       (set_id, class_id, teacher_id, title.strip(), json.dumps(snapshots, ensure_ascii=False), now))
            self._audit(db, teacher_id, "create_game_content_set", "game_content_set", set_id,
                        {"class_id": class_id, "question_count": len(snapshots)})
            row = db.execute("SELECT * FROM game_content_sets WHERE id=?", (set_id,)).fetchone()
            return self._set_summary(row)

    @staticmethod
    def _safe_game_content_ids(values):
        if any(not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value) for value in values):
            raise ValueError("문항 ID를 확인해 주세요.")

    @staticmethod
    def _new_game_content_id():
        import uuid
        return uuid.uuid4().hex

    def game_content_list_sets(self, actor, class_id):
        class_id = _safe_id(class_id, "학급 ID")
        teacher_id = actor["id"] if isinstance(actor, dict) else actor
        with self.read_connection() as db:
            self.class_access(db, teacher_id, class_id, "game")
            rows = db.execute("SELECT * FROM game_content_sets WHERE class_id=? AND teacher_id=? ORDER BY created_at DESC",
                              (class_id, teacher_id)).fetchall()
            return {"sets": [self._set_summary(row) for row in rows]}

    def _is_local_module_installed(self, game_id: str) -> bool:
        installed_dir = getattr(self, "installed_modules_dir", None)
        if installed_dir and (Path(installed_dir) / game_id / "manifest.json").is_file():
            return True
        root = getattr(self, "project_root", None)
        if root and (Path(root).resolve() / "서버" / "installed_modules" / game_id / "manifest.json").is_file():
            return True
        default_dir = Path(__file__).resolve().parent / "installed_modules" / game_id
        if (default_dir / "manifest.json").is_file():
            return True
        return False

    def game_content_start(self, actor, payload):
        if not isinstance(payload, dict) or set(payload) - {"class_id", "set_id", "game_id", "goal_target"}:
            raise self.Error("게임 시작 정보를 확인해 주세요.")
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        set_id = _safe_id(payload.get("set_id"), "문항 세트 ID")
        game_id = _safe_id(payload.get("game_id"), "게임 모드")
        if game_id not in GAME_MODES:
            raise self.Error("지원하지 않는 문항 게임 모드입니다.")
        teacher_id = actor["id"] if isinstance(actor, dict) else actor
        if not self._is_local_module_installed(game_id):
            raise self.Error(f"'{game_id}' 게임 모듈이 설치되어 있지 않습니다. 카탈로그에서 먼저 설치해 주세요.", 404)
        target = payload.get("goal_target")
        session_id = self._new_game_content_id()
        now = utc_now()
        with self.connection() as db:
            self.class_access(db, teacher_id, class_id, "game")
            content_set = db.execute("SELECT * FROM game_content_sets WHERE id=? AND class_id=? AND teacher_id=?",
                                     (set_id, class_id, teacher_id)).fetchone()
            if not content_set:
                raise self.Error("이 학급에서 사용할 수 있는 문항 세트를 찾을 수 없습니다.", 404)
            items = json.loads(content_set["items_json"])
            if target is None:
                target = len(items)
            if type(target) is not int or not 1 <= target <= 10000:
                raise self.Error("학급 목표는 1~10000 사이의 정수여야 합니다.")
            if game_id == "class-goal":
                roster_count = db.execute("SELECT COUNT(*) FROM class_members WHERE class_id=? AND status='active'", (class_id,)).fetchone()[0]
                if target > max(1, roster_count) * len(items):
                    raise self.Error("목표가 학급에서 가능한 최대 기여 수보다 큽니다.")
            active = db.execute("SELECT id FROM game_content_sessions WHERE class_id=? AND game_id=? AND status='active'",
                                (class_id, game_id)).fetchone()
            if active:
                raise self.Error("같은 모드의 진행 중인 방을 먼저 종료해 주세요.", 409)
            room_code = self._new_game_room_code(db)
            db.execute("INSERT INTO game_content_sessions(id,set_id,class_id,teacher_id,game_id,room_code,goal_target,goal_progress,status,started_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (session_id, set_id, class_id, teacher_id, game_id, room_code,
                        target if game_id == "class-goal" else None, 0, "active", now))
            self._audit(db, teacher_id, "start_game_content_session", "game_content_session", session_id,
                        {"class_id": class_id, "game_id": game_id, "set_id": set_id})
        return {"success": True, "game_id": game_id, "class_id": class_id, "session_id": session_id,
                "room_code": room_code, "status": "active", "goal_target": target if game_id == "class-goal" else None}

    @staticmethod
    def _new_game_room_code(db):
        for _ in range(20):
            code = f"{secrets.randbelow(10000):04d}"
            if not db.execute("SELECT 1 FROM game_content_sessions WHERE room_code=? AND status='active'", (code,)).fetchone():
                return code
        raise ValueError("새 게임 방 코드를 만들지 못했습니다. 다시 시도해 주세요.")

    def game_content_stop(self, actor, payload):
        if not isinstance(payload, dict) or set(payload) != {"class_id", "game_id"}:
            raise self.Error("게임 종료 정보를 확인해 주세요.")
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        game_id = _safe_id(payload.get("game_id"), "게임 모드")
        if game_id not in GAME_MODES:
            raise self.Error("지원하지 않는 문항 게임입니다.")
        teacher_id = _actor_id(actor)
        now = utc_now()
        with self.connection() as db:
            self.class_access(db, teacher_id, class_id, "game")
            row = db.execute("SELECT * FROM game_content_sessions WHERE class_id=? AND game_id=? AND status='active' ORDER BY started_at DESC LIMIT 1",
                             (class_id, game_id)).fetchone()
            if not row:
                return {"status": "stopped", "session": None}
            db.execute("UPDATE game_content_sessions SET status='stopped',closed_at=? WHERE id=?", (now, row["id"]))
            self._audit(db, teacher_id, "stop_game_content_session", "game_content_session", row["id"], {"class_id": class_id})
            return {"status": "stopped", "session_id": row["id"]}

    def game_content_teacher_session(self, actor, class_id, game_id):
        class_id = _safe_id(class_id, "학급 ID")
        game_id = _safe_id(game_id, "게임 모드")
        if game_id not in GAME_MODES:
            raise self.Error("지원하지 않는 문항 게임입니다.")
        teacher_id = actor["id"] if isinstance(actor, dict) else actor
        with self.read_connection() as db:
            self.class_access(db, teacher_id, class_id, "game")
            row = db.execute("SELECT s.*,c.title AS set_title FROM game_content_sessions s JOIN game_content_sets c ON c.id=s.set_id WHERE s.class_id=? AND s.game_id=? ORDER BY s.started_at DESC LIMIT 1",
                             (class_id, game_id)).fetchone()
            if not row:
                return {"session": None}
            count = db.execute("SELECT COUNT(*) FROM game_content_participants WHERE session_id=?", (row["id"],)).fetchone()[0]
            return {"session": {"id": row["id"], "set_id": row["set_id"], "set_title": row["set_title"],
                    "class_id": class_id, "game_id": game_id, "status": row["status"],
                    "goal_target": row["goal_target"], "team_progress": row["goal_progress"],
                    "question_count": len(json.loads(db.execute("SELECT items_json FROM game_content_sets WHERE id=?", (row["set_id"],)).fetchone()[0])),
                    "created_at": row["started_at"], "completed_at": row["closed_at"],
                    "room_code": row["room_code"], "participant_count": count}}

    def game_content_join(self, actor, payload):
        if not isinstance(payload, dict) or set(payload) != {"class_id", "game_id", "room_code"}:
            raise self.Error("게임 입장 정보를 확인해 주세요.")
        class_id = _safe_id(payload.get("class_id"), "학급 ID")
        game_id = _safe_id(payload.get("game_id"), "게임 모드")
        code = payload.get("room_code")
        student_id = actor["id"] if isinstance(actor, dict) else actor
        if game_id not in GAME_MODES or not isinstance(code, str) or not re.fullmatch(r"\d{4}", code):
            raise self.Error("게임 입장 정보를 확인해 주세요.")
        with self.connection() as db:
            self.role(db, student_id, "student")
            self._require_game_content_member(db, student_id, class_id)
            row = db.execute("SELECT * FROM game_content_sessions WHERE class_id=? AND game_id=? AND room_code=? AND status='active' ORDER BY started_at DESC LIMIT 1",
                             (class_id, game_id, code)).fetchone()
            if not row:
                raise self.Error("진행 중인 게임 방을 찾을 수 없습니다. 교사에게 새 QR을 요청해 주세요.", 404)
            db.execute("INSERT OR IGNORE INTO game_content_participants(session_id,student_id,joined_at) VALUES (?,?,?)",
                       (row["id"], student_id, utc_now()))
            return {"joined": True, "session_id": row["id"], "game_id": game_id, "class_id": class_id}

    def _require_game_content_member(self, db, student_id, class_id):
        row = db.execute("SELECT 1 FROM classes c JOIN class_members m ON m.class_id=c.id WHERE c.id=? AND c.status='active' AND m.student_id=? AND m.status='active'",
                         (class_id, student_id)).fetchone()
        if not row:
            raise self.Error("해당 학급에 속한 학생만 게임에 참여할 수 있습니다.", 403)

    def game_content_run(self, actor, game_id, class_id):
        game_id = _safe_id(game_id, "게임 ID")
        class_id = _safe_id(class_id, "학급 ID")
        if game_id not in GAME_MODES:
            raise self.Error("지원하지 않는 문항 게임입니다.", 404)
        student_id = actor["id"] if isinstance(actor, dict) else actor
        with self.read_connection() as db:
            self.role(db, student_id, "student")
            self._require_game_content_member(db, student_id, class_id)
            row = db.execute("SELECT * FROM game_content_sessions WHERE class_id=? AND game_id=? ORDER BY started_at DESC LIMIT 1",
                             (class_id, game_id)).fetchone()
            if not row:
                raise self.Error("진행 중인 게임 방이 없습니다.", 409)
            joined = db.execute("SELECT 1 FROM game_content_participants WHERE session_id=? AND student_id=?", (row["id"], student_id)).fetchone()
            if not joined:
                raise self.Error("게임 QR 또는 방 코드로 먼저 입장해 주세요.", 403)
            content_set = db.execute("SELECT * FROM game_content_sets WHERE id=? AND class_id=?", (row["set_id"], class_id)).fetchone()
            if not content_set:
                raise self.Error("게임 콘텐츠를 찾을 수 없습니다.", 409)
            return self._game_content_run_response(db, row, content_set, student_id)

    def _game_content_run_response(self, db, session, content_set, student_id):
        items = json.loads(content_set["items_json"])
        rows = {r["problem_id"]: r for r in db.execute("SELECT * FROM game_content_progress WHERE session_id=? AND student_id=?",
                                                       (session["id"], student_id))}
        solved = sum(row["solved"] == 1 for row in rows.values())
        total_score = sum(row["score"] for row in rows.values())
        selected = None
        attempts_used = 0
        if session["status"] == "active":
            for item in items:
                progress = rows.get(item["source_problem_id"])
                if not progress or (not progress["solved"] and progress["attempts"] < MAX_ATTEMPTS):
                    selected = item
                    attempts_used = progress["attempts"] if progress else 0
                    break
        selected_index = next((index for index, item in enumerate(items, start=1) if selected and item["source_problem_id"] == selected["source_problem_id"]), solved + 1)
        response = {"session_id": session["id"], "game_id": session["game_id"], "class_id": session["class_id"],
                    "mode": "quiz" if session["game_id"] == "question-quiz" else "class_goal",
                    "question_index": selected_index, "question_count": len(items), "student_score": total_score,
                    "student_solved": solved, "attempts_used": attempts_used, "attempt_limit": MAX_ATTEMPTS,
                    "class_progress": session["goal_progress"], "goal_target": session["goal_target"],
                    "completed": selected is None or session["status"] != "active"}
        if selected and session["status"] == "active":
            source = {key: selected.get(key) for key in ("title", "subject", "grade", "unit", "body", "hint", "question_type", "question_config")}
            source["id"] = selected["source_problem_id"]
            source["rubrics"] = []
            projection = self.student_problem(source, student_id, session["id"])
            response["question"] = {key: projection.get(key) for key in ("id", "title", "subject", "grade", "unit", "body", "hint", "question_type", "question_config")}
        else:
            response["message"] = "게임이 종료되었습니다. 결과는 공식 성적이 아닙니다." if session["status"] != "active" else "풀 수 있는 문항이 모두 끝났습니다. 결과는 공식 성적이 아닙니다."
        return response

    def _validate_game_content_answer(self, question_type, answer, config):
        shapes = {"true_false": {"selected"}, "multiple_choice": {"selected_option_id"},
                  "matching": {"pairs"}, "ordering": {"ordered_ids"}, "short_answer": {"text"}, "fill_in_blank": {"blanks"}}
        if not isinstance(answer, dict) or set(answer) != shapes.get(question_type):
            raise self.Error("답안 형식이 문항과 일치하지 않습니다.")
        if question_type == "true_false" and type(answer["selected"]) is not bool:
            raise self.Error("참·거짓 답을 선택해 주세요.")
        if question_type == "multiple_choice" and (not isinstance(answer["selected_option_id"], str)
                or answer["selected_option_id"] not in {str(x["id"]) for x in config["options"]}):
            raise self.Error("보기 중 하나를 선택해 주세요.")
        if question_type == "matching":
            pairs = answer["pairs"]
            if (not isinstance(pairs, list) or len(pairs) != len(config["left_items"])
                    or any(not isinstance(p, dict) or set(p) != {"left_id", "right_id"}
                           or not all(isinstance(p[k], str) for k in ("left_id", "right_id")) for p in pairs)
                    or len({p["left_id"] for p in pairs}) != len(pairs)
                    or len({p["right_id"] for p in pairs}) != len(pairs)):
                raise self.Error("연결형 답안 구성을 확인해 주세요.")
        if question_type == "ordering":
            values = answer["ordered_ids"]
            expected = {str(x["id"]) for x in config["items"]}
            if not isinstance(values, list) or len(values) != len(expected) or set(values) != expected:
                raise self.Error("배열형 항목을 빠짐없이 한 번씩 배치해 주세요.")
        if question_type == "short_answer" and (not isinstance(answer["text"], str) or len(answer["text"]) > 2000):
            raise self.Error("단답형 답안은 2000자 이내로 입력해 주세요.")
        if question_type == "fill_in_blank":
            blanks = answer["blanks"]
            expected = {str(x["id"]) for x in config["blanks"]}
            if (not isinstance(blanks, dict) or set(blanks) != expected or any(not isinstance(v, str) or len(v) > 500 for v in blanks.values())):
                raise self.Error("빈칸 답안을 빠짐없이 입력해 주세요.")

    def game_content_submit_answer(self, actor, payload):
        allowed = {"class_id", "game_id", "problem_id", "request_id", "answer"}
        if not isinstance(payload, dict) or set(payload) != allowed:
            raise self.Error("답안 제출 정보를 확인해 주세요.")
        class_id = _safe_id(payload["class_id"], "학급 ID")
        game_id = _safe_id(payload["game_id"], "게임 ID")
        problem_id = _safe_id(payload["problem_id"], "문항 ID")
        request_id = payload["request_id"]
        if game_id not in GAME_MODES or not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,100}", request_id):
            raise self.Error("답안 요청 번호를 확인해 주세요.")
        student_id = actor["id"] if isinstance(actor, dict) else actor
        fingerprint = _fingerprint(payload["answer"])
        with self.connection() as db:
            self.role(db, student_id, "student")
            self._require_game_content_member(db, student_id, class_id)
            session = db.execute("SELECT * FROM game_content_sessions WHERE class_id=? AND game_id=? ORDER BY started_at DESC LIMIT 1",
                                 (class_id, game_id)).fetchone()
            if not session:
                raise self.Error("게임 세션이 없습니다.", 409)
            joined = db.execute("SELECT 1 FROM game_content_participants WHERE session_id=? AND student_id=?", (session["id"], student_id)).fetchone()
            if not joined:
                raise self.Error("게임 참여 권한이 없습니다.", 403)
            prior = db.execute("SELECT fingerprint,result_json FROM game_content_attempts WHERE session_id=? AND student_id=? AND request_id=?",
                               (session["id"], student_id, request_id)).fetchone()
            if prior:
                if prior["fingerprint"] != fingerprint:
                    raise self.Error("같은 요청 번호로 다른 답안을 제출할 수 없습니다.", 409)
                result = json.loads(prior["result_json"])
                result["idempotent_replay"] = True
                return result
            if session["status"] != "active":
                raise self.Error("게임이 종료되었습니다.", 409)
            content_set = db.execute("SELECT * FROM game_content_sets WHERE id=? AND class_id=?", (session["set_id"], class_id)).fetchone()
            items = json.loads(content_set["items_json"])
            item = next((row for row in items if row["source_problem_id"] == problem_id), None)
            if not item or item["question_type"] not in AUTOGRADED_TYPES:
                raise self.Error("이 세션에 포함된 문항이 아닙니다.", 403)
            config, answer = item["question_config"], payload["answer"]
            self._validate_game_content_answer(item["question_type"], answer, config)
            progress = db.execute("SELECT * FROM game_content_progress WHERE session_id=? AND student_id=? AND problem_id=?",
                                  (session["id"], student_id, problem_id)).fetchone()
            attempts = progress["attempts"] if progress else 0
            if progress and progress["solved"]:
                raise self.Error("이 문항은 이미 해결했습니다.", 409)
            if attempts >= MAX_ATTEMPTS:
                raise self.Error("이 문항의 재도전 횟수를 모두 사용했습니다.", 409)
            try:
                grade = auto_grade_answer(item["question_type"], config, answer, body="",
                                          student_id=student_id, assignment_id=session["id"],
                                          problem_id=problem_id, matching_id_secret=self.matching_id_secret())
            except QuestionValidationError as error:
                raise self.Error(str(error)) from None
            attempt_number = attempts + 1
            score = max(progress["score"] if progress else 0, int(grade["score"]))
            solved = bool(grade["is_correct"])
            team_contributed = bool(progress["team_contributed"] if progress else False)
            new_goal = session["goal_progress"]
            if session["game_id"] == "class-goal" and solved and not team_contributed:
                new_goal += 1
                team_contributed = True
            now = utc_now()
            goal_complete = session["game_id"] == "class-goal" and new_goal >= session["goal_target"]
            result = {"accepted": True, "is_correct": solved, "score": int(grade["score"]),
                      "student_score": score, "attempts_used": attempt_number, "attempt_limit": MAX_ATTEMPTS,
                      "next_question": solved or attempt_number >= MAX_ATTEMPTS,
                      "message": "정답입니다." if solved else "다시 생각해 보세요. 정답은 공개하지 않아요."}
            if session["game_id"] == "class-goal":
                result.update({"class_progress": new_goal, "goal_target": session["goal_target"], "goal_completed": goal_complete})
            attempt_id = self._new_game_content_id()
            db.execute("INSERT INTO game_content_attempts(id,session_id,set_id,class_id,student_id,problem_id,request_id,fingerprint,score,max_score,is_correct,attempt_number,result_json,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (attempt_id, session["id"], session["set_id"], class_id, student_id, problem_id,
                        request_id, fingerprint, int(grade["score"]), int(grade["max_score"]), int(solved),
                        attempt_number, json.dumps(result, ensure_ascii=False), now))
            db.execute("INSERT INTO game_content_progress(session_id,set_id,class_id,teacher_id,student_id,problem_id,question_type,subject,attempts,solved,score,max_score,team_contributed,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(session_id,student_id,problem_id) DO UPDATE SET attempts=excluded.attempts,solved=excluded.solved,score=excluded.score,max_score=excluded.max_score,team_contributed=excluded.team_contributed,updated_at=excluded.updated_at",
                       (session["id"], session["set_id"], class_id, session["teacher_id"], student_id,
                        problem_id, item["question_type"], item["subject"], attempt_number, int(solved), score,
                        int(grade["max_score"]), int(team_contributed), now))
            new_status = "completed" if goal_complete else session["status"]
            closed_at = now if goal_complete else None
            db.execute("UPDATE game_content_sessions SET goal_progress=?,status=?,closed_at=COALESCE(?,closed_at) WHERE id=?",
                       (new_goal, new_status, closed_at, session["id"]))
            return result

    def game_content_export_records(self, actor, class_id):
        teacher_id = _actor_id(actor)
        class_id = _safe_id(class_id, "학급 ID")
        with self.connection() as db:
            self.class_access(db, teacher_id, class_id, "game")
            attempts = db.execute(
                "SELECT a.id, a.session_id, a.set_id, a.class_id, a.student_id, a.problem_id, "
                "a.request_id, a.score, a.max_score, a.is_correct, a.attempt_number, a.created_at, "
                "s.game_id "
                "FROM game_content_attempts a "
                "JOIN game_content_sessions s ON a.session_id = s.id "
                "WHERE a.class_id=? ORDER BY a.created_at ASC",
                (class_id,)
            ).fetchall()
            progress = db.execute(
                "SELECT p.session_id, p.set_id, p.class_id, p.teacher_id, p.student_id, "
                "p.problem_id, p.question_type, p.subject, p.attempts, p.solved, p.score, "
                "p.max_score, p.team_contributed, p.updated_at, s.game_id "
                "FROM game_content_progress p "
                "JOIN game_content_sessions s ON p.session_id = s.id "
                "WHERE p.class_id=? ORDER BY p.updated_at ASC",
                (class_id,)
            ).fetchall()
            return {
                "class_id": class_id,
                "exported_at": utc_now(),
                "attempts": [dict(r) for r in attempts],
                "progress": [dict(r) for r in progress],
                "official_grade": False,
            }
