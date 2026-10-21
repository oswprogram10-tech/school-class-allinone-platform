"""Deployment archive privacy checks; no network/cloud mutations."""
import unittest
from pathlib import Path
from scripts.firebase_deploy import ROOT, SOURCE_FILES, build_source_files
from scripts.firebase_prepare import essay_bundle


class RuntimeSourceTests(unittest.TestCase):
    def test_sources_include_executable_contract_but_never_local_secrets_or_databases(self):
        files=set(build_source_files())
        for name in SOURCE_FILES:
            self.assertIn(name, files)
        self.assertIn("cloud/game_package.py", files)
        self.assertIn("cloud/site/cloud-classroom-diagnostics-ui.js", files)
        for game in ("alley8", "donut", "pico", "edu-runner-3d"):
            self.assertIn(f"교사용_프로그램/{game}/server.js",files)
        self.assertIn("교사용_프로그램/edu-runner-3d/frontend_build/teacher.html",files)
        self.assertIn("학생용_프로그램/alley8/data/quiz_data.json",files)
        for name in ("cloud/inquiry_service.py", "cloud/inquiry_routes.py", "cloud/identity_routes.py", "cloud/evaluation_materials_routes.py", "cloud/inquiry_file_validation.py", "cloud/inquiry_pptx.py", "cloud/jigsaw_inquiry.py", "cloud/evaluation_exports.py", "cloud/evaluation_common.py", "cloud/evaluation_ocr.py", "cloud/evaluation_ai.py", "cloud/evaluation_ai_workflow.py", "cloud/evaluation_media.py", "cloud/evaluation_growth.py", "cloud/evaluation_retention_logic.py", "cloud/game_routes.py", "cloud/game_content.py", "cloud/game_content_routes.py", "cloud/account_setup_routes.py", "cloud/assessment_routes.py", "cloud/backup_routes.py", "cloud/backup_schedule.py", "cloud/classroom_routes.py", "cloud/curriculum_routes.py", "cloud/learning_common.py", "cloud/learning_peer_review.py", "cloud/migration.py", "cloud/learning_routes.py", "cloud/teacher_tools_routes.py", "cloud/vote_routes.py", "cloud/question_types.py", "cloud/secret_keys.py", "cloud/service_container.py", "cloud/tasks_announcements.py", "cloud/tasks_announcements_routes.py", "cloud/classroom_toolkit.py", "cloud/classroom_toolkit_routes.py", "cloud/classroom_diagnostics.py", "cloud/classroom_diagnostic_routes.py"):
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

    def test_first_run_setup_includes_teacher_selected_ai_providers(self):
        source = essay_bundle(ROOT, True).decode("utf-8")
        self.assertIn("AI 제공자", source)
        self.assertIn("OpenAI·Claude·Gemini", source)
        self.assertIn("provider_id:provider.value", source)
        self.assertIn("remove_key:remove.checked", source)


if __name__=="__main__":
    unittest.main()
