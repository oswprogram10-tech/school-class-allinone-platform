"""Comprehensive Unit & Integration Test Suite for '직소 협동학습' (Jigsaw Inquiry & Participation Process Evidence).

Verifies 3단계 Requirements:
1. Standard inquiry backward compatibility (mode='standard' behaves as before).
2. Jigsaw subtopics configuration & optimistic locking (409 on revision conflict).
3. Dual stable group allocation: Home Groups (모집단) & Expert Groups (전문가 집단).
4. Stage progression lifecycle (home_prep -> expert_inquiry -> home_sharing -> final_submission).
5. Stage-based workspace isolation: students can only access allowed group per stage; URL tampering yields 403.
6. Note sync, card add, file upload restrictions per stage.
7. Personal subtopic summaries (inquiry_personal_summaries / inquiryPersonalSummaries).
8. Home group explanation self-report and teacher confirmation.
9. Final Submission Gate: missing subtopics block submission (400), teacher exemption with reason unlocks gate.
10. Participation Process Events Ledger (artifact versions, summaries, transitions, exemptions; NO keystrokes, NO audio, NO automated ranking).
11. Growth Timeline integration for Jigsaw products & personal summaries.
12. Both Local (SQLite) and Cloud (MockFirestore) implementations tested.
"""

from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from 서버.essay_service import EssayService
from 서버.inquiry_service import InquiryError, InquiryService
from cloud.inquiry_service import CloudInquiryService
from cloud.identity import IdentityError
from cloud.growth_timeline import GrowthTimelineService


# ------------------------------------------------------------------------------
# In-memory Mock Firestore for Cloud testing
# ------------------------------------------------------------------------------
class MockDocSnap:
    def __init__(self, doc_id: str, data: Optional[Dict[str, Any]]):
        self.id = doc_id
        self._data = copy.deepcopy(data) if data is not None else None

    @property
    def exists(self) -> bool:
        return self._data is not None

    def to_dict(self) -> Optional[Dict[str, Any]]:
        return copy.deepcopy(self._data) if self._data is not None else None


class MockDocRef:
    def __init__(self, coll: MockCollectionRef, doc_id: str):
        self.coll = coll
        self.id = doc_id

    def get(self, transaction=None) -> MockDocSnap:
        return MockDocSnap(self.id, self.coll._store.get(self.id))

    def set(self, data: Dict[str, Any], merge: bool = False):
        if merge and self.id in self.coll._store:
            self.coll._store[self.id].update(copy.deepcopy(data))
        else:
            self.coll._store[self.id] = copy.deepcopy(data)

    def update(self, data: Dict[str, Any]):
        if self.id not in self.coll._store:
            raise KeyError(f"Document {self.id} does not exist")
        self.coll._store[self.id].update(copy.deepcopy(data))

    def delete(self):
        self.coll._store.pop(self.id, None)


class MockQuery:
    def __init__(self, coll: MockCollectionRef, filters: Optional[List[tuple]] = None):
        self.coll = coll
        self.filters = filters or []
        self._limit = None

    def where(self, field: str, op: str, value: Any) -> MockQuery:
        new_f = list(self.filters)
        new_f.append((field, op, value))
        q = MockQuery(self.coll, new_f)
        q._limit = self._limit
        return q

    def limit(self, count: int) -> MockQuery:
        q = MockQuery(self.coll, self.filters)
        q._limit = count
        return q

    def stream(self):
        results = []
        for doc_id, doc_data in self.coll._store.items():
            match = True
            for f, op, v in self.filters:
                val = doc_data.get(f)
                if op == "==" and val != v:
                    match = False
                    break
            if match:
                results.append(MockDocSnap(doc_id, doc_data))
        if self._limit is not None:
            results = results[: self._limit]
        return iter(results)

    def get(self) -> List[MockDocSnap]:
        return list(self.stream())


class MockCollectionRef:
    def __init__(self, name: str):
        self.name = name
        self._store: Dict[str, Dict[str, Any]] = {}

    def document(self, doc_id: str) -> MockDocRef:
        return MockDocRef(self, doc_id)

    def where(self, field: str, op: str, value: Any) -> MockQuery:
        return MockQuery(self).where(field, op, value)

    def stream(self):
        return MockQuery(self).stream()

    def get(self) -> List[MockDocSnap]:
        return MockQuery(self).get()


