"""Z6 co-teacher invitations: pending/declined grants must never open a class.

Runs offline on the in-memory Firestore double from test_firebase_learning_extensions,
but with the *real* IdentityService.authorize_teacher_class so the shared
``grant_is_active`` rule is what is being exercised.
"""
import time
import unittest
from datetime import datetime, timedelta, timezone

from cloud.assessment_data import AssessmentDataService
from cloud.classroom_data import ClassroomDataService
from cloud.classroom_data import CLASS_ACTIONS as CLASSROOM_ACTIONS
from cloud.evaluation_media import EvaluationMediaMixin
from cloud.growth_timeline import GrowthTimelineService
from cloud.identity import IdentityError, IdentityService, grant_is_active
from cloud.learning_extensions import CLASS_ACTIONS as LEARNING_ACTIONS
from cloud.learning_extensions import READ_ACTIONS, WRITE_ACTIONS, LearningExtensionsService
from cloud.server_game_service import grant_is_active as game_grant_is_active

from test_firebase_learning_extensions import (
    MockAssessmentService,
    MockFirestore,
    MockIdentityService,
    MockMaterialsService,
)


class RealGateIdentity(MockIdentityService):
    """Mock identity whose class gate is the production function."""
    authorize_teacher_class = IdentityService.authorize_teacher_class


class _MediaProbe(EvaluationMediaMixin):
    class _Blob:
        def exists(self):
            return False

    class _Bucket:
        def blob(self, name):
            return _MediaProbe._Blob()

    def __init__(self, identity):
        self.identity = identity
        self.db = identity.db
        self.bucket = self._Bucket()

    @staticmethod
    def _teacher(actor):
        return actor["id"]

    def _teacher_uid(self, actor):
        return actor["uid"]


class CoTeacherInviteTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        self.identity = RealGateIdentity(self.db)
        self.assessment = MockAssessmentService(self.identity)
        self.service = LearningExtensionsService(
            self.identity, self.assessment, MockMaterialsService(self.db), None, None)
        self.classroom = ClassroomDataService(self.identity)
        now = datetime.now(timezone.utc)
        self.now = now
        self.alice = {"id": "t_alice", "uid": "t_alice", "role": "teacher"}
        self.bob = {"id": "t_bob", "uid": "t_bob", "role": "teacher"}
        self.carol = {"id": "t_carol", "uid": "t_carol", "role": "teacher"}
        for tid, name, mail in (("t_alice", "김선생", "alice@school.kr"), ("t_bob", "박선생", "bob@school.kr"),
                                ("t_carol", "최선생", "carol@school.kr")):
            self.db.collection("teachers").document(tid).set(
                {"id": tid, "uid": tid, "name": name, "email": mail, "role": "teacher", "active": True})
            self.db.collection("uidMappings").document(tid).set(
                {"role": "teacher", "active": True, "app_user_id": tid})
            from cloud.identity import _email_key
            self.db.collection("teacherEmails").document(_email_key(mail)).set({"uid": tid, "active": True})
        self.db.collection("classes").document("class_1").set(
            {"id": "class_1", "name": "4학년 1반", "owner_id": "t_alice", "status": "active",
             "active": True, "created_at": now})
        self.db.collection("classes").document("class_2").set(
            {"id": "class_2", "name": "4학년 2반", "owner_id": "t_alice", "status": "active",
             "active": True, "created_at": now})
        self.db.collection("problems").document("p1").set({"id": "p1", "subject": "과학"})
        self.db.collection("assignments").document("a1").set(
            {"id": "a1", "class_id": "class_1", "problem_id": "p1", "status": "published",
             "snapshot": {"title": "관찰", "subject": "과학"}})
        self.db.collection("answerMedia").document("m1").set(
            {"id": "m1", "assignment_id": "a1", "byte_size": 1, "sha256": "x"})

    # ---- helpers -------------------------------------------------------
    def invite(self, login="bob@school.kr", actions=("read", "assign"), revision=0, class_id="class_1", **extra):
        payload = {"class_id": class_id, "login": login, "actions": list(actions),
                   "subjects": [], "revision": revision}
        payload.update(extra)
        return self.service.write(self.alice, "class-grant-save", payload)

    def grant_doc(self, teacher="t_bob", class_id="class_1"):
        return self.db.collection("classTeacherGrants").document(f"{class_id}__{teacher}").get().to_dict()

    def respond(self, actor, accept, revision, class_id="class_1"):
        return self.service.write(actor, "class-invite-respond",
                                  {"class_id": class_id, "accept": accept, "revision": revision})

    def denied(self, action="read", teacher="t_bob", class_id="class_1"):
        with self.assertRaises(IdentityError) as ctx:
            self.identity.authorize_teacher_class(teacher, class_id, action)
        self.assertEqual(ctx.exception.status, 403)

    def audit_actions(self):
        return [d.get("action") for d in self.db.collection("auditLogs")._docs.values()]

    # ---- tests ----------------------------------------------------------
    def test_grant_is_active_rule(self):
        future = time.time() + 3600
        self.assertTrue(grant_is_active({"actions": ["read"]}))                    # legacy, no status
        self.assertTrue(grant_is_active({"status": "active", "expires_at": future}))
        self.assertFalse(grant_is_active({"status": "pending"}))
        self.assertFalse(grant_is_active({"status": "declined"}))
        self.assertFalse(grant_is_active({"status": "active", "revoked": True}))
        self.assertFalse(grant_is_active({"status": "active", "expires_at": time.time() - 5}))
        self.assertFalse(grant_is_active(None))
        self.assertFalse(grant_is_active({}))
        self.assertIs(grant_is_active, game_grant_is_active)

    def test_new_invite_is_pending_and_denies_every_direct_read(self):
        result = self.invite()
        self.assertEqual(result["revision"], 1)
        doc = self.grant_doc()
        self.assertEqual(doc["status"], "pending")
        self.assertEqual(doc["invited_by"], "t_alice")
        self.assertIsNotNone(doc["invited_at"])
        self.assertIsNone(doc["responded_at"])
        self.assertIn("class_grant_invite", self.audit_actions())

        self.denied("read")
        self.denied("assign")
        # 1) growth timeline
        timeline = GrowthTimelineService(self.identity)
        with self.assertRaises(IdentityError) as ctx:
            timeline.get_growth_timeline(self.bob, "class_1", student_id="s1")
        self.assertEqual(ctx.exception.status, 403)
        # 2) assessment assignment list drops the class
        assessment = AssessmentDataService(self.identity)
        self.assertEqual(assessment.list_assignments(self.bob), [])
        self.assertEqual(len(assessment.list_assignments(self.alice)), 1)
        # 3) classes list
        self.assertEqual(self.classroom.list_classes(self.bob), [])
        # 4) media integrity scan
        self.assertEqual(_MediaProbe(self.identity).verify_media_integrity(self.bob)["total_count"], 0)
        with self.assertRaises(IdentityError):
            _MediaProbe(self.identity).verify_media_integrity(self.bob, "class_1")
        # 5) schedule class gathering
        self.assertEqual(self.service._schedule_teacher_classes(self.bob), {})

    def test_accept_opens_access_and_audits(self):
        self.invite()
        result = self.respond(self.bob, True, 1)
        self.assertEqual(result, {"revision": 2, "status": "active"})
        doc = self.grant_doc()
        self.assertEqual(doc["status"], "active")
        self.assertIsNotNone(doc["responded_at"])
        self.assertEqual(doc["revision"], 2)
        self.assertEqual(self.identity.authorize_teacher_class("t_bob", "class_1", "read")["id"], "class_1")
        self.denied("grade")
        self.assertEqual(len(AssessmentDataService(self.identity).list_assignments(self.bob)), 1)
        self.assertEqual([c["id"] for c in self.classroom.list_classes(self.bob)], ["class_1"])
        self.assertEqual(_MediaProbe(self.identity).verify_media_integrity(self.bob)["total_count"], 1)
        self.assertIn("class_grant_accept", self.audit_actions())

    def test_decline_keeps_access_closed(self):
        self.invite()
        self.assertEqual(self.respond(self.bob, False, 1)["status"], "declined")
        self.assertEqual(self.grant_doc()["status"], "declined")
        self.denied("read")
        self.assertIn("class_grant_decline", self.audit_actions())

    def test_stale_revision_and_closed_invites_conflict(self):
        self.invite()
        with self.assertRaises(IdentityError) as ctx:
            self.respond(self.bob, True, 0)
        self.assertEqual((ctx.exception.status, ctx.exception.code), (409, "GRANT_CONFLICT"))
        self.assertEqual(self.grant_doc()["status"], "pending")
        # Owner changes the pending invite: the old revision no longer works.
        self.invite(actions=("read", "assign", "grade"), revision=1)
        with self.assertRaises(IdentityError) as ctx:
            self.respond(self.bob, True, 1)
        self.assertEqual(ctx.exception.status, 409)
        # Already answered invites cannot be answered twice.
        self.respond(self.bob, True, 2)
        with self.assertRaises(IdentityError) as ctx:
            self.respond(self.bob, False, 3)
        self.assertEqual(ctx.exception.status, 409)
        self.assertEqual(self.grant_doc()["status"], "active")
        with self.assertRaises(IdentityError):
            self.respond(self.bob, "yes", 3)

    def test_cancelled_or_expired_invite_cannot_be_accepted(self):
        self.invite()
        self.invite(revision=1, revoked=True)
        self.assertIn("class_grant_revoke", self.audit_actions())
        with self.assertRaises(IdentityError) as ctx:
            self.respond(self.bob, True, 2)
        self.assertEqual(ctx.exception.status, 409)
        self.denied("read")
        self.db.collection("classTeacherGrants").document("class_2__t_bob").set(
            {"class_id": "class_2", "teacher_id": "t_bob", "status": "pending", "actions": ["read"],
             "subjects": [], "revoked": False, "revision": 1,
             "expires_at": self.now - timedelta(days=1)})
        with self.assertRaises(IdentityError) as ctx:
            self.respond(self.bob, True, 1, class_id="class_2")
        self.assertEqual(ctx.exception.status, 409)

    def test_other_teacher_cannot_answer_someone_elses_invite(self):
        self.invite()
        with self.assertRaises(IdentityError) as ctx:
            self.respond(self.carol, True, 1)
        self.assertIn(ctx.exception.status, (403, 409))
        with self.assertRaises(IdentityError) as ctx:
            self.respond(self.alice, True, 1)   # owner cannot accept on the invitee's behalf
        self.assertIn(ctx.exception.status, (403, 409))
        self.assertEqual(self.grant_doc()["status"], "pending")
        self.denied("read")
        self.denied("read", teacher="t_carol")

    def test_legacy_document_without_status_is_active(self):
        self.db.collection("classTeacherGrants").document("class_1__t_bob").set(
            {"class_id": "class_1", "teacher_id": "t_bob", "actions": ["read", "grade"], "subjects": [],
             "expires_at": None, "revoked": False, "revision": 4})
        self.assertEqual(self.identity.authorize_teacher_class("t_bob", "class_1", "grade")["id"], "class_1")
        rows = self.service.read(self.alice, "class-grants", {"class_id": ["class_1"]})
        self.assertEqual(rows[0]["status"], "active")
        # Changing a legacy grant keeps it active and fabricates no invitation trail.
        self.invite(actions=("read",), revision=4)
        doc = self.grant_doc()
        self.assertEqual(doc["status"], "active")
        self.assertNotIn("invited_at", doc)
        self.identity.authorize_teacher_class("t_bob", "class_1", "read")
        self.assertIn("class_grant_update", self.audit_actions())

    def test_update_keeps_active_and_reinvite_after_decline_or_revoke(self):
        self.invite()
        self.respond(self.bob, True, 1)
        self.invite(actions=("read", "assign", "grade"), revision=2)
        self.assertEqual(self.grant_doc()["status"], "active")
        self.identity.authorize_teacher_class("t_bob", "class_1", "grade")
        # Revoke, then invite again: a new pending invitation.
        self.invite(revision=3, revoked=True)
        self.denied("read")
        self.invite(revision=4)
        self.assertEqual(self.grant_doc()["status"], "pending")
        self.denied("read")
        # Decline, then invite again.
        self.respond(self.bob, False, 5)
        self.assertEqual(self.grant_doc()["status"], "declined")
        self.invite(revision=6)
        doc = self.grant_doc()
        self.assertEqual((doc["status"], doc["revision"]), ("pending", 7))
        self.assertIsNone(doc["responded_at"])
        self.denied("read")
        # Editing a pending invite keeps it pending.
        self.invite(actions=("read",), revision=7)
        self.assertEqual(self.grant_doc()["status"], "pending")

    def test_my_class_invites_lists_only_my_live_pending(self):
        self.invite()                                         # bob, class_1: pending
        self.invite(login="carol@school.kr", class_id="class_1")  # carol: not mine
        self.invite(class_id="class_2")                       # bob, class_2
        self.invite(class_id="class_2", revision=1, revoked=True)   # ...cancelled
        self.db.collection("classTeacherGrants").document("class_x__t_bob").set(
            {"class_id": "class_x", "teacher_id": "t_bob", "status": "pending", "actions": ["read"],
             "revoked": False, "revision": 1, "expires_at": self.now - timedelta(days=2)})
        self.db.collection("classTeacherGrants").document("class_y__t_bob").set(
            {"class_id": "class_y", "teacher_id": "t_bob", "actions": ["read"], "revoked": False, "revision": 1})
        rows = self.service.read(self.bob, "my-class-invites", {})
        self.assertEqual([r["class_id"] for r in rows], ["class_1"])
        row = rows[0]
        self.assertEqual((row["class_name"], row["owner_name"], row["revision"]), ("4학년 1반", "김선생", 1))
        self.assertEqual(row["actions"], ["assign", "read"])
        self.assertIn("my-class-invites", READ_ACTIONS)
        self.assertIn("class-invite-respond", WRITE_ACTIONS)
        # After answering it leaves the list.
        self.respond(self.bob, True, 1)
        self.assertEqual(self.service.read(self.bob, "my-class-invites", {}), [])

    def test_other_school_is_not_blocked_and_reports_same_school(self):
        for tid, school in (("t_alice", "s1"), ("t_bob", "s2"), ("t_carol", "s1")):
            self.db.collection("schoolMemberships").document(tid).set({"state": "active", "school_id": school})
        self.db.collection("schools").document("s1").set({"name": "가람초등학교"})
        self.db.collection("schools").document("s2").set({"name": "나래초등학교"})
        self.invite()                                    # other school: allowed
        self.invite(login="carol@school.kr")             # same school
        rows = {r["teacher_id"]: r for r in self.service.read(self.alice, "class-grants", {"class_id": ["class_1"]})}
        self.assertIs(rows["t_bob"]["same_school"], False)
        self.assertEqual(rows["t_bob"]["school_name"], "나래초등학교")
        self.assertIs(rows["t_carol"]["same_school"], True)
        self.assertEqual(rows["t_bob"]["status"], "pending")
        self.assertIsNotNone(rows["t_bob"]["invited_at"])
        invites = self.service.read(self.bob, "my-class-invites", {})
        self.assertEqual(invites[0]["owner_school_name"], "가람초등학교")

    def test_same_school_is_none_when_a_side_has_no_school(self):
        self.db.collection("schoolMemberships").document("t_alice").set({"state": "active", "school_id": "s1"})
        self.db.collection("schools").document("s1").set({"name": "가람초등학교"})
        self.invite()
        row = self.service.read(self.alice, "class-grants", {"class_id": ["class_1"]})[0]
        self.assertIsNone(row["same_school"])
        self.assertIsNone(row["school_name"])

    def test_vote_can_be_granted_and_authorized(self):
        self.assertIn("vote", CLASSROOM_ACTIONS)
        self.assertIn("vote", LEARNING_ACTIONS)
        self.invite(actions=("read", "assign", "grade", "vote"))
        self.denied("vote")                               # pending
        self.respond(self.bob, True, 1)
        self.identity.authorize_teacher_class("t_bob", "class_1", "vote")
        self.assertIn("vote", self.classroom.list_classes(self.bob)[0]["permissions"])

    def test_shared_class_row_has_owner_name_and_expiry(self):
        expires = (self.now + timedelta(days=30)).isoformat()
        self.invite(expires=expires)
        self.respond(self.bob, True, 1)
        row = self.classroom.list_classes(self.bob)[0]
        self.assertEqual(row["owner_name"], "김선생")
        self.assertFalse(row["owner"])
        self.assertTrue(str(row["expires_at"]).startswith(expires[:10]))


if __name__ == "__main__":
    unittest.main()
