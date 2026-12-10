"""Проверки протокола исследования скорости без реальных весов."""
import importlib.util
import unittest
from types import SimpleNamespace
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec('tabpfn'), 'TabPFN не установлен')
class SpeedStudyTest(unittest.TestCase):
    def test_estimator_count_is_only_overridden_for_research(self):
        import tabpfn
        from nkt_agent.classification_tabpfn_speed_study import ResearchTabPFN
        from nkt_agent.tabpfn_model import LocalTabPFNV2

        calls = []
        def constructor(*args, **kwargs):
            calls.append(kwargs)
        def fake_fit(model, X, y):
            tabpfn.TabPFNClassifier(n_estimators=4, device='cpu')
            return model
        with patch.object(tabpfn, 'TabPFNClassifier', constructor), patch.object(LocalTabPFNV2, 'fit', fake_fit):
            ResearchTabPFN(checkpoint='unused', n_estimators=2).fit(None, None)
            self.assertIs(tabpfn.TabPFNClassifier, constructor)
        self.assertEqual(calls, [{'n_estimators': 2, 'device': 'cpu'}])

    def test_threshold_uses_inner_oof_and_groups_do_not_overlap(self):
        import numpy as np
        from sklearn.base import BaseEstimator
        from nkt_agent.classification_tabpfn_speed_study import evaluate
        from nkt_agent.validation import grouped_splits, stratified_splitter, validate_folds

        events = []
        class FakeModel(BaseEstimator):
            def __init__(self, n_estimators=1):
                self.n_estimators = n_estimators
            def fit(self, X, y):
                self.train_ids = set(X[:, 1])
                events.append(('fit', len(X)))
                return self
            def predict_proba(self, X):
                self_test.assertFalse(self.train_ids.intersection(X[:, 1]))
                events.append(('predict', len(X)))
                p = np.where(X[:, 1] % 2, .8, .2)
                return np.column_stack((1 - p, p))

        self_test = self
        ids = np.arange(100)
        groups = ids // 2
        y = groups % 2
        train = SimpleNamespace(X=np.column_stack((ids, groups)), y=y, groups=groups)
        outer = validate_folds(y, groups, grouped_splits(stratified_splitter(), y, groups, 'test'),
                               classification=True, purpose='test')
        def threshold(inner_y, scores, *, objective):
            self.assertEqual(objective, 'precision')
            self.assertEqual(len(inner_y), 80)
            self.assertTrue(np.all(np.isfinite(scores)))
            events.append(('threshold', len(inner_y)))
            return {'threshold': .5}, True
        with patch('nkt_agent.classification_tabpfn_speed_study.choose_threshold', threshold):
            result = evaluate(FakeModel(), train, outer)
        self.assertEqual(result['nested_precision_goal']['precision'], 1.0)
        self.assertEqual(result['nested_precision_goal']['recall'], 1.0)
        self.assertEqual(sum(event[0] == 'threshold' for event in events), 5)
        for i, event in enumerate(events):
            if event[0] == 'threshold':
                self.assertEqual(events[i + 1], ('fit', 80))
                self.assertEqual(events[i + 2], ('predict', 20))


if __name__ == '__main__':
    unittest.main()
