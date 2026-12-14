"""Физико-химические модели коррозии НКТ (де Ваард — Миллиамс, NORSOK M-506, Ланжелье).

Все формулы вычисляются строго построчно из входных параметров одной скважины,
без обращения к целевой метке, наработке ННО или данным других скважин (нулевая утечка).
"""

import math

import numpy as np

from .features import FEATURE_COLUMNS
from .well_rate import LIQUID_RATE, WATER_CUT, numeric_cell


PHYSICS_FEATURE_NAMES = (
    'p_co2_res_bar',
    'log_v_dwm_base',
    'log_v_dwm_adj',
    'v_liq_ms',
    'log_cl_hco3',
    'lsi_caco3',
)

PHYSICS_INPUT_COLUMNS = (
    'Температура пластовая, оC',
    'Давление пластовое, атм',
    'Давление на устье, атм',
    'CO2, % мол,',
    'рН воды, ед',
    LIQUID_RATE,
    WATER_CUT,
    'Плотность воды, кг/м3',
    'Ca2+',
    'Cl-',
    'HCO3-',
    'Общая минерализация, мг/л',
    'Cреднее значение КВЧ, мг/л',
    'Диаметр НКТ',
    'Толщина стенки НКТ, мм',
)

_FEATURE_INDEX = {name: idx for idx, name in enumerate(FEATURE_COLUMNS)}


def _parse_float(value):
    num = numeric_cell(value)
    return float(num) if num is not None and math.isfinite(num) else None


def compute_row_physics(values):
    """Рассчитать физико-химические показатели коррозии для одной строки таблицы."""
    T = _parse_float(values.get('Температура пластовая, оC'))
    P_res = _parse_float(values.get('Давление пластовое, атм'))
    P_wh = _parse_float(values.get('Давление на устье, атм'))
    co2_mol = _parse_float(values.get('CO2, % мол,'))
    pH = _parse_float(values.get('рН воды, ед'))
    Q = _parse_float(values.get(LIQUID_RATE))
    wc = _parse_float(values.get(WATER_CUT))
    rho = _parse_float(values.get('Плотность воды, кг/м3'))
    ca = _parse_float(values.get('Ca2+'))
    cl = _parse_float(values.get('Cl-'))
    hco3 = _parse_float(values.get('HCO3-'))
    tds = _parse_float(values.get('Общая минерализация, мг/л'))
    diam = _parse_float(values.get('Диаметр НКТ'))
    wall = _parse_float(values.get('Толщина стенки НКТ, мм'))

    P_eff = P_res if (P_res is not None and P_res > 0) else P_wh
    p_co2_res = None
    if P_eff is not None and P_eff > 0 and co2_mol is not None and co2_mol > 0:
        p_co2_res = (P_eff * 1.01325) * (co2_mol / 100.0)

    # 1. Базовая модель де Ваарда — Миллиамса (1991), мм/год
    log_v_dwm_base = None
    v_dwm_base = None
    if T is not None and T > -200.0 and p_co2_res is not None and p_co2_res > 0:
        log_v_dwm_base = 5.8 - 1710.0 / (T + 273.15) + 0.67 * math.log10(p_co2_res)
        v_dwm_base = 10.0 ** log_v_dwm_base

    # 2. Скорректированная скорость: pH + смачивание нефтью/водой + защитная плёнка FeCO3
    log_v_dwm_adj = None
    v_dwm_adj = None
    if log_v_dwm_base is not None:
        f_ph = max(-1.2, min(0.8, 0.32 * (5.5 - pH))) if pH is not None else 0.0
        f_wc = math.log10(max(0.02, min(1.0, wc / 100.0))) if (wc is not None and wc < 40.0) else 0.0
        f_scale = max(-0.8, -0.012 * (T - 60.0)) if (T is not None and T > 60.0) else 0.0
        log_v_dwm_adj = log_v_dwm_base + f_ph + f_wc + f_scale
        v_dwm_adj = 10.0 ** log_v_dwm_adj

    # 3. Гидродинамика потока в НКТ и поправка NORSOK на касательное напряжение стенки
    v_liq_ms = None
    tau_wall_pa = None
    if Q is not None and Q >= 0 and diam is not None and diam > 10.0:
        s_mm = wall if (wall is not None and 1.0 <= wall <= 15.0) else 5.5
        d_in_m = max(0.02, (diam - 2.0 * s_mm) / 1000.0)
        area = math.pi * (d_in_m * 0.5) ** 2
        v_liq_ms = (Q / 86400.0) / area
        rho_eff = rho if (rho is not None and rho > 500.0) else 1000.0
        tau_wall_pa = 0.5 * 0.0055 * rho_eff * (v_liq_ms ** 2)

    v_norsok = None
    if v_dwm_adj is not None and tau_wall_pa is not None and p_co2_res is not None and p_co2_res > 0:
        exp_s = 0.146 + 0.0324 * math.log10(p_co2_res)
        v_norsok = v_dwm_adj * ((max(0.05, tau_wall_pa) / 19.0) ** exp_s)

    # 4. Индекс питтинга Cl- / HCO3-
    log_cl_hco3 = None
    if cl is not None and hco3 is not None:
        log_cl_hco3 = math.log10(max(1.0, cl) / (max(0.0, hco3) + 1.0))

    # 5. Индекс насыщения Ланжелье (LSI для CaCO3)
    lsi_caco3 = None
    if (
        pH is not None
        and T is not None
        and T > -200.0
        and tds is not None
        and tds > 0
        and ca is not None
        and ca > 0
        and hco3 is not None
        and hco3 > 0
    ):
        a_tds = (math.log10(max(10.0, tds)) - 1.0) / 10.0
        b_temp = -13.12 * math.log10(T + 273.15) + 34.55
        c_ca = math.log10(max(1.0, ca * 2.5)) - 0.4
        d_alk = math.log10(max(1.0, hco3 * 0.82))
        lsi_caco3 = pH - ((9.3 + a_tds + b_temp) - (c_ca + d_alk))

    return {
        'p_co2_res_bar': p_co2_res,
        'log_v_dwm_base': log_v_dwm_base,
        'v_dwm_base': v_dwm_base,
        'log_v_dwm_adj': log_v_dwm_adj,
        'v_dwm_adj': v_dwm_adj,
        'v_liq_ms': v_liq_ms,
        'tau_wall_pa': tau_wall_pa,
        'v_norsok': v_norsok,
        'log_cl_hco3': log_cl_hco3,
        'lsi_caco3': lsi_caco3,
    }


