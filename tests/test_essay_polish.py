import json
import sqlite3
import unittest
import test_essay_workflow as fixture
from 서버.essay_service import EssayError, EssayService, SCHEMA_VERSION

# Reuse setup helpers but do not duplicate the inherited baseline test suite.
class EssayPolishTests(unittest.TestCase):
    setUp=fixture.EssayWorkflowTests.setUp
    tearDown=fixture.EssayWorkflowTests.tearDown
    answer=fixture.EssayWorkflowTests.answer
    grade=fixture.EssayWorkflowTests.grade

    def test_draft_restores_and_is_private(self):
        data={'problem':{'title':'작성 중 초안','body':''},'rubrics':[]}
        self.store.draft('t',{'key':'new','document':data})
        self.assertEqual(self.store.drafts('t')[0]['document'],data)
        self.assertEqual(self.store.drafts('other'),[])
        with self.assertRaises(EssayError):self.store.drafts(self.sid)

    def test_private_memo_hidden_hint_and_character_limit(self):
        p=self.store.problem('t',{'problem':{'title':'비공개 시험','subject':'과학','body':'질문','hint':'비공개 힌트','show_hint':False,'teacher_memo':'교사 메모','char_limit':3},'rubrics':[{'label':'요소','max_score':4,'level_guide':{'0':'없음','4':'도달'}}]})
        a=self.store.assignment('t',{'class_id':self.class_id,'problem_id':p['id']})['id']
        detail=self.store.detail(self.sid,a)
        self.assertNotIn('teacher_memo',detail['problem'])
        self.assertEqual(detail['problem']['hint'],'')
        with self.assertRaises(EssayError):self.store.save(self.sid,{'assignment_id':a,'body':'네 글자','expected_version':0})

    def test_bundle_order_draft_visibility_and_group_lifecycle(self):
        second=self.store.problem('t',{'problem':{'title':'두번째','subject':'과학','body':'질문'},'rubrics':[{'label':'기준','max_score':5}]})
        b=self.store.bundle('t',{'title':'과제 묶음','class_id':self.class_id,'problem_ids':[self.problem['id'],second['id']],'draft':True})
        self.assertEqual(len(self.store.assignments(self.sid)),1)
        items=[a for a in self.store.assignments('t') if a.get('bundle',{}).get('id')==b['id']]
        first=next(a for a in items if a['bundle']['position']==0)
        self.store.assignment_state('t',{'assignment_id':first['id'],'state':'published'})
        navigation=self.store.detail(self.sid,first['id'])['navigation']
        self.assertEqual(len(navigation),2)
        self.assertEqual(navigation[0]['assignment_id'],first['id'])
        self.store.assignment_state('t',{'assignment_id':first['id'],'state':'ended'})
        with self.assertRaises(EssayError):self.store.save(self.sid,{'assignment_id':first['id'],'body':'종료 후','expected_version':0})

    def test_deadline_extension_preserves_resubmission_permission(self):
        self.answer(True)
        self.store.exception('t',{'assignment_id':self.assignment,'student_id':self.sid,'allow_resubmission':True})
        self.store.exception('t',{'assignment_id':self.assignment,'student_id':self.sid,'due_at':'2099-01-01T00:00:00Z'})
        self.assertTrue(self.store.detail(self.sid,self.assignment)['assignment']['allow_resubmission'])
        self.answer(True,'두 번째 답안',1)

    def test_history_and_csv_include_public_feedback_and_rubric_names(self):
        self.answer(True);g=self.grade();self.store.publish('t',{'grading_id':g['id']})
        self.assertEqual(self.store.detail(self.sid,self.assignment)['history'][0]['result']['feedback'],'성장했어요')
        self.assertEqual(len(self.store.history('t',self.assignment,self.sid)),1)
        with self.assertRaises(EssayError):self.store.history('other',self.assignment,self.sid)
        self.assertIn('개념',self.store.export_csv('t',self.class_id))

    def test_student_code_rotation_and_teacher_password_revoke_sessions(self):
        token,_=self.store.login({'login':self.student['login'],'password':self.student['code']})
        result=self.store.account('t',{'action':'reissue','student_id':self.sid,'class_id':self.class_id})
        with self.assertRaises(EssayError):self.store.authenticate(token)
        with self.assertRaises(EssayError):self.store.login({'login':self.student['login'],'password':self.student['code']})
        self.store.login({'login':result['login'],'password':result['code']})
        with self.assertRaises(EssayError):self.store.account('other',{'action':'reissue','student_id':self.sid,'class_id':self.class_id})

    def test_closed_assignment_can_still_be_graded(self):
        self.answer(True)
        self.store.assignment_state('t',{'assignment_id':self.assignment,'state':'closed'})
        self.assertEqual(self.grade()['total_score'],10)

    def test_closed_assignment_deadline_extension_reopens_only_target_student(self):
        self.store.assignment_state('t',{'assignment_id':self.assignment,'state':'closed'})
        self.assertFalse(self.store.detail(self.sid,self.assignment)['assignment']['deadline_extended'])
        with self.assertRaises(EssayError):self.answer(False)
        self.store.exception('t',{'assignment_id':self.assignment,'student_id':self.sid,'due_at':'2099-01-01T00:00:00Z'})
        self.assertTrue(self.store.detail(self.sid,self.assignment)['assignment']['deadline_extended'])
        self.answer(True)

    def test_teacher_recovery_rotates_key_and_revokes_session(self):
        registered=self.store.register_teacher({'login':'recover-teacher','name':'복구 교사','password':'initial-password-123'})
        token,_=self.store.login({'login':'recover-teacher','password':'initial-password-123'})
        recovered=self.store.recover({'login':'recover-teacher','recovery_code':registered['recovery_code'],'new_password':'changed-password-123'})
        with self.assertRaises(EssayError):self.store.authenticate(token)
        with self.assertRaises(EssayError):self.store.recover({'login':'recover-teacher','recovery_code':registered['recovery_code'],'new_password':'changed-password-456'})
        self.store.login({'login':'recover-teacher','password':'changed-password-123'})
        self.assertNotEqual(recovered['recovery_code'],registered['recovery_code'])

    def test_version_two_additive_upgrade_preserves_all_existing_records_and_backup(self):
        self.answer(True);g=self.grade();self.store.publish('t',{'grading_id':g['id']})
        # Only this test's disposable database is reduced to the previous schema.
        with self.store.connection() as db:
            for table in ['essay_problem_drafts','essay_bundle_items','essay_bundles','essay_recovery']:
                db.execute('DROP TABLE '+table)
            for column in ['show_hint','teacher_memo','char_limit']:
                db.execute('ALTER TABLE problems DROP COLUMN '+column)
            snapshot=json.loads(db.execute('SELECT data FROM essay_snapshots WHERE assignment_id=?',(self.assignment,)).fetchone()['data'])
            for key in ['show_hint','teacher_memo','char_limit']:snapshot.pop(key,None)
            db.execute('UPDATE essay_snapshots SET data=? WHERE assignment_id=?',(json.dumps(snapshot),self.assignment))
            db.execute("UPDATE schema_meta SET value='2' WHERE key='schema_version'")
            tables=[r['name'] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT IN ('schema_meta','problems')")]
            before={table:[tuple(r) for r in db.execute('SELECT * FROM '+table+' ORDER BY rowid')] for table in tables}
            columns=[r['name'] for r in db.execute('PRAGMA table_info(problems)')]
            old_problems=[tuple(r) for r in db.execute('SELECT '+','.join(columns)+' FROM problems ORDER BY rowid')]
        self.store=EssayService(self.path)
        with self.store.connection() as db:
            self.assertEqual(db.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()['value'], str(SCHEMA_VERSION))
            for table,rows in before.items():self.assertEqual([tuple(r) for r in db.execute('SELECT * FROM '+table+' ORDER BY rowid')],rows,table)
            self.assertEqual([tuple(r) for r in db.execute('SELECT '+','.join(columns)+' FROM problems ORDER BY rowid')],old_problems)
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0],'ok')
        detail=self.store.detail(self.sid,self.assignment)
        self.assertEqual(detail['version']['body'],'학생 답안')
        self.assertEqual(detail['result']['feedback'],'성장했어요')
        backups=list(self.path.parent.joinpath('backups').glob('*.sqlite3'));self.assertEqual(len(backups),1)
        backup=sqlite3.connect(backups[0])
        try:
            self.assertEqual(backup.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0],'2')
            self.assertEqual(backup.execute('SELECT body FROM answer_versions').fetchone()[0],'학생 답안')
            self.assertEqual(backup.execute('PRAGMA integrity_check').fetchone()[0],'ok')
        finally:backup.close()
