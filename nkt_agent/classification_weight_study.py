"""Фиксированное сравнение CatBoost с весами классов и без на train T03."""
import argparse
import json
import numpy as np
import sklearn
from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.metrics import average_precision_score, roc_auc_score
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, InputError
from .catboost_model import native_values
from .classification import candidates
from .classification_extended_study import counts
from .classification_recall_study import select_recall_threshold
from .classification_single_study import native_catboost, precision_threshold
from .classification_tradeoffs import out_of_fold_scores
from .features import FEATURE_COLUMNS, NUMERIC_FEATURES
from .validation import Partition, RANDOM_STATE, grouped_splits, prepare_data, require_separation, stratified_splitter


class BalancedCatBoost(ClassifierMixin, BaseEstimator):
    def fit(self, X, y):
        from catboost import CatBoostClassifier
        self.model_ = CatBoostClassifier(iterations=200, depth=5, learning_rate=0.07, l2_leaf_reg=3,
            verbose=False, thread_count=1, random_seed=RANDOM_STATE, allow_writing_files=False,
            auto_class_weights='Balanced', cat_features=list(range(len(NUMERIC_FEATURES), len(FEATURE_COLUMNS))))
        self.model_.fit(native_values(X), y)
        self.classes_ = self.model_.classes_
        return self

    def predict_proba(self, X):
        return self.model_.predict_proba(native_values(X))


def run_study(path=DEFAULT_BOOK):
    import catboost
    with threadpool_limits(limits=1):
        prepared = prepare_data(path)
        task, train = prepared.classification, prepared.classification.train
        models = {'hgb': candidates()['hist_gradient_boosting'], 'catboost_native': native_catboost(),
                  'catboost_balanced': BalancedCatBoost()}
        predictions = {name: {rule: np.full(len(train.y), -1) for rule in ('recall', 'precision', 'fixed_0_5')} for name in models}
        scores = {name: np.full(len(train.y), np.nan) for name in models}
        folds = []
        for fit, valid in task.folds:
            require_separation(train.y[fit], train.y[valid], train.groups[fit], train.groups[valid], True, 'Внешний фолд')
            subset = Partition(train.X[fit], train.y[fit], train.groups[fit], train.record_ids[fit])
            inner = grouped_splits(stratified_splitter(), subset.y, subset.groups, 'Внутренние фолды')
            for a, b in inner:
                require_separation(subset.y[a], subset.y[b], subset.groups[a], subset.groups[b], True, 'Внутренний фолд')
            fold = {}
            for name, model in models.items():
                inner_scores = out_of_fold_scores(subset, inner, model)
                precision, feasible = precision_threshold(subset.y, inner_scores)
                thresholds = {'recall': select_recall_threshold(subset.y, inner_scores), 'precision': precision, 'fixed_0_5': 0.5}
                valid_scores = clone(model).fit(subset.X, subset.y).predict_proba(train.X[valid])[:, 1]
                scores[name][valid] = valid_scores
                fold[name] = {'thresholds': thresholds, 'precision_feasible': feasible,
                              'ap': float(average_precision_score(train.y[valid], valid_scores)),
                              'roc_auc': float(roc_auc_score(train.y[valid], valid_scores))}
                for rule, threshold in thresholds.items():
                    predictions[name][rule][valid] = valid_scores >= threshold
                    fold[name][rule] = counts(train.y[valid], predictions[name][rule][valid])
            folds.append(fold)
        if any(np.any(p < 0) for rules in predictions.values() for p in rules.values()) or any(not np.isfinite(s).all() for s in scores.values()):
            raise ValueError('Фолды не покрывают обучающую выборку')
        return {'scope': 'Только train T03; ранее многократно исследованные группы; test не оценивается',
                'source_sha256': prepared.source_sha256, 'partition_sha256': prepared.partition_sha256,
                'numpy': np.__version__, 'sklearn': sklearn.__version__, 'catboost': catboost.__version__,
                'random_state': RANDOM_STATE,
                'results': {name: {'rules': {rule: counts(train.y, p) for rule, p in rules.items()},
                                   'pooled_ap': float(average_precision_score(train.y, scores[name])),
                                   'pooled_roc_auc': float(roc_auc_score(train.y, scores[name]))} for name, rules in predictions.items()},
                'folds': folds}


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
