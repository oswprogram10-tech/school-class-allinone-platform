"""Build patches fail loudly instead of silently skipping a moved anchor."""
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.firebase_prepare import prepare

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIRS = ("교사용_프로그램", "학생용_프로그램", "게임_서버", "서버/installed_modules", "cloud/site", "cloud/game-origin")
SOURCE_FILES = ("cloud/game_origin.json",)


def copy_sources(destination):
    for relative in SOURCE_DIRS:
        shutil.copytree(ROOT / relative, destination / relative,
                        ignore=shutil.ignore_patterns("node_modules", "__pycache__"))
    for relative in SOURCE_FILES:
        shutil.copy2(ROOT / relative, destination / relative)
    (destination / "dist").mkdir(parents=True, exist_ok=True)
    return destination


class BuildPatchAnchorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / "dist").mkdir(exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(dir=ROOT / "dist")
        cls.output = Path(cls.temp.name) / "bundle"

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_current_sources_build_without_missing_anchor(self):
        prepare(ROOT, self.output)
        self.assertTrue((self.output / "hosting/교사용_프로그램/essay-app.js").is_file())
        self.assertTrue((self.output / "hosting/학생용_프로그램/essay-app.js").is_file())

    def test_missing_essay_anchor_fails_build(self):
        with tempfile.TemporaryDirectory() as temp:
            copy = copy_sources(Path(temp) / "source")
            essay = copy / "학생용_프로그램/essay.js"
            source = essay.read_text(encoding="utf-8")
            essay.write_text(source.replace("async function render(view=currentView) {",
                                            "async function render(view=currentView){"),
                             encoding="utf-8")
            with self.assertRaises(ValueError) as raised:
                prepare(copy, copy / "dist/bundle")
            self.assertIn("Build patch anchor missing", str(raised.exception))

    def test_missing_student_page_anchor_fails_build(self):
        with tempfile.TemporaryDirectory() as temp:
            copy = copy_sources(Path(temp) / "source")
            page = copy / "학생용_프로그램/essay.html"
            source = page.read_text(encoding="utf-8")
            page.write_text(source.replace('<label>접속 코드<input',
                                           '<label>바뀐 접속 코드<input'),
                            encoding="utf-8")
            with self.assertRaises(ValueError) as raised:
                prepare(copy, copy / "dist/bundle")
            self.assertIn("Build patch anchor missing", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
