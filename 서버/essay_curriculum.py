"""Teacher-reviewed immutable catalogs and version-bound student criteria."""
import copy
import hashlib
import json
import re
import uuid
from urllib.parse import urlsplit
from datetime import datetime, timezone

SCHEMA_VERSION = 6
REVIEW_KEYS = ('alignment', 'language', 'evidence', 'fairness')


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


class EssayCurriculumMixin:
    def initialize_features(self):
        super().initialize_features()
        with self.connection() as db:
            for sql in [
                '''CREATE TABLE IF NOT EXISTS curriculum_releases (
                    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id),
                    content_hash TEXT NOT NULL, document TEXT NOT NULL, reviewed_at TEXT NOT NULL,
                    archived INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(owner_id,content_hash))''',
                '''CREATE TABLE IF NOT EXISTS standards (
                    id TEXT PRIMARY KEY, release_id TEXT NOT NULL REFERENCES curriculum_releases(id),
                    code TEXT NOT NULL, body TEXT NOT NULL, subject TEXT NOT NULL,
                    grade_band TEXT NOT NULL, content_area TEXT NOT NULL, source_location TEXT NOT NULL,
                    UNIQUE(release_id,code))''',
                'CREATE INDEX IF NOT EXISTS standards_release ON standards(release_id)',
                '''CREATE TABLE IF NOT EXISTS problem_learning_specs (
                    problem_id TEXT PRIMARY KEY REFERENCES problems(id), document TEXT NOT NULL)'''
            ]:db.execute(sql)
            db.execute('INSERT OR IGNORE INTO foundation_migrations VALUES (?,?)',
                       (SCHEMA_VERSION, datetime.now(timezone.utc).isoformat()))
            db.execute("UPDATE schema_meta SET value=? WHERE key='schema_version'", (str(SCHEMA_VERSION),))

    def curriculum_package(self, package):
        if not isinstance(package, dict) or set(package) != {'format','release','standards'} or package['format'] != 'think-grow-curriculum/v1':
            raise self.Error('교육과정 파일 형식과 항목을 확인해 주세요.')
        release = package['release']
        keys = {'title','edition','source_title','source_url','source_file_sha256','license_name','license_url','review_note'}
        if not isinstance(release,dict) or set(release) != keys:
            raise self.Error('출처·개정 버전·이용 조건·검수 기록을 모두 입력해 주세요.')
        clean = {k:self.feature_text(release.get(k),k,2000 if k=='review_note' else 1000) for k in sorted(keys)}
        for key in ['source_url','license_url']:
            try:
                parsed=urlsplit(clean[key])
                valid=parsed.scheme=='https' and bool(parsed.hostname) and not parsed.username and not parsed.password and not parsed.fragment
                parsed.port
            except ValueError:valid=False
            if not valid:raise self.Error('출처와 이용 조건은 비밀정보 없는 HTTPS 주소로 입력해 주세요.')
        if not re.fullmatch('[0-9a-fA-F]{64}',clean['source_file_sha256']):
            raise self.Error('검수한 원본 파일의 SHA-256을 입력해 주세요.')
        clean['source_file_sha256']=clean['source_file_sha256'].lower()
        standards=package['standards']
        if not isinstance(standards,list) or not 1<=len(standards)<=500:
            raise self.Error('교육과정 파일은 1~500개 기준을 포함해야 합니다.')
        normalized=[];codes=set()
        for item in standards:
            required={'code','body','subject','grade_band','content_area','source_location'}
            if not isinstance(item,dict) or set(item)!=required:raise self.Error('성취기준 항목과 원문 위치를 확인해 주세요.')
            row={k:self.feature_text(item[k],k,4000 if k=='body' else 200) for k in sorted(required)}
            if row['code'] in codes:raise self.Error('같은 개정판 안에서 성취기준 코드가 중복되었습니다.')
            codes.add(row['code']);normalized.append(row)
        result={'format':package['format'],'release':clean,'standards':sorted(normalized,key=lambda r:r['code'])}
        if len(canonical(result).encode('utf-8'))>180000:raise self.Error('교육과정 파일은 180KB 이내로 나누어 주세요.',413)
        return result

    def teacher_readiness(self, actor):
        """Two booleans for the teacher menu's step locks. Reads only; never returns documents."""
        with self.read_connection() as db:
            self.role(db,actor,'teacher')
            curriculum=False
            for row in db.execute('SELECT document FROM curriculum_releases WHERE owner_id=? AND archived=0',(actor,)):
                try:document=json.loads(row['document'])
                except (TypeError,ValueError):document={}
                if not isinstance(document,dict) or document.get('review_status')!='unverified':
                    curriculum=True;break
            inquiry=bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inquiry_activities'").fetchone()) and                 db.execute('SELECT 1 FROM inquiry_activities WHERE teacher_id=? LIMIT 1',(actor,)).fetchone() is not None
            graded=db.execute(
                'SELECT 1 FROM grading_results g JOIN answer_versions v ON v.id=g.answer_version_id '
                'JOIN answers an ON an.id=v.answer_id JOIN assignments a ON a.id=an.assignment_id '
                'JOIN classes c ON c.id=a.class_id WHERE g.confirmed=1 AND c.teacher_id=? LIMIT 1',(actor,)).fetchone() is not None
        # The course-design and adaptive-path screens exist only online, so they are never present here.
        return {'curriculum':curriculum,'graded':graded,'inquiry':inquiry,'courses':False,'adaptive':False}

    def curriculum_preview(self, actor, payload):
        with self.read_connection() as db:self.role(db,actor,'teacher')
        package=self.curriculum_package(payload.get('package'))
        return {'package':package,'count':len(package['standards']),
                'preview_hash':hashlib.sha256((actor+canonical(package)).encode()).hexdigest(),
                'notice':'출처·최신 개정·원문 일치·이용 조건을 교사가 확인한 후 저장하세요. 앱이 공식 자료 여부를 자동 인증하지 않습니다.'}

    def curriculum_import(self, actor, payload):
        preview=self.curriculum_preview(actor,payload)
        if payload.get('reviewed') is not True or payload.get('preview_hash')!=preview['preview_hash']:
            raise self.Error('현재 파일의 원문과 이용 조건을 미리보기에서 확인해 주세요.',409)
        package=preview['package'];digest=hashlib.sha256(canonical(package).encode()).hexdigest()
        with self.connection() as db:
            self.role(db,actor,'teacher')
            existing=db.execute('SELECT id FROM curriculum_releases WHERE owner_id=? AND content_hash=?',(actor,digest)).fetchone()
            if existing:return {'id':existing['id'],'created':False,'count':len(package['standards'])}
            rid=uuid.uuid4().hex
            db.execute('INSERT INTO curriculum_releases(id,owner_id,content_hash,document,reviewed_at) VALUES (?,?,?,?,?)',
                       (rid,actor,digest,canonical(package['release']),datetime.now(timezone.utc).isoformat()))
            for item in package['standards']:
                db.execute('INSERT INTO standards VALUES (?,?,?,?,?,?,?,?)',
                    (uuid.uuid4().hex,rid,item['code'],item['body'],item['subject'],item['grade_band'],item['content_area'],item['source_location']))
            self._audit(db,actor,'curriculum_import','curriculum',rid,{'count':len(package['standards']),'content_hash':digest})
        return {'id':rid,'created':True,'count':len(package['standards'])}

    def curriculum_search(self, actor, query='', subject='', grade_band='', release_id='', offset='0', selected=''):
        query=self.feature_text(query,'검색어',200,False)
        try:offset=int(offset)
        except (ValueError,TypeError):raise self.Error('검색 위치를 확인해 주세요.')
        if offset<0 or offset>100000:raise self.Error('검색 위치를 확인해 주세요.')
        with self.read_connection() as db:
            self.role(db,actor,'teacher')
            releases=[dict(r,document=json.loads(r['document'])) for r in db.execute(
                'SELECT id,document,content_hash,reviewed_at,archived FROM curriculum_releases WHERE owner_id=? ORDER BY reviewed_at DESC',(actor,))]
            clauses=['r.owner_id=?'];values=[actor]
            if not selected:clauses.append('r.archived=0')
            if selected:
                ids=selected.split(',')
                if len(ids)>20 or any(not re.fullmatch('[0-9a-f]{32}',i) for i in ids):raise self.Error('선택한 기준을 확인해 주세요.')
                clauses.append('s.id IN ('+','.join('?' for _ in ids)+')');values.extend(ids)
            if query:
                clauses.append("(instr(s.code,?)>0 OR instr(s.body,?)>0 OR instr(s.content_area,?)>0)");values.extend([query]*3)
            for name,value in [('subject',subject),('grade_band',grade_band),('release_id',release_id)]:
                if value:clauses.append('s.'+name+'=?');values.append(self.feature_text(value,name,200))
            sql=' FROM standards s JOIN curriculum_releases r ON r.id=s.release_id WHERE '+' AND '.join(clauses)
            total=db.execute('SELECT count(*)'+sql,values).fetchone()[0]
            rows=[dict(r) for r in db.execute('SELECT s.*,r.document AS release_document'+sql+' ORDER BY s.code,s.id LIMIT 100 OFFSET ?',values+[offset])]
            for row in rows:row['release']=json.loads(row.pop('release_document'))
            return {'releases':releases,'standards':rows,'total':total,'offset':offset,'next_offset':offset+100 if offset+100<total else None}

    def curriculum_archive(self, actor, payload):
        if type(payload.get('archived')) is not bool:raise self.Error('교육과정 보관 상태를 확인해 주세요.')
        with self.connection() as db:
            self.role(db,actor,'teacher')
            if not db.execute('SELECT 1 FROM curriculum_releases WHERE id=? AND owner_id=?',(payload.get('id'),actor)).fetchone():
                raise self.Error('본인이 검수한 자료만 보관할 수 있습니다.',403)
            db.execute('UPDATE curriculum_releases SET archived=? WHERE id=?',(int(payload['archived']),payload['id']))
            self._audit(db,actor,'curriculum_archive','curriculum',payload['id'],{'archived':payload['archived']})
        return {'archived':payload['archived']}

    def problem_data(self, db, problem_id):
        result=super().problem_data(db,problem_id)
        saved=db.execute('SELECT document FROM problem_learning_specs WHERE problem_id=?',(problem_id,)).fetchone()
        if saved:
            spec=json.loads(saved['document']);descriptions=spec.pop('student_descriptions')
            result['learning']=spec
            for rubric in result['rubrics']:rubric['student_description']=descriptions.get(rubric['id'],'')
        return result

    def save_learning_spec(self, db, actor, problem_id, payload, rubrics):
        spec=payload.get('learning')
        if spec is None and not any(r.get('student_description') for r in rubrics):return
        allowed_keys = {'standard_ids', 'review', 'scaffold'}
        if not isinstance(spec,dict) or not set(spec).issubset(allowed_keys) or not {'standard_ids','review'}.issubset(set(spec)):
            raise self.Error('성취기준 연결과 문항 점검을 확인해 주세요.')
        ids=spec['standard_ids'];review=spec['review']
        if (not isinstance(ids,list) or len(ids)>20 or any(not isinstance(i,str) for i in ids)
                or len(set(ids))!=len(ids) or not isinstance(review,dict) or set(review)!=set(REVIEW_KEYS)
                or any(type(v) is not bool for v in review.values())):
            raise self.Error('성취기준 선택과 점검 항목을 확인해 주세요.')
        standards=[]
        subject=db.execute('SELECT subject FROM problems WHERE id=?',(problem_id,)).fetchone()[0]
        for sid in ids:
            row=db.execute('SELECT s.*,r.document AS release_document FROM standards s JOIN curriculum_releases r ON r.id=s.release_id '
                           'WHERE s.id=? AND r.owner_id=? AND r.archived=0',(sid,actor)).fetchone()
            if not row:raise self.Error('본인이 검수한 교육과정 기준을 선택해 주세요.',403)
            release_document=json.loads(row['release_document'])
            if release_document.get('review_status')=='unverified':
                raise self.Error('검수 상태가 확인되지 않은 교육과정 기준은 문제와 성취기준 분석에 연결할 수 없습니다. 원문과 검수 기록을 먼저 확인해 주세요.',409)
            if row['subject']!=subject:raise self.Error('문제 교과와 성취기준 교과가 다릅니다.')
            item=dict(row);item['release']=release_document;standards.append(item)
        document={'version':1,'standards':standards,'review':review,
                  'student_descriptions':{r['id']:r.get('student_description','') for r in rubrics}}
        raw_sc = spec.get('scaffold')
        if raw_sc is not None:
            if not isinstance(raw_sc, dict):
                raise self.Error('글쓰기 비계 형식을 확인해 주세요.')
            allowed_sc_keys = {'keywords', 'graphic_organizer', 'sentence_starters', 'approved', 'teacher_memo'}
            if not set(raw_sc).issubset(allowed_sc_keys):
                raise self.Error('글쓰기 비계 항목을 확인해 주세요.')
            keywords = raw_sc.get('keywords', [])
            if not isinstance(keywords, list) or any(not isinstance(w, str) for w in keywords):
                raise self.Error('핵심 낱말 목록을 확인해 주세요.')
            graphic = raw_sc.get('graphic_organizer', '')
            if not isinstance(graphic, str):
                raise self.Error('생각 정리 틀을 확인해 주세요.')
            starters = raw_sc.get('sentence_starters', [])
            if not isinstance(starters, list) or any(not isinstance(s, str) for s in starters):
                raise self.Error('문장 시작 도우미 목록을 확인해 주세요.')
            if 'approved' in raw_sc:
                if type(raw_sc['approved']) is not bool:
                    raise self.Error('비계 승인 여부를 확인해 주세요.')
                approved_val = raw_sc['approved']
            else:
                approved_val = False
            clean_sc = {
                'keywords': [w.strip() for w in keywords if w.strip()],
                'graphic_organizer': graphic.strip(),
                'sentence_starters': [s.strip() for s in starters if s.strip()],
                'approved': approved_val
            }
            if 'teacher_memo' in raw_sc:
                if not isinstance(raw_sc['teacher_memo'], str):
                    raise self.Error('교사용 비계 메모를 확인해 주세요.')
                clean_sc['teacher_memo'] = raw_sc['teacher_memo']
            document['scaffold'] = clean_sc
        db.execute('INSERT INTO problem_learning_specs VALUES (?,?)',(problem_id,canonical(document)))

    def require_learning_review(self, db, problem):
        if 'learning' not in problem:return  # Legacy assignments remain usable without silent conversion.
        if not all(problem['learning']['review'].get(k) is True for k in REVIEW_KEYS):
            raise self.Error('배포 전에 학습 목표·쉬운 문장·판단 근거·공정성 점검을 완료해 주세요.',409)
        if any(not r.get('student_description','').strip() for r in problem['rubrics']):
            raise self.Error('배포 전에 모든 평가 요소의 학생용 문장을 작성해 주세요.',409)
        for standard in problem['learning']['standards']:
            release=db.execute('SELECT document FROM curriculum_releases WHERE id=? AND archived=0',(standard['release_id'],)).fetchone()
            if not release:
                raise self.Error('보관된 교육과정 자료가 연결되어 있습니다. 문제의 기준을 다시 확인해 주세요.',409)
            try:
                release_document=json.loads(release['document'])
            except (TypeError,ValueError):
                release_document={}
            if release_document.get('review_status')=='unverified':
                raise self.Error('검수 상태가 확인되지 않은 교육과정 자료가 연결되어 있습니다. 문제의 기준을 다시 확인해 주세요.',409)

    def student_problem(self, problem, student_id: str = "", assignment_id: str = ""):
        try:
            from .essay_questions import sanitize_question_for_student
            from .essay_secrets import SecretStore
        except ImportError:
            from essay_questions import sanitize_question_for_student
            from essay_secrets import SecretStore
        result = sanitize_question_for_student(
            problem, student_id, assignment_id,
            matching_id_secret=(self.matching_id_secret()
                                if problem.get('question_type') == 'matching' else None))
        if 'learning' in result:
            result['learning']={'version':1,'standards':[{k:s[k] for k in ['code','body','subject','grade_band','content_area','source_location','release']} for s in result['learning']['standards']]}
            # Release review notes are teacher material, not student guidance.
            for standard in result['learning']['standards']:
                standard['release']={k:v for k,v in standard['release'].items() if k!='review_note'}
            result['rubrics']=[{k:r[k] for k in ['id','label','max_score','student_description'] if k in r} for r in result['rubrics']]
            sc = problem['learning'].get('scaffold')
            if sc and sc.get('approved') is True:
                result['learning']['scaffold'] = {
                    'keywords': list(sc.get('keywords', [])),
                    'graphic_organizer': sc.get('graphic_organizer', ''),
                    'sentence_starters': list(sc.get('sentence_starters', []))
                }
        else:
            result['rubrics']=[{k:r[k] for k in ['id','label','max_score'] if k in r} for r in result['rubrics']]
        return result

    def matching_id_secret(self):
        try:
            from .essay_secrets import SecretStore
        except ImportError:
            from essay_secrets import SecretStore
        return SecretStore(self.path).matching_id_secret()
