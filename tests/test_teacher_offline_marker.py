import json
import unittest

from scripts.publish_teacher_offline_marker import ANCHOR, patch


def bundle(source, ensure_ascii=False):
    modules = [{"path": "/학생용_프로그램/essay.js", "source": source}, {"path": "/x.js", "source": "x"}]
    return ("(function(){\nconst modules=" + json.dumps(modules, ensure_ascii=ensure_ascii) + ";\n})();\n").encode("utf-8")


class TeacherOfflineMarkerTests(unittest.TestCase):
    def test_inserts_marker_once_before_grading_button(self):
        out = patch(bundle("const row=1;\n      " + ANCHOR + "\nrest"))
        text = out.decode("utf-8")
        start = text.index("const modules=") + len("const modules=")
        source = json.JSONDecoder().raw_decode(text[start:])[0][0]["source"]
        self.assertEqual(source.count("student_offline"), 1)
        self.assertLess(source.index("student_offline"), source.index(ANCHOR))
        self.assertTrue(text.endswith(";\n})();\n"))

    def test_refuses_repeat_missing_anchor_and_foreign_serialization(self):
        once = patch(bundle(ANCHOR))
        with self.assertRaisesRegex(RuntimeError, "already present"):
            patch(once)
        with self.assertRaisesRegex(RuntimeError, "anchor"):
            patch(bundle("no anchor here"))
        with self.assertRaisesRegex(RuntimeError, "re-serialize"):
            patch(bundle(ANCHOR, ensure_ascii=True))


if __name__ == "__main__":
    unittest.main()
