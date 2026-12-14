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
                             precision_recall_curve, precision_score, recall_score, roc_auc_score)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from .analysis import DEFAULT_BOOK, InputError
from .features import FEATURE_COLUMNS, make_preprocessor
from .validation import RANDOM_STATE, prepare_data, validate_folds

TARGET_PRECISION = 0.95
MIN_POSITIVE_PREDICTIONS = 10
CLASSIFICATION_PROTOCOL = "t04-v3"
ESTIMATOR_CHOICES = ("auto", "catboost")
OBJECTIVES = {
    "precision": "OOF precision ≥ 0,95 и ≥ 10 положительных ответов: максимальный recall, иначе максимальный F1",
    "balanced": "максимум из min(precision, recall) на OOF, затем максимальный F1",
    "defense": "максимальная Average Precision на OOF, порог по максимальному F1",
}


def candidates(estimator="auto"):
    if estimator == "catboost":
        from .catboost_model import regularized_catboost
        return {"catboost_depth4": regularized_catboost()}
    if estimator != "auto":
        raise InputError(f"Неизвестный вариант модели: {estimator}")
    models = {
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
    models["hist_gradient_boosting_small_leaves"] = clone(models["hist_gradient_boosting"]).set_params(
        model__min_samples_leaf=5,
    )
    return models


def metrics(y, scores, threshold):
    prediction = (scores >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, prediction, labels=[0, 1]).ravel()
    precision = float(precision_score(y, prediction, zero_division=0)) if tp + fp else None
    recall = float(recall_score(y, prediction, zero_division=0))
    return {
        "rows": len(y), "threshold": float(threshold),
        "precision": precision, "recall": recall,
        "specificity": float(tn / (tn + fp)) if tn + fp else None,
        "accuracy": float((tp + tn) / len(y)),
        "f1": float(f1_score(y, prediction, zero_division=0)),
        "average_precision_pr_auc": float(average_precision_score(y, scores)),
        "roc_auc": float(roc_auc_score(y, scores)),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "positive_predictions": int(tp + fp),
    }


def choose_threshold(y, scores, *, objective="precision"):
    """Выбрать порог по одному проходу precision-recall по уникальным оценкам."""
    y = np.asarray(y)
    precision, recall, thresholds = precision_recall_curve(y, scores)
    # Последняя точка кривой соответствует отсутствию положительных ответов и не имеет порога.
    precision, recall = precision[:-1], recall[:-1]
    answer_count = len(scores) - np.searchsorted(np.sort(scores), thresholds)
    positives = np.count_nonzero(y == 1)
    tp = np.rint(recall * positives)
    f1 = 2 * tp / (answer_count + positives)
    enough_answers = answer_count >= MIN_POSITIVE_PREDICTIONS
    meets_precision = (precision >= TARGET_PRECISION) & enough_answers
    if objective == "precision":
        if meets_precision.any():
            idx = max(np.flatnonzero(meets_precision), key=lambda i: (recall[i], precision[i], thresholds[i]))
        else:
            idx = max(range(len(thresholds)), key=lambda i: (f1[i], recall[i], thresholds[i]))
        met = bool(meets_precision[idx])
    elif objective == "balanced":
        idx = max(range(len(thresholds)), key=lambda i: (min(precision[i], recall[i]), f1[i], thresholds[i]))
        met = bool(meets_precision[idx] and recall[idx] >= TARGET_PRECISION)
    elif objective == "defense":
        idx = max(range(len(thresholds)), key=lambda i: (f1[i], recall[i], thresholds[i]))
        met = None
    else:
        raise ValueError(f"Неизвестный критерий выбора порога: {objective}")
    return metrics(y, scores, thresholds[idx]), met


def select_model(train, folds, model_candidates=None, *, objective="precision"):
    """Подбор модели и порога по OOF; отложенный тест в функцию не передаётся."""
    folds = validate_folds(train.y, train.groups, folds, classification=True, purpose="Подбор T04")
    model_candidates = candidates() if model_candidates is None else model_candidates
    results = {}
    for name, pipeline in model_candidates.items():
        scores = np.full(len(train.y), np.nan)
        for fit, valid in folds:
            model = clone(pipeline).fit(train.X[fit], train.y[fit])
            scores[valid] = model.predict_proba(train.X[valid])[:, 1]
        if not np.isfinite(scores).all():
            raise ValueError("Внутренние фолды не покрывают обучающую выборку")
        best, feasible = choose_threshold(train.y, scores, objective=objective)
        results[name] = {"pooled_oof": best, "target_met": feasible,
                         "folds_at_selected_threshold": [
                             metrics(train.y[valid], scores[valid], best["threshold"])
                             for _, valid in folds]}

    def selection_key(result):
        pooled = result["pooled_oof"]
        if objective == "defense":
            return pooled["average_precision_pr_auc"], pooled["f1"]
        if objective == "balanced":
            return min(pooled["precision"] or 0, pooled["recall"]), pooled["f1"]
        achieved = result["target_met"]
        return achieved, pooled["recall"] if achieved else pooled["f1"], pooled["precision"] or 0

    winner = max(results, key=lambda name: selection_key(results[name]))
    return winner, results


def classification_report(path=DEFAULT_BOOK, *, objective="precision", estimator="auto"):
    prepared = prepare_data(path)
    task = prepared.classification
    models = candidates(estimator)
    winner, validation = select_model(task.train, task.folds, models, objective=objective)
    threshold = validation[winner]["pooled_oof"]["threshold"]
    model = clone(models[winner]).fit(task.train.X, task.train.y)
    baseline = DummyClassifier(strategy="most_frequent").fit(task.train.X, task.train.y)
    # Внешний тест используется только после полного выбора модели и порога.
    scores = model.predict_proba(task.test.X)[:, 1]
    baseline_scores = baseline.predict_proba(task.test.X)[:, 1]
    return {
        "protocol": CLASSIFICATION_PROTOCOL, "source_sha256": prepared.source_sha256,
        "partition_sha256": prepared.partition_sha256, "numpy_version": np.__version__,
        "scikit_learn_version": sklearn.__version__, "random_state": RANDOM_STATE,
        "features": FEATURE_COLUMNS, "selection": validation, "selected_model": winner,
        "objective": objective, "selection_rule": OBJECTIVES[objective],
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
    parser.add_argument("--objective", choices=OBJECTIVES, default="precision", help="правило выбора модели и порога")
    parser.add_argument("--model", choices=ESTIMATOR_CHOICES, default="auto", help="вариант классификатора")
    args = parser.parse_args()
    try:
        result = classification_report(args.file, objective=args.objective, estimator=args.model)
    except (InputError, OSError, ValueError) as exc:
        parser.exit(2, f"Ошибка: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
