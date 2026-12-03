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


if __name__ == "__main__":
    unittest.main()
