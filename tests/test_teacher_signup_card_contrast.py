"""The online signup cards inside the teacher login glass panel must not be white text on a white card."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CARD = 'body[data-role="teacher"]:not(.theme-high-contrast) .login-panel #cloud-signup-ui .card'


def rule_body(css, selector):
    match = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    return match.group(1) if match else None


class TeacherSignupCardContrastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = (ROOT / "학생용_프로그램/essay.css").read_text(encoding="utf-8")

    def test_signup_card_drops_the_white_card_background(self):
        body = rule_body(self.css, CARD)
        self.assertIsNotNone(body, "signup card rule is missing")
        self.assertRegex(body, r"background:\s*transparent;")
        self.assertRegex(body, r"color:\s*var\(--login-text\);")

    def test_signup_card_rule_comes_after_the_generic_card_rules(self):
        last_generic = max(m.start() for m in re.finditer(r"(?m)^\.card\s*\{", self.css))
        self.assertGreater(self.css.index(CARD + " {"), last_generic)

    def test_signup_text_uses_login_panel_colors(self):
        prefix = 'body[data-role="teacher"]:not(.theme-high-contrast) .login-panel #cloud-signup-ui '
        self.assertRegex(rule_body(self.css, prefix + "p") or "", r"color:\s*var\(--login-muted\);")
        self.assertIn("color: var(--login-text);", self.css[self.css.index(prefix + ".card > button"):][:400])

    def test_signup_ui_still_mounts_cards(self):
        source = (ROOT / "cloud/site/cloud-signup-ui.js").read_text(encoding="utf-8")
        self.assertEqual(source.count('<section class="card">'), 2)


if __name__ == "__main__":
    unittest.main()
