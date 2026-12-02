"""Comprehensive tests for Growth Evidence Timeline (2단계).

Verifies multi-domain aggregation (evaluations, observations, inquiry room,
game logs, general tasks), privacy boundaries, team product distinction,
self-report distinction, stable sorting, pagination, and co-teacher permissions
across both Cloud (MockFirestore) and Local SQLite engines.
"""
from datetime import datetime, timezone
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from cloud.growth_timeline import GrowthTimelineService, KNOWN_GAMES
from cloud.identity import IdentityError
from cloud.assessment_data import AssessmentDataService
from cloud.evaluation_growth import EvaluationGrowthMixin
from cloud.inquiry_service import CloudInquiryService
from cloud.tasks_announcements import TasksAnnouncementsService
from 서버.essay_service import EssayService


class MockEvaluationGrowthService(EvaluationGrowthMixin):
    def __init__(self, identity_service):
        self.identity = identity_service
        self.db = identity_service.db

    def _teacher_uid(self, actor):
        return actor.get("id") or actor.get("uid")


# ==============================================================================
# Cloud Test Doubles (In-Memory Firestore Mock)
# ==============================================================================

class MockSnapshot:
    def __init__(self, doc_id, data, exists=True):
        self.id = doc_id
        self._data = dict(data) if data else {}
        self.exists = exists

    def to_dict(self):
        return dict(self._data) if self.exists else None


class MockDocumentReference:
    def __init__(self, col_ref, doc_id):
        self.col_ref = col_ref
        self.id = doc_id

    def get(self):
        if self.id in self.col_ref._docs:
            return MockSnapshot(self.id, self.col_ref._docs[self.id], exists=True)
        return MockSnapshot(self.id, None, exists=False)

    def set(self, data):
        self.col_ref._docs[self.id] = dict(data)

    def update(self, data):
        if self.id not in self.col_ref._docs:
            raise KeyError(f"Document {self.id} does not exist")
        self.col_ref._docs[self.id].update(data)

    def delete(self):
        self.col_ref._docs.pop(self.id, None)


class MockQuery:
    def __init__(self, col_ref, filters, limit_val=None):
        self.col_ref = col_ref
        self.filters = list(filters)
        self.limit_val = limit_val

    def where(self, field, op, value):
        new_filters = list(self.filters)
        new_filters.append((field, op, value))
        return MockQuery(self.col_ref, new_filters, self.limit_val)

    def limit(self, count):
        return MockQuery(self.col_ref, self.filters, limit_val=count)

    def stream(self):
        count = 0
        for doc_id, data in list(self.col_ref._docs.items()):
            match = True
            for field, op, value in self.filters:
                doc_val = data.get(field)
                if op == "==" and doc_val != value:
                    match = False
                    break
            if match:
                yield MockSnapshot(doc_id, data, exists=True)
                count += 1
                if self.limit_val is not None and count >= self.limit_val:
                    break

    def get(self):
        return list(self.stream())


class MockCollectionReference:
    def __init__(self, db, name):
        self.db = db
        self.name = name
        self._docs = {}

    def document(self, doc_id):
        return MockDocumentReference(self, str(doc_id))

    def where(self, field, op, value):
        return MockQuery(self, [(field, op, value)])

    def limit(self, count):
        return MockQuery(self, [], limit_val=count)

    def stream(self):
        for doc_id, data in list(self._docs.items()):
            yield MockSnapshot(doc_id, data, exists=True)

    def get(self):
        return list(self.stream())


class MockFirestore:
    def __init__(self):
        self._cols = {}

    def collection(self, name):
        if name not in self._cols:
            self._cols[name] = MockCollectionReference(self, name)
        return self._cols[name]


