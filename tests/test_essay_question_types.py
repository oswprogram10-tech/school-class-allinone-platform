"""Tests for Think-Growing (생각쑥쑥) expanded question types.

Verifies:
1. Config validation (true_false, multiple_choice, matching, ordering, short_answer, fill_in_blank).
2. Student projection sanitization (never leak answer keys, acceptable answers, or unscrambled pairs).
3. Server-side auto-grading (scoring accuracy, partial scores, normalization).
4. End-to-end SQLite workflow with auto-grading draft confidentiality until teacher publication.
"""

from __future__ import annotations

import json
import hashlib
import os
import tempfile
import unittest
from pathlib import Path

from 서버.essay_questions import (
    QUESTION_TYPES,
    QuestionValidationError,
    auto_grade_answer,
    canonicalize_matching_pairs,
    format_answer_body,
    get_matching_student_id_maps,
    normalize_text,
    project_matching_pairs_for_student,
    sanitize_question_for_student,
    validate_question_config,
)
from 서버.essay_service import EssayError, EssayService


MATCHING_ID_TEST_SECRET = b"test-only-matching-id-secret-32-bytes"


class TestQuestionTypesUnit(unittest.TestCase):
    def test_question_types_constant(self):
        self.assertEqual(len(QUESTION_TYPES), 7)
        self.assertIn("essay", QUESTION_TYPES)
        self.assertIn("true_false", QUESTION_TYPES)
        self.assertIn("multiple_choice", QUESTION_TYPES)
        self.assertIn("matching", QUESTION_TYPES)
        self.assertIn("ordering", QUESTION_TYPES)
        self.assertIn("short_answer", QUESTION_TYPES)
        self.assertIn("fill_in_blank", QUESTION_TYPES)

    def test_normalize_text(self):
        self.assertEqual(normalize_text("  사과  "), "사과")
        self.assertEqual(normalize_text("Apple   Pie "), "apple pie")
        self.assertEqual(normalize_text("A\u00A0B"), "a b")  # non-breaking space

    # 1. True / False (진위형)
    def test_true_false_validation(self):
        valid = validate_question_config("true_false", {"correct_answer": True, "max_score": 10}, "문장")
        self.assertTrue(valid["correct_answer"])
        self.assertEqual(valid["max_score"], 10)

        with self.assertRaises(QuestionValidationError):
            validate_question_config("true_false", {}, "문장")
        with self.assertRaises(QuestionValidationError):
            validate_question_config("true_false", {"correct_answer": "yes"}, "문장")

    def test_true_false_sanitization(self):
        prob = {
            "id": "p1",
            "question_type": "true_false",
            "question_config": {
                "correct_answer": True,
                "explanation": "비밀 해설",
                "max_score": 5,
            },
        }
        safe = sanitize_question_for_student(prob, "student1", "assign1")
        self.assertNotIn("correct_answer", safe["question_config"])
        self.assertNotIn("explanation", safe["question_config"])
        self.assertEqual(safe["question_config"]["max_score"], 5)

    def test_true_false_grading(self):
        cfg = {"correct_answer": True, "max_score": 5}
        g_correct = auto_grade_answer("true_false", cfg, {"selected": True})
        self.assertTrue(g_correct["is_correct"])
        self.assertEqual(g_correct["score"], 5)

        g_wrong = auto_grade_answer("true_false", cfg, {"selected": False})
        self.assertFalse(g_wrong["is_correct"])
        self.assertEqual(g_wrong["score"], 0)

        # Body fallback
        g_body = auto_grade_answer("true_false", cfg, None, "참")
        self.assertTrue(g_body["is_correct"])

    # 2. Multiple Choice (선다형)
    def test_multiple_choice_validation(self):
        cfg = {
            "options": [{"id": "o1", "text": "선택 1"}, {"id": "o2", "text": "선택 2"}],
            "correct_option_id": "o1",
            "max_score": 5,
        }
        valid = validate_question_config("multiple_choice", cfg, "문제")
        self.assertEqual(valid["correct_option_id"], "o1")

        # Invalid: option count < 2
        with self.assertRaises(QuestionValidationError):
            validate_question_config("multiple_choice", {"options": [{"id": "o1", "text": "1"}], "correct_option_id": "o1"}, "문제")
        # Invalid: invalid correct_option_id
        with self.assertRaises(QuestionValidationError):
            validate_question_config("multiple_choice", {"options": [{"id": "o1", "text": "1"}, {"id": "o2", "text": "2"}], "correct_option_id": "o99"}, "문제")

    def test_multiple_choice_sanitization(self):
        prob = {
            "id": "p2",
            "question_type": "multiple_choice",
            "question_config": {
                "options": [
                    {"id": "o1", "text": "정답 보기"},
                    {"id": "o2", "text": "오답 보기 1"},
                    {"id": "o3", "text": "오답 보기 2"},
                ],
                "correct_option_id": "o1",
                "explanation": "해설",
                "max_score": 5,
            },
        }
        safe = sanitize_question_for_student(prob, "student1", "assign1")
        self.assertNotIn("correct_option_id", safe["question_config"])
        self.assertNotIn("explanation", safe["question_config"])
        self.assertEqual(len(safe["question_config"]["options"]), 3)

    def test_multiple_choice_grading(self):
        cfg = {"correct_option_id": "o2", "max_score": 5}
        g_correct = auto_grade_answer("multiple_choice", cfg, {"selected_option_id": "o2"})
        self.assertTrue(g_correct["is_correct"])
        self.assertEqual(g_correct["score"], 5)

        g_wrong = auto_grade_answer("multiple_choice", cfg, {"selected_option_id": "o1"})
        self.assertFalse(g_wrong["is_correct"])
        self.assertEqual(g_wrong["score"], 0)

    # 3. Matching (연결형)
    def test_matching_validation(self):
        cfg = {
            "left_items": [{"id": "L1", "text": "사자"}, {"id": "L2", "text": "고래"}],
            "right_items": [{"id": "R1", "text": "육지"}, {"id": "R2", "text": "바다"}],
            "pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}],
            "points_per_pair": 3,
        }
        valid = validate_question_config("matching", cfg, "문제")
        self.assertEqual(valid["max_score"], 6)
        # Anti-leak: Correlating L1-R1, L2-R2 must be automatically remapped to opaque IDs
        l_ids = [it["id"] for it in valid["left_items"]]
        r_ids = [it["id"] for it in valid["right_items"]]
        self.assertNotIn("L1", l_ids)
        self.assertNotIn("R1", r_ids)
        pair_l = [p["left_id"] for p in valid["pairs"]]
        pair_r = [p["right_id"] for p in valid["pairs"]]
        self.assertEqual(set(pair_l), set(l_ids))
        self.assertEqual(set(pair_r), set(r_ids))

        # Disallow max_score less than total_pair_points
        with self.assertRaises(QuestionValidationError):
            validate_question_config("matching", {**cfg, "max_score": 4}, "문제")

    def test_matching_sanitization(self):
        prob = {
            "id": "p3",
            "question_type": "matching",
            "question_config": {
                "left_items": [{"id": "L1", "text": "사자"}, {"id": "L2", "text": "고래"}],
                "right_items": [{"id": "R1", "text": "육지"}, {"id": "R2", "text": "바다"}],
                "pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}],
                "points_per_pair": 3,
            },
        }
        safe = sanitize_question_for_student(prob, "student1", "assign1", MATCHING_ID_TEST_SECRET)
        self.assertNotIn("pairs", safe["question_config"])
        left_items = safe["question_config"]["left_items"]
        right_items = safe["question_config"]["right_items"]
        self.assertEqual(len(left_items), 2)
        self.assertEqual(len(right_items), 2)

        # Anti-leak: legacy correlating IDs L1/L2 and R1/R2 must never leak to student
        l_ids = [it["id"] for it in left_items]
        r_ids = [it["id"] for it in right_items]
        self.assertNotIn("L1", l_ids)
        self.assertNotIn("L2", l_ids)
        self.assertNotIn("R1", r_ids)
        self.assertNotIn("R2", r_ids)
        for lid in l_ids:
            self.assertTrue(lid.startswith("sl_"))
        for rid in r_ids:
            self.assertTrue(rid.startswith("sr_"))

    def test_matching_legacy_correlation_attack_prevention(self):
        # Teacher problem stored in database with correlating legacy IDs
        prob = {
            "id": "legacy_prob_42",
            "question_type": "matching",
            "question_config": {
                "left_items": [{"id": "L1", "text": "사자"}, {"id": "L2", "text": "고래"}],
                "right_items": [{"id": "R1", "text": "육지"}, {"id": "R2", "text": "바다"}],
                "pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}],
                "points_per_pair": 2,
                "max_score": 4,
            },
        }
        student_id = "student_malicious"
        assignment_id = "assign_legacy"

        # 1. Student receives sanitized question
        safe = sanitize_question_for_student(prob, student_id=student_id, assignment_id=assignment_id,
                                             matching_id_secret=MATCHING_ID_TEST_SECRET)
        cfg = safe["question_config"]
        s_left = cfg["left_items"]
        s_right = cfg["right_items"]

        # Assert no legacy IDs in student payload
        left_ids = {it["id"] for it in s_left}
        right_ids = {it["id"] for it in s_right}
        self.assertNotIn("L1", left_ids)
        self.assertNotIn("L2", left_ids)
        self.assertNotIn("R1", right_ids)
        self.assertNotIn("R2", right_ids)

        # Canonical IDs are private server keys; sending guessed legacy IDs must not be accepted.
        with self.assertRaises(QuestionValidationError):
            canonicalize_matching_pairs(
                [{"left_id": "L1", "right_id": "R1"}], prob["question_config"],
                student_id=student_id, assignment_id=assignment_id, problem_id=prob["id"],
                id_secret=MATCHING_ID_TEST_SECRET,
            )

        # The former public SHA-256 construction is reproducible from request IDs;
        # it must no longer match the server-issued opaque identifiers.
        guessed_left = "sl_" + hashlib.sha256(
            f"{assignment_id}:{student_id}:{prob['id']}:left:L1".encode()
        ).hexdigest()[:10]
        guessed_right = "sr_" + hashlib.sha256(
            f"{assignment_id}:{student_id}:{prob['id']}:right:R1".encode()
        ).hexdigest()[:10]
        self.assertNotIn(guessed_left, {item["id"] for item in s_left})
        self.assertNotIn(guessed_right, {item["id"] for item in s_right})
        with self.assertRaises(QuestionValidationError):
            canonicalize_matching_pairs(
                [{"left_id": guessed_left, "right_id": guessed_right}], prob["question_config"],
                student_id=student_id, assignment_id=assignment_id, problem_id=prob["id"],
                id_secret=MATCHING_ID_TEST_SECRET,
            )

        # 2. Correlation attack: student attempts to correlate item IDs or wrong pairs
        lion_item = next(it for it in s_left if it["text"] == "사자")
        sea_item = next(it for it in s_right if it["text"] == "바다")  # wrong semantic match
        attack_wrong_pairs = [{"left_id": lion_item["id"], "right_id": sea_item["id"]}]
        g_wrong = auto_grade_answer(
            "matching", prob["question_config"], {"pairs": attack_wrong_pairs},
            student_id=student_id, assignment_id=assignment_id, problem_id=prob["id"],
            matching_id_secret=MATCHING_ID_TEST_SECRET,
        )
        self.assertEqual(g_wrong["score"], 0)
        self.assertFalse(g_wrong["is_correct"])

        # 3. Legitimate student answer: connects '사자' to '육지' and '고래' to '바다'
        whale_item = next(it for it in s_left if it["text"] == "고래")
        land_item = next(it for it in s_right if it["text"] == "육지")
        correct_student_pairs = [
            {"left_id": lion_item["id"], "right_id": land_item["id"]},
            {"left_id": whale_item["id"], "right_id": sea_item["id"]},
        ]
        g_correct = auto_grade_answer(
            "matching", prob["question_config"], {"pairs": correct_student_pairs},
            student_id=student_id, assignment_id=assignment_id, problem_id=prob["id"],
            matching_id_secret=MATCHING_ID_TEST_SECRET,
        )
        self.assertEqual(g_correct["score"], 4)
        self.assertTrue(g_correct["is_correct"])

        # 4. Canonicalization: student opaque pairs canonicalize back to L1-R1, L2-R2 for teacher & persistence
        canon_pairs = canonicalize_matching_pairs(
            correct_student_pairs, prob["question_config"],
            student_id=student_id, assignment_id=assignment_id, problem_id=prob["id"],
            id_secret=MATCHING_ID_TEST_SECRET,
        )
        self.assertEqual(
            {p["left_id"]: p["right_id"] for p in canon_pairs},
            {"L1": "R1", "L2": "R2"}
        )

        # 5. Draft projection: canonical draft pairs project back cleanly to student opaque IDs for UI dropdown restore
        projected = project_matching_pairs_for_student(
            canon_pairs, prob["question_config"],
            student_id=student_id, assignment_id=assignment_id, problem_id=prob["id"],
            id_secret=MATCHING_ID_TEST_SECRET,
        )
        self.assertEqual(
            {p["left_id"]: p["right_id"] for p in projected},
            {lion_item["id"]: land_item["id"], whale_item["id"]: sea_item["id"]}
        )

    def test_matching_grading(self):
        cfg = {
            "pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}],
            "points_per_pair": 3,
            "max_score": 6,
        }
        # Both correct
        with self.assertRaises(QuestionValidationError):
            auto_grade_answer("matching", cfg, {"pairs": [{"left_id": "L1", "right_id": "R1"}]}, matching_id_secret=MATCHING_ID_TEST_SECRET)
        g_all = auto_grade_answer("matching", cfg, {"pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}]}, allow_canonical_matching_ids=True, matching_id_secret=MATCHING_ID_TEST_SECRET)
        self.assertTrue(g_all["is_correct"])
        self.assertEqual(g_all["score"], 6)

        # 1 correct partial score
        g_part = auto_grade_answer("matching", cfg, {"pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R1"}]}, allow_canonical_matching_ids=True, matching_id_secret=MATCHING_ID_TEST_SECRET)
        self.assertFalse(g_part["is_correct"])
        self.assertEqual(g_part["score"], 3)

        # Score capped at max_score
        cfg_capped = {
            "pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}],
            "points_per_pair": 4,
            "max_score": 5,
        }
        g_capped = auto_grade_answer("matching", cfg_capped, {"pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}]}, allow_canonical_matching_ids=True, matching_id_secret=MATCHING_ID_TEST_SECRET)
        self.assertEqual(g_capped["score"], 5)

    # 4. Ordering (배열형)
    def test_ordering_validation(self):
        cfg = {
            "items": [{"id": "i1", "text": "씨앗"}, {"id": "i2", "text": "싹"}, {"id": "i3", "text": "꽃"}],
            "max_score": 5,
        }
        valid = validate_question_config("ordering", cfg, "문제")
        self.assertEqual(len(valid["items"]), 3)

    def test_ordering_sanitization(self):
        prob = {
            "id": "p4",
            "question_type": "ordering",
            "question_config": {
                "items": [{"id": "i1", "text": "1단계"}, {"id": "i2", "text": "2단계"}, {"id": "i3", "text": "3단계"}],
                "max_score": 5,
            },
        }
        safe = sanitize_question_for_student(prob, "student1", "assign1")
        # Shuffled order must not be identical to original answer sequence
        student_ids = [it["id"] for it in safe["question_config"]["items"]]
        self.assertNotEqual(student_ids, ["i1", "i2", "i3"])

    def test_ordering_grading(self):
        cfg = {
            "items": [{"id": "i1", "text": "1단계"}, {"id": "i2", "text": "2단계"}, {"id": "i3", "text": "3단계"}],
            "max_score": 5,
        }
        g_correct = auto_grade_answer("ordering", cfg, {"ordered_ids": ["i1", "i2", "i3"]})
        self.assertTrue(g_correct["is_correct"])
        self.assertEqual(g_correct["score"], 5)

        g_wrong = auto_grade_answer("ordering", cfg, {"ordered_ids": ["i2", "i1", "i3"]})
        self.assertFalse(g_wrong["is_correct"])
        self.assertEqual(g_wrong["score"], 0)

    # 5. Short Answer (단답형)
    def test_short_answer_validation(self):
        cfg = {
            "canonical_answer": "광합성",
            "acceptable_answers": ["빛합성", " photosynthesis "],
            "max_score": 4,
            "case_sensitive": True,
        }
        valid = validate_question_config("short_answer", cfg, "문제")
        self.assertEqual(valid["canonical_answer"], "광합성")
        self.assertIn("빛합성", valid["acceptable_answers"])
        self.assertTrue(valid["case_sensitive"])

    def test_short_answer_sanitization(self):
        prob = {
            "id": "p5",
            "question_type": "short_answer",
            "question_config": {
                "canonical_answer": "광합성",
                "acceptable_answers": ["빛합성"],
                "explanation": "식물이 빛을 이용해 양분을 만드는 과정",
                "max_score": 4,
                "case_sensitive": True,
            },
        }
        safe = sanitize_question_for_student(prob, "student1", "assign1")
        self.assertNotIn("canonical_answer", safe["question_config"])
        self.assertNotIn("acceptable_answers", safe["question_config"])
        self.assertNotIn("explanation", safe["question_config"])
        self.assertTrue(safe["question_config"]["case_sensitive"])

    def test_short_answer_grading(self):
        cfg = {
            "canonical_answer": "광합성",
            "acceptable_answers": ["photosynthesis"],
            "max_score": 4,
        }
        # Exact canonical
        g1 = auto_grade_answer("short_answer", cfg, {"text": "광합성"})
        self.assertTrue(g1["is_correct"])
        self.assertEqual(g1["score"], 4)

        # Acceptable with whitespace & case (default case-insensitive)
        g2 = auto_grade_answer("short_answer", cfg, {"text": "  Photosynthesis  "})
        self.assertTrue(g2["is_correct"])
        self.assertEqual(g2["score"], 4)

        # Case-sensitive check: "US" vs "us"
        cfg_case = {
            "canonical_answer": "US",
            "case_sensitive": True,
            "max_score": 5,
        }
        g_exact = auto_grade_answer("short_answer", cfg_case, {"text": "US"})
        self.assertTrue(g_exact["is_correct"])
        self.assertEqual(g_exact["score"], 5)

        g_lower = auto_grade_answer("short_answer", cfg_case, {"text": "us"})
        self.assertFalse(g_lower["is_correct"])
        self.assertEqual(g_lower["score"], 0)
        self.assertTrue(g_lower["review_needed"])

        # Incorrect
        g3 = auto_grade_answer("short_answer", cfg, {"text": "호흡"})
        self.assertFalse(g3["is_correct"])
        self.assertEqual(g3["score"], 0)
        self.assertTrue(g3["review_needed"])

    # 6. Fill in Blank (괄호형 빈칸)
    def test_fill_in_blank_validation(self):
        body = "식물은 잎에서 [[blank:b1]]을(를) 흡수하고 [[blank:b2]]을(를) 방출합니다."
        cfg = {
            "blanks": [
                {"id": "b1", "canonical_answer": "이산화탄소", "max_score": 2},
                {"id": "b2", "canonical_answer": "산소", "max_score": 3},
            ],
        }
        valid = validate_question_config("fill_in_blank", cfg, body)
        self.assertEqual(valid["max_score"], 5)

        # Missing token in body
        with self.assertRaises(QuestionValidationError):
            validate_question_config("fill_in_blank", cfg, "빈칸 없는 본문")

    def test_fill_in_blank_sanitization(self):
        prob = {
            "id": "p6",
            "question_type": "fill_in_blank",
            "question_config": {
                "blanks": [
                    {"id": "b1", "canonical_answer": "이산화탄소", "acceptable_answers": ["탄산가스"], "max_score": 2},
                    {"id": "b2", "canonical_answer": "산소", "acceptable_answers": ["O2"], "max_score": 3},
                ],
                "max_score": 5,
            },
        }
        safe = sanitize_question_for_student(prob, "student1", "assign1")
        for b in safe["question_config"]["blanks"]:
            self.assertNotIn("canonical_answer", b)
            self.assertNotIn("acceptable_answers", b)
            self.assertIn("max_score", b)

    def test_fill_in_blank_grading(self):
        cfg = {
            "blanks": [
                {"id": "b1", "canonical_answer": "이산화탄소", "acceptable_answers": ["탄산가스"], "max_score": 2},
                {"id": "b2", "canonical_answer": "산소", "acceptable_answers": ["o2"], "max_score": 3},
            ],
            "max_score": 5,
        }
        # All correct
        g_all = auto_grade_answer("fill_in_blank", cfg, {"blanks": {"b1": "탄산가스", "b2": "O2"}})
        self.assertTrue(g_all["is_correct"])
        self.assertEqual(g_all["score"], 5)

        # Partial correct
        g_part = auto_grade_answer("fill_in_blank", cfg, {"blanks": {"b1": "이산화탄소", "b2": "질소"}})
        self.assertFalse(g_part["is_correct"])
        self.assertEqual(g_part["score"], 2)

    def test_ordering_opaque_id_generation_prevents_leak(self):
        # Even if items are submitted with sequential IDs (item_1, seq_2, 3) or missing IDs,
        # validate_question_config MUST generate non-sequential opaque IDs to prevent leak.
        cfg = {
            "items": [
                {"id": "item_1", "text": "아침"},
                {"id": "item_2", "text": "점심"},
                {"id": "item_3", "text": "저녁"},
            ],
            "points": 5,
        }
        valid = validate_question_config("ordering", cfg, "하루 일과 순서")
        ids = [it["id"] for it in valid["items"]]
        self.assertEqual(len(ids), 3)
        for iid in ids:
            self.assertTrue(iid.startswith("ord_"))
            self.assertFalse(iid in {"item_1", "item_2", "item_3", "1", "2", "3"})
        self.assertEqual(len(set(ids)), 3)

    def test_matching_editor_pair_rows_synthesis(self):
        # Teacher editor sends pairs with left_text & right_text
        cfg = {
            "pairs": [
                {"left_text": "해", "right_text": "낮"},
                {"left_text": "달", "right_text": "밤"},
            ],
            "points": 3,
        }
        valid = validate_question_config("matching", cfg, "짝짓기")
        self.assertIn("left_items", valid)
        self.assertIn("right_items", valid)
        self.assertEqual(len(valid["left_items"]), 2)
        self.assertEqual(len(valid["right_items"]), 2)
        self.assertEqual(len(valid["pairs"]), 2)
        self.assertEqual(valid["points_per_pair"], 3)
        self.assertEqual(valid["max_score"], 6)

    def test_fill_in_blank_parentheses_tolerance(self):
        # Problem body with (      ) blanks instead of [[blank:b1]]
        body = "물은 0도에서 (      )가 되고, 100도에서 (      )가 됩니다."
        cfg = {
            "blanks": [
                {"id": "b1", "canonical_answer": "얼음", "points": 4},
                {"id": "b2", "canonical_answer": "수증기", "points": 6},
            ]
        }
        valid = validate_question_config("fill_in_blank", cfg, body)
        self.assertEqual(valid["max_score"], 10)
        self.assertEqual(len(valid["blanks"]), 2)

    def test_points_field_fallback(self):
        # Editor points field must fall back properly to max_score across types
        tf_valid = validate_question_config("true_false", {"correct_answer": True, "points": 7})
        self.assertEqual(tf_valid["max_score"], 7)

        mc_valid = validate_question_config("multiple_choice", {
            "options": [{"id": "o1", "text": "A"}, {"id": "o2", "text": "B"}],
            "correct_option_id": "o1",
            "points": 8
        })
        self.assertEqual(mc_valid["max_score"], 8)

        sa_valid = validate_question_config("short_answer", {"canonical_answer": "단답", "points": 9})
        self.assertEqual(sa_valid["max_score"], 9)


class TestQuestionWorkflowIntegration(unittest.TestCase):
    def setUp(self):
        (Path(__file__).resolve().parent / "tmp").mkdir(exist_ok=True)
        self.temp_dir = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent / "tmp")
        self.db_path = Path(self.temp_dir.name) / "test_essay.sqlite3"
        self.service = EssayService(self.db_path)
        self.service.create_user("t", "teacher", "김교사")
        self.class_id = self.service.new_class("t", {"name": "4학년 1반", "grade": "4", "section": "1"})["id"]
        self.student = self.service.student("t", {"class_id": self.class_id, "name": "이학생", "number": "1"})
        self.sid = self.student["id"]

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_mc_creation_student_solve_auto_grade_privacy(self):
        # 1. Teacher creates Multiple Choice question without manual rubrics
        p = self.service.problem("t", {
            "problem": {
                "title": "식물의 광합성 기체",
                "subject": "과학",
                "body": "광합성에 필요한 기체는 무엇일까요?",
                "question_type": "multiple_choice",
                "question_config": {
                    "options": [
                        {"id": "opt_co2", "text": "이산화탄소"},
                        {"id": "opt_o2", "text": "산소"},
                        {"id": "opt_n2", "text": "질소"},
                    ],
                    "correct_option_id": "opt_co2",
                    "max_score": 10,
                    "explanation": "식물은 이산화탄소를 흡수하여 양분을 만듭니다.",
                },
            },
        })
        # 2. Teacher publishes assignment
        assign = self.service.assignment("t", {
            "problem_id": p["id"],
            "class_id": self.class_id,
        })
        aid = assign["id"]

        # 3. Student fetches detail -> verify answer key is scrubbed
        detail = self.service.detail(self.sid, aid)
        self.assertEqual(detail["problem"]["question_type"], "multiple_choice")
        safe_cfg = detail["problem"]["question_config"]
        self.assertNotIn("correct_option_id", safe_cfg)
        self.assertNotIn("explanation", safe_cfg)
        self.assertEqual(safe_cfg["max_score"], 10)
        self.assertEqual(len(safe_cfg["options"]), 3)

        # 4. Student submits correct answer
        save_res = self.service.save(self.sid, {
            "assignment_id": aid,
            "structured_answer": {"selected_option_id": "opt_co2"},
            "expected_version": 0,
            "submit": True,
        })
        self.assertEqual(save_res["status"], "submitted")

        # 5. Verify confidentiality: student result is NOT yet public
        detail_after = self.service.detail(self.sid, aid)
        self.assertIsNone(detail_after["result"], "Auto-graded score must remain private until teacher confirmation")

        # 6. Teacher inspects submissions -> auto-grading draft is visible to teacher
        subs = self.service.submissions("t", aid)
        st_sub = [s for s in subs["students"] if s["student_id"] == self.sid][0]
        self.assertIsNotNone(st_sub["grade"])
        self.assertTrue(st_sub["grade"]["auto_graded"])
        self.assertEqual(st_sub["grade"]["total_score"], 10)
        self.assertFalse(st_sub["grade"]["confirmed"])
        self.assertFalse(st_sub["grade"]["public"])

        # 7. Teacher confirms and publishes grading
        grade_res = self.service.grade("t", {
            "answer_version_id": st_sub["version"]["id"],
            "scores": st_sub["grade"]["scores"],
            "feedback": "훌륭합니다! 정확하게 알고 있네요.",
            "confirm": True,
        })
        self.service.publish("t", {"grading_id": grade_res["id"]})

        # 8. Student now sees published result and feedback
        detail_published = self.service.detail(self.sid, aid)
        self.assertIsNotNone(detail_published["result"])
        self.assertEqual(detail_published["result"]["total_score"], 10)
        self.assertIn("훌륭합니다", detail_published["result"]["feedback"])

    def test_true_false_workflow(self):
        p = self.service.problem("t", {
            "problem": {
                "title": "물과 얼음의 부피",
                "subject": "과학",
                "body": "물이 얼어 얼음이 되면 부피가 늘어난다.",
                "question_type": "true_false",
                "question_config": {
                    "correct_answer": True,
                    "max_score": 5,
                    "explanation": "물은 얼 때 육각 구조를 이루어 부피가 늘어납니다.",
                },
            },
        })
        aid = self.service.assignment("t", {"problem_id": p["id"], "class_id": self.class_id})["id"]
        detail = self.service.detail(self.sid, aid)
        self.assertNotIn("correct_answer", detail["problem"]["question_config"])

        # Student submits true
        self.service.save(self.sid, {
            "assignment_id": aid,
            "structured_answer": {"selected": True},
            "expected_version": 0,
            "submit": True,
        })
        subs = self.service.submissions("t", aid)
        sub = [s for s in subs["students"] if s["student_id"] == self.sid][0]
        self.assertEqual(sub["grade"]["total_score"], 5)
        self.assertTrue(sub["grade"]["auto_graded"])

    def test_matching_workflow(self):
        p = self.service.problem("t", {
            "problem": {
                "title": "동물과 서식지 연결",
                "subject": "과학",
                "body": "동물과 알맞은 서식지를 연결하세요.",
                "question_type": "matching",
                "question_config": {
                    "left_items": [{"id": "L1", "text": "낙타"}, {"id": "L2", "text": "북극곰"}],
                    "right_items": [{"id": "R1", "text": "사막"}, {"id": "R2", "text": "빙하"}],
                    "pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}],
                    "points_per_pair": 3,
                },
            },
        })
        aid = self.service.assignment("t", {"problem_id": p["id"], "class_id": self.class_id})["id"]
        detail = self.service.detail(self.sid, aid)
        self.assertNotIn("pairs", detail["problem"]["question_config"])
        left_items = detail["problem"]["question_config"]["left_items"]
        right_items = detail["problem"]["question_config"]["right_items"]
        camel_id = [it["id"] for it in left_items if it["text"] == "낙타"][0]
        bear_id = [it["id"] for it in left_items if it["text"] == "북극곰"][0]
        desert_id = [it["id"] for it in right_items if it["text"] == "사막"][0]

        # Guessed canonical IDs must be rejected before a version is persisted.
        with self.assertRaises(EssayError):
            self.service.save(self.sid, {
                "assignment_id": aid,
                "structured_answer": {"pairs": [{"left_id": "L1", "right_id": "R1"}]},
                "expected_version": 0,
                "submit": False,
            })
        self.assertIsNone(self.service.detail(self.sid, aid)["version"])

        canon_lefts = {it["text"]: it["id"] for it in p["question_config"]["left_items"]}
        canon_rights = {it["text"]: it["id"] for it in p["question_config"]["right_items"]}

        # Step A: Student saves a draft (submit=False)
        self.service.save(self.sid, {
            "assignment_id": aid,
            "structured_answer": {"pairs": [{"left_id": camel_id, "right_id": desert_id}]},
            "expected_version": 0,
            "submit": False,
        })
        # Step B: Student reloads detail; the draft must project camel_id & desert_id back to student
        draft_detail = self.service.detail(self.sid, aid)
        self.assertIsNotNone(draft_detail["version"])
        self.assertEqual(
            draft_detail["version"]["structured_answer"]["pairs"],
            [{"left_id": camel_id, "right_id": desert_id}]
        )
        # Step C: Teacher submissions view receives CANONICAL IDs
        subs_draft = self.service.submissions("t", aid)
        sub_draft = [s for s in subs_draft["students"] if s["student_id"] == self.sid][0]
        self.assertEqual(
            sub_draft["version"]["structured_answer"]["pairs"],
            [{"left_id": canon_lefts["낙타"], "right_id": canon_rights["사막"]}]
        )

        # Step D: Student updates draft and submits (version 2: camel->desert, bear->desert)
        self.service.save(self.sid, {
            "assignment_id": aid,
            "structured_answer": {"pairs": [{"left_id": camel_id, "right_id": desert_id}, {"left_id": bear_id, "right_id": desert_id}]},
            "expected_version": 1,
            "submit": True,
        })
        subs = self.service.submissions("t", aid)
        sub = [s for s in subs["students"] if s["student_id"] == self.sid][0]
        self.assertEqual(sub["grade"]["total_score"], 3)  # Partial score
        self.assertEqual(
            sub["version"]["structured_answer"]["pairs"],
            [{"left_id": canon_lefts["낙타"], "right_id": canon_rights["사막"]}, {"left_id": canon_lefts["북극곰"], "right_id": canon_rights["사막"]}]
        )

    def test_ordering_workflow(self):
        p = self.service.problem("t", {
            "problem": {
                "title": "개구리의 한살이",
                "subject": "과학",
                "body": "개구리의 성장 순서대로 나열하세요.",
                "question_type": "ordering",
                "question_config": {
                    "items": [{"id": "i1", "text": "알"}, {"id": "i2", "text": "올챙이"}, {"id": "i3", "text": "개구리"}],
                    "max_score": 6,
                },
            },
        })
        aid = self.service.assignment("t", {"problem_id": p["id"], "class_id": self.class_id})["id"]

        # Student fetches detail with randomized IDs and submits correct order
        detail = self.service.detail(self.sid, aid)
        item_by_text = {it["text"]: it["id"] for it in detail["problem"]["question_config"]["items"]}
        correct_order = [item_by_text["알"], item_by_text["올챙이"], item_by_text["개구리"]]

        self.service.save(self.sid, {
            "assignment_id": aid,
            "structured_answer": {"ordered_ids": correct_order},
            "expected_version": 0,
            "submit": True,
        })
        subs = self.service.submissions("t", aid)
        sub = [s for s in subs["students"] if s["student_id"] == self.sid][0]
        self.assertEqual(sub["grade"]["total_score"], 6)

    def test_short_answer_workflow(self):
        p = self.service.problem("t", {
            "problem": {
                "title": "물의 끓는점",
                "subject": "과학",
                "body": "1기압에서 물이 끓는 온도는 몇 도(°C)인가요?",
                "question_type": "short_answer",
                "question_config": {
                    "canonical_answer": "100",
                    "acceptable_answers": ["100도", "100℃", "100도씨"],
                    "max_score": 4,
                },
            },
        })
        aid = self.service.assignment("t", {"problem_id": p["id"], "class_id": self.class_id})["id"]

        # Student submits acceptable variant "  100도씨  "
        self.service.save(self.sid, {
            "assignment_id": aid,
            "structured_answer": {"text": "  100도씨  "},
            "expected_version": 0,
            "submit": True,
        })
        subs = self.service.submissions("t", aid)
        sub = [s for s in subs["students"] if s["student_id"] == self.sid][0]
        self.assertEqual(sub["grade"]["total_score"], 4)

    def test_fill_in_blank_workflow(self):
        p = self.service.problem("t", {
            "problem": {
                "title": "자석의 성질",
                "subject": "과학",
                "body": "자석에서 같은 극끼리는 [[blank:b1]](이)라 하고, 다른 극끼리는 [[blank:b2]](이)라 합니다.",
                "question_type": "fill_in_blank",
                "question_config": {
                    "blanks": [
                        {"id": "b1", "canonical_answer": "밀어낸다", "acceptable_answers": ["척력"], "max_score": 3},
                        {"id": "b2", "canonical_answer": "끌어당긴다", "acceptable_answers": ["인력"], "max_score": 3},
                    ],
                },
            },
        })
        aid = self.service.assignment("t", {"problem_id": p["id"], "class_id": self.class_id})["id"]

        # Student submits b1: "밀어낸다", b2: "인력" (both acceptable!)
        self.service.save(self.sid, {
            "assignment_id": aid,
            "structured_answer": {"blanks": {"b1": "밀어낸다", "b2": "인력"}},
            "expected_version": 0,
            "submit": True,
        })
        subs = self.service.submissions("t", aid)
        sub = [s for s in subs["students"] if s["student_id"] == self.sid][0]
        self.assertEqual(sub["grade"]["total_score"], 6)


# ---------------------------------------------------------------------------
# W1 golden contract: synthetic inputs whose outputs were recorded from the
# pre-extraction code at da162a997f508fa6dd87782ed996ccbed046fd61. Both the
# local and the online module path must keep producing exactly these results.
# Never regenerate the fixture to match new output; a mismatch is a behaviour
# change that needs its own review.
# ---------------------------------------------------------------------------

GOLDEN_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "question_rules_golden_w1.json"

_G_MATCH = {
    "left_items": [{"id": "L1", "text": "사자"}, {"id": "L2", "text": "고래"}],
    "right_items": [{"id": "R1", "text": "육지"}, {"id": "R2", "text": "바다"}],
    "pairs": [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}],
    "points_per_pair": 3,
    "max_score": 6,
}
_G_MC = {
    "options": [{"id": "o1", "text": "정답 보기"}, {"id": "o2", "text": "오답 보기 1"}, {"id": "o3", "text": "오답 보기 2"}],
    "correct_option_id": "o1",
    "explanation": "해설",
    "max_score": 6,
}
_G_ORD = {"items": [{"id": "i1", "text": "씨앗"}, {"id": "i2", "text": "싹"}, {"id": "i3", "text": "꽃"}, {"id": "i4", "text": "열매"}],
          "max_score": 8, "scoring_mode": "exact"}
