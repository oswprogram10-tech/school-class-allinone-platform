import base64
import concurrent.futures
import copy
import hashlib
import io
import json
import os
import unittest
from unittest.mock import patch
import test_essay_workflow as fixture
from 서버 import essay_ai
from 서버.essay_service import EssayError, EssayService


class EssayExtensionTests(unittest.TestCase):
    setUp=fixture.EssayWorkflowTests.setUp
    tearDown=fixture.EssayWorkflowTests.tearDown
    answer=fixture.EssayWorkflowTests.answer
    grade=fixture.EssayWorkflowTests.grade

    def policy(self, approved=True, external=False):
        if external and not self.store.ai_settings('t')['configured']:self.store.ai_account_save('t',{'revision':0,'api_key':'sk-synthetic-key-for-tests-only','model':'synthetic-model','enabled':True})
        result=self.store.policy_save('t',{'document':{**{k:'가상 학교 정책 시험' for k in ['purpose','items','retention','contact','deletion_procedure','backup_retention','consent_procedure','ai_review']},'approved':approved,'external_ai_approved':external}})
        if external:
            for room in self.store.classes('t'):
                if not room['owner']:continue
                existing=self.store.processing_permissions('t',room['id'])
                for s in self.store.students('t',room['id']):
                    old=next((r for r in existing['records'] if r['student_id']==s['id'] and r['purpose']=='external_ai'),None)
                    self.store.processing_save('t',{'class_id':room['id'],'student_id':s['id'],'purpose':'external_ai','state':'allowed',
                        'evidence':'합성 시험에서 명시적으로 허용한 학생','policy_hash':existing['policy_hash'],'revision':old['revision'] if old else 0})
        return result

    def result(self):
        return {'feedback':'제안 초안','level':None,'scores':[{'criterion':f'r{i+1}','score':r['max_score'],'evidence':'답안에 증발을 설명함'} for i,r in enumerate(self.problem['rubrics'])],'issues':[],'recommendations':[]}

    def test_templates_phrases_and_archive_scope(self):
        phrase=self.store.library_save('t',{'kind':'phrase','title':'칭찬','document':{'body':'근거를 잘 설명했어요.'}})
        template=self.store.library_save('t',{'kind':'rubric','title':'과학 기준','document':{'rubrics':copy.deepcopy(self.problem['rubrics'])}})
        self.assertEqual(len(self.store.library('t','rubric')),1)
        self.assertEqual(self.store.library('other','phrase'),[])
        with self.assertRaises(EssayError):self.store.library(self.sid,'phrase')
        with self.assertRaises(EssayError):self.store.library_archive('other',{'id':phrase['id']})
        self.store.library_archive('t',{'id':template['id']});self.assertEqual(self.store.library('t','rubric'),[])
        self.answer(True);self.store.archive_problem('t',{'problem_id':self.problem['id']})
        self.assertEqual(self.store.detail(self.sid,self.assignment)['version']['body'],'학생 답안')
        with self.assertRaises(EssayError):self.store.assignment('t',{'class_id':self.class_id,'problem_id':self.problem['id']})
        self.store.archive_problem('t',{'problem_id':self.problem['id'],'restore':True})
        self.assertTrue(self.store.problems('t'))

    def test_attachment_bytes_signature_permissions_and_snapshot(self):
        data={'problem_id':self.problem['id'],'name':'참고.txt','mime':'text/plain','base64':base64.b64encode('안전한 참고 자료'.encode()).decode()}
        a=self.store.attachment_add('t',data)
        with self.assertRaises(EssayError):self.store.attachment(self.sid,a['id'],self.assignment)
        assignment=self.store.assignment('t',{'class_id':self.class_id,'problem_id':self.problem['id']})['id']
        self.assertEqual(self.store.attachment(self.sid,a['id'],assignment)['content'],'안전한 참고 자료'.encode())
        with self.assertRaises(EssayError):self.store.attachment('other',a['id'])
        with self.assertRaises(EssayError):self.store.attachment_add('t',{**data,'name':'../참고.txt'})
        with self.assertRaises(EssayError):self.store.attachment_add('t',{**data,'name':'이미지.png','mime':'image/png'})
        with self.assertRaises(EssayError):self.store.attachment_add('t',{**data,'base64':base64.b64encode(b'x'*(2*1024*1024+1)).decode()})
        p=self.store.problem('t',{'problem':{**self.problem,'id':self.problem['id'],'title':'수정'},'rubrics':[{'label':'개념','max_score':4}]})
        self.assertEqual(len(p['attachments']),1)
        self.assertNotEqual(p['attachments'][0]['id'],a['id'])
        self.assertEqual(self.store.attachment(self.sid,a['id'],assignment)['content'],'안전한 참고 자료'.encode())

    def test_retake_whole_assignment_no_regrade_is_not_auto_public(self):
        self.answer(True);g=self.grade();self.store.publish('t',{'grading_id':g['id']})
        self.store.retake('t',{'assignment_id':self.assignment,'allowed':True,'regrade':False})
        self.answer(True,'수정 원문',1)
        d=self.store.detail(self.sid,self.assignment)
        self.assertEqual(len(d['history']),2);self.assertEqual(d['history'][0]['body'],'학생 답안')
        self.assertIsNone(d['result'])
        report=self.store.submissions('t',self.assignment);self.assertEqual(report['students'][0]['grade']['total_score'],10)
        self.assertEqual(report['students'][0]['grade']['feedback'],'성장했어요')
        self.store.retake('t',{'assignment_id':self.assignment,'allowed':False})
        with self.assertRaises(EssayError):self.answer(False,'변경',2)

    def test_retake_revocation_keeps_unsubmitted_revision_without_permitting_write(self):
        self.answer(True);self.store.retake('t',{'assignment_id':self.assignment,'allowed':True})
        self.answer(False,'작성 중 수정본',1);self.store.retake('t',{'assignment_id':self.assignment,'allowed':False})
        d=self.store.detail(self.sid,self.assignment);self.assertEqual(d['version']['body'],'작성 중 수정본')
        self.assertFalse(d['assignment']['allow_resubmission'])
        with self.assertRaises(EssayError):self.answer(False,'금지 변경',2)
        self.store.retake('t',{'assignment_id':self.assignment,'allowed':True});self.answer(True,'허용 뒤 최종본',2)
        self.assertEqual(self.store.detail(self.sid,self.assignment)['history'][0]['body'],'학생 답안')

    def test_compare_is_scoped_and_preserves_version_feedback(self):
        self.answer(True);g=self.grade();self.store.publish('t',{'grading_id':g['id']})
        self.store.retake('t',{'assignment_id':self.assignment,'allowed':True});self.answer(True,'학생 수정 답안',1)
        comparison=self.store.compare(self.sid,self.assignment,'other')
        self.assertEqual(len(comparison['versions']),2)
        self.assertEqual(comparison['versions'][0]['result']['feedback'],'성장했어요')
        self.assertTrue(any(c['kind']!='equal' for c in comparison['diff']))
        with self.assertRaises(EssayError):self.store.compare('other',self.assignment,self.sid)

    def test_a10_redacts_terms_and_rate_limits_persist_across_restart(self):
        second=self.store.student('t',{'class_id':self.class_id,'name':'둘째','number':'2'})['id']
        self.answer(True,'김학생은 ○○초등학교에서 증발을 관찰했습니다.')
        self.store.save(second,{'assignment_id':self.assignment,
            'body':'이름: 김학생 / 학교: ○○초등학교 / 증발 관찰','expected_version':0,'submit':True})

        comparison=self.store.anonymous_compare('t',self.assignment)
        self.assertIn('만료는 삭제가 아닙니다',comparison['expiry_notice'])
        self.assertTrue(comparison['warnings'])
        self.assertTrue(comparison['redaction_note'])

        created=self.store.create_anonymous_display('t',{'assignment_id':self.assignment,
            'student_ids':[self.sid,second],'expires_minutes':30,
            'redact_terms':['  김학생 ','○○초등학교','김학생']})
        self.assertTrue(created['redaction_applied'])
        self.assertGreaterEqual(created['redacted_count'],3)
        self.assertIn('만료',created['expiry_notice'])
        self.assertNotIn('김학생',json.dumps(created['cards'],ensure_ascii=False))
        self.assertNotIn('○○초등학교',json.dumps(created['cards'],ensure_ascii=False))
        self.assertIn('○○',json.dumps(created['cards'],ensure_ascii=False))

        public=self.store.public_anonymous_compare(created['token'],'203.0.113.10')
        self.assertNotIn('김학생',json.dumps(public,ensure_ascii=False))
        self.assertNotIn('○○초등학교',json.dumps(public,ensure_ascii=False))
        stored=self.store.detail(self.sid,self.assignment)['version']['body']
        self.assertIn('김학생',stored)
        with self.store.connection() as db:
            row=db.execute('SELECT cards FROM essay_anonymous_displays WHERE id=?',(created['id'],)).fetchone()
            self.assertNotIn('김학생',row['cards'])
            self.assertNotIn('○○초등학교',row['cards'])

        listed=self.store.list_anonymous_displays('t',self.assignment)
        self.assertIn('만료',listed['expiry_notice'])
        self.assertNotIn(created['token'],json.dumps(listed,ensure_ascii=False))

        from 서버 import essay_features
        with patch.object(essay_features,'ANONYMOUS_RATE_MAX_FAILURES',2):
            for _ in range(2):
                with self.assertRaises(EssayError):
                    self.store.public_anonymous_compare('x'*40,'198.51.100.7')
            with self.assertRaises(EssayError) as limited:
                self.store.public_anonymous_compare('x'*40,'198.51.100.7')
            self.assertEqual(limited.exception.status,429)
            # A new service instance over the same database file is still limited:
            # the counter is in SQLite, not process memory.
            restarted=EssayService(self.path)
            with self.assertRaises(EssayError) as persisted:
                restarted.public_anonymous_compare('x'*40,'198.51.100.7')
            self.assertEqual(persisted.exception.status,429)
            with self.store.connection() as db:
                count=db.execute('SELECT COUNT(*) AS n FROM essay_anonymous_rate_limits').fetchone()['n']
                self.assertGreaterEqual(count,1)

        with patch.object(essay_features,'ANONYMOUS_RATE_MAX_REQUESTS',2):
            for _ in range(2):
                self.store.public_anonymous_compare(created['token'],'203.0.113.20')
            with self.assertRaises(EssayError) as limited:
                self.store.public_anonymous_compare(created['token'],'203.0.113.20')
            self.assertEqual(limited.exception.status,429)

        with self.assertRaises(EssayError):
            self.store.create_anonymous_display('t',{'assignment_id':self.assignment,
                'student_ids':[self.sid],'expires_minutes':30,
                'redact_terms':['가'*51]})
        with self.assertRaises(EssayError):
            self.store.create_anonymous_display('t',{'assignment_id':self.assignment,
                'student_ids':[self.sid],'expires_minutes':30,
                'redact_terms':['가']*21})

    def test_anonymous_comparison_separates_teacher_candidates_from_public_cards(self):
        second=self.store.student('t',{'class_id':self.class_id,'name':'둘째','number':'2'})['id']
        third=self.store.student('t',{'class_id':self.class_id,'name':'셋째','number':'3'})['id']
        nonsubmitter=self.store.student('t',{'class_id':self.class_id,'name':'미제출','number':'4'})['id']
        self.answer(True,'물이 수증기로 변해 공기 중으로 이동했습니다.')
        self.store.save(second,{'assignment_id':self.assignment,'body':'열을 받아 입자가 빠르게 움직였습니다.','expected_version':0,'submit':True})
        self.store.save(third,{'assignment_id':self.assignment,'body':'=HYPERLINK("bad") 이름: 김학생','expected_version':0,'submit':True})

        comparison=self.store.anonymous_compare('t',self.assignment)
        self.assertEqual([c['student_id'] for c in comparison['candidates']],[self.sid,second,third])
        self.assertTrue(all(c['name'] for c in comparison['candidates']))
        self.assertEqual(comparison['limits']['max_cards'],40)
        with self.assertRaises(EssayError):self.store.anonymous_compare('other',self.assignment)
        with self.assertRaises(EssayError):self.store.anonymous_compare(self.sid,self.assignment)

        for payload in ({'assignment_id':self.assignment,'student_ids':[nonsubmitter],'expires_minutes':30},
                        {'assignment_id':self.assignment,'student_ids':[],'expires_minutes':30},
                        {'assignment_id':self.assignment,'student_ids':[self.sid],'expires_minutes':4},
                        {'assignment_id':self.assignment,'student_ids':[self.sid],'expires_minutes':121},
                        {'assignment_id':self.assignment,'student_ids':[self.sid,self.sid],'expires_minutes':30},
                        {'assignment_id':self.assignment,'student_ids':[self.sid],'expires_minutes':30,'title':'가'*121}):
            with self.assertRaises(EssayError):self.store.create_anonymous_display('t',payload)
        with self.assertRaises(EssayError):self.store.create_anonymous_display(self.sid,{'assignment_id':self.assignment,'student_ids':[self.sid],'expires_minutes':30})

        created=self.store.create_anonymous_display('t',{'assignment_id':self.assignment,
            'student_ids':[self.sid,second,third],'title':'증발 비교','expires_minutes':30})
        self.assertEqual(created['card_count'],3)
        self.assertGreaterEqual(len(created['token']),40)
        public=self.store.public_anonymous_compare(created['token'])
        self.assertEqual(public['title'],'증발 비교')
        self.assertEqual(set(public),{'title','created_at','expires_at','cards','notice'})
        self.assertEqual([c['label'] for c in public['cards']],['답안 1','답안 2','답안 3'])
        self.assertEqual({c['body'] for c in public['cards']},
                         {'물이 수증기로 변해 공기 중으로 이동했습니다.','열을 받아 입자가 빠르게 움직였습니다.','=HYPERLINK("bad") 이름: 김학생'})
        for card in public['cards']:
            self.assertEqual(set(card),{'label','body','word_count','truncated'})
        leaked=json.dumps(public,ensure_ascii=False)
        for forbidden in (self.sid,second,third,nonsubmitter,self.class_id,self.assignment):
            self.assertNotIn(forbidden,leaked)
        for forbidden in ('student_id','name','score','level','feedback','class_id','assignment_id','owner_id'):
            self.assertNotIn(forbidden,leaked)

        with self.store.connection() as db:
            row=db.execute('SELECT * FROM essay_anonymous_displays WHERE id=?',(created['id'],)).fetchone()
            self.assertEqual(row['token_hash'],hashlib.sha256(created['token'].encode('utf-8')).hexdigest())
            self.assertNotIn(created['token'],row['cards'])

        listed=self.store.list_anonymous_displays('t',self.assignment)
        self.assertEqual(len(listed['items']),1)
        self.assertEqual(listed['items'][0]['status'],'active')
        self.assertEqual(listed['items'][0]['card_count'],3)
        self.assertNotIn('token',listed['items'][0])
        self.assertEqual(self.store.list_anonymous_displays('other')['items'],[])
        with self.assertRaises(EssayError):self.store.list_anonymous_displays('other',self.assignment)
        with self.assertRaises(EssayError):self.store.revoke_anonymous_display('other',{'id':created['id']})

        revoked=self.store.revoke_anonymous_display('t',{'id':created['id']})
        self.assertEqual(revoked['status'],'revoked')
        with self.assertRaises(EssayError):self.store.public_anonymous_compare(created['token'])
        with self.assertRaises(EssayError):self.store.public_anonymous_compare('x'*40)

        expired=self.store.create_anonymous_display('t',{'assignment_id':self.assignment,
            'student_ids':[self.sid],'expires_minutes':5})
        with self.store.connection() as db:
            db.execute("UPDATE essay_anonymous_displays SET expires_at='2000-01-01T00:00:00+00:00' WHERE id=?",(expired['id'],))
        with self.assertRaises(EssayError):self.store.public_anonymous_compare(expired['token'])
        self.assertEqual(self.store.list_anonymous_displays('t',self.assignment)['items'][0]['status'],'expired')

        from 서버 import essay_api
        class Handler:
            command='GET'
            headers={}
            def __init__(self,path):self.path=path
            def json_response(self,status,data,headers=()):
                self.status=status;self.data=data;self.response_headers=dict(headers)
        fresh=self.store.create_anonymous_display('t',{'assignment_id':self.assignment,
            'student_ids':[self.sid],'expires_minutes':15})
        essay_api._store=self.store
        try:
            handler=Handler('/api/essay/public-anonymous-compare?token='+fresh['token'])
            self.assertTrue(essay_api.dispatch(handler))
            self.assertEqual(handler.status,200)
            self.assertEqual(handler.data['title'],fresh['title'])
            self.assertEqual(handler.response_headers['Cache-Control'],'no-store')
            self.assertEqual(handler.response_headers['Referrer-Policy'],'no-referrer')
            self.assertEqual(handler.response_headers['X-Content-Type-Options'],'nosniff')
        finally:
            essay_api._store=None

    def test_video_timestamp_activity_tracks_prompt_version_without_watch_inference(self):
        with self.assertRaises(EssayError):
            self.store.video_activity_save('t',{'class_id':self.class_id,'title':'증발 영상',
                'video_url':'https://school.example/video.mp4','rights_confirmed':False,
                'prompts':[{'position_seconds':30,'prompt':'무엇이 보이나요?'}]})
        for url in ('http://school.example/video.mp4','javascript:alert(1)','https://user:pass@school.example/v.mp4',
                    'https://school.example/video.mp4 extra'):
            with self.subTest(url=url), self.assertRaises(EssayError):
                self.store.video_activity_save('t',{'class_id':self.class_id,'title':'증발 영상',
                    'video_url':url,'rights_confirmed':True,
                    'prompts':[{'position_seconds':30,'prompt':'무엇이 보이나요?'}]})
        with self.assertRaises(EssayError):
            self.store.video_activity_save('other',{'class_id':self.class_id,'title':'증발 영상',
                'video_url':'https://school.example/video.mp4','rights_confirmed':True,
                'prompts':[{'position_seconds':30,'prompt':'무엇이 보이나요?'}]})
        with self.assertRaises(EssayError):
            self.store.video_activity_save('t',{'class_id':self.class_id,'title':'증발 영상',
                'video_url':'https://school.example/video.mp4','rights_confirmed':True,'prompts':[]})
        with self.assertRaises(EssayError):
            self.store.video_activity_save('t',{'class_id':self.class_id,'title':'증발 영상',
                'video_url':'https://school.example/video.mp4','rights_confirmed':True,
                'prompts':[{'position_seconds':30,'prompt':'가'*501}]})

        created=self.store.video_activity_save('t',{
            'class_id':self.class_id,'title':'증발 영상 관찰','video_url':'https://school.example/video.mp4#t=0',
            'rights_confirmed':True,'prompts':[
                {'position_seconds':75,'prompt':'75초 장면에서 무엇이 보이나요?'},
                {'position_seconds':15,'prompt':'처음 장면의 변화를 쓰세요.'}]})
        activity=created['activity']
        self.assertEqual(activity['prompt_version'],1)
        self.assertEqual([p['position_seconds'] for p in created['prompts']],[15,75])
        self.assertTrue(all(p['id'].startswith('vp_') for p in created['prompts']))

        student_list=self.store.list_video_activities(self.sid)
        self.assertEqual(student_list['role'],'student')
        self.assertEqual([a['id'] for a in student_list['activities']],[activity['id']])
        self.assertNotIn('video_url',student_list['activities'][0])
        self.assertEqual(student_list['activities'][0]['answered_prompts'],0)
        teacher_list=self.store.list_video_activities('t')
        self.assertEqual(teacher_list['activities'][0]['video_url'],'https://school.example/video.mp4#t=0')

        detail=self.store.video_activity_detail(self.sid,activity['id'])
        self.assertEqual(detail['role'],'student')
        self.assertEqual(detail['activity']['video_url'],'https://school.example/video.mp4#t=0')
        self.assertEqual(len(detail['responses']),0)
        self.assertNotIn('responses_by_student',detail)
        prompt=detail['prompts'][0]
        saved=self.store.video_response_save(self.sid,{
            'activity_id':activity['id'],'prompt_id':prompt['id'],'prompt_version':1,
            'response':'물이 사라지고 수증기가 보입니다.','video_position_seconds':16})
        self.assertEqual(saved['response']['prompt_version'],1)
        self.assertEqual(saved['response']['video_position_seconds'],16)
        with self.assertRaises(EssayError):
            self.store.video_response_save(self.sid,{
                'activity_id':activity['id'],'prompt_id':prompt['id'],'prompt_version':0,
                'response':'이전 버전 질문에 답합니다.','video_position_seconds':10})
        second_student=self.store.student('t',{'class_id':self.class_id,'name':'둘째','number':'2'})['id']
        with self.assertRaises(EssayError):
            self.store.video_response_save(second_student,{
                'activity_id':activity['id'],'prompt_id':'vp_'+'0'*32,'prompt_version':1,
                'response':'없는 질문','video_position_seconds':1})

        updated=self.store.video_activity_save('t',{
            'id':activity['id'],'class_id':self.class_id,'title':'증발 영상 관찰(수정)',
            'video_url':'https://school.example/video-v2.mp4','rights_confirmed':True,
            'prompts':[{'id':prompt['id'],'position_seconds':16,'prompt':'수정된 질문입니다.'}]})
        self.assertEqual(updated['activity']['prompt_version'],2)
        with self.assertRaises(EssayError):
            self.store.video_response_save(self.sid,{
                'activity_id':activity['id'],'prompt_id':prompt['id'],'prompt_version':1,
                'response':'이전 질문 버전','video_position_seconds':10})
        teacher_detail=self.store.video_activity_detail('t',activity['id'])
        self.assertEqual(teacher_detail['role'],'teacher')
        self.assertEqual(len(teacher_detail['responses']),1)
        self.assertEqual(teacher_detail['responses'][0]['student_name'],'학생')
        self.assertEqual(teacher_detail['responses'][0]['prompt_version'],1)
        with self.assertRaises(EssayError):
            self.store.video_activity_detail('other',activity['id'])
        self.assertNotIn('watch_time',json.dumps(teacher_detail,ensure_ascii=False))

    def test_worksheet_annotations_preserve_normalized_position_and_visibility(self):
        attachment=self.store.attachment_add('t',{
            'problem_id':self.problem['id'],'name':'증발 활동지.pdf','mime':'application/pdf',
            'base64':base64.b64encode(b'%PDF-1.4\n%%EOF\n').decode('ascii')})
        annotation=self.store.worksheet_annotation_save('t',{
            'attachment_id':attachment['id'],'page':2,'x':0.25,'y':0.5,'kind':'text',
            'body':'이 부분의 관찰 근거를 다시 확인하세요.','visibility':'student'})
        self.assertEqual(annotation['annotation']['page'],2)
        self.assertEqual(annotation['annotation']['x'],0.25)
        with self.assertRaises(EssayError):
            self.store.worksheet_annotation_save('t',{
                'attachment_id':attachment['id'],'page':1,'x':1.2,'y':0.5,'kind':'text',
                'body':'범위 밖','visibility':'student'})
        with self.assertRaises(EssayError):
            self.store.worksheet_annotation_save('t',{
                'attachment_id':attachment['id'],'page':1,'x':0.5,'y':0.5,'kind':'unknown',
                'body':'종류 오류','visibility':'student'})
        with self.assertRaises(EssayError):
            self.store.worksheet_annotation_save(self.sid,{
                'attachment_id':attachment['id'],'page':1,'x':0.5,'y':0.5,'kind':'text',
                'body':'과제 ID 없음','visibility':'student'})

        student_visible=self.store.worksheet_annotations(self.sid,attachment['id'],
                                                          assignment_id=self.assignment)
        self.assertEqual([a['id'] for a in student_visible['annotations']],[annotation['annotation']['id']])
        self.assertEqual(student_visible['annotations'][0]['author_role'],'teacher')
        private=self.store.worksheet_annotation_save(self.sid,{
            'attachment_id':attachment['id'],'assignment_id':self.assignment,'page':1,
            'x':0.4,'y':0.6,'kind':'text','body':'선생님만 보는 내 질문','visibility':'teacher'})
        own_private=self.store.worksheet_annotations(self.sid,attachment['id'],assignment_id=self.assignment)
        self.assertIn(private['annotation']['id'],[a['id'] for a in own_private['annotations']])
        other_student=self.store.student('t',{'class_id':self.class_id,'name':'둘째','number':'2'})['id']
        self.assertEqual([a['id'] for a in self.store.worksheet_annotations(
            other_student,attachment['id'],assignment_id=self.assignment)['annotations']],
            [annotation['annotation']['id']])
        teacher_view=self.store.worksheet_annotations('t',attachment['id'])
        self.assertEqual(len(teacher_view['annotations']),2)
        self.assertIn(private['annotation']['id'],[a['id'] for a in teacher_view['annotations']])
        with self.assertRaises(EssayError):
            self.store.worksheet_annotation_save(self.sid,{
                'attachment_id':attachment['id'],'assignment_id':self.assignment,'page':1,
                'x':0.1,'y':0.1,'kind':'teacher_feedback','body':'학생이 교사 주석 생성',
                'visibility':'student'})
        with self.assertRaises(EssayError):
            self.store.worksheet_annotations('other',attachment['id'])

        updated=self.store.worksheet_annotation_save(self.sid,{
            'id':private['annotation']['id'],'attachment_id':attachment['id'],
            'assignment_id':self.assignment,'page':1,'x':0.4,'y':0.6,'kind':'text',
            'body':'수정한 비공개 질문','visibility':'student'})
        self.assertEqual(updated['annotation']['body'],'수정한 비공개 질문')
        self.assertEqual(len(self.store.worksheet_annotations(
            other_student,attachment['id'],assignment_id=self.assignment)['annotations']),1)
        self.store.worksheet_annotation_delete(self.sid,{'id':private['annotation']['id']})
        self.assertEqual(len(self.store.worksheet_annotations('t',attachment['id'])['annotations']),1)

    def test_a12_multipage_pdf_and_image_keep_per_page_normalized_annotations(self):
        # A minimal synthetic 3-page PDF: the viewer is the only PDF renderer and
        # the server only has to keep the bytes intact and the per-page
        # annotations normalized.
        pdf=(b'%PDF-1.4\n'
             b'1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n'
             b'2 0 obj << /Type /Pages /Kids [3 0 R 4 0 R 5 0 R] /Count 3 >> endobj\n'
             b'3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 400] >> endobj\n'
             b'4 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 400] >> endobj\n'
             b'5 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 300 400] >> endobj\n'
             b'trailer << /Root 1 0 R /Size 6 >>\n%%EOF\n')
        self.assertIn(b'/Count 3',pdf)
        pdf_attachment=self.store.attachment_add('t',{
            'problem_id':self.problem['id'],'name':'3쪽 활동지.pdf','mime':'application/pdf',
            'base64':base64.b64encode(pdf).decode('ascii')})
        image_attachment=self.store.attachment_add('t',{
            'problem_id':self.problem['id'],'name':'활동 사진.png','mime':'image/png',
            'base64':base64.b64encode(b'\x89PNG\r\n\x1a\n'+bytes(range(32))).decode('ascii')})
        self.assertEqual(self.store.attachment('t',pdf_attachment['id'])['content'],pdf)

        pdf_ids=[]
        for page,x,y in ((1,0.10,0.20),(2,0.50,0.50),(3,0.90,0.80)):
            saved=self.store.worksheet_annotation_save('t',{
                'attachment_id':pdf_attachment['id'],'page':page,'x':x,'y':y,
                'kind':'text','body':str(page)+'쪽 메모','visibility':'student'})
            pdf_ids.append(saved['annotation']['id'])
        region=self.store.worksheet_annotation_save('t',{
            'attachment_id':pdf_attachment['id'],'page':3,'x':0.2,'y':0.3,
            'width':0.4,'height':0.25,'kind':'drawing','body':'3쪽 영역','visibility':'teacher'})
        image_annotation=self.store.worksheet_annotation_save('t',{
            'attachment_id':image_attachment['id'],'page':1,'x':0.75,'y':0.4,
            'kind':'text','body':'사진 메모','visibility':'student'})

        pdf_view=self.store.worksheet_annotations('t',pdf_attachment['id'])
        by_page={}
        for item in pdf_view['annotations']:
            by_page.setdefault(item['page'],[]).append(item)
        self.assertEqual(sorted(by_page),[1,2,3])
        self.assertEqual(by_page[1][0]['x'],0.10)
        self.assertEqual(by_page[2][0]['y'],0.50)
        self.assertEqual(by_page[3][0]['x'],0.90)
        self.assertIn(region['annotation']['id'],[a['id'] for a in by_page[3]])
        self.assertEqual(region['annotation']['width'],0.4)
        self.assertEqual(region['annotation']['height'],0.25)
        self.assertEqual([a['page'] for a in self.store.worksheet_annotations(
            't',image_attachment['id'])['annotations']],[1])
        self.assertEqual(self.store.worksheet_annotations(
            't',image_attachment['id'])['annotations'][0]['x'],0.75)
        self.assertEqual(image_annotation['annotation']['page'],1)

        # A student sees teacher-visible annotations page by page and keeps the
        # same normalized positions; the private region on page 3 stays hidden.
        visible=self.store.worksheet_annotations(self.sid,pdf_attachment['id'],
                                                 assignment_id=self.assignment)
        self.assertEqual([a['id'] for a in visible['annotations']],pdf_ids)
        self.assertTrue(all(a['visibility']=='student' for a in visible['annotations']))
        self.assertNotIn(region['annotation']['id'],[a['id'] for a in visible['annotations']])

    def test_common_feedback_is_atomic_idempotent_and_hidden(self):
        self.answer(True);g=self.grade();self.store.publish('t',{'grading_id':g['id']})
        body={'assignment_id':self.assignment,'body':'함께 근거를 보완해요','request_id':'same-common'}
        with concurrent.futures.ThreadPoolExecutor(2) as pool:results=list(pool.map(lambda _:self.store.common_feedback('t',body),range(2)))
        self.assertEqual(results[0],results[1]);self.assertEqual(results[0]['applied'],1)
        self.assertEqual(len(self.store.history('t',self.assignment,self.sid)),2)
        self.assertIsNone(self.store.detail(self.sid,self.assignment)['result'])
        self.assertIn('성장했어요',self.store.submissions('t',self.assignment)['students'][0]['grade']['feedback'])
        with self.assertRaises(EssayError):self.store.common_feedback('t',{**body,'body':'다른 내용'})

    def test_old_receipt_replay_during_revision_does_not_grade_wrong_version(self):
        payload={'assignment_id':self.assignment,'body':'최초 원문','expected_version':0,'submit':True,'request_id':'original'}
        original=self.store.save(self.sid,payload);self.grade()
        self.store.retake('t',{'assignment_id':self.assignment,'allowed':True,'regrade':False})
        self.assertEqual(self.store.save(self.sid,payload),original)
        self.assertEqual(len(self.store.history('t',self.assignment,self.sid)),1)
        self.answer(False,'수정 중',1)
        self.store.retake('t',{'assignment_id':self.assignment,'allowed':False})
        self.assertEqual(self.store.save(self.sid,payload),original)

    def test_invalid_library_payload_and_ended_retake_are_rejected(self):
        for body in [{'kind':'phrase','title':'문구','document':[]},{'kind':'rubric','title':'기준','document':{'rubrics':[None]}},{'kind':'rubric','title':'기준','document':{'rubrics':[{'label':'설명','max_score':4,'level_guide':'not-json'}]}}]:
            with self.assertRaises(EssayError):self.store.library_save('t',body)
        with self.assertRaises(EssayError):self.store.problem('t',{'problem':None})
        self.store.assignment_state('t',{'assignment_id':self.assignment,'state':'ended'})
        with self.assertRaises(EssayError):self.store.retake('t',{'assignment_id':self.assignment,'allowed':True})

    def test_statistics_latest_grade_per_student_and_validated_dates(self):
        self.answer(True);self.grade()
        self.store.retake('t',{'assignment_id':self.assignment,'allowed':True})
        self.answer(True,'수정 답안',1)
        version=self.store.detail(self.sid,self.assignment)['version']['id']
        self.store.grade('t',{'answer_version_id':version,'scores':{r['id']:0 for r in self.problem['rubrics']},'feedback':'다시 생각해요','confirm':True})
        group=self.store.statistics('t',self.class_id)['groups'][0]
        self.assertEqual(len(group['records']),2);self.assertEqual(group['sample_students'],1);self.assertEqual(group['mean'],0)
        with self.assertRaises(EssayError):self.store.statistics('t',self.class_id,'2026-02-30')
        with self.assertRaises(EssayError):self.store.statistics('t',self.class_id,'2026-10-15','2026-10-14')

    def test_statistics_never_average_different_rubrics_or_feedback_modes(self):
        self.answer(True);self.grade()
        p=self.store.problem('t',{'problem':{'title':'피드백형','subject':'과학','body':'설명','evaluation_mode':'feedback'},'rubrics':[{'label':'설명','max_score':1}]})
        a=self.store.assignment('t',{'class_id':self.class_id,'problem_id':p['id']})['id']
        self.store.save(self.sid,{'assignment_id':a,'body':'서술 답안','expected_version':0,'submit':True})
        v=self.store.detail(self.sid,a)['version'];self.store.grade('t',{'answer_version_id':v['id'],'feedback':'과정을 생각해요','confirm':True})
        groups=self.store.statistics('t',self.class_id)['groups'];self.assertEqual(len(groups),2)
        self.assertEqual(next(x for x in groups if x['mode']=='score')['mean'],10)
        self.assertIsNone(next(x for x in groups if x['mode']=='feedback')['mean'])
        with self.assertRaises(EssayError):self.store.statistics('other',self.class_id)

    def choice_problem(self, title='광합성 기체', correct='opt_co2'):
        return self.store.problem('t', {'problem': {
            'title': title, 'subject': '과학', 'unit': '식물의 생활',
            'body': '광합성에 필요한 기체는 무엇일까요?',
            'question_type': 'multiple_choice',
            'question_config': {
                'options': [
                    {'id': 'opt_co2', 'text': '이산화탄소'},
                    {'id': 'opt_o2', 'text': '산소'},
                    {'id': 'opt_n2', 'text': '질소'},
                ],
                'correct_option_id': correct, 'max_score': 10,
                'explanation': '식물은 이산화탄소를 흡수해 양분을 만듭니다.',
            },
        }})

    def test_choice_distribution_observations_without_auto_diagnosis(self):
        mc = self.choice_problem()
        aid = self.store.assignment('t', {'class_id': self.class_id, 'problem_id': mc['id']})['id']
        def submit(actor, structured=None, body=''):
            return self.store.save(actor, {'assignment_id': aid, 'body': body,
                                           'structured_answer': structured,
                                           'expected_version': 0, 'submit': True})
        second = self.store.student('t', {'class_id': self.class_id, 'name': '둘째', 'number': '2'})['id']
        third = self.store.student('t', {'class_id': self.class_id, 'name': '셋째', 'number': '3'})['id']
        fourth = self.store.student('t', {'class_id': self.class_id, 'name': '넷째', 'number': '4'})['id']
        fifth = self.store.student('t', {'class_id': self.class_id, 'name': '다섯째', 'number': '5'})['id']
        sixth = self.store.student('t', {'class_id': self.class_id, 'name': '여섯째', 'number': '6'})['id']

        submit(self.sid, {'selected_option_id': 'opt_o2'})
        self.store.retake('t', {'assignment_id': aid, 'allowed': True})
        self.store.save(self.sid, {'assignment_id': aid,
                                   'structured_answer': {'selected_option_id': 'opt_co2'},
                                   'expected_version': 1, 'submit': True})
        submit(second, {'selected_option_id': 'opt_co2'})
        submit(third, {'selected_option_id': 'opt_o2'})
        submit(fourth, None, body='아직 선택하지 못했습니다.')
        submit(fifth, {'selected_option_id': 'opt_removed'})
        submit(sixth, {'selected_option_id': 'opt_co2'})
        with self.store.connection() as db:
            db.execute("UPDATE class_members SET status='inactive' WHERE class_id=? AND student_id=?",
                       (self.class_id, sixth))

        group = next(g for g in self.store.statistics('t', self.class_id)['groups'] if g['problem'] == '광합성 기체')
        choices = group['choices']
        self.assertTrue(choices['supported'])
        self.assertEqual(choices['question_type'], 'multiple_choice')
        self.assertEqual([(o['id'], o['text'], o['correct']) for o in choices['options']],
                         [('opt_co2', '이산화탄소', True), ('opt_o2', '산소', False), ('opt_n2', '질소', False)])
        self.assertEqual({o['id']: o['selected_count'] for o in choices['options']},
                         {'opt_co2': 2, 'opt_o2': 1, 'opt_n2': 0})
        self.assertEqual(choices['response_count'], 3)
        self.assertEqual(choices['non_response_count'], 1)
        self.assertEqual(choices['unrecognized_count'], 1)
        self.assertEqual(choices['excluded_inactive_count'], 1)
        self.assertAlmostEqual(next(o for o in choices['options'] if o['id'] == 'opt_co2')['share'], 2 / 3)
        self.assertEqual(group['records'], [], '구분 전 선택 관찰은 확정 평가 기록으로 세지 않습니다.')
        latest = next(r for r in choices['records'] if r['student_id'] == self.sid)
        self.assertEqual((latest['choice_id'], latest['version']), ('opt_co2', 2))
        self.assertEqual(len(choices['records']), 3)
        self.assertEqual(choices['unit'], '식물의 생활')
        self.assertEqual(choices['explanation'], '식물은 이산화탄소를 흡수해 양분을 만듭니다.')
        self.assertIn('자동 모둠 배정을 만들지 않습니다', choices['note'])
        self.assertNotIn('diagnosis', json.dumps(choices, ensure_ascii=False).lower())
        for key in ('scores', 'feedback', 'level', 'total'):
            self.assertNotIn(key, choices['records'][0])

        version = self.store.detail(self.sid, aid)['version']
        self.store.grade('t', {'answer_version_id': version['id'],
                               'scores': {r['id']: r['max_score'] for r in mc['rubrics']},
                               'feedback': '관찰 근거가 분명합니다.', 'confirm': True})
        graded = next(g for g in self.store.statistics('t', self.class_id)['groups'] if g['problem'] == '광합성 기체')
        self.assertEqual(len(graded['records']), 1)
        self.assertEqual(graded['choices']['response_count'], 3)
        self.assertEqual(graded['choices']['excluded_inactive_count'], 1)

        outside = next(g for g in self.store.statistics('t', self.class_id, '2099-01-01')['groups'] if g['problem'] == '광합성 기체')
        self.assertEqual(outside['records'], [])
        self.assertEqual(outside['choices']['response_count'], 0)
        self.assertEqual(outside['choices']['non_response_count'], 0)

    def test_choice_distribution_separates_question_versions_and_shows_true_false(self):
        first = self.choice_problem()
        changed = self.store.problem('t', {'problem': {
            'title': '광합성 기체', 'subject': '과학', 'unit': '식물의 생활',
            'body': '광합성에 필요한 기체는 무엇일까요?',
            'question_type': 'multiple_choice',
            'question_config': {
                'options': [{'id': 'opt_co2', 'text': '이산화탄소'}, {'id': 'opt_o2', 'text': '산소'}],
                'correct_option_id': 'opt_o2', 'max_score': 10,
            },
        }})
        tf = self.store.problem('t', {'problem': {
            'title': '증발은 상태 변화다', 'subject': '과학',
            'body': '증발은 액체가 기체로 변하는 상태 변화이다.',
            'question_type': 'true_false',
            'question_config': {'correct_answer': True, 'max_score': 5},
        }})
        a_first = self.store.assignment('t', {'class_id': self.class_id, 'problem_id': first['id']})['id']
        a_repeat = self.store.assignment('t', {'class_id': self.class_id, 'problem_id': first['id']})['id']
        a_changed = self.store.assignment('t', {'class_id': self.class_id, 'problem_id': changed['id']})['id']
        a_tf = self.store.assignment('t', {'class_id': self.class_id, 'problem_id': tf['id']})['id']
        second = self.store.student('t', {'class_id': self.class_id, 'name': '둘째', 'number': '2'})['id']
        third = self.store.student('t', {'class_id': self.class_id, 'name': '셋째', 'number': '3'})['id']
        def send(actor, assignment, answer):
            return self.store.save(actor, {'assignment_id': assignment, 'structured_answer': answer,
                                           'expected_version': 0, 'submit': True})
        send(self.sid, a_first, {'selected_option_id': 'opt_co2'})
        send(second, a_first, {'selected_option_id': 'opt_o2'})
        send(third, a_repeat, {'selected_option_id': 'opt_co2'})
        send(self.sid, a_changed, {'selected_option_id': 'opt_o2'})
        send(self.sid, a_tf, {'selected': True})
        send(second, a_tf, {'selected': False})

        groups = self.store.statistics('t', self.class_id)['groups']
        mc = [g for g in groups if g['problem'] == '광합성 기체']
        self.assertEqual(len(mc), 2, '선택지 구성이 다른 문항 버전을 한 분포로 합치지 않습니다.')
        self.assertEqual(len({g['choices']['version_key'] for g in mc}), 2)
        three = next(g for g in mc if len(g['choices']['options']) == 3)['choices']
        two = next(g for g in mc if len(g['choices']['options']) == 2)['choices']
        self.assertEqual(three['response_count'], 3)
        self.assertEqual({o['id']: o['selected_count'] for o in three['options']},
                         {'opt_co2': 2, 'opt_o2': 1, 'opt_n2': 0})
        self.assertEqual(two['response_count'], 1)
        self.assertEqual({o['id']: o['selected_count'] for o in two['options']}, {'opt_co2': 0, 'opt_o2': 1})

        tf_choices = next(g for g in groups if g['problem'] == '증발은 상태 변화다')['choices']
        self.assertEqual([(o['id'], o['text'], o['correct']) for o in tf_choices['options']],
                         [('true', '참', True), ('false', '거짓', False)])
        self.assertEqual([o['selected_count'] for o in tf_choices['options']], [1, 1])

        essay = next(g for g in groups if g['problem'] == '증발')['choices']
        self.assertTrue(essay['supported'], '서술형도 저장된 응답을 집계하는 형식별 요약을 제공합니다.')
        self.assertEqual(essay['format'], 'essay')
        self.assertEqual(essay['options'], [])
        self.assertEqual(essay['response_count'], 0)
        self.assertEqual(essay['review_count'], 0)
        self.assertNotIn('reason', essay)
        self.assertNotIn('서술', json.dumps(essay.get('records', []), ensure_ascii=False))


    def test_policy_privacy_requests_and_non_destructive_class_archive(self):
        request=self.store.privacy_request(self.sid,{'class_id':self.class_id,'kind':'deletion','body':'시험 삭제 요청'})
        with self.assertRaises(EssayError):self.store.privacy_review('t',{'id':request['id'],'status':'approved','response':'확인'})
        self.policy();self.store.privacy_review('t',{'id':request['id'],'status':'approved','response':'학교 담당자 검토 필요'})
        with self.assertRaises(EssayError):self.store.privacy_review('t',{'id':request['id'],'status':'completed','response':'삭제 완료 주장 금지'})
        self.assertEqual(self.store.privacy_requests('other'),[])
        self.answer(True);self.store.archive_class('t',{'class_id':self.class_id})
        self.assertEqual(self.store.assignments(self.sid),[])
        with self.assertRaises(EssayError):self.store.detail(self.sid,self.assignment)
        self.store.archive_class('t',{'class_id':self.class_id,'restore':True})
        self.assertEqual(self.store.detail(self.sid,self.assignment)['version']['body'],'학생 답안')

    def test_ai_policy_gate_preview_redaction_and_draft_acceptance(self):
        self.answer(True,'학생의 답안: 물은 증발합니다. 전화 010-1234-5678, email@example.com')
        self.policy(external=True)
        payload={'kind':'grade','assignment_id':self.assignment,'student_id':self.sid}
        preview=self.store.ai_preview('t',payload)
        sent=json.dumps(preview['data'],ensure_ascii=False)
        self.assertNotIn(self.sid,sent);self.assertNotIn('010-1234-5678',sent);self.assertNotIn('email@example.com',sent)
        payload.update(preview_hash=preview['hash'],reviewed=True,request_id='ai-one')
        with patch.dict(os.environ,{'OPENAI_API_KEY':'synthetic-key','OPENAI_MODEL':'synthetic-model','ESSAY_AI_ENABLED':'1'}),patch.object(essay_ai,'send_openai',return_value=self.result()) as send:
            with patch.dict(os.environ,{'ESSAY_AI_ENABLED':'0'}):
                with self.assertRaises(EssayError):self.store.ai_propose('t',payload)
            send.assert_not_called()
            result=self.store.ai_propose('t',payload);self.assertEqual(result['state'],'ready')
            self.assertEqual(self.store.ai_propose('t',payload)['id'],result['id']);send.assert_called_once()
            other={**payload,'kind':'misconceptions'};different=self.store.ai_preview('t',other)
            with self.assertRaises(EssayError):self.store.ai_propose('t',{**other,'preview_hash':different['hash']})
            send.assert_called_once()
            with self.assertRaises(EssayError):self.store.ai_review('other',{'id':result['id'],'action':'accept'})
            accepted=self.store.ai_review('t',{'id':result['id'],'action':'accept'})
            self.assertIsNone(self.store.detail(self.sid,self.assignment)['result'])
            with self.assertRaises(EssayError):self.store.publish('t',{'grading_id':accepted['id']})
            report=self.store.submissions('t',self.assignment);self.assertEqual(report['students'][0]['grade']['feedback'],'제안 초안')

    def test_ai_invalid_score_timeout_and_stale_source_never_change_grades(self):
        self.answer(True);self.policy(external=True);payload={'kind':'grade','assignment_id':self.assignment,'student_id':self.sid};preview=self.store.ai_preview('t',payload);payload.update(preview_hash=preview['hash'],reviewed=True,request_id='bad')
        with patch.dict(os.environ,{'OPENAI_API_KEY':'synthetic','OPENAI_MODEL':'synthetic','ESSAY_AI_ENABLED':'1'}):
            invalid=self.result();invalid['scores'][0]['score']=9999
            with patch.object(essay_ai,'send_openai',return_value=invalid):self.assertEqual(self.store.ai_propose('t',payload)['state'],'failed')
            with patch.object(essay_ai,'send_openai',side_effect=RuntimeError('시험 타임아웃')):self.assertEqual(self.store.ai_propose('t',{**payload,'request_id':'timeout'})['state'],'failed')
            with patch.object(essay_ai,'send_openai',return_value=self.result()):good=self.store.ai_propose('t',{**payload,'request_id':'good'})
        self.store.retake('t',{'assignment_id':self.assignment,'allowed':True});self.answer(True,'다른 새 원문',1)
        with self.assertRaises(EssayError):self.store.ai_review('t',{'id':good['id'],'action':'accept'})
        self.assertIsNone(self.store.submissions('t',self.assignment)['students'][0]['grade'])

    def test_openai_transport_contract_is_mocked_and_store_false(self):
        result=self.result();response={'status':'completed','output':[{'content':[{'type':'output_text','text':json.dumps(result)}]}]}
        class Reply(io.BytesIO):
            def __enter__(self):return self
            def __exit__(self,*args):self.close()
        def transport(request,timeout):
            self.assertEqual(request.full_url,'https://api.openai.com/v1/responses')
            body=json.loads(request.data);self.assertFalse(body['store']);self.assertTrue(body['text']['format']['strict']);self.assertEqual(timeout,45)
            return Reply(json.dumps(response).encode())
        with patch.dict(os.environ,{'OPENAI_API_KEY':'synthetic'}),patch.object(essay_ai.urllib.request,'urlopen',side_effect=transport):
            self.assertEqual(essay_ai.send_openai({'task':'grade'},'synthetic-model'),result)

    def test_ai_misconception_evidence_and_recommendation_require_teacher_deployment(self):
        self.answer(True);self.grade();self.policy(external=True)
        env={'OPENAI_API_KEY':'synthetic','OPENAI_MODEL':'synthetic','ESSAY_AI_ENABLED':'1'}
        error_payload={'kind':'misconceptions','assignment_id':self.assignment}
        preview=self.store.ai_preview('t',error_payload)
        issues={'feedback':'','level':None,'scores':[],'issues':[{'label':'개념 혼동','evidence':['a1'],'advice':'관찰로 확인'}],'recommendations':[]}
        with patch.dict(os.environ,env),patch.object(essay_ai,'send_openai',return_value=issues):
            proposal=self.store.ai_propose('t',{**error_payload,'preview_hash':preview['hash'],'reviewed':True,'request_id':'issues'})
        self.assertEqual(proposal['state'],'ready');self.store.ai_review('t',{'id':proposal['id'],'action':'reviewed'})
        recommendation_payload={'kind':'recommend','assignment_id':self.assignment,'student_id':self.sid}
        preview=self.store.ai_preview('t',recommendation_payload);self.assertIn('assessment',preview['data'])
        proposal_result={'feedback':'','level':None,'scores':[],'issues':[],'recommendations':[{'problem':'p1','reason':'현재 기준 보완'}]}
        before=len(self.store.assignments(self.sid))
        with patch.dict(os.environ,env),patch.object(essay_ai,'send_openai',return_value=proposal_result):
            recommendation=self.store.ai_propose('t',{**recommendation_payload,'preview_hash':preview['hash'],'reviewed':True,'request_id':'recommend'})
        self.assertEqual(len(self.store.assignments(self.sid)),before)
        with self.assertRaises(EssayError):self.store.ai_review('t',{'id':recommendation['id'],'action':'accept','problem_alias':'p1'})
        self.store.ai_review('t',{'id':recommendation['id'],'action':'accept','problem_alias':'p1','deploy_approved':True})
        self.assertEqual(len(self.store.assignments(self.sid)),before+1)

    def test_ai_modification_rejection_and_daily_attempt_limit(self):
        self.answer(True);self.policy(external=True);payload={'kind':'grade','assignment_id':self.assignment,'student_id':self.sid}
        preview=self.store.ai_preview('t',payload);payload.update(preview_hash=preview['hash'],reviewed=True)
        env={'OPENAI_API_KEY':'synthetic','OPENAI_MODEL':'synthetic','ESSAY_AI_ENABLED':'1','ESSAY_AI_DAILY_REQUESTS':'2'}
        with patch.dict(os.environ,env),patch.object(essay_ai,'send_openai',return_value=self.result()):
            first=self.store.ai_propose('t',{**payload,'request_id':'first'});second=self.store.ai_propose('t',{**payload,'request_id':'second'})
            with self.assertRaises(EssayError):self.store.ai_propose('t',{**payload,'request_id':'third'})
        modified=self.result();modified['feedback']='교사가 수정한 피드백'
        self.store.ai_review('t',{'id':first['id'],'action':'modify','result':modified})
        self.store.ai_review('t',{'id':second['id'],'action':'reject'})
        self.assertEqual(self.store.submissions('t',self.assignment)['students'][0]['grade']['feedback'],'교사가 수정한 피드백')
        self.assertIsNone(self.store.detail(self.sid,self.assignment)['result'])


    def test_a13_paper_card_session_is_class_scoped_and_confirmation_gated(self):
        created=self.store.create_paper_card_session('t',{'class_id':self.class_id,'title':'합성 종이 카드 수업'})
        session=created['session'];self.assertEqual(session['class_id'],self.class_id);self.assertEqual(session['card_count'],1)
        card=created['cards'][0]
        self.assertEqual(card['payload'],{'v':2,'kind':'student','t':card['token']})
        self.assertNotIn(card['student_name'],json.dumps(card['payload'],ensure_ascii=False))
        self.assertNotIn(self.sid,json.dumps(card['payload'],ensure_ascii=False))
        self.assertEqual(self.store.paper_card_session('t',session['id'])['confirmed_count'],0)
        with self.assertRaises(EssayError) as denied:
            self.store.create_paper_card_session('other',{'class_id':self.class_id})
        self.assertEqual(denied.exception.status,403)
        with self.assertRaises(EssayError):
            self.store.paper_card_session('other',session['id'])
        resolved=self.store.resolve_paper_card('t',{'session_id':session['id'],'token':card['token']})
        self.assertEqual(resolved['student_id'],self.sid)
        pending=self.store.paper_card_session('t',session['id'])
        self.assertEqual((pending['confirmed_count'],pending['used_count']),(0,0))
        payload={'session_id':session['id'],'token':card['token'],'answer':'A','idempotency_key':'synthetic-confirm-1'}
        confirmed=self.store.confirm_paper_card('t',payload)
        self.assertFalse(confirmed['duplicate']);self.assertEqual(confirmed['session']['confirmed_count'],1)
        self.assertEqual(confirmed['session']['used_count'],1)
        self.assertEqual(confirmed['session']['counts'],{'A':1})
        self.assertTrue(self.store.confirm_paper_card('t',payload)['duplicate'])
        with self.assertRaises(EssayError):
            self.store.confirm_paper_card('t',{**payload,'answer':'B','idempotency_key':'synthetic-confirm-2'})
        self.assertNotIn(card['token'],json.dumps(self.store.paper_card_session('t',session['id']),ensure_ascii=False))

    def test_a13_paper_card_rejects_other_class_unknown_and_mismatched_activity(self):
        other_class=self.store.new_class('t',{'name':'5학년 2반','grade':'5','section':'2'})['id']
        self.store.student('t',{'class_id':other_class,'name':'다른 반 학생'})
        other_assignment=self.store.assignment('t',{'class_id':other_class,'problem_id':self.problem['id']})['id']
        with self.assertRaises(EssayError) as mismatch:
            self.store.create_paper_card_session('t',{'class_id':self.class_id,'assignment_id':other_assignment})
        self.assertEqual(mismatch.exception.status,404)
        first=self.store.create_paper_card_session('t',{'class_id':self.class_id})
        second=self.store.create_paper_card_session('t',{'class_id':other_class})
        other_token=second['cards'][0]['token']
        with self.assertRaises(EssayError) as foreign:
            self.store.resolve_paper_card('t',{'session_id':first['session']['id'],'token':other_token})
        self.assertEqual(foreign.exception.status,409)
        with self.assertRaises(EssayError) as unknown:
            self.store.resolve_paper_card('t',{'session_id':first['session']['id'],'token':'Z'*40})
        self.assertEqual(unknown.exception.status,409)
        with self.assertRaises(EssayError):
            self.store.confirm_paper_card('t',{'session_id':first['session']['id'],'token':other_token,'answer':'A'})
        self.assertEqual(self.store.paper_card_session('t',first['session']['id'])['confirmed_count'],0)

    # ------------------------------------------------------------------
    # A07: format-aware response summaries (matching/ordering/short/fill/essay)
    # ------------------------------------------------------------------
    def _a07_student(self, name, number):
        return self.store.student('t', {'class_id': self.class_id, 'name': name, 'number': number})['id']

    def _a07_options(self, student_id, assignment_id):
        cfg = self.store.detail(student_id, assignment_id)['problem']['question_config']
        left = {item['text']: item['id'] for item in cfg['left_items']}
        right = {item['text']: item['id'] for item in cfg['right_items']}
        return left, right

    def _a07_submit(self, student_id, assignment_id, structured, version=0, body=''):
        return self.store.save(student_id, {
            'assignment_id': assignment_id, 'structured_answer': structured,
            'body': body, 'expected_version': version, 'submit': True})

    def test_a07_matching_and_ordering_summaries_stay_on_one_version(self):
        matching = self.store.problem('t', {'problem': {
            'title': '동물과 서식지', 'subject': '과학', 'body': '동물과 서식지를 연결하세요.',
            'question_type': 'matching',
            'question_config': {
                'left_items': [{'id': 'L1', 'text': '낙타'}, {'id': 'L2', 'text': '북극곰'}],
                'right_items': [{'id': 'R1', 'text': '사막'}, {'id': 'R2', 'text': '빙하'}],
                'pairs': [{'left_id': 'L1', 'right_id': 'R1'}, {'left_id': 'L2', 'right_id': 'R2'}],
                'points_per_pair': 3,
            },
        }})
        aid = self.store.assignment('t', {'class_id': self.class_id, 'problem_id': matching['id']})['id']
        second = self._a07_student('둘째', '2')
        third = self._a07_student('셋째', '3')

        left, right = self._a07_options(self.sid, aid)
        self._a07_submit(self.sid, aid, {'pairs': [
            {'left_id': left['낙타'], 'right_id': right['사막']},
            {'left_id': left['북극곰'], 'right_id': right['빙하']},
        ]})
        left2, right2 = self._a07_options(second, aid)
        self._a07_submit(second, aid, {'pairs': [
            {'left_id': left2['낙타'], 'right_id': right2['사막']},
            {'left_id': left2['북극곰'], 'right_id': right2['사막']},
        ]})
        self._a07_submit(third, aid, {'pairs': []})

        group = next(g for g in self.store.statistics('t', self.class_id)['groups']
                     if g['problem'] == '동물과 서식지')
        data = group['choices']
        self.assertTrue(data['supported'])
        self.assertEqual(data['format'], 'matching')
        self.assertEqual(data['question_type'], 'matching')
        self.assertEqual(data['response_count'], 2)
        self.assertEqual(data['non_response_count'], 1)
        self.assertEqual(data['exact_match_count'], 1)
        self.assertTrue(data['key_available'])
        self.assertEqual({row['left_text']: row['answered_count'] for row in data['matching']},
                         {'낙타': 2, '북극곰': 2})
        bear = next(row for row in data['matching'] if row['left_text'] == '북극곰')
        self.assertEqual(bear['correct_count'], 1)
        self.assertEqual({c['text']: c['count'] for c in bear['choices']}, {'빙하': 1, '사막': 1})
        self.assertEqual(data['graded_count'], 0)
        self.assertEqual(data['ungraded_count'], 2)
        self.assertEqual(data['published_count'], 0)
        summary_blob = json.dumps(data, ensure_ascii=False)
        self.assertNotIn('둘째', summary_blob)
        self.assertNotIn('diagnosis', summary_blob.lower())
        self.assertIn('자동 모둠 배정을 만들지 않습니다', data['note'])

        version = self.store.detail(self.sid, aid)['version']['id']
        grade = self.store.grade('t', {
            'answer_version_id': version,
            'scores': {r['id']: r['max_score'] for r in matching['rubrics']},
            'feedback': '연결을 확인했습니다.', 'confirm': True})
        data = next(g for g in self.store.statistics('t', self.class_id)['groups']
                    if g['problem'] == '동물과 서식지')['choices']
        self.assertEqual(data['graded_count'], 1)
        self.assertEqual(data['ungraded_count'], 1)
        self.assertEqual(data['published_count'], 0)
        self.store.publish('t', {'grading_id': grade['id']})
        data = next(g for g in self.store.statistics('t', self.class_id)['groups']
                    if g['problem'] == '동물과 서식지')['choices']
        self.assertEqual(data['published_count'], 1)
        self.assertEqual(data['response_count'], 2)

        ordering = self.store.problem('t', {'problem': {
            'title': '개구리의 한살이', 'subject': '과학', 'body': '성장 순서대로 나열하세요.',
            'question_type': 'ordering',
            'question_config': {
                'items': [{'id': 'i1', 'text': '알'}, {'id': 'i2', 'text': '올챙이'}, {'id': 'i3', 'text': '개구리'}],
                'max_score': 6,
            },
        }})
        o1 = self.store.assignment('t', {'class_id': self.class_id, 'problem_id': ordering['id']})['id']
        o2 = self.store.assignment('t', {'class_id': self.class_id, 'problem_id': ordering['id']})['id']

        def order_ids(student_id, assignment_id):
            items = self.store.detail(student_id, assignment_id)['problem']['question_config']['items']
            by_text = {item['text']: item['id'] for item in items}
            return by_text

        by_text = order_ids(self.sid, o1)
        self._a07_submit(self.sid, o1, {'ordered_ids': [by_text['알'], by_text['올챙이'], by_text['개구리']]})
        by_text2 = order_ids(second, o2)
        self._a07_submit(second, o2, {'ordered_ids': [by_text2['개구리'], by_text2['올챙이'], by_text2['알']]})

        changed = self.store.problem('t', {'problem': {
            'title': '개구리의 한살이', 'subject': '과학', 'body': '다른 순서 문제입니다.',
            'question_type': 'ordering',
            'question_config': {
                'items': [{'id': 'x1', 'text': '알'}, {'id': 'x2', 'text': '올챙이'}, {'id': 'x3', 'text': '개구리'},
                          {'id': 'x4', 'text': '어른 개구리'}],
                'max_score': 8,
            },
        }})
        o3 = self.store.assignment('t', {'class_id': self.class_id, 'problem_id': changed['id']})['id']
        third_ids = order_ids(third, o3)
        self._a07_submit(third, o3, {'ordered_ids': [third_ids['알'], third_ids['올챙이'],
                                                    third_ids['개구리'], third_ids['어른 개구리']]})

        groups = [g for g in self.store.statistics('t', self.class_id)['groups']
                  if g['problem'] == '개구리의 한살이']
        self.assertEqual(len(groups), 2, '문항 구성이 다른 버전을 한 요약으로 합치지 않습니다.')
        same = next(g for g in groups if g['choices']['format'] == 'ordering' and
                    len(g['choices']['correct_sequence']) == 3)['choices']
        self.assertEqual(same['response_count'], 2)
        self.assertEqual(same['exact_match_count'], 1)
        self.assertEqual([row['text'] for row in same['correct_sequence']], ['알', '올챙이', '개구리'])
        self.assertEqual(len(same['position_rows']), 3)
        self.assertEqual({tuple(row['texts']): row['count'] for row in same['sequences']},
                         {('알', '올챙이', '개구리'): 1, ('개구리', '올챙이', '알'): 1})
        self.assertNotIn('둘째', json.dumps(same, ensure_ascii=False))
        self.assertNotIn('diagnosis', json.dumps(same, ensure_ascii=False).lower())

    def test_a07_short_answer_and_fill_in_blank_summaries_require_review(self):
        short = self.store.problem('t', {'problem': {
            'title': '광합성 결과', 'subject': '과학', 'body': '광합성으로 만들어지는 것을 쓰세요.',
            'question_type': 'short_answer',
            'question_config': {
                'canonical_answer': '광합성', 'acceptable_answers': ['빛합성'],
                'max_score': 4, 'case_sensitive': False,
            },
        }})
        aid = self.store.assignment('t', {'class_id': self.class_id, 'problem_id': short['id']})['id']
        s2 = self._a07_student('둘째', '2')
        s3 = self._a07_student('셋째', '3')
        s4 = self._a07_student('넷째', '4')
        s5 = self._a07_student('다섯째', '5')
        for student_id, answer in [(self.sid, '광합성'), (s2, '  광합성  '), (s3, '빛합성'), (s4, '호흡')]:
            self._a07_submit(student_id, aid, {'text': answer})
        self._a07_submit(s5, aid, {'text': '호흡'})
        self.store.retake('t', {'assignment_id': aid, 'allowed': True})
        self._a07_submit(s5, aid, {'text': '광합성'}, version=1)

        data = next(g for g in self.store.statistics('t', self.class_id)['groups']
                    if g['problem'] == '광합성 결과')['choices']
        self.assertTrue(data['supported'])
        self.assertEqual(data['format'], 'short_answer')
        self.assertEqual(data['response_count'], 5)
        self.assertEqual(data['review_count'], 1)
        self.assertEqual(data['accepted_count'], 4)
        self.assertTrue(data['key_available'])
        grouped = {row['text']: (row['count'], row['accepted']) for row in data['answers']}
        self.assertEqual(grouped.get('광합성'), (3, True), '최신 제출만 세고 정규화된 동일 답안을 묶습니다.')
        self.assertEqual(grouped.get('빛합성'), (1, True))
        self.assertEqual(grouped.get('호흡'), (1, False))
        self.assertNotIn('둘째', json.dumps(data, ensure_ascii=False))
        self.assertNotIn('diagnosis', json.dumps(data, ensure_ascii=False).lower())

        blanks = self.store.problem('t', {'problem': {
            'title': '식물의 기체 교환', 'subject': '과학',
            'body': '식물은 [[blank:b1]]을 흡수하고 [[blank:b2]]를 방출합니다.',
            'question_type': 'fill_in_blank',
            'question_config': {'blanks': [
                {'id': 'b1', 'canonical_answer': '이산화탄소', 'max_score': 2},
                {'id': 'b2', 'canonical_answer': '산소', 'max_score': 2},
            ]},
        }})
        b_aid = self.store.assignment('t', {'class_id': self.class_id, 'problem_id': blanks['id']})['id']
        self._a07_submit(self.sid, b_aid, {'blanks': {'b1': '이산화탄소', 'b2': '산소'}})
        self._a07_submit(s2, b_aid, {'blanks': {'b1': '질소', 'b2': '산소'}})
        self._a07_submit(s3, b_aid, {'blanks': {}})
        data = next(g for g in self.store.statistics('t', self.class_id)['groups']
                    if g['problem'] == '식물의 기체 교환')['choices']
        self.assertTrue(data['supported'])
        self.assertEqual(data['format'], 'fill_in_blank')
        self.assertEqual(data['response_count'], 2)
        self.assertEqual(data['non_response_count'], 1)
        self.assertEqual(data['exact_match_count'], 1)
        self.assertEqual(data['review_count'], 1)
        self.assertEqual([row['id'] for row in data['blanks']], ['b1', 'b2'])
        first = data['blanks'][0]
        self.assertEqual(first['answered_count'], 2)
        self.assertEqual({choice['text']: choice['count'] for choice in first['choices']},
                         {'이산화탄소': 1, '질소': 1})
        self.assertEqual([choice['accepted'] for choice in first['choices']
                          if choice['text'] == '이산화탄소'], [True])
        self.assertNotIn('diagnosis', json.dumps(data, ensure_ascii=False).lower())

    def test_a07_essay_summary_exposes_counts_not_text(self):
        second = self._a07_student('둘째', '2')
        self.answer(True, '첫 번째 서술 답안입니다.')
        self._a07_submit(second, self.assignment, {}, body='두 번째 서술 답안입니다.')
        data = next(g for g in self.store.statistics('t', self.class_id)['groups']
                    if g['problem'] == '증발')['choices']
        self.assertTrue(data['supported'])
        self.assertEqual(data['format'], 'essay')
        self.assertEqual(data['response_count'], 2)
        self.assertEqual(data['ungraded_count'], 2)
        self.assertEqual(data['graded_count'], 0)
        self.assertEqual(data['review_count'], 2)
        self.assertEqual(data['options'], [])
        blob = json.dumps(data, ensure_ascii=False)
        self.assertNotIn('서술 답안', blob)
        self.assertNotIn('둘째', blob)
        self.assertNotIn('diagnosis', blob.lower())

        version = self.store.detail(self.sid, self.assignment)['version']['id']
        grade = self.store.grade('t', {
            'answer_version_id': version,
            'scores': {r['id']: r['max_score'] for r in self.problem['rubrics']},
            'feedback': '근거가 분명합니다.', 'confirm': True})
        self.store.publish('t', {'grading_id': grade['id']})
        data = next(g for g in self.store.statistics('t', self.class_id)['groups']
                    if g['problem'] == '증발')['choices']
        self.assertEqual(data['graded_count'], 1)
        self.assertEqual(data['published_count'], 1)
        self.assertEqual(data['ungraded_count'], 1)
        self.assertEqual(data['review_count'], 1)
        self.assertEqual(data['response_count'], 2)
        self.assertNotIn('서술 답안', json.dumps(data, ensure_ascii=False))

if __name__=='__main__':unittest.main()
