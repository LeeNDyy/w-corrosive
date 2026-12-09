"""Исследовательские комбинации химии: только train T03, без test."""
import argparse
import json
import platform

import numpy as np
import sklearn
from sklearn.base import clone
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer
from threadpoolctl import threadpool_limits

from .analysis import DEFAULT_BOOK, InputError
from .classification import candidates
from .classification_physical_study import field_evaluate, nested_evaluate
from .classification_recall_study import field_values
from .features import FEATURE_COLUMNS
from .validation import RANDOM_STATE, prepare_data

INPUTS = ('CО2, мг/л', 'H2S, мг/л', 'SO42-', 'Cl-', 'HCO3-',
          'Cредняя обводненность, %', 'рН воды, ед', 'Температура пластовая, оC')
FEATURES = ('log_co2_water', 'log_h2s_water', 'log_sulfate_water',
            'log_molar_cl_hco3', 'log_co2_ph', 'log_co2_temperature')


def chemistry_combinations(values):
    """Взаимодействия, не скорость коррозии: концентрации мг/л, температура °C.

    Логарифмы концентраций используют численные значения в мг/л; отношение
    хлорида к гидрокарбонату рассчитано по ммоль/л. Нули знаменателя,
    пропуски и некорректные физические значения дают NaN.
    """
    x = np.asarray(values, dtype=float)
    co2, h2s, sulfate, chloride, bicarbonate, water, ph, temp = x.T
    out = np.full((len(x), len(FEATURES)), np.nan)
    valid_water = np.isfinite(water) & (water >= 0) & (water <= 100)
    for i, concentration in enumerate((co2, h2s, sulfate)):
        valid = valid_water & np.isfinite(concentration) & (concentration >= 0)
        out[valid, i] = np.log1p(concentration[valid]) * water[valid] / 100
    valid = (np.isfinite(chloride) & (chloride >= 0) & np.isfinite(bicarbonate)
             & (bicarbonate > 0))
    out[valid, 3] = np.log1p((chloride[valid] / 35.45) / (bicarbonate[valid] / 61.0168))
    valid_co2 = np.isfinite(co2) & (co2 >= 0)
    valid = valid_co2 & np.isfinite(ph) & (ph >= 0) & (ph <= 14)
    out[valid, 4] = np.log1p(co2[valid]) * (ph[valid] - 7)
    valid = valid_co2 & np.isfinite(temp) & (temp > -273.15)
    out[valid, 5] = np.log1p(co2[valid]) * temp[valid] / 100
    return out


def models():
    baseline = candidates()['hist_gradient_boosting']
    augmented = clone(baseline)
    preprocess = augmented.named_steps['preprocess']
    preprocess.transformers.append(('chemistry', Pipeline([
        ('derive', FunctionTransformer(chemistry_combinations)),
        ('impute', SimpleImputer(strategy='median', keep_empty_features=True)),
    ]), [FEATURE_COLUMNS.index(name) for name in INPUTS]))
    return {'baseline_hgb': baseline, 'chemistry_hgb': augmented}


def run_study(path=DEFAULT_BOOK):
    with threadpool_limits(limits=1):
        prepared = prepare_data(path)
        train = prepared.classification.train
        variants = models()
        grouped = {name: nested_evaluate(train, prepared.classification.folds, model)
                   for name, model in variants.items()}
        fields = field_values(path, train.record_ids, prepared.source_sha256)
        transfer = field_evaluate(train, fields, variants)
    return {'scope': 'Только train T03; test не оценивался. Повторно исследованные OOF и перенос не независимы.',
            'caveat': 'O2 не измерен; SO4 не является общей серой, H2S не является общей серой. Признаки не оценивают скорость коррозии и не доказывают причинность.',
            'source_sha256': prepared.source_sha256, 'partition_sha256': prepared.partition_sha256,
            'python_version': platform.python_version(), 'numpy_version': np.__version__,
            'scikit_learn_version': sklearn.__version__, 'random_state': RANDOM_STATE,
            'inputs': INPUTS, 'derived_features': FEATURES,
            'train_rows': len(train.y), 'train_wells': len(set(train.groups)),
            'grouped_oof': grouped, 'field_holdouts': transfer}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', nargs='?', default=DEFAULT_BOOK)
    args = parser.parse_args()
    try:
        print(json.dumps(run_study(args.file), ensure_ascii=False, indent=2, allow_nan=False))
    except (InputError, OSError, ValueError) as exc:
        parser.exit(2, f'Ошибка: {exc}\n')


if __name__ == '__main__':
    main()
