"""Unit and integration tests for Phase 4: Module Management, Inspection, Installation,
Permission Tiers, Lifecycle Separation, and Catalog Integration.
"""
import base64
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import zipfile

from 서버.game_crypto import ed25519_publickey, create_package_signature
from 서버.game_registry import GameRegistry
from 서버.game_runtime import GameRuntime, RuntimeErrorResponse
from 서버 import game_installer, game_api
from test_classroom_server import Handler

ROOT = Path(__file__).resolve().parents[1]


def make_zip_buffer(files_dict):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in files_dict.items():
            if isinstance(content, str):
                zf.writestr(name, content.encode("utf-8"))
            else:
                zf.writestr(name, content)
    buf.seek(0)
    return buf


class GameInstallerPhase4Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self.tmp.name)
        self.installed_dir = self.tmp_dir / "installed_modules"
        self.installed_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir = self.tmp_dir / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.test_seed = bytes.fromhex("44" * 32)
        self.test_pubkey = ed25519_publickey(self.test_seed).hex()
        self.trusted_keys = {"test-authority-phase4": self.test_pubkey}

        self.registry = GameRegistry(
            self.tmp_dir,
            installed_modules_dir=self.installed_dir,
            load_builtins=True,
            trusted_keys=self.trusted_keys,
        )
        self.runtime = GameRuntime(
            self.tmp_dir,
            "secret",
            lambda: {},
            lambda: "http",
            lambda: None,
            registry=self.registry,
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_catalog_listing_and_inspection(self):
        catalog = game_installer.get_catalog(self.registry)
        self.assertGreaterEqual(len(catalog), 2)
        ids = [item["id"] for item in catalog]
        self.assertIn("quiz-cards", ids)
        self.assertIn("speed-math", ids)
        for item in catalog:
            self.assertFalse(item["installed"])
            self.assertTrue(item["can_install"])

    def test_inspect_valid_static_package(self):
        manifest = {
            "schema_version": "1.0",
            "id": "chem-cards",
            "name": "화학 원소 카드",
            "version": "1.0.0",
            "author": "교사김철수",
            "category": "과학",
            "description": "원소 기호 매칭 카드 게임",
            "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
            "endpoints": {"student": "/index.html", "teacher": None},
            "transports": ["http"],
            "permissions": {"scope_required": False, "allowed_roles": ["student"]},
            "storage": {"persists_data": False, "backup_supported": False},
        }
        zip_buf = make_zip_buffer({
            "manifest.json": json.dumps(manifest),
            "index.html": "<h1>Chem Cards</h1>",
        })
        report = game_installer.inspect_package(zip_buf.getvalue(), trusted_keys=self.trusted_keys)
        self.assertTrue(report["valid"])
        self.assertTrue(report["can_install"])
        self.assertFalse(report["requires_operator_approval"])
        self.assertEqual(report["signature_status"], "static")
        self.assertEqual(report["id"], "chem-cards")

    def test_inspect_signed_server_package(self):
        with tempfile.TemporaryDirectory() as pkg_dir_raw:
            pkg_dir = Path(pkg_dir_raw)
            manifest = {
                "schema_version": "1.0",
                "id": "robot-lab",
                "name": "로봇 실습실",
                "version": "1.0.0",
                "author": "한국로봇교육원",
                "category": "실과/정보",
                "description": "블록 코딩 로봇 시뮬레이터",
                "runtime": {"type": "node_builtin", "entry_file": "server.js", "bundled_dependencies": True},
                "endpoints": {"student": "/play", "teacher": "/admin", "health": "/api/health"},
                "transports": ["http", "websocket"],
                "permissions": {"scope_required": True, "allowed_roles": ["teacher", "student"]},
                "storage": {"persists_data": True, "backup_supported": True},
            }
            (pkg_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            (pkg_dir / "server.js").write_text("console.log('robot');", encoding="utf-8")
            create_package_signature(pkg_dir, self.test_seed, "test-authority-phase4")

            # Pack to zip
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                for fn in ("manifest.json", "server.js", "package.sig"):
                    zf.write(pkg_dir / fn, arcname=fn)
            buf.seek(0)

            report = game_installer.inspect_package(buf.getvalue(), trusted_keys=self.trusted_keys)
            self.assertTrue(report["valid"])
            self.assertTrue(report["can_install"])
            self.assertFalse(report["requires_operator_approval"])
            self.assertEqual(report["signature_status"], "verified")

    def test_inspect_unsigned_or_bad_signature_server_package_blocked(self):
        # 1. Unsigned server package
        manifest = {
            "schema_version": "1.0",
            "id": "rogue-srv",
            "name": "미서명 서버 게임",
            "version": "1.0.0",
            "author": "해커",
            "category": "기타",
            "description": "미서명 코드",
            "runtime": {"type": "node_builtin", "entry_file": "server.js", "bundled_dependencies": True},
            "endpoints": {"student": "/play"},
            "transports": ["http"],
            "permissions": {"scope_required": False, "allowed_roles": ["student"]},
            "storage": {"persists_data": False, "backup_supported": False},
        }
        zip_buf = make_zip_buffer({
            "manifest.json": json.dumps(manifest),
            "server.js": "console.log('bad');",
        })
        report = game_installer.inspect_package(zip_buf.getvalue(), trusted_keys=self.trusted_keys)
        self.assertFalse(report["valid"])
        self.assertFalse(report["can_install"])
        self.assertTrue(report["requires_operator_approval"])
        self.assertEqual(report["signature_status"], "unsigned")
        self.assertIn("미서명 서버형 모듈", report["reasons"][0])

        # 2. Tampered signature
        zip_tampered = make_zip_buffer({
            "manifest.json": json.dumps(manifest),
            "server.js": "console.log('tampered');",
            "package.sig": json.dumps({
                "key_id": "test-authority-phase4",
                "public_key": self.test_pubkey,
                "signature": "00" * 64,
                "package_digest": "00" * 32,
            }),
        })
        rep_tampered = game_installer.inspect_package(zip_tampered.getvalue(), trusted_keys=self.trusted_keys)
        self.assertFalse(rep_tampered["valid"])
        self.assertFalse(rep_tampered["can_install"])
        self.assertTrue(rep_tampered["requires_operator_approval"])

    def test_teacher_cannot_install_unverified_server_package(self):
        manifest = {
            "schema_version": "1.0",
            "id": "unverified-srv",
            "name": "미인가 서버",
            "version": "1.0.0",
            "author": "외부",
            "category": "수학",
            "description": "미인가",
            "runtime": {"type": "node_builtin", "entry_file": "server.js", "bundled_dependencies": True},
            "endpoints": {"student": "/play"},
            "transports": ["http"],
            "permissions": {"scope_required": False, "allowed_roles": ["student"]},
            "storage": {"persists_data": False, "backup_supported": False},
        }
        zip_buf = make_zip_buffer({
            "manifest.json": json.dumps(manifest),
            "server.js": "console.log(1);",
        })
        b64 = base64.b64encode(zip_buf.getvalue()).decode()

        # Regular remote teacher attempting to install unsigned server module -> 403
        h_teacher = Handler("/api/games/install", {"package_base64": b64}, "teacher", "POST", "192.168.1.100", None, None)
        self.assertTrue(game_api.dispatch(h_teacher, self.runtime, lambda m: None, "127.0.0.1", 8000))
        self.assertEqual(h_teacher.status, 403)
        res = json.loads(h_teacher.wfile.getvalue().decode())
        self.assertIn("운영자 승인이 필요합니다", res["error"])

    def test_zip_slip_and_path_traversal_rejected(self):
        manifest = {
            "schema_version": "1.0",
            "id": "slip-mod",
            "name": "슬립 모듈",
            "version": "1.0.0",
            "author": "공격자",
            "category": "기타",
            "description": "Zip Slip 시도",
            "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
            "endpoints": {"student": "/index.html"},
            "transports": ["http"],
            "permissions": {"scope_required": False, "allowed_roles": ["student"]},
            "storage": {"persists_data": False, "backup_supported": False},
        }
        for evil_path in ("../escape.txt", "../../secret.key", "/root.txt", "C:/Windows/win.ini", "CON.txt"):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("manifest.json", json.dumps(manifest))
                zf.writestr("index.html", "<h1>OK</h1>")
                zf.writestr(evil_path, "EVIL")
            buf.seek(0)
            report = game_installer.inspect_package(buf.getvalue(), trusted_keys=self.trusted_keys)
            self.assertFalse(report["valid"], evil_path)
            self.assertFalse(report["can_install"], evil_path)

    def test_prohibited_binary_extensions_rejected(self):
        manifest = {
            "schema_version": "1.0",
            "id": "binary-mod",
            "name": "바이너리 모듈",
            "version": "1.0.0",
            "author": "공격자",
            "category": "기타",
            "description": "실행 바이너리 포함",
            "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
            "endpoints": {"student": "/index.html"},
            "transports": ["http"],
            "permissions": {"scope_required": False, "allowed_roles": ["student"]},
            "storage": {"persists_data": False, "backup_supported": False},
        }
        for prohibited_ext in (".exe", ".bat", ".cmd", ".ps1", ".vbs", ".dll", ".sh"):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("manifest.json", json.dumps(manifest))
                zf.writestr("index.html", "<h1>OK</h1>")
                zf.writestr("payload" + prohibited_ext, "binary")
            buf.seek(0)
            report = game_installer.inspect_package(buf.getvalue(), trusted_keys=self.trusted_keys)
            self.assertFalse(report["valid"], prohibited_ext)
            self.assertIn("실행 금지된 확장자", report["reasons"][0])

    def test_install_from_catalog_and_runtime_integration(self):
        # 1. Install quiz-cards from approved catalog via API
        h_inst = Handler("/api/games/install", {"catalog_id": "quiz-cards"}, "teacher", "POST", "127.0.0.1", None, None)
        self.assertTrue(game_api.dispatch(h_inst, self.runtime, lambda m: None, "127.0.0.1", 8000))
        self.assertEqual(h_inst.status, 200)
        res = json.loads(h_inst.wfile.getvalue().decode())
        self.assertEqual(res["module_id"], "quiz-cards")

        # 2. Module is present in registry and installed directory
        self.assertIn("quiz-cards", self.registry)
        desc = self.registry["quiz-cards"]
        self.assertEqual(desc.name, "플래시 퀴즈 카드")
        self.assertTrue((self.installed_dir / "quiz-cards" / "manifest.json").exists())

        # 3. Status API reflects installed module
        h_status = Handler("/api/games/status", None, "teacher", "GET", "127.0.0.1", None, None)
        self.assertTrue(game_api.dispatch(h_status, self.runtime, lambda m: None, "127.0.0.1", 8000))
        st_data = json.loads(h_status.wfile.getvalue().decode())
        installed_ids = [g["id"] for g in st_data["games"]]
        self.assertIn("quiz-cards", installed_ids)

    def test_uninstall_lifecycle_and_data_preservation(self):
        # 1. Install a module first
        game_installer.install_from_catalog(
            "quiz-cards",
            project_root=self.tmp_dir,
            installed_dir=self.installed_dir,
            runtime=self.runtime,
        )
        self.assertIn("quiz-cards", self.registry)

        # 2. Create saved game data in 서버/data/modules/quiz-cards/
        mod_data_dir = self.tmp_dir / "서버" / "data" / "modules" / "quiz-cards"
        mod_data_dir.mkdir(parents=True, exist_ok=True)
        (mod_data_dir / "card_scores.json").write_text('{"score": 95}', encoding="utf-8")

        # Check /api/games/quiz-cards/data API
        h_data = Handler("/api/games/quiz-cards/data", None, "teacher", "GET", "127.0.0.1", None, None)
        self.assertTrue(game_api.dispatch(h_data, self.runtime, lambda m: None, "127.0.0.1", 8000))
        self.assertEqual(h_data.status, 200)
        d_res = json.loads(h_data.wfile.getvalue().decode())
        self.assertTrue(d_res["has_data"])
        self.assertEqual(d_res["file_count"], 1)

        # 3. Uninstall with keep_data=True (default policy)
        h_uninst = Handler("/api/games/quiz-cards/uninstall", {"keep_data": True}, "teacher", "POST", "127.0.0.1", None, None)
        self.assertTrue(game_api.dispatch(h_uninst, self.runtime, lambda m: None, "127.0.0.1", 8000))
        self.assertEqual(h_uninst.status, 200)
        un_res = json.loads(h_uninst.wfile.getvalue().decode())
        self.assertTrue(un_res["data_kept"])
        self.assertIsNotNone(un_res["data_archived"])

        # Code in installed_modules is removed
        self.assertFalse((self.installed_dir / "quiz-cards").exists())
        self.assertNotIn("quiz-cards", self.registry)

        # Saved data was moved to modules_archived and preserved!
        archived_dir = self.tmp_dir / un_res["data_archived"]
        self.assertTrue(archived_dir.exists())
        self.assertTrue((archived_dir / "card_scores.json").exists())
        self.assertEqual(json.loads((archived_dir / "card_scores.json").read_text(encoding="utf-8")), {"score": 95})

    def test_builtin_games_cannot_be_uninstalled(self):
        for b_id in ("pico", "donut", "alley8", "fraction_blitz", "word_match"):
            h = Handler(f"/api/games/{b_id}/uninstall", {"keep_data": True}, "teacher", "POST", "127.0.0.1", None, None)
            self.assertTrue(game_api.dispatch(h, self.runtime, lambda m: None, "127.0.0.1", 8000))
            self.assertEqual(h.status, 400)
            self.assertIn("기본 내장 게임은 제거할 수 없습니다", json.loads(h.wfile.getvalue().decode())["error"])

    def test_anonymous_vote_and_roulette_excluded_from_catalog_and_registry(self):
        catalog = game_installer.get_catalog(self.registry)
        for item in catalog:
            self.assertNotIn("vote", item["id"])
            self.assertNotIn("roulette", item["id"])
        for reg_key in self.registry:
            self.assertNotIn("vote", reg_key)
            self.assertNotIn("roulette", reg_key)

    def test_unauthenticated_uninstall_and_data_blocked(self):
        # 1. Install quiz-cards first
        game_installer.install_from_catalog(
            "quiz-cards",
            project_root=self.tmp_dir,
            installed_dir=self.installed_dir,
            runtime=self.runtime,
        )
        self.assertIn("quiz-cards", self.registry)

        # 2. Student or anonymous tries to uninstall
        for unauth_role in (None, "student"):
            h_uninst = Handler("/api/games/quiz-cards/uninstall", {"keep_data": False}, unauth_role, "POST", "127.0.0.1", None, None)
            self.assertTrue(game_api.dispatch(h_uninst, self.runtime, lambda m: None, "127.0.0.1", 8000))
            self.assertEqual(h_uninst.status, 403, f"Role {unauth_role} must be rejected with 403")
            self.assertIn("교사 로그인", json.loads(h_uninst.wfile.getvalue().decode())["error"])
            # Module remains installed
            self.assertIn("quiz-cards", self.registry)

            # Same for data query
            h_data = Handler("/api/games/quiz-cards/data", None, unauth_role, "GET", "127.0.0.1", None, None)
            self.assertTrue(game_api.dispatch(h_data, self.runtime, lambda m: None, "127.0.0.1", 8000))
            self.assertEqual(h_data.status, 403, f"Role {unauth_role} data access must be rejected with 403")

    def test_legacy_path_uninstall_and_data_rejected(self):
        game_installer.install_from_catalog(
            "quiz-cards",
            project_root=self.tmp_dir,
            installed_dir=self.installed_dir,
            runtime=self.runtime,
        )
        # Attempting uninstall via legacy path /api/{id}/uninstall must return 404
        for target_id in ("quiz-cards", "donut", "pico", "alley8"):
            h = Handler(f"/api/{target_id}/uninstall", {"keep_data": False}, "teacher", "POST", "127.0.0.1", None, None)
            self.assertTrue(game_api.dispatch(h, self.runtime, lambda m: None, "127.0.0.1", 8000))
            self.assertEqual(h.status, 404, f"Legacy uninstall route for {target_id} must be 404")
            self.assertIn("지원하지 않는 게임 명령", json.loads(h.wfile.getvalue().decode())["error"])

            h_d = Handler(f"/api/{target_id}/data", None, "teacher", "GET", "127.0.0.1", None, None)
            self.assertTrue(game_api.dispatch(h_d, self.runtime, lambda m: None, "127.0.0.1", 8000))
            self.assertEqual(h_d.status, 404, f"Legacy data route for {target_id} must be 404")

    def test_update_atomic_rollback_on_failure(self):
        # 1. Install V1 of a module
        manifest_v1 = {
            "schema_version": "1.0",
            "id": "atomic-test",
            "name": "원자성 테스트 게임",
            "version": "1.0.0",
            "author": "교사테스터",
            "category": "기타",
            "description": "버전 1 코드",
            "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
            "endpoints": {"student": "/index.html", "teacher": None},
            "transports": ["http"],
            "permissions": {"scope_required": False, "allowed_roles": ["student"]},
            "storage": {"persists_data": False, "backup_supported": False},
        }
        v1_zip = make_zip_buffer({
            "manifest.json": json.dumps(manifest_v1),
            "index.html": "<h1>Version 1.0</h1>",
            "critical_logic.js": "const VERSION = '1.0.0';",
        })
        game_installer.install_module(
            v1_zip.getvalue(),
            project_root=self.tmp_dir,
            installed_dir=self.installed_dir,
            trusted_keys=self.trusted_keys,
            is_operator=True,
            runtime=self.runtime,
        )

        mod_dest = self.installed_dir / "atomic-test"
        self.assertTrue((mod_dest / "critical_logic.js").exists())
        self.assertEqual((mod_dest / "critical_logic.js").read_text(encoding="utf-8"), "const VERSION = '1.0.0';")

        # 2. Prepare V2 package
        manifest_v2 = dict(manifest_v1, version="2.0.0", description="버전 2 코드")
        v2_zip = make_zip_buffer({
            "manifest.json": json.dumps(manifest_v2),
            "index.html": "<h1>Version 2.0</h1>",
            "critical_logic.js": "const VERSION = '2.0.0';",
        })

        # 3. Simulate failure during copytree
        from unittest.mock import patch
        orig_copytree = shutil.copytree

        def failing_copytree(src, dst, *args, **kwargs):
            if Path(dst).name == "atomic-test":
                raise IOError("Simulated disk error or permission failure during update copy!")
            return orig_copytree(src, dst, *args, **kwargs)

        with patch("shutil.copytree", side_effect=failing_copytree):
            with self.assertRaises(RuntimeError) as ctx:
                game_installer.install_module(
                    v2_zip.getvalue(),
                    project_root=self.tmp_dir,
                    installed_dir=self.installed_dir,
                    trusted_keys=self.trusted_keys,
                    is_operator=True,
                    runtime=self.runtime,
                )
            self.assertIn("이전 버전으로 복구되었습니다", str(ctx.exception))

        # 4. Verify V1 code is fully restored and intact!
        self.assertTrue(mod_dest.exists())
        self.assertTrue((mod_dest / "critical_logic.js").exists())
        self.assertEqual((mod_dest / "critical_logic.js").read_text(encoding="utf-8"), "const VERSION = '1.0.0';")
        man = json.loads((mod_dest / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(man["version"], "1.0.0")

    def test_operator_cannot_install_unverified_or_unsigned_server_module(self):
        # 1. Unsigned server module
        manifest_srv = {
            "schema_version": "1.0",
            "id": "operator-bypass-test",
            "name": "운영자 우회 방지 테스트",
            "version": "1.0.0",
            "author": "해커",
            "category": "기타",
            "description": "미서명 서버 코드",
            "runtime": {"type": "node_builtin", "entry_file": "server.js", "bundled_dependencies": True},
            "endpoints": {"student": "/play", "teacher": None},
            "transports": ["http"],
            "permissions": {"scope_required": False, "allowed_roles": ["student"]},
            "storage": {"persists_data": False, "backup_supported": False},
        }
        zip_unsigned = make_zip_buffer({
            "manifest.json": json.dumps(manifest_srv),
            "server.js": "console.log('malicious unsigned server');",
        })

        # Even with is_operator=True, install_module must strictly reject unsigned server modules
        with self.assertRaises(ValueError) as ctx:
            game_installer.install_module(
                zip_unsigned.getvalue(),
                project_root=self.tmp_dir,
                installed_dir=self.installed_dir,
                trusted_keys=self.trusted_keys,
                is_operator=True,
                runtime=self.runtime,
            )
        self.assertFalse((self.installed_dir / "operator-bypass-test").exists())

        # 2. Tampered signature server module
        zip_tampered = make_zip_buffer({
            "manifest.json": json.dumps(manifest_srv),
            "server.js": "console.log('tampered server');",
            "package.sig": json.dumps({
                "key_id": "test-authority-phase4",
                "public_key": self.test_pubkey,
                "signature": "00" * 64,
                "package_digest": "00" * 32,
            }),
        })
        with self.assertRaises(ValueError) as ctx2:
            game_installer.install_module(
                zip_tampered.getvalue(),
                project_root=self.tmp_dir,
                installed_dir=self.installed_dir,
                trusted_keys=self.trusted_keys,
                is_operator=True,
                runtime=self.runtime,
            )
        self.assertFalse((self.installed_dir / "operator-bypass-test").exists())


if __name__ == "__main__":
    unittest.main()
