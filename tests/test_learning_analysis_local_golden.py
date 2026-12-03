"""Golden contract for the local class analysis (plan 4-5, step a6).

tests/fixtures/learning_analysis_local_golden_4_5.json was recorded from
EssayStage2Mixin.learning_analysis before that method was split into smaller
private methods. Each case builds a synthetic class world (tests/golden_learning_analysis_local.py)
and replays its calls through the same service method, comparing the result or
error and the ordered SQL statements of every step. The behavioural tests in
tests/test_essay_stage2.py and tests/test_essay_curriculum.py stay as they are.
Synthetic data only.
"""
import json
import unittest

from golden_learning_analysis_local import CASES, FIXTURE, run_case


def load_cases():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"]


class LearningAnalysisLocalGoldenTests(unittest.TestCase):
    def test_fixture_covers_errors_sections_and_statuses(self):
        steps = {case["name"]: case["expected"] for case in load_cases()}
        denied = [step["error"]["message"] for step in steps["access_errors"] if "error" in step]
        self.assertEqual(set(denied), {
            "접근 권한이 없습니다.", "활성 학급 접근 권한이 없습니다.",
            "공동 학급 권한이 없거나 종료되었습니다.", "이 교과 또는 작업의 권한이 없습니다."})
        # The role check runs before the class check, which runs before any section query.
        for step in steps["access_errors"]:
            if "error" in step:
                self.assertEqual(step["sql"][0], "OPEN read_connection")
                self.assertTrue(step["sql"][1].startswith("SELECT * FROM users"))
            else:
                sql = step["sql"]
                first = next(i for i, text in enumerate(sql) if text.startswith("SELECT r.student_id"))
                self.assertLess(next(i for i, text in enumerate(sql) if text.startswith("SELECT * FROM classes")), first)
        main = steps["standards_main"][0]["result"]
        self.assertEqual({row["status"] for row in main["standards_progress"]},
                         {"unlinked", "awaiting_response", "pending_review", "evaluated"})
        self.assertEqual({row["status"] for row in main["student_evidence"]},
                         {"submitted", "teacher_confirmed", "published"})
        self.assertEqual({row["reason"] for row in main["today_candidates"]},
                         {"학생 도움 요청 (□)", "고쳐 쓰기 진행 중 (▲)"})
        self.assertTrue(steps["truncate_evidence"][0]["result"]["student_evidence_truncated"])
        self.assertEqual(steps["truncate_evidence"][0]["result"]["student_evidence"]["len"], 600)
        self.assertEqual(steps["truncate_standards"][0]["result"]["standards_progress"]["len"], 200)
        self.assertEqual(steps["release_not_object"][0]["error"]["type"], "AttributeError")
        # Every step records its SQL.
        for case_steps in steps.values():
            for step in case_steps:
                self.assertIn("sql", step)

    def test_fixture_args_match_the_case_builders(self):
        recorded = [{"name": case["name"], "args": case["args"]} for case in load_cases()]
        self.assertEqual(recorded, CASES())

    def test_service_matches_recorded_results_and_sql_order(self):
        for index, case in enumerate(load_cases()):
            with self.subTest(index=index, name=case["name"]):
                self.assertEqual(run_case(case["name"], case["args"]), case["expected"])


if __name__ == "__main__":
    unittest.main()
