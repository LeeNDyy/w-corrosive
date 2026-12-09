import unittest

import numpy as np

from nkt_agent.classification_feature_study import calcium_share, study_models


class FeatureStudyTests(unittest.TestCase):
    def test_share_handles_zeros_and_missing_values(self):
        values = np.array([[10, 30], [10, 0], [0, 0], [np.nan, 3], [4, np.nan]])
        np.testing.assert_allclose(
            calcium_share(values).ravel(), [0.25, 1, np.nan, np.nan, np.nan], equal_nan=True
        )

    def test_study_does_not_change_baseline_preprocessing(self):
        models = study_models()
        base_preprocess = models['baseline'].named_steps['preprocess']
        self.assertEqual(len(base_preprocess.transformers), 2)
        self.assertEqual(len(models['calcium_share'].named_steps['preprocess'].transformers), 3)
        self.assertFalse(base_preprocess.transformers[0][1].add_indicator)
        self.assertTrue(models['numeric_missing_indicators'].named_steps['preprocess'].transformers[0][1].add_indicator)


if __name__ == '__main__':
    unittest.main()