class MockIdentityService:
    def __init__(self, db):
        self.db = db

    def authorize_teacher_class(self, uid, class_id, action="read", subject=None, roster=False):
        c_doc = self.db.collection("classes").document(class_id).get()
        if not c_doc.exists or (c_doc.to_dict() or {}).get("active") is not True:
            raise IdentityError("활성 학급 접근 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        c_data = c_doc.to_dict()
        if c_data.get("owner_id") == uid:
            return c_data

        # Check grant
        g_doc = self.db.collection("classTeacherGrants").document(f"{class_id}__{uid}").get()
        if not g_doc.exists or (g_doc.to_dict() or {}).get("revoked") is True:
            raise IdentityError("학급 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        g = g_doc.to_dict()
        subs = g.get("subjects", [])
        if subs and not roster and subject and subject not in subs:
            raise IdentityError("이 교과의 권한이 없습니다.", 403, "CLASS_ACCESS_DENIED")
        return c_data

    def authorize_student_class(self, student_id, class_id):
        m_doc = self.db.collection("classMemberships").document(f"{class_id}__{student_id}").get()
        c_doc = self.db.collection("classes").document(class_id).get()
        if not m_doc.exists or (m_doc.to_dict() or {}).get("active") is not True:
            raise IdentityError("해당 학급의 학생이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
        if not c_doc.exists or (c_doc.to_dict() or {}).get("active") is not True:
            raise IdentityError("활성 학급이 아닙니다.", 403, "CLASS_ACCESS_DENIED")
        return {"id": student_id, "name": "학생"}


# ==============================================================================
# Cloud Growth Timeline Test Cases
# ==============================================================================

class CloudGrowthTimelineTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.svc = GrowthTimelineService(self.identity)

        # 1. Base Class & Users
        self.class_id = "c_math_sci"
        self.teacher_id = "t_homeroom"
        self.co_teacher_id = "t_science"
        self.foreign_teacher_id = "t_other"
        self.stu1_id = "s_alice"
        self.stu2_id = "s_bob"
        self.foreign_stu_id = "s_foreign"

        self.db.collection("classes").document(self.class_id).set({
            "id": self.class_id, "owner_id": self.teacher_id, "name": "3학년 1반", "active": True
        })
        self.db.collection("classes").document("c_other").set({
            "id": "c_other", "owner_id": self.foreign_teacher_id, "name": "다른 반", "active": True
        })
        self.db.collection("teachers").document(self.teacher_id).set({"id": self.teacher_id, "uid": self.teacher_id, "active": True})
        self.db.collection("teachers").document(self.co_teacher_id).set({"id": self.co_teacher_id, "uid": self.co_teacher_id, "active": True})
        self.db.collection("teachers").document(self.foreign_teacher_id).set({"id": self.foreign_teacher_id, "uid": self.foreign_teacher_id, "active": True})

        # Co-teacher grant with subject restriction to "과학"
        self.db.collection("classTeacherGrants").document(f"{self.class_id}__{self.co_teacher_id}").set({
            "teacher_id": self.co_teacher_id, "class_id": self.class_id,
            "subjects": ["과학"], "actions": ["read", "grade"], "revoked": False
        })

        # Memberships
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.stu1_id}").set({
            "class_id": self.class_id, "student_id": self.stu1_id, "number": "1", "active": True
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.stu2_id}").set({
            "class_id": self.class_id, "student_id": self.stu2_id, "number": "2", "active": True
        })
        self.db.collection("classMemberships").document(f"c_other__{self.foreign_stu_id}").set({
            "class_id": "c_other", "student_id": self.foreign_stu_id, "number": "1", "active": True
        })

        self.db.collection("students").document(self.stu1_id).set({"id": self.stu1_id, "name": "앨리스"})
        self.db.collection("students").document(self.stu2_id).set({"id": self.stu2_id, "name": "밥"})

        # Actors
        self.actor_teacher = {"id": self.teacher_id, "role": "teacher"}
        self.actor_co_teacher = {"id": self.co_teacher_id, "role": "teacher"}
        self.actor_foreign_teacher = {"id": self.foreign_teacher_id, "role": "teacher"}
        self.actor_stu1 = {"id": self.stu1_id, "role": "student"}
        self.actor_stu2 = {"id": self.stu2_id, "role": "student"}
        self.actor_foreign_stu = {"id": self.foreign_stu_id, "role": "student"}

        # 2. Seed Evidence Across 5 Source Types
        # A. Essay answers (Science assignment)
        self.aid = "asgn_evaporation"
        self.db.collection("assignments").document(self.aid).set({
            "id": self.aid, "class_id": self.class_id, "status": "published",
            "snapshot": {"id": "p_evap", "title": "물 증발 탐구 서술형", "subject": "과학"},
            "created_at": "2026-10-10T09:00:00Z"
        })
        self.ans_id = f"{self.aid}__{self.stu1_id}"
        self.db.collection("answers").document(self.ans_id).set({
            "id": self.ans_id, "assignment_id": self.aid, "student_id": self.stu1_id
        })
        # Version 1: confirmed & public
        self.db.collection("answerVersions").document("v1_alice").set({
            "id": "v1_alice", "answer_id": self.ans_id, "version": 1,
            "body": "햇볕을 받으면 물이 줄어듭니다.", "saved_at": "2026-10-10T09:15:00Z"
        })
        self.db.collection("gradingResults").document("g1_alice").set({
            "answer_version_id": "v1_alice", "confirmed": True, "public": True,
            "total_score": 5, "level": "잘함", "feedback": "관찰 사실을 바탕으로 잘 서술했습니다.",
            "created_at": "2026-10-10T10:00:00Z"
        })
        # Version 2: unconfirmed grading
        self.db.collection("answerVersions").document("v2_alice").set({
            "id": "v2_alice", "answer_id": self.ans_id, "version": 2,
            "body": "햇볕을 받으면 물 표면의 입자가 수증기로 변해 공기 중으로 날아갑니다.",
            "saved_at": "2026-10-11T09:15:00Z"
        })
        self.db.collection("gradingResults").document("g2_alice").set({
            "answer_version_id": "v2_alice", "confirmed": False, "public": False,
            "total_score": 4, "level": "보통", "feedback": "초안 메모",
            "created_at": "2026-10-11T10:00:00Z"
        })

        # B. Observations (1 public, 1 private)
        self.db.collection("observations").document("obs_pub").set({
            "id": "obs_pub", "class_id": self.class_id, "student_id": self.stu1_id,
            "note_text": "실험 기구를 안전하게 다루고 관찰 기록을 꼼꼼하게 작성함.",
            "is_public": 1, "observed_at": "2026-10-12T11:00:00Z", "teacher_id": self.teacher_id
        })
        self.db.collection("observations").document("obs_priv").set({
            "id": "obs_priv", "class_id": self.class_id, "student_id": self.stu1_id,
            "note_text": "개인 상담 필요 (교사용 비공개 메모)",
            "is_public": 0, "observed_at": "2026-10-12T11:30:00Z", "teacher_id": self.teacher_id
        })

        # C. Together Inquiry Room
        self.act_id = "act_evap_room"
        self.db.collection("inquiryActivities").document(self.act_id).set({
            "id": self.act_id, "class_id": self.class_id, "title": "물 증발 조건 비교 탐구",
            "subject": "과학", "created_at": "2026-10-13T09:00:00Z", "teacher_id": self.teacher_id
        })
        # Group & Membership
        self.grp_id = "grp_1"
        self.db.collection("inquiryGroups").document(self.grp_id).set({
            "id": self.grp_id, "activity_id": self.act_id, "name": "햇살 모둠"
        })
        self.db.collection("inquiryGroupMembers").document(f"{self.act_id}__{self.stu1_id}").set({
            "activity_id": self.act_id, "group_id": self.grp_id, "student_id": self.stu1_id
        })
        # Student 1 Exit Ticket
        self.db.collection("inquiryExitTickets").document(f"{self.act_id}__{self.stu1_id}").set({
            "id": f"{self.act_id}__{self.stu1_id}", "activity_id": self.act_id, "group_id": self.grp_id,
            "student_id": self.stu1_id, "my_contribution": "온도 측정 및 기록",
            "learned_new": "바람이 불면 증발이 더 빨라진다", "remaining_questions": "습도 영향은?",
            "submitted_at": "2026-10-13T10:30:00Z"
        })
        # Peer Student 2 Exit Ticket (should NOT show in Alice's timeline)
        self.db.collection("inquiryExitTickets").document(f"{self.act_id}__{self.stu2_id}").set({
            "id": f"{self.act_id}__{self.stu2_id}", "activity_id": self.act_id, "group_id": self.grp_id,
            "student_id": self.stu2_id, "my_contribution": "스톱워치 조작", "submitted_at": "2026-10-13T10:31:00Z"
        })
        # Active Group File (Team product)
        self.db.collection("inquiryFiles").document("file_report_pdf").set({
            "id": "file_report_pdf", "activity_id": self.act_id, "group_id": self.grp_id,
            "class_id": self.class_id, "file_name": "증발비교보고서.pdf", "file_type": "pdf",
            "file_size": 2048, "status": "active", "uploader_id": self.stu2_id,
            "uploader_name": "밥", "uploaded_at": "2026-10-13T10:45:00Z"
        })
        # Deleted Group File (should be excluded)
        self.db.collection("inquiryFiles").document("file_deleted").set({
            "id": "file_deleted", "activity_id": self.act_id, "group_id": self.grp_id,
            "class_id": self.class_id, "file_name": "삭제된초안.pptx", "file_type": "pptx",
            "file_size": 1000, "status": "deleted", "uploader_id": self.stu1_id,
            "uploaded_at": "2026-10-13T10:40:00Z"
        })

        # D. Game Activity Log (Self-Report)
        self.db.collection("gameActivityLogs").document("game_log_1").set({
            "id": "game_log_1", "class_id": self.class_id, "student_id": self.stu1_id,
            "game_id": "fraction_blitz", "event_type": "level_complete", "sequence": 1,
            "details": {"score": 95, "level": 3}, "created_at": "2026-10-14T14:00:00Z"
        })

        # E. General Task (1A)
        self.task_id = "task_diary"
        self.db.collection("generalTasks").document(self.task_id).set({
            "id": self.task_id, "class_id": self.class_id, "title": "체험학습 동의서 제출",
            "status": "published", "subject": "일반", "created_at": "2026-10-15T08:00:00Z"
        })
        self.db.collection("generalTaskRecords").document("rec_alice_task").set({
            "id": "rec_alice_task", "task_id": self.task_id, "class_id": self.class_id,
            "student_id": self.stu1_id, "status": "verified", "revision": 1,
            "verified_at": "2026-10-15T10:00:00Z", "created_at": "2026-10-15T08:30:00Z"
        })

    def test_teacher_view_sees_all_domains_including_private_notes(self):
        res = self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu1_id)
        self.assertEqual(res["student"]["student_name"], "앨리스")
        self.assertEqual(res["student"]["student_number"], "1")

        types = [it["source_type"] for it in res["items"]]
        self.assertIn("essay_answer", types)
        self.assertIn("observation", types)
        self.assertIn("inquiry_reflection", types)
        self.assertIn("inquiry_product", types)
        self.assertIn("game_event", types)
        self.assertIn("general_task", types)

        # Teacher sees both public and teacher_only observations
        visibilities = [it["visibility"] for it in res["items"] if it["source_type"] == "observation"]
        self.assertIn("public", visibilities)
        self.assertIn("teacher_only", visibilities)

        # Teacher sees unconfirmed answer version status
        v2_item = next(it for it in res["items"] if it["source_id"] == "v2_alice")
        self.assertEqual(v2_item["verification_status"], "unconfirmed")

    def test_student_view_strictly_enforces_privacy(self):
        res = self.svc.get_growth_timeline(self.actor_stu1, self.class_id, self.stu1_id)

        # 1. Private observation must NOT be present
        obs_items = [it for it in res["items"] if it["source_type"] == "observation"]
        self.assertEqual(len(obs_items), 1)
        self.assertEqual(obs_items[0]["visibility"], "public")
        self.assertNotIn("교사용 비공개 메모", json.dumps(res))

        # 2. Unconfirmed grading on v2 must NOT leak score or feedback to student
        v2_item = next(it for it in res["items"] if it["source_id"] == "v2_alice")
        self.assertEqual(v2_item["verification_status"], "unconfirmed")
        self.assertEqual(v2_item["details"]["evaluation"]["status"], "미평가")
        self.assertIsNone(v2_item["details"]["evaluation"]["score"])
        self.assertEqual(v2_item["details"]["evaluation"]["feedback"], "")

        # 3. Peer exit ticket must NOT leak
        self.assertNotIn("스톱워치 조작", json.dumps(res))

        # 4. Deleted file must NOT appear
        self.assertNotIn("삭제된초안", json.dumps(res))

    def test_team_product_and_self_report_distinction(self):
        res = self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu1_id)

        # Team deliverable has evidence_type == 'team_product'
        prod_item = next(it for it in res["items"] if it["source_type"] == "inquiry_product")
        self.assertEqual(prod_item["evidence_type"], "team_product")
        self.assertIn("모둠 산출물", prod_item["title"])
        self.assertEqual(prod_item["details"]["group_name"], "햇살 모둠")
        self.assertEqual(prod_item["details"]["uploader_name"], "밥")

        # Game event has evidence_type == 'self_report' and verification_status == 'unconfirmed'
        game_item = next(it for it in res["items"] if it["source_type"] == "game_event")
        self.assertEqual(game_item["evidence_type"], "self_report")
        self.assertEqual(game_item["verification_status"], "unconfirmed")
        self.assertIn("자기 보고", game_item["title"])

    def test_student_cannot_access_other_student_timeline(self):
        with self.assertRaises(IdentityError) as ctx:
            self.svc.get_growth_timeline(self.actor_stu1, self.class_id, self.stu2_id)
        self.assertEqual(ctx.exception.status, 403)

    def test_foreign_teacher_cannot_access_class_timeline(self):
        with self.assertRaises(IdentityError) as ctx:
            self.svc.get_growth_timeline(self.actor_foreign_teacher, self.class_id, self.stu1_id)
        self.assertEqual(ctx.exception.status, 403)

    def test_co_teacher_subject_restriction(self):
        # Science subject succeeds
        res = self.svc.get_growth_timeline(self.actor_co_teacher, self.class_id, self.stu1_id, {"subject": "과학"})
        self.assertTrue(all(it["subject"] in {"과학", "공통"} for it in res["items"]))

        # Non-authorized subject raises 403
        with self.assertRaises(IdentityError) as ctx:
            self.svc.get_growth_timeline(self.actor_co_teacher, self.class_id, self.stu1_id, {"subject": "사회"})
        self.assertEqual(ctx.exception.status, 403)

    def test_stable_sorting_and_pagination_boundaries(self):
        # Request page 1 with limit 2
        p1 = self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu1_id, {"page": 1, "limit": 2})
        self.assertEqual(len(p1["items"]), 2)
        self.assertTrue(p1["pagination"]["has_next"])
        self.assertFalse(p1["pagination"]["has_prev"])

        # Request page 2 with limit 2
        p2 = self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu1_id, {"page": 2, "limit": 2})
        self.assertEqual(len(p2["items"]), 2)
        self.assertTrue(p2["pagination"]["has_prev"])

        # Ensure no overlap between page 1 and page 2
        p1_ids = {it["id"] for it in p1["items"]}
        p2_ids = {it["id"] for it in p2["items"]}
        self.assertEqual(p1_ids.intersection(p2_ids), set())

        # Verify descending chronological sort
        all_res = self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu1_id, {"limit": 50})
        dates = [it["occurred_at"] for it in all_res["items"]]
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_cloud_filtering_by_source_and_evidence_type(self):
        # Filter by source_type == 'essay_answer'
        res_ans = self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu1_id, {"source_type": "essay_answer"})
        self.assertTrue(all(it["source_type"] == "essay_answer" for it in res_ans["items"]))
        self.assertEqual(len(res_ans["items"]), 2)

        # Filter by evidence_type == 'self_report'
        res_self = self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu1_id, {"evidence_type": "self_report"})
        self.assertTrue(all(it["evidence_type"] == "self_report" for it in res_self["items"]))
        self.assertEqual(len(res_self["items"]), 1)

        # Filter by evidence_type == 'team_product'
        res_team = self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu1_id, {"evidence_type": "team_product"})
        self.assertTrue(all(it["evidence_type"] == "team_product" for it in res_team["items"]))
        self.assertEqual(len(res_team["items"]), 1)

    def test_cloud_filtering_by_date_range(self):
        # Seed items are between 2026-10-10 and 2026-10-15
        res_range = self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu1_id, {
            "date_from": "2026-10-12", "date_to": "2026-10-14"
        })
        for it in res_range["items"]:
            occ = it["occurred_at"]
            self.assertTrue(occ >= "2026-10-12" and occ <= "2026-10-14T23:59:59Z")

    def test_cloud_dynamic_changes_reflected_immediately(self):
        # 1. Observation revoked from public (is_public: 1 -> 0)
        self.db.collection("observations").document("obs_pub").update({"is_public": 0})
        s_res = self.svc.get_growth_timeline(self.actor_stu1, self.class_id, self.stu1_id)
        self.assertEqual([it for it in s_res["items"] if it["source_type"] == "observation"], [])

        # 2. Inquiry file marked deleted
        self.db.collection("inquiryFiles").document("file_report_pdf").update({"status": "deleted"})
        t_res = self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu1_id)
        self.assertEqual([it for it in t_res["items"] if it["source_type"] == "inquiry_product"], [])

        # 3. Student group reassignment: if student is removed from inquiryGroupMembers, team product no longer attaches
        self.db.collection("inquiryGroupMembers").document(f"{self.act_id}__{self.stu1_id}").delete()
        t_res2 = self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu1_id)
        self.assertEqual([it for it in t_res2["items"] if it["source_type"] == "inquiry_product"], [])

        # 4. General task exemption
        self.db.collection("generalTaskRecords").document("rec_alice_task").update({
            "status": "exempted", "exemption_reason": "건강상 이유로 면제"
        })
        t_res3 = self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu1_id)
        gt_item = next(it for it in t_res3["items"] if it["source_type"] == "general_task")
        self.assertEqual(gt_item["verification_status"], "exempted")
        self.assertIn("면제 사유: 건강상 이유로 면제", gt_item["summary"])

    def test_cloud_inactive_or_nonexistent_student(self):
        # Non-existent student
        with self.assertRaises(IdentityError) as ctx:
            self.svc.get_growth_timeline(self.actor_teacher, self.class_id, "s_ghost")
        self.assertEqual(ctx.exception.status, 404)

        # Inactive student
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.stu2_id}").update({"active": False})
        with self.assertRaises(IdentityError) as ctx2:
            self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu2_id)
        self.assertEqual(ctx2.exception.status, 404)

    def test_cloud_route_dispatcher(self):
        from cloud.growth_timeline_routes import dispatch_growth_timeline_route
        settings = type("Settings", (), {"public_origin": "https://school.kr"})()

        class MockRouteHandler:
            def __init__(self, command, path, cookie=""):
                self.command = command
                self.path = path
                self.headers = {}
                self._cookie = cookie
                self.status = None
                self.response = None

            def cookie_value(self):
                return self._cookie

            def send_json(self, status, payload):
                self.status = status
                self.response = payload

            def identity_error(self, err):
                self.status = getattr(err, "status", 500)
                self.response = {"error": str(err), "code": getattr(err, "code", "SERVER_ERROR")}

        mock_id_prov = type("IdProv", (), {
            "session": lambda _, c: self.actor_teacher if c == "t_cookie" else (self.actor_stu1 if c == "s_cookie" else None)
        })()

        # 1. Successful GET
        h = MockRouteHandler("GET", f"/api/essay/growth-timeline?class_id={self.class_id}&student_id={self.stu1_id}", cookie="t_cookie")
        matched = dispatch_growth_timeline_route(
            h, "/api/essay/growth-timeline",
            settings=settings,
            identity_provider=lambda: mock_id_prov,
            growth_timeline_provider=lambda: self.svc
        )
        self.assertTrue(matched)
        self.assertEqual(h.status, 200)
        self.assertEqual(h.response["student"]["student_id"], self.stu1_id)

        # 2. Reject POST method with 405
        h_post = MockRouteHandler("POST", "/api/essay/growth-timeline", cookie="t_cookie")
        matched_post = dispatch_growth_timeline_route(
            h_post, "/api/essay/growth-timeline",
            settings=settings,
            identity_provider=lambda: mock_id_prov,
            growth_timeline_provider=lambda: self.svc
        )
        self.assertTrue(matched_post)
        self.assertEqual(h_post.status, 405)

        # 3. Unrelated path returns False
        h_unrelated = MockRouteHandler("GET", "/api/essay/other", cookie="t_cookie")
        matched_unrelated = dispatch_growth_timeline_route(
            h_unrelated, "/api/essay/other",
            settings=settings,
            identity_provider=lambda: mock_id_prov,
            growth_timeline_provider=lambda: self.svc
        )
        self.assertFalse(matched_unrelated)

    def test_cloud_origin_paths_and_server_reauthorization(self):
        # 1. Fetch timeline and verify origin_path contract
        res = self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu1_id)
        items_by_source = {it["source_type"]: it for it in res["items"]}

        # Exact path contracts matching registered endpoints
        self.assertEqual(
            items_by_source["essay_answer"]["origin_path"],
            f"/api/essay/revision-history?assignment_id={self.aid}&student_id={self.stu1_id}"
        )
        self.assertEqual(
            items_by_source["observation"]["origin_path"],
            f"/api/essay/observations?class_id={self.class_id}&student_id={self.stu1_id}"
        )
        self.assertEqual(
            items_by_source["inquiry_reflection"]["origin_path"],
            f"/api/inquiry/activity?id={self.act_id}"
        )
        self.assertEqual(
            items_by_source["inquiry_product"]["origin_path"],
            "/api/inquiry/file-download?file_id=file_report_pdf"
        )
        # Teacher view receives teacher inspection path
        self.assertEqual(
            items_by_source["general_task"]["origin_path"],
            f"/api/essay/general-task-records?task_id={self.task_id}"
        )

        # Student view receives student-dedicated general-tasks path
        s_timeline = self.svc.get_growth_timeline(self.actor_stu1, self.class_id, self.stu1_id)
        s_items = {it["source_type"]: it for it in s_timeline["items"]}
        self.assertEqual(
            s_items["general_task"]["origin_path"],
            f"/api/essay/general-tasks?class_id={self.class_id}"
        )

        # Game event must strictly be None (never fabricate arbitrary room codes or URL parameters)
        self.assertIsNone(items_by_source["game_event"]["origin_path"])

        # 2. Server reauthorization for essay revision history (/api/essay/revision-history)
        asgn_svc = AssessmentDataService(self.identity)
        # Authorized teacher succeeds
        t_hist = asgn_svc.revision_history(self.actor_teacher, self.aid, self.stu1_id)
        self.assertEqual(len(t_hist["versions"]), 2)
        # Authorized student (Alice) succeeds
        s_hist = asgn_svc.revision_history(self.actor_stu1, self.aid, self.stu1_id)
        self.assertEqual(len(s_hist["versions"]), 2)
        # Foreign teacher is rejected with 403
        with self.assertRaises(IdentityError) as ctx_t:
            asgn_svc.revision_history(self.actor_foreign_teacher, self.aid, self.stu1_id)
        self.assertEqual(ctx_t.exception.status, 403)
        # Foreign student is rejected with 403
        with self.assertRaises(IdentityError) as ctx_s:
            asgn_svc.revision_history(self.actor_foreign_stu, self.aid, self.stu1_id)
        self.assertEqual(ctx_s.exception.status, 403)

        # 3. Server reauthorization for observations (/api/essay/observations)
        eval_svc = MockEvaluationGrowthService(self.identity)
        # Authorized teacher sees both public and teacher-only notes
        t_obs = eval_svc.list_observations(self.actor_teacher, self.class_id, self.stu1_id)
        self.assertEqual(len(t_obs), 2)
        # Authorized student sees only public observations
        s_obs = eval_svc.list_observations(self.actor_stu1, self.class_id, self.stu1_id)
        self.assertEqual(len(s_obs), 1)
        self.assertEqual(s_obs[0]["is_public"], 1)
        # Student querying another student's observations is rejected with 403
        with self.assertRaises(IdentityError) as ctx_obs_s:
            eval_svc.list_observations(self.actor_stu1, self.class_id, self.stu2_id)
        self.assertEqual(ctx_obs_s.exception.status, 403)
        # Foreign teacher is rejected with 403
        with self.assertRaises(IdentityError) as ctx_obs_ft:
            eval_svc.list_observations(self.actor_foreign_teacher, self.class_id, self.stu1_id)
        self.assertEqual(ctx_obs_ft.exception.status, 403)

        # 4. Server reauthorization for inquiry activity (/api/inquiry/activity?id=...)
        inq_svc = CloudInquiryService(self.identity)
        # Authorized teacher succeeds
        t_act = inq_svc.get_activity(self.actor_teacher, self.act_id)
        self.assertTrue(t_act["is_teacher"])
        # Authorized student succeeds
        s_act = inq_svc.get_activity(self.actor_stu1, self.act_id)
        self.assertFalse(s_act["is_teacher"])
        # Foreign teacher is rejected with 403
        with self.assertRaises(IdentityError) as ctx_inq_t:
            inq_svc.get_activity(self.actor_foreign_teacher, self.act_id)
        self.assertEqual(ctx_inq_t.exception.status, 403)
        # Foreign student is rejected with 403
        with self.assertRaises(IdentityError) as ctx_inq_s:
            inq_svc.get_activity(self.actor_foreign_stu, self.act_id)
        self.assertEqual(ctx_inq_s.exception.status, 403)

        # 5. Server reauthorization for inquiry file download (/api/inquiry/file-download?file_id=...)
        inq_svc._storage_blobs["file_report_pdf"] = b"%PDF-1.4 test report bytes"
        # Authorized teacher succeeds
        t_bytes, _, _, _ = inq_svc.get_group_file(self.actor_teacher, "file_report_pdf")
        self.assertEqual(t_bytes, b"%PDF-1.4 test report bytes")
        # Authorized group student (Alice in grp_1) succeeds
        s_bytes, _, _, _ = inq_svc.get_group_file(self.actor_stu1, "file_report_pdf")
        self.assertEqual(s_bytes, b"%PDF-1.4 test report bytes")
        # Foreign teacher is rejected with 403
        with self.assertRaises(IdentityError) as ctx_file_t:
            inq_svc.get_group_file(self.actor_foreign_teacher, "file_report_pdf")
        self.assertEqual(ctx_file_t.exception.status, 403)
        # Foreign student is rejected with 403
        with self.assertRaises(IdentityError) as ctx_file_s:
            inq_svc.get_group_file(self.actor_foreign_stu, "file_report_pdf")
        self.assertEqual(ctx_file_s.exception.status, 403)

        # 6. Server reauthorization for general tasks
        classroom_mock = type("MockClassroom", (), {})()
        task_svc = TasksAnnouncementsService(self.identity, classroom_mock)
        # Authorized teacher succeeds on teacher route: /api/essay/general-task-records
        t_recs = task_svc.get_general_task_records(self.actor_teacher, self.task_id)
        self.assertEqual(len(t_recs["records"]), 1)
        # Foreign teacher is rejected with 403
        with self.assertRaises(IdentityError) as ctx_task_ft:
            task_svc.get_general_task_records(self.actor_foreign_teacher, self.task_id)
        self.assertEqual(ctx_task_ft.exception.status, 403)
        # Student cannot access teacher class-wide records inspection route
        with self.assertRaises(IdentityError) as ctx_task_s:
            task_svc.get_general_task_records(self.actor_stu1, self.task_id)
        self.assertEqual(ctx_task_s.exception.status, 403)

        # Authorized student succeeds on student-dedicated route: /api/essay/general-tasks?class_id=...
        s_tasks = task_svc.get_general_tasks(self.actor_stu1, self.class_id)
        self.assertEqual(len(s_tasks), 1)
        self.assertEqual(s_tasks[0]["record"]["student_id"], self.stu1_id)
        self.assertNotIn(self.stu2_id, json.dumps(s_tasks[0]["record"]))
        # Foreign student accessing other class is rejected
        with self.assertRaises(IdentityError) as ctx_task_fs:
            task_svc.get_general_tasks(self.actor_foreign_stu, self.class_id)
        self.assertEqual(ctx_task_fs.exception.status, 403)

        # 7. Actual HTTP route dispatch verification
        from cloud.tasks_announcements_routes import dispatch_tasks_announcements_route
        settings = type("Settings", (), {"public_origin": "https://school.kr"})()

        class MockHandler:
            def __init__(self, command, path, cookie=""):
                self.command = command
                self.path = path
                self.headers = {}
                self._cookie = cookie
                self.status = None
                self.response = None
            def cookie_value(self):
                return self._cookie
            def send_json(self, status, payload):
                self.status = status
                self.response = payload
            def identity_error(self, err):
                self.status = getattr(err, "status", 500)
                self.response = {"error": str(err), "code": getattr(err, "code", "SERVER_ERROR")}

        mock_id_prov = type("IdProv", (), {
            "session": lambda _, c: self.actor_teacher if c == "t_cookie" else (self.actor_stu1 if c == "s_cookie" else None)
        })()

        # Student GET /api/essay/general-tasks -> 200 OK with only own record
        h_s = MockHandler("GET", f"/api/essay/general-tasks?class_id={self.class_id}", cookie="s_cookie")
        matched_s = dispatch_tasks_announcements_route(
            h_s, "/api/essay/general-tasks",
            settings=settings,
            identity_provider=lambda: mock_id_prov,
            tasks_announcements_provider=lambda: task_svc
        )
        self.assertTrue(matched_s)
        self.assertEqual(h_s.status, 200)
        self.assertEqual(h_s.response[0]["record"]["student_id"], self.stu1_id)

        # Student GET /api/essay/general-task-records -> 403 Forbidden
        h_s_rec = MockHandler("GET", f"/api/essay/general-task-records?task_id={self.task_id}", cookie="s_cookie")
        matched_s_rec = dispatch_tasks_announcements_route(
            h_s_rec, "/api/essay/general-task-records",
            settings=settings,
            identity_provider=lambda: mock_id_prov,
            tasks_announcements_provider=lambda: task_svc
        )
        self.assertTrue(matched_s_rec)
        self.assertEqual(h_s_rec.status, 403)

        # Teacher GET /api/essay/general-task-records -> 200 OK
        h_t_rec = MockHandler("GET", f"/api/essay/general-task-records?task_id={self.task_id}", cookie="t_cookie")
        matched_t_rec = dispatch_tasks_announcements_route(
            h_t_rec, "/api/essay/general-task-records",
            settings=settings,
            identity_provider=lambda: mock_id_prov,
            tasks_announcements_provider=lambda: task_svc
        )
        self.assertTrue(matched_t_rec)
        self.assertEqual(h_t_rec.status, 200)


    def test_cloud_malformed_game_records_skip_only_that_item(self):
        """A game record with a non-numeric sequence/score must not break the whole timeline."""
        for i, bad in enumerate((None, "abc", "", float("inf"))):
            self.db.collection("gameActivityLogs").document(f"game_bad_{i}").set({
                "id": f"game_bad_{i}", "class_id": self.class_id, "student_id": self.stu1_id,
                "game_id": "fraction_blitz", "event_type": "play", "sequence": bad,
                "details": {}, "created_at": "2026-10-14T15:00:00Z"
            })
        self.db.collection("gameContentSessions").document("sess_ok").set({
            "id": "sess_ok", "class_id": self.class_id, "status": "completed",
            "set_id": "set_ok", "game_id": "question-quiz", "mode": "solo",
        })
        self.db.collection("gameContentSets").document("set_ok").set({
            "id": "set_ok", "class_id": self.class_id,
            "items": [{"source_problem_id": "pr_ok", "title": "문항", "subject": "과학"}],
        })
        for i, bad in enumerate((None, "abc", "")):
            self.db.collection("gameContentProgress").document(f"prog_bad_{i}").set({
                "id": f"prog_bad_{i}", "class_id": self.class_id, "student_id": self.stu1_id,
                "session_id": "sess_ok", "problem_id": "pr_ok", "score": bad, "max_score": 5,
                "attempts": 1, "solved": False, "updated_at": "2026-10-14T16:00:00Z",
            })
        self.db.collection("gameContentProgress").document("prog_bad_attempts").set({
            "id": "prog_bad_attempts", "class_id": self.class_id, "student_id": self.stu1_id,
            "session_id": "sess_ok", "problem_id": "pr_ok", "score": 3, "max_score": 5,
            "attempts": "abc", "solved": True, "updated_at": "2026-10-14T16:10:00Z",
        })
        self.db.collection("gameContentProgress").document("prog_good").set({
            "id": "prog_good", "class_id": self.class_id, "student_id": self.stu1_id,
            "session_id": "sess_ok", "problem_id": "pr_ok", "score": 3, "max_score": 5,
            "attempts": 1, "solved": True, "updated_at": "2026-10-14T16:30:00Z",
        })

        res = self.svc.get_growth_timeline(self.actor_teacher, self.class_id, self.stu1_id)
        sources = [it["source_id"] for it in res["items"] if it["source_type"] == "game_event"]
        self.assertEqual(sources, ["game_log_1"])
        verified = [it["source_id"] for it in res["items"] if it["source_type"] == "verified_game_content"]
        self.assertEqual(verified, ["prog_good"])


