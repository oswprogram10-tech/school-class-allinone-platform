"""Design tokens stay in sync across CSS and the theme helper."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKENS = json.loads((ROOT / "docs/design/tokens.json").read_text(encoding="utf-8"))


def block(css, selector):
    match = re.search(r"(?<![-\w])" + re.escape(selector) + r"\s*\{(.*?)\}", css, re.S)
    if not match:
        raise AssertionError(f"missing CSS block: {selector}")
    declarations = {}
    for name, value in re.findall(r"(--[A-Za-z0-9-]+)\s*:\s*([^;]+);", match.group(1)):
        declarations[name] = re.sub(r"\s+", "", value)
    return declarations


class DesignTokenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = (ROOT / "학생용_프로그램/essay.css").read_text(encoding="utf-8")
        cls.light = block(cls.css, ":root")
        cls.dark = block(cls.css, ':root[data-theme="dark"]')
        cls.theme = (ROOT / "학생용_프로그램/theme.js").read_text(encoding="utf-8")
        cls.public_css = (ROOT / "cloud/site/tokens.css").read_text(encoding="utf-8")
        cls.public_light = block(cls.public_css, ":root")
        cls.public_dark = block(cls.public_css, ':root[data-theme="dark"]')

    def test_fixed_and_light_tokens_match(self):
        expected = {**TOKENS["fixed"],
                    **{name: value["light"] for name, value in TOKENS["themed"].items()}}
        for name, value in expected.items():
            self.assertIn(name, self.light, name)
            self.assertEqual(self.light[name], re.sub(r"\s+", "", value), name)

    def test_dark_tokens_match(self):
        for name, value in TOKENS["themed"].items():
            self.assertIn(name, self.dark, name)
            self.assertEqual(self.dark[name], re.sub(r"\s+", "", value["dark"]), name)

    def test_public_tokens_match(self):
        expected = {**TOKENS["fixed"],
                    **{name: value["light"] for name, value in TOKENS["themed"].items()}}
        for name, value in expected.items():
            self.assertIn(name, self.public_light, name)
            self.assertEqual(self.public_light[name], re.sub(r"\s+", "", value), name)
        for name, value in TOKENS["themed"].items():
            self.assertIn(name, self.public_dark, name)
            self.assertEqual(self.public_dark[name], re.sub(r"\s+", "", value["dark"]), name)

    def test_public_pages_load_tokens_first(self):
        pages = [
            "school-admin.html", "guardian.html", "notifications.html",
            "downloads.html", "marketplace.html", "offline-register.html",
            "online-scope.html", "apps.html", "school-apply.html",
        ]
        for page in pages:
            html = (ROOT / "cloud/site" / page).read_text(encoding="utf-8")
            styles = re.findall(r'<link[^>]+rel="stylesheet"[^>]*href="([^"]+)"', html)
            self.assertIn("/tokens.css", styles, page)
            token_index = styles.index("/tokens.css")
            self.assertEqual(token_index, 0, f"{page}: tokens.css must load first")
            self.assertIn('src="/학생용_프로그램/theme.js"', html, page)
            self.assertIn('id="theme-toggle"', html, page)

    def test_cloud_games_uses_essay_tokens_and_theme(self):
        html = (ROOT / "cloud/site/cloud-games.html").read_text(encoding="utf-8")
        self.assertIn("/학생용_프로그램/theme.js", html)
        # Since the 2026-11-24 game console redesign (one shared top bar) the console
        # has no theme switch of its own; theme.js applies the saved choice.
        # tests/test_games_collage.js checks the switch stays out.
        self.assertNotIn('id="theme-toggle"', html)
        self.assertNotIn("/tokens.css", html)

    def test_theme_helper_uses_the_shared_key_and_light_default(self):
        self.assertIn('"thinkgrow-theme"', self.theme)
        self.assertIn('return "light";', self.theme)
        self.assertIn('"theme-toggle"', self.theme)

    def test_teacher_login_card_uses_dashboard_card_color_in_both_themes(self):
        shell = 'body[data-role="teacher"]:not(.theme-high-contrast) #auth.login-shell'
        light = block(self.css, shell)
        dark = block(self.css, ':root[data-theme="dark"] ' + shell)
        self.assertEqual(light["--login-glass"], "rgba(18,20,24,.52)")
        self.assertEqual(light["--login-card-line"], "rgba(229,229,229,.22)")
        self.assertIn("--login-glass: rgba(18, 20, 24, .52)", self.css)
        self.assertEqual(light["--login-text"], "#fff")
        self.assertNotIn("--login-glass", dark)
        self.assertNotIn("--login-text", dark)
        self.assertIn("--login-veil", dark)

    def test_teacher_login_phone_reserve_is_teacher_only(self):
        match = re.search(r"@media \(max-width: 600px\) \{\s*(body\[data-role=\"teacher\"\]\.auth-view #auth\.login-shell)\s*\{(.*?)\}", self.css, re.S)
        self.assertIsNotNone(match)
        self.assertIn("--login-top-reserve:", match.group(2))
        self.assertIn("padding-top: var(--login-top-reserve)", match.group(2))
        for line in self.css.splitlines():
            if "--login-top-reserve" in line:
                self.assertTrue(line.startswith("    ") or "var(--login-top-reserve)" in line)
        self.assertEqual(self.css.count("--login-top-reserve:"), 1)
        self.assertNotRegex(self.css, r'data-role="student"[^{]*--login-top-reserve')


class TeacherNavLensStaticTests(unittest.TestCase):
    """NAVLENS: the glass track and lens are teacher-only and never touch the phone strip's ancestors."""

    @classmethod
    def setUpClass(cls):
        cls.css = (ROOT / "학생용_프로그램/essay.css").read_text(encoding="utf-8")

    def rules(self, text):
        return re.findall(r"([^{}@]+)\{([^{}]*)\}", text)

    def test_lens_and_track_rules_are_teacher_scoped(self):
        found = 0
        for selector, _ in self.rules(self.css):
            for part in re.split(r",(?![^(]*\))", selector):
                if ".nav-lens" in part or ".is-lens-under" in part:
                    found += 1
                    self.assertIn('body[data-role="teacher"]', part, part)
                    self.assertTrue(":not(.theme-high-contrast)" in part or ".theme-high-contrast" in part or part.strip() == 'body[data-role="teacher"] .nav-lens', part)
        self.assertGreater(found, 5)
        track = re.search(r'\) \.primary-nav \{([^}]*rgba\(18, 20, 24, \.52\)[^}]*)\}', self.css)
        self.assertIsNotNone(track)
        self.assertNotRegex(track.group(1), r"backdrop-filter|transform|filter:|mask")

    def test_high_contrast_hides_the_lens(self):
        self.assertRegex(self.css, r'body\[data-role="teacher"\]\.theme-high-contrast \.nav-lens \{ display: none; \}')

    def test_phone_block_adds_nothing_that_re_anchors_the_dropdown(self):
        start = self.css.index("/* Phone teacher menu: one horizontally scrolling strip")
        block_text = self.css[start:self.css.index("@media (max-width: 700px)", start)]
        phone = self.css[start + len(block_text):]
        depth, end = 0, 0
        for index, char in enumerate(phone):
            depth += char == "{"
            depth -= char == "}"
            if depth == 0 and char == "}":
                end = index
                break
        phone = phone[:end]
        for selector, body in self.rules(phone):
            if "primary-nav" in selector or "header-inner" in selector:
                self.assertNotRegex(body, r"(?<![-\w])(backdrop-filter|transform|filter|mask)\s*:", selector)

    def test_lens_uses_only_card_colours(self):
        start = self.css.index(".nav-lens {")
        chunk = self.css[start:start + 3000]
        self.assertNotRegex(chunk, r"#[0-9a-fA-F]{3,8}")

    def test_pc_trigger_height_is_40px(self):
        track = self.css.index("/* Glass track + lens (NAVLENS)")
        top_bar = re.search(r"\.nav-trigger \{([^}]*)\}", self.css[track:]).group(1)
        self.assertIn("min-height: 40px", top_bar)
        self.assertRegex(self.css, r"\.teacher-dock:not\(\.theme-high-contrast\) \.nav-trigger \{ min-height: 40px;")
        self.assertRegex(self.css, r"\.nav-trigger \{ width: auto; min-height: 44px;")

    def test_student_page_does_not_load_the_lens(self):
        student = (ROOT / "학생용_프로그램/essay.html").read_text(encoding="utf-8")
        teacher = (ROOT / "교사용_프로그램/essay.html").read_text(encoding="utf-8")
        self.assertNotIn("teacher-nav-lens.js", student)
        self.assertIn('<script defer src="/학생용_프로그램/teacher-nav-lens.js"></script>', teacher)


