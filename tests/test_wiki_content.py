"""Content and route checks for the completed wiki."""
import re
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "wiki" / "src" / "content" / "docs"
DIST = ROOT / "wiki" / "dist"

EXPECTED_PAGES = (
    "start/index.mdx", "start/school-apply.mdx", "start/school-admin-setup.mdx",
    "start/teacher-signup.mdx", "start/first-class.mdx", "start/invite-guardians.mdx",
    "school-admin/index.mdx", "school-admin/dashboard.mdx", "school-admin/classes.mdx",
    "school-admin/teacher-requests.mdx", "school-admin/teachers.mdx", "school-admin/external-sites.mdx",
    "about/index.mdx", "about/privacy.mdx", "about/maintenance.mdx", "about/accessibility.mdx",
    "about/browsers.mdx", "teacher/index.mdx", "teacher/lessons/index.mdx", "teacher/lessons/today.mdx",
    "teacher/lessons/calendar.mdx", "teacher/lessons/diagnostics.mdx", "teacher/lessons/class-focus.mdx",
    "teacher/lessons/video-questions.mdx", "teacher/lessons/games.mdx", "teacher/lessons/vote.mdx",
    "teacher/assignments/index.mdx", "teacher/assignments/create.mdx", "teacher/assignments/grading.mdx",
    "teacher/assignments/thinking-spoon.mdx", "teacher/assignments/remedial.mdx",
    "teacher/assignments/notices.mdx", "teacher/assignments/adaptive.mdx", "teacher/assignments/ai-tutor.mdx",
    "teacher/materials/index.mdx", "teacher/materials/curriculum.mdx", "teacher/materials/question-bank.mdx",
    "teacher/materials/inquiry.mdx", "teacher/materials/course-design.mdx", "teacher/materials/external-links.mdx",
    "teacher/materials/marketplace.mdx", "teacher/my-class/index.mdx", "teacher/my-class/roster.mdx",
    "teacher/my-class/seating.mdx", "teacher/my-class/guardians.mdx", "teacher/my-class/attendance.mdx",
    "teacher/my-class/wellbeing.mdx", "teacher/my-class/shop.mdx", "teacher/my-class/showcase.mdx",
    "teacher/records/index.mdx", "teacher/records/analytics.mdx", "teacher/records/growth.mdx",
    "teacher/settings/index.mdx", "teacher/settings/account.mdx", "teacher/settings/data.mdx",
    "teacher/settings/display.mdx", "student/index.mdx", "student/login.mdx", "student/home.mdx",
    "student/assignments.mdx", "student/todo.mdx", "student/schedule.mdx", "student/lessons.mdx",
    "student/video-questions.mdx", "student/games.mdx", "student/inquiry.mdx", "student/portfolio.mdx",
    "student/help-request.mdx", "student/more.mdx", "student/offline.mdx", "guardian/index.mdx",
    "guardian/signup.mdx", "guardian/home.mdx", "guardian/records.mdx", "guardian/messages.mdx",
    "guardian/letters.mdx", "guardian/settings.mdx", "faq.mdx", "glossary.mdx",
)

FORBIDDEN_PATTERNS = (
    re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    re.compile(r"SGI1\.[A-Za-z0-9._-]+"),
    re.compile(r"sch_[A-Za-z0-9_-]+"),
    re.compile(r"https?://[^\s)]+@[^\s)]+"),
)


def page_route(relative):
    path = Path(relative)
    if path.name == "index.mdx":
        path = path.parent
    else:
        path = path.with_suffix("")
    return "/wiki/" + (path.as_posix().strip("/") + "/" if path.as_posix() != "." else "")


LINK_PATTERN = re.compile(r"(?:href|\]\()=[\"']?(/wiki/[^\"' )#]+/?)|\]\((/wiki/[^ )#]+/?)[)]")


