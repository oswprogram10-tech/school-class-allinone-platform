"""Comprehensive test suite for EduWorld 3D Resource Pack Contract, Generation, Security,
Installer Lifecycle (atomic staging, rollback, refcounting, data preservation),
and Node.js Runtime & Gateway static asset serving.
"""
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
from typing import Any, Callable, Dict, List, Optional, Set, Tuple, Union

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packages.contracts.checker import (
    ModuleCheckError,
    validate_v2_semantics,
    compute_package_digest,
    _inspect_resource_pack_archive,
    compute_resource_pack_content_sha256 as checker_compute_content_sha,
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
    validate_resource_pack_decl,
)
from 서버.game_installer import (
    inspect_package,
    install_module,
    uninstall_module,
)
from 서버.game_registry import GameRegistry
from scripts.create_eduworld_resource_packs import (
    create_pack_archive,
    generate_resource_packs,
    DEFAULT_RIGHTS_NOTICE,
)


class EduWorldResourcePackContractSecurityTests(unittest.TestCase):
    """1. Schema & Contract validation, bounds, and archive security checks."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tg-contract-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_posix_path_safety_and_extension_whitelist(self):
        # Valid paths
        for valid in ["assets/models/character.glb", "assets/textures/grass.png", "assets/meta.json", "assets/sky.webp"]:
            self.assertEqual(check_safe_posix_resource_path(valid), valid)

        # Prohibited extensions
        for bad_ext in ["assets/script.js", "assets/run.bat", "assets/binary.exe", "assets/index.html", "assets/app.cjs"]:
            with self.assertRaises(ResourcePackSecurityError):
                check_safe_posix_resource_path(bad_ext)

        # Path traversals and unsafe segments
        for bad_path in ["../secret.txt", "assets/../../secret.glb", "assets/subdir/../escape.glb",
                         "/assets/model.glb", "assets\\windows\\path.glb", "C:/Windows/System32/calc.exe",
                         "assets/con.glb", "assets/aux.png", "assets/prn.json"]:
            with self.assertRaises(ResourcePackSecurityError):
                check_safe_posix_resource_path(bad_path)

    def test_content_sha256_canonical_ordering(self):
        files_a = [
            {"path": "assets/b.glb", "bytes": 100, "sha256": "bbb"*21 + "b"},
            {"path": "assets/a.glb", "bytes": 200, "sha256": "aaa"*21 + "a"},
        ]
        files_b = list(reversed(files_a))
        # Hash must be strictly independent of insertion order
        hash_a = compute_resource_pack_content_sha256(files_a)
        hash_b = compute_resource_pack_content_sha256(files_b)
        self.assertEqual(hash_a, hash_b)
        self.assertEqual(hash_a, checker_compute_content_sha(files_a))

    def test_archive_inspection_detects_zip_slip_and_prohibited_types(self):
        # 1. Archive with prohibited file
        bad_zip_path = self.root / "bad_ext.zip"
        with zipfile.ZipFile(bad_zip_path, "w") as zf:
            zf.writestr("assets/malicious.js", b"console.log('pwn')")
        with self.assertRaises(ResourcePackSecurityError):
            inspect_resource_pack_archive(bad_zip_path)

        # 2. Archive with Zip Slip
        slip_zip_path = self.root / "slip.zip"
        with zipfile.ZipFile(slip_zip_path, "w") as zf:
            zf.writestr("../../escape.glb", b"glTF fake")
        with self.assertRaises(ResourcePackSecurityError):
            inspect_resource_pack_archive(slip_zip_path)

        # 3. Archive with case-insensitive collision
        case_zip_path = self.root / "case.zip"
        with zipfile.ZipFile(case_zip_path, "w") as zf:
            zf.writestr("assets/model.glb", b"glTF 1")
            zf.writestr("assets/MODEL.glb", b"glTF 2")
        with self.assertRaises(ResourcePackSecurityError):
            inspect_resource_pack_archive(case_zip_path)

    def test_bounds_enforcement_exceeding_limits(self):
        # Test file count exceeding 800
        too_many_files = [
            {"path": f"assets/m_{i}.glb", "bytes": 10, "sha256": hashlib.sha256(b"x").hexdigest()}
            for i in range(MAX_PACK_FILES + 1)
        ]
        with self.assertRaises(ResourcePackError):
            validate_resource_pack_decl({
                "id": "pack-oversized-files",
                "version": "1.0.0",
                "content_sha256": "0" * 64,
                "artifact": {"archive_sha256": "0" * 64, "byte_length": 100},
                "unpacked_bytes": 100,
                "files": too_many_files,
            })

        # Test unpacked size exceeding 32 MiB
        with self.assertRaises(ResourcePackError):
            validate_resource_pack_decl({
                "id": "pack-oversized-bytes",
                "version": "1.0.0",
                "content_sha256": "0" * 64,
                "artifact": {"archive_sha256": "0" * 64, "byte_length": 100},
                "unpacked_bytes": MAX_PACK_UNPACKED_BYTES + 1,
                "files": [],
            })


class EduWorldResourcePackLifecycleTests(unittest.TestCase):
    """2. Pack Generation, Installer Staging, Commit, Rollback, Refcounting, and Data Isolation."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tg-lifecycle-test-")
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)

        self.assets_src = self.work / "assets_source"
        self.assets_src.mkdir(parents=True)
        (self.assets_src / "assets").mkdir()

        # Create mock server files
        self.server_src = self.work / "module_src"
        self.server_src.mkdir(parents=True)

        # Create dummy GLB and texture files in asset source
        self.glb_1_bytes = b"glTF\x02\x00\x00\x00\x20\x00\x00\x00\x0c\x00\x00\x00JSON{}"
        self.glb_2_bytes = b"glTF\x02\x00\x00\x00\x24\x00\x00\x00\x10\x00\x00\x00JSON{\"a\":1}"
        self.tex_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"

        (self.assets_src / "assets" / "model1.glb").write_bytes(self.glb_1_bytes)
        (self.assets_src / "assets" / "model2.glb").write_bytes(self.glb_2_bytes)
        (self.assets_src / "assets" / "texture.png").write_bytes(self.tex_bytes)

        # Plan dictionary
        self.pack1_files = [
            {"path": "assets/model1.glb", "bytes": len(self.glb_1_bytes), "sha256": hashlib.sha256(self.glb_1_bytes).hexdigest()},
            {"path": "assets/texture.png", "bytes": len(self.tex_bytes), "sha256": hashlib.sha256(self.tex_bytes).hexdigest()},
        ]
        self.pack1_sha = compute_resource_pack_content_sha256(self.pack1_files)
        self.pack1_decl = {
            "id": "pack-core-assets",
            "content_sha256": self.pack1_sha,
            "unpacked_bytes": len(self.glb_1_bytes) + len(self.tex_bytes),
            "files": self.pack1_files,
        }

        self.pack2_files = [
            {"path": "assets/model2.glb", "bytes": len(self.glb_2_bytes), "sha256": hashlib.sha256(self.glb_2_bytes).hexdigest()},
        ]
        self.pack2_sha = compute_resource_pack_content_sha256(self.pack2_files)
        self.pack2_decl = {
            "id": "pack-extra-assets",
            "content_sha256": self.pack2_sha,
            "unpacked_bytes": len(self.glb_2_bytes),
            "files": self.pack2_files,
        }

        self.plan_data = {
            "schema": "thinkgrow.resource-pack-plan/1",
            "packs": [self.pack1_decl, self.pack2_decl],
        }

        # Generate pack archives
        self.generated_dir = self.work / "generated_packs"
        self.manifest_res = generate_resource_packs(
            source_root=self.assets_src,
            plan_data=self.plan_data,
            output_dir=self.generated_dir,
            version="1.0.0",
        )
        self.pack1_zip = self.generated_dir / "packs" / "pack-core-assets.zip"
        self.pack2_zip = self.generated_dir / "packs" / "pack-extra-assets.zip"

        # Mock app root
        self.app_root = self.work / "app_root"
        self.installed_modules_dir = self.app_root / "서버" / "installed_modules"
        self.installed_modules_dir.mkdir(parents=True)
        self.data_dir = self.app_root / "서버" / "data"
        self.data_dir.mkdir(parents=True)

    def _create_mock_module_zip(self, module_id: str, version: str, resource_packs: Optional[dict] = None) -> bytes:
        import io
        buf = io.BytesIO()
        manifest = {
            "schema_version": "1.0",
            "id": module_id,
            "name": f"Module {module_id}",
            "version": version,
            "author": "ThinkGrow Author",
            "description": "Test module with resource packs",
            "category": "테스트",
            "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
            "endpoints": {"student": "/index.html", "teacher": "/teacher.html", "studio": None, "health": None},
            "transports": ["http"],
            "permissions": {"scope_required": False, "allowed_roles": ["teacher", "student"]},
            "storage": {"persists_data": True, "backup_supported": True},
        }
        if resource_packs is not None:
            manifest["resource_packs"] = resource_packs

        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))
            zf.writestr("index.html", "<!doctype html><title>Game</title><h1>Ready</h1>")
            zf.writestr("teacher.html", "<!doctype html><title>Teacher</title>")
        return buf.getvalue()

    def test_pack_generation_produces_valid_archives_and_reports(self):
        self.assertTrue(self.pack1_zip.is_file())
        self.assertTrue(self.pack2_zip.is_file())
        report_file = self.generated_dir / "pack_hashes_report.json"
        self.assertTrue(report_file.is_file())
        report = json.loads(report_file.read_text(encoding="utf-8"))
        self.assertEqual(report["generated_packs_count"], 2)
        self.assertEqual(len(report["packs"]), 2)

    def test_installer_stages_packs_writes_asset_manifest_and_activates(self):
        module_bytes = self._create_mock_module_zip("test-game", "1.0.0", resource_packs=self.manifest_res)
        archives = {
            "pack-core-assets": self.pack1_zip,
            "pack-extra-assets": self.pack2_zip,
        }

        res = install_module(
            source=module_bytes,
            project_root=self.app_root,
            installed_dir=self.installed_modules_dir,
            is_operator=True,
            resource_pack_archives=archives,
        )

        self.assertTrue(res["success"])
        self.assertTrue(res["has_resource_packs"])

        # Check installed module directory
        module_dir = self.installed_modules_dir / "test-game"
        self.assertTrue(module_dir.is_dir())
        # R1: host mapping is in data/resource_packs/mappings, NOT inside module_dir (to preserve signature)
        self.assertFalse((module_dir / "asset_manifest.json").exists())
        asset_manifest_file = self.app_root / "서버" / "data" / "resource_packs" / "mappings" / "test-game.asset_manifest.json"
        self.assertTrue(asset_manifest_file.is_file())

        asset_manifest = json.loads(asset_manifest_file.read_text(encoding="utf-8"))
        self.assertIn("assets/model1.glb", asset_manifest)
        self.assertIn("assets/model2.glb", asset_manifest)
        self.assertIn("assets/texture.png", asset_manifest)

        # Check that mapped files exist and match contents
        target_glb1 = Path(asset_manifest["assets/model1.glb"])
        self.assertTrue(target_glb1.is_file())
        self.assertEqual(target_glb1.read_bytes(), self.glb_1_bytes)

        # Check reference counts in pack_references.json
        mgr = ResourcePackManager(self.data_dir)
        refs = mgr._read_refs()
        self.assertIn("packs", refs)
        for p in self.manifest_res["packs"]:
            pkey = mgr.pack_key(p["id"], p["version"], p["content_sha256"])
            self.assertIn(pkey, refs["packs"])
            self.assertEqual(refs["packs"][pkey]["ref_count"], 1)
            self.assertIn("test-game@1.0.0", refs["packs"][pkey]["releases"])

    def test_installation_failure_rolls_back_cleanly_preserving_prior_release(self):
        # 1. Install good v1.0.0
        mod_v1 = self._create_mock_module_zip("test-game", "1.0.0", resource_packs={
            "format": "thinkgrow.resource-pack-manifest/1",
            "rights_notice": DEFAULT_RIGHTS_NOTICE,
            "packs": [self.manifest_res["packs"][0]],  # Only pack1
        })
        install_module(
            source=mod_v1,
            project_root=self.app_root,
            installed_dir=self.installed_modules_dir,
            is_operator=True,
            resource_pack_archives={"pack-core-assets": self.pack1_zip},
        )
        self.assertTrue((self.installed_modules_dir / "test-game").is_dir())
        manifest_v1 = json.loads((self.installed_modules_dir / "test-game" / "manifest.json").read_text())
        self.assertEqual(manifest_v1["version"], "1.0.0")

        # Create student game progress data
        student_data_file = self.data_dir / "modules" / "test-game" / "progress.json"
        student_data_file.parent.mkdir(parents=True, exist_ok=True)
        student_data_file.write_text(json.dumps({"student_score": 100}))

        # 2. Attempt update to v2.0.0 with a CORRUPTED / missing pack archive
        corrupt_zip = self.work / "corrupt.zip"
        corrupt_zip.write_bytes(b"corrupted zip bytes")
        mod_v2 = self._create_mock_module_zip("test-game", "2.0.0", resource_packs=self.manifest_res)

        with self.assertRaises((ResourcePackError, RuntimeError, ValueError)):
            install_module(
                source=mod_v2,
                project_root=self.app_root,
                installed_dir=self.installed_modules_dir,
                is_operator=True,
                resource_pack_archives={
                    "pack-core-assets": self.pack1_zip,
                    "pack-extra-assets": corrupt_zip,
                },
            )

        # 3. Verify prior v1.0.0 is intact and active
        self.assertTrue((self.installed_modules_dir / "test-game").is_dir())
        active_manifest = json.loads((self.installed_modules_dir / "test-game" / "manifest.json").read_text())
        self.assertEqual(active_manifest["version"], "1.0.0")

        # 4. Verify student data is completely preserved
        self.assertTrue(student_data_file.is_file())
        self.assertEqual(json.loads(student_data_file.read_text())["student_score"], 100)

    def test_shared_packs_reference_counting_and_safe_removal_on_uninstall(self):
        # Module A uses Pack 1
        mod_a = self._create_mock_module_zip("game-a", "1.0.0", resource_packs={
            "format": "thinkgrow.resource-pack-manifest/1",
            "rights_notice": DEFAULT_RIGHTS_NOTICE,
            "packs": [self.manifest_res["packs"][0]],
        })
        # Module B also uses Pack 1
        mod_b = self._create_mock_module_zip("game-b", "1.0.0", resource_packs={
            "format": "thinkgrow.resource-pack-manifest/1",
            "rights_notice": DEFAULT_RIGHTS_NOTICE,
            "packs": [self.manifest_res["packs"][0]],
        })

        archives = {"pack-core-assets": self.pack1_zip}
        install_module(mod_a, self.app_root, self.installed_modules_dir, is_operator=True, resource_pack_archives=archives)
        install_module(mod_b, self.app_root, self.installed_modules_dir, is_operator=True, resource_pack_archives=archives)

        mgr = ResourcePackManager(self.data_dir)
        p1 = self.manifest_res["packs"][0]
        pkey = mgr.pack_key(p1["id"], p1["version"], p1["content_sha256"])

        # Ref count should be 2
        refs = mgr._read_refs()
        self.assertEqual(refs["packs"][pkey]["ref_count"], 2)
        self.assertTrue(mgr.is_pack_installed(pkey))

        # Uninstall Game A: pack should still exist because Game B references it
        uninstall_module("game-a", self.app_root, self.installed_modules_dir, keep_data=True)
        refs = mgr._read_refs()
        self.assertEqual(refs["packs"][pkey]["ref_count"], 1)
        self.assertTrue(mgr.is_pack_installed(pkey))

        # Uninstall Game B: pack ref count drops to 0, pack is safely purged
        uninstall_module("game-b", self.app_root, self.installed_modules_dir, keep_data=True)
        refs = mgr._read_refs()
        self.assertNotIn(pkey, refs.get("packs", {}))
        self.assertFalse(mgr.is_pack_installed(pkey))


