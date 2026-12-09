import unittest
from io import BytesIO
from zipfile import ZipFile, ZIP_DEFLATED
from openpyxl import Workbook
from nkt_agent.analysis import InputError
from nkt_agent.web_server import search_book, scenario


def book(rows):
    wb = Workbook()
    ws = wb.active
    ws.title = 'данные'
    ws.append(['№', 'Cкважина', 'Толщина стенки НКТ, мм'])
    for row in rows:
        ws.append(row)
    stream = BytesIO()
    wb.save(stream)
    return stream.getvalue()


class WebTests(unittest.TestCase):
    def test_exact_lookup_duplicates_and_non_numeric(self):
        rows = search_book(book([['N_1', 'C04_1', 6.1], ['N_2', 'C04_1', 'комб.'], ['N_3', 'C04_10', None]]), 'C04_1')
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['thickness'], 6.1)
        self.assertIsNone(rows[1]['thickness'])
        self.assertEqual(rows[1]['raw'], 'комб.')
        self.assertEqual(search_book(book([['N', 'C04_10', 2]]), 'C04_1'), [])

    def test_invalid_book(self):
        with self.assertRaises(InputError):
            search_book(b'not a workbook', 'C04_1')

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

    def test_scenario_and_missing_values(self):
        result = scenario({'current': 6, 'limit': 5, 'rate': 1, 'date': '2026-01-01'})
        self.assertEqual(result['scenarios'][0]['days_to_limit'], 365)
        self.assertEqual(result['crossing_date'], '2027-01-01')
        self.assertIsNone(scenario({'current': 6, 'limit': 5, 'rate': 0})['scenarios'][0]['days_to_limit'])
        for payload in ({'current': 6, 'limit': '', 'rate': 0}, {'current': 6, 'limit': 5, 'rate': -1}, {'current': 6, 'limit': 5, 'rate': 'nan'}):
            with self.assertRaises(InputError):
                scenario(payload)


if __name__ == '__main__':
    unittest.main()
