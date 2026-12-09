import unittest

import numpy as np

from nkt_agent.classification_short_study import CORE, FEATURE_SETS, MORE, top_n_summary
from nkt_agent.features import FEATURE_COLUMNS


class ShortStudyTests(unittest.TestCase):
    def test_feature_sets_are_unique_and_exclude_targets(self):
        self.assertEqual(len(set(CORE)), 6)
        self.assertEqual(len(set(CORE + MORE)), 12)
        self.assertEqual(FEATURE_SETS["core_2"], CORE[:2])
        self.assertEqual(len(FEATURE_SETS["core_10"]), 10)
        self.assertTrue(set(CORE + MORE).issubset(FEATURE_COLUMNS))
        self.assertEqual(FEATURE_SETS["all_33"], FEATURE_COLUMNS)

    def test_top_200_reports_selection_coverage_and_false_alarms(self):
        y = np.array([1, 0, 1, 0, 1])
        scores = np.array([.8, .9, .7, .1, .2])
        result = top_n_summary(y, scores, count=2)
        self.assertEqual(result["selected"], 2)
        self.assertEqual(result["true_positives"], 1)
        self.assertEqual(result["false_positives"], 1)
        self.assertEqual(result["precision"], .5)
        self.assertEqual(result["recall"], 1 / 3)
        self.assertEqual(result["fraction_of_rows"], .4)


if __name__ == "__main__":
    unittest.main()
