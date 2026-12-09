"""Подготовка выборок и проверка протокола разбиения T03."""

import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json

import numpy as np
import sklearn
from sklearn.model_selection import StratifiedGroupKFold

from .analysis import DEFAULT_BOOK, SPEED, TARGET, WELL, InputError, blank, file_hash, read_book
from .data_research import RECORD_ID, finite_number
from .features import FEATURE_COLUMNS, feature_matrix, make_preprocessor

PROTOCOL_VERSION = "t03-v2"
RANDOM_STATE = 42
N_SPLITS = 5


@dataclass(frozen=True)
class Partition:
    X: np.ndarray
    y: np.ndarray
    groups: np.ndarray
    record_ids: np.ndarray


@dataclass(frozen=True)
class TaskData:
    train: Partition
    test: Partition
    # Индексы каждой пары относятся только к строкам train.
    folds: tuple[tuple[np.ndarray, np.ndarray], ...]


@dataclass(frozen=True)
class PreparedData:
    source_sha256: str
    partition_sha256: str
    classification: TaskData
    regression: TaskData


def identifier_column(rows, index, name):
    if name not in index:
        raise InputError(f"Нет служебного столбца: {name}")
    values = [row[index[name]] for row in rows]
    if any(not isinstance(value, str) or blank(value) for value in values):
        raise InputError(f"Столбец «{name}» должен содержать непустые текстовые коды")
    return np.asarray(values, dtype=object)


def target_columns(rows, index):
    classes = [row[index[TARGET]] for row in rows]
    speeds = [row[index[SPEED]] for row in rows]
    if any(not blank(value) and (not finite_number(value) or value < 0) for value in speeds):
        raise InputError("Скорость коррозии должна быть неотрицательным конечным числом или пропуском")
    return (
        np.asarray([-1 if blank(value) else value for value in classes], dtype=int),
        np.asarray([np.nan if blank(value) else value for value in speeds], dtype=float),
    )


def stratified_splitter():
    return StratifiedGroupKFold(n_splits=N_SPLITS, shuffle=True, random_state=RANDOM_STATE)


class StableRegressionGroupKFold:
    """Распределить группы по размеру с явным порядком при равенстве."""

    def split(self, X, y, groups):
        counts = Counter(groups)
        fold_groups = [set() for _ in range(N_SPLITS)]
        fold_sizes = [0] * N_SPLITS
        for group in sorted(counts, key=lambda code: (-counts[code], code)):
            fold = min(range(N_SPLITS), key=lambda index: (fold_sizes[index], index))
            fold_groups[fold].add(group)
            fold_sizes[fold] += counts[group]
        for selected in fold_groups:
            validation = np.fromiter((group in selected for group in groups), dtype=bool, count=len(groups))
            yield np.flatnonzero(~validation), np.flatnonzero(validation)


def grouped_splits(splitter, labels, groups, purpose):
    if len(set(groups)) < N_SPLITS:
        raise InputError(f"{purpose}. Для {N_SPLITS} частей нужно хотя бы {N_SPLITS} кодов скважин")
    try:
        return tuple(splitter.split(groups, labels, groups))
    except ValueError as exc:
        raise InputError(f"Не удалось выполнить разбиение ({purpose}): {exc}") from exc


def require_separation(train_y, test_y, train_groups, test_groups, classification, purpose):
    if set(train_groups).intersection(test_groups):
        raise InputError(f"{purpose}. Обнаружено пересечение кодов скважин")
    if not len(train_y) or not len(test_y):
        raise InputError(f"{purpose}. В одной из частей нет записей с целевым значением")
    if classification and (set(train_y) != {0, 1} or set(test_y) != {0, 1}):
        raise InputError(f"{purpose}. Обучающая и контрольная части должны содержать оба класса")


def task_data(X, y, eligible, groups, record_ids, outer, *, classification):
    train_rows, test_rows = (rows[eligible[rows]] for rows in outer)
    train = Partition(X[train_rows], y[train_rows], groups[train_rows], record_ids[train_rows])
    test = Partition(X[test_rows], y[test_rows], groups[test_rows], record_ids[test_rows])
    mode = "Классификация" if classification else "Регрессия"
    require_separation(train.y, test.y, train.groups, test.groups, classification, f"{mode}, внешний тест")
    splitter = stratified_splitter() if classification else StableRegressionGroupKFold()
    folds = grouped_splits(splitter, train.y, train.groups, f"{mode}, внутренняя проверка")
    for number, (fit, validate) in enumerate(folds, start=1):
        require_separation(
            train.y[fit], train.y[validate], train.groups[fit], train.groups[validate],
            classification, f"{mode}, внутренняя часть {number}",
        )
    validation_rows = np.concatenate([validate for _, validate in folds])
    if not np.array_equal(np.sort(validation_rows), np.arange(len(train.y))):
        raise InputError(f"{mode}. Внутренняя проверка должна охватывать каждую обучающую запись один раз")
    return TaskData(train, test, folds)


