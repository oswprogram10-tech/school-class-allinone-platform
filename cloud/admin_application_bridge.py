"""Narrow authenticated bridge to the separately deployed school-admin API."""
import json
import urllib.error
import urllib.parse
import urllib.request

from .identity import IdentityError


class AdminApplicationBridge:
    def __init__(self, settings):
        self.settings = settings
        self.base_url = settings.admin_api_url.rstrip("/")
        self.root = self.base_url + "/api/internal/teacher-applications"

    def _authorization(self):
        if self.settings.mode == "emulator":
            return None
        try:
            from google.auth.transport.requests import Request as GoogleRequest
            from google.oauth2.id_token import fetch_id_token

            return "Bearer " + fetch_id_token(GoogleRequest(), self.base_url)
        except Exception:
            raise IdentityError("학교 가입 승인 서비스에 연결할 수 없습니다.", 503,
                                "ENROLLMENT_UNAVAILABLE") from None

    def post(self, path, payload):
        return self._post_url(self.root + path, payload)

    def school_admin_post(self, path, payload):
        """Teacher sign-up decisions and teacher suspension by a school admin."""
        return self._post_url(self.base_url + "/api/internal/school-admin" + path, payload)

    def submit_school_application(self, payload):
        """A school's request to use the service, decided by platform operators."""
        return self._post_url(self.base_url + "/api/internal/school-applications", payload)

    def _post_url(self, url, payload):
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        token = self._authorization()
        if token:
            headers["Authorization"] = token
        request = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}) if self.settings.mode == "emulator" else urllib.request.ProxyHandler())
        try:
            with opener.open(request, timeout=15) as response:
                raw = response.read(64 * 1024)
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ValueError("invalid response")
            return result
        except urllib.error.HTTPError as error:
            try:
                body = json.loads(error.read(16 * 1024))
                detail = (body.get("detail") or body.get("message") or body.get("error", "")) if isinstance(body, dict) else ""
            except (ValueError, AttributeError):
                detail = ""
            if error.code == 404:
                raise IdentityError("가입 신청을 찾을 수 없습니다.", 404, "APPLICATION_NOT_FOUND") from None
            if error.code == 409:
                message = detail if isinstance(detail, str) and detail else "가입 신청 상태가 변경되었습니다. 다시 확인해 주세요."
                code = "APPROVED_EMAIL_MISMATCH" if "이메일 주소와 일치하지 않습니다" in message else "ENROLLMENT_CONFLICT"
                raise IdentityError(message, 409, code) from None
            if error.code == 429:
                raise IdentityError("요청이 많습니다. 잠시 후 다시 시도해 주세요.", 429, "RATE_LIMITED") from None
            raise IdentityError("학교 가입 승인 서비스가 요청을 처리하지 못했습니다.", 503,
                                "ENROLLMENT_UNAVAILABLE") from None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
            raise IdentityError("학교 가입 승인 서비스에 연결할 수 없습니다.", 503,
                                "ENROLLMENT_UNAVAILABLE") from None

    def preview(self, invite_code):
        return self.post("/preview", {"invite_code": invite_code})

    def submit(self, payload):
        return self.post("", payload)

    def status(self, request_id, applicant_key):
        return self.post("/" + urllib.parse.quote(request_id, safe="") + "/status",
                         {"applicant_key": applicant_key})

    def withdraw(self, request_id, applicant_key):
        return self.post("/" + urllib.parse.quote(request_id, safe="") + "/withdraw",
                         {"applicant_key": applicant_key})

    def claim(self, request_id, applicant_key, email, approval_revision):
        return self.post("/" + urllib.parse.quote(request_id, safe="") + "/claim", {
            "applicant_key": applicant_key, "email": email,
            "approval_revision": approval_revision,
        })

    def auth_created(self, request_id, applicant_key, claim_id, uid):
        return self.post("/" + urllib.parse.quote(request_id, safe="") + "/auth-created", {
            "applicant_key": applicant_key, "claim_id": claim_id, "uid": uid,
        })

    def complete(self, request_id, applicant_key, claim_id, teacher_id, uid, email):
        return self.post("/" + urllib.parse.quote(request_id, safe="") + "/complete", {
            "applicant_key": applicant_key, "claim_id": claim_id,
            "teacher_id": teacher_id, "uid": uid, "email": email,
        })

    def school_admin_status(self, school_id):
        """Read the registry's current school status; never trust stale projections."""
        url = self.base_url + "/api/internal/schools/" + urllib.parse.quote(school_id, safe="") + "/admin-status"
        headers = {"Accept": "application/json"}
        token = self._authorization()
        if token:
            headers["Authorization"] = token
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                result = json.loads(response.read(16 * 1024))
            if (not isinstance(result, dict) or result.get("school_id") != school_id
                    or result.get("status") not in ("active", "enrollment_closed", "archived")):
                raise ValueError("invalid school status")
            return result
        except (urllib.error.URLError, TimeoutError, ValueError, TypeError):
            raise IdentityError("학교 운영 상태를 확인할 수 없습니다. 잠시 후 다시 시도해 주세요.",
                                503, "SCHOOL_REGISTRY_UNAVAILABLE") from None
