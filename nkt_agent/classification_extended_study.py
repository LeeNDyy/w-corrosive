"""Сравнение моделей с вложенными групповыми порогами только на train T03."""
import argparse
import importlib
import json
import numpy as np
import sklearn
from sklearn.base import clone
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, InputError
from .classification import candidates, choose_threshold
from .classification_recall_study import select_recall_threshold
from .classification_tradeoffs import out_of_fold_scores
from .features import NUMERIC_FEATURES, make_preprocessor
from .validation import Partition, RANDOM_STATE, grouped_splits, prepare_data, require_separation, stratified_splitter


def derived(values):
    """Разность глубин и оценка водной части дебита; не формулы коррозии."""
    well, pump, perf, flow, water = np.asarray(values, dtype=float).T
    result = np.full((len(well), 3), np.nan)
    for i, depth in enumerate((pump, perf)):
        valid = np.isfinite(well) & np.isfinite(depth) & (well >= depth) & (depth >= 0)
        result[valid, i] = well[valid] - depth[valid]
    valid = np.isfinite(flow) & np.isfinite(water) & (flow >= 0) & (water >= 0) & (water <= 100)
    result[valid, 2] = flow[valid] * water[valid] / 100
    return result


def models():
    baseline = candidates()['hist_gradient_boosting']
    engineering = clone(baseline)
    from .data_research import WELL_DEPTH, PUMP_DEPTH, PERFORATION_DEPTH
    columns = (WELL_DEPTH, PUMP_DEPTH, PERFORATION_DEPTH,
               'Cредний дебит по жидкости, м3', 'Cредняя обводненность, %')
    engineering.named_steps['preprocess'].transformers.append(('derived', Pipeline([
        ('derive', FunctionTransformer(derived)),
        ('impute', SimpleImputer(strategy='median', keep_empty_features=True))]),
        [NUMERIC_FEATURES.index(name) for name in columns]))
    result = {'hgb': baseline, 'hgb_derived': engineering}
    unavailable = {}
    for module, cls, kwargs in [
        ('catboost', 'CatBoostClassifier', dict(iterations=200, depth=5, learning_rate=0.07, l2_leaf_reg=3, verbose=False, thread_count=1, random_seed=RANDOM_STATE, allow_writing_files=False)),
        ('xgboost', 'XGBClassifier', dict(n_estimators=200, max_depth=3, learning_rate=0.07, reg_lambda=3, n_jobs=1, random_state=RANDOM_STATE)),
        ('lightgbm', 'LGBMClassifier', dict(n_estimators=200, num_leaves=15, min_child_samples=15, learning_rate=0.07, reg_lambda=3, verbosity=-1, n_jobs=1, random_state=RANDOM_STATE))]:
        try:
            estimator = getattr(importlib.import_module(module), cls)(**kwargs)
            result[module] = Pipeline([('preprocess', make_preprocessor()), ('model', estimator)])
        except (ImportError, OSError) as exc:
            unavailable[module] = str(exc)
    return result, unavailable


def counts(y, predictions):
    y, predictions = np.asarray(y), np.asarray(predictions)
    tp = int(np.sum((y == 1) & (predictions == 1)))
    fp = int(np.sum((y == 0) & (predictions == 1)))
    tn = int(np.sum((y == 0) & (predictions == 0)))
    fn = int(np.sum((y == 1) & (predictions == 0)))
    return {'tp': tp, 'fp': fp, 'fn': fn, 'tn': tn,
            'precision': tp / (tp + fp) if tp + fp else None,
            'recall': tp / (tp + fn) if tp + fn else None,
            'specificity': tn / (tn + fp) if tn + fp else None}


def run_study(path=DEFAULT_BOOK):
    with threadpool_limits(limits=1):
        prepared = prepare_data(path)
        task = prepared.classification
        train = task.train
        variants, unavailable = models()
        results = {}
        for name, model in variants.items():
            predictions = {key: np.full(len(train.y), -1) for key in ('recall', 'precision')}
            fold_results = []
            for fit, valid in task.folds:
                subset = Partition(train.X[fit], train.y[fit], train.groups[fit], train.record_ids[fit])
                inner = grouped_splits(stratified_splitter(), subset.y, subset.groups, 'Вложенные фолды')
                for inner_fit, inner_valid in inner:
                    require_separation(subset.y[inner_fit], subset.y[inner_valid], subset.groups[inner_fit], subset.groups[inner_valid], True, 'Вложенный фолд')
                scores = out_of_fold_scores(subset, inner, model)
                precision_selection, feasible = choose_threshold(subset.y, scores)
                thresholds = {'recall': select_recall_threshold(subset.y, scores),
                              'precision': precision_selection['threshold']}
                valid_scores = clone(model).fit(subset.X, subset.y).predict_proba(train.X[valid])[:, 1]
                fold = {'thresholds': thresholds, 'precision_target_feasible': feasible}
                for key, threshold in thresholds.items():
                    predictions[key][valid] = valid_scores >= threshold
                    fold[key] = counts(train.y[valid], predictions[key][valid])
                fold_results.append(fold)
            if any(np.any(p < 0) for p in predictions.values()):
                raise ValueError('Фолды не покрывают обучающую выборку')
            results[name] = {key: counts(train.y, p) for key, p in predictions.items()}
            results[name]['folds'] = fold_results
        versions = {}
        for name in ('catboost', 'xgboost', 'lightgbm'):
            if name not in unavailable:
                versions[name] = importlib.import_module(name).__version__
    return {'scope': 'Только train T03; многократно использованные группы; test не оценивается',
            'source_sha256': prepared.source_sha256, 'partition_sha256': prepared.partition_sha256,
            'numpy_version': np.__version__, 'scikit_learn_version': sklearn.__version__,
            'random_state': RANDOM_STATE, 'package_versions': versions, 'unavailable': unavailable, 'results': results}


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
