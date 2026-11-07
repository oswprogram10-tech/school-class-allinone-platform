"""Real SQLite + HTTP handler integration, no network ports or production data."""
import concurrent.futures
import io
import json
from pathlib import Path
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from 서버.essay_service import EssayService, EssayError
from test_classroom_server import Handler, server

ROOT = Path(__file__).resolve().parents[1]


class EssayWorkflowTests(unittest.TestCase):
    def setUp(self):
        (ROOT / 'tests' / 'tmp').mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'tests' / 'tmp')
        self.path = Path(self.temp.name) / 'assessment.sqlite3'
        self.store = EssayService(self.path)
        self.store.create_user('t', 'teacher', '선생님')
        self.store.create_user('other', 'teacher', '다른 교사')
        self.class_id = self.store.new_class('t', {'name':'5학년 1반','grade':'5','section':'1'})['id']
        self.student = self.store.student('t', {'class_id':self.class_id,'name':'학생','number':'1'})
        self.sid = self.student['id']
        self.problem = self.store.problem('t', {'problem':{'title':'증발','subject':'과학','body':'물이 줄어든 이유는?','model_answer':'교사 비공개 정답'},'rubrics':[{'label':'개념','max_score':4},{'label':'설명','max_score':6}]})
        self.assignment = self.store.assignment('t', {'class_id':self.class_id,'problem_id':self.problem['id']})['id']

    def tearDown(self):
        self.temp.cleanup()

    def answer(self, submit=False, body='학생 답안', version=0, actor=None):
        return self.store.save(actor or self.sid, {'assignment_id':self.assignment,'body':body,'expected_version':version,'submit':submit})

    def grade(self, confirm=True):
        version = self.store.detail(self.sid,self.assignment)['version']
        return self.store.grade('t',{'answer_version_id':version['id'],'scores':{r['id']:r['max_score'] for r in self.problem['rubrics']},'feedback':'성장했어요','confirm':confirm})

    def test_AT01_classes_students_and_corrections(self):
        self.assertEqual(len(self.store.classes('t')),1)
        self.assertEqual(len(self.store.classes('other')),0)
        self.store.student('t',{'id':self.sid,'class_id':self.class_id,'name':'정정 이름','number':'2'})
        self.assertEqual(self.store.students('t',self.class_id)[0]['name'],'정정 이름')

    def test_AT02_targeted_assignments_and_membership(self):
        second = self.store.student('t',{'class_id':self.class_id,'name':'둘째'})['id']
        a = self.store.assignment('t',{'class_id':self.class_id,'problem_id':self.problem['id'],'student_id':self.sid})['id']
        self.assertNotIn(a,[r['id'] for r in self.store.assignments(second)])
        with self.assertRaises(EssayError):self.store.detail(second,a)
        self.assertNotIn('model_answer',self.store.detail(self.sid,a)['problem'])

    def test_AT03_draft_restores_after_restart(self):
        self.answer(body='저장한 초안')
        reopened=EssayService(self.path)
        self.assertEqual(reopened.detail(self.sid,self.assignment)['version']['body'],'저장한 초안')

    def test_AT04_duplicate_submit_and_write_after_submit(self):
        first=self.answer(True)
        retry=self.answer(True)
        self.assertEqual(first['version'],retry['version'])
        with self.assertRaises(EssayError):self.answer(True,'바뀐 제출문',1)
        with self.assertRaises(EssayError):self.answer(False,'바뀐 초안',1)
        self.assertIsNotNone(self.store.detail(self.sid,self.assignment)['version']['submitted_at'])

    def test_AT05_roster_includes_nonstarters(self):
        self.store.student('t',{'class_id':self.class_id,'name':'미제출 학생'})
        self.answer(True)
        report=self.store.submissions('t',self.assignment)
        self.assertEqual(len(report['students']),2)
        self.assertEqual(sum(s['submission_status']=='submitted' for s in report['students']),1)

    def test_AT06_scores_are_integers_within_ranges(self):
        self.answer(True)
        self.assertEqual(self.grade()['total_score'],10)
        version=self.store.detail(self.sid,self.assignment)['version']['id']
        for scores in [{}, {self.problem['rubrics'][0]['id']:1.5},{r['id']:100 for r in self.problem['rubrics']}]:
            with self.assertRaises(EssayError):self.store.grade('t',{'answer_version_id':version,'scores':scores,'confirm':True})

    def test_AT07_AT08_publication_and_correction_hide_old_result(self):
        self.answer(True)
        grade=self.grade()
        self.assertIsNone(self.store.detail(self.sid,self.assignment)['result'])
        self.store.publish('t',{'grading_id':grade['id']})
        self.assertEqual(self.store.detail(self.sid,self.assignment)['result']['feedback'],'성장했어요')
        corrected=self.grade(False)
        self.assertIsNone(self.store.detail(self.sid,self.assignment)['result'])
        with self.assertRaises(EssayError):self.store.publish('t',{'grading_id':corrected['id']})
        with self.assertRaises(EssayError):self.store.publish('t',{'grading_id':grade['id']})

    def test_AT09_teacher_and_student_access_is_scoped(self):
        for action in [lambda:self.store.students('other',self.class_id),lambda:self.store.submissions('other',self.assignment),lambda:self.store.export_csv('other',self.class_id)]:
            with self.assertRaises(EssayError):action()
        unrelated=self.store.new_class('other',{'name':'다른 반'})['id']
        stranger=self.store.student('other',{'class_id':unrelated,'name':'타 학급'})['id']
        with self.assertRaises(EssayError):self.answer(actor=stranger)

    def test_AT10_csv_escapes_formulas_and_contains_results(self):
        self.answer(True,body='=HYPERLINK("bad")')
        self.grade()
        exported=self.store.export_csv('t',self.class_id)
        self.assertTrue(exported.startswith('\ufeff'))
        self.assertIn("'=HYPERLINK",exported)
        self.assertIn('성장했어요',exported)

    def test_migration_export_is_explicit_scoped_and_includes_allowlisted_student_work(self):
        self.answer(True, body='이 답안은 이관 파일에 포함되면 안 됩니다.')
        with self.store.connection() as db:
            db.execute('UPDATE assignments SET allow_resubmission=1 WHERE id=?', (self.assignment,))
            db.execute('INSERT OR REPLACE INTO essay_exceptions(assignment_id,student_id,due_at,allow_resubmission) VALUES (?,?,?,?)',
                       (self.assignment, self.sid, None, 1))
        with self.assertRaises(EssayError):
            self.store.export_migration_package('t', {'class_id':self.class_id})
        package=self.store.export_migration_package('t', {'class_id':self.class_id,'confirmed':True})
        self.assertEqual(package['format'],'think-grow-local-migration/v2')
        self.assertEqual(len(package['students']),1)
        self.assertEqual(len(package['problems']),1)
        self.assertEqual(len(package['assignments']),1)
        self.assertTrue(package['assignments'][0]['allow_resubmission'])
        self.assertGreaterEqual(package['record_count'],2)
        self.assertIn('answers',package['records'])
        self.assertIn('answer_versions',package['records'])
        self.assertEqual(package['records']['assignment_resubmission_policies'][0]['allow_resubmission'], True)
        self.assertEqual(package['records']['essay_exceptions'][0]['allow_resubmission'], 1)
        self.assertEqual(package['records']['answer_versions'][0]['body'],'이 답안은 이관 파일에 포함되면 안 됩니다.')
        self.assertIsInstance(package['game_packages'],list)
        module_root=Path(__file__).resolve().parents[1]/'서버'/'installed_modules'
        if module_root.is_dir() and any(module_root.iterdir()):
            self.assertTrue(package['game_packages'])
            self.assertTrue(all({'source_id','title','version','runtime_type','package_base64'}==set(row) for row in package['game_packages']))
        self.assertTrue(package['excluded']['accounts_credentials_sessions_recovery_codes'])
        serialized=json.dumps(package,ensure_ascii=False)
        self.assertIn('이 답안은 이관 파일에 포함되면 안 됩니다.',serialized)
        self.assertNotIn('secret_hash',serialized)
        self.assertNotIn('api_key',serialized)

    def test_migration_export_rejects_other_teachers_class(self):
        other_class=self.store.new_class('other',{'name':'다른 반'})['id']
        with self.assertRaises(EssayError):
            self.store.export_migration_package('t',{'class_id':other_class,'confirmed':True})

    def test_AT11_conflict_is_recoverable_and_preserves_first_save(self):
        self.answer(body='먼저 저장')
        with self.assertRaises(EssayError) as error:self.answer(body='오래된 창')
        self.assertEqual(error.exception.status,409)
        self.assertEqual(self.store.detail(self.sid,self.assignment)['version']['body'],'먼저 저장')

    def test_AT12_35_parallel_service_submissions(self):
        students=[self.store.student('t',{'class_id':self.class_id,'name':f'동시 학생 {i}'})['id'] for i in range(35)]
        def submit(sid):return self.answer(True,actor=sid)
        with concurrent.futures.ThreadPoolExecutor(max_workers=35) as pool:
            results=list(pool.map(submit,students))
        self.assertEqual(len(results),35)
        self.assertEqual(sum(s['submission_status']=='submitted' for s in self.store.submissions('t',self.assignment)['students']),35)

    def test_draft_retry_receipt_and_backup_restore(self):
        payload={'assignment_id':self.assignment,'body':'정확한 초안\n','expected_version':0,'request_id':'retry-1','submit':False}
        first=self.store.save(self.sid,payload)
        self.assertEqual(first,self.store.save(self.sid,payload))
        self.assertEqual(self.store.detail(self.sid,self.assignment)['version']['body'],'정확한 초안\n')
        backup=self.store.daily_backup()
        # The live store runs in WAL mode; a backup must still be one self-contained file.
        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(Path(backup).absolute().as_uri()+'?mode=ro',uri=True)) as db:
            self.assertEqual(db.execute('PRAGMA journal_mode').fetchone()[0],'delete')
        self.assertFalse(Path(str(backup)+'-wal').exists())
        restored=EssayService(backup)
        self.assertEqual(restored.detail(self.sid,self.assignment)['version']['body'],'정확한 초안\n')

    def test_level_and_feedback_modes_do_not_invent_scores(self):
        for mode in ['level','feedback']:
            p=self.store.problem('t',{'problem':{'title':'수준 평가','subject':'국어','body':'답을 쓰세요','evaluation_mode':mode},'rubrics':[{'label':'표현','max_score':0}]})
            a=self.store.assignment('t',{'class_id':self.class_id,'problem_id':p['id']})['id']
            self.store.save(self.sid,{'assignment_id':a,'body':'답안','submit':True,'expected_version':0})
            v=self.store.detail(self.sid,a)['version']['id']
            g=self.store.grade('t',{'answer_version_id':v,'confirm':True,'level':'잘함','feedback':'더 생각해 보세요.'})
            self.store.publish('t',{'grading_id':g['id']})
            result=self.store.detail(self.sid,a)['result']
            self.assertIsNone(result['total_score'])
            self.assertEqual(result['level'],'잘함' if mode=='level' else None)

    def test_problem_edit_preserves_distributed_rubric_and_answer_versions(self):
        self.answer(True)
        self.store.problem('t',{'problem':{'id':self.problem['id'],'title':'새 문제','subject':'과학','body':'수정한 질문'},'rubrics':[{'label':'새 기준','max_score':20}]})
        self.assertEqual(self.store.detail(self.sid,self.assignment)['problem']['rubrics'][0]['max_score'],4)
        self.store.exception('t',{'assignment_id':self.assignment,'student_id':self.sid,'allow_resubmission':True})
        self.answer(True,'수정 답안',1)
        history=self.store.detail(self.sid,self.assignment)['history']
        self.assertEqual([v['body'] for v in history],['학생 답안','수정 답안'])

    def test_deadline_and_student_extension(self):
        a=self.store.assignment('t',{'class_id':self.class_id,'problem_id':self.problem['id'],'due_at':'2000-01-01T00:00:00+00:00'})['id']
        self.assignment=a
        with self.assertRaises(EssayError):self.answer(True)
        self.store.exception('t',{'assignment_id':a,'student_id':self.sid,'due_at':'2099-01-01T00:00:00+00:00'})
        self.answer(True)

    def http(self, path, data=None, cookie=None, method='POST', origin=None, peer='127.0.0.1'):
        h=Handler('/api/essay/'+path,data,None,method,peer,origin,None)
        if cookie:h.headers['Cookie']=cookie
        with patch.object(server.essay_api,'_store',self.store):getattr(h,'do_'+method)()
        return h,json.loads(h.wfile.getvalue())

    def test_http_identity_cookie_cannot_be_replaced_by_payload(self):
        h,_=self.http('login',{'login':self.student['login'],'password':self.student['code']})
        self.assertEqual(h.status,200)
        cookie=h.response_headers['Set-Cookie'].split(';')[0]
        self.assertIn('HttpOnly',h.response_headers['Set-Cookie'])
        h,_=self.http('answer',{'assignment_id':self.assignment,'student_id':'somebody-else','body':'내 답','expected_version':0,'submit':True},cookie)
        self.assertEqual(h.status,200)
        self.assertEqual(self.store.detail(self.sid,self.assignment)['version']['body'],'내 답')
        h,_=self.http('class',{'name':'권한 위조'},cookie)
        self.assertEqual(h.status,403)
        h,_=self.http('answer',{},cookie,origin='https://evil.invalid')
        self.assertEqual(h.status,403)

    def test_http_teacher_account_and_persistence_do_not_depend_on_legacy_session(self):
        h,_=self.http('register',{'login':'teacher-test','name':'교사','password':'long-password-123'})
        self.assertEqual(h.status,201)
        h,_=self.http('login',{'login':'teacher-test','password':'long-password-123'})
        cookie=h.response_headers['Set-Cookie'].split(';')[0]
        h,_=self.http('class',{'name':'독립 학급'},cookie)
        self.assertEqual(h.status,200)
        h,_=self.http('register',{'login':'remote','name':'교사','password':'long-password-123'},peer='192.168.0.10')
        self.assertEqual(h.status,403)


if __name__=='__main__':unittest.main()
