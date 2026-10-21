"""Synthetic-only tests for the short-lived multi-device diagnostic service."""
from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from cloud.identity import IdentityError
from cloud.network_diagnostics import NetworkDiagnosticsService
from cloud.network_diagnostics_routes import dispatch_network_diagnostics_route


class Snapshot:
    def __init__(self, ref, data):
        self.reference, self._data = ref, data
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class FakeDocument:
    def __init__(self, db, path):
        self.db, self.path = db, path

    def get(self, transaction=None):
        data = self.db.rows.get(self.path)
        return Snapshot(self, data)

    def create(self, data):
        if self.path in self.db.rows:
            raise RuntimeError("already exists")
        self.db.rows[self.path] = dict(data)

    def set(self, data, merge=False):
        self.db.rows[self.path] = {**self.db.rows.get(self.path, {}), **data} if merge else dict(data)

    def update(self, data):
        if self.path not in self.db.rows:
            raise RuntimeError("missing document")
        self.db.rows[self.path].update(data)

    def delete(self):
        self.db.rows.pop(self.path, None)

    def collection(self, name):
        return FakeCollection(self.db, self.path + "/" + name)


class FakeQuery:
    def __init__(self, collection, key=None, value=None):
        self.collection, self.key, self.value = collection, key, value

    def where(self, key, operator, value):
        if operator != "==":
            raise AssertionError("test fake supports equality only")
        return FakeQuery(self.collection, key, value)

    def stream(self):
        collection = getattr(self, "collection", self)
        prefix = collection.path + "/"
        key, value = getattr(self, "key", None), getattr(self, "value", None)
        rows = []
        for path, data in list(collection.db.rows.items()):
            if path.startswith(prefix) and "/" not in path[len(prefix):]:
                if key is None or data.get(key) == value:
                    rows.append(Snapshot(FakeDocument(collection.db, path), data))
        return rows


class FakeCollection(FakeQuery):
    def __init__(self, db, path):
        self.db, self.path = db, path

    def document(self, ident):
        return FakeDocument(self.db, self.path + "/" + ident)

    def where(self, key, operator, value):
        if operator != "==":
            raise AssertionError("test fake supports equality only")
        return FakeQuery(self, key, value)


class FakeTransaction:
    def create(self, ref, data):
        ref.create(data)

    def update(self, ref, data):
        ref.update(data)


class FakeDB:
    def __init__(self):
        self.rows = {}

    def collection(self, name):
        return FakeCollection(self, name)

    def transaction(self):
        return FakeTransaction()


class FakeIdentity:
    def __init__(self, db):
        self.db = db

    @property
    def _transactional(self):
        return lambda function: function

    @staticmethod
    def _teacher_profile(uid):
        if uid != "synthetic-uid":
            raise AssertionError("unexpected account")


class FakeHandler:
    def __init__(self, command, path, payload=None, origin="https://school.invalid"):
        self.command, self.path = command, path
        self.headers = {"Origin": origin}
        self.payload, self.response = payload, None

    def read_json(self, _limit):
        return self.payload

    def cookie_value(self):
        return "teacher-session"

    def send_json(self, status, value):
        self.response = (status, value)

    def identity_error(self, error):
        self.response = (getattr(error, "status", 503), {"code": getattr(error, "code", "ERROR")})


def report():
    return {name: {"count": 3, "failures": 0, "samples_ms": [10, 12, 11]}
            for name in ("health", "ready", "api")}


class NetworkDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeDB()
        self.db.collection("teachers").document("teacher-a").set({"uid": "synthetic-uid"})
        self.db.collection("teachers").document("teacher-b").set({"uid": "synthetic-uid"})
        self.service = NetworkDiagnosticsService(FakeIdentity(self.db))
        self.actor = {"id": "teacher-a", "role": "teacher"}
        self.other = {"id": "teacher-b", "role": "teacher"}
        self.start = datetime(2026, 10, 21, tzinfo=timezone.utc)

    def test_bounded_synthetic_multi_device_run_and_explicit_cleanup(self):
        with patch("cloud.network_diagnostics._now", return_value=self.start):
            created = self.service.create(self.actor, {"max_devices": 2})
            with self.assertRaises(IdentityError) as active:
                self.service.create(self.actor, {"max_devices": 2})
            self.assertEqual(active.exception.code, "DIAGNOSTIC_ACTIVE_RUN")
            a = self.service.join({"run_id": created["run_id"], "join_token": created["join_token"], "device_type": "pc"})
            b = self.service.join({"run_id": created["run_id"], "join_token": created["join_token"], "device_type": "phone"})
            with self.assertRaises(IdentityError) as capped:
                self.service.join({"run_id": created["run_id"], "join_token": created["join_token"], "device_type": "tablet"})
            self.assertEqual(capped.exception.code, "DIAGNOSTIC_CAP_REACHED")
        later = self.start + timedelta(seconds=91)
        with patch("cloud.network_diagnostics._now", return_value=later):
            payload_a = {key: a[key] for key in ("run_id", "participant_id", "participant_token")}
            payload_b = {key: b[key] for key in ("run_id", "participant_id", "participant_token")}
            self.assertEqual(self.service.ping(payload_a)["source"], "synthetic_network_probe")
            for _ in range(2):
                self.service.ping(payload_a)
            with self.assertRaises(IdentityError) as limited:
                self.service.ping(payload_a)
            self.assertEqual(limited.exception.code, "DIAGNOSTIC_PING_LIMIT")
            self.service.report({**payload_a, "results": report()})
            self.service.report({**payload_b, "results": report()})
            status = self.service.status(self.actor, created["run_id"])
            self.assertEqual(status["state"], "complete")
            self.assertEqual(status["participant_count"], 2)
            self.assertTrue(all(row["reported"] for row in status["reports"]))
            with self.assertRaises(IdentityError) as wrong_owner:
                self.service.status(self.other, created["run_id"])
            self.assertEqual(wrong_owner.exception.code, "DIAGNOSTIC_OWNER_MISMATCH")
            deleted = self.service.close(self.actor, {"run_id": created["run_id"]})
            self.assertEqual(deleted["deleted_reports"], 2)
            self.assertFalse(self.db.collection("networkDiagnosticRuns").document(created["run_id"]).get().exists)

    def test_invalid_targets_tokens_and_report_payloads_are_rejected(self):
        with patch("cloud.network_diagnostics._now", return_value=self.start):
            with self.assertRaises(IdentityError):
                self.service.create(self.actor, {"max_devices": 36})
            created = self.service.create(self.actor, {"max_devices": 2})
            with self.assertRaises(IdentityError) as invalid:
                self.service.join({"run_id": created["run_id"], "join_token": "x" * 43, "device_type": "pc"})
            self.assertEqual(invalid.exception.code, "DIAGNOSTIC_TOKEN_INVALID")
            with self.assertRaises(IdentityError):
                self.service._clean_report({**report(), "student_name": "합성 이름"})
            bad = report(); bad["api"]["samples_ms"] = [1, float("inf"), 2]
            with self.assertRaises(IdentityError):
                self.service._clean_report(bad)

    def test_public_join_requires_exact_origin_and_never_uses_teacher_session(self):
        calls=[]
        class PublicService:
            def join(self, payload):
                calls.append(payload)
                return {"joined": True}
        settings=type("Settings",(),{"public_origin":"https://school.invalid"})()
        forbidden=FakeHandler("POST","/api/essay/network-test-join",{"synthetic":True},"https://evil.invalid")
        self.assertTrue(dispatch_network_diagnostics_route(forbidden,forbidden.path,settings=settings,
            identity_provider=lambda: (_ for _ in ()).throw(AssertionError("public join used identity")),
            service_provider=lambda: PublicService()))
        self.assertEqual(forbidden.response[0],403)
        allowed=FakeHandler("POST","/api/essay/network-test-join",{"synthetic":True})
        self.assertTrue(dispatch_network_diagnostics_route(allowed,allowed.path,settings=settings,
            identity_provider=lambda: (_ for _ in ()).throw(AssertionError("public join used identity")),
            service_provider=lambda: PublicService()))
        self.assertEqual(allowed.response,(200,{"joined":True}))
        self.assertEqual(calls,[{"synthetic":True}])


if __name__ == "__main__":
    unittest.main()
