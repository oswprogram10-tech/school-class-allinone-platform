"""Release identity and package privacy tests. Never publishes or touches real data."""
import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from scripts.build_release import build, eligible
from test_classroom_server import request
from 서버.app_version import VERSION

ROOT=Path(__file__).resolve().parents[1]

class ReleaseTests(unittest.TestCase):
    def test_application_version_identity_is_public_and_not_database_schema(self):
        self.assertEqual(VERSION,"2.0")
        response=request("/api/version",method="GET")
        self.assertEqual(response.status,200)
        self.assertEqual(json.loads(response.wfile.getvalue()),{"name":"생각쑥쑥","version":"2.0","tag":"v2.0"})
        self.assertEqual(json.loads(request("/api/status",method="GET").wfile.getvalue())["version"],"2.0")

    def test_release_filter_excludes_private_runtime_but_keeps_public_game_data(self):
        for path in ["서버/data/real.sqlite3","서버/.essay-secrets/master.key","교사용_프로그램/pico/node_modules/ws/index.js",
                     "tests/fixture.json","서버/config.pem","서버/backup.db","서버/record.db-wal","서버/.env","../START.bat",".git/config"]:
            self.assertFalse(eligible(path)) if not path.startswith("../") else self.assertRaises(ValueError,eligible,path)
        self.assertTrue(eligible("교사용_프로그램/alley8/data/default_quizzes.json"))
        self.assertTrue(eligible("서버/classroom.env.example"))

    def test_zip_is_committed_only_verifiable_and_never_overwrites(self):
        (ROOT/"tests/tmp").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT/"tests/tmp") as directory:
            result=build(ROOT,directory)
            self.assertEqual(result["version"],"2.0")
            with zipfile.ZipFile(result["zip"]) as archive:
                names=archive.namelist()
                self.assertIn("think-grow-2.0/START.bat",names)
                self.assertIn("think-grow-2.0/version.json",names)
                self.assertFalse(any("/tests/" in n or "/node_modules/" in n or n.endswith(".sqlite3") for n in names))
                self.assertEqual(json.loads(archive.read("think-grow-2.0/release-manifest.json"))["commit"],result["commit"])
            with self.assertRaises(FileExistsError):build(ROOT,directory)

