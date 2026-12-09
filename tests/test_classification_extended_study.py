import unittest
import numpy as np
from nkt_agent.classification_extended_study import counts, derived


class ExtendedStudyTests(unittest.TestCase):
    def test_derived_validity_and_missing(self):
        x = np.array([[3000, 2000, 2500, 100, 25],
                      [100, 200, np.nan, 20, 101],
                      [100, 30, 50, -1, 50]])
        result = derived(x)
        np.testing.assert_allclose(result[0], [1000, 500, 25])
        self.assertTrue(np.isnan(result[1]).all())
        np.testing.assert_allclose(result[2, :2], [70, 50])
        self.assertTrue(np.isnan(result[2, 2]))

    def test_counts_separates_specificity_and_precision(self):
        report = counts([1, 1, 0, 0, 0], [1, 0, 1, 0, 0])
        self.assertEqual((report['tp'], report['fp'], report['fn'], report['tn']), (1, 1, 1, 2))
        self.assertEqual(report['precision'], 0.5)
        self.assertEqual(report['recall'], 0.5)
        self.assertEqual(report['specificity'], 2 / 3)
