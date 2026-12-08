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

# short entrance -> (source file on disk, path of the Hosting result it must lead to)
SHORT = {"/teacher": ("교사용_프로그램/essay.html", "/teacher/essay.html"),
         "/student": ("학생용_프로그램/essay.html", "/student/essay.html"),
         "/parent": ("cloud/site/guardian.html", "/parent/"),
         "/school": ("cloud/site/school-admin.html", "/school/"),
         "/school/apply": ("cloud/site/school-apply.html", "/school/apply/")}
# D3B-7: old page addresses of the three site pages -> new address (302, after the short entrances)
OLD_PAGES = {"/guardian.html": "/parent/", "/school-admin.html": "/school/", "/school-apply.html": "/school/apply/"}
SITE_EXPORT = ("parent/index.html", "school/index.html", "school/apply/index.html")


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
            old_pages = {}
            old_roles = []
            order = []
            for rule in self.redirects(rel):
                if "regex" not in rule:
                    continue
                self.assertEqual(rule["type"], 302, rule)
                self.assertTrue(rule["destination"].isascii(), "percent-encoded Location header")
                match = re.fullmatch(r"\^(/[a-z/]+)\$|\^(/[a-z/]+)/\?\$", rule["regex"])
                if match:
                    path = match.group(1) or match.group(2)
                    found[path] = unquote(rule["destination"])
                    order.append(("short", path))
                    continue
                if "교사용_프로그램" in rule["regex"] or "학생용_프로그램" in rule["regex"]:
                    old_roles.append(rule)
                    order.append(("role", rule["regex"]))
                    continue
                old = re.fullmatch(r"\^(/[a-z-]+)\\\.html\$", rule["regex"])
                self.assertTrue(old, rule)
                old_pages[old.group(1) + ".html"] = rule["destination"]
                order.append(("old", old.group(1)))
            self.assertEqual(set(found), set(SHORT), rel)
            for short, (source, destination) in SHORT.items():
                self.assertTrue((ROOT / source).is_file(), source)
                self.assertEqual(found[short], destination, (rel, short))
            self.assertEqual(old_pages, OLD_PAGES, rel)
            # D3B-2: four old role-folder rules (folder only, folder + rest, per role), all 302, ASCII target.
            self.assertEqual(len(old_roles), 4, rel)
            for rule in old_roles:
                self.assertEqual(rule["type"], 302)
                self.assertTrue(rule["destination"].isascii())
            self.assertEqual(sorted(rule["destination"] for rule in old_roles),
                             ["/student/:rest", "/student/essay.html", "/teacher/:rest", "/teacher/essay.html"])
            kinds = [kind for kind, _ in order]
            self.assertEqual(kinds, sorted(kinds, key=lambda kind: kind != "short"),
                             "old addresses come after the short entrances")
            group = "?P<rest>" if rel == "firebase.production.json" else "?<rest>"
            for rule in old_roles:
                if rule["destination"].endswith(":rest"):
                    self.assertIn("(" + group + ".+)", rule["regex"], rel)
                else:
                    self.assertNotIn("rest", rule["regex"])
            # Short entrances to the new site pages never match the trailing-slash address (no redirect loop).
            for short in ("/parent", "/school", "/school/apply"):
                pattern = re.compile("^" + short + "$")
                self.assertTrue(pattern.match(short))
                self.assertFalse(pattern.match(short + "/"), short)
                self.assertFalse(pattern.match(short + "x"))
            for short in ("/teacher", "/student"):
                pattern = re.compile("^" + short + "/?$")
                self.assertTrue(pattern.match(short) and pattern.match(short + "/"))
                self.assertFalse(pattern.match(short + "x"))
            self.assertFalse(re.match("^/school$", "/school/apply"))

    def test_local_preview_server_follows_the_short_entrances(self):
        # tests/run_firebase_preview.js serves the build through cloud.api_server, not Hosting.
        from cloud.api_server import preview_redirects
        rules = preview_redirects()
        for short, (source, destination) in SHORT.items():
            paths = (short, short + "/") if short in ("/teacher", "/student") else (short,)
            for path in paths:
                hits = [(target, status) for pattern, target, status in rules if pattern.fullmatch(path)]
                self.assertEqual(len(hits), 1, path)
                self.assertEqual((unquote(hits[0][0]), hits[0][1]), (destination, 302), path)
        for old, new in OLD_PAGES.items():
            hits = [(target, status) for pattern, target, status in rules if pattern.fullmatch(old)]
            self.assertEqual(hits, [(new, 302)], old)
        # The new addresses are served as files, not redirected again.
        for path in ("/parent/", "/school/", "/school/apply/"):
            self.assertFalse(any(pattern.fullmatch(path) for pattern, _, _ in rules), path)
        self.assertFalse(any(pattern.fullmatch("/teacherx") for pattern, _, _ in rules))

    def test_old_role_rules_differ_between_production_and_local_only_by_the_group_syntax(self):
        def role_rules(rel):
            return [rule for rule in self.redirects(rel) if "프로그램" in rule.get("regex", "")]
        production, local = role_rules("firebase.production.json"), role_rules("cloud/firebase.json")
        self.assertEqual(len(production), 4)
        self.assertTrue(all("(?P<rest>" in rule["regex"] for rule in production if ":rest" in rule["destination"]))
        self.assertFalse(any("(?P<" in rule["regex"] for rule in local))
        normalized = [{**rule, "regex": re.sub(r"\(\?<(?=[A-Za-z_])", "(?P<", rule["regex"])} for rule in local]
        self.assertEqual(normalized, production)
        for rule in production:
            for name in re.findall(r":([A-Za-z_]+)", rule["destination"]):
                self.assertIn("(?P<" + name + ">", rule["regex"])

    def test_preview_redirects_old_role_addresses_to_the_new_paths(self):
        from cloud.api_server import preview_redirects
        from urllib.parse import quote
        rules = preview_redirects()
        cases = {"/교사용_프로그램/essay.html": "/teacher/essay.html",
                 "/학생용_프로그램/lesson-entry.html": "/student/lesson-entry.html",
                 "/학생용_프로그램/vendor/three/three.module.min.js": "/student/vendor/three/three.module.min.js",
                 "/교사용_프로그램/": "/teacher/essay.html", "/교사용_프로그램": "/teacher/essay.html",
                 "/학생용_프로그램/한글 파일.js": "/student/" + quote("한글 파일.js")}
        for path, expected in cases.items():
            hits = [(pattern, target) for pattern, target, _ in rules if pattern.fullmatch(path)]
            self.assertEqual(len(hits), 1, path)
            pattern, target = hits[0]
            match = pattern.fullmatch(path)
            for group, value in match.groupdict().items():
                target = target.replace(":" + group, quote(value, safe="/"))
            self.assertEqual(target, expected, path)
        self.assertFalse(any(pattern.fullmatch("/교사용_프로그램x") for pattern, _, _ in rules))

    def test_ascii_role_paths_rewrites_names_and_the_build_refuses_leftovers(self):
        from scripts.firebase_prepare import ascii_role_paths, check_no_old_role_names
        data = ("a=/교사용_프로그램/x.js b=/%EA%B5%90%EC%82%AC%EC%9A%A9_%ED%94%84%EB%A1%9C%EA%B7%B8%EB%9E%A8/y "
                "c=/%ed%95%99%ec%83%9d%ec%9a%a9_%ed%94%84%eb%a1%9c%ea%b7%b8%eb%9e%a8/z "
                "re=/^\\/학생용_프로그램\\/(essay)/").encode()
        out = ascii_role_paths("student/essay.js", data).decode()
        self.assertEqual(out, "a=/teacher/x.js b=/teacher/y c=/student/z re=/^\\/student\\/(essay)/")
        # wiki/, vendor and non-text files are not rewritten; the leftover check then stops the build.
        for name in ("wiki/a.html", "vendor/x/y.js", "student/vendor/y.js", "student/a.png"):
            self.assertEqual(ascii_role_paths(name, data), data, name)
            with self.assertRaises(ValueError):
                check_no_old_role_names({name: data})
        with self.assertRaises(ValueError):
            check_no_old_role_names({"교사용_프로그램/a.html": b"x"})
        check_no_old_role_names({"teacher/a.html": b"ok"})

    def test_build_exports_the_site_pages_to_the_new_paths_only(self):
        from scripts import firebase_prepare
        self.assertEqual(firebase_prepare.SITE_PAGE_EXPORT,
                         {"guardian.html": "parent/index.html", "school-admin.html": "school/index.html",
                          "school-apply.html": "school/apply/index.html"})
        source = read("scripts/firebase_prepare.py")
        self.assertIn("SITE_PAGE_EXPORT.get(relative.as_posix()", source)
        self.assertIn("for old_name in SITE_PAGE_EXPORT:", source)

    def test_landing_links_use_the_short_entrances(self):
        page = read("cloud/site/index.html")
        for href in ("/teacher", "/teacher#signup", "/student", "/parent/", "/school/", "/school/apply/"):
            self.assertIn(f'href="{href}"', page)
        for old in ("교사용_프로그램/", "학생용_프로그램/", "guardian.html", "school-admin.html", "school-apply.html"):
            self.assertNotIn(old, page)
        for old in ('href="/parent"', 'href="/school"', 'href="/school/apply"'):
            self.assertNotIn(old, page)

    def test_offline_register_guardian_login_uses_the_new_address(self):
        source = read("cloud/site/offline-register.js")
        self.assertIn('login:"/parent/"', source)
        self.assertNotIn("guardian.html", source)

    def test_student_login_qr_uses_the_short_entrance(self):
        source = read("cloud/site/cloud-learning-ui.js")
        self.assertIn("return new URL('/student',base);", source)


if __name__ == "__main__":
    unittest.main()
