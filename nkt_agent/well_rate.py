"""Опытная оценка записанной скорости по другим скважинам из книги (без утечки будущих наблюдений)."""

from math import isfinite
from statistics import quantiles

from .analysis import SPEED
from .features import OPERATING_DAYS


LIQUID_RATE = 'Cредний дебит по жидкости, м3'
WATER_CUT = 'Cредняя обводненность, %'

# Толщина, наработка, признаки повреждения и отказы здесь не используются.
FEATURES = ('Температура пластовая, оC', 'Давление пластовое, атм', 'Давление на устье, атм',
            LIQUID_RATE, WATER_CUT, 'CО2, мг/л', 'H2S, мг/л', 'рН воды, ед', 'Общая минерализация, мг/л')
MIN_SHARED = 3
MIN_WELLS = 3
NEARBY_WELLS = 7


def numeric_cell(raw):
    if not isinstance(raw, bool):
        try:
            value = float(str(raw).strip().replace(',', '.'))
            if isfinite(value):
                return value
        except ValueError:
            pass
    return None


class ReferenceRates:
    def __init__(self, headers, *, allowed_wells=None):
        self.rate_column = headers.index(SPEED) if headers.count(SPEED) == 1 else None
        self.operating_column = headers.index(OPERATING_DAYS) if headers.count(OPERATING_DAYS) == 1 else None
        self.features = [headers.index(name) for name in FEATURES if headers.count(name) == 1]
        self.allowed_wells = set(allowed_wells) if allowed_wells is not None else None
        self.rows = []

    def add(self, code, row):
        if self.allowed_wells is not None and code not in self.allowed_wells:
            return
        rate = self.recorded_rate(row)
        if code and rate is not None:
            op_days = numeric_cell(row[self.operating_column]) if self.operating_column is not None else None
            self.rows.append((code, rate, self.values(row), op_days))

    def recorded_rate(self, row):
        rate = numeric_cell(row[self.rate_column]) if self.rate_column is not None else None
        return rate if rate is not None and rate >= 0 else None

    def values(self, row):
        return [numeric_cell(row[column]) for column in self.features]

    def _eligible_rows(self, excluded_well=None, max_operating_days=None):
        for code, rate, values, op_days in self.rows:
            if code == excluded_well:
                continue
            if max_operating_days is not None and (op_days is None or op_days > max_operating_days):
                continue
            yield code, rate, values

    def scales(self, excluded_well=None, *, max_operating_days=None):
        eligible = list(self._eligible_rows(excluded_well, max_operating_days))
        scales = []
        for column in range(len(self.features)):
            values = [row[column] for _, _, row in eligible if row[column] is not None]
            scale = 0.0
            if len(values) >= 2:
                q1, _, q3 = quantiles(values, n=4, method='inclusive')
                scale = (q3 - q1) or (max(values) - min(values))
            scales.append(scale if isfinite(scale) else 0.0)
        return scales

    def nearby_rates(self, target, scales, excluded_well, *, max_operating_days=None):
        closest_by_well = {}
        for code, rate, values in self._eligible_rows(excluded_well, max_operating_days):
            deltas = [
                min(1.0, abs(a - b) / scale) if scale > 0 else float(a != b)
                for a, b, scale in zip(target, values, scales)
                if a is not None and b is not None
            ]
            if len(deltas) < MIN_SHARED:
                continue
            distance = (sum(deltas) / len(deltas), -len(deltas))
            if code not in closest_by_well or distance < closest_by_well[code][0]:
                closest_by_well[code] = (distance, rate)
        if len(closest_by_well) < MIN_WELLS:
            return ()
        nearby = sorted(closest_by_well.values(), key=lambda candidate: candidate[0])[:NEARBY_WELLS]
        return tuple(rate for _, rate in nearby)
