"""Проверка отбора признаков, CatBoost, калибровки и голосования на T04."""

import argparse
from collections import Counter
from hashlib import sha256
import json

import numpy as np
import sklearn
from scipy.special import logit
from sklearn.base import clone
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, InputError
from .catboost_model import regularized_catboost
from .classification import candidates, choose_threshold
from .classification_quality_study import INNER_SPLITS, group_folds, load_labeled, summarize
from .features import FEATURE_COLUMNS, OPERATING_DAYS, mask_features
from .validation import N_SPLITS, RANDOM_STATE


TOP_FEATURES = 12
VOTERS = ("catboost_depth4", "random_forest", "logistic")
MODEL_NAMES = ("hgb", "hgb_top12", "hgb_without_nno", *VOTERS)
RESULT_NAMES = (*MODEL_NAMES, "calibrated_hgb", "mean_vote", "unanimous_vote", "tree_mean")


def select_features(data, fit, model):
    selection_fit, selection_valid = group_folds(data, fit, INNER_SPLITS)[0]
    fitted = clone(model).fit(data.X[selection_fit], data.y[selection_fit])
    importance = permutation_importance(
        fitted, data.X[selection_valid], data.y[selection_valid],
        scoring="average_precision", n_repeats=2, random_state=RANDOM_STATE, n_jobs=1,
    )
    ranks = np.argsort(-importance.importances_mean, kind="stable")[:TOP_FEATURES]
    return tuple(FEATURE_COLUMNS[i] for i in ranks)


def fit_scores(data, fit, valid, models):
    scores = {}
    selected = select_features(data, fit, models["hgb"])
    omitted = tuple(name for name in FEATURE_COLUMNS if name not in selected)
    for name, model in models.items():
        X_fit, X_valid = data.X[fit], data.X[valid]
        if name == "hgb_top12":
            X_fit, X_valid = mask_features(X_fit, omitted), mask_features(X_valid, omitted)
        if name == "hgb_without_nno":
            X_fit, X_valid = mask_features(X_fit, (OPERATING_DAYS,)), mask_features(X_valid, (OPERATING_DAYS,))
        fitted = clone(model).fit(X_fit, data.y[fit])
        scores[name] = fitted.predict_proba(X_valid)[:, 1]
    return scores, selected


def calibrated_scores(y, oof, evaluation):
    """Сигмоида обучается по внеобучающим оценкам из обучающей части."""
    inner_x = logit(np.clip(oof, 1e-6, 1 - 1e-6)).reshape(-1, 1)
    valid_x = logit(np.clip(evaluation, 1e-6, 1 - 1e-6)).reshape(-1, 1)
    model = LogisticRegression(solver="lbfgs").fit(inner_x, y)
    return model.predict_proba(inner_x)[:, 1], model.predict_proba(valid_x)[:, 1]


def with_ensembles(y, oof, evaluation):
    inner_votes = []
    valid_votes = []
    for name in VOTERS:
        inner, valid = calibrated_scores(y, oof[name], evaluation[name])
        inner_votes.append(inner)
        valid_votes.append(valid)
    inner_hgb, valid_hgb = calibrated_scores(y, oof["hgb"], evaluation["hgb"])

    def combine(scores, votes, hgb):
        return {
            **scores,
            "calibrated_hgb": hgb,
            "mean_vote": np.mean(votes, axis=0),
            "unanimous_vote": np.min(votes, axis=0),
            "tree_mean": (scores["hgb"] + scores["hgb_top12"] + scores["catboost_depth4"]) / 3,
        }

    return combine(oof, inner_votes, inner_hgb), combine(evaluation, valid_votes, valid_hgb)


def select_alert_thresholds(y, scores):
    f1_choice, _ = choose_threshold(y, scores, objective="defense")
    precision_choice, feasible = choose_threshold(y, scores, objective="precision")
    return {
        "f1": f1_choice["threshold"],
        "precision95": precision_choice["threshold"] if feasible else None,
    }


