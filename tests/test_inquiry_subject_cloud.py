"""O8: an inquiry activity stores its subject (online / Firestore edition).

The service keeps ``subject`` on the activity document (default "과학"), and the
growth timeline reads it, so a social-studies inquiry is recorded as "사회".
Uses the existing in-memory fakes of tests/test_firebase_inquiry.py and
tests/test_growth_timeline.py without changing them.
"""
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from cloud.growth_timeline import GrowthTimelineService
from cloud.identity import IdentityError
from cloud.inquiry_service import CloudInquiryService
from tests.test_firebase_inquiry import (
    FakeDocRef,
    FakeFirestore,
    FakeIdentityService,
    FakeStorageBucket,
)
from tests.test_growth_timeline import MockFirestore, MockIdentityService
from cloud.config import Settings

UPDATE_KEYS_WITHOUT_SUBJECT = {
    "title", "learning_goal", "guide", "expected_duration", "stages", "mission_config", "updated_at",
}


class CloudInquirySubjectServiceTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeFirestore()
        settings = Settings.load({
            "THINKGROW_ENV": "cloud",
            "GCLOUD_PROJECT": "synthetic-test-proj",
            "THINKGROW_PUBLIC_ORIGIN": "https://test.invalid",
            "THINKGROW_SERVICE_STATE": "active",
        })
        self.identity = FakeIdentityService(self.db, settings)
        self.service = CloudInquiryService(self.identity, storage_bucket=FakeStorageBucket())
        self.teacher = {"id": "teacher_01", "role": "teacher", "name": "합성교사"}
        self.db.collection("teachers").document("teacher_01").set(
            {"id": "teacher_01", "uid": "uid_teacher_01", "name": "합성교사", "active": True})
        self.class_id = "class_syn"
        self.db.collection("classes").document(self.class_id).set(
            {"id": self.class_id, "owner_id": "teacher_01", "name": "합성반", "active": True})

    def _create(self, **extra):
        payload = {"class_id": self.class_id, "title": "합성 탐구", "learning_goal": "합성 목표"}
        payload.update(extra)
        return self.service.create_activity(self.teacher, payload)

    def _stored(self, activity_id):
        return self.db.collection("inquiryActivities").document(activity_id).get().to_dict()

    def _update(self, activity_id, **extra):
        payload = {"title": "고친 탐구", "learning_goal": "고친 목표"}
        payload.update(extra)
        calls = []
        original = FakeDocRef.update

        def recording_update(ref, data):
            if ref.path == f"inquiryActivities/{activity_id}":
                calls.append(dict(data))
            return original(ref, data)

        with mock.patch.object(FakeDocRef, "update", recording_update):
            result = self.service.update_activity(self.teacher, activity_id, payload)
        self.assertEqual(len(calls), 1)
        return result, calls[0]

    # create ------------------------------------------------------------------
    def test_create_with_subject(self):
        act = self._create(subject="사회")
        self.assertEqual(act["subject"], "사회")
        self.assertEqual(self._stored(act["id"])["subject"], "사회")

    def test_create_without_subject_defaults_to_science(self):
        act = self._create()
        self.assertEqual(self._stored(act["id"])["subject"], "과학")

    def test_create_with_unknown_subject_defaults_to_science(self):
        for value in ("물리학", "", "  ", "사회과", "SOCIAL"):
            with self.subTest(value=value):
                act = self._create(subject=value)
                self.assertEqual(self._stored(act["id"])["subject"], "과학")

    def test_create_strips_surrounding_spaces(self):
        act = self._create(subject="  바른 생활 ")
        self.assertEqual(self._stored(act["id"])["subject"], "바른 생활")

    def test_create_with_non_string_subject_defaults_to_science(self):
        for value in (None, 3, ["사회"], {"name": "사회"}, True):
            with self.subTest(value=value):
                act = self._create(subject=value)
                self.assertEqual(self._stored(act["id"])["subject"], "과학")

    def test_stored_subject_is_never_empty(self):
        for value in ("", " ", None):
            act = self._create(subject=value)
            self.assertTrue(self._stored(act["id"])["subject"])

    # update ------------------------------------------------------------------
    def test_update_with_valid_subject_changes_it(self):
        act = self._create(subject="과학")
        result, sent = self._update(act["id"], subject=" 미술 ")
        self.assertEqual(sent["subject"], "미술")
        self.assertEqual(result["subject"], "미술")
        self.assertEqual(self._stored(act["id"])["subject"], "미술")

    def test_update_without_subject_key_keeps_it_and_sends_same_dict(self):
        act = self._create(subject="사회")
        result, sent = self._update(act["id"])
        self.assertEqual(set(sent), UPDATE_KEYS_WITHOUT_SUBJECT)
        self.assertNotIn("subject", sent)
        self.assertEqual(result["subject"], "사회")
        self.assertEqual(self._stored(act["id"])["subject"], "사회")

    def test_update_with_unknown_subject_keeps_it(self):
        act = self._create(subject="사회")
        for value in ("화학", "", None, 7):
            with self.subTest(value=value):
                result, sent = self._update(act["id"], subject=value)
                self.assertNotIn("subject", sent)
                self.assertEqual(set(sent), UPDATE_KEYS_WITHOUT_SUBJECT)
                self.assertEqual(self._stored(act["id"])["subject"], "사회")

    def test_update_of_old_document_without_key_does_not_add_it(self):
        act = self._create()
        doc = self._stored(act["id"])
        doc.pop("subject", None)
        self.db.collection("inquiryActivities").document(act["id"]).set(doc)
        result, sent = self._update(act["id"])
        self.assertNotIn("subject", sent)
        self.assertNotIn("subject", self._stored(act["id"]))

    # clone -------------------------------------------------------------------
    def test_clone_keeps_subject(self):
        act = self._create(subject="음악")
        clone = self.service.clone_activity(self.teacher, act["id"])
        self.assertNotEqual(clone["id"], act["id"])
        self.assertEqual(self._stored(clone["id"])["subject"], "음악")

    def test_clone_of_old_or_unknown_subject_is_science(self):
        for stored in (None, "물리학", ""):
            with self.subTest(stored=stored):
                act = self._create()
                doc = self._stored(act["id"])
                if stored is None:
                    doc.pop("subject", None)
                else:
                    doc["subject"] = stored
                self.db.collection("inquiryActivities").document(act["id"]).set(doc)
                clone = self.service.clone_activity(self.teacher, act["id"])
                self.assertEqual(self._stored(clone["id"])["subject"], "과학")

    def test_update_leaves_other_activities_untouched(self):
        self.db.collection("classes").document("class_other").set(
            {"id": "class_other", "owner_id": "teacher_01", "name": "다른반", "active": True})
        a = self._create(subject="국어")
        b = self._create(subject="수학", title="B 탐구")
        c = self.service.create_activity(self.teacher, {
            "class_id": "class_other", "title": "C 탐구", "learning_goal": "C 목표", "subject": "미술"})
        before = {key: self._stored(key) for key in (b["id"], c["id"])}
        self._update(a["id"], subject="사회")
        self.assertEqual(self._stored(a["id"])["subject"], "사회")
        self.assertEqual({key: self._stored(key) for key in before}, before)
        self._update(a["id"], title="제목만 바꿈")
        self.assertEqual(self._stored(a["id"])["subject"], "사회")
        self.assertEqual({key: self._stored(key) for key in before}, before)

    # Leading/trailing whitespace, newlines included (str.strip), is cut off; inner spacing must match.
    def test_create_boundaries_strip_surrounding_whitespace_and_newlines(self):
        cases = {"바른생활": "과학", "국어\n": "국어", "　과학": "과학", "　사회　": "사회", "\t음악\r\n": "음악"}
        for value, expected in cases.items():
            with self.subTest(value=value):
                act = self._create(subject=value)
                self.assertEqual(self._stored(act["id"])["subject"], expected)

    def test_update_boundaries_strip_surrounding_whitespace_and_newlines(self):
        cases = {"바른생활": "사회", "국어\n": "국어", "　과학": "과학"}
        for value, expected in cases.items():
            with self.subTest(value=value):
                act = self._create(subject="사회")
                _, sent = self._update(act["id"], subject=value)
                self.assertEqual(self._stored(act["id"])["subject"], expected)
                if expected == "사회":
                    self.assertNotIn("subject", sent)

    def _update_refused(self, activity_id, actor=None, **extra):
        """Run update_activity expecting an IdentityError; returns (error, update calls sent to the activity doc)."""
        payload = {"title": "고친 탐구", "learning_goal": "고친 목표"}
        payload.update(extra)
        calls = []
        original = FakeDocRef.update

        def recording_update(ref, data):
            if ref.path == f"inquiryActivities/{activity_id}":
                calls.append(dict(data))
            return original(ref, data)

        with mock.patch.object(FakeDocRef, "update", recording_update):
            with self.assertRaises(IdentityError) as ctx:
                self.service.update_activity(actor or self.teacher, activity_id, payload)
        return ctx.exception, calls

    def test_update_of_finished_activity_is_refused_and_changes_nothing(self):
        # O26 (2026-12-04): a finished activity can no longer be edited.
        act = self._create(subject="국어")
        self.service.set_activity_status(self.teacher, act["id"], "finished")
        before = self._stored(act["id"])
        err, calls = self._update_refused(act["id"], subject="사회")
        self.assertEqual(str(err), "종료된 활동은 수정할 수 없습니다.")
        self.assertEqual(err.status, 403)
        self.assertEqual(err.code, "ACTIVITY_FINISHED")
        self.assertEqual(calls, [])
        after = self._stored(act["id"])
        self.assertEqual(after, before)
        self.assertEqual(after["subject"], "국어")
        self.assertEqual(after["status"], "finished")
        for key in ("title", "learning_goal", "updated_at"):
            self.assertEqual(after[key], before[key])

    def test_update_still_works_while_waiting_in_progress_or_paused(self):
        for status in ("waiting", "in_progress", "paused"):
            with self.subTest(status=status):
                act = self._create(subject="국어")
                if status != "waiting":
                    self.service.set_activity_status(self.teacher, act["id"], status)
                result, _ = self._update(act["id"], subject="사회")
                self.assertEqual(result["subject"], "사회")
                self.assertEqual(self._stored(act["id"])["subject"], "사회")
                self.assertEqual(self._stored(act["id"])["status"], status)

    def test_update_works_again_after_reopening_a_finished_activity(self):
        act = self._create(subject="국어")
        self.service.set_activity_status(self.teacher, act["id"], "finished")
        self.service.set_activity_status(self.teacher, act["id"], "in_progress")
        result, _ = self._update(act["id"], subject="사회")
        self.assertEqual(result["subject"], "사회")
        self.assertEqual(self._stored(act["id"])["subject"], "사회")

    def test_finished_check_comes_before_input_validation(self):
        act = self._create()
        self.service.set_activity_status(self.teacher, act["id"], "finished")
        err, calls = self._update_refused(act["id"], title="")
        self.assertEqual(str(err), "종료된 활동은 수정할 수 없습니다.")
        self.assertEqual((err.status, err.code), (403, "ACTIVITY_FINISHED"))
        self.assertEqual(calls, [])

    def test_owner_check_comes_before_finished_check(self):
        act = self._create()
        self.service.set_activity_status(self.teacher, act["id"], "finished")
        other = {"id": "teacher_02", "role": "teacher", "name": "다른교사"}
        self.db.collection("teachers").document("teacher_02").set(
            {"id": "teacher_02", "uid": "uid_teacher_02", "name": "다른교사", "active": True})
        err, calls = self._update_refused(act["id"], actor=other)
        self.assertEqual(str(err), "해당 활동에 대한 관리 권한이 없습니다.")
        self.assertEqual((err.status, err.code), (403, "ACTIVITY_ACCESS_DENIED"))
        self.assertEqual(calls, [])

    def test_clone_and_delete_of_finished_activity_still_work(self):
        act = self._create(subject="음악")
        self.service.set_activity_status(self.teacher, act["id"], "finished")
        clone = self.service.clone_activity(self.teacher, act["id"])
        self.assertNotEqual(clone["id"], act["id"])
        self.assertEqual(self._stored(clone["id"])["subject"], "음악")
        self.service.delete_activity(self.teacher, act["id"])
        self.assertFalse(self.db.collection("inquiryActivities").document(act["id"]).get().exists)
        self.assertTrue(self.db.collection("inquiryActivities").document(clone["id"]).get().exists)

    def test_clone_of_clone_keeps_subject(self):
        a = self._create(subject="사회")
        b = self.service.clone_activity(self.teacher, a["id"])
        c = self.service.clone_activity(self.teacher, b["id"])
        self.assertEqual(len({a["id"], b["id"], c["id"]}), 3)
        self.assertEqual(self._stored(c["id"])["subject"], "사회")

    # read --------------------------------------------------------------------
    def test_get_and_list_carry_subject(self):
        act = self._create(subject="도덕")
        self.assertEqual(self.service.get_activity(self.teacher, act["id"])["subject"], "도덕")
        listed = {a["id"]: a for a in self.service.list_activities(self.teacher, self.class_id)}
        self.assertEqual(listed[act["id"]]["subject"], "도덕")

    def test_old_document_has_no_subject_key_in_responses(self):
        self.db.collection("inquiryActivities").document("inq_old").set({
            "id": "inq_old", "class_id": self.class_id, "teacher_id": "teacher_01", "title": "옛 탐구",
            "learning_goal": "옛 목표", "stages": ["가", "나"], "current_stage_index": 0, "status": "waiting",
            "entry_code": "OLD234", "code_active": True, "mission_config": {}, "created_at": "2026-01-01",
        })
        self.assertNotIn("subject", self.service.get_activity(self.teacher, "inq_old"))
        listed = {a["id"]: a for a in self.service.list_activities(self.teacher, self.class_id)}
        self.assertNotIn("subject", listed["inq_old"])


