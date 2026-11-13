"""Game-submission review by platform administrators (admin site), synthetic data only.

The admin API calls ``/api/internal/admin/game-reviews`` with its service identity and
the administrator's UID; the teacher reviewer UID list is not involved.
"""
import base64
import io
import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cloud import admin_game_review_routes
from cloud.game_service import AdminReviewer, GAME_PACKAGE_REVIEWER_ENV
from cloud.identity import IdentityError

PASSTHROUGH = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])


class AdminReviewServiceTests(unittest.TestCase):
    def setUp(self):
        import test_game_visibility_integration as gv

        self.gv = gv
        env = mock.patch.dict(os.environ, {})
        env.start()
        self.addCleanup(env.stop)
        self.base = gv.GameVisibilityIntegrationTests("test_02_static_game_public_auto_publishes_upon_approval")
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        os.environ.pop(GAME_PACKAGE_REVIEWER_ENV, None)  # admins review; the teacher list is empty
        self.games = self.base.games
        self.admin = AdminReviewer("synthetic-admin-uid")

    def submit(self, module_id, visibility="public"):
        zip_bytes = self.gv.make_static_zip(module_id, title="관리자 검토 게임")
        return self.games.submit_game_package(self.gv.TEACHER_A, {
            "privacy_confirmed": True, "rights_confirmed": True, "visibility": visibility,
            "package_base64": base64.b64encode(zip_bytes).decode("ascii")})["id"]

    def test_admin_lists_reads_and_approves_without_the_teacher_reviewer_list(self):
        sub_id = self.submit("mod-admin-approve")
        with self.assertRaises(IdentityError) as teacher_err:
            self.games.list_pending_submissions(self.gv.TEACHER_B)
        self.assertEqual(teacher_err.exception.code, "GAME_REVIEWER_REQUIRED")

        pending = self.games.list_submissions_for_review(self.admin)
        self.assertEqual([row["id"] for row in pending["submissions"]], [sub_id])
        self.assertTrue(pending["submissions"][0]["can_review"])
        detail = self.games.get_submission(self.admin, sub_id)
        self.assertIn("package", detail)

        with mock.patch("google.cloud.firestore.transactional", PASSTHROUGH):
            approved = self.games.approve_submission(self.admin, sub_id)
        self.assertEqual(approved["status"], "approved")
        self.assertTrue(approved["marketplace_shared"])
        stored = self.base.db.collection("gameSubmissions").document(sub_id).get().to_dict()
        self.assertEqual(stored["reviewer_uid"], "admin:synthetic-admin-uid")
        self.assertEqual(stored["approval"]["reviewer_uid"], "admin:synthetic-admin-uid")
        self.assertEqual([row["id"] for row in self.games.list_submissions_for_review(
            self.admin, "approved")["submissions"]], [sub_id])

        with mock.patch("google.cloud.firestore.transactional", PASSTHROUGH):
            revoked = self.games.revoke_submission(self.admin, sub_id, {"reason": "합성 철회 사유"})
        self.assertEqual(revoked["status"], "revoked")

    def test_admin_rejects_with_a_reason(self):
        sub_id = self.submit("mod-admin-reject")
        with self.assertRaises(IdentityError):
            self.games.reject_submission(self.admin, sub_id, {"reason": ""})
        with mock.patch("google.cloud.firestore.transactional", PASSTHROUGH):
            rejected = self.games.reject_submission(self.admin, sub_id, {"reason": "합성 거절 사유"})
        self.assertEqual(rejected["status"], "rejected")
        self.assertEqual(rejected["rejection_reason"], "합성 거절 사유")

    def test_admin_cannot_review_a_game_they_submitted_as_a_teacher(self):
        sub_id = self.submit("mod-admin-self")
        owner = self.base.db.collection("teachers").document(self.gv.TEACHER_A["id"]).get().to_dict()
        same_person = AdminReviewer(owner["uid"])
        with mock.patch("google.cloud.firestore.transactional", PASSTHROUGH):
            for call in (lambda: self.games.approve_submission(same_person, sub_id),
                         lambda: self.games.reject_submission(same_person, sub_id, {"reason": "x"})):
                with self.assertRaises(IdentityError) as err:
                    call()
                self.assertEqual(err.exception.code, "SUBMISSION_SELF_REVIEW_DENIED")

    def test_a_plain_dict_cannot_pose_as_an_admin_reviewer(self):
        self.submit("mod-admin-forged")
        forged = {"id": "admin:x", "role": "platform_admin", "admin_uid": "x", "reviewer_uid": "admin:x"}
        with self.assertRaises(IdentityError):
            self.games.list_submissions_for_review(forged)
        for bad in (None, "", "a" * 200, "has space", "../x"):
            with self.assertRaises(IdentityError):
                AdminReviewer(bad)
        with self.assertRaises(IdentityError):
            self.games.list_submissions_for_review(self.admin, "withdrawn")


