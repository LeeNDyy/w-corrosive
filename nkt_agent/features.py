"""Признаки прототипа и преобразования для обучающей выборки."""

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder

from .analysis import InputError, blank
from .data_research import PERFORATION_DEPTH, PH, PUMP_DEPTH, WELL_DEPTH, finite_number, parse_ph


NUMERIC_FEATURES = (
    WELL_DEPTH,
    PUMP_DEPTH,
    "ННО текущ., сут",
    "Температура пластовая, оC",
    "Давление на устье, атм",
    "Давление пластовое, атм",
    "Cредний дебит по жидкости, м3",
    "Cредняя обводненность, %",
    "Плотность воды, кг/м3",
    "Ca2+",
    "Mg2+",
    "Na+ K+",
    "Cl-",
    "SO42-",
    "HCO3-",
    "CO32-",
    "Общая минерализация, мг/л",
    PH,
    "Cреднее значение КВЧ, мг/л",
    "CО2, мг/л",
    "H2S, мг/л",
    "CO2, % мол,",
    "H2S, % мол.",
    "Газовый фактор м3/т",
    PERFORATION_DEPTH,
)
CATEGORICAL_FEATURES = (
    "Пласт",
    "Режим работы ЭЦН",
    "Диаметр НКТ",
    "Материал НКТ группа прочности (вверх подвески НКТ)",
    "Материал НКТ группа прочности(середина подвески НКТ)",
    "Материал НКТ группа прочности (низ подвески НКТ)",
    "Толщина стенки НКТ, мм",
    "Тип насоса",
)
FEATURE_COLUMNS = NUMERIC_FEATURES + CATEGORICAL_FEATURES


def _numeric_value(name, value):
    if blank(value):
        return np.nan
    if name == PH:
        value = parse_ph(value)
    if not finite_number(value):
        raise InputError(f"Столбец «{name}» должен содержать конечные числа или пропуски")
    return float(value)


def _categorical_value(name, value):
    if blank(value):
        return None
    if isinstance(value, str) or finite_number(value):
        return str(value)
    raise InputError(f"Столбец «{name}» должен содержать текст, числовые коды или пропуски")


def feature_matrix(headers, rows):
    """Подготовить значения каждой строки без статистик по выборке."""
    positions = {name: position for position, name in enumerate(headers)}
    if missing := [name for name in FEATURE_COLUMNS if name not in positions]:
        raise InputError("Нет столбцов признаков: " + ", ".join(missing))
    if any(len(row) != len(headers) for row in rows):
        raise InputError("Число значений в записи не совпадает с числом заголовков")

    matrix = np.empty((len(rows), len(FEATURE_COLUMNS)), dtype=object)
    for column, name in enumerate(FEATURE_COLUMNS):
        source_column = positions[name]
        convert = _numeric_value if name in NUMERIC_FEATURES else _categorical_value
        matrix[:, column] = [convert(name, row[source_column]) for row in rows]
    return matrix


def make_preprocessor():
    """Создать преобразователь для подгонки внутри отдельного фолда или финального обучения."""
    numeric_indices = list(range(len(NUMERIC_FEATURES)))
    categorical_indices = list(range(len(NUMERIC_FEATURES), len(FEATURE_COLUMNS)))
    return ColumnTransformer([
        ("numeric", SimpleImputer(strategy="median", keep_empty_features=True), numeric_indices),
        ("categorical", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categorical_indices),
    ])
