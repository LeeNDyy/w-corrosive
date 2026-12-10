"""Описательная проверка похожих входов на train T03, без частных записей."""
import json
from pathlib import Path

import numpy as np

from .features import FEATURE_COLUMNS, NUMERIC_FEATURES
from .validation import prepare_data


def neighbour_summary(X, y, groups):
    """Расстояние: среднее 33 равновесных различий; числовое различие обрезано до IQR."""
    n = len(y)
    distance = np.zeros((n, n), dtype=np.float64)
    for i, name in enumerate(FEATURE_COLUMNS):
        if name in NUMERIC_FEATURES:
            v = np.asarray(X[:, i], dtype=float)
            missing = np.isnan(v)
            finite = v[~missing]
            scale = np.subtract(*np.percentile(finite, [75, 25])) if len(finite) else 0
            # Константный столбец: ненулевое различие считаем максимальным.
            delta = np.abs(v[:, None] - v[None, :])
            diff = (delta > 0).astype(float) if scale <= 0 else np.minimum(delta / scale, 1.0)
        else:
            v = X[:, i]
            missing = np.array([a is None for a in v])
            diff = (v[:, None] != v[None, :]).astype(float)
        diff[missing[:, None] & missing[None, :]] = 0
        diff[missing[:, None] ^ missing[None, :]] = 1
        distance += diff / len(FEATURE_COLUMNS)
    distance[groups[:, None] == groups[None, :]] = np.inf
    nearest = np.argmin(distance, axis=1)
    d = distance[np.arange(n), nearest]
    if not np.isfinite(d).all():
        raise ValueError('Нужны хотя бы две группы скважин')
    discord = y != y[nearest]
    def cohort(mask):
        count = int(mask.sum())
        return {'rows': count, 'different_label': int((discord & mask).sum()),
                'different_label_fraction': float(discord[mask].mean()) if count else None}
    return {'method': 'Среднее по 33 полям: категории 0/1, числа |delta|/IQR с пределом 1, '
                      'при IQR=0 ненулевое различие 1; оба пропуска 0, один пропуск 1; '
                      'IQR по всему train; соседи из других скважин',
            'distance_quantiles': {str(q): float(np.quantile(d, q)) for q in (0, .1, .5, .9, 1)},
            'all': cohort(np.ones(n, dtype=bool)), 'positive': cohort(y == 1),
            'nearest_distance_at_most_0_05': cohort(d <= .05),
            'nearest_distance_at_most_0_10': cohort(d <= .10),
            'limitations': 'Описательная, не причинная метрика; чувствительна к масштабу, '
                           'весам, пропускам и данным всей train; не используется для модели или выбора.'}


def main():
    data = prepare_data()
    train = data.classification.train
    result = {'source_sha256': data.source_sha256, 'partition_sha256': data.partition_sha256,
              'scope': 'Только train T03; held-out test не оценивается',
              'neighbours': neighbour_summary(train.X, train.y, train.groups)}
    output = Path('outputs/classification-neighbours-study.json')
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
    print(json.dumps(result['neighbours'], ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
