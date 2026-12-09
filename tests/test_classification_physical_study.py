import unittest
import numpy as np

from nkt_agent.classification_physical_study import (COMBINATION_INPUTS, NNO, PHYSICAL_CATEGORICAL,
                                                       PHYSICAL_NUMERIC, physical_combinations, study_models)
from nkt_agent.features import FEATURE_COLUMNS


class PhysicalStudyTests(unittest.TestCase):
    def test_combinations_units_and_invalid_inputs(self):
        values = np.array([[200, 75, 120, 20, 40, 10],
                           [100, 101, 2, 5, -1, 2],
                           [np.nan, 40, np.nan, 2, 1, np.nan],
                           [0, 0, 0, 0, 0, 0]])
        actual = physical_combinations(values)
        np.testing.assert_allclose(actual, [[150, 100, 50], [np.nan, -3, np.nan],
                                            [np.nan, np.nan, np.nan], [0, 0, 0]], equal_nan=True)

    def test_inputs_exclude_targets_and_include_nno_only_when_requested(self):
        self.assertNotIn(NNO, PHYSICAL_NUMERIC)
        self.assertTrue(set(COMBINATION_INPUTS) <= set(FEATURE_COLUMNS))
        self.assertNotIn('Пласт', PHYSICAL_CATEGORICAL)
        for nno in (0, 1):
            for combos in (0, 1):
                model = study_models()[f'physical_nno_{nno}_combinations_{combos}']
                transformers = model.named_steps['preprocess'].transformers
                indices = transformers[0][2]
                self.assertEqual(FEATURE_COLUMNS.index(NNO) in indices, bool(nno))
                self.assertEqual(any(name == 'physical' for name, *_ in transformers), bool(combos))
                self.assertTrue(all(0 <= i < len(FEATURE_COLUMNS) for _, _, cols in transformers for i in cols))
