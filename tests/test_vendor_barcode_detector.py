"""Paper-card QR fallback: bundled barcode-detector files stay intact and are shipped."""
import hashlib
import json
import re
import unittest
from pathlib import Path

from scripts.firebase_prepare import web_files

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / "교사용_프로그램" / "vendor" / "barcode-detector"


class VendorBarcodeDetectorTests(unittest.TestCase):
    def test_provenance_matches_every_file(self):
        provenance = json.loads((VENDOR / "PROVENANCE.json").read_text(encoding="utf-8"))
        names = {row["path"] for row in provenance["files"]}
        self.assertTrue({"polyfill.js", "zxing_reader.wasm"} <= names)
        for row in provenance["files"]:
            data = (VENDOR / row["path"]).read_bytes()
            self.assertEqual(len(data), row["bytes"], row["path"])
            self.assertEqual(hashlib.sha256(data).hexdigest(), row["sha256"], row["path"])

    def test_polyfill_pins_the_bundled_wasm_hash(self):
        polyfill = (VENDOR / "polyfill.js").read_text(encoding="utf-8")
        match = re.search(r"var fe=`([0-9a-f]{64})`", polyfill)
        self.assertIsNotNone(match, "ZXING_WASM_SHA256 value not found")
        self.assertIn("e.ZXING_WASM_SHA256=fe", polyfill)
        self.assertEqual(match.group(1), hashlib.sha256((VENDOR / "zxing_reader.wasm").read_bytes()).hexdigest())

    def test_online_build_lists_both_files(self):
        shipped = {relative.as_posix() for _, relative in web_files(ROOT / "교사용_프로그램")}
        self.assertIn("vendor/barcode-detector/polyfill.js", shipped)
        self.assertIn("vendor/barcode-detector/zxing_reader.wasm", shipped)

    def test_lan_server_serves_wasm_with_the_right_type(self):
        source = (ROOT / "서버" / "start_server.py").read_text(encoding="utf-8")
        self.assertIn("'.wasm'}", source)
        self.assertIn("content_type = 'application/wasm'", source)

    def test_vendor_files_are_not_line_ending_converted(self):
        rules = (ROOT / ".gitattributes").read_text(encoding="utf-8")
        self.assertIn("교사용_프로그램/vendor/** -text", rules)


if __name__ == "__main__":
    unittest.main()
