"""Golden contract for the marketplace search (plan 4-5, step a4).

tests/fixtures/marketplace_search_golden_4_5.json was recorded from
MarketplaceSearchMixin._search before that method was split into smaller private
methods. Each case seeds a synthetic marketplace and replays its searches through
the public MarketplaceService.search (tests/golden_marketplace_search.py), comparing
the result or error, the cursor of every page and the ordered storage calls of every
step. The behavioural tests in tests/test_marketplace.py, test_marketplace_popular.py
and the others stay as they are. Synthetic data only.
"""
import json
import unittest

from golden_marketplace_search import CASES, FIXTURE, run_all


def load():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


class MarketplaceSearchGoldenTests(unittest.TestCase):
    def test_fixture_covers_errors_kinds_cursors_and_calls(self):
        data = load()
        steps = [step for case in data["cases"] for step in case["expected"]]
        self.assertFalse([step for step in steps if "exception" in step])
        codes = {step["error"]["code"] for step in steps if "error" in step}
        self.assertEqual(codes, {"INVALID_REQUEST", "CLASS_ACCESS_DENIED"})
        self.assertGreaterEqual(len([step for step in steps if "error" in step]), 30)
        rows = data["rows"]
        seen_types = {rows[key]["type"] for ref in data["lists"].values() for key in ref}
        self.assertEqual(seen_types, {"problem", "game", "game_content", "class_material"})
        ids = {rows[key]["id"] for ref in data["lists"].values() for key in ref}
        for expected in ("p01", "g01", "s01", "c01", "m01", "builtin-drawer-sort"):
            self.assertIn(expected, ids)
        cursors = [step["result"]["next_cursor"] for step in steps if step.get("result", {}).get("next_cursor")]
        self.assertTrue([cursor for cursor in cursors if isinstance(cursor, dict) and "done" in cursor])
        self.assertTrue([cursor for cursor in cursors if isinstance(cursor, str) and cursor.startswith("p:")])
        # Every cursor-following case ends with a page that has no next cursor.
        for case in data["cases"]:
            for index, call in enumerate(case["args"]["calls"]):
                if call[2]:
                    pages = [step for step in case["expected"] if step["call"] == index]
                    self.assertTrue(pages, (case["name"], call))
                    self.assertFalse(pages[-1]["result"]["next_cursor"])
        # A successful step records its storage reads, and the stored sequences are the ones used.
        for step in steps:
            self.assertIn(step["db_calls"], data["calls"])
        popular = [case for case in data["cases"] if case["name"] == "popular_counts_recomputed"][0]
        self.assertEqual(popular["expected"][0]["writes"][0]["path"], "marketplacePopular/current")

    def test_fixture_args_match_the_case_builders(self):
        recorded = [{"name": case["name"], "args": case["args"]} for case in load()["cases"]]
        self.assertEqual(recorded, CASES())

    def test_service_matches_recorded_results(self):
        data = load()
        cases, tables = run_all(CASES())
        for recorded, live in zip(data["cases"], cases):
            with self.subTest(name=recorded["name"]):
                self.assertEqual(live["expected"], recorded["expected"])
        self.assertEqual(len(cases), len(data["cases"]))
        for name, table in tables.items():
            with self.subTest(table=name):
                self.assertEqual(table, data[name])


if __name__ == "__main__":
    unittest.main()
