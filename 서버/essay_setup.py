"""Account-scoped first-run preferences and explicitly self-reported readiness.

Saving setup never certifies school approval, physical tests or the 35-user SLA.
"""
import json
import math
import uuid
from datetime import datetime, timedelta, timezone
try:
    from .essay_features import stamp
except ImportError:
    from essay_features import stamp


def defaults():
    return {'school':'','devices':{'pc':1,'phone':0,'chromebook':0,'tablet':0},
            'device_test':{'status':'not_tested','date':'','notes':''},
            'network':{'name':'','status':'not_tested','date':'','tested_devices':0,'notes':''},
            'login_target_seconds':3.0,'acknowledged':False}


class EssaySetupMixin:
    def initialize_features(self):
        super().initialize_features()
        with self.connection() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS essay_teacher_setup (
                    owner_id TEXT PRIMARY KEY REFERENCES users(id), document TEXT NOT NULL,
                    revision INTEGER NOT NULL, completed_at TEXT, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS essay_login_measurements (
                    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id),
                    elapsed_ms REAL NOT NULL, source TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS essay_ai_accounts (
                    owner_id TEXT PRIMARY KEY REFERENCES users(id), encrypted_key TEXT NOT NULL,
                    model TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 0,
                    revision INTEGER NOT NULL, updated_at TEXT NOT NULL
                );
            ''')

    def setup_document(self, value):
        if not isinstance(value,dict):self.feature_error('개인 운영 설정을 확인해 주세요.')
        clean=defaults();clean['school']=self.feature_text(value.get('school',''),'학교 표시 이름',100,False)
        devices=value.get('devices',clean['devices'])
        if not isinstance(devices,dict):self.feature_error('기기 수를 확인해 주세요.')
        clean['devices']={}
        for kind in ['pc','phone','chromebook','tablet']:
            n=devices.get(kind,0)
            if type(n) is not int or not 0<=n<=100:self.feature_error('기기 수는 0~100대의 정수로 입력해 주세요.')
            clean['devices'][kind]=n
        for kind in ['device_test','network']:
            entry=value.get(kind,clean[kind])
            if not isinstance(entry,dict) or entry.get('status','not_tested') not in {'not_tested','passed','needs_attention'}:self.feature_error('시험 상태를 확인해 주세요.')
            state=entry.get('status','not_tested');day=entry.get('date','')
            if not isinstance(day,str):self.feature_error('시험일을 확인해 주세요.')
            if day:
                try:
                    parsed=datetime.strptime(day,'%Y-%m-%d')
                    if parsed.strftime('%Y-%m-%d')!=day or parsed.date()>(datetime.now(timezone.utc)+timedelta(hours=9)).date():raise ValueError()
                except ValueError:self.feature_error('시험일은 오늘 또는 이전의 유효한 날짜여야 합니다.')
            notes=self.feature_text(entry.get('notes',''),'시험 기기·브라우저·확인 내용',3000,False)
            if state!='not_tested' and (not day or not notes):self.feature_error('시험한 날짜와 기기·브라우저·확인 내용을 기록해 주세요.')
            clean[kind]={'status':state,'date':day,'notes':notes}
            if kind=='device_test' and state!='not_tested' and not sum(clean['devices'].values()):self.feature_error('시험한 실물 기기를 등록해 주세요.')
            if kind=='network':
                n=entry.get('tested_devices',0)
                if type(n) is not int or not 0<=n<=100:self.feature_error('학교망 시험 기기 수를 확인해 주세요.')
                if state!='not_tested' and n<1:self.feature_error('학교망 시험에 사용한 실물 기기 수를 입력해 주세요.')
                clean[kind].update(name=self.feature_text(entry.get('name',''),'학교망 표시 이름',300,False),tested_devices=n)
        target=value.get('login_target_seconds',3)
        if type(target) not in {int,float} or not math.isfinite(target) or not .5<=target<=30:self.feature_error('개인 로그인 목표는 0.5~30초로 입력해 주세요.')
        clean['login_target_seconds']=float(target);clean['acknowledged']=value.get('acknowledged') is True
        return clean

    def teacher_setup(self, actor):
        with self.connection() as db:
            self.role(db,actor,'teacher')
            row=db.execute('SELECT * FROM essay_teacher_setup WHERE owner_id=?',(actor,)).fetchone()
            samples=[dict(r) for r in db.execute('SELECT elapsed_ms,source,created_at FROM essay_login_measurements WHERE owner_id=? ORDER BY rowid DESC LIMIT 20',(actor,))]
            policy=self.policy_for_db(db,actor)
        doc=json.loads(row['document']) if row else defaults()
        times=sorted(r['elapsed_ms'] for r in samples);p95=times[max(0,math.ceil(len(times)*.95)-1)] if times else None
        return {'document':doc,'revision':row['revision'] if row else 0,'completed':bool(row and row['completed_at']),
                'policy':policy,'standard_target_seconds':3,'standard_concurrent_students':35,
                'measurements':{'samples':samples,'count':len(times),'p95_ms':p95,
                    'personal_target_met':p95<=doc['login_target_seconds']*1000 if times else None,
                    'standard_three_seconds_met':p95<=3000 if times else None,
                    'source':'teacher_browser_reported','school_35_device_verified':False},
                'readiness_source':'teacher_self_reported','school_35_device_verified':False}

    def teacher_setup_save(self, actor, payload):
        clean=self.setup_document(payload.get('document'))
        if type(payload.get('revision')) is not int:self.feature_error('설정 버전을 확인해 주세요.')
        complete=payload.get('complete') is True
        if complete and not clean['acknowledged']:self.feature_error('개인 설정과 실제 시험·학교 승인 차이를 확인해 주세요.')
        policy_input=payload.get('policy')
        with self.connection() as db:
            self.role(db,actor,'teacher')
            row=db.execute('SELECT * FROM essay_teacher_setup WHERE owner_id=?',(actor,)).fetchone()
            revision=row['revision'] if row else 0
            if revision!=payload['revision']:self.feature_error('다른 창에서 설정이 변경되었습니다. 다시 열어 확인해 주세요.',409)
            if policy_input is not None:
                if not isinstance(policy_input,dict):self.feature_error('개인정보 처리 정책을 확인해 주세요.')
                previous=self.policy_for_db(db,actor)
                # Personal policy confirmation does not bypass the explicit external-send gate.
                policy=self.normalize_policy({**previous,**{k:policy_input.get(k,'') for k in ['purpose','items','retention','contact','deletion_procedure','backup_retention','consent_procedure','confirmation_note','ai_review']},'approved':policy_input.get('approved') is True,'external_ai_approved':policy_input.get('external_ai_approved') is True})
                if policy['approved'] and not policy.get('confirmation_note'):self.feature_error('개인정보 정책 확인 근거를 기록해 주세요.')
                db.execute('INSERT OR REPLACE INTO essay_policies VALUES (?,?,?)',(actor,json.dumps(policy,ensure_ascii=False),stamp()))
                self._audit(db,actor,'policy_update','user',actor,{'source':'teacher_setup','approved':policy['approved']})
            if payload.get('ai_account') is not None:self.save_ai_account_db(db,actor,payload['ai_account'])
            now=stamp();completed=now if complete else None
            db.execute('INSERT OR REPLACE INTO essay_teacher_setup VALUES (?,?,?,?,?)',(actor,json.dumps(clean,ensure_ascii=False),revision+1,completed,now))
            self._audit(db,actor,'teacher_setup_save','user',actor,{'revision':revision+1,'configured':complete,'test_source':'self_reported'})
        return self.teacher_setup(actor)

    def login_measurement(self, actor, payload):
        elapsed=payload.get('elapsed_ms')
        if type(elapsed) not in {int,float} or not math.isfinite(elapsed) or not 0<=elapsed<=120000:self.feature_error('로그인 측정 시간을 확인해 주세요.')
        with self.connection() as db:
            self.role(db,actor,'teacher')
            count=db.execute('SELECT count(*) FROM essay_login_measurements WHERE owner_id=? AND substr(created_at,1,10)=?',(actor,stamp()[:10])).fetchone()[0]
            if count>=100:self.feature_error('오늘의 로그인 측정 기록 한도에 도달했습니다.',429)
            db.execute('INSERT INTO essay_login_measurements VALUES (?,?,?,?,?)',(uuid.uuid4().hex,actor,float(elapsed),'teacher_browser_login_click_to_view',stamp()))
        return {'recorded':True,'school_35_device_verified':False}
