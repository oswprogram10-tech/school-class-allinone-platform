"""Validate explicit local-demo/cloud settings without loading any credentials."""
from dataclasses import dataclass
import os
import re
from urllib.parse import urlsplit

EMULATOR_HOSTS = {
    "FIREBASE_AUTH_EMULATOR_HOST": "127.0.0.1:9099",
    "FIRESTORE_EMULATOR_HOST": "127.0.0.1:8085",
    "FIREBASE_STORAGE_EMULATOR_HOST": "127.0.0.1:9199",
}


@dataclass(frozen=True)
class Settings:
    mode: str
    project_id: str
    port: int
    public_origin: str
    firebase_web_api_key: str
    teacher_signup_invite: str
    auth_emulator_host: str
    firestore_emulator_host: str
    service_state: str = "active"
    production_verified: bool = False
    onboarding_required: bool = False
    student_qr_login_required: bool = False
    teacher_signup_mode: str = "legacy_invite"
    admin_api_url: str = ""
    admin_service_account_email: str = ""
    service_url: str = ""
    marketplace_payment_mode: str = "off"
    portone_store_id: str = ""
    portone_channel_key: str = ""
    portone_api_secret: str = ""
    portone_webhook_secret: str = ""

    @property
    def marketplace_payment_test_ready(self):
        return (self.marketplace_payment_mode == "test"
                and bool(self.portone_store_id)
                and bool(self.portone_channel_key)
                and bool(self.portone_api_secret)
                and bool(self.portone_webhook_secret))

    @classmethod
    def load(cls, environment=None):
        env = os.environ if environment is None else environment
        mode = env.get("THINKGROW_ENV", "emulator")
        if mode not in {"emulator", "cloud"}:
            raise ValueError("THINKGROW_ENV must be emulator or cloud")
        project = env.get("GCLOUD_PROJECT", "demo-think-grow" if mode == "emulator" else "")
        if not re.fullmatch(r"[a-z][a-z0-9-]{4,61}[a-z0-9]", project):
            raise ValueError("An explicit, valid Firebase project ID is required")
        try:
            port = int(env.get("PORT", "5200" if mode == "emulator" else "8080"))
        except ValueError as exc:
            raise ValueError("PORT must be a number") from exc
        if not 1 <= port <= 65535:
            raise ValueError("PORT must be between 1 and 65535")
        origin = env.get("THINKGROW_PUBLIC_ORIGIN", f"http://127.0.0.1:{port}" if mode == "emulator" else "")
        parsed = urlsplit(origin)
        if (not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment
                or parsed.path not in {"", "/"} or parsed.scheme not in {"http", "https"}):
            raise ValueError("THINKGROW_PUBLIC_ORIGIN must be a web origin")
        if mode == "emulator":
            if not project.startswith("demo-"):
                raise ValueError("Local execution requires a demo- project; live projects are refused")
            if parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
                raise ValueError("Local public origin must be loopback")
            for name in EMULATOR_HOSTS:
                if name in env:
                    host = urlsplit("//" + env[name])
                    if host.hostname not in {"127.0.0.1", "localhost", "::1"} or not host.port:
                        raise ValueError("Emulator endpoints must be loopback host:port values")
            storage_host = env.get("FIREBASE_STORAGE_EMULATOR_HOST")
            if storage_host and "STORAGE_EMULATOR_HOST" not in os.environ:
                os.environ["STORAGE_EMULATOR_HOST"] = f"http://{storage_host}" if not storage_host.startswith("http") else storage_host
        else:
            if project.startswith("demo-") or parsed.scheme != "https":
                raise ValueError("Cloud mode requires a live project ID and HTTPS origin")
            if any(name in env for name in EMULATOR_HOSTS):
                raise ValueError("Cloud mode refuses emulator configuration")
            if env.get("ESSAY_DB_PATH"):
                raise ValueError("Cloud foundation refuses a local SQLite database path")
        state = env.get("THINKGROW_SERVICE_STATE", "active" if mode == "emulator" else "maintenance")
        if state not in {"active", "maintenance"}:
            raise ValueError("THINKGROW_SERVICE_STATE must be active or maintenance")
        signup_mode = env.get("THINKGROW_TEACHER_SIGNUP_MODE",
                              "school_approval" if mode == "cloud" else "legacy_invite")
        if signup_mode not in {"legacy_invite", "school_approval"}:
            raise ValueError("THINKGROW_TEACHER_SIGNUP_MODE must be legacy_invite or school_approval")
        if mode == "cloud" and signup_mode != "school_approval":
            raise ValueError("Cloud signup must use school_approval; the shared invite bypass is disabled")
        admin_api_url = env.get("THINKGROW_ADMIN_API_URL", "").strip().rstrip("/")
        admin_service_account_email = env.get("THINKGROW_ADMIN_SERVICE_ACCOUNT_EMAIL", "").strip().lower()
        service_url = env.get("THINKGROW_SERVICE_URL", "").strip().rstrip("/")
        if admin_api_url:
            admin_url = urlsplit(admin_api_url)
            if (admin_url.scheme not in ({"http", "https"}) or not admin_url.hostname
                    or admin_url.username or admin_url.password or admin_url.query or admin_url.fragment
                    or admin_url.path not in {"", "/"}):
                raise ValueError("THINKGROW_ADMIN_API_URL must be an API service origin")
        if admin_service_account_email and not re.fullmatch(
                r"[a-z0-9-]+@[a-z0-9-]+\.iam\.gserviceaccount\.com", admin_service_account_email):
            raise ValueError("THINKGROW_ADMIN_SERVICE_ACCOUNT_EMAIL is not a service-account email")
        if service_url:
            service_parsed = urlsplit(service_url)
            if (service_parsed.scheme not in {"http", "https"} or not service_parsed.hostname
                    or service_parsed.username or service_parsed.password or service_parsed.query
                    or service_parsed.fragment or service_parsed.path not in {"", "/"}):
                raise ValueError("THINKGROW_SERVICE_URL must be an API service origin")
            if mode == "cloud" and service_parsed.scheme != "https":
                raise ValueError("Cloud internal service audience must use HTTPS")
        if mode == "emulator" and service_url:
            if urlsplit(service_url).hostname not in {"127.0.0.1", "localhost", "::1"}:
                raise ValueError("Emulator service URL must use local loopback")
        if mode == "cloud" and admin_api_url and not admin_api_url.startswith("https://"):
            raise ValueError("Cloud teacher signup requires THINKGROW_ADMIN_API_URL over HTTPS")
        if mode == "emulator" and admin_api_url:
            admin_url = urlsplit(admin_api_url)
            if admin_url.scheme != "http" or admin_url.hostname not in {"127.0.0.1", "localhost", "::1"}:
                raise ValueError("Emulator admin API must use local loopback HTTP")
        payment_mode = env.get("THINKGROW_MARKETPLACE_PAYMENT_MODE", "off").strip().lower()
        if payment_mode not in {"off", "test"}:
            raise ValueError("Marketplace payments support only off or test mode; live payments are disabled")
        return cls(mode, project, port, origin.rstrip("/"),
                   env.get("FIREBASE_WEB_API_KEY", ""), env.get("THINKGROW_TEACHER_SIGNUP_INVITE", ""),
                   env.get("FIREBASE_AUTH_EMULATOR_HOST", EMULATOR_HOSTS["FIREBASE_AUTH_EMULATOR_HOST"]),
                   env.get("FIRESTORE_EMULATOR_HOST", EMULATOR_HOSTS["FIRESTORE_EMULATOR_HOST"]),
                   state, env.get("THINKGROW_PRODUCTION_VERIFIED") == "1", mode == "cloud", mode == "cloud",
                   signup_mode, admin_api_url, admin_service_account_email, service_url,
                   payment_mode, env.get("THINKGROW_PORTONE_STORE_ID", "").strip(),
                   env.get("THINKGROW_PORTONE_CHANNEL_KEY", "").strip(),
                   env.get("THINKGROW_PORTONE_API_SECRET", "").strip(),
                   env.get("THINKGROW_PORTONE_WEBHOOK_SECRET", "").strip())

    def status(self):
        ready = (self.mode == "cloud" and self.service_state == "active" and self.production_verified
                 and bool(self.firebase_web_api_key) and self.teacher_signup_mode == "school_approval"
                 and bool(self.admin_api_url) and bool(self.admin_service_account_email)
                 and bool(self.service_url))
        return {
            "stage": "phase7",
            "mode": self.mode,
            "ready": ready,
            "production_ready": ready,
            "service_state": self.service_state,
            "onboarding_required": self.onboarding_required,
            "student_qr_login_required": self.student_qr_login_required,
            "teacher_signup_mode": self.teacher_signup_mode,
            "release_scope": "limited_online_pilot",
            "legacy_feature_parity": False,
            "features": {
                "identity_api": True,
                "teacher_signup_approval": self.teacher_signup_mode == "school_approval",
                "authentication": ready,
                "account_setup": True,
                "maintenance_write_guard": True,
                "class_roster_api": True,
                "problem_bank_api": True,
                "curriculum_api": True,
                "assessment": True,
                "evaluation_materials": True,
                "games": True,
                "vote": True,
                "marketplace_test_payments": self.marketplace_payment_test_ready,
            },
            "message": "온라인 서비스를 이용할 수 있습니다. 교사별 학교 확인과 개인정보 설정은 최초 로그인 후 진행합니다." if ready else "온라인 운영 검증을 준비하고 있습니다. 교사별 최초 설정과 서비스 전체 운영 상태는 따로 관리됩니다."
        }
