"""School administrators decide teacher sign-ups and deactivate or reactivate teachers.

Synthetic in-memory records only. The school registry is a fake bridge that
records what would be sent; no Firebase project or real account is touched.
"""
import unittest
from types import SimpleNamespace

from cloud.identity import IdentityError
from cloud.school_admin_routes import dispatch_school_admin_route
from cloud.school_admin_teachers import SchoolAdminTeacherService
from test_school_admin_dashboard import MockFirestore, MockHandler, make_identity, seed_common

ADMIN = {"id": "admin-a", "role": "school_admin", "school_id": "school-a"}


class FakeBridge:
    def __init__(self, responses=None, error=None):
        self.calls = []
        self.responses = responses or {}
        self.error = error

    def school_admin_post(self, path, payload):
        self.calls.append((path, dict(payload)))
        if self.error is not None:
            raise self.error
        for suffix, response in self.responses.items():
            if path.endswith(suffix):
                return response
        return {}


def request_row(**changes):
    row = {"request_id": "req_1", "name": "합성교사", "email": "t@example.invalid",
           "status": "pending", "created_at": "2026-11-13T00:00:00+00:00", "revision": 1,
           "invite_id": "secret-invite", "decided_by_admin_uid": "x", "internal_note": "운영 메모"}
    row.update(changes)
    return row


