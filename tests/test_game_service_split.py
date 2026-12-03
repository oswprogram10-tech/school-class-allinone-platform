"""The game service split keeps every name and method of ``cloud.game_service`` reachable."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Module-level definitions moved from cloud/game_service.py to cloud/game_service_shared.py
# (constants, functions and AdminReviewer, in their original order). game_service re-exports them.
MOVED_NAMES = (
    "VERIFIED_CONTENT_SESSION_STATUSES", "_report_iso", "_report_sort_key", "_report_later",
    "_report_earlier", "_game_report_label", "_safe_id", "_timing_safe_match",
    "_module_content_url", "GAME_CONTENT_GRANTS", "GAME_CONTENT_GRANT_SECONDS",
    "GAME_REVOKED_MESSAGE", "_GRANT_TOKEN_RE", "ROOM_LIVE_CACHE_SECONDS", "ROOM_LIVE_CACHE_MAX",
    "_room_live_cache", "_room_live_lock", "_clear_room_cache", "_room_live",
    "_module_grant_url", "_grant_doc_id", "_parse_content_grant_path", "_module_storage_prefix",
    "_install_id", "_shared_game_id", "_shared_install_id", "GAME_PRODUCTS", "GAME_VERSIONS",
    "PRODUCT_POINTER_LAYOUT", "_VERSION_RE", "_CONTENT_HASH_RE", "_product_id",
    "_version_doc_id", "_is_pointer", "_extract_package_files", "POINTER_CACHE_SECONDS",
    "POINTER_CACHE_MAX", "_pointer_cache", "_pointer_lock", "_clear_pointer_cache",
    "_pointer_cached", "_version_state", "_latest_product_version_id",
    "_latest_approved_version", "_resolve_pointer", "_share_text", "_share_path",
    "_manifest_runtime", "_require_no_inline_script", "SHARED_GAME_TERMS_VERSION",
    "SHARED_GAME_MAX_PACKAGE_BYTES", "SHARED_GAME_MAX_MANIFEST_BYTES",
    "SHARED_GAME_MAX_PREVIEW_FILES", "SHARED_GAME_PREVIEW_BYTES", "SUBMISSION_TERMS_VERSION",
    "SUBMISSION_MAX_REASON_CHARS", "SUBMISSION_MAX_REQUEST_BYTES", "GAME_PACKAGE_REVIEWER_ENV",
    "AdminReviewer", "GAME_STORAGE_QUOTA_ENV", "GAME_DAILY_DOWNLOAD_QUOTA_ENV",
    "DEFAULT_GAME_STORAGE_QUOTA_BYTES", "DEFAULT_GAME_DAILY_DOWNLOAD_QUOTA_BYTES",
    "GAME_SHARE_REPORTS", "GAME_USAGE_DAILY", "_share_endpoints", "_share_transports",
    "_share_permissions", "SDK_PERMISSION_NAMES", "SDK_PROGRESS_MIN_GAP_SECONDS",
    "SDK_PROGRESS_STAGE_MAX", "SDK_SCORE_LIMIT", "SDK_DURATION_LIMIT_MS", "SDK_COUNT_LIMIT",
    "SDK_CHECK_LIMIT", "SDK_CONTENT_ID", "_sdk_major_value", "_sdk_content_scoring",
    "_sdk_permission_list", "_sdk_utcnow", "_sdk_number", "_sdk_alias", "BUILTIN_GAMES",
    "BUILTIN_PRODUCT_SOURCES", "BUILTIN_PRODUCT_CONFIG_COLLECTION",
    "BUILTIN_PRODUCT_CONFIG_DOC", "BUILTIN_PRODUCT_UNAVAILABLE_MESSAGE",
    "GAME_ROOM_REOPEN_REQUIRED_MESSAGE", "_builtin_product_unavailable",
    "REMOVED_ENGINE_GAME_IDS", "REMOVED_ENGINE_GAME_TITLES", "ENGINE_GAME_RETIRED_MESSAGE",
    "_engine_game_retired", "_load_builtin_config", "_builtin_product_module",
    "TEACHER_GAME_LIBRARY", "MERGED_BUILTIN_IDS", "BUILTIN_MARKET_PREFIX",
    "BUILTIN_MARKET_PUBLISHED_AT", "BUILTIN_MARKET_INFO", "builtin_market_id",
    "builtin_game_from_market_id", "builtin_play_kind", "PLACEHOLDER_CATALOG_REASON",
    "APPROVED_CATALOG", "PROHIBITED_EXTENSIONS", "WINDOWS_DEVICE_NAMES", "_GAME_LOCK",
    "_GAME_FAILED_ATTEMPTS", "_MODULE_WRITES",
)

# The import names bound in cloud/game_service.py before the split (commit 2fb55218). Callers use
# some of them through the module (``cloud.game_service._shared_game_storage_prefix``).
BASE_IMPORT_NAMES = (
    "datetime", "timedelta", "timezone", "hashlib", "hmac", "io", "json", "mimetypes", "os",
    "random", "re", "secrets", "stat", "threading", "time", "uuid", "zipfile", "quote",
    "unquote", "storage", "IdentityError", "_timestamp", "search_blob_from_fields",
    "_shared_game_storage_prefix", "drop_quietly", "require_marketplace_access",
    "_inspect_game_package", "_inspect_package_signature", "_package_content_hash",
    "_package_content_hash_from_files", "_package_inline_script_findings", "game_scanning",
    "local_compat", "market_certificate", "check_rate_limit", "record_failed_attempt",
    "clear_failed_attempts", "_KNOWN_GAMES",
)


# GameService is split into section mixins (one line per step). Every split module ships and
# never imports cloud.game_service (that module imports them).
SPLIT_MODULES = (
    ("cloud/game_service_status.py", "GameStatusMixin"),
    ("cloud/game_service_report.py", "GameReportMixin"),
    ("cloud/game_service_rooms.py", "GameRoomsMixin"),
    ("cloud/game_service_sdk.py", "GameSdkMixin"),
    ("cloud/game_service_packages.py", "GamePackagesMixin"),
    ("cloud/game_service_shares.py", "GameSharesMixin"),
    ("cloud/game_service_submissions.py", "GameSubmissionsMixin"),
    ("cloud/game_service_installs.py", "GameInstallsMixin"),
)

# The methods of GameService before the split (commit 2fb55218) and how each is defined.
SERVICE_METHOD_KINDS = {
    "__init__": "function", "_teacher_uid": "function", "_reviewer_uids": "function",
    "_reviewer_uid": "function", "_is_self_review": "function", "_is_reviewer": "function",
    "_configured_nonnegative_limit": "staticmethod", "_game_storage_used": "function",
    "_enforce_game_storage_quota": "function", "_module_commit": "function",
    "_require_module_stopped": "function", "_storage_commit_guard": "function",
    "_record_game_download": "function", "get_game_usage": "function",
    "_verify_class_access": "function", "_moderation_block": "function", "_open_room": "function",
    "issue_content_grant": "function", "_store_content_grant": "function",
    "_issue_builtin_content_grant": "function", "_version_entry_file": "function",
    "_builtin_product_version": "function", "_builtin_student_path": "function",
    "_assert_room_reopened": "function", "_room_content_version": "function",
    "_generate_room_code": "function", "_owned_module": "function",
    "builtin_library_ids": "function", "builtin_in_library": "function",
    "_require_builtin_in_library": "function", "set_builtin_in_library": "function",
    "builtin_catalog": "function", "get_status": "function", "get_participation": "function",
    "_class_roster": "function", "get_class_game_report": "function",
    "_start_content_set": "function", "_matching_items": "staticmethod", "start_game": "function",
    "stop_game": "function", "release_game": "function", "join_room": "function",
    "sync_room": "function", "get_room_status": "function", "_assert_room_not_revoked": "function",
    "_sdk_info": "function", "_sdk_student_context": "function", "get_play_session": "function",
    "_matching_secret": "function", "_room_content_set": "function", "get_sdk_content": "function",
    "check_sdk_pair": "function", "save_sdk_progress": "function", "save_sdk_result": "function",
    "get_sdk_results": "function", "get_room_state": "function", "leave_room": "function",
    "get_catalog": "function", "inspect_package": "function",
    "_approved_catalog_by_hash": "function", "_assess_package_source": "function",
    "_stage_package_bytes": "function", "_write_game_artifact": "function",
    "_enforce_artifact_quota": "function", "_manifest_runtime_fields": "staticmethod",
    "_new_product_doc": "staticmethod", "_new_version_doc": "staticmethod",
    "_share_public": "staticmethod", "_submission_share_binding_matches": "staticmethod",
    "_share_submission_is_current": "function", "list_game_shares": "function",
    "list_my_game_shares": "function", "get_game_share": "function",
    "report_game_share": "function", "list_game_share_reports": "function",
    "review_game_share_report": "function", "_share_file_index": "staticmethod",
    "publish_game_share": "function", "withdraw_game_share": "function",
    "install_game_share": "function", "_installed_archive_content_hash": "function",
    "_record_game_scan": "function", "_scan_game_bytes": "function",
    "_inspect_submission_bytes": "function", "_submission_package_view": "staticmethod",
    "inspect_submission": "function", "_load_submission": "function",
    "_submission_view": "staticmethod", "submit_game_package": "function",
    "list_my_submissions": "function", "list_pending_submissions": "function",
    "list_submissions_for_review": "function", "get_submission": "function",
    "_read_submission_archive": "function", "_approved_submission_assessment": "function",
    "_kind_int": "staticmethod", "_market_cert_key": "staticmethod",
    "_publish_approved_game_share": "function", "approve_submission": "function",
    "reject_submission": "function", "revoke_submission": "function",
    "_select_install_ref": "function", "_submission_pointer_source": "function",
    "_submission_still_approved": "staticmethod", "_install_submission_pointer": "function",
    "_install_share_as_pointer": "function", "_install_pointer": "function",
    "install_submission": "function", "install_module": "function",
    "serve_module_content": "function", "rollback_module": "function",
    "_owned_pointer_module": "function", "set_module_version": "function",
    "list_module_versions": "function", "uninstall_module": "function",
    "get_module_data": "function",
}


# Module-level names that tests replace through tests/game_service_patch.py, and the GameService
# methods that read them.
PATCHED_GLOBAL_READERS = {
    "check_rate_limit": ("join_room",),
    "_sdk_utcnow": ("check_sdk_pair", "save_sdk_progress", "save_sdk_result"),
    "APPROVED_CATALOG": ("get_catalog", "inspect_package", "_approved_catalog_by_hash",
                         "install_module"),
}


class GameServiceSharedTests(unittest.TestCase):
    def test_game_service_reexports_the_same_objects(self):
        from cloud import game_service, game_service_shared
        self.assertEqual(len(set(MOVED_NAMES)), 110)
        for name in MOVED_NAMES:
            with self.subTest(name=name):
                self.assertIs(getattr(game_service, name), getattr(game_service_shared, name))

    def test_base_module_level_names_are_still_reachable(self):
        from cloud import game_service
        for name in MOVED_NAMES + BASE_IMPORT_NAMES + ("GameService",):
            with self.subTest(name=name):
                self.assertTrue(hasattr(game_service, name))

    def test_shared_module_imports_no_game_service_module(self):
        source = (ROOT / "cloud" / "game_service_shared.py").read_text(encoding="utf-8")
        # neither cloud.game_service nor any split module (cloud.game_service_*)
        pattern = re.compile(r"^\s*(from\s+(\.|cloud\.)game_service\w*|import\s+cloud\.game_service\w*"
                             r"|from\s+(\.|cloud)\s+import\s+.*\bgame_service\w*)", re.M)
        self.assertEqual(pattern.findall(source), [])

    def test_shared_module_is_in_both_deploy_allowlists(self):
        docker_rules = (ROOT / ".dockerignore").read_text(encoding="utf-8-sig").splitlines()
        self.assertIn("!cloud/game_service_shared.py", docker_rules)
        deploy_source = (ROOT / "scripts" / "firebase_deploy.py").read_text(encoding="utf-8")
        self.assertIn('"cloud/game_service_shared.py"', deploy_source)


class GameServiceSplitTests(unittest.TestCase):
    def test_split_modules_are_deploy_listed(self):
        docker_rules = (ROOT / ".dockerignore").read_text(encoding="utf-8-sig").splitlines()
        deploy_source = (ROOT / "scripts" / "firebase_deploy.py").read_text(encoding="utf-8")
        for path, _ in SPLIT_MODULES:
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file())
                self.assertIn("!" + path, docker_rules)
                self.assertIn(f'"{path}"', deploy_source)

    def test_split_modules_do_not_import_game_service(self):
        pattern = re.compile(r"from\s+(\.|cloud\.)game_service\s+import|import\s+cloud\.game_service\b(?!_)"
                             r"|from\s+(\.|cloud)\s+import\s+.*\bgame_service\b(?!_)")
        for path, _ in SPLIT_MODULES:
            with self.subTest(path=path):
                source = (ROOT / path).read_text(encoding="utf-8")
                self.assertEqual(pattern.findall(source), [])

    def test_service_methods_keep_their_names_and_kinds(self):
        import inspect
        import types
        from cloud.game_service import GameService
        self.assertEqual(len(SERVICE_METHOD_KINDS), 116)
        kinds = {staticmethod: "staticmethod", classmethod: "classmethod", types.FunctionType: "function"}
        for name, kind in SERVICE_METHOD_KINDS.items():
            with self.subTest(name=name):
                raw = inspect.getattr_static(GameService, name)
                self.assertEqual(kinds.get(type(raw)), kind)

    def test_mixins_follow_the_service_in_split_order(self):
        from cloud.game_service import GameService
        names = [cls.__name__ for cls in GameService.__mro__]
        self.assertEqual(names, ["GameService"] + [mixin for _, mixin in SPLIT_MODULES] + ["object"])
        for cls, (path, mixin) in zip(GameService.__mro__[1:], SPLIT_MODULES):
            with self.subTest(mixin=mixin):
                self.assertEqual(cls.__module__, "cloud." + Path(path).stem)

    def test_no_attribute_is_defined_twice_across_the_split_classes(self):
        from cloud.game_service import GameService
        seen = {}
        for cls in GameService.__mro__[:-1]:
            for name in vars(cls):
                if name in ("__module__", "__qualname__", "__doc__", "__dict__", "__weakref__",
                            "__firstlineno__", "__static_attributes__"):
                    continue
                with self.subTest(name=name):
                    self.assertNotIn(name, seen, f"{name} in {seen.get(name)} and {cls.__name__}")
                seen[name] = cls.__name__

    def test_review_list_statuses_class_attribute(self):
        from cloud.game_service import GameService
        from cloud.game_service_submissions import GameSubmissionsMixin
        self.assertEqual(GameService.REVIEW_LIST_STATUSES, ("pending_review", "approved", "rejected"))
        self.assertIn("REVIEW_LIST_STATUSES", vars(GameSubmissionsMixin))


class GameServicePatchHelperTests(unittest.TestCase):
    def test_patch_helper_lists_every_game_service_module(self):
        try:
            from game_service_patch import GAME_SERVICE_MODULES
        except ImportError:
            from tests.game_service_patch import GAME_SERVICE_MODULES
        on_disk = {"cloud." + path.stem for path in (ROOT / "cloud").glob("game_service*.py")}
        self.assertEqual(sorted(GAME_SERVICE_MODULES), sorted(on_disk))
        self.assertEqual(set(GAME_SERVICE_MODULES),
                         {"cloud.game_service", "cloud.game_service_shared"}
                         | {"cloud." + Path(path).stem for path, _ in SPLIT_MODULES})

    def test_patched_names_reach_the_moved_methods(self):
        # Tests replace these module-level names with patch_game_global; the methods that read them
        # must see the replacement wherever they live now.
        try:
            from game_service_patch import patch_game_global
        except ImportError:
            from tests.game_service_patch import patch_game_global
        from cloud.game_service import GameService
        for name, readers in PATCHED_GLOBAL_READERS.items():
            fake = object()
            with patch_game_global(name, fake):
                for method in readers:
                    with self.subTest(name=name, method=method):
                        self.assertIs(getattr(GameService, method).__globals__[name], fake)

    def test_patch_helper_start_and_stop(self):
        try:
            from game_service_patch import patch_game_global
        except ImportError:
            from tests.game_service_patch import patch_game_global
        from cloud.game_service import GameService
        for name, readers in PATCHED_GLOBAL_READERS.items():
            originals = {method: getattr(GameService, method).__globals__[name] for method in readers}
            fake = object()
            patcher = patch_game_global(name, fake)
            self.assertIs(patcher.start(), fake)
            try:
                for method in readers:
                    with self.subTest(name=name, method=method, state="started"):
                        self.assertIs(getattr(GameService, method).__globals__[name], fake)
            finally:
                patcher.stop()
            patcher.stop()  # a second stop is harmless
            for method in readers:
                with self.subTest(name=name, method=method, state="stopped"):
                    self.assertIs(getattr(GameService, method).__globals__[name], originals[method])

    def test_patch_helper_rejects_a_name_no_module_binds(self):
        # mock.patch.object(gs, "typo") raises; the helper must not turn a typo into a silent no-op.
        try:
            from game_service_patch import patch_game_global
        except ImportError:
            from tests.game_service_patch import patch_game_global
        with self.assertRaises(AttributeError):
            patch_game_global("no_such_game_service_name")


if __name__ == "__main__":
    unittest.main()
