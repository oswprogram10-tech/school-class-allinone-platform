"""Synthetic emulator tests for teacher game submission and independent review."""
import base64
import io
import json
import os
import secrets
import threading
import unittest
from unittest import mock
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile

from cloud.api_server import ThreadingHTTPServer, handler_for
try:
    from game_emulator_fixture import content_via_grant
except ImportError:
    from tests.game_emulator_fixture import content_via_grant
from cloud.config import Settings
from cloud.identity import IdentityService, _email_key
from cloud.game_service import GAME_PACKAGE_REVIEWER_ENV, GameService, _shared_game_id

EMULATOR_VARIABLES = ("FIREBASE_AUTH_EMULATOR_HOST", "FIRESTORE_EMULATOR_HOST", "FIREBASE_STORAGE_EMULATOR_HOST")


def _emulator_settings():
    if not all(os.environ.get(name) for name in EMULATOR_VARIABLES):
        return None
    try:
        settings = Settings.load()
    except ValueError:
        return None
    if settings.mode != "emulator" or settings.project_id != "demo-think-grow":
        return None
    return settings


EMULATOR_SETTINGS = _emulator_settings()
EMULATOR_REASON = "Game submission tests require demo Auth+Firestore+Storage emulators"


def content_via_grant_raw(call, game_id, actor):
    """Grant (must be issued) and the file request; returns the file request's result."""
    status, grant, _ = call(f"/api/games/{game_id}/content-grant", "POST", {}, cookie=actor["cookie"])
    if status != 200:
        return status, grant, None
    return call(grant["path"])


