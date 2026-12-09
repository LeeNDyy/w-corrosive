"""Вывести классы отдельных записей без повторной оценки отложенного теста."""

import argparse
from dataclasses import replace
import json

import numpy as np
import sklearn
from sklearn.base import clone

from .analysis import DEFAULT_BOOK, WELL, InputError, file_hash, read_book
from .classification import CLASSIFICATION_PROTOCOL, ESTIMATOR_CHOICES, OBJECTIVES, candidates, select_model
from .data_research import RECORD_ID
from .features import FEATURE_COLUMNS, SHORT_FEATURE_SETS, feature_matrix, mask_features
from .validation import PROTOCOL_VERSION, identifier_column, prepare_data


def predict_records(training_book=DEFAULT_BOOK, input_book=None, *, record_ids=None, limit=20,
                    objective="precision", estimator="auto", feature_set="all", checkpoint=None):
    """Обучить на T03 train и классифицировать строки совместимой книги."""
    if limit is not None and limit < 1:
        raise InputError("Лимит должен быть положительным")
    input_book = training_book if input_book is None else input_book
    prepared = prepare_data(training_book)
    task = prepared.classification
    if feature_set not in SHORT_FEATURE_SETS:
        raise InputError(f"Неизвестный набор признаков: {feature_set}")
    selected_features = SHORT_FEATURE_SETS[feature_set]
    excluded = tuple(name for name in FEATURE_COLUMNS if name not in selected_features)
    if excluded:
        train = replace(task.train, X=mask_features(task.train.X, excluded))
    else:
        train = task.train
    if estimator == "tabpfn":
        from .tabpfn_model import LocalTabPFNV2, validate_checkpoint
        checkpoint = str(validate_checkpoint(checkpoint))
        models = {"tabpfn_v2": LocalTabPFNV2(checkpoint=checkpoint)}
    else:
        if checkpoint is not None:
            raise InputError("--checkpoint используется только с --model tabpfn")
        models = candidates(estimator)
    winner, validation = select_model(train, task.folds, models, objective=objective)
    selection = validation[winner]
    oof_metrics = selection["pooled_oof"]
    threshold = oof_metrics["threshold"]
    model = clone(models[winner]).fit(train.X, train.y)

    before = file_hash(input_book)
    headers, rows, _ = read_book(input_book, required={RECORD_ID, WELL, *FEATURE_COLUMNS})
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
    if excluded:
        X = mask_features(X, excluded)
    scores = model.predict_proba(X)[:, 1]
    if not np.isfinite(scores).all():
        raise ValueError("Модель вернула неконечные оценки")
    train_groups = set(task.train.groups)
    records = [{"record_id": ids[i], "well": groups[i],
                "class": int(score >= threshold),
                "score": float(score),
                "training_well_group": bool(groups[i].strip() in train_groups)}
               for i, score in zip(selected, scores)]
    return {
        "protocol": PROTOCOL_VERSION, "classification_protocol": CLASSIFICATION_PROTOCOL,
        "training_source_sha256": prepared.source_sha256,
        "input_source_sha256": before, "partition_sha256": prepared.partition_sha256,
        "numpy_version": np.__version__, "scikit_learn_version": sklearn.__version__,
        "model": winner, "threshold": threshold, "objective": objective,
        "feature_set": feature_set, "features": selected_features,
        "oof_target_met": selection["target_met"], "oof_metrics": oof_metrics,
        "records": records,
        "limitations": [
            "Классы 0 и 1 соответствуют кодам исходной книги; их расшифровка и момент осмотра требуют подтверждения.",
            "Это экспериментальная классификация кодов книги, а не проверенный прогноз будущей коррозии.",
            "Оценки модели не калиброваны; порог не подтверждает вероятность или качество отдельного ответа.",
            "training_well_group=true означает пересечение группы скважины с обучением: результат не является независимой проверкой.",
            "Другие строки также не являются новой независимой оценкой; тест уже просматривался.",
            "Доступность признаков до осмотра и применимость к другим данным не подтверждены.",
            "Результаты предварительны; калибровка и качество на новых данных не подтверждены.",
        ] + (["В предварительном сравнении TabPFN recall 95% не достигнут."]
             if estimator == "tabpfn" else []),
    }


def main():
    parser = argparse.ArgumentParser(description="Предсказания классов записей совместимой Excel-книги")
    parser.add_argument("file", nargs="?", default=None, help="книга для предсказаний (по умолчанию исходная)")
    parser.add_argument("--record-id", action="append", dest="record_ids", help="код записи; можно указать несколько раз")
    parser.add_argument("--objective", choices=OBJECTIVES, default="precision", help="правило выбора модели и порога")
    parser.add_argument("--model", choices=(*ESTIMATOR_CHOICES, "tabpfn"), default="auto", help="вариант классификатора")
    parser.add_argument("--checkpoint", help="локальные официальные веса TabPFN v2 (только для --model tabpfn)")
    parser.add_argument("--features", choices=SHORT_FEATURE_SETS, default="all", help="набор признаков")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--limit", type=int, default=None, help="максимальное число записей (по умолчанию 20)")
    group.add_argument("--all", action="store_true", help="вывести все выбранные записи")
    args = parser.parse_args()
    limit = None if args.all else (args.limit if args.limit is not None else (len(args.record_ids) if args.record_ids else 20))
    try:
        result = predict_records(
            input_book=args.file, record_ids=args.record_ids, limit=limit,
            objective=args.objective, estimator=args.model, feature_set=args.features, checkpoint=args.checkpoint,
        )
    except (InputError, OSError, ValueError) as exc:
        parser.exit(2, f"Ошибка: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
