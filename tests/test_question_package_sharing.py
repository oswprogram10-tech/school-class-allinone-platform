"""Comprehensive tests for problem package sharing across all 7 question types.

Covers:
1. All 7 question types (essay, true_false, multiple_choice, matching, ordering, short_answer, fill_in_blank)
2. Four round-trip directions:
   - Local -> Local
   - Cloud -> Cloud
   - Local -> Cloud
   - Cloud -> Local
3. Preservation of question configuration, correct answers, accepted answers, rubrics, and scoring policies
4. Student isolation: correct answers, private explanations, and canonical matching IDs never leak to students
5. Assignment creation from imported problems, student solving & server-side auto-grading / teacher grading
6. Backward compatibility with legacy packages without question_type (imported as essay)
7. Strict rejection of unknown question types, corrupted configs, tampered hashes, unsupported versions, script injections
8. Authorization boundaries: students and non-owner teachers cannot export packages
9. Unassigned draft status and fresh author/problem IDs on import
"""

import copy
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

# Local server imports
from 서버.essay_service import EssayService, EssayError
from 서버.essay_questions import QUESTION_TYPES, validate_question_config, sanitize_question_for_student

# Cloud server imports & mocks
from cloud.identity import IdentityError
from cloud.assessment_data import AssessmentDataService
from cloud.evaluation_materials import EvaluationMaterialsService
from cloud.learning_extensions import LearningExtensionsService
try:
    from test_firebase_learning_extensions import (
        MockFirestore,
        MockIdentityService,
        MockAssessmentService,
        MockMaterialsService,
    )
except ImportError:
    from tests.test_firebase_learning_extensions import (
        MockFirestore,
        MockIdentityService,
        MockAssessmentService,
        MockMaterialsService,
    )


def canonical_json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))


