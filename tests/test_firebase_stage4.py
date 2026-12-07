"""Regression and boundary checks for Firebase Phase 4 evaluation materials.

Safety & Scope:
- Runs exclusively on local demo-think-grow emulators.
- All accounts, classes, problems, assignments, answers, media, and policies are synthetic.
- Verifies:
  1. Attachment add/download, MIME & magic bytes, size limits, author boundaries.
  2. Answer media upload/download, deduplication, quotas, teacher voice feedback, integrity.
  3. OCR availability reporting, non-destructive transcript drafts, student isolation.
  4. Teacher AI account AES-GCM key protection, consent checks, deliberation, observability.
  5. Local evidence search, registration, revocation, class boundaries.
  6. Portfolios, unassessed masking ('미평가'), public observation isolation.
  7. School record drafts, MOE guideline checks, explicit teacher approval.
  8. CSV formula injection defense, UTF-8-SIG BOM encoding.
  9. Retention policy dual approval, pre-deletion backup preservation, executed deletion.
  10. Strict fixture cleanup and read-back verification.
"""
import base64
import copy
from datetime import datetime, timedelta, timezone
import hashlib
from http.client import HTTPConnection
from http.cookies import SimpleCookie
import io
import json
import os
from pathlib import Path
import secrets
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
import urllib.error
import urllib.parse
import urllib.request
import uuid

from cloud.api_server import ThreadingHTTPServer, handler_for
from cloud.config import Settings
from cloud.evaluation_materials import EvaluationMaterialsService
from cloud.identity import IdentityError, IdentityService, _digest, _email_key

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
EMULATOR_REASON = "Firebase Phase 4 tests require demo Auth+Firestore+Storage emulators with demo-think-grow"

TINY_PNG = (
    b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' +
    b'\x00\x00\x00\x20\x00\x00\x00\x20\x08\x06\x00\x00\x00\x73\x7a\x7a\xf4' +
    (b'\x00' * 50) +
    b'IEND\xaeB`\x82'
)
def _create_ocr_test_png():
    try:
        from PIL import Image, ImageDraw, ImageFont
        img = Image.new('RGB', (400, 100), color=(255, 255, 255))
        d = ImageDraw.Draw(img)
        font = None
        for fp in (
            # The small Hangul font kept with the tests (tests/fixtures/fonts/README.md); system fonts after it.
            str(Path(__file__).resolve().parent / 'fixtures' / 'fonts' / 'ThinkGrowTestHangul.ttf'),
            'C:/Windows/Fonts/malgun.ttf',
            '/usr/share/fonts/truetype/nanum/NanumGothic.ttf',
            '/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf',
        ):
            if os.path.isfile(fp):
                try:
                    font = ImageFont.truetype(fp, 24)
                    break
                except Exception:
                    pass
        d.text((10, 30), '물이 증발합니다', fill=(0, 0, 0), font=font)
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        return buf.getvalue()
    except Exception:
        return TINY_PNG


VALID_KOREAN_PNG = _create_ocr_test_png()

TINY_JPEG = (
    b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00\x60\x00\x60\x00\x00'
    b'\xff\xdb\x00C\x00' + (b'\x01' * 64) +
    b'\xff\xc0\x00\x11\x08\x00\x20\x00\x20\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01'
    b'\xff\xd9'
)

TINY_PDF = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"
TINY_TXT = "햇빛과 상태 변화에 관한 관찰 기록입니다.".encode("utf-8")
TINY_WAV = b'RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x44\xac\x00\x00' + b'\x00' * 20


class RetentionBackupSafetyUnitTests(unittest.TestCase):
    def service(self):
        service = object.__new__(EvaluationMaterialsService)
        service.settings = SimpleNamespace(mode="cloud")
        service.identity = SimpleNamespace(app=object())
        service.bucket = SimpleNamespace(name="think-grow-student-media")
        service.storage = Mock()
        return service

    def test_cloud_requires_separate_effective_locked_backup_bucket(self):
        service = self.service()
        locked_bucket = SimpleNamespace(
            name="think-grow-retention-backups",
            retention_policy_locked=True,
            retention_period=365 * 86400,
            retention_policy_effective_time=datetime.now(timezone.utc) - timedelta(minutes=1),
            reload=Mock(),
        )
        service.storage.bucket.return_value = locked_bucket
        with patch.dict(os.environ, {"THINKGROW_RETENTION_BACKUP_BUCKET": locked_bucket.name}):
            self.assertIs(service._retention_backup_bucket(), locked_bucket)

        locked_bucket.retention_policy_locked = False
        with patch.dict(os.environ, {"THINKGROW_RETENTION_BACKUP_BUCKET": locked_bucket.name}):
            with self.assertRaises(IdentityError) as raised:
                service._retention_backup_bucket()
        self.assertEqual(raised.exception.code, "BACKUP_BUCKET_NOT_LOCKED")

    def test_cloud_rejects_media_bucket_as_backup_bucket(self):
        service = self.service()
        with patch.dict(os.environ, {"THINKGROW_RETENTION_BACKUP_BUCKET": service.bucket.name}):
            with self.assertRaises(IdentityError) as raised:
                service._retention_backup_bucket()
        self.assertEqual(raised.exception.code, "BACKUP_BUCKET_MUST_BE_SEPARATE")

    def test_backup_upload_is_create_only_and_readback_verified(self):
        service = self.service()

        class FakeBlob:
            generation = 7

            def __init__(self, corrupt=False):
                self.corrupt = corrupt
                self.data = b""
                self.size = 0

            def upload_from_string(self, data, content_type, if_generation_match):
                self.data = data
                self.size = len(data)
                self.precondition = if_generation_match
                self.content_type = content_type

            def reload(self):
                return None

            def download_as_bytes(self):
                return self.data + (b"changed" if self.corrupt else b"")

        class FakeBucket:
            def __init__(self, blob):
                self.value = blob

            def blob(self, name):
                self.path = name
                return self.value

        blob = FakeBlob()
        bucket = FakeBucket(blob)
        result = service._store_retention_backup(bucket, "backups/retention/test.json", {"ok": True})
        self.assertIs(result, blob)
        self.assertEqual(blob.precondition, 0)
        self.assertEqual(bucket.path, "backups/retention/test.json")

        with self.assertRaises(IdentityError) as raised:
            service._store_retention_backup(FakeBucket(FakeBlob(corrupt=True)), "backups/retention/bad.json", {"ok": True})
        self.assertEqual(raised.exception.code, "BACKUP_VERIFICATION_FAILED")

    def test_cleanup_journal_write_failures_are_reported(self):
        service = object.__new__(EvaluationMaterialsService)
        service._retention_last_recovery_at = 10.0
        operation_ref = SimpleNamespace(id="operation-123", update=Mock(side_effect=RuntimeError("Firestore unavailable")))

        service._delete_retention_blob = Mock(side_effect=RuntimeError("Storage unavailable"))
        with self.assertRaises(IdentityError) as pending_error:
            service._complete_retention_storage_cleanup(
                operation_ref,
                {"cleanup_attempts": 0, "media_blobs": [{"id": "media-1"}]},
            )
        self.assertEqual(pending_error.exception.code, "RETENTION_CLEANUP_JOURNAL_FAILED")
        self.assertIn("operation-123", str(pending_error.exception))

        operation_ref.update.reset_mock(side_effect=True)
        operation_ref.update.side_effect = RuntimeError("Firestore unavailable")
        service._delete_retention_blob = Mock()
        with self.assertRaises(IdentityError) as completed_error:
            service._complete_retention_storage_cleanup(
                operation_ref,
                {"cleanup_attempts": 0, "media_blobs": []},
            )
        self.assertEqual(completed_error.exception.code, "RETENTION_CLEANUP_JOURNAL_FAILED")
        self.assertIn("operation-123", str(completed_error.exception))


class EvaluationMaterialsHttpRouteContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = Settings.load({})
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(cls.settings))
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(timeout=5)

    def request(self, path, method="POST", body="{}", origin="https://unexpected.invalid"):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            connection.request(method, path, body, {
                "Origin": origin, "Content-Type": "application/json",
            })
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), json.loads(response.read())
        finally:
            connection.close()

    def test_post_origin_rejection_and_unsupported_method_fallback(self):
        status, headers, payload = self.request("/api/essay/ai-account-save")
        self.assertEqual(status, 403)
        self.assertEqual(payload["code"], "ORIGIN_REJECTED")
        self.assertEqual(headers["Cache-Control"], "no-store")

        status, _, payload = self.request(
            "/api/essay/ai-account-save", method="PUT", origin=self.settings.public_origin)
        self.assertEqual(status, 503)
        self.assertEqual(payload["code"], "CLOUD_DATA_MIGRATION_PENDING")


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class FirebaseStage4Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        storage_host = os.environ.get("FIREBASE_STORAGE_EMULATOR_HOST", "127.0.0.1:9199")
        if not os.environ.get("STORAGE_EMULATOR_HOST"):
            os.environ["STORAGE_EMULATOR_HOST"] = f"http://{storage_host}" if not storage_host.startswith("http") else storage_host
        cls.settings = EMULATOR_SETTINGS
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(cls.settings))
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    def setUp(self):
        self.teachers = []
        self.students = []
        self.tracked_blobs = []
        self.addCleanup(self._cleanup)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(timeout=5)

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
        req = urllib.request.Request(self.base + clean_path, data=data, headers=headers, method=method)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=15) as resp:
                body = resp.read()
                try:
                    parsed = json.loads(body.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    parsed = body
                return resp.status, parsed, resp.headers
        except urllib.error.HTTPError as error:
            body = error.read()
            try:
                parsed = json.loads(body.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                parsed = body
            return error.code, parsed, error.headers

    def _cookie(self, headers):
        raw = headers.get("Set-Cookie", "")
        cookie = SimpleCookie()
        cookie.load(raw)
        return cookie["__session"].value if "__session" in cookie else ""

    def register_teacher(self, label="t"):
        email = f"{label}-{uuid.uuid4().hex}@example.invalid"
        password = "Synthetic-Password-" + secrets.token_urlsafe(9) + "!"
        status, data, _ = self.call("/api/essay/register", "POST",
                                    {"name": f"합성 {label}", "login": email, "password": password})
        self.assertEqual(status, 201, data)
        teacher = {"email": email, "password": password, "id": data["id"], "cookie": ""}
        self.teachers.append(teacher)
        status, data, headers = self.call("/api/essay/login", "POST", {"login": email, "password": password})
        self.assertEqual(status, 200, data)
        cookie = self._cookie(headers)
        self.assertTrue(cookie)
        teacher["cookie"] = cookie
        return teacher

    def create_class(self, teacher, name="합성 4학년 1반"):
        status, data, _ = self.call("/api/essay/class", "POST",
                                    {"name": name, "grade": "4", "section": "1"},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        return data

    def create_student(self, teacher, class_id, name="합성 학생", number=None):
        # A class rejects a repeated student number, so default numbers follow creation order.
        number = number or f"{len(self.students) + 1:02d}"
        status, data, _ = self.call("/api/essay/student", "POST",
                                    {"class_id": class_id, "name": name, "number": number},
                                    cookie=teacher["cookie"])
        self.assertEqual(status, 200, data)
        student_id = data["id"]
        status, ldata, headers = self.call("/api/essay/login", "POST",
                                           {"login": data["login"], "password": data["code"]})
        self.assertEqual(status, 200, ldata)
        cookie = self._cookie(headers)
        self.assertTrue(cookie)
        record = {"id": student_id, "login": data["login"], "code": data["code"], "cookie": cookie, "name": name}
        self.students.append(record)
        return record

    def create_problem(self, teacher, title="상태 변화와 물의 증발"):
        payload = {
            "problem": {
                "title": title,
                "subject": "과학",
                "grade": "4",
                "unit": "3. 상태 변화",
                "body": "햇빛이 비칠 때 물이 줄어드는 까닭을 서술하세요.",
                "model_answer": "햇빛에 의해 물이 증발하여 수증기로 변하기 때문입니다.",
                "hint": "물이 수증기로 변하는 현상을 생각해 보세요.",
                "evaluation_mode": "score",
                "show_hint": True,
                "teacher_memo": "교사 전용 메모",
                "char_limit": 500,
            },
            "rubrics": [
                {"label": "과학적 개념", "max_score": 5, "description": "증발과 수증기 개념 설명", "student_description": "증발과 수증기를 바르게 설명해요."},
                {"label": "인과관계", "max_score": 5, "description": "햇빛과 상태변화의 원인-결과 서술", "student_description": "원인과 결과를 잘 연결해요."},
            ],
            "learning": {
                "standard_ids": [],
                "review": {"alignment": True, "language": True, "evidence": True, "fairness": True},
            }
        }
        status, prob, _ = self.call("/api/essay/problem", "POST", payload, cookie=teacher["cookie"])
        self.assertEqual(status, 200, prob)
        return prob["id"]

    def _cleanup(self):
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)
        if self.settings.mode == "emulator":
            from google.auth.credentials import AnonymousCredentials
            from google.cloud import storage as gcs
            gcs_client = gcs.Client(project=self.settings.project_id, credentials=AnonymousCredentials())
            bucket = gcs_client.bucket(f"{self.settings.project_id}.appspot.com")
        else:
            from firebase_admin import storage
            bucket = storage.bucket(f"{self.settings.project_id}.appspot.com", app=admin.app)

        refs = {}
        auth_uids = set()

        def track(ref):
            if ref and ref.path not in refs:
                refs[ref.path] = ref

        for teacher in self.teachers:
            tid = teacher.get("id")
            email = teacher.get("email")
            email_key = _email_key(email) if email else ""
            t_snap = admin.db.collection("teachers").document(tid).get() if tid else None
            uid = t_snap.to_dict().get("uid") if t_snap and t_snap.exists else ""

            for cid in [c.id for c in admin.db.collection("classes").where("owner_id", "==", tid).stream()]:
                track(admin.db.collection("classes").document(cid))
                for collection in (
                    "classroomDiagnosticClassState",
                    "classroomDiagnosticSessions",
                    "classroomDiagnosticSubmissions",
                    "classroomDiagnosticEvents",
                ):
                    for diagnostic in admin.db.collection(collection).where("class_id", "==", cid).stream():
                        track(diagnostic.reference)
                for g in admin.db.collection("classTeacherGrants").where("class_id", "==", cid).stream():
                    track(g.reference)
                for m in admin.db.collection("classMemberships").where("class_id", "==", cid).stream():
                    track(m.reference)
                for a in admin.db.collection("assignments").where("class_id", "==", cid).stream():
                    track(a.reference)
                    aid = a.id
                    for ans in admin.db.collection("answers").where("assignment_id", "==", aid).stream():
                        track(ans.reference)
                        for v in admin.db.collection("answerVersions").where("answer_id", "==", ans.id).stream():
                            track(v.reference)
                            for gr in admin.db.collection("gradingResults").where("answer_version_id", "==", v.id).stream():
                                track(gr.reference)
                            for avm in admin.db.collection("answerVersionMedia").where("version_id", "==", v.id).stream():
                                track(avm.reference)
                            for d in admin.db.collection("aiVirtualDeliberations").where("version_id", "==", v.id).stream():
                                track(d.reference)
                    for tr in admin.db.collection("answerTranscripts").where("assignment_id", "==", aid).stream():
                        track(tr.reference)
                    for med in admin.db.collection("answerMedia").where("assignment_id", "==", aid).stream():
                        track(med.reference)
                        try:
                            bucket.blob(f"media/{med.id}").delete()
                        except Exception:
                            pass
                for obs in admin.db.collection("observations").where("class_id", "==", cid).stream():
                    track(obs.reference)
                for port in admin.db.collection("studentPortfolios").where("class_id", "==", cid).stream():
                    track(port.reference)
                for rec in admin.db.collection("schoolRecordDrafts").where("class_id", "==", cid).stream():
                    track(rec.reference)
                for perm in admin.db.collection("studentProcessingPermissions").where("class_id", "==", cid).stream():
                    track(perm.reference)
                for ret in admin.db.collection("retentionPolicies").where("class_id", "==", cid).stream():
                    track(ret.reference)
                for ret_log in admin.db.collection("retentionDeletionLogs").where("class_id", "==", cid).stream():
                    track(ret_log.reference)
                    backup_path = (ret_log.to_dict() or {}).get("pre_deletion_backup")
                    if backup_path:
                        self.tracked_blobs.append(backup_path)

            for rlog in admin.db.collection("retentionDeletionLogs").where("requested_by", "==", tid).stream():
                track(rlog.reference)

            for p in admin.db.collection("problems").where("author_id", "==", tid).stream():
                track(p.reference)
                for att in admin.db.collection("attachments").where("problem_id", "==", p.id).stream():
                    track(att.reference)
                    try:
                        bucket.blob(f"attachments/{att.id}").delete()
                    except Exception:
                        pass
            for att in admin.db.collection("attachments").where("owner_id", "==", tid).stream():
                track(att.reference)
                try:
                    bucket.blob(f"attachments/{att.id}").delete()
                except Exception:
                    pass

            for b in admin.db.collection("assignmentBundles").where("author_id", "==", tid).stream():
                track(b.reference)
            for ev in admin.db.collection("localEvidenceRecords").where("author_id", "==", tid).stream():
                track(ev.reference)
            for acc in admin.db.collection("teacherAIAccounts").where("owner_id", "==", tid).stream():
                track(acc.reference)
            track(admin.db.collection("teacherAIAccounts").document(tid))
            for ai_job in admin.db.collection("aiAuthoringJobs").where("owner_id", "==", tid).stream():
                track(ai_job.reference)
            for daily_usage in admin.db.collection("aiAuthoringDailyUsage").where("owner_id", "==", tid).stream():
                track(daily_usage.reference)
            track(admin.db.collection("teacherPolicies").document(tid))
            track(admin.db.collection("retentionPolicies").document(tid))
            for usage in admin.db.collection("aiProviderUsageDaily").where("owner_id", "==", tid).stream():
                track(usage.reference)
            for met in admin.db.collection("aiRequestMetrics").where("actor_id", "==", tid).stream():
                track(met.reference)
            for prop in admin.db.collection("aiProposals").where("owner_id", "==", tid).stream():
                track(prop.reference)

            for audit in admin.db.collection("auditLogs").where("actor_id", "==", tid).stream():
                track(audit.reference)
            for coll, doc_id in (("teachers", tid), ("teacherEmails", email_key), ("uidMappings", uid), ("teacherRecovery", uid)):
                if doc_id:
                    track(admin.db.collection(coll).document(doc_id))
            if uid:
                auth_uids.add(uid)

        for student in self.students:
            sid = student.get("id")
            s_snap = admin.db.collection("students").document(sid).get() if sid else None
            suid = s_snap.to_dict().get("uid", sid) if s_snap and s_snap.exists else sid
            track(admin.db.collection("students").document(sid))
            track(admin.db.collection("uidMappings").document(suid))
            if student.get("login"):
                track(admin.db.collection("studentLogins").document(_digest(student["login"].casefold())))
            for m in admin.db.collection("classMemberships").where("student_id", "==", sid).stream():
                track(m.reference)
            for audit in admin.db.collection("auditLogs").where("actor_id", "==", sid).stream():
                track(audit.reference)
            if suid:
                auth_uids.add(suid)

        for blob_name in self.tracked_blobs:
            try:
                bucket.blob(blob_name).delete()
            except Exception:
                pass

        references = list(refs.values())
        for offset in range(0, len(references), 400):
            batch = admin.db.batch()
            for ref in references[offset:offset + 400]:
                batch.delete(ref)
            batch.commit()

        for uid in auth_uids:
            try:
                admin.auth.delete_user(uid, app=admin.app)
            except admin.auth.UserNotFoundError:
                pass

        # Read-back verification
        leftovers = [ref.path for ref in references if ref.get().exists]
        self.assertEqual(leftovers, [], f"Synthesized Phase 4 Firestore documents remained after test cleanup: {leftovers}")
        remaining_auth = []
        for uid in auth_uids:
            try:
                admin.auth.get_user(uid, app=admin.app)
                remaining_auth.append(uid)
            except admin.auth.UserNotFoundError:
                pass
        self.assertEqual(remaining_auth, [], f"Synthetic Auth users remained after test cleanup: {remaining_auth}")

    # ==========================================================================
    # TESTS
    # ==========================================================================

    def test_attachment_add_download_and_boundary_checks(self):
        t1 = self.register_teacher("att-t1")
        t2 = self.register_teacher("att-t2")
        c1 = self.create_class(t1, "첨부 학급")
        s1 = self.create_student(t1, c1["id"], "첨부 학생")
        prob_id = self.create_problem(t1, "첨부 문제")

        # 1. Non-author cannot attach
        bad_att = {"problem_id": prob_id, "name": "test.png", "mime": "image/png", "base64": base64.b64encode(TINY_PNG).decode()}
        status, data, _ = self.call("/api/essay/attachment-add", "POST", bad_att, cookie=t2["cookie"])
        self.assertEqual(status, 403, data)

        # 2. Author attaches PNG (inline download)
        status, data, _ = self.call("/api/essay/attachment-add", "POST", bad_att, cookie=t1["cookie"])
        self.assertEqual(status, 200, data)
        att_id = data["id"]
        self.tracked_blobs.append(f"attachments/{att_id}")

        # Author downloads attachment
        status, body, headers = self.call(f"/api/essay/attachment?id={att_id}", cookie=t1["cookie"])
        self.assertEqual(status, 200)
        self.assertEqual(body, TINY_PNG)
        self.assertIn("inline", headers.get("Content-Disposition", ""))

        # 3. Size limit > 2MB rejected
        huge = {"problem_id": prob_id, "name": "huge.txt", "mime": "text/plain", "base64": base64.b64encode(b"A" * (2 * 1024 * 1024 + 10)).decode()}
        status, _, _ = self.call("/api/essay/attachment-add", "POST", huge, cookie=t1["cookie"])
        self.assertEqual(status, 413)

        # 4. Attach PDF (attachment disposition)
        pdf_att = {"problem_id": prob_id, "name": "sheet.pdf", "mime": "application/pdf", "base64": base64.b64encode(TINY_PDF).decode()}
        status, pdata, _ = self.call("/api/essay/attachment-add", "POST", pdf_att, cookie=t1["cookie"])
        self.assertEqual(status, 200)
        pdf_id = pdata["id"]
        self.tracked_blobs.append(f"attachments/{pdf_id}")

        status, body, headers = self.call(f"/api/essay/attachment?id={pdf_id}", cookie=t1["cookie"])
        self.assertEqual(status, 200)
        self.assertIn("attachment", headers.get("Content-Disposition", ""))

        # 5. Create assignment with snapshot including attachments
        asgn_payload = {"class_id": c1["id"], "problem_id": prob_id, "draft": False}
        status, asgn, _ = self.call("/api/essay/assignment", "POST", asgn_payload, cookie=t1["cookie"])
        self.assertEqual(status, 200, asgn)
        aid = asgn["id"]

        # Student assigned can download via assignment_id
        status, body, _ = self.call(f"/api/essay/attachment?id={att_id}&assignment_id={aid}", cookie=s1["cookie"])
        self.assertEqual(status, 200)
        self.assertEqual(body, TINY_PNG)

        # Student without assignment_id or unassigned cannot download
        status, _, _ = self.call(f"/api/essay/attachment?id={att_id}", cookie=s1["cookie"])
        self.assertEqual(status, 403)

    def test_student_answer_media_upload_download_quota_and_deduplication(self):
        t1 = self.register_teacher("med-t1")
        c1 = self.create_class(t1, "미디어 학급")
        s1 = self.create_student(t1, c1["id"], "미디어 학생 1")
        s2 = self.create_student(t1, c1["id"], "미디어 학생 2")
        prob_id = self.create_problem(t1, "미디어 문제")
        status, asgn, _ = self.call("/api/essay/assignment", "POST", {"class_id": c1["id"], "problem_id": prob_id}, cookie=t1["cookie"])
        self.assertEqual(status, 200, asgn)
        aid = asgn["id"]

        # 1. Student uploads drawing (PNG)
        upload_payload = {
            "assignment_id": aid,
            "media_type": "drawing",
            "file_name": "my_drawing.png",
            "mime_type": "image/png",
            "base64": base64.b64encode(TINY_PNG).decode(),
        }
        status, res, _ = self.call("/api/essay/media-upload", "POST", upload_payload, cookie=s1["cookie"])
        self.assertEqual(status, 200, res)
        self.assertEqual(res["reused"], False)
        mid = res["media_id"]
        self.tracked_blobs.append(f"media/{mid}")

        # 2. Idempotent deduplication: upload identical media returns reused: True
        status, res2, _ = self.call("/api/essay/media-upload", "POST", upload_payload, cookie=s1["cookie"])
        self.assertEqual(status, 200, res2)
        self.assertEqual(res2["reused"], True)
        self.assertEqual(res2["media_id"], mid)

        # 3. SVG rejection
        bad_svg = {
            "assignment_id": aid, "media_type": "drawing", "file_name": "vector.svg",
            "mime_type": "image/svg+xml", "base64": base64.b64encode(b"<svg>alert()</svg>").decode()
        }
        status, _, _ = self.call("/api/essay/media-upload", "POST", bad_svg, cookie=s1["cookie"])
        self.assertEqual(status, 400)

        # 4. Teacher cannot upload student drawing, only voice_feedback
        status, _, _ = self.call("/api/essay/media-upload", "POST", upload_payload, cookie=t1["cookie"])
        self.assertEqual(status, 403)

        # 5. Media download: student 1 downloads own media
        status, body, headers = self.call(f"/api/essay/media-download?id={mid}&assignment_id={aid}", cookie=s1["cookie"])
        self.assertEqual(status, 200)
        self.assertEqual(body, TINY_PNG)
        self.assertIn("sandbox", headers.get("Content-Security-Policy", ""))
        self.assertIn("nosniff", headers.get("X-Content-Type-Options", ""))

        # Student 2 cannot download student 1's private drawing
        status, _, _ = self.call(f"/api/essay/media-download?id={mid}&assignment_id={aid}", cookie=s2["cookie"])
        self.assertEqual(status, 403)

        # 6. Media integrity verification: student is denied, teacher is authorized with scoped count
        status, _, _ = self.call(f"/api/essay/media-integrity?class_id={c1['id']}", cookie=s1["cookie"])
        self.assertEqual(status, 403, "Student must be denied access to media-integrity audit")

        status, integ, _ = self.call(f"/api/essay/media-integrity?class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200, integ)
        self.assertEqual(integ["total_count"], 1)
        self.assertEqual(integ["healthy_count"], 1)
        self.assertEqual(integ["corrupt_ids"], [])

    def test_ocr_availability_and_transcripts(self):
        t1 = self.register_teacher("ocr-t1")
        c1 = self.create_class(t1, "OCR 학급")
        s1 = self.create_student(t1, c1["id"], "OCR 학생")
        prob_id = self.create_problem(t1, "OCR 문제")
        status, asgn, _ = self.call("/api/essay/assignment", "POST", {"class_id": c1["id"], "problem_id": prob_id}, cookie=t1["cookie"])
        self.assertEqual(status, 200)
        aid = asgn["id"]

        # 1. OCR availability check
        status, data, _ = self.call("/api/essay/ocr-available", cookie=t1["cookie"])
        self.assertEqual(status, 200, data)
        self.assertIn("available", data)
        self.assertEqual(data["engine"], "Tesseract (kor)")

        # Upload valid image media
        upload_payload = {
            "assignment_id": aid,
            "media_type": "drawing",
            "file_name": "ocr_sheet.png",
            "mime_type": "image/png",
            "base64": base64.b64encode(VALID_KOREAN_PNG).decode(),
        }
        status, m_res, _ = self.call("/api/essay/media-upload", "POST", upload_payload, cookie=s1["cookie"])
        self.assertEqual(status, 200, m_res)
        mid = m_res["media_id"]
        self.tracked_blobs.append(f"media/{mid}")

        # 2. If OCR is unavailable, ocr-recognize returns 501
        if not data["available"]:
            status, res, _ = self.call("/api/essay/ocr-recognize", "POST", {"assignment_id": aid, "media_id": mid}, cookie=s1["cookie"])
            self.assertEqual(status, 501, res)
            self.assertEqual(res.get("code"), "OCR_NOT_AVAILABLE")
        else:
            status, res, _ = self.call("/api/essay/ocr-recognize", "POST", {"assignment_id": aid, "media_id": mid}, cookie=s1["cookie"])
            self.assertEqual(status, 200, res)
            self.assertIn("raw_transcript", res)
            self.assertIn("transcript_id", res)

        # 3. Save transcript draft
        tr_payload = {
            "assignment_id": aid,
            "source_type": "stt",
            "raw_transcript": "물이 증발해서 공기 중으로 날아갑니다.",
            "edited_transcript": "물이 증발하여 공기 중으로 날아갑니다.",
            "status": "draft"
        }
        status, tr_res, _ = self.call("/api/essay/transcript-save", "POST", tr_payload, cookie=s1["cookie"])
        self.assertEqual(status, 200, tr_res)
        tid = tr_res["transcript_id"]

        # 4. List transcripts
        status, tr_list, _ = self.call(f"/api/essay/transcripts?assignment_id={aid}", cookie=s1["cookie"])
        self.assertEqual(status, 200, tr_list)
        self.assertTrue(any(t["id"] == tid for t in tr_list))

    def test_ai_account_save_deliberation_and_observability(self):
        t1 = self.register_teacher("ai-t1")
        t2 = self.register_teacher("ai-t2")
        c1 = self.create_class(t1, "AI 학급")
        s1 = self.create_student(t1, c1["id"], "AI 학생")
        prob_id = self.create_problem(t1, "AI 문제")
        status, asgn, _ = self.call("/api/essay/assignment", "POST", {"class_id": c1["id"], "problem_id": prob_id}, cookie=t1["cookie"])
        self.assertEqual(status, 200)
        aid = asgn["id"]

        # Student submits answer
        ans_payload = {"assignment_id": aid, "body": "햇빛에 의해 물이 증발하기 때문에 물이 줄어듭니다.", "expected_version": 0, "submit": True}
        status, ans, _ = self.call("/api/essay/answer", "POST", ans_payload, cookie=s1["cookie"])
        self.assertEqual(status, 200, ans)

        # 1. AI account save with AES-GCM
        valid_key = "sk-test-" + secrets.token_hex(20)
        ai_acc = {"key": valid_key, "model": "gpt-4o-mini", "enabled": True}
        status, saved, _ = self.call("/api/essay/ai-account-save", "POST", ai_acc, cookie=t1["cookie"])
        self.assertEqual(status, 200, saved)
        self.assertTrue(saved["has_key"])

        # 2. AI provider connection test
        status, conn_test, _ = self.call("/api/essay/ai-provider-test?provider_id=openai", cookie=t1["cookie"])
        self.assertEqual(status, 200, conn_test)
        self.assertTrue(conn_test["available"])

        # 3. AI settings: key is masked, never returned in plaintext
        status, sets, _ = self.call("/api/essay/ai-settings", cookie=t1["cookie"])
        self.assertEqual(status, 200, sets)
        self.assertTrue(sets["has_key"])
        self.assertNotIn(valid_key, json.dumps(sets))
        self.assertFalse(sets.get("policy_approved", False), "External AI must NOT be reported as approved before explicit confirmation")

        # 4. Deliberation without student external AI consent is denied before any external request.
        delib_req = {"assignment_id": aid, "student_id": s1["id"]}
        status, _, _ = self.call("/api/essay/ai-deliberation-preview", "POST", delib_req, cookie=t1["cookie"])
        self.assertEqual(status, 409)

        # Set up and confirm class retention policy without external AI approval
        status, s_pol, _ = self.call("/api/essay/retention-policy-save", "POST",
                                     {"class_id": c1["id"], "retention_days": 180, "approver_2": t2["id"]},
                                     cookie=t1["cookie"])
        self.assertEqual(status, 200, s_pol)
        status, c_pol, _ = self.call("/api/essay/retention-policy-confirm", "POST",
                                     {"class_id": c1["id"], "password": t2["password"]},
                                     cookie=t2["cookie"])
        self.assertEqual(status, 200, c_pol)

        # AI settings must still report policy_approved as False because external AI was not approved
        status, sets_unapproved, _ = self.call("/api/essay/ai-settings", cookie=t1["cookie"])
        self.assertEqual(status, 200, sets_unapproved)
        self.assertFalse(sets_unapproved.get("policy_approved", False), "General retention policy approval must not mark policy_approved as True when external_ai_approved is False")

        # Fetch official class policy hash
        status, perm_info, _ = self.call(f"/api/essay/processing-permissions?class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200, perm_info)
        policy_hash = perm_info["policy_hash"]
        self.assertTrue(policy_hash)

        # Student consent attempt when school policy has NOT approved external AI must fail with 409 POLICY_NOT_APPROVED
        perm_payload = {
            "class_id": c1["id"], "student_id": s1["id"], "purpose": "external_ai",
            "state": "allowed", "evidence": "학부모 서면 동의서 접수 완료", "policy_hash": policy_hash, "revision": 0
        }
        status, p_denied, _ = self.call("/api/essay/processing-save", "POST", perm_payload, cookie=t1["cookie"])
        self.assertEqual(status, 409, p_denied)
        self.assertEqual(p_denied.get("code"), "POLICY_NOT_APPROVED")

        # Now save retention policy with explicit external_ai_approved: True
        status, s_pol2, _ = self.call("/api/essay/retention-policy-save", "POST",
                                      {"class_id": c1["id"], "retention_days": 180, "approver_2": t2["id"], "external_ai_approved": True},
                                      cookie=t1["cookie"])
        self.assertEqual(status, 200, s_pol2)
        status, c_pol2, _ = self.call("/api/essay/retention-policy-confirm", "POST",
                                      {"class_id": c1["id"], "password": t2["password"]},
                                      cookie=t2["cookie"])
        self.assertEqual(status, 200, c_pol2)
        self.assertTrue(c_pol2["external_ai_approved"])

        # AI settings must now report policy_approved as True
        status, sets_approved, _ = self.call("/api/essay/ai-settings", cookie=t1["cookie"])
        self.assertEqual(status, 200, sets_approved)
        self.assertTrue(sets_approved.get("policy_approved", False), "AI settings policy_approved must be True after dual confirmation of external AI")

        # Fetch updated class policy hash
        status, perm_info2, _ = self.call(f"/api/essay/processing-permissions?class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200, perm_info2)
        policy_hash2 = perm_info2["policy_hash"]
        self.assertTrue(policy_hash2)

        # Grant student consent with updated approved policy hash
        perm_payload["policy_hash"] = policy_hash2
        status, p_res, _ = self.call("/api/essay/processing-save", "POST", perm_payload, cookie=t1["cookie"])
        self.assertEqual(status, 200, p_res)

        # 5. Deliberation requires an explicit preview/hash and external-send confirmation
        status, delib_preview, _ = self.call("/api/essay/ai-preview", "POST",
                                            {"assignment_id": aid, "student_id": s1["id"], "kind": "grade"},
                                            cookie=t1["cookie"])
        self.assertEqual(status, 200, delib_preview)
        delib_req.update(reviewed=True, confirm_external=True, preview_hash=delib_preview["hash"])
        status, delib, _ = self.call("/api/essay/ai-deliberation-preview", "POST", delib_req, cookie=t1["cookie"])
        self.assertEqual(status, 200, delib)
        self.assertIn("perspective_a", delib)
        self.assertIn("perspective_b", delib)
        self.assertTrue(delib["is_simulated"])
        delib_id = delib["deliberation_id"]

        # Confirm deliberation
        conf_payload = {"deliberation_id": delib_id, "choice": "perspective_a"}
        status, conf_res, _ = self.call("/api/essay/ai-deliberation-confirm", "POST", conf_payload, cookie=t1["cookie"])
        self.assertEqual(status, 200, conf_res)
        self.assertEqual(conf_res["status"], "confirmed")

        # 6. Real AI propose with validated schema execution
        status, prev, _ = self.call("/api/essay/ai-preview", "POST",
                                    {"assignment_id": aid, "student_id": s1["id"], "kind": "grade"},
                                    cookie=t1["cookie"])
        self.assertEqual(status, 200, prev)
        req_id = "ai-test-req-" + secrets.token_hex(8)
        prop_req = {
            "assignment_id": aid, "student_id": s1["id"], "kind": "grade",
            "request_id": req_id, "reviewed": True, "preview_hash": prev["hash"]
        }
        status, prop, _ = self.call("/api/essay/ai-propose", "POST", prop_req, cookie=t1["cookie"])
        self.assertEqual(status, 200, prop)
        self.assertEqual(prop["state"], "ready")
        self.assertIn("feedback", prop["result"])
        self.assertIn("scores", prop["result"])

        # 7. Cost observability
        status, obs, _ = self.call("/api/essay/ai-cost-observability", cookie=t1["cookie"])
        self.assertEqual(status, 200, obs)
        self.assertIn("today_requests", obs)
        self.assertIn("simulated_requests", obs)
        self.assertGreaterEqual(obs["today_requests"], 2)
        usage_id = hashlib.sha256(t1["id"].encode()).hexdigest()[:32] + "__" + datetime.now(timezone.utc).date().isoformat()
        admin = IdentityService(self.settings)
        usage = admin.db.collection("aiProviderUsageDaily").document(usage_id).get()
        self.assertTrue(usage.exists)
        self.assertGreaterEqual(usage.to_dict().get("count", 0), 2)

    def test_teacher_ai_keys_are_provider_scoped_for_openai_claude_and_gemini(self):
        teacher = self.register_teacher("ai-multi-provider")
        models = {"openai": "gpt-4o-mini", "anthropic": "claude-sonnet-4-6", "gemini": "gemini-3.5-flash-lite"}
        raw_keys = {provider: "synthetic-" + provider + "-" + secrets.token_hex(12) for provider in models}
        for provider, model in models.items():
            status, saved, _ = self.call("/api/essay/ai-account-save", "POST", {
                "provider_id": provider, "key": raw_keys[provider], "model": model, "enabled": True,
            }, cookie=teacher["cookie"])
            self.assertEqual(status, 200, saved)
            self.assertEqual(saved["provider_id"], provider)
            status, test_result, _ = self.call(
                f"/api/essay/ai-provider-test?provider_id={provider}", cookie=teacher["cookie"])
            self.assertEqual(status, 200, test_result)
            self.assertTrue(test_result["available"])

        status, settings, _ = self.call("/api/essay/ai-settings", cookie=teacher["cookie"])
        self.assertEqual(status, 200, settings)
        self.assertEqual(settings["provider_id"], "gemini")
        self.assertEqual({row["provider_id"] for row in settings["providers"]}, set(models))
        self.assertTrue(all(row["has_key"] for row in settings["providers"]))
        encoded_settings = json.dumps(settings)
        for key in raw_keys.values():
            self.assertNotIn(key, encoded_settings)

        admin = IdentityService(self.settings)
        stored = admin.db.collection("teacherAIAccounts").document(teacher["id"]).get().to_dict()
        serialized = json.dumps(stored, default=str)
        for key in raw_keys.values():
            self.assertNotIn(key, serialized)
        self.assertEqual(set(stored["provider_keys"]), set(models))
        self.assertNotEqual(stored["provider_keys"]["openai"]["encrypted_key"],
                            stored["provider_keys"]["anthropic"]["encrypted_key"])

    def test_local_evidence_search_and_revocation(self):
        t1 = self.register_teacher("ev-t1")
        c1 = self.create_class(t1, "근거 학급")

        # 1. Register local exemplar evidence
        ev_payload = {
            "source_type": "exemplar",
            "title": "증발 현상 모범 답변",
            "content": "물이 가열되거나 햇빛을 받으면 수증기로 상태변화하여 공기 중으로 흩어집니다.",
            "class_id": c1["id"],
            "is_shared": True,
        }
        status, reg, _ = self.call("/api/essay/evidence-register", "POST", ev_payload, cookie=t1["cookie"])
        self.assertEqual(status, 200, reg)
        eid = reg["evidence_id"]

        # 2. Search local evidence
        status, s_res, _ = self.call(f"/api/essay/evidence-search?query=수증기&class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200, s_res)
        self.assertTrue(s_res["has_evidence"])
        self.assertTrue(any(r["source_id"] == eid for r in s_res["results"]))

        # 3. Revoke evidence
        status, rev, _ = self.call("/api/essay/evidence-revoke", "POST", {"evidence_id": eid}, cookie=t1["cookie"])
        self.assertEqual(status, 200, rev)

        # 4. Search after revoke returns no revoked items
        status, s_res2, _ = self.call(f"/api/essay/evidence-search?query=수증기&class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200, s_res2)
        self.assertFalse(any(r["source_id"] == eid for r in s_res2["results"]))

    def test_growth_portfolio_and_school_record_draft(self):
        t1 = self.register_teacher("port-t1")
        c1 = self.create_class(t1, "포트폴리오 학급")
        s1 = self.create_student(t1, c1["id"], "포트폴리오 학생 1")
        s2 = self.create_student(t1, c1["id"], "포트폴리오 학생 2")
        prob_id = self.create_problem(t1, "포트폴리오 문제")
        status, asgn, _ = self.call("/api/essay/assignment", "POST", {"class_id": c1["id"], "problem_id": prob_id}, cookie=t1["cookie"])
        self.assertEqual(status, 200)
        aid = asgn["id"]

        # Student submits answer
        ans_payload = {"assignment_id": aid, "body": "햇빛을 받아 물이 증발하여 사라졌습니다.", "expected_version": 0, "submit": True}
        status, ans, _ = self.call("/api/essay/answer", "POST", ans_payload, cookie=s1["cookie"])
        self.assertEqual(status, 200)

        # Teacher adds public and private observations
        status, _, _ = self.call("/api/essay/observation-create", "POST",
                                 {"class_id": c1["id"], "student_id": s1["id"], "note_text": "공개 관찰: 탐구 태도가 우수함", "is_public": True},
                                 cookie=t1["cookie"])
        self.assertEqual(status, 200)
        status, _, _ = self.call("/api/essay/observation-create", "POST",
                                 {"class_id": c1["id"], "student_id": s1["id"], "note_text": "비공개 관찰: 개별 지도 필요", "is_public": False},
                                 cookie=t1["cookie"])
        self.assertEqual(status, 200)

        # Student lists observations: private note must NOT be leaked
        status, s_obs, _ = self.call(f"/api/essay/observations?class_id={c1['id']}", cookie=s1["cookie"])
        self.assertEqual(status, 200, s_obs)
        self.assertEqual(len(s_obs), 1)
        self.assertIn("공개 관찰", s_obs[0]["note_text"])

        # Growth portfolio generation: unassessed answer version is '미평가', never 0
        status, port, _ = self.call(f"/api/essay/portfolio?class_id={c1['id']}&student_id={s1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200, port)
        self.assertEqual(port["student_id"], s1["id"])
        self.assertGreaterEqual(len(port["version_trajectories"]), 1)
        self.assertEqual(port["version_trajectories"][0]["evaluation"]["status"], "미평가")

        # Other student cannot view student 1's portfolio
        status, _, _ = self.call(f"/api/essay/portfolio?class_id={c1['id']}&student_id={s1['id']}", cookie=s2["cookie"])
        self.assertEqual(status, 403)

        # School record draft generation
        status, draft, _ = self.call(f"/api/essay/school-record-draft?class_id={c1['id']}&student_id={s1['id']}&subject=과학", cookie=t1["cookie"])
        self.assertEqual(status, 200, draft)
        self.assertIn("status", draft)
        self.assertIn("official_standard", draft)

        # Save school record draft with dogmatic phrase returns warning
        save_req = {
            "class_id": c1["id"], "student_id": s1["id"], "subject": "과학",
            "draft_text": "물이 증발하는 과정을 완벽히 이해하고 성실히 참여함.",
            "is_approved": False,
        }
        status, saved_rec, _ = self.call("/api/essay/school-record-save", "POST", save_req, cookie=t1["cookie"])
        self.assertEqual(status, 200, saved_rec)
        self.assertGreaterEqual(len(saved_rec["guideline_warnings"]), 1)
        self.assertEqual(saved_rec["approval_status"], "draft")

    def test_csv_exports_formula_injection_defense_and_encoding(self):
        t1 = self.register_teacher("csv-t1")
        c1 = self.create_class(t1, "CSV 학급")
        s1 = self.create_student(t1, c1["id"], "=MALICIOUS()", number="+10")

        # 1. Preview education office CSV
        status, prev, _ = self.call(f"/api/essay/education-office-csv-preview?class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200, prev)
        self.assertEqual(prev["adapter_status"], "unsupported_prototype")

        # 2. Download education office CSV
        status, body, _ = self.call(f"/api/essay/education-office-csv-download?class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200)
        self.assertTrue(body.startswith(b'\xef\xbb\xbf'), "CSV must start with UTF-8-SIG BOM")
        text = body.decode("utf-8-sig")
        # Formula injection characters must be escaped with single quote
        self.assertIn("'=MALICIOUS()", text)
        self.assertIn("'+10", text)

        # 3. Standard assessment export CSV
        status, exp_body, _ = self.call(f"/api/essay/export?class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200)
        self.assertTrue(exp_body.startswith(b'\xef\xbb\xbf'))
        exp_text = exp_body.decode("utf-8-sig")
        self.assertIn("과제명", exp_text)
        self.assertIn("'+10", exp_text)

    def test_retention_policy_dual_approval_and_deletion(self):
        t1 = self.register_teacher("ret-t1")
        t2 = self.register_teacher("ret-t2")
        c1 = self.create_class(t1, "보존 학급")

        # 1. Default retention policy is unconfigured with None retention_days and empty scopes
        status, pol, _ = self.call(f"/api/essay/retention-policy?class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200, pol)
        self.assertEqual(pol["status"], "unconfigured")
        self.assertIsNone(pol.get("retention_days"))
        self.assertEqual(pol.get("scopes"), {})

        # 2. Policy without retention_days rejected with 400
        status, bad_save, _ = self.call("/api/essay/retention-policy-save", "POST",
                                        {"class_id": c1["id"], "approver_2": t2["id"]},
                                        cookie=t1["cookie"])
        self.assertEqual(status, 400, bad_save)
        self.assertEqual(bad_save.get("code"), "INVALID_REQUEST")

        # Teacher 1 saves policy with Teacher 2 as approver 2
        save_payload = {"class_id": c1["id"], "retention_days": 180, "approver_2": t2["id"]}
        status, s_res, _ = self.call("/api/essay/retention-policy-save", "POST", save_payload, cookie=t1["cookie"])
        self.assertEqual(status, 200, s_res)
        self.assertEqual(s_res["status"], "pending_second_approval")

        # 3. Wrong password for Teacher 2 rejected
        conf_bad = {"class_id": c1["id"], "password": "Wrong-Password-123!"}
        status, _, _ = self.call("/api/essay/retention-policy-confirm", "POST", conf_bad, cookie=t2["cookie"])
        self.assertEqual(status, 403)

        # 4. Correct password confirms policy to approved
        conf_ok = {"class_id": c1["id"], "password": t2["password"]}
        status, conf_res, _ = self.call("/api/essay/retention-policy-confirm", "POST", conf_ok, cookie=t2["cookie"])
        self.assertEqual(status, 200, conf_res)
        self.assertEqual(conf_res["status"], "approved")

        # Create student, assignment, answer, media, transcript in this class
        s1 = self.create_student(t1, c1["id"], "만료 학생")
        prob_id = self.create_problem(t1, "만료 문제")
        status, asgn, _ = self.call("/api/essay/assignment", "POST", {"class_id": c1["id"], "problem_id": prob_id}, cookie=t1["cookie"])
        self.assertEqual(status, 200, asgn)
        aid = asgn["id"]

        # Upload student media
        upload_payload = {
            "assignment_id": aid,
            "media_type": "drawing",
            "file_name": "retention_drawing.png",
            "mime_type": "image/png",
            "base64": base64.b64encode(TINY_PNG).decode(),
        }
        status, m_res, _ = self.call("/api/essay/media-upload", "POST", upload_payload, cookie=s1["cookie"])
        self.assertEqual(status, 200, m_res)
        mid = m_res["media_id"]

        # Student submits answer linking media
        ans_payload = {
            "assignment_id": aid,
            "body": "햇빛에 의해 물이 증발합니다.",
            "media_ids": [mid],
            "expected_version": 0,
            "submit": True
        }
        status, ans, _ = self.call("/api/essay/answer", "POST", ans_payload, cookie=s1["cookie"])
        self.assertEqual(status, 200, ans)
        answer_doc_id = ans.get("answer_id") or ans.get("id") or f"{aid}__{s1['id']}"

        # Save transcript
        tr_payload = {
            "assignment_id": aid,
            "media_id": mid,
            "source_type": "ocr",
            "raw_transcript": "햇빛에 의해 물이 증발합니다.",
            "edited_transcript": "햇빛에 의해 물이 증발합니다.",
            "status": "draft"
        }
        status, tr_res, _ = self.call("/api/essay/transcript-save", "POST", tr_payload, cookie=s1["cookie"])
        self.assertEqual(status, 200, tr_res)
        tid = tr_res["transcript_id"]

        # Backdate the answer version to 400 days in the past (older than 180 days retention)
        from datetime import timedelta
        expired_date = (datetime.now(timezone.utc) - timedelta(days=400)).isoformat()
        from cloud.identity import IdentityService
        admin = IdentityService(self.settings)

        # An ended live-diagnosis session and its student response/events are
        # also class records covered by the approved retention policy.
        status, old_diagnostic, _ = self.call(
            "/api/essay/diagnostic-session", "POST",
            {"action": "start", "class_id": c1["id"], "subject_code": "science",
             "subject": "과학", "prompt": "합성 보존 진단 질문"},
            cookie=t1["cookie"],
        )
        self.assertEqual(status, 200, old_diagnostic)
        old_diagnostic_id = old_diagnostic["session"]["id"]
        status, diagnostic_submission, _ = self.call(
            "/api/essay/diagnostic-submit", "POST",
            {"class_id": c1["id"], "session_id": old_diagnostic_id,
             "request_id": secrets.token_hex(16), "answer": "합성 진단 답안"},
            cookie=s1["cookie"],
        )
        self.assertEqual(status, 200, diagnostic_submission)
        diagnostic_submission_id = f"{old_diagnostic_id}__{s1['id']}"
        status, ended_diagnostic, _ = self.call(
            "/api/essay/diagnostic-session", "POST",
            {"action": "end", "class_id": c1["id"], "session_id": old_diagnostic_id},
            cookie=t1["cookie"],
        )
        self.assertEqual(status, 200, ended_diagnostic)
        old_diagnostic_ref = admin.db.collection("classroomDiagnosticSessions").document(old_diagnostic_id)
        old_diagnostic_ref.update({"ended_at": expired_date})
        old_diagnostic_event_refs = list(
            admin.db.collection("classroomDiagnosticEvents").where("session_id", "==", old_diagnostic_id).stream()
        )
        self.assertEqual(len(old_diagnostic_event_refs), 2)

        # A currently active diagnosis must never enter the expiry plan, even
        # when another ended session in the same class is expired.
        status, active_diagnostic, _ = self.call(
            "/api/essay/diagnostic-session", "POST",
            {"action": "start", "class_id": c1["id"], "subject_code": "science",
             "subject": "과학", "prompt": "현재 수업 진단"},
            cookie=t1["cookie"],
        )
        self.assertEqual(status, 200, active_diagnostic)
        active_diagnostic_id = active_diagnostic["session"]["id"]

        v_snaps = list(admin.db.collection("answerVersions").where("assignment_id", "==", aid).stream())
        self.assertEqual(len(v_snaps), 1)
        v_snaps[0].reference.update({"saved_at": expired_date})
        vid = v_snaps[0].id
        ai_job_ref = admin.db.collection("aiAuthoringJobs").document("retention-expired-ai-job")
        ai_job_ref.set({
            "id": "retention-expired-ai-job",
            "owner_id": t1["id"],
            "class_id": c1["id"],
            "status": "ready",
            "question_type": "short_answer",
            "count": 1,
            "created_at": expired_date,
            "items": [{"title": "합성 보존 만료 초안"}],
        })
        malformed_ai_job_ref = admin.db.collection("aiAuthoringJobs").document("retention-malformed-ai-job")
        malformed_ai_job_ref.set({
            "id": "retention-malformed-ai-job",
            "owner_id": t1["id"],
            "class_id": c1["id"],
            "status": "ready",
            "question_type": "short_answer",
            "count": 1,
            "created_at": "not-a-timestamp",
        })
        test_bucket = EvaluationMaterialsService(admin).bucket

        # 5. Preview deletion: detects expired version, answer, media, transcript
        status, prev, _ = self.call(f"/api/essay/retention-delete-preview?class_id={c1['id']}", cookie=t1["cookie"])
        self.assertEqual(status, 200, prev)
        self.assertTrue(prev["can_execute"])
        self.assertEqual(prev["expired_versions_count"], 1)
        self.assertEqual(prev["expired_answers_count"], 1)
        self.assertEqual(prev["expired_media_count"], 1)
        self.assertEqual(prev["expired_transcripts_count"], 1)
        self.assertEqual(prev["expired_ai_authoring_jobs_count"], 1)
        self.assertEqual(prev["expired_classroom_diagnostic_sessions_count"], 1)
        self.assertEqual(prev["expired_classroom_diagnostic_submissions_count"], 1)
        self.assertEqual(prev["expired_classroom_diagnostic_events_count"], 2)
        preview_hash = prev.get("preview_hash")
        self.assertTrue(preview_hash)

        # Missing preview_hash rejected with 400 PREVIEW_HASH_REQUIRED
        bad_exec = {
            "class_id": c1["id"],
            "dual_confirmed": True,
            "approver_2_id": t2["id"],
            "approver_2_password": t2["password"]
        }
        status, bad_res, _ = self.call("/api/essay/retention-delete-execute", "POST", bad_exec, cookie=t1["cookie"])
        self.assertEqual(status, 400, bad_res)
        self.assertEqual(bad_res.get("code"), "PREVIEW_HASH_REQUIRED")

        # Tampered preview_hash rejected with 409 PREVIEW_MISMATCH
        bad_hash_exec = dict(bad_exec, preview_hash="wrong_hash_" + secrets.token_hex(16))
        status, mismatch_res, _ = self.call("/api/essay/retention-delete-execute", "POST", bad_hash_exec, cookie=t1["cookie"])
        self.assertEqual(status, 409, mismatch_res)
        self.assertEqual(mismatch_res.get("code"), "PREVIEW_MISMATCH")

        # 6. An injected Firestore failure must be surfaced and leave source records untouched.
        exec_payload = {
            "class_id": c1["id"],
            "dual_confirmed": True,
            "preview_hash": preview_hash,
            "approver_2_id": t2["id"],
            "approver_2_password": t2["password"]
        }
        def fail_commit(_batch):
            raise RuntimeError("injected Firestore commit failure")

        with patch.object(EvaluationMaterialsService, "_commit_retention_batch", new=staticmethod(fail_commit)):
            status, failed_res, _ = self.call(
                "/api/essay/retention-delete-execute", "POST", exec_payload, cookie=t1["cookie"]
            )
        self.assertEqual(status, 503, failed_res)
        self.assertEqual(failed_res.get("code"), "FIRESTORE_COMMIT_FAILED", failed_res)
        self.assertTrue(v_snaps[0].reference.get().exists, "Firestore failure must not delete source records")
        self.assertTrue(test_bucket.blob(f"media/{mid}").exists(), "Firestore failure must not delete source media")
        aborted_logs = [
            snap.to_dict() or {}
            for snap in admin.db.collection("retentionDeletionLogs").where("class_id", "==", c1["id"]).stream()
            if (snap.to_dict() or {}).get("preview_hash") == preview_hash
        ]
        self.assertTrue(any(log.get("status") == "aborted" for log in aborted_logs), aborted_logs)

        # 7. Simulate a Storage delete that succeeds but whose response fails. The durable
        # journal must report pending, and a fresh service instance must finish recovery.
        original_delete = EvaluationMaterialsService._delete_retention_blob
        injected = {"raised": False}

        def delete_then_lose_response(service, item):
            original_delete(service, item)
            if not injected["raised"]:
                injected["raised"] = True
                raise RuntimeError("injected lost Storage response")

        with patch.object(EvaluationMaterialsService, "_delete_retention_blob", new=delete_then_lose_response):
            status, exec_res, _ = self.call(
                "/api/essay/retention-delete-execute", "POST", exec_payload, cookie=t1["cookie"]
            )
        self.assertEqual(status, 202, exec_res)
        self.assertEqual(exec_res["status"], "cleanup_pending")
        self.assertTrue(injected["raised"])
        operation_id = exec_res["operation_id"]
        operation_ref = admin.db.collection("retentionDeletionLogs").document(operation_id)
        self.assertEqual(operation_ref.get().to_dict().get("status"), "pending_storage_cleanup")
        self.assertFalse(v_snaps[0].reference.get().exists, "Firestore batch should be committed before Storage cleanup")
        self.assertFalse(ai_job_ref.get().exists, "Expired class-linked AI job should be deleted after its backup is recorded")
        self.assertTrue(malformed_ai_job_ref.get().exists, "Malformed retention timestamps must fail closed and never be purged")

        restarted_service = EvaluationMaterialsService(admin)
        recovery = restarted_service.recover_pending_retention_deletions(force=True)
        self.assertGreaterEqual(recovery["recovered"], 1, recovery)
        self.assertEqual(operation_ref.get().to_dict().get("status"), "completed")

        # Recovery is idempotent: rerunning after completion must not alter the result.
        recovery_again = restarted_service.recover_pending_retention_deletions(force=True)
        self.assertEqual(operation_ref.get().to_dict().get("status"), "completed")
        self.assertEqual(recovery_again["recovered"], 0, recovery_again)
        self.assertEqual(exec_res["deleted_versions_count"], 1)
        self.assertEqual(exec_res["deleted_answers_count"], 1)
        self.assertEqual(exec_res["deleted_media_count"], 1)
        self.assertEqual(exec_res["deleted_transcripts_count"], 1)
        self.assertEqual(exec_res["deleted_ai_authoring_jobs_count"], 1)
        self.assertTrue(exec_res["preserved_snapshots"])
        self.assertTrue(exec_res["preserved_backups"])

        # Verify pre-deletion backup in Cloud Storage
        pre_backup = exec_res["pre_deletion_backup"]
        self.assertTrue(pre_backup)
        self.tracked_blobs.append(pre_backup)

        if self.settings.mode == "emulator":
            from google.auth.credentials import AnonymousCredentials
            from google.cloud import storage as gcs
            gcs_client = gcs.Client(project=self.settings.project_id, credentials=AnonymousCredentials())
            bucket = gcs_client.bucket(f"{self.settings.project_id}.appspot.com")
        else:
            from firebase_admin import storage
            bucket = storage.bucket(f"{self.settings.project_id}.appspot.com", app=admin.app)

        backup_blob = bucket.blob(pre_backup)
        self.assertTrue(backup_blob.exists(), "Pre-deletion backup must be written to Cloud Storage")
        backup_blob.reload()
        self.assertTrue(backup_blob.generation, "Backup upload must have a concrete object generation")
        backup_bytes = backup_blob.download_as_bytes()
        backup_data = json.loads(backup_bytes.decode("utf-8"))
        self.assertIn("versions", backup_data)
        self.assertIn("answers", backup_data)
        self.assertIn("media", backup_data)
        self.assertIn("transcripts", backup_data)
        self.assertEqual(len(backup_data["ai_authoring_jobs"]), 1)
        self.assertEqual(len(backup_data["classroom_diagnostics"]["classroomDiagnosticSessions"]), 1)
        self.assertEqual(len(backup_data["classroom_diagnostics"]["classroomDiagnosticSubmissions"]), 1)
        self.assertEqual(len(backup_data["classroom_diagnostics"]["classroomDiagnosticEvents"]), 2)
        backed_up_event = backup_data["classroom_diagnostics"]["classroomDiagnosticEvents"][0]
        self.assertIsInstance(backed_up_event["id"], int, "Backup must preserve the event sequence field")
        self.assertIn(backed_up_event["document_id"], {event.id for event in old_diagnostic_event_refs})
        self.assertEqual(len(backup_data["media"]), 1)
        restored_media_bytes = base64.b64decode(backup_data["media"][0]["bytes_b64"])
        self.assertEqual(restored_media_bytes, TINY_PNG, "Pre-deletion backup must preserve complete media bytes for recovery")

        # Verify cascading deletion in Firestore
        self.assertFalse(v_snaps[0].reference.get().exists, "Expired answerVersion must be deleted")
        self.assertFalse(admin.db.collection("answers").document(answer_doc_id).get().exists, "Orphaned answer must be deleted")
        self.assertFalse(admin.db.collection("answerMedia").document(mid).get().exists, "Orphaned answerMedia document must be deleted")
        self.assertFalse(admin.db.collection("answerTranscripts").document(tid).get().exists, "Orphaned transcript must be deleted")
        self.assertFalse(bucket.blob(f"media/{mid}").exists(), "Orphaned media blob in Cloud Storage must be deleted")
        self.assertFalse(old_diagnostic_ref.get().exists, "Expired ended diagnosis session must be deleted")
        self.assertFalse(
            admin.db.collection("classroomDiagnosticSubmissions").document(diagnostic_submission_id).get().exists,
            "Expired diagnosis response must be deleted with its session",
        )
        self.assertTrue(
            all(not event.reference.get().exists for event in old_diagnostic_event_refs),
            "Expired diagnosis events must be deleted with their session",
        )
        self.assertTrue(
            admin.db.collection("classroomDiagnosticSessions").document(active_diagnostic_id).get().exists,
            "Active diagnosis session must not be deleted by retention cleanup",
        )
        pointer = admin.db.collection("classroomDiagnosticClassState").document(c1["id"]).get().to_dict()
        self.assertEqual(pointer.get("active_session_id"), active_diagnostic_id)
