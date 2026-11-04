"""Targeted checks that converter job listings use Firestore field queries."""
import unittest
from unittest import mock

from cloud.class_materials_routes import dispatch_class_materials_route
from cloud.conversion_worker import run_next_job
from test_class_materials import MockFirestoreDB


class FakeHandler:
    command = "GET"
    headers = {}

    def __init__(self, path):
        self.path = path
        self.status = None
        self.body = None

    def cookie_value(self):
        return "test-session"

    def send_json(self, status, body):
        self.status = status
        self.body = body


class FakeIdentity:
    def __init__(self, actor):
        self.actor = actor

    def session(self, cookie):
        return self.actor


class FakeService:
    def __init__(self, db):
        self.db = db

    def _teacher(self, actor):
        return None


def call_converter_route(action, actor, db):
    handler = FakeHandler("/api/class-materials/" + action)
    handled = dispatch_class_materials_route(
        handler,
        handler.path,
        settings=mock.Mock(public_origin="https://school.example"),
        identity_provider=lambda: FakeIdentity(actor),
        service_provider=lambda: FakeService(db),
    )
    return handled, handler


class ConverterQueryTests(unittest.TestCase):
    def test_converter_mine_queries_by_owner(self):
        db = MockFirestoreDB()
        collection = db.collection("appConversions")
        collection.document("mine-queued").set(
            {"id": "mine-queued", "owner_id": "me", "status": "queued"}
        )
        collection.document("mine-ready").set(
            {"id": "mine-ready", "owner_id": "me", "status": "ready"}
        )
        collection.document("other-ready").set(
            {"id": "other-ready", "owner_id": "other", "status": "ready"}
        )

        handled, handler = call_converter_route(
            "converter/mine", {"id": "me", "role": "teacher"}, db
        )

        self.assertTrue(handled)
        self.assertEqual(handler.status, 200)
        self.assertEqual(
            {job["id"] for job in handler.body["jobs"]},
            {"mine-queued", "mine-ready"},
        )
        self.assertIn(("owner_id", "==", "me"), collection.query_calls)
        self.assertFalse(
            any(field == "status" for field, _, _ in collection.query_calls)
        )

    def test_converter_pending_excludes_own_and_non_ready(self):
        db = MockFirestoreDB()
        collection = db.collection("appConversions")
        collection.document("other-ready").set(
            {"id": "other-ready", "owner_id": "other", "status": "ready"}
        )
        collection.document("mine-ready").set(
            {"id": "mine-ready", "owner_id": "me", "status": "ready"}
        )
        collection.document("other-queued").set(
            {"id": "other-queued", "owner_id": "other", "status": "queued"}
        )
        collection.document("other-failed").set(
            {"id": "other-failed", "owner_id": "other", "status": "failed"}
        )

        handled, handler = call_converter_route(
            "converter/pending", {"id": "me", "role": "teacher"}, db
        )

        self.assertTrue(handled)
        self.assertEqual(handler.status, 200)
        self.assertEqual([job["id"] for job in handler.body["jobs"]], ["other-ready"])
        self.assertIn(("status", "==", "ready"), collection.query_calls)
        self.assertFalse(any(op == "!=" for _, op, _ in collection.query_calls))

    def test_worker_queries_only_runnable_statuses(self):
        db = MockFirestoreDB()
        collection = db.collection("appConversions")
        collection.document("ready").set(
            {"id": "ready", "status": "ready", "created_at": "2026-01-01"}
        )
        collection.document("failed").set(
            {"id": "failed", "status": "failed", "created_at": "2026-01-02"}
        )
        collection.document("oldest-queued").set(
            {"id": "oldest-queued", "status": "queued", "created_at": "2026-01-03"}
        )
        collection.document("newer-queued").set(
            {"id": "newer-queued", "status": "queued", "created_at": "2026-01-04"}
        )
        collection.document("awaiting-build").set(
            {"id": "awaiting-build", "status": "awaiting_build", "created_at": "2026-01-05"}
        )
        converter = mock.Mock(db=db)

        with mock.patch("cloud.conversion_worker.run_job") as run_job:
            run_next_job(converter)

        run_job.assert_called_once()
        self.assertEqual(run_job.call_args.args[0], converter)
        self.assertEqual(run_job.call_args.args[1]["id"], "oldest-queued")
        self.assertIn(
            ("status", "in", ["queued", "awaiting_build"]),
            collection.query_calls,
        )


if __name__ == "__main__":
    unittest.main()
