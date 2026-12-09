"""Исследование физических признаков на train T03, без оценки test."""
import argparse
import json
import platform

import numpy as np
import sklearn
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, InputError
from .classification import candidates, choose_threshold, metrics
from .classification_recall_study import field_split, field_values, select_recall_threshold
from .classification_tradeoffs import out_of_fold_scores
from .features import FEATURE_COLUMNS, NUMERIC_FEATURES
from .validation import Partition, RANDOM_STATE, grouped_splits, prepare_data, require_separation, stratified_splitter

NNO = 'ННО текущ., сут'
# Набор определён по физическому смыслу, не по значимости на исследованных данных.
PHYSICAL_NUMERIC = tuple(name for name in NUMERIC_FEATURES if name != NNO)
PHYSICAL_CATEGORICAL = tuple(name for name in FEATURE_COLUMNS[len(NUMERIC_FEATURES):] if name != 'Пласт')
COMBINATION_INPUTS = ('Cредний дебит по жидкости, м3', 'Cредняя обводненность, %',
                      'Давление пластовое, атм', 'Давление на устье, атм', 'Ca2+', 'Mg2+')


def physical_combinations(values):
    """Водный дебит (исходная единица дебита), разность давлений (атм), Ca+Mg (мг/л)."""
    x = np.asarray(values, dtype=float)
    q, water, reservoir, wellhead, ca, mg = x.T
    out = np.full((len(x), 3), np.nan)
    valid = np.isfinite(q) & (q >= 0) & np.isfinite(water) & (water >= 0) & (water <= 100)
    out[valid, 0] = q[valid] * water[valid] / 100
    valid = np.isfinite(reservoir) & (reservoir >= 0) & np.isfinite(wellhead) & (wellhead >= 0)
    out[valid, 1] = reservoir[valid] - wellhead[valid]
    valid = np.isfinite(ca) & (ca >= 0) & np.isfinite(mg) & (mg >= 0)
    out[valid, 2] = ca[valid] + mg[valid]
    return out


def study_models():
    baseline = candidates()['hist_gradient_boosting']
    models = {'baseline_all_with_nno': baseline}
    for with_nno in (False, True):
        for combos in (False, True):
            numeric = PHYSICAL_NUMERIC + ((NNO,) if with_nno else ())
            transformers = [('numeric', SimpleImputer(strategy='median', keep_empty_features=True),
                             [FEATURE_COLUMNS.index(n) for n in numeric]),
                            ('categorical', OneHotEncoder(handle_unknown='ignore', sparse_output=False),
                             [FEATURE_COLUMNS.index(n) for n in PHYSICAL_CATEGORICAL])]
            if combos:
                transformers.append(('physical', Pipeline([
                    ('derive', FunctionTransformer(physical_combinations)),
                    ('impute', SimpleImputer(strategy='median', keep_empty_features=True))]),
                    [FEATURE_COLUMNS.index(n) for n in COMBINATION_INPUTS]))
            model = clone(baseline)
            model.set_params(preprocess=ColumnTransformer(transformers))
            models[f'physical_nno_{int(with_nno)}_combinations_{int(combos)}'] = model
    return models


