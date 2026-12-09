"""Локальный сервер веб-прототипа; загруженная книга не сохраняется."""
from datetime import date, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import re
from math import isfinite
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile, BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.cell import column_index_from_string
from openpyxl.xml.functions import iterparse
from .analysis import InputError, WELL
from .thinning import thinning_scenario

MAX_UPLOAD = 20 * 1024 * 1024
MAX_UNPACKED = 100 * 1024 * 1024
MAX_ROWS = 10000
MAX_COLUMNS = 200
WALL = 'Толщина стенки НКТ, мм'
RECORD = '№'


def validate_sheet_xml(archive):
    """Проверить реальные координаты до итерации openpyxl, включая неверный dimension."""
    for item in archive.infolist():
        if not item.filename.endswith('.xml'):
            continue
        row_count = 0
        with archive.open(item) as source:
            is_sheet = None
            for event, element in iterparse(source, events=('start', 'end')):
                if is_sheet is None:
                    is_sheet = element.tag.rsplit('}', 1)[-1] == 'worksheet'
                if event == 'start':
                    continue
                if not is_sheet:
                    element.clear()
                    continue
                tag = element.tag.rsplit('}', 1)[-1]
                if tag == 'row':
                    row_count += 1
                    number = element.get('r', '')
                    if row_count > MAX_ROWS or not number.isdigit() or len(number) > 5 or int(number) > MAX_ROWS:
                        raise InputError('Лист превышает предел в 10000 строк')
                elif tag in ('c', 'dimension'):
                    reference = element.get('r' if tag == 'c' else 'ref', '')
                    for coordinate in reference.split(':'):
                        match = re.fullmatch(r'([A-Z]{1,3})([1-9][0-9]{0,4})', coordinate)
                        if not match or column_index_from_string(match.group(1)) > MAX_COLUMNS or int(match.group(2)) > MAX_ROWS:
                            raise InputError('Лист превышает предел в 10000 строк или 200 столбцов')
                element.clear()


def search_book(content, well):
    if not well.strip():
        raise InputError('Укажите код скважины')
    try:
        with ZipFile(BytesIO(content)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_UNPACKED:
                raise InputError('Распакованная книга слишком велика')
            validate_sheet_xml(archive)
        book = load_workbook(BytesIO(content), read_only=True, data_only=True, keep_links=False)
        try:
            if 'данные' not in book.sheetnames:
                raise InputError('В книге отсутствует лист «данные»')
            sheet = book['данные']
            if sheet.max_row is None or sheet.max_column is None or sheet.max_row > MAX_ROWS or sheet.max_column > MAX_COLUMNS:
                raise InputError('Лист превышает предел в 10000 строк или 200 столбцов')
            rows = sheet.iter_rows(values_only=True, max_row=sheet.max_row, max_col=sheet.max_column)
            headers = next(rows, ())
            if any(headers.count(name) != 1 for name in (RECORD, WELL, WALL)):
                raise InputError('Нужны уникальные столбцы «№», «Cкважина» и «Толщина стенки НКТ, мм»')
            i, w, t = (headers.index(name) for name in (RECORD, WELL, WALL))
            result = []
            for row_number, row in enumerate(rows, 2):
                if len(row) <= max(i, w, t) or str(row[w]).strip() != well.strip():
                    continue
                raw = row[t]
                value = None
                if not isinstance(raw, bool):
                    try:
                        value = float(str(raw).strip().replace(',', '.'))
                        if not isfinite(value) or value <= 0:
                            value = None
                    except (ValueError, TypeError):
                        pass
                result.append({'row': row_number, 'record': str(row[i]) if row[i] is not None else 'не указан',
                               'thickness': value, 'raw': str(raw) if raw is not None else ''})
            return result
        finally:
            book.close()
    except InputError:
        raise
    except Exception as exc:
        raise InputError('Не удалось прочитать книгу XLSX. Проверьте формат и содержимое файла') from exc


def scenario(payload):
    if not isinstance(payload, dict):
        raise InputError('Ожидается объект с параметрами расчёта')
    try:
        current, limit, rate = (float(payload[k]) for k in ('current', 'limit', 'rate'))
        results = [thinning_scenario(current, limit, rate, days) for days in (90, 180, 365)]
        crossing = results[0]['days_to_limit']
        crossing_date = None
        if payload.get('date'):
            start = date.fromisoformat(payload['date'])
            if crossing is not None:
                try:
                    crossing_date = (start + timedelta(days=round(crossing))).isoformat()
                except OverflowError:
                    pass
        return {'scenarios': results, 'crossing_date': crossing_date}
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise InputError('Проверьте толщину, порог, скорость и дату: нужны допустимые числовые значения') from exc


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(Path(__file__).resolve().parent.parent / 'web' / 'dist'), **kwargs)

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        super().end_headers()

    def do_POST(self):
        host = self.headers.get('Host', '')
        if host not in ('127.0.0.1:8765', 'localhost:8765') or self.headers.get('Origin') not in (f'http://{host}',):
            self.send_error(403)
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if size <= 0 or size > MAX_UPLOAD:
                raise InputError('Размер запроса должен быть от 1 байта до 20 МБ')
            content = self.rfile.read(size)
            path = urlsplit(self.path)
            if path.path == '/api/search':
                if self.headers.get_content_type() != 'application/octet-stream':
                    raise InputError('Ожидается файл XLSX')
                result = {'records': search_book(content, parse_qs(path.query).get('well', [''])[0])}
            elif path.path == '/api/scenario':
                if self.headers.get_content_type() != 'application/json':
                    raise InputError('Ожидаются параметры расчёта')
                result = scenario(json.loads(content))
            else:
                self.send_error(404)
                return
            self.respond(200, result)
        except (InputError, ValueError, json.JSONDecodeError) as exc:
            self.respond(400, {'error': str(exc)})

    def respond(self, status, data):
        body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    print('Откройте http://127.0.0.1:8765/')
    ThreadingHTTPServer(('127.0.0.1', 8765), Handler).serve_forever()


if __name__ == '__main__':
    main()
