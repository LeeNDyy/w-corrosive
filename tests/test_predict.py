import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import sklearn
from openpyxl import Workbook
from sklearn.base import BaseEstimator, ClassifierMixin

from nkt_agent.analysis import DATA, DICTIONARY, DICT_HEADERS, InputError, WELL, read_book
from nkt_agent.data_research import RECORD_ID
from nkt_agent.features import FEATURE_COLUMNS
from nkt_agent.predict import predict_records


class Model(ClassifierMixin, BaseEstimator):
    fit_inputs = []

    def fit(self, X, y):
        self.__class__.fit_inputs.append((X.copy(), y.copy()))
        return self

    def predict_proba(self, X):
        s = X[:, 0].astype(float)
        return np.column_stack((1 - s, s))


class PredictTests(unittest.TestCase):
    def setUp(self):
        Model.fit_inputs = []
        train = SimpleNamespace(X=np.array([[0.1], [0.8]]), y=np.array([0, 1]),
                                groups=np.array(["well-a", "well-b"]))
        # Любое обращение к test должно ломать проверку.
        class Task:
            folds = (([0], [1]),)
            @property
            def test(self):
                raise AssertionError("отложенный тест использован")
        task = Task()
        task.train = train
        prepared = SimpleNamespace(classification=task, source_sha256="source", partition_sha256="partition")
        self.patches = [
            patch("nkt_agent.predict.prepare_data", return_value=prepared),
            patch("nkt_agent.predict.candidates", return_value={"fake": Model()}),
            patch("nkt_agent.predict.select_model", return_value=("fake", {
                "fake": {"pooled_oof": {"threshold": 0.6}, "target_met": False}})),
            patch("nkt_agent.predict.file_hash", return_value="input"),
            patch("nkt_agent.predict.read_book", return_value=([RECORD_ID, WELL], [("r1", "well-a"), ("r2", "well-c")], [])),
            patch("nkt_agent.predict.feature_matrix", side_effect=lambda h, rows: np.array([[0.2 if row[0] == "r1" else 0.7] for row in rows])),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def test_selected_records_and_in_sample_indicator(self):
        result = predict_records(record_ids=["r2", "r1"])
        self.assertEqual([(r["record_id"], r["class"], r["training_well_group"]) for r in result["records"]],
                         [("r1", 0, True), ("r2", 1, False)])
        np.testing.assert_array_equal(Model.fit_inputs[0][0], [[0.1], [0.8]])
        np.testing.assert_array_equal(Model.fit_inputs[0][1], [0, 1])
        self.assertNotIn("test", result)
        self.assertTrue(any("коды исходной книги" in item or "кодам исходной книги" in item for item in result["limitations"]))
        self.assertFalse(any("TabPFN" in item for item in result["limitations"]))
        self.assertEqual(result["partition_sha256"], "partition")
        self.assertEqual(result["numpy_version"], np.__version__)
        self.assertEqual(result["scikit_learn_version"], sklearn.__version__)
        self.assertEqual([r["score"] for r in result["records"]], [0.2, 0.7])

    def test_prediction_book_has_features_and_no_target_columns(self):
        headers = [RECORD_ID, WELL, *FEATURE_COLUMNS]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "features.xlsx"
            book = Workbook()
            book.active.title = DATA
            book[DATA].append(headers)
            book[DATA].append(["r1", "well-a", *[None] * len(FEATURE_COLUMNS)])
            dictionary = book.create_sheet(DICTIONARY)
            dictionary.append(DICT_HEADERS)
            for name in headers:
                dictionary.append([name, "роль", "тип", "единица", "описание"])
            book.save(path)
            book.close()
            with patch("nkt_agent.predict.read_book", wraps=read_book):
                result = predict_records(input_book=path, objective="balanced")
        self.assertEqual(result["objective"], "balanced")
        self.assertFalse(result["oof_target_met"])
        self.assertEqual(result["records"][0]["class"], 0)

    def test_tabpfn_uses_selected_train_threshold_and_never_test(self):
        with patch("nkt_agent.tabpfn_model.validate_checkpoint", return_value=Path("weights")), \
             patch("nkt_agent.tabpfn_model.LocalTabPFNV2", return_value=Model()), \
             patch("nkt_agent.predict.select_model", return_value=("tabpfn_v2", {
                 "tabpfn_v2": {"pooled_oof": {"threshold": 0.6}, "target_met": True}})) as selection:
            result = predict_records(estimator="tabpfn", checkpoint="weights", objective="precision")
        self.assertEqual(list(selection.call_args.args[2]), ["tabpfn_v2"])
        self.assertEqual(result["threshold"], 0.6)
        self.assertEqual([row["class"] for row in result["records"]], [0, 1])
        self.assertEqual(len(Model.fit_inputs), 1)
        self.assertTrue(any("TabPFN" in item and "recall 95%" in item for item in result["limitations"]))

    def test_limit_and_unknown_record(self):
        self.assertEqual(len(predict_records(limit=1)["records"]), 1)
        with self.assertRaisesRegex(InputError, "Не найдены"):
            predict_records(record_ids=["missing"])
        with self.assertRaisesRegex(InputError, "Лимит"):
            predict_records(limit=0)

    def test_duplicate_ids_rejected(self):
        with patch("nkt_agent.predict.read_book", return_value=([RECORD_ID, WELL], [("r1", "a"), ("r1", "b")], [])):
            with self.assertRaisesRegex(InputError, "повторяющиеся"):
                predict_records()

    def test_whitespace_in_well_code_does_not_hide_training_membership(self):
        with patch("nkt_agent.predict.read_book", return_value=([RECORD_ID, WELL], [("r1", " well-a ")], [])):
            result = predict_records()
        self.assertTrue(result["records"][0]["training_well_group"])
        self.assertEqual(result["records"][0]["well"], " well-a ")


if __name__ == "__main__":
    unittest.main()
