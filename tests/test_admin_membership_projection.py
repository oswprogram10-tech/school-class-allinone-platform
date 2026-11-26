"""Teacher-service side of the admin membership link projection (MEMBERLINK card A)."""
import copy
import dataclasses
import json
import threading
import unittest
import urllib.error
import urllib.request
from types import SimpleNamespace

from cloud.admin_directory_routes import dispatch_admin_directory_route
from cloud.api_server import ThreadingHTTPServer, handler_for, maintenance_write_blocked
from cloud.classroom_data import ClassroomDataService
from cloud.config import Settings
from cloud.identity import IdentityService

TID, UID, SID = "teacher-1", "uid-1", "school-1"
PATH = f"/api/internal/admin/teachers/{TID}/membership"
BODY = {"school_id": SID, "school_name": "서울동마중학교",
        "joined_at": "2026-11-26T01:00:00+00:00", "revision": 3}


class Snap:
    def __init__(self, doc_id, data):
        self.id, self._data, self.exists = doc_id, copy.deepcopy(data), data is not None

    def to_dict(self):
        return copy.deepcopy(self._data)


class Ref:
    def __init__(self, col, doc_id):
        self.col, self.id = col, doc_id

    def get(self, transaction=None):
        return Snap(self.id, self.col.docs.get(self.id))

    def set(self, data, merge=False):
        if merge and self.id in self.col.docs:
            self.col.docs[self.id].update(copy.deepcopy(data))
        else:
            self.col.docs[self.id] = copy.deepcopy(data)


class Query:
    def __init__(self, col, filters=()):
        self.col, self.filters = col, tuple(filters)

    def where(self, field, op, value):
        return Query(self.col, self.filters + ((field, value),))

    def stream(self):
        for doc_id, data in list(self.col.docs.items()):
            if all(data.get(f) == v for f, v in self.filters):
                yield Snap(doc_id, data)


class Col:
    def __init__(self):
        self.docs = {}

    def document(self, doc_id):
        return Ref(self, doc_id)

    def where(self, field, op, value):
        return Query(self).where(field, op, value)


class Db:
    def __init__(self):
        self.cols = {}

    def collection(self, name):
        return self.cols.setdefault(name, Col())

    def transaction(self):
        return SimpleNamespace(set=lambda ref, data, merge=False: ref.set(data, merge=merge))

    def snapshot(self):
        return {n: copy.deepcopy(c.docs) for n, c in self.cols.items() if c.docs}


class NotFound(Exception):
    pass


class Handler:
    command = "POST"

    def __init__(self, body, headers=None):
        self.body, self.headers, self.result, self.max_bytes = body, headers or {}, None, None

    def read_json(self, max_bytes=0):
        self.max_bytes = max_bytes
        return self.body

    def send_json(self, status, body, headers=()):
        self.result = (status, body)


class MembershipProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig = IdentityService._transactional
        IdentityService._transactional = property(lambda self: (lambda fn: fn))

    @classmethod
    def tearDownClass(cls):
        IdentityService._transactional = cls._orig

    def setUp(self):
        self.db = Db()
        self.auth_user = SimpleNamespace(disabled=False, email="t@example.invalid")
        self.identity = object.__new__(IdentityService)
        self.identity.db = self.db
        self.identity.app = object()
        self.identity.auth = SimpleNamespace(
            get_user=lambda uid, app: self.auth_user, UserNotFoundError=NotFound)
        self.identity.settings = SimpleNamespace()
        self.db.collection("teachers").document(TID).set(
            {"uid": UID, "name": "김선생", "email": "t@example.invalid", "active": True})
        self.db.collection("uidMappings").document(UID).set(
            {"app_user_id": TID, "role": "teacher", "active": True})
        self.settings = Settings.load({})

    def post(self, body=None, path=PATH, settings=None, headers=None):
        handler = Handler(dict(BODY) if body is None else body, headers)
        self.assertTrue(dispatch_admin_directory_route(
            handler, path, settings=settings or self.settings, identity_provider=lambda: self.identity))
        return handler.result

    def docs(self, name):
        return self.db.collection(name).docs

    def test_requires_service_authentication(self):
        settings = Settings.load({
            "THINKGROW_ENV": "cloud", "GCLOUD_PROJECT": "synthetic-project",
            "THINKGROW_PUBLIC_ORIGIN": "https://example.invalid",
            "THINKGROW_SERVICE_URL": "https://api.example.invalid",
            "THINKGROW_ADMIN_SERVICE_ACCOUNT_EMAIL": "admin@synthetic-project.iam.gserviceaccount.com"})
        before = self.db.snapshot()
        status, body = self.post(settings=settings)
        self.assertIn(status, (401, 403))
        self.assertEqual(self.db.snapshot(), before)

    def test_body_validation(self):
        bad = [
            {k: v for k, v in BODY.items() if k != "revision"},
            {**BODY, "extra": 1},
            {**BODY, "school_id": "bad id!"},
            {**BODY, "school_id": "a" * 129},
            {**BODY, "school_name": "   "},
            {**BODY, "school_name": "가" * 121},
            {**BODY, "joined_at": ""},
            {**BODY, "joined_at": "x" * 201},
            {**BODY, "revision": 0},
            {**BODY, "revision": True},
            {**BODY, "revision": "3"},
        ]
        for body in bad:
            with self.subTest(body=body):
                result = self.post(body)
                self.assertEqual((result[0], result[1]["code"]), (400, "INVALID_REQUEST"))
        self.assertNotIn("schoolMemberships", self.db.snapshot())
        ok = self.post({**BODY, "school_name": "  서울동마중학교  ", "revision": 1})
        self.assertEqual(ok[0], 200)
        self.assertEqual(ok[1]["school_name"], "서울동마중학교")

    def test_body_limit_is_small(self):
        handler = Handler(dict(BODY))
        dispatch_admin_directory_route(handler, PATH, settings=self.settings,
                                       identity_provider=lambda: self.identity)
        self.assertEqual(handler.max_bytes, 4096)

    def test_teacher_missing_or_bad_id_is_404(self):
        self.assertEqual(self.post(path="/api/internal/admin/teachers/nobody/membership")[1]["code"],
                         "TEACHER_NOT_FOUND")
        self.assertEqual(self.post(path="/api/internal/admin/teachers/bad id/membership")[0], 404)

    def test_inactive_teacher_or_account_is_409(self):
        self.auth_user.disabled = True
        self.assertEqual(self.post()[1]["code"], "TEACHER_INACTIVE")
        self.auth_user.disabled = False
        self.auth_user.email = "other@example.invalid"
        self.assertEqual(self.post()[0], 409)
        self.auth_user.email = "t@example.invalid"

        def missing(uid, app):
            raise NotFound()
        self.identity.auth.get_user = missing
        self.assertEqual(self.post()[1]["code"], "TEACHER_INACTIVE")
        self.identity.auth.get_user = lambda uid, app: self.auth_user
        self.docs("teachers")[TID]["active"] = False
        self.assertEqual(self.post()[1]["code"], "TEACHER_INACTIVE")
        self.assertNotIn("schoolMemberships", self.db.snapshot())

    def test_other_school_active_membership_is_409(self):
        self.db.collection("schoolMemberships").document(TID).set(
            {"uid": UID, "school_id": "school-2", "state": "active"})
        before = self.db.snapshot()
        result = self.post()
        self.assertEqual((result[0], result[1]["code"]), (409, "TEACHER_ALREADY_AFFILIATED"))
        self.assertEqual(self.db.snapshot(), before)

    def test_school_projection_conflict_is_409(self):
        self.db.collection("schools").document(SID).set({"school_id": "different", "name": "x"})
        before = self.db.snapshot()
        result = self.post()
        self.assertEqual((result[0], result[1]["code"]), (409, "SCHOOL_DATA_CONFLICT"))
        self.assertEqual(self.db.snapshot(), before)

    def test_success_writes_three_documents_and_audit_then_is_idempotent(self):
        status, body = self.post()
        self.assertEqual(status, 200)
        self.assertEqual(body, {"teacher_id": TID, "school_id": SID, "school_name": BODY["school_name"],
                                "state": "active", "updated": True})
        membership = self.docs("schoolMemberships")[TID]
        self.assertEqual({k: membership[k] for k in membership if k != "updated_at"}, {
            "schema_version": 1, "teacher_id": TID, "uid": UID, "school_id": SID, "state": "active",
            "joined_at": BODY["joined_at"], "display_name": "김선생", "revision": 3,
            "source": "admin_membership_link"})
        school = self.docs("schools")[SID]
        self.assertEqual((school["school_id"], school["name"], school["status"]),
                         (SID, BODY["school_name"], "active"))
        teacher = self.docs("teachers")[TID]
        self.assertEqual((teacher["school_id"], teacher["school_name"]), (SID, BODY["school_name"]))
        self.assertEqual((teacher["uid"], teacher["email"], teacher["name"], teacher["active"]),
                         (UID, "t@example.invalid", "김선생", True))
        audits = list(self.docs("auditLogs").values())
        self.assertEqual(len(audits), 1)
        self.assertEqual({k: audits[0][k] for k in audits[0] if k != "at"}, {
            "action": "school_membership_link", "teacher_id": TID, "school_id": SID,
            "source": "admin_service"})
        before = self.db.snapshot()
        again = self.post()
        self.assertEqual((again[0], again[1]["updated"]), (200, False))
        self.assertEqual(self.db.snapshot(), before)
        self.assertEqual(len(self.docs("auditLogs")), 1)

    def test_changed_revision_updates_again(self):
        self.post()
        status, body = self.post({**BODY, "revision": 4})
        self.assertEqual((status, body["updated"]), (200, True))
        self.assertEqual(self.docs("schoolMemberships")[TID]["revision"], 4)
        self.assertEqual(len(self.docs("auditLogs")), 2)

    def test_suspended_membership_becomes_active(self):
        self.db.collection("schoolMemberships").document(TID).set(
            {"uid": UID, "school_id": "school-2", "state": "suspended"})
        status, body = self.post()
        self.assertEqual((status, body["updated"]), (200, True))
        self.assertEqual(self.docs("schoolMemberships")[TID]["state"], "active")
        self.assertEqual(self.docs("schoolMemberships")[TID]["school_id"], SID)

    def test_profile_reflects_link_and_existing_classes_are_untouched(self):
        self.assertEqual(self.identity._teacher_profile(UID)["membership_status"], "legacy_unassigned")
        self.db.collection("classes").document("class-old").set(
            {"owner_id": TID, "active": True, "name": "기존 학급", "created_at": None})
        classes_before = copy.deepcopy(self.docs("classes"))
        self.assertEqual(self.post()[0], 200)
        profile = self.identity._teacher_profile(UID)
        self.assertEqual((profile["membership_status"], profile["school_id"], profile["school_name"]),
                         ("active", SID, BODY["school_name"]))
        self.assertEqual(self.docs("classes"), classes_before)
        self.assertNotIn("school_id", self.docs("classes")["class-old"])
        service = object.__new__(ClassroomDataService)
        service.db, service.identity = self.db, self.identity
        rows = service.list_classes({"id": TID, "role": "teacher"})
        self.assertEqual([r["id"] for r in rows], ["class-old"])
        for name in ("classMemberships", "students"):
            self.assertNotIn(name, self.db.cols)

    def test_maintenance_returns_503_before_the_route(self):
        settings = dataclasses.replace(Settings.load({}), service_state="maintenance")
        self.assertTrue(maintenance_write_blocked(settings, PATH, "POST"))
        self.assertFalse(maintenance_write_blocked(settings, PATH, "GET"))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(settings))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(lambda: (server.shutdown(), server.server_close(), thread.join(timeout=5)))
        request = urllib.request.Request(
            f"http://127.0.0.1:{server.server_port}{PATH}", data=json.dumps(BODY).encode(),
            headers={"Content-Type": "application/json"}, method="POST")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with self.assertRaises(urllib.error.HTTPError) as caught:
            opener.open(request, timeout=10)
        self.assertEqual(caught.exception.code, 503)
        self.assertEqual(json.loads(caught.exception.read())["code"], "MAINTENANCE_READ_ONLY")

    def test_membership_path_rejects_get(self):
        handler = Handler(None)
        handler.command = "GET"
        dispatch_admin_directory_route(handler, PATH, settings=self.settings,
                                       identity_provider=lambda: self.identity)
        self.assertEqual(handler.result[0], 405)


if __name__ == "__main__":
    unittest.main()
