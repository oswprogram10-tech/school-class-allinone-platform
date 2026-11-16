"""Uploaded game malware scanning (GAME-M): ClamAV, YARA-X, GuardDog, retire.js.

Everything here is synthetic. The only "malicious" content is the public EICAR
marker substring and miner keywords inside harmless text, built at run time.
Tools that are not installed are replaced with fakes; the real YARA-X library is
used when it is installed (otherwise those tests are skipped with a reason).
"""
import base64
import io
import json
import os
import sys
import tempfile
import time
import unittest
import uuid
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from cloud import game_scanning, installer_security
from cloud.identity import IdentityError

try:
    import yara_x  # noqa: F401
    YARA_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on the machine
    YARA_AVAILABLE = False
YARA_REASON = "yara-x is not installed (pip install -r cloud/requirements.txt)"

CLOUD = SimpleNamespace(mode="cloud")
EMULATOR = SimpleNamespace(mode="emulator")
# The EICAR marker substring is enough for our YARA rule; the full 68-byte test
# file is only assembled inside the container test, never written on a dev PC.
EICAR_MARK = "EICAR-STANDARD-" + "ANTIVIRUS-TEST-FILE"


def make_zip(files=None, manifest_id="scan-game", version="1.0.0"):
    manifest = {"schema_version": "1.0", "id": manifest_id, "name": "합성 검사 게임",
                "version": version, "runtime": {"type": "static", "entry_file": "index.html"}}
    content = {"manifest.json": json.dumps(manifest), "index.html": "<!doctype html><h1>ok</h1>"}
    content.update(files or {})
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in content.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def clean_clamav(**extra):
    return {"status": "clean", "version": "ClamAV 1.0", "db_updated_at": "2026-11-16T00:00:00+00:00",
            "findings": [], **extra}


