"""Offline tests for the narrowly scoped Cloud Storage backup deleter role."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from scripts.firebase_deploy import bucket_object_prefix_role, bucket_role  # noqa: E402


class FakeClient:
    def __init__(self, *, uniform=True, policy=None):
        self.uniform = uniform
        self.policy = policy or {"version": 1, "bindings": []}
        self.calls = []

    def request(self, service, path, method="GET", body=None):
        self.calls.append((service, path, method, body))
        if path.startswith("/storage/v1/b/") and path.endswith("/iam?optionsRequestedPolicyVersion=3"):
            if method == "GET":
                return self.policy
            if method == "PUT":
                self.policy = body
                return body
        if path.startswith("/storage/v1/b/"):
            return {"iamConfiguration": {"uniformBucketLevelAccess": {"enabled": self.uniform}}}
        raise AssertionError("Unexpected API request: " + service + " " + path)


class BackupDeleteRoleTests(unittest.TestCase):
    def test_grants_only_backup_run_prefix_condition(self):
        client = FakeClient()
        bucket_object_prefix_role(client, "private-bucket", "projects/p/roles/backupDelete",
                                  "serviceAccount:runtime@example.invalid", "backups/runs/", "backup-run-delete")
        policy = client.policy
        self.assertEqual(policy["version"], 3)
        self.assertEqual(len(policy["bindings"]), 1)
        binding = policy["bindings"][0]
        self.assertEqual(binding["role"], "projects/p/roles/backupDelete")
        self.assertEqual(binding["members"], ["serviceAccount:runtime@example.invalid"])
        self.assertIn("/objects/backups/runs/", binding["condition"]["expression"])

    def test_refuses_to_leave_an_unconditional_or_unexpected_binding(self):
        role = "projects/p/roles/backupDelete"
        member = "serviceAccount:runtime@example.invalid"
        client = FakeClient(policy={"version": 3, "bindings": [{"role": role, "members": [member]}]})
        with self.assertRaisesRegex(RuntimeError, "unscoped or unexpected"):
            bucket_object_prefix_role(client, "private-bucket", role, member,
                                      "backups/runs/", "backup-run-delete")

    def test_refuses_to_grant_conditional_role_without_uniform_bucket_access(self):
        client = FakeClient(uniform=False)
        with self.assertRaisesRegex(RuntimeError, "uniform bucket-level access"):
            bucket_object_prefix_role(client, "private-bucket", "projects/p/roles/backupDelete",
                                      "serviceAccount:runtime@example.invalid", "backups/runs/",
                                      "backup-run-delete")
        self.assertEqual(len(client.calls), 1)

    def test_writer_binding_update_preserves_conditional_delete_binding(self):
        conditional = {"role": "projects/p/roles/backupDelete", "members": ["serviceAccount:runtime@example.invalid"],
                       "condition": {"title": "scoped", "expression": "resource.name.startsWith('prefix')"}}
        writer = "projects/p/roles/backupWriter"
        client = FakeClient(policy={"version": 3, "bindings": [conditional]})
        bucket_role(client, "private-bucket", writer, "serviceAccount:runtime@example.invalid")
        self.assertEqual(client.policy["version"], 3)
        self.assertIn(conditional, client.policy["bindings"])
        self.assertTrue(any(item[0] == "storage.googleapis.com"
                            and item[1].endswith("optionsRequestedPolicyVersion=3")
                            for item in client.calls))


if __name__ == "__main__":
    unittest.main()
