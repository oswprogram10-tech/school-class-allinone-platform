"""Synthetic tests for the A09 class-time help-request queue.

Covers the cloud (Firestore) and local (SQLite) implementations:

* a student can request help for an assignment, inquiry activity, or game;
* the teacher's existing dashboard queue sees requester, class, context,
  request time, and status for that class only;
* status changes are ordered ``requested`` -> ``acknowledged`` -> ``resolved``,
  persisted with handler and time, and audited;
* repeated clicks return the existing active request and a resolved request is
  reopened by a new explicit request;
* explicit legacy ``need_help`` reflections are synthesized read-only and never
  leak the reflection note;
* a student only ever sees their own requests, and cross-class access is denied.

No production data, emulator, network, or real account is used.
"""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cloud.identity import IdentityError
from cloud.learning_extensions import LearningExtensionsService

try:
    from test_firebase_learning_extensions import (
        MockAssessmentService,
        MockFirestore,
        MockIdentityService,
        MockMaterialsService,
    )
except ImportError:
    from tests.test_firebase_learning_extensions import (
        MockAssessmentService,
        MockFirestore,
        MockIdentityService,
        MockMaterialsService,
    )


ALICE = {"id": "t_alice", "role": "teacher", "name": "김선생"}
BOB = {"id": "t_bob", "role": "teacher", "name": "박선생"}
CHARLIE = {"id": "s_charlie", "role": "student", "name": "이하늘"}
DAVID = {"id": "s_david", "role": "student", "name": "최바다"}
EVE = {"id": "s_eve", "role": "student", "name": "정별"}

SECRET_NOTE = "성찰에만 남긴 비공개 메모: 아직 증발이 어려워요."


class CloudHelpRequestQueueTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = MockIdentityService(self.db)
        self.service = LearningExtensionsService(
            self.identity,
            MockAssessmentService(self.identity),
            MockMaterialsService(self.db),
            None,
            None,
        )
        self.now = datetime.now(timezone.utc)
        self._seed()

    # ---------------------------------------------------------------- fixtures
    def _seed(self):
        for teacher in (
            {"id": "t_alice", "uid": "t_alice", "name": "김선생", "email": "alice@school.kr", "role": "teacher", "active": True},
            {"id": "t_bob", "uid": "t_bob", "name": "박선생", "email": "bob@school.kr", "role": "teacher", "active": True},
        ):
            self.db.collection("teachers").document(teacher["id"]).set(teacher)

        for room in (
            {"id": "class_1", "name": "4학년 1반", "owner_id": "t_alice", "status": "active", "active": True},
            {"id": "class_2", "name": "4학년 2반", "owner_id": "t_bob", "status": "active", "active": True},
        ):
            self.db.collection("classes").document(room["id"]).set(room)

        for student in (
            {"id": "s_charlie", "name": "이하늘", "role": "student", "active": True},
            {"id": "s_david", "name": "최바다", "role": "student", "active": True},
            {"id": "s_eve", "name": "정별", "role": "student", "active": True},
        ):
            self.db.collection("students").document(student["id"]).set(student)

        for class_id, student_id in (
            ("class_1", "s_charlie"),
            ("class_1", "s_david"),
            ("class_2", "s_eve"),
        ):
            self.db.collection("classMemberships").document(f"{class_id}__{student_id}").set({
                "class_id": class_id, "student_id": student_id, "active": True, "status": "active",
            })

        self.db.collection("assignments").document("assign_1").set({
            "id": "assign_1", "class_id": "class_1", "problem_id": "prob_1",
            "status": "published",
            "snapshot": {"id": "prob_1", "title": "증발 실험", "subject": "과학"},
        })
        self.db.collection("assignments").document("assign_2").set({
            "id": "assign_2", "class_id": "class_2", "problem_id": "prob_2",
            "status": "published",
            "snapshot": {"id": "prob_2", "title": "다른 반 과제", "subject": "과학"},
        })

        self.db.collection("inquiryActivities").document("act_1").set({
            "id": "act_1", "class_id": "class_1", "teacher_id": "t_alice",
            "title": "물의 여행", "status": "active",
        })

        self.db.collection("gameRooms").document("room_1").set({
            "id": "room_1", "class_id": "class_1", "game_id": "question-quiz",
            "status": "running",
        })

    def _request(self, student, context_type="assignment", context_id="assign_1", **extra):
        payload = {"context_type": context_type, "context_id": context_id}
        payload.update(extra)
        return self.service.write(student, "help-request", payload)

    def _teacher_queue(self, teacher=ALICE, class_id="class_1"):
        return self.service.read(teacher, "help-requests", {"class_id": [class_id]})

    def _student_queue(self, student, **params):
        return self.service.read(student, "my-help-requests", {k: [v] for k, v in params.items()})

    def _set_status(self, request_id, status, teacher=ALICE, class_id="class_1"):
        return self.service.write(teacher, "help-request-status", {
            "class_id": class_id, "request_id": request_id, "status": status,
        })

    # ------------------------------------------------------------------ tests
    def test_student_request_reaches_teacher_queue_with_context_and_time(self):
        result = self._request(CHARLIE)
        self.assertTrue(result["created"])
        request = result["request"]
        self.assertEqual(
            request["id"],
            self.service._help_request_id("assignment", "assign_1", "s_charlie"),
        )
        self.assertTrue(request["id"].startswith("hr1_"))
        self.assertEqual(request["status"], "requested")
        self.assertTrue(request["active"])
        self.assertEqual(request["class_id"], "class_1")
        self.assertEqual(request["context_type"], "assignment")
        self.assertEqual(request["context_id"], "assign_1")
        self.assertEqual(request["context_title"], "증발 실험")
        self.assertEqual(request["student_name"], "이하늘")
        self.assertTrue(request["requested_at"])
        self.assertNotIn("note", request)

        queue = self._teacher_queue()
        self.assertEqual(queue["class_id"], "class_1")
        self.assertEqual(queue["class_name"], "4학년 1반")
        self.assertEqual(queue["active_count"], 1)
        self.assertEqual(queue["counts"]["requested"], 1)
        self.assertEqual(len(queue["items"]), 1)
        item = queue["items"][0]
        self.assertEqual(item["student_name"], "이하늘")
        self.assertEqual(item["class_name"], "4학년 1반")
        self.assertEqual(item["context_type"], "assignment")
        self.assertEqual(item["context_title"], "증발 실험")
        self.assertEqual(item["status_label"], "도움 요청")
        self.assertTrue(item["requested_at"])

        own = self._student_queue(CHARLIE)
        self.assertEqual(len(own["items"]), 1)
        self.assertEqual(own["items"][0]["id"], request["id"])
        self.assertTrue(all(row["student_id"] == "s_charlie" for row in own["items"]))

        other = self._student_queue(DAVID)
        self.assertEqual(other["items"], [])
        self.assertEqual(other["active_count"], 0)

    def test_status_changes_are_ordered_persisted_and_audited(self):
        request_id = self._request(CHARLIE)["request"]["id"]

        with self.assertRaises(IdentityError) as ctx:
            self._set_status(request_id, "resolved")
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual(ctx.exception.code, "HELP_STATUS_ORDER")

        acknowledged = self._set_status(request_id, "acknowledged")
        self.assertEqual(acknowledged["status"], "acknowledged")
        self.assertTrue(acknowledged["active"])
        self.assertEqual(acknowledged["acknowledged_by"], "김선생")
        self.assertTrue(acknowledged["acknowledged_at"])
        self.assertIsNone(acknowledged["resolved_at"])

        again = self._set_status(request_id, "acknowledged")
        self.assertEqual(again["status"], "acknowledged")
        self.assertEqual([entry["status"] for entry in again["history"]], ["requested", "acknowledged"])

        student_view = self._student_queue(CHARLIE, context_type="assignment", context_id="assign_1")
        self.assertEqual(student_view["items"][0]["status"], "acknowledged")
        self.assertEqual(student_view["items"][0]["acknowledged_by"], "김선생")

        resolved = self._set_status(request_id, "resolved")
        self.assertEqual(resolved["status"], "resolved")
        self.assertFalse(resolved["active"])
        self.assertEqual(resolved["resolved_by"], "김선생")
        self.assertTrue(resolved["resolved_at"])
        self.assertEqual(
            [entry["status"] for entry in resolved["history"]],
            ["requested", "acknowledged", "resolved"],
        )
        self.assertEqual(self._teacher_queue()["active_count"], 0)

        audits = [snap.to_dict() for snap in self.db.collection("auditLogs").stream()]
        actions = [row["action"] for row in audits]
        self.assertIn("help_request_create", actions)
        self.assertIn("help_request_acknowledged", actions)
        self.assertIn("help_request_resolved", actions)
        create_audit = next(row for row in audits if row["action"] == "help_request_create")
        self.assertEqual(create_audit["actor_id"], "s_charlie")
        self.assertTrue(all(
            row["actor_id"] == "t_alice"
            for row in audits
            if row["action"] in {"help_request_acknowledged", "help_request_resolved"}
        ))

    def test_duplicate_click_keeps_one_request_and_resolved_request_reopens(self):
        first = self._request(CHARLIE)
        second = self._request(CHARLIE)
        self.assertFalse(second["created"])
        self.assertEqual(second["request"]["id"], first["request"]["id"])
        self.assertEqual(second["request"]["request_count"], 1)
        self.assertEqual(len(self._teacher_queue()["items"]), 1)

        request_id = first["request"]["id"]
        self._set_status(request_id, "acknowledged")
        self._set_status(request_id, "resolved")

        reopened = self._request(CHARLIE)
        self.assertFalse(reopened["created"])
        self.assertTrue(reopened["reopened"])
        self.assertEqual(reopened["request"]["status"], "requested")
        self.assertEqual(reopened["request"]["request_count"], 2)
        self.assertIsNone(reopened["request"]["acknowledged_at"])
        self.assertIsNone(reopened["request"]["resolved_at"])
        self.assertEqual(
            [entry["status"] for entry in reopened["request"]["history"]],
            ["requested", "acknowledged", "resolved", "requested"],
        )
        self.assertEqual(self._teacher_queue()["active_count"], 1)

    def test_cross_class_and_role_boundaries_are_enforced(self):
        with self.assertRaises(IdentityError) as ctx:
            self._teacher_queue(BOB, "class_1")
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(IdentityError) as ctx:
            self._teacher_queue(CHARLIE, "class_1")
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(IdentityError) as ctx:
            self._request(EVE, context_id="assign_1")
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(IdentityError) as ctx:
            self._request(CHARLIE, context_id="assign_2", class_id="class_2")
        self.assertEqual(ctx.exception.status, 403)

        request_id = self._request(CHARLIE)["request"]["id"]
        with self.assertRaises(IdentityError) as ctx:
            self._set_status(request_id, "acknowledged", teacher=CHARLIE)
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(IdentityError) as ctx:
            self._student_queue(CHARLIE, class_id="class_2")
        self.assertEqual(ctx.exception.status, 403)

    def test_existing_class_read_permission_allows_co_teacher_status_change(self):
        self.db.collection("classTeacherGrants").document("class_1__t_bob").set({
            "class_id": "class_1", "teacher_id": "t_bob",
            "actions": ["read"], "subjects": [], "revoked": False, "revision": 1,
        })
        request_id = self._request(CHARLIE)["request"]["id"]

        self.assertEqual(len(self._teacher_queue(BOB, "class_1")["items"]), 1)
        acknowledged = self._set_status(request_id, "acknowledged", teacher=BOB)
        self.assertEqual(acknowledged["acknowledged_by"], "박선생")

        self.db.collection("classTeacherGrants").document("class_1__t_bob").update({"revoked": True})
        with self.assertRaises(IdentityError) as ctx:
            self._teacher_queue(BOB, "class_1")
        self.assertEqual(ctx.exception.status, 403)

    def test_legacy_reflection_is_synthesized_without_leaking_the_note(self):
        self.db.collection("selfReflections").document("assign_1__s_david__1").set({
            "id": "reflection_1", "assignment_id": "assign_1", "student_id": "s_david",
            "understanding": "need_help", "note": SECRET_NOTE, "created_at": self.now,
        })

        queue = self._teacher_queue()
        self.assertEqual(len(queue["items"]), 1)
        item = queue["items"][0]
        expected_id = self.service._help_request_id("assignment", "assign_1", "s_david")
        self.assertEqual(item["id"], expected_id)
        self.assertEqual(item["source"], "reflection")
        self.assertEqual(item["student_name"], "최바다")
        self.assertEqual(item["status"], "requested")
        serialized = json.dumps(item, ensure_ascii=False)
        self.assertNotIn(SECRET_NOTE, serialized)
        self.assertNotIn('"note"', serialized)

        own = self._student_queue(DAVID)
        self.assertEqual(len(own["items"]), 1)
        self.assertNotIn(SECRET_NOTE, json.dumps(own, ensure_ascii=False))

        # Reading never materializes a document.
        self.assertFalse(self.db.collection("helpRequests").document(expected_id).get().exists)

        acknowledged = self._set_status(item["id"], "acknowledged")
        self.assertEqual(acknowledged["status"], "acknowledged")
        self.assertEqual(acknowledged["acknowledged_by"], "김선생")
        stored = self.db.collection("helpRequests").document(expected_id).get().to_dict()
        self.assertNotIn("note", stored)
        self.assertEqual(stored["source"], "reflection")

        reflection = self.db.collection("selfReflections").document("assign_1__s_david__1").get().to_dict()
        self.assertEqual(reflection["understanding"], "need_help")
        self.assertEqual(reflection["note"], SECRET_NOTE)
        self.assertNotIn("status", reflection)

        self.assertEqual(len(self._teacher_queue()["items"]), 1)

    def test_request_ids_are_collision_free_for_delimiter_bearing_components(self):
        left = self.service._help_request_id("assignment", "a__b", "c")
        right = self.service._help_request_id("assignment", "a", "b__c")
        self.assertNotEqual(left, right)
        self.assertEqual(self.service._help_request_key(left), ("assignment", "a__b", "c"))
        self.assertEqual(self.service._help_request_key(right), ("assignment", "a", "b__c"))
        # Legacy-looking ids are opaque and are never decoded by splitting.
        self.assertIsNone(self.service._help_request_key("assignment__a__b__c"))

    def test_delimiter_bearing_assignment_id_survives_request_and_status_change(self):
        self.db.collection("assignments").document("assign__x").set({
            "id": "assign__x", "class_id": "class_1", "problem_id": "prob_x",
            "status": "published",
            "snapshot": {"id": "prob_x", "title": "구분자 포함 과제", "subject": "과학"},
        })

        created = self._request(CHARLIE, context_id="assign__x")
        self.assertTrue(created["created"])
        self.assertEqual(created["request"]["context_id"], "assign__x")
        self.assertEqual(
            created["request"]["id"],
            self.service._help_request_id("assignment", "assign__x", "s_charlie"),
        )

        item = self._teacher_queue()["items"][0]
        self.assertEqual(item["id"], created["request"]["id"])
        acknowledged = self._set_status(item["id"], "acknowledged")
        self.assertEqual(acknowledged["status"], "acknowledged")

    def test_long_opaque_request_id_can_still_be_updated(self):
        long_context = "assign_" + "x" * 100
        self.db.collection("assignments").document(long_context).set({
            "id": long_context, "class_id": "class_1", "problem_id": "prob_long",
            "status": "published",
            "snapshot": {"id": "prob_long", "title": "긴 식별자 과제", "subject": "과학"},
        })

        created = self._request(CHARLIE, context_id=long_context)
        request_id = created["request"]["id"]
        self.assertGreater(len(request_id), 128)
        acknowledged = self._set_status(request_id, "acknowledged")
        self.assertEqual(acknowledged["id"], request_id)
        self.assertEqual(acknowledged["status"], "acknowledged")

    def test_old_format_stored_request_is_reused_not_duplicated(self):
        old_id = "assignment__assign_1__s_charlie"
        self.db.collection("helpRequests").document(old_id).set({
            "id": old_id,
            "class_id": "class_1",
            "student_id": "s_charlie",
            "student_name": "이하늘",
            "context_type": "assignment",
            "context_id": "assign_1",
            "context_title": "증발 실험",
            "status": "resolved",
            "source": "request",
            "requested_at": self.now - timedelta(hours=2),
            "updated_at": self.now - timedelta(hours=1),
            "request_count": 1,
            "acknowledged_at": self.now - timedelta(hours=2),
            "acknowledged_by": "김선생",
            "acknowledged_by_id": "t_alice",
            "resolved_at": self.now - timedelta(hours=1),
            "resolved_by": "김선생",
            "resolved_by_id": "t_alice",
            "history": [
                {"status": "requested", "at": self.now - timedelta(hours=2),
                 "by": "이하늘", "by_id": "s_charlie", "source": "request"},
                {"status": "acknowledged", "at": self.now - timedelta(hours=2),
                 "by": "김선생", "by_id": "t_alice", "source": "teacher"},
                {"status": "resolved", "at": self.now - timedelta(hours=1),
                 "by": "김선생", "by_id": "t_alice", "source": "teacher"},
            ],
        })
        self.db.collection("selfReflections").document("assign_1__s_charlie__1").set({
            "id": "reflection_1", "assignment_id": "assign_1", "student_id": "s_charlie",
            "understanding": "need_help", "note": SECRET_NOTE, "created_at": self.now,
        })

        # The stored legacy row wins by identity; no synthesized duplicate appears.
        queue = self._teacher_queue()
        self.assertEqual([row["id"] for row in queue["items"]], [old_id])

        reopened = self._request(CHARLIE)
        self.assertFalse(reopened["created"])
        self.assertTrue(reopened["reopened"])
        self.assertEqual(reopened["request"]["id"], old_id)
        self.assertEqual(reopened["request"]["request_count"], 2)
        self.assertEqual(
            [snap.id for snap in self.db.collection("helpRequests").stream()],
            [old_id],
        )

        # A client may still hold the new-format id for the same logical request;
        # the status change resolves to the stored document id.
        acknowledged = self._set_status(
            self.service._help_request_id("assignment", "assign_1", "s_charlie"),
            "acknowledged",
        )
        self.assertEqual(acknowledged["id"], old_id)
        self.assertEqual(acknowledged["status"], "acknowledged")

    def test_free_text_and_other_reflection_choices_never_create_requests(self):
        self.db.collection("selfReflections").document("assign_1__s_david__1").set({
            "id": "reflection_2", "assignment_id": "assign_1", "student_id": "s_david",
            "understanding": "confused", "note": "선생님 도와주세요.", "created_at": self.now,
        })
        self.assertEqual(self._teacher_queue()["items"], [])
        self.assertEqual(self._student_queue(DAVID)["items"], [])

    def test_later_reflection_supersedes_an_older_need_help(self):
        self.db.collection("selfReflections").document("assign_1__s_david__1").set({
            "id": "reflection_old", "assignment_id": "assign_1", "student_id": "s_david",
            "understanding": "need_help", "note": SECRET_NOTE,
            "created_at": self.now - timedelta(hours=1),
        })
        self.assertEqual(len(self._teacher_queue()["items"]), 1)

        self.db.collection("selfReflections").document("assign_1__s_david__2").set({
            "id": "reflection_new", "assignment_id": "assign_1", "student_id": "s_david",
            "understanding": "confident", "note": "이제 알겠어요.",
            "created_at": self.now,
        })
        self.assertEqual(self._teacher_queue()["items"], [])
        self.assertEqual(self._student_queue(DAVID)["items"], [])

    def test_inquiry_and_game_contexts_are_validated(self):
        inquiry = self._request(CHARLIE, context_type="inquiry", context_id="act_1")
        self.assertTrue(inquiry["created"])
        self.assertEqual(inquiry["request"]["class_id"], "class_1")
        self.assertEqual(inquiry["request"]["context_title"], "물의 여행")

        with self.assertRaises(IdentityError) as ctx:
            self._request(CHARLIE, context_type="inquiry", context_id="missing_act")
        self.assertEqual(ctx.exception.status, 404)

        game = self._request(CHARLIE, context_type="game", context_id="question-quiz", class_id="class_1")
        self.assertTrue(game["created"])
        self.assertEqual(game["request"]["context_title"], "공통 문항 퀴즈")
        self.assertEqual(
            game["request"]["id"],
            self.service._help_request_id("game", "question-quiz", "s_charlie"),
        )

        with self.assertRaises(IdentityError) as ctx:
            self._request(DAVID, context_type="game", context_id="class-goal", class_id="class_1")
        self.assertEqual(ctx.exception.status, 409)

        with self.assertRaises(IdentityError) as ctx:
            self._request(CHARLIE, context_type="game", context_id="question-quiz")
        self.assertEqual(ctx.exception.status, 400)

        with self.assertRaises(IdentityError) as ctx:
            self._request(CHARLIE, context_type="unsupported", context_id="assign_1")
        self.assertEqual(ctx.exception.status, 400)

    def test_teacher_queue_is_scoped_to_one_class_and_students_are_isolated(self):
        self._request(CHARLIE)
        self._request(DAVID)

        queue = self._teacher_queue()
        self.assertEqual(len(queue["items"]), 2)
        self.assertEqual(sorted(row["student_name"] for row in queue["items"]), ["이하늘", "최바다"])

        charlie = self._student_queue(CHARLIE)
        self.assertEqual(len(charlie["items"]), 1)
        self.assertNotIn("최바다", json.dumps(charlie, ensure_ascii=False))
        self.assertTrue(all(row["student_id"] == "s_charlie" for row in charlie["items"]))

        class_two = self._teacher_queue(BOB, "class_2")
        self.assertEqual(class_two["items"], [])


