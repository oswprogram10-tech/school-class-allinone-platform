"""Golden contract for the classroom retention deletion (plan 4-5, step c2).

tests/fixtures/retention_deletion_local_golden_4_5.json was recorded from
EssayStage4Mixin.execute_retention_deletion before that method was split into
smaller private methods. Each case builds a synthetic world in a temporary SQLite
file and replays the call through tests/golden_retention_deletion_local.py,
comparing the result or error, every SQL statement in order (with arguments,
rowcounts and fetched rows), COMMIT / ROLLBACK, the end state of every table and
the pre-deletion backup files. A failure sweep makes each storage call fail in
turn and compares what happens next. The behavioural tests in
tests/test_essay_stage4.py stay as they are. Synthetic data only.
"""
import unittest

from golden_retention_deletion_local import (
    CASES, FIXTURE, SWEEP_BASE, load_fixture, run_case, run_sweep_step, sweep_plan, unpack, world_state)


class RetentionDeletionLocalGoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = load_fixture()

    def expected(self, case):
        return unpack(case["expected"], self.fixture)

    def test_fixture_is_small_and_args_match_the_case_builders(self):
        self.assertLessEqual(FIXTURE.stat().st_size, 200 * 1024)
        recorded = [{"name": case["name"], "args": case["args"]} for case in self.fixture["cases"]]
        self.assertEqual(recorded, CASES())

    def test_fixture_covers_every_exit(self):
        outcomes = {case["name"]: self.expected(case)["outcome"] for case in self.fixture["cases"]}
        statuses = sorted({(o["error"]["status"], o["error"]["message"]) for o in outcomes.values()
                           if "error" in o and "status" in o["error"]})
        self.assertEqual(outcomes["e_legacy_transcripts_other_error"]["error"]["type"], "DatabaseError")
        self.assertEqual([status for status, _ in statuses], [400, 400, 400, 400, 403, 403, 403, 403, 500])
        executed = [name for name, o in outcomes.items() if "result" in o]
        self.assertEqual(len(executed), 11)
        # Several answers are deleted in one run, so the clean-up loop's count/delete pairing
        # is pinned whatever order the set of answer ids is iterated in.
        many = self.expected(next(c for c in self.fixture["cases"] if c["name"] == "ok_many_answers_deleted"))
        self.assertEqual(many["outcome"]["result"]["deleted_answers_count"], 3)
        self.assertIn(["set-loop", 4], many["events"])
        # Each deletion step returns counts that all differ, so a swapped return order shows.
        distinct = outcomes["ok_distinct_counts"]["result"]
        self.assertEqual([distinct[key] for key in (
            "deleted_answers_count", "deleted_gradings_count", "deleted_media_count", "deleted_transcripts_count",
            "deleted_game_content_sessions_count", "deleted_game_content_participants_count",
            "deleted_game_content_progress_count", "deleted_game_content_attempts_count")], [1, 2, 3, 4, 5, 6, 7, 8])
        for case in self.fixture["cases"]:
            record = self.expected(case)
            events = record["events"]
            if "result" in record["outcome"]:
                # The backup is taken and checked before the first DELETE, and the write
                # transaction commits once, after the audit row.
                first_delete = next(i for i, e in enumerate(events) if e[0] == "x" and e[2].startswith("DELETE"))\
                    if any(e[0] == "x" and e[2].startswith("DELETE") for e in events) else len(events)
                backup = next(i for i, e in enumerate(events) if e[0] == "backup")
                self.assertLess(backup, first_delete, case["name"])
                self.assertEqual([e for e in events if e[0] == "tx"], [["tx", "w1", "COMMIT"]])
                self.assertEqual(len(record["backups"]), 1)
                self.assertEqual(record["backups"][0]["integrity"], "ok")
            elif record["events"]:
                # A refused run changes nothing: the write transaction is rolled back.
                self.assertEqual(record["diff"], {}, case["name"])
                self.assertEqual([e for e in events if e[0] == "tx"], [["tx", "w1", "ROLLBACK"]], case["name"])
        for name in ("e_backup_integrity_none", "e_backup_integrity_bad"):
            record = self.expected(next(case for case in self.fixture["cases"] if case["name"] == name))
            self.assertEqual(record["backups"], [])

    def test_worlds_match_recorded_start_states(self):
        for world, state in self.fixture["worlds"].items():
            with self.subTest(world=world):
                self.assertEqual(world_state(world), unpack(state, self.fixture))

    def test_service_matches_recorded_cases(self):
        for case in self.fixture["cases"]:
            with self.subTest(name=case["name"]):
                self.assertEqual(run_case(case["args"]), self.expected(case))

    def test_failure_sweep_matches_recording(self):
        sweep = self.fixture["sweep"]
        self.assertEqual(sweep["base"], SWEEP_BASE)
        base_args, plan, kinds = sweep_plan()
        self.assertEqual(kinds, sweep["call_kinds"])
        self.assertEqual(plan, [[k, mode] for k, mode, _ in sweep["steps"]])
        base_events = run_case(base_args)["events"]
        for k, mode, index in sweep["steps"]:
            with self.subTest(k=k, mode=mode):
                expected = unpack(sweep["outcomes"][index], self.fixture)
                self.assertTrue(expected["prefix_matches_base"])
                self.assertEqual(run_sweep_step(base_args, base_events, k, mode), expected)


if __name__ == "__main__":
    unittest.main()
