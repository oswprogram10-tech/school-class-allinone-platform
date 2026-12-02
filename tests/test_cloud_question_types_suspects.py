"""Regression tests for cloud/question_types.py validation edge cases."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

from cloud.question_types import QuestionValidationError, validate_question_config

ROOT = Path(__file__).resolve().parents[1]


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


class FillInBlankMissingTokenTest(unittest.TestCase):
    SCRIPT = (
        "from cloud.question_types import validate_question_config, QuestionValidationError\n"
        "cfg = {'blanks': [{'id': 'b%d' % i, 'canonical_answer': 'x'} for i in range(1, 5)]}\n"
        "try:\n"
        "    validate_question_config('fill_in_blank', cfg, '본문에 빈칸이 없습니다')\n"
        "except QuestionValidationError as e:\n"
        "    print(e)\n"
    )

    def _message(self, seed):
        env = dict(os.environ, PYTHONHASHSEED=str(seed))
        out = subprocess.run(
            [sys.executable, "-B", "-c", self.SCRIPT],
            cwd=str(ROOT), env=env, capture_output=True, text=True, check=True,
        )
        return out.stdout.strip()

    def test_message_names_first_blank_regardless_of_hash_seed(self):
        for seed in (1, 2, 3, 4, 5):
            with self.subTest(seed=seed):
                self.assertIn("'[[blank:b1]]'", self._message(seed))


if __name__ == "__main__":
    unittest.main()
