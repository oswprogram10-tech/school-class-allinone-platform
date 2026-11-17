"""The downloadable curriculum example must pass both curriculum validators."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from cloud.curriculum_data import CurriculumDataService
from 서버.essay_service import EssayService

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / '학생용_프로그램' / 'essay-curriculum.js'


def example_package():
    text = SOURCE.read_text(encoding='utf-8')
    match = re.search(r'/\*CURRICULUM_EXAMPLE_START\*/(.*?)/\*CURRICULUM_EXAMPLE_END\*/', text, re.S)
    assert match, 'example markers not found in essay-curriculum.js'
    return json.loads(match.group(1))


class CurriculumExampleTests(unittest.TestCase):
    def test_example_shape_and_labels(self):
        package = example_package()
        self.assertIn('공식 자료 아님', package['release']['title'])
        self.assertTrue(2 <= len(package['standards']) <= 3)
        for item in package['standards']:
            self.assertRegex(item['code'], r'^\[예시\d{2}\]$')

    def test_cloud_validator_accepts_example(self):
        result = CurriculumDataService.curriculum_package(None, example_package())
        self.assertEqual(len(result['standards']), len(example_package()['standards']))

    def test_lan_validator_accepts_example(self):
        (ROOT / 'tests' / 'tmp').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'tests' / 'tmp') as folder:
            store = EssayService(Path(folder) / 'assessment.sqlite3')
            result = store.curriculum_package(example_package())
        self.assertEqual(len(result['standards']), len(example_package()['standards']))


if __name__ == '__main__':
    unittest.main()
