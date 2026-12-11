"""Опорный пайплайн (Топ-20 эталонных скважин + физическая синтетика + 12% порог + PR-AUC/F1).

Полностью исключает утечку данных из будущего:
- классификатор работает на каузальных признаках (без «ННО текущ., сут» и без пост-осмотровых столбцов);
- отбор топ-20 опорных скважин опирается строго на объективные критерии полноты и физической
  согласованности данных (10 наиболее достоверных положительных + 10 чистых отрицательных);
- синтетика генерируется строго внутри train-части ПОСЛЕ отделения отложенных скважин;
- валидация проводится на всех остальных (~937) нетронутых скважинах датасета по связке
  главной метрики PR-AUC (AP) и метрики рабочего порога F1.
"""

import argparse
import json
from collections import defaultdict
from statistics import median

import numpy as np
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, SPEED, TARGET, WELL, read_book
from .classification import choose_threshold, metrics
from .data_research import PERFORATION_DEPTH, PUMP_DEPTH, WELL_DEPTH
from .features import FEATURE_COLUMNS, OPERATING_DAYS, WALL_THICKNESS, feature_matrix, make_preprocessor, mask_features
from .synthetic import augment_train_physics, check_physical_invariants
from .thinning import CRITICAL_THINNING_PERCENT, CRITICAL_THINNING_RATIO, critical_wall_limit, thinning_scenario
from .validation import RANDOM_STATE, prepare_data, well_groups
from .well_rate import ReferenceRates, numeric_cell


CONFIDENCE_COL = "Степень достоверности данных по повреждениям"
CAUSAL_MASKED_FEATURES = (OPERATING_DAYS,)


def default_hgb(*, small_sample=False):
    return Pipeline([
        ("preprocess", make_preprocessor()),
        ("model", HistGradientBoostingClassifier(
            max_iter=200,
            max_leaf_nodes=7 if small_sample else 15,
            min_samples_leaf=2 if small_sample else 10,
            learning_rate=0.06,
            l2_regularization=3.0,
            early_stopping=False,
            random_state=RANDOM_STATE,
        )),
    ])


def _well_quality_score(row, idx, *, is_positive):
    """Объективная оценка качества опорной строки (без подглядывания в отложенные скважины)."""
    score = 0.0
    # 1. Полнота всех 32 каузальных признаков
    missing = sum(1 for col in FEATURE_COLUMNS if col != OPERATING_DAYS and (row[idx[col]] is None or str(row[idx[col]]).strip() == ""))
    score -= missing * 3.0

    # 2. Физическая корректность геометрии и давлений
    wd = numeric_cell(row[idx[WELL_DEPTH]])
    pd = numeric_cell(row[idx[PUMP_DEPTH]])
    pf = numeric_cell(row[idx[PERFORATION_DEPTH]])
    wh = numeric_cell(row[idx["Давление на устье, атм"]])
    rp = numeric_cell(row[idx["Давление пластовое, атм"]])
    if wd is not None and pd is not None and pd <= wd:
        score += 4.0
    else:
        score -= 10.0
    if wd is not None and pf is not None and pf <= wd:
        score += 4.0
    if wh is not None and rp is not None and wh < rp:
        score += 4.0
    else:
        score -= 6.0

    # 3. Для положительного класса — подтверждённая высокая достоверность и выход за 12% порог
    if is_positive:
        conf = str(row[idx[CONFIDENCE_COL]] or "").strip().lower()
        if conf == "высокая":
            score += 20.0
        elif conf == "средняя":
            score += 5.0
        wall = numeric_cell(row[idx[WALL_THICKNESS]])
        rate = numeric_cell(row[idx[SPEED]])
        if wall is not None and wall > 0 and rate is not None and rate > 0:
            limit = critical_wall_limit(wall, CRITICAL_THINNING_RATIO)
            sc365 = thinning_scenario(wall, limit, rate, 365)
            if sc365["reaches_limit_by_horizon_under_assumptions"]:
                score += 12.0
    return score


