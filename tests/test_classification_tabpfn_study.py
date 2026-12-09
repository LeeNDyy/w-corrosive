"""Проверка порядка признаков для необязательного исследования TabPFN 2.0.9."""
import importlib.util
import unittest


@unittest.skipUnless(importlib.util.find_spec('tabpfn'), 'TabPFN не установлен')
class TabPFNColumnsTest(unittest.TestCase):
    def test_internal_encoder_preserves_categorical_indices(self):
        import numpy as np
        from sklearn.base import clone
        from sklearn.preprocessing import FunctionTransformer
        from tabpfn.utils import _fix_dtypes, _get_ordinal_encoder
        from nkt_agent.classification_tabpfn_study import N_CATEGORICAL, tabpfn_columns
        from nkt_agent.features import FEATURE_COLUMNS, NUMERIC_FEATURES

        X = np.empty((3, len(FEATURE_COLUMNS)), dtype=object)
        X[:, :len(NUMERIC_FEATURES)] = np.arange(3)[:, None] + 1.5
        X[:, len(NUMERIC_FEATURES):] = [['a'] * N_CATEGORICAL, ['b'] * N_CATEGORICAL,
                                      ['c'] * N_CATEGORICAL]
        reordered = clone(FunctionTransformer(tabpfn_columns, validate=False)).transform(X)
        self.assertEqual(reordered[0, :N_CATEGORICAL].tolist(), ['a'] * N_CATEGORICAL)
        encoder = _get_ordinal_encoder()
        encoder.fit(_fix_dtypes(reordered, cat_indices=list(range(N_CATEGORICAL))))
        self.assertEqual(list(encoder.transformers_[0][2]), list(range(N_CATEGORICAL)))


if __name__ == '__main__':
    unittest.main()
