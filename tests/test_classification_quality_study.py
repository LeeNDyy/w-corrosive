import unittest

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin

from nkt_agent.classification import choose_threshold
from nkt_agent.classification_quality_study import (
    DEFERRED_FEATURES, QUALITY_FIELDS, evaluate, group_folds, quality_masks,
)
from nkt_agent.features import FEATURE_COLUMNS, mask_features
from nkt_agent.validation import Partition


class RecordingClassifier(ClassifierMixin, BaseEstimator):
    seen = []

    def fit(self, X, y):
        self.fit_ids_ = set(X[:, 0])
        self.classes_ = np.array([0, 1])
        return self

    def predict_proba(self, X):
        self.seen.append((self.fit_ids_, set(X[:, 0])))
        p = X[:, 1].astype(float)
        return np.column_stack((1 - p, p))


class QualityStudyTests(unittest.TestCase):
    def test_quality_flags_use_missing_or_inconsistent_measurements(self):
        X = np.empty((4, len(FEATURE_COLUMNS)), dtype=object)
        X[:] = None
        indices = [FEATURE_COLUMNS.index(field) for field in QUALITY_FIELDS]
        X[:, indices] = [
            [1200, 1100, 825, 0, 0],
            [1200, 1300, 825, 100, 25],
            [1200, 1100, 1225, 100, 25],
            [1200, 1100, np.nan, 100, 25],
        ]
        depth, missing = quality_masks(X)
        np.testing.assert_array_equal(depth, [False, True, True, False])
        np.testing.assert_array_equal(missing, [False, False, False, True])

    def test_feature_mask_does_not_change_source(self):
        X = np.full((2, len(FEATURE_COLUMNS)), 5, dtype=object)
        filtered = mask_features(X, DEFERRED_FEATURES)
        for field in DEFERRED_FEATURES[:2]:
            self.assertTrue(np.isnan(filtered[0, FEATURE_COLUMNS.index(field)]))
        self.assertIsNone(filtered[0, FEATURE_COLUMNS.index(DEFERRED_FEATURES[-1])])
        np.testing.assert_array_equal(X, 5)

    def test_filter_applies_to_fit_and_evaluation_covers_all_rows(self):
        RecordingClassifier.seen = []
        y = np.tile([0, 1], 12)
        rows = np.arange(len(y))
        data = Partition(np.column_stack((rows, np.where(y, .8, .2))), y, rows // 2, rows)
        eligible = data.groups != 2
        folds = group_folds(data, rows, 3)
        inner = tuple(group_folds(data, fit, 2) for fit, _ in folds)
        result = evaluate(data, RecordingClassifier(), eligible, folds, inner, eligible)
        self.assertEqual(result["all"]["rows"], len(y))
        self.assertEqual(result["all"]["positives"], 12)
        self.assertEqual(result["segments"]["flagged"]["rows"], 2)
        self.assertEqual(result["segments"]["flagged"]["positives"], 1)
        self.assertEqual(result["all"]["average_precision"], 1.0)
        for fit, valid in RecordingClassifier.seen:
            self.assertTrue(fit.issubset(set(rows[eligible])))
            self.assertTrue({row // 2 for row in fit}.isdisjoint(row // 2 for row in valid))

    def test_defense_threshold_optimizes_f1(self):
        y = np.array([1] * 10 + [0, 1] * 5 + [0] * 20)
        scores = np.repeat([0.9, 0.6, 0.1], [10, 10, 20])
        precision, _ = choose_threshold(y, scores)
        defense, met = choose_threshold(y, scores, objective="defense")
        self.assertEqual(precision["threshold"], .9)
        self.assertEqual(defense["threshold"], .6)
        self.assertIsNone(met)


if __name__ == "__main__":
    unittest.main()