class TeacherServiceTests(unittest.TestCase):
    def setUp(self):
        self.db = MockFirestore()
        seed_common(self.db)
        self.identity = make_identity(self.db)
        self.service = SchoolAdminTeacherService(self.identity)
        self.bridge = FakeBridge({
            "/join-requests/list": {"pending_count": 1, "requests": [request_row()]},
            "/approve": request_row(status="approved", revision=2),
            "/reject": request_row(status="rejected", revision=2, public_reason="재직 확인 불가"),
        })
        self.service.bridge = self.bridge
        # A teacher whose membership document is keyed by teacher ID (as the
        # identity session reads it).
        self.db.collection("teachers").document("teacher-x").set(
            {"uid": "uid-teacher-x", "active": True, "name": "합성교사X", "email": "x@example.invalid"})
        self.db.collection("schoolMemberships").document("teacher-x").set(
            {"school_id": "school-a", "teacher_id": "teacher-x", "state": "active"})
        self.db.collection("uidMappings").document("uid-teacher-x").set(
            {"role": "teacher", "app_user_id": "teacher-x", "active": True})

    def test_list_sends_the_admins_school_and_keeps_only_safe_fields(self):
        result = self.service.list_requests(ADMIN, "bogus")
        self.assertEqual(self.bridge.calls[-1], ("/join-requests/list", {
            "school_id": "school-a", "school_admin_id": "admin-a", "status": "pending"}))
        row = result["requests"][0]
        self.assertEqual(row["name"], "합성교사")
        for hidden in ("invite_id", "decided_by_admin_uid", "internal_note"):
            self.assertNotIn(hidden, row)

    def test_decisions_are_forwarded_and_audited(self):
        approved = self.service.decide_request(ADMIN, {"request_id": "req_1", "decision": "approve",
                                                       "expected_revision": 1})
        self.assertEqual(approved["request"]["status"], "approved")
        self.assertEqual(self.bridge.calls[-1], ("/join-requests/req_1/approve", {
            "school_id": "school-a", "school_admin_id": "admin-a", "expected_revision": 1}))
        self.service.decide_request(ADMIN, {"request_id": "req_1", "decision": "reject",
                                            "expected_revision": 1, "public_reason": " 재직 확인 불가 "})
        self.assertEqual(self.bridge.calls[-1][1]["public_reason"], "재직 확인 불가")
        self.service.decide_request(ADMIN, {"request_id": "req_1", "decision": "revoke",
                                            "expected_revision": 2})
        self.assertEqual(self.bridge.calls[-1][0], "/join-requests/req_1/revoke-approval")
        actions = sorted(doc.to_dict()["action"] for doc in self.db.collection("auditLogs").stream())
        self.assertEqual(actions, ["school_admin.join_request.approve",
                                   "school_admin.join_request.reject",
                                   "school_admin.join_request.revoke"])

    def test_bad_decisions_are_refused_before_the_registry(self):
        for payload in ({"request_id": "../x", "decision": "approve", "expected_revision": 1},
                        {"request_id": "req_1", "decision": "delete", "expected_revision": 1},
                        {"request_id": "req_1", "decision": "approve", "expected_revision": True},
                        {"request_id": "req_1", "decision": "reject", "expected_revision": 1,
                         "public_reason": "가" * 501}):
            with self.assertRaises(IdentityError):
                self.service.decide_request(ADMIN, payload)
        self.assertEqual(self.bridge.calls, [])

    def test_only_school_admins_of_an_active_school_can_act(self):
        with self.assertRaises(IdentityError) as raised:
            self.service.list_requests({"id": "teacher-0", "role": "teacher"})
        self.assertEqual(raised.exception.code, "SCHOOL_ADMIN_REQUIRED")
        with self.assertRaises(IdentityError):
            self.service.list_requests({"id": "admin-a", "role": "school_admin", "school_id": "school-b"})
        self.assertEqual(self.bridge.calls, [])

    def test_without_registry_requests_are_unavailable(self):
        self.service.bridge = None
        with self.assertRaises(IdentityError) as raised:
            self.service.list_requests(ADMIN)
        self.assertEqual(raised.exception.code, "ENROLLMENT_UNAVAILABLE")

    def test_list_teachers_is_school_scoped(self):
        self.db.collection("teachers").document("teacher-b").set(
            {"uid": "uid-b", "active": True, "name": "다른학교교사"})
        self.db.collection("schoolMemberships").document("teacher-b").set(
            {"school_id": "school-b", "teacher_id": "teacher-b", "state": "active"})
        names = [row["name"] for row in self.service.list_teachers(ADMIN)["teachers"]]
        self.assertIn("합성교사X", names)
        self.assertNotIn("다른학교교사", names)

    def test_deactivate_teacher_blocks_login_and_keeps_records(self):
        self.db.collection("classes").document("class-x").set(
            {"school_id": "school-a", "owner_id": "teacher-x", "active": True, "name": "엑스반"})
        result = self.service.deactivate_teacher(ADMIN, {"teacher_id": "teacher-x"})
        self.assertEqual(result, {"teacher_id": "teacher-x", "state": "inactive"})
        self.assertEqual(self.bridge.calls[-1], ("/teachers/teacher-x/suspend",
                                                 {"school_id": "school-a", "school_admin_id": "admin-a"}))
        teacher = self.db.collection("teachers").document("teacher-x").get().to_dict()
        self.assertFalse(teacher["active"])
        self.assertEqual(teacher["deactivated_by"], "school_admin:admin-a")
        self.assertFalse(self.db.collection("uidMappings").document("uid-teacher-x").get().to_dict()["active"])
        self.assertEqual(self.db.collection("schoolMemberships").document("teacher-x").get().to_dict()["state"],
                         "suspended")
        self.assertTrue(self.identity.auth.disabled["uid-teacher-x"])
        self.assertIn("uid-teacher-x", self.identity.auth.revoked)
        self.assertTrue(self.db.collection("classes").document("class-x").get().to_dict()["active"])
        listed = {row["teacher_id"]: row["state"] for row in self.service.list_teachers(ADMIN)["teachers"]}
        self.assertEqual(listed["teacher-x"], "inactive")

    def test_deactivate_refuses_other_schools_and_registry_failures(self):
        self.db.collection("teachers").document("teacher-b").set({"uid": "uid-b", "active": True})
        self.db.collection("schoolMemberships").document("teacher-b").set(
            {"school_id": "school-b", "teacher_id": "teacher-b", "state": "active"})
        with self.assertRaises(IdentityError) as raised:
            self.service.deactivate_teacher(ADMIN, {"teacher_id": "teacher-b"})
        self.assertEqual(raised.exception.status, 404)
        self.assertTrue(self.db.collection("teachers").document("teacher-b").get().to_dict()["active"])

        self.service.bridge = FakeBridge(error=IdentityError("연결 실패", 503, "ENROLLMENT_UNAVAILABLE"))
        with self.assertRaises(IdentityError):
            self.service.deactivate_teacher(ADMIN, {"teacher_id": "teacher-x"})
        self.assertTrue(self.db.collection("teachers").document("teacher-x").get().to_dict()["active"])

    def test_teacher_without_registry_membership_is_still_deactivated(self):
        self.service.bridge = FakeBridge(error=IdentityError("없음", 404, "APPLICATION_NOT_FOUND"))
        self.service.deactivate_teacher(ADMIN, {"teacher_id": "teacher-x"})
        self.assertFalse(self.db.collection("teachers").document("teacher-x").get().to_dict()["active"])

    def test_deactivate_refuses_a_non_teacher_mapping(self):
        self.db.collection("uidMappings").document("uid-teacher-x").set(
            {"role": "school_admin", "app_user_id": "admin-z", "active": True})
        with self.assertRaises(IdentityError) as raised:
            self.service.deactivate_teacher(ADMIN, {"teacher_id": "teacher-x"})
        self.assertEqual(raised.exception.code, "ACCOUNT_ROLE_CONFLICT")
        self.assertTrue(self.db.collection("teachers").document("teacher-x").get().to_dict()["active"])

    def test_reactivate_restores_sign_in_for_a_teacher_this_school_deactivated(self):
        self.service.deactivate_teacher(ADMIN, {"teacher_id": "teacher-x"})
        result = self.service.reactivate_teacher(ADMIN, {"teacher_id": "teacher-x"})
        self.assertEqual(result, {"teacher_id": "teacher-x", "state": "active"})
        self.assertEqual(self.bridge.calls[-1], ("/teachers/teacher-x/reactivate",
                                                 {"school_id": "school-a", "school_admin_id": "admin-a"}))
        teacher = self.db.collection("teachers").document("teacher-x").get().to_dict()
        self.assertTrue(teacher["active"])
        self.assertEqual(teacher["reactivated_by"], "school_admin:admin-a")
        self.assertTrue(self.db.collection("uidMappings").document("uid-teacher-x").get().to_dict()["active"])
        self.assertEqual(self.db.collection("schoolMemberships").document("teacher-x").get().to_dict()["state"],
                         "active")
        self.assertFalse(self.identity.auth.disabled["uid-teacher-x"])
        listed = {row["teacher_id"]: row["state"] for row in self.service.list_teachers(ADMIN)["teachers"]}
        self.assertEqual(listed["teacher-x"], "active")
        actions = [row.to_dict()["action"] for row in self.db.collection("auditLogs").stream()]
        self.assertIn("school_admin.teacher.reactivate", actions)

        calls = len(self.bridge.calls)
        self.assertEqual(self.service.reactivate_teacher(ADMIN, {"teacher_id": "teacher-x"})["state"], "active")
        self.assertEqual(len(self.bridge.calls), calls)

    def test_reactivate_refuses_other_schools_and_other_deactivations(self):
        self.service.deactivate_teacher(ADMIN, {"teacher_id": "teacher-x"})
        other_admin = {"id": "admin-b", "role": "school_admin", "school_id": "school-b"}
        with self.assertRaises(IdentityError) as raised:
            self.service.reactivate_teacher(other_admin, {"teacher_id": "teacher-x"})
        self.assertEqual(raised.exception.status, 404)

        # A teacher turned off some other way is not revived from this screen.
        self.db.collection("teachers").document("teacher-x").update({"deactivated_by": "teacher:self"})
        with self.assertRaises(IdentityError) as raised:
            self.service.reactivate_teacher(ADMIN, {"teacher_id": "teacher-x"})
        self.assertEqual(raised.exception.code, "TEACHER_NOT_REACTIVATABLE")
        self.assertFalse(self.db.collection("teachers").document("teacher-x").get().to_dict()["active"])
        self.assertTrue(self.identity.auth.disabled["uid-teacher-x"])

    def test_registry_failure_leaves_the_teacher_deactivated(self):
        self.service.deactivate_teacher(ADMIN, {"teacher_id": "teacher-x"})
        self.service.bridge = FakeBridge(error=IdentityError("연결 실패", 503, "ENROLLMENT_UNAVAILABLE"))
        with self.assertRaises(IdentityError):
            self.service.reactivate_teacher(ADMIN, {"teacher_id": "teacher-x"})
        self.assertFalse(self.db.collection("teachers").document("teacher-x").get().to_dict()["active"])
        self.assertTrue(self.identity.auth.disabled["uid-teacher-x"])
        # A teacher with no registry membership (linked before the registry) is still restored.
        self.service.bridge = FakeBridge(error=IdentityError("없음", 404, "APPLICATION_NOT_FOUND"))
        self.assertEqual(self.service.reactivate_teacher(ADMIN, {"teacher_id": "teacher-x"})["state"], "active")


