"""GAME-TP: games-repository manifests (no ``runtime`` block, top-level ``entry``) and
inline-script refusal at submit/install time.

Pure unit tests always run; the emulator tests go through the real HTTP routes and are
skipped unless the demo emulators are on.
"""
import base64
import io
import json
import os
import sys
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import uuid
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cloud.game_package import inline_script_findings, package_inline_script_findings
from cloud.game_routes import game_content_headers
from cloud.game_service import _manifest_runtime, GameService
from cloud.identity import IdentityError

from cloud import game_package
from game_emulator_fixture import TEST_KEY_ID, TEST_SEED, TEST_TRUSTED_KEYS
try:
    from game_signing import create_package_signature
except ImportError:
    from tests.game_signing import create_package_signature
import test_firebase_game_submissions as submissions_module

ROOT = Path(__file__).resolve().parents[1]

EMULATOR_SETTINGS = submissions_module.EMULATOR_SETTINGS
EMULATOR_REASON = submissions_module.EMULATOR_REASON


class ManifestRuntimeTests(unittest.TestCase):
    def test_no_runtime_with_entry_is_static(self):
        self.assertEqual(_manifest_runtime({"entry": "game.html"}),
                         {"type": "static", "entry_file": "game.html"})

    def test_no_runtime_no_entry_defaults_to_index(self):
        self.assertEqual(_manifest_runtime({}), {"type": "static", "entry_file": "index.html"})
        self.assertEqual(_manifest_runtime({"runtime": None})["entry_file"], "index.html")

    def test_runtime_entry_file_only(self):
        self.assertEqual(_manifest_runtime({"runtime": {"type": "static", "entry_file": "a/b.html"}}),
                         {"type": "static", "entry_file": "a/b.html"})

    def test_matching_entries_pass_after_normalising(self):
        result = _manifest_runtime({"runtime": {"type": "static", "entry_file": "/a\\b.html"},
                                    "entry": "a/b.html"})
        self.assertEqual(result["entry_file"], "a/b.html")

    def test_different_entries_are_refused(self):
        with self.assertRaises(IdentityError) as raised:
            _manifest_runtime({"runtime": {"type": "static", "entry_file": "a.html"}, "entry": "b.html"})
        self.assertEqual((raised.exception.status, raised.exception.code), (400, "INVALID_ENTRY_FILE"))

    def test_non_string_entry_is_refused(self):
        for manifest in ({"entry": 3}, {"runtime": {"entry_file": ["x"]}}):
            with self.assertRaises(IdentityError) as raised:
                _manifest_runtime(manifest)
            self.assertEqual(raised.exception.code, "INVALID_ENTRY_FILE")

    def test_runtime_that_is_not_an_object_is_refused(self):
        for runtime in ("static", ["static"], 1):
            with self.assertRaises(IdentityError) as raised:
                _manifest_runtime({"runtime": runtime})
            self.assertEqual((raised.exception.status, raised.exception.code), (400, "INVALID_MANIFEST"))

    def test_server_type_is_reported_so_submission_refuses_it(self):
        self.assertEqual(_manifest_runtime({"runtime": {"type": "server"}})["type"], "server")
        service = GameService.__new__(GameService)
        manifest = {"id": "srv-game", "name": "x", "version": "1.0.0", "runtime": {"type": "server"}}
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("manifest.json", json.dumps(manifest))
            archive.writestr("index.html", "<h1>x</h1>")
        service.trusted_keys = {}
        with self.assertRaises(IdentityError) as raised:
            service._inspect_submission_bytes(buffer.getvalue())
        self.assertEqual((raised.exception.status, raised.exception.code), (400, "UNSUPPORTED_RUNTIME_TYPE"))


