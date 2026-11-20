"""Unit tests for B17 Classroom Showcase & Moderated Comments.

Safety & Scope:
- Runs completely offline without real GCP or network dependencies.
- Enforces class-scoped exhibition and teacher-gated work selection.
- Validates student isolation: only published items visible to class members; non-members blocked (403).
- Enforces comment moderation gate: pending comments are invisible to peers; only approved comments appear.
- Confirms absence of likes, stars, scores, or competitive rankings (C05).
- Tests optimistic concurrency (409) and LearningExtensions dispatcher integration.
"""
from datetime import datetime, timedelta, timezone
import base64
import hashlib
import io
import sys
import unittest
import zipfile
from pathlib import Path
from unittest import mock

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

        # EXHIBIT: every new work needs an exhibition. These SHOW-era tests hang their works in one open exhibition.
        self.default_exhibition_id = "ex_default_open"
        self.db.collection("classExhibitions").document(self.default_exhibition_id).set({
            "id": self.default_exhibition_id, "class_id": self.class_id, "title": "기본 전시회", "description": "",
            "starts_on": None, "ends_on": None, "theme": "violet", "cover_media_id": None, "status": "open",
            "created_at": datetime.now(timezone.utc)})

        def hang_in_default_exhibition(service):
            save_without_exhibition = service.save_showcase_item

            def save_with_default_exhibition(actor, payload):
                if not payload.get("showcase_id") and "exhibition_id" not in payload and payload.get("class_id") == self.class_id:
                    payload = {**payload, "exhibition_id": self.default_exhibition_id}
                return save_without_exhibition(actor, payload)
            service.save_showcase_item = save_with_default_exhibition
        self.hang_in_default_exhibition = hang_in_default_exhibition
        hang_in_default_exhibition(self.service)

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
            "exhibition_id": self.default_exhibition_id,
            "student_id": self.stu1_id,
            "title": "디스패처 전시 작품",
            "content_text": "통합 디스패처 테스트",
            "status": "published",
        })
        showcase_id = save_res["id"]
        self.assertEqual(save_res["status"], "published")

        # 2. Read: showcase-items
        items = self.le_service.read(self.stu2_actor, "showcase-items", {
            "class_id": [self.class_id], "exhibition_id": [self.default_exhibition_id]})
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


# ==============================================================================
# SHOW: media attachments, teacher-authored works, archive
# ==============================================================================

import cloud.class_showcase as showcase_module
from cloud.learning_routes import dispatch_learning_route

MB = 1024 * 1024


def png_bytes(size=64):
    return (b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (8).to_bytes(4, "big") + (8).to_bytes(4, "big")
            + b"x" * max(0, size - 24))


