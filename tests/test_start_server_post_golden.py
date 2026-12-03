"""Golden route table for the classroom POST handler (plan 4-5, step b8).

tests/fixtures/start_server_post_golden_4_5.json was recorded from
ClassroomHTTPHandler.do_POST (서버/start_server.py) before that method was split
into smaller private methods. Each case sends synthetic POST steps through the
socket-free handler fake (tests/golden_start_server_post.py) and compares the
return value or escaping error, the ordered calls (earlier dispatchers, session
and origin checks, essay store, message queue, response calls), the response
status, headers and body, the shared state after the step and the activity log
rows. The behavioural tests in tests/test_classroom_server.py stay as they are.
Synthetic data only; no network or listening socket.
"""
import unittest

from golden_start_server_post import CASES, DISPATCHERS, ROUTES, WHO, load_fixture, run_case


def load_cases():
    return load_fixture()


class StartServerPostGoldenTests(unittest.TestCase):
    def test_fixture_covers_routes_identities_and_outcomes(self):
        cases = load_cases()
        names = {case["name"] for case in cases}
        for who in WHO:
            for route, _, _ in ROUTES:
                self.assertIn(f"table:{route}:{who}", names)
        steps = [step for case in cases for step in case["expected"]]
        self.assertEqual({step["status"] for step in steps}, {200, 400, 403, 404, 413, None})
        self.assertEqual({step["exception"]["type"] for step in steps if "exception" in step},
                         {"RuntimeError", "EssayError"})
        # When no earlier dispatcher claims the request, all five are asked, in this order.
        chain = ["essay_api.dispatch(self)", "essay_api.dispatch->False",
                 "inquiry_api.dispatch(self)", "inquiry_api.dispatch->False",
                 "vote_gateway.relay(self,VOTE_RUNTIME)", "vote_gateway.relay->False",
                 "game_api.dispatch(self,GAME_RUNTIME,append_message,LOCAL_IP,PORT)", "game_api.dispatch->False",
                 "game_gateway.relay(self,GAME_RUNTIME,<callable>)", "game_gateway.relay->False"]
        self.assertEqual([call for call in chain if "(" in call],
                         [f"{name}({call.split('(', 1)[1]}" for name, call in zip(DISPATCHERS, chain[::2])])
        for case in cases:
            if not case["args"].get("claims"):
                for step in case["expected"]:
                    self.assertEqual(step["calls"][:10], chain, case["name"])
        self.assertTrue([step for step in steps if step["activity_logs"]])

    def test_fixture_args_match_the_case_builders(self):
        recorded = [{"name": case["name"], "args": case["args"]} for case in load_cases()]
        self.assertEqual(recorded, CASES())

    def test_handler_matches_recorded_results(self):
        for index, case in enumerate(load_cases()):
            with self.subTest(index=index, name=case["name"]):
                self.assertEqual(run_case(case["args"]), case["expected"])


if __name__ == "__main__":
    unittest.main()
