"""Offline renderer/source-boundary checks; actual painting is a browser gate."""
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class InquiryPdfRendererTests(unittest.TestCase):
    def test_pinned_upstream_assets_match_provenance(self):
        vendor = ROOT / "cloud/site/vendor/pdfjs"
        record = json.loads((vendor / "PROVENANCE.json").read_text(encoding="utf-8"))
        self.assertEqual(record["version"], "6.4.299")
        self.assertTrue(record["npm_integrity"].startswith("sha512-"))
        for row in record["files"]:
            path = vendor / row["path"]
            self.assertTrue(path.resolve().is_relative_to(vendor.resolve()))
            data = path.read_bytes()
            self.assertEqual(len(data), row["bytes"], row["path"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), row["sha256"], row["path"])
        self.assertFalse(any("quickjs" in row["path"] for row in record["files"]))

    def test_renderer_never_embeds_raw_untrusted_pdf_or_remote_dependencies(self):
        source = (ROOT / "cloud/site/inquiry-pdf-viewer.mjs").read_text(encoding="utf-8")
        page = (ROOT / "cloud/site/inquiry-pdf-viewer.html").read_text(encoding="utf-8")
        for expected in ("isEvalSupported: false", "enableXfa: false", "credentials: 'same-origin'",
                         "cache: 'no-store'", "redirect: 'error'", "20 * 1024 * 1024", "4096 / base.width"):
            self.assertIn(expected, source)
        for forbidden in ("innerHTML", "eval(", "ScriptingManager", "http://", "https://", "<embed", "<object", "<iframe"):
            self.assertNotIn(forbidden, source + page)
        self.assertIn("default-src 'none'", page)
        self.assertIn("object-src 'none'", page)
        self.assertIn("connect-src 'self'", page)

    def test_lan_pdf_behavior_is_not_rewritten_in_source(self):
        for folder in ("학생용_프로그램", "교사용_프로그램"):
            source = (ROOT / folder / "inquiry.js").read_text(encoding="utf-8-sig")
            self.assertIn("pdfFrame.src = `/api/inquiry/file-download?file_id=", source)
            self.assertIn("let pdfCurrentPage = 1", source)


if __name__ == "__main__":
    unittest.main()
