"""Additive P1 and operational features; no external calls or destructive cleanup."""
import base64
import binascii
import difflib
import hashlib
import json
import random
import re
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

try:
    from .essay_questions import normalize_text
except ImportError:
    from essay_questions import normalize_text

# A11 video prompt activity. The system never hosts, downloads, embeds, or
# inspects video. A teacher supplies an HTTPS link they have the right to use and
# the student's self-reported position is stored as-is, never inferred as effort.
VIDEO_ACTIVITY_MAX_PROMPTS = 20
VIDEO_ACTIVITY_MAX_TITLE = 120
VIDEO_ACTIVITY_MAX_PROMPT = 500
VIDEO_ACTIVITY_MAX_RESPONSE = 2000
VIDEO_ACTIVITY_MAX_SECONDS = 24 * 60 * 60
VIDEO_PROMPT_PREFIX = 'vp_'

# A12 worksheet annotation. Coordinates are normalized to the rendered page
# (0..1), so the same annotation survives zoom and different screen sizes.
WORKSHEET_ANNOTATION_KINDS = frozenset({'text', 'drawing', 'teacher_feedback'})
WORKSHEET_VISIBILITIES = frozenset({'student', 'teacher'})
WORKSHEET_ANNOTATION_MAX_BODY = 2000
WORKSHEET_ANNOTATION_MAX_PAGE = 500

# A10 anonymous presentation. The public token is high entropy, stored only as a
# SHA-256 digest, and expires quickly. Cards carry no student identity, score,
# level, feedback, or class/owner identifier.
ANONYMOUS_DISPLAY_MIN_MINUTES = 5
ANONYMOUS_DISPLAY_MAX_MINUTES = 120
ANONYMOUS_DISPLAY_DEFAULT_MINUTES = 45
ANONYMOUS_DISPLAY_MAX_CARDS = 40
ANONYMOUS_DISPLAY_BODY_LIMIT = 4000
ANONYMOUS_DISPLAY_NOTICE = ('학생 이름·ID·점수·수준·피드백은 표시하지 않습니다. '
                            '답안 내용 자체에 이름이 드러날 수 있으므로 큰 화면에 내보내기 전에 확인해 주세요.')
ANONYMOUS_DISPLAY_EXPIRY_NOTICE = (
    '만료는 삭제가 아닙니다. 만료·종료는 큰 화면 링크의 공개 접근만 막고, 저장된 익명 답안 '
    '사본은 자동으로 삭제되지 않습니다. 세션이 끝나면 종료하고, 기기에 남은 링크·화면 캡처를 '
    '직접 정리해 주세요.')
ANONYMOUS_DISPLAY_WARNINGS = (
    '답안 본문에 학생 이름·학급·학교·연락처 등 개인정보가 없는지 내보내기 전에 직접 확인해 주세요.',
    '링크를 아는 사람은 만료 전까지 답안을 볼 수 있습니다. 큰 화면 밖으로 링크를 공유하지 마세요.',
    '만료는 삭제가 아닙니다. 수업이 끝나면 세션을 종료해 주세요.',
)
ANONYMOUS_DISPLAY_MAX_REDACT_TERMS = 20
ANONYMOUS_DISPLAY_REDACT_TERM_LIMIT = 50
ANONYMOUS_RATE_WINDOW_SECONDS = 300
ANONYMOUS_RATE_MAX_REQUESTS = 180
ANONYMOUS_RATE_FAILURE_WINDOW_SECONDS = 600
ANONYMOUS_RATE_MAX_FAILURES = 40

# A03 weekly timetable and dated activity schedules. These are additive records
# attached to an existing class; they never modify assignments, inquiries, games,
# or announcements. Timetable rows are weekly (weekday + period); dated rows hold
# an explicit ISO timestamp and are never given a guessed date.
SCHEDULE_KINDS = frozenset({'timetable', 'activity', 'game', 'inquiry'})
SCHEDULE_DATED_KINDS = frozenset({'activity', 'game', 'inquiry'})
SCHEDULE_MAX_PERIOD = 12
SCHEDULE_TITLE_LIMIT = 120
SCHEDULE_NOTE_LIMIT = 1000
SCHEDULE_TIME_PATTERN = re.compile(r'^(?:[01]\d|2[0-3]):[0-5]\d$')

# A13 paper-card scan. Student cards carry a high-entropy opaque token, never a
# student name or ID. The server stores only the SHA-256 digest, resolves it for
# an authorized teacher, and consumes the token only when the teacher confirms a
# scanned answer. Answer cards stay class-wide and are not single-use.
PAPER_CARD_MAX_CARDS = 60
PAPER_CARD_MAX_ANSWER = 40
PAPER_CARD_MAX_TITLE = 120
PAPER_CARD_TOKEN_BYTES = 18
PAPER_CARD_NOTICE = (
    '학생 카드의 QR에는 이름·학번 대신 일회용 불투명 토큰만 들어갑니다. '
    '스캔 결과는 교사가 확인하기 전까지 서버에 저장되지 않으며, 확인 시 토큰이 사용 처리됩니다. '
    '잘못 읽음·중복·다른 학급 카드는 결과에 반영하지 말고 원본 카드와 대조해 주세요.')


def paper_card_token_hash(token):
    return hashlib.sha256(str(token).encode('utf-8')).hexdigest()


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


