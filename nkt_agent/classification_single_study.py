"""Вложенное сравнение отдельных признаков и моделей только на train T03."""
import argparse
import json
import numpy as np
import sklearn
from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import average_precision_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, FunctionTransformer
from sklearn.tree import DecisionTreeClassifier
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, InputError
from .classification import candidates
from .classification_extended_study import counts
from .classification_recall_study import select_recall_threshold
from .classification_tradeoffs import out_of_fold_scores
from .features import FEATURE_COLUMNS, NUMERIC_FEATURES
from .validation import Partition, RANDOM_STATE, grouped_splits, prepare_data, require_separation, stratified_splitter


def one_column(index):
    preprocessing = (SimpleImputer(strategy='median', keep_empty_features=True)
                     if index < len(NUMERIC_FEATURES) else OneHotEncoder(handle_unknown='ignore'))
    return Pipeline([('preprocess', ColumnTransformer([('column', preprocessing, [index])])),
                     ('model', DecisionTreeClassifier(max_leaf_nodes=7, min_samples_leaf=15,
                                                      random_state=RANDOM_STATE))])


def native_values(X):
    """Категории задаются строками, численные пропуски CatBoost обрабатывает сам."""
    result = np.asarray(X, dtype=object).copy()
    result[:, :len(NUMERIC_FEATURES)] = np.asarray(result[:, :len(NUMERIC_FEATURES)], dtype=float)
    for i in range(len(NUMERIC_FEATURES), len(FEATURE_COLUMNS)):
        result[:, i] = ['__MISSING__' if value is None else str(value) for value in result[:, i]]
    return result


class NativeCatBoost(ClassifierMixin, BaseEstimator):
    def fit(self, X, y):
        from catboost import CatBoostClassifier
        self.model_ = CatBoostClassifier(iterations=200, depth=5, learning_rate=0.07, l2_leaf_reg=3,
            verbose=False, thread_count=1, random_seed=RANDOM_STATE, allow_writing_files=False,
            cat_features=list(range(len(NUMERIC_FEATURES), len(FEATURE_COLUMNS))))
        self.model_.fit(native_values(X), y)
        self.classes_ = self.model_.classes_
        return self

    def predict_proba(self, X):
        return self.model_.predict_proba(native_values(X))


def native_catboost():
    return NativeCatBoost()


def precision_threshold(y, scores):
    """Равносильно choose_threshold: precision >= .95 и 10 ответов, иначе max F1."""
    options = []
    for threshold in np.unique(scores):
        result = counts(y, scores >= threshold)
        n = result['tp'] + result['fp']
        precision, recall = result['precision'], result['recall']
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
        options.append((threshold, precision, recall, n, f1))
    feasible = [x for x in options if x[1] >= .95 and x[3] >= 10]
    if feasible:
        return float(max(feasible, key=lambda x: (x[2], x[1], x[0]))[0]), True
    return float(max(options, key=lambda x: (x[4], x[2], x[0]))[0]), False


def run_study(path=DEFAULT_BOOK):
    with threadpool_limits(limits=1):
        prepared = prepare_data(path)
        task = prepared.classification
        train = task.train
        variants = {name: one_column(i) for i, name in enumerate(FEATURE_COLUMNS)}
        variants['HGB all'] = candidates()['hist_gradient_boosting']
        variants['CatBoost native'] = native_catboost()
        predictions = {name: {rule: np.full(len(train.y), -1) for rule in ('recall', 'precision')} for name in (*variants, 'selected one column')}
        fold_details = []
        for fit, valid in task.folds:
            require_separation(train.y[fit], train.y[valid], train.groups[fit], train.groups[valid], True, 'Внешний фолд')
            subset = Partition(train.X[fit], train.y[fit], train.groups[fit], train.record_ids[fit])
            inner = grouped_splits(stratified_splitter(), subset.y, subset.groups, 'Внутренние фолды')
            for a, b in inner:
                require_separation(subset.y[a], subset.y[b], subset.groups[a], subset.groups[b], True, 'Внутренний фолд')
            inner_results = {}
            for name, model in variants.items():
                scores = out_of_fold_scores(subset, inner, model)
                precision, feasible = precision_threshold(subset.y, scores)
                thresholds = {'recall': select_recall_threshold(subset.y, scores), 'precision': precision}
                valid_scores = clone(model).fit(subset.X, subset.y).predict_proba(train.X[valid])[:, 1]
                for rule, threshold in thresholds.items():
                    predictions[name][rule][valid] = valid_scores >= threshold
                inner_results[name] = {'ap': float(average_precision_score(subset.y, scores)),
                                       'precision_feasible': feasible, 'thresholds': thresholds}
            winner = max(FEATURE_COLUMNS, key=lambda name: inner_results[name]['ap'])
            for rule in ('recall', 'precision'):
                predictions['selected one column'][rule][valid] = predictions[winner][rule][valid]
            fold_details.append({'selected_feature': winner, 'inner': inner_results})
        if any(np.any(p < 0) for rules in predictions.values() for p in rules.values()):
            raise ValueError('Фолды не покрывают обучающую выборку')
        results = {name: {rule: counts(train.y, p) for rule, p in rules.items()} for name, rules in predictions.items()}
        import catboost
        return {'scope': 'Только train T03; ранее многократно исследованные группы; test не оценивается',
                'source_sha256': prepared.source_sha256, 'partition_sha256': prepared.partition_sha256,
                'numpy': np.__version__, 'sklearn': sklearn.__version__, 'catboost': catboost.__version__,
                'random_state': RANDOM_STATE, 'results': results, 'folds': fold_details}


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