class FakeHandler:
    def __init__(self, payload, command="POST", authorization=""):
        self.command = command
        self.headers = {"Authorization": authorization}
        self._payload = payload
        self.sent = None

    def read_json(self):
        return self._payload

    def send_json(self, status, value, headers=()):
        self.sent = (status, value)

    def identity_error(self, error):
        self.sent = (getattr(error, "status", 500), {"code": getattr(error, "code", "ERROR")})


class AdminReviewRouteTests(unittest.TestCase):
    PATH = admin_game_review_routes.PATH

    def route(self, payload, *, mode="cloud", command="POST", state="active", service=None):
        handler = FakeHandler(payload, command=command)
        settings = SimpleNamespace(mode=mode, service_state=state, admin_service_account_email="admin-sa@example.invalid",
                                   service_url="https://teacher.example.invalid")
        handled = admin_game_review_routes.dispatch_admin_game_review_route(
            handler, self.PATH, settings=settings, game_service_provider=lambda: service)
        self.assertTrue(handled)
        return handler.sent

    def test_other_paths_are_not_handled(self):
        self.assertFalse(admin_game_review_routes.dispatch_admin_game_review_route(
            FakeHandler({}), "/api/internal/admin/other", settings=None, game_service_provider=None))

    def test_requires_the_admin_service_identity(self):
        status, body = self.route({"action": "list", "admin_uid": "a1"})
        self.assertEqual((status, body["code"]), (401, "INTERNAL_AUTH_REQUIRED"))
        self.assertEqual(self.route({}, command="GET")[0], 405)

    def test_dispatches_actions_with_an_admin_reviewer(self):
        service = mock.Mock()
        service.list_submissions_for_review.return_value = {"submissions": []}
        service.approve_submission.return_value = {"status": "approved"}
        service.reject_submission.return_value = {"status": "rejected"}
        self.assertEqual(self.route({"action": "list", "admin_uid": "a1", "status": "approved"},
                                    mode="emulator", service=service), (200, {"submissions": []}))
        actor, status = service.list_submissions_for_review.call_args.args
        self.assertIsInstance(actor, AdminReviewer)
        self.assertEqual((actor.admin_uid, status), ("a1", "approved"))
        self.route({"action": "approve", "admin_uid": "a1", "submission_id": "s1"}, mode="emulator", service=service)
        self.assertEqual(service.approve_submission.call_args.args[1], "s1")
        self.route({"action": "reject", "admin_uid": "a1", "submission_id": "s1", "reason": "r"},
                   mode="emulator", service=service)
        self.assertEqual(service.reject_submission.call_args.args[2], {"reason": "r"})
        self.assertEqual(self.route({"action": "delete", "admin_uid": "a1"}, mode="emulator", service=service)[0], 400)
        self.assertEqual(self.route({"action": "list"}, mode="emulator", service=service)[0], 400)

    def test_maintenance_blocks_decisions_but_not_reading(self):
        service = mock.Mock()
        service.list_submissions_for_review.return_value = {"submissions": []}
        self.assertEqual(self.route({"action": "approve", "admin_uid": "a1", "submission_id": "s1"},
                                    mode="emulator", state="maintenance", service=service)[0], 503)
        service.approve_submission.assert_not_called()
        self.assertEqual(self.route({"action": "list", "admin_uid": "a1"}, mode="emulator",
                                    state="maintenance", service=service)[0], 200)


if __name__ == "__main__":
    unittest.main()
