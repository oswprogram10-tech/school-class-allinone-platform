"""Tests for the static wiki Hosting copy and its source freshness guard."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.firebase_prepare import prepare, wiki_entries, wiki_source_hash


ROOT = Path(__file__).resolve().parents[1]


class WikiPrepareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / "dist").mkdir(exist_ok=True)

    def write_wiki_dist(self, root, files=None):
        wiki = root / "wiki"
        dist = wiki / "dist"
        dist.mkdir(parents=True)
        (wiki / "src").mkdir()
        (wiki / "src" / "content.txt").write_text("synthetic wiki source", encoding="utf-8")
        for relative, data in (files or {"index.html": b"<h1>synthetic</h1>"}).items():
            target = dist / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        digest, count = wiki_source_hash(wiki)
        (dist / ".source-hash").write_text(
            json.dumps({"algorithm": "sha256", "source_hash": digest, "source_files": count}),
            encoding="utf-8",
        )
        return wiki

    def test_wiki_dist_is_copied_under_hosting_wiki(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write_wiki_dist(root, {"index.html": b"home", "_pagefind/pagefind.pf_index": b"index"})
            entries = wiki_entries(root)
            self.assertEqual(entries["wiki/index.html"], b"home")
            self.assertEqual(entries["wiki/_pagefind/pagefind.pf_index"], b"index")

        synthetic = {"wiki/index.html": b"home"}
        with patch("scripts.firebase_prepare.wiki_entries", return_value=synthetic):
            with tempfile.TemporaryDirectory(dir=ROOT / "dist") as temp:
                output = Path(temp) / "bundle"
                prepare(ROOT, output)
                self.assertEqual((output / "hosting/wiki/index.html").read_bytes(), b"home")

    def test_stale_wiki_build_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            wiki = self.write_wiki_dist(root)
            (wiki / "src" / "content.txt").write_text("changed", encoding="utf-8")
            with self.assertRaises(ValueError) as raised:
                wiki_entries(root)
            self.assertIn("wiki_build.py를 다시 실행", str(raised.exception))

    def test_non_allowlisted_wiki_files_are_not_copied(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write_wiki_dist(root, {
                "index.html": b"home",
                "secret.txt": b"private",
                "data.json": b"not Pagefind",
                "pagefind/pagefind-entry.json": b"pagefind metadata",
            })
            entries = wiki_entries(root)
            self.assertIn("wiki/index.html", entries)
            self.assertIn("wiki/pagefind/pagefind-entry.json", entries)
            self.assertNotIn("wiki/secret.txt", entries)
            self.assertNotIn("wiki/data.json", entries)

    def test_pagefind_search_module_is_copied(self):
        # Pagefind loads its search engine from pagefind/wasm.<lang>.pagefind; without it the
        # wiki search box stays on "Searching..." forever.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write_wiki_dist(root, {"index.html": b"home", "pagefind/wasm.unknown.pagefind": b"wasm"})
            self.assertEqual(wiki_entries(root)["wiki/pagefind/wasm.unknown.pagefind"], b"wasm")

    @unittest.skipUnless((ROOT / "wiki" / "dist").is_dir(), "wiki/dist가 없습니다")
    def test_real_build_is_copied_whole(self):
        dist = ROOT / "wiki" / "dist"
        built = {"wiki/" + p.relative_to(dist).as_posix() for p in dist.rglob("*") if p.is_file()} - {"wiki/.source-hash"}
        try:
            copied = set(wiki_entries(ROOT))
        except ValueError as stale:
            self.skipTest(str(stale))
        self.assertEqual(sorted(built - copied), [])

    def test_missing_wiki_keeps_existing_prepare_behaviour(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(wiki_entries(Path(temp)), {})


if __name__ == "__main__":
    unittest.main()
