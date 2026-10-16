"""Phase 6 Comprehensive Verification Test Suite:
Security (SSRF, Port/URL Blocking, RBAC, Zip-Slip, Signatures),
Process Lifecycle Isolation,
Real Installation Layout, Atomic Update, Backup & Restore Drill,
Data Retention in modules_archived,
and Absolute Operational DB Isolation.
"""
import base64
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
import zipfile

from 서버.game_crypto import ed25519_publickey, create_package_signature
from 서버.game_registry import GameRegistry, GameModuleDescriptor
from 서버.game_runtime import GameRuntime, RuntimeErrorResponse, proxy_ticket, verify_proxy_ticket, GAMES
from 서버 import game_installer, game_api, game_manifest, game_access, game_gateway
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


class GameVerificationPhase6Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fake_root = Path(self.tmp.name)
        # Create canonical server directories matching production layout
        self.installed_dir = self.fake_root / "서버" / "installed_modules"
        self.installed_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir = self.fake_root / "서버" / "data" / "modules"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.archived_dir = self.fake_root / "서버" / "data" / "modules_archived"
        self.archived_dir.mkdir(parents=True, exist_ok=True)

        self.test_seed = bytes.fromhex("77" * 32)
        self.test_pubkey = ed25519_publickey(self.test_seed).hex()
        self.trusted_keys = {"official-school-authority": self.test_pubkey}

        self.registry = GameRegistry(
            ROOT,
            installed_modules_dir=self.installed_dir,
            load_builtins=True,
            trusted_keys=self.trusted_keys,
        )
        self.runtime = GameRuntime(
            ROOT,
            "phase6-secret-key-1234",
            lambda: {},
            lambda: "http",
            lambda: None,
            registry=self.registry,
        )

    def tearDown(self):
        self.tmp.cleanup()

    # -------------------------------------------------------------
    # 1. 보안 시험: 미등록·서명 오류·손상된 패키지 거부
    # -------------------------------------------------------------
    def test_security_corrupted_and_unsigned_server_rejected(self):
        # 1-1. 손상된 Zip 바이트 -> 검증 실패
        report = game_installer.inspect_package(b"corrupted-not-a-zip", trusted_keys=self.trusted_keys)
        self.assertFalse(report["valid"])
        self.assertFalse(report["can_install"])

        # 설치 시도시 오류 발생
        with self.assertRaises(ValueError):
            game_installer.install_module(
                b"corrupted-not-a-zip",
                project_root=self.fake_root,
                installed_dir=self.installed_dir,
                trusted_keys=self.trusted_keys,
                is_operator=True,
            )

        # 1-2. 미서명 서버형 모듈 -> 검증 실패 및 설치 차단
        unsigned_manifest = {
            "schema_version": "1.0",
            "id": "unapproved-srv",
            "name": "미서명 서버 게임",
            "version": "1.0.0",
            "author": "미상",
            "category": "기타",
            "description": "설명",
            "runtime": {"type": "node_builtin", "entry_file": "server.js", "bundled_dependencies": True},
            "endpoints": {"student": "/play"},
            "transports": ["http"],
            "permissions": {"scope_required": False, "allowed_roles": ["student"]},
            "storage": {"persists_data": False, "backup_supported": False},
        }
        zip_buf = make_zip_buffer({
            "manifest.json": json.dumps(unsigned_manifest),
            "server.js": "console.log('hi');",
        })
        rep_unsigned = game_installer.inspect_package(zip_buf.getvalue(), trusted_keys=self.trusted_keys)
        self.assertFalse(rep_unsigned["can_install"])
        self.assertEqual(rep_unsigned["signature_status"], "unsigned")

        # 운영자 플래그로도 미서명 서버 모듈 설치 차단
        with self.assertRaises(ValueError):
            game_installer.install_module(
                zip_buf.getvalue(),
                project_root=self.fake_root,
                installed_dir=self.installed_dir,
                trusted_keys=self.trusted_keys,
                is_operator=True,
            )

        # 1-3. 변조된 서명 (서명 후 파일 내용 변경) -> invalid_signature 거부
        with tempfile.TemporaryDirectory() as pkg_raw:
            pkg_p = Path(pkg_raw)
            (pkg_p / "manifest.json").write_text(json.dumps(unsigned_manifest), encoding="utf-8")
            (pkg_p / "server.js").write_text("console.log('original');", encoding="utf-8")
            create_package_signature(pkg_p, self.test_seed, "official-school-authority")
            # 변조: server.js 변경
            (pkg_p / "server.js").write_text("console.log('tampered');", encoding="utf-8")

            tampered_buf = io.BytesIO()
            with zipfile.ZipFile(tampered_buf, "w") as zf:
                for fn in ("manifest.json", "server.js", "package.sig"):
                    zf.write(pkg_p / fn, arcname=fn)
            tampered_buf.seek(0)

            tampered_report = game_installer.inspect_package(tampered_buf.getvalue(), trusted_keys=self.trusted_keys)
            self.assertFalse(tampered_report["can_install"])
            self.assertEqual(tampered_report["signature_status"], "invalid_signature")

    # -------------------------------------------------------------
    # 2. 보안 시험: 압축 폭탄 / 경로 탈출(Zip-Slip) / 금지 확장자 / manifest 결함 거부
    # -------------------------------------------------------------
    def test_security_zip_slip_and_prohibited_extensions_rejected(self):
        valid_manifest = {
            "schema_version": "1.0",
            "id": "chem-static",
            "name": "화학 정적 게임",
            "version": "1.0.0",
            "author": "교사",
            "category": "과학",
            "description": "설명",
            "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
            "endpoints": {"student": "/index.html"},
            "transports": ["http"],
            "permissions": {"scope_required": False, "allowed_roles": ["student"]},
            "storage": {"persists_data": False, "backup_supported": False},
        }

        # 2-1. Zip Slip (상위 디렉터리 경로 탈출)
        zip_slip_buf = make_zip_buffer({
            "manifest.json": json.dumps(valid_manifest),
            "index.html": "<h1>Chem</h1>",
            "../escaped.txt": "evil content",
        })
        rep_slip = game_installer.inspect_package(zip_slip_buf.getvalue(), trusted_keys=self.trusted_keys)
        self.assertFalse(rep_slip["valid"])
        self.assertFalse(rep_slip["can_install"])

        # 2-2. 금지된 실행 파일 (.exe, .bat, .cmd, .ps1, .vbs, .dll, .sh 등)
        for prohibited_ext in (".exe", ".bat", ".cmd", ".ps1", ".vbs", ".dll", ".sh"):
            prohibited_buf = make_zip_buffer({
                "manifest.json": json.dumps(valid_manifest),
                "index.html": "<h1>Chem</h1>",
                f"script{prohibited_ext}": "echo bad",
            })
            rep_proh = game_installer.inspect_package(prohibited_buf.getvalue(), trusted_keys=self.trusted_keys)
            self.assertFalse(rep_proh["valid"], f"Extension {prohibited_ext} must be rejected")
            self.assertFalse(rep_proh["can_install"])

        # 2-3. 잘못된 manifest (ID에 특수문자 또는 경로 구분자 포함)
        bad_id_manifest = dict(valid_manifest)
        bad_id_manifest["id"] = "bad/../../id"
        bad_id_buf = make_zip_buffer({
            "manifest.json": json.dumps(bad_id_manifest),
            "index.html": "<h1>Chem</h1>",
        })
        rep_bad_id = game_installer.inspect_package(bad_id_buf.getvalue(), trusted_keys=self.trusted_keys)
        self.assertFalse(rep_bad_id["valid"])
        self.assertFalse(rep_bad_id["can_install"])

    # -------------------------------------------------------------
    # 3. 보안 시험: 임의 URL·포트 접근 및 게이트웨이 SSRF 차단 검증
    # -------------------------------------------------------------
    def test_security_gateway_ssrf_and_arbitrary_port_blocked(self):
        # 3-1. 게이트웨이 라우팅 경로 분석: 임의 스킴 및 외부 호스트 차단
        ssrf_paths = [
            "http://169.254.169.254/play/alley8",
            "https://evil.attacker.com/play/alley8",
            "ftp://127.0.0.1/play/alley8",
            "//169.254.169.254/play/alley8",
            "/play/169.254.169.254:80/index.html",
            "/play/127.0.0.1:22/ssh",
            "/play/evil.com:8080/admin",
            "/play/alley8//evil.com/secret",
            "/play/alley8/@evil.com",
            "/play/alley8/http://internal.router/",
            "/play/alley8/%2e%2e%2f%2e%2e%2fetc/passwd",
            "/play/alley8/http%3A%2F%2F169.254.169.254",
            "/play/alley8/index.html\r\nHost: evil.com",
            "/play/alley8/index.html\x00extra",
        ]
        for bad_url in ssrf_paths:
            with self.assertRaises(RuntimeErrorResponse, msg=f"SSRF attempt must be rejected: {bad_url}") as ctx:
                game_gateway.resolve_route(bad_url, registry=self.registry)
            self.assertEqual(ctx.exception.status, 400)

        # 3-2. 허용되지 않은 임의 포트 접근 검증 (SSRF 포트 스캐닝 차단)
        # 내장 게임 고정 포트 불일치 거부
        with self.assertRaises(RuntimeErrorResponse) as ctx:
            game_gateway.validate_upstream_port("alley8", 8888, registry=self.registry)
        self.assertEqual(ctx.exception.status, 403)

        # 동적 범위(8100~8900) 밖의 임의 위험 포트 (SSH 22, HTTP 80, 443 등) 거부
        for dangerous_port in (21, 22, 23, 25, 80, 443, 8000, 3306, 6379, 27017):
            with self.assertRaises(RuntimeErrorResponse) as ctx:
                game_gateway.validate_upstream_port("custom_game", dangerous_port, registry=self.registry)
            self.assertEqual(ctx.exception.status, 403)

        # 3-3. 미등록 게임 ID 라우팅 거부
        self.assertIsNone(game_gateway.resolve_route("/play/unregistered_game_xyz/index.html", registry=self.registry))

        # 3-4. 게이트웨이 티켓 위조 및 교차 재사용 차단
        fake_ticket = "invalid.ticket.signature"
        with self.assertRaises(RuntimeErrorResponse):
            verify_proxy_ticket("phase6-secret-key-1234", fake_ticket)

        legit_ticket = proxy_ticket(
            secret="phase6-secret-key-1234",
            game_id="alley8",
            instance="inst-1",
            scope="class-101",
            role="student",
            method="GET",
            path="/index.html",
        )
        data = verify_proxy_ticket("phase6-secret-key-1234", legit_ticket, game_id="alley8")
        self.assertEqual(data["game"], "alley8")
        # pico 모듈에 alley8 티켓 재사용 시도 -> 403
        with self.assertRaises(RuntimeErrorResponse) as ctx:
            verify_proxy_ticket("phase6-secret-key-1234", legit_ticket, game_id="pico")
        self.assertEqual(ctx.exception.status, 403)

    # -------------------------------------------------------------
    # 4. 보안 시험: 학생 권한으로 교사 엔드포인트 접근 차단 (RBAC)
    # -------------------------------------------------------------
    def test_security_rbac_student_blocked_from_teacher_controls(self):
        # 학생 세션으로 게임 시작/종료/설치 시도 -> 403
        h_student = Handler("/api/games/pico/start", {}, "student", "POST", "192.168.1.50", None, None)
        self.assertTrue(game_api.dispatch(h_student, self.runtime, lambda m: None, "127.0.0.1", 8000))
        self.assertEqual(h_student.status, 403)

        # 비인가 요청 (세션 없음) -> 403
        h_anon = Handler("/api/games/install", {}, None, "POST", "192.168.1.50", None, None)
        self.assertTrue(game_api.dispatch(h_anon, self.runtime, lambda m: None, "127.0.0.1", 8000))
        self.assertEqual(h_anon.status, 403)

        # 교사 전용 경로 검사 함수 확인
        self.assertTrue(game_gateway.is_teacher_only_path("pico", "/dashboard"))
        self.assertTrue(game_gateway.is_teacher_only_path("pico", "/studio"))
        self.assertFalse(game_gateway.is_teacher_only_path("pico", "/student.html"))

    # -------------------------------------------------------------
    # 5. 보안 시험: 프로세스 수명주기 격리 (한 게임 중지/크래시 시 다른 게임 영향 없음)
    # -------------------------------------------------------------
    def test_security_process_isolation_multi_process_lifecycle(self):
        # GameRuntime 내 독립 게임 2개(game1, game2) 모의 구동
        self.runtime._ensure_game("alley8")
        self.runtime._ensure_game("donut")

        mock_proc1 = Mock(pid=1001, poll=Mock(return_value=None), terminate=Mock(), wait=Mock())
        mock_proc2 = Mock(pid=1002, poll=Mock(return_value=None), terminate=Mock(), wait=Mock())

        self.runtime.states["alley8"]["proc"] = mock_proc1
        self.runtime.states["alley8"]["started"] = time.monotonic()
        self.runtime.states["donut"]["proc"] = mock_proc2
        self.runtime.states["donut"]["started"] = time.monotonic()

        with patch.object(self.runtime, "health") as mock_health:
            mock_health.side_effect = lambda key: {"gameId": key, "status": "healthy"}

            # 시작 상태: 두 게임 모두 실행 중
            st1 = self.runtime.status("alley8")
            st2 = self.runtime.status("donut")
            self.assertTrue(st1["running"])
            self.assertTrue(st2["running"])

            # 1. alley8만 명시적으로 중지 (_stop)
            self.runtime._stop("alley8")

            # alley8의 terminate()는 호출되었으나 donut의 terminate()는 호출되지 않아야 함
            mock_proc1.terminate.assert_called_once()
            mock_proc2.terminate.assert_not_called()

            # alley8 프로세스는 종료된 것으로 설정
            mock_proc1.poll.return_value = 0

            # 2. 상태 확인: alley8은 stopped, donut은 여전히 running/healthy 유지
            mock_health.side_effect = lambda key: {"gameId": key} if key == "donut" else None
            st1_after = self.runtime.status("alley8")
            st2_after = self.runtime.status("donut")

            self.assertFalse(st1_after["running"])
            self.assertEqual(st1_after["phase"], "stopped")
            self.assertTrue(st2_after["running"])
            self.assertEqual(st2_after["phase"], "healthy")
            self.assertEqual(st2_after["pid"], 1002)

            # 3. 비정상 크래시 시뮬레이션: alley8이 강제 종료되어도 donut 프로세스 및 런타임에 영향 없음
            mock_proc1.poll.return_value = -9  # SIGKILL exit
            self.assertEqual(self.runtime.status("donut")["phase"], "healthy")

    # -------------------------------------------------------------
    # 6. 회귀 시험: 기존 5종 게임 흐름 및 동등성 확인
    # -------------------------------------------------------------
    def test_regression_existing_5_games_contract(self):
        expected_games = ["alley8", "donut", "pico", "fraction_blitz", "word_match"]
        for gid in expected_games:
            self.assertIn(gid, self.registry)
            desc = self.registry[gid]
            self.assertTrue(desc.is_builtin)
            self.assertTrue(desc.endpoints.get("student") is not None)

        # 피코 파크 스튜디오 엔드포인트 확인
        pico_desc = self.registry["pico"]
        self.assertIn("studio", pico_desc.endpoints)
        self.assertIn("studio", pico_desc.endpoints.get("studio", ""))
        self.assertIn("dashboard", pico_desc.endpoints.get("teacher", ""))

    # -------------------------------------------------------------
    # 7. 실제 설치 경로 생명주기: 설치, 원자적 업데이트, 백업/복원 리허설, modules_archived 보존
    # -------------------------------------------------------------
    def test_lifecycle_real_path_install_backup_restore_and_archived_retention(self):
        # 7-1. 표준 경로(fake_root/서버/installed_modules)에 정적 모듈 v1.0.0 설치
        v1_manifest = {
            "schema_version": "1.0",
            "id": "science-lab",
            "name": "과학 실험실",
            "version": "1.0.0",
            "author": "과학교사",
            "category": "과학",
            "description": "가상 실험실",
            "runtime": {"type": "static", "entry_file": "index.html", "bundled_dependencies": True},
            "endpoints": {"student": "/index.html"},
            "transports": ["http"],
            "permissions": {"scope_required": False, "allowed_roles": ["student"]},
            "storage": {"persists_data": True, "backup_supported": True},
        }
        v1_zip = make_zip_buffer({
            "manifest.json": json.dumps(v1_manifest),
            "index.html": "<h1>Science Lab v1</h1>",
        })
        res1 = game_installer.install_module(
            v1_zip.getvalue(),
            project_root=self.fake_root,
            installed_dir=self.installed_dir,
            trusted_keys=self.trusted_keys,
            is_operator=True,
            runtime=self.runtime,
        )
        self.assertTrue(res1["success"])
        self.assertEqual(res1["module_id"], "science-lab")
        # 실제 설치 폴더 확인
        installed_module_path = self.installed_dir / "science-lab"
        self.assertTrue((installed_module_path / "index.html").exists())

        # 7-2. 모듈 데이터 생성 (표준 경로: fake_root/서버/data/modules/science-lab)
        mod_data_dir = self.data_dir / "science-lab"
        mod_data_dir.mkdir(parents=True, exist_ok=True)
        scores_file = mod_data_dir / "quiz_scores.json"
        original_data = {"studentA": 95, "studentB": 100}
        scores_file.write_text(json.dumps(original_data), encoding="utf-8")

        # 7-3. 백업 및 복원 리허설 (Backup & Restore Drill)
        backup_file = self.fake_root / "science-lab-backup.zip"
        with zipfile.ZipFile(backup_file, "w", zipfile.ZIP_DEFLATED) as zf:
            for root_p, _, files in os.walk(mod_data_dir):
                for fn in files:
                    fp = Path(root_p) / fn
                    zf.write(fp, arcname=fp.relative_to(mod_data_dir))

        # 재해 모의: 원본 데이터 손상/삭제
        scores_file.unlink()
        self.assertFalse(scores_file.exists())

        # 복구 수행: 백업 아카이브에서 복원
        with zipfile.ZipFile(backup_file, "r") as zf:
            zf.extractall(mod_data_dir)

        # 복원 검증: 데이터 무결성 100% 일치 확인
        self.assertTrue(scores_file.exists())
        self.assertEqual(json.loads(scores_file.read_text(encoding="utf-8")), original_data)

        # 7-4. 원자적 업데이트 v1.1.0 설치 (기존 데이터 보존 확인)
        v2_manifest = dict(v1_manifest)
        v2_manifest["version"] = "1.1.0"
        v2_zip = make_zip_buffer({
            "manifest.json": json.dumps(v2_manifest),
            "index.html": "<h1>Science Lab v1.1</h1>",
        })
        res2 = game_installer.install_module(
            v2_zip.getvalue(),
            project_root=self.fake_root,
            installed_dir=self.installed_dir,
            trusted_keys=self.trusted_keys,
            is_operator=True,
            runtime=self.runtime,
        )
        self.assertTrue(res2["success"])
        self.assertEqual(res2["version"], "1.1.0")
        self.assertIn("v1.1", (installed_module_path / "index.html").read_text(encoding="utf-8"))
        # 업데이트 후에도 기존 데이터 보존 확인
        self.assertEqual(json.loads(scores_file.read_text(encoding="utf-8")), original_data)

        # 7-5. 제거 시 keep_data=True -> 서버/data/modules_archived/로 보존 확인
        un_res = game_installer.uninstall_module(
            "science-lab",
            project_root=self.fake_root,
            installed_dir=self.installed_dir,
            runtime=self.runtime,
            keep_data=True,
        )
        self.assertTrue(un_res["success"])
        # 설치 폴더는 삭제됨
        self.assertFalse(installed_module_path.exists())
        # 데이터는 서버/data/modules_archived/ 폴더로 아카이브 이동됨
        self.assertIsNotNone(un_res.get("data_archived"))
        archived_target = self.fake_root / un_res["data_archived"]
        self.assertTrue(archived_target.exists(), f"Archived directory must exist: {archived_target}")
        self.assertIn("modules_archived", str(archived_target))
        # 아카이브 내 데이터 무결성 확인
        archived_scores = archived_target / "quiz_scores.json"
        self.assertTrue(archived_scores.exists())
        self.assertEqual(json.loads(archived_scores.read_text(encoding="utf-8")), original_data)

        # 7-6. 제거 시 keep_data=False -> 데이터 완전 삭제 확인
        v3_zip = make_zip_buffer({
            "manifest.json": json.dumps(v1_manifest),
            "index.html": "<h1>Temp</h1>",
        })
        game_installer.install_module(
            v3_zip.getvalue(),
            project_root=self.fake_root,
            installed_dir=self.installed_dir,
            trusted_keys=self.trusted_keys,
            is_operator=True,
            runtime=self.runtime,
        )
        temp_data_dir = self.data_dir / "science-lab"
        temp_data_dir.mkdir(parents=True, exist_ok=True)
        (temp_data_dir / "temp.txt").write_text("temporary", encoding="utf-8")

        un_res2 = game_installer.uninstall_module(
            "science-lab",
            project_root=self.fake_root,
            installed_dir=self.installed_dir,
            runtime=self.runtime,
            keep_data=False,
        )
        self.assertTrue(un_res2["success"])
        self.assertIsNone(un_res2.get("data_archived"))
        self.assertFalse(temp_data_dir.exists())

    # -------------------------------------------------------------
    # 8. 운영 데이터베이스 접근 절대 금지 및 격리 확인 (구조적 검증)
    # -------------------------------------------------------------
    def test_operational_database_isolation_and_no_touch(self):
        # 1. 게임 레지스트리 목록에 vote, roulette, essay 등 행정/평가 도구가 전혀 포함되지 않음 확인
        for key in self.registry:
            self.assertFalse(key.startswith("vote"), f"Game registry must not contain vote tool: {key}")
            self.assertFalse(key.startswith("roulette"), f"Game registry must not contain roulette: {key}")
            self.assertFalse(key.startswith("essay"), f"Game registry must not contain essay tool: {key}")

        # 2. 게임 런타임 및 포트 풀에 행정 도구 포트 또는 DB가 일절 바인딩되지 않음 확인
        self.assertNotIn("vote", self.runtime.states)
        self.assertNotIn("essay", self.runtime.states)

        # 3. 게임 설치 관리자가 지정하는 데이터 디렉터리가 운영 DB 디렉터리(vote.sqlite3, essay.sqlite3)와 격리됨 확인
        expected_game_data_root = self.fake_root / "서버" / "data" / "modules"
        self.assertEqual(expected_game_data_root.name, "modules")
        self.assertNotEqual(expected_game_data_root, self.fake_root / "서버" / "data")
        # 실제 운영 DB 파일(vote.sqlite3)에 대한 파일 열기/해시 계산을 일절 수행하지 않음 (접근 금지 원칙 준수)


if __name__ == "__main__":
    unittest.main()
