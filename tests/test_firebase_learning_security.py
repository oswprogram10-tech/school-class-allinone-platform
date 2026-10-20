"""Real learning security regressions for the shared demo emulator runner.

Creates only synthetic accounts/content through the API. Direct admin mutations
are limited to exact fixture memberships/ownership, conflict markers and cleanup.
Does not launch emulators; Auth, Firestore and Storage must already be configured.
"""
import base64
from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
import threading
import traceback
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request
from urllib.parse import urlsplit
import uuid
import wave

import test_firebase_assessment_data as fixtures
from cloud.evaluation_materials import EvaluationMaterialsService
from cloud.identity import IdentityService
from cloud.learning_extensions import LearningExtensionsService


def _local_storage_configured():
    host = os.environ.get("FIREBASE_STORAGE_EMULATOR_HOST", "")
    parsed = urlsplit("http://" + host)
    return bool(host and parsed.hostname in {"127.0.0.1", "localhost", "::1"})


@unittest.skipUnless(fixtures.EMULATOR_SETTINGS is not None and _local_storage_configured(),
                     "Learning security integration requires local demo-think-grow Auth, Firestore and Storage emulators")
class FirebaseLearningSecurityIntegrationTests(unittest.TestCase):
    setUpClass = classmethod(fixtures.FirebaseAssessmentDataTests.setUpClass.__func__)
    tearDownClass = classmethod(fixtures.FirebaseAssessmentDataTests.tearDownClass.__func__)
    call = fixtures.FirebaseAssessmentDataTests.call
    _json = staticmethod(fixtures.FirebaseAssessmentDataTests._json)
    _cookie = staticmethod(fixtures.FirebaseAssessmentDataTests._cookie)
    register_teacher = fixtures.FirebaseAssessmentDataTests.register_teacher
    create_class = fixtures.FirebaseAssessmentDataTests.create_class
    create_student = fixtures.FirebaseAssessmentDataTests.create_student
    setup_problem_and_curriculum = fixtures.FirebaseAssessmentDataTests.setup_problem_and_curriculum
    _cleanup = fixtures.FirebaseAssessmentDataTests._cleanup

    def setUp(self):
        fixtures.FirebaseAssessmentDataTests.setUp(self)
        self.admin = IdentityService(self.settings)
        self.db = self.admin.db
        self.materials = EvaluationMaterialsService(self.admin)
        self.class_ids = []
        self.assignment_ids = []
        # Runs before the base fixture cleanup, while all scoping documents exist.
        self.addCleanup(self.clean_learning_extensions)

    def clean_learning_extensions(self):
        for aid in self.assignment_ids:
            for collection in ("voiceFeedbacks", "teacherVoiceFeedbacks", "peerReviewPairs", "peerReviews", "scaffoldUsageLogs"):
                for snap in self.db.collection(collection).where("assignment_id", "==", aid).stream():
                    snap.reference.delete()
                    self.assertFalse(snap.reference.get().exists)
            for snap in self.db.collection("answerMedia").where("assignment_id", "==", aid).stream():
                blob = self.materials.bucket.blob("media/" + snap.id)
                if blob.exists():
                    blob.delete()
                self.assertFalse(blob.exists())
                snap.reference.delete()
                self.assertFalse(snap.reference.get().exists)
        for cid in self.class_ids:
            for collection in ("studentProcessingPermissions", "supportProfiles", "lessons", "lessonEntryTokens"):
                for snap in self.db.collection(collection).where("class_id", "==", cid).stream():
                    snap.reference.delete()
                    self.assertFalse(snap.reference.get().exists)
            for collection in ("retentionPolicies", "classroomAiPromises"):
                ref = self.db.collection(collection).document(cid)
                ref.delete()
                self.assertFalse(ref.get().exists)
        for teacher in self.teachers:
            for snap in self.db.collection("attachments").where("owner_id", "==", teacher["id"]).stream():
                blob = self.materials.bucket.blob("attachments/" + snap.id)
                if blob.exists():
                    blob.delete()
                self.assertFalse(blob.exists())
                snap.reference.delete()
                self.assertFalse(snap.reference.get().exists)
            for snap in self.db.collection("commonFeedbackReceipts").where("owner_id", "==", teacher["id"]).stream():
                snap.reference.delete()
                self.assertFalse(snap.reference.get().exists)
            for snap in self.db.collection("problemShares").where("owner_id", "==", teacher["id"]).stream():
                snap.reference.delete()
                self.assertFalse(snap.reference.get().exists)

    def post(self, teacher_or_student, action, payload, expected=200):
        status, data, _ = self.call("/api/essay/" + action, "POST", payload, cookie=teacher_or_student["cookie"])
        self.assertEqual(status, expected, data)
        return data

    def get(self, actor, action, expected=200):
        status, data, _ = self.call("/api/essay/" + action, cookie=actor["cookie"])
        self.assertEqual(status, expected, data)
        return data

    def classroom(self, label):
        teacher = self.register_teacher(label)
        room = self.create_class(teacher)
        self.class_ids.append(room["id"])
        return teacher, room

    def assessment(self, label):
        teacher, room = self.classroom(label)
        student = self.create_student(teacher, room["id"], number="01")
        peer = self.create_student(teacher, room["id"], name="합성 동료", number="02")
        problem_id = self.setup_problem_and_curriculum(teacher)
        assignment = self.post(teacher, "assignment", {"problem_id": problem_id, "class_id": room["id"]})
        aid = assignment["id"]
        self.assignment_ids.append(aid)
        for actor, text in ((student, "Synthetic target observations"), (peer, "Synthetic peer observations")):
            self.post(actor, "answer", {"assignment_id": aid, "body": text, "submit": True, "expected_version": 0})
        return teacher, room, student, peer, aid

    def submission(self, teacher, aid, student):
        data = self.get(teacher, "submissions?assignment_id=" + aid)
        return next(s for s in data["students"] if s["student_id"] == student["id"]), data["problem"]

    def grade(self, teacher, aid, student, publish=False):
        row, problem = self.submission(teacher, aid, student)
        grade = self.post(teacher, "grade", {
            "answer_version_id": row["version"]["id"], "confirm": True,
            "scores": {r["id"]: r["max_score"] for r in problem["rubrics"]}, "feedback": "Synthetic teacher feedback",
        })
        if publish:
            self.post(teacher, "publish", {"grading_id": grade["grading_id"]})
        return grade["grading_id"], row["version"]["id"]

    def binary(self, actor, media_id, expected, content=None):
        request = urllib.request.Request(self.base + "/api/essay/media-download?id=" + media_id,
                                         headers={"Cookie": "__session=" + actor["cookie"]})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=20) as response:
                status, body, headers = response.status, response.read(), response.headers
        except urllib.error.HTTPError as error:
            status, body, headers = error.code, error.read(), error.headers
        self.assertEqual(status, expected, body[:300])
        if expected == 200:
            self.assertEqual(body, content)
            self.assertEqual(headers.get("Cache-Control"), "private, no-store")
            self.assertTrue(headers.get("Content-Type", "").startswith("audio/wav"))
        elif content:
            self.assertNotEqual(body, content)

    def revise(self, teacher, student, aid, version=1):
        self.post(teacher, "revision-guidance", {
            "assignment_id": aid, "student_id": student["id"],
            "revision_points": ["Add one observation"], "next_action": "Write a clearer explanation",
        })
        self.post(student, "revision-submit", {
            "assignment_id": aid, "expected_version": version,
            "body": "Synthetic revised observations", "reason": "Added evidence",
        })

    def allow_peer_processing(self, teacher, room, students):
        approver = self.register_teacher("learning-policy-approver")
        self.post(teacher, "retention-policy-save", {
            "class_id": room["id"], "retention_days": 30, "approver_2": approver["id"],
        })
        self.post(approver, "retention-policy-confirm", {"class_id": room["id"], "password": approver["password"]})
        for student in students:
            self.set_peer_permission(teacher, room, student, "allowed")

    def set_peer_permission(self, teacher, room, student, state):
        policy = self.get(teacher, "processing-permissions?class_id=" + room["id"])
        return self.post(teacher, "processing-save", {
            "class_id": room["id"], "student_id": student["id"], "purpose": "peer_review",
            "state": state, "evidence": "Synthetic school permission record", "policy_hash": policy["policy_hash"],
        })

    def assert_anonymous(self, payload, actors):
        text = json.dumps(payload, ensure_ascii=False)
        for actor in actors:
            for key in ("id", "name", "login", "email"):
                if actor.get(key):
                    self.assertNotIn(actor[key], text)
        for field in ("teacher_comment", "reviewer_id", "reviewee_id", "student_id", "answer_version_id", "SECRET TEACHER MEMO"):
            self.assertNotIn(field, text)

    def capture_transaction_attempts(self, failures):
        original = LearningExtensionsService._run_contended_transaction

        def run(service, callback):
            def capture(tx):
                try:
                    return callback(tx)
                except Exception as error:
                    if not hasattr(error, "status"):
                        # Test-local stack metadata only: no messages, payloads,
                        # locals, account identifiers or credentials.
                        failures.append({"type": type(error).__name__, "frames": [
                            f"{os.path.basename(frame.filename)}:{frame.lineno}:{frame.name}"
                            for frame in traceback.extract_tb(error.__traceback__)
                        ], "cause_type": type(error.__cause__).__name__ if error.__cause__ else None})
                    raise
            return original(service, capture)
        return patch.object(LearningExtensionsService, "_run_contended_transaction", run)

    def test_voice_binary_publication_regrade_version_and_membership_boundaries(self):
        teacher, room, student, peer, aid = self.assessment("learning-voice")
        other_teacher, other_room = self.classroom("learning-voice-other")
        outsider = self.create_student(other_teacher, other_room["id"])
        stream = io.BytesIO()
        with wave.open(stream, "wb") as recording:
            recording.setnchannels(1)
            recording.setsampwidth(2)
            recording.setframerate(8000)
            recording.writeframes(b"\x00\x00" * 80)
        content = stream.getvalue()
        media_payload = {"assignment_id": aid, "student_id": student["id"], "media_type": "voice_feedback",
                         "file_name": "synthetic-feedback.wav", "mime_type": "audio/wav",
                         "base64": base64.b64encode(content).decode("ascii")}
        self.post(student, "media-upload", media_payload, expected=403)
        self.post(teacher, "media-upload", {**media_payload, "student_id": outsider["id"]}, expected=403)
        media_id = self.post(teacher, "media-upload", media_payload)["media_id"]
        self.binary(student, media_id, 403, content)
        feedback = self.post(teacher, "voice-feedback-save", {
            "assignment_id": aid, "student_id": student["id"], "media_id": media_id,
            "text_alternative": "Synthetic accessible feedback",
        })
        self.assertEqual(feedback["media_id"], media_id)
        self.assertFalse(self.get(student, "voice-feedback?assignment_id=" + aid)["has_feedback"])
        gid, old_version = self.grade(teacher, aid, student)
        self.binary(student, media_id, 403, content)
        self.post(teacher, "publish", {"grading_id": gid})
        self.binary(student, media_id, 200, content)
        self.assertTrue(self.get(student, "voice-feedback?assignment_id=" + aid)["has_feedback"])
        self.binary(peer, media_id, 403, content)
        self.binary(outsider, media_id, 403, content)
        new_gid, _ = self.grade(teacher, aid, student)
        self.assertFalse(self.get(student, "voice-feedback?assignment_id=" + aid)["has_feedback"])
        self.binary(student, media_id, 403, content)
        self.post(teacher, "publish", {"grading_id": new_gid})
        self.binary(student, media_id, 200, content)
        self.revise(teacher, student, aid)
        _, current_version = self.grade(teacher, aid, student, publish=True)
        self.assertNotEqual(old_version, current_version)
        self.binary(student, media_id, 403, content)
        self.assertFalse(self.get(student, "voice-feedback?assignment_id=" + aid)["has_feedback"])
        self.post(teacher, "voice-feedback-save", {
            "assignment_id": aid, "student_id": student["id"], "media_id": media_id,
            "answer_version_id": current_version, "text_alternative": "Synthetic feedback on new answer",
        })
        self.binary(student, media_id, 200, content)
        self.db.collection("classMemberships").document(room["id"] + "__" + student["id"]).update({"active": False})
        self.binary(student, media_id, 403, content)
        self.get(student, "voice-feedback?assignment_id=" + aid, expected=403)

    def test_peer_uuid_anonymity_approval_revocation_revision_and_reassignment(self):
        teacher, room, target, reviewer, aid = self.assessment("learning-peer")
        self.allow_peer_processing(teacher, room, (target, reviewer))
        pair_payload = {"assignment_id": aid, "pairs": [{"reviewer_id": reviewer["id"], "reviewee_id": target["id"],
                                                        "alias": target["name"]}]}
        self.post(teacher, "peer-pairs-assign", pair_payload)
        task = self.get(reviewer, "peer-review-task?assignment_id=" + aid)
        self.assertTrue(task["target_has_submitted"])
        self.assertEqual(task["target_answer_body"], "Synthetic target observations")
        self.assertRegex(task["pair_id"], r"^[0-9a-f]{32}$")
        self.assert_anonymous(task, (target, reviewer, teacher))
        review_payload = {"pair_id": task["pair_id"], "feedback_text": "Synthetic encouraging peer comment"}
        review = self.post(reviewer, "peer-review-submit", review_payload)
        rid = review["review_id"]
        self.assertEqual(self.get(target, "peer-reviews-received?assignment_id=" + aid), [])
        self.post(teacher, "peer-review-moderate", {"review_id": rid, "action": "approve", "teacher_comment": "SECRET TEACHER MEMO"})
        received = self.get(target, "peer-reviews-received?assignment_id=" + aid)
        self.assertEqual(len(received), 1)
        self.assert_anonymous(received, (target, reviewer, teacher))
        self.assert_anonymous(self.get(reviewer, "peer-review-task?assignment_id=" + aid), (target, reviewer, teacher))
        for withdrawing in (reviewer, target):
            self.set_peer_permission(teacher, room, withdrawing, "withdrawn")
            self.get(reviewer, "peer-review-task?assignment_id=" + aid, expected=403)
            self.post(reviewer, "peer-review-submit", review_payload, expected=403)
            self.get(target, "peer-reviews-received?assignment_id=" + aid, expected=403)
            self.post(target, "peer-review-report", {"review_id": rid}, expected=403)
            self.set_peer_permission(teacher, room, withdrawing, "allowed")
        self.revise(teacher, target, aid)
        self.assertEqual(self.get(target, "peer-reviews-received?assignment_id=" + aid), [])
        self.post(teacher, "peer-review-moderate", {"review_id": rid, "action": "approve"}, expected=409)
        task_after = self.get(reviewer, "peer-review-task?assignment_id=" + aid)
        self.assertEqual(task_after["target_answer_body"], "Synthetic revised observations")
        self.assertIsNone(task_after["existing_review"])
        new_review = self.post(reviewer, "peer-review-submit", review_payload)
        self.post(teacher, "peer-review-moderate", {"review_id": new_review["review_id"], "action": "approve"})
        self.post(teacher, "peer-pairs-assign", pair_payload)
        new_task = self.get(reviewer, "peer-review-task?assignment_id=" + aid)
        self.assertNotEqual(task["pair_id"], new_task["pair_id"])
        self.post(reviewer, "peer-review-submit", review_payload, expected=404)
        self.assertEqual(self.get(target, "peer-reviews-received?assignment_id=" + aid), [])
        self.post(target, "peer-review-report", {"review_id": rid}, expected=403)
        self.db.collection("classMemberships").document(room["id"] + "__" + target["id"]).update({"active": False})
        self.get(reviewer, "peer-review-task?assignment_id=" + aid, expected=403)
        self.post(reviewer, "peer-review-submit", {**review_payload, "pair_id": new_task["pair_id"]}, expected=403)

    def test_common_feedback_concurrent_api_receipt_and_content_conflict(self):
        teacher, _, target, _, aid = self.assessment("learning-common")
        barrier = threading.Barrier(2)
        payload = {"assignment_id": aid, "body": "Synthetic common feedback", "request_id": uuid.uuid4().hex}
        failures = []

        def send():
            barrier.wait(timeout=5)
            return self.call("/api/essay/common-feedback", "POST", payload, cookie=teacher["cookie"])

        with self.capture_transaction_attempts(failures), ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(send) for _ in range(2)]
            results = [future.result(timeout=55) for future in futures]
        if failures:
            print("Sanitized common-feedback transaction attempts: " + json.dumps(failures), flush=True)
        for status, data, _ in results:
            self.assertEqual(status, 200, {"response": data, "exceptions": failures})
            self.assertEqual(data, {"applied": 2, "public": False})
        receipt = self.db.collection("commonFeedbackReceipts").document(teacher["id"] + "__" + payload["request_id"])
        self.assertTrue(receipt.get().exists)
        rows = self.get(teacher, "submissions?assignment_id=" + aid)["students"]
        for row in rows:
            grades = list(self.db.collection("gradingResults").where("answer_version_id", "==", row["version"]["id"]).stream())
            self.assertEqual(len(grades), 1)
            self.assertFalse(grades[0].to_dict()["public"])
            self.assertFalse(grades[0].to_dict()["confirmed"])
        self.assertIsNone(self.get(target, "detail?assignment_id=" + aid)["result"])
        self.post(teacher, "common-feedback", {**payload, "body": "Changed content"}, expected=409)

    def test_common_feedback_real_commit_conflict_rolls_back_grades_receipt_and_status(self):
        teacher, _, _, _, aid = self.assessment("learning-rollback")
        conflict_id = uuid.uuid4().hex
        marker = self.db.collection("auditLogs").document(conflict_id)
        marker.create({"actor_id": teacher["id"], "action": "synthetic-learning-conflict"})
        self.addCleanup(marker.delete)
        payload = {"assignment_id": aid, "body": "Must roll back", "request_id": uuid.uuid4().hex}
        identifiers = iter([uuid.uuid4().hex, uuid.uuid4().hex, conflict_id])
        fake_uuid = SimpleNamespace(uuid4=lambda: SimpleNamespace(hex=next(identifiers)))
        with patch("cloud.learning_extensions.uuid", fake_uuid):
            self.post(teacher, "common-feedback", payload, expected=503)
        receipt = self.db.collection("commonFeedbackReceipts").document(teacher["id"] + "__" + payload["request_id"])
        self.assertFalse(receipt.get().exists)
        for row in self.get(teacher, "submissions?assignment_id=" + aid)["students"]:
            self.assertEqual(row["grading_status"], "ungraded")
            self.assertEqual(list(self.db.collection("gradingResults").where("answer_version_id", "==", row["version"]["id"]).stream()), [])
        self.assertEqual(marker.get().to_dict()["action"], "synthetic-learning-conflict")

    def test_package_import_uses_canonical_draft_and_requires_new_learning_review(self):
        source_teacher, _, _, _, aid = self.assessment("learning-package-source")
        receiver, room = self.classroom("learning-package-importer")
        source_id = self.db.collection("assignments").document(aid).get().to_dict()["problem_id"]
        package = self.get(source_teacher, "package-export?problem_id=" + source_id)
        preview = self.post(receiver, "package-preview", {"package": package})
        imported = self.post(receiver, "package-import", {
            "package": package, "preview_hash": preview["preview_hash"], "reviewed": True,
        })
        self.assertEqual(imported["status"], "draft")
        self.assertEqual(imported["author_id"], receiver["id"])
        self.assertNotEqual(imported["id"], source_id)
        self.assertEqual(imported["learning"]["standards"], [])
        self.assertTrue(all(flag is False for flag in imported["learning"]["review"].values()))
        self.assertFalse(imported["learning"]["scaffold"]["approved"])
        self.post(receiver, "assignment", {"problem_id": imported["id"], "class_id": room["id"]}, expected=409)
        original = self.db.collection("problems").document(source_id).get().to_dict()
        self.assertTrue(all(original["learning"]["review"].values()))

    def test_problem_share_teacher_access_snapshot_import_and_withdrawal(self):
        publisher, publisher_room = self.classroom("learning-share-publisher")
        receiver, _ = self.classroom("learning-share-receiver")
        student = self.create_student(publisher, publisher_room["id"])
        source_id = self.setup_problem_and_curriculum(publisher)

        self.post(publisher, "problem-share-publish", {
            "problem_id": source_id, "rights_confirmed": True, "privacy_reviewed": True,
        })
        published = self.get(publisher, "problem-shares")
        self.assertEqual(len(published), 1)
        share_id = published[0]["id"]
        listing = self.get(receiver, "problem-shares")
        self.assertEqual(len(listing), 1)
        self.assertFalse(listing[0]["is_owner"])
        self.assertNotIn("owner_id", listing[0])
        self.assertNotIn("package", listing[0])
        self.get(student, "problem-shares", expected=403)

        detail = self.get(receiver, "problem-share-detail?id=" + share_id)
        preview = self.post(receiver, "package-preview", {"package": detail["package"]})
        imported = self.post(receiver, "package-import", {
            "package": preview["package"], "preview_hash": preview["preview_hash"], "reviewed": True,
        })
        self.assertEqual(imported["author_id"], receiver["id"])
        self.assertNotEqual(imported["id"], source_id)
        self.post(receiver, "problem-share-withdraw", {"id": share_id}, expected=404)
        self.post(publisher, "problem-share-withdraw", {"id": share_id})
        self.get(receiver, "problem-share-detail?id=" + share_id, expected=404)
        self.assertEqual(self.get(receiver, "problem-shares"), [])

    def test_shared_bundle_attachment_maps_roundtrip_in_real_firestore_and_storage(self):
        from test_firebase_stage4 import TINY_PDF
        publisher, _ = self.classroom("bundle-publisher")
        receiver, _ = self.classroom("bundle-receiver")
        first = self.setup_problem_and_curriculum(publisher)
        second = self.setup_problem_and_curriculum(publisher)
        self.post(publisher, "attachment-add", {"problem_id": first, "name": "reference.pdf",
                  "mime": "application/pdf", "base64": base64.b64encode(TINY_PDF).decode()})
        published = self.post(publisher, "problem-share-publish", {
            "problem_ids": [first, second], "rights_confirmed": True, "privacy_reviewed": True})
        share = self.db.collection("problemShares").document(published["id"]).get().to_dict()
        self.assertEqual(len(share["attachment_source_refs"]), 2)
        self.assertEqual(len(share["attachment_source_refs"][0]["attachments"]), 1)
        self.assertEqual(share["attachment_source_refs"][1], {"attachments": []})
        detail = self.get(receiver, "problem-share-detail?id=" + published["id"])
        preview = self.post(receiver, "package-preview", {"package": detail["package"]})
        imported = self.post(receiver, "package-import", {"package": detail["package"],
            "preview_hash": preview["preview_hash"], "reviewed": True, "share_id": published["id"]})
        self.assertEqual(imported["problem_count"], 2)
        attachment = imported["problems"][0]["attachments"][0]
        # The assessment fixture's JSON-only call helper deliberately discards
        # binary bodies. Read the actual authenticated HTTP bytes here.
        request = urllib.request.Request(self.base + "/api/essay/attachment?id=" + attachment["id"],
                                         headers={"Cookie": "__session=" + receiver["cookie"]})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=15) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.read(), TINY_PDF)
            self.assertIn("application/pdf", response.headers["Content-Type"])
        source = self.db.collection("problems").document(first).get().to_dict()
        self.assertNotEqual(attachment["id"], source["attachments"][0]["id"])
        self.assertEqual(imported["problems"][0]["author_id"], receiver["id"])

    def test_parallel_lesson_open_and_close_rechecks_current_owner(self):
        teacher, room = self.classroom("learning-lesson-race")
        self.create_student(teacher, room["id"])
        other = self.register_teacher("learning-new-owner")
        barrier = threading.Barrier(2)
        failures = []

        def open_lesson():
            barrier.wait(timeout=5)
            return self.call("/api/essay/lesson-open", "POST", {"class_id": room["id"]}, cookie=teacher["cookie"])

        with self.capture_transaction_attempts(failures), ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(open_lesson) for _ in range(2)]
            results = [future.result(timeout=55) for future in futures]
        if failures:
            print("Sanitized lesson-open transaction attempts: " + json.dumps(failures), flush=True)
        self.assertEqual(sorted(result[0] for result in results), [200, 409], {
            "responses": [(status, data) for status, data, _ in results], "exceptions": failures,
        })
        opened = next(data for status, data, _ in results if status == 200)
        self.assertEqual(len(list(self.db.collection("lessons").where("class_id", "==", room["id"]).stream())), 1)
        self.assertEqual(len(list(self.db.collection("lessonEntryTokens").where("class_id", "==", room["id"]).stream())), 1)
        room_ref = self.db.collection("classes").document(room["id"])
        room_ref.update({"owner_id": other["id"]})
        try:
            self.post(teacher, "lesson-close", {"id": opened["id"]}, expected=403)
            self.assertTrue(self.db.collection("lessons").document(opened["id"]).get().to_dict()["active"])
        finally:
            room_ref.update({"owner_id": teacher["id"]})
        self.post(teacher, "lesson-close", {"id": opened["id"]})


if __name__ == "__main__":
    unittest.main()
