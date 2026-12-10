import io
import json
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from nkt_agent.features import FEATURE_COLUMNS
from nkt_agent.web_classifier import serve


class WebClassifierTests(unittest.TestCase):
    def test_training_and_threshold_are_cached_for_multiple_selected_rows(self):
        class FakeModel:
            fits = 0
            def __init__(self, *, checkpoint):
                pass
            def fit(self, X, y):
                FakeModel.fits += 1
            def predict_proba(self, X):
                return np.array([[.2, .8]])
        train = SimpleNamespace(X=np.ones((2, len(FEATURE_COLUMNS))), y=[0, 1], groups=['A', 'B'])
        prepared = SimpleNamespace(classification=SimpleNamespace(train=train, folds=()), source_sha256='source', partition_sha256='partition')
        request = lambda well: json.dumps({'features': [None] * len(FEATURE_COLUMNS), 'well': well})
        output = io.StringIO()
        with patch('nkt_agent.web_classifier.sys.stdin', io.StringIO(request('A') + '\n' + request('C') + '\n')), \
             patch('nkt_agent.web_classifier.prepare_data', return_value=prepared) as prepare, \
             patch('nkt_agent.web_classifier.LocalTabPFNV2', FakeModel), \
             patch('nkt_agent.web_classifier.select_model', return_value=('tabpfn_v2', {'tabpfn_v2': {'pooled_oof': {'threshold': .6}, 'target_met': True}})) as selection, \
             redirect_stdout(output):
            serve('weights')
        first, second = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual((FakeModel.fits, prepare.call_count, selection.call_count), (1, 1, 1))
        self.assertEqual((first['class'], first['threshold'], first['training_well_group']), (1, .6, True))
        self.assertFalse(second['training_well_group'])
