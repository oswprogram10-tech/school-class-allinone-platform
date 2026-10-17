"""Unit tests for GameRegistry: discovery, validation, ports, and legacy compatibility."""
import json
import importlib
from pathlib import Path
import secrets
import tempfile
import unittest

from 서버.game_registry import GameRegistry, BUILTIN_LEGACY_MODULES
from 서버.game_ports import PortPool, LEGACY_FIXED_PORTS

ROOT = Path(__file__).resolve().parents[1]


class GameRegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.installed_dir = Path(self.tmp.name) / "installed_modules"
        self.installed_dir.mkdir(parents=True, exist_ok=True)
        crypto = importlib.import_module("서버.game_crypto")
        self.test_key_id = "ephemeral-test-authority"
        self.test_seed = secrets.token_bytes(32)
        self.test_trusted_keys = {self.test_key_id: crypto.ed25519_publickey(self.test_seed).hex()}
        self.registry = GameRegistry(
            ROOT, installed_modules_dir=self.installed_dir, load_builtins=True,
            trusted_keys=self.test_trusted_keys,
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_builtins_are_loaded(self):
        # 3 server built-ins + 2 static built-ins
        expected_builtins = ["alley8", "donut", "pico", "fraction_blitz", "word_match"]
        for key in expected_builtins:
            self.assertIn(key, self.registry)
            desc = self.registry[key]
            self.assertTrue(desc.is_builtin)
            self.assertEqual(desc.id, key)

    def test_legacy_ports_preserved_for_builtins(self):
        self.assertEqual(self.registry["alley8"].port, 8080)
        self.assertEqual(self.registry["donut"].port, 3000)
        self.assertEqual(self.registry["pico"].port, 5000)
        self.assertIsNone(self.registry["fraction_blitz"].port)
        self.assertIsNone(self.registry["word_match"].port)

    def test_vote_is_never_in_game_registry(self):
        self.assertNotIn("vote", self.registry)
        self.assertNotIn("roulette", self.registry)
        for key in self.registry:
            self.assertFalse(key.startswith("vote"))

    def test_legacy_games_dict_compatibility(self):
        legacy = self.registry.to_legacy_games_dict()
        self.assertIn("alley8", legacy)
        self.assertIn("donut", legacy)
        self.assertIn("pico", legacy)
        # Static games shouldn't be in legacy server games dict
        self.assertNotIn("fraction_blitz", legacy)

        spec = legacy["pico"]
        self.assertEqual(spec.id, "pico")
        self.assertEqual(spec.port, 5000)
        self.assertEqual(spec.teacher, "/dashboard")
        self.assertEqual(spec.student, "/student.html")
        self.assertEqual(spec.transport, "websocket")

    def test_installed_static_module_discovery(self):
        mod_dir = self.installed_dir / "math-puzzle"
        mod_dir.mkdir()
        (mod_dir / "index.html").write_text("<h1>Math Puzzle</h1>", encoding="utf-8")
        manifest = {
            "schema_version": "1.0",
            "id": "math-puzzle",
            "name": "수학 퍼즐",
            "version": "1.0.0",
            "author": "김교사",
            "description": "정적 수학 퍼즐",
            "category": "수학",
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
        (mod_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

        self.registry.reload()
        self.assertIn("math-puzzle", self.registry)
        desc = self.registry["math-puzzle"]
        self.assertEqual(desc.name, "수학 퍼즐")
        self.assertEqual(desc.runtime_type, "static")
        self.assertFalse(desc.is_builtin)
        self.assertIsNone(desc.port)

    def test_installed_signed_server_module_dynamic_port(self):
        from 서버.game_crypto import create_package_signature
        mod_dir = self.installed_dir / "chem-lab"
        mod_dir.mkdir()
        (mod_dir / "server.js").write_text("// server", encoding="utf-8")
        manifest = {
            "schema_version": "1.0",
            "id": "chem-lab",
            "name": "화학 실험실",
            "version": "1.0.0",
            "author": "과학교사",
            "description": "가상 화학 실험 시뮬레이션",
            "category": "과학",
            "runtime": {
                "type": "node_builtin",
                "entry_file": "server.js",
                "min_node_version": ">=22.5.0",
                "bundled_dependencies": True,
            },
            "endpoints": {
                "teacher": "/teacher/",
                "student": "/student/",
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
        (mod_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        create_package_signature(mod_dir, self.test_seed, self.test_key_id)

        self.registry.reload()
        self.assertIn("chem-lab", self.registry)
        desc = self.registry["chem-lab"]
        self.assertEqual(desc.runtime_type, "node_builtin")
        self.assertIsNotNone(desc.port)
        # Assigned port should be in the dynamic loopback range (>= 8100)
        self.assertGreaterEqual(desc.port, 8100)

    def test_unsigned_server_module_is_rejected_on_scan(self):
        mod_dir = self.installed_dir / "rogue-server"
        mod_dir.mkdir()
        (mod_dir / "server.js").write_text("// server", encoding="utf-8")
        manifest = {
            "schema_version": "1.0",
            "id": "rogue-server",
            "name": "미서명 서버",
            "version": "1.0.0",
            "author": "해커",
            "runtime": {
                "type": "node_builtin",
                "entry_file": "server.js",
                "bundled_dependencies": True,
            },
            "endpoints": {
                "student": "/student/",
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
        (mod_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

        self.registry.reload()
        # Unsigned server module must not be loaded into registry
        self.assertNotIn("rogue-server", self.registry)

    def test_broken_manifest_safely_skipped(self):
        mod_dir = self.installed_dir / "corrupted"
        mod_dir.mkdir()
        (mod_dir / "manifest.json").write_text("{ broken json", encoding="utf-8")

        self.registry.reload()
        self.assertNotIn("corrupted", self.registry)
        # Built-ins must remain healthy
        self.assertIn("pico", self.registry)
        self.assertIn("edu-runner-3d", self.registry)
        self.assertTrue(self.registry["edu-runner-3d"].is_builtin)
        self.assertEqual(self.registry["edu-runner-3d"].runtime_type, "node_builtin")
        self.assertTrue(self.registry["edu-runner-3d"].port is None or 8100 <= self.registry["edu-runner-3d"].port <= 8900)

    def test_mapping_interface(self):
        self.assertTrue(len(self.registry) >= 5)
        self.assertEqual(list(self.registry), list(self.registry.keys()))
        self.assertEqual(len(list(self.registry.values())), len(self.registry))
        self.assertEqual(len(list(self.registry.items())), len(self.registry))
        self.assertIsNone(self.registry.get("non-existent-game"))


if __name__ == "__main__":
    unittest.main()