def physical_rate_band(values):
    """Вернуть (rates_tuple, details_dict) для сценария утонения стенки НКТ.

    Учитывает:
    - рабочее давление по колонне НКТ P_tubing = 0.5 * (P_res + P_wh);
    - углекислотную коррозию де Ваарда — Миллиамса (1991) с точным равновесным pH_CO2
      (без двойного учёта кислотности), поправкой на смачивание и защитную плёнку FeCO3;
    - базовый фоновый износ углеродистой стали (NACE SP0775 >= 0.03 мм/год + хлориды и КВЧ),
      чтобы ни одна работающая труба не имела нулевой скорости износа.
    """
    T = _parse_float(values.get('Температура пластовая, оC'))
    P_res = _parse_float(values.get('Давление пластовое, атм'))
    P_wh = _parse_float(values.get('Давление на устье, атм'))
    co2_mol = _parse_float(values.get('CO2, % мол,'))
    pH = _parse_float(values.get('рН воды, ед'))
    Q = _parse_float(values.get(LIQUID_RATE))
    wc = _parse_float(values.get(WATER_CUT))
    rho = _parse_float(values.get('Плотность воды, кг/м3'))
    cl = _parse_float(values.get('Cl-'))
    kvch = _parse_float(values.get('Cреднее значение КВЧ, мг/л'))
    diam = _parse_float(values.get('Диаметр НКТ'))
    wall = _parse_float(values.get('Толщина стенки НКТ, мм'))

    if P_res is not None and P_res > 0 and P_wh is not None and P_wh > 0:
        P_tubing = 0.5 * (P_res + P_wh)
    else:
        P_tubing = P_res if (P_res is not None and P_res > 0) else P_wh

    if T is None or T <= -200.0 or P_tubing is None or P_tubing <= 0 or co2_mol is None or co2_mol <= 0:
        return (), None

    p_co2 = (P_tubing * 1.01325) * (co2_mol / 100.0)
    log_dwm = 5.8 - 1710.0 / (T + 273.15) + 0.67 * math.log10(p_co2)
    v_base = 10.0 ** log_dwm

    # Точный равновесный pH чистой воды с CO2: поправка только снижает скорость при pH > pH_CO2
    ph_co2 = 3.82 + 0.00384 * T - 0.5 * math.log10(max(1e-4, p_co2))
    log_f_ph = max(-1.6, min(0.0, -0.32 * max(0.0, pH - ph_co2))) if pH is not None else 0.0
    log_f_wc = math.log10(max(0.02, min(1.0, wc / 100.0))) if (wc is not None and wc < 40.0) else 0.0
    log_f_scale = max(-0.8, -0.012 * (T - 60.0)) if T > 60.0 else 0.0
    v_co2 = 10.0 ** (log_dwm + log_f_ph + log_f_wc + log_f_scale)

    # Базовый фоновый электрохимический и абразивный износ углеродистой стали (NACE SP0775)
    v_bg = 0.03
    if cl is not None and cl > 0:
        v_bg += 0.015 * min(1.0, cl / 20000.0)
    if kvch is not None and kvch > 0:
        v_bg += 0.015 * min(1.0, kvch / 500.0)

    v_mid = v_bg + v_co2
    if not math.isfinite(v_mid) or v_mid <= 0:
        return (), None

    v_liq_ms = None
    v_norsok = None
    if Q is not None and Q >= 0 and diam is not None and diam > 10.0:
        s_mm = wall if (wall is not None and 1.0 <= wall <= 15.0) else 5.5
        d_in_m = max(0.02, (diam - 2.0 * s_mm) / 1000.0)
        v_liq_ms = (Q / 86400.0) / (math.pi * (d_in_m * 0.5) ** 2)
        rho_eff = rho if (rho is not None and rho > 500.0) else 1000.0
        tau_w = 0.5 * 0.0055 * rho_eff * (v_liq_ms ** 2)
        exp_s = 0.146 + 0.0324 * math.log10(max(1e-4, p_co2))
        v_norsok = v_bg + v_co2 * ((max(0.05, tau_w) / 19.0) ** exp_s)

    v_low = min(v_norsok, v_mid * 0.72) if (v_norsok is not None and v_norsok > 0) else v_mid * 0.7
    v_low = max(0.02, min(v_low, v_mid))

    upper_candidate = max(v_mid * 1.55, v_bg + v_base)
    v_high = min(upper_candidate, v_mid * 2.8)
    v_high = max(v_mid, v_high)

    phys = compute_row_physics(values)
    details = {
        'model': 'de_waard_milliams_adj',
        'pCo2Bar': round(p_co2, 4),
        'vDwmBase': round(v_base, 4),
        'vDwmAdj': round(v_mid, 4),
        'vBackground': round(v_bg, 4),
        'vNorsok': round(v_norsok, 4) if v_norsok is not None else None,
        'vLiqMs': round(v_liq_ms, 4) if v_liq_ms is not None else None,
        'lsi': round(phys['lsi_caco3'], 2) if phys['lsi_caco3'] is not None else None,
    }
    return (v_low, v_mid, v_high), details


def append_physics_features(X):
    """Добавить 6 физических признаков Гибрид-6 в конец матрицы признаков FEATURE_COLUMNS."""
    arr = np.asarray(X, dtype=object)
    extra = np.full((len(arr), len(PHYSICS_FEATURE_NAMES)), np.nan, dtype=object)
    for row_idx, row in enumerate(arr):
        row_values = {name: row[_FEATURE_INDEX[name]] for name in PHYSICS_INPUT_COLUMNS}
        phys = compute_row_physics(row_values)
        for col_idx, feat_name in enumerate(PHYSICS_FEATURE_NAMES):
            val = phys[feat_name]
            extra[row_idx, col_idx] = val if (val is not None and math.isfinite(val)) else np.nan
    return np.concatenate((arr, extra), axis=1)
