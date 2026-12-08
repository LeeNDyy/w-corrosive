"""Воспроизводимый профиль исходных данных для T02 без изменения книги."""

import argparse
from collections import Counter, defaultdict
import json
from math import isfinite
from statistics import quantiles

from .analysis import (
    CONFIDENCE, DAMAGED_STRENGTH, DEFAULT_BOOK, FIELD, SPEED, TARGET, WELL,
    InputError, blank, file_hash, read_book, type_name,
)

RECORD_ID = "№"
CONTEXT = ("ДО", FIELD, "Куст")
DAMAGE_TYPE = "Тип повреждения"
FAILURES = "Отказы за весь период, кол-во"
PH = "рН воды, ед"
WELL_DEPTH = "Глубина скважины, м"
PUMP_DEPTH = "Глубина спуска насоса, м"
PERFORATION_DEPTH = "Глубина перфорации, м"


def finite_number(value):
    return type(value) in (int, float) and isfinite(value)


def numeric_profile(values):
    numbers = sorted(value for value in values if finite_number(value))
    if not numbers:
        return None
    if len(numbers) == 1:
        q1 = median = q3 = numbers[0]
    else:
        q1, median, q3 = quantiles(numbers, n=4, method="inclusive")
    most_common, most_common_count = Counter(numbers).most_common(1)[0]
    iqr = q3 - q1
    return {
        "count": len(numbers), "min": numbers[0], "q1": q1, "median": median,
        "q3": q3, "max": numbers[-1], "most_common": most_common,
        "most_common_count": most_common_count, "zeros": numbers.count(0),
        "negative": sum(value < 0 for value in numbers),
        "outside_1_5_iqr": sum(not q1 - 1.5 * iqr <= value <= q3 + 1.5 * iqr for value in numbers),
    }


def profile_column(rows, entry, strata):
    name, role, declared_type, unit, description, *_ = entry
    values = [row[name] for row in rows if not blank(row[name])]
    counts = Counter(values)
    return {
        "name": name, "role": role, "declared_type": declared_type, "unit": unit,
        "description": description,
        "observed_types": Counter(map(type_name, values)), "missing": len(rows) - len(values),
        "distinct_nonempty": len(counts), "most_common_count": max(counts.values(), default=0),
        "missing_by_stratum": {
            stratum: sum(blank(row[name]) for row in group) for stratum, group in strata.items()
        },
        "numeric": numeric_profile(values),
    }


def group_rows(rows, fields):
    groups = defaultdict(list)
    for row in rows:
        key = tuple(row[field] for field in fields)
        if not any(map(blank, key)):
            groups[key].append(row)
    return groups


def group_summary(groups):
    repeated = [group for group in groups.values() if len(group) > 1]
    return {
        "distinct_complete_keys": len(groups), "repeated_keys": len(repeated),
        "rows_with_complete_keys": sum(map(len, groups.values())),
        "rows_in_repeated_keys": sum(map(len, repeated)),
        "largest_key": max(map(len, groups.values()), default=0),
        "keys_with_both_classes": sum({0, 1} <= {row[TARGET] for row in group} for group in repeated),
    }


def class_summary(rows):
    return {
        "rows": len(rows), "confidence": Counter(str(row[CONFIDENCE]) for row in rows),
        "confidence_when_speed_filled": Counter(
            str(row[CONFIDENCE]) for row in rows if not blank(row[SPEED])
        ),
        "damage_type_filled": sum(not blank(row[DAMAGE_TYPE]) for row in rows),
        "damaged_strength_filled": sum(not blank(row[DAMAGED_STRENGTH]) for row in rows),
        "speed_filled": sum(not blank(row[SPEED]) for row in rows),
        "failures": Counter(str(row[FAILURES]) for row in rows),
    }


def parse_ph(value):
    try:
        number = float(str(value).strip().replace(",", "."))
    except ValueError:
        return None
    return number if isfinite(number) else None