class LocalHelpRequestQueueTests(unittest.TestCase):
    def setUp(self):
        from 서버.essay_service import EssayError, EssayService

        self.EssayError = EssayError
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "help_queue.sqlite3"
        self.service = EssayService(self.db_path)

        self.teacher = self.service.register_teacher({
            "login": "teacher-help",
            "name": "김선생",
            "password": "help-queue-password",
        })
        self.other_teacher = self.service.register_teacher({
            "login": "teacher-other",
            "name": "박선생",
            "password": "help-queue-password",
        })
        self.cls = self.service.new_class(self.teacher["id"], {"name": "4학년 1반"})
        self.other_cls = self.service.new_class(self.other_teacher["id"], {"name": "4학년 2반"})
        self.students = [
            self.service.student(self.teacher["id"], {
                "class_id": self.cls["id"], "name": name, "number": str(index + 1),
            })
            for index, name in enumerate(("이하늘", "최바다"))
        ]
        self.other_student = self.service.student(self.other_teacher["id"], {
            "class_id": self.other_cls["id"], "name": "정별", "number": "1",
        })
        self.problem = self.service.problem(self.teacher["id"], {
            "problem": {"title": "증발 실험", "subject": "과학", "body": "증발을 설명하세요."},
            "rubrics": [{"label": "설명", "max_score": 3}],
        })
        self.assignment = self.service.assignment(self.teacher["id"], {
            "class_id": self.cls["id"], "problem_id": self.problem["id"],
        })
        self.other_problem = self.service.problem(self.other_teacher["id"], {
            "problem": {"title": "다른 반 과제", "subject": "과학", "body": "설명하세요."},
            "rubrics": [{"label": "설명", "max_score": 3}],
        })
        self.other_assignment = self.service.assignment(self.other_teacher["id"], {
            "class_id": self.other_cls["id"], "problem_id": self.other_problem["id"],
        })

    def tearDown(self):
        self.temp_dir.cleanup()

    # ---------------------------------------------------------------- helpers
    def _request(self, student, context_type="assignment", context_id=None, **extra):
        payload = {
            "context_type": context_type,
            "context_id": context_id or self.assignment["id"],
        }
        payload.update(extra)
        return self.service.create_help_request(student["id"], payload)

    def _set_status(self, request_id, status, actor=None, class_id=None):
        return self.service.update_help_request_status(actor or self.teacher["id"], {
            "class_id": class_id or self.cls["id"],
            "request_id": request_id,
            "status": status,
        })

    def _teacher_queue(self, actor=None, class_id=None):
        return self.service.get_help_requests(actor or self.teacher["id"], class_id or self.cls["id"])

    # ------------------------------------------------------------------ tests
    def test_local_request_teacher_queue_and_student_own_view(self):
        first, second = self.students

        created = self._request(first)
        self.assertTrue(created["created"])
        request = created["request"]
        self.assertEqual(request["status"], "requested")
        self.assertEqual(request["student_name"], "이하늘")
        self.assertEqual(request["context_title"], "증발 실험")
        self.assertTrue(request["requested_at"])
        self.assertNotIn("note", request)

        queue = self._teacher_queue()
        self.assertEqual(queue["class_name"], "4학년 1반")
        self.assertEqual(queue["active_count"], 1)
        self.assertEqual(queue["counts"]["requested"], 1)
        self.assertEqual(len(queue["items"]), 1)
        self.assertEqual(queue["items"][0]["student_name"], "이하늘")
        self.assertEqual(queue["items"][0]["context_type"], "assignment")

        own = self.service.my_help_requests(first["id"])
        self.assertEqual(len(own["items"]), 1)
        self.assertEqual(own["items"][0]["student_name"], "이하늘")
        self.assertEqual(self.service.my_help_requests(second["id"])["items"], [])

    def test_local_status_order_idempotence_audit_and_reopen(self):
        student = self.students[0]
        request_id = self._request(student)["request"]["id"]

        with self.assertRaises(self.EssayError) as ctx:
            self._set_status(request_id, "resolved")
        self.assertEqual(ctx.exception.status, 409)

        acknowledged = self._set_status(request_id, "acknowledged")
        self.assertEqual(acknowledged["status"], "acknowledged")
        self.assertEqual(acknowledged["acknowledged_by"], "김선생")
        self.assertTrue(acknowledged["acknowledged_at"])
        self.assertEqual([row["status"] for row in acknowledged["history"]], ["requested", "acknowledged"])

        again = self._set_status(request_id, "acknowledged")
        self.assertEqual(len(again["history"]), 2)

        resolved = self._set_status(request_id, "resolved")
        self.assertEqual(resolved["status"], "resolved")
        self.assertEqual(resolved["resolved_by"], "김선생")
        self.assertTrue(resolved["resolved_at"])

        duplicate = self._request(student)
        self.assertFalse(duplicate["created"])
        self.assertTrue(duplicate["reopened"])
        self.assertEqual(duplicate["request"]["request_count"], 2)
        self.assertEqual(
            [row["status"] for row in duplicate["request"]["history"]],
            ["requested", "acknowledged", "resolved", "requested"],
        )
        self.assertIsNone(duplicate["request"]["acknowledged_at"])
        self.assertIsNone(duplicate["request"]["resolved_at"])

        duplicate_click = self._request(student)
        self.assertFalse(duplicate_click["created"])
        self.assertEqual(duplicate_click["request"]["request_count"], 2)

        with self.service.read_connection() as db:
            actions = [row["action"] for row in db.execute(
                "SELECT action FROM audit_logs WHERE target_id=? ORDER BY created_at, rowid", (request_id,)
            ).fetchall()]
        self.assertIn("help_request_create", actions)
        self.assertIn("help_request_acknowledged", actions)
        self.assertIn("help_request_resolved", actions)
        self.assertIn("help_request_reopen", actions)

    def test_local_cross_class_and_role_boundaries(self):
        student = self.students[0]

        with self.assertRaises(self.EssayError) as ctx:
            self._teacher_queue(self.other_teacher["id"], self.cls["id"])
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(self.EssayError) as ctx:
            self._teacher_queue(student["id"], self.cls["id"])
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(self.EssayError) as ctx:
            self._request(student, context_id=self.other_assignment["id"], class_id=self.other_cls["id"])
        self.assertEqual(ctx.exception.status, 403)

        with self.assertRaises(self.EssayError) as ctx:
            self.service.my_help_requests(student["id"], class_id=self.other_cls["id"])
        self.assertEqual(ctx.exception.status, 403)

        request_id = self._request(student)["request"]["id"]
        with self.assertRaises(self.EssayError) as ctx:
            self._set_status(request_id, "acknowledged", actor=student["id"])
        self.assertEqual(ctx.exception.status, 403)

    def test_local_legacy_need_help_is_synthesized_and_note_stays_private(self):
        first, second = self.students
        note = "성찰에만 남긴 비공개 메모: 아직 어려워요."
        self.service.submit_self_reflection(first["id"], {
            "assignment_id": self.assignment["id"], "understanding": "confident", "note": "잘 알겠어요.",
        })
        self.service.submit_self_reflection(second["id"], {
            "assignment_id": self.assignment["id"], "understanding": "need_help", "note": note,
        })

        queue = self._teacher_queue()
        self.assertEqual(len(queue["items"]), 1)
        item = queue["items"][0]
        expected_id = self.service._help_request_id('assignment', self.assignment['id'], second['id'])
        self.assertEqual(item["id"], expected_id)
        self.assertTrue(item["id"].startswith('hr1_'))
        self.assertEqual(item["source"], "reflection")
        self.assertEqual(item["student_name"], "최바다")
        serialized = json.dumps(item, ensure_ascii=False)
        self.assertNotIn(note, serialized)
        self.assertNotIn('"note"', serialized)

        own = self.service.my_help_requests(second["id"])
        self.assertEqual(len(own["items"]), 1)
        self.assertNotIn(note, json.dumps(own, ensure_ascii=False))

        with self.service.read_connection() as db:
            self.assertIsNone(db.execute(
                "SELECT 1 FROM help_requests WHERE id=?", (item["id"],)
            ).fetchone())

        self._set_status(item["id"], "acknowledged")
        with self.service.read_connection() as db:
            stored = dict(db.execute("SELECT * FROM help_requests WHERE id=?", (item["id"],)).fetchone())
            reflection = dict(db.execute(
                "SELECT * FROM self_reflections WHERE assignment_id=? AND student_id=?",
                (self.assignment["id"], second["id"]),
            ).fetchone())
        self.assertEqual(stored["status"], "acknowledged")
        self.assertEqual(stored["source"], "reflection")
        self.assertEqual(reflection["understanding"], "need_help")
        self.assertEqual(reflection["note"], note)
        self.assertEqual(len(self._teacher_queue()["items"]), 1)

    def test_local_request_ids_are_collision_free_for_delimiter_components(self):
        left = self.service._help_request_id('assignment', 'a__b', 'c')
        right = self.service._help_request_id('assignment', 'a', 'b__c')
        self.assertNotEqual(left, right)
        self.assertEqual(self.service._help_request_key(left), ('assignment', 'a__b', 'c'))
        self.assertEqual(self.service._help_request_key(right), ('assignment', 'a', 'b__c'))
        self.assertIsNone(self.service._help_request_key('assignment__a__b__c'))

    def test_local_old_format_row_is_reused_not_duplicated(self):
        student = self.students[0]
        old_id = f"assignment__{self.assignment['id']}__{student['id']}"
        history = [
            {'status': 'requested', 'at': '2026-10-25T01:00:00+00:00',
             'by': '이하늘', 'by_id': student['id'], 'source': 'request'},
            {'status': 'acknowledged', 'at': '2026-10-25T01:02:00+00:00',
             'by': '김선생', 'by_id': self.teacher['id'], 'source': 'teacher'},
            {'status': 'resolved', 'at': '2026-10-25T01:05:00+00:00',
             'by': '김선생', 'by_id': self.teacher['id'], 'source': 'teacher'},
        ]
        with self.service.connection() as db:
            db.execute(
                '''INSERT INTO help_requests(id, class_id, context_type, context_id, context_title,
                       student_id, student_name, status, source, requested_at, updated_at,
                       request_count, acknowledged_at, acknowledged_by, acknowledged_by_id,
                       resolved_at, resolved_by, resolved_by_id, history)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                (old_id, self.cls['id'], 'assignment', self.assignment['id'], '증발 실험',
                 student['id'], '이하늘', 'resolved', 'request',
                 '2026-10-25T01:00:00+00:00', '2026-10-25T01:05:00+00:00', 1,
                 '2026-10-25T01:02:00+00:00', '김선생', self.teacher['id'],
                 '2026-10-25T01:05:00+00:00', '김선생', self.teacher['id'],
                 json.dumps(history, ensure_ascii=False)),
            )
        self.service.submit_self_reflection(student['id'], {
            'assignment_id': self.assignment['id'], 'understanding': 'need_help',
            'note': '도와주세요.',
        })

        queue = self._teacher_queue()
        self.assertEqual([row['id'] for row in queue['items']], [old_id])

        reopened = self._request(student)
        self.assertFalse(reopened['created'])
        self.assertTrue(reopened['reopened'])
        self.assertEqual(reopened['request']['id'], old_id)
        self.assertEqual(reopened['request']['request_count'], 2)

        with self.service.read_connection() as db:
            rows = db.execute(
                'SELECT id FROM help_requests WHERE student_id=? AND context_type=? AND context_id=?',
                (student['id'], 'assignment', self.assignment['id']),
            ).fetchall()
        self.assertEqual([row['id'] for row in rows], [old_id])

        # A stale new-format id still resolves to the stored legacy row.
        acknowledged = self._set_status(
            self.service._help_request_id('assignment', self.assignment['id'], student['id']),
            'acknowledged',
        )
        self.assertEqual(acknowledged['id'], old_id)
        self.assertEqual(acknowledged['status'], 'acknowledged')

    def test_local_free_text_never_infers_a_request(self):
        student = self.students[1]
        self.service.submit_self_reflection(student["id"], {
            "assignment_id": self.assignment["id"], "understanding": "confused",
            "note": "선생님 도와주세요.",
        })
        self.assertEqual(self._teacher_queue()["items"], [])
        self.assertEqual(self.service.my_help_requests(student["id"])["items"], [])

    def test_local_later_reflection_supersedes_an_older_need_help(self):
        student = self.students[1]
        self.service.submit_self_reflection(student["id"], {
            "assignment_id": self.assignment["id"], "understanding": "need_help",
            "note": "도와주세요.",
        })
        self.assertEqual(len(self._teacher_queue()["items"]), 1)

        self.service.submit_self_reflection(student["id"], {
            "assignment_id": self.assignment["id"], "understanding": "confident",
            "note": "이제 알겠어요.",
        })
        self.assertEqual(self._teacher_queue()["items"], [])
        self.assertEqual(self.service.my_help_requests(student["id"])["items"], [])

    def test_local_inquiry_and_game_contexts(self):
        from 서버.inquiry_service import InquiryService

        inquiry = InquiryService(self.db_path)
        activity = inquiry.create_activity(self.teacher["id"], {
            "class_id": self.cls["id"],
            "title": "물의 여행",
            "learning_goal": "증발을 탐구한다.",
        })
        student = self.students[0]

        inquiry_request = self._request(student, context_type="inquiry", context_id=activity["id"])
        self.assertTrue(inquiry_request["created"])
        self.assertEqual(inquiry_request["request"]["context_title"], "물의 여행")

        with self.assertRaises(self.EssayError):
            self._request(student, context_type="inquiry", context_id="missing_activity")

        game = self._request(
            student, context_type="game", context_id="question-quiz", class_id=self.cls["id"]
        )
        self.assertTrue(game["created"])
        self.assertEqual(game["request"]["context_title"], "question-quiz")

        with self.assertRaises(self.EssayError) as ctx:
            self._request(student, context_type="game", context_id="not-a-known-game", class_id=self.cls["id"])
        self.assertEqual(ctx.exception.status, 404)

        with self.assertRaises(self.EssayError):
            self._request(student, context_type="game", context_id="question-quiz")

    def test_local_student_views_never_mix_other_students(self):
        first, second = self.students
        self._request(first)
        self._request(second)

        queue = self._teacher_queue()
        self.assertEqual(len(queue["items"]), 2)
        self.assertEqual(sorted(row["student_name"] for row in queue["items"]), ["이하늘", "최바다"])

        first_view = self.service.my_help_requests(first["id"])
        self.assertEqual(len(first_view["items"]), 1)
        self.assertEqual(first_view["items"][0]["student_id"], first["id"])
        self.assertNotIn("최바다", json.dumps(first_view, ensure_ascii=False))

        with self.assertRaises(self.EssayError):
            self.service.get_help_requests(self.teacher["id"], self.other_cls["id"])


if __name__ == "__main__":
    unittest.main()
