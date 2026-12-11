"""Физически-ограниченное синтетическое расширение данных строго внутри train-выборки."""

import numpy as np

from .data_research import PERFORATION_DEPTH, PH, PUMP_DEPTH, WELL_DEPTH
from .features import FEATURE_COLUMNS, NUMERIC_FEATURES, OPERATING_DAYS


NUM_COUNT = len(NUMERIC_FEATURES)
COL_INDEX = {name: i for i, name in enumerate(FEATURE_COLUMNS)}

ION_COLUMNS = ("Ca2+", "Mg2+", "Na+ K+", "Cl-", "SO42-", "HCO3-", "CO32-")
MINERALIZATION = "Общая минерализация, мг/л"
WATER_CUT = "Cредняя обводненность, %"
WATER_DENSITY = "Плотность воды, кг/м3"
WELLHEAD_PRESSURE = "Давление на устье, атм"
RESERVOIR_PRESSURE = "Давление пластовое, атм"
TEMPERATURE = "Температура пластовая, оC"
NON_NEGATIVE_COLUMNS = (
    WELL_DEPTH, PUMP_DEPTH, OPERATING_DAYS, TEMPERATURE,
    WELLHEAD_PRESSURE, RESERVOIR_PRESSURE,
    "Cредний дебит по жидкости, м3", WATER_CUT, WATER_DENSITY,
    *ION_COLUMNS, MINERALIZATION,
    "Cреднее значение КВЧ, мг/л", "CО2, мг/л", "H2S, мг/л",
    "CO2, % мол,", "H2S, % мол.", "Газовый фактор м3/т", PERFORATION_DEPTH,
)


def _finite(val):
    return val is not None and not (isinstance(val, float) and np.isnan(val))


def project_physical_invariants(row, *, max_operating_days=None):
    """Спроецировать числовые признаки синтетической строки в физически допустимую область."""
    r = row.copy()

    # 1. Неотрицательность физических величин
    for name in NON_NEGATIVE_COLUMNS:
        idx = COL_INDEX[name]
        if _finite(r[idx]):
            r[idx] = max(0.0, float(r[idx]))

    # 2. Жёсткие физические диапазоны среды
    wc_i = COL_INDEX[WATER_CUT]
    if _finite(r[wc_i]):
        r[wc_i] = float(np.clip(r[wc_i], 0.0, 100.0))

    ph_i = COL_INDEX[PH]
    if _finite(r[ph_i]):
        r[ph_i] = float(np.clip(r[ph_i], 4.0, 10.0))

    dens_i = COL_INDEX[WATER_DENSITY]
    if _finite(r[dens_i]):
        r[dens_i] = float(np.clip(r[dens_i], 1000.0, 1250.0))

    temp_i = COL_INDEX[TEMPERATURE]
    if _finite(r[temp_i]):
        r[temp_i] = float(np.clip(r[temp_i], 5.0, 150.0))

    # 3. Геометрические инварианты скважины (насос и перфорация не глубже ствола)
    wd_i = COL_INDEX[WELL_DEPTH]
    pd_i = COL_INDEX[PUMP_DEPTH]
    pf_i = COL_INDEX[PERFORATION_DEPTH]
    if _finite(r[wd_i]):
        r[wd_i] = max(50.0, float(r[wd_i]))
        if _finite(r[pd_i]):
            r[pd_i] = float(np.clip(r[pd_i], 10.0, r[wd_i]))
        if _finite(r[pf_i]):
            r[pf_i] = float(np.clip(r[pf_i], 10.0, r[wd_i]))

    # 4. Перепад давления: устьевое давление строго ниже пластового
    wh_i = COL_INDEX[WELLHEAD_PRESSURE]
    rp_i = COL_INDEX[RESERVOIR_PRESSURE]
    if _finite(r[wh_i]) and _finite(r[rp_i]):
        if r[rp_i] < 1.0:
            r[rp_i] = 1.0
        if r[wh_i] >= r[rp_i]:
            r[wh_i] = max(0.0, r[rp_i] * 0.85)

    # 5. Ионный баланс: общая минерализация не меньше суммы основных ионов
    min_i = COL_INDEX[MINERALIZATION]
    if _finite(r[min_i]):
        ion_sum = sum(float(r[COL_INDEX[c]]) for c in ION_COLUMNS if _finite(r[COL_INDEX[c]]))
        if r[min_i] < ion_sum:
            r[min_i] = ion_sum

    # 6. Временная граница: синтетика не выходит за границу наработки train
    op_i = COL_INDEX[OPERATING_DAYS]
    if max_operating_days is not None and _finite(r[op_i]):
        r[op_i] = min(float(r[op_i]), float(max_operating_days))

    return r


