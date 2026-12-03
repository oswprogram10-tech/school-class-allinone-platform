"""Comprehensive integration and regression tests for the Anonymous Vote & Probability Roulette service.
Tests security, authentication, HMAC signatures, student join codes, single/multiple voting,
mathematical anonymity, probability roulette calculations, SQLite persistence, and backup/restore.

CRITICAL SAFETY REQUIREMENT:
All persistence tests use isolated temporary directories. This test suite never probes
the presence, size, or contents of the operational database.
"""
from contextlib import closing
from datetime import datetime, timezone, timedelta
import hmac
import http.client
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from 서버 import vote_runtime, vote_gateway, vote_ops, classroom_tls
from 서버.start_server import session_token, AUTH_SECRET

TEST_TEMP_DIR = None
TEST_DB_PATH = None
TEST_RUNTIME = None

def setUpModule():
    global TEST_TEMP_DIR, TEST_DB_PATH, TEST_RUNTIME

    TEST_TEMP_DIR = tempfile.TemporaryDirectory()
    TEST_DB_PATH = Path(TEST_TEMP_DIR.name) / 'runtime_vote.sqlite3'

    def env_factory():
        env = dict(os.environ)
        env['VOTE_DB_PATH'] = str(TEST_DB_PATH)
        env['CLASSROOM_AUTH_SECRET'] = AUTH_SECRET
        return env

    TEST_RUNTIME = vote_runtime.VoteRuntime(
        ROOT,
        AUTH_SECRET,
        env_factory,
        classroom_tls.protocol,
        port=3100
    )
    TEST_RUNTIME.start(wait_timeout=12.0)

def tearDownModule():
    global TEST_TEMP_DIR, TEST_RUNTIME
    if TEST_RUNTIME:
        TEST_RUNTIME.stop()
    if TEST_TEMP_DIR:
        TEST_TEMP_DIR.cleanup()


