"""The backup service split: shared names stay the same objects, mixin modules ship, methods survive."""
import ast
import inspect
import re
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = str(Path(__file__).resolve().parent)
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

MOVED_NAMES = (
    "_LOGGER",
    "MAX_SNAPSHOT_RESTARTS",
    "POLICY_COLLECTION",
    "RUN_COLLECTION",
    "REHEARSAL_COLLECTION",
    "RESTORE_LOCK_COLLECTION",
    "RESTORE_OPERATION_COLLECTION",
    "RUN_RUNNING",
    "RUN_COMPLETE",
    "RUN_STALE",
    "RUN_FAILED",
    "RUN_DELETING",
    "RUN_DELETED",
    "LEASE_SECONDS",
    "DEFAULT_USER_DEADLINE",
    "DEFAULT_OPERATOR_DEADLINE",
    "MAX_IDS_PER_SET",
    "MAX_TASKS",
    "MAX_QUERY_CHUNK",
    "MAX_GET_CHUNK",
    "RETENTION_STATUSES",
    "PRIVACY_STATUSES",
    "CONFIRMATION_STATUSES",
    "NAMESPACE_RE",
    "OPERATIONAL_COLLECTIONS",
    "RESERVED_TARGETS",
    "RESTORE_COLLECTIONS",
    "RESTORE_STATE_COLLECTIONS",
    "MAX_ACTIVE_RESTORE_DOCUMENTS",
    "MAX_ACTIVE_RESTORE_MEDIA_OBJECTS",
    "MAX_ACTIVE_RESTORE_MEDIA_BYTES",
    "RESTORE_OPERATION_ID_RE",
    "validate_restore_target",
    "_external_module_row",
    "_now",
    "_in_chunks",
    "_default_policy",
)

# BackupService is split into section mixins; every split module ships and never imports
# cloud.backup_service (that module imports them).
SPLIT_MODULES = (
    "cloud/backup_retention.py",
    "cloud/backup_run_engine.py",
    "cloud/backup_plan.py",
    "cloud/backup_media.py",
    "cloud/backup_due_runs.py",
    "cloud/backup_restore.py",
    "cloud/backup_rehearsal.py",
)

# The mixins in BackupService.__mro__ order (between BackupService and object).
SPLIT_MIXINS = (
    "BackupRetentionMixin",
    "BackupRunEngineMixin",
    "BackupPlanMixin",
    "BackupMediaMixin",
    "BackupDueRunsMixin",
    "BackupRestoreMixin",
    "BackupRehearsalMixin",
)

# The methods of BackupService before the split (b68c0495) with their kinds, written out so that a
# method lost on the way to a mixin, or one that stops being a staticmethod/classmethod, fails here.
SERVICE_METHOD_KINDS = (
    ("__init__", "function"), ("_teacher", "function"), ("_teacher_uid", "function"),
    ("_storage_client", "function"), ("_bucket_object", "function"), ("_media_bucket", "function"),
    ("_backup_bucket_name", "function"), ("_backup_bucket", "function"),
    ("_write_object_once", "function"), ("_read_object", "function"),
    ("_normalize_policy", "function"), ("_policy_schedulable", "staticmethod"),
    ("_safe_schedule", "function"), ("_validate_schedule", "function"),
    ("_due_period", "function"), ("_validate_policy_input", "function"),
    ("get_policy", "function"), ("save_policy", "function"), ("list_backups", "function"),
    ("_as_utc_datetime", "staticmethod"), ("_deletion_plan_hash", "staticmethod"),
    ("_retention_object_deadline", "function"), ("_backup_expiry_objects", "function"),
    ("retention_review", "function"), ("delete_expired_backup", "function"),
    ("_run_summary", "function"), ("_idempotency_key", "function"),
    ("_run_id_for", "staticmethod"), ("_deadline", "function"), ("create_backup", "function"),
    ("_run_for_owner", "function"), ("_patch", "function"), ("_claim_lease", "function"),
    ("_progress", "function"), ("_advance_run", "function"),
    ("_restart_plan_snapshot", "function"), ("_advance_loop", "function"),
    ("_mark_failed", "function"), ("_where_in", "function"), ("_get_all", "function"),
    ("_ids", "function"), ("_build_plan", "function"), ("_load_plan", "function"),
    ("_check_current_access", "function"), ("_records_for_ids", "function"),
    ("_fingerprint", "function"), ("_chunk_offsets", "staticmethod"),
    ("_advance_documents", "function"), ("_persist_documents", "function"),
    ("_advance_media", "function"), ("_module_package_source", "staticmethod"),
    ("_module_archive_index", "staticmethod"), ("_read_module_package", "classmethod"),
    ("_read_referenced_media", "staticmethod"), ("_read_engine_checkpoint", "staticmethod"),
    ("_persist_media", "function"), ("_advance_verify", "function"),
    ("_finalize_manifest", "function"), ("run_lesson_backup", "function"), ("run_due", "function"),
    ("_load_completed_run", "function"), ("_load_manifest", "function"),
    ("_verify_manifest_objects", "function"), ("_activation_contract", "staticmethod"),
    ("restore_preview", "function"), ("_restore_warnings", "staticmethod"),
    ("_read_restore_records", "function"), ("_restore_limit_plan", "staticmethod"),
    ("_active_restore_plan", "function"), ("_server_state_status", "function"),
    ("_live_class_owner_check", "function"), ("_server_state_plan", "function"),
    ("_restore_server_game_states", "function"), ("_create_server_state_object", "function"),
    ("_drop_server_state_object", "staticmethod"), ("restore_missing", "function"),
    ("rehearse_restore", "function"), ("_rehearsal_collection", "staticmethod"),
    ("_boundary_ok", "staticmethod"), ("_cleanup_rehearsal", "function"),
    ("_to_firestore", "function"),
)

