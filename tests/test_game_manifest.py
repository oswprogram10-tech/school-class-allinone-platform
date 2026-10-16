"""Unit tests for game module manifest schema v1.0 and security verification."""
import json
import importlib
import os
from pathlib import Path
import secrets
import tempfile
import unittest

from 서버.game_manifest import (
    validate_manifest_dict,
    validate_module_files,
    load_and_validate_manifest,
    ManifestError,
    ManifestSecurityError,
)

SAMPLE_VALID_MANIFEST = {
    "schema_version": "1.0",
    "id": "edu-math-runner",
    "name": "수학 런닝 어드벤처",
    "version": "1.0.0",
    "author": "한국교육개발연구회",
    "description": "분수와 소수를 해결하는 2D 횡스크롤 게임",
    "category": "수학",
    "runtime": {
        "type": "node_builtin",
        "entry_file": "server.js",
        "min_node_version": ">=22.5.0",
        "bundled_dependencies": True,
    },
    "endpoints": {
        "teacher": "/teacher/",
        "student": "/student/",
        "studio": None,
        "health": "/api/health",
    },
    "transports": ["http", "websocket"],
    "permissions": {
        "scope_required": True,
        "allowed_roles": ["teacher", "student"],
    },
    "storage": {
        "persists_data": True,
        "data_dir": "data/",
        "backup_supported": True,
    },
}


class GameManifestValidationTests(unittest.TestCase):
    def test_valid_manifest_passes_validation(self):
        result = validate_manifest_dict(SAMPLE_VALID_MANIFEST)
        self.assertEqual(result["id"], "edu-math-runner")
        self.assertEqual(result["schema_version"], "1.0")
        self.assertEqual(result["runtime"]["type"], "node_builtin")
        self.assertEqual(result["endpoints"]["student"], "/student/")
        self.assertEqual(result["endpoints"]["teacher"], "/teacher/")

    def test_reject_unsupported_schema_version(self):
        data = dict(SAMPLE_VALID_MANIFEST, schema_version="2.0")
        with self.assertRaises(ManifestError) as ctx:
            validate_manifest_dict(data)
        self.assertIn("지원하지 않는 schema_version", str(ctx.exception))

    def test_reject_invalid_or_reserved_ids(self):
        # Upper case not allowed
        with self.assertRaises(ManifestError):
            validate_manifest_dict(dict(SAMPLE_VALID_MANIFEST, id="MathRunner"))

        # Too short (< 2)
        with self.assertRaises(ManifestError):
            validate_manifest_dict(dict(SAMPLE_VALID_MANIFEST, id="a"))

        # Reserved IDs
        for reserved in ["admin", "api", "system", "vote", "play", "classroom"]:
            with self.assertRaises(ManifestError):
                validate_manifest_dict(dict(SAMPLE_VALID_MANIFEST, id=reserved))

    def test_reject_invalid_version(self):
        with self.assertRaises(ManifestError):
            validate_manifest_dict(dict(SAMPLE_VALID_MANIFEST, version="v1.0"))
        with self.assertRaises(ManifestError):
            validate_manifest_dict(dict(SAMPLE_VALID_MANIFEST, version="1.0"))

    def test_reject_path_traversal_in_entry_file(self):
        for evil in ["../server.js", "..\\server.js", "/server.js", "C:/server.js"]:
            data = json.loads(json.dumps(SAMPLE_VALID_MANIFEST))
            data["runtime"]["entry_file"] = evil
            with self.assertRaises(ManifestSecurityError):
                validate_manifest_dict(data)

    def test_reject_path_traversal_in_endpoints(self):
        for evil in ["../evil", "/../evil", "http://attacker.com/evil"]:
            data = json.loads(json.dumps(SAMPLE_VALID_MANIFEST))
            data["endpoints"]["student"] = evil
            with self.assertRaises(ManifestSecurityError):
                validate_manifest_dict(data)

    def test_reject_path_traversal_in_data_dir(self):
        for evil in ["../data/", "/data/", "C:/data/"]:
            data = json.loads(json.dumps(SAMPLE_VALID_MANIFEST))
            data["storage"]["data_dir"] = evil
            with self.assertRaises(ManifestSecurityError):
                validate_manifest_dict(data)

    def test_reject_unbundled_node_package(self):
        data = json.loads(json.dumps(SAMPLE_VALID_MANIFEST))
        data["runtime"]["bundled_dependencies"] = False
        with self.assertRaises(ManifestError):
            validate_manifest_dict(data)

    def test_static_manifest_valid(self):
        data = {
            "schema_version": "1.0",
            "id": "quiz-game",
            "name": "퀴즈 게임",
            "version": "1.0.0",
            "author": "교사김철수",
            "description": "정적 퀴즈 웹 모듈",
            "runtime": {
                "type": "static",
                "entry_file": "index.html",
                "bundled_dependencies": True,
            },
            "endpoints": {
                "teacher": None,
                "student": "/index.html",
                "studio": None,
                "health": None,
            },
            "transports": ["http"],
            "permissions": {
                "scope_required": False,
                "allowed_roles": ["student"],
            },
            "storage": {
                "persists_data": False,
                "backup_supported": False,
            },
        }
        res = validate_manifest_dict(data)
        self.assertEqual(res["runtime"]["type"], "static")
        self.assertIsNone(res["endpoints"]["teacher"])


class GameManifestFileSecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        from 서버.game_crypto import ed25519_publickey
        self.test_key_id = "ephemeral-test-authority"
        self.test_seed = secrets.token_bytes(32)
        self.test_trusted_keys = {self.test_key_id: ed25519_publickey(self.test_seed).hex()}

    def tearDown(self):
        self.tmp.cleanup()

    def test_missing_entry_file_raises_error(self):
        manifest = validate_manifest_dict(SAMPLE_VALID_MANIFEST)
        with self.assertRaises(ManifestError):
            validate_module_files(self.dir, manifest, is_builtin=True)

    def test_reject_prohibited_extensions(self):
        manifest = validate_manifest_dict(SAMPLE_VALID_MANIFEST)
        (self.dir / "server.js").write_text("// ok", encoding="utf-8")
        (self.dir / "malicious.bat").write_text("calc.exe", encoding="utf-8")

        with self.assertRaises(ManifestSecurityError) as ctx:
            validate_module_files(self.dir, manifest, is_builtin=True)
        self.assertIn("실행 금지된 확장자 파일", str(ctx.exception))

    def test_reject_unsigned_server_module_in_standard_env(self):
        from 서버.game_crypto import create_package_signature
        manifest = validate_manifest_dict(SAMPLE_VALID_MANIFEST)
        (self.dir / "server.js").write_text("// ok", encoding="utf-8")

        # Built-in is allowed without signature
        validate_module_files(self.dir, manifest, is_builtin=True)

        # Non-builtin unsigned server module MUST be rejected
        with self.assertRaises(ManifestSecurityError) as ctx:
            validate_module_files(self.dir, manifest, is_builtin=False)
        self.assertIn("미서명 서버형 모듈", str(ctx.exception))

        # Synthetic/mock invalid signature MUST be rejected
        (self.dir / "package.sig").write_text("ED25519_SYNTHETIC_SIGNATURE", encoding="utf-8")
        with self.assertRaises(ManifestSecurityError) as ctx:
            validate_module_files(self.dir, manifest, is_builtin=False)
        self.assertIn("올바른 JSON", str(ctx.exception))

        # Real Ed25519 signature over package contents MUST be accepted
        (self.dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        create_package_signature(self.dir, self.test_seed, self.test_key_id)
        validate_module_files(self.dir, manifest, is_builtin=False, trusted_keys=self.test_trusted_keys)

        # Tampering with any file after signing MUST be rejected
        (self.dir / "server.js").write_text("// tampered content", encoding="utf-8")
        with self.assertRaises(ManifestSecurityError) as ctx:
            validate_module_files(self.dir, manifest, is_builtin=False, trusted_keys=self.test_trusted_keys)
        self.assertIn("변조", str(ctx.exception))

        # Restore server.js and re-sign
        (self.dir / "server.js").write_text("// ok", encoding="utf-8")
        create_package_signature(self.dir, self.test_seed, self.test_key_id)
        validate_module_files(self.dir, manifest, is_builtin=False, trusted_keys=self.test_trusted_keys)

    def test_hidden_files_are_covered_by_the_signature(self):
        crypto = importlib.import_module("서버.game_crypto")
        create_package_signature = crypto.create_package_signature
        verify_package_signature = crypto.verify_package_signature
        manifest = validate_manifest_dict(SAMPLE_VALID_MANIFEST)
        (self.dir / "server.js").write_text("// ok", encoding="utf-8")
        (self.dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        create_package_signature(self.dir, self.test_seed, self.test_key_id)
        self.assertTrue(verify_package_signature(self.dir, self.test_trusted_keys)[0])
        (self.dir / ".hidden-config").write_text("trusted", encoding="utf-8")
        self.assertFalse(verify_package_signature(self.dir, self.test_trusted_keys)[0])

    def test_production_trust_store_rejects_ephemeral_test_key(self):
        crypto = importlib.import_module("서버.game_crypto")
        create_package_signature = crypto.create_package_signature
        verify_package_signature = crypto.verify_package_signature
        (self.dir / "payload.txt").write_text("test", encoding="utf-8")
        create_package_signature(self.dir, self.test_seed, self.test_key_id)
        self.assertFalse(verify_package_signature(self.dir)[0])

    def test_static_module_allowed_without_signature(self):
        static_manifest_raw = {
            "schema_version": "1.0",
            "id": "static-cards",
            "name": "카드 매칭",
            "version": "1.0.0",
            "author": "홍길동",
            "runtime": {
                "type": "static",
                "entry_file": "index.html",
                "bundled_dependencies": True,
            },
            "endpoints": {
                "teacher": None,
                "student": "/index.html",
            },
            "transports": ["http"],
            "permissions": {
                "scope_required": False,
                "allowed_roles": ["student"],
            },
            "storage": {
                "persists_data": False,
                "backup_supported": False,
            },
        }
        manifest = validate_manifest_dict(static_manifest_raw)
        (self.dir / "index.html").write_text("<h1>Cards</h1>", encoding="utf-8")

        # Static module should validate cleanly without any signature
        validate_module_files(self.dir, manifest, is_builtin=False)


if __name__ == "__main__":
    unittest.main()
