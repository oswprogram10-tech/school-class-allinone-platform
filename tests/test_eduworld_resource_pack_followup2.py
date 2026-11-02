"""Test suite for G4 EduWorld Resource Pack follow-up review (F1 to F6).

Covers:
- F1: Atomic update & rollback (module directory, current & versioned asset mappings, pack references)
- F2: Corrupt pack detection and atomic replacement/repair from staging
- F3: Runtime serving integrity (realpath containment, symlink rejection, post-start same-size tampering detection -> 404)
- F4: Semantic refs validation (fail-closed on ref_count != len(releases) or duplicates) & OS multi-process concurrency
- F5: G1 v2 contract integration, schema/semantics validation, API/catalog resource pack passing
- F6: Offline HTTP asset endpoint integration without outbound networking
"""
import ast
import copy
import hashlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from packages.contracts.checker import (
    validate_v2_schema,
    validate_v2_semantics,
    compute_package_digest,
)
from packages.contracts.v2_adapter import adapt_v2_manifest_to_host
from 서버.game_crypto import (
    ed25519_publickey,
    ed25519_sign,
    create_package_signature,
    verify_package_signature,
)
from 서버.game_resource_packs import (
    ResourcePackError,
    ResourcePackManager,
    compute_resource_pack_content_sha256,
)
from 서버.game_manifest import validate_manifest_dict, load_and_validate_manifest
from 서버.game_api import dispatch as dispatch_game_api
from 서버.game_installer import (
    install_module,
    rollback_module,
    uninstall_module,
    install_from_catalog,
)
from 서버.game_registry import GameRegistry
from scripts.create_eduworld_resource_packs import DEFAULT_RIGHTS_NOTICE


