import unittest
from email.message import Message
from io import BytesIO
from unittest.mock import Mock, patch
from zipfile import ZipFile, ZIP_DEFLATED
from openpyxl import Workbook
from nkt_agent.analysis import SPEED, TARGET, InputError
from nkt_agent.web_server import (
    CATALOG_LIMITER,
    LIQUID_RATE,
    WATER_CUT,
    SlidingWindowLimiter,
    _is_safe_static_request,
    automatic_scenario,
    search_book,
)


def book(rows, extra_columns=()):
    wb = Workbook()
    ws = wb.active
    ws.title = 'данные'
    ws.append(['№', 'Cкважина', 'Толщина стенки НКТ, мм', *extra_columns])
    for row in rows:
        ws.append(row)
    stream = BytesIO()
    wb.save(stream)
    return stream.getvalue()


class WebTests(unittest.TestCase):
    def test_server_bind_defaults_to_loopback_and_can_be_configured(self):
        from nkt_agent.web_server import main
        for environment, expected in (({}, '127.0.0.1'), ({'NKT_WEB_HOST': '0.0.0.0'}, '0.0.0.0')):
            with self.subTest(environment=environment), patch.dict('os.environ', environment, clear=True), \
                    patch('nkt_agent.web_server.ThreadingHTTPServer') as server:
                main()
                self.assertEqual(server.call_args.args[0], (expected, 8765))
                server.return_value.serve_forever.assert_called_once()

    def test_post_restricts_host_and_origin_even_with_configurable_bind(self):
        from nkt_agent.web_server import Handler
        CATALOG_LIMITER.reset()
        cases = [
            ('127.0.0.1:8765', 'http://127.0.0.1:8765', True),
            ('localhost:8765', 'http://localhost:8765', True),
            ('evil.example:8765', 'http://evil.example:8765', False),
            ('127.0.0.1:8765', 'http://evil.example:8765', False),
            ('127.0.0.1:8765', None, False),
        ]
        for host, origin, allowed in cases:
            with self.subTest(host=host, origin=origin):
                handler = object.__new__(Handler)
                handler.client_address = ('127.0.0.1', 50000)
                handler.headers = Message()
                handler.headers['Host'] = host
                if origin is not None:
                    handler.headers['Origin'] = origin
                handler.headers['Content-Length'] = '4'
                handler.headers['Content-Type'] = 'application/octet-stream'
                handler.rfile = BytesIO(b'PK\x03\x04')
                handler.path = '/api/catalog'
                handler.send_error = Mock()
                handler.respond = Mock()
                with patch('nkt_agent.web_server.search_book', return_value=[]):
                    handler.do_POST()
                if allowed:
                    handler.respond.assert_called_once_with(200, {'records': []})
                    handler.send_error.assert_not_called()
                else:
                    handler.send_error.assert_called_once_with(403)
                    handler.respond.assert_not_called()

    def test_post_allows_configured_https_origin(self):
        from nkt_agent.web_server import Handler
        CATALOG_LIMITER.reset()
        with patch.dict('os.environ', {'NKT_ALLOWED_ORIGINS': 'https://w-nasos.duckdns.org'}, clear=False):
            for host, origin, allowed in (
                ('w-nasos.duckdns.org', 'https://w-nasos.duckdns.org', True),
                ('w-nasos.duckdns.org', 'http://w-nasos.duckdns.org', False),
                ('evil.example', 'https://evil.example', False),
            ):
                with self.subTest(host=host, origin=origin):
                    handler = object.__new__(Handler)
                    handler.client_address = ('127.0.0.1', 50000)
                    handler.headers = Message()
                    handler.headers['Host'] = host
                    handler.headers['Origin'] = origin
                    handler.headers['Content-Length'] = '4'
                    handler.headers['Content-Type'] = 'application/octet-stream'
                    handler.rfile = BytesIO(b'PK\x03\x04')
                    handler.path = '/api/catalog'
                    handler.send_error = Mock()
                    handler.respond = Mock()
                    with patch('nkt_agent.web_server.search_book', return_value=[]):
                        handler.do_POST()
                    if allowed:
                        handler.respond.assert_called_once_with(200, {'records': []})
                        handler.send_error.assert_not_called()
                    else:
                        handler.send_error.assert_called_once_with(403)
                        handler.respond.assert_not_called()

    def test_removed_and_unknown_post_endpoints_return_404(self):
        from nkt_agent.web_server import Handler
        for endpoint in ('/api/search', '/api/scenario', '/docs', '/openapi.json', '/admin'):
            with self.subTest(endpoint=endpoint):
                handler = object.__new__(Handler)
                handler.client_address = ('127.0.0.1', 50000)
                handler.headers = Message()
                handler.headers['Host'] = '127.0.0.1:8765'
                handler.headers['Origin'] = 'http://127.0.0.1:8765'
                handler.path = endpoint
                handler.send_error = Mock()
                handler.respond = Mock()
                handler.do_POST()
                handler.send_error.assert_called_once_with(404)

    def test_static_request_blocks_sensitive_paths_maps_and_traversal(self):
        for unsafe in (
            '/docs',
            '/redoc',
            '/openapi.json',
            '/swagger',
            '/.env',
            '/.git/config',
            '/../nkt_agent/web_server.py',
            '/assets/index.js.map',
            '/assets/',
            '/fonts/',
            '/%2e%2e/Dockerfile',
        ):
            with self.subTest(path=unsafe):
                self.assertFalse(_is_safe_static_request(unsafe))

    def test_rate_limiter_enforces_quota(self):
        limiter = SlidingWindowLimiter(limit=2, window_sec=60)
        self.assertEqual(limiter.allow('203.0.113.10')[0], True)
        self.assertEqual(limiter.allow('203.0.113.10')[0], True)
        allowed, retry_after = limiter.allow('203.0.113.10')
        self.assertFalse(allowed)
        self.assertGreaterEqual(retry_after, 1)
        self.assertEqual(limiter.allow('203.0.113.11')[0], True)

    def test_zip_slip_inside_xlsx_is_rejected(self):
        output = BytesIO()
        with ZipFile(output, 'w', ZIP_DEFLATED) as zf:
            zf.writestr('../evil.xml', '<root/>')
        with self.assertRaises(InputError):
            search_book(output.getvalue())

    def test_exact_lookup_duplicates_and_non_numeric(self):
        rows = search_book(book([['N_1', 'C04_1', 6.1], ['N_2', 'C04_1', 'комб.'], ['N_3', 'C04_10', None]]), 'C04_1')
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['thickness'], 6.1)
        self.assertIsNone(rows[1]['thickness'])
        self.assertEqual(rows[1]['raw'], 'комб.')
        self.assertIsNone(rows[0]['liquidRate'])
        self.assertIsNone(rows[0]['waterCut'])
        self.assertIsNone(rows[0]['forecast'])
        self.assertEqual(search_book(book([['N', 'C04_10', 2]]), 'C04_1'), [])

    def test_invalid_book(self):
        with self.assertRaises(InputError):
            search_book(b'not a workbook', 'C04_1')

    def test_optional_production_values_are_validated_per_record(self):
        content = book([
            ['N_1', 'C04_1', 6.1, '39,877', 88],
            ['N_2', 'C04_1', None, 0, '100,0'],
            ['N_3', 'C04_1', 6.1, -1, 101],
            ['N_4', 'C04_1', 6.1, True, 'NaN'],
        ], [LIQUID_RATE, WATER_CUT])
        rows = search_book(content, 'C04_1')
        self.assertEqual([(row['liquidRate'], row['waterCut']) for row in rows],
                         [(39.877, 88), (0, 100), (None, None), (None, None)])

    def test_duplicate_optional_column_is_not_used(self):
        content = book([['N_1', 'C04_1', 6.1, 50, 60, 10]], [LIQUID_RATE, LIQUID_RATE, WATER_CUT])
        row, = search_book(content, 'C04_1')
        self.assertIsNone(row['liquidRate'])
        self.assertEqual(row['waterCut'], 10)

    def test_catalog_includes_all_wells_and_keeps_duplicate_ids_separate(self):
        content = book([
            ['N', 'A', 6.1, '73'],
            ['N', 'B', 'комб.', 'комб.'],
        ], ['Диаметр НКТ'])
        first, second = search_book(content)
        self.assertEqual((first['record'], first['well'], first['row'], first['diameter']), ('N', 'A', 2, '73'))
        self.assertEqual((second['record'], second['well'], second['row'], second['diameter']), ('N', 'B', 3, 'комб.'))
        self.assertEqual(search_book(content, 'A'), [first])

    def test_auto_forecast_uses_other_wells_and_ignores_duplicate_well_weight(self):
        extra_columns = [LIQUID_RATE, WATER_CUT, 'Температура пластовая, оC', SPEED, TARGET]
        content = book([
            ['target', 'A', 6.0, 20, 70, 50, None, 1],
            ['other-target-row', 'A', 6.0, 20, 70, 50, 1000, 0],
            ['first', 'B', 5.0, 20, 70, 50, 1],
            ['first-duplicate', 'B', 5.0, 21, 70, 50, 101],
            ['second', 'C', 5.0, 24, 70, 50, 2],
            ['third', 'D', 5.0, 25, 70, 50, 3],
        ], extra_columns)
        first, second = search_book(content, 'A')
        forecast = first['forecast']
        self.assertEqual(forecast, second['forecast'])
        self.assertIs(first['corrosionObserved'], True)
        self.assertIs(second['corrosionObserved'], False)
        self.assertIsNone(first['recordedRate'])
        self.assertEqual(second['recordedRate'], 1000)
        self.assertEqual(forecast['rate'], 2)
        self.assertEqual(forecast['referenceRates'], (1, 2, 3))
        self.assertAlmostEqual(forecast['limit'], 6.0 * 0.88)
        self.assertEqual(forecast['criticalThinningPercent'], 12)
        self.assertAlmostEqual(forecast['daysToLimit'], (6.0 - 6.0 * 0.88) / 2 * 365)
        self.assertIsNone(forecast['result']['crossing_date'])
        expected_reaches = [False, True, True]
        for horizon, reaches in zip(forecast['result']['scenarios'], expected_reaches):
            self.assertAlmostEqual(horizon['days_to_limit'], (6.0 - 6.0 * 0.88) / 2 * 365)
            self.assertIs(horizon['reaches_limit_by_horizon_under_assumptions'], reaches)
            self.assertIsNone(horizon['probability_reaching_limit_by_horizon'])
        self.assertAlmostEqual(forecast['result']['scenarios'][0]['wall_at_horizon_mm'], 6 - 2 * 90 / 365)

    def test_zero_thinning_rate_preserves_wall_thickness(self):
        forecast = automatic_scenario(6, (0, 0, 3))
        self.assertEqual(forecast['rate'], 0)
        self.assertEqual(forecast['result']['scenarios'][-1]['wall_at_horizon_mm'], 6)

    def test_sparse_oversized_sheet_is_rejected(self):
        original = book([['N_1', 'C04_1', 6.1]])
        for original_ref, malicious_ref in ((b'r="2"', b'r="1000000000"'),
                                             (b'r="C2"', b'r="XFD2"'),
                                             (b'A1:C2', b'A1:XFD1048576')):
            output = BytesIO()
            with ZipFile(BytesIO(original)) as source, ZipFile(output, 'w', ZIP_DEFLATED) as target:
                for name in source.namelist():
                    data = source.read(name)
                    if name == 'xl/worksheets/sheet1.xml':
                        self.assertIn(original_ref, data)
                        data = data.replace(original_ref, malicious_ref, 1)
                    target.writestr(name, data)
            with self.assertRaises(InputError):
                search_book(output.getvalue(), 'C04_1')

