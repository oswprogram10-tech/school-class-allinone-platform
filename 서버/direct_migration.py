"""Local, read-only snapshot and outbound transfer bridge; credentials stay in RAM."""
import base64
import copy
import hashlib
import json
import os
import secrets
import shutil
import sqlite3
import threading
import urllib.request
import urllib.error
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit, urlencode


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(',', ':')).encode()).hexdigest()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class LocalMigrationBridge:
    def __init__(self, service):
        self.service = service
        self.root = Path(service.path).resolve().parent / '.direct-migration-private'
        self.lock = threading.RLock()
        self.credentials = {}
        self.origin = os.environ.get('THINKGROW_MIGRATION_ORIGIN', 'https://schoolclassscorecheck.web.app').rstrip('/')
        parsed = urlsplit(self.origin)
        allowed_demo = os.environ.get('THINKGROW_MIGRATION_DEMO') == '1' and self.origin == 'http://127.0.0.1:5200'
        if not allowed_demo and self.origin != 'https://schoolclassscorecheck.web.app':
            raise service.Error('이관 주소는 지정된 생각쑥쑥 운영 주소만 허용됩니다.', 403)
        if parsed.query or parsed.fragment or parsed.username or parsed.password:
            raise service.Error('이관 서버 주소를 확인해 주세요.', 403)

    def request(self, action, payload=None, *, token=None, content=None, query=None):
        url = self.origin + '/api/migration/v3/' + action
        if query:
            url += '?' + urlencode(query)
        data = content if content is not None else json.dumps(payload or {}, ensure_ascii=False).encode()
        headers = {'Content-Type': 'application/octet-stream' if content is not None else 'application/json'}
        if token:
            headers['Authorization'] = 'Bearer ' + token
        request = urllib.request.Request(url, data=data, headers=headers, method='POST')
        try:
            with urllib.request.build_opener(NoRedirect()).open(request, timeout=45) as response:
                return json.loads(response.read(2*1024*1024).decode())
        except urllib.error.HTTPError as error:
            # Forward only bounded, expected service errors, never credentials.
            try:
                result = json.loads(error.read(16384))
            except (ValueError, UnicodeError):
                result = {}
            raise self.service.Error(result.get('error', '온라인 이관 요청을 처리하지 못했습니다.'), error.code) from None
        except (urllib.error.URLError, TimeoutError):
            raise self.service.Error('온라인 연결이 끊겼습니다. 다시 연결해 재개해 주세요.', 503) from None

    def path(self, actor, snapshot_id):
        if not isinstance(snapshot_id, str) or len(snapshot_id) != 48 or any(c not in '0123456789abcdef' for c in snapshot_id):
            raise self.service.Error('이관 작업 식별자를 확인해 주세요.')
        return self.root / hashlib.sha256(actor.encode()).hexdigest() / snapshot_id

    def read(self, actor, snapshot_id):
        folder = self.path(actor, snapshot_id)
        try:
            return folder, json.loads((folder / 'snapshot.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            raise self.service.Error('이 PC의 이관 작업을 찾을 수 없습니다.', 404) from None

    def write(self, folder, state):
        path = folder / 'snapshot.json'
        temporary = folder / 'snapshot.json.tmp'
        temporary.write_text(json.dumps(state, ensure_ascii=False), encoding='utf-8')
        temporary.replace(path)

    def snapshot(self, actor, class_id, *, persist=True):
        self.root.mkdir(parents=True, exist_ok=True)
        install = self.root / 'installation-id'
        if not install.exists():
            try:
                with install.open('x', encoding='ascii') as stream:
                    stream.write(secrets.token_hex(32))
            except FileExistsError:
                pass
        source_key = digest([install.read_text(encoding='ascii'), actor, class_id])
        # Never initialize/upgrade or copy an original DB to disk. SQLite backup
        # gives one consistent source view including the WAL.
        with closing(sqlite3.connect(Path(self.service.path).resolve().as_uri()+'?mode=ro', uri=True)) as source:
            with closing(sqlite3.connect(':memory:')) as db:
                source.backup(db)
                db.row_factory = sqlite3.Row
                db.execute('PRAGMA query_only=ON')
                self.service.class_access(db, actor, class_id, 'export', roster=True)
                room = db.execute("SELECT id,name,grade,section,created_at FROM classes WHERE id=? AND teacher_id=? AND status='active'", (class_id, actor)).fetchone()
                if not room:
                    raise self.service.Error('담당 중인 활성 학급만 이관할 수 있습니다.', 403)
                students = [dict(x) for x in db.execute("SELECT u.id AS source_id,u.display_name AS name,m.number FROM class_members m JOIN users u ON u.id=m.student_id WHERE m.class_id=? AND m.status='active' AND u.role='student' AND u.status='active' ORDER BY u.id", (class_id,))]
                assignments = [dict(x) for x in db.execute('SELECT * FROM assignments WHERE class_id=? ORDER BY id', (class_id,))]
                problems = []
                problem_ids = {a['problem_id'] for a in assignments}
                problem_ids.update(x[0] for x in db.execute("SELECT id FROM problems WHERE author_id=? AND status!='archived'", (actor,)))
                for pid in sorted(problem_ids):
                    problem = self.service.problem_data(db, pid)
                    if problem.get('author_id') != actor:
                        raise self.service.Error('다른 작성자의 문항을 포함한 과제는 별도로 확인해 주세요.', 409)
                    problems.append({'source_id': pid, 'problem': {k: problem.get(k) for k in (
                        'title','grade','subject','unit','body','model_answer','hint','evaluation_mode','show_hint','teacher_memo','char_limit','question_type','question_config','created_at','updated_at')},
                        'rubrics': problem.get('rubrics', [])})
                clean_assignments = []
                for a in assignments:
                    snap = db.execute('SELECT data FROM essay_snapshots WHERE assignment_id=?', (a['id'],)).fetchone()
                    snapshot = json.loads(snap[0]) if snap else self.service.problem_data(db, a['problem_id'])
                    snapshot = self.service._migration_record_value(snapshot)
                    clean_assignments.append({
                        'source_id': a['id'], 'problem_source_id': a['problem_id'],
                        'student_source_id': a.get('student_id'), 'starts_at': a.get('starts_at'),
                        'due_at': a.get('due_at'), 'status': a.get('status'), 'created_at': a.get('created_at'),
                        'snapshot': snapshot})
                records, _ = self.service._export_migration_records(db, class_id=class_id, students=students,
                    problems=problems, assignments=clean_assignments, record_limit=100000)
                tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                files = []
                binaries = {}
                if 'essay_attachments' in tables:
                    for pid in sorted(problem_ids):
                        for raw in db.execute('SELECT * FROM essay_attachments WHERE problem_id=? ORDER BY id', (pid,)):
                            content = bytes(raw['content'])
                            meta = {'source_id':raw['id'],'kind':'attachment','problem_id':pid,'name':raw['name'],
                                    'mime':raw['mime'],'byte_size':len(content),'sha256':hashlib.sha256(content).hexdigest(),
                                    'created_at':raw['created_at']}
                            files.append(meta); binaries[raw['id']] = content
                if 'answer_media' in tables:
                    for a in clean_assignments:
                        for raw in db.execute('SELECT * FROM answer_media WHERE assignment_id=? ORDER BY id', (a['source_id'],)):
                            content = bytes(raw['content'])
                            meta = {'source_id':raw['id'],'kind':'media','assignment_id':raw['assignment_id'],
                                'student_id':raw['student_id'],'answer_version_id':raw['answer_version_id'],
                                'media_type':raw['media_type'],'name':raw['file_name'],'mime':raw['mime_type'],
                                'byte_size':len(content),'sha256':hashlib.sha256(content).hexdigest(),'created_at':raw['created_at']}
                            files.append(meta); binaries[raw['id']] = content
                links = []
                if 'answer_version_media' in tables:
                    versions = {v['source_id'] for v in records.get('answer_versions', [])}
                    for version_id in sorted(versions):
                        for raw in db.execute('SELECT * FROM answer_version_media WHERE version_id=?', (version_id,)):
                            item = dict(raw); item['source_id'] = digest(item); links.append(item)
        for index, grade in enumerate(records.get('grading_results', [])):
            grade['migration_order'] = index
        items = [{'category':'source','source_id':class_id,'data':dict(room)}]
        for category, values in [('students', students), ('problems', problems), ('assignments', clean_assignments),
                                 *records.items(), ('files', files), ('answer_version_media', links)]:
            for value in values:
                clean = self.service._migration_record_value(value)
                items.append({'category': category,'source_id':str(value['source_id']), 'data':clean})
        # A row repeated by archive rules must not masquerade as two records.
        unique = {}
        for item in items:
            key = (item['category'], item['source_id'])
            if key in unique and unique[key] != item:
                raise self.service.Error('원본 식별자가 중복되어 이관할 수 없습니다.', 409)
            unique[key] = item
        items = list(unique.values())
        fingerprint = digest(sorted(digest(item) for item in items))
        if not persist:
            return fingerprint
        snapshot_id = secrets.token_hex(24)
        folder = self.path(actor, snapshot_id)
        folder.mkdir(parents=True, mode=0o700)
        for file_id, content in binaries.items():
            (folder / (digest(file_id)+'.bin')).write_bytes(content)
        state = {'source_key':source_key,'fingerprint':fingerprint,'class_name':room['name'],
                 'class_id':class_id,'items':items, 'metadata_offset':0, 'file_offsets':{}, 'job_id':None}
        self.write(folder, state)
        return snapshot_id

    def dispatch(self, actor, action, payload):
        with self.lock:
            if action == 'list':
                root = self.root / hashlib.sha256(actor.encode()).hexdigest()
                results = []
                if root.exists():
                    for path in root.glob('*/snapshot.json'):
                        state = json.loads(path.read_text(encoding='utf-8'))
                        results.append({'snapshot_id':path.parent.name,'class_name':state['class_name'],
                                        'job_id':state.get('job_id')})
                return {'snapshots':results}
            if action == 'start':
                if payload.get('confirmed') is not True:
                    raise self.service.Error('선택한 학급 자료의 전송을 확인해 주세요.')
                snapshot_id = self.snapshot(actor, payload.get('class_id'))
            else:
                snapshot_id = payload.get('snapshot_id')
            folder, state = self.read(actor, snapshot_id)
            if action=='cleanup-local':
                if payload.get('confirmed') is not True:
                    raise self.service.Error('이 PC의 임시 이관본 삭제를 확인해 주세요.')
                resolved=folder.resolve()
                if resolved==self.root.resolve() or not resolved.is_relative_to(self.root.resolve()):
                    raise self.service.Error('임시본 경로를 확인할 수 없습니다.',403)
                shutil.rmtree(resolved)
                self.credentials.pop((actor,snapshot_id),None)
                return {'status':'deleted','note':'이 PC의 임시 이관본을 지웠습니다. 로컬 원본은 유지됩니다.'}
            if action in {'start','connect'}:
                verifier = secrets.token_urlsafe(48)
                result = self.request('pair-start', {'challenge':hashlib.sha256(verifier.encode()).hexdigest(),
                    'source_key':state['source_key'],'fingerprint':state['fingerprint'],'resume_job':state.get('job_id')})
                self.credentials[(actor,snapshot_id)] = {'pair_id':result['pair_id'],'verifier':verifier}
                return {'snapshot_id':snapshot_id, 'approval_url':self.origin+'/migration-connect.html?pair_id='+result['pair_id'],
                        'verification_code':hashlib.sha256(result['pair_id'].encode()).hexdigest()[:8].upper()}
            credentials = self.credentials.get((actor,snapshot_id), {})
            if action == 'poll':
                result = self.request('exchange', credentials)
                if result['status'] == 'connected':
                    credentials.clear(); credentials['token']=result['access_token']
                    state['job_id']=result['job_id']; self.write(folder,state)
                return {'status':result['status'], 'job_id':state.get('job_id')}
            token = credentials.get('token')
            if not token:
                raise self.service.Error('온라인 계정에 다시 연결해 주세요.',401)
            job_payload = {'job_id':state['job_id']}
            if action == 'upload-next':
                offset=state['metadata_offset']
                if offset<len(state['items']):
                    batch=[]
                    while offset<len(state['items']) and len(batch)<50:
                        candidate=state['items'][offset]
                        if len(json.dumps({**job_payload,'items':batch+[candidate]},ensure_ascii=False).encode())>512*1024:
                            break
                        batch.append(candidate);offset+=1
                    if not batch:
                        raise self.service.Error('개별 자료가 전송 허용 크기를 넘었습니다.',413)
                    self.request('upload',{**job_payload,'items':batch},token=token)
                    state['metadata_offset']=offset;self.write(folder,state)
                    return {'status':'uploading','sent':offset,'total':len(state['items'])}
                for item in state['items']:
                    if item['category']!='files':continue
                    file_id=item['source_id'];meta=item['data'];offset=state['file_offsets'].get(file_id,0)
                    if offset<meta['byte_size']:
                        with (folder/(digest(file_id)+'.bin')).open('rb') as stream:
                            stream.seek(offset);chunk=stream.read(1024*1024)
                        result=self.request('file-chunk',token=token,content=chunk,query={**job_payload,'file_id':file_id,'offset':offset})
                        state['file_offsets'][file_id]=result['next_offset'];self.write(folder,state)
                        return {'status':'uploading_file','sent':result['next_offset'],'total':meta['byte_size']}
                return {'status':'uploaded'}
            allowed={'choices','preview','confirm','status','step','cancel'}
            if action not in allowed:
                raise self.service.Error('지원하지 않는 이관 요청입니다.',404)
            if action=='confirm' and self.snapshot(actor,state['class_id'],persist=False)!=state['fingerprint']:
                raise self.service.Error('미리보기 이후 로컬 자료가 변경되었습니다. 새 이관 작업으로 다시 확인해 주세요.',409)
            result=self.request(action,{**{k:v for k,v in payload.items() if k not in {'snapshot_id','job_id'}},**job_payload},token=token)
            if action=='choices':
                result['source_class_name']=state['class_name']
                result['source_students']=[item['data'] for item in state['items'] if item['category']=='students']
            if action in {'status','step'}:
                result['review_url']=self.origin+'/migration-connect.html?job_id='+state['job_id']
            return result


def local_dispatch(handler, service, user, action, payload):
    if not action.startswith('direct-migration-'):
        return False
    if handler.command!='POST' or not handler.local_teacher() or user.get('role')!='teacher':
        raise service.Error('교사 PC에서 로그인한 교사만 이관할 수 있습니다.',403)
    if not hasattr(service,'_direct_migration'):
        service._direct_migration=LocalMigrationBridge(service)
    handler.json_response(200,service._direct_migration.dispatch(user['id'],action[len('direct-migration-'):],payload))
    return True
