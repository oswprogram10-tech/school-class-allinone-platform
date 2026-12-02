"""Deployment archive privacy checks; no network/cloud mutations."""
import unittest
from pathlib import Path
from scripts.firebase_deploy import ROOT, SOURCE_FILES, build_source_files
from scripts.firebase_prepare import essay_bundle

class RuntimeSourceTests(unittest.TestCase):
    def test_runtime_shell_entrypoint_preserves_linux_argument_boundaries(self):
        self.assertNotIn(b'\r',(ROOT/'cloud/security-entrypoint.sh').read_bytes())
        self.assertIn('*.sh text eol=lf',(ROOT/'.gitattributes').read_text(encoding='utf-8'))
        self.assertIn("sys.argv[1] == 'sentinel'",(ROOT/'cloud/Dockerfile').read_text(encoding='utf-8'))
    def test_sources_include_executable_contract_but_never_local_secrets_or_databases(self):
        files=set(build_source_files())
        for name in SOURCE_FILES:
            self.assertIn(name, files)
        for name in ("cloud/offline_devices.py", "cloud/offline_device_routes.py", "cloud/offline_roles.py"):
            self.assertIn(name, files)
            self.assertIn("!" + name, (ROOT / ".dockerignore").read_text(encoding="utf-8-sig").splitlines())
        self.assertIn("cloud/game_package.py", files)
        self.assertIn("cloud/picture_password.py", files)
        self.assertIn("cloud/marketplace_payments.py", files)
        docker_rules = set((ROOT / ".dockerignore").read_text(encoding="utf-8-sig").splitlines())
        self.assertIn("!cloud/picture_password.py", docker_rules)
        self.assertIn("!cloud/marketplace_payments.py", docker_rules)
        for name in ("cloud/adaptive_diagnostics.py", "cloud/ai_tutoring.py", "cloud/interactive_materials.py", "cloud/class_showcase.py", "cloud/class_focus_mode.py", "cloud/direct_migration.py", "cloud/direct_migration_routes.py", "cloud/notifications.py", "cloud/notifications_routes.py"):
            self.assertIn(name, files)
            self.assertIn(f"!{name}", docker_rules)
        self.assertIn("cloud/site/cloud-classroom-diagnostics-ui.js", files)
        # GAME-V15: the engine games, their LAN copies and the engine bridge are not in the online image.
        self.assertIn("cloud/internal_auth.py", files)
        self.assertIn("!cloud/internal_auth.py", docker_rules)
        for name in files:
            self.assertFalse(name.startswith(("교사용_프로그램/", "학생용_프로그램/", "experiments/", "서버/", "게임_서버/")), name)
            self.assertFalse(name.endswith(".glb"), name)
        for name in ("cloud/engine_bridge.py", "cloud/engine_state.js"):
            self.assertNotIn(name, files)
            self.assertNotIn("!" + name, docker_rules)
        for name in ("cloud/inquiry_service.py", "cloud/inquiry_routes.py", "cloud/identity_routes.py", "cloud/evaluation_materials_routes.py", "cloud/inquiry_file_validation.py", "cloud/inquiry_pptx.py", "cloud/jigsaw_inquiry.py", "cloud/evaluation_exports.py", "cloud/evaluation_common.py", "cloud/evaluation_ocr.py", "cloud/evaluation_ai.py", "cloud/evaluation_ai_workflow.py", "cloud/evaluation_media.py", "cloud/evaluation_growth.py", "cloud/evaluation_retention_logic.py", "cloud/game_routes.py", "cloud/game_content.py", "cloud/game_content_routes.py", "cloud/account_setup_routes.py", "cloud/assessment_routes.py", "cloud/backup_routes.py", "cloud/backup_schedule.py", "cloud/classroom_routes.py", "cloud/curriculum_routes.py", "cloud/learning_common.py", "cloud/authoring_items.py", "cloud/class_roster.py", "cloud/learning_analysis.py", "cloud/problem_packages.py", "cloud/lesson_flows.py", "cloud/help_requests.py", "cloud/student_support.py", "cloud/learning_peer_review.py", "cloud/migration.py", "cloud/learning_routes.py", "cloud/teacher_tools_routes.py", "cloud/vote_routes.py", "cloud/question_types.py", "cloud/qti_export.py", "cloud/secret_keys.py", "cloud/service_container.py", "cloud/tasks_announcements.py", "cloud/tasks_announcements_routes.py", "cloud/classroom_toolkit.py", "cloud/classroom_toolkit_routes.py", "cloud/classroom_diagnostics.py", "cloud/classroom_diagnostic_routes.py"):
            self.assertIn(name, files)
        self.assertFalse(any(name.endswith("migration.sql") for name in files), "EduRunner prisma files are not shipped")
        for name in files:
            self.assertNotIn("node_modules",Path(name).parts)
            self.assertFalse(name.endswith((".db",".sqlite",".sqlite3",".map")))
            self.assertNotIn("deployment-state",name)
            self.assertNotIn(".env",name)
            self.assertTrue((ROOT/name).is_file())

    def test_source_selection_is_deterministic(self):
        self.assertEqual(build_source_files(),build_source_files())

    def test_dockerignore_has_no_game_folder_rules_and_every_source_file_is_allowed(self):
        rules = [line for line in (ROOT / ".dockerignore").read_text(encoding="utf-8-sig").splitlines()
                 if line.startswith("!")]
        for rule in rules:
            self.assertFalse(rule.startswith(("!교사용_프로그램", "!학생용_프로그램", "!experiments", "!서버", "!게임_서버")), rule)
        allowed = {rule[1:] for rule in rules}
        for name in build_source_files():
            if name != ".dockerignore" and not name.startswith("cloud/site/"):
                self.assertIn(name, allowed)

    def test_first_run_setup_includes_teacher_selected_ai_providers(self):
        source = essay_bundle(ROOT, True).decode("utf-8")
        self.assertIn("AI 제공자", source)
        self.assertIn("OpenAI·Claude·Gemini", source)
        self.assertIn("provider_id:provider.value", source)
        self.assertIn("remove_key:remove.checked", source)


if __name__=="__main__":
    unittest.main()
