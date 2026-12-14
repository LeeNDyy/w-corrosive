"""Защищённый HTTP-сервер веб-приложения; загруженная книга не сохраняется на диск."""
from collections import deque
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import ipaddress
import json
import os
from pathlib import Path
import re
from statistics import median
import sys
import threading
import time
from urllib.parse import parse_qs, unquote, urlsplit
from zipfile import ZipFile

from openpyxl import load_workbook
from openpyxl.utils.cell import column_index_from_string
from openpyxl.xml.functions import iterparse

from . import web_model_client
from .analysis import FIELD, InputError, TARGET, WELL
from .features import FEATURE_COLUMNS
from .physics import PHYSICS_INPUT_COLUMNS, physical_rate_band
from .thinning import CRITICAL_THINNING_PERCENT, CRITICAL_THINNING_RATIO, critical_wall_limit, thinning_scenario
from .well_rate import LIQUID_RATE, WATER_CUT, ReferenceRates, numeric_cell

MAX_UPLOAD = 20 * 1024 * 1024
MAX_UNPACKED = 100 * 1024 * 1024
MAX_ZIP_ENTRIES = 200
MAX_ROWS = 10000
MAX_COLUMNS = 200
SOCKET_READ_TIMEOUT_SEC = 30
WALL = 'Толщина стенки НКТ, мм'
RECORD = '№'
HORIZONS = (90, 180, 365)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
WEB_DIST = (PROJECT_ROOT / 'web' / 'dist').resolve()
DEFAULT_WORKBOOK_PATH = PROJECT_ROOT / 'input-data' / 'NKT case.xlsx'

_DEFAULT_LOCK = threading.Lock()
_DEFAULT_CACHE = {
    'key': None,
    'bytes': None,
    'catalog_json': None,
    'classify': {},
}

# Запрещённые служебные и чувствительные префиксы/суффиксы
BLOCKED_PREFIXES = ('/docs', '/redoc', '/openapi', '/swagger', '/admin', '/debug', '/metrics', '/status')
BLOCKED_EXTENSIONS = ('.map', '.py', '.pyc', '.env', '.ckpt', '.sh', '.yaml', '.yml', '.md', '.txt', '.log')
STATIC_CACHE_PREFIXES = ('/assets/', '/fonts/')
STATIC_CACHE_EXTENSIONS = ('.webp', '.jpg', '.jpeg', '.png', '.woff2', '.svg', '.ico')

CSP_HEADER = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'; "
    "form-action 'self'"
)


class SlidingWindowLimiter:
    """Потокобезопасный per-IP rate limiter с автоочисткой неактивных ключей."""

    def __init__(self, limit, window_sec=60, max_keys=4096):
        self.limit = limit
        self.window_sec = window_sec
        self.max_keys = max_keys
        self._lock = threading.Lock()
        self._hits = {}

    def allow(self, key):
        now = time.monotonic()
        cutoff = now - self.window_sec
        with self._lock:
            if len(self._hits) >= self.max_keys and key not in self._hits:
                stale = [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]
                for k in stale:
                    del self._hits[k]
                if len(self._hits) >= self.max_keys:
                    oldest = min(self._hits, key=lambda k: self._hits[k][-1] if self._hits[k] else 0.0)
                    del self._hits[oldest]
            q = self._hits.setdefault(key, deque())
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.limit:
                retry_after = max(1, int(self.window_sec - (now - q[0])) + 1)
                return False, retry_after
            q.append(now)
            return True, 0

    def reset(self):
        with self._lock:
            self._hits.clear()


STATIC_LIMITER = SlidingWindowLimiter(limit=int(os.environ.get('NKT_RATE_STATIC_RPM', '300')), window_sec=60)
CATALOG_LIMITER = SlidingWindowLimiter(limit=int(os.environ.get('NKT_RATE_CATALOG_RPM', '20')), window_sec=60)
CLASSIFY_LIMITER = SlidingWindowLimiter(limit=int(os.environ.get('NKT_RATE_CLASSIFY_RPM', '20')), window_sec=60)
CATALOG_SEMAPHORE = threading.BoundedSemaphore(int(os.environ.get('NKT_MAX_CONCURRENT_CATALOG', '4')))
CLASSIFY_SEMAPHORE = threading.BoundedSemaphore(int(os.environ.get('NKT_MAX_CONCURRENT_CLASSIFY', '4')))


