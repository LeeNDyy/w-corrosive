import io
import json
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from sklearn.base import BaseEstimator

from nkt_agent.data_research import PUMP_DEPTH, WELL_DEPTH
from nkt_agent.features import FEATURE_COLUMNS, OPERATING_DAYS
from nkt_agent.synthetic import COL_INDEX, RESERVOIR_PRESSURE, WATER_CUT, WELLHEAD_PRESSURE
from nkt_agent.web_classifier import serve


class WebClassifierTests(unittest.TestCase):
    def test_causal_synthesis_and_threshold_are_cached_for_multiple_selected_rows(self):
        class FakeModel(BaseEstimator):
            fits = 0
            fit_shapes = []
            predict_nno_values = []

            def __init__(self, checkpoint='weights'):
                self.checkpoint = checkpoint

            def fit(self, X, y):
                FakeModel.fits += 1
                FakeModel.fit_shapes.append(len(X))
                op_col = X[:, COL_INDEX[OPERATING_DAYS]]
                assert all(v is None or (isinstance(v, float) and np.isnan(v)) for v in op_col), 'ННО должен быть замаскирован'
                return self

            def predict_proba(self, X):
                op_col = X[:, COL_INDEX[OPERATING_DAYS]]
                FakeModel.predict_nno_values.extend(op_col.tolist())
                return np.tile(np.array([[0.2, 0.8]]), (len(X), 1))

        X_raw = np.full((4, len(FEATURE_COLUMNS)), None, dtype=object)
        for i in range(4):
            X_raw[i, COL_INDEX[OPERATING_DAYS]] = 100.0 + i * 50.0
            X_raw[i, COL_INDEX[WELL_DEPTH]] = 2000.0 + i * 100.0
            X_raw[i, COL_INDEX[PUMP_DEPTH]] = 1200.0 + i * 50.0
            X_raw[i, COL_INDEX[WATER_CUT]] = 50.0 + i * 5.0
            X_raw[i, COL_INDEX[RESERVOIR_PRESSURE]] = 150.0
            X_raw[i, COL_INDEX[WELLHEAD_PRESSURE]] = 20.0
        train = SimpleNamespace(X=X_raw, y=[0, 1, 0, 1], groups=['A', 'B', 'C', 'D'])
        folds = [(np.array([0, 1]), np.array([2, 3])), (np.array([2, 3]), np.array([0, 1]))]
        prepared = SimpleNamespace(
            classification=SimpleNamespace(train=train, folds=folds),
            source_sha256='source',
            partition_sha256='partition',
        )
        feats_with_nno = [None] * len(FEATURE_COLUMNS)
        feats_with_nno[COL_INDEX[OPERATING_DAYS]] = 999.0
        request = lambda well: json.dumps({'features': feats_with_nno, 'well': well})
        output = io.StringIO()
        oof = {
            'threshold': 0.6,
            'average_precision_pr_auc': 0.8699,
            'f1': 0.7812,
            'precision': 0.82,
            'recall': 0.746,
            'roc_auc': 0.9296,
        }
        with patch('nkt_agent.web_classifier.sys.stdin', io.StringIO(request('A') + '\n' + request('Z') + '\n')), \
             patch('nkt_agent.web_classifier.prepare_data', return_value=prepared) as prepare, \
             patch('nkt_agent.web_classifier.LocalTabPFNV2', FakeModel), \
             patch('nkt_agent.web_classifier.choose_threshold', return_value=(oof, True)) as chooser, \
             redirect_stdout(output):
            serve('weights')
        first, second = [json.loads(line) for line in output.getvalue().splitlines()]
        # 2 fold fits + 1 final fit = 3 fits total, cached across both requests
        self.assertEqual((FakeModel.fits, prepare.call_count, chooser.call_count), (3, 1, 1))
        self.assertEqual(chooser.call_args.kwargs['objective'], 'defense')
        self.assertEqual(first['training_mode'], 'causal_t03_physics_hybrid6')
        self.assertEqual(first['physics_features_count'], 6)
        self.assertEqual(first['causal_excluded_features'], [OPERATING_DAYS])
        self.assertEqual(first['train_real_rows'], 4)
        self.assertEqual(first['train_synthetic_rows'], 4)
        self.assertEqual(first['train_total_rows'], 8)
        self.assertEqual((first['class'], first['threshold'], first['training_well_group']), (1, 0.6, True))
        self.assertEqual(
            (first['objective'], first['primary_metric'], first['threshold_metric'], first['critical_thinning_percent']),
            ('defense', 'PR-AUC (AP)', 'F1', 12),
        )
        self.assertAlmostEqual(first['oof_pr_auc'], 0.8699)
        self.assertAlmostEqual(first['oof_f1'], 0.7812)
        self.assertAlmostEqual(first['oof_precision'], 0.82)
        self.assertAlmostEqual(first['oof_recall'], 0.746)
        self.assertAlmostEqual(first['oof_roc_auc'], 0.9296)
        self.assertFalse(second['training_well_group'])
        # Проверяем, что на инференсе ННО также замаскирован (NaN)
        self.assertTrue(all(v is None or (isinstance(v, float) and np.isnan(v)) for v in FakeModel.predict_nno_values))