class Completed:
    def __init__(self, returncode=0, stdout=b"", stderr=b""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


class ModeTests(unittest.TestCase):
    def test_cloud_always_enforces_even_when_env_says_off(self):
        for value in ("off", "OFF", "", "enforce", "0", "false"):
            with mock.patch.dict(os.environ, {"THINKGROW_GAME_SCAN_MODE": value}):
                self.assertEqual(game_scanning.scan_mode(CLOUD), "enforce", value)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("THINKGROW_GAME_SCAN_MODE", None)
            self.assertEqual(game_scanning.scan_mode(CLOUD), "enforce")
        with mock.patch.dict(os.environ, {"THINKGROW_GAME_SCAN_MODE": "off"}):
            self.assertEqual(game_scanning.scan_mode(SimpleNamespace(mode="staging")), "enforce")

    def test_emulator_defaults_off_and_can_opt_in(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("THINKGROW_GAME_SCAN_MODE", None)
            self.assertEqual(game_scanning.scan_mode(EMULATOR), "off")
            self.assertEqual(game_scanning.scan_mode(None), "off")
        with mock.patch.dict(os.environ, {"THINKGROW_GAME_SCAN_MODE": "enforce"}):
            self.assertEqual(game_scanning.scan_mode(EMULATOR), "enforce")
        with mock.patch.dict(os.environ, {"THINKGROW_GAME_SCAN_MODE": "whatever"}):
            self.assertEqual(game_scanning.scan_mode(EMULATOR), "off")

    def test_off_mode_runs_no_tool_and_reports_skipped(self):
        data = make_zip()
        with mock.patch.dict(os.environ, {"THINKGROW_GAME_SCAN_MODE": "off"}), \
                mock.patch.object(game_scanning, "_extract", side_effect=AssertionError("must not unpack")):
            report = game_scanning.scan_package(data, stage="upload", settings=EMULATOR)
        self.assertEqual((report["verdict"], report["mode"], report["tools"]), ("skipped", "off", {}))
        self.assertEqual(len(report["package_sha256"]), 64)

    def test_cloud_mode_with_env_off_still_scans_and_fails_closed(self):
        data = make_zip()
        with mock.patch.dict(os.environ, {"THINKGROW_GAME_SCAN_MODE": "off"}), \
                mock.patch.object(installer_security, "_tool", return_value=None):
            report = game_scanning.scan_package(data, stage="upload", settings=CLOUD)
        self.assertEqual(report["mode"], "enforce")
        self.assertEqual(report["verdict"], "unavailable")
        self.assertEqual(report["tools"]["clamav"]["status"], "unavailable")

    def test_unknown_stage_is_rejected(self):
        with self.assertRaises(ValueError):
            game_scanning.scan_package(make_zip(), stage="install", settings=CLOUD)


class ClamAvTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.db = base / "db"
        self.db.mkdir()
        self.daily = self.db / "daily.cld"
        self.daily.write_bytes(b"x")
        self.root = base / "package"
        self.root.mkdir()
        patcher = mock.patch.dict(os.environ, {"THINKGROW_CLAMAV_DATABASE": str(self.db)})
        patcher.start()
        self.addCleanup(patcher.stop)
        tool = mock.patch.object(installer_security, "_tool",
                                 side_effect=lambda name: "/usr/bin/clamscan" if name == "THINKGROW_CLAMSCAN" else None)
        tool.start()
        self.addCleanup(tool.stop)
        self.commands = []

    def run_with(self, returncode=0, output=b"", version_code=0, version_output=b"ClamAV 1.4.3/27000/Mon\n"):
        def fake(command, timeout=120):
            self.commands.append((command, timeout))
            if command[1:] == ["--version"]:
                return Completed(version_code, version_output)
            return Completed(returncode, output)
        with mock.patch.object(installer_security, "_run", side_effect=fake):
            return installer_security.clamscan_directory(self.root)

    def test_exit_zero_is_clean_with_version_and_database_time(self):
        report = self.run_with(0)
        self.assertEqual(report["status"], "clean")
        self.assertEqual(report["version"], "ClamAV 1.4.3/27000/Mon")
        self.assertIsNotNone(report["db_updated_at"])
        self.assertEqual(report["findings"], [])
        command, timeout = self.commands[-1]
        self.assertEqual(timeout, 300)
        self.assertEqual(command[:7], ["/usr/bin/clamscan", "-r", "--no-summary", "--infected",
                                       "--alert-exceeds-max=yes", "--max-filesize=300M",
                                       "--max-scansize=600M"])
        self.assertEqual(command[7], "--database=" + str(self.db))
        self.assertEqual(command[8], str(self.root))

    def test_exit_one_parses_found_lines_with_relative_paths(self):
        prefix = str(self.root)
        output = (f"{prefix}/js/a.js: Win.Test.EICAR_HDB-1 FOUND\n"
                  f"{prefix}/x: y.txt: Sig.With.Colon FOUND\n"
                  "noise line\n").encode()
        report = self.run_with(1, output)
        self.assertEqual(report["status"], "malicious")
        self.assertEqual(report["findings"], [
            {"path": "js/a.js", "signature": "Win.Test.EICAR_HDB-1"},
            {"path": "x: y.txt", "signature": "Sig.With.Colon"}])

    def test_exit_one_without_parsable_line_is_still_malicious(self):
        report = self.run_with(1, b"weird\n")
        self.assertEqual(report["status"], "malicious")
        self.assertEqual(report["findings"][0]["signature"], "unparsed_detection")

    def test_other_exit_codes_are_unavailable_never_clean(self):
        for code in (2, 3, 127, -9):
            self.assertEqual(self.run_with(code)["status"], "unavailable", code)

    def test_version_failure_does_not_change_the_result(self):
        report = self.run_with(0, version_code=2, version_output=b"")
        self.assertEqual((report["status"], report["version"]), ("clean", ""))

    def test_old_database_is_unavailable_and_nothing_is_run(self):
        old = time.time() - 49 * 3600
        os.utime(self.daily, (old, old))
        report = self.run_with(0)
        self.assertEqual(report["status"], "unavailable")
        self.assertEqual(self.commands, [])
        self.assertIsNotNone(report["db_updated_at"])

    def test_database_just_inside_48_hours_is_accepted(self):
        recent = time.time() - 47 * 3600
        os.utime(self.daily, (recent, recent))
        self.assertEqual(self.run_with(0)["status"], "clean")

    def test_missing_daily_database_or_folder_is_unavailable(self):
        self.daily.unlink()
        self.assertEqual(self.run_with(0)["status"], "unavailable")
        with mock.patch.dict(os.environ, {"THINKGROW_CLAMAV_DATABASE": str(self.db / "nope")}):
            self.assertEqual(self.run_with(0)["status"], "unavailable")
        with mock.patch.dict(os.environ, {"THINKGROW_CLAMAV_DATABASE": "relative/db"}):
            self.assertEqual(self.run_with(0)["status"], "unavailable")

    def test_missing_scanner_binary_is_unavailable(self):
        with mock.patch.object(installer_security, "_tool", return_value=None):
            self.assertEqual(self.run_with(0)["status"], "unavailable")

    def test_timeout_and_os_errors_are_unavailable(self):
        import subprocess
        with mock.patch.object(installer_security, "_run",
                               side_effect=subprocess.TimeoutExpired("clamscan", 300)):
            self.assertEqual(installer_security.clamscan_directory(self.root)["status"], "unavailable")
        with mock.patch.object(installer_security, "_run", side_effect=OSError("boom")):
            self.assertEqual(installer_security.clamscan_directory(self.root)["status"], "unavailable")

    def test_semaphore_wait_timeout_is_unavailable_and_slot_is_released_after(self):
        self.assertTrue(installer_security._SCAN_SLOT.acquire(timeout=1))
        try:
            with mock.patch.object(installer_security, "GAME_SCAN_WAIT_SECONDS", 0.05):
                started = time.time()
                report = self.run_with(0)
                self.assertLess(time.time() - started, 5)
            self.assertEqual(report["status"], "unavailable")
            self.assertEqual([c for c, _ in self.commands if "-r" in c], [])
        finally:
            installer_security._SCAN_SLOT.release()
        self.assertEqual(self.run_with(0)["status"], "clean")
        # An exception inside the scan must not leak the slot either.
        with mock.patch.object(installer_security, "_run", side_effect=OSError("boom")):
            installer_security.clamscan_directory(self.root)
        self.assertEqual(self.run_with(0)["status"], "clean")

    def test_database_ready_helper_matches_the_installer_rule(self):
        ready, updated = installer_security._clamav_database_ready(self.db)
        self.assertTrue(ready)
        self.assertTrue(updated.endswith("+00:00"))
        old = time.time() - 49 * 3600
        os.utime(self.daily, (old, old))
        self.assertFalse(installer_security._clamav_database_ready(self.db)[0])
        self.assertEqual(installer_security._clamav_database_ready(self.db / "missing"), (False, None))

    def test_games_and_installers_share_one_clamscan_slot(self):
        """Two clamscan processes (~1.1 GiB each) would exhaust a 2 GiB instance."""
        self.assertFalse(hasattr(installer_security, "_GAME_SCAN_SLOT"))
        # An installer check holding the slot makes a game scan wait, then fail closed.
        self.assertTrue(installer_security._SCAN_SLOT.acquire(timeout=1))
        try:
            with mock.patch.object(installer_security, "GAME_SCAN_WAIT_SECONDS", 0.05):
                report = self.run_with(0)
            self.assertEqual(report["status"], "unavailable")
            self.assertEqual([c for c, _ in self.commands if "-r" in c], [])
        finally:
            installer_security._SCAN_SLOT.release()
        # A game scan holding the slot makes verify_installer report scanner_unavailable.
        ca = Path(self.temp.name) / "ca.pem"
        ca.write_text("x", encoding="utf-8")
        verifier = Path(self.temp.name) / "osslsigncode"
        verifier.write_text("x", encoding="utf-8")

        def tool(name):
            return {"THINKGROW_CLAMSCAN": "/usr/bin/clamscan",
                    "THINKGROW_OSSLSIGNCODE": str(verifier)}.get(name)

        def verify():
            with mock.patch.dict(os.environ, {"THINKGROW_CODE_SIGNING_CA": str(ca)}),                     mock.patch.object(installer_security, "_tool", side_effect=tool),                     mock.patch.object(installer_security, "_run", return_value=Completed(0)):
                return installer_security.verify_installer(b"synthetic", ".exe")

        self.assertEqual(verify(), ("valid_signed", "clean"))
        self.assertTrue(installer_security._SCAN_SLOT.acquire(timeout=1))
        try:
            self.assertEqual(verify(), ("valid_signed", "scanner_unavailable"))
        finally:
            installer_security._SCAN_SLOT.release()
        self.assertEqual(verify(), ("valid_signed", "clean"))


@unittest.skipUnless(YARA_AVAILABLE, YARA_REASON)
class YaraTests(unittest.TestCase):
    def scan(self, files, extra_bytes=None):
        with tempfile.TemporaryDirectory() as raw:
            for name, data in files.items():
                target = Path(raw) / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)
            return game_scanning._scan_yara(raw, sorted(files))

    def rules(self, report):
        return {(f["path"], f["rule"], f["severity"]) for f in report["findings"]}

    def test_clean_files_have_version_and_rule_hash(self):
        report = self.scan({"index.html": "<h1>hi</h1>", "game.js": "let x = 1;"})
        self.assertEqual(report["status"], "clean")
        self.assertEqual(report["findings"], [])
        self.assertRegex(report["version"], r"^\d+\.\d+\.\d+")
        import hashlib
        self.assertEqual(report["rules_sha256"],
                         hashlib.sha256(game_scanning.RULES_PATH.read_bytes()).hexdigest())

    def test_high_rules_block(self):
        for name, data, rule in (
                ("a.txt", f"x {EICAR_MARK} y", "game_eicar_test_string"),
                ("m.js", "new CoinHive.Anonymous('k').start()", "game_browser_miner"),
                ("m2.js", "var u='STRATUM+TCP://pool.example:3333'", "game_browser_miner"),
                ("m3.html", "<script src='https://crypto-loot.example/x.js'></script>", "game_browser_miner"),
                ("m4.js", "cryptonight(); webminepool(); coin-hive.com", "game_browser_miner")):
            report = self.scan({name: data})
            self.assertEqual(report["status"], "blocked", name)
            self.assertIn((name, rule, "high"), self.rules(report))

    def test_low_rules_only_warn(self):
        cases = {
            "p.js": ("eval(function(p,a,c,k,e,d){})", "game_packed_eval_packer"),
            "e1.js": ("eval(atob('AAAA'))", "game_eval_decoded_payload"),
            "e2.js": ("eval(unescape('%41'))", "game_eval_decoded_payload"),
            "d.js": ("document.write(unescape('%41'))", "game_document_write_unescape"),
            "pw.html": ("<input class=a type='password'>", "game_password_input"),
            "pw2.html": ('<INPUT type="password" name=x>', "game_password_input"),
            "b.js": ("navigator.sendBeacon('/x', d)", "game_send_beacon"),
            "c1.js": ("document.cookie; new Image().src='x'", "game_cookie_with_network"),
            "c2.js": ("var c=document.cookie; fetch('/x')", "game_cookie_with_network"),
            "f.js": ("String.fromCharCode(65);" * 30, "game_many_fromcharcode"),
            "w.js": ("new WebSocket('wss://evil.example/s')", "game_external_websocket"),
            "i.html": ('<iframe src="x" width="0" height="0"></iframe>', "game_hidden_iframe"),
            "i2.html": ('<iframe style="display:none" src="x"></iframe>', "game_hidden_iframe"),
        }
        for name, (data, rule) in cases.items():
            report = self.scan({name: data})
            self.assertEqual(report["status"], "warn", name)
            self.assertIn((name, rule, "low"), self.rules(report))

    def test_near_misses_do_not_match(self):
        for name, data in (
                ("f.js", "String.fromCharCode(65);" * 29),
                ("w.js", "new WebSocket('ws://localhost:3000'); new WebSocket('wss://127.0.0.1/x')"),
                ("c.js", "document.cookie"),
                ("i.html", '<iframe src="game.html" width="640" height="480"></iframe>'),
                ("t.html", "<input type='text'>")):
            self.assertEqual(self.scan({name: data})["status"], "clean", name)

    def test_extension_filter_skips_other_files(self):
        report = self.scan({"binary.bin": "coinhive", "img.png": "coinhive", "src/App.tsx": "coinhive"})
        self.assertEqual(report["status"], "clean")
        for name in ("a.JS", "b.htm", "c.mjs", "d.cjs", "e.json", "f.svg", "g.css", "h.txt", "i.xml"):
            self.assertEqual(self.scan({name: "coinhive"})["status"], "blocked", name)

    def test_file_over_10mb_is_a_low_warning_not_scanned(self):
        big = b"a" * (10 * 1024 * 1024 + 1)
        report = self.scan({"big.js": big})
        self.assertEqual(report["status"], "warn")
        self.assertEqual(report["findings"], [{"path": "big.js", "rule": "file_too_large_for_yara",
                                               "severity": "low"}])
        exact = b"a" * (10 * 1024 * 1024)
        self.assertEqual(self.scan({"ok.js": exact})["status"], "clean")

    def test_same_rule_is_reported_once_per_file_and_high_sorts_first(self):
        report = self.scan({"z.js": "coinhive coinhive", "a.js": "navigator.sendBeacon('x')"})
        self.assertEqual([f["severity"] for f in report["findings"]], ["high", "low"])
        self.assertEqual(len([f for f in report["findings"] if f["path"] == "z.js"]), 1)

    def test_unreadable_file_makes_the_tool_unavailable(self):
        with tempfile.TemporaryDirectory() as raw:
            report = game_scanning._scan_yara(raw, ["missing.js"])
        self.assertEqual(report["status"], "unavailable")

    def test_rule_file_compiles_and_every_rule_declares_severity_and_description(self):
        import yara_x
        text = game_scanning.RULES_PATH.read_text(encoding="utf-8")
        rules = yara_x.compile(text)
        names = [r.identifier for r in rules]
        self.assertGreaterEqual(len(names), 11)
        for rule in rules:
            meta = dict(rule.metadata)
            self.assertIn(meta.get("severity"), {"high", "low"}, rule.identifier)
            self.assertTrue(meta.get("description"), rule.identifier)

    def test_default_games_have_no_high_hits(self):
        """False-positive guard: every shipped browser game, unpacked as-is."""
        roots = [ROOT / "게임_서버" / "games", ROOT / "서버" / "installed_modules",
                 ROOT / "게임_서버" / "source_games"]
        checked, low_hits = 0, []
        for base in roots:
            for game in sorted(p for p in base.iterdir() if p.is_dir()):
                files = [p for p in game.rglob("*") if p.is_file() and "node_modules" not in p.parts]
                names = [p.relative_to(game).as_posix() for p in files]
                report = game_scanning._scan_yara(game, names)
                self.assertNotEqual(report["status"], "unavailable", game)
                high = [f for f in report["findings"] if f["severity"] == "high"]
                self.assertEqual(high, [], f"{game.name}: {high}")
                low_hits.extend(f"{game.name}:{f['path']}:{f['rule']}" for f in report["findings"])
                checked += 1
        self.assertGreaterEqual(checked, 10)
        print(f"\n[default games] {checked} folders scanned, low hits: {low_hits or 'none'}")


@unittest.skipUnless(YARA_AVAILABLE, YARA_REASON)
class UnpackTests(unittest.TestCase):
    def test_unsafe_archives_are_blocked_not_scanned(self):
        def archive(entry, data=b"x"):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as zf:
                zf.writestr(entry, data)
            return buffer.getvalue()

        symlink = zipfile.ZipInfo("link.js")
        symlink.external_attr = 0o120777 << 16
        linked = io.BytesIO()
        with zipfile.ZipFile(linked, "w") as zf:
            zf.writestr(symlink, "target")
        for name, data in (("dotdot", archive("../evil.js")), ("colon", archive("C:/evil.js")),
                           ("nested", archive("a/../../evil.js")), ("abs", archive("/evil.js")),
                           ("symlink", linked.getvalue()),
                           ("not a zip", b"definitely not a zip")):
            with mock.patch.object(game_scanning, "_scan_clamav", side_effect=AssertionError("scanned")):
                report = game_scanning.scan_package(data, stage="upload", settings=CLOUD)
            self.assertEqual((report["verdict"], report.get("reason")), ("blocked", "unsafe_package"), name)

    def test_encrypted_entries_are_refused_by_the_shared_path_rules(self):
        from cloud.game_package import _safe_zip_entries
        encrypted = zipfile.ZipInfo("secret.js")
        encrypted.flag_bits |= 1
        with self.assertRaises(ValueError):
            list(_safe_zip_entries(SimpleNamespace(infolist=lambda: [encrypted])))

    def test_duplicate_paths_and_oversize_are_blocked(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            zf.writestr("a.js", "1")
            with self.assertWarns(UserWarning):
                zf.writestr("a.js", "2")
        report = game_scanning.scan_package(buffer.getvalue(), stage="upload", settings=CLOUD)
        self.assertEqual(report["verdict"], "blocked")
        with mock.patch.object(game_scanning, "MAX_UNPACKED_BYTES", 10):
            report = game_scanning.scan_package(make_zip({"big.js": "x" * 100}), stage="upload",
                                                settings=CLOUD)
        self.assertEqual(report["verdict"], "blocked")
        with mock.patch.object(game_scanning, "MAX_FILES", 1):
            report = game_scanning.scan_package(make_zip(), stage="upload", settings=CLOUD)
        self.assertEqual(report["verdict"], "blocked")

    def test_directory_entries_are_skipped_and_nested_files_unpack(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            zf.writestr("assets/", b"")
            zf.writestr("assets/deep/game.js", "x")
            zf.writestr("package.sig", "{}")
        with tempfile.TemporaryDirectory() as raw:
            names = game_scanning._extract(buffer.getvalue(), raw)
            self.assertEqual(names, ["assets/deep/game.js", "package.sig"])
            self.assertTrue((Path(raw) / "assets/deep/game.js").is_file())


class GuardDogTests(unittest.TestCase):
    def run_scan(self, *, tool_present=True, returncode=0, stdout=b"", manifest=None, files=None,
                 returncodes=None):
        calls = []
        codes = list(returncodes or [])

        def fake(command, *, timeout, cwd):
            calls.append((list(command), timeout, str(cwd)))
            if command[1:] == ["--version"]:
                return Completed(0, b"guarddog, version 3.2.0\n")
            calls[-1] += (Path(command[3]).joinpath("package.json").read_text(encoding="utf-8")
                          if Path(command[3]).joinpath("package.json").exists() else None,)
            return Completed(codes.pop(0) if codes else returncode, stdout)

        def tool(name):
            return "/opt/guarddog/bin/guarddog" if (name == "THINKGROW_GUARDDOG" and tool_present) else None

        with tempfile.TemporaryDirectory() as raw:
            for name, data in ({"manifest.json": json.dumps(manifest)} if manifest else {}).items():
                (Path(raw) / name).write_text(data, encoding="utf-8")
            for name, data in (files or {}).items():
                (Path(raw) / name).write_text(data, encoding="utf-8")
            with mock.patch.object(installer_security, "_tool", side_effect=tool), \
                    mock.patch.object(game_scanning, "_run_tool", side_effect=fake):
                report = game_scanning._scan_guarddog(raw)
        return report, calls

    def test_clean_run_and_command_line(self):
        report, calls = self.run_scan(stdout=json.dumps({"issues": 0, "errors": {}, "results": {}}).encode())
        self.assertEqual((report["status"], report["findings"], report["version"]), ("clean", [], "3.2.0"))
        command, timeout, cwd, package_json = calls[-1]
        self.assertEqual(command[:3], ["/opt/guarddog/bin/guarddog", "npm", "scan"])
        self.assertEqual(command[-2:], ["--output-format", "json"])
        excluded = [command[i + 1] for i, part in enumerate(command) if part == "-x"]
        self.assertEqual(excluded, list(game_scanning.GUARDDOG_METADATA_RULES))
        self.assertIn("typosquatting", excluded)
        self.assertNotIn("--no-sandbox", command)
        self.assertIs(report["sandbox"], True)
        self.assertEqual(timeout, 180)
        self.assertNotEqual(cwd, command[3])

    def test_synthetic_package_json_comes_from_the_manifest(self):
        manifest = {"id": "My Game_ID!", "version": "2.3.4"}
        _, calls = self.run_scan(stdout=b'{"results": {}}', manifest=manifest)
        self.assertEqual(json.loads(calls[-1][3]), {"name": "my-game_id", "version": "2.3.4"})
        _, calls = self.run_scan(stdout=b'{"results": {}}', manifest={"id": "g", "version": "v-one"})
        self.assertEqual(json.loads(calls[-1][3]), {"name": "g", "version": "0.0.0"})
        _, calls = self.run_scan(stdout=b'{"results": {}}')
        self.assertEqual(json.loads(calls[-1][3]), {"name": "game-package", "version": "0.0.0"})

    def test_existing_package_json_is_not_overwritten(self):
        original = json.dumps({"name": "theirs", "version": "9.9.9"})
        _, calls = self.run_scan(stdout=b'{"results": {}}', files={"package.json": original})
        self.assertEqual(calls[-1][3], original)

    def test_findings_are_warnings_only(self):
        payload = {"issues": 2, "errors": {}, "results": {
            "npm-install-script": [{"location": "package.json:5", "code": "x", "message": "has script"}],
            "shady-links": [{"location": "a.js:1", "message": "bad url"}, {"file": "b.js", "code": "c"}],
            "empty-rule": []}}
        report, _ = self.run_scan(stdout=json.dumps(payload).encode())
        self.assertEqual(report["status"], "warn")
        self.assertEqual(len(report["findings"]), 3)
        self.assertEqual(report["findings"][0], {"path": "package.json:5", "rule": "npm-install-script",
                                                 "message": "has script"})

    def test_sandbox_failure_retries_once_without_it_and_records_that(self):
        ok = json.dumps({"results": {}, "errors": {}}).encode()
        report, calls = self.run_scan(returncodes=[1, 0], stdout=ok)
        self.assertEqual(report["status"], "clean")
        self.assertIs(report["sandbox"], False)
        scans = [c for c in calls if c[0][1:3] == ["npm", "scan"]]
        self.assertEqual(len(scans), 2)
        self.assertIn("--no-sandbox", scans[1][0])
        report, calls = self.run_scan(returncodes=[1, 1], stdout=ok)
        self.assertEqual(report["status"], "unavailable")

    def test_rule_errors_in_the_output_are_unavailable_not_clean(self):
        payload = {"results": {}, "errors": {"some-rule": "failed"}}
        self.assertEqual(self.run_scan(stdout=json.dumps(payload).encode())[0]["status"], "unavailable")

    def test_scanner_environment_has_no_api_secrets(self):
        with mock.patch.dict(os.environ, {"GOOGLE_APPLICATION_CREDENTIALS": "x", "SOME_API_KEY": "y",
                                          "PATH": "/usr/bin"}):
            env = game_scanning._scanner_env("/tmp/h")
        self.assertEqual(env["HOME"], "/tmp/h")
        self.assertNotIn("GOOGLE_APPLICATION_CREDENTIALS", env)
        self.assertNotIn("SOME_API_KEY", env)

    def test_failures_are_unavailable(self):
        self.assertEqual(self.run_scan(tool_present=False)[0]["status"], "unavailable")
        self.assertEqual(self.run_scan(returncode=1, stdout=b"{}")[0]["status"], "unavailable")
        self.assertEqual(self.run_scan(returncode=2)[0]["status"], "unavailable")
        self.assertEqual(self.run_scan(stdout=b"not json")[0]["status"], "unavailable")
        self.assertEqual(self.run_scan(stdout=b'["list"]')[0]["status"], "unavailable")
        self.assertEqual(self.run_scan(stdout=b'{"no": "results"}')[0]["status"], "unavailable")

    def test_timeout_is_unavailable(self):
        import subprocess
        with tempfile.TemporaryDirectory() as raw, \
                mock.patch.object(installer_security, "_tool", return_value="/opt/guarddog/bin/guarddog"), \
                mock.patch.object(game_scanning, "_run_tool",
                                  side_effect=subprocess.TimeoutExpired("guarddog", 180)):
            self.assertEqual(game_scanning._scan_guarddog(raw)["status"], "unavailable")


class RetireTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.cli, self.repo, self.node = base / "cli.js", base / "jsrepository.json", base / "node"
        for file in (self.cli, self.repo, self.node):
            file.write_text("x", encoding="utf-8")
        self.package = base / "package"
        self.package.mkdir()
        self.calls = []

    def result(self, vulnerabilities, component="jquery", version="1.8.3", file="lib/jquery.js", **extra):
        return {"version": "6.1.0", "data": [{"file": str(self.package / file), "results": [
            {"component": component, "version": version, "vulnerabilities": vulnerabilities}]}],
            "messages": [], "errors": [], **extra}

    def run_scan(self, payload=None, *, returncode=0, write=True, raw=None, tools=True):
        def fake(command, *, timeout, cwd):
            self.calls.append((list(command), timeout, str(cwd)))
            if write:
                out = Path(command[command.index("--outputpath") + 1])
                out.write_text(raw if raw is not None else json.dumps(payload), encoding="utf-8")
            return Completed(returncode)

        mapping = {"THINKGROW_RETIRE": str(self.cli), "THINKGROW_RETIRE_REPO": str(self.repo),
                   "THINKGROW_NODE": str(self.node)} if tools else {}
        with mock.patch.object(installer_security, "_tool", side_effect=lambda n: mapping.get(n)), \
                mock.patch.object(game_scanning, "_run_tool", side_effect=fake):
            return game_scanning._scan_retire(self.package)

    def test_high_is_vulnerable_with_relative_path_and_identifiers(self):
        vulns = [{"severity": "medium", "identifiers": {"CVE": ["CVE-2020-0001"]}},
                 {"severity": "high", "identifiers": {"CVE": ["CVE-2020-0002"], "githubID": "GHSA-aaaa"}}]
        report = self.run_scan(self.result(vulns))
        self.assertEqual(report["status"], "vulnerable")
        self.assertEqual(report["version"], "6.1.0")
        self.assertEqual(report["findings"], [{"path": "lib/jquery.js", "component": "jquery",
                                               "version": "1.8.3", "severity": "high",
                                               "identifiers": ["CVE-2020-0001", "CVE-2020-0002", "GHSA-aaaa"]}])
        command, timeout, cwd = self.calls[-1]
        self.assertEqual(command[:2], [str(self.node), str(self.cli)])
        for pair in (("--path", str(self.package)), ("--jsrepo", str(self.repo)), ("--outputformat", "json"),
                     ("--exitwith", "0")):
            self.assertEqual(command[command.index(pair[0]) + 1], pair[1])
        self.assertIn("--nocache", command)
        self.assertNotIn("http", " ".join(command))
        self.assertEqual(timeout, 120)
        self.assertNotIn(str(self.package), cwd)

    def test_critical_and_missing_severity_count_as_vulnerable(self):
        self.assertEqual(self.run_scan(self.result([{"severity": "critical"}]))["status"], "vulnerable")
        self.assertEqual(self.run_scan(self.result([{"identifiers": {}}]))["status"], "vulnerable")

    def test_medium_and_low_only_warn(self):
        for level in ("medium", "low"):
            report = self.run_scan(self.result([{"severity": level}]))
            self.assertEqual(report["status"], "warn", level)
            self.assertEqual(report["findings"][0]["severity"], level)

    def test_no_vulnerable_components_is_clean(self):
        self.assertEqual(self.run_scan(self.result([]))["status"], "clean")
        self.assertEqual(self.run_scan({"version": "6.1.0", "data": [], "errors": []})["status"], "clean")

    def test_repository_age_sets_timestamp_and_stale_warning(self):
        fresh = self.run_scan(self.result([]))
        self.assertIsNotNone(fresh["repo_updated_at"])
        self.assertEqual(fresh["findings"], [])
        old = time.time() - 31 * 86400
        os.utime(self.repo, (old, old))
        stale = self.run_scan(self.result([]))
        self.assertEqual(stale["status"], "warn")
        self.assertEqual(stale["findings"][0]["component"], "retire_repository_stale")
        self.assertEqual(stale["findings"][0]["severity"], "low")
        # A stale list never hides a real vulnerability.
        self.assertEqual(self.run_scan(self.result([{"severity": "high"}]))["status"], "vulnerable")
        recent = time.time() - 29 * 86400
        os.utime(self.repo, (recent, recent))
        self.assertEqual(self.run_scan(self.result([]))["status"], "clean")

    def test_failures_are_unavailable(self):
        self.assertEqual(self.run_scan(self.result([]), tools=False)["status"], "unavailable")
        self.assertEqual(self.run_scan(self.result([]), returncode=1)["status"], "unavailable")
        self.assertEqual(self.run_scan(write=False)["status"], "unavailable")
        self.assertEqual(self.run_scan(raw="not json")["status"], "unavailable")
        self.assertEqual(self.run_scan({"unexpected": True})["status"], "unavailable")
        self.assertEqual(self.run_scan(self.result([], errors=["Could not scan x"]))["status"], "unavailable")

    def test_each_missing_piece_makes_it_unavailable(self):
        for missing in ("THINKGROW_RETIRE", "THINKGROW_RETIRE_REPO"):
            mapping = {"THINKGROW_RETIRE": str(self.cli), "THINKGROW_RETIRE_REPO": str(self.repo),
                       "THINKGROW_NODE": str(self.node)}
            mapping.pop(missing)
            with mock.patch.object(installer_security, "_tool", side_effect=lambda n: mapping.get(n)):
                self.assertEqual(game_scanning._scan_retire(self.package)["status"], "unavailable", missing)
        mapping = {"THINKGROW_RETIRE": str(self.cli), "THINKGROW_RETIRE_REPO": str(self.repo)}
        with mock.patch.object(installer_security, "_tool", side_effect=lambda n: mapping.get(n)), \
                mock.patch.object(game_scanning.shutil, "which", return_value=None):
            self.assertEqual(game_scanning._scan_retire(self.package)["status"], "unavailable")


class VerdictTests(unittest.TestCase):
    def tools(self, **statuses):
        base = {"clamav": "clean", "yara_x": "clean", "guarddog": "clean", "retire": "clean"}
        base.update(statuses)
        return {name: {"status": status} for name, status in base.items()}

    def test_unavailable_beats_clean_and_warnings_fail_closed(self):
        for name in ("clamav", "yara_x", "guarddog", "retire"):
            self.assertEqual(game_scanning.compute_verdict("review", self.tools(**{name: "unavailable"})),
                             "unavailable", name)
        self.assertEqual(game_scanning.compute_verdict(
            "review", self.tools(yara_x="warn", retire="unavailable")), "unavailable")

    def test_firm_evidence_blocks_even_when_another_tool_is_unavailable(self):
        self.assertEqual(game_scanning.compute_verdict(
            "review", self.tools(clamav="malicious", retire="unavailable")), "blocked")
        self.assertEqual(game_scanning.compute_verdict(
            "upload", {"clamav": {"status": "unavailable"}, "yara_x": {"status": "blocked"}}), "blocked")
        self.assertEqual(game_scanning.compute_verdict(
            "review", self.tools(retire="vulnerable", guarddog="unavailable")), "blocked")
        # retire evidence only counts in the review stage
        self.assertEqual(game_scanning.compute_verdict(
            "upload", {"clamav": {"status": "unavailable"}, "retire": {"status": "vulnerable"}}), "unavailable")

    def test_blocking_statuses(self):
        self.assertEqual(game_scanning.compute_verdict("upload", self.tools(clamav="malicious")), "blocked")
        self.assertEqual(game_scanning.compute_verdict("upload", self.tools(yara_x="blocked")), "blocked")
        self.assertEqual(game_scanning.compute_verdict("review", self.tools(retire="vulnerable")), "blocked")

    def test_retire_only_matters_in_review_and_warnings_pass(self):
        upload = {k: v for k, v in self.tools(retire="vulnerable").items() if k in ("clamav", "yara_x")}
        self.assertEqual(game_scanning.compute_verdict("upload", upload), "clean")
        self.assertEqual(game_scanning.compute_verdict(
            "review", self.tools(yara_x="warn", guarddog="warn", retire="warn")), "clean")
        self.assertEqual(game_scanning.compute_verdict("review", self.tools()), "clean")

    def test_blocking_reason_names_the_first_evidence(self):
        report = {"tools": {"clamav": {"status": "malicious", "findings": [{"signature": "Sig.X"}]},
                            "yara_x": {"status": "clean", "findings": []}}}
        self.assertEqual(game_scanning.blocking_reason(report), ("clamav", "Sig.X"))
        report = {"tools": {"yara_x": {"status": "blocked", "findings": [
            {"rule": "low_one", "severity": "low"}, {"rule": "game_browser_miner", "severity": "high"}]}}}
        self.assertEqual(game_scanning.blocking_reason(report), ("yara_x", "game_browser_miner"))
        self.assertEqual(game_scanning.blocking_reason({"reason": "unsafe_package"}),
                         ("package", "unsafe_package"))

    def test_scan_status_summary(self):
        self.assertEqual(game_scanning.scan_status(None), {"upload": None, "review": None})
        self.assertEqual(game_scanning.scan_status({"upload": {"verdict": "clean"}}),
                         {"upload": "clean", "review": None})


class OrchestrationTests(unittest.TestCase):
    def fake_tools(self, **overrides):
        yara = {"status": "clean", "version": "1", "rules_sha256": "a" * 64, "findings": []}
        patches = {
            "_scan_clamav": clean_clamav(),
            "_scan_yara": yara,
            "_scan_guarddog": {"status": "clean", "version": "3.2.0", "findings": []},
            "_scan_retire": {"status": "clean", "version": "6.1.0", "repo_updated_at": None, "findings": []},
        }
        patches.update(overrides)
        stack = []
        for name, value in patches.items():
            stack.append(mock.patch.object(game_scanning, name, return_value=value))
        return stack

    def scan(self, stage, **overrides):
        patches = self.fake_tools(**overrides)
        for patch in patches:
            patch.start()
        self.addCleanup(lambda: [p.stop() for p in patches])
        return game_scanning.scan_package(make_zip(), stage=stage, settings=CLOUD)

    def test_upload_stage_runs_only_clamav_and_yara(self):
        report = self.scan("upload", _scan_guarddog=AssertionError)
        self.assertEqual(sorted(report["tools"]), ["clamav", "yara_x"])
        self.assertEqual((report["stage"], report["mode"], report["verdict"]), ("upload", "enforce", "clean"))

    def test_review_stage_runs_all_four_and_report_is_firestore_safe(self):
        report = self.scan("review")
        self.assertEqual(sorted(report["tools"]), ["clamav", "guarddog", "retire", "yara_x"])
        json.dumps(report)  # str/int/bool/list/dict only
        self.assertEqual(report["verdict"], "clean")

    def test_clamav_detection_blocks(self):
        report = self.scan("upload", _scan_clamav=clean_clamav(status="malicious", findings=[
            {"path": "x.js", "signature": "Test.Sig"}]))
        self.assertEqual(report["verdict"], "blocked")

    def test_a_tool_that_raises_in_the_wrapper_is_not_clean(self):
        with mock.patch.object(installer_security, "clamscan_directory", side_effect=RuntimeError("x")):
            tool = game_scanning._scan_clamav("/nowhere")
        self.assertEqual(tool["status"], "unavailable")

    def test_findings_are_capped_at_50_and_marked_truncated(self):
        many = [{"path": f"f{i}.js", "signature": "S"} for i in range(75)]
        tool = game_scanning._finish({"status": "malicious"}, many)
        self.assertEqual(len(tool["findings"]), 50)
        self.assertIs(tool["truncated"], True)
        exact = game_scanning._finish({"status": "warn"}, many[:50])
        self.assertEqual(len(exact["findings"]), 50)
        self.assertNotIn("truncated", exact)

    @unittest.skipUnless(YARA_AVAILABLE, YARA_REASON)
    def test_high_finding_after_the_cap_still_blocks(self):
        files = {f"low{i:02d}.js": "navigator.sendBeacon('x')" for i in range(60)}
        files["zz.js"] = "coinhive"
        with mock.patch.object(game_scanning, "_scan_clamav", return_value=clean_clamav()):
            report = game_scanning.scan_package(make_zip(files), stage="upload", settings=CLOUD)
        yara = report["tools"]["yara_x"]
        self.assertEqual(report["verdict"], "blocked")
        self.assertEqual(len(yara["findings"]), 50)
        self.assertTrue(yara["truncated"])
        self.assertEqual(yara["findings"][0]["severity"], "high")

    @unittest.skipUnless(YARA_AVAILABLE, YARA_REASON)
    def test_end_to_end_with_real_yara_and_fake_clamav(self):
        with mock.patch.object(game_scanning, "_scan_clamav", return_value=clean_clamav()):
            clean = game_scanning.scan_package(make_zip(), stage="upload", settings=CLOUD)
            miner = game_scanning.scan_package(make_zip({"js/m.js": "new CoinHive.Anonymous('k')"}),
                                               stage="upload", settings=CLOUD)
        self.assertEqual(clean["verdict"], "clean")
        self.assertEqual(clean["tools"]["yara_x"]["status"], "clean")
        self.assertEqual(miner["verdict"], "blocked")
        self.assertEqual(miner["tools"]["yara_x"]["findings"][0]["path"], "js/m.js")
        self.assertEqual(game_scanning.blocking_reason(miner), ("yara_x", "game_browser_miner"))

    def test_scan_does_not_leave_temp_files_and_does_not_touch_the_archive_bytes(self):
        before = set(Path(tempfile.gettempdir()).glob("tg-gamescan-*"))
        data = make_zip()
        self.scan("upload")
        after = set(Path(tempfile.gettempdir()).glob("tg-gamescan-*"))
        self.assertEqual(before, after)
        self.assertEqual(zipfile.ZipFile(io.BytesIO(data)).testzip(), None)


class ModuleHygieneTests(unittest.TestCase):
    def test_requirements_pin_yara_x_and_image_wires_every_tool(self):
        requirements = (ROOT / "cloud" / "requirements.txt").read_text(encoding="utf-8")
        self.assertRegex(requirements, r"(?m)^yara-x==\d+\.\d+\.\d+\s*$")
        dockerfile = (ROOT / "cloud" / "Dockerfile").read_text(encoding="utf-8")
        for text in ("/opt/guarddog", "THINKGROW_GUARDDOG", "THINKGROW_RETIRE=", "THINKGROW_RETIRE_REPO=",
                     "guarddog==", "retire@", "--ignore-scripts", "jsrepository"):
            self.assertIn(text, dockerfile)
        sources = (ROOT / "scripts" / "firebase_deploy.py").read_text(encoding="utf-8")
        self.assertIn("cloud/game_scanning.py", sources)
        self.assertIn("cloud/scan_rules/game_js.yar", sources)
        ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8-sig").splitlines()
        self.assertIn("!cloud/game_scanning.py", ignore)
        self.assertIn("!cloud/scan_rules/game_js.yar", ignore)


# ---------------------------------------------------------------------------
# Wiring into GameService (in-memory Firestore/Storage fakes, always runs)
# ---------------------------------------------------------------------------
PASSTHROUGH = lambda fn: (lambda txn, *a, **k: (fn(txn, *a, **k), txn.commit())[0])


def report_for(stage, verdict, **tools):
    return {"stage": stage, "mode": "enforce", "package_sha256": "b" * 64,
            "scanned_at": "2026-11-16T00:00:00+00:00", "verdict": verdict,
            "tools": {name: {"status": status, "findings": findings}
                      for name, (status, findings) in tools.items()}}


CLEAN_UPLOAD = report_for("upload", "clean", clamav=("clean", []), yara_x=("clean", []))
CLEAN_REVIEW = report_for("review", "clean", clamav=("clean", []), yara_x=("warn", [
    {"path": "index.html", "rule": "game_send_beacon", "severity": "low"}]),
    guarddog=("clean", []), retire=("clean", []))
BLOCKED_UPLOAD = report_for("upload", "blocked", yara_x=("blocked", [
    {"path": "m.js", "rule": "game_browser_miner", "severity": "high"}]))
UNAVAILABLE = report_for("upload", "unavailable", clamav=("unavailable", []))


class GameServiceWiringTests(unittest.TestCase):
    def setUp(self):
        import test_game_visibility_integration as gv
        from game_emulator_fixture import TEST_TRUSTED_KEYS
        self.gv = gv
        env = mock.patch.dict(os.environ, {})
        env.start()
        self.addCleanup(env.stop)
        self.base = gv.GameVisibilityIntegrationTests("test_02_static_game_public_auto_publishes_upon_approval")
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.games = self.base.games
        self.games.settings = CLOUD
        self.games.trusted_keys = TEST_TRUSTED_KEYS
        self.db = self.base.db
        self.bucket = self.games.bucket
        transactional = mock.patch("google.cloud.firestore.transactional", PASSTHROUGH)
        transactional.start()
        self.addCleanup(transactional.stop)

    def patch_scan(self, **by_stage):
        calls = []

        def fake(source_bytes, *, stage, settings):
            calls.append((stage, source_bytes, settings))
            value = by_stage[stage]
            return dict(value() if callable(value) else value)

        patcher = mock.patch.object(game_scanning, "scan_package", side_effect=fake)
        patcher.start()
        self.addCleanup(patcher.stop)
        return calls

    def payload(self, module_id, **extra):
        data = self.gv.make_static_zip(module_id)
        return {"privacy_confirmed": True, "package_base64": base64.b64encode(data).decode("ascii"),
                **extra}, data

    def submit(self, module_id="mod-scan"):
        payload, data = self.payload(module_id)
        return self.games.submit_game_package(self.gv.TEACHER_A, payload), data

    def audit_scans(self):
        return [snap.to_dict() for snap in self.db.collection("auditLogs").stream()
                if (snap.to_dict() or {}).get("action") == "game_scan"]

    def test_submit_blocked_is_400_and_writes_nothing_to_storage_or_firestore(self):
        calls = self.patch_scan(upload=BLOCKED_UPLOAD)
        payload, _ = self.payload("mod-scan-blocked")
        with self.assertRaises(IdentityError) as caught:
            self.games.submit_game_package(self.gv.TEACHER_A, payload)
        self.assertEqual((caught.exception.status, caught.exception.code), (400, "GAME_SCAN_BLOCKED"))
        self.assertIn("yara_x", str(caught.exception))
        self.assertIn("game_browser_miner", str(caught.exception))
        self.assertEqual(self.bucket.files, {})
        self.assertEqual(list(self.db.collection("gameSubmissions").stream()), [])
        self.assertEqual(calls[0][0], "upload")
        audit = self.audit_scans()
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit[0]["details"]["verdict"], "blocked")
        self.assertEqual(audit[0]["details"]["tools"], {"yara_x": "blocked"})
        self.assertNotIn("findings", json.dumps(audit))

    def test_submit_unavailable_is_503_and_writes_nothing(self):
        self.patch_scan(upload=UNAVAILABLE)
        payload, _ = self.payload("mod-scan-down")
        with self.assertRaises(IdentityError) as caught:
            self.games.submit_game_package(self.gv.TEACHER_A, payload)
        self.assertEqual((caught.exception.status, caught.exception.code), (503, "GAME_SCAN_UNAVAILABLE"))
        self.assertEqual(self.bucket.files, {})
        self.assertEqual(list(self.db.collection("gameSubmissions").stream()), [])

    def test_submit_clean_stores_the_upload_report_and_exposes_it(self):
        calls = self.patch_scan(upload=CLEAN_UPLOAD)
        view, data = self.submit("mod-scan-ok")
        self.assertEqual(calls[0][1], data)
        self.assertIs(calls[0][2], CLOUD)
        stored = self.db.collection("gameSubmissions").document(view["id"]).get().to_dict()
        self.assertEqual(stored["scan_report"], {"upload": CLEAN_UPLOAD})
        self.assertEqual(view["scan_status"], {"upload": "clean", "review": None})
        self.assertEqual(view["package"]["scan_report"], {"upload": CLEAN_UPLOAD})
        listing = self.games.list_my_submissions(self.gv.TEACHER_A)["submissions"][0]
        self.assertEqual(listing["scan_status"], {"upload": "clean", "review": None})
        self.assertNotIn("package", listing)
        scans = self.audit_scans()
        self.assertEqual(len(scans), 1)  # recorded once, with the new submission id
        self.assertEqual(scans[0]["target_id"], view["id"])

    def test_skipped_report_is_stored_but_not_audited(self):
        self.patch_scan(upload=report_for("upload", "skipped"))
        view, _ = self.submit("mod-scan-skip")
        self.assertEqual(view["scan_status"]["upload"], "skipped")
        self.assertEqual(self.audit_scans(), [])

    def test_inspect_dry_run_does_not_scan(self):
        calls = self.patch_scan(upload=BLOCKED_UPLOAD)
        payload, _ = self.payload("mod-scan-dry")
        self.games.inspect_submission(self.gv.TEACHER_A, payload)
        self.assertEqual(calls, [])

    def test_approve_blocked_is_409_and_state_is_unchanged(self):
        self.patch_scan(upload=CLEAN_UPLOAD, review=report_for("review", "blocked", retire=("vulnerable", [
            {"path": "lib/x.js", "component": "handlebars", "version": "3.0.0", "severity": "high",
             "identifiers": []}])))
        view, _ = self.submit("mod-scan-appr-block")
        with self.assertRaises(IdentityError) as caught:
            self.games.approve_submission(self.gv.TEACHER_REVIEWER, view["id"])
        self.assertEqual((caught.exception.status, caught.exception.code), (409, "GAME_SCAN_BLOCKED"))
        stored = self.db.collection("gameSubmissions").document(view["id"]).get().to_dict()
        self.assertEqual(stored["status"], "pending_review")
        self.assertIsNone(stored["approval"])
        self.assertNotIn("review", stored["scan_report"])

    def test_approve_unavailable_is_503_and_not_approved(self):
        self.patch_scan(upload=CLEAN_UPLOAD, review=report_for(
            "review", "unavailable", guarddog=("unavailable", [])))
        view, _ = self.submit("mod-scan-appr-down")
        with self.assertRaises(IdentityError) as caught:
            self.games.approve_submission(self.gv.TEACHER_REVIEWER, view["id"])
        self.assertEqual((caught.exception.status, caught.exception.code), (503, "GAME_SCAN_UNAVAILABLE"))
        stored = self.db.collection("gameSubmissions").document(view["id"]).get().to_dict()
        self.assertEqual(stored["status"], "pending_review")

    def test_approve_clean_stores_review_report_next_to_upload_report(self):
        calls = self.patch_scan(upload=CLEAN_UPLOAD, review=CLEAN_REVIEW)
        view, data = self.submit("mod-scan-appr-ok")
        approved = self.games.approve_submission(self.gv.TEACHER_REVIEWER, view["id"])
        self.assertEqual(approved["status"], "approved")
        review_call = [c for c in calls if c[0] == "review"][0]
        self.assertEqual(review_call[1], data)
        stored = self.db.collection("gameSubmissions").document(view["id"]).get().to_dict()
        self.assertEqual(stored["scan_report"], {"upload": CLEAN_UPLOAD, "review": CLEAN_REVIEW})
        self.assertEqual(approved["scan_status"], {"upload": "clean", "review": "clean"})
        self.assertEqual(approved["package"]["scan_report"]["review"]["tools"]["yara_x"]["status"], "warn")
        detail = self.games.get_submission(self.gv.TEACHER_REVIEWER, view["id"])
        self.assertEqual(detail["scan_status"]["review"], "clean")
        rows = self.games.list_submissions_for_review(self.gv.TEACHER_REVIEWER, "approved")["submissions"]
        self.assertEqual(rows[0]["scan_status"], {"upload": "clean", "review": "clean"})
        self.assertNotIn("package", rows[0])

    def test_installing_an_approved_submission_does_not_rescan(self):
        calls = self.patch_scan(upload=CLEAN_UPLOAD, review=CLEAN_REVIEW)
        view, _ = self.submit("mod-scan-install-appr")
        self.games.approve_submission(self.gv.TEACHER_REVIEWER, view["id"])
        before = len(calls)
        self.games.install_submission(self.gv.TEACHER_A, view["id"], {"reviewed": True})
        self.assertEqual(len(calls), before)

    def signed_install_payload(self, module_id):
        from game_emulator_fixture import _package
        return {"package_base64": _package(module_id)}

    def test_direct_install_is_scanned_before_any_storage_write(self):
        calls = self.patch_scan(upload=BLOCKED_UPLOAD)
        with self.assertRaises(IdentityError) as caught:
            self.games.install_module(self.gv.TEACHER_A, self.signed_install_payload("mod-scan-install"))
        self.assertEqual((caught.exception.status, caught.exception.code), (400, "GAME_SCAN_BLOCKED"))
        self.assertEqual(self.bucket.files, {})
        self.assertEqual(calls[0][0], "upload")

    def test_direct_install_unavailable_is_503(self):
        self.patch_scan(upload=UNAVAILABLE)
        with self.assertRaises(IdentityError) as caught:
            self.games.install_module(self.gv.TEACHER_A, self.signed_install_payload("mod-scan-install-down"))
        self.assertEqual((caught.exception.status, caught.exception.code), (503, "GAME_SCAN_UNAVAILABLE"))
        self.assertEqual(self.bucket.files, {})

    def test_direct_install_clean_installs_and_catalog_installs_skip_the_scan(self):
        calls = self.patch_scan(upload=CLEAN_UPLOAD)
        result = self.games.install_module(self.gv.TEACHER_A, self.signed_install_payload("mod-scan-install-ok"))
        self.assertEqual(len(calls), 1)
        self.assertTrue(result.get("id") or result.get("install_id"))
        scans = self.audit_scans()
        self.assertEqual(len(scans), 1)
        self.assertEqual((scans[0]["details"]["verdict"], scans[0]["target_type"]), ("clean", "game_module"))
        self.assertEqual(scans[0]["target_id"], result.get("install_id") or result.get("id"))
        self.assertTrue(any(name.endswith("__package.zip") for name in self.bucket.files))
        with self.assertRaises(IdentityError):  # catalog items are not installable here; still no scan
            self.games.install_module(self.gv.TEACHER_A, {"catalog_id": "quiz-cards"})
        self.assertEqual(len(calls), 1)

    def test_share_publish_without_a_submission_is_scanned_first(self):
        calls = self.patch_scan(upload=CLEAN_UPLOAD)
        installed = self.games.install_module(self.gv.TEACHER_A, self.signed_install_payload("mod-scan-share"))
        module_id = installed.get("install_id") or installed.get("id")
        self.assertEqual(len(calls), 1)
        self.patch_scan(upload=CLEAN_UPLOAD)
        self.games.publish_game_share(self.gv.TEACHER_A, {
            "module_id": module_id, "rights_confirmed": True, "privacy_reviewed": True})
        clean_audits = [a for a in self.audit_scans() if a["target_id"] == module_id]
        self.assertEqual(len(clean_audits), 2)  # the install scan and the publish scan, once each
        self.db.collection("gameShares").document(
            next(iter(self.db.collection("gameShares").stream())).id).delete()
        self.patch_scan(upload=BLOCKED_UPLOAD)
        with self.assertRaises(IdentityError) as caught:
            self.games.publish_game_share(self.gv.TEACHER_A, {
                "module_id": module_id, "rights_confirmed": True, "privacy_reviewed": True})
        self.assertEqual((caught.exception.status, caught.exception.code), (400, "GAME_SCAN_BLOCKED"))
        self.assertEqual(list(self.db.collection("gameShares").stream()), [])
        self.patch_scan(upload=UNAVAILABLE)
        with self.assertRaises(IdentityError) as caught:
            self.games.publish_game_share(self.gv.TEACHER_A, {
                "module_id": module_id, "rights_confirmed": True, "privacy_reviewed": True})
        self.assertEqual(caught.exception.code, "GAME_SCAN_UNAVAILABLE")

    def test_share_publish_of_an_approved_submission_is_not_rescanned(self):
        calls = self.patch_scan(upload=CLEAN_UPLOAD, review=CLEAN_REVIEW)
        payload, _ = self.payload("mod-scan-share-appr", visibility="private")
        view = self.games.submit_game_package(self.gv.TEACHER_A, payload)
        self.games.approve_submission(self.gv.TEACHER_REVIEWER, view["id"])
        before = len(calls)
        self.games.publish_game_share(self.gv.TEACHER_A, {
            "submission_id": view["id"], "rights_confirmed": True, "privacy_reviewed": True})
        self.assertEqual(len(calls), before)

    def test_real_cloud_settings_fail_closed_without_tools_even_if_env_says_off(self):
        os.environ["THINKGROW_GAME_SCAN_MODE"] = "off"
        payload, _ = self.payload("mod-scan-failclosed")
        with mock.patch.object(installer_security, "_tool", return_value=None), \
                self.assertRaises(IdentityError) as caught:
            self.games.submit_game_package(self.gv.TEACHER_A, payload)
        self.assertEqual((caught.exception.status, caught.exception.code), (503, "GAME_SCAN_UNAVAILABLE"))
        self.assertEqual(self.bucket.files, {})

    def test_emulator_mode_default_off_keeps_existing_behaviour(self):
        self.games.settings = EMULATOR
        os.environ.pop("THINKGROW_GAME_SCAN_MODE", None)
        with mock.patch.object(installer_security, "_tool", return_value=None):
            payload, _ = self.payload("mod-scan-emulator-off")
            view = self.games.submit_game_package(self.gv.TEACHER_A, payload)
        self.assertEqual(view["scan_status"]["upload"], "skipped")
        self.assertEqual(self.audit_scans(), [])


# ---------------------------------------------------------------------------
# The same wiring through the real HTTP API and the Firebase emulators
# ---------------------------------------------------------------------------
try:
    from game_emulator_fixture import (EMULATOR_REASON, EMULATOR_SETTINGS, GameEmulatorFixture,
                                       _package as signed_package)
except ImportError:  # pragma: no cover
    from tests.game_emulator_fixture import (EMULATOR_REASON, EMULATOR_SETTINGS, GameEmulatorFixture,
                                             _package as signed_package)


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class GameScanEmulatorTests(GameEmulatorFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.submissions = []

    def _cleanup(self):
        from cloud.identity import IdentityService
        db = IdentityService(self.settings).db
        for submission_id in self.submissions:
            try:
                db.collection("gameSubmissions").document(submission_id).delete()
            except Exception:
                pass
        try:
            bucket = self._bucket()
            for submission_id in self.submissions:
                for blob in list(bucket.list_blobs(prefix=f"game-submissions/{submission_id}/")):
                    blob.delete()
        except Exception:
            pass
        super()._cleanup()

    def uid(self, teacher):
        from cloud.identity import IdentityService
        profile = IdentityService(self.settings).db.collection("teachers").document(teacher["id"]).get()
        return (profile.to_dict() or {}).get("uid")

    def reviewer_env(self, teacher):
        from cloud.game_service import GAME_PACKAGE_REVIEWER_ENV
        patcher = mock.patch.dict(os.environ, {GAME_PACKAGE_REVIEWER_ENV: self.uid(teacher)})
        patcher.start()
        self.addCleanup(patcher.stop)

    def patched_scan(self, **by_stage):
        def fake(source_bytes, *, stage, settings):
            return dict(by_stage[stage])
        patcher = mock.patch.object(game_scanning, "scan_package", side_effect=fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def submit(self, teacher, module_id):
        status, data, _ = self.call("/api/games/submissions", "POST", {
            "package_base64": signed_package(module_id), "privacy_confirmed": True},
            cookie=teacher["cookie"])
        if status in (200, 201):
            self.submissions.append(data["id"])
        return status, data

    def owned_submissions(self, teacher):
        from cloud.identity import IdentityService
        db = IdentityService(self.settings).db
        return list(db.collection("gameSubmissions").where("owner_id", "==", teacher["id"]).stream())

    def test_upload_blocked_and_unavailable_write_nothing(self):
        teacher = self.register_teacher("scan-owner")
        self.patched_scan(upload=BLOCKED_UPLOAD)
        status, data = self.submit(teacher, "scan-blocked-" + uuid.uuid4().hex[:8])
        self.assertEqual((status, data.get("code")), (400, "GAME_SCAN_BLOCKED"), data)
        self.patched_scan(upload=UNAVAILABLE)
        status, data = self.submit(teacher, "scan-down-" + uuid.uuid4().hex[:8])
        self.assertEqual((status, data.get("code")), (503, "GAME_SCAN_UNAVAILABLE"), data)
        self.assertEqual(self.owned_submissions(teacher), [])

    def test_full_flow_stores_reports_and_review_gate_blocks_approval(self):
        owner = self.register_teacher("scan-owner")
        reviewer = self.register_teacher("scan-reviewer")
        self.reviewer_env(reviewer)
        self.patched_scan(upload=CLEAN_UPLOAD, review=report_for("review", "blocked", retire=("vulnerable", [
            {"path": "lib/x.js", "component": "handlebars", "version": "3.0.0", "severity": "high",
             "identifiers": ["CVE-2019-19919"]}])))
        status, submitted = self.submit(owner, "scan-flow-" + uuid.uuid4().hex[:8])
        self.assertIn(status, (200, 201), submitted)
        submission_id = submitted["id"]
        self.assertEqual(submitted["scan_status"], {"upload": "clean", "review": None})
        status, mine, _ = self.call("/api/games/submissions", cookie=owner["cookie"])
        self.assertEqual(status, 200, mine)
        self.assertEqual(mine["submissions"][0]["scan_status"]["upload"], "clean")
        status, blocked, _ = self.call(f"/api/games/submissions/{submission_id}/approve", "POST", {},
                                       cookie=reviewer["cookie"])
        self.assertEqual((status, blocked.get("code")), (409, "GAME_SCAN_BLOCKED"), blocked)
        self.assertEqual(self.owned_submissions(owner)[0].to_dict()["status"], "pending_review")
        self.patched_scan(upload=CLEAN_UPLOAD, review=report_for("review", "unavailable",
                                                                 guarddog=("unavailable", [])))
        status, down, _ = self.call(f"/api/games/submissions/{submission_id}/approve", "POST", {},
                                    cookie=reviewer["cookie"])
        self.assertEqual((status, down.get("code")), (503, "GAME_SCAN_UNAVAILABLE"), down)
        self.assertEqual(self.owned_submissions(owner)[0].to_dict()["status"], "pending_review")
        self.patched_scan(upload=CLEAN_UPLOAD, review=CLEAN_REVIEW)
        status, approved, _ = self.call(f"/api/games/submissions/{submission_id}/approve", "POST", {},
                                        cookie=reviewer["cookie"])
        self.assertEqual(status, 200, approved)
        self.assertEqual(approved["scan_status"], {"upload": "clean", "review": "clean"})
        self.assertEqual(approved["package"]["scan_report"]["review"]["verdict"], "clean")
        stored = self.owned_submissions(owner)[0].to_dict()
        self.assertEqual(stored["status"], "approved")
        self.assertEqual(stored["scan_report"]["review"]["tools"]["yara_x"]["status"], "warn")
        self.assertEqual(stored["scan_report"]["upload"]["verdict"], "clean")

    def test_direct_install_and_unsubmitted_share_are_scanned(self):
        teacher = self.register_teacher("scan-install")
        module_id = "scan-install-" + uuid.uuid4().hex[:8]
        self.patched_scan(upload=BLOCKED_UPLOAD)
        status, data, _ = self.install(teacher, signed_package(module_id))
        self.assertEqual((status, data.get("code")), (400, "GAME_SCAN_BLOCKED"), data)
        self.patched_scan(upload=CLEAN_UPLOAD)
        status, installed, _ = self.install(teacher, signed_package(module_id))
        self.assertEqual(status, 200, installed)
        install_id = installed.get("install_id") or installed.get("id")
        self.modules.append(install_id)
        self.patched_scan(upload=UNAVAILABLE)
        status, shared, _ = self.publish(teacher, install_id)
        self.assertEqual((status, shared.get("code")), (503, "GAME_SCAN_UNAVAILABLE"), shared)


if __name__ == "__main__":
    unittest.main()
