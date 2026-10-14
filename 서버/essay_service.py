"""Authenticated essay workflows; the classroom/game bus stays independent."""
import csv
import hashlib
import hmac
import io
import json
import secrets
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone

try:
    from .essay_store import EssayStore, utc_now
except ImportError:
    from essay_store import EssayStore, utc_now


class EssayError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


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


class EssayService(EssayStore):
    def __init__(self, path):
        self.path = str(path)
        if Path(self.path).is_file():
            with closing(sqlite3.connect(self.path)) as db:
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='schema_meta'").fetchone():
                    version = db.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
                    if version and int(version[0]) > 2:
                        raise EssayError('지원하지 않는 저장소 버전입니다. 서버를 업데이트해 주세요.',503)
                    if version and int(version[0]) < 2:
                        self.daily_backup()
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
            ''')
            # Additive upgrade: no existing assessment or Google Sheets rows are replaced.
            if 'number' not in {r['name'] for r in db.execute('PRAGMA table_info(class_members)')}:
                db.execute("ALTER TABLE class_members ADD COLUMN number TEXT NOT NULL DEFAULT ''")
            if 'evaluation_mode' not in {r['name'] for r in db.execute('PRAGMA table_info(problems)')}:
                db.execute("ALTER TABLE problems ADD COLUMN evaluation_mode TEXT NOT NULL DEFAULT 'score'")
            if 'level' not in {r['name'] for r in db.execute('PRAGMA table_info(grading_results)')}:
                db.execute('ALTER TABLE grading_results ADD COLUMN level TEXT')
            db.execute("UPDATE schema_meta SET value='2' WHERE key='schema_version'")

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
        with self.connection() as db:
            db.execute('INSERT INTO users(id,role,display_name,created_at) VALUES (?,\'teacher\',?,?)', (user_id, name, utc_now()))
            self.credential(db, user_id, login, password)
            self._audit(db, user_id, 'register', 'user', user_id)
        return {'id': user_id, 'name': name}

    def login(self, payload):
        login = text(payload.get('login'), '접속 정보', 80)
        secret = text(payload.get('password'), '비밀번호 또는 접속 코드', 200)
        with self.connection() as db:
            attempt = db.execute('SELECT * FROM essay_auth_attempts WHERE login=?', (login,)).fetchone()
            if attempt and attempt['blocked_until'] > time.time():
                raise EssayError('잠시 후 다시 시도해 주세요.', 429)
            row = db.execute("SELECT c.*,u.role,u.display_name FROM essay_credentials c JOIN users u ON u.id=c.user_id WHERE c.login=? AND u.status='active'", (login,)).fetchone()
            valid = row and hmac.compare_digest(digest(secret, row['salt']), row['secret_hash'])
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

    def authenticate(self, token):
        with self.connection() as db:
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

    def students(self, actor, class_id):
        with self.connection() as db:
            self.own_class(db, actor, class_id)
            return [dict(r) for r in db.execute("SELECT u.id,u.display_name AS name,m.number,c.login FROM class_members m JOIN users u ON u.id=m.student_id LEFT JOIN essay_credentials c ON c.user_id=u.id WHERE m.class_id=? AND m.status='active' ORDER BY CAST(m.number AS INTEGER),u.display_name", (class_id,))]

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
                db.execute('UPDATE users SET display_name=? WHERE id=?', (name, student_id))
                db.execute('UPDATE class_members SET number=? WHERE class_id=? AND student_id=?', (number, class_id, student_id))
                self._audit(db, actor, 'update_student', 'user', student_id)
                return {'id': student_id}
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
        if mode not in {'score','level','feedback'}:
            raise EssayError('평가 방식을 확인해 주세요.')
        for r in rubrics:
            if not isinstance(r, dict) or type(r.get('max_score')) is not int or not 0 <= r['max_score'] <= 1000:
                raise EssayError('배점은 0~1000의 정수여야 합니다.')
            checked.append({'id': ident(), 'label': text(r.get('label'), '평가 요소', 200), 'max_score': r['max_score'],
                            'description': text(r.get('description',''), '평가 내용', 2000, False), 'level_guide': r.get('level_guide', {})})
        if len(json.dumps(checked, ensure_ascii=False)) > 40000:
            raise EssayError('평가 기준이 너무 깁니다.')
        with self.connection() as db:
            self.role(db, actor, 'teacher')
            problem_id = problem.get('id')
            if problem_id:
                old = self.problem_data(db, problem_id)
                if old['author_id'] != actor:
                    raise EssayError('작성한 문제만 수정할 수 있습니다.', 403)
                # Copy-on-write: assignments referencing the old problem keep their rubric IDs.
                clean['version'] = old['version'] + 1
                db.execute("UPDATE problems SET status='archived' WHERE id=?", (problem_id,))
            else:
                clean['version'] = 1
            clean['id'] = ident()
            now = utc_now()
            db.execute('INSERT INTO problems(id,title,grade,subject,unit,body,model_answer,hint,author_id,version,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                       (clean['id'],clean['title'],clean['grade'],clean['subject'],clean['unit'],clean['body'],clean['model_answer'],clean['hint'],actor,clean['version'],now,now))
            db.execute('UPDATE problems SET evaluation_mode=? WHERE id=?',(mode,clean['id']))
            for i,r in enumerate(checked):
                db.execute('INSERT INTO rubrics(id,problem_id,label,description,max_score,level_guide,position) VALUES (?,?,?,?,?,?,?)',
                           (r['id'],clean['id'],r['label'],r['description'],r['max_score'],json.dumps(r['level_guide'],ensure_ascii=False),i))
            self._audit(db, actor, 'save_problem', 'problem', clean['id'], {'previous_id': problem_id})
            return self.problem_data(db, clean['id'])

    def assignment(self, actor, payload):
        starts, due = date(payload.get('starts_at')), date(payload.get('due_at'))
        if starts and due and starts >= due:
            raise EssayError('마감은 시작 시간 이후여야 합니다.')
        with self.connection() as db:
            self.own_class(db, actor, payload.get('class_id'))
            problem = self.problem_data(db, payload.get('problem_id'))
            if problem['author_id'] != actor:
                raise EssayError('작성한 문제만 배포할 수 있습니다.', 403)
            if not problem['rubrics']:
                raise EssayError('배포 전 평가 기준을 설정해 주세요.')
            student_id = payload.get('student_id') or None
            if student_id and not db.execute("SELECT 1 FROM class_members WHERE class_id=? AND student_id=? AND status='active'", (payload['class_id'], student_id)).fetchone():
                raise EssayError('학급에 소속된 학생을 선택해 주세요.')
            assignment_id = ident()
            db.execute('INSERT INTO assignments(id,problem_id,class_id,student_id,starts_at,due_at,allow_late,created_at) VALUES (?,?,?,?,?,?,?,?)',
                       (assignment_id,problem['id'],payload['class_id'],student_id,starts,due,int(payload.get('allow_late') is True),utc_now()))
            db.execute('INSERT INTO essay_snapshots VALUES (?,?)', (assignment_id,json.dumps(problem,ensure_ascii=False)))
            self._audit(db, actor, 'publish', 'assignment', assignment_id)
            return {'id': assignment_id}

    def assigned(self, db, actor, assignment_id):
        self.role(db, actor, 'student')
        row = db.execute("SELECT a.* FROM assignments a JOIN class_members m ON m.class_id=a.class_id WHERE a.id=? AND m.student_id=? AND m.status='active' AND (a.student_id IS NULL OR a.student_id=?)", (assignment_id,actor,actor)).fetchone()
        if not row:
            raise EssayError('배정된 과제만 열람할 수 있습니다.', 403)
        return dict(row)

    def snapshot(self, db, assignment):
        snap = db.execute('SELECT data FROM essay_snapshots WHERE assignment_id=?', (assignment['id'],)).fetchone()
        return json.loads(snap['data']) if snap else self.problem_data(db, assignment['problem_id'])

    def assignments(self, actor):
        with self.connection() as db:
            user = db.execute('SELECT role FROM users WHERE id=?', (actor,)).fetchone()
            if user and user['role'] == 'teacher':
                rows = db.execute('SELECT a.*,c.name AS class_name,p.title FROM assignments a JOIN classes c ON c.id=a.class_id JOIN problems p ON p.id=a.problem_id WHERE c.teacher_id=? ORDER BY a.created_at DESC', (actor,))
            else:
                self.role(db, actor, 'student')
                rows = db.execute("SELECT a.*,p.title,an.submission_status,an.grading_status FROM assignments a JOIN class_members m ON m.class_id=a.class_id JOIN problems p ON p.id=a.problem_id LEFT JOIN answers an ON an.assignment_id=a.id AND an.student_id=? WHERE m.student_id=? AND m.status='active' AND (a.student_id IS NULL OR a.student_id=?) ORDER BY a.created_at DESC", (actor,actor,actor))
            return [dict(r) for r in rows]

    def latest(self, db, answer):
        if not answer:
            return None
        version = db.execute('SELECT * FROM answer_versions WHERE answer_id=? AND version=?', (answer['id'],answer['current_version'])).fetchone()
        return dict(version) if version else None

    def detail(self, actor, assignment_id):
        with self.connection() as db:
            assignment = self.assigned(db, actor, assignment_id)
            problem = self.snapshot(db, assignment)
            for key in ['model_answer','author_id']:
                problem.pop(key, None)
            answer_row = db.execute('SELECT * FROM answers WHERE assignment_id=? AND student_id=?', (assignment_id,actor)).fetchone()
            answer = dict(answer_row) if answer_row else None
            version = self.latest(db, answer)
            result = None
            if version:
                # Only the newest grading revision counts; a corrected draft hides the previous publication.
                grade = db.execute('SELECT * FROM grading_results WHERE answer_version_id=? ORDER BY rowid DESC LIMIT 1', (version['id'],)).fetchone()
                if grade and grade['confirmed']:
                    f = db.execute('SELECT body,public FROM feedback WHERE grading_id=?', (grade['id'],)).fetchone()
                    if f and f['public']:
                        result = {'total_score': grade['total_score'], 'level':grade['level'], 'feedback': f['body'], 'scores': {r['rubric_id']:r['score'] for r in db.execute('SELECT * FROM grading_scores WHERE grading_id=?',(grade['id'],))}}
            history = [dict(r) for r in db.execute('SELECT version,body,saved_at,submitted_at FROM answer_versions WHERE answer_id=? AND submitted_at IS NOT NULL ORDER BY version', (answer['id'],))] if answer else []
            exception = db.execute('SELECT * FROM essay_exceptions WHERE assignment_id=? AND student_id=?', (assignment_id,actor)).fetchone()
            if exception:
                assignment['due_at'] = exception['due_at'] or assignment['due_at']
                assignment['allow_resubmission'] = exception['allow_resubmission']
            return {'assignment':assignment,'problem':problem,'answer':answer,'version':version,'result':result,'history':history}

    def save(self, actor, payload):
        text(payload.get('body',''), '답안', 50000, False)
        body = payload.get('body','')
        submit = payload.get('submit') is True
        if submit and not body:
            raise EssayError('답안을 작성해 주세요.')
        with self.connection() as db:
            assignment = self.assigned(db, actor, payload.get('assignment_id'))
            request_id = payload.get('request_id')
            fingerprint = hashlib.sha256(json.dumps({k:payload.get(k) for k in ['assignment_id','body','expected_version','submit']},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
            if request_id is not None:
                text(request_id,'저장 요청 ID',100)
                receipt = db.execute('SELECT * FROM essay_receipts WHERE actor_id=? AND request_id=?',(actor,request_id)).fetchone()
                if receipt:
                    if receipt['fingerprint'] != fingerprint:
                        raise EssayError('동일 요청 ID의 내용이 달라졌습니다.',409)
                    return json.loads(receipt['response'])
            existing = db.execute('SELECT * FROM answers WHERE assignment_id=? AND student_id=?', (assignment['id'],actor)).fetchone()
            existing = dict(existing) if existing else None
            latest = self.latest(db, existing)
            if existing and existing['submission_status'] in {'submitted','resubmission_complete'}:
                if submit and latest['body'] == body:
                    return {'answer_id':existing['id'],'version':existing['current_version'],'status':existing['submission_status'],'saved_at':latest['saved_at']}
                raise EssayError('제출된 답안은 수정할 수 없습니다.', 409)
            ex = db.execute('SELECT * FROM essay_exceptions WHERE assignment_id=? AND student_id=?',(assignment['id'],actor)).fetchone()
            due = ex['due_at'] if ex and ex['due_at'] else assignment['due_at']
            now = datetime.now(timezone.utc)
            if assignment['status'] != 'published' or (assignment['starts_at'] and now < datetime.fromisoformat(assignment['starts_at'])):
                raise EssayError('아직 제출 기간이 아닙니다.', 409)
            if due and now > datetime.fromisoformat(due) and not assignment['allow_late']:
                raise EssayError('마감된 과제입니다. 선생님께 기한 연장을 요청해 주세요.', 409)
            current = existing['current_version'] if existing else 0
            if type(payload.get('expected_version')) is not int or payload['expected_version'] != current:
                raise EssayError('다른 창에서 답안이 변경되었습니다. 새로 열어 확인해 주세요.',409)
            answer_id = existing['id'] if existing else ident()
            if not existing:
                db.execute('INSERT INTO answers(id,assignment_id,student_id) VALUES (?,?,?)',(answer_id,assignment['id'],actor))
            version,stamp = current+1,utc_now()
            version_id = ident()
            db.execute('INSERT INTO answer_versions VALUES (?,?,?,?,?,?)',(version_id,answer_id,version,body,stamp,stamp if submit else None))
            status = ('resubmission_complete' if existing and existing['submitted_at'] else 'submitted') if submit else 'draft'
            db.execute("UPDATE answers SET current_version=?,submission_status=?,grading_status='ungraded',submitted_at=COALESCE(?,submitted_at) WHERE id=?",(version,status,stamp if submit else None,answer_id))
            if submit:
                self._audit(db,actor,'submit','answer',answer_id,{'version':version})
            response = {'answer_id':answer_id,'version':version,'status':status,'saved_at':stamp}
            if request_id:
                db.execute('INSERT INTO essay_receipts VALUES (?,?,?,?)',(actor,request_id,fingerprint,json.dumps(response)))
            return response

    def submissions(self, actor, assignment_id):
        with self.connection() as db:
            row = db.execute('SELECT * FROM assignments WHERE id=?',(assignment_id,)).fetchone()
            if not row:
                raise EssayError('과제를 찾을 수 없습니다.',404)
            assignment = dict(row)
            self.own_class(db,actor,assignment['class_id'])
            rows = db.execute("SELECT u.id AS student_id,u.display_name AS name,m.number,a.* FROM class_members m JOIN users u ON u.id=m.student_id LEFT JOIN answers a ON a.student_id=u.id AND a.assignment_id=? WHERE m.class_id=? AND m.status='active' AND (? IS NULL OR u.id=?) ORDER BY CAST(m.number AS INTEGER),u.display_name",(assignment_id,assignment['class_id'],assignment['student_id'],assignment['student_id']))
            result=[]
            for row in rows:
                item=dict(row)
                item['version']=self.latest(db,item) if item['id'] else None
                item['grade']=None
                if item['version']:
                    grade=db.execute('SELECT * FROM grading_results WHERE answer_version_id=? ORDER BY rowid DESC LIMIT 1',(item['version']['id'],)).fetchone()
                    if grade:
                        item['grade']=dict(grade)
                        f=db.execute('SELECT * FROM feedback WHERE grading_id=?',(grade['id'],)).fetchone()
                        item['grade']['feedback']=f['body'] if f else ''
                        item['grade']['public']=bool(f['public']) if f else False
                        item['grade']['scores']={r['rubric_id']:r['score'] for r in db.execute('SELECT * FROM grading_scores WHERE grading_id=?',(grade['id'],))}
                result.append(item)
            return {'assignment':assignment,'problem':self.snapshot(db,assignment),'students':result}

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
            self.own_class(db,actor,assignment['class_id'])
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
            self.own_class(db,actor,assignment['class_id'])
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
            self.own_class(db,actor,assignment['class_id'])
            student=payload.get('student_id')
            self.assigned(db,student,assignment['id'])
            due=date(payload.get('due_at'))
            retry=payload.get('allow_resubmission') is True
            db.execute('INSERT OR REPLACE INTO essay_exceptions VALUES (?,?,?,?)',(assignment['id'],student,due,int(retry)))
            if retry:
                db.execute("UPDATE answers SET submission_status='revision_allowed',grading_status='ungraded' WHERE assignment_id=? AND student_id=?",(assignment['id'],student))
            self._audit(db,actor,'allow_revision','assignment',assignment['id'],{'student_id':student,'due_at':due})
            return {'status':'updated'}

    def export_csv(self, actor, class_id):
        with self.connection() as db:
            self.own_class(db,actor,class_id)
        output=io.StringIO(newline='')
        writer=csv.writer(output)
        writer.writerow(['과제','학생번호','이름','제출상태','제출시각','답안','채점상태','총점','성취수준','항목별점수','피드백','공개여부'])
        def safe(value):
            value='' if value is None else str(value)
            return "'"+value if value.lstrip().startswith(('=','+','-','@')) or value.startswith(('\t','\r','\n')) else value
        for a in self.assignments(actor):
            if a['class_id']!=class_id:
                continue
            report=self.submissions(actor,a['id'])
            for s in report['students']:
                grade=s['grade'] or {}
                writer.writerow([safe(v) for v in [a['title'],s['number'],s['name'],s['submission_status'] or 'not_started',s['submitted_at'],(s['version'] or {}).get('body',''),s['grading_status'] or 'ungraded',grade.get('total_score'),grade.get('level'),json.dumps(grade.get('scores',{}),ensure_ascii=False),grade.get('feedback',''),grade.get('public',False)]])
        return '\ufeff'+output.getvalue()
