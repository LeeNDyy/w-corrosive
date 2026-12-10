"""Сравнение числа оценщиков TabPFN на вложенных группах train T03."""
import argparse
import json
import sys
import time
from unittest.mock import patch

import numpy as np
import sklearn
import tabpfn
import torch
from sklearn.base import clone
from sklearn.metrics import f1_score
from threadpoolctl import threadpool_limits

from .classification import choose_threshold, metrics
from .features import FEATURE_COLUMNS
from .tabpfn_model import LocalTabPFNV2, V2_CHECKPOINT_SHA256, validate_checkpoint
from .validation import RANDOM_STATE, grouped_splits, prepare_data, stratified_splitter, validate_folds


class ResearchTabPFN(LocalTabPFNV2):
    """Использует проверенный офлайн-загрузчик, не меняя производственный класс."""
    def __init__(self, *, checkpoint, n_estimators):
        super().__init__(checkpoint=checkpoint)
        self.n_estimators = n_estimators

    def fit(self, X, y):
        constructor = tabpfn.TabPFNClassifier
        def create(*args, **kwargs):
            kwargs['n_estimators'] = self.n_estimators
            return constructor(*args, **kwargs)
        with patch.object(tabpfn, 'TabPFNClassifier', create):
            return super().fit(X, y)


def evaluate(model, train, outer):
    scores = np.full(len(train.y), np.nan)
    predicted = np.full(len(train.y), -1)
    folds = []
    model_seconds = 0.0
    for fold, (fit, valid) in enumerate(outer):
        X, y, groups = train.X[fit], train.y[fit], train.groups[fit]
        inner = validate_folds(y, groups, grouped_splits(stratified_splitter(), y, groups, 'Внутренние фолды'),
                               classification=True, purpose='Внутренние фолды')
        inner_scores = np.full(len(y), np.nan)
        for a, b in inner:
            start = time.monotonic()
            inner_scores[b] = clone(model).fit(X[a], y[a]).predict_proba(X[b])[:, 1]
            model_seconds += time.monotonic() - start
        if not np.isfinite(inner_scores).all():
            raise ValueError('Неконечные внутренние оценки')
        selected, feasible = choose_threshold(y, inner_scores, objective='precision')
        threshold = selected['threshold']
        start = time.monotonic()
        scores[valid] = clone(model).fit(X, y).predict_proba(train.X[valid])[:, 1]
        model_seconds += time.monotonic() - start
        predicted[valid] = scores[valid] >= threshold
        folds.append({'threshold': threshold, 'inner_precision_goal_met': feasible,
                      'outer': metrics(train.y[valid], scores[valid], threshold)})
        print(f'n_estimators={model.n_estimators}, фолд {fold + 1}/{len(outer)}: {model_seconds:.1f} с',
              file=sys.stderr, flush=True)
    if not np.isfinite(scores).all() or np.any(predicted < 0):
        raise ValueError('Внешние фолды не покрывают выборку')
    y = train.y
    tp = int(np.sum((predicted == 1) & (y == 1)))
    fp = int(np.sum((predicted == 1) & (y == 0)))
    fn = int(np.sum((predicted == 0) & (y == 1)))
    tn = int(np.sum((predicted == 0) & (y == 0)))
    return {'fixed_0_5': metrics(y, scores, .5),
            'nested_precision_goal': {'precision': tp / (tp + fp) if tp + fp else None,
                                      'recall': tp / (tp + fn) if tp + fn else None,
                                      'f1': float(f1_score(y, predicted, zero_division=0)),
                                      'confusion_matrix': {'tn': tn, 'fp': fp, 'fn': fn, 'tp': tp}},
            'model_fit_predict_seconds': round(model_seconds, 2), 'folds': folds}


def run_study(checkpoint):
    checkpoint = validate_checkpoint(checkpoint)
    torch.set_num_threads(2)
    started = time.monotonic()
    prepared = prepare_data()
    task = prepared.classification
    train = task.train
    outer = validate_folds(train.y, train.groups, task.folds, classification=True, purpose='Внешние фолды')
    with threadpool_limits(limits=1):
        effective_torch_threads = torch.get_num_threads()
        results = {str(n): evaluate(ResearchTabPFN(checkpoint=str(checkpoint), n_estimators=n), train, outer)
                   for n in (1, 2, 4)}
    return {'scope': 'Только train T03; ранее изученные группы; test не оценивается',
            'threshold_rule': 'Внутренние групповые OOF; precision >= 0.95 и >= 10 ответов, иначе максимум F1',
            'source_sha256': prepared.source_sha256, 'partition_sha256': prepared.partition_sha256,
            'checkpoint_sha256': V2_CHECKPOINT_SHA256, 'tabpfn': tabpfn.__version__,
            'torch': torch.__version__, 'numpy': np.__version__, 'sklearn': sklearn.__version__,
            'random_state': RANDOM_STATE, 'features': FEATURE_COLUMNS, 'device': 'cpu',
            'torch_threads_requested': 2, 'torch_threads_effective': effective_torch_threads,
            'threadpool_limit': 1,
            'timing_limitations': 'Один последовательный прогон 1, 2, 4; холодный старт и параллельная нагрузка могут влиять на время',
            'results': results,
            'total_seconds': round(time.monotonic() - started, 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint', required=True)
    args = parser.parse_args()
    print(json.dumps(run_study(args.checkpoint), ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