class TeacherNavMorphStaticTests(unittest.TestCase):
    """NAVMORPH: the morph panel and the highlight are teacher-only, off in high contrast, and add nothing that re-anchors the phone dropdown."""

    @classmethod
    def setUpClass(cls):
        cls.css = (ROOT / "학생용_프로그램/essay.css").read_text(encoding="utf-8")
        cls.start = cls.css.index("/* Morph panel (NAVMORPH")
        cls.block = cls.css[cls.start:]

    def rules(self, text):
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        return re.findall(r"([^{}@]+)\{([^{}]*)\}", text)

    def test_new_rules_are_teacher_and_not_high_contrast_scoped(self):
        found = 0
        for selector, _ in self.rules(self.block):
            for part in re.split(r",(?![^(]*\))", selector):
                part = part.strip()
                if "nav-morph" in part or "nav-item-glow" in part or 'data-morph="on"' in part:
                    found += 1
                    self.assertIn('body[data-role="teacher"]', part, part)
                    self.assertTrue(":not(.theme-high-contrast)" in part or ".theme-high-contrast" in part or part == 'body[data-role="teacher"] .nav-morph', part)
        self.assertGreater(found, 10)

    def test_high_contrast_hides_panel_and_highlight(self):
        self.assertRegex(self.css, r'body\[data-role="teacher"\]\.theme-high-contrast \.nav-morph,\s*body\[data-role="teacher"\]\.theme-high-contrast \.nav-item-glow \{ display: none; \}')

    def test_nothing_new_re_anchors_the_phone_dropdown(self):
        for selector, body in self.rules(self.block):
            if re.search(r"\.nav-morph|\.nav-item-glow", selector) and not re.search(r"\.nav-dropdown", selector):
                continue
            if re.search(r"primary-nav(?!\[data-morph=\"on\"\] \.nav-)|header-inner|app-header", selector):
                self.assertNotRegex(body, r"(?<![-\w])(backdrop-filter|transform|filter|mask)\s*:", selector)
        panel = re.search(r"\.nav-morph \{([^}]*display: block[^}]*)\}", self.block)
        self.assertIsNotNone(panel)
        self.assertIn("z-index: -1", panel.group(1))
        self.assertIn("position: absolute", panel.group(1))

    def test_morph_block_uses_only_card_colours(self):
        self.assertNotRegex(self.block, r"#[0-9a-fA-F]{3,8}")

    def test_inner_is_a_transparent_auto_fill_grid_and_descriptions_are_one_line(self):
        self.assertIn("grid-template-columns: repeat(auto-fill, minmax(240px, 1fr))", self.block)
        self.assertRegex(self.block, r"\.nav-item-description \{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; \}")
        inner = re.search(r'\.primary-nav\[data-morph="on"\] \.nav-dropdown-inner,[^{]*\{([^}]*)\}', self.block)
        self.assertIsNotNone(inner)
        self.assertIn("background: transparent", inner.group(1))

    def test_student_page_does_not_load_the_morph_module(self):
        student = (ROOT / "학생용_프로그램/essay.html").read_text(encoding="utf-8")
        teacher = (ROOT / "교사용_프로그램/essay.html").read_text(encoding="utf-8")
        self.assertNotIn("teacher-nav-morph.js", student)
        lens = teacher.index("teacher-nav-lens.js")
        morph = teacher.index('<script defer src="/학생용_프로그램/teacher-nav-morph.js"></script>')
        self.assertGreater(morph, lens)


