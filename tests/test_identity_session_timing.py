"""3-c-1 measurement: IdentityService.session logs one timing line only when the logger is enabled.

The real session() runs against a small in-memory Firestore and a fake Auth; nothing reaches Firebase.
"""
import logging
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from cloud import identity as identity_module
from cloud.identity import IdentityError, IdentityService

LOGGER_NAME = "thinkgrow.session_timing"
COOKIE = "synthetic-cookie-value-7f3a"
UID = "uid_synthetic_teacher_91"
TEACHER_ID = "teacher_synthetic_91"
TEACHER_NAME = "가상교사이름"
TEACHER_EMAIL = "synthetic.teacher@example.invalid"
LINE = re.compile(r"^session_check total_ms=\d+ verify_ms=\d+ lookup_ms=\d+ role=teacher ok=1$")


class _Snap:
    def __init__(self, data):
        self._data = dict(data) if data is not None else None
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class _Doc:
    def __init__(self, store, path):
        self.store, self.path = store, path

    def get(self, transaction=None):
        return _Snap(self.store.get(self.path))


class _Collection:
    def __init__(self, store, name):
        self.store, self.name = store, name

    def document(self, doc_id):
        return _Doc(self.store, self.name + "/" + doc_id)


class _Db:
    def __init__(self, store):
        self.store = store

    def collection(self, name):
        return _Collection(self.store, name)


class _Auth:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def verify_session_cookie(self, cookie, check_revoked=True, app=None):
        self.calls.append((cookie, check_revoked, app))
        if self.fail:
            raise ValueError("synthetic revoked cookie " + cookie)
        return {"uid": UID}


def _service(active=True, fail=False):
    service = object.__new__(IdentityService)
    service.app = object()
    service.auth = _Auth(fail=fail)
    service.db = _Db({
        "uidMappings/" + UID: {"role": "teacher", "active": active, "app_user_id": TEACHER_ID},
        "teachers/" + TEACHER_ID: {"active": True, "uid": UID, "name": TEACHER_NAME, "email": TEACHER_EMAIL},
    })
    return service


def _error(callable_, *args):
    try:
        callable_(*args)
    except IdentityError as error:
        return type(error), str(error), error.status, error.code
    raise AssertionError("IdentityError was not raised")


