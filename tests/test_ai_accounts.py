import json
import os
import unittest
from unittest.mock import patch
import test_essay_workflow as fixture
from 서버 import essay_ai,essay_ops
from 서버.essay_service import EssayError
from 서버.essay_secrets import SecretStore


class PersonalAIAccountTests(unittest.TestCase):
    setUp=fixture.EssayWorkflowTests.setUp
    tearDown=fixture.EssayWorkflowTests.tearDown
    http=fixture.EssayWorkflowTests.http
    answer=fixture.EssayWorkflowTests.answer

    def config(self, actor='t', key='sk-synthetic-personal-key-one',revision=0,enabled=True):
        return self.store.ai_account_save(actor,{'revision':revision,'api_key':key,'model':'synthetic-model','enabled':enabled})

    def approve(self, actor='t'):
        self.store.policy_save(actor,{'document':{**{k:'합성 정책 검토 기록' for k in ['purpose','items','retention','contact','deletion_procedure','backup_retention','consent_procedure','ai_review']},'approved':True,'external_ai_approved':True}})

    def proposal(self, actor, assignment, student):
        class_id=self.store.submissions(actor,assignment)['assignment']['class_id']
        existing=self.store.processing_permissions(actor,class_id)
        previous=next((r for r in existing['records'] if r['student_id']==student and r['purpose']=='external_ai'),None)
        self.store.processing_save(actor,{'class_id':class_id,'student_id':student,'purpose':'external_ai','state':'allowed',
            'evidence':'합성 개인 계정 시험의 명시적 허용','policy_hash':existing['policy_hash'],'revision':previous['revision'] if previous else 0})
        body={'kind':'grade','assignment_id':assignment,'student_id':student,'request_id':'same-id-private-owner'}
        preview=self.store.ai_preview(actor,body)
        return {**body,'preview_hash':preview['hash'],'reviewed':True}

    def result(self):
        return {'feedback':'합성 피드백','level':None,'scores':[{'criterion':'r1','score':4,'evidence':'답안 설명'},{'criterion':'r2','score':6,'evidence':'이유 설명'}],'issues':[],'recommendations':[]}

    def test_encrypted_storage_and_no_key_in_public_results_or_audit(self):
        key='sk-synthetic-personal-key-one';result=self.config()
        self.assertTrue(result['has_key']);self.assertNotIn(key,json.dumps(result))
        self.assertNotIn(key,json.dumps(self.store.teacher_setup('t')));self.assertNotIn(key,json.dumps(self.store.audit('t')))
        with self.store.connection() as db:
            cipher=db.execute('SELECT encrypted_key FROM essay_ai_accounts WHERE owner_id=?',('t',)).fetchone()[0]
            self.assertNotIn(key,cipher);self.assertEqual(SecretStore(self.path).decrypt(cipher,'t'),key)
        self.assertNotIn(key.encode(),self.path.read_bytes())
        self.assertFalse(self.store.ai_settings('other')['has_key'])
        with self.assertRaises(EssayError):self.config(self.sid)

    def test_only_current_teacher_key_used_not_global_environment(self):
        self.config();self.config('other','sk-synthetic-personal-key-two');self.approve();self.approve('other');self.answer(True)
        c=self.store.new_class('other',{'name':'다른 교사 합성 학급'})['id'];s=self.store.student('other',{'class_id':c,'name':'가상 학생'})['id']
        p=self.store.problem('other',{'problem':{'title':'합성 질문','subject':'과학','body':'설명하세요'},'rubrics':[{'label':'개념','max_score':4},{'label':'이유','max_score':6}]})
        a=self.store.assignment('other',{'class_id':c,'problem_id':p['id']})['id'];self.store.save(s,{'assignment_id':a,'body':'합성 답안','submit':True,'expected_version':0})
        with patch.dict(os.environ,{'ESSAY_AI_ENABLED':'1','OPENAI_API_KEY':'sk-never-use-global-key','OPENAI_MODEL':'never-use-global-model'}),patch.object(essay_ai,'send_openai',return_value=self.result()) as transport:
            self.store.ai_propose('t',self.proposal('t',self.assignment,self.sid));self.store.ai_propose('other',self.proposal('other',a,s))
            self.assertEqual([call.kwargs['api_key'] for call in transport.call_args_list],['sk-synthetic-personal-key-one','sk-synthetic-personal-key-two'])
            self.assertTrue(all(call.args[1]=='synthetic-model' for call in transport.call_args_list))

    def test_key_rotation_blank_preservation_and_removal(self):
        self.config();result=self.store.ai_account_save('t',{'revision':1,'api_key':'','model':'synthetic-model','enabled':False});self.assertTrue(result['has_key'])
        with self.assertRaises(EssayError):self.config(revision=0)
        self.config(key='sk-synthetic-replacement-key',revision=2)
        result=self.store.ai_account_save('t',{'revision':3,'model':'synthetic-model','remove_key':True,'enabled':False});self.assertFalse(result['has_key'])
        with self.assertRaises(EssayError):self.store.ai_account_save('t',{'revision':4,'model':'synthetic-model','enabled':True})

    def test_swapped_owner_cipher_never_calls_provider(self):
        self.config();self.config('other','sk-synthetic-key-other-owner');self.answer(True);self.approve()
        with self.store.connection() as db:db.execute("UPDATE essay_ai_accounts SET encrypted_key=(SELECT encrypted_key FROM essay_ai_accounts WHERE owner_id='other') WHERE owner_id='t'")
        with patch.dict(os.environ,{'ESSAY_AI_ENABLED':'1'}),patch.object(essay_ai,'send_openai') as transport:
            with self.assertRaises(EssayError):self.store.ai_propose('t',self.proposal('t',self.assignment,self.sid))
            transport.assert_not_called()

    def test_no_personal_key_means_no_global_fallback_or_automatic_validation(self):
        self.answer(True);self.approve()
        with patch.dict(os.environ,{'ESSAY_AI_ENABLED':'1','OPENAI_API_KEY':'sk-never-use-global-key','OPENAI_MODEL':'synthetic-model'}),patch.object(essay_ai,'send_openai') as transport:
            self.assertFalse(self.store.ai_settings('t')['configured'])
            with self.assertRaises(EssayError):self.store.ai_propose('t',self.proposal('t',self.assignment,self.sid))
            self.config();transport.assert_not_called()

    def test_https_or_localhost_required_for_key_submission_and_student_denied(self):
        self.http('register',{'login':'key-test','name':'교사','password':'synthetic-password'})
        h,_=self.http('login',{'login':'key-test','password':'synthetic-password'});cookie=h.response_headers['Set-Cookie'].split(';')[0]
        body={'revision':0,'api_key':'sk-synthetic-http-test-key','model':'synthetic-model','enabled':False}
        h,_=self.http('ai-account-save',body,cookie=cookie,peer='192.168.0.2');self.assertEqual(h.status,403)
        h,result=self.http('ai-account-save',body,cookie=cookie);self.assertEqual(h.status,200);self.assertNotIn(body['api_key'],json.dumps(result))
        h,_=self.http('login',{'login':self.student['login'],'password':self.student['code']});student_cookie=h.response_headers['Set-Cookie'].split(';')[0]
        h,_=self.http('ai-account-save',body,cookie=student_cookie);self.assertEqual(h.status,403)

    def test_restore_disables_personal_ai_until_teacher_reconfirms(self):
        self.config();backup=self.path.parent/'keys-backup.sqlite3';candidate=self.path.parent/'keys-candidate.sqlite3'
        essay_ops.backup(self.path,backup);essay_ops.restore(backup,candidate)
        from 서버.essay_service import EssayService
        settings=EssayService(candidate).ai_settings('t');self.assertTrue(settings['has_key']);self.assertFalse(settings['account_enabled'])

    def test_initial_setup_key_failure_rolls_back_policy_and_profile(self):
        from 서버.essay_setup import defaults
        doc=defaults();doc['acknowledged']=True
        p={'document':doc,'revision':0,'complete':True,'policy':{'retention':'임시 정책'},'ai_account':{'revision':0,'api_key':'invalid-key','model':'synthetic-model','enabled':False}}
        with self.assertRaises(EssayError):self.store.teacher_setup_save('t',p)
        self.assertEqual(self.store.teacher_setup('t')['revision'],0);self.assertEqual(self.store.teacher_setup('t')['policy'],{})


if __name__=='__main__':unittest.main()