def _is_trusted_proxy(ip_str):
    try:
        addr = ipaddress.ip_address(ip_str)
        return addr.is_loopback or addr.is_private
    except ValueError:
        return False


def _validate_zip_archive(content):
    """Проверить сигнатуру ZIP, лимит файлов, отсутствие path traversal и zip-бомбы."""
    if not isinstance(content, (bytes, bytearray)) or len(content) < 4 or content[:4] != b'PK\x03\x04':
        raise InputError('Файл должен быть корректной книгой Excel (.xlsx)')
    with ZipFile(BytesIO(content)) as archive:
        entries = archive.infolist()
        if not entries or len(entries) > MAX_ZIP_ENTRIES:
            raise InputError('Архив книги содержит недопустимое число файлов')
        total_unpacked = 0
        for item in entries:
            name = item.filename
            if name.startswith('/') or name.startswith('\\') or '..' in name.replace('\\', '/').split('/'):
                raise InputError('Обнаружен недопустимый путь внутри архива книги')
            total_unpacked += item.file_size
            if total_unpacked > MAX_UNPACKED:
                raise InputError('Распакованная книга слишком велика')
        validate_sheet_xml(archive)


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
        _validate_zip_archive(content)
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
            physics_columns = {
                name: headers.index(name)
                for name in PHYSICS_INPUT_COLUMNS
                if headers.count(name) == 1
            }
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
                item = {
                    'row': row_number,
                    'record': str(row[i]) if row[i] is not None else 'не указан',
                    'well': code,
                    'thickness': value if value is not None and value > 0 else None,
                    'raw': str(raw) if raw is not None else '',
                    'liquidRate': liquid_rate if liquid_rate is not None and liquid_rate >= 0 else None,
                    'waterCut': water_cut if water_cut is not None and 0 <= water_cut <= 100 else None,
                    'corrosionObserved': bool(corrosion) if corrosion in (0, 1) else None,
                    'recordedRate': references.recorded_rate(row),
                }
                for key, column in extra_columns.items():
                    item[key] = str(row[column]).strip() if row[column] is not None else None
                phys_values = {name: row[column] for name, column in physics_columns.items()}
                matches.append((item, references.values(row), phys_values))
            reference_wells = {row[0] for row in references.rows}
            scales_by_well = {None: references.scales()} if matches else {}
            result = []
            for item, features, phys_values in matches:
                rates = ()
                rate_model = 'analogues'
                phys_details = None
                code = item['well']
                if item['thickness'] is not None:
                    phys_rates, phys_details = physical_rate_band(phys_values)
                    if phys_rates:
                        rates = phys_rates
                        rate_model = 'physics_dwm'
                    elif code:
                        key = code if code in reference_wells else None
                        if key not in scales_by_well:
                            scales_by_well[key] = references.scales(key)
                        rates = references.nearby_rates(features, scales_by_well[key], code)
                item['forecast'] = automatic_scenario(
                    item['thickness'],
                    rates,
                    rate_model=rate_model,
                    physics=phys_details,
                )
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
        _validate_zip_archive(content)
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
                raise InputError('В книге отсутствуют обязательные столбцы признаков для классификации')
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


def automatic_scenario(
    thickness,
    rates,
    critical_ratio=CRITICAL_THINNING_RATIO,
    *,
    rate_model='analogues',
    physics=None,
):
    if thickness is None or not rates:
        return None
    rate = median(rates)
    limit = critical_wall_limit(thickness, critical_ratio)
    results = [thinning_scenario(thickness, limit, rate, days) for days in HORIZONS]
    payload = {
        'current': thickness,
        'rate': rate,
        'limit': limit,
        'criticalThinningPercent': round(critical_ratio * 100, 2) if critical_ratio != CRITICAL_THINNING_RATIO else CRITICAL_THINNING_PERCENT,
        'daysToLimit': results[0]['days_to_limit'],
        'referenceRates': rates,
        'rateModel': rate_model,
        'result': {'scenarios': results, 'crossing_date': None},
    }
    if physics is not None:
        payload['physics'] = physics
    return payload


def _default_workbook_path():
    custom = os.environ.get('NKT_DEFAULT_WORKBOOK', '').strip()
    return Path(custom) if custom else DEFAULT_WORKBOOK_PATH


