"""Исследовательское сравнение признаков только на обучающих группах T03."""

import argparse
import json

import numpy as np
import sklearn
from sklearn.base import clone
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, InputError
from .classification import candidates, choose_threshold, metrics
from .classification_tradeoffs import out_of_fold_scores
from .features import NUMERIC_FEATURES
from .validation import prepare_data


def calcium_share(values):
    """Доля массы Ca среди Ca и Mg; неизвестна при пропусках или нулевой сумме."""
    numbers = np.asarray(values, dtype=float)
    calcium, magnesium = numbers[:, 0], numbers[:, 1]
    total = calcium + magnesium
    valid = np.isfinite(calcium) & np.isfinite(magnesium) & (total > 0)
    result = np.full(len(numbers), np.nan)
    np.divide(calcium, total, out=result, where=valid)
    return result.reshape(-1, 1)


def study_models():
    base = candidates()['hist_gradient_boosting']
    indicators = clone(base).set_params(preprocess__numeric__add_indicator=True)
    share = clone(base)
    share.named_steps['preprocess'].transformers.append((
        'calcium_share',
        Pipeline([('share', FunctionTransformer(calcium_share)),
                  ('impute', SimpleImputer(strategy='median', keep_empty_features=True))]),
        [NUMERIC_FEATURES.index('Ca2+'), NUMERIC_FEATURES.index('Mg2+')],
    ))
    return {'baseline': base, 'numeric_missing_indicators': indicators, 'calcium_share': share}


def run_study(path=DEFAULT_BOOK):
    with threadpool_limits(limits=1):
        prepared = prepare_data(path)
        task = prepared.classification
        results = {}
        for name, model in study_models().items():
            scores = out_of_fold_scores(task.train, task.folds, model)
            selected, target_met = choose_threshold(task.train.y, scores)
            results[name] = {
                'selected_threshold': selected,
                'target_met': target_met,
                'fixed_threshold_0_5': metrics(task.train.y, scores, 0.5),
                'folds_at_selected_threshold': [
                    metrics(task.train.y[valid], scores[valid], selected['threshold'])
                    for _, valid in task.folds
                ],
            }
    return {
        'scope': 'Только обучающие OOF; пороги подобраны на этих же OOF и оптимистичны. '
                 'Ранее многократно использованные OOF не являются независимой проверкой.',
        'source_sha256': prepared.source_sha256,
        'partition_sha256': prepared.partition_sha256,
        'numpy_version': np.__version__,
        'scikit_learn_version': sklearn.__version__,
        'results': results,
    }


def main():
    parser = argparse.ArgumentParser(description='Исследование признаков на обучающих группах')
    parser.add_argument('file', nargs='?', default=DEFAULT_BOOK, help='путь к Excel-файлу')
    args = parser.parse_args()
    try:
        print(json.dumps(run_study(args.file), ensure_ascii=False, indent=2, allow_nan=False))
    except (InputError, OSError, ValueError) as exc:
        parser.exit(2, f'Ошибка: {exc}\n')


if __name__ == '__main__':
    main()
