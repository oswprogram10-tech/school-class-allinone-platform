"""Unit tests for B17 Classroom Showcase & Moderated Comments.

Safety & Scope:
- Runs completely offline without real GCP or network dependencies.
- Enforces class-scoped exhibition and teacher-gated work selection.
- Validates student isolation: only published items visible to class members; non-members blocked (403).
- Enforces comment moderation gate: pending comments are invisible to peers; only approved comments appear.
- Confirms absence of likes, stars, scores, or competitive rankings (C05).
- Tests optimistic concurrency (409) and LearningExtensions dispatcher integration.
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
from cloud.class_showcase import ClassShowcaseService, SHOWCASE_ITEMS, SHOWCASE_COMMENTS
from cloud.learning_extensions import LearningExtensionsService
from test_firebase_learning_extensions import MockFirestore, MockIdentityService


class TestClassShowcase(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.service = ClassShowcaseService(self.identity)
        self.le_service = LearningExtensionsService(self.identity, None, None, None, None)

        # Teachers
        self.teacher_id = "teacher_b17_01"
        self.teacher_actor = {"id": self.teacher_id, "role": "teacher", "name": "김교사"}
        self.db.collection("teachers").document(self.teacher_id).set({
            "uid": "uid_t_b17", "name": "김교사", "email": "kim@school.kr", "active": True
        })

        # Class
        self.class_id = "class_b17"
        self.db.collection("classes").document(self.class_id).set({
            "id": self.class_id, "name": "4학년 3반", "owner_id": self.teacher_id, "active": True, "status": "active"
        })

        # Other Class
        self.other_class_id = "class_b17_other"
        self.db.collection("classes").document(self.other_class_id).set({
            "id": self.other_class_id, "name": "4학년 4반", "owner_id": "other_teacher", "active": True, "status": "active"
        })

        # Student 1 (Author)
        self.stu1_id = "stu_b17_01"
        self.stu1_actor = {"id": self.stu1_id, "role": "student", "name": "박민수"}
        self.db.collection("students").document(self.stu1_id).set({
            "id": self.stu1_id, "name": "박민수", "number": "1", "active": True
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.stu1_id}").set({
            "class_id": self.class_id, "student_id": self.stu1_id, "number": "1", "active": True
        })

        # Student 2 (Peer Reviewer)
        self.stu2_id = "stu_b17_02"
        self.stu2_actor = {"id": self.stu2_id, "role": "student", "name": "이지은"}
        self.db.collection("students").document(self.stu2_id).set({
            "id": self.stu2_id, "name": "이지은", "number": "2", "active": True
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.stu2_id}").set({
            "class_id": self.class_id, "student_id": self.stu2_id, "number": "2", "active": True
        })

        # Outsider Student
        self.outsider_id = "stu_outsider"
        self.outsider_actor = {"id": self.outsider_id, "role": "student", "name": "최영수"}
        self.db.collection("students").document(self.outsider_id).set({
            "id": self.outsider_id, "name": "최영수", "number": "1", "active": True
        })
        self.db.collection("classMemberships").document(f"{self.other_class_id}__{self.outsider_id}").set({
            "class_id": self.other_class_id, "student_id": self.outsider_id, "number": "1", "active": True
        })

    def test_teacher_save_and_publish_item(self):
        saved = self.service.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id,
            "student_id": self.stu1_id,
            "title": "식물의 잎과 줄기 관찰 보고서",
            "content_text": "햇볕을 받은 잎은 더 짙은 초록색을 띠며 줄기도 곧게 자랐습니다.",
            "teacher_note": "꾸준한 관찰 기록과 세밀한 그림이 돋보입니다.",
            "status": "published",
        })
        self.assertEqual(saved["status"], "published")
        self.assertEqual(saved["revision"], 0)
        showcase_id = saved["id"]

        detail = self.service.get_showcase_item(self.teacher_actor, self.class_id, showcase_id)
        self.assertEqual(detail["title"], "식물의 잎과 줄기 관찰 보고서")
        self.assertEqual(detail["student_name"], "박민수")
        self.assertEqual(detail["status"], "published")

    def test_student_sees_only_published_items(self):
        # 1. Create a draft work
        draft_saved = self.service.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id,
            "student_id": self.stu1_id,
            "title": "초안 보고서",
            "content_text": "아직 검토 중인 보고서입니다.",
            "status": "draft",
        })
        draft_id = draft_saved["id"]

        # 2. Create a published work
        pub_saved = self.service.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id,
            "student_id": self.stu1_id,
            "title": "공개된 보고서",
            "content_text": "선생님이 승인하여 전시된 보고서입니다.",
            "status": "published",
        })
        pub_id = pub_saved["id"]

        # Student lists showcase items: only published item is returned
        items = self.service.list_showcase_items(self.stu2_actor, self.class_id)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], pub_id)

        # Student attempting to view draft directly gets 404 SHOWCASE_NOT_PUBLISHED
        with self.assertRaises(IdentityError) as ctx:
            self.service.get_showcase_item(self.stu2_actor, self.class_id, draft_id)
        self.assertEqual(ctx.exception.status, 404)
        self.assertEqual(ctx.exception.code, "SHOWCASE_NOT_PUBLISHED")

    def test_non_member_student_access_denied(self):
        pub_saved = self.service.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id,
            "student_id": self.stu1_id,
            "title": "학급 한정 작품",
            "content_text": "4학년 3반 친구들만 볼 수 있습니다.",
            "status": "published",
        })
        pub_id = pub_saved["id"]

        # Outsider student gets 403
        with self.assertRaises(IdentityError) as ctx:
            self.service.list_showcase_items(self.outsider_actor, self.class_id)
        self.assertEqual(ctx.exception.status, 403)
        with self.assertRaises(IdentityError) as ctx:
            self.service.get_showcase_item(self.outsider_actor, self.class_id, pub_id)
        self.assertEqual(ctx.exception.status, 403)

    def test_work_author_must_be_active_member_and_legacy_items_are_hidden(self):
        payload = {"class_id": self.class_id, "student_id": self.outsider_id,
                   "title": "외부 학생", "content_text": "합성 작품", "status": "published"}
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_showcase_item(self.teacher_actor, payload)
        self.assertEqual(ctx.exception.status, 403)
        self.db.collection(SHOWCASE_ITEMS).document("legacy_bad").set({
            "class_id": self.class_id, "student_id": self.outsider_id,
            "student_name": "다른 학급 학생", "status": "published", "content_text": "합성 자료"})
        self.assertEqual(self.service.list_showcase_items(self.stu1_actor, self.class_id), [])
        with self.assertRaises(IdentityError):
            self.service.get_showcase_item(self.stu1_actor, self.class_id, "legacy_bad")
        with self.assertRaises(IdentityError):
            self.service.update_showcase_status(self.teacher_actor, {"class_id": self.class_id,
                "showcase_id": "legacy_bad", "status": "published"})
        saved = self.service.save_showcase_item(self.teacher_actor, {"class_id": self.class_id,
            "student_id": self.stu1_id, "title": "소속 변경", "content_text": "합성 자료", "status": "published"})
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.stu1_id}").update({"active": False})
        self.assertEqual(self.service.list_showcase_items(self.stu2_actor, self.class_id), [])
        with self.assertRaises(IdentityError):
            self.service.get_showcase_item(self.stu2_actor, self.class_id, saved["id"])

    def test_portfolio_selection_uses_server_source_and_rejects_other_student(self):
        assignment_id = "assignment_b17"
        answer_id = f"{assignment_id}__{self.stu1_id}"
        self.db.collection("assignments").document(assignment_id).set({
            "class_id": self.class_id, "status": "published", "snapshot": {"title": "관찰 작품", "subject": "과학"}})
        self.db.collection("answers").document(answer_id).set({
            "id": answer_id, "student_id": self.stu1_id, "assignment_id": assignment_id})
        self.db.collection("answerVersions").document("version_b17").set({
            "id": "version_b17", "assignment_id": assignment_id, "answer_id": answer_id, "body": "학생이 쓴 원문"})
        preview = self.le_service.read(self.teacher_actor, "showcase-source-preview", {
            "class_id": [self.class_id], "student_id": [self.stu1_id], "version_id": ["version_b17"]})
        self.assertEqual(preview["content_text"], "학생이 쓴 원문")
        saved = self.service.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id, "student_id": self.stu1_id, "source_version_id": "version_b17",
            "source_digest": preview["source_digest"],
            "title": "조작된 제목", "content_text": "조작된 내용", "status": "published"})
        detail = self.service.get_showcase_item(self.stu2_actor, self.class_id, saved["id"])
        self.assertEqual(detail["title"], "관찰 작품")
        self.assertEqual(detail["content_text"], "학생이 쓴 원문")
        self.db.collection("answerVersions").document("version_b17").update({"body": "바뀐 원문"})
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_showcase_item(self.teacher_actor, {"class_id": self.class_id,
                "student_id": self.stu1_id, "source_version_id": "version_b17", "source_digest": preview["source_digest"]})
        self.assertEqual(ctx.exception.code, "SHOWCASE_SOURCE_CHANGED")
        with self.assertRaises(IdentityError):
            self.service.preview_portfolio_work(self.teacher_actor, self.class_id, self.stu2_id, "version_b17")
        self.db.collection("assignments").document(assignment_id).update({"class_id": self.other_class_id})
        with self.assertRaises(IdentityError):
            self.service.preview_portfolio_work(self.teacher_actor, self.class_id, self.stu1_id, "version_b17")

    def test_revision_concurrency_conflict(self):
        saved = self.service.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id,
            "student_id": self.stu1_id,
            "title": "버전 충돌 테스트",
            "content_text": "초기 내용",
            "status": "published",
        })
        showcase_id = saved["id"]

        # Valid update
        updated = self.service.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id,
            "showcase_id": showcase_id,
            "expected_revision": 0,
            "student_id": self.stu1_id,
            "title": "수정된 제목",
            "content_text": "수정된 내용",
            "status": "published",
        })
        self.assertEqual(updated["revision"], 1)

        # Stale revision throws 409
        with self.assertRaises(IdentityError) as ctx:
            self.service.save_showcase_item(self.teacher_actor, {
                "class_id": self.class_id,
                "showcase_id": showcase_id,
                "expected_revision": 0,  # Actual is 1
                "student_id": self.stu1_id,
                "title": "충돌 시도",
                "content_text": "충돌 내용",
            })
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual(ctx.exception.code, "SHOWCASE_REVISION_CONFLICT")

    def test_comment_submission_and_peer_isolation(self):
        pub_saved = self.service.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id,
            "student_id": self.stu1_id,
            "title": "잎 관찰 보고서",
            "content_text": "상세한 관찰 기록",
            "status": "published",
        })
        showcase_id = pub_saved["id"]

        # Student 2 submits a comment
        res = self.service.submit_comment(self.stu2_actor, {
            "class_id": self.class_id,
            "showcase_id": showcase_id,
            "content": "잎의 엽맥까지 세밀하게 그린 점이 인상 깊어요!",
        })
        self.assertEqual(res["status"], "pending")
        comment_id = res["id"]

        # Comment author (Student 2) can see their own pending comment
        author_view = self.service.get_showcase_item(self.stu2_actor, self.class_id, showcase_id)
        self.assertEqual(len(author_view["comments"]), 1)
        self.assertEqual(author_view["comments"][0]["status"], "pending")

        # Peer student (Student 1) CANNOT see the pending comment
        peer_view = self.service.get_showcase_item(self.stu1_actor, self.class_id, showcase_id)
        self.assertEqual(len(peer_view["comments"]), 0)

        # Teacher sees the pending comment
        teacher_view = self.service.get_showcase_item(self.teacher_actor, self.class_id, showcase_id)
        self.assertEqual(len(teacher_view["comments"]), 1)
        self.assertEqual(teacher_view["comments"][0]["id"], comment_id)

    def test_teacher_moderates_approve_and_reject(self):
        pub_saved = self.service.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id,
            "student_id": self.stu1_id,
            "title": "잎 관찰 보고서",
            "content_text": "상세한 관찰 기록",
            "status": "published",
        })
        showcase_id = pub_saved["id"]

        res = self.service.submit_comment(self.stu2_actor, {
            "class_id": self.class_id,
            "showcase_id": showcase_id,
            "content": "좋은 관찰 보고서입니다.",
        })
        comment_id = res["id"]

        # Teacher approves comment
        mod_res = self.service.moderate_comment(self.teacher_actor, {
            "class_id": self.class_id,
            "comment_id": comment_id,
            "action": "approve",
        })
        self.assertEqual(mod_res["status"], "approved")

        # Now all peer students in the class can see the approved comment
        peer_view = self.service.get_showcase_item(self.stu1_actor, self.class_id, showcase_id)
        self.assertEqual(len(peer_view["comments"]), 1)
        self.assertEqual(peer_view["comments"][0]["content"], "좋은 관찰 보고서입니다.")

        # Teacher hides comment
        hide_res = self.service.moderate_comment(self.teacher_actor, {
            "class_id": self.class_id,
            "comment_id": comment_id,
            "action": "hide",
        })
        self.assertEqual(hide_res["status"], "hidden")

        # Hidden comment is no longer visible to peers
        peer_view2 = self.service.get_showcase_item(self.stu1_actor, self.class_id, showcase_id)
        self.assertEqual(len(peer_view2["comments"]), 0)

    def test_no_likes_or_rankings_contract(self):
        pub_saved = self.service.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id,
            "student_id": self.stu1_id,
            "title": "점수 없는 배움 작품",
            "content_text": "순위표가 없습니다.",
            "status": "published",
        })
        showcase_id = pub_saved["id"]

        item = self.service.get_showcase_item(self.stu2_actor, self.class_id, showcase_id)
        self.assertNotIn("likes", item)
        self.assertNotIn("likes_count", item)
        self.assertNotIn("rank", item)
        self.assertNotIn("score", item)

    def test_learning_extensions_dispatcher_integration(self):
        # 1. Write: showcase-item-save
        save_res = self.le_service.write(self.teacher_actor, "showcase-item-save", {
            "class_id": self.class_id,
            "student_id": self.stu1_id,
            "title": "디스패처 전시 작품",
            "content_text": "통합 디스패처 테스트",
            "status": "published",
        })
        showcase_id = save_res["id"]
        self.assertEqual(save_res["status"], "published")

        # 2. Read: showcase-items
        items = self.le_service.read(self.stu2_actor, "showcase-items", {"class_id": [self.class_id]})
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], showcase_id)

        # 3. Write: showcase-comment-submit
        comm_res = self.le_service.write(self.stu2_actor, "showcase-comment-submit", {
            "class_id": self.class_id,
            "showcase_id": showcase_id,
            "content": "디스패처를 통한 댓글입니다.",
        })
        self.assertEqual(comm_res["status"], "pending")
        comment_id = comm_res["id"]

        # 4. Write: showcase-comment-moderate
        mod_res = self.le_service.write(self.teacher_actor, "showcase-comment-moderate", {
            "class_id": self.class_id,
            "comment_id": comment_id,
            "action": "approve",
        })
        self.assertEqual(mod_res["status"], "approved")

        # 5. Read: showcase-item-detail
        detail = self.le_service.read(self.stu1_actor, "showcase-item-detail", {
            "class_id": [self.class_id],
            "showcase_id": [showcase_id],
        })
        self.assertEqual(len(detail["comments"]), 1)
        self.assertEqual(detail["comments"][0]["content"], "디스패처를 통한 댓글입니다.")


if __name__ == "__main__":
    unittest.main()
