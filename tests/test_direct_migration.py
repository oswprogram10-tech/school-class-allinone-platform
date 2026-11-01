"""Synthetic SQLite + real demo Firestore/Storage; never uses production data."""
import base64
import hashlib
import os
import secrets
import tempfile
import unittest
import json
import threading
import urllib.request
import urllib.error
from urllib.parse import urlsplit, parse_qs
from pathlib import Path
from datetime import timedelta
from unittest.mock import patch, MagicMock

from 서버.essay_service import EssayService
from 서버.direct_migration import LocalMigrationBridge
from cloud.config import Settings
from cloud.identity import IdentityService, IdentityError
from cloud.classroom_data import ClassroomDataService
from cloud.assessment_data import AssessmentDataService
from cloud.evaluation_materials import EvaluationMaterialsService
from cloud.direct_migration import DirectMigrationService, digest, now

ROOT = Path(__file__).resolve().parents[1]
DEMO = os.environ.get('GCLOUD_PROJECT') == 'demo-think-grow-migration' and all(os.environ.get(k) for k in (
    'FIRESTORE_EMULATOR_HOST','FIREBASE_AUTH_EMULATOR_HOST','FIREBASE_STORAGE_EMULATOR_HOST'))


class LocalSnapshotTests(unittest.TestCase):
    def setUp(self):
        folder = ROOT/'tmp'/'direct-migration-tests'
        folder.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=folder)
        self.addCleanup(self.temp.cleanup)
        self.local = EssayService(Path(self.temp.name)/'synthetic.sqlite3')
        self.local.create_user('teacher','teacher','합성 교사')
        self.local.create_user('other','teacher','합성 다른 교사')
        self.class_id = self.local.new_class('teacher',{'name':'합성 학급'})['id']
        self.student_credentials = self.local.student('teacher',{'class_id':self.class_id,'name':'합성 학생','number':'1'})
        self.sid = self.student_credentials['id']
        self.problem = self.local.problem('teacher',{'problem':{'title':'합성 문항','subject':'과학','body':'합성 질문'},
            'rubrics':[{'label':'근거','max_score':4}]})
        self.assignment = self.local.assignment('teacher',{'class_id':self.class_id,'problem_id':self.problem['id']})['id']
        self.local.attachment_add('teacher',{'problem_id':self.problem['id'],'name':'synthetic.txt','mime':'text/plain',
                                           'base64':base64.b64encode(b'synthetic attachment').decode()})
        media = self.local.upload_answer_media(self.sid,{'assignment_id':self.assignment,'media_type':'voice_answer',
            'file_name':'synthetic.wav','mime_type':'audio/wav','base64':base64.b64encode(b'RIFF'+b'\0'*4+b'WAVE'+b'\0'*32).decode()})
        self.local.save(self.sid,{'assignment_id':self.assignment,'body':'합성 답안','submit':True,'expected_version':0,
                                 'media_ids':[media['media_id']]})
        version = self.local.detail(self.sid,self.assignment)['version']
        self.local.grade('teacher',{'answer_version_id':version['id'],'scores':{r['id']:4 for r in self.problem['rubrics']},
                                    'feedback':'합성 피드백','confirm':True})
        self.bridge = LocalMigrationBridge(self.local)

    def snapshot(self):
        sid = self.bridge.snapshot('teacher',self.class_id)
        return self.bridge.read('teacher',sid)

    def test_read_only_snapshot_and_ownership(self):
        before = hashlib.sha256(Path(self.local.path).read_bytes()).hexdigest()
        folder,state = self.snapshot()
        self.assertEqual(before,hashlib.sha256(Path(self.local.path).read_bytes()).hexdigest())
        categories = {i['category'] for i in state['items']}
        self.assertTrue({'answers','answer_versions','grading_results','grading_scores','feedback','files','answer_version_media'} <= categories)
        self.assertNotIn('credentials',categories)
        self.assertFalse(any('token' in i for i in state))
        with self.assertRaises(Exception):self.bridge.snapshot('other',self.class_id)
        reopened = LocalMigrationBridge(self.local)
        self.assertEqual(state['fingerprint'], reopened.read('teacher',folder.name)[1]['fingerprint'])
        self.assertFalse(reopened.credentials)

    def test_explicit_local_cleanup_preserves_source(self):
        folder,state=self.snapshot()
        result=self.bridge.dispatch('teacher','cleanup-local',{'snapshot_id':folder.name,'confirmed':True})
        self.assertEqual(result['status'],'deleted')
        self.assertFalse(folder.exists())
        self.assertTrue(Path(self.local.path).exists())


