"""Опциональный классификатор с нативной обработкой категорий."""

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin

from .analysis import InputError
from .features import FEATURE_COLUMNS, NUMERIC_FEATURES
from .validation import RANDOM_STATE


def native_values(X):
    """Передать CatBoost текстовые категории и числовые пропуски."""
    result = np.asarray(X, dtype=object).copy()
    result[:, :len(NUMERIC_FEATURES)] = np.asarray(result[:, :len(NUMERIC_FEATURES)], dtype=float)
    for i in range(len(NUMERIC_FEATURES), len(FEATURE_COLUMNS)):
        result[:, i] = ["__MISSING__" if value is None else str(value) for value in result[:, i]]
    return result


class NativeCatBoost(ClassifierMixin, BaseEstimator):
    def __init__(self, *, iterations=200, depth=5, learning_rate=0.07, l2_leaf_reg=3):
        self.iterations = iterations
        self.depth = depth
        self.learning_rate = learning_rate
        self.l2_leaf_reg = l2_leaf_reg

    def fit(self, X, y):
        try:
            from catboost import CatBoostClassifier
        except ImportError as exc:
            raise InputError("Для CatBoost выполните: python -m pip install catboost==1.2.10") from exc
        self.model_ = CatBoostClassifier(
            iterations=self.iterations, depth=self.depth,
            learning_rate=self.learning_rate, l2_leaf_reg=self.l2_leaf_reg,
            verbose=False, thread_count=1, random_seed=RANDOM_STATE, allow_writing_files=False,
            cat_features=list(range(len(NUMERIC_FEATURES), len(FEATURE_COLUMNS))),
        )
        self.model_.fit(native_values(X), y)
        self.classes_ = self.model_.classes_
        return self

    def predict_proba(self, X):
        return self.model_.predict_proba(native_values(X))


def regularized_catboost():
    return NativeCatBoost(iterations=250, depth=4, learning_rate=0.05, l2_leaf_reg=8)
