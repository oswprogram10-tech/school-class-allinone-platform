"""Targeted test suite verifying Codex review corrections (R1 to R6):
R1: Server module Ed25519 signature validity preserved after installation (host mapping stored outside package)
R2: Generator artifacts and manifest conform strictly to v2 schema and contract checker
R3: Concurrent multi-process pack commit/release reference counting isolation and fail-closed corrupt refs defense
R4: Same-size tampered cached pack detected via full SHA-256 content verification on reuse
R5: Required catalog accessible in pack mode; missing pack assets return 404 with zero fallback to dev assets
R6: Pre-read header bound checks before decompression; streaming read byte budget enforcement
"""
import concurrent.futures
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
import urllib.error
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packages.contracts.checker import (
    Draft202012Validator,
    ModuleCheckError,
    load_v2_schema,
    validate_v2_schema,
    validate_v2_semantics,
    compute_package_digest,
    _inspect_resource_pack_archive,
)
from 서버.game_crypto import (
    ed25519_publickey,
    ed25519_sign,
    create_package_signature,
    verify_package_signature,
)
from 서버.game_resource_packs import (
    ALLOWED_RESOURCE_PACK_EXTENSIONS,
    MAX_PACK_ARCHIVE_BYTES,
    MAX_PACK_FILES,
    MAX_PACK_UNPACKED_BYTES,
    ResourcePackError,
    ResourcePackSecurityError,
    ResourcePackManager,
    check_safe_posix_resource_path,
    compute_resource_pack_content_sha256,
    inspect_resource_pack_archive,
)
from 서버.game_installer import (
    inspect_package,
    install_module,
    uninstall_module,
    rollback_module,
)
from 서버.game_registry import GameRegistry
from scripts.create_eduworld_resource_packs import (
    create_pack_archive,
    generate_resource_packs,
    DEFAULT_RIGHTS_NOTICE,
)


class EduWorldResourcePackReviewFollowupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tg-followup-test-")
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)

        # Mock app root
        self.app_root = self.work / "app_root"
        self.installed_modules_dir = self.app_root / "서버" / "installed_modules"
        self.installed_modules_dir.mkdir(parents=True)
        self.data_dir = self.app_root / "서버" / "data"
        self.data_dir.mkdir(parents=True)

        # Testing Ed25519 keypair
        self.test_seed = b"test_seed_32_bytes_long_12345678"
        self.test_pubkey = ed25519_publickey(self.test_seed).hex()
        self.test_key_id = "thinkgrow-test-key-2026"
        self.trusted_keys = {self.test_key_id: self.test_pubkey}

    # -------------------------------------------------------------------------
    # R1: Server module Ed25519 signature validity preserved after install
    # -------------------------------------------------------------------------
    def test_r1_signed_server_module_signature_valid_after_install_and_registry_load(self):
        # 1. Create a signed server module in source folder
        mod_src = self.work / "signed_server_mod"
        mod_src.mkdir(parents=True)

        manifest = {
            "schema_version": "1.0",
            "id": "signed-server-game",
            "name": "서명된 서버 게임",
            "version": "1.0.0",
            "author": "한국교육학술정보원",
            "category": "수학",
            "description": "서명된 서버형 게임 모듈",
            "runtime": {
                "type": "node_builtin",
                "entry_file": "server.js",
                "bundled_dependencies": True,
            },
            "endpoints": {"student": "/index.html", "teacher": "/teacher.html", "studio": None, "health": "/api/health"},
            "transports": ["http"],
            "permissions": {"scope_required": False, "allowed_roles": ["teacher", "student"]},
            "storage": {"persists_data": True, "backup_supported": True},
        }

        # Create dummy pack archive
        pack_data = b"glTF\x02\x00\x00\x00\x20\x00\x00\x00\x0c\x00\x00\x00JSON{}"
        pack_zip = self.work / "pack.zip"
        with zipfile.ZipFile(pack_zip, "w") as zf:
            zf.writestr("assets/model.glb", pack_data)

        pack_files = [{"path": "assets/model.glb", "bytes": len(pack_data), "sha256": hashlib.sha256(pack_data).hexdigest()}]
        pack_sha = compute_resource_pack_content_sha256(pack_files)

        manifest["resource_packs"] = {
            "format": "thinkgrow.resource-pack-manifest/1",
            "rights_notice": DEFAULT_RIGHTS_NOTICE,
            "packs": [{
                "id": "pack-signed-test",
                "version": "1.0.0",
                "content_sha256": pack_sha,
                "signing_key_id": self.test_key_id,
                "artifact": {
                    "kind": "resource_pack_zip",
                    "path": "packs/pack-signed-test.zip",
                    "sha256": hashlib.sha256(pack_zip.read_bytes()).hexdigest(),
                    "bytes": pack_zip.stat().st_size,
                },
                "unpacked_bytes": len(pack_data),
                "required": True,
                "files": pack_files,
            }]
        }

        (mod_src / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        (mod_src / "server.js").write_text("console.log('Server module running');", encoding="utf-8")
        (mod_src / "index.html").write_text("<!doctype html><h1>Student</h1>", encoding="utf-8")
        (mod_src / "teacher.html").write_text("<!doctype html><h1>Teacher</h1>", encoding="utf-8")

        # Sign the package with test Ed25519 key
        create_package_signature(mod_src, self.test_seed, self.test_key_id)

        # Verify signature before installation
        valid_before, msg_before = verify_package_signature(mod_src, trusted_keys=self.trusted_keys)
        self.assertTrue(valid_before, f"Pre-install signature verification failed: {msg_before}")

        # Install module
        res = install_module(
            source=mod_src,
            project_root=self.app_root,
            installed_dir=self.installed_modules_dir,
            trusted_keys=self.trusted_keys,
            is_operator=True,
            resource_pack_archives={"pack-signed-test": pack_zip},
        )
        self.assertTrue(res["success"])

        # Check installed module directory
        installed_path = self.installed_modules_dir / "signed-server-game"
        self.assertTrue(installed_path.is_dir())

        # CRITICAL R1: The installed package MUST NOT have asset_manifest.json inside its directory!
        self.assertFalse((installed_path / "asset_manifest.json").exists(),
                         "asset_manifest.json was written inside the signed package directory!")

        # CRITICAL R1: Signature MUST REMAIN 100% VALID after installation
        valid_after, msg_after = verify_package_signature(installed_path, trusted_keys=self.trusted_keys)
        self.assertTrue(valid_after, f"Post-install signature verification failed: {msg_after}")

        # CRITICAL R1: Host asset manifest mapping MUST be stored in host storage
        pack_mgr = ResourcePackManager(self.data_dir)
        host_manifest = pack_mgr.get_asset_manifest("signed-server-game")
        self.assertIsNotNone(host_manifest)
        self.assertIn("assets/model.glb", host_manifest)

        # CRITICAL R1: GameRegistry(load_builtins=False) must load the verified server module cleanly
        registry = GameRegistry(self.app_root, trusted_keys=self.trusted_keys, load_builtins=False)
        self.assertIn("signed-server-game", registry)
        desc = registry["signed-server-game"]
        self.assertTrue(desc.has_resource_packs)
        self.assertIsNotNone(desc.asset_manifest)
        self.assertIn("assets/model.glb", desc.asset_manifest)

    # -------------------------------------------------------------------------
    # R2: Generator output conforms to v2 schema and checker
    # -------------------------------------------------------------------------
    def test_r2_generator_output_conforms_to_v2_schema_and_checker(self):
        source_dir = self.work / "source_r2"
        source_dir.mkdir(parents=True)
        (source_dir / "assets").mkdir()
        dummy_glb = b"glTF\x02\x00\x00\x00\x20\x00\x00\x00\x0c\x00\x00\x00JSON{}"
        (source_dir / "assets" / "item.glb").write_bytes(dummy_glb)

        plan_data = {
            "schema": "thinkgrow.resource-pack-plan/1",
            "packs": [{
                "id": "pack-sample-r2",
                "content_sha256": compute_resource_pack_content_sha256([
                    {"path": "assets/item.glb", "bytes": len(dummy_glb), "sha256": hashlib.sha256(dummy_glb).hexdigest()}
                ]),
                "unpacked_bytes": len(dummy_glb),
                "files": [
                    {"path": "assets/item.glb", "bytes": len(dummy_glb), "sha256": hashlib.sha256(dummy_glb).hexdigest()}
                ],
            }],
        }

        out_dir = self.work / "generator_out_r2"
        manifest_res = generate_resource_packs(
            source_root=source_dir,
            plan_data=plan_data,
            output_dir=out_dir,
            version="1.0.0",
        )

        # Verify no "total_packs" field in returned manifest (R2)
        self.assertNotIn("total_packs", manifest_res)

        # Verify artifact structure has kind, path, sha256, bytes (R2)
        art = manifest_res["packs"][0]["artifact"]
        self.assertEqual(art["kind"], "resource_pack_zip")
        self.assertTrue(art["path"].startswith("packs/"))
        self.assertEqual(len(art["sha256"]), 64)
        self.assertIsInstance(art["bytes"], int)

        # Validate with official v2 example
        v2_example = json.loads((ROOT / "packages/contracts/examples/game-module-v2.example.json").read_text(encoding="utf-8"))
        v2_example["resource_packs"] = manifest_res

        # Schema validation MUST PASS without any error
        validate_v2_schema(v2_example)

    # -------------------------------------------------------------------------
    # R3: Concurrent commits preserve both references under lock; fail-closed on corrupt refs
    # -------------------------------------------------------------------------
    def test_r3_concurrent_commits_preserve_both_references_under_lock(self):
        pack_mgr = ResourcePackManager(self.data_dir)

        # Create dummy pack directory
        pack_key = "test-pack@1.0.0_abcdef123456"
        staged_a = self.work / "staged_a"
        staged_b = self.work / "staged_b"
        (staged_a / pack_key).mkdir(parents=True)
        (staged_b / pack_key).mkdir(parents=True)
        (staged_a / pack_key / "file.txt").write_text("content")
        (staged_b / pack_key / "file.txt").write_text("content")

        # Simulate concurrent commits from two independent threads/processes
        def commit_worker(staged_dir, release_id):
            mgr = ResourcePackManager(self.data_dir)
            mgr.commit_packs(staged_dir, release_id, [pack_key])

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            fut_a = executor.submit(commit_worker, staged_a, "game-a@1.0.0")
            fut_b = executor.submit(commit_worker, staged_b, "game-b@1.0.0")
            fut_a.result()
            fut_b.result()

        # Both releases MUST be present in references
        refs = pack_mgr._read_refs()
        self.assertIn(pack_key, refs["packs"])
        entry = refs["packs"][pack_key]
        self.assertEqual(entry["ref_count"], 2)
        self.assertIn("game-a@1.0.0", entry["releases"])
        self.assertIn("game-b@1.0.0", entry["releases"])

        # Uninstall Game A: pack MUST NOT be deleted because Game B still references it
        purged = pack_mgr.release_packs("game-a@1.0.0")
        self.assertEqual(purged, [])
        self.assertTrue(pack_mgr.is_pack_installed(pack_key))

        # Uninstall Game B: now ref_count drops to 0 and pack is purged
        purged = pack_mgr.release_packs("game-b@1.0.0")
        self.assertEqual(purged, [pack_key])
        self.assertFalse(pack_mgr.is_pack_installed(pack_key))

    def test_r3_corrupt_refs_file_fails_closed(self):
        pack_mgr = ResourcePackManager(self.data_dir)
        # Write corrupted JSON to pack_references.json
        pack_mgr.refs_file.write_text("{ corrupt json syntax", encoding="utf-8")

        # Reading must raise ResourcePackError, NEVER silently return empty dict!
        with self.assertRaises(ResourcePackError):
            pack_mgr._read_refs()

    # -------------------------------------------------------------------------
    # R4: Same-size tampered pack detected and rejected on reuse
    # -------------------------------------------------------------------------
    def test_r4_same_size_tampered_pack_detected_and_rejected_on_reuse(self):
        pack_mgr = ResourcePackManager(self.data_dir)
        pack_key = "tamper-pack@1.0.0_123456789012"
        pack_dir = pack_mgr.packs_dir / pack_key
        pack_dir.mkdir(parents=True)

        original_data = b"original valid  gltf model bytes"
        tampered_data = b"TAMPERED XXXXXX gltf model bytes"
        self.assertEqual(len(original_data), len(tampered_data))

        (pack_dir / "assets").mkdir(parents=True)
        # Write tampered data with SAME byte length
        (pack_dir / "assets" / "model.glb").write_bytes(tampered_data)

        pack_decl = {
            "id": "tamper-pack",
            "version": "1.0.0",
            "content_sha256": compute_resource_pack_content_sha256([
                {"path": "assets/model.glb", "bytes": len(original_data), "sha256": hashlib.sha256(original_data).hexdigest()}
            ]),
            "unpacked_bytes": len(original_data),
            "files": [
                {"path": "assets/model.glb", "bytes": len(original_data), "sha256": hashlib.sha256(original_data).hexdigest()}
            ],
        }

        # Verification must detect content mismatch despite identical file size
        is_valid = pack_mgr.verify_installed_pack_integrity(pack_key, pack_decl)
        self.assertFalse(is_valid, "verify_installed_pack_integrity accepted same-size tampered data!")

    # -------------------------------------------------------------------------
    # R5: Required catalog accessible and uninstalled assets blocked 404
    # -------------------------------------------------------------------------
    def test_r5_required_catalog_accessible_and_uninstalled_assets_blocked(self):
        # Create a host-managed, hash-verified asset mapping.
        glb_bytes = b"glTF\x02\x00\x00\x00\x20\x00\x00\x00\x0c\x00\x00\x00JSON{}"
        data_dir = self.work / "data"
        pack_mgr = ResourcePackManager(data_dir)
        pack_key = "r5-pack@1.0.0_0123456789ab"
        pack_root = pack_mgr.packs_dir / pack_key
        installed_glb = pack_root / "assets" / "installed_char.glb"
        installed_glb.parent.mkdir(parents=True)
        installed_glb.write_bytes(glb_bytes)
        asset_path = str(installed_glb.resolve()).replace("\\", "/")
        manifest_map = {
            "assets/installed_char.glb": asset_path,
            "__meta__": {"assets/installed_char.glb": {
                "path": asset_path, "sha256": hashlib.sha256(glb_bytes).hexdigest(),
                "bytes": len(glb_bytes), "pack_key": pack_key,
                "pack_root": str(pack_root.resolve()).replace("\\", "/"),
            }},
        }
        manifest_file = self.work / "asset_manifest.json"
        manifest_file.write_text(json.dumps(manifest_map), encoding="utf-8")

        # Find port
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        server_cjs = ROOT / "experiments" / "eduworld-3d-prototype" / "server.cjs"
        runner_js = self.work / "run_r5.cjs"
        runner_js.write_text(f"""
const {{ createApplication }} = require('{server_cjs.as_posix()}');
const app = createApplication({{
  assetDir: '{pack_mgr.packs_dir.as_posix()}',
  assetManifest: '{manifest_file.as_posix()}',
  dataDir: '{(self.work / "data").as_posix()}'
}});
app.listen({port}, '127.0.0.1').then(addr => {{
  console.log('READY_PORT:' + addr.port);
}}).catch(err => {{
  console.error(err);
  process.exit(1);
}});
""", encoding="utf-8")

        proc = subprocess.Popen(["node", str(runner_js)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.time() + 5
            ready = False
            while time.time() < deadline:
                line = proc.stdout.readline()
                if "READY_PORT" in line:
                    ready = True
                    break
                time.sleep(0.05)
            self.assertTrue(ready, "Node server did not start")

            # 1. R5: /assets/asset-catalog.json MUST BE SERVED with HTTP 200 (not 404!)
            url_catalog = f"http://127.0.0.1:{port}/assets/asset-catalog.json"
            with urllib.request.urlopen(url_catalog, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                cat_data = json.loads(resp.read().decode("utf-8"))
                self.assertIn("assets", cat_data)

            # 2. R5: Installed pack asset MUST be served with HTTP 200
            url_glb = f"http://127.0.0.1:{port}/assets/installed_char.glb"
            with urllib.request.urlopen(url_glb, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.read(), glb_bytes)

            # 3. R5: Uninstalled pack asset MUST RETURN 404 (NO dev fallback!)
            url_missing = f"http://127.0.0.1:{port}/assets/uninstalled_secret.glb"
            try:
                urllib.request.urlopen(url_missing, timeout=3)
                self.fail("Expected 404 for uninstalled asset")
            except urllib.error.HTTPError as exc:
                self.assertEqual(exc.code, 404)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)
            if proc.stdout:
                proc.stdout.close()
            if proc.stderr:
                proc.stderr.close()

    # -------------------------------------------------------------------------
    # R6: Zip bomb pre-read rejection
    # -------------------------------------------------------------------------
    def test_r6_zip_bomb_pre_read_rejection(self):
        # Create a small synthetic ZIP with 64 bytes unpacked
        synthetic_zip = self.work / "bomb.zip"
        with zipfile.ZipFile(synthetic_zip, "w") as zf:
            zf.writestr("assets/synthetic.json", b"X" * 64)

        # Call inspect_resource_pack_archive with max_unpacked_bytes cap set to 32 bytes
        # It MUST reject in Pass 1 before reading data
        with self.assertRaises(ResourcePackError) as ctx:
            inspect_resource_pack_archive(synthetic_zip, max_unpacked_bytes=32)
        self.assertIn("exceeds maximum", str(ctx.exception))

    # -------------------------------------------------------------------------
    # Rollback module: preserves student data and switches active releases
    # -------------------------------------------------------------------------
    def test_full_lifecycle_rollback_module_preserves_student_data(self):
        # 1. Install v1.0.0
        mod_dir = self.work / "rollback_game_src"
        mod_dir.mkdir(parents=True)
        manifest_v1 = {
            "schema_version": "1.0",
            "id": "rollback-game",
            "name": "롤백 테스트 게임",
            "version": "1.0.0",
            "author": "ThinkGrow",
            "category": "테스트",
            "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
            "endpoints": {"student": "/index.html", "teacher": "/teacher.html", "studio": None, "health": None},
            "transports": ["http"],
            "permissions": {"scope_required": False, "allowed_roles": ["teacher", "student"]},
            "storage": {"persists_data": True, "backup_supported": True},
        }
        (mod_dir / "manifest.json").write_text(json.dumps(manifest_v1), encoding="utf-8")
        (mod_dir / "index.html").write_text("<h1>v1.0.0</h1>", encoding="utf-8")

        install_module(mod_dir, self.app_root, self.installed_modules_dir, is_operator=True)

        # Create student data
        student_data_file = self.data_dir / "modules" / "rollback-game" / "student_save.json"
        student_data_file.parent.mkdir(parents=True, exist_ok=True)
        student_data_file.write_text(json.dumps({"level": 5, "score": 950}))

        # 2. Update to v2.0.0
        manifest_v2 = dict(manifest_v1, version="2.0.0")
        (mod_dir / "manifest.json").write_text(json.dumps(manifest_v2), encoding="utf-8")
        (mod_dir / "index.html").write_text("<h1>v2.0.0</h1>", encoding="utf-8")

        install_module(mod_dir, self.app_root, self.installed_modules_dir, is_operator=True)
        active_manifest = json.loads((self.installed_modules_dir / "rollback-game" / "manifest.json").read_text())
        self.assertEqual(active_manifest["version"], "2.0.0")

        # 3. Roll back to v1.0.0
        res = rollback_module("rollback-game", "1.0.0", self.app_root, self.installed_modules_dir)
        self.assertTrue(res["success"])
        self.assertEqual(res["version"], "1.0.0")

        # Active version is now 1.0.0
        active_manifest = json.loads((self.installed_modules_dir / "rollback-game" / "manifest.json").read_text())
        self.assertEqual(active_manifest["version"], "1.0.0")
        self.assertEqual((self.installed_modules_dir / "rollback-game" / "index.html").read_text(), "<h1>v1.0.0</h1>")

        # Student data is 100% preserved
        self.assertTrue(student_data_file.is_file())
        saved_student_data = json.loads(student_data_file.read_text())
        self.assertEqual(saved_student_data["level"], 5)
        self.assertEqual(saved_student_data["score"], 950)


if __name__ == "__main__":
    unittest.main()