def sample_problems_7_types():
    """Returns canonical test problem definitions for all 7 question types."""
    return [
        {
            "type": "essay",
            "title": "증발의 까닭 서술하기",
            "subject": "과학",
            "body": "햇볕에 둔 물이 줄어드는 까닭을 관찰 사실을 근거로 설명해 보세요.",
            "evaluation_mode": "score",
            "question_type": "essay",
            "question_config": {},
            "rubrics": [
                {
                    "label": "현상 관찰 근거",
                    "max_score": 5,
                    "description": "수면 높이 변화를 관찰 사실로 제시함",
                    "level_guide": {"0": "미도달", "5": "우수"},
                    "student_description": "",
                }
            ],
            "correct_solution": {"body": "물이 햇볕을 받아 증발하여 공기 중으로 이동했기 때문입니다."},
        },
        {
            "type": "true_false",
            "title": "수증기 상태 변화 진위 확인",
            "subject": "과학",
            "body": "물이 증발하면 눈에 보이지 않는 기체인 수증기가 된다.",
            "evaluation_mode": "score",
            "question_type": "true_false",
            "question_config": {
                "correct_answer": True,
                "explanation": "증발은 액체 물이 기체인 수증기로 변하는 현상입니다.",
                "max_score": 5,
            },
            "rubrics": [
                {
                    "label": "문항 배점",
                    "max_score": 5,
                    "description": "자동 채점",
                    "level_guide": {},
                    "student_description": "",
                }
            ],
            "correct_solution": {"selected": True},
        },
        {
            "type": "multiple_choice",
            "title": "상태 변화 용어 선택",
            "subject": "과학",
            "body": "다음 중 물이 표면에서 서서히 기체로 변하는 현상의 명칭으로 알맞은 것은?",
            "evaluation_mode": "score",
            "question_type": "multiple_choice",
            "question_config": {
                "options": [
                    {"id": "opt_evap", "text": "증발"},
                    {"id": "opt_cond", "text": "응결"},
                    {"id": "opt_sol", "text": "응고"},
                ],
                "correct_option_id": "opt_evap",
                "explanation": "물이 액체에서 기체로 표면에서 변하는 것은 증발입니다.",
                "max_score": 5,
            },
            "rubrics": [
                {
                    "label": "문항 배점",
                    "max_score": 5,
                    "description": "자동 채점",
                    "level_guide": {},
                    "student_description": "",
                }
            ],
            "correct_solution": {"selected_option_id": "opt_evap"},
        },
        {
            "type": "matching",
            "title": "상태 변화 예시 연결",
            "subject": "과학",
            "body": "현상과 알맞은 상태 변화를 연결하세요.",
            "evaluation_mode": "score",
            "question_type": "matching",
            "question_config": {
                "left_items": [
                    {"id": "ml_1", "text": "어항의 물이 줄어듦"},
                    {"id": "ml_2", "text": "차가운 컵 표면에 물방울이 맺힘"},
                ],
                "right_items": [
                    {"id": "mr_1", "text": "증발"},
                    {"id": "mr_2", "text": "응결"},
                ],
                "pairs": [
                    {"left_id": "ml_1", "right_id": "mr_1"},
                    {"left_id": "ml_2", "right_id": "mr_2"},
                ],
                "points_per_pair": 3,
                "max_score": 6,
            },
            "rubrics": [
                {
                    "label": "문항 배점",
                    "max_score": 6,
                    "description": "자동 채점",
                    "level_guide": {},
                    "student_description": "",
                }
            ],
            "correct_solution": {
                "pairs": [
                    {"left_id": "ml_1", "right_id": "mr_1"},
                    {"left_id": "ml_2", "right_id": "mr_2"},
                ]
            },
        },
        {
            "type": "ordering",
            "title": "물의 순환 순서 배열",
            "subject": "과학",
            "body": "자연에서 물이 순환하는 과정을 순서대로 바르게 배열하세요.",
            "evaluation_mode": "score",
            "question_type": "ordering",
            "question_config": {
                "items": [
                    {"id": "ord_1", "text": "햇볕에 의해 바다나 강의 물이 증발한다"},
                    {"id": "ord_2", "text": "수증기가 높은 곳으로 올라가 구름이 된다"},
                    {"id": "ord_3", "text": "비나 눈이 되어 땅으로 다시 내린다"},
                ],
                "scoring_mode": "exact",
                "explanation": "증발 -> 응결(구름) -> 강수(비/눈) 순서입니다.",
                "max_score": 6,
            },
            "rubrics": [
                {
                    "label": "문항 배점",
                    "max_score": 6,
                    "description": "자동 채점",
                    "level_guide": {},
                    "student_description": "",
                }
            ],
            "correct_solution": {"ordered_ids": ["ord_1", "ord_2", "ord_3"]},
        },
        {
            "type": "short_answer",
            "title": "증발 현상 단답형",
            "subject": "과학",
            "body": "액체인 물이 표면에서 보이지 않는 기체로 변하는 현상을 두 글자로 쓰세요.",
            "evaluation_mode": "score",
            "question_type": "short_answer",
            "question_config": {
                "canonical_answer": "증발",
                "acceptable_answers": ["자연증발", "물의증발"],
                "case_sensitive": False,
                "explanation": "정답은 증발입니다.",
                "max_score": 5,
            },
            "rubrics": [
                {
                    "label": "문항 배점",
                    "max_score": 5,
                    "description": "자동 채점",
                    "level_guide": {},
                    "student_description": "",
                }
            ],
            "correct_solution": {"text": "증발"},
        },
        {
            "type": "fill_in_blank",
            "title": "상태 변화 괄호 빈칸",
            "subject": "과학",
            "body": "물이 공기 중으로 날아가는 현상을 (      )이라고 하고, 기체 상태의 물을 (      )라고 합니다.",
            "evaluation_mode": "score",
            "question_type": "fill_in_blank",
            "question_config": {
                "blanks": [
                    {"id": "b1", "canonical_answer": "증발", "acceptable_answers": ["자연증발"], "max_score": 3},
                    {"id": "b2", "canonical_answer": "수증기", "acceptable_answers": ["물수증기"], "max_score": 3},
                ],
                "explanation": "증발과 수증기입니다.",
                "max_score": 6,
            },
            "rubrics": [
                {
                    "label": "문항 배점",
                    "max_score": 6,
                    "description": "자동 채점",
                    "level_guide": {},
                    "student_description": "",
                }
            ],
            "correct_solution": {"blanks": {"b1": "증발", "b2": "수증기"}},
        },
    ]