def mp4_bytes(size):
    return (b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * (size // 256 + 1))[:size]


def pdf_bytes(size=2048):
    return b"%PDF-1.4\n" + b"0" * size + b"\n%%EOF"


def wav_bytes():
    return b"RIFF\x24\x00\x00\x00WAVE" + b"\x00" * 64


def pptx_bytes(with_svg=True):
    buffer = io.BytesIO()
    slide = ('<?xml version="1.0"?><p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
             'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:cSld><p:spTree>'
             '<p:sp><p:txBody><a:p><a:r><a:t>합성 슬라이드 제목</a:t></a:r></a:p>'
             '<a:p><a:r><a:t>본문 문단</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>')
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("ppt/slides/slide1.xml", slide)
        if with_svg:
            archive.writestr("ppt/media/image1.svg", "<svg xmlns='http://www.w3.org/2000/svg'></svg>")
    return buffer.getvalue()


class TestShowcaseMedia(unittest.TestCase):
    def setUp(self):
        TestClassShowcase.setUp(self)
        self.svc = self.service
        # A second teacher without class rights, and a second class of the same owner.
        self.db.collection("teachers").document("teacher_other").set({
            "uid": "uid_other", "name": "다른교사", "active": True})
        self.other_teacher = {"id": "teacher_other", "role": "teacher", "name": "다른교사"}
        self.db.collection("classes").document("class_b17_second").set({
            "id": "class_b17_second", "name": "4학년 5반", "owner_id": self.teacher_id, "active": True, "status": "active"})

    # -- helpers ---------------------------------------------------------------
    def upload(self, name, content, actor=None, class_id=None, **extra):
        actor = actor or self.teacher_actor
        class_id = class_id or self.class_id
        start = self.svc.upload_start(actor, {"class_id": class_id, "file_name": name, "size": len(content),
                                              "sha256": hashlib.sha256(content).hexdigest(), **extra})
        size = start["chunk_size"]
        for index in range(start["total_chunks"]):
            piece = content[index * size:(index + 1) * size]
            self.svc.upload_chunk(actor, {"session_id": start["session_id"], "chunk_index": index,
                                          "data_b64": base64.b64encode(piece).decode(),
                                          "chunk_sha256": hashlib.sha256(piece).hexdigest()})
        return self.svc.upload_complete(actor, {"session_id": start["session_id"]})

    def teacher_work(self, media_ids=(), status="published", **extra):
        return self.svc.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id, "author_kind": "teacher", "title": "선생님 작품", "content_text": "본문",
            "status": status, "upload_media_ids": list(media_ids), **extra})

    def error(self, fn, *args, **kwargs):
        with self.assertRaises(IdentityError) as ctx:
            fn(*args, **kwargs)
        return ctx.exception

    def set_status(self, sid, value):
        return self.svc.update_showcase_status(
            self.teacher_actor, {"class_id": self.class_id, "showcase_id": sid, "status": value})

    def answer_fixture(self):
        assignment_id, version_id = "assignment_show", "version_show"
        answer_id = f"{assignment_id}__{self.stu1_id}"
        self.db.collection("assignments").document(assignment_id).set({
            "class_id": self.class_id, "status": "published", "snapshot": {"title": "그림 과제", "subject": "미술"}})
        self.db.collection("answers").document(answer_id).set({
            "id": answer_id, "student_id": self.stu1_id, "assignment_id": assignment_id})
        self.db.collection("answerVersions").document(version_id).set({
            "id": version_id, "assignment_id": assignment_id, "answer_id": answer_id, "body": ""})
        self.db.collection("answerVersions").document("version_other").set({
            "id": "version_other", "assignment_id": assignment_id, "answer_id": answer_id, "body": "다른 버전"})

        def media(media_id, media_type, student_id=None, version=version_id, content=None):
            content = content or png_bytes(200)
            self.db.collection("answerMedia").document(media_id).set({
                "id": media_id, "assignment_id": assignment_id, "student_id": student_id or self.stu1_id,
                "answer_version_id": None, "media_type": media_type, "file_name": media_id + ".png",
                "mime_type": "image/png" if media_type != "voice_answer" else "audio/wav",
                "sha256": hashlib.sha256(content).hexdigest(), "byte_size": len(content),
                "storage_path": "media/" + media_id})
            self.svc.blobs["media/" + media_id] = content
            self.db.collection("answerVersionMedia").document(f"{version}__{media_id}").set({"media_id": media_id})
        media("m_draw", "drawing")
        media("m_voice", "voice_answer", content=wav_bytes())
        media("m_feedback", "voice_feedback", content=wav_bytes())
        media("m_other_student", "drawing", student_id=self.stu2_id)
        media("m_other_version", "drawing", version="version_other")
        return assignment_id, version_id

    # -- 1, 2: teacher-authored works ------------------------------------------
    def test_teacher_authored_work_is_visible_and_commentable(self):
        saved = self.svc.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id, "author_kind": "teacher", "title": "선생님 안내", "content_text": "함께 봅시다.",
            "status": "published", "media_urls": ["javascript:alert(1)"]})
        listed = self.svc.list_showcase_items(self.teacher_actor, self.class_id)
        self.assertEqual([i["author_label"] for i in listed], ["선생님"])
        student_list = self.svc.list_showcase_items(self.stu2_actor, self.class_id)
        self.assertEqual(student_list[0]["author_label"], "선생님")
        self.assertEqual(student_list[0]["author_kind"], "teacher")
        detail = self.svc.get_showcase_item(self.stu2_actor, self.class_id, saved["id"])
        self.assertEqual(detail["author_label"], "선생님")
        stored = self.db.collection(SHOWCASE_ITEMS).document(saved["id"]).get().to_dict()
        self.assertIsNone(stored["student_id"])
        self.assertEqual(stored["student_name"], "")
        comment = self.svc.submit_comment(self.stu2_actor, {
            "class_id": self.class_id, "showcase_id": saved["id"], "content": "잘 봤어요"})
        self.assertEqual(comment["status"], "pending")
        self.assertEqual(self.set_status(saved["id"], "hidden")["status"], "hidden")
        self.assertEqual(self.set_status(saved["id"], "published")["status"], "published")

    def test_teacher_authored_validation_and_edit_limits(self):
        base = {"class_id": self.class_id, "author_kind": "teacher", "status": "draft"}
        self.assertEqual(self.error(self.svc.save_showcase_item, self.teacher_actor, {**base, "content_text": "본문"}).status, 400)
        self.assertEqual(self.error(self.svc.save_showcase_item, self.teacher_actor, {**base, "title": "제목"}).status, 400)
        saved = self.svc.save_showcase_item(self.teacher_actor, {**base, "title": "제목", "content_text": "본문"})
        edit = {"class_id": self.class_id, "author_kind": "teacher", "showcase_id": saved["id"], "title": "새 제목",
                "content_text": "새 본문", "expected_revision": 0, "status": "published"}
        self.assertEqual(self.svc.save_showcase_item(self.teacher_actor, edit)["revision"], 1)
        err = self.error(self.svc.save_showcase_item, self.teacher_actor,
                         {**edit, "expected_revision": 1, "author_kind": "student", "student_id": self.stu1_id})
        self.assertEqual(err.status, 403)
        err = self.error(self.svc.save_showcase_item, self.teacher_actor,
                         {**edit, "expected_revision": 1, "upload_media_ids": ["abc"]})
        self.assertEqual(err.status, 400)
        self.assertEqual(self.error(self.svc.save_showcase_item, self.teacher_actor, {**base, "author_kind": "robot"}).status, 400)

    # -- 3: upload flow ---------------------------------------------------------
    def test_upload_flow_and_media_order(self):
        png = self.upload("그림.png", png_bytes(2 * MB + 500))
        mp4 = self.upload("영상.mp4", mp4_bytes(6 * MB))
        pdf = self.upload("문서.pdf", pdf_bytes())
        self.assertEqual((png["kind"], mp4["kind"], pdf["kind"]), ("image", "video", "document"))
        self.assertEqual(png["mime_type"], "image/png")
        self.assertEqual(pdf["mime_type"], "application/pdf")
        row = self.db.collection("classShowcaseMedia").document(png["media_id"]).get().to_dict()
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["storage_path"], "showcase-media/" + png["media_id"])
        self.assertEqual(row["sha256"], hashlib.sha256(png_bytes(2 * MB + 500)).hexdigest())
        self.assertFalse([k for k in self.svc.blobs if "quarantine" in k])
        saved = self.teacher_work([pdf["media_id"], png["media_id"], mp4["media_id"]])
        self.assertEqual(saved["media_count"], 3)
        detail = self.svc.get_showcase_item(self.stu2_actor, self.class_id, saved["id"])
        self.assertEqual([m["file_name"] for m in detail["media"]], ["문서.pdf", "그림.png", "영상.mp4"])
        self.assertNotIn("storage_path", detail["media"][0])
        self.assertNotIn("sha256", detail["media"][0])
        for media_id in (png["media_id"], mp4["media_id"], pdf["media_id"]):
            row = self.db.collection("classShowcaseMedia").document(media_id).get().to_dict()
            self.assertEqual((row["status"], row["showcase_id"]), ("active", saved["id"]))
        listed = self.svc.list_showcase_items(self.stu2_actor, self.class_id)[0]
        self.assertEqual(listed["media_count"], 3)
        self.assertEqual(listed["cover"], {"id": png["media_id"], "kind": "image"})

    def test_upload_rejections(self):
        self.assertEqual(self.error(self.upload, "그림.svg", b"<svg xmlns='x'></svg>").code, "UNSUPPORTED_EXTENSION")
        self.assertEqual(self.error(self.upload, "a.exe", b"MZ" + b"0" * 100).code, "UNSUPPORTED_EXTENSION")
        self.assertEqual(self.error(self.upload, "가짜.png", b"not a png at all " * 10).status, 400)
        self.assertEqual(self.error(self.upload, "가짜.pdf", b"PK\x03\x04" + b"0" * 100).code, "INVALID_FILE_SIGNATURE")
        self.assertEqual(self.error(self.upload, "그림.png", png_bytes(), mime_type="video/mp4").code, "MIME_MISMATCH")
        sha = "0" * 64
        start = lambda name, size, **kw: self.svc.upload_start(self.teacher_actor, {
            "class_id": self.class_id, "file_name": name, "size": size, "sha256": sha, **kw})
        self.assertEqual(self.error(start, "큰.png", 5 * MB + 1).status, 413)
        self.assertEqual(start("큰.mp4", 50 * MB)["total_chunks"], 25)
        self.assertEqual(self.error(start, "큰.mp4", 50 * MB + 1).status, 413)
        self.assertEqual(self.error(start, "큰.pdf", 5 * MB + 1).status, 413)
        for bad_name in ("../x.png", ".hidden.png", "a\\b.png", "a" * 151 + ".png", "a\nb.png"):
            self.assertEqual(self.error(start, bad_name, 100).code, "INVALID_FILENAME")
        self.assertEqual(self.error(start, "a.png", 100, sha256="zz").code, "INVALID_SHA256")
        session = start("a.png", 100)
        sid = session["session_id"]
        self.svc.upload_chunk(self.teacher_actor, {"session_id": sid, "chunk_index": 0,
                                                   "data_b64": base64.b64encode(png_bytes(100)).decode()})
        self.assertEqual(self.error(self.svc.upload_complete, self.teacher_actor, {"session_id": sid}).code, "HASH_MISMATCH")
        err = self.error(self.svc.upload_chunk, self.teacher_actor, {
            "session_id": sid, "chunk_index": 0, "data_b64": base64.b64encode(b"short").decode()})
        self.assertEqual(err.code, "CHUNK_SIZE_MISMATCH")
        err = self.error(self.svc.upload_chunk, self.teacher_actor, {
            "session_id": sid, "chunk_index": 5, "data_b64": base64.b64encode(b"x").decode()})
        self.assertEqual(err.code, "INVALID_CHUNK_INDEX")
        self.assertEqual(self.error(self.svc.upload_start, self.stu1_actor, {
            "class_id": self.class_id, "file_name": "a.png", "size": 100, "sha256": sha}).status, 403)

    def test_attachment_limits_and_foreign_pending_media(self):
        ids = [self.upload(f"p{i}.png", png_bytes(100 + i))["media_id"] for i in range(7)]
        self.assertEqual(self.error(self.teacher_work, ids).code, "SHOWCASE_MEDIA_LIMIT")
        self.assertEqual(self.error(self.teacher_work, [ids[0], ids[0]]).status, 400)
        saved = self.teacher_work(ids[:6])
        self.assertEqual(saved["media_count"], 6)
        self.assertEqual(self.error(self.teacher_work, [ids[0]]).code, "SHOWCASE_MEDIA_IN_USE")
        self.assertEqual(self.error(self.svc.discard_media, self.teacher_actor,
                                    {"class_id": self.class_id, "media_id": ids[0]}).status, 409)
        self.db.collection("classTeacherGrants").document(f"{self.class_id}__teacher_other").set({
            "actions": ["read", "assign"], "revoked": False})
        foreign = self.upload("o.png", png_bytes(120), class_id="class_b17_second")["media_id"]
        self.assertEqual(self.error(self.teacher_work, [foreign]).status, 404)
        mine = self.upload("m.png", png_bytes(130))["media_id"]
        err = self.error(self.svc.save_showcase_item, self.other_teacher, {
            "class_id": self.class_id, "author_kind": "teacher", "title": "t", "content_text": "c",
            "upload_media_ids": [mine]})
        self.assertEqual(err.status, 404)
        start = self.svc.upload_start(self.teacher_actor, {
            "class_id": self.class_id, "file_name": "s.png", "size": 100, "sha256": "0" * 64})
        data = {"session_id": start["session_id"], "chunk_index": 0, "data_b64": base64.b64encode(png_bytes(100)).decode()}
        self.assertEqual(self.error(self.svc.upload_chunk, self.other_teacher, data).status, 403)
        self.assertEqual(self.error(self.svc.upload_complete, self.other_teacher,
                                    {"session_id": start["session_id"]}).status, 403)
        self.assertEqual(self.svc.discard_media(self.teacher_actor, {"class_id": self.class_id, "media_id": mine})["status"], "deleted")
        self.assertNotIn("showcase-media/" + mine, self.svc.blobs)
        self.assertEqual(self.error(self.teacher_work, [mine]).status, 404)

    def test_expired_pending_media_and_sessions_are_swept(self):
        old = self.upload("old.png", png_bytes(150))["media_id"]
        self.db.collection("classShowcaseMedia").document(old).update(
            {"created_at": datetime.now(timezone.utc) - timedelta(hours=25)})
        stale = self.svc.upload_start(self.teacher_actor, {
            "class_id": self.class_id, "file_name": "s.png", "size": 100, "sha256": "0" * 64})
        self.db.collection("classShowcaseUploadSessions").document(stale["session_id"]).update(
            {"created_at": datetime.now(timezone.utc) - timedelta(hours=2)})
        self.svc.upload_start(self.teacher_actor, {
            "class_id": self.class_id, "file_name": "n.png", "size": 100, "sha256": "0" * 64})
        self.assertEqual(self.db.collection("classShowcaseMedia").document(old).get().to_dict()["status"], "deleted")
        self.assertNotIn("showcase-media/" + old, self.svc.blobs)
        self.assertEqual(self.db.collection("classShowcaseUploadSessions").document(
            stale["session_id"]).get().to_dict()["status"], "aborted")
        err = self.error(self.svc.upload_chunk, self.teacher_actor, {
            "session_id": stale["session_id"], "chunk_index": 0, "data_b64": "AAAA"})
        self.assertEqual(err.status, 409)

    # -- 5: quotas --------------------------------------------------------------
    def test_class_and_owner_quotas(self):
        with mock.patch.object(showcase_module, "CLASS_MEDIA_QUOTA_BYTES", 1000):
            self.upload("a.png", png_bytes(600))
            err = self.error(self.upload, "b.png", png_bytes(600))
            self.assertEqual((err.status, err.code), (413, "SHOWCASE_MEDIA_QUOTA"))
            self.upload("c.png", png_bytes(300))
        with mock.patch.object(showcase_module, "OWNER_MEDIA_QUOTA_BYTES", 1500):
            self.upload("d.png", png_bytes(600), class_id="class_b17_second")
            err = self.error(self.upload, "e.png", png_bytes(800), class_id="class_b17_second")
            self.assertEqual((err.status, err.code), (413, "SHOWCASE_MEDIA_QUOTA"))
        self.db.collection("classTeacherGrants").document(f"{self.class_id}__teacher_other").set({
            "actions": ["read", "assign"], "revoked": False})
        with mock.patch.object(showcase_module, "OWNER_MEDIA_QUOTA_BYTES", 2000):
            err = self.error(self.upload, "f.png", png_bytes(1500), actor=self.other_teacher)
            self.assertEqual(err.code, "SHOWCASE_MEDIA_QUOTA")

    # -- 6: answer media ---------------------------------------------------------
    def test_answer_media_references(self):
        assignment_id, version_id = self.answer_fixture()
        preview = self.svc.preview_portfolio_work(self.teacher_actor, self.class_id, self.stu1_id, version_id)
        self.assertEqual([m["id"] for m in preview["media"]], ["m_draw", "m_voice"])
        self.assertEqual([m["kind"] for m in preview["media"]], ["image", "audio"])
        self.assertEqual(preview["content_text"], "")
        base = {"class_id": self.class_id, "student_id": self.stu1_id, "source_version_id": version_id,
                "source_digest": preview["source_digest"], "status": "published"}
        for bad in ("m_feedback", "m_other_student", "m_other_version"):
            err = self.error(self.svc.save_showcase_item, self.teacher_actor, {**base, "answer_media_ids": [bad]})
            self.assertEqual((err.status, err.code), (403, "SHOWCASE_MEDIA_DENIED"), bad)
        self.assertEqual(self.error(self.svc.save_showcase_item, self.teacher_actor,
                                    {**base, "answer_media_ids": ["m_none"]}).status, 404)
        self.assertEqual(self.error(self.svc.save_showcase_item, self.teacher_actor, {
            "class_id": self.class_id, "author_kind": "teacher", "title": "t", "content_text": "c",
            "answer_media_ids": ["m_draw"]}).status, 400)
        self.assertEqual(self.error(self.svc.save_showcase_item, self.teacher_actor, base).status, 400)
        saved = self.svc.save_showcase_item(self.teacher_actor, {**base, "answer_media_ids": ["m_voice", "m_draw"]})
        stored = self.db.collection(SHOWCASE_ITEMS).document(saved["id"]).get().to_dict()
        self.assertEqual([(m["id"], m["source"]) for m in stored["media"]], [("m_voice", "answer"), ("m_draw", "answer")])
        self.assertNotIn("showcase-media/m_draw", self.svc.blobs)
        self.db.collection("answerMedia").document("m_new").set({
            "id": "m_new", "assignment_id": assignment_id, "student_id": self.stu1_id, "media_type": "ocr_photo",
            "file_name": "n.png", "mime_type": "image/png", "byte_size": 10, "sha256": "0" * 64,
            "answer_version_id": version_id})
        err = self.error(self.svc.save_showcase_item, self.teacher_actor, {**base, "answer_media_ids": ["m_draw"]})
        self.assertEqual(err.code, "SHOWCASE_SOURCE_CHANGED")
        self.assertEqual(len(self.svc.preview_portfolio_work(self.teacher_actor, self.class_id, self.stu1_id,
                                                              version_id)["media"]), 3)

    def test_answer_media_served_by_reference_and_gone_after_deletion(self):
        _assignment_id, version_id = self.answer_fixture()
        preview = self.svc.preview_portfolio_work(self.teacher_actor, self.class_id, self.stu1_id, version_id)
        saved = self.svc.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id, "student_id": self.stu1_id, "source_version_id": version_id,
            "source_digest": preview["source_digest"], "answer_media_ids": ["m_draw"], "status": "published"})
        read = lambda mid: self.svc.read_showcase_media(self.stu2_actor, self.class_id, saved["id"], mid)
        result = read("m_draw")
        self.assertEqual((result["content_type"], result["is_partial"]), ("image/png", False))
        self.assertEqual(result["data"], png_bytes(200))
        entry = lambda mid, kind: {"id": mid, "source": "answer", "kind": kind, "file_name": "f",
                                   "mime_type": "audio/wav", "byte_size": 10, "alt_text": ""}
        self.db.collection(SHOWCASE_ITEMS).document(saved["id"]).update({"media": [entry("m_feedback", "audio")]})
        self.assertEqual(self.error(read, "m_feedback").code, "SHOWCASE_MEDIA_GONE")
        self.db.collection(SHOWCASE_ITEMS).document(saved["id"]).update({"media": [entry("m_draw", "image")]})
        del self.svc.blobs["media/m_draw"]
        err = self.error(read, "m_draw")
        self.assertEqual((err.status, err.code), (404, "SHOWCASE_MEDIA_GONE"))
        self.svc.blobs["media/m_draw"] = png_bytes(200)
        self.assertEqual(len(read("m_draw")["data"]), 200)
        self.db.collection("answerMedia").document("m_draw").delete()
        self.assertEqual(self.error(read, "m_draw").code, "SHOWCASE_MEDIA_GONE")

    # -- 7, 8: serving ----------------------------------------------------------
    def test_serving_visibility_and_integrity(self):
        png = self.upload("그림.png", png_bytes(500))["media_id"]
        sid = self.teacher_work([png], status="draft")["id"]
        read = lambda actor, media=png: self.svc.read_showcase_media(actor, self.class_id, sid, media)

        def student_sees(expected):
            if expected:
                self.assertEqual(read(self.stu2_actor)["data"], png_bytes(500))
            else:
                self.assertEqual(self.error(read, self.stu2_actor).status, 404)
            self.assertEqual(read(self.teacher_actor)["data"], png_bytes(500))  # the teacher always can
        student_sees(False)                       # draft
        self.set_status(sid, "published")
        student_sees(True)
        self.set_status(sid, "hidden")
        student_sees(False)
        self.set_status(sid, "published")
        self.set_status(sid, "archived")
        student_sees(False)
        self.set_status(sid, "restore")           # back as hidden
        student_sees(False)
        self.set_status(sid, "published")
        student_sees(True)
        self.assertEqual(self.error(read, self.outsider_actor).status, 403)
        self.assertEqual(self.error(read, self.stu2_actor, "f" * 32).status, 404)
        self.assertEqual(self.error(self.svc.read_showcase_media, self.stu2_actor, self.class_id, "nope", png).status, 404)
        tampered = bytearray(self.svc.blobs["showcase-media/" + png])
        tampered[-1] ^= 0xFF
        self.svc.blobs["showcase-media/" + png] = bytes(tampered)
        self.assertEqual(self.error(read, self.stu2_actor).code, "SHOWCASE_MEDIA_TAMPERED")
        del self.svc.blobs["showcase-media/" + png]
        self.assertEqual(self.error(read, self.stu2_actor).status, 404)

    def test_range_responses(self):
        video = mp4_bytes(6 * MB)
        media_id = self.upload("영상.mp4", video)["media_id"]
        sid = self.teacher_work([media_id])["id"]
        read = lambda header="": self.svc.read_showcase_media(self.stu2_actor, self.class_id, sid, media_id, header)
        first = read("bytes=0-")
        self.assertTrue(first["is_partial"])
        self.assertEqual(first["range"], (0, MB - 1, len(video)))
        self.assertEqual(first["data"], video[:MB])
        self.assertEqual(read()["range"], (0, MB - 1, len(video)))
        mid = read("bytes=100-199")
        self.assertEqual((mid["range"], mid["data"]), ((100, 199, len(video)), video[100:200]))
        self.assertEqual(read("bytes=-10")["data"], video[-10:])
        for bad in (f"bytes={len(video)}-", "bytes=9-3", "bytes=abc", "bytes=-0", "items=0-1", "bytes=0-1,5-6"):
            self.assertEqual(self.error(read, bad).status, 416, bad)

    def test_range_on_a_real_bucket_pins_generation_and_verifies_once(self):
        video = mp4_bytes(6 * MB)
        bucket = FakeBucket()
        self.svc = ClassShowcaseService(self.identity, bucket_provider=lambda: bucket)
        self.hang_in_default_exhibition(self.svc)
        media_id = self.upload("영상.mp4", video)["media_id"]
        self.assertFalse(self.svc.blobs)
        row = self.db.collection("classShowcaseMedia").document(media_id).get().to_dict()
        self.assertEqual(row["storage_generation"], 1)
        sid = self.teacher_work([media_id])["id"]
        read = lambda header: self.svc.read_showcase_media(self.stu2_actor, self.class_id, sid, media_id, header)
        self.assertEqual(read("bytes=5-9")["data"], video[5:10])
        read("bytes=10-19")
        self.assertEqual(bucket.full_reads, 1)
        bucket.objects["showcase-media/" + media_id] = {"data": b"x" + video[1:], "generation": 2}
        self.assertEqual(self.error(read, "bytes=0-9").code, "SHOWCASE_MEDIA_TAMPERED")

    # -- 9: archive --------------------------------------------------------------
    def test_archive_and_restore(self):
        published = self.teacher_work()["id"]
        draft = self.teacher_work(status="draft")["id"]
        self.assertEqual(self.set_status(published, "archived")["status"], "archived")
        self.assertEqual(self.set_status(draft, "archived")["status"], "archived")
        self.assertEqual(self.svc.list_showcase_items(self.teacher_actor, self.class_id), [])
        archived = self.svc.list_showcase_items(self.teacher_actor, self.class_id, "archived")
        self.assertEqual({i["id"] for i in archived}, {published, draft})
        self.assertTrue(all(i["archived_at"] for i in archived))
        self.assertEqual(self.svc.list_showcase_items(self.stu2_actor, self.class_id), [])
        self.assertEqual(self.error(self.svc.get_showcase_item, self.stu2_actor, self.class_id, published).status, 404)
        self.assertEqual(self.error(self.svc.list_showcase_items, self.teacher_actor, self.class_id, "all").status, 400)
        self.assertEqual(self.svc.get_showcase_item(self.teacher_actor, self.class_id, published)["status"], "archived")
        self.assertEqual(self.error(self.set_status, published, "published").code, "SHOWCASE_ARCHIVED")
        self.assertEqual(self.error(self.set_status, published, "draft").status, 409)
        for actor in (self.stu2_actor, self.teacher_actor):
            self.assertEqual(self.error(self.svc.submit_comment, actor, {
                "class_id": self.class_id, "showcase_id": published, "content": "댓글"}).status, 409)
        self.assertEqual(self.error(self.svc.save_showcase_item, self.teacher_actor, {
            "class_id": self.class_id, "author_kind": "teacher", "showcase_id": published, "title": "t",
            "content_text": "c", "expected_revision": 2}).status, 409)
        self.assertEqual(self.set_status(published, "restore")["status"], "hidden")
        self.assertEqual(self.set_status(draft, "restore")["status"], "draft")
        self.assertEqual(self.svc.list_showcase_items(self.stu2_actor, self.class_id), [])
        self.assertEqual(self.error(self.set_status, published, "restore").status, 409)
        self.assertEqual(self.set_status(published, "published")["status"], "published")
        stored = self.db.collection(SHOWCASE_ITEMS).document(published).get().to_dict()
        self.assertIsNone(stored["archived_at"])

    # -- 10: media_urls ----------------------------------------------------------
    def test_media_urls_is_neither_stored_nor_returned(self):
        saved = self.svc.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id, "student_id": self.stu1_id, "title": "t", "content_text": "c",
            "status": "published", "media_urls": ["https://evil.example/x.png"]})
        stored = self.db.collection(SHOWCASE_ITEMS).document(saved["id"]).get().to_dict()
        self.assertNotIn("media_urls", stored)
        self.db.collection(SHOWCASE_ITEMS).document(saved["id"]).update({"media_urls": ["javascript:1"]})
        for actor in (self.teacher_actor, self.stu2_actor):
            self.assertNotIn("media_urls", self.svc.get_showcase_item(actor, self.class_id, saved["id"]))
            self.assertNotIn("media_urls", self.svc.list_showcase_items(actor, self.class_id)[0])
        self.assertEqual(self.svc.get_showcase_item(self.stu2_actor, self.class_id, saved["id"])["media"], [])

    # -- 11: PPTX ------------------------------------------------------------------
    def test_pptx_slides(self):
        media_id = self.upload("발표.pptx", pptx_bytes())["media_id"]
        sid = self.teacher_work([media_id])["id"]
        out = self.svc.read_showcase_slides(self.stu2_actor, self.class_id, sid, media_id)
        self.assertEqual(len(out["slides"]), 1)
        self.assertIn("합성 슬라이드 제목", out["slides"][0]["title"] + " ".join(out["slides"][0]["paragraphs"]))
        self.assertEqual(out["slides"][0]["images"], [])
        self.assertNotIn("notes", out["slides"][0])
        pdf = self.upload("문서.pdf", pdf_bytes())["media_id"]
        sid2 = self.teacher_work([pdf])["id"]
        self.assertEqual(self.error(self.svc.read_showcase_slides, self.stu2_actor, self.class_id, sid2, pdf).status, 400)

    def test_pptx_slide_limits(self):
        fake = [{"index": i, "title": f"t{i}", "paragraphs": ["p"], "notes": "secret",
                 "images": [{"name": "a.png", "mime": "image/png", "data_url": "data:image/png;base64," + "A" * 100},
                            {"name": "b.svg", "mime": "image/svg+xml", "data_url": "data:image/svg+xml;base64,AAAA"}]}
                for i in range(1, 80)]
        media_id = self.upload("발표.pptx", pptx_bytes(False))["media_id"]
        sid = self.teacher_work([media_id])["id"]
        read = lambda: self.svc.read_showcase_slides(self.teacher_actor, self.class_id, sid, media_id)
        with mock.patch.object(showcase_module, "extract_pptx_slides", return_value=fake):
            out = read()
            self.assertEqual(len(out["slides"]), 60)
            self.assertNotIn("images_truncated", out)
            self.assertTrue(all(len(s["images"]) == 1 for s in out["slides"]))
            with mock.patch.object(showcase_module, "MAX_SLIDE_IMAGE_BYTES", 500):
                out = read()
                self.assertTrue(out["images_truncated"])
                self.assertLess(sum(len(s["images"]) for s in out["slides"]), 60)
        with mock.patch.object(showcase_module, "extract_pptx_slides", side_effect=ValueError("bad")):
            err = self.error(read)
            self.assertEqual((err.status, err.code), (422, "SHOWCASE_SLIDES_UNAVAILABLE"))

    # -- 12: dispatcher -------------------------------------------------------------
    def test_dispatcher_connects_media_actions(self):
        le = self.le_service
        le.showcase = self.svc
        png = png_bytes(300)
        start = le.write(self.teacher_actor, "showcase-media-upload-start", {
            "class_id": self.class_id, "file_name": "d.png", "size": len(png), "sha256": hashlib.sha256(png).hexdigest()})
        le.write(self.teacher_actor, "showcase-media-upload-chunk", {
            "session_id": start["session_id"], "chunk_index": 0, "data_b64": base64.b64encode(png).decode()})
        done = le.write(self.teacher_actor, "showcase-media-upload-complete", {"session_id": start["session_id"]})
        gone = le.write(self.teacher_actor, "showcase-media-discard", {"class_id": self.class_id, "media_id": done["media_id"]})
        self.assertEqual(gone["status"], "deleted")
        media_id = self.upload("p.pptx", pptx_bytes(False))["media_id"]
        sid = self.teacher_work([media_id])["id"]
        slides = le.read(self.stu2_actor, "showcase-media-slides", {
            "class_id": [self.class_id], "showcase_id": [sid], "media_id": [media_id]})
        self.assertEqual(len(slides["slides"]), 1)
        le.write(self.teacher_actor, "showcase-item-status", {"class_id": self.class_id, "showcase_id": sid, "status": "archived"})
        archived = le.read(self.teacher_actor, "showcase-items", {
            "class_id": [self.class_id], "view": ["archived"], "exhibition_id": [self.default_exhibition_id]})
        self.assertEqual(archived[0]["id"], sid)
        self.assertEqual(le.read(self.teacher_actor, "showcase-items", {
            "class_id": [self.class_id], "exhibition_id": [self.default_exhibition_id]}), [])
        from cloud.learning_extensions import READ_ACTIONS, WRITE_ACTIONS, COLLECTIONS
        self.assertIn("showcase-media-slides", READ_ACTIONS)
        self.assertNotIn("showcase-media", READ_ACTIONS)
        for name in ("start", "chunk", "complete"):
            self.assertIn(f"showcase-media-upload-{name}", WRITE_ACTIONS)
        self.assertIn("showcase-media-discard", WRITE_ACTIONS)
        self.assertIn("classShowcaseMedia", COLLECTIONS)
        self.assertIn("classShowcaseUploadSessions", COLLECTIONS)

    def test_service_is_wired_to_the_materials_bucket(self):
        marker = object()
        materials = type("M", (), {"bucket": marker})()
        service = LearningExtensionsService(self.identity, None, materials, None, None)
        self.assertIs(service.showcase._bucket(), marker)


