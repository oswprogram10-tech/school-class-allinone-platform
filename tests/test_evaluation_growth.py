import unittest

from cloud.evaluation_growth import validate_school_record_guidelines


class SchoolRecordGuidelineTests(unittest.TestCase):
    def test_returns_advisory_for_dogmatic_expressions(self):
        warnings = validate_school_record_guidelines("학생은 완벽히 이해하고 성실히 참여함.")
        self.assertEqual(len(warnings), 2)
        self.assertTrue(all("구체적 관찰·수행 사실" in warning for warning in warnings))

    def test_neutral_text_and_empty_input_have_no_warnings(self):
        self.assertEqual(validate_school_record_guidelines("자료를 비교해 차이를 설명함."), [])
        self.assertEqual(validate_school_record_guidelines(""), [])


if __name__ == "__main__":
    unittest.main()
