"""Privacy boundary, recovery snapshot, and real HTTP checks for cloud stage 1."""
import hashlib
from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from urllib.parse import quote

from cloud.api_server import ThreadingHTTPServer, handler_for
from cloud.config import Settings
from scripts.firebase_baseline import snapshot_database
from scripts.firebase_prepare import prepare, web_files

ROOT = Path(__file__).resolve().parents[1]


class FirebaseFoundationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / "dist").mkdir(exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(dir=ROOT / "dist")
        cls.output = Path(cls.temp.name) / "bundle"
        cls.build = prepare(ROOT, cls.output)
        cls.settings = Settings.load({})
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(cls.settings, cls.output / "hosting"))
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(timeout=5)
        cls.temp.cleanup()

    def request(self, path, method="GET", body=None, headers=None):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            request_headers = {"Content-Type": "application/json", **(headers or {})}
            connection.request(method, path, body, request_headers)
            response = connection.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            connection.close()

    def test_process_liveness_is_distinct_from_application_readiness(self):
        self.assertEqual(self.request("/healthz")[0], 200)
        self.assertEqual(self.request("/health")[0], 200)
        status, headers, body = self.request("/readyz")
        self.assertEqual(status, 503)
        self.assertFalse(json.loads(body)["ready"])
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_production_routes_never_leak_into_demo_configuration(self):
        from scripts.game_origin import app_hosting, game_hosting
        local_config = json.loads((ROOT / "cloud/firebase.json").read_text(encoding="utf-8"))
        production_config = json.loads((ROOT / "firebase.production.json").read_text(encoding="utf-8"))
        local, production = app_hosting(local_config), app_hosting(production_config)
        self.assertFalse(local.get("rewrites"))
        self.assertEqual(production["site"], "schoolclassscorecheck")
        self.assertEqual((ROOT / production["public"]).resolve(),
                         (ROOT / "cloud" / local["public"]).resolve())
        # The game site serves static files; production forwards only uploaded game content
        # (/api/games/*/content/**) to the same Cloud Run service as the app's /api/**. Same build output.
        local_games, production_games = game_hosting(local_config), game_hosting(production_config)
        for games in (local_games, production_games):
            self.assertFalse(games.get("redirects"))
        self.assertFalse(local_games.get("rewrites"))
        api_run = next(r["run"] for r in production["rewrites"] if r["source"] == "/api/**")
        self.assertEqual(production_games["rewrites"],
                         [{"source": "/api/games/*/content/**", "run": api_run}])
        self.assertEqual((ROOT / production_games["public"]).resolve(),
                         (ROOT / "cloud" / local_games["public"]).resolve())
        rewrites = production["rewrites"]
        # The offline device API is a separate service; its route must precede the /api/** catch-all.
        self.assertEqual(rewrites[0], {"source": "/api/offline/**",
                                       "run": {"serviceId": "thinkgrow-offline-api", "region": "us-central1"}})
        for rewrite in rewrites[1:]:
            self.assertEqual(rewrite["run"], {"serviceId": "think-grow-api", "region": "us-central1"})

    def test_login_requires_origin_and_unimplemented_data_routes_stay_closed(self):
        for path in ("/api/essay/register", "/api/essay/login"):
            status, _, body = self.request(path, "POST", '{"login":"synthetic"}')
            self.assertEqual(status, 403)
            self.assertEqual(json.loads(body)["code"], "ORIGIN_REJECTED")
        status, _, body = self.request("/api/essay/save", "POST", '{"login":"synthetic"}')
        self.assertEqual(status, 503)
        self.assertEqual(json.loads(body)["code"], "CLOUD_DATA_MIGRATION_PENDING")
        status, _, body = self.request("/api/games/start", "POST", '{"login":"synthetic"}',
                                       {"Origin": self.settings.public_origin})
        self.assertEqual(status, 503)
        self.assertEqual(json.loads(body)["code"], "CLOUD_MIGRATION_PENDING")
        status, _, body = self.request("/api/essay/game-modules")
        self.assertEqual(status, 503)
        self.assertEqual(json.loads(body)["code"], "CLOUD_DATA_MIGRATION_PENDING")

    def test_public_signup_routes_require_the_expected_origin(self):
        for path in ("/api/essay/signup-school-preview", "/api/essay/join-requests",
                     "/api/essay/join-requests/status", "/api/essay/join-requests/withdraw"):
            status, _, body = self.request(path, "POST", "{}", {"Origin": "https://unexpected.invalid"})
            self.assertEqual(status, 403, path)
            self.assertEqual(json.loads(body)["code"], "ORIGIN_REJECTED")

    def test_private_files_traversal_and_listing_are_not_served(self):
        for path in ("/.env", "/cloud/config.py", "/%2e%2e/version.json", "/%5c..%5cversion.json", "/api/../.env"):
            self.assertEqual(self.request(path)[0], 404, path)
        status, _, body = self.request("/")
        self.assertEqual(status, 200)
        # The root now serves the public home page; the teacher login app is
        # reachable from it (D-3a short entrance, a Hosting redirect) and still served at its own path.
        self.assertIn(b'id="hero-title"', body)
        self.assertIn(b'href="/teacher"', body)
        self.assertIn(b'href="/student"', body)
        status, _, body = self.request(quote("/teacher/essay.html"))
        self.assertEqual(status, 200)
        self.assertIn(b'id="login-form"', body)
        self.assertNotIn("로그인 화면으로 이동하고 있습니다".encode(), body)
        # D3B-2: an old Korean role address (as the browser sends it) is redirected to the new path.
        status, headers, _ = self.request(quote("/학생용_프로그램/sub/dir/y.js") + "?a=1")
        self.assertEqual((status, headers["Location"]), (302, "/student/sub/dir/y.js?a=1"))

    def test_build_has_no_old_role_folder_names(self):
        from scripts.firebase_prepare import ROLE_OLD_NAMES
        hosting = self.output / "hosting"
        for path in hosting.rglob("*"):
            relative = path.relative_to(hosting).as_posix()
            self.assertFalse(any(old.decode() in relative for old in ROLE_OLD_NAMES), relative)
            if path.is_file():
                data = path.read_bytes()
                self.assertFalse(any(old in data for old in ROLE_OLD_NAMES), relative)
        for name in ("teacher/essay.html", "student/essay.html", "teacher/essay-app.js",
                     "student/essay-app.js", "student/sw.js"):
            self.assertTrue((hosting / name).is_file(), name)
        self.assertFalse((hosting / "교사용_프로그램").exists() or (hosting / "학생용_프로그램").exists())

    def test_built_artifact_excludes_server_files_manifests_and_credentials(self):
        manifest = json.loads((self.output / "build-manifest.json").read_text(encoding="utf-8"))
        names = {entry["path"] for entry in manifest["files"]}
        self.assertIn("student/essay-app.js", names)
        self.assertIn("teacher/essay-app.js", names)
        self.assertIn("cloud-signup-ui.js", names)
        self.assertIn("email-verification.html", names)
        self.assertIn("email-verification.js", names)
        self.assertIn("cloud-email-verification-ui.js", names)
        teacher_bundle = (self.output / "hosting/teacher/essay-app.js").read_bytes()
        student_bundle = (self.output / "hosting/student/essay-app.js").read_bytes()
        self.assertIn(b"/cloud-email-verification-ui.js", teacher_bundle)
        self.assertNotIn(b"/cloud-email-verification-ui.js", student_bundle)
        self.assertIn("game-content-teacher.html", names)
        self.assertIn("game-content-student.html", names)
        self.assertIn("inquiry-pdf-viewer.html", names)
        self.assertIn("vendor/pdfjs/pdf.worker.mjs", names)
        self.assertIn("vendor/pdfjs/LICENSE.txt", names)
        self.assertNotIn("vendor/pdfjs/PROVENANCE.json", names)
        for folder in ("student", "teacher"):
            source = (self.output / "hosting" / folder / "inquiry.js").read_text(encoding="utf-8")
            self.assertIn("pdfFrame.src = `/inquiry-pdf-viewer.html?file_id=", source)
        # The teacher inquiry screen now ships inside the teacher bundle (X5a) and is patched there too.
        self.assertIn(b"/inquiry-pdf-viewer.html?file_id=", teacher_bundle)
        self.assertNotIn(b"pdfFrame.src = `/api/inquiry/file-download", teacher_bundle)
        self.assertNotIn(b"inq-activitiesSection", student_bundle)
        self.assertIn(b"inq-activitiesSection", teacher_bundle)
        # X5b: the online vote screen is teacher-only and never reaches the student bundle.
        self.assertIn(b"ThinkGrowVoteUi = {rouletteTargetAngle", teacher_bundle)
        self.assertNotIn(b"/cloud-vote-ui.js", student_bundle)
        self.assertNotIn(b"ThinkGrowVoteUi = {rouletteTargetAngle", student_bundle)
        self.assertNotIn("teacher/game-content.html", names)
        self.assertNotIn("teacher/game-content.js", names)
        self.assertNotIn("student/game-content.html", names)
        self.assertNotIn("student/game-content.js", names)
        self.assertFalse(any(name.endswith((".py", ".db", ".sqlite", "server.js", "manifest.json")) for name in names))
        self.assertFalse(any("node_modules" in name or name.startswith("서버/") for name in names))
        self.assertFalse(manifest["production_ready"])

    def test_student_service_worker_ships_and_is_registered(self):
        manifest = json.loads((self.output / "build-manifest.json").read_text(encoding="utf-8"))
        names = {entry["path"] for entry in manifest["files"]}
        self.assertIn("student/sw.js", names)
        worker = (self.output / "hosting" / "student" / "sw.js").read_text(encoding="utf-8")
        for asset in ("essay.html", "essay-app.js", "essay.css", "help-request-widget.js"):
            self.assertIn(asset, worker)
        student = (self.output / "hosting" / "student" / "essay.html").read_text(encoding="utf-8")
        self.assertIn("'serviceWorker' in navigator", student)
        self.assertIn("register('./sw.js')", student)
        teacher = (self.output / "hosting" / "teacher" / "essay.html").read_text(encoding="utf-8")
        self.assertNotIn("serviceWorker", teacher)

    def test_student_page_keeps_the_split_old_path_for_the_worker_cleanup(self):
        # D3B-4: the two-piece name survives the build rewrite, so the cleanup still targets the old path.
        student = (self.output / "hosting" / "student" / "essay.html").read_text(encoding="utf-8")
        self.assertIn("encodeURI('학생용' + '_프로그램')", student)

    def test_login_screen_split_preserves_teacher_and_student_cloud_flows(self):
        teacher = (self.output / "hosting" / "teacher" / "essay.html").read_text(encoding="utf-8")
        student = (self.output / "hosting" / "student" / "essay.html").read_text(encoding="utf-8")
        for page in (teacher, student):
            self.assertIn('class="login-shell"', page)
            self.assertIn('class="login-story"', page)
            self.assertIn('class="login-panel"', page)
            self.assertIn('id="auth-boot"', page)
            self.assertIn('id="login-form"', page)
        self.assertIn('id="cloud-signup-ui"', teacher)
        self.assertIn('id="recovery-form"', teacher)
        self.assertNotIn('id="register-form"', teacher)
        self.assertIn("교사 이메일과 비밀번호로 로그인합니다", teacher)
        self.assertNotIn("교사용 온라인 배움터입니다", teacher)
        self.assertIn('name="login" type="email"', teacher)
        self.assertIn('<form id="login-form" method="post">', student)
        self.assertNotIn('<form id="login-form" method="post" hidden>', student)
        self.assertNotIn('id="register-form"', student)
        self.assertNotIn('id="recovery-form"', student)
        self.assertIn("학생 ID와 숫자 접속 코드", student)
        self.assertIn('inputmode="numeric" pattern="[0-9]{6}"', student)
        self.assertIn('required maxlength="6"', student)
        bundle = (self.output / "hosting" / "teacher" / "essay-app.js").read_text(encoding="utf-8")
        self.assertIn("finishLoginView", bundle)
        self.assertIn("auth-leaving", bundle)
        self.assertIn("start({animateLogin:true,focusAfter:true})", bundle)
        self.assertIn("login-panel-inner", bundle)
        self.assertIn("email-verification-link", bundle)

    def test_home_entry_and_teacher_navigation_resolve_to_hosted_pages(self):
        # The Hosting root is the public home page and links to both apps
        # without proxying them through itself.
        root_page = (self.output / "hosting" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="hero-title"', root_page)
        # D-3a: short entrances; firebase.production.json redirects them to the role pages.
        self.assertIn('href="/teacher"', root_page)
        self.assertIn('href="/student"', root_page)
        self.assertIn("online-scope.html", root_page)
        # LAND-2 removed the operator login link from the public home page.
        self.assertNotIn("thinkgrow-admin-schoolclassscorecheck.web.app", root_page)
        self.assertNotIn('id="login-form"', root_page)
        teacher_page = (self.output / "hosting" / "teacher" / "essay.html").read_text(encoding="utf-8")
        self.assertIn('id="primary-nav"', teacher_page)
        self.assertIn('id="brand-home"', teacher_page)
        self.assertTrue((self.output / "hosting" / "cloud-games.html").is_file())
        game_page = (self.output / "hosting" / "cloud-games.html").read_text(encoding="utf-8")
        for asset in ("cloud-games.css", "cloud-games-ui.js"):
            self.assertIn("/" + asset, game_page)
            self.assertTrue((self.output / "hosting" / asset).is_file())
        self.assertNotIn('id="cloud-game-link" href="game-hub.html"', teacher_page)
        self.assertIn('id="cloud-signup-ui"', teacher_page)
        self.assertNotIn('id="register-form"', teacher_page)
        self.assertNotIn('name="signup_invite"', teacher_page)
        teacher_bundle = (self.output / "hosting" / "teacher" / "essay-app.js").read_text(encoding="utf-8")
        self.assertIn("cloud-game-link", teacher_bundle)
        self.assertIn("/cloud-games.html", teacher_bundle)
        self.assertIn("THINK_GROW_CLOUD_GAME_LINKS=true", teacher_bundle)
        # The installed-version marketplace drives the LAN installer; online uses /marketplace.html.
        self.assertIn("marketplace-link", teacher_bundle)
        self.assertFalse((self.output / "hosting" / "teacher" / "local-marketplace.html").exists())
        self.assertFalse((self.output / "hosting" / "teacher" / "local-marketplace.js").exists())
        for endpoint in ("signup-school-preview", "join-requests/status", "join-requests/withdraw"):
            self.assertIn(endpoint, teacher_bundle)

    def test_site_pages_are_exported_to_the_new_paths_only(self):
        # D3B-7: sources keep their names; the Hosting result has /parent/, /school/, /school/apply/.
        hosting = self.output / "hosting"
        for page in ("parent/index.html", "school/index.html", "school/apply/index.html"):
            self.assertTrue((hosting / page).is_file(), page)
        for old in ("guardian.html", "school-admin.html", "school-apply.html"):
            self.assertFalse((hosting / old).exists(), old)
        self.assertIn("/guardian.js", (hosting / "parent/index.html").read_text(encoding="utf-8"))
        self.assertIn('href="/school/apply/"', (hosting / "school/index.html").read_text(encoding="utf-8"))
        # The preview server answers the trailing-slash address with the folder's index.html
        # and the old address with a redirect that keeps the query.
        for path, marker in (("/parent/", b"guardian.js"), ("/school/", b"school-admin.js"), ("/school/apply/", b"school-apply.js")):
            status, headers, body = self.request(path)
            self.assertEqual(status, 200, path)
            self.assertIn(marker, body, path)
        status, headers, _ = self.request("/guardian.html?invite=INV-1")
        self.assertEqual((status, headers.get("Location")), (302, "/parent/?invite=INV-1"))

    def test_hosted_inquiry_upload_uses_supported_json_transport(self):
        source = (self.output / "hosting" / "student" / "inquiry.js").read_text(encoding="utf-8")
        self.assertIn("file_base64: base64", source)
        self.assertIn("xhr.setRequestHeader('Content-Type', 'application/json')", source)
        self.assertIn("xhr.send(payload)", source)
        self.assertNotIn("xhr.send(file)", source)

    def test_public_build_rejects_unmanaged_files_in_previous_output(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "dist") as temp:
            output = Path(temp) / "bundle"
            prepare(ROOT, output)
            (output / "hosting/accidental-private.txt").write_text("synthetic secret", encoding="utf-8")
            with self.assertRaises(ValueError):
                prepare(ROOT, output)

    def test_public_asset_selection_excludes_local_files(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "dist") as temp:
            root = Path(temp)
            for name in ("index.html", "server.js", ".env", "private.sqlite3", "manifest.json"):
                (root / name).write_text("synthetic", encoding="utf-8")
            self.assertEqual([relative.as_posix() for _, relative in web_files(root)], ["index.html"])

    def test_snapshot_is_consistent_and_never_modifies_or_overwrites_source(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "dist") as temp:
            source, target = Path(temp) / "source.sqlite3", Path(temp) / "copy.sqlite3"
            with closing(sqlite3.connect(source)) as db:
                with db:
                    db.execute("CREATE TABLE answers(id TEXT PRIMARY KEY, body TEXT)")
                    db.execute("INSERT INTO answers VALUES ('synthetic', 'kept')")
            before = hashlib.sha256(source.read_bytes()).hexdigest()
            result = snapshot_database(source, target)
            self.assertEqual(result["table_counts"], {"answers": 1})
            self.assertEqual(before, hashlib.sha256(source.read_bytes()).hexdigest())
            with closing(sqlite3.connect(target)) as db:
                self.assertEqual(db.execute("SELECT body FROM answers").fetchone()[0], "kept")
            with self.assertRaises(FileExistsError):
                snapshot_database(source, target)

    def test_real_cloud_and_demo_configuration_cannot_be_mixed(self):
        with self.assertRaises(ValueError):
            handler_for(self.settings, ROOT)
        for env in ({"GCLOUD_PROJECT": "live-school-project"}, {"FIRESTORE_EMULATOR_HOST": "remote.invalid:8080"},
                    {"THINKGROW_ENV": "cloud", "GCLOUD_PROJECT": "live-school-project", "THINKGROW_PUBLIC_ORIGIN": "https://example.invalid", "FIREBASE_AUTH_EMULATOR_HOST": "127.0.0.1:9099"},
                    {"THINKGROW_ENV": "cloud", "GCLOUD_PROJECT": "live-school-project", "THINKGROW_PUBLIC_ORIGIN": "http://example.invalid"}):
            with self.assertRaises(ValueError):
                Settings.load(env)
        settings = Settings.load({"THINKGROW_ENV": "cloud", "GCLOUD_PROJECT": "live-school-project",
                                 "THINKGROW_PUBLIC_ORIGIN": "https://example.invalid",
                                 "THINKGROW_ADMIN_API_URL": "https://admin.example.invalid"})
        with self.assertRaises(ValueError):
            handler_for(settings, self.output)


if __name__ == "__main__":
    unittest.main()
