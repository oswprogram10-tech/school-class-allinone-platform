import base64
import concurrent.futures
import copy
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


if __name__=='__main__':unittest.main()