class WebClassifierTests(unittest.TestCase):
    def test_selected_row_only_and_no_outcome_leak(self):
        from nkt_agent.features import FEATURE_COLUMNS
        from nkt_agent.web_server import classify_book, WELL
        wb = Workbook()
        ws = wb.active
        ws.title = 'данные'
        ws.append([*FEATURE_COLUMNS, WELL, TARGET, SPEED])
        ws.append([*([None] * len(FEATURE_COLUMNS)), 'A', 1, 999])
        ws.append([*([None] * len(FEATURE_COLUMNS)), 'B', 0, 888])
        stream = BytesIO()
        wb.save(stream)
        with patch('nkt_agent.web_server.web_model_client.classify', return_value={'score': .3}) as mock:
            self.assertEqual(classify_book(stream.getvalue(), 3), {'score': .3})
            mock.assert_called_once_with([None] * len(FEATURE_COLUMNS), 'B')

    def test_missing_features_produce_explicit_error(self):
        from nkt_agent.web_server import classify_book
        with self.assertRaisesRegex(InputError, 'столбцы признаков'):
            classify_book(book([['N', 'A', 6.1]]), 2)

    def test_default_catalog_and_classify_cache_and_serve_default_workbook(self):
        import json
        import tempfile
        from pathlib import Path
        from nkt_agent.features import FEATURE_COLUMNS
        from nkt_agent.web_server import (
            CLASSIFY_LIMITER,
            STATIC_LIMITER,
            Handler,
            reset_default_cache,
        )

        extra_features = [c for c in FEATURE_COLUMNS if c != 'Толщина стенки НКТ, мм']
        wb = Workbook()
        ws = wb.active
        ws.title = 'данные'
        ws.append(['№', 'Cкважина', 'Толщина стенки НКТ, мм', *extra_features])
        ws.append(['N_1', 'C04_1', 5.5, *([None] * len(extra_features))])
        with tempfile.TemporaryDirectory() as tmpdir:
            sample_path = Path(tmpdir) / 'demo.xlsx'
            wb.save(sample_path)
            reset_default_cache()
            STATIC_LIMITER.reset()
            CLASSIFY_LIMITER.reset()
            with patch.dict('os.environ', {'NKT_DEFAULT_WORKBOOK': str(sample_path)}, clear=False):
                # GET /api/default-catalog serves preloaded records and caches them
                handler = object.__new__(Handler)
                handler.client_address = ('127.0.0.1', 50000)
                handler.headers = Message()
                handler.path = '/api/default-catalog'
                handler.command = 'GET'
                handler.wfile = BytesIO()
                handler.send_response = Mock()
                handler.send_header = Mock()
                handler.end_headers = Mock()
                handler.send_error = Mock()
                handler.do_GET()
                handler.send_response.assert_called_once_with(200)
                payload = json.loads(handler.wfile.getvalue().decode('utf-8'))
                self.assertEqual(payload['name'], 'demo.xlsx')
                self.assertEqual(len(payload['records']), 1)
                self.assertEqual(payload['records'][0]['record'], 'N_1')

                # POST /api/default-classify runs once and serves second request from cache
                with patch('nkt_agent.web_server.web_model_client.classify', return_value={'class': 1, 'score': 0.8}) as mock_clf:
                    for _ in range(2):
                        post_handler = object.__new__(Handler)
                        post_handler.client_address = ('127.0.0.1', 50000)
                        post_handler.headers = Message()
                        post_handler.headers['Host'] = '127.0.0.1:8765'
                        post_handler.headers['Origin'] = 'http://127.0.0.1:8765'
                        post_handler.path = '/api/default-classify?row=2'
                        post_handler.send_error = Mock()
                        post_handler.respond = Mock()
                        post_handler.do_POST()
                        post_handler.respond.assert_called_once_with(200, {'class': 1, 'score': 0.8})
                    mock_clf.assert_called_once()
            reset_default_cache()


if __name__ == '__main__':
    unittest.main()
