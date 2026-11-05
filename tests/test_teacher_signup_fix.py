import json
import unittest

from scripts.publish_teacher_signup_fix import MODULE, patch_bundle, patch_page

OLD_FORM = ('<details><summary>교사 계정 만들기</summary><form id="register-form" method="post">'
            '<label>이름<input name="name"></label><button disabled>계정 만들기</button></form></details>')


def bundle(source, extra=(), ensure_ascii=False):
    modules = [{"path": "/학생용_프로그램/essay.js", "source": source}, *extra]
    return ("(function(){\nconst modules=" + json.dumps(modules, ensure_ascii=ensure_ascii) + ";\n})();\n").encode("utf-8")


def modules_of(raw):
    text = raw.decode("utf-8")
    start = text.index("const modules=") + len("const modules=")
    return json.JSONDecoder().raw_decode(text[start:])[0]


class TeacherSignupFixTests(unittest.TestCase):
    def test_page_swaps_only_the_signup_form_for_the_mount(self):
        page = ("<main><p>로그인</p>" + OLD_FORM + "<footer>x</footer></main>").encode("utf-8")
        out = patch_page(page).decode("utf-8")
        self.assertIn('<div id="cloud-signup-ui"></div>', out)
        self.assertNotIn("register-form", out)
        self.assertTrue(out.startswith("<main><p>로그인</p>") and out.endswith("<footer>x</footer></main>"))
        with self.assertRaisesRegex(RuntimeError, "already present"):
            patch_page(out.encode("utf-8"))
        with self.assertRaisesRegex(RuntimeError, "exactly once"):
            patch_page(b"<main>no form</main>")

    def test_bundle_adds_module_and_listener_and_keeps_other_modules(self):
        source = "const x=1;$('created-recovery');"
        other = {"path": "/other.js", "source": "other"}
        out = patch_bundle(bundle(source, [other]), "signup-module")
        mods = modules_of(out)
        self.assertEqual(mods[1], other)
        self.assertEqual(mods[-1], {"path": MODULE, "source": "signup-module"})
        self.assertTrue(mods[0]["source"].startswith(source))
        self.assertIn("thinkgrow:teacher-registration-complete", mods[0]["source"])
        with self.assertRaisesRegex(RuntimeError, "already present"):
            patch_bundle(out, "signup-module")

    def test_bundle_refuses_foreign_serialization_and_missing_receipt(self):
        with self.assertRaisesRegex(RuntimeError, "re-serialize"):
            patch_bundle(bundle("$('created-recovery');한", ensure_ascii=True), "m")
        with self.assertRaisesRegex(RuntimeError, "account receipt"):
            patch_bundle(bundle("no receipt"), "m")


if __name__ == "__main__":
    unittest.main()
