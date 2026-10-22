"""Prove the narrow Hosting release preserves unrelated files and never changes runtime data."""
import gzip
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import firebase_email_verification_release as release


class FakeHosting:
    def __init__(self):
        self.original = {"/old.js": "previous-hash", "/keep.css": "unchanged-hash"}
        self.baseline = "sites/schoolclassscorecheck/versions/baseline"
        self.version = "sites/schoolclassscorecheck/versions/new"
        self.active = self.baseline
        self.config = {"rewrites": [{"glob": "/api/**", "run": {"serviceId": "unchanged-service"}}]}
        self.calls = []
        self.headers = {}
        self.file_map = {}
        self.bad_upload = False

    def current(self, site):
        return self.active

    def files(self, version):
        return self.original if version == self.baseline else self.file_map

    def api(self, path, method="GET", payload=None):
        self.calls.append((path, method, payload))
        if path == self.baseline:
            return {"config": self.config}
        if path.endswith("/versions"):
            assert payload["config"] == self.config
            return {"name": self.version}
        if path.endswith(":populateFiles"):
            self.file_map = payload["files"]
            return {"uploadUrl": "https://invalid.test" if self.bad_upload else "https://upload-firebasehosting.googleapis.com/upload/" + self.version + "/files",
                    "uploadRequiredHashes": [self.file_map["/old.js"]]}
        if "updateMask=status" in path:
            return {"status": "FINALIZED", "config": self.config}
        if "/releases?" in path:
            self.active = self.version
            return {"name": "test-release", "releaseTime": "2026-10-22T00:00:00Z"}
        raise AssertionError(path)


class EmailVerificationReleaseTests(unittest.TestCase):
    def run_release(self, api, *args):
        with tempfile.TemporaryDirectory(dir=release.ROOT / "dist") as directory:
            root = Path(directory)
            (root / "docs/releases").mkdir(parents=True)
            with patch.object(release, "ROOT", root), patch.object(release, "Hosting", return_value=api), \
                 patch.object(release, "patches", return_value=("schoolclassscorecheck", {"/old.js": b"new asset"})), \
                 patch.object(release.requests, "post", return_value=Mock()), \
                 patch.object(release.requests, "get", return_value=Mock(content=b"new asset")), \
                 patch("sys.argv", ["release", "teacher", *args]), patch("sys.stdout", new_callable=io.StringIO):
                release.main()

    def test_plan_is_read_only(self):
        api = FakeHosting()
        self.run_release(api)
        self.assertTrue(all(method == "GET" for _, method, _ in api.calls))

    def test_publish_preserves_unmodified_hashes_and_rules(self):
        api = FakeHosting()
        self.run_release(api, "--publish", "--expected-version", api.baseline)
        self.assertEqual(api.file_map["/keep.css"], "unchanged-hash")
        self.assertEqual(api.file_map["/old.js"], hashlib.sha256(gzip.compress(b"new asset", mtime=0)).hexdigest())
        self.assertEqual(api.active, api.version)
        self.assertTrue(all("databases" not in path and "run.googleapis" not in path for path, _, _ in api.calls))

    def test_unexpected_upload_host_never_releases(self):
        api = FakeHosting()
        api.bad_upload = True
        with self.assertRaisesRegex(RuntimeError, "Unexpected upload target"):
            self.run_release(api, "--publish", "--expected-version", api.baseline)
        self.assertEqual(api.active, api.baseline)

    def test_stale_or_missing_version_never_publishes(self):
        for args in [("--publish",), ("--publish", "--expected-version", "stale")]:
            api = FakeHosting()
            with self.assertRaises(RuntimeError):
                self.run_release(api, *args)
            self.assertTrue(all(method == "GET" for _, method, _ in api.calls))
