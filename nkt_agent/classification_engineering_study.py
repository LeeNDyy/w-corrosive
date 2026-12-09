"""Проверка 34-го признака и инженерных блоков на отложенных скважинах."""

import argparse
from hashlib import sha256
import json

from catboost import CatBoostClassifier
import numpy as np
from openpyxl.utils import get_column_letter
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, TARGET, InputError, blank, file_hash, read_book
from .catboost_model import native_values, regularized_catboost
from .classification import choose_threshold
from .classification_quality_study import INNER_SPLITS, group_folds, load_labeled, summarize
from .data_research import RECORD_ID
from .features import FEATURE_COLUMNS, NUMERIC_FEATURES, SHORT_FEATURE_SETS, mask_features
from .validation import N_SPLITS, RANDOM_STATE


STEEL = "марка стали"
IRON = "Feобщ"
CORE = SHORT_FEATURE_SETS["core12"]
SALTS = ("Ca2+", "Mg2+", "Na+ K+", "Cl-", "SO42-", "HCO3-", "CO32-", "Общая минерализация, мг/л")
WATER_AND_GAS = ("Плотность воды, кг/м3", "рН воды, ед", "CО2, мг/л", "CO2, % мол,", "H2S, мг/л", "H2S, % мол.")
SITES = ("Пласт", "Температура пластовая, оC")
PUMP = ("Тип насоса", "Режим работы ЭЦН")
PERMUTATION_BLOCKS = {"соли": SALTS, "химия воды и газа": SALTS + WATER_AND_GAS, "пласт и температура": SITES,
                      "насос": PUMP}
FEATURE_SETS = {
    "core_12": CORE,
    "core_12_with_chemistry": tuple(dict.fromkeys(CORE + SALTS + WATER_AND_GAS)),
    "all_33": FEATURE_COLUMNS,
    "all_34_steel": FEATURE_COLUMNS + (STEEL,),
    "all_34_iron_diagnostic": FEATURE_COLUMNS + (IRON,),
    "all_33_without_reservoir_and_pump_type": tuple(
        name for name in FEATURE_COLUMNS if name not in ("Пласт", "Тип насоса")
    ),
}


def extra_columns(path, data, source_hash):
    headers, rows, _ = read_book(path, required={RECORD_ID, TARGET, STEEL, IRON})
    rows = [row for row in rows if not blank(row[headers.index(TARGET)])]
    if source_hash != file_hash(path) or [row[headers.index(RECORD_ID)] for row in rows] != data.record_ids.tolist():
        raise InputError("Строки исследования не совпадают с исходной выборкой")
    steel = [row[headers.index(STEEL)] for row in rows]
    iron = [row[headers.index(IRON)] for row in rows]
    extra = {STEEL: [str(x) if not blank(x) else "__MISSING__" for x in steel],
             IRON: [float(x) if not blank(x) else np.nan for x in iron]}
    return headers, rows, extra


def fit_model(X, y, categorical):
    model = CatBoostClassifier(
        **regularized_catboost().get_params(), verbose=False, thread_count=1,
        random_seed=RANDOM_STATE, allow_writing_files=False, cat_features=categorical,
    )
    return model.fit(X, y)


def permutation_deltas(model, X, y, scores, names, fold):
    """Расчёт изменения AP при перестановке без подгонки на проверочных строках."""
    rng = np.random.default_rng(RANDOM_STATE + fold)
    orders = [rng.permutation(len(X)) for _ in range(5)]
    base = average_precision_score(y, scores)
    feature_groups = {name: (name,) for name in names} | PERMUTATION_BLOCKS
    result = {}
    for label, group in feature_groups.items():
        columns = [names.index(name) for name in group]
        shuffled = X.copy()
        deltas = []
        for order in orders:
            shuffled[:, columns] = X[order][:, columns]
            shuffled_scores = model.predict_proba(shuffled, thread_count=1)[:, 1]
            deltas.append(base - average_precision_score(y, shuffled_scores))
        result[label] = float(np.mean(deltas))
    return result


def run_study(path=DEFAULT_BOOK):
    data, source_hash = load_labeled(path)
    headers, rows, extra = extra_columns(path, data, source_hash)
    outer = group_folds(data, np.arange(len(data.y)), N_SPLITS)
    inner = tuple(group_folds(data, fit, INNER_SPLITS) for fit, _ in outer)
    results = {}
    importance = {}
    with threadpool_limits(limits=1):
        for label, selected in FEATURE_SETS.items():
            X = native_values(mask_features(data.X, tuple(name for name in FEATURE_COLUMNS if name not in selected)))
            categorical = list(range(len(NUMERIC_FEATURES), len(FEATURE_COLUMNS)))
            if STEEL in selected:
                X = np.column_stack((X, extra[STEEL]))
                categorical.append(len(FEATURE_COLUMNS))
            if IRON in selected:
                X = np.column_stack((X, extra[IRON]))
            scores = np.full(len(data.y), np.nan)
            alerts = np.zeros(len(data.y), dtype=bool)
            details = []
            for fold, ((fit, valid), inner_folds) in enumerate(zip(outer, inner, strict=True)):
                inner_scores = np.full(len(data.y), np.nan)
                for inner_fit, inner_valid in inner_folds:
                    model = fit_model(X[inner_fit], data.y[inner_fit], categorical)
                    inner_scores[inner_valid] = model.predict_proba(X[inner_valid], thread_count=1)[:, 1]
                choice, _ = choose_threshold(data.y[fit], inner_scores[fit], objective="defense")
                model = fit_model(X[fit], data.y[fit], categorical)
                scores[valid] = model.predict_proba(X[valid], thread_count=1)[:, 1]
                alerts[valid] = scores[valid] >= choice["threshold"]
                details.append({"threshold": choice["threshold"], **summarize(data.y[valid], scores[valid], alerts[valid])})
                if label in ("all_33", "all_34_steel"):
                    deltas = permutation_deltas(model, X[valid], data.y[valid], scores[valid], selected, fold)
                    for name, delta in deltas.items():
                        importance.setdefault(label, {}).setdefault(name, []).append(delta)
            if not np.isfinite(scores).all():
                raise InputError("Некоторые записи не получили оценку")
            results[label] = {"features": selected, "all": summarize(data.y, scores, alerts), "folds": details}
    field_stats = {}
    for i, name in enumerate(headers):
        if name in FEATURE_COLUMNS + (STEEL, IRON):
            values = [row[i] for row in rows if not blank(row[i])]
            field_stats[name] = {"excel": get_column_letter(i + 1), "present": len(values), "distinct": len(set(values))}
    membership = [data.record_ids[valid].tolist() for _, valid in outer]
    return {
        "source_sha256": source_hash,
        "outer_folds_sha256": sha256(json.dumps(membership, ensure_ascii=False).encode("utf-8")).hexdigest(),
        "results": results, "permutation_ap_deltas": importance, "fields": field_stats,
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