class CloudInquirySubjectTimelineTests(unittest.TestCase):
    """Growth timeline of activities created through the service."""

    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.timeline = GrowthTimelineService(self.identity)
        self.inquiry = CloudInquiryService(self.identity)
        self.class_id = "c_syn"
        self.owner = {"id": "t_owner", "role": "teacher"}
        self.co_teacher = {"id": "t_social", "role": "teacher"}
        self.student_id = "s_syn"
        self.db.collection("classes").document(self.class_id).set(
            {"id": self.class_id, "owner_id": "t_owner", "name": "합성반", "active": True})
        for tid in ("t_owner", "t_social"):
            self.db.collection("teachers").document(tid).set({"id": tid, "uid": tid, "active": True})
        self.db.collection("classTeacherGrants").document(f"{self.class_id}__t_social").set({
            "teacher_id": "t_social", "class_id": self.class_id,
            "subjects": ["사회"], "actions": ["read"], "revoked": False,
        })
        self.db.collection("classMemberships").document(f"{self.class_id}__{self.student_id}").set(
            {"class_id": self.class_id, "student_id": self.student_id, "number": "1", "active": True})
        self.db.collection("students").document(self.student_id).set({"id": self.student_id, "name": "합성학생"})

        social = self.inquiry.create_activity(self.owner, {
            "class_id": self.class_id, "title": "우리 동네 탐구", "learning_goal": "목표", "subject": "사회"})
        science = self.inquiry.create_activity(self.owner, {
            "class_id": self.class_id, "title": "증발 탐구", "learning_goal": "목표"})
        self.social_id, self.science_id = social["id"], science["id"]
        self.db.collection("inquiryActivities").document("inq_old").set({
            "id": "inq_old", "class_id": self.class_id, "teacher_id": "t_owner", "title": "옛 탐구",
        })
        for act_id in (self.social_id, self.science_id, "inq_old"):
            self._seed_evidence(act_id)

    def _seed_evidence(self, act_id):
        grp = f"grp_{act_id}"
        self.db.collection("inquiryGroups").document(grp).set({"id": grp, "activity_id": act_id, "name": "모둠"})
        self.db.collection("inquiryGroupMembers").document(f"{act_id}__{self.student_id}").set(
            {"activity_id": act_id, "group_id": grp, "student_id": self.student_id})
        self.db.collection("inquiryExitTickets").document(f"{act_id}__{self.student_id}").set({
            "id": f"et_{act_id}", "activity_id": act_id, "group_id": grp, "student_id": self.student_id,
            "my_contribution": "합성 기여", "submitted_at": "2026-10-13T10:30:00Z"})
        self.db.collection("inquiryFiles").document(f"f_{act_id}").set({
            "id": f"f_{act_id}", "activity_id": act_id, "group_id": grp, "class_id": self.class_id,
            "file_name": "합성.pdf", "file_type": "pdf", "file_size": 10, "status": "active",
            "uploader_id": self.student_id, "uploaded_at": "2026-10-13T10:45:00Z"})
        self.db.collection("inquiryPersonalSummaries").document(f"ps_{act_id}").set({
            "id": f"ps_{act_id}", "activity_id": act_id, "student_id": self.student_id, "topic_id": "top_1",
            "summary_text": "합성 요약", "updated_at": "2026-10-13T11:00:00Z"})

    def _inquiry_subjects(self, actor, filters=None):
        res = self.timeline.get_growth_timeline(actor, self.class_id, self.student_id, dict(filters or {}, limit=100))
        out = {}
        for it in res["items"]:
            if it["source_type"].startswith("inquiry_"):
                act_id = it["details"]["activity_id"]
                out.setdefault(act_id, {})[it["source_type"]] = it["subject"]
        return out

    def test_three_kinds_carry_activity_subject(self):
        got = self._inquiry_subjects(self.owner)
        kinds = {"inquiry_reflection", "inquiry_product", "inquiry_personal_summary"}
        self.assertEqual(got[self.social_id], dict.fromkeys(kinds, "사회"))
        self.assertEqual(got[self.science_id], dict.fromkeys(kinds, "과학"))
        self.assertEqual(got["inq_old"], dict.fromkeys(kinds, "과학"))

    def test_subject_filter(self):
        social = self._inquiry_subjects(self.owner, {"subject": "사회"})
        self.assertEqual(set(social), {self.social_id})
        self.assertEqual(len(social[self.social_id]), 3)
        science = self._inquiry_subjects(self.owner, {"subject": "과학"})
        self.assertEqual(set(science), {self.science_id, "inq_old"})

    def test_co_teacher_with_social_only_sees_social_inquiry(self):
        got = self._inquiry_subjects(self.co_teacher)
        self.assertEqual(set(got), {self.social_id})
        self.assertEqual(len(got[self.social_id]), 3)


if __name__ == "__main__":
    unittest.main()
