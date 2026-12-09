"""Вывести классы отдельных записей без повторной оценки отложенного теста."""

import argparse
import json

import numpy as np
import sklearn
from sklearn.base import clone

from .analysis import DEFAULT_BOOK, WELL, InputError, file_hash, read_book
from .classification import candidates, select_model
from .data_research import RECORD_ID
from .features import feature_matrix
from .validation import PROTOCOL_VERSION, identifier_column, prepare_data


def predict_records(training_book=DEFAULT_BOOK, input_book=None, *, record_ids=None, limit=20):
    """Обучить на T03 train и классифицировать строки совместимой книги."""
    if limit is not None and limit < 1:
        raise InputError("Лимит должен быть положительным")
    input_book = training_book if input_book is None else input_book
    prepared = prepare_data(training_book)
    task = prepared.classification
    models = candidates()
    winner, validation = select_model(task.train, task.folds, models)
    threshold = validation[winner]["pooled_oof"]["threshold"]
    model = clone(models[winner]).fit(task.train.X, task.train.y)

    before = file_hash(input_book)
    headers, rows, _ = read_book(input_book)
    if before != file_hash(input_book):
        raise InputError("Книга для предсказаний изменилась во время чтения")
    index = {name: position for position, name in enumerate(headers)}
    ids = identifier_column(rows, index, RECORD_ID)
    groups = identifier_column(rows, index, WELL)
    if len(set(ids)) != len(ids):
        raise InputError(f"В столбце «{RECORD_ID}» есть повторяющиеся коды записей")
    if record_ids:
        requested = set(record_ids)
        missing = requested - set(ids)
        if missing:
            raise InputError("Не найдены коды записей: " + ", ".join(sorted(missing)))
        selected = [i for i, record_id in enumerate(ids) if record_id in requested]
    else:
        selected = list(range(len(rows)))
    if limit is not None:
        selected = selected[:limit]
    selected_rows = [rows[i] for i in selected]
    X = feature_matrix(headers, selected_rows)
    scores = model.predict_proba(X)[:, 1]
    if not np.isfinite(scores).all():
        raise ValueError("Модель вернула неконечные оценки")
    train_groups = set(task.train.groups)
    records = [{"record_id": ids[i], "well": groups[i],
                "class": int(score >= threshold),
                "training_well_group": bool(groups[i] in train_groups)}
               for i, score in zip(selected, scores)]
    return {
        "protocol": PROTOCOL_VERSION, "training_source_sha256": prepared.source_sha256,
        "input_source_sha256": before, "partition_sha256": prepared.partition_sha256,
        "numpy_version": np.__version__, "scikit_learn_version": sklearn.__version__,
        "model": winner, "threshold": threshold,
        "records": records,
        "limitations": [
            "0: при последнем осмотре коррозия не обнаружена; 1: обнаружена.",
            "Это экспериментальная классификация последнего осмотра, не прогноз будущей коррозии.",
            "Оценки модели не калиброваны; порог не подтверждает вероятность или качество отдельного ответа.",
            "training_well_group=true означает пересечение группы скважины с обучением: результат не является независимой проверкой.",
            "Другие строки также не являются новой независимой оценкой; тест уже просматривался.",
            "Доступность признаков до осмотра и применимость к другим данным не подтверждены.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description="Предсказания классов записей совместимой Excel-книги")
    parser.add_argument("file", nargs="?", default=None, help="книга для предсказаний (по умолчанию исходная)")
    parser.add_argument("--record-id", action="append", dest="record_ids", help="код записи; можно указать несколько раз")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--limit", type=int, default=None, help="максимальное число записей (по умолчанию 20)")
    group.add_argument("--all", action="store_true", help="вывести все выбранные записи")
    args = parser.parse_args()
    limit = None if args.all else (args.limit if args.limit is not None else (len(args.record_ids) if args.record_ids else 20))
    try:
        result = predict_records(input_book=args.file, record_ids=args.record_ids, limit=limit)
    except (InputError, OSError, ValueError) as exc:
        parser.exit(2, f"Ошибка: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
