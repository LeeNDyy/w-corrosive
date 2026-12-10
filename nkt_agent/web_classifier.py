"""Локальный процесс классификатора: одна подгонка T03 train на срок сервера."""
import contextlib
import json
import sys

from .analysis import DEFAULT_BOOK
from .features import FEATURE_COLUMNS, feature_matrix
from .tabpfn_model import LocalTabPFNV2
from .validation import PROTOCOL_VERSION, prepare_data
from .classification import select_model



def serve(checkpoint):
    model = prepared = threshold = target_met = None
    for line in sys.stdin:
        try:
            request = json.loads(line)
            with contextlib.redirect_stdout(sys.stderr):
                X = feature_matrix(FEATURE_COLUMNS, [request['features']])
                if model is None:
                    prepared = prepare_data(DEFAULT_BOOK)
                    candidate = LocalTabPFNV2(checkpoint=checkpoint)
                    _, validation = select_model(prepared.classification.train, prepared.classification.folds,
                                                 {'tabpfn_v2': candidate}, objective='precision')
                    threshold = validation['tabpfn_v2']['pooled_oof']['threshold']
                    target_met = validation['tabpfn_v2']['target_met']
                    candidate.fit(prepared.classification.train.X, prepared.classification.train.y)
                    model = candidate
                score = float(model.predict_proba(X)[0, 1])
            import math
            if not math.isfinite(score) or not 0 <= score <= 1:
                raise ValueError('Модель вернула недопустимую оценку')
            result = {'model': 'TabPFN v2', 'score': score, 'class': int(score >= threshold),
                      'threshold': threshold, 'objective': 'precision', 'target_met': target_met,
                      'tabpfn_version': '2.0.9', 'checkpoint_sha256': 'cf8c519c01eaf1613ee91239006d57b1c806ff5f23ac1aeb1315ba1015210e49', 'protocol': PROTOCOL_VERSION,
                      'training_source_sha256': prepared.source_sha256,
                      'partition_sha256': prepared.partition_sha256,
                      'training_well_group': request['well'].strip() in set(prepared.classification.train.groups)}
        except Exception as exc:
            result = {'error': str(exc) or 'Ошибка локального классификатора'}
        print(json.dumps(result, ensure_ascii=False, allow_nan=False), flush=True)


if __name__ == '__main__':
    serve(sys.argv[1])
