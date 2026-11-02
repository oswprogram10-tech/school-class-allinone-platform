"""실제 게임 프로세스를 실행하지 않는 통합 처리기 회귀 테스트."""
import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest
import http.client
import http.server
import threading
import urllib.parse
from unittest.mock import Mock, patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('classroom_under_test', ROOT / '서버/start_server.py')
server = importlib.util.module_from_spec(spec)
with patch('socket.socket'):
    spec.loader.exec_module(server)
server.LOCAL_IP = '127.0.0.1'


class Handler(server.ClassroomHTTPHandler):
    def __init__(self, path, payload, role, method, peer, origin, raw):
        self.path, self.command = path, method
        self.client_address = (peer, 12345)
        body = raw if raw is not None else json.dumps(payload or {}).encode()
        self.headers = {'Host': 'localhost:8000', 'Content-Length': str(len(body))}
        if role:
            self.headers['Cookie'] = f'classroom_{role}={server.session_token(role)}'
        if origin:
            self.headers['Origin'] = origin
        self.rfile, self.wfile = io.BytesIO(body), io.BytesIO()
        self.response_headers, self.status = {}, None

    def send_response(self, status, *args):
        self.status = status

    def send_header(self, name, value):
        self.response_headers[name] = value

    def end_headers(self):
        pass

    def send_error(self, status, *args):
        self.status = status


def request(path, payload=None, role=None, method='POST', peer='127.0.0.1', origin=None, raw=None):
    handler = Handler(path, payload, role, method, peer, origin, raw)
    getattr(handler, 'do_' + method)()
    return handler


