"""Вложенное сравнение HGB и равного ансамбля HGB + native CatBoost на train T03."""
import argparse
import json
import numpy as np
import sklearn
from sklearn.base import clone
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, InputError
from .classification import candidates
from .classification_extended_study import counts
from .classification_recall_study import select_recall_threshold
from .classification_single_study import native_catboost, precision_threshold
from .classification_tradeoffs import out_of_fold_scores
from .validation import Partition, RANDOM_STATE, grouped_splits, prepare_data, require_separation, stratified_splitter


def run_study(path=DEFAULT_BOOK):
    import catboost
    with threadpool_limits(limits=1):
        prepared = prepare_data(path)
        task = prepared.classification
        train = task.train
        models = {'hgb': candidates()['hist_gradient_boosting'], 'catboost_native': native_catboost()}
        predictions = {name: {rule: np.full(len(train.y), -1) for rule in ('recall', 'precision')} for name in ('hgb', 'ensemble')}
        folds = []
        for fit, valid in task.folds:
            require_separation(train.y[fit], train.y[valid], train.groups[fit], train.groups[valid], True, 'Внешний фолд')
            subset = Partition(train.X[fit], train.y[fit], train.groups[fit], train.record_ids[fit])
            inner = grouped_splits(stratified_splitter(), subset.y, subset.groups, 'Внутренние фолды')
            for a, b in inner:
                require_separation(subset.y[a], subset.y[b], subset.groups[a], subset.groups[b], True, 'Внутренний фолд')
            inner_scores = {name: out_of_fold_scores(subset, inner, model) for name, model in models.items()}
            valid_scores = {name: clone(model).fit(subset.X, subset.y).predict_proba(train.X[valid])[:, 1] for name, model in models.items()}
            inner_scores['ensemble'] = (inner_scores['hgb'] + inner_scores['catboost_native']) / 2
            valid_scores['ensemble'] = (valid_scores['hgb'] + valid_scores['catboost_native']) / 2
            fold = {}
            for name in predictions:
                precision, feasible = precision_threshold(subset.y, inner_scores[name])
                thresholds = {'recall': select_recall_threshold(subset.y, inner_scores[name]), 'precision': precision}
                fold[name] = {'thresholds': thresholds, 'precision_feasible': feasible}
                for rule, threshold in thresholds.items():
                    predictions[name][rule][valid] = valid_scores[name] >= threshold
                    fold[name][rule] = counts(train.y[valid], predictions[name][rule][valid])
            folds.append(fold)
        if any(np.any(p < 0) for rules in predictions.values() for p in rules.values()):
            raise ValueError('Фолды не покрывают обучающую выборку')
        return {'scope': 'Только train T03; ранее многократно исследованные группы; test не оценивается',
                'source_sha256': prepared.source_sha256, 'partition_sha256': prepared.partition_sha256,
                'numpy': np.__version__, 'sklearn': sklearn.__version__, 'catboost': catboost.__version__,
                'random_state': RANDOM_STATE, 'results': {name: {rule: counts(train.y, p) for rule, p in rules.items()} for name, rules in predictions.items()}, 'folds': folds}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', nargs='?', default=DEFAULT_BOOK)
    args = parser.parse_args()
    try:
        print(json.dumps(run_study(args.file), ensure_ascii=False, indent=2, allow_nan=False))
    except (InputError, OSError, ValueError, ImportError) as exc:
        parser.exit(2, f'Ошибка: {exc}\n')


if __name__ == '__main__':
    main()
