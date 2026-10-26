"""Comprehensive Integration Tests for '함께 탐구실' (Together Inquiry Lab).

Verifies:
1. Teacher activity creation and class ownership enforcement.
2. Group formation: auto-assignment (roles) and manual assignment.
3. Role rotation (cycle: 진행자 -> 기록자 -> 발표자 -> 자료 탐색자).
4. Activity lifecycle: status transitions, stage progression, clone, and delete.
5. Entry code & QR validation: active join, expiration on finish, rejection on pause.
6. Student boundary isolation: students can only access their own group workspace.
7. Shared notes synchronization with optimistic locking and conflict resolution.
8. Cooperative mission linking with graceful degradation on missing quiz/game.
9. Group reflection sharing and strict individual exit ticket confidentiality.
10. Teacher observation notes and live activity summary aggregation.
"""

from __future__ import annotations

import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from 서버.essay_service import EssayService
from 서버.inquiry_service import InquiryError, InquiryService


class TestTogetherInquiryWorkflow(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_inquiry.sqlite3")

        # Initialize EssayService to set up base schema (users, classes, class_members, problems)
        self.essay_service = EssayService(self.db_path)
        self.inquiry_service = InquiryService(self.db_path)

        # Seed test data: 1 Teacher, 1 Other Teacher, 1 Class, 6 Students
        self._seed_test_data()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _seed_test_data(self):
        with self.inquiry_service.connection() as db:
            # Teachers
            db.execute("INSERT INTO users (id, role, display_name, status, created_at) VALUES ('t1', 'teacher', '김선생', 'active', '2026-10-18T00:00:00Z')")
            db.execute("INSERT INTO users (id, role, display_name, status, created_at) VALUES ('t2', 'teacher', '박선생', 'active', '2026-10-18T00:00:00Z')")

            # Class owned by t1
            db.execute("INSERT INTO classes (id, name, teacher_id, grade, section, status, created_at) VALUES ('c1', '5학년 1반', 't1', '5', '1', 'active', '2026-10-18T00:00:00Z')")

            # 6 Active Students in c1
            for i in range(1, 7):
                s_id = f"s{i}"
                db.execute("INSERT INTO users (id, role, display_name, status, created_at) VALUES (?, 'student', ?, 'active', '2026-10-18T00:00:00Z')", (s_id, f"학생{i}"))
                db.execute("INSERT INTO class_members (class_id, student_id, number, status, joined_at) VALUES ('c1', ?, ?, 'active', '2026-10-18T00:00:00Z')", (s_id, str(i)))

            # Quiz problem created by t1
            db.execute("""
                INSERT INTO problems (id, author_id, title, subject, body, status, created_at, updated_at)
                VALUES ('prob1', 't1', '물의 상태 변화 퀴즈', '과학', '물이 수증기로 변하는 현상을 무엇이라고 할까요?', 'active', '2026-10-18T00:00:00Z', '2026-10-18T00:00:00Z')
            """)

    # 1. Activity Creation & Ownership
    def test_01_activity_creation_and_class_ownership(self):
        # Teacher t1 owns class c1 -> success
        payload = {
            "class_id": "c1",
            "title": "물의 증발 탐구",
            "learning_goal": "물의 증발 조건을 탐구하고 모둠 결론을 도출한다.",
            "guide": "생각 카드를 붙이고 토의하세요.",
            "expected_duration": 40,
            "stages": ["문제 발견", "자유 탐색", "모둠 토의", "결론 및 나눔"],
            "mission_config": {"type": "quiz", "problem_id": "prob1", "description": "퀴즈 정답 이유 토의"},
        }
        activity = self.inquiry_service.create_activity("t1", payload)
        self.assertEqual(activity["title"], "물의 증발 탐구")
        self.assertEqual(activity["status"], "waiting")
        self.assertEqual(len(activity["entry_code"]), 6)
        self.assertEqual(len(activity["stages"]), 4)

        # Other teacher t2 cannot create activity in c1
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.create_activity("t2", payload)
        self.assertEqual(ctx.exception.status, 403)

        # Student cannot create activity
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.create_activity("s1", payload)
        self.assertEqual(ctx.exception.status, 403)

    # 2. Group Auto & Manual Formation
    def test_02_group_formation_auto_and_manual(self):
        activity = self.inquiry_service.create_activity("t1", {
            "class_id": "c1", "title": "탐구 활동", "learning_goal": "목표",
        })
        act_id = activity["id"]

        # Auto assign into groups of 3 (6 students -> 2 groups of 3)
        groups = self.inquiry_service.auto_assign_groups("t1", act_id, group_size=3, method="sequential")
        self.assertEqual(len(groups), 2)
        total_members = sum(len(g["members"]) for g in groups)
        self.assertEqual(total_members, 6)

        # Check roles assigned
        for g in groups:
            roles = [m["role"] for m in g["members"]]
            self.assertIn("진행자", roles)
            self.assertIn("기록자", roles)
            self.assertIn("발표자", roles)

        # Manual assignment test
        manual_data = [
            {"name": "청룡모둠", "color": "#1E6B4B", "members": [{"student_id": "s1", "role": "진행자"}, {"student_id": "s2", "role": "기록자"}]},
            {"name": "백호모둠", "color": "#2563EB", "members": [{"student_id": "s3", "role": "진행자"}, {"student_id": "s4", "role": "발표자"}]},
        ]
        m_groups = self.inquiry_service.manual_assign_groups("t1", act_id, manual_data)
        self.assertEqual(len(m_groups), 2)
        self.assertEqual(m_groups[0]["name"], "청룡모둠")

        # Duplicate student in manual assign must be rejected
        dup_data = [
            {"name": "A", "members": [{"student_id": "s1"}]},
            {"name": "B", "members": [{"student_id": "s1"}]},
        ]
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.manual_assign_groups("t1", act_id, dup_data)
        self.assertEqual(ctx.exception.status, 400)

        # Invalid student not in class must be rejected
        invalid_data = [
            {"name": "외부모둠", "members": [{"student_id": "s99_unknown"}]}
        ]
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.manual_assign_groups("t1", act_id, invalid_data)
        self.assertEqual(ctx.exception.status, 403)

        # Surplus group non-destructive retention: reduce 2 groups down to 1
        one_group_data = [
            {"name": "통합모둠", "members": [{"student_id": "s1"}, {"student_id": "s2"}, {"student_id": "s3"}]}
        ]
        g_one = self.inquiry_service.manual_assign_groups("t1", act_id, one_group_data)
        self.assertEqual(len(g_one), 1)

        # The surplus group is preserved with status='inactive' in SQLite
        with self.inquiry_service.read_connection() as db:
            all_groups = db.execute("SELECT id, status FROM inquiry_groups WHERE activity_id=?", (act_id,)).fetchall()
            self.assertEqual(len(all_groups), 2)
            inactive_groups = [g for g in all_groups if g["status"] == "inactive"]
            self.assertEqual(len(inactive_groups), 1)

        # History snapshot retrieval and restore
        history = self.inquiry_service.get_group_history("t1", act_id)
        self.assertGreaterEqual(len(history), 1)
        restored = self.inquiry_service.restore_group_snapshot("t1", act_id, history[0]["id"])
        self.assertEqual(len(restored), 2)

    # 3. Role Rotation
    def test_03_role_rotation(self):
        activity = self.inquiry_service.create_activity("t1", {
            "class_id": "c1", "title": "역할 순환 활동", "learning_goal": "목표",
        })
        groups = self.inquiry_service.auto_assign_groups("t1", activity["id"], group_size=3, method="sequential")
        g1 = groups[0]
        initial_roles = [m["role"] for m in g1["members"]]

        # Rotate roles
        rotated = self.inquiry_service.rotate_group_roles("t1", activity["id"])
        r_g1 = rotated[0]
        new_roles = [m["role"] for m in r_g1["members"]]

        # Roles should shift by 1 position (last role moves to first)
        expected_shifted = [initial_roles[-1]] + initial_roles[:-1]
        self.assertEqual(new_roles, expected_shifted)

    # 4. Activity Lifecycle & Status Transitions
    def test_04_activity_lifecycle_status_and_stages(self):
        act = self.inquiry_service.create_activity("t1", {
            "class_id": "c1", "title": "생명 탐구", "learning_goal": "식물의 한살이",
            "stages": ["1. 씨앗 관찰", "2. 싹 트기", "3. 열매 맺기"],
        })
        act_id = act["id"]

        # Advance stage
        updated_stage = self.inquiry_service.set_activity_stage("t1", act_id, 1)
        self.assertEqual(updated_stage["current_stage_index"], 1)

        # Stage out of bounds error
        with self.assertRaises(InquiryError):
            self.inquiry_service.set_activity_stage("t1", act_id, 99)

        # Start activity
        started = self.inquiry_service.set_activity_status("t1", act_id, "in_progress")
        self.assertEqual(started["status"], "in_progress")

        # Pause activity
        paused = self.inquiry_service.set_activity_status("t1", act_id, "paused")
        self.assertEqual(paused["status"], "paused")

        # Clone activity
        cloned = self.inquiry_service.clone_activity("t1", act_id)
        self.assertIn("(복사본)", cloned["title"])
        self.assertNotEqual(cloned["entry_code"], act["entry_code"])
        self.assertEqual(cloned["status"], "waiting")

        # Finish activity
        finished = self.inquiry_service.set_activity_status("t1", act_id, "finished")
        self.assertEqual(finished["status"], "finished")
        self.assertEqual(finished["code_active"], 0)
        self.assertIsNotNone(finished["closed_at"])

        # Delete activity
        del_res = self.inquiry_service.delete_activity("t1", act_id)
        self.assertTrue(del_res["deleted"])
        with self.assertRaises(InquiryError):
            self.inquiry_service.get_activity("t1", act_id)

    # 5. Code & QR Entry Validation
    def test_05_code_and_qr_entry(self):
        act = self.inquiry_service.create_activity("t1", {
            "class_id": "c1", "title": "QR 입장 활동", "learning_goal": "목표",
        })
        self.inquiry_service.auto_assign_groups("t1", act["id"], group_size=3)
        code = act["entry_code"]

        # Active activity entry with student_id
        join_res = self.inquiry_service.join_activity_by_code(code, student_id="s1")
        self.assertEqual(join_res["activity_id"], act["id"])
        self.assertIsNotNone(join_res["my_group"])

        # Student not in class c1 cannot join
        with self.inquiry_service.connection() as db:
            db.execute("INSERT INTO users (id, role, display_name, status, created_at) VALUES ('s99', 'student', '외부학생', 'active', '2026-10-18T00:00:00Z')")
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.join_activity_by_code(code, student_id="s99")
        self.assertEqual(ctx.exception.status, 403)

        # Paused activity entry rejected
        self.inquiry_service.set_activity_status("t1", act["id"], "paused")
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.join_activity_by_code(code, student_id="s1")
        self.assertEqual(ctx.exception.status, 403)
        self.assertIn("일시 정지", str(ctx.exception))

        # Finished activity entry rejected
        self.inquiry_service.set_activity_status("t1", act["id"], "finished")
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.join_activity_by_code(code, student_id="s1")
        self.assertEqual(ctx.exception.status, 403)
        self.assertIn("만료", str(ctx.exception))

    # 6. Group Boundary Isolation
    def test_06_group_workspace_isolation(self):
        act = self.inquiry_service.create_activity("t1", {
            "class_id": "c1", "title": "격리 검증 활동", "learning_goal": "목표",
        })
        act_id = act["id"]
        # Manual assign: s1, s2 in g1; s3, s4 in g2
        groups = self.inquiry_service.manual_assign_groups("t1", act_id, [
            {"name": "1모둠", "members": [{"student_id": "s1"}, {"student_id": "s2"}]},
            {"name": "2모둠", "members": [{"student_id": "s3"}, {"student_id": "s4"}]},
        ])
        g1_id, g2_id = groups[0]["id"], groups[1]["id"]

        # s1 can access g1
        ws1 = self.inquiry_service.get_group_workspace("s1", act_id, g1_id)
        self.assertEqual(ws1["group"]["id"], g1_id)

        # s1 attempting to access g2 workspace MUST be rejected
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.get_group_workspace("s1", act_id, g2_id)
        self.assertEqual(ctx.exception.status, 403)

        # Teacher t1 can access any group workspace
        ws_t_g1 = self.inquiry_service.get_group_workspace("t1", act_id, g1_id)
        self.assertEqual(ws_t_g1["group"]["id"], g1_id)
        ws_t_g2 = self.inquiry_service.get_group_workspace("t1", act_id, g2_id)
        self.assertEqual(ws_t_g2["group"]["id"], g2_id)

    # 7. Shared Notes & Optimistic Locking Sync
    def test_07_shared_notes_optimistic_locking(self):
        act = self.inquiry_service.create_activity("t1", {
            "class_id": "c1", "title": "동기화 활동", "learning_goal": "목표",
        })
        act_id = act["id"]
        groups = self.inquiry_service.manual_assign_groups("t1", act_id, [
            {"name": "1모둠", "members": [{"student_id": "s1"}, {"student_id": "s2"}]},
        ])
        g_id = groups[0]["id"]
        self.inquiry_service.set_activity_status("t1", act_id, "in_progress")

        # Initial workspace version should be 1
        ws = self.inquiry_service.get_group_workspace("s1", act_id, g_id)
        self.assertEqual(ws["shared_notes"]["version"], 1)

        # Student s1 adds idea card -> atomic version bump to 2
        card_res = self.inquiry_service.add_idea_card("s1", act_id, g_id, {"text": "온도가 높으면 증발이 빨라진다", "category": "발견"})
        self.assertEqual(card_res["version"], 2)
        self.assertEqual(card_res["cards_count"], 1)

        # Student s2 updates shared conclusion with expected_version=2 -> succeeds and bumps to 3
        sync_res = self.inquiry_service.sync_shared_notes("s2", act_id, g_id, {
            "expected_version": 2,
            "conclusion": "모둠 토의 결과, 온도와 바람이 증발에 영향을 준다.",
        })
        self.assertFalse(sync_res["conflict"])
        self.assertEqual(sync_res["version"], 3)

        # Student s1 tries to save with stale version=2 -> 409 conflict returned with latest data
        conflict_res = self.inquiry_service.sync_shared_notes("s1", act_id, g_id, {
            "expected_version": 2,
            "conclusion": "온도만 중요하다고 생각합니다.",
        })
        self.assertTrue(conflict_res["conflict"])
        self.assertEqual(conflict_res["current_version"], 3)
        self.assertEqual(conflict_res["shared_notes"]["conclusion"], "모둠 토의 결과, 온도와 바람이 증발에 영향을 준다.")

    # 8. Cooperative Mission Linking & Graceful Degradation
    def test_08_mission_linking_and_graceful_degradation(self):
        # 1) Valid quiz mission
        act1 = self.inquiry_service.create_activity("t1", {
            "class_id": "c1", "title": "퀴즈 미션 활동", "learning_goal": "목표",
            "mission_config": {"type": "quiz", "problem_id": "prob1", "description": "100점 맞기"},
        })
        act1_detail = self.inquiry_service.get_activity("t1", act1["id"])
        self.assertTrue(act1_detail["mission_status"]["available"])
        self.assertEqual(act1_detail["mission_status"]["problem_id"], "prob1")

        # 2) Missing / deleted quiz mission -> graceful degradation without crashing
        act2 = self.inquiry_service.create_activity("t1", {
            "class_id": "c1", "title": "없는 퀴즈 활동", "learning_goal": "목표",
            "mission_config": {"type": "quiz", "problem_id": "non_existent_prob", "description": "대체 미션"},
        })
        act2_detail = self.inquiry_service.get_activity("t1", act2["id"])
        self.assertFalse(act2_detail["mission_status"]["available"])
        self.assertIn("찾을 수 없습니다", act2_detail["mission_status"]["message"])

        # 3) Valid game mission
        act3 = self.inquiry_service.create_activity("t1", {
            "class_id": "c1", "title": "게임 미션 활동", "learning_goal": "목표",
            "mission_config": {"type": "game", "game_id": "fraction_blitz", "description": "분수 연산 협력"},
        })
        act3_detail = self.inquiry_service.get_activity("t1", act3["id"])
        self.assertTrue(act3_detail["mission_status"]["available"])

        # 4) Missing game mission -> graceful degradation
        act4 = self.inquiry_service.create_activity("t1", {
            "class_id": "c1", "title": "없는 게임 활동", "learning_goal": "목표",
            "mission_config": {"type": "game", "game_id": "unknown_future_game", "description": "대체"},
        })
        act4_detail = self.inquiry_service.get_activity("t1", act4["id"])
        self.assertFalse(act4_detail["mission_status"]["available"])

    # 9. Group Reflection & Exit Ticket Confidentiality
    def test_09_reflection_and_exit_ticket_confidentiality(self):
        act = self.inquiry_service.create_activity("t1", {
            "class_id": "c1", "title": "성찰 및 티켓 활동", "learning_goal": "목표",
        })
        act_id = act["id"]
        groups = self.inquiry_service.manual_assign_groups("t1", act_id, [
            {"name": "1모둠", "members": [{"student_id": "s1"}, {"student_id": "s2"}]},
        ])
        g_id = groups[0]["id"]
        self.inquiry_service.set_activity_status("t1", act_id, "in_progress")

        # Group reflection update by s1
        ref_res = self.inquiry_service.update_group_reflection("s1", act_id, g_id, {
            "collaboration_praise": "s2가 기록을 꼼꼼하게 잘해줬습니다.",
            "evidence_used": "비커에 담긴 물이 줄어든 사진 자료",
            "next_improvements": "시간 배분을 더 잘하기",
        })
        self.assertEqual(ref_res["collaboration_praise"], "s2가 기록을 꼼꼼하게 잘해줬습니다.")

        # Both s1 and s2 can see the group reflection
        ws_s1 = self.inquiry_service.get_group_workspace("s1", act_id, g_id)
        ws_s2 = self.inquiry_service.get_group_workspace("s2", act_id, g_id)
        self.assertEqual(ws_s1["reflection"]["collaboration_praise"], ws_s2["reflection"]["collaboration_praise"])

        # Student s1 submits exit ticket
        t1_res = self.inquiry_service.submit_exit_ticket("s1", act_id, {
            "my_contribution": "자료 탐색을 도왔습니다.",
            "learned_new": "증발은 모든 온도에서 일어난다는 점",
            "remaining_questions": "바람의 세기와 증발의 정확한 수식 관계는 무엇인가요?",
        })
        self.assertTrue(t1_res["submitted"])

        # CONFIDENTIALITY CHECK:
        # s1's workspace contains s1's exit ticket
        ws_s1 = self.inquiry_service.get_group_workspace("s1", act_id, g_id)
        self.assertIsNotNone(ws_s1["my_exit_ticket"])
        self.assertEqual(ws_s1["my_exit_ticket"]["learned_new"], "증발은 모든 온도에서 일어난다는 점")

        # s2's workspace MUST NOT contain s1's exit ticket!
        ws_s2 = self.inquiry_service.get_group_workspace("s2", act_id, g_id)
        self.assertIsNone(ws_s2["my_exit_ticket"])

    # 10. Teacher Observation Notes & Full Summary
    def test_10_teacher_observation_notes_and_summary(self):
        act = self.inquiry_service.create_activity("t1", {
            "class_id": "c1", "title": "종합 관제 활동", "learning_goal": "목표",
        })
        act_id = act["id"]
        groups = self.inquiry_service.manual_assign_groups("t1", act_id, [
            {"name": "1모둠", "members": [{"student_id": "s1"}, {"student_id": "s2"}]},
            {"name": "2모둠", "members": [{"student_id": "s3"}, {"student_id": "s4"}]},
        ])
        g1_id = groups[0]["id"]
        self.inquiry_service.set_activity_status("t1", act_id, "in_progress")

        # Teacher records observation note for g1
        t_note = self.inquiry_service.save_teacher_note("t1", act_id, g1_id, "1모둠은 s1과 s2의 역할 분담이 매우 원활함")
        self.assertTrue(t_note["saved"])

        # s1 submits exit ticket
        self.inquiry_service.submit_exit_ticket("s1", act_id, {
            "my_contribution": "토의 주도",
            "learned_new": "증발 현상",
            "remaining_questions": "없음",
        })

        # Teacher fetches activity summary
        summary = self.inquiry_service.get_activity_summary("t1", act_id)
        self.assertEqual(summary["activity"]["id"], act_id)
        self.assertEqual(summary["stats"]["group_count"], 2)
        self.assertEqual(summary["stats"]["exit_tickets_count"], 1)

        # Teacher note is present in g1 summary
        g1_summary = next(g for g in summary["groups"] if g["id"] == g1_id)
        self.assertEqual(g1_summary["teacher_note"], "1모둠은 s1과 s2의 역할 분담이 매우 원활함")

        # Teacher can view s1's exit ticket in summary
        ticket = summary["exit_tickets"][0]
        self.assertEqual(ticket["student_name"], "학생1")
        self.assertEqual(ticket["my_contribution"], "토의 주도")

    # 11. Group Reassignment Preserves Notes & Snapshots History
    def test_11_group_reassignment_preserves_notes_and_snapshots_history(self):
        act = self.inquiry_service.create_activity("t1", {
            "class_id": "c1", "title": "보존 검증 활동", "learning_goal": "목표",
        })
        act_id = act["id"]
        # Initial sequential assign: 2 groups (s1 in g1)
        groups = self.inquiry_service.auto_assign_groups("t1", act_id, group_size=3, method="sequential")
        g1_id = groups[0]["id"]
        self.inquiry_service.set_activity_status("t1", act_id, "in_progress")

        # Students add notes and reflection to g1
        self.inquiry_service.add_idea_card("s1", act_id, g1_id, {"text": "기존 소중한 아이디어", "category": "생각"})
        self.inquiry_service.sync_shared_notes("s1", act_id, g1_id, {
            "conclusion": "기존 도출된 중요 결론",
        })
        self.inquiry_service.update_group_reflection("s1", act_id, g1_id, {
            "collaboration_praise": "초기 협력 칭찬",
            "evidence_used": "초기 실험 근거",
        })

        # Reassign groups with sequential order
        new_groups = self.inquiry_service.auto_assign_groups("t1", act_id, group_size=2, method="sequential")
        # Group 1 should still exist and retain its notes and reflection!
        g1_after = next(g for g in new_groups if g["id"] == g1_id)
        self.assertEqual(g1_after["notes_summary"]["cards_count"], 1)
        self.assertIn("기존 도출된", g1_after["notes_summary"]["conclusion_preview"])
        self.assertTrue(g1_after["reflection_completed"])
        self.assertEqual(g1_after["reflection"]["collaboration_praise"], "초기 협력 칭찬")

        # Verify history snapshot was written to inquiry_group_history
        with self.inquiry_service.connection() as db:
            history = db.execute("SELECT * FROM inquiry_group_history WHERE activity_id=?", (act_id,)).fetchall()
            self.assertGreaterEqual(len(history), 1)
            snapshot = json.loads(history[0]["data_json"])
            self.assertEqual(snapshot["action"], "auto_assign")
            self.assertIn("groups", snapshot)

    # 12. Association & Permission Enforcement
    def test_12_association_and_permission_enforcement(self):
        act1 = self.inquiry_service.create_activity("t1", {"class_id": "c1", "title": "활동 1", "learning_goal": "목표"})
        act2 = self.inquiry_service.create_activity("t1", {"class_id": "c1", "title": "활동 2", "learning_goal": "목표"})
        g1 = self.inquiry_service.auto_assign_groups("t1", act1["id"], group_size=3, method="sequential")[0]
        g2 = self.inquiry_service.auto_assign_groups("t1", act2["id"], group_size=3, method="sequential")[0]

        # Mismatched group_id and activity_id must return 404
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.get_group_workspace("t1", act1["id"], g2["id"])
        self.assertEqual(ctx.exception.status, 404)

        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.sync_shared_notes("t1", act1["id"], g2["id"], {"conclusion": "잘못된 저장"})
        self.assertEqual(ctx.exception.status, 404)

        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.add_idea_card("t1", act1["id"], g2["id"], {"text": "오류 카드"})
        self.assertEqual(ctx.exception.status, 404)

        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.update_group_reflection("t1", act1["id"], g2["id"], {"collaboration_praise": "칭찬"})
        self.assertEqual(ctx.exception.status, 404)

        # Non-owner teacher t2 cannot modify reflection or cards in act1 (403)
        self.inquiry_service.set_activity_status("t1", act1["id"], "in_progress")
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.update_group_reflection("t2", act1["id"], g1["id"], {"collaboration_praise": "타 교사"})
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.add_idea_card("t2", act1["id"], g1["id"], {"text": "타 교사 카드"})
        self.assertEqual(ctx.exception.status, 403)

    # 13. Summary Includes Full Reflection Fields
    def test_13_summary_includes_full_reflection_fields(self):
        act = self.inquiry_service.create_activity("t1", {"class_id": "c1", "title": "성찰 상세 활동", "learning_goal": "목표"})
        groups = self.inquiry_service.auto_assign_groups("t1", act["id"], group_size=3, method="sequential")
        g_id = groups[0]["id"]
        self.inquiry_service.set_activity_status("t1", act["id"], "in_progress")

        self.inquiry_service.update_group_reflection("s1", act["id"], g_id, {
            "collaboration_praise": "친구들과 의견을 잘 경청했습니다.",
            "evidence_used": "온도계 눈금 관찰 자료",
            "next_improvements": "시간을 더 아껴 쓰겠습니다.",
        })

        summary = self.inquiry_service.get_activity_summary("t1", act["id"])
        g_summary = next(g for g in summary["groups"] if g["id"] == g_id)
        self.assertTrue(g_summary["reflection_completed"])
        self.assertIn("reflection", g_summary)
        self.assertEqual(g_summary["reflection"]["collaboration_praise"], "친구들과 의견을 잘 경청했습니다.")
        self.assertEqual(g_summary["reflection"]["evidence_used"], "온도계 눈금 관찰 자료")
        self.assertEqual(g_summary["reflection"]["next_improvements"], "시간을 더 아껴 쓰겠습니다.")

    # 14. Student Home: only activity-assigned students see minimal cards
    def test_14_student_assigned_activity_listing_and_authorization(self):
        def create(title, status=None):
            act = self.inquiry_service.create_activity("t1", {
                "class_id": "c1", "title": title, "learning_goal": "목표",
            })
            if status:
                self.inquiry_service.set_activity_status("t1", act["id"], status)
            return act

        def assign(act_id, student_ids):
            return self.inquiry_service.manual_assign_groups(
                "t1",
                act_id,
                [{"name": "1모둠", "members": [{"student_id": s} for s in student_ids]}],
            )[0]["id"]

        main = create("진행 중 탐구", "in_progress")
        assign(main["id"], ["s1", "s2"])
        other = create("다른 학생 탐구", "in_progress")
        assign(other["id"], ["s3", "s4"])
        paused = create("일시 정지 탐구", "paused")
        assign(paused["id"], ["s1"])
        finished = create("끝난 탐구", "finished")
        assign(finished["id"], ["s1"])
        inactive_group_act = create("비활성 모둠 탐구", "in_progress")
        inactive_group = assign(inactive_group_act["id"], ["s1"])
        with self.inquiry_service.connection() as db:
            db.execute("UPDATE inquiry_groups SET status='inactive' WHERE id=?", (inactive_group,))
        deleted = create("삭제된 탐구", "in_progress")
        assign(deleted["id"], ["s1"])
        self.inquiry_service.delete_activity("t1", deleted["id"])
        create("모둠 미배정 탐구", "in_progress")

        # Inactive membership and inactive account are excluded.
        inactive_membership_act = create("비활성 멤버십 탐구", "in_progress")
        assign(inactive_membership_act["id"], ["s5"])
        with self.inquiry_service.connection() as db:
            db.execute("UPDATE class_members SET status='inactive' WHERE class_id='c1' AND student_id='s5'")
        inactive_user_act = create("비활성 계정 탐구", "in_progress")
        assign(inactive_user_act["id"], ["s6"])
        with self.inquiry_service.connection() as db:
            db.execute("UPDATE users SET status='inactive' WHERE id='s6'")

        cards = self.inquiry_service.list_student_activities("s1")
        self.assertEqual(
            [card["title"] for card in cards],
            ["진행 중 탐구", "일시 정지 탐구", "끝난 탐구"],
        )
        self.assertEqual([card["status"] for card in cards], ["in_progress", "paused", "finished"])
        self.assertEqual(len({card["id"] for card in cards}), 3)
        for card in cards:
            self.assertEqual(set(card.keys()), {"id", "class_id", "title", "status"})
            self.assertEqual(card["class_id"], "c1")
            self.assertNotIn("entry_code", card)
            self.assertNotIn("learning_goal", card)
            self.assertNotIn("groups", card)

        # The card state is activity state, never per-student completion.
        self.assertNotIn("finished", [card["status"] for card in self.inquiry_service.list_student_activities("s2")])
        self.assertEqual([card["id"] for card in self.inquiry_service.list_student_activities("s2")], [main["id"]])
        self.assertEqual([card["id"] for card in self.inquiry_service.list_student_activities("s3")], [other["id"]])
        self.assertEqual(self.inquiry_service.list_student_activities("s5"), [])

        # Teacher role, unknown session, and inactive account are rejected.
        for actor in ("t1", "t2", "missing_user"):
            with self.assertRaises(InquiryError) as ctx:
                self.inquiry_service.list_student_activities(actor)
            self.assertIn(ctx.exception.status, (401, 403))
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.list_student_activities("s6")
        self.assertEqual(ctx.exception.status, 401)

        # Inactive class hides all assigned cards.
        with self.inquiry_service.connection() as db:
            db.execute("UPDATE classes SET status='inactive' WHERE id='c1'")
        self.assertEqual(self.inquiry_service.list_student_activities("s1"), [])


class MockHandler:
    def __init__(self, path, method="GET", cookie=None, body=None, content_type=None):
        self.path = path
        self.command = method
        self.headers = {}
        if cookie:
            self.headers["Cookie"] = cookie
        if content_type:
            self.headers["Content-Type"] = content_type
        raw_body = json.dumps(body).encode() if isinstance(body, dict) else (body or b"")
        self.headers["Content-Length"] = str(len(raw_body))
        self.rfile = io.BytesIO(raw_body)
        self.wfile = io.BytesIO()
        self.status = 200
        self.response_headers = {}
        self.response_payload = None

    def same_origin(self):
        return True

    def send_response(self, status):
        self.status = status

    def send_header(self, name, value):
        self.response_headers[name] = value

    def end_headers(self):
        pass

    def json_response(self, status, payload):
        self.status = status
        self.response_payload = payload
        self.wfile.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))


