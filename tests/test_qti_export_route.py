"""Route-level tests for the binary QTI 3.0 export endpoint (no server/network)."""
import unittest

from cloud.identity import IdentityError
from cloud.learning_routes import dispatch_learning_route


class _Handler:
    def __init__(self, command="GET", path="/api/essay/qti-export?problem_id=prob_1"):
        self.command = command
        self.path = path
        self.headers = {}
        self.reply_args = None
        self.error = None

    def cookie_value(self):
        return "synthetic-session"

    def reply(self, status, body, content_type="application/json", headers=()):
        self.reply_args = (status, body, content_type, tuple(headers))

    def identity_error(self, error):
        self.error = error

    def send_json(self, status, value, headers=()):
        self.reply(status, value, headers=headers)


class _Identity:
    def __init__(self, error=None):
        self.error = error

    def session(self, cookie):
        if self.error:
            raise self.error
        return {"id": "t_alice", "role": "teacher"}


class _Learning:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.calls = []

    def export_qti3_package(self, actor, problem_id):
        self.calls.append((actor, problem_id))
        if self.error:
            raise self.error
        return self.result


def _dispatch(handler, learning, identity=None):
    return dispatch_learning_route(
        handler, "/api/essay/qti-export",
        settings=type("Settings", (), {"public_origin": "https://cloud.example"})(),
        identity_provider=lambda: identity or _Identity(),
        learning_provider=lambda: learning,
    )


class QtiExportRouteTests(unittest.TestCase):
    def test_get_returns_zip_with_attachment_and_unverified_header(self):
        result = {
            "data": b"PK\x03\x04synthetic",
            "filename": "thinkgrow-qti3-prob_1.zip",
            "format": "QTI 3.0",
            "lms_import_verified": False,
        }
        handler, learning = _Handler(), _Learning(result)
        self.assertTrue(_dispatch(handler, learning))
        status, body, content_type, headers = handler.reply_args
        self.assertEqual(status, 200)
        self.assertEqual(body, result["data"])
        self.assertEqual(content_type, "application/zip")
        header_map = {name.lower(): value for name, value in headers}
        self.assertIn("attachment", header_map["content-disposition"])
        self.assertIn("thinkgrow-qti3-prob_1.zip", header_map["content-disposition"])
        self.assertEqual(header_map["cache-control"], "private, no-store")
        self.assertEqual(header_map["x-thinkgrow-lms-import-verified"], "false")
        self.assertEqual(learning.calls[0][1], "prob_1")

    def test_non_get_method_is_not_handled(self):
        handler, learning = _Handler(command="POST"), _Learning({})
        self.assertFalse(_dispatch(handler, learning))
        self.assertEqual(learning.calls, [])

    def test_authorization_error_is_reported_without_binary_body(self):
        handler = _Handler()
        error = IdentityError("본인이 작성한 문제만 내보낼 수 있습니다.", 403, "PROBLEM_ACCESS_DENIED")
        self.assertTrue(_dispatch(handler, _Learning(error=error)))
        self.assertIs(handler.error, error)
        self.assertIsNone(handler.reply_args)

    def test_unauthenticated_request_is_rejected(self):
        handler = _Handler()
        error = IdentityError("로그인이 필요합니다.", 401, "UNAUTHENTICATED")
        self.assertTrue(_dispatch(handler, _Learning({}), identity=_Identity(error)))
        self.assertIs(handler.error, error)
        self.assertIsNone(handler.reply_args)


if __name__ == "__main__":
    unittest.main()
