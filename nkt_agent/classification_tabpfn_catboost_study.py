"""Сравнение фиксированного ансамбля на обучающих группах T03.

Запуск: python -m nkt_agent.classification_tabpfn_catboost_study --checkpoint PATH
"""
import argparse
import json
import resource
import sys
import time

import catboost
import numpy as np
import sklearn
import tabpfn
import torch
from sklearn.metrics import f1_score
from threadpoolctl import threadpool_limits

from .catboost_model import NativeCatBoost
from .classification import choose_threshold, metrics
from .classification_tabpfn_study import fit_checked
from .features import FEATURE_COLUMNS
from .tabpfn_model import LocalTabPFNV2, V2_CHECKPOINT_SHA256, validate_checkpoint
from .validation import RANDOM_STATE, grouped_splits, prepare_data, stratified_splitter, validate_folds

COMPONENTS = ('tabpfn_v2', 'catboost_native')
ENSEMBLE = 'equal_weight_ensemble'


def combine(scores):
    """Веса заданы заранее; входы должны относиться к одним и тем же строкам."""
    a, b = (np.asarray(scores[name], dtype=float) for name in COMPONENTS)
    if a.shape != b.shape or not np.isfinite(a).all() or not np.isfinite(b).all():
        raise ValueError('Оценки компонентов не совпадают по форме или не конечны')
    return (a + b) / 2


def run_study(checkpoint):
    checkpoint = validate_checkpoint(checkpoint)
    torch.set_num_threads(2)
    started = time.monotonic()
    prepared = prepare_data()
    train = prepared.classification.train
    outer = validate_folds(train.y, train.groups, prepared.classification.folds,
                           classification=True, purpose='Внешние фолды')
    models = {'tabpfn_v2': LocalTabPFNV2(checkpoint=str(checkpoint)),
              'catboost_native': NativeCatBoost()}
    names = (*COMPONENTS, ENSEMBLE)
    scores = {name: np.full(len(train.y), np.nan) for name in names}
    predictions = {name: np.full(len(train.y), -1) for name in names}
    folds = {name: [] for name in names}
    model_seconds = {name: 0. for name in COMPONENTS}
    with threadpool_limits(limits=1):
        for fold, (fit, valid) in enumerate(outer):
            X, y, groups = train.X[fit], train.y[fit], train.groups[fit]
            inner = validate_folds(y, groups, grouped_splits(stratified_splitter(), y, groups, 'Вложенные фолды'),
                                   classification=True, purpose='Вложенные фолды')
            inner_scores = {name: np.full(len(y), np.nan) for name in COMPONENTS}
            outer_scores = {}
            for name, model in models.items():
                start = time.monotonic()
                for a, b in inner:
                    inner_scores[name][b] = fit_checked(model, X[a], y[a], name).predict_proba(X[b])[:, 1]
                outer_scores[name] = fit_checked(model, X, y, name).predict_proba(train.X[valid])[:, 1]
                model_seconds[name] += time.monotonic() - start
            inner_scores[ENSEMBLE] = combine(inner_scores)
            outer_scores[ENSEMBLE] = combine(outer_scores)
            for name in names:
                if not np.isfinite(inner_scores[name]).all() or not np.isfinite(outer_scores[name]).all():
                    raise ValueError('Неконечные оценки')
                selected, feasible = choose_threshold(y, inner_scores[name], objective='precision')
                threshold = selected['threshold']
                scores[name][valid] = outer_scores[name]
                predictions[name][valid] = scores[name][valid] >= threshold
                folds[name].append({'threshold': threshold, 'inner_precision_goal_met': feasible,
                                    'outer': metrics(train.y[valid], scores[name][valid], threshold)})
            print(f'fold {fold + 1}/{len(outer)}, {time.monotonic() - started:.1f} sec', file=sys.stderr, flush=True)
    result = {}
    y = train.y
    for name in names:
        predicted = predictions[name]
        if not np.isfinite(scores[name]).all() or np.any(predicted < 0):
            raise ValueError('Внешние фолды не покрывают выборку')
        tp = int(np.sum((predicted == 1) & (y == 1)))
        fp = int(np.sum((predicted == 1) & (y == 0)))
        fn = int(np.sum((predicted == 0) & (y == 1)))
        tn = int(np.sum((predicted == 0) & (y == 0)))
        result[name] = {'fixed_0_5': metrics(y, scores[name], .5),
                        'nested_precision_goal': {'precision': tp / (tp + fp) if tp + fp else None,
                                                  'recall': tp / (tp + fn),
                                                  'f1': float(f1_score(y, predicted, zero_division=0)),
                                                  'confusion_matrix': {'tn': tn, 'fp': fp, 'fn': fn, 'tp': tp}},
                        'folds': folds[name]}
    return {'scope': 'Только train T03; ранее изученные группы, тест не оценивается',
            'weights': {name: .5 for name in COMPONENTS},
            'threshold_rule': 'Внутренние групповые OOF; precision >= 0.95 и >= 10 ответов, иначе максимум F1',
            'source_sha256': prepared.source_sha256, 'partition_sha256': prepared.partition_sha256,
            'checkpoint_sha256': V2_CHECKPOINT_SHA256, 'tabpfn': tabpfn.__version__,
            'catboost': catboost.__version__, 'torch': torch.__version__, 'numpy': np.__version__,
            'sklearn': sklearn.__version__, 'random_state': RANDOM_STATE, 'features': FEATURE_COLUMNS,
            'device': 'cpu', 'n_estimators': 4, 'results': result,
            'component_seconds': {name: round(value, 2) for name, value in model_seconds.items()},
            'seconds': round(time.monotonic() - started, 2),
            'max_rss_bytes_macos': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint', required=True)
    args = parser.parse_args()
    print(json.dumps(run_study(args.checkpoint), ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