class TestInquiryApiDispatcher(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_api.sqlite3")

        self.essay_service = EssayService(self.db_path)
        self.inquiry_service = InquiryService(self.db_path)

        from 서버 import essay_api, inquiry_api
        essay_api._store = self.essay_service
        inquiry_api._inquiry_store = self.inquiry_service

        # Register teacher & get session
        self.teacher_info = self.essay_service.register_teacher({
            "login": "teach1", "name": "이선생", "password": "securepassword123!"
        })
        self.t_token, self.t_user = self.essay_service.login({"login": "teach1", "password": "securepassword123!"})

        # Create class
        self.class_obj = self.essay_service.new_class(self.t_user["id"], {"name": "4학년 2반", "grade": "4", "section": "2"})

        # Add students
        self.s1 = self.essay_service.student(self.t_user["id"], {"class_id": self.class_obj["id"], "name": "한학생", "number": "1"})
        self.s2 = self.essay_service.student(self.t_user["id"], {"class_id": self.class_obj["id"], "name": "두학생", "number": "2"})

        # Login student s1 via direct session token creation in essay_sessions
        self.s1_token = "student-token-s1-secret"
        with self.inquiry_service.connection() as db:
            import hashlib, time
            db.execute("INSERT INTO essay_sessions (token_hash, user_id, expires) VALUES (?, ?, ?)",
                       (hashlib.sha256(self.s1_token.encode()).hexdigest(), self.s1["id"], time.time() + 3600))

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_api_full_flow(self):
        from 서버 import inquiry_api

        # 1. Teacher creates activity via API
        h_create = MockHandler(
            path="/api/inquiry/activity-create",
            method="POST",
            cookie=f"essay_session={self.t_token}",
            body={
                "class_id": self.class_obj["id"],
                "title": "공기 무게 탐구",
                "learning_goal": "공기에도 무게가 있음을 실험으로 확인한다.",
                "guide": "모둠별로 토의하세요.",
                "stages": ["1. 예상", "2. 실험", "3. 결론"],
            }
        )
        handled = inquiry_api.dispatch(h_create)
        self.assertTrue(handled)
        self.assertEqual(h_create.status, 201)
        act_id = h_create.response_payload["id"]
        entry_code = h_create.response_payload["entry_code"]

        # 2. Public checks code-info via GET
        h_code = MockHandler(path=f"/api/inquiry/code-info?code={entry_code}", method="GET")
        self.assertTrue(inquiry_api.dispatch(h_code))
        self.assertEqual(h_code.status, 200)
        self.assertEqual(h_code.response_payload["title"], "공기 무게 탐구")

        # 3. Teacher auto-assigns groups
        h_groups = MockHandler(
            path="/api/inquiry/groups-auto",
            method="POST",
            cookie=f"essay_session={self.t_token}",
            body={"activity_id": act_id, "group_size": 2}
        )
        self.assertTrue(inquiry_api.dispatch(h_groups))
        self.assertEqual(h_groups.status, 200)
        group_id = h_groups.response_payload[0]["id"]

        # 4. Teacher starts activity
        h_start = MockHandler(
            path="/api/inquiry/activity-status",
            method="POST",
            cookie=f"essay_session={self.t_token}",
            body={"activity_id": act_id, "status": "in_progress"}
        )
        self.assertTrue(inquiry_api.dispatch(h_start))
        self.assertEqual(h_start.status, 200)

        # 5. Student s1 joins & accesses workspace
        h_join = MockHandler(
            path="/api/inquiry/join",
            method="POST",
            cookie=f"essay_session={self.s1_token}",
            body={"code": entry_code}
        )
        self.assertTrue(inquiry_api.dispatch(h_join))
        self.assertEqual(h_join.status, 200)

        h_ws = MockHandler(
            path=f"/api/inquiry/workspace?activity_id={act_id}",
            method="GET",
            cookie=f"essay_session={self.s1_token}"
        )
        self.assertTrue(inquiry_api.dispatch(h_ws))
        self.assertEqual(h_ws.status, 200)
        self.assertEqual(h_ws.response_payload["group"]["id"], group_id)

        # 6. Student s1 adds idea card
        h_card = MockHandler(
            path="/api/inquiry/card-add",
            method="POST",
            cookie=f"essay_session={self.s1_token}",
            body={"activity_id": act_id, "group_id": group_id, "text": "풍선에 바람을 넣으면 더 무겁다", "category": "발견"}
        )
        self.assertTrue(inquiry_api.dispatch(h_card))
        self.assertEqual(h_card.status, 201)

        # 7. Student s1 syncs conclusion
        h_sync = MockHandler(
            path="/api/inquiry/notes-sync",
            method="POST",
            cookie=f"essay_session={self.s1_token}",
            body={"activity_id": act_id, "group_id": group_id, "expected_version": 2, "conclusion": "공기는 무게가 있다."}
        )
        self.assertTrue(inquiry_api.dispatch(h_sync))
        self.assertEqual(h_sync.status, 200)

        # 8. Student s1 submits exit ticket
        h_ticket = MockHandler(
            path="/api/inquiry/exit-ticket-submit",
            method="POST",
            cookie=f"essay_session={self.s1_token}",
            body={"activity_id": act_id, "my_contribution": "실험 기구 조작", "learned_new": "공기의 무게", "remaining_questions": "공기 밀도"}
        )
        self.assertTrue(inquiry_api.dispatch(h_ticket))
        self.assertEqual(h_ticket.status, 200)

        # 9. Teacher fetches summary
        h_summary = MockHandler(
            path=f"/api/inquiry/summary?activity_id={act_id}",
            method="GET",
            cookie=f"essay_session={self.t_token}"
        )
        self.assertTrue(inquiry_api.dispatch(h_summary))
        self.assertEqual(h_summary.status, 200)
        self.assertEqual(h_summary.response_payload["stats"]["exit_tickets_count"], 1)

        # 10. Teacher fetches group history
        h_hist = MockHandler(
            path=f"/api/inquiry/groups-history?activity_id={act_id}",
            method="GET",
            cookie=f"essay_session={self.t_token}"
        )
        self.assertTrue(inquiry_api.dispatch(h_hist))
        self.assertEqual(h_hist.status, 200)
        self.assertIsInstance(h_hist.response_payload, list)

        # 11. Teacher restores snapshot
        if h_hist.response_payload:
            hist_id = h_hist.response_payload[0]["id"]
            h_restore = MockHandler(
                path="/api/inquiry/groups-restore",
                method="POST",
                cookie=f"essay_session={self.t_token}",
                body={"activity_id": act_id, "history_id": hist_id}
            )
            self.assertTrue(inquiry_api.dispatch(h_restore))
            self.assertEqual(h_restore.status, 200)
            self.assertIsInstance(h_restore.response_payload, list)

    def test_api_join_identity_verification_and_no_bypass(self):
        from 서버 import inquiry_api

        # Create activity and assign groups
        act = self.inquiry_service.create_activity(self.t_user["id"], {
            "class_id": self.class_obj["id"],
            "title": "보안 테스트 활동",
            "learning_goal": "목표",
        })
        self.inquiry_service.auto_assign_groups(self.t_user["id"], act["id"], group_size=2, method="sequential")
        code = act["entry_code"]

        # Attack scenario: Unauthenticated attacker provides target student_id in POST payload
        h_attack = MockHandler(
            path="/api/inquiry/join",
            method="POST",
            cookie=None,  # No session cookie!
            body={"code": code, "student_id": self.s1["id"]}
        )
        self.assertTrue(inquiry_api.dispatch(h_attack))
        self.assertEqual(h_attack.status, 200)
        # MUST require login and MUST NOT return student group info!
        self.assertTrue(h_attack.response_payload.get("requires_login"))
        self.assertIsNone(h_attack.response_payload.get("my_group"))

        # Valid authenticated student via session cookie
        h_valid = MockHandler(
            path="/api/inquiry/join",
            method="POST",
            cookie=f"essay_session={self.s1_token}",
            body={"code": code}
        )
        self.assertTrue(inquiry_api.dispatch(h_valid))
        self.assertEqual(h_valid.status, 200)
        self.assertFalse(h_valid.response_payload.get("requires_login"))
        self.assertIsNotNone(h_valid.response_payload.get("my_group"))

    def test_mission_submission_and_teacher_evaluation_workflow(self):
        from 서버 import inquiry_api

        # 1. Teacher creates activity
        act = self.inquiry_service.create_activity(self.t_user["id"], {
            "class_id": self.class_obj["id"],
            "title": "로컬 미션 검증 활동",
            "learning_goal": "미션 답안 제출과 교사 채점 흐름 검증",
            "mission_config": {"type": "quiz", "title": "탐구 퀴즈 미션"},
        })
        act_id = act["id"]
        groups = self.inquiry_service.auto_assign_groups(self.t_user["id"], act_id, group_size=2, method="sequential")
        grp_id = groups[0]["id"]

        # 2. Student s1 submits consensus answer and tries to forge score=100
        h_student = MockHandler(
            path="/api/inquiry/notes-sync",
            method="POST",
            cookie=f"essay_session={self.s1_token}",
            body={
                "activity_id": act_id,
                "group_id": grp_id,
                "mission_progress": {
                    "status": "submitted",
                    "submission_type": "quiz",
                    "consensus_answer": "공기는 부피와 무게를 모두 갖는다.",
                    "strategy_note": "모둠 합의 답안: 공기는 부피와 무게를 모두 갖는다.",
                    "self_reported_score": 85,
                    "score": 100,  # Forgery attempt: should be blocked
                },
            }
        )
        self.assertTrue(inquiry_api.dispatch(h_student))
        self.assertEqual(h_student.status, 200)
        mp = h_student.response_payload["shared_notes"]["mission_progress"]
        self.assertEqual(mp["status"], "submitted")
        self.assertEqual(mp["consensus_answer"], "공기는 부피와 무게를 모두 갖는다.")
        self.assertEqual(mp["self_reported_score"], 85)
        self.assertIsNone(mp.get("score"), "Student must not be allowed to forge official score")

        # 3. Teacher summary inspection
        h_sum1 = MockHandler(
            path=f"/api/inquiry/summary?activity_id={act_id}",
            method="GET",
            cookie=f"essay_session={self.t_token}"
        )
        self.assertTrue(inquiry_api.dispatch(h_sum1))
        self.assertEqual(h_sum1.status, 200)
        ns1 = h_sum1.response_payload["groups"][0]["notes_summary"]
        self.assertEqual(ns1["mission_status"], "submitted")
        self.assertEqual(ns1["consensus_answer"], "공기는 부피와 무게를 모두 갖는다.")
        self.assertEqual(ns1["self_reported_score"], 85)
        self.assertIsNone(ns1["mission_score"])

        # 4. Teacher grades and approves
        h_teacher = MockHandler(
            path="/api/inquiry/notes-sync",
            method="POST",
            cookie=f"essay_session={self.t_token}",
            body={
                "activity_id": act_id,
                "group_id": grp_id,
                "mission_progress": {
                    "score": 92,
                    "status": "done",
                    "teacher_feedback": "모둠 토의 근거가 잘 정리됨",
                },
            }
        )
        self.assertTrue(inquiry_api.dispatch(h_teacher))
        self.assertEqual(h_teacher.status, 200)
        t_mp = h_teacher.response_payload["shared_notes"]["mission_progress"]
        self.assertEqual(t_mp["score"], 92)
        self.assertEqual(t_mp["status"], "done")

        # 5. Verify teacher score is in summary
        h_sum2 = MockHandler(
            path=f"/api/inquiry/summary?activity_id={act_id}",
            method="GET",
            cookie=f"essay_session={self.t_token}"
        )
        self.assertTrue(inquiry_api.dispatch(h_sum2))
        self.assertEqual(h_sum2.status, 200)
        ns2 = h_sum2.response_payload["groups"][0]["notes_summary"]
        self.assertEqual(ns2["mission_status"], "done")
        self.assertEqual(ns2["mission_score"], 92)
        self.assertEqual(ns2["self_reported_score"], 85)

        # 6. Student makes another update - teacher official score remains intact
        h_student2 = MockHandler(
            path="/api/inquiry/notes-sync",
            method="POST",
            cookie=f"essay_session={self.s1_token}",
            body={
                "activity_id": act_id,
                "group_id": grp_id,
                "conclusion": "공기는 물질이다.",
                "mission_progress": {
                    "status": "submitted",
                    "consensus_answer": "공기의 질량 측정 완료",
                },
            }
        )
        self.assertTrue(inquiry_api.dispatch(h_student2))
        self.assertEqual(h_student2.status, 200)
        mp2 = h_student2.response_payload["shared_notes"]["mission_progress"]
        self.assertEqual(mp2["score"], 92, "Teacher official score must be preserved")

    def test_api_score_range_validation_rejection(self):
        from 서버 import inquiry_api
        act = self.inquiry_service.create_activity(self.t_user["id"], {
            "class_id": self.class_obj["id"],
            "title": "점수 검증 테스트",
            "learning_goal": "점수 범위 0~100 검증",
        })
        act_id = act["id"]
        groups = self.inquiry_service.auto_assign_groups(self.t_user["id"], act_id, group_size=2)
        grp_id = groups[0]["id"]
        self.inquiry_service.set_activity_status(self.t_user["id"], act_id, "in_progress")

        # 1. Teacher attempts score > 100 -> rejected with 400
        h_high = MockHandler(
            path="/api/inquiry/notes-sync",
            method="POST",
            cookie=f"essay_session={self.t_token}",
            body={
                "activity_id": act_id,
                "group_id": grp_id,
                "mission_progress": {"score": 150},
            }
        )
        self.assertTrue(inquiry_api.dispatch(h_high))
        self.assertEqual(h_high.status, 400)
        self.assertIn("0에서 100 사이", h_high.response_payload["error"])

        # 2. Teacher attempts negative score -> rejected with 400
        h_neg = MockHandler(
            path="/api/inquiry/notes-sync",
            method="POST",
            cookie=f"essay_session={self.t_token}",
            body={
                "activity_id": act_id,
                "group_id": grp_id,
                "mission_progress": {"score": -10},
            }
        )
        self.assertTrue(inquiry_api.dispatch(h_neg))
        self.assertEqual(h_neg.status, 400)

        # 3. Student attempts self_reported_score > 100 -> rejected with 400
        h_s_high = MockHandler(
            path="/api/inquiry/notes-sync",
            method="POST",
            cookie=f"essay_session={self.s1_token}",
            body={
                "activity_id": act_id,
                "group_id": grp_id,
                "mission_progress": {"self_reported_score": 105},
            }
        )
        self.assertTrue(inquiry_api.dispatch(h_s_high))
        self.assertEqual(h_s_high.status, 400)

    def test_api_cross_activity_and_foreign_group_tampering(self):
        from 서버 import inquiry_api
        # Create two activities
        act1 = self.inquiry_service.create_activity(self.t_user["id"], {
            "class_id": self.class_obj["id"],
            "title": "활동 1",
            "learning_goal": "목표 1",
        })
        act2 = self.inquiry_service.create_activity(self.t_user["id"], {
            "class_id": self.class_obj["id"],
            "title": "활동 2",
            "learning_goal": "목표 2",
        })
        grp1 = self.inquiry_service.auto_assign_groups(self.t_user["id"], act1["id"], group_size=2)[0]["id"]
        grp2 = self.inquiry_service.auto_assign_groups(self.t_user["id"], act2["id"], group_size=2)[0]["id"]
        self.inquiry_service.set_activity_status(self.t_user["id"], act1["id"], "in_progress")

        # Try to sync notes for act1 using grp2 (foreign group) -> 404 rejected
        h_cross = MockHandler(
            path="/api/inquiry/notes-sync",
            method="POST",
            cookie=f"essay_session={self.t_token}",
            body={
                "activity_id": act1["id"],
                "group_id": grp2,
                "conclusion": "조작 시도",
            }
        )
        self.assertTrue(inquiry_api.dispatch(h_cross))
        self.assertEqual(h_cross.status, 404)

        # Manual assign with a foreign student from another class -> 403 rejected
        with self.inquiry_service.connection() as db:
            db.execute("INSERT INTO users (id, role, display_name, status, created_at) VALUES ('foreign_s', 'student', '외부학생', 'active', '2026-10-18T00:00:00Z')")
        h_foreign_student = MockHandler(
            path="/api/inquiry/groups-manual",
            method="POST",
            cookie=f"essay_session={self.t_token}",
            body={
                "activity_id": act1["id"],
                "groups": [
                    {"name": "1조", "members": [{"student_id": "foreign_s", "role": "진행자"}]}
                ]
            }
        )
        self.assertTrue(inquiry_api.dispatch(h_foreign_student))
        self.assertEqual(h_foreign_student.status, 403)

    def test_api_student_activities_listing_and_tampered_entry(self):
        from 서버 import inquiry_api

        act_main = self.inquiry_service.create_activity(self.t_user["id"], {
            "class_id": self.class_obj["id"], "title": "내 탐구", "learning_goal": "목표",
        })
        self.inquiry_service.set_activity_status(self.t_user["id"], act_main["id"], "in_progress")
        main_groups = self.inquiry_service.auto_assign_groups(self.t_user["id"], act_main["id"], group_size=2)
        own_group = next(
            g["id"] for g in main_groups
            if any(m["student_id"] == self.s1["id"] for m in g["members"])
        )

        act_other = self.inquiry_service.create_activity(self.t_user["id"], {
            "class_id": self.class_obj["id"], "title": "다른 학생 탐구", "learning_goal": "목표",
        })
        other_group = self.inquiry_service.manual_assign_groups(
            self.t_user["id"], act_other["id"],
            [{"name": "2모둠", "members": [{"student_id": self.s2["id"]}]}],
        )[0]["id"]

        h_list = MockHandler(
            path="/api/inquiry/student-activities",
            method="GET",
            cookie=f"essay_session={self.s1_token}",
        )
        self.assertTrue(inquiry_api.dispatch(h_list))
        self.assertEqual(h_list.status, 200)
        self.assertEqual([a["id"] for a in h_list.response_payload["activities"]], [act_main["id"]])
        card = h_list.response_payload["activities"][0]
        self.assertEqual(set(card.keys()), {"id", "class_id", "title", "status"})
        self.assertNotIn("entry_code", card)

        h_teacher = MockHandler(
            path="/api/inquiry/student-activities",
            method="GET",
            cookie=f"essay_session={self.t_token}",
        )
        self.assertTrue(inquiry_api.dispatch(h_teacher))
        self.assertEqual(h_teacher.status, 403)

        h_anon = MockHandler(path="/api/inquiry/student-activities", method="GET")
        self.assertTrue(inquiry_api.dispatch(h_anon))
        self.assertEqual(h_anon.status, 401)

        # A tampered activity_id cannot reach another student's workspace.
        h_tamper = MockHandler(
            path=f"/api/inquiry/workspace?activity_id={act_other['id']}",
            method="GET",
            cookie=f"essay_session={self.s1_token}",
        )
        self.assertTrue(inquiry_api.dispatch(h_tamper))
        self.assertEqual(h_tamper.status, 403)

        # Nor can a foreign group_id on an assigned activity.
        h_group = MockHandler(
            path=f"/api/inquiry/workspace?activity_id={act_main['id']}&group_id={other_group}",
            method="GET",
            cookie=f"essay_session={self.s1_token}",
        )
        self.assertTrue(inquiry_api.dispatch(h_group))
        self.assertEqual(h_group.status, 403)

        h_own = MockHandler(
            path=f"/api/inquiry/workspace?activity_id={act_main['id']}&group_id={own_group}",
            method="GET",
            cookie=f"essay_session={self.s1_token}",
        )
        self.assertTrue(inquiry_api.dispatch(h_own))
        self.assertEqual(h_own.status, 200)

    def test_api_game_launch_verification_and_fallback(self):
        from 서버 import inquiry_api
        act = self.inquiry_service.create_activity(self.t_user["id"], {
            "class_id": self.class_obj["id"],
            "title": "분수 레이스 게임 탐구",
            "learning_goal": "분수 연산 협력 학습",
            "mission_config": {"type": "game", "game_id": "fraction_blitz", "title": "분수 스피드"},
        })
        act_id = act["id"]
        self.inquiry_service.auto_assign_groups(self.t_user["id"], act_id, group_size=2)
        self.inquiry_service.set_activity_status(self.t_user["id"], act_id, "in_progress")

        # 1. Enrolled student calls game-launch -> verified: True, room_mode: shared_class
        h_launch = MockHandler(
            path=f"/api/inquiry/game-launch?activity_id={act_id}&game_id=fraction_blitz",
            method="GET",
            cookie=f"essay_session={self.s1_token}"
        )
        self.assertTrue(inquiry_api.dispatch(h_launch))
        self.assertEqual(h_launch.status, 200)
        self.assertTrue(h_launch.response_payload["verified"])
        self.assertEqual(h_launch.response_payload["room_mode"], "shared_class")
        self.assertEqual(h_launch.response_payload["game_id"], "fraction_blitz")
        self.assertIsNotNone(h_launch.response_payload["group_name"])

        # 2. Student tampers with mismatched game_id -> rejected with 400
        h_tamper = MockHandler(
            path=f"/api/inquiry/game-launch?activity_id={act_id}&game_id=donut",
            method="GET",
            cookie=f"essay_session={self.s1_token}"
        )
        self.assertTrue(inquiry_api.dispatch(h_tamper))
        self.assertEqual(h_tamper.status, 400)
        self.assertIn("일치하지 않습니다", h_tamper.response_payload["error"])

        # 3. Non-assigned student calls game-launch -> rejected with 403
        with self.inquiry_service.connection() as db:
            import hashlib, time
            db.execute("INSERT INTO users (id, role, display_name, status, created_at) VALUES ('s_outsider', 'student', '외부학생2', 'active', '2026-10-18T00:00:00Z')")
            db.execute("INSERT INTO essay_sessions (token_hash, user_id, expires) VALUES (?, 's_outsider', ?)",
                       (hashlib.sha256(b"s-outsider-tok").hexdigest(), time.time() + 3600))
        h_outsider = MockHandler(
            path=f"/api/inquiry/game-launch?activity_id={act_id}&game_id=fraction_blitz",
            method="GET",
            cookie="essay_session=s-outsider-tok"
        )
        self.assertTrue(inquiry_api.dispatch(h_outsider))
        self.assertEqual(h_outsider.status, 403)

    def test_local_file_submission_quota_security_and_presentation(self):
        import base64
        from 서버 import inquiry_api
        try:
            from test_firebase_inquiry import make_test_pdf, make_test_pptx
        except ImportError:
            from tests.test_firebase_inquiry import make_test_pdf, make_test_pptx

        # 1. Create activity & auto assign groups
        h_create = MockHandler(
            path="/api/inquiry/activity-create",
            method="POST",
            cookie=f"essay_session={self.t_token}",
            body={
                "class_id": self.class_obj["id"],
                "title": "로컬 발표 및 자료 제출",
                "learning_goal": "로컬 SQLite 환경에서 PDF/PPTX 제출 및 열람 검증",
            }
        )
        self.assertTrue(inquiry_api.dispatch(h_create))
        self.assertEqual(h_create.status, 201)
        act_id = h_create.response_payload["id"]

        h_groups = MockHandler(
            path="/api/inquiry/groups-auto",
            method="POST",
            cookie=f"essay_session={self.t_token}",
            body={"activity_id": act_id, "group_size": 2}
        )
        self.assertTrue(inquiry_api.dispatch(h_groups))
        self.assertEqual(h_groups.status, 200)
        grp_id = h_groups.response_payload[0]["id"]

        pdf_bytes = make_test_pdf("로컬 SQLite 테스트 PDF")
        pptx_bytes = make_test_pptx(title="로컬 발표 슬라이드", paragraphs=["포인트 A", "포인트 B"], notes="로컬 발표 노트")

        # 2. Reject legacy .ppt
        h_ppt = MockHandler(
            path="/api/inquiry/file-upload",
            method="POST",
            cookie=f"essay_session={self.s1_token}",
            content_type="application/json",
            body={
                "activity_id": act_id,
                "group_id": grp_id,
                "filename": "old_slides.ppt",
                "file_base64": base64.b64encode(b"old ppt format").decode("ascii"),
            }
        )
        self.assertTrue(inquiry_api.dispatch(h_ppt))
        self.assertEqual(h_ppt.status, 400)
        self.assertIn("다른 이름으로 저장", h_ppt.response_payload.get("error", ""))

        # 3. Raw binary upload for PDF
        h_upload_pdf = MockHandler(
            path=f"/api/inquiry/file-upload?activity_id={act_id}&group_id={grp_id}&filename=report.pdf",
            method="POST",
            cookie=f"essay_session={self.s1_token}",
            content_type="application/pdf",
            body=pdf_bytes
        )
        self.assertTrue(inquiry_api.dispatch(h_upload_pdf))
        self.assertEqual(h_upload_pdf.status, 201)
        pdf_id = h_upload_pdf.response_payload["file"]["id"]
        self.assertEqual(h_upload_pdf.response_payload["file"]["file_name"], "report.pdf")

        # 4. JSON base64 upload for PPTX
        h_upload_pptx = MockHandler(
            path="/api/inquiry/file-upload",
            method="POST",
            cookie=f"essay_session={self.s1_token}",
            content_type="application/json",
            body={
                "activity_id": act_id,
                "group_id": grp_id,
                "file_name": "slides.pptx",
                "base64": base64.b64encode(pptx_bytes).decode("ascii"),
            }
        )
        self.assertTrue(inquiry_api.dispatch(h_upload_pptx))
        self.assertEqual(h_upload_pptx.status, 201)
        pptx_id = h_upload_pptx.response_payload["file"]["id"]

        # 5. List files
        h_list = MockHandler(
            path=f"/api/inquiry/files?activity_id={act_id}",
            method="GET",
            cookie=f"essay_session={self.s1_token}"
        )
        self.assertTrue(inquiry_api.dispatch(h_list))
        self.assertEqual(h_list.status, 200)
        files = h_list.response_payload.get("files", [])
        self.assertEqual(len(files), 2)

        # 6. Slide extraction
        h_slides = MockHandler(
            path=f"/api/inquiry/file-slides?file_id={pptx_id}",
            method="GET",
            cookie=f"essay_session={self.s1_token}"
        )
        self.assertTrue(inquiry_api.dispatch(h_slides))
        self.assertEqual(h_slides.status, 200)
        self.assertEqual(h_slides.response_payload["total_slides"], 1)
        self.assertEqual(h_slides.response_payload["slides"][0]["title"], "로컬 발표 슬라이드")
        self.assertEqual(h_slides.response_payload["slides"][0]["notes"], "로컬 발표 노트")

        # 7. File download with CSP sandbox
        h_dl = MockHandler(
            path=f"/api/inquiry/file-download?file_id={pdf_id}",
            method="GET",
            cookie=f"essay_session={self.s1_token}"
        )
        self.assertTrue(inquiry_api.dispatch(h_dl))
        self.assertEqual(h_dl.status, 200)
        self.assertEqual(h_dl.response_headers.get("Content-Type"), "application/pdf")
        self.assertIn("default-src 'none'", h_dl.response_headers.get("Content-Security-Policy", ""))
        self.assertIn("report.pdf", h_dl.response_headers.get("Content-Disposition", ""))

        # 8. File deletion
        h_del = MockHandler(
            path="/api/inquiry/file-delete",
            method="POST",
            cookie=f"essay_session={self.s1_token}",
            content_type="application/json",
            body={"file_id": pdf_id}
        )
        self.assertTrue(inquiry_api.dispatch(h_del))
        self.assertEqual(h_del.status, 200)
        self.assertTrue(h_del.response_payload.get("deleted"))

        # 9. List after delete -> 1 file remaining
        h_list2 = MockHandler(
            path=f"/api/inquiry/files?activity_id={act_id}",
            method="GET",
            cookie=f"essay_session={self.s1_token}"
        )
        self.assertTrue(inquiry_api.dispatch(h_list2))
        self.assertEqual(len(h_list2.response_payload.get("files", [])), 1)


if __name__ == "__main__":
    unittest.main()



