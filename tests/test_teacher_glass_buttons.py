"""TGLASS: teacher buttons become glass; student, parent, high contrast and login rules stay as they were."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEACHER = 'body[data-role="teacher"]'


def strip_comments(text):
    return re.sub(r"/\*.*?\*/", "", text, flags=re.S)


def split_selectors(selector):
    """Split a selector list on top-level commas (the commas inside :is(...) stay)."""
    parts, depth, cur = [], 0, ""
    for ch in selector:
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return parts + [cur.strip()]


def flat_rules(text, media=""):
    """Yield (media prelude, selector, declarations) for every style rule, descending into @media blocks."""
    pos = 0
    while pos < len(text):
        brace = text.find("{", pos)
        if brace < 0:
            break
        prelude = text[pos:brace].strip()
        depth, end = 1, brace + 1
        while depth:
            depth += {"{": 1, "}": -1}.get(text[end], 0)
            end += 1
        inner = text[brace + 1:end - 1]
        if prelude.startswith("@media"):
            yield from flat_rules(inner, prelude)
        else:
            yield media, prelude, inner
        pos = end


class TeacherGlassButtonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = (ROOT / "학생용_프로그램/essay.css").read_text(encoding="utf-8")
        start = cls.css.index("/* Teacher glass buttons (TGLASS)")
        end = cls.css.index("/* End of TGLASS */")
        cls.start, cls.end = start, end
        cls.block = cls.css[start:end]
        cls.rules = list(flat_rules(strip_comments(cls.block)))

    def test_section_sits_above_qrbtn_and_z6(self):
        self.assertLess(self.start, self.css.index("/* Student QR (QRBTN"))
        self.assertLess(self.end, self.css.index("/* Student QR (QRBTN"))
        self.assertLess(self.start, self.css.index("/* Z6:"))

    def test_every_selector_is_teacher_scoped_and_skips_high_contrast(self):
        self.assertGreater(len(self.rules), 10)
        for _, selector, _ in self.rules:
            for part in split_selectors(selector):
                part = part.strip()
                self.assertTrue(part.startswith(TEACHER), part)
                self.assertIn(":not(.theme-high-contrast)", part)

    def test_backdrop_filter_is_only_on_the_floating_buttons(self):
        seen = set()
        for _, selector, body in self.rules:
            m = re.search(r"(?<!-webkit-)backdrop-filter:\s*([^;]+);", body)
            if not m or m.group(1).strip() == "none":
                continue
            for part in split_selectors(selector):
                name = next((n for n in (".toolkit-launcher", ".logout-button", ".student-qr-button") if n in part), None)
                self.assertIsNotNone(name, part)
                seen.add(name)
        self.assertEqual(seen, {".toolkit-launcher", ".logout-button", ".student-qr-button"})

    def test_card_buttons_never_blur(self):
        for _, selector, body in self.rules:
            if "toolkit-launcher" in selector or "logout-button" in selector or "student-qr-button" in selector or "tcal-switch" in selector:
                continue
            self.assertNotRegex(body, r"backdrop-filter:\s*(?!none)", selector)

    def test_reduced_motion_and_transparency_sections_exist(self):
        medias = {media for media, _, _ in self.rules}
        self.assertIn("@media (prefers-reduced-motion: reduce)", medias)
        self.assertIn("@media (prefers-reduced-transparency: reduce), (prefers-contrast: more)", medias)
        for media, selector, body in self.rules:
            if "reduced-motion" in media:
                self.assertRegex(body, r"transition: none|transform: none")
            if "reduced-transparency" in media and "tcal-switch" not in selector:
                self.assertRegex(body, r"background: #[0-9a-f]{6}")

    def test_primary_selectors_out_rank_the_old_workspace_rule(self):
        self.assertIn(f"{TEACHER}:is(.teacher-app-view, .dashboard-view):not(.theme-high-contrast) #workspace .button-primary", self.block)
        self.assertIn("#workspace button:not([class])", self.block)
        self.assertIn("dialog button:not([class])", self.block)
        self.assertIn("a.button:not(.secondary)", self.block)
        self.assertIn("button.secondary.danger-action", self.block)

    def test_primary_is_a_filled_pill_with_white_text_and_no_important(self):
        # glisse-style rebuild: primary and danger are filled with colours dark enough for 4.5:1 white text
        self.assertIn("--tgl-fill: #16804f", self.block)
        self.assertIn("--tgl-danger: #d92d2f", self.block)
        self.assertIn("background: var(--tgl-fill)", self.block)
        self.assertIn("border-radius: 999px", self.block)
        self.assertIn("--tgl-primary-a: .32", self.block)
        self.assertIn("--tgl-green: 56 201 138", self.block)
        self.assertNotIn("!important", self.block)
        base = next(body for _, sel, body in self.rules if "#workspace .button-primary" in sel and "--tgl-tint: 255" in body)
        self.assertIn("color: #fff", base)
        self.assertIn("border: 0", base)
        self.assertNotIn("var(--tg-accent)", self.block)

    def test_calendar_switch_cell_is_not_an_accent_fill(self):
        rules = [body for _, sel, body in self.rules if 'tcal-switch-button[aria-checked="true"]' in sel]
        self.assertTrue(rules)
        for body in rules:
            self.assertNotIn("var(--tg-accent)", body)
        # the old green fill rule sits below QRBTN and the high contrast rule is untouched
        self.assertIn('body[data-role="teacher"].theme-high-contrast .tcal-switch-button[aria-checked="true"] { background: yellow !important; color: black !important; }', self.css)

    def test_base_button_rule_for_students_is_unchanged(self):
        self.assertIn("button,.button{font:inherit;background:var(--tg-accent);color:var(--tg-on-accent);border:1px solid var(--tg-accent)", self.css)
        self.assertIn("button, .button {\n  background: var(--tg-accent);\n  border-color: var(--tg-accent);", self.css)

    def test_old_plain_secondary_rule_is_gone(self):
        self.assertNotIn("background: rgba(255, 255, 255, .06);\n  color: var(--tg-text);\n}\n" + 'body[data-role="teacher"]:is(.teacher-app-view, .dashboard-view):not(.theme-high-contrast) button.secondary:hover', self.css)


class TeacherListButtonsAreSecondaryTests(unittest.TestCase):
    """TGLASS-2: buttons repeated on every list row are secondary; the one that finishes the screen stays primary."""

    def test_assignment_row_report_button_is_secondary_and_deploy_stays_primary(self):
        js = (ROOT / "학생용_프로그램/essay.js").read_text(encoding="utf-8")
        self.assertRegex(js, r"button\('제출 현황·채점',\(\)=>openReport\(parent,a\.id,reportFilter\), true\)")
        self.assertIn("button('배포 확정',()=>deploy())", js)

    def test_removable_badge_button_has_a_class_so_it_is_not_styled_as_a_primary_button(self):
        # openAIAuthoringModal(...) (the AI authoring dialog) lives in essay-ai-authoring.js, loaded after essay.js (plan 5-3).
        js = (ROOT / "학생용_프로그램/essay-ai-authoring.js").read_text(encoding="utf-8")
        self.assertIn("el('button', '✕', {type: 'button', className: 'chip-remove'", js)


class TgLass3Tests(unittest.TestCase):
    """TGLASS-3: first action-queue row, week event button, cover picker and QR pill follow the glass scope."""

    @classmethod
    def setUpClass(cls):
        css = (ROOT / "학생용_프로그램/essay.css").read_text(encoding="utf-8")
        cls.block = css[css.index("/* Teacher glass buttons (TGLASS)"):css.index("/* End of TGLASS */")]

    def test_new_targets_are_in_the_glass_section(self):
        for target in (".teacher-action-list > .teacher-action-row:first-child .teacher-action-cta", ".week-event-open",
                       ".mkc-btn.primary", ".mkc-btn.danger", ".header-inner .student-qr-button"):
            self.assertIn(target, self.block, target)

    def test_next_week_button_is_secondary_like_the_other_two(self):
        # weeklyCalendarView(parent) lives in essay-weekly-calendar.js, loaded after essay.js (plan 5-3).
        js = (ROOT / "학생용_프로그램/essay-weekly-calendar.js").read_text(encoding="utf-8")
        self.assertRegex(js, r"weekOffset \+= 1;renderView\(\);\s+\},true\);\s+const range")


if __name__ == "__main__":
    unittest.main()
