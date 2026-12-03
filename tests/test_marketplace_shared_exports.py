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


if __name__ == "__main__":
    unittest.main()