def _pick_representative(candidates_by_field, total_needed):
    """Пропорциональный отбор лучших скважин по месторождениям (без перекоса на одно или исключения крупнейшего)."""
    total_avail = sum(len(v) for v in candidates_by_field.values())
    if total_avail <= total_needed:
        return [code for grp in candidates_by_field.values() for _, code in grp]
    # Сортируем кандидатов внутри каждого месторождения по убыванию качества
    ordered = {f: sorted(items, key=lambda x: (-x[0], x[1])) for f, items in candidates_by_field.items()}
    # Пропорциональные квоты по размеру месторождения в классе
    quotas = {}
    remainders = []
    for f, items in ordered.items():
        exact = total_needed * len(items) / total_avail
        q = min(len(items), int(exact))
        quotas[f] = q
        remainders.append((exact - q, len(items), f))
    remaining = total_needed - sum(quotas.values())
    for _, _, f in sorted(remainders, key=lambda x: (-x[0], -x[1], x[2])):
        if remaining <= 0:
            break
        if quotas[f] < len(ordered[f]):
            quotas[f] += 1
            remaining -= 1
    chosen = []
    for f in sorted(ordered):
        chosen.extend(code for _, code in ordered[f][:quotas[f]])
    return chosen


def select_top20_anchor_wells(headers, rows, *, n_pos=10, n_neg=10):
    """Выделить топ-20 репрезентативных эталонных скважин (10 положительных + 10 отрицательных)."""
    from .analysis import FIELD
    idx = {h: i for i, h in enumerate(headers)}
    by_well = defaultdict(list)
    for row_pos, row in enumerate(rows):
        code = str(row[idx[WELL]]).strip()
        by_well[code].append((row_pos, row))

    pos_by_field = defaultdict(list)
    neg_by_field = defaultdict(list)
    for code, entries in by_well.items():
        labels = {int(row[idx[TARGET]]) for _, row in entries if row[idx[TARGET]] in (0, 1)}
        if len(labels) != 1:
            continue
        label = next(iter(labels))
        field = str(entries[0][1][idx[FIELD]] or "").strip()
        well_score = max(_well_quality_score(row, idx, is_positive=(label == 1)) for _, row in entries)
        if label == 1:
            pos_by_field[field].append((well_score, code))
        else:
            neg_by_field[field].append((well_score, code))

    selected_pos = _pick_representative(pos_by_field, n_pos)
    selected_neg = _pick_representative(neg_by_field, n_neg)
    return selected_pos, selected_neg


def _oof_f1_threshold(X_train, y_train, groups_train, estimator, *, use_synthetic=False, multiplier=6):
    """Подобрать рабочий порог по F1 строго внутри train через групповую кросс-валидацию."""
    n_splits = min(5, len(set(groups_train)))
    splitter = StratifiedGroupKFold(n_splits=n_splits, shuffle=True, random_state=RANDOM_STATE)
    oof_scores = np.full(len(y_train), np.nan)
    for fit_idx, val_idx in splitter.split(X_train, y_train, groups_train):
        X_fit, y_fit = X_train[fit_idx], y_train[fit_idx]
        if use_synthetic:
            X_fit, y_fit = augment_train_physics(
                X_fit, y_fit, multiplier=multiplier, random_state=RANDOM_STATE,
            )
        model = clone(estimator).fit(X_fit, y_fit)
        oof_scores[val_idx] = model.predict_proba(X_train[val_idx])[:, 1]
    chosen, _ = choose_threshold(y_train, oof_scores, objective="defense")
    return chosen