class Handler(MockHandler):
    def read_json(self, **_kwargs):
        return self.body


class TeacherRouteTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        test = self

        class Service:
            def list_requests(self, actor, status):
                test.calls.append(("list", status))
                return {"requests": []}

            def decide_request(self, actor, payload):
                test.calls.append(("decide", payload))
                return {"request": {}}

            def list_teachers(self, actor):
                return {"teachers": []}

            def deactivate_teacher(self, actor, payload):
                test.calls.append(("deactivate", payload))
                return {}

            def reactivate_teacher(self, actor, payload):
                test.calls.append(("reactivate", payload))
                return {}

        self.service = Service()
        self.settings = SimpleNamespace(mode="cloud", public_origin="https://example.test")
        self.identity = SimpleNamespace(session=lambda cookie: ADMIN)

    def dispatch(self, handler, path):
        return dispatch_school_admin_route(
            handler, path, settings=self.settings, identity_provider=lambda: self.identity,
            dashboard_provider=None, provisioning_provider=None,
            teachers_provider=lambda: self.service)

    def test_reads_and_writes_are_routed_with_origin_check(self):
        handler = Handler("GET", "/api/essay/school-admin/teacher-requests?status=approved")
        self.assertTrue(self.dispatch(handler, "/api/essay/school-admin/teacher-requests"))
        self.assertEqual(handler.status, 200)
        self.assertEqual(self.calls[-1], ("list", "approved"))
        self.assertIn(("Cache-Control", "no-store"), handler.response_headers)

        blocked = Handler("POST", "/api/essay/school-admin/teachers/deactivate",
                          headers={"Origin": "https://evil.example"}, body={"teacher_id": "t"})
        self.dispatch(blocked, "/api/essay/school-admin/teachers/deactivate")
        self.assertEqual(blocked.status, 403)
        self.assertNotIn("deactivate", [call[0] for call in self.calls])

        allowed = Handler("POST", "/api/essay/school-admin/teachers/deactivate",
                          headers={"Origin": "https://example.test"}, body={"teacher_id": "t"})
        self.dispatch(allowed, "/api/essay/school-admin/teachers/deactivate")
        self.assertEqual(allowed.status, 200)
        self.assertEqual(self.calls[-1], ("deactivate", {"teacher_id": "t"}))

        wrong_method = Handler("GET", "/api/essay/school-admin/teachers/deactivate")
        self.assertFalse(self.dispatch(wrong_method, "/api/essay/school-admin/teachers/deactivate"))

        restore = Handler("POST", "/api/essay/school-admin/teachers/reactivate",
                          headers={"Origin": "https://example.test"}, body={"teacher_id": "t"})
        self.dispatch(restore, "/api/essay/school-admin/teachers/reactivate")
        self.assertEqual(restore.status, 200)
        self.assertEqual(self.calls[-1], ("reactivate", {"teacher_id": "t"}))
        blocked_restore = Handler("POST", "/api/essay/school-admin/teachers/reactivate",
                                  headers={"Origin": "https://evil.example"}, body={"teacher_id": "t"})
        self.dispatch(blocked_restore, "/api/essay/school-admin/teachers/reactivate")
        self.assertEqual(blocked_restore.status, 403)


if __name__ == "__main__":
    unittest.main()
