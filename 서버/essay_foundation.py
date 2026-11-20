"""3.0 foundation: explicit grants, processing evidence and lesson entry.

No record deletion, shared API keys, public backups or automatic AI activation.
"""
import base64
import hashlib
import hmac
import json
import secrets
import shutil
import sqlite3
import time
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 5
ACTIONS = {'read', 'assign', 'grade', 'publish', 'export', 'analyze', 'game'}
PURPOSES = {'external_ai', 'photo', 'audio', 'peer_review'}


def now():
    return datetime.now(timezone.utc).isoformat()


def policy_hash(document):
    return hashlib.sha256(json.dumps(document, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class EssayFoundationMixin:
    def initialize_features(self):
        super().initialize_features()
        # Individual statements share the transaction; never rebuild existing tables.
        definitions = [
            '''CREATE TABLE IF NOT EXISTS class_teacher_grants (
                class_id TEXT NOT NULL REFERENCES classes(id), teacher_id TEXT NOT NULL REFERENCES users(id),
                subjects TEXT NOT NULL, actions TEXT NOT NULL, expires REAL, revoked INTEGER NOT NULL DEFAULT 0,
                revision INTEGER NOT NULL, updated_by TEXT NOT NULL REFERENCES users(id), updated_at TEXT NOT NULL,
                PRIMARY KEY(class_id,teacher_id))''',
            '''CREATE TABLE IF NOT EXISTS student_processing_permissions (
                class_id TEXT NOT NULL REFERENCES classes(id), student_id TEXT NOT NULL REFERENCES users(id),
                purpose TEXT NOT NULL, state TEXT NOT NULL, policy_hash TEXT NOT NULL, evidence TEXT NOT NULL,
                revision INTEGER NOT NULL, updated_by TEXT NOT NULL REFERENCES users(id), updated_at TEXT NOT NULL,
                PRIMARY KEY(class_id,student_id,purpose))''',
            '''CREATE TABLE IF NOT EXISTS lesson_sessions (
                id TEXT PRIMARY KEY, class_id TEXT NOT NULL REFERENCES classes(id),
                teacher_id TEXT NOT NULL REFERENCES users(id), created_at TEXT NOT NULL, expires REAL NOT NULL,
                closed_at TEXT, backup_state TEXT NOT NULL DEFAULT 'pending', backup_file TEXT, backup_error TEXT)''',
            '''CREATE TABLE IF NOT EXISTS lesson_entry_tokens (
                token_hash TEXT PRIMARY KEY, lesson_id TEXT NOT NULL REFERENCES lesson_sessions(id),
                student_id TEXT NOT NULL REFERENCES users(id), consumed INTEGER NOT NULL DEFAULT 0)''',
            '''CREATE TABLE IF NOT EXISTS lesson_auth_sessions (
                token_hash TEXT PRIMARY KEY REFERENCES essay_sessions(token_hash) ON DELETE CASCADE,
                lesson_id TEXT NOT NULL REFERENCES lesson_sessions(id))''',
            '''CREATE TABLE IF NOT EXISTS foundation_migrations (
                version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)''',
            '''CREATE TABLE IF NOT EXISTS student_offline_keys (
                user_id TEXT PRIMARY KEY REFERENCES users(id), encrypted_key TEXT NOT NULL)'''
        ]
        with self.connection() as db:
            for statement in definitions:
                db.execute(statement)
            db.execute('INSERT OR IGNORE INTO foundation_migrations VALUES (?,?)', (SCHEMA_VERSION, now()))
            # No worker survives a process restart; expose interrupted backup explicitly.
            db.execute("UPDATE lesson_sessions SET backup_state='failed',backup_error='종료 백업이 중단되었습니다. 다시 실행해 주세요.' WHERE backup_state='saving'")
            db.execute("UPDATE schema_meta SET value=? WHERE key='schema_version' AND CAST(value AS INTEGER)<?", (str(SCHEMA_VERSION),SCHEMA_VERSION))

    def class_access(self, db, actor, class_id, action='read', subject=None, roster=False):
        self.role(db, actor, 'teacher')
        room = db.execute("SELECT * FROM classes WHERE id=? AND status='active'", (class_id,)).fetchone()
        if not room:
            raise self.Error('활성 학급 접근 권한이 없습니다.', 403)
        if room['teacher_id'] == actor:
            return dict(room)
        grant = db.execute('SELECT * FROM class_teacher_grants WHERE class_id=? AND teacher_id=?', (class_id, actor)).fetchone()
        if not grant or grant['revoked'] or (grant['expires'] is not None and grant['expires'] <= time.time()):
            raise self.Error('공동 학급 권한이 없거나 종료되었습니다.', 403)
        subjects = json.loads(grant['subjects'])
        if action not in json.loads(grant['actions']) or (subjects and not roster and subject not in subjects):
            raise self.Error('이 교과 또는 작업의 권한이 없습니다.', 403)
        return dict(room)

    def assignment_access(self, db, actor, assignment_id, action='read'):
        row = db.execute('SELECT * FROM assignments WHERE id=?', (assignment_id,)).fetchone()
        if not row:
            raise self.Error('과제를 찾을 수 없습니다.', 404)
        assignment = dict(row)
        self.class_access(db, actor, assignment['class_id'], action, self.snapshot(db, assignment)['subject'])
        return assignment

    def offline_key(self, actor):
        from .essay_secrets import SecretStore
        with self.read_connection() as db:
            self.role(db, actor, 'student')
            row=db.execute('SELECT encrypted_key FROM student_offline_keys WHERE user_id=?',(actor,)).fetchone()
        protected=SecretStore(self.path)
        try:
            if not row:
                candidate=protected.encrypt(base64.b64encode(secrets.token_bytes(32)).decode(),actor)
                # OS crypto / subprocess startup must not hold SQLite's writer lock.
                with self.connection() as db:
                    self.role(db,actor,'student')
                    db.execute('INSERT OR IGNORE INTO student_offline_keys VALUES (?,?)',(actor,candidate))
                    row=db.execute('SELECT encrypted_key FROM student_offline_keys WHERE user_id=?',(actor,)).fetchone()
            key=protected.decrypt(row['encrypted_key'],actor)
        except (OSError,ValueError):
            raise self.Error('기기 저장 보호키를 읽지 못했습니다. 서버 실행 계정을 확인해 주세요.',503)
        with self.read_connection() as db:self.role(db,actor,'student')
        # Delivered only to the authenticated student, kept only in browser memory.
        return {'key':key}

    def classes(self, actor):
        with self.connection() as db:
            self.role(db, actor, 'teacher')
            result = []
            for row in db.execute("SELECT * FROM classes WHERE status='active' ORDER BY created_at"):
                try:
                    self.class_access(db, actor, row['id'], roster=True)
                except self.Error:
                    continue
                item = dict(row)
                item['owner'] = row['teacher_id'] == actor
                grant = db.execute('SELECT * FROM class_teacher_grants WHERE class_id=? AND teacher_id=?', (row['id'], actor)).fetchone()
                item['permissions'] = sorted(ACTIONS) if item['owner'] else json.loads(grant['actions'])
                item['subjects'] = [] if item['owner'] else json.loads(grant['subjects'])
                result.append(item)
            return result

    def grants(self, actor, class_id):
        with self.connection() as db:
            self.own_class(db, actor, class_id)
            return [dict(r, status='active', subjects=json.loads(r['subjects']), actions=json.loads(r['actions'])) for r in db.execute(
                'SELECT g.*,u.display_name AS name,c.login FROM class_teacher_grants g JOIN users u ON u.id=g.teacher_id '
                'JOIN essay_credentials c ON c.user_id=u.id WHERE g.class_id=? ORDER BY g.updated_at', (class_id,))]

    def grant_save(self, actor, payload):
        login = self.feature_text(payload.get('login'), '공동 교사 로그인 ID', 80)
        actions, subjects = payload.get('actions'), payload.get('subjects', [])
        if (not isinstance(actions, list) or not actions or any(not isinstance(x, str) or x not in ACTIONS for x in actions)
                or 'read' not in actions or not isinstance(subjects, list) or len(subjects) > 20
                or any(not isinstance(x, str) or not x.strip() or len(x) > 200 for x in subjects)):
            raise self.Error('열람 권한과 교과·작업 범위를 확인해 주세요.')
        subjects = sorted(set(x.strip() for x in subjects))
        if subjects and 'game' in actions:
            raise self.Error('게임 관리 권한은 교과 한정 권한과 함께 부여할 수 없습니다.')
        expires = payload.get('expires')
        if expires is not None:
            from .essay_service import date
            expires = datetime.fromisoformat(date(expires)).timestamp()
            if expires <= time.time():
                raise self.Error('권한 종료일은 현재 이후여야 합니다.')
        with self.connection() as db:
            self.own_class(db, actor, payload.get('class_id'))
            teacher = db.execute("SELECT c.user_id FROM essay_credentials c JOIN users u ON u.id=c.user_id "
                                 "WHERE c.login=? AND u.role='teacher' AND u.status='active'", (login,)).fetchone()
            if not teacher or teacher['user_id'] == actor:
                raise self.Error('다른 활성 교사 계정을 지정해 주세요.')
            previous = db.execute('SELECT revision FROM class_teacher_grants WHERE class_id=? AND teacher_id=?',
                                  (payload['class_id'], teacher['user_id'])).fetchone()
            revision = previous['revision'] if previous else 0
            if type(payload.get('revision')) is not int or payload['revision'] != revision:
                raise self.Error('권한이 다른 창에서 변경되었습니다. 새로 확인해 주세요.', 409)
            db.execute('INSERT OR REPLACE INTO class_teacher_grants VALUES (?,?,?,?,?,?,?,?,?)',
                       (payload['class_id'], teacher['user_id'], json.dumps(subjects), json.dumps(sorted(set(actions))),
                        expires, int(payload.get('revoked') is True), revision + 1, actor, now()))
            self._audit(db, actor, 'class_grant_update', 'class', payload['class_id'],
                        {'teacher_id': teacher['user_id'], 'revoked': payload.get('revoked') is True, 'actions': actions})
        return {'revision': revision + 1}

    def processing_permissions(self, actor, class_id):
        with self.connection() as db:
            room = self.own_class(db, actor, class_id)
            fingerprint = policy_hash(self.policy_for_db(db, room['teacher_id']))
            records = []
            for row in db.execute('SELECT * FROM student_processing_permissions WHERE class_id=?', (class_id,)):
                item = dict(row)
                item['effective'] = self.processing_allowed(db,class_id,item['student_id'],item['purpose'])
                records.append(item)
            return {'policy_hash': fingerprint, 'records': records}

    def processing_save(self, actor, payload):
        purpose, state = payload.get('purpose'), payload.get('state')
        if purpose not in PURPOSES or state not in {'unknown', 'allowed', 'denied', 'withdrawn'}:
            raise self.Error('처리 목적과 확인 상태를 확인해 주세요.')
        evidence = self.feature_text(payload.get('evidence', ''), '학교 처리 근거·동의 확인 기록', 2000, state == 'allowed')
        with self.connection() as db:
            self.own_class(db, actor, payload.get('class_id'))
            if not db.execute("SELECT 1 FROM class_members m JOIN users u ON u.id=m.student_id WHERE m.class_id=? "
                              "AND m.student_id=? AND m.status='active' AND u.status='active'", (payload['class_id'], payload.get('student_id'))).fetchone():
                raise self.Error('활성 학급 학생을 확인해 주세요.', 403)
            policy = self.policy_for_db(db, actor)
            fingerprint = policy_hash(policy)
            if payload.get('policy_hash') != fingerprint:
                raise self.Error('학교 정책이 변경되었습니다. 확인 후 다시 기록해 주세요.', 409)
            if state == 'allowed' and (not policy.get('approved') or (purpose == 'external_ai' and not policy.get('external_ai_approved'))):
                raise self.Error('관련 학교 처리 정책을 먼저 확인해 주세요.', 409)
            old = db.execute('SELECT revision FROM student_processing_permissions WHERE class_id=? AND student_id=? AND purpose=?',
                             (payload['class_id'], payload['student_id'], purpose)).fetchone()
            revision = old['revision'] if old else 0
            if type(payload.get('revision')) is not int or payload['revision'] != revision:
                raise self.Error('학생 처리 기록이 변경되었습니다. 다시 확인해 주세요.', 409)
            db.execute('INSERT OR REPLACE INTO student_processing_permissions VALUES (?,?,?,?,?,?,?,?,?)',
                       (payload['class_id'], payload['student_id'], purpose, state, fingerprint, evidence, revision + 1, actor, now()))
            self._audit(db, actor, 'processing_permission', 'class', payload['class_id'],
                        {'student_id': payload['student_id'], 'purpose': purpose, 'state': state})
        return {'revision': revision + 1, 'state': state}

    def processing_allowed(self, db, class_id, student_id, purpose='external_ai'):
        room = db.execute("SELECT teacher_id FROM classes WHERE id=? AND status='active'", (class_id,)).fetchone()
        member = db.execute("SELECT 1 FROM class_members m JOIN users u ON u.id=m.student_id WHERE m.class_id=? AND m.student_id=? "
                            "AND m.status='active' AND u.status='active'", (class_id, student_id)).fetchone()
        if not room or not member:
            return False
        policy = self.policy_for_db(db, room['teacher_id'])
        row = db.execute('SELECT * FROM student_processing_permissions WHERE class_id=? AND student_id=? AND purpose=?',
                         (class_id, student_id, purpose)).fetchone()
        return bool(row and row['state'] == 'allowed' and policy.get('approved')
                    and (purpose != 'external_ai' or policy.get('external_ai_approved'))
                    and hmac.compare_digest(row['policy_hash'], policy_hash(policy)))

    def lesson_open(self, actor, payload):
        minutes = payload.get('minutes', 30)
        if type(minutes) is not int or not 5 <= minutes <= 120:
            raise self.Error('입장 유효 시간은 5~120분으로 지정해 주세요.')
        with self.connection() as db:
            self.own_class(db, actor, payload.get('class_id'))
            if db.execute('SELECT 1 FROM lesson_sessions WHERE class_id=? AND closed_at IS NULL AND expires>?',
                          (payload['class_id'], time.time())).fetchone():
                raise self.Error('열린 수업을 종료한 뒤 새 입장 카드를 발급해 주세요.', 409)
            lesson = uuid.uuid4().hex
            expiry = time.time() + minutes * 60
            db.execute('INSERT INTO lesson_sessions(id,class_id,teacher_id,created_at,expires) VALUES (?,?,?,?,?)',
                       (lesson, payload['class_id'], actor, now(), expiry))
            cards = []
            for student in db.execute("SELECT u.id,u.display_name,m.number FROM class_members m JOIN users u ON u.id=m.student_id "
                                      "WHERE m.class_id=? AND m.status='active' AND u.status='active' ORDER BY CAST(m.number AS INTEGER)", (payload['class_id'],)):
                token = secrets.token_urlsafe(32)
                db.execute('INSERT INTO lesson_entry_tokens VALUES (?,?,?,0)', (hashlib.sha256(token.encode()).hexdigest(), lesson, student['id']))
                cards.append({'number': student['number'], 'name': student['display_name'], 'token': token})
            self._audit(db, actor, 'lesson_open', 'class', payload['class_id'], {'lesson_id': lesson, 'cards': len(cards)})
        return {'id': lesson, 'expires': expiry, 'cards': cards, 'single_use': True}

    def lesson_login(self, payload, peer):
        token = payload.get('token', '')
        if not isinstance(token, str) or not 20 <= len(token) <= 100:
            raise self.Error('수업 입장 정보를 확인해 주세요.', 401)
        key = 'lesson:' + hashlib.sha256(str(peer).encode()).hexdigest()
        denied = False
        with self.connection() as db:
            attempt = db.execute('SELECT * FROM essay_auth_attempts WHERE login=?', (key,)).fetchone()
            if attempt and attempt['blocked_until'] > time.time():
                raise self.Error('잠시 후 다시 입장해 주세요.', 429)
            hashed = hashlib.sha256(token.encode()).hexdigest()
            entry = db.execute("SELECT e.student_id,e.lesson_id,u.display_name,l.expires FROM lesson_entry_tokens e "
                               "JOIN lesson_sessions l ON l.id=e.lesson_id JOIN users u ON u.id=e.student_id "
                               "JOIN classes c ON c.id=l.class_id JOIN class_members m ON m.class_id=l.class_id AND m.student_id=e.student_id "
                               "WHERE e.token_hash=? AND e.consumed=0 AND l.closed_at IS NULL AND l.expires>? "
                               "AND u.status='active' AND c.status='active' AND m.status='active'", (hashed, time.time())).fetchone()
            if not entry:
                count = (attempt['failures'] if attempt else 0) + 1
                db.execute('INSERT OR REPLACE INTO essay_auth_attempts VALUES (?,?,?)', (key, count, time.time() + 60 if count >= 10 else 0))
                denied = True
            else:
                db.execute('DELETE FROM essay_auth_attempts WHERE login=?', (key,))
                db.execute('UPDATE lesson_entry_tokens SET consumed=1 WHERE token_hash=?', (hashed,))
                session = secrets.token_urlsafe(32)
                session_hash = hashlib.sha256(session.encode()).hexdigest()
                db.execute('INSERT INTO essay_sessions VALUES (?,?,?)', (session_hash, entry['student_id'], entry['expires']))
                db.execute('INSERT INTO lesson_auth_sessions VALUES (?,?)', (session_hash, entry['lesson_id']))
                result = {'id': entry['student_id'], 'role': 'student', 'name': entry['display_name']}
        if denied:
            raise self.Error('입장 카드가 사용되었거나 종료되었습니다. 선생님에게 문의해 주세요.', 401)
        return session, result

    def authenticate(self, token):
        user = super().authenticate(token)
        with self.read_connection() as db:
            lesson = db.execute('SELECT l.* FROM lesson_auth_sessions a JOIN lesson_sessions l ON l.id=a.lesson_id WHERE a.token_hash=?',
                                (hashlib.sha256(token.encode()).hexdigest(),)).fetchone()
            if lesson and (lesson['closed_at'] or lesson['expires'] <= time.time() or not db.execute(
                    "SELECT 1 FROM classes c JOIN class_members m ON m.class_id=c.id WHERE c.id=? AND c.status='active' "
                    "AND m.student_id=? AND m.status='active'", (lesson['class_id'], user['id'])).fetchone()):
                raise self.Error('수업 입장이 종료되었습니다. 다시 로그인해 주세요.', 401)
        return user

    def lesson_close(self, actor, payload):
        with self.connection() as db:
            lesson = db.execute('SELECT * FROM lesson_sessions WHERE id=?', (payload.get('id'),)).fetchone()
            if not lesson:
                raise self.Error('수업을 찾을 수 없습니다.', 404)
            self.role(db, actor, 'teacher')
            # An owner can finish a session even after archiving its class.
            if lesson['teacher_id'] != actor:
                raise self.Error('수업을 연 교사만 종료할 수 있습니다.', 403)
            if lesson['backup_state'] == 'saved':
                return {'closed': True, 'backup': 'saved', 'file': lesson['backup_file']}
            if lesson['backup_state'] == 'saving':
                return {'closed': True, 'backup': 'saving'}
            db.execute("UPDATE lesson_sessions SET closed_at=COALESCE(closed_at,?),backup_state='saving' WHERE id=?", (now(), lesson['id']))
            db.execute('DELETE FROM essay_sessions WHERE token_hash IN (SELECT token_hash FROM lesson_auth_sessions WHERE lesson_id=?)', (lesson['id'],))
            self._audit(db, actor, 'lesson_close', 'class', lesson['class_id'], {'lesson_id': lesson['id']})
        directory = Path(self.path).parent / 'backups'
        filename = 'lesson-' + lesson['id'] + '-' + uuid.uuid4().hex + '.sqlite3'
        try:
            directory.mkdir(exist_ok=True)
            with self.read_connection() as source, closing(sqlite3.connect(directory / filename)) as destination:
                source.backup(destination)
                destination.execute('PRAGMA journal_mode=DELETE')  # backups stay single, self-contained files
                if destination.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or destination.execute('PRAGMA foreign_key_check').fetchall():
                    raise ValueError('backup integrity')
        except (OSError, sqlite3.Error, ValueError):
            with self.connection() as db:
                db.execute("UPDATE lesson_sessions SET backup_state='failed',backup_error='백업 저장 실패' WHERE id=?", (lesson['id'],))
            raise self.Error('수업은 종료했지만 백업에 실패했습니다. 저장 공간을 확인하고 종료·백업을 다시 눌러 주세요.', 503)
        with self.connection() as db:
            db.execute("UPDATE lesson_sessions SET backup_state='saved',backup_file=?,backup_error=NULL WHERE id=?", (filename, lesson['id']))
        return {'closed': True, 'backup': 'saved', 'file': filename}

    def lesson_preflight(self, actor, class_id):
        with self.connection() as db:
            self.own_class(db, actor, class_id)
            active = db.execute("SELECT count(DISTINCT s.user_id) FROM essay_sessions s JOIN class_members m ON m.student_id=s.user_id "
                                "JOIN users u ON u.id=s.user_id WHERE m.class_id=? AND m.status='active' AND u.status='active' AND s.expires>?",
                                (class_id, time.time())).fetchone()[0]
            lessons = [dict(r) for r in db.execute('SELECT id,created_at,expires,closed_at,backup_state,backup_file,backup_error '
                                                  'FROM lesson_sessions WHERE class_id=? ORDER BY created_at DESC LIMIT 10', (class_id,))]
        backups = list((Path(self.path).parent / 'backups').glob('*.sqlite3'))
        latest = max((p.stat().st_mtime for p in backups), default=None)
        return {'active_student_accounts': active, 'count_kind': 'active_login_accounts_not_devices',
                'free_bytes': shutil.disk_usage(Path(self.path).parent).free, 'latest_backup_at': latest,
                'lessons': lessons, 'physical_devices_verified': False}
