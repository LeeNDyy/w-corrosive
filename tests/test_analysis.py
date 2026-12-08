import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import Workbook

from nkt_agent import analysis
from nkt_agent.__main__ import main


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "test.xlsx"
        self.headers = [analysis.TARGET, analysis.SPEED, analysis.WELL, analysis.FIELD,
                        analysis.CONFIDENCE, analysis.DAMAGED_STRENGTH]
        book = Workbook()
        data = book.active
        data.title = analysis.DATA
        data.append(self.headers)
        data.append([0, None, "W1", "F1", "низкая", None])
        data.append([1, 0.4, "W1", "F1", "высокая", "K"])
        dictionary = book.create_sheet(analysis.DICTIONARY)
        dictionary.append(analysis.DICT_HEADERS)
        for name in self.headers:
            dictionary.append([name, "роль", "тип", "единица", "описание"])
        book.save(self.path)
        book.close()

    def edit(self, callback):
        from openpyxl import load_workbook
        book = load_workbook(self.path)
        callback(book)
        book.save(self.path)
        book.close()

    def test_report_and_source_unchanged(self):
        before = analysis.file_hash(self.path)
        output = analysis.report(self.path)
        self.assertIn("Записей: 2; столбцов: 6", output)
        self.assertIn("0: 1; 1: 1", output)
        self.assertIn("заполнено 1/2, пропусков 1", output)
        self.assertIn("повторяющихся кодов 1", output)
        self.assertIn("описание", output)
        self.assertEqual(before, analysis.file_hash(self.path))

    def test_missing_sheet_is_error(self):
        self.edit(lambda book: book.remove(book[analysis.DICTIONARY]))
        with self.assertRaisesRegex(analysis.InputError, "Отсутствуют листы"):
            analysis.read_book(self.path)

    def test_dictionary_mismatch_is_error(self):
        self.edit(lambda book: setattr(book[analysis.DICTIONARY]["A2"], "value", "другой параметр"))
        with self.assertRaisesRegex(analysis.InputError, "не совпадают"):
            analysis.read_book(self.path)

    def test_bad_class_is_error(self):
        self.edit(lambda book: setattr(book[analysis.DATA]["A2"], "value", 5))
        with self.assertRaisesRegex(analysis.InputError, "0 или 1"):
            analysis.read_book(self.path)

    def test_cli_missing_file_has_nonzero_status(self):
        error = io.StringIO()
        with patch("sys.argv", ["nkt_agent", str(self.path.parent / "missing.xlsx")]), contextlib.redirect_stderr(error):
            self.assertEqual(main(), 2)
        self.assertIn("Файл не найден", error.getvalue())


if __name__ == "__main__":
    unittest.main()