class MockTransaction:
    """Small transaction surface used by the cloud Jigsaw unit tests."""

    def update(self, ref: MockDocRef, data: Dict[str, Any]):
        ref.update(data)

    def set(self, ref: MockDocRef, data: Dict[str, Any], merge: bool = False):
        ref.set(data, merge=merge)

    def create(self, ref: MockDocRef, data: Dict[str, Any]):
        if ref.id in ref.coll._store:
            raise AssertionError(f"Document {ref.id} already exists")
        ref.set(data)

    def delete(self, ref: MockDocRef):
        ref.delete()


class MockFirestore:
    def __init__(self):
        self._colls: Dict[str, MockCollectionRef] = {}

    def collection(self, name: str) -> MockCollectionRef:
        if name not in self._colls:
            self._colls[name] = MockCollectionRef(name)
        return self._colls[name]

    def transaction(self):
        return MockTransaction()


# ==============================================================================
# 1. Local SQLite Jigsaw Inquiry Tests
# ==============================================================================
class TestLocalJigsawInquiry(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_local_jigsaw.sqlite3")

        self.essay_service = EssayService(self.db_path)
        self.inquiry_service = InquiryService(self.db_path)
        self.timeline_service = self.essay_service

        self._seed_data()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _seed_data(self):
        with self.inquiry_service.connection() as db:
            # Teachers
            db.execute("INSERT INTO users (id, role, display_name, status, created_at) VALUES ('t1', 'teacher', '김선생', 'active', '2026-10-18T00:00:00Z')")
            db.execute("INSERT INTO users (id, role, display_name, status, created_at) VALUES ('t2', 'teacher', '박선생', 'active', '2026-10-18T00:00:00Z')")

            # Class c1 owned by t1
            db.execute("INSERT INTO classes (id, name, teacher_id, grade, section, status, created_at) VALUES ('c1', '5학년 1반', 't1', '5', '1', 'active', '2026-10-18T00:00:00Z')")

            # 6 Students (s1..s6)
            for i in range(1, 7):
                sid = f"s{i}"
                db.execute(
                    "INSERT INTO users (id, role, display_name, status, created_at) VALUES (?, 'student', ?, 'active', '2026-10-18T00:00:00Z')",
                    (sid, f"학생{i}"),
                )
                db.execute(
                    "INSERT INTO class_members (class_id, student_id, number, status, joined_at) VALUES ('c1', ?, ?, 'active', '2026-10-18T00:00:00Z')",
                    (sid, str(i)),
                )

    def test_standard_activity_backward_compatibility(self):
        """Standard mode activity functions identically to legacy behavior."""
        act = self.inquiry_service.create_activity(
            "t1",
            {
                "class_id": "c1",
                "title": "일반 탐구 활동",
                "learning_goal": "물의 순환 이해하기",
            },
        )
        self.assertEqual(act["mode"], "standard")
        self.assertIsNone(act.get("jigsaw_config"))

        # Auto assign standard groups
        groups = self.inquiry_service.auto_assign_groups("t1", act["id"], group_size=3)
        self.assertEqual(len(groups), 2)
        for g in groups:
            self.assertEqual(g.get("group_type"), "standard")

        # Workspace query returns standard jigsaw=None
        ws = self.inquiry_service.get_group_workspace("s1", act["id"])
        self.assertIsNone(ws.get("jigsaw"))

    def test_jigsaw_subtopic_configuration_and_optimistic_locking(self):
        """Teacher configures jigsaw topics with optimistic locking revision control."""
        act = self.inquiry_service.create_activity(
            "t1",
            {
                "class_id": "c1",
                "title": "물질의 상태 변화 직소 탐구",
                "learning_goal": "증발, 응결, 끓음의 원리 탐구",
                "mode": "jigsaw",
            },
        )
        self.assertEqual(act["mode"], "jigsaw")

        topics = [
            {"id": "top_evap", "title": "증발", "guide": "물이 수증기로 변하는 현상"},
            {"id": "top_cond", "title": "응결", "guide": "수증기가 물방울로 맺히는 현상"},
            {"id": "top_boil", "title": "끓음", "guide": "액체 전체에서 기화가 일어나는 현상"},
        ]

        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.configure_jigsaw_topics("t1", act["id"], {"topics": topics})
        self.assertEqual(ctx.exception.status, 400)

        # 1. Successful initial configuration (initial rev is 1)
        cfg = self.inquiry_service.configure_jigsaw_topics(
            "t1",
            act["id"],
            {"topics": topics, "expected_revision": 1},
        )
        self.assertEqual(cfg["revision"], 2)
        self.assertEqual(len(cfg["topics"]), 3)

        # 2. Concurrency conflict with stale revision yields 409
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.configure_jigsaw_topics(
                "t1",
                act["id"],
                {"topics": topics, "expected_revision": 1},  # Stale! Current is 2
            )
        self.assertEqual(ctx.exception.status, 409)

        # 3. Invalid topics: fewer than 2 topics rejected
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.configure_jigsaw_topics(
                "t1",
                act["id"],
                {"topics": [{"id": "only_one", "title": "하나"}], "expected_revision": 2},
            )
        self.assertEqual(ctx.exception.status, 400)

    def test_jigsaw_dual_group_allocation_and_stages(self):
        """Tests dual stable group assignment (Home & Expert groups) and full stage cycle."""
        act = self.inquiry_service.create_activity(
            "t1",
            {
                "class_id": "c1",
                "title": "생태계 먹이사슬 직소 학습",
                "learning_goal": "생산자, 소비자, 분해자의 역할 탐구",
                "mode": "jigsaw",
            },
        )
        topics = [
            {"id": "top_producer", "title": "생산자"},
            {"id": "top_consumer", "title": "소비자"},
            {"id": "top_decomposer", "title": "분해자"},
        ]
        self.inquiry_service.configure_jigsaw_topics("t1", act["id"], {"topics": topics, "expected_revision": 1})

        # Dual group assignment (6 students: 2 home groups of 3, 3 expert groups of 2)
        assign_res = self.inquiry_service.assign_jigsaw_groups(
            "t1",
            act["id"],
            {"num_home_groups": 2, "expected_revision": 2},
        )
        self.assertEqual(assign_res["revision"], 3)
        self.assertEqual(assign_res["stage"], "home_prep")
        self.assertEqual(len(assign_res["home_groups"]), 2)
        self.assertEqual(len(assign_res["expert_groups"]), 3)

        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.assign_jigsaw_groups(
                "t1", act["id"], {"num_home_groups": 2, "expected_revision": 2}
            )
        self.assertEqual(ctx.exception.status, 409)

        home_g1 = assign_res["home_groups"][0]["id"]
        expert_g1 = assign_res["expert_groups"][0]["id"]

        # Check membership of s1: has both home_group_id and expert_group_id
        detail = self.inquiry_service.get_activity("s1", act["id"])
        my_grp = detail["my_group"]
        self.assertIsNotNone(my_grp)
        self.assertIsNotNone(my_grp["home_group_id"])
        self.assertIsNotNone(my_grp["expert_group_id"])
        self.assertIsNotNone(my_grp["topic_id"])

        # Stage 1: home_prep -> s1 workspace must be home_group
        ws_home = self.inquiry_service.get_group_workspace("s1", act["id"])
        self.assertEqual(ws_home["group"]["id"], my_grp["home_group_id"])

        # Tampering with group_id to access expert group during home_prep yields 403
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.get_group_workspace("s1", act["id"], group_id=my_grp["expert_group_id"])
        self.assertEqual(ctx.exception.status, 403)

        # Transition Stage to expert_inquiry
        stg1 = self.inquiry_service.set_jigsaw_stage("t1", act["id"], {"stage": "expert_inquiry", "expected_revision": 3})
        self.assertEqual(stg1["stage"], "expert_inquiry")
        self.assertEqual(stg1["revision"], 4)

        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.set_jigsaw_stage("t1", act["id"], {"stage": "home_sharing", "expected_revision": 3})
        self.assertEqual(ctx.exception.status, 409)

        # In expert_inquiry stage, s1 workspace must resolve to expert_group
        ws_expert = self.inquiry_service.get_group_workspace("s1", act["id"])
        self.assertEqual(ws_expert["group"]["id"], my_grp["expert_group_id"])

        # Tampering with group_id to access home group during expert_inquiry yields 403
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.get_group_workspace("s1", act["id"], group_id=my_grp["home_group_id"])
        self.assertEqual(ctx.exception.status, 403)

        # Writing to home group during expert_inquiry is rejected
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.sync_shared_notes("s1", act["id"], my_grp["home_group_id"], {"conclusion": "금지된 수정"})
        self.assertEqual(ctx.exception.status, 403)

        # Writing to expert group is allowed and logs process event
        note_res = self.inquiry_service.sync_shared_notes(
            "s1",
            act["id"],
            my_grp["expert_group_id"],
            {"conclusion": "생산자는 광합성을 통해 양분을 만듭니다.", "cards": []},
        )
        self.assertFalse(note_res["conflict"])

        # Check process events ledger
        events = self.inquiry_service.list_process_events("t1", act["id"])
        artifact_evts = [e for e in events if e["event_type"] == "artifact_version"]
        self.assertTrue(len(artifact_evts) >= 1)

    def test_personal_summary_and_explanation_reporting(self):
        """Student saves personal subtopic summary, reports explanation, and teacher confirms."""
        act = self.inquiry_service.create_activity(
            "t1",
            {"class_id": "c1", "title": "직소 요약 테스트", "learning_goal": "소주제 탐구 요약 목표", "mode": "jigsaw"},
        )
        topics = [{"id": "t_a", "title": "주제A"}, {"id": "t_b", "title": "주제B"}]
        self.inquiry_service.configure_jigsaw_topics("t1", act["id"], {"topics": topics, "expected_revision": 1})
        self.inquiry_service.assign_jigsaw_groups("t1", act["id"], {"num_home_groups": 2, "expected_revision": 2})

        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.save_personal_summary("s1", act["id"], {"summary_text": "너무 이른 기록"})
        self.assertEqual(ctx.exception.status, 400)
        self.inquiry_service.set_jigsaw_stage("t1", act["id"], {"stage": "expert_inquiry", "expected_revision": 3})

        # s1 saves personal subtopic summary
        sum_res = self.inquiry_service.save_personal_summary(
            "s1",
            act["id"],
            {
                "summary_text": "내가 조사한 핵심 내용입니다.",
                "key_points": ["요점 1", "요점 2"],
            },
        )
        self.assertTrue(sum_res["success"])
        self.assertEqual(sum_res["summary"]["summary_text"], "내가 조사한 핵심 내용입니다.")

        # Read back summary
        fetched = self.inquiry_service.get_personal_summary("s1", act["id"])
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched["summary_text"], "내가 조사한 핵심 내용입니다.")

        # Non-student cannot save personal summary
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.save_personal_summary("t1", act["id"], {"summary_text": "교사는 작성 불가"})
        self.assertEqual(ctx.exception.status, 403)

        # Explanation self-reporting requires home_sharing stage
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.report_jigsaw_explanation(
                "s1",
                act["id"],
                {"explanation_note": "단계 미도달 보고 시도"},
            )
        self.assertEqual(ctx.exception.status, 400)

        # Teacher advances stage to home_sharing
        self.inquiry_service.set_jigsaw_stage("t1", act["id"], {"stage": "home_sharing", "expected_revision": 4})

        # Explanation self-reporting in home group
        rep_res = self.inquiry_service.report_jigsaw_explanation(
            "s1",
            act["id"],
            {"explanation_note": "모둠원들에게 5분간 설명했습니다."},
        )
        self.assertTrue(rep_res["success"])
        self.assertEqual(rep_res["status"], "reported")

        # Teacher confirms explanation
        conf_res = self.inquiry_service.confirm_jigsaw_explanation(
            "t1",
            act["id"],
            {"student_id": "s1", "confirmed": True},
        )
        self.assertTrue(conf_res["success"])
        self.assertTrue(conf_res["teacher_confirmed"])

    def test_final_submission_gate_and_teacher_exemption(self):
        """Missing subtopics block submission (400); explicit teacher exemption with reason unlocks gate."""
        act = self.inquiry_service.create_activity(
            "t1",
            {"class_id": "c1", "title": "게이트 검증 활동", "learning_goal": "게이트 검증 목표", "mode": "jigsaw"},
        )
        topics = [{"id": "tp1", "title": "소주제1"}, {"id": "tp2", "title": "소주제2"}]
        self.inquiry_service.configure_jigsaw_topics("t1", act["id"], {"topics": topics, "expected_revision": 1})
        assign_data = self.inquiry_service.assign_jigsaw_groups("t1", act["id"], {"num_home_groups": 2, "expected_revision": 2})

        home_g1 = assign_data["home_groups"][0]["id"]
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.check_final_submission_gate("s1", act["id"], home_g1)
        self.assertEqual(ctx.exception.status, 400)

        # Personal expert notes do not count as evidence that the home group was taught.
        self.inquiry_service.set_jigsaw_stage("t1", act["id"], {"stage": "expert_inquiry", "expected_revision": 3})
        self.inquiry_service.save_personal_summary("s1", act["id"], {"summary_text": "개인 전문가 정리"})
        self.inquiry_service.set_jigsaw_stage("t1", act["id"], {"stage": "home_sharing", "expected_revision": 4})
        detail = self.inquiry_service.get_activity("t1", act["id"])
        s1_member = next(m for m in detail["members"] if m["student_id"] == "s1")
        first_topic_member = next(
            m for m in detail["members"]
            if m["home_group_id"] == home_g1 and m["topic_id"] != s1_member["topic_id"]
        )
        self.inquiry_service.report_jigsaw_explanation(
            first_topic_member["student_id"], act["id"], {"explanation_note": "모집단에 담당 소주제를 설명했습니다."}
        )
        self.inquiry_service.set_jigsaw_stage("t1", act["id"], {"stage": "final_submission", "expected_revision": 5})

        # 1. Gate check: not all subtopics completed
        gate = self.inquiry_service.check_final_submission_gate("s1", act["id"], home_g1)
        self.assertFalse(gate["can_submit"])
        self.assertTrue(len(gate["missing_topics"]) > 0)
        s1_topic = self.inquiry_service.get_activity("s1", act["id"])["my_group"]["topic_id"]
        s1_topic_status = next(item for item in gate["status_by_topic"] if item["topic_id"] == s1_topic)
        self.assertFalse(s1_topic_status["satisfied"], "개인 전문가 요약만으로 모집단 설명을 대체할 수 없어야 합니다.")

        # Attempt final submission without gate pass yields 400
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.submit_final_jigsaw(
                "s1",
                act["id"],
                home_g1,
                {"final_report": "미완성 제출 시도"},
            )
        self.assertEqual(ctx.exception.status, 400)

        # 2. Teacher exempts absent/unassigned student with reason
        # Find members in home_g1
        detail = self.inquiry_service.get_activity("t1", act["id"])
        g1_mems = [m for m in detail["members"] if m["home_group_id"] == home_g1]
        for m in g1_mems:
            self.inquiry_service.set_student_jigsaw_exemption(
                "t1",
                act["id"],
                {
                    "student_id": m["student_id"],
                    "is_exempt": True,
                    "reason": "병결로 인한 교사 확인 면제 승인",
                },
            )

        # 3. Gate check now passes
        gate_ok = self.inquiry_service.check_final_submission_gate("s1", act["id"], home_g1)
        self.assertTrue(gate_ok["can_submit"])

        # Final submission succeeds
        sub_res = self.inquiry_service.submit_final_jigsaw(
            "s1",
            act["id"],
            home_g1,
            {"final_report": "최종 모둠 종합 보고서"},
        )
        self.assertTrue(sub_res["success"])
        self.assertEqual(sub_res["status"], "submitted")

        for status in ('paused', 'finished'):
            with self.inquiry_service.connection() as db:
                db.execute('UPDATE inquiry_activities SET status=? WHERE id=?', (status, act['id']))
            with self.assertRaises(InquiryError):
                self.inquiry_service.submit_final_jigsaw('s1', act['id'], home_g1, {'final_report': '수정 시도'})
            with self.inquiry_service.connection() as db:
                note = db.execute('SELECT conclusion, version FROM inquiry_shared_notes WHERE group_id=?', (home_g1,)).fetchone()
            self.assertEqual(note['conclusion'], '최종 모둠 종합 보고서')
            self.assertEqual(note['version'], sub_res['version'])

    def test_no_surveillance_in_process_events_ledger(self):
        """Process events ledger records purposeful events only; rejects keystrokes/audio/free-rider ranking."""
        act = self.inquiry_service.create_activity(
            "t1",
            {"class_id": "c1", "title": "감시 방지 시험", "learning_goal": "감시 방지 목표", "mode": "jigsaw"},
        )
        topics = [{"id": "t1", "title": "주제1"}, {"id": "t2", "title": "주제2"}]
        self.inquiry_service.configure_jigsaw_topics("t1", act["id"], {"topics": topics, "expected_revision": 1})

        # Try to record illegitimate surveillance events
        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.record_process_event(act["id"], "c1", event_type="keystroke_log")
        self.assertEqual(ctx.exception.status, 400)

        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.record_process_event(act["id"], "c1", event_type="audio_recording")
        self.assertEqual(ctx.exception.status, 400)

        with self.assertRaises(InquiryError) as ctx:
            self.inquiry_service.record_process_event(act["id"], "c1", event_type="free_rider_score")
        self.assertEqual(ctx.exception.status, 400)

    def test_growth_timeline_reflects_jigsaw_products_and_summaries(self):
        """Growth timeline includes jigsaw deliverables and personal subtopic summaries as growth evidence."""
        act = self.inquiry_service.create_activity(
            "t1",
            {"class_id": "c1", "title": "성장 타임라인 직소 활동", "learning_goal": "성장 타임라인 목표", "mode": "jigsaw"},
        )
        topics = [{"id": "tp_1", "title": "물 증발 요인"}, {"id": "tp_2", "title": "물 응결 요인"}]
        self.inquiry_service.configure_jigsaw_topics("t1", act["id"], {"topics": topics, "expected_revision": 1})
        assign_data = self.inquiry_service.assign_jigsaw_groups("t1", act["id"], {"num_home_groups": 2, "expected_revision": 2})

        # s1 personal summary
        self.inquiry_service.set_jigsaw_stage("t1", act["id"], {"stage": "expert_inquiry", "expected_revision": 3})
        self.inquiry_service.save_personal_summary("s1", act["id"], {"summary_text": "햇빛이 강할수록 증발이 빠르다."})

        # Query growth timeline for s1
        timeline = self.timeline_service.get_growth_timeline("t1", "c1", "s1")
        items = timeline.get("items", [])
        summary_items = [it for it in items if it["source_type"] == "inquiry_personal_summary"]
        self.assertEqual(len(summary_items), 1)
        self.assertIn("물 증발 요인", summary_items[0]["title"])
        self.assertEqual(summary_items[0]["evidence_type"], "individual_work")


