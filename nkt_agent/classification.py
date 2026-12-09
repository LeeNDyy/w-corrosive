"""Классификация последнего осмотра с выбором только на обучающих группах."""

import argparse
import json

import numpy as np
import sklearn
from scipy.sparse import csr_matrix
from sklearn.base import clone
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score,
                             precision_score, recall_score, roc_auc_score)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from .analysis import DEFAULT_BOOK, InputError
from .features import FEATURE_COLUMNS, make_preprocessor
from .validation import RANDOM_STATE, prepare_data

TARGET_PRECISION = 0.95
MIN_POSITIVE_PREDICTIONS = 10


def candidates():
    return {
        "logistic": Pipeline([
            ("preprocess", make_preprocessor()),
            ("scale", StandardScaler()),
            ("sparse", FunctionTransformer(csr_matrix, accept_sparse=True)),
            ("model", LogisticRegression(max_iter=2000, random_state=RANDOM_STATE)),
        ]),
        "random_forest": Pipeline([
            ("preprocess", make_preprocessor()),
            ("model", RandomForestClassifier(n_estimators=250, min_samples_leaf=3,
                                              random_state=RANDOM_STATE, n_jobs=1)),
        ]),
        "hist_gradient_boosting": Pipeline([
            ("preprocess", make_preprocessor()),
            ("model", HistGradientBoostingClassifier(
                max_iter=200, max_leaf_nodes=15, min_samples_leaf=15,
                learning_rate=0.07, l2_regularization=3, early_stopping=False,
                random_state=RANDOM_STATE)),
        ]),
    }


def metrics(y, scores, threshold):
    prediction = (scores >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, prediction, labels=[0, 1]).ravel()
    return {
        "rows": len(y), "threshold": float(threshold),
        "precision": float(precision_score(y, prediction, zero_division=0)) if tp + fp else None,
        "recall": float(recall_score(y, prediction, zero_division=0)),
        "f1": float(f1_score(y, prediction, zero_division=0)),
        "average_precision_pr_auc": float(average_precision_score(y, scores)),
        "roc_auc": float(roc_auc_score(y, scores)),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "positive_predictions": int(tp + fp),
    }


def choose_threshold(y, scores):
    """Максимизировать recall при precision >= 0.95 и >= 10 ответах; иначе F1."""
    options = [metrics(y, scores, threshold) for threshold in np.unique(scores)]
    feasible = [m for m in options if m["precision"] is not None
                and m["precision"] >= TARGET_PRECISION
                and m["positive_predictions"] >= MIN_POSITIVE_PREDICTIONS]
    if feasible:
        best = max(feasible, key=lambda m: (m["recall"], m["precision"], m["threshold"]))
        return best, True
    return max(options, key=lambda m: (m["f1"], m["recall"], m["threshold"])), False


def select_model(train, folds, model_candidates=None):
    """Подбор модели и порога по OOF; отложенный тест в функцию не передаётся."""
    model_candidates = candidates() if model_candidates is None else model_candidates
    results = {}
    for name, pipeline in model_candidates.items():
        scores = np.full(len(train.y), np.nan)
        for fit, valid in folds:
            model = clone(pipeline).fit(train.X[fit], train.y[fit])
            scores[valid] = model.predict_proba(train.X[valid])[:, 1]
        if not np.isfinite(scores).all():
            raise ValueError("Внутренние фолды не покрывают обучающую выборку")
        best, feasible = choose_threshold(train.y, scores)
        results[name] = {"pooled_oof": best, "target_met": feasible,
                         "folds_at_selected_threshold": [
                             metrics(train.y[valid], scores[valid], best["threshold"])
                             for _, valid in folds]}
    # Модели, достигшие цели с минимальной поддержкой, сравниваются по recall.
    # Иначе выбирается максимальный F1. Порядок словаря разрешает полное равенство.
    winner = max(results, key=lambda name: (
        results[name]["target_met"],
        results[name]["pooled_oof"]["recall"] if results[name]["target_met"] else results[name]["pooled_oof"]["f1"],
        results[name]["pooled_oof"]["precision"] or 0,
    ))
    return winner, results


def classification_report(path=DEFAULT_BOOK):
    prepared = prepare_data(path)
    task = prepared.classification
    models = candidates()
    winner, validation = select_model(task.train, task.folds, models)
    threshold = validation[winner]["pooled_oof"]["threshold"]
    model = clone(models[winner]).fit(task.train.X, task.train.y)
    baseline = DummyClassifier(strategy="most_frequent").fit(task.train.X, task.train.y)
    # Внешний тест используется только после полного выбора модели и порога.
    scores = model.predict_proba(task.test.X)[:, 1]
    baseline_scores = baseline.predict_proba(task.test.X)[:, 1]
    return {
        "protocol": "t04-v1", "source_sha256": prepared.source_sha256,
        "partition_sha256": prepared.partition_sha256, "numpy_version": np.__version__,
        "scikit_learn_version": sklearn.__version__, "random_state": RANDOM_STATE,
        "features": FEATURE_COLUMNS, "selection": validation, "selected_model": winner,
        "selection_rule": "OOF precision >= 0.95 и >= 10 положительных ответов: максимальный recall; иначе максимальный F1",
        "test": metrics(task.test.y, scores, threshold),
        "baseline_most_frequent_test": metrics(task.test.y, baseline_scores, 0.5),
        "limitations": [
            "Класс относится к последнему осмотру, а не к будущему событию.",
            "Калибровка оценок не проверена; это не подтверждённые вероятности.",
            "Группировка по коду скважины; отсутствие дат исключает временную проверку.",
            "Доступность признаков до осмотра и перенос на другие месторождения не подтверждены.",
            "Выбор модели и порога оптимистичен на OOF; ранее просмотренный test не является свежей независимой проверкой изменений.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description="Классификация результатов последнего осмотра в JSON")
    parser.add_argument("file", nargs="?", default=DEFAULT_BOOK, help="путь к Excel-файлу")
    args = parser.parse_args()
    try:
        result = classification_report(args.file)
    except (InputError, OSError, ValueError) as exc:
        parser.exit(2, f"Ошибка: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