def _load_default_workbook():
    """Вернуть (cache_key, name, bytes) демонстрационной книги или None, если файла нет."""
    path = _default_workbook_path()
    try:
        st = path.stat()
    except OSError:
        return None
    if not path.is_file() or st.st_size <= 0 or st.st_size > MAX_UPLOAD:
        return None
    key = (str(path.resolve()), st.st_mtime_ns, st.st_size)
    with _DEFAULT_LOCK:
        if _DEFAULT_CACHE['key'] == key and _DEFAULT_CACHE['bytes'] is not None:
            return key, path.name, _DEFAULT_CACHE['bytes']
    try:
        content = path.read_bytes()
    except OSError:
        return None
    with _DEFAULT_LOCK:
        if _DEFAULT_CACHE['key'] != key:
            _DEFAULT_CACHE['key'] = key
            _DEFAULT_CACHE['bytes'] = content
            _DEFAULT_CACHE['catalog_json'] = None
            _DEFAULT_CACHE['classify'] = {}
    return key, path.name, content


def get_default_catalog_json():
    """Вернуть предсериализованный JSON каталога по умолчанию из памяти (кэш на время работы сервера)."""
    loaded = _load_default_workbook()
    if loaded is None:
        return None
    key, name, content = loaded
    with _DEFAULT_LOCK:
        if _DEFAULT_CACHE['key'] == key and _DEFAULT_CACHE['catalog_json'] is not None:
            return _DEFAULT_CACHE['catalog_json']
    records = search_book(content, None)
    payload = json.dumps(
        {'name': name, 'size': len(content), 'records': records},
        ensure_ascii=False,
        allow_nan=False,
    ).encode('utf-8')
    with _DEFAULT_LOCK:
        if _DEFAULT_CACHE['key'] == key:
            _DEFAULT_CACHE['catalog_json'] = payload
    return payload


def get_cached_default_classification(row_number):
    """Быстрая проверка кэша TabPFN v2 для строки демонстрационной книги."""
    loaded = _load_default_workbook()
    if loaded is None:
        return None
    key = loaded[0]
    with _DEFAULT_LOCK:
        if _DEFAULT_CACHE['key'] == key:
            return _DEFAULT_CACHE['classify'].get(row_number)
    return None


def classify_default_book(row_number):
    """Классифицировать строку из демонстрационной книги с кэшированием по номеру строки."""
    if not isinstance(row_number, int) or row_number < 2 or row_number > MAX_ROWS:
        raise InputError('Выберите допустимую строку книги')
    loaded = _load_default_workbook()
    if loaded is None:
        raise InputError('Демонстрационная книга недоступна на сервере')
    key, _, content = loaded
    with _DEFAULT_LOCK:
        if _DEFAULT_CACHE['key'] == key and row_number in _DEFAULT_CACHE['classify']:
            return _DEFAULT_CACHE['classify'][row_number]
    result = classify_book(content, row_number)
    with _DEFAULT_LOCK:
        if _DEFAULT_CACHE['key'] == key:
            _DEFAULT_CACHE['classify'][row_number] = result
    return result


def reset_default_cache():
    with _DEFAULT_LOCK:
        _DEFAULT_CACHE['key'] = None
        _DEFAULT_CACHE['bytes'] = None
        _DEFAULT_CACHE['catalog_json'] = None
        _DEFAULT_CACHE['classify'] = {}


def _warmup_default_catalog():
    try:
        payload = get_default_catalog_json()
        if payload is None:
            print(f'Default workbook not found or unreadable: {_default_workbook_path()}', file=sys.stderr, flush=True)
        else:
            print(f'Default workbook cached in memory ({len(payload)} bytes JSON)', flush=True)
    except Exception as exc:
        print('Default catalog warmup skipped:', exc, file=sys.stderr, flush=True)


def _allowed_post_pairs():
    pairs = {
        ('127.0.0.1:8765', 'http://127.0.0.1:8765'),
        ('localhost:8765', 'http://localhost:8765'),
    }
    raw = os.environ.get('NKT_ALLOWED_ORIGINS', '')
    for item in raw.split(','):
        origin = item.strip().rstrip('/')
        if not origin:
            continue
        parsed = urlsplit(origin)
        if parsed.scheme in ('http', 'https') and parsed.netloc:
            pairs.add((parsed.netloc, f'{parsed.scheme}://{parsed.netloc}'))
    return pairs