class EduWorldResourcePackFollowup2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="tg-followup2-test-")
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        self.app_root = self.work / "app"
        self.app_root.mkdir(parents=True)
        self.installed_dir = self.app_root / "서버" / "installed_modules"
        self.installed_dir.mkdir(parents=True)
        self.data_dir = self.app_root / "서버" / "data"
        self.data_dir.mkdir(parents=True)

        self.test_seed = bytes([7] * 32)
        self.test_pubkey = ed25519_publickey(self.test_seed)
        self.test_key_id = "test-authority-followup2"
        self.trusted_keys = {self.test_key_id: self.test_pubkey.hex()}

    def _create_signed_module_zip(self, module_id: str, version: str, pack_decl: dict = None) -> bytes:
        mod_dir = self.work / f"src_{module_id}_{version}"
        mod_dir.mkdir(parents=True, exist_ok=True)
        manifest = {
            "schema_version": "1.0",
            "id": module_id,
            "name": f"Module {module_id}",
            "version": version,
            "author": "ThinkGrow Test",
            "category": "수학",
            "description": "Signed test server module",
            "runtime": {"type": "node_builtin", "entry_file": "server.js", "bundled_dependencies": True},
            "endpoints": {"student": "/student.html", "teacher": "/teacher.html", "studio": None, "health": "/api/health"},
            "transports": ["http"],
            "permissions": {"scope_required": False, "allowed_roles": ["teacher", "student"]},
            "storage": {"persists_data": True, "backup_supported": True},
        }
        if pack_decl:
            manifest["resource_packs"] = pack_decl

        (mod_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        (mod_dir / "server.js").write_text("console.log('Running');", encoding="utf-8")
        (mod_dir / "student.html").write_text("<!doctype html><h1>Student</h1>", encoding="utf-8")
        (mod_dir / "teacher.html").write_text("<!doctype html><h1>Teacher</h1>", encoding="utf-8")

        create_package_signature(mod_dir, self.test_seed, self.test_key_id)

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for root, _, files in os.walk(mod_dir):
                for f in files:
                    fp = Path(root) / f
                    rel = fp.relative_to(mod_dir).as_posix()
                    zf.writestr(rel, fp.read_bytes())
        return buf.getvalue()

    def _create_pack_zip(self, pack_id: str, version: str, files_dict: dict) -> tuple[bytes, dict]:
        buf = io.BytesIO()
        files_decl = []
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for rel_path, data in sorted(files_dict.items()):
                zf.writestr(rel_path, data)
                files_decl.append({
                    "path": rel_path,
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                })
        zip_bytes = buf.getvalue()
        pack_sha = compute_resource_pack_content_sha256(files_decl)
        decl = {
            "id": pack_id,
            "version": version,
            "content_sha256": pack_sha,
            "signing_key_id": self.test_key_id,
            "artifact": {
                "kind": "resource_pack_zip",
                "path": f"packs/{pack_id}.zip",
                "sha256": hashlib.sha256(zip_bytes).hexdigest(),
                "bytes": len(zip_bytes),
            },
            "unpacked_bytes": sum(len(d) for d in files_dict.values()),
            "required": True,
            "files": files_decl,
        }
        return zip_bytes, decl

    def test_teacher_resource_pack_upload_api_caches_only_matching_digest(self):
        handler_tree = ast.parse((ROOT / "서버" / "start_server.py").read_text(encoding="utf-8"))
        handler_class = next(node for node in handler_tree.body
                             if isinstance(node, ast.ClassDef) and node.name == "ClassroomHTTPHandler")
        put_handler = next(node for node in handler_class.body
                           if isinstance(node, ast.FunctionDef) and node.name == "do_PUT")
        self.assertTrue(any(isinstance(node, ast.Attribute) and node.attr == "dispatch"
                            and isinstance(node.value, ast.Name) and node.value.id == "game_api"
                            for node in ast.walk(put_handler)))
        archive, _decl = self._create_pack_zip("upload-route-pack", "1.0.0", {"assets/item.json": b"{\"ok\":true}"})
        digest = hashlib.sha256(archive).hexdigest()

        class Handler:
            path = f"/api/games/resource-packs/{digest}"
            command = "PUT"
            headers = {"Content-Type": "application/zip", "Content-Length": str(len(archive))}
            rfile = io.BytesIO(archive)
            response = None
            def same_origin(self): return True
            def has_session(self, role): return role == "teacher"
            def json_response(self, status, body): self.response = (status, body)

        handler = Handler()
        runtime = type("Runtime", (), {"root": self.app_root, "registry": None})()
        self.assertTrue(dispatch_game_api(handler, runtime, lambda _message: None, "localhost", 8000))
        self.assertEqual(handler.response[0], 200)
        cached = self.data_dir / "resource_packs" / "archives" / f"{digest}.zip"
        self.assertEqual(cached.read_bytes(), archive)

        anonymous = Handler()
        anonymous.has_session = lambda _role: False
        anonymous.response = None
        self.assertTrue(dispatch_game_api(anonymous, runtime, lambda _message: None, "localhost", 8000))
        self.assertEqual(anonymous.response[0], 403)

        bad = Handler()
        bad.path = "/api/games/resource-packs/" + "0" * 64
        bad.rfile = io.BytesIO(archive)
        bad.response = None
        self.assertTrue(dispatch_game_api(bad, runtime, lambda _message: None, "localhost", 8000))
        self.assertEqual(bad.response[0], 400)

    # -------------------------------------------------------------------------
    # F1: Update Atomicity (Rollback preserves prior module, mappings, & refs)
    # -------------------------------------------------------------------------
    def test_f1_update_failure_preserves_prior_module_and_asset_mappings(self):
        pack_mgr = ResourcePackManager(self.data_dir)

        # 1. Install signed v1 module with pack-a
        data_v1 = b"glTF\x02\x00\x00\x00\x10\x00\x00\x00\x00\x00\x00\x00JSON{}"
        zip_v1, decl_v1 = self._create_pack_zip("pack-v1", "1.0.0", {"assets/model.glb": data_v1})
        mod_v1_bytes = self._create_signed_module_zip("game-atomic", "1.0.0", {
            "format": "thinkgrow.resource-pack-manifest/1",
            "rights_notice": DEFAULT_RIGHTS_NOTICE,
            "packs": [decl_v1],
        })

        res_v1 = install_module(
            source=mod_v1_bytes,
            project_root=self.app_root,
            installed_dir=self.installed_dir,
            trusted_keys=self.trusted_keys,
            is_operator=True,
            resource_pack_archives={"pack-v1": zip_v1},
        )
        self.assertTrue(res_v1["success"])
        self.assertEqual(res_v1["version"], "1.0.0")

        # Verify v1 mapping exists
        cur_map_path = pack_mgr.get_asset_manifest_path("game-atomic")
        ver1_map_path = pack_mgr.mappings_dir / "game-atomic@1.0.0.asset_manifest.json"
        self.assertTrue(cur_map_path.is_file())
        self.assertTrue(ver1_map_path.is_file())
        cur_content_v1 = cur_map_path.read_text(encoding="utf-8")

        # 2. Attempt update to v2, but inject failure in refs file before commit
        data_v2 = b"glTF\x02\x00\x00\x00\x20\x00\x00\x00\x00\x00\x00\x00JSON{v2}"
        zip_v2, decl_v2 = self._create_pack_zip("pack-v2", "2.0.0", {"assets/model2.glb": data_v2})
        mod_v2_bytes = self._create_signed_module_zip("game-atomic", "2.0.0", {
            "format": "thinkgrow.resource-pack-manifest/1",
            "rights_notice": DEFAULT_RIGHTS_NOTICE,
            "packs": [decl_v2],
        })

        # Inject failure: corrupt the pack_references.json so commit_packs fails
        pack_mgr.refs_file.write_text("{ corrupt json syntax", encoding="utf-8")

        # Installing v2 MUST fail and rollback
        with self.assertRaises(RuntimeError):
            install_module(
                source=mod_v2_bytes,
                project_root=self.app_root,
                installed_dir=self.installed_dir,
                trusted_keys=self.trusted_keys,
                is_operator=True,
                resource_pack_archives={"pack-v2": zip_v2},
            )

        # 3. VERIFY ATOMICITY:
        # - Installed module directory is restored to v1
        installed_mod = self.installed_dir / "game-atomic"
        self.assertTrue(installed_mod.is_dir())
        manifest = json.loads((installed_mod / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], "1.0.0")

        # - Current asset manifest is RESTORED to v1
        self.assertTrue(cur_map_path.is_file())
        self.assertEqual(cur_map_path.read_text(encoding="utf-8"), cur_content_v1)

        # - Versioned v1 mapping is intact
        self.assertTrue(ver1_map_path.is_file())

        # - Versioned v2 mapping does NOT exist
        ver2_map_path = pack_mgr.mappings_dir / "game-atomic@2.0.0.asset_manifest.json"
        self.assertFalse(ver2_map_path.exists())

    # -------------------------------------------------------------------------
    # F2: Corrupt Pack Recovery (Atomic replacement of corrupt cached directory)
    # -------------------------------------------------------------------------
    def test_f2_corrupted_cached_pack_atomically_replaced_from_valid_staging(self):
        pack_mgr = ResourcePackManager(self.data_dir)

        # 1. Create a valid pack
        valid_glb = b"glTF\x02\x00\x00\x00\x30\x00\x00\x00\x00\x00\x00\x00VALID_GLB_BYTES_30"
        zip_bytes, decl = self._create_pack_zip("repair-pack", "1.0.0", {"assets/character.glb": valid_glb})
        pack_key = pack_mgr.pack_key("repair-pack", "1.0.0", decl["content_sha256"])

        # Stage and commit it
        staging_dir = self.work / "staging_initial"
        pack_mgr.stage_and_verify_pack(staging_dir, decl, zip_bytes)
        pack_mgr.commit_packs(staging_dir, "initial-release@1.0.0", [pack_key])

        installed_file = pack_mgr.packs_dir / pack_key / "assets" / "character.glb"
        self.assertEqual(installed_file.read_bytes(), valid_glb)

        # 2. Tamper with the installed file on disk (corrupt cache)
        corrupted_glb = b"glTF\x02\x00\x00\x00\x30\x00\x00\x00\x00\x00\x00\x00CORRUPT_BYTES___30"
        self.assertEqual(len(valid_glb), len(corrupted_glb))
        installed_file.write_bytes(corrupted_glb)

        # Verification must detect corruption
        self.assertFalse(pack_mgr.verify_installed_pack_integrity(pack_key, decl))

        # 3. Now stage the valid pack from archive to repair it
        repair_staging = self.work / "staging_repair"
        pack_mgr.stage_and_verify_pack(repair_staging, decl, zip_bytes)
        self.assertTrue((repair_staging / pack_key).is_dir())

        # Commit should atomically replace the corrupt directory with staging!
        pack_mgr.commit_packs(repair_staging, "repaired-release@1.0.0", [pack_key])

        # 4. Verification: installed file is REPAIRED and matches valid bytes!
        self.assertEqual(installed_file.read_bytes(), valid_glb)
        self.assertTrue(pack_mgr.verify_installed_pack_integrity(pack_key, decl))

        # Staging pack was consumed (moved)
        self.assertFalse((repair_staging / pack_key).exists())

    # -------------------------------------------------------------------------
    # F3: Runtime Serving Integrity (Post-start same-size tampering -> 404)
    # -------------------------------------------------------------------------
    def test_f3_post_start_same_size_tampering_rejected_by_serving_code(self):
        pack_mgr = ResourcePackManager(self.data_dir)

        valid_glb = b"glTF\x02\x00\x00\x00\x30\x00\x00\x00\x00\x00\x00\x00VALID_TEST_DATA_30"
        zip_bytes, decl = self._create_pack_zip("serve-pack", "1.0.0", {"assets/hero.glb": valid_glb})
        pack_key = pack_mgr.pack_key("serve-pack", "1.0.0", decl["content_sha256"])

        staging_dir = self.work / "stage_serve"
        pack_mgr.stage_and_verify_pack(staging_dir, decl, zip_bytes)
        pack_mgr.commit_packs(staging_dir, "serve-mod@1.0.0", [pack_key])

        # Build enriched asset manifest (with sha256, bytes, pack_root)
        manifest_map = pack_mgr.build_asset_manifest({"packs": [decl]})
        manifest_file = self.work / "asset_manifest.json"
        manifest_file.write_text(json.dumps(manifest_map, indent=2), encoding="utf-8")

        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        server_cjs = ROOT / "experiments" / "eduworld-3d-prototype" / "server.cjs"
        runner_js = self.work / "run_f3_server.cjs"
        runner_js.write_text(f"""
const path = require('node:path');
const serverPath = {json.dumps(server_cjs.as_posix())};
const {{ createApplication }} = require(serverPath);
const app = createApplication({{
  assetManifest: {json.dumps(manifest_file.as_posix())},
  assetDir: {json.dumps(pack_mgr.packs_dir.as_posix())},
  allowedHosts: ['127.0.0.1', 'localhost'],
}});
app.server.listen({port}, '127.0.0.1', () => {{
  console.log('READY_F3_PORT_' + {port});
}});
""", encoding="utf-8")

        proc = subprocess.Popen(["node", str(runner_js)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.time() + 5
            ready = False
            while time.time() < deadline:
                line = proc.stdout.readline()
                if f"READY_F3_PORT_{port}" in line:
                    ready = True
                    break
                time.sleep(0.05)
            self.assertTrue(ready, "F3 Node server failed to start")

            # 1. Initial request for valid asset -> HTTP 200
            url = f"http://127.0.0.1:{port}/assets/hero.glb"
            with urllib.request.urlopen(url, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.read(), valid_glb)

            # 2. Tamper with hero.glb on disk (SAME size) while server is running
            tampered_glb = b"glTF\x02\x00\x00\x00\x30\x00\x00\x00\x00\x00\x00\x00TAMPERED_X_DATA_30"
            self.assertEqual(len(valid_glb), len(tampered_glb))
            hero_path = pack_mgr.packs_dir / pack_key / "assets" / "hero.glb"
            hero_path.write_bytes(tampered_glb)

            # 3. Subsequent request MUST be rejected with HTTP 404 (NEVER serve tampered bytes!)
            try:
                urllib.request.urlopen(url, timeout=3)
                self.fail("Expected HTTP 404 for post-start tampered asset!")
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
    # F4: Refs DB Semantic Validation & OS Multi-Process Concurrency
    # -------------------------------------------------------------------------
    def test_f4_semantic_refs_validation_fails_closed(self):
        pack_mgr = ResourcePackManager(self.data_dir)

        # Case 1: ref_count == 0 but releases is non-empty
        bad_refs_1 = {
            "schema": "thinkgrow.resource-pack-refs/1",
            "packs": {
                "pack-a@1.0.0_123456789012": {
                    "ref_count": 0,
                    "releases": ["game-b@1.0.0"],
                }
            }
        }
        pack_mgr.refs_file.write_text(json.dumps(bad_refs_1), encoding="utf-8")
        with self.assertRaises(ResourcePackError):
            pack_mgr._read_refs()

        # Case 2: duplicate releases
        bad_refs_2 = {
            "schema": "thinkgrow.resource-pack-refs/1",
            "packs": {
                "pack-a@1.0.0_123456789012": {
                    "ref_count": 2,
                    "releases": ["game-b@1.0.0", "game-b@1.0.0"],
                }
            }
        }
        pack_mgr.refs_file.write_text(json.dumps(bad_refs_2), encoding="utf-8")
        with self.assertRaises(ResourcePackError):
            pack_mgr._read_refs()

        # Case 3: malformed pack key
        bad_refs_3 = {
            "schema": "thinkgrow.resource-pack-refs/1",
            "packs": {
                "invalid_pack_key_format": {
                    "ref_count": 1,
                    "releases": ["game-b@1.0.0"],
                }
            }
        }
        pack_mgr.refs_file.write_text(json.dumps(bad_refs_3), encoding="utf-8")
        with self.assertRaises(ResourcePackError):
            pack_mgr._read_refs()

    def test_f4_os_multiprocess_commit_and_release_concurrency(self):
        pack_mgr = ResourcePackManager(self.data_dir)
        pack_key = "shared-pack@1.0.0_abcdef123456"
        pack_dir = pack_mgr.packs_dir / pack_key
        pack_dir.mkdir(parents=True)
        (pack_dir / "assets").mkdir()
        (pack_dir / "assets" / "data.glb").write_bytes(b"shared data")

        # Worker script executed in separate OS processes
        worker_script = self.work / "refs_worker.py"
        worker_script.write_text(f"""
import sys, time
from pathlib import Path
sys.path.insert(0, {json.dumps(str(ROOT))})
from 서버.game_resource_packs import ResourcePackManager

action = sys.argv[1]
release_id = sys.argv[2]
data_dir = Path({json.dumps(str(self.data_dir))})
pack_key = {json.dumps(pack_key)}

mgr = ResourcePackManager(data_dir)
if action == "commit":
    # Emulate staging directory
    stage_dir = Path({json.dumps(str(self.work))}) / f"stage_{{release_id}}"
    stage_dir.mkdir(parents=True, exist_ok=True)
    mgr.commit_packs(stage_dir, release_id, [pack_key])
    print(f"COMMITTED_{{release_id}}")
elif action == "release":
    purged = mgr.release_packs(release_id)
    print(f"RELEASED_{{release_id}}:{{purged}}")
""", encoding="utf-8")

        # Run two separate OS processes concurrently to commit the same pack
        p1 = subprocess.Popen([sys.executable, str(worker_script), "commit", "proc-a@1.0.0"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        p2 = subprocess.Popen([sys.executable, str(worker_script), "commit", "proc-b@1.0.0"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        out1, err1 = p1.communicate(timeout=10)
        out2, err2 = p2.communicate(timeout=10)
        self.assertEqual(p1.returncode, 0, f"Process 1 error: {err1}")
        self.assertEqual(p2.returncode, 0, f"Process 2 error: {err2}")
        self.assertIn("COMMITTED_proc-a@1.0.0", out1)
        self.assertIn("COMMITTED_proc-b@1.0.0", out2)

        # Check references: both releases must be registered, ref_count == 2
        refs = pack_mgr._read_refs()
        entry = refs["packs"][pack_key]
        self.assertEqual(entry["ref_count"], 2)
        self.assertIn("proc-a@1.0.0", entry["releases"])
        self.assertIn("proc-b@1.0.0", entry["releases"])

        # Release Process A in a separate OS process
        p_rel_a = subprocess.Popen([sys.executable, str(worker_script), "release", "proc-a@1.0.0"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        out_ra, err_ra = p_rel_a.communicate(timeout=10)
        self.assertEqual(p_rel_a.returncode, 0)
        self.assertIn("RELEASED_proc-a@1.0.0:[]", out_ra)

        # Pack MUST STILL EXIST because proc-b is active!
        self.assertTrue(pack_dir.is_dir())
        refs = pack_mgr._read_refs()
        entry = refs["packs"][pack_key]
        self.assertEqual(entry["ref_count"], 1)
        self.assertEqual(entry["releases"], ["proc-b@1.0.0"])

        # Release Process B in a separate OS process
        p_rel_b = subprocess.Popen([sys.executable, str(worker_script), "release", "proc-b@1.0.0"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        out_rb, err_rb = p_rel_b.communicate(timeout=10)
        self.assertEqual(p_rel_b.returncode, 0)
        self.assertIn(pack_key, out_rb)

        # Now pack is purged
        self.assertFalse(pack_dir.exists())

    # -------------------------------------------------------------------------
    # F5: Real G1 v2 Contract & Pipeline Integration
    # -------------------------------------------------------------------------
    def test_f5_v2_manifest_schema_semantics_and_host_adapter_pipeline(self):
        # Load canonical v2 example
        example_path = ROOT / "packages/contracts/examples/game-module-v2.example.json"
        v2_raw = json.loads(example_path.read_text(encoding="utf-8"))

        # Add valid resource pack declaration
        dummy_glb = b"glTF\x02\x00\x00\x00\x20\x00\x00\x00\x00\x00\x00\x00JSON{v2}"
        pack_zip_bytes, pack_decl = self._create_pack_zip("v2-pack", "1.0.0", {"assets/cube.glb": dummy_glb})
        v2_raw["resource_packs"] = {
            "format": "thinkgrow.resource-pack-manifest/1",
            "rights_notice": DEFAULT_RIGHTS_NOTICE,
            "packs": [pack_decl],
        }

        # 1. validate_manifest_dict accepts v2 and adapts it to host descriptor
        adapted = validate_manifest_dict(v2_raw)
        self.assertEqual(adapted["id"], "sample-word-match")
        self.assertEqual(adapted["version"], "1.0.0")
        self.assertEqual(adapted["runtime"]["type"], "static")
        self.assertEqual(adapted["endpoints"]["student"], "/index.html")
        self.assertIn("resource_packs", adapted)

        # 2. Test adapt_v2_manifest_to_host directly
        host_desc = adapt_v2_manifest_to_host(v2_raw)
        self.assertEqual(host_desc["id"], "sample-word-match")
        self.assertEqual(host_desc["endpoints"]["health"], "/api/health")

    # -------------------------------------------------------------------------
    # F6: Offline HTTP Asset Integration & Catalog Serving
    # -------------------------------------------------------------------------
    def test_f6_offline_classroom_asset_http_integration_and_catalog_completeness(self):
        pack_mgr = ResourcePackManager(self.data_dir)

        # 1. Create a signed server module package with core catalog + resource pack
        model_bytes = b"glTF\x02\x00\x00\x00\x24\x00\x00\x00\x00\x00\x00\x00JSON{catalog_test}"
        zip_bytes, pack_decl = self._create_pack_zip("classroom-pack", "1.0.0", {"assets/school.glb": model_bytes})

        mod_bytes = self._create_signed_module_zip("eduworld-classroom", "1.0.0", {
            "format": "thinkgrow.resource-pack-manifest/1",
            "rights_notice": DEFAULT_RIGHTS_NOTICE,
            "packs": [pack_decl],
        })

        # 2. Install through install_module with archive lookup
        res = install_module(
            source=mod_bytes,
            project_root=self.app_root,
            installed_dir=self.installed_dir,
            trusted_keys=self.trusted_keys,
            is_operator=True,
            resource_pack_archives={"classroom-pack": zip_bytes},
        )
        self.assertTrue(res["success"])
        self.assertTrue(res["has_resource_packs"])

        # 3. Start Node server with offline environment (no outbound access, loopback only)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]

        installed_mod_dir = self.installed_dir / "eduworld-classroom"
        manifest_file = pack_mgr.get_asset_manifest_path("eduworld-classroom")
        self.assertTrue(manifest_file.is_file())

        server_cjs = ROOT / "experiments" / "eduworld-3d-prototype" / "server.cjs"
        runner_js = self.work / "run_f6_server.cjs"
        runner_js.write_text(f"""
const path = require('node:path');
const serverPath = {json.dumps(server_cjs.as_posix())};
const {{ createApplication }} = require(serverPath);
const app = createApplication({{
  assetManifest: {json.dumps(manifest_file.as_posix())},
  assetDir: {json.dumps(pack_mgr.packs_dir.as_posix())},
  allowedHosts: ['127.0.0.1', 'localhost'],
}});
app.server.listen({port}, '127.0.0.1', () => {{
  console.log('READY_F6_PORT_' + {port});
}});
""", encoding="utf-8")

        proc = subprocess.Popen(["node", str(runner_js)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.time() + 5
            ready = False
            while time.time() < deadline:
                line = proc.stdout.readline()
                if f"READY_F6_PORT_{port}" in line:
                    ready = True
                    break
                time.sleep(0.05)
            self.assertTrue(ready, "F6 Node server did not start")

            # A. Browser request for Core Catalog asset (from base module) -> HTTP 200
            req_cat = urllib.request.Request(f"http://127.0.0.1:{port}/assets/asset-catalog.json")
            with urllib.request.urlopen(req_cat, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                cat_json = json.loads(resp.read().decode("utf-8"))
                self.assertIn("assets", cat_json)

            # B. Browser request for 3D model from installed pack -> HTTP 200
            req_model = urllib.request.Request(f"http://127.0.0.1:{port}/assets/school.glb")
            with urllib.request.urlopen(req_model, timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.read(), model_bytes)

            # C. Browser request for uninstalled asset -> HTTP 404 with NO fallback
            req_missing = urllib.request.Request(f"http://127.0.0.1:{port}/assets/non_existent.glb")
            try:
                urllib.request.urlopen(req_missing, timeout=3)
                self.fail("Expected HTTP 404 for missing asset")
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

        # 4. Uninstall module and verify clean removal of module and mappings
        res_un = uninstall_module("eduworld-classroom", project_root=self.app_root, installed_dir=self.installed_dir)
        self.assertTrue(res_un["success"])
        self.assertFalse(installed_mod_dir.exists())
        self.assertIsNone(pack_mgr.get_asset_manifest_path("eduworld-classroom"))

    def test_archive_artifact_size_and_sha256_are_enforced(self):
        manager = ResourcePackManager(self.data_dir)
        archive, decl = self._create_pack_zip("artifact-check", "1.0.0", {"assets/a.json": b"{\"x\":1}"})
        bad_hash = copy.deepcopy(decl)
        bad_hash["artifact"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ResourcePackError, "SHA-256"):
            manager.stage_and_verify_pack(self.work / "bad_hash", bad_hash, archive)
        bad_size = copy.deepcopy(decl)
        bad_size["artifact"]["bytes"] += 1
        with self.assertRaisesRegex(ResourcePackError, "byte length"):
            manager.stage_and_verify_pack(self.work / "bad_size", bad_size, archive)

    def test_pack_root_symlink_is_rejected(self):
        manager = ResourcePackManager(self.data_dir)
        _, decl = self._create_pack_zip("linked-pack", "1.0.0", {"assets/a.glb": b"model"})
        key = manager.pack_key(decl["id"], decl["version"], decl["content_sha256"])
        target = manager.packs_dir / key
        (target / "assets").mkdir(parents=True)
        (target / "assets" / "a.glb").write_bytes(b"model")
        original_check = manager._is_reparse_point
        with patch.object(manager, "_is_reparse_point", side_effect=lambda item: Path(item) == target or original_check(item)):
            self.assertFalse(manager.verify_installed_pack_integrity(key, decl))
            with self.assertRaises(ResourcePackError):
                manager.build_asset_manifest({"packs": [decl]})

    def test_failed_atomic_pack_replacement_restores_previous_directory(self):
        manager = ResourcePackManager(self.data_dir)
        archive, decl = self._create_pack_zip("replace-failure", "1.0.0", {"assets/a.json": b"original"})
        key = manager.pack_key(decl["id"], decl["version"], decl["content_sha256"])
        initial_stage = self.work / "initial-stage"
        manager.stage_and_verify_pack(initial_stage, decl, archive)
        manager.commit_packs(initial_stage, "replace-failure@1.0.0", [key])
        target_file = manager.packs_dir / key / "assets" / "a.json"
        target_file.write_bytes(b"prior-installed-content")
        repair_stage = self.work / "repair-stage"
        manager.stage_and_verify_pack(repair_stage, decl, archive)
        target_dir = manager.packs_dir / key
        def fail_after_partial_promotion(incoming, target):
            target.mkdir()
            (target / "partial.txt").write_text("partial", encoding="utf-8")
            raise OSError("injected promotion failure")
        with patch.object(manager, "_promote_pack_dir", side_effect=fail_after_partial_promotion):
            with self.assertRaisesRegex(OSError, "injected promotion failure"):
                manager.commit_packs(repair_stage, "repair-attempt@1.0.0", [key])
        self.assertEqual((target_dir / "assets" / "a.json").read_bytes(), b"prior-installed-content")
        self.assertFalse((target_dir / "partial.txt").exists())
        refs = manager._read_refs()["packs"][key]
        self.assertEqual(refs["releases"], ["replace-failure@1.0.0"])

    def test_failed_same_version_reinstall_keeps_existing_pack_reference(self):
        archive, decl = self._create_pack_zip("same-version-pack", "1.0.0", {"assets/a.glb": b"same-version-model"})
        module_zip = self._create_signed_module_zip("game-samever", "1.0.0", {
            "format": "thinkgrow.resource-pack-manifest/1", "rights_notice": DEFAULT_RIGHTS_NOTICE, "packs": [decl],
        })
        initial = install_module(module_zip, self.app_root, self.installed_dir, trusted_keys=self.trusted_keys,
                                 is_operator=True, resource_pack_archives={"same-version-pack": archive})
        self.assertTrue(initial["success"])
        manager = ResourcePackManager(self.data_dir)
        key = manager.pack_key(decl["id"], decl["version"], decl["content_sha256"])
        with patch.object(ResourcePackManager, "build_asset_manifest", side_effect=ResourcePackError("injected mapping failure")):
            with self.assertRaises(RuntimeError):
                install_module(module_zip, self.app_root, self.installed_dir, trusted_keys=self.trusted_keys,
                               is_operator=True, resource_pack_archives={"same-version-pack": archive})
        refs = manager._read_refs()["packs"][key]
        self.assertEqual(refs["releases"], ["game-samever@1.0.0"])
        self.assertTrue((self.installed_dir / "game-samever" / "manifest.json").is_file())
        self.assertTrue(manager.verify_installed_pack_integrity(key, decl))

    def test_teacher_uploaded_archive_cache_is_discovered_by_module_installer(self):
        archive, decl = self._create_pack_zip("uploaded-cache-pack", "1.0.0", {"assets/model.glb": b"cached-model"})
        manager = ResourcePackManager(self.data_dir)
        digest = decl["artifact"]["sha256"]
        cached = manager.cache_resource_pack_archive(digest, archive)
        self.assertEqual(cached.name, digest + ".zip")
        module_zip = self._create_signed_module_zip("game-upload-cache", "1.0.0", {
            "format": "thinkgrow.resource-pack-manifest/1",
            "rights_notice": DEFAULT_RIGHTS_NOTICE,
            "packs": [decl],
        })
        installed = install_module(module_zip, self.app_root, self.installed_dir,
                                   trusted_keys=self.trusted_keys, is_operator=True)
        self.assertTrue(installed["success"])
        self.assertTrue(manager.get_asset_manifest_path("game-upload-cache").is_file())
        pack_key = manager.pack_key(decl["id"], decl["version"], decl["content_sha256"])
        self.assertTrue(manager.verify_installed_pack_integrity(pack_key, decl))

    def test_g1_v2_package_with_resource_pack_installs_through_host_adapter(self):
        raw = json.loads((ROOT / "packages/contracts/examples/game-module-v2.example.json").read_text(encoding="utf-8"))
        raw["identity"]["content_sha256"] = "a" * 64
        raw["entrypoints"]["student"] = "index.html"
        raw["entrypoints"]["static"] = "index.html"
        pack_zip, pack_decl = self._create_pack_zip("v2-host-pack", "1.0.0", {"assets/cube.glb": b"v2-model-bytes"})
        raw["resource_packs"] = {"format": "thinkgrow.resource-pack-manifest/1", "rights_notice": DEFAULT_RIGHTS_NOTICE,
                                 "packs": [pack_decl]}
        module_buf = io.BytesIO()
        with zipfile.ZipFile(module_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(raw))
            zf.writestr("index.html", "<!doctype html><h1>V2</h1>")
        installed = install_module(module_buf.getvalue(), self.app_root, self.installed_dir,
                                   is_operator=True, resource_pack_archives={"v2-host-pack": pack_zip})
        self.assertTrue(installed["success"])
        self.assertEqual(installed["module_id"], "sample-word-match")
        self.assertTrue(installed["has_resource_packs"])
        manager = ResourcePackManager(self.data_dir)
        mapping = manager.get_asset_manifest_path("sample-word-match")
        self.assertTrue(mapping.is_file())
        payload = json.loads(mapping.read_text(encoding="utf-8"))
        self.assertEqual(Path(payload["assets/cube.glb"]).read_bytes(), b"v2-model-bytes")

    def test_cloud_runtime_without_pack_mapping_does_not_fallback_to_source_assets(self):
        server_cjs = ROOT / "experiments" / "eduworld-3d-prototype" / "server.cjs"
        source_asset = server_cjs.parent / "assets" / "buildings" / "ew3d-bld-civ-library-001-v1.glb"
        self.assertTrue(source_asset.is_file())
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        runner = self.work / "run_cloud_no_mapping.cjs"
        runner.write_text(f"""
const {{createApplication}}=require({json.dumps(server_cjs.as_posix())});
const app=createApplication({{dataDir:{json.dumps((self.work / "cloud-data").as_posix())},allowedHosts:['127.0.0.1']}});
app.server.listen({port},'127.0.0.1',()=>console.log('READY_CLOUD_{port}'));
""", encoding="utf-8")
        env = os.environ.copy()
        env.pop("CLASSROOM_GAME_ASSET_MANIFEST", None)
        env.pop("CLASSROOM_GAME_ASSET_DIR", None)
        env["THINKGROW_CLOUD_RUNTIME"] = "1"
        proc = subprocess.Popen(["node", str(runner)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        try:
            deadline = time.time() + 5
            ready = False
            while time.time() < deadline:
                line = proc.stdout.readline()
                if f"READY_CLOUD_{port}" in line:
                    ready = True
                    break
            self.assertTrue(ready, "Cloud-mode Node server did not start")
            with self.assertRaises(urllib.error.HTTPError) as raised:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/assets/buildings/ew3d-bld-civ-library-001-v1.glb", timeout=3)
            self.assertEqual(raised.exception.code, 404)
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/assets/asset-catalog.json", timeout=3) as response:
                self.assertEqual(response.status, 200)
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

    def test_configured_legacy_asset_mapping_without_hash_metadata_returns_404(self):
        manager = ResourcePackManager(self.data_dir)
        pack_root = manager.packs_dir / "legacy-pack@1.0.0_aaaaaaaaaaaa"
        asset_file = pack_root / "assets" / "legacy.glb"
        asset_file.parent.mkdir(parents=True)
        asset_file.write_bytes(b"unverified")
        mapping_file = manager.mappings_dir / "legacy-map.json"
        outside_root = self.work / "outside-pack"
        outside_file = outside_root / "assets" / "outside.glb"
        outside_file.parent.mkdir(parents=True)
        outside_file.write_bytes(b"outside")
        mapping = {
            "assets/legacy.glb": str(asset_file),
            "assets/outside.glb": {
                "path": str(outside_file), "sha256": hashlib.sha256(b"outside").hexdigest(),
                "bytes": len(b"outside"), "pack_key": pack_root.name, "pack_root": str(outside_root),
            },
        }
        mapping_file.write_text(json.dumps(mapping), encoding="utf-8")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        server_cjs = ROOT / "experiments" / "eduworld-3d-prototype" / "server.cjs"
        runner = self.work / "run_legacy_mapping.cjs"
        runner.write_text(f"""
const {{createApplication}}=require({json.dumps(server_cjs.as_posix())});
const app=createApplication({{assetManifest:{json.dumps(mapping_file.as_posix())},assetDir:{json.dumps(manager.packs_dir.as_posix())},allowedHosts:['127.0.0.1']}});
app.server.listen({port},'127.0.0.1',()=>console.log('READY_LEGACY_{port}'));
""", encoding="utf-8")
        proc = subprocess.Popen(["node", str(runner)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            deadline = time.time() + 5
            ready = False
            while time.time() < deadline:
                line = proc.stdout.readline()
                if f"READY_LEGACY_{port}" in line:
                    ready = True
                    break
            self.assertTrue(ready, "Legacy-map Node server did not start")
            with self.assertRaises(urllib.error.HTTPError) as raised:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/assets/legacy.glb", timeout=3)
            self.assertEqual(raised.exception.code, 404)
            with self.assertRaises(urllib.error.HTTPError) as outside_raised:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/assets/outside.glb", timeout=3)
            self.assertEqual(outside_raised.exception.code, 404)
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


if __name__ == "__main__":
    unittest.main()