class ClassroomTests(unittest.TestCase):
    def setUp(self):
        server.message_history.clear()
        server.message_sequence = 0
        server.game_state.update(status='IDLE', leaderboard={})
        server.GAME_RUNTIME = server.GameRuntime(server.PROJECT_ROOT, server.AUTH_SECRET,
            server.child_environment, server.classroom_tls.protocol, server.classroom_tls.client_context)

    def test_message_ids_survive_retention_and_mixed_events(self):
        for n in range(1000):
            if n % 20 == 0:
                response = request('/api/game/control', {'action': 'start'}, 'teacher')
            else:
                response = request('/api/message', {'type': 'STUDENT_SUBMIT', 'report': {'student_id': 'STD-01'}}, 'student')
            self.assertEqual(response.status, 200)
        self.assertEqual(len(server.message_history), 300)
        self.assertEqual([m['id'] for m in server.message_history], list(range(701, 1001)))
        request('/api/message', {'type': 'STUDENT_SUBMIT', 'report': {}}, 'student')
        poll = json.loads(request('/api/poll?since=1000', role='teacher', method='GET').wfile.getvalue())
        self.assertEqual([m['id'] for m in poll['messages']], [1001])
        self.assertEqual(poll['next_cursor'], 1001)

    def test_student_poll_excludes_other_submissions_and_advances_cursor(self):
        server.append_message({'type': 'STUDENT_SUBMIT', 'report': {'private': 'answer'}})
        poll = json.loads(request('/api/poll?since=0', role='student', method='GET').wfile.getvalue())
        self.assertEqual(poll, {'messages': [], 'next_cursor': 1})
        self.assertEqual(request('/api/poll?since=0', method='GET').status, 401)

    def test_cursor_recovers_after_server_restart(self):
        server.append_message({'type': 'CHANGE_SUBJECT', 'subject': 'science'})
        poll = json.loads(request('/api/poll?since=999', role='teacher', method='GET').wfile.getvalue())
        self.assertEqual(poll['messages'][0]['id'], 1)

    def test_teacher_commands_require_teacher_session(self):
        for role in (None, 'student'):
            self.assertEqual(request('/api/game/control', {'action': 'start'}, role).status, 403)
            self.assertEqual(request('/api/message', {'type': 'CHANGE_SUBJECT', 'subject': 'science'}, role).status, 403)
            self.assertEqual(request('/api/pico/start', role=role).status, 403)
        self.assertEqual(server.game_state['status'], 'IDLE')
        self.assertEqual(request('/api/game/control', {'action': 'start'}, 'teacher').status, 200)
        self.assertEqual(server.game_state['status'], 'RUNNING')

    def test_cross_site_request_is_rejected_even_with_cookie(self):
        response = request('/api/game/control', {'action': 'start'}, 'teacher', origin='https://example.com')
        self.assertEqual(response.status, 403)

    def test_pin_issues_http_only_session_but_does_not_return_code(self):
        wrong = request('/api/verify-code', {'code': '000000'})
        self.assertNotIn('Set-Cookie', wrong.response_headers)
        good = request('/api/verify-code', {'code': server.CLASS_CODE, 'student_id': 'STD-01'})
        self.assertIn('HttpOnly; SameSite=Strict', good.response_headers['Set-Cookie'])
        self.assertNotIn('class_code', json.loads(good.wfile.getvalue()))
        subsequent = Handler('/api/message', {}, None, 'POST', '127.0.0.1', None, None)
        subsequent.headers['Cookie'] = good.response_headers['Set-Cookie'].split(';')[0]
        self.assertTrue(subsequent.has_session('student'))
        status = json.loads(request('/api/status', method='GET').wfile.getvalue())
        self.assertIsNone(status['class_code'])
        self.assertNotIn(server.CLASS_CODE, status['student_url'])

    def test_tampered_and_expired_tokens_are_rejected(self):
        handler = Handler('/', {}, 'teacher', 'GET', '127.0.0.1', None, None)
        handler.headers['Cookie'] += 'x'
        self.assertFalse(handler.has_session('teacher'))
        handler.headers['Cookie'] = f'classroom_teacher={server.session_token("teacher", 1)}'
        self.assertFalse(handler.has_session('teacher'))

    def test_stop_terminates_and_reaps_each_owned_process(self):
        for game in ('alley8', 'donut', 'pico'):
            process = Mock(pid=123, poll=Mock(side_effect=[None, None, 0, 0, 0, 0, 0]))
            server.GAME_RUNTIME.states[game]['proc'] = process
            with patch.object(server.GAME_RUNTIME, 'occupied', return_value=False):
                self.assertEqual(request(f'/api/{game}/stop', role='teacher').status, 200)
            process.terminate.assert_called_once()
            process.wait.assert_called_once_with(timeout=3)
            process.poll.side_effect=None;process.poll.return_value=0
            with patch.object(server.GAME_RUNTIME, 'occupied', return_value=False):
                self.assertEqual(request(f'/api/{game}/stop', role='teacher').status, 200)

    def test_start_tracks_process_for_later_cleanup(self):
        for game in ('alley8', 'donut', 'pico'):
            process = Mock(pid=123, poll=Mock(return_value=None))
            with patch.object(server.GAME_RUNTIME, 'occupied', return_value=False), patch.object(server.subprocess, 'Popen', return_value=process), patch.object(server.GAME_RUNTIME, 'health', return_value={'running':True}), patch('서버.game_runtime.process_metrics', return_value={'rssBytes':None,'cpuSeconds':None}):
                self.assertEqual(request(f'/api/{game}/start', role='teacher').status, 200)
            self.assertIs(server.GAME_RUNTIME.states[game]['proc'], process)
        server.cleanup_subprocesses()
        self.assertTrue(server.GAME_RUNTIME.closed)
        self.assertTrue(all(server.GAME_RUNTIME.states[game]['proc'].wait.called for game in ('alley8','donut','pico')))

    def test_static_mounts_do_not_escape_or_expose_sources(self):
        blocked = ['/games/../../README.md', '/games/%2e%2e/%2e%2e/README.md',
                   '/games/..\\..\\README.md', '/.git/config', '/서버/start_server.py',
                   '/교사용_프로그램/pico/server.js', '/교사용_프로그램/pico/package.json', '/서버/game_worker.js']
        for path in blocked:
            for method in ('GET', 'HEAD'):
                self.assertIn(request(path, role='teacher', method=method).status, (403, 404), path)
        self.assertEqual(request('/학생용_프로그램/', method='GET').status, 200)
        self.assertEqual(request('/games/fraction_blitz/index.html', method='GET').status, 200)
        self.assertEqual(request('/game_sdk.js', method='GET').status, 200)

    def test_teacher_bootstrap_is_local_only(self):
        local = request('/교사용_프로그램/', method='GET')
        self.assertEqual(local.status, 200)
        self.assertIn('classroom_teacher=', local.response_headers['Set-Cookie'])
        self.assertEqual(request('/교사용_프로그램/', method='GET', peer='192.168.0.2').status, 403)
        forged_host = Handler('/교사용_프로그램/', {}, None, 'GET', '127.0.0.1', None, None)
        forged_host.headers['Host'] = 'evil.example:8000'
        self.assertFalse(forged_host.local_teacher())

    def test_invalid_inputs_return_errors(self):
        for raw in (b'[]', b'null', b'{'):
            self.assertEqual(request('/api/message', role='student', raw=raw).status, 400)
        self.assertEqual(request('/api/poll?since=no', role='student', method='GET').status, 400)
        self.assertEqual(request('/api/game/score', {'score': 'invalid'}, 'student').status, 400)
        self.assertEqual(request('/api/game/control', {'action': 'change_game', 'game_id': "x');alert(1)//"}, 'teacher').status, 400)

    def test_real_http_teacher_cookie_round_trip(self):
        class QuietHandler(server.ClassroomHTTPHandler):
            def log_message(self, *args):
                pass
        httpd = http.server.ThreadingHTTPServer(('127.0.0.1', 0), QuietHandler)
        worker = threading.Thread(target=httpd.serve_forever, daemon=True)
        worker.start()
        connection = http.client.HTTPConnection('127.0.0.1', httpd.server_port, timeout=3)
        host = f'localhost:{httpd.server_port}'
        try:
            connection.request('GET', urllib.parse.quote('/교사용_프로그램/'), headers={'Host': host})
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            cookie = response.getheader('Set-Cookie').split(';')[0]
            self.assertIn(b'textContent', response.read())
            connection.request('POST', '/api/game/control', json.dumps({'action': 'start'}),
                               {'Host': host, 'Cookie': cookie, 'Origin': f'http://{host}', 'Content-Type': 'application/json'})
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read())['state'], 'RUNNING')
        finally:
            connection.close()
            httpd.shutdown()
            httpd.server_close()
            worker.join(timeout=3)


if __name__ == '__main__':
    unittest.main()