def evaluate(data, models, outer):
    scores = {name: np.full(len(data.y), np.nan) for name in RESULT_NAMES}
    alerts = {
        name: {rule: np.zeros(len(data.y), dtype=bool) for rule in ("f1", "precision95")}
        for name in RESULT_NAMES
    }
    fold_results = []
    selected_features = Counter()
    for fit, valid in outer:
        oof = {name: np.full(len(data.y), np.nan) for name in MODEL_NAMES}
        for inner_fit, inner_valid in group_folds(data, fit, INNER_SPLITS):
            inner_scores, _ = fit_scores(data, inner_fit, inner_valid, models)
            for name in MODEL_NAMES:
                oof[name][inner_valid] = inner_scores[name]
        oof = {name: values[fit] for name, values in oof.items()}
        evaluation, selected = fit_scores(data, fit, valid, models)
        selected_features.update(selected)
        inner_all, valid_all = with_ensembles(data.y[fit], oof, evaluation)
        fold = {"top_features": selected, "models": {}}
        for name in RESULT_NAMES:
            thresholds = select_alert_thresholds(data.y[fit], inner_all[name])
            scores[name][valid] = valid_all[name]
            for rule, threshold in thresholds.items():
                if threshold is not None:
                    alerts[name][rule][valid] = valid_all[name] >= threshold
            fold["models"][name] = {
                "thresholds": thresholds,
                "f1": summarize(data.y[valid], valid_all[name], alerts[name]["f1"][valid]),
                "precision95": summarize(data.y[valid], valid_all[name], alerts[name]["precision95"][valid]),
            }
        fold_results.append(fold)
    if any(not np.isfinite(values).all() for values in scores.values()):
        raise InputError("Не все строки получили конечные оценки")
    results = {
        name: {
            **{rule: summarize(data.y, scores[name], predicted) for rule, predicted in alerts[name].items()},
            "precision95_feasible_folds": sum(
                fold["models"][name]["thresholds"]["precision95"] is not None for fold in fold_results
            ),
        }
        for name in RESULT_NAMES
    }
    calibration = {
        name: {
            "brier": float(brier_score_loss(data.y, scores[name])),
            "log_loss": float(log_loss(data.y, scores[name])),
        }
        for name in ("hgb", "calibrated_hgb")
    }
    return results, calibration, selected_features, fold_results


def run_study(path=DEFAULT_BOOK):
    import catboost

    data, source_hash = load_labeled(path)
    base = candidates()
    hgb = base["hist_gradient_boosting_small_leaves"]
    models = {
        "hgb": hgb, "hgb_top12": hgb, "hgb_without_nno": hgb,
        "catboost_depth4": regularized_catboost(),
        "random_forest": base["random_forest"],
        "logistic": base["logistic"],
    }
    outer = group_folds(data, np.arange(len(data.y)), N_SPLITS)
    with threadpool_limits(limits=1):
        results, calibration, selected, folds = evaluate(data, models, outer)
    membership = [data.record_ids[valid].tolist() for _, valid in outer]
    return {
        "protocol": "t04-final-book-grouped-v1",
        "scope": "Внутренняя оценка на всей размеченной книге. Записи и метки сохранены.",
        "source_sha256": source_hash,
        "outer_folds_sha256": sha256(json.dumps(membership, ensure_ascii=False).encode("utf-8")).hexdigest(),
        "versions": {"numpy": np.__version__, "scikit_learn": sklearn.__version__, "catboost": catboost.__version__},
        "random_state": RANDOM_STATE,
        "results": results, "calibration_hgb": calibration, "top_feature_counts": selected, "folds": folds,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", default=DEFAULT_BOOK)
    args = parser.parse_args()
    try:
        print(json.dumps(run_study(args.file), ensure_ascii=False, indent=2, allow_nan=False))
    except ImportError as exc:
        parser.exit(2, f"Нужен CatBoost версии 1.2.10: {exc}\n")
    except (InputError, OSError, ValueError) as exc:
        parser.exit(2, f"Ошибка: {exc}\n")


if __name__ == "__main__":
    main()
