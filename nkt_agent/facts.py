"""Прочитать фактические коды из книги, без обучения и предсказаний."""
import argparse
import json

from .analysis import DEFAULT_BOOK, TARGET, WELL, InputError, blank, file_hash, read_book
from .data_research import RECORD_ID
from .validation import identifier_column


def read_facts(path=DEFAULT_BOOK, *, record_ids=None, limit=20):
    if limit is not None and limit < 1:
        raise InputError('Лимит должен быть положительным')
    before = file_hash(path)
    headers, rows, _ = read_book(path)
    if before != file_hash(path):
        raise InputError('Книга изменилась во время чтения')
    index = {name: i for i, name in enumerate(headers)}
    ids = identifier_column(rows, index, RECORD_ID)
    wells = identifier_column(rows, index, WELL)
    if len(set(ids)) != len(ids):
        raise InputError(f'В столбце «{RECORD_ID}» есть повторяющиеся коды записей')
    requested = set(record_ids or [])
    missing = requested - set(ids)
    if missing:
        raise InputError('Не найдены коды записей: ' + ', '.join(sorted(missing)))
    selected = [i for i, value in enumerate(ids) if not requested or value in requested]
    if limit is not None:
        selected = selected[:limit]
    records = []
    for i in selected:
        value = rows[i][index[TARGET]]
        records.append({'record_id': ids[i], 'well': wells[i],
                        'fact': None if blank(value) else int(value),
                        'status': 'нет значения в книге' if blank(value) else 'значение из книги'})
    return {'mode': 'фактические данные из книги; не предсказание',
            'source_sha256': before, 'target_column': TARGET, 'records': records,
            'note': 'Пустое значение означает отсутствие метки, а не класс 0 или 1. Формулы читаются по сохранённому значению Excel; отсутствие кеша отображается как пропуск. Смысл кодов и время осмотра требуют подтверждения.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', nargs='?', default=DEFAULT_BOOK, help='совместимая Excel-книга')
    parser.add_argument('--record-id', action='append', dest='record_ids')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--limit', type=int)
    group.add_argument('--all', action='store_true')
    args = parser.parse_args()
    limit = None if args.all else (args.limit if args.limit is not None else (len(args.record_ids) if args.record_ids else 20))
    try:
        print(json.dumps(read_facts(args.file, record_ids=args.record_ids, limit=limit), ensure_ascii=False, indent=2, allow_nan=False))
    except (InputError, OSError, ValueError) as exc:
        parser.exit(2, f'Ошибка: {exc}\n')


if __name__ == '__main__':
    main()