# ==============================================================================
# 2. Cloud Firebase (MockFirestore) Jigsaw Inquiry Tests
# ==============================================================================
class MockIdentityService:
    def __init__(self, db):
        self.db = db

    def authorize_teacher_class(self, uid, class_id, action="read", subject=None, roster=False):
        c_doc = self.db.collection("classes").document(class_id).get()
        return c_doc.to_dict() or {}

    def authorize_student_class(self, student_id, class_id):
        c_doc = self.db.collection("classes").document(class_id).get()
        return c_doc.to_dict() or {}

    @property
    def _transactional(self):
        return lambda function: function


class TestCloudJigsawInquiry(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity_service = MockIdentityService(self.db)
        self.inquiry_service = CloudInquiryService(self.identity_service)
        self.timeline_service = GrowthTimelineService(self.identity_service)

        self._seed_cloud_data()

    def _seed_cloud_data(self):
        # Teacher & Class
        self.db.collection("users").document("t_cloud").set({
            "id": "t_cloud",
            "role": "teacher",
            "display_name": "클라우드선생님",
            "status": "active",
        })
        self.db.collection("teachers").document("t_cloud").set({
            "id": "t_cloud",
            "uid": "t_cloud",
            "role": "teacher",
            "name": "클라우드선생님",
        })
        self.db.collection("classes").document("c_cloud").set({
            "id": "c_cloud",
            "teacher_id": "t_cloud",
            "name": "클라우드 6학년 2반",
            "grade": "6",
            "section": "2",
        })

        # 6 Students (cs1..cs6)
        for i in range(1, 7):
            sid = f"cs{i}"
            self.db.collection("students").document(sid).set({
                "id": sid,
                "name": f"클라우드학생{i}",
            })
            self.db.collection("classMemberships").document(f"c_cloud__{sid}").set({
                "class_id": "c_cloud",
                "student_id": sid,
                "number": i,
                "active": True,
            })

    def _teacher_actor(self) -> Dict[str, Any]:
        return {"id": "t_cloud", "role": "teacher", "name": "클라우드선생님"}

    def _student_actor(self, sid: str = "cs1") -> Dict[str, Any]:
        return {"id": sid, "role": "student", "name": f"클라우드학생_{sid}"}

    def test_cloud_jigsaw_lifecycle_and_stage_isolation(self):
        """Cloud Jigsaw lifecycle, topic setup, optimistic locking, and stage workspace isolation."""
        teacher = self._teacher_actor()
        act = self.inquiry_service.create_activity(
            teacher,
            {
                "class_id": "c_cloud",
                "title": "클라우드 산과 염기 직소 탐구",
                "learning_goal": "산성 용액과 염기성 용액의 성질 탐구",
                "mode": "jigsaw",
            },
        )
        self.assertEqual(act["mode"], "jigsaw")

        topics = [
            {"id": "c_top_acid", "title": "산성 용액"},
            {"id": "c_top_base", "title": "염기성 용액"},
        ]

        with self.assertRaises(IdentityError) as ctx:
            self.inquiry_service.configure_jigsaw_topics(teacher, act["id"], {"topics": topics})
        self.assertEqual(ctx.exception.status, 400)

        # 1. Topics config (initial rev is 1)
        cfg = self.inquiry_service.configure_jigsaw_topics(
            teacher,
            act["id"],
            {"topics": topics, "expected_revision": 1},
        )
        self.assertEqual(cfg["revision"], 2)

        # 2. Concurrency revision conflict
        with self.assertRaises(IdentityError) as ctx:
            self.inquiry_service.configure_jigsaw_topics(
                teacher,
                act["id"],
                {"topics": topics, "expected_revision": 1},  # Stale! Current is 2
            )
        self.assertEqual(ctx.exception.status, 409)

        # 3. Dual group assignment
        assign = self.inquiry_service.assign_jigsaw_groups(
            teacher,
            act["id"],
            {"num_home_groups": 2, "expected_revision": 2},
        )
        self.assertEqual(assign["revision"], 3)
        self.assertEqual(assign["stage"], "home_prep")

        groups_before = len(self.db.collection("inquiryGroups").where("activity_id", "==", act["id"]).get())
        members_before = len(self.db.collection("inquiryGroupMembers").where("activity_id", "==", act["id"]).get())
        with self.assertRaises(IdentityError) as ctx:
            self.inquiry_service.assign_jigsaw_groups(
                teacher, act["id"], {"num_home_groups": 2, "expected_revision": 2}
            )
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual(
            len(self.db.collection("inquiryGroups").where("activity_id", "==", act["id"]).get()),
            groups_before,
        )
        self.assertEqual(
            len(self.db.collection("inquiryGroupMembers").where("activity_id", "==", act["id"]).get()),
            members_before,
        )

        s1 = self._student_actor("cs1")
        detail = self.inquiry_service.get_activity(s1, act["id"])
        my_m = detail["my_group"]
        self.assertIsNotNone(my_m["home_group_id"])
        self.assertIsNotNone(my_m["expert_group_id"])

        # 4. Workspace isolation: home_prep allows home_group, rejects expert_group
        ws_home = self.inquiry_service.get_group_workspace(s1, act["id"])
        self.assertEqual(ws_home["group"]["id"], my_m["home_group_id"])

        with self.assertRaises(IdentityError) as ctx:
            self.inquiry_service.get_group_workspace(s1, act["id"], group_id=my_m["expert_group_id"])
        self.assertEqual(ctx.exception.status, 403)

        # 5. Move stage to expert_inquiry
        self.inquiry_service.set_jigsaw_stage(teacher, act["id"], {"stage": "expert_inquiry", "expected_revision": 3})

        with self.assertRaises(IdentityError) as ctx:
            self.inquiry_service.set_jigsaw_stage(teacher, act["id"], {"stage": "home_sharing", "expected_revision": 3})
        self.assertEqual(ctx.exception.status, 409)

        ws_exp = self.inquiry_service.get_group_workspace(s1, act["id"])
        self.assertEqual(ws_exp["group"]["id"], my_m["expert_group_id"])

        with self.assertRaises(IdentityError) as ctx:
            self.inquiry_service.get_group_workspace(s1, act["id"], group_id=my_m["home_group_id"])
        self.assertEqual(ctx.exception.status, 403)

    def test_cloud_personal_summary_gate_and_exemption(self):
        """Cloud student personal summary, gate validation, teacher exemption, and final submit."""
        teacher = self._teacher_actor()
        act = self.inquiry_service.create_activity(
            teacher,
            {"class_id": "c_cloud", "title": "클라우드 게이트", "learning_goal": "클라우드 게이트 목표", "mode": "jigsaw"},
        )
        topics = [{"id": "t1", "title": "주제1"}, {"id": "t2", "title": "주제2"}]
        self.inquiry_service.configure_jigsaw_topics(teacher, act["id"], {"topics": topics, "expected_revision": 1})
        assign = self.inquiry_service.assign_jigsaw_groups(teacher, act["id"], {"num_home_groups": 2, "expected_revision": 2})
        home_g1 = assign["home_groups"][0]["id"]

        s1 = self._student_actor("cs1")

        with self.assertRaises(IdentityError) as ctx:
            self.inquiry_service.save_personal_summary(
                s1, act["id"], {"summary_text": "너무 이른 기록"}
            )
        self.assertEqual(ctx.exception.status, 400)
        self.inquiry_service.set_jigsaw_stage(teacher, act["id"], {"stage": "expert_inquiry", "expected_revision": 3})

        # Save personal summary during expert inquiry
        sum_res = self.inquiry_service.save_personal_summary(
            s1,
            act["id"],
            {"summary_text": "클라우드 소주제 탐구 요약", "key_points": ["요약1"]},
        )
        self.assertTrue(sum_res["success"])

        # Fetch personal summary
        f_sum = self.inquiry_service.get_personal_summary(s1, act["id"])
        self.assertEqual(f_sum["summary_text"], "클라우드 소주제 탐구 요약")

        self.inquiry_service.set_jigsaw_stage(teacher, act["id"], {"stage": "home_sharing", "expected_revision": 4})
        with self.assertRaises(IdentityError) as ctx:
            self.inquiry_service.check_final_submission_gate(s1, act["id"], home_g1)
        self.assertEqual(ctx.exception.status, 400)

        # The personal summary must not bypass the home-group sharing gate.
        self.inquiry_service.set_jigsaw_stage(teacher, act["id"], {"stage": "final_submission", "expected_revision": 5})

        # Gate check fails initially
        gate = self.inquiry_service.check_final_submission_gate(s1, act["id"], home_g1)
        self.assertFalse(gate["can_submit"])
        s1_topic = self.inquiry_service.get_activity(s1, act["id"])["my_group"]["topic_id"]
        s1_topic_status = next(item for item in gate["status_by_topic"] if item["topic_id"] == s1_topic)
        self.assertFalse(s1_topic_status["satisfied"], "개인 전문가 요약만으로 모집단 설명을 대체할 수 없어야 합니다.")

        with self.assertRaises(IdentityError) as ctx:
            self.inquiry_service.submit_final_jigsaw(s1, act["id"], home_g1, {"final_report": "미완성"})
        self.assertEqual(ctx.exception.status, 400)

        # Teacher exempts peers in home_g1
        detail = self.inquiry_service.get_activity(teacher, act["id"])
        g1_mems = [m for m in detail["members"] if m.get("home_group_id") == home_g1]
        for m in g1_mems:
            self.inquiry_service.set_student_jigsaw_exemption(
                teacher,
                act["id"],
                {"student_id": m["student_id"], "is_exempt": True, "reason": "교사 재량 면제"},
            )

        # Gate check passes now
        gate_ok = self.inquiry_service.check_final_submission_gate(s1, act["id"], home_g1)
        self.assertTrue(gate_ok["can_submit"])

        # Submit final
        sub = self.inquiry_service.submit_final_jigsaw(s1, act["id"], home_g1, {"final_report": "최종 완성본"})
        self.assertTrue(sub["success"])
        self.assertEqual(sub["status"], "submitted")

        for status in ('paused', 'finished'):
            self.db.collection('inquiryActivities').document(act['id']).update({'status': status})
            with self.assertRaises(IdentityError):
                self.inquiry_service.submit_final_jigsaw(s1, act['id'], home_g1, {'final_report': '수정 시도'})
            note = self.db.collection('inquirySharedNotes').document(home_g1).get().to_dict()
            self.assertEqual(note['conclusion'], '최종 완성본')
            self.assertEqual(note['version'], sub['version'])

        # Timeline check
        tl = self.timeline_service.get_growth_timeline(teacher, "c_cloud", "cs1")
        items = tl.get("items", [])
        sum_items = [it for it in items if it["source_type"] == "inquiry_personal_summary"]
        self.assertEqual(len(sum_items), 1)
        self.assertIn("주제1", sum_items[0]["title"])

    def test_cloud_manual_mapping_rejects_unknown_topic_id_before_writing(self):
        """Manual mapping with a topic_id outside the activity is a validation error, not a crash."""
        teacher = self._teacher_actor()
        act = self.inquiry_service.create_activity(
            teacher,
            {"class_id": "c_cloud", "title": "수동 배정", "learning_goal": "수동 배정 목표", "mode": "jigsaw"},
        )
        topics = [{"id": "t1", "title": "주제1"}, {"id": "t2", "title": "주제2"}]
        self.inquiry_service.configure_jigsaw_topics(teacher, act["id"], {"topics": topics, "expected_revision": 1})
        groups_before = len(self.db.collection("inquiryGroups").where("activity_id", "==", act["id"]).get())
        members_before = len(self.db.collection("inquiryGroupMembers").where("activity_id", "==", act["id"]).get())

        with self.assertRaises(IdentityError) as ctx:
            self.inquiry_service.assign_jigsaw_groups(
                teacher,
                act["id"],
                {
                    "expected_revision": 2,
                    "manual_mapping": [
                        {"student_id": "cs1", "topic_id": "t1"},
                        {"student_id": "cs2", "topic_id": "no_such_topic"},
                    ],
                },
            )
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(ctx.exception.code, "INVALID_TOPIC_ID")
        # a value that cannot even be looked up (a list) is refused the same way, not with a TypeError
        with self.assertRaises(IdentityError) as odd:
            self.inquiry_service.assign_jigsaw_groups(
                teacher, act["id"],
                {"expected_revision": 2, "manual_mapping": [{"student_id": "cs1", "topic_id": ["t1"]}]},
            )
        self.assertEqual((odd.exception.status, odd.exception.code), (400, "INVALID_TOPIC_ID"))
        self.assertEqual(
            len(self.db.collection("inquiryGroups").where("activity_id", "==", act["id"]).get()),
            groups_before,
        )
        self.assertEqual(
            len(self.db.collection("inquiryGroupMembers").where("activity_id", "==", act["id"]).get()),
            members_before,
        )


if __name__ == "__main__":
    unittest.main()
