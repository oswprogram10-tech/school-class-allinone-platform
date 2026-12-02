"""The marketplace module re-exports the shared constants/helpers as the very same objects."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MOVED_NAMES = (
    "BUILTIN_GAME_VERSION",
    "_game_assignment_visible",
    "shared_game_storage_prefix",
    "PAGE_SIZES",
    "DEFAULT_PAGE_SIZE",
    "MAX_SCAN_PER_REQUEST",
    "READY_SOURCES",
    "_SHARE_TEXT_LIMIT",
    "COLLECTION_KINDS",
    "COLLECTION_NAME_LIMIT",
    "COLLECTION_DESCRIPTION_LIMIT",
    "COLLECTION_ITEM_LIMIT",
    "COLLECTION_SCAN_LIMIT",
    "COPY_JOB_PENDING_STALE_SECONDS",
    "COPY_JOB_KEY_PATTERN",
    "DURATION_FILTERS",
    "REVIEW_FILTERS",
    "_metadata_text_list",
    "_metadata_minutes",
    "_duration_bucket",
    "normalize_search_text",
    "search_blob_from_fields",
    "_iso_text",
)

# MarketplaceService is split into section mixins; every split module ships and never imports
# cloud.marketplace (that module imports them).
SPLIT_MODULES = (
    "cloud/marketplace_fit.py",
    "cloud/marketplace_search.py",
    "cloud/marketplace_ranking.py",
    "cloud/marketplace_detail.py",
    "cloud/marketplace_reports.py",
    "cloud/marketplace_collections.py",
    "cloud/marketplace_copy.py",
)

# The method names of MarketplaceService before the split (origin/main), written out so that a
# method lost on the way to a mixin fails here.
SERVICE_METHOD_NAMES = (
    "__init__", "_server_game_service", "_teacher", "covers", "_cover_owner", "_with_covers",
    "cover_save", "cover_read", "cover_remove", "covers_mine", "_payment_info",
    "_require_share_access", "_problem_share_doc", "_game_share_doc", "_builtin_game_id",
    "_builtin_share", "_builtin_row", "_blob", "_learning_specs", "_standards",
    "_safe_review_history", "_review", "_fit", "_safe_metadata", "_fit_matches", "_problem_row",
    "_game_row", "_server_game_row", "_game_content_row", "_game_content_stream", "_typed_stream",
    "_problem_stream", "_game_stream", "_server_share_view", "_server_stream", "_parse_cursor",
    "_problem_question_type", "search", "_search", "_popular_store", "_usage_owner",
    "_record_usage", "_visible_row", "_source_label", "popular", "_popular", "_search_popular",
    "_featured_input", "_reviewer_teacher_id", "featured_list", "featured_save", "featured_remove",
    "item", "_item", "_zip_bytes", "_problem_package_bytes", "download", "_download",
    "report_problem_share", "list_problem_share_reports", "report_game_share",
    "report_game_content_share", "review_problem_share_report", "_collection_name",
    "_collection_kind", "_collection_description", "_collection_id", "_collection_doc",
    "_owner_collection_items", "_collection_summary", "list_collections", "create_collection",
    "update_collection", "delete_collection", "_resolve_collection_source",
    "_collection_item_state", "get_collection", "add_collection_item", "remove_collection_item",
    "reorder_collection_items", "_copy_fingerprint", "_seconds_since", "_copy_job_ref",
    "_claim_copy_job", "_set_copy_job", "_problem_copy_review", "_copy_problem_and_assign",
    "_copy_builtin_and_assign", "_copy_game_and_assign", "copy_and_assign", "_file_stem",
)


class MarketplaceSharedExportTests(unittest.TestCase):
    def test_marketplace_reexports_the_same_objects(self):
        from cloud import marketplace, marketplace_shared
        for name in MOVED_NAMES:
            with self.subTest(name=name):
                self.assertIs(getattr(marketplace, name), getattr(marketplace_shared, name))

    def test_shared_module_imports_no_other_marketplace_module(self):
        source = (ROOT / "cloud" / "marketplace_shared.py").read_text(encoding="utf-8")
        pattern = re.compile(r"^\s*(from\s+(\.|cloud\.)marketplace|import\s+cloud\.marketplace)", re.M)
        self.assertEqual(pattern.findall(source), [])

    def test_new_module_is_in_both_deploy_allowlists(self):
        docker_rules = (ROOT / ".dockerignore").read_text(encoding="utf-8-sig").splitlines()
        self.assertIn("!cloud/marketplace_shared.py", docker_rules)
        deploy_source = (ROOT / "scripts" / "firebase_deploy.py").read_text(encoding="utf-8")
        self.assertIn('"cloud/marketplace_shared.py"', deploy_source)

    def test_split_modules_are_deploy_listed(self):
        docker_rules = (ROOT / ".dockerignore").read_text(encoding="utf-8-sig").splitlines()
        deploy_source = (ROOT / "scripts" / "firebase_deploy.py").read_text(encoding="utf-8")
        for path in SPLIT_MODULES:
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file())
                self.assertIn("!" + path, docker_rules)
                self.assertIn(f'"{path}"', deploy_source)

    def test_split_modules_do_not_import_marketplace(self):
        pattern = re.compile(r"from\s+\.marketplace\s+import|from\s+cloud\.marketplace\s+import"
                             r"|import\s+cloud\.marketplace\b(?!_)")
        for path in SPLIT_MODULES:
            with self.subTest(path=path):
                source = (ROOT / path).read_text(encoding="utf-8")
                self.assertEqual(pattern.findall(source), [])

    def test_service_methods_keep_their_names(self):
        import inspect
        import types
        from cloud.marketplace import MarketplaceService
        self.assertEqual(len(set(SERVICE_METHOD_NAMES)), 91)
        available = set(dir(MarketplaceService))
        for name in SERVICE_METHOD_NAMES:
            with self.subTest(name=name):
                self.assertIn(name, available)
                raw = inspect.getattr_static(MarketplaceService, name)
                self.assertIsInstance(raw, (staticmethod, classmethod, property, types.FunctionType))


if __name__ == "__main__":
    unittest.main()