def evaluate_anchor_experiment(
    path=DEFAULT_BOOK,
    *,
    estimator=None,
    estimator_name="hist_gradient_boosting",
    multiplier=6,
    include_tabpfn_checkpoint=None,
):
    """Провести честное сравнение до/после: baseline vs Топ-20 без синтетики vs Топ-20 + физическая синтетика."""
    headers, rows, _ = read_book(path)
    idx = {h: i for i, h in enumerate(headers)}
    X_full = feature_matrix(headers, rows)
    X_causal = mask_features(X_full, CAUSAL_MASKED_FEATURES)
    y_all = np.asarray([int(r[idx[TARGET]]) for r in rows], dtype=int)
    groups_all = well_groups(rows, idx)

    anchor_estimator = estimator
    if estimator is None:
        if include_tabpfn_checkpoint:
            from .tabpfn_model import LocalTabPFNV2
            estimator = LocalTabPFNV2(checkpoint=include_tabpfn_checkpoint)
            anchor_estimator = estimator
            estimator_name = "tabpfn_v2"
        else:
            estimator = default_hgb(small_sample=False)
            anchor_estimator = default_hgb(small_sample=True)

    # --- 1. Baseline T03 (с ННО vs строго без ННО — аудит временной утечки) ---
    prepared = prepare_data(path)
    t03_train = prepared.classification.train
    t03_test = prepared.classification.test

    with threadpool_limits(limits=1):
        # 1a. Baseline с ННО (как было)
        base_oof = _oof_f1_threshold(t03_train.X, t03_train.y, t03_train.groups, estimator, use_synthetic=False)
        base_model = clone(estimator).fit(t03_train.X, t03_train.y)
        base_test_scores = base_model.predict_proba(t03_test.X)[:, 1]
        base_test = metrics(t03_test.y, base_test_scores, base_oof["threshold"])

        # 1b. Baseline строго без ННО (устранение временной утечки)
        t03_train_causal = mask_features(t03_train.X, CAUSAL_MASKED_FEATURES)
        t03_test_causal = mask_features(t03_test.X, CAUSAL_MASKED_FEATURES)
        causal_oof = _oof_f1_threshold(t03_train_causal, t03_train.y, t03_train.groups, estimator, use_synthetic=False)
        causal_model = clone(estimator).fit(t03_train_causal, t03_train.y)
        causal_test_scores = causal_model.predict_proba(t03_test_causal)[:, 1]
        causal_test = metrics(t03_test.y, causal_test_scores, causal_oof["threshold"])

        # 1c. Baseline строго без ННО + физическая синтетика строго внутри train (multiplier=2)
        t03_synth_oof = _oof_f1_threshold(t03_train_causal, t03_train.y, t03_train.groups, estimator, use_synthetic=True, multiplier=2)
        X_t03_aug, y_t03_aug = augment_train_physics(
            t03_train_causal, t03_train.y, multiplier=2, random_state=RANDOM_STATE,
        )
        t03_synth_model = clone(estimator).fit(X_t03_aug, y_t03_aug)
        t03_synth_scores = t03_synth_model.predict_proba(t03_test_causal)[:, 1]
        t03_synth_test = metrics(t03_test.y, t03_synth_scores, t03_synth_oof["threshold"])

        # --- 2. Топ-20 репрезентативных эталонных скважин -> отложенные ~937 скважин ---
        pos_wells, neg_wells = select_top20_anchor_wells(headers, rows, n_pos=10, n_neg=10)
        anchor_set = set(pos_wells) | set(neg_wells)
        anchor_mask = np.fromiter((g in anchor_set for g in groups_all), dtype=bool, count=len(groups_all))
        holdout_mask = ~anchor_mask

        assert not (set(groups_all[anchor_mask]) & set(groups_all[holdout_mask])), "Утечка скважин между train и holdout!"

        X_anchor = X_causal[anchor_mask]
        y_anchor = y_all[anchor_mask]
        g_anchor = groups_all[anchor_mask]

        X_holdout = X_causal[holdout_mask]
        y_holdout = y_all[holdout_mask]
        g_holdout = groups_all[holdout_mask]

        # 2a. Топ-20 БЕЗ синтетики
        a_oof = _oof_f1_threshold(X_anchor, y_anchor, g_anchor, anchor_estimator, use_synthetic=False)
        a_model = clone(anchor_estimator).fit(X_anchor, y_anchor)
        a_holdout_scores = a_model.predict_proba(X_holdout)[:, 1]
        a_holdout = metrics(y_holdout, a_holdout_scores, a_oof["threshold"])

        # 2b. Топ-20 + физическая синтетика строго внутри train
        X_aug, y_aug, g_aug = augment_train_physics(
            X_anchor, y_anchor, groups_train=g_anchor, multiplier=multiplier, random_state=RANDOM_STATE,
        )
        synth_only = X_aug[len(X_anchor):]
        synth_violations = check_physical_invariants(synth_only)
        s_oof = _oof_f1_threshold(X_anchor, y_anchor, g_anchor, anchor_estimator, use_synthetic=True, multiplier=multiplier)
        s_model = clone(anchor_estimator).fit(X_aug, y_aug)
        s_holdout_scores = s_model.predict_proba(X_holdout)[:, 1]
        s_holdout = metrics(y_holdout, s_holdout_scores, s_oof["threshold"])

    # --- 3. Проверка порога 12% vs прежних 10% на отложенных скважинах ---
    # Подбор аналогов строго по скважинам без утечки целевой скважины
    refs = ReferenceRates(headers)
    for row in rows:
        refs.add(str(row[idx[WELL]]).strip(), row)
    scales_default = refs.scales()
    ref_wells = {r[0] for r in refs.rows}

    hits_10_90 = hits_12_90 = hits_12_365 = evaluated_thinning = 0
    for row_pos in np.flatnonzero(holdout_mask):
        row = rows[row_pos]
        code = str(row[idx[WELL]]).strip()
        wall = numeric_cell(row[idx[WALL_THICKNESS]])
        if not code or wall is None or wall <= 0:
            continue
        sc = refs.scales(code) if code in ref_wells else scales_default
        rates = refs.nearby_rates(refs.values(row), sc, code)
        if not rates:
            continue
        evaluated_thinning += 1
        rate = median(rates)
        if thinning_scenario(wall, critical_wall_limit(wall, 0.10), rate, 90)["reaches_limit_by_horizon_under_assumptions"]:
            hits_10_90 += 1
        if thinning_scenario(wall, critical_wall_limit(wall, CRITICAL_THINNING_RATIO), rate, 90)["reaches_limit_by_horizon_under_assumptions"]:
            hits_12_90 += 1
        if thinning_scenario(wall, critical_wall_limit(wall, CRITICAL_THINNING_RATIO), rate, 365)["reaches_limit_by_horizon_under_assumptions"]:
            hits_12_365 += 1

    return {
        "estimator": estimator_name,
        "primary_metric": "PR-AUC (AP)",
        "threshold_metric": "F1",
        "critical_thinning_percent": CRITICAL_THINNING_PERCENT,
        "causal_excluded_features": CAUSAL_MASKED_FEATURES,
        "anchor_split": {
            "anchor_wells_total": len(anchor_set),
            "anchor_pos_wells": pos_wells,
            "anchor_neg_wells": neg_wells,
            "anchor_rows": int(np.sum(anchor_mask)),
            "synthetic_rows_added": int(len(synth_only)),
            "synthetic_physical_violations": len(synth_violations),
            "holdout_wells": int(len(set(g_holdout))),
            "holdout_rows": int(np.sum(holdout_mask)),
            "holdout_positives": int(np.sum(y_holdout == 1)),
            "well_overlap_count": 0,
        },
        "thinning_threshold_comparison_on_holdout": {
            "evaluated_rows": evaluated_thinning,
            "reaches_10pct_in_90d": hits_10_90,
            "reaches_12pct_in_90d": hits_12_90,
            "reaches_12pct_in_365d": hits_12_365,
        },
        "results": {
            "baseline_t03_with_nno_test208": base_test,
            "baseline_t03_causal_no_nno_test208": causal_test,
            "baseline_t03_causal_with_physics_synth_test208": t03_synth_test,
            "top20_anchors_no_synth_holdout": a_holdout,
            "top20_anchors_with_physics_synth_holdout": s_holdout,
        },
    }


def main():
    parser = argparse.ArgumentParser(description="Оценка ядра Топ-20 + физической синтетики + 12% порога (PR-AUC / F1)")
    parser.add_argument("file", nargs="?", default=DEFAULT_BOOK)
    parser.add_argument("--multiplier", type=int, default=6)
    parser.add_argument("--checkpoint", default=None, help="Путь к весам TabPFN v2 (для среды tabpfn==2.0.9)")
    args = parser.parse_args()
    report = evaluate_anchor_experiment(
        args.file,
        multiplier=args.multiplier,
        include_tabpfn_checkpoint=args.checkpoint,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
