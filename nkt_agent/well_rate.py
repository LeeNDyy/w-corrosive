"""Опытная оценка записанной скорости по другим скважинам из книги."""

from math import isfinite
from statistics import quantiles

from .analysis import SPEED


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
    def __init__(self, headers):
        self.rate_column = headers.index(SPEED) if headers.count(SPEED) == 1 else None
        self.features = [headers.index(name) for name in FEATURES if headers.count(name) == 1]
        self.rows = []

    def add(self, code, row):
        rate = self.recorded_rate(row)
        if code and rate is not None:
            self.rows.append((code, rate, self.values(row)))

    def recorded_rate(self, row):
        rate = numeric_cell(row[self.rate_column]) if self.rate_column is not None else None
        return rate if rate is not None and rate >= 0 else None

    def values(self, row):
        return [numeric_cell(row[column]) for column in self.features]

    def scales(self, excluded_well=None):
        scales = []
        for column in range(len(self.features)):
            values = [row[column] for code, _, row in self.rows if code != excluded_well and row[column] is not None]
            scale = 0.0
            if len(values) >= 2:
                q1, _, q3 = quantiles(values, n=4, method='inclusive')
                scale = (q3 - q1) or (max(values) - min(values))
            scales.append(scale if isfinite(scale) else 0.0)
        return scales

    def nearby_rates(self, target, scales, excluded_well):
        closest_by_well = {}
        for code, rate, values in self.rows:
            if code == excluded_well:
                continue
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
