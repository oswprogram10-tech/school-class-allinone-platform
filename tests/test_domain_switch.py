"""thinkgrow.kr switch (domain plan 2026-12-08, D-2 and D-3a). Static checks only: no network."""
import json
from pathlib import Path
import re
import sys
import unittest
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import game_origin  # noqa: E402
from scripts.firebase_prepare import canonical_cloud_page  # noqa: E402
from scripts.public_origin import GAME_ORIGIN, LEGACY_HOSTS, OIDC_ISSUER, PUBLIC_ORIGIN  # noqa: E402

SHORT = {"/teacher": "교사용_프로그램/essay.html", "/student": "학생용_프로그램/essay.html",
         "/parent": "cloud/site/guardian.html", "/school": "cloud/site/school-admin.html",
         "/school/apply": "cloud/site/school-apply.html"}


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class PublicOriginTests(unittest.TestCase):
    def test_addresses(self):
        self.assertEqual(PUBLIC_ORIGIN, "https://thinkgrow.kr")
        self.assertEqual(GAME_ORIGIN, "https://play.thinkgrow.kr")
        self.assertEqual(OIDC_ISSUER, "https://thinkgrow.kr/api/oidc")
        self.assertEqual(LEGACY_HOSTS, ("schoolclassscorecheck.web.app", "schoolclassscorecheck.firebaseapp.com"))

    def test_old_hosts_go_to_the_same_path_on_the_public_address(self):
        page = canonical_cloud_page(b'<!doctype html><html><head><meta charset="utf-8"></head><body></body></html>').decode()
        script = re.search(r"<head><script>(.*?)</script>", page).group(1)
        self.assertEqual(script,
                         'if(location.hostname==="schoolclassscorecheck.web.app"||'
                         'location.hostname==="schoolclassscorecheck.firebaseapp.com")'
                         'location.replace("https://thinkgrow.kr"+location.pathname+location.search+location.hash);')
        # The new address itself never redirects (no loop).
        self.assertNotIn('location.hostname==="thinkgrow.kr"', page)
        # Wiki pages (/wiki/) get the same redirect as the app pages.
        self.assertIn('canonical_cloud_page(data) if name.endswith(".html") else data', read("scripts/firebase_prepare.py"))

    def test_release_tools_use_the_public_address(self):
        probe = read("scripts/live_school_signup_probe.py")
        self.assertNotIn("schoolclassscorecheck.web.app", probe)
        self.assertIn("from scripts.public_origin import PUBLIC_ORIGIN", probe)
        self.assertIn("--base-url https://thinkgrow.kr ", read("scripts/firebase_deploy.py"))
        for rel in ("scripts/verify_oidc_library_auth.py", "scripts/stage_app_identity_core.py",
                    "scripts/prepare_independent_app_services.py", "scripts/activate_independent_app_integration.py",
                    "tests/run_post_deploy_check.js", "tests/run_firebase_live.js"):
            self.assertNotIn("schoolclassscorecheck.web.app", read(rel), rel)


class GameOriginTests(unittest.TestCase):
    def test_games_load_from_the_connected_domain_and_only_the_new_app_address_may_frame_them(self):
        config = game_origin.load_config()
        self.assertEqual(game_origin.production_game_origin(config), GAME_ORIGIN)
        self.assertEqual(config["production"]["app_origins"][0], PUBLIC_ORIGIN)
        self.assertEqual(config["production"]["app_origins"], [PUBLIC_ORIGIN],
                         "old app hosts redirect to thinkgrow.kr, so only the new address may frame games (D-7)")
        csp = game_origin.game_hosting(json.loads(read("firebase.production.json")))["headers"][0]["headers"][0]["value"]
        self.assertIn("frame-ancestors https://thinkgrow.kr;", csp)
        self.assertNotIn("schoolclassscorecheck.web.app", csp)


class ShortEntranceTests(unittest.TestCase):
    def redirects(self, rel):
        return game_origin.app_hosting(json.loads(read(rel))).get("redirects", [])

    def test_hosting_redirects_each_short_path_to_an_existing_role_page(self):
        for rel in ("firebase.production.json", "cloud/firebase.json"):
            found = {}
            for rule in self.redirects(rel):
                if "regex" not in rule:
                    continue
                match = re.fullmatch(r"\^(/[a-z/]+)/\?\$", rule["regex"])
                self.assertTrue(match, rule)
                # 302 while D-3b may still move the role pages; a cached 301 would outlive that.
                self.assertEqual(rule["type"], 302, rule)
                self.assertTrue(rule["destination"].isascii(), "percent-encoded Location header")
                found[match.group(1)] = unquote(rule["destination"])
            self.assertEqual(set(found), set(SHORT), rel)
            for short, source in SHORT.items():
                self.assertTrue((ROOT / source).is_file(), source)
                self.assertEqual(found[short], "/" + source.removeprefix("cloud/site/"), (rel, short))
            for short in SHORT:
                pattern = re.compile("^" + short + "/?$")
                self.assertTrue(pattern.match(short) and pattern.match(short + "/"))
                self.assertFalse(pattern.match(short + "x"))
            self.assertFalse(re.match("^/school/?$", "/school/apply"))

    def test_local_preview_server_follows_the_short_entrances(self):
        # tests/run_firebase_preview.js serves the build through cloud.api_server, not Hosting.
        from cloud.api_server import preview_redirects
        rules = preview_redirects()
        for short, source in SHORT.items():
            for path in (short, short + "/"):
                hits = [(destination, status) for pattern, destination, status in rules if pattern.fullmatch(path)]
                self.assertEqual(len(hits), 1, path)
                self.assertEqual((unquote(hits[0][0]), hits[0][1]), ("/" + source.removeprefix("cloud/site/"), 302), path)
        self.assertFalse(any(pattern.fullmatch("/teacherx") for pattern, _, _ in rules))

    def test_landing_links_use_the_short_entrances(self):
        page = read("cloud/site/index.html")
        for href in ("/teacher", "/teacher#signup", "/student", "/parent", "/school", "/school/apply"):
            self.assertIn(f'href="{href}"', page)
        for old in ("교사용_프로그램/", "학생용_프로그램/", "guardian.html", "school-admin.html", "school-apply.html"):
            self.assertNotIn(old, page)

    def test_student_login_qr_uses_the_short_entrance(self):
        source = read("cloud/site/cloud-learning-ui.js")
        self.assertIn("return new URL('/student',base);", source)


if __name__ == "__main__":
    unittest.main()
