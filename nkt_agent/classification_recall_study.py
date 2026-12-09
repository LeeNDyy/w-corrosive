"""Предварительное исследование recall только на обучающих группах T03."""

import argparse
from collections import Counter
import json

import numpy as np
import sklearn
from sklearn.base import clone
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, FIELD, InputError, file_hash, read_book
from .classification import candidates, metrics
from .classification_tradeoffs import out_of_fold_scores
from .data_research import RECORD_ID
from .features import NUMERIC_FEATURES
from .validation import grouped_splits, prepare_data, require_separation, stratified_splitter


def chemistry(values):
    """Сумма Ca и Mg, и отношение хлорида к минерализации; единицы исходно мг/л."""
    numbers = np.asarray(values, dtype=float)
    ca, mg, chloride, mineral = numbers.T
    result = np.full((len(numbers), 2), np.nan)
    valid = np.isfinite(ca) & np.isfinite(mg) & (ca >= 0) & (mg >= 0)
    result[valid, 0] = ca[valid] + mg[valid]
    valid = np.isfinite(chloride) & np.isfinite(mineral) & (chloride >= 0) & (mineral > 0)
    np.divide(chloride, mineral, out=result[:, 1], where=valid)
    return result


def select_recall_threshold(y, scores, target=0.95):
    """Наибольший порог с recall не ниже цели; связанные оценки не разрываются."""
    y, scores = np.asarray(y), np.asarray(scores)
    if len(y) != len(scores) or not len(y) or not np.isfinite(scores).all() or not (y == 1).any():
        raise ValueError('Нужны конечные оценки и хотя бы один положительный пример')
    if not 0 < target <= 1:
        raise ValueError('Цель recall должна быть в интервале (0, 1]')
    positive_scores = np.sort(scores[y == 1])[::-1]
    required = int(np.ceil(target * len(positive_scores)))
    return float(positive_scores[required - 1])


def field_split(fields, groups, field):
    """Проверочное месторождение целиком; общие коды скважин исключены из обучения."""
    valid = np.flatnonzero(fields == field)
    held_groups = set(groups[valid])
    fit = np.flatnonzero((fields != field) & ~np.isin(groups, list(held_groups)))
    return fit, valid


def study_models():
    models = candidates()
    physical = clone(models['hist_gradient_boosting'])
    indices = [NUMERIC_FEATURES.index(name) for name in ('Ca2+', 'Mg2+', 'Cl-', 'Общая минерализация, мг/л')]
    physical.named_steps['preprocess'].transformers.append((
        'chemistry', Pipeline([('derive', FunctionTransformer(chemistry)),
                              ('impute', SimpleImputer(strategy='median', keep_empty_features=True))]), indices))
    return {'hist_gradient_boosting': models['hist_gradient_boosting'],
            'random_forest': models['random_forest'], 'hist_chemistry': physical}


def field_values(path, train_ids, source_sha256):
    if file_hash(path) != source_sha256:
        raise InputError('Книга изменилась после подготовки данных')
    headers, rows, _ = read_book(path)
    if file_hash(path) != source_sha256:
        raise InputError('Книга изменилась при чтении месторождений')
    index = {name: i for i, name in enumerate(headers)}
    train_id_set = set(train_ids)
    lookup = {row[index[RECORD_ID]]: row[index[FIELD]] for row in rows if row[index[RECORD_ID]] in train_id_set}
    if len(lookup) != len(train_ids) or any(not isinstance(lookup[key], str) or not lookup[key].strip() for key in train_ids):
        raise InputError('Не удалось сопоставить месторождения с обучающими записями')
    return np.array([lookup[key] for key in train_ids], dtype=object)


def field_experiments(train, fields, model):
    # Два крупнейших месторождения, содержащих оба класса, выбираются без метрик моделей.
    eligible = [field for field in set(fields) if set(train.y[fields == field]) == {0, 1}]
    selected = sorted(eligible, key=lambda field: (-int(np.sum(fields == field)), field))[:2]
    results = []
    for field in selected:
        fit, valid = field_split(fields, train.groups, field)
        require_separation(train.y[fit], train.y[valid], train.groups[fit], train.groups[valid], True, 'Месторождение')
        folds = grouped_splits(stratified_splitter(), train.y[fit], train.groups[fit], 'Внутренние фолды месторождения')
        for inner_fit, inner_valid in folds:
            require_separation(train.y[fit][inner_fit], train.y[fit][inner_valid], train.groups[fit][inner_fit],
                               train.groups[fit][inner_valid], True, 'Внутренний фолд месторождения')
        # Partition-like view contains no held-field rows.
        from .validation import Partition
        subset = Partition(train.X[fit], train.y[fit], train.groups[fit], train.record_ids[fit])
        inner_scores = out_of_fold_scores(subset, folds, model)
        threshold = select_recall_threshold(subset.y, inner_scores)
        fitted = clone(model).fit(subset.X, subset.y)
        scores = fitted.predict_proba(train.X[valid])[:, 1]
        results.append({'field': field, 'fit_rows': len(fit), 'validation_rows': len(valid),
                        'excluded_other_field_rows_shared_wells': len(train.y) - len(fit) - len(valid),
                        'fit_wells': len(set(train.groups[fit])), 'validation_wells': len(set(train.groups[valid])),
                        'inner_oof': metrics(subset.y, inner_scores, threshold),
                        'field_validation': metrics(train.y[valid], scores, threshold)})
    return results


def run_study(path=DEFAULT_BOOK):
    with threadpool_limits(limits=1):
        prepared = prepare_data(path)
        task = prepared.classification
        models = study_models()
        results = {}
        for name, model in models.items():
            scores = out_of_fold_scores(task.train, task.folds, model)
            threshold = select_recall_threshold(task.train.y, scores)
            results[name] = {'pooled_oof': metrics(task.train.y, scores, threshold),
                             'folds_at_pooled_threshold': [metrics(task.train.y[valid], scores[valid], threshold)
                                                           for _, valid in task.folds]}
        fields = field_values(path, task.train.record_ids, prepared.source_sha256)
        field_results = field_experiments(task.train, fields, models['hist_gradient_boosting'])
    return {'scope': 'Только обучающие группы T03; многократно использованные OOF и месторождения не независимы. '
                     'Пороги в OOF оптимистичны; модель и доступность признаков требуют внешней проверки.',
            'source_sha256': prepared.source_sha256, 'partition_sha256': prepared.partition_sha256,
            'numpy_version': np.__version__, 'scikit_learn_version': sklearn.__version__,
            'train_rows': len(task.train.y), 'train_wells': len(set(task.train.groups)),
            'train_fields': len(set(fields)), 'field_counts': dict(Counter(fields)),
            'grouped_oof': results, 'field_holdouts': field_results}


def main():
    parser = argparse.ArgumentParser(description='Предварительное исследование recall и переноса между месторождениями')
    parser.add_argument('file', nargs='?', default=DEFAULT_BOOK)
    args = parser.parse_args()
    try:
        print(json.dumps(run_study(args.file), ensure_ascii=False, indent=2, allow_nan=False))
    except (InputError, OSError, ValueError) as exc:
        parser.exit(2, f'Ошибка: {exc}\n')


if __name__ == '__main__':
    main()
