"""Вложенный групповой отбор top-20 для TabPFN с четырьмя оценщиками; test не оценивается."""
import argparse
from collections import Counter
import json
import resource
from pathlib import Path
import sys
import time

import catboost
import numpy as np
import sklearn
import tabpfn
import torch
from sklearn.metrics import average_precision_score, f1_score
from threadpoolctl import threadpool_limits

from .catboost_model import NativeCatBoost
from .classification import choose_threshold, metrics
from .classification_tabpfn_speed_study import ResearchTabPFN
from .features import FEATURE_COLUMNS, mask_features
from .tabpfn_model import V2_CHECKPOINT_SHA256, validate_checkpoint
from .validation import RANDOM_STATE, grouped_splits, prepare_data, stratified_splitter, validate_folds


def selected_features(X, y, count):
    """Важности CatBoost обучаются только на переданном fit, без внешнего OOF."""
    if count is None:
        return tuple(FEATURE_COLUMNS)
    model = NativeCatBoost().fit(X, y)
    importance = model.model_.get_feature_importance()
    order = sorted(range(len(FEATURE_COLUMNS)), key=lambda i: (-importance[i], i))
    chosen = set(order[:count])
    return tuple(name for i, name in enumerate(FEATURE_COLUMNS) if i in chosen)


def fit_predict(X_fit, y_fit, X_valid, count, model_factory):
    selected = selected_features(X_fit, y_fit, count)
    excluded = tuple(name for name in FEATURE_COLUMNS if name not in selected)
    model = model_factory()
    model.fit(mask_features(X_fit, excluded), y_fit)
    return model.predict_proba(mask_features(X_valid, excluded))[:, 1], selected


def duplicates(X, y):
    """Агрегаты одинаковых подготовленных входов, без исходных значений."""
    def key(row):
        return tuple(('missing',) if v is None or (isinstance(v, (float, np.floating)) and np.isnan(v))
                     else ('value', str(v)) for v in row)
    counts = {}
    for row, label in zip(X, y):
        k = key(row)
        if k not in counts:
            counts[k] = [0, 0]
        counts[k][int(label)] += 1
    repeat = [v for v in counts.values() if sum(v) > 1]
    conflict = [v for v in repeat if min(v) > 0]
    return {'distinct_input_vectors': len(counts), 'repeated_vectors': len(repeat),
            'rows_in_repeated_vectors': sum(map(sum, repeat)), 'conflicting_vectors': len(conflict),
            'rows_in_conflicting_vectors': sum(map(sum, conflict)),
            'minimum_errors_for_deterministic_input_classifier': sum(min(v) for v in counts.values())}


def summarize(y, scores, predictions):
    tp = int(np.sum((predictions == 1) & (y == 1)))
    fp = int(np.sum((predictions == 1) & (y == 0)))
    fn = int(np.sum((predictions == 0) & (y == 1)))
    tn = int(np.sum((predictions == 0) & (y == 0)))
    return {'precision': tp / (tp + fp) if tp + fp else None,
            'recall': tp / (tp + fn) if tp + fn else None,
            'f1': float(f1_score(y, predictions, zero_division=0)),
            'confusion_matrix': {'tp': tp, 'fp': fp, 'fn': fn, 'tn': tn}}


def run_study(checkpoint, output):
    checkpoint = validate_checkpoint(checkpoint)
    torch.set_num_threads(2)
    started = time.monotonic()
    prepared = prepare_data()
    train = prepared.classification.train
    outer = validate_folds(train.y, train.groups, prepared.classification.folds,
                           classification=True, purpose='Внешние фолды')
    result = {'scope': 'Только train T03; группы ранее многократно изучены; held-out test не оценивается',
              'source_sha256': prepared.source_sha256, 'partition_sha256': prepared.partition_sha256,
              'checkpoint_sha256': V2_CHECKPOINT_SHA256, 'random_state': RANDOM_STATE,
              'versions': {'numpy': np.__version__, 'sklearn': sklearn.__version__,
                           'tabpfn': tabpfn.__version__, 'torch': torch.__version__,
                           'catboost': catboost.__version__},
              'selection': 'CatBoost native importance на fit каждого вложенного и внешнего фолда; top 20',
              'model': 'TabPFN v2, 4 estimators, CPU',
              'torch_threads_requested': 2, 'threadpool_limit': 1,
              'threshold_rules': {'precision': 'precision >= 0.95 и >= 10 ответов; иначе F1',
                                  'balanced': 'максимум min(precision, recall), затем F1'},
              'duplicates': duplicates(train.X, train.y), 'results': {}, 'complete': False}
    path = Path(output)
    def save():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + '.tmp')
        tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
        tmp.replace(path)
    save()
    factory = lambda: ResearchTabPFN(checkpoint=str(checkpoint), n_estimators=4)
    with threadpool_limits(limits=1):
        result['torch_threads_effective'] = torch.get_num_threads()
        for name, count in [('top20', 20)]:
            scores = np.full(len(train.y), np.nan)
            predictions = {rule: np.full(len(train.y), -1) for rule in ('precision', 'balanced')}
            folds = []
            for fold, (fit, valid) in enumerate(outer):
                X, y, groups = train.X[fit], train.y[fit], train.groups[fit]
                inner = validate_folds(y, groups, grouped_splits(stratified_splitter(), y, groups, 'Внутренние фолды'),
                                       classification=True, purpose='Внутренние фолды')
                inner_scores = np.full(len(y), np.nan)
                inner_selected = []
                for a, b in inner:
                    inner_scores[b], selected = fit_predict(X[a], y[a], X[b], count, factory)
                    inner_selected.append(list(selected))
                if not np.isfinite(inner_scores).all():
                    raise ValueError('Неконечные внутренние оценки')
                thresholds = {rule: choose_threshold(y, inner_scores, objective=rule)
                              for rule in predictions}
                scores[valid], selected = fit_predict(X, y, train.X[valid], count, factory)
                fold_rules = {}
                for rule, (chosen, feasible) in thresholds.items():
                    predictions[rule][valid] = scores[valid] >= chosen['threshold']
                    fold_rules[rule] = {'threshold': chosen['threshold'], 'inner_goal_met': feasible,
                                        'outer': metrics(train.y[valid], scores[valid], chosen['threshold'])}
                folds.append({'selected_features': list(selected), 'inner_selected_features': inner_selected,
                              'rules': fold_rules})
                result['results'][name] = {'folds': folds, 'complete': False}
                result['elapsed_seconds'] = round(time.monotonic() - started, 2)
                result['max_rss_bytes_macos'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                save()
                print(f'{name}: fold {fold+1}/{len(outer)}, {result["elapsed_seconds"]} s', file=sys.stderr, flush=True)
            if not np.isfinite(scores).all() or any(np.any(p < 0) for p in predictions.values()):
                raise ValueError('Внешние фолды не покрывают выборку')
            result['results'][name].update({'complete': True,
                'average_precision': float(average_precision_score(train.y, scores)),
                'fixed_0_5': metrics(train.y, scores, .5),
                'nested_rules': {rule: summarize(train.y, scores, p) for rule, p in predictions.items()},
                'feature_selection_counts_outer': dict(Counter(f for x in folds for f in x['selected_features']))})
            save()
    result['complete'] = True
    result['max_rss_bytes_macos'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    result['elapsed_seconds'] = round(time.monotonic() - started, 2)
    save()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint', required=True)
    parser.add_argument('--output', default='outputs/classification-selected-four-study.json')
    args = parser.parse_args()
    run_study(args.checkpoint, args.output)


if __name__ == '__main__':
    main()
