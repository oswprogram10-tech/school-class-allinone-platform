"""Authenticated essay workflows; the classroom/game bus stays independent."""
import copy
import base64
import csv
import hashlib
import hmac
import io
import json
import os
import secrets
import sqlite3
import time
import uuid
import zipfile
from contextlib import closing, contextmanager
from pathlib import Path
from datetime import datetime, timezone


# Explicit transfer allowlist. Authentication/session/key stores are intentionally
# absent; this is migration content, not a database clone.
MIGRATION_RECORD_RULES = (
    ("answers", "assignment_id", "assignment_ids"),
    ("answer_versions", "answer_id", "answer_ids"),
    ("grading_results", "answer_version_id", "version_ids"),
    ("grading_scores", "grading_id", "grading_ids"),
    ("feedback", "grading_id", "grading_ids"),
    ("essay_exceptions", "assignment_id", "assignment_ids"),
    ("essay_retake_options", "assignment_id", "assignment_ids"),
    ("essay_policies", "owner_id", "teacher_ids"),
    ("essay_privacy_requests", "class_id", "class_ids"),
    ("retention_policies", "class_id", "class_ids"),
    ("retention_deletion_logs", "class_id", "class_ids"),
    ("class_teacher_grants", "class_id", "class_ids"),
    ("student_processing_permissions", "class_id", "class_ids"),
    ("curriculum_releases", "owner_id", "teacher_ids"),
    ("standards", "release_id", "release_ids"),
    ("problem_learning_specs", "problem_id", "problem_ids"),
    ("observations", "class_id", "class_ids"),
    ("self_reflections", "assignment_id", "assignment_ids"),
    ("answer_revisions", "assignment_id", "assignment_ids"),
    ("game_activity_logs", "class_id", "class_ids"),
    ("lesson_templates", "created_by", "teacher_ids"),
    ("classroom_ai_promises", "class_id", "class_ids"),
    ("student_ai_acknowledgments", "class_id", "class_ids"),
    ("scaffold_usage_logs", "assignment_id", "assignment_ids"),
    ("student_support_profiles", "class_id", "class_ids"),
    ("teacher_voice_feedbacks", "assignment_id", "assignment_ids"),
    ("peer_review_pairs", "assignment_id", "assignment_ids"),
    ("peer_reviews", "assignment_id", "assignment_ids"),
    ("ai_virtual_deliberations", "assignment_id", "assignment_ids"),
    ("student_portfolios", "class_id", "class_ids"),
    ("school_record_drafts", "class_id", "class_ids"),
    ("local_evidence_records", "class_id", "class_ids"),
    ("general_tasks", "class_id", "class_ids"),
    ("general_task_records", "class_id", "class_ids"),
    ("announcements", "class_id", "class_ids"),
    ("announcement_reads", "class_id", "class_ids"),
    ("class_timers", "class_id", "class_ids"),
    ("focus_guides", "class_id", "class_ids"),
    ("class_boards", "class_id", "class_ids"),
    ("class_pickers", "class_id", "class_ids"),
    ("game_content_sets", "class_id", "class_ids"),
    ("game_content_sessions", "class_id", "class_ids"),
    ("game_content_participants", "session_id", "game_session_ids"),
    ("game_content_progress", "session_id", "game_session_ids"),
    ("game_content_attempts", "session_id", "game_session_ids"),
    ("inquiry_activities", "class_id", "class_ids"),
    ("inquiry_groups", "activity_id", "inquiry_activity_ids"),
    ("inquiry_group_members", "activity_id", "inquiry_activity_ids"),
    ("inquiry_shared_notes", "activity_id", "inquiry_activity_ids"),
    ("inquiry_group_reflections", "activity_id", "inquiry_activity_ids"),
    ("inquiry_exit_tickets", "activity_id", "inquiry_activity_ids"),
    ("inquiry_teacher_notes", "activity_id", "inquiry_activity_ids"),
    ("inquiry_group_history", "activity_id", "inquiry_activity_ids"),
    ("inquiry_personal_summaries", "activity_id", "inquiry_activity_ids"),
    ("inquiry_process_events", "activity_id", "inquiry_activity_ids"),
    # Inquiry file metadata is included, but binary file payloads are not.
    ("inquiry_files", "activity_id", "inquiry_activity_ids"),
    ("essay_library", "owner_id", "teacher_ids"),
    ("essay_ai_proposals", "owner_id", "teacher_ids"),
    ("essay_common_receipts", "owner_id", "teacher_ids"),
)

MIGRATION_SENSITIVE_FIELDS = frozenset({
    "password", "password_hash", "secret_hash", "encrypted_key", "api_key",
    "token", "token_hash", "session_token", "recovery_code", "private_key",
    "cookie", "join_code", "entry_code", "offline_key", "file_blob", "content_blob",
    "email", "ip", "ip_address", "user_agent", "authorization", "refresh_token",
})
MIGRATION_SENSITIVE_FRAGMENTS = (
    "password", "api_key", "secret", "credential", "cookie", "private_key",
    "access_token", "refresh_token", "session_token", "recovery_code", "join_code",
    "entry_code", "offline_key", "authorization", "email", "ip_address", "user_agent",
)


def _is_migration_sensitive_field(value):
    key = str(value).lower()
    return key in MIGRATION_SENSITIVE_FIELDS or any(fragment in key for fragment in MIGRATION_SENSITIVE_FRAGMENTS)

class EssayError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


try:
    from .essay_store import EssayStore, utc_now
    from .essay_features import EssayFeatureMixin
    from .essay_ai import EssayAIMixin
    from .essay_setup import EssaySetupMixin
    from .essay_foundation import EssayFoundationMixin
    from .essay_curriculum import EssayCurriculumMixin
    from .essay_stage2 import EssayStage2Mixin, STAGE2_SCHEMA_VERSION
    from .essay_stage3 import EssayStage3Mixin, STAGE3_SCHEMA_VERSION
    from .essay_stage4 import EssayStage4Mixin, STAGE4_SCHEMA_VERSION
    from .essay_tasks import EssayTasksMixin
    from .essay_toolkit import EssayToolkitMixin
    from .growth_timeline import GrowthTimelineLocalMixin
    from .essay_ai_authoring import EssayAIAuthoringMixin
    from .game_content_local import GameContentLocalMixin
    from .essay_questions import (
        QUESTION_TYPES, validate_question_config, auto_grade_answer,
        format_answer_body, QuestionValidationError,
        canonicalize_matching_pairs, project_matching_pairs_for_student
    )
    SCHEMA_VERSION = STAGE4_SCHEMA_VERSION
except ImportError:
    from essay_store import EssayStore, utc_now
    from essay_features import EssayFeatureMixin
    from essay_ai import EssayAIMixin
    from essay_setup import EssaySetupMixin
    from essay_foundation import EssayFoundationMixin
    from essay_curriculum import EssayCurriculumMixin
    from essay_stage2 import EssayStage2Mixin, STAGE2_SCHEMA_VERSION
    from essay_stage3 import EssayStage3Mixin, STAGE3_SCHEMA_VERSION
    from essay_stage4 import EssayStage4Mixin, STAGE4_SCHEMA_VERSION
    from essay_tasks import EssayTasksMixin
    from essay_toolkit import EssayToolkitMixin
    from growth_timeline import GrowthTimelineLocalMixin
    from essay_ai_authoring import EssayAIAuthoringMixin
    from game_content_local import GameContentLocalMixin
    from essay_questions import (
        QUESTION_TYPES, validate_question_config, auto_grade_answer,
        format_answer_body, QuestionValidationError,
        canonicalize_matching_pairs, project_matching_pairs_for_student
    )
    SCHEMA_VERSION = STAGE4_SCHEMA_VERSION


def ident():
    return uuid.uuid4().hex


def text(value, name, limit=10000, required=True):
    if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
        raise EssayError(f'{name}을(를) 확인해 주세요.')
    return value.strip()


def digest(secret, salt):
    return hashlib.pbkdf2_hmac('sha256', secret.encode(), salt.encode(), 210000).hex()


def date(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValueError()
        return parsed.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, AttributeError):
        raise EssayError('시간대가 포함된 날짜가 필요합니다.')


