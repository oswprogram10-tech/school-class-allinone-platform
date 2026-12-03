"""Golden contract for the class game report (plan 4-5, step a1).

tests/fixtures/game_report_golden_4_5.json was recorded from
GameReportMixin.get_class_game_report before that method was split into smaller
private methods. Each case seeds a synthetic class world and replays its calls
through the same service method (tests/golden_game_report.py), comparing the
result or error and the ordered storage calls of every step. The behavioural
tests in tests/test_game_report.py stay as they are. Synthetic data only.
"""
import json
import unittest

from golden_game_report import CASES, FIXTURE, run_case


def load_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


class GameReportGoldenTests(unittest.TestCase):
    def test_fixture_covers_sources_kinds_and_errors(self):
        steps = [step for case in load_cases() for step in case["expected"]]
        self.assertFalse([step for step in steps if "exception" in step])
        codes = {step["error"]["code"] for step in steps if "error" in step}
        self.assertEqual(codes, {"INVALID_REQUEST", "CLASS_ACCESS_DENIED", "AUTH_REQUIRED", "ACCOUNT_INACTIVE"})
        games = [game for step in steps if "result" in step for game in step["result"]["games"]]
        self.assertEqual({game["record_kind"] for game in games}, {
            "verified_results", "sdk_server_checked", "server_checked_answers", "activity_log",
            "sdk_device_report", "participation"})
        for section in ("participation", "content_results", "server_checked_answers", "sdk_results", "activity"):
            self.assertTrue([game for game in games if game[section]], section)
        self.assertEqual({step["result"]["generated_at"] for step in steps if "result" in step},
                         {"2026-11-20T01:00:00+00:00"})
        # A successful step records its storage reads: the class check first, then the report sections.
        for step in steps:
            if "result" in step:
                calls = step["db_calls"]
                order = [calls.index(name) for name in (
                    "collection:classes", "collection:classMemberships", "collection:gameRooms",
                    "collection:gameActivityLogs", "collection:gameContentSessions")]
                self.assertEqual(order, sorted(order))

    def test_fixture_args_match_the_case_builders(self):
        recorded = [{"name": case["name"], "args": case["args"]} for case in load_cases()]
        self.assertEqual(recorded, CASES())

    def test_service_matches_recorded_results(self):
        for index, case in enumerate(load_cases()):
            with self.subTest(index=index, name=case["name"]):
                self.assertEqual(run_case(case["args"]), case["expected"])


if __name__ == "__main__":
    unittest.main()
