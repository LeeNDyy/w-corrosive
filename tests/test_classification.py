import unittest
from unittest.mock import patch

import numpy as np
from scipy.sparse import issparse
from sklearn.base import BaseEstimator, ClassifierMixin, clone

from nkt_agent.analysis import InputError
from nkt_agent.classification import candidates, choose_threshold, metrics, select_model
from nkt_agent.features import FEATURE_COLUMNS, NUMERIC_FEATURES
from nkt_agent.validation import Partition


class RecordingClassifier(ClassifierMixin, BaseEstimator):
    fit_rows = []

    def fit(self, X, y):
        self.__class__.fit_rows.append(set(X[:, 0].astype(int)))
        self.classes_ = np.array([0, 1])
        return self

    def predict_proba(self, X):
        score = X[:, 1].astype(float)
        return np.column_stack((1 - score, score))


class ClassificationTests(unittest.TestCase):
    def test_sparse_logistic_matches_original_dense_pipeline_on_synthetic_data(self):
        rng = np.random.default_rng(42)
        n = 80
        numeric_count = len(NUMERIC_FEATURES)
        x = np.empty((n, len(FEATURE_COLUMNS)), dtype=object)
        x[:, :numeric_count] = rng.normal(size=(n, numeric_count))
        x[:, numeric_count:] = np.where(np.arange(n)[:, None] % 2, "A", "B")
        y = (np.asarray(x[:, 0], dtype=float) > 0).astype(int)
        sparse_pipeline = candidates()["logistic"]
        dense_pipeline = clone(sparse_pipeline)
        dense_pipeline.steps = [step for step in dense_pipeline.steps if step[0] != "sparse"]
        sparse_pipeline.fit(x, y)
        dense_pipeline.fit(x, y)
        self.assertTrue(issparse(sparse_pipeline[:-1].transform(x)))
        np.testing.assert_allclose(sparse_pipeline.predict_proba(x), dense_pipeline.predict_proba(x),
                                   rtol=1e-7, atol=1e-8)
        np.testing.assert_array_equal(sparse_pipeline.predict(x), dense_pipeline.predict(x))

    def test_hist_gradient_boosting_fits_and_predicts_with_missing_and_unknown_values(self):
        n = 80
        x = np.empty((n, len(FEATURE_COLUMNS)), dtype=object)
        x[:, :len(NUMERIC_FEATURES)] = np.arange(n)[:, None] / n
        x[:, len(NUMERIC_FEATURES):] = "A"
        x[0, 0] = np.nan
        y = (np.arange(n) >= n // 2).astype(int)
        model = candidates()["hist_gradient_boosting"]
        self.assertIs(model.named_steps["model"].early_stopping, False)
        model.fit(x, y)
        x_new = x[:2].copy()
        x_new[:, len(NUMERIC_FEATURES):] = "unseen"
        scores = model.predict_proba(x_new)
        self.assertEqual(scores.shape, (2, 2))
        self.assertTrue(np.isfinite(scores).all())
        np.testing.assert_allclose(scores.sum(axis=1), 1)

    def test_selects_target_precision_with_support_and_maximum_recall(self):
        y = np.array([1] * 10 + [0] * 10)
        scores = np.array([0.9] * 10 + [0.8] * 10)
        chosen, feasible = choose_threshold(y, scores)
        self.assertTrue(feasible)
        self.assertEqual(chosen["threshold"], 0.9)
        self.assertEqual(chosen["recall"], 1)
        self.assertEqual(chosen["positive_predictions"], 10)

    def test_falls_back_to_f1_if_target_has_insufficient_support(self):
        y = np.array([1, 1, 0, 0])
        scores = np.array([0.9, 0.8, 0.7, 0.6])
        chosen, feasible = choose_threshold(y, scores)
        self.assertFalse(feasible)
        self.assertEqual(chosen["threshold"], 0.8)
        self.assertEqual(chosen["f1"], 1)

    def test_falls_back_when_large_population_cannot_reach_target_precision(self):
        y = np.array([1] * 10 + [0] * 10)
        scores = np.full(20, 0.5)
        chosen, feasible = choose_threshold(y, scores)
        self.assertFalse(feasible)
        self.assertEqual(chosen["positive_predictions"], 20)
        self.assertEqual(chosen["precision"], 0.5)
        self.assertEqual(chosen["threshold"], 0.5)

    def test_no_positive_predictions_has_undefined_precision(self):
        result = metrics(np.array([0, 1]), np.array([0.1, 0.2]), 0.5)
        self.assertIsNone(result["precision"])
        self.assertEqual(result["confusion_matrix"], {"tn": 1, "fp": 0, "fn": 1, "tp": 0})

    def test_balanced_threshold_improves_weaker_metric_without_splitting_ties(self):
        y = np.array([1] * 10 + [1, 0] * 5 + [1] * 5 + [0] * 20)
        scores = np.repeat([0.9, 0.6, 0.4, 0.1], [10, 10, 5, 20])
        precision, _ = choose_threshold(y, scores)
        balanced, met = choose_threshold(y, scores, objective="balanced")
        self.assertEqual(precision["threshold"], 0.9)
        self.assertEqual(balanced["threshold"], 0.4)
        self.assertEqual(balanced["confusion_matrix"], {"tp": 20, "fp": 5, "fn": 0, "tn": 20})
        self.assertFalse(met)

    def test_selection_fits_only_internal_training_rows(self):
        x = np.column_stack((np.arange(20), np.tile([0.2, 0.8], 10)))
        y = np.tile([0, 1], 10)
        train = Partition(x, y, np.arange(20), np.arange(20))
        folds = ((np.arange(10), np.arange(10, 20)), (np.arange(10, 20), np.arange(10)))
        RecordingClassifier.fit_rows = []
        name, result = select_model(train, folds, {"test": RecordingClassifier()})
        self.assertEqual(name, "test")
        self.assertEqual(RecordingClassifier.fit_rows, [set(range(10)), set(range(10, 20))])
        self.assertEqual(result[name]["pooled_oof"]["confusion_matrix"]["tp"], 10)

    def test_selection_rejects_well_shared_between_fit_and_validation(self):
        x = np.zeros((8, 2))
        y = np.tile([0, 0, 1, 1], 2)
        train = Partition(x, y, np.arange(8) // 2, np.arange(8))
        even, odd = np.arange(0, 8, 2), np.arange(1, 8, 2)
        RecordingClassifier.fit_rows = []
        with self.assertRaisesRegex(InputError, "пересечение кодов скважин"):
            select_model(train, ((even, odd), (odd, even)), {"test": RecordingClassifier()})
        self.assertEqual(RecordingClassifier.fit_rows, [])


if __name__ == "__main__":
    unittest.main()
