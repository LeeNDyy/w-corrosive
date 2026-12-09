"""Исследовательское сравнение порогов только на OOF обучающих групп T03."""

import argparse
import json

import numpy as np
from sklearn.base import clone

from .analysis import DEFAULT_BOOK, InputError
from .classification import candidates, metrics
from .validation import prepare_data, validate_folds


def out_of_fold_scores(train, folds, model):
    folds = validate_folds(train.y, train.groups, folds, classification=True, purpose="Внеобучающие прогнозы T04")
    scores = np.full(len(train.y), np.nan)
    for fit, valid in folds:
        fitted = clone(model).fit(train.X[fit], train.y[fit])
        scores[valid] = fitted.predict_proba(train.X[valid])[:, 1]
    if not np.isfinite(scores).all():
        raise ValueError("Внутренние фолды не покрывают обучающую выборку")
    return scores


def tradeoffs(y, scores):
    """Исследовательские пороги на тех же OOF-предсказаниях, что и метрики."""
    choices = []
    for threshold in np.unique(scores):
        positive = scores >= threshold
        tp = int(np.sum(positive & (y == 1)))
        fp = int(np.sum(positive & (y == 0)))
        fn = int(np.sum(~positive & (y == 1)))
        precision = tp / (tp + fp)
        recall = tp / (tp + fn)
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
        choices.append((float(threshold), precision, recall, f1, tp + fp))
    feasible_precision = [c for c in choices if c[1] >= 0.8 and c[4] >= 10]
    feasible_recall = [c for c in choices if c[2] >= 0.8 and c[4] >= 10]
    precision_choice = max(feasible_precision, key=lambda c: (c[2], c[1], c[0]), default=None)
    recall_choice = max(feasible_recall, key=lambda c: (c[1], c[2], c[0]), default=None)
    f1_choice = max(choices, key=lambda c: (c[3], c[2], c[0]))
    return {
        "fixed_threshold_0_5": metrics(y, scores, 0.5),
        "max_recall_at_precision_0_8": metrics(y, scores, precision_choice[0]) if precision_choice else None,
        "max_precision_at_recall_0_8": metrics(y, scores, recall_choice[0]) if recall_choice else None,
        "max_f1": metrics(y, scores, f1_choice[0]),
    }


def main():
    parser = argparse.ArgumentParser(description="Исследование компромисса precision/recall на OOF обучающих групп")
    parser.add_argument("file", nargs="?", default=DEFAULT_BOOK, help="путь к Excel-файлу")
    args = parser.parse_args()
    try:
        prepared = prepare_data(args.file)
        task = prepared.classification
        scores = out_of_fold_scores(task.train, task.folds, candidates()["random_forest"])
        result = {
            "scope": "train OOF only; пороги подобраны по этим же OOF и оптимистичны",
            "model": "random_forest", "source_sha256": prepared.source_sha256,
            "partition_sha256": prepared.partition_sha256,
            "results": tradeoffs(task.train.y, scores),
        }
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (InputError, OSError, ValueError) as exc:
        parser.exit(2, f"Ошибка: {exc}\n")


if __name__ == "__main__":
    main()
