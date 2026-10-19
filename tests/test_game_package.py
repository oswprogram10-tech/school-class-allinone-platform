import hashlib
import io
import json
import unittest
import zipfile

from cloud.game_package import inspect_package
from cloud.game_service import GameService
from cloud.identity import IdentityError


PROHIBITED_EXTENSIONS = {".exe", ".dll", ".bat"}
WINDOWS_DEVICE_NAMES = {"con", "nul", "com1", "lpt1"}


def make_archive(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def inspect(payload):
    return inspect_package(
        payload,
        approved_catalog=[],
        prohibited_extensions=PROHIBITED_EXTENSIONS,
        windows_device_names=WINDOWS_DEVICE_NAMES,
    )


class GamePackageInspectionTests(unittest.TestCase):
    def test_existing_game_service_inspection_entrypoint_remains_compatible(self):
        service = GameService.__new__(GameService)

        result = service.inspect_package({"catalog_id": "quiz-cards"})

        self.assertTrue(result["valid"])
        self.assertEqual(result["manifest"]["id"], "quiz-cards")

    def test_valid_archive_preserves_metadata_and_source_bytes(self):
        manifest = {"id": "demo-game", "runtime": {"type": "static"}}
        source = make_archive({"manifest.json": json.dumps(manifest), "index.html": "<h1>Game</h1>"})

        result = inspect(source)

        self.assertTrue(result["valid"])
        self.assertEqual(result["manifest"], manifest)
        self.assertEqual(result["file_count"], 2)
        self.assertEqual(result["sha256"], hashlib.sha256(source).hexdigest())
        self.assertEqual(result["_source_bytes"], source)

    def test_catalog_package_is_materialized_and_inspected(self):
        catalog = [{"id": "sample", "package_files": {
            "manifest.json": json.dumps({"id": "sample"}),
            "index.html": "sample",
        }}]

        result = inspect_package(
            {"catalog_id": "sample"},
            approved_catalog=catalog,
            prohibited_extensions=PROHIBITED_EXTENSIONS,
            windows_device_names=WINDOWS_DEVICE_NAMES,
        )

        self.assertTrue(result["valid"])
        self.assertEqual(result["manifest"], {"id": "sample"})

    def test_missing_catalog_item_keeps_error_contract(self):
        with self.assertRaises(IdentityError) as raised:
            inspect({"catalog_id": "missing"})
        self.assertEqual(raised.exception.code, "CATALOG_NOT_FOUND")
        self.assertEqual(raised.exception.status, 404)

    def test_invalid_base64_keeps_error_contract(self):
        with self.assertRaises(IdentityError) as raised:
            inspect({"package_base64": "%%%not-base64%%%"})
        self.assertEqual(raised.exception.code, "INVALID_PACKAGE")

    def test_bad_zip_is_rejected(self):
        with self.assertRaises(IdentityError) as raised:
            inspect(b"not a zip archive")
        self.assertEqual(raised.exception.code, "BAD_ZIP_FILE")

    def test_zip_slip_and_reserved_names_are_rejected(self):
        for filename, expected in (("../outside.txt", "ZIP_SLIP_DETECTED"),
                                   ("CON.txt", "RESERVED_DEVICE_NAME")):
            with self.subTest(filename=filename):
                with self.assertRaises(IdentityError) as raised:
                    inspect(make_archive({filename: "blocked"}))
                self.assertEqual(raised.exception.code, expected)

    def test_executable_extension_marks_package_invalid(self):
        result = inspect(make_archive({
            "manifest.json": json.dumps({"id": "demo-game"}),
            "run.exe": "not executable",
        }))

        self.assertFalse(result["valid"])
        self.assertIn("금지된 실행 파일 확장자입니다: run.exe", result["reasons"])

    def test_missing_manifest_marks_package_invalid(self):
        result = inspect(make_archive({"index.html": "<h1>Game</h1>"}))
        self.assertFalse(result["valid"])
        self.assertIn("manifest.json 파일이 누락되었습니다.", result["reasons"])


if __name__ == "__main__":
    unittest.main()
