"""GAME-V15: the Bearer check for the gateway's internal calls (moved out of the engine bridge)."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cloud.identity import IdentityError  # noqa: E402
from cloud.internal_auth import require_internal_bearer  # noqa: E402

SECRET = "s" * 32


class InternalAuthTests(unittest.TestCase):
    def check(self, env, header):
        with mock.patch.dict(os.environ, env, clear=False):
            if "THINKGROW_ENGINE_BRIDGE_SECRET" not in env:
                os.environ.pop("THINKGROW_ENGINE_BRIDGE_SECRET", None)
            try:
                require_internal_bearer(header)
            except IdentityError as error:
                return error.status, error.code
        return None

    def test_missing_secret_is_503(self):
        self.assertEqual(self.check({}, "Bearer " + SECRET), (503, "ENGINE_NOT_CONFIGURED"))

    def test_short_secret_is_503(self):
        env = {"THINKGROW_ENGINE_BRIDGE_SECRET": "x" * 31}
        self.assertEqual(self.check(env, "Bearer " + "x" * 31), (503, "ENGINE_NOT_CONFIGURED"))

    def test_wrong_or_missing_bearer_is_401(self):
        env = {"THINKGROW_ENGINE_BRIDGE_SECRET": SECRET}
        for header in ("", "Bearer", "Bearer " + "t" * 32, SECRET, "bearer " + SECRET, "Bearer " + SECRET + "x"):
            with self.subTest(header=header):
                self.assertEqual(self.check(env, header), (401, "ENGINE_BRIDGE_AUTH_REQUIRED"))

    def test_non_ascii_header_is_401_not_a_server_error(self):
        env = {"THINKGROW_ENGINE_BRIDGE_SECRET": SECRET}
        for header in ("Bearer " + "\u00e9" * 32, "Bearer " + SECRET + "\ud55c", "B\u00ebarer " + SECRET):
            with self.subTest(header=header):
                self.assertEqual(self.check(env, header), (401, "ENGINE_BRIDGE_AUTH_REQUIRED"))

    def test_unpaired_surrogate_header_is_401_not_a_server_error(self):
        # str.encode("utf-8") refuses a lone surrogate; the check must still answer 401.
        env = {"THINKGROW_ENGINE_BRIDGE_SECRET": SECRET}
        for header in ("Bearer " + "\ud800" * 32, "Bearer " + SECRET + "\udfff"):
            with self.subTest(header=ascii(header)):
                self.assertEqual(self.check(env, header), (401, "ENGINE_BRIDGE_AUTH_REQUIRED"))

    def test_the_right_bearer_passes(self):
        self.assertIsNone(self.check({"THINKGROW_ENGINE_BRIDGE_SECRET": SECRET}, "Bearer " + SECRET))

    def test_api_server_uses_it_for_server_games_and_has_no_engine_route(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "cloud", "api_server.py"), encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("require_internal_bearer", source)
        self.assertNotIn("/internal/engines/", source)
        self.assertNotIn("engine_bridge", source)
        self.assertFalse(os.path.exists(os.path.join(root, "cloud", "engine_bridge.py")))


if __name__ == "__main__":
    unittest.main()
