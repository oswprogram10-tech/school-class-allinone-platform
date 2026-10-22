"""Isolated checks for the authenticated, minimal admin-to-teacher directory."""
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from cloud.admin_directory_routes import dispatch_admin_directory_route
from cloud.config import Settings
from cloud.identity import IdentityError
from cloud.internal_service_auth import require_admin_directory_service


class _Snapshot:
    exists = True

    def to_dict(self):
        return {"uid": "synthetic-uid", "email": "teacher@example.invalid", "active": True}


class _Identity:
    app = object()
    auth = SimpleNamespace(get_user=lambda uid, app: SimpleNamespace(
        disabled=False, email="teacher@example.invalid"), UserNotFoundError=type("NotFound", (Exception,), {}))
    db = SimpleNamespace(collection=lambda name: SimpleNamespace(
        document=lambda key: SimpleNamespace(get=lambda: _Snapshot())))

    @staticmethod
    def _teacher_profile(uid):
        assert uid == "synthetic-uid"
        return {"name": "합성 교사", "login": "teacher@example.invalid", "role": "teacher"}


class _Handler:
    command = "GET"
    headers = {}
    result = None

    def send_json(self, status, body):
        self.result = (status, body)


class AdminDirectoryTests(unittest.TestCase):
    def test_emulator_route_returns_only_minimal_identity_fields(self):
        handler = _Handler()
        handled = dispatch_admin_directory_route(
            handler, "/api/internal/admin/teachers/teacher-123", settings=Settings.load({}),
            identity_provider=_Identity)
        self.assertTrue(handled)
        self.assertEqual(handler.result[0], 200)
        self.assertEqual(set(handler.result[1]), {"teacher_id", "uid", "name", "email", "active"})
        self.assertTrue(handler.result[1]["active"])

    def test_cloud_route_fails_closed_without_oidc_configuration(self):
        settings = Settings.load({"THINKGROW_ENV": "cloud", "GCLOUD_PROJECT": "synthetic-project",
                                  "THINKGROW_PUBLIC_ORIGIN": "https://example.invalid"})
        handler = _Handler()
        dispatch_admin_directory_route(
            handler, "/api/internal/admin/teachers/teacher-123", settings=settings,
            identity_provider=_Identity)
        self.assertEqual(handler.result[0], 503)
        self.assertEqual(handler.result[1]["code"], "ADMIN_DIRECTORY_UNAVAILABLE")

    def test_oidc_checks_audience_and_allowlisted_email(self):
        settings = Settings.load({
            "THINKGROW_ENV": "cloud", "GCLOUD_PROJECT": "synthetic-project",
            "THINKGROW_PUBLIC_ORIGIN": "https://example.invalid",
            "THINKGROW_SERVICE_URL": "https://api.example.invalid",
            "THINKGROW_ADMIN_SERVICE_ACCOUNT_EMAIL": "admin@synthetic-project.iam.gserviceaccount.com",
        })
        claims = {"email": settings.admin_service_account_email, "email_verified": True, "sub": "123"}
        with patch("google.oauth2.id_token.verify_oauth2_token", return_value=claims) as verify:
            require_admin_directory_service("Bearer synthetic", settings)
        self.assertEqual(verify.call_args.kwargs["audience"], settings.service_url)
        with patch("google.oauth2.id_token.verify_oauth2_token", return_value={
                "email": "other@synthetic-project.iam.gserviceaccount.com",
                "email_verified": True, "sub": "123"}):
            with self.assertRaisesRegex(IdentityError, "허용된 관리자"):
                require_admin_directory_service("Bearer synthetic", settings)


if __name__ == "__main__":
    unittest.main()
