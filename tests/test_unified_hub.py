import unittest
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent

class TestUnifiedHub(unittest.TestCase):
    def setUp(self):
        with open(ROOT / '교사용_프로그램' / 'index.html', encoding='utf-8') as f:
            self.teacher_html = f.read()
        with open(ROOT / '학생용_프로그램' / 'index.html', encoding='utf-8') as f:
            self.student_html = f.read()

    def test_teacher_full_page_hub_and_legacy_navigation_aliases(self):
        page=(ROOT/'교사용_프로그램'/'game-hub.html').read_text(encoding='utf-8')
        script=(ROOT/'교사용_프로그램'/'game-hub.js').read_text(encoding='utf-8')
        self.assertNotIn('id="unifiedGameHubModal"', self.teacher_html)
        self.assertIn('openUnifiedGameHubModal()', self.teacher_html)
        self.assertIn('src="game-hub.js"',self.teacher_html)
        self.assertIn('data-game-hub-page="true"',page)
        self.assertNotIn('modal-backdrop',page)
        self.assertIn('학급 대시보드로 돌아가기',page)
        # Install, catalog and removal live in the marketplace, a peer screen.
        self.assertNotIn('id="moduleModal"',page)
        self.assertNotIn('id="moduleUninstallModal"',page)
        self.assertIn('href="local-marketplace.html"',page)
        self.assertIn('href="local-marketplace.html"',self.teacher_html)
        market=(ROOT/'교사용_프로그램'/'local-marketplace.html').read_text(encoding='utf-8')
        self.assertNotIn('game-hub.js',market)
        for tab in ['find','upload','mine']:
            self.assertIn(f'id="marketTabBtn_{tab}"',market)
            self.assertIn(f'id="marketPane_{tab}"',market)
        self.assertIn('id="moduleUninstallModal"',market)
        self.assertNotIn('local-marketplace',(ROOT/'교사용_프로그램'/'game-hub.js').read_text(encoding='utf-8').split('let currentInstalledModules')[1])
        for tab in ['minigame', 'alley8', 'donut', 'pico']:
            self.assertIn(f'id="hubTabBtn_{tab}"', page)
            self.assertIn(f'id="hubPane_{tab}"', page)
            self.assertIn(f"switchGameHubTab('{tab}')", page)

        # Check aliases
        self.assertIn('function openGameHubModal()', script)
        self.assertIn('function openAlley8Modal()', script)
        self.assertIn('function openDonutModal()', script)
        self.assertIn('function openPicoModal()', script)

    def test_full_page_assets_keep_teacher_authorization(self):
        from test_classroom_server import request
        for file in ['game-hub.html','game-hub.js','game-hub.css','local-marketplace.html','local-marketplace.js']:
            route='/교사용_프로그램/'+file
            self.assertEqual(request(route,method='GET').status,200)
            self.assertEqual(request(route,method='GET',peer='192.168.0.8').status,403)
            self.assertEqual(request(route,method='GET',role='student',peer='192.168.0.8').status,403)
            self.assertEqual(request(route,method='GET',role='teacher',peer='192.168.0.8').status,200)

    def test_student_unified_modal_and_tabs(self):
        self.assertIn('id="unifiedStudentGameModal"', self.student_html)
        self.assertIn('openUnifiedStudentGameModal()', self.student_html)
        for tab in ['minigame', 'alley8', 'donut', 'pico']:
            self.assertIn(f'id="studentTabBtn_{tab}"', self.student_html)
            self.assertIn(f'id="studentPane_{tab}"', self.student_html)
            self.assertIn(f"switchStudentGameTab('{tab}')", self.student_html)

        # Check aliases
        self.assertIn('function openStudentGameModal(', self.student_html)
        self.assertIn('function openAlley8StudentModal()', self.student_html)
        self.assertIn('function openDonutStudentModal()', self.student_html)
        self.assertIn('function openPicoStudentModal()', self.student_html)

    def test_root_structure_clean(self):
        allowed = {
            'tests', '게임_서버', '교사용_프로그램', '서버', '학생용_프로그램',
            '.git', '.github', '.gitattributes', '.gitignore', '.mece', '.opencode', 'AGENTS.md',
            'launch.py', 'README.md', 'START.bat',
            'requirements.txt', 'version.json', 'scripts', 'dist', 'docs',
            'cloud', '.dockerignore',
            'firebase.production.json',
            'node_modules'  # Ignored local/CI Playwright dependency, never packaged.
        }
        # Development-only folders: agent rules, the app converter, prototypes, the
        # code graph and the help wiki source (built into Hosting /wiki/ by
        # scripts/wiki_build.py). scripts/build_release.py packages only its ROOT_DIRS whitelist.
        dev_only = {'.agents', '.codex', 'apps', 'experiments', 'graphify-out', 'wiki'}
        release = (ROOT / 'scripts' / 'build_release.py').read_text(encoding='utf-8')
        for name in dev_only:
            self.assertNotIn('"' + name + '"', release.split('ROOT_DIRS', 1)[1].split('\n', 1)[0])
        allowed |= dev_only
        # Check distributable working files, not ignored DB backups, logs or caches.
        result = subprocess.run(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'],
                                cwd=ROOT, check=True, stdout=subprocess.PIPE)
        names = {name.decode('utf-8').split('/')[0] for name in result.stdout.split(b'\0') if name}
        names = {name for name in names if (ROOT / name).exists()}
        for name in names:
            self.assertIn(name, allowed, f"Unexpected root file or directory: {name}")

if __name__ == '__main__':
    unittest.main()