def check_physical_invariants(X, *, max_operating_days=None):
    """Проверить матрицу признаков на физическую допустимость; вернуть список нарушений."""
    violations = []
    X = np.asarray(X, dtype=object)
    for row_idx in range(len(X)):
        r = X[row_idx]
        for name in NON_NEGATIVE_COLUMNS:
            v = r[COL_INDEX[name]]
            if _finite(v) and float(v) < 0:
                violations.append(f"row {row_idx}: {name}={v} < 0")
        wc = r[COL_INDEX[WATER_CUT]]
        if _finite(wc) and not (0.0 <= float(wc) <= 100.0):
            violations.append(f"row {row_idx}: water_cut={wc} outside [0, 100]")
        ph = r[COL_INDEX[PH]]
        if _finite(ph) and not (4.0 <= float(ph) <= 10.0):
            violations.append(f"row {row_idx}: pH={ph} outside [4, 10]")
        dens = r[COL_INDEX[WATER_DENSITY]]
        if _finite(dens) and not (1000.0 <= float(dens) <= 1250.0):
            violations.append(f"row {row_idx}: density={dens} outside [1000, 1250]")
        wd = r[COL_INDEX[WELL_DEPTH]]
        pd = r[COL_INDEX[PUMP_DEPTH]]
        pf = r[COL_INDEX[PERFORATION_DEPTH]]
        if _finite(wd) and _finite(pd) and float(pd) > float(wd) + 1e-6:
            violations.append(f"row {row_idx}: pump_depth={pd} > well_depth={wd}")
        if _finite(wd) and _finite(pf) and float(pf) > float(wd) + 1e-6:
            violations.append(f"row {row_idx}: perf_depth={pf} > well_depth={wd}")
        wh = r[COL_INDEX[WELLHEAD_PRESSURE]]
        rp = r[COL_INDEX[RESERVOIR_PRESSURE]]
        if _finite(wh) and _finite(rp) and float(wh) >= float(rp) + 1e-6:
            violations.append(f"row {row_idx}: wellhead_p={wh} >= reservoir_p={rp}")
        min_v = r[COL_INDEX[MINERALIZATION]]
        if _finite(min_v):
            ion_sum = sum(float(r[COL_INDEX[c]]) for c in ION_COLUMNS if _finite(r[COL_INDEX[c]]))
            if float(min_v) + 1e-4 < ion_sum:
                violations.append(f"row {row_idx}: mineralization={min_v} < ion_sum={ion_sum:.2f}")
        op = r[COL_INDEX[OPERATING_DAYS]]
        if max_operating_days is not None and _finite(op) and float(op) > float(max_operating_days) + 1e-6:
            violations.append(f"row {row_idx}: operating_days={op} > max_train={max_operating_days}")
    return violations


def _numeric_float_matrix(X):
    out = np.full((len(X), NUM_COUNT), np.nan, dtype=float)
    for i in range(len(X)):
        for j in range(NUM_COUNT):
            v = X[i, j]
            if _finite(v):
                out[i, j] = float(v)
    return out


