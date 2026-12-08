"""Public school applications forwarded to the operator registry (synthetic).

The registry is a fake bridge that records what would be sent; no Firebase
project, real school or real person is involved.
"""
import unittest
from pathlib import Path
from types import SimpleNamespace

from cloud.identity import IdentityError
from cloud.identity_routes import dispatch_identity_route
from cloud.school_enrollment import SchoolEnrollmentService
from test_school_admin_dashboard import MockFirestore, MockHandler, make_identity

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://synthetic.example.invalid"


class FakeBridge:
    def __init__(self, error=None):
        self.calls = []
        self.error = error

    def submit_school_application(self, payload):
        self.calls.append(dict(payload))
        if self.error is not None:
            raise self.error
        return {"application_id": "sapp_synthetic", "status": "pending"}


def payload(**changes):
    body = {"school_name": " 합성초등학교 ", "region": "합성시", "applicant_name": "합성 교감",
            "applicant_email": " Head@Example.Invalid "}
    body.update(changes)
    return {key: value for key, value in body.items() if value is not None}


def make_service(bridge=None):
    identity = make_identity(MockFirestore())
    identity.settings = SimpleNamespace(admin_api_url="", mode="emulator")
    service = SchoolEnrollmentService(identity)
    service.admin = bridge
    return service


class SchoolApplicationServiceTests(unittest.TestCase):
    def test_valid_application_is_forwarded_cleaned(self):
        bridge = FakeBridge()
        result = make_service(bridge).submit_school_application(payload(institution_code="B100-01"), "198.51.100.7")
        self.assertEqual(result, {"status": "pending"})
        self.assertEqual(bridge.calls, [{
            "school_name": "합성초등학교", "region": "합성시", "applicant_name": "합성 교감",
            "applicant_email": "head@example.invalid", "institution_code": "B100-01",
        }])

    def test_empty_institution_code_is_dropped(self):
        bridge = FakeBridge()
        make_service(bridge).submit_school_application(payload(institution_code=""), "198.51.100.7")
        self.assertNotIn("institution_code", bridge.calls[0])

    def test_invalid_input_is_rejected_before_the_registry(self):
        bridge = FakeBridge()
        service = make_service(bridge)
        cases = [
            payload(applicant_email="not-an-email"),
            payload(school_name="   "),
            payload(region="가" * 81),
            payload(institution_code="<script>"),
            payload(password="synthetic"),
            payload(extra="x"),
            payload(applicant_name=None),
            payload(applicant_name=7),
        ]
        for body in cases:
            with self.subTest(body=body):
                with self.assertRaises(IdentityError) as raised:
                    service.submit_school_application(body, "198.51.100.7")
                self.assertEqual(raised.exception.status, 400)
        self.assertEqual(bridge.calls, [])

    def test_without_the_registry_the_service_is_unavailable(self):
        with self.assertRaises(IdentityError) as raised:
            make_service(None).submit_school_application(payload(), "198.51.100.7")
        self.assertEqual((raised.exception.status, raised.exception.code), (503, "ENROLLMENT_UNAVAILABLE"))

    def test_rate_limits_per_address_and_email(self):
        bridge = FakeBridge()
        service = make_service(bridge)
        for index in range(3):
            service.submit_school_application(payload(), "198.51.100.7")
        with self.assertRaises(IdentityError) as raised:
            service.submit_school_application(payload(), "198.51.100.8")
        self.assertEqual(raised.exception.status, 429)
        for index in range(2):
            service.submit_school_application(payload(applicant_email=f"other{index}@example.invalid"),
                                              "198.51.100.7")
        with self.assertRaises(IdentityError) as raised:
            service.submit_school_application(payload(applicant_email="new@example.invalid"), "198.51.100.7")
        self.assertEqual(raised.exception.status, 429)
        self.assertEqual(len(bridge.calls), 5)
        stored = [doc.to_dict() for doc in service.db.collection("publicSignupRateLimits").stream()]
        text = repr(stored)
        self.assertNotIn("198.51.100", text)
        self.assertNotIn("example.invalid", text)

    def test_registry_conflict_is_passed_on(self):
        bridge = FakeBridge(IdentityError("이 이메일로 검토 중인 학교 신청이 이미 있습니다.", 409,
                                          "ENROLLMENT_CONFLICT"))
        with self.assertRaises(IdentityError) as raised:
            make_service(bridge).submit_school_application(payload(), "198.51.100.7")
        self.assertEqual(raised.exception.status, 409)


class Handler(MockHandler):
    client_address = ("198.51.100.7", 40000)


class SchoolApplicationRouteTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        test = self

        class Identity:
            def submit_school_application(self, body, remote_addr):
                test.calls.append((body, remote_addr))
                return {"status": "pending"}

        self.identity = Identity()
        self.settings = SimpleNamespace(public_origin=ORIGIN, mode="cloud")

    def call(self, origin=ORIGIN, method="POST"):
        handler = Handler(method, "/api/essay/school-applications", {"Origin": origin}, payload())
        handled = dispatch_identity_route(handler, "/api/essay/school-applications",
                                          settings=self.settings, identity_provider=lambda: self.identity)
        return handled, handler

    def test_post_is_accepted(self):
        handled, handler = self.call()
        self.assertTrue(handled)
        self.assertEqual((handler.status, handler.response), (202, {"status": "pending"}))
        self.assertEqual(self.calls[0][1], "198.51.100.7")

    def test_other_origin_is_refused(self):
        handled, handler = self.call(origin="https://elsewhere.example.invalid")
        self.assertEqual(handler.status, 403)
        self.assertEqual(self.calls, [])

    def test_get_is_not_handled(self):
        handled, handler = self.call(method="GET")
        self.assertFalse(handled)


class SchoolApplicationPageTests(unittest.TestCase):
    def test_page_posts_to_the_route_and_asks_no_password(self):
        html = (ROOT / "cloud/site/school-apply.html").read_text(encoding="utf-8")
        script = (ROOT / "cloud/site/school-apply.js").read_text(encoding="utf-8")
        self.assertIn('src="/school-apply.js"', html)
        self.assertNotIn('type="password"', html)
        self.assertIn('"/api/essay/school-applications"', script)
        self.assertNotIn("localStorage", script)
        self.assertNotIn("sessionStorage", script)
        for name in ("school_name", "region", "applicant_name", "applicant_email", "institution_code"):
            self.assertIn(f'name="{name}"', html)

    def test_public_pages_link_to_the_application(self):
        # D-3a: the landing page uses the short entrance (a Hosting redirect).
        self.assertIn('href="/school/apply"',
                      (ROOT / "cloud/site/index.html").read_text(encoding="utf-8"))
        self.assertIn('href="/school-apply.html"',
                      (ROOT / "cloud/site/school-admin.html").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
