import unittest

import numpy as np

from nkt_agent.classification_tradeoffs import out_of_fold_scores, tradeoffs
from nkt_agent.validation import Partition
from test_classification import RecordingClassifier


class TradeoffTests(unittest.TestCase):
    def test_oof_uses_only_fit_rows_and_covers_validation_rows(self):
        x = np.column_stack((np.arange(20), np.tile([0.2, 0.8], 10)))
        train = Partition(x, np.tile([0, 1], 10), np.arange(20), np.arange(20))
        folds = ((np.arange(10), np.arange(10, 20)), (np.arange(10, 20), np.arange(10)))
        RecordingClassifier.fit_rows = []
        result = out_of_fold_scores(train, folds, RecordingClassifier())
        self.assertEqual(RecordingClassifier.fit_rows, [set(range(10)), set(range(10, 20))])
        np.testing.assert_array_equal(result, x[:, 1])

    def test_tradeoffs_maximize_target_metrics_and_preserve_counts(self):
        y = np.array([1] * 10 + [0] * 10)
        scores = np.array([0.9] * 8 + [0.4] * 2 + [0.9] * 2 + [0.4] * 8)
        result = tradeoffs(y, scores)
        selected = result['max_recall_at_precision_0_8']
        self.assertEqual(selected['threshold'], 0.9)
        self.assertEqual(selected['precision'], 0.8)
        self.assertEqual(selected['recall'], 0.8)
        self.assertEqual(selected['confusion_matrix'], {'tn': 8, 'fp': 2, 'fn': 2, 'tp': 8})
        self.assertEqual(result['max_precision_at_recall_0_8']['threshold'], 0.9)

    def test_unreachable_precision_returns_none(self):
        y = np.array([1] * 10 + [0] * 10)
        result = tradeoffs(y, np.full(20, 0.5))
        self.assertIsNone(result['max_recall_at_precision_0_8'])
        self.assertEqual(result['max_precision_at_recall_0_8']['recall'], 1.0)


if __name__ == '__main__':
    unittest.main()
