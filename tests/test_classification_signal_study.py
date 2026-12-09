import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin

from nkt_agent.classification_signal_study import (
    MODEL_NAMES, TOP_FEATURES, calibrated_scores, evaluate, select_alert_thresholds,
    select_features, with_ensembles,
)
from nkt_agent.classification_quality_study import group_folds
from nkt_agent.features import FEATURE_COLUMNS
from nkt_agent.validation import Partition


class RecordingModel(ClassifierMixin, BaseEstimator):
    seen = []

    def fit(self, X, y):
        self.seen.append(set(X[:, 0]))
        self.classes_ = np.array([0, 1])
        return self


class SignalStudyTests(unittest.TestCase):
    def setUp(self):
        groups = np.repeat(np.arange(24), 2)
        rows = np.arange(len(groups))
        y = rows % 2
        X = np.tile(rows[:, None], (1, len(FEATURE_COLUMNS)))
        self.data = Partition(X, y, groups, rows)

    def test_feature_ranking_only_sees_groups_from_current_fit(self):
        fit = np.arange(36)
        RecordingModel.seen = []
        importance = SimpleNamespace(importances_mean=np.arange(len(FEATURE_COLUMNS)))
        with patch("nkt_agent.classification_signal_study.permutation_importance", return_value=importance) as audit:
            selected = select_features(self.data, fit, RecordingModel())
        selection_valid = audit.call_args.args[1][:, 0]
        selection_fit = RecordingModel.seen[0]
        self.assertEqual(selected, tuple(reversed(FEATURE_COLUMNS[-TOP_FEATURES:])))
        self.assertTrue(set(selection_valid).issubset(set(fit)))
        self.assertTrue(selection_fit.issubset(set(fit)))
        self.assertTrue({row // 2 for row in selection_fit}.isdisjoint(row // 2 for row in selection_valid))

    def test_veto_requires_each_member_to_cross_threshold(self):
        values = {name: np.array([.85, .85]) for name in MODEL_NAMES}
        values["logistic"] = np.array([.35, .85])
        with patch("nkt_agent.classification_signal_study.calibrated_scores",
                   side_effect=lambda y, oof, evaluation: (oof, evaluation)):
            _, evaluation = with_ensembles(np.array([0, 1]), values, values)
        np.testing.assert_array_equal(evaluation["unanimous_vote"] >= .6, [False, True])
        np.testing.assert_array_equal(evaluation["mean_vote"] >= .6, [True, True])

    def test_calibration_produces_finite_scores_at_zero_and_one(self):
        y = np.array([0, 0, 1, 1])
        source = np.array([0.0, .3, .7, 1.0])
        inner, evaluation = calibrated_scores(y, source, np.array([0., .5, 1.]))
        self.assertTrue(np.all(np.diff(evaluation) > 0))
        self.assertTrue(np.all((inner > 0) & (inner < 1)))

    def test_precision_rule_abstains_when_internal_support_is_missing(self):
        thresholds = select_alert_thresholds(np.tile([0, 1], 10), np.full(20, .5))
        self.assertEqual(thresholds, {"f1": .5, "precision95": None})

    def test_outer_holdout_does_not_enter_fit_or_threshold_selection(self):
        rows = np.arange(len(self.data.y))
        folds = group_folds(self.data, rows, 3)

        def fake_scores(data, fit, valid, models):
            self.assertTrue(set(data.groups[fit]).isdisjoint(data.groups[valid]))
            # На синтетической выборке баллы идеально разделяют классы.
            raw = np.where(data.y[valid], .9, .1)
            return {name: raw for name in MODEL_NAMES}, FEATURE_COLUMNS[:TOP_FEATURES]

        with patch("nkt_agent.classification_signal_study.fit_scores", side_effect=fake_scores) as spy:
            results, _, _, _ = evaluate(self.data, {}, folds)
        calls = spy.call_args_list
        for i, (fit, valid) in enumerate(folds):
            start = 4 * i
            for call in calls[start:start + 3]:
                inner_fit, inner_valid = call.args[1:3]
                self.assertEqual(set(inner_fit) | set(inner_valid), set(fit))
            np.testing.assert_array_equal(calls[start + 3].args[2], valid)
        self.assertEqual(results["hgb"]["f1"]["rows"], len(rows))
        self.assertEqual(results["hgb"]["f1"]["average_precision"], 1.)
        self.assertEqual(results["hgb"]["precision95"]["confusion_matrix"]["fp"], 0)


if __name__ == "__main__":
    unittest.main()
