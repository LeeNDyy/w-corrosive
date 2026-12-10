"""Проверки изоляции отбора и агрегированной диагностики."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np


@unittest.skipUnless(importlib.util.find_spec('tabpfn'), 'TabPFN не установлен')
class SelectedFourStudyTest(unittest.TestCase):
    def test_duplicates_report_irreducible_errors_without_values(self):
        from nkt_agent.classification_selected_four_study import duplicates
        X = np.array([[1, None], [1, np.nan], [1, None], [2, 'x']], dtype=object)
        result = duplicates(X, np.array([0, 0, 1, 1]))
        self.assertEqual(result['conflicting_vectors'], 1)
        self.assertEqual(result['rows_in_conflicting_vectors'], 3)
        self.assertEqual(result['minimum_errors_for_deterministic_input_classifier'], 1)
        self.assertNotIn('x', str(result))

    def test_importance_selects_twenty_and_masks_other_columns(self):
        from nkt_agent.classification_selected_four_study import fit_predict
        from nkt_agent.features import FEATURE_COLUMNS, mask_features
        X = np.empty((2, len(FEATURE_COLUMNS)), dtype=object)
        X[:] = 1
        importance = np.arange(len(FEATURE_COLUMNS))
        fitted = SimpleNamespace(model_=SimpleNamespace(get_feature_importance=lambda: importance))
        class FakeModel:
            def fit(self, x, y):
                self.x = x
                return self
            def predict_proba(self, x):
                np.testing.assert_array_equal(x.astype(float), self.x.astype(float))
                return np.tile([.3, .7], (len(x), 1))
        with patch('nkt_agent.classification_selected_four_study.NativeCatBoost') as cat:
            cat.return_value.fit.return_value = fitted
            model = FakeModel()
            _, selected = fit_predict(X, np.array([0, 1]), X, 20, lambda: model)
        self.assertEqual(selected, tuple(FEATURE_COLUMNS[-20:]))
        np.testing.assert_array_equal(model.x.astype(float), mask_features(X, tuple(FEATURE_COLUMNS[:-20])).astype(float))
        cat.return_value.fit.assert_called_once()

    def test_nested_selector_fits_only_prediction_training_groups(self):
        from nkt_agent.features import FEATURE_COLUMNS
        from nkt_agent.classification_selected_four_study import run_study, choose_threshold
        from nkt_agent.validation import grouped_splits, stratified_splitter, validate_folds
        n = 100
        groups = np.arange(n) // 2
        y = groups % 2
        X = np.zeros((n, len(FEATURE_COLUMNS)), dtype=object)
        X[:, 0] = groups
        for i in range(25, len(FEATURE_COLUMNS)):
            X[:, i] = 'a'
        folds = validate_folds(y, groups, grouped_splits(stratified_splitter(), y, groups, 'test'),
                               classification=True, purpose='test')
        train = SimpleNamespace(X=X, y=y, groups=groups)
        prepared = SimpleNamespace(classification=SimpleNamespace(train=train, folds=folds),
                                   source_sha256='source', partition_sha256='partition')
        events = []
        def selector(x, labels, count):
            events.append(('select', frozenset(x[:, 0]), count))
            return FEATURE_COLUMNS if count is None else FEATURE_COLUMNS[:count]
        class FakeModel:
            def __init__(self, **kwargs):
                self_test.assertEqual(kwargs['n_estimators'], 4)
            def fit(self, x, labels):
                self.groups = frozenset(x[:, 0])
                self_test.assertEqual(events[-1][1], self.groups)
                events.append(('fit', self.groups))
                return self
            def predict_proba(self, x):
                self_test.assertFalse(self.groups.intersection(x[:, 0]))
                events.append(('predict', frozenset(x[:, 0])))
                p = np.where(np.asarray(x[:, 0], dtype=int) % 2, .8, .2)
                return np.column_stack((1-p, p))
        self_test = self
        with tempfile.TemporaryDirectory() as tmp, \
             patch('nkt_agent.classification_selected_four_study.validate_checkpoint', return_value=Path('unused')), \
             patch('nkt_agent.classification_selected_four_study.prepare_data', return_value=prepared), \
             patch('nkt_agent.classification_selected_four_study.selected_features', side_effect=selector), \
             patch('nkt_agent.classification_selected_four_study.ResearchTabPFN', FakeModel), \
             patch('nkt_agent.classification_selected_four_study.choose_threshold', wraps=choose_threshold) as threshold:
            result = run_study('unused', str(Path(tmp) / 'result.json'))
            self.assertEqual(threshold.call_count, 10)
            for i, (fit, valid) in enumerate(folds):
                for call in threshold.call_args_list[2*i:2*i+2]:
                    np.testing.assert_array_equal(call.args[0], y[fit])
                    np.testing.assert_array_equal(call.args[1], np.where(y[fit], .8, .2))
            class InterruptedModel(FakeModel):
                count = 0
                def predict_proba(self, x):
                    type(self).count += 1
                    if type(self).count == 7:
                        raise RuntimeError('interrupted')
                    return super().predict_proba(x)
            partial = Path(tmp) / 'partial.json'
            with patch('nkt_agent.classification_selected_four_study.ResearchTabPFN', InterruptedModel):
                with self.assertRaisesRegex(RuntimeError, 'interrupted'):
                    run_study('unused', str(partial))
            saved = json.loads(partial.read_text())
            self.assertFalse(saved['complete'])
            self.assertFalse(saved['results']['top20']['complete'])
            self.assertEqual(len(saved['results']['top20']['folds']), 1)
        self.assertTrue(result['complete'])
        self.assertEqual(sum(event[0] == 'select' for event in events), 5 * 6 + 7)
        for name in ('top20',):
            self.assertEqual(len(result['results'][name]['folds']), 5)
            self.assertEqual(result['results'][name]['nested_rules']['precision']['recall'], 1.0)


if __name__ == '__main__':
    unittest.main()