class EduWorldNodeRuntimeAssetServingTests(unittest.TestCase):
    """3. Node.js server.cjs asset resolution with CLASSROOM_GAME_ASSET_MANIFEST.

    Verifies status endpoint, 200 with immutable cache headers for valid assets,
    404 without fallback when asset is missing, and traversal defense.
    """

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="tg-node-test-")
        cls.root = Path(cls.tmp.name)

        # Create assets under a host-managed immutable resource-pack root.
        cls.assets_dir = cls.root / "resource_packs"
        cls.assets_dir.mkdir(parents=True)
        cls.pack_key = "node-test@1.0.0_0123456789ab"
        cls.pack_root = cls.assets_dir / "packs" / cls.pack_key
        cls.glb_path = cls.pack_root / "assets" / "character.glb"
        cls.glb_bytes = b"glTF\x02\x00\x00\x00\x20\x00\x00\x00\x0c\x00\x00\x00JSON{}"
        cls.glb_path.parent.mkdir(parents=True)
        cls.glb_path.write_bytes(cls.glb_bytes)
        cls.png_path = cls.pack_root / "assets" / "grass.png"
        cls.png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        cls.png_path.write_bytes(cls.png_bytes)

        cls.manifest_map = {
            "assets/character.glb": str(cls.glb_path.resolve()).replace("\\", "/"),
            "assets/grass.png": str(cls.png_path.resolve()).replace("\\", "/"),
            "__meta__": {
                "assets/character.glb": {"sha256": hashlib.sha256(cls.glb_bytes).hexdigest(), "bytes": len(cls.glb_bytes),
                                          "pack_key": cls.pack_key, "pack_root": str(cls.pack_root.resolve()).replace("\\", "/")},
                "assets/grass.png": {"sha256": hashlib.sha256(cls.png_bytes).hexdigest(), "bytes": len(cls.png_bytes),
                                     "pack_key": cls.pack_key, "pack_root": str(cls.pack_root.resolve()).replace("\\", "/")},
            },
        }
        cls.manifest_file = cls.root / "asset_manifest.json"
        cls.manifest_file.write_text(json.dumps(cls.manifest_map, indent=2), encoding="utf-8")

        # Find free port
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            cls.port = s.getsockname()[1]

        # Launch Node.js server.cjs
        cls.server_cjs = ROOT / "experiments" / "eduworld-3d-prototype" / "server.cjs"
        cls.env = os.environ.copy()
        cls.env["CLASSROOM_GAME_ASSET_MANIFEST"] = str(cls.manifest_file)
        cls.env["CLASSROOM_GAME_ASSET_DIR"] = str(cls.assets_dir)
        cls.env["PORT"] = str(cls.port)

        # Node runner script that invokes listen() on createApplication
        cls.runner_js = cls.root / "run_server.cjs"
        server_path_posix = cls.server_cjs.as_posix()
        manifest_path_posix = cls.manifest_file.as_posix()
        assets_dir_posix = cls.assets_dir.as_posix()
        data_dir_posix = (cls.root / "data").as_posix()
        cls.runner_js.write_text(f"""
const {{ createApplication }} = require('{server_path_posix}');
const app = createApplication({{
  assetManifest: '{manifest_path_posix}',
  assetDir: '{assets_dir_posix}',
  dataDir: '{data_dir_posix}'
}});
app.listen({cls.port}, '127.0.0.1').then(addr => {{
  console.log('READY_PORT:' + addr.port);
}}).catch(err => {{
  console.error(err);
  process.exit(1);
}});
""", encoding="utf-8")

        cls.proc = subprocess.Popen(
            ["node", str(cls.runner_js)],
            cwd=cls.root,
            env=cls.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        # Wait for server ready
        deadline = time.time() + 5
        ready = False
        while time.time() < deadline:
            line = cls.proc.stdout.readline()
            if "READY_PORT" in line:
                ready = True
                break
            time.sleep(0.05)

        if not ready:
            err = cls.proc.stderr.read()
            cls.proc.kill()
            raise RuntimeError(f"EduWorld Node server failed to start: {err}")

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "proc") and cls.proc:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
                cls.proc.wait(timeout=2)
            if cls.proc.stdout:
                cls.proc.stdout.close()
            if cls.proc.stderr:
                cls.proc.stderr.close()
        cls.tmp.cleanup()

    def _get(self, path: str, method: str = "GET"):
        url = f"http://127.0.0.1:{self.port}{path}"
        req = urllib.request.Request(url, method=method)
        try:
            with urllib.request.urlopen(req, timeout=3) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def test_status_endpoint_reports_manifest_loaded(self):
        status, headers, body = self._get("/api/assets/status")
        self.assertEqual(status, 200)
        data = json.loads(body.decode("utf-8"))
        self.assertTrue(data.get("ok"))
        self.assertTrue(data.get("manifestLoaded"))
        self.assertEqual(data.get("manifestCount"), 2)

    def test_valid_glb_and_texture_assets_served_with_immutable_cache(self):
        # 1. Test GLB retrieval
        status, headers, body = self._get("/assets/character.glb")
        self.assertEqual(status, 200)
        self.assertEqual(body, self.glb_bytes)
        self.assertIn("model/gltf-binary", headers.get("Content-Type", ""))
        self.assertIn("immutable", headers.get("Cache-Control", ""))

        # 2. Test PNG texture retrieval
        status, headers, body = self._get("/assets/grass.png")
        self.assertEqual(status, 200)
        self.assertEqual(body, self.png_bytes)
        self.assertIn("image/png", headers.get("Content-Type", ""))
        self.assertIn("immutable", headers.get("Cache-Control", ""))

        # 3. Test HEAD method
        status, headers, body = self._get("/assets/character.glb", method="HEAD")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"")

    def test_uninstalled_asset_returns_404_without_dev_fallback(self):
        # Request an asset that is NOT in asset_manifest
        status, headers, body = self._get("/assets/missing_model.glb")
        self.assertEqual(status, 404)
        data = json.loads(body.decode("utf-8"))
        self.assertEqual(data.get("error"), "FILE_NOT_FOUND")

    def test_path_traversal_attempts_are_blocked(self):
        for bad in ["/assets/../server.cjs", "/assets/..%2fserver.cjs", "/assets%2f..%2fpackage.json"]:
            status, _, _ = self._get(bad)
            self.assertIn(status, (400, 403, 404))