class EssayFeatureMixin:
    def feature_error(self, message, status=400):
        raise self.Error(message, status)

    def feature_text(self, value, label, limit=2000, required=True):
        if not isinstance(value,str) or len(value)>limit or (required and not value.strip()):
            self.feature_error(label+'을 확인해 주세요.')
        return value.strip()

    def initialize_features(self):
        with self.connection() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS essay_library (
                    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id),
                    kind TEXT NOT NULL, title TEXT NOT NULL, document TEXT NOT NULL,
                    archived INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS essay_attachments (
                    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id),
                    problem_id TEXT NOT NULL REFERENCES problems(id), name TEXT NOT NULL,
                    mime TEXT NOT NULL, content BLOB NOT NULL, sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS essay_retake_options (
                    assignment_id TEXT NOT NULL REFERENCES assignments(id),
                    student_id TEXT NOT NULL REFERENCES users(id), regrade INTEGER NOT NULL,
                    PRIMARY KEY(assignment_id,student_id)
                );
                CREATE TABLE IF NOT EXISTS essay_common_receipts (
                    owner_id TEXT NOT NULL, request_id TEXT NOT NULL, response TEXT NOT NULL,
                    PRIMARY KEY(owner_id,request_id)
                );
                CREATE TABLE IF NOT EXISTS essay_policies (
                    owner_id TEXT PRIMARY KEY REFERENCES users(id), document TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS essay_privacy_requests (
                    id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
                    teacher_id TEXT NOT NULL REFERENCES users(id), class_id TEXT NOT NULL REFERENCES classes(id),
                    kind TEXT NOT NULL, body TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
                    response TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS essay_ai_proposals (
                    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id), kind TEXT NOT NULL,
                    assignment_id TEXT NOT NULL REFERENCES assignments(id), student_id TEXT REFERENCES users(id),
                    request_id TEXT NOT NULL, input_json TEXT NOT NULL, result_json TEXT,
                    state TEXT NOT NULL, model TEXT NOT NULL, prompt_version TEXT NOT NULL,
                    error TEXT, created_at TEXT NOT NULL, reviewed_at TEXT,
                    UNIQUE(owner_id,request_id)
                );
                CREATE TABLE IF NOT EXISTS essay_anonymous_displays (
                    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id),
                    assignment_id TEXT NOT NULL REFERENCES assignments(id),
                    class_id TEXT NOT NULL REFERENCES classes(id), title TEXT NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE, cards TEXT NOT NULL,
                    created_at TEXT NOT NULL, expires_at TEXT NOT NULL, revoked_at TEXT
                );
                CREATE INDEX IF NOT EXISTS essay_anonymous_displays_owner
                    ON essay_anonymous_displays(owner_id,assignment_id,created_at);
                CREATE TABLE IF NOT EXISTS essay_anonymous_rate_limits (
                    key_hash TEXT PRIMARY KEY, attempts TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS essay_video_activities (
                    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id),
                    class_id TEXT NOT NULL REFERENCES classes(id), title TEXT NOT NULL,
                    video_url TEXT NOT NULL, rights_confirmed INTEGER NOT NULL DEFAULT 0,
                    prompts_json TEXT NOT NULL, prompt_version INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS essay_video_activities_owner
                    ON essay_video_activities(owner_id,class_id,created_at);
                CREATE TABLE IF NOT EXISTS essay_video_responses (
                    id TEXT PRIMARY KEY, activity_id TEXT NOT NULL REFERENCES essay_video_activities(id),
                    prompt_id TEXT NOT NULL, student_id TEXT NOT NULL REFERENCES users(id),
                    prompt_version INTEGER NOT NULL, position_seconds INTEGER NOT NULL,
                    prompt_text TEXT NOT NULL, response TEXT NOT NULL,
                    video_position_seconds INTEGER, submitted_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(activity_id,prompt_id,student_id,prompt_version)
                );
                CREATE TABLE IF NOT EXISTS essay_worksheet_annotations (
                    id TEXT PRIMARY KEY, author_id TEXT NOT NULL REFERENCES users(id),
                    attachment_id TEXT NOT NULL REFERENCES essay_attachments(id),
                    problem_id TEXT NOT NULL REFERENCES problems(id),
                    page INTEGER NOT NULL, x REAL NOT NULL, y REAL NOT NULL,
                    width REAL, height REAL, kind TEXT NOT NULL, body TEXT NOT NULL,
                    visibility TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS essay_worksheet_annotations_lookup
                    ON essay_worksheet_annotations(attachment_id,problem_id,page);
                CREATE TABLE IF NOT EXISTS essay_class_schedules (
                    id TEXT PRIMARY KEY, class_id TEXT NOT NULL REFERENCES classes(id),
                    owner_id TEXT NOT NULL REFERENCES users(id), kind TEXT NOT NULL,
                    title TEXT NOT NULL, weekday INTEGER, period INTEGER,
                    start_time TEXT, end_time TEXT, starts_at TEXT, ends_at TEXT,
                    activity_id TEXT, notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS essay_class_schedules_slot
                    ON essay_class_schedules(class_id,weekday,period) WHERE kind='timetable';
                CREATE INDEX IF NOT EXISTS essay_class_schedules_class
                    ON essay_class_schedules(class_id,starts_at);
                CREATE TABLE IF NOT EXISTS essay_paper_card_sessions (
                    id TEXT PRIMARY KEY, teacher_id TEXT NOT NULL REFERENCES users(id),
                    class_id TEXT NOT NULL REFERENCES classes(id), assignment_id TEXT,
                    title TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS essay_paper_card_sessions_lookup
                    ON essay_paper_card_sessions(teacher_id,class_id,created_at);
                CREATE TABLE IF NOT EXISTS essay_paper_card_cards (
                    token_hash TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES essay_paper_card_sessions(id),
                    student_id TEXT NOT NULL REFERENCES users(id),
                    student_name TEXT NOT NULL, used_at TEXT, response_id TEXT
                );
                CREATE INDEX IF NOT EXISTS essay_paper_card_cards_session
                    ON essay_paper_card_cards(session_id,student_id);
                CREATE TABLE IF NOT EXISTS essay_paper_card_responses (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL REFERENCES essay_paper_card_sessions(id),
                    token_hash TEXT NOT NULL REFERENCES essay_paper_card_cards(token_hash),
                    student_id TEXT NOT NULL REFERENCES users(id), answer TEXT NOT NULL,
                    idempotency_key TEXT, confirmed_at TEXT NOT NULL,
                    UNIQUE(session_id,idempotency_key)
                );
            ''')

    def problem_data(self, db, problem_id):
        result=super().problem_data(db,problem_id)
        result['attachments']=[dict(r) for r in db.execute('SELECT id,name,mime,sha256,length(content) AS bytes FROM essay_attachments WHERE problem_id=? ORDER BY created_at,id',(problem_id,))]
        return result

    def archived_problems(self, actor):
        with self.connection() as db:
            self.role(db,actor,'teacher')
            return [self.problem_data(db,r['id']) for r in db.execute("SELECT id FROM problems WHERE author_id=? AND status='archived' ORDER BY updated_at DESC",(actor,))]

    def archive_problem(self, actor, payload):
        with self.connection() as db:
            self.role(db,actor,'teacher');p=self.problem_data(db,payload.get('problem_id'))
            if p['author_id']!=actor:self.feature_error('작성한 문제만 보관할 수 있습니다.',403)
            state='draft' if payload.get('restore') is True else 'archived'
            db.execute('UPDATE problems SET status=?,updated_at=? WHERE id=?',(state,stamp(),p['id']))
            self._audit(db,actor,'problem_'+state,'problem',p['id'])
        return {'status':state}

    def problem(self, actor, payload):
        if not isinstance(payload.get('problem'),dict):self.feature_error('문제를 확인해 주세요.')
        previous=payload.get('problem',{}).get('id') or payload.get('clone_from')
        if previous:
            with self.connection() as db:
                self.role(db,actor,'teacher')
                original=self.problem_data(db,previous)
                if original['author_id']!=actor:self.feature_error('본인의 문제만 복제할 수 있습니다.',403)
                if 'learning' in original and payload.get('learning') is None:self.feature_error('학생용 기준을 포함해 복제해 주세요.',409)
        result=super().problem(actor,payload)
        if previous:
            with self.connection() as db:
                for a in db.execute('SELECT * FROM essay_attachments WHERE problem_id=?',(previous,)).fetchall():
                    db.execute('INSERT INTO essay_attachments VALUES (?,?,?,?,?,?,?,?)',(uuid.uuid4().hex,actor,result['id'],a['name'],a['mime'],a['content'],a['sha256'],stamp()))
                result=self.problem_data(db,result['id'])
        return result

    def assignment(self, actor, payload):
        with self.connection() as db:
            p=self.problem_data(db,payload.get('problem_id'))
            if p['status']=='archived':self.feature_error('보관된 문제를 먼저 복원해 주세요.',409)
        return super().assignment(actor,payload)

    # ------------------------------------------------------------------
    # A03 weekly timetable and dated activity schedules
    # ------------------------------------------------------------------
    def _schedule_clock(self, value, label):
        if value in (None, ''):
            return None
        if not isinstance(value, str) or not SCHEDULE_TIME_PATTERN.match(value):
            self.feature_error(label + '을 HH:MM 형식으로 입력해 주세요.')
        return value

    def _schedule_timestamp(self, value, label, required=False):
        if value in (None, ''):
            if required:
                self.feature_error(label + '을 입력해 주세요.')
            return None
        if not isinstance(value, str) or len(value) > 40:
            self.feature_error(label + '을 확인해 주세요.')
        try:
            parsed = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
        except ValueError:
            self.feature_error(label + '을 ISO 8601 형식으로 입력해 주세요.')
        if parsed.tzinfo is None:
            self.feature_error(label + '에는 시간대를 포함해 주세요.')
        return parsed.astimezone(timezone.utc).isoformat(timespec='seconds')

    def _schedule_view(self, row):
        item = dict(row)
        item.pop('owner_id', None)
        item['class_name'] = item.pop('class_name', '') or ''
        return item

    def _schedule_teacher_class_ids(self, db, actor):
        class_ids = []
        for room in db.execute("SELECT id FROM classes WHERE status='active' ORDER BY created_at"):
            try:
                self.class_access(db, actor, room['id'], 'read')
            except self.Error:
                continue
            class_ids.append(room['id'])
        return class_ids

    def list_class_schedules(self, actor, class_id=None):
        """Read timetable/dated schedules for a teacher or an active student.

        Teachers only see classes they can read; students only classes where they
        have an active membership. Missing values are returned as-is so the UI can
        show ``미정`` instead of inventing a date.
        """
        class_id = (class_id or '').strip() or None
        with self.connection() as db:
            user = db.execute("SELECT role FROM users WHERE id=? AND status='active'", (actor,)).fetchone()
            if not user:
                self.feature_error('로그인이 필요합니다.', 401)
            teacher = user['role'] == 'teacher'
            if teacher:
                class_ids = [class_id] if class_id else self._schedule_teacher_class_ids(db, actor)
                if class_id:
                    self.class_access(db, actor, class_id, 'read')
            else:
                if class_id:
                    member = db.execute(
                        "SELECT 1 FROM class_members m JOIN classes c ON c.id=m.class_id "
                        "WHERE m.class_id=? AND m.student_id=? AND m.status='active' AND c.status='active'",
                        (class_id, actor)).fetchone()
                    if not member:
                        self.feature_error('이 학급의 일정을 볼 권한이 없습니다.', 403)
                    class_ids = [class_id]
                else:
                    class_ids = [row['class_id'] for row in db.execute(
                        "SELECT m.class_id FROM class_members m JOIN classes c ON c.id=m.class_id "
                        "WHERE m.student_id=? AND m.status='active' AND c.status='active' "
                        "ORDER BY c.created_at", (actor,))]
            if not class_ids:
                return {'entries': [], 'classes': [], 'limits': self._schedule_limits()}
            placeholders = ','.join('?' for _ in class_ids)
            rows = [self._schedule_view(row) for row in db.execute(
                "SELECT s.*,c.name AS class_name FROM essay_class_schedules s "
                "JOIN classes c ON c.id=s.class_id WHERE s.class_id IN (" + placeholders + ") "
                "ORDER BY s.kind,s.weekday,s.period,s.starts_at,s.created_at", class_ids)]
            rooms = [{'id': row['id'], 'name': row['name']} for row in db.execute(
                "SELECT id,name FROM classes WHERE id IN (" + placeholders + ") ORDER BY created_at", class_ids)]
        return {'entries': rows, 'classes': rooms, 'limits': self._schedule_limits()}

    def _schedule_limits(self):
        return {'max_period': SCHEDULE_MAX_PERIOD, 'title_limit': SCHEDULE_TITLE_LIMIT,
                'note_limit': SCHEDULE_NOTE_LIMIT,
                'kinds': sorted(SCHEDULE_KINDS),
                'dated_kinds': sorted(SCHEDULE_DATED_KINDS)}

    def save_class_schedule(self, actor, payload):
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        kind = payload.get('kind')
        if kind not in SCHEDULE_KINDS:
            self.feature_error('일정 종류를 확인해 주세요.')
        title = self.feature_text(payload.get('title'), '일정 제목', SCHEDULE_TITLE_LIMIT)
        notes = payload.get('notes') or ''
        if not isinstance(notes, str) or len(notes) > SCHEDULE_NOTE_LIMIT:
            self.feature_error('일정 메모를 확인해 주세요.')
        entry_id = (payload.get('id') or '').strip() or None
        if entry_id and (not isinstance(entry_id, str) or len(entry_id) > 128):
            self.feature_error('일정 ID를 확인해 주세요.')

        weekday = period = None
        start_time = end_time = starts_at = ends_at = activity_id = None
        if kind == 'timetable':
            if type(payload.get('weekday')) is not int or not 1 <= payload['weekday'] <= 7:
                self.feature_error('요일을 월요일부터 일요일 사이에서 선택해 주세요.')
            if type(payload.get('period')) is not int or not 1 <= payload['period'] <= SCHEDULE_MAX_PERIOD:
                self.feature_error('교시를 1~%d 사이에서 선택해 주세요.' % SCHEDULE_MAX_PERIOD)
            weekday, period = payload['weekday'], payload['period']
            start_time = self._schedule_clock(payload.get('start_time'), '시작 시각')
            end_time = self._schedule_clock(payload.get('end_time'), '종료 시각')
            if (start_time is None) != (end_time is None):
                self.feature_error('시간표 시작과 종료 시각을 함께 입력해 주세요.')
            if start_time and end_time <= start_time:
                self.feature_error('종료 시각은 시작 시각 이후여야 합니다.')
            activity_id = (payload.get('activity_id') or '').strip()[:128] or None
        else:
            starts_at = self._schedule_timestamp(payload.get('starts_at'), '일정 시작 시각', True)
            ends_at = self._schedule_timestamp(payload.get('ends_at'), '일정 종료 시각')
            if ends_at and ends_at <= starts_at:
                self.feature_error('일정 종료 시각은 시작 시각 이후여야 합니다.')
            activity_id = (payload.get('activity_id') or '').strip()[:128] or None
            if activity_id and not isinstance(payload.get('activity_id'), str):
                self.feature_error('연결 활동 ID를 확인해 주세요.')

        with self.connection() as db:
            self.class_access(db, actor, class_id, 'assign')
            existing = None
            if entry_id:
                existing = db.execute('SELECT * FROM essay_class_schedules WHERE id=?', (entry_id,)).fetchone()
                if not existing:
                    self.feature_error('수정할 일정을 찾을 수 없습니다.', 404)
                if existing['class_id'] != class_id:
                    self.feature_error('일정의 학급을 변경할 수 없습니다.', 409)
            if kind == 'timetable':
                duplicate = db.execute(
                    "SELECT id FROM essay_class_schedules WHERE class_id=? AND kind='timetable' "
                    "AND weekday=? AND period=? AND id<>?",
                    (class_id, weekday, period, entry_id or '')).fetchone()
                if duplicate:
                    self.feature_error('같은 요일·교시에 이미 일정이 있습니다.', 409)
            else:
                for row in db.execute(
                        "SELECT id,kind,starts_at,title,activity_id FROM essay_class_schedules "
                        "WHERE class_id=? AND kind=? AND starts_at=? AND id<>?",
                        (class_id, kind, starts_at, entry_id or '')):
                    same_reference = bool(activity_id) and row['activity_id'] == activity_id
                    if same_reference or (not activity_id and row['title'] == title):
                        self.feature_error('같은 시각에 동일한 일정이 이미 있습니다.', 409)
            now = stamp()
            if existing:
                db.execute(
                    "UPDATE essay_class_schedules SET kind=?,title=?,weekday=?,period=?,start_time=?,"
                    "end_time=?,starts_at=?,ends_at=?,activity_id=?,notes=?,updated_at=? WHERE id=?",
                    (kind, title, weekday, period, start_time, end_time, starts_at, ends_at,
                     activity_id, notes, now, entry_id))
                saved_id = entry_id
            else:
                saved_id = uuid.uuid4().hex
                db.execute(
                    "INSERT INTO essay_class_schedules VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (saved_id, class_id, actor, kind, title, weekday, period, start_time, end_time,
                     starts_at, ends_at, activity_id, notes, now, now))
            self._audit(db, actor, 'schedule_save', 'class', class_id,
                        {'schedule_id': saved_id, 'kind': kind})
            row = db.execute(
                "SELECT s.*,c.name AS class_name FROM essay_class_schedules s "
                "JOIN classes c ON c.id=s.class_id WHERE s.id=?", (saved_id,)).fetchone()
        return {'id': saved_id, 'entry': self._schedule_view(row)}

    def delete_class_schedule(self, actor, payload):
        class_id = self.feature_text(payload.get('class_id'), '학급 ID', 64)
        entry_id = self.feature_text(payload.get('id'), '일정 ID', 128)
        with self.connection() as db:
            self.class_access(db, actor, class_id, 'assign')
            row = db.execute('SELECT * FROM essay_class_schedules WHERE id=? AND class_id=?',
                             (entry_id, class_id)).fetchone()
            if not row:
                self.feature_error('삭제할 일정을 찾을 수 없습니다.', 404)
            db.execute('DELETE FROM essay_class_schedules WHERE id=?', (entry_id,))
            self._audit(db, actor, 'schedule_delete', 'class', class_id,
                        {'schedule_id': entry_id, 'kind': row['kind']})
        return {'id': entry_id, 'status': 'deleted'}


    def library(self, actor, kind):
        if kind not in {'rubric','phrase'}:self.feature_error('문구/템플릿 종류를 확인해 주세요.')
        with self.connection() as db:
            self.role(db,actor,'teacher')
            return [dict(r,document=json.loads(r['document'])) for r in db.execute('SELECT * FROM essay_library WHERE owner_id=? AND kind=? AND archived=0 ORDER BY created_at DESC',(actor,kind))]

    def library_save(self, actor, payload):
        kind=payload.get('kind');title=self.feature_text(payload.get('title'),'이름',200)
        document=payload.get('document')
        if not isinstance(document,dict):self.feature_error('문구/템플릿 내용을 확인해 주세요.')
        if kind=='phrase':document={'body':self.feature_text((document or {}).get('body'),'피드백',10000)}
        elif kind=='rubric':
            if not isinstance(document,dict) or not isinstance(document.get('rubrics'),list) or not 1<=len(document['rubrics'])<=30:self.feature_error('평가 기준 템플릿을 확인해 주세요.')
            if document.get('evaluation_mode','score') not in {'score','level','feedback'}:self.feature_error('템플릿 평가 방식을 확인해 주세요.')
            for r in document['rubrics']:
                if not isinstance(r,dict):self.feature_error('평가 요소를 확인해 주세요.')
                self.feature_text(r.get('label'),'평가 요소',200)
                self.feature_text(r.get('student_description',''),'학생용 기준',2000,False)
                if type(r.get('max_score')) is not int or not 0<=r['max_score']<=1000:self.feature_error('템플릿 배점을 확인해 주세요.')
                guide=r.get('level_guide',{})
                if isinstance(guide,str):
                    try:guide=json.loads(guide);r['level_guide']=guide
                    except ValueError:self.feature_error('수준 기준을 확인해 주세요.')
                if not isinstance(guide,dict) or any(not str(k).isdigit() or int(k)>r['max_score'] or not isinstance(v,str) or len(v)>2000 for k,v in guide.items()):self.feature_error('수준 기준을 확인해 주세요.')
        else:self.feature_error('템플릿 종류를 확인해 주세요.')
        encoded=json.dumps(document,ensure_ascii=False)
        if len(encoded)>40000:self.feature_error('템플릿이 너무 큽니다.')
        with self.connection() as db:
            self.role(db,actor,'teacher');key=payload.get('id') or uuid.uuid4().hex
            if payload.get('id') and not db.execute('SELECT 1 FROM essay_library WHERE id=? AND owner_id=? AND kind=?',(key,actor,kind)).fetchone():self.feature_error('본인의 문구/템플릿만 변경할 수 있습니다.',403)
            db.execute('INSERT INTO essay_library VALUES (?,?,?,?,?,0,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,document=excluded.document,archived=0',(key,actor,kind,title,encoded,stamp()))
            self._audit(db,actor,'library_save','library',key)
        return {'id':key}

    def library_archive(self, actor, payload):
        with self.connection() as db:
            self.role(db,actor,'teacher')
            if not db.execute('SELECT 1 FROM essay_library WHERE id=? AND owner_id=?',(payload.get('id'),actor)).fetchone():self.feature_error('본인의 자료만 보관할 수 있습니다.',403)
            db.execute('UPDATE essay_library SET archived=1 WHERE id=?',(payload['id'],))
            self._audit(db,actor,'library_archive','library',payload['id'])
        return {'status':'archived'}

    def attachment_add(self, actor, payload):
        name=self.feature_text(payload.get('name'),'파일 이름',150)
        if any(c in name for c in '/\\\r\n\x00') or name.startswith('.'):self.feature_error('파일 이름을 확인해 주세요.')
        try:content=base64.b64decode(payload.get('base64',''),validate=True)
        except (ValueError,binascii.Error):self.feature_error('파일 형식을 확인해 주세요.')
        if not 0<len(content)<=2*1024*1024:self.feature_error('첨부는 파일당 2MB 이내입니다.',413)
        mime=payload.get('mime');suffix=name.rsplit('.',1)[-1].lower()
        valid=(mime=='image/png' and suffix=='png' and content.startswith(b'\x89PNG\r\n\x1a\n') and len(content)>=24) or (mime=='image/jpeg' and suffix in {'jpg','jpeg'} and content.startswith(b'\xff\xd8\xff') and content.endswith(b'\xff\xd9')) or (mime=='application/pdf' and suffix=='pdf' and content.startswith(b'%PDF-'))
        if mime=='text/plain' and suffix=='txt':
            try:content.decode('utf-8');valid=True
            except UnicodeError:valid=False
        if not valid:self.feature_error('PNG/JPEG/PDF/UTF-8 TXT만 첨부할 수 있습니다. 확장자와 실제 형식이 일치해야 합니다.')
        with self.connection() as db:
            self.role(db,actor,'teacher');p=self.problem_data(db,payload.get('problem_id'))
            if p['author_id']!=actor:self.feature_error('본인의 문제만 첨부할 수 있습니다.',403)
            if len(p['attachments'])>=5:self.feature_error('문제당 첨부는 5개까지입니다.')
            key=uuid.uuid4().hex;db.execute('INSERT INTO essay_attachments VALUES (?,?,?,?,?,?,?,?)',(key,actor,p['id'],name,mime,content,hashlib.sha256(content).hexdigest(),stamp()))
            self._audit(db,actor,'attachment_add','problem',p['id'],{'attachment_id':key})
        return {'id':key,'name':name}

    def attachment(self, actor, attachment_id, assignment_id=None):
        with self.connection() as db:
            user=db.execute("SELECT * FROM users WHERE id=? AND status='active'",(actor,)).fetchone()
            if not user:self.feature_error('로그인이 필요합니다.',401)
            a=db.execute('SELECT * FROM essay_attachments WHERE id=?',(attachment_id,)).fetchone()
            if not a:self.feature_error('첨부를 찾을 수 없습니다.',404)
            if user['role']=='teacher' and a['owner_id']==actor:return dict(a)
            if user['role']=='teacher' and assignment_id:
                assigned=self.assignment_access(db,actor,assignment_id)
                if attachment_id in {x['id'] for x in self.snapshot(db,assigned).get('attachments',[])}:return dict(a)
            if user['role']=='student' and assignment_id:
                assigned=self.assigned(db,actor,assignment_id)
                if attachment_id in {x['id'] for x in self.snapshot(db,assigned).get('attachments',[])}:return dict(a)
            self.feature_error('배정된 과제의 첨부만 볼 수 있습니다.',403)

    def retake(self, actor, payload):
        aid=payload.get('assignment_id');allowed=payload.get('allowed') is True
        with self.connection() as db:
            a=db.execute('SELECT * FROM assignments WHERE id=?',(aid,)).fetchone()
            if not a:self.feature_error('과제를 찾을 수 없습니다.',404)
            self.assignment_access(db,actor,aid,'assign')
            if allowed and a['status']=='ended':self.feature_error('종료된 과제를 먼저 다시 진행해 주세요.',409)
            targets=[payload['student_id']] if payload.get('student_id') else [r['student_id'] for r in db.execute("SELECT m.student_id FROM class_members m JOIN users u ON u.id=m.student_id WHERE m.class_id=? AND m.status='active' AND u.status='active' AND (? IS NULL OR m.student_id=?)",(a['class_id'],a['student_id'],a['student_id']))]
            # Validate every target first, then update all permissions atomically.
            for student in targets:self.assigned(db,student,aid)
            due=None
            if payload.get('due_at'):
                from .essay_service import date
                due=date(payload['due_at'])
            for student in targets:
                old=db.execute('SELECT due_at FROM essay_exceptions WHERE assignment_id=? AND student_id=?',(aid,student)).fetchone()
                db.execute('INSERT OR REPLACE INTO essay_exceptions VALUES (?,?,?,?)',(aid,student,due if due else (old['due_at'] if old else None),int(allowed)))
                if allowed:db.execute("UPDATE answers SET submission_status='revision_allowed',grading_status='ungraded' WHERE assignment_id=? AND student_id=? AND submission_status IN ('submitted','resubmission_complete')",(aid,student))
                db.execute('INSERT OR REPLACE INTO essay_retake_options VALUES (?,?,?)',(aid,student,int(payload.get('regrade',True) is not False)))
                if not allowed:
                    db.execute("UPDATE answers SET submission_status=CASE WHEN (SELECT submitted_at FROM answer_versions v WHERE v.answer_id=answers.id AND v.version=answers.current_version) IS NULL THEN 'revision_allowed' WHEN (SELECT count(*) FROM answer_versions v WHERE v.answer_id=answers.id AND v.submitted_at IS NOT NULL)>1 THEN 'resubmission_complete' ELSE 'submitted' END WHERE assignment_id=? AND student_id=? AND submitted_at IS NOT NULL",(aid,student))
                self._audit(db,actor,'retake_permission','assignment',aid,{'student_id':student,'allowed':allowed,'regrade':payload.get('regrade',True)})
        return {'students':len(targets),'allowed':allowed}

    def save(self, actor, payload):
        previous_grade=None
        with self.connection() as db:
            replay=bool(payload.get('request_id') and db.execute('SELECT 1 FROM essay_receipts WHERE actor_id=? AND request_id=?',(actor,payload['request_id'])).fetchone())
            answer=db.execute('SELECT * FROM answers WHERE assignment_id=? AND student_id=?',(payload.get('assignment_id'),actor)).fetchone()
            if not replay and answer and answer['submitted_at'] and answer['submission_status'] not in {'submitted','resubmission_complete'}:
                ex=db.execute('SELECT allow_resubmission FROM essay_exceptions WHERE assignment_id=? AND student_id=?',(payload['assignment_id'],actor)).fetchone()
                if not ex or not ex['allow_resubmission']:self.feature_error('재제출 허용이 종료되었습니다.',409)
                setting=db.execute('SELECT regrade FROM essay_retake_options WHERE assignment_id=? AND student_id=?',(payload['assignment_id'],actor)).fetchone()
                if payload.get('submit') is True and setting and not setting['regrade']:
                    g=db.execute('SELECT g.*,f.body FROM grading_results g JOIN answer_versions v ON v.id=g.answer_version_id JOIN feedback f ON f.grading_id=g.id WHERE v.answer_id=? AND v.submitted_at IS NOT NULL AND g.confirmed=1 ORDER BY v.version DESC,g.rowid DESC LIMIT 1',(answer['id'],)).fetchone()
                    if g:previous_grade=dict(g,scores={r['rubric_id']:r['score'] for r in db.execute('SELECT * FROM grading_scores WHERE grading_id=?',(g['id'],))})
        result=super().save(actor,payload)
        if previous_grade and result['status']=='resubmission_complete':
            detail=self.detail(actor,payload['assignment_id'])
            if detail['version']['version']==result['version']:
                with self.read_connection() as db:
                    owner=db.execute('SELECT teacher_id FROM classes WHERE id=?',(detail['assignment']['class_id'],)).fetchone()['teacher_id']
                self.grade(owner,{'answer_version_id':detail['version']['id'],'scores':previous_grade['scores'],'feedback':previous_grade['body'],'level':previous_grade['level'],'confirm':True})
            # The teacher's no-regrade choice preserves the evaluation, never automatic publication.
        return result

    def compare(self, actor, assignment_id, student_id=None):
        with self.connection() as db:
            user=db.execute("SELECT role FROM users WHERE id=? AND status='active'",(actor,)).fetchone()
            if not user:self.feature_error('로그인이 필요합니다.',401)
            if user['role']=='teacher':
                a=db.execute('SELECT * FROM assignments WHERE id=?',(assignment_id,)).fetchone()
                if not a:self.feature_error('과제를 찾을 수 없습니다.',404)
                self.assignment_access(db,actor,assignment_id);sid=student_id
            else:self.assigned(db,actor,assignment_id);sid=actor
            rows=[dict(r) for r in db.execute('SELECT v.* FROM answer_versions v JOIN answers a ON a.id=v.answer_id WHERE a.assignment_id=? AND a.student_id=? AND v.submitted_at IS NOT NULL ORDER BY v.version',(assignment_id,sid))]
            for r in rows:r['result']=self.public_result(db,r['id'])
        if not rows:return {'versions':[],'diff':[]}
        left,right=rows[0]['body'],rows[-1]['body'];tokens=lambda s:re.findall(r'\S+|\s+',s)
        a,b=tokens(left),tokens(right)
        if len(a)+len(b)>5000:a,b=[left],[right]
        changes=[{'kind':kind,'before':''.join(a[i:j]),'after':''.join(b[k:l])} for kind,i,j,k,l in difflib.SequenceMatcher(a=a,b=b).get_opcodes()]
        return {'versions':rows,'diff':changes}

    def anonymous_display_not_found(self):
        self.feature_error('익명 표시 세션을 찾을 수 없거나 만료되었습니다.',404)

    def _anonymous_display_status(self, row, now=None):
        if row.get('revoked_at'):
            return 'revoked'
        return 'expired' if (row.get('expires_at') or '') <= (now or stamp()) else 'active'

    def _anonymous_client_key(self, client_ip):
        value = client_ip if isinstance(client_ip, str) else ''
        value = value.strip()[:64]
        return value or 'unknown'

    def _anonymous_rate_limit(self, db, key, window_seconds, max_attempts):
        """Persistent SQLite rate limit; survives a server restart.

        Only a SHA-256 hash of the bucket key (client address or token) is stored.
        """
        now = time.time()
        key_hash = hashlib.sha256(('anonymous:' + str(key)).encode('utf-8')).hexdigest()
        row = db.execute(
            'SELECT attempts FROM essay_anonymous_rate_limits WHERE key_hash=?', (key_hash,)
        ).fetchone()
        attempts = []
        if row:
            try:
                stored = json.loads(row['attempts'] or '[]')
            except (TypeError, ValueError):
                stored = []
            attempts = [float(value) for value in stored
                        if isinstance(value, (int, float)) and not isinstance(value, bool)]
        attempts = [value for value in attempts if 0 <= now - value < window_seconds]
        if len(attempts) >= max_attempts:
            raise self.Error('익명 화면 요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.', 429)
        attempts.append(now)
        db.execute(
            'INSERT INTO essay_anonymous_rate_limits(key_hash,attempts,updated_at) '
            'VALUES (?,?,?) ON CONFLICT(key_hash) DO UPDATE SET '
            'attempts=excluded.attempts,updated_at=excluded.updated_at',
            (key_hash, json.dumps(attempts), stamp()))
        return len(attempts)

    def _anonymous_redact_terms(self, value):
        if value is None:
            return []
        if not isinstance(value, list) or len(value) > ANONYMOUS_DISPLAY_MAX_REDACT_TERMS:
            self.feature_error('가릴 낱말은 20개까지 입력할 수 있습니다.')
        terms, seen = [], set()
        for raw in value:
            if not isinstance(raw, str):
                self.feature_error('가릴 낱말을 확인해 주세요.')
            term = ' '.join(raw.split()).strip()
            if not term:
                continue
            if len(term) > ANONYMOUS_DISPLAY_REDACT_TERM_LIMIT:
                self.feature_error('가릴 낱말은 하나당 50자 이내로 입력해 주세요.')
            key = term.casefold()
            if key in seen:
                continue
            seen.add(key)
            terms.append(term)
        return sorted(terms, key=len, reverse=True)

    def _anonymous_redact(self, text, terms):
        result = text if isinstance(text, str) else ''
        count = 0
        for term in terms:
            result, replaced = re.subn(re.escape(term), '○○', result, flags=re.IGNORECASE)
            count += replaced
        return result, count

    def _anonymous_display_card(self, body):
        text=body if isinstance(body,str) else ''
        text=text.strip()
        truncated=len(text)>ANONYMOUS_DISPLAY_BODY_LIMIT
        if truncated:text=text[:ANONYMOUS_DISPLAY_BODY_LIMIT].rstrip()+'…'
        return {'body':text,'word_count':len(text.split()),'truncated':truncated}

    def _anonymous_display_public_cards(self, cards):
        safe=[]
        for card in cards if isinstance(cards,list) else []:
            if not isinstance(card,dict):continue
            body=card.get('body') if isinstance(card.get('body'),str) else ''
            label=card.get('label') if isinstance(card.get('label'),str) else '답안'
            safe.append({'label':label,'body':body,
                         'word_count':card.get('word_count') if type(card.get('word_count')) is int else len(body.split()),
                         'truncated':card.get('truncated') is True})
        return safe

    def _anonymous_display_session_row(self, row, now=None):
        try:
            cards=json.loads(row.get('cards') or '[]')
        except (TypeError,ValueError):
            cards=[]
        return {'id':row['id'],'assignment_id':row['assignment_id'],'title':row['title'],
                'status':self._anonymous_display_status(row,now),'card_count':len(cards),
                'created_at':row['created_at'],'expires_at':row['expires_at'],
                'revoked_at':row.get('revoked_at')}

    def _anonymous_candidates(self, db, actor, assignment_id):
        assignment=self.assignment_access(db,actor,assignment_id,'analyze')
        problem=self.snapshot(db,assignment)
        members=[dict(r) for r in db.execute(
            "SELECT u.id AS student_id,u.display_name AS name,m.number "
            "FROM class_members m JOIN users u ON u.id=m.student_id "
            "WHERE m.class_id=? AND m.status='active' "
            "ORDER BY CAST(m.number AS INTEGER),u.display_name",(assignment['class_id'],))]
        candidates={}
        for member in members:
            sid=member['student_id']
            if assignment.get('student_id') and assignment['student_id']!=sid:continue
            row=db.execute(
                "SELECT v.id,v.version,v.body,v.submitted_at "
                "FROM answers a JOIN answer_versions v ON v.answer_id=a.id "
                "WHERE a.assignment_id=? AND a.student_id=? "
                "AND a.submission_status IN ('submitted','resubmission_complete') "
                "AND v.version=a.current_version AND v.submitted_at IS NOT NULL",
                (assignment_id,sid)).fetchone()
            if not row:continue
            body=row['body'] if isinstance(row['body'],str) else ''
            if not body.strip():continue
            card=self._anonymous_display_card(body)
            candidates[sid]={'student_id':sid,'name':member['name'] or '학생',
                             'number':member['number'] or '','version':row['version'],
                             'submitted_at':row['submitted_at'],'body':body,
                             'word_count':card['word_count'],'truncated':card['truncated']}
        return assignment,problem,candidates

    def anonymous_compare(self, actor, assignment_id):
        """Teacher-only candidate list. Bodies are intentionally not returned here."""
        with self.connection() as db:
            assignment,problem,candidates=self._anonymous_candidates(db,actor,assignment_id)
            sessions=[self._anonymous_display_session_row(dict(row)) for row in db.execute(
                "SELECT * FROM essay_anonymous_displays WHERE owner_id=? AND assignment_id=? "
                "ORDER BY created_at DESC LIMIT 20",(actor,assignment_id))]
        return {
            'assignment':{'id':assignment['id']},
            'problem':{'title':problem.get('title') or '과제',
                       'question_type':problem.get('question_type','essay') or 'essay'},
            'candidates':sorted(candidates.values(),key=lambda c:(int(c['number']) if str(c['number']).isdigit() else 9999,c['name'])),
            'sessions':sessions,
            'limits':{'min_minutes':ANONYMOUS_DISPLAY_MIN_MINUTES,
                      'max_minutes':ANONYMOUS_DISPLAY_MAX_MINUTES,
                      'default_minutes':ANONYMOUS_DISPLAY_DEFAULT_MINUTES,
                      'max_cards':ANONYMOUS_DISPLAY_MAX_CARDS},
            'notice':ANONYMOUS_DISPLAY_NOTICE,
            'expiry_notice':ANONYMOUS_DISPLAY_EXPIRY_NOTICE,
            'warnings':list(ANONYMOUS_DISPLAY_WARNINGS),
            'redaction_note':('선택한 답안에서 가릴 낱말을 지정하면 저장·표시되는 사본에서 ○○로 바꿉니다. '
                              '원본 답안은 바뀌지 않습니다.'),
        }

    def create_anonymous_display(self, actor, payload):
        assignment_id=self.feature_text(payload.get('assignment_id'),'과제 ID',128)
        raw_ids=payload.get('student_ids')
        if not isinstance(raw_ids,list) or not 1<=len(raw_ids)<=ANONYMOUS_DISPLAY_MAX_CARDS:
            self.feature_error('표시할 답안을 1~40개 선택해 주세요.')
        student_ids=[]
        for value in raw_ids:
            if not isinstance(value,str) or not value.strip() or value.strip() in student_ids:
                self.feature_error('표시할 학생 선택을 확인해 주세요.')
            student_ids.append(value.strip())
        title=payload.get('title') or ''
        if not isinstance(title,str) or len(title)>120:
            self.feature_error('표시 제목을 120자 이내로 입력해 주세요.')
        try:minutes=int(payload.get('expires_minutes',ANONYMOUS_DISPLAY_DEFAULT_MINUTES))
        except (TypeError,ValueError):minutes=-1
        if not ANONYMOUS_DISPLAY_MIN_MINUTES<=minutes<=ANONYMOUS_DISPLAY_MAX_MINUTES:
            self.feature_error('공개 시간은 5~120분 사이에서 선택해 주세요.')
        redact_terms=self._anonymous_redact_terms(payload.get('redact_terms'))
        with self.connection() as db:
            assignment,problem,candidates=self._anonymous_candidates(db,actor,assignment_id)
            if any(sid not in candidates for sid in student_ids):
                self.feature_error('선택한 학생 중 제출한 답안이 없는 학생이 있습니다.')
            cards=[];redacted_count=0
            for sid in student_ids:
                body,replaced=self._anonymous_redact(candidates[sid]['body'],redact_terms)
                redacted_count+=replaced
                cards.append(self._anonymous_display_card(body))
            random.SystemRandom().shuffle(cards)
            for index,card in enumerate(cards,1):card['label']='답안 '+str(index)
            title=title.strip() or ((problem.get('title') or '과제')+' 익명 답안')
            token=secrets.token_urlsafe(32)
            display_id=uuid.uuid4().hex
            created=stamp()
            expires=(datetime.now(timezone.utc)+timedelta(minutes=minutes)).isoformat(timespec='seconds')
            db.execute(
                "INSERT INTO essay_anonymous_displays"
                "(id,owner_id,assignment_id,class_id,title,token_hash,cards,created_at,expires_at,revoked_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,NULL)",
                (display_id,actor,assignment_id,assignment['class_id'],title[:120],
                 hashlib.sha256(token.encode('utf-8')).hexdigest(),
                 json.dumps(cards,ensure_ascii=False),created,expires))
            self._audit(db,actor,'anonymous_display_create','assignment',assignment_id,
                        {'display_id':display_id,'card_count':len(cards),'expires_at':expires,
                         'redacted_count':redacted_count})
        return {'id':display_id,'token':token,'title':title[:120],'expires_at':expires,
                'card_count':len(cards),'cards':self._anonymous_display_public_cards(cards),
                'notice':ANONYMOUS_DISPLAY_NOTICE,
                'expiry_notice':ANONYMOUS_DISPLAY_EXPIRY_NOTICE,
                'warnings':list(ANONYMOUS_DISPLAY_WARNINGS),
                'redacted_count':redacted_count,
                'redaction_applied':bool(redact_terms)}

    def list_anonymous_displays(self, actor, assignment_id=None):
        with self.connection() as db:
            self.role(db,actor,'teacher')
            if assignment_id:self.assignment_access(db,actor,assignment_id,'analyze')
            sql=("SELECT * FROM essay_anonymous_displays WHERE owner_id=?"
                 +(" AND assignment_id=?" if assignment_id else "")
                 +" ORDER BY created_at DESC LIMIT 20")
            rows=db.execute(sql,((actor,assignment_id) if assignment_id else (actor,))).fetchall()
            now=stamp()
            items=[self._anonymous_display_session_row(dict(row),now) for row in rows]
        return {'items':items,'notice':'세션 토큰은 만든 직후 한 번만 표시되며 이 목록에는 다시 나오지 않습니다.',
                'expiry_notice':ANONYMOUS_DISPLAY_EXPIRY_NOTICE}

    def revoke_anonymous_display(self, actor, payload):
        display_id=self.feature_text(payload.get('id'),'표시 ID',128)
        with self.connection() as db:
            self.role(db,actor,'teacher')
            row=db.execute('SELECT * FROM essay_anonymous_displays WHERE id=?',(display_id,)).fetchone()
            if not row:self.anonymous_display_not_found()
            if row['owner_id']!=actor:
                self.feature_error('이 익명 표시 세션을 종료할 권한이 없습니다.',403)
            revoked=row['revoked_at']
            if not revoked:
                revoked=stamp()
                db.execute('UPDATE essay_anonymous_displays SET revoked_at=? WHERE id=?',(revoked,display_id))
                self._audit(db,actor,'anonymous_display_revoke','assignment',row['assignment_id'],
                            {'display_id':display_id})
        return {'id':display_id,'status':'revoked','revoked_at':revoked}

    def _anonymous_count_failure(self, client):
        with self.connection() as db:
            self._anonymous_rate_limit(db, 'fail:' + client,
                                       ANONYMOUS_RATE_FAILURE_WINDOW_SECONDS,
                                       ANONYMOUS_RATE_MAX_FAILURES)

    def public_anonymous_compare(self, token, client_ip=None):
        """Unauthenticated, read-only, no-store presentation payload.

        Never returns a student ID, name, score, level, feedback, class ID,
        assignment ID, owner ID, or the stored session ID. Request and failure
        counters are stored in SQLite so a restart cannot reset the limit.
        """
        client = self._anonymous_client_key(client_ip)
        with self.connection() as db:
            self._anonymous_rate_limit(db, 'request:' + client,
                                       ANONYMOUS_RATE_WINDOW_SECONDS,
                                       ANONYMOUS_RATE_MAX_REQUESTS)
        if not isinstance(token, str) or not 5 <= len(token) <= 200:
            self._anonymous_count_failure(client)
            self.anonymous_display_not_found()
        token_hash = hashlib.sha256(token.encode('utf-8')).hexdigest()
        with self.read_connection() as db:
            row = db.execute('SELECT * FROM essay_anonymous_displays WHERE token_hash=?',
                             (token_hash,)).fetchone()
        if not row:
            self._anonymous_count_failure(client)
            self.anonymous_display_not_found()
        row = dict(row)
        if self._anonymous_display_status(row) != 'active':
            self._anonymous_count_failure(client)
            self.anonymous_display_not_found()
        try:
            cards = json.loads(row['cards'])
        except (TypeError, ValueError):
            cards = []
        return {'title': row['title'], 'created_at': row['created_at'],
                'expires_at': row['expires_at'],
                'cards': self._anonymous_display_public_cards(cards),
                'notice': ANONYMOUS_DISPLAY_NOTICE}

    # --------------------------------------------------------------------------
    # A11 Video timestamp prompts and per-student responses
    # --------------------------------------------------------------------------
    def _video_link(self, value):
        if not isinstance(value,str) or len(value)>2000 or any(ch in value for ch in ' \t\r\n'):
            self.feature_error('영상 주소를 확인해 주세요.')
        value=value.strip()
        parts=urlsplit(value)
        if (parts.scheme.lower()!='https' or not parts.hostname
                or parts.username is not None or parts.password is not None):
            self.feature_error('HTTPS 영상 주소만 사용할 수 있습니다.')
        return value

    def _video_seconds(self, value, label, required=False):
        if value in (None,'') and not required:return None
        if isinstance(value,bool):
            self.feature_error(label+'을 0~86400초 사이로 입력해 주세요.')
        try:seconds=int(value)
        except (TypeError,ValueError):self.feature_error(label+'을 0~86400초 사이로 입력해 주세요.')
        if not 0<=seconds<=VIDEO_ACTIVITY_MAX_SECONDS:
            self.feature_error(label+'을 0~86400초 사이로 입력해 주세요.')
        return seconds

    def _video_prompts(self, raw):
        if not isinstance(raw,list) or not 1<=len(raw)<=VIDEO_ACTIVITY_MAX_PROMPTS:
            self.feature_error('영상 질문을 1~20개 입력해 주세요.')
        prompts=[];seen=set()
        for index,item in enumerate(raw,1):
            if not isinstance(item,dict):self.feature_error(f'{index}번째 질문 형식을 확인해 주세요.')
            text=self.feature_text(item.get('prompt'),f'{index}번째 질문',VIDEO_ACTIVITY_MAX_PROMPT)
            position=self._video_seconds(item.get('position_seconds'),f'{index}번째 질문 위치',True)
            prompt_id=item.get('id')
            if prompt_id is not None:
                if (not isinstance(prompt_id,str) or not re.fullmatch(r'vp_[0-9a-f]{32}',prompt_id)
                        or prompt_id in seen):
                    self.feature_error(f'{index}번째 질문 ID를 확인해 주세요.')
            else:
                prompt_id=VIDEO_PROMPT_PREFIX+uuid.uuid4().hex
            seen.add(prompt_id)
            prompts.append({'id':prompt_id,'position_seconds':position,'prompt':text})
        prompts.sort(key=lambda p:p['position_seconds'])
        return prompts

    def _video_prompts_from_row(self, row):
        try:prompts=json.loads(row.get('prompts_json') or '[]')
        except (TypeError,ValueError):prompts=[]
        safe=[]
        for item in prompts if isinstance(prompts,list) else []:
            if not isinstance(item,dict):continue
            safe.append({'id':item.get('id'),'position_seconds':item.get('position_seconds'),
                         'prompt':item.get('prompt')})
        return safe

    def _video_class_read(self, db, actor, class_id):
        user=db.execute("SELECT role FROM users WHERE id=? AND status='active'",(actor,)).fetchone()
        if not user:self.feature_error('접근 권한이 없습니다.',403)
        if user['role']=='student':
            member=db.execute("SELECT 1 FROM class_members m JOIN classes c ON c.id=m.class_id "
                              "WHERE m.class_id=? AND m.student_id=? AND m.status='active' "
                              "AND c.status='active'",(class_id,actor)).fetchone()
            if not member:self.feature_error('이 학급의 활동을 열람할 권한이 없습니다.',403)
            return 'student'
        self.class_access(db,actor,class_id,'read')
        return 'teacher'

    def _video_activity_row(self, db, activity_id):
        row=db.execute('SELECT * FROM essay_video_activities WHERE id=?',(activity_id,)).fetchone()
        if not row:self.feature_error('영상 활동을 찾을 수 없습니다.',404)
        return dict(row)

    def _video_activity_summary(self, row, role, response_count=None, answered=None, prompt_count=None):
        prompts=self._video_prompts_from_row(row)
        item={'id':row['id'],'class_id':row['class_id'],'title':row['title'],
              'created_at':row['created_at'],'updated_at':row['updated_at'],
              'prompt_version':row['prompt_version'],'prompt_count':len(prompts)}
        if role=='teacher':
            item['video_url']=row['video_url']
        if response_count is not None:item['response_count']=response_count
        if answered is not None:item['answered_prompts']=answered
        return item

    def _video_response_rows(self, db, activity_id, student_id=None):
        sql=('SELECT r.*,u.display_name AS student_name,m.number '
             'FROM essay_video_responses r JOIN users u ON u.id=r.student_id '
             'LEFT JOIN class_members m ON m.class_id=(SELECT class_id FROM essay_video_activities WHERE id=r.activity_id) '
             'AND m.student_id=r.student_id WHERE r.activity_id=?')
        args=[activity_id]
        if student_id:
            sql+=' AND r.student_id=?';args.append(student_id)
        sql+=' ORDER BY r.position_seconds,u.display_name,r.submitted_at'
        return [dict(row) for row in db.execute(sql,tuple(args))]

    def video_activity_save(self, actor, payload):
        title=self.feature_text(payload.get('title'),'활동 제목',VIDEO_ACTIVITY_MAX_TITLE)
        class_id=self.feature_text(payload.get('class_id'),'학급 ID',128)
        video_url=self._video_link(payload.get('video_url'))
        if payload.get('rights_confirmed') is not True:
            self.feature_error('영상 사용 권한을 확인해 주세요.')
        prompts=self._video_prompts(payload.get('prompts'))
        with self.connection() as db:
            self.role(db,actor,'teacher')
            room=self.class_access(db,actor,class_id,'assign')
            activity_id=payload.get('id')
            now=stamp()
            if activity_id:
                existing=self._video_activity_row(db,activity_id)
                if existing['owner_id']!=actor:
                    self.feature_error('내가 만든 영상 활동만 편집할 수 있습니다.',403)
                if existing['class_id']!=class_id:
                    self.feature_error('활동의 학급은 바꿀 수 없습니다.',400)
                version=existing['prompt_version']+1
                db.execute('UPDATE essay_video_activities SET title=?,video_url=?,rights_confirmed=1,'
                           'prompts_json=?,prompt_version=?,updated_at=? WHERE id=?',
                           (title,video_url,json.dumps(prompts,ensure_ascii=False),version,now,activity_id))
                self._audit(db,actor,'video_activity_update','video_activity',activity_id,
                            {'prompt_version':version,'prompt_count':len(prompts)})
            else:
                activity_id=uuid.uuid4().hex;version=1
                db.execute('INSERT INTO essay_video_activities'
                           '(id,owner_id,class_id,title,video_url,rights_confirmed,prompts_json,'
                           'prompt_version,created_at,updated_at) VALUES (?,?,?,?,?,1,?,?,?,?)',
                           (activity_id,actor,class_id,title,video_url,
                            json.dumps(prompts,ensure_ascii=False),version,now,now))
                self._audit(db,actor,'video_activity_create','video_activity',activity_id,
                            {'prompt_count':len(prompts),'class_id':class_id})
            row=self._video_activity_row(db,activity_id)
        return {'activity':self._video_activity_summary(row,'teacher'),'prompts':prompts,
                'notice':('시청 시간은 이해도로 판정하지 않습니다. 학생이 직접 입력한 답변과 '
                          '스스로 적은 영상 위치만 기록합니다.')}

    def list_video_activities(self, actor):
        with self.connection() as db:
            user=db.execute("SELECT role FROM users WHERE id=? AND status='active'",(actor,)).fetchone()
            if not user:self.feature_error('로그인이 필요합니다.',401)
            if user['role']=='teacher':
                rows=[dict(r) for r in db.execute(
                    "SELECT * FROM essay_video_activities WHERE owner_id=? ORDER BY created_at DESC LIMIT 50",
                    (actor,))]
                activities=[]
                for row in rows:
                    responses=db.execute('SELECT COUNT(*) AS n FROM essay_video_responses WHERE activity_id=?',
                                         (row['id'],)).fetchone()['n']
                    activities.append(self._video_activity_summary(row,'teacher',response_count=responses))
                return {'role':'teacher','activities':activities}
            self.role(db,actor,'student')
            rows=[dict(r) for r in db.execute(
                "SELECT a.* FROM essay_video_activities a "
                "JOIN class_members m ON m.class_id=a.class_id "
                "JOIN classes c ON c.id=a.class_id "
                "WHERE m.student_id=? AND m.status='active' AND c.status='active' "
                "ORDER BY a.created_at DESC LIMIT 50",(actor,))]
            activities=[]
            for row in rows:
                answered=db.execute('SELECT COUNT(DISTINCT prompt_id) AS n FROM essay_video_responses '
                                    'WHERE activity_id=? AND student_id=? AND prompt_version=?',
                                    (row['id'],actor,row['prompt_version'])).fetchone()['n']
                activities.append(self._video_activity_summary(row,'student',answered=answered))
            return {'role':'student','activities':activities}

    def video_activity_detail(self, actor, activity_id):
        activity_id=self.feature_text(activity_id,'영상 활동 ID',128)
        with self.connection() as db:
            row=self._video_activity_row(db,activity_id)
            role=self._video_class_read(db,actor,row['class_id'])
            prompts=self._video_prompts_from_row(row)
            if role=='teacher':
                responses=self._video_response_rows(db,activity_id)
                for item in responses:
                    item['student_id']=item['student_id']
                return {'role':'teacher','activity':self._video_activity_summary(row,'teacher'),
                        'prompts':prompts,'responses':responses,
                        'notice':'학생이 스스로 적은 영상 위치와 답변만 표시합니다. 시청 시간으로 이해도를 판정하지 않습니다.'}
            responses=self._video_response_rows(db,activity_id,actor)
            activity=self._video_activity_summary(row,'student')
            # The class needs the teacher-supplied link to open the video; the
            # list endpoint still omits it so browsing does not leak it.
            activity['video_url']=row['video_url']
            return {'role':'student','activity':activity,
                    'prompts':prompts,'responses':responses,
                    'notice':('영상은 새 창에서 열립니다. 질문 위치로 이동한 뒤 직접 답을 적어 주세요. '
                              '영상 시청 시간은 이해도 평가에 사용하지 않습니다.')}

    def video_response_save(self, actor, payload):
        activity_id=self.feature_text(payload.get('activity_id'),'영상 활동 ID',128)
        prompt_id=self.feature_text(payload.get('prompt_id'),'질문 ID',64)
        response=self.feature_text(payload.get('response'),'답변',VIDEO_ACTIVITY_MAX_RESPONSE)
        try:prompt_version=int(payload.get('prompt_version'))
        except (TypeError,ValueError):self.feature_error('질문 버전을 확인해 주세요.')
        video_position=self._video_seconds(payload.get('video_position_seconds'),'영상 위치')
        with self.connection() as db:
            self.role(db,actor,'student')
            row=self._video_activity_row(db,activity_id)
            if self._video_class_read(db,actor,row['class_id'])!='student':
                self.feature_error('학생만 답변을 저장할 수 있습니다.',403)
            if prompt_version!=row['prompt_version']:
                self.feature_error('질문이 수정되었습니다. 새 질문을 확인한 뒤 다시 답해 주세요.',409)
            prompt=next((p for p in self._video_prompts_from_row(row) if p['id']==prompt_id),None)
            if not prompt:self.feature_error('영상 질문을 찾을 수 없습니다.',404)
            now=stamp();response_id=uuid.uuid4().hex
            db.execute(
                'INSERT INTO essay_video_responses'
                '(id,activity_id,prompt_id,student_id,prompt_version,position_seconds,prompt_text,'
                'response,video_position_seconds,submitted_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?) '
                'ON CONFLICT(activity_id,prompt_id,student_id,prompt_version) DO UPDATE SET '
                'response=excluded.response,video_position_seconds=excluded.video_position_seconds,'
                'updated_at=excluded.updated_at',
                (response_id,activity_id,prompt_id,actor,prompt_version,prompt['position_seconds'],
                 prompt['prompt'],response,video_position,now,now))
            saved=db.execute('SELECT * FROM essay_video_responses WHERE activity_id=? AND prompt_id=? '
                             'AND student_id=? AND prompt_version=?',
                             (activity_id,prompt_id,actor,prompt_version)).fetchone()
            self._audit(db,actor,'video_response_save','video_activity',activity_id,
                        {'prompt_id':prompt_id,'prompt_version':prompt_version})
        return {'response':dict(saved),
                'notice':'답변을 저장했습니다. 시청 시간은 이해도 판정에 사용하지 않습니다.'}

    # --------------------------------------------------------------------------
    # A12 Worksheet annotations keyed to a PDF/image attachment page position
    # --------------------------------------------------------------------------
    def _worksheet_problem_for_attachment(self, db, attachment_id, assignment_id=None):
        attachment=db.execute('SELECT * FROM essay_attachments WHERE id=?',(attachment_id,)).fetchone()
        if not attachment:self.feature_error('활동지 파일을 찾을 수 없습니다.',404)
        problem=db.execute('SELECT * FROM problems WHERE id=?',(attachment['problem_id'],)).fetchone()
        if not problem:self.feature_error('활동지의 문제를 찾을 수 없습니다.',404)
        return dict(attachment),dict(problem)

    def _worksheet_teacher_access(self, db, actor, problem):
        if problem['author_id']==actor:return
        # A co-teacher of any class that uses this problem may annotate it.
        rows=db.execute('SELECT class_id FROM assignments WHERE problem_id=?',(problem['id'],)).fetchall()
        for row in rows:
            try:self.class_access(db,actor,row['class_id'],'read')
            except self.Error:continue
            return
        self.feature_error('이 활동지에 주석을 달 권한이 없습니다.',403)

    def _worksheet_student_access(self, db, actor, problem_id, assignment_id):
        if not assignment_id:self.feature_error('과제 ID가 필요합니다.')
        assignment=self.assigned(db,actor,assignment_id)
        if assignment['problem_id']!=problem_id:
            self.feature_error('이 과제의 활동지가 아닙니다.',403)

    def _worksheet_annotation_row(self, row):
        item={k:row[k] for k in ('id','attachment_id','problem_id','page','x','y','width','height',
                                 'kind','body','visibility','created_at','updated_at')}
        item['author_role']='teacher' if row.get('author_role')=='teacher' else 'student'
        item['mine']=bool(row.get('mine'))
        return item

    def worksheet_annotations(self, actor, attachment_id, problem_id=None, assignment_id=None):
        attachment_id=self.feature_text(attachment_id,'활동지 파일 ID',128)
        with self.connection() as db:
            attachment,problem=self._worksheet_problem_for_attachment(db,attachment_id,assignment_id)
            if problem_id and problem_id!=problem['id']:
                self.feature_error('활동지와 문제가 일치하지 않습니다.',400)
            user=db.execute("SELECT role FROM users WHERE id=? AND status='active'",(actor,)).fetchone()
            if not user:self.feature_error('로그인이 필요합니다.',401)
            if user['role']=='teacher':
                self._worksheet_teacher_access(db,actor,problem)
                rows=db.execute('SELECT a.*,u.role AS author_role,a.author_id=? AS mine '
                                'FROM essay_worksheet_annotations a JOIN users u ON u.id=a.author_id '
                                'WHERE a.attachment_id=? ORDER BY a.page,a.created_at',(actor,attachment_id)).fetchall()
                return {'role':'teacher','attachment':{'id':attachment['id'],'name':attachment['name'],
                        'mime':attachment['mime']},'problem':{'id':problem['id'],'title':problem['title']},
                        'annotations':[self._worksheet_annotation_row(dict(r)) for r in rows],
                        'notice':'좌표는 페이지 기준 0~1 비율입니다. 학생 공개 주석과 교사 전용 주석을 구분합니다.'}
            self._worksheet_student_access(db,actor,problem['id'],assignment_id)
            rows=db.execute(
                "SELECT a.*,u.role AS author_role,a.author_id=? AS mine "
                "FROM essay_worksheet_annotations a JOIN users u ON u.id=a.author_id "
                "WHERE a.attachment_id=? AND (a.author_id=? "
                "OR (a.visibility='student' AND u.role='teacher')) ORDER BY a.page,a.created_at",
                (actor,attachment_id,actor)).fetchall()
            return {'role':'student','attachment':{'id':attachment['id'],'name':attachment['name'],
                    'mime':attachment['mime']},'problem':{'id':problem['id'],'title':problem['title']},
                    'annotations':[self._worksheet_annotation_row(dict(r)) for r in rows],
                    'notice':'선생님이 공개한 주석과 내가 남긴 주석만 보입니다. 다른 학생의 주석은 보이지 않습니다.'}

    def worksheet_annotation_save(self, actor, payload):
        attachment_id=self.feature_text(payload.get('attachment_id'),'활동지 파일 ID',128)
        kind=payload.get('kind') or 'text'
        if kind not in WORKSHEET_ANNOTATION_KINDS:self.feature_error('주석 종류를 확인해 주세요.')
        visibility=payload.get('visibility') or 'teacher'
        if visibility not in WORKSHEET_VISIBILITIES:self.feature_error('공개 범위를 확인해 주세요.')
        body=self.feature_text(payload.get('body'),'주석 내용',WORKSHEET_ANNOTATION_MAX_BODY)
        try:page=int(payload.get('page',1))
        except (TypeError,ValueError):self.feature_error('페이지 번호를 확인해 주세요.')
        if not 1<=page<=WORKSHEET_ANNOTATION_MAX_PAGE:self.feature_error('페이지 번호를 확인해 주세요.')
        try:x=float(payload.get('x'));y=float(payload.get('y'))
        except (TypeError,ValueError):self.feature_error('주석 위치를 확인해 주세요.')
        if not (0<=x<=1 and 0<=y<=1):self.feature_error('주석 위치는 0~1 비율로 입력해 주세요.')
        width=payload.get('width');height=payload.get('height')
        try:
            width=None if width in (None,'') else float(width)
            height=None if height in (None,'') else float(height)
        except (TypeError,ValueError):self.feature_error('주석 크기를 확인해 주세요.')
        if width is not None and not 0<width<=1:self.feature_error('주석 크기를 확인해 주세요.')
        if height is not None and not 0<height<=1:self.feature_error('주석 크기를 확인해 주세요.')
        with self.connection() as db:
            attachment,problem=self._worksheet_problem_for_attachment(db,attachment_id)
            user=db.execute("SELECT role FROM users WHERE id=? AND status='active'",(actor,)).fetchone()
            if not user:self.feature_error('로그인이 필요합니다.',401)
            if user['role']=='teacher':
                self._worksheet_teacher_access(db,actor,problem)
            else:
                assignment_id=payload.get('assignment_id')
                self._worksheet_student_access(db,actor,problem['id'],assignment_id)
                if kind=='teacher_feedback':self.feature_error('교사 피드백 종류는 교사만 만들 수 있습니다.',403)
            annotation_id=payload.get('id');now=stamp()
            if annotation_id:
                existing=db.execute('SELECT * FROM essay_worksheet_annotations WHERE id=?',
                                    (annotation_id,)).fetchone()
                if not existing:self.feature_error('주석을 찾을 수 없습니다.',404)
                if existing['author_id']!=actor and user['role']!='teacher':
                    self.feature_error('내 주석만 수정할 수 있습니다.',403)
                if existing['attachment_id']!=attachment_id:
                    self.feature_error('주석의 활동지를 바꿀 수 없습니다.',400)
                db.execute('UPDATE essay_worksheet_annotations SET page=?,x=?,y=?,width=?,height=?,'
                           'kind=?,body=?,visibility=?,updated_at=? WHERE id=?',
                           (page,x,y,width,height,kind,body,visibility,now,annotation_id))
                self._audit(db,actor,'worksheet_annotation_update','problem',problem['id'],
                            {'annotation_id':annotation_id})
            else:
                annotation_id=uuid.uuid4().hex
                db.execute('INSERT INTO essay_worksheet_annotations'
                           '(id,author_id,attachment_id,problem_id,page,x,y,width,height,kind,body,'
                           'visibility,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                           (annotation_id,actor,attachment_id,problem['id'],page,x,y,width,height,
                            kind,body,visibility,now,now))
                self._audit(db,actor,'worksheet_annotation_create','problem',problem['id'],
                            {'annotation_id':annotation_id,'kind':kind,'visibility':visibility})
            row=db.execute('SELECT a.*,u.role AS author_role,a.author_id=? AS mine '
                           'FROM essay_worksheet_annotations a JOIN users u ON u.id=a.author_id '
                           'WHERE a.id=?',(actor,annotation_id)).fetchone()
        return {'annotation':self._worksheet_annotation_row(dict(row))}

    def worksheet_annotation_delete(self, actor, payload):
        annotation_id=self.feature_text(payload.get('id'),'주석 ID',128)
        with self.connection() as db:
            row=db.execute('SELECT * FROM essay_worksheet_annotations WHERE id=?',(annotation_id,)).fetchone()
            if not row:self.feature_error('주석을 찾을 수 없습니다.',404)
            user=db.execute("SELECT role FROM users WHERE id=? AND status='active'",(actor,)).fetchone()
            if not user:self.feature_error('로그인이 필요합니다.',401)
            if row['author_id']!=actor:
                if user['role']!='teacher':self.feature_error('내 주석만 삭제할 수 있습니다.',403)
                problem=db.execute('SELECT * FROM problems WHERE id=?',(row['problem_id'],)).fetchone()
                self._worksheet_teacher_access(db,actor,dict(problem))
            db.execute('DELETE FROM essay_worksheet_annotations WHERE id=?',(annotation_id,))
            self._audit(db,actor,'worksheet_annotation_delete','problem',row['problem_id'],
                        {'annotation_id':annotation_id})
        return {'id':annotation_id,'status':'deleted'}

    def common_feedback(self, actor, payload):
        body=self.feature_text(payload.get('body'),'공통 피드백',5000);request_id=self.feature_text(payload.get('request_id'),'요청 ID',100)
        report=self.submissions(actor,payload.get('assignment_id'));count=0
        fingerprint=hashlib.sha256(json.dumps({'assignment_id':payload.get('assignment_id'),'body':body},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        with self.connection() as db:
            self.assignment_access(db,actor,report['assignment']['id'],'grade')
            existing=db.execute('SELECT response FROM essay_common_receipts WHERE owner_id=? AND request_id=?',(actor,request_id)).fetchone()
            if existing:
                stored=json.loads(existing['response'])
                if stored.get('fingerprint')!=fingerprint:self.feature_error('동일 요청 ID의 내용이 달라졌습니다.',409)
                return stored['result']
            for row in report['students']:
                if not row.get('version') or row['submission_status'] not in {'submitted','resubmission_complete'}:continue
                current=db.execute('SELECT * FROM answers WHERE id=?',(row['id'],)).fetchone()
                if current['current_version']!=row['version']['version'] or current['submission_status'] not in {'submitted','resubmission_complete'}:continue
                old=db.execute('SELECT g.*,f.body FROM grading_results g JOIN feedback f ON f.grading_id=g.id WHERE g.answer_version_id=? ORDER BY g.rowid DESC LIMIT 1',(row['version']['id'],)).fetchone()
                scores={r['rubric_id']:r['score'] for r in db.execute('SELECT * FROM grading_scores WHERE grading_id=?',(old['id'],))} if old else {}
                feedback=((old['body'] if old else '')+'\n\n[학급 공통 피드백]\n'+body).strip();key=uuid.uuid4().hex;now=stamp()
                total=sum(scores.values()) if report['problem'].get('evaluation_mode','score')=='score' else None
                db.execute('INSERT INTO grading_results(id,answer_version_id,grader_id,confirmed,total_score,level,created_at,updated_at,ai_suggestion) VALUES (?,?,?,0,?,?,?,?,?)',(key,row['version']['id'],actor,total,old['level'] if old else None,now,now,old['ai_suggestion'] if old else None))
                for rubric,score in scores.items():db.execute('INSERT INTO grading_scores VALUES (?,?,?)',(key,rubric,score))
                db.execute('INSERT INTO feedback VALUES (?,?,?,0,?,?)',(uuid.uuid4().hex,key,feedback,now,now))
                db.execute("UPDATE answers SET grading_status='grading' WHERE id=?",(row['id'],));count+=1
            result={'applied':count,'public':False}
            db.execute('INSERT INTO essay_common_receipts VALUES (?,?,?)',(actor,request_id,json.dumps({'fingerprint':fingerprint,'result':result})))
            self._audit(db,actor,'common_feedback','assignment',report['assignment']['id'],result)
        return result

    def _question_config(self, problem):
        config = problem.get('question_config') or {}
        if isinstance(config, str):
            try:
                config = json.loads(config)
            except Exception:
                config = {}
        return config if isinstance(config, dict) else {}

    def choice_options(self, problem):
        """Return only stored choice metadata; never invent options or an answer key."""
        q_type = problem.get('question_type', 'essay') or 'essay'
        config = self._question_config(problem)
        if q_type == 'multiple_choice':
            correct_id = config.get('correct_option_id')
            correct_id = correct_id if isinstance(correct_id, str) and correct_id.strip() else ''
            options, seen = [], set()
            raw_options = config.get('options')
            for item in raw_options if isinstance(raw_options, list) else []:
                if not isinstance(item, dict):
                    continue
                option_id = item.get('id')
                text = item.get('text')
                if not isinstance(option_id, str) or not option_id.strip() or option_id in seen:
                    continue
                if not isinstance(text, str) or not text.strip():
                    continue
                seen.add(option_id)
                options.append({
                    'id': option_id,
                    'text': text,
                    'correct': option_id == correct_id if correct_id else None,
                })
            if len(options) < 2:
                return q_type, options, '저장된 선택지 정보가 부족해 분포를 만들지 않습니다.'
            return q_type, options, ''
        if q_type == 'true_false':
            correct = config.get('correct_answer')
            known = isinstance(correct, bool)
            return q_type, [
                {'id': 'true', 'text': '참', 'correct': (correct is True) if known else None},
                {'id': 'false', 'text': '거짓', 'correct': (correct is False) if known else None},
            ], ''
        if q_type == 'matching':
            left = config.get('left_items')
            right = config.get('right_items')
            pairs = config.get('pairs')
            if (not isinstance(left, list) or len(left) < 2 or not isinstance(right, list)
                    or len(right) < 2 or not isinstance(pairs, list) or len(pairs) < 2):
                return q_type, [], '연결형 문항의 저장된 항목·정답 쌍이 부족해 집계하지 않습니다.'
            return q_type, [], ''
        if q_type == 'ordering':
            items = config.get('items')
            if not isinstance(items, list) or len(items) < 2:
                return q_type, [], '배열형 문항의 저장된 항목이 부족해 집계하지 않습니다.'
            return q_type, [], ''
        if q_type == 'short_answer':
            if not str(config.get('canonical_answer') or '').strip():
                return q_type, [], '단답형 기준 답안이 저장되지 않아 집계하지 않습니다.'
            return q_type, [], ''
        if q_type == 'fill_in_blank':
            blanks = config.get('blanks')
            if not isinstance(blanks, list) or not blanks:
                return q_type, [], '빈칸형 문항의 저장된 빈칸 정보가 없어 집계하지 않습니다.'
            return q_type, [], ''
        if q_type == 'essay':
            return q_type, [], ''
        return q_type, [], '이 문항 유형은 응답 분포를 제공하지 않습니다.'

    def choice_selection(self, q_type, options, structured_answer):
        """Map one submitted structured answer to a stored option or a non-response."""
        if isinstance(structured_answer, str):
            try:
                structured_answer = json.loads(structured_answer or '{}')
            except Exception:
                structured_answer = {}
        if not isinstance(structured_answer, dict):
            structured_answer = {}
        option_ids = {option['id'] for option in options}
        if q_type == 'multiple_choice':
            selected = structured_answer.get('selected_option_id')
            if not isinstance(selected, str) or not selected.strip():
                return None, 'non_response'
            selected = selected.strip()
            return (selected, 'selected') if selected in option_ids else (None, 'unrecognized')
        if q_type == 'true_false':
            selected = structured_answer.get('selected')
            if not isinstance(selected, bool):
                return None, 'non_response'
            return ('true' if selected else 'false', 'selected')
        return None, 'non_response'

    def response_snapshot(self, problem, structured_answer, body=''):
        """Keep only what is needed to summarize one latest submitted response.

        No answer text is stored for essay responses, and every other value is
        the stored structured answer (already canonicalized on save).
        """
        q_type = problem.get('question_type', 'essay') or 'essay'
        config = self._question_config(problem)
        if isinstance(structured_answer, str):
            try:
                structured_answer = json.loads(structured_answer or '{}')
            except Exception:
                structured_answer = {}
        if not isinstance(structured_answer, dict):
            structured_answer = {}
        if q_type in ('multiple_choice', 'true_false'):
            _q, options, _reason = self.choice_options(problem)
            choice_id, state = self.choice_selection(q_type, options, structured_answer)
            return {'state': state, 'choice_id': choice_id}
        if q_type == 'matching':
            raw_pairs = structured_answer.get('pairs')
            if not isinstance(raw_pairs, list) or not raw_pairs:
                return {'state': 'non_response'}
            valid_left = {str(item.get('id')) for item in config.get('left_items', [])
                          if isinstance(item, dict) and item.get('id')}
            valid_right = {str(item.get('id')) for item in config.get('right_items', [])
                           if isinstance(item, dict) and item.get('id')}
            pairs, seen = [], set()
            for pair in raw_pairs:
                if not isinstance(pair, dict):
                    return {'state': 'unrecognized'}
                lid, rid = pair.get('left_id'), pair.get('right_id')
                if not isinstance(lid, str) or not isinstance(rid, str):
                    return {'state': 'unrecognized'}
                if lid not in valid_left or rid not in valid_right:
                    return {'state': 'unrecognized'}
                if lid in seen:
                    continue
                seen.add(lid)
                pairs.append({'left_id': lid, 'right_id': rid})
            return {'state': 'responded', 'pairs': pairs} if pairs else {'state': 'non_response'}
        if q_type == 'ordering':
            ordered = structured_answer.get('ordered_ids')
            if not isinstance(ordered, list) or not ordered:
                return {'state': 'non_response'}
            valid = [str(item.get('id')) for item in config.get('items', [])
                     if isinstance(item, dict) and item.get('id')]
            ids = [value for value in ordered if isinstance(value, str)]
            if not ids:
                return {'state': 'non_response'}
            if any(value not in valid for value in ids) or len(set(ids)) != len(ids):
                return {'state': 'unrecognized'}
            return {'state': 'responded', 'ordered_ids': ids}
        if q_type == 'short_answer':
            text = str(structured_answer.get('text') or '').strip()
            if not text:
                text = str(body or '').strip()
            return {'state': 'responded', 'text': text[:500]} if text else {'state': 'non_response'}
        if q_type == 'fill_in_blank':
            supplied = structured_answer.get('blanks')
            if not isinstance(supplied, dict):
                return {'state': 'non_response'}
            valid = {str(blank.get('id')) for blank in config.get('blanks', [])
                     if isinstance(blank, dict) and blank.get('id')}
            values = {}
            for blank_id, value in supplied.items():
                if blank_id in valid and isinstance(value, str) and value.strip():
                    values[blank_id] = value.strip()[:500]
            return {'state': 'responded', 'blanks': values} if values else {'state': 'non_response'}
        if q_type == 'essay':
            text = str(body or '').strip() or str(structured_answer.get('text') or '').strip()
            return {'state': 'responded'} if text else {'state': 'non_response'}
        return {'state': 'non_response'}

    def choice_summary(self, problem, raw, members):
        """Aggregate the latest submitted response for one question version.

        Choice questions keep the option distribution. Other stored formats use
        a format-specific view (pair counts, sequences, grouped short answers,
        per-blank counts, or essay review counts). No diagnosis labels, no
        cross-version merging, and no essay text or student names are exposed.
        """
        q_type, options, unsupported_reason = self.choice_options(problem)
        config = self._question_config(problem)
        explanation = config.get('explanation')
        unit = problem.get('unit')
        formats = {
            'multiple_choice': 'single_choice', 'true_false': 'single_choice',
            'matching': 'matching', 'ordering': 'ordering',
            'short_answer': 'short_answer', 'fill_in_blank': 'fill_in_blank',
            'essay': 'essay',
        }
        summary = {
            'supported': not unsupported_reason,
            'question_type': q_type,
            'format': formats.get(q_type, 'unsupported'),
            'options': [],
            'response_count': 0,
            'non_response_count': 0,
            'unrecognized_count': 0,
            'excluded_inactive_count': 0,
            'graded_count': 0,
            'published_count': 0,
            'ungraded_count': 0,
            'records': [],
            'explanation': explanation if isinstance(explanation, str) else '',
            'unit': unit if isinstance(unit, str) else '',
            'note': ('같은 문항 버전의 최신 제출 응답만 집계합니다. 응답하지 않은 제출은 분포에서 제외하고, '
                     '관찰된 응답만 보여 주며 진단명·자동 모둠 배정을 만들지 않습니다.'),
        }
        if unsupported_reason:
            summary['reason'] = unsupported_reason
            return summary

        active = {}
        for student_id, item in raw.items():
            if student_id not in members:
                summary['excluded_inactive_count'] += 1
                continue
            active[student_id] = item

        def count_state(item):
            if item.get('state') == 'unrecognized':
                summary['unrecognized_count'] += 1
                return False
            if item.get('state') != 'responded' and item.get('state') != 'selected':
                summary['non_response_count'] += 1
                return False
            summary['response_count'] += 1
            if item.get('graded'):
                summary['graded_count'] += 1
                if item.get('published'):
                    summary['published_count'] += 1
            else:
                summary['ungraded_count'] += 1
            return True

        if q_type in ('multiple_choice', 'true_false'):
            counts = {option['id']: 0 for option in options}
            records = []
            for student_id, item in active.items():
                if item.get('state') == 'selected':
                    counts[item['choice_id']] += 1
                    summary['response_count'] += 1
                    if item.get('graded'):
                        summary['graded_count'] += 1
                        if item.get('published'):
                            summary['published_count'] += 1
                    else:
                        summary['ungraded_count'] += 1
                    records.append({
                        'student_id': student_id,
                        'student': item['student'],
                        'choice_id': item['choice_id'],
                        'at': item['at'],
                        'version': item['version'],
                    })
                elif item.get('state') == 'unrecognized':
                    summary['unrecognized_count'] += 1
                else:
                    summary['non_response_count'] += 1
            total = sum(counts.values())
            summary['response_count'] = total
            summary['options'] = [{
                **option,
                'selected_count': counts[option['id']],
                'share': (counts[option['id']] / total) if total else 0,
            } for option in options]
            records.sort(key=lambda row: (str(row['student']), row['student_id']))
            summary['records'] = records
            return summary

        responded = {sid: item for sid, item in active.items() if count_state(item)}

        if q_type == 'matching':
            left_items = [item for item in config.get('left_items', [])
                          if isinstance(item, dict) and isinstance(item.get('id'), str)]
            right_items = [item for item in config.get('right_items', [])
                           if isinstance(item, dict) and isinstance(item.get('id'), str)]
            left_text = {item['id']: str(item.get('text') or item['id']) for item in left_items}
            right_text = {item['id']: str(item.get('text') or item['id']) for item in right_items}
            expected = {pair['left_id']: pair['right_id'] for pair in config.get('pairs', [])
                        if isinstance(pair, dict) and pair.get('left_id') and pair.get('right_id')}
            per_left = {lid: {'counts': {}, 'answered': 0, 'correct': 0} for lid in left_text}
            exact = 0
            for item in responded.values():
                pairs = {pair['left_id']: pair['right_id'] for pair in item.get('pairs', [])
                         if isinstance(pair, dict)}
                all_ok = bool(expected) and len(pairs) == len(left_text)
                for lid in left_text:
                    rid = pairs.get(lid)
                    if not isinstance(rid, str):
                        all_ok = False
                        continue
                    per_left[lid]['answered'] += 1
                    per_left[lid]['counts'][rid] = per_left[lid]['counts'].get(rid, 0) + 1
                    if expected.get(lid) == rid:
                        per_left[lid]['correct'] += 1
                    else:
                        all_ok = False
                if all_ok:
                    exact += 1
            matching = []
            for lid, text in left_text.items():
                answered = per_left[lid]['answered']
                choices = [{
                    'right_id': rid,
                    'text': right_text.get(rid, rid),
                    'count': count,
                    'share': (count / answered) if answered else 0,
                    'correct': (expected.get(lid) == rid) if lid in expected else None,
                } for rid, count in sorted(per_left[lid]['counts'].items(),
                                           key=lambda pair: (-pair[1], right_text.get(pair[0], pair[0])))]
                matching.append({
                    'left_id': lid,
                    'left_text': text,
                    'answered_count': answered,
                    'correct_count': per_left[lid]['correct'] if lid in expected else None,
                    'choices': choices,
                })
            summary['matching'] = matching
            summary['exact_match_count'] = exact
            summary['key_available'] = bool(expected)
            return summary

        if q_type == 'ordering':
            items = [item for item in config.get('items', [])
                     if isinstance(item, dict) and isinstance(item.get('id'), str)]
            item_text = {item['id']: str(item.get('text') or item['id']) for item in items}
            expected = [item['id'] for item in items]
            sequences = {}
            positions = [{} for _ in expected]
            exact = 0
            for item in responded.values():
                ids = tuple(item.get('ordered_ids') or [])
                if not ids:
                    continue
                sequences[ids] = sequences.get(ids, 0) + 1
                for index, item_id in enumerate(ids):
                    if index < len(positions) and item_id in item_text:
                        positions[index][item_id] = positions[index].get(item_id, 0) + 1
                if list(ids) == expected:
                    exact += 1
            total = sum(sequences.values())
            rows = [{
                'ids': list(ids),
                'texts': [item_text.get(item_id, item_id) for item_id in ids],
                'count': count,
                'share': (count / total) if total else 0,
                'correct': list(ids) == expected if expected else None,
            } for ids, count in sequences.items()]
            rows.sort(key=lambda row: (-row['count'], [str(value) for value in row['ids']]))
            summary['sequences'] = rows
            summary['correct_sequence'] = [{'id': item_id, 'text': item_text[item_id]} for item_id in expected]
            summary['position_rows'] = [{
                'position': index + 1,
                'choices': [{
                    'item_id': item_id,
                    'text': item_text[item_id],
                    'count': count,
                    'share': (count / total) if total else 0,
                } for item_id, count in sorted(values.items(), key=lambda pair: (-pair[1], item_text.get(pair[0], pair[0])))]
            } for index, values in enumerate(positions)]
            summary['exact_match_count'] = exact
            summary['key_available'] = bool(expected)
            return summary

        if q_type == 'short_answer':
            case_sensitive = bool(config.get('case_sensitive', False))
            canonical = str(config.get('canonical_answer') or '').strip()
            acceptable = [canonical] + [str(value) for value in config.get('acceptable_answers', [])]
            accepted_norm = {normalize_text(value, case_sensitive=case_sensitive)
                             for value in acceptable if value.strip()}
            groups = {}
            for item in responded.values():
                text = str(item.get('text') or '').strip()
                norm = normalize_text(text, case_sensitive=case_sensitive)
                group = groups.setdefault(norm, {'text': text, 'count': 0,
                                                 'accepted': norm in accepted_norm})
                group['count'] += 1
            total = sum(group['count'] for group in groups.values())
            answers = [{**group, 'share': (group['count'] / total) if total else 0}
                       for group in groups.values()]
            answers.sort(key=lambda row: (-row['count'], row['text']))
            summary['answers'] = answers
            summary['accepted_count'] = sum(row['count'] for row in answers if row['accepted'])
            summary['review_count'] = total - summary['accepted_count']
            summary['key_available'] = bool(accepted_norm)
            return summary

        if q_type == 'fill_in_blank':
            blanks = [blank for blank in config.get('blanks', [])
                      if isinstance(blank, dict) and isinstance(blank.get('id'), str)]
            per_blank = {blank['id']: {} for blank in blanks}
            answered_students = {blank['id']: 0 for blank in blanks}
            review_students = set()
            exact = 0
            for student_id, item in responded.items():
                supplied = item.get('blanks') or {}
                all_ok = bool(blanks)
                for blank in blanks:
                    blank_id = blank['id']
                    value = str(supplied.get(blank_id) or '').strip()
                    if not value:
                        all_ok = False
                        continue
                    answered_students[blank_id] += 1
                    acceptable = [str(blank.get('canonical_answer') or '')] + [
                        str(entry) for entry in blank.get('acceptable_answers', [])]
                    accepted_norm = {normalize_text(entry) for entry in acceptable if entry.strip()}
                    norm = normalize_text(value)
                    matched = norm in accepted_norm
                    group = per_blank[blank_id].setdefault(
                        norm, {'text': value, 'count': 0, 'accepted': matched})
                    group['count'] += 1
                    if not matched:
                        all_ok = False
                        review_students.add(student_id)
                if all_ok:
                    exact += 1
            summary['blanks'] = [{
                'id': blank['id'],
                'answered_count': answered_students[blank['id']],
                'choices': [{
                    **group,
                    'share': (group['count'] / answered_students[blank['id']])
                    if answered_students[blank['id']] else 0,
                } for group in sorted(per_blank[blank['id']].values(),
                                      key=lambda row: (-row['count'], row['text']))],
            } for blank in blanks]
            summary['exact_match_count'] = exact
            summary['review_count'] = len(review_students)
            summary['key_available'] = bool(blanks)
            return summary

        # essay: only counts and review state, never the response text.
        summary['review_count'] = summary['ungraded_count']
        return summary

    def statistics(self, actor, class_id, since=None, until=None):
        for value in (since,until):
            if value:
                try:
                    if datetime.strptime(value,'%Y-%m-%d').strftime('%Y-%m-%d')!=value:raise ValueError()
                except (ValueError,TypeError):self.feature_error('통계 기간을 확인해 주세요.')
        if since and until and since>until:self.feature_error('통계 시작일과 종료일을 확인해 주세요.')
        with self.connection() as db:
            self.class_access(db,actor,class_id,'analyze',roster=True)
            groups={};students={}
            members={row['student_id'] for row in db.execute("SELECT student_id FROM class_members WHERE class_id=? AND status='active'",(class_id,))}
            for a in db.execute('SELECT * FROM assignments WHERE class_id=? ORDER BY created_at',(class_id,)).fetchall():
                try:self.assignment_access(db,actor,a['id'],'analyze')
                except self.Error:continue
                p=self.snapshot(db,a);signature=hashlib.sha256(json.dumps({'problem_id':p['id'],'mode':p.get('evaluation_mode','score'),'rubrics':p['rubrics'],'question_type':p.get('question_type','essay') or 'essay','question_config':p.get('question_config') or {},'response_schema_version':p.get('response_schema_version',1),'body':p.get('body','')},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
                group=groups.setdefault(signature,{'problem':p['title'],'mode':p.get('evaluation_mode','score'),'rubrics':p['rubrics'],'records':[],'version_key':signature[:12],'_problem':p,'_choices':{}})
                q_type,q_options,q_reason=self.choice_options(p)
                for row in db.execute('SELECT a.student_id,u.display_name,v.id AS version_id,v.version,v.submitted_at,v.structured_answer,v.body FROM answers a JOIN users u ON u.id=a.student_id JOIN answer_versions v ON v.answer_id=a.id WHERE a.assignment_id=? AND v.submitted_at IS NOT NULL ORDER BY v.submitted_at,v.version',(a['id'],)):
                    if since and row['submitted_at'][:10]<since or until and row['submitted_at'][:10]>until:continue
                    if not q_reason:
                        snapshot=self.response_snapshot(p,row['structured_answer'],row['body'])
                        previous=group['_choices'].get(row['student_id'])
                        if previous is None or (row['submitted_at'],row['version'])>(previous['at'],previous['version']):
                            group['_choices'][row['student_id']]={'student':row['display_name'],'at':row['submitted_at'],'version':row['version'],**snapshot}
                    g=db.execute('SELECT g.*,f.body,f.public FROM grading_results g JOIN feedback f ON f.grading_id=g.id WHERE g.answer_version_id=? ORDER BY g.rowid DESC LIMIT 1',(row['version_id'],)).fetchone()
                    snapshot_item=group['_choices'].get(row['student_id'])
                    if snapshot_item and snapshot_item['at']==row['submitted_at'] and snapshot_item['version']==row['version']:
                        snapshot_item['graded']=bool(g and g['confirmed'])
                        snapshot_item['published']=bool(g and g['confirmed'] and g['public'])
                    if not g or not g['confirmed']:continue
                    record={'student_id':row['student_id'],'student':row['display_name'],'at':row['submitted_at'],'version':row['version'],'total':g['total_score'],'maximum':sum(r['max_score'] for r in p['rubrics']),'level':g['level'],'feedback':g['body'],'public':bool(g['public']),'scores':{r['rubric_id']:r['score'] for r in db.execute('SELECT * FROM grading_scores WHERE grading_id=?',(g['id'],))}}
                    group['records'].append(record);students.setdefault(row['student_id'],row['display_name'])
            for g in groups.values():
                latest={}
                for r in sorted(g['records'],key=lambda r:(r['at'],r['version'])):latest[r['student_id']]=r
                samples=list(latest.values());g['sample_students']=len(samples)
                totals=[r['total'] for r in samples if r['total'] is not None]
                g['mean']=sum(totals)/len(totals) if totals else None
                g['levels']={level:sum(r['level']==level for r in samples) for level in ['매우 잘함','잘함','보통','노력 필요']}
                g['criterion_means']={r['id']:sum(x['scores'].get(r['id'],0) for x in samples)/len(samples) for r in g['rubrics']} if g['mode']=='score' and samples else {}
                problem=g.pop('_problem');raw=g.pop('_choices')
                g['choices']=self.choice_summary(problem,raw,members)
                g['choices']['version_key']=g['version_key']
            return {'groups':list(groups.values()),'students':students,'comparison_rule':'동일 문제 버전·평가 방식·루브릭 그룹, 기간 내 학생별 최신 확정 평가만 평균; 전체 버전은 성장 이력에 보존. 점수·수준·피드백형 혼합 평균 없음. 응답 분포는 같은 문항 버전의 최신 제출 응답만 형식에 맞게 집계하고 응답하지 않은 제출은 제외'}

    def policy(self, actor, class_id=None):
        with self.connection() as db:
            user=db.execute("SELECT role FROM users WHERE id=? AND status='active'",(actor,)).fetchone()
            if not user:self.feature_error('로그인이 필요합니다.',401)
            owner=actor
            if user['role']=='student':
                row=db.execute("SELECT c.teacher_id FROM classes c JOIN class_members m ON m.class_id=c.id WHERE m.student_id=? AND m.status='active' AND c.status='active' AND (? IS NULL OR c.id=?) LIMIT 1",(actor,class_id,class_id)).fetchone()
                if not row:self.feature_error('소속 학급을 확인해 주세요.',403)
                owner=row['teacher_id']
            row=db.execute('SELECT document FROM essay_policies WHERE owner_id=?',(owner,)).fetchone()
            return json.loads(row['document']) if row else {'approved':False,'notice':'학교의 개인정보 처리 안내를 아직 확정하지 않았습니다.'}

    def normalize_policy(self, doc):
        if not isinstance(doc,dict):self.feature_error('정책을 확인해 주세요.')
        keys=['purpose','items','retention','contact','deletion_procedure','backup_retention','consent_procedure']
        clean={k:self.feature_text(doc.get(k,''),k,3000,doc.get('approved') is True) for k in keys}
        clean['approved']=doc.get('approved') is True;clean['external_ai_approved']=doc.get('external_ai_approved') is True and clean['approved']
        clean['ai_review']=self.feature_text(doc.get('ai_review',''),'외부 AI 처리 검토 기록',3000,clean['external_ai_approved'])
        clean['confirmation_note']=self.feature_text(doc.get('confirmation_note',''),'정책 확인 근거',3000,False)
        return clean

    def policy_save(self, actor, payload):
        clean=self.normalize_policy(payload.get('document'))
        with self.connection() as db:
            self.role(db,actor,'teacher')
            db.execute('INSERT OR REPLACE INTO essay_policies VALUES (?,?,?)',(actor,json.dumps(clean,ensure_ascii=False),stamp()))
            self._audit(db,actor,'policy_update','user',actor,{'approved':clean['approved'],'external_ai_approved':clean['external_ai_approved']})
        return clean

    def privacy_request(self, actor, payload):
        kind=payload.get('kind')
        if kind not in {'access','correction','deletion'}:self.feature_error('요청 종류를 확인해 주세요.')
        body=self.feature_text(payload.get('body'),'요청 내용',2000)
        with self.connection() as db:
            self.role(db,actor,'student')
            c=db.execute("SELECT c.* FROM classes c JOIN class_members m ON m.class_id=c.id WHERE c.id=? AND m.student_id=? AND m.status='active'",(payload.get('class_id'),actor)).fetchone()
            if not c:self.feature_error('소속 학급만 요청할 수 있습니다.',403)
            key=uuid.uuid4().hex;now=stamp();db.execute('INSERT INTO essay_privacy_requests(id,user_id,teacher_id,class_id,kind,body,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)',(key,actor,c['teacher_id'],c['id'],kind,body,now,now))
        return {'id':key,'status':'pending'}

    def privacy_requests(self, actor):
        with self.connection() as db:
            user=db.execute("SELECT role FROM users WHERE id=? AND status='active'",(actor,)).fetchone()
            if not user:self.feature_error('로그인이 필요합니다.',401)
            key='teacher_id' if user['role']=='teacher' else 'user_id'
            return [dict(r) for r in db.execute('SELECT * FROM essay_privacy_requests WHERE '+key+'=? ORDER BY created_at DESC',(actor,))]

    def privacy_review(self, actor, payload):
        state=payload.get('status')
        if state not in {'reviewing','approved','rejected','completed'}:self.feature_error('처리 상태를 확인해 주세요.')
        response=self.feature_text(payload.get('response'),'처리 내용',3000)
        with self.connection() as db:
            self.role(db,actor,'teacher');row=db.execute('SELECT * FROM essay_privacy_requests WHERE id=? AND teacher_id=?',(payload.get('id'),actor)).fetchone()
            if not row:self.feature_error('담당 요청만 처리할 수 있습니다.',403)
            if row['kind']=='deletion' and state in {'approved','completed'} and not self.policy_for_db(db,actor).get('approved'):self.feature_error('학교 보유/삭제 정책을 먼저 확정해 주세요.',409)
            if row['kind']=='deletion' and state=='completed':self.feature_error('영구 삭제는 승인된 운영자 절차와 백업 처리 확인 후에만 완료할 수 있습니다.',409)
            db.execute('UPDATE essay_privacy_requests SET status=?,response=?,updated_at=? WHERE id=?',(state,response,stamp(),row['id']))
            self._audit(db,actor,'privacy_review','privacy_request',row['id'],{'status':state})
        return {'status':state}

    def policy_for_db(self, db, actor):
        row=db.execute('SELECT document FROM essay_policies WHERE owner_id=?',(actor,)).fetchone()
        return json.loads(row['document']) if row else {}

    def audit(self, actor):
        with self.connection() as db:
            self.role(db,actor,'teacher')
            return [dict(r) for r in db.execute('SELECT * FROM audit_logs WHERE actor_id=? ORDER BY id DESC LIMIT 200',(actor,))]

    def memberships(self, actor):
        with self.connection() as db:
            self.role(db,actor,'student')
            return [dict(r) for r in db.execute("SELECT c.id,c.name FROM classes c JOIN class_members m ON m.class_id=c.id WHERE m.student_id=? AND m.status='active' AND c.status='active'",(actor,))]

    def assigned(self, db, actor, assignment_id):
        result=super().assigned(db,actor,assignment_id)
        if not db.execute("SELECT 1 FROM classes WHERE id=? AND status='active'",(result['class_id'],)).fetchone():self.feature_error('보관된 학급의 과제입니다.',403)
        return result

    def assignments(self, actor):
        result=super().assignments(actor)
        with self.connection() as db:
            user=db.execute('SELECT role FROM users WHERE id=?',(actor,)).fetchone()
            if user and user['role']=='student':
                active={r['id'] for r in db.execute("SELECT id FROM classes WHERE status='active'")}
                result=[a for a in result if a['class_id'] in active]
        return result

    def archived_classes(self, actor):
        with self.connection() as db:
            self.role(db,actor,'teacher')
            return [dict(r) for r in db.execute("SELECT id,name FROM classes WHERE teacher_id=? AND status='archived'",(actor,))]

    def archive_class(self, actor, payload):
        with self.connection() as db:
            self.role(db,actor,'teacher')
            if not db.execute('SELECT 1 FROM classes WHERE id=? AND teacher_id=?',(payload.get('class_id'),actor)).fetchone():self.feature_error('담당 학급만 보관/복원할 수 있습니다.',403)
            state='active' if payload.get('restore') is True else 'archived'
            db.execute('UPDATE classes SET status=? WHERE id=?',(state,payload['class_id']))
            db.execute('DELETE FROM essay_sessions WHERE user_id IN (SELECT student_id FROM class_members WHERE class_id=?)',(payload['class_id'],))
            self._audit(db,actor,'class_'+state,'class',payload['class_id'])
        return {'status':state,'records_preserved':True}

    # ------------------------------------------------------------------
    # A13 paper-card scan: class/activity authorization and teacher confirmation
    # ------------------------------------------------------------------
    def _paper_card_session(self, db, actor, session_id):
        session_id=self.feature_text(session_id,'수업 세션 ID',128)
        row=db.execute('SELECT * FROM essay_paper_card_sessions WHERE id=?',(session_id,)).fetchone()
        if not row:self.feature_error('종이 카드 수업 세션을 찾을 수 없습니다.',404)
        session=dict(row)
        self.class_access(db,actor,session['class_id'],'grade')
        return session

    def _paper_card_session_view(self, db, session, include_cards=False):
        cards=[dict(r) for r in db.execute(
            'SELECT student_id,student_name,used_at,response_id FROM essay_paper_card_cards '
            'WHERE session_id=? ORDER BY student_name,student_id',(session['id'],))]
        responses=[dict(r) for r in db.execute(
            'SELECT id,student_id,answer,confirmed_at FROM essay_paper_card_responses '
            'WHERE session_id=? ORDER BY confirmed_at,id',(session['id'],))]
        counts={}
        for response in responses:
            counts[response['answer']]=counts.get(response['answer'],0)+1
        result={
            'id':session['id'],'class_id':session['class_id'],
            'assignment_id':session.get('assignment_id'),'title':session['title'],
            'created_at':session['created_at'],'updated_at':session['updated_at'],
            'card_count':len(cards),'used_count':sum(1 for c in cards if c.get('used_at')),
            'confirmed_count':len(responses),'responses':responses,'counts':counts,
            'notice':PAPER_CARD_NOTICE,
        }
        if include_cards:result['cards']=cards
        return result

    def create_paper_card_session(self, actor, payload):
        with self.connection() as db:
            class_id=self.feature_text(payload.get('class_id'),'학급 ID',64)
            room=self.class_access(db,actor,class_id,'grade')
            assignment_id=payload.get('assignment_id')
            title=''
            if assignment_id:
                assignment_id=self.feature_text(assignment_id,'활동 ID',128)
                row=db.execute('SELECT a.id,a.class_id,p.title FROM assignments a '
                               'JOIN problems p ON p.id=a.problem_id WHERE a.id=?',
                               (assignment_id,)).fetchone()
                if not row or row['class_id']!=class_id:
                    self.feature_error('선택한 학급의 활동만 연결할 수 있습니다.',404)
                title=row['title'] or ''
            else:assignment_id=None
            title=self.feature_text(payload.get('title') or title or '종이 카드 응답',
                                    '수업 이름',PAPER_CARD_MAX_TITLE)
            roster=[dict(r) for r in db.execute(
                "SELECT u.id,u.display_name FROM class_members m JOIN users u ON u.id=m.student_id "
                "WHERE m.class_id=? AND m.status='active' AND u.role='student' AND u.status='active' "
                "ORDER BY u.display_name,u.id",(class_id,))]
            if not roster:self.feature_error('이 학급에 활성 학생이 없습니다.',409)
            if len(roster)>PAPER_CARD_MAX_CARDS:
                self.feature_error(f'학생 카드는 한 수업에 {PAPER_CARD_MAX_CARDS}장까지 만들 수 있습니다.',409)
            session_id=uuid.uuid4().hex
            now=stamp()
            db.execute('INSERT INTO essay_paper_card_sessions '
                       '(id,teacher_id,class_id,assignment_id,title,created_at,updated_at) '
                       'VALUES (?,?,?,?,?,?,?)',
                       (session_id,actor,class_id,assignment_id,title,now,now))
            cards=[]
            for student in roster:
                while True:
                    token=secrets.token_urlsafe(PAPER_CARD_TOKEN_BYTES)
                    token_hash=paper_card_token_hash(token)
                    if not db.execute('SELECT 1 FROM essay_paper_card_cards WHERE token_hash=?',
                                      (token_hash,)).fetchone():break
                db.execute('INSERT INTO essay_paper_card_cards '
                           '(token_hash,session_id,student_id,student_name,used_at,response_id) '
                           'VALUES (?,?,?,?,NULL,NULL)',
                           (token_hash,session_id,student['id'],student['display_name']))
                cards.append({'student_id':student['id'],'student_name':student['display_name'],
                              'token':token,'payload':{'v':2,'kind':'student','t':token}})
            self._audit(db,actor,'paper_card_session_create','class',class_id,
                        {'session_id':session_id,'card_count':len(cards)})
            session=dict(db.execute('SELECT * FROM essay_paper_card_sessions WHERE id=?',
                                    (session_id,)).fetchone())
            view=self._paper_card_session_view(db,session)
        return {'session':view,'class_name':room.get('name') or '학급','cards':cards,
                'notice':PAPER_CARD_NOTICE,
                'token_notice':'토큰은 이 응답에서 한 번만 표시됩니다. 카드를 인쇄하거나 저장한 뒤 창을 닫으세요.'}

    def paper_card_session(self, actor, session_id):
        with self.connection() as db:
            session=self._paper_card_session(db,actor,session_id)
            return self._paper_card_session_view(db,session)

    def resolve_paper_card(self, actor, payload):
        with self.connection() as db:
            session=self._paper_card_session(db,actor,payload.get('session_id'))
            token=self.feature_text(payload.get('token'),'카드 토큰',200)
            card=db.execute('SELECT * FROM essay_paper_card_cards WHERE token_hash=?',
                            (paper_card_token_hash(token),)).fetchone()
            if not card:self.feature_error('카드를 다시 읽거나 수동 입력을 확인해 주세요. 알 수 없는 카드입니다.',409)
            if card['session_id']!=session['id']:
                self.feature_error('다른 학급·수업의 카드입니다. 이 수업 카드인지 확인해 주세요.',409)
            member=db.execute("SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                              (session['class_id'],card['student_id'])).fetchone()
            if not member:self.feature_error('이 학급 학생이 아닌 카드입니다.',409)
            if card['used_at']:
                self.feature_error('이미 사용한 학생 카드입니다. 같은 카드로 다시 답할 수 없습니다.',409)
            return {'session_id':session['id'],'student_id':card['student_id'],
                    'student_name':card['student_name'],'used':False,
                    'notice':'학생 카드를 읽었습니다. 답 카드를 읽은 뒤 교사 확인을 눌러 주세요.'}

    def confirm_paper_card(self, actor, payload):
        with self.connection() as db:
            session=self._paper_card_session(db,actor,payload.get('session_id'))
            token=self.feature_text(payload.get('token'),'카드 토큰',200)
            answer=self.feature_text(payload.get('answer'),'답',PAPER_CARD_MAX_ANSWER)
            key=payload.get('idempotency_key')
            if key is not None:key=self.feature_text(key,'요청 키',128)
            else:key=uuid.uuid4().hex
            token_hash=paper_card_token_hash(token)
            card=db.execute('SELECT * FROM essay_paper_card_cards WHERE token_hash=?',
                            (token_hash,)).fetchone()
            if not card:self.feature_error('알 수 없는 카드입니다. 다시 읽어 주세요.',409)
            if card['session_id']!=session['id']:
                self.feature_error('다른 학급·수업의 카드입니다. 이 수업 카드인지 확인해 주세요.',409)
            if card['used_at']:
                existing=db.execute('SELECT * FROM essay_paper_card_responses WHERE token_hash=?',
                                    (token_hash,)).fetchone()
                if existing and existing['idempotency_key']==key and existing['answer']==answer:
                    return {'duplicate':True,'response':{
                        'id':existing['id'],'student_id':existing['student_id'],
                        'answer':existing['answer'],'confirmed_at':existing['confirmed_at']}}
                self.feature_error('이미 사용한 학생 카드입니다. 같은 카드로 다시 답할 수 없습니다.',409)
            member=db.execute("SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'",
                              (session['class_id'],card['student_id'])).fetchone()
            if not member:self.feature_error('이 학급 학생이 아닌 카드입니다.',409)
            response_id=uuid.uuid4().hex
            now=stamp()
            claimed=db.execute('UPDATE essay_paper_card_cards SET used_at=?,response_id=? '
                               'WHERE token_hash=? AND used_at IS NULL',
                               (now,response_id,token_hash))
            if claimed.rowcount!=1:
                self.feature_error('이미 사용한 학생 카드입니다. 같은 카드로 다시 답할 수 없습니다.',409)
            db.execute('INSERT INTO essay_paper_card_responses '
                       '(id,session_id,token_hash,student_id,answer,idempotency_key,confirmed_at) '
                       'VALUES (?,?,?,?,?,?,?)',
                       (response_id,session['id'],token_hash,card['student_id'],answer,key,now))
            db.execute('UPDATE essay_paper_card_sessions SET updated_at=? WHERE id=?',
                       (now,session['id']))
            self._audit(db,actor,'paper_card_confirm','class',session['class_id'],
                        {'session_id':session['id'],'student_id':card['student_id']})
            return {'duplicate':False,'response':{
                'id':response_id,'student_id':card['student_id'],'student_name':card['student_name'],
                'answer':answer,'confirmed_at':now},
                'session':self._paper_card_session_view(db,session)}
