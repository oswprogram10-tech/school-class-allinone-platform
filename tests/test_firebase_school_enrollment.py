"""Synthetic end-to-end tests for online school-approved teacher enrollment."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from http.client import HTTPConnection
import hashlib
import json
import os
import secrets
import threading
import unittest
import uuid

from cloud.api_server import ThreadingHTTPServer, handler_for
from cloud.config import Settings
from cloud.identity import IdentityError, IdentityService
from cloud.school_enrollment import _school_projection


EMULATOR = bool(os.environ.get("FIREBASE_AUTH_EMULATOR_HOST")
                and os.environ.get("FIRESTORE_EMULATOR_HOST"))


class SchoolProjectionTests(unittest.TestCase):
    def test_registry_name_replaces_stale_local_school_name(self):
        projection = _school_projection(
            "synthetic-school", "Renamed Synthetic School",
            {"school_id": "synthetic-school", "name": "Old Synthetic School", "status": "active"},
        )
        self.assertEqual(projection, {
            "school_id": "synthetic-school",
            "name": "Renamed Synthetic School",
            "status": "active",
        })

    def test_projection_refuses_a_different_school_id(self):
        with self.assertRaises(IdentityError) as raised:
            _school_projection(
                "requested-school", "Requested School",
                {"school_id": "different-school", "name": "Existing School", "status": "active"},
            )
        self.assertEqual((raised.exception.status, raised.exception.code),
                         (409, "ENROLLMENT_DATA_CONFLICT"))


@unittest.skipUnless(EMULATOR, "Requires isolated demo Firebase Auth and Firestore emulators")
class FirebaseSchoolEnrollmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = Settings.load()
        if base.mode != "emulator" or not base.project_id.startswith("demo-"):
            raise RuntimeError("School enrollment tests refuse live Firebase projects")
        cls.settings = replace(base, teacher_signup_mode="school_approval")
        cls.identity = IdentityService(cls.settings)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0),
                                         handler_for(cls.settings, identity_service=cls.identity))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)

    def setUp(self):
        self.docs = []
        self.auth_uids = []
        self.school_id = uuid.uuid4().hex
        self.invite_id = "inv_" + secrets.token_urlsafe(12)
        self.secret = secrets.token_urlsafe(32)
        self.code = "SGI1." + self.invite_id + "." + self.secret
        self.email = "school-" + uuid.uuid4().hex + "@example.invalid"
        self.school_ref = self.identity.db.collection("schools").document(self.school_id)
        self.invite_ref = self.identity.db.collection("schoolInvites").document(self.invite_id)
        now = datetime.now(timezone.utc)
        self.school_ref.set({
            "schema_version": 1, "school_id": self.school_id, "name": "합성 초등학교",
            "name_key": "합성초등학교", "region": "합성 지역", "status": "active",
            "created_at": now.isoformat(), "updated_at": now.isoformat(), "revision": 1,
        })
        self.invite_ref.set({
            "schema_version": 1, "invite_id": self.invite_id, "school_id": self.school_id,
            "token_hash": hashlib.sha256(self.code.encode()).hexdigest(), "hash_version": "sha256-v1",
            "status": "active", "expires_at": (now + timedelta(days=30)).isoformat(),
            "max_uses": 2, "successful_uses": 0, "reserved_uses": 0,
            "created_by_admin_uid": "synthetic-admin", "generation": 1, "revision": 1,
            "created_at": now.isoformat(), "updated_at": now.isoformat(),
        })
        self.docs.extend([self.school_ref, self.invite_ref])

    def tearDown(self):
        for uid in self.auth_uids:
            try:
                self.identity.auth.delete_user(uid, app=self.identity.app)
            except Exception:
                pass
        for ref in self.docs:
            try:
                ref.delete()
            except Exception:
                pass

    def call(self, path, payload=None, origin=None):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=20)
        try:
            headers = {}
            if payload is not None:
                headers = {"Content-Type": "application/json", "Origin": origin or self.settings.public_origin}
            connection.request("POST" if payload is not None else "GET", path,
                               json.dumps(payload) if payload is not None else None, headers)
            response = connection.getresponse()
            body = response.read()
            return response.status, json.loads(body) if body else {}, dict(response.getheaders())
        finally:
            connection.close()

    def apply(self):
        status, preview, _ = self.call("/api/essay/signup-school-preview", {"invite_code": self.code})
        self.assertEqual(status, 200)
        self.assertEqual(preview, {"school_name": "합성 초등학교", "region": "합성 지역", "can_signup": True})
        status, result, _ = self.call("/api/essay/join-requests", {
            "invite_code": self.code, "name": "합성 교사", "email": self.email
        })
        self.assertEqual(status, 202, result)
        self.request_id, self.applicant_key = result["request_id"], result["applicant_key"]
        request_ref = self.identity.db.collection("teacherJoinRequests").document(self.request_id)
        self.docs.append(request_ref)
        return request_ref

    def approve_synthetically(self, request_ref):
        # Mirrors the separately tested administrator approval contract; no production API is called.
        now = datetime.now(timezone.utc)
        request = request_ref.get().to_dict()
        request_ref.update({
            "status": "approved", "approval_expires_at": (now + timedelta(days=7)).isoformat(),
            "approval_revision": 2, "decided_by_admin_uid": "synthetic-admin",
            "decided_at": now.isoformat(), "capacity_reserved": True, "revision": 2,
            "updated_at": now.isoformat(),
        })
        self.invite_ref.update({"reserved_uses": 1, "revision": 2, "updated_at": now.isoformat()})
        email_ref = self.identity.db.collection("teacherJoinRequestEmailIndex").document(
            hashlib.sha256(self.email.casefold().encode()).hexdigest())
        email_ref.update({"status": "approved", "updated_at": now.isoformat()})
        self.docs.append(email_ref)

    def assert_no_auth_user(self):
        with self.assertRaises(self.identity.auth.UserNotFoundError):
            self.identity.auth.get_user_by_email(self.email, app=self.identity.app)

    def test_application_is_pending_without_auth_password_or_reserved_capacity(self):
        bad_status, invalid, _ = self.call("/api/essay/signup-school-preview", {"invite_code": "not-a-code"})
        self.assertEqual(bad_status, 200)
        self.assertFalse(invalid["can_signup"])
        status, error, _ = self.call("/api/essay/join-requests", {
            "invite_code": self.code, "name": "합성 교사", "email": self.email, "password": "not-accepted"
        })
        self.assertEqual(status, 400)
        self.assertEqual(error["code"], "PASSWORD_NOT_ALLOWED")
        self.assert_no_auth_user()

        request_ref = self.apply()
        row = request_ref.get().to_dict()
        self.assertEqual(row["status"], "pending")
        self.assertFalse(row["capacity_reserved"])
        self.assertEqual(self.invite_ref.get().to_dict()["reserved_uses"], 0)
        self.assertEqual(len(row["applicant_key_hash"]), 64)
        self.assertNotIn(self.applicant_key, json.dumps(row))
        self.assertNotIn("password", row)
        self.assert_no_auth_user()

        status, error, _ = self.call("/api/essay/join-requests/status", {
            "request_id": self.request_id, "applicant_key": "x" * 48
        })
        self.assertEqual((status, error["code"]), (404, "APPLICATION_NOT_FOUND"))
        status, state, _ = self.call("/api/essay/join-requests/status", {
            "request_id": self.request_id, "applicant_key": self.applicant_key
        })
        self.assertEqual((status, state["status"]), (200, "pending"))
        self.assertNotIn("internal_note", state)
        status, withdrawn, _ = self.call("/api/essay/join-requests/withdraw", {
            "request_id": self.request_id, "applicant_key": self.applicant_key
        })
        self.assertEqual((status, withdrawn["status"]), (200, "withdrawn"))
        self.assertFalse(self.identity.db.collection("teacherJoinRequestEmailIndex").document(
            hashlib.sha256(self.email.casefold().encode()).hexdigest()).get().exists)

    def test_approved_registration_creates_one_auth_profile_membership_and_consumes_one_seat(self):
        request_ref = self.apply()
        self.approve_synthetically(request_ref)
        status, error, _ = self.call("/api/essay/register", {
            "name": "위조 교사", "login": self.email, "signup_invite": self.code,
            "password": "Synthetic-Password-123"
        })
        self.assertEqual(status, 400)
        self.assertEqual(error["code"], "APPROVED_APPLICATION_REQUIRED")
        self.assert_no_auth_user()

        base = {"request_id": self.request_id, "applicant_key": self.applicant_key,
                "approval_revision": 2, "password": "Synthetic-Password-123"}
        status, error, _ = self.call("/api/essay/register", {**base, "email": "other@example.invalid"})
        self.assertEqual((status, error["code"]), (409, "APPROVED_EMAIL_MISMATCH"))
        self.assert_no_auth_user()

        status, result, _ = self.call("/api/essay/register", {**base, "email": self.email})
        self.assertEqual(status, 201, result)
        self.assertTrue(result["success"])
        self.assertEqual(result["school_id"], self.school_id)
        auth_user = self.identity.auth.get_user_by_email(self.email, app=self.identity.app)
        self.auth_uids.append(auth_user.uid)
        request = request_ref.get().to_dict()
        self.assertEqual(request["status"], "completed")
        self.assertFalse(request["capacity_reserved"])
        self.assertEqual(request["completed_teacher_id"], result["id"])
        teacher_ref = self.identity.db.collection("teachers").document(result["id"])
        teacher = teacher_ref.get().to_dict()
        self.docs.append(teacher_ref)
        self.assertEqual(teacher["school_id"], self.school_id)
        self.assertEqual(teacher["uid"], auth_user.uid)
        membership_ref = self.identity.db.collection("schoolMemberships").document(result["id"])
        membership = membership_ref.get().to_dict()
        self.docs.extend([membership_ref,
                          self.identity.db.collection("uidMappings").document(auth_user.uid),
                          self.identity.db.collection("teacherEmails").document(
                              hashlib.sha256(self.email.casefold().encode()).hexdigest()),
                          self.identity.db.collection("teacherRecovery").document(auth_user.uid)])
        self.assertEqual(membership["school_id"], self.school_id)
        self.assertEqual(membership["state"], "active")
        recovery = self.identity.db.collection("teacherRecovery").document(auth_user.uid).get().to_dict()
        self.assertNotIn(result["recovery_code"], json.dumps(recovery, default=str))
        invite = self.invite_ref.get().to_dict()
        self.assertEqual((invite["reserved_uses"], invite["successful_uses"]), (0, 1))
        self.assertFalse(self.identity.db.collection("teacherJoinRequestEmailIndex").document(
            hashlib.sha256(self.email.casefold().encode()).hexdigest()).get().exists)

        status, state, _ = self.call("/api/essay/join-requests/status", {
            "request_id": self.request_id, "applicant_key": self.applicant_key
        })
        self.assertEqual((status, state["status"]), (200, "completed"))
        self.assertNotIn("internal_note", state)
        status, replay, _ = self.call("/api/essay/register", {**base, "email": self.email})
        self.assertEqual((status, replay["code"]), (409, "REGISTRATION_COMPLETED"))
        login_status, user, headers = self.call("/api/essay/login", {
            "login": self.email, "password": "Synthetic-Password-123"
        })
        self.assertEqual(login_status, 200, user)
        self.assertEqual(user["id"], result["id"])
        self.assertIn("Set-Cookie", headers)

    def test_approved_withdrawal_releases_reservation_once(self):
        request_ref = self.apply()
        self.approve_synthetically(request_ref)
        status, result, _ = self.call("/api/essay/join-requests/withdraw", {
            "request_id": self.request_id, "applicant_key": self.applicant_key
        })
        self.assertEqual((status, result["status"]), (200, "withdrawn"))
        self.assertEqual(self.invite_ref.get().to_dict()["reserved_uses"], 0)
        self.assertEqual(request_ref.get().to_dict()["capacity_reserved"], False)

    def test_revoked_invite_blocks_completion_and_releases_approved_seat(self):
        request_ref = self.apply()
        self.approve_synthetically(request_ref)
        self.invite_ref.update({"status": "revoked", "revision": 3})
        status, error, _ = self.call("/api/essay/register", {
            "request_id": self.request_id, "applicant_key": self.applicant_key,
            "approval_revision": 2, "email": self.email, "password": "Synthetic-Password-123"
        })
        self.assertEqual((status, error["code"]), (409, "ENROLLMENT_NO_LONGER_VALID"))
        self.assert_no_auth_user()
        self.assertEqual(request_ref.get().to_dict()["status"], "revoked")
        self.assertFalse(request_ref.get().to_dict()["capacity_reserved"])
        self.assertEqual(self.invite_ref.get().to_dict()["reserved_uses"], 0)


if __name__ == "__main__":
    unittest.main()
