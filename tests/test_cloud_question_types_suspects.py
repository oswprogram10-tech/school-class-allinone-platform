"""Regression tests for cloud/question_types.py validation edge cases."""

from __future__ import annotations

import unittest

from cloud.question_types import QuestionValidationError, validate_question_config


def _matching_config(pairs):
    return {
        "left_items": [{"id": "a1", "text": "가"}, {"id": "a2", "text": "나"}],
        "right_items": [{"id": "b9", "text": "다"}, {"id": "b8", "text": "라"}],
        "pairs": pairs,
        "points_per_pair": 2,
    }


class MatchingPairsNotAListTest(unittest.TestCase):
    def test_non_list_pairs_raise_validation_error(self):
        for bad in ("abc", 5, {"a": 1}, None):
            with self.subTest(pairs=bad):
                with self.assertRaises(QuestionValidationError) as ctx:
                    validate_question_config("matching", _matching_config(bad))
                self.assertEqual(str(ctx.exception), "연결 정답 쌍을 2개 이상 설정해 주세요.")


if __name__ == "__main__":
    unittest.main()
