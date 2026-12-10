"""Условный срок до порога толщины при равномерном утонении."""

from math import isclose, isfinite

from .analysis import InputError


DAYS_PER_YEAR = 365


def mean_thinning_rate(earlier_mm, later_mm, elapsed_days):
    """Замеры одного участка в мм, интервал в сутках, результат в мм/год."""
    if not all(isfinite(x) and x > 0 for x in (earlier_mm, later_mm, elapsed_days)):
        raise InputError("Толщины и интервал замеров аналога должны быть конечными и положительными")
    if later_mm > earlier_mm:
        raise InputError("Поздняя толщина аналога больше ранней. Проверьте участок и сопоставимость замеров")
    rate = (earlier_mm - later_mm) / elapsed_days * DAYS_PER_YEAR
    if not isfinite(rate):
        raise InputError("Рассчитанная скорость вне числового диапазона")
    return rate


def thinning_scenario(current_mm, limit_mm, rate_mm_per_year, horizon_days):
    """Вернуть расчёт при постоянной скорости. Порог может отсутствовать."""
    if not all(isfinite(x) and x > 0 for x in (current_mm, horizon_days)) or (
        limit_mm is not None and (not isfinite(limit_mm) or limit_mm <= 0)
    ):
        raise InputError("Толщины и горизонт должны быть конечными положительными числами")
    if not isfinite(rate_mm_per_year) or rate_mm_per_year < 0:
        raise InputError("Скорость утонения должна быть конечным неотрицательным числом")

    if limit_mm is None:
        days_to_limit = None
    elif current_mm <= limit_mm:
        days_to_limit = 0.0
    elif rate_mm_per_year == 0:
        days_to_limit = None
    else:
        days_to_limit = (current_mm - limit_mm) / rate_mm_per_year * DAYS_PER_YEAR
        if not isfinite(days_to_limit):
            raise InputError("Рассчитанный срок вне числового диапазона")
    remaining_mm = max(0.0, current_mm - rate_mm_per_year * (horizon_days / DAYS_PER_YEAR))
    reaches_limit = None if limit_mm is None else days_to_limit is not None and (
        days_to_limit <= horizon_days or isclose(days_to_limit, horizon_days, rel_tol=1e-12)
    )
    return {
        "kind": "constant_uniform_thinning_scenario",
        "current_wall_mm": current_mm, "limit_wall_mm": limit_mm,
        "rate_mm_per_year": rate_mm_per_year, "days_to_limit": days_to_limit,
        "horizon_days": horizon_days, "wall_at_horizon_mm": remaining_mm,
        "reaches_limit_by_horizon_under_assumptions": reaches_limit,
        "probability_reaching_limit_by_horizon": None,
    }
