"""B05 pagination against an isolated local Firestore emulator and synthetic data."""
import os
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from cloud.school_admin import SchoolAdminDashboardService


@unittest.skipUnless(
    os.environ.get("FIRESTORE_EMULATOR_HOST") in {"127.0.0.1:8085", "localhost:8085"}
    and os.environ.get("GCLOUD_PROJECT", "").startswith("demo-"),
    "requires the local demo Firestore emulator",
)
class SchoolAdminFirestoreEmulatorTests(unittest.TestCase):
    def setUp(self):
        from google.cloud import firestore
        self.db = firestore.Client(project=os.environ["GCLOUD_PROJECT"])
        self.prefix = "synthetic-b05-" + uuid.uuid4().hex
        self.class_id = self.prefix + "-class"
        self.refs = []
        self.now = datetime.now(timezone.utc)

    def tearDown(self):
        batch = self.db.batch()
        for ref in self.refs:
            batch.delete(ref)
        batch.commit()
        self.db.close()

    def add_assignment(self, suffix, created, class_id=None):
        ref = self.db.collection("assignments").document(self.prefix + suffix)
        ref.set({"class_id": class_id or self.class_id, "status": "published", "created_at": created})
        self.refs.append(ref)
        return ref.id

    def test_firestore_pages_keep_timestamps_strings_and_class_scope(self):
        wanted = [self.add_assignment(f"-{n}", self.now - timedelta(hours=n)) for n in range(4)]
        wanted.append(self.add_assignment("-string", (self.now - timedelta(hours=5)).isoformat()))
        self.add_assignment("-old", self.now - timedelta(days=100))
        self.add_assignment("-other-class", self.now, self.prefix + "-other")
        service = SchoolAdminDashboardService(SimpleNamespace(db=self.db))
        with patch("cloud.school_admin.ASSIGNMENT_PAGE_SIZE", 2):
            facts, incomplete = service._assignment_activity(
                self.class_id, self.now - timedelta(days=7), self.now + timedelta(seconds=1))
        self.assertFalse(incomplete)
        self.assertEqual({fact["assignment_id"] for fact in facts}, set(wanted))
        self.assertEqual(len(facts), len(wanted))

    def test_historical_read_limit_reports_incomplete(self):
        for n in range(4):
            self.add_assignment(f"-old-{n}", self.now - timedelta(days=100))
        service = SchoolAdminDashboardService(SimpleNamespace(db=self.db))
        with patch("cloud.school_admin.ASSIGNMENT_PAGE_SIZE", 2), \
             patch("cloud.school_admin.MAX_ASSIGNMENT_DOCUMENTS_SCANNED", 2):
            _, incomplete = service._assignment_activity(
                self.class_id, self.now - timedelta(days=7), self.now + timedelta(seconds=1))
        self.assertTrue(incomplete)


if __name__ == "__main__":
    unittest.main()
