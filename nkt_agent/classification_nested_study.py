"""Исследование на обучающих группах: вложенный подбор recall и важность признаков."""
import argparse
import json
import numpy as np
import sklearn
from sklearn.base import clone
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.inspection import permutation_importance
from sklearn.pipeline import Pipeline
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, InputError
from .classification import candidates, metrics
from .classification_recall_study import select_recall_threshold
from .classification_tradeoffs import out_of_fold_scores
from .features import FEATURE_COLUMNS, make_preprocessor
from .validation import (Partition, RANDOM_STATE, grouped_splits, prepare_data,
                         require_separation, stratified_splitter)


def run_study(path=DEFAULT_BOOK):
    with threadpool_limits(limits=1):
        prepared = prepare_data(path)
        task = prepared.classification
        train = task.train
        models = {'hist_gradient_boosting': candidates()['hist_gradient_boosting'],
                  'extra_trees': Pipeline([('preprocess', make_preprocessor()),
                    ('model', ExtraTreesClassifier(n_estimators=250, min_samples_leaf=3,
                                                   random_state=RANDOM_STATE, n_jobs=1))])}
        results = {}
        importance = []
        for name, model in models.items():
            all_scores = np.full(len(train.y), np.nan)
            all_predictions = np.full(len(train.y), -1)
            fold_results = []
            for fold_number, (fit, valid) in enumerate(task.folds):
                subset = Partition(train.X[fit], train.y[fit], train.groups[fit], train.record_ids[fit])
                inner_folds = grouped_splits(stratified_splitter(), subset.y, subset.groups, 'Вложенные фолды')
                for inner_fit, inner_valid in inner_folds:
                    require_separation(subset.y[inner_fit], subset.y[inner_valid], subset.groups[inner_fit],
                                       subset.groups[inner_valid], True, 'Вложенный фолд')
                threshold = select_recall_threshold(subset.y, out_of_fold_scores(subset, inner_folds, model))
                fitted = clone(model).fit(subset.X, subset.y)
                scores = fitted.predict_proba(train.X[valid])[:, 1]
                all_scores[valid] = scores
                all_predictions[valid] = scores >= threshold
                fold_results.append(metrics(train.y[valid], scores, threshold))
                if name == 'hist_gradient_boosting':
                    # Исходные столбцы перемешиваются до preprocessing, включая категории и пропуски.
                    result = permutation_importance(fitted, train.X[valid], train.y[valid],
                                                    scoring='average_precision', n_repeats=5,
                                                    random_state=RANDOM_STATE + fold_number, n_jobs=1)
                    importance.append(result.importances_mean)
            if not np.isfinite(all_scores).all() or np.any(all_predictions < 0):
                raise ValueError('Фолды не покрывают обучающую выборку')
            # Предсказания используют отдельный подобранный порог каждого фолда.
            y = train.y
            tp = int(np.sum((all_predictions == 1) & (y == 1)))
            fp = int(np.sum((all_predictions == 1) & (y == 0)))
            fn = int(np.sum((all_predictions == 0) & (y == 1)))
            tn = int(np.sum((all_predictions == 0) & (y == 0)))
            results[name] = {'nested_recall_target_0_95': {'tp': tp, 'fp': fp, 'fn': fn, 'tn': tn,
                              'precision': tp / (tp + fp) if tp + fp else None,
                              'recall': tp / (tp + fn)},
                             'fixed_threshold_0_5': metrics(y, all_scores, 0.5),
                             'folds': fold_results}
        importance = np.asarray(importance)
        ranking = sorted([{'feature': name, 'mean_ap_drop': float(importance[:, i].mean()),
                           'fold_ap_drops': importance[:, i].tolist()}
                          for i, name in enumerate(FEATURE_COLUMNS)],
                         key=lambda item: -item['mean_ap_drop'])
    return {'scope': 'Только train T03; данные неоднократно использовались; test не оценивается',
            'source_sha256': prepared.source_sha256, 'partition_sha256': prepared.partition_sha256,
            'numpy_version': np.__version__, 'scikit_learn_version': sklearn.__version__,
            'random_state': RANDOM_STATE, 'results': results, 'permutation_importance_ap': ranking,
            'importance_caveat': 'Перемешивание отдельных строк; коррелированные признаки разделяют эффект, '
                                 'значимость зависит от модели и распределения, причинность не доказана.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', nargs='?', default=DEFAULT_BOOK)
    args = parser.parse_args()
    try:
        print(json.dumps(run_study(args.file), ensure_ascii=False, indent=2, allow_nan=False))
    except (InputError, OSError, ValueError) as exc:
        parser.exit(2, f'Ошибка: {exc}\n')


if __name__ == '__main__':
    main()
