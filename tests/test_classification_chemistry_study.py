import unittest
import numpy as np

from nkt_agent.classification_chemistry_study import chemistry_combinations, models, INPUTS
from nkt_agent.features import FEATURE_COLUMNS


class ChemistryStudyTests(unittest.TestCase):
    def test_units_and_interactions(self):
        x = [[9, 3, 8, 35.45, 61.0168, 50, 6, 80],
             [0, 0, 0, 0, 10, 0, 7, 0]]
        got = chemistry_combinations(x)
        expected = [[np.log(10)/2, np.log(4)/2, np.log(9)/2, np.log(2), -np.log(10), 0.8*np.log(10)],
                    [0, 0, 0, 0, 0, 0]]
        np.testing.assert_allclose(got, expected)

    def test_invalid_and_missing_inputs_do_not_become_zero(self):
        x = [[np.nan, -1, 2, 1, 0, 50, 7, 20],
             [2, 3, 4, -1, 1, 101, 15, -274]]
        got = chemistry_combinations(x)
        np.testing.assert_array_equal(np.isnan(got[0]), [True, True, False, True, True, True])
        self.assertTrue(np.isnan(got[1]).all())

    def test_baseline_unchanged_and_derived_inputs_are_existing_features(self):
        variants = models()
        base = variants['baseline_hgb'].named_steps['preprocess'].transformers
        extra = variants['chemistry_hgb'].named_steps['preprocess'].transformers
        self.assertEqual(len(base), 2)
        self.assertEqual(len(extra), 3)
        self.assertEqual(extra[-1][2], [FEATURE_COLUMNS.index(name) for name in INPUTS])
        self.assertTrue(set(INPUTS) <= set(FEATURE_COLUMNS))


if __name__ == '__main__':
    unittest.main()
