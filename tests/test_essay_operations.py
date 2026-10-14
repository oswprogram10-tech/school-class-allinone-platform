import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import test_essay_workflow as fixture
from test_classroom_server import Handler
from 서버 import classroom_tls,essay_ops


class EssayOperationTests(unittest.TestCase):
    setUp=fixture.EssayWorkflowTests.setUp
    tearDown=fixture.EssayWorkflowTests.tearDown
    answer=fixture.EssayWorkflowTests.answer

    def test_backup_restore_candidate_preserves_records_and_revokes_sessions(self):
        self.answer(True)
        token,_=self.store.login({'login':self.student['login'],'password':self.student['code']})
        before=essay_ops.inspect(self.path)
        backup=self.path.parent/'manual.sqlite3';restored=self.path.parent/'candidate.sqlite3'
        essay_ops.backup(self.path,backup);result=essay_ops.restore(backup,restored)
        self.assertTrue(result['sessions_revoked']);self.assertEqual(result['records_sha256'],before['records_sha256'])
        self.assertEqual(essay_ops.inspect(self.path)['records_sha256'],before['records_sha256'])
        self.assertEqual(self.store.authenticate(token)['id'],self.sid)
        with self.assertRaises(ValueError):essay_ops.backup(self.path,backup)
        with self.assertRaises(ValueError):essay_ops.restore(backup,self.path)

    def test_backup_digest_covers_per_criterion_scores_not_only_totals(self):
        self.answer(True)
        version=self.store.detail(self.sid,self.assignment)['version']['id']
        self.store.grade('t',{'answer_version_id':version,'scores':{r['id']:1 for r in self.problem['rubrics']},'feedback':'합성 평가','confirm':True})
        before=essay_ops.inspect(self.path)['records_sha256']
        with self.store.connection() as db:db.execute('UPDATE grading_scores SET score=0 WHERE rubric_id=?',(self.problem['rubrics'][0]['id'],))
        self.assertNotEqual(essay_ops.inspect(self.path)['records_sha256'],before)

    def test_tls_must_have_both_files_and_must_not_disable_client_verification(self):
        with patch.dict(os.environ,{'CLASSROOM_TLS_CERT':'','CLASSROOM_TLS_KEY':''},clear=False):
            self.assertFalse(classroom_tls.enabled())
        with patch.dict(os.environ,{'CLASSROOM_TLS_CERT':'missing.pem','CLASSROOM_TLS_KEY':''}):
            with self.assertRaises(ValueError):classroom_tls.server_context()
        with patch.dict(os.environ,{'CLASSROOM_TLS_CERT':'missing.pem','CLASSROOM_TLS_KEY':'missing.key','CLASSROOM_TLS_CA':''}):
            context=classroom_tls.client_context();self.assertTrue(context.check_hostname)
            self.assertNotEqual(context.verify_mode,0)
            with self.assertRaises(OSError):classroom_tls.server_context()

    def test_https_origin_is_required_and_session_cookie_is_secure(self):
        h=Handler('/교사용_프로그램/',{},None,'GET','127.0.0.1','https://localhost:8000',None)
        with patch.object(classroom_tls,'secure_request',return_value=True):
            self.assertTrue(h.same_origin());self.assertTrue(h.local_teacher());h.set_session('teacher')
            self.assertIn('; Secure',h.response_headers['Set-Cookie'])
            h.headers['Origin']='http://localhost:8000';self.assertFalse(h.same_origin())


if __name__=='__main__':unittest.main()
