import unittest
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent

class TestUnifiedHub(unittest.TestCase):
    def setUp(self):
        with open(ROOT / '교사용_프로그램' / 'index.html', encoding='utf-8') as f:
            self.teacher_html = f.read()
        with open(ROOT / '학생용_프로그램' / 'index.html', encoding='utf-8') as f:
            self.student_html = f.read()

    def test_teacher_unified_modal_and_tabs(self):
        self.assertIn('id="unifiedGameHubModal"', self.teacher_html)
        self.assertIn('openUnifiedGameHubModal()', self.teacher_html)
        for tab in ['minigame', 'alley8', 'donut', 'pico']:
            self.assertIn(f'id="hubTabBtn_{tab}"', self.teacher_html)
            self.assertIn(f'id="hubPane_{tab}"', self.teacher_html)
            self.assertIn(f"switchGameHubTab('{tab}')", self.teacher_html)

        # Check aliases
        self.assertIn('function openGameHubModal()', self.teacher_html)
        self.assertIn('function openAlley8Modal()', self.teacher_html)
        self.assertIn('function openDonutModal()', self.teacher_html)
        self.assertIn('function openPicoModal()', self.teacher_html)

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
            '8번_골목', 'tests', '게임_서버', '교사용_프로그램', '서버',
            '스마트_도넛_카운티', '피코_파크', '학생용_프로그램',
            '.git', '.github', '.gitattributes', '.gitignore', 'launch.py', 'README.md', 'START.bat'
        }
        for item in ROOT.iterdir():
            self.assertIn(item.name, allowed, f"Unexpected root file or directory: {item.name}")

if __name__ == '__main__':
    unittest.main()
