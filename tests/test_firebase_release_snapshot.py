import json
import unittest
from unittest.mock import patch

from scripts.firebase_release_snapshot import snapshot, public_file


class ReadOnlySnapshotTests(unittest.TestCase):
    def test_cloud_receipt_uses_get_only_and_excludes_literal_secrets(self):
        class Client:
            def __init__(self): self.calls = []
            def request(self, host, path, method):
                self.calls.append((host, path, method))
                if host == "run.googleapis.com" and "/revisions" not in path:
                    return {"template": {"containers": [{"image": "synthetic-image", "env": [
                        {"name": "PRIVATE_OTHER_VALUE", "value": "must-not-appear"},
                        {"name": "THINKGROW_GAME_PACKAGE_REVIEWER_UIDS", "value": "private-uid-1,private-uid-2"},
                        {"name": "SECRET_REF", "valueSource": {"secretKeyRef": {"secret": "key-name", "version": "7"}}}
                    ]}]}}
                if "firebasehosting" in host and path.endswith("releases?pageSize=100"):
                    return {"releases": [{"name": "release-1", "version": {"name": "sites/demo/versions/v1"}}]}
                if host == "firebaserules.googleapis.com":
                    return {"releases": [{"name": "firestore", "rulesetName": "projects/demo/rulesets/one"}]} if path.endswith("releases") else {"source": {"files": [{"name": "firestore.rules", "content": "allow read, write: if false;"}]}}
                return {}
        client = Client()
        with patch("scripts.firebase_release_snapshot.public_file", side_effect=lambda p: {"path": p, "status": 200}):
            receipt = snapshot(client)
        self.assertEqual(receipt["status"], "complete")
        self.assertTrue(all(method == "GET" for _, _, method in client.calls))
        self.assertFalse(receipt["remote_mutations"])
        self.assertFalse(receipt["private_data_read"])
        text = json.dumps(receipt)
        self.assertNotIn("must-not-appear", text)
        self.assertNotIn("private-uid-1", text)
        self.assertIn('"configured_uid_count": 2', text)
        self.assertIn('"version": "7"', text)
        self.assertEqual(len(receipt["ruleset_files"][0]["sha256"]), 64)
        self.assertFalse(any("/documents/" in p or "/objects" in p or "secretmanager" in h for h, p, _ in client.calls))

    def test_partial_api_failure_is_not_reported_complete(self):
        class Client:
            def request(self, *args, **kwargs): raise RuntimeError("private-detail-not-for-receipt")
        with patch("scripts.firebase_release_snapshot.public_file", return_value={"status": 401}):
            receipt = snapshot(Client())
        self.assertEqual(receipt["status"], "incomplete")
        self.assertNotIn("private-detail-not-for-receipt", json.dumps(receipt))

    def test_public_probe_refuses_traversal_without_network(self):
        with patch("urllib.request.urlopen", side_effect=AssertionError("No network expected")):
            for path in ("../private", "one/../private", "one\\private", None):
                with self.assertRaises(ValueError): public_file(path)


if __name__ == "__main__":
    unittest.main()
