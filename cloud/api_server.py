"""Cloud Run server for the staged, scope-checked Firestore data APIs."""
import argparse
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import mimetypes
import os
import re
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from .config import Settings
from .identity import IdentityError
from .game_routes import dispatch_game_route
from .marketplace import MarketplaceService, dispatch_marketplace_route
from .marketplace_payments import MarketplacePaymentService
from .game_content_routes import dispatch_game_content_route
from .curriculum_routes import dispatch_curriculum_route
from .teacher_tools_routes import dispatch_teacher_tools_route
from .account_setup_routes import dispatch_account_setup_route
from .classroom_routes import dispatch_classroom_route
from .assessment_routes import dispatch_assessment_route
from .backup_routes import dispatch_backup_route
from .learning_routes import dispatch_learning_route
from .vote_routes import dispatch_vote_route
from .inquiry_routes import dispatch_inquiry_route
from .tasks_announcements_routes import dispatch_tasks_announcements_route
from .classroom_toolkit_routes import dispatch_classroom_toolkit_route
from .classroom_diagnostic_routes import dispatch_classroom_diagnostic_route
from .growth_timeline_routes import dispatch_growth_timeline_route
from .ai_authoring_routes import dispatch_ai_authoring_route
from .identity_routes import dispatch_identity_route
from .offline_device_routes import dispatch_offline_device_route
from .oidc_provider import dispatch_oidc_route
from .admin_directory_routes import dispatch_admin_directory_route
from .admin_game_review_routes import dispatch_admin_game_review_route, PATH as ADMIN_GAME_REVIEW_PATH
from .school_admin_routes import dispatch_school_admin_route
from .external_link_routes import dispatch_external_link_route
from .evaluation_materials_routes import dispatch_evaluation_materials_route
from .network_diagnostics_routes import dispatch_network_diagnostics_route
from .guardian_routes import dispatch_guardian_route
from .attendance_routes import dispatch_attendance_route
from .notifications_routes import dispatch_notifications_route
from .service_container import CloudServices
from .direct_migration_routes import dispatch_direct_migration
from .class_materials_routes import dispatch_class_materials_route
from .game_content_shares import dispatch_game_content_share_route
from .weather import dispatch_weather_route


MAINTENANCE_POST_ALLOWLIST = frozenset({
    "/api/essay/session", "/api/essay/register", "/api/essay/login", "/api/essay/recover",
    "/api/essay/lesson-login", "/api/essay/picture-login", "/api/essay/logout", "/api/essay/account",
    "/api/essay/class-roster", "/api/essay/class-login",
    "/api/essay/signup-school-preview", "/api/essay/join-requests",
    "/api/essay/join-requests/status", "/api/essay/join-requests/withdraw",
    "/api/essay/school-applications",
    "/api/essay/guardian/register", "/api/essay/guardian/login",
    "/api/essay/guardian/password-reset", "/api/essay/guardian/logout",
    "/api/essay/notifications/preferences", "/api/essay/notifications/push-unsubscribe",
    "/api/essay/school-admin/login", "/api/essay/school-admin/logout",
    # Teacher sign-up decisions are part of the signup flow, which stays open
    # during a release (the signup probe approves its request in maintenance).
    "/api/essay/school-admin/teacher-requests/decision",
    "/api/essay/teacher-setup", "/api/essay/teacher-setup-save", "/api/essay/login-measurement",
    "/api/essay/policy", "/api/essay/policy-save", "/api/essay/ai-settings",
    "/api/essay/backup-policy", "/api/essay/backup-policy-save",
    "/api/essay/network-test-create", "/api/essay/network-test-status", "/api/essay/network-test-close",
    "/api/essay/network-test-join", "/api/essay/network-test-ping", "/api/essay/network-test-report",
    "/api/essay/backup-preview", "/api/essay/backup-restore",
})

_LOGGER = logging.getLogger(__name__)


def preview_redirects(config=Path(__file__).with_name("firebase.json")):
    """The local emulator app site's regex redirects (the D-3a short entrances), so the
    owned preview answers /teacher etc. the way Hosting does."""
    hosting = json.loads(Path(config).read_text(encoding="utf-8"))["hosting"]
    site = next(entry for entry in hosting if not entry.get("site", "").startswith("games-"))
    # The local emulator reads JavaScript named groups (?<name>...); Python's re needs (?P<name>...).
    return tuple((re.compile(re.sub(r"\(\?<(?=[A-Za-z_])", "(?P<", rule["regex"])),
                  rule["destination"], int(rule.get("type", 302)))
                 for rule in site.get("redirects", ()) if "regex" in rule)


