from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jsonschema import Draft202012Validator
from packages.contracts.checker import (
    LOCK_PATH,
    ModuleCheckError,
    _archive_names,
    _load_lock,
    _verify_lock_entry,
    check_module,
    compute_content_sha256,
    load_v2_schema,
    safe_relative_path,
    validate_contract_file,
    validate_v2_semantics,
)
from packages.contracts.v1_adapter import adapt_v1_manifest


class GameContractTests(unittest.TestCase):
    def setUp(self):
        self.example = json.loads(
            (ROOT / "packages/contracts/examples/game-module-v2.example.json").read_text(encoding="utf-8")
        )

    def test_v2_schema_is_valid_and_example_matches(self):
        schema = load_v2_schema()
        Draft202012Validator.check_schema(schema)
        self.assertEqual(list(Draft202012Validator(schema).iter_errors(self.example)), [])
        result = validate_contract_file(ROOT / "packages/contracts/examples/game-module-v2.example.json")
        self.assertTrue(result["valid"])
        self.assertFalse(result["publishable"])

    def test_platform_architecture_matrix_rejects_impossible_pairings(self):
        malformed = json.loads(json.dumps(self.example))
        malformed["compatibility"]["platforms"][0]["os"] = "ios"
        with self.assertRaisesRegex(ModuleCheckError, "OS/architecture"):
            validate_v2_semantics(malformed)

    def test_v2_rejects_unknown_command_fields_and_unsafe_paths(self):
        malformed = json.loads(json.dumps(self.example))
        malformed["entrypoints"]["server_command"] = "powershell.exe"
        with self.assertRaises(ModuleCheckError):
            validate_v2_semantics(malformed)

        self.assertEqual(safe_relative_path("assets/국어/낱말.png", "test"), "assets/국어/낱말.png")
        for path in ("../outside", "assets/../../outside", "/absolute/file", r"assets\file", "assets/%2e%2e/file", "C:/outside", "assets/CON.txt"):
            with self.subTest(path=path), self.assertRaises(ModuleCheckError):
                safe_relative_path(path, "test")

    def test_unicode_asset_paths_are_valid_and_version_ranges_are_required(self):
        manifest = json.loads(json.dumps(self.example))
        manifest["rights"]["asset_licenses"] = [{"path": "assets/국어/낱말.png", "license": "CC-BY-4.0", "source": "https://example.org/asset"}]
        validate_v2_semantics(manifest)
        del manifest["compatibility"]["runtimes"]
        with self.assertRaises(ModuleCheckError):
            validate_v2_semantics(manifest)

    def test_supported_mode_requires_verified_status_and_required_artifact(self):
        malformed = json.loads(json.dumps(self.example))
        malformed["modes"]["solo"] = {
            "availability": "supported",
            "verification": "not_run",
            "reason": None,
        }
        with self.assertRaisesRegex(ModuleCheckError, "검증을 통과"):
            validate_v2_semantics(malformed)

        malformed["modes"]["solo"]["verification"] = "verified"
        malformed["artifacts"]["client"] = None
        with self.assertRaisesRegex(ModuleCheckError, "v2 계약 위반"):
            validate_v2_semantics(malformed)

    def test_payload_digest_excludes_manifest_and_signature_but_covers_assets(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "index.html").write_text("one", encoding="utf-8")
            (root / "manifest.json").write_text('{"version":"1.0.0"}', encoding="utf-8")
            first = compute_content_sha256(root)
            (root / "manifest.json").write_text('{"version":"2.0.0"}', encoding="utf-8")
            (root / "package.sig").write_text("signature", encoding="utf-8")
            self.assertEqual(first, compute_content_sha256(root))
            (root / "index.html").write_text("two", encoding="utf-8")
            self.assertNotEqual(first, compute_content_sha256(root))

    def test_legacy_adapter_never_claims_solo_support_or_publishability(self):
        module_dir = ROOT / "서버/installed_modules/drawer-sort"
        manifest = json.loads((module_dir / "manifest.json").read_text(encoding="utf-8"))
        view = adapt_v1_manifest(manifest, module_dir)
        self.assertFalse(view["publishable"])
        self.assertEqual(view["modes"]["solo"], "unverified")
        self.assertEqual(view["identity"]["publisher_id"], "legacy")

    def test_existing_installed_packages_match_immutable_release_lock(self):
        lock = _load_lock(LOCK_PATH)
        expected_ids = {"colorful-lab", "drawer-sort", "edu-road", "shape-clippers"}
        checked = set()
        for module_dir in sorted((ROOT / "서버/installed_modules").iterdir()):
            if not (module_dir / "manifest.json").is_file():
                continue
            result = check_module(module_dir, lock)
            checked.add(result["id"])
            self.assertTrue(result["valid"])
            self.assertFalse(result["publishable"])
        self.assertEqual(checked, expected_ids)

    def test_release_lock_rejects_reusing_version_with_different_package_bytes(self):
        lock = _load_lock(LOCK_PATH)
        module_dir = ROOT / "서버/installed_modules/drawer-sort"
        with self.assertRaisesRegex(ModuleCheckError, "덮어쓸 수 없습니다"):
            _verify_lock_entry(
                "legacy/drawer-sort@1.0.0",
                module_dir,
                "f" * 64,
                lock,
            )

    def test_archive_path_and_static_executable_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / "unsafe.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("../escape.js", "x")
            with self.assertRaises(ModuleCheckError):
                _archive_names(archive, static_client=True)

            archive = Path(temp) / "executable.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("bin/game.exe", "x")
            with self.assertRaises(ModuleCheckError):
                _archive_names(archive, static_client=True)


if __name__ == "__main__":
    unittest.main()