def profile(path):
    try:
        source_hash = file_hash(path)
    except FileNotFoundError as exc:
        raise InputError(f"Файл не найден: {path}") from exc
    headers, values, dictionary = read_book(path)
    if source_hash != file_hash(path):
        raise InputError("Книга изменилась во время чтения. Повторите запуск.")
    required = {RECORD_ID, *CONTEXT, DAMAGE_TYPE, FAILURES, PH, WELL_DEPTH, PUMP_DEPTH, PERFORATION_DEPTH}
    if missing := required - set(headers):
        raise InputError("Нет столбцов для исследования T02: " + ", ".join(sorted(missing)))
    rows = [dict(zip(headers, row)) for row in values]
    without_id = [tuple(row[name] for name in headers if name != RECORD_ID) for row in rows]
    by_well = group_rows(rows, (WELL,))
    by_field = group_rows(rows, (FIELD,))
    largest_field = max(by_field.values(), key=len, default=[])
    with_speed = [row for row in rows if not blank(row[SPEED])]
    negatives = [row for row in rows if row[TARGET] == 0]
    positives = [row for row in rows if row[TARGET] == 1]
    positives_without_speed = [row for row in positives if blank(row[SPEED])]
    strata = {
        "class_0": negatives,
        "class_1_without_speed": positives_without_speed,
        "class_1_with_speed": [row for row in positives if not blank(row[SPEED])],
    }
    fields_with_speed = group_rows(with_speed, (FIELD,))
    fields_positive_without_speed = group_rows(positives_without_speed, (FIELD,))
    ph_values = [parse_ph(row[PH]) for row in rows if not blank(row[PH])]

    return {
        "sha256": source_hash, "rows": len(rows),
        "columns": [profile_column(rows, entry, strata) for entry in dictionary],
        "duplicates": {
            "exact_extra_rows": len(rows) - len(set(values)),
            "extra_rows_ignoring_record_id": len(rows) - len(set(without_id)),
        },
        "groups": {
            "record_id": group_summary(group_rows(rows, (RECORD_ID,))),
            "well_code": group_summary(by_well),
            "field_pad_well": group_summary(group_rows(rows, (FIELD, "Куст", WELL))),
            "company_field_pad_well": group_summary(group_rows(rows, (*CONTEXT, WELL))),
            "well_codes_in_multiple_complete_contexts": sum(
                len(group_rows(group, CONTEXT)) > 1 for group in by_well.values()
            ),
            "fields": len(by_field), "rows_in_largest_field": len(largest_field),
            "fields_with_both_classes": group_summary(by_field)["keys_with_both_classes"],
            "speed_rows_in_largest_field": sum(not blank(row[SPEED]) for row in largest_field),
            "fields_with_speed": len(fields_with_speed),
            "fields_with_positives_without_speed": len(fields_positive_without_speed),
            "fields_with_speed_and_positives_without_speed": len(
                fields_with_speed.keys() & fields_positive_without_speed.keys()
            ),
            "well_codes_with_speed": len(group_rows(with_speed, (WELL,))),
        },
        "by_class": {
            "0": class_summary(negatives), "1": class_summary(positives),
            "missing": class_summary([row for row in rows if blank(row[TARGET])]),
        },
        "checks": {
            "ph_parse_failures": ph_values.count(None), "ph_after_text_parse": numeric_profile(ph_values),
            "pump_deeper_than_well": sum(
                finite_number(row[PUMP_DEPTH]) and finite_number(row[WELL_DEPTH])
                and row[PUMP_DEPTH] > row[WELL_DEPTH] for row in rows
            ),
            "perforation_deeper_than_well": sum(
                finite_number(row[PERFORATION_DEPTH]) and finite_number(row[WELL_DEPTH])
                and row[PERFORATION_DEPTH] > row[WELL_DEPTH] for row in rows
            ),
        },
    }


def main():
    parser = argparse.ArgumentParser(description="Профиль качества данных и группировок для T02 в JSON")
    parser.add_argument("file", nargs="?", default=DEFAULT_BOOK, help="путь к Excel-файлу")
    args = parser.parse_args()
    try:
        result = profile(args.file)
    except (InputError, OSError) as exc:
        parser.exit(2, f"Ошибка входных данных: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
