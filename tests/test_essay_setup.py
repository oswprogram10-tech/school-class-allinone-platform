import copy
import json
import unittest
import test_essay_workflow as fixture
from 서버.essay_service import EssayService,EssayError
from 서버.essay_setup import defaults


class EssaySetupTests(unittest.TestCase):
    setUp=fixture.EssayWorkflowTests.setUp
    tearDown=fixture.EssayWorkflowTests.tearDown
    http=fixture.EssayWorkflowTests.http
    answer=fixture.EssayWorkflowTests.answer

    def payload(self):
        doc=defaults();doc['devices']['phone']=1;doc['acknowledged']=True
        return {'document':doc,'revision':0,'complete':True}

    def test_defaults_and_completion_do_not_certify_test_or_policy(self):
        result=self.store.teacher_setup('t');self.assertFalse(result['completed']);self.assertEqual(result['document']['login_target_seconds'],3)
        result=self.store.teacher_setup_save('t',self.payload())
        self.assertTrue(result['completed']);self.assertEqual(result['document']['device_test']['status'],'not_tested')
        self.assertFalse(result['school_35_device_verified']);self.assertFalse(result['policy'].get('approved',False))
        self.assertEqual(self.store.teacher_setup('other')['revision'],0)

    def test_scope_student_spoofing_and_atomic_policy_preferences(self):
        p=self.payload();p['owner_id']='other';p['policy']={'approved':True}
        with self.assertRaises(EssayError):self.store.teacher_setup_save('t',p)
        self.assertEqual(self.store.teacher_setup('t')['revision'],0)
        p['policy']={**{k:'담당자와 확인한 합성 정책' for k in ['purpose','items','retention','contact','deletion_procedure','backup_retention','consent_procedure','confirmation_note']},'approved':True,'external_ai_approved':False}
        result=self.store.teacher_setup_save('t',p);self.assertTrue(result['policy']['approved'])
        self.assertFalse(result['policy']['external_ai_approved']);self.assertEqual(self.store.teacher_setup('other')['policy'],{})
        for action in [lambda:self.store.teacher_setup(self.sid),lambda:self.store.teacher_setup_save(self.sid,self.payload()),lambda:self.store.login_measurement(self.sid,{'elapsed_ms':1})]:
            with self.assertRaises(EssayError):action()

    def test_draft_resume_revision_and_preservation_after_restart(self):
        self.answer(True,'보존할 답안')
        p=self.payload();p['complete']=False;p['document']['school']='가상 학교'
        self.store.teacher_setup_save('t',p)
        with self.assertRaises(EssayError) as error:self.store.teacher_setup_save('t',p)
        self.assertEqual(error.exception.status,409)
        reopened=EssayService(self.path);self.assertEqual(reopened.teacher_setup('t')['document']['school'],'가상 학교')
        self.assertFalse(reopened.teacher_setup('t')['completed']);self.assertEqual(reopened.detail(self.sid,self.assignment)['version']['body'],'보존할 답안')
        p['revision']=1;p['complete']=True;self.assertTrue(reopened.teacher_setup_save('t',p)['completed'])

    def test_physical_reports_need_date_evidence_and_real_device_count(self):
        for kind in ['device_test','network']:
            p=self.payload();p['document'][kind]['status']='passed'
            with self.assertRaises(EssayError):self.store.teacher_setup_save('t',p)
            p['document'][kind].update(date='2026-01-01',notes='PC Chrome·폰: 화면·입력·접속 확인')
            if kind=='network':
                with self.assertRaises(EssayError):self.store.teacher_setup_save('t',p)
                p['document'][kind]['tested_devices']=2
            result=self.store.teacher_setup_save('t',p);self.assertFalse(result['school_35_device_verified'])
            with self.store.connection() as db:db.execute('DELETE FROM essay_teacher_setup WHERE owner_id=?',('t',))

    def test_personal_target_never_changes_standard_or_measurements(self):
        self.store.login_measurement('t',{'elapsed_ms':6500,'owner_id':'other','school_35_device_verified':True})
        p=self.payload();p['document']['login_target_seconds']=10
        result=self.store.teacher_setup_save('t',p)
        self.assertTrue(result['measurements']['personal_target_met']);self.assertFalse(result['measurements']['standard_three_seconds_met'])
        self.assertEqual(result['standard_target_seconds'],3);self.assertEqual(result['standard_concurrent_students'],35)
        self.assertEqual(self.store.teacher_setup('other')['measurements']['count'],0)
        for value in [True,float('nan'),float('inf'),-1,120001]:
            with self.assertRaises(EssayError):self.store.login_measurement('t',{'elapsed_ms':value})

    def test_validation_and_acknowledgement(self):
        for mutate in [lambda d:d.update(login_target_seconds=True),lambda d:d.update(login_target_seconds=0),lambda d:d.update(login_target_seconds=float('nan')),lambda d:d['devices'].update(phone=-1),lambda d:d['devices'].update(pc=1.5),lambda d:d.update(acknowledged=False),lambda d:d['device_test'].update(date='2099-01-01'),lambda d:d['network'].update(status='certified')]:
            p=self.payload();mutate(p['document'])
            with self.assertRaises(EssayError):self.store.teacher_setup_save('t',p)
        self.assertEqual(self.store.teacher_setup('t')['revision'],0)

    def test_http_cookie_scope_and_cross_site_guard(self):
        _,created=self.http('register',{'login':'setup-test','name':'설정 교사','password':'synthetic-pass-123'})
        h,_=self.http('login',{'login':'setup-test','password':'synthetic-pass-123'})
        cookie=h.response_headers['Set-Cookie'].split(';')[0]
        h,state=self.http('teacher-setup',cookie=cookie,method='GET');self.assertEqual(h.status,200)
        h,_=self.http('teacher-setup-save',{**self.payload(),'owner_id':'t'},cookie=cookie);self.assertEqual(h.status,200)
        self.assertEqual(self.store.teacher_setup('t')['revision'],0)
        h,_=self.http('login-measurement',{'elapsed_ms':2000},cookie=cookie,origin='https://evil.invalid');self.assertEqual(h.status,403)
        h,_=self.http('login',{'login':self.student['login'],'password':self.student['code']});student_cookie=h.response_headers['Set-Cookie'].split(';')[0]
        h,_=self.http('teacher-setup',cookie=student_cookie,method='GET');self.assertEqual(h.status,403)


if __name__=='__main__':unittest.main()