def _is_safe_static_request(raw_path):
    """Проверить GET-путь на path traversal, скрытые файлы и служебные эндпоинты."""
    decoded = unquote(urlsplit(raw_path).path)
    if '\x00' in decoded or '\\' in decoded:
        return False
    lower = decoded.lower()
    if any(lower == p or lower.startswith(p + '/') or lower.startswith(p + '.') for p in BLOCKED_PREFIXES):
        return False
    if any(lower.endswith(ext) for ext in BLOCKED_EXTENSIONS):
        return False
    segments = [seg for seg in decoded.split('/') if seg]
    if any(seg.startswith('.') or seg in ('..', '.') for seg in segments):
        return False
    if not segments:
        target = (WEB_DIST / 'index.html').resolve()
    else:
        target = (WEB_DIST / Path(*segments)).resolve()
    try:
        target.relative_to(WEB_DIST)
    except ValueError:
        return False
    return target.is_file()


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        '.webp': 'image/webp',
        '.woff2': 'font/woff2',
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIST), **kwargs)

    def setup(self):
        super().setup()
        if hasattr(self, 'request') and self.request is not None:
            self.request.settimeout(SOCKET_READ_TIMEOUT_SEC)

    def version_string(self):
        return ''

    def send_header(self, keyword, value):
        if keyword.lower() == 'server':
            return
        super().send_header(keyword, value)

    def _client_ip(self):
        peer = self.client_address[0] if getattr(self, 'client_address', None) else '127.0.0.1'
        if _is_trusted_proxy(peer):
            forwarded = self.headers.get('X-Forwarded-For', '')
            if forwarded:
                first = forwarded.split(',')[0].strip()
                if first:
                    return first
            real_ip = self.headers.get('X-Real-IP', '').strip()
            if real_ip:
                return real_ip
        return peer

    def end_headers(self):
        req_path = urlsplit(getattr(self, 'path', '/')).path.lower()
        is_immutable_static = (
            any(req_path.startswith(p) for p in STATIC_CACHE_PREFIXES)
            or any(req_path.endswith(ext) for ext in STATIC_CACHE_EXTENSIONS)
        )
        if req_path == '/api/default-catalog':
            cache_control = 'public, max-age=300'
        elif is_immutable_static:
            cache_control = 'public, max-age=86400'
        else:
            cache_control = 'no-store'
        self.send_header('Cache-Control', cache_control)
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'strict-origin-when-cross-origin')
        self.send_header('Permissions-Policy', 'camera=(), microphone=(), geolocation=(), payment=()')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Security-Policy', CSP_HEADER)
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)
        return None

    def send_error(self, code, message=None, explain=None):
        """Отдавать строго нейтральный ответ без HTML-шаблонов, версий и внутренних путей."""
        neutral = {
            400: 'Некорректный запрос',
            403: 'Доступ запрещён',
            404: 'Ресурс не найден',
            405: 'Метод не поддерживается',
            413: 'Превышен максимальный размер файла',
            429: 'Слишком много запросов. Повторите попытку позже.',
            500: 'Внутренняя ошибка сервиса',
            503: 'Сервис временно перегружен. Повторите попытку через несколько секунд.',
        }
        payload = json.dumps({'error': neutral.get(code, 'Ошибка запроса')}, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(payload)

    def do_GET(self):
        allowed, retry_after = STATIC_LIMITER.allow(self._client_ip())
        if not allowed:
            self.respond(429, {'error': 'Слишком много запросов. Повторите попытку позже.'}, retry_after=retry_after)
            return
        if urlsplit(self.path).path == '/api/default-catalog':
            try:
                body = get_default_catalog_json()
            except Exception:
                print('Unhandled server error in GET /api/default-catalog', file=sys.stderr, flush=True)
                self.send_error(500)
                return
            if body is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if not _is_safe_static_request(self.path):
            self.send_error(404)
            return
        super().do_GET()

    def do_HEAD(self):
        allowed, retry_after = STATIC_LIMITER.allow(self._client_ip())
        if not allowed:
            self.send_error(429)
            return
        if urlsplit(self.path).path == '/api/default-catalog':
            try:
                body = get_default_catalog_json()
            except Exception:
                self.send_error(500)
                return
            if body is None:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            return
        if not _is_safe_static_request(self.path):
            self.send_error(404)
            return
        super().do_HEAD()

    def do_PUT(self):
        self.send_error(405)

    def do_DELETE(self):
        self.send_error(405)

    def do_PATCH(self):
        self.send_error(405)

    def do_OPTIONS(self):
        self.send_error(405)

    def do_TRACE(self):
        self.send_error(405)

    def do_POST(self):
        host = self.headers.get('Host', '')
        origin = self.headers.get('Origin')
        if (host, origin) not in _allowed_post_pairs():
            self.send_error(403)
            return

        path = urlsplit(self.path)
        if path.path not in ('/api/catalog', '/api/classify', '/api/default-classify'):
            self.send_error(404)
            return

        client_ip = self._client_ip()
        if path.path == '/api/default-classify':
            raw_row = parse_qs(path.query).get('row', [''])[0]
            if not re.fullmatch(r'[1-9][0-9]{0,4}', raw_row):
                self.respond(400, {'error': 'Выберите допустимую строку книги'})
                return
            row_number = int(raw_row)
            cached = get_cached_default_classification(row_number)
            if cached is not None:
                allowed, retry_after = STATIC_LIMITER.allow(client_ip)
                if not allowed:
                    self.respond(429, {'error': 'Слишком много запросов. Подождите несколько секунд.'}, retry_after=retry_after)
                    return
                self.respond(200, cached)
                return
            allowed, retry_after = CLASSIFY_LIMITER.allow(client_ip)
            if not allowed:
                self.respond(429, {'error': 'Слишком много запросов. Подождите несколько секунд.'}, retry_after=retry_after)
                return
            if not CLASSIFY_SEMAPHORE.acquire(blocking=False):
                self.respond(503, {'error': 'Сервис обрабатывает другие запросы. Повторите через несколько секунд.'}, retry_after=5)
                return
            try:
                result = classify_default_book(row_number)
                self.respond(200, result)
            except InputError as exc:
                self.respond(400, {'error': str(exc)})
            except Exception:
                print('Unhandled server error in POST /api/default-classify', file=sys.stderr, flush=True)
                self.respond(500, {'error': 'Внутренняя ошибка сервиса. Повторите попытку позже.'})
            finally:
                CLASSIFY_SEMAPHORE.release()
            return

        limiter = CATALOG_LIMITER if path.path == '/api/catalog' else CLASSIFY_LIMITER
        allowed, retry_after = limiter.allow(client_ip)
        if not allowed:
            self.respond(429, {'error': 'Слишком много запросов. Подождите несколько секунд.'}, retry_after=retry_after)
            return

        sem = CATALOG_SEMAPHORE if path.path == '/api/catalog' else CLASSIFY_SEMAPHORE
        if not sem.acquire(blocking=False):
            self.respond(503, {'error': 'Сервис обрабатывает другие запросы. Повторите через несколько секунд.'}, retry_after=5)
            return

        try:
            try:
                size = int(self.headers.get('Content-Length', '0'))
            except ValueError:
                raise InputError('Некорректный заголовок размера запроса')
            if size <= 0:
                raise InputError('Размер запроса должен быть больше 0 байт')
            if size > MAX_UPLOAD:
                self.respond(413, {'error': 'Размер файла превышает лимит 20 МБ'})
                return
            if self.headers.get_content_type() != 'application/octet-stream':
                raise InputError('Ожидается файл XLSX')
            content = self.rfile.read(size)
            if len(content) != size:
                raise InputError('Файл передан не полностью')

            if path.path == '/api/catalog':
                result = {'records': search_book(content, None)}
            else:
                raw_row = parse_qs(path.query).get('row', [''])[0]
                if not re.fullmatch(r'[1-9][0-9]{0,4}', raw_row):
                    raise InputError('Выберите допустимую строку книги')
                result = classify_book(content, int(raw_row))
            self.respond(200, result)
        except InputError as exc:
            self.respond(400, {'error': str(exc)})
        except Exception:
            print('Unhandled server error in POST', path.path, file=sys.stderr, flush=True)
            self.respond(500, {'error': 'Внутренняя ошибка сервиса. Повторите попытку позже.'})
        finally:
            sem.release()

    def respond(self, status, data, *, retry_after=None):
        body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        if retry_after is not None:
            self.send_header('Retry-After', str(retry_after))
        self.end_headers()
        self.wfile.write(body)


def main():
    print('Откройте http://127.0.0.1:8765/')
    threading.Thread(target=_warmup_default_catalog, daemon=True).start()
    server = ThreadingHTTPServer((os.environ.get('NKT_WEB_HOST', '127.0.0.1'), 8765), Handler)
    server.daemon_threads = True
    server.serve_forever()


if __name__ == '__main__':
    main()
