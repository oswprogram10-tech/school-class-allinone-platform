"""Foundation acceptance checks against isolated real SQLite and HTTP adapters."""
import concurrent.futures
import hashlib
import json
import os
import sqlite3
import time
import unittest
from contextlib import closing
from unittest.mock import patch
import test_essay_workflow as fixture
from 서버 import essay_ai, essay_ops
from 서버.essay_service import EssayService, EssayError, SCHEMA_VERSION


class FoundationTests(unittest.TestCase):
    setUp=fixture.EssayWorkflowTests.setUp
    tearDown=fixture.EssayWorkflowTests.tearDown
    answer=fixture.EssayWorkflowTests.answer
    grade=fixture.EssayWorkflowTests.grade
    http=fixture.EssayWorkflowTests.http

    def grant(self, actions=None, subjects=None, revision=0, **extra):
        with self.store.connection() as db:
            if not db.execute("SELECT 1 FROM essay_credentials WHERE user_id='other'").fetchone():
                self.store.credential(db,'other','shared-teacher','synthetic-password')
        return self.store.grant_save('t',{'class_id':self.class_id,'login':'shared-teacher',
            'actions':actions or ['read'],'subjects':subjects or [],'revision':revision,**extra})

    def policy(self, text='합성 정책'):
        return self.store.policy_save('t',{'document':{**{k:text for k in ['purpose','items','retention','contact','deletion_procedure','backup_retention','consent_procedure','ai_review']},'approved':True,'external_ai_approved':True}})

    def permission(self, sid=None, state='allowed', revision=0):
        record=self.store.processing_permissions('t',self.class_id)
        return self.store.processing_save('t',{'class_id':self.class_id,'student_id':sid or self.sid,'purpose':'external_ai',
             'state':state,'revision':revision,'policy_hash':record['policy_hash'],'evidence':'합성 학교 동의 확인 기록'})

    def test_schema4_upgrade_preserves_records_and_is_idempotent(self):
        self.answer(True);g=self.grade();self.store.publish('t',{'grading_id':g['id']})
        before=essay_ops.inspect(self.path)['records_sha256']
        with self.store.connection() as db:
            for table in ['lesson_auth_sessions','lesson_entry_tokens','lesson_sessions','student_offline_keys',
                          'class_teacher_grants','student_processing_permissions','foundation_migrations']:
                db.execute('DROP TABLE '+table)
            db.execute("UPDATE schema_meta SET value='4' WHERE key='schema_version'")
        reopened=EssayService(self.path)
        self.assertEqual(essay_ops.inspect(self.path)['records_sha256'],before)
        self.assertEqual(essay_ops.inspect(self.path)['schema_version'],SCHEMA_VERSION)
        backups=list((self.path.parent/'backups').glob(f'*before-schema{SCHEMA_VERSION}*'))
        self.assertEqual(len(backups),1)
        with closing(sqlite3.connect(backups[0])) as db:self.assertEqual(db.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0],'4')
        EssayService(self.path);self.assertEqual(len(list((self.path.parent/'backups').glob(f'*before-schema{SCHEMA_VERSION}*'))),1)
        self.assertEqual(reopened.detail(self.sid,self.assignment)['result']['feedback'],'성장했어요')

    def test_subject_and_action_grants_do_not_open_roster_mutations(self):
        self.answer(True);self.grant(['read','grade','export','analyze'],['과학'])
        math=self.store.problem('t',{'problem':{'title':'다른 교과','subject':'수학','body':'계산 이유'},'rubrics':[{'label':'이유','max_score':2}]})
        other_assignment=self.store.assignment('t',{'class_id':self.class_id,'problem_id':math['id']})['id']
        self.assertEqual(len(self.store.classes('other')),1)
        self.assertEqual([a['id'] for a in self.store.assignments('other')],[self.assignment])
        version=self.store.detail(self.sid,self.assignment)['version']['id']
        g=self.store.grade('other',{'answer_version_id':version,'scores':{r['id']:1 for r in self.problem['rubrics']},'confirm':True})
        for operation in [lambda:self.store.publish('other',{'grading_id':g['id']}),
                          lambda:self.store.student('other',{'class_id':self.class_id,'name':'불가'}),
                          lambda:self.store.submissions('other',other_assignment),
                          lambda:self.store.processing_permissions('other',self.class_id)]:
            with self.assertRaises(EssayError):operation()
        self.assertNotIn('다른 교과',self.store.export_csv('other',self.class_id))
        self.assertEqual(len(self.store.statistics('other',self.class_id)['groups']),1)
        self.grant(['read','grade','export','analyze'],['과학'],revision=1,revoked=True)
        self.assertEqual(self.store.classes('other'),[])
        with self.assertRaises(EssayError):self.store.history('other',self.assignment,self.sid)

    def test_read_only_grant_and_direct_http_are_enforced(self):
        self.grant();self.answer(True)
        h,_=self.http('login',{'login':'shared-teacher','password':'synthetic-password'})
        cookie=h.response_headers['Set-Cookie'].split(';')[0]
        h,_=self.http('submissions?assignment_id='+self.assignment,cookie=cookie,method='GET');self.assertEqual(h.status,200)
        for path,data in [('export?class_id='+self.class_id,None),('class-grants?class_id='+self.class_id,None)]:
            h,_=self.http(path,cookie=cookie,method='GET');self.assertEqual(h.status,403)
        version=self.store.detail(self.sid,self.assignment)['version']['id']
        h,_=self.http('grade',{'answer_version_id':version,'scores':{},'confirm':False},cookie);self.assertEqual(h.status,403)
        self.grant(revision=1,revoked=True)
        h,_=self.http('submissions?assignment_id='+self.assignment,cookie=cookie,method='GET');self.assertEqual(h.status,403)

    def test_processing_is_unknown_by_default_and_changes_require_new_evidence(self):
        self.policy()
        self.assertEqual(self.store.processing_permissions('t',self.class_id)['records'],[])
        self.permission()
        self.assertTrue(self.store.processing_permissions('t',self.class_id)['records'][0]['effective'])
        self.policy('확인 정책 변경')
        self.assertFalse(self.store.processing_permissions('t',self.class_id)['records'][0]['effective'])
        with self.assertRaises(EssayError):self.permission(revision=0)
        self.permission(revision=1)
        self.permission(state='withdrawn',revision=2)
        with self.store.connection() as db:self.assertFalse(self.store.processing_allowed(db,self.class_id,self.sid))
        self.permission(revision=3)
        self.store.account('t',{'class_id':self.class_id,'student_id':self.sid,'action':'deactivate'})
        self.assertFalse(self.store.processing_permissions('t',self.class_id)['records'][0]['effective'])
        with self.assertRaises(EssayError):self.store.processing_save('other',{'class_id':self.class_id,'student_id':self.sid,'purpose':'external_ai','state':'allowed'})

    def test_ai_never_includes_unapproved_student_and_rechecks_revocation(self):
        self.answer(True,'허용 답안');second=self.store.student('t',{'class_id':self.class_id,'name':'별도 학생'})['id']
        self.store.save(second,{'assignment_id':self.assignment,'body':'전송하면 안 되는 답안','expected_version':0,'submit':True})
        self.policy();self.permission()
        preview=self.store.ai_preview('t',{'kind':'misconceptions','assignment_id':self.assignment})
        self.assertEqual(len(preview['data']['answers']),1)
        self.assertNotIn('전송하면 안 되는 답안',json.dumps(preview['data'],ensure_ascii=False))
        self.permission(state='withdrawn',revision=1)
        self.store.ai_account_save('t',{'revision':0,'api_key':'sk-synthetic-foundation-test','model':'synthetic-model','enabled':True})
        with patch.dict(os.environ,{'ESSAY_AI_ENABLED':'1'}),patch.object(essay_ai,'send_openai') as transport:
            with self.assertRaises(EssayError):self.store.ai_propose('t',{'kind':'misconceptions','assignment_id':self.assignment,'preview_hash':preview['hash'],'reviewed':True,'request_id':'revoked'})
            transport.assert_not_called()
        with patch.dict(os.environ,{},clear=True):self.assertFalse(self.store.ai_settings('t')['server_allowed'])

    def test_one_time_entry_is_atomic_and_never_stores_raw_token(self):
        lesson=self.store.lesson_open('t',{'class_id':self.class_id,'minutes':30})
        raw=lesson['cards'][0]['token']
        with self.store.connection() as db:
            row=db.execute('SELECT token_hash FROM lesson_entry_tokens').fetchone()[0]
            self.assertEqual(row,hashlib.sha256(raw.encode()).hexdigest());self.assertNotEqual(row,raw)
        def enter(_):
            try:return self.store.lesson_login({'token':raw},'synthetic-peer')[0]
            except EssayError:return None
        with concurrent.futures.ThreadPoolExecutor(5) as pool:tokens=list(pool.map(enter,range(5)))
        token=next(t for t in tokens if t);self.assertEqual(sum(t is not None for t in tokens),1)
        self.assertEqual(self.store.authenticate(token)['id'],self.sid)
        with self.assertRaises(EssayError):self.store.lesson_open('t',{'class_id':self.class_id})
        result=self.store.lesson_close('t',{'id':lesson['id']});self.assertEqual(result['backup'],'saved')
        with self.assertRaises(EssayError):self.store.authenticate(token)
        self.assertEqual(self.store.lesson_close('t',{'id':lesson['id']})['file'],result['file'])
        self.assertEqual(essay_ops.inspect(self.path.parent/'backups'/result['file'])['integrity'],'ok')

    def test_entry_expiry_membership_and_http_transport_are_checked(self):
        lesson=self.store.lesson_open('t',{'class_id':self.class_id,'minutes':5});raw=lesson['cards'][0]['token']
        h,_=self.http('lesson-login',{'token':raw},peer='192.168.1.2');self.assertEqual(h.status,403)
        with self.store.connection() as db:db.execute('UPDATE lesson_sessions SET expires=? WHERE id=?',(time.time()-1,lesson['id']))
        h,_=self.http('lesson-login',{'token':raw});self.assertEqual(h.status,401)
        reopened=self.store.lesson_open('t',{'class_id':self.class_id});raw=reopened['cards'][0]['token']
        self.store.account('t',{'class_id':self.class_id,'student_id':self.sid,'action':'deactivate'})
        with self.assertRaises(EssayError):self.store.lesson_login({'token':raw},'synthetic-peer')

    def test_close_failure_is_visible_retryable_and_restore_invalidates_cards(self):
        lesson=self.store.lesson_open('t',{'class_id':self.class_id})
        with patch.object(self.store,'read_connection',side_effect=OSError('synthetic disk failure')):
            with self.assertRaises(EssayError):self.store.lesson_close('t',{'id':lesson['id']})
        self.assertEqual(self.store.lesson_preflight('t',self.class_id)['lessons'][0]['backup_state'],'failed')
        self.assertEqual(self.store.lesson_close('t',{'id':lesson['id']})['backup'],'saved')
        next_lesson=self.store.lesson_open('t',{'class_id':self.class_id});backup=self.path.parent/'foundation-backup.sqlite3';candidate=self.path.parent/'foundation-restore.sqlite3'
        essay_ops.backup(self.path,backup);essay_ops.restore(backup,candidate)
        with self.assertRaises(EssayError):EssayService(candidate).lesson_login({'token':next_lesson['cards'][0]['token']},'synthetic-peer')

    def test_offline_key_is_owner_scoped_protected_and_survives_restart(self):
        second=self.store.student('t',{'class_id':self.class_id,'name':'다른 학생'})['id']
        key=self.store.offline_key(self.sid)['key']
        self.assertEqual(EssayService(self.path).offline_key(self.sid)['key'],key)
        self.assertNotEqual(self.store.offline_key(second)['key'],key)
        with self.store.connection() as db:self.assertNotIn(key,db.execute('SELECT encrypted_key FROM student_offline_keys WHERE user_id=?',(self.sid,)).fetchone()[0])
        with self.assertRaises(EssayError):self.store.offline_key('t')
        h,_=self.http('login',{'login':self.student['login'],'password':self.student['code']});cookie=h.response_headers['Set-Cookie'].split(';')[0]
        h,_=self.http('offline-key',cookie=cookie,method='GET',peer='192.168.1.2');self.assertEqual(h.status,403)
        h,result=self.http('offline-key?user_id='+second,cookie=cookie,method='GET');self.assertEqual(result['key'],key)

    def test_concurrent_offline_key_creation_keeps_one_decryptable_key(self):
        with concurrent.futures.ThreadPoolExecutor(8) as pool:
            keys=list(pool.map(lambda _:self.store.offline_key(self.sid)['key'],range(8)))
        self.assertEqual(len(set(keys)),1)
        self.assertEqual(EssayService(self.path).offline_key(self.sid)['key'],keys[0])


if __name__=='__main__':unittest.main()