_G_SA = {"canonical_answer": "광합성", "acceptable_answers": ["빛합성", " Photosynthesis "], "explanation": "해설", "max_score": 4}
_G_FIB = {"blanks": [{"id": "b1", "canonical_answer": "이산화탄소", "acceptable_answers": ["탄산가스"], "max_score": 2},
                     {"id": "b2", "canonical_answer": "산소", "acceptable_answers": ["O2"], "max_score": 3}], "max_score": 5}
_G_FIB_BODY = "식물은 잎에서 [[blank:b1]]을(를) 흡수하고 [[blank:b2]]을(를) 방출합니다."


def _golden_call(fn, *args, **kwargs):
    try:
        value = fn(*args, **kwargs)
    except Exception as error:  # record the observable error contract
        return {"error": type(error).__name__, "message": str(error)}
    return {"value": json.loads(json.dumps(value, ensure_ascii=False, sort_keys=True))}


def run_golden_cases(module):
    """Runs the fixed synthetic case table against one rules module path."""
    from unittest import mock

    counter = iter(range(10_000))
    secret = MATCHING_ID_TEST_SECRET
    sid, aid, pid = "student_g1", "assign_g1", "prob_g1"
    m = module
    results = {"QUESTION_TYPES": list(m.QUESTION_TYPES)}

    def case(name, fn, *args, **kwargs):
        nonlocal counter
        counter = iter(range(10_000))  # deterministic stand-in for secrets.token_hex per case
        with mock.patch("secrets.token_hex", side_effect=lambda n=None: f"{next(counter):0{2 * (n or 4)}x}"):
            results[name] = _golden_call(fn, *args, **kwargs)

    for index, text in enumerate(["  사과  ", "Apple   Pie ", "A B", "ＡＢＣ　１２３", "Café", "\t줄\n바꿈\r\n"]):
        case(f"normalize/{index}", m.normalize_text, text)
        case(f"normalize_case/{index}", m.normalize_text, text, True)

    validate = [
        ("essay", {}, ""), ("essay", None, ""), ("unknown_type", {}, ""),
        ("true_false", {"correct_answer": True, "explanation": " 해설 ", "max_score": 10}, "문장"),
        ("true_false", {"correct_answer": False, "points": 7}, ""), ("true_false", {}, "문장"),
        ("true_false", {"correct_answer": "yes"}, "문장"), ("true_false", None, "문장"),
        ("multiple_choice", _G_MC, "문제"), ("multiple_choice", {**_G_MC, "max_score": None, "points": 8}, "문제"),
        ("multiple_choice", {"options": [{"id": "o1", "text": "1"}], "correct_option_id": "o1"}, "문제"),
        ("multiple_choice", {"options": [{"id": "o1", "text": "1"}, {"id": "o2", "text": "2"}], "correct_option_id": "o99"}, "문제"),
        ("multiple_choice", {"options": [{"text": "a"}, {"text": "b"}], "correct_option_id": ""}, "문제"),
        ("matching", _G_MATCH, "문제"), ("matching", {**_G_MATCH, "max_score": 4}, "문제"),
        ("matching", {"pairs": [{"left_text": "해", "right_text": "낮"}, {"left_text": "달", "right_text": "밤"}], "points": 3}, "짝짓기"),
        ("matching", {"left_items": [{"id": "L1", "text": "a"}], "right_items": [], "pairs": []}, "문제"),
        ("ordering", _G_ORD, "문제"),
        ("ordering", {"items": [{"id": "item_1", "text": "아침"}, {"id": "item_2", "text": "점심"}, {"id": "item_3", "text": "저녁"}], "points": 5}, "순서"),
        ("ordering", {"items": [{"id": "i1", "text": "하나"}]}, "문제"),
        ("short_answer", _G_SA, "문제"), ("short_answer", {"canonical_answer": "US", "case_sensitive": True, "max_score": 5}, "문제"),
        ("short_answer", {"canonical_answer": "단답", "points": 9}, ""), ("short_answer", {"canonical_answer": ""}, "문제"),
        # Only one token is missing: with several missing tokens the reported one
        # follows set iteration order (PYTHONHASHSEED), a pre-existing quirk.
        ("fill_in_blank", _G_FIB, _G_FIB_BODY), ("fill_in_blank", _G_FIB, "식물은 [[blank:b1]]만 적었습니다."),
        ("fill_in_blank", {"blanks": [{"id": "b1", "canonical_answer": "얼음", "points": 4}, {"id": "b2", "canonical_answer": "수증기", "points": 6}]},
         "물은 0도에서 (      )가 되고, 100도에서 (      )가 됩니다."),
        ("fill_in_blank", {"blanks": []}, _G_FIB_BODY),
    ]
    for index, (qtype, config, body) in enumerate(validate):
        case(f"validate/{index}/{qtype}", m.validate_question_config, qtype, config, body)

    problems = [
        {"id": "p0", "question_type": "essay", "question_config": {"rubric": "x"}},
        {"id": "p1", "question_type": "true_false", "question_config": {"correct_answer": True, "explanation": "비밀", "max_score": 5}},
        {"id": "p2", "question_type": "multiple_choice", "question_config": _G_MC},
        {"id": pid, "question_type": "matching", "question_config": _G_MATCH},
        {"id": "p4", "question_type": "ordering", "question_config": _G_ORD},
        {"id": "p5", "question_type": "short_answer", "question_config": {**_G_SA, "case_sensitive": True}},
        {"id": "p6", "question_type": "fill_in_blank", "question_config": _G_FIB},
        {"id": "p7", "question_type": "multiple_choice", "question_config": None},
    ]
    for problem in problems:
        case(f"sanitize/{problem['id']}", m.sanitize_question_for_student, problem, sid, aid, secret)
        case(f"sanitize_other_student/{problem['id']}", m.sanitize_question_for_student, problem, "student_g2", aid, secret)
    case("sanitize/matching_without_secret", m.sanitize_question_for_student, problems[3], sid, aid)

    case("matching_maps", m.get_matching_student_id_maps, _G_MATCH, sid, aid, pid, secret)
    case("matching_maps/str_secret", m.get_matching_student_id_maps, _G_MATCH, sid, aid, pid, secret.decode())
    case("matching_maps/no_secret", m.get_matching_student_id_maps, _G_MATCH, sid, aid, pid, None)
    maps = m.get_matching_student_id_maps(_G_MATCH, sid, aid, pid, secret)
    opaque_correct = [{"left_id": maps[0]["L1"], "right_id": maps[1]["R1"]}, {"left_id": maps[0]["L2"], "right_id": maps[1]["R2"]}]
    opaque_partial = [{"left_id": maps[0]["L1"], "right_id": maps[1]["R1"]}, {"left_id": maps[0]["L2"], "right_id": maps[1]["R1"]}]
    canonical = [{"left_id": "L1", "right_id": "R1"}, {"left_id": "L2", "right_id": "R2"}]
    ids = dict(student_id=sid, assignment_id=aid, problem_id=pid)
    case("canonicalize/opaque", m.canonicalize_matching_pairs, opaque_correct, _G_MATCH, id_secret=secret, **ids)
    case("canonicalize/canonical_rejected", m.canonicalize_matching_pairs, canonical, _G_MATCH, id_secret=secret, **ids)
    case("canonicalize/canonical_allowed", m.canonicalize_matching_pairs, canonical, _G_MATCH, allow_canonical_ids=True, id_secret=secret, **ids)
    case("canonicalize/none", m.canonicalize_matching_pairs, None, _G_MATCH, id_secret=secret, **ids)
    case("canonicalize/not_list", m.canonicalize_matching_pairs, {"x": 1}, _G_MATCH, id_secret=secret, **ids)
    case("canonicalize/bad_item", m.canonicalize_matching_pairs, [{"left_id": "x"}], _G_MATCH, id_secret=secret, **ids)
    case("project/canonical", m.project_matching_pairs_for_student, canonical, _G_MATCH, id_secret=secret, **ids)
    case("project/not_list", m.project_matching_pairs_for_student, None, _G_MATCH, id_secret=secret, **ids)

    grade = [
        ("essay", {}, {"text": "글"}, "글", {}),
        ("true_false", {"correct_answer": True, "max_score": 5}, {"selected": True}, "", {}),
        ("true_false", {"correct_answer": True, "max_score": 5}, {"selected": False}, "", {}),
        ("true_false", {"correct_answer": True, "max_score": 5}, None, "참", {}),
        ("true_false", {"correct_answer": False, "max_score": 5}, None, "거짓 (False)", {}),
        ("multiple_choice", _G_MC, {"selected_option_id": "o1"}, "", {}),
        ("multiple_choice", _G_MC, {"selected_option_id": "o2"}, "", {}),
        ("multiple_choice", _G_MC, None, "정답 보기", {}),
        ("matching", _G_MATCH, {"pairs": opaque_correct}, "", {**ids, "matching_id_secret": secret}),
        ("matching", _G_MATCH, {"pairs": opaque_partial}, "", {**ids, "matching_id_secret": secret}),
        ("matching", _G_MATCH, {"pairs": canonical}, "", {**ids, "matching_id_secret": secret}),
        ("matching", _G_MATCH, {"pairs": canonical}, "", {**ids, "allow_canonical_matching_ids": True, "matching_id_secret": secret}),
        ("matching", {**_G_MATCH, "points_per_pair": 4, "max_score": 5}, {"pairs": canonical}, "",
         {**ids, "allow_canonical_matching_ids": True, "matching_id_secret": secret}),
        ("ordering", _G_ORD, {"ordered_ids": ["i1", "i2", "i3", "i4"]}, "", {}),
        ("ordering", _G_ORD, {"ordered_ids": ["i2", "i1", "i3", "i4"]}, "", {}),
        ("ordering", {**_G_ORD, "scoring_mode": "partial"}, {"ordered_ids": ["i2", "i1", "i3", "i4"]}, "", {}),
        ("ordering", _G_ORD, {"ordered_ids": ["i1"]}, "", {}),
        ("short_answer", _G_SA, {"text": "광합성"}, "", {}),
        ("short_answer", _G_SA, {"text": "  photosynthesis  "}, "", {}),
        ("short_answer", _G_SA, {"text": "호흡"}, "", {}),
        ("short_answer", _G_SA, None, "빛합성", {}),
        ("short_answer", {"canonical_answer": "US", "case_sensitive": True, "max_score": 5}, {"text": "us"}, "", {}),
        ("fill_in_blank", _G_FIB, {"blanks": {"b1": "탄산가스", "b2": "o2"}}, "", {}),
        ("fill_in_blank", _G_FIB, {"blanks": {"b1": "이산화탄소", "b2": "질소"}}, "", {}),
        ("fill_in_blank", _G_FIB, {"blanks": {}}, "", {}),
        ("unknown_type", {"max_score": 3}, {"x": 1}, "", {}),
    ]
    for index, (qtype, config, answer, body, extra) in enumerate(grade):
        case(f"grade/{index}/{qtype}", m.auto_grade_answer, qtype, config, answer, body, **extra)

    fmt = [
        ("true_false", {}, {"selected": True}), ("true_false", {}, {"selected": False}), ("true_false", {}, {"selected": None}),
        ("multiple_choice", _G_MC, {"selected_option_id": "o2"}), ("multiple_choice", _G_MC, {"selected_option_id": "zz"}),
        ("matching", _G_MATCH, {"pairs": canonical}), ("ordering", _G_ORD, {"ordered_ids": ["i3", "i1", "x"]}),
        ("short_answer", _G_SA, {"text": "  답  "}), ("fill_in_blank", _G_FIB, {"blanks": {"b1": "가", "b2": "나"}}),
        ("multiple_choice", {"selected_option_id": "o3"}, _G_MC),  # legacy swapped argument order
        ("essay", {}, {"text": "글"}), ("true_false", {}, None),
    ]
    for index, (qtype, config, answer) in enumerate(fmt):
        case(f"format/{index}/{qtype}", m.format_answer_body, qtype, config, answer, matching_id_secret=secret)
    return results


