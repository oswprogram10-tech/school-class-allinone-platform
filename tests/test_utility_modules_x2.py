"""X2: utility modules use the shared shell, one class picker, theme tokens only."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "cloud" / "site"

# X2a and X2b: all eleven modules.
MODULE_FILES = [
    "cloud-class-focus-ui.js",
    "cloud-class-points-ui.js",
    "cloud-class-showcase-ui.js",
    "cloud-external-links-ui.js",
    "cloud-seating-ui.js",
    "cloud-adaptive-diagnostics-ui.js",
    "cloud-ai-tutoring-ui.js",
    "cloud-attendance-teacher-ui.js",
    "cloud-guardian-teacher-ui.js",
    "cloud-interactive-materials-ui.js",
    "cloud-wellbeing-ui.js",
    # X5b
    "cloud-vote-ui.js",
]
# external-links hangs off classView/studentHome and has no openUtilityPanel wrapper.
NO_UTILITY_PANEL = {"cloud-external-links-ui.js"}
# The teacher side of this module does not depend on the class, and its only class
# select is the student's own (student screens are out of X2 scope).
NO_TEACHER_CLASS_GUARD = {"cloud-interactive-materials-ui.js"}

HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
RGB = re.compile(r"\brgba?\(")


def read(name):
    return (SITE / name).read_text(encoding="utf-8")


class UtilityModulesX2(unittest.TestCase):
    def test_files_exist(self):
        for name in MODULE_FILES:
            self.assertTrue((SITE / name).is_file(), name)

    def test_no_selected_class_id(self):
        for name in MODULE_FILES:
            self.assertEqual(read(name).count("selectedClassId"), 0, name)

    def test_no_fixed_colors(self):
        for name in MODULE_FILES:
            source = read(name)
            self.assertEqual(HEX.findall(source), [], name)
            self.assertEqual(RGB.findall(source), [], name)

    def test_no_local_shared_helpers(self):
        for name in MODULE_FILES:
            source = read(name)
            self.assertNotIn("function section(", source, name)
            self.assertNotIn("function labelled(", source, name)

    def test_old_tokens_not_used(self):
        for name in MODULE_FILES:
            source = read(name)
            self.assertNotRegex(source, r"var\(--(surface|ink)\b", name)

    def test_open_panel_uses_shell_and_class_watch(self):
        for name in MODULE_FILES:
            if name in NO_UTILITY_PANEL:
                continue
            source = read(name)
            self.assertIn("mountUtilityShell(", source, name)
            self.assertIn("watchClassChange(", source, name)
            self.assertIn("leaveCurrentView()", source, name)
            self.assertNotIn("beforeNavigate = async", source, name)

    def test_no_own_class_select_in_teacher_view(self):
        for name in MODULE_FILES:
            if name in NO_UTILITY_PANEL or name in NO_TEACHER_CLASS_GUARD:
                continue
            source = read(name)
            self.assertNotRegex(source, r"(roomSelect|classSelect)", name)
            self.assertIn("위쪽에서 학급을 골라 주세요.", source, name)

    def test_wellbeing_keeps_own_picker_only_for_unknown_classes(self):
        source = read("cloud-wellbeing-ui.js")
        self.assertIn("지원 담당으로 허용된 학급도 있어 이 화면에서 학급을 따로 고릅니다.", source)
        self.assertIn("teacherClassMode(rows, classes, classId)", source)
        self.assertIn("watchClassChange(", source)


if __name__ == "__main__":
    unittest.main()