def partition_hash(classification, regression):
    membership = [
        {
            "train": task.train.record_ids.tolist(),
            "test": task.test.record_ids.tolist(),
            "validation": [task.train.record_ids[validate].tolist() for _, validate in task.folds],
        }
        for task in (classification, regression)
    ]
    encoded = json.dumps(membership, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return sha256(encoded).hexdigest()


def prepare_data(path=DEFAULT_BOOK):
    """Вернуть исходные признаки и фиксированные индексы без обучаемых преобразований."""
    try:
        source_hash = file_hash(path)
    except FileNotFoundError as exc:
        raise InputError(f"Файл не найден: {path}") from exc
    headers, rows, _ = read_book(path)
    if source_hash != file_hash(path):
        raise InputError("Книга изменилась во время чтения. Повторите запуск.")
    index = {name: position for position, name in enumerate(headers)}
    groups = identifier_column(rows, index, WELL)
    record_ids = identifier_column(rows, index, RECORD_ID)
    if len(set(record_ids)) != len(record_ids):
        raise InputError(f"В столбце «{RECORD_ID}» есть повторяющиеся коды записей")
    classes, speeds = target_columns(rows, index)
    has_class = classes >= 0
    has_speed = np.isfinite(speeds)
    usable = np.flatnonzero(has_class | has_speed)
    # Стратификация учитывает совместно класс (или его отсутствие) и наличие скорости.
    strata = 2 * (classes[usable] + 1) + has_speed[usable]
    shared_folds = grouped_splits(stratified_splitter(), strata, groups[usable], "Общий внешний тест")
    # Первая часть фиксирована заранее. Остальные части образуют общий резерв для обучения.
    outer = tuple(usable[part] for part in shared_folds[0])
    X = feature_matrix(headers, rows)
    classification = task_data(X, classes, has_class, groups, record_ids, outer, classification=True)
    regression = task_data(X, speeds, has_speed, groups, record_ids, outer, classification=False)
    development_groups = set(classification.train.groups) | set(regression.train.groups)
    test_groups = set(classification.test.groups) | set(regression.test.groups)
    if development_groups & test_groups:
        raise InputError("Обучающая и тестовая части пересекаются между режимами")
    return PreparedData(source_hash, partition_hash(classification, regression), classification, regression)


def partition_summary(y, groups, classification):
    result = {"rows": len(y), "well_groups": len(set(groups))}
    if classification:
        result["classes"] = Counter(map(str, y))
    return result


def task_summary(task, classification):
    folds = []
    for fit, validate in task.folds:
        transformer = make_preprocessor().fit(task.train.X[fit])
        validate_X = transformer.transform(task.train.X[validate])
        folds.append({
            "fit": partition_summary(task.train.y[fit], task.train.groups[fit], classification),
            "validation": partition_summary(task.train.y[validate], task.train.groups[validate], classification),
            "transformed_columns": validate_X.shape[1],
        })
    transformer = make_preprocessor().fit(task.train.X)
    test_X = transformer.transform(task.test.X)
    return {
        "train": partition_summary(task.train.y, task.train.groups, classification),
        "test": partition_summary(task.test.y, task.test.groups, classification),
        "folds": folds,
        "test_transformed_columns": test_X.shape[1],
    }


def validation_report(path=DEFAULT_BOOK):
    prepared = prepare_data(path)
    return {
        "protocol_version": PROTOCOL_VERSION,
        "source_sha256": prepared.source_sha256,
        "partition_sha256": prepared.partition_sha256,
        "numpy_version": np.__version__,
        "scikit_learn_version": sklearn.__version__,
        "random_state": RANDOM_STATE,
        "n_splits": N_SPLITS,
        "features": FEATURE_COLUMNS,
        "classification": task_summary(prepared.classification, classification=True),
        "regression": task_summary(prepared.regression, classification=False),
    }


def main():
    parser = argparse.ArgumentParser(description="Проверка подготовки и группового разбиения T03 в JSON")
    parser.add_argument("file", nargs="?", default=DEFAULT_BOOK, help="путь к Excel-файлу")
    args = parser.parse_args()
    try:
        result = validation_report(args.file)
    except (InputError, OSError) as exc:
        parser.exit(2, f"Ошибка входных данных: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
