"""Unit tests for B16 Visual Interactive Materials and Quest Authoring.

Safety & Scope:
- Runs completely offline without real GCP or network dependencies.
- Tests visual branching card authoring, graph integrity validation, and revision conflict (409).
- Enforces free teacher sharing and cloning without fees or lock-in.
- Validates snapshot isolation on class assignment to protect active student runs.
- Verifies responsive touch and keyboard accessible step-by-step branching gameplay.
- Confirms student privacy and permissions boundaries.
- Validates LearningExtensions dispatcher integration.
"""
from datetime import datetime, timezone
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
TESTS_DIR = ROOT / "tests"
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from cloud.identity import IdentityError
from cloud.interactive_materials import InteractiveMaterialsService, MATERIALS, RUNS, PROGRESS
from cloud.learning_extensions import LearningExtensionsService
from test_firebase_learning_extensions import MockFirestore, MockIdentityService


class TestInteractiveMaterials(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.service = InteractiveMaterialsService(self.identity)
        self.le_service = LearningExtensionsService(self.identity, None, None, None, None)

        # Teachers
        self.teacher_id = "teacher_b16_01"
        self.teacher_actor = {"id": self.teacher_id, "role": "teacher", "name": "김교사"}
        self.db.collection("teachers").document(self.teacher_id).set({
            "uid": "uid_t_b16", "name": "김교사", "email": "kim@school.kr", "active": True
        })

        self.other_teacher_id = "teacher_b16_02"
        self.other_teacher_actor = {"id": self.other_teacher_id, "role": "teacher", "name": "이교사"}
        self.db.collection("teachers").document(self.other_teacher_id).set({
            "uid": "uid_other_b16", "name": "이교사", "email": "lee@school.kr", "active": True
        })

        # Class
        self.class_id = "class_b16"
        self.db.collection("classes").document(self.class_id).set({
            "id": self.class_id, "name": "4학년 1반", "owner_id": self.teacher_id, "active": True, "status": "active"
        })

        # Students
        self.stu_id = "stu_b16_01"
        self.stu_actor = {"id": self.stu_id, "role": "student", "name": "박학생"}
        self.db.collection("students").document(self.stu_id).set({
            "id": self.stu_id, "name": "박학생", "number": "1", "active": True
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.stu_id}").set({
            "class_id": self.class_id, "student_id": self.stu_id, "number": "1", "active": True
        })

        self.other_stu_id = "stu_b16_02"
        self.other_stu_actor = {"id": self.other_stu_id, "role": "student", "name": "최학생"}
        self.db.collection("students").document(self.other_stu_id).set({
            "id": self.other_stu_id, "name": "최학생", "number": "2", "active": True
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.other_stu_id}").set({
            "class_id": self.class_id, "student_id": self.other_stu_id, "number": "2", "active": True
        })

        # Sample valid nodes
        self.sample_nodes = [
            {
                "id": "card_start",
                "title": "미션 1: 현상 관찰",
                "body": "햇볕에 둔 물컵의 물이 줄어들었습니다. 왜 그럴까요?",
                "choices": [
                    {"id": "c1", "text": "공기 중으로 날아갔다 (증발)", "is_correct": True, "next_node_id": "card_final", "feedback": "정답입니다!"},
                    {"id": "c2", "text": "컵 바닥으로 스며들었다", "is_correct": False, "next_node_id": "card_hint", "feedback": "컵 바닥은 젖지 않았어요."}
                ],
                "hint_node_id": "card_hint",
                "is_terminal": False,
            },
            {
                "id": "card_hint",
                "title": "힌트: 컵 확인",
                "body": "유리컵은 물이 통과할 수 없습니다. 물은 어디로 갔을까요?",
                "choices": [
                    {"id": "c3", "text": "다시 도전하기", "is_correct": True, "next_node_id": "card_start", "feedback": "좋습니다!"}
                ],
                "hint_node_id": None,
                "is_terminal": False,
            },
            {
                "id": "card_final",
                "title": "미션 완료: 탐구 성공",
                "body": "축하합니다! 증발의 원리를 바르게 이해했습니다.",
                "choices": [],
                "hint_node_id": None,
                "is_terminal": True,
            }
        ]

    def test_author_create_and_read_material(self):
        saved = self.service.save_material(self.teacher_actor, {
            "title": "초등 과학 증발 퀘스트",
            "subject": "과학",
            "grade_band": "3~4학년군",
            "description": "관찰을 통해 증발을 추리하는 분기형 퀘스트",
            "start_node_id": "card_start",
            "nodes": self.sample_nodes,
        })
        self.assertEqual(saved["status"], "saved")
        self.assertEqual(saved["revision"], 0)
        mat_id = saved["id"]

        detail = self.service.get_material(self.teacher_actor, mat_id)
        self.assertEqual(detail["title"], "초등 과학 증발 퀘스트")
        self.assertEqual(detail["start_node_id"], "card_start")
        self.assertEqual(len(detail["nodes"]), 3)

        my_list = self.service.list_materials(self.teacher_actor)
        self.assertEqual(len(my_list), 1)
        self.assertEqual(my_list[0]["id"], mat_id)

    def test_update_material_and_concurrency(self):
        saved = self.service.save_material(self.teacher_actor, {
            "title": "초등 과학 증발 퀘스트",
            "subject": "과학",
            "start_node_id": "card_start",
            "nodes": self.sample_nodes,
        })
        mat_id = saved["id"]

        # Successful update with matching revision
        updated = self.service.save_material(self.teacher_actor, {
            "material_id": mat_id,
            "expected_revision": 0,
            "title": "초등 과학 증발 퀘스트 (개정판)",
            "subject": "과학",
            "start_node_id": "card_start",
            "nodes": self.sample_nodes,
        })
        self.assertEqual(updated["revision"], 1)

        # Conflict on stale revision
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_material(self.teacher_actor, {
                "material_id": mat_id,
                "expected_revision": 0,  # Stale: actual is 1
                "title": "충돌 시도",
                "subject": "과학",
                "start_node_id": "card_start",
                "nodes": self.sample_nodes,
            })
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual(ctx.exception.code, "INTERACTIVE_REVISION_CONFLICT")

    def test_node_validation_missing_start_node(self):
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_material(self.teacher_actor, {
                "title": "오류 테스트",
                "subject": "과학",
                "start_node_id": "non_existent_card",
                "nodes": self.sample_nodes,
            })
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(ctx.exception.code, "INVALID_START_NODE")

    def test_node_validation_broken_link(self):
        broken_nodes = [
            {
                "id": "card_start",
                "title": "시작 카드",
                "body": "설명",
                "choices": [
                    {"id": "c1", "text": "선택", "is_correct": True, "next_node_id": "ghost_card"}
                ],
                "hint_node_id": None,
                "is_terminal": False,
            }
        ]
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_material(self.teacher_actor, {
                "title": "링크 오류",
                "subject": "과학",
                "start_node_id": "card_start",
                "nodes": broken_nodes,
            })
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(ctx.exception.code, "INVALID_NODE_LINK")

    def test_node_validation_limits(self):
        # Empty nodes
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_material(self.teacher_actor, {
                "title": "빈 카드",
                "subject": "과학",
                "start_node_id": "n1",
                "nodes": [],
            })
        self.assertEqual(ctx.exception.status, 400)

    def test_free_sharing_and_cloning(self):
        # Teacher A creates material
        saved = self.service.save_material(self.teacher_actor, {
            "title": "공유용 과학 퀘스트",
            "subject": "과학",
            "start_node_id": "card_start",
            "nodes": self.sample_nodes,
        })
        mat_id = saved["id"]

        # Teacher B cannot clone before sharing
        with self.assertRaises(IdentityError) as ctx:
            self.service.clone_material(self.other_teacher_actor, {"source_id": mat_id})
        self.assertEqual(ctx.exception.status, 403)
        self.assertEqual(ctx.exception.code, "CLONE_NOT_ALLOWED")

        # Teacher A shares material to library
        share_res = self.service.share_material(self.teacher_actor, {"material_id": mat_id, "is_shared": True})
        self.assertTrue(share_res["is_shared"])

        # Check library list
        shared_list = self.service.list_shared_materials(self.other_teacher_actor, "과학")
        self.assertEqual(len(shared_list), 1)
        self.assertEqual(shared_list[0]["id"], mat_id)

        # Teacher B clones material for free
        cloned = self.service.clone_material(self.other_teacher_actor, {"source_id": mat_id})
        self.assertEqual(cloned["status"], "cloned")
        self.assertNotEqual(cloned["id"], mat_id)
        self.assertIn("사본", cloned["title"])

        # Cloned material belongs to Teacher B with revision 0
        b_mat = self.service.get_material(self.other_teacher_actor, cloned["id"])
        self.assertEqual(b_mat["owner_id"], self.other_teacher_id)
        self.assertEqual(b_mat["revision"], 0)
        self.assertFalse(b_mat["is_shared"])

    def test_class_assignment_snapshot_isolation(self):
        saved = self.service.save_material(self.teacher_actor, {
            "title": "격리 검증 퀘스트",
            "subject": "과학",
            "start_node_id": "card_start",
            "nodes": self.sample_nodes,
        })
        mat_id = saved["id"]

        # Assign to class
        assigned = self.service.assign_to_class(self.teacher_actor, {
            "class_id": self.class_id,
            "material_id": mat_id,
        })
        run_id = assigned["run_id"]
        self.assertEqual(run_id, f"{self.class_id}__{mat_id}")

        # Teacher modifies the authoring version
        modified_nodes = [
            {
                "id": "card_start",
                "title": "완전히 바뀐 시작 카드",
                "body": "수정된 본문",
                "choices": [],
                "hint_node_id": None,
                "is_terminal": True,
            }
        ]
        self.service.save_material(self.teacher_actor, {
            "material_id": mat_id,
            "expected_revision": 0,
            "title": "격리 검증 퀘스트 (대폭 수정)",
            "subject": "과학",
            "start_node_id": "card_start",
            "nodes": modified_nodes,
        })

        # Assigned run snapshot remains unchanged
        run_snap = self.db.collection(RUNS).document(run_id).get().to_dict()
        snapshot_nodes = run_snap["snapshot"]["nodes"]
        self.assertEqual(len(snapshot_nodes), 3)
        self.assertEqual(snapshot_nodes[0]["title"], "미션 1: 현상 관찰")

    def test_student_step_play_correct_and_hint_branch(self):
        saved = self.service.save_material(self.teacher_actor, {
            "title": "학생 플레이 테스트 퀘스트",
            "subject": "과학",
            "start_node_id": "card_start",
            "nodes": self.sample_nodes,
        })
        mat_id = saved["id"]
        self.service.assign_to_class(self.teacher_actor, {"class_id": self.class_id, "material_id": mat_id})

        # Student checks play state (initializes at card_start)
        play_state = self.service.get_play_state(self.stu_actor, self.class_id, mat_id)
        self.assertEqual(play_state["current_node"]["id"], "card_start")
        self.assertEqual(play_state["attempts_count"], 0)
        # Verify correct answer flag is not leaked to student
        for ch in play_state["current_node"]["choices"]:
            self.assertNotIn("is_correct", ch)
            self.assertNotIn("next_node_id", ch)

        # Student picks incorrect choice c2 -> should route to hint card
        step1 = self.service.step_play(self.stu_actor, {
            "class_id": self.class_id,
            "material_id": mat_id,
            "node_id": "card_start",
            "choice_id": "c2",
        })
        self.assertFalse(step1["is_correct"])
        self.assertIn("컵 바닥은 젖지 않았어요", step1["feedback"])
        self.assertEqual(step1["next_node"]["id"], "card_hint")
        self.assertFalse(step1["is_completed"])

        # Student is on hint card, picks choice c3 -> routes back to card_start
        step2 = self.service.step_play(self.stu_actor, {
            "class_id": self.class_id,
            "material_id": mat_id,
            "node_id": "card_hint",
            "choice_id": "c3",
        })
        self.assertTrue(step2["is_correct"])
        self.assertEqual(step2["next_node"]["id"], "card_start")

        # Student picks correct choice c1 -> routes to card_final
        step3 = self.service.step_play(self.stu_actor, {
            "class_id": self.class_id,
            "material_id": mat_id,
            "node_id": "card_start",
            "choice_id": "c1",
        })
        self.assertTrue(step3["is_correct"])
        self.assertEqual(step3["next_node"]["id"], "card_final")
        self.assertTrue(step3["is_completed"])
        self.assertEqual(step3["status"], "completed")

        # Teacher views class play progress
        teacher_view = self.service.get_play_state(self.teacher_actor, self.class_id, mat_id)
        self.assertEqual(len(teacher_view["students"]), 1)
        stu_prog = teacher_view["students"][0]
        self.assertEqual(stu_prog["student_id"], self.stu_id)
        self.assertEqual(stu_prog["status"], "completed")
        self.assertEqual(stu_prog["attempts_count"], 3)
        self.assertIsNotNone(stu_prog["completed_at"])

    def test_student_privacy_and_permissions(self):
        saved = self.service.save_material(self.teacher_actor, {
            "title": "비공개 퀘스트",
            "subject": "과학",
            "start_node_id": "card_start",
            "nodes": self.sample_nodes,
        })
        mat_id = saved["id"]

        # Student cannot author or update materials
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_material(self.stu_actor, {
                "title": "학생이 작성 시도",
                "subject": "과학",
                "start_node_id": "card_start",
                "nodes": self.sample_nodes,
            })
        self.assertEqual(ctx.exception.status, 403)
        self.assertEqual(ctx.exception.code, "TEACHER_REQUIRED")

        # Student cannot play unassigned quest
        with self.assertRaises(IdentityError) as ctx:
            self.service.get_play_state(self.stu_actor, self.class_id, mat_id)
        self.assertEqual(ctx.exception.status, 404)
        self.assertEqual(ctx.exception.code, "RUN_NOT_FOUND")

        # Assign to class
        self.service.assign_to_class(self.teacher_actor, {"class_id": self.class_id, "material_id": mat_id})

        # Non-member student cannot play
        unauthorized_stu = {"id": "stu_outsider", "role": "student", "name": "외부학생"}
        self.db.collection("students").document("stu_outsider").set({"id": "stu_outsider", "name": "외부학생", "active": True})
        with self.assertRaises(IdentityError) as ctx:
            self.service.get_play_state(unauthorized_stu, self.class_id, mat_id)
        self.assertEqual(ctx.exception.status, 403)

    # -- MENU-M11 (a): answer key hidden, run list, unassign -------------------

    def _save_and_assign(self, title="M11 퀘스트"):
        saved = self.service.save_material(self.teacher_actor, {
            "title": title, "subject": "과학", "description": "설명",
            "start_node_id": "card_start", "nodes": self.sample_nodes,
        })
        self.service.assign_to_class(self.teacher_actor, {"class_id": self.class_id, "material_id": saved["id"]})
        return saved["id"]

    def _read(self, actor, action, query=None):
        return self.le_service.read(actor, action, query or {})

    def test_student_cannot_read_authoring_material(self):
        mat_id = self._save_and_assign()
        with self.assertRaises(IdentityError) as ctx:
            self._read(self.stu_actor, "interactive-material-detail", {"material_id": [mat_id]})
        self.assertEqual(ctx.exception.status, 403)
        self.assertEqual(ctx.exception.code, "MATERIAL_ACCESS_DENIED")
        for action in ("interactive-materials", "interactive-materials-shared"):
            with self.assertRaises(IdentityError) as ctx:
                self._read(self.stu_actor, action, {})
            self.assertEqual(ctx.exception.status, 403)
        # Teacher still reads as before
        self.assertEqual(self._read(self.teacher_actor, "interactive-material-detail", {"material_id": [mat_id]})["id"], mat_id)
        self.assertTrue(self._read(self.teacher_actor, "interactive-materials", {}))

    def test_student_run_list_status_and_no_leak(self):
        mat_id = self._save_and_assign()
        # a second class the student does not belong to
        self.db.collection("classes").document("class_other").set({
            "id": "class_other", "name": "다른 반", "owner_id": self.teacher_id, "active": True, "status": "active"
        })
        self.service.assign_to_class(self.teacher_actor, {"class_id": "class_other", "material_id": mat_id})

        runs = self._read(self.stu_actor, "interactive-material-runs", {})
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["class_id"], self.class_id)
        self.assertEqual(runs[0]["material_id"], mat_id)
        self.assertEqual(runs[0]["title"], "M11 퀘스트")
        self.assertEqual(runs[0]["status"], "not_started")
        self.assertEqual(set(runs[0]), {"class_id", "material_id", "title", "description", "status", "completed_at", "assigned_at"})
        dump = repr(runs)
        for forbidden in ("is_correct", "nodes", "choices", "정답입니다", "card_start", "feedback"):
            self.assertNotIn(forbidden, dump)

        self.service.get_play_state(self.stu_actor, self.class_id, mat_id)
        self.assertEqual(self._read(self.stu_actor, "interactive-material-runs", {})[0]["status"], "in_progress")
        self.service.step_play(self.stu_actor, {"class_id": self.class_id, "material_id": mat_id, "node_id": "card_start", "choice_id": "c1"})
        done = self._read(self.stu_actor, "interactive-material-runs", {"class_id": [self.class_id]})
        self.assertEqual(done[0]["status"], "completed")
        self.assertIsNotNone(done[0]["completed_at"])

        with self.assertRaises(IdentityError) as ctx:
            self._read(self.stu_actor, "interactive-material-runs", {"class_id": ["class_other"]})
        self.assertEqual(ctx.exception.status, 403)

    def test_teacher_run_list(self):
        mat_id = self._save_and_assign()
        with self.assertRaises(IdentityError) as ctx:
            self._read(self.teacher_actor, "interactive-material-runs", {})
        self.assertEqual(ctx.exception.status, 400)
        with self.assertRaises(IdentityError) as ctx:
            self._read(self.other_teacher_actor, "interactive-material-runs", {"class_id": [self.class_id]})
        self.assertEqual(ctx.exception.status, 403)

        self.service.get_play_state(self.stu_actor, self.class_id, mat_id)
        self.service.get_play_state(self.other_stu_actor, self.class_id, mat_id)
        self.service.step_play(self.stu_actor, {"class_id": self.class_id, "material_id": mat_id, "node_id": "card_start", "choice_id": "c1"})
        runs = self._read(self.teacher_actor, "interactive-material-runs", {"class_id": [self.class_id]})
        self.assertEqual(len(runs), 1)
        self.assertEqual((runs[0]["started"], runs[0]["completed"], runs[0]["nodes_count"]), (2, 1, 3))
        self.assertEqual(runs[0]["status"], "active")

        self.service.unassign_from_class(self.teacher_actor, {"class_id": self.class_id, "material_id": mat_id})
        runs = self._read(self.teacher_actor, "interactive-material-runs", {"class_id": [self.class_id]})
        self.assertEqual(runs[0]["status"], "closed")
        # closed runs vanish from the student list
        self.assertEqual(self._read(self.stu_actor, "interactive-material-runs", {}), [])

    def test_unassign_blocks_students_and_reassign_restores(self):
        mat_id = self._save_and_assign()
        self.service.get_play_state(self.stu_actor, self.class_id, mat_id)
        # permission and missing run
        with self.assertRaises(IdentityError) as ctx:
            self.le_service.write(self.other_teacher_actor, "interactive-material-unassign", {"class_id": self.class_id, "material_id": mat_id})
        self.assertEqual(ctx.exception.status, 403)
        with self.assertRaises(IdentityError) as ctx:
            self.le_service.write(self.stu_actor, "interactive-material-unassign", {"class_id": self.class_id, "material_id": mat_id})
        self.assertEqual(ctx.exception.status, 403)
        with self.assertRaises(IdentityError) as ctx:
            self.service.unassign_from_class(self.teacher_actor, {"class_id": self.class_id, "material_id": "nope"})
        self.assertEqual(ctx.exception.status, 404)

        res = self.le_service.write(self.teacher_actor, "interactive-material-unassign", {"class_id": self.class_id, "material_id": mat_id})
        self.assertEqual(res["status"], "closed")
        logs = [d.to_dict() for d in self.db.collection("auditLogs").stream()]
        self.assertTrue(any(l.get("action") == "interactive_run_unassign" for l in logs))

        with self.assertRaises(IdentityError) as ctx:
            self._read(self.stu_actor, "interactive-material-play", {"class_id": [self.class_id], "material_id": [mat_id]})
        self.assertEqual((ctx.exception.status, ctx.exception.code), (403, "RUN_CLOSED"))
        with self.assertRaises(IdentityError) as ctx:
            self.service.step_play(self.stu_actor, {"class_id": self.class_id, "material_id": mat_id, "node_id": "card_start", "choice_id": "c1"})
        self.assertEqual((ctx.exception.status, ctx.exception.code), (403, "RUN_CLOSED"))
        # teacher can still read progress, and the progress record is kept
        view = self.service.get_play_state(self.teacher_actor, self.class_id, mat_id)
        self.assertEqual(view["status"], "closed")
        self.assertEqual(len(view["students"]), 1)

        self.service.assign_to_class(self.teacher_actor, {"class_id": self.class_id, "material_id": mat_id})
        again = self.service.get_play_state(self.stu_actor, self.class_id, mat_id)
        self.assertEqual(again["current_node"]["id"], "card_start")
        self.assertEqual(len(self.service.get_play_state(self.teacher_actor, self.class_id, mat_id)["students"]), 1)

    def test_learning_extensions_dispatcher_integration(self):
        # 1. Write: interactive-material-save
        save_res = self.le_service.write(self.teacher_actor, "interactive-material-save", {
            "title": "디스패처 통합 테스트 퀘스트",
            "subject": "과학",
            "start_node_id": "card_start",
            "nodes": self.sample_nodes,
        })
        mat_id = save_res["id"]
        self.assertEqual(save_res["status"], "saved")

        # 2. Read: interactive-materials
        mat_list = self.le_service.read(self.teacher_actor, "interactive-materials", {})
        self.assertTrue(any(m["id"] == mat_id for m in mat_list))

        # 3. Read: interactive-material-detail
        mat_detail = self.le_service.read(self.teacher_actor, "interactive-material-detail", {"material_id": [mat_id]})
        self.assertEqual(mat_detail["title"], "디스패처 통합 테스트 퀘스트")

        # 4. Write: interactive-material-share
        share_res = self.le_service.write(self.teacher_actor, "interactive-material-share", {
            "material_id": mat_id,
            "is_shared": True,
        })
        self.assertTrue(share_res["is_shared"])

        # 5. Read: interactive-materials-shared
        shared_list = self.le_service.read(self.other_teacher_actor, "interactive-materials-shared", {"query": ["디스패처"]})
        self.assertEqual(len(shared_list), 1)

        # 6. Write: interactive-material-clone
        clone_res = self.le_service.write(self.other_teacher_actor, "interactive-material-clone", {
            "source_id": mat_id,
        })
        self.assertEqual(clone_res["status"], "cloned")

        # 7. Write: interactive-material-assign
        assign_res = self.le_service.write(self.teacher_actor, "interactive-material-assign", {
            "class_id": self.class_id,
            "material_id": mat_id,
        })
        self.assertEqual(assign_res["status"], "assigned")

        # 8. Read: interactive-material-play (student)
        play_state = self.le_service.read(self.stu_actor, "interactive-material-play", {
            "class_id": [self.class_id],
            "material_id": [mat_id],
        })
        self.assertEqual(play_state["current_node"]["id"], "card_start")

        # 9. Write: interactive-material-step (student)
        step_res = self.le_service.write(self.stu_actor, "interactive-material-step", {
            "class_id": self.class_id,
            "material_id": mat_id,
            "node_id": "card_start",
            "choice_id": "c1",
        })
        self.assertTrue(step_res["is_correct"])
        self.assertTrue(step_res["is_completed"])


if __name__ == "__main__":
    unittest.main()
