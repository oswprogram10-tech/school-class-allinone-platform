"""Offline contract tests for the authenticated legacy-route adapter."""
import re
import unittest
from types import SimpleNamespace

from cloud.classroom_diagnostics import ClassroomDiagnosticsService
from cloud.classroom_diagnostic_routes import dispatch_classroom_diagnostic_route
from cloud.identity import IdentityError


class FakeIdentity:
    def session(self, cookie):
        return {"id": "synthetic-student", "role": "student"}


class FakeService:
    def __init__(self):
        self.submissions = []
        self.messages = []
        self.polls = []

    def submit(self, actor, payload):
        self.submissions.append((actor, payload))
        return {"accepted": True, "event_id": 7}

    def message(self, actor, payload):
        self.messages.append((actor, payload))
        return {"event_id": 8}

    def get_events(self, actor, class_id, session_id, since):
        self.polls.append((actor, class_id, session_id, since))
        return {"events": [{"id": 4, "type": "SESSION_ENDED"}], "next_cursor": 4}


class FakeHandler:
    def __init__(self, command, path, payload=None, origin="https://example.invalid"):
        self.command = command
        self.path = path
        self._payload = payload
        self.headers = {"Origin": origin} if origin else {}
        self.response = None
        self.identity_error_value = None

    def cookie_value(self):
        return "synthetic-session"

    def read_json(self, limit):
        self.read_limit = limit
        return self._payload

    def send_json(self, status, body):
        self.response = status, body

    def identity_error(self, error):
        self.identity_error_value = error


class ClassroomDiagnosticRouteTests(unittest.TestCase):
    def setUp(self):
        self.service = FakeService()
        self.settings = type("Settings", (), {"public_origin": "https://example.invalid"})()

    def dispatch(self, handler, path):
        return dispatch_classroom_diagnostic_route(
            handler, path, settings=self.settings,
            identity_provider=FakeIdentity, service_provider=lambda: self.service)

    def test_legacy_student_message_is_mapped_to_server_identity_and_idempotent_key(self):
        payload = {"type": "STUDENT_SUBMIT", "class_id": "class-a", "session_id": "session-a",
                   "report": {"student_submission": "합성 답안"},
                   "student_id": "spoofed", "student_name": "위조", "scores": {"x": 100}}
        first = FakeHandler("POST", "/api/message", payload)
        self.assertTrue(self.dispatch(first, "/api/message"))
        self.assertEqual(first.response[0], 200)
        actor, translated = self.service.submissions[-1]
        self.assertEqual(actor["id"], "synthetic-student")
        self.assertEqual(translated["answer"], "합성 답안")
        self.assertEqual(len(translated["request_id"]), 32)
        self.assertRegex(translated["request_id"], re.compile(r"^[a-f0-9]{32}$"))
        self.assertNotIn("scores", translated)
        self.assertNotIn("student_name", translated)

        retry = FakeHandler("POST", "/api/message", payload)
        self.assertTrue(self.dispatch(retry, "/api/message"))
        self.assertEqual(self.service.submissions[-1][1]["request_id"], translated["request_id"])

    def test_legacy_poll_is_scoped_and_keeps_cursor_response_shape(self):
        handler = FakeHandler("GET", "/api/poll?class_id=class-a&session_id=session-a&since=3")
        self.assertTrue(self.dispatch(handler, "/api/poll"))
        self.assertEqual(self.service.polls[0][1:], ("class-a", "session-a", "3"))
        self.assertEqual(handler.response, (200, {
            "messages": [{"id": 4, "type": "SESSION_ENDED"}], "next_cursor": 4}))

    def test_legacy_write_rejects_wrong_origin(self):
        handler = FakeHandler("POST", "/api/message", {"type": "CHANGE_SUBJECT"}, "https://attacker.invalid")
        self.assertTrue(self.dispatch(handler, "/api/message"))
        self.assertEqual(handler.response[0], 403)
        self.assertEqual(self.service.messages, [])

    def test_unrelated_route_is_not_claimed(self):
        handler = FakeHandler("GET", "/api/game/status")
        self.assertFalse(self.dispatch(handler, "/api/game/status"))


class ClassroomDiagnosticAuthorizationTests(unittest.TestCase):
    def test_teacher_must_be_authorized_for_every_subject_in_session_history(self):
        service = ClassroomDiagnosticsService(SimpleNamespace(db=None))
        checked = []

        def authorize(actor, class_id, action="read", subject=None):
            checked.append(subject)
            if subject == "science":
                raise IdentityError("subject denied", 403, "CLASS_ACCESS_DENIED")
            return {"id": class_id}

        service._authorize_teacher = authorize
        with self.assertRaises(IdentityError):
            service._authorize_teacher_session(
                {"id": "teacher-a"}, "class-a",
                {"subject_code": "science", "subject_history": ["math", "science"]}, "read")
        self.assertEqual(checked, ["math", "science"])


if __name__ == "__main__":
    unittest.main()
