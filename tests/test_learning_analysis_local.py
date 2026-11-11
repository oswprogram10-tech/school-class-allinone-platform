"""The local LAN server's response analysis follows the online golden (W4).

서버/essay_features.py kept its own copy of the response analysis that W3 moved
to cloud/learning_analysis.py. Replaying the W3 golden
(tests/fixtures/learning_analysis_golden_w3.json, recorded from the online
service) through EssayFeatureMixin's same-named methods showed the local copy
had the same contract; it keeps both servers on one result after the local
methods started delegating to the shared module. Synthetic inputs only.
"""
import unittest

from test_learning_analysis import METHODS, call, load_cases

from cloud import learning_analysis
import 서버.essay_features as essay_features


class LocalLearningAnalysisGoldenTests(unittest.TestCase):
    def test_local_methods_match_recorded_results(self):
        mixin = object.__new__(essay_features.EssayFeatureMixin)
        for index, case in enumerate(load_cases()):
            with self.subTest(index=index, kind=case["kind"], name=case["name"]):
                method = getattr(mixin, METHODS[case["kind"]])
                self.assertEqual(call(method, case), case["expected"])

    def test_local_methods_use_the_shared_module(self):
        self.assertIs(essay_features.learning_analysis, learning_analysis)
        self.assertNotIn("normalize_text", vars(essay_features))


if __name__ == "__main__":
    unittest.main()
