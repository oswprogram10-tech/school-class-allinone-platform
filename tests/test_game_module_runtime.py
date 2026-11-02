"""Unit tests for module runtime abstraction: StaticGameModule, ProcessGameModule, and GameRuntime integration."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from 서버.game_registry import GameRegistry, GameModuleDescriptor
from 서버.game_module import StaticGameModule, ProcessGameModule, RuntimeErrorResponse
from 서버.game_runtime import GameRuntime

ROOT = Path(__file__).resolve().parents[1]


class StaticGameModuleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "index.html").write_text("<h1>Static</h1>", encoding="utf-8")

        self.descriptor = GameModuleDescriptor(
            id="test-static",
            name="테스트 정적",
            version="1.0.0",
            author="교사",
            description="",
            category="수학",
            runtime_type="static",
            entry_file="index.html",
            endpoints={"teacher": None, "student": "/index.html", "studio": None, "health": None},
            transports=["http"],
            permissions={"scope_required": False, "allowed_roles": ["student"]},
            storage={"persists_data": False, "data_dir": "data/", "backup_supported": False},
            is_builtin=False,
            module_dir=self.dir,
            manifest={},
            port=None,
        )
        self.module = StaticGameModule(self.descriptor)

    def tearDown(self):
        self.tmp.cleanup()

    def test_static_never_occupies_port(self):
        self.assertFalse(self.module.occupied())

    def test_static_initial_status_is_healthy(self):
        st = self.module.status()
        self.assertEqual(st["id"], "test-static")
        self.assertEqual(st["phase"], "healthy")
        self.assertTrue(st["running"])
        self.assertTrue(st["owned"])
        self.assertIsNone(st["port"])
        self.assertIsNone(st["pid"])

    def test_static_start_and_release_scope(self):
        scope = {"teacher_id": "teacher1", "class_id": "class1"}
        st = self.module.start(scope)
        self.assertEqual(st["scope"], scope)

        # Starting with different scope without release raises error
        with self.assertRaises(RuntimeErrorResponse):
            self.module.start({"teacher_id": "teacher2", "class_id": "class2"})

        st = self.module.release()
        self.assertIsNone(st["scope"])


class ProcessGameModuleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        (self.dir / "server.js").write_text("// node", encoding="utf-8")

        self.descriptor = GameModuleDescriptor(
            id="test-process",
            name="테스트 프로세스",
            version="1.0.0",
            author="교사",
            description="",
            category="과학",
            runtime_type="node_builtin",
            entry_file="server.js",
            endpoints={"teacher": "/teacher/", "student": "/student/", "studio": None, "health": "/api/health"},
            transports=["http", "websocket"],
            permissions={"scope_required": True, "allowed_roles": ["teacher", "student"]},
            storage={"persists_data": True, "data_dir": "data/", "backup_supported": True},
            is_builtin=False,
            module_dir=self.dir,
            manifest={},
            port=8200,
        )
        self.module = ProcessGameModule(
            self.descriptor,
            protocol_getter=lambda: "http",
            client_context_getter=lambda: None,
            windows_children_getter=lambda: None,
            secret="test-master-secret",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_port_conflict_prevents_unowned_adoption(self):
        with patch.object(self.module, "occupied", return_value=True), patch("서버.game_module.subprocess.Popen") as popen:
            self.assertEqual(self.module.status()["phase"], "port_conflict")
            with self.assertRaises(RuntimeErrorResponse) as ctx:
                self.module.start()
            self.assertIn("다른 프로그램이 게임 포트를 사용 중입니다", str(ctx.exception))
            popen.assert_not_called()

    def test_environment_stripping_and_whitelist(self):
        """Verifies that CLASSROOM_AUTH_SECRET is NOT passed to new installed modules, but whitelisted variables are."""
        fake_proc = Mock(pid=1234, poll=Mock(return_value=None))

        with patch.object(self.module, "occupied", return_value=False), \
             patch.object(self.module, "health", return_value={"gameId": "test-process", "status": "healthy"}), \
             patch("서버.game_module.subprocess.Popen", return_value=fake_proc) as popen:

            scope = {"teacher_id": "t", "class_id": "c"}
            st = self.module.start(scope)
            self.assertEqual(st["phase"], "healthy")

            popen.assert_called_once()
            called_env = popen.call_args.kwargs["env"]

            # Must NOT contain master server secret
            self.assertNotIn("CLASSROOM_AUTH_SECRET", called_env)

            # Must contain whitelisted variables
            self.assertEqual(called_env["PORT"], "8200")
            self.assertEqual(called_env["CLASSROOM_GAME_PORT"], "8200")
            self.assertEqual(called_env["CLASSROOM_GAME_ID"], "test-process")
            self.assertIn("CLASSROOM_GAME_INSTANCE", called_env)
            self.assertIn("CLASSROOM_INSTANCE_TOKEN", called_env)
            self.assertEqual(called_env["CLASSROOM_MANAGED_CHILD"], "1")
            self.assertIn("CLASSROOM_GAME_DATA_DIR", called_env)


class GameRuntimeIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.installed_dir = Path(self.tmp.name) / "installed_modules"
        self.installed_dir.mkdir(parents=True, exist_ok=True)

        # Install custom static game
        static_dir = self.installed_dir / "custom-static"
        static_dir.mkdir()
        (static_dir / "index.html").write_text("<head></head><h1>Custom Static</h1>", encoding="utf-8")
        manifest_static = {
            "schema_version": "1.0",
            "id": "custom-static",
            "name": "커스텀 정적",
            "version": "1.0.0",
            "author": "교사A",
            "description": "",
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
            "permissions": {"scope_required": False, "allowed_roles": ["student"]},
            "storage": {"persists_data": False, "backup_supported": False},
        }
        (static_dir / "manifest.json").write_text(json.dumps(manifest_static), encoding="utf-8")

        registry = GameRegistry(ROOT, installed_modules_dir=self.installed_dir, load_builtins=True)
        self.runtime = GameRuntime(ROOT, "secret", lambda: {}, lambda: "http", lambda: None,
                                   registry=registry, data_root=Path(self.tmp.name) / "runtime-data")

    def tearDown(self):
        self.tmp.cleanup()

    def test_runtime_recognizes_builtins_and_installed(self):
        self.assertIn("alley8", self.runtime.states)
        self.assertIn("donut", self.runtime.states)
        self.assertIn("pico", self.runtime.states)
        self.assertIn("fraction_blitz", self.runtime.states)
        self.assertIn("custom-static", self.runtime.states)

    def test_static_module_runtime_status(self):
        st = self.runtime.status("custom-static")
        self.assertEqual(st["phase"], "healthy")
        self.assertTrue(st["running"])
        self.assertIsNone(st["port"])

    def test_legacy_games_dictionary_still_accessible(self):
        from 서버.game_runtime import GAMES
        self.assertIn("alley8", GAMES)
        self.assertIn("donut", GAMES)
        self.assertIn("pico", GAMES)

    def test_installed_same_id_uses_its_own_entry_port_and_no_platform_secret(self):
        import copy
        from 서버.game_gateway import validate_upstream_port
        desc = copy.deepcopy(self.runtime.registry["pico"])
        desc.is_builtin = False
        desc.runtime_type = "node_packaged"
        desc.module_dir = Path(self.tmp.name) / "replacement-pico"
        desc.module_dir.mkdir()
        desc.entry_file = "approved-entry.js"
        (desc.module_dir / desc.entry_file).write_text("// synthetic entry", encoding="utf-8")
        desc.port = 8207
        desc.name = "Installed Pico"
        from 서버.game_crypto import create_package_signature, ed25519_publickey
        import secrets
        raw = {**desc.manifest, "name": desc.name,
               "runtime": {**desc.manifest["runtime"], "type": desc.runtime_type, "entry_file": desc.entry_file}}
        (desc.module_dir / "manifest.json").write_text(json.dumps(raw), encoding="utf-8")
        seed = secrets.token_bytes(32)
        self.runtime.registry.trusted_keys = {"ephemeral-module-test": ed25519_publickey(seed).hex()}
        create_package_signature(desc.module_dir, seed, "ephemeral-module-test")
        from 서버.game_manifest import load_and_validate_manifest
        desc.manifest = load_and_validate_manifest(desc.module_dir / "manifest.json", trusted_keys=self.runtime.registry.trusted_keys)
        self.runtime.registry.modules["pico"] = desc
        self.runtime.registry.port_pool.leases["pico"] = desc.port
        self.runtime.checkpoint_store = Mock()
        with patch.object(self.runtime, "occupied", return_value=False), \
             patch.object(self.runtime, "health", return_value={"ok": True}), \
             patch("서버.game_runtime.WindowsChildren"), \
             patch("서버.game_runtime.subprocess.Popen") as popen:
            popen.return_value.poll.return_value = None
            try:
                status = self.runtime.start("pico", {"teacher_id":"synthetic-teacher", "class_id":"synthetic-class"})
                call = popen.call_args
                self.assertEqual(call.args[0], ["node", str(desc.module_dir / desc.entry_file)])
                self.assertEqual(call.kwargs["cwd"], desc.module_dir)
                self.assertEqual(call.kwargs["env"]["PORT"], "8207")
                self.assertNotIn("CLASSROOM_AUTH_SECRET", call.kwargs["env"])
                self.assertEqual(status["title"], desc.name)
                self.assertEqual(status["port"], desc.port)
                self.runtime.checkpoint_store.claim.assert_not_called()
                self.assertEqual(validate_upstream_port("pico", desc.port, self.runtime.registry), desc.port)
                with self.assertRaises(RuntimeErrorResponse):
                    validate_upstream_port("pico", 8208, self.runtime.registry)
            finally:
                self.runtime.close()

    def test_installed_payload_is_rechecked_and_data_isolated_by_scope_and_version(self):
        import secrets
        from 서버.game_crypto import create_package_signature, ed25519_publickey
        from 서버.game_manifest import load_and_validate_manifest
        from dataclasses import replace
        raw = dict(self.runtime.registry["pico"].manifest)
        raw["runtime"] = {**raw["runtime"], "entry_file": "server.js", "type": "node_packaged"}
        directory = Path(self.tmp.name) / "signed-runtime"
        directory.mkdir()
        (directory / "server.js").write_text("// approved first version", encoding="utf-8")
        (directory / "manifest.json").write_text(json.dumps(raw), encoding="utf-8")
        seed = secrets.token_bytes(32)
        self.runtime.registry.trusted_keys = {"ephemeral-module-test": ed25519_publickey(seed).hex()}
        create_package_signature(directory, seed, "ephemeral-module-test")
        desc = replace(self.runtime.registry["pico"], is_builtin=False, module_dir=directory,
                       manifest=load_and_validate_manifest(directory / "manifest.json", trusted_keys=self.runtime.registry.trusted_keys))
        scope = {"teacher_id": "synthetic-teacher", "class_id": "synthetic-a"}
        first = self.runtime._installed_release_data_dir(desc, scope)
        first.mkdir(parents=True)
        (first / "preserved.txt").write_text("old progress", encoding="utf-8")
        self.assertNotEqual(first, self.runtime._installed_release_data_dir(desc, {**scope, "class_id": "synthetic-b"}))
        self.assertEqual(first, self.runtime._installed_release_data_dir(desc, scope))
        self.assertEqual(first.parent.parent.name, "v1")
        self.assertLess(len(str(first / "edu-runner.sqlite")), 260)

        # Existing records at the historical path remain authoritative.
        import hashlib
        package_digest = json.loads((directory / "package.sig").read_text(encoding="utf-8"))["package_digest"]
        scope_digest = hashlib.sha256(json.dumps(scope, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        legacy = self.runtime.data_root / desc.id / desc.version / package_digest / scope_digest
        legacy.mkdir(parents=True)
        (legacy / "preserved-legacy.txt").write_text("legacy records", encoding="utf-8")
        self.assertEqual(legacy, self.runtime._installed_release_data_dir(desc, scope))
        self.assertEqual((legacy / "preserved-legacy.txt").read_text(encoding="utf-8"), "legacy records")

        raw["version"] = "2.0.0"
        (directory / "manifest.json").write_text(json.dumps(raw), encoding="utf-8")
        create_package_signature(directory, seed, "ephemeral-module-test")
        upgraded = replace(desc, version="2.0.0", manifest=load_and_validate_manifest(directory / "manifest.json", trusted_keys=self.runtime.registry.trusted_keys))
        self.assertNotEqual(first, self.runtime._installed_release_data_dir(upgraded, scope))
        self.assertEqual((first / "preserved.txt").read_text(), "old progress")
        self.runtime.registry.modules["pico"] = upgraded
        (directory / "server.js").write_text("// changed after registration", encoding="utf-8")
        with patch("서버.game_runtime.subprocess.Popen") as popen:
            with self.assertRaises(RuntimeErrorResponse):
                self.runtime.start("pico", scope)
            popen.assert_not_called()
        self.assertEqual((first / "preserved.txt").read_text(), "old progress")

    def test_explicit_empty_registry_does_not_restore_builtins_or_direct_start(self):
        empty = Path(self.tmp.name) / "empty-modules"
        empty.mkdir()
        registry = GameRegistry(ROOT, installed_modules_dir=empty, load_builtins=False)
        runtime = GameRuntime(ROOT, "test", lambda: {}, lambda: "http", lambda: None, registry=registry)
        self.assertEqual(runtime.all_keys(), [])
        # A retained lifecycle tombstone must not resurrect removed built-in code.
        runtime.states["pico"] = self.runtime.states["pico"]
        runtime.locks["pico"] = self.runtime.locks["pico"]
        self.assertEqual(runtime.all_keys(), [])
        with patch("서버.game_runtime.subprocess.Popen") as popen:
            with self.assertRaises(RuntimeErrorResponse):runtime.start("pico")
            popen.assert_not_called()
        runtime.close()

    def test_gateway_route_resolution_with_registry(self):
        from 서버.game_gateway import resolve_route
        # Built-in routes
        self.assertEqual(resolve_route("/play/pico/dashboard"), ("pico", "/dashboard"))
        # Modular routes resolved via registry
        self.assertEqual(resolve_route("/play/custom-static/index.html", self.runtime.registry), ("custom-static", "/index.html"))
        # Unknown routes return None
        self.assertIsNone(resolve_route("/play/unknown-module/index.html", self.runtime.registry))
        # Path traversal rejected with 400
        with self.assertRaises(RuntimeErrorResponse):
            resolve_route("/play/custom-static/..%2fsecret", self.runtime.registry)

    def test_game_api_dispatch_includes_installed_modules(self):
        from 서버 import game_api
        from test_classroom_server import Handler

        # 1. /api/games/status (unified) includes installed modules
        h_status = Handler("/api/games/status", None, "teacher", "GET", "127.0.0.1", None, None)
        self.assertTrue(game_api.dispatch(h_status, self.runtime, lambda m: None, "127.0.0.1", 8000))
        res_data = json.loads(h_status.wfile.getvalue().decode())
        game_ids = [g["id"] for g in res_data["games"]]
        self.assertIn("custom-static", game_ids)
        self.assertIn("pico", game_ids)

        # 2. /api/games/custom-static/status (unified single game)
        h_single = Handler("/api/games/custom-static/status", None, "teacher", "GET", "127.0.0.1", None, None)
        self.assertTrue(game_api.dispatch(h_single, self.runtime, lambda m: None, "127.0.0.1", 8000))
        res_single = json.loads(h_single.wfile.getvalue().decode())
        self.assertEqual(res_single["id"], "custom-static")
        self.assertTrue(res_single["running"])

        # 3. /api/custom-static/status (legacy compatibility wrapper)
        h_legacy = Handler("/api/custom-static/status", None, "teacher", "GET", "127.0.0.1", None, None)
        self.assertTrue(game_api.dispatch(h_legacy, self.runtime, lambda m: None, "127.0.0.1", 8000))
        res_legacy = json.loads(h_legacy.wfile.getvalue().decode())
        self.assertEqual(res_legacy["id"], "custom-static")
        self.assertIn("/play/custom-static/index.html", res_legacy["studentUrl"])

        # 4. /api/games/participation includes running static module
        h_part = Handler("/api/games/participation", None, "student", "GET", "127.0.0.1", None, None)
        self.assertTrue(game_api.dispatch(h_part, self.runtime, lambda m: None, "127.0.0.1", 8000))
        res_part = json.loads(h_part.wfile.getvalue().decode())
        part_ids = [g["id"] for g in res_part["games"]]
        self.assertIn("custom-static", part_ids)

    def test_gateway_relay_serves_static_assets_with_csp_sandbox(self):
        from 서버 import game_gateway
        from test_classroom_server import Handler

        # 1. Successful asset serve with CSP sandbox header
        h_relay = Handler("/play/custom-static/index.html", None, "student", "GET", "127.0.0.1", None, None)
        handled = game_gateway.relay(h_relay, self.runtime, lambda k: "student")
        self.assertTrue(handled)
        self.assertEqual(h_relay.status, 200)
        self.assertIn("sandbox allow-scripts allow-forms", h_relay.response_headers.get("Content-Security-Policy", ""))
        self.assertIn("nosniff", h_relay.response_headers.get("X-Content-Type-Options", ""))
        body = h_relay.wfile.getvalue().decode("utf-8")
        self.assertIn("<h1>Custom Static</h1>", body)
        self.assertIn('Object.defineProperty(window,"localStorage"', body)
        self.assertIn("const values=new Map()", body)

        # 2. Non-existent asset returns 404
        h_404 = Handler("/play/custom-static/missing.js", None, "student", "GET", "127.0.0.1", None, None)
        self.assertTrue(game_gateway.relay(h_404, self.runtime, lambda k: "student"))
        self.assertEqual(h_404.status, 404)


class GatewayPhase3SecurityTests(unittest.TestCase):
    """Phase 3 tests: arbitrary port/SSRF, invalid signature, expired auth, unregistered module,
    student access to teacher routes, header spoofing, transport enforcement, path traversal/symlink,
    and non-destructive error handling."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.installed_dir = Path(self.tmp.name) / "installed_modules"
        self.installed_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir = Path(self.tmp.name) / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)

        # 1. Valid static module with teacher & student endpoints
        self.static_dir = self.installed_dir / "quiz-static"
        self.static_dir.mkdir()
        (self.static_dir / "index.html").write_text("<h1>Student Quiz</h1>", encoding="utf-8")
        (self.static_dir / "teacher.html").write_text("<h1>Teacher Quiz</h1>", encoding="utf-8")
        (self.static_dir / "secret.py").write_text("SECRET=1", encoding="utf-8")
        manifest_static = {
            "schema_version": "1.0",
            "id": "quiz-static",
            "name": "정적 퀴즈",
            "version": "1.0.0",
            "author": "교사A",
            "description": "",
            "category": "퀴즈",
            "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
            "endpoints": {"teacher": "/teacher.html", "student": "/index.html", "studio": "/studio.html"},
            "transports": ["http"],
            "permissions": {"scope_required": True, "allowed_roles": ["teacher", "student"]},
            "storage": {"persists_data": False, "backup_supported": False},
        }
        (self.static_dir / "manifest.json").write_text(json.dumps(manifest_static), encoding="utf-8")

        # 2. Signed HTTP-only server module (no websocket/sse allowed)
        from 서버.game_crypto import ed25519_publickey, create_package_signature
        self.priv_seed = bytes.fromhex("33" * 32)
        self.pub_hex = ed25519_publickey(self.priv_seed).hex()
        self.trusted_keys = {"test-phase3-key": self.pub_hex}

        self.srv_dir = self.installed_dir / "http-only-srv"
        self.srv_dir.mkdir()
        (self.srv_dir / "server.js").write_text("// http only server", encoding="utf-8")
        manifest_srv = {
            "schema_version": "1.0",
            "id": "http-only-srv",
            "name": "HTTP 전용 서버 게임",
            "version": "1.0.0",
            "author": "교사B",
            "description": "",
            "category": "협동",
            "runtime": {
                "type": "node_builtin",
                "entry_file": "server.js",
                "node_version": ">=22.13.0",
                "bundled_dependencies": True,
            },
            "endpoints": {"teacher": "/admin/panel", "student": "/play", "studio": "/maker", "health": "/api/health"},
            "transports": ["http"],
            "permissions": {"scope_required": True, "allowed_roles": ["teacher", "student"]},
            "storage": {"persists_data": True, "data_dir": "data/", "backup_supported": True},
        }
        (self.srv_dir / "manifest.json").write_text(json.dumps(manifest_srv), encoding="utf-8")
        create_package_signature(self.srv_dir, self.priv_seed, "test-phase3-key")

        self.registry = GameRegistry(
            ROOT, installed_modules_dir=self.installed_dir, load_builtins=True,
            trusted_keys=self.trusted_keys,
        )
        self.runtime = GameRuntime(ROOT, "phase3-secret", lambda: {}, lambda: "http", lambda: None, registry=self.registry)

    def tearDown(self):
        self.tmp.cleanup()

    def test_unregistered_module_returns_404_at_gateway(self):
        from 서버 import game_gateway
        from test_classroom_server import Handler

        h = Handler("/play/nonexistent-mod/index.html", None, "teacher", "GET", "127.0.0.1", None, None)
        handled = game_gateway.relay(h, self.runtime, lambda k: "teacher")
        self.assertTrue(handled)
        self.assertEqual(h.status, 404)
        err = json.loads(h.wfile.getvalue().decode("utf-8"))
        self.assertIn("등록되지 않은", err["error"])

    def test_arbitrary_port_and_ssrf_blocked(self):
        from 서버.game_gateway import validate_upstream_port, resolve_route

        # 1. Built-in game cannot be pointed to arbitrary port (e.g. 3100 vote port or 22 ssh)
        with self.assertRaises(RuntimeErrorResponse) as ctx:
            validate_upstream_port("pico", 3100, self.registry)
        self.assertEqual(ctx.exception.status, 403)

        # 2. Installed module cannot use port outside 8100..8900 or mismatched from leased registry port
        leased_port = self.registry.get("http-only-srv").port
        self.assertEqual(validate_upstream_port("http-only-srv", leased_port, self.registry), leased_port)
        for bad_port in (22, 80, 3000, 3100, 8000, leased_port + 1, 9999):
            with self.assertRaises(RuntimeErrorResponse):
                validate_upstream_port("http-only-srv", bad_port, self.registry)

        # 3. URL/Host/Port injection in route path is rejected with 400
        for ssr_path in (
            "/play/127.0.0.1:3100/api",
            "/play/localhost:8080/admin",
            "/play/pico@127.0.0.1/dashboard",
            "/play/pico/http://169.254.169.254/latest",
            "/play/pico//evil.com/path",
            "/play/pico/@evil.com",
        ):
            with self.assertRaises(RuntimeErrorResponse) as rctx:
                resolve_route(ssr_path, self.registry)
            self.assertEqual(rctx.exception.status, 400, ssr_path)

    def test_invalid_signature_module_and_forged_ticket_rejected(self):
        from 서버.game_runtime import proxy_ticket, verify_proxy_ticket

        # 1. Tampered server module is rejected by registry and never routable at gateway
        bad_dir = self.installed_dir / "tampered-srv"
        bad_dir.mkdir()
        (bad_dir / "server.js").write_text("console.log('pwn');", encoding="utf-8")
        bad_manifest = dict(self.registry.get("http-only-srv").manifest, id="tampered-srv")
        (bad_dir / "manifest.json").write_text(json.dumps(bad_manifest), encoding="utf-8")
        # Copy signature from another module -> digest & id mismatch
        (bad_dir / "package.sig").write_text((self.srv_dir / "package.sig").read_text(encoding="utf-8"), encoding="utf-8")

        reg2 = GameRegistry(
            ROOT, installed_modules_dir=self.installed_dir, load_builtins=True,
            trusted_keys=self.trusted_keys,
        )
        self.assertIsNone(reg2.get("tampered-srv"))
        self.assertNotIn("tampered-srv", reg2)

        # 2. Gateway proxy ticket verification rejects forged, expired, wrong-game, wrong-instance tickets
        scope = {"teacher_id": "t1", "class_id": "c1"}
        valid_tok = proxy_ticket("phase3-secret", "http-only-srv", "inst-1", scope, "student", "GET", "/play")
        payload = verify_proxy_ticket("phase3-secret", valid_tok, game_id="http-only-srv", instance="inst-1", scope=scope)
        self.assertIsNotNone(payload)
        self.assertEqual(payload["role"], "student")

        # Expired ticket
        expired_tok = proxy_ticket("phase3-secret", "http-only-srv", "inst-1", scope, "student", "GET", "/play", expires=1)
        with self.assertRaises(RuntimeErrorResponse):
            verify_proxy_ticket("phase3-secret", expired_tok, game_id="http-only-srv")
        # Forged signature
        with self.assertRaises(RuntimeErrorResponse):
            verify_proxy_ticket("phase3-secret", valid_tok + "0", game_id="http-only-srv")
        # Wrong game / instance / scope
        with self.assertRaises(RuntimeErrorResponse):
            verify_proxy_ticket("phase3-secret", valid_tok, game_id="pico")
        with self.assertRaises(RuntimeErrorResponse):
            verify_proxy_ticket("phase3-secret", valid_tok, instance="inst-2")
        with self.assertRaises(RuntimeErrorResponse):
            verify_proxy_ticket("phase3-secret", valid_tok, scope={"teacher_id": "t1", "class_id": "c2"})

    def test_expired_session_cookie_rejected_at_gateway(self):
        from 서버 import game_access
        from test_classroom_server import Handler, server

        scope = {"teacher_id": "t1", "class_id": "class-A"}
        self.runtime.states["quiz-static"]["scope"] = scope

        # Create handler with an expired student session cookie (expires=1)
        h = Handler("/play/quiz-static/index.html", None, None, "GET", "192.168.1.50", None, None)
        expired_cookie = server.session_token("student", 1)
        h.headers["Cookie"] = f"classroom_student={expired_cookie}"

        with self.assertRaises(RuntimeErrorResponse) as ctx:
            game_access.authorize(h, self.runtime, "quiz-static")
        self.assertEqual(ctx.exception.status, 403)
        self.assertIn("만료", str(ctx.exception))

    def test_student_blocked_from_teacher_only_paths(self):
        from 서버 import game_gateway
        from test_classroom_server import Handler

        # 1. Static module teacher & studio paths blocked for student
        for t_path in ("/play/quiz-static/teacher.html", "/play/quiz-static/studio.html"):
            h = Handler(t_path, None, "student", "GET", "127.0.0.1", None, None)
            self.assertTrue(game_gateway.relay(h, self.runtime, lambda k: "student"))
            self.assertEqual(h.status, 403, t_path)

        # Teacher is allowed
        h_t = Handler("/play/quiz-static/teacher.html", None, "teacher", "GET", "127.0.0.1", None, None)
        self.assertTrue(game_gateway.relay(h_t, self.runtime, lambda k: "teacher"))
        self.assertEqual(h_t.status, 200)

        # 2. Server module custom teacher/studio endpoints and built-in teacher paths blocked for student
        for mod_key, blocked_subpath in (
            ("http-only-srv", "/admin/panel"),
            ("http-only-srv", "/maker"),
            ("pico", "/dashboard"),
            ("pico", "/studio"),
            ("alley8", "/teacher/index.html"),
            ("alley8", "/ws/teacher"),
            ("donut", "/teacher.html"),
        ):
            h_s = Handler(f"/play/{mod_key}{blocked_subpath}", None, "student", "GET", "127.0.0.1", None, None)
            self.assertTrue(game_gateway.relay(h_s, self.runtime, lambda k: "student"))
            self.assertEqual(h_s.status, 403, f"{mod_key}:{blocked_subpath}")

    def test_undeclared_transports_blocked_at_gateway(self):
        from 서버 import game_gateway
        from test_classroom_server import Handler

        # Set fake running process on http-only-srv
        fake_proc = Mock(pid=4321, poll=Mock(return_value=None))
        self.runtime.states["http-only-srv"]["proc"] = fake_proc

        # 1. WebSocket upgrade request to HTTP-only module -> 403
        h_ws = Handler("/play/http-only-srv/play", None, "student", "GET", "127.0.0.1", None, None)
        h_ws.headers["Upgrade"] = "websocket"
        self.assertTrue(game_gateway.relay(h_ws, self.runtime, lambda k: "student"))
        self.assertEqual(h_ws.status, 403)
        self.assertIn("WebSocket", json.loads(h_ws.wfile.getvalue().decode())["error"])

        # 2. SSE Accept request to HTTP-only module -> 403
        h_sse = Handler("/play/http-only-srv/play", None, "student", "GET", "127.0.0.1", None, None)
        h_sse.headers["Accept"] = "text/event-stream"
        self.assertTrue(game_gateway.relay(h_sse, self.runtime, lambda k: "student"))
        self.assertEqual(h_sse.status, 403)
        self.assertIn("SSE", json.loads(h_sse.wfile.getvalue().decode())["error"])

    def test_client_spoofed_headers_stripped_and_overwritten(self):
        from 서버 import game_gateway
        from test_classroom_server import Handler

        fake_proc = Mock(pid=4321, poll=Mock(return_value=None))
        self.runtime.states["http-only-srv"]["proc"] = fake_proc
        self.runtime.states["http-only-srv"]["scope"] = {"teacher_id": "t1", "class_id": "cls-1"}
        self.runtime.states["http-only-srv"]["instance_token"] = "real-inst-tok"

        h = Handler("/play/http-only-srv/play", None, "student", "GET", "127.0.0.1", None, None)
        # Client attempts to spoof teacher role, proxy ticket, internal token, and forwarding headers
        h.headers["X-Classroom-Role"] = "teacher"
        h.headers["X-Classroom-Proxy"] = "forged-ticket"
        h.headers["X-Classroom-Internal-Token"] = "forged-inst-tok"
        h.headers["X-Classroom-Custom"] = "forged-custom"
        h.headers["X-Forwarded-For"] = "127.0.0.1"

        captured_headers = {}

        class FakeResponse:
            status = 200
            def getheader(self, name, default=""):
                return {"Content-Type": "application/json", "Content-Length": "2"}.get(name, default)
            def getheaders(self):
                return [("Content-Type", "application/json"), ("Content-Length", "2")]
            def read(self, *args):
                return b""

        fake_conn = Mock()
        fake_conn.getresponse.return_value = FakeResponse()
        def capture_request(method, path, body=None, headers=None):
            captured_headers.update(headers or {})
        fake_conn.request.side_effect = capture_request

        with patch("http.client.HTTPConnection", return_value=fake_conn):
            self.assertTrue(game_gateway.relay(h, self.runtime, lambda k: "student"))

        self.assertEqual(h.status, 200)
        self.assertEqual(captured_headers.get("X-Classroom-Role"), "student")
        self.assertNotEqual(captured_headers.get("X-Classroom-Proxy"), "forged-ticket")
        self.assertEqual(captured_headers.get("X-Classroom-Internal-Token"), "real-inst-tok")
        self.assertEqual(captured_headers.get("X-Classroom-Scope-Class"), "cls-1")
        self.assertNotIn("X-Classroom-Custom", captured_headers)
        self.assertNotIn("X-Forwarded-For", captured_headers)

    def test_static_metadata_and_source_files_blocked(self):
        from 서버 import game_gateway
        from test_classroom_server import Handler

        for forbidden in (
            "/play/quiz-static/manifest.json",
            "/play/quiz-static/package.sig",
            "/play/quiz-static/secret.py",
            "/play/quiz-static/..%252f..%252fREADME.md",
            "/play/quiz-static/..\\README.md",
        ):
            h = Handler(forbidden, None, "teacher", "GET", "127.0.0.1", None, None)
            self.assertTrue(game_gateway.relay(h, self.runtime, lambda k: "teacher"))
            self.assertIn(h.status, (400, 403, 404), forbidden)

    def test_failures_preserve_running_process_and_saved_data(self):
        from 서버 import game_gateway
        from test_classroom_server import Handler

        # Prepare saved module data file and running process
        mod_data_file = self.data_dir / "scores.json"
        mod_data_file.write_text('{"teamA": 100}', encoding="utf-8")
        fake_proc = Mock(pid=9999, poll=Mock(return_value=None))
        self.runtime.states["http-only-srv"]["proc"] = fake_proc

        # Trigger 403 (student on teacher path), 405 (DELETE method), and 502 (upstream connection error)
        h_403 = Handler("/play/http-only-srv/admin/panel", None, "student", "GET", "127.0.0.1", None, None)
        game_gateway.relay(h_403, self.runtime, lambda k: "student")
        self.assertEqual(h_403.status, 403)

        h_405 = Handler("/play/http-only-srv/play", None, "teacher", "DELETE", "127.0.0.1", None, None)
        game_gateway.relay(h_405, self.runtime, lambda k: "teacher")
        self.assertEqual(h_405.status, 405)

        with patch("http.client.HTTPConnection", side_effect=OSError("Connection refused")):
            h_502 = Handler("/play/http-only-srv/play", None, "teacher", "GET", "127.0.0.1", None, None)
            game_gateway.relay(h_502, self.runtime, lambda k: "teacher")
            self.assertEqual(h_502.status, 502)

        # Verify process was NOT terminated and data file + module dir remain intact
        fake_proc.terminate.assert_not_called()
        fake_proc.kill.assert_not_called()
        self.assertIs(self.runtime.states["http-only-srv"]["proc"], fake_proc)
        self.assertTrue(mod_data_file.exists())
        self.assertEqual(json.loads(mod_data_file.read_text(encoding="utf-8")), {"teamA": 100})
        self.assertTrue((self.srv_dir / "manifest.json").exists())


if __name__ == "__main__":
    unittest.main()