class StudentQrButtonStaticTests(unittest.TestCase):
    """QRBTN: the teacher header gets a student QR pill before the theme switch; student pages stay untouched."""

    @classmethod
    def setUpClass(cls):
        cls.css = (ROOT / "학생용_프로그램/essay.css").read_text(encoding="utf-8")
        start = cls.css.index("/* Student QR (QRBTN")
        cls.block = cls.css[start:cls.css.index("/* Theme switch (THEMESW")]
        cls.teacher = (ROOT / "교사용_프로그램/essay.html").read_text(encoding="utf-8")

    def test_teacher_header_order_is_qr_theme_identity_logout(self):
        header = self.teacher[self.teacher.index('<div class="header-user">'):]
        header = header[:header.index("</div>")]
        order = [header.index(f'id="{name}"') for name in ("student-qr", "theme-toggle", "identity", "logout")]
        self.assertEqual(order, sorted(order))
        self.assertRegex(header, r'<button id="student-qr"[^>]*type="button"[^>]* hidden ')
        self.assertIn('<span class="student-qr-text">학생 QR</span>', header)
        self.assertRegex(header, r'<svg[^>]*aria-hidden="true"')

    def test_student_and_guardian_pages_do_not_get_the_button(self):
        for page in ("학생용_프로그램/essay.html", "보호자_프로그램/essay.html"):
            path = ROOT / page
            if path.exists():
                self.assertNotIn("student-qr", path.read_text(encoding="utf-8"), page)

    def test_button_rules_are_teacher_scoped_and_use_no_hex_colours(self):
        self.assertNotRegex(self.block, r"#[0-9a-fA-F]{3,8}")
        text = re.sub(r"/\*.*?\*/", "", self.block, flags=re.S)
        for selector, _ in re.findall(r"([^{}@]+)\{([^{}]*)\}", text):
            for part in selector.split(","):
                if "student-qr-button" in part or "student-qr-text" in part:
                    self.assertIn('body[data-role="teacher"]', part, part)

    def test_phone_shows_only_the_icon_and_high_contrast_keeps_the_text(self):
        self.assertRegex(self.block, r"@media \(max-width: 700px\) \{[^@]*student-qr-button \{ width: 44px; min-height: 44px;")
        self.assertRegex(self.block, r':not\(\.theme-high-contrast\) \.student-qr-text \{ display: none; \}')
        self.assertIn("min-height: 50px", self.block)

    def test_new_block_sits_above_the_z6_marker(self):
        self.assertLess(self.css.index("/* Student QR (QRBTN"), self.css.index("/* Z6:"))