# backup_shared must stay below the service and its mixin modules.
SPLIT_MODULE_IMPORT = re.compile(
    r"^\s*(from\s+(\.|cloud\.)backup_(service|retention|run_engine|plan|media|due_runs|restore|rehearsal)\b"
    r"|import\s+cloud\.backup_(service|retention|run_engine|plan|media|due_runs|restore|rehearsal)\b)", re.M)


class BackupSharedExportTests(unittest.TestCase):
    def test_backup_service_reexports_the_same_objects(self):
        from cloud import backup_service, backup_shared
        self.assertEqual(len(set(MOVED_NAMES)), 37)
        for name in MOVED_NAMES:
            with self.subTest(name=name):
                self.assertIs(getattr(backup_service, name), getattr(backup_shared, name))

    def test_shared_module_imports_no_backup_service_or_split_module(self):
        source = (ROOT / "cloud" / "backup_shared.py").read_text(encoding="utf-8")
        self.assertEqual(SPLIT_MODULE_IMPORT.findall(source), [])

    def test_shared_module_is_in_both_deploy_allowlists(self):
        docker_rules = (ROOT / ".dockerignore").read_text(encoding="utf-8-sig").splitlines()
        self.assertIn("!cloud/backup_shared.py", docker_rules)
        deploy_source = (ROOT / "scripts" / "firebase_deploy.py").read_text(encoding="utf-8")
        self.assertIn('"cloud/backup_shared.py"', deploy_source)

    def test_logger_keeps_the_service_name(self):
        import logging
        from cloud import backup_service
        self.assertEqual(backup_service._LOGGER.name, "cloud.backup_service")
        self.assertIs(backup_service._LOGGER, logging.getLogger("cloud.backup_service"))

    def test_public_names_are_unchanged(self):
        from cloud import backup_service
        self.assertEqual(backup_service.__all__,
                         ["BackupService", "verify_scheduler_request", "validate_restore_target"])

    def test_time_module_is_still_reachable_for_patching(self):
        import time
        from cloud import backup_service
        self.assertIs(backup_service.time, time)


class BackupSplitModuleTests(unittest.TestCase):
    def test_split_modules_are_deploy_listed(self):
        docker_rules = (ROOT / ".dockerignore").read_text(encoding="utf-8-sig").splitlines()
        deploy_source = (ROOT / "scripts" / "firebase_deploy.py").read_text(encoding="utf-8")
        for path in SPLIT_MODULES:
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file())
                self.assertIn("!" + path, docker_rules)
                self.assertIn(f'"{path}"', deploy_source)

    def test_split_modules_do_not_import_backup_service(self):
        pattern = re.compile(r"from\s+\.backup_service\s+import|from\s+cloud\.backup_service\s+import"
                             r"|import\s+cloud\.backup_service\b")
        for path in SPLIT_MODULES:
            with self.subTest(path=path):
                source = (ROOT / path).read_text(encoding="utf-8")
                self.assertEqual(pattern.findall(source), [])

    def test_service_methods_keep_their_names_and_kinds(self):
        from cloud.backup_service import BackupService
        self.assertEqual(len(dict(SERVICE_METHOD_KINDS)), 81)
        kinds = {"function": types.FunctionType, "staticmethod": staticmethod, "classmethod": classmethod}
        for name, kind in SERVICE_METHOD_KINDS:
            with self.subTest(name=name):
                self.assertTrue(hasattr(BackupService, name))
                self.assertIs(type(inspect.getattr_static(BackupService, name)), kinds[kind])

    def test_mixin_order(self):
        from cloud.backup_service import BackupService
        self.assertEqual([klass.__name__ for klass in BackupService.__mro__],
                         ["BackupService", *SPLIT_MIXINS, "object"])

    def test_no_method_is_defined_in_two_classes(self):
        from cloud.backup_service import BackupService
        owners = {}
        for klass in BackupService.__mro__[:-1]:
            for name, value in vars(klass).items():
                if isinstance(value, (types.FunctionType, staticmethod, classmethod)):
                    owners.setdefault(name, []).append(klass.__name__)
        self.assertEqual({name: where for name, where in owners.items() if len(where) > 1}, {})

    def test_now_patch_helper_covers_every_backup_module(self):
        from backup_time_patch import BACKUP_NOW_MODULES
        binders = set()
        for path in sorted((ROOT / "cloud").glob("backup_*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in tree.body:
                if isinstance(node, ast.FunctionDef) and node.name == "_now":
                    binders.add("cloud." + path.stem)
                elif isinstance(node, ast.ImportFrom) and "_now" in {a.asname or a.name for a in node.names}:
                    binders.add("cloud." + path.stem)
        self.assertEqual(binders, set(BACKUP_NOW_MODULES) | {"cloud.backup_shared"})
        # Functions inside backup_shared read its own _now, which no patch reaches; keep them free of it.
        shared = ast.parse((ROOT / "cloud" / "backup_shared.py").read_text(encoding="utf-8"))
        callers = [node.name for node in shared.body if isinstance(node, ast.FunctionDef)
                   and any(isinstance(n, ast.Name) and n.id == "_now" for n in ast.walk(node))]
        self.assertEqual(callers, [])

    def test_boundary_check_names_the_same_package_source(self):
        # _boundary_ok (rehearsal mixin) calls BackupMediaMixin._module_package_source by class name.
        from cloud.backup_media import BackupMediaMixin
        from cloud.backup_service import BackupService
        self.assertIs(BackupService._module_package_source, BackupMediaMixin._module_package_source)


if __name__ == "__main__":
    unittest.main()
