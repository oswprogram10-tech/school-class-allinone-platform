import unittest

from cloud.game_service import BUILTIN_GAMES


class EduWorldCloudCatalogTests(unittest.TestCase):
    def test_eduworld_is_listed_as_a_builtin_bundled_game(self):
        game = BUILTIN_GAMES["eduworld-3d"]

        self.assertEqual(game["title"], "EduWorld 3D")
        self.assertEqual(game["runtime_type"], "bundled-engine")
        self.assertEqual(game["student_path"], "/play/eduworld-3d/student.html")
        self.assertEqual(game["teacher_path"], "/play/eduworld-3d/teacher.html")
        self.assertTrue(game["is_builtin"])


if __name__ == "__main__":
    unittest.main()