# ==============================================================================
# Local SQLite Growth Timeline Test Cases
# ==============================================================================

class LocalGrowthTimelineTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_essay.sqlite3"
        self.service = EssayService(self.db_path)
        from 서버.inquiry_service import InquiryService
        self.inquiry_service = InquiryService(str(self.db_path))

        # Seed local SQLite data
        with self.service.connection() as db:
            now = datetime.now(timezone.utc).isoformat()
            db.execute("INSERT INTO users(id, role, display_name, status, created_at) VALUES ('t_local', 'teacher', '김선생', 'active', ?)", (now,))
            db.execute("INSERT INTO users(id, role, display_name, status, created_at) VALUES ('t_co', 'teacher', '이선생', 'active', ?)", (now,))
            db.execute("INSERT INTO users(id, role, display_name, status, created_at) VALUES ('s_local1', 'student', '김학생', 'active', ?)", (now,))
            db.execute("INSERT INTO users(id, role, display_name, status, created_at) VALUES ('s_local2', 'student', '박학생', 'active', ?)", (now,))
            db.execute("INSERT INTO users(id, role, display_name, status, created_at) VALUES ('t_foreign', 'teacher', '다른선생', 'active', ?)", (now,))
            db.execute("INSERT INTO users(id, role, display_name, status, created_at) VALUES ('s_foreign', 'student', '다른학생', 'active', ?)", (now,))

            db.execute("INSERT INTO classes(id, teacher_id, name, status, created_at) VALUES ('c1', 't_local', '4학년 2반', 'active', ?)", (now,))
            db.execute("INSERT INTO class_members(class_id, student_id, number, status, joined_at) VALUES ('c1', 's_local1', '5', 'active', ?)", (now,))
            db.execute("INSERT INTO class_members(class_id, student_id, number, status, joined_at) VALUES ('c1', 's_local2', '6', 'active', ?)", (now,))

            # Co-teacher grant with subject restriction to "과학"
            db.execute(
                "INSERT INTO class_teacher_grants(class_id, teacher_id, subjects, actions, expires, revoked, revision, updated_by, updated_at) VALUES ('c1', 't_co', '[\"과학\"]', '[\"read\", \"grade\"]', NULL, 0, 1, 't_local', ?)",
                (now,)
            )

            # Problems & Assignments & Answers
            db.execute("INSERT INTO problems(id, author_id, title, subject, body, created_at, updated_at) VALUES ('p1', 't_local', '증발과 끓음의 차이', '과학', '설명하시오', ?, ?)", (now, now))
            db.execute("INSERT INTO assignments(id, class_id, problem_id, status, created_at) VALUES ('as1', 'c1', 'p1', 'published', ?)", (now,))
            db.execute("INSERT INTO answers(id, assignment_id, student_id, submission_status) VALUES ('ans1', 'as1', 's_local1', 'submitted')")
            db.execute("INSERT INTO answer_versions(id, answer_id, version, body, saved_at) VALUES ('v1', 'ans1', 1, '끓음은 100도에서 일어나고 증발은 모든 온도에서 일어납니다.', '2026-10-14T09:00:00Z')")
            db.execute("INSERT INTO grading_results(id, answer_version_id, confirmed, total_score, level, created_at, updated_at) VALUES ('g1', 'v1', 1, 5, '잘함', '2026-10-14T10:00:00Z', ?)", (now,))
            db.execute("INSERT INTO feedback(id, grading_id, body, public, created_at, updated_at) VALUES ('fb1', 'g1', '공개 피드백: 아주 훌륭한 설명입니다.', 1, ?, ?)", (now, now))

            # Observations (1 public, 1 private)
            db.execute("INSERT INTO observations(id, teacher_id, class_id, student_id, note_text, is_public, observed_at, created_at) VALUES ('obs1', 't_local', 'c1', 's_local1', '모둠 활동에 적극적임', 1, '2026-10-15T11:00:00Z', ?)", (now,))
            db.execute("INSERT INTO observations(id, teacher_id, class_id, student_id, note_text, is_public, observed_at, created_at) VALUES ('obs2', 't_local', 'c1', 's_local1', '비공개 메모', 0, '2026-10-15T11:30:00Z', ?)", (now,))

            # Inquiry tables and data
            db.execute("INSERT INTO inquiry_activities(id, class_id, teacher_id, title, learning_goal, entry_code, created_at, updated_at) VALUES ('inq1', 'c1', 't_local', '상태변화 탐구실', '증발 탐구', 'CODE1', ?, ?)", (now, now))
            db.execute("INSERT INTO inquiry_groups(id, activity_id, name, created_at) VALUES ('grp1', 'inq1', '푸른 모둠', ?)", (now,))
            db.execute("INSERT INTO inquiry_group_members(id, group_id, activity_id, student_id, created_at, updated_at) VALUES ('gm1', 'grp1', 'inq1', 's_local1', ?, ?)", (now, now))
            db.execute("INSERT INTO inquiry_exit_tickets(id, activity_id, group_id, student_id, my_contribution, learned_new, remaining_questions, submitted_at) VALUES ('et1', 'inq1', 'grp1', 's_local1', '비교 관찰 수행', '표면에서 일어남', '기포는 왜 생길까?', '2026-10-16T10:00:00Z')")
            db.execute("INSERT INTO inquiry_files(id, activity_id, group_id, class_id, file_name, file_type, file_size, sha256, uploader_id, uploader_name, status, created_at, file_blob) VALUES ('f1', 'inq1', 'grp1', 'c1', '모둠결과.pdf', 'pdf', 4096, 'sha1', 's_local2', '박학생', 'active', '2026-10-16T11:00:00Z', ?)", (sqlite3.Binary(b"%PDF-1.4 sample content"),))

            # Game Activity Log
            db.execute("INSERT INTO game_activity_logs(id, game_id, class_id, student_id, event_type, details, sequence, created_at) VALUES ('glog1', 'donut', 'c1', 's_local1', 'game_finish', '{\"score\":88,\"level\":2}', 1, '2026-10-17T14:00:00Z')")

            # General Tasks (1A)
            db.execute("INSERT INTO general_tasks(id, class_id, author_id, title, description, status, created_at, updated_at) VALUES ('gt1', 'c1', 't_local', '실험 도구 정리', '정리 확인', 'published', ?, ?)", (now, now))
            db.execute("INSERT INTO general_task_records(id, task_id, class_id, student_id, status, completed_at, verified_at, revision, created_at, updated_at) VALUES ('gtr1', 'gt1', 'c1', 's_local1', 'verified', '2026-10-18T09:00:00Z', '2026-10-18T09:30:00Z', 1, ?, ?)", (now, now))

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_local_teacher_timeline_aggregation(self):
        res = self.service.get_growth_timeline("t_local", "c1", "s_local1")
        self.assertEqual(res["student"]["student_name"], "김학생")
        self.assertEqual(res["student"]["student_number"], "5")

        types = {it["source_type"] for it in res["items"]}
        self.assertEqual(types, {"essay_answer", "observation", "inquiry_reflection", "inquiry_product", "game_event", "general_task"})

        # Check team product
        team_item = next(it for it in res["items"] if it["source_type"] == "inquiry_product")
        self.assertEqual(team_item["evidence_type"], "team_product")
        self.assertIn("푸른 모둠", team_item["title"])

        # Check self-report
        game_item = next(it for it in res["items"] if it["source_type"] == "game_event")
        self.assertEqual(game_item["evidence_type"], "self_report")
        self.assertEqual(game_item["verification_status"], "unconfirmed")

        # Origin paths should be valid authorized endpoints, never /교사용_프로그램/, and game events must be None
        for it in res["items"]:
            if it["source_type"] == "game_event":
                self.assertIsNone(it["origin_path"])
            else:
                self.assertIsNotNone(it["origin_path"])
                self.assertTrue(it["origin_path"].startswith("/api/"))
                self.assertNotIn("/교사용_프로그램/", it["origin_path"])

    def test_local_student_privacy_exclusion(self):
        res = self.service.get_growth_timeline("s_local1", "c1", "s_local1")
        obs_items = [it for it in res["items"] if it["source_type"] == "observation"]
        self.assertEqual(len(obs_items), 1)
        self.assertEqual(obs_items[0]["visibility"], "public")
        self.assertNotIn("비공개 메모", json.dumps(res))

        # Public feedback on v1 is visible
        ans_item = next(it for it in res["items"] if it["source_type"] == "essay_answer")
        self.assertEqual(ans_item["verification_status"], "verified")
        self.assertEqual(ans_item["details"]["evaluation"]["status"], "published")
        self.assertEqual(ans_item["details"]["evaluation"]["score"], 5)
        self.assertIn("공개 피드백", ans_item["details"]["evaluation"]["feedback"])

    def test_local_student_privacy_unconfirmed_and_private_feedback_hidden(self):
        now = datetime.now(timezone.utc).isoformat()
        with self.service.connection() as db:
            # Add version 2 with confirmed grading but private feedback (public=0)
            db.execute("INSERT INTO answer_versions(id, answer_id, version, body, saved_at) VALUES ('v2', 'ans1', 2, '2차 수정 답안입니다.', '2026-10-14T11:00:00Z')")
            db.execute("INSERT INTO grading_results(id, answer_version_id, confirmed, total_score, level, created_at, updated_at) VALUES ('g2', 'v2', 1, 5, '잘함', '2026-10-14T11:30:00Z', ?)", (now,))
            db.execute("INSERT INTO feedback(id, grading_id, body, public, created_at, updated_at) VALUES ('fb2', 'g2', '비공개 교사 의견: 다음 차시 보충 필요', 0, ?, ?)", (now, now))

        # 1. Student query: feedback.public=0 must hide score and private feedback as '미평가'
        s_res = self.service.get_growth_timeline("s_local1", "c1", "s_local1")
        v2_item = next(it for it in s_res["items"] if it["source_id"] == "v2")
        self.assertEqual(v2_item["verification_status"], "unconfirmed")
        self.assertEqual(v2_item["details"]["evaluation"]["status"], "미평가")
        self.assertIsNone(v2_item["details"]["evaluation"]["score"])
        self.assertEqual(v2_item["details"]["evaluation"]["level"], "미평가")
        self.assertEqual(v2_item["details"]["evaluation"]["feedback"], "")
        self.assertNotIn("비공개 교사 의견", json.dumps(s_res))

        # 2. Teacher query: teacher sees confirmed score and private feedback
        t_res = self.service.get_growth_timeline("t_local", "c1", "s_local1")
        t_v2 = next(it for it in t_res["items"] if it["source_id"] == "v2")
        self.assertEqual(t_v2["verification_status"], "verified")
        self.assertEqual(t_v2["details"]["evaluation"]["score"], 5)
        self.assertEqual(t_v2["details"]["evaluation"]["feedback"], "비공개 교사 의견: 다음 차시 보충 필요")

        # 3. Publish feedback (public=1): student can now see published result
        with self.service.connection() as db:
            db.execute("UPDATE feedback SET public=1 WHERE grading_id='g2'")
        s_res_pub = self.service.get_growth_timeline("s_local1", "c1", "s_local1")
        v2_item_pub = next(it for it in s_res_pub["items"] if it["source_id"] == "v2")
        self.assertEqual(v2_item_pub["verification_status"], "verified")
        self.assertEqual(v2_item_pub["details"]["evaluation"]["status"], "published")
        self.assertEqual(v2_item_pub["details"]["evaluation"]["score"], 5)
        self.assertIn("비공개 교사 의견", v2_item_pub["details"]["evaluation"]["feedback"])

    def test_local_student_latest_grading_revision_selected(self):
        now = datetime.now(timezone.utc).isoformat()
        with self.service.connection() as db:
            # v1 already has g1 (score 5, public=1). Add a new grading revision g3 on v1 with score 3, but public=0
            db.execute("INSERT INTO grading_results(id, answer_version_id, confirmed, total_score, level, created_at, updated_at) VALUES ('g3', 'v1', 1, 3, '보통', '2026-10-14T12:00:00Z', ?)", (now,))
            db.execute("INSERT INTO feedback(id, grading_id, body, public, created_at, updated_at) VALUES ('fb3', 'g3', '재채점 비공개 의견', 0, ?, ?)", (now, now))

        # Student query: must select newest grading record (g3) by rowid DESC LIMIT 1.
        # Since g3 has public=0, it should be masked as '미평가', never leaking the older g1 score
        s_res = self.service.get_growth_timeline("s_local1", "c1", "s_local1")
        v1_items = [it for it in s_res["items"] if it["source_id"] == "v1"]
        self.assertEqual(len(v1_items), 1, "Must not duplicate items when multiple grading records exist")
        self.assertEqual(v1_items[0]["verification_status"], "unconfirmed")
        self.assertEqual(v1_items[0]["details"]["evaluation"]["status"], "미평가")
        self.assertIsNone(v1_items[0]["details"]["evaluation"]["score"])
        self.assertEqual(v1_items[0]["details"]["evaluation"]["feedback"], "")

        # Teacher query sees newest grade (g3) score 3
        t_res = self.service.get_growth_timeline("t_local", "c1", "s_local1")
        t_v1_items = [it for it in t_res["items"] if it["source_id"] == "v1"]
        self.assertEqual(len(t_v1_items), 1)
        self.assertEqual(t_v1_items[0]["details"]["evaluation"]["score"], 3)
        self.assertEqual(t_v1_items[0]["details"]["evaluation"]["feedback"], "재채점 비공개 의견")

        # When g3 is published (public=1), student sees newest score 3 (not old score 5)
        with self.service.connection() as db:
            db.execute("UPDATE feedback SET public=1 WHERE grading_id='g3'")
        s_res_pub = self.service.get_growth_timeline("s_local1", "c1", "s_local1")
        v1_pub = next(it for it in s_res_pub["items"] if it["source_id"] == "v1")
        self.assertEqual(v1_pub["verification_status"], "verified")
        self.assertEqual(v1_pub["details"]["evaluation"]["status"], "published")
        self.assertEqual(v1_pub["details"]["evaluation"]["score"], 3)

    def test_local_co_teacher_subject_filtering(self):
        res = self.service.get_growth_timeline("t_co", "c1", "s_local1", {"subject": "과학"})
        self.assertTrue(all(it["subject"] in {"과학", "공통"} for it in res["items"]))

        with self.assertRaises(Exception):
            self.service.get_growth_timeline("t_co", "c1", "s_local1", {"subject": "미술"})

    def test_local_origin_paths_and_server_reauthorization(self):
        res = self.service.get_growth_timeline("t_local", "c1", "s_local1")
        items_by_source = {it["source_type"]: it for it in res["items"]}

        # 1. Exact path matches matching registered local endpoints
        self.assertEqual(
            items_by_source["essay_answer"]["origin_path"],
            "/api/essay/revision-history?assignment_id=as1&student_id=s_local1"
        )
        self.assertEqual(
            items_by_source["observation"]["origin_path"],
            "/api/essay/observations?class_id=c1&student_id=s_local1"
        )
        self.assertEqual(
            items_by_source["inquiry_reflection"]["origin_path"],
            "/api/inquiry/activity?id=inq1"
        )
        self.assertEqual(
            items_by_source["inquiry_product"]["origin_path"],
            "/api/inquiry/file-download?file_id=f1"
        )
        # Teacher view receives teacher inspection path
        self.assertEqual(
            items_by_source["general_task"]["origin_path"],
            "/api/essay/general-task-records?task_id=gt1"
        )
        self.assertIsNone(items_by_source["game_event"]["origin_path"])

        # Student view receives student-dedicated general-tasks path
        s_res = self.service.get_growth_timeline("s_local1", "c1", "s_local1")
        s_items_by_source = {it["source_type"]: it for it in s_res["items"]}
        self.assertEqual(
            s_items_by_source["general_task"]["origin_path"],
            "/api/essay/general-tasks?class_id=c1"
        )
        self.assertIsNone(s_items_by_source["game_event"]["origin_path"])

        # 2. Essay revision history reauthorization (/api/essay/revision-history)
        # Authorized teacher
        t_hist = self.service.revision_history("t_local", "as1", "s_local1")
        self.assertEqual(len(t_hist["versions"]), 1)
        # Authorized student (s_local1)
        s_hist = self.service.revision_history("s_local1", "as1", "s_local1")
        self.assertEqual(len(s_hist["versions"]), 1)
        # Foreign teacher rejected
        with self.assertRaises(Exception):
            self.service.revision_history("t_foreign", "as1", "s_local1")
        # Unauthorized student rejected from viewing another student's history
        with self.assertRaises(Exception):
            self.service.revision_history("s_local2", "as1", "s_local1")

        # 3. Observations reauthorization (/api/essay/observations)
        # Authorized teacher
        t_obs = self.service.list_observations("t_local", "c1", "s_local1")
        self.assertEqual(len(t_obs), 2)
        # Authorized student only gets public
        s_obs = self.service.list_observations("s_local1", "c1", "s_local1")
        self.assertEqual(len(s_obs), 1)
        self.assertEqual(s_obs[0]["is_public"], 1)
        # Foreign teacher rejected
        with self.assertRaises(Exception):
            self.service.list_observations("t_foreign", "c1", "s_local1")

        # 4. Inquiry activity reauthorization (/api/inquiry/activity?id=...)
        # Authorized teacher
        t_act = self.inquiry_service.get_activity("t_local", "inq1")
        self.assertTrue(t_act["is_teacher"])
        # Authorized student
        s_act = self.inquiry_service.get_activity("s_local1", "inq1")
        self.assertFalse(s_act["is_teacher"])
        # Foreign teacher rejected
        with self.assertRaises(Exception):
            self.inquiry_service.get_activity("t_foreign", "inq1")
        # Foreign student rejected
        with self.assertRaises(Exception):
            self.inquiry_service.get_activity("s_foreign", "inq1")

        # 5. Inquiry file download reauthorization (/api/inquiry/file-download?file_id=...)
        # Authorized teacher
        t_bytes, _, _, _ = self.inquiry_service.get_group_file("t_local", "f1")
        self.assertEqual(t_bytes, b"%PDF-1.4 sample content")
        # Authorized group member student
        s_bytes, _, _, _ = self.inquiry_service.get_group_file("s_local1", "f1")
        self.assertEqual(s_bytes, b"%PDF-1.4 sample content")
        # Foreign teacher rejected
        with self.assertRaises(Exception):
            self.inquiry_service.get_group_file("t_foreign", "f1")
        # Foreign student rejected
        with self.assertRaises(Exception):
            self.inquiry_service.get_group_file("s_foreign", "f1")

        # 6. General task records reauthorization (/api/essay/general-task-records?task_id=...)
        # Authorized teacher
        t_recs = self.service.get_general_task_records("t_local", "gt1")
        self.assertEqual(len(t_recs["records"]), 1)
        # Foreign teacher rejected
        with self.assertRaises(Exception):
            self.service.get_general_task_records("t_foreign", "gt1")
        # Student rejected
        with self.assertRaises(Exception):
            self.service.get_general_task_records("s_local1", "gt1")

        # Authorized student succeeds on student-dedicated route: /api/essay/general-tasks?class_id=...
        s_tasks = self.service.get_general_tasks("s_local1", class_id="c1")
        self.assertEqual(len(s_tasks), 1)
        self.assertEqual(s_tasks[0]["record"]["student_id"], "s_local1")
        self.assertNotIn("s_local2", json.dumps(s_tasks[0]["record"]))
        # Foreign student accessing other class is rejected
        with self.assertRaises(Exception):
            self.service.get_general_tasks("s_foreign", class_id="c1")

        # 7. Actual HTTP route dispatch verification for local essay_api
        import hashlib, time
        from 서버 import essay_api
        old_store = essay_api._store
        try:
            essay_api._store = self.service
            token_s = "tok_student_1"
            token_t = "tok_teacher_1"
            with self.service.connection() as db:
                db.execute(
                    "INSERT INTO essay_sessions(token_hash, user_id, expires) VALUES (?, ?, ?)",
                    (hashlib.sha256(token_s.encode()).hexdigest(), "s_local1", time.time() + 3600)
                )
                db.execute(
                    "INSERT INTO essay_sessions(token_hash, user_id, expires) VALUES (?, ?, ?)",
                    (hashlib.sha256(token_t.encode()).hexdigest(), "t_local", time.time() + 3600)
                )

            class LocalMockHandler:
                def __init__(self, command, path, cookie=""):
                    self.command = command
                    self.path = path
                    self.headers = {"Cookie": f"essay_session={cookie}"} if cookie else {}
                    self.status = None
                    self.payload = None
                def json_response(self, status, payload):
                    self.status = status
                    self.payload = payload
                def same_origin(self):
                    return True
                def local_teacher(self):
                    return True

            # Student GET /api/essay/general-tasks?class_id=c1 -> 200 OK with only own record
            h_s = LocalMockHandler("GET", "/api/essay/general-tasks?class_id=c1", cookie=token_s)
            handled_s = essay_api.dispatch(h_s)
            self.assertTrue(handled_s)
            self.assertEqual(h_s.status, 200)
            self.assertEqual(h_s.payload[0]["record"]["student_id"], "s_local1")
            self.assertNotIn("s_local2", json.dumps(h_s.payload[0]["record"]))

            # Student GET /api/essay/general-task-records?task_id=gt1 -> 403 Forbidden
            h_s_rec = LocalMockHandler("GET", "/api/essay/general-task-records?task_id=gt1", cookie=token_s)
            handled_s_rec = essay_api.dispatch(h_s_rec)
            self.assertTrue(handled_s_rec)
            self.assertEqual(h_s_rec.status, 403)

            # Teacher GET /api/essay/general-task-records?task_id=gt1 -> 200 OK
            h_t_rec = LocalMockHandler("GET", "/api/essay/general-task-records?task_id=gt1", cookie=token_t)
            handled_t_rec = essay_api.dispatch(h_t_rec)
            self.assertTrue(handled_t_rec)
            self.assertEqual(h_t_rec.status, 200)
            self.assertEqual(len(h_t_rec.payload["records"]), 1)
        finally:
            essay_api._store = old_store


if __name__ == "__main__":
    unittest.main()