class InlineScriptFindingTests(unittest.TestCase):
    def found(self, html, path="index.html"):
        return inline_script_findings(path, html.encode("utf-8"))

    def test_problems(self):
        for html in (
            "<script>alert(1)</script>",
            "<SCRIPT type='text/javascript'>x=1</SCRIPT>",
            "<button onclick='go()'>a</button>",
            "<body onLoad=\"x()\">",
            "<a href=\"javascript:alert(1)\">a</a>",
            "<a href=\"  JaVa\tScRiPt:alert(1)\">a</a>",
            "<form action='javascript:x()'></form>",
            "<button formaction='javascript:x()'>a</button>",
            "<script type='text/plain-but-run'>x()</script>",
        ):
            self.assertTrue(self.found(html), html)

    def test_clean_files_pass(self):
        for html in (
            "<script src='a.js'></script>",
            "<script src=\"a.js\" defer></script>",
            "<script type='application/json'>{\"a\": 1}</script>",
            "<script type='application/ld+json'>{\"a\": 1}</script>",
            "<script type=\"module\" src=\"m.js\"></script>",
            "<script></script>",
            "<script>   \n </script>",
            "<a href='https://example.org'>x</a><p>onclick text</p>",
        ):
            self.assertEqual(self.found(html), [], html)

    def test_only_html_files_are_inspected(self):
        self.assertEqual(inline_script_findings("a.js", b"<script>alert(1)</script>"), [])
        self.assertTrue(inline_script_findings("sub/A.HTM", b"<script>alert(1)</script>"))

    def test_bom_and_bad_bytes_do_not_crash(self):
        self.assertTrue(inline_script_findings("a.html", b"\xef\xbb\xbf<script>x()</script>"))
        self.assertTrue(inline_script_findings("a.html", b"\xff\xfe<script>x()</script>"))

    def test_parser_failure_is_a_finding(self):
        from unittest import mock
        from cloud import game_package
        with mock.patch.object(game_package._InlineScriptParser, "feed", side_effect=RuntimeError("x")):
            self.assertTrue(inline_script_findings("a.html", b"<p>x</p>"))

    def test_package_scan_reads_every_html_in_the_zip(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("index.html", "<script src='a.js'></script>")
            archive.writestr("sub/page.html", "<div onclick='x()'></div>")
            archive.writestr("a.js", "alert(1)")
        result = package_inline_script_findings(buffer.getvalue())
        self.assertEqual([path for path, _ in result], ["sub/page.html"])


def bare_package(module_id, index_html, version="1.0.0", extra=None):
    """Games-repository shape: top-level ``entry``, list ``permissions``, no ``runtime``."""
    manifest = {"id": module_id, "name": f"합성 저장소 게임 {module_id}", "version": version,
                "entry": "index.html", "sdk": "1", "permissions": ["result", "progress", "save"],
                "author": "합성 제작자", "description": "저장소 형식 시험", "category": "예제"}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(zipfile.ZipInfo("manifest.json", date_time=(1980, 1, 1, 0, 0, 0)),
                         json.dumps(manifest, ensure_ascii=False))
        archive.writestr("index.html", index_html)
        archive.writestr("game.js", "window.tpSynthetic = true;")
        for name, content in (extra or {}).items():
            archive.writestr(name, content)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def signed_package(module_id, index_html):
    """The bare package plus a package.sig from the synthetic test key."""
    raw = base64.b64decode(bare_package(module_id, index_html))
    with tempfile.TemporaryDirectory(dir=ROOT) as folder_name:
        folder = Path(folder_name)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            archive.extractall(folder)
        create_package_signature(folder, TEST_SEED, TEST_KEY_ID)
        signature = (folder / "package.sig").read_text(encoding="utf-8")
    buffer = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as source, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as target:
        for info in source.infolist():
            target.writestr(info, source.read(info))
        target.writestr("package.sig", signature)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


GOOD_HTML = "<!doctype html><h1>tp</h1><script src='game.js'></script>"


@unittest.skipUnless(EMULATOR_SETTINGS is not None, EMULATOR_REASON)
class GameTpEmulatorTests(submissions_module.GameSubmissionEmulatorTests):
    def install(self, teacher, package_base64):
        return self.call("/api/games/install", "POST", {"package_base64": package_base64},
                         cookie=teacher["cookie"])

    def test_games_repository_manifest_goes_through_submit_approve_install_and_content(self):
        owner = self.register_teacher("tp-owner")
        reviewer = self.register_teacher("tp-reviewer")
        self.set_reviewer(reviewer)
        source = f"tp-{uuid.uuid4().hex[:10]}"
        status, created, _ = self.submit(owner, bare_package(source, GOOD_HTML))
        self.assertEqual(status, 200, created)
        submission_id = created["id"]
        self.submissions.append(submission_id)
        status, approved, _ = self.call(f"/api/games/submissions/{submission_id}/approve", "POST", {},
                                        cookie=reviewer["cookie"])
        self.assertEqual(status, 200, approved)
        status, installed, _ = self.install_submission(owner, submission_id)
        self.assertEqual(status, 200, installed)
        install_id = installed["module_id"]
        self.modules.append(install_id)

        from cloud.identity import IdentityService
        db = IdentityService(self.settings).db
        versions = list(db.collection("gameVersions").where(
            "submission_id", "==", submission_id).stream())
        self.assertEqual(len(versions), 1)
        version = versions[0].to_dict()
        self.assertEqual((version["sdk_major"], version["sdk_permissions"]),
                         (1, ["result", "progress", "save"]))
        self.assertEqual(version["entry_file"], "index.html")

        room = self.create_class(owner)
        status, grant, _ = self.call(f"/api/games/{install_id}/content-grant", "POST",
                                     {"class_id": room["id"]}, cookie=owner["cookie"])
        self.assertEqual(status, 200, grant)
        status, body, headers = self.call(grant["path"])
        self.assertEqual(status, 200)
        self.assertIn(b"tp", body)
        csp = headers["Content-Security-Policy"]
        self.assertEqual(csp, dict(game_content_headers(self.settings.public_origin))["Content-Security-Policy"])
        self.assertIn("script-src 'self';", csp)
        self.assertNotIn("unsafe-inline", [p for p in csp.split(";") if "script-src" in p][0])
        self.assertIn("connect-src 'none'", csp)
        self.assertIn(f"frame-ancestors {self.settings.public_origin};", csp)
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Access-Control-Allow-Origin"], "*")
        status, _, js_headers = self.call(grant["path"].rsplit("/", 1)[0] + "/game.js")
        self.assertEqual(status, 200)
        self.assertEqual(js_headers["Content-Security-Policy"], csp)

    def test_inline_script_package_is_refused_at_submission_and_direct_install(self):
        owner = self.register_teacher("tp-inline")
        source = f"tp-inline-{uuid.uuid4().hex[:10]}"
        for html in ("<h1>x</h1><script>alert(1)</script>",
                     "<button onclick='go()'>x</button>",
                     "<a href='javascript:go()'>x</a>"):
            status, refused, _ = self.submit(owner, bare_package(source, html))
            self.assertEqual(status, 400, refused)
            self.assertEqual(refused.get("code"), "INLINE_SCRIPT_NOT_ALLOWED", refused)
            self.assertIn("index.html", refused.get("error", "") + refused.get("message", ""))
        # A direct install needs a trusted signature, so sign the package for this check.
        with mock.patch.object(game_package, "TRUSTED_PACKAGE_SIGNING_KEYS", TEST_TRUSTED_KEYS):
            status, refused, _ = self.install(owner, signed_package(source, "<script>x()</script>"))
            self.assertEqual(status, 400, refused)
            self.assertEqual(refused.get("code"), "INLINE_SCRIPT_NOT_ALLOWED")
            status, installed, _ = self.install(owner, signed_package(source, GOOD_HTML))
            self.assertEqual(status, 200, installed)
            self.modules.append(installed["module_id"])
        status, nested, _ = self.submit(owner, bare_package(
            source, GOOD_HTML, extra={"sub/page.html": "<p onclick='x()'>"}))
        self.assertEqual((status, nested.get("code")), (400, "INLINE_SCRIPT_NOT_ALLOWED"))

    def test_mismatched_entry_and_server_runtime_are_refused_through_the_route(self):
        owner = self.register_teacher("tp-entry")
        source = f"tp-entry-{uuid.uuid4().hex[:10]}"
        manifest = {"id": source, "name": "x", "version": "1.0.0", "entry": "a.html",
                    "runtime": {"type": "static", "entry_file": "b.html"}}
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("manifest.json", json.dumps(manifest))
            archive.writestr("a.html", "<h1>a</h1>")
            archive.writestr("b.html", "<h1>b</h1>")
        status, refused, _ = self.submit(owner, base64.b64encode(buffer.getvalue()).decode("ascii"))
        self.assertEqual((status, refused.get("code")), (400, "INVALID_ENTRY_FILE"))


if __name__ == "__main__":
    unittest.main()
