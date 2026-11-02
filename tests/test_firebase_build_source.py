"""Deployment archive privacy checks; no network/cloud mutations."""
import unittest
import tempfile
import importlib.util
from unittest.mock import patch
from pathlib import Path
from scripts.firebase_deploy import ROOT, SOURCE_FILES, build_source_files
from scripts.firebase_prepare import essay_bundle

_PATCH_SPEC = importlib.util.spec_from_file_location(
    "eduworld_integration_patch", ROOT / "experiments/eduworld-3d-prototype/tools/integration_patch.py")
_PATCH_MODULE = importlib.util.module_from_spec(_PATCH_SPEC)
_PATCH_SPEC.loader.exec_module(_PATCH_MODULE)
EDUWORLD_RUNTIME_BASE = _PATCH_MODULE.RUNTIME_BASE


class RuntimeSourceTests(unittest.TestCase):
    def test_sources_include_executable_contract_but_never_local_secrets_or_databases(self):
        files=set(build_source_files())
        for name in SOURCE_FILES:
            self.assertIn(name, files)
        self.assertEqual(_PATCH_MODULE.RUNTIME, EDUWORLD_RUNTIME_BASE)
        self.assertIn("cloud/game_package.py", files)
        for name in ("cloud/resource_pack_store.py", "cloud/resource_pack_service.py", "서버/game_resource_packs.py"):
            self.assertIn(name, files)
        self.assertFalse(any(name.endswith(".glb") or name.startswith("artifacts/eduworld-resource-packs/") for name in files))
        self.assertIn("cloud/picture_password.py", files)
        self.assertIn("cloud/marketplace_payments.py", files)
        docker_rules = set((ROOT / ".dockerignore").read_text(encoding="utf-8-sig").splitlines())
        self.assertIn("!cloud/picture_password.py", docker_rules)
        self.assertIn("!cloud/marketplace_payments.py", docker_rules)
        for name in ("cloud/adaptive_diagnostics.py", "cloud/ai_tutoring.py", "cloud/interactive_materials.py", "cloud/class_showcase.py", "cloud/class_focus_mode.py", "cloud/direct_migration.py", "cloud/direct_migration_routes.py", "cloud/notifications.py", "cloud/notifications_routes.py"):
            self.assertIn(name, files)
            self.assertIn(f"!{name}", docker_rules)
        self.assertIn("cloud/site/cloud-classroom-diagnostics-ui.js", files)
        self.assertIn("packages/sdk/game-sdk.mjs", files)
        self.assertIn("서버/game_worker.js", files)
        self.assertIn("서버/game_state.js", files)
        self.assertIn("!서버/game_state.js", docker_rules)
        self.assertIn("!서버/game_worker.js", docker_rules)
        self.assertIn("!packages/sdk/game-sdk.mjs", docker_rules)
        self.assertIn("COPY packages/sdk/game-sdk.mjs /app/packages/sdk/game-sdk.mjs",
                      (ROOT / "cloud/Dockerfile").read_text(encoding="utf-8"))
        for game in ("alley8", "donut", "pico", "edu-runner-3d"):
            self.assertIn(f"교사용_프로그램/{game}/server.js",files)
        self.assertIn("교사용_프로그램/edu-runner-3d/frontend_build/teacher.html",files)
        self.assertIn("학생용_프로그램/alley8/data/quiz_data.json",files)
        for name in ("cloud/inquiry_service.py", "cloud/inquiry_routes.py", "cloud/identity_routes.py", "cloud/evaluation_materials_routes.py", "cloud/inquiry_file_validation.py", "cloud/inquiry_pptx.py", "cloud/jigsaw_inquiry.py", "cloud/evaluation_exports.py", "cloud/evaluation_common.py", "cloud/evaluation_ocr.py", "cloud/evaluation_ai.py", "cloud/evaluation_ai_workflow.py", "cloud/evaluation_media.py", "cloud/evaluation_growth.py", "cloud/evaluation_retention_logic.py", "cloud/game_routes.py", "cloud/game_content.py", "cloud/game_content_routes.py", "cloud/account_setup_routes.py", "cloud/assessment_routes.py", "cloud/backup_routes.py", "cloud/backup_schedule.py", "cloud/classroom_routes.py", "cloud/curriculum_routes.py", "cloud/learning_common.py", "cloud/learning_peer_review.py", "cloud/migration.py", "cloud/learning_routes.py", "cloud/teacher_tools_routes.py", "cloud/vote_routes.py", "cloud/question_types.py", "cloud/qti_export.py", "cloud/secret_keys.py", "cloud/service_container.py", "cloud/tasks_announcements.py", "cloud/tasks_announcements_routes.py", "cloud/classroom_toolkit.py", "cloud/classroom_toolkit_routes.py", "cloud/classroom_diagnostics.py", "cloud/classroom_diagnostic_routes.py"):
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

    def test_eduworld_models_and_resource_packs_are_not_bundled(self):
        with tempfile.TemporaryDirectory(prefix="thinkgrow-build-fixture-", dir=ROOT) as temp:
            root = Path(temp)
            (root / ".dockerignore").write_text("**\n", encoding="utf-8")
            for name in EDUWORLD_RUNTIME_BASE:
                runtime_file = root / "experiments/eduworld-3d-prototype" / name
                runtime_file.parent.mkdir(parents=True, exist_ok=True)
                runtime_file.write_bytes(b"synthetic runtime placeholder")
            for name in (
                "교사용_프로그램/alley8/server.js", "교사용_프로그램/donut/server.js",
                "교사용_프로그램/pico/server.js", "교사용_프로그램/edu-runner-3d/server.js",
                "교사용_프로그램/pico/package.json", "교사용_프로그램/pico/package-lock.json",
                "교사용_프로그램/edu-runner-3d/package.json", "교사용_프로그램/edu-runner-3d/package-lock.json",
                "교사용_프로그램/alley8/data/default_quizzes.json", "학생용_프로그램/alley8/data/quiz_data.json",
            ):
                required_file = root / name
                required_file.parent.mkdir(parents=True, exist_ok=True)
                required_file.write_bytes(b"synthetic existing-runtime placeholder")
            assets = root / "experiments/eduworld-3d-prototype/assets/future/library"
            assets.mkdir(parents=True)
            (assets / "new-library.glb").write_bytes(b"glTF synthetic fixture")
            (assets / "notes.txt").write_text("not a runtime asset", encoding="utf-8")
            (root / "experiments/eduworld-3d-prototype/tests").mkdir()
            (root / "experiments/eduworld-3d-prototype/tests/case.js").write_text("test", encoding="utf-8")
            with patch("scripts.firebase_deploy.ROOT", root), patch("scripts.firebase_deploy.SOURCE_FILES", (".dockerignore",)):
                files = set(build_source_files())
        self.assertNotIn("experiments/eduworld-3d-prototype/assets/future/library/new-library.glb", files)
        self.assertNotIn("experiments/eduworld-3d-prototype/assets/future/library/notes.txt", files)
        self.assertNotIn("experiments/eduworld-3d-prototype/tests/case.js", files)

    def test_first_run_setup_includes_teacher_selected_ai_providers(self):
        source = essay_bundle(ROOT, True).decode("utf-8")
        self.assertIn("AI 제공자", source)
        self.assertIn("OpenAI·Claude·Gemini", source)
        self.assertIn("provider_id:provider.value", source)
        self.assertIn("remove_key:remove.checked", source)


if __name__=="__main__":
    unittest.main()
