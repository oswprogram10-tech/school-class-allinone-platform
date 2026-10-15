"""Additive P1 and operational features; no external calls or destructive cleanup."""
import base64
import binascii
import difflib
import hashlib
import json
import re
import uuid
from datetime import datetime, timezone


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
            for a in db.execute('SELECT * FROM assignments WHERE class_id=? ORDER BY created_at',(class_id,)).fetchall():
                try:self.assignment_access(db,actor,a['id'],'analyze')
                except self.Error:continue
                p=self.snapshot(db,a);signature=hashlib.sha256(json.dumps({'problem_id':p['id'],'mode':p.get('evaluation_mode','score'),'rubrics':p['rubrics']},sort_keys=True,ensure_ascii=False).encode()).hexdigest()
                group=groups.setdefault(signature,{'problem':p['title'],'mode':p.get('evaluation_mode','score'),'rubrics':p['rubrics'],'records':[]})
                for row in db.execute('SELECT a.student_id,u.display_name,v.id AS version_id,v.version,v.submitted_at FROM answers a JOIN users u ON u.id=a.student_id JOIN answer_versions v ON v.answer_id=a.id WHERE a.assignment_id=? AND v.submitted_at IS NOT NULL ORDER BY v.submitted_at,v.version',(a['id'],)):
                    if since and row['submitted_at'][:10]<since or until and row['submitted_at'][:10]>until:continue
                    g=db.execute('SELECT g.*,f.body,f.public FROM grading_results g JOIN feedback f ON f.grading_id=g.id WHERE g.answer_version_id=? ORDER BY g.rowid DESC LIMIT 1',(row['version_id'],)).fetchone()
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
            return {'groups':list(groups.values()),'students':students,'comparison_rule':'동일 문제 버전·평가 방식·루브릭 그룹, 기간 내 학생별 최신 확정 평가만 평균; 전체 버전은 성장 이력에 보존. 점수·수준·피드백형 혼합 평균 없음'}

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