@unittest.skipUnless(DEMO,'requires isolated demo Auth/Firestore/Storage emulators')
class DirectMigrationEmulatorTests(LocalSnapshotTests):
    def setUp(self):
        super().setUp()
        self.settings = Settings.load()
        self.assertEqual(self.settings.mode,'emulator')
        self.identity = IdentityService(self.settings)
        email = 'migration-'+secrets.token_hex(8)+'@example.invalid'
        password = 'Synthetic-Password-12345!'
        registered = self.identity.register_teacher({'login':email,'password':password,'name':'합성 이관 교사'})
        self.actor = {'id':registered['id'],'role':'teacher'}
        _,self.cookie=self.identity.login({'login':email,'password':password})
        self.classroom = ClassroomDataService(self.identity)
        self.assessment = AssessmentDataService(self.identity)
        self.materials = EvaluationMaterialsService(self.identity,self.assessment)
        self.service = DirectMigrationService(self.identity,self.classroom,self.assessment,self.materials)
        self.folder,self.state = self.snapshot()

    def connect(self,resume=None):
        verifier=secrets.token_urlsafe(48)
        pair=self.service.pair_start({'challenge':hashlib.sha256(verifier.encode()).hexdigest(),
            'source_key':self.state['source_key'],'fingerprint':self.state['fingerprint'],'resume_job':resume},secrets.token_hex(8))
        self.assertEqual(self.service.exchange({'pair_id':pair['pair_id'],'verifier':verifier})['status'],'pending')
        self.service.approve(self.actor,{'pair_id':pair['pair_id'],'confirmed':True})
        result=self.service.exchange({'pair_id':pair['pair_id'],'verifier':verifier})
        with self.assertRaises(IdentityError):self.service.exchange({'pair_id':pair['pair_id'],'verifier':verifier})
        return result

    def upload(self,job_id):
        for item in self.state['items']:
            self.service.upload(self.actor,{'job_id':job_id,'items':[item]})
        for item in self.state['items']:
            if item['category']=='files':
                content=(self.folder/(digest(item['source_id'])+'.bin')).read_bytes()
                self.service.file_chunk(self.actor,job_id,item['source_id'],0,content)

    def test_restore_resume_review_and_regular_readers(self):
        connection=self.connect();job_id=connection['job_id']
        self.upload(job_id)
        preview=self.service.preview(self.actor,{'job_id':job_id,'target':{'name':'합成 새 학급'},
            'student_map':{self.sid:None},'mapping_confirmed':True})
        self.service.confirm(self.actor,{'job_id':job_id,'preview_hash':preview['preview_hash'],'confirmed':True})
        self.service.data=MagicMock(side_effect=AssertionError('Worker must use bounded point reads'))
        self.service.step(self.actor,{'job_id':job_id})
        self.connect(resume=job_id)
        for _ in range(80):
            status=self.service.step(self.actor,{'job_id':job_id})
            if status['status']=='review':break
        self.assertEqual(status['status'],'review',status)
        aid=status['assignments'][0]['id'];sid=status['student_map'][self.sid]
        teacher_result=self.assessment.submissions(self.actor,aid)
        self.assertEqual(teacher_result['students'][0]['version']['body'],'합성 답안')
        self.assertEqual(teacher_result['students'][0]['grade']['total_score'],4)
        self.assertEqual(len(self.assessment.history(self.actor,aid,sid)),1)
        student={'id':sid,'role':'student'}
        with self.assertRaises(IdentityError):self.assessment.get_assignment_detail(student,aid)
        self.assertEqual(self.materials.generate_growth_portfolio(student,status['target_class_id'],sid)['version_trajectories'],[])
        from cloud.class_showcase import ClassShowcaseService
        from cloud.growth_timeline import GrowthTimelineService
        showcase=ClassShowcaseService(self.identity)
        with self.assertRaises(IdentityError):showcase.preview_portfolio_work(self.actor,status['target_class_id'],sid,teacher_result['students'][0]['version']['id'])
        self.identity.db.collection('assignments').document(aid).update({'status':'published'})
        timeline=GrowthTimelineService(self.identity,self.assessment,self.classroom)
        self.assertEqual(timeline.get_growth_timeline(student,status['target_class_id'])['items'],[])
        self.identity.db.collection('assignments').document(aid).update({'status':'draft'})
        from cloud.guardian_portal import GuardianPortalService
        portal=GuardianPortalService(self.identity,self.materials)
        guardian_uid='synthetic-guardian-'+secrets.token_hex(12)
        self.identity.auth.create_user(uid=guardian_uid,email=guardian_uid+'@example.invalid',email_verified=True,app=self.identity.app)
        self.identity.db.collection('uidMappings').document(guardian_uid).create({'role':'guardian','active':True,'app_user_id':guardian_uid})
        guardian=portal._guardian_profile(guardian_uid)
        link_id=secrets.token_hex(16)
        self.identity.db.collection('guardianLinks').document(link_id).create({'id':link_id,'guardian_uid':guardian_uid,
            'class_id':status['target_class_id'],'student_id':sid,'teacher_id':self.actor['id'],
            'status':'active','link_revision':'synthetic-approved'})
        share={'class_id':status['target_class_id'],'student_id':sid,'guardian_link_id':link_id,
            'week_start':'2026-10-19','week_end':'2026-10-25','summary':'합성 주간 공유',
            'record_ids':['work:'+teacher_result['students'][0]['version']['id']],'confirmed':True}
        with self.assertRaises(IdentityError):portal.publish_report(self.actor,share)
        self.service.review(self.actor,{'job_id':job_id,'assignment_ids':[aid],'confirmed':True})
        self.assertEqual(showcase.preview_portfolio_work(self.actor,status['target_class_id'],sid,teacher_result['students'][0]['version']['id'])['content_text'],'합성 답안')
        self.assertEqual(portal.home(guardian)['links'][0]['reports'],[])
        portal.publish_report(self.actor,share)
        self.assertEqual(portal.home(guardian)['links'][0]['reports'][0]['records'][0]['content'],'합성 답안')
        result=self.assessment.get_assignment_detail(student,aid)
        self.assertEqual(result['version']['body'],'합성 답안')
        self.assertIsNone(result['result'])
        with self.assertRaises(IdentityError):self.assessment.save_answer(student,{'assignment_id':aid,'body':'changed','expected_version':1})
        att=result['problem']['attachments'][0]
        self.assertEqual(self.materials.attachment(student,att['id'],aid)['content'],b'synthetic attachment')
        with self.assertRaises(IdentityError):self.materials.attachment({'id':'other','role':'student'},att['id'],aid)
        version_id=teacher_result['students'][0]['version']['id']
        links=list(self.identity.db.collection('answerVersionMedia').where('version_id','==',version_id).stream())
        self.assertEqual(len(links),1)
        media_id=links[0].to_dict()['media_id']
        self.assertEqual(len(self.materials.get_answer_media(student,media_id,aid)['content']),44)
        grade_id=teacher_result['students'][0]['grade']['id']
        self.assessment.publish(self.actor,{'grading_id':grade_id})
        self.assertEqual(self.assessment.get_assignment_detail(student,aid)['result']['total_score'],4)
        while self.service.cleanup(self.actor,{'job_id':job_id,'confirmed':True})['remaining']:pass
        self.assertEqual(self.service.status(self.actor,job_id)['assignments'][0]['id'],aid)
        self.assertTrue(list(self.service.ref('migrationV3Jobs',job_id).collection('mappings').stream()))
        self.assertEqual(self.materials.attachment(student,att['id'],aid)['content'],b'synthetic attachment')

    def test_missing_changed_items_and_expired_token(self):
        connection=self.connect();job_id=connection['job_id']
        item=self.state['items'][0]
        self.service.upload(self.actor,{'job_id':job_id,'items':[item]})
        self.service.upload(self.actor,{'job_id':job_id,'items':[item]})
        with self.assertRaises(IdentityError):self.service.upload(self.actor,{'job_id':job_id,'items':[{**item,'data':{'name':'changed'}}]})
        with self.assertRaises(IdentityError):self.service.preview(self.actor,{'job_id':job_id,'target':{'name':'new'},'student_map':{self.sid:None},'mapping_confirmed':True})
        self.service.token_actor('Bearer '+connection['access_token'],job_id)
        self.identity.db.collection('migrationV3Tokens').document(hashlib.sha256(connection['access_token'].encode()).hexdigest()).update({'expires_at':now()-timedelta(seconds=1)})
        with self.assertRaises(IdentityError):self.service.token_actor('Bearer '+connection['access_token'],job_id)

    def test_missing_or_corrupt_attachment_blocks_preview(self):
        job_id=self.connect()['job_id']
        for item in self.state['items']:self.service.upload(self.actor,{'job_id':job_id,'items':[item]})
        with self.assertRaises(IdentityError):self.service.preview(self.actor,{'job_id':job_id,'target':{'name':'new'},'student_map':{self.sid:None},'mapping_confirmed':True})
        meta=next(item for item in self.state['items'] if item['category']=='files')
        with self.assertRaises(IdentityError):self.service.file_chunk(self.actor,job_id,meta['source_id'],0,b'x'*meta['data']['byte_size'])
        with self.assertRaises(IdentityError):self.service.file_bytes(job_id,meta['source_id'],meta['data'])

    def test_wrong_owner_duplicate_mapping_and_cancel(self):
        job_id=self.connect()['job_id'];self.upload(job_id)
        with self.assertRaises(IdentityError):self.service.status({'id':'wrong','role':'teacher'},job_id)
        with self.assertRaises(IdentityError):self.service.preview(self.actor,{'job_id':job_id,'target':{'name':'new'},'student_map':{self.sid:'wrong-student'},'mapping_confirmed':True})
        self.service.cancel(self.actor,{'job_id':job_id})
        with self.assertRaises(IdentityError):self.service.step(self.actor,{'job_id':job_id})

    def test_existing_student_mapping_and_preview_changed(self):
        room=self.classroom.create_class(self.actor,{'name':'합성 기존 학급'})
        student=self.classroom.save_student(self.actor,{'class_id':room['id'],'name':'합성 기존 학생'})
        job_id=self.connect()['job_id'];self.upload(job_id)
        payload={'job_id':job_id,'target':{'id':room['id']},'student_map':{self.sid:student['id']},'mapping_confirmed':True}
        first=self.service.preview(self.actor,payload)
        self.service.preview(self.actor,{**payload,'student_map':{self.sid:None}})
        with self.assertRaises(IdentityError):self.service.confirm(self.actor,{'job_id':job_id,'preview_hash':first['preview_hash'],'confirmed':True})

    def test_chunk_resume_and_short_chunk_rejected(self):
        content=b'a'*(1024*1024)+b'z'
        item=next(item for item in self.state['items'] if item['category']=='files' and item['data']['kind']=='attachment')
        item['data']['byte_size']=len(content);item['data']['sha256']=hashlib.sha256(content).hexdigest()
        self.state['fingerprint']=digest(sorted(digest(value) for value in self.state['items']))
        job_id=self.connect()['job_id']
        for value in self.state['items']:self.service.upload(self.actor,{'job_id':job_id,'items':[value]})
        with self.assertRaises(IdentityError):self.service.file_chunk(self.actor,job_id,item['source_id'],0,b'a')
        self.service.file_chunk(self.actor,job_id,item['source_id'],0,content[:1024*1024])
        with self.assertRaises(IdentityError):self.service.file_bytes(job_id,item['source_id'],item['data'])
        self.service.file_chunk(self.actor,job_id,item['source_id'],1024*1024,content[1024*1024:])
        self.assertEqual(self.service.file_bytes(job_id,item['source_id'],item['data']),content)

    def test_direct_http_bridge_and_csrf(self):
        from cloud.api_server import handler_for,ThreadingHTTPServer
        server=ThreadingHTTPServer(('127.0.0.1',0),handler_for(self.settings))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(lambda:(server.shutdown(),server.server_close(),thread.join(timeout=5)))
        # Test-only isolated loopback transport; production bridge pins the origin.
        self.bridge.origin='http://127.0.0.1:'+str(server.server_port)
        result=self.bridge.dispatch('teacher','start',{'class_id':self.class_id,'confirmed':True})
        snapshot_id=result['snapshot_id'];pair_id=parse_qs(urlsplit(result['approval_url']).query)['pair_id'][0]
        payload={'pair_id':pair_id,'confirmed':True,'verification_code':result['verification_code']}
        def approve(origin):
            request=urllib.request.Request(self.bridge.origin+'/api/migration/v3/approve',
                data=json.dumps(payload).encode(),headers={'Content-Type':'application/json','Cookie':'__session='+self.cookie,'Origin':origin})
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request,timeout=30) as response:
                return json.loads(response.read())
        with self.assertRaises(urllib.error.HTTPError):approve('https://example.invalid')
        self.assertEqual(approve(self.settings.public_origin)['status'],'approved')
        self.assertEqual(self.bridge.dispatch('teacher','poll',{'snapshot_id':snapshot_id})['status'],'connected')
        token=self.bridge.credentials[('teacher',snapshot_id)]['token']
        normal=urllib.request.Request(self.bridge.origin+'/api/essay/classes',headers={'Authorization':'Bearer '+token})
        with self.assertRaises(urllib.error.HTTPError) as denied:
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(normal,timeout=30)
        self.assertEqual(denied.exception.code,401)
        args={'snapshot_id':snapshot_id}
        for _ in range(100):
            if self.bridge.dispatch('teacher','upload-next',args)['status']=='uploaded':break
        choices=self.bridge.dispatch('teacher','choices',args)
        self.assertEqual(choices['source_students'][0]['source_id'],self.sid)
        preview=self.bridge.dispatch('teacher','preview',{**args,'target':{'name':'합성 HTTP 학급'},
            'student_map':{self.sid:None},'mapping_confirmed':True})
        # Changed source is rejected by the local bridge before final confirmation.
        with self.local.connection() as db:
            db.execute('UPDATE problems SET title=? WHERE id=?',('변경된 합성 제목',self.problem['id']))
        with self.assertRaises(Exception):self.bridge.dispatch('teacher','confirm',{**args,'preview_hash':preview['preview_hash'],'confirmed':True})
        with self.local.connection() as db:
            db.execute('UPDATE problems SET title=? WHERE id=?',('합성 문항',self.problem['id']))
        self.bridge.dispatch('teacher','confirm',{**args,'preview_hash':preview['preview_hash'],'confirmed':True})
        for _ in range(100):
            status=self.bridge.dispatch('teacher','step',args)
            if status['status']=='review':break
        self.assertEqual(status['status'],'review')
        aid=status['assignments'][0]['id']
        self.assertEqual(self.assessment.submissions(self.actor,aid)['students'][0]['version']['body'],'합성 답안')

    def test_worker_lease_and_repeated_confirmation_are_safe(self):
        job_id=self.connect()['job_id'];self.upload(job_id)
        preview=self.service.preview(self.actor,{'job_id':job_id,'target':{'name':'합성 반복 이관'},
            'student_map':{self.sid:None},'mapping_confirmed':True})
        payload={'job_id':job_id,'preview_hash':preview['preview_hash'],'confirmed':True}
        self.service.confirm(self.actor,payload);self.service.confirm(self.actor,payload)
        ref=self.service.ref('migrationV3Jobs',job_id)
        ref.update({'lease_until':now()+timedelta(seconds=60)})
        with self.assertRaises(IdentityError):self.service.step(self.actor,{'job_id':job_id})
        ref.update({'lease_until':now()-timedelta(seconds=1)})
        status=self.service.step(self.actor,{'job_id':job_id})
        self.assertEqual(status['cursor'],1)

    def test_assignment_snapshot_and_equal_time_grading_order(self):
        version=self.local.detail(self.sid,self.assignment)['version']['id']
        self.local.grade('teacher',{'answer_version_id':version,'scores':{r['id']:1 for r in self.problem['rubrics']},
                                   'feedback':'두 번째 합성 피드백','confirm':True})
        with self.local.connection() as db:
            db.execute("UPDATE grading_results SET created_at='2026-10-20T00:00:00+00:00'")
            db.execute('UPDATE problems SET body=? WHERE id=?',('문제은행의 수정된 질문',self.problem['id']))
        self.folder,self.state=self.snapshot()
        job_id=self.connect()['job_id'];self.upload(job_id)
        preview=self.service.preview(self.actor,{'job_id':job_id,'target':{'name':'합성 과거 판본'},
            'student_map':{self.sid:None},'mapping_confirmed':True})
        self.service.confirm(self.actor,{'job_id':job_id,'preview_hash':preview['preview_hash'],'confirmed':True})
        for _ in range(100):
            status=self.service.step(self.actor,{'job_id':job_id})
            if status['status']=='review':break
        result=self.assessment.submissions(self.actor,status['assignments'][0]['id'])
        self.assertEqual(result['problem']['body'],'합성 질문')
        self.assertEqual(result['students'][0]['grade']['total_score'],1)
        self.assertEqual(result['students'][0]['grade']['feedback'],'두 번째 합성 피드백')


class LocalAdapterTests(unittest.TestCase):
    setUp=LocalSnapshotTests.setUp

    def test_local_http_adapter_requires_real_teacher_cookie_loopback_and_origin(self):
        from test_classroom_server import Handler,server
        with self.local.connection() as db:
            self.local.credential(db,'teacher','synthetic-teacher','Synthetic-Secret-12345!')
        token,_=self.local.login({'login':'synthetic-teacher','password':'Synthetic-Secret-12345!'})
        student_token,_=self.local.login({'login':self.student_credentials['login'],'password':self.student_credentials['code']})
        def request(cookie,peer='127.0.0.1',origin=None):
            handler=Handler('/api/essay/direct-migration-list',{'role':'teacher'},None,'POST',peer,origin,None)
            handler.headers['Cookie']='essay_session='+cookie
            with patch.object(server.essay_api,'_store',self.local):handler.do_POST()
            return handler
        self.assertEqual(request(token).status,200)
        self.assertEqual(request(student_token).status,403)
        self.assertEqual(request(token,peer='192.0.2.10').status,403)
        self.assertEqual(request(token,origin='https://example.invalid').status,403)


if __name__=='__main__':unittest.main()
