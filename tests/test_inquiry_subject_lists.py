"""O8: the inquiry subject list is the same elementary list everywhere."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

ELEMENTARY = ("국어", "수학", "사회", "과학", "영어", "도덕", "실과", "체육", "음악", "미술",
              "바른 생활", "슬기로운 생활", "즐거운 생활")
SECONDARY_NAMES = ("물리", "화학", "생명과학", "지구과학", "통합사회", "통합과학", "한국사", "역사", "지리",
                   "윤리", "기술·가정", "기술가정", "정보", "한문", "제2외국어", "일본어", "중국어", "보건")


def essay_subject_options():
    with open(os.path.join(ROOT, "학생용_프로그램", "essay.js"), encoding="utf-8-sig") as handle:
        source = handle.read()
    match = re.search(r"const SUBJECT_OPTIONS = \[([^\]]*)\];", source)
    if not match:
        raise AssertionError("SUBJECT_OPTIONS not found in essay.js")
    return tuple(re.findall(r"'([^']*)'", match.group(1)))


class InquirySubjectListTests(unittest.TestCase):
    def test_cloud_and_local_lists_match_each_other_and_the_shared_lists(self):
        from cloud import inquiry_service as cloud_inquiry
        from cloud.game_content_shares import SUBJECTS
        from 서버 import inquiry_service as local_inquiry

        self.assertIsInstance(cloud_inquiry.INQUIRY_SUBJECTS, tuple)
        self.assertIsInstance(local_inquiry.INQUIRY_SUBJECTS, tuple)
        self.assertEqual(cloud_inquiry.INQUIRY_SUBJECTS, ELEMENTARY)
        self.assertEqual(local_inquiry.INQUIRY_SUBJECTS, cloud_inquiry.INQUIRY_SUBJECTS)
        self.assertEqual(essay_subject_options(), ELEMENTARY)
        self.assertEqual(tuple(SUBJECTS), ELEMENTARY)
        self.assertEqual(cloud_inquiry.DEFAULT_INQUIRY_SUBJECT, "과학")
        self.assertEqual(local_inquiry.DEFAULT_INQUIRY_SUBJECT, "과학")

    def test_no_secondary_school_subjects(self):
        from cloud import inquiry_service as cloud_inquiry
        from 서버 import inquiry_service as local_inquiry

        for module in (cloud_inquiry, local_inquiry):
            for name in SECONDARY_NAMES:
                self.assertNotIn(name, module.INQUIRY_SUBJECTS)
            self.assertEqual(len(module.INQUIRY_SUBJECTS), 13)

    def test_inquiry_subject_helper(self):
        from cloud import inquiry_service as cloud_inquiry
        from 서버 import inquiry_service as local_inquiry

        for module in (cloud_inquiry, local_inquiry):
            with self.subTest(module=module.__name__):
                self.assertEqual(module._inquiry_subject("사회"), "사회")
                self.assertEqual(module._inquiry_subject("  즐거운 생활 "), "즐거운 생활")
                for value in (None, "", " ", "물리", 1, ["사회"], "사회과"):
                    self.assertIsNone(module._inquiry_subject(value))


if __name__ == "__main__":
    unittest.main()