class SessionTimingTests(unittest.TestCase):
    def setUp(self):
        self.logger = logging.getLogger(LOGGER_NAME)
        self.original_level = self.logger.level
        self.addCleanup(self.logger.setLevel, self.original_level)

    def _enable(self):
        self.logger.setLevel(logging.INFO)

    def test_disabled_by_default_returns_profile_and_logs_nothing(self):
        # assertNoLogs would lower the logger level itself, so watch with a plain handler instead.
        service = _service()
        records = []
        handler = logging.Handler()
        handler.emit = records.append
        self.logger.addHandler(handler)
        self.addCleanup(self.logger.removeHandler, handler)
        self.logger.setLevel(logging.WARNING)   # the state outside Cloud Run, whatever this machine's environment is
        self.assertFalse(self.logger.isEnabledFor(logging.INFO))
        profile = service.session(COOKIE)
        self.assertEqual(records, [])
        self.assertEqual(profile, {"id": TEACHER_ID, "role": "teacher", "name": TEACHER_NAME,
                                   "login": TEACHER_EMAIL, "school_id": None, "school_name": None,
                                   "membership_status": "legacy_unassigned"})
        self.assertEqual(service.auth.calls, [(COOKIE, True, service.app)])

    def test_enabled_teacher_success_logs_one_line(self):
        expected = _service().session(COOKIE)
        self._enable()
        service = _service()
        with self.assertLogs(LOGGER_NAME, "INFO") as logs:
            profile = service.session(COOKIE)
        self.assertEqual(profile, expected)
        self.assertEqual(len(logs.records), 1)
        self.assertRegex(logs.records[0].getMessage(), LINE)
        self.assertEqual(service.auth.calls, [(COOKIE, True, service.app)])

    def test_enabled_verify_failure_same_error_and_zero_lookup(self):
        expected = _error(_service(fail=True).session, COOKIE)
        self._enable()
        with self.assertLogs(LOGGER_NAME, "INFO") as logs:
            actual = _error(_service(fail=True).session, COOKIE)
        self.assertEqual(actual, expected)
        self.assertEqual(expected[1:], ("로그인이 만료되었습니다. 다시 로그인해 주세요.", 401, "AUTH_REQUIRED"))
        self.assertEqual(len(logs.records), 1)
        line = logs.records[0].getMessage()
        self.assertTrue(line.endswith(" role=none ok=0"), line)
        self.assertIn(" lookup_ms=0 ", line)

    def test_enabled_inactive_account_same_error_and_not_ok(self):
        expected = _error(_service(active=False).session, COOKIE)
        self._enable()
        with self.assertLogs(LOGGER_NAME, "INFO") as logs:
            actual = _error(_service(active=False).session, COOKIE)
        self.assertEqual(actual, expected)
        self.assertEqual(expected[1:], ("계정이 비활성화되었습니다.", 401, "ACCOUNT_INACTIVE"))
        self.assertEqual(len(logs.records), 1)
        self.assertTrue(logs.records[0].getMessage().endswith(" ok=0"))

    def test_enabled_unknown_role_same_error_and_role_none(self):
        def service():
            made = _service()
            made.db.store["uidMappings/" + UID]["role"] = "visitor\nrole=teacher"
            return made
        expected = _error(service().session, COOKIE)
        self._enable()
        with self.assertLogs(LOGGER_NAME, "INFO") as logs:
            actual = _error(service().session, COOKIE)
        self.assertEqual(actual, expected)
        self.assertEqual(expected[1:], ("계정 역할을 확인할 수 없습니다.", 403, "ACCOUNT_INACTIVE"))
        self.assertEqual(len(logs.records), 1)
        line = logs.records[0].getMessage()
        self.assertTrue(line.endswith(" role=none ok=0"), line)
        self.assertNotIn("\n", line)

    def test_enabled_student_and_school_admin_roles_are_named(self):
        self._enable()
        for role, method, value in (
                ("student", "_student_profile", ({"id": "student_synthetic_3", "role": "student", "name": "가상학생", "login": "s3"}, UID)),
                ("school_admin", "_school_admin_profile", {"id": "admin_synthetic_4", "role": "school_admin", "name": "가상관리자"})):
            service = _service()
            service.db.store["uidMappings/" + UID] = {"role": role, "active": True, "app_user_id": value[0]["id"] if role == "student" else "admin_synthetic_4"}
            with mock.patch.object(IdentityService, method, return_value=value), \
                    self.assertLogs(LOGGER_NAME, "INFO") as logs:
                profile = service.session(COOKIE)
            self.assertEqual(profile["role"], role)
            self.assertEqual(len(logs.records), 1)
            self.assertTrue(logs.records[0].getMessage().endswith(" role=" + role + " ok=1"), logs.records[0].getMessage())

    def test_role_outside_the_three_known_ones_is_written_as_none(self):
        self._enable()
        for profile in ({"role": "owner"}, {"role": "teacher\nok=1"}, {"role": None}, {}, "teacher"):
            with self.assertLogs(LOGGER_NAME, "INFO") as logs:
                identity_module._log_session_timing(0.0, {}, profile)
            self.assertIn(" role=none ", logs.records[0].getMessage())

    def test_the_three_durations_come_from_the_clock_marks(self):
        self._enable()
        ticks = iter([10.0, 10.25, 11.0])   # start, cookie verified, end
        clock = mock.Mock(monotonic=lambda: next(ticks))
        with mock.patch.object(identity_module, "time", clock), self.assertLogs(LOGGER_NAME, "INFO") as logs:
            _service().session(COOKIE)
        self.assertEqual(logs.records[0].getMessage(),
                         "session_check total_ms=1000 verify_ms=250 lookup_ms=750 role=teacher ok=1")
        ticks = iter([20.0, 20.4])          # start, end: the cookie check itself failed
        with mock.patch.object(identity_module, "time", clock), self.assertLogs(LOGGER_NAME, "INFO") as logs:
            _error(_service(fail=True).session, COOKIE)
        self.assertEqual(logs.records[0].getMessage(),
                         "session_check total_ms=400 verify_ms=400 lookup_ms=0 role=none ok=0")

    def test_enabled_empty_cookie_raises_without_logging(self):
        self._enable()
        for empty in ("", None):
            service = _service()
            with self.assertNoLogs(LOGGER_NAME, "DEBUG"):
                actual = _error(service.session, empty)
            self.assertEqual(actual, (IdentityError, "로그인이 필요합니다.", 401, "AUTH_REQUIRED"))
            self.assertEqual(service.auth.calls, [])

    def test_logged_lines_carry_no_identifiers(self):
        self._enable()
        with self.assertLogs(LOGGER_NAME, "INFO") as logs:
            _service().session(COOKIE)
            _error(_service(fail=True).session, COOKIE)
            _error(_service(active=False).session, COOKIE)
        self.assertEqual(len(logs.records), 3)
        for record in logs.records:
            line = record.getMessage()
            for secret in (COOKIE, UID, TEACHER_ID, TEACHER_NAME, TEACHER_EMAIL, "synthetic", "로그인", "비활성"):
                self.assertNotIn(secret, line)

    def test_logging_failure_does_not_change_result(self):
        expected = _service().session(COOKIE)
        self._enable()
        timing_logger = getattr(identity_module, "_SESSION_TIMING", None)
        self.assertIsNotNone(timing_logger)
        with mock.patch.object(timing_logger, "info", side_effect=RuntimeError("log sink down")) as info:
            profile = _service().session(COOKIE)
        self.assertEqual(profile, expected)
        self.assertEqual(info.call_count, 1)

    def test_import_without_k_service_leaves_logger_silent(self):
        # A fresh process without K_SERVICE, so the result does not depend on where the tests run.
        code = ("import logging; import cloud.identity; "
                "l = logging.getLogger('thinkgrow.session_timing'); "
                "print(len(l.handlers), l.isEnabledFor(logging.INFO))")
        env = {key: value for key, value in os.environ.items() if key != "K_SERVICE"}
        result = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, text=True,
                                env=env, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "0 False")

    def test_import_with_k_service_installs_one_stdout_handler(self):
        code = ("import logging, sys; import cloud.identity; "
                "l = logging.getLogger('thinkgrow.session_timing'); "
                "print(len(l.handlers), l.level == logging.INFO, l.propagate, "
                "l.handlers[0].stream is sys.stdout if l.handlers else None)")
        result = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, text=True,
                                env={**os.environ, "K_SERVICE": "synthetic-service"}, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "1 True False True")

    def test_with_k_service_the_line_reaches_stdout(self):
        code = ("import cloud.identity as m\n"
                "m._log_session_timing(m.time.monotonic(), {}, {'role': 'teacher'})\n")
        result = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, text=True,
                                env={**os.environ, "K_SERVICE": "synthetic-service"}, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"^session_check total_ms=\d+ verify_ms=\d+ lookup_ms=0 role=teacher ok=1\n$")
        self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
