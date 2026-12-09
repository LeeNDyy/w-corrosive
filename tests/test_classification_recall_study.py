import unittest
import numpy as np
from nkt_agent.classification_recall_study import chemistry, field_split, select_recall_threshold


class RecallStudyTests(unittest.TestCase):
    def test_threshold_reaches_recall_and_preserves_ties(self):
        y = np.array([1] * 20 + [0, 0])
        scores = np.array([0.8] * 18 + [0.2, 0.1, 0.2, 0.3])
        threshold = select_recall_threshold(y, scores)
        self.assertEqual(threshold, 0.2)
        self.assertEqual(int(((scores >= threshold) & (y == 1)).sum()), 19)
        self.assertEqual(int(((scores >= threshold) & (y == 0)).sum()), 2)

    def test_field_excludes_wells_even_across_fields(self):
        fields = np.array(['A', 'B', 'B', 'C'])
        wells = np.array(['shared', 'shared', 'other', 'third'])
        fit, valid = field_split(fields, wells, 'A')
        np.testing.assert_array_equal(fit, [2, 3])
        np.testing.assert_array_equal(valid, [0])

    def test_chemistry_respects_missing_and_invalid_measurements(self):
        values = [[10, 5, 20, 100], [np.nan, 2, 1, 0], [-1, 5, -2, 3]]
        np.testing.assert_allclose(chemistry(values), [[15, 0.2], [np.nan, np.nan], [np.nan, np.nan]], equal_nan=True)


if __name__ == '__main__':
    unittest.main()