class EduWorldCatalogPlanCompletenessTests(unittest.TestCase):
    """4. Verification of 6,031 catalog models and 6,070 tracked models against recovery plan."""

    def test_plan_completeness_and_bounds_compliance(self):
        plan_file = ROOT / ".mece/runs/g4-recovery-20261101/eduworld-resource-pack-plan.json"
        self.assertTrue(plan_file.is_file(), f"Plan file missing: {plan_file}")
        plan_data = json.loads(plan_file.read_text(encoding="utf-8"))

        self.assertEqual(plan_data["catalog_models"], 6031)
        self.assertEqual(plan_data["included_models"], 6070)
        self.assertGreaterEqual(plan_data["resource_files"], 11800)
        self.assertGreater(len(plan_data["packs"]), 50)

        # Verify all packs strictly adhere to bounds: <= 800 files, <= 32 MiB unpacked
        all_pack_files = set()
        for idx, pack in enumerate(plan_data["packs"]):
            self.assertLessEqual(len(pack["files"]), MAX_PACK_FILES, f"Pack {idx} exceeds max files")
            self.assertLessEqual(pack["unpacked_bytes"], MAX_PACK_UNPACKED_BYTES, f"Pack {idx} exceeds max unpacked bytes")
            for f in pack["files"]:
                self.assertNotIn(f["path"], all_pack_files, f"Duplicate file {f['path']} across packs")
                all_pack_files.add(f["path"])
                ext = Path(f["path"]).suffix.lower()
                self.assertIn(ext, ALLOWED_RESOURCE_PACK_EXTENSIONS, f"Disallowed extension {ext} in {f['path']}")


if __name__ == "__main__":
    unittest.main()
