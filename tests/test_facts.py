import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import Workbook, load_workbook
from nkt_agent.analysis import DATA, DICTIONARY, DICT_HEADERS, TARGET, SPEED, WELL, FIELD, CONFIDENCE, DAMAGED_STRENGTH, InputError, file_hash
from nkt_agent.data_research import RECORD_ID
from nkt_agent.facts import read_facts


class FactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'facts.xlsx'
        headers = [RECORD_ID, WELL, TARGET, SPEED, FIELD, CONFIDENCE, DAMAGED_STRENGTH]
        book = Workbook()
        data = book.active
        data.title = DATA
        data.append(headers)
        for row in [('a', 'w1', 0, None, 'f', None, None), ('b', 'w2', 1, None, 'f', None, None), ('c', 'w3', None, None, 'f', None, None)]:
            data.append(row)
        dictionary = book.create_sheet(DICTIONARY)
        dictionary.append(DICT_HEADERS)
        for h in headers:
            dictionary.append([h, 'роль', 'тип', 'единица', 'описание'])
        book.save(self.path)
        book.close()

    def edit(self, row, column, value):
        book = load_workbook(self.path)
        book[DATA].cell(row, column).value = value
        book.save(self.path)
        book.close()

    def test_exact_facts_missing_and_source_unchanged(self):
        before = file_hash(self.path)
        result = read_facts(self.path, limit=None)
        self.assertEqual([x['fact'] for x in result['records']], [0, 1, None])
        self.assertEqual(result['records'][2]['status'], 'нет значения в книге')
        self.assertIn('не предсказание', result['mode'])
        self.assertEqual(before, file_hash(self.path))
        self.assertEqual(result['source_sha256'], before)

    def test_invalid_missing_id_and_duplicate(self):
        with self.assertRaisesRegex(InputError, 'Не найдены'):
            read_facts(self.path, record_ids=['unknown'])
        self.edit(2, 3, 2)
        with self.assertRaisesRegex(InputError, '0 или 1'):
            read_facts(self.path)
        self.edit(2, 3, 0)
        self.edit(3, 1, 'a')
        with self.assertRaisesRegex(InputError, 'повторяющиеся'):
            read_facts(self.path)

    def test_cli_selected_and_invalid_limit(self):
        command = [sys.executable, '-X', 'utf8', '-m', 'nkt_agent.facts', str(self.path)]
        result = subprocess.run([*command, '--record-id', 'b'], capture_output=True, encoding='utf-8', check=True)
        self.assertEqual(json.loads(result.stdout)['records'][0]['fact'], 1)
        result = subprocess.run([*command, '--limit', '0'], capture_output=True, encoding='utf-8')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Лимит', result.stderr)

    def test_detects_concurrent_changes(self):
        with patch('nkt_agent.facts.file_hash', side_effect=['before', 'after']):
            with self.assertRaisesRegex(InputError, 'изменилась'):
                read_facts(self.path)