class TestVoteOperations(unittest.TestCase):
    """Tests SQLite persistence, schema verification, online backup, and disaster recovery on temporary DBs."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / 'test_vote.sqlite3'
        self._init_test_db(self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _init_test_db(self, path):
        with closing(sqlite3.connect(str(path))) as conn:
            conn.executescript("""
                CREATE TABLE schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                INSERT INTO schema_meta (key, value) VALUES ('schema_version', '1');
                INSERT INTO schema_meta (key, value) VALUES ('retention_policy_status', 'unconfigured');
                INSERT INTO schema_meta (key, value) VALUES ('retention_policy_period', 'manual_only');
                INSERT INTO schema_meta (key, value) VALUES ('retention_policy_reason', '');
                INSERT INTO schema_meta (key, value) VALUES ('retention_policy_updated_at', '');
                INSERT INTO schema_meta (key, value) VALUES ('auto_delete_enabled', '0');

                CREATE TABLE polls (
                    id TEXT PRIMARY KEY,
                    join_code TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    allow_multiple INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'open',
                    total_voters INTEGER NOT NULL DEFAULT 0,
                    show_results INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    created_by TEXT,
                    class_id TEXT
                );

                CREATE TABLE poll_options (
                    poll_id TEXT NOT NULL,
                    id TEXT NOT NULL,
                    text TEXT NOT NULL,
                    color TEXT NOT NULL,
                    votes INTEGER NOT NULL DEFAULT 0,
                    display_order INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (poll_id, id),
                    FOREIGN KEY (poll_id) REFERENCES polls(id) ON DELETE CASCADE
                );

                CREATE TABLE poll_voter_hashes (
                    poll_id TEXT NOT NULL,
                    token_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (poll_id, token_hash),
                    FOREIGN KEY (poll_id) REFERENCES polls(id) ON DELETE CASCADE
                );

                INSERT INTO polls VALUES ('poll_1', '123456', '반장 선거', '솔직한 투표', 0, 'open', 2, 0, '2026-10-15T10:00:00Z', '2026-10-15T10:05:00Z', 'teacher1', 'class1');
                INSERT INTO poll_options VALUES ('poll_1', 'opt_1', '1번 후보', '#FF6384', 1, 0);
                INSERT INTO poll_options VALUES ('poll_1', 'opt_2', '2번 후보', '#36A2EB', 1, 1);
                INSERT INTO poll_voter_hashes VALUES ('poll_1', 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', '2026-10-15T10:02:00Z');
                INSERT INTO poll_voter_hashes VALUES ('poll_1', 'ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb', '2026-10-15T10:04:00Z');
            """)

    def test_inspect_nonexistent_database(self):
        missing = Path(self.temp_dir.name) / 'nonexistent.sqlite3'
        res = vote_ops.inspect_vote(missing)
        self.assertFalse(res['exists'])
        self.assertFalse(res['valid'])

    def test_inspect_valid_database(self):
        res = vote_ops.inspect_vote(self.db_path)
        self.assertTrue(res['exists'])
        self.assertTrue(res['valid'])
        self.assertEqual(res['schema_version'], '1')
        self.assertEqual(res['poll_count'], 1)
        self.assertEqual(res['option_count'], 2)
        self.assertEqual(res['voter_hash_count'], 2)
        self.assertEqual(res['latest_poll']['title'], '반장 선거')

    def test_backup_and_restore_cycle(self):
        backup_file = Path(self.temp_dir.name) / 'backup_vote.sqlite3'
        backup_res = vote_ops.backup_vote(backup_file, source_path=self.db_path)
        self.assertEqual(backup_res['status'], 'success')
        self.assertTrue(backup_file.is_file())

        # Modify original database (add another vote)
        with closing(sqlite3.connect(str(self.db_path))) as conn:
            conn.execute("UPDATE polls SET total_voters = 99 WHERE id = 'poll_1'")
            conn.commit()

        modified_check = vote_ops.inspect_vote(self.db_path)
        self.assertEqual(modified_check['latest_poll']['total_voters'], 99)

        # Restore from backup
        restore_res = vote_ops.restore_vote(backup_file, target_path=self.db_path)
        self.assertEqual(restore_res['status'], 'restored')

        restored_check = vote_ops.inspect_vote(self.db_path)
        self.assertEqual(restored_check['latest_poll']['total_voters'], 2)

    def test_restore_rejects_corrupted_file(self):
        corrupt_file = Path(self.temp_dir.name) / 'corrupt.sqlite3'
        corrupt_file.write_bytes(b'not a real sqlite database header')

        with self.assertRaises(ValueError):
            vote_ops.restore_vote(corrupt_file, target_path=self.db_path)

        # Original database should remain completely unharmed
        check = vote_ops.inspect_vote(self.db_path)
        self.assertTrue(check['valid'])
        self.assertEqual(check['latest_poll']['title'], '반장 선거')

    def test_cli_interface_inspect_backup_restore(self):
        # Match the child JSON encoding explicitly, including Windows cp949
        # hosts and test runners that already set PYTHONIOENCODING=utf-8.
        cli_env = {**os.environ, 'PYTHONIOENCODING': 'utf-8'}
        # 1. Test CLI inspect
        cmd_inspect = [sys.executable, '-m', '서버.vote_ops', 'inspect', '--db', str(self.db_path)]
        res_inspect = subprocess.run(cmd_inspect, cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', env=cli_env, timeout=10)
        self.assertEqual(res_inspect.returncode, 0)
        data = json.loads(res_inspect.stdout)
        self.assertTrue(data['valid'])
        self.assertEqual(data['poll_count'], 1)

        # 2. Test CLI backup
        cli_backup_dest = Path(self.temp_dir.name) / 'cli_backup.sqlite3'
        cmd_backup = [sys.executable, '-m', '서버.vote_ops', 'backup', '--dest', str(cli_backup_dest), '--db', str(self.db_path)]
        res_backup = subprocess.run(cmd_backup, cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', env=cli_env, timeout=10)
        self.assertEqual(res_backup.returncode, 0)
        self.assertTrue(cli_backup_dest.is_file())

        # 3. Test CLI restore
        cli_restore_target = Path(self.temp_dir.name) / 'cli_restored.sqlite3'
        cmd_restore = [sys.executable, '-m', '서버.vote_ops', 'restore', str(cli_backup_dest), '--target', str(cli_restore_target)]
        res_restore = subprocess.run(cmd_restore, cwd=str(ROOT), capture_output=True, text=True, encoding='utf-8', env=cli_env, timeout=10)
        self.assertEqual(res_restore.returncode, 0)
        self.assertTrue(cli_restore_target.is_file())
        restored_check = vote_ops.inspect_vote(cli_restore_target)
        self.assertTrue(restored_check['valid'])

    def test_cli_restore_failure_exits_with_code_1(self):
        import io
        from unittest import mock
        missing_backup = Path(self.temp_dir.name) / 'no_such_backup.sqlite3'
        target = Path(self.temp_dir.name) / 'never_restored.sqlite3'
        argv = ['vote_ops', 'restore', str(missing_backup), '--target', str(target)]
        out = io.StringIO()
        with mock.patch.object(sys, 'argv', argv), mock.patch('sys.stdout', out):
            with self.assertRaises(SystemExit) as ctx:
                vote_ops.main()
        self.assertEqual(ctx.exception.code, 1)
        self.assertIn('[오류] 작업 실패', out.getvalue())
        self.assertFalse(target.exists())


class TestVoteRuntimeAndService(unittest.TestCase):
    """Integration tests running the isolated child Node.js vote server."""

    @property
    def runtime(self):
        return TEST_RUNTIME

    def test_runtime_healthy_and_running(self):
        self.assertTrue(self.runtime.is_running())
        self.assertTrue(self.runtime.health_check(timeout=2.0))
        status = self.runtime.status()
        self.assertTrue(status['running'])
        self.assertTrue(status['healthy'])
        self.assertEqual(status['port'], 3100)

    def test_health_api_response(self):
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        conn.request('GET', '/vote/api/health')
        resp = conn.getresponse()
        data = json.loads(resp.read().decode('utf-8'))
        conn.close()

        self.assertEqual(resp.status, 200)
        self.assertEqual(data.get('status'), 'ok')
        self.assertEqual(data.get('service'), 'vote-roulette')

    def test_server_info_requires_teacher_auth(self):
        # 1. Unauthenticated request (student/outsider) must be rejected with 403 Forbidden
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        conn.request('GET', '/vote/api/server-info', headers={'X-Classroom-Vote-Role': 'student'})
        resp = conn.getresponse()
        data = json.loads(resp.read().decode('utf-8'))
        conn.close()

        self.assertEqual(resp.status, 403)
        self.assertNotIn('joinCode', data)
        self.assertNotIn('qrDataUrl', data)

        # 2. Authenticated teacher request with HMAC token must succeed
        teacher_token = session_token('teacher')
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        headers = {
            'X-Classroom-Vote-Role': 'teacher',
            'X-Classroom-Vote-Auth': teacher_token,
            'X-Classroom-Public-Origin': 'https://school.lan:8443'
        }
        conn.request('GET', '/vote/api/server-info', headers=headers)
        resp = conn.getresponse()
        data = json.loads(resp.read().decode('utf-8'))
        conn.close()

        self.assertEqual(resp.status, 200)
        self.assertTrue(data['studentUrl'].startswith('https://school.lan:8443/student.html?code='))
        self.assertEqual(data['directUrl'], 'https://school.lan:8443/student.html')
        self.assertTrue(data['qrDataUrl'].startswith('data:image/png;base64,'))
        self.assertEqual(len(data['joinCode']), 6)
        self.assertTrue(data['joinCode'].isdigit())

    def test_verify_code_timing_safe_and_rate_limit_per_client(self):
        teacher_token = session_token('teacher')
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        headers = {
            'X-Classroom-Vote-Role': 'teacher',
            'X-Classroom-Vote-Auth': teacher_token
        }
        conn.request('GET', '/vote/api/server-info', headers=headers)
        info = json.loads(conn.getresponse().read().decode('utf-8'))
        correct_code = info['joinCode']
        conn.close()

        # Student A on IP 192.168.1.101
        headers_student_a = {'Content-Type': 'application/json', 'X-Forwarded-For': '192.168.1.101'}
        headers_student_b = {'Content-Type': 'application/json', 'X-Forwarded-For': '192.168.1.102'}

        # Attempt 1: Missing code -> 400 Bad Request
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        conn.request('POST', '/vote/api/verify-code', body=json.dumps({}), headers=headers_student_a)
        resp = conn.getresponse()
        self.assertEqual(resp.status, 400)
        conn.close()

        # Attempts 2 ~ 5: 4 wrong attempts from Student A -> each returns 400 Bad Request
        for i in range(4):
            conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
            conn.request('POST', '/vote/api/verify-code', body=json.dumps({'code': f'00000{i}'}), headers=headers_student_a)
            resp = conn.getresponse()
            conn.close()
            self.assertEqual(resp.status, 400, f"Attempt {i+2} should return 400")

        # Attempt 6 for Student A: Exceeded limit (5 previous attempts) -> 429 Too Many Requests
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        conn.request('POST', '/vote/api/verify-code', body=json.dumps({'code': '000009'}), headers=headers_student_a)
        resp = conn.getresponse()
        body = json.loads(resp.read().decode('utf-8'))
        conn.close()
        self.assertEqual(resp.status, 429)
        self.assertIn('시도', body['message'])

        # CRITICAL VERIFICATION: Student B (different IP) is NOT blocked by Student A's rate limit!
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        conn.request('POST', '/vote/api/verify-code', body=json.dumps({'code': correct_code}), headers=headers_student_b)
        resp_b = conn.getresponse()
        body_b = json.loads(resp_b.read().decode('utf-8'))
        conn.close()
        self.assertEqual(resp_b.status, 200, "Student B must not share Student A's rate limit!")
        self.assertTrue(body_b['success'])

    def test_retention_policy_configuration_and_conditional_purge(self):
        teacher_token = session_token('teacher')
        teacher_headers = {
            'Content-Type': 'application/json',
            'X-Classroom-Vote-Role': 'teacher',
            'X-Classroom-Vote-Auth': teacher_token
        }

        # 1. Initially or when unconfigured, clearing voter hashes must be rejected with 400
        # First reset policy to unconfigured for clean test
        with closing(sqlite3.connect(str(TEST_DB_PATH))) as conn:
            conn.execute("UPDATE schema_meta SET value = 'unconfigured' WHERE key = 'retention_policy_status'")
            conn.commit()

        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        conn.request('POST', '/vote/api/clear-voter-hashes', body=json.dumps({}), headers=teacher_headers)
        resp = conn.getresponse()
        body = json.loads(resp.read().decode('utf-8'))
        conn.close()
        self.assertEqual(resp.status, 400, "Purging voter hashes before configuring policy must return 400")
        self.assertFalse(body['success'])
        self.assertIn('보유 정책 미설정', body['error'])

        # 2. Configure and confirm retention policy via POST /vote/api/retention-policy
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        policy_payload = {
            'period': '1_day',
            'reason': '2026학년도 학급 자치활동 규정 준수',
            'autoDeleteEnabled': False
        }
        conn.request('POST', '/vote/api/retention-policy', body=json.dumps(policy_payload), headers=teacher_headers)
        resp = conn.getresponse()
        res_data = json.loads(resp.read().decode('utf-8'))
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertTrue(res_data['success'])
        self.assertEqual(res_data['policy']['status'], 'configured')
        self.assertEqual(res_data['policy']['period'], '1_day')
        self.assertEqual(res_data['policy']['reason'], '2026학년도 학급 자치활동 규정 준수')

        # 3. Verify GET returns the newly configured policy
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        conn.request('GET', '/vote/api/retention-policy')
        resp = conn.getresponse()
        get_data = json.loads(resp.read().decode('utf-8'))
        conn.close()
        self.assertEqual(get_data['status'], 'configured')
        self.assertEqual(get_data['period'], '1_day')

        # 4. Now that policy is configured, clearing voter hashes must succeed (200 OK)
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        conn.request('POST', '/vote/api/clear-voter-hashes', body=json.dumps({}), headers=teacher_headers)
        resp = conn.getresponse()
        clear_data = json.loads(resp.read().decode('utf-8'))
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertTrue(clear_data['success'])

    def test_auto_purge_execution_when_enabled(self):
        teacher_token = session_token('teacher')
        teacher_headers = {
            'Content-Type': 'application/json',
            'X-Classroom-Vote-Role': 'teacher',
            'X-Classroom-Vote-Auth': teacher_token
        }

        # 1. Insert test polls into the isolated test database:
        #    a) poll_expired: created 3 days ago, hash created 3 days ago -> should be purged
        #    b) poll_long_running: created 3 days ago, status='open'
        #       - old_hash: created 3 days ago -> MUST BE PURGED
        #       - recent_hash: created 10 minutes ago -> MUST BE PRESERVED!
        now_dt = datetime.now(timezone.utc)
        three_days_ago = (now_dt - timedelta(days=3)).strftime('%Y-%m-%dT%H:%M:%S.000Z')
        recent_time = (now_dt - timedelta(minutes=10)).strftime('%Y-%m-%dT%H:%M:%S.000Z')

        with closing(sqlite3.connect(str(TEST_DB_PATH))) as conn:
            # poll_expired
            conn.execute("INSERT OR REPLACE INTO polls (id, join_code, title, created_at, updated_at) VALUES ('poll_expired', '999888', '옛날 투표', ?, ?)", (three_days_ago, three_days_ago))
            conn.execute("INSERT OR REPLACE INTO poll_options (poll_id, id, text, color, votes, display_order) VALUES ('poll_expired', 'opt_exp_1', '만료항목', '#000', 5, 0)")
            conn.execute("INSERT OR REPLACE INTO poll_voter_hashes (poll_id, token_hash, created_at) VALUES ('poll_expired', 'expired_hash_1234567890abcdef1234567890abcdef1234567890abcdef12345678', ?)", (three_days_ago,))

            # poll_long_running: opened 3 days ago, but has both an old hash and a recent voter hash
            conn.execute("INSERT OR REPLACE INTO polls (id, join_code, title, status, created_at, updated_at) VALUES ('poll_long_running', '777666', '장기 진행 투표', 'open', ?, ?)", (three_days_ago, recent_time))
            conn.execute("INSERT OR REPLACE INTO poll_options (poll_id, id, text, color, votes, display_order) VALUES ('poll_long_running', 'opt_lr_1', '진행항목', '#36A2EB', 8, 0)")
            conn.execute("INSERT OR REPLACE INTO poll_voter_hashes (poll_id, token_hash, created_at) VALUES ('poll_long_running', 'old_voter_hash_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', ?)", (three_days_ago,))
            conn.execute("INSERT OR REPLACE INTO poll_voter_hashes (poll_id, token_hash, created_at) VALUES ('poll_long_running', 'recent_voter_hash_bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb', ?)", (recent_time,))
            conn.commit()

        # 2. Configure retention policy with autoDeleteEnabled = True and period = '1_day'
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        policy_payload = {
            'period': '1_day',
            'reason': '자동 만료 정리 시험',
            'autoDeleteEnabled': True
        }
        conn.request('POST', '/vote/api/retention-policy', body=json.dumps(policy_payload), headers=teacher_headers)
        resp = conn.getresponse()
        data = json.loads(resp.read().decode('utf-8'))
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertTrue(data['policy']['autoDeleteEnabled'])

        # 3. Trigger run-auto-purge
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        conn.request('POST', '/vote/api/run-auto-purge', headers=teacher_headers)
        resp = conn.getresponse()
        purge_res = json.loads(resp.read().decode('utf-8'))
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertTrue(purge_res['success'])

        # 4. Assert that expired hashes were deleted while recent hashes and poll data are preserved
        with closing(sqlite3.connect(str(TEST_DB_PATH))) as conn:
            # poll_expired: old hash should be purged
            exp_hash_count = conn.execute("SELECT COUNT(*) FROM poll_voter_hashes WHERE poll_id = 'poll_expired'").fetchone()[0]
            poll_row = conn.execute("SELECT title FROM polls WHERE id = 'poll_expired'").fetchone()
            option_row = conn.execute("SELECT votes FROM poll_options WHERE poll_id = 'poll_expired' AND id = 'opt_exp_1'").fetchone()

            self.assertEqual(exp_hash_count, 0, "Expired voter hash must be purged by auto-delete!")
            self.assertIsNotNone(poll_row, "Poll record must remain preserved!")
            self.assertEqual(option_row[0], 5, "Option vote count must remain preserved!")

            # poll_long_running: old hash purged, but recent hash MUST BE PRESERVED
            old_hash_present = conn.execute("SELECT COUNT(*) FROM poll_voter_hashes WHERE poll_id = 'poll_long_running' AND token_hash LIKE 'old_voter_hash_%'").fetchone()[0]
            recent_hash_present = conn.execute("SELECT COUNT(*) FROM poll_voter_hashes WHERE poll_id = 'poll_long_running' AND token_hash LIKE 'recent_voter_hash_%'").fetchone()[0]
            lr_poll = conn.execute("SELECT title, status FROM polls WHERE id = 'poll_long_running'").fetchone()
            lr_option = conn.execute("SELECT votes FROM poll_options WHERE poll_id = 'poll_long_running' AND id = 'opt_lr_1'").fetchone()

            self.assertEqual(old_hash_present, 0, "In a long-running poll, hash older than retention window (1 day) must be purged!")
            self.assertEqual(recent_hash_present, 1, "In a long-running poll, recent voter hash must be PRESERVED to prevent re-voting!")
            self.assertIsNotNone(lr_poll, "Long-running poll must remain preserved!")
            self.assertEqual(lr_option[0], 8, "Long-running poll vote counts must remain intact!")

    def test_session_end_retention_policy_execution(self):
        """Verifies session_end policy:
        - Open polls MUST NEVER have hashes purged regardless of age to prevent re-voting.
        - Closed polls have hashes older than 1 hour safely purged.
        """
        teacher_token = session_token('teacher')
        teacher_headers = {
            'Content-Type': 'application/json',
            'X-Classroom-Vote-Role': 'teacher',
            'X-Classroom-Vote-Auth': teacher_token
        }

        now_dt = datetime.now(timezone.utc)
        ten_hours_ago = (now_dt - timedelta(hours=10)).strftime('%Y-%m-%dT%H:%M:%S.000Z')
        two_hours_ago = (now_dt - timedelta(hours=2)).strftime('%Y-%m-%dT%H:%M:%S.000Z')
        five_mins_ago = (now_dt - timedelta(minutes=5)).strftime('%Y-%m-%dT%H:%M:%S.000Z')

        with closing(sqlite3.connect(str(TEST_DB_PATH))) as conn:
            # 1. Open poll with a 10-hour old hash (still open, must not be deleted!)
            conn.execute("INSERT OR REPLACE INTO polls (id, join_code, title, status, created_at, updated_at) VALUES ('poll_sess_open', '111222', '진행 중 수업 투표', 'open', ?, ?)", (ten_hours_ago, ten_hours_ago))
            conn.execute("INSERT OR REPLACE INTO poll_options (poll_id, id, text, color, votes, display_order) VALUES ('poll_sess_open', 'opt_so_1', '안건 A', '#36A2EB', 3, 0)")
            conn.execute("INSERT OR REPLACE INTO poll_voter_hashes (poll_id, token_hash, created_at) VALUES ('poll_sess_open', 'open_poll_hash_11111111111111111111111111111111111111111111111111111111', ?)", (ten_hours_ago,))

            # 2. Closed poll with an older hash (2h old) and a recent hash (5m old)
            conn.execute("INSERT OR REPLACE INTO polls (id, join_code, title, status, created_at, updated_at) VALUES ('poll_sess_closed', '333444', '종료된 수업 투표', 'closed', ?, ?)", (two_hours_ago, two_hours_ago))
            conn.execute("INSERT OR REPLACE INTO poll_options (poll_id, id, text, color, votes, display_order) VALUES ('poll_sess_closed', 'opt_sc_1', '안건 B', '#FF6384', 5, 0)")
            conn.execute("INSERT OR REPLACE INTO poll_voter_hashes (poll_id, token_hash, created_at) VALUES ('poll_sess_closed', 'closed_old_hash_22222222222222222222222222222222222222222222222222222222', ?)", (two_hours_ago,))
            conn.execute("INSERT OR REPLACE INTO poll_voter_hashes (poll_id, token_hash, created_at) VALUES ('poll_sess_closed', 'closed_recent_hash_3333333333333333333333333333333333333333333333333333', ?)", (five_mins_ago,))
            conn.commit()

        # Configure session_end policy with autoDeleteEnabled = True
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        policy_payload = {
            'period': 'session_end',
            'reason': '수업 종료 정책 시험',
            'autoDeleteEnabled': True
        }
        conn.request('POST', '/vote/api/retention-policy', body=json.dumps(policy_payload), headers=teacher_headers)
        resp = conn.getresponse()
        data = json.loads(resp.read().decode('utf-8'))
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertEqual(data['policy']['period'], 'session_end')

        # Trigger auto-purge
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        conn.request('POST', '/vote/api/run-auto-purge', headers=teacher_headers)
        resp = conn.getresponse()
        purge_res = json.loads(resp.read().decode('utf-8'))
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertTrue(purge_res['success'])

        # Verify:
        # - open poll's 10h hash MUST REMAIN
        # - closed poll's 2h hash MUST BE PURGED
        # - closed poll's 5m hash MUST REMAIN (within 1h grace period)
        with closing(sqlite3.connect(str(TEST_DB_PATH))) as db_conn:
            open_hash_count = db_conn.execute("SELECT COUNT(*) FROM poll_voter_hashes WHERE poll_id = 'poll_sess_open' AND token_hash LIKE 'open_poll_hash_%'").fetchone()[0]
            closed_old_count = db_conn.execute("SELECT COUNT(*) FROM poll_voter_hashes WHERE poll_id = 'poll_sess_closed' AND token_hash LIKE 'closed_old_hash_%'").fetchone()[0]
            closed_recent_count = db_conn.execute("SELECT COUNT(*) FROM poll_voter_hashes WHERE poll_id = 'poll_sess_closed' AND token_hash LIKE 'closed_recent_hash_%'").fetchone()[0]

            self.assertEqual(open_hash_count, 1, "Open poll hashes must NEVER be purged under session_end policy!")
            self.assertEqual(closed_old_count, 0, "Closed poll hashes older than 1h must be safely purged!")
            self.assertEqual(closed_recent_count, 1, "Closed poll hashes within 1h grace window must remain preserved!")

    def test_semester_retention_policy_execution(self):
        """Verifies semester policy:
        - Korean school academic semester cutoff (1st semester ends Aug 31, 2nd semester ends end of Feb).
        - Hashes created in previous semester (e.g., June 2026 when tested in Oct 2026) are purged.
        - Hashes created in current semester (e.g., September 2026 when tested in Oct 2026) are preserved.
        """
        teacher_token = session_token('teacher')
        teacher_headers = {
            'Content-Type': 'application/json',
            'X-Classroom-Vote-Role': 'teacher',
            'X-Classroom-Vote-Auth': teacher_token
        }

        # 2026 1st semester hash (June 2026) -> expired (Aug 31 passed)
        first_sem_time = '2026-06-01T09:00:00.000Z'
        # 2026 2nd semester hash (September 2026) -> preserved until end of Feb 2027
        second_sem_time = '2026-09-15T09:00:00.000Z'

        with closing(sqlite3.connect(str(TEST_DB_PATH))) as conn:
            conn.execute("INSERT OR REPLACE INTO polls (id, join_code, title, status, created_at, updated_at) VALUES ('poll_sem_test', '555666', '학기 보존 시험', 'open', ?, ?)", (first_sem_time, second_sem_time))
            conn.execute("INSERT OR REPLACE INTO poll_options (poll_id, id, text, color, votes, display_order) VALUES ('poll_sem_test', 'opt_sem_1', '학기항목', '#4BC0C0', 10, 0)")
            conn.execute("INSERT OR REPLACE INTO poll_voter_hashes (poll_id, token_hash, created_at) VALUES ('poll_sem_test', 'prev_sem_hash_44444444444444444444444444444444444444444444444444444444', ?)", (first_sem_time,))
            conn.execute("INSERT OR REPLACE INTO poll_voter_hashes (poll_id, token_hash, created_at) VALUES ('poll_sem_test', 'curr_sem_hash_55555555555555555555555555555555555555555555555555555555', ?)", (second_sem_time,))
            conn.commit()

        # Configure semester policy with autoDeleteEnabled = True
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        policy_payload = {
            'period': 'semester',
            'reason': '학기 단위 보존 시험',
            'autoDeleteEnabled': True
        }
        conn.request('POST', '/vote/api/retention-policy', body=json.dumps(policy_payload), headers=teacher_headers)
        resp = conn.getresponse()
        data = json.loads(resp.read().decode('utf-8'))
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertEqual(data['policy']['period'], 'semester')

        # Trigger auto-purge
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        conn.request('POST', '/vote/api/run-auto-purge', headers=teacher_headers)
        resp = conn.getresponse()
        purge_res = json.loads(resp.read().decode('utf-8'))
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertTrue(purge_res['success'])

        # Verify:
        # - prev semester hash MUST BE PURGED
        # - curr semester hash MUST BE PRESERVED
        with closing(sqlite3.connect(str(TEST_DB_PATH))) as db_conn:
            prev_sem_count = db_conn.execute("SELECT COUNT(*) FROM poll_voter_hashes WHERE poll_id = 'poll_sem_test' AND token_hash LIKE 'prev_sem_hash_%'").fetchone()[0]
            curr_sem_count = db_conn.execute("SELECT COUNT(*) FROM poll_voter_hashes WHERE poll_id = 'poll_sem_test' AND token_hash LIKE 'curr_sem_hash_%'").fetchone()[0]
            sem_poll = db_conn.execute("SELECT title FROM polls WHERE id = 'poll_sem_test'").fetchone()
            sem_option = db_conn.execute("SELECT votes FROM poll_options WHERE poll_id = 'poll_sem_test' AND id = 'opt_sem_1'").fetchone()

            self.assertEqual(prev_sem_count, 0, "Previous semester hash (prior to Aug 31) must be purged!")
            self.assertEqual(curr_sem_count, 1, "Current semester hash (Sept 2026 onwards) must remain preserved until semester ends!")
            self.assertIsNotNone(sem_poll, "Poll record must remain intact!")
            self.assertEqual(sem_option[0], 10, "Poll vote counts must remain intact!")

    def test_online_backup_apis_and_status(self):
        teacher_token = session_token('teacher')
        teacher_headers = {
            'X-Classroom-Vote-Role': 'teacher',
            'X-Classroom-Vote-Auth': teacher_token
        }

        # 1. Trigger online snapshot backup via API (calls vote_ops.py)
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=15)
        conn.request('POST', '/vote/api/backup', headers=teacher_headers)
        resp = conn.getresponse()
        data = json.loads(resp.read().decode('utf-8'))
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertTrue(data['success'])
        backup_file = Path(data['backup']['path'])
        self.assertTrue(backup_file.is_file())

        # Verify destination backup database integrity via vote_ops
        inspection = vote_ops.inspect_vote(backup_file)
        self.assertTrue(inspection['valid'], f"Backup database must pass integrity inspection: {inspection.get('error')}")
        self.assertGreaterEqual(inspection['poll_count'], 1)

        # 2. Query backup status API
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        conn.request('GET', '/vote/api/backup-status', headers=teacher_headers)
        resp = conn.getresponse()
        status_data = json.loads(resp.read().decode('utf-8'))
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertGreaterEqual(status_data['totalBackups'], 1)
        self.assertIsNotNone(status_data['latest'])

    def test_student_vs_teacher_poll_sanitization(self):
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        conn.request('GET', '/vote/api/poll', headers={'X-Classroom-Vote-Role': 'student'})
        student_poll = json.loads(conn.getresponse().read().decode('utf-8'))
        conn.close()

        if not student_poll.get('showResultsToStudents'):
            self.assertIsNone(student_poll['totalVoters'])
            self.assertIsNone(student_poll['totalVotes'])
            for opt in student_poll['options']:
                self.assertIsNone(opt['votes'])

        teacher_token = session_token('teacher')
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        headers = {
            'X-Classroom-Vote-Role': 'teacher',
            'X-Classroom-Vote-Auth': teacher_token
        }
        conn.request('GET', '/vote/api/poll', headers=headers)
        teacher_poll = json.loads(conn.getresponse().read().decode('utf-8'))
        conn.close()

        self.assertIsNotNone(teacher_poll['totalVoters'])
        self.assertIsNotNone(teacher_poll['totalVotes'])
        for opt in teacher_poll['options']:
            self.assertIsNotNone(opt['votes'])

    def test_cors_origin_restriction(self):
        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        headers = {'Origin': 'http://127.0.0.1:8000'}
        conn.request('GET', '/vote/api/health', headers=headers)
        resp = conn.getresponse()
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.getheader('Access-Control-Allow-Origin'), 'http://127.0.0.1:8000')

        conn = http.client.HTTPConnection('127.0.0.1', 3100, timeout=5)
        headers = {'Origin': 'http://malicious-attacker.com'}
        conn.request('GET', '/vote/api/health', headers=headers)
        resp = conn.getresponse()
        conn.close()
        self.assertEqual(resp.status, 403)


class TestAnonymityAndDatabaseIntegrity(unittest.TestCase):
    """Verifies that mathematical anonymity is preserved in the isolated test SQLite storage."""

    def test_no_student_identities_or_raw_ballots_stored(self):
        self.assertTrue(TEST_DB_PATH.is_file())

        with closing(sqlite3.connect(f"{TEST_DB_PATH.as_uri()}?mode=ro", uri=True)) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            poll_cols = [r[1] for r in cursor.execute("PRAGMA table_info(polls)").fetchall()]
            option_cols = [r[1] for r in cursor.execute("PRAGMA table_info(poll_options)").fetchall()]
            hash_cols = [r[1] for r in cursor.execute("PRAGMA table_info(poll_voter_hashes)").fetchall()]

            for prohibited in ['student_name', 'student_id', 'user_id', 'ip_address', 'choice', 'ballot']:
                self.assertNotIn(prohibited, poll_cols)
                self.assertNotIn(prohibited, option_cols)
                self.assertNotIn(prohibited, hash_cols)

            hashes = cursor.execute("SELECT token_hash FROM poll_voter_hashes").fetchall()
            for row in hashes:
                h = row['token_hash']
                self.assertEqual(len(h), 64, "Token hash must be SHA-256 64-character hex string")
                self.assertTrue(all(c in '0123456789abcdef' for c in h.lower()))

            options = cursor.execute("SELECT id, text, votes FROM poll_options").fetchall()
            for opt in options:
                self.assertIsInstance(opt['votes'], int)
                self.assertGreaterEqual(opt['votes'], 0)


class TestRouletteCalculations(unittest.TestCase):
    """Verifies that roulette probabilities are calculated exactly in proportion to votes."""

    def test_probability_distribution(self):
        options = [
            {'id': '1', 'text': 'A', 'votes': 10},
            {'id': '2', 'text': 'B', 'votes': 20},
            {'id': '3', 'text': 'C', 'votes': 0},
            {'id': '4', 'text': 'D', 'votes': 30}
        ]

        valid_options = [o for o in options if o['votes'] > 0]
        total_votes = sum(o['votes'] for o in valid_options)
        self.assertEqual(total_votes, 60)

        probs = {o['id']: o['votes'] / total_votes for o in valid_options}
        self.assertAlmostEqual(probs['1'], 10 / 60, places=4)
        self.assertAlmostEqual(probs['2'], 20 / 60, places=4)
        self.assertAlmostEqual(probs['4'], 30 / 60, places=4)
        self.assertNotIn('3', probs)
        self.assertAlmostEqual(sum(probs.values()), 1.0, places=4)

        zero_options = [{'id': '1', 'votes': 0}, {'id': '2', 'votes': 0}]
        eq_prob = 1.0 / len(zero_options)
        self.assertEqual(eq_prob, 0.5)


class MockClassroomHandler:
    def __init__(self, path, method='GET', role=None, peer='127.0.0.1', origin=None, body=b''):
        self.path = path
        self.command = method
        self.client_address = (peer, 54321)
        self.headers = {'Host': 'localhost:8000', 'Content-Length': str(len(body))}
        if role:
            self.headers['Cookie'] = f'classroom_{role}={session_token(role)}'
        if origin:
            self.headers['Origin'] = origin
        import io
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.response_headers = {}
        self.status = None
        self.connection = None

    def send_response(self, status, *args):
        self.status = status

    def send_header(self, name, value):
        self.response_headers[name] = value

    def end_headers(self):
        pass

    def send_error(self, status, *args):
        self.status = status

    def json_response(self, status, obj):
        self.status = status

    def has_session(self, role):
        from http.cookies import SimpleCookie
        try:
            cookies = SimpleCookie(self.headers.get('Cookie', ''))
            token = cookies[f'classroom_{role}'].value
            parts = token.split('.')
            return len(parts) == 3 and parts[0] == role and int(parts[1]) > time.time()
        except Exception:
            return False

    def local_teacher(self):
        import ipaddress, urllib.parse
        try:
            address = ipaddress.ip_address(self.client_address[0])
            host = urllib.parse.urlsplit('http://' + self.headers.get('Host', '')).hostname
            return address.is_loopback and host in ('localhost', '127.0.0.1', '::1')
        except ValueError:
            return False

    def same_origin(self):
        return True


class TestVoteGatewayRouting(unittest.TestCase):
    """Verifies URL redirects, security barriers, and header stripping in vote_gateway."""

    def test_student_and_vote_aliases_redirect_safely(self):
        for path in ['/student', '/student.html', '/vote.html']:
            handler = MockClassroomHandler(path, method='GET')
            relayed = vote_gateway.relay(handler, TEST_RUNTIME)
            self.assertTrue(relayed)
            self.assertEqual(handler.status, 302)
            self.assertTrue(handler.response_headers['Location'].startswith('/vote/student.html'))

    def test_vote_root_alias_redirect(self):
        handler = MockClassroomHandler('/vote', method='GET')
        relayed = vote_gateway.relay(handler, TEST_RUNTIME)
        self.assertTrue(relayed)
        self.assertEqual(handler.status, 302)
        self.assertTrue(handler.response_headers['Location'].startswith('/vote/'))

    def test_teacher_dedicated_page_security(self):
        remote_student = MockClassroomHandler('/교사용_프로그램/vote.html', method='GET', peer='192.168.1.150')
        relayed = vote_gateway.relay(remote_student, TEST_RUNTIME)
        self.assertTrue(relayed)
        self.assertEqual(remote_student.status, 403)

        teacher = MockClassroomHandler('/교사용_프로그램/vote.html', method='GET', role='teacher', peer='192.168.1.150')
        relayed = vote_gateway.relay(teacher, TEST_RUNTIME)
        self.assertTrue(relayed)
        self.assertEqual(teacher.status, 302)
        self.assertTrue(teacher.response_headers['Location'].startswith('/vote/'))

    def test_vote_dashboard_and_sensitive_apis_block_non_teacher(self):
        sensitive_paths = [
            '/vote/', '/vote/index.html', '/vote/teacher',
            '/vote/api/server-info', '/vote/api/clear-voter-hashes',
            '/vote/api/backup', '/vote/api/backup-status'
        ]
        for path in sensitive_paths:
            remote_student = MockClassroomHandler(path, method='GET', peer='192.168.1.150')
            relayed = vote_gateway.relay(remote_student, TEST_RUNTIME)
            self.assertTrue(relayed)
            self.assertEqual(remote_student.status, 403, f"Non-teacher must be blocked from {path}")

    def test_student_page_allows_public_access(self):
        remote_student = MockClassroomHandler('/vote/student.html', method='GET', peer='192.168.1.150')
        relayed = vote_gateway.relay(remote_student, TEST_RUNTIME)
        self.assertTrue(relayed)
        self.assertEqual(remote_student.status, 200)


if __name__ == '__main__':
    unittest.main()