def linked_routes():
    linked = set()
    for path in DOCS.rglob("*.mdx"):
        for match in LINK_PATTERN.finditer(path.read_text(encoding="utf-8")):
            linked.add((match.group(1) or match.group(2)).rstrip("/") + "/")
    return linked


class WikiContentTests(unittest.TestCase):
    def test_every_card_page_exists(self):
        missing = [path for path in EXPECTED_PAGES if not (DOCS / path).is_file()]
        self.assertEqual(missing, [], "카드에 적힌 위키 쪽이 없습니다: " + ", ".join(missing))

    def test_every_mdx_has_title_and_description(self):
        self.assertTrue(DOCS.is_dir())
        for path in sorted(DOCS.rglob("*.mdx")):
            text = path.read_text(encoding="utf-8")
            self.assertRegex(text, r"(?m)^title:\s*\S.+$", path.as_posix())
            self.assertRegex(text, r"(?m)^description:\s*\S.+$", path.as_posix())

    def test_internal_wiki_links_point_to_existing_pages(self):
        source_routes = {route.rstrip("/") + "/" for route in (page_route(path.relative_to(DOCS)) for path in DOCS.rglob("*.mdx"))}
        for route in sorted(linked_routes()):
            self.assertIn(route, source_routes, f"없는 위키 쪽을 가리키는 링크: {route}")

    @unittest.skipUnless(DIST.is_dir(), "wiki/dist가 없습니다(scripts/wiki_build.py로 만든 뒤 확인)")
    def test_internal_wiki_links_resolve_in_build(self):
        for route in sorted(linked_routes()):
            target = DIST / route.removeprefix("/wiki/") / "index.html"
            self.assertTrue(target.is_file(), f"빌드 결과에 없는 위키 링크: {route}")

    def test_public_content_has_no_real_identifiers(self):
        for path in DOCS.rglob("*.mdx"):
            text = path.read_text(encoding="utf-8")
            for pattern in FORBIDDEN_PATTERNS:
                self.assertIsNone(pattern.search(text), f"공개 금지 모양: {path}: {pattern.pattern}")

    def test_landing_guide_links_open_existing_wiki_pages(self):
        # WIKI-10: the landing's 기능 안내 / 자세히 보기 links go to /wiki/ and are shown.
        landing = (ROOT / "cloud" / "site" / "index.html").read_text(encoding="utf-8")
        self.assertIn("const GUIDE_READY = true;", landing)
        self.assertNotIn("/guide.html", landing)
        source_routes = {route.rstrip("/") + "/" for route in (page_route(path.relative_to(DOCS)) for path in DOCS.rglob("*.mdx"))}
        guides = re.findall(r'<a [^>]*data-guide="([a-z]*)"[^>]*>', landing)
        self.assertEqual(sorted(guides), ["", "", "activities", "assignments", "school"])
        for tag in re.findall(r'<a [^>]*data-guide="[a-z]*"[^>]*>', landing):
            href = re.search(r'href="([^"]+)"', tag).group(1)
            self.assertIn(href, source_routes, tag)
        # The installer's offline submit has no wiki page yet (student/offline is the web app's
        # connection banner), so that link stays out of the reveal.
        self.assertRegex(landing, r'<a [^>]*data-guide-later="offline"[^>]*hidden>')

    def test_light_theme_flips_the_custom_gray_scale(self):
        # Unlayered :root grays beat Starlight's layered light palette, so light mode must set
        # its own (dark text) scale or the page shows light text on a light background.
        css = (ROOT / "wiki" / "src" / "styles" / "custom.css").read_text(encoding="utf-8")
        light = re.search(r":root\[data-theme='light'\]\s*\{(.*?)\}", css, re.S).group(1)
        for name in ("white", "gray-1", "gray-2", "gray-3", "black"):
            self.assertIn(f"--sl-color-{name}:", light, name)
        self.assertIn("--sl-color-white: #070b0d;", light)


if __name__ == "__main__":
    unittest.main()
