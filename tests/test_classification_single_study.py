import unittest
import numpy as np

from nkt_agent.classification import choose_threshold
from nkt_agent.catboost_model import native_values
from nkt_agent.classification_single_study import one_column, precision_threshold
from nkt_agent.features import FEATURE_COLUMNS, NUMERIC_FEATURES


class SingleStudyTests(unittest.TestCase):
 def test_precision_threshold_matches_existing_rule_with_ties_and_fallback(self):
    rng = np.random.default_rng(42)
    for _ in range(8):
        y = rng.integers(0, 2, 80)
        scores = rng.integers(0, 12, 80) / 12
        expected, feasible = choose_threshold(y, scores)
        actual, actual_feasible = precision_threshold(y, scores)
        assert actual == expected['threshold']
        assert actual_feasible == feasible
    y = np.array([1] * 15 + [0] * 15)
    scores = np.array([.9] * 15 + [.1] * 15)
    expected, feasible = choose_threshold(y, scores)
    assert precision_threshold(y, scores) == (expected['threshold'], feasible)
    assert feasible


 def test_single_column_only_and_native_missing_conversion(self):
    n = len(FEATURE_COLUMNS)
    x = np.empty((60, n), dtype=object)
    x[:, :len(NUMERIC_FEATURES)] = np.arange(60)[:, None]
    x[:, len(NUMERIC_FEATURES):] = None
    converted = native_values(x)
    assert np.all(converted[:, len(NUMERIC_FEATURES):] == '__MISSING__')
    model = one_column(0).fit(x, np.array([0] * 30 + [1] * 30))
    altered = x.copy()
    altered[:, 1:len(NUMERIC_FEATURES)] = -100
    baseline = model.predict_proba(x)
    assert np.array_equal(baseline, model.predict_proba(altered))
    selected_changed = x.copy()
    selected_changed[:, 0] = 0
    assert not np.array_equal(baseline, model.predict_proba(selected_changed))
