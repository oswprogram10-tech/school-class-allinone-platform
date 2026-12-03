"""Actual HTTP framing, authorization, and syntax of the startup script bundle."""
import json
import subprocess
import unittest
from unittest.mock import patch

from test_classroom_server import request, ROOT


class EssayAssetTests(unittest.TestCase):
    def test_role_bundles_are_complete_javascript_with_exact_lengths(self):
        for role in ('student', 'teacher'):
            folder = '학생용_프로그램' if role == 'student' else '교사용_프로그램'
            response = request('/' + folder + '/essay-app.js', role=role, method='GET')
            self.assertEqual(response.status, 200)
            body = response.wfile.getvalue()
            self.assertEqual(int(response.response_headers['Content-Length']), len(body))
            self.assertIn('javascript', response.response_headers['Content-Type'])
            compiled = subprocess.run(['node', '--check'], input=body, capture_output=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr.decode('utf-8', errors='replace'))
            text = body.decode('utf-8')
            start = text.index('  const modules = ') + len('  const modules = ')
            end = text.index(';\n  for(', start)
            modules = json.loads(text[start:end])
            common = ['essay.js', 'essay-dashboard.js', 'essay-weekly-calendar.js', 'essay-problem.js', 'essay-ai-authoring.js', 'essay-student-answer.js', 'essay-student-home.js', 'essay-student-courses.js', 'essay-extra.js', 'essay-toolkit.js', 'essay-picture-password.js']
            tail = ['essay-foundation.js', 'essay-curriculum.js', 'essay-stage2.js', 'essay-stage3.js', 'essay-stage4.js']
            expected = ['/학생용_프로그램/app-dialog.js'] + (['/학생용_프로그램/' + name for name in common] +
                        ['/학생용_프로그램/essay-setup.js', '/교사용_프로그램/qrcode.min.js', '/교사용_프로그램/inquiry.js'] +
                        ['/학생용_프로그램/' + name for name in tail] if role == 'teacher' else
                        ['/학생용_프로그램/' + name for name in ['essay-offline.js', 'class-game-signal.js'] + common + tail])
            self.assertEqual([module['path'] for module in modules], expected)
            for module in modules:
                self.assertEqual(module['source'], (ROOT / module['path'].lstrip('/')).read_bytes().decode('utf-8-sig'))

    def test_online_bundle_starts_with_the_same_script_order_as_the_lan_bundle(self):
        from scripts.firebase_prepare import essay_bundle
        from 서버.essay_bundle_manifest import essay_script_paths
        for role, teacher in (('student', False), ('teacher', True)):
            folder = '교사용_프로그램' if teacher else '학생용_프로그램'
            local = request('/' + folder + '/essay-app.js', role=role, method='GET').wfile.getvalue().decode('utf-8')
            start = local.index('  const modules = ') + len('  const modules = ')
            local_paths = [m['path'] for m in json.loads(local[start:local.index(';\n  for(', start)])]
            online = essay_bundle(ROOT, teacher).decode('utf-8')
            start = online.index('const modules=') + len('const modules=')
            online_paths = [m['path'] for m in json.loads(online[start:online.index(';\nfor(', start)])]
            shared = ['/' + p for p in essay_script_paths(teacher)]
            self.assertEqual(local_paths, shared)
            # Online appends cloud-only scripts (cloud/site, e.g. /cloud-*.js, /marketplace-*.js, /apps*.js)
            # after the shared order; none of them comes from the LAN app folders.
            self.assertEqual(online_paths[:len(shared)], shared)
            extra = online_paths[len(shared):]
            self.assertTrue(all(p.startswith('/') and p.count('/') == 1 and p.endswith('.js') for p in extra), extra)
            self.assertTrue(all((ROOT / 'cloud' / 'site' / p.lstrip('/')).is_file() for p in extra), extra)

    def test_loader_preserves_classic_script_hoisting_strictness_and_global_lexicals(self):
        body = request('/학생용_프로그램/essay-app.js', method='GET').wfile.getvalue().decode('utf-8')
        start = body.index('  const modules = ') + len('  const modules = ')
        end = body.index(';\n  for(', start)
        samples = [
            {'path': '/one.js', 'source': "'use strict'; const lexical='kept'; function shared(){return 'first'}; window.captured=shared();"},
            {'path': '/two.js', 'source': "function shared(){return 'second'}; window.latest=shared(); window.seen=lexical; sloppyMarker=7;"},
        ]
        loader = body[:start] + json.dumps(samples) + body[end:]
        program = ("const vm=require('node:vm'); const context=vm.createContext({}); context.window=context;"
                   "context.document={createElement(){return {remove(){}}},head:{appendChild(script){vm.runInContext(script.textContent,context)}}};"
                   "vm.runInContext(" + json.dumps(loader) + ",context);"
                   "process.stdout.write(JSON.stringify({captured:context.captured,latest:context.latest,seen:context.seen,sloppy:context.sloppyMarker}));")
        result = subprocess.run(['node', '-e', program], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr.decode('utf-8', errors='replace'))
        self.assertEqual(json.loads(result.stdout), {'captured': 'first', 'latest': 'second', 'seen': 'kept', 'sloppy': 7})

    def test_teacher_bundle_keeps_existing_remote_asset_permission_boundary(self):
        response = request('/교사용_프로그램/essay-app.js', role='student', method='GET', peer='192.0.2.10')
        self.assertEqual(response.status, 403)
        public = request('/학생용_프로그램/essay-app.js', method='GET', peer='192.0.2.10')
        self.assertEqual(public.status, 200)

    def test_head_has_same_length_without_script_body(self):
        get = request('/학생용_프로그램/essay-app.js', method='GET')
        head = request('/학생용_프로그램/essay-app.js', method='HEAD')
        self.assertEqual(head.status, 200)
        self.assertEqual(head.response_headers['Content-Length'], get.response_headers['Content-Length'])
        self.assertEqual(head.wfile.getvalue(), b'')

    def test_invalid_asset_fails_before_sending_a_partial_program(self):
        with patch('builtins.open') as opened:
            opened.return_value.__enter__.return_value.read.return_value = b'\xff'
            response = request('/학생용_프로그램/essay-app.js', method='GET')
        self.assertEqual(response.status, 503)
        self.assertNotIn(b'const modules =', response.wfile.getvalue())
