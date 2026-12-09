"""Исследовательское сравнение TabPFN v2 только на обучающих группах T03."""
import argparse
import json
import resource
import sys
import time

import numpy as np
import sklearn
import torch
import tabpfn
from sklearn.base import clone
from sklearn.metrics import f1_score
from threadpoolctl import threadpool_limits

from .catboost_model import NativeCatBoost
from .classification import candidates, choose_threshold, metrics
from .features import FEATURE_COLUMNS
from .tabpfn_model import (LocalTabPFNV2, N_CATEGORICAL, V2_CHECKPOINT_SHA256,
                           tabpfn_columns, validate_checkpoint)
from .validation import (RANDOM_STATE, grouped_splits, prepare_data,
                         stratified_splitter, validate_folds)

def fit_checked(model, X, y, name):
    fitted = clone(model).fit(X, y)
    if name == 'tabpfn_v2':
        encoded_columns = fitted.model_.preprocessor_.transformers_[0][2]
        if list(encoded_columns) != list(range(N_CATEGORICAL)):
            raise ValueError(f'Неожиданный порядок категорий TabPFN: {encoded_columns}')
    return fitted


def run_study(checkpoint):
    checkpoint = validate_checkpoint(checkpoint)
    checkpoint_hash = V2_CHECKPOINT_SHA256
    torch.set_num_threads(2)
    started = time.monotonic()
    prepared = prepare_data()
    task = prepared.classification
    train = task.train
    outer = validate_folds(train.y, train.groups, task.folds, classification=True, purpose='Внешние фолды')
    models = {
        'tabpfn_v2': LocalTabPFNV2(checkpoint=str(checkpoint)),
        'catboost_native': NativeCatBoost(),
        'hgb': candidates()['hist_gradient_boosting'],
    }
    result = {}
    with threadpool_limits(limits=1):
        for name, model in models.items():
            scores = np.full(len(train.y), np.nan)
            predicted = np.full(len(train.y), -1)
            fold_results = []
            for fold, (fit, valid) in enumerate(outer):
                y, groups, X = train.y[fit], train.groups[fit], train.X[fit]
                inner = validate_folds(y, groups, grouped_splits(stratified_splitter(), y, groups, 'Вложенные фолды'),
                                       classification=True, purpose='Вложенные фолды')
                inner_scores = np.full(len(y), np.nan)
                for a, b in inner:
                    inner_scores[b] = fit_checked(model, X[a], y[a], name).predict_proba(X[b])[:, 1]
                if not np.isfinite(inner_scores).all():
                    raise ValueError('Неконечные внутренние оценки')
                selected, feasible = choose_threshold(y, inner_scores, objective='precision')
                threshold = selected['threshold']
                scores[valid] = fit_checked(model, X, y, name).predict_proba(train.X[valid])[:, 1]
                predicted[valid] = scores[valid] >= threshold
                fold_results.append({'threshold': threshold, 'inner_precision_goal_met': feasible,
                                     'outer': metrics(train.y[valid], scores[valid], threshold)})
                print(f'{name} fold {fold+1}/5, {time.monotonic()-started:.1f} sec', file=sys.stderr, flush=True)
            if not np.isfinite(scores).all() or np.any(predicted < 0):
                raise ValueError('Внешние фолды не покрывают выборку')
            y = train.y
            tp = int(np.sum((predicted == 1) & (y == 1)))
            fp = int(np.sum((predicted == 1) & (y == 0)))
            fn = int(np.sum((predicted == 0) & (y == 1)))
            tn = int(np.sum((predicted == 0) & (y == 0)))
            result[name] = {'fixed_0_5': metrics(y, scores, .5),
                'nested_precision_goal': {'precision': tp/(tp+fp) if tp+fp else None,
                    'recall': tp/(tp+fn), 'f1': float(f1_score(y, predicted, zero_division=0)),
                    'confusion_matrix': {'tn': tn, 'fp': fp, 'fn': fn, 'tp': tp}},
                'folds': fold_results}
    return {'scope': 'Только train T03; ранее изученные группы, тест не оценивается',
        'source_sha256': prepared.source_sha256, 'partition_sha256': prepared.partition_sha256,
        'checkpoint_sha256': checkpoint_hash, 'tabpfn': tabpfn.__version__, 'torch': torch.__version__,
        'numpy': np.__version__, 'sklearn': sklearn.__version__, 'random_state': RANDOM_STATE,
        'features': FEATURE_COLUMNS, 'device': 'cpu', 'n_estimators': 4, 'results': result,
        'seconds': round(time.monotonic()-started, 2), 'max_rss_bytes_macos': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint', required=True)
    args = parser.parse_args()
    print(json.dumps(run_study(args.checkpoint), ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
