"""Проверки изоляции отбора и агрегированной диагностики."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np


@unittest.skipUnless(importlib.util.find_spec('tabpfn'), 'TabPFN не установлен')
class SelectedStudyTest(unittest.TestCase):
    def test_duplicates_report_irreducible_errors_without_values(self):
        from nkt_agent.classification_selected_study import duplicates
        X = np.array([[1, None], [1, np.nan], [1, None], [2, 'x']], dtype=object)
        result = duplicates(X, np.array([0, 0, 1, 1]))
        self.assertEqual(result['conflicting_vectors'], 1)
        self.assertEqual(result['rows_in_conflicting_vectors'], 3)
        self.assertEqual(result['minimum_errors_for_deterministic_input_classifier'], 1)
        self.assertNotIn('x', str(result))

    def test_nested_selector_fits_only_prediction_training_groups(self):
        from nkt_agent.features import FEATURE_COLUMNS
        from nkt_agent.classification_selected_study import run_study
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
                pass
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
             patch('nkt_agent.classification_selected_study.validate_checkpoint', return_value=Path('unused')), \
             patch('nkt_agent.classification_selected_study.prepare_data', return_value=prepared), \
             patch('nkt_agent.classification_selected_study.selected_features', side_effect=selector), \
             patch('nkt_agent.classification_selected_study.ResearchTabPFN', FakeModel):
            result = run_study('unused', str(Path(tmp) / 'result.json'))
        self.assertTrue(result['complete'])
        self.assertEqual(sum(event[0] == 'select' for event in events), 3 * 5 * 6)
        for name in ('all', 'top12', 'top20'):
            self.assertEqual(len(result['results'][name]['folds']), 5)
            self.assertEqual(result['results'][name]['nested_rules']['precision']['recall'], 1.0)


class NeighbourTest(unittest.TestCase):
    def test_excludes_same_well_and_detects_conflicting_neighbours(self):
        from nkt_agent.classification_neighbours_study import neighbour_summary
        from nkt_agent.features import FEATURE_COLUMNS, NUMERIC_FEATURES
        X = np.empty((4, len(FEATURE_COLUMNS)), dtype=object)
        X[:, :len(NUMERIC_FEATURES)] = 0.0
        X[:, len(NUMERIC_FEATURES):] = 'a'
        y = np.array([0, 0, 1, 1])
        groups = np.array(['a', 'a', 'b', 'b'])
        summary = neighbour_summary(X, y, groups)
        self.assertEqual(summary['all']['different_label'], 4)
        self.assertEqual(summary['nearest_distance_at_most_0_05']['rows'], 4)

    def test_zero_iqr_nonzero_difference_counts_as_maximum(self):
        from nkt_agent.classification_neighbours_study import neighbour_summary
        from nkt_agent.features import FEATURE_COLUMNS, NUMERIC_FEATURES
        X = np.empty((5, len(FEATURE_COLUMNS)), dtype=object)
        X[:, :len(NUMERIC_FEATURES)] = 0.0
        X[:, len(NUMERIC_FEATURES):] = 'a'
        X[4, 0] = 0.001
        summary = neighbour_summary(X, np.array([0, 0, 0, 0, 1]), np.arange(5))
        self.assertAlmostEqual(summary['distance_quantiles']['1'], 1 / len(FEATURE_COLUMNS))

    def test_forbidden_outcomes_are_not_features(self):
        from nkt_agent.analysis import TARGET, SPEED, CONFIDENCE, DAMAGED_STRENGTH
        from nkt_agent.features import FEATURE_COLUMNS
        for name in (TARGET, SPEED, CONFIDENCE, DAMAGED_STRENGTH):
            self.assertNotIn(name, FEATURE_COLUMNS)
        self.assertFalse(any('отказ' in feature.lower() or 'поврежден' in feature.lower()
                             or 'повреждён' in feature.lower() for feature in FEATURE_COLUMNS))


if __name__ == '__main__':
    unittest.main()
