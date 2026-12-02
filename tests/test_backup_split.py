"""The backup service re-exports the shared constants/helpers as the very same objects."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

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


if __name__ == "__main__":
    unittest.main()
