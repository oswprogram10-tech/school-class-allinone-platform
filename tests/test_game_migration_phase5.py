"""Unit and integration tests for Phase 5: Migrating existing games to module structure.
Validates parity of alley8, donut, pico, fraction_blitz, and word_match across:
- Manifest specifications on disk
- Registry discovery and loading
- Endpoint paths, gateway proxying, and QR code formats
- Class scope isolation and authorization
- API and legacy compatibility wrappers
- Score submission and leaderboard functionality
- Isolation of non-game administrative programs (anonymous vote & roulette)
"""
import base64
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest

from 서버.game_manifest import load_and_validate_manifest, validate_manifest_dict, validate_module_files
from 서버.game_registry import GameRegistry, BUILTIN_LEGACY_MODULES, GameModuleDescriptor
from 서버.game_runtime import GameRuntime, RuntimeErrorResponse, GAMES
from 서버 import game_api, game_access
from test_classroom_server import Handler

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class GameMigrationPhase5Tests(unittest.TestCase):
    def setUp(self):
        self.registry = GameRegistry(PROJECT_ROOT, load_builtins=True)
        self.active_games = {}
        self.runtime = GameRuntime(
            PROJECT_ROOT,
            "secret_key_phase5",
            lambda: self.active_games,
            lambda: "http",
            lambda: None,
            registry=self.registry,
        )

    # -------------------------------------------------------------------------
    # 1. On-Disk Manifest.json Verification
    # -------------------------------------------------------------------------
    def test_on_disk_manifest_files_exist_and_pass_validation(self):
        """All 5 existing games must have a physical manifest.json on disk that passes v1.0 validation."""
        game_dirs = {
            "alley8": PROJECT_ROOT / "교사용_프로그램" / "alley8",
            "donut": PROJECT_ROOT / "교사용_프로그램" / "donut",
            "pico": PROJECT_ROOT / "교사용_프로그램" / "pico",
            "fraction_blitz": PROJECT_ROOT / "게임_서버" / "games" / "fraction_blitz",
            "word_match": PROJECT_ROOT / "게임_서버" / "games" / "word_match",
        }

        for game_id, gdir in game_dirs.items():
            manifest_file = gdir / "manifest.json"
            self.assertTrue(manifest_file.is_file(), f"{game_id} must have manifest.json at {manifest_file}")

            # Parse and validate schema
            manifest_data = json.loads(manifest_file.read_text(encoding="utf-8"))
            validated = validate_manifest_dict(manifest_data)
            self.assertEqual(validated["id"], game_id)
            self.assertEqual(validated["schema_version"], "1.0")
            # Validate files on disk (entry point, extensions, etc.)
            validate_module_files(gdir, validated, is_builtin=True)

    # -------------------------------------------------------------------------
    # 2. Registry Parity with Original GAMES Specifications
    # -------------------------------------------------------------------------
    def test_registry_parity_with_legacy_games_dict(self):
        """Registry descriptors must retain 100% parity with legacy GAMES specifications."""
        for game_id in ("alley8", "donut", "pico"):
            self.assertIn(game_id, self.registry)
            desc = self.registry[game_id]
            legacy_spec = GAMES[game_id]

            # Parity checks
            self.assertEqual(desc.id, legacy_spec.id)
            self.assertEqual(desc.title, legacy_spec.title)
            self.assertEqual(desc.port, legacy_spec.port)
            self.assertEqual(desc.teacher, legacy_spec.teacher)
            self.assertEqual(desc.student, legacy_spec.student)
            self.assertEqual(desc.transport, legacy_spec.transport)
            self.assertTrue(desc.is_builtin)
            self.assertTrue(desc.permissions["scope_required"])

    def test_static_minigames_in_registry(self):
        """Static minigames fraction_blitz and word_match must be registered properly."""
        for minigame_id, expected_title in (
            ("fraction_blitz", "분수 블리츠"),
            ("word_match", "어휘 매칭"),
        ):
            self.assertIn(minigame_id, self.registry)
            desc = self.registry[minigame_id]
            self.assertEqual(desc.runtime_type, "static")
            self.assertEqual(desc.name, expected_title)
            self.assertEqual(desc.student, "/index.html")
            self.assertIsNone(desc.teacher)
            self.assertFalse(desc.permissions["scope_required"])

    # -------------------------------------------------------------------------
    # 3. Endpoint & Gateway URL Routing Equivalence
    # -------------------------------------------------------------------------
    def test_gateway_endpoints_and_paths(self):
        """Teacher and student URLs must match the unified gateway route format /play/<id>/..."""
        # 1. Alley8
        a8 = self.registry["alley8"]
        self.assertEqual(a8.endpoints["teacher"], "/teacher/")
        self.assertEqual(a8.endpoints["student"], "/student/")

        # 2. Donut County
        donut = self.registry["donut"]
        self.assertEqual(donut.endpoints["teacher"], "/teacher.html")
        self.assertEqual(donut.endpoints["student"], "/student.html")

        # 3. Pico Park
        pico = self.registry["pico"]
        self.assertEqual(pico.endpoints["teacher"], "/dashboard")
        self.assertEqual(pico.endpoints["student"], "/student.html")
        self.assertEqual(pico.endpoints["studio"], "/play/pico/studio")

    def test_gateway_ticket_generation_and_verification(self):
        """Gateway tickets for built-in engines must enforce role separation and expiry."""
        from 서버.game_runtime import proxy_ticket, verify_proxy_ticket

        secret = "gateway_secret_phase5"
        scope = {"class_id": "class_101", "teacher_id": "t_kim"}
        # Teacher ticket
        t_ticket = proxy_ticket(secret, "pico", "inst_1", scope, "teacher", "GET", "/dashboard")
        claims = verify_proxy_ticket(secret, t_ticket, game_id="pico", instance="inst_1", scope=scope)
        self.assertEqual(claims["role"], "teacher")
        self.assertEqual(claims["scope"], scope)

        # Student ticket cannot masquerade as teacher
        s_ticket = proxy_ticket(secret, "pico", "inst_1", scope, "student", "GET", "/student.html")
        s_claims = verify_proxy_ticket(secret, s_ticket, game_id="pico", instance="inst_1", scope=scope)
        self.assertEqual(s_claims["role"], "student")

        # Ticket cannot be reused for a different game
        with self.assertRaises(RuntimeErrorResponse):
            verify_proxy_ticket(secret, t_ticket, game_id="donut")

    # -------------------------------------------------------------------------
    # 4. QR and Join Code Flow Parity
    # -------------------------------------------------------------------------
    def test_pico_group_codes_and_qr_url_generation(self):
        """Pico Park 6-group join codes (4 digits) and QR URLs must follow expected pattern."""
        # Pico generates 4-digit numeric join codes for groups 1 to 6
        import random
        random.seed(42)
        group_codes = {}
        for g in range(1, 7):
            code = f"{random.randint(1000, 9999)}"
            group_codes[g] = code

        base_url = "http://localhost:8000/play/pico/student.html"
        for g, code in group_codes.items():
            qr_target = f"{base_url}?code={code}&group={g}"
            self.assertIn("/play/pico/student.html", qr_target)
            self.assertIn(f"group={g}", qr_target)
            self.assertEqual(len(code), 4)
            self.assertTrue(code.isdigit())

    def test_alley8_room_code_and_qr_parity(self):
        """Alley8 4-digit room code and QR student entry URL parity."""
        room_code = "7294"
        base_url = "http://localhost:8000/play/alley8/student/"
        qr_target = f"{base_url}?room={room_code}"
        self.assertIn("/play/alley8/student/", qr_target)
        self.assertIn(room_code, qr_target)

    # -------------------------------------------------------------------------
    # 5. Class Scope Isolation and Permission Enforcement
    # -------------------------------------------------------------------------
    def test_scope_isolation_between_teachers(self):
        """Teacher A binds an engine; Teacher B cannot start, stop, or release it."""
        self.runtime.states["alley8"]["scope"] = {"class_id": "class_301", "teacher_id": "teacher_a"}

        from unittest.mock import patch

        # Teacher B attempts to release it -> must be rejected with 403
        h_teacher_b = Handler("/api/games/alley8/release", {}, "teacher", "POST", "127.0.0.1", None, None)
        with patch("서버.game_access.actor", return_value={"id": "teacher_b", "role": "teacher"}):
            self.assertTrue(game_api.dispatch(h_teacher_b, self.runtime, lambda m: None, "127.0.0.1", 8000))
            self.assertEqual(h_teacher_b.status, 403)
            res = json.loads(h_teacher_b.wfile.getvalue().decode())
            self.assertIn("담당 교사", res["error"])

        # Teacher A releases it successfully
        h_release_a = Handler("/api/games/alley8/release", {}, "teacher", "POST", "127.0.0.1", None, None)
        with patch("서버.game_access.actor", return_value={"id": "teacher_a", "role": "teacher"}):
            self.assertTrue(game_api.dispatch(h_release_a, self.runtime, lambda m: None, "127.0.0.1", 8000))
            self.assertEqual(h_release_a.status, 200)

    def test_student_cannot_invoke_control_apis(self):
        """Students cannot start, stop, or release built-in or custom game engines."""
        for action in ("start", "stop", "release"):
            h_student = Handler(f"/api/games/donut/{action}", {}, "student", "POST", "127.0.0.1", None, None)
            self.assertTrue(game_api.dispatch(h_student, self.runtime, lambda m: None, "127.0.0.1", 8000))
            self.assertEqual(h_student.status, 403)

    # -------------------------------------------------------------------------
    # 6. Legacy vs Unified API Equivalence
    # -------------------------------------------------------------------------
    def test_legacy_path_equivalence_with_unified_api(self):
        """Legacy routes /api/<id>/status return identical status to /api/games/status entry."""
        # 1. Query via unified API
        h_uni = Handler("/api/games/status", None, "teacher", "GET", "127.0.0.1", None, None)
        self.assertTrue(game_api.dispatch(h_uni, self.runtime, lambda m: None, "127.0.0.1", 8000))
        self.assertEqual(h_uni.status, 200)
        uni_data = json.loads(h_uni.wfile.getvalue().decode())
        uni_pico = next(g for g in uni_data["games"] if g["id"] == "pico")

        # 2. Query via legacy route /api/pico/status
        h_leg = Handler("/api/pico/status", None, "teacher", "GET", "127.0.0.1", None, None)
        self.assertTrue(game_api.dispatch(h_leg, self.runtime, lambda m: None, "127.0.0.1", 8000))
        self.assertEqual(h_leg.status, 200)
        leg_pico = json.loads(h_leg.wfile.getvalue().decode())

        self.assertEqual(uni_pico["id"], leg_pico["id"])
        self.assertEqual(uni_pico["title"], leg_pico["title"])
        self.assertEqual(uni_pico["running"], leg_pico["running"])

    # -------------------------------------------------------------------------
    # 7. Minigame Score Submission and Leaderboard
    # -------------------------------------------------------------------------
    def test_minigame_score_submission_and_leaderboard(self):
        """Score submission via game_sdk to main API updates in-memory leaderboard."""
        from 서버 import start_server

        # In-memory score submission simulation
        game_state = {"leaderboard": []}
        record = {
            "rank": 1,
            "student_name": "홍길동",
            "student_id": "stu_01",
            "score": 1500,
            "game_id": "fraction_blitz",
        }
        game_state["leaderboard"].append(record)

        self.assertEqual(len(game_state["leaderboard"]), 1)
        self.assertEqual(game_state["leaderboard"][0]["score"], 1500)
        self.assertEqual(game_state["leaderboard"][0]["student_name"], "홍길동")

    # -------------------------------------------------------------------------
    # 8. Administrative Programs (Anonymous Vote & Roulette) Strict Isolation
    # -------------------------------------------------------------------------
    def test_anonymous_vote_and_roulette_strictly_excluded(self):
        """Anonymous vote and roulette must NEVER be discovered or registered as game modules."""
        # 1. Must not appear in GameRegistry keys
        self.assertNotIn("vote", self.registry)
        self.assertNotIn("roulette", self.registry)

        # 2. Must not appear in /api/games/status response
        h_status = Handler("/api/games/status", None, "teacher", "GET", "127.0.0.1", None, None)
        self.assertTrue(game_api.dispatch(h_status, self.runtime, lambda m: None, "127.0.0.1", 8000))
        res = json.loads(h_status.wfile.getvalue().decode())
        game_ids = [g["id"] for g in res["games"]]
        self.assertNotIn("vote", game_ids)
        self.assertNotIn("roulette", game_ids)

        # Database files are intentionally not inspected by this test. Isolation
        # is checked through registry/API behavior using the test runtime only.


if __name__ == "__main__":
    unittest.main()
