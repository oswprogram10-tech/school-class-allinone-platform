"""Joining a game room: a wrong code is refused and attempts are rate limited (join_room).

Uses the in-memory Firestore double from test_game_room_stop; no real Firebase.
The game is an installed module (``mod1``), not one of REMOVED_ENGINE_GAME_IDS.
The limits asserted here are the defaults of cloud/rate_limiter.check_rate_limit
(5 failed attempts, then 429 TOO_MANY_ATTEMPTS).
The double has no ``db.transaction``, so only the in-process attempt cache is exercised;
the Firestore record shared between instances is not covered here.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from cloud import rate_limiter  # noqa: E402
from cloud.game_service import REMOVED_ENGINE_GAME_IDS, _clear_room_cache  # noqa: E402
from cloud.identity import IdentityError  # noqa: E402

try:
    from test_game_room_stop import S2, build_world  # noqa: E402
except ImportError:
    from tests.test_game_room_stop import S2, build_world  # noqa: E402

MAX_ATTEMPTS = 5
GAME_ID = "mod1"  # an installed module, not a removed engine game
IP = "203.0.113.7"


class JoinRoomCodeTests(unittest.TestCase):
    def setUp(self):
        _clear_room_cache()
        rate_limiter.reset_all_rate_limits()
        self.addCleanup(_clear_room_cache)
        self.addCleanup(rate_limiter.reset_all_rate_limits)
        self.assertNotIn(GAME_ID, REMOVED_ENGINE_GAME_IDS)
        self.db, self.svc = build_world(game_id=GAME_ID)
        self.db.put("gameModules", GAME_ID, {})

    def join(self, code):
        return self.svc.join_room(S2, GAME_ID, {"class_id": "c1", "room_code": code}, client_ip=IP)

    def assert_join_error(self, code, status, error_code):
        with self.assertRaises(IdentityError) as error:
            self.join(code)
        self.assertEqual((error.exception.status, error.exception.code), (status, error_code))

    def test_wrong_code_is_400_invalid_room_code(self):
        with self.assertRaises(IdentityError) as error:
            self.join("0000")
        self.assertEqual((error.exception.status, error.exception.code, str(error.exception)),
                         (400, "INVALID_ROOM_CODE", "참여 코드가 일치하지 않습니다."))

    def test_right_code_joins(self):
        result = self.join("1234")
        self.assertTrue(result["success"])
        self.assertIn("s2", self.db.rows["gameRooms"][f"{GAME_ID}__c1"]["participants"])

    def test_repeated_wrong_codes_lock_out_even_the_right_code(self):
        for _ in range(MAX_ATTEMPTS):
            self.assert_join_error("0000", 400, "INVALID_ROOM_CODE")
        self.assert_join_error("0000", 429, "TOO_MANY_ATTEMPTS")
        self.assert_join_error("1234", 429, "TOO_MANY_ATTEMPTS")

    def test_below_the_limit_the_right_code_still_works(self):
        for _ in range(MAX_ATTEMPTS - 1):
            self.assert_join_error("0000", 400, "INVALID_ROOM_CODE")
        self.assertTrue(self.join("1234")["success"])

    def test_success_clears_the_failed_attempts(self):
        for _ in range(MAX_ATTEMPTS - 1):
            self.assert_join_error("0000", 400, "INVALID_ROOM_CODE")
        self.assertTrue(self.join("1234")["success"])
        # The counter restarted: a full set of wrong codes is allowed again before the lockout.
        for _ in range(MAX_ATTEMPTS):
            self.assert_join_error("0000", 400, "INVALID_ROOM_CODE")
        self.assert_join_error("0000", 429, "TOO_MANY_ATTEMPTS")


if __name__ == "__main__":
    unittest.main()