# -- fakes for the route/bucket tests -------------------------------------------

class FakeBlob:
    def __init__(self, bucket, path, generation=None):
        self.bucket, self.path, self.pinned = bucket, path, generation

    @property
    def _obj(self):
        return self.bucket.objects.get(self.path)

    def exists(self):
        return self._obj is not None

    def reload(self):
        pass

    @property
    def size(self):
        return len(self._obj["data"])

    @property
    def generation(self):
        return self._obj["generation"]

    def upload_from_string(self, data):
        self.bucket.objects[self.path] = {"data": bytes(data), "generation": 1}

    def delete(self):
        self.bucket.objects.pop(self.path, None)

    def download_as_bytes(self, start=None, end=None, **_):
        data = self._obj["data"]
        return data if start is None else data[start:end + 1]

    def open(self, *_args, **_kwargs):
        blob = self

        class Reader(io.BytesIO):
            def __init__(self):
                super().__init__(blob._obj["data"])
                blob.bucket.full_reads += 1
        return Reader()


class FakeBucket:
    def __init__(self):
        self.objects, self.full_reads = {}, 0

    def blob(self, path, generation=None):
        return FakeBlob(self, path, generation)


class FakeHandler:
    def __init__(self, path, headers=None, command="GET"):
        self.path, self.command, self.headers = path, command, headers or {}
        self.replied, self.errors = None, []

    def cookie_value(self):
        return "cookie"

    def reply(self, status, body, content_type="application/json", headers=()):
        self.replied = (status, body, content_type, dict(headers))

    def identity_error(self, error):
        self.errors.append(error)


