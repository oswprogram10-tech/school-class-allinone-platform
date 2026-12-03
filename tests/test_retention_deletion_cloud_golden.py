"""Golden replay for EvaluationMaterialsService.execute_retention_deletion (plan 4-5, step c1).

Replays every synthetic case and the fault sweep of tests/golden_retention_deletion_cloud.py
and checks the storage calls (order included), the result or error, and the end state against
tests/fixtures/retention_deletion_cloud_golden_4_5.json, which was recorded from the unsplit
method. The fixture is never rewritten here.
"""
import os
import sys
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

import golden_retention_deletion_cloud as golden  # noqa: E402


class RetentionDeletionCloudGoldenTests(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.expected = golden.load_fixture()
        cls.actual = golden.build_all()

    def test_case_names_match(self):
        self.assertEqual(sorted(self.actual["cases"]), sorted(self.expected["cases"]))

    def test_each_case_matches_the_recording(self):
        for name, expected in self.expected["cases"].items():
            with self.subTest(case=name):
                actual = self.actual["cases"][name]
                self.assertEqual(actual["outcome"], expected["outcome"])
                self.assertEqual(actual.get("calls"), expected.get("calls"))
                self.assertEqual(actual.get("diff"), expected.get("diff"))
                self.assertEqual(actual.get("calls_summary"), expected.get("calls_summary"))
                self.assertEqual(actual.get("diff_summary"), expected.get("diff_summary"))
                self.assertEqual(actual.get("end"), expected.get("end"))

    def test_fault_sweep_matches_the_recording(self):
        expected = self.expected["sweep"]
        actual = self.actual["sweep"]
        self.assertEqual((actual["case"], actual["n"]), (expected["case"], expected["n"]))
        self.assertEqual(len(actual["entries"]), len(expected["entries"]))
        for got, want in zip(actual["entries"], expected["entries"]):
            with self.subTest(k=want["k"], call=want["call"], mode=want["mode"]):
                self.assertEqual(got, want)

    def test_written_contents_match_the_recording(self):
        for key, value in self.expected["values"].items():
            with self.subTest(value=key):
                self.assertEqual(self.actual["values"].get(key), value)
        self.assertEqual(sorted(self.actual["values"]), sorted(self.expected["values"]))


if __name__ == "__main__":
    unittest.main()
