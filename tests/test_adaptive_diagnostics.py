"""Unit tests for B14 Adaptive Diagnostics and Personalized Learning Paths.

Safety & Scope:
- Runs completely offline without real GCP or network dependencies.
- Tests curriculum-standard and prerequisite rule-based branching.
- Verifies transparent human-readable recommendation reasons.
- Enforces the mandatory Teacher Gate (no assignments without teacher review).
- Confirms student privacy and neutral concept-based framing (no rankings/levels).
- Validates revision optimistic locking (409) and audit logging.
"""
from datetime import datetime, timezone
import sys
import unittest
import uuid
from pathlib import Path

# Ensure repo root and tests dir are in path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
TESTS_DIR = ROOT / "tests"
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from cloud.identity import IdentityError
from cloud.adaptive_diagnostics import AdaptiveDiagnosticsService
from cloud.learning_extensions import LearningExtensionsService
from test_firebase_learning_extensions import MockFirestore, MockIdentityService


class TestAdaptiveDiagnostics(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.service = AdaptiveDiagnosticsService(self.identity)
        self.le_service = LearningExtensionsService(self.identity, None, None, None, None)

        # Setup synthetic teacher
        self.teacher_id = "teacher_b14_01"
        self.teacher_uid = "uid_teacher_b14_01"
        self.teacher_actor = {"id": self.teacher_id, "role": "teacher", "name": "김교사"}
        self.db.collection("teachers").document(self.teacher_id).set({
            "uid": self.teacher_uid, "name": "김교사", "email": "kim@school.edu", "active": True
        })

        # Setup synthetic other teacher
        self.other_teacher_id = "teacher_b14_02"
        self.other_teacher_actor = {"id": self.other_teacher_id, "role": "teacher", "name": "이교사"}
        self.db.collection("teachers").document(self.other_teacher_id).set({
            "uid": "uid_other", "name": "이교사", "email": "lee@school.edu", "active": True
        })

        # Setup synthetic class
        self.class_id = "class_grade4_01"
        self.db.collection("classes").document(self.class_id).set({
            "id": self.class_id, "name": "4학년 1반", "owner_id": self.teacher_id, "active": True, "status": "active"
        })

        # Setup synthetic students
        self.student_ids = ["stu_01", "stu_02", "stu_03"]
        self.student_actors = {}
        for idx, sid in enumerate(self.student_ids, 1):
            s_name = f"학생{idx:02d}"
            self.student_actors[sid] = {"id": sid, "role": "student", "name": s_name}
            self.db.collection("students").document(sid).set({
                "id": sid, "name": s_name, "number": str(idx), "active": True
            })
            self.db.collection("classMemberships").document(f"{self.class_id}__{sid}").set({
                "class_id": self.class_id, "student_id": sid, "number": str(idx), "active": True
            })

        # Setup synthetic problems
        # Diagnostic Problem 1: Fraction concept (standard: 4MAT01-01)
        self.diag_prob_1 = "prob_diag_frac_01"
        self.db.collection("problems").document(self.diag_prob_1).set({
            "id": self.diag_prob_1, "author_id": self.teacher_id, "title": "분수 기초 진단 1",
            "subject": "수학", "status": "published",
            "learning": {"standards": [{"id": "std_frac_01", "code": "4수01-01", "body": "분수의 개념과 크기"}]},
        })
        # Remedial Problem 1: Fraction prerequisite foundation
        self.rem_prob_1 = "prob_rem_frac_01"
        self.db.collection("problems").document(self.rem_prob_1).set({
            "id": self.rem_prob_1, "author_id": self.teacher_id, "title": "분수 그림으로 다시 이해하기",
            "subject": "수학", "status": "published",
            "learning": {"standards": [{"id": "std_frac_01", "code": "4수01-01", "body": "분수의 개념과 크기"}]},
        })
        # Advanced Problem 1: Fraction extension & inquiry
        self.adv_prob_1 = "prob_adv_frac_01"
        self.db.collection("problems").document(self.adv_prob_1).set({
            "id": self.adv_prob_1, "author_id": self.teacher_id, "title": "분수 크기 비교 심화 탐구",
            "subject": "수학", "status": "published",
            "learning": {"standards": [{"id": "std_frac_01", "code": "4수01-01", "body": "분수의 개념과 크기"}]},
        })

    def _create_sample_path(self):
        payload = {
            "title": "4학년 분수 개념 적응형 진단",
            "subject": "수학",
            "grade_band": "4",
            "description": "분수 기초 개념 진단 후 보충/심화 경로 제공",
            "standards": [{"id": "std_frac_01", "code": "4수01-01", "body": "분수의 개념과 크기"}],
            "diagnostic_problem_ids": [self.diag_prob_1],
            "remedial_nodes": [{
                "standard_id": "std_frac_01",
                "problem_id": self.rem_prob_1,
                "title": "분수 그림으로 다시 이해하기",
                "reason_template": "성취기준 [4수01-01] 기초 개념 다지기가 필요하여 추천합니다.",
            }],
            "advanced_nodes": [{
                "standard_id": "std_frac_01",
                "problem_id": self.adv_prob_1,
                "title": "분수 크기 비교 심화 탐구",
                "reason_template": "성취기준 [4수01-01] 목표를 달성하여 심화 탐구 과제를 추천합니다.",
            }],
        }
        res = self.service.save_path(self.teacher_actor, payload)
        return res["id"]

    # -- Test Cases -----------------------------------------------------------

    def test_path_authoring_and_validation(self):
        path_id = self._create_sample_path()
        self.assertTrue(path_id)

        # Retrieve path detail
        path = self.service.get_path(self.teacher_actor, path_id)
        self.assertEqual(path["title"], "4학년 분수 개념 적응형 진단")
        self.assertEqual(len(path["standards"]), 1)
        self.assertEqual(len(path["diagnostic_problem_ids"]), 1)
        self.assertEqual(len(path["remedial_nodes"]), 1)
        self.assertEqual(len(path["advanced_nodes"]), 1)

        # List paths
        paths = self.service.list_paths(self.teacher_actor)
        self.assertEqual(len(paths), 1)
        self.assertEqual(paths[0]["id"], path_id)

    def test_path_validation_errors(self):
        # Empty title
        with self.assertRaises(IdentityError):
            self.service.save_path(self.teacher_actor, {
                "title": "", "subject": "수학", "standards": [{"id": "s1"}], "diagnostic_problem_ids": [self.diag_prob_1]
            })
        # Empty standards
        with self.assertRaises(IdentityError):
            self.service.save_path(self.teacher_actor, {
                "title": "제목", "subject": "수학", "standards": [], "diagnostic_problem_ids": [self.diag_prob_1]
            })
        # Non-existent problem
        with self.assertRaises(IdentityError):
            self.service.save_path(self.teacher_actor, {
                "title": "제목", "subject": "수학", "standards": [{"id": "s1"}], "diagnostic_problem_ids": ["prob_ghost"]
            })

    def test_path_update_revision_conflict(self):
        path_id = self._create_sample_path()
        # Update with wrong expected_revision
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_path(self.teacher_actor, {
                "path_id": path_id,
                "title": "수정 제목",
                "subject": "수학",
                "standards": [{"id": "std_frac_01"}],
                "diagnostic_problem_ids": [self.diag_prob_1],
                "expected_revision": 99,
            })
        self.assertEqual(ctx.exception.code, "ADAPTIVE_REVISION_CONFLICT")

    def test_launch_run_and_diagnostic_assignments(self):
        path_id = self._create_sample_path()
        res = self.service.launch_run(self.teacher_actor, {
            "class_id": self.class_id, "path_id": path_id
        })
        self.assertEqual(res["status"], "launched")
        self.assertEqual(res["student_count"], 3)
        self.assertEqual(res["assignments_created"], 3)

        # Check that diagnostic assignments exist for each student
        for sid in self.student_ids:
            aid = f"{self.class_id}__{self.diag_prob_1}__{sid}"
            snap = self.db.collection("assignments").document(aid).get()
            self.assertTrue(snap.exists)
            data = snap.to_dict() or {}
            self.assertTrue(data.get("is_diagnostic"))
            self.assertEqual(data.get("student_id"), sid)

    def test_sync_evaluations_remedial_branching_and_teacher_gate(self):
        path_id = self._create_sample_path()
        self.service.launch_run(self.teacher_actor, {"class_id": self.class_id, "path_id": path_id})

        # Student 1 submits answer and requests help (need_help)
        sid_1 = self.student_ids[0]
        aid_1 = f"{self.class_id}__{self.diag_prob_1}__{sid_1}"
        ans_id = f"ans_{sid_1}"
        self.db.collection("answers").document(ans_id).set({
            "id": ans_id, "assignment_id": aid_1, "student_id": sid_1,
            "submission_status": "submitted", "current_version": 1
        })
        self.db.collection("selfReflections").document(f"ref_{sid_1}").set({
            "assignment_id": aid_1, "student_id": sid_1, "understanding": "need_help"
        })

        # Sync evaluations
        sync_res = self.service.sync_evaluations(self.teacher_actor, {
            "class_id": self.class_id, "path_id": path_id
        })
        self.assertEqual(sync_res["synced_students"], 3)

        # Inspect student 1 progress
        prog_snap = self.db.collection("adaptiveStudentProgress").document(f"{self.class_id}__{path_id}__{sid_1}").get()
        prog = prog_snap.to_dict() or {}
        rec = prog.get("recommendation") or {}

        # 1. Recommendation is remedial
        self.assertEqual(rec.get("target_type"), "remedial")
        self.assertEqual(rec.get("suggested_problem_id"), self.rem_prob_1)
        self.assertIn("기초 개념 다지기", rec.get("reason", ""))

        # 2. TEACHER GATE CHECK: Teacher decision is still PENDING
        decision = prog.get("teacher_decision") or {}
        self.assertEqual(decision.get("status"), "pending")

        # 3. NO individual assignment created yet!
        rem_aid = f"{self.class_id}__{self.rem_prob_1}__{sid_1}"
        rem_snap = self.db.collection("assignments").document(rem_aid).get()
        self.assertFalse(rem_snap.exists, "Assignment must NOT be created before teacher approval!")

    def test_sync_evaluations_advanced_branching(self):
        path_id = self._create_sample_path()
        self.service.launch_run(self.teacher_actor, {"class_id": self.class_id, "path_id": path_id})

        # Student 2 submits answer with full score
        sid_2 = self.student_ids[1]
        aid_2 = f"{self.class_id}__{self.diag_prob_1}__{sid_2}"
        ans_id = f"ans_{sid_2}"
        self.db.collection("answers").document(ans_id).set({
            "id": ans_id, "assignment_id": aid_2, "student_id": sid_2,
            "submission_status": "submitted", "current_version": 1
        })
        self.db.collection("gradingResults").document(f"grade_{sid_2}").set({
            "answer_id": ans_id, "total_score": 100, "max_score": 100
        })

        self.service.sync_evaluations(self.teacher_actor, {"class_id": self.class_id, "path_id": path_id})

        prog_snap = self.db.collection("adaptiveStudentProgress").document(f"{self.class_id}__{path_id}__{sid_2}").get()
        prog = prog_snap.to_dict() or {}
        rec = prog.get("recommendation") or {}

        self.assertEqual(rec.get("target_type"), "advanced")
        self.assertEqual(rec.get("suggested_problem_id"), self.adv_prob_1)
        self.assertIn("심화 탐구", rec.get("reason", ""))
        self.assertEqual((prog.get("teacher_decision") or {}).get("status"), "pending")

    def test_teacher_gate_approve_flow(self):
        path_id = self._create_sample_path()
        self.service.launch_run(self.teacher_actor, {"class_id": self.class_id, "path_id": path_id})

        sid = self.student_ids[0]
        aid = f"{self.class_id}__{self.diag_prob_1}__{sid}"
        self.db.collection("answers").document(f"ans_{sid}").set({
            "id": f"ans_{sid}", "assignment_id": aid, "student_id": sid,
            "submission_status": "submitted", "current_version": 1
        })
        self.db.collection("selfReflections").document(f"ref_{sid}").set({
            "assignment_id": aid, "student_id": sid, "understanding": "need_help"
        })
        self.service.sync_evaluations(self.teacher_actor, {"class_id": self.class_id, "path_id": path_id})

        # Teacher approves recommendation
        dec_res = self.service.decide_recommendation(self.teacher_actor, {
            "class_id": self.class_id,
            "path_id": path_id,
            "student_id": sid,
            "decision": "approve",
            "teacher_note": "개념을 천천히 복습해 보세요.",
            "expected_revision": 1,
        })
        self.assertEqual(dec_res["status"], "success")
        self.assertEqual(dec_res["decision"], "approved")
        self.assertEqual(dec_res["assigned_problem_id"], self.rem_prob_1)

        # Assignment is NOW created!
        expected_aid = f"{self.class_id}__{self.rem_prob_1}__{sid}"
        self.assertEqual(dec_res["assigned_assignment_id"], expected_aid)
        a_snap = self.db.collection("assignments").document(expected_aid).get()
        self.assertTrue(a_snap.exists)
        self.assertEqual((a_snap.to_dict() or {}).get("path_step"), "personalized")

    def test_teacher_gate_modify_custom_problem(self):
        path_id = self._create_sample_path()
        self.service.launch_run(self.teacher_actor, {"class_id": self.class_id, "path_id": path_id})

        sid = self.student_ids[0]
        aid = f"{self.class_id}__{self.diag_prob_1}__{sid}"
        self.db.collection("answers").document(f"ans_{sid}").set({
            "id": f"ans_{sid}", "assignment_id": aid, "student_id": sid,
            "submission_status": "submitted", "current_version": 1
        })
        self.service.sync_evaluations(self.teacher_actor, {"class_id": self.class_id, "path_id": path_id})

        # Teacher overrides with advanced problem instead of recommended
        dec_res = self.service.decide_recommendation(self.teacher_actor, {
            "class_id": self.class_id,
            "path_id": path_id,
            "student_id": sid,
            "decision": "modify",
            "problem_id": self.adv_prob_1,
            "teacher_note": "직접 심화 문제로 도전해 봅니다.",
            "expected_revision": 1,
        })
        self.assertEqual(dec_res["decision"], "modified")
        self.assertEqual(dec_res["assigned_problem_id"], self.adv_prob_1)

        expected_aid = f"{self.class_id}__{self.adv_prob_1}__{sid}"
        a_snap = self.db.collection("assignments").document(expected_aid).get()
        self.assertTrue(a_snap.exists)

    def test_teacher_gate_dismiss_flow(self):
        path_id = self._create_sample_path()
        self.service.launch_run(self.teacher_actor, {"class_id": self.class_id, "path_id": path_id})

        sid = self.student_ids[0]
        aid = f"{self.class_id}__{self.diag_prob_1}__{sid}"
        self.db.collection("answers").document(f"ans_{sid}").set({
            "id": f"ans_{sid}", "assignment_id": aid, "student_id": sid,
            "submission_status": "submitted", "current_version": 1
        })
        self.service.sync_evaluations(self.teacher_actor, {"class_id": self.class_id, "path_id": path_id})

        # Teacher dismisses
        dec_res = self.service.decide_recommendation(self.teacher_actor, {
            "class_id": self.class_id,
            "path_id": path_id,
            "student_id": sid,
            "decision": "dismiss",
            "teacher_note": "개별 과제 대신 대면 지도로 진행합니다.",
            "expected_revision": 1,
        })
        self.assertEqual(dec_res["decision"], "dismissed")
        self.assertIsNone(dec_res["assigned_assignment_id"])

    def test_decision_revision_conflict(self):
        path_id = self._create_sample_path()
        self.service.launch_run(self.teacher_actor, {"class_id": self.class_id, "path_id": path_id})
        sid = self.student_ids[0]

        with self.assertRaises(IdentityError) as ctx:
            self.service.decide_recommendation(self.teacher_actor, {
                "class_id": self.class_id,
                "path_id": path_id,
                "student_id": sid,
                "decision": "dismiss",
                "expected_revision": 42,
            })
        self.assertEqual(ctx.exception.code, "ADAPTIVE_REVISION_CONFLICT")

    def test_student_state_privacy_and_neutral_framing(self):
        path_id = self._create_sample_path()
        self.service.launch_run(self.teacher_actor, {"class_id": self.class_id, "path_id": path_id})

        sid = self.student_ids[0]
        student_actor = self.student_actors[sid]

        # Query before completion
        state = self.service.get_state(student_actor, self.class_id, path_id)
        self.assertEqual(state["path_title"], "4학년 분수 개념 적응형 진단")
        self.assertEqual(state["next_activity"]["status"], "diagnostic_in_progress")
        self.assertNotIn("students", state, "Student must never see other students' data")

        # Complete and sync
        aid = f"{self.class_id}__{self.diag_prob_1}__{sid}"
        self.db.collection("answers").document(f"ans_{sid}").set({
            "id": f"ans_{sid}", "assignment_id": aid, "student_id": sid,
            "submission_status": "submitted", "current_version": 1
        })
        self.service.sync_evaluations(self.teacher_actor, {"class_id": self.class_id, "path_id": path_id})

        # Query while waiting for teacher gate
        state_waiting = self.service.get_state(student_actor, self.class_id, path_id)
        self.assertEqual(state_waiting["next_activity"]["status"], "waiting_teacher")
        self.assertIn("선생님이 다음 배움 활동을 확인", state_waiting["next_activity"]["message"])

        # Teacher approves
        self.service.decide_recommendation(self.teacher_actor, {
            "class_id": self.class_id,
            "path_id": path_id,
            "student_id": sid,
            "decision": "approve",
            "teacher_note": "그림을 보며 차근차근 풀어보세요.",
            "expected_revision": 1,
        })

        # Query after teacher approval
        state_ready = self.service.get_state(student_actor, self.class_id, path_id)
        self.assertEqual(state_ready["next_activity"]["status"], "ready")
        self.assertEqual(state_ready["next_activity"]["teacher_note"], "그림을 보며 차근차근 풀어보세요.")
        self.assertIn("선생님이 승인한 다음 배움 활동", state_ready["next_activity"]["message"])

        # Check concept-based framing (no rankings, no percentiles, no level labels)
        for progress in state_ready["concept_progress"]:
            self.assertIn("개념", progress["status_label"])
            self.assertNotIn("하위", progress["status_label"])
            self.assertNotIn("우수", progress["status_label"])

    def test_permission_boundaries(self):
        path_id = self._create_sample_path()

        # Other teacher cannot get or launch path
        with self.assertRaises(IdentityError) as ctx:
            self.service.get_path(self.other_teacher_actor, path_id)
        self.assertEqual(ctx.exception.code, "PATH_ACCESS_DENIED")

        with self.assertRaises(IdentityError) as ctx:
            self.service.launch_run(self.other_teacher_actor, {"class_id": self.class_id, "path_id": path_id})
        self.assertEqual(ctx.exception.code, "CLASS_ACCESS_DENIED")

        # Student cannot call teacher operations
        sid = self.student_ids[0]
        student_actor = self.student_actors[sid]
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_path(student_actor, {"title": "해킹"})
        self.assertEqual(ctx.exception.code, "TEACHER_REQUIRED")

        with self.assertRaises(IdentityError) as ctx:
            self.service.decide_recommendation(student_actor, {
                "class_id": self.class_id, "path_id": path_id, "student_id": sid, "decision": "approve"
            })
        self.assertEqual(ctx.exception.code, "TEACHER_REQUIRED")

    def test_audit_logs_recorded(self):
        path_id = self._create_sample_path()
        self.service.launch_run(self.teacher_actor, {"class_id": self.class_id, "path_id": path_id})

        actions = [doc.to_dict().get("action") for doc in self.db.collection("auditLogs").stream()]
        self.assertIn("adaptive_path_create", actions)
        self.assertIn("adaptive_run_launch", actions)

    def test_learning_extensions_dispatcher_integration(self):
        # 1. save path via write dispatcher
        save_payload = {
            "title": "디스패처 연동 진단 경로",
            "subject": "수학",
            "standards": [{"id": "std_frac_01", "code": "4수01-01", "body": "분수"}],
            "diagnostic_problem_ids": [self.diag_prob_1],
            "remedial_nodes": [{
                "standard_id": "std_frac_01", "problem_id": self.rem_prob_1, "title": "보충 문제"
            }],
        }
        res_save = self.le_service.write(self.teacher_actor, "adaptive-path-save", save_payload)
        self.assertEqual(res_save["status"], "saved")
        path_id = res_save["id"]

        # 2. list paths via read dispatcher
        paths = self.le_service.read(self.teacher_actor, "adaptive-paths", {})
        self.assertTrue(any(p["id"] == path_id for p in paths))

        # 3. get path detail via read dispatcher
        detail = self.le_service.read(self.teacher_actor, "adaptive-path-detail", {"path_id": [path_id]})
        self.assertEqual(detail["title"], "디스패처 연동 진단 경로")

        # 4. launch run via write dispatcher
        res_launch = self.le_service.write(self.teacher_actor, "adaptive-path-launch", {
            "class_id": self.class_id, "path_id": path_id
        })
        self.assertEqual(res_launch["status"], "launched")

        # 5. sync evaluations via write dispatcher
        res_sync = self.le_service.write(self.teacher_actor, "adaptive-path-sync", {
            "class_id": self.class_id, "path_id": path_id
        })
        self.assertEqual(res_sync["status"], "synced")

        # 6. get state via read dispatcher (teacher)
        t_state = self.le_service.read(self.teacher_actor, "adaptive-path-state", {
            "class_id": [self.class_id], "path_id": [path_id]
        })
        self.assertEqual(len(t_state["students"]), 3)

        # 7. get state via read dispatcher (student)
        s_actor = self.student_actors[self.student_ids[0]]
        s_state = self.le_service.read(s_actor, "adaptive-path-state", {
            "class_id": [self.class_id], "path_id": [path_id]
        })
        self.assertEqual(s_state["path_title"], "디스패처 연동 진단 경로")
        self.assertNotIn("students", s_state)

        # 8. decide via write dispatcher
        res_decide = self.le_service.write(self.teacher_actor, "adaptive-path-decide", {
            "class_id": self.class_id,
            "path_id": path_id,
            "student_id": self.student_ids[0],
            "decision": "dismiss",
            "expected_revision": 1,
        })
        self.assertEqual(res_decide["decision"], "dismissed")


if __name__ == "__main__":
    unittest.main()
