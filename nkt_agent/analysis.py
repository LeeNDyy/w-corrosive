"""Проверка и обзор данных без преобразования исходной книги."""
from collections import Counter
from hashlib import sha256
from pathlib import Path

from openpyxl import load_workbook

DEFAULT_BOOK = "input-data/NKT case.xlsx"
DATA = "данные"
DICTIONARY = "описание_параметров"
TARGET = "Факты выявления коррозии НКТ на скважине"
SPEED = "Зафиксированная скорость коррозии, мм/год"
WELL = "Cкважина"  # Латинская C как в исходной книге.
FIELD = "Месторождение"
CONFIDENCE = "Степень достоверности данных по повреждениям"
DAMAGED_STRENGTH = "Группа прочности поврежденной НКТ"
REQUIRED = {TARGET, SPEED, WELL, FIELD, CONFIDENCE, DAMAGED_STRENGTH}
DICT_HEADERS = ("параметр", "роль", "тип", "единица", "описание")


class InputError(ValueError):
    """Входная книга не соответствует ожидаемой схеме."""


def blank(value):
    return value is None or (isinstance(value, str) and not value.strip())


def file_hash(path):
    digest = sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_book(path, *, required=REQUIRED):
    path = Path(path)
    if not path.is_file():
        raise InputError(f"Файл не найден: {path}")
    try:
        book = load_workbook(path, read_only=True, data_only=True)
        try:
            missing = {DATA, DICTIONARY} - set(book.sheetnames)
            if missing:
                raise InputError("Отсутствуют листы: " + ", ".join(sorted(missing)))
            raw = list(book[DATA].values)
            dictionary = list(book[DICTIONARY].values)
        finally:
            book.close()
    except InputError:
        raise
    except Exception as exc:
        raise InputError(f"Не удалось прочитать Excel: {exc}") from exc
    if not raw or not dictionary:
        raise InputError("Лист данных или словаря пуст")
    headers = list(raw[0])
    if any(not isinstance(h, str) or blank(h) for h in headers) or len(set(headers)) != len(headers):
        raise InputError("Пустые, нестроковые или повторяющиеся заголовки данных")
    missing = required - set(headers)
    if missing:
        raise InputError("Нет обязательных столбцов: " + ", ".join(sorted(missing)))
    if tuple(dictionary[0][:5]) != DICT_HEADERS:
        raise InputError("Заголовки словаря не соответствуют ожидаемым: " + ", ".join(DICT_HEADERS))
    entries = [row for row in dictionary[1:] if any(not blank(x) for x in row)]
    names = [row[0] for row in entries]
    if any(not isinstance(name, str) or blank(name) for name in names) or len(names) != len(set(names)):
        raise InputError("Пустые, нестроковые или повторяющиеся параметры словаря")
    if names != headers:
        raise InputError("Параметры словаря не совпадают с заголовками данных по составу и порядку")
    rows = [row for row in raw[1:] if any(not blank(x) for x in row)]
    if not rows:
        raise InputError("Нет записей на листе данных")
    if TARGET in required:
        target_index = headers.index(TARGET)
        bad = [value for row in rows if not blank(value := row[target_index]) and (isinstance(value, bool) or value not in (0, 1))]
        if bad:
            raise InputError(f"Целевой класс должен быть 0 или 1; некорректных значений: {len(bad)}")
    return headers, rows, entries


def type_name(value):
    if isinstance(value, bool):
        return "логический"
    if isinstance(value, (int, float)):
        return "число"
    if isinstance(value, str):
        return "текст"
    return type(value).__name__


def display_counts(values):
    counts = Counter("пропуск" if blank(v) else str(v) for v in values)
    return "; ".join(f"{key}: {value}" for key, value in sorted(counts.items()))


def report(path):
    headers, rows, dictionary = read_book(path)
    index = {name: i for i, name in enumerate(headers)}
    n = len(rows)
    lines = [f"Файл: {Path(path)}", f"SHA-256: {file_hash(path)}", f"Листы: {DATA}, {DICTIONARY}",
             f"Записей: {n}; столбцов: {len(headers)}; параметров словаря: {len(dictionary)}",
             "\nСтолбцы: типы фактических значений; пропуски; роль, тип, единицы и описание из словаря:"]
    for i, (name, entry) in enumerate(zip(headers, dictionary)):
        values = [row[i] for row in rows]
        missing = sum(blank(v) for v in values)
        types = display_counts(type_name(v) for v in values if not blank(v)) or "нет значений"
        details = " | ".join(str(v) if not blank(v) else "не указано" for v in entry[1:5])
        lines.append(f"- {name}: {types}; пропуски {missing}/{n} ({missing / n:.1%}); {details}")
    lines.append("\nЦелевые переменные:")
    lines.append(f"- Факт коррозии (0/1): {display_counts(row[index[TARGET]] for row in rows)}")
    speeds = [row[index[SPEED]] for row in rows if not blank(row[index[SPEED]])]
    numeric = [v for v in speeds if isinstance(v, (int, float)) and not isinstance(v, bool)]
    lines.append(f"- Скорость, мм/год: заполнено {len(speeds)}/{n}, пропусков {n-len(speeds)}; числовых {len(numeric)}")
    if numeric:
        lines.append(f"  Диапазон числовых значений: {min(numeric):g}–{max(numeric):g} мм/год")
    if len(speeds) != len(numeric):
        lines.append("  ВНИМАНИЕ: встречаются нечисловые значения скорости; требуется проверка.")
    wells = Counter(row[index[WELL]] for row in rows if not blank(row[index[WELL]]))
    fields = Counter(row[index[FIELD]] for row in rows if not blank(row[index[FIELD]]))
    lines.append(f"\nГруппировка: кодов скважин {len(wells)}, повторяющихся кодов {sum(v > 1 for v in wells.values())}, пропусков {sum(blank(row[index[WELL]]) for row in rows)}; месторождений {len(fields)}, максимальная группа {max(fields.values(), default=0)} записей.")
    lines.append("\nДиагностика потенциальной утечки:")
    for label in (0, 1):
        subset = [r for r in rows if r[index[TARGET]] == label]
        strength = sum(not blank(r[index[DAMAGED_STRENGTH]]) for r in subset)
        confidence = display_counts(r[index[CONFIDENCE]] for r in subset) or "нет записей"
        speed = sum(not blank(r[index[SPEED]]) for r in subset)
        lines.append(f"- Класс {label}: {len(subset)} записей; заполненная группа прочности повреждённой НКТ {strength}; достоверность: {confidence}; заполненная скорость {speed}.")
    lines.extend(["", "Ограничения: модели, оценки качества и прогнозы ещё не построены; классификация и регрессия запланированы в следующих тикетах.",
                  "Метка относится к последней проверке; даты события, наблюдений и координаты дефекта не подтверждены. Наработка не является календарной датой.",
                  "Достоверность, группа прочности повреждённой НКТ, тип повреждения, отказы за весь период и скорость могут содержать сведения после события; их доступность надо проверить до включения в признаки.",
                  "Пропущенная скорость не равна нулю; регрессия по заполненным значениям может быть смещена. Повторные коды скважин нужно группировать при проверке моделей.",
                  "Словарь и единицы приведены как в источнике; их корректность, метод измерения и возможность прогноза на 3, 6 и 12 месяцев не подтверждены.",
                  "Формулы читаются по сохранённым в Excel значениям: отсутствующий кеш воспринимается как пропуск."])
    return "\n".join(lines)
