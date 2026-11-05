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

    def test_theme_helper_uses_the_shared_key_and_light_default(self):
        self.assertIn('"thinkgrow-theme"', self.theme)
        self.assertIn('return "light";', self.theme)
        self.assertIn('"theme-toggle"', self.theme)


if __name__ == "__main__":
    unittest.main()