class _EssayCore(EssayStore):
    Error = EssayError
    def __init__(self, path):
        self.path = str(path)
        if Path(self.path).is_file():
            with closing(sqlite3.connect(self.path)) as db:
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='schema_meta'").fetchone():
                    version = db.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
                    if version and int(version[0]) > SCHEMA_VERSION:
                        raise EssayError('지원하지 않는 저장소 버전입니다. 서버를 업데이트해 주세요.',503)
                    if version and int(version[0]) < SCHEMA_VERSION:
                        self.upgrade_backup()
        super().__init__(path)
        with self.connection() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS essay_credentials (
                    user_id TEXT PRIMARY KEY REFERENCES users(id),
                    login TEXT NOT NULL UNIQUE, salt TEXT NOT NULL, secret_hash TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS essay_sessions (
                    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), expires REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS essay_snapshots (
                    assignment_id TEXT PRIMARY KEY REFERENCES assignments(id), data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS essay_exceptions (
                    assignment_id TEXT NOT NULL REFERENCES assignments(id),
                    student_id TEXT NOT NULL REFERENCES users(id), due_at TEXT, allow_resubmission INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY(assignment_id, student_id)
                );
                CREATE TABLE IF NOT EXISTS essay_auth_attempts (
                    login TEXT PRIMARY KEY, failures INTEGER NOT NULL, blocked_until REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS essay_receipts (
                    actor_id TEXT NOT NULL, request_id TEXT NOT NULL, fingerprint TEXT NOT NULL,
                    response TEXT NOT NULL, PRIMARY KEY(actor_id, request_id)
                );
                CREATE TABLE IF NOT EXISTS essay_problem_drafts (
                    actor_id TEXT NOT NULL REFERENCES users(id), draft_key TEXT NOT NULL,
                    document TEXT NOT NULL, updated_at TEXT NOT NULL, PRIMARY KEY(actor_id,draft_key)
                );
                CREATE TABLE IF NOT EXISTS essay_bundles (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, class_id TEXT NOT NULL REFERENCES classes(id),
                    teacher_id TEXT NOT NULL REFERENCES users(id), created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS essay_bundle_items (
                    bundle_id TEXT NOT NULL REFERENCES essay_bundles(id), assignment_id TEXT NOT NULL UNIQUE REFERENCES assignments(id),
                    position INTEGER NOT NULL, PRIMARY KEY(bundle_id,position)
                );
                CREATE TABLE IF NOT EXISTS essay_recovery (
                    user_id TEXT PRIMARY KEY REFERENCES users(id),salt TEXT NOT NULL,code_hash TEXT NOT NULL
                );
            ''')
            # Additive upgrade: no existing assessment or Google Sheets rows are replaced.
            if 'number' not in {r['name'] for r in db.execute('PRAGMA table_info(class_members)')}:
                db.execute("ALTER TABLE class_members ADD COLUMN number TEXT NOT NULL DEFAULT ''")
            if 'evaluation_mode' not in {r['name'] for r in db.execute('PRAGMA table_info(problems)')}:
                db.execute("ALTER TABLE problems ADD COLUMN evaluation_mode TEXT NOT NULL DEFAULT 'score'")
            if 'level' not in {r['name'] for r in db.execute('PRAGMA table_info(grading_results)')}:
                db.execute('ALTER TABLE grading_results ADD COLUMN level TEXT')
            for name,definition in [('show_hint',"INTEGER NOT NULL DEFAULT 1"),('teacher_memo',"TEXT NOT NULL DEFAULT ''"),('char_limit','INTEGER')]:
                if name not in {r['name'] for r in db.execute('PRAGMA table_info(problems)')}:
                    db.execute(f'ALTER TABLE problems ADD COLUMN {name} {definition}')
            db.execute("UPDATE schema_meta SET value='4' WHERE key='schema_version' AND CAST(value AS INTEGER)<4")
        self.initialize_features()

    def upgrade_backup(self):
        """Always snapshot the current pre-upgrade state, even after today's daily backup."""
        directory=Path(self.path).parent/'backups';directory.mkdir(exist_ok=True)
        target=directory/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'-before-schema'+str(SCHEMA_VERSION)+'-'+ident()+'.sqlite3')
        with closing(sqlite3.connect(self.path)) as source,closing(sqlite3.connect(target)) as destination:
            source.backup(destination)
            destination.execute('PRAGMA journal_mode=DELETE')  # backups stay single, self-contained files
        return str(target)

    def daily_backup(self):
        """A daily consistent SQLite copy, stored outside public mounts."""
        backup_dir = Path(self.path).parent / 'backups'
        backup_dir.mkdir(exist_ok=True)
        target = backup_dir / (datetime.now(timezone.utc).strftime('%Y-%m-%d') + '.sqlite3')
        if target.exists():
            return str(target)
        temporary = backup_dir / (ident() + '.partial')
        try:
            with closing(sqlite3.connect(self.path)) as source, closing(sqlite3.connect(str(temporary))) as destination:
                source.backup(destination)
                destination.execute('PRAGMA journal_mode=DELETE')  # backups stay single, self-contained files
            temporary.rename(target)
        finally:
            if temporary.exists():
                temporary.unlink()
        return str(target)

    def role(self, db, actor, role):
        row = db.execute("SELECT * FROM users WHERE id=? AND status='active'", (actor,)).fetchone()
        if not row or row['role'] != role:
            raise EssayError('접근 권한이 없습니다.', 403)
        return dict(row)

    def own_class(self, db, actor, class_id):
        self.role(db, actor, 'teacher')
        row = db.execute("SELECT * FROM classes WHERE id=? AND teacher_id=? AND status='active'", (class_id, actor)).fetchone()
        if not row:
            raise EssayError('담당 학급만 관리할 수 있습니다.', 403)
        return dict(row)

    def credential(self, db, user_id, login, secret):
        salt = secrets.token_hex(16)
        db.execute('INSERT INTO essay_credentials VALUES (?,?,?,?)', (user_id, login, salt, digest(secret, salt)))

    def register_teacher(self, payload):
        login = text(payload.get('login'), '로그인 ID', 80)
        name = text(payload.get('name'), '이름', 80)
        password = text(payload.get('password'), '비밀번호', 200)
        if len(password) < 12:
            raise EssayError('비밀번호는 12자 이상으로 설정해 주세요.')
        user_id = ident()
        recovery=secrets.token_urlsafe(24)
        with self.connection() as db:
            db.execute('INSERT INTO users(id,role,display_name,created_at) VALUES (?,\'teacher\',?,?)', (user_id, name, utc_now()))
            self.credential(db, user_id, login, password)
            salt=secrets.token_hex(16)
            db.execute('INSERT INTO essay_recovery VALUES (?,?,?)',(user_id,salt,digest(recovery,salt)))
            self._audit(db, user_id, 'register', 'user', user_id)
        return {'id': user_id, 'name': name,'recovery_code':recovery}

    def login(self, payload):
        login = text(payload.get('login'), '접속 정보', 80)
        secret = text(payload.get('password'), '비밀번호 또는 접속 코드', 200)
        # PBKDF2 is deliberately expensive; it must not hold SQLite's global writer lock.
        with self.read_connection() as db:
            attempt=db.execute('SELECT * FROM essay_auth_attempts WHERE login=?',(login,)).fetchone()
            if attempt and attempt['blocked_until']>time.time():raise EssayError('잠시 후 다시 시도해 주세요.',429)
            checked=db.execute("SELECT c.*,u.role,u.display_name FROM essay_credentials c JOIN users u ON u.id=c.user_id WHERE c.login=? AND u.status='active'",(login,)).fetchone()
        verified=bool(checked and hmac.compare_digest(digest(secret,checked['salt']),checked['secret_hash']))
        with self.connection() as db:
            attempt = db.execute('SELECT * FROM essay_auth_attempts WHERE login=?', (login,)).fetchone()
            if attempt and attempt['blocked_until'] > time.time():
                raise EssayError('잠시 후 다시 시도해 주세요.', 429)
            row = db.execute("SELECT c.*,u.role,u.display_name FROM essay_credentials c JOIN users u ON u.id=c.user_id WHERE c.login=? AND u.status='active'", (login,)).fetchone()
            # Revalidate atomically in case a password/code/status changed while hashing.
            valid = bool(verified and row and row['user_id']==checked['user_id'] and row['salt']==checked['salt'] and hmac.compare_digest(row['secret_hash'],checked['secret_hash']))
            if not valid:
                failures = (attempt['failures'] if attempt else 0) + 1
                db.execute('INSERT OR REPLACE INTO essay_auth_attempts VALUES (?,?,?)', (login, failures, time.time() + 300 if failures >= 5 else 0))
            else:
                db.execute('DELETE FROM essay_auth_attempts WHERE login=?', (login,))
                token = secrets.token_urlsafe(32)
                db.execute('DELETE FROM essay_sessions WHERE expires<?', (time.time(),))
                db.execute('INSERT INTO essay_sessions VALUES (?,?,?)', (hashlib.sha256(token.encode()).hexdigest(), row['user_id'], time.time() + 28800))
                result = {'id': row['user_id'], 'role': row['role'], 'name': row['display_name']}
        if not valid:
            raise EssayError('접속 정보가 일치하지 않습니다.', 401)
        return token, result

    @contextmanager
    def read_connection(self):
        with closing(sqlite3.connect(Path(self.path).absolute().as_uri()+'?mode=ro',uri=True,timeout=15)) as db:
            db.row_factory=sqlite3.Row
            yield db

    def authenticate(self, token):
        with self.read_connection() as db:
            row = db.execute("SELECT u.id,u.role,u.display_name AS name FROM essay_sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=? AND s.expires>? AND u.status='active'", (hashlib.sha256(token.encode()).hexdigest(), time.time())).fetchone()
            if not row:
                raise EssayError('로그인이 필요합니다.', 401)
            return dict(row)

    def logout(self, token):
        with self.connection() as db:
            db.execute('DELETE FROM essay_sessions WHERE token_hash=?', (hashlib.sha256(token.encode()).hexdigest(),))

    def classes(self, actor):
        with self.connection() as db:
            self.role(db, actor, 'teacher')
            return [dict(r) for r in db.execute("SELECT * FROM classes WHERE teacher_id=? AND status='active' ORDER BY created_at", (actor,))]

    def new_class(self, actor, payload):
        with self.connection() as db:
            self.role(db, actor, 'teacher')
        return self.create_class(ident(), text(payload.get('name'), '학급명', 100), actor,
                                 text(payload.get('grade',''), '학년', 30, False), text(payload.get('section',''), '반', 30, False))

    def update_class(self, actor, payload):
        class_id = text(payload.get('class_id'), '학급', 128)
        name = text(payload.get('name'), '학급명', 100)
        section = text(payload.get('section', ''), '반', 30, False)
        grade = text(payload.get('grade', ''), '학년', 30, False)
        with self.connection() as db:
            self.role(db, actor, 'teacher')
            row = db.execute("SELECT * FROM classes WHERE id=? AND teacher_id=? AND status='active'", (class_id, actor)).fetchone()
            if not row:
                raise EssayError('대표 교사만 학급 정보를 고칠 수 있습니다.', 403)
            current = dict(row)
            if grade not in ('', '1', '2', '3', '4', '5', '6') and grade != (current.get('grade') or ''):
                raise EssayError('학년을 확인해 주세요.', 400)
            wanted = {'name': name, 'grade': grade, 'section': section}
            before = {k: (current.get(k) or '') for k in wanted if (current.get(k) or '') != wanted[k]}
            if before:
                db.execute('UPDATE classes SET name=?, grade=?, section=? WHERE id=?', (name, grade, section, class_id))
                self._audit(db, actor, 'class_update', 'class', class_id,
                            {'before': before, 'after': {k: wanted[k] for k in before}})
        return {'id': class_id, 'name': name, 'grade': grade, 'section': section}

    def students(self, actor, class_id):
        with self.connection() as db:
            self.class_access(db, actor, class_id, roster=True)
            return [dict(r) for r in db.execute("SELECT u.id,u.display_name AS name,m.number,c.login FROM class_members m JOIN users u ON u.id=m.student_id LEFT JOIN essay_credentials c ON c.user_id=u.id WHERE m.class_id=? AND m.status='active' ORDER BY CAST(m.number AS INTEGER),u.display_name", (class_id,))]

    @staticmethod
    def _number_key(value):
        value = str(value or '').strip()
        return str(int(value)) if value.isascii() and value.isdigit() else value

    def _ensure_number_free(self, db, class_id, number, exclude_id=None):
        key = self._number_key(number)
        if not key:
            return
        for row in db.execute("SELECT student_id,number FROM class_members WHERE class_id=? AND status='active'", (class_id,)):
            if row['student_id'] != exclude_id and self._number_key(row['number']) == key:
                raise EssayError(f'같은 반에 {number.strip()}번 학생이 이미 있습니다. 다른 번호를 넣어 주세요.', 409)

    def student(self, actor, payload):
        class_id = payload.get('class_id')
        name = text(payload.get('name'), '학생 이름', 80)
        number = text(payload.get('number', ''), '번호', 30, False)
        with self.connection() as db:
            self.own_class(db, actor, class_id)
            student_id = payload.get('id')
            if student_id:
                member = db.execute('SELECT 1 FROM class_members WHERE class_id=? AND student_id=?', (class_id, student_id)).fetchone()
                if not member:
                    raise EssayError('담당 학생만 수정할 수 있습니다.', 403)
                current = db.execute('SELECT number FROM class_members WHERE class_id=? AND student_id=?', (class_id, student_id)).fetchone()
                if self._number_key(current['number']) != self._number_key(number):
                    self._ensure_number_free(db, class_id, number, student_id)
                db.execute('UPDATE users SET display_name=? WHERE id=?', (name, student_id))
                db.execute('UPDATE class_members SET number=? WHERE class_id=? AND student_id=?', (number, class_id, student_id))
                self._audit(db, actor, 'update_student', 'user', student_id)
                return {'id': student_id}
            self._ensure_number_free(db, class_id, number)
            student_id, code = ident(), secrets.token_urlsafe(12)
            login = 's-' + student_id[:16]
            db.execute("INSERT INTO users(id,role,display_name,created_at) VALUES (?,'student',?,?)", (student_id, name, utc_now()))
            db.execute('INSERT INTO class_members(class_id,student_id,joined_at,number) VALUES (?,?,?,?)', (class_id, student_id, utc_now(), number))
            self.credential(db, student_id, login, code)
            self._audit(db, actor, 'add_student', 'class', class_id, {'student_id': student_id})
            return {'id': student_id, 'login': login, 'code': code}

    def problem_data(self, db, problem_id):
        row = db.execute('SELECT * FROM problems WHERE id=?', (problem_id,)).fetchone()
        if not row:
            raise EssayError('문제를 찾을 수 없습니다.', 404)
        result = dict(row)
        result['rubrics'] = [dict(r) for r in db.execute('SELECT * FROM rubrics WHERE problem_id=? ORDER BY position', (problem_id,))]
        if 'question_config' in result and isinstance(result['question_config'], str):
            try:
                result['question_config'] = json.loads(result['question_config'] or '{}')
            except Exception:
                result['question_config'] = {}
        if not result.get('question_type'):
            result['question_type'] = 'essay'
        if not result.get('response_schema_version'):
            result['response_schema_version'] = 1
        return result

    def problems(self, actor):
        with self.connection() as db:
            self.role(db, actor, 'teacher')
            return [self.problem_data(db, r['id']) for r in db.execute("SELECT id FROM problems WHERE author_id=? AND status!='archived' ORDER BY created_at DESC", (actor,))]

    def problem(self, actor, payload):
        problem = payload.get('problem', {})
        rubrics = payload.get('rubrics', [])
        if not isinstance(problem, dict) or not isinstance(rubrics, list) or len(rubrics) > 30:
            raise EssayError('문제와 평가 기준을 확인해 주세요.')
        clean = {k: text(problem.get(k, ''), k, 20000 if k in {'body','model_answer','hint'} else 200, k in {'title','subject','body'}) for k in ['title','subject','body','grade','unit','model_answer','hint']}
        checked = []
        mode = problem.get('evaluation_mode','score')
        limit=problem.get('char_limit')
        if limit is not None and (type(limit) is not int or not 1<=limit<=50000):
            raise EssayError('글자 수 제한은 1~50000 또는 제한 없음으로 설정해 주세요.')
        if mode not in {'score','level','feedback'}:
            raise EssayError('평가 방식을 확인해 주세요.')

        question_type = problem.get('question_type', 'essay') or 'essay'
        if question_type not in QUESTION_TYPES:
            raise EssayError(f'지원하지 않는 문항 유형입니다: {question_type}')
        q_config = {}
        if question_type != 'essay':
            try:
                q_config = validate_question_config(question_type, problem.get('question_config'), clean['body'])
            except QuestionValidationError as err:
                raise EssayError(str(err))
            if not rubrics:
                checked = [{'id': ident(), 'label': '문항 배점', 'max_score': q_config.get('max_score', 5),
                            'description': '자동 채점', 'level_guide': {}, 'student_description': ''}]

        if question_type == 'essay' or rubrics:
            for r in rubrics:
                if not isinstance(r, dict) or type(r.get('max_score')) is not int or not 0 <= r['max_score'] <= 1000:
                    raise EssayError('배점은 0~1000의 정수여야 합니다.')
                guide=r.get('level_guide',{})
                if not isinstance(guide,dict) or any(not str(k).isdigit() or not 0<=int(k)<=r['max_score'] or not isinstance(v,str) or len(v)>2000 for k,v in guide.items()):
                    raise EssayError('수준별 기준을 확인해 주세요.')
                checked.append({'id': ident(), 'label': text(r.get('label'), '평가 요소', 200), 'max_score': r['max_score'],
                                'description': text(r.get('description',''), '평가 내용', 2000, False), 'level_guide': r.get('level_guide', {}),
                                'student_description':text(r.get('student_description',''),'학생용 기준',2000,False)})
        if len(json.dumps(checked, ensure_ascii=False)) > 40000:
            raise EssayError('평가 기준이 너무 깁니다.')
        with self.connection() as db:
            self.role(db, actor, 'teacher')
            problem_id = problem.get('id')
            if problem_id:
                old = self.problem_data(db, problem_id)
                if old['author_id'] != actor:
                    raise EssayError('작성한 문제만 수정할 수 있습니다.', 403)
                if 'learning' in old and payload.get('learning') is None:
                    raise EssayError('교육과정·학생용 기준 화면을 다시 불러온 뒤 수정해 주세요.',409)
                # Copy-on-write: assignments referencing the old problem keep their rubric IDs.
                clean['version'] = old['version'] + 1
                db.execute("UPDATE problems SET status='archived' WHERE id=?", (problem_id,))
            else:
                clean['version'] = 1
            clean['id'] = ident()
            now = utc_now()
            db.execute('INSERT INTO problems(id,title,grade,subject,unit,body,model_answer,hint,author_id,version,created_at,updated_at,question_type,question_config,response_schema_version) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (clean['id'],clean['title'],clean['grade'],clean['subject'],clean['unit'],clean['body'],clean['model_answer'],clean['hint'],actor,clean['version'],now,now,question_type,json.dumps(q_config, ensure_ascii=False),1))
            db.execute('UPDATE problems SET evaluation_mode=? WHERE id=?',(mode,clean['id']))
            db.execute('UPDATE problems SET show_hint=?,teacher_memo=?,char_limit=? WHERE id=?',(int(problem.get('show_hint',True) is True),text(problem.get('teacher_memo',''),'교사용 메모',10000,False),limit,clean['id']))
            for i,r in enumerate(checked):
                db.execute('INSERT INTO rubrics(id,problem_id,label,description,max_score,level_guide,position) VALUES (?,?,?,?,?,?,?)',
                           (r['id'],clean['id'],r['label'],r['description'],r['max_score'],json.dumps(r['level_guide'],ensure_ascii=False),i))
            self.save_learning_spec(db,actor,clean['id'],payload,checked)
            self._audit(db, actor, 'save_problem', 'problem', clean['id'], {'previous_id': problem_id})
            return self.problem_data(db, clean['id'])

    def assignment(self, actor, payload):
        starts, due = date(payload.get('starts_at')), date(payload.get('due_at'))
        if starts and due and starts >= due:
            raise EssayError('마감은 시작 시간 이후여야 합니다.')
        with self.connection() as db:
            problem = self.problem_data(db, payload.get('problem_id'))
            self.class_access(db, actor, payload.get('class_id'), 'assign', problem['subject'])
            if problem['author_id'] != actor:
                raise EssayError('작성한 문제만 배포할 수 있습니다.', 403)
            if not problem.get('rubrics') and problem.get('question_type', 'essay') == 'essay':
                raise EssayError('배포 전 평가 기준을 설정해 주세요.')
            if payload.get('draft') is not True:self.require_learning_review(db,problem)
            student_id = payload.get('student_id') or None
            if student_id and not db.execute("SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'", (payload['class_id'], student_id)).fetchone():
                raise EssayError('학급에 소속된 학생을 선택해 주세요.')
            assignment_id = ident()
            db.execute('INSERT INTO assignments(id,problem_id,class_id,student_id,starts_at,due_at,allow_late,created_at) VALUES (?,?,?,?,?,?,?,?)',
                       (assignment_id,problem['id'],payload['class_id'],student_id,starts,due,int(payload.get('allow_late') is True),utc_now()))
            db.execute('INSERT INTO essay_snapshots VALUES (?,?)', (assignment_id,json.dumps(problem,ensure_ascii=False)))
            if payload.get('draft') is True:
                db.execute("UPDATE assignments SET status='draft' WHERE id=?",(assignment_id,))
            self._audit(db, actor, 'publish', 'assignment', assignment_id)
            return {'id': assignment_id}

    def assigned(self, db, actor, assignment_id):
        self.role(db, actor, 'student')
        row = db.execute("SELECT a.* FROM assignments a JOIN class_members m ON m.class_id=a.class_id WHERE a.id=? AND a.status!='draft' AND m.student_id=? AND m.status='active' AND (a.student_id IS NULL OR a.student_id=?)", (assignment_id,actor,actor)).fetchone()
        if not row:
            raise EssayError('배정된 과제만 열람할 수 있습니다.', 403)
        return dict(row)

    def snapshot(self, db, assignment):
        snap = db.execute('SELECT data FROM essay_snapshots WHERE assignment_id=?', (assignment['id'],)).fetchone()
        res = json.loads(snap['data']) if snap else self.problem_data(db, assignment['problem_id'])
        if not res.get('question_type'):
            res['question_type'] = 'essay'
        if not res.get('response_schema_version'):
            res['response_schema_version'] = 1
        if 'question_config' in res and isinstance(res['question_config'], str):
            try:
                res['question_config'] = json.loads(res['question_config'] or '{}')
            except Exception:
                res['question_config'] = {}
        return res

    def assignments(self, actor):
        with self.connection() as db:
            user = db.execute('SELECT role FROM users WHERE id=?', (actor,)).fetchone()
            if user and user['role'] == 'teacher':
                rows = db.execute("SELECT a.*,c.name AS class_name,p.title FROM assignments a JOIN classes c ON c.id=a.class_id JOIN problems p ON p.id=a.problem_id WHERE c.status='active' ORDER BY a.created_at DESC")
            else:
                self.role(db, actor, 'student')
                rows = db.execute("SELECT a.*,p.title,an.submission_status,an.grading_status FROM assignments a JOIN class_members m ON m.class_id=a.class_id JOIN problems p ON p.id=a.problem_id LEFT JOIN answers an ON an.assignment_id=a.id AND an.student_id=? WHERE a.status!='draft' AND m.student_id=? AND m.status='active' AND (a.student_id IS NULL OR a.student_id=?) ORDER BY a.created_at DESC", (actor,actor,actor))
            result=[dict(r) for r in rows]
            if user and user['role']=='teacher':
                accessible=[]
                for item in result:
                    try:self.assignment_access(db,actor,item['id'])
                    except EssayError:continue
                    accessible.append(item)
                result=accessible
            for a in result:
                if a['status']=='draft':state='draft'
                elif a['status']=='ended':state='ended'
                elif a['status']=='closed' or (a['due_at'] and datetime.now(timezone.utc)>datetime.fromisoformat(a['due_at'])):state='closed'
                elif a['starts_at'] and datetime.now(timezone.utc)<datetime.fromisoformat(a['starts_at']):state='scheduled'
                else:state='active'
                a['state']=state
                bundle=db.execute('SELECT b.id,b.title,i.position FROM essay_bundle_items i JOIN essay_bundles b ON b.id=i.bundle_id WHERE i.assignment_id=?',(a['id'],)).fetchone()
                if bundle:a['bundle']=dict(bundle)
            return result

    def _migration_record_value(self, value):
        if isinstance(value, bytes):
            return None
        if isinstance(value, (str, int, float, bool)) or value is None:
            return value
        if isinstance(value, dict):
            return {str(key): clean for key, item in value.items()
                    if not _is_migration_sensitive_field(key)
                    and (clean := self._migration_record_value(item)) is not None}
        if isinstance(value, (list, tuple)):
            return [clean for item in value
                    if (clean := self._migration_record_value(item)) is not None]
        return str(value)

    def _export_migration_records(self, db, *, class_id, students, problems, assignments, record_limit=3000):
        tables = {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()}
        scopes = {
            "class_ids": {class_id},
            "teacher_ids": {row["teacher_id"] for row in db.execute(
                "SELECT teacher_id FROM classes WHERE id=?", (class_id,)).fetchall()},
            "student_ids": {row["source_id"] for row in students},
            "problem_ids": {row["source_id"] for row in problems},
            "assignment_ids": {row["source_id"] for row in assignments},
            "answer_ids": set(), "version_ids": set(), "grading_ids": set(),
            "release_ids": set(), "game_session_ids": set(), "inquiry_activity_ids": set(),
        }
        primary_keys = {
            "answers": "id", "answer_versions": "id", "grading_results": "id",
            "curriculum_releases": "id", "game_content_sessions": "id",
            "inquiry_activities": "id", "inquiry_groups": "id",
        }
        output = {}
        total_rows = 0
        ids = set().union(*scopes.values())
        for table, field, scope_key in MIGRATION_RECORD_RULES:
            requested = sorted(scopes.get(scope_key, set()))
            if table not in tables or not requested:
                continue
            columns = {row[1] for row in db.execute(f'PRAGMA table_info("{table}")').fetchall()}
            if field not in columns:
                continue
            ordering = " ORDER BY rowid" if table == "grading_results" else ""
            rows = db.execute(
                f'SELECT * FROM "{table}" WHERE "{field}" IN ({",".join("?" for _ in requested)}){ordering} LIMIT {record_limit + 1}',
                requested,
            ).fetchall()
            if len(rows) > record_limit:
                raise EssayError('이관 자료가 허용 건수를 넘습니다. 범위를 나누어 진행해 주세요.', 413)
            clean_rows = []
            for raw in rows:
                item = {}
                for key in raw.keys():
                    if _is_migration_sensitive_field(key):
                        continue
                    raw_value = raw[key]
                    if isinstance(raw_value, str) and key.lower() in {
                            "details", "document", "rules_json", "items_json", "result_json",
                            "input_json", "output_json", "grounding_evidence_json", "stages",
                            "cards_json", "checklist_json", "mission_progress_json", "key_points"}:
                        try:
                            raw_value = json.loads(raw_value)
                        except (TypeError, ValueError):
                            pass
                    clean = self._migration_record_value(raw_value)
                    if clean is not None:
                        item[key] = clean
                if table == "inquiry_files":
                    # Metadata is useful for provenance; binaries are intentionally
                    # out of scope for this migration allowlist.
                    item["binary_payload_transferred"] = False
                if table == "inquiry_activities":
                    item.pop("entry_code", None)
                    item["status"] = "finished"
                    item["code_active"] = 0
                if table == "game_content_sessions":
                    item["status"] = "stopped"
                    item.pop("room_code", None)
                if table == "class_timers":
                    item["running"] = False
                key = primary_keys.get(table)
                source_id = str(item.get(key)) if key and item.get(key) is not None else None
                if not source_id:
                    canonical_row = json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
                    source_id = hashlib.sha256(canonical_row.encode("utf-8")).hexdigest()
                item["source_id"] = source_id
                clean_rows.append(item)
                if key and item.get(key):
                    scopes.setdefault({
                        "answers": "answer_ids", "answer_versions": "version_ids",
                        "grading_results": "grading_ids", "curriculum_releases": "release_ids",
                        "game_content_sessions": "game_session_ids", "inquiry_activities": "inquiry_activity_ids",
                    }.get(table, ""), set()).add(str(item[key]))
                if source_id:
                    ids.add(source_id)
            if clean_rows:
                output[table] = clean_rows
                total_rows += len(clean_rows)
                if total_rows > record_limit:
                    raise EssayError('이관 자료가 허용 건수를 넘습니다. 범위를 나누어 진행해 주세요.', 413)

        # Preserve the original assignment-level resubmission policy as an
        # archival record. Online assignments are imported as drafts and do
        # not inherit this permission automatically.
        resubmission_rows = [
            {"source_id": str(row["source_id"]), "assignment_id": str(row["source_id"]),
             "allow_resubmission": bool(row.get("allow_resubmission", False)), "scope": "assignment"}
            for row in assignments if row.get("source_id")
        ]
        if resubmission_rows:
            output["assignment_resubmission_policies"] = resubmission_rows
            total_rows += len(resubmission_rows)
            if total_rows > record_limit:
                raise EssayError('이관 자료가 허용 건수를 넘습니다. 범위를 나누어 진행해 주세요.', 413)

        # Historical audit events are kept as imported history, never replayed as
        # trusted online audit entries. Authentication/session events are excluded.
        if "audit_logs" in tables and ids:
            targets = sorted(ids)
            rows = db.execute(
                f'SELECT * FROM audit_logs WHERE target_id IN ({",".join("?" for _ in targets)}) LIMIT {record_limit + 1}',
                targets,
            ).fetchall()
            if len(rows) > record_limit:
                raise EssayError('보안 감사 기록이 허용 건수를 넘습니다. 범위를 나누어 진행해 주세요.', 413)
            audit_rows = []
            for raw in rows:
                item = {}
                for key in raw.keys():
                    raw_value = raw[key]
                    if _is_migration_sensitive_field(key) or isinstance(raw_value, bytes):
                        continue
                    if key.lower() == "details" and isinstance(raw_value, str):
                        try:
                            raw_value = json.loads(raw_value)
                        except (TypeError, ValueError):
                            pass
                    clean = self._migration_record_value(raw_value)
                    if clean is not None:
                        item[key] = clean
                action = str(item.get("action", "")).lower()
                if any(term in action for term in ("login", "logout", "session", "credential", "recovery")):
                    continue
                item["source_id"] = str(item.get("id", ""))
                audit_rows.append(item)
            if audit_rows:
                output["audit_logs"] = audit_rows
                total_rows += len(audit_rows)

        # Votes live in a separate SQLite file. Read only the explicitly selected
        # class, omit the reusable join code, and preserve only aggregate choices.
        vote_path = Path(os.environ.get("VOTE_DB_PATH") or Path(self.path).parent / "vote.sqlite3")
        if vote_path.is_file():
            uri = vote_path.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=5)) as vote_db:
                vote_db.row_factory = sqlite3.Row
                vote_tables = {row[0] for row in vote_db.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                if {"polls", "poll_options"}.issubset(vote_tables):
                    polls = vote_db.execute("SELECT * FROM polls WHERE class_id=? LIMIT 501", (class_id,)).fetchall()
                    if len(polls) > 500:
                        raise EssayError('투표가 500개를 넘습니다. 이관 범위를 줄여 주세요.', 413)
                    vote_rows = []
                    poll_ids = []
                    for poll in polls:
                        poll_ids.append(poll["id"])
                        doc = {key: self._migration_record_value(poll[key]) for key in poll.keys()
                               if key not in {"join_code", "created_by"} and not _is_migration_sensitive_field(key)}
                        doc["source_id"] = str(poll["id"])
                        doc["options"] = [{key: self._migration_record_value(option[key]) for key in option.keys()
                                           if key != "poll_id"}
                                          for option in vote_db.execute(
                                              "SELECT * FROM poll_options WHERE poll_id=? ORDER BY display_order,id", (poll["id"],))]
                        doc["status"] = "closed"
                        vote_rows.append(doc)
                    if vote_rows:
                        output["votes"] = vote_rows
                        total_rows += len(vote_rows)
        if total_rows > record_limit:
            raise EssayError('이관 자료가 허용 건수를 넘습니다. 범위를 나누어 진행해 주세요.', 413)
        return output, total_rows

    def _export_migration_game_packages(self):
        """Package teacher-installed games without copying runtime state or secrets."""
        module_root = Path(__file__).resolve().parent / "installed_modules"
        if not module_root.is_dir():
            return []
        packages = []
        total_bytes = 0
        blocked_names = {".npmrc", ".netrc", "credentials.json", "service-account.json",
                         "id_rsa", "id_ed25519"}
        excluded_dirs = {".git", "__pycache__", ".cache", "data", "backups"}
        for module_dir in sorted(module_root.iterdir(), key=lambda item: item.name.casefold()):
            if not module_dir.is_dir() or module_dir.is_symlink():
                continue
            manifest_path = module_dir / "manifest.json"
            if not manifest_path.is_file() or manifest_path.is_symlink():
                continue
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, ValueError) as error:
                raise EssayError(f"게임 모듈 {module_dir.name}의 manifest.json을 읽을 수 없습니다.", 400) from error
            runtime = manifest.get("runtime") if isinstance(manifest, dict) else None
            if not isinstance(runtime, dict) or runtime.get("type") not in {
                    "static", "server", "container", "node_server", "python_server"}:
                raise EssayError(f"게임 모듈 {module_dir.name}의 실행 유형을 확인해 주세요.", 400)
            stream = io.BytesIO()
            with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                for path in sorted(module_dir.rglob("*"), key=lambda item: item.as_posix().casefold()):
                    if path.is_symlink() or not path.is_file():
                        continue
                    relative = path.relative_to(module_dir)
                    if any(part in excluded_dirs or part.startswith(".env") for part in relative.parts):
                        continue
                    if path.name.lower() in blocked_names or path.suffix.lower() in {".sqlite", ".sqlite3", ".db"}:
                        raise EssayError(f"게임 모듈 {module_dir.name}에 비밀 설정 또는 데이터베이스 파일이 있어 내보낼 수 없습니다.", 400)
                    info = zipfile.ZipInfo(relative.as_posix(), date_time=(2020, 1, 1, 0, 0, 0))
                    info.compress_type = zipfile.ZIP_DEFLATED
                    archive.writestr(info, path.read_bytes())
            package_bytes = stream.getvalue()
            if len(package_bytes) > 3 * 1024 * 1024:
                raise EssayError(f"게임 모듈 {module_dir.name}의 패키지가 3MB를 넘어 이관할 수 없습니다.", 413)
            total_bytes += len(package_bytes)
            if total_bytes > 5 * 1024 * 1024:
                raise EssayError("게임 모듈 패키지 전체가 5MB를 넘습니다. 모듈을 나누어 이관해 주세요.", 413)
            packages.append({
                "source_id": str(manifest.get("id") or module_dir.name),
                "title": str(manifest.get("name") or module_dir.name)[:120],
                "version": str(manifest.get("version") or "")[:64],
                "runtime_type": str(runtime.get("type")),
                "package_base64": base64.b64encode(package_bytes).decode("ascii"),
            })
            if len(packages) > 20:
                raise EssayError("이관 가능한 게임 모듈은 한 번에 20개까지입니다.", 413)
        return packages

    def export_migration_package(self, actor, payload):
        """Build an explicitly confirmed, allowlisted local-to-online bundle."""
        if payload.get('confirmed') is not True:
            raise EssayError('학생 명부가 포함될 수 있음을 확인한 뒤 내보내 주세요.', 400)
        class_id = text(payload.get('class_id'), '학급', 128)
        with self.connection() as db:
            self.class_access(db, actor, class_id, 'export', roster=True)
            room = db.execute("SELECT id,name,grade,section,created_at FROM classes WHERE id=? AND teacher_id=? AND status='active'",
                              (class_id, actor)).fetchone()
            if not room:
                raise EssayError('담당 중인 활성 학급만 내보낼 수 있습니다.', 403)
            students = [dict(row) for row in db.execute(
                "SELECT u.id AS source_id,u.display_name AS name,m.number FROM class_members m "
                "JOIN users u ON u.id=m.student_id WHERE m.class_id=? AND m.status='active' "
                "AND u.role='student' AND u.status='active' ORDER BY CAST(m.number AS INTEGER),u.display_name",
                (class_id,))]
            assignments = [dict(row) for row in db.execute(
                "SELECT a.id AS source_id,a.problem_id AS problem_source_id,a.student_id AS student_source_id,"
                "a.starts_at,a.due_at,a.allow_late,a.allow_resubmission,a.status,a.created_at "
                "FROM assignments a WHERE a.class_id=? AND a.status!='archived' ORDER BY a.created_at,a.id",
                (class_id,))]
            if len(students) > 200 or len(assignments) > 200:
                raise EssayError('학급별 이관 한도를 넘었습니다. 학생 또는 과제 범위를 줄여 주세요.', 413)
            problem_ids = {row['problem_source_id'] for row in assignments}
            # Include the teacher's active question bank as well as items currently
            # used by this class, so the online copy is useful immediately.
            problem_ids.update(row['id'] for row in db.execute(
                "SELECT id FROM problems WHERE author_id=? AND status!='archived'", (actor,)))
            problems = []
            omitted_problem_attachments = 0
            for problem_id in sorted(problem_ids):
                try:
                    source = self.problem_data(db, problem_id)
                except EssayError:
                    continue
                if source.get('author_id') != actor:
                    continue
                rubrics = []
                for rubric in source.get('rubrics', []):
                    guide = rubric.get('level_guide', {})
                    if isinstance(guide, str):
                        try:
                            guide = json.loads(guide or '{}')
                        except (TypeError, ValueError):
                            guide = {}
                    rubrics.append({key: (guide if key == 'level_guide' else rubric.get(key)) for key in (
                        'label', 'description', 'max_score', 'level_guide', 'student_description')})
                problems.append({
                    'source_id': source['id'],
                    'problem': {key: source.get(key) for key in (
                        'title', 'grade', 'subject', 'unit', 'body', 'model_answer', 'hint',
                        'evaluation_mode', 'show_hint', 'teacher_memo', 'char_limit',
                        'question_type', 'question_config', 'response_schema_version')},
                    'rubrics': rubrics,
                })
                try:
                    omitted_problem_attachments += db.execute(
                        'SELECT COUNT(*) FROM essay_attachments WHERE problem_id=?', (problem_id,)).fetchone()[0]
                except sqlite3.OperationalError:
                    pass
            exported_problem_ids = {problem['source_id'] for problem in problems}
            exported_student_ids = {student['source_id'] for student in students}
            assignments = [row for row in assignments
                           if row['problem_source_id'] in exported_problem_ids
                           and (row['student_source_id'] is None or row['student_source_id'] in exported_student_ids)]
            if len(problems) > 100:
                raise EssayError('이관할 문제가 100개를 넘습니다. 문제은행을 정리한 뒤 다시 내보내 주세요.', 413)
            records, record_count = self._export_migration_records(
                db, class_id=class_id, students=students, problems=problems, assignments=assignments)
        game_packages = self._export_migration_game_packages()

        # This is a scoped transfer, not a database clone: allowlisted student
        # work is explicit in records; binary attachments remain excluded.
        return {
            'format': 'think-grow-local-migration/v2',
            'created_at': utc_now(),
            'source': {'application': '생각쑥쑥', 'class': dict(room)},
            'students': students,
            'problems': problems,
            'assignments': assignments,
            'records': records,
            'game_packages': game_packages,
            'excluded': {
                'accounts_credentials_sessions_recovery_codes': True,
                'answer_and_question_attachment_files': True,
                'ai_provider_keys_and_private_settings': True,
                'live_access_codes_and_runtime_sessions': True,
                'inquiry_uploaded_binary_files': True,
                'game_runtime_data_and_credentials': True,
                'problem_attachment_count_not_transferred': omitted_problem_attachments,
            },
            'record_count': record_count,
            'import_policy': {
                'problems': 'new_teacher_owned_drafts',
                'assignments': 'new_private_drafts',
                'students': 'must_be_mapped_to_existing_online_class_members',
                'records': 'private_migration_archive_pending_online_relink_or_review',
                'source_files_are_never_modified': True,
            },
        }

    def latest(self, db, answer):
        if not answer:
            return None
        version = db.execute('SELECT * FROM answer_versions WHERE answer_id=? AND version=?', (answer['id'],answer['current_version'])).fetchone()
        if not version:
            return None
        ver_dict = dict(version)
        if 'structured_answer' in ver_dict and isinstance(ver_dict['structured_answer'], str):
            try:
                ver_dict['structured_answer'] = json.loads(ver_dict['structured_answer'] or '{}')
            except Exception:
                ver_dict['structured_answer'] = {}
        elif 'structured_answer' not in ver_dict or ver_dict['structured_answer'] is None:
            ver_dict['structured_answer'] = {}
        try:
            media_rows = db.execute(
                '''SELECT m.id, m.media_type, m.file_name, m.mime_type, m.byte_size, m.metadata_json, m.created_at
                   FROM answer_media m
                   JOIN answer_version_media vm ON vm.media_id = m.id
                   WHERE vm.version_id = ?
                   ORDER BY m.created_at ASC''',
                (ver_dict['id'],)
            ).fetchall()
            ver_dict['media'] = [
                {
                    'id': r['id'],
                    'media_type': r['media_type'],
                    'file_name': r['file_name'],
                    'mime_type': r['mime_type'],
                    'byte_size': r['byte_size'],
                    'metadata': json.loads(r['metadata_json'] or '{}'),
                    'created_at': r['created_at']
                }
                for r in media_rows
            ]
        except Exception:
            pass
        return ver_dict

    def detail(self, actor, assignment_id):
        with self.connection() as db:
            assignment = self.assigned(db, actor, assignment_id)
            problem = self.snapshot(db, assignment)
            raw_cfg = copy.deepcopy(problem.get('question_config') or {})
            if isinstance(raw_cfg, str):
                try:
                    raw_cfg = json.loads(raw_cfg)
                except Exception:
                    raw_cfg = {}
            for key in ['model_answer','author_id','teacher_memo']:
                problem.pop(key, None)
            if not problem.get('show_hint',True):problem['hint']=''
            problem=self.student_problem(problem, actor, assignment_id)
            answer_row = db.execute('SELECT * FROM answers WHERE assignment_id=? AND student_id=?', (assignment_id,actor)).fetchone()
            answer = dict(answer_row) if answer_row else None
            version = self.latest(db, answer)
            if version and raw_cfg and problem.get('question_type') == 'matching':
                v_struct = version.get('structured_answer')
                if isinstance(v_struct, dict) and 'pairs' in v_struct:
                    version = copy.deepcopy(version)
                    version['structured_answer']['pairs'] = project_matching_pairs_for_student(
                        v_struct.get('pairs'),
                        raw_cfg,
                        student_id=actor,
                        assignment_id=assignment_id,
                        problem_id=str(problem.get('id', '')),
                        id_secret=self.matching_id_secret(),
                    )
            result = None
            if version:
                # Only the newest grading revision counts; a corrected draft hides the previous publication.
                grade = db.execute('SELECT * FROM grading_results WHERE answer_version_id=? ORDER BY rowid DESC LIMIT 1', (version['id'],)).fetchone()
                if grade and grade['confirmed']:
                    f = db.execute('SELECT body,public FROM feedback WHERE grading_id=?', (grade['id'],)).fetchone()
                    if f and f['public']:
                        result = {'total_score': grade['total_score'], 'level':grade['level'], 'feedback': f['body'], 'scores': {r['rubric_id']:r['score'] for r in db.execute('SELECT * FROM grading_scores WHERE grading_id=?',(grade['id'],))}}
            history = [dict(r) for r in db.execute('SELECT version,body,saved_at,submitted_at FROM answer_versions WHERE answer_id=? AND submitted_at IS NOT NULL ORDER BY version', (answer['id'],))] if answer else []
            for h in history:
                v=db.execute('SELECT id FROM answer_versions WHERE answer_id=? AND version=?',(answer['id'],h['version'])).fetchone()
                h['result']=self.public_result(db,v['id'])
            exception = db.execute('SELECT * FROM essay_exceptions WHERE assignment_id=? AND student_id=?', (assignment_id,actor)).fetchone()
            if exception:
                assignment['due_at'] = exception['due_at'] or assignment['due_at']
                assignment['allow_resubmission'] = exception['allow_resubmission']
            assignment['deadline_extended'] = bool(exception and exception['due_at'] and datetime.now(timezone.utc)<datetime.fromisoformat(exception['due_at']))
            bundle=db.execute('SELECT bundle_id FROM essay_bundle_items WHERE assignment_id=?',(assignment_id,)).fetchone()
            navigation=[dict(r) for r in db.execute('SELECT assignment_id,position FROM essay_bundle_items WHERE bundle_id=? ORDER BY position',(bundle['bundle_id'],))] if bundle else [{'assignment_id':assignment_id,'position':0}]
            reflection_data = None
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='self_reflections'").fetchone():
                refl = db.execute(
                    'SELECT understanding, note, created_at FROM self_reflections WHERE assignment_id=? AND student_id=? ORDER BY created_at DESC, rowid DESC LIMIT 1',
                    (assignment_id, actor)
                ).fetchone()
                if refl:
                    reflection_data = dict(refl)
            return {'assignment':assignment,'problem':problem,'answer':answer,'version':version,'result':result,'history':history,'navigation':navigation,'reflection':reflection_data}

    def save(self, actor, payload):
        text(payload.get('body',''), '답안', 50000, False)
        body = payload.get('body','')
        structured_answer = payload.get('structured_answer')
        if structured_answer is not None and not isinstance(structured_answer, dict):
            raise EssayError('구조화 답안 형식이 올바르지 않습니다.')
        submit = payload.get('submit') is True
        with self.connection() as db:
            assignment = self.assigned(db, actor, payload.get('assignment_id'))
            problem = self.snapshot(db, assignment)
            q_type = problem.get('question_type', 'essay') or 'essay'
            q_config = problem.get('question_config') or {}
            if isinstance(q_config, str):
                try:
                    q_config = json.loads(q_config)
                except Exception:
                    q_config = {}

            if q_type == 'matching' and isinstance(structured_answer, dict):
                structured_answer = copy.deepcopy(structured_answer)
                try:
                    structured_answer['pairs'] = canonicalize_matching_pairs(
                        structured_answer.get('pairs'),
                        q_config,
                        student_id=actor,
                        assignment_id=payload.get('assignment_id'),
                        problem_id=str(problem.get('id', '')),
                        id_secret=self.matching_id_secret(),
                    )
                except QuestionValidationError as err:
                    raise EssayError(str(err), 400)

            if not body and structured_answer and q_type != 'essay':
                body = format_answer_body(q_type, q_config, structured_answer,
                                          matching_id_secret=self.matching_id_secret())

            if submit and not body and not structured_answer:
                raise EssayError('답안을 작성해 주세요.')

            if problem.get('char_limit') and len(body) > problem['char_limit']:
                raise EssayError('문제에 설정된 글자 수 제한을 초과했습니다.')
            media_ids = sorted(set(payload.get('media_ids', [])))
            self.validate_answer_media(db, actor, assignment['id'], media_ids)
            request_id = payload.get('request_id')
            fingerprint = hashlib.sha256(json.dumps({k: payload.get(k) for k in ['assignment_id','body','expected_version','submit','structured_answer','media_ids'] if k in payload}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            if request_id is not None:
                text(request_id, '저장 요청 ID', 100)
                receipt = db.execute('SELECT * FROM essay_receipts WHERE actor_id=? AND request_id=?', (actor, request_id)).fetchone()
                if receipt:
                    if receipt['fingerprint'] != fingerprint:
                        raise EssayError('동일 요청 ID의 내용이 달라졌습니다.', 409)
                    return json.loads(receipt['response'])
            existing = db.execute('SELECT * FROM answers WHERE assignment_id=? AND student_id=?', (assignment['id'], actor)).fetchone()
            existing = dict(existing) if existing else None
            latest = self.latest(db, existing)
            if existing and existing['submission_status'] in {'submitted', 'resubmission_complete'}:
                linked_media = {r['media_id'] for r in db.execute('SELECT media_id FROM answer_version_media WHERE version_id=?', (latest['id'],))} if latest else set()
                if submit and latest and latest.get('body') == body and latest.get('structured_answer', {}) == (structured_answer or {}) and linked_media == set(media_ids):
                    return {'answer_id': existing['id'], 'version': existing['current_version'], 'status': existing['submission_status'], 'saved_at': latest['saved_at']}
                raise EssayError('제출된 답안은 수정할 수 없습니다.', 409)
            ex = db.execute('SELECT * FROM essay_exceptions WHERE assignment_id=? AND student_id=?', (assignment['id'], actor)).fetchone()
            due = ex['due_at'] if ex and ex['due_at'] else assignment['due_at']
            now = datetime.now(timezone.utc)
            if assignment['status'] not in {'published', 'closed'} or (assignment['starts_at'] and now < datetime.fromisoformat(assignment['starts_at'])):
                raise EssayError('아직 제출 기간이 아닙니다.', 409)
            if assignment['status'] == 'closed' and not (ex and ex['due_at'] and now < datetime.fromisoformat(ex['due_at'])):
                raise EssayError('마감된 과제입니다.', 409)
            if due and now > datetime.fromisoformat(due) and not assignment['allow_late']:
                raise EssayError('마감된 과제입니다. 선생님께 기한 연장을 요청해 주세요.', 409)
            current = existing['current_version'] if existing else 0
            if type(payload.get('expected_version')) is not int or payload['expected_version'] != current:
                raise EssayError('다른 창에서 답안이 변경되었습니다. 새로 열어 확인해 주세요.', 409)
            answer_id = existing['id'] if existing else ident()
            if not existing:
                db.execute('INSERT INTO answers(id,assignment_id,student_id) VALUES (?,?,?)', (answer_id, assignment['id'], actor))
            version, stamp = current + 1, utc_now()
            version_id = ident()
            struct_str = json.dumps(structured_answer or {}, ensure_ascii=False)
            db.execute('INSERT INTO answer_versions(id,answer_id,version,body,saved_at,submitted_at,structured_answer) VALUES (?,?,?,?,?,?,?)', (version_id, answer_id, version, body, stamp, stamp if submit else None, struct_str))
            self.link_version_media(db, version_id, media_ids, student_id=actor, assignment_id=assignment['id'])
            status = ('resubmission_complete' if existing and existing['submitted_at'] else 'submitted') if submit else 'draft'
            db.execute("UPDATE answers SET current_version=?,submission_status=?,grading_status='ungraded',submitted_at=COALESCE(?,submitted_at) WHERE id=?", (version, status, stamp if submit else None, answer_id))
            if submit:
                if q_type != 'essay':
                    auto_res = auto_grade_answer(
                        q_type, q_config, structured_answer or {}, body,
                        student_id=actor, assignment_id=payload.get('assignment_id'), problem_id=str(problem.get('id', '')),
                        allow_canonical_matching_ids=True,
                        matching_id_secret=self.matching_id_secret(),
                    )
                    grade_id = ident()
                    db.execute(
                        'INSERT INTO grading_results(id, answer_version_id, grader_id, confirmed, total_score, created_at, updated_at, auto_graded, grading_details) VALUES (?,?,?,?,?,?,?,?,?)',
                        (grade_id, version_id, None, 0, auto_res.get('score', 0), stamp, stamp, 1, json.dumps(auto_res.get('details', {}), ensure_ascii=False))
                    )
                    rubrics = problem.get('rubrics', [])
                    if rubrics:
                        r_id = rubrics[0]['id']
                        db.execute('INSERT INTO grading_scores(grading_id, rubric_id, score) VALUES (?,?,?)', (grade_id, r_id, auto_res.get('score', 0)))
                    db.execute('INSERT INTO feedback(id, grading_id, body, public, created_at, updated_at) VALUES (?,?,?,0,?,?)',
                               (ident(), grade_id, auto_res.get('feedback', ''), stamp, stamp))
                    db.execute("UPDATE answers SET grading_status='grading' WHERE id=?", (answer_id,))
                self._audit(db, actor, 'submit', 'answer', answer_id, {'version': version})
            response = {'answer_id': answer_id, 'version': version, 'status': status, 'saved_at': stamp}
            if request_id:
                db.execute('INSERT INTO essay_receipts VALUES (?,?,?,?)', (actor, request_id, fingerprint, json.dumps(response)))
            return response

    def submissions(self, actor, assignment_id):
        with self.connection() as db:
            row = db.execute('SELECT * FROM assignments WHERE id=?', (assignment_id,)).fetchone()
            if not row:
                raise EssayError('과제를 찾을 수 없습니다.', 404)
            assignment = dict(row)
            self.assignment_access(db, actor, assignment_id)
            rows = db.execute("SELECT u.id AS student_id,u.display_name AS name,m.number,a.* FROM class_members m JOIN users u ON u.id=m.student_id LEFT JOIN answers a ON a.student_id=u.id AND a.assignment_id=? WHERE m.class_id=? AND m.status='active' AND (? IS NULL OR u.id=?) ORDER BY CAST(m.number AS INTEGER),u.display_name", (assignment_id, assignment['class_id'], assignment['student_id'], assignment['student_id']))
            result = []
            for row in rows:
                item = dict(row)
                item['version'] = self.latest(db, item) if item['id'] else None
                item['grade'] = None
                if item['version']:
                    grade = db.execute('SELECT * FROM grading_results WHERE answer_version_id=? ORDER BY rowid DESC LIMIT 1', (item['version']['id'],)).fetchone()
                    if grade:
                        item['grade'] = dict(grade)
                        if 'grading_details' in item['grade'] and isinstance(item['grade']['grading_details'], str):
                            try:
                                item['grade']['grading_details'] = json.loads(item['grade']['grading_details'] or '{}')
                            except Exception:
                                item['grade']['grading_details'] = {}
                        f = db.execute('SELECT * FROM feedback WHERE grading_id=?', (grade['id'],)).fetchone()
                        item['grade']['feedback'] = f['body'] if f else ''
                        item['grade']['public'] = bool(f['public']) if f else False
                        item['grade']['scores'] = {r['rubric_id']: r['score'] for r in db.execute('SELECT * FROM grading_scores WHERE grading_id=?', (grade['id'],))}
                result.append(item)
            return {'assignment': assignment, 'problem': self.snapshot(db, assignment), 'students': result}

    def grade(self, actor, payload):
        scores=payload.get('scores',{})
        if not isinstance(scores,dict):
            raise EssayError('항목별 점수를 확인해 주세요.')
        feedback=text(payload.get('feedback',''),'피드백',10000,False)
        confirm=payload.get('confirm') is True
        with self.connection() as db:
            row=db.execute('SELECT av.*,a.assignment_id,a.current_version,a.submission_status FROM answer_versions av JOIN answers a ON a.id=av.answer_id WHERE av.id=?',(payload.get('answer_version_id'),)).fetchone()
            if not row:
                raise EssayError('답안을 찾을 수 없습니다.',404)
            assignment=dict(db.execute('SELECT * FROM assignments WHERE id=?',(row['assignment_id'],)).fetchone())
            self.assignment_access(db,actor,assignment['id'],'grade')
            if row['version'] != row['current_version'] or row['submission_status'] not in {'submitted','resubmission_complete'}:
                raise EssayError('현재 제출된 답안만 채점할 수 있습니다.',409)
            problem=self.snapshot(db,assignment)
            rubrics=problem['rubrics']
            mode=problem.get('evaluation_mode','score')
            level=payload.get('level')
            if mode=='level' and confirm and level not in {'매우 잘함','잘함','보통','노력 필요'}:
                raise EssayError('성취 수준을 선택해 주세요.')
            if mode!='score':
                scores={}
            limits={r['id']:r['max_score'] for r in rubrics}
            if (confirm and mode=='score' and set(scores)!=set(limits)) or set(scores)-set(limits) or any(type(v) is not int or not 0<=v<=limits[k] for k,v in scores.items()):
                raise EssayError('평가 항목과 점수 범위를 확인해 주세요.')
            grade_id,stamp=ident(),utc_now()
            total=sum(scores.values()) if mode=='score' else None
            db.execute('INSERT INTO grading_results(id,answer_version_id,grader_id,confirmed,total_score,created_at,updated_at,level) VALUES (?,?,?,?,?,?,?,?)',(grade_id,row['id'],actor,int(confirm),total,stamp,stamp,level if mode=='level' else None))
            for k,v in scores.items():
                db.execute('INSERT INTO grading_scores VALUES (?,?,?)',(grade_id,k,v))
            db.execute('INSERT INTO feedback VALUES (?,?,?,0,?,?)',(ident(),grade_id,feedback,stamp,stamp))
            db.execute('UPDATE answers SET grading_status=? WHERE id=?',('graded' if confirm else 'grading',row['answer_id']))
            self._audit(db,actor,'grade_revision','answer',row['answer_id'],{'grading_id':grade_id,'confirmed':confirm})
            return {'id':grade_id,'total_score':total,'public':False}

    def publish(self, actor, payload):
        with self.connection() as db:
            row=db.execute('SELECT g.*,av.answer_id,av.version,a.current_version,a.assignment_id,a.submission_status FROM grading_results g JOIN answer_versions av ON av.id=g.answer_version_id JOIN answers a ON a.id=av.answer_id WHERE g.id=?',(payload.get('grading_id'),)).fetchone()
            if not row:
                raise EssayError('채점 결과가 없습니다.',404)
            assignment=db.execute('SELECT * FROM assignments WHERE id=?',(row['assignment_id'],)).fetchone()
            self.assignment_access(db,actor,assignment['id'],'publish')
            latest=db.execute('SELECT id FROM grading_results WHERE answer_version_id=? ORDER BY rowid DESC LIMIT 1',(row['answer_version_id'],)).fetchone()
            if not row['confirmed'] or row['version']!=row['current_version'] or latest['id']!=row['id'] or row['submission_status'] not in {'submitted','resubmission_complete'}:
                raise EssayError('현재 답안의 채점 완료 결과만 공개할 수 있습니다.',409)
            db.execute('UPDATE feedback SET public=1,updated_at=? WHERE grading_id=?',(utc_now(),row['id']))
            db.execute("UPDATE answers SET grading_status='published' WHERE id=?",(row['answer_id'],))
            self._audit(db,actor,'publish_result','grading',row['id'])
            return {'status':'published'}

    def exception(self, actor, payload):
        with self.connection() as db:
            assignment=db.execute('SELECT * FROM assignments WHERE id=?',(payload.get('assignment_id'),)).fetchone()
            if not assignment:
                raise EssayError('과제를 찾을 수 없습니다.',404)
            self.assignment_access(db,actor,assignment['id'],'assign')
            student=payload.get('student_id')
            self.assigned(db,student,assignment['id'])
            previous=db.execute('SELECT * FROM essay_exceptions WHERE assignment_id=? AND student_id=?',(assignment['id'],student)).fetchone()
            due=date(payload['due_at']) if 'due_at' in payload else (previous['due_at'] if previous else None)
            retry=payload['allow_resubmission'] is True if 'allow_resubmission' in payload else bool(previous['allow_resubmission']) if previous else False
            db.execute('INSERT OR REPLACE INTO essay_exceptions VALUES (?,?,?,?)',(assignment['id'],student,due,int(retry)))
            if retry:
                db.execute("UPDATE answers SET submission_status='revision_allowed',grading_status='ungraded' WHERE assignment_id=? AND student_id=? AND submission_status IN ('submitted','resubmission_complete')",(assignment['id'],student))
            self._audit(db,actor,'allow_revision','assignment',assignment['id'],{'student_id':student,'due_at':due})
            return {'status':'updated'}

    def export_csv(self, actor, class_id):
        with self.connection() as db:
            self.class_access(db,actor,class_id,'export',roster=True)
        output=io.StringIO(newline='')
        writer=csv.writer(output)
        writer.writerow(['과제','학생번호','이름','제출상태','제출시각','답안','채점상태','총점','성취수준','항목별점수','피드백','공개여부'])
        def safe(value):
            value='' if value is None else str(value)
            return "'"+value if value.lstrip().startswith(('=','+','-','@')) or value.startswith(('\t','\r','\n')) else value
        for a in self.assignments(actor):
            if a['class_id']!=class_id:
                continue
            with self.connection() as db:
                self.assignment_access(db,actor,a['id'],'export')
            report=self.submissions(actor,a['id'])
            for s in report['students']:
                grade=s['grade'] or {}
                named=[{'평가요소':r['label'],'배점':r['max_score'],'점수':grade.get('scores',{}).get(r['id'])} for r in report['problem']['rubrics']]
                writer.writerow([safe(v) for v in [a['title'],s['number'],s['name'],s['submission_status'] or 'not_started',s['submitted_at'],(s['version'] or {}).get('body',''),s['grading_status'] or 'ungraded',grade.get('total_score'),grade.get('level'),json.dumps(named,ensure_ascii=False),grade.get('feedback',''),grade.get('public',False)]])
        return '\ufeff'+output.getvalue()

    def public_result(self,db,version_id):
        grade=db.execute('SELECT * FROM grading_results WHERE answer_version_id=? ORDER BY rowid DESC LIMIT 1',(version_id,)).fetchone()
        if not grade or not grade['confirmed']:return None
        f=db.execute('SELECT * FROM feedback WHERE grading_id=?',(grade['id'],)).fetchone()
        if not f or not f['public']:return None
        return {'total_score':grade['total_score'],'level':grade['level'],'feedback':f['body'],'scores':{r['rubric_id']:r['score'] for r in db.execute('SELECT * FROM grading_scores WHERE grading_id=?',(grade['id'],))}}

    def drafts(self,actor):
        with self.connection() as db:
            self.role(db,actor,'teacher')
            return [{'key':r['draft_key'],'document':json.loads(r['document']),'updated_at':r['updated_at']} for r in db.execute('SELECT * FROM essay_problem_drafts WHERE actor_id=? ORDER BY updated_at DESC',(actor,))]

    def draft(self,actor,payload):
        key=text(payload.get('key','new'),'임시저장 키',100)
        document=payload.get('document')
        if not isinstance(document,dict) or len(json.dumps(document,ensure_ascii=False))>80000:raise EssayError('임시저장 내용을 확인해 주세요.')
        with self.connection() as db:
            self.role(db,actor,'teacher')
            db.execute('INSERT OR REPLACE INTO essay_problem_drafts VALUES (?,?,?,?)',(actor,key,json.dumps(document,ensure_ascii=False),utc_now()))
        return {'status':'saved'}

    def bundle(self,actor,payload):
        ids=payload.get('problem_ids',[])
        if not isinstance(ids,list) or not 1<=len(ids)<=30 or len(set(ids))!=len(ids):raise EssayError('1~30개의 서로 다른 문제를 선택해 주세요.')
        # Outer transaction owns all child creations; inline inserts prevent partial bundles.
        with self.connection() as db:
            problems=[self.problem_data(db,p) for p in ids]
            for p in problems:self.class_access(db,actor,payload.get('class_id'),'assign',p['subject'])
            if any(p['author_id']!=actor or not p['rubrics'] for p in problems):raise EssayError('작성한 문제와 평가 기준을 확인해 주세요.')
            if payload.get('draft') is not True:
                for p in problems:self.require_learning_review(db,p)
            start,due=date(payload.get('starts_at')),date(payload.get('due_at'))
            if start and due and start>=due:raise EssayError('마감은 시작 이후여야 합니다.')
            student=payload.get('student_id') or None
            if student and not db.execute("SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",(payload['class_id'],student)).fetchone():raise EssayError('담당 학급의 학생만 배정할 수 있습니다.',403)
            bid=ident()
            db.execute('INSERT INTO essay_bundles VALUES (?,?,?,?,?)',(bid,text(payload.get('title'),'과제 제목',200),payload['class_id'],actor,utc_now()))
            for pos,p in enumerate(problems):
                aid=ident()
                db.execute('INSERT INTO assignments(id,problem_id,class_id,student_id,starts_at,due_at,allow_late,status,created_at) VALUES (?,?,?,?,?,?,?,?,?)',(aid,p['id'],payload['class_id'],student,start,due,int(payload.get('allow_late') is True),'draft' if payload.get('draft') is True else 'published',utc_now()))
                db.execute('INSERT INTO essay_snapshots VALUES (?,?)',(aid,json.dumps(p,ensure_ascii=False)))
                db.execute('INSERT INTO essay_bundle_items VALUES (?,?,?)',(bid,aid,pos))
            self._audit(db,actor,'create_bundle','bundle',bid)
            return {'id':bid}

    def assignment_state(self,actor,payload):
        state=payload.get('state')
        if state not in {'published','closed','ended'}:raise EssayError('과제 상태를 확인해 주세요.')
        with self.connection() as db:
            a=db.execute('SELECT * FROM assignments WHERE id=?',(payload.get('assignment_id'),)).fetchone()
            if not a:raise EssayError('과제를 찾을 수 없습니다.',404)
            self.assignment_access(db,actor,a['id'],'assign')
            candidates=db.execute('SELECT a.* FROM assignments a JOIN essay_bundle_items i ON i.assignment_id=a.id WHERE i.bundle_id IN (SELECT bundle_id FROM essay_bundle_items WHERE assignment_id=?)',(a['id'],)).fetchall()
            for candidate in candidates or [a]:
                self.assignment_access(db,actor,candidate['id'],'assign')
                if state=='published':self.require_learning_review(db,self.snapshot(db,candidate))
            bundle=db.execute('SELECT bundle_id FROM essay_bundle_items WHERE assignment_id=?',(a['id'],)).fetchone()
            if bundle:db.execute('UPDATE assignments SET status=? WHERE id IN (SELECT assignment_id FROM essay_bundle_items WHERE bundle_id=?)',(state,bundle['bundle_id']))
            else:db.execute('UPDATE assignments SET status=? WHERE id=?',(state,a['id']))
            self._audit(db,actor,'assignment_state','assignment',a['id'],{'status':state})
        return {'status':state}

    def history(self,actor,assignment_id,student_id):
        with self.connection() as db:
            a=db.execute('SELECT * FROM assignments WHERE id=?',(assignment_id,)).fetchone()
            if not a:raise EssayError('과제를 찾을 수 없습니다.',404)
            self.assignment_access(db,actor,a['id'])
            rows=db.execute('SELECT g.*,v.version,f.body AS feedback,f.public FROM answers a JOIN answer_versions v ON v.answer_id=a.id JOIN grading_results g ON g.answer_version_id=v.id LEFT JOIN feedback f ON f.grading_id=g.id WHERE a.assignment_id=? AND a.student_id=? ORDER BY g.rowid DESC',(assignment_id,student_id))
            return [dict(r) for r in rows]

    def account(self,actor,payload):
        with self.connection() as db:
            teacher=self.role(db,actor,'teacher')
            target=payload.get('student_id') or actor
            if target!=actor:self.own_class(db,actor,payload.get('class_id'))
            if target!=actor and not db.execute('SELECT 1 FROM class_members WHERE class_id=? AND student_id=?',(payload.get('class_id'),target)).fetchone():raise EssayError('담당 학생만 변경할 수 있습니다.',403)
            if payload.get('action')=='reissue' and target!=actor:
                secret=secrets.token_urlsafe(12)
                credential=db.execute('SELECT login FROM essay_credentials WHERE user_id=?',(target,)).fetchone()
                db.execute('DELETE FROM essay_credentials WHERE user_id=?',(target,))
                self.credential(db,target,credential['login'],secret)
                result={'login':credential['login'],'code':secret}
            elif payload.get('action')=='password' and target==actor:
                credential=db.execute('SELECT * FROM essay_credentials WHERE user_id=?',(actor,)).fetchone()
                old=text(payload.get('current_password'),'현재 비밀번호',200)
                new=text(payload.get('new_password'),'새 비밀번호',200)
                if not hmac.compare_digest(digest(old,credential['salt']),credential['secret_hash']) or len(new)<12:raise EssayError('현재 비밀번호와 새 비밀번호(12자 이상)를 확인해 주세요.')
                db.execute('DELETE FROM essay_credentials WHERE user_id=?',(actor,))
                self.credential(db,actor,credential['login'],new)
                result={'status':'password_changed'}
            elif payload.get('action')=='issue-recovery' and target==actor:
                credential=db.execute('SELECT * FROM essay_credentials WHERE user_id=?',(actor,)).fetchone()
                old=text(payload.get('current_password'),'현재 비밀번호',200)
                if not hmac.compare_digest(digest(old,credential['salt']),credential['secret_hash']):raise EssayError('현재 비밀번호를 확인해 주세요.')
                code=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
                db.execute('INSERT OR REPLACE INTO essay_recovery VALUES (?,?,?)',(actor,salt,digest(code,salt)))
                result={'recovery_code':code}
            elif payload.get('action')=='deactivate' and target!=actor:
                db.execute("UPDATE users SET status='inactive' WHERE id=?",(target,))
                result={'status':'inactive'}
            elif payload.get('action')=='revoke':result={'status':'revoked'}
            else:raise EssayError('계정 작업을 확인해 주세요.')
            db.execute('DELETE FROM essay_sessions WHERE user_id=?',(target,))
            self._audit(db,actor,'account_'+payload['action'],'user',target)
            return result

    def recover(self,payload):
        login=text(payload.get('login'),'로그인 ID',80)
        code=text(payload.get('recovery_code'),'복구 코드',200)
        password=text(payload.get('new_password'),'새 비밀번호',200)
        if len(password)<12:raise EssayError('새 비밀번호는 12자 이상이어야 합니다.')
        with self.connection() as db:
            key='recovery:'+login
            attempt=db.execute('SELECT * FROM essay_auth_attempts WHERE login=?',(key,)).fetchone()
            if attempt and attempt['blocked_until']>time.time():raise EssayError('잠시 후 다시 시도해 주세요.',429)
            row=db.execute("SELECT c.user_id,r.salt,r.code_hash FROM essay_credentials c JOIN essay_recovery r ON r.user_id=c.user_id JOIN users u ON u.id=c.user_id WHERE c.login=? AND u.role='teacher' AND u.status='active'",(login,)).fetchone()
            valid=row and hmac.compare_digest(digest(code,row['salt']),row['code_hash'])
            if not valid:
                count=(attempt['failures'] if attempt else 0)+1
                db.execute('INSERT OR REPLACE INTO essay_auth_attempts VALUES (?,?,?)',(key,count,time.time()+300 if count>=5 else 0))
            else:
                db.execute('DELETE FROM essay_auth_attempts WHERE login=?',(key,))
                db.execute('DELETE FROM essay_credentials WHERE user_id=?',(row['user_id'],))
                self.credential(db,row['user_id'],login,password)
                db.execute('DELETE FROM essay_sessions WHERE user_id=?',(row['user_id'],))
                new_code=secrets.token_urlsafe(24);salt=secrets.token_hex(16)
                db.execute('UPDATE essay_recovery SET salt=?,code_hash=? WHERE user_id=?',(salt,digest(new_code,salt),row['user_id']))
                self._audit(db,row['user_id'],'recover_password','user',row['user_id'])
        if not valid:raise EssayError('접속 정보와 복구 코드가 일치하지 않습니다.',401)
        return {'status':'recovered','recovery_code':new_code}


class EssayService(GameContentLocalMixin, EssayAIAuthoringMixin, GrowthTimelineLocalMixin, EssayToolkitMixin, EssayTasksMixin, EssayStage4Mixin, EssayStage3Mixin, EssayStage2Mixin, EssayCurriculumMixin, EssayFoundationMixin, EssaySetupMixin, EssayAIMixin, EssayFeatureMixin, _EssayCore):
    """P0 core with additive P1/operational behavior; preserves public imports."""