class TestQuestionRulesGoldenContract(unittest.TestCase):
    """Local and online paths must match the recorded pre-extraction outputs."""

    def setUp(self):
        self.expected = json.loads(GOLDEN_FIXTURE.read_text(encoding="utf-8"))

    def assert_golden(self, module):
        actual = run_golden_cases(module)
        self.assertEqual(sorted(actual), sorted(self.expected))
        for name in self.expected:
            with self.subTest(case=name):
                self.assertEqual(actual[name], self.expected[name])

    def test_local_module_matches_recorded_outputs(self):
        from 서버 import essay_questions
        self.assert_golden(essay_questions)

    def test_online_module_matches_recorded_outputs(self):
        from cloud import question_types
        self.assert_golden(question_types)

    def test_local_path_reexports_the_single_online_source(self):
        from cloud import question_types
        from 서버 import essay_questions
        names = ["QUESTION_TYPES", "QuestionValidationError", "_stable_shuffle", "auto_grade_answer",
                 "canonicalize_matching_pairs", "format_answer_body", "get_matching_student_id_maps",
                 "normalize_text", "project_matching_pairs_for_student", "sanitize_question_for_student",
                 "validate_question_config"]
        for name in names:
            with self.subTest(name=name):
                self.assertIs(getattr(essay_questions, name), getattr(question_types, name))
        self.assertEqual(sorted(essay_questions.__all__), sorted(n for n in names if not n.startswith("_")))
        # An error raised by the online source is caught by the local import path.
        with self.assertRaises(essay_questions.QuestionValidationError):
            question_types.validate_question_config("true_false", {}, "")

    def test_error_class_is_still_a_value_error(self):
        from cloud import question_types
        from 서버 import essay_questions
        for module in (essay_questions, question_types):
            self.assertTrue(issubclass(module.QuestionValidationError, ValueError))
            with self.assertRaises(module.QuestionValidationError):
                module.validate_question_config("true_false", {}, "")


if __name__ == "__main__":
    unittest.main()
