"""Локальный сервер веб-прототипа; загруженная книга не сохраняется."""
from datetime import date, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import os
import re
from pathlib import Path
from statistics import median
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile, BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.cell import column_index_from_string
from openpyxl.xml.functions import iterparse
from .analysis import FIELD, InputError, TARGET, WELL
from .thinning import thinning_scenario
from .well_rate import LIQUID_RATE, WATER_CUT, ReferenceRates, numeric_cell
from .features import FEATURE_COLUMNS
from . import web_model_client

MAX_UPLOAD = 20 * 1024 * 1024
MAX_UNPACKED = 100 * 1024 * 1024
MAX_ROWS = 10000
MAX_COLUMNS = 200
WALL = 'Толщина стенки НКТ, мм'
RECORD = '№'
HORIZONS = (90, 180, 365)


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


def search_book(content, well=None):
    if well is not None and not (well := well.strip()):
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
            liquid_column, water_column, corrosion_column = (
                headers.index(name) if headers.count(name) == 1 else None
                for name in (LIQUID_RATE, WATER_CUT, TARGET)
            )
            extra_columns = {key: headers.index(name) for key, name in (
                ('field', FIELD), ('diameter', 'Диаметр НКТ'), ('steel', 'марка стали'),
                ('depth', 'Глубина скважины, м'), ('operatingDays', 'ННО текущ., сут'),
                ('failureCount', 'Отказы за весь период, кол-во'),
            ) if headers.count(name) == 1}
            references = ReferenceRates(headers)
            matches = []
            for row_number, row in enumerate(rows, 2):
                code = str(row[w]).strip() if row[w] is not None else ''
                references.add(code, row)
                if (well is not None and code != well) or (not code and row[i] is None):
                    continue
                raw = row[t]
                value = numeric_cell(raw)
                liquid_rate = numeric_cell(row[liquid_column]) if liquid_column is not None else None
                water_cut = numeric_cell(row[water_column]) if water_column is not None else None
                corrosion = numeric_cell(row[corrosion_column]) if corrosion_column is not None else None
                item = {'row': row_number, 'record': str(row[i]) if row[i] is not None else 'не указан',
                               'well': code,
                               'thickness': value if value is not None and value > 0 else None,
                               'raw': str(raw) if raw is not None else '',
                               'liquidRate': liquid_rate if liquid_rate is not None and liquid_rate >= 0 else None,
                               'waterCut': water_cut if water_cut is not None and 0 <= water_cut <= 100 else None,
                               'corrosionObserved': bool(corrosion) if corrosion in (0, 1) else None,
                               'recordedRate': references.recorded_rate(row)}
                for key, column in extra_columns.items():
                    item[key] = str(row[column]).strip() if row[column] is not None else None
                matches.append((item, references.values(row)))
            reference_wells = {code for code, _, _ in references.rows}
            scales_by_well = {None: references.scales()} if matches else {}
            result = []
            for item, features in matches:
                rates = ()
                code = item['well']
                if code and item['thickness'] is not None:
                    key = code if code in reference_wells else None
                    if key not in scales_by_well:
                        scales_by_well[key] = references.scales(key)
                    rates = references.nearby_rates(features, scales_by_well[key], code)
                item['forecast'] = automatic_scenario(item['thickness'], rates)
                result.append(item)
            return result
        finally:
            book.close()
    except InputError:
        raise
    except Exception as exc:
        raise InputError('Не удалось прочитать книгу XLSX. Проверьте формат и содержимое файла') from exc


def classify_book(content, row_number):
    """Передать модели только признаки одной выбранной строки, без исхода."""
    if not isinstance(row_number, int) or row_number < 2 or row_number > MAX_ROWS:
        raise InputError('Выберите допустимую строку книги')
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
            if sheet.max_row is None or row_number > sheet.max_row or sheet.max_column is None or sheet.max_column > MAX_COLUMNS:
                raise InputError('Выбранная строка отсутствует или лист превышает лимит')
            headers = next(sheet.iter_rows(min_row=1, max_row=1, values_only=True))
            required = (*FEATURE_COLUMNS, WELL)
            if any(headers.count(name) != 1 for name in required):
                raise InputError('Для TabPFN нужны уникальные столбцы признаков T04 и код скважины. См. README.')
            row = next(sheet.iter_rows(min_row=row_number, max_row=row_number, values_only=True))
            well = row[headers.index(WELL)]
            if not isinstance(well, str) or not well.strip():
                raise InputError('Для классификации нужен непустой код скважины')
            values = [row[headers.index(name)] for name in FEATURE_COLUMNS]
            return web_model_client.classify(values, well)
        finally:
            book.close()
    except InputError:
        raise
    except Exception as exc:
        raise InputError('Не удалось прочитать выбранную строку XLSX для классификации') from exc


def automatic_scenario(thickness, rates):
    if thickness is None or not rates:
        return None
    rate = median(rates)
    results = [thinning_scenario(thickness, None, rate, days) for days in HORIZONS]
    return {'current': thickness, 'rate': rate, 'limit': None, 'referenceRates': rates,
            'result': {'scenarios': results, 'crossing_date': None}}


def scenario(payload):
    if not isinstance(payload, dict):
        raise InputError('Ожидается объект с параметрами расчёта')
    try:
        current, limit, rate = (float(payload[k]) for k in ('current', 'limit', 'rate'))
        results = [thinning_scenario(current, limit, rate, days) for days in HORIZONS]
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
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, '.webp': 'image/webp'}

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
            if path.path in ('/api/search', '/api/catalog'):
                if self.headers.get_content_type() != 'application/octet-stream':
                    raise InputError('Ожидается файл XLSX')
                well = parse_qs(path.query).get('well', [''])[0] if path.path == '/api/search' else None
                result = {'records': search_book(content, well)}
            elif path.path == '/api/classify':
                if self.headers.get_content_type() != 'application/octet-stream':
                    raise InputError('Ожидается файл XLSX')
                row_number = int(parse_qs(path.query).get('row', ['0'])[0])
                result = classify_book(content, row_number)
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
    ThreadingHTTPServer((os.environ.get('NKT_WEB_HOST', '127.0.0.1'), 8765), Handler).serve_forever()


if __name__ == '__main__':
    main()
