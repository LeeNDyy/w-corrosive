"""Проверка отбора строк и признаков на всей размеченной книге T04."""

import argparse
from hashlib import sha256
import json

import numpy as np
import sklearn
from sklearn.base import clone
from sklearn.metrics import average_precision_score, confusion_matrix
from sklearn.model_selection import StratifiedGroupKFold
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, TARGET, WELL, InputError, blank, file_hash, read_book
from .classification import candidates, choose_threshold
from .data_research import PERFORATION_DEPTH, PUMP_DEPTH, RECORD_ID, WELL_DEPTH
from .features import FEATURE_COLUMNS, OPERATING_DAYS, feature_matrix, mask_features
from .validation import (
    N_SPLITS, RANDOM_STATE, Partition, identifier_column, require_separation, validate_folds, well_groups,
)

INNER_SPLITS = 3
DEFERRED_FEATURES = (OPERATING_DAYS, "Температура пластовая, оC", "Пласт")
QUALITY_FIELDS = (WELL_DEPTH, PUMP_DEPTH, PERFORATION_DEPTH, "CО2, мг/л", "Cредняя обводненность, %")


def load_labeled(path):
    source_hash = file_hash(path)
    headers, rows, _ = read_book(path, required={RECORD_ID, WELL, TARGET, *FEATURE_COLUMNS})
    if source_hash != file_hash(path):
        raise InputError("Книга изменилась во время чтения. Повторите запуск.")
    index = {name: position for position, name in enumerate(headers)}
    record_ids = identifier_column(rows, index, RECORD_ID)
    groups = well_groups(rows, index)
    if len(set(record_ids)) != len(record_ids):
        raise InputError(f"В столбце «{RECORD_ID}» есть повторяющиеся коды записей")
    labeled = [i for i, row in enumerate(rows) if not blank(row[index[TARGET]])]
    labeled_rows = [rows[i] for i in labeled]
    y = np.asarray([row[index[TARGET]] for row in labeled_rows], dtype=int)
    return Partition(feature_matrix(headers, labeled_rows), y, groups[labeled], record_ids[labeled]), source_hash


def quality_masks(X):
    quality_X = X[:, [FEATURE_COLUMNS.index(field) for field in QUALITY_FIELDS]].astype(float)
    well, pump, perforation = quality_X[:, :3].T
    depth_flag = (pump > well) | (perforation > well)
    missing_key_value = ~np.isfinite(quality_X).all(axis=1)
    return depth_flag, missing_key_value


def group_folds(data, rows, n_splits):
    y, groups = data.y[rows], data.groups[rows]
    splitter = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=RANDOM_STATE)
    folds = validate_folds(y, groups, splitter.split(rows, y, groups), classification=True, purpose="Оценка T04")
    return tuple((rows[fit], rows[valid]) for fit, valid in folds)


def summarize(y, scores, predicted):
    tn, fp, fn, tp = (int(value) for value in confusion_matrix(y, predicted, labels=[0, 1]).ravel())
    return {
        "rows": len(y), "positives": tp + fn,
        "average_precision": float(average_precision_score(y, scores)) if (tp + fn) and (tn + fp) else None,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
        "false_alerts_per_100_rows": 100 * fp / len(y) if len(y) else None,
        "confusion_matrix": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
    }


def evaluate(data, model, eligible_fit, outer_folds, inner_folds, good_quality):
    """Фильтр ограничивает fit; каждая исходная строка получает прогноз."""
    scores = np.full(len(data.y), np.nan)
    predictions = np.zeros(len(data.y), dtype=bool)
    fold_results = []

    def score(fit, valid):
        fit = fit[eligible_fit[fit]]
        require_separation(data.y[fit], data.y[valid], data.groups[fit], data.groups[valid], True, "T04 после фильтра")
        fitted = clone(model).fit(data.X[fit], data.y[fit])
        return fitted.predict_proba(data.X[valid])[:, 1]

    for (fit, valid), inner in zip(outer_folds, inner_folds, strict=True):
        inner_scores = np.full(len(data.y), np.nan)
        for inner_fit, inner_valid in inner:
            inner_scores[inner_valid] = score(inner_fit, inner_valid)
        selected, _ = choose_threshold(data.y[fit], inner_scores[fit], objective="defense")
        threshold = selected["threshold"]
        scores[valid] = score(fit, valid)
        predictions[valid] = scores[valid] >= threshold
        fold_results.append({
            "fit_rows": int(eligible_fit[fit].sum()),
            "threshold": threshold,
            **summarize(data.y[valid], scores[valid], predictions[valid]),
        })
    if not np.isfinite(scores).all():
        raise InputError("Разбиение не покрыло всю выборку конечными оценками")
    segments = {"complete_consistent": good_quality, "flagged": ~good_quality}
    return {
        "all": summarize(data.y, scores, predictions),
        "segments": {
            name: summarize(data.y[mask], scores[mask], predictions[mask])
            for name, mask in segments.items()
        },
        "folds": fold_results,
    }


def run_study(path=DEFAULT_BOOK):
    data, source_hash = load_labeled(path)
    depth_flag, missing = quality_masks(data.X)
    good_quality = ~(depth_flag | missing)
    all_rows = np.ones(len(data.y), dtype=bool)
    masked = Partition(mask_features(data.X, DEFERRED_FEATURES), data.y, data.groups, data.record_ids)
    variants = {
        "baseline": (data, all_rows),
        "train_without_depth_conflicts": (data, ~depth_flag),
        "train_complete_consistent": (data, good_quality),
        "without_nno_temperature_reservoir": (masked, all_rows),
    }
    outer = group_folds(data, np.arange(len(data.y)), N_SPLITS)
    inner = tuple(group_folds(data, fit, INNER_SPLITS) for fit, _ in outer)
    model = candidates()["hist_gradient_boosting_small_leaves"]
    with threadpool_limits(limits=1):
        results = {
            name: evaluate(partition, model, eligible, outer, inner, good_quality)
            for name, (partition, eligible) in variants.items()
        }
    membership = [data.record_ids[valid].tolist() for _, valid in outer]
    return {
        "protocol": "t04-final-book-grouped-v1",
        "scope": "Внутренняя оценка на всей размеченной книге. Варианты проверены на одинаковых строках.",
        "source_sha256": source_hash,
        "outer_folds_sha256": sha256(json.dumps(membership, ensure_ascii=False).encode("utf-8")).hexdigest(),
        "random_state": RANDOM_STATE, "numpy_version": np.__version__, "sklearn_version": sklearn.__version__,
        "well_groups": len(set(data.groups)), "outer_folds": N_SPLITS, "inner_folds": INNER_SPLITS,
        "quality": {
            "required_fields": QUALITY_FIELDS, "depth_conflict": int(depth_flag.sum()),
            "missing_key_value": int(missing.sum()), "rows_flagged": int((~good_quality).sum()),
            "positives_flagged": int(data.y[~good_quality].sum()),
        },
        "deferred_features": DEFERRED_FEATURES,
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", default=DEFAULT_BOOK)
    args = parser.parse_args()
    try:
        result = run_study(args.file)
    except (InputError, OSError, ValueError) as exc:
        parser.exit(2, f"Ошибка: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