class TestShowcaseMediaRoute(unittest.TestCase):
    def setUp(self):
        TestClassShowcase.setUp(self)
        self.svc = self.service
        self.le_service.showcase = self.svc

    def route(self, query, range_header=None):
        handler = FakeHandler("/api/essay/showcase-media?" + query, {"Range": range_header} if range_header else {})
        provider = type("P", (), {"session": lambda _s, cookie: self.actor})()
        dispatch_learning_route(handler, "/api/essay/showcase-media", settings=None,
                                identity_provider=lambda: provider, learning_provider=lambda: self.le_service)
        return handler

    upload = TestShowcaseMedia.upload

    def test_headers_for_inline_attachment_and_partial(self):
        png = self.upload("그림.png", png_bytes(300))["media_id"]
        pdf = self.upload("문서.pdf", pdf_bytes())["media_id"]
        video = mp4_bytes(6 * MB)
        mp4 = self.upload("영상.mp4", video)["media_id"]
        sid = self.svc.save_showcase_item(self.teacher_actor, {
            "class_id": self.class_id, "author_kind": "teacher", "title": "t", "content_text": "c",
            "status": "published", "upload_media_ids": [png, pdf, mp4]})["id"]
        self.actor = self.stu2_actor
        base = f"class_id={self.class_id}&showcase_id={sid}&media_id="
        status, body, ctype, headers = self.route(base + png).replied
        self.assertEqual((status, ctype), (200, "image/png"))
        self.assertTrue(headers["Content-Disposition"].startswith("inline;"))
        self.assertEqual(headers["Content-Security-Policy"], "default-src 'none'; sandbox")
        self.assertEqual(headers["Cache-Control"], "private, no-store")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Accept-Ranges"], "bytes")
        self.assertNotIn("Content-Range", headers)
        status, body, ctype, headers = self.route(base + pdf).replied
        self.assertEqual(ctype, "application/pdf")
        self.assertTrue(headers["Content-Disposition"].startswith("attachment;"))
        self.assertIn("filename*=UTF-8''%EB%AC%B8%EC%84%9C.pdf", headers["Content-Disposition"])
        status, body, ctype, headers = self.route(base + mp4, "bytes=0-").replied
        self.assertEqual((status, len(body), ctype), (206, MB, "video/mp4"))
        self.assertEqual(headers["Content-Range"], f"bytes 0-{MB - 1}/{len(video)}")
        self.assertTrue(headers["Content-Disposition"].startswith("inline;"))
        self.assertEqual(self.route(base + mp4, "bytes=999999999-").errors[0].status, 416)
        self.actor = self.outsider_actor
        self.assertEqual(self.route(base + png).errors[0].status, 403)
        post = FakeHandler("/api/essay/showcase-media", command="POST")
        self.assertFalse(dispatch_learning_route(post, "/api/essay/showcase-media", settings=None,
                                                 identity_provider=None, learning_provider=None))

    def test_chunk_action_gets_the_larger_json_limit(self):
        seen = []

        class WriteHandler(FakeHandler):
            def __init__(self, path):
                super().__init__(path, {"Origin": "https://x.test"}, "POST")

            def read_json(self, limit):
                seen.append(limit)
                return None

        settings = type("S", (), {"public_origin": "https://x.test"})()
        provider = type("P", (), {"session": lambda _s, cookie: self.teacher_actor})()
        for action in ("showcase-media-upload-chunk", "showcase-media-upload-start"):
            dispatch_learning_route(WriteHandler("/api/essay/" + action), "/api/essay/" + action, settings=settings,
                                    identity_provider=lambda: provider, learning_provider=lambda: self.le_service)
        self.assertEqual(seen, [3 * 1024 * 1024, 512 * 1024])


if __name__ == "__main__":
    unittest.main()
