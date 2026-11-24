"""MENU-M13: teachers turn on the digest with the verified login address, no code."""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cloud.identity import IdentityError
from cloud.notifications import NotificationService, _owner_key
from cloud.notifications_routes import ROUTES, dispatch_notifications_route


class Snap:
    def __init__(self, data):
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class Doc:
    def __init__(self, store, name, doc_id):
        self.store, self.key = store, (name, doc_id)

    def get(self, **_):
        return Snap(self.store.get(self.key))

    def set(self, data, merge=False):
        if merge and self.key in self.store:
            self.store[self.key].update(data)
        else:
            self.store[self.key] = dict(data)

    def delete(self):
        self.store.pop(self.key, None)


class Coll:
    def __init__(self, store, name):
        self.store, self.name = store, name

    def document(self, doc_id):
        return Doc(self.store, self.name, doc_id)

    def where(self, *a, **k):
        return self

    def limit(self, *a):
        return self

    def stream(self):
        return []


class Db:
    def __init__(self):
        self.store = {}

    def collection(self, name):
        return Coll(self.store, name)


class Auth:
    def __init__(self, user, error=None):
        self.user, self.error, self.calls = user, error, []

    def get_user(self, uid, app=None):
        self.calls.append(uid)
        if self.error:
            raise self.error
        return self.user


MAIL_ENV = {"THINKGROW_MAIL_HOST": "h", "THINKGROW_MAIL_USERNAME": "u",
            "THINKGROW_MAIL_PASSWORD": "p", "THINKGROW_MAIL_FROM": "from@example.com"}
GOOD = {"email_consent": True, "email_digest_enabled": True}
TEACHER = {"role": "teacher", "id": "t1"}


def make(user=None, error=None):
    db = Db()
    db.store[("teachers", "t1")] = {"uid": "uid1", "active": True}
    if user is None:
        user = SimpleNamespace(email="Teach@example.com", email_verified=True)
    auth = Auth(user, error)
    identity = SimpleNamespace(db=db, auth=auth, app=object())
    return NotificationService(identity), db, auth


def settings_rows(db):
    return [key for key in db.store if key[0] == "notificationSettings"]


class UseAccountEmailTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, MAIL_ENV, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop("THINKGROW_NOTIFICATION_OTP_PEPPER", None)

    def test_verified_login_address_turns_on_digest_without_mail(self):
        service, db, auth = make()
        challenge_key = ("notificationEmailChallenges", _owner_key(TEACHER))
        db.store[challenge_key] = {"email": "old@example.com"}
        service._send_email = mock.Mock()
        result = service.use_account_email(TEACHER, {**GOOD, "email": "evil@example.com"})
        service._send_email.assert_not_called()
        row = db.store[("notificationSettings", _owner_key(TEACHER))]
        self.assertTrue(row["email_verified"])
        self.assertEqual(row["verified_email"], "Teach@example.com")
        self.assertEqual(row["email_verified_by"], "account")
        self.assertTrue(row["email_digest_enabled"] and row["email_consent"])
        self.assertNotIn(challenge_key, db.store)
        self.assertTrue(result["email_verified"])
        self.assertEqual(result["email_masked"], "T•••@example.com")
        self.assertEqual(auth.calls, ["uid1"])

    def test_unverified_account_is_409_and_settings_unchanged(self):
        service, db, _ = make(SimpleNamespace(email="a@example.com", email_verified=False))
        with self.assertRaises(IdentityError) as ctx:
            service.use_account_email(TEACHER, GOOD)
        self.assertEqual((ctx.exception.status, ctx.exception.code), (409, "ACCOUNT_EMAIL_NOT_VERIFIED"))
        self.assertEqual(settings_rows(db), [])

    def test_empty_or_bad_address_is_409(self):
        for address in ("", None, "not-an-email"):
            service, db, _ = make(SimpleNamespace(email=address, email_verified=True))
            with self.assertRaises(IdentityError) as ctx:
                service.use_account_email(TEACHER, GOOD)
            self.assertEqual(ctx.exception.code, "ACCOUNT_EMAIL_NOT_VERIFIED")
            self.assertEqual(settings_rows(db), [])

    def test_consent_and_digest_required_and_mail_config(self):
        service, db, _ = make()
        cases = (
            ({"email_digest_enabled": True}, "EMAIL_CONSENT_REQUIRED"),
            ({"email_consent": "true", "email_digest_enabled": True}, "EMAIL_CONSENT_REQUIRED"),
            ({"email_consent": True}, "EMAIL_DIGEST_CONSENT_REQUIRED"),
            ({"email_consent": True, "email_digest_enabled": False}, "EMAIL_DIGEST_CONSENT_REQUIRED"),
            (None, "EMAIL_CONSENT_REQUIRED"),
        )
        for payload, code in cases:
            with self.assertRaises(IdentityError) as ctx:
                service.use_account_email(TEACHER, payload)
            self.assertEqual((ctx.exception.status, ctx.exception.code), (400, code))
        with mock.patch.dict(os.environ, {"THINKGROW_MAIL_HOST": ""}):
            with self.assertRaises(IdentityError) as ctx:
                service.use_account_email(TEACHER, GOOD)
            self.assertEqual((ctx.exception.status, ctx.exception.code), (503, "EMAIL_NOT_CONFIGURED"))
        self.assertEqual(settings_rows(db), [])

    def test_student_and_guardian_are_403(self):
        for role in ("student", "guardian", None):
            service, db, auth = make()
            with self.assertRaises(IdentityError) as ctx:
                service.use_account_email({"role": role, "id": "x1"}, GOOD)
            self.assertEqual((ctx.exception.status, ctx.exception.code), (403, "ACCESS_DENIED"))
            self.assertEqual(auth.calls, [])
            self.assertEqual(settings_rows(db), [])

    def test_lookup_failure_is_503_and_settings_unchanged(self):
        service, db, _ = make(error=RuntimeError("down"))
        with self.assertRaises(IdentityError) as ctx:
            service.use_account_email(TEACHER, GOOD)
        self.assertEqual((ctx.exception.status, ctx.exception.code), (503, "ACCOUNT_LOOKUP_FAILED"))
        self.assertEqual(settings_rows(db), [])
        service, db, _ = make()
        db.store.pop(("teachers", "t1"))
        with self.assertRaises(IdentityError) as ctx:
            service.use_account_email(TEACHER, GOOD)
        self.assertEqual(ctx.exception.code, "ACCOUNT_LOOKUP_FAILED")

    def test_route_is_post_only_with_origin_check(self):
        path = "/api/essay/notifications/email-use-account"
        self.assertEqual(ROUTES[path], "email-use-account")
        sent = []

        class Handler:
            def __init__(self, command, origin):
                self.command, self.headers = command, {"Origin": origin}

            def send_json(self, status, body):
                sent.append((status, body.get("code") or body.get("email_verified")))

            def cookie_value(self):
                return "c"

            def read_json(self, limit):
                return dict(GOOD)

            def identity_error(self, error):
                sent.append((error.status, error.code))

        settings = SimpleNamespace(public_origin="https://ok.example")
        common = dict(settings=settings, identity_provider=None, guardian_provider=None, notification_provider=None)
        dispatch_notifications_route(Handler("GET", ""), path, **common)
        dispatch_notifications_route(Handler("POST", "https://evil.example"), path, **common)
        self.assertEqual(sent[0][0], 405)
        self.assertEqual(sent[1], (403, "ORIGIN_REJECTED"))
        service, _, _ = make()
        identity = SimpleNamespace(session=lambda cookie: TEACHER)
        dispatch_notifications_route(Handler("POST", "https://ok.example"), path, settings=settings,
                                     identity_provider=lambda: identity, guardian_provider=None,
                                     notification_provider=lambda: service)
        self.assertEqual(sent[2], (200, True))


if __name__ == "__main__":
    unittest.main()