def nested_evaluate(train, folds, model, *, include_balanced=False):
    scores = np.full(len(train.y), np.nan)
    objectives = ('precision', 'recall', 'balanced') if include_balanced else ('precision', 'recall')
    predictions = {key: np.full(len(train.y), -1) for key in objectives}
    details = []
    for fit, valid in folds:
        subset = Partition(train.X[fit], train.y[fit], train.groups[fit], train.record_ids[fit])
        inner = grouped_splits(stratified_splitter(), subset.y, subset.groups, 'Вложенные фолды')
        for a, b in inner:
            require_separation(subset.y[a], subset.y[b], subset.groups[a], subset.groups[b], True, 'Вложенный фолд')
        inner_scores = out_of_fold_scores(subset, inner, model)
        precision_choice, feasible = choose_threshold(subset.y, inner_scores)
        thresholds = {'precision': precision_choice['threshold'],
                      'recall': select_recall_threshold(subset.y, inner_scores)}
        if include_balanced:
            thresholds['balanced'] = choose_threshold(subset.y, inner_scores, objective='balanced')[0]['threshold']
        fitted = clone(model).fit(subset.X, subset.y)
        scores[valid] = fitted.predict_proba(train.X[valid])[:, 1]
        for key, threshold in thresholds.items():
            predictions[key][valid] = scores[valid] >= threshold
        details.append({'thresholds': thresholds, 'inner_precision_feasible': feasible,
                        'validation': {key: metrics(train.y[valid], scores[valid], threshold)
                                       for key, threshold in thresholds.items()}})
    if not np.isfinite(scores).all() or any(np.any(p < 0) for p in predictions.values()):
        raise ValueError('Фолды не покрывают train')
    aggregate = {}
    for key, pred in predictions.items():
        tp = int(np.sum((pred == 1) & (train.y == 1)))
        fp = int(np.sum((pred == 1) & (train.y == 0)))
        fn = int(np.sum((pred == 0) & (train.y == 1)))
        tn = int(np.sum((pred == 0) & (train.y == 0)))
        aggregate[key] = {'tp': tp, 'fp': fp, 'fn': fn, 'tn': tn,
                          'precision': tp / (tp + fp) if tp + fp else None,
                          'recall': tp / (tp + fn)}
    return {'fixed_0_5': metrics(train.y, scores, .5), 'nested_predictions': aggregate, 'folds': details}


def field_evaluate(train, fields, models):
    eligible = [f for f in set(fields) if set(train.y[fields == f]) == {0, 1}]
    selected = sorted(eligible, key=lambda f: (-int(np.sum(fields == f)), f))[:2]
    results = []
    for field in selected:
        fit, valid = field_split(fields, train.groups, field)
        require_separation(train.y[fit], train.y[valid], train.groups[fit], train.groups[valid], True, 'Месторождение')
        subset = Partition(train.X[fit], train.y[fit], train.groups[fit], train.record_ids[fit])
        folds = grouped_splits(stratified_splitter(), subset.y, subset.groups, 'Фолды вне месторождения')
        for a, b in folds:
            require_separation(subset.y[a], subset.y[b], subset.groups[a], subset.groups[b], True, 'Фолд вне месторождения')
        entry = {'field': field, 'fit_rows': len(fit), 'validation_rows': len(valid),
                 'excluded_shared_well_rows': len(train.y) - len(fit) - len(valid), 'models': {}}
        for name, model in models.items():
            inner_scores = out_of_fold_scores(subset, folds, model)
            choice, feasible = choose_threshold(subset.y, inner_scores)
            thresholds = {'precision': choice['threshold'], 'recall': select_recall_threshold(subset.y, inner_scores)}
            scores = clone(model).fit(subset.X, subset.y).predict_proba(train.X[valid])[:, 1]
            entry['models'][name] = {'inner_precision_feasible': feasible,
                'validation': {key: metrics(train.y[valid], scores, threshold) for key, threshold in thresholds.items()}}
        results.append(entry)
    return results


def run_study(path=DEFAULT_BOOK):
    with threadpool_limits(limits=1):
        prepared = prepare_data(path)
        train = prepared.classification.train
        models = study_models()
        grouped = {name: nested_evaluate(train, prepared.classification.folds, model) for name, model in models.items()}
        fields = field_values(path, train.record_ids, prepared.source_sha256)
        field_results = field_evaluate(train, fields, models)
    return {'scope': 'Только train T03; данные неоднократно исследованы, OOF и перенос не независимы; test не оценивался.',
            'source_sha256': prepared.source_sha256, 'partition_sha256': prepared.partition_sha256,
            'python_version': platform.python_version(), 'numpy_version': np.__version__,
            'scikit_learn_version': sklearn.__version__, 'random_state': RANDOM_STATE,
            'physical_numeric': PHYSICAL_NUMERIC, 'physical_categorical': PHYSICAL_CATEGORICAL,
            'train_rows': len(train.y), 'train_wells': len(set(train.groups)),
            'grouped_oof': grouped, 'field_holdouts': field_results}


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
