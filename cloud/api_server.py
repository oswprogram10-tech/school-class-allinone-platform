"""Cloud Run server for the staged, scope-checked Firestore data APIs."""
import argparse
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from http.cookies import SimpleCookie
from pathlib import Path
import threading
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .config import Settings
from .identity import IdentityError


def handler_for(settings, static_root=None, identity_service=None, inquiry_service_override=None):
    if static_root is not None and settings.mode != "emulator":
        raise ValueError("Static preview files may only be served in emulator mode")
    root = Path(static_root).resolve() if static_root is not None else None
    if root is not None:
        marker = root.parent / "build-manifest.json"
        if root.name != "hosting" or not marker.is_file():
            raise ValueError("Preview requires an allowlisted Hosting build")
        metadata = json.loads(marker.read_text(encoding="utf-8"))
        if metadata.get("generated_by") != "think-grow-firebase-prepare-v1":
            raise ValueError("Preview requires an allowlisted Hosting build")

    identity_lock = threading.RLock()
    account_setup_service = None
    learning_service = None
    backup_service_instance = None
    engine_service_instance = None
    teacher_tools_service = None
    classroom_data_service = None
    assessment_data_service = None
    curriculum_data_service = None
    evaluation_materials_service = None

    def identity():
        nonlocal identity_service
        if identity_service is None:
            with identity_lock:
                if identity_service is None:
                    from .identity import IdentityService
                    identity_service = IdentityService(settings)
        return identity_service

    def account_setup():
        nonlocal account_setup_service
        if account_setup_service is None:
            with identity_lock:
                if account_setup_service is None:
                    from .account_setup import AccountSetupService
                    account_setup_service = AccountSetupService(identity(), evaluation_materials)
        return account_setup_service

    def teacher_tools():
        nonlocal teacher_tools_service
        if teacher_tools_service is None:
            from .teacher_tools import TeacherToolsService
            teacher_tools_service = TeacherToolsService(identity())
        return teacher_tools_service

    def learning():
        nonlocal learning_service
        with identity_lock:
            if learning_service is None:
                from .learning_extensions import LearningExtensionsService
                learning_service = LearningExtensionsService(identity(), assessment_data(), evaluation_materials(),
                                                              curriculum_data(), classroom_data())
        return learning_service

    def backups():
        nonlocal backup_service_instance
        with identity_lock:
            if backup_service_instance is None:
                from .backup_service import BackupService
                backup_service_instance = BackupService(identity(), evaluation_materials())
        return backup_service_instance

    def engines():
        nonlocal engine_service_instance
        with identity_lock:
            if engine_service_instance is None:
                from .engine_bridge import EngineBridge
                materials = None
                try:
                    materials = evaluation_materials()
                except Exception:
                    materials = None
                engine_service_instance = EngineBridge(identity(), game_service(), materials)
        return engine_service_instance

    def classroom_data():
        nonlocal classroom_data_service
        if classroom_data_service is None:
            with identity_lock:
                if classroom_data_service is None:
                    from .classroom_data import ClassroomDataService
                    classroom_data_service = ClassroomDataService(identity())
        return classroom_data_service

    def assessment_data():
        nonlocal assessment_data_service
        if assessment_data_service is None:
            with identity_lock:
                if assessment_data_service is None:
                    from .assessment_data import AssessmentDataService
                    assessment_data_service = AssessmentDataService(identity())
        return assessment_data_service

    def curriculum_data():
        nonlocal curriculum_data_service
        if curriculum_data_service is None:
            with identity_lock:
                if curriculum_data_service is None:
                    from .curriculum_data import CurriculumDataService
                    curriculum_data_service = CurriculumDataService(identity())
        return curriculum_data_service

    def evaluation_materials():
        nonlocal evaluation_materials_service
        if evaluation_materials_service is None:
            with identity_lock:
                if evaluation_materials_service is None:
                    from .evaluation_materials import EvaluationMaterialsService
                    evaluation_materials_service = EvaluationMaterialsService(identity(), assessment_data())
        # A prior process may have stopped after committing Firestore but before
        # deleting Storage blobs. Retry durable cleanup jobs before serving this API.
        evaluation_materials_service.recover_pending_retention_deletions()
        return evaluation_materials_service

    vote_service_instance = None
    game_service_instance = None
    inquiry_service_instance = inquiry_service_override

    def vote_service():
        nonlocal vote_service_instance
        if vote_service_instance is None:
            with identity_lock:
                if vote_service_instance is None:
                    from .vote_service import VoteService
                    vote_service_instance = VoteService(identity())
        return vote_service_instance

    def game_service():
        nonlocal game_service_instance
        if game_service_instance is None:
            with identity_lock:
                if game_service_instance is None:
                    from .game_service import GameService
                    game_service_instance = GameService(identity())
        return game_service_instance

    def inquiry_service():
        nonlocal inquiry_service_instance
        if inquiry_service_instance is None:
            with identity_lock:
                if inquiry_service_instance is None:
                    from .inquiry_service import CloudInquiryService
                    inquiry_service_instance = CloudInquiryService(identity(), assessment_data())
        return inquiry_service_instance

    class Handler(BaseHTTPRequestHandler):
        server_version = "ThinkGrow"
        sys_version = ""

        def log_message(self, *args):
            # Never log raw URLs, tokens, POST bodies or student identifiers.
            pass

        def reply(self, status, body, content_type="application/json; charset=utf-8", headers=()):
            custom_map = {name.lower(): (name, value) for name, value in headers}
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            if "cache-control" in custom_map:
                self.send_header(*custom_map["cache-control"])
            else:
                self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            if "content-security-policy" in custom_map:
                self.send_header(*custom_map["content-security-policy"])
            elif unquote(urlsplit(self.path).path).startswith("/play/"):
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Content-Security-Policy", "sandbox allow-scripts allow-forms; default-src 'self' 'unsafe-inline' data: blob:; connect-src 'self'; frame-ancestors 'self'")
            else:
                self.send_header("Content-Security-Policy", "frame-ancestors 'self'; object-src 'none'; base-uri 'self'")
            for name, value in headers:
                if name.lower() not in {"cache-control", "content-security-policy"}:
                    self.send_header(name, value)
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            if self.command != "HEAD":
                self.wfile.write(body)

        def send_json(self, status, value, headers=()):
            def _default(obj):
                if hasattr(obj, "isoformat"):
                    return obj.isoformat()
                raise TypeError(f"Object of type {obj.__class__.__name__} is not JSON serializable")
            self.reply(status, (json.dumps(value, ensure_ascii=False, default=_default) + "\n").encode("utf-8"), headers=headers)

        def read_json(self, max_bytes=16 * 1024):
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self.send_json(400, {"error": "요청 형식을 확인해 주세요.", "code": "INVALID_REQUEST"})
                return None
            if length < 0 or length > max_bytes or self.headers.get("Transfer-Encoding"):
                self.send_json(413, {"error": "요청 크기가 허용 범위를 넘었습니다.", "code": "REQUEST_TOO_LARGE"})
                return None
            if "application/json" not in self.headers.get("Content-Type", "").lower():
                self.send_json(415, {"error": "JSON 요청만 허용됩니다.", "code": "JSON_REQUIRED"})
                return None
            try:
                body = json.loads(self.rfile.read(length) if length else b"{}")
            except (ValueError, UnicodeDecodeError):
                self.send_json(400, {"error": "요청 형식을 확인해 주세요.", "code": "INVALID_REQUEST"})
                return None
            if not isinstance(body, dict):
                self.send_json(400, {"error": "요청 형식을 확인해 주세요.", "code": "INVALID_REQUEST"})
                return None
            return body

        def cookie_value(self):
            cookie = SimpleCookie()
            try:
                cookie.load(self.headers.get("Cookie", ""))
                return cookie["__session"].value if "__session" in cookie else ""
            except Exception:
                return ""

        def identity_route(self, path):
            if path == "/api/essay/session" and self.command in {"GET", "HEAD"}:
                try:
                    self.send_json(200, identity().session(self.cookie_value()))
                except Exception as error:
                    self.identity_error(error)
                return True
            identity_posts = {"/api/essay/register", "/api/essay/login", "/api/essay/recover",
                              "/api/essay/lesson-login", "/api/essay/logout", "/api/essay/account"}
            if self.command != "POST" or path not in identity_posts:
                return False
            if self.headers.get("Origin", "") != settings.public_origin:
                self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                return True
            payload = self.read_json()
            if payload is None:
                return True
            if path == "/api/essay/logout":
                cookie = identity().cookie_header("", settings.mode == "cloud")
                self.send_json(200, {}, (("Set-Cookie", cookie),))
                return True
            try:
                if (path == "/api/essay/login" and settings.student_qr_login_required
                        and "@" not in str(payload.get("login", ""))):
                    from .identity import IdentityError
                    raise IdentityError("학생은 선생님이 발급한 QR 입장 카드에서 학생 ID와 접속 코드로 로그인해 주세요.",
                                        403, "STUDENT_QR_REQUIRED")
                service = identity()
                if path == "/api/essay/register":
                    self.send_json(201, service.register_teacher(payload))
                elif path == "/api/essay/login":
                    user, session = service.login(payload, self.client_address[0])
                    cookie = service.cookie_header(session, settings.mode == "cloud")
                    self.send_json(200, user, (("Set-Cookie", cookie),))
                elif path == "/api/essay/recover":
                    self.send_json(200, service.recover_teacher(payload))
                elif path == "/api/essay/account":
                    actor = service.session(self.cookie_value())
                    result = service.update_account(actor, payload)
                    cookie = (("Set-Cookie", service.cookie_header("", settings.mode == "cloud")),) if result.get("logged_out") else ()
                    self.send_json(200, result, cookie)
                elif path == "/api/essay/lesson-login":
                    user, session = service.lesson_login(payload, self.client_address[0])
                    cookie = service.cookie_header(session, settings.mode == "cloud")
                    self.send_json(200, user, (("Set-Cookie", cookie),))
                return True
            except Exception as error:
                self.identity_error(error)
                return True

        def identity_error(self, error):
            status = getattr(error, "status", 503)
            code = getattr(error, "code", "IDENTITY_UNAVAILABLE")
            message = str(error) if hasattr(error, "status") else "인증 서비스를 사용할 수 없습니다. 설정을 확인해 주세요."
            self.send_json(status, {"error": message, "code": code})

        def account_setup_route(self, path):
            reads = {"/api/essay/teacher-setup", "/api/essay/policy"}
            writes = {"/api/essay/teacher-setup-save", "/api/essay/login-measurement", "/api/essay/policy-save"}
            if not ((self.command in {"GET", "HEAD"} and path in reads)
                    or (self.command == "POST" and path in writes)):
                return False
            try:
                payload = {}
                if self.command == "POST":
                    if self.headers.get("Origin", "") != settings.public_origin:
                        self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                        return True
                    payload = self.read_json(64 * 1024)
                    if payload is None:
                        return True
                actor = identity().session(self.cookie_value())
                svc = account_setup()
                if path == "/api/essay/teacher-setup":
                    result = svc.get(actor)
                elif path == "/api/essay/teacher-setup-save":
                    result = svc.save(actor, payload)
                elif path == "/api/essay/login-measurement":
                    result = svc.measurement(actor, payload)
                elif path == "/api/essay/policy":
                    result = svc.policy_notice(actor)
                else:
                    current = svc.get(actor)
                    result = svc.save(actor, {"revision": current["revision"], "complete": current["completed"],
                        "document": current["document"], "policy": payload.get("document", {}),
                        "cloud_approvals": current["cloud_approvals"]})["policy"]
                self.send_json(200, result)
            except Exception as error:
                self.identity_error(error)
            return True

        def teacher_tools_route(self, path):
            action = path.removeprefix("/api/essay/")
            reads = {"drafts", "library", "archived-problems"}
            writes = {"problem-draft", "library-save", "problem-archive"}
            if not ((self.command == "GET" and action in reads) or (self.command == "POST" and action in writes)):
                return False
            try:
                actor = identity().session(self.cookie_value())
                if self.command == "POST":
                    if self.headers.get("Origin", "") != settings.public_origin:
                        self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                        return True
                    payload = self.read_json(256 * 1024)
                    if payload is None:
                        return True
                    result = teacher_tools().write(actor, action, payload)
                else:
                    result = teacher_tools().read(actor, action, parse_qs(urlsplit(self.path).query))
                self.send_json(200, result)
            except Exception as error:
                self.identity_error(error)
            return True

        def classroom_route(self, path):
            reads = {"/api/essay/classes", "/api/essay/students"}
            writes = {"/api/essay/class", "/api/essay/student"}
            if (self.command == "GET" and path not in reads) or (self.command == "POST" and path not in writes):
                return False
            if self.command not in {"GET", "POST"}:
                return False
            try:
                payload = {}
                if self.command == "POST":
                    if self.headers.get("Origin", "") != settings.public_origin:
                        self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                        return True
                    payload = self.read_json()
                    if payload is None:
                        return True
                service = identity()
                actor = service.session(self.cookie_value())
                data = classroom_data()
                if path == "/api/essay/classes":
                    result = data.list_classes(actor)
                elif path == "/api/essay/students":
                    query = parse_qs(urlsplit(self.path).query)
                    result = data.list_students(actor, query.get("class_id", [""])[0])
                elif path == "/api/essay/class":
                    result = data.create_class(actor, payload)
                else:
                    result = data.save_student(actor, payload)
                self.send_json(200, result)
            except Exception as error:
                self.identity_error(error)
            return True

        def extension_route(self, path):
            if not path.startswith("/api/essay/"):
                return False
            from .learning_extensions import READ_ACTIONS, WRITE_ACTIONS
            action = path.removeprefix("/api/essay/")
            read = self.command in {"GET", "HEAD"} and action in READ_ACTIONS
            write = self.command == "POST" and action in WRITE_ACTIONS
            if not (read or write):
                return False
            try:
                actor = identity().session(self.cookie_value())
                if write:
                    if self.headers.get("Origin", "") != settings.public_origin:
                        self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                        return True
                    # A near-cap 8 MiB recording expands to roughly 10.7 MiB as base64, so the
                    # JSON envelope must allow the encoded payload plus bounded metadata/text
                    # overhead. The decoded media is still capped at 8 MiB during validation.
                    payload = self.read_json(12 * 1024 * 1024 if action == "voice-feedback-save" else 512 * 1024)
                    if payload is None:
                        return True
                    result = learning().write(actor, action, payload)
                else:
                    result = learning().read(actor, action, parse_qs(urlsplit(self.path).query))
                self.send_json(200, result)
            except Exception as error:
                self.identity_error(error)
            return True

        def backup_route(self, path):
            reads = {"/api/essay/backup-policy": "get_policy", "/api/essay/backup-runs": "list_backups"}
            writes = {"/api/essay/backup-policy-save": "save_policy", "/api/essay/backup-create": "create_backup",
                      "/api/essay/backup-preview": "restore_preview", "/api/essay/backup-rehearse": "rehearse_restore"}
            if not ((self.command in {"GET", "HEAD"} and path in reads) or (self.command == "POST" and path in writes)):
                return False
            try:
                actor = identity().session(self.cookie_value())
                if self.command == "POST":
                    if self.headers.get("Origin", "") != settings.public_origin:
                        self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                        return True
                    payload = self.read_json(64 * 1024)
                    if payload is None:
                        return True
                    result = getattr(backups(), writes[path])(actor, payload)
                else:
                    result = getattr(backups(), reads[path])(actor)
                self.send_json(202 if isinstance(result, dict) and result.get("status") == "running" else 200, result)
            except Exception as error:
                self.identity_error(error)
            return True

        def assessment_route(self, path):
            reads = {
                "/api/essay/problems",
                "/api/essay/assignments",
                "/api/essay/detail",
                "/api/essay/submissions",
                "/api/essay/history",
                "/api/essay/revision-history",
            }
            writes = {
                "/api/essay/problem",
                "/api/essay/assignment",
                "/api/essay/bundle",
                "/api/essay/answer",
                "/api/essay/proxy-answer",
                "/api/essay/grade",
                "/api/essay/publish",
                "/api/essay/assignment-state",
                "/api/essay/exception",
                "/api/essay/retake",
                "/api/essay/revision-guidance",
                "/api/essay/revision-submit",
                "/api/essay/self-reflection",
            }
            if (self.command == "GET" and path not in reads) or (self.command == "POST" and path not in writes):
                return False
            if self.command not in {"GET", "POST"}:
                return False
            try:
                payload = {}
                if self.command == "POST":
                    if self.headers.get("Origin", "") != settings.public_origin:
                        self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                        return True
                    payload = self.read_json(max_bytes=256 * 1024)
                    if payload is None:
                        return True
                actor = identity().session(self.cookie_value())
                data = assessment_data()
                if self.command == "GET":
                    query = parse_qs(urlsplit(self.path).query)
                    if path == "/api/essay/problems":
                        result = data.list_problems(actor)
                    elif path == "/api/essay/assignments":
                        result = data.list_assignments(actor)
                    elif path == "/api/essay/detail":
                        result = data.get_assignment_detail(actor, query.get("assignment_id", [""])[0])
                    elif path == "/api/essay/submissions":
                        result = data.submissions(actor, query.get("assignment_id", [""])[0])
                    elif path == "/api/essay/history":
                        result = data.history(actor, query.get("assignment_id", [""])[0], query.get("student_id", [""])[0])
                    elif path == "/api/essay/revision-history":
                        result = data.revision_history(actor, query.get("assignment_id", [""])[0], query.get("student_id", [""])[0])
                    else:
                        return False
                else:
                    if path == "/api/essay/problem":
                        result = data.save_problem(actor, payload)
                    elif path == "/api/essay/assignment":
                        result = data.create_assignment(actor, payload)
                    elif path == "/api/essay/bundle":
                        result = data.create_bundle(actor, payload)
                    elif path == "/api/essay/answer":
                        result = data.save_answer(actor, payload)
                    elif path == "/api/essay/proxy-answer":
                        result = data.submit_proxy_answer(actor, payload)
                    elif path == "/api/essay/grade":
                        result = data.grade(actor, payload)
                    elif path == "/api/essay/publish":
                        result = data.publish(actor, payload)
                    elif path == "/api/essay/assignment-state":
                        result = data.assignment_state(actor, payload)
                    elif path == "/api/essay/exception":
                        result = data.exception(actor, payload)
                    elif path == "/api/essay/retake":
                        result = data.retake(actor, payload)
                    elif path == "/api/essay/revision-guidance":
                        result = data.save_revision_guidance(actor, payload)
                    elif path == "/api/essay/revision-submit":
                        result = data.submit_revision(actor, payload)
                    elif path == "/api/essay/self-reflection":
                        result = data.submit_self_reflection(actor, payload)
                    else:
                        return False
                self.send_json(200, result)
            except Exception as error:
                self.identity_error(error)
            return True

        def curriculum_route(self, path):
            reads = {"/api/essay/curriculum"}
            writes = {
                "/api/essay/curriculum-preview",
                "/api/essay/curriculum-import",
                "/api/essay/curriculum-archive",
            }
            if (self.command == "GET" and path not in reads) or (self.command == "POST" and path not in writes):
                return False
            if self.command not in {"GET", "POST"}:
                return False
            try:
                payload = {}
                if self.command == "POST":
                    if self.headers.get("Origin", "") != settings.public_origin:
                        self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                        return True
                    max_bytes = 256 * 1024 if path in {"/api/essay/curriculum-preview", "/api/essay/curriculum-import"} else 16 * 1024
                    payload = self.read_json(max_bytes=max_bytes)
                    if payload is None:
                        return True
                actor = identity().session(self.cookie_value())
                data = curriculum_data()
                if path == "/api/essay/curriculum":
                    query = parse_qs(urlsplit(self.path).query)
                    result = data.curriculum_search(
                        actor,
                        query=query.get("query", [""])[0],
                        subject=query.get("subject", [""])[0],
                        grade_band=query.get("grade_band", [""])[0],
                        release_id=query.get("release_id", [""])[0],
                        offset=query.get("offset", ["0"])[0],
                        selected=query.get("selected", [""])[0],
                    )
                elif path == "/api/essay/curriculum-preview":
                    result = data.curriculum_preview(actor, payload)
                elif path == "/api/essay/curriculum-import":
                    result = data.curriculum_import(actor, payload)
                elif path == "/api/essay/curriculum-archive":
                    result = data.curriculum_archive(actor, payload)
                else:
                    return False
                self.send_json(200, result)
            except Exception as error:
                self.identity_error(error)
            return True

        def evaluation_materials_route(self, path):
            reads = {
                "/api/essay/attachment",
                "/api/essay/media-download",
                "/api/essay/media-integrity",
                "/api/essay/ocr-available",
                "/api/essay/transcripts",
                "/api/essay/ai-settings",
                "/api/essay/ai-providers",
                "/api/essay/ai-provider-test",
                "/api/essay/ai-cost-observability",
                "/api/essay/ai-proposals",
                "/api/essay/evidence-search",
                "/api/essay/processing-permissions",
                "/api/essay/observations",
                "/api/essay/portfolio",
                "/api/essay/school-record-draft",
                "/api/essay/education-office-csv-preview",
                "/api/essay/education-office-csv-download",
                "/api/essay/export",
                "/api/essay/retention-policy",
                "/api/essay/retention-delete-preview",
            }
            writes = {
                "/api/essay/attachment-add",
                "/api/essay/media-upload",
                "/api/essay/ocr-recognize",
                "/api/essay/transcript-save",
                "/api/essay/ai-account-save",
                "/api/essay/ai-deliberation-preview",
                "/api/essay/ai-deliberation-confirm",
                "/api/essay/ai-batch-propose",
                "/api/essay/ai-preview",
                "/api/essay/ai-propose",
                "/api/essay/ai-review",
                "/api/essay/evidence-register",
                "/api/essay/evidence-revoke",
                "/api/essay/processing-save",
                "/api/essay/observation-create",
                "/api/essay/portfolio-save",
                "/api/essay/school-record-save",
                "/api/essay/retention-policy-save",
                "/api/essay/retention-policy-confirm",
                "/api/essay/retention-delete-execute",
            }
            if (self.command == "GET" and path not in reads) or (self.command == "POST" and path not in writes):
                return False
            if self.command not in {"GET", "POST"}:
                return False
            try:
                payload = {}
                if self.command == "POST":
                    if self.headers.get("Origin", "") != settings.public_origin:
                        self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                        return True
                    if path == "/api/essay/attachment-add":
                        max_bytes = 4 * 1024 * 1024
                    elif path == "/api/essay/media-upload":
                        max_bytes = 8 * 1024 * 1024
                    else:
                        max_bytes = 256 * 1024
                    payload = self.read_json(max_bytes=max_bytes)
                    if payload is None:
                        return True

                actor = identity().session(self.cookie_value())
                svc = evaluation_materials()

                if self.command == "GET":
                    query = parse_qs(urlsplit(self.path).query)
                    if path == "/api/essay/attachment":
                        data = svc.attachment(actor, query.get("id", [""])[0], query.get("assignment_id", [None])[0])
                        mime = data["mime"]
                        disposition = "inline" if mime in {"image/png", "image/jpeg"} else "attachment"
                        headers = (
                            ("Content-Disposition", f"{disposition}; filename*=UTF-8''{quote(data['name'])}"),
                            ("Cache-Control", "private, no-store"),
                        )
                        self.reply(200, data["content"], mime, headers=headers)
                        return True
                    elif path == "/api/essay/media-download":
                        data = svc.get_answer_media(actor, query.get("id", [""])[0], query.get("assignment_id", [None])[0])
                        mime = data["mime"]
                        safe_raster = {"image/png", "image/jpeg", "image/webp"}
                        safe_audio = {"audio/webm", "audio/wav", "audio/ogg", "audio/mp4", "audio/mpeg", "audio/x-wav", "video/webm"}
                        disposition = "inline" if (mime in safe_raster or mime in safe_audio) else "attachment"
                        headers = (
                            ("Content-Disposition", f"{disposition}; filename*=UTF-8''{quote(data['name'])}"),
                            ("Content-Security-Policy", "default-src 'none'; sandbox"),
                            ("Cache-Control", "private, no-store"),
                        )
                        self.reply(200, data["content"], mime, headers=headers)
                        return True
                    elif path == "/api/essay/education-office-csv-download":
                        csv_str = svc.export_education_office_csv(actor, query.get("class_id", [""])[0])
                        headers = (("Content-Disposition", 'attachment; filename="education-office-prototype.csv"'),)
                        self.reply(200, csv_str.encode("utf-8-sig"), "text/csv; charset=utf-8", headers=headers)
                        return True
                    elif path == "/api/essay/export":
                        csv_str = svc.export_csv(actor, query.get("class_id", [""])[0])
                        headers = (("Content-Disposition", 'attachment; filename="essay-assessments.csv"'),)
                        self.reply(200, csv_str.encode("utf-8-sig"), "text/csv; charset=utf-8", headers=headers)
                        return True
                    elif path == "/api/essay/media-integrity":
                        result = svc.verify_media_integrity(actor, query.get("class_id", [None])[0])
                    elif path == "/api/essay/ocr-available":
                        result = svc.ocr_available()
                    elif path == "/api/essay/transcripts":
                        result = svc.list_transcripts(actor, query.get("assignment_id", [""])[0], query.get("student_id", [None])[0])
                    elif path == "/api/essay/ai-settings":
                        result = svc.ai_settings(actor)
                    elif path == "/api/essay/ai-providers":
                        result = svc.ai_providers_list(actor)
                    elif path == "/api/essay/ai-provider-test":
                        result = svc.ai_provider_test_connection(actor, query.get("provider_id", ["openai"])[0])
                    elif path == "/api/essay/ai-cost-observability":
                        result = svc.get_ai_cost_observability(actor, query.get("class_id", [None])[0])
                    elif path == "/api/essay/ai-proposals":
                        result = svc.ai_list(actor, query.get("assignment_id", [""])[0])
                    elif path == "/api/essay/evidence-search":
                        result = svc.search_local_evidence(actor, {"query": query.get("query", [""])[0], "class_id": query.get("class_id", [None])[0], "subject": query.get("subject", [None])[0]})
                    elif path == "/api/essay/processing-permissions":
                        result = svc.processing_permissions(actor, query.get("class_id", [""])[0])
                    elif path == "/api/essay/observations":
                        result = svc.list_observations(actor, query.get("class_id", [""])[0], query.get("student_id", [None])[0])
                    elif path == "/api/essay/portfolio":
                        result = svc.generate_growth_portfolio(actor, query.get("class_id", [""])[0], query.get("student_id", [None])[0] or actor.get("id"))
                    elif path == "/api/essay/school-record-draft":
                        result = svc.generate_school_record_draft(actor, query.get("class_id", [""])[0], query.get("student_id", [""])[0], query.get("subject", ["과학"])[0])
                    elif path == "/api/essay/education-office-csv-preview":
                        result = svc.preview_education_office_csv(actor, query.get("class_id", [""])[0])
                    elif path == "/api/essay/retention-policy":
                        result = svc.get_retention_policy(actor, query.get("class_id", [""])[0])
                    elif path == "/api/essay/retention-delete-preview":
                        result = svc.preview_retention_deletion(actor, query.get("class_id", [""])[0])
                    else:
                        return False
                else:
                    if path == "/api/essay/attachment-add":
                        result = svc.attachment_add(actor, payload)
                    elif path == "/api/essay/media-upload":
                        result = svc.upload_answer_media(actor, payload)
                    elif path == "/api/essay/ocr-recognize":
                        result = svc.perform_ocr(actor, payload)
                    elif path == "/api/essay/transcript-save":
                        result = svc.save_transcript_draft(actor, payload)
                    elif path == "/api/essay/ai-account-save":
                        result = svc.ai_account_save(actor, payload)
                    elif path == "/api/essay/ai-deliberation-preview":
                        result = svc.ai_deliberation_preview(actor, payload)
                    elif path == "/api/essay/ai-deliberation-confirm":
                        result = svc.ai_confirm_deliberation(actor, payload)
                    elif path == "/api/essay/ai-batch-propose":
                        result = svc.ai_batch_propose(actor, payload)
                    elif path == "/api/essay/ai-preview":
                        result = {k: v for k, v in svc.ai_preview(actor, payload).items() if k != "_envelope"}
                    elif path == "/api/essay/ai-propose":
                        result = svc.ai_propose(actor, payload)
                    elif path == "/api/essay/ai-review":
                        result = svc.ai_review(actor, payload)
                    elif path == "/api/essay/evidence-register":
                        result = svc.register_local_evidence(actor, payload)
                    elif path == "/api/essay/evidence-revoke":
                        result = svc.revoke_local_evidence(actor, payload.get("evidence_id"))
                    elif path == "/api/essay/processing-save":
                        result = svc.processing_save(actor, payload)
                    elif path == "/api/essay/observation-create":
                        result = svc.create_observation(actor, payload)
                    elif path == "/api/essay/portfolio-save":
                        result = svc.save_growth_portfolio(actor, payload)
                    elif path == "/api/essay/school-record-save":
                        result = svc.save_school_record_draft(actor, payload)
                    elif path == "/api/essay/retention-policy-save":
                        result = svc.save_retention_policy(actor, payload)
                    elif path == "/api/essay/retention-policy-confirm":
                        result = svc.confirm_retention_policy(actor, payload)
                    elif path == "/api/essay/retention-delete-preview":
                        result = svc.preview_retention_deletion(actor, payload.get("class_id", ""))
                    elif path == "/api/essay/retention-delete-execute":
                        result = svc.execute_retention_deletion(actor, payload)
                    else:
                        return False
                status_code = 202 if isinstance(result, dict) and result.get("status") == "cleanup_pending" else 200
                self.send_json(status_code, result)
            except Exception as error:
                self.identity_error(error)
            return True

        def vote_route(self, path):
            if not (path.startswith("/api/vote/") or path.startswith("/vote/api/")):
                return False
            norm_path = path.replace("/vote/api/", "/api/vote/")
            query = parse_qs(urlsplit(self.path).query)
            try:
                actor = None
                if self.cookie_value():
                    try:
                        actor = identity().session(self.cookie_value())
                    except Exception:
                        actor = None

                svc = vote_service()
                if self.command in {"GET", "HEAD"}:
                    if settings.onboarding_required and actor is None:
                        account_setup().require_class(query.get("class_id", [""])[0])
                    if norm_path == "/api/vote/poll":
                        class_id = query.get("class_id", [""])[0]
                        poll_id = query.get("poll_id", [None])[0]
                        result = svc.get_poll(actor, class_id, poll_id)
                    elif norm_path == "/api/vote/server-info":
                        class_id = query.get("class_id", [""])[0]
                        result = svc.server_info(actor, class_id)
                    elif norm_path == "/api/vote/retention-policy":
                        class_id = query.get("class_id", [""])[0]
                        result = svc.get_retention_policy(actor, class_id)
                    else:
                        return False
                    self.send_json(200, result)
                    return True
                elif self.command == "POST":
                    if self.headers.get("Origin", "") != settings.public_origin:
                        self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                        return True
                    payload = self.read_json(max_bytes=64 * 1024)
                    if payload is None:
                        return True
                    if settings.onboarding_required and actor is None:
                        account_setup().require_class(payload.get("class_id", ""))
                    if norm_path == "/api/vote/verify-code":
                        client_ip = self.client_address[0] if self.client_address else "local"
                        result = svc.verify_code(payload.get("class_id", ""), payload.get("code", ""), client_ip=client_ip)
                    elif norm_path in {"/api/vote/polls", "/api/vote/create"}:
                        result = svc.create_poll(actor, payload)
                    elif norm_path == "/api/vote/submit":
                        if not actor and payload.get("token"):
                            import hashlib
                            t_hash = hashlib.sha256(str(payload["token"]).encode("utf-8")).hexdigest()[:16]
                            actor = {"id": f"anon_{t_hash}", "role": "anonymous"}
                        result = svc.submit_vote(actor, payload)
                    elif norm_path in {"/api/vote/poll/refresh-code", "/api/vote/refresh-code"}:
                        result = svc.refresh_code(actor, payload)
                    elif norm_path in {"/api/vote/poll/close", "/api/vote/close"}:
                        result = svc.close_poll(actor, payload)
                    elif norm_path in {"/api/vote/poll/reopen", "/api/vote/reopen"}:
                        result = svc.reopen_poll(actor, payload)
                    elif norm_path in {"/api/vote/poll/reset", "/api/vote/reset"}:
                        result = svc.reset_votes(actor, payload)
                    elif norm_path in {"/api/vote/poll/adjust", "/api/vote/adjust"}:
                        result = svc.adjust_vote(actor, payload)
                    elif norm_path in {"/api/vote/poll/toggle-results", "/api/vote/toggle-results"}:
                        result = svc.toggle_show_results(actor, payload)
                    elif norm_path == "/api/vote/roulette-spin":
                        result = svc.roulette_spin(actor, payload)
                    elif norm_path == "/api/vote/retention-policy":
                        result = svc.save_retention_policy(actor, payload)
                    elif norm_path == "/api/vote/clear-voter-hashes":
                        result = svc.clear_voter_hashes(actor, payload)
                    elif norm_path == "/api/vote/run-auto-purge":
                        result = svc.run_auto_purge(actor, payload.get("class_id", ""))
                    else:
                        return False
                    self.send_json(200, result)
                    return True
            except Exception as error:
                self.identity_error(error)
                return True
            return False

        def game_route(self, path):
            if not (path.startswith("/api/games") or path.startswith("/api/game-modules")):
                return False
            norm_path = path.replace("/api/game-modules", "/api/games")
            query = parse_qs(urlsplit(self.path).query)
            parts = norm_path.strip("/").split("/")

            is_get = self.command in {"GET", "HEAD"}
            is_post = self.command == "POST"

            if is_get:
                matched = (
                    norm_path in {"/api/games/status", "/api/games/participation", "/api/games/catalog"}
                    or (len(parts) >= 5 and parts[0] == "api" and parts[1] == "games" and parts[3] == "content")
                    or (len(parts) == 4 and parts[0] == "api" and parts[1] == "games" and parts[3] in {"state", "data", "status"})
                )
            elif is_post:
                matched = (
                    norm_path in {"/api/games/inspect", "/api/games/install"}
                    or (len(parts) == 4 and parts[0] == "api" and parts[1] == "games" and parts[3] in {"start", "stop", "release", "join", "sync", "leave", "rollback", "uninstall", "engine-ticket"})
                )
            else:
                matched = False

            if not matched:
                return False

            try:
                actor = None
                if self.cookie_value():
                    try:
                        actor = identity().session(self.cookie_value())
                    except Exception:
                        actor = None

                svc = game_service()

                if self.command in {"GET", "HEAD"}:
                    if norm_path == "/api/games/status":
                        class_id = query.get("class_id", [None])[0]
                        result = svc.get_status(actor, class_id)
                        self.send_json(200, result)
                        return True
                    elif norm_path == "/api/games/participation":
                        result = svc.get_participation(actor)
                        self.send_json(200, result)
                        return True
                    elif norm_path == "/api/games/catalog":
                        result = svc.get_catalog()
                        self.send_json(200, {"catalog": result})
                        return True
                    elif len(parts) >= 5 and parts[0] == "api" and parts[1] == "games" and parts[3] == "content":
                        game_id = parts[2]
                        subpath = "/".join(parts[4:])
                        data, content_type = svc.serve_module_content(game_id, subpath)
                        self.send_response(200)
                        self.send_header("Content-Type", content_type)
                        self.send_header("Content-Length", str(len(data)))
                        self.send_header("Content-Security-Policy", "sandbox allow-scripts allow-forms")
                        # The active module version is selected by Firestore; avoid stale
                        # cached files after an atomic version-pointer switch.
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        if self.command != "HEAD":
                            self.wfile.write(data)
                        return True
                    elif len(parts) == 4 and parts[0] == "api" and parts[1] == "games":
                        game_id, action = parts[2], parts[3]
                        if action == "state":
                            class_id = query.get("class_id", [""])[0]
                            result = svc.get_room_state(actor, game_id, class_id)
                            self.send_json(200, result)
                            return True
                        elif action == "data":
                            result = svc.get_module_data(actor, game_id)
                            self.send_json(200, result)
                            return True
                        elif action == "status":
                            class_id = query.get("class_id", [None])[0]
                            result = svc.get_status(actor, class_id)
                            self.send_json(200, result)
                            return True
                    return False

                elif self.command == "POST":
                    if self.headers.get("Origin", "") and self.headers.get("Origin", "") != settings.public_origin:
                        self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                        return True

                    if norm_path == "/api/games/inspect":
                        content_type = self.headers.get("Content-Type", "")
                        if "application/json" in content_type:
                            payload = self.read_json(max_bytes=10 * 1024 * 1024)
                            if payload is None:
                                return True
                            result = svc.inspect_package(payload)
                        else:
                            try:
                                length = int(self.headers.get("Content-Length", "0"))
                            except ValueError:
                                self.send_json(400, {"error": "요청 형식을 확인해 주세요.", "code": "INVALID_REQUEST"})
                                return True
                            if length <= 0 or length > 50 * 1024 * 1024:
                                self.send_json(413, {"error": "요청 크기가 허용 범위를 넘었습니다.", "code": "REQUEST_TOO_LARGE"})
                                return True
                            raw_bytes = self.rfile.read(length)
                            result = svc.inspect_package(raw_bytes)
                        if isinstance(result, dict):
                            result = {k: v for k, v in result.items() if not k.startswith("_")}
                        self.send_json(200, result)
                        return True

                    elif norm_path == "/api/games/install":
                        payload = self.read_json(max_bytes=10 * 1024 * 1024)
                        if payload is None:
                            return True
                        result = svc.install_module(actor, payload)
                        self.send_json(200, result)
                        return True

                    elif len(parts) == 4 and parts[0] == "api" and parts[1] == "games":
                        game_id, action = parts[2], parts[3]
                        payload = self.read_json(max_bytes=64 * 1024)
                        if payload is None:
                            return True
                        if action == "start":
                            result = svc.start_game(actor, game_id, payload)
                        elif action == "stop":
                            result = svc.stop_game(actor, game_id, payload)
                        elif action == "release":
                            result = svc.release_game(actor, game_id, payload)
                        elif action == "join":
                            client_ip = self.client_address[0] if self.client_address else "local"
                            result = svc.join_room(actor, game_id, payload, client_ip=client_ip)
                        elif action == "sync":
                            result = svc.sync_room(actor, game_id, payload)
                        elif action == "leave":
                            result = svc.leave_room(actor, game_id, payload)
                        elif action == "rollback":
                            result = svc.rollback_module(actor, game_id, payload)
                        elif action == "uninstall":
                            result = svc.uninstall_module(actor, game_id, payload)
                        elif action == "engine-ticket":
                            result = engines().issue(actor, game_id, payload, self.cookie_value())
                        else:
                            return False
                        self.send_json(200, result)
                        return True
                    return False
            except Exception as error:
                self.identity_error(error)
                return True
            return False

        def inquiry_route(self, path):
            if not path.startswith("/api/inquiry/"):
                return False
            action = path.removeprefix("/api/inquiry/")
            query = parse_qs(urlsplit(self.path).query)
            q = lambda key, default="": query.get(key, [default])[0]

            is_get = self.command in {"GET", "HEAD"}
            is_post = self.command == "POST"

            if not (is_get or is_post):
                return False

            try:
                # ---------------------------------------------------------
                # Public / Code Join Endpoints (student or unauthenticated)
                # ---------------------------------------------------------
                if action == "code-info" and is_get:
                    code = q("code").strip().upper()
                    svc = inquiry_service()
                    result = svc.join_activity_by_code(code)
                    self.send_json(200, result)
                    return True

                if action == "join" and is_post:
                    if self.headers.get("Origin", "") and self.headers.get("Origin", "") != settings.public_origin:
                        self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                        return True
                    payload = self.read_json(max_bytes=64 * 1024)
                    if payload is None:
                        return True
                    code = str(payload.get("code") or "").strip().upper()
                    student_id = None
                    set_cookie_header = None

                    # 1. Try authenticated actor from session cookie
                    if self.cookie_value():
                        try:
                            actor = identity().session(self.cookie_value())
                            if actor.get("role") == "student":
                                student_id = actor["id"]
                        except Exception:
                            actor = None

                    # 2. Try credential login if not authenticated by cookie
                    if not student_id:
                        login = str(payload.get("login") or "").strip()
                        password = str(payload.get("password") or "").strip()
                        if login and password:
                            client_ip = self.client_address[0] if self.client_address else "local"
                            user, session = identity().login({"login": login, "password": password}, client_ip)
                            if user.get("role") == "student":
                                student_id = user["id"]
                                cookie = identity().cookie_header(session, settings.mode == "cloud")
                                set_cookie_header = (("Set-Cookie", cookie),)

                    svc = inquiry_service()
                    result = svc.join_activity_by_code(code, student_id)
                    headers = set_cookie_header if set_cookie_header else ()
                    self.send_json(200, result, headers=headers)
                    return True

                # ---------------------------------------------------------
                # Authenticated Endpoints
                # ---------------------------------------------------------
                actor = identity().session(self.cookie_value())
                svc = inquiry_service()

                if is_get:
                    if action == "classes":
                        result = svc.list_teacher_classes(actor)
                    elif action == "class-students":
                        class_id = q("class_id")
                        if not class_id:
                            raise IdentityError("class_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.list_class_students(actor, class_id)
                    elif action == "available-resources":
                        result = svc.get_available_resources(actor)
                    elif action == "activities":
                        class_id = q("class_id") or None
                        result = svc.list_activities(actor, class_id)
                    elif action == "activity":
                        activity_id = q("id")
                        if not activity_id:
                            raise IdentityError("활동 ID(id)가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.get_activity(actor, activity_id)
                    elif action == "workspace":
                        activity_id = q("activity_id")
                        group_id = q("group_id") or None
                        if not activity_id:
                            raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.get_group_workspace(actor, activity_id, group_id)
                    elif action == "summary":
                        activity_id = q("activity_id")
                        if not activity_id:
                            raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.get_activity_summary(actor, activity_id)
                    elif action == "groups-history":
                        activity_id = q("activity_id")
                        if not activity_id:
                            raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.get_group_history(actor, activity_id)
                    elif action == "game-launch":
                        activity_id = q("activity_id")
                        game_id = q("game_id") or None
                        if not activity_id:
                            raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.verify_game_launch(actor, activity_id, game_id)
                    elif action == "files":
                        activity_id = q("activity_id")
                        group_id = q("group_id") or None
                        if not activity_id:
                            raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.list_group_files(actor, activity_id, group_id)
                        self.send_json(200, {"files": result})
                        return True
                    elif action == "file-slides":
                        file_id = q("file_id")
                        if not file_id:
                            raise IdentityError("file_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.get_group_file_slides(actor, file_id)
                        self.send_json(200, result)
                        return True
                    elif action == "file-download":
                        file_id = q("file_id")
                        if not file_id:
                            raise IdentityError("file_id가 필요합니다.", 400, "INVALID_REQUEST")
                        file_bytes, file_name, mime, file_type = svc.get_group_file(actor, file_id)
                        is_attachment = q("download") == "1"
                        disposition = "attachment" if is_attachment else "inline"
                        headers = (
                            ("Content-Disposition", f"{disposition}; filename*=UTF-8''{quote(file_name)}"),
                            ("Content-Security-Policy", "default-src 'none'; sandbox"),
                            ("Cache-Control", "private, no-store"),
                            ("X-Content-Type-Options", "nosniff"),
                        )
                        self.reply(200, file_bytes, mime, headers=headers)
                        return True
                    else:
                        return False
                    self.send_json(200, result)
                    return True

                elif is_post:
                    if self.headers.get("Origin", "") and self.headers.get("Origin", "") != settings.public_origin:
                        self.send_json(403, {"error": "허용된 웹 주소에서만 요청할 수 있습니다.", "code": "ORIGIN_REJECTED"})
                        return True

                    if action == "file-upload":
                        try:
                            content_length = int(self.headers.get("Content-Length", 0))
                        except (ValueError, TypeError):
                            content_length = 0

                        if content_length > 28 * 1024 * 1024:
                            self.send_json(413, {"error": "파일 크기가 허용 범위(20MB)를 초과했습니다.", "code": "REQUEST_TOO_LARGE"})
                            return True

                        content_type = self.headers.get("Content-Type", "")
                        if "application/json" in content_type:
                            payload = self.read_json(max_bytes=28 * 1024 * 1024)
                            if payload is None:
                                return True
                            activity_id = payload.get("activity_id")
                            group_id = payload.get("group_id")
                            file_name = payload.get("file_name") or payload.get("filename")
                            base64_data = payload.get("base64") or payload.get("file_base64") or payload.get("content_base64") or ""
                            if not activity_id or not group_id or not file_name or not base64_data:
                                raise IdentityError("activity_id, group_id, file_name, base64 데이터가 필요합니다.", 400, "INVALID_REQUEST")
                            try:
                                raw_bytes = base64.b64decode(base64_data)
                            except Exception:
                                raise IdentityError("Base64 인코딩 형식이 올바르지 않습니다.", 400, "INVALID_REQUEST")
                            result = svc.upload_group_file(actor, activity_id, group_id, file_name, raw_bytes)
                            self.send_json(201, result)
                            return True
                        else:
                            activity_id = q("activity_id")
                            group_id = q("group_id")
                            file_name = unquote(q("filename") or q("file_name"))
                            if not activity_id or not group_id or not file_name:
                                raise IdentityError("activity_id, group_id, filename 쿼리 매개변수가 필요합니다.", 400, "INVALID_REQUEST")
                            if content_length <= 0:
                                raise IdentityError("업로드할 파일 내용이 비어 있습니다.", 400, "EMPTY_FILE")
                            if content_length > 20 * 1024 * 1024:
                                self.send_json(413, {"error": "파일 크기가 허용 범위(20MB)를 초과했습니다.", "code": "REQUEST_TOO_LARGE"})
                                return True
                            raw_bytes = self.rfile.read(content_length)
                            result = svc.upload_group_file(actor, activity_id, group_id, file_name, raw_bytes)
                            self.send_json(201, result)
                            return True

                    elif action == "file-delete":
                        payload = self.read_json(max_bytes=64 * 1024)
                        if payload is None:
                            return True
                        file_id = payload.get("file_id")
                        if not file_id:
                            raise IdentityError("file_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.delete_group_file(actor, file_id)
                        self.send_json(200, result)
                        return True

                    payload = self.read_json(max_bytes=256 * 1024)
                    if payload is None:
                        return True

                    if action == "activity-create":
                        result = svc.create_activity(actor, payload)
                        self.send_json(201, result)
                        return True
                    elif action == "activity-update":
                        activity_id = payload.get("activity_id")
                        if not activity_id:
                            raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.update_activity(actor, activity_id, payload)
                        self.send_json(200, result)
                        return True
                    elif action == "activity-status":
                        activity_id = payload.get("activity_id")
                        status = payload.get("status")
                        if not activity_id or not status:
                            raise IdentityError("activity_id와 status가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.set_activity_status(actor, activity_id, status)
                        self.send_json(200, result)
                        return True
                    elif action == "activity-stage":
                        activity_id = payload.get("activity_id")
                        stage_index = int(payload.get("stage_index", 0))
                        if not activity_id:
                            raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.set_activity_stage(actor, activity_id, stage_index)
                        self.send_json(200, result)
                        return True
                    elif action == "activity-clone":
                        activity_id = payload.get("activity_id")
                        if not activity_id:
                            raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.clone_activity(actor, activity_id)
                        self.send_json(201, result)
                        return True
                    elif action == "activity-delete":
                        activity_id = payload.get("activity_id")
                        if not activity_id:
                            raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.delete_activity(actor, activity_id)
                        self.send_json(200, result)
                        return True
                    elif action == "groups-auto":
                        activity_id = payload.get("activity_id")
                        group_size = int(payload.get("group_size", 4))
                        method = payload.get("method", "random")
                        if not activity_id:
                            raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.auto_assign_groups(actor, activity_id, group_size, method)
                        self.send_json(200, result)
                        return True
                    elif action == "groups-manual":
                        activity_id = payload.get("activity_id")
                        groups_data = payload.get("groups")
                        if not activity_id or not groups_data:
                            raise IdentityError("activity_id와 groups 정보가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.manual_assign_groups(actor, activity_id, groups_data)
                        self.send_json(200, result)
                        return True
                    elif action == "roles-rotate":
                        activity_id = payload.get("activity_id")
                        group_id = payload.get("group_id")
                        if not activity_id:
                            raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.rotate_group_roles(actor, activity_id, group_id)
                        self.send_json(200, result)
                        return True
                    elif action == "groups-restore":
                        activity_id = payload.get("activity_id")
                        history_id = payload.get("history_id")
                        if not activity_id or not history_id:
                            raise IdentityError("activity_id와 history_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.restore_group_snapshot(actor, activity_id, history_id)
                        self.send_json(200, result)
                        return True
                    elif action == "notes-sync":
                        activity_id = payload.get("activity_id")
                        group_id = payload.get("group_id")
                        if not activity_id or not group_id:
                            raise IdentityError("activity_id와 group_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.sync_shared_notes(actor, activity_id, group_id, payload)
                        status_code = 409 if result.get("conflict") else 200
                        self.send_json(status_code, result)
                        return True
                    elif action == "card-add":
                        activity_id = payload.get("activity_id")
                        group_id = payload.get("group_id")
                        if not activity_id or not group_id:
                            raise IdentityError("activity_id와 group_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.add_idea_card(actor, activity_id, group_id, payload)
                        self.send_json(201, result)
                        return True
                    elif action == "reflection-update":
                        activity_id = payload.get("activity_id")
                        group_id = payload.get("group_id")
                        if not activity_id or not group_id:
                            raise IdentityError("activity_id와 group_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.update_group_reflection(actor, activity_id, group_id, payload)
                        self.send_json(200, result)
                        return True
                    elif action == "exit-ticket-submit":
                        activity_id = payload.get("activity_id")
                        if not activity_id:
                            raise IdentityError("activity_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.submit_exit_ticket(actor, activity_id, payload)
                        self.send_json(200, result)
                        return True
                    elif action == "teacher-note-save":
                        activity_id = payload.get("activity_id")
                        group_id = payload.get("group_id")
                        note = payload.get("note", "")
                        if not activity_id or not group_id:
                            raise IdentityError("activity_id와 group_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.save_teacher_note(actor, activity_id, group_id, note)
                        self.send_json(200, result)
                        return True
                    elif action == "file-delete":
                        file_id = payload.get("file_id")
                        if not file_id:
                            raise IdentityError("file_id가 필요합니다.", 400, "INVALID_REQUEST")
                        result = svc.delete_group_file(actor, file_id)
                        self.send_json(200, result)
                        return True
                    else:
                        return False
            except Exception as error:
                self.identity_error(error)
                return True
            return False

        def dispatch(self):
            path = unquote(urlsplit(self.path).path)
            if any(part in {".", ".."} or "\\" in part for part in path.split("/")):
                self.send_json(404, {"error": "Not found"})
                return
            if path.startswith("/internal/engines/"):
                try:
                    from .engine_bridge import EngineBridge
                    EngineBridge.require_internal(self.headers.get("Authorization", ""))
                    action = path.removeprefix("/internal/engines/")
                    if self.command != "POST" or action not in {"exchange", "authorize", "lease", "checkpoint"}:
                        self.send_json(404, {"error": "Not found"}); return
                    if settings.service_state != "active" and action != "checkpoint":
                        self.send_json(503, {"error": "게임 서버 점검 중입니다.", "code": "MAINTENANCE_READ_ONLY"}); return
                    payload = self.read_json(16 * 1024 * 1024)
                    if payload is not None:
                        self.send_json(200, getattr(engines(), action)(payload))
                except Exception as error:
                    self.identity_error(error)
                return
            if path == "/internal/backup/run-due":
                try:
                    if self.command != "POST":
                        self.send_json(405, {"error": "Method not allowed"}); return
                    from .backup_oidc import verify_scheduler_request
                    verify_scheduler_request(self.headers.get("Authorization", ""),
                        os.environ.get("THINKGROW_BACKUP_AUDIENCE", ""), os.environ.get("THINKGROW_BACKUP_SCHEDULER_EMAIL", ""))
                    if settings.service_state != "active":
                        self.send_json(503, {"error": "점검 중입니다.", "code": "MAINTENANCE_READ_ONLY"}); return
                    self.send_json(200, backups().run_due(deadline_seconds=40))
                except Exception as error:
                    self.identity_error(error)
                return
            identity_paths = {"/api/essay/session", "/api/essay/register", "/api/essay/login",
                              "/api/essay/recover", "/api/essay/lesson-login", "/api/essay/logout",
                              "/api/essay/account"}
            setup_paths = {"/api/essay/teacher-setup", "/api/essay/teacher-setup-save",
                           "/api/essay/login-measurement", "/api/essay/policy", "/api/essay/policy-save",
                           "/api/essay/ai-settings"}
            setup_paths |= {"/api/essay/backup-policy", "/api/essay/backup-policy-save"}
            if (settings.service_state == "maintenance" and path.startswith(("/api/", "/vote/api/"))
                    and self.command not in {"GET", "HEAD"} and path not in identity_paths | setup_paths):
                self.send_json(503, {"error": "서비스 점검 중입니다. 학교 설정과 로그인은 이용할 수 있습니다.",
                                     "code": "MAINTENANCE_READ_ONLY"})
                return
            anonymous_vote = (not self.cookie_value() and path in {"/api/vote/verify-code", "/api/vote/submit",
                               "/vote/api/verify-code", "/vote/api/submit"})
            anonymous_inquiry = (not self.cookie_value() and path in {"/api/inquiry/code-info", "/api/inquiry/join"})
            if settings.onboarding_required and not anonymous_vote and not anonymous_inquiry and path.startswith(("/api/essay/", "/api/vote/", "/vote/api/", "/api/games", "/api/inquiry/")) and path not in identity_paths | setup_paths:
                try:
                    account_setup().require_access(identity().session(self.cookie_value()))
                except Exception as error:
                    self.identity_error(error)
                    return
            if self.account_setup_route(path):
                return
            if self.teacher_tools_route(path):
                return
            if self.backup_route(path):
                return
            if self.command not in {"GET", "HEAD"}:
                if path.startswith("/api/"):
                    if self.classroom_route(path):
                        return
                    if self.assessment_route(path):
                        return
                    if self.curriculum_route(path):
                        return
                    if self.evaluation_materials_route(path):
                        return
                    if self.extension_route(path):
                        return
                    if self.identity_route(path):
                        return
                    if self.vote_route(path):
                        return
                    if self.game_route(path):
                        return
                    if self.inquiry_route(path):
                        return
                    code = "CLOUD_DATA_MIGRATION_PENDING" if path.startswith("/api/essay/") else "CLOUD_MIGRATION_PENDING"
                    self.send_json(503, {"error": "온라인 기능을 준비하고 있습니다. 이 API는 아직 사용할 수 없습니다.", "code": code})
                else:
                    self.send_json(405, {"error": "Method not allowed"})
                return
            if path in {"/health", "/healthz"}:
                self.send_json(200, {"status": "ok", "stage": "evaluation-materials"})
            elif path in {"/ready", "/readyz"}:
                state = settings.status()
                self.send_json(200 if state["ready"] else 503, state)
            elif path == "/api/cloud/status":
                self.send_json(200, settings.status())
            elif path == "/api/status":
                try:
                    actor = identity().session(self.cookie_value())
                    if actor.get("role") != "teacher":
                        from .identity import IdentityError
                        raise IdentityError("교사 권한이 필요합니다.", 403, "ACCESS_DENIED")
                    if settings.onboarding_required:
                        account_setup().require_access(actor)
                    self.send_json(200, {"student_direct_url": settings.public_origin + "/학생용_프로그램/",
                                         "storage_measurement": "not_available_in_cloud"})
                except Exception as error:
                    self.identity_error(error)
            elif path.startswith("/api/essay/") and self.identity_route(path):
                return
            elif path.startswith("/api/essay/") and self.classroom_route(path):
                return
            elif path.startswith("/api/essay/") and self.assessment_route(path):
                return
            elif path.startswith("/api/essay/") and self.curriculum_route(path):
                return
            elif path.startswith("/api/essay/") and self.evaluation_materials_route(path):
                return
            elif path.startswith("/api/essay/") and self.extension_route(path):
                return
            elif (path.startswith("/api/vote/") or path.startswith("/vote/api/")) and self.vote_route(path):
                return
            elif path.startswith("/api/games") and self.game_route(path):
                return
            elif path.startswith("/api/inquiry/") and self.inquiry_route(path):
                return
            elif path.startswith("/api/essay/"):
                self.send_json(503, {"error": "실시간 게임·투표 등 후속 API는 다음 전환 단계에서 연결됩니다.",
                                     "code": "CLOUD_DATA_MIGRATION_PENDING"})
            elif path.startswith("/api/"):
                self.send_json(503, {"error": "온라인 기능을 준비하고 있습니다.", "code": "CLOUD_MIGRATION_PENDING"})
            elif root is not None:
                self.serve_preview(path)
            else:
                self.send_json(404, {"error": "Not found"})

        def serve_preview(self, path):
            relative = path.lstrip("/") or "index.html"
            parts = relative.split("/")
            if any(part in {".", ".."} or part.startswith(".") or "\\" in part for part in parts):
                self.send_json(404, {"error": "Not found"})
                return
            candidate = root.joinpath(*parts)
            if path != "/" and path.endswith("/"):
                candidate /= "index.html"
            cursor = candidate
            while cursor != root and cursor != cursor.parent:
                if cursor.is_symlink():
                    self.send_json(404, {"error": "Not found"})
                    return
                cursor = cursor.parent
            if not candidate.resolve().is_relative_to(root) or not candidate.is_file():
                self.send_json(404, {"error": "Not found"})
                return
            content_type = mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
            self.reply(200, candidate.read_bytes(), content_type)

        do_GET = dispatch
        do_HEAD = dispatch
        do_POST = dispatch
        do_PUT = dispatch
        do_DELETE = dispatch
        do_PATCH = dispatch
        do_OPTIONS = dispatch

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--static-root", type=Path, help="Local demo preview only")
    args = parser.parse_args()
    settings = Settings.load()
    address = "127.0.0.1" if settings.mode == "emulator" else "0.0.0.0"
    with ThreadingHTTPServer((address, settings.port), handler_for(settings, args.static_root)) as server:
        server.daemon_threads = True
        print(f"ThinkGrow foundation: {settings.mode}, port {settings.port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