def _package(module_id, version="1.0.0", body="제출 게임", signature=None):
    manifest = {
        "schema_version": "1.0",
        "id": module_id,
        "name": f"합성 제출 게임 {module_id}",
        "version": version,
        "author": "합성 교사",
        "category": "합성",
        "description": "교사 제출 검토 테스트용 정적 게임",
        "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
        "endpoints": {"student": "/index.html", "teacher": None},
        "transports": ["http"],
        "permissions": {"scope_required": True, "allowed_roles": ["teacher", "student"]},
        "storage": {"persists_data": False, "backup_supported": False},
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        info = zipfile.ZipInfo("manifest.json", date_time=(1980, 1, 1, 0, 0, 0))
        archive.writestr(info, json.dumps(manifest, ensure_ascii=False))
        archive.writestr("index.html", f"<!doctype html><h1>{body}</h1><script src='assets/game.js'></script>")
        archive.writestr("assets/game.js", "window.submissionSynthetic = true;")
        if signature is not None:
            archive.writestr("package.sig", signature)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class GameSubmissionEmulatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        storage_host = os.environ.get("FIREBASE_STORAGE_EMULATOR_HOST", "127.0.0.1:9199")
        if not os.environ.get("STORAGE_EMULATOR_HOST"):
            os.environ["STORAGE_EMULATOR_HOST"] = (
                f"http://{storage_host}" if not storage_host.startswith("http") else storage_host)
        cls.settings = EMULATOR_SETTINGS
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(cls.settings))
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(timeout=5)

    def setUp(self):
        self.teachers = []
        self.students = []
        self.classes = []
        self.submissions = []
        self.shares = []
        self.modules = []
        self.scopes = []
        self.rooms = []
        self.addCleanup(self._cleanup)

    def call(self, path, method="GET", payload=None, cookie=None, origin=None):
        headers = {}
        data = None
        if origin is not False:
            headers["Origin"] = origin or self.settings.public_origin
        if cookie:
            headers["Cookie"] = f"__session={cookie}"
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        parts = urllib.parse.urlsplit(path)
        clean_path = urllib.parse.quote(parts.path)
        if parts.query:
            clean_path += "?" + urllib.parse.quote(parts.query, safe="=&+:%")
        request = urllib.request.Request(self.base + clean_path, data=data, headers=headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(request, timeout=20) as response:
                body = response.read()
                try:
                    parsed = json.loads(body.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    parsed = body
                return response.status, parsed, response.headers
        except urllib.error.HTTPError as error:
            body = error.read()
            try:
                parsed = json.loads(body.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                parsed = body
            return error.code, parsed, error.headers

    @staticmethod
    def _cookie(headers):
        from http.cookies import SimpleCookie
        cookie = SimpleCookie()
        cookie.load(headers.get("Set-Cookie", ""))
        return cookie["__session"].value if "__session" in cookie else ""

    def register_teacher(self, label):
        email = f"{label}-{uuid.uuid4().hex}@example.invalid"
        password = "Synthetic-Password-" + secrets.token_urlsafe(9) + "!"
        status, data, _ = self.call("/api/essay/register", "POST",
                                    {"name": f"합성 {label}", "login": email, "password": password})
        self.assertEqual(status, 201, data)
        teacher = {"email": email, "password": password, "id": data["id"], "cookie": ""}
        self.teachers.append(teacher)
        status, data, headers = self.call("/api/essay/login", "POST",
                                          {"login": email, "password": password})
        self.assertEqual(status, 200, data)
        teacher["cookie"] = self._cookie(headers)
        self.assertTrue(teacher["cookie"])
        return teacher

    def create_class(self, teacher, name="합성 제출 학급"):
        status, data, _ = self.call("/api/essay/class", "POST",
                                    {"name": name, "grade": "5", "section": "1"},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        self.classes.append(data["id"])
        return data

    def create_student(self, teacher, class_id):
        status, data, _ = self.call("/api/essay/student", "POST",
                                    {"class_id": class_id, "name": "합성 제출 학생", "number": "01"},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        status, logged, headers = self.call("/api/essay/login", "POST",
                                            {"login": data["login"], "password": data["code"]})
        self.assertEqual(status, 200, logged)
        student = {"id": data["id"], "class_id": class_id, "cookie": self._cookie(headers)}
        self.students.append(student)
        return student

    def _uid(self, teacher):
        from cloud.identity import IdentityService
        profile = IdentityService(self.settings).db.collection("teachers").document(teacher["id"]).get()
        return (profile.to_dict() or {}).get("uid") if profile.exists else None

    def set_reviewer(self, teacher):
        previous = os.environ.get(GAME_PACKAGE_REVIEWER_ENV)
        os.environ[GAME_PACKAGE_REVIEWER_ENV] = self._uid(teacher)

        def restore():
            if previous is None:
                os.environ.pop(GAME_PACKAGE_REVIEWER_ENV, None)
            else:
                os.environ[GAME_PACKAGE_REVIEWER_ENV] = previous
        self.addCleanup(restore)
        return os.environ[GAME_PACKAGE_REVIEWER_ENV]

    def submit(self, teacher, package, privacy=True):
        return self.call("/api/games/submissions", "POST",
                         {"package_base64": package, "privacy_confirmed": privacy},
                         cookie=teacher["cookie"])

    def install_submission(self, teacher, submission_id, reviewed=True):
        return self.call(f"/api/games/submissions/{submission_id}/install", "POST",
                         {"reviewed": reviewed}, cookie=teacher["cookie"])

    def publish(self, teacher, install_id):
        return self.call("/api/games/shares/publish", "POST",
                         {"module_id": install_id, "rights_confirmed": True,
                          "privacy_reviewed": True}, cookie=teacher["cookie"])

    def _bucket(self):
        from google.auth.credentials import AnonymousCredentials
        from google.cloud import storage as gcs
        client = gcs.Client(project=self.settings.project_id, credentials=AnonymousCredentials())
        return client.bucket(f"{self.settings.project_id}.appspot.com")

    def _cleanup(self):
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        for submission_id in self.submissions:
            try:
                admin.db.collection("gameSubmissions").document(submission_id).delete()
            except Exception:
                pass
        for share_id in self.shares:
            try:
                admin.db.collection("gameShares").document(share_id).delete()
            except Exception:
                pass
        for module_id in self.modules:
            try:
                admin.db.collection("gameModules").document(module_id).delete()
            except Exception:
                pass
            try:
                for backup in admin.db.collection("gameModuleBackups").where("id", "==", module_id).stream():
                    backup.reference.delete()
            except Exception:
                pass
        try:
            bucket = self._bucket()
            for submission_id in self.submissions:
                for blob in list(bucket.list_blobs(prefix=f"game-submissions/{submission_id}/")):
                    blob.delete()
            for share_id in self.shares:
                for blob in list(bucket.list_blobs(prefix=f"game-shares/{share_id}/")):
                    blob.delete()
            for module_id in self.modules:
                for blob in list(bucket.list_blobs(prefix=f"game-modules/{module_id}/")):
                    blob.delete()
        except Exception:
            pass
        for scope in self.scopes:
            try:
                admin.db.collection("gameScopes").document(scope).delete()
            except Exception:
                pass
        for room in self.rooms:
            try:
                admin.db.collection("gameRooms").document(room).delete()
            except Exception:
                pass
        for student in self.students:
            try:
                admin.db.collection("students").document(student["id"]).delete()
                admin.auth.delete_user(student["id"], app=admin.app)
                admin.db.collection("classMemberships").document(
                    f"{student['class_id']}__{student['id']}").delete()
            except Exception:
                pass
        for teacher in self.teachers:
            try:
                profile = admin.db.collection("teachers").document(teacher["id"]).get()
                uid = (profile.to_dict() or {}).get("uid") if profile.exists else None
                if uid:
                    admin.auth.delete_user(uid, app=admin.app)
                    admin.db.collection("uidMappings").document(uid).delete()
                    admin.db.collection("teacherRecovery").document(uid).delete()
                admin.db.collection("teachers").document(teacher["id"]).delete()
                admin.db.collection("teacherEmails").document(_email_key(teacher["email"])).delete()
                for audit in admin.db.collection("auditLogs").where("actor_id", "==", teacher["id"]).stream():
                    audit.reference.delete()
            except Exception:
                pass
        for class_id in self.classes:
            try:
                admin.db.collection("classes").document(class_id).delete()
            except Exception:
                pass
        try:
            from cloud.rate_limiter import reset_all_rate_limits
            reset_all_rate_limits()
        except Exception:
            pass

    def test_server_game_real_identity_transaction_snapshot_and_revocation(self):
        from cloud.server_game_service import ServerGameService, _install_id
        teacher = self.register_teacher("server-game-owner")
        room_class = self.create_class(teacher)
        student = self.create_student(teacher, room_class["id"])
        admin = IdentityService(self.settings)
        release_id = "synthetic-server-release-" + uuid.uuid4().hex
        source_id = "synthetic-server-" + uuid.uuid4().hex[:8]
        install_id = _install_id(teacher["id"], source_id)
        image = "us-central1-docker.pkg.dev/demo-think-grow/untrusted-games/synthetic@sha256:" + "a" * 64
        admin.db.collection("serverGameSubmissions").document(release_id).set({
            "owner_id": teacher["id"], "status": "deployed", "approval": {"build_artifact_digest": image}})
        self.addCleanup(lambda: admin.db.collection("serverGameSubmissions").document(release_id).delete())
        module = {"id": install_id, "install_id": install_id, "source_module_id": source_id,
                  "owner_id": teacher["id"], "runtime_type": "server", "status": "installed", "name": "합성 서버 게임",
                  "version": "1.0.0", "submission_id": release_id, "image_digest": image,
                  "cloud_run_url": "https://synthetic-game.us-central1.run.app", "endpoints": {"student": "/index.html"}}
        admin.db.collection("gameModules").document(install_id).set(module)
        self.modules.append(install_id)
        self.scopes.append(install_id)
        self.rooms.append(install_id + "__" + room_class["id"])
        with mock.patch.dict(os.environ, {"THINKGROW_SERVER_GAMES_ENABLED": "1", "THINKGROW_GAME_SESSION_SECRET": "synthetic-secret-" * 3,
                         "THINKGROW_ENGINE_ORIGIN": "https://synthetic-gateway.us-central1.run.app",
                         GAME_PACKAGE_REVIEWER_ENV: self._uid(teacher)}):
            svc = ServerGameService(admin.db, self._bucket(), identity=admin, runtime_token_provider=lambda audience: "synthetic-token")
            self.assertEqual(svc._require_reviewer(admin.session(teacher["cookie"])), self._uid(teacher))
            status, opened, _ = self.call(f"/api/games/{install_id}/start", "POST", {"class_id": room_class["id"]}, teacher["cookie"])
            self.assertEqual(status, 200, opened)
            status, joined, _ = self.call(f"/api/games/{install_id}/join", "POST", {"class_id": room_class["id"], "room_code": opened["room_code"]}, student["cookie"])
            self.assertEqual(status, 200, joined)
            admin.db.collection("gameModules").document(install_id).update({"version": "2.0.0", "cloud_run_url": "https://other-version.us-central1.run.app"})
            status, ticket, _ = self.call("/api/games/server-sessions/ticket", "POST", {"class_id": room_class["id"], "game_id": install_id}, student["cookie"])
            self.assertEqual(status, 200, ticket)
            self.assertEqual(ticket["scope"]["version"], "1.0.0")
            gateway = svc.exchange_gateway_ticket({"ticket": ticket["ticket"]})
            self.addCleanup(lambda: admin.db.collection("serverGameSessions").document(gateway["session_id"]).delete())
            authorized = svc.authorize_gateway(gateway)
            self.assertEqual(authorized["origin"], module["cloud_run_url"])
            self.assertEqual(authorized["context"]["actor_id"], student["id"])
            admin.db.collection("serverGameSubmissions").document(release_id).update({"status": "revoked"})
            with self.assertRaises(Exception) as error:
                svc.authorize_gateway(gateway)
            self.assertEqual(error.exception.code, "GAME_REVOKED")

    def test_submission_visibility_privacy_and_reviewer_role_denial(self):
        owner = self.register_teacher("submit-owner")
        other = self.register_teacher("submit-other")
        class_a = self.create_class(owner)
        student = self.create_student(owner, class_a["id"])
        source = f"submit-{uuid.uuid4().hex[:10]}"
        package = _package(source)

        status, denied_privacy, _ = self.submit(owner, package, privacy=False)
        self.assertEqual(status, 400, denied_privacy)
        self.assertEqual(denied_privacy.get("code"), "SUBMISSION_PRIVACY_REQUIRED")

        status, created, _ = self.submit(owner, package)
        self.assertEqual(status, 200, created)
        submission_id = created["id"]
        self.submissions.append(submission_id)
        self.assertEqual(created["status"], "pending_review")
        self.assertEqual(created["source_type"], "teacher_submission")
        self.assertTrue(created["is_owner"])
        self.assertFalse(created["installable"])
        self.assertEqual(created.get("local_compat", {}).get("compatible"), True,
                         "the synthetic static package also installs in the 설치판")

        status, mine, _ = self.call("/api/games/submissions", cookie=owner["cookie"])
        self.assertEqual(status, 200, mine)
        self.assertTrue(any(row["id"] == submission_id for row in mine["submissions"]))
        self.assertFalse(mine["reviewer"])
        status, others, _ = self.call("/api/games/submissions", cookie=other["cookie"])
        self.assertEqual(status, 200, others)
        self.assertFalse(any(row["id"] == submission_id for row in others["submissions"]))
        status, foreign_detail, _ = self.call(
            f"/api/games/submissions/{submission_id}", cookie=other["cookie"])
        self.assertEqual(status, 404, foreign_detail)
        self.assertEqual(foreign_detail.get("code"), "SUBMISSION_NOT_FOUND")

        status, student_submit, _ = self.call("/api/games/submissions", "POST",
                                              {"package_base64": package, "privacy_confirmed": True},
                                              cookie=student["cookie"])
        self.assertEqual(status, 403, student_submit)
        status, anonymous_submit, _ = self.call("/api/games/submissions", "POST",
                                                {"package_base64": package, "privacy_confirmed": True})
        self.assertEqual(status, 403, anonymous_submit)
        status, student_inspect, _ = self.call("/api/games/submissions/inspect", "POST",
                                               {"package_base64": package}, cookie=student["cookie"])
        self.assertEqual(status, 403, student_inspect)
        status, anon_inspect, _ = self.call("/api/games/submissions/inspect", "POST",
                                            {"package_base64": package})
        self.assertEqual(status, 403, anon_inspect)
        status, no_reviewer, _ = self.call("/api/games/submissions/review", cookie=other["cookie"])
        self.assertEqual(status, 403, no_reviewer)
        self.assertEqual(no_reviewer.get("code"), "GAME_REVIEWER_REQUIRED")
        status, student_review, _ = self.call("/api/games/submissions/review", cookie=student["cookie"])
        self.assertEqual(status, 403, student_review)
        status, anon_review, _ = self.call("/api/games/submissions/review")
        self.assertEqual(status, 403, anon_review)
        status, student_approve, _ = self.call(
            f"/api/games/submissions/{submission_id}/approve", "POST", {},
            cookie=student["cookie"])
        self.assertEqual(status, 403, student_approve)

        bad_signature = json.dumps({"key_id": "untrusted", "public_key": "00" * 32,
                                    "signature": "00" * 64, "package_digest": "00" * 32})
        status, bad_signed, _ = self.submit(
            owner, _package(f"bad-sign-{uuid.uuid4().hex[:10]}", signature=bad_signature))
        self.assertEqual(status, 400, bad_signed)
        self.assertEqual(bad_signed.get("code"), "PACKAGE_SIGNATURE_INVALID")

    def test_reviewer_uid_self_review_approval_install_and_share_chain(self):
        owner = self.register_teacher("review-owner")
        other = self.register_teacher("review-other")
        reviewer = self.register_teacher("review-reviewer")
        self.set_reviewer(reviewer)
        source = f"review-{uuid.uuid4().hex[:10]}"
        status, created, _ = self.submit(owner, _package(source, body="승인 테스트"))
        self.assertEqual(status, 200, created)
        submission_id = created["id"]
        self.submissions.append(submission_id)

        status, early_install, _ = self.install_submission(owner, submission_id)
        self.assertEqual(status, 409, early_install)
        self.assertEqual(early_install.get("code"), "SUBMISSION_APPROVAL_REQUIRED")
        status, non_reviewer_approve, _ = self.call(
            f"/api/games/submissions/{submission_id}/approve", "POST", {},
            cookie=owner["cookie"])
        self.assertEqual(status, 403, non_reviewer_approve)
        self.assertEqual(non_reviewer_approve.get("code"), "GAME_REVIEWER_REQUIRED")
        status, other_approve, _ = self.call(
            f"/api/games/submissions/{submission_id}/approve", "POST", {},
            cookie=other["cookie"])
        self.assertEqual(status, 403, other_approve)
        self.assertEqual(other_approve.get("code"), "GAME_REVIEWER_REQUIRED")
        status, reviewer_own, _ = self.submit(
            reviewer, _package(f"reviewer-own-{uuid.uuid4().hex[:10]}"))
        self.assertEqual(status, 200, reviewer_own)
        self.submissions.append(reviewer_own["id"])
        status, self_approve, _ = self.call(
            f"/api/games/submissions/{reviewer_own['id']}/approve", "POST", {},
            cookie=reviewer["cookie"])
        self.assertEqual(status, 403, self_approve)
        self.assertEqual(self_approve.get("code"), "SUBMISSION_SELF_REVIEW_DENIED")

        status, pending, _ = self.call("/api/games/submissions/review", cookie=reviewer["cookie"])
        self.assertEqual(status, 200, pending)
        self.assertTrue(any(row["id"] == submission_id for row in pending["submissions"]))
        self.assertTrue(pending["reviewer"])

        # The reviewer owns a different account, so approval is allowed.
        status, approved, _ = self.call(
            f"/api/games/submissions/{submission_id}/approve", "POST", {},
            cookie=reviewer["cookie"])
        self.assertEqual(status, 200, approved)
        self.assertEqual(approved["status"], "approved")
        self.assertTrue(approved["can_review"] is False)
        status, owner_detail, _ = self.call(
            f"/api/games/submissions/{submission_id}", cookie=owner["cookie"])
        self.assertEqual(status, 200, owner_detail)
        self.assertTrue(owner_detail["installable"])
        self.assertNotIn("reviewer_uid", json.dumps(owner_detail))

        status, no_ack, _ = self.install_submission(owner, submission_id, reviewed=False)
        self.assertEqual(status, 400, no_ack)
        status, installed, _ = self.install_submission(owner, submission_id)
        self.assertEqual(status, 200, installed)
        install_id = installed["module_id"]
        self.modules.append(install_id)
        self.assertEqual(installed["source_module_id"], source)
        self.assertEqual(installed["source_type"], "approved_submission")

        status, foreign_install, _ = self.install_submission(other, submission_id)
        self.assertEqual(status, 403, foreign_install)
        self.assertEqual(foreign_install.get("code"), "SUBMISSION_OWNER_REQUIRED")

        status, status_owner, _ = self.call("/api/games/status", cookie=owner["cookie"])
        self.assertEqual(status, 200, status_owner)
        row = next(row for row in status_owner["games"] if row["id"] == install_id)
        self.assertEqual(row["source_type"], "approved_submission")
        self.assertEqual(row["module_status"], "installed")

        status, published, _ = self.publish(owner, install_id)
        self.assertEqual(status, 200, published)
        share_id = published["id"]
        self.shares.append(share_id)
        self.assertEqual(published["source_type"], "approved_submission")
        status, copied, _ = self.call(f"/api/games/shares/{share_id}/install", "POST",
                                      {"reviewed": True}, cookie=other["cookie"])
        self.assertEqual(status, 200, copied)
        self.modules.append(copied["module_id"])
        self.assertEqual(copied["source_type"], "approved_submission")

        status, revoked, _ = self.call(
            f"/api/games/submissions/{submission_id}/revoke", "POST",
            {"reason": "검토 중 발견된 문제"}, cookie=reviewer["cookie"])
        self.assertEqual(status, 200, revoked)
        self.assertEqual(revoked["status"], "revoked")
        status, reinstall, _ = self.install_submission(owner, submission_id)
        self.assertEqual(status, 409, reinstall)
        admin = IdentityService(self.settings).db
        # Simulate a publish/revoke interleave where the revocation sweep did
        # not see a share row published immediately after its query.
        admin.collection("gameShares").document(share_id).update({"status": "published"})
        status, shares_after, _ = self.call("/api/games/shares", cookie=other["cookie"])
        self.assertEqual(status, 200, shares_after)
        self.assertFalse(any(row["id"] == share_id for row in shares_after["shares"]))
        status, own_shares, _ = self.call("/api/games/shares/mine", cookie=owner["cookie"])
        self.assertEqual(status, 200, own_shares)
        own_share = next(row for row in own_shares["shares"] if row["id"] == share_id)
        self.assertEqual(own_share["status"], "withdrawn")
        self.assertEqual(own_share["withdrawn_reason"], "submission_approval_revoked")
        status, share_after, _ = self.call(f"/api/games/shares/{share_id}", cookie=other["cookie"])
        self.assertEqual(status, 404, share_after)
        status, copy_after, _ = self.call(f"/api/games/shares/{share_id}/install", "POST",
                                          {"reviewed": True}, cookie=other["cookie"])
        self.assertEqual(status, 409, copy_after)
        # Installs are pointers to the approved version, so the revocation reaches them
        # at once (before products, copies kept running).
        status, still_installed, _ = self.call("/api/games/status", cookie=owner["cookie"])
        self.assertEqual(status, 200, still_installed)
        self.assertTrue(any(row["id"] == install_id and row["module_status"] == "revoked"
                            for row in still_installed["games"]))
        status, content, _ = content_via_grant_raw(self.call, install_id, owner)
        self.assertEqual((status, content.get("code")), (403, "GAME_REVOKED"))
        status, other_status, _ = self.call("/api/games/status", cookie=other["cookie"])
        self.assertEqual(status, 200, other_status)
        other_row = next(row for row in other_status["games"] if row["id"] == copied["module_id"])
        self.assertEqual(other_row["module_status"], "revoked")
        status, other_content, _ = self.call(
            f"/api/games/{copied['module_id']}/content-grant", "POST", {}, cookie=other["cookie"])
        self.assertEqual((status, other_content.get("code")), (403, "GAME_REVOKED"))
        status, republish, _ = self.publish(owner, install_id)
        self.assertEqual(status, 409, republish)

    def test_publish_rechecks_approval_after_revocation_race(self):
        owner = self.register_teacher("race-owner")
        reviewer = self.register_teacher("race-reviewer")
        self.set_reviewer(reviewer)
        source = f"race-{uuid.uuid4().hex[:10]}"
        status, created, _ = self.submit(owner, _package(source, body="철회 경합 테스트"))
        self.assertEqual(status, 200, created)
        submission_id = created["id"]
        self.submissions.append(submission_id)

        status, approved, _ = self.call(
            f"/api/games/submissions/{submission_id}/approve", "POST", {},
            cookie=reviewer["cookie"])
        self.assertEqual(status, 200, approved)
        status, installed, _ = self.install_submission(owner, submission_id)
        self.assertEqual(status, 200, installed)
        module_id = installed["module_id"]
        self.modules.append(module_id)

        original_assessment = GameService._approved_submission_assessment

        def revoke_after_package_check(service, current_id, submission, package_bytes):
            result = original_assessment(service, current_id, submission, package_bytes)
            revoke_status, revoked, _ = self.call(
                f"/api/games/submissions/{submission_id}/revoke", "POST",
                {"reason": "게시와 동시에 철회되는 합성 시험"}, cookie=reviewer["cookie"])
            self.assertEqual(revoke_status, 200, revoked)
            return result

        with mock.patch.object(GameService, "_approved_submission_assessment",
                               new=revoke_after_package_check):
            status, rejected, _ = self.publish(owner, module_id)

        self.assertEqual(status, 409, rejected)
        self.assertEqual(rejected.get("code"), "SHARED_GAME_SOURCE_APPROVAL_REQUIRED")
        admin = IdentityService(self.settings).db
        module = admin.collection("gameModules").document(module_id).get().to_dict() or {}
        share_id = _shared_game_id(owner["id"], source, module["package_hash"])
        self.shares.append(share_id)
        self.assertFalse(admin.collection("gameShares").document(share_id).get().exists)
        self.assertFalse(self._bucket().blob(
            f"game-shares/{share_id}/{module['package_hash']}/package.zip").exists())

    def test_approved_hash_tamper_and_old_approval_rejected(self):
        owner = self.register_teacher("hash-owner")
        reviewer = self.register_teacher("hash-reviewer")
        self.set_reviewer(reviewer)
        source = f"hash-{uuid.uuid4().hex[:10]}"
        status, created, _ = self.submit(owner, _package(source))
        self.assertEqual(status, 200, created)
        submission_id = created["id"]
        self.submissions.append(submission_id)
        status, approved, _ = self.call(
            f"/api/games/submissions/{submission_id}/approve", "POST", {},
            cookie=reviewer["cookie"])
        self.assertEqual(status, 200, approved)

        from cloud.identity import IdentityService
        admin = IdentityService(self.settings).db
        doc = admin.collection("gameSubmissions").document(submission_id).get().to_dict()
        bucket = self._bucket()
        bucket.blob(doc["archive_object"]).upload_from_string(
            b"tampered submission zip", content_type="application/zip")
        # (a) With a product version the install uses the immutable artifact written at
        # approval, so a changed submission zip neither blocks it nor reaches players.
        status, installed, _ = self.install_submission(owner, submission_id)
        self.assertEqual(status, 200, installed)
        self.modules.append(installed["module_id"])
        status, body, _ = content_via_grant(self.call, installed["module_id"], owner)
        self.assertEqual(status, 200)
        self.assertIn("제출 게임".encode("utf-8"), body)
        self.assertNotIn(b"tampered submission zip", body)

        # (b) A submission from before products (no version record) installs as a copy,
        # which still checks the archive and refuses a tampered one.
        legacy_source = f"hash-legacy-{uuid.uuid4().hex[:10]}"
        status, legacy_created, _ = self.submit(owner, _package(legacy_source))
        self.assertEqual(status, 200, legacy_created)
        legacy_id = legacy_created["id"]
        self.submissions.append(legacy_id)
        status, legacy_approved, _ = self.call(
            f"/api/games/submissions/{legacy_id}/approve", "POST", {}, cookie=reviewer["cookie"])
        self.assertEqual(status, 200, legacy_approved)
        legacy_doc = admin.collection("gameSubmissions").document(legacy_id).get().to_dict()
        admin.collection("gameVersions").document(legacy_doc["version_id"]).delete()
        admin.collection("gameProducts").document(legacy_doc["product_id"]).delete()
        admin.collection("gameSubmissions").document(legacy_id).update({"product_id": None, "version_id": None})
        bucket.blob(legacy_doc["archive_object"]).upload_from_string(
            b"tampered submission zip", content_type="application/zip")
        status, tampered_install, _ = self.install_submission(owner, legacy_id)
        self.assertEqual(status, 409, tampered_install)
        self.assertEqual(tampered_install.get("code"), "SUBMISSION_PACKAGE_TAMPERED")

        # A fresh valid submission (next version) tests an old approval hash mismatch.
        status, fresh_created, _ = self.submit(owner, _package(source, version="1.0.1"))
        self.assertEqual(status, 200, fresh_created)
        fresh_id = fresh_created["id"]
        self.submissions.append(fresh_id)
        status, fresh_approved, _ = self.call(
            f"/api/games/submissions/{fresh_id}/approve", "POST", {},
            cookie=reviewer["cookie"])
        self.assertEqual(status, 200, fresh_approved)
        admin.collection("gameSubmissions").document(fresh_id).update({
            "approval": {**admin.collection("gameSubmissions").document(fresh_id).get().to_dict()["approval"],
                         "content_hash": "0" * 64}})
        status, old_approval, _ = self.install_submission(owner, fresh_id)
        self.assertEqual(status, 409, old_approval)
        self.assertEqual(old_approval.get("code"), "SUBMISSION_APPROVAL_INVALID")

        status, forged, _ = self.call(
            f"/api/games/submissions/{fresh_id}/approve", "POST", {},
            cookie=owner["cookie"])
        self.assertEqual(status, 403, forged)

        status, forged_created, _ = self.submit(owner, _package(f"forged-{uuid.uuid4().hex[:10]}"))
        self.assertEqual(status, 200, forged_created)
        forged_id = forged_created["id"]
        self.submissions.append(forged_id)
        status, forged_approved, _ = self.call(
            f"/api/games/submissions/{forged_id}/approve", "POST", {},
            cookie=reviewer["cookie"])
        self.assertEqual(status, 200, forged_approved)
        admin.collection("gameSubmissions").document(forged_id).update({
            "source_module_id": "forged-source-id"})
        status, forged_install, _ = self.install_submission(owner, forged_id)
        self.assertEqual(status, 409, forged_install)
        self.assertEqual(forged_install.get("code"), "SUBMISSION_APPROVAL_INVALID")

    def test_reject_blocks_install_and_keeps_original(self):
        owner = self.register_teacher("reject-owner")
        reviewer = self.register_teacher("reject-reviewer")
        self.set_reviewer(reviewer)
        status, created, _ = self.submit(owner, _package(f"reject-{uuid.uuid4().hex[:10]}"))
        self.assertEqual(status, 200, created)
        submission_id = created["id"]
        self.submissions.append(submission_id)
        status, rejected, _ = self.call(
            f"/api/games/submissions/{submission_id}/reject", "POST",
            {"reason": "시작 파일 설명이 부족합니다."}, cookie=reviewer["cookie"])
        self.assertEqual(status, 200, rejected)
        self.assertEqual(rejected["status"], "rejected")
        status, install, _ = self.install_submission(owner, submission_id)
        self.assertEqual(status, 409, install)
        from cloud.identity import IdentityService
        stored = IdentityService(self.settings).db.collection("gameSubmissions").document(
            submission_id).get().to_dict()
        self.assertEqual(stored["status"], "rejected")
        self.assertTrue(stored["archive_object"])
        self.assertTrue(self._bucket().blob(stored["archive_object"]).exists())

if __name__ == "__main__":
    unittest.main()
