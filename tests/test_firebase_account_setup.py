"""First-run account isolation, approval withdrawal and maintenance boundaries."""
import copy
import hashlib
from dataclasses import replace
from http.client import HTTPConnection
from http.cookies import SimpleCookie
import json
import os
import threading
import unittest
import uuid

from cloud.account_setup import defaults, normalize_approvals, normalize_document, normalize_policy
from cloud.api_server import ThreadingHTTPServer, handler_for, maintenance_write_blocked
from cloud.config import Settings
from cloud.identity import IdentityError, IdentityService, _email_key
from cloud.network_diagnostics import NetworkDiagnosticsService


class AccountSetupValidationTests(unittest.TestCase):
    def test_pending_decisions_are_preserved_and_approval_requires_evidence(self):
        self.assertEqual(normalize_approvals({})["overseas_storage"], "pending")
        with self.assertRaises(IdentityError):
            normalize_approvals({"school_processing": "approved"})
        with self.assertRaises(IdentityError):
            normalize_policy({"approved": True})
        with self.assertRaises(IdentityError):
            normalize_document({"login_target_seconds": float("nan")})

    def test_maintenance_blocks_writes_and_readiness_requires_verification(self):
        env = {"THINKGROW_ENV": "cloud", "GCLOUD_PROJECT": "synthetic-project",
               "THINKGROW_PUBLIC_ORIGIN": "https://example.invalid", "FIREBASE_WEB_API_KEY": "synthetic",
               "THINKGROW_ADMIN_API_URL": "https://admin.example.invalid",
               "THINKGROW_ADMIN_SERVICE_ACCOUNT_EMAIL": "admin@synthetic-project.iam.gserviceaccount.com",
               "THINKGROW_SERVICE_URL": "https://api.example.invalid",
               "THINKGROW_TEACHER_SIGNUP_INVITE": "synthetic"}
        settings = Settings.load(env)
        self.assertEqual(settings.teacher_signup_mode, "school_approval")
        self.assertTrue(settings.status()["features"]["teacher_signup_approval"])
        self.assertFalse(settings.status()["ready"])
        self.assertTrue(maintenance_write_blocked(settings, "/api/essay/answer", "POST"))
        self.assertFalse(maintenance_write_blocked(settings, "/api/essay/backup-preview", "POST"))
        self.assertFalse(maintenance_write_blocked(settings, "/api/essay/answer", "GET"))
        # A school admin can still decide teacher sign-ups (the release probe needs
        # it); deactivating or reactivating teachers waits for the release.
        self.assertFalse(maintenance_write_blocked(
            settings, "/api/essay/school-admin/teacher-requests/decision", "POST"))
        self.assertTrue(maintenance_write_blocked(
            settings, "/api/essay/school-admin/teachers/deactivate", "POST"))
        with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(settings)) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                conn = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                conn.request("POST", "/api/essay/answer", "{}", {"Content-Type": "application/json"})
                response = conn.getresponse()
                self.assertEqual(response.status, 503)
                self.assertEqual(json.loads(response.read())["code"], "MAINTENANCE_READ_ONLY")
                conn.close()
                conn = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                conn.request("GET", "/health")
                response = conn.getresponse(); response.read()
                self.assertEqual(response.status, 200)
                conn.close()
            finally:
                server.shutdown()
                worker.join(5)
        self.assertFalse(Settings.load({**env, "THINKGROW_SERVICE_STATE": "active"}).status()["ready"])
        self.assertTrue(Settings.load({**env, "THINKGROW_SERVICE_STATE": "active",
                                      "THINKGROW_PRODUCTION_VERIFIED": "1"}).status()["ready"])

    def test_cloud_signup_refuses_the_legacy_shared_invite_mode(self):
        env = {"THINKGROW_ENV": "cloud", "GCLOUD_PROJECT": "synthetic-project",
               "THINKGROW_PUBLIC_ORIGIN": "https://example.invalid",
               "THINKGROW_ADMIN_API_URL": "https://admin.example.invalid",
               "THINKGROW_TEACHER_SIGNUP_MODE": "legacy_invite",
               "THINKGROW_TEACHER_SIGNUP_INVITE": "synthetic-shared-code"}
        with self.assertRaisesRegex(ValueError, "school_approval"):
            Settings.load(env)

    def test_cloud_student_password_login_is_not_gated_by_teacher_qr(self):
        settings = Settings.load({"THINKGROW_ENV": "cloud", "GCLOUD_PROJECT": "synthetic-project",
                                  "THINKGROW_PUBLIC_ORIGIN": "https://example.invalid",
                                  "THINKGROW_ADMIN_API_URL": "https://admin.example.invalid",
                                  "THINKGROW_ADMIN_SERVICE_ACCOUNT_EMAIL": "admin@synthetic-project.iam.gserviceaccount.com",
                                  "THINKGROW_SERVICE_URL": "https://api.example.invalid"})

        class LoginService:
            def login(self, payload, remote_addr):
                if payload != {"login": "synthetic-student", "password": "123456"}:
                    raise AssertionError("Student login credentials were not forwarded")
                return {"id": "synthetic-student", "role": "student"}, "synthetic-session"

            def cookie_header(self, session, secure):
                return "__session=" + session + "; Path=/"

        with ThreadingHTTPServer(("127.0.0.1", 0), handler_for(settings, identity_service=LoginService())) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                conn = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                payload = json.dumps({"login": "synthetic-student", "password": "123456"})
                conn.request("POST", "/api/essay/login", payload,
                             {"Origin": settings.public_origin, "Content-Type": "application/json"})
                response = conn.getresponse(); result = json.loads(response.read())
                self.assertEqual(response.status, 200)
                self.assertEqual(result["role"], "student")
                self.assertIn("__session=synthetic-session", response.getheader("Set-Cookie", ""))
                conn.close()
            finally:
                server.shutdown()
                worker.join(5)


