"""Deployment archive privacy checks; no network/cloud mutations."""
import unittest
from pathlib import Path
from scripts.firebase_deploy import ROOT, SOURCE_FILES, build_source_files


class RuntimeSourceTests(unittest.TestCase):
    def test_sources_include_executable_contract_but_never_local_secrets_or_databases(self):
        files=set(build_source_files())
        for name in SOURCE_FILES:
            self.assertIn(name, files)
        for game in ("alley8", "donut", "pico", "edu-runner-3d"):
            self.assertIn(f"교사용_프로그램/{game}/server.js",files)
        self.assertIn("교사용_프로그램/edu-runner-3d/frontend_build/teacher.html",files)
        self.assertIn("학생용_프로그램/alley8/data/quiz_data.json",files)
        for name in ("cloud/inquiry_service.py", "cloud/question_types.py", "cloud/secret_keys.py"):
            self.assertIn(name, files)
        self.assertTrue(any(name.endswith("migration.sql") for name in files))
        for name in files:
            self.assertNotIn("node_modules",Path(name).parts)
            self.assertFalse(name.endswith((".db",".sqlite",".sqlite3",".map")))
            self.assertNotIn("deployment-state",name)
            self.assertNotIn(".env",name)
            self.assertTrue((ROOT/name).is_file())

    def test_source_selection_is_deterministic(self):
        self.assertEqual(build_source_files(),build_source_files())


if __name__=="__main__":
    unittest.main()