class ThemeSwitchStaticTests(unittest.TestCase):
    """THEMESW: only the teacher page turns the theme button into the switch; high contrast keeps a text button."""

    @classmethod
    def setUpClass(cls):
        cls.css = (ROOT / "학생용_프로그램/essay.css").read_text(encoding="utf-8")
        cls.start = cls.css.index("/* Theme switch (THEMESW")
        cls.block = cls.css[cls.start:cls.css.index("/* Z6:")]
        cls.part_css = (ROOT / "학생용_프로그램/theme-switch.css").read_text(encoding="utf-8")
        cls.part_js = (ROOT / "학생용_프로그램/theme-switch.js").read_text(encoding="utf-8")

    def test_teacher_page_turns_the_switch_on_and_student_pages_do_not(self):
        teacher = (ROOT / "교사용_프로그램/essay.html").read_text(encoding="utf-8")
        self.assertRegex(teacher, r'<button id="theme-toggle"[^>]*data-theme-switch')
        self.assertIn('<link rel="stylesheet" href="/학생용_프로그램/theme-switch.css">', teacher)
        self.assertIn('<script defer src="/학생용_프로그램/theme-switch.js"></script>', teacher)
        self.assertGreater(teacher.index("theme-switch.js"), teacher.index("/theme.js"))
        self.assertLess(teacher.index("theme-switch.js"), teacher.index("login-leaf.js"))
        for page in ("학생용_프로그램/essay.html", "보호자_프로그램/essay.html"):
            path = ROOT / page
            if path.exists():
                html = path.read_text(encoding="utf-8")
                self.assertNotIn("data-theme-switch", html, page)
                self.assertNotIn("theme-switch", html, page)

    def test_high_contrast_hides_the_track_and_shows_the_label(self):
        self.assertRegex(self.block, r"body\.theme-high-contrast \.tg-theme-switch-track \{ display: none; \}")
        label = re.search(r"body\.theme-high-contrast \.tg-theme-switch-label \{([^}]*)\}", self.block)
        self.assertIsNotNone(label)
        self.assertIn("position: static", label.group(1))

    def test_button_is_transparent_only_in_the_teacher_non_high_contrast_scope(self):
        for selector, body in re.findall(r"([^{}@]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", self.block, flags=re.S)):
            if "tg-theme-switch-track" in selector or "tg-theme-switch-label" in selector or "focus-visible" in selector:
                continue
            for part in selector.split(","):
                self.assertIn('body[data-role="teacher"]:not(.theme-high-contrast)', part.replace(".auth-view", "").replace(".auth-booting", ""), part)
        self.assertIn("--tg-theme-switch-h: 50px", self.block)
        self.assertEqual(self.block.count("--tg-theme-switch-h: 44px"), 2)

    def test_nothing_new_re_anchors_the_phone_nav_or_header(self):
        for selector, body in re.findall(r"([^{}@]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", self.block, flags=re.S)):
            if re.search(r"primary-nav|header-inner|app-header", selector):
                self.assertNotRegex(body, r"(?<![-\w])(backdrop-filter|transform|filter|mask)\s*:", selector)
        self.assertNotRegex(self.block, r"(?<![-\w])(backdrop-filter|transform|filter|mask)\s*:")

    def test_new_files_and_block_have_no_hex_colours_and_no_webgl(self):
        for text in (self.block, self.part_css, self.part_js):
            self.assertNotRegex(text, r"#[0-9a-fA-F]{3,8}")
        self.assertNotRegex(self.part_js, r"getContext|WebGLRenderingContext|import\s|require\(")
        self.assertNotIn("@import", self.part_css)

    def test_part_selectors_start_with_the_part_class_and_run_no_loop(self):
        self.assertIn("window.ThinkGrowThemeSwitch", self.part_js)
        self.assertIn("data-theme-switch", self.part_js)
        self.assertIn("ember-tide", self.part_js)
        self.assertNotRegex(self.part_css, r"(?m)^\s*(body|html)")
        self.assertNotIn("data-role", self.part_css)
        self.assertNotRegex(self.part_js, r"setInterval")


if __name__ == "__main__":
    unittest.main()