EMULATOR = bool(os.environ.get("FIREBASE_AUTH_EMULATOR_HOST") and os.environ.get("FIRESTORE_EMULATOR_HOST"))


@unittest.skipUnless(EMULATOR, "Requires isolated demo Firebase emulators")
class FirebaseAccountSetupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        settings = Settings.load()
        if settings.mode != "emulator" or settings.project_id != "demo-think-grow":
            raise RuntimeError("Account setup regression refuses live projects")
        cls.settings = replace(settings, onboarding_required=True)
        cls.identity = IdentityService(settings)
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(cls.settings))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)

    def setUp(self):
        self.accounts, self.classes, self.students, self.lessons = [], [], [], []
        self.diagnostic_sessions = []
        self.addCleanup(self.cleanup_fixtures)

    def call(self, path, payload=None, cookie="", origin=None):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=20)
        try:
            headers = {"Cookie": "__session=" + cookie}
            if payload is not None:
                headers.update({"Origin": origin or self.settings.public_origin, "Content-Type": "application/json"})
            conn.request("POST" if payload is not None else "GET", path,
                         json.dumps(payload) if payload is not None else None, headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read()), dict(response.getheaders())
        finally:
            conn.close()

    def teacher(self):
        email = "setup-" + uuid.uuid4().hex + "@example.invalid"
        status, row, _ = self.call("/api/essay/register", {"name": "합성 교사", "login": email,
                                  "password": "Synthetic-Password-Only!"})
        self.assertEqual(status, 201, row)
        self.accounts.append((row["id"], email))
        status, _, headers = self.call("/api/essay/login", {"login": email, "password": "Synthetic-Password-Only!"})
        self.assertEqual(status, 200)
        jar = SimpleCookie(); jar.load(headers["Set-Cookie"])
        return row["id"], jar["__session"].value

    def approved_payload(self, revision=0):
        doc = defaults(); doc.update(school="합성 학교", acknowledged=True)
        return {"revision": revision, "complete": True, "document": doc,
                "policy": {**{key: "합성 학교 정책 확인 기록" for key in
                    ("purpose", "items", "retention", "contact", "deletion_procedure", "backup_retention",
                     "consent_procedure", "confirmation_note")}, "approved": True},
                "cloud_approvals": {"school_processing": "approved", "overseas_storage": "approved",
                    "public_endpoint": "approved", "approver": "합성 담당자", "reference": "합성 문서 1"}}

    def test_initial_setup_gate_and_immediate_withdrawal(self):
        owner, cookie = self.teacher()
        status, row, _ = self.call("/api/essay/teacher-setup", cookie=cookie)
        self.assertEqual(status, 200); self.assertFalse(row["cloud"]["data_access_allowed"])
        status, row, _ = self.call("/api/essay/class", {"name": "합성 학급", "grade": "4"}, cookie)
        self.assertEqual((status, row["code"]), (409, "ACCOUNT_SETUP_REQUIRED"))
        payload = self.approved_payload()
        status, row, _ = self.call("/api/essay/teacher-setup-save", payload, cookie)
        self.assertEqual(status, 200, row); self.assertTrue(row["cloud"]["data_access_allowed"])
        status, row, _ = self.call("/api/essay/class", {"name": "허용되지 않은 출처", "grade": "4"},
                                   cookie, "https://unexpected.invalid")
        self.assertEqual(status, 403, row)
        self.assertEqual(row.get("code"), "ORIGIN_REJECTED")
        status, room, _ = self.call("/api/essay/class", {"name": "합성 학급", "grade": "4"}, cookie)
        self.assertEqual(status, 200, room); self.classes.append(room["id"])
        status, student, _ = self.call("/api/essay/student", {"class_id": room["id"], "name": "합성 학생", "number": "1"}, cookie)
        self.assertEqual(status, 200); self.students.append(student)
        status, _, headers = self.call("/api/essay/login", {"login": student["login"], "password": student["code"]})
        self.assertEqual(status, 200)
        jar = SimpleCookie(); jar.load(headers["Set-Cookie"])
        status, policy, _ = self.call("/api/essay/policy", cookie=jar["__session"].value)
        self.assertEqual(status, 200); self.assertTrue(policy["approved"])
        self.assertIn("합성 학급", policy["contact"])
        self.assertNotIn("owner_id", policy); self.assertNotIn("confirmation_note", policy)
        payload["revision"] = 1; payload["cloud_approvals"]["overseas_storage"] = "pending"
        status, row, _ = self.call("/api/essay/teacher-setup-save", payload, cookie)
        self.assertEqual(status, 200, row); self.assertFalse(row["cloud"]["data_access_allowed"])
        self.assertEqual(self.call("/api/essay/classes", cookie=cookie)[0], 409)
        self.assertTrue(self.identity.db.collection("classes").document(room["id"]).get().exists)

    def test_class_owner_can_view_and_reset_student_access_code(self):
        owner, cookie = self.teacher()
        self.assertEqual(self.call("/api/essay/teacher-setup-save", self.approved_payload(), cookie)[0], 200)
        status, room, _ = self.call("/api/essay/class", {"name": "합성 접속 코드 학급", "grade": "4"}, cookie)
        self.assertEqual(status, 200, room); self.classes.append(room["id"])
        status, student, _ = self.call("/api/essay/student", {
            "class_id": room["id"], "name": "합성 접속 코드 학생", "number": "1"}, cookie)
        self.assertEqual(status, 200, student); self.students.append(student)
        self.assertRegex(student["code"], r"^[0-9]{6}$")

        stored = self.identity.db.collection("students").document(student["id"]).get().to_dict()
        self.assertNotIn("code", stored)
        self.assertTrue(stored.get("code_hash")); self.assertTrue(stored.get("code_ciphertext"))
        self.assertTrue(stored.get("code_nonce")); self.assertEqual(stored.get("code_encryption_version"), 1)

        access = {"action": "view-code", "class_id": room["id"], "student_id": student["id"]}
        status, viewed, _ = self.call("/api/essay/account", access, cookie)
        self.assertEqual(status, 200, viewed)
        self.assertEqual(viewed, {"login": student["login"], "code": student["code"], "reset_required": False})

        status, reset, _ = self.call("/api/essay/account", {**access, "action": "reissue"}, cookie)
        self.assertEqual(status, 200, reset); self.assertEqual(reset["login"], student["login"])
        self.assertRegex(reset["code"], r"^[0-9]{6}$"); self.assertTrue(reset["saved"])
        renewed = self.identity.db.collection("students").document(student["id"]).get().to_dict()
        self.assertNotEqual(renewed["code_hash"], stored["code_hash"])
        self.assertNotEqual(renewed["code_nonce"], stored["code_nonce"])
        status, _, _ = self.call("/api/essay/login", {"login": student["login"], "password": reset["code"]})
        self.assertEqual(status, 200)
        if reset["code"] != student["code"]:
            status, result, _ = self.call("/api/essay/login", {
                "login": student["login"], "password": student["code"]})
            self.assertEqual((status, result.get("code")), (401, "INVALID_CREDENTIALS"))

        actions = {row.to_dict()["action"] for row in self.identity.db.collection("auditLogs")
                   .where("actor_id", "==", owner).stream()}
        self.assertIn("view_student_access_code", actions)
        self.assertIn("reset_student_access_code", actions)

    def test_cloud_lesson_qr_requires_matching_student_credentials(self):
        owner, cookie = self.teacher()
        self.assertEqual(self.call("/api/essay/teacher-setup-save", self.approved_payload(), cookie)[0], 200)
        status, room, _ = self.call("/api/essay/class", {"name": "합성 QR 학급", "grade": "4"}, cookie)
        self.assertEqual(status, 200); self.classes.append(room["id"])
        status, student, _ = self.call("/api/essay/student", {
            "class_id": room["id"], "name": "합성 QR 학생", "number": "1"}, cookie)
        self.assertEqual(status, 200); self.students.append(student)
        status, lesson, _ = self.call("/api/essay/lesson-open", {
            "class_id": room["id"], "minutes": 30}, cookie)
        self.assertEqual(status, 200, lesson); self.lessons.append(lesson["id"])
        card = lesson["cards"][0]
        previous = self.identity.settings
        self.identity.settings = replace(previous, student_qr_login_required=True)
        try:
            with self.assertRaises(IdentityError) as wrong:
                self.identity.lesson_login({"token": card["token"], "login": student["login"],
                                            "password": "incorrect-synthetic-code"}, "127.0.0.1")
            self.assertEqual(wrong.exception.code, "INVALID_CREDENTIALS")
            user, _ = self.identity.lesson_login({"token": card["token"], "login": student["login"],
                                                  "password": student["code"]}, "127.0.0.1")
            self.assertEqual(user["id"], student["id"])
            with self.assertRaises(IdentityError) as replay:
                self.identity.lesson_login({"token": card["token"], "login": student["login"],
                                            "password": student["code"]}, "127.0.0.1")
            self.assertEqual(replay.exception.code, "LESSON_TOKEN_INVALID")
        finally:
            self.identity.settings = previous

    def test_classroom_diagnostic_is_live_class_scoped_private_and_idempotent(self):
        _, teacher_cookie = self.teacher()
        self.assertEqual(self.call("/api/essay/teacher-setup-save", self.approved_payload(), teacher_cookie)[0], 200)
        _, room, _ = self.call("/api/essay/class", {"name": "합성 진단 학급", "grade": "4"}, teacher_cookie)
        self.assertEqual(room.get("name"), "합성 진단 학급"); self.classes.append(room["id"])
        _, student, _ = self.call("/api/essay/student", {
            "class_id": room["id"], "name": "진단 합성 학생", "number": "1"}, teacher_cookie)
        self.students.append(student)
        _, classmate, _ = self.call("/api/essay/student", {
            "class_id": room["id"], "name": "같은 반 합성 학생", "number": "2"}, teacher_cookie)
        self.students.append(classmate)
        _, other_room, _ = self.call("/api/essay/class", {"name": "다른 합성 학급", "grade": "4"}, teacher_cookie)
        self.classes.append(other_room["id"])
        _, outsider, _ = self.call("/api/essay/student", {
            "class_id": other_room["id"], "name": "다른 반 합성 학생", "number": "1"}, teacher_cookie)
        self.students.append(outsider)

        def student_cookie(profile):
            status, _, headers = self.call("/api/essay/login", {"login": profile["login"], "password": profile["code"]})
            self.assertEqual(status, 200)
            jar = SimpleCookie(); jar.load(headers["Set-Cookie"])
            return jar["__session"].value

        student_session = student_cookie(student)
        classmate_session = student_cookie(classmate)
        outsider_session = student_cookie(outsider)
        start = {"action": "start", "class_id": room["id"], "subject_code": "math",
                 "subject": "수학", "prompt": "분수의 곱셈을 설명해 보세요."}
        status, created, _ = self.call("/api/essay/diagnostic-session", start, teacher_cookie)
        self.assertEqual(status, 200, created)
        session_id = created["session"]["id"]
        self.diagnostic_sessions.append((session_id, room["id"]))
        self.assertEqual(self.call("/api/essay/diagnostic-session", start, teacher_cookie)[0], 409)
        sessions = self.call("/api/essay/diagnostic-sessions", cookie=student_session)
        self.assertEqual(sessions[0], 200); self.assertEqual(sessions[1][0]["class_id"], room["id"])

        answer = "합성 답안: 분수의 곱셈을 넓이 모형으로 설명합니다."
        request_id = uuid.uuid4().hex
        payload = {"class_id": room["id"], "session_id": session_id, "request_id": request_id,
                   "answer": answer, "student_id": outsider["id"], "student_name": "위조 이름", "scores": {"axis_1": 5}}
        status, saved, _ = self.call("/api/essay/diagnostic-submit", payload, student_session)
        self.assertEqual(status, 200, saved); self.assertEqual(saved["revision"], 1)
        duplicate = self.call("/api/essay/diagnostic-submit", payload, student_session)
        self.assertEqual(duplicate[0], 200); self.assertTrue(duplicate[1]["duplicate"])
        events = self.call(f"/api/essay/diagnostic-events?class_id={room['id']}&session_id={session_id}&since=0",
                           cookie=teacher_cookie)
        self.assertEqual(events[0], 200); self.assertEqual([e["type"] for e in events[1]["events"]], ["STUDENT_SUBMIT"])
        self.assertNotIn(answer, json.dumps(events[1])); self.assertNotIn("scores", json.dumps(events[1]))
        student_events = self.call(f"/api/essay/diagnostic-events?class_id={room['id']}&session_id={session_id}&since=0",
                                   cookie=student_session)
        self.assertEqual(student_events[0], 200); self.assertEqual(student_events[1]["events"], [])
        self.assertEqual(student_events[1]["next_cursor"], 1)
        own = self.call(f"/api/essay/diagnostic-submissions?class_id={room['id']}&session_id={session_id}",
                        cookie=student_session)
        self.assertEqual(own[0], 200); self.assertEqual(own[1]["submissions"][0]["answer"], answer)
        self.assertEqual(own[1]["submissions"][0]["name"], "진단 합성 학생")
        cross_class = self.call(f"/api/essay/diagnostic-submissions?class_id={room['id']}&session_id={session_id}",
                                cookie=outsider_session)
        self.assertEqual(cross_class[0], 403)

        changed = {"type": "CHANGE_SUBJECT", "class_id": room["id"], "session_id": session_id,
                   "subject_code": "science", "subject": "과학", "prompt": "관찰한 점을 설명해 보세요."}
        self.assertEqual(self.call("/api/essay/diagnostic-message", changed, teacher_cookie)[0], 200)
        resolved = {"type": "TEACHER_RESOLVED", "class_id": room["id"], "session_id": session_id,
                    "student_id": student["id"], "memo": "합성 확인 알림"}
        self.assertEqual(self.call("/api/essay/diagnostic-message", resolved, teacher_cookie)[0], 200)
        targeted = self.call(f"/api/essay/diagnostic-events?class_id={room['id']}&session_id={session_id}&since=1",
                             cookie=student_session)
        self.assertEqual([e["type"] for e in targeted[1]["events"]], ["CHANGE_SUBJECT", "TEACHER_RESOLVED"])
        self.assertEqual(targeted[1]["events"][1]["memo"], "합성 확인 알림")
        not_targeted = self.call(f"/api/essay/diagnostic-events?class_id={room['id']}&session_id={session_id}&since=2",
                                 cookie=classmate_session)
        self.assertEqual(not_targeted[1]["events"], [])
        self.assertEqual(not_targeted[1]["next_cursor"], 3)
        status, closed, _ = self.call("/api/essay/diagnostic-session",
            {"action": "end", "class_id": room["id"], "session_id": session_id}, teacher_cookie)
        self.assertEqual(status, 200, closed); self.assertFalse(closed["active"])
        denied = self.call("/api/essay/diagnostic-submit", {**payload, "request_id": uuid.uuid4().hex}, student_session)
        self.assertEqual(denied[0], 409)

    def test_isolation_revision_conflict_and_draft(self):
        owner, cookie = self.teacher(); other, second = self.teacher()
        payload = self.approved_payload(); payload["owner_id"] = other
        self.assertEqual(self.call("/api/essay/teacher-setup-save", payload, cookie)[0], 200)
        self.assertEqual(self.call("/api/essay/teacher-setup-save", payload, cookie)[0], 409)
        status, row, _ = self.call("/api/essay/teacher-setup", cookie=second)
        self.assertEqual(status, 200); self.assertEqual(row["revision"], 0)
        self.assertFalse(row["cloud"]["data_access_allowed"])
        self.assertEqual(self.call("/api/essay/teacher-setup-save", payload, cookie, "https://wrong.invalid")[0], 403)
        payload = {"revision": 0, "complete": False, "document": defaults(), "policy": {}, "cloud_approvals": {}}
        self.assertEqual(self.call("/api/essay/teacher-setup-save", payload, second)[0], 200)
        self.assertFalse(self.call("/api/essay/teacher-setup", cookie=second)[1]["completed"])
        self.assertEqual(self.call("/api/essay/classes")[0], 401)

    def test_class_owner_withdrawal_blocks_approved_co_teacher(self):
        owner, cookie = self.teacher(); other, second = self.teacher()
        for session in (cookie, second):
            self.assertEqual(self.call("/api/essay/teacher-setup-save", self.approved_payload(), session)[0], 200)
        status, room, _ = self.call("/api/essay/class", {"name": "합성 공동 학급", "grade": "4"}, cookie)
        self.assertEqual(status, 200); self.classes.append(room["id"])
        grant = self.identity.db.collection("classTeacherGrants").document(room["id"] + "__" + other)
        grant.set({"class_id": room["id"], "teacher_id": other, "actions": ["read"], "subjects": [], "revoked": False})
        self.assertEqual(self.call("/api/essay/students?class_id=" + room["id"], cookie=second)[0], 200)
        withdrawn = self.approved_payload(1); withdrawn["cloud_approvals"]["overseas_storage"] = "pending"
        self.assertEqual(self.call("/api/essay/teacher-setup-save", withdrawn, cookie)[0], 200)
        self.assertEqual(self.call("/api/essay/students?class_id=" + room["id"], cookie=second)[0], 409)
        self.assertTrue(self.identity.db.collection("classes").document(room["id"]).get().exists)

    def test_setup_with_ai_key_preserves_blank_and_never_returns_secret(self):
        owner, cookie = self.teacher()
        payload = self.approved_payload()
        key = "sk-" + "synthetic" * 8
        payload["ai_account"] = {"revision": 0, "api_key": key, "model": "synthetic-model", "enabled": True}
        status, row, _ = self.call("/api/essay/teacher-setup-save", payload, cookie)
        self.assertEqual(status, 200, row); self.assertNotIn(key, json.dumps(row))
        stored = self.identity.db.collection("teacherAIAccounts").document(owner).get().to_dict()
        self.assertNotIn(key, json.dumps(stored, default=str))
        payload["revision"] = 1; payload["ai_account"].update(revision=1, api_key="")
        self.assertEqual(self.call("/api/essay/teacher-setup-save", payload, cookie)[0], 200)
        after = self.identity.db.collection("teacherAIAccounts").document(owner).get().to_dict()
        self.assertEqual(stored["encrypted_key"], after["encrypted_key"])
        self.assertTrue(self.call("/api/essay/ai-settings", cookie=cookie)[1]["account_enabled"])

    def test_first_setup_can_register_each_teacher_selected_provider(self):
        owner, cookie = self.teacher()
        models = {"openai": "gpt-4o-mini", "anthropic": "claude-sonnet-4-6",
                  "gemini": "gemini-3.5-flash-lite"}
        setup_revision = ai_revision = 0
        for provider, model in models.items():
            key = "synthetic-" + provider + "-teacher-secret"
            payload = self.approved_payload(setup_revision)
            payload["ai_account"] = {"revision": ai_revision, "provider_id": provider,
                                     "api_key": key, "model": model, "enabled": True}
            status, row, _ = self.call("/api/essay/teacher-setup-save", payload, cookie)
            self.assertEqual(status, 200, row)
            self.assertNotIn(key, json.dumps(row))
            setup_revision += 1; ai_revision += 1

            status, settings, _ = self.call("/api/essay/ai-settings", cookie=cookie)
            self.assertEqual(status, 200)
            self.assertEqual(settings["provider_id"], provider)
            self.assertNotIn(key, json.dumps(settings))
            selected = next(item for item in settings["providers"] if item["provider_id"] == provider)
            self.assertTrue(selected["has_key"])
            status, tested, _ = self.call(f"/api/essay/ai-provider-test?provider_id={provider}", cookie=cookie)
            self.assertEqual(status, 200, tested)
            self.assertTrue(tested["available"], tested)

        stored = self.identity.db.collection("teacherAIAccounts").document(owner).get().to_dict()
        self.assertEqual(set(stored["provider_keys"]), set(models))
        for key in ("openai", "anthropic", "gemini"):
            self.assertNotIn("synthetic-" + key + "-teacher-secret", json.dumps(stored, default=str))

    def test_teacher_network_diagnostic_invite_is_bounded_private_and_deletable(self):
        owner, cookie = self.teacher(); other, other_cookie = self.teacher()
        status, created, _ = self.call("/api/essay/network-test-create", {"max_devices": 2}, cookie)
        self.assertEqual(status, 200, created)
        self.assertEqual(created["status"], "waiting")
        self.assertEqual(created["max_devices"], 2)
        self.assertNotIn(owner, json.dumps(created))
        run_id, join_token = created["run_id"], created["join_token"]
        join = lambda device: self.call("/api/essay/network-test-join", {
            "run_id": run_id, "join_token": join_token, "device_type": device})
        status, _, _ = self.call("/api/essay/network-test-join", {
            "run_id": run_id, "join_token": "x" * 43, "device_type": "pc"},
            origin="https://unexpected.invalid")
        self.assertEqual(status, 403)
        first_status, first, _ = join("pc")
        second_status, second, _ = join("phone")
        self.assertEqual(first_status, 200, first); self.assertEqual(second_status, 200, second)
        self.assertTrue(0 <= first["start_in_seconds"] <= 90)
        self.assertNotIn(join_token, json.dumps(first))
        self.assertNotIn(join_token, json.dumps(second))
        self.assertEqual(join("tablet")[0], 409)
        status, overview, _ = self.call("/api/essay/network-test-status?run_id=" + run_id, cookie=cookie)
        self.assertEqual(status, 200, overview)
        self.assertEqual(overview["participant_count"], 2)
        self.assertEqual({row["device_type"] for row in overview["reports"]}, {"pc", "phone"})
        self.assertEqual(self.call("/api/essay/network-test-status?run_id=" + run_id,
                                   cookie=other_cookie)[0], 403)
        status, deleted, _ = self.call("/api/essay/network-test-close", {"run_id": run_id}, cookie)
        self.assertEqual(status, 200, deleted); self.assertEqual(deleted["deleted_reports"], 2)
        self.assertFalse(self.identity.db.collection("networkDiagnosticRuns").document(run_id).get().exists)

    def test_network_probe_report_schema_is_strict_and_contains_no_free_text(self):
        valid = {key: {"count": 3, "failures": 0, "samples_ms": [10, 12, 11]}
                 for key in ("health", "ready", "api")}
        self.assertEqual(NetworkDiagnosticsService._clean_report(valid)["health"]["count"], 3)
        with self.assertRaises(IdentityError):
            NetworkDiagnosticsService._clean_report({**valid, "student_name": "합성 이름"})
        with self.assertRaises(IdentityError):
            NetworkDiagnosticsService._clean_report({**valid, "api": {"count": 999, "failures": 0,
                "samples_ms": [1] * 999}})

    def test_problem_bank_compatibility_and_anonymous_vote_follow_school_gate(self):
        status, data, _ = self.call("/api/essay/drafts")
        self.assertEqual(status, 401, data)
        owner, cookie = self.teacher()
        self.assertEqual(self.call("/api/essay/teacher-setup-save", self.approved_payload(), cookie)[0], 200)
        status, data, _ = self.call("/api/essay/problem-draft",
            {"key": "blocked", "document": {"problem": {"title": "합성 초안"}}},
            cookie, "https://unexpected.invalid")
        self.assertEqual(status, 403, data)
        self.assertEqual(data.get("code"), "ORIGIN_REJECTED")
        for path in ("drafts", "library?kind=rubric", "archived-problems"):
            self.assertEqual(self.call("/api/essay/" + path, cookie=cookie)[:2], (200, []))
        status, _, _ = self.call("/api/essay/problem-draft", {"key": "new", "document": {"problem": {"title": "합성 초안"}}}, cookie)
        self.assertEqual(status, 200)
        self.assertEqual(len(self.call("/api/essay/drafts", cookie=cookie)[1]), 1)
        status, room, _ = self.call("/api/essay/class", {"name": "합성 투표 학급", "grade": "4"}, cookie)
        self.assertEqual(status, 200); self.classes.append(room["id"])
        status, result, _ = self.call("/api/vote/create", {"class_id": room["id"], "title": "합성 투표", "options": ["가", "나"]}, cookie)
        self.assertEqual(status, 200, result)
        snapshot = next(self.identity.db.collection("polls").where("class_id", "==", room["id"]).stream())
        poll = snapshot.to_dict()
        status, _, _ = self.call("/api/vote/verify-code", {"class_id": room["id"], "code": poll["join_code"]})
        self.assertEqual(status, 200)
        revoke = self.approved_payload(1); revoke["cloud_approvals"]["public_endpoint"] = "denied"
        self.assertEqual(self.call("/api/essay/teacher-setup-save", revoke, cookie)[0], 200)
        self.assertEqual(self.call("/api/vote/verify-code", {"class_id": room["id"], "code": poll["join_code"]})[0], 409)

    def cleanup_fixtures(self):
        for session_id, class_id in self.diagnostic_sessions:
            for collection in ("classroomDiagnosticEvents", "classroomDiagnosticSubmissions"):
                for row in self.identity.db.collection(collection).where("session_id", "==", session_id).stream():
                    row.reference.delete()
            self.identity.db.collection("classroomDiagnosticSessions").document(session_id).delete()
            self.identity.db.collection("classroomDiagnosticClassState").document(class_id).delete()
        for lesson_id in self.lessons:
            for token in self.identity.db.collection("lessonEntryTokens").where("lesson_id", "==", lesson_id).stream():
                token.reference.delete()
            self.identity.db.collection("lessons").document(lesson_id).delete()
        for student in self.students:
            for member in self.identity.db.collection("classMemberships").where("student_id", "==", student["id"]).stream():
                member.reference.delete()
            for collection in ("students", "uidMappings"):
                self.identity.db.collection(collection).document(student["id"]).delete()
            self.identity.db.collection("studentLogins").document(hashlib.sha256(student["login"].encode()).hexdigest()).delete()
            try:
                self.identity.auth.delete_user(student["id"], app=self.identity.app)
            except self.identity.auth.UserNotFoundError:
                pass
        for room in self.classes:
            for row in self.identity.db.collection("classTeacherGrants").where("class_id", "==", room).stream():
                row.reference.delete()
            for row in self.identity.db.collection("polls").where("class_id", "==", room).stream():
                row.reference.delete()
            self.identity.db.collection("classes").document(room).delete()
        for owner, email in self.accounts:
            teacher = self.identity.db.collection("teachers").document(owner).get()
            if not teacher.exists:
                continue
            uid = teacher.to_dict()["uid"]
            for collection in ("teacherSetups", "teacherPolicies", "teacherAIAccounts", "teacherGameLibrary", "teachers"):
                ref = self.identity.db.collection(collection).document(owner); ref.delete()
                self.assertFalse(ref.get().exists)
            for collection in ("uidMappings", "teacherRecovery"):
                self.identity.db.collection(collection).document(uid).delete()
            self.identity.db.collection("teacherEmails").document(_email_key(email)).delete()
            for row in self.identity.db.collection("auditLogs").where("actor_id", "==", owner).stream():
                row.reference.delete()
            for collection in ("teacherDrafts", "teacherLibraries"):
                for row in self.identity.db.collection(collection).where("owner_id", "==", owner).stream():
                    row.reference.delete()
            self.identity.auth.delete_user(uid, app=self.identity.app)
