"""Сравнение сокращённых наборов признаков на группах скважин."""

import argparse
from hashlib import sha256
import json

import catboost
import numpy as np
import sklearn
from sklearn.base import clone
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, InputError
from .catboost_model import regularized_catboost
from .classification import choose_threshold
from .classification_quality_study import INNER_SPLITS, group_folds, load_labeled, summarize
from .features import ADDITIONAL_FEATURES, CORE_6_FEATURES, FEATURE_COLUMNS, mask_features
from .validation import N_SPLITS, RANDOM_STATE


CORE = CORE_6_FEATURES
MORE = ADDITIONAL_FEATURES
FEATURE_SETS = {
    "all_33": FEATURE_COLUMNS, "core_2": CORE[:2], "core_6": CORE,
    "core_10": CORE + MORE[:4], "core_12": CORE + MORE,
}


def top_n_summary(y, scores, count=200):
    """Описательная проверка покрытия, разрешение равенств по порядку строк."""
    count = min(count, len(y))
    selected = np.argsort(-scores, kind="stable")[:count]
    true_positives = int(np.sum(y[selected] == 1))
    return {
        "selected": count,
        "fraction_of_rows": count / len(y),
        "true_positives": true_positives,
        "false_positives": count - true_positives,
        "precision": true_positives / count,
        "recall": true_positives / int(np.sum(y == 1)),
        "scores_equal_to_boundary": int(np.count_nonzero(scores == scores[selected[-1]])),
    }


def run_study(path=DEFAULT_BOOK):
    data, source_hash = load_labeled(path)
    outer = group_folds(data, np.arange(len(data.y)), N_SPLITS)
    inner = tuple(group_folds(data, fit, INNER_SPLITS) for fit, _ in outer)
    results = {}
    with threadpool_limits(limits=1):
        for name, selected_features in FEATURE_SETS.items():
            excluded = tuple(feature for feature in FEATURE_COLUMNS if feature not in selected_features)
            X = mask_features(data.X, excluded)
            scores = np.full(len(data.y), np.nan)
            alerts = {rule: np.zeros(len(data.y), dtype=bool) for rule in ("precision", "f1")}
            fold_details = []
            for (fit, valid), inner_folds in zip(outer, inner, strict=True):
                inner_scores = np.full(len(data.y), np.nan)
                for inner_fit, inner_valid in inner_folds:
                    model = clone(regularized_catboost()).fit(X[inner_fit], data.y[inner_fit])
                    inner_scores[inner_valid] = model.predict_proba(X[inner_valid])[:, 1]
                choice, feasible = choose_threshold(data.y[fit], inner_scores[fit], objective="precision")
                balanced_choice, _ = choose_threshold(data.y[fit], inner_scores[fit], objective="defense")
                model = clone(regularized_catboost()).fit(X[fit], data.y[fit])
                scores[valid] = model.predict_proba(X[valid])[:, 1]
                if feasible:
                    alerts["precision"][valid] = scores[valid] >= choice["threshold"]
                alerts["f1"][valid] = scores[valid] >= balanced_choice["threshold"]
                fold_details.append({"threshold": choice["threshold"] if feasible else None,
                                     "metrics": summarize(data.y[valid], scores[valid], alerts["precision"][valid])})
            if not np.isfinite(scores).all():
                raise InputError("Некоторые записи не получили оценку")
            results[name] = {
                "features": selected_features,
                "all": summarize(data.y, scores, alerts["precision"]),
                "balanced": summarize(data.y, scores, alerts["f1"]),
                "top_200": top_n_summary(data.y, scores),
                "fold_mean_average_precision": float(np.mean([
                    average_precision_score(data.y[valid], scores[valid]) for _, valid in outer
                ])),
                "folds": fold_details,
            }
    membership = [data.record_ids[valid].tolist() for _, valid in outer]
    return {
        "scope": "Вся книга, оценки по группам скважин. Данные и конфигурации ранее изучались.",
        "source_sha256": source_hash,
        "outer_folds_sha256": sha256(json.dumps(membership, ensure_ascii=False).encode("utf-8")).hexdigest(),
        "versions": {"numpy": np.__version__, "sklearn": sklearn.__version__, "catboost": catboost.__version__},
        "random_state": RANDOM_STATE,
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", default=DEFAULT_BOOK)
    args = parser.parse_args()
    try:
        print(json.dumps(run_study(args.file), ensure_ascii=False, indent=2, allow_nan=False))
    except (InputError, OSError, ValueError) as exc:
        parser.exit(2, f"Ошибка: {exc}\n")


if __name__ == "__main__":
    main()
