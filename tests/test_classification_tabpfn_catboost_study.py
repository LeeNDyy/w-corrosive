"""Проверка состава ансамбля и отсутствия пересечений групп в эксперименте."""
import importlib.util
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np


@unittest.skipUnless(importlib.util.find_spec('tabpfn') and importlib.util.find_spec('catboost'),
                     'Нужны зависимости исследования')
class EnsembleStudyTest(unittest.TestCase):
    def test_equal_weights_and_invalid_scores(self):
        from nkt_agent.classification_tabpfn_catboost_study import combine
        np.testing.assert_allclose(combine({'tabpfn_v2': [0.2, 0.9], 'catboost_native': [0.4, 0.3]}), [0.3, 0.6])
        with self.assertRaises(ValueError):
            combine({'tabpfn_v2': [0.2], 'catboost_native': [float('nan')]})
        with self.assertRaises(ValueError):
            combine({'tabpfn_v2': [0.2], 'catboost_native': [0.1, 0.3]})

    def test_nested_fits_never_predict_on_training_groups(self):
        from nkt_agent import classification_tabpfn_catboost_study as study
        from nkt_agent.validation import grouped_splits, stratified_splitter
        groups = np.repeat(np.arange(50), 2)
        y = np.tile([0, 1], 50)
        X = np.column_stack((groups, y))
        train = SimpleNamespace(X=X, y=y, groups=groups)
        task = SimpleNamespace(train=train, folds=grouped_splits(stratified_splitter(), y, groups, 'test'))
        prepared = SimpleNamespace(classification=task, source_sha256='source', partition_sha256='partition')
        calls = []

        class FakeFitted:
            def __init__(self, fit_groups, name):
                self.fit_groups = set(fit_groups)
                self.name = name

            def predict_proba(self, features):
                self_test.assertFalse(self.fit_groups.intersection(features[:, 0]))
                p = np.where(features[:, 1] == 1, .8, .2)
                if self.name == 'catboost_native':
                    p = np.where(features[:, 1] == 1, .6, .4)
                return np.column_stack((1 - p, p))

        def fake_fit(model, features, labels, name):
            calls.append(name)
            return FakeFitted(features[:, 0], name)

        self_test = self
        with patch.object(study, 'validate_checkpoint', return_value='checkpoint'), \
             patch.object(study, 'prepare_data', return_value=prepared), \
             patch.object(study, 'fit_checked', side_effect=fake_fit):
            result = study.run_study('checkpoint')
        self.assertEqual(len(calls), 60)
        self.assertEqual(set(result['results']), {'tabpfn_v2', 'catboost_native', 'equal_weight_ensemble'})
        self.assertEqual(len(result['results']['equal_weight_ensemble']['folds']), 5)
        self.assertEqual(result['results']['equal_weight_ensemble']['nested_precision_goal']['recall'], 1.0)


if __name__ == '__main__':
    unittest.main()