def _train_scales(num_mat):
    scales = np.zeros(NUM_COUNT, dtype=float)
    lows = np.full(NUM_COUNT, np.nan, dtype=float)
    highs = np.full(NUM_COUNT, np.nan, dtype=float)
    for j in range(NUM_COUNT):
        col = num_mat[:, j]
        valid = col[np.isfinite(col)]
        if len(valid) >= 2:
            q25, q75 = np.percentile(valid, [25, 75])
            iqr = float(q75 - q25)
            ptp = float(np.max(valid) - np.min(valid))
            scales[j] = iqr if iqr > 0 else ptp
            lows[j] = float(np.min(valid))
            highs[j] = float(np.max(valid))
        elif len(valid) == 1:
            scales[j] = 0.0
            lows[j] = highs[j] = float(valid[0])
    return scales, lows, highs


def augment_train_physics(
    X_train,
    y_train,
    *,
    groups_train=None,
    multiplier=6,
    max_total_rows=None,
    jitter_scale=0.07,
    k_neighbors=3,
    max_operating_days=None,
    random_state=42,
):
    """Сгенерировать физически корректную синтетику СТРОГО внутри переданного train-набора.

    Метод: локальная внутриклассовая интерполяция по ближайшим соседям (SMOTE-NC по физическим
    координатам) + калиброванный шум от train-IQR + жёсткая проекция на физические инварианты.
    Категориальные поля наследуются целиком от родительской опорной скважины.
    Если задан max_total_rows, добавляется не более (max_total_rows - len(X_train)) строк
    с сохранением пропорции классов train.
    """
    X_train = np.asarray(X_train, dtype=object)
    y_train = np.asarray(y_train, dtype=int)
    budget = None
    if max_total_rows is not None:
        budget = max(0, int(max_total_rows) - len(X_train))
    if multiplier <= 0 or len(X_train) == 0 or (budget is not None and budget == 0):
        if groups_train is None:
            return X_train.copy(), y_train.copy()
        return X_train.copy(), y_train.copy(), np.asarray(groups_train, dtype=object).copy()

    effective_multiplier = multiplier
    if budget is not None:
        needed_mult = max(1, (budget + len(X_train) - 1) // len(X_train))
        effective_multiplier = min(multiplier, needed_mult)

    rng = np.random.default_rng(random_state)
    num_mat = _numeric_float_matrix(X_train)
    scales, lows, highs = _train_scales(num_mat)
    safe_scales = np.where(scales > 0, scales, 1.0)

    # Автоматическая верхняя граница наработки строго по train (если явно не передана)
    if max_operating_days is None:
        op_col = num_mat[:, COL_INDEX[OPERATING_DAYS]]
        valid_op = op_col[np.isfinite(op_col)]
        if len(valid_op):
            max_operating_days = float(np.max(valid_op))

    synth_rows = []
    synth_y = []
    synth_groups = []
    groups_arr = np.asarray(groups_train, dtype=object) if groups_train is not None else None

    for cls in sorted(set(y_train.tolist())):
        cls_indices = np.flatnonzero(y_train == cls)
        if len(cls_indices) == 0:
            continue
        cls_num = num_mat[cls_indices]
        k = min(k_neighbors, max(1, len(cls_indices) - 1))

        # Матрица попарных расстояний внутри класса (только по общим заполненным числовым признакам)
        neighbors_map = {}
        for pos, idx in enumerate(cls_indices):
            if len(cls_indices) == 1:
                neighbors_map[pos] = [pos]
                continue
            dists = []
            a = cls_num[pos]
            for other_pos in range(len(cls_indices)):
                if other_pos == pos:
                    continue
                b = cls_num[other_pos]
                shared = np.isfinite(a) & np.isfinite(b)
                if np.any(shared):
                    d = float(np.mean(np.minimum(2.0, np.abs(a[shared] - b[shared]) / safe_scales[shared])))
                else:
                    d = 2.0
                dists.append((d, other_pos))
            dists.sort(key=lambda item: item[0])
            neighbors_map[pos] = [other_pos for _, other_pos in dists[:k]]

        for pos, anchor_idx in enumerate(cls_indices):
            nbrs = neighbors_map[pos]
            anchor_row = X_train[anchor_idx]
            a_num = num_mat[anchor_idx]

            for _ in range(effective_multiplier):
                nbr_pos = nbrs[int(rng.integers(0, len(nbrs)))]
                nbr_idx = cls_indices[nbr_pos]
                b_num = num_mat[nbr_idx]

                # Осторожная интерполяция ближе к опорной скважине (Beta(1.5, 3.0) -> медиана ~0.30)
                alpha = float(rng.beta(1.5, 3.0)) * 0.65
                new_row = anchor_row.copy()

                for j in range(NUM_COUNT):
                    if not np.isfinite(a_num[j]):
                        new_row[j] = np.nan
                        continue
                    base_val = a_num[j]
                    if np.isfinite(b_num[j]) and nbr_idx != anchor_idx:
                        base_val = (1.0 - alpha) * a_num[j] + alpha * b_num[j]
                    if scales[j] > 0:
                        noise = float(rng.normal(0.0, jitter_scale * scales[j]))
                        val = base_val + noise
                        # Не уходим слишком далеко за наблюдаемый диапазон train (±15% размаха)
                        span = max(scales[j], (highs[j] - lows[j]) if np.isfinite(lows[j]) else 0.0)
                        if np.isfinite(lows[j]) and np.isfinite(highs[j]):
                            val = float(np.clip(val, lows[j] - 0.15 * span, highs[j] + 0.15 * span))
                        new_row[j] = val
                    else:
                        new_row[j] = base_val

                new_row = project_physical_invariants(new_row, max_operating_days=max_operating_days)
                synth_rows.append(new_row)
                synth_y.append(int(cls))
                if groups_arr is not None:
                    synth_groups.append(groups_arr[anchor_idx])

    if budget is not None and len(synth_rows) > budget:
        synth_y_arr = np.asarray(synth_y, dtype=int)
        chosen_pos = []
        classes = sorted(set(synth_y_arr.tolist()))
        quotas = {}
        remainders = []
        for cls in classes:
            cls_pool = np.flatnonzero(synth_y_arr == cls)
            exact = budget * len(cls_pool) / len(synth_y_arr)
            q = min(len(cls_pool), int(exact))
            quotas[cls] = q
            remainders.append((exact - q, len(cls_pool), cls))
        rem = budget - sum(quotas.values())
        for _, _, cls in sorted(remainders, key=lambda x: (-x[0], -x[1], x[2])):
            if rem <= 0:
                break
            cls_pool_len = int(np.sum(synth_y_arr == cls))
            if quotas[cls] < cls_pool_len:
                quotas[cls] += 1
                rem -= 1
        for cls in classes:
            cls_pool = np.flatnonzero(synth_y_arr == cls)
            pick = rng.choice(cls_pool, size=quotas[cls], replace=False)
            chosen_pos.extend(int(i) for i in np.sort(pick))
        synth_rows = [synth_rows[i] for i in chosen_pos]
        synth_y = [synth_y[i] for i in chosen_pos]
        if groups_arr is not None:
            synth_groups = [synth_groups[i] for i in chosen_pos]

    X_aug = np.vstack([X_train, np.asarray(synth_rows, dtype=object)]) if synth_rows else X_train.copy()
    y_aug = np.concatenate([y_train, np.asarray(synth_y, dtype=int)]) if synth_y else y_train.copy()
    if groups_arr is not None:
        g_aug = np.concatenate([groups_arr, np.asarray(synth_groups, dtype=object)]) if synth_groups else groups_arr.copy()
        return X_aug, y_aug, g_aug
    return X_aug, y_aug
