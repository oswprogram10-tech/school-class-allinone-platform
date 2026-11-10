"""EduRunner: public/ is the editing source, frontend_build/ is the committed build (W4).

vite.config.ts copies public/ into frontend_build/ (publicDir) next to the React
pages. The browser is served frontend_build/ (server.js STATIC_DIR) while
server.js reads the game rules from public/js/game-rules.js, and both folders
ship with the cloud image and the local package. Edit public/ and rebuild in
교사용_프로그램/edu-runner-3d (`npm run build`) so the copies stay identical;
otherwise the browser and the server could run different game rules.
"""
import unittest
from pathlib import Path

GAME = Path(__file__).resolve().parents[1] / "교사용_프로그램" / "edu-runner-3d"


def normalized(path):
    # Line endings may differ by checkout settings; the content must not.
    return path.read_bytes().replace(b"\r\n", b"\n")


class EduRunnerBuildCopyTests(unittest.TestCase):
    def test_vite_copies_public_into_frontend_build(self):
        config = (GAME / "vite.config.ts").read_text(encoding="utf-8")
        self.assertIn("publicDir: resolve(__dirname, 'public')", config)
        self.assertIn("outDir: resolve(__dirname, 'frontend_build')", config)

    def test_every_public_file_is_copied_unchanged_into_frontend_build(self):
        public = GAME / "public"
        files = sorted(path for path in public.rglob("*") if path.is_file())
        names = {path.relative_to(public).as_posix() for path in files}
        self.assertLessEqual({"js/game.js", "js/game-rules.js", "play.html"}, names)
        for source in files:
            relative = source.relative_to(public)
            with self.subTest(path=relative.as_posix()):
                built = GAME / "frontend_build" / relative
                self.assertTrue(built.is_file(), "missing in frontend_build; rebuild EduRunner")
                self.assertEqual(normalized(built), normalized(source),
                                 "frontend_build differs from public; edit public/ and rebuild EduRunner")

    def test_server_reads_rules_from_public_and_serves_frontend_build(self):
        server = (GAME / "server.js").read_text(encoding="utf-8")
        self.assertIn("require('./public/js/game-rules')", server)
        self.assertIn("path.join(__dirname, 'frontend_build')", server)


if __name__ == "__main__":
    unittest.main()