def maintenance_write_blocked(settings, path, command):
    """Whether the global maintenance gate should refuse this write request."""
    return (settings.service_state == "maintenance"
            and path.startswith(("/api/", "/vote/api/"))
            and command not in {"GET", "HEAD"}
            and path not in MAINTENANCE_POST_ALLOWLIST)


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
    redirects = preview_redirects() if root is not None else ()

    services = CloudServices(settings, identity_service, inquiry_service_override)
    identity = services.identity
    account_setup = services.account_setup
    teacher_tools = services.teacher_tools
    learning = services.learning
    backups = services.backups
    classroom_data = services.classroom_data
    assessment_data = services.assessment_data
    curriculum_data = services.curriculum_data
    evaluation_materials = services.evaluation_materials
    vote_service = services.vote
    game_service = services.game

    def marketplace_service():
        # Class materials join the marketplace lists, and their bucket also holds the covers (MKCOVER).
        service = MarketplaceService(learning(), game_service(), services.server_game,
                                     class_materials_service=services.class_materials())
        service.payment_service = MarketplacePaymentService(settings, service)
        return service
    game_content_service = services.game_content
    inquiry_service = services.inquiry
    tasks_announcements_service = services.tasks_announcements
    classroom_toolkit_service = services.classroom_toolkit
    growth_timeline_service = services.growth_timeline
    ai_authoring_service = services.ai_authoring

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
            return dispatch_identity_route(self, path, settings=settings, identity_provider=identity)

        def oidc_route(self, path):
            return dispatch_oidc_route(self, path, settings=settings, identity_provider=identity)

        def admin_directory_route(self, path):
            return dispatch_admin_directory_route(self, path, settings=settings,
                                                  identity_provider=identity)

        def school_admin_route(self, path):
            return dispatch_school_admin_route(
                self, path, settings=settings, identity_provider=identity,
                dashboard_provider=services.school_admin,
                provisioning_provider=services.school_admin_provisioning,
                external_links_provider=services.external_links,
                teachers_provider=services.school_admin_teachers)

        def guardian_route(self, path):
            return dispatch_guardian_route(
                self, path, settings=settings, identity_provider=identity,
                service_provider=services.guardian_portal, account_setup_provider=account_setup,
                engagement_provider=services.guardian_engagement,
                school_life_provider=services.guardian_school_life)

        def notifications_route(self, path):
            return dispatch_notifications_route(
                self, path, settings=settings, identity_provider=identity,
                guardian_provider=services.guardian_portal,
                notification_provider=services.notifications)

        def attendance_route(self, path):
            return dispatch_attendance_route(
                self, path, settings=settings, identity_provider=identity,
                service_provider=services.attendance,
                school_life_provider=services.guardian_school_life)

        def identity_error(self, error):
            if hasattr(error, "status"):
                status = getattr(error, "status", 503)
                code = getattr(error, "code", "IDENTITY_UNAVAILABLE")
                self.send_json(status, {"error": str(error), "code": str(code)})
                return
            # Unknown failure: keep the cause in the log (no request body, headers or secrets).
            _LOGGER.error(
                "Unhandled server error path=%s error_class=%s",
                str(getattr(self, "path", "") or "").split("?", 1)[0],
                type(error).__name__,
                exc_info=(type(error), error, error.__traceback__))
            self.send_json(503, {"error": "서버에서 요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.",
                                 "code": "SERVER_ERROR"})

        def account_setup_route(self, path):
            return dispatch_account_setup_route(
                self, path, settings=settings, identity_provider=identity, setup_provider=account_setup)

        def network_diagnostics_route(self, path):
            return dispatch_network_diagnostics_route(
                self, path, settings=settings, identity_provider=identity,
                service_provider=services.network_diagnostics)

        def teacher_tools_route(self, path):
            return dispatch_teacher_tools_route(
                self, path, settings=settings, identity_provider=identity, tools_provider=teacher_tools)

        def classroom_route(self, path):
            return dispatch_classroom_route(
                self, path, settings=settings, identity_provider=identity,
                classroom_data_provider=classroom_data)

        def external_link_route(self, path):
            return dispatch_external_link_route(
                self, path, settings=settings, identity_provider=identity,
                service_provider=services.external_links)

        def extension_route(self, path):
            return dispatch_learning_route(
                self, path, settings=settings, identity_provider=identity, learning_provider=learning)

        def backup_route(self, path):
            return dispatch_backup_route(
                self, path, settings=settings, identity_provider=identity, backups_provider=backups)

        def assessment_route(self, path):
            return dispatch_assessment_route(
                self, path, settings=settings, identity_provider=identity,
                assessment_data_provider=assessment_data)

        def internal_notifications_run_due(self):
            try:
                if self.command != "POST":
                    self.send_json(405, {"error": "Method not allowed"})
                    return
                from .backup_oidc import verify_scheduler_request
                verify_scheduler_request(
                    self.headers.get("Authorization", ""),
                    os.environ.get("THINKGROW_NOTIFICATIONS_AUDIENCE", ""),
                    os.environ.get("THINKGROW_NOTIFICATIONS_SCHEDULER_EMAIL", ""))
                if settings.service_state != "active":
                    self.send_json(503, {"error": "점검 중입니다.", "code": "MAINTENANCE_READ_ONLY"})
                    return
                self.send_json(200, services.notifications().run_due(limit=100))
            except Exception as error:
                self.identity_error(error)

        def curriculum_route(self, path):
            return dispatch_curriculum_route(
                self, path, settings=settings, identity_provider=identity, data_provider=curriculum_data)

        def evaluation_materials_route(self, path):
            return dispatch_evaluation_materials_route(
                self, path, settings=settings, identity_provider=identity,
                materials_provider=evaluation_materials)

        def vote_route(self, path):
            return dispatch_vote_route(
                self, path, settings=settings, identity_provider=identity,
                account_setup_provider=account_setup, vote_service_provider=vote_service)

        def game_route(self, path):
            return dispatch_game_route(
                self, path, settings=settings, identity_provider=identity,
                game_service_provider=game_service,
                server_game_service_provider=services.server_game,
            )

        def game_content_route(self, path):
            return dispatch_game_content_route(
                self, path, settings=settings, identity_provider=identity,
                service_provider=game_content_service,
            )

        def game_content_share_route(self, path):
            return dispatch_game_content_share_route(
                self, path, settings=settings, identity_provider=identity,
                service_provider=services.game_content_shares,
            )

        def class_materials_route(self, path):
            return dispatch_class_materials_route(
                self, path, settings=settings, identity_provider=identity,
                service_provider=services.class_materials,
            )

        def marketplace_route(self, path):
            return dispatch_marketplace_route(
                self, path, settings=settings, identity_provider=identity,
                marketplace_provider=marketplace_service,
            )

        def inquiry_route(self, path):
            return dispatch_inquiry_route(
                self, path, settings=settings, identity_provider=identity,
                inquiry_service_provider=inquiry_service, account_setup_provider=account_setup)
        def tasks_announcements_route(self, path):
            return dispatch_tasks_announcements_route(
                self, path, settings=settings, identity_provider=identity,
                tasks_announcements_provider=tasks_announcements_service)

        def classroom_toolkit_route(self, path):
            return dispatch_classroom_toolkit_route(
                self, path, settings=settings, identity_provider=identity,
                classroom_toolkit_provider=classroom_toolkit_service)

        def classroom_diagnostic_route(self, path):
            return dispatch_classroom_diagnostic_route(
                self, path, settings=settings, identity_provider=identity,
                service_provider=services.classroom_diagnostics)

        def growth_timeline_route(self, path):
            return dispatch_growth_timeline_route(
                self, path, settings=settings, identity_provider=identity,
                growth_timeline_provider=growth_timeline_service)

        def ai_authoring_route(self, path):
            # Keep unrelated requests lazy: creating this service also initializes
            # Firestore/Storage-backed dependencies and recovery checks.
            if not (path.startswith("/api/essay/ai-authoring-") or path.startswith("/api/essay/ai-authoring/")):
                return False
            return dispatch_ai_authoring_route(
                self, path, svc=ai_authoring_service(), identity_svc=identity())

        def dispatch(self):
            path = unquote(urlsplit(self.path).path)
            if any(part in {".", ".."} or "\\" in part for part in path.split("/")):
                self.send_json(404, {"error": "Not found"})
                return
            if path.startswith("/api/migration/v3/"):
                dispatch_direct_migration(self, path, services=services, settings=settings)
                return
            if path.startswith("/api/oidc/"):
                self.oidc_route(path)
                return
            if path.startswith("/internal/server-games/"):
                try:
                    from .internal_auth import require_internal_bearer
                    require_internal_bearer(self.headers.get("Authorization", ""))
                    action = path.removeprefix("/internal/server-games/")
                    if self.command != "POST" or action not in {"exchange", "authorize", "state_load", "state_save", "library"}:
                        self.send_json(404, {"error": "Not found"}); return
                    if settings.service_state != "active":
                        self.send_json(503, {"error": "게임 서버 점검 중입니다."}); return
                    # state_save carries a game state of up to 12 MB (same limit as engine checkpoints).
                    # library (GAME-S2) carries one content-sharing request; its body is at most 1 MB.
                    limit = {"state_save": 16 * 1024 * 1024, "library": 2 * 1024 * 1024}.get(action, 16384)
                    payload = self.read_json(limit)
                    if payload is not None:
                        if action == "library":
                            self.send_json(200, services.server_game().library_gateway(
                                payload, services.game_content_shares))
                            return
                        if action in {"state_load", "state_save"}:
                            method = getattr(services.server_game_state(), action)
                        else:
                            method = services.server_game().exchange_gateway_ticket if action == "exchange" else services.server_game().authorize_gateway
                        self.send_json(200, method(payload))
                except Exception as error:
                    self.identity_error(error)
                return
            if path.startswith("/api/internal/admin/teachers/"):
                # This route is dispatched before the global write gate below, so
                # apply the same maintenance refusal to the membership POST here.
                if maintenance_write_blocked(settings, path, self.command):
                    self.send_json(503, {"error": "서비스 점검 중입니다. 학교 설정과 로그인은 이용할 수 있습니다.",
                                         "code": "MAINTENANCE_READ_ONLY"})
                    return
                self.admin_directory_route(path)
                return
            if path == "/api/internal/admin/school-admins":
                self.school_admin_route(path)
                return
            if path == ADMIN_GAME_REVIEW_PATH:
                dispatch_admin_game_review_route(self, path, settings=settings,
                                                 game_service_provider=game_service)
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
            if path == "/internal/notifications/run-due":
                self.internal_notifications_run_due()
                return
            identity_paths = {"/api/essay/session", "/api/essay/register", "/api/essay/login",
                              "/api/essay/recover", "/api/essay/lesson-login", "/api/essay/picture-login",
                              "/api/essay/picture-catalog", "/api/essay/picture-password",
                              "/api/essay/class-roster", "/api/essay/class-login",
                              "/api/essay/logout",
                              "/api/essay/account", "/api/essay/signup-school-preview",
                              "/api/essay/join-requests", "/api/essay/join-requests/status",
                              "/api/essay/join-requests/withdraw", "/api/essay/school-applications"}
            setup_paths = {"/api/essay/teacher-setup", "/api/essay/teacher-setup-save",
                           "/api/essay/login-measurement", "/api/essay/policy", "/api/essay/policy-save",
                           "/api/essay/ai-settings"}
            setup_paths |= {"/api/essay/backup-policy", "/api/essay/backup-policy-save"}
            setup_paths |= {"/api/essay/weather"}  # 교사 첫 화면 3D 배경 날씨 (cloud/weather.py)
            setup_paths |= {"/api/essay/network-test-create", "/api/essay/network-test-status",
                            "/api/essay/network-test-close", "/api/essay/network-test-join",
                            "/api/essay/network-test-ping", "/api/essay/network-test-report"}
            if maintenance_write_blocked(settings, path, self.command):
                self.send_json(503, {"error": "서비스 점검 중입니다. 학교 설정과 로그인은 이용할 수 있습니다.",
                                     "code": "MAINTENANCE_READ_ONLY"})
                return
            if self.guardian_route(path):
                return
            if self.notifications_route(path):
                return
            if dispatch_offline_device_route(self, path, settings=settings, identity_provider=identity,
                                             guardian_provider=services.guardian_portal, service_provider=services.offline_devices, role_provider=services.offline_roles):
                return
            if self.school_admin_route(path):
                return
            anonymous_vote = (not self.cookie_value() and path in {"/api/vote/verify-code", "/api/vote/submit",
                               "/vote/api/verify-code", "/vote/api/submit"})
            anonymous_inquiry = (not self.cookie_value() and path in {"/api/inquiry/code-info", "/api/inquiry/join"})
            if settings.onboarding_required and not anonymous_vote and not anonymous_inquiry and path.startswith(("/api/essay/", "/api/vote/", "/vote/api/", "/api/games", "/api/inquiry/", "/api/class-materials/")) and path not in identity_paths | setup_paths and not path.startswith("/api/essay/school-admin/"):
                try:
                    account_setup().require_access(identity().session(self.cookie_value()))
                except Exception as error:
                    self.identity_error(error)
                    return
            if self.account_setup_route(path):
                return
            if self.network_diagnostics_route(path):
                return
            if self.teacher_tools_route(path):
                return
            if dispatch_weather_route(self, path, identity_provider=identity):
                return
            if self.backup_route(path):
                return
            if self.command not in {"GET", "HEAD"}:
                return self._dispatch_write(path)
            return self._dispatch_read(path)

        def _dispatch_write(self, path):
            """Route a request that is not GET or HEAD to the write sub-dispatchers."""
            if path.startswith("/api/"):
                if self.game_content_share_route(path):
                    return
                if self.classroom_route(path):
                    return
                if self.external_link_route(path):
                    return
                if self.attendance_route(path):
                    return
                if self.notifications_route(path):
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
                if self.game_content_route(path):
                    return
                if self.game_route(path):
                    return
                if self.inquiry_route(path):
                    return
                if self.tasks_announcements_route(path):
                    return
                if self.classroom_toolkit_route(path):
                    return
                if self.classroom_diagnostic_route(path):
                    return
                if self.class_materials_route(path):
                    return
                if self.marketplace_route(path):
                    return
                if self.ai_authoring_route(path):
                    return
                code = "CLOUD_DATA_MIGRATION_PENDING" if path.startswith("/api/essay/") else "CLOUD_MIGRATION_PENDING"
                self.send_json(503, {"error": "온라인 기능을 준비하고 있습니다. 이 API는 아직 사용할 수 없습니다.", "code": code})
            else:
                self.send_json(405, {"error": "Method not allowed"})
            return

        def _dispatch_read(self, path):
            """Route a GET or HEAD request to health, status, the read sub-dispatchers or the preview."""
            if path in {"/health", "/healthz"}:
                self.send_json(200, {"status": "ok"})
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
            elif path.startswith("/api/essay/") and self.game_content_share_route(path):
                return
            elif path.startswith("/api/essay/") and self.identity_route(path):
                return
            elif path.startswith("/api/essay/notifications/") and self.notifications_route(path):
                return
            elif path.startswith("/api/essay/") and self.classroom_route(path):
                return
            elif path.startswith("/api/essay/") and self.external_link_route(path):
                return
            elif path.startswith("/api/essay/") and self.assessment_route(path):
                return
            elif path.startswith("/api/essay/") and self.curriculum_route(path):
                return
            elif path.startswith("/api/essay/") and self.evaluation_materials_route(path):
                return
            elif path.startswith("/api/essay/") and self.extension_route(path):
                return
            elif path.startswith("/api/essay/") and self.tasks_announcements_route(path):
                return
            elif path.startswith("/api/essay/") and self.classroom_toolkit_route(path):
                return
            elif self.classroom_diagnostic_route(path):
                return
            elif path.startswith("/api/essay/") and self.growth_timeline_route(path):
                return
            elif (path.startswith("/api/essay/attendance") or path.startswith("/api/essay/absence-notice")) and self.attendance_route(path):
                return
            elif path.startswith("/api/essay/") and self.ai_authoring_route(path):
                return
            elif (path.startswith("/api/vote/") or path.startswith("/vote/api/")) and self.vote_route(path):
                return
            elif path.startswith("/api/games/content-") and self.game_content_route(path):
                return
            elif path.startswith("/api/class-materials/") and self.class_materials_route(path):
                return
            elif path.startswith("/api/marketplace/") and self.marketplace_route(path):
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
            for pattern, destination, status in redirects:
                matched = pattern.fullmatch(path)
                if matched:
                    for group, value in matched.groupdict().items():
                        destination = destination.replace(":" + group, quote(value or "", safe="/"))
                    query = urlsplit(self.path).query
                    self.reply(status, b"", "text/plain; charset=utf-8",
                               (("Location", destination + ("?" + query if query else "")),))
                    return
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
