"""Cleanup must preserve public URLs, assets and the current runtime tree."""
import unittest
from pathlib import Path
from test_classroom_server import request

ROOT = Path(__file__).resolve().parents[1]


class FileCleanupTests(unittest.TestCase):
    def test_active_game_and_essay_files_remain(self):
        required = [
            'launch.py', 'START.bat', '서버/start_server.py', '서버/classroom_security.js',
            '서버/essay_api.py', '서버/essay_store.py', '서버/essay_service.py',
            '교사용_프로그램/Code.gs', '교사용_프로그램/index.html', '교사용_프로그램/essay.html',
            '학생용_프로그램/index.html', '학생용_프로그램/essay.html', '학생용_프로그램/essay.js',
            '학생용_프로그램/essay.css', '교사용_프로그램/qrcode.min.js',
            '교사용_프로그램/alley8/server.js', '교사용_프로그램/alley8/data/default_quizzes.json',
            '학생용_프로그램/alley8/data/quiz_data.json', '학생용_프로그램/alley8/js/three.min.js',
            '교사용_프로그램/donut/server.js', '교사용_프로그램/donut/qrcode.min.js',
            '학생용_프로그램/donut/index.html', '교사용_프로그램/pico/server.js',
            '교사용_프로그램/pico/package.json', '교사용_프로그램/pico/package-lock.json',
            '교사용_프로그램/pico/studio.html', '학생용_프로그램/pico/index.html',
            '게임_서버/game_sdk.js', '게임_서버/game_server.py', 'tests/device_server.py',
            'tests/run_browser_35.js', '.github/workflows/essay-regression.yml',
        ]
        for name in required:
            with self.subTest(file=name):self.assertTrue((ROOT/name).is_file())

    def test_legacy_page_aliases_are_served_and_keep_parameters(self):
        aliases = {
            '교사용_프로그램/교사용_프로그램.html': 'index.html',
            '학생용_프로그램/학생용_프로그램.html': 'index.html',
            '학생용_프로그램/pico/student.html': 'index.html',
            '학생용_프로그램/donut/student.html': 'index.html',
            '교사용_프로그램/pico/studio/index.html': '../studio.html',
            '교사용_프로그램/donut/student.html': '../../학생용_프로그램/donut/index.html',
        }
        for name, target in aliases.items():
            with self.subTest(page=name):
                response=request('/'+name+'?name=test',role='teacher',method='GET')
                self.assertEqual(response.status,200)
                source=response.wfile.getvalue().decode('utf-8')
                self.assertIn('location.replace',source)
                self.assertIn('location.search + location.hash',source)
                self.assertTrue((ROOT/name).parent.joinpath(target).resolve().is_file())

    def test_sdk_aliases_and_game_assets_remain_public(self):
        sdk=(ROOT/'게임_서버/game_sdk.js').read_bytes()
        for url in ['/game_sdk.js','/게임_서버/game_sdk.js','/서버/game_sdk.js']:
            response=request(url,role='teacher',method='GET')
            self.assertEqual(response.status,200);self.assertEqual(response.wfile.getvalue(),sdk)
        for url in [
            '/학생용_프로그램/alley8/index.html','/학생용_프로그램/alley8/js/game.js',
            '/학생용_프로그램/alley8/js/three.min.js','/학생용_프로그램/alley8/css/style.css',
            '/학생용_프로그램/alley8/data/quiz_data.json','/교사용_프로그램/alley8/index.html',
            '/교사용_프로그램/alley8/js/teacher.js','/교사용_프로그램/alley8/css/teacher.css',
            '/교사용_프로그램/donut/teacher.html','/학생용_프로그램/donut/index.html',
            '/학생용_프로그램/pico/index.html','/교사용_프로그램/pico/dashboard.html',
            '/교사용_프로그램/pico/studio.html','/games/fraction_blitz/index.html',
            '/games/word_match/index.html',
        ]:
            with self.subTest(url=url):self.assertEqual(request(url,role='teacher',method='GET').status,200)

    def test_unused_source_packs_and_libraries_are_not_in_runtime(self):
        for name in ['8번_골목','스마트_도넛_카운티','피코_파크','서버/game_sdk.js',
                     '서버/통합_시뮬레이터.html','학생용_프로그램/qrcode.min.js',
                     '학생용_프로그램/donut/qrcode.min.js']:
            self.assertFalse((ROOT/name).exists(),name)
        self.assertEqual(list((ROOT/'교사용_프로그램').glob('*.java')),[])
        self.assertEqual(list((ROOT/'학생용_프로그램').glob('*.java')),[])