class TestQuestionPackageSharing(unittest.TestCase):
    def setUp(self):
        # 1. Setup Local Environment (SQLite)
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_essay.db"
        self.local_service = EssayService(self.db_path)

        # Register local teacher & student
        self.local_teacher = self.local_service.register_teacher({
            "login": "teacher_local_1",
            "name": "김교사",
            "password": "local-teacher-password-1",
        })
        self.local_teacher_other = self.local_service.register_teacher({
            "login": "teacher_local_2",
            "name": "이교사",
            "password": "local-teacher-password-2",
        })
        self.local_class = self.local_service.new_class(self.local_teacher["id"], {
            "name": "3학년 1반", "grade": "3", "section": "1"
        })
        self.local_student = self.local_service.student(self.local_teacher["id"], {
            "class_id": self.local_class["id"],
            "name": "홍길동",
            "number": "1",
            "login": "student_local_1",
            "code": "pass1234",
        })

        # 2. Setup Cloud Environment (Mock Firestore)
        self.cloud_db = MockFirestore()
        self.cloud_identity = MockIdentityService(self.cloud_db)
        self.cloud_assessment = MockAssessmentService(self.cloud_identity)
        self.cloud_materials = MockMaterialsService(self.cloud_db)
        self.cloud_curriculum = None
        self.cloud_classroom = None
        self.cloud_service = LearningExtensionsService(
            self.cloud_identity, self.cloud_assessment, self.cloud_materials,
            self.cloud_curriculum, self.cloud_classroom
        )

        self.cloud_teacher_1 = {"id": "t_cloud_1", "role": "teacher", "name": "박교사"}
        self.cloud_teacher_2 = {"id": "t_cloud_2", "role": "teacher", "name": "최교사"}
        self.cloud_student = {"id": "s_cloud_1", "role": "student", "name": "김학생"}

        # Seed cloud accounts
        self.cloud_db.collection("teachers").document("t_cloud_1").set({
            "id": "t_cloud_1", "uid": "uid_t_1", "email": "t1@school.edu", "name": "박교사", "active": True
        })
        self.cloud_db.collection("teachers").document("t_cloud_2").set({
            "id": "t_cloud_2", "uid": "uid_t_2", "email": "t2@school.edu", "name": "최교사", "active": True
        })
        self.cloud_db.collection("classes").document("c_cloud_1").set({
            "id": "c_cloud_1", "owner_id": "t_cloud_1", "name": "4학년 2반", "active": True
        })
        self.cloud_db.collection("students").document("s_cloud_1").set({
            "id": "s_cloud_1", "name": "김학생", "class_id": "c_cloud_1"
        })

    def tearDown(self):
        self.tmp_dir.cleanup()

    # --------------------------------------------------------------------------
    # Helper: Save problem to Local
    # --------------------------------------------------------------------------
    def _save_local_problem(self, teacher_id, prob_def):
        payload = {
            "problem": {
                "title": prob_def["title"],
                "subject": prob_def["subject"],
                "body": prob_def["body"],
                "evaluation_mode": prob_def["evaluation_mode"],
                "question_type": prob_def["question_type"],
                "question_config": prob_def["question_config"],
            },
            "rubrics": prob_def["rubrics"],
        }
        return self.local_service.problem(teacher_id, payload)

    # --------------------------------------------------------------------------
    # Helper: Save problem to Cloud
    # --------------------------------------------------------------------------
    def _save_cloud_problem(self, teacher_actor, prob_def):
        payload = {
            "problem": {
                "title": prob_def["title"],
                "subject": prob_def["subject"],
                "body": prob_def["body"],
                "evaluation_mode": prob_def["evaluation_mode"],
                "question_type": prob_def["question_type"],
                "question_config": prob_def["question_config"],
            },
            "rubrics": prob_def["rubrics"],
        }
        return self.cloud_assessment.save_problem(teacher_actor, payload)

    # --------------------------------------------------------------------------
    # 1. Round-Trip Tests for All 7 Question Types
    # --------------------------------------------------------------------------
    def test_roundtrip_local_to_local_all_7_types(self):
        """Export from Local, import into Local with another teacher across 7 types."""
        for pdef in sample_problems_7_types():
            with self.subTest(qtype=pdef["type"]):
                # 1. Author problem in local teacher 1
                created = self._save_local_problem(self.local_teacher["id"], pdef)
                self.assertEqual(created["question_type"], pdef["type"])

                # 2. Export package
                pkg = self.local_service.export_problem_package(self.local_teacher["id"], created["id"])
                self.assertEqual(pkg["format"], "think-grow-package/v1")
                self.assertEqual(pkg["problem"]["question_type"], pdef["type"])
                self.assertNotIn("model_answer", pkg["problem"])
                self.assertNotIn("teacher_memo", pkg["problem"])

                # 3. Preview with local teacher 2
                preview = self.local_service.import_package_preview(self.local_teacher_other["id"], pkg)
                self.assertEqual(preview["question_type"], pdef["type"])
                self.assertEqual(preview["title"], pdef["title"])
                self.assertIn("preview_hash", preview)

                # 4. Import with local teacher 2
                imported = self.local_service.import_problem_package(self.local_teacher_other["id"], {
                    "package": pkg,
                    "preview_hash": preview["preview_hash"],
                    "reviewed": True,
                })
                self.assertNotEqual(imported["id"], created["id"])
                self.assertEqual(imported["author_id"], self.local_teacher_other["id"])
                self.assertEqual(imported["question_type"], pdef["type"])

                # Check config equivalence
                if pdef["type"] != "essay":
                    orig_cfg = pdef["question_config"]
                    imp_cfg = imported["question_config"]
                    self.assertEqual(imp_cfg.get("max_score"), orig_cfg.get("max_score"))
                    if pdef["type"] == "true_false":
                        self.assertEqual(imp_cfg["correct_answer"], orig_cfg["correct_answer"])
                    elif pdef["type"] == "multiple_choice":
                        self.assertEqual(imp_cfg["correct_option_id"], orig_cfg["correct_option_id"])
                        self.assertEqual(len(imp_cfg["options"]), len(orig_cfg["options"]))
                    elif pdef["type"] == "matching":
                        self.assertEqual(len(imp_cfg["pairs"]), len(orig_cfg["pairs"]))
                    elif pdef["type"] == "ordering":
                        self.assertEqual(len(imp_cfg["items"]), len(orig_cfg["items"]))
                    elif pdef["type"] == "short_answer":
                        self.assertEqual(imp_cfg["canonical_answer"], orig_cfg["canonical_answer"])
                        self.assertEqual(imp_cfg["acceptable_answers"], orig_cfg["acceptable_answers"])
                    elif pdef["type"] == "fill_in_blank":
                        self.assertEqual(len(imp_cfg["blanks"]), len(orig_cfg["blanks"]))

    def test_roundtrip_cloud_to_cloud_all_7_types(self):
        """Export from Cloud, import into Cloud with another teacher across 7 types."""
        for pdef in sample_problems_7_types():
            with self.subTest(qtype=pdef["type"]):
                # 1. Author problem in cloud teacher 1
                created = self._save_cloud_problem(self.cloud_teacher_1, pdef)
                self.assertEqual(created["question_type"], pdef["type"])

                # 2. Export package
                pkg = self.cloud_service.export_problem_package(self.cloud_teacher_1, created["id"])
                self.assertEqual(pkg["format"], "think-grow-package/v1")
                self.assertEqual(pkg["problem"]["question_type"], pdef["type"])

                # 3. Preview with cloud teacher 2
                preview = self.cloud_service.preview_problem_package(self.cloud_teacher_2, pkg)
                self.assertEqual(preview["question_type"], pdef["type"])
                self.assertIn("preview_hash", preview)

                # 4. Import with cloud teacher 2
                imported = self.cloud_service.import_problem_package(self.cloud_teacher_2, {
                    "package": pkg,
                    "preview_hash": preview["preview_hash"],
                    "reviewed": True,
                })
                self.assertNotEqual(imported["id"], created["id"])
                self.assertEqual(imported["author_id"], self.cloud_teacher_2["id"])
                self.assertEqual(imported["question_type"], pdef["type"])
                self.assertEqual(imported["status"], "draft")

    def test_roundtrip_local_to_cloud_all_7_types(self):
        """Export from Local SQLite, import into Cloud Firestore across 7 types."""
        for pdef in sample_problems_7_types():
            with self.subTest(qtype=pdef["type"]):
                # 1. Create in Local
                local_prob = self._save_local_problem(self.local_teacher["id"], pdef)

                # 2. Export from Local
                pkg = self.local_service.export_problem_package(self.local_teacher["id"], local_prob["id"])

                # 3. Preview in Cloud
                preview = self.cloud_service.preview_problem_package(self.cloud_teacher_1, pkg)
                self.assertEqual(preview["question_type"], pdef["type"])
                self.assertEqual(preview["title"], pdef["title"])

                # 4. Import in Cloud
                imported = self.cloud_service.import_problem_package(self.cloud_teacher_1, {
                    "package": pkg,
                    "preview_hash": preview["preview_hash"],
                    "reviewed": True,
                })
                self.assertEqual(imported["question_type"], pdef["type"])
                self.assertEqual(imported["author_id"], self.cloud_teacher_1["id"])
                self.assertEqual(imported["status"], "draft")

    def test_roundtrip_cloud_to_local_all_7_types(self):
        """Export from Cloud Firestore, import into Local SQLite across 7 types."""
        for pdef in sample_problems_7_types():
            with self.subTest(qtype=pdef["type"]):
                # 1. Create in Cloud
                cloud_prob = self._save_cloud_problem(self.cloud_teacher_1, pdef)

                # 2. Export from Cloud
                pkg = self.cloud_service.export_problem_package(self.cloud_teacher_1, cloud_prob["id"])

                # 3. Preview in Local
                preview = self.local_service.import_package_preview(self.local_teacher["id"], pkg)
                self.assertEqual(preview["question_type"], pdef["type"])
                self.assertEqual(preview["title"], pdef["title"])

                # 4. Import in Local
                imported = self.local_service.import_problem_package(self.local_teacher["id"], {
                    "package": pkg,
                    "preview_hash": preview["preview_hash"],
                    "reviewed": True,
                })
                self.assertEqual(imported["question_type"], pdef["type"])
                self.assertEqual(imported["author_id"], self.local_teacher["id"])

    # --------------------------------------------------------------------------
    # 2. End-to-End Assignment & Student Isolation / Auto-Grading
    # --------------------------------------------------------------------------
    def test_imported_problem_assignment_and_student_isolation(self):
        """When imported into Local, assign to a class, verify student projection has no leaks and grades correctly."""
        for pdef in sample_problems_7_types():
            with self.subTest(qtype=pdef["type"]):
                # 1. Import problem to local teacher 1
                pkg = {
                    "format": "think-grow-package/v1",
                    "exported_at": "2026-10-19T00:00:00Z",
                    "problem": {
                        "title": pdef["title"],
                        "subject": pdef["subject"],
                        "unit": "1단원",
                        "grade_band": "3~4학년군",
                        "grade": "3~4학년군",
                        "body": pdef["body"],
                        "hint": "힌트 내용",
                        "show_hint": True,
                        "evaluation_mode": pdef["evaluation_mode"],
                        "question_type": pdef["question_type"],
                        "question_config": copy.deepcopy(pdef["question_config"]),
                    },
                    "rubrics": pdef["rubrics"],
                }
                copy_p = copy.deepcopy(pkg)
                pkg["manifest"] = {
                    "sha256": hashlib.sha256(canonical_json(copy_p).encode("utf-8")).hexdigest(),
                    "schema_version": 7,
                }
                prev = self.local_service.import_package_preview(self.local_teacher["id"], pkg)
                imported = self.local_service.import_problem_package(self.local_teacher["id"], {
                    "package": pkg,
                    "preview_hash": prev["preview_hash"],
                    "reviewed": True,
                })

                # 2. Publish assignment
                assign = self.local_service.assignment(self.local_teacher["id"], {
                    "problem_id": imported["id"],
                    "class_id": self.local_class["id"],
                    "draft": False,
                })

                # 3. Student views assignment: check projection isolation!
                student_assign = self.local_service.detail(self.local_student["id"], assign["id"])
                p_student = student_assign["problem"]
                q_cfg = p_student.get("question_config") or {}

                # Security Assertions: NO answer leaks!
                if pdef["type"] == "true_false":
                    self.assertNotIn("correct_answer", q_cfg)
                    self.assertNotIn("explanation", q_cfg)
                elif pdef["type"] == "multiple_choice":
                    self.assertNotIn("correct_option_id", q_cfg)
                    self.assertNotIn("explanation", q_cfg)
                elif pdef["type"] == "matching":
                    self.assertNotIn("pairs", q_cfg)
                    # Student items must have opaque IDs that do not leak original correlation
                    left_ids = [it["id"] for it in q_cfg.get("left_items", [])]
                    right_ids = [it["id"] for it in q_cfg.get("right_items", [])]
                    self.assertNotIn("ml_1", left_ids)
                    self.assertNotIn("mr_1", right_ids)
                elif pdef["type"] == "ordering":
                    self.assertNotIn("explanation", q_cfg)
                elif pdef["type"] == "short_answer":
                    self.assertNotIn("canonical_answer", q_cfg)
                    self.assertNotIn("acceptable_answers", q_cfg)
                    self.assertNotIn("explanation", q_cfg)
                elif pdef["type"] == "fill_in_blank":
                    self.assertNotIn("explanation", q_cfg)
                    for b in q_cfg.get("blanks", []):
                        self.assertNotIn("canonical_answer", b)
                        self.assertNotIn("acceptable_answers", b)

                # 4. Student submits correct answer: verify auto-grading or submission
                if pdef["type"] != "matching":
                    sub_payload = {"assignment_id": assign["id"], "submit": True, "expected_version": 0}
                    if pdef["type"] == "essay":
                        sub_payload["body"] = "학생이 작성한 우수한 서술형 답안"
                    else:
                        sub_payload["structured_answer"] = pdef["correct_solution"]
                    sub_res = self.local_service.save(self.local_student["id"], sub_payload)
                    self.assertIn("version", sub_res)

                    subs_res = self.local_service.submissions(self.local_teacher["id"], assign["id"])
                    students = subs_res["students"]
                    self.assertEqual(len(students), 1)
                    sub_item = students[0]
                    if pdef["type"] != "essay":
                        self.assertIsNotNone(sub_item["grade"])
                        self.assertEqual(sub_item["grade"]["total_score"], pdef["question_config"]["max_score"])
                    else:
                        # Essay has no auto-grade yet
                        self.assertIsNone(sub_item["grade"])
                        ver_id = sub_item["version"]["id"]
                        rubrics = subs_res["problem"]["rubrics"]
                        self.local_service.grade(self.local_teacher["id"], {
                            "answer_version_id": ver_id,
                            "scores": {rubrics[0]["id"]: 5},
                            "confirm": True,
                        })
                        subs_res_graded = self.local_service.submissions(self.local_teacher["id"], assign["id"])
                        graded_student = subs_res_graded["students"][0]
                        self.assertEqual(graded_student["grade"]["total_score"], 5)

    # --------------------------------------------------------------------------
    # 3. Backward Compatibility & Strict Rejection Tests
    # --------------------------------------------------------------------------
    def test_backward_compatibility_legacy_package(self):
        """Legacy packages without question_type are imported as essay."""
        legacy_pkg = {
            "format": "think-grow-package/v1",
            "exported_at": "2026-10-14T00:00:00Z",
            "problem": {
                "title": "구형 서술형 문제",
                "subject": "국어",
                "body": "자신의 생각을 서술하세요.",
                "evaluation_mode": "score",
            },
            "rubrics": [
                {"label": "표현력", "max_score": 5, "description": "생각 표현"}
            ],
        }
        copy_pkg = copy.deepcopy(legacy_pkg)
        legacy_pkg["manifest"] = {
            "sha256": hashlib.sha256(canonical_json(copy_pkg).encode("utf-8")).hexdigest(),
            "schema_version": 1,
        }

        # Local preview and import
        prev = self.local_service.import_package_preview(self.local_teacher["id"], legacy_pkg)
        self.assertEqual(prev["question_type"], "essay")
        imported = self.local_service.import_problem_package(self.local_teacher["id"], {
            "package": legacy_pkg,
            "preview_hash": prev["preview_hash"],
            "reviewed": True,
        })
        self.assertEqual(imported["question_type"], "essay")

        # Cloud preview and import
        prev_c = self.cloud_service.preview_problem_package(self.cloud_teacher_1, legacy_pkg)
        self.assertEqual(prev_c["question_type"], "essay")
        imported_c = self.cloud_service.import_problem_package(self.cloud_teacher_1, {
            "package": legacy_pkg,
            "preview_hash": prev_c["preview_hash"],
            "reviewed": True,
        })
        self.assertEqual(imported_c["question_type"], "essay")

    def test_reject_unknown_question_type_no_silent_fallback(self):
        """Unknown question_type must be explicitly rejected, never fallback to essay."""
        bad_pkg = {
            "format": "think-grow-package/v1",
            "exported_at": "2026-10-19T00:00:00Z",
            "problem": {
                "title": "미지원 문항 유형",
                "subject": "과학",
                "body": "양자 선택 문제",
                "question_type": "quantum_choice",
                "question_config": {},
            },
            "rubrics": [{"label": "배점", "max_score": 5}],
        }
        copy_pkg = copy.deepcopy(bad_pkg)
        bad_pkg["manifest"] = {
            "sha256": hashlib.sha256(canonical_json(copy_pkg).encode("utf-8")).hexdigest(),
            "schema_version": 7,
        }

        # Local rejection
        with self.assertRaises(EssayError) as ctx_local:
            self.local_service.import_package_preview(self.local_teacher["id"], bad_pkg)
        self.assertIn("지원하지 않는 문항 유형", str(ctx_local.exception))

        # Cloud rejection
        with self.assertRaises(IdentityError) as ctx_cloud:
            self.cloud_service.preview_problem_package(self.cloud_teacher_1, bad_pkg)
        self.assertEqual(ctx_cloud.exception.status, 400)
        self.assertIn("지원하지 않는 문항 유형", str(ctx_cloud.exception))

    def test_reject_corrupted_or_incomplete_question_config(self):
        """Corrupted question_config must be rejected, not silently converted to essay."""
        bad_pkg = {
            "format": "think-grow-package/v1",
            "exported_at": "2026-10-19T00:00:00Z",
            "problem": {
                "title": "손상된 진위형",
                "subject": "과학",
                "body": "손상된 문제",
                "question_type": "true_false",
                # missing correct_answer
                "question_config": {"max_score": 5},
            },
            "rubrics": [{"label": "배점", "max_score": 5}],
        }
        copy_pkg = copy.deepcopy(bad_pkg)
        bad_pkg["manifest"] = {
            "sha256": hashlib.sha256(canonical_json(copy_pkg).encode("utf-8")).hexdigest(),
            "schema_version": 7,
        }

        with self.assertRaises(EssayError) as ctx_l:
            self.local_service.import_package_preview(self.local_teacher["id"], bad_pkg)
        self.assertIn("문항 설정", str(ctx_l.exception))

        with self.assertRaises(IdentityError) as ctx_c:
            self.cloud_service.preview_problem_package(self.cloud_teacher_1, bad_pkg)
        self.assertEqual(ctx_c.exception.status, 400)

    def test_reject_tampered_package_manifest(self):
        """Tampered package contents must be rejected due to SHA256 mismatch."""
        valid_pkg = sample_problems_7_types()[1]  # true_false
        p = self._save_local_problem(self.local_teacher["id"], valid_pkg)
        pkg = self.local_service.export_problem_package(self.local_teacher["id"], p["id"])

        tampered = copy.deepcopy(pkg)
        tampered["problem"]["title"] = "변조된 문제 제목"

        with self.assertRaises(EssayError) as ctx_l:
            self.local_service.import_package_preview(self.local_teacher_other["id"], tampered)
        self.assertIn("위·변조", str(ctx_l.exception))

        with self.assertRaises(IdentityError) as ctx_c:
            self.cloud_service.preview_problem_package(self.cloud_teacher_1, tampered)
        self.assertEqual(ctx_c.exception.status, 400)

    def test_reject_unsupported_schema_version(self):
        """Package with schema_version > 7 or invalid must be rejected."""
        valid_pkg = sample_problems_7_types()[1]
        p = self._save_local_problem(self.local_teacher["id"], valid_pkg)
        pkg = self.local_service.export_problem_package(self.local_teacher["id"], p["id"])

        # Future schema version 99
        copy_pkg = copy.deepcopy(pkg)
        copy_pkg.pop("manifest", None)
        copy_pkg["manifest"] = {
            "sha256": hashlib.sha256(canonical_json(copy_pkg).encode("utf-8")).hexdigest(),
            "schema_version": 99,
        }

        with self.assertRaises(EssayError) as ctx_l:
            self.local_service.import_package_preview(self.local_teacher_other["id"], copy_pkg)
        self.assertIn("지원하지 않는 패키지 버전", str(ctx_l.exception))

        with self.assertRaises(IdentityError) as ctx_c:
            self.cloud_service.preview_problem_package(self.cloud_teacher_1, copy_pkg)
        self.assertEqual(ctx_c.exception.status, 400)

    def test_reject_script_injection_in_config(self):
        """Script injection in text or config must be rejected."""
        xss_pkg = {
            "format": "think-grow-package/v1",
            "exported_at": "2026-10-19T00:00:00Z",
            "problem": {
                "title": "단답형 XSS",
                "subject": "과학",
                "body": "안전한 본문",
                "question_type": "short_answer",
                "question_config": {
                    "canonical_answer": "<script>alert('xss')</script>",
                    "acceptable_answers": [],
                    "case_sensitive": False,
                    "max_score": 5,
                },
            },
            "rubrics": [{"label": "배점", "max_score": 5}],
        }
        copy_pkg = copy.deepcopy(xss_pkg)
        xss_pkg["manifest"] = {
            "sha256": hashlib.sha256(canonical_json(copy_pkg).encode("utf-8")).hexdigest(),
            "schema_version": 7,
        }

        with self.assertRaises(EssayError) as ctx_l:
            self.local_service.import_package_preview(self.local_teacher["id"], xss_pkg)
        self.assertIn("스크립트", str(ctx_l.exception))

        with self.assertRaises(IdentityError) as ctx_c:
            self.cloud_service.preview_problem_package(self.cloud_teacher_1, xss_pkg)
        self.assertEqual(ctx_c.exception.status, 400)

    def test_export_authorization_isolation(self):
        """Student or non-owner teacher cannot export package."""
        p = self._save_local_problem(self.local_teacher["id"], sample_problems_7_types()[0])

        # Student cannot export (Local)
        with self.assertRaises(EssayError) as ctx_s:
            self.local_service.export_problem_package(self.local_student["id"], p["id"])
        self.assertEqual(ctx_s.exception.status, 403)

        # Another teacher cannot export non-owned problem (Local)
        with self.assertRaises(EssayError) as ctx_o:
            self.local_service.export_problem_package(self.local_teacher_other["id"], p["id"])
        self.assertEqual(ctx_o.exception.status, 403)

        # Cloud: Student cannot export
        cp = self._save_cloud_problem(self.cloud_teacher_1, sample_problems_7_types()[0])
        with self.assertRaises(IdentityError) as ctx_cs:
            self.cloud_service.export_problem_package(self.cloud_student, cp["id"])
        self.assertEqual(ctx_cs.exception.status, 403)

        # Cloud: Another teacher cannot export
        with self.assertRaises(IdentityError) as ctx_co:
            self.cloud_service.export_problem_package(self.cloud_teacher_2, cp["id"])
        self.assertEqual(ctx_co.exception.status, 403)

    def test_cloud_matching_preview_does_not_mutate_package_and_allows_import(self):
        """Verifies that Cloud preview does not mutate input package with correlating IDs (ml_1/mr_1),
        hash remains identical, import succeeds with preview hash, and tampered package is rejected."""
        # 1. Construct valid matching package with correlated IDs (ml_1, mr_1)
        raw_matching_pkg = {
            "format": "think-grow-package/v1",
            "exported_at": "2026-10-19T00:00:00Z",
            "problem": {
                "title": "상태 변화 연결하기",
                "subject": "과학",
                "unit": "물질의 상태",
                "grade_band": "3~4학년군",
                "grade": "3~4학년군",
                "body": "알맞은 상태 변화를 연결하세요.",
                "hint": "",
                "show_hint": False,
                "evaluation_mode": "score",
                "question_type": "matching",
                "question_config": {
                    "left_items": [
                        {"id": "ml_1", "text": "물이 줄어듦"},
                        {"id": "ml_2", "text": "물방울이 맺힘"},
                    ],
                    "right_items": [
                        {"id": "mr_1", "text": "증발"},
                        {"id": "mr_2", "text": "응결"},
                    ],
                    "pairs": [
                        {"left_id": "ml_1", "right_id": "mr_1"},
                        {"left_id": "ml_2", "right_id": "mr_2"},
                    ],
                    "points_per_pair": 3,
                    "max_score": 6,
                },
            },
            "rubrics": [
                {
                    "label": "문항 배점",
                    "max_score": 6,
                    "description": "자동 채점",
                    "level_guide": {},
                    "student_description": "",
                }
            ],
        }

        # Calculate canonical SHA-256 manifest
        copy_pkg = copy.deepcopy(raw_matching_pkg)
        initial_hash = hashlib.sha256(canonical_json(copy_pkg).encode("utf-8")).hexdigest()
        raw_matching_pkg["manifest"] = {
            "sha256": initial_hash,
            "schema_version": 7,
        }

        # Snapshot before preview to check for in-place mutation
        pkg_before_preview = copy.deepcopy(raw_matching_pkg)

        # 2. Call Cloud preview
        preview_res = self.cloud_service.preview_problem_package(self.cloud_teacher_1, raw_matching_pkg)
        self.assertEqual(preview_res["question_type"], "matching")
        self.assertIn("preview_hash", preview_res)

        # Verify package and its hash did NOT mutate during preview
        self.assertEqual(raw_matching_pkg, pkg_before_preview)
        pkg_no_manifest = {k: v for k, v in raw_matching_pkg.items() if k != "manifest"}
        recalculated_hash = hashlib.sha256(canonical_json(pkg_no_manifest).encode("utf-8")).hexdigest()
        self.assertEqual(recalculated_hash, initial_hash)
        self.assertEqual(raw_matching_pkg["manifest"]["sha256"], initial_hash)

        # 3. Import with preview hash succeeds
        imported = self.cloud_service.import_problem_package(self.cloud_teacher_1, {
            "package": raw_matching_pkg,
            "preview_hash": preview_res["preview_hash"],
            "reviewed": True,
        })
        self.assertEqual(imported["question_type"], "matching")
        self.assertEqual(imported["author_id"], self.cloud_teacher_1["id"])
        self.assertEqual(imported["status"], "draft")

        # Verify that stored problem in Firestore has randomized/anti-leak IDs (not ml_1 / mr_1)
        stored_cfg = imported["question_config"]
        left_ids = [it["id"] for it in stored_cfg["left_items"]]
        right_ids = [it["id"] for it in stored_cfg["right_items"]]
        self.assertNotIn("ml_1", left_ids)
        self.assertNotIn("mr_1", right_ids)
        self.assertEqual(len(stored_cfg["pairs"]), 2)

        # 4. Verify tampered package is rejected
        tampered_pkg = copy.deepcopy(raw_matching_pkg)
        tampered_pkg["problem"]["title"] = "변조된 제목"
        with self.assertRaises(IdentityError) as ctx_tamper:
            self.cloud_service.preview_problem_package(self.cloud_teacher_1, tampered_pkg)
        self.assertEqual(ctx_tamper.exception.status, 400)
        self.assertIn("무결성", str(ctx_tamper.exception))


if __name__ == "__main__":
    unittest.main()